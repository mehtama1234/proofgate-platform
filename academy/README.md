# Academy Directory Index (`academy/`)

Plain-English educational pages, presentation decks, source Markdown documents, self-hosted fonts, and 2.5D illustrations for ProofGate. Every HTML page in this folder uses the coffee-and-cream color palette, zero green hues, and zero external font requests.

---

## 1. Web Pages & Live Routes

Start the local server from the repository root with `PORT=8766 python playground/server.py` (Windows PowerShell: `$env:PORT=8766; python playground/server.py`), then open any route below:

| File | Live Route | Plain-English Summary |
| :--- | :--- | :--- |
| [index.html](index.html) | `/academy` | Starting hub for readers with no prior math or coding background. Links to every guide, deck, and interactive page. |
| [whitepaper.html](whitepaper.html) | `/academy/whitepaper` | 8-part plain-English whitepaper explaining why exact mathematical checking catches bugs that sample tests miss. |
| [solution.html](solution.html) | `/academy/solution` | End-to-end solution guide showing how all 10 ProofGate modules connect from code edit to signed release receipt. |
| [slides.html](slides.html) | `/academy/slides` | 18-slide conference keynote deck with an interactive on-slide math proof and 2027–2031 industry outlook. |
| [pitch.html](pitch.html) | `/academy/pitch` | 14-slide investor and enterprise pitch deck covering 2025–2026 market data, pricing, unit economics, and 2027–2031 growth. |
| [architecture_deck.html](architecture_deck.html) | `/academy/architecture` | 14-slide technical architecture deck covering system boundaries, storage choices, trade-offs, and 6 design patterns. |

Static files in `assets/` are served automatically under `/academy/assets/<path>` (for example, `/academy/assets/archival_polish.css`).

---

## 2. Source Markdown Documents

| File | Purpose |
| :--- | :--- |
| [WHITEPAPER.md](WHITEPAPER.md) | Editable Markdown source text for the 8-part whitepaper. |
| [SOLUTION_BLUEPRINT.md](SOLUTION_BLUEPRINT.md) | Editable Markdown source text for the 10-module solution blueprint. |
| [SPEAKER_NOTES.md](SPEAKER_NOTES.md) | Slide-by-slide spoken script and timing notes for presenting the keynote and pitch decks. |
| [ARCHITECTURE_DECK.md](ARCHITECTURE_DECK.md) | Editable Markdown source text for the 14-slide system architecture deck. |

---

## 3. Shared Assets (`assets/`)

### Stylesheet & Helper Script

| File | Role |
| :--- | :--- |
| [assets/archival_polish.css](assets/archival_polish.css) | Shared coffee-and-cream theme, `@font-face` declarations for local fonts, responsive layout rules, and print/PDF styling. |
| [assets/basics_helper.js](assets/basics_helper.js) | Client-side helper script for plain-English glossary popups, reading aids, and navigation controls across pages. |

### Self-Hosted Fonts (`assets/fonts/`)

All typography is stored locally so pages load offline and never call external font servers.

| File | Font Family & Use |
| :--- | :--- |
| [assets/fonts/fraunces-normal.woff2](assets/fonts/fraunces-normal.woff2) | Fraunces regular/display serif for page titles and section headings. |
| [assets/fonts/fraunces-italic.woff2](assets/fonts/fraunces-italic.woff2) | Fraunces italic serif for emphasized headings and pull quotes. |
| [assets/fonts/inter-tight-normal.woff2](assets/fonts/inter-tight-normal.woff2) | Inter Tight sans-serif for body paragraphs, buttons, and navigation bars. |
| [assets/fonts/jetbrains-mono-normal.woff2](assets/fonts/jetbrains-mono-normal.woff2) | JetBrains Mono fixed-width font for code snippets, timings, and 64-character `SHA-256` fingerprints. |

### 7 Bespoke 2.5D Illustrations (`assets/`)

| File | Visual Subject |
| :--- | :--- |
| [assets/hero_25d_bridge.png](assets/hero_25d_bridge.png) | Architectural bridge diagram representing ProofGate checking code before it reaches live servers. |
| [assets/switches_25d_overflow.png](assets/switches_25d_overflow.png) | 64 on/off binary switches illustrating how a fixed 64-bit whole number wraps around when it overflows. |
| [assets/rulesheet_25d_ledger.png](assets/rulesheet_25d_ledger.png) | Tamper-evident ledger sheet showing written safety rules paired with a `SHA-256` (256-bit file fingerprint) seal. |
| [assets/chip_25d_timing.png](assets/chip_25d_timing.png) | Processor chip diagram illustrating constant-time execution so secret keys do not leak through timing differences. |
| [assets/cluster_25d_five_nodes.png](assets/cluster_25d_five_nodes.png) | Five-server cluster diagram illustrating multi-server agreement checks under crash and network-split faults. |
| [assets/five_whys_25d_layers.png](assets/five_whys_25d_layers.png) | Layered root-cause diagram tracing software failures from raw hardware limits up to AI code review gaps. |
| [assets/landscape_25d_city.png](assets/landscape_25d_city.png) | City-scale overview illustrating how verified modules fit together across a company's production systems. |

---

## 4. Related Folders

- Print-ready PDFs generated from these pages: [`../exports/README.md`](../exports/README.md)
- Full-stack server that routes `/academy/*`: [`../playground/README.md`](../playground/README.md)
- Frontend palette and prose rules: [`../AGENTS.md`](../AGENTS.md)
