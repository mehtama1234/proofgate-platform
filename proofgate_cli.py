#!/usr/bin/env python3
"""
Installed console entry point for the ProofGate 8-Product Formal Verification Platform (`proofgate`).

Commands:
  proofgate autopilot    # Run 3-language (TS + Python + Rust) Z3 CEGIS PR Autopilot
  proofgate diff-gate    # Run git-diff-aware multi-language gate / install pre-commit hook
  proofgate attest       # Sign & tamper-test 11-subject in-toto v1 / DSSE release attestation
  proofgate agent-guard  # Run Horizon-3 Z3 AI Policy Prover & 1,000-action hash-chained firewall
  proofgate consensus    # Run Z3 Distributed Consensus Prover + 50,000-event DST chaos suite
  proofgate mcp          # Start ProofGate MCP stdio JSON-RPC 2.0 server (6 native AI tools)
  proofgate mcp-test     # Run live stdio JSON-RPC 2.0 MCP client E2E test
  proofgate test-all     # Run all 9 product MVP verification suites end-to-end
  proofgate serve        # Start Unified Control Plane + Workbench on http://127.0.0.1:8765/platform
  proofgate cloud-serve  # Start Proof Cloud Sandbox on http://127.0.0.1:8770
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMMANDS = {
    "autopilot": ROOT / "products" / "proofgate" / "pr_autopilot.py",
    "diff-gate": ROOT / "products" / "proofgate" / "diff_gate.py",
    "git-e2e": ROOT / "products" / "proofgate" / "test_git_workflow.py",
    "attest": ROOT / "products" / "proofgate" / "attestation.py",
    "agent-guard": ROOT / "products" / "agent-guard" / "test_agent_guard.py",
    "consensus": ROOT / "products" / "consensus-guard" / "consensus_guard.py",
    "mcp": ROOT / "products" / "proofgate-mcp" / "proofgate_mcp_server.py",
    "mcp-test": ROOT / "products" / "proofgate-mcp" / "test_mcp_server.py",
    "bot-serve": ROOT / "products" / "github-bot" / "github_bot.py",
    "bot-test": ROOT / "products" / "github-bot" / "test_github_bot.py",
    "test-all": ROOT / "products" / "verify_all_products.py",
    "serve": ROOT / "playground" / "server.py",
    "cloud-serve": ROOT / "products" / "proof-cloud" / "cloud_server.py",
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        raise SystemExit(0)
    cmd = sys.argv[1]
    if cmd not in COMMANDS:
        print(f"Unknown command: {cmd}\nAvailable: {', '.join(COMMANDS)}", file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(subprocess.call([sys.executable, str(COMMANDS[cmd]), *sys.argv[2:]]))


if __name__ == "__main__":
    main()
