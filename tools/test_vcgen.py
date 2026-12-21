#!/usr/bin/env python3
"""
Automated test suite for RattleVC (`rattle_vcgen.py`):
  - 5 valid `.rt` functions that MUST be universally PROVED (UNSAT over all 2^64 inputs)
  - 3 buggy `.rt` functions that MUST be REFUTED with exact 64-bit Z3 counterexamples
"""

import json
from pathlib import Path
import rattle_vcgen as vc

CASES = [
    ("PROVED", """
        #[total]
        pub fn ringbuf_tail(cap: u64, head: u64, len: u64) -> u64
            requires { cap > 0 && head < cap && len < cap }
            ensures in_bounds { result < cap }
        {
            if head < cap - len {
                head + len
            } else {
                head - (cap - len)
            }
        }
    """),
    ("PROVED", """
        #[total]
        pub fn midpoint_safe(lo: u64, hi: u64) -> u64
            requires { lo <= hi }
            ensures bounds { lo <= result && result <= hi }
        {
            let diff = hi - lo;
            lo + (diff >> 1)
        }
    """),
    ("PROVED", """
        #[total]
        pub fn saturating_sub(a: u64, b: u64) -> u64
            ensures non_increasing { result <= a }
        {
            if a >= b { a - b } else { 0 }
        }
    """),
    ("PROVED", """
        #[total]
        pub fn escrow_release_seller(buyer: u64, seller: u64, locked: u64) -> u64
            requires { seller <= 18446744073709551615 - locked }
            ensures monotonic { result >= seller }
        {
            seller + locked
        }
    """),
    ("PROVED", """
        #[total]
        pub fn codec_u16_roundtrip(n: u64) -> u64
            requires { n <= 65535 }
            ensures exact { result ≡ n }
        {
            let hi = (n >> 8) & 255;
            let lo = n & 255;
            (hi << 8) | lo
        }
    """),
    # --- 3 Buggy Functions (MUST BE REFUTED BY Z3 WITH 64-BIT COUNTEREXAMPLES) ---
    ("REFUTED", """
        #[total]
        pub fn midpoint_overflow_bug(lo: u64, hi: u64) -> u64
            requires { lo <= hi }
            ensures bounds { lo <= result && result <= hi }
        {
            (lo + hi) / 2
        }
    """),
    ("REFUTED", """
        #[total]
        pub fn unguarded_sub_bug(a: u64, b: u64) -> u64
            ensures non_increasing { result <= a }
        {
            a - b
        }
    """),
    ("REFUTED", """
        #[total]
        pub fn div_by_zero_bug(total: u64, count: u64) -> u64
            ensures bound { result <= total }
        {
            total / count
        }
    """),
]


def run_suite():
    results = []
    for expected, src in CASES:
        r = vc.verify_rattle_function(src)
        ok = (r["verdict"] == expected)
        results.append({
            "function": r["function"],
            "expected": expected,
            "verdict": r["verdict"],
            "passed": ok,
            "obligations": f"{r['obligations_proved']}/{r['obligations_total']}",
            "duration_ms": r["duration_ms"],
            "first_refutation": next((o for o in r["obligations"] if not o["proved"]), None),
        })
        assert ok, f"Mismatch on {r['function']}: expected {expected}, got {r['verdict']}"

    out = {
        "total_cases": len(results),
        "valid_proved": sum(1 for x in results if x["expected"] == "PROVED" and x["passed"]),
        "buggy_refuted": sum(1 for x in results if x["expected"] == "REFUTED" and x["passed"]),
        "all_passed": all(x["passed"] for x in results),
        "cases": results,
    }
    Path(__file__).with_name("vcgen_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    for x in results:
        ce = x["first_refutation"]["counterexample"] if x["first_refutation"] else None
        ob = x["first_refutation"]["obligation"] if x["first_refutation"] else "ALL"
        print(f"{x['function']:24s} | {x['verdict']:7s} ({x['obligations']}) | {x['duration_ms']:6.1f}ms | {ob} | CE={ce}")


if __name__ == "__main__":
    run_suite()
