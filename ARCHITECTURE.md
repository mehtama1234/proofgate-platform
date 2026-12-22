# ARCHITECTURE.md — ProofGate (`rattle-lab`) System Design

This document explains how ProofGate works end to end, why it is built the way it is, and where each design pattern lives in the codebase.

---

## 1. Before You Read — 5 Plain Facts

1. **ProofGate checks code with math before it runs.** Instead of testing 10 or 100 sample inputs, it translates rules and code into algebra equations and asks a solver (Z3) whether *any* input can break the rule.
2. **When a rule fails, ProofGate shows the exact breaking numbers and fixes the code.** It returns a concrete failing input (for example, a 64-bit number that wraps around to zero), rewrites the function to stop that failure, and runs the math check a second time to confirm the fix holds.
3. **One shared math engine checks five programming languages.** TypeScript, Python, Rust, Go, and Solidity are each parsed into the same internal equations, using each language's exact number width (53-bit, 64-bit, or 256-bit).
4. **Every run leaves a signed, tamper-evident receipt.** Each verification result is hashed with `SHA-256` (a unique fingerprint of the exact bytes) and stored in an append-only ledger so auditors can verify later that nothing was edited.
5. **Everything works locally with zero cloud accounts, and upgrades by setting environment variables.** By default, the server runs on local SQLite, in-memory rate limits, and local signing keys. Setting `DATABASE_URL`, `REDIS_URL`, `STRIPE_SECRET_KEY`, `GITHUB_CLIENT_ID`, or `AWS_KMS_KEY_ID` switches each adapter to production mode without changing application code.

---

## 2. High-Level System Architecture & Data Flow

ProofGate accepts code and actions from three entry points (Web UI, GitHub Webhooks, and AI Agents over MCP), routes them through a shared verification and auto-repair pipeline, and persists signed receipts for engineers and auditors.

```text
+-----------------------+   +-----------------------+   +-----------------------+
|   Web UI & Control    |   |  GitHub App Webhook   |   |  MCP Server (stdio)   |
|  playground/server.py |   |  products/github-bot  |   | products/proofgate-mcp|
|  launch/proofgate-    |   |  HMAC-SHA256 verified |   | 6 JSON-RPC 2.0 tools  |
|  suite/platform.html  |   |  pull_request events  |   | for AI coding agents  |
+-----------+-----------+   +-----------+-----------+   +-----------+-----------+
            |                           |                           |
            +---------------------------+---------------------------+
                                        |
                                        v
+-------------------------------------------------------------------------------+
|                       VERIFICATION ENGINE (Fail-Closed)                       |
|                                                                               |
|  1. Shortcut Scanner (blocks # type: ignore, @ts-ignore, as any, unsafe {)    |
|  2. Language Adapters (TS 53-bit, Python 64-bit, Rust 64-bit, Go u64, Sol u256)|
|  3. Z3 Solver (checks all possible inputs; returns UNSAT=proved or SAT=bug)   |
|  4. Proof Cloud SHA-256 Cache (returns identical prior proofs in ~0.014 ms)   |
+---------------------------------------+---------------------------------------+
                                        |
                    +-------------------+-------------------+
                    | BUG FOUND (SAT)                       | PROVED (UNSAT)
                    v                                       |
+---------------------------------------+                   |
|        AUTO-REPAIR LOOP (CEGIS)       |                   |
|                                       |                   |
|  1. Read exact failing numbers        |                   |
|  2. Strip bypass shortcuts            |                   |
|  3. Insert missing guard or safe math |                   |
|  4. Re-run Z3 until UNSAT (0 bugs)    |                   |
|  5. Emit diff + 10-sec human rule     |                   |
|     sheet (HUMAN_SIGNOFF.md)          |                   |
+-------------------+-------------------+                   |
                    |                                       |
                    +-------------------+-------------------+
                                        |
                                        v
+-------------------------------------------------------------------------------+
|                     STORAGE, LEDGER & SIGNED RECEIPTS                         |
|                                                                               |
|  - SQLite WAL locally (`playground/proofgate_platform.db`) / Postgres in cloud|
|  - Hash-chained AgentGuard audit log (`products/agent-guard/agent_guard.py`)  |
|  - Shareable permalink (`GET /proof/<id>`)                                    |
|  - SOC 2 CC8.1 / ISO 27001 A.8.28 JSON export (`GET /api/proofs/<id>/export`) |
|  - KMS / HMAC-SHA256 envelope & DSSE/in-toto release attestation              |
+-------------------------------------------------------------------------------+
```

---

## 3. Core System Design Decisions & Trade-Offs

### 3.1 One Shared Algebra Solver Across 5 Languages
- **Decision:** Translate TypeScript, Python, Rust, Go, and Solidity functions into one shared Z3 solver model instead of building five separate verification engines.
- **How it works:** Each language adapter parses function signatures, rules (`@requires` / `@ensures`), and arithmetic into Z3 bit-vectors matching that language's exact number width (`53-bit` safe integers for TypeScript, `64-bit` for Python/Rust/Go, `256-bit` for Solidity).
- **Trade-off:** We intentionally focus on high-impact arithmetic, bounds, balance, and policy rules rather than full whole-program verification of arbitrary third-party libraries. In exchange, teams get one consistent verifier that finishes in milliseconds across their entire polyglot repository.

### 3.2 SHA-256 Content-Addressed Caching (`0.014 ms` Repeats)
- **Decision:** Hash the tuple `(engine, sorted_options, source_code)` with `SHA-256` and store verified results under that hash in `products/proof-cloud/cloud_server.py`.
- **Why:** In continuous integration, most files in a pull request do not change between commits. Re-running the solver on unchanged code wastes CPU time.
- **Trade-off:** The cache assumes pure, deterministic verification (same engine + same options + same code always yields the same verdict). That holds for Z3 proofs, allowing repeat lookups to complete in `~0.014 ms` while keeping the cache key immune to file-path or timestamp noise.

### 3.3 SQLite WAL Locally + PostgreSQL / Redis in Cloud
- **Decision:** Store organizations, hashed API keys, and proof runs in SQLite with Write-Ahead Logging (`PRAGMA journal_mode=WAL`) by default, and switch to PostgreSQL (`DATABASE_URL`) and Redis (`REDIS_URL`) when deployed to cloud infrastructure.
- **Why:** Developers and evaluators can clone the repository and run the full stack with zero external database setup, while production deployments still get multi-instance persistence and shared rate limiting.
- **Trade-off:** Local in-memory sliding-window rate limits (`playground/store.py`) reset on process restart and apply per process. Cloud deployments set `REDIS_URL` for shared cross-replica quotas.

### 3.4 Subprocess Isolation with Stripped Secrets
- **Decision:** Run external verifier commands through `run_isolated_subprocess()` in `playground/enterprise_adapters.py`, which builds a minimal allow-listed environment (`PATH`, `PATHEXT`, `SYSTEMROOT`, `TEMP`, `TMP`, `HOME`, `USERPROFILE`, `PYTHONPATH`), enforces a hard timeout (default `15s`), and caps captured output (`65,536` bytes).
- **Why:** Untrusted repository code or compiler plugins must never read `STRIPE_SECRET_KEY`, `AWS_KMS_KEY_ID`, `GITHUB_WEBHOOK_SECRET`, or database credentials from process environment variables, and must never hang a worker thread.
- **Trade-off:** Verifier subprocesses cannot rely on arbitrary custom environment variables unless explicitly passed. This is deliberate to prevent accidental secret leakage.

### 3.5 Fail-Closed Shortcut Rejection
- **Decision:** Reject pull requests and sandbox submissions automatically whenever bypass shortcuts appear (`# type: ignore`, `# noqa`, `assert True`, `@ts-ignore`, `as any`, `unsafe {`, `proved = False`, `#[allow(arithmetic_overflow)]`), even if tests pass.
- **Why:** AI coding tools frequently silence compiler or linter errors to make a build pass quickly. If a gate only checks whether tests exit with code `0`, silent bypasses slip into production.
- **Trade-off:** Teams must explicitly remove or justify bypass markers rather than leaving them in checked files. ProofGate strips these shortcuts automatically during the auto-repair phase before re-verifying.

### 3.6 10-Second Human Rule-Sheet Sign-Off
- **Decision:** Pair every automated code repair with a short plain-English rule sheet (`HUMAN_SIGNOFF.md`) listing what the function assumes before running, what it guarantees after running, and what changed.
- **Why:** A math proof only guarantees that the code matches its written rule. If the rule itself is wrong (for example, allowing a negative transfer), the math check will happily prove the wrong behavior.
- **Trade-off:** Humans do not need to read proof scripts or solver output; they spend 10 seconds confirming the plain-English rules match business intent before merging.

---

## 4. Six Core Design Patterns Used Across the Codebase

| # | Pattern | What It Does | Exact File Paths |
| :--- | :--- | :--- | :--- |
| 1 | **Adapter** | Translates five programming languages into one shared Z3 solver interface, and swaps local fallbacks (SQLite, in-memory limits, local HMAC) for cloud services (Postgres, Redis, Stripe, OAuth/OIDC, AWS KMS) via env vars. | `playground/enterprise_adapters.py`, `products/proofgate/ts_cegis.py`, `products/proofgate/rust_cegis.py`, `products/proofgate/go_cegis.py`, `products/proofgate/solidity_cegis.py`, `products/cegis-copilot/cegis_copilot.py` |
| 2 | **Content-Addressed Cache** | Computes `SHA-256(engine + sorted_options + source_code)` as the lookup key so identical proof requests return immediately (`~0.014 ms`) and report exact time saved. | `products/proof-cloud/cloud_server.py` (`ProofCache`) |
| 3 | **Append-Only Audit Ledger** | Records every verification verdict, PR decision, and AI agent tool call sequentially with `SHA-256` digests (and previous-hash chaining in AgentGuard) so post-hoc edits are immediately detectable. | `products/agent-guard/agent_guard.py` (`HashChainedFirewall`), `playground/store.py` (`proof_runs` table), `products/github-bot/github_bot.py` (`AuditDB`) |
| 4 | **Fail-Closed Gate** | Blocks merges and API verdicts by default on any detected shortcut bypass, missing contract, invalid webhook signature, or solver counterexample; only passes when every check proves clean. | `products/proofgate/proofgate.py`, `products/proofgate/diff_gate.py`, `playground/server.py` (`run_sandbox_verify`) |
| 5 | **Two-Phase Human Sign-Off** | Separates machine proof and repair (Phase 1) from human intent approval (Phase 2) by emitting a unified patch alongside a plain-English rule sheet (`HUMAN_SIGNOFF.md`) and HTML compliance receipt. | `products/proofgate/pr_autopilot.py`, `products/cegis-copilot/cegis_copilot.py`, `demo-fintech-app/HUMAN_SIGNOFF.md` |
| 6 | **Deterministic Seed Replay** | Runs 500 seeded chaos simulations (50,000 network partition, drop, and crash events) and captures the exact random seed and `SHA-256` trace digest so any distributed failure replays identically on demand. | `products/consensus-guard/consensus_guard.py` |

---

## 5. Security, Multi-Tenancy & Compliance Architecture

### 5.1 Compliance Mapping (`SOC 2 CC8.1` & `ISO 27001 A.8.28`)
- Every proof run stored in `playground/store.py` can be exported via `GET /api/proofs/<id>/export` as a structured JSON document (`schema: proofgate.soc2_audit_bundle.v1`).
- Each bundle maps directly to **`SOC2-CC8.1 Change Management`** and **`ISO27001-A.8.28 Secure Coding`**, embeds the input code, failing counterexample, repaired code, checks run, UTC timestamp, `sha256_receipt`, and a canonical `bundle_sha256` digest over the full JSON object.
- Release builds also support multi-subject **in-toto v1 / DSSE** attestations via `products/proofgate/attestation.py`, with built-in tamper detection tests.

### 5.2 Webhook Authentication (`HMAC-SHA256`)
- **GitHub Webhooks (`products/github-bot/github_bot.py`):** Every incoming `POST` is verified against `X-Hub-Signature-256` using `HMAC-SHA256` and constant-time comparison (`hmac.compare_digest`). Forged or missing signatures return HTTP `401`.
- **Stripe Billing Webhooks (`playground/enterprise_adapters.py`):** Every `POST /api/billing/webhook` verifies the `Stripe-Signature` header (`t=<timestamp>,v1=<hex>`) using `HMAC-SHA256` and constant-time comparison before upgrading any organization's plan or rate limit.

### 5.3 Multi-Tenancy, Hashed API Keys & Rate Limiting
- **Organization Isolation (`playground/store.py`):** Proof runs and API keys are scoped by `org_id` in the `organizations`, `api_keys`, and `proof_runs` tables (with `PRAGMA foreign_keys=ON`).
- **One-Time Key Display:** When `POST /api/orgs/keys` issues a `pg_live_...` key, the raw key is returned once in the creation response. Only its `SHA-256` hash (`key_hash`) and a short display prefix (`key_prefix`) are persisted.
- **Tiered Rate Limits:** Plans enforce per-minute sliding-window quotas (`free`: `60/min`, `team`: `180/min`, `enterprise`: `600/min`), inspectable via `GET /api/orgs/usage`.

### 5.4 Cryptographic Receipt Envelopes & KMS Signing
- `sign_receipt_envelope()` in `playground/enterprise_adapters.py` signs the canonical string `proofgate.receipt.v1|<proof_id>|<receipt_sha256>|<signed_at_utc>`.
- Signing automatically selects the highest-assurance configured backend:
  1. **AWS KMS Envelope (`aws_kms_hmac_envelope`)** when `AWS_KMS_KEY_ID` is set.
  2. **Environment Secret (`hmac_sha256_env_secret`)** when `PROOFGATE_SIGNING_SECRET` is set.
  3. **Local Ephemeral Fallback (`local_fallback_hmac`)** for zero-config local development.
- `GET /api/enterprise/status` exposes boolean readiness and active provider names for all enterprise integrations without ever returning secret values.
