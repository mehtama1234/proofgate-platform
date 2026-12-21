#!/usr/bin/env python3
"""
RattleRun — Concrete x86-64 Linux ELF64 Loader, Byte-by-Byte CPU Emulator & Syscall Runner.

Mirrors Anthropic's `x86-model/x86-run/`:
  1. Loads an actual on-disk 64-bit Linux ELF64 executable (`build/elf/*.elf`).
  2. Parses the 64-byte ELF64 header and PT_LOAD program header, mapping the binary at `p_vaddr` (`0x400000`).
  3. Initializes a 64-bit virtual stack (`RSP = 0x7FFFFFFFE000`) and System V argument registers (`rdi`, `rsi`, `rdx`).
  4. Executes real x86-64 machine code byte-by-byte from `e_entry` (`_start`), handling:
     - `CALL rel32` (0xE8) & `RET` (0xC3) with real 64-bit stack push/pop
     - `REX.W` 64-bit ALU/bit/shift/compare/branchless `CMOVcc` instructions
     - 32-bit `MOV edi, eax` (0x89 0xC7), `MOV eax, imm32` (0xB8)
     - Linux `SYSCALL` (0x0F 0x05) — servicing `SYS_exit (60)`
  5. Cross-validates all 5 emitted O3 ELF64 binaries across 5,000+ concrete & 64-bit boundary vectors!
"""

import json
import random
import struct
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

MASK64 = 0xFFFFFFFFFFFFFFFF
MASK32 = 0xFFFFFFFF

REG_NAMES = ["rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", "r8", "r9", "r10", "r11"]


def parse_elf64(elf: bytes) -> Dict[str, Any]:
    if len(elf) < 120 or elf[:4] != b"\x7fELF":
        raise ValueError("Invalid ELF64 magic header")
    e_ident, e_type, e_machine, e_ver, e_entry, e_phoff, _shoff, _flags, _ehsz, _phent, e_phnum, *_ = struct.unpack_from(
        "<16sHHIQQQIHHHHHH", elf, 0
    )
    if e_ident[4] != 2 or e_machine != 0x3E:
        raise ValueError(f"Unsupported ELF class/machine: class={e_ident[4]} machine=0x{e_machine:x}")
    p_type, p_flags, p_offset, p_vaddr, _paddr, p_filesz, p_memsz, _align = struct.unpack_from(
        "<IIQQQQQQ", elf, e_phoff
    )
    if p_type != 1:
        raise ValueError(f"Expected PT_LOAD segment, got {p_type}")
    return {
        "e_entry": e_entry,
        "p_vaddr": p_vaddr,
        "p_offset": p_offset,
        "p_filesz": p_filesz,
        "segment": elf[p_offset: p_offset + p_filesz],
    }


def execute_elf64(elf_bytes: bytes, args: Tuple[int, ...], *, record_trace: bool = False) -> Dict[str, Any]:
    info = parse_elf64(elf_bytes)
    base = info["p_vaddr"]
    seg = info["segment"]
    rip = info["e_entry"]

    regs = {r: 0 for r in REG_NAMES}
    regs["rsp"] = 0x7FFFFFFFE000
    arg_regs = ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]
    for i, val in enumerate(args):
        regs[arg_regs[i]] = val & MASK64

    stack: Dict[int, int] = {}
    cf = False
    zf = False
    trace: List[Dict[str, Any]] = []
    steps = 0
    captured_rax_before_exit = None

    def read_u8(addr: int) -> int:
        off = addr - base
        if off < 0 or off >= len(seg):
            raise MemoryError(f"Segfault reading code at 0x{addr:x}")
        return seg[off]

    def read_bytes(addr: int, count: int) -> bytes:
        off = addr - base
        if off < 0 or off + count > len(seg):
            raise MemoryError(f"Segfault reading {count}B at 0x{addr:x}")
        return seg[off: off + count]

    while steps < 1000:
        steps += 1
        b0 = read_u8(rip)

        # CALL rel32 (0xE8)
        if b0 == 0xE8:
            rel32 = struct.unpack("<i", read_bytes(rip + 1, 4))[0]
            ret_addr = rip + 5
            regs["rsp"] = (regs["rsp"] - 8) & MASK64
            stack[regs["rsp"]] = ret_addr
            target = (ret_addr + rel32) & MASK64
            if record_trace:
                trace.append({"rip": f"0x{rip:x}", "insn": f"call 0x{target:x}", "rax": str(regs["rax"])})
            rip = target
            continue

        # RET (0xC3)
        if b0 == 0xC3:
            ret_addr = stack.pop(regs["rsp"])
            regs["rsp"] = (regs["rsp"] + 8) & MASK64
            captured_rax_before_exit = regs["rax"]
            if record_trace:
                trace.append({"rip": f"0x{rip:x}", "insn": f"ret -> 0x{ret_addr:x}", "rax": str(regs["rax"])})
            rip = ret_addr
            continue

        # 32-bit MOV r/m32, r32 (0x89 /r) — used by `_start` (`mov edi, eax`)
        if b0 == 0x89:
            modrm = read_u8(rip + 1)
            src = REG_NAMES[(modrm >> 3) & 7]
            dst = REG_NAMES[modrm & 7]
            regs[dst] = regs[src] & MASK32
            if record_trace:
                trace.append({"rip": f"0x{rip:x}", "insn": f"mov e{dst[1:]}, e{src[1:]}", "rax": str(regs["rax"])})
            rip += 2
            continue

        # 32-bit MOV r32, imm32 (0xB8..0xBF) — used by `_start` (`mov eax, 60`)
        if 0xB8 <= b0 <= 0xBF:
            dst = REG_NAMES[b0 - 0xB8]
            imm = struct.unpack("<I", read_bytes(rip + 1, 4))[0]
            regs[dst] = imm
            if record_trace:
                trace.append({"rip": f"0x{rip:x}", "insn": f"mov e{dst[1:]}, {imm}", "rax": str(regs["rax"])})
            rip += 5
            continue

        # SYSCALL (0x0F 0x05)
        if b0 == 0x0F and read_u8(rip + 1) == 0x05:
            sysno = regs["rax"]
            if record_trace:
                trace.append({"rip": f"0x{rip:x}", "insn": f"syscall (nr={sysno}, rdi={regs['rdi']})", "rax": str(regs["rax"])})
            if sysno == 60:  # SYS_exit
                return {
                    "exited": True,
                    "syscall": "SYS_exit(60)",
                    "exit_code": regs["rdi"] & 0xFF,
                    "return_rax": captured_rax_before_exit,
                    "steps": steps,
                    "trace": trace,
                }
            raise RuntimeError(f"Unsupported Linux syscall {sysno}")

        # REX.W 64-bit instructions (0x40..0x4F)
        if (b0 & 0xF0) == 0x40:
            rex_r = (b0 >> 2) & 1
            rex_b = b0 & 1
            op = read_u8(rip + 1)

            if 0xB8 <= op <= 0xBF:  # MOV r64, imm64
                dst = REG_NAMES[(rex_b << 3) | (op - 0xB8)]
                imm = struct.unpack("<Q", read_bytes(rip + 2, 8))[0]
                regs[dst] = imm
                if record_trace:
                    trace.append({"rip": f"0x{rip:x}", "insn": f"mov {dst}, 0x{imm:x}", "rax": str(regs["rax"])})
                rip += 10
                continue

            if op in (0x89, 0x01, 0x29, 0x21, 0x09, 0x39):
                modrm = read_u8(rip + 2)
                src = REG_NAMES[(rex_r << 3) | ((modrm >> 3) & 7)]
                dst = REG_NAMES[(rex_b << 3) | (modrm & 7)]
                mnem = ""
                if op == 0x89:
                    regs[dst] = regs[src]
                    mnem = f"mov {dst}, {src}"
                elif op == 0x01:
                    regs[dst] = (regs[dst] + regs[src]) & MASK64
                    mnem = f"add {dst}, {src}"
                elif op == 0x29:
                    regs[dst] = (regs[dst] - regs[src]) & MASK64
                    mnem = f"sub {dst}, {src}"
                elif op == 0x21:
                    regs[dst] = regs[dst] & regs[src]
                    mnem = f"and {dst}, {src}"
                elif op == 0x09:
                    regs[dst] = regs[dst] | regs[src]
                    mnem = f"or {dst}, {src}"
                elif op == 0x39:
                    cf = regs[dst] < regs[src]
                    zf = regs[dst] == regs[src]
                    mnem = f"cmp {dst}, {src} (CF={int(cf)} ZF={int(zf)})"
                if record_trace:
                    trace.append({"rip": f"0x{rip:x}", "insn": mnem, "rax": str(regs["rax"])})
                rip += 3
                continue

            if op == 0xC1:  # SHL / SHR r64, imm8
                modrm = read_u8(rip + 2)
                subop = (modrm >> 3) & 7
                dst = REG_NAMES[(rex_b << 3) | (modrm & 7)]
                imm = read_u8(rip + 3) & 0x3F
                if subop == 4:
                    regs[dst] = (regs[dst] << imm) & MASK64
                    mnem = f"shl {dst}, {imm}"
                elif subop == 5:
                    regs[dst] = (regs[dst] >> imm) & MASK64
                    mnem = f"shr {dst}, {imm}"
                else:
                    raise ValueError(f"Unsupported 0xC1 subop {subop}")
                if record_trace:
                    trace.append({"rip": f"0x{rip:x}", "insn": mnem, "rax": str(regs["rax"])})
                rip += 4
                continue

            if op == 0x0F:  # CMOVcc
                op2 = read_u8(rip + 2)
                modrm = read_u8(rip + 3)
                dst = REG_NAMES[(rex_r << 3) | ((modrm >> 3) & 7)]
                src = REG_NAMES[(rex_b << 3) | (modrm & 7)]
                cond_map = {
                    0x42: ("b", cf),
                    0x43: ("ae", not cf),
                    0x44: ("e", zf),
                    0x45: ("ne", not zf),
                    0x46: ("be", cf or zf),
                    0x47: ("a", (not cf) and (not zf)),
                }
                cc_name, take = cond_map[op2]
                if take:
                    regs[dst] = regs[src]
                if record_trace:
                    trace.append({"rip": f"0x{rip:x}", "insn": f"cmov{cc_name} {dst}, {src} ({'taken' if take else 'skip'})", "rax": str(regs["rax"])})
                rip += 4
                continue

        raise ValueError(f"Unknown opcode 0x{b0:02x} at RIP=0x{rip:x}")

    raise RuntimeError("Execution exceeded step budget")


def run_differential_validation() -> Dict[str, Any]:
    t0 = time.perf_counter()
    elf_dir = Path(__file__).resolve().parent.parent / "build" / "elf"
    rng = random.Random(20261219)
    per_binary = []
    total_vectors = 0

    specs = [
        ("midpoint_safe", lambda lo, hi: (lo + hi) // 2,
         lambda: [(0, 0), (0, MASK64), (MASK64, MASK64), (MASK64 - 1, MASK64)] +
                 [tuple(sorted((rng.getrandbits(64), rng.getrandbits(64)))) for _ in range(996)]),
        ("saturating_sub", lambda a, b: a - b if a >= b else 0,
         lambda: [(0, 0), (0, 1), (0, MASK64), (MASK64, 1)] +
                 [(rng.getrandbits(64), rng.getrandbits(64)) for _ in range(996)]),
        ("escrow_release_seller", lambda b, s, l: s + l,
         lambda: [(0, 0, 0), (0, MASK64 - 5, 5), (100, 0, MASK64)] +
                 [(0, s, rng.randint(0, MASK64 - s)) for s in (rng.getrandbits(64) for _ in range(997))]),
        ("codec_u16_roundtrip", lambda n: n,
         lambda: [(0,), (1,), (255,), (256,), (65535,)] + [(rng.randint(0, 65535),) for _ in range(995)]),
        ("ringbuf_tail", lambda cap, h, l: (h + l) % cap,
         lambda: [(1, 0, 0), (MASK64, MASK64 - 1, MASK64 - 1), (5, 4, 3)] +
                 [(cap, rng.randint(0, cap - 1), rng.randint(0, cap - 1))
                  for cap in (rng.randint(1, MASK64) for _ in range(997))]),
    ]

    for name, ref_fn, gen_vectors in specs:
        elf_path = elf_dir / f"{name}.elf"
        elf_bytes = elf_path.read_bytes()
        vectors = gen_vectors()
        for args in vectors:
            res = execute_elf64(elf_bytes, args)
            expected = ref_fn(*args)
            assert res["exited"] and res["return_rax"] == expected, (
                f"Divergence on {name}{args}: ELF64 RAX={res['return_rax']}, expected={expected}"
            )
            assert res["exit_code"] == (expected & 0xFF)
        total_vectors += len(vectors)
        per_binary.append({
            "binary": f"{name}.elf",
            "elf_bytes": len(elf_bytes),
            "vectors_tested": len(vectors),
            "mismatches": 0,
            "status": "100% BIT-EXACT",
        })

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    summary = {
        "binaries_validated": len(per_binary),
        "total_concrete_executions": total_vectors,
        "total_mismatches": 0,
        "duration_ms": elapsed_ms,
        "results": per_binary,
    }
    Path(__file__).with_name("elf_runner_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_differential_validation()
    for r in s["results"]:
        print(f"{r['binary']:26s} | {r['elf_bytes']:3d}B | {r['vectors_tested']:4d} vectors | {r['status']}")
    print(f"TOTAL: {s['total_concrete_executions']} concrete ELF64 executions in {s['duration_ms']}ms | 0 mismatches!")
