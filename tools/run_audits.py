#!/usr/bin/env python3
"""Runs RattleGate static contract audits across our local crates and upstream anthropics/rattle examples."""
import json
from pathlib import Path
import rattle_audit as ra

LAB = Path(__file__).resolve().parent.parent
REPO = LAB / "rattle"

results = [
    ra.audit_directory(LAB / "verified-ringbuf"),
    ra.audit_directory(LAB / "verified-codec"),
    ra.audit_git_prefix(REPO, "rattle/examples/exprc"),
    ra.audit_git_prefix(REPO, "rattle/examples/zlib"),
]

out_path = LAB / "tools" / "audit_summary.json"
out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

for r in results:
    s = r["stats"]
    c = r["severity_counts"]
    print(
        f"{r['target']:24s} | verdict={r['verdict']:8s} | files={s['files']:3d} | "
        f"pub_fn={s['pub_fns']:3d} | ensures={s['ensures']:3d} | unsafe={s['unsafe_blocks']:2d} | "
        f"H={c['HIGH']} M={c['MEDIUM']} L={c['LOW']}"
    )
