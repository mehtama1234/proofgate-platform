# Skill Directory

This folder packages the reusable **Proof-Driven AI Coding** agent skill distilled from Anthropic's Rattle and AnTT research preview.

## Files

| File | Purpose |
| --- | --- |
| [`SKILL.md`](SKILL.md) | Repository mirror and pointer for the `proof-driven-ai-coding` skill. Declares the skill's YAML frontmatter (`name` and `description`) and references the full global installation at `C:\Users\mehta\.gemini\config\skills\proof-driven-ai-coding\SKILL.md`. |

## What the Skill Teaches Agents

When loaded by Antigravity or another coding agent, the `proof-driven-ai-coding` skill enforces a contract-first workflow for high-assurance code:

1. **Write formal contracts first** (`requires` preconditions and `ensures` postconditions) before writing implementation code.
2. **Verify against a mathematical solver or proof checker** (such as Z3, AnTT, Verus, Kani, or Lean) rather than relying only on example-based unit tests.
3. **Run adversarial mutation checks** to confirm that the specification catches intentionally broken implementations instead of passing trivially.
4. **Loop on counterexamples** until every safety bound and postcondition holds universally.

## Installing in Another Repository

To enable this skill for coding agents working in any other repository, copy the full `SKILL.md` into that project at:

```text
.agents/skills/proof-driven-ai-coding/SKILL.md
```
