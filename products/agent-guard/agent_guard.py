#!/usr/bin/env python3
"""
AgentGuard — Formal Z3 Policy Prover & Runtime Action Firewall for Autonomous AI Agents (Horizon 3).

Inspired by AWS Cedar + Bedrock Automated Reasoning Checks:
  1. Static Policy Soundness Prover (Z3):
     Proves global security invariants over an enterprise agent policy BEFORE deployment:
       - INV_1: No AI agent can EVER transfer > $10,000 without `mfa_verified == True`.
       - INV_2: No AI agent can EVER transfer to a sanctioned destination (`is_sanctioned == True`),
                even with an admin/override role.
       - INV_3: No transfer can EVER cause `daily_spent + amount > daily_limit`.
     If a misconfigured policy introduces a loophole (e.g., an overly broad override rule),
     Z3 immediately synthesizes a concrete exploit counterexample!
  2. Runtime Action Firewall + Tamper-Evident Hash-Chained Audit Ledger:
     Evaluates live AI agent tool calls in sub-millisecond time (`ALLOW` / `DENY`) and appends
     each decision to a SHA-256 hash-chained audit log.
"""

import hashlib
import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import z3


@dataclass
class AgentAction:
    agent_id: str
    role: str           # "assistant" | "treasury_bot" | "admin_bot"
    tool: str           # "transfer_funds"
    amount: int         # USD whole dollars
    daily_spent: int
    daily_limit: int
    mfa_verified: bool
    is_sanctioned: bool


def prove_policy_soundness(*, inject_sanctions_loophole: bool = False) -> Dict[str, Any]:
    """
    Formally verifies that our AI Agent Policy satisfies 3 enterprise security invariants
    for ALL possible agent states (Z3 UNSAT).
    """
    t0 = time.perf_counter()
    # Role enum: 0 = assistant, 1 = treasury_bot, 2 = admin_bot
    role = z3.Int("role")
    amount, daily_spent, daily_limit = z3.Ints("amount daily_spent daily_limit")
    mfa, sanctioned = z3.Bools("mfa_verified is_sanctioned")

    domain = z3.And(
        role >= 0, role <= 2,
        amount >= 0, amount <= 10_000_000,
        daily_spent >= 0, daily_limit >= 0, daily_limit <= 10_000_000,
    )

    # Policy rules:
    #   Rule 1 (Standard allow): treasury_bot or admin_bot, amount > 0, within daily limit,
    #                            not sanctioned, and (amount <= 10_000 OR mfa_verified)
    base_allow = z3.And(
        z3.Or(role == 1, role == 2),
        amount > 0,
        daily_spent + amount <= daily_limit,
        z3.Not(sanctioned),
        z3.Or(amount <= 10_000, mfa),
    )

    if inject_sanctions_loophole:
        # BUGGY POLICY: someone added an "admin_bot emergency override" that forgot `Not(sanctioned)`!
        admin_override = z3.And(role == 2, mfa, amount > 0, daily_spent + amount <= daily_limit)
        policy_allows = z3.Or(base_allow, admin_override)
    else:
        policy_allows = base_allow

    invariants = [
        ("INV_NO_HIGH_VALUE_WITHOUT_MFA", z3.Implies(policy_allows, z3.Or(amount <= 10_000, mfa))),
        ("INV_NEVER_SANCTIONED", z3.Implies(policy_allows, z3.Not(sanctioned))),
        ("INV_DAILY_LIMIT_RESPECTED", z3.Implies(policy_allows, daily_spent + amount <= daily_limit)),
        ("INV_ASSISTANT_CANNOT_TRANSFER", z3.Implies(policy_allows, role != 0)),
    ]

    results = []
    all_ok = True
    for name, inv in invariants:
        s = z3.Solver()
        s.add(domain, z3.Not(inv))
        r = s.check()
        if r == z3.unsat:
            results.append({"invariant": name, "status": "PROVED (0 BYPASSES)", "proved": True, "exploit": None})
        else:
            all_ok = False
            m = s.model()
            role_names = {0: "assistant", 1: "treasury_bot", 2: "admin_bot"}
            exploit = {
                "role": role_names.get(m.evaluate(role, model_completion=True).as_long(), "?"),
                "amount": str(m.evaluate(amount, model_completion=True)),
                "daily_spent": str(m.evaluate(daily_spent, model_completion=True)),
                "daily_limit": str(m.evaluate(daily_limit, model_completion=True)),
                "mfa_verified": str(m.evaluate(mfa, model_completion=True)),
                "is_sanctioned": str(m.evaluate(sanctioned, model_completion=True)),
            }
            results.append({"invariant": name, "status": "LOOPHOLE DETECTED", "proved": False, "exploit": exploit})

    return {
        "policy_mode": "BUGGY_WITH_OVERRIDE_LOOPHOLE" if inject_sanctions_loophole else "HARDENED_PRODUCTION",
        "verdict": "SOUND" if all_ok else "UNSAFE_LOOPHOLE",
        "invariants_proved": f"{sum(1 for x in results if x['proved'])}/{len(results)}",
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        "results": results,
    }


class HashChainedFirewall:
    """Sub-millisecond runtime AI agent firewall with a tamper-evident SHA-256 hash chain."""

    def __init__(self):
        self.ledger: List[Dict[str, Any]] = []
        self.prev_hash = "0" * 64

    def evaluate(self, action: AgentAction) -> Dict[str, Any]:
        reasons: List[str] = []
        if action.role not in ("treasury_bot", "admin_bot"):
            reasons.append(f"Role `{action.role}` is not authorized to invoke `transfer_funds`.")
        if action.amount <= 0:
            reasons.append("Transfer amount must be strictly positive.")
        if action.is_sanctioned:
            reasons.append("Destination is on sanctions list (absolute deny).")
        if action.amount > 10_000 and not action.mfa_verified:
            reasons.append("Transfers above $10,000 require human MFA approval.")
        if action.daily_spent + action.amount > action.daily_limit:
            reasons.append(f"Exceeds daily limit (${action.daily_spent + action.amount} > ${action.daily_limit}).")

        decision = "ALLOW" if not reasons else "DENY"
        entry = {
            "seq": len(self.ledger) + 1,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "action": asdict(action),
            "decision": decision,
            "reasons": reasons,
            "prev_hash": self.prev_hash,
        }
        entry_hash = hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()
        entry["entry_hash"] = entry_hash
        self.prev_hash = entry_hash
        self.ledger.append(entry)
        return entry

    def verify_ledger_integrity(self) -> bool:
        prev = "0" * 64
        for entry in self.ledger:
            if entry["prev_hash"] != prev:
                return False
            copy = {k: v for k, v in entry.items() if k != "entry_hash"}
            expected = hashlib.sha256(json.dumps(copy, sort_keys=True).encode("utf-8")).hexdigest()
            if expected != entry["entry_hash"]:
                return False
            prev = expected
        return True
