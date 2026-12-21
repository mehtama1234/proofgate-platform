# Contributing to ProofGate

Thank you for helping improve ProofGate. This document explains how to set up your environment, run the test suite, follow our code and writing rules, and submit a pull request.

## Local Setup

1. Install Python 3.10 or newer.
2. Clone the repository and enter the project directory.
3. Install the package in editable mode:

```bash
python -m pip install --upgrade pip
pip install -e .
```

## Running the Test Suite

Run the full verification suite before opening a pull request:

```bash
proofgate test-all
```

You can also run the pull-request check and the Git hook check individually:

```bash
proofgate autopilot
proofgate git-e2e
```

Every test must pass with exit code `0` before a pull request can be merged.

## Coding Standards

- Keep Python code compatible with Python 3.10 through 3.12.
- Use clear function names, explicit type hints where practical, and short functions that do one job.
- Do not add third-party runtime dependencies unless they are strictly required and approved in an issue first.
- Never commit secrets, API keys, private keys, or `.env` files.
- Never bypass checks using ignore comments or disabled assertions.
- Add or update tests whenever you add a feature or fix a bug.

## Plain-English Writing Requirement

All documentation, user-facing messages, error text, and comments must be written in plain English:

- State directly what the code does, what failed, and how to fix it.
- Do not use technical jargon when a simple word works.
- Do not use analogies or metaphors.
- Do not use marketing phrases or clichés.
- Keep sentences short and concrete.

## Pull Request Checklist

Before requesting a review, confirm each item:

- [ ] `proofgate test-all` passes locally without errors.
- [ ] New or changed behavior is covered by automated tests.
- [ ] All documentation and error messages follow the plain-English writing requirement.
- [ ] No secrets, tokens, or temporary files are included in the diff.
- [ ] The pull request description explains what changed and why.
- [ ] Your contribution is licensed under the Apache License 2.0 (see [LICENSE](LICENSE)).
