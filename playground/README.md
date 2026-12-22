# Playground Server & API Index (`playground/`)

Full-stack Python HTTP server, persistent SQLite proof ledger, organization API key store, enterprise integration adapters, and local workbench UI.

---

## 1. Local Boot Command

Run from the repository root (`rattle-lab/`):

- **POSIX / bash:**
  ```bash
  PORT=8766 python playground/server.py
  ```
- **Windows PowerShell:**
  ```powershell
  $env:PORT=8766; python playground/server.py
  ```

By default, the server binds to `127.0.0.1:8765` when `HOST` and `PORT` are unset. Once running, open `http://127.0.0.1:8766/` (workbench), `/launch` (landing page), `/platform` (control center), or `/academy` (plain-English hub).

---

## 2. Files in This Folder

| File | Role |
| :--- | :--- |
| [server.py](server.py) | Threaded Python HTTP server (`WorkbenchHandler`) serving all web routes (`/`, `/launch`, `/platform`, `/compliance`, `/academy/*`, `/proof/<id>`) and all JSON API endpoints. Runs live Z3 (automated algebra checker) verification and auto-repair for submitted Python and TypeScript snippets. |
| [store.py](store.py) | Thread-safe SQLite storage layer in Write-Ahead Logging (`WAL`, a mode that allows concurrent reads and writes) mode. Stores proof runs, organization records, `SHA-256` hashed API keys (raw keys are never saved), per-minute rate-limit windows, and `SOC 2` / `ISO 27001` JSON audit bundle builders. |
| [enterprise_adapters.py](enterprise_adapters.py) | Zero-config enterprise hooks with safe local fallbacks: readiness introspection (never exposes raw secrets), Stripe Checkout session creation, `HMAC-SHA256` (keyed cryptographic signature) Stripe webhook verification, GitHub OAuth / OIDC Single Sign-On (`SSO`) login URL builder, `AWS KMS` / `HMAC-SHA256` receipt envelope signing, and a timeout-bounded subprocess isolation guard. |
| [index.html](index.html) | Interactive Rattle + AnTT formal verification workbench UI served at `/` for running wire-frame codec checks, static audits, verification-condition proofs, x86-64 compilation checks, and auto-repair. |
| `proofgate_platform.db` | Local SQLite database file auto-created on startup (excluded from Git via [`../.gitignore`](../.gitignore)). Override its path with `PROOFGATE_DB_PATH`. |

---

## 3. Core Live API Endpoints (11 Endpoints)

| # | Method & Route | Purpose | Request / Auth Notes |
| :---: | :--- | :--- | :--- |
| 1 | `GET /api/health` | Service liveness check (also responds at `GET /health`). | Public. Returns `{"status": "ok", "service": "proofgate-workbench", "port": ...}`. |
| 2 | `POST /api/sandbox/verify` | Checks Python or TypeScript code for bypass shortcuts (`# type: ignore`, `@ts-ignore`, `as any`, `assert True`, `unsafe {`), 64-bit integer overflow, midpoint overflow, and negative balance underflow; returns repaired code, failing numbers, and a `SHA-256` receipt saved to SQLite. | JSON body: `{"code": "...", "language": "python"\|"typescript", "rule": "..."}`. Optional `X-API-Key` header for organization tracking and plan rate limits (defaults to 60 requests/min community limit). |
| 3 | `GET /api/proofs` | Lists recent persisted proof runs and aggregate counts from SQLite. | Optional query params: `?limit=25&org_id=<org_id>`. Individual JSON records are also available at `GET /api/proofs/<id>`. |
| 4 | `GET /proof/<id>` | Renders a standalone, shareable HTML proof receipt page (`pg_...`) with failing inputs, repaired code, and `SHA-256` fingerprint. | Public. Returns `200` if found, `404` if missing. |
| 5 | `GET /api/proofs/<id>/export` | Downloads a tamper-evident JSON audit bundle mapped to `SOC 2 CC8.1` (change management) and `ISO 27001 A.8.28` (secure coding), signed with an enterprise envelope. | Returns `application/json` attachment `proofgate_audit_<id>.json`. |
| 6 | `POST /api/orgs/keys` | Creates an organization (if new) and issues a `pg_live_...` API key. The raw key is returned once; only its `SHA-256` hash is stored. | JSON body: `{"org_name": "...", "label": "...", "plan": "team"\|"enterprise"}`. Returns `201`. |
| 7 | `GET /api/orgs/usage` | Returns proof statistics, active plan tier, remaining 60-second rate-limit quota, and recent runs for the authenticated key. | Requires `X-API-Key` header. Returns `401` if invalid or missing. |
| 8 | `GET /api/enterprise/status` | Reports `configured` vs `local_fallback` status for PostgreSQL, Redis, Stripe, OAuth/OIDC SSO, AWS KMS, GitHub App, and subprocess isolation. | Public. Never returns raw secret values. |
| 9 | `POST /api/billing/checkout` | Creates a live Stripe Checkout session when `STRIPE_SECRET_KEY` is set, or a local `test_preview` checkout response otherwise. | JSON body: `{"org_name": "...", "plan": "team"\|"enterprise"}`. |
| 10 | `POST /api/billing/webhook` | Receives Stripe webhook events (such as `checkout.session.completed`), verifies `Stripe-Signature` with `HMAC-SHA256`, and upgrades the organization's plan and rate limit. | Requires valid `Stripe-Signature` header matching `STRIPE_WEBHOOK_SECRET`; rejects invalid or missing signatures with `401`. |
| 11 | `GET /api/auth/login` | Returns a live GitHub OAuth or OIDC SSO login URL when configured, or structured local setup instructions when running offline. | Public. |

Additional workbench and lab-tool routes also served by `server.py`: `GET /api/status`, `GET /api/platform/summary`, `GET /api/smt/run`, `GET /api/loops/run`, `GET /api/consttime/run`, `POST /api/codec/encode`, `POST /api/codec/decode`, `POST /api/audit`, `POST /api/vcgen`, `POST /api/compile-x86`, `POST /api/optimize-x86`, `POST /api/cegis-repair`, `POST /api/elf-run`, `POST /api/autopilot/run`, and `POST /api/platform/run-product`.

---

## 4. Environment Variables

All variables are optional for local development; unset enterprise integrations fall back cleanly to local mode.

| Variable | Default / Fallback | Purpose |
| :--- | :--- | :--- |
| `HOST` | `127.0.0.1` | Bind address for `server.py` (set `0.0.0.0` in containers/cloud hosting). |
| `PORT` | `8765` | TCP port for `server.py` (use `8766` for local side-by-side runs). |
| `PROOFGATE_DB_PATH` | `playground/proofgate_platform.db` | File path for the SQLite WAL database. |
| `DATABASE_URL` | `sqlite_wal` local fallback | External PostgreSQL connection string for production readiness checks. |
| `REDIS_URL` | In-memory sliding window | External Redis connection string for distributed rate limiting. |
| `STRIPE_SECRET_KEY` | `test_preview` mode | Stripe secret API key for creating live Checkout sessions. |
| `STRIPE_WEBHOOK_SECRET` | Rejects webhooks (`401`) | Signing secret used to verify incoming `Stripe-Signature` headers via `HMAC-SHA256`. |
| `GITHUB_CLIENT_ID` | Local API-key fallback | GitHub OAuth application client ID for `GET /api/auth/login`. |
| `SSO_ISSUER_URL` | Local API-key fallback | OpenID Connect (`OIDC`) identity provider URL for enterprise Single Sign-On. |
| `AWS_KMS_KEY_ID` | Local ephemeral `HMAC` key | AWS Key Management Service (`KMS`) key ID for receipt envelope signing. |
| `PROOFGATE_SIGNING_SECRET` | Local ephemeral `HMAC` key | Static `HMAC-SHA256` secret used when `AWS_KMS_KEY_ID` is not set. |
| `GITHUB_APP_ID` | CLI local autopilot fallback | Numeric GitHub App ID reported by `/api/enterprise/status`. |
| `GITHUB_WEBHOOK_SECRET` | CLI local autopilot fallback | Webhook secret for verifying GitHub App pull-request deliveries. |
