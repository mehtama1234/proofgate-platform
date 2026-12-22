# Print-Ready PDF Exports (`exports/`)

Pre-rendered Portable Document Format (`PDF`) versions of all five ProofGate decks and long-form guides. Every PDF embeds the self-hosted fonts and 2.5D illustrations from [`../academy/`](../academy/) so it renders identically offline.

All five files are also attached as downloadable release assets on [GitHub Release `v1.1.0`](https://github.com/mehtama1234/proofgate-platform/releases/tag/v1.1.0).

---

## 1. Exported PDF Inventory

| PDF File | Size | Source HTML Page | Contents |
| :--- | :--- | :--- | :--- |
| [ProofGate_Keynote_18_Slides.pdf](ProofGate_Keynote_18_Slides.pdf) | 7.0 MB | [`../academy/slides.html`](../academy/slides.html) | 18-slide conference keynote deck with math proof examples and 2027–2031 outlook. |
| [ProofGate_Investor_Pitch_14_Slides.pdf](ProofGate_Investor_Pitch_14_Slides.pdf) | 5.5 MB | [`../academy/pitch.html`](../academy/pitch.html) | 14-slide investor and enterprise pitch deck with 2025–2026 market data and financial model. |
| [ProofGate_Architecture_Deck_14_Slides.pdf](ProofGate_Architecture_Deck_14_Slides.pdf) | 4.7 MB | [`../academy/architecture_deck.html`](../academy/architecture_deck.html) | 14-slide technical architecture deck covering system decisions, data flow, and 6 design patterns. |
| [ProofGate_Whitepaper.pdf](ProofGate_Whitepaper.pdf) | 11.2 MB | [`../academy/whitepaper.html`](../academy/whitepaper.html) | Complete 8-part plain-English whitepaper on automated mathematical verification. |
| [ProofGate_Solution_Blueprint.pdf](ProofGate_Solution_Blueprint.pdf) | 6.7 MB | [`../academy/solution.html`](../academy/solution.html) | Complete plain-English blueprint explaining how all 10 ProofGate modules work together. |

---

## 2. How to Regenerate These PDFs

Regenerate any PDF after editing its matching HTML file in [`../academy/`](../academy/):

1. Start the local server from the repository root so local fonts and `/academy/assets/*` images load over HTTP:
   - POSIX / bash: `PORT=8766 python playground/server.py`
   - Windows PowerShell: `$env:PORT=8766; python playground/server.py`
2. Render each live route to PDF with background colors and images enabled:
   - **Browser method (no extra packages):** Open the route in Chrome or Edge (`http://127.0.0.1:8766/academy/slides`, `/academy/pitch`, `/academy/architecture`, `/academy/whitepaper`, or `/academy/solution`), press `Ctrl+P` (or `Cmd+P`), choose **Save as PDF**, enable **Background graphics**, and set **Margins** to **None** (for slide decks) or **Default** (for documents).
   - **Headless Chromium / Playwright method:** Navigate to each route on `http://127.0.0.1:8766`, wait for `document.fonts.ready`, and call `page.pdf(path=..., print_background=True)` using `13.333in x 7.5in` (16:9 widescreen) for the three slide decks and portrait `Letter` (`8.5in x 11in`) for the whitepaper and solution blueprint.
3. Save the output using the exact filenames in the table above so links in [`../README.md`](../README.md) and [`../docs/INVESTOR_DATA_ROOM.md`](../docs/INVESTOR_DATA_ROOM.md) remain valid.
