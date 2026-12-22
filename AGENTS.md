# AGENTS.md — Operating Manual for ProofGate (`rattle-lab`)

This file is the operating manual for any AI coding agent or human engineer working in `rattle-lab`. Read it before editing files, adding routes, or changing UI pages.

---

## 1. One-Command Workflows

Run all commands from the repository root (`rattle-lab/`).

| Goal | Command (POSIX / bash) | Command (Windows PowerShell) |
| :--- | :--- | :--- |
| Install editable CLI & package | `pip install -e .` | `pip install -e .` |
| Run all 10 end-to-end test suites | `proofgate test-all` | `proofgate test-all` |
| Start local full-stack server (port 8766) | `PORT=8766 python playground/server.py` | `$env:PORT=8766; python playground/server.py` |
| Run the 3-minute live demo | `python tools/run_live_demo.py` | `python tools/run_live_demo.py` |
| Run the MCP stdio JSON-RPC server | `python products/proofgate-mcp/proofgate_mcp_server.py` | `python products/proofgate-mcp/proofgate_mcp_server.py` |

Additional installed CLI commands (defined in `proofgate_cli.py`):
- `proofgate autopilot` — Run the 5-language PR verification and auto-repair pipeline on `demo-fintech-app`.
- `proofgate diff-gate` — Run the git-diff-aware verification gate or install a pre-commit hook.
- `proofgate attest` — Sign and tamper-test the in-toto v1 / DSSE release attestation bundle.
- `proofgate agent-guard` — Run the AI policy prover and 1,000-action hash-chained runtime firewall test.
- `proofgate consensus` — Run the distributed consensus proofs and 50,000-event deterministic chaos suite.
- `proofgate mcp-test` — Run the live stdio JSON-RPC 2.0 MCP client end-to-end test.
- `proofgate bot-serve` / `proofgate bot-test` — Run or test the GitHub App webhook server.
- `proofgate serve` — Start `playground/server.py` on the default port (`127.0.0.1:8765`).
- `proofgate cloud-serve` — Start `products/proof-cloud/cloud_server.py` on `127.0.0.1:8770`.

---

## 2. Repository Directory Map

Every top-level folder and its exact ownership:

| Path | What It Owns |
| :--- | :--- |
| `playground/` | Full-stack web server (`server.py`), SQLite WAL persistence and API key store (`store.py`), enterprise cloud/billing/SSO/KMS adapters (`enterprise_adapters.py`), and workbench UI (`index.html`). |
| `products/` | All runnable commercial product modules and the master 10-stage test runner (`verify_all_products.py`): `proofgate/` (PR gate, 5-language verifiers, autopilot, DSSE attestation), `cegis-copilot/` (Python auto-repair), `verified-kernels/` (pre-proved Python micro-kernels), `binary-auditor/` (constant-time SARIF auditor), `proof-cloud/` (SHA-256 cached proof server), `agent-guard/` (AI policy prover and runtime firewall), `proofgate-mcp/` (6-tool MCP JSON-RPC server), `consensus-guard/` (distributed consensus proofs + deterministic chaos engine), and `github-bot/` (HMAC-verified GitHub webhook bot). |
| `academy/` | Editorial web pages (`index.html`, `whitepaper.html`, `slides.html`, `pitch.html`, `solution.html`), source Markdown (`WHITEPAPER.md`, `SOLUTION_BLUEPRINT.md`, `SPEAKER_NOTES.md`), and self-hosted fonts/assets (`assets/`). |
| `launch/` | Public landing page and unified control plane under `launch/proofgate-suite/` (`landing.html`, `platform.html`, `action.yml`, `PITCH_DECK.md`, `RELEASE_README.md`). |
| `demo-fintech-app/` | Five-language sample repository (`src/settlement.ts`, `services/risk_engine.py`, `crates/vault.rs`, `pkg/treasury.go`, `contracts/EscrowVault.sol`) plus generated repair outputs (`repaired/`, `pr_autofix.patch`, `HUMAN_SIGNOFF.md`, `COMPLIANCE_REPORT.html`, `pr_verdict_receipt.json`, `attestation/`). |
| `verified-codec/` | Wire-frame encoder/decoder with Adler-32 checksum verification (`verify_codec_twin.py`, `specs/`, `src/`, `proofs/`, `standalone-proof/`). |
| `verified-escrow/` | Formally verified escrow state-machine contract (`specs/`, `src/`, `proofs/`, `standalone-proof/`). |
| `verified-ringbuf/` | Formally verified ring-buffer implementation (`verify_twin.py`, `specs/`, `src/`, `proofs/`, `standalone-proof/`). |
| `tools/` | Core solver, compiler, and audit scripts (`rattle_audit.py`, `rattle_smt.py`, `rattle_vcgen.py`, `rattle_loop_vc.py`, `rattle_consttime.py`, `rattle_cegis.py`, `rattle_x86_backend.py`, `rattle_opt_elf.py`, `rattle_elf_runner.py`, `certify_lab.py`, `run_live_demo.py`, `verify_all.py`). |
| `docs/` | Deployment, investor, and market research reference documents (`GITHUB_APP_AND_DEPLOY_GUIDE.md`, `INVESTOR_DATA_ROOM.md`, `SOTA_RESEARCH_AND_STARTUPS.md`). |
| `exports/` | Pre-rendered PDF exports (`ProofGate_Investor_Pitch_14_Slides.pdf`, `ProofGate_Keynote_18_Slides.pdf`, `ProofGate_Solution_Blueprint.pdf`, `ProofGate_Whitepaper.pdf`). |
| `skill/` | Reusable agent skill definition (`SKILL.md`) for running proof-driven coding workflows. |
| `rattle/` | Embedded reference Rattle and AnTT language/compiler sources (`rattle/`, `antt/`, `x86-model/`, `skills/`). Do not modify unless explicitly updating upstream reference material. |
| `docker/` & `.github/` | Container build helpers (`docker/Dockerfile`, `docker/run-lab.ps1`), root deployment configs (`Dockerfile`, `docker-compose.prod.yml`, `fly.toml`, `render.yaml`), and CI workflows (`.github/workflows/`). |

Root entry points:
- `proofgate_cli.py` — Console script backing the `proofgate` command in `pyproject.toml`.
- `rattle_lab.py` — Shared lab helper module.

---

## 3. Non-Negotiable Frontend & Prose Guardrails

Every HTML page (`playground/index.html`, `launch/proofgate-suite/*.html`, `academy/*.html`) and every piece of user-facing documentation must follow these rules without exception:

1. **Coffee-and-Cream Palette Only (Sense-to-Silicon):**
   - Page background: `#f4ede1`
   - Surface / card background: `#fbf8f2`
   - Primary ink / text: `#211a16`
   - Accent / interactive highlight: `#9b4019`
   - Dark surface / code / dark mode: `#0f0b09`
2. **ZERO GREEN Anywhere:**
   - Never use green hues (no emerald, lime, mint, sage, teal-green, `#22c55e`, `#16a34a`, `#10b981`, `green`, or `rgb(0, 128, 0)`) in CSS, inline styles, SVG fills, badges, status dots, or charts.
   - Use `#9b4019` (terracotta), `#211a16` (espresso), or warm muted bronze/ink borders for verified and passing states.
3. **Self-Hosted Typography Only:**
   - Use only self-hosted `Fraunces` (display/headings), `Inter Tight` (UI/body), and `JetBrains Mono` (code/hashes/metrics) served from `academy/assets/`. Do not add external Google Fonts CDN links.
4. **Plain Everyday English:**
   - Write short, concrete sentences that any reader can understand on the first pass.
   - Do not use unexplained academic or math jargon. If a technical term is unavoidable (such as `SHA-256` or `HMAC`), explain what it does in plain words right next to it.
   - Do not use analogies, metaphors, or marketing clichés. State directly what the code checks, blocks, repairs, or records.
5. **Single-Line Desktop Topbars:**
   - Navigation bars on desktop viewports (`>= 1024px`) must stay on a single horizontal line with zero wrapped links or clipped buttons.
6. **390px Mobile Safety:**
   - Every page must render cleanly at `390px` viewport width with zero horizontal page scroll, readable font sizes, and stacked grids where multi-column desktop layouts do not fit.

---

## 4. Live API Contract Quick Reference

Served by `playground/server.py` (default `http://127.0.0.1:8765`, override with `PORT=8766`).

| Method & Route | Purpose | Request / Auth Notes |
| :--- | :--- | :--- |
| `GET /api/health` | Liveness and service health check. | Public. Also responds at `GET /health`. |
| `POST /api/sandbox/verify` | Verify Python or TypeScript code for bypass shortcuts, integer overflow, midpoint overflow, and negative balance underflow; returns repaired code and a `SHA-256` receipt. | JSON body: `{"code": "...", "language": "python"|"typescript", "rule": "..."}`. Optional `X-API-Key` header for org tracking and plan rate limits. |
| `GET /api/proofs` | List recent persisted proof runs from SQLite WAL (`proof_runs` table). | Query params: `?limit=25&org_id=<org_id>`. |
| `GET /proof/<id>` | Render a standalone shareable HTML receipt page for a proof run (`pg_...`). | Returns `200` if found, `404` if missing. |
| `GET /api/proofs/<id>/export` | Download a tamper-evident JSON audit bundle mapped to `SOC 2 CC8.1` and `ISO 27001 A.8.28`, signed with an enterprise envelope. | Returns `application/json` attachment `proofgate_audit_<id>.json`. |
| `POST /api/orgs/keys` | Create an organization (if new) and issue a new `pg_live_...` API key (raw key shown once; only its `SHA-256` hash is stored). | JSON body: `{"org_name": "...", "label": "...", "plan": "free"|"team"|"enterprise"}`. |
| `GET /api/orgs/usage` | Return proof counts, plan tier, and remaining 60-second rate-limit quota for the authenticated key. | Requires `X-API-Key` header (or `Authorization: Bearer <key>`). |
| `GET /api/enterprise/status` | Report readiness (`configured` vs `local_fallback`) for PostgreSQL, Redis, Stripe, OAuth/OIDC SSO, AWS KMS, GitHub App, and subprocess isolation. | Never returns raw secret values. |
| `POST /api/billing/checkout` | Create a live Stripe Checkout session (when `STRIPE_SECRET_KEY` is set) or a local `test_preview` checkout response. | JSON body: `{"org_name": "...", "plan": "team"|"enterprise"}`. |
| `POST /api/billing/webhook` | Receive Stripe webhook events (`checkout.session.completed`, etc.), verify `Stripe-Signature` via `HMAC-SHA256`, and upgrade the org plan/rate limit. | Rejects invalid or missing signatures with `401`. |
| `GET /api/auth/login` | Return a GitHub OAuth / OIDC SSO authorize URL when `GITHUB_CLIENT_ID` is configured, or structured setup instructions when running locally. | Public. |

---

## 5. Safe Editing & Verification Checklist

Complete every item before finishing a change or creating a commit:

- [ ] **No broken imports or routes:** Existing CLI commands in `proofgate_cli.py` and HTTP endpoints in `playground/server.py` still work with unchanged request/response keys.
- [ ] **All 10 test stages pass:** Run `proofgate test-all` and confirm `ALL 10 PRODUCT MVPS VERIFIED END-TO-END` with 0 failures.
- [ ] **No secrets committed:** Never commit `.env` files, API keys, private keys, or live webhook secrets. Only read secrets from environment variables.
- [ ] **Frontend guardrails verified (if HTML/CSS changed):** Confirm zero green colors, coffee-and-cream palette, self-hosted fonts only, single-line desktop topbar, and no horizontal overflow at `390px`.
- [ ] **Prose check (if docs/UI copy changed):** Plain everyday English, no unexplained jargon, no analogies, no clichés.
- [ ] **Formatting matches `.editorconfig`:** UTF-8, LF line endings, 4 spaces for Python, 2 spaces for HTML/CSS/JS/YAML/JSON, no trailing whitespace.
