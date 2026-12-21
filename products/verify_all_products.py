#!/usr/bin/env python3
"""Master end-to-end verification runner for all 5 Rattle-Lab Product MVPs."""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SUITES = [
    ("1. ProofGate (GitHub PR Gate)", ROOT / "proofgate" / "test_proofgate.py"),
    ("2. CEGIS Copilot (Python Auto-Repair)", ROOT / "cegis-copilot" / "test_cegis_copilot.py"),
    ("3. Verified Micro-Kernels SDK", ROOT / "verified-kernels" / "test_kernels.py"),
    ("4. Binary Auditor (Constant-Time SARIF)", ROOT / "binary-auditor" / "test_binary_auditor.py"),
    ("5. Proof Cloud (Cache & Multi-Engine)", ROOT / "proof-cloud" / "test_proof_cloud.py"),
    ("6. AgentGuard (Horizon-3 AI Policy Firewall)", ROOT / "agent-guard" / "test_agent_guard.py"),
    ("7. Re-Sign DSSE Release Attestation", ROOT / "proofgate" / "attestation.py"),
    ("8. ProofGate MCP Server (6 Live JSON-RPC Tools)", ROOT / "proofgate-mcp" / "test_mcp_server.py"),
    ("9. ConsensusGuard (Z3 Consensus + 50k DST Chaos)", ROOT / "consensus-guard" / "consensus_guard.py"),
    ("10. GitHub App Webhook Bot (HMAC + SQLite PR Audit)", ROOT / "github-bot" / "test_github_bot.py"),
]


def main():
    t_all = time.perf_counter()
    for label, script in SUITES:
        t0 = time.perf_counter()
        res = subprocess.run([sys.executable, str(script)], cwd=str(script.parent), capture_output=True, text=True)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        if res.returncode != 0:
            print(f"[FAIL] {label} ({ms}ms)")
            print(res.stdout)
            print(res.stderr)
            raise SystemExit(1)
        print(f"[PASS] {label:42s} ({ms:7.1f} ms)")
    total_ms = round((time.perf_counter() - t_all) * 1000, 1)
    print(f"\nALL {len(SUITES)} PRODUCT MVPS VERIFIED END-TO-END IN {total_ms} ms (0 failures).")


if __name__ == "__main__":
    main()
