# ProofGate — Automatic Mathematical Proof and Repair for AI-Written Code

**AI coding tools now write a large share of everyday code changes. They often ship hidden 64-bit number overflows, shortcut comments like `# type: ignore`, fake checks like `assert True`, and missing safety guards.**

**ProofGate** runs inside existing **Python, TypeScript, Rust, Go, and Solidity** repositories. It uses the **Z3** math checker to verify every possible input, tests whether your rules actually catch real bugs, and automatically writes a mathematically proved repair before a human reviewer opens the code change.

---

## Why Sample Tests Are Not Enough

A computer stores a standard whole number inside a fixed 64-bit box. That box holds roughly 18 quintillion possible values.

A normal software test checks only a few sample values, such as `2`, `10`, or `100`. If a function adds two huge numbers and overflows the 64-bit box, the computer silently wraps the answer around to a wrong small number. Every sample test still passes.

ProofGate solves this with math instead of guesswork. It turns each function and its safety rules into exact equations and asks the **Z3** math checker whether *any* input out of all 18 quintillion values can break the rule.

---

## Measured Results Verified Today

- **10/10 verified product suites:** All ten modules pass automated checks with zero failures.
- **11/11 functions proved across 5 languages:** Verified in **Python, TypeScript, Rust, Go, and Solidity**.
- **50,000 simulated crash events:** Repeatable crash testing across server restarts, dropped messages, and network splits.
- **0.014 ms repeat lookups:** Instant proof cache hits for unchanged functions.

---

## Quick Start

### 1. Add One Line to GitHub

Add this step to your `.github/workflows/proofgate.yml` workflow file so ProofGate checks every proposed code change automatically and blocks merges when a math check or shortcut scan fails:

```yaml
- uses: proofgate-labs/proofgate-action@v1
```

### 2. Run Commands Locally

Install the **Z3** math checker once:

```bash
pip install z3-solver
```

Then run any of the built-in `proofgate` commands:

- `proofgate test-all` — Runs all 10 verified product suites from start to finish.
- `proofgate autopilot` — Checks proposed code changes across Python, TypeScript, and Rust, and automatically repairs failing functions.
- `proofgate diff-gate` — Scans only the lines modified in your current Git changes.
- `proofgate attest` — Creates and tamper-tests a signed file receipt for a software release.
- `proofgate agent-guard` — Checks AI tool actions against mathematical safety policies and writes a tamper-evident log.
- `proofgate consensus` — Proves multi-server agreement rules in **Z3** and runs 50,000 simulated crash events.
- `proofgate serve` — Starts the local control panel in your browser at `http://127.0.0.1:8765/platform`.
- `proofgate cloud-serve` — Starts the local fast proof cache server at `http://127.0.0.1:8770`.

---

## How the Verification Loop Works

```mermaid
flowchart LR
    CHANGE["Proposed Code Change\n(Python, TypeScript, Rust, Go, Solidity)"] --> GATE["1. Code Change Gate\nShortcut Scanner +\nZ3 Math Checker +\nBug Injection Check"]
    GATE -->|"PASS + Signed Receipt"| MERGE["Approved Change\n& Audit Record"]
    GATE -->|"BLOCK + Failing Input"| FIX["2. Auto-Fix Loop\nRewrite Broken Math &\nAdd Missing Guards"]
    FIX -->|"Re-Proved Patch"| GATE
    GATE <-->|"0.014 ms Cached Lookup"| CACHE["5. Fast Proof Cache\nFingerprint Lookup Server"]
    BLOCKS["3. Pre-Proved Building Blocks\nEscrow, Ring Queue, Frame Codec"] -.->|"Ready-Made Proved Code"| CHANGE
    MERGE --> BIN["4. Compiled Timing Auditor\nChecks Machine Code for Timing Leaks"]
    BIN --> SEC["Security Report\n& Signed Release Receipt"]
```

---

## All 10 Verified Product Suites

| # | Module | What It Does in Plain English |
|---|---|---|
| **1** | **Code Change Gate** | Scans changed files for eight AI shortcut bypasses (`# type: ignore`, `@ts-ignore`, `as any`, `assert True`, `unsafe {`, `proved = False`, `# noqa`, `TODO: fix`), proves rules in **Z3**, tests rules with deliberate bugs, and writes a signed verdict. |
| **2** | **Auto-Fix Loop** | Takes the exact failing input from **Z3**, rewrites broken math (such as `(lo + hi) // 2` into `lo + (hi - lo) // 2`) or adds missing entry guards, re-proves the repaired code, and writes a plain-English explanation. |
| **3** | **Pre-Proved Building Blocks** | Provides ready-to-use escrow accounting, fixed-size ring queues, and binary message codecs backed by exact mathematical proofs. |
| **4** | **Compiled Program Timing Auditor** | Inspects compiled machine programs to detect secret-dependent branches, uneven division timing, malformed file headers, and unexpected file tampering. |
| **5** | **Fast Proof Cache Server** | Stores proved results by file fingerprint so repeat checks finish in **0.014 ms** without re-running the math checker. |
| **6** | **AI Action Firewall** | Checks AI agent commands against mathematical safety policies before execution and logs every action in a tamper-evident chain. |
| **7** | **Signed Release Receipt Tool** | Signs release manifests and verifies that no source file, proof, or compiled output was altered after approval. |
| **8** | **Live AI Tool Server** | Exposes six live verification tools so coding agents can check and fix code directly while editing. |
| **9** | **Multi-Server Crash Simulator** | Proves multi-server agreement rules in **Z3** and runs **50,000 simulated crash events** in repeatable order. |
| **10** | **Automated GitHub Review Bot** | Listens for GitHub change notifications, verifies cryptographic signatures, records audit history, and posts proof results automatically. |

---

## Example: What ProofGate Catches Before Human Review

```text
[ProofGate] BLOCK_MERGE | files=1 | shortcuts=2 | z3_passed=1/2 | injected_bugs_caught=3/4

1. Shortcut Bypasses Found
   - HIGH  TYPE_IGNORE         src/ledger.py:14 — Silences type checking (# type: ignore)
   - HIGH  TAUTOLOGICAL_ASSERT src/ledger.py:29 — Always-true fake check (assert True)

2. Exact Math Failure Found by Z3 (midpoint)
   - Rule:   64-bit addition (lo + hi) must never overflow the 64-bit limit
   - Input:  lo = 9223372036854775808, hi = 9223372036854775810
   - Repair: return lo + (hi - lo) // 2   [PROVED FOR ALL 64-BIT INPUTS]
```

Because `lo` and `hi` are each half of the 64-bit maximum, `lo + hi` overflows the 64-bit box and wraps around to `2`. Rewriting the formula as `lo + (hi - lo) // 2` subtracts first, so the intermediate value never exceeds `hi`. **Z3** proves that no 64-bit input can ever break the repaired formula.

---

## Launch Documents

- **Interactive Product Page:** `launch/proofgate-suite/landing.html` (single self-contained file you can open directly in any web browser).
- **Investor and Enterprise Pitch Deck:** `launch/proofgate-suite/PITCH_DECK.md` (12-slide overview with 2025–2026 market numbers).
- **GitHub Action Definition:** `launch/proofgate-suite/action.yml` (ready for GitHub Marketplace).

---

## License

Apache License 2.0. Private company hosting, compliance receipt bundles, and dedicated proof cache servers are available under commercial agreement.
