"""
End-to-end automated test suite for CEGIS Copilot.

Tests autonomous Z3 diagnosis, CEGIS source repair (body rewrites & minimal
@requires guards), universal Z3 re-proof, Plain-English Rule Sheet generation,
branching lowering, agent_hook.json manifest, and CLI --fix mode.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from cegis_copilot import (
    U64_MAX,
    cegis_repair,
    verify_function,
)

HERE = Path(__file__).resolve().parent


BUGGY_MIDPOINT = '''\
@requires("lo <= hi")
@ensures("lo <= result <= hi")
@ensures("result == (lo + hi) // 2")
def midpoint(lo: int, hi: int) -> int:
    """Compute the midpoint between lo and hi."""
    return (lo + hi) // 2
'''

BUGGY_SUBTRACT = '''\
@ensures("result == a - b")
def safe_subtract(a: int, b: int) -> int:
    """Subtract b from a without underflow."""
    return a - b
'''

BUGGY_DIVIDE = '''\
@ensures("result == total // count")
def average_share(total: int, count: int) -> int:
    """Split total evenly across count recipients."""
    return total // count
'''

BUGGY_WITHDRAW = '''\
@ensures("result == balance - amount")
@ensures("result >= 0")
def withdraw(balance: int, amount: int) -> int:
    """Withdraw amount from an account balance without going negative."""
    return balance - amount
'''

BRANCHING_ABS_DIFF = '''\
@ensures("result >= 0")
def abs_diff(a: int, b: int) -> int:
    if a >= b:
        return a - b
    else:
        return b - a
'''


def test_no_eval_in_cegis_copilot() -> None:
    """Verify cegis_copilot.py never calls eval() or exec()."""
    src = (HERE / "cegis_copilot.py").read_text(encoding="utf-8")
    tree = ast.parse(src, mode="exec")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in ("eval", "exec"), (
                f"Forbidden call to {node.func.id}() found in cegis_copilot.py"
            )


def test_repair_overflowing_midpoint() -> None:
    report = cegis_repair(BUGGY_MIDPOINT)

    assert not report.initial_result.proved, "Buggy midpoint should initially fail Z3 proof"
    assert any(f.kind == "overflow" for f in report.initial_result.failures), (
        f"Expected overflow failure, got: {report.initial_result.failures}"
    )

    cex = report.initial_result.failures[0].counterexample
    assert cex["lo"] + cex["hi"] > U64_MAX, f"Counterexample must trigger u64 overflow: {cex}"

    assert report.repaired and report.proved, "Midpoint must be auto-repaired and universally proved"
    assert report.patches_applied[0].strategy == "body_rewrite"
    assert "lo + (hi - lo) // 2" in report.final_source
    assert verify_function(report.final_source).proved
    assert "PROVED UNIVERSALLY" in report.rule_sheet
    assert "10-SECOND HUMAN SIGN-OFF" in report.rule_sheet
    print(report.rule_sheet)


def test_repair_unguarded_subtraction() -> None:
    report = cegis_repair(BUGGY_SUBTRACT)

    assert not report.initial_result.proved
    assert any(f.kind == "underflow" for f in report.initial_result.failures)
    cex = report.initial_result.failures[0].counterexample
    assert cex["a"] < cex["b"], f"Counterexample must trigger underflow: {cex}"

    assert report.repaired and report.proved
    assert report.patches_applied[0].strategy == "requires_guard"
    assert '@requires("a >= b")' in report.final_source
    assert verify_function(report.final_source).proved
    assert "PROVED UNIVERSALLY" in report.rule_sheet
    print(report.rule_sheet)


def test_repair_div_by_zero() -> None:
    report = cegis_repair(BUGGY_DIVIDE)

    assert not report.initial_result.proved
    assert any(f.kind == "div_by_zero" for f in report.initial_result.failures)
    cex = report.initial_result.failures[0].counterexample
    assert cex["count"] == 0, f"Counterexample must have count == 0: {cex}"

    assert report.repaired and report.proved
    assert report.patches_applied[0].strategy == "requires_guard"
    assert '@requires("count > 0")' in report.final_source
    assert verify_function(report.final_source).proved
    assert "PROVED UNIVERSALLY" in report.rule_sheet
    print(report.rule_sheet)


def test_repair_negative_balance_withdrawal() -> None:
    report = cegis_repair(BUGGY_WITHDRAW)

    assert not report.initial_result.proved
    assert any(f.kind == "underflow" for f in report.initial_result.failures)
    cex = report.initial_result.failures[0].counterexample
    assert cex["balance"] < cex["amount"], f"Counterexample must overdraw account: {cex}"

    assert report.repaired and report.proved
    assert report.patches_applied[0].strategy == "requires_guard"
    assert '@requires("balance >= amount")' in report.final_source
    assert verify_function(report.final_source).proved
    assert "PROVED UNIVERSALLY" in report.rule_sheet
    print(report.rule_sheet)


def test_branching_function_verification() -> None:
    res = verify_function(BRANCHING_ABS_DIFF)
    assert res.proved, f"Branching abs_diff should verify cleanly: {res.failures}"


def test_agent_hook_manifest() -> None:
    hook_path = HERE / "agent_hook.json"
    assert hook_path.exists(), "agent_hook.json must exist"
    data = json.loads(hook_path.read_text(encoding="utf-8"))
    for host in ("claude_code", "cursor", "antigravity"):
        assert host in data, f"Missing {host} hook config in agent_hook.json"
    assert "cegis_copilot.py" in hook_path.read_text(encoding="utf-8")


def test_cli_end_to_end_fix_all_four() -> None:
    combined = "\n\n".join([
        "from cegis_copilot import requires, ensures",
        BUGGY_MIDPOINT,
        BUGGY_SUBTRACT,
        BUGGY_DIVIDE,
        BUGGY_WITHDRAW,
    ])
    with tempfile.TemporaryDirectory() as tmpdir:
        target = Path(tmpdir) / "buggy_suite.py"
        target.write_text(combined, encoding="utf-8")

        proc = subprocess.run(
            [sys.executable, str(HERE / "cegis_copilot.py"), str(target), "--fix", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"CLI failed (rc={proc.returncode}):\n{proc.stderr}\n{proc.stdout}"
        payload = json.loads(proc.stdout)
        assert payload["all_proved"] is True
        assert len(payload["functions"]) == 4
        assert all(fn["proved"] and fn["repaired"] for fn in payload["functions"])

        # Re-running without --fix on the patched file must pass with 0 repairs needed
        proc2 = subprocess.run(
            [sys.executable, str(HERE / "cegis_copilot.py"), str(target), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc2.returncode == 0
        payload2 = json.loads(proc2.stdout)
        assert payload2["all_proved"] is True
        assert all(fn["proved"] and not fn["repaired"] for fn in payload2["functions"])


def main() -> int:
    tests = [
        ("No eval/exec in cegis_copilot.py", test_no_eval_in_cegis_copilot),
        ("Repair 1/4: Overflowing midpoint (lo + hi) // 2", test_repair_overflowing_midpoint),
        ("Repair 2/4: Unguarded subtraction a - b", test_repair_unguarded_subtraction),
        ("Repair 3/4: Div-by-zero total // count", test_repair_div_by_zero),
        ("Repair 4/4: Negative-balance withdrawal balance - amount", test_repair_negative_balance_withdrawal),
        ("Branching if/else Z3 lowering", test_branching_function_verification),
        ("Drop-in agent_hook.json manifest", test_agent_hook_manifest),
        ("CLI --fix --json end-to-end (4/4 repaired & re-proved)", test_cli_end_to_end_fix_all_four),
    ]

    passed = 0
    for name, fn in tests:
        print(f"\n>>> Running: {name}")
        fn()
        print(f"    [PASS] {name}")
        passed += 1

    print(f"\nALL {passed}/{len(tests)} TESTS PASSED — 4/4 BUGGY FUNCTIONS AUTO-REPAIRED & UNIVERSALLY PROVED IN Z3.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
