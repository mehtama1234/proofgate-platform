# Products Directory

This folder contains the 9 standalone ProofGate products and the end-to-end test runner that verifies all of them. Each product is a self-contained Python package or service built around mathematical checking (using the Z3 solver) and automated testing.

## Product Index

| Product Folder | Entry Point / Tests | Purpose |
| --- | --- | --- |
| [`proofgate/`](proofgate/) | [`proofgate.py`](proofgate/proofgate.py), [`pr_autopilot.py`](proofgate/pr_autopilot.py), [`diff_gate.py`](proofgate/diff_gate.py), [`attestation.py`](proofgate/attestation.py), [`test_proofgate.py`](proofgate/test_proofgate.py), [`test_git_workflow.py`](proofgate/test_git_workflow.py) | Pull-request verification gate for Python, TypeScript, Rust, Go, Solidity, and Rattle. Scans for safety bypasses, checks mathematical contracts, auto-repairs bugs via language-specific repair loops ([`ts_cegis.py`](proofgate/ts_cegis.py), [`rust_cegis.py`](proofgate/rust_cegis.py), [`go_cegis.py`](proofgate/go_cegis.py), [`solidity_cegis.py`](proofgate/solidity_cegis.py)), and signs tamper-evident release receipts (in-toto / DSSE format). Includes a GitHub Action workflow in [`github-action/proofgate.yml`](proofgate/github-action/proofgate.yml) and sample files in [`examples/`](proofgate/examples/). |
| [`cegis-copilot/`](cegis-copilot/) | [`cegis_copilot.py`](cegis-copilot/cegis_copilot.py), [`test_cegis_copilot.py`](cegis-copilot/test_cegis_copilot.py), [`agent_hook.json`](cegis-copilot/agent_hook.json) | Automated prove-and-repair loop (Counterexample-Guided Inductive Synthesis, or CEGIS) for standard Python functions. Parses Python syntax trees, checks for 64-bit overflow, underflow, divide-by-zero, and postcondition violations, and patches failing functions until every check passes. |
| [`verified-kernels/`](verified-kernels/) | [`verify_compliance.py`](verified-kernels/verify_compliance.py), [`test_kernels.py`](verified-kernels/test_kernels.py), [`compliance_cert.json`](verified-kernels/compliance_cert.json), [`pyproject.toml`](verified-kernels/pyproject.toml) | Reusable Python library ([`verified_kernels/`](verified-kernels/verified_kernels/)) containing three mathematically checked core modules: [`codec.py`](verified-kernels/verified_kernels/codec.py), [`escrow.py`](verified-kernels/verified_kernels/escrow.py), and [`ringbuf.py`](verified-kernels/verified_kernels/ringbuf.py), backed by solver proofs and 6,000+ randomized state-transition tests. |
| [`binary-auditor/`](binary-auditor/) | [`binary_auditor.py`](binary-auditor/binary_auditor.py), [`test_binary_auditor.py`](binary-auditor/test_binary_auditor.py), [`audit.sarif`](binary-auditor/audit.sarif), [`security_report.md`](binary-auditor/security_report.md) | Command-line security auditor for compiled 64-bit Linux (`ELF64`) binaries. Verifies file structure, constant-time execution (no secret-dependent timing leaks), and binary equivalence, outputting standard SARIF security reports for GitHub Code Scanning. |
| [`proof-cloud/`](proof-cloud/) | [`cloud_server.py`](proof-cloud/cloud_server.py), [`test_proof_cloud.py`](proof-cloud/test_proof_cloud.py), [`index.html`](proof-cloud/index.html), [`docker-compose.yml`](proof-cloud/docker-compose.yml) | HTTP proof service and content-addressed proof cache. Accepts verification requests over REST APIs, caches results by input hash so identical checks return immediately, and includes a browser UI on port `8770`. |
| [`agent-guard/`](agent-guard/) | [`agent_guard.py`](agent-guard/agent_guard.py), [`test_agent_guard.py`](agent-guard/test_agent_guard.py), [`agent_guard_results.json`](agent-guard/agent_guard_results.json) | Policy prover and runtime action firewall for autonomous AI agents. Uses Z3 to check policy rules for conflicts before deployment, then enforces allow/deny rules on live agent tool calls with a hash-chained audit log. |
| [`proofgate-mcp/`](proofgate-mcp/) | [`proofgate_mcp_server.py`](proofgate-mcp/proofgate_mcp_server.py), [`test_mcp_server.py`](proofgate-mcp/test_mcp_server.py), [`mcp_config.json`](proofgate-mcp/mcp_config.json) | Model Context Protocol (MCP) JSON-RPC 2.0 server over standard I/O. Exposes 6 ProofGate and AgentGuard verification tools directly to AI coding assistants such as Antigravity, Claude Code, and Cursor. |
| [`consensus-guard/`](consensus-guard/) | [`consensus_guard.py`](consensus-guard/consensus_guard.py), [`consensus_results.json`](consensus-guard/consensus_results.json) | Distributed-systems verifier that combines Z3 safety proofs for consensus protocols with deterministic simulation testing (50,000 simulated fault and network-partition events). |
| [`github-bot/`](github-bot/) | [`github_bot.py`](github-bot/github_bot.py), [`test_github_bot.py`](github-bot/test_github_bot.py) | GitHub App webhook server for automated pull-request checks. Verifies `X-Hub-Signature-256` HMAC signatures, runs ProofGate on incoming pull requests, and stores audit history in SQLite. |

## Master Test Runner

[`verify_all_products.py`](verify_all_products.py) executes all 10 end-to-end verification suites across the 9 product folders (including re-signing the release attestation in [`proofgate/attestation.py`](proofgate/attestation.py)) and exits non-zero if any check fails.

### How to Run

From the repository root:

```bash
# Preferred: via the installed CLI entry point (defined in ../proofgate_cli.py)
proofgate test-all

# Direct Python invocation (no installation required)
python products/verify_all_products.py
```

Individual product commands are also exposed through [`../proofgate_cli.py`](../proofgate_cli.py) (`proofgate autopilot`, `proofgate diff-gate`, `proofgate attest`, `proofgate agent-guard`, `proofgate consensus`, `proofgate mcp-test`, `proofgate bot-test`, `proofgate serve`, and `proofgate cloud-serve`).
