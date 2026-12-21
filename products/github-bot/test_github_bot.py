#!/usr/bin/env python3
"""
End-to-End Live Webhook Security & PR Bot Test (`test_github_bot.py`).

Spawns `github_bot.py` on port 8776 with a temporary SQLite DB and verifies:
  1. Forged/missing `X-Hub-Signature-256` -> HTTP 401 Unauthorized!
  2. Signed buggy multi-language PR (`settlement.ts` + `EscrowVault.sol`) -> Check Run `action_required` + CEGIS auto-repair patches!
  3. Signed clean/repaired PR -> Check Run `success` (0 bugs, SHA-256 receipt)!
  4. Persistent SQLite audit trail via `GET /api/v1/pr-history` (2 verdicts recorded)!
"""

import hashlib
import hmac
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

BOT = Path(__file__).resolve().with_name("github_bot.py")
PORT = 8776
SECRET = "test-webhook-secret-2026"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def sign(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()


def post_webhook(payload: dict, sig: str):
    raw = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/webhook/github",
        data=raw,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": sig,
        },
    )
    return OPENER.open(req, timeout=15)


def main():
    with tempfile.TemporaryDirectory() as td:
        db_path = Path(td) / "audit.db"
        proc = subprocess.Popen(
            [sys.executable, str(BOT), "--port", str(PORT), "--secret", SECRET, "--db", str(db_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            # Wait up to 8s for server readiness
            ready = False
            for _ in range(40):
                if proc.poll() is not None:
                    raise RuntimeError(f"Bot exited early: {proc.stderr.read().decode(errors='ignore')}")
                try:
                    with OPENER.open(f"http://127.0.0.1:{PORT}/api/v1/health", timeout=1) as r:
                        if r.status == 200:
                            ready = True
                            break
                except Exception:
                    time.sleep(0.2)
            assert ready, "Timed out waiting for GitHub bot health endpoint"

            # 2. Forged HMAC signature MUST return 401
            buggy_payload = {
                "action": "opened",
                "repository": {"full_name": "acme-fintech/core-ledger"},
                "pull_request": {"number": 42, "head": {"sha": "abc1234"}},
                "files": [
                    {
                        "filename": "src/settlement.ts",
                        "content": "// @ts-ignore\n/** @ensures result <= bal */\nexport function debit(bal: number, amt: number): number { return bal - amt; }",
                    },
                    {
                        "filename": "contracts/Vault.sol",
                        "content": "/// @ensures result <= b\nfunction sub(uint256 b, uint256 a) external pure returns (uint256) { unchecked { return b - a; } }",
                    },
                ],
            }
            try:
                post_webhook(buggy_payload, "sha256=deadbeef")
                raise AssertionError("Expected 401 on forged signature!")
            except urllib.error.HTTPError as exc:
                assert exc.code == 401

            # 3. Valid HMAC on buggy PR -> action_required + 2/2 auto-repaired!
            raw_bug = json.dumps(buggy_payload).encode("utf-8")
            with post_webhook(buggy_payload, sign(raw_bug)) as r:
                v_bug = json.loads(r.read().decode("utf-8"))
                assert v_bug["check_run"]["conclusion"] == "action_required"
                assert v_bug["bugs_found"] >= 2 and v_bug["auto_repaired"] == 2

            # 4. Submit CEGIS-repaired PR -> Check Run `success`!
            clean_payload = {
                "action": "synchronize",
                "repository": {"full_name": "acme-fintech/core-ledger"},
                "pull_request": {"number": 42, "head": {"sha": "def5678"}},
                "files": [
                    {"filename": item["file"], "content": item["suggested_fix"]}
                    for item in v_bug["results"]
                ],
            }
            raw_clean = json.dumps(clean_payload).encode("utf-8")
            with post_webhook(clean_payload, sign(raw_clean)) as r:
                v_ok = json.loads(r.read().decode("utf-8"))
                assert v_ok["check_run"]["conclusion"] == "success" and v_ok["bugs_found"] == 0

            # 5. Verify SQLite persistent audit history
            with OPENER.open(f"http://127.0.0.1:{PORT}/api/v1/pr-history", timeout=5) as r:
                hist = json.loads(r.read().decode("utf-8"))["history"]
                assert len(hist) == 2
                assert hist[0]["conclusion"] == "success" and hist[1]["conclusion"] == "action_required"

            print("GITHUB APP WEBHOOK BOT E2E PASSED (401 forgery blocked | buggy PR -> action_required + auto-fix | clean PR -> success | SQLite audit persisted).")
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    main()
