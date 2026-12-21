# ProofGate — Investor Data Room & Design-Partner Pilot Playbook

**Edition:** December 2026 | **Background Needed:** Zero Finance or Coding Background | **Category Funding Context:** Over `$800M` invested in automated math and software verification in 2025–2026

---

## 1. Before You Read — 4 Plain Facts

You do not need a finance degree or software engineering background to evaluate ProofGate. Every figure in this document builds on four concrete facts:

1. **Why standard testing misses rare bugs:** A computer stores each whole number using 64 tiny on/off electrical switches, which can hold roughly 18 quintillion different values. Normal software tests only check ten or twenty sample values. If two large numbers exceed the 64-switch ceiling, the total silently wraps around to a wrong small number.
2. **What ProofGate actually runs:** Instead of testing a few samples, ProofGate converts a function and its written safety rules into math equations and solves them for all 18 quintillion inputs at once using Microsoft's open-source Z3 mathematical equation solver. Across our verified 5-language suite (Python, TypeScript, Rust, Go, and Solidity), ProofGate proves `11/11` functions in `1.03 seconds` and returns cached results for unchanged functions in `0.014 milliseconds` (`0.014 ms`, where `1 ms` is one-thousandth of a second).
3. **What ProofGate produces for auditors:** When code passes, ProofGate computes a unique 64-character mathematical fingerprint (called a Secure Hash Algorithm 256-bit, or `SHA-256`, hash) for each release file (`13` signed release files per release bundle). Changing even one letter or digit breaks the fingerprint, giving outside security auditors verifiable proof that the live software matches the mathematically proved code.
4. **How ProofGate makes money:** Individual developers and public projects use the local command-line interface (`CLI`, a text-based terminal tool) for `$0`. Companies pay `$49` per developer per month for the **Team** plan or `$149` per developer per month for the **Enterprise** plan. Software **gross margin** is the percentage of customer revenue left after paying direct cloud server and storage costs; because each proof costs less than `$0.0004` in cloud compute, ProofGate retains more than `90%` gross margin on both paid tiers.

### Everyday Meanings of Business and Technical Terms Used Below

- **Seed funding:** The first institutional investment round (modeled here at `$3.5M`) used to hire core engineers, complete security audits, and convert early pilot companies into paying customers.
- **Yearly recurring revenue:** Total predictable annual subscription payments from active paying customers (monthly seat prices multiplied by 12 months).
- **Design partner:** An early customer company that runs ProofGate on a real software project during a structured 30-day pilot and shares feedback before converting to a paid plan.
- **Code repository:** The shared online folder (such as on GitHub) where a company stores its software files and tracks proposed code changes.
- **Application Programming Interface (`API`) key:** A private digital password issued to a company so its automated build servers can request proofs from ProofGate securely.
- **System and Organization Controls 2 (`SOC 2`) audit:** An independent security and compliance audit required by banks and enterprise buyers to confirm that software controls are enforced and logged.
- **JavaScript Object Notation (`JSON`) file:** A standard, structured plain-text file format that both human auditors and automated compliance systems can read directly.

---

## 2. Unit Economics & Gross Margin Model

ProofGate's unit economics are driven by two measured facts from our working codebase: a full mathematical proof across `11/11` functions takes `1.03 s`, and repeat checks on unchanged functions hit the fingerprint proof cache in `0.014 ms`. Because software edits usually modify only a small fraction of a repository, `70%` to `85%` of function checks resolve from cache at near-zero compute cost.

### Per-Proof Cloud Compute Cost Table

Baseline cloud pricing uses standard on-demand general-purpose servers (for example, a 4 virtual central processing unit, or `4-vCPU`, cloud server at `$0.17` per hour, equal to `$0.0425` per `vCPU`-hour or `$0.0000118` per `vCPU`-second). We apply a `5x` server headroom multiplier so the server has spare capacity during busy coding hours, plus a storage and logging allowance.

| Verification Workload | Measured Runtime | Raw Compute Cost (`1 vCPU`) | Provisioned Cost (`5x` Headroom + Logs) | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Single Fresh Z3 Math Proof (`11/11` benchmark baseline)** | `1.03 s` | `$0.000012` | `$0.00008` | Covers full 64-bit algebraic check across all inputs |
| **Fresh Proof + Auto-Repair & Re-Proof Loop (up to 3 passes)** | `~3.09 s` | `$0.000036` | `$0.00035` (`< $0.0004`) | Conservative upper bound for a failing proof repaired and re-proved |
| **Cached Repeat Proof Lookup** | `0.014 ms` (`0.000014 s`) | `< $0.000000001` | `< $0.000001` | Exact `SHA-256` fingerprint hit; eliminates repeat solver compute |
| **Fixed-Time Chip Timing Audit (`5,000` runs)** | `117 ms` (`0.117 s`) | `$0.0000014` | `$0.00001` | Verifies secret values do not alter machine execution time |
| **Multi-Server Crash Simulation (`50,000` events)** | `257 ms` (`0.257 s`) | `$0.0000030` | `$0.00002` | Repeatable fault simulation (`0` failures in current benchmark) |
| **Signed Release Receipt (`13` files)** | `< 20 ms` | `< $0.000001` | `< $0.00001` | Computes and signs `SHA-256` hashes for `13` release artifacts |

**Result:** Even when a function fails on the first check and runs through automatic repair and re-proof, total cloud compute remains **under `$0.0004` per proof**.

### Per-Seat Monthly Gross Margin Model by Pricing Tier

Assumptions per active developer per month: `1,000` total function checks (`80%` cached at `0.014 ms` = `800` cache hits; `20%` fresh Z3 proofs with repair headroom = `200` fresh proofs at `$0.0004` = `$0.08`), plus `20` multi-server crash simulations, `20` chip timing audits, `30` signed release receipts, and direct database/audit-log storage.

| Pricing Tier | Price per Developer / Month | Fresh Proof & Sim Compute / Seat | Storage, Cache & Audit Hosting / Seat | Direct Support & Isolation Overhead / Seat | Total Direct Cost / Seat | Monthly Gross Profit / Seat | Software Gross Margin |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Free Local CLI** | `$0` | `$0.00` (runs on user's machine) | `$0.00` | `$0.00` | `$0.00` | `$0.00` | Not applicable (acquisition funnel) |
| **Team** | `$49.00` | `$0.10` | `$1.40` | `$1.50` | `$3.00` | `$46.00` | **`93.9%`** (`> 90%`) |
| **Enterprise** | `$149.00` | `$0.25` (higher volume allowance) | `$4.25` (isolated archive + `SOC 2` logs) | `$6.50` (dedicated account support) | `$11.00` | `$138.00` | **`92.6%`** (`> 90%`) |

**Stress Test (10x Usage):** If a heavy artificial intelligence (`AI`)-assisted Enterprise developer runs `2,000` fresh proofs per month instead of `200`, compute rises from `$0.25` to `$0.80` per month, shifting Enterprise gross margin from `92.6%` to `92.2%`—still well above `90%`.

---

## 3. 18-Month Operating Plan & Seed Use of Funds (`$3.5M` Seed Example)

This 18-month operating plan models a `$3.5M` seed round designed to move ProofGate from its working 10-part local and web prototype to `25` paying teams and `$1.2M` in yearly recurring revenue while maintaining 6+ months of cash buffer entering a Series A round.

### Seed Use of Funds Breakdown (`$3.5M` Total)

| Allocation Category | Share of Round | Dollar Amount | Concrete Spend Scope |
| :--- | :--- | :--- | :--- |
| **Engineering** | `55%` | `$1,925,000` | 5–6 full-time engineers (verification compiler/Z3 repair loops, hosted GitHub App, shared cloud proof cache, enterprise single sign-on, and cloud key management integration). |
| **Design-Partner Onboarding & Sales** | `20%` | `$700,000` | Solutions engineers for 30-day pilot deployments, founder-led enterprise sales, developer documentation, and GitHub Marketplace distribution. |
| **Security & Enterprise Audits** | `15%` | `$525,000` | External `SOC 2` Type I and Type II compliance audits, independent penetration testing, cryptographic signing key review, and enterprise security questionnaires. |
| **Cloud Compute & Legal** | `10%` | `$350,000` | Multi-region cloud build/proof servers, audit archive storage, corporate counsel, commercial customer contract templates, and open-source Apache-2.0 license compliance. |
| **Total** | **`100%`** | **`$3,500,000`** | **18-month runway to `$1.2M` yearly recurring revenue** |

### Quarterly Milestones (Months 1 to 18)

| Quarter | Months | Product & Security Deliverables | Commercial & Customer Targets | Yearly Recurring Revenue Target |
| :--- | :--- | :--- | :--- | :--- |
| **Q1** | Months 1–3 | Ship hosted GitHub App (`proofgate-action@v1`), public Apache-2.0 CLI, and read-only pilot installer. Begin `SOC 2` Type I readiness. | Onboard first **`3` design partners** (financial software, payment ledgers, and AI infrastructure teams). | `$0`–`$30,000` (pilot phase) |
| **Q2** | Months 4–6 | Launch one-click auto-repair comments on GitHub code changes and shared team proof cache (`0.014 ms` repeat lookup). Complete `SOC 2` Type I audit. | Convert first `3` design partners to paid Team plans; reach **`8` paying teams** (`~160` paid seats). | `$120,000` |
| **Q3** | Months 7–9 | Release signed `SOC 2` `JSON` audit bundles (`13`-file release receipts), cloud key management integration, and organization `API` key controls. | Reach **`14` paying teams** including first `2` Enterprise accounts (`$149`/seat). | `$360,000` |
| **Q4** | Months 10–12 | Launch scheduled multi-server crash simulation (`50,000` events in `257 ms`) and fixed-time chip timing audit (`117 ms`) for Enterprise cloud runners. | Reach **`19` paying teams** (`3`–`4` Enterprise accounts, `15`–`16` Team accounts). | `$650,000` |
| **Q5** | Months 13–15 | Complete `SOC 2` Type II audit report; ship private-cloud deployment package for regulated banks and defense contractors. | Reach **`22` paying teams** (`5` Enterprise accounts, `17` Team accounts); expand seats inside existing accounts. | `$920,000` |
| **Q6** | Months 16–18 | Full multi-language rule library across Python, TypeScript, Rust, Go, and Solidity; automated quarterly compliance reporting for auditors. | Reach **`25` paying teams** (example mix: `19` Team accounts averaging `25` seats at `$49`/mo = `$279,300`/yr + `6` Enterprise accounts averaging `86` seats at `$149`/mo = `$922,608`/yr). | **`$1,200,000+`** (`$1.2M` yearly recurring revenue) |

---

## 4. 3-Minute Live Investor & Enterprise Demo Script

Use this exact script when demonstrating ProofGate live to an investor, Chief Information Security Officer, or Vice President of Engineering. Every web address, button label, and output below matches the running ProofGate server.

### Pre-Demo Check (30 Seconds Before the Call)
- Confirm the ProofGate web server is running (locally or on your hosted deployment domain).
- Keep two browser tabs ready: Tab 1 at `/launch#live-sandbox` and Tab 2 at `/platform`.

### Minute-by-Minute Walkthrough

| Time | Exact Action on Screen | What to Say (Plain English) | What the Audience Sees |
| :--- | :--- | :--- | :--- |
| **0:00 – 0:30** | Open `/launch#live-sandbox`. Confirm Preset 1 (**`1. 64-Bit Payment Overflow`**) is selected. | "This is a real payment transfer function written in Python. Normal sample tests pass because small dollar amounts work fine. Watch what happens when we check all 18 quintillion 64-bit numbers at once." | Preset 1 code loaded in the **Submitted Code** editor, with **Python** selected and the 4-stage status bar (`1. Shortcut Scan`, `2. Math Proof`, `3. Auto-Repair`, `4. Receipt Signed`) ready. |
| **0:30 – 1:15** | Click **`Run Mathematical Proof Live`**. Point to the **Exact Failing Numbers (Z3 Counterexample)** panel. | "In under a second, Microsoft's Z3 mathematical solver checked every possible 64-bit balance and fee. It blocked the code and printed the exact failing numbers where `balance + fee` wraps around the 64-bit ceiling and resets to a tiny number." | Status badge turns to blocked/counterexample found; exact failing 64-bit input numbers appear in **Exact Failing Numbers (Z3 Counterexample)**, alongside the **Plain-English Explanation** and proposed repaired code. |
| **1:15 – 2:00** | Click **`Load Repaired Code & Re-Prove`**. | "ProofGate does not just report a bug—it feeds the exact failing numbers into its automatic repair loop, rewrites the check safely, and re-proves it across every possible 64-bit input. Zero failing inputs remain, and a 64-character `SHA-256` receipt is signed automatically." | The repaired code loads into the editor, re-runs all 4 stages, flips to **PROVED**, and displays the signed 64-character `SHA-256` receipt fingerprint in the bottom bar. |
| **2:00 – 2:30** | Click **`Open Shareable Proof Link`** (opens `/proof/<id>` in a new tab). Then return and click **`Download Signed SOC 2 Bundle`**. | "Every proof gets a permanent shareable web address at `/proof/<id>` for engineering reviewers, plus a downloadable signed `SOC 2` `JSON` audit bundle that compliance teams can hand directly to external auditors." | Permanent `/proof/<id>` verification page displaying the code, verdict, and receipt hash; browser downloads the structured signed `JSON` audit bundle file. |
| **2:30 – 3:00** | Switch to `/platform`. Scroll to **`Live Proof Ledger & Organization Workspace`**. Point to the new proof row in the left panel. On the right panel (**`Enterprise API Key & Rate-Limit Tester`**), enter an organization name (for example, `Acme Financial Corp`), select **`Enterprise`** under Plan, click **`Generate Scoped API Key`**, and click **`Test Authenticated Usage Check`**. | "Here is the enterprise control plane. The proof we just ran is already recorded in the persistent Live Proof Ledger. On the right, an administrator can mint an organization-scoped Enterprise `API` key in two seconds—shown once on creation—and verify live authenticated usage and rate limits immediately." | The newly run proof appears in the **Live Proof Ledger**; a newly minted `Enterprise` `API` key displays once with a **Copy** button; clicking **Test Authenticated Usage Check** returns live authenticated organization quota and usage telemetry. |

---

## 5. 30-Day Design-Partner Pilot Playbook

This 4-week rollout lets an engineering team measure real bug catches and saved review hours on one production repository without slowing down daily software releases.

### Week 1 — Read-Only Installation on 1 Repository (Zero Disruption)
- **Goal:** Establish a baseline measurement without blocking any developer merges.
- **Checklist:**
  - [ ] Select `1` high-value repository (such as a payment ledger, billing service, authentication handler, or queue worker in Python, TypeScript, Rust, Go, or Solidity).
  - [ ] Add one line (`uses: proofgate-labs/proofgate-action@v1`) in read-only observation mode to the repository's GitHub workflow.
  - [ ] Run an initial baseline scan across recent proposed code changes to record: (a) AI shortcut bypasses (`# type: ignore`, `@ts-ignore`, `as any`, `assert True`, `unsafe {`), (b) 64-bit arithmetic overflows or negative-value edge cases, and (c) average baseline proof runtime and cache hit rate.
  - [ ] Hold a 20-minute Week 1 readout with the engineering lead to review the baseline findings.

### Week 2 — Enable Automatic Repair Comments
- **Goal:** Save senior engineer review time by attaching proved repairs directly inside code review threads.
- **Checklist:**
  - [ ] Turn on ProofGate's automatic repair comments on proposed code changes in the pilot repository.
  - [ ] Configure plain-English rule summaries so human reviewers inspect the short proved rule list instead of manually tracing every line of arithmetic.
  - [ ] Track how many failing checks are automatically repaired and re-proved before a human reviewer opens the code change.
  - [ ] Verify that unchanged functions hit the proof cache (`0.014 ms` repeat lookup) so developer wait times stay near zero.

### Week 3 — Generate the First Signed `SOC 2` Compliance Receipt
- **Goal:** Give security and compliance leads verifiable audit evidence from real production code.
- **Checklist:**
  - [ ] Run ProofGate's release receipt generator on a real release candidate to hash and cryptographically sign the release files (`13` signed release files in the reference bundle).
  - [ ] Export the signed `SOC 2` `JSON` audit bundle and share a live `/proof/<id>` verification permalink with the company's Head of Security or compliance auditor.
  - [ ] Optional for infrastructure/fintech pilots: run one fixed-time chip timing audit (`117 ms` per `5,000` runs) on a secret-handling binary and one multi-server crash simulation (`50,000` events in `257 ms`).
  - [ ] Confirm that the signed `JSON` receipt satisfies the internal audit team's evidence format.

### Week 4 — Scorecard Review & Paid Plan Conversion
- **Goal:** Review hard measured results and convert the pilot to a paid Team or Enterprise subscription.
- **Checklist:**
  - [ ] Compile the **30-Day Pilot Scorecard** with four concrete numbers:
    1. **Hidden bugs and shortcut bypasses caught** before reaching live customer software.
    2. **Automatic proved repairs accepted** by developers.
    3. **Senior engineer review hours saved** per week across AI-written code changes.
    4. **Signed `SOC 2` release receipts generated** and accepted by security/compliance.
  - [ ] Present the scorecard to the Vice President of Engineering and Head of Application Security.
  - [ ] Select the production subscription tier:
    - **Team Plan (`$49` per developer per month):** Expand from `1` repository to all private team repositories with shared proof caching and auto-repair comments.
    - **Enterprise Plan (`$149` per developer per month):** Add organization-scoped `API` keys, private-cloud or dedicated isolation, `SOC 2` audit archive retention, and dedicated onboarding support.
  - [ ] Sign order form and schedule Week 5 multi-repository expansion.

---

## 6. Data Room Index

All supporting technical documents, exported Portable Document Format (`PDF`) decks, market research, and deployment guides are linked below.

### Exported Executive & Technical PDFs (`exports/`)
- [ProofGate Investor Pitch Deck — 13 Slides (PDF)](../exports/ProofGate_Investor_Pitch_13_Slides.pdf)
- [ProofGate Keynote Presentation — 17 Slides (PDF)](../exports/ProofGate_Keynote_17_Slides.pdf)
- [ProofGate Platform & Production Solution Blueprint (PDF)](../exports/ProofGate_Solution_Blueprint.pdf)
- [ProofGate Technical Whitepaper (PDF)](../exports/ProofGate_Whitepaper.pdf)

### Core Markdown Source Documents
- [ProofGate Technical Whitepaper (`WHITEPAPER.md`)](../academy/WHITEPAPER.md)
- [ProofGate Platform & Production Solution Blueprint (`SOLUTION_BLUEPRINT.md`)](../academy/SOLUTION_BLUEPRINT.md)
- [State-of-the-Art Research & Startup Market Map (`SOTA_RESEARCH_AND_STARTUPS.md`)](./SOTA_RESEARCH_AND_STARTUPS.md)
- [GitHub App & Production Deploy Guide (`GITHUB_APP_AND_DEPLOY_GUIDE.md`)](./GITHUB_APP_AND_DEPLOY_GUIDE.md)
- [Investor & Enterprise Pitch Deck Source (`PITCH_DECK.md`)](../launch/proofgate-suite/PITCH_DECK.md)
