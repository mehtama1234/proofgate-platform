# GitHub Push, Public Deployment, and GitHub App Webhook Guide

This guide takes 5 minutes. It explains how to:
1. Push this repository (`rattle-lab`) to GitHub.
2. Publish the Academy pages, launch pages, and live ProofGate API to a public URL using Render, Fly.io, or Docker.
3. Connect a real GitHub App webhook to `products/github-bot/github_bot.py`, verify signed pull request checks, and read the SQLite audit log.

---

## Part A: Push `rattle-lab` to GitHub (4 Commands)

Before pushing, confirm that `.gitignore` is in place. It already excludes `__pycache__/`, `*.pyc`, `*.db`, `*.pem`, `*.key`, `signing_key.json`, `.env`, and the local `rattle/` clone so temporary files and private keys are never committed.

Run these 4 commands from `rattle-lab` (requires the GitHub CLI `gh` logged in via `gh auth login`):

```bash
git init -b main
git add .
git commit -m "Initial commit: Rattle Lab and ProofGate platform"
gh repo create rattle-lab --public --source=. --remote=origin --push
```

If you prefer not to use `gh`, create an empty repository named `rattle-lab` on `https://github.com/new` and replace command 4 with:

```bash
git remote add origin https://github.com/<your-username>/rattle-lab.git && git push -u origin main
```

---

## Part B: Publish to a Live Public URL (2 Minutes)

The root `Dockerfile` builds a Python 3.12 container with `z3-solver` and `proofgate-platform` installed. By default it runs `playground/server.py` on `0.0.0.0:$PORT` (default `8765`), which serves:

- `/academy`, `/academy/whitepaper`, `/academy/solution`, `/academy/slides`, `/academy/pitch`
- `/launch`, `/platform`, `/compliance`
- `/api/health`, `/api/status`, `/api/platform/summary`, `/api/audit`, `/api/vcgen`, `/api/cegis-repair`

### Option 1: Render (One-Click Blueprint)

1. Open `https://dashboard.render.com/blueprints` and click **New Blueprint Instance**.
2. Select your `rattle-lab` GitHub repository. Render reads `render.yaml` automatically.
3. Click **Apply**. Render creates two Docker services from the same `Dockerfile`:
   - `proofgate-workbench`: runs `playground/server.py` on `HOST=0.0.0.0` and `PORT=8765`, health-checked at `GET /api/health`.
   - `proofgate-github-bot`: runs `products/github-bot/github_bot.py` on `HOST=0.0.0.0` and `PORT=8775`, health-checked at `GET /api/v1/health`, with an auto-generated `GITHUB_WEBHOOK_SECRET`.
4. Open `https://<your-workbench-service>.onrender.com/academy` once the build turns green.

### Option 2: Fly.io (2 Commands)

Install `flyctl` and sign in (`fly auth login`), then run from `rattle-lab`:

```bash
fly launch --copy-config --no-deploy
fly deploy
```

`fly.toml` binds `HOST=0.0.0.0` and `PORT=8765`, enables HTTPS, and health-checks `GET /api/health`. Open `https://<your-app-name>.fly.dev/academy` when deployment finishes.

### Option 3: Docker (Any Linux Server or Local Machine)

Build and run the workbench and API server:

```bash
docker build -t proofgate-platform .
docker run -d --name proofgate-workbench -p 8765:8765 -e HOST=0.0.0.0 -e PORT=8765 proofgate-platform
```

Verify it is live:

```bash
curl http://127.0.0.1:8765/api/health
```

---

## Part C: Wire a Real GitHub App Webhook (`products/github-bot/`)

The webhook receiver lives in `products/github-bot/github_bot.py`. It exposes three exact HTTP endpoints:

| Method & Path | Purpose |
|---|---|
| `GET /api/v1/health` | Returns service status, supported languages (`ts`, `py`, `rs`, `go`, `sol`), and whether `GITHUB_APP_ID` + `GITHUB_PRIVATE_KEY_PATH` are loaded. |
| `POST /webhook/github` | Verifies the `X-Hub-Signature-256` HMAC-SHA256 header (returns HTTP `401` if missing or invalid), analyzes `pull_request` files with Z3 and CEGIS auto-repair, returns the Check Run verdict + Markdown PR review comment (`pr_comment_markdown`), and writes a SHA-256 signed row to SQLite (`pr_audit.db`). |
| `GET /api/v1/pr-history` | Returns the 25 most recent pull request verdicts stored in SQLite (`pr_audit.db`). |

### Step 1: Generate a Webhook Secret

Generate a 32-byte random hex string:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Save this value. You will paste it into GitHub and set it as `GITHUB_WEBHOOK_SECRET`.

### Step 2: Create the GitHub App and Set Exact Permissions

1. Open **GitHub Settings** -> **Developer settings** -> **GitHub Apps** -> **New GitHub App**.
2. Fill in the core fields:
   - **GitHub App name**: `ProofGate Formal Verification` (or any unique name)
   - **Homepage URL**: `https://<your-domain>/launch`
   - **Webhook**: check **Active**
   - **Webhook URL**: `https://<your-domain>/webhook/github`
   - **Webhook secret**: paste the 64-character hex secret from Step 1
3. Under **Repository permissions**, set these three checkboxes exactly:
   - **Pull requests**: `Read & write`
   - **Checks**: `Read & write`
   - **Contents**: `Read-only`
4. Under **Subscribe to events**, check:
   - **Pull request**
5. Click **Create GitHub App**.
6. On the new App settings page:
   - Copy the **App ID** (numeric value) for `GITHUB_APP_ID`.
   - Scroll to **Private keys** and click **Generate a private key**. GitHub downloads a `.pem` file (for example `proofgate-app.private-key.pem`). Store it outside the repository or in a secret mount; `.gitignore` blocks all `*.pem` files from Git.
7. Click **Install App** in the left sidebar and install it on your target repository.

### Step 3: Set Environment Variables and Start `github_bot.py`

`products/github-bot/github_bot.py` reads these exact environment variables:

| Environment Variable | Required | Default | Purpose |
|---|---|---|---|
| `GITHUB_WEBHOOK_SECRET` | Yes | `proofgate-dev-webhook-secret` | Shared secret used to verify `X-Hub-Signature-256` on every `POST /webhook/github` request. (`PROOFGATE_WEBHOOK_SECRET` is also accepted as a fallback alias.) |
| `GITHUB_APP_ID` | For App auth | empty | Numeric GitHub App ID from the App settings page. |
| `GITHUB_PRIVATE_KEY_PATH` | For App auth | empty | Filesystem path to the downloaded `.pem` private key file. |
| `HOST` | No | `127.0.0.1` | Bind address. Set to `0.0.0.0` in Docker, Render, or Fly.io. |
| `PORT` | No | `8775` | Listening port. |

Run directly with Python:

```bash
export HOST=0.0.0.0
export PORT=8775
export GITHUB_WEBHOOK_SECRET="<your-64-char-hex-secret>"
export GITHUB_APP_ID="<your-numeric-app-id>"
export GITHUB_PRIVATE_KEY_PATH="/etc/secrets/github-app-private-key.pem"

python products/github-bot/github_bot.py
```

Or run using the same Docker image:

```bash
docker run -d --name proofgate-github-bot \
  -p 8775:8775 \
  -e HOST=0.0.0.0 \
  -e PORT=8775 \
  -e GITHUB_WEBHOOK_SECRET="<your-64-char-hex-secret>" \
  -e GITHUB_APP_ID="<your-numeric-app-id>" \
  -e GITHUB_PRIVATE_KEY_PATH="/etc/secrets/github-app-private-key.pem" \
  -v /path/to/github-app-private-key.pem:/etc/secrets/github-app-private-key.pem:ro \
  proofgate-platform \
  python products/github-bot/github_bot.py
```

On Render, upload the `.pem` file under **Environment** -> **Secret Files** with filename `/etc/secrets/github-app-private-key.pem`, set `GITHUB_APP_ID`, and copy the auto-generated `GITHUB_WEBHOOK_SECRET` into your GitHub App settings.

### Step 4: Verify Health, First Signed PR Verdict, and SQLite Audit Log

1. **Check bot health:**
   ```bash
   curl https://<your-domain>/api/v1/health
   ```
   Expected response includes `"status": "ok"`, `"service": "proofgate-github-bot"`, and `"github_app_configured": true`.

2. **Run the built-in end-to-end webhook test locally:**
   ```bash
   python products/github-bot/test_github_bot.py
   ```
   This confirms four behaviors automatically:
   - Forged `X-Hub-Signature-256` returns HTTP `401`.
   - A signed buggy pull request returns `"conclusion": "action_required"`, a Markdown PR comment in `pr_comment_markdown`, and verified CEGIS auto-repair patches.
   - A signed clean or repaired pull request returns `"conclusion": "success"` with `0` bugs.
   - Both verdicts are stored with SHA-256 hashes in SQLite.

3. **Trigger a live pull request on GitHub and inspect the SQLite audit log:**
   Open a pull request on the repository where you installed the App, check **GitHub App Settings -> Advanced -> Recent Deliveries** for an HTTP `200` response containing `pr_comment_markdown` and `check_run`, then query the persistent SQLite audit log:
   ```bash
   curl https://<your-domain>/api/v1/pr-history
   ```
   Each entry in `history` contains `created_at`, `repo`, `pr_number`, `head_sha`, `conclusion`, `files_checked`, `bugs_found`, `auto_repaired`, and `verdict_sha256` from `products/github-bot/pr_audit.db`.
