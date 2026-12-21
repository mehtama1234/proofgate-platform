#!/usr/bin/env python3
"""ProofGate 3-Minute Live Investor & Enterprise Demo Runner.

Executes the exact live click-by-click flow from docs/INVESTOR_DATA_ROOM.md
against a running ProofGate server and prints a clean live transcript with
real Z3 timings, shareable /proof/<id> URLs, and a saved SOC 2 audit bundle.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

BASE = os.environ.get("PROOFGATE_URL", "http://127.0.0.1:8766").rstrip("/")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post_json(path: str, payload: dict, headers: dict | None = None) -> tuple[int, dict]:
    hdrs = {"Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers=hdrs,
        method="POST",
    )
    with OPENER.open(req, timeout=15) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def get_json(path: str, headers: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(BASE + path, headers=headers or {}, method="GET")
    with OPENER.open(req, timeout=15) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def main() -> int:
    print("=" * 72)
    print("PROOFGATE LIVE 3-MINUTE INVESTOR & ENTERPRISE DEMO")
    print(f"Target Server: {BASE}")
    print("=" * 72)

    st, health = get_json("/api/health")
    assert st == 200
    print(f"\n[00:10] Server Health: {health}")

    st, key_data = post_json(
        "/api/orgs/keys",
        {"org_name": "Demo Enterprise Bank", "label": "investor-demo", "plan": "enterprise"},
    )
    assert st in (200, 201)
    api_key = key_data["api_key"]
    print(
        f"[00:30] Minted Scoped Enterprise Key: {key_data['key_prefix']}... "
        f"(rate limit: {key_data['rate_limit_per_min']} req/min)"
    )

    buggy_code = (
        "def can_approve(balance: int, fee: int, limit: int) -> bool:\n"
        "    return (balance + fee) <= limit\n"
    )
    st, blocked = post_json(
        "/api/sandbox/verify",
        {
            "language": "python",
            "code": buggy_code,
            "rule": "64-bit unsigned addition must never overflow",
        },
        headers={"X-API-Key": api_key},
    )
    assert st == 200 and blocked["status"] == "BLOCKED"
    print(f"\n[01:00] AI-Written Payment Function -> {blocked['status']} in {blocked['elapsed_ms']} ms")
    print(f"        Failing Example: {blocked['failing_example']}")
    print(f"        Shareable Permalink: {BASE}{blocked['share_url']}")

    st, proved = post_json(
        "/api/sandbox/verify",
        {
            "language": "python",
            "code": blocked["repaired_code"],
            "rule": "64-bit unsigned addition must never overflow",
        },
        headers={"X-API-Key": api_key},
    )
    assert st == 200 and proved["status"] == "PROVED"
    print(f"\n[01:45] Automatic Repaired Code -> {proved['status']} in {proved['elapsed_ms']} ms")
    print(f"        Shareable Permalink: {BASE}{proved['share_url']}")
    print(f"        Tamper-Evident SHA-256: {proved['receipt_sha256']}")

    st, soc2 = get_json(blocked["audit_export_url"])
    assert st == 200
    out_file = Path("demo_soc2_audit_bundle.json")
    out_file.write_text(json.dumps(soc2, indent=2), encoding="utf-8")
    print(f"\n[02:15] Downloaded SOC 2 Audit Bundle -> {out_file.resolve()}")
    print(f"        Controls: {', '.join(soc2.get('control_mappings', []))}")

    st, ledger = get_json("/api/proofs?limit=5")
    assert st == 200
    print(f"\n[02:45] Live Proof Ledger Stats: {ledger['stats']}")
    print("\n" + "=" * 72)
    print("DEMO COMPLETE — READY FOR LIVE INVESTOR / CUSTOMER WALKTHROUGH")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
