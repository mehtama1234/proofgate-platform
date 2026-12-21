#!/usr/bin/env python3
"""
End-to-End Real Git Pre-Commit Hook Test (`test_git_workflow.py`).

Proves the complete developer experience inside a REAL temporary Git repository:
  1. `git init` + installs `.git/hooks/pre-commit` via `diff_gate.py install-hook`
  2. Stages a buggy multi-language AI commit (`settlement.ts` + `risk_engine.py` + `vault.rs`)
  3. Runs real `git commit` -> PROVES the pre-commit hook BLOCKS the commit (exit != 0)!
  4. Runs `diff_gate.py check --staged --auto-fix` -> auto-repairs all 3 languages in-place
  5. Re-stages repaired files and runs real `git commit` -> PROVES the hook APPROVES (exit == 0)!
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent.parent
DEMO_DIR = LAB_ROOT / "demo-fintech-app"
DIFF_GATE = Path(__file__).resolve().with_name("diff_gate.py")


def git(repo: Path, *args, check=True):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def main():
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "fintech-git-e2e"
        repo.mkdir()
        git(repo, "init")
        git(repo, "config", "user.email", "dev@proofgate.dev")
        git(repo, "config", "user.name", "ProofGate Test")

        # Install real .git/hooks/pre-commit hook
        subprocess.run([sys.executable, str(DIFF_GATE), "install-hook", "--repo", str(repo)], check=True)

        # Copy buggy AI PR files (TS + Python + Rust) and stage them
        for rel in ("src/settlement.ts", "services/risk_engine.py", "crates/vault.rs"):
            dst = repo / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(DEMO_DIR / rel, dst)
        git(repo, "add", ".")

        # Step 1: Real `git commit` MUST BE BLOCKED by pre-commit hook!
        blocked = git(repo, "commit", "-m", "AI buggy PR", check=False)
        assert blocked.returncode != 0, f"Expected pre-commit hook to BLOCK buggy commit, got rc=0!\n{blocked.stdout}"
        print("[1/3] Real `git commit` of buggy TS+Py+Rust PR -> BLOCKED by pre-commit hook (exit != 0)")

        # Step 2: Run ProofGate `--auto-fix` across staged files
        fix_res = subprocess.run(
            [sys.executable, str(DIFF_GATE), "check", "--repo", str(repo), "--staged", "--auto-fix"],
            capture_output=True,
            text=True,
            check=True,
        )
        assert '"verdict": "PASS"' in fix_res.stdout
        print("[2/3] `diff_gate.py --staged --auto-fix` -> Repaired & universally proved TS+Py+Rust (verdict: PASS)")

        # Step 3: Re-stage repaired files and run real `git commit` -> MUST SUCCEED!
        git(repo, "add", ".")
        approved = git(repo, "commit", "-m", "AI PR verified by ProofGate", check=False)
        assert approved.returncode == 0, f"Expected repaired commit to PASS!\n{approved.stdout}\n{approved.stderr}"
        commit_sha = git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
        print(f"[3/3] Real `git commit` of repaired TS+Py+Rust PR -> APPROVED by pre-commit hook (commit {commit_sha})")
        print("\nREAL GIT PRE-COMMIT HOOK E2E WORKFLOW: 100% PASSED!")


if __name__ == "__main__":
    main()
