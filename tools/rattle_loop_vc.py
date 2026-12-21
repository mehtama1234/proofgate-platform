#!/usr/bin/env python3
"""
RattleLoopVC — Inductive Loop-Invariant & Termination Prover (Hoare Logic over Z3 Bounded Integers).

Proves `while` loops universally for ALL 64-bit unsigned states WITHOUT unrolling via 4 Z3 obligations:
  1. INITIATION    : requires => Invariant(init_state)
  2. CONSECUTION   : Invariant(s) && cond(s) => Invariant(step(s))  (including [0, U64_MAX] safety!)
  3. TERMINATION   : Invariant(s) && cond(s) => 0 <= variant(step(s)) < variant(s)  (proves #[total]!)
  4. POSTCONDITION : Invariant(s) && !cond(s) => ensures(s)

Models Rattle's exact `ℕ` + `[0, U64_MAX]` range-bounded semantics (matching AnTT's `omega` / `RattleIntegers`).
"""

import json
import time
from pathlib import Path
from typing import Any, Dict
import z3

U64_MAX = (1 << 64) - 1


def _u64(x):
    return z3.And(x >= 0, x <= U64_MAX)


def _prove_ob(name: str, solver: z3.Solver, vars_map: Dict[str, Any]) -> Dict[str, Any]:
    res = solver.check()
    if res == z3.unsat:
        return {"obligation": name, "status": "PROVED (∀ 2^64)", "proved": True, "counterexample": None}
    ce = None
    if res == z3.sat:
        m = solver.model()
        ce = {k: str(m.evaluate(v, model_completion=True)) for k, v in vars_map.items()}
    return {"obligation": name, "status": "REFUTED (COUNTEREXAMPLE)", "proved": False, "counterexample": ce}


def prove_gauss_sum_loop(*, broken_invariant: bool = False) -> Dict[str, Any]:
    t0 = time.perf_counter()
    n, i, acc = z3.Ints("n i acc")
    req = z3.And(0 <= n, n <= 1_000_000_000)

    def inv(iv, av):
        if broken_invariant:
            return z3.And(0 <= iv, iv <= n, _u64(av))
        return z3.And(0 <= iv, iv <= n, _u64(av), 2 * av == iv * (iv + 1))

    cond = (i < n)
    i_next = i + 1
    acc_next = acc + i_next
    ens = (2 * acc == n * (n + 1))

    obs = []
    s1 = z3.Solver()
    s1.add(req, z3.Not(inv(0, 0)))
    obs.append(_prove_ob("LOOP_INITIATION", s1, {"n": n}))

    s2 = z3.Solver()
    s2.add(req, inv(i, acc), cond)
    s2.add(z3.Not(z3.And(_u64(i_next), _u64(acc_next), inv(i_next, acc_next))))
    obs.append(_prove_ob("LOOP_CONSECUTION_AND_SAFETY", s2, {"n": n, "i": i, "acc": acc}))

    s3 = z3.Solver()
    s3.add(req, inv(i, acc), cond, z3.Not(z3.And(0 <= n - i_next, n - i_next < n - i)))
    obs.append(_prove_ob("LOOP_TERMINATION_VARIANT", s3, {"n": n, "i": i}))

    s4 = z3.Solver()
    s4.add(req, inv(i, acc), z3.Not(cond), z3.Not(ens))
    obs.append(_prove_ob("LOOP_POSTCONDITION", s4, {"n": n, "i": i, "acc": acc}))

    all_ok = all(o["proved"] for o in obs)
    return {
        "loop": "gauss_sum_loop" + ("_weak_inv_bug" if broken_invariant else ""),
        "verdict": "PROVED" if all_ok else "REFUTED",
        "obligations_proved": sum(1 for o in obs if o["proved"]),
        "obligations_total": len(obs),
        "obligations": obs,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def prove_euclid_div_loop(*, non_terminating_bug: bool = False) -> Dict[str, Any]:
    t0 = time.perf_counter()
    n, d, q, r = z3.Ints("n d q r")
    req = z3.And(_u64(n), _u64(d)) if non_terminating_bug else z3.And(_u64(n), d > 0, d <= U64_MAX)

    def inv(qv, rv):
        return z3.And(_u64(qv), _u64(rv), qv <= n, rv <= n, qv * d + rv == n)

    cond = (r >= d)
    r_next = r - d
    q_next = q + 1
    ens = z3.And(q * d + r == n, r < d)

    obs = []
    s1 = z3.Solver()
    s1.add(req, z3.Not(inv(0, n)))
    obs.append(_prove_ob("LOOP_INITIATION", s1, {"n": n, "d": d}))

    s2 = z3.Solver()
    s2.add(req, inv(q, r), cond)
    s2.add(z3.Not(z3.And(_u64(r_next), _u64(q_next), inv(q_next, r_next))))
    obs.append(_prove_ob("LOOP_CONSECUTION_AND_SAFETY", s2, {"n": n, "d": d, "q": q, "r": r}))

    s3 = z3.Solver()
    s3.add(req, inv(q, r), cond, z3.Not(z3.And(0 <= r_next, r_next < r)))
    obs.append(_prove_ob("LOOP_TERMINATION_VARIANT", s3, {"n": n, "d": d, "r": r}))

    s4 = z3.Solver()
    s4.add(req, inv(q, r), z3.Not(cond), z3.Not(ens))
    obs.append(_prove_ob("LOOP_POSTCONDITION", s4, {"n": n, "d": d, "q": q, "r": r}))

    all_ok = all(o["proved"] for o in obs)
    return {
        "loop": "euclid_div_loop" + ("_nonterm_bug" if non_terminating_bug else ""),
        "verdict": "PROVED" if all_ok else "REFUTED",
        "obligations_proved": sum(1 for o in obs if o["proved"]),
        "obligations_total": len(obs),
        "obligations": obs,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def prove_ringbuf_init_loop() -> Dict[str, Any]:
    t0 = time.perf_counter()
    cap, i, len_buf = z3.Ints("cap i len_buf")
    req = z3.And(cap > 0, cap <= U64_MAX)

    def inv(iv, lv):
        return z3.And(0 <= iv, iv <= cap, lv == iv)

    cond = (i < cap)
    i_next = i + 1
    l_next = len_buf + 1
    ens = (len_buf == cap)

    obs = []
    s1 = z3.Solver()
    s1.add(req, z3.Not(inv(0, 0)))
    obs.append(_prove_ob("LOOP_INITIATION", s1, {"cap": cap}))

    s2 = z3.Solver()
    s2.add(req, inv(i, len_buf), cond, z3.Not(z3.And(_u64(i_next), _u64(l_next), inv(i_next, l_next))))
    obs.append(_prove_ob("LOOP_CONSECUTION_AND_SAFETY", s2, {"cap": cap, "i": i, "len_buf": len_buf}))

    s3 = z3.Solver()
    s3.add(req, inv(i, len_buf), cond, z3.Not(z3.And(0 <= cap - i_next, cap - i_next < cap - i)))
    obs.append(_prove_ob("LOOP_TERMINATION_VARIANT", s3, {"cap": cap, "i": i}))

    s4 = z3.Solver()
    s4.add(req, inv(i, len_buf), z3.Not(cond), z3.Not(ens))
    obs.append(_prove_ob("LOOP_POSTCONDITION", s4, {"cap": cap, "i": i, "len_buf": len_buf}))

    all_ok = all(o["proved"] for o in obs)
    return {
        "loop": "ringbuf_init_loop",
        "verdict": "PROVED" if all_ok else "REFUTED",
        "obligations_proved": sum(1 for o in obs if o["proved"]),
        "obligations_total": len(obs),
        "obligations": obs,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def run_all_loop_proofs() -> Dict[str, Any]:
    results = [
        prove_ringbuf_init_loop(),
        prove_gauss_sum_loop(broken_invariant=False),
        prove_euclid_div_loop(non_terminating_bug=False),
        prove_gauss_sum_loop(broken_invariant=True),
        prove_euclid_div_loop(non_terminating_bug=True),
    ]
    valid_ok = all(r["verdict"] == "PROVED" for r in results[:3])
    bugs_caught = all(r["verdict"] == "REFUTED" for r in results[3:])
    return {
        "valid_loops_proved": sum(1 for r in results[:3] if r["verdict"] == "PROVED"),
        "valid_loops_total": 3,
        "buggy_loops_refuted": sum(1 for r in results[3:] if r["verdict"] == "REFUTED"),
        "buggy_loops_total": 2,
        "all_passed": (valid_ok and bugs_caught),
        "results": results,
    }


if __name__ == "__main__":
    summary = run_all_loop_proofs()
    Path(__file__).with_name("loop_vc_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for r in summary["results"]:
        fail = next((o for o in r["obligations"] if not o["proved"]), None)
        extra = f"FAILED={fail['obligation']} CE={fail['counterexample']}" if fail else "ALL 4 HOARE OBLIGATIONS PROVED"
        print(f"{r['loop']:28s} | {r['verdict']:7s} ({r['obligations_proved']}/{r['obligations_total']}) | {r['duration_ms']:6.1f}ms | {extra}")
    assert summary["all_passed"]
