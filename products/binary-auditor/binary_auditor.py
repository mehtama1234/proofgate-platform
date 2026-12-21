#!/usr/bin/env python3
"""
Binary Auditor — Constant-Time & Supply-Chain Binary Equivalence Security CLI.

Audits compiled x86-64 Linux ELF64 binaries for:
  1. ELF64 structural integrity (magic, ELFCLASS64, ELFDATA2LSB, EM_X86_64,
     PT_LOAD segment bounds, executable entry point bounds).
  2. Supply-chain binary equivalence via SHA-256 whole-file and code-segment
     fingerprints (with optional baseline manifest verification).
  3. Microarchitectural timing side-channel instructions in executable code:
       - CT-001: Short conditional branches (Jcc 0x70..0x7F, LOOPcc/JRCXZ 0xE0..0xE3)
       - CT-002: Near conditional branches (0x0F 0x80..0x8F)
       - CT-003: Variable-latency hardware division (DIV/IDIV 0xF6/0xF7 /6,/7)
       - CT-004: Indirect jumps & calls (0xFF /2,/3,/4,/5)
  4. Standards-compliant SARIF 2.1.0 output (`audit.sarif`) for GitHub Code
     Scanning and an executive Markdown security report (`security_report.md`).
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import json
import os
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

TOOL_NAME = "Binary Auditor"
TOOL_VERSION = "1.0.0"
TOOL_INFO_URI = "https://github.com/rattle-lab/binary-auditor"
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"

# ELF64 constants
ELF_MAGIC = b"\x7fELF"
ELFCLASS64 = 2
ELFDATA2LSB = 1
EM_X86_64 = 62
PT_LOAD = 1
PF_X = 0x1
PF_W = 0x2
PF_R = 0x4
ELF64_EHDR_SIZE = 64
ELF64_PHDR_SIZE = 56

# x86-64 Jcc mnemonics for 0x70..0x7F and 0x0F 0x80..0x8F
JCC_MNEMONICS = [
    "JO", "JNO", "JB", "JAE", "JE", "JNE", "JBE", "JA",
    "JS", "JNS", "JP", "JNP", "JL", "JGE", "JLE", "JG",
]

LOOP_MNEMONICS = {
    0xE0: "LOOPNE",
    0xE1: "LOOPE",
    0xE2: "LOOP",
    0xE3: "JRCXZ",
}

LEGACY_PREFIXES = {
    0xF0, 0xF2, 0xF3,
    0x2E, 0x36, 0x3E, 0x26, 0x64, 0x65,
    0x66, 0x67,
}

# SARIF rule definitions
RULES: Dict[str, Dict[str, Any]] = {
    "ELF-001": {
        "id": "ELF-001",
        "name": "Elf64IntegrityViolation",
        "shortDescription": {
            "text": "Invalid or out-of-bounds ELF64 x86-64 binary structure."
        },
        "fullDescription": {
            "text": (
                "The binary failed ELF64 header, EM_X86_64 machine type, "
                "PT_LOAD segment bounds, or executable entry-point validation."
            )
        },
        "defaultConfiguration": {"level": "error"},
        "properties": {
            "tags": ["security", "binary-integrity", "elf64"],
            "precision": "very-high",
            "security-severity": "9.0",
        },
    },
    "CT-001": {
        "id": "CT-001",
        "name": "ShortConditionalBranchTimingLeak",
        "shortDescription": {
            "text": "Short conditional branch (Jcc 0x70..0x7F / LOOPcc) leaks timing."
        },
        "fullDescription": {
            "text": (
                "Conditional branch instructions introduce secret-dependent "
                "control-flow timing and branch-predictor side channels. "
                "Replace with branchless CMOVcc or bitwise masking."
            )
        },
        "defaultConfiguration": {"level": "error"},
        "properties": {
            "tags": ["security", "constant-time", "side-channel", "CWE-208"],
            "precision": "high",
            "security-severity": "8.6",
        },
    },
    "CT-002": {
        "id": "CT-002",
        "name": "NearConditionalBranchTimingLeak",
        "shortDescription": {
            "text": "Near conditional branch (0x0F 0x80..0x8F) leaks timing."
        },
        "fullDescription": {
            "text": (
                "Near conditional jump instructions (Jcc rel32) introduce "
                "secret-dependent control-flow timing side channels. "
                "Replace with branchless CMOVcc or constant-time selection."
            )
        },
        "defaultConfiguration": {"level": "error"},
        "properties": {
            "tags": ["security", "constant-time", "side-channel", "CWE-208"],
            "precision": "high",
            "security-severity": "8.6",
        },
    },
    "CT-003": {
        "id": "CT-003",
        "name": "VariableLatencyDivisionTimingLeak",
        "shortDescription": {
            "text": "Variable-latency DIV/IDIV (0xF6/0xF7) leaks operand magnitude."
        },
        "fullDescription": {
            "text": (
                "Hardware DIV/IDIV instructions execute in data-dependent "
                "cycle counts on x86-64 CPUs, leaking secret operand values. "
                "Use Barrett reduction, Montgomery arithmetic, or shifts."
            )
        },
        "defaultConfiguration": {"level": "error"},
        "properties": {
            "tags": ["security", "constant-time", "side-channel", "CWE-208"],
            "precision": "very-high",
            "security-severity": "8.8",
        },
    },
    "CT-004": {
        "id": "CT-004",
        "name": "IndirectBranchTimingLeak",
        "shortDescription": {
            "text": "Indirect jump/call (0xFF /2-/5) introduces BTB side channel."
        },
        "fullDescription": {
            "text": (
                "Indirect jumps and calls leak control-flow targets via "
                "branch target buffer (BTB) contention and speculative "
                "execution side channels."
            )
        },
        "defaultConfiguration": {"level": "error"},
        "properties": {
            "tags": ["security", "constant-time", "side-channel", "CWE-208"],
            "precision": "high",
            "security-severity": "8.2",
        },
    },
    "SC-001": {
        "id": "SC-001",
        "name": "SupplyChainBinaryDivergence",
        "shortDescription": {
            "text": "Binary SHA-256 fingerprint diverges from trusted baseline."
        },
        "fullDescription": {
            "text": (
                "The compiled binary's SHA-256 fingerprint does not match the "
                "expected reproducible-build baseline, indicating potential "
                "supply-chain tampering or non-deterministic build drift."
            )
        },
        "defaultConfiguration": {"level": "error"},
        "properties": {
            "tags": ["security", "supply-chain", "reproducible-builds", "CWE-494"],
            "precision": "very-high",
            "security-severity": "9.5",
        },
    },
}


@dataclasses.dataclass
class ProgramHeader:
    p_type: int
    p_flags: int
    p_offset: int
    p_vaddr: int
    p_paddr: int
    p_filesz: int
    p_memsz: int
    p_align: int


@dataclasses.dataclass
class DecodedInstruction:
    offset: int          # File offset
    vaddr: int           # Virtual address
    raw: bytes           # Raw instruction bytes
    mnemonic: str        # Mnemonic summary
    is_cmov: bool = False


@dataclasses.dataclass
class Finding:
    rule_id: str
    severity: str
    message: str
    file_path: str
    file_offset: Optional[int] = None
    vaddr: Optional[int] = None
    raw_hex: Optional[str] = None
    mnemonic: Optional[str] = None


@dataclasses.dataclass
class BinaryAuditResult:
    file_path: str
    file_name: str
    file_size: int
    sha256: str
    code_sha256: Optional[str]
    elf_valid: bool
    e_machine: Optional[int]
    e_entry: Optional[int]
    pt_load_count: int
    code_offset: Optional[int]
    code_size: int
    instruction_count: int
    cmov_count: int
    baseline_match: Optional[bool]
    findings: List[Finding]

    @property
    def passed(self) -> bool:
        return self.elf_valid and len(self.findings) == 0


def _parse_modrm(code: bytes, pos: int) -> Tuple[int, int, int, int]:
    """Decode ModR/M + optional SIB + displacement, returning (next_pos, mod, reg, rm)."""
    if pos >= len(code):
        return pos, 0, 0, 0
    modrm = code[pos]
    pos += 1
    mod = (modrm >> 6) & 0x3
    reg = (modrm >> 3) & 0x7
    rm = modrm & 0x7

    if mod != 3:
        if rm == 4:
            # SIB byte follows
            if pos < len(code):
                sib = code[pos]
                pos += 1
                base = sib & 0x7
                if mod == 0 and base == 5:
                    pos = min(len(code), pos + 4)
        elif mod == 0 and rm == 5:
            # RIP-relative disp32
            pos = min(len(code), pos + 4)

        if mod == 1:
            pos = min(len(code), pos + 1)
        elif mod == 2:
            pos = min(len(code), pos + 4)

    return pos, mod, reg, rm


def decode_and_audit_x86_64(
    code: bytes,
    base_file_offset: int,
    base_vaddr: int,
    file_path: str,
) -> Tuple[List[DecodedInstruction], List[Finding]]:
    """
    Decode x86-64 machine code instruction-by-instruction and flag timing
    side-channel instructions.
    """
    instructions: List[DecodedInstruction] = []
    findings: List[Finding] = []

    pos = 0
    n = len(code)

    while pos < n:
        start = pos
        has_66 = False
        rex = 0

        # 1. Legacy prefixes
        while pos < n and code[pos] in LEGACY_PREFIXES:
            if code[pos] == 0x66:
                has_66 = True
            pos += 1

        # 2. Optional REX prefix (0x40..0x4F)
        if pos < n and 0x40 <= code[pos] <= 0x4F:
            rex = code[pos]
            pos += 1

        rex_w = (rex & 0x08) != 0

        if pos >= n:
            raw = code[start:n]
            instructions.append(
                DecodedInstruction(base_file_offset + start, base_vaddr + start, raw, "PREFIX_TRUNC")
            )
            break

        op = code[pos]
        pos += 1
        mnemonic = f"OP_{op:02X}"
        is_cmov = False

        # 3. Two-byte escape (0x0F)
        if op == 0x0F:
            if pos >= n:
                raw = code[start:n]
                instructions.append(
                    DecodedInstruction(base_file_offset + start, base_vaddr + start, raw, "0F_TRUNC")
                )
                break
            op2 = code[pos]
            pos += 1

            if op2 == 0x05:
                mnemonic = "SYSCALL"
            elif op2 == 0x0B:
                mnemonic = "UD2"
            elif 0x40 <= op2 <= 0x4F:
                pos, _, _, _ = _parse_modrm(code, pos)
                mnemonic = f"CMOV{JCC_MNEMONICS[op2 - 0x40][1:]}"
                is_cmov = True
            elif 0x80 <= op2 <= 0x8F:
                pos = min(n, pos + 4)
                mnemonic = JCC_MNEMONICS[op2 - 0x80]
                raw = code[start:pos]
                findings.append(
                    Finding(
                        rule_id="CT-002",
                        severity="error",
                        message=(
                            f"Timing side-channel: near conditional branch {mnemonic} "
                            f"(0x0F 0x{op2:02X}) at vaddr 0x{base_vaddr + start:x} "
                            f"(file offset 0x{base_file_offset + start:x})."
                        ),
                        file_path=file_path,
                        file_offset=base_file_offset + start,
                        vaddr=base_vaddr + start,
                        raw_hex=raw.hex(),
                        mnemonic=mnemonic,
                    )
                )
            elif 0x90 <= op2 <= 0x9F:
                pos, _, _, _ = _parse_modrm(code, pos)
                mnemonic = f"SET{JCC_MNEMONICS[op2 - 0x90][1:]}"
            elif op2 in (0x1F, 0xAF, 0xB6, 0xB7, 0xBE, 0xBF, 0xA3, 0xAB, 0xB3, 0xBB, 0xBC, 0xBD, 0xA5, 0xAD):
                pos, _, _, _ = _parse_modrm(code, pos)
                mnemonic = f"0F_{op2:02X}"
            elif op2 in (0xBA, 0xA4, 0xAC):
                pos, _, _, _ = _parse_modrm(code, pos)
                pos = min(n, pos + 1)
                mnemonic = f"0F_{op2:02X}"
            elif 0xC8 <= op2 <= 0xCF:
                mnemonic = "BSWAP"
            elif op2 == 0x38:
                if pos < n:
                    pos += 1
                    pos, _, _, _ = _parse_modrm(code, pos)
                mnemonic = "0F38"
            elif op2 == 0x3A:
                if pos < n:
                    pos += 1
                    pos, _, _, _ = _parse_modrm(code, pos)
                    pos = min(n, pos + 1)
                mnemonic = "0F3A"
            else:
                pos, _, _, _ = _parse_modrm(code, pos)
                mnemonic = f"0F_{op2:02X}"

        # 4. One-byte opcodes
        elif 0x70 <= op <= 0x7F:
            pos = min(n, pos + 1)
            mnemonic = JCC_MNEMONICS[op - 0x70]
            raw = code[start:pos]
            findings.append(
                Finding(
                    rule_id="CT-001",
                    severity="error",
                    message=(
                        f"Timing side-channel: short conditional branch {mnemonic} "
                        f"(0x{op:02X}) at vaddr 0x{base_vaddr + start:x} "
                        f"(file offset 0x{base_file_offset + start:x})."
                    ),
                    file_path=file_path,
                    file_offset=base_file_offset + start,
                    vaddr=base_vaddr + start,
                    raw_hex=raw.hex(),
                    mnemonic=mnemonic,
                )
            )
        elif op in LOOP_MNEMONICS:
            pos = min(n, pos + 1)
            mnemonic = LOOP_MNEMONICS[op]
            raw = code[start:pos]
            findings.append(
                Finding(
                    rule_id="CT-001",
                    severity="error",
                    message=(
                        f"Timing side-channel: conditional loop/branch {mnemonic} "
                        f"(0x{op:02X}) at vaddr 0x{base_vaddr + start:x} "
                        f"(file offset 0x{base_file_offset + start:x})."
                    ),
                    file_path=file_path,
                    file_offset=base_file_offset + start,
                    vaddr=base_vaddr + start,
                    raw_hex=raw.hex(),
                    mnemonic=mnemonic,
                )
            )
        elif op in (0xF6, 0xF7):
            pos, _, reg, _ = _parse_modrm(code, pos)
            if reg in (0, 1):
                mnemonic = "TEST"
                imm_len = 1 if op == 0xF6 else (2 if has_66 else 4)
                pos = min(n, pos + imm_len)
            elif reg == 2:
                mnemonic = "NOT"
            elif reg == 3:
                mnemonic = "NEG"
            elif reg == 4:
                mnemonic = "MUL"
            elif reg == 5:
                mnemonic = "IMUL"
            elif reg in (6, 7):
                mnemonic = "DIV" if reg == 6 else "IDIV"
                raw = code[start:pos]
                findings.append(
                    Finding(
                        rule_id="CT-003",
                        severity="error",
                        message=(
                            f"Timing side-channel: variable-latency {mnemonic} "
                            f"(0x{op:02X} /{reg}) at vaddr 0x{base_vaddr + start:x} "
                            f"(file offset 0x{base_file_offset + start:x})."
                        ),
                        file_path=file_path,
                        file_offset=base_file_offset + start,
                        vaddr=base_vaddr + start,
                        raw_hex=raw.hex(),
                        mnemonic=mnemonic,
                    )
                )
        elif op == 0xFF:
            pos, _, reg, _ = _parse_modrm(code, pos)
            if reg in (2, 3, 4, 5):
                mnemonic = "CALL_INDIRECT" if reg in (2, 3) else "JMP_INDIRECT"
                raw = code[start:pos]
                findings.append(
                    Finding(
                        rule_id="CT-004",
                        severity="error",
                        message=(
                            f"Timing side-channel: indirect control transfer {mnemonic} "
                            f"(0xFF /{reg}) at vaddr 0x{base_vaddr + start:x} "
                            f"(file offset 0x{base_file_offset + start:x})."
                        ),
                        file_path=file_path,
                        file_offset=base_file_offset + start,
                        vaddr=base_vaddr + start,
                        raw_hex=raw.hex(),
                        mnemonic=mnemonic,
                    )
                )
            elif reg == 0:
                mnemonic = "INC"
            elif reg == 1:
                mnemonic = "DEC"
            elif reg == 6:
                mnemonic = "PUSH"
        elif op in (
            0x00, 0x01, 0x02, 0x03,
            0x08, 0x09, 0x0A, 0x0B,
            0x10, 0x11, 0x12, 0x13,
            0x18, 0x19, 0x1A, 0x1B,
            0x20, 0x21, 0x22, 0x23,
            0x28, 0x29, 0x2A, 0x2B,
            0x30, 0x31, 0x32, 0x33,
            0x38, 0x39, 0x3A, 0x3B,
            0x63, 0x84, 0x85, 0x86, 0x87,
            0x88, 0x89, 0x8A, 0x8B, 0x8D, 0x8F,
            0xD0, 0xD1, 0xD2, 0xD3, 0xFE,
        ):
            pos, _, _, _ = _parse_modrm(code, pos)
            if op in (0x88, 0x89, 0x8A, 0x8B):
                mnemonic = "MOV"
            elif op in (0x00, 0x01, 0x02, 0x03):
                mnemonic = "ADD"
            elif op in (0x28, 0x29, 0x2A, 0x2B):
                mnemonic = "SUB"
            elif op in (0x38, 0x39, 0x3A, 0x3B):
                mnemonic = "CMP"
            elif op in (0x30, 0x31, 0x32, 0x33):
                mnemonic = "XOR"
            elif op == 0x8D:
                mnemonic = "LEA"
            elif op in (0x84, 0x85):
                mnemonic = "TEST"
        elif op in (0x04, 0x0C, 0x14, 0x1C, 0x24, 0x2C, 0x34, 0x3C, 0x6A, 0xA8, 0xCD, 0xEB):
            pos = min(n, pos + 1)
            mnemonic = "JMP_REL8" if op == 0xEB else f"OP_{op:02X}"
        elif op in (0x05, 0x0D, 0x15, 0x1D, 0x25, 0x2D, 0x35, 0x3D, 0x68, 0xA9):
            pos = min(n, pos + (2 if has_66 else 4))
        elif 0x50 <= op <= 0x5F:
            mnemonic = "PUSH" if op < 0x58 else "POP"
        elif op == 0x69:
            pos, _, _, _ = _parse_modrm(code, pos)
            pos = min(n, pos + (2 if has_66 else 4))
            mnemonic = "IMUL"
        elif op == 0x6B:
            pos, _, _, _ = _parse_modrm(code, pos)
            pos = min(n, pos + 1)
            mnemonic = "IMUL"
        elif op in (0x80, 0x82, 0x83, 0xC0, 0xC1, 0xC6):
            pos, _, _, _ = _parse_modrm(code, pos)
            pos = min(n, pos + 1)
            mnemonic = "SHIFT_IMM8" if op in (0xC0, 0xC1) else f"GRP_{op:02X}"
        elif op in (0x81, 0xC7):
            pos, _, _, _ = _parse_modrm(code, pos)
            pos = min(n, pos + (2 if has_66 else 4))
            mnemonic = "MOV_IMM" if op == 0xC7 else "ALU_IMM"
        elif 0x90 <= op <= 0x9F:
            mnemonic = "NOP" if op == 0x90 else f"OP_{op:02X}"
        elif 0xB0 <= op <= 0xB7:
            pos = min(n, pos + 1)
            mnemonic = "MOV_R8_IMM8"
        elif 0xB8 <= op <= 0xBF:
            imm_len = 8 if rex_w else (2 if has_66 else 4)
            pos = min(n, pos + imm_len)
            mnemonic = "MOV_R_IMM"
        elif op == 0xC2:
            pos = min(n, pos + 2)
            mnemonic = "RET_IMM16"
        elif op == 0xC3:
            mnemonic = "RET"
        elif op == 0xC9:
            mnemonic = "LEAVE"
        elif op in (0xCC, 0xCF, 0xF4, 0xF5, 0xF8, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD):
            mnemonic = "INT3" if op == 0xCC else f"OP_{op:02X}"
        elif op in (0xE8, 0xE9):
            pos = min(n, pos + 4)
            mnemonic = "CALL_REL32" if op == 0xE8 else "JMP_REL32"
        else:
            # Unknown 1-byte opcode: advance 1 byte (already consumed)
            mnemonic = f"UNKNOWN_{op:02X}"

        raw = code[start:pos]
        instructions.append(
            DecodedInstruction(
                offset=base_file_offset + start,
                vaddr=base_vaddr + start,
                raw=raw,
                mnemonic=mnemonic,
                is_cmov=is_cmov,
            )
        )

    return instructions, findings


def audit_elf64_binary(
    path: Path,
    expected_sha256: Optional[str] = None,
) -> BinaryAuditResult:
    """Validate an ELF64 x86-64 binary and audit its executable machine code."""
    data = path.read_bytes()
    file_size = len(data)
    file_sha256 = hashlib.sha256(data).hexdigest()
    file_path_str = str(path.resolve())
    findings: List[Finding] = []

    baseline_match: Optional[bool] = None
    if expected_sha256 is not None:
        baseline_match = file_sha256.lower() == expected_sha256.lower()
        if not baseline_match:
            findings.append(
                Finding(
                    rule_id="SC-001",
                    severity="error",
                    message=(
                        f"Supply-chain SHA-256 mismatch for {path.name}: "
                        f"expected {expected_sha256}, got {file_sha256}."
                    ),
                    file_path=file_path_str,
                    file_offset=0,
                )
            )

    def _fail_elf(msg: str, offset: int = 0) -> BinaryAuditResult:
        findings.append(
            Finding(
                rule_id="ELF-001",
                severity="error",
                message=msg,
                file_path=file_path_str,
                file_offset=offset,
            )
        )
        return BinaryAuditResult(
            file_path=file_path_str,
            file_name=path.name,
            file_size=file_size,
            sha256=file_sha256,
            code_sha256=None,
            elf_valid=False,
            e_machine=None,
            e_entry=None,
            pt_load_count=0,
            code_offset=None,
            code_size=0,
            instruction_count=0,
            cmov_count=0,
            baseline_match=baseline_match,
            findings=findings,
        )

    if file_size < ELF64_EHDR_SIZE:
        return _fail_elf(
            f"File too small for ELF64 header: {file_size} bytes (minimum {ELF64_EHDR_SIZE})."
        )

    e_ident = data[:16]
    if e_ident[:4] != ELF_MAGIC:
        return _fail_elf(f"Invalid ELF magic bytes: {e_ident[:4].hex()} (expected 7f454c46).")

    if e_ident[4] != ELFCLASS64:
        return _fail_elf(f"Unsupported ELF class: {e_ident[4]} (expected ELFCLASS64=2).", 4)

    if e_ident[5] != ELFDATA2LSB:
        return _fail_elf(f"Unsupported ELF endianness: {e_ident[5]} (expected ELFDATA2LSB=1).", 5)

    (
        e_type,
        e_machine,
        e_version,
        e_entry,
        e_phoff,
        e_shoff,
        e_flags,
        e_ehsize,
        e_phentsize,
        e_phnum,
        e_shentsize,
        e_shnum,
        e_shstrndx,
    ) = struct.unpack_from("<HHIQQQIHHHHHH", data, 16)

    if e_machine != EM_X86_64:
        return _fail_elf(
            f"Unsupported ELF machine architecture: {e_machine} (expected EM_X86_64={EM_X86_64}).",
            18,
        )

    if e_ehsize != ELF64_EHDR_SIZE:
        return _fail_elf(
            f"Unexpected ELF64 header size: {e_ehsize} (expected {ELF64_EHDR_SIZE}).",
            52,
        )

    if e_phnum == 0 or e_phentsize != ELF64_PHDR_SIZE:
        return _fail_elf(
            f"Invalid program header table: e_phnum={e_phnum}, e_phentsize={e_phentsize}.",
            54,
        )

    pht_end = e_phoff + e_phnum * e_phentsize
    if e_phoff < ELF64_EHDR_SIZE or pht_end > file_size:
        return _fail_elf(
            f"Program header table [0x{e_phoff:x}, 0x{pht_end:x}) exceeds file size 0x{file_size:x}.",
            32,
        )

    pt_loads: List[ProgramHeader] = []
    for i in range(e_phnum):
        ph_off = e_phoff + i * e_phentsize
        p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = (
            struct.unpack_from("<IIQQQQQQ", data, ph_off)
        )
        if p_type == PT_LOAD:
            if p_offset + p_filesz > file_size:
                return _fail_elf(
                    f"PT_LOAD[{i}] file range [0x{p_offset:x}, 0x{p_offset + p_filesz:x}) "
                    f"exceeds file size 0x{file_size:x}.",
                    ph_off,
                )
            if p_filesz > p_memsz:
                return _fail_elf(
                    f"PT_LOAD[{i}] p_filesz (0x{p_filesz:x}) exceeds p_memsz (0x{p_memsz:x}).",
                    ph_off,
                )
            pt_loads.append(
                ProgramHeader(
                    p_type=p_type,
                    p_flags=p_flags,
                    p_offset=p_offset,
                    p_vaddr=p_vaddr,
                    p_paddr=p_paddr,
                    p_filesz=p_filesz,
                    p_memsz=p_memsz,
                    p_align=p_align,
                )
            )

    if not pt_loads:
        return _fail_elf("ELF64 binary contains no PT_LOAD segments.", e_phoff)

    # Locate executable PT_LOAD segment containing e_entry
    entry_seg: Optional[ProgramHeader] = None
    for seg in pt_loads:
        if (seg.p_flags & PF_X) and (seg.p_vaddr <= e_entry < seg.p_vaddr + seg.p_filesz):
            entry_seg = seg
            break

    if entry_seg is None:
        return _fail_elf(
            f"Entry point 0x{e_entry:x} does not fall inside any executable (PF_X) PT_LOAD segment.",
            24,
        )

    # Slice executable machine code starting at e_entry through end of segment
    code_offset = entry_seg.p_offset + (e_entry - entry_seg.p_vaddr)
    code_end = entry_seg.p_offset + entry_seg.p_filesz
    code_bytes = data[code_offset:code_end]
    code_sha256 = hashlib.sha256(code_bytes).hexdigest()

    instructions, ct_findings = decode_and_audit_x86_64(
        code=code_bytes,
        base_file_offset=code_offset,
        base_vaddr=e_entry,
        file_path=file_path_str,
    )
    findings.extend(ct_findings)

    cmov_count = sum(1 for ins in instructions if ins.is_cmov)

    return BinaryAuditResult(
        file_path=file_path_str,
        file_name=path.name,
        file_size=file_size,
        sha256=file_sha256,
        code_sha256=code_sha256,
        elf_valid=True,
        e_machine=e_machine,
        e_entry=e_entry,
        pt_load_count=len(pt_loads),
        code_offset=code_offset,
        code_size=len(code_bytes),
        instruction_count=len(instructions),
        cmov_count=cmov_count,
        baseline_match=baseline_match,
        findings=findings,
    )


def _to_sarif_uri(file_path: str, base_dir: Optional[Path] = None) -> str:
    p = Path(file_path)
    if base_dir is not None:
        try:
            return p.resolve().relative_to(base_dir.resolve()).as_posix()
        except ValueError:
            pass
    return p.as_posix()


def build_sarif_report(
    results: Sequence[BinaryAuditResult],
    base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Build a standards-compliant SARIF 2.1.0 report for GitHub Code Scanning."""
    sarif_results: List[Dict[str, Any]] = []
    artifacts: List[Dict[str, Any]] = []

    for res in results:
        uri = _to_sarif_uri(res.file_path, base_dir)
        artifacts.append(
            {
                "location": {"uri": uri},
                "length": res.file_size,
                "hashes": {"sha-256": res.sha256},
                "mimeType": "application/x-executable",
            }
        )
        for f in res.findings:
            phys_loc: Dict[str, Any] = {
                "artifactLocation": {"uri": uri},
            }
            if f.file_offset is not None:
                phys_loc["region"] = {
                    "byteOffset": f.file_offset,
                    "byteLength": len(bytes.fromhex(f.raw_hex)) if f.raw_hex else 1,
                }
            if f.vaddr is not None:
                phys_loc["address"] = {
                    "absoluteAddress": f.vaddr,
                    "name": f.mnemonic or f.rule_id,
                }

            sarif_entry: Dict[str, Any] = {
                "ruleId": f.rule_id,
                "level": f.severity,
                "message": {"text": f.message},
                "locations": [{"physicalLocation": phys_loc}],
                "partialFingerprints": {
                    "primaryLocationLineHash": hashlib.sha256(
                        f"{res.sha256}:{f.rule_id}:{f.file_offset}".encode("utf-8")
                    ).hexdigest()[:32]
                },
            }
            if f.raw_hex:
                sarif_entry["properties"] = {
                    "instructionBytes": f.raw_hex,
                    "mnemonic": f.mnemonic,
                }
            sarif_results.append(sarif_entry)

    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": TOOL_NAME,
                        "version": TOOL_VERSION,
                        "informationUri": TOOL_INFO_URI,
                        "rules": list(RULES.values()),
                    }
                },
                "artifacts": artifacts,
                "results": sarif_results,
                "invocations": [
                    {
                        "executionSuccessful": True,
                        "endTimeUtc": now_utc,
                        "properties": {
                            "binariesAudited": len(results),
                            "binariesPassed": sum(1 for r in results if r.passed),
                            "totalFindings": len(sarif_results),
                        },
                    }
                ],
            }
        ],
    }


def build_markdown_report(results: Sequence[BinaryAuditResult]) -> str:
    """Generate an executive Markdown security report."""
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed
    total_findings = sum(len(r.findings) for r in results)
    overall_status = "PASS" if failed == 0 and total > 0 else "FAIL"
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        "# Binary Auditor — Executive Security Report",
        "",
        f"- **Audit Timestamp:** `{now_utc}`",
        f"- **Tool:** `{TOOL_NAME} v{TOOL_VERSION}`",
        f"- **Overall Verdict:** **{overall_status}** ({passed}/{total} binaries passed, {total_findings} findings)",
        "",
        "## Binary Inventory & Constant-Time Verification",
        "",
        "| Binary | Verdict | Size (B) | Entry (`e_entry`) | Code (B) | Insns | `CMOVcc` | Findings | SHA-256 (first 16 hex) |",
        "| :--- | :---: | ---: | :---: | ---: | ---: | ---: | ---: | :--- |",
    ]

    for r in results:
        verdict = "PASS" if r.passed else "FAIL"
        entry_str = f"`0x{r.e_entry:x}`" if r.e_entry is not None else "INVALID"
        lines.append(
            f"| `{r.file_name}` | **{verdict}** | {r.file_size} | {entry_str} | "
            f"{r.code_size} | {r.instruction_count} | {r.cmov_count} | "
            f"{len(r.findings)} | `{r.sha256[:16]}...` |"
        )

    lines.extend(["", "## Supply-Chain Fingerprints (SHA-256)", ""])
    for r in results:
        code_hash = r.code_sha256 or "N/A"
        lines.append(f"- **`{r.file_name}`**")
        lines.append(f"  - File SHA-256: `{r.sha256}`")
        lines.append(f"  - Code SHA-256: `{code_hash}`")

    lines.extend(["", "## Security Findings", ""])
    if total_findings == 0:
        lines.append(
            "No ELF64 integrity violations, timing side-channel instructions "
            "(`Jcc`, `DIV`/`IDIV`, indirect jumps/calls), or supply-chain "
            "fingerprint divergences were detected."
        )
    else:
        lines.extend([
            "| Binary | Rule ID | Severity | Offset | VAddr | Mnemonic | Bytes | Details |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |",
        ])
        for r in results:
            for f in r.findings:
                off_s = f"`0x{f.file_offset:x}`" if f.file_offset is not None else "-"
                va_s = f"`0x{f.vaddr:x}`" if f.vaddr is not None else "-"
                mnem = f"`{f.mnemonic}`" if f.mnemonic else "-"
                raw_s = f"`{f.raw_hex}`" if f.raw_hex else "-"
                lines.append(
                    f"| `{r.file_name}` | `{f.rule_id}` | `{f.severity}` | "
                    f"{off_s} | {va_s} | {mnem} | {raw_s} | {f.message} |"
                )

    lines.append("")
    return "\n".join(lines)


def collect_target_files(targets: Sequence[str]) -> List[Path]:
    """Expand files and directories into a sorted list of target binary paths."""
    collected: List[Path] = []
    for t in targets:
        p = Path(t)
        if p.is_dir():
            collected.extend(sorted(p.glob("*.elf")))
        elif p.is_file():
            collected.append(p)
        else:
            raise FileNotFoundError(f"Target path not found: {t}")
    return collected


def load_baseline(baseline_path: Optional[str]) -> Dict[str, str]:
    """Load an optional JSON baseline mapping `{filename: sha256}`."""
    if not baseline_path:
        return {}
    raw = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Baseline manifest must be a JSON object mapping filename -> sha256.")
    return {str(k): str(v) for k, v in raw.items()}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="binary_auditor.py",
        description=(
            "Audit x86-64 Linux ELF64 binaries for structural integrity, "
            "constant-time side channels, and supply-chain SHA-256 equivalence."
        ),
    )
    parser.add_argument(
        "targets",
        nargs="+",
        help="One or more ELF64 binary paths or directories containing *.elf files.",
    )
    parser.add_argument(
        "--sarif",
        default="audit.sarif",
        help="Path to write SARIF 2.1.0 report (default: audit.sarif).",
    )
    parser.add_argument(
        "--markdown",
        default="security_report.md",
        help="Path to write executive Markdown report (default: security_report.md).",
    )
    parser.add_argument(
        "--baseline",
        default=None,
        help="Optional JSON file mapping binary filename -> expected SHA-256 hex.",
    )
    parser.add_argument(
        "--emit-baseline",
        default=None,
        help="Optional path to write a SHA-256 baseline JSON manifest of audited binaries.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress per-binary stdout summary.",
    )

    args = parser.parse_args(argv)

    try:
        files = collect_target_files(args.targets)
        if not files:
            print("Error: no ELF64 binaries found in target paths.", file=sys.stderr)
            return 2
        baseline = load_baseline(args.baseline)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    results: List[BinaryAuditResult] = []
    for fpath in files:
        expected_hash = baseline.get(fpath.name)
        results.append(audit_elf64_binary(fpath, expected_sha256=expected_hash))

    sarif_doc = build_sarif_report(results, base_dir=Path.cwd())
    sarif_path = Path(args.sarif)
    sarif_path.parent.mkdir(parents=True, exist_ok=True)
    sarif_path.write_text(json.dumps(sarif_doc, indent=2) + "\n", encoding="utf-8")

    md_doc = build_markdown_report(results)
    md_path = Path(args.markdown)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(md_doc, encoding="utf-8")

    if args.emit_baseline:
        manifest = {r.file_name: r.sha256 for r in results}
        out_base = Path(args.emit_baseline)
        out_base.parent.mkdir(parents=True, exist_ok=True)
        out_base.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    if not args.quiet:
        for r in results:
            status = "PASS" if r.passed else "FAIL"
            print(
                f"[{status}] {r.file_name}: {r.instruction_count} insns "
                f"(CMOV={r.cmov_count}), {len(r.findings)} findings, "
                f"sha256={r.sha256[:16]}..."
            )
            for f in r.findings:
                print(f"       -> {f.rule_id}: {f.message}")

    all_passed = all(r.passed for r in results)
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
