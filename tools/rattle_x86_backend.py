#!/usr/bin/env python3
"""
RattleX86 — Verified `.rt` -> SSA MIR -> x86-64 Machine Code Backend & Formal Refinement Prover.

Mirrors Anthropic's `rattle/compiler/backend/refinement/` + `x86-model/`:
  1. Compiles verified Rattle `.rt` functions (parsed by `rattle_vcgen.py`) directly into real
     x86-64 Linux System V ABI machine code bytes (`rdi`, `rsi`, `rdx`, `rcx` -> `rax`).
  2. Formally decodes the EMITTED RAW BYTES using an executable & symbolic x86-64 CPU model
     (real REX.W + opcode + ModRM byte decoding!).
  3. Proves the End-to-End Compiler Refinement Theorem via Z3 BV64:
       ∀ inputs ∈ [0, 2^64). requires(inputs) => x86_exec(emitted_bytes, inputs).RAX == MIR_eval(inputs)
  4. Proves Miscompilation Detection: flipping an opcode byte in the emitted machine code
     is immediately caught by Z3 with a synthesized 64-bit counterexample!
"""

import json
import time
from typing import Any, Dict, List, Tuple
import z3
import rattle_vcgen as vc

# x86-64 64-bit general-purpose register encodings (low 3 bits, REX.B/R = 0 for 0..7, 1 for 8..15)
REG_NUM = {
    "rax": 0, "rcx": 1, "rdx": 2, "rbx": 3,
    "rsp": 4, "rbp": 5, "rsi": 6, "rdi": 7,
    "r8": 8,  "r9": 9,  "r10": 10, "r11": 11,
}
NUM_REG = {v: k for k, v in REG_NUM.items()}
SYSV_ARG_REGS = ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]
ALLOC_REGS = ["r8", "r9", "r10", "r11", "rax", "rcx", "rdx", "rsi", "rdi"]


# --- 1. Real x86-64 Machine Code Assembler (Emits Authentic x86-64 Bytes) ---

def _rex(w: int, r: int, b: int) -> int:
    return 0x40 | ((w & 1) << 3) | ((r & 1) << 2) | (b & 1)


def _modrm(mod: int, reg: int, rm: int) -> int:
    return ((mod & 3) << 6) | ((reg & 7) << 3) | (rm & 7)


class X86Emitter:
    def __init__(self):
        self.code = bytearray()
        self.asm: List[Tuple[int, str, str]] = []  # (offset, hex, mnemonic)

    def _emit(self, bs: bytes, mnemonic: str):
        off = len(self.code)
        self.code.extend(bs)
        self.asm.append((off, bs.hex(" "), mnemonic))

    def mov_rr(self, dst: str, src: str):
        if dst == src:
            return
        d, s = REG_NUM[dst], REG_NUM[src]
        # 48+ 89 /r : MOV r/m64, r64
        bs = bytes([_rex(1, s >> 3, d >> 3), 0x89, _modrm(3, s, d)])
        self._emit(bs, f"mov {dst}, {src}")

    def mov_ri64(self, dst: str, imm: int):
        d = REG_NUM[dst]
        # 48+ B8+rd io : MOV r64, imm64
        bs = bytes([_rex(1, 0, d >> 3), 0xB8 + (d & 7)]) + (imm & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
        self._emit(bs, f"mov {dst}, 0x{imm:x}")

    def add_rr(self, dst: str, src: str):
        d, s = REG_NUM[dst], REG_NUM[src]
        bs = bytes([_rex(1, s >> 3, d >> 3), 0x01, _modrm(3, s, d)])
        self._emit(bs, f"add {dst}, {src}")

    def sub_rr(self, dst: str, src: str):
        d, s = REG_NUM[dst], REG_NUM[src]
        bs = bytes([_rex(1, s >> 3, d >> 3), 0x29, _modrm(3, s, d)])
        self._emit(bs, f"sub {dst}, {src}")

    def and_rr(self, dst: str, src: str):
        d, s = REG_NUM[dst], REG_NUM[src]
        bs = bytes([_rex(1, s >> 3, d >> 3), 0x21, _modrm(3, s, d)])
        self._emit(bs, f"and {dst}, {src}")

    def or_rr(self, dst: str, src: str):
        d, s = REG_NUM[dst], REG_NUM[src]
        bs = bytes([_rex(1, s >> 3, d >> 3), 0x09, _modrm(3, s, d)])
        self._emit(bs, f"or {dst}, {src}")

    def shl_ri8(self, dst: str, imm: int):
        d = REG_NUM[dst]
        bs = bytes([_rex(1, 0, d >> 3), 0xC1, _modrm(3, 4, d), imm & 0x3F])
        self._emit(bs, f"shl {dst}, {imm & 0x3F}")

    def shr_ri8(self, dst: str, imm: int):
        d = REG_NUM[dst]
        bs = bytes([_rex(1, 0, d >> 3), 0xC1, _modrm(3, 5, d), imm & 0x3F])
        self._emit(bs, f"shr {dst}, {imm & 0x3F}")

    def cmp_rr(self, a: str, b: str):
        # CMP r/m64, r64 -> computes a - b, sets CF (a < b unsigned) and ZF (a == b)
        ra, rb = REG_NUM[a], REG_NUM[b]
        bs = bytes([_rex(1, rb >> 3, ra >> 3), 0x39, _modrm(3, rb, ra)])
        self._emit(bs, f"cmp {a}, {b}")

    def cmov(self, cc: str, dst: str, src: str):
        # 48+ 0F <op> /r : CMOVcc r64, r/m64
        op_map = {"b": 0x42, "ae": 0x43, "e": 0x44, "ne": 0x45, "be": 0x46, "a": 0x47}
        d, s = REG_NUM[dst], REG_NUM[src]
        bs = bytes([_rex(1, d >> 3, s >> 3), 0x0F, op_map[cc], _modrm(3, d, s)])
        self._emit(bs, f"cmov{cc} {dst}, {src}")

    def ret(self):
        self._emit(b"\xC3", "ret")


# --- 2. AST -> x86-64 Compiler ---

class X86Compiler:
    def __init__(self, params: List[str]):
        self.em = X86Emitter()
        self.env: Dict[str, str] = {}
        self.free_regs = ["r11", "r10", "r9", "r8", "rcx", "rdx", "rsi", "rdi"]
        for i, p in enumerate(params):
            reg = SYSV_ARG_REGS[i]
            self.env[p] = reg
            if reg in self.free_regs:
                self.free_regs.remove(reg)
        self.temp_stack: List[str] = []

    def alloc_reg(self) -> str:
        for r in ("r11", "r10", "r9", "r8", "rax"):
            if r not in self.env.values() and r not in self.temp_stack:
                self.temp_stack.append(r)
                return r
        raise RuntimeError("Out of scratch registers in simple register allocator")

    def free_reg(self, r: str):
        if r in self.temp_stack:
            self.temp_stack.remove(r)

    def compile_expr(self, expr: Any, target: str):
        kind = expr[0]
        if kind == "num":
            self.em.mov_ri64(target, expr[1])
            return
        if kind == "var":
            self.em.mov_rr(target, self.env[expr[1]])
            return
        if kind == "if":
            cond, then_blk, else_blk = expr[1], expr[2], expr[3]
            if cond[0] != "bin" or cond[1] not in ("<", "<=", ">", ">=", "==", "!="):
                raise ValueError("x86 branchless compiler expects comparison in `if` condition")
            op, lhs_ast, rhs_ast = cond[1], cond[2], cond[3]
            # Evaluate then-value into target, else-value into scratch, then CMP + CMOV!
            else_reg = self.alloc_reg()
            self.compile_block(then_blk, target)
            self.compile_block(else_blk, else_reg)
            c_lhs = self.alloc_reg()
            c_rhs = self.alloc_reg()
            self.compile_expr(lhs_ast, c_lhs)
            self.compile_expr(rhs_ast, c_rhs)
            self.em.cmp_rr(c_lhs, c_rhs)
            # If cond is FALSE, overwrite target with else_reg
            inv_cc = {"<": "ae", "<=": "a", ">": "be", ">=": "b", "==": "ne", "!=": "e"}[op]
            self.em.cmov(inv_cc, target, else_reg)
            self.free_reg(c_rhs)
            self.free_reg(c_lhs)
            self.free_reg(else_reg)
            return
        if kind == "bin":
            op, l_ast, r_ast = expr[1], expr[2], expr[3]
            if op in ("<<", ">>") and r_ast[0] == "num":
                self.compile_expr(l_ast, target)
                if op == "<<":
                    self.em.shl_ri8(target, r_ast[1])
                else:
                    self.em.shr_ri8(target, r_ast[1])
                return
            self.compile_expr(l_ast, target)
            rhs_reg = self.alloc_reg()
            self.compile_expr(r_ast, rhs_reg)
            if op == "+":
                self.em.add_rr(target, rhs_reg)
            elif op == "-":
                self.em.sub_rr(target, rhs_reg)
            elif op == "&":
                self.em.and_rr(target, rhs_reg)
            elif op == "|":
                self.em.or_rr(target, rhs_reg)
            else:
                raise ValueError(f"Unsupported x86-64 binary op: {op}")
            self.free_reg(rhs_reg)
            return
        raise ValueError(f"Unsupported AST in x86 compiler: {expr}")

    def compile_block(self, blk: Dict[str, Any], target: str):
        saved_env = dict(self.env)
        allocated_locals = []
        for stmt in blk["stmts"]:
            if stmt[0] == "let":
                _, var, val_ast = stmt
                r = self.alloc_reg()
                self.compile_expr(val_ast, r)
                self.env[var] = r
                allocated_locals.append(r)
        self.compile_expr(blk["tail"], target)
        self.env = saved_env
        for r in reversed(allocated_locals):
            self.free_reg(r)


# --- 3. Formal x86-64 Byte Decoder & Symbolic CPU Semantics (Z3 BV64) ---

def symbolic_exec_x86_bytes(machine_bytes: bytes, init_regs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Formally decodes raw x86-64 bytes and executes them over a symbolic Z3 BV64 register file.
    Mirrors `x86-model/x86/` instruction semantics (REX.W + ModRM + CF/ZF flags).
    """
    regs = {name: init_regs.get(name, z3.BitVecVal(0, 64)) for name in REG_NUM}
    cf = z3.BoolVal(False)
    zf = z3.BoolVal(False)
    pc = 0
    n = len(machine_bytes)

    while pc < n:
        b0 = machine_bytes[pc]
        if b0 == 0xC3:  # RET
            return regs
        if (b0 & 0xF0) != 0x40:
            raise ValueError(f"Unsupported opcode at offset {pc}: 0x{b0:02x}")
        rex = b0
        rex_r = (rex >> 2) & 1
        rex_b = rex & 1
        op = machine_bytes[pc + 1]

        if 0xB8 <= op <= 0xBF:  # MOV r64, imm64
            dst = NUM_REG[(rex_b << 3) | (op - 0xB8)]
            imm = int.from_bytes(machine_bytes[pc + 2: pc + 10], "little")
            regs[dst] = z3.BitVecVal(imm, 64)
            pc += 10
        elif op in (0x89, 0x01, 0x29, 0x21, 0x09, 0x39):
            modrm = machine_bytes[pc + 2]
            src = NUM_REG[(rex_r << 3) | ((modrm >> 3) & 7)]
            dst = NUM_REG[(rex_b << 3) | (modrm & 7)]
            if op == 0x89:      # MOV dst, src
                regs[dst] = regs[src]
            elif op == 0x01:    # ADD dst, src
                regs[dst] = regs[dst] + regs[src]
            elif op == 0x29:    # SUB dst, src
                regs[dst] = regs[dst] - regs[src]
            elif op == 0x21:    # AND dst, src
                regs[dst] = regs[dst] & regs[src]
            elif op == 0x09:    # OR dst, src
                regs[dst] = regs[dst] | regs[src]
            elif op == 0x39:    # CMP dst, src (unsigned flags: CF = dst < src, ZF = dst == src)
                cf = z3.ULT(regs[dst], regs[src])
                zf = (regs[dst] == regs[src])
            pc += 3
        elif op == 0xC1:  # SHL / SHR r/m64, imm8
            modrm = machine_bytes[pc + 2]
            subop = (modrm >> 3) & 7
            dst = NUM_REG[(rex_b << 3) | (modrm & 7)]
            imm = machine_bytes[pc + 3] & 0x3F
            if subop == 4:
                regs[dst] = regs[dst] << imm
            elif subop == 5:
                regs[dst] = z3.LShR(regs[dst], imm)
            else:
                raise ValueError(f"Unsupported 0xC1 subop {subop}")
            pc += 4
        elif op == 0x0F:  # CMOVcc r64, r/m64
            op2 = machine_bytes[pc + 2]
            modrm = machine_bytes[pc + 3]
            dst = NUM_REG[(rex_r << 3) | ((modrm >> 3) & 7)]
            src = NUM_REG[(rex_b << 3) | (modrm & 7)]
            cond_map = {
                0x42: cf,                        # CMOVB  (<)
                0x43: z3.Not(cf),                # CMOVAE (>=)
                0x44: zf,                        # CMOVE  (==)
                0x45: z3.Not(zf),                # CMOVNE (!=)
                0x46: z3.Or(cf, zf),             # CMOVBE (<=)
                0x47: z3.And(z3.Not(cf), z3.Not(zf)),  # CMOVA (>)
            }
            if op2 not in cond_map:
                raise ValueError(f"Unsupported 0F opcode 0x{op2:02x}")
            regs[dst] = z3.If(cond_map[op2], regs[src], regs[dst])
            pc += 4
        else:
            raise ValueError(f"Unsupported x86-64 opcode 0x{op:02x} at offset {pc}")
    raise ValueError("Machine code reached end without RET (0xC3)")


# --- 4. End-to-End Compilation + Refinement Proof Pipeline ---

def compile_and_prove_x86(src: str, *, corrupt_opcode: bool = False) -> Dict[str, Any]:
    t0 = time.perf_counter()
    # Step A: Verify high-level Rattle source contracts & MIR safety first
    vc_res = vc.verify_rattle_function(src)
    tokens = vc.tokenize(src)
    fn = vc.Parser(tokens).parse_function()
    param_names = [p[0] for p in fn["params"]]

    # Step B: Compile AST to real x86-64 machine bytes
    comp = X86Compiler(param_names)
    comp.compile_block(fn["body"], "rax")
    comp.em.ret()
    raw_bytes = bytes(comp.em.code)

    # Optional adversarial miscompilation test: flip an arithmetic opcode (ADD <-> SUB or SHR <-> SHL)
    corrupted_note = None
    if corrupt_opcode:
        mut = bytearray(raw_bytes)
        for i in range(len(mut) - 1):
            if (mut[i] & 0xF0) == 0x40 and mut[i + 1] in (0x01, 0x29):
                old_op = mut[i + 1]
                mut[i + 1] = 0x29 if old_op == 0x01 else 0x01
                corrupted_note = f"Flipped opcode at byte {i+1}: 0x{old_op:02x} -> 0x{mut[i+1]:02x} (ADD<->SUB)"
                break
        raw_bytes = bytes(mut)

    # Step C: Build MIR Z3 semantics and symbolic x86-64 execution of the exact emitted bytes
    gen = vc.VCGen()
    param_vars = {p: z3.BitVec(p, 64) for p in param_names}
    req_conds = [
        gen.lower_expr(req_ast, dict(param_vars), z3.BoolVal(True), check_safety=False)
        for _lbl, req_ast in fn["requires"]
    ]
    precondition = z3.And(*req_conds) if req_conds else z3.BoolVal(True)
    mir_result = gen.lower_block(fn["body"], dict(param_vars), z3.BoolVal(True), check_safety=False)

    init_regs = {SYSV_ARG_REGS[i]: param_vars[p] for i, p in enumerate(param_names)}
    final_regs = symbolic_exec_x86_bytes(raw_bytes, init_regs)
    x86_rax = final_regs["rax"]

    # Step D: Prove Backend Refinement Theorem: ∀ inputs. requires => (x86_rax == mir_result)
    s = z3.Solver()
    s.add(precondition)
    s.add(x86_rax != mir_result)
    res = s.check()
    refinement_proved = (res == z3.unsat)
    counterexample = None
    if res == z3.sat:
        m = s.model()
        counterexample = {p: str(m.evaluate(v, model_completion=True)) for p, v in param_vars.items()}
        counterexample["mir_expected"] = str(m.evaluate(mir_result, model_completion=True))
        counterexample["x86_rax_actual"] = str(m.evaluate(x86_rax, model_completion=True))

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "function": fn["name"],
        "abi": "x86-64 System V (rdi, rsi, rdx, rcx -> rax)",
        "source_vc_verdict": vc_res["verdict"],
        "x86_refinement_verdict": "PROVED (∀ 2^64)" if refinement_proved else "MISCOMPILATION DETECTED",
        "end_to_end_verified": (vc_res["verdict"] == "PROVED" and refinement_proved),
        "byte_count": len(raw_bytes),
        "machine_bytes_hex": raw_bytes.hex(" "),
        "disassembly": [{"offset": f"0x{o:02x}", "hex": h, "insn": ins} for o, h, ins in comp.em.asm],
        "corrupted_note": corrupted_note,
        "counterexample": counterexample,
        "duration_ms": elapsed_ms,
    }


if __name__ == "__main__":
    suite = [
        ("midpoint_safe", """
            #[total]
            pub fn midpoint_safe(lo: u64, hi: u64) -> u64
                requires { lo <= hi }
                ensures bounds { lo <= result && result <= hi }
            {
                let diff = hi - lo;
                lo + (diff >> 1)
            }
        """),
        ("saturating_sub", """
            #[total]
            pub fn saturating_sub(a: u64, b: u64) -> u64
                ensures non_increasing { result <= a }
            {
                if a >= b { a - b } else { 0 }
            }
        """),
        ("escrow_release_seller", """
            #[total]
            pub fn escrow_release_seller(buyer: u64, seller: u64, locked: u64) -> u64
                requires { seller <= 18446744073709551615 - locked }
                ensures monotonic { result >= seller }
            {
                seller + locked
            }
        """),
        ("codec_u16_roundtrip", """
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
        ("ringbuf_tail", """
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
    ]

    results = []
    for name, src in suite:
        clean = compile_and_prove_x86(src, corrupt_opcode=False)
        assert clean["end_to_end_verified"], f"Failed end-to-end proof for {name}: {clean}"
        results.append(clean)
        print(f"{name:22s} | {clean['byte_count']:2d}B | {clean['x86_refinement_verdict']} | {clean['machine_bytes_hex']}")

    # Adversarial Miscompilation Detection Test
    bad = compile_and_prove_x86(suite[0][1], corrupt_opcode=True)
    assert not bad["end_to_end_verified"] and bad["counterexample"] is not None
    print(f"MISCOMPILATION CATCH   | {bad['corrupted_note']} -> CE={bad['counterexample']}")

    from pathlib import Path
    Path(__file__).with_name("x86_refinement_results.json").write_text(
        json.dumps({"compiled_functions": results, "miscompilation_test": bad}, indent=2),
        encoding="utf-8",
    )
