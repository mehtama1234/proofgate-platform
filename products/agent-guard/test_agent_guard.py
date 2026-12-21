#!/usr/bin/env python3
"""End-to-end verification suite for AgentGuard (Z3 policy soundness + loophole catch + hash-chained firewall)."""
import json
import random
from pathlib import Path
from agent_guard import AgentAction, HashChainedFirewall, prove_policy_soundness


def main():
    # 1. Hardened production policy MUST prove 4/4 global invariants (0 bypasses)
    sound = prove_policy_soundness(inject_sanctions_loophole=False)
    assert sound["verdict"] == "SOUND" and sound["invariants_proved"] == "4/4", sound

    # 2. Buggy policy with admin override loophole MUST be caught by Z3 with concrete exploit
    buggy = prove_policy_soundness(inject_sanctions_loophole=True)
    assert buggy["verdict"] == "UNSAFE_LOOPHOLE"
    sanctions_fail = next(r for r in buggy["results"] if r["invariant"] == "INV_NEVER_SANCTIONED")
    assert (not sanctions_fail["proved"]) and sanctions_fail["exploit"]["is_sanctioned"] == "True"

    # 3. Runtime Action Firewall: 1,000 randomized AI agent calls + hash-chain tamper detection
    fw = HashChainedFirewall()
    rng = random.Random(20261219)
    allowed, denied = 0, 0
    for idx in range(1000):
        act = AgentAction(
            agent_id=f"agent-{idx % 7}",
            role=rng.choice(["assistant", "treasury_bot", "admin_bot"]),
            tool="transfer_funds",
            amount=rng.randint(0, 25_000),
            daily_spent=rng.randint(0, 40_000),
            daily_limit=50_000,
            mfa_verified=rng.choice([True, False]),
            is_sanctioned=(rng.random() < 0.15),
        )
        res = fw.evaluate(act)
        if res["decision"] == "ALLOW":
            allowed += 1
            assert not act.is_sanctioned
            assert act.role != "assistant"
            assert act.amount <= 10_000 or act.mfa_verified
            assert act.daily_spent + act.amount <= act.daily_limit
        else:
            denied += 1

    assert fw.verify_ledger_integrity() is True

    # Tamper 1 field in ledger entry #500 -> integrity check MUST fail!
    fw.ledger[500]["decision"] = "ALLOW" if fw.ledger[500]["decision"] == "DENY" else "DENY"
    assert fw.verify_ledger_integrity() is False

    summary = {
        "hardened_policy": sound,
        "loophole_policy_caught": {
            "verdict": buggy["verdict"],
            "exploit": sanctions_fail["exploit"],
        },
        "runtime_firewall": {
            "actions_evaluated": 1000,
            "allowed": allowed,
            "denied": denied,
            "hash_chain_tamper_caught": True,
        },
    }
    Path(__file__).with_name("agent_guard_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
