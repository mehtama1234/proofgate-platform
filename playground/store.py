#!/usr/bin/env python3
"""
ProofGate Persistent Proof Ledger, Organization API Keys & SOC 2 Audit Store.

Thread-safe, Postgres-compatible SQLite persistence layer backed by
`playground/proofgate_platform.db` (auto-created on startup).
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).parent / "proofgate_platform.db"
COMMUNITY_ORG_ID = "org_community"
COMMUNITY_ORG_NAME = "Community Playground"
COMMUNITY_RATE_LIMIT = 60

PLAN_RATE_LIMITS = {
    "free": 60,
    "team": 180,
    "enterprise": 600,
}

_DB_LOCK = threading.RLock()
_RATE_LOCK = threading.Lock()
_RATE_WINDOWS: dict[str, deque[float]] = {}
_ACTIVE_DB_PATH: Path = Path(os.environ.get("PROOFGATE_DB_PATH", str(DEFAULT_DB_PATH)))


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    return _ACTIVE_DB_PATH


def _connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = _get_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db(db_path: str | Path | None = None) -> Path:
    """Initialize schema and seed the default Community Playground organization."""
    global _ACTIVE_DB_PATH
    if db_path is not None:
        _ACTIVE_DB_PATH = Path(db_path)
    path = _get_db_path(db_path)

    with _DB_LOCK:
        conn = _connect(path)
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS organizations (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    plan TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS api_keys (
                    key_hash TEXT PRIMARY KEY,
                    key_prefix TEXT NOT NULL,
                    org_id TEXT NOT NULL,
                    label TEXT NOT NULL,
                    rate_limit_per_min INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    last_used_at TEXT,
                    FOREIGN KEY (org_id) REFERENCES organizations(id)
                );

                CREATE TABLE IF NOT EXISTS proof_runs (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    language TEXT NOT NULL,
                    rule TEXT NOT NULL,
                    code TEXT NOT NULL,
                    status TEXT NOT NULL,
                    plain_summary TEXT NOT NULL,
                    failing_example_json TEXT,
                    repaired_code TEXT NOT NULL,
                    receipt_sha256 TEXT NOT NULL,
                    elapsed_ms REAL NOT NULL,
                    checks_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (org_id) REFERENCES organizations(id)
                );

                CREATE INDEX IF NOT EXISTS idx_proof_runs_org_created
                    ON proof_runs (org_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_proof_runs_created
                    ON proof_runs (created_at DESC);
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO organizations (id, name, plan, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (COMMUNITY_ORG_ID, COMMUNITY_ORG_NAME, "free", _utc_now_iso()),
            )
            conn.commit()
        finally:
            conn.close()

    return path


def _row_to_proof_record(row: sqlite3.Row) -> dict[str, Any]:
    proof_id = row["id"]
    failing_raw = row["failing_example_json"]
    checks_raw = row["checks_json"]
    failing_example = json.loads(failing_raw) if failing_raw else None
    checks_run = json.loads(checks_raw) if checks_raw else []
    record: dict[str, Any] = {
        "proof_id": proof_id,
        "id": proof_id,
        "org_id": row["org_id"],
        "language": row["language"],
        "rule": row["rule"],
        "code": row["code"],
        "status": row["status"],
        "plain_summary": row["plain_summary"],
        "failing_example": failing_example,
        "repaired_code": row["repaired_code"],
        "receipt_sha256": row["receipt_sha256"],
        "elapsed_ms": float(row["elapsed_ms"]),
        "checks_run": checks_run,
        "created_at": row["created_at"],
        "share_url": f"/proof/{proof_id}",
        "audit_export_url": f"/api/proofs/{proof_id}/export",
    }
    if "org_name" in row.keys() and row["org_name"] is not None:
        record["org_name"] = row["org_name"]
    return record


def save_proof_run(
    org_id: str | None,
    payload: dict[str, Any],
    result: dict[str, Any],
) -> dict[str, Any]:
    """Persist a proof verification run and return the enriched record."""
    target_org = (org_id or COMMUNITY_ORG_ID).strip() or COMMUNITY_ORG_ID
    proof_id = f"pg_{secrets.token_hex(4)}"
    created_at = _utc_now_iso()

    language = str(payload.get("language", "python") or "python").strip().lower()
    rule = str(payload.get("rule", "") or "")
    code = str(payload.get("code", "") or "")

    status = str(result.get("status", "UNKNOWN"))
    plain_summary = str(result.get("plain_summary", ""))
    failing_example = result.get("failing_example")
    failing_example_json = (
        json.dumps(failing_example, sort_keys=True) if failing_example is not None else None
    )
    repaired_code = str(result.get("repaired_code", code))
    receipt_sha256 = str(result.get("receipt_sha256", ""))
    elapsed_ms = float(result.get("elapsed_ms", 0.0))
    checks_run = list(result.get("checks_run", []))
    checks_json = json.dumps(checks_run)

    with _DB_LOCK:
        conn = _connect()
        try:
            # Ensure unique ID even in unlikely 32-bit collision
            while conn.execute("SELECT 1 FROM proof_runs WHERE id = ?", (proof_id,)).fetchone():
                proof_id = f"pg_{secrets.token_hex(4)}"

            conn.execute(
                """
                INSERT INTO proof_runs (
                    id, org_id, language, rule, code, status, plain_summary,
                    failing_example_json, repaired_code, receipt_sha256,
                    elapsed_ms, checks_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    proof_id,
                    target_org,
                    language,
                    rule,
                    code,
                    status,
                    plain_summary,
                    failing_example_json,
                    repaired_code,
                    receipt_sha256,
                    elapsed_ms,
                    checks_json,
                    created_at,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    return {
        "proof_id": proof_id,
        "id": proof_id,
        "org_id": target_org,
        "language": language,
        "rule": rule,
        "code": code,
        "status": status,
        "plain_summary": plain_summary,
        "failing_example": failing_example,
        "repaired_code": repaired_code,
        "receipt_sha256": receipt_sha256,
        "elapsed_ms": elapsed_ms,
        "checks_run": checks_run,
        "created_at": created_at,
        "share_url": f"/proof/{proof_id}",
        "audit_export_url": f"/api/proofs/{proof_id}/export",
    }


def get_proof_run(proof_id: str) -> dict[str, Any] | None:
    """Fetch a single proof run by its short ID (e.g. pg_a1b2c3d4)."""
    pid = (proof_id or "").strip()
    if not pid:
        return None
    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                """
                SELECT pr.*, o.name AS org_name
                FROM proof_runs pr
                LEFT JOIN organizations o ON o.id = pr.org_id
                WHERE pr.id = ?
                """,
                (pid,),
            ).fetchone()
            return _row_to_proof_record(row) if row else None
        finally:
            conn.close()


def list_proof_runs(limit: int = 25, org_id: str | None = None) -> dict[str, Any]:
    """List recent proof runs plus aggregate ledger statistics."""
    safe_limit = max(1, min(int(limit or 25), 200))
    with _DB_LOCK:
        conn = _connect()
        try:
            if org_id:
                rows = conn.execute(
                    """
                    SELECT pr.*, o.name AS org_name
                    FROM proof_runs pr
                    LEFT JOIN organizations o ON o.id = pr.org_id
                    WHERE pr.org_id = ?
                    ORDER BY pr.created_at DESC, pr.rowid DESC
                    LIMIT ?
                    """,
                    (org_id, safe_limit),
                ).fetchall()
                agg = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_runs,
                        COALESCE(SUM(CASE WHEN status = 'BLOCKED' THEN 1 ELSE 0 END), 0) AS blocked_count,
                        COALESCE(SUM(CASE WHEN status = 'PROVED' THEN 1 ELSE 0 END), 0) AS proved_count,
                        COALESCE(AVG(elapsed_ms), 0.0) AS avg_ms
                    FROM proof_runs
                    WHERE org_id = ?
                    """,
                    (org_id,),
                ).fetchone()
                org_count = 1
            else:
                rows = conn.execute(
                    """
                    SELECT pr.*, o.name AS org_name
                    FROM proof_runs pr
                    LEFT JOIN organizations o ON o.id = pr.org_id
                    ORDER BY pr.created_at DESC, pr.rowid DESC
                    LIMIT ?
                    """,
                    (safe_limit,),
                ).fetchall()
                agg = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_runs,
                        COALESCE(SUM(CASE WHEN status = 'BLOCKED' THEN 1 ELSE 0 END), 0) AS blocked_count,
                        COALESCE(SUM(CASE WHEN status = 'PROVED' THEN 1 ELSE 0 END), 0) AS proved_count,
                        COALESCE(AVG(elapsed_ms), 0.0) AS avg_ms
                    FROM proof_runs
                    """
                ).fetchone()
                org_count = conn.execute("SELECT COUNT(*) AS c FROM organizations").fetchone()["c"]

            return {
                "runs": [_row_to_proof_record(r) for r in rows],
                "stats": {
                    "total_runs": int(agg["total_runs"]),
                    "blocked_count": int(agg["blocked_count"]),
                    "proved_count": int(agg["proved_count"]),
                    "avg_ms": round(float(agg["avg_ms"]), 2),
                    "org_count": int(org_count),
                },
            }
        finally:
            conn.close()


def _hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def create_org_api_key(
    org_name: str,
    label: str = "Default API Key",
    plan: str = "team",
) -> dict[str, Any]:
    """Create a new organization and scoped API key; raw key is returned once."""
    clean_org = (org_name or "").strip()
    if not clean_org:
        raise ValueError("org_name is required")
    clean_label = (label or "Default API Key").strip() or "Default API Key"
    clean_plan = (plan or "team").strip().lower()
    if clean_plan not in PLAN_RATE_LIMITS:
        clean_plan = "team"
    rate_limit = PLAN_RATE_LIMITS[clean_plan]

    org_id = f"org_{secrets.token_hex(6)}"
    raw_key = f"pg_live_{secrets.token_hex(12)}"  # pg_live_ + 24 hex chars
    key_hash = _hash_api_key(raw_key)
    key_prefix = raw_key[:14]
    created_at = _utc_now_iso()

    with _DB_LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO organizations (id, name, plan, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (org_id, clean_org, clean_plan, created_at),
            )
            conn.execute(
                """
                INSERT INTO api_keys (
                    key_hash, key_prefix, org_id, label,
                    rate_limit_per_min, created_at, last_used_at
                )
                VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (key_hash, key_prefix, org_id, clean_label, rate_limit, created_at),
            )
            conn.commit()
        finally:
            conn.close()

    return {
        "api_key": raw_key,
        "key_prefix": key_prefix,
        "org_id": org_id,
        "org_name": clean_org,
        "label": clean_label,
        "plan": clean_plan,
        "rate_limit_per_min": rate_limit,
        "created_at": created_at,
    }


def upgrade_org_plan(org_identifier: str, plan: str) -> dict[str, Any]:
    """Upgrade an organization's plan and rate limit (matches by org_id or org_name)."""
    ident = (org_identifier or "").strip()
    if not ident:
        raise ValueError("org_identifier is required")
    clean_plan = (plan or "team").strip().lower()
    if clean_plan not in PLAN_RATE_LIMITS:
        clean_plan = "team"
    new_rate_limit = PLAN_RATE_LIMITS[clean_plan]

    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT id, name, plan FROM organizations WHERE id = ?",
                (ident,),
            ).fetchone()
            if not row:
                row = conn.execute(
                    "SELECT id, name, plan FROM organizations WHERE LOWER(name) = LOWER(?) ORDER BY created_at DESC LIMIT 1",
                    (ident,),
                ).fetchone()

            created = False
            if row:
                org_id = row["id"]
                org_name = row["name"]
                conn.execute(
                    "UPDATE organizations SET plan = ? WHERE id = ?",
                    (clean_plan, org_id),
                )
                cur = conn.execute(
                    "UPDATE api_keys SET rate_limit_per_min = ? WHERE org_id = ?",
                    (new_rate_limit, org_id),
                )
                keys_updated = cur.rowcount
            else:
                org_id = f"org_{secrets.token_hex(6)}"
                org_name = ident
                conn.execute(
                    "INSERT INTO organizations (id, name, plan, created_at) VALUES (?, ?, ?, ?)",
                    (org_id, org_name, clean_plan, _utc_now_iso()),
                )
                keys_updated = 0
                created = True

            conn.commit()
            return {
                "org_id": org_id,
                "org_name": org_name,
                "plan": clean_plan,
                "rate_limit_per_min": new_rate_limit,
                "keys_updated": int(keys_updated),
                "created": created,
            }
        finally:
            conn.close()


def authenticate_key(raw_key: str) -> dict[str, Any] | None:
    """Validate a raw API key against stored SHA-256 hashes and touch last_used_at."""
    key = (raw_key or "").strip()
    if not key:
        return None
    key_hash = _hash_api_key(key)
    now_iso = _utc_now_iso()

    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                """
                SELECT k.key_hash, k.key_prefix, k.org_id, k.label,
                       k.rate_limit_per_min, k.created_at, k.last_used_at,
                       o.name AS org_name, o.plan AS plan
                FROM api_keys k
                JOIN organizations o ON o.id = k.org_id
                WHERE k.key_hash = ?
                """,
                (key_hash,),
            ).fetchone()
            if not row:
                return None
            conn.execute(
                "UPDATE api_keys SET last_used_at = ? WHERE key_hash = ?",
                (now_iso, key_hash),
            )
            conn.commit()
            return {
                "key_hash": row["key_hash"],
                "key_prefix": row["key_prefix"],
                "org_id": row["org_id"],
                "org_name": row["org_name"],
                "plan": row["plan"],
                "label": row["label"],
                "rate_limit_per_min": int(row["rate_limit_per_min"]),
                "created_at": row["created_at"],
                "last_used_at": now_iso,
            }
        finally:
            conn.close()


def check_rate_limit(key_id: str, limit_per_min: int) -> tuple[bool, int]:
    """In-memory 60-second sliding-window rate limiter."""
    now = time.monotonic()
    cutoff = now - 60.0
    limit = max(1, int(limit_per_min))

    with _RATE_LOCK:
        window = _RATE_WINDOWS.get(key_id)
        if window is None:
            window = deque()
            _RATE_WINDOWS[key_id] = window
        while window and window[0] <= cutoff:
            window.popleft()
        if len(window) >= limit:
            return False, 0
        window.append(now)
        return True, max(0, limit - len(window))


def get_rate_limit_remaining(key_id: str, limit_per_min: int) -> int:
    """Inspect remaining requests in the current 60-second window without consuming one."""
    now = time.monotonic()
    cutoff = now - 60.0
    limit = max(1, int(limit_per_min))

    with _RATE_LOCK:
        window = _RATE_WINDOWS.get(key_id)
        if window is None:
            return limit
        while window and window[0] <= cutoff:
            window.popleft()
        return max(0, limit - len(window))


def build_soc2_audit_bundle(proof_id: str) -> dict[str, Any] | None:
    """Build a structured SOC 2 / ISO 27001 tamper-evident JSON audit receipt."""
    record = get_proof_run(proof_id)
    if not record:
        return None

    bundle_body = {
        "schema": "proofgate.soc2_audit_bundle.v1",
        "proof_id": record["proof_id"],
        "org_id": record["org_id"],
        "org_name": record.get("org_name", COMMUNITY_ORG_NAME),
        "status": record["status"],
        "language": record["language"],
        "rule": record["rule"],
        "sha256_receipt": record["receipt_sha256"],
        "control_mappings": [
            "SOC2-CC8.1 Change Management",
            "ISO27001-A.8.28 Secure Coding",
        ],
        "plain_summary": record["plain_summary"],
        "input_code": record["code"],
        "failing_example": record["failing_example"],
        "repaired_code": record["repaired_code"],
        "checks_run": record["checks_run"],
        "elapsed_ms": record["elapsed_ms"],
        "verified_at_utc": record["created_at"],
        "share_url": record["share_url"],
    }
    canonical = json.dumps(bundle_body, sort_keys=True).encode("utf-8")
    bundle_body["bundle_sha256"] = hashlib.sha256(canonical).hexdigest()
    return bundle_body
