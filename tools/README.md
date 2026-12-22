# Tools Directory

This folder contains the core formal-verification engines, compiler-backend provers, live demo runner, and generated JSON evidence files for Rattle Lab.

## Orchestration, Demo, and Certification Scripts

| File | Purpose |
| --- | --- |
| [`verify_all.py`](verify_all.py) | End-to-end verification suite that checks static audits, the local verified crates (`verified-ringbuf`, `verified-codec`), and the local Playground APIs. |
| [`run_live_demo.py`](run_live_demo.py) | Runs the scripted 3-minute live ProofGate walkthrough against a running server, printing Z3 solver timings, shareable `/proof/<id>` URLs, and a saved audit bundle. |
| [`certify_lab.py`](certify_lab.py) | Generates a proof-carrying verdict certificate by combining SHA-256 file hashes of all `.rt` and `.antt` sources with verification results across the lab. |
| [`run_audits.py`](run_audits.py) | Runs [`rattle_audit.py`](rattle_audit.py) across local crates and upstream `anthropics/rattle` examples and writes [`audit_summary.json`](audit_summary.json). |

## Verification & Compiler-Proof Engines

| Script | Purpose | Generated Artifact |
| --- | --- | --- |
| [`rattle_audit.py`](rattle_audit.py) | Static contract and threat-model auditor (`RattleGate`) for `.rt` and `.antt` files. Flags missing contracts and unsafe shortcuts. | [`audit_summary.json`](audit_summary.json) |
| [`rattle_smt.py`](rattle_smt.py) | 64-bit bitvector SMT prover (`RattleSMT`). Uses Z3 to prove that preconditions imply postconditions across all $2^{64}$ possible machine integers (no random sampling). | [`smt_results.json`](smt_results.json) |
| [`rattle_vcgen.py`](rattle_vcgen.py) | Parser, intermediate-representation lowerer, and Z3 verification-condition generator (`RattleVC`) for `.rt` functions. Verified by [`test_vcgen.py`](test_vcgen.py). | [`vcgen_results.json`](vcgen_results.json) |
| [`test_vcgen.py`](test_vcgen.py) | Automated unit tests for [`rattle_vcgen.py`](rattle_vcgen.py): 5 valid `.rt` functions that must pass universally and 3 buggy functions that must fail with exact 64-bit counterexamples. | — |
| [`rattle_loop_vc.py`](rattle_loop_vc.py) | Inductive `while`-loop invariant and termination prover (`RattleLoopVC`) over bounded 64-bit integers without unrolling loops. | [`loop_vc_results.json`](loop_vc_results.json) |
| [`rattle_cegis.py`](rattle_cegis.py) | Counterexample-guided proof-repair loop (`RattleCEGIS`). Runs `RattleVC` on a failing `.rt` function, inspects the counterexample, and synthesizes a verified fix. | [`cegis_results.json`](cegis_results.json) |
| [`rattle_x86_backend.py`](rattle_x86_backend.py) | Compiles verified `.rt` functions to x86-64 machine code (`RattleX86`) and proves the machine code matches the source semantics. | [`x86_refinement_results.json`](x86_refinement_results.json) |
| [`rattle_opt_elf.py`](rattle_opt_elf.py) | Optimizing x86-64 backend and Linux `ELF64` linker (`RattleOpt`). Compiles `O0` to `O3`, validates equivalence between the two, and emits executable ELF files. | [`opt_elf_results.json`](opt_elf_results.json) |
| [`rattle_elf_runner.py`](rattle_elf_runner.py) | Concrete x86-64 Linux `ELF64` loader, byte-by-byte CPU emulator, and syscall runner (`RattleRun`) for executing generated binaries on disk. | [`elf_runner_results.json`](elf_runner_results.json) |
| [`rattle_consttime.py`](rattle_consttime.py) | Constant-time and non-interference verifier (`RattleCT`) for x86-64 `ELF64` binaries. Checks that secret values cannot leak through branches or timing. | [`consttime_results.json`](consttime_results.json) |

## Generated JSON Result Artifacts

These JSON files are machine-readable outputs produced by the scripts above and consumed by the dashboard, compliance reports, and [`certify_lab.py`](certify_lab.py):

- [`audit_summary.json`](audit_summary.json) — Static contract audit summary from [`run_audits.py`](run_audits.py) / [`rattle_audit.py`](rattle_audit.py).
- [`smt_results.json`](smt_results.json) — Bitvector SMT proof results from [`rattle_smt.py`](rattle_smt.py).
- [`vcgen_results.json`](vcgen_results.json) — Verification-condition generator proofs and counterexamples from [`rattle_vcgen.py`](rattle_vcgen.py).
- [`loop_vc_results.json`](loop_vc_results.json) — Inductive loop-invariant and termination proof results from [`rattle_loop_vc.py`](rattle_loop_vc.py).
- [`cegis_results.json`](cegis_results.json) — Automated repair loop traces and final verified patches from [`rattle_cegis.py`](rattle_cegis.py).
- [`x86_refinement_results.json`](x86_refinement_results.json) — Source-to-x86-64 equivalence proof results from [`rattle_x86_backend.py`](rattle_x86_backend.py).
- [`opt_elf_results.json`](opt_elf_results.json) — `O0`-to-`O3` optimization validation and ELF64 build results from [`rattle_opt_elf.py`](rattle_opt_elf.py).
- [`elf_runner_results.json`](elf_runner_results.json) — Emulated x86-64 ELF64 execution traces from [`rattle_elf_runner.py`](rattle_elf_runner.py).
- [`consttime_results.json`](consttime_results.json) — Constant-time binary verification results from [`rattle_consttime.py`](rattle_consttime.py).
