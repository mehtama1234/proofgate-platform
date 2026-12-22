# Launch Suite Directory Index (`launch/`)

Public product landing page, unified control plane UI, GitHub Action definition, release notes, and written pitch deck under `launch/proofgate-suite/`.

---

## 1. Files in `launch/proofgate-suite/`

| File | Live Route | Plain-English Summary |
| :--- | :--- | :--- |
| [proofgate-suite/landing.html](proofgate-suite/landing.html) | `/launch` | Public product landing page with a 60-second guided demo, interactive browser math-proof sandbox (`POST /api/sandbox/verify`), 2.5D visual showcase, and Stripe checkout preview (`POST /api/billing/checkout`). |
| [proofgate-suite/platform.html](proofgate-suite/platform.html) | `/platform` | Unified ProofGate control center showing live proof history from SQLite (`GET /api/proofs`), organization API key creation (`POST /api/orgs/keys`), usage quotas (`GET /api/orgs/usage`), and enterprise readiness status (`GET /api/enterprise/status`). |
| [proofgate-suite/PITCH_DECK.md](proofgate-suite/PITCH_DECK.md) | — | Standalone plain-English Markdown investor and enterprise pitch deck (Seed / Series A brief). |
| [proofgate-suite/RELEASE_README.md](proofgate-suite/RELEASE_README.md) | — | Release overview and copy-paste GitHub workflow instructions for adding ProofGate to existing Python, TypeScript, Rust, Go, and Solidity repositories. |
| [proofgate-suite/action.yml](proofgate-suite/action.yml) | — | Composite GitHub Action (`ProofGate — Mathematical PR Gate`) that runs `products/proofgate/proofgate.py` on pull requests, writes a `SHA-256` (256-bit file fingerprint) signed JSON verdict, posts a Markdown PR comment, and blocks merges when checks fail. |

---

## 2. Viewing the Live Pages Locally

Run the unified server from the repository root:

- **POSIX / bash:** `PORT=8766 python playground/server.py`
- **Windows PowerShell:** `$env:PORT=8766; python playground/server.py`

Then open:
- Landing page & live sandbox: `http://127.0.0.1:8766/launch`
- Unified control center: `http://127.0.0.1:8766/platform`

---

## 3. Related Indexes

- Live HTTP server and API contract: [`../playground/README.md`](../playground/README.md)
- Plain-English Academy guides and slide decks: [`../academy/README.md`](../academy/README.md)
- Deployment and GitHub App webhook guide: [`../docs/GITHUB_APP_AND_DEPLOY_GUIDE.md`](../docs/GITHUB_APP_AND_DEPLOY_GUIDE.md)
- Frontend palette and prose rules: [`../AGENTS.md`](../AGENTS.md)
