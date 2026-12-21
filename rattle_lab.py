#!/usr/bin/env python3
"""
Unified CLI for the Rattle + AnTT Formal Verification Lab (`rattle_lab.py`).

Usage:
  python rattle_lab.py audit       # Run RattleGate static contract & threat-model audits
  python rattle_lab.py smt         # Run RattleSMT universal 64-bit Z3 proofs (7 theorems + 3 mutations)
  python rattle_lab.py vcgen       # Run RattleVC automated .rt -> MIR -> Z3 VCGen suite (8 functions)
  python rattle_lab.py loops       # Run RattleLoopVC Hoare-logic inductive loop & termination proofs
  python rattle_lab.py x86         # Compile .rt -> x86-64 bytes & prove backend refinement
  python rattle_lab.py opt-elf     # Run O0 -> O3 optimizer, Z3 translation validation & ELF64 emitter
  python rattle_lab.py cegis       # Run RattleCEGIS autonomous counterexample-guided bug repair
  python rattle_lab.py certify     # Generate SHA-256 proof-carrying verdict_bundle.json
  python rattle_lab.py verify-all  # Run full Phase 1-8 end-to-end regression & HTTP API suite
  python rattle_lab.py serve       # Launch live full-stack Workbench at http://127.0.0.1:8765
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMMANDS = {
    "audit": ROOT / "tools" / "run_audits.py",
    "smt": ROOT / "tools" / "rattle_smt.py",
    "vcgen": ROOT / "tools" / "test_vcgen.py",
    "loops": ROOT / "tools" / "rattle_loop_vc.py",
    "x86": ROOT / "tools" / "rattle_x86_backend.py",
    "opt-elf": ROOT / "tools" / "rattle_opt_elf.py",
    "elf-run": ROOT / "tools" / "rattle_elf_runner.py",
    "consttime": ROOT / "tools" / "rattle_consttime.py",
    "cegis": ROOT / "tools" / "rattle_cegis.py",
    "certify": ROOT / "tools" / "certify_lab.py",
    "verify-all": ROOT / "tools" / "verify_all.py",
    "products-test": ROOT / "products" / "verify_all_products.py",
    "autopilot": ROOT / "products" / "proofgate" / "pr_autopilot.py",
    "attest": ROOT / "products" / "proofgate" / "attestation.py",
    "diff-gate": ROOT / "products" / "proofgate" / "diff_gate.py",
    "git-e2e": ROOT / "products" / "proofgate" / "test_git_workflow.py",
    "agent-guard": ROOT / "products" / "agent-guard" / "test_agent_guard.py",
    "mcp-serve": ROOT / "products" / "proofgate-mcp" / "proofgate_mcp_server.py",
    "mcp-test": ROOT / "products" / "proofgate-mcp" / "test_mcp_server.py",
    "consensus": ROOT / "products" / "consensus-guard" / "consensus_guard.py",
    "serve": ROOT / "playground" / "server.py",
    "cloud-serve": ROOT / "products" / "proof-cloud" / "cloud_server.py",
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(0 if len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help") else 2)
    cmd = sys.argv[1]
    script = COMMANDS[cmd]
    raise SystemExit(subprocess.call([sys.executable, str(script), *sys.argv[2:]]))


if __name__ == "__main__":
    main()
