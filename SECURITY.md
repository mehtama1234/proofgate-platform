# Security Policy

## Supported Versions

Security fixes are provided for the latest release on the `main` branch.

## Reporting a Vulnerability

Do not open a public GitHub issue for a security vulnerability.

Report vulnerabilities privately using GitHub Security Advisories for this repository, or email the maintainers directly at the security contact listed in the repository settings. Include:

- A clear description of the vulnerability and its impact.
- The exact steps, inputs, or code needed to reproduce the issue.
- The affected file paths, endpoints, or command names.
- Any suggested fix if you have one.

## Response Target

- We acknowledge private security reports within 48 hours.
- We confirm whether the report is valid and share a planned fix timeline as soon as we reproduce the issue.
- We coordinate public disclosure with the reporter after a fix is released.

## Sandbox Isolation Boundaries

ProofGate runs code analysis and verification services with explicit containment boundaries:

- Production containers (`proofgate-web`, `proofgate-github-bot`, and `proofgate-cloud`) run with a read-only root filesystem, a bounded `/tmp` memory mount, `no-new-privileges: true`, and explicit CPU and memory limits.
- Verification engines parse and check submitted source code statically or inside isolated worker processes. They are not designed to execute untrusted arbitrary binaries on the host operating system.
- When running ProofGate in production, keep `postgres` and `redis` on an internal container network with no public ports exposed.
- Rate limits in `proofgate-cloud` protect solver resources against abusive request volume.

If you find a way to escape container restrictions, execute unintended host commands during verification, or bypass webhook signature checks, report it as a high-severity vulnerability.

## Key Handling Rules

- Never commit private keys, webhook secrets, database passwords, or API tokens to Git.
- Always supply `POSTGRES_PASSWORD`, `GITHUB_WEBHOOK_SECRET`, and `GITHUB_APP_ID` through environment variables or a secret manager at runtime.
- Mount `GITHUB_PRIVATE_KEY_PATH` as a read-only secret file (for example `/run/secrets/github_app_private_key.pem`) with restricted file permissions (`0400`).
- Every GitHub webhook request must be verified with HMAC-SHA256 (`X-Hub-Signature-256`) before processing. Do not run the webhook bot in production with the default development secret.
- Rotate any key or secret immediately if exposure is suspected.
