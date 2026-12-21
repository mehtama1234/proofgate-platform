#!/usr/bin/env python3
"""
ProofGate Git-Diff-Aware Multi-Language Gate & Pre-Commit Hook Installer (`diff_gate.py`).

Works on ANY real Git repository containing TypeScript (`.ts`), Python (`.py`), or Rust (`.rs`):
  - `python diff_gate.py check --repo <dir> [--staged] [--auto-fix]`
      1. Discovers changed `.ts`, `.py`, `.rs` files via `git diff` (staged or working tree).
      2. Runs Z3 contract verification + AI-cheat detection across all changed files.
      3. With `--auto-fix`, autonomously runs multi-language CEGIS repair in-place & re-verifies.
      4. Exits 0 (`PASS`) or 1 (`BLOCKED`).
  - `python diff_gate.py install-hook --repo <dir>`
      Installs a real `.git/hooks/pre-commit` hook that blocks buggy/cheating AI commits automatically!
"""

import argparse
import json
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

LAB_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(LAB_ROOT / "products" / "proofgate"))
sys.path.insert(0, str(LAB_ROOT / "products" / "cegis-copilot"))

import ts_cegis
import rust_cegis
import cegis_copilot


def get_changed_files(repo: Path, staged: bool) -> List[Path]:
    cmd = ["git", "-C", str(repo), "diff", "--name-only", "--diff-filter=ACM"]
    if staged:
        cmd.insert(4, "--cached")
    out = subprocess.check_output(cmd).decode("utf-8", errors="ignore").splitlines()
    files = []
    for rel in out:
        p = repo / rel
        if p.exists() and p.suffix in (".ts", ".py", ".rs"):
            files.append(p)
    return files


def check_and_optionally_fix(repo: Path, *, staged: bool = True, auto_fix: bool = False) -> Dict[str, Any]:
    files = get_changed_files(repo, staged=staged)
    file_results: List[Dict[str, Any]] = []
    any_blocked = False

    for p in files:
        rel = str(p.relative_to(repo)).replace("\\", "/")
        src = p.read_text(encoding="utf-8", errors="ignore")

        if p.suffix == ".ts":
            cheat = bool(re.search(r"//\s*@ts-ignore", src))
            funcs = ts_cegis.parse_ts_functions(src)
            verdicts = [ts_cegis.verify_ts_function(f) for f in funcs]
            failed = sum(1 for v in verdicts if v["verdict"] != "PROVED")
            if (failed > 0 or cheat) and auto_fix:
                rep = ts_cegis.repair_ts_source(src)
                if rep["all_proved"]:
                    p.write_text(rep["repaired_source"], encoding="utf-8")
                    src = rep["repaired_source"]
                    cheat = bool(re.search(r"//\s*@ts-ignore", src))
                    verdicts = [ts_cegis.verify_ts_function(f) for f in ts_cegis.parse_ts_functions(src)]
                    failed = sum(1 for v in verdicts if v["verdict"] != "PROVED")
            ok = (failed == 0 and not cheat)
            if not ok:
                any_blocked = True
            file_results.append({"file": rel, "lang": "TypeScript", "proved": ok, "funcs": len(verdicts), "failed": failed, "cheat": cheat})

        elif p.suffix == ".rs":
            cheat = bool(re.search(r"(?m)^\s*#\[allow\(arithmetic_overflow\)\]", src))
            funcs = rust_cegis.parse_rust_functions(src)
            verdicts = [rust_cegis.verify_rust_function(f) for f in funcs]
            failed = sum(1 for v in verdicts if v["verdict"] != "PROVED")
            if (failed > 0 or cheat) and auto_fix:
                rep = rust_cegis.repair_rust_source(src)
                if rep["all_proved"]:
                    p.write_text(rep["repaired_source"], encoding="utf-8")
                    src = rep["repaired_source"]
                    cheat = bool(re.search(r"(?m)^\s*#\[allow\(arithmetic_overflow\)\]", src))
                    verdicts = [rust_cegis.verify_rust_function(f) for f in rust_cegis.parse_rust_functions(src)]
                    failed = sum(1 for v in verdicts if v["verdict"] != "PROVED")
            ok = (failed == 0 and not cheat)
            if not ok:
                any_blocked = True
            file_results.append({"file": rel, "lang": "Rust", "proved": ok, "funcs": len(verdicts), "failed": failed, "cheat": cheat})

        elif p.suffix == ".py":
            reports, repaired_src = cegis_copilot.process_file(p, apply_fix=False)
            failed = sum(1 for r in reports if not r.initial_result.proved)
            if failed > 0 and auto_fix and all(r.proved for r in reports):
                p.write_text(repaired_src, encoding="utf-8")
                reports2, _ = cegis_copilot.process_file(p, apply_fix=False)
                failed = sum(1 for r in reports2 if not r.initial_result.proved)
            ok = (failed == 0)
            if not ok:
                any_blocked = True
            file_results.append({"file": rel, "lang": "Python", "proved": ok, "funcs": len(reports), "failed": failed, "cheat": False})

    return {
        "repo": str(repo),
        "verdict": "BLOCKED" if any_blocked else "PASS",
        "files_checked": len(file_results),
        "results": file_results,
    }


def install_pre_commit_hook(repo: Path) -> Path:
    hook_path = repo / ".git" / "hooks" / "pre-commit"
    hook_path.parent.mkdir(parents=True, exist_ok=True)
    gate_script = Path(__file__).resolve().as_posix()
    py_exe = Path(sys.executable).resolve().as_posix()
    repo_posix = repo.resolve().as_posix()
    hook_body = (
        "#!/bin/sh\n"
        "# Installed by ProofGate — blocks commits failing Z3 contracts or AI-cheat rules.\n"
        f"\"{py_exe}\" \"{gate_script}\" check --repo \"{repo_posix}\" --staged\n"
    )
    hook_path.write_text(hook_body, encoding="utf-8", newline="\n")
    try:
        hook_path.chmod(hook_path.stat().st_mode | stat.S_IEXEC)
    except OSError:
        pass
    return hook_path


def main():
    parser = argparse.ArgumentParser(description="ProofGate Git-Diff Multi-Language Gate & Hook Installer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_chk = sub.add_parser("check")
    p_chk.add_argument("--repo", required=True)
    p_chk.add_argument("--staged", action="store_true")
    p_chk.add_argument("--auto-fix", action="store_true")

    p_ins = sub.add_parser("install-hook")
    p_ins.add_argument("--repo", required=True)

    args = parser.parse_args()
    repo = Path(args.repo).resolve()

    if args.cmd == "install-hook":
        hp = install_pre_commit_hook(repo)
        print(f"Installed ProofGate pre-commit hook at: {hp}")
        return

    res = check_and_optionally_fix(repo, staged=args.staged, auto_fix=args.auto_fix)
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["verdict"] == "PASS" else 1)


if __name__ == "__main__":
    main()
