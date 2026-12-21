#!/usr/bin/env python3
"""
Automated test suite for Product 4: Binary Auditor.

Verifies:
  1. All 5 real x86-64 ELF64 binaries in ..\\..\\build\\elf\\ PASS with 0 timing leaks,
     valid ELF64 headers, SHA-256 fingerprints, valid SARIF 2.1.0 (`audit.sarif`),
     and executive Markdown report (`security_report.md`).
  2. Synthetic timing-leaky ELF64 binary containing `JNE 0x75` + `DIV 0xF7` is
     flagged with both CT-001 and CT-003 in SARIF 2.1.0 and exits non-zero.
  3. Near conditional jump (`0F 85`) and indirect jump (`FF E0`) are flagged
     with CT-002 and CT-004 respectively.
  4. ELF64 integrity violations (bad magic, non-x86-64 machine, out-of-bounds
     PT_LOAD) are flagged with ELF-001.
  5. Supply-chain SHA-256 baseline equivalence passes on identical binaries and
     flags SC-001 on divergence.
"""

from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import binary_auditor as ba

HERE = Path(__file__).resolve().parent
ELF_DIR = (HERE / ".." / ".." / "build" / "elf").resolve()
CLI_SCRIPT = HERE / "binary_auditor.py"


def build_minimal_elf64(
    code: bytes,
    *,
    magic: bytes = b"\x7fELF",
    e_machine: int = 62,
    p_filesz_override: int | None = None,
) -> bytes:
    """Construct a valid minimal x86-64 Linux ELF64 executable around `code`."""
    ehdr_size = 64
    phdr_size = 56
    code_offset = ehdr_size + phdr_size  # 0x78
    vaddr_base = 0x400000
    e_entry = vaddr_base + code_offset
    total_size = code_offset + len(code)
    p_filesz = total_size if p_filesz_override is None else p_filesz_override
    p_memsz = max(total_size, p_filesz)

    e_ident = magic + bytes([2, 1, 1, 0]) + b"\x00" * 8
    ehdr = e_ident + struct.pack(
        "<HHIQQQIHHHHHH",
        2,          # e_type = ET_EXEC
        e_machine,  # e_machine = EM_X86_64 (62)
        1,          # e_version = EV_CURRENT
        e_entry,    # e_entry
        ehdr_size,  # e_phoff = 64
        0,          # e_shoff
        0,          # e_flags
        ehdr_size,  # e_ehsize
        phdr_size,  # e_phentsize
        1,          # e_phnum
        0,          # e_shentsize
        0,          # e_shnum
        0,          # e_shstrndx
    )
    phdr = struct.pack(
        "<IIQQQQQQ",
        1,           # p_type = PT_LOAD
        5,           # p_flags = PF_R | PF_X
        0,           # p_offset
        vaddr_base,  # p_vaddr
        vaddr_base,  # p_paddr
        p_filesz,    # p_filesz
        p_memsz,     # p_memsz
        0x1000,      # p_align
    )
    return ehdr + phdr + code


def assert_valid_sarif_210(tc: unittest.TestCase, sarif: dict) -> None:
    """Assert core OASIS SARIF 2.1.0 & GitHub Code Scanning schema invariants."""
    tc.assertEqual(sarif.get("version"), "2.1.0")
    tc.assertIn("sarif-2.1.0", sarif.get("$schema", ""))
    runs = sarif.get("runs")
    tc.assertIsInstance(runs, list)
    tc.assertGreaterEqual(len(runs), 1)
    run = runs[0]
    driver = run["tool"]["driver"]
    tc.assertEqual(driver["name"], ba.TOOL_NAME)
    tc.assertIsInstance(driver["rules"], list)
    rule_ids = {r["id"] for r in driver["rules"]}
    tc.assertTrue({"ELF-001", "CT-001", "CT-002", "CT-003", "CT-004", "SC-001"}.issubset(rule_ids))
    tc.assertIsInstance(run["results"], list)
    tc.assertIsInstance(run["artifacts"], list)
    tc.assertTrue(run["invocations"][0]["executionSuccessful"])


class TestBinaryAuditor(unittest.TestCase):
    def test_01_audit_all_five_real_elf_binaries_pass(self) -> None:
        elf_files = sorted(ELF_DIR.glob("*.elf"))
        self.assertEqual(
            len(elf_files),
            5,
            f"Expected 5 real ELF binaries in {ELF_DIR}, found {[f.name for f in elf_files]}",
        )

        sarif_out = HERE / "audit.sarif"
        md_out = HERE / "security_report.md"

        proc = subprocess.run(
            [
                sys.executable,
                str(CLI_SCRIPT),
                str(ELF_DIR),
                "--sarif",
                str(sarif_out),
                "--markdown",
                str(md_out),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Expected exit code 0 on 5 real ELF binaries.\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )

        # Verify SARIF 2.1.0 output
        self.assertTrue(sarif_out.is_file())
        sarif = json.loads(sarif_out.read_text(encoding="utf-8"))
        assert_valid_sarif_210(self, sarif)
        run = sarif["runs"][0]
        self.assertEqual(len(run["artifacts"]), 5)
        self.assertEqual(len(run["results"]), 0, f"Unexpected findings: {run['results']}")
        self.assertEqual(run["invocations"][0]["properties"]["binariesPassed"], 5)

        # Verify Markdown report
        self.assertTrue(md_out.is_file())
        md_text = md_out.read_text(encoding="utf-8")
        self.assertIn("**PASS** (5/5 binaries passed, 0 findings)", md_text)
        for ef in elf_files:
            self.assertIn(ef.name, md_text)

        # Verify direct API results (including CMOVcc detection on branchless kernels)
        api_results = {ef.name: ba.audit_elf64_binary(ef) for ef in elf_files}
        for name, res in api_results.items():
            self.assertTrue(res.passed, f"{name} failed audit: {res.findings}")
            self.assertTrue(res.elf_valid)
            self.assertEqual(res.e_machine, ba.EM_X86_64)
            self.assertEqual(len(res.sha256), 64)
            self.assertGreater(res.instruction_count, 0)
        self.assertGreaterEqual(api_results["ringbuf_tail.elf"].cmov_count, 1)
        self.assertGreaterEqual(api_results["saturating_sub.elf"].cmov_count, 1)

    def test_02_synthetic_leaky_elf_flags_jne_and_div_and_exits_nonzero(self) -> None:
        # Synthetic x86-64 code:
        #   48 39 f7    cmp rdi, rsi
        #   75 02       jne +2           <-- CT-001 (short Jcc 0x75)
        #   f7 f1       div ecx          <-- CT-003 (variable-latency DIV 0xF7 /6)
        #   c3          ret
        leaky_code = bytes.fromhex("48 39 f7 75 02 f7 f1 c3")
        elf_bytes = build_minimal_elf64(leaky_code)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            leaky_path = tmp / "synthetic_leaky.elf"
            sarif_path = tmp / "leaky.sarif"
            md_path = tmp / "leaky_report.md"
            leaky_path.write_bytes(elf_bytes)

            proc = subprocess.run(
                [
                    sys.executable,
                    str(CLI_SCRIPT),
                    str(leaky_path),
                    "--sarif",
                    str(sarif_path),
                    "--markdown",
                    str(md_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertNotEqual(proc.returncode, 0, "Leaky binary must exit non-zero")
            self.assertEqual(proc.returncode, 1)

            sarif = json.loads(sarif_path.read_text(encoding="utf-8"))
            assert_valid_sarif_210(self, sarif)
            results = sarif["runs"][0]["results"]
            self.assertEqual(len(results), 2, f"Expected 2 findings (JNE + DIV), got: {results}")

            rule_ids = {r["ruleId"] for r in results}
            self.assertEqual(rule_ids, {"CT-001", "CT-003"})

            mnemonics = {r["properties"]["mnemonic"] for r in results}
            self.assertEqual(mnemonics, {"JNE", "DIV"})

            md_text = md_path.read_text(encoding="utf-8")
            self.assertIn("**FAIL**", md_text)
            self.assertIn("CT-001", md_text)
            self.assertIn("CT-003", md_text)

    def test_03_near_jcc_and_indirect_jump_flagged(self) -> None:
        #   0f 85 02 00 00 00   jne rel32 (+2)   <-- CT-002
        #   ff e0               jmp rax          <-- CT-004
        #   c3                  ret
        code = bytes.fromhex("0f 85 02 00 00 00 ff e0 c3")
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "near_and_indirect.elf"
            p.write_bytes(build_minimal_elf64(code))
            res = ba.audit_elf64_binary(p)
            self.assertFalse(res.passed)
            rule_ids = [f.rule_id for f in res.findings]
            self.assertEqual(rule_ids, ["CT-002", "CT-004"])

    def test_04_elf64_integrity_checks(self) -> None:
        safe_code = bytes.fromhex("48 89 f8 c3")  # mov rax, rdi; ret
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)

            # Bad magic
            bad_magic = tmp / "bad_magic.elf"
            bad_magic.write_bytes(build_minimal_elf64(safe_code, magic=b"NOPE"))
            r1 = ba.audit_elf64_binary(bad_magic)
            self.assertFalse(r1.elf_valid)
            self.assertEqual(r1.findings[0].rule_id, "ELF-001")

            # Wrong machine (ARM64 = 183)
            bad_arch = tmp / "arm64.elf"
            bad_arch.write_bytes(build_minimal_elf64(safe_code, e_machine=183))
            r2 = ba.audit_elf64_binary(bad_arch)
            self.assertFalse(r2.elf_valid)
            self.assertEqual(r2.findings[0].rule_id, "ELF-001")

            # Out-of-bounds PT_LOAD
            oob_load = tmp / "oob.elf"
            oob_load.write_bytes(build_minimal_elf64(safe_code, p_filesz_override=999999))
            r3 = ba.audit_elf64_binary(oob_load)
            self.assertFalse(r3.elf_valid)
            self.assertEqual(r3.findings[0].rule_id, "ELF-001")

    def test_05_supply_chain_baseline_equivalence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            baseline_file = tmp / "baseline.json"
            sarif_ok = tmp / "ok.sarif"
            md_ok = tmp / "ok.md"

            # Emit baseline from real ELF directory
            p1 = subprocess.run(
                [
                    sys.executable,
                    str(CLI_SCRIPT),
                    str(ELF_DIR),
                    "--emit-baseline",
                    str(baseline_file),
                    "--sarif",
                    str(sarif_ok),
                    "--markdown",
                    str(md_ok),
                    "--quiet",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p1.returncode, 0)

            # Re-verify against matching baseline -> PASS
            p2 = subprocess.run(
                [
                    sys.executable,
                    str(CLI_SCRIPT),
                    str(ELF_DIR),
                    "--baseline",
                    str(baseline_file),
                    "--sarif",
                    str(sarif_ok),
                    "--markdown",
                    str(md_ok),
                    "--quiet",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p2.returncode, 0)

            # Tamper baseline hash -> SC-001 FAIL
            manifest = json.loads(baseline_file.read_text(encoding="utf-8"))
            first_key = next(iter(manifest))
            manifest[first_key] = "0" * 64
            baseline_file.write_text(json.dumps(manifest), encoding="utf-8")

            p3 = subprocess.run(
                [
                    sys.executable,
                    str(CLI_SCRIPT),
                    str(ELF_DIR),
                    "--baseline",
                    str(baseline_file),
                    "--sarif",
                    str(sarif_ok),
                    "--markdown",
                    str(md_ok),
                    "--quiet",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p3.returncode, 1)
            sarif = json.loads(sarif_ok.read_text(encoding="utf-8"))
            self.assertEqual(len(sarif["runs"][0]["results"]), 1)
            self.assertEqual(sarif["runs"][0]["results"][0]["ruleId"], "SC-001")


if __name__ == "__main__":
    unittest.main(verbosity=2)
