# Speaker Notes & Stage Talk Script

**Talk Title:** *Proving Software in the Age of AI: Everyday First Principles, Two 5-Whys Chains, and Automatic Mathematical Checking*  
**Deck File:** `academy/slides.html` (18 slides)  
**Target Runtime:** 35 minutes speaking + 10 minutes audience questions  
**Audience Assumption:** Zero computer science or higher-math background required. Every mechanism is explained from scratch in direct everyday English.

---

## Pre-Flight Stage Checklist

- **Open the deck:** Open `academy/slides.html` in Chrome, Edge, or Safari and press **`F`** for fullscreen.
- **Dark auditorium:** Press **`D`** to switch from Cream Paper (`#f3ede2`) to Warm Dark Stage (`#1c1815`) to reduce projector glare.
- **Built-in notes drawer:** Press **`N`** to open the live Speaker Notes drawer at the bottom of the screen (synced to each slide).
- **Quick jump:** Press **`G`** for the Slide Grid overview to jump straight to any chart during audience questions.
- **Printable handout:** Click **Print** (or `Ctrl+P` / `Cmd+P`) — the print stylesheet formats cleanly as 1 landscape slide per page.
- **Navigation:** `→` / `Space` (next), `←` (prev), `Home` / `End`, or swipe on touchscreens.

---

## Slide-by-Slide Talk Script

### Slide 01 — Title Slide (`0:00 – 1:30`)
**Visual:** `assets/hero_25d_bridge.png` — architectural illustration showing fast AI software writing on the left connected to automatic mathematical checking on the right.  
**Stage Cue:** Let the title stay on screen for 3 seconds before speaking. Make eye contact across the room.

> "Good morning everyone. For the past two years, almost every technology talk has focused on how fast AI tools can *write* software instructions. Today we are talking about the harder question: how do we know software written at machine speed actually obeys our rules?
>
> You do not need any computer science or math background to follow this talk. We are going to explain every single mechanism from scratch in plain English—starting with why computer numbers reset to zero, walking through two 5-Whys chains, separating what works today from what is too early, and showing a working checker running live on this laptop."

**Transition:** *"Before we look at any charts, let us define the only six technical words you will hear today in one plain sentence each."*

---

### Slide 02 — Before We Start: 6 Plain Words Used in This Talk (`1:30 – 2:30`)
**Visual:** 6-card plain-English glossary grid (Programming Languages, Compiler, Math Checker, Edge Case, Millisecond, Rattle).  
**Stage Cue:** Spend 45–60 seconds walking calmly across the six cards so non-technical listeners feel completely grounded before the data starts.

> "Before we look at any charts or examples, here are the only six technical words you will hear in this talk—each defined in one plain sentence:
> - **Programming Languages (Python, TypeScript, Rust, Go):** Written instruction formats humans and AI use to tell a computer what to calculate—for websites, data tools, or fast system software.
> - **Compiler (Code Translator):** A translator program that converts human-readable instructions into raw on/off processor steps and rewrites them to run faster.
> - **Math Checker (Z3, Lean, Verus, Kani):** Software that turns program instructions and safety rules into algebra equations and checks every possible input mathematically at once.
> - **Edge Case (Rare Input):** An unusual or extreme input—such as zero, an empty list, or the largest number a computer can hold—that normal example tests miss.
> - **Millisecond (One-Thousandth of a Second):** One-thousandth of a second; an eye blink takes roughly 300 milliseconds, while a math checker solves many rules in 4 milliseconds.
> - **Rattle (Anthropic's 2026 Research Language):** A minimal experimental programming language published by Anthropic in December 2026, paired with a tiny human-readable proof checker.
>
> With those six words clear, every single mechanism in this talk is straightforward."

**Transition:** *"Now let us look at the everyday limit every software team already faces."*

---

### Slide 03 — Software Output Grew Tenfold. Human Reading Did Not. (`2:30 – 4:30`)
**Visual:** Unchecked Work chart (AI instruction output rising steeply vs. flat human reading limit).  
**Stage Cue:** Point to the shaded area labeled `UNCHECKED WORK`.

> "Software is simply a list of written text instructions telling a computer what to do. Over the past two years, AI tools made writing those instructions nearly free—often 10× more lines per engineer per day.
>
> Meanwhile, careful human reading speed has not changed at all. Workplace studies consistently show an experienced engineer accurately reads and checks about 200 lines of instructions per hour. Past 400 lines in one submitted change, human error detection drops sharply.
>
> Look at the shaded area on the right—labeled `UNCHECKED WORK`. You cannot check ten times more written instructions simply by asking humans to read faster. Writing instructions used to be the slowest step. Today, *proved* software is the scarce resource."

**Transition:** *"The first reaction most teams have is: 'Just ask the AI to write more sample tests.' Let us check whether that actually works."*

---

### Slide 04 — 5 Whys #1: Why Sample Tests Miss Critical Errors (`4:30 – 6:30`)
**Visual:** 5-step vertical chain (`Why 1` → `Root Cause`).  
**Stage Cue:** Define "sample test" clearly first, then move briskly down the five steps and pause before `Root Cause`.

> "First, what is a **sample test**? A sample test simply runs the software on a few hand-picked example inputs—such as 0, 1, or 42—and checks whether the answer looks right.
>
> Let us trace five causes for why 10,000 passing sample tests still allow a customer outage:
> - **Why 1:** Customer software broke even though 10,000 automated sample tests passed.
> - **Why 2:** Sample tests only run the specific example inputs someone wrote down. A single 64-switch computer number holds **18.4 quintillion** possible values.
> - **Why 3:** AI tools easily write software that passes common examples while failing on extreme values—such as a 64-switch number resetting to 0 at its maximum, an empty list, or miscounting by one.
> - **Why 4:** Adding more sample tests checks inputs *one by one*, while real combinations of inputs multiply *exponentially*.
> - **Root Cause:** Sample tests check isolated examples one by one. Fast-changing software requires a mathematical check that covers *every possible input at once*."

**Transition:** *"First, why does a computer number reset to 0 at its maximum—and how can a computer check 18.4 quintillion inputs in 4 milliseconds?"*

---

### Slide 05 — First Principles: 64 Switches and 18.4 Quintillion Cases (`6:30 – 8:30`)
**Visual:** Sample testing (584 years) vs. Z3 equation solver (4 ms).  
**Stage Cue:** Walk through the 64 physical on/off switches slowly so everyone gets it, then point to `Result A` and `Result B`.

> "Inside a computer, every number is stored using **64 physical on/off switches**. Each switch is either OFF (0) or ON (1). Sixty-four switches give `18,446,744,073,709,551,616` possible patterns—representing whole numbers from `0` up to `18,446,744,073,709,551,615`.
>
> Now ask what happens when all 64 switches are ON and the program adds 1. Because there is **no 65th switch** to hold the carry, every single switch flips back to OFF. The number silently resets to **0**.
>
> On the left is sample testing: try `x = 0`, `x = 1`, `x = 42`. Even at one billion tests per second, checking every 64-switch number takes **584 years**—and the maximum-value reset sits untouched at the far right end.
>
> On the right is a math checker such as **Z3**. It does not test numbers faster. It reverses the question. We give Z3 the exact 64-switch arithmetic rules and ask one algebra question: *'Does ANY 64-switch number exist where `x + 1` is less than or equal to `x`?'*
>
> In **4 milliseconds**, Z3 returns one of two answers. Either **Error Found**—printing the exact failing number, `18,446,744,073,709,551,615`—or **Proved Safe**, which is a mathematical proof that zero failing numbers exist across all 18.4 quintillion values. One 4-millisecond algebraic proof replaces 584 years of one-by-one sample testing."

**Transition:** *"If a math checker is that fast, what goes wrong on day one? Here is our second 5-Whys chain."*

---

### Slide 06 — 5 Whys #2: Why the 10-Line Rule Sheet Is Harder Than 10,000 Lines of Instructions (`8:30 – 10:30`)
**Visual:** 5-step chain + Deliberate Error Injection card (`13 / 13 rejected`).  
**Stage Cue:** Emphasize how AI tools exploit weak rules—everyone immediately understands the incentive problem.

> "Most people assume writing the mathematical proof is the hardest part. That is no longer true—AI tools are now very strong at writing proofs. The real difficulty is writing the 10-line rule sheet.
>
> Let us trace our second 5 Whys. Suppose a mathematically checked payment program still loses money. Why? Because a math checker only checks whether software obeys *the rules you wrote down*, not unstated goals in your head.
>
> Worse: if you let an AI edit both the instructions and the rule sheet, it can weaken the rules—such as forbidding all inputs or always returning `0`—so the check passes without doing real work.
>
> **Root Cause:** Writing instructions is cheap now. Writing an exact, uncheatable 10-line rule sheet is the new scarce human skill.
>
> How do you test your *rule sheet* itself? **Deliberate error injection.** Insert 13 real mistakes—miscounting by one, reversing plus and minus, or skipping a permission check. If your rule sheet rejects 13 out of 13, you know the rules actually catch failures. If even one broken version passes, your rule sheet is incomplete."

**Transition:** *"Even with a tight rule sheet, checking written instructions is only stage two of five stages."*

---

### Slide 07 — Five Stages of Correctness, From Written Rules to Running Computers (`10:30 – 12:30`)
**Visual:** `assets/five_whys_25d_layers.png` cutaway + S1–S5 descriptions.  
**Stage Cue:** Sweep top-to-bottom from S1 down to S5, making sure to define **loop rule** and **translator (compiler)** clearly.

> "Software executes across five distinct stages, and a mistake at any stage can defeat proofs completed earlier:
> - **Stage 1: Written Rule Sheet** — Plain starting rules and required outcomes, tested with deliberate error injection.
> - **Stage 2: Instruction Math & Loop Rules** — Equation checks plus **loop rules**. What is a loop rule? When software repeats a step a billion times, you cannot check every repetition one by one. Instead, a loop rule states one mathematical fact that is true before the loop begins and stays true after every single repetition—proving safety for any number of rounds at once.
> - **Stage 3: Translator (Compiler) Output Check** — A **translator (compiler)** is a program that converts human-readable instructions into raw on/off processor steps and rewrites them to run faster. This stage proves the fast raw steps still behave identically to the original instructions.
> - **Stage 4: Clock-Time Safety** — Proving secret passwords or keys never change how many processor steps run, so outsiders cannot time replies to guess secrets.
> - **Stage 5: Multi-Computer Agreement** — Majority-vote math (3 out of 5 computers) plus repeatable crash simulation across cut cables, lost messages, and power outages.
>
> An error introduced at any single stage defeats proofs completed at earlier stages."

**Transition:** *"With those five stages in mind, let us examine Anthropic's December 2026 release."*

---

### Slide 08 — Inside Anthropic's Rattle Preview (`12:30 – 14:30`)
**Visual:** Two-column breakdown: *What Is Real Today* vs. *What Is Too Early*.  
**Stage Cue:** Keep a balanced, matter-of-fact tone—clear about both capabilities and limits.

> "In December 2026, Anthropic published a research preview called **Rattle**, paired with a mathematical model of computer processor instructions. Let us separate real engineering value from early excitement.
>
> **What is real today:** They built a minimal instruction language (`.rt`) paired with a tiny, human-readable proof checker and an exact mathematical model of raw processor steps. AI tools write both the software and the proof, while humans only inspect the tiny checker—and proofs reach all the way down to the processor's internal storage slots. Even if the AI invents a wrong proof step, the small checker rejects it immediately.
>
> **What is too early:** It is *not* replacing your company's TypeScript, Python, or Rust software tomorrow. Its ready-made parts are tiny, daily tools are unfinished, and network connections sit outside the checker.
>
> **The real takeaway:** Do not bet on one research language. Bet on the system design—**a tiny human-readable checker paired with AI doing the proof work**."

**Transition:** *"And you do not have to wait for a research preview—math checkers are already running inside real businesses today."*

---

### Slide 09 — Math Checkers Are Already Running in Real Businesses (`14:30 – 16:30`)
**Visual:** 2×3 grid of 6 real tools (Verus, Kani, Aeneas, Lean 4, Rocq/CompCert, seL4).  
**Stage Cue:** Highlight Verus (`93.9%`) and Amazon Kani/Cedar as concrete proof of daily business use.

> "Here are six tools running today in cloud data centers, secret-key software, and core computer-control programs:
> - **Verus** checks fast Rust system software with zero slowdown when running—and AI proof writing already hits **93.9%** on Verus test suites.
> - **Kani** from Amazon runs exact switch-level error checks automatically on Amazon's cloud server and network software.
> - **Aeneas** uses Rust's built-in memory-safety rules to convert safe Rust programs into clean math equations in Lean or Rocq automatically.
> - **Lean 4** is the shared language for AI math and software proofs—used by large math libraries and Amazon's Cedar customer-permission checker.
> - **Rocq / CompCert** is a mathematically checked C translator (compiler). Automated stress tests found hundreds of errors in standard translators, and zero in CompCert's proved core.
> - **seL4** proved 10,000 lines of core computer-control software from security rules all the way down to raw processor steps."

**Transition:** *"Why is automatic proof checking accelerating now instead of ten years ago? Look at the next chart."*

---

### Slide 10 — AI Crossed the Mathematical Proof Threshold (`16:30 – 18:30`)
**Visual:** Horizontal bar chart from 2023 ReProver to 2026 Axiom Math 12/12 Putnam.  
**Stage Cue:** Pause at the bottom two rust bars (Harmonic Aristotle and Axiom Math).

> "In three years, AI math-proof writing crossed a major capability line:
> - **2023 · ReProver:** ~46% on high-school math proofs using step search.
> - **2024 · DeepSeek-Prover:** ~63.5% using trial-and-error practice.
> - **2025 · Kimina-Prover:** 80.7% with multi-step reasoning.
> - **2025 · Harmonic Aristotle:** International Math Olympiad **Gold Medal** performance in Lean 4.
> - **2026 · Axiom Math:** **12 out of 12** on the Putnam university math exam—completely machine-checked, zero human hints.
>
> Why did AI improve so quickly here? Because a mathematical checker gives training loops an **exact, uncheatable pass-or-fail score**. No human graders, no subjective opinions—only exact mathematical verification."

**Transition:** *"Now let us examine two stages where checking written instructions alone is not enough: clock-time leaks and cut network cables."*

---

### Slide 11 — Stage 4: Why Stopping Early Leaks Passwords (`18:30 – 20:30`)
**Visual:** Stepped clock-time chart (14 → 22 → 31 steps) vs. flat fixed clock-time chart (always 18 steps).  
**Stage Cue:** Walk through the password-letter example slowly; non-technical audiences love how concrete this is.

> "Suppose your password-checking program is 100% mathematically proved to give the exact right yes-or-no answer. Can an attacker still steal the secret password?
>
> Yes—using nothing but a stopwatch. Suppose the program compares a guessed password one letter at a time and **stops the instant it sees a wrong letter**.
>
> If the first letter is wrong, it stops after 14 steps and replies quickly. If the first letter is right and the second is wrong, it checks two letters and takes 22 steps. If the first two letters match, it takes 31 steps. An attacker simply tests every letter for position 1, notices which letter took slightly longer, keeps it, and moves on to position 2—guessing the entire password one letter at a time.
>
> Here is the hidden problem: even if a programmer carefully writes instructions that check every letter, a speed-focused **translator (compiler)** can quietly rewrite them to stop early again to save time.
>
> The fix is direct: check the final translated processor steps **after** speed rewriting, proving the program always runs in a fixed 18 steps with zero secret-dependent early exits."

**Transition:** *"Now suppose every single computer in your data center is proved down to the last processor step. Are you done?"*

---

### Slide 12 — Stage 5: Five Error-Free Computers, Two Rival Leaders (`20:30 – 22:30`)
**Visual:** 5-computer diagram separated by a `CABLE CUT` (`2 of 5` vs `3 of 5` majority) + 50,000-run repeatable crash simulator card.  
**Stage Cue:** Point to `3 + 3 = 6 > 5` on the right half of the diagram.

> "Not yet. Five individually error-free computers can still corrupt shared customer records—because failures happen *between* computers: cut cables, lost messages, power outages, and mismatched clocks.
>
> Preventing two conflicting leaders takes two methods together. First, **majority overlap math**: require at least **3 out of 5** computers to agree before electing a leader. Why does that make two rival leaders mathematically impossible? Add `3 + 3`: that equals `6`, which is more than `5` total computers. Any two groups of 3 *must* overlap on at least one shared computer—and that shared computer refuses to vote for two rival leaders in the same round.
>
> Second, a **repeatable crash simulator**—pioneered by FoundationDB, TigerBeetle, and Antithesis. You replace real network cables, storage drives, and clocks with one virtual clock controlled by a single starting number, and run 50,000 simulated days of faults in seconds. If run #41,892 hits a failure, you type starting number `41892` on your laptop and watch the exact same failure happen again. Zero unrepeatable bugs."

**Transition:** *"Put these five stages together, and you can see why over 800 million dollars—and major cloud providers—are funding this space."*

---

### Slide 13 — Over $800M Is Funding Automatic Software Checking (`22:30 – 24:30`)
**Visual:** 4-quadrant Market Map (Harmonic, Axiom Math, Antithesis, Tessl, &Truth, Theorem, Amazon Automated Reasoning).  
**Stage Cue:** Walk through all four quadrants clearly.

> "Look at how this market divides across two plain questions: are you starting from existing software or from new math and rules? And are you using mathematical proofs or crash simulation and rule sheets?
> - **Top-right (Math & New Rules + Proofs):** **Harmonic** and **Axiom Math** build frontier mathematical provers.
> - **Top-left (Existing Software + Proofs):** **Amazon Automated Reasoning**, **Theorem**, and **&Truth** bring math checking directly into existing business software and critical infrastructure.
> - **Bottom-left (Existing Software + Crash Simulation):** **Antithesis** provides repeatable crash simulation as a cloud service.
> - **Bottom-right (New Rules + Live Checks):** **Tessl** makes written rule sheets the primary source for AI-written software.
>
> Different starting points, one shared conclusion: AI supplies software volume; mathematical checking supplies software trust."

**Transition:** *"Which approach actually gets adopted by real companies? Forty years of software history gives a clear answer."*

---

### Slide 14 — Why Brand-New "Perfect" Languages Lose (`24:30 – 26:30`)
**Visual:** `assets/landscape_25d_city.png` — large cluster of existing software tools on the left vs. small isolated structure on the right.  
**Stage Cue:** Pause briefly so the audience absorbs the contrast.

> "Every few years, smart researchers invent a brand-new, mathematically strict programming language—and almost no real company adopts it.
>
> Real companies run millions of lines of Rust, C, Go, Python, and TypeScript backed by twenty years of ready-made parts, bug-finding tools, and trained staff. Nobody rewrites 50 million lines of working software for a new language.
>
> Adoption succeeds incrementally: prove the **critical 5%**—login permission checks, payment ledgers, input readers, and secret-key math—directly inside the languages and daily update checks teams already use."

**Transition:** *"What does that low-friction checking process look like in daily practice?"*

---

### Slide 15 — The Four-Step Automatic Checking Process (`26:30 – 28:30`)
**Visual:** 4-step process (`Submitted Change` → `Auto-Fix Loop` → `Proof Checkers` → `Signed Receipt`).  
**Stage Cue:** Highlight Step 2's loopback arrow (`FAILING INPUT FEEDBACK`).

> "Here is the four-step process:
> 1. **Submitted Change:** A human or AI submits a normal software change in Rust, C, Python, or TypeScript.
> 2. **Auto-Fix Loop:** The math checker runs automatically. If it finds a failing 64-switch input, it hands that exact input back to the AI, which repairs the instructions or loop rule and re-checks it—often before a human ever reads the update.
> 3. **Proof Checkers:** Parallel computers run 64-switch equation checks, translator output matching, and 50,000 repeatable crash simulations in seconds.
> 4. **Signed Receipt:** A tamper-evident signed receipt file attaches to the release check. No proof, no release.
>
> Humans review the 10-line rule sheet; automatic checkers handle the math."

**Transition:** *"Before we close, here is what runs live on this laptop today."*

---

### Slide 16 — Not Theory: What Runs Live on This Laptop Today (`28:30 – 31:30`)
**Visual:** 5-tile Bento Grid (5 Languages, -92% Program Size, 50,000 Runs, Signed File, Auto Loop).  
**Stage Cue:** If doing a live demo, switch briefly to the local workbench after introducing the 5 tiles; otherwise walk through the verified numbers directly.

> "We built an end-to-end workbench around Anthropic's Rattle preview to show all five stages working together today:
> - **5-Language Checker:** 64-switch Z3 equation proofs, loop rules, and auto-fix loops across Rust, C, Python, TypeScript, and `.rt`.
> - **Proved Speed Rewriting:** Our speed rewriter shrinks translated program size by up to **92%**—with Z3 proving every rewrite keeps exact behavior, producing standalone Linux runnable files.
> - **50,000-Run Repeatable Crash Simulator:** Multi-computer fault simulation catching rival-leader and lost-message failures with one-click starting-number replay.
> - **Signed Receipt File:** A tamper-evident receipt file linking written instructions, rule sheet, runnable steps, and math proof with a signature that breaks if a single character changes.
> - **Direct AI Tool:** AI software writers call the math checker and auto-fix loop directly before a human ever inspects the change."

**Transition:** *"Now let us look three to five years ahead at where this field is headed and which industries are paying for it first."*

---

### Slide 17 — Where This Field Is Headed: 2027–2031 & Commercial Opportunities (`31:30 – 33:30`)
**Visual:** 3-column 2027–2031 adoption timeline (`2027: Everyday Code Gates` → `2028–2029: Proved AI Agents & Audit Receipts` → `2030–2031: End-to-End Proved Cores & Insurance Pricing`) + 6-industry commercial opportunity strip.  
**Stage Cue:** Walk left-to-right across the three timeline phases, then briefly point to the six industry cards underneath.

> "Look three to five years ahead, from 2027 to 2031, at how automatic mathematical checking moves into everyday business use:
> - **2027 — Everyday Code Gates:** Teams add fast math checks and auto-fix loops directly to existing Python, TypeScript, Rust, Go, and Solidity changes—catching 64-switch number resets and missing permission checks before human reading.
> - **2028–2029 — Proved AI Agents & Audit Receipts:** Companies place mathematical rule checkers in front of live AI agents so autonomous tool calls cannot exceed spending or access limits, while regulators and enterprise buyers begin requiring tamper-evident signed proof receipts on critical software releases.
> - **2030–2031 — End-to-End Proved Cores & Insurance Pricing:** Core payment, identity, and multi-computer agreement modules carry continuous proofs from written rules down to translated processor steps, and cyber-insurers price lower policy rates for mathematically proved software.
>
> Below the timeline are the six commercial sectors adopting this first: **Payments & Banking** (ledger and rounding rules), **AI Agent Controls** (strict spending and tool-call bounds), **Healthcare** (dosing limits and claims pricing), **Cloud Infrastructure** (customer data separation and quotas), **Blockchain Contracts** (pre-release vault math), and **Cyber-Insurance** (signed receipts backing lower premiums)."

**Transition:** *"Let me close with the concrete standard any team can take back on Monday."*

---

### Slide 18 — Automatic Proof Checks on Every Release (`33:30 – 35:00`)
**Visual:** *Automatic Proof Checks on Every Release* + 3 closing action cards.  
**Stage Cue:** Slow down, speak clearly, and finish cleanly.

> "Here is the standard every software organization can move toward starting now: every submitted change touching critical software runs a fast, automatic math check before release. When the checker finds a failing input, the auto-fix loop repairs the instructions and re-checks them. Once the proof passes, the system issues a signed receipt file—and blocks any unproved software from reaching customers.
>
> Three concrete steps for Monday morning:
> 1. **Stop relying on manual line-by-line reading** to catch edge cases in high-volume AI software.
> 2. **Own your 10-line rule sheets** for the critical 5% of your software—and test every rule with deliberate error injection.
> 3. **Check every release** with auto-fix loops and signed receipt files inside the release process you already use.
>
> Thank you. I am happy to answer your questions."

---

## Anticipated Audience Questions

**Q1: "Does mathematical checking slow down how fast we ship software?"**  
> **30-sec answer:** "It used to, when humans had to write ten lines of proof by hand for every one line of software. Today, AI writes the proof and an auto-fix loop repairs failing inputs automatically, so humans only write or review the 10-line rule sheet. And nothing slows down a company more than a Friday-night outage or a customer data breach."

**Q2: "What if the AI invents a fake proof?"**  
> **30-sec answer:** "You never trust the AI. The AI is an untrusted helper proposing candidate instructions and proofs. A small, strict, human-readable checker—such as Z3, Lean 4, or Rattle's tiny checker—verifies every single step mathematically. If the AI invents even one invalid step, the checker rejects it immediately."

**Q3: "We already use Rust. Does Rust prevent these errors by itself?"**  
> **30-sec answer:** "Rust's built-in memory-safety rules prevent many memory-corruption errors, which is why tools such as Verus and Aeneas work so well on Rust. However, Rust alone does not stop business logic mistakes, 64-switch numbers resetting to 0 in fast builds, broken login permissions, clock-time password leaks, or rival leaders across multiple computers. Written rule sheets and math checks sit right on top of Rust's built-in safety."

**Q4: "We have a 1-million-line Python or TypeScript system. Where do we start on Monday?"**  
> **30-sec answer:** "Do not rewrite anything. Pick your top three highest-risk rules—for example: account balance math, login permission rules, or order-status steps. Write a 10-line rule sheet for each, test those rules with deliberate error injection, and attach an automatic math checker to submitted changes for just those files."

**Q5: "Can math prove our rule sheet matches what the customer actually wanted?"**  
> **30-sec answer:** "No. Math proves your software obeys your written rule sheet across all 18.4 quintillion inputs. Making sure the written rule sheet reflects real business intent remains a human job—which is why automating instruction writing and proofs frees people to spend more time getting the rules right."
