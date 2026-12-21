#!/usr/bin/env python3
"""
ProofGate + AgentGuard MCP Server (`proofgate_mcp_server.py`).

A zero-dependency, Model Context Protocol (MCP 2024-11-05) JSON-RPC 2.0 server over stdio
that gives Claude Code, Cursor, Antigravity, and any MCP-compatible AI agent direct access
to our 3-Horizon formal verification platform as 6 native tools:

  1. `proofgate_verify_and_repair_ts`   — TypeScript 53-bit SafeInt Z3 verifier + CEGIS repair
  2. `proofgate_verify_and_repair_py`   — Python 64-bit u64 Z3 verifier + CEGIS repair
  3. `proofgate_verify_and_repair_rust` — Rust 64-bit u64 Z3 verifier + CEGIS repair
  4. `proofgate_compile_o3_elf`         — Rattle `.rt` -> proved O3 x86-64 bytes + Linux ELF64
  5. `agentguard_check_action`          — Runtime AI Agent Policy Firewall + SHA-256 audit ledger
  6. `proofgate_verify_attestation`     — Offline cryptographic DSSE/in-toto attestation verifier
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

LAB_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(LAB_ROOT / "products" / "proofgate"))
sys.path.insert(0, str(LAB_ROOT / "products" / "cegis-copilot"))
sys.path.insert(0, str(LAB_ROOT / "products" / "agent-guard"))
sys.path.insert(0, str(LAB_ROOT / "tools"))

import ts_cegis
import rust_cegis
import cegis_copilot
import agent_guard
import attestation
import rattle_opt_elf as opt_elf

FIREWALL = agent_guard.HashChainedFirewall()

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "proofgate_verify_and_repair_ts",
        "description": "Verify TypeScript functions with JSDoc @requires/@ensures in Z3 (53-bit SafeInt), strip @ts-ignore cheats, and auto-repair failing contracts via CEGIS.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string", "description": "TypeScript source code"}},
            "required": ["source"],
        },
    },
    {
        "name": "proofgate_verify_and_repair_py",
        "description": "Verify Python functions with @requires/@ensures in Z3 (64-bit u64) and auto-repair overflows/underflows/div-by-zero via CEGIS, returning repaired code and a 10-second plain-English rule sheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Python source code"},
                "function_name": {"type": "string", "description": "Optional function name to target"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "proofgate_verify_and_repair_rust",
        "description": "Verify Rust u64 functions with /// @requires / /// @ensures doc-contracts in Z3, strip #[allow(arithmetic_overflow)], and auto-repair via saturating_sub or minimal preconditions.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string", "description": "Rust source code"}},
            "required": ["source"],
        },
    },
    {
        "name": "proofgate_compile_o3_elf",
        "description": "Compile a Rattle `.rt` function to O3 x86-64 machine code, run Z3 Translation Validation (O3 == O0 == MIR for all 2^64 inputs), and emit a standalone Linux ELF64 executable summary.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string", "description": "Rattle `.rt` function source"}},
            "required": ["source"],
        },
    },
    {
        "name": "agentguard_check_action",
        "description": "Evaluate an autonomous AI agent's tool action against the Z3-proved AgentGuard policy firewall (MFA, sanctions, role, daily limit) and record it in a tamper-evident SHA-256 hash chain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_id": {"type": "string"},
                "role": {"type": "string", "enum": ["assistant", "treasury_bot", "admin_bot"]},
                "tool": {"type": "string"},
                "amount": {"type": "integer"},
                "daily_spent": {"type": "integer"},
                "daily_limit": {"type": "integer"},
                "mfa_verified": {"type": "boolean"},
                "is_sanctioned": {"type": "boolean"},
            },
            "required": ["agent_id", "role", "amount", "daily_spent", "daily_limit", "mfa_verified", "is_sanctioned"],
        },
    },
    {
        "name": "proofgate_verify_attestation",
        "description": "Independently verify a signed in-toto v1 / DSSE release attestation bundle and all on-disk SHA-256 subject digests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attestation_path": {"type": "string", "description": "Optional path to .intoto.json"},
                "key_path": {"type": "string", "description": "Optional path to signing_key.json"},
            },
        },
    },
]


def call_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "proofgate_verify_and_repair_ts":
        return ts_cegis.repair_ts_source(args["source"])

    if name == "proofgate_verify_and_repair_py":
        rep = cegis_copilot.cegis_repair(args["source"], function_name=args.get("function_name"))
        return {
            "function": rep.function_name,
            "repaired": rep.repaired,
            "proved": rep.proved,
            "iterations": rep.iterations,
            "repaired_source": rep.final_source,
            "rule_sheet": rep.rule_sheet,
        }

    if name == "proofgate_verify_and_repair_rust":
        return rust_cegis.repair_rust_source(args["source"])

    if name == "proofgate_compile_o3_elf":
        return opt_elf.optimize_and_emit_elf(args["source"])

    if name == "agentguard_check_action":
        act = agent_guard.AgentAction(
            agent_id=args["agent_id"],
            role=args["role"],
            tool=args.get("tool", "transfer_funds"),
            amount=int(args["amount"]),
            daily_spent=int(args["daily_spent"]),
            daily_limit=int(args["daily_limit"]),
            mfa_verified=bool(args["mfa_verified"]),
            is_sanctioned=bool(args["is_sanctioned"]),
        )
        entry = FIREWALL.evaluate(act)
        return {**entry, "ledger_intact": FIREWALL.verify_ledger_integrity()}

    if name == "proofgate_verify_attestation":
        default_dir = LAB_ROOT / "demo-fintech-app" / "attestation"
        att_p = Path(args.get("attestation_path") or (default_dir / "release_attestation.intoto.json"))
        key_p = Path(args.get("key_path") or (default_dir / "signing_key.json"))
        return attestation.verify_attestation(att_p, key_p)

    raise ValueError(f"Unknown MCP tool: {name}")


def handle_request(req: Dict[str, Any]) -> Dict[str, Any] | None:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params", {}) or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "proofgate-mcp", "version": "1.0.0"},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments", {}) or {}
        try:
            res = call_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main():
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
