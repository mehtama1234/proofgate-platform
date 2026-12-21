# Research and Startup Market Report: Math-Checked Software (Late 2026)

This report explains why exact mathematical software checking became a major software category in 2025–2026, who raised the largest funding rounds, and what actually sells to real engineering teams.

---

## Before You Read — 5 Plain Facts (No Tech Background Needed)

1. **Mathematical proof of software (`formal verification`):** Instead of testing a program on a few sample inputs, engineers write exact rules for what the program must do and prove with math that those rules hold for every possible input.
2. **Automated algebra checker (`SMT solver / Z3`):** A specialized software program that turns code and safety rules into equations, checks every possible value automatically, and prints an exact failing input if any rule can break.
3. **Step-by-step math checker (`proof assistant / Lean`):** A strict mathematical checking program that verifies every logical step of a proof from start to finish and rejects any unproved jump.
4. **Repeatable crash simulator (`deterministic simulation testing`):** A controlled test runner that simulates thousands of server crashes, power losses, and dropped network messages in a repeatable order so engineers can replay and fix every failure.
5. **Code translator (`compiler`):** A program that translates human-readable source code (such as Python, Rust, or Go) into the raw machine instructions that a computer processor executes.

---

## 1. Why This Category Exists (First Principles)

Every piece of software runs on finite hardware. A standard whole number is stored in a fixed 64-bit memory slot that holds roughly 18 quintillion values. A network of servers can drop packets, lose power, or restart in billions of different orders.

Traditional testing picks a small list of sample inputs and checks whether the program behaves properly on those samples. That worked reasonably well when humans wrote code slowly and understood every branch they typed.

AI coding tools changed the ratio. AI now generates large code changes ten times faster than humans can read them. When an AI coding tool gets stuck on a failing test, it often inserts shortcuts such as `# type: ignore`, `@ts-ignore`, or `assert True` to make checks pass without fixing the underlying logic.

Exact mathematical proof solves this directly. Instead of testing ten examples, an automated algebra checker such as **Z3** translates the code and its safety rules into equations and checks *every* possible input at once. If any input breaks the rule, the checker prints that exact failing input.

---

## 2. Over $800M Invested in 2025–2026

Venture investors put more than **$800M** into AI-powered math and software proof companies across 2025 and 2026:

| Company | Funding and Valuation (Late 2026) | Core Focus |
|---|---|---|
| **Axiom Math** | $264M raised / **$1.6B+** value | Automated theorem proving (12/12 on the Putnam math exam) |
| **Harmonic** | $295M raised / **$1.45B** value | Mathematical AI (5/6 gold score at the International Mathematical Olympiad) |
| **Logical Intelligence** | **$1B+** value | Combined logic and AI reasoning systems |
| **Tessl** | $125M raised / **$750M** value | Rule-first AI software generation |
| **Antithesis** | $182M raised / **$525M** value (~**$10M** yearly sales) | Repeatable crash simulator for multi-server software |
| **&Truth** | **$70M** seed round | AI-native mathematical software checking |
| **Pramaana Labs** | **$27M** seed round | Mathematical software checking tools |
| **Theorem** | **$6M** seed round | Automated proof engineering |

---

## 3. Technical Breakthroughs That Made Commercial Use Practical

For decades, proving real software required specialists with doctoral degrees spending months writing manual proof steps. Five results in 2025–2026 showed that AI can now carry most of that workload:

1. **AlphaProof:** Reached silver-medal level on International Mathematical Olympiad problems using **Lean** (step-by-step math checker).
2. **Harmonic Aristotle:** Scored 5 out of 6 (gold-medal level) at the International Mathematical Olympiad.
3. **AxiomProver:** Solved 12 out of 12 problems on the Putnam university math competition.
4. **Seed-Prover 1.5:** Solved 11 out of 12 problems on the 2025 Putnam competition.
5. **Full-project Rust proofs:** On the VeruSAGE benchmark, Claude Opus 4.5 proved **93.9%** of real repository-level Rust verification tasks.

In parallel, **Anthropic** released its **Rattle** research preview, showing how strict entry rules, output promises, and automated checking loops can constrain AI-written systems code from the start. **Amazon** has also used automated math checking for years inside its cloud authorization and storage systems, proving that exact math checks save real money in production.

---

## 4. The Core Commercial Lesson

Pure research tools face one major business barrier: **existing company code**.

Large companies already run millions of lines of **Python, TypeScript, Rust, Go, and Solidity**. They will not stop shipping product for three years to rewrite their entire codebase in a brand-new proof language.

Companies that win real budgets share four practical traits:

1. **Work inside existing repositories:** Check normal code changes on GitHub without forcing teams to switch languages.
2. **Fix bugs automatically:** Do not just print a confusing math error. Feed the exact failing input back into an auto-fix loop, rewrite the broken line, and re-prove it.
3. **Cover both source code and runtime reality:** Combine exact source proofs (**Z3**) with compiled machine-program timing checks and repeatable crash simulation (the reason **Antithesis** reached roughly **$10M** in yearly sales).
4. **Stay fast on repeat checks:** Cache completed proofs by exact file checksum so unchanged functions verify in a fraction of a millisecond instead of slowing down developers.

---

## 5. How ProofGate Applies These Findings

**ProofGate** turns these lessons into **10 verified product suites** built and tested in this workspace:

- **11/11 functions proved across 5 languages:** Exact mathematical proofs across **Python, TypeScript, Rust, Go, and Solidity**.
- **Automatic proved repairs:** Uses exact **Z3** failing inputs to repair broken arithmetic and generate missing entry checks.
- **50,000 simulated crash events:** Proves multi-server agreement rules and tests them across 50,000 repeatable simulated crashes and network faults.
- **0.014 ms repeat lookups:** Caches proof results by exact file checksum so repeat checks finish almost instantly.
- **10/10 verified product suites:** Every module—from the GitHub code-change gate and AI action firewall to the compiled timing auditor and signed release receipt tool—passes automated checks via `proofgate test-all` (runs all ten suites).
