# Documentation Directory Index (`docs/`)

Reference guides for investors, security reviewers, operators deploying ProofGate to cloud hosting, and readers researching the 2025–2026 verified-software market.

---

## 1. Documents in This Folder

| File | Audience | What It Covers |
| :--- | :--- | :--- |
| [INVESTOR_DATA_ROOM.md](INVESTOR_DATA_ROOM.md) | Founders, investors, enterprise buyers | Plain-English financial model, unit economics (over 90% software gross margin after cloud compute costs), 18-month Seed operating plan, 3-minute live demo script, and 30-day design-partner pilot checklist. |
| [SOTA_RESEARCH_AND_STARTUPS.md](SOTA_RESEARCH_AND_STARTUPS.md) | Executives, researchers, product teams | Plain-English survey of 2025–2026 automated math-checking research, major startup funding rounds, what engineering teams actually buy, and a 2027–2031 market outlook. |
| [GITHUB_APP_AND_DEPLOY_GUIDE.md](GITHUB_APP_AND_DEPLOY_GUIDE.md) | DevOps, platform engineers | Step-by-step 5-minute guide to pushing the repository to GitHub, deploying the web server on Render, Fly.io, or Docker, and connecting a signed GitHub App webhook to `products/github-bot/github_bot.py`. |

---

## 2. Core Root Guides

Read these two root-level files alongside this folder before making code or architecture changes:

| File | Purpose |
| :--- | :--- |
| [`../AGENTS.md`](../AGENTS.md) | Operating manual for AI coding agents and human engineers: 1-command workflows, full repository directory map, visual/prose rules, live API contract table, and pre-commit checklist. |
| [`../ARCHITECTURE.md`](../ARCHITECTURE.md) | Plain-English end-to-end system architecture explaining how the web server, Z3 math solver, SQLite WAL storage, enterprise adapters, and 6 core design patterns work together. |
| [`../README.md`](../README.md) | Repository overview, verified test numbers, live local URLs, and quick-start CLI commands. |

---

## 3. Related Indexes

- Offline print-ready PDF exports: [`../exports/README.md`](../exports/README.md)
- Plain-English Academy pages and decks: [`../academy/README.md`](../academy/README.md)
- Launch landing page, control plane, and GitHub Action: [`../launch/README.md`](../launch/README.md)
- Live HTTP API and SQLite storage layer: [`../playground/README.md`](../playground/README.md)
