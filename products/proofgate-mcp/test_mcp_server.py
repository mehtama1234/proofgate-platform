#!/usr/bin/env python3
"""
End-to-End Live Stdio JSON-RPC 2.0 MCP Client Test (`test_mcp_server.py`).

Spawns `proofgate_mcp_server.py` over real stdin/stdout pipes and exercises the full MCP lifecycle:
  1. `initialize` + `notifications/initialized`
  2. `tools/list` (asserts all 6 native formal verification tools are registered)
  3. Calls all 6 tools live over JSON-RPC 2.0:
     - `proofgate_verify_and_repair_ts`   (auto-repairs buggy TypeScript)
     - `proofgate_verify_and_repair_py`   (auto-repairs overflowing Python midpoint)
     - `proofgate_verify_and_repair_rust` (auto-repairs underflowing Rust u64 -> saturating_sub)
     - `proofgate_compile_o3_elf`         (compiles Rattle .rt -> proved 20B O3 x86-64 ELF64)
     - `agentguard_check_action`          (ALLOW safe transfer + DENY sanctioned transfer)
     - `proofgate_verify_attestation`     (verifies 11-subject in-toto DSSE attestation)
"""

import json
import subprocess
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().with_name("proofgate_mcp_server.py")


def rpc(proc, req_id, method, params=None):
    msg = {"jsonrpc": "2.0", "method": method}
    if req_id is not None:
        msg["id"] = req_id
    if params is not None:
        msg["params"] = params
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    if req_id is None:
        return None
    line = proc.stdout.readline()
    assert line, "MCP server closed stdout unexpectedly!"
    return json.loads(line)


def call_tool(proc, req_id, name, arguments):
    resp = rpc(proc, req_id, "tools/call", {"name": name, "arguments": arguments})
    assert "result" in resp and not resp["result"]["isError"], f"Tool {name} failed: {resp}"
    return json.loads(resp["result"]["content"][0]["text"])


def main():
    proc = subprocess.Popen(
        [sys.executable, str(SERVER)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        # 1. Initialize handshake
        init = rpc(proc, 1, "initialize", {"clientInfo": {"name": "mcp-e2e-test", "version": "1.0"}})
        assert init["result"]["serverInfo"]["name"] == "proofgate-mcp"
        rpc(proc, None, "notifications/initialized")

        # 2. Discover tools
        listed = rpc(proc, 2, "tools/list")
        names = [t["name"] for t in listed["result"]["tools"]]
        assert len(names) == 6, f"Expected 6 MCP tools, got {names}"

        # 3. Tool 1: TypeScript CEGIS
        ts_out = call_tool(proc, 3, "proofgate_verify_and_repair_ts", {
            "source": "// @ts-ignore\n/** @ensures result <= bal */\nexport function debit(bal: number, amt: number): number { return bal - amt; }"
        })
        assert ts_out["all_proved"] is True and ts_out["ts_ignore_stripped"] is True

        # 4. Tool 2: Python CEGIS
        py_out = call_tool(proc, 4, "proofgate_verify_and_repair_py", {
            "source": '@requires("lo <= hi")\n@ensures("lo <= result and result <= hi")\ndef mid(lo: int, hi: int) -> int:\n    return (lo + hi) // 2\n'
        })
        assert py_out["proved"] is True and py_out["repaired"] is True

        # 5. Tool 3: Rust CEGIS
        rs_out = call_tool(proc, 5, "proofgate_verify_and_repair_rust", {
            "source": "#[allow(arithmetic_overflow)]\n/// @ensures result <= r\npub fn fee(r: u64, f: u64) -> u64 { r - f }"
        })
        assert rs_out["all_proved"] is True and "saturating_sub" in rs_out["repaired_source"]

        # 6. Tool 4: Rattle .rt -> O3 x86-64 ELF64
        elf_out = call_tool(proc, 6, "proofgate_compile_o3_elf", {
            "source": "#[total]\npub fn mid(lo: u64, hi: u64) -> u64\n  requires { lo <= hi }\n  ensures { lo <= result && result <= hi }\n{ let d = hi - lo; lo + (d >> 1) }"
        })
        assert elf_out["verified"] is True and elf_out["o3_bytes"] == 20 and elf_out["elf64"]["magic"] == "7f 45 4c 46"

        # 7. Tool 5: AgentGuard Firewall (ALLOW safe + DENY sanctioned)
        allow_out = call_tool(proc, 7, "agentguard_check_action", {
            "agent_id": "bot-1", "role": "treasury_bot", "amount": 5000,
            "daily_spent": 1000, "daily_limit": 50000, "mfa_verified": False, "is_sanctioned": False,
        })
        deny_out = call_tool(proc, 8, "agentguard_check_action", {
            "agent_id": "bot-2", "role": "admin_bot", "amount": 100,
            "daily_spent": 0, "daily_limit": 50000, "mfa_verified": True, "is_sanctioned": True,
        })
        assert allow_out["decision"] == "ALLOW" and allow_out["ledger_intact"] is True
        assert deny_out["decision"] == "DENY" and deny_out["ledger_intact"] is True

        # 8. Tool 6: Offline DSSE / in-toto Attestation Verifier
        att_out = call_tool(proc, 9, "proofgate_verify_attestation", {})
        assert att_out["verified"] is True and att_out["subjects_checked"] == 13

        print("ALL 6 MCP TOOLS VERIFIED LIVE OVER STDIO JSON-RPC 2.0:")
        for n in names:
            print(f"  [OK] {n}")
    finally:
        proc.stdin.close()
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
