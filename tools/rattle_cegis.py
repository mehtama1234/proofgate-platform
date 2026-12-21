#!/usr/bin/env python3
"""
RattleCEGIS — Counterexample-Guided Inductive Synthesis & Proof-Repair Loop.

Closes the autonomous AI-verification loop:
  1. Runs `RattleVC` (Z3 BV64) on a broken `.rt` function.
  2. Extracts the failing MIR safety obligation (`MIR_ADD_OVERFLOW`, `MIR_SUB_UNDERFLOW`,
     `MIR_DIV_BY_ZERO`, or `ENSURES`) and exact 64-bit Z3 counterexample.
  3. Synthesizes targeted candidate repairs (overflow-free body rewrite OR minimal `requires` guard).
  4. Re-verifies each candidate universally over ALL 2^64 inputs with `RattleVC`.
  5. When PROVED, compiles the repaired function through `RattleOpt` into verified O3 x86-64 bytes
     and a standalone Linux ELF64 executable (when supported by the x86 backend).
"""

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import rattle_vcgen as vc
import rattle_opt_elf as opt


def _inject_requires(src: str, extra_req: str) -> str:
    """Injects an extra precondition into an existing `requires { ... }` or before `ensures`/`{`."""
    m = re.search(r"(requires\s*(?:[A-Za-z_][A-Za-z0-9_]*\s*)?\{)([^}]*)(\})", src)
    if m:
        existing = m.group(2).strip()
        combined = f" {existing} && {extra_req} " if existing else f" {extra_req} "
        return src[:m.start()] + m.group(1) + combined + m.group(3) + src[m.end():]
    m_ens = re.search(r"\bensures\b", src)
    if m_ens:
        return src[:m_ens.start()] + f"requires {{ {extra_req} }}\n    " + src[m_ens.start():]
    brace = src.find("{")
    return src[:brace] + f"requires {{ {extra_req} }}\n" + src[brace:]


def _generate_candidates(src: str, failing_ob: str) -> List[Tuple[str, str]]:
    """Generates targeted repair candidates from the failing MIR obligation and source AST."""
    candidates: List[Tuple[str, str]] = []
    fn = vc.Parser(vc.tokenize(src)).parse_function()
    params = [p[0] for p in fn["params"]]

    # Strategy A: Body rewrite for classic `(a + b) / 2` midpoint overflow -> `let diff = b - a; a + (diff >> 1)`
    if failing_ob == "MIR_ADD_OVERFLOW":
        m_mid = re.search(r"\(\s*([A-Za-z_]\w*)\s*\+\s*([A-Za-z_]\w*)\s*\)\s*/\s*2", src)
        if m_mid:
            a, b = m_mid.group(1), m_mid.group(2)
            patched = src[:m_mid.start()] + f"let diff = {b} - {a}; {a} + (diff >> 1)" + src[m_mid.end():]
            candidates.append((
                f"Body rewrite: overflow-free midpoint `({a} + {b}) / 2` -> `let diff = {b} - {a}; {a} + (diff >> 1)`",
                patched,
            ))
        # Strategy B: Synthesize minimal overflow-free `requires` guard for `x + y`
        m_add = re.search(r"([A-Za-z_]\w*)\s*\+\s*([A-Za-z_]\w*)", src[src.find("{"):])
        if m_add:
            a, b = m_add.group(1), m_add.group(2)
            if a in params and b in params:
                candidates.append((
                    f"Precondition synthesis: add `requires {{ {a} <= 18446744073709551615 - {b} }}`",
                    _inject_requires(src, f"{a} <= 18446744073709551615 - {b}"),
                ))

    # Strategy C: Body rewrite for unguarded subtraction `a - b` -> saturating `if a >= b { a - b } else { 0 }`
    if failing_ob == "MIR_SUB_UNDERFLOW":
        body_start = src.rfind("{")
        body = src[body_start:]
        m_sub = re.search(r"([A-Za-z_]\w*)\s*-\s*([A-Za-z_]\w*)", body)
        if m_sub:
            a, b = m_sub.group(1), m_sub.group(2)
            patched_body = body[:m_sub.start()] + f"if {a} >= {b} {{ {a} - {b} }} else {{ 0 }}" + body[m_sub.end():]
            candidates.append((
                f"Body rewrite: saturating subtraction `{a} - {b}` -> `if {a} >= {b} {{ {a} - {b} }} else {{ 0 }}`",
                src[:body_start] + patched_body,
            ))
            if a in params and b in params:
                candidates.append((
                    f"Precondition synthesis: add `requires {{ {a} >= {b} }}`",
                    _inject_requires(src, f"{a} >= {b}"),
                ))

    # Strategy D: Precondition synthesis for `MIR_DIV_BY_ZERO` (`x / d` or `x % d` -> `requires { d > 0 }`)
    if failing_ob == "MIR_DIV_BY_ZERO":
        body_start = src.rfind("{")
        body = src[body_start:]
        m_div = re.search(r"[/|%]\s*([A-Za-z_]\w*)", body)
        if m_div:
            denom = m_div.group(1)
            if denom in params:
                candidates.append((
                    f"Precondition synthesis: add non-zero divisor guard `requires {{ {denom} > 0 }}`",
                    _inject_requires(src, f"{denom} > 0"),
                ))

    return candidates


def cegis_repair(src: str) -> Dict[str, Any]:
    t0 = time.perf_counter()
    trace: List[Dict[str, Any]] = []

    # Iteration 0: Initial verification
    init_res = vc.verify_rattle_function(src)
    if init_res["verdict"] == "PROVED":
        return {
            "status": "ALREADY_PROVED",
            "iterations": 0,
            "repaired_code": src,
            "repair_strategy": "None needed — original .rt function already universally proved.",
            "trace": [{"iteration": 0, "verdict": "PROVED"}],
            "o3_elf": None,
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }

    first_fail = next(o for o in init_res["obligations"] if not o["proved"])
    trace.append({
        "iteration": 0,
        "verdict": "REFUTED",
        "failing_obligation": first_fail["obligation"],
        "counterexample": first_fail["counterexample"],
    })

    # Try synthesized candidates until Z3 universally proves one
    candidates = _generate_candidates(src, first_fail["obligation"])
    for idx, (strategy, cand_src) in enumerate(candidates, 1):
        try:
            cand_res = vc.verify_rattle_function(cand_src)
        except Exception as exc:
            trace.append({"iteration": idx, "strategy": strategy, "verdict": "ERROR", "error": str(exc)})
            continue

        trace.append({
            "iteration": idx,
            "strategy": strategy,
            "verdict": cand_res["verdict"],
            "obligations": f"{cand_res['obligations_proved']}/{cand_res['obligations_total']}",
        })
        if cand_res["verdict"] == "PROVED":
            # Bonus: compile repaired function through RattleOpt O3 + ELF64 if supported!
            o3_info = None
            try:
                o3 = opt.optimize_and_emit_elf(cand_src)
                if o3["verified"]:
                    o3_info = {
                        "o0_bytes": o3["o0_bytes"],
                        "o3_bytes": o3["o3_bytes"],
                        "reduction_pct": o3["reduction_pct"],
                        "translation_validation": o3["translation_validation"],
                        "elf64_bytes": o3["elf64"]["total_bytes"],
                        "elf64_sha256": o3["elf64"]["sha256"],
                    }
            except Exception:
                o3_info = None

            return {
                "status": "REPAIRED_AND_PROVED",
                "function": cand_res["function"],
                "iterations": idx,
                "repair_strategy": strategy,
                "repaired_code": cand_src.strip(),
                "trace": trace,
                "o3_elf": o3_info,
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            }

    return {
        "status": "UNREPAIRED",
        "function": init_res["function"],
        "iterations": len(candidates),
        "repair_strategy": None,
        "repaired_code": src,
        "trace": trace,
        "o3_elf": None,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


if __name__ == "__main__":
    buggy_suite = [
        ("midpoint_overflow_bug", """
            #[total]
            pub fn midpoint_overflow_bug(lo: u64, hi: u64) -> u64
                requires { lo <= hi }
                ensures bounds { lo <= result && result <= hi }
            {
                (lo + hi) / 2
            }
        """),
        ("unguarded_sub_bug", """
            #[total]
            pub fn unguarded_sub_bug(a: u64, b: u64) -> u64
                ensures non_increasing { result <= a }
            {
                a - b
            }
        """),
        ("div_by_zero_bug", """
            #[total]
            pub fn div_by_zero_bug(total: u64, count: u64) -> u64
                ensures bound { result <= total }
            {
                total / count
            }
        """),
        ("unguarded_add_bug", """
            #[total]
            pub fn unguarded_add_bug(a: u64, b: u64) -> u64
                ensures monotonic { result >= a }
            {
                a + b
            }
        """),
    ]

    results = []
    for name, code in buggy_suite:
        r = cegis_repair(code)
        assert r["status"] == "REPAIRED_AND_PROVED", f"CEGIS failed on {name}: {r}"
        results.append(r)
        o3_str = f"O3={r['o3_elf']['o3_bytes']}B ELF64={r['o3_elf']['elf64_bytes']}B" if r["o3_elf"] else "MIR-only (div)"
        print(f"{name:22s} | {r['status']} (iter={r['iterations']}, {r['duration_ms']:6.1f}ms) | {o3_str} | {r['repair_strategy']}")

    Path(__file__).with_name("cegis_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
