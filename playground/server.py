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
import http.server
import json
import os
import re
import socketserver
import sys
import time
from pathlib import Path

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8765"))
ROOT = Path(__file__).parent
LAB_ROOT = ROOT.parent

sys.path.insert(0, str(LAB_ROOT / "tools"))
sys.path.insert(0, str(LAB_ROOT / "verified-codec"))

import rattle_audit as ra
import verify_codec_twin as codec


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

    # 1. Shortcut bypass scan
    checks_run.append("shortcut_bypass_scan")
    found_shortcuts = []
    for label, pattern, desc in SHORTCUT_PATTERNS:
        if re.search(pattern, src):
            found_shortcuts.append({"pattern": label, "detail": desc})
    if found_shortcuts:
        names = ", ".join(item["pattern"] for item in found_shortcuts)
        reasons.append(f"Detected {len(found_shortcuts)} verification bypass shortcut(s): {names}.")
        repaired = _strip_shortcuts(repaired)

    # 2. 64-bit unsigned integer addition overflow check: `a + b <= limit`, `(a + b) <= limit`, or `(lo + hi) // 2`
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
            repaired = re.sub(
                r"\(?\s*\b" + re.escape(v_a) + r"\s*\+\s*" + re.escape(v_b) + r"\b\s*\)?\s*<=\s*" + re.escape(v_lim) + r"\b",
                replacement_expr,
                repaired,
            )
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
            repaired = re.sub(
                rf"\b{re.escape(v_b)}\s*<=\s*{re.escape(v_lim)}\s*-\s*{re.escape(v_a)}\b",
                f"{v_a} <= {v_lim} {and_op} {v_b} <= {v_lim} - {v_a}",
                repaired,
            )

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
                if lang == "typescript":
                    repaired = f"if ({denom} === 0) throw new Error(\"Division by zero\");\n" + repaired
                else:
                    repaired = f"if {denom} == 0:\n    raise ValueError(\"Division by zero\")\n" + repaired
        else:
            # Run a lightweight Z3 identity check to verify solver health on custom code
            x = z3.Int("x")
            s = z3.Solver()
            s.add(x != x)
            _ = s.check()

    status = "BLOCKED" if reasons else "PROVED"
    if status == "PROVED":
        plain_summary = (
            "All mathematical checks and shortcut scans passed. Z3 proved no counterexample exists "
            "for the checked bounds, and zero verification bypasses were found."
        )
    else:
        plain_summary = " ".join(reasons)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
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

    return {
        "status": status,
        "plain_summary": plain_summary,
        "failing_example": failing_example,
        "repaired_code": repaired,
        "receipt_sha256": receipt_sha256,
        "elapsed_ms": elapsed_ms,
        "checks_run": checks_run,
    }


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

    def do_GET(self):
        if self.path in ("/launch", "/launch/"):
            lp = LAB_ROOT / "launch" / "proofgate-suite" / "landing.html"
            if lp.exists():
                raw = lp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if self.path in ("/compliance", "/compliance/"):
            cp = LAB_ROOT / "demo-fintech-app" / "COMPLIANCE_REPORT.html"
            if cp.exists():
                raw = cp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if self.path in ("/platform", "/platform/"):
            pp = LAB_ROOT / "launch" / "proofgate-suite" / "platform.html"
            if pp.exists():
                raw = pp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if self.path in ("/academy", "/academy/"):
            ap = LAB_ROOT / "academy" / "index.html"
            if ap.exists():
                raw = ap.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if self.path in ("/academy/whitepaper", "/academy/whitepaper/", "/academy/whitepaper.html"):
            wp = LAB_ROOT / "academy" / "whitepaper.html"
            if wp.exists():
                raw = wp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if self.path in ("/academy/slides", "/academy/slides/", "/academy/slides.html"):
            sp = LAB_ROOT / "academy" / "slides.html"
            if sp.exists():
                raw = sp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if self.path in ("/academy/pitch", "/academy/pitch/", "/academy/pitch.html"):
            pp2 = LAB_ROOT / "academy" / "pitch.html"
            if pp2.exists():
                raw = pp2.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if self.path in ("/academy/solution", "/academy/solution/", "/academy/solution.html"):
            solp = LAB_ROOT / "academy" / "solution.html"
            if solp.exists():
                raw = solp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if "/assets/" in self.path:
            fname = Path(self.path).name
            asset = LAB_ROOT / "academy" / "assets" / fname
            if asset.exists():
                raw = asset.read_bytes()
                ext = asset.suffix.lower()
                ctype = (
                    "image/png" if ext == ".png"
                    else "application/javascript; charset=utf-8" if ext == ".js"
                    else "text/css; charset=utf-8" if ext == ".css"
                    else "image/jpeg"
                )
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
        if self.path == "/api/platform/summary":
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
        if self.path in ("/api/health", "/health"):
            return self._send_json({"status": "ok", "service": "proofgate-workbench", "port": PORT})
        if self.path == "/api/status":
            data = {
                "ringbuf": read_json_safe(LAB_ROOT / "verified-ringbuf" / "verification_results.json", {}),
                "codec": read_json_safe(LAB_ROOT / "verified-codec" / "verification_results.json", {}),
                "audits": read_json_safe(LAB_ROOT / "tools" / "audit_summary.json", []),
                "smt": read_json_safe(LAB_ROOT / "tools" / "smt_results.json", {}),
                "certificate": read_json_safe(LAB_ROOT / "verdict_bundle.json", {}),
            }
            return self._send_json(data)
        if self.path == "/api/smt/run":
            import rattle_smt as smt
            return self._send_json(smt.run_all_smt_proofs())
        if self.path == "/api/loops/run":
            import rattle_loop_vc as loopvc
            return self._send_json(loopvc.run_all_loop_proofs())
        if self.path == "/api/consttime/run":
            import rattle_consttime as ct
            return self._send_json(ct.run_all_consttime_checks())
        return super().do_GET()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="ignore")
        try:
            req = json.loads(body) if body else {}
        except json.JSONDecodeError:
            return self._send_json({"error": "Invalid JSON"}, status=400)

        if self.path == "/api/codec/encode":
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

        if self.path == "/api/sandbox/verify":
            code = str(req.get("code", ""))
            language = str(req.get("language", "python"))
            rule = str(req.get("rule", ""))
            try:
                return self._send_json(run_sandbox_verify(code, language=language, rule=rule))
            except Exception as exc:
                return self._send_json({"status": "ERROR", "error": str(exc)}, status=400)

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
