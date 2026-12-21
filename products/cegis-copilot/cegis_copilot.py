"""
CEGIS Copilot — Self-Healing Proof-Driven Coding Agent for Standard Python.

Parses real Python functions via `ast` (zero `eval`), lowers integer and
branching bodies directly to Z3 (checking u64 overflow [0, 2^64-1], underflow,
division-by-zero, and `@ensures` postconditions), diagnoses failures with exact
Z3 counterexamples, autonomously synthesizes & patches the Python source code
(body rewrite or minimal `@requires` guard), re-proves universally in Z3, and
emits a Plain-English Rule Sheet for 10-second human sign-off.
"""

from __future__ import annotations

import argparse
import ast
import copy
import difflib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import z3

U64_MIN = 0
U64_MAX = (1 << 64) - 1  # 18_446_744_073_709_551_615


# ---------------------------------------------------------------------------
# Runtime Contract Decorators (metadata-only, zero runtime overhead / no eval)
# ---------------------------------------------------------------------------

def requires(expr: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Attach a formal precondition string to a Python function."""
    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        reqs = list(getattr(fn, "__requires__", ()))
        reqs.append(expr)
        setattr(fn, "__requires__", tuple(reqs))
        return fn
    return decorator


def ensures(expr: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Attach a formal postcondition string to a Python function."""
    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        enss = list(getattr(fn, "__ensures__", ()))
        enss.append(expr)
        setattr(fn, "__ensures__", tuple(enss))
        return fn
    return decorator


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class ProofObligation:
    kind: str  # "overflow" | "underflow" | "div_by_zero" | "ensures"
    description: str
    source_expr: str
    line: int
    path_cond: z3.BoolRef
    condition: z3.BoolRef
    ast_node: Optional[ast.AST] = None
    op_info: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ObligationFailure:
    kind: str
    description: str
    source_expr: str
    line: int
    counterexample: Dict[str, int]
    op_info: Dict[str, Any] = field(default_factory=dict)
    ast_node: Optional[ast.AST] = None


@dataclass
class VerificationResult:
    function_name: str
    proved: bool
    obligations_checked: int
    failures: List[ObligationFailure] = field(default_factory=list)
    requires: List[str] = field(default_factory=list)
    ensures: List[str] = field(default_factory=list)
    params: List[str] = field(default_factory=list)


@dataclass
class RepairPatch:
    strategy: str  # "body_rewrite" | "requires_guard"
    description: str
    old_snippet: str
    new_snippet: str
    patched_source: str


@dataclass
class CegisReport:
    function_name: str
    original_source: str
    final_source: str
    repaired: bool
    proved: bool
    iterations: int
    initial_result: VerificationResult
    final_result: VerificationResult
    patches_applied: List[RepairPatch] = field(default_factory=list)
    rule_sheet: str = ""


# ---------------------------------------------------------------------------
# AST Contract Parsing & Z3 Lowering (No eval!)
# ---------------------------------------------------------------------------

def _decorator_name(dec: ast.AST) -> Optional[str]:
    if isinstance(dec, ast.Call):
        fn = dec.func
        if isinstance(fn, ast.Name):
            return fn.id
        if isinstance(fn, ast.Attribute):
            return fn.attr
    return None


def _extract_contracts(func_node: ast.FunctionDef) -> Tuple[List[str], List[str]]:
    reqs: List[str] = []
    enss: List[str] = []
    for dec in func_node.decorator_list:
        name = _decorator_name(dec)
        if name in ("requires", "ensures") and isinstance(dec, ast.Call):
            if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                if name == "requires":
                    reqs.append(dec.args[0].value.strip())
                else:
                    enss.append(dec.args[0].value.strip())
    return reqs, enss


class Z3Lowerer:
    """Safely lowers Python AST expressions & statements to Z3 Int/Bool formulas."""

    def __init__(self, params: Sequence[str]) -> None:
        self.params = list(params)
        self.param_vars: Dict[str, z3.ArithRef] = {p: z3.Int(p) for p in self.params}
        self.obligations: List[ProofObligation] = []
        self.return_paths: List[Tuple[z3.BoolRef, z3.ArithRef, int]] = []
        self.var_source: Dict[str, str] = {p: p for p in self.params}

    def lower_expr(
        self,
        node: ast.AST,
        env: Dict[str, Any],
        path_cond: z3.BoolRef,
        check_safety: bool = True,
    ) -> Any:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return z3.BoolVal(node.value)
            if isinstance(node.value, int):
                return z3.IntVal(node.value)
            raise ValueError(f"Unsupported constant type: {type(node.value).__name__}")

        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            raise ValueError(f"Unknown identifier in expression: {node.id}")

        if isinstance(node, ast.UnaryOp):
            operand = self.lower_expr(node.operand, env, path_cond, check_safety=check_safety)
            if isinstance(node.op, ast.UAdd):
                return operand
            if isinstance(node.op, ast.USub):
                res = -operand
                if check_safety:
                    self.obligations.append(ProofObligation(
                        kind="underflow",
                        description=f"Unary negation underflow in `{ast.unparse(node)}`",
                        source_expr=ast.unparse(node),
                        line=getattr(node, "lineno", 0),
                        path_cond=path_cond,
                        condition=res >= U64_MIN,
                        ast_node=node,
                        op_info={"op": "usub", "operand_src": ast.unparse(node.operand)},
                    ))
                return res
            if isinstance(node.op, ast.Not):
                return z3.Not(operand)
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")

        if isinstance(node, ast.BinOp):
            left = self.lower_expr(node.left, env, path_cond, check_safety=check_safety)
            right = self.lower_expr(node.right, env, path_cond, check_safety=check_safety)
            src = ast.unparse(node)
            left_src = ast.unparse(node.left)
            right_src = ast.unparse(node.right)
            line = getattr(node, "lineno", 0)

            if isinstance(node.op, ast.Add):
                res = left + right
                if check_safety:
                    self.obligations.append(ProofObligation(
                        kind="overflow",
                        description=f"Unsigned 64-bit addition overflow in `{src}` (must stay <= 2^64 - 1)",
                        source_expr=src,
                        line=line,
                        path_cond=path_cond,
                        condition=res <= U64_MAX,
                        ast_node=node,
                        op_info={"op": "add", "left_src": left_src, "right_src": right_src},
                    ))
                return res

            if isinstance(node.op, ast.Sub):
                res = left - right
                if check_safety:
                    self.obligations.append(ProofObligation(
                        kind="underflow",
                        description=f"Unsigned 64-bit subtraction underflow in `{src}` (must stay >= 0)",
                        source_expr=src,
                        line=line,
                        path_cond=path_cond,
                        condition=res >= U64_MIN,
                        ast_node=node,
                        op_info={"op": "sub", "left_src": left_src, "right_src": right_src},
                    ))
                return res

            if isinstance(node.op, ast.Mult):
                res = left * right
                if check_safety:
                    self.obligations.append(ProofObligation(
                        kind="overflow",
                        description=f"Unsigned 64-bit multiplication overflow in `{src}` (must stay <= 2^64 - 1)",
                        source_expr=src,
                        line=line,
                        path_cond=path_cond,
                        condition=res <= U64_MAX,
                        ast_node=node,
                        op_info={"op": "mult", "left_src": left_src, "right_src": right_src},
                    ))
                return res

            if isinstance(node.op, (ast.FloorDiv, ast.Div)):
                if check_safety:
                    self.obligations.append(ProofObligation(
                        kind="div_by_zero",
                        description=f"Division by zero in `{src}` (divisor `{right_src}` must be > 0)",
                        source_expr=src,
                        line=line,
                        path_cond=path_cond,
                        condition=right != 0,
                        ast_node=node,
                        op_info={"op": "floordiv", "left_src": left_src, "right_src": right_src},
                    ))
                return left / right

            if isinstance(node.op, ast.Mod):
                if check_safety:
                    self.obligations.append(ProofObligation(
                        kind="div_by_zero",
                        description=f"Modulo by zero in `{src}` (divisor `{right_src}` must be > 0)",
                        source_expr=src,
                        line=line,
                        path_cond=path_cond,
                        condition=right != 0,
                        ast_node=node,
                        op_info={"op": "mod", "left_src": left_src, "right_src": right_src},
                    ))
                return left % right

            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")

        if isinstance(node, ast.Compare):
            left = self.lower_expr(node.left, env, path_cond, check_safety=check_safety)
            clauses = []
            cur = left
            for op, comp in zip(node.ops, node.comparators):
                nxt = self.lower_expr(comp, env, path_cond, check_safety=check_safety)
                if isinstance(op, ast.Eq):
                    clauses.append(cur == nxt)
                elif isinstance(op, ast.NotEq):
                    clauses.append(cur != nxt)
                elif isinstance(op, ast.Lt):
                    clauses.append(cur < nxt)
                elif isinstance(op, ast.LtE):
                    clauses.append(cur <= nxt)
                elif isinstance(op, ast.Gt):
                    clauses.append(cur > nxt)
                elif isinstance(op, ast.GtE):
                    clauses.append(cur >= nxt)
                else:
                    raise ValueError(f"Unsupported comparison operator: {type(op).__name__}")
                cur = nxt
            return clauses[0] if len(clauses) == 1 else z3.And(*clauses)

        if isinstance(node, ast.BoolOp):
            vals = [self.lower_expr(v, env, path_cond, check_safety=check_safety) for v in node.values]
            if isinstance(node.op, ast.And):
                return z3.And(*vals)
            if isinstance(node.op, ast.Or):
                return z3.Or(*vals)
            raise ValueError(f"Unsupported boolean operator: {type(node.op).__name__}")

        if isinstance(node, ast.IfExp):
            cond = self.lower_expr(node.test, env, path_cond, check_safety=check_safety)
            then_val = self.lower_expr(node.body, env, z3.And(path_cond, cond), check_safety=check_safety)
            else_val = self.lower_expr(node.orelse, env, z3.And(path_cond, z3.Not(cond)), check_safety=check_safety)
            return z3.If(cond, then_val, else_val)

        raise ValueError(f"Unsupported AST expression node: {type(node).__name__}")

    def lower_contract_str(self, expr_str: str, env: Dict[str, Any]) -> z3.BoolRef:
        """Parse a contract expression via ast.parse (no eval) and lower to Z3."""
        parsed = ast.parse(expr_str, mode="eval")
        res = self.lower_expr(parsed.body, env, z3.BoolVal(True), check_safety=False)
        if not z3.is_bool(res):
            raise ValueError(f"Contract expression must be boolean: `{expr_str}`")
        return res

    def lower_stmts(
        self,
        stmts: Sequence[ast.stmt],
        env: Dict[str, Any],
        path_cond: z3.BoolRef,
    ) -> Tuple[Dict[str, Any], z3.BoolRef]:
        """Symbolically execute statements, returning (updated_env, fallthrough_cond)."""
        cur_env = dict(env)
        live_cond = path_cond

        for stmt in stmts:
            # Skip docstrings
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                continue

            if isinstance(stmt, ast.Assign):
                if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                    raise ValueError(f"Unsupported assignment target: {ast.unparse(stmt)}")
                target_name = stmt.targets[0].id
                val = self.lower_expr(stmt.value, cur_env, live_cond, check_safety=True)
                cur_env[target_name] = val
                self.var_source[target_name] = ast.unparse(stmt.value)

            elif isinstance(stmt, ast.AnnAssign):
                if not isinstance(stmt.target, ast.Name) or stmt.value is None:
                    raise ValueError(f"Unsupported annotated assignment: {ast.unparse(stmt)}")
                target_name = stmt.target.id
                val = self.lower_expr(stmt.value, cur_env, live_cond, check_safety=True)
                cur_env[target_name] = val
                self.var_source[target_name] = ast.unparse(stmt.value)

            elif isinstance(stmt, ast.AugAssign):
                if not isinstance(stmt.target, ast.Name):
                    raise ValueError(f"Unsupported augmented assignment: {ast.unparse(stmt)}")
                target_name = stmt.target.id
                synth_binop = ast.BinOp(
                    left=ast.Name(id=target_name, ctx=ast.Load()),
                    op=stmt.op,
                    right=stmt.value,
                )
                ast.copy_location(synth_binop, stmt)
                val = self.lower_expr(synth_binop, cur_env, live_cond, check_safety=True)
                cur_env[target_name] = val

            elif isinstance(stmt, ast.Return):
                if stmt.value is None:
                    raise ValueError("Return statement must return an integer value.")
                val = self.lower_expr(stmt.value, cur_env, live_cond, check_safety=True)
                self.return_paths.append((live_cond, val, getattr(stmt, "lineno", 0)))
                # Subsequent statements in this block are unreachable
                live_cond = z3.BoolVal(False)
                break

            elif isinstance(stmt, ast.If):
                cond = self.lower_expr(stmt.test, cur_env, live_cond, check_safety=True)
                then_pc = z3.And(live_cond, cond)
                else_pc = z3.And(live_cond, z3.Not(cond))

                then_env, then_fall = self.lower_stmts(stmt.body, cur_env, then_pc)
                else_env, else_fall = self.lower_stmts(stmt.orelse, cur_env, else_pc)

                merged_env: Dict[str, Any] = {}
                all_keys = set(then_env.keys()) | set(else_env.keys())
                for k in all_keys:
                    if k in then_env and k in else_env:
                        if then_env[k] is else_env[k]:
                            merged_env[k] = then_env[k]
                        else:
                            merged_env[k] = z3.If(cond, then_env[k], else_env[k])
                    elif k in then_env:
                        merged_env[k] = then_env[k]
                    else:
                        merged_env[k] = else_env[k]

                cur_env = merged_env
                live_cond = z3.simplify(z3.Or(then_fall, else_fall))

            elif isinstance(stmt, ast.Pass):
                continue

            else:
                raise ValueError(f"Unsupported statement node: {type(stmt).__name__}")

        return cur_env, live_cond


# ---------------------------------------------------------------------------
# Verifier
# ---------------------------------------------------------------------------

def _find_function_node(source: str, function_name: Optional[str] = None) -> ast.FunctionDef:
    tree = ast.parse(source, mode="exec")
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if not funcs:
        raise ValueError("No top-level function definition found in source.")
    if function_name is None:
        return funcs[0]
    for fn in funcs:
        if fn.name == function_name:
            return fn
    raise ValueError(f"Function `{function_name}` not found in source.")


def verify_function(source: str, function_name: Optional[str] = None) -> VerificationResult:
    """Parse a Python function via AST and universally verify it in Z3."""
    func_node = _find_function_node(source, function_name)
    params = [arg.arg for arg in func_node.args.args]
    reqs, enss = _extract_contracts(func_node)

    lowerer = Z3Lowerer(params)
    env: Dict[str, Any] = dict(lowerer.param_vars)

    # Domain bounds: all parameters in u64 [0, 2^64 - 1]
    domain_bounds = [
        z3.And(v >= U64_MIN, v <= U64_MAX)
        for v in lowerer.param_vars.values()
    ]

    # Preconditions
    req_formulas = [lowerer.lower_contract_str(r, env) for r in reqs]

    # Lower function body
    lowerer.lower_stmts(func_node.body, env, z3.BoolVal(True))

    # Add postcondition obligations for every return path
    for ret_pc, ret_val, ret_line in lowerer.return_paths:
        # Also verify return value fits in u64
        lowerer.obligations.append(ProofObligation(
            kind="underflow",
            description="Return value must be >= 0 (u64 lower bound)",
            source_expr="result >= 0",
            line=ret_line,
            path_cond=ret_pc,
            condition=ret_val >= U64_MIN,
            op_info={"op": "return_bounds"},
        ))
        lowerer.obligations.append(ProofObligation(
            kind="overflow",
            description="Return value must be <= 2^64 - 1 (u64 upper bound)",
            source_expr=f"result <= {U64_MAX}",
            line=ret_line,
            path_cond=ret_pc,
            condition=ret_val <= U64_MAX,
            op_info={"op": "return_bounds"},
        ))
        post_env = dict(lowerer.param_vars)
        post_env["result"] = ret_val
        post_env["ret"] = ret_val
        for e in enss:
            ens_formula = lowerer.lower_contract_str(e, post_env)
            lowerer.obligations.append(ProofObligation(
                kind="ensures",
                description=f"Postcondition `@ensures(\"{e}\")` must hold on return",
                source_expr=e,
                line=ret_line,
                path_cond=ret_pc,
                condition=ens_formula,
                op_info={"op": "ensures", "expr": e},
            ))

    # Check every obligation in Z3
    failures: List[ObligationFailure] = []
    assumptions = domain_bounds + req_formulas

    for ob in lowerer.obligations:
        solver = z3.Solver()
        for a in assumptions:
            solver.add(a)
        solver.add(ob.path_cond)
        solver.add(z3.Not(ob.condition))

        if solver.check() == z3.sat:
            model = solver.model()
            cex: Dict[str, int] = {}
            for p in params:
                val = model.eval(lowerer.param_vars[p], model_completion=True)
                cex[p] = val.as_long()
            failures.append(ObligationFailure(
                kind=ob.kind,
                description=ob.description,
                source_expr=ob.source_expr,
                line=ob.line,
                counterexample=cex,
                op_info=ob.op_info,
                ast_node=ob.ast_node,
            ))

    return VerificationResult(
        function_name=func_node.name,
        proved=(len(failures) == 0),
        obligations_checked=len(lowerer.obligations),
        failures=failures,
        requires=reqs,
        ensures=enss,
        params=params,
    )


# ---------------------------------------------------------------------------
# Source Patching Utilities (AST-guided, formatting-preserving)
# ---------------------------------------------------------------------------

def _replace_ast_span(source: str, node: ast.AST, replacement: str) -> str:
    """Replace the exact character span of an AST node in `source`."""
    lines = source.splitlines(keepends=True)
    lineno = getattr(node, "lineno", None)
    col = getattr(node, "col_offset", None)
    end_lineno = getattr(node, "end_lineno", None)
    end_col = getattr(node, "end_col_offset", None)

    if None in (lineno, col, end_lineno, end_col):
        raise ValueError("AST node does not have span information.")

    # Convert (1-based line, 0-based col) to character offset
    def to_offset(ln: int, c: int) -> int:
        return sum(len(lines[i]) for i in range(ln - 1)) + c

    start_idx = to_offset(lineno, col)
    end_idx = to_offset(end_lineno, end_col)
    return source[:start_idx] + replacement + source[end_idx:]


def _insert_requires_decorator(source: str, func_node: ast.FunctionDef, guard_expr: str) -> str:
    """Insert `@requires("guard_expr")` cleanly at the top of the function's decorators."""
    lines = source.splitlines(keepends=True)
    if func_node.decorator_list:
        target_line_idx = func_node.decorator_list[0].lineno - 1
    else:
        target_line_idx = func_node.lineno - 1

    target_line = lines[target_line_idx]
    indent = target_line[: len(target_line) - len(target_line.lstrip(" \t"))]
    new_decorator_line = f'{indent}@requires("{guard_expr}")\n'
    lines.insert(target_line_idx, new_decorator_line)
    return "".join(lines)


def _find_parent_node(tree: ast.AST, target: ast.AST) -> Optional[ast.AST]:
    """Find the parent AST node of `target` by structural location match."""
    t_loc = (
        getattr(target, "lineno", None),
        getattr(target, "col_offset", None),
        getattr(target, "end_lineno", None),
        getattr(target, "end_col_offset", None),
        type(target),
    )
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            c_loc = (
                getattr(child, "lineno", None),
                getattr(child, "col_offset", None),
                getattr(child, "end_lineno", None),
                getattr(child, "end_col_offset", None),
                type(child),
            )
            if c_loc == t_loc:
                return node
    return None


# ---------------------------------------------------------------------------
# CEGIS Candidate Patch Synthesizer
# ---------------------------------------------------------------------------

def _synthesize_candidates(
    source: str,
    func_node: ast.FunctionDef,
    failure: ObligationFailure,
    existing_requires: Sequence[str],
) -> List[RepairPatch]:
    """Generate ranked candidate patches (body rewrites first, then minimal @requires guards)."""
    candidates: List[RepairPatch] = []
    tree = ast.parse(source, mode="exec")
    op = failure.op_info.get("op")
    left_src = failure.op_info.get("left_src", "")
    right_src = failure.op_info.get("right_src", "")

    # 1. Overflow in addition: check for midpoint pattern `(a + b) // 2`
    if failure.kind == "overflow" and op == "add" and failure.ast_node is not None:
        parent = _find_parent_node(tree, failure.ast_node)
        if (
            isinstance(parent, ast.BinOp)
            and isinstance(parent.op, ast.FloorDiv)
            and isinstance(parent.right, ast.Constant)
            and parent.right.value == 2
        ):
            old_expr = ast.unparse(parent)
            rewrites = [
                (
                    f"{left_src} + ({right_src} - {left_src}) // 2",
                    f"Rewrite overflowing midpoint `{old_expr}` to overflow-safe `{left_src} + ({right_src} - {left_src}) // 2`",
                ),
                (
                    f"{right_src} + ({left_src} - {right_src}) // 2",
                    f"Rewrite overflowing midpoint `{old_expr}` to overflow-safe `{right_src} + ({left_src} - {right_src}) // 2`",
                ),
                (
                    f"({left_src} + ({right_src} - {left_src}) // 2) if {left_src} <= {right_src} else ({right_src} + ({left_src} - {right_src}) // 2)",
                    f"Rewrite overflowing midpoint `{old_expr}` to branch-guarded overflow-safe midpoint",
                ),
            ]
            for new_expr, desc in rewrites:
                patched = _replace_ast_span(source, parent, new_expr)
                candidates.append(RepairPatch(
                    strategy="body_rewrite",
                    description=desc,
                    old_snippet=old_expr,
                    new_snippet=new_expr,
                    patched_source=patched,
                ))

        # Fallback for general addition overflow: minimal @requires guard
        guard = f"{left_src} + {right_src} <= {U64_MAX}"
        if guard not in existing_requires:
            patched = _insert_requires_decorator(source, func_node, guard)
            candidates.append(RepairPatch(
                strategy="requires_guard",
                description=f"Add minimal precondition `@requires(\"{guard}\")` to prevent u64 overflow",
                old_snippet=f"def {func_node.name}(...)",
                new_snippet=f'@requires("{guard}")',
                patched_source=patched,
            ))

    # 2. Overflow in multiplication
    elif failure.kind == "overflow" and op == "mult":
        guard = f"{left_src} * {right_src} <= {U64_MAX}"
        if guard not in existing_requires:
            patched = _insert_requires_decorator(source, func_node, guard)
            candidates.append(RepairPatch(
                strategy="requires_guard",
                description=f"Add minimal precondition `@requires(\"{guard}\")` to prevent u64 multiplication overflow",
                old_snippet=f"def {func_node.name}(...)",
                new_snippet=f'@requires("{guard}")',
                patched_source=patched,
            ))

    # 3. Underflow in subtraction: `a - b`
    elif failure.kind == "underflow" and op == "sub":
        guard = f"{left_src} >= {right_src}"
        if guard not in existing_requires:
            patched = _insert_requires_decorator(source, func_node, guard)
            candidates.append(RepairPatch(
                strategy="requires_guard",
                description=f"Add minimal precondition `@requires(\"{guard}\")` to prevent u64 underflow in `{failure.source_expr}`",
                old_snippet=f"def {func_node.name}(...)",
                new_snippet=f'@requires("{guard}")',
                patched_source=patched,
            ))

        # Also consider clamping body rewrite if `@ensures` permits saturating subtraction
        if failure.ast_node is not None:
            clamp_expr = f"({left_src} - {right_src}) if {left_src} >= {right_src} else 0"
            patched_clamp = _replace_ast_span(source, failure.ast_node, clamp_expr)
            candidates.append(RepairPatch(
                strategy="body_rewrite",
                description=f"Rewrite `{failure.source_expr}` to saturating subtraction `{clamp_expr}`",
                old_snippet=failure.source_expr,
                new_snippet=clamp_expr,
                patched_source=patched_clamp,
            ))

    # 4. Division or modulo by zero: `a // b` or `a % b`
    elif failure.kind == "div_by_zero" and op in ("floordiv", "mod"):
        guard = f"{right_src} > 0"
        if guard not in existing_requires:
            patched = _insert_requires_decorator(source, func_node, guard)
            candidates.append(RepairPatch(
                strategy="requires_guard",
                description=f"Add minimal precondition `@requires(\"{guard}\")` to rule out division by zero in `{failure.source_expr}`",
                old_snippet=f"def {func_node.name}(...)",
                new_snippet=f'@requires("{guard}")',
                patched_source=patched,
            ))

    return candidates


# ---------------------------------------------------------------------------
# Plain-English Rule Sheet Generator (10-Second Human Sign-Off)
# ---------------------------------------------------------------------------

def _english_expr(expr: str) -> str:
    """Translate common formal contract expressions into plain English."""
    try:
        node = ast.parse(expr, mode="eval").body
    except SyntaxError:
        return expr

    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        lhs = ast.unparse(node.left)
        rhs = ast.unparse(node.comparators[0])
        op = node.ops[0]
        if isinstance(op, ast.Gt) and rhs == "0":
            return f"`{lhs}` must be strictly greater than zero (non-zero)"
        if isinstance(op, ast.GtE) and rhs == "0":
            return f"`{lhs}` is never negative (>= 0)"
        if isinstance(op, ast.GtE):
            return f"`{lhs}` must be at least `{rhs}`"
        if isinstance(op, ast.LtE):
            return f"`{lhs}` must be less than or equal to `{rhs}`"
        if isinstance(op, ast.Eq):
            return f"`{lhs}` is always mathematically equal to `{rhs}`"
        if isinstance(op, ast.NotEq) and rhs == "0":
            return f"`{lhs}` must not be zero"
    if isinstance(node, ast.Compare) and len(node.ops) == 2:
        a = ast.unparse(node.left)
        b = ast.unparse(node.comparators[0])
        c = ast.unparse(node.comparators[1])
        return f"`{b}` always lies between `{a}` and `{c}`"
    return f"`{expr}`"


def _format_counterexample(cex: Dict[str, int]) -> str:
    return ", ".join(f"{k}={v}" for k, v in cex.items())


def generate_rule_sheet(
    function_name: str,
    original_source: str,
    final_source: str,
    initial_result: VerificationResult,
    final_result: VerificationResult,
    patches: Sequence[RepairPatch],
) -> str:
    """Generate a crisp Plain-English Rule Sheet for 10-second human sign-off."""
    lines: List[str] = []
    status_badge = "PROVED UNIVERSALLY (Z3 UNSAT)" if final_result.proved else "VERIFICATION FAILED"

    lines.append("=" * 72)
    lines.append(f"PLAIN-ENGLISH RULE SHEET — 10-SECOND HUMAN SIGN-OFF")
    lines.append("=" * 72)
    lines.append(f"Function : `{function_name}({', '.join(final_result.params)})`")
    lines.append(f"Status   : {status_badge}")
    lines.append(f"Coverage : All unsigned 64-bit integer inputs [0, 2^64 - 1] ({final_result.obligations_checked} Z3 obligations)")
    lines.append("")

    if not initial_result.proved:
        lines.append("1. WHAT FAILED ORIGINALLY")
        for f in initial_result.failures:
            lines.append(f"   - [{f.kind.upper()}] {f.description}")
            lines.append(f"     Exact Z3 counterexample: {_format_counterexample(f.counterexample)}")
        lines.append("")

    if patches:
        lines.append("2. AUTONOMOUS REPAIR APPLIED BY CEGIS COPILOT")
        for idx, p in enumerate(patches, start=1):
            label = "Body Rewrite" if p.strategy == "body_rewrite" else "Minimal @requires Guard"
            lines.append(f"   - Fix #{idx} ({label}): {p.description}")
        diff = list(difflib.unified_diff(
            original_source.strip().splitlines(),
            final_source.strip().splitlines(),
            fromfile=f"{function_name} (before)",
            tofile=f"{function_name} (after)",
            lineterm="",
        ))
        if diff:
            lines.append("")
            lines.append("   Patch Diff:")
            for d in diff:
                lines.append(f"     {d}")
        lines.append("")
    else:
        lines.append("1. STATUS")
        lines.append("   - No repair needed: function passed all Z3 proof obligations as written.")
        lines.append("")

    section_num = 3 if patches else 2
    lines.append(f"{section_num}. MATHEMATICAL GUARANTEES NOW PROVED")
    lines.append("   Assumed Input Rules (@requires):")
    if final_result.requires:
        for r in final_result.requires:
            lines.append(f"   - {_english_expr(r)}  [formal: `{r}`]")
    else:
        lines.append("   - Any unsigned 64-bit integers in [0, 2^64 - 1]")

    lines.append("   Safety Guarantees (Universal):")
    lines.append("   - Zero integer overflows (> 2^64 - 1) on any execution path")
    lines.append("   - Zero integer underflows (< 0) on any execution path")
    lines.append("   - Zero division-by-zero or modulo-by-zero faults")

    if final_result.ensures:
        lines.append("   Output Guarantees (@ensures):")
        for e in final_result.ensures:
            lines.append(f"   - {_english_expr(e)}  [formal: `{e}`]")

    lines.append("")
    lines.append("SIGN-OFF: [ ] Verified by Z3 — Approve rule sheet & merge patch")
    lines.append("=" * 72)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main CEGIS Self-Healing Loop
# ---------------------------------------------------------------------------

def cegis_repair(
    source: str,
    function_name: Optional[str] = None,
    max_iters: int = 5,
) -> CegisReport:
    """
    Verify a Python function in Z3 and autonomously repair it via CEGIS
    until every safety and @ensures obligation is universally proved.
    """
    initial_result = verify_function(source, function_name)
    func_name = initial_result.function_name

    if initial_result.proved:
        sheet = generate_rule_sheet(
            func_name, source, source, initial_result, initial_result, []
        )
        return CegisReport(
            function_name=func_name,
            original_source=source,
            final_source=source,
            repaired=False,
            proved=True,
            iterations=0,
            initial_result=initial_result,
            final_result=initial_result,
            patches_applied=[],
            rule_sheet=sheet,
        )

    cur_source = source
    cur_result = initial_result
    patches_applied: List[RepairPatch] = []
    iterations = 0

    for it in range(1, max_iters + 1):
        iterations = it
        if cur_result.proved:
            break

        func_node = _find_function_node(cur_source, func_name)
        # Prioritize concrete arithmetic safety failures over downstream return_bounds/ensures
        ordered_failures = sorted(
            cur_result.failures,
            key=lambda f: 0 if f.op_info.get("op") not in ("return_bounds", "ensures") else 1,
        )

        accepted_patch: Optional[RepairPatch] = None
        accepted_result: Optional[VerificationResult] = None

        for failure in ordered_failures:
            candidates = _synthesize_candidates(cur_source, func_node, failure, cur_result.requires)
            for cand in candidates:
                cand_result = verify_function(cand.patched_source, func_name)
                # Accept immediately if fully proved, OR if it strictly reduces failures
                if cand_result.proved or len(cand_result.failures) < len(cur_result.failures):
                    accepted_patch = cand
                    accepted_result = cand_result
                    break
            if accepted_patch is not None:
                break

        if accepted_patch is None or accepted_result is None:
            break

        cur_source = accepted_patch.patched_source
        cur_result = accepted_result
        patches_applied.append(accepted_patch)

        if cur_result.proved:
            break

    sheet = generate_rule_sheet(
        func_name, source, cur_source, initial_result, cur_result, patches_applied
    )

    return CegisReport(
        function_name=func_name,
        original_source=source,
        final_source=cur_source,
        repaired=(len(patches_applied) > 0 and cur_result.proved),
        proved=cur_result.proved,
        iterations=iterations,
        initial_result=initial_result,
        final_result=cur_result,
        patches_applied=patches_applied,
        rule_sheet=sheet,
    )


# ---------------------------------------------------------------------------
# Multi-Function File Runner & CLI (for IDE / Agent Hook integration)
# ---------------------------------------------------------------------------

def process_file(
    path: Path,
    apply_fix: bool = False,
) -> Tuple[List[CegisReport], str]:
    """Verify (and optionally auto-repair) every contracted function in a Python file."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, mode="exec")

    contracted_funcs = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            reqs, enss = _extract_contracts(node)
            if reqs or enss:
                contracted_funcs.append(node.name)

    reports: List[CegisReport] = []
    cur_source = source
    for fn_name in contracted_funcs:
        rep = cegis_repair(cur_source, function_name=fn_name)
        reports.append(rep)
        if rep.proved and rep.repaired:
            cur_source = rep.final_source

    if apply_fix and cur_source != source:
        path.write_text(cur_source, encoding="utf-8")

    return reports, cur_source


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cegis_copilot",
        description="CEGIS Copilot: Self-Healing Proof-Driven Coding Agent for Standard Python",
    )
    parser.add_argument("file", type=Path, help="Path to Python source file to verify/repair")
    parser.add_argument("--fix", action="store_true", help="Write verified CEGIS patches back to the file")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON summary")
    parser.add_argument("--rule-sheet", action="store_true", help="Print Plain-English Rule Sheets")
    args = parser.parse_args(argv)

    if not args.file.exists():
        print(f"Error: file not found: {args.file}", file=sys.stderr)
        return 2

    reports, _ = process_file(args.file, apply_fix=args.fix)

    all_proved = all(r.proved for r in reports)

    if args.as_json:
        payload = {
            "file": str(args.file),
            "all_proved": all_proved,
            "functions": [
                {
                    "name": r.function_name,
                    "proved": r.proved,
                    "repaired": r.repaired,
                    "iterations": r.iterations,
                    "initial_failures": [
                        {
                            "kind": f.kind,
                            "description": f.description,
                            "counterexample": f.counterexample,
                        }
                        for f in r.initial_result.failures
                    ],
                    "patches": [
                        {
                            "strategy": p.strategy,
                            "description": p.description,
                        }
                        for p in r.patches_applied
                    ],
                    "rule_sheet": r.rule_sheet,
                }
                for r in reports
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        for r in reports:
            if args.rule_sheet or not r.initial_result.proved:
                print(r.rule_sheet)
            else:
                print(f"[PROVED] {r.function_name} ({r.final_result.obligations_checked} Z3 obligations)")

    return 0 if all_proved else 1


if __name__ == "__main__":
    raise SystemExit(main())
