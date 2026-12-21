#!/usr/bin/env python3
"""
Proof-Carrying Verdict Certificate Generator (`certify_lab.py`).

Combines:
  1. SHA-256 content hashes of every `.rt` and `.antt` file across all 3 verified crates
  2. RattleGate static threat-model audit verdicts (RG001-RG006)
  3. RattleSMT universal 64-bit Z3 proof results
  4. Executable specification twin results (RingBuf 14k ops + Codec 50k frames)

Writes a single tamper-evident `verdict_bundle.json` with a top-level bundle SHA-256 digest.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import rattle_audit as ra
import rattle_smt as smt

LAB = Path(__file__).resolve().parent.parent
CRATES = ["verified-ringbuf", "verified-codec", "verified-escrow"]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_certificate():
    file_digests = {}
    crate_audits = {}
    for crate in CRATES:
        cdir = LAB / crate
        crate_audits[crate] = ra.audit_directory(cdir)
        for p in sorted(cdir.rglob("*")):
            if p.is_file() and (p.suffix in (".rt", ".antt") or p.name == "BUILD.bazel"):
                rel = str(p.relative_to(LAB)).replace("\\", "/")
                file_digests[rel] = sha256_file(p)

    smt_summary = smt.run_all_smt_proofs()
    (LAB / "tools" / "smt_results.json").write_text(json.dumps(smt_summary, indent=2), encoding="utf-8")

    ringbuf_twin = json.loads((LAB / "verified-ringbuf" / "verification_results.json").read_text(encoding="utf-8"))
    codec_twin = json.loads((LAB / "verified-codec" / "verification_results.json").read_text(encoding="utf-8"))

    all_clean = all(a["verdict"] == "CLEAN" for a in crate_audits.values())
    all_passed = all_clean and smt_summary["all_passed"] and ringbuf_twin["clean_pass"] and codec_twin["clean_pass"]

    payload = {
        "schema": "rattle-lab-verdict/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "overall_verdict": "CERTIFIED" if all_passed else "FAILED",
        "crates_certified": CRATES,
        "source_sha256": file_digests,
        "rattlegate_audits": {k: {"verdict": v["verdict"], "stats": v["stats"], "severity_counts": v["severity_counts"]} for k, v in crate_audits.items()},
        "rattlesmt_universal_proofs": {
            "engine": smt_summary["engine"],
            "theorems_proved": f"{smt_summary['theorems_proved']}/{smt_summary['theorems_total']}",
            "mutations_refuted": f"{smt_summary['mutations_refuted_by_smt']}/{smt_summary['mutations_total']}",
        },
        "executable_twins": {
            "verified_ringbuf": {"transitions": ringbuf_twin["transitions_checked"], "mutations_refused": f"{ringbuf_twin['mutations_refused']}/{ringbuf_twin['mutations_tested']}"},
            "verified_codec": {"frames": codec_twin["frames_checked"], "tamper_checks": codec_twin["tamper_checks"], "mutations_refused": f"{codec_twin['mutations_refused']}/{codec_twin['mutations_tested']}"},
        },
        "tcb_note": "Z3 BV64 proves universal 64-bit arithmetic & state-machine theorems; full Rattle->x86 ELF lowering requires AnTT+Rattle on x86-64 Linux.",
    }
    canonical = json.dumps(payload, sort_keys=True).encode("utf-8")
    payload["bundle_sha256"] = hashlib.sha256(canonical).hexdigest()

    out_path = LAB / "verdict_bundle.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Bundle verdict: {payload['overall_verdict']} | SHA-256: {payload['bundle_sha256'][:16]}... | Files hashed: {len(file_digests)}")
    assert all_passed, "Certification failed!"


if __name__ == "__main__":
    build_certificate()
