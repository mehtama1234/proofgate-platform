# Docker Directory

This repository has **two separate Docker setups** for two different jobs. Do not mix them up:

1. **Production ProofGate Platform** (files in the repository root): runs the Python 3.12 web control plane, Proof Cloud API, and GitHub App webhook bot.
2. **Isolated Rattle / AnTT Linux Lab** (files in this `docker/` folder): runs the Ubuntu 24.04 + Rust nightly Linux container used to compile and execute Anthropic's `antt` proof checker on local proof crates.

## Comparison at a Glance

| Setup | Files | Base Image & Toolchain | Purpose |
| --- | --- | --- | --- |
| Production ProofGate Platform | [`../Dockerfile`](../Dockerfile), [`../docker-compose.prod.yml`](../docker-compose.prod.yml) | `python:3.12-slim` + `z3-solver` + `proofgate` CLI | Deploy the ProofGate web server (`:8765`), GitHub App webhook bot (`:8775`), Proof Cloud API (`:8770`), PostgreSQL 16, and Redis 7. |
| Isolated Rattle / AnTT Lab | [`Dockerfile`](Dockerfile), [`run-lab.ps1`](run-lab.ps1) | `ubuntu:24.04` + Rust `nightly-2026-08-15` | Build `anthropics/rattle`'s `antt` proof checker inside a clean Linux container and check `verified-ringbuf`, `verified-codec`, and `verified-escrow`. |

## Files in This Folder (`docker/`)

- [`Dockerfile`](Dockerfile) — Defines the `ubuntu:24.04` x86-64 Linux lab image with `build-essential`, `git`, `python3`, `ripgrep`, and the exact Rust nightly toolchain (`nightly-2026-08-15`) pinned by `anthropics/rattle/antt/rust-toolchain.toml`.
- [`run-lab.ps1`](run-lab.ps1) — Windows PowerShell helper that verifies Docker Desktop is running, builds the `rattle-antt-lab` image from [`Dockerfile`](Dockerfile), clones and builds `antt` inside a named Docker volume (`rattle-linux-workspace`) for fast native Linux filesystem speed, and runs `antt check --no-cache src` on `verified-ringbuf`, `verified-codec`, and `verified-escrow`.

## Usage

### Run the Isolated Rattle / AnTT Lab (Windows + Docker Desktop)

```powershell
.\docker\run-lab.ps1
```

### Run the Production ProofGate Stack (from Repository Root)

```bash
# Single container (web workbench + APIs on port 8765)
docker build -t proofgate-platform .
docker run -p 8765:8765 proofgate-platform

# Full 5-service production stack (requires POSTGRES_PASSWORD and GITHUB_WEBHOOK_SECRET)
docker compose -f docker-compose.prod.yml up -d
```
