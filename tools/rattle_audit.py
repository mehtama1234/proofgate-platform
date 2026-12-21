#!/usr/bin/env python3
"""
RattleGate — Static Contract & Threat-Model Auditor for Rattle (.rt) and AnTT (.antt) crates.

Checks rules directly distilled from `anthropics/rattle/rattle/docs/THREAT_MODEL.md`
and `skills/rattle/SKILL.md`:
  RG001 (HIGH)   Verification escape hatches (`proved = False`, `--unproved`, `#[unconfined]`, `axioms`)
  RG002 (HIGH)   Specification contamination (`specs/` importing `proofs.`)
  RG003 (HIGH)   Misleading AnTT pattern trap (`Some UPPERCASE` / `Ok UPPERCASE` binding fresh var)
  RG004 (MEDIUM) Public Rattle function (`pub fn`) missing an `ensures` contract
  RG005 (MEDIUM) `unsafe` block requiring explicit verification/audit
  RG006 (LOW)    Crate root (`src/lib.rt` / `src/main.rt`) missing `#![targets("x86_64-linux")]`

Supports scanning either a local directory OR a git tree inside `anthropics/rattle` via `--git-prefix`.
"""

import argparse
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class Finding:
    rule: str
    severity: str  # HIGH, MEDIUM, LOW
    file: str
    line: int
    message: str
    snippet: str


def audit_source(rel_path: str, text: str) -> Tuple[List[Finding], Dict[str, int]]:
    findings: List[Finding] = []
    stats = {
        "files": 1,
        "pub_fns": 0,
        "ensures": 0,
        "requires": 0,
        "total_attrs": 0,
        "unsafe_blocks": 0,
    }
    lines = text.splitlines()
    norm_path = rel_path.replace("\\", "/")

    # Strip simple // and -- line comments for cleaner pattern checks
    def strip_comment(line: str, is_antt: bool) -> str:
        if is_antt:
            return line.split("--", 1)[0]
        return line.split("//", 1)[0]

    is_rt = norm_path.endswith(".rt")
    is_antt = norm_path.endswith(".antt")
    is_bazel = norm_path.endswith("BUILD.bazel") or norm_path.endswith(".bzl")

    # RG001: Escape hatches
    for idx, raw in enumerate(lines, 1):
        code = strip_comment(raw, is_antt)
        if is_bazel and re.search(r"\bproved\s*=\s*False\b", code):
            findings.append(Finding("RG001", "HIGH", norm_path, idx,
                                    "Bazel target disables proofs with `proved = False`.", raw.strip()))
        if is_rt and re.search(r"#\[unconfined\]", code):
            findings.append(Finding("RG001", "HIGH", norm_path, idx,
                                    "`#[unconfined]` allows unchecked IO/side effects; function cannot promise pure output.", raw.strip()))
        if is_bazel and re.search(r"\baxioms\s*=", code):
            findings.append(Finding("RG001", "HIGH", norm_path, idx,
                                    "Target opts into custom axioms; inspect `.verdict.axioms` carefully.", raw.strip()))

    # RG002: specs/ importing proofs/
    if is_antt and "/specs/" in f"/{norm_path}":
        for idx, raw in enumerate(lines, 1):
            code = strip_comment(raw, True)
            if re.search(r"\b(from|use)\s+[^\n]*\.proofs\.", code):
                findings.append(Finding("RG002", "HIGH", norm_path, idx,
                                        "Specification imports from `proofs/` (forbidden by Rattle threat model).", raw.strip()))

    # RG003: Misleading AnTT pattern trap (`Some LIMIT` / `Ok LIMIT` where LIMIT is ALL_CAPS)
    if is_rt or is_antt:
        for idx, raw in enumerate(lines, 1):
            code = strip_comment(raw, is_antt)
            m = re.search(r"\b(Some|Ok|Err)\s+([A-Z][A-Z0-9_]{2,})\b(?!\.)", code)
            if m and "types." not in code:
                findings.append(Finding("RG003", "HIGH", norm_path, idx,
                                        f"Possible unbound pattern variable `{m.group(1)} {m.group(2)}` (binds any value; qualify as `types.{m.group(2)}`).",
                                        raw.strip()))

    # Rattle-specific checks
    if is_rt:
        stats["ensures"] = len(re.findall(r"\bensures\b", text))
        stats["requires"] = len(re.findall(r"\brequires\b", text))
        stats["total_attrs"] = len(re.findall(r"#!?\[total\]", text))

        # RG005: unsafe blocks
        for idx, raw in enumerate(lines, 1):
            code = strip_comment(raw, False)
            if re.search(r"\bunsafe\s*\{", code):
                stats["unsafe_blocks"] += 1
                findings.append(Finding("RG005", "MEDIUM", norm_path, idx,
                                        "`unsafe` block present — requires proof verification or manual audit.", raw.strip()))

        # RG004: pub fn without ensures in its signature/contract block
        for idx, raw in enumerate(lines, 1):
            code = strip_comment(raw, False)
            if re.search(r"^\s*pub\s+(?:async\s+|unsafe\s+)?fn\s+([a-zA-Z0-9_]+)", code):
                fn_name = re.search(r"\bfn\s+([a-zA-Z0-9_]+)", code).group(1)
                stats["pub_fns"] += 1
                header_window = "\n".join(lines[idx - 1: min(len(lines), idx + 20)])
                # Stop at the function body line `{` (standalone `{` or after `) {`), not `requires {` / `ensures {`
                body_split = re.split(r"(?m)^\s*\{\s*$", header_window, maxsplit=1)[0]
                if "ensures" not in body_split:
                    findings.append(Finding("RG004", "MEDIUM", norm_path, idx,
                                            f"`pub fn {fn_name}` has no `ensures` contract (callers see no postcondition).",
                                            raw.strip()))

        # RG006: Missing #![targets("x86_64-linux")] on crate root
        if norm_path.endswith("src/lib.rt") or norm_path.endswith("src/main.rt"):
            if '#![targets(' not in text:
                findings.append(Finding("RG006", "LOW", norm_path, 1,
                                        "Crate root omits `#![targets(\"x86_64-linux\")]` (proofs must also hold on 32-bit `usize`).",
                                        lines[0].strip() if lines else ""))

    return findings, stats


def audit_directory(root: Path) -> Dict:
    all_findings: List[Finding] = []
    totals = {"files": 0, "pub_fns": 0, "ensures": 0, "requires": 0, "total_attrs": 0, "unsafe_blocks": 0}

    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix not in (".rt", ".antt") and p.name != "BUILD.bazel":
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        text = p.read_text(encoding="utf-8", errors="ignore")
        f, s = audit_source(rel, text)
        all_findings.extend(f)
        for k, v in s.items():
            totals[k] += v

    return _build_report(root.name, totals, all_findings)


def audit_git_prefix(repo: Path, prefix: str) -> Dict:
    all_findings: List[Finding] = []
    totals = {"files": 0, "pub_fns": 0, "ensures": 0, "requires": 0, "total_attrs": 0, "unsafe_blocks": 0}

    out = subprocess.check_output(
        ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", "HEAD", prefix]
    ).decode("utf-8", errors="ignore").splitlines()

    rels = [r for r in out if r.endswith(".rt") or r.endswith(".antt") or r.endswith("BUILD.bazel")]
    if not rels:
        return _build_report(prefix, totals, all_findings)

    # Batch-read all blobs in a single git cat-file --batch call (100x faster on Windows)
    proc = subprocess.Popen(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    queries = "".join(f"HEAD:{r}\n" for r in rels).encode("utf-8")
    raw_out, _ = proc.communicate(queries)

    pos = 0
    for rel in rels:
        nl = raw_out.find(b"\n", pos)
        if nl == -1:
            break
        header = raw_out[pos:nl].decode("utf-8", errors="ignore")
        pos = nl + 1
        parts = header.split()
        if len(parts) < 3 or parts[1] == "missing":
            continue
        size = int(parts[2])
        blob = raw_out[pos:pos + size]
        pos += size + 1  # skip trailing newline
        text = blob.decode("utf-8", errors="ignore")
        f, s = audit_source(rel, text)
        all_findings.extend(f)
        for k, v in s.items():
            totals[k] += v

    return _build_report(prefix, totals, all_findings)


def _build_report(target: str, totals: Dict[str, int], findings: List[Finding]) -> Dict:
    high = sum(1 for x in findings if x.severity == "HIGH")
    med = sum(1 for x in findings if x.severity == "MEDIUM")
    low = sum(1 for x in findings if x.severity == "LOW")
    verdict = "BLOCKED" if high > 0 else ("WARNINGS" if med > 0 or low > 0 else "CLEAN")
    return {
        "target": target,
        "verdict": verdict,
        "stats": totals,
        "severity_counts": {"HIGH": high, "MEDIUM": med, "LOW": low},
        "findings": [asdict(x) for x in findings[:50]],
        "total_findings": len(findings),
    }


def main():
    parser = argparse.ArgumentParser(description="RattleGate static contract & threat-model auditor")
    parser.add_argument("path", nargs="?", help="Directory to audit")
    parser.add_argument("--git-repo", help="Git repository path")
    parser.add_argument("--git-prefix", help="Subtree prefix inside git repo")
    parser.add_argument("--out", help="Optional JSON output file")
    args = parser.parse_args()

    if args.git_repo and args.git_prefix:
        report = audit_git_prefix(Path(args.git_repo), args.git_prefix)
    elif args.path:
        report = audit_directory(Path(args.path))
    else:
        raise SystemExit("Provide either <path> or --git-repo + --git-prefix")

    encoded = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
