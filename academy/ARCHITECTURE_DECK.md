# ProofGate — System Architecture & Design Decisions (14-Slide Reference & Speaker Notes)

Companion plain-English speaker notes and engineering reference for [`architecture_deck.html`](./architecture_deck.html).

- **Presentation Controls:** `←` / `→` or `Space` to move between slides, `G` for the 14-slide overview grid, `D` for warm dark-stage mode, `F` for fullscreen, `P` to print or export a landscape 13.333 in × 7.5 in PDF, and the bottom timer pill to track talk duration.
- **Writing Standard:** Every mechanism, data structure, security boundary, and engineering trade-off is stated in direct, concrete everyday words with no assumed background knowledge.

---

## Slide 01 / 14 — Cover: ProofGate System Architecture & Design Decisions
- **Core Message:** ProofGate reads source code across five languages, verifies mathematical rules across every possible input, repairs failing lines automatically, and seals tamper-evident audit receipts.
- **Key Numbers on Slide:**
  - `5 → 1`: Five programming languages feed one shared math engine.
  - `0.014 ms`: Cached repeat lookup time for unchanged code.
  - `10 / 10`: Automated check stages pass in `20` seconds via `proofgate test-all`.
- **Speaker Note:** Open by framing this deck as an honest engineering walkthrough. Anyone in the room—executive, auditor, or systems engineer—will see exactly how bytes enter the platform, how proofs run safely, and why each storage and security choice was made.

---

## Slide 02 / 14 — Zero-Tech Primer: 6 Technical Building Blocks in Everyday Words
- **Core Message:** Every architecture diagram in the remaining twelve slides is built from six concrete parts:
  1. **Source Text:** The plain written file of instructions a human or AI writes (for example, a Python or TypeScript payment function).
  2. **Code Tree:** A structured outline built from source text separating function names, inputs, math operations, comparisons, and return values.
  3. **Algebra Checker:** A mathematical solver (`Z3`) that checks an equation across every possible 64-bit number at once rather than testing a few examples.
  4. **Isolated Worker:** A separate, short-lived operating-system process with stripped secret keys, a 15-second clock limit, and strict memory caps.
  5. **File Fingerprint:** A 64-character `SHA-256` hash computed from the exact bytes of a file; editing one character changes the entire fingerprint.
  6. **Append-Only Log:** A permanent database ledger where new verification records can only be added at the end and never silently altered or deleted.
- **Speaker Note:** Spend 45 seconds here so non-technical stakeholders never feel lost when later slides mention `SHA-256`, `Z3`, or subprocess isolation.

---

## Slide 03 / 14 — End-to-End System Map
- **Core Message:** Four entry channels (`Web Sandbox`, `GitHub Pull Request`, `AI Coding Agent`, and `CLI`) all converge into one single `Gateway & Auth` layer (`playground/server.py`) and one `Math Proof Gate`.
- **Flow:**
  1. Caller sends source code and a rule through any of the four entry points.
  2. `Gateway & Auth` checks the hashed API key, enforces the per-minute rate limit, and checks the `SHA-256` content cache.
  3. `Math Proof Gate` spawns an isolated worker, rejects bypass comments, converts code to algebra, and proves the rule across all `2^64` inputs.
  4. If `BLOCKED`, the exact failing numbers feed the `Auto-Repair Loop`, which patches the broken line and sends it back into the `Math Proof Gate`.
  5. If `PROVED`, the result is written to the `Audit Ledger` (`playground/store.py`) and returned with a signed `SHA-256` receipt.
- **Speaker Note:** Emphasize that no channel has a backdoor. An AI coding agent using the MCP server faces the exact same math gate as a human opening a GitHub Pull Request.

---

## Slide 04 / 14 — Multi-Language Architecture (5 Readers Into 1 Shared Math Core)
- **Core Message:** ProofGate supports `Python`, `TypeScript`, `Rust`, `Go`, and `Solidity` without building five separate verification engines.
- **How It Works:**
  - Five small language readers (adapters) parse each language's syntax and numeric rules (`u64`/`i64`, `uint256`, `IEEE-754` safe integers, Python integer bounds) into one unified intermediate math format (`requires` assumptions + `ensures` guarantees).
  - One shared `Z3` engine (`tools/rattle_smt.py`) checks those equations and produces one uniform output (`PROVED`/`BLOCKED`, exact failing input, `SHA-256` receipt).
- **Why This Matters:** Lower maintenance cost when adding a sixth language, one single math engine for security teams to audit, and identical audit receipts across mixed-language companies.

---

## Slide 05 / 14 — Inside the Automatic Repair Loop
- **Core Message:** Counterexample-Guided Inductive Synthesis (`CEGIS`) uses exact breaking numbers to repair code deterministically.
- **Four-Step Cycle (`tools/rattle_cegis.py`):**
  1. **Check Code:** Convert the function and business rule into 64-bit math equations.
  2. **Find Exact Failing Numbers:** `Z3` returns concrete values that violate the rule (for example, `balance = 18446744073709551615`, `fee = 10`, where `balance + fee` wraps to `9`).
  3. **Edit Broken Line:** Rewrite `(balance + fee) <= limit` to `fee <= (limit - balance)`.
  4. **Re-Check Until Proved:** Run `Z3` again to confirm zero failing inputs exist across all 18.4 quintillion 64-bit numbers.
- **Measured Result:** `11 / 11` benchmark functions verified in `1.03 s` total, with a strict retry cap so unfixable rules return `BLOCKED` cleanly.

---

## Slide 06 / 14 — Data Structures & Speed (Content-Addressed Caching)
- **Core Message:** Content-addressed caching cuts repeat verification from `1.03 s` (cold 11-function suite) down to `0.014 ms` (`73,500×` faster).
- **Cache Key Formula:**
  `cache_key = sha256(language + canonical_rule_text + source_file_bytes + solver_version)`
- **Why It Never Goes Stale:**
  - Changing one character in the source file or rule produces a new `SHA-256` key and forces a fresh `Z3` proof.
  - Upgrading the solver changes `solver_version` and invalidates old cached results automatically.
  - In a 50-file pull request, only the 1 or 2 modified files pay cold solver latency; the other 48 return in `0.014 ms` each.

---

## Slide 07 / 14 — System Design Decision 1: Subprocess Isolation & Fail-Closed Guards
- **Core Message:** Every piece of user-submitted code is treated as untrusted input and blocked by default on any error, timeout, or bypass attempt.
- **Subprocess Isolation:**
  - Environment secrets (database URLs, webhook keys, signing tokens) are stripped before starting the worker process.
  - Hard `15 s` wall-clock timeout terminates stalled solver processes and returns `BLOCKED`.
  - Strict byte caps on uploaded source files and worker output prevent memory or disk exhaustion.
- **Fail-Closed Pre-Flight Scanner (`tools/rattle_audit.py`):**
  - Scans and rejects shortcut directives (`# type: ignore`, `# noqa`, `unsafe { ... }`, `unchecked { ... }`) before the math solver even runs.
  - Any parser error or timeout defaults to `BLOCKED`, never silently skipped.

---

## Slide 08 / 14 — System Design Decision 2: Dual Storage & Zero-Config Boot
- **Core Message:** One codebase boots in 10 seconds locally on `SQLite WAL` with zero setup and scales to `PostgreSQL + Redis` in cloud production by setting `DATABASE_URL` and `REDIS_URL`.
- **Exact Table Schemas (`playground/store.py` & `playground/enterprise_adapters.py`):**
  - `organizations`: `id`, `name`, `plan` (`free` / `team` / `enterprise`), `created_at`.
  - `api_keys`: `key_hash` (`SHA-256` primary key—plain tokens are never stored), `key_prefix`, `org_id`, `label`, `rate_limit_per_min` (`60` / `180` / `600`), `created_at`, `last_used_at`.
  - `proof_runs`: `id`, `org_id`, `language`, `rule`, `code`, `status`, `plain_summary`, `failing_example_json`, `repaired_code`, `receipt_sha256`, `elapsed_ms`, `checks_json`, `created_at`.

---

## Slide 09 / 14 — Security, Auth & Tamper-Evident Receipts
- **Core Message:** Every API call and GitHub webhook follows a four-stage security sequence before producing an auditor-ready compliance bundle:
  1. **Signed Webhook Check:** Verifies GitHub payloads with constant-time `HMAC-SHA256` (`hmac.compare_digest`).
  2. **Hashed API Key Lookup:** Hashes the caller's token with `SHA-256` and looks up `key_hash` to resolve organization and tier.
  3. **Sliding-Window Rate Limit:** Enforces `60`, `180`, or `600` requests per minute (in-memory locally, Redis in cloud) and returns `HTTP 429` if exceeded.
  4. **Signed SOC 2 CC8.1 / ISO 27001 Bundle:** Seals the code hash, rule, verdict, and UTC timestamp into a `SHA-256` receipt and shareable `/r/<id>` record.

---

## Slide 10 / 14 — Machine-Code Timing Architecture
- **Core Message:** Compilers can turn safe source code into compiled machine instructions that exit early on mismatched secret bytes, leaking encryption keys through clock time.
- **Two-Layer Verification (`tools/rattle_consttime.py` & `products/binary-auditor/`):**
  1. **Static Binary Inspection:** Disassembles compiled `x86-64` ELF instructions and verifies zero secret-dependent jumps (`je`/`jne`) or secret-indexed memory lookups.
  2. **Empirical Timing Harness:** Executes `5,000` measured runs in `117 ms` across secret vs. fixed inputs to verify zero timing drift and `0` secret-dependent branches.

---

## Slide 11 / 14 — Multi-Computer Voting & Crash Replay Architecture
- **Core Message:** Distributed systems running across five servers must never elect two conflicting leaders during a network split or sudden power loss.
- **Two-Layer Verification (`products/consensus-guard/`):**
  1. **3-of-5 Quorum Overlap Math:** Proves with `Z3` that any two 3-server majorities out of 5 share at least 1 server, and no server can vote twice in the same election term.
  2. **50,000-Event Deterministic Crash Replay:** Simulates dropped packets, delayed messages, and sudden restarts in `257 ms` using one saved random seed—recording `0` split-leader states and allowing instant local replay of any failure.

---

## Slide 12 / 14 — 6 Core Design Patterns Across the Codebase
- **Core Message:** Six explicit software patterns keep the repository small, auditable, and predictable:
  1. **Adapter Pattern** (`products/proofgate/`, `playground/enterprise_adapters.py`): Unifies 5 programming languages and 2 storage backends behind single internal interfaces.
  2. **Content-Addressed Cache** (`tools/rattle_smt.py`): Keys cached proofs by `SHA-256` of code + rule + solver version (`0.014 ms` repeat lookups).
  3. **Append-Only Audit Ledger** (`playground/store.py`): Stores immutable proof runs and tamper-evident `SHA-256` receipts.
  4. **Fail-Closed Gate** (`playground/server.py`, `tools/rattle_audit.py`): Blocks on timeouts (`15 s`), errors, or bypass comments (`# type: ignore`).
  5. **Two-Phase Human Sign-Off** (`products/github-bot/`, `demo-fintech-app/HUMAN_SIGNOFF.md`): Separates automated math verification from human merge sign-off on high-risk changes.
  6. **Deterministic Seed Replay** (`products/consensus-guard/`): Replays 50,000 simulated cluster faults identically from one integer seed.

---

## Slide 13 / 14 — Agent-Ready Repository & Tooling Structure
- **Core Message:** The repository is structured so both human engineers and AI coding agents can navigate, test, and verify edits without guesswork.
- **Key Components:**
  - `AGENTS.md` and `ARCHITECTURE.md`: Exact entry points, safety rules, module boundaries, and test commands.
  - `proofgate test-all`: Runs all `10 / 10` verification stages (syntax, 5-language proofs, auto-repair, constant-time binary audit, 50,000-event crash replay, API tests, receipt checks) in `20 s`.
  - **6-Tool MCP Server (`products/proofgate-mcp/`):** Exposes `verify_code`, `repair_code`, `audit_binary`, `check_consensus`, `get_receipt`, and `scan_guards` directly to AI coding agents.

---

## Slide 14 / 14 — Production Deployment Topology & Engineering Trade-Offs
- **Core Message:** One container image deploys cleanly to three production targets while documenting our intentional engineering boundaries honestly.
- **Deployment Targets:**
  - `docker-compose.prod.yml`: Self-hosted container + PostgreSQL 16 + Redis 7 inside a private VPC.
  - `render.yaml`: One-click managed web service with HTTPS and managed PostgreSQL.
  - `fly.toml`: Edge micro-VMs with `/healthz` checks and horizontal scaling.
- **Intentional Trade-Offs:**
  - Hard `15 s` solver ceiling prefers fast, predictable `BLOCKED` verdicts over stalled CI builds.
  - Focuses on bounded arithmetic, access control, timing, and quorum rules that cause real outages rather than unbounded general-purpose theorem proving.
  - Defaults to `SQLite WAL` for 10-second local onboarding with `DATABASE_URL` switching directly to PostgreSQL in cloud production.
- **Live Links:** `/launch`, `/platform`, `/academy/whitepaper`, and `https://github.com/mehtama1234/proofgate-platform`.
