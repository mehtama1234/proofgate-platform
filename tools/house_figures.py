#!/usr/bin/env python3
"""Draw the house-style figures and write them into the pages that show them.

Each page holds a pair of markers:

    <!-- house-fig:NAME -->  ...generated figure...  <!-- /house-fig:NAME -->

This script redraws every figure and replaces what sits between its markers, so the pages and the drawings never
drift apart. Run it from the repository root after changing a drawing:

    python tools/house_figures.py          # rewrite the pages
    python tools/house_figures.py --check  # exit 1 if a page is out of date

Drawings use drawkit (tools/drawkit, MIT, copied from the house kit). Every figure carries exactly one evidence label
from LABELS. Numbers in a figure come from a file in this repository, which the caption names.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from drawkit import Scene, defs  # noqa: E402

# The evidence labels a figure may carry: one per figure, nothing appended. A claim is never upgraded.
LABELS = (
    "Measured",           # read from an output file this repository's own tools wrote
    "Simulated",          # produced by a simulation, not by running the real thing
    "Planning estimate",  # a number someone plans with, not a measurement
    "Assumed",            # stated on the page, but the source is not in this repository
    "Not known",          # no source at all; drawn as a gap
)
# A drawing that carries no number at all (it only shows how a thing works) is labelled "Illustrative".
DRAWING_LABEL = "Illustrative"


def _receipt() -> dict:
    return json.loads((ROOT / "demo-fintech-app" / "pr_verdict_receipt.json").read_text(encoding="utf-8"))


def _wrap(name: str, body: str) -> str:
    d = defs().replace("<svg ", '<svg class="hk-defs" ', 1)
    return f'<div class="hk-figure-scope" data-house-fig="{name}">{d}{body}</div>'


def fig_pipeline() -> str:
    """Workbench home: how a program becomes a proved executable, in three stages."""
    S = Scene(15)
    S.slab(-1, -1, 25, 8, grid=2)
    # 1. Rattle source: a short stack of sheets (rules on top of code)
    S.sub("source")
    for i in range(3):
        S.box(1, 1.5, 0.6 + i * 0.55, 4, 3, 0.35)
    # 2. AnTT checker: the one part in focus
    S.sub("checker")
    S.box(9.5, 1, 0.6, 4, 4, 2.6, cls="focus")
    S.sub(None)
    # 3. x86-64 bytes: a flat chip with pins on two sides
    S.sub("chip")
    S.box(18, 1.5, 0.6, 4, 3, 0.6)
    for j in range(4):
        S.box(18.4 + j, 1.1, 0.6, 0.35, 0.4, 0.25)
        S.box(18.4 + j, 4.5, 0.6, 0.35, 0.4, 0.25)
    S.sub(None)
    # the path a program takes between the stages
    S.line((5.4, 3, 0.62), (9.3, 3, 0.62), cls="dash")
    S.line((13.7, 3, 0.62), (17.8, 3, 0.62), cls="dash")
    S.callout((3, 1.5, 2.3), -30, -50, key="1", name="Rattle source", value="rules + code", side="above")
    S.callout((11.5, 1, 3.2), 10, -60, key="2", name="AnTT checker", value="proves every rule", state="focus", side="above")
    S.callout((20, 3, 1.2), 30, 50, key="3", name="x86-64 bytes", value="what the processor runs", side="below")
    return _wrap("pipeline", S.figure(
        "Three stages: Rattle source with its rules, the AnTT checker that proves them, and the x86-64 bytes it hands on",
        "Illustrative", n=1,
        caption="A program passes through three stages. Only the middle one decides whether every rule holds.",
        first=False, labels_ok=LABELS + (DRAWING_LABEL,)))


def fig_gate() -> str:
    """Launch page: the demo change, the gate it passes, and the receipt it leaves."""
    r = _receipt()
    after = r["after"]
    before = r["before"]
    failed = sum(v for k, v in before.items() if k.endswith("_functions_failed"))
    total = after["total_proved"]                      # "11/11"
    n_lang = len(r["languages_verified"])              # 5
    S = Scene(15)
    S.slab(-1, -1, 27, 10, grid=2)
    # five source files, one per language, stacked
    S.sub("files")
    for i in range(n_lang):
        S.box(1, 2.5, 0.6 + i * 0.5, 4, 3, 0.32)
    S.sub(None)
    # the gate: two posts and a beam; the one part in focus
    S.sub("gate")
    S.box(11, 1, 0.6, 1.6, 1.2, 4.2, cls="focus")
    S.box(11, 5.8, 0.6, 1.6, 1.2, 4.2, cls="focus")
    S.box(11, 1, 4.8, 1.6, 6, 1.0, cls="focus")
    S.sub(None)
    # the signed receipt: a flat sheet with a pressed seal
    S.sub("receipt")
    S.box(19, 2.5, 0.6, 4, 3, 0.25)
    S.disc("z", (21.8, 4.6), 0.7, 0.86, "wax")
    S.sub(None)
    S.line((5.3, 4, 0.62), (10.8, 4, 0.62), cls="dash")
    S.line((12.8, 4, 0.62), (18.8, 4, 0.62), cls="dash")
    S.callout((3, 2.5, 3.0), -30, -50, key="A", name=f"{n_lang} files, {n_lang} languages",
              value=f"{failed} functions failed", side="above")
    S.callout((11.8, 4, 5.8), 10, -50, key="B", name="Math proof gate",
              value=f"{total.replace('/', ' / ')} proved after repair", state="focus", side="above")
    S.callout((21, 4, 0.9), 30, 55, key="C", name="Signed receipt", value="one fingerprint per file", side="below")
    return _wrap("gate", S.figure(
        f"The demo change: {n_lang} source files go through the math proof gate and leave a signed receipt",
        "Measured", n=1,
        caption="The demo change in demo-fintech-app. Numbers come from its pr_verdict_receipt.json.",
        first=False, labels_ok=LABELS + (DRAWING_LABEL,)))


def fig_wrap() -> str:
    """Academy module 1: a 64-switch number that is full, and the carry that has nowhere to go."""
    S = Scene(15)
    S.slab(-3.2, -1, 26.4, 5, grid=2)
    # the 65th switch does not exist: drawn as a gap, never as an empty space
    S.ghost(-2.4, 0.5, 0.6, 1.0, 2, 0.6)
    xs = [i * 1.3 for i in range(8)] + [12.2 + i * 1.3 for i in range(8)]
    for x in xs:
        S.box(x, 0.5, 0.6, 1.0, 2, 0.6)
        S.box(x + 0.2, 0.7, 1.2, 0.6, 0.7, 0.35)   # the toggle, up: this switch is on
    # 48 switches are not drawn between the two groups
    S.line((10.6, 1.5, 0.9), (11.8, 1.5, 0.9), cls="dash")
    # the carry: the one part in focus
    S.sub("carry")
    S.box(-2.25, 1.15, 2.3, 0.7, 0.7, 0.7, cls="focus")
    S.sub(None)
    S.line((-1.9, 1.5, 2.1), (-1.9, 1.5, 1.25), cls="lq")
    S.callout((-1.9, 1.5, 3.0), 50, -40, key="1", name="The carry", value="has no switch to go to", state="focus", side="right")
    S.callout((-1.9, 2.5, 0.6), 10, 110, key="2", name="No 65th switch", value="Not there", state="notrun", side="right")
    S.callout((14, 2.5, 0.9), -40, 80, key="3", name="64 switches, all on", value="18,446,744,073,709,551,615", side="below")
    S.callout((11.2, 1.5, 0.9), 0, -90, key="4", name="48 more", value="not drawn", side="above")
    return _wrap("wrap", S.figure(
        "A full 64-switch number: every switch is on, and adding one makes a carry with no 65th switch to go to",
        "Illustrative", n=1,
        caption="Add 1 to the largest 64-switch number. The carry falls off the end and the number wraps to 0.",
        first=False, labels_ok=LABELS + (DRAWING_LABEL,)))


TARGETS = {
    "pipeline": (ROOT / "playground" / "index.html", fig_pipeline),
    "gate": (ROOT / "launch" / "proofgate-suite" / "landing.html", fig_gate),
    "wrap": (ROOT / "academy" / "index.html", fig_wrap),
}


def main(argv: list[str]) -> int:
    check = "--check" in argv
    stale = []
    for name, (page, draw) in TARGETS.items():
        text = page.read_text(encoding="utf-8")
        pat = re.compile(rf"(<!-- house-fig:{name} -->)(.*?)(<!-- /house-fig:{name} -->)", re.S)
        if not pat.search(text):
            print(f"[house_figures] marker for {name!r} not found in {page.relative_to(ROOT)}")
            return 1
        new = pat.sub(lambda m: m.group(1) + draw() + m.group(3), text, count=1)
        if new != text:
            stale.append(str(page.relative_to(ROOT)))
            if not check:
                page.write_text(new, encoding="utf-8", newline="\n")
    if check and stale:
        print("[house_figures] out of date: " + ", ".join(stale))
        return 1
    print("[house_figures] " + ("up to date" if check else f"wrote {len(stale)} page(s)"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
