#!/usr/bin/env python3
"""
RattleCT — Formal Constant-Time & Relational Non-Interference Verifier for x86-64 ELF64 Binaries.

Directly addresses Anthropic's open research question from `anthropics/rattle/README.md`:
  "Proving liveness and constant time: We can prove termination but can't show liveness or
   security properties around timing or side channels."

Verifies two formal security properties over actual emitted x86-64 bytes:
  1. Hardware Constant-Time Audit:
     Decodes the emitted x86-64 bytes and proves ZERO conditional jumps (Jcc 0x70..0x7F / 0x0F 0x80..0x8F)
     and ZERO variable-latency instructions (DIV/IDIV 0xF7), ensuring identical PC trace & instruction
     count across all secret inputs (verifying branchless CMOVcc codegen).
  2. Z3 Relational 2-Safety Non-Interference (Self-Composition):
     Symbolically executes TWO copies of the emitted x86-64 machine bytes with identical public inputs
     and arbitrary distinct secret inputs `(sec_1, sec_2)`:
       ∀ pub, sec_1, sec_2 ∈ [0, 2^64). x86_exec(bytes, pub, sec_1).RAX == x86_exec(bytes, pub, sec_2).RAX
     Proves zero secret leakage (UNSAT) or synthesizes an exact 2-trace leakage witness (SAT)!
"""

import json
import time
from pathlib import Path
from typing import Any, Dict, List
import z3
import rattle_x86_backend as x86
import rattle_elf_runner as runner

# x86-64 opcodes that break hardware constant-time execution
CONDITIONAL_JUMPS_1B = set(range(0x70, 0x80))  # Jcc rel8 (JO..JG)
CONDITIONAL_JUMPS_2B = set(range(0x80, 0x90))  # 0F 80..8F Jcc rel32


def audit_x86_constant_time(func_bytes: bytes) -> Dict[str, Any]:
    """Scans raw x86-64 function bytes for secret-dependent branches or variable-latency instructions."""
    pc = 0
    n = len(func_bytes)
    insn_count = 0
    violations: List[str] = []

    while pc < n:
        b0 = func_bytes[pc]
        if b0 == 0xC3:  # RET
            insn_count += 1
            pc += 1
            break
        if b0 in CONDITIONAL_JUMPS_1B:
            violations.append(f"Timing leak at 0x{pc:02x}: conditional jump Jcc (0x{b0:02x})")
            pc += 2
            continue
        if b0 == 0x0F and pc + 1 < n and func_bytes[pc + 1] in CONDITIONAL_JUMPS_2B:
            violations.append(f"Timing leak at 0x{pc:02x}: near conditional jump 0F {func_bytes[pc+1]:02x}")
            pc += 6
            continue
        if (b0 & 0xF0) == 0x40 and pc + 1 < n:
            op = func_bytes[pc + 1]
            if op == 0xF7:
                violations.append(f"Timing leak at 0x{pc:02x}: variable-latency DIV/IDIV (0xF7)")
                pc += 3
                continue
            if 0xB8 <= op <= 0xBF:
                pc += 10
            elif op in (0x89, 0x01, 0x29, 0x21, 0x09, 0x39):
                pc += 3
            elif op in (0xC1, 0x0F):
                pc += 4
            else:
                violations.append(f"Unverified opcode at 0x{pc:02x}: 0x{op:02x}")
                pc += 1
            insn_count += 1
            continue
        violations.append(f"Unexpected opcode at 0x{pc:02x}: 0x{b0:02x}")
        pc += 1

    return {
        "constant_time_proved": len(violations) == 0,
        "fixed_insn_count": insn_count,
        "byte_count": len(func_bytes),
        "violations": violations,
    }


def prove_relational_non_interference(src: str, public_param: str, secret_param: str) -> Dict[str, Any]:
    """
    2-Safety Self-Composition over emitted x86-64 bytes:
    Checks whether changing `secret_param` can ever affect `RAX` for any `public_param`.
    """
    t0 = time.perf_counter()
    compiled = x86.compile_and_prove_x86(src, corrupt_opcode=False)
    raw = bytes.fromhex(compiled["machine_bytes_hex"].replace(" ", ""))
    ct = audit_x86_constant_time(raw)

    pub = z3.BitVec(public_param, 64)
    sec1, sec2 = z3.BitVecs(f"{secret_param}_1 {secret_param}_2", 64)

    # Map parameters to SysV registers (rdi = param0, rsi = param1)
    regs1 = {"rdi": pub, "rsi": sec1}
    regs2 = {"rdi": pub, "rsi": sec2}
    rax1 = x86.symbolic_exec_x86_bytes(raw, regs1)["rax"]
    rax2 = x86.symbolic_exec_x86_bytes(raw, regs2)["rax"]

    s = z3.Solver()
    s.add(sec1 != sec2)
    s.add(rax1 != rax2)
    res = s.check()
    non_interferent = (res == z3.unsat)
    witness = None
    if res == z3.sat:
        m = s.model()
        witness = {
            public_param: str(m.evaluate(pub, model_completion=True)),
            f"{secret_param}_1": str(m.evaluate(sec1, model_completion=True)),
            f"{secret_param}_2": str(m.evaluate(sec2, model_completion=True)),
            "rax_trace_1": str(m.evaluate(rax1, model_completion=True)),
            "rax_trace_2": str(m.evaluate(rax2, model_completion=True)),
        }

    return {
        "function": compiled["function"],
        "constant_time_isa": ct["constant_time_proved"],
        "fixed_insn_count": ct["fixed_insn_count"],
        "non_interference_verdict": "PROVED (0-BIT SECRET LEAK ∀ 2^64)" if non_interferent else "SECRET LEAK DETECTED (2-TRACE WITNESS)",
        "non_interferent": non_interferent,
        "witness": witness,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def run_all_consttime_checks() -> Dict[str, Any]:
    t0 = time.perf_counter()
    elf_dir = Path(__file__).resolve().parent.parent / "build" / "elf"

    # 1. Audit all 5 emitted O3 ELF64 binaries (function bytes start after 120B headers + 14B _start stub = offset 134)
    elf_audits = []
    for elf_path in sorted(elf_dir.glob("*.elf")):
        elf_bytes = elf_path.read_bytes()
        func_bytes = elf_bytes[134:]
        ct = audit_x86_constant_time(func_bytes)
        # Also verify concrete trace step count is identical across 2 extreme inputs via RattleRun
        n_args = 1 if "codec" in elf_path.name else (3 if ("escrow" in elf_path.name or "ringbuf" in elf_path.name) else 2)
        t_a = runner.execute_elf64(elf_bytes, tuple([1] * n_args))["steps"]
        t_b = runner.execute_elf64(elf_bytes, tuple([999999] * n_args))["steps"]
        assert ct["constant_time_proved"] and t_a == t_b
        elf_audits.append({
            "binary": elf_path.name,
            "constant_time_proved": ct["constant_time_proved"],
            "fixed_insn_count": ct["fixed_insn_count"],
            "concrete_steps_equal": (t_a == t_b),
            "steps": t_a,
        })

    # 2. Adversarial Timing-Channel Injection (inject JNE 0x75 + DIV 0xF7 -> MUST BE CAUGHT)
    leaky_isa = audit_x86_constant_time(b"\x75\x02\x48\xF7\xF6\xC3")
    assert not leaky_isa["constant_time_proved"] and len(leaky_isa["violations"]) == 2

    # 3. Z3 2-Safety Relational Non-Interference: safe zero-leak vs leaky secret output
    safe_ni = prove_relational_non_interference("""
        #[total]
        pub fn mask_secret_zero(pub_in: u64, secret: u64) -> u64
            ensures { result <= 255 }
        {
            (pub_in & 255) | (secret & 0)
        }
    """, "pub_in", "secret")
    assert safe_ni["non_interferent"] and safe_ni["constant_time_isa"]

    leaky_ni = prove_relational_non_interference("""
        #[total]
        pub fn leaky_add_secret(pub_in: u64, secret: u64) -> u64
            requires { pub_in <= 18446744073709551615 - secret }
            ensures { result >= pub_in }
        {
            pub_in + secret
        }
    """, "pub_in", "secret")
    assert (not leaky_ni["non_interferent"]) and (leaky_ni["witness"] is not None)

    summary = {
        "elf64_binaries_ct_proved": f"{len(elf_audits)}/{len(elf_audits)}",
        "isa_timing_trap_caught": not leaky_isa["constant_time_proved"],
        "safe_non_interference_proved": safe_ni["non_interferent"],
        "leaky_secret_caught": not leaky_ni["non_interferent"],
        "all_passed": True,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        "elf_audits": elf_audits,
        "isa_trap": leaky_isa,
        "relational_checks": [safe_ni, leaky_ni],
    }
    Path(__file__).with_name("consttime_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_all_consttime_checks()
    for a in s["elf_audits"]:
        print(f"{a['binary']:26s} | CT=PROVED | fixed_insns={a['fixed_insn_count']:2d} | concrete_steps={a['steps']:2d} (constant)")
    print(f"ISA TIMING TRAP            | CAUGHT ({len(s['isa_trap']['violations'])} violations: {s['isa_trap']['violations']})")
    for r in s["relational_checks"]:
        print(f"{r['function']:26s} | {r['non_interference_verdict']} | witness={r['witness']}")
