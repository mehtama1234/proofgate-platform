#!/usr/bin/env python3
"""
Solidity (`*.sol`) `uint256` Smart-Contract Z3 Verifier & CEGIS Auto-Repair Engine (`solidity_cegis.py`).

Parses Solidity `uint256` functions with NatSpec `/// @requires` / `/// @ensures` contracts,
detects dangerous `unchecked { ... }` overflow-bypass blocks (the #1 AI smart-contract bug),
proves 256-bit `uint256` overflow/underflow/div-by-zero & postconditions universally in Z3,
and autonomously strips `unchecked` + synthesizes `require(...)` guards!
"""

import re
import time
from typing import Any, Dict, List, Optional, Tuple
import z3

U256_MAX = (1 << 256) - 1


def _sol_expr_to_z3(expr: str, env: Dict[str, Any]) -> Any:
    s = expr.strip()
    while s.startswith("(") and s.endswith(")"):
        depth, bal = 0, True
        for i, ch in enumerate(s):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            if depth == 0 and i < len(s) - 1:
                bal = False
                break
        if bal:
            s = s[1:-1].strip()
        else:
            break

    def split_top(op: str) -> Optional[Tuple[str, str]]:
        depth = 0
        for i in range(len(s) - len(op), -1, -1):
            ch = s[i]
            if ch == ")":
                depth += 1
            elif ch == "(":
                depth -= 1
            elif depth == 0 and s[i:i + len(op)] == op:
                if op in ("<", ">", "=") and (
                    (i > 0 and s[i - 1] in ("<", ">", "=", "!"))
                    or (i + 1 < len(s) and s[i + 1] in ("=", ">", "<"))
                ):
                    continue
                return s[:i].strip(), s[i + len(op):].strip()
        return None

    for op, fn in [
        ("&&", lambda a, b: z3.And(a, b)),
        ("||", lambda a, b: z3.Or(a, b)),
        ("==", lambda a, b: a == b),
        ("!=", lambda a, b: a != b),
        ("<=", lambda a, b: a <= b),
        (">=", lambda a, b: a >= b),
        ("<", lambda a, b: a < b),
        (">", lambda a, b: a > b),
        ("+", lambda a, b: a + b),
        ("-", lambda a, b: a - b),
        ("*", lambda a, b: a * b),
        ("/", lambda a, b: a / b),
    ]:
        parts = split_top(op)
        if parts and parts[0] and parts[1]:
            return fn(_sol_expr_to_z3(parts[0], env), _sol_expr_to_z3(parts[1], env))

    if re.match(r"^\d+$", s):
        return z3.IntVal(int(s))
    if s in ("type(uint256).max", "UINT256_MAX"):
        return z3.IntVal(U256_MAX)
    if s in env:
        return env[s]
    raise ValueError(f"Unsupported Solidity expression token: {s!r}")


def parse_solidity_functions(source: str) -> List[Dict[str, Any]]:
    pattern = re.compile(
        r"(?P<docs>(?:^\s*///[^\n]*\n)+)"
        r"\s*function\s+(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^)]*)\)[^{]*\{(?P<body>(?:[^{}]|\{[^}]*\})*)\}",
        re.MULTILINE,
    )
    funcs = []
    for m in pattern.finditer(source):
        docs = m.group("docs")
        reqs = [r.strip() for r in re.findall(r"@requires\s+([^\n]+)", docs)]
        enss = [e.strip() for e in re.findall(r"@ensures\s+([^\n]+)", docs)]
        # Also honor inline `require(cond, ...);` statements in the Solidity body!
        body = m.group("body").strip()
        for rm in re.finditer(r"require\s*\(\s*(.+?)(?:,\s*\"[^\"]*\")?\s*\)\s*;", body):
            reqs.append(rm.group(1).strip())
        params = []
        for p in m.group("params").split(","):
            toks = p.strip().split()
            if len(toks) >= 2:
                params.append(toks[-1])
        funcs.append({
            "name": m.group("name"),
            "params": params,
            "requires": reqs,
            "ensures": enss,
            "body": body,
            "has_unchecked": ("unchecked" in body),
            "raw": m.group(0),
        })
    return funcs


def verify_solidity_function(fn: Dict[str, Any]) -> Dict[str, Any]:
    env = {p: z3.Int(p) for p in fn["params"]}
    bounds = [z3.And(v >= 0, v <= U256_MAX) for v in env.values()]
    reqs = [_sol_expr_to_z3(r, env) for r in fn["requires"]]
    pre = z3.And(*(bounds + reqs))

    m_ret = re.search(r"return\s+([^;]+);", fn["body"])
    if not m_ret:
        raise ValueError(f"No return statement found in Solidity fn {fn['name']}")
    ret_str = m_ret.group(1).strip()

    obligations: List[Tuple[str, Any]] = []
    m_add = re.search(r"([A-Za-z_]\w*)\s*\+\s*([A-Za-z_]\w*)", ret_str)
    if m_add:
        a, b = _sol_expr_to_z3(m_add.group(1), env), _sol_expr_to_z3(m_add.group(2), env)
        obligations.append(("SOL_UINT256_OVERFLOW", a + b <= U256_MAX))
    m_sub = re.search(r"([A-Za-z_]\w*)\s*-\s*([A-Za-z_]\w*)", ret_str)
    if m_sub:
        a, b = _sol_expr_to_z3(m_sub.group(1), env), _sol_expr_to_z3(m_sub.group(2), env)
        obligations.append(("SOL_UINT256_UNDERFLOW", a - b >= 0))
    m_div = re.search(r"/\s*([A-Za-z_]\w*)", ret_str)
    if m_div and not re.match(r"^\d+$", m_div.group(1)):
        d = _sol_expr_to_z3(m_div.group(1), env)
        obligations.append(("SOL_DIV_BY_ZERO", d > 0))

    res_z3 = _sol_expr_to_z3(ret_str, env)
    obligations.append(("SOL_UINT256_BOUNDS", z3.And(res_z3 >= 0, res_z3 <= U256_MAX)))

    ens_env = dict(env)
    ens_env["result"] = res_z3
    for i, e in enumerate(fn["ensures"], 1):
        obligations.append((f"ENSURES_{i}", _sol_expr_to_z3(e, ens_env)))

    ob_res = []
    all_ok = True
    for name, prop in obligations:
        s = z3.Solver()
        s.add(pre, z3.Not(prop))
        r = s.check()
        if r == z3.unsat:
            ob_res.append({"obligation": name, "proved": True, "counterexample": None})
        else:
            all_ok = False
            ce = {k: str(s.model().evaluate(v, model_completion=True)) for k, v in env.items()} if r == z3.sat else None
            ob_res.append({"obligation": name, "proved": False, "counterexample": ce})

    return {
        "function": fn["name"],
        "has_unchecked": fn["has_unchecked"],
        "verdict": "PROVED" if (all_ok and not fn["has_unchecked"]) else "REFUTED",
        "obligations_proved": sum(1 for o in ob_res if o["proved"]),
        "obligations_total": len(ob_res),
        "obligations": ob_res,
    }


def repair_solidity_source(source: str) -> Dict[str, Any]:
    t0 = time.perf_counter()
    # Unwrap dangerous `unchecked { return X; }` blocks!
    repaired = re.sub(r"unchecked\s*\{\s*(return\s+[^;]+;)\s*\}", r"\1", source)
    unchecked_removed = (repaired != source)
    repairs = []

    for fn in list(parse_solidity_functions(repaired)):
        v0 = verify_solidity_function(fn)
        if v0["verdict"] == "PROVED":
            repairs.append({"function": fn["name"], "status": "ALREADY_PROVED", "verdict": v0})
            continue
        fail = next(o for o in v0["obligations"] if not o["proved"])
        raw = fn["raw"]
        cand = None
        strategy = ""

        if fail["obligation"] == "SOL_UINT256_UNDERFLOW":
            m_sub = re.search(r"return\s+([A-Za-z_]\w*)\s*-\s*([A-Za-z_]\w*)\s*;", raw)
            if m_sub:
                a, b = m_sub.group(1), m_sub.group(2)
                cand = raw.replace(
                    f"return {a} - {b};",
                    f'require({a} >= {b}, "ProofGate: underflow");\n        return {a} - {b};',
                    1,
                )
                strategy = f"Injected Solidity runtime + formal guard `require({a} >= {b})`"
        elif fail["obligation"] == "SOL_UINT256_OVERFLOW":
            m_add = re.search(r"return\s+([A-Za-z_]\w*)\s*\+\s*([A-Za-z_]\w*)\s*;", raw)
            if m_add:
                a, b = m_add.group(1), m_add.group(2)
                cand = raw.replace(
                    f"return {a} + {b};",
                    f'require({a} <= type(uint256).max - {b}, "ProofGate: overflow");\n        return {a} + {b};',
                    1,
                )
                strategy = f"Injected Solidity overflow guard `require({a} <= type(uint256).max - {b})`"

        if cand:
            new_fn = parse_solidity_functions(cand)[0]
            v1 = verify_solidity_function(new_fn)
            if v1["verdict"] == "PROVED":
                repaired = repaired.replace(raw, cand, 1)
                repairs.append({"function": fn["name"], "status": "REPAIRED_AND_PROVED", "strategy": strategy, "verdict": v1})
                continue
        repairs.append({"function": fn["name"], "status": "UNREPAIRED", "initial_failure": fail})

    return {
        "language": "Solidity",
        "unchecked_removed": unchecked_removed,
        "all_proved": all(r["status"] in ("ALREADY_PROVED", "REPAIRED_AND_PROVED") for r in repairs),
        "repairs": repairs,
        "repaired_source": repaired,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }
