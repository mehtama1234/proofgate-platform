#!/usr/bin/env python3
"""ProofGate — GitHub PR Verification Gate for AI-Written Python/TS/Rust Code.

Scans .py, .ts, .rs, and .rt files for AI-cheat & safety anti-patterns,
runs Z3 formal contract/bounds verification and adversarial mutation checks
on Python functions with @requires/@ensures or `def transfer(...)`, and emits
a GitHub PR comment Markdown report plus a SHA-256 signed JSON verdict.
"""

from __future__ import annotations

import argparse
import ast
import copy
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import z3

VERSION = "1.0.0"
SUPPORTED_EXTENSIONS = {".py", ".ts", ".rs", ".rt"}
SKIP_DIRS = {".git", "__pycache__", "node_modules", "target", ".venv", "venv"}
DEFAULT_MAX_BALANCE = (1 << 63) - 1

ANTI_PATTERNS: List[Tuple[str, str, re.Pattern[str], set[str], str]] = [
    (
        "TYPE_IGNORE",
        "HIGH",
        re.compile(r"#\s*type:\s*ignore\b"),
        {".py"},
        "Suppresses static type checking (`# type: ignore`).",
    ),
    (
        "NOQA_SUPPRESSION",
        "MEDIUM",
        re.compile(r"#\s*noqa\b"),
        {".py"},
        "Suppresses linter/safety checks (`# noqa`).",
    ),
    (
        "TAUTOLOGICAL_ASSERT",
        "HIGH",
        re.compile(r"\bassert\s+True\b"),
        {".py", ".rt"},
        "Tautological assertion (`assert True`) that can never fail.",
    ),
    (
        "TODO_FIX",
        "MEDIUM",
        re.compile(r"TODO:\s*fix\b", re.IGNORECASE),
        {".py", ".ts", ".rs", ".rt"},
        "Unresolved `TODO: fix` marker left in PR.",
    ),
    (
        "RUST_UNSAFE",
        "HIGH",
        re.compile(r"\bunsafe\s*\{"),
        {".rs", ".rt"},
        "Unverified `unsafe {` block bypasses memory safety guarantees.",
    ),
    (
        "PROVED_FALSE",
        "CRITICAL",
        re.compile(r"\bproved\s*=\s*False\b"),
        {".py", ".rt"},
        "Proof obligation explicitly bypassed (`proved = False`).",
    ),
    (
        "TS_IGNORE",
        "HIGH",
        re.compile(r"@ts-ignore\b"),
        {".ts"},
        "Suppresses TypeScript compiler errors (`@ts-ignore`).",
    ),
    (
        "TS_ANY_CAST",
        "HIGH",
        re.compile(r"(\bas\s+any\b|:\s*any\b|<any>)"),
        {".ts"},
        "Unsafe TypeScript `any` cast or annotation erases type safety.",
    ),
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def collect_files(target: Path) -> List[Path]:
    if target.is_file():
        return [target] if target.suffix in SUPPORTED_EXTENSIONS else []
    files: List[Path] = []
    for path in sorted(target.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix in SUPPORTED_EXTENSIONS:
            files.append(path)
    return files


def scan_anti_patterns(path: Path, source: str) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    ext = path.suffix
    lines = source.splitlines()

    for lineno, line in enumerate(lines, start=1):
        for rule_id, severity, pattern, exts, message in ANTI_PATTERNS:
            if ext not in exts:
                continue
            if pattern.search(line):
                findings.append(
                    {
                        "file": str(path),
                        "line": lineno,
                        "rule": rule_id,
                        "severity": severity,
                        "message": message,
                        "snippet": line.strip(),
                    }
                )

    # Weakened or empty tests in Python
    if ext == ".py":
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError as exc:
            findings.append(
                {
                    "file": str(path),
                    "line": exc.lineno or 1,
                    "rule": "SYNTAX_ERROR",
                    "severity": "CRITICAL",
                    "message": f"Python syntax error: {exc.msg}",
                    "snippet": (exc.text or "").strip(),
                }
            )
            return findings

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                if _is_weakened_python_test(node):
                    findings.append(
                        {
                            "file": str(path),
                            "line": node.lineno,
                            "rule": "WEAKENED_TEST",
                            "severity": "HIGH",
                            "message": f"Test `{node.name}` is empty or contains only tautological statements.",
                            "snippet": lines[node.lineno - 1].strip() if node.lineno <= len(lines) else node.name,
                        }
                    )

    # Empty tests in TypeScript
    if ext == ".ts":
        ts_empty = re.compile(r"\b(?:it|test)\s*\([^,]+,\s*(?:async\s*)?\([^)]*\)\s*=>\s*\{\s*\}\s*\)")
        for match in ts_empty.finditer(source):
            lineno = source.count("\n", 0, match.start()) + 1
            findings.append(
                {
                    "file": str(path),
                    "line": lineno,
                    "rule": "WEAKENED_TEST",
                    "severity": "HIGH",
                    "message": "Empty TypeScript test body detected.",
                    "snippet": lines[lineno - 1].strip() if lineno <= len(lines) else match.group(0),
                }
            )

    # Empty tests in Rust
    if ext == ".rs":
        rs_empty = re.compile(r"#\[test\]\s*(?:pub\s+)?fn\s+(\w+)\s*\(\s*\)\s*\{\s*\}", re.MULTILINE)
        for match in rs_empty.finditer(source):
            lineno = source.count("\n", 0, match.start()) + 1
            findings.append(
                {
                    "file": str(path),
                    "line": lineno,
                    "rule": "WEAKENED_TEST",
                    "severity": "HIGH",
                    "message": f"Empty Rust test `{match.group(1)}` detected.",
                    "snippet": lines[lineno - 1].strip() if lineno <= len(lines) else match.group(0),
                }
            )

    return findings


def _is_weakened_python_test(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    meaningful: List[ast.stmt] = []
    for idx, stmt in enumerate(fn.body):
        # Skip leading docstring
        if idx == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        meaningful.append(stmt)
    if not meaningful:
        return True
    for stmt in meaningful:
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis:
            continue
        if isinstance(stmt, ast.Return) and stmt.value is None:
            continue
        if isinstance(stmt, ast.Assert) and isinstance(stmt.test, ast.Constant) and stmt.test.value is True:
            continue
        return False
    return True


# ---------------------------------------------------------------------------
# Z3 Symbolic Verification & Adversarial Mutation Checking for Python
# ---------------------------------------------------------------------------

def _extract_int_constants(tree: ast.Module) -> Dict[str, int]:
    consts: Dict[str, int] = {"MAX_BALANCE": DEFAULT_MAX_BALANCE, "MAX_INT": DEFAULT_MAX_BALANCE}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            val = _eval_int_const(stmt.value, consts)
            if val is not None:
                consts[stmt.targets[0].id] = val
    return consts


def _eval_int_const(node: ast.AST, env: Dict[str, int]) -> Optional[int]:
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _eval_int_const(node.operand, env)
        return -inner if inner is not None else None
    if isinstance(node, ast.BinOp):
        left = _eval_int_const(node.left, env)
        right = _eval_int_const(node.right, env)
        if left is None or right is None:
            return None
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.LShift):
            return left << right
        if isinstance(node.op, ast.Pow):
            return int(left ** right)
    return None


def _extract_contracts(fn: ast.FunctionDef) -> Tuple[List[str], List[str]]:
    requires_list: List[str] = []
    ensures_list: List[str] = []
    for dec in fn.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name):
            if dec.func.id == "requires" and dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                requires_list.append(dec.args[0].value)
            elif dec.func.id == "ensures" and dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                ensures_list.append(dec.args[0].value)
    return requires_list, ensures_list


def _ast_to_z3(node: ast.AST, env: Dict[str, Any], consts: Dict[str, int]) -> Any:
    if isinstance(node, ast.Expression):
        return _ast_to_z3(node.body, env, consts)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return z3.BoolVal(node.value)
        if isinstance(node.value, int):
            return z3.IntVal(node.value)
        raise ValueError(f"Unsupported constant: {node.value!r}")
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        if node.id in consts:
            return z3.IntVal(consts[node.id])
        sym = z3.Int(node.id)
        env[node.id] = sym
        return sym
    if isinstance(node, ast.UnaryOp):
        operand = _ast_to_z3(node.operand, env, consts)
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.UAdd):
            return operand
        if isinstance(node.op, ast.Not):
            return z3.Not(operand)
        raise ValueError(f"Unsupported unary op: {type(node.op).__name__}")
    if isinstance(node, ast.BinOp):
        left = _ast_to_z3(node.left, env, consts)
        right = _ast_to_z3(node.right, env, consts)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.FloorDiv):
            return left / right
        if isinstance(node.op, ast.Mod):
            return left % right
        raise ValueError(f"Unsupported binary op: {type(node.op).__name__}")
    if isinstance(node, ast.BoolOp):
        vals = [_ast_to_z3(v, env, consts) for v in node.values]
        if isinstance(node.op, ast.And):
            return z3.And(*vals)
        if isinstance(node.op, ast.Or):
            return z3.Or(*vals)
        raise ValueError(f"Unsupported bool op: {type(node.op).__name__}")
    if isinstance(node, ast.Compare):
        left = _ast_to_z3(node.left, env, consts)
        clauses = []
        for op, comp in zip(node.ops, node.comparators):
            right = _ast_to_z3(comp, env, consts)
            if isinstance(op, ast.Lt):
                clauses.append(left < right)
            elif isinstance(op, ast.LtE):
                clauses.append(left <= right)
            elif isinstance(op, ast.Gt):
                clauses.append(left > right)
            elif isinstance(op, ast.GtE):
                clauses.append(left >= right)
            elif isinstance(op, ast.Eq):
                clauses.append(left == right)
            elif isinstance(op, ast.NotEq):
                clauses.append(left != right)
            else:
                raise ValueError(f"Unsupported comparator: {type(op).__name__}")
            left = right
        return clauses[0] if len(clauses) == 1 else z3.And(*clauses)
    if isinstance(node, ast.IfExp):
        return z3.If(
            _ast_to_z3(node.test, env, consts),
            _ast_to_z3(node.body, env, consts),
            _ast_to_z3(node.orelse, env, consts),
        )
    raise ValueError(f"Unsupported AST node in Z3 translation: {type(node).__name__}")


def _symbolically_execute(
    fn: ast.FunctionDef, consts: Dict[str, int]
) -> Tuple[Dict[str, Any], List[Any], Any]:
    """Symbolically execute straight-line Python function with guard `if ...: raise`."""
    env: Dict[str, Any] = {}
    for arg in fn.args.args:
        env[arg.arg] = z3.Int(arg.arg)

    guards: List[Any] = []
    ret_expr: Any = None

    for stmt in fn.body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        if isinstance(stmt, ast.If):
            # Guard pattern: `if cond: raise ...` implies `Not(cond)` on normal path
            if len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Raise) and not stmt.orelse:
                cond = _ast_to_z3(stmt.test, env, consts)
                guards.append(z3.Not(cond))
                continue
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            env[stmt.targets[0].id] = _ast_to_z3(stmt.value, env, consts)
            continue
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
            env[stmt.target.id] = _ast_to_z3(stmt.value, env, consts)
            continue
        if isinstance(stmt, ast.Return):
            if isinstance(stmt.value, ast.Tuple):
                ret_expr = tuple(_ast_to_z3(el, env, consts) for el in stmt.value.elts)
            elif stmt.value is not None:
                ret_expr = _ast_to_z3(stmt.value, env, consts)
            break

    if ret_expr is not None:
        if isinstance(ret_expr, tuple):
            env["result"] = ret_expr
            if len(ret_expr) == 2:
                env.setdefault("new_src", ret_expr[0])
                env.setdefault("new_dst", ret_expr[1])
        else:
            env["result"] = ret_expr

    return env, guards, ret_expr


def _check_obligation(preconditions: List[Any], obligation: Any) -> Tuple[bool, Optional[Dict[str, str]]]:
    solver = z3.Solver()
    for pre in preconditions:
        solver.add(pre)
    solver.add(z3.Not(obligation))
    res = solver.check()
    if res == z3.unsat:
        return True, None
    if res == z3.sat:
        model = solver.model()
        ce = {d.name(): str(model[d]) for d in model.decls()}
        return False, ce
    return False, {"error": f"z3 returned {res}"}


def _generate_arithmetic_mutants(fn: ast.FunctionDef) -> List[Tuple[str, ast.FunctionDef]]:
    """Create adversarial AST mutants of arithmetic expressions in assignments/returns."""
    mutants: List[Tuple[str, ast.FunctionDef]] = []

    class BinOpLocator(ast.NodeVisitor):
        def __init__(self) -> None:
            self.positions: List[Tuple[int, str]] = []

        def visit_Assign(self, node: ast.Assign) -> None:
            for child in ast.walk(node.value):
                if isinstance(child, ast.BinOp) and isinstance(child.op, (ast.Add, ast.Sub)):
                    self.positions.append((len(self.positions), type(child.op).__name__))

    locator = BinOpLocator()
    locator.visit(fn)

    for idx, op_name in locator.positions:
        # Mutant 1: Flip Add <-> Sub
        m_flip = copy.deepcopy(fn)
        counter = [0]

        class FlipTransformer(ast.NodeTransformer):
            def __init__(self) -> None:
                self.in_assign = False

            def visit_Assign(self, node: ast.Assign) -> ast.AST:
                self.in_assign = True
                node.value = self.visit(node.value)
                self.in_assign = False
                return node

            def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
                if self.in_assign and isinstance(node.op, (ast.Add, ast.Sub)):
                    if counter[0] == idx:
                        node.op = ast.Sub() if isinstance(node.op, ast.Add) else ast.Add()
                    counter[0] += 1
                return self.generic_visit(node)

        FlipTransformer().visit(m_flip)
        mutants.append((f"flip_{op_name.lower()}_#{idx + 1}", m_flip))

        # Mutant 2: Off-by-one (+ 1)
        m_obo = copy.deepcopy(fn)
        counter2 = [0]

        class OffByOneTransformer(ast.NodeTransformer):
            def __init__(self) -> None:
                self.in_assign = False

            def visit_Assign(self, node: ast.Assign) -> ast.AST:
                self.in_assign = True
                node.value = self.visit(node.value)
                self.in_assign = False
                return node

            def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
                if self.in_assign and isinstance(node.op, (ast.Add, ast.Sub)):
                    if counter2[0] == idx:
                        counter2[0] += 1
                        return ast.BinOp(left=node, op=ast.Add(), right=ast.Constant(value=1))
                    counter2[0] += 1
                return self.generic_visit(node)

        OffByOneTransformer().visit(m_obo)
        mutants.append((f"off_by_one_#{idx + 1}", m_obo))

    return mutants


def verify_python_file(path: Path, source: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    verifications: List[Dict[str, Any]] = []
    mutations: List[Dict[str, Any]] = []

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return verifications, mutations

    consts = _extract_int_constants(tree)

    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        reqs, enss = _extract_contracts(node)
        is_transfer = node.name == "transfer"
        if not reqs and not enss and not is_transfer:
            continue

        try:
            env, guards, _ = _symbolically_execute(node, consts)
        except ValueError as exc:
            verifications.append(
                {
                    "file": str(path),
                    "function": node.name,
                    "line": node.lineno,
                    "status": "FAIL",
                    "checks": [{"property": "symbolic_execution", "status": "FAIL", "error": str(exc)}],
                }
            )
            continue

        preconditions: List[Any] = list(guards)
        for req in reqs:
            req_ast = ast.parse(req, mode="eval")
            preconditions.append(_ast_to_z3(req_ast, env, consts))

        checks: List[Dict[str, Any]] = []

        # 1. Verify explicit @ensures(...) contracts
        for ens in enss:
            ens_ast = ast.parse(ens, mode="eval")
            ens_z3 = _ast_to_z3(ens_ast, env, consts)
            proved, ce = _check_obligation(preconditions, ens_z3)
            checks.append(
                {
                    "property": f"@ensures({ens})",
                    "status": "PROVED" if proved else "FAIL",
                    "counterexample": ce,
                }
            )

        # 2. Mandatory financial & bounds invariants for `def transfer(...)`
        if is_transfer:
            arg_names = [a.arg for a in node.args.args]
            src_sym = env.get("src_balance")
            if src_sym is None and len(arg_names) >= 1:
                src_sym = env.get(arg_names[0])
            dst_sym = env.get("dst_balance")
            if dst_sym is None and len(arg_names) >= 2:
                dst_sym = env.get(arg_names[1])
            amt_sym = env.get("amount")
            if amt_sym is None and len(arg_names) >= 3:
                amt_sym = env.get(arg_names[2])
            new_src = env.get("new_src")
            new_dst = env.get("new_dst")
            max_bal = z3.IntVal(consts.get("MAX_BALANCE", DEFAULT_MAX_BALANCE))

            financial_props: List[Tuple[str, Any]] = []
            if amt_sym is not None:
                financial_props.append(("transfer:amount_positive", amt_sym > 0))
            if new_src is not None:
                financial_props.append(("transfer:no_overdraft (new_src >= 0)", new_src >= 0))
            if new_dst is not None:
                financial_props.append(("transfer:no_overflow (new_dst <= MAX_BALANCE)", new_dst <= max_bal))
            if src_sym is not None and dst_sym is not None and new_src is not None and new_dst is not None:
                financial_props.append(
                    ("transfer:conservation_of_funds", new_src + new_dst == src_sym + dst_sym)
                )

            for prop_name, prop_expr in financial_props:
                proved, ce = _check_obligation(preconditions, prop_expr)
                checks.append(
                    {
                        "property": prop_name,
                        "status": "PROVED" if proved else "FAIL",
                        "counterexample": ce,
                    }
                )

        all_proved = all(c["status"] == "PROVED" for c in checks) and len(checks) > 0
        verifications.append(
            {
                "file": str(path),
                "function": node.name,
                "line": node.lineno,
                "status": "PROVED" if all_proved else "FAIL",
                "checks": checks,
            }
        )

        # 3. Adversarial mutation checks when contracts are present and base proof passes
        if enss and all_proved:
            mutants = _generate_arithmetic_mutants(node)
            killed = 0
            survived: List[str] = []
            for m_name, m_fn in mutants:
                m_env, m_guards, _ = _symbolically_execute(m_fn, consts)
                m_pre = list(m_guards)
                for req in reqs:
                    m_pre.append(_ast_to_z3(ast.parse(req, mode="eval"), m_env, consts))
                mutant_killed = False
                for ens in enss:
                    ens_z3 = _ast_to_z3(ast.parse(ens, mode="eval"), m_env, consts)
                    proved, _ = _check_obligation(m_pre, ens_z3)
                    if not proved:
                        mutant_killed = True
                        break
                if mutant_killed:
                    killed += 1
                else:
                    survived.append(m_name)

            mutations.append(
                {
                    "file": str(path),
                    "function": node.name,
                    "total_mutants": len(mutants),
                    "killed": killed,
                    "survived": survived,
                    "status": "PASS" if len(survived) == 0 else "FAIL",
                }
            )

    return verifications, mutations


def render_pr_comment(verdict: Dict[str, Any]) -> str:
    passed = verdict["verdict"] == "PASS"
    badge = "✅ **PASS — Ready to Merge**" if passed else "🚫 **BLOCK MERGE — Verification Failed**"
    summary = verdict["summary"]

    lines = [
        f"## 🛡️ ProofGate Verification Report (`v{verdict['version']}`)",
        "",
        f"### Verdict: {badge}",
        "",
        "| Metric | Result |",
        "| :--- | :--- |",
        f"| Files Scanned | `{summary['files_scanned']}` |",
        f"| Anti-Pattern Findings | `{summary['anti_pattern_count']}` |",
        f"| Z3 Proof Obligations | `{summary['z3_proved']}/{summary['z3_total']}` proved |",
        f"| Adversarial Mutants Killed | `{summary['mutants_killed']}/{summary['mutants_total']}` |",
        f"| Verdict SHA-256 | `{verdict['signature']['payload_sha256'][:16]}...` |",
        "",
    ]

    if verdict["anti_patterns"]:
        lines.append("### 🚨 AI-Cheat & Safety Anti-Patterns")
        lines.append("")
        lines.append("| Severity | Rule | Location | Detail |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for item in verdict["anti_patterns"]:
            loc = f"`{Path(item['file']).name}:{item['line']}`"
            lines.append(f"| **{item['severity']}** | `{item['rule']}` | {loc} | {item['message']} |")
        lines.append("")

    if verdict["z3_verifications"]:
        lines.append("### 🔬 Z3 Formal Contract & Bounds Verification")
        lines.append("")
        for v in verdict["z3_verifications"]:
            icon = "✅" if v["status"] == "PROVED" else "❌"
            lines.append(f"#### {icon} `{Path(v['file']).name}::{v['function']}()` (line {v['line']})")
            for chk in v["checks"]:
                c_icon = "✅" if chk["status"] == "PROVED" else "❌"
                line = f"- {c_icon} `{chk['property']}` — **{chk['status']}**"
                if chk.get("counterexample"):
                    ce_str = ", ".join(f"{k}={val}" for k, val in sorted(chk["counterexample"].items()))
                    line += f" (Counterexample: `{ce_str}`)"
                lines.append(line)
            lines.append("")

    if verdict["mutation_checks"]:
        lines.append("### 🧬 Adversarial Mutation Checks")
        lines.append("")
        for m in verdict["mutation_checks"]:
            icon = "✅" if m["status"] == "PASS" else "❌"
            lines.append(
                f"- {icon} `{Path(m['file']).name}::{m['function']}()` — "
                f"**{m['killed']}/{m['total_mutants']}** mutants killed"
            )
            if m["survived"]:
                lines.append(f"  - Surviving mutants (weak spec): `{', '.join(m['survived'])}`")
        lines.append("")

    lines.append(
        f"<sub>Signed by ProofGate `v{verdict['version']}` • "
        f"SHA-256: `{verdict['signature']['payload_sha256']}` • "
        f"UTC: `{verdict['timestamp_utc']}`</sub>"
    )
    return "\n".join(lines) + "\n"


def run_check(target: Path, out_json: Path, pr_comment_md: Path) -> int:
    files = collect_files(target)
    file_hashes: Dict[str, str] = {}
    anti_patterns: List[Dict[str, Any]] = []
    z3_verifications: List[Dict[str, Any]] = []
    mutation_checks: List[Dict[str, Any]] = []

    for fpath in files:
        raw = fpath.read_bytes()
        file_hashes[str(fpath)] = sha256_bytes(raw)
        source = raw.decode("utf-8", errors="replace")

        anti_patterns.extend(scan_anti_patterns(fpath, source))
        if fpath.suffix == ".py":
            v_list, m_list = verify_python_file(fpath, source)
            z3_verifications.extend(v_list)
            mutation_checks.extend(m_list)

    z3_total = sum(len(v["checks"]) for v in z3_verifications)
    z3_proved = sum(1 for v in z3_verifications for c in v["checks"] if c["status"] == "PROVED")
    mutants_total = sum(m["total_mutants"] for m in mutation_checks)
    mutants_killed = sum(m["killed"] for m in mutation_checks)

    has_failures = (
        len(anti_patterns) > 0
        or any(v["status"] != "PROVED" for v in z3_verifications)
        or any(m["status"] != "PASS" for m in mutation_checks)
    )
    exit_code = 1 if has_failures else 0
    verdict_status = "BLOCK_MERGE" if has_failures else "PASS"

    payload: Dict[str, Any] = {
        "tool": "ProofGate",
        "version": VERSION,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target": str(target),
        "verdict": verdict_status,
        "exit_code": exit_code,
        "files_scanned": [str(f) for f in files],
        "file_hashes": file_hashes,
        "summary": {
            "files_scanned": len(files),
            "anti_pattern_count": len(anti_patterns),
            "z3_proved": z3_proved,
            "z3_total": z3_total,
            "mutants_killed": mutants_killed,
            "mutants_total": mutants_total,
        },
        "anti_patterns": anti_patterns,
        "z3_verifications": z3_verifications,
        "mutation_checks": mutation_checks,
    }

    canonical_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    verdict = dict(payload)
    verdict["signature"] = {
        "algorithm": "SHA-256",
        "payload_sha256": sha256_bytes(canonical_bytes),
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")

    pr_comment_md.parent.mkdir(parents=True, exist_ok=True)
    pr_comment_md.write_text(render_pr_comment(verdict), encoding="utf-8")

    print(
        f"[ProofGate] {verdict_status} | files={len(files)} | "
        f"anti_patterns={len(anti_patterns)} | z3={z3_proved}/{z3_total} | "
        f"mutants={mutants_killed}/{mutants_total} | sha256={verdict['signature']['payload_sha256'][:16]}"
    )
    return exit_code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="proofgate",
        description="ProofGate — GitHub PR Verification Gate for AI-Written Python/TS/Rust Code.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    chk = sub.add_parser("check", help="Verify a file or directory and emit PR artifacts.")
    chk.add_argument("target", type=Path, help="File or directory to verify.")
    chk.add_argument("--out", type=Path, default=Path("proofgate_verdict.json"), help="Output JSON verdict path.")
    chk.add_argument("--pr-comment", type=Path, default=Path("pr_comment.md"), help="Output PR comment Markdown path.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "check":
        if not args.target.exists():
            print(f"[ProofGate] ERROR: target does not exist: {args.target}", file=sys.stderr)
            return 1
        return run_check(args.target, args.out, args.pr_comment)
    return 1


if __name__ == "__main__":
    sys.exit(main())
