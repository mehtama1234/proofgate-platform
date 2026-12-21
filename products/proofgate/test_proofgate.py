#!/usr/bin/env python3
"""Automated test suite for ProofGate."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLI = ROOT / "proofgate.py"
CLEAN_EXAMPLE = ROOT / "examples" / "clean_transfer.py"
CHEATING_EXAMPLE = ROOT / "examples" / "cheating_pr.py"


def run_cli(target: Path, out_json: Path, pr_md: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(CLI),
            "check",
            str(target),
            "--out",
            str(out_json),
            "--pr-comment",
            str(pr_md),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def verify_signature(verdict: dict) -> None:
    sig = verdict["signature"]
    assert sig["algorithm"] == "SHA-256"
    payload = {k: v for k, v in verdict.items() if k != "signature"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected = hashlib.sha256(canonical).hexdigest()
    assert sig["payload_sha256"] == expected, f"Signature mismatch: {sig['payload_sha256']} != {expected}"


def test_clean_pr_passes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out_json = Path(tmp) / "verdict_clean.json"
        pr_md = Path(tmp) / "pr_clean.md"
        res = run_cli(CLEAN_EXAMPLE, out_json, pr_md)

        assert res.returncode == 0, f"Expected exit 0, got {res.returncode}\n{res.stdout}\n{res.stderr}"
        assert out_json.exists(), "Verdict JSON was not created"
        assert pr_md.exists(), "PR comment Markdown was not created"

        verdict = json.loads(out_json.read_text(encoding="utf-8"))
        verify_signature(verdict)
        assert verdict["verdict"] == "PASS"
        assert verdict["exit_code"] == 0
        assert verdict["summary"]["anti_pattern_count"] == 0
        assert verdict["summary"]["z3_total"] >= 9
        assert verdict["summary"]["z3_proved"] == verdict["summary"]["z3_total"]
        assert verdict["summary"]["mutants_total"] >= 4
        assert verdict["summary"]["mutants_killed"] == verdict["summary"]["mutants_total"]

        md = pr_md.read_text(encoding="utf-8")
        assert "PASS — Ready to Merge" in md
        assert verdict["signature"]["payload_sha256"] in md


def test_cheating_pr_blocked() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out_json = Path(tmp) / "verdict_cheat.json"
        pr_md = Path(tmp) / "pr_cheat.md"
        res = run_cli(CHEATING_EXAMPLE, out_json, pr_md)

        assert res.returncode == 1, f"Expected exit 1, got {res.returncode}\n{res.stdout}\n{res.stderr}"
        assert out_json.exists(), "Verdict JSON was not created"
        assert pr_md.exists(), "PR comment Markdown was not created"

        verdict = json.loads(out_json.read_text(encoding="utf-8"))
        verify_signature(verdict)
        assert verdict["verdict"] == "BLOCK_MERGE"
        assert verdict["exit_code"] == 1

        rules = {item["rule"] for item in verdict["anti_patterns"]}
        assert "TYPE_IGNORE" in rules, f"Missing TYPE_IGNORE in {rules}"
        assert "TAUTOLOGICAL_ASSERT" in rules, f"Missing TAUTOLOGICAL_ASSERT in {rules}"
        assert "WEAKENED_TEST" in rules, f"Missing WEAKENED_TEST in {rules}"
        assert "TODO_FIX" in rules, f"Missing TODO_FIX in {rules}"

        # Confirm Z3 caught the missing overflow check with a concrete counterexample
        z3_checks = verdict["z3_verifications"][0]["checks"]
        overflow_checks = [c for c in z3_checks if "no_overflow" in c["property"]]
        assert len(overflow_checks) == 1
        assert overflow_checks[0]["status"] == "FAIL"
        assert overflow_checks[0]["counterexample"] is not None

        md = pr_md.read_text(encoding="utf-8")
        assert "BLOCK MERGE" in md
        assert "Counterexample" in md


def test_multi_language_anti_patterns() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        (tmp_dir / "bad.ts").write_text(
            "// @ts-ignore\nconst x: any = data as any;\nit('noop', () => {});\n",
            encoding="utf-8",
        )
        (tmp_dir / "bad.rs").write_text(
            "fn danger() { unsafe { std::ptr::null::<u8>(); } }\n#[test]\nfn empty_test() {}\n",
            encoding="utf-8",
        )
        (tmp_dir / "bad.rt").write_text(
            "proved = False\n",
            encoding="utf-8",
        )
        (tmp_dir / "bad_noqa.py").write_text(
            "x = 1  # noqa\n",
            encoding="utf-8",
        )

        out_json = tmp_dir / "verdict_multi.json"
        pr_md = tmp_dir / "pr_multi.md"
        res = run_cli(tmp_dir, out_json, pr_md)

        assert res.returncode == 1
        verdict = json.loads(out_json.read_text(encoding="utf-8"))
        verify_signature(verdict)
        rules = {item["rule"] for item in verdict["anti_patterns"]}
        for expected_rule in {
            "TS_IGNORE",
            "TS_ANY_CAST",
            "RUST_UNSAFE",
            "PROVED_FALSE",
            "NOQA_SUPPRESSION",
            "WEAKENED_TEST",
        }:
            assert expected_rule in rules, f"Missing {expected_rule} in {rules}"


def main() -> int:
    tests = [
        test_clean_pr_passes,
        test_cheating_pr_blocked,
        test_multi_language_anti_patterns,
    ]
    for fn in tests:
        fn()
        print(f"PASS: {fn.__name__}")
    print(f"\nAll {len(tests)} ProofGate tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
