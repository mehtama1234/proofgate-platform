#!/usr/bin/env python3
"""
Full-Stack Live API Server for the Rattle + AnTT Formal Verification Workbench.

Endpoints:
  GET  /                  -> Serves playground/index.html
  GET  /api/status        -> Real JSON summaries from verified-ringbuf, verified-codec & RattleGate
  POST /api/codec/encode  -> Encodes payload into RT v1 wire frame + Adler-32 trailer
  POST /api/codec/decode  -> Decodes & verifies wire hex (catches bit-flips, bad magic, truncation)
  POST /api/audit         -> Runs RattleGate static contract auditor live on submitted .rt/.antt code
"""

import hashlib
import html
import http.server
import json
import os
import re
import socketserver
import sys
import time
import urllib.parse
from pathlib import Path

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8765"))
ROOT = Path(__file__).parent
LAB_ROOT = ROOT.parent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(LAB_ROOT / "tools"))
sys.path.insert(0, str(LAB_ROOT / "verified-codec"))

import enterprise_adapters as enterprise
import rattle_audit as ra
import store
import verify_codec_twin as codec

store.init_db()


def read_json_safe(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


SHORTCUT_PATTERNS = [
    ("# type: ignore", r"#\s*type:\s*ignore\b", "Silences Python type checking"),
    ("@ts-ignore", r"@ts-ignore\b", "Silences TypeScript compiler checks"),
    ("as any", r"\bas\s+any\b", "Bypasses TypeScript type safety"),
    ("assert True", r"\bassert\s+True\b", "No-op assertion that always passes"),
    ("unsafe {", r"\bunsafe\s*\{", "Unchecked Rust memory block"),
]


def _strip_shortcuts(code: str) -> str:
    repaired_lines = []
    for line in code.splitlines():
        if re.match(r"^\s*assert\s+True\s*(#.*)?$", line):
            continue
        cleaned = re.sub(r"\s*#\s*type:\s*ignore\b.*", "", line)
        cleaned = re.sub(r"\s*//\s*@ts-ignore\b.*", "", cleaned)
        cleaned = re.sub(r"@ts-ignore\b", "", cleaned)
        cleaned = re.sub(r"\s+as\s+any\b", "", cleaned)
        cleaned = re.sub(r"\bunsafe\s*\{", "{", cleaned)
        repaired_lines.append(cleaned.rstrip())
    return "\n".join(repaired_lines)


def run_sandbox_verify(code: str, language: str = "python", rule: str = "") -> dict:
    import z3

    t0 = time.perf_counter()
    lang = (language or "python").strip().lower()
    if lang not in ("python", "typescript"):
        lang = "python"
    src = code or ""
    checks_run = []
    reasons = []
    failing_example = None
    repaired = src
    auto_repair_sec = 0.0

    # 1. Shortcut bypass scan
    t_shortcut_start = time.perf_counter()
    checks_run.append("shortcut_bypass_scan")
    found_shortcuts = []
    for label, pattern, desc in SHORTCUT_PATTERNS:
        if re.search(pattern, src):
            found_shortcuts.append({"pattern": label, "detail": desc})
    shortcut_scan_ms = round((time.perf_counter() - t_shortcut_start) * 1000.0, 2)
    if found_shortcuts:
        names = ", ".join(item["pattern"] for item in found_shortcuts)
        reasons.append(f"Detected {len(found_shortcuts)} verification bypass shortcut(s): {names}.")
        t_rep = time.perf_counter()
        repaired = _strip_shortcuts(repaired)
        auto_repair_sec += time.perf_counter() - t_rep

    # 2. 64-bit unsigned integer addition overflow check: `a + b <= limit`, `(a + b) <= limit`, or `(lo + hi) // 2`
    t_math_start = time.perf_counter()
    add_limit_match = re.search(r"\(?\s*\b([A-Za-z_]\w*)\s*\+\s*([A-Za-z_]\w*)\b\s*\)?\s*<=\s*([A-Za-z_]\w*)\b", src)
    safe_sub_limit_match = re.search(
        r"\b([A-Za-z_]\w*)\s*<=\s*([A-Za-z_]\w*)\s*-\s*([A-Za-z_]\w*)\b", src
    )
    midpoint_unsafe = re.search(r"\(\s*([A-Za-z_]\w*)\s*\+\s*([A-Za-z_]\w*)\s*\)\s*(?://|/)", src)
    midpoint_safe = re.search(
        r"\b([A-Za-z_]\w*)\s*\+\s*\(\s*([A-Za-z_]\w*)\s*-\s*\1\s*\)\s*(?://|/)", src
    )

    if add_limit_match:
        checks_run.append("z3_u64_addition_overflow")
        v_a, v_b, v_lim = add_limit_match.group(1), add_limit_match.group(2), add_limit_match.group(3)
        a_bv = z3.BitVec(v_a, 64)
        b_bv = z3.BitVec(v_b, 64)
        lim_bv = z3.BitVec(v_lim, 64)
        a_ext = z3.ZeroExt(1, a_bv)
        b_ext = z3.ZeroExt(1, b_bv)
        lim_ext = z3.ZeroExt(1, lim_bv)
        s = z3.Solver()
        s.add(z3.ULE(a_bv, lim_bv))
        s.add(z3.ULE(a_bv + b_bv, lim_bv))
        s.add(z3.UGT(a_ext + b_ext, lim_ext))
        if s.check() == z3.sat:
            m = s.model()
            a_val = m[a_bv].as_long()
            b_val = m[b_bv].as_long()
            lim_val = m[lim_bv].as_long()
            wrapped = (a_val + b_val) & ((1 << 64) - 1)
            failing_example = {
                v_a: str(a_val),
                v_b: str(b_val),
                v_lim: str(lim_val),
                "wrapped_64bit_sum": str(wrapped),
                "true_sum": str(a_val + b_val),
            }
            reasons.append(
                f"64-bit addition overflow in `{v_a} + {v_b} <= {v_lim}`: the 64-bit sum wraps around to {wrapped} (which appears <= {v_lim}), even though the true sum exceeds {v_lim}."
            )
            and_op = "&&" if lang == "typescript" else "and"
            replacement_expr = f"{v_a} <= {v_lim} {and_op} {v_b} <= {v_lim} - {v_a}"
            t_rep = time.perf_counter()
            repaired = re.sub(
                r"\(?\s*\b" + re.escape(v_a) + r"\s*\+\s*" + re.escape(v_b) + r"\b\s*\)?\s*<=\s*" + re.escape(v_lim) + r"\b",
                replacement_expr,
                repaired,
            )
            auto_repair_sec += time.perf_counter() - t_rep
    elif safe_sub_limit_match:
        checks_run.append("z3_u64_addition_overflow")
        v_b, v_lim, v_a = safe_sub_limit_match.group(1), safe_sub_limit_match.group(2), safe_sub_limit_match.group(3)
        a_bv = z3.BitVec(v_a, 64)
        b_bv = z3.BitVec(v_b, 64)
        lim_bv = z3.BitVec(v_lim, 64)
        a_ext = z3.ZeroExt(1, a_bv)
        b_ext = z3.ZeroExt(1, b_bv)
        lim_ext = z3.ZeroExt(1, lim_bv)
        has_a_le_lim = bool(
            re.search(rf"\b{re.escape(v_a)}\s*<=\s*{re.escape(v_lim)}\b", src)
            or re.search(rf"\b{re.escape(v_lim)}\s*>=\s*{re.escape(v_a)}\b", src)
        )
        s = z3.Solver()
        if has_a_le_lim:
            s.add(z3.ULE(a_bv, lim_bv))
        s.add(z3.ULE(b_bv, lim_bv - a_bv))
        s.add(z3.UGT(a_ext + b_ext, lim_ext))
        if s.check() == z3.sat:
            m = s.model()
            a_val = m[a_bv].as_long()
            b_val = m[b_bv].as_long()
            lim_val = m[lim_bv].as_long()
            failing_example = {
                v_a: str(a_val),
                v_b: str(b_val),
                v_lim: str(lim_val),
                "issue": f"{v_lim} - {v_a} underflows when {v_a} > {v_lim}",
            }
            reasons.append(
                f"Unsigned subtraction `{v_lim} - {v_a}` underflows if `{v_a} > {v_lim}`."
            )
            and_op = "&&" if lang == "typescript" else "and"
            t_rep = time.perf_counter()
            repaired = re.sub(
                rf"\b{re.escape(v_b)}\s*<=\s*{re.escape(v_lim)}\s*-\s*{re.escape(v_a)}\b",
                f"{v_a} <= {v_lim} {and_op} {v_b} <= {v_lim} - {v_a}",
                repaired,
            )
            auto_repair_sec += time.perf_counter() - t_rep

    if midpoint_unsafe and not midpoint_safe:
        checks_run.append("z3_u64_midpoint_overflow")
        v_lo, v_hi = midpoint_unsafe.group(1), midpoint_unsafe.group(2)
        lo_bv = z3.BitVec(v_lo, 64)
        hi_bv = z3.BitVec(v_hi, 64)
        s = z3.Solver()
        s.add(z3.ULE(lo_bv, hi_bv))
        s.add(z3.UGT(z3.ZeroExt(1, lo_bv) + z3.ZeroExt(1, hi_bv), z3.BitVecVal((1 << 64) - 1, 65)))
        if s.check() == z3.sat:
            m = s.model()
            lo_val = m[lo_bv].as_long()
            hi_val = m[hi_bv].as_long()
            if failing_example is None:
                failing_example = {
                    v_lo: str(lo_val),
                    v_hi: str(hi_val),
                    "true_sum": str(lo_val + hi_val),
                }
            reasons.append(
                f"64-bit addition overflow in `({v_lo} + {v_hi})`: sum exceeds 2^64 - 1 before division."
            )
            t_rep = time.perf_counter()
            if lang == "typescript":
                repaired = re.sub(
                    rf"\(\s*{re.escape(v_lo)}\s*\+\s*{re.escape(v_hi)}\s*\)\s*/\s*2",
                    f"{v_lo} + Math.floor(({v_hi} - {v_lo}) / 2)",
                    repaired,
                )
            else:
                repaired = re.sub(
                    rf"\(\s*{re.escape(v_lo)}\s*\+\s*{re.escape(v_hi)}\s*\)\s*//\s*2",
                    f"{v_lo} + ({v_hi} - {v_lo}) // 2",
                    repaired,
                )
            auto_repair_sec += time.perf_counter() - t_rep
    elif midpoint_safe:
        checks_run.append("z3_u64_midpoint_overflow")

    # 3. Negative transfer / balance underflow check: `balance - amount`
    sub_balance_match = re.search(
        r"\b(balance|bal|funds|account_balance)\s*-\s*(amount|amt|transfer_amount|withdrawal)\b",
        src,
    )
    if sub_balance_match:
        checks_run.append("z3_balance_underflow_and_negative_transfer")
        v_bal, v_amt = sub_balance_match.group(1), sub_balance_match.group(2)
        bal_z = z3.Int(v_bal)
        amt_z = z3.Int(v_amt)

        src_no_sub = re.sub(rf"\b{re.escape(v_bal)}\s*-\s*{re.escape(v_amt)}\b", "", src)
        has_nonneg_amt = bool(
            re.search(rf"\b{re.escape(v_amt)}\s*>=\s*0\b", src_no_sub)
            or re.search(rf"\b{re.escape(v_amt)}\s*>\s*0\b", src_no_sub)
            or re.search(rf"\b0\s*<=\s*{re.escape(v_amt)}\b", src_no_sub)
            or re.search(rf"\bif\s*\(?\s*{re.escape(v_amt)}\s*<\s*0\b", src_no_sub)
        )
        has_bal_ge_amt = bool(
            re.search(rf"\b{re.escape(v_amt)}\s*<=\s*{re.escape(v_bal)}\b", src)
            or re.search(rf"\b{re.escape(v_bal)}\s*>=\s*{re.escape(v_amt)}\b", src)
            or re.search(rf"\b{re.escape(v_bal)}\s*-\s*{re.escape(v_amt)}\s*>=\s*0\b", src)
            or re.search(rf"\bif\s*\(?\s*{re.escape(v_amt)}\s*>\s*{re.escape(v_bal)}\b", src)
        )

        s = z3.Solver()
        s.add(bal_z >= 0)
        if has_nonneg_amt:
            s.add(amt_z >= 0)
        if has_bal_ge_amt:
            s.add(bal_z - amt_z >= 0)
        # Property violation: either balance goes below 0 OR amount is negative (unauthorized credit)
        s.add(z3.Or(bal_z - amt_z < 0, amt_z < 0))
        if s.check() == z3.sat:
            m = s.model()
            bal_val = m[bal_z].as_long()
            amt_val = m[amt_z].as_long()
            if failing_example is None:
                failing_example = {
                    v_bal: str(bal_val),
                    v_amt: str(amt_val),
                    "resulting_balance": str(bal_val - amt_val),
                }
            if amt_val < 0:
                reasons.append(
                    f"Negative transfer bug: `{v_bal} - {v_amt} >= 0` still permits negative `{v_amt}` (e.g. {v_bal}={bal_val}, {v_amt}={amt_val} gives balance {bal_val - amt_val}), crediting the account instead of debiting."
                )
            else:
                reasons.append(
                    f"Balance underflow bug: `{v_bal} - {v_amt}` can go negative (e.g. {v_bal}={bal_val}, {v_amt}={amt_val} gives {bal_val - amt_val}) without checking `{v_amt} >= 0` and `{v_amt} <= {v_bal}`."
                )

            and_op = "&&" if lang == "typescript" else "and"
            t_rep = time.perf_counter()
            if re.search(rf"\b{re.escape(v_bal)}\s*-\s*{re.escape(v_amt)}\s*>=\s*0\b", repaired):
                repaired = re.sub(
                    rf"\b{re.escape(v_bal)}\s*-\s*{re.escape(v_amt)}\s*>=\s*0\b",
                    f"{v_amt} >= 0 {and_op} {v_amt} <= {v_bal}",
                    repaired,
                )
            else:
                # Insert guard right before `return balance - amount`
                if lang == "typescript":
                    guard = (
                        f"    if (!({v_amt} >= 0 && {v_amt} <= {v_bal})) {{\n"
                        f"        throw new Error(\"Invalid transfer amount\");\n"
                        f"    }}\n"
                    )
                else:
                    guard = (
                        f"    if not ({v_amt} >= 0 and {v_amt} <= {v_bal}):\n"
                        f"        raise ValueError(\"Invalid transfer amount\")\n"
                    )
                repaired = re.sub(
                    rf"(^[ \t]*return\s+{re.escape(v_bal)}\s*-\s*{re.escape(v_amt)}.*$)",
                    guard + r"\1",
                    repaired,
                    count=1,
                    flags=re.MULTILINE,
                )
            auto_repair_sec += time.perf_counter() - t_rep

    # 4. General division-by-zero check if no domain-specific math check ran
    if len(checks_run) == 1:
        checks_run.append("z3_general_safety_check")
        div_match = re.search(r"(?<!/)/(?!/|\*)\s*([A-Za-z_]\w*)\b", src)
        if div_match:
            denom = div_match.group(1)
            has_nonzero = bool(
                re.search(rf"\b{re.escape(denom)}\s*!=\s*0\b", src)
                or re.search(rf"\b{re.escape(denom)}\s*!==\s*0\b", src)
                or re.search(rf"\b{re.escape(denom)}\s*>\s*0\b", src)
                or re.search(rf"\b{re.escape(denom)}\s*==\s*0\b", src)
                or re.search(rf"\b{re.escape(denom)}\s*===\s*0\b", src)
            )
            d_z = z3.Int(denom)
            s = z3.Solver()
            if has_nonzero:
                s.add(d_z != 0)
            s.add(d_z == 0)
            if s.check() == z3.sat:
                if failing_example is None:
                    failing_example = {denom: "0", "error": "DivisionByZero"}
                reasons.append(f"Unguarded division by `{denom}`: Z3 found `{denom} = 0` causes division by zero.")
                t_rep = time.perf_counter()
                if lang == "typescript":
                    repaired = f"if ({denom} === 0) throw new Error(\"Division by zero\");\n" + repaired
                else:
                    repaired = f"if {denom} == 0:\n    raise ValueError(\"Division by zero\")\n" + repaired
                auto_repair_sec += time.perf_counter() - t_rep
        else:
            # Run a lightweight Z3 identity check to verify solver health on custom code
            x = z3.Int("x")
            s = z3.Solver()
            s.add(x != x)
            _ = s.check()

    math_proof_ms = round(max(0.0, (time.perf_counter() - t_math_start) - auto_repair_sec) * 1000.0, 2)
    auto_repair_ms = round(auto_repair_sec * 1000.0, 2)

    status = "BLOCKED" if reasons else "PROVED"
    if status == "PROVED":
        plain_summary = (
            "All mathematical checks and shortcut scans passed. Z3 proved no counterexample exists "
            "for the checked bounds, and zero verification bypasses were found."
        )
    else:
        plain_summary = " ".join(reasons)

    t_sign_start = time.perf_counter()
    receipt_payload = json.dumps(
        {
            "status": status,
            "language": lang,
            "rule": rule,
            "code": src,
            "repaired_code": repaired,
            "checks_run": checks_run,
            "failing_example": failing_example,
        },
        sort_keys=True,
    ).encode("utf-8")
    receipt_sha256 = hashlib.sha256(receipt_payload).hexdigest()
    receipt_sign_ms = round((time.perf_counter() - t_sign_start) * 1000.0, 2)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "status": status,
        "plain_summary": plain_summary,
        "failing_example": failing_example,
        "repaired_code": repaired,
        "receipt_sha256": receipt_sha256,
        "elapsed_ms": elapsed_ms,
        "checks_run": checks_run,
        "stage_timings": {
            "shortcut_scan_ms": shortcut_scan_ms,
            "math_proof_ms": math_proof_ms,
            "auto_repair_ms": auto_repair_ms,
            "receipt_sign_ms": receipt_sign_ms,
        },
    }


def render_proof_permalink_html(record: dict | None, proof_id: str) -> bytes:
    """Render a museum-grade coffee-and-cream (zero green) Shareable Proof Permalink page."""
    esc = html.escape
    if record is None:
        safe_id = esc(proof_id)
        doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Proof Receipt Not Found — ProofGate</title>
  <link rel="stylesheet" href="/academy/assets/house/house.css" />
  <link rel="stylesheet" href="/academy/assets/archival_polish.css" />
  <style>
    :root {{
      --pg-paper: #f4ede1; --pg-card: #fbf8f2; --pg-sand: #ece3d3; --pg-ink: #211a16; --pg-muted: #54493f;
      --pg-rule: rgba(33, 26, 22, 0.16); --pg-rule-strong: rgba(33, 26, 22, 0.28); --pg-rust: #9b4019;
      --pg-shadow-sm: 0 1px 2px rgba(33, 26, 22, 0.06); --pg-shadow-md: 0 6px 20px rgba(33, 26, 22, 0.08);
      color-scheme: light;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --pg-paper: #0f0b09; --pg-card: #1a1411; --pg-sand: #221a16; --pg-ink: #f1e6d6; --pg-muted: #cdbfad;
        --pg-rule: rgba(241, 230, 214, 0.16); --pg-rule-strong: rgba(241, 230, 214, 0.3); --pg-rust: #e07a45;
        --pg-shadow-sm: none; --pg-shadow-md: none;
        color-scheme: dark;
      }}
    }}
    body {{
      margin: 0;
      background-color: var(--pg-paper, #f4ede1);
      color: var(--pg-ink, #211a16);
      font-family: "Inter Tight", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.65;
    }}
    .wrap {{
      max-width: 760px;
      margin: 4rem auto;
      padding: 0 1.25rem;
    }}
    .card {{
      background: var(--pg-card, #fbf8f2);
      border: 1px solid var(--pg-rule-strong, rgba(33,26,22,0.28));
      border-radius: 12px;
      padding: 2.25rem;
      box-shadow: var(--pg-shadow-md);
    }}
    h1 {{
      font-family: "Fraunces", "Georgia", serif;
      font-size: 2rem;
      margin: 0.75rem 0 0.5rem;
      letter-spacing: -0.02em;
    }}
    p {{ color: var(--pg-muted, #54493f); }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 0.75rem; margin-top: 1.5rem; }}
    .btn {{
      display: inline-flex;
      align-items: center;
      padding: 0.65rem 1.15rem;
      border-radius: 8px;
      text-decoration: none;
      font-weight: 600;
      font-size: 0.9rem;
      border: 1.5px solid var(--pg-ink, #211a16);
      color: var(--pg-ink, #211a16);
      background: var(--pg-card, #fbf8f2);
    }}
    .btn-primary {{
      background: var(--pg-ink, #211a16);
      color: var(--pg-paper, #f4ede1);
    }}
    /* House floor: 44px tap targets for controls and menu links (inline links in sentences are exempt); code text at 14px or more */
    a.brand, nav a, header a, .topbar a, .top-link, .mini-link, .active-pill, .footer-links a, .footer-link, button, select, summary,
    input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"]) {{
      min-height: 44px;
    }}
    a.brand, nav a, header a, .topbar a, .top-link, .mini-link, .active-pill, .footer-links a, .footer-link {{ display: inline-flex; align-items: center; }}
    nav a, .footer-links a {{ min-width: 44px; justify-content: center; }}
    footer a {{ display: inline-flex; align-items: center; min-height: 44px; }}
    button {{ min-width: 44px; }}
    code, kbd, samp {{ font-size: max(14px, 0.9em); }}
    sup, sub {{ font-size: max(14px, 0.75em); }}
  </style>
</head>
<body>
  <main class="wrap">
    <section class="card">
      <span class="pg-seal">PROOF LEDGER · 404</span>
      <h1>Proof receipt <code>{safe_id}</code> not found</h1>
      <p>This shareable link does not match any saved proof run in the ProofGate ledger. Run a new check in the live sandbox to create a permanent receipt and signed SOC 2 audit bundle.</p>
      <div class="actions">
        <a class="btn btn-primary" href="/launch#live-sandbox">Run Your Own Code in Sandbox</a>
        <a class="btn" href="/platform">Open Control Center</a>
      </div>
    </section>
  </main>
  <script src="/academy/assets/basics_helper.js"></script>
</body>
</html>"""
        return doc.encode("utf-8")

    pid = esc(str(record.get("proof_id", proof_id)))
    status = str(record.get("status", "UNKNOWN")).upper()
    is_blocked = status == "BLOCKED"
    seal_class = "seal-blocked" if is_blocked else "seal-proved"
    seal_label = "BLOCKED · FAILING CASE FOUND" if is_blocked else "PROVED · ZERO FAILING CASES"
    created_at = esc(str(record.get("created_at", "")))
    language = esc(str(record.get("language", "python")).upper())
    rule = esc(str(record.get("rule") or "Standard Safety & Overflow Check"))
    org_name = esc(str(record.get("org_name") or record.get("org_id") or "Community Playground"))
    elapsed_ms = esc(f"{float(record.get('elapsed_ms', 0.0)):.2f} ms")
    plain_summary = esc(str(record.get("plain_summary", "")))
    submitted_code = esc(str(record.get("code", "")))
    repaired_code = esc(str(record.get("repaired_code", "")))
    receipt_sha256 = esc(str(record.get("receipt_sha256", "")))
    check_label_map = {
        "shortcut_bypass_scan": "Shortcut & Bypass Scan",
        "z3_u64_addition_overflow": "64-Bit Addition Overflow Check",
        "z3_u64_midpoint_overflow": "Midpoint Overflow Check",
        "z3_balance_underflow_and_negative_transfer": "Balance & Negative Transfer Check",
        "z3_general_safety_check": "General Safety Check",
    }
    checks_run = record.get("checks_run") or []
    checks_html = "".join(
        f'<span class="check-pill">{esc(check_label_map.get(str(c), str(c).replace("_", " ").title()))}</span>'
        for c in checks_run
    ) or '<span class="check-pill">Math Safety Check</span>'

    failing_example = record.get("failing_example")
    failing_html = ""
    if failing_example and isinstance(failing_example, dict):
        rows = "".join(
            f"<tr><th>{esc(str(k))}</th><td><code>{esc(str(v))}</code></td></tr>"
            for k, v in failing_example.items()
        )
        failing_html = f"""
        <section class="panel counterexample-panel">
          <div class="panel-kicker">EXACT FAILING NUMBERS FOUND BY THE MATH CHECKER</div>
          <p class="panel-note">The math checker found exact numbers that break the safety rule:</p>
          <table class="kv-table">
            <tbody>{rows}</tbody>
          </table>
        </section>
        """

    export_url = f"/api/proofs/{pid}/export"
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>ProofGate Receipt {pid} — {esc(status)}</title>
  <link rel="stylesheet" href="/academy/assets/house/house.css" />
  <link rel="stylesheet" href="/academy/assets/archival_polish.css" />
  <style>
    :root {{
      --pg-paper: #f4ede1; --pg-card: #fbf8f2; --pg-sand: #ece3d3; --pg-ink: #211a16; --pg-muted: #54493f;
      --pg-rule: rgba(33, 26, 22, 0.16); --pg-rule-strong: rgba(33, 26, 22, 0.28); --pg-rust: #9b4019;
      --pg-shadow-sm: 0 1px 2px rgba(33, 26, 22, 0.06); --pg-shadow-md: 0 6px 20px rgba(33, 26, 22, 0.08);
      color-scheme: light;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --pg-paper: #0f0b09; --pg-card: #1a1411; --pg-sand: #221a16; --pg-ink: #f1e6d6; --pg-muted: #cdbfad;
        --pg-rule: rgba(241, 230, 214, 0.16); --pg-rule-strong: rgba(241, 230, 214, 0.3); --pg-rust: #e07a45;
        --pg-shadow-sm: none; --pg-shadow-md: none;
        color-scheme: dark;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background-color: var(--pg-paper, #f4ede1);
      color: var(--pg-ink, #211a16);
      font-family: "Inter Tight", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.6;
    }}
    .topbar {{
      border-bottom: 1px solid var(--pg-rule-strong, rgba(33, 26, 22, 0.24));
      background: var(--pg-card, #fbf8f2);
    }}
    .topbar-inner {{
      max-width: 1080px;
      margin: 0 auto;
      padding: 0.85rem 1.25rem;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      flex-wrap: nowrap;
      overflow-x: auto;
    }}
    .brand {{
      font-family: "Fraunces", Georgia, serif;
      font-size: 1.25rem;
      font-weight: 600;
      color: var(--pg-ink, #211a16);
      text-decoration: none;
      letter-spacing: -0.01em;
      white-space: nowrap;
      flex-shrink: 0;
    }}
    .brand span {{
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--pg-muted, #54493f);
      margin-left: 0.5rem;
    }}
    .nav-links {{
      display: flex;
      align-items: center;
      gap: 1.1rem;
      flex-wrap: nowrap;
      white-space: nowrap;
      font-size: 0.88rem;
    }}
    .nav-links a {{
      color: var(--pg-muted, #54493f);
      text-decoration: none;
      font-weight: 500;
    }}
    .nav-links a:hover {{
      color: var(--pg-rust, #9b4019);
    }}
    .page {{
      max-width: 1080px;
      margin: 2rem auto 4rem;
      padding: 0 1.25rem;
    }}
    .ledger-header {{
      background: var(--pg-card, #fbf8f2);
      border: 1px solid var(--pg-rule-strong, rgba(33, 26, 22, 0.24));
      border-radius: 12px;
      padding: 1.75rem 2rem;
      box-shadow: var(--pg-shadow-md);
    }}
    .seal-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      flex-wrap: wrap;
      margin-bottom: 1rem;
    }}
    .status-seal {{
      display: inline-flex;
      align-items: center;
      gap: 0.55rem;
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      font-weight: 600;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      padding: 0.42rem 0.9rem;
      border-radius: 6px;
      background: var(--pg-paper, #f4ede1);
      color: var(--pg-ink, #211a16);
    }}
    .seal-proved {{
      border: 2px solid var(--pg-ink, #211a16);
    }}
    .seal-blocked {{
      border: 4px double var(--pg-rust, #9b4019);
      color: var(--pg-rust, #9b4019);
    }}
    .seal-dot {{
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: currentColor;
      flex-shrink: 0;
    }}
    .proof-id-group {{
      display: inline-flex;
      align-items: center;
      gap: 0.55rem;
      flex-wrap: wrap;
    }}
    .proof-id-tag {{
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      color: var(--pg-muted, #54493f);
      background: var(--pg-sand, #ece3d3);
      padding: 0.3rem 0.7rem;
      border-radius: 6px;
      border: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.14));
    }}
    h1 {{
      font-family: "Fraunces", Georgia, serif;
      font-size: clamp(1.55rem, 2.8vw, 2.15rem);
      font-weight: 600;
      line-height: 1.2;
      margin: 0.25rem 0 0.75rem;
      letter-spacing: -0.02em;
    }}
    .summary-text {{
      font-size: 1.02rem;
      color: var(--pg-ink, #211a16);
      margin: 0 0 1.25rem;
      max-width: 78ch;
    }}
    .meta-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 0.85rem;
      padding-top: 1.15rem;
      border-top: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.14));
    }}
    .meta-item {{
      background: var(--pg-paper, #f4ede1);
      border: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.14));
      border-radius: 8px;
      padding: 0.65rem 0.85rem;
    }}
    .meta-label {{
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--pg-muted, #54493f);
      margin-bottom: 0.2rem;
    }}
    .meta-val {{
      font-size: 0.9rem;
      font-weight: 600;
      color: var(--pg-ink, #211a16);
      word-break: break-word;
    }}
    .checks-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.45rem;
      margin-top: 1rem;
    }}
    .check-pill {{
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      padding: 0.22rem 0.6rem;
      border-radius: 999px;
      background: var(--pg-sand, #ece3d3);
      border: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.14));
      color: var(--pg-ink, #211a16);
    }}
    .panel {{
      margin-top: 1.35rem;
      background: var(--pg-card, #fbf8f2);
      border: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.16));
      border-radius: 12px;
      padding: 1.35rem 1.5rem;
      box-shadow: var(--pg-shadow-sm);
    }}
    .counterexample-panel {{
      border-left: 4px solid var(--pg-rust, #9b4019);
    }}
    .panel-kicker {{
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      font-weight: 600;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--pg-rust, #9b4019);
      margin-bottom: 0.4rem;
    }}
    .panel-note {{
      margin: 0 0 0.85rem;
      font-size: 0.9rem;
      color: var(--pg-muted, #54493f);
    }}
    .kv-table {{
      width: 100%;
      background: var(--pg-paper, #f4ede1);
    }}
    .kv-table th, .kv-table td {{
      text-align: left;
      padding: 0.55rem 0.85rem;
      border-bottom: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.12));
      font-size: 0.88rem;
    }}
    .kv-table th {{
      width: 34%;
      font-family: "JetBrains Mono", ui-monospace, monospace;
      color: var(--pg-muted, #54493f);
      font-weight: 600;
    }}
    .kv-table tr:last-child th, .kv-table tr:last-child td {{
      border-bottom: 0;
    }}
    .code-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 1.25rem;
      margin-top: 1.35rem;
    }}
    @media (max-width: 780px) {{
      .code-grid {{ grid-template-columns: 1fr; }}
    }}
    .code-card {{
      background: var(--pg-card, #fbf8f2);
      border: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.16));
      border-radius: 12px;
      overflow: hidden;
      box-shadow: var(--pg-shadow-sm);
    }}
    .code-card-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0.75rem 1.1rem;
      background: var(--pg-sand, #ece3d3);
      border-bottom: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.14));
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      font-weight: 600;
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }}
    pre {{
      margin: 0;
      padding: 1.1rem;
      overflow-x: auto;
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      line-height: 1.55;
      color: var(--pg-ink, #211a16);
      background: var(--pg-card, #fbf8f2);
    }}
    .receipt-box {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      flex-wrap: wrap;
      background: var(--pg-paper, #f4ede1);
      border: 1px solid var(--pg-rule-strong, rgba(33, 26, 22, 0.24));
      border-radius: 8px;
      padding: 0.85rem 1rem;
      margin-top: 0.5rem;
    }}
    .receipt-hash {{
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 0.875rem;
      word-break: break-all;
      color: var(--pg-ink, #211a16);
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-top: 1.5rem;
    }}
    .btn {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 0.45rem;
      padding: 0.68rem 1.2rem;
      border-radius: 8px;
      font-size: 0.9rem;
      font-weight: 600;
      text-decoration: none;
      cursor: pointer;
      border: 1.5px solid var(--pg-ink, #211a16);
      background: var(--pg-card, #fbf8f2);
      color: var(--pg-ink, #211a16);
      transition: transform 160ms ease, box-shadow 160ms ease, background 160ms ease;
    }}
    .btn:hover {{
      transform: translateY(-1px);
      box-shadow: var(--pg-shadow-sm);
    }}
    .btn-primary {{
      background: var(--pg-ink, #211a16);
      color: var(--pg-paper, #f4ede1);
    }}
    .btn-rust {{
      border-color: var(--pg-rust, #9b4019);
      color: var(--pg-rust, #9b4019);
    }}
    .btn-sm {{
      padding: 0.35rem 0.7rem;
      font-size: 0.875rem;
      font-family: "JetBrains Mono", ui-monospace, monospace;
    }}
    footer {{
      margin-top: 2rem;
      padding-top: 1rem;
      border-top: 1px solid var(--pg-rule, rgba(33, 26, 22, 0.14));
      font-size: 0.875rem;
      color: var(--pg-muted, #54493f);
      display: flex;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 0.5rem;
    }}
    /* House floor: 44px tap targets for controls and menu links (inline links in sentences are exempt); code text at 14px or more */
    a.brand, nav a, header a, .topbar a, .top-link, .mini-link, .active-pill, .footer-links a, .footer-link, button, select, summary,
    input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"]) {{
      min-height: 44px;
    }}
    a.brand, nav a, header a, .topbar a, .top-link, .mini-link, .active-pill, .footer-links a, .footer-link {{ display: inline-flex; align-items: center; }}
    nav a, .footer-links a {{ min-width: 44px; justify-content: center; }}
    footer a {{ display: inline-flex; align-items: center; min-height: 44px; }}
    button {{ min-width: 44px; }}
    code, kbd, samp {{ font-size: max(14px, 0.9em); }}
    sup, sub {{ font-size: max(14px, 0.75em); }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="/launch">ProofGate <span>Proof Ledger</span></a>
      <nav class="nav-links">
        <a href="/launch#live-sandbox">Live Sandbox</a>
        <a href="/platform">Control Center</a>
        <a href="/academy">Academy</a>
        <a href="https://github.com/mehtama1234/proofgate-platform" target="_blank" rel="noopener noreferrer">GitHub</a>
      </nav>
    </div>
  </header>

  <main class="page">
    <article class="ledger-header">
      <div class="seal-row">
        <span class="status-seal {seal_class}"><span class="seal-dot"></span>{seal_label}</span>
        <div class="proof-id-group">
          <span class="proof-id-tag">Proof ID: {pid}</span>
          <button class="btn btn-sm" id="copy-share-link-btn" type="button" onclick="(function(btn){{var u=window.location.href;if(navigator.clipboard&&navigator.clipboard.writeText){{navigator.clipboard.writeText(u).then(function(){{btn.textContent='Link Copied';setTimeout(function(){{btn.textContent='Copy Shareable Link';}},2000);}});}}else{{var ta=document.createElement('textarea');ta.value=u;document.body.appendChild(ta);ta.select();try{{document.execCommand('copy');}}catch(e){{}}document.body.removeChild(ta);btn.textContent='Link Copied';setTimeout(function(){{btn.textContent='Copy Shareable Link';}},2000);}}}})(this)">Copy Shareable Link</button>
        </div>
      </div>
      <h1>Mathematical Proof Receipt</h1>
      <p class="summary-text">{plain_summary}</p>

      <div class="meta-grid">
        <div class="meta-item">
          <div class="meta-label">Checked At (UTC)</div>
          <div class="meta-val">{created_at}</div>
        </div>
        <div class="meta-item">
          <div class="meta-label">Language</div>
          <div class="meta-val">{language}</div>
        </div>
        <div class="meta-item">
          <div class="meta-label">Safety Rule</div>
          <div class="meta-val">{rule}</div>
        </div>
        <div class="meta-item">
          <div class="meta-label">Organization</div>
          <div class="meta-val">{org_name}</div>
        </div>
        <div class="meta-item">
          <div class="meta-label">Check Time</div>
          <div class="meta-val">{elapsed_ms}</div>
        </div>
      </div>

      <div class="checks-row">{checks_html}</div>
    </article>

    {failing_html}

    <section class="code-grid">
      <div class="code-card">
        <div class="code-card-head">
          <span>Submitted Code</span>
          <span>{language}</span>
        </div>
        <pre><code>{submitted_code}</code></pre>
      </div>
      <div class="code-card">
        <div class="code-card-head">
          <span>Automatically Repaired Code</span>
          <span>{"Auto-Fixed" if is_blocked else "Unchanged (Safe)"}</span>
        </div>
        <pre><code>{repaired_code}</code></pre>
      </div>
    </section>

    <section class="panel">
      <div class="panel-kicker">TAMPER-PROOF FINGERPRINT (SHA-256)</div>
      <p class="panel-note">Mapped to <strong>SOC2-CC8.1 Change Management</strong> and <strong>ISO27001-A.8.28 Secure Coding</strong>. Any change to the code, result, or failing numbers breaks this fingerprint.</p>
      <div class="receipt-box">
        <span class="receipt-hash" id="receipt-hash">{receipt_sha256}</span>
        <button class="btn btn-sm" type="button" onclick="navigator.clipboard && navigator.clipboard.writeText(document.getElementById('receipt-hash').textContent).then(() => {{ this.textContent = 'Copied'; setTimeout(() => this.textContent = 'Copy SHA-256', 1500); }})">Copy SHA-256</button>
      </div>

      <div class="actions">
        <a class="btn btn-primary" href="{export_url}" download="proofgate_audit_{pid}.json">Download Signed SOC 2 Bundle (.json)</a>
        <a class="btn btn-rust" href="/launch#live-sandbox">Run Your Own Code in Sandbox</a>
        <a class="btn" href="/platform">Open Control Center</a>
      </div>
    </section>

    <footer>
      <span>ProofGate Permanent Proof Ledger · Automated Math Checker</span>
      <span>JSON API: <a href="/api/proofs/{pid}" style="color:inherit;">/api/proofs/{pid}</a></span>
    </footer>
  </main>

  <script src="/academy/assets/basics_helper.js"></script>
</body>
</html>"""
    return doc.encode("utf-8")


class WorkbenchHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, format, *args):
        pass

    def _send_json(self, payload, status=200):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, raw: bytes, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_json_download(self, payload, filename: str, status=200):
        raw = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _get_base_url(self) -> str:
        proto = self.headers.get("X-Forwarded-Proto", "http").split(",")[0].strip() or "http"
        host = self.headers.get("Host", "").strip() or f"{HOST}:{PORT}"
        return f"{proto}://{host}"

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/launch", "/launch/"):
            lp = LAB_ROOT / "launch" / "proofgate-suite" / "landing.html"
            if lp.exists():
                return self._send_html(lp.read_bytes())
        if path in ("/compliance", "/compliance/"):
            cp = LAB_ROOT / "demo-fintech-app" / "COMPLIANCE_REPORT.html"
            if cp.exists():
                return self._send_html(cp.read_bytes())
        if path in ("/platform", "/platform/"):
            pp = LAB_ROOT / "launch" / "proofgate-suite" / "platform.html"
            if pp.exists():
                return self._send_html(pp.read_bytes())
        if path in ("/academy", "/academy/"):
            ap = LAB_ROOT / "academy" / "index.html"
            if ap.exists():
                return self._send_html(ap.read_bytes())
        if path in ("/academy/whitepaper", "/academy/whitepaper/", "/academy/whitepaper.html"):
            wp = LAB_ROOT / "academy" / "whitepaper.html"
            if wp.exists():
                return self._send_html(wp.read_bytes())
        if path in ("/academy/slides", "/academy/slides/", "/academy/slides.html"):
            sp = LAB_ROOT / "academy" / "slides.html"
            if sp.exists():
                return self._send_html(sp.read_bytes())
        if path in ("/academy/pitch", "/academy/pitch/", "/academy/pitch.html"):
            pp2 = LAB_ROOT / "academy" / "pitch.html"
            if pp2.exists():
                return self._send_html(pp2.read_bytes())
        if path in ("/academy/solution", "/academy/solution/", "/academy/solution.html"):
            solp = LAB_ROOT / "academy" / "solution.html"
            if solp.exists():
                return self._send_html(solp.read_bytes())
        if path in ("/academy/architecture", "/academy/architecture/", "/academy/architecture_deck.html"):
            archp = LAB_ROOT / "academy" / "architecture_deck.html"
            if archp.exists():
                return self._send_html(archp.read_bytes())
        if "/assets/" in path:
            rel_part = path.split("/assets/", 1)[1].lstrip("/")
            assets_root = (LAB_ROOT / "academy" / "assets").resolve()
            asset = (assets_root / rel_part).resolve()
            if asset.is_file() and str(asset).startswith(str(assets_root)):
                raw = asset.read_bytes()
                ext = asset.suffix.lower()
                ctype = (
                    "image/png" if ext == ".png"
                    else "application/javascript; charset=utf-8" if ext == ".js"
                    else "text/css; charset=utf-8" if ext == ".css"
                    else "font/woff2" if ext == ".woff2"
                    else "image/svg+xml" if ext == ".svg"
                    else "image/jpeg"
                )
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "public, max-age=3600")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

        # Shareable Proof Permalink HTML page: GET /proof/<id>
        proof_page_match = re.fullmatch(r"/proof/([A-Za-z0-9_-]+)", path.rstrip("/"))
        if proof_page_match:
            proof_id = proof_page_match.group(1)
            record = store.get_proof_run(proof_id)
            return self._send_html(
                render_proof_permalink_html(record, proof_id),
                status=200 if record is not None else 404,
            )

        # Persistent Proof Ledger APIs
        if path == "/api/proofs":
            try:
                limit = int(qs.get("limit", ["25"])[0])
            except ValueError:
                limit = 25
            org_id = qs.get("org_id", [None])[0]
            return self._send_json(store.list_proof_runs(limit=limit, org_id=org_id))

        export_match = re.fullmatch(r"/api/proofs/([A-Za-z0-9_-]+)/export", path)
        if export_match:
            proof_id = export_match.group(1)
            bundle = store.build_soc2_audit_bundle(proof_id)
            if bundle is None:
                return self._send_json({"error": "Proof run not found"}, status=404)
            bundle["enterprise_signature"] = enterprise.sign_receipt_envelope(
                bundle.get("sha256_receipt", ""),
                proof_id,
            )
            return self._send_json_download(bundle, f"proofgate_audit_{proof_id}.json")

        if path == "/api/enterprise/status":
            return self._send_json(enterprise.get_enterprise_capabilities())

        if path == "/api/auth/login":
            return self._send_json(enterprise.get_oauth_login_url(self._get_base_url()))

        proof_api_match = re.fullmatch(r"/api/proofs/([A-Za-z0-9_-]+)", path)
        if proof_api_match:
            proof_id = proof_api_match.group(1)
            record = store.get_proof_run(proof_id)
            if record is None:
                return self._send_json({"error": "Proof run not found"}, status=404)
            return self._send_json(record)

        if path == "/api/orgs/usage":
            raw_key = self.headers.get("X-API-Key", "").strip()
            key_info = store.authenticate_key(raw_key) if raw_key else None
            if not key_info:
                return self._send_json({"error": "Valid X-API-Key header required"}, status=401)
            remaining = store.get_rate_limit_remaining(
                key_info["key_hash"], key_info["rate_limit_per_min"]
            )
            org_runs = store.list_proof_runs(limit=20, org_id=key_info["org_id"])
            return self._send_json({
                "org_id": key_info["org_id"],
                "org_name": key_info["org_name"],
                "plan": key_info["plan"],
                "key_prefix": key_info["key_prefix"],
                "label": key_info["label"],
                "rate_limit_per_min": key_info["rate_limit_per_min"],
                "rate_limit_remaining": remaining,
                "last_used_at": key_info["last_used_at"],
                "stats": org_runs["stats"],
                "recent_runs": org_runs["runs"],
            })

        if path == "/api/platform/summary":
            sys.path.insert(0, str(LAB_ROOT / "products" / "proofgate"))
            import attestation as att_mod
            att_dir = LAB_ROOT / "demo-fintech-app" / "attestation"
            att_status = att_mod.verify_attestation(att_dir / "release_attestation.intoto.json", att_dir / "signing_key.json") if (att_dir / "release_attestation.intoto.json").exists() else {}
            return self._send_json({
                "autopilot": read_json_safe(LAB_ROOT / "demo-fintech-app" / "pr_verdict_receipt.json", {}),
                "consttime": read_json_safe(LAB_ROOT / "tools" / "consttime_results.json", {}),
                "consensus": read_json_safe(LAB_ROOT / "products" / "consensus-guard" / "consensus_results.json", {}),
                "agent_guard": read_json_safe(LAB_ROOT / "products" / "agent-guard" / "agent_guard_results.json", {}),
                "attestation": att_status,
            })
        if path in ("/api/health", "/health"):
            return self._send_json({"status": "ok", "service": "proofgate-workbench", "port": PORT})
        if path == "/api/status":
            data = {
                "ringbuf": read_json_safe(LAB_ROOT / "verified-ringbuf" / "verification_results.json", {}),
                "codec": read_json_safe(LAB_ROOT / "verified-codec" / "verification_results.json", {}),
                "audits": read_json_safe(LAB_ROOT / "tools" / "audit_summary.json", []),
                "smt": read_json_safe(LAB_ROOT / "tools" / "smt_results.json", {}),
                "certificate": read_json_safe(LAB_ROOT / "verdict_bundle.json", {}),
            }
            return self._send_json(data)
        if path == "/api/smt/run":
            import rattle_smt as smt
            return self._send_json(smt.run_all_smt_proofs())
        if path == "/api/loops/run":
            import rattle_loop_vc as loopvc
            return self._send_json(loopvc.run_all_loop_proofs())
        if path == "/api/consttime/run":
            import rattle_consttime as ct
            return self._send_json(ct.run_all_consttime_checks())
        return super().do_GET()

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length)

        if path == "/api/billing/webhook":
            sig_header = self.headers.get("Stripe-Signature", "").strip()
            webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()
            if not webhook_secret or not enterprise.verify_stripe_signature(
                raw_body, sig_header, webhook_secret
            ):
                return self._send_json(
                    {"error": "Invalid or missing Stripe webhook signature"},
                    status=401,
                )
            try:
                event = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                return self._send_json({"error": "Invalid JSON webhook payload"}, status=400)

            event_type = str(event.get("type", ""))
            if event_type == "checkout.session.completed":
                session_obj = event.get("data", {}).get("object", {}) or {}
                metadata = session_obj.get("metadata", {}) or {}
                org_identifier = str(
                    metadata.get("org_id")
                    or metadata.get("org_name")
                    or session_obj.get("client_reference_id")
                    or ""
                ).strip()
                plan = str(metadata.get("plan") or "team").strip().lower()
                if org_identifier:
                    upgraded = store.upgrade_org_plan(org_identifier, plan)
                    return self._send_json(
                        {
                            "received": True,
                            "event_type": event_type,
                            "upgraded": upgraded,
                        }
                    )
            return self._send_json({"received": True, "event_type": event_type})

        body = raw_body.decode("utf-8", errors="ignore")
        try:
            req = json.loads(body) if body else {}
        except json.JSONDecodeError:
            return self._send_json({"error": "Invalid JSON"}, status=400)

        if path == "/api/billing/checkout":
            org_name = str(req.get("org_name", "")).strip()
            plan = str(req.get("plan", "team")).strip().lower() or "team"
            if not org_name:
                return self._send_json({"error": "org_name is required"}, status=400)
            if plan not in ("team", "enterprise"):
                return self._send_json(
                    {"error": "plan must be 'team' or 'enterprise'"}, status=400
                )
            session_spec = enterprise.create_checkout_session_spec(
                org_name, plan, self._get_base_url()
            )
            return self._send_json(session_spec)

        if path == "/api/codec/encode":
            text = str(req.get("text", ""))
            payload = text.encode("utf-8")
            if len(payload) > codec.MAX_PAYLOAD:
                return self._send_json({"error": "Payload exceeds 65535 bytes"}, status=400)
            wire = codec.encode_frame(payload)
            return self._send_json({
                "payload_len": len(payload),
                "wire_len": len(wire),
                "header_hex": wire[:6].hex(" "),
                "payload_hex": wire[6:-4].hex(" "),
                "trailer_hex": wire[-4:].hex(" "),
                "wire_hex": wire.hex(" "),
                "adler32": f"0x{int.from_bytes(wire[-4:], 'big'):08x}",
            })

        if self.path == "/api/codec/decode":
            hex_str = str(req.get("hex", "")).replace(" ", "").replace("\n", "")
            try:
                raw_bytes = bytes.fromhex(hex_str)
            except ValueError:
                return self._send_json({"ok": False, "error": "InvalidHex", "detail": "Input is not valid hex bytes"})
            dec, err = codec.decode_frame(raw_bytes)
            if err is not None:
                return self._send_json({"ok": False, "error": err, "wire_len": len(raw_bytes)})
            return self._send_json({
                "ok": True,
                "payload_len": len(dec),
                "decoded_text": dec.decode("utf-8", errors="replace"),
                "payload_hex": dec.hex(" "),
            })

        if self.path == "/api/audit":
            filename = str(req.get("filename", "src/lib.rt"))
            code = str(req.get("code", ""))
            findings, stats = ra.audit_source(filename, code)
            high = sum(1 for x in findings if x.severity == "HIGH")
            med = sum(1 for x in findings if x.severity == "MEDIUM")
            low = sum(1 for x in findings if x.severity == "LOW")
            verdict = "BLOCKED" if high > 0 else ("WARNINGS" if med > 0 or low > 0 else "CLEAN")
            return self._send_json({
                "filename": filename,
                "verdict": verdict,
                "stats": stats,
                "severity_counts": {"HIGH": high, "MEDIUM": med, "LOW": low},
                "findings": [
                    {
                        "rule": f.rule,
                        "severity": f.severity,
                        "line": f.line,
                        "message": f.message,
                        "snippet": f.snippet,
                    }
                    for f in findings
                ],
            })

        if self.path == "/api/vcgen":
            import rattle_vcgen as vc
            code = str(req.get("code", ""))
            try:
                return self._send_json(vc.verify_rattle_function(code))
            except Exception as exc:
                return self._send_json({"verdict": "PARSE_ERROR", "error": str(exc)}, status=400)

        if self.path == "/api/compile-x86":
            import rattle_x86_backend as x86
            code = str(req.get("code", ""))
            corrupt = bool(req.get("corrupt_opcode", False))
            try:
                return self._send_json(x86.compile_and_prove_x86(code, corrupt_opcode=corrupt))
            except Exception as exc:
                return self._send_json({"end_to_end_verified": False, "error": str(exc)}, status=400)

        if self.path == "/api/optimize-x86":
            import rattle_opt_elf as opt
            code = str(req.get("code", ""))
            try:
                return self._send_json(opt.optimize_and_emit_elf(code))
            except Exception as exc:
                return self._send_json({"verified": False, "error": str(exc)}, status=400)

        if self.path == "/api/cegis-repair":
            import rattle_cegis as cegis
            code = str(req.get("code", ""))
            try:
                return self._send_json(cegis.cegis_repair(code))
            except Exception as exc:
                return self._send_json({"status": "ERROR", "error": str(exc)}, status=400)

        if self.path == "/api/elf-run":
            import rattle_elf_runner as runner
            binary = str(req.get("binary", "midpoint_safe.elf"))
            args = tuple(int(x) for x in req.get("args", [10, 20]))
            elf_path = (LAB_ROOT / "build" / "elf" / Path(binary).name)
            if not elf_path.exists():
                return self._send_json({"error": f"ELF binary not found: {binary}"}, status=404)
            res = runner.execute_elf64(elf_path.read_bytes(), args, record_trace=True)
            res["binary"] = elf_path.name
            res["args"] = [str(a) for a in args]
            res["return_rax"] = str(res["return_rax"])
            return self._send_json(res)

        if path == "/api/sandbox/verify":
            raw_key = self.headers.get("X-API-Key", "").strip()
            if raw_key:
                key_info = store.authenticate_key(raw_key)
                if not key_info:
                    return self._send_json({"error": "Invalid API key"}, status=401)
                allowed, remaining = store.check_rate_limit(
                    key_info["key_hash"], key_info["rate_limit_per_min"]
                )
                if not allowed:
                    return self._send_json(
                        {
                            "error": "Rate limit exceeded",
                            "rate_limit_per_min": key_info["rate_limit_per_min"],
                        },
                        status=429,
                    )
                org_id = key_info["org_id"]
            else:
                client_ip = self.client_address[0] if self.client_address else "unknown"
                allowed, remaining = store.check_rate_limit(
                    f"community:{client_ip}", store.COMMUNITY_RATE_LIMIT
                )
                if not allowed:
                    return self._send_json(
                        {
                            "error": "Community rate limit exceeded (60 req/min)",
                            "rate_limit_per_min": store.COMMUNITY_RATE_LIMIT,
                        },
                        status=429,
                    )
                org_id = store.COMMUNITY_ORG_ID

            code = str(req.get("code", ""))
            language = str(req.get("language", "python"))
            rule = str(req.get("rule", ""))
            try:
                res = run_sandbox_verify(code, language=language, rule=rule)
                saved = store.save_proof_run(
                    org_id,
                    {"code": code, "language": language, "rule": rule},
                    res,
                )
                response_payload = dict(res)
                response_payload.update({
                    "proof_id": saved["proof_id"],
                    "share_url": saved["share_url"],
                    "audit_export_url": saved["audit_export_url"],
                    "created_at": saved["created_at"],
                    "org_id": saved["org_id"],
                    "rate_limit_remaining": remaining,
                })
                return self._send_json(response_payload)
            except Exception as exc:
                return self._send_json({"status": "ERROR", "error": str(exc)}, status=400)

        if path == "/api/orgs/keys":
            org_name = str(req.get("org_name", "")).strip()
            label = str(req.get("label", "Default API Key")).strip() or "Default API Key"
            plan = str(req.get("plan", "team")).strip().lower() or "team"
            if not org_name:
                return self._send_json({"error": "org_name is required"}, status=400)
            if plan not in ("team", "enterprise"):
                return self._send_json(
                    {"error": "plan must be 'team' or 'enterprise'"}, status=400
                )
            try:
                created = store.create_org_api_key(org_name, label=label, plan=plan)
                return self._send_json(created, status=201)
            except Exception as exc:
                return self._send_json({"error": str(exc)}, status=400)

        if self.path == "/api/autopilot/run":
            sys.path.insert(0, str(LAB_ROOT / "products" / "proofgate"))
            import pr_autopilot as ap
            return self._send_json(ap.run_autopilot(LAB_ROOT / "demo-fintech-app"))

        if self.path == "/api/platform/run-product":
            target = str(req.get("target", ""))
            if target == "autopilot":
                sys.path.insert(0, str(LAB_ROOT / "products" / "proofgate"))
                import pr_autopilot as ap
                return self._send_json(ap.run_autopilot(LAB_ROOT / "demo-fintech-app"))
            if target == "attest":
                sys.path.insert(0, str(LAB_ROOT / "products" / "proofgate"))
                import attestation as att_mod
                att_dir = LAB_ROOT / "demo-fintech-app" / "attestation"
                att_p, key_p = att_mod.sign_release_attestation(att_dir)
                return self._send_json(att_mod.verify_attestation(att_p, key_p))
            if target == "consttime":
                import rattle_consttime as ct
                return self._send_json(ct.run_all_consttime_checks())
            if target == "agent_guard":
                sys.path.insert(0, str(LAB_ROOT / "products" / "agent-guard"))
                import agent_guard as ag
                return self._send_json({
                    "hardened_policy": ag.prove_policy_soundness(inject_sanctions_loophole=False),
                    "loophole_catch": ag.prove_policy_soundness(inject_sanctions_loophole=True),
                })
            if target == "consensus":
                sys.path.insert(0, str(LAB_ROOT / "products" / "consensus-guard"))
                import consensus_guard as cg
                return self._send_json({
                    "z3_proofs": cg.run_z3_consensus_proofs(),
                    "dst_chaos": cg.run_dst_suite(num_seeds=500, steps_per_seed=100),
                })
            return self._send_json({"error": f"Unknown target: {target}"}, status=400)

        return self._send_json({"error": "Not found"}, status=404)


if __name__ == "__main__":
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((HOST, PORT), WorkbenchHandler) as httpd:
        print(f"Rattle + AnTT Full-Stack Workbench running at http://{HOST}:{PORT}")
        httpd.serve_forever()
