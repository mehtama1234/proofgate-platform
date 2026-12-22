# Binary Auditor — Executive Security Report

- **Audit Timestamp:** `2026-12-22 08:18:22 UTC`
- **Tool:** `Binary Auditor v1.0.0`
- **Overall Verdict:** **PASS** (5/5 binaries passed, 0 findings)

## Binary Inventory & Constant-Time Verification

| Binary | Verdict | Size (B) | Entry (`e_entry`) | Code (B) | Insns | `CMOVcc` | Findings | SHA-256 (first 16 hex) |
| :--- | :---: | ---: | :---: | ---: | ---: | ---: | ---: | :--- |
| `codec_u16_roundtrip.elf` | **PASS** | 138 | `0x400078` | 18 | 6 | 0 | 0 | `f6ca8c78a3d1764c...` |
| `escrow_release_seller.elf` | **PASS** | 141 | `0x400078` | 21 | 7 | 0 | 0 | `74515d4b66c04439...` |
| `midpoint_safe.elf` | **PASS** | 154 | `0x400078` | 34 | 11 | 0 | 0 | `74e05f87f4371964...` |
| `ringbuf_tail.elf` | **PASS** | 169 | `0x400078` | 49 | 16 | 1 | 0 | `156b46c9330f86e1...` |
| `saturating_sub.elf` | **PASS** | 161 | `0x400078` | 41 | 11 | 1 | 0 | `f9e54c23b097a2b9...` |

## Supply-Chain Fingerprints (SHA-256)

- **`codec_u16_roundtrip.elf`**
  - File SHA-256: `f6ca8c78a3d1764c458c63397785806b640834c3aa66f757339c5acd840ec00d`
  - Code SHA-256: `a20d26f91c7fbd2b655e616c4a216706175b8ea42b41c89a7d3142350f75dbeb`
- **`escrow_release_seller.elf`**
  - File SHA-256: `74515d4b66c044397552828cd8e03c9e2e1e364d46978097485bf63d855d56a3`
  - Code SHA-256: `08bf0074208d5b50c94a5404c326635328e613894a4f3c2cd346a607032f6a0e`
- **`midpoint_safe.elf`**
  - File SHA-256: `74e05f87f43719648f9a2a8953fb26138cf2badf4932a8778e1fd2b0c02f9cd8`
  - Code SHA-256: `57c72e5a483a19408cb1d9c7808244e47de36fee0521c1314ac09fe90643796b`
- **`ringbuf_tail.elf`**
  - File SHA-256: `156b46c9330f86e1ad9d7dcb80e0bddfe5635d5fcc9ed7154924ea303645fd31`
  - Code SHA-256: `f3cd4d84a97fa13d50301daea1baefab3d10179e4bc8cf2a74a79e8de237b303`
- **`saturating_sub.elf`**
  - File SHA-256: `f9e54c23b097a2b941d2a34eea3e979c1aab31d78c505a701d5dec18024d907d`
  - Code SHA-256: `91be1b74ae9c9c48d8dc8b9a6626c4446bb382a6f2905b873acf9330551ad796`

## Security Findings

No ELF64 integrity violations, timing side-channel instructions (`Jcc`, `DIV`/`IDIV`, indirect jumps/calls), or supply-chain fingerprint divergences were detected.
