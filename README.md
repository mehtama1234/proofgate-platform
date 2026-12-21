# Rattle Lab and ProofGate

An open-source mathematical proof, automatic repair, and software-safety workbench built around **Anthropic**'s **Rattle** research preview and the **ProofGate** 10-part platform.

---

## New Here? Start in Plain English (30-Second Overview)

**What this repository does:** It checks software with exact math instead of guessing with a few sample tests. When a program has a math bug (such as a number overflowing its storage limit or a missing balance check), **ProofGate** finds the exact failing input, rewrites the broken line automatically, and re-proves that the fix works for every possible input.

**Who this is for:** Anyone evaluating or using mathematically verified software—founders, investors, auditors, product managers, and engineers. No prior background in formal math or systems programming is required to read the Academy guides or inspect the live web pages.

**Where to start right now:**
1. Run `proofgate serve` from this folder to start the local web server on `http://127.0.0.1:8765`.
2. Open [`http://127.0.0.1:8765/academy`](http://127.0.0.1:8765/academy) for the plain-English starting hub.
3. For offline sharing and presentations, open the printable PDFs in the [`exports/`](exports/) folder.

---

## Live Web Pages & Printable PDF Exports

Start the unified local server with `proofgate serve` (or `python rattle_lab.py serve`) and open any page below in your browser:

| Route | Live Local URL | Plain-English Description |
|---|---|---|
| `/academy` | `http://127.0.0.1:8765/academy` | Plain-English Academy hub—start here with zero technical background. |
| `/academy/whitepaper` | `http://127.0.0.1:8765/academy/whitepaper` | Complete plain-English whitepaper explaining why math-checked software works. |
| `/academy/solution` | `http://127.0.0.1:8765/academy/solution` | Plain-English architecture guide showing how all 10 ProofGate modules fit together. |
| `/academy/slides` | `http://127.0.0.1:8765/academy/slides` | Visual presentation slide deck covering the problem, proofs, and live benchmarks. |
| `/academy/pitch` | `http://127.0.0.1:8765/academy/pitch` | 12-slide investor pitch deck with 2025–2026 market data and product traction. |
| `/platform` | `http://127.0.0.1:8765/platform` | Unified ProofGate web control panel for running live proofs, repairs, and crash tests. |
| `/launch` | `http://127.0.0.1:8765/launch` | Public product launch page and interactive feature overview. |

**Offline PDFs & Research Reports:**
- [`exports/`](exports/) — Printable, presentation-ready PDF exports of the Academy whitepaper, solution guide, slide deck, and investor pitch deck.
- [`docs/SOTA_RESEARCH_AND_STARTUPS.md`](docs/SOTA_RESEARCH_AND_STARTUPS.md) — Plain-English 2025–2026 research and startup market report (includes a 5-point plain-English glossary at the top).

---

## Why This Project Exists

Computers store numbers in fixed-size 64-bit memory slots. If a calculation exceeds the storage limit, the number silently wraps around to a wrong value. Sample tests only check a handful of numbers, so rare overflows, missing balance checks, and timing leaks slip into production.

AI coding tools increase this risk. They write code far faster than humans can inspect it, and when a check fails, they often insert shortcuts like `# type: ignore` or `assert True` instead of fixing the bug.

This workspace solves the problem with exact math:

1. **State clear rules:** Write what a function requires on entry and what it promises on exit.
2. **Check every input:** Use the **Z3** automated algebra checker to verify all possible 64-bit inputs at once instead of guessing with a few examples.
3. **Test the rules themselves:** Inject deliberate bugs into the code to confirm that weak rules get rejected.
4. **Repair broken code automatically:** Feed exact failing inputs from **Z3** into an auto-fix loop that rewrites the broken line and re-proves it.

---

## Verified Numbers in This Workspace

- **10/10 verified product suites:** All ten ProofGate modules pass automated checks with zero failures.
- **11/11 functions proved across 5 languages:** Exact proofs verified in **Python, TypeScript, Rust, Go, and Solidity**.
- **50,000 simulated crash events:** Multi-server agreement rules tested across 50,000 repeatable crash and network-fault events.
- **0.014 ms repeat lookups:** Exact file-checksum proof cache returns verified results in 0.014 milliseconds for unchanged functions.

---

## Quick Start Commands

Run any command below from the root of this repository:

- `proofgate test-all` — Runs all 10 verified ProofGate product suites from start to finish.
- `proofgate autopilot` — Checks proposed code changes in Python, TypeScript, and Rust, and automatically repairs failing functions.
- `proofgate diff-gate` — Checks only the lines modified in your current Git changes.
- `proofgate attest` — Creates and tamper-checks a signed file receipt for a software release.
- `proofgate agent-guard` — Checks AI tool actions against strict mathematical safety rules and logs every decision.
- `proofgate consensus` — Proves multi-server agreement rules in **Z3** and runs 50,000 simulated crash events.
- `proofgate serve` — Starts the unified web control panel and Academy pages at `http://127.0.0.1:8765/platform`.
- `proofgate cloud-serve` — Starts the fast proof cache server at `http://127.0.0.1:8770`.
- `python rattle_lab.py verify-all` — Runs the core Rattle Lab verification suite across all lab phases.
- `python rattle_lab.py serve` — Starts the interactive Rattle Lab browser workbench at `http://127.0.0.1:8765`.

---

## What Is Inside This Repository

| Area | Plain-English Purpose |
|---|---|
| **Pre-Proved Rattle Modules** | Three real **Rattle** modules—a fixed-size ring queue, a binary message codec, and a double-entry escrow ledger—paired with exact rule checks and bug-injection tests. |
| **Shortcut and Rule Scanner** | Blocks common AI cheat patterns (`# type: ignore`, `@ts-ignore`, `as any`, `assert True`, `unsafe {`, `proved = False`) before human review. |
| **Z3 Math Checker & Loop Prover** | Translates functions and loops into exact 64-bit math equations and verifies every possible input against overflow, underflow, division by zero, and exit promises. |
| **Compiled Program Backend & Optimizer** | Translates verified Rattle functions into compiled machine programs, optimizes them, proves the optimized program matches the original, and checks for secret-dependent timing leaks. |
| **Auto-Fix Loop** | Takes exact failing inputs from **Z3**, rewrites broken formulas or adds missing entry checks, and re-proves the repaired code automatically. |
| **AI Action Firewall** | Checks live AI agent tool calls against mathematical safety policies and writes a tamper-evident audit chain. |
| **Multi-Server Crash Simulator** | Proves agreement rules across multiple servers in **Z3** and simulates 50,000 repeatable crash and packet-loss events. |
| **Fast Proof Cache Server** | Stores proved results by exact file checksum so unchanged functions verify in 0.014 ms. |
| **Signed Release Receipts** | Produces tamper-evident signed file receipts linking source files, proofs, and build outputs for auditors. |
| **Live Browser Workbench & Academy** | Interactive local web interface (`/platform`, `/launch`, `/academy`, `/academy/whitepaper`, `/academy/solution`, `/academy/slides`, `/academy/pitch`) for running audits, math proofs, automatic repairs, crash simulations, and reading plain-English guides. |
| **Printable PDF Exports (`exports/`)** | Presentation-ready PDF exports of the whitepaper, solution guide, slide deck, and investor pitch deck. |
| **Linux Verification Container** | Docker setup for running the upstream **Rattle** checker cleanly on Linux. |
| **Launch & Market Docs** | Public repository guide, 12-slide investor pitch deck, interactive product web page, and 2025–2026 research and startup report (`docs/SOTA_RESEARCH_AND_STARTUPS.md`). |
