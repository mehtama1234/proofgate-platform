(function () {
  if (window.__pgBasicsMounted) return;
  window.__pgBasicsMounted = true;

  const FACTS = [
    {
      num: "01",
      title: "What is software code?",
      body: "Software is a list of step-by-step instructions written as plain text in a programming language (such as Python, TypeScript, Rust, Go, or Solidity) that tells a computer what to calculate, save, or send."
    },
    {
      num: "02",
      title: "Why do computer numbers reset to 0?",
      body: "A computer stores each whole number in a fixed row of 64 tiny electrical on/off switches (18.4 quintillion patterns). When all 64 switches are ON and you add 1, there is no 65th switch, so every switch flips back to 0."
    },
    {
      num: "03",
      title: "What does a translator (compiler) do?",
      body: "A computer chip cannot read English words or text files. A translator program (called a compiler) converts human-readable code into raw numeric instructions that the physical chip executes directly."
    },
    {
      num: "04",
      title: "Sample test vs. mathematical proof",
      body: "A sample test tries one concrete example (like balance = 50, withdraw = 20) and says nothing about the other 18 quintillion numbers. A mathematical proof uses algebra over unknown letters to prove a rule holds for every possible number at once."
    },
    {
      num: "05",
      title: "What is a file fingerprint?",
      body: "A file fingerprint is a unique 64-character number calculated mathematically from every single letter and symbol in a file. If anyone changes even one comma later, the fingerprint changes completely."
    },
    {
      num: "06",
      title: "Why do 5 computers require 3 votes?",
      body: "Banks store copies of data on 5 separate computers linked by cables. Requiring 3 out of 5 votes guarantees safety because 3 + 3 = 6 > 5: any two groups of 3 must share at least one computer, so two rival leaders cannot win at the same time."
    }
  ];

  const CMDK_ITEMS = [
    // Live App
    {
      group: "Live App",
      title: "Launch + 60-Sec Guided Demo",
      subtitle: "Interactive walkthrough of ProofGate's math-verified release gate",
      keywords: "home landing demo guided tour start",
      badge: "/launch",
      href: "/launch"
    },
    {
      group: "Live App",
      title: "Live Math Proof Sandbox",
      subtitle: "Run real formal verification checks right in the browser",
      keywords: "sandbox try math proof z3 verifier live",
      badge: "#live-sandbox",
      href: "/launch#live-sandbox"
    },
    {
      group: "Live App",
      title: "Control Center & Live Ledger",
      subtitle: "Inspect proof receipts, release gates, and audit trail",
      keywords: "platform dashboard control center ledger receipts audit",
      badge: "/platform",
      href: "/platform"
    },
    // Learn & Docs
    {
      group: "Learn & Docs",
      title: "6-Module Signal Desk Course",
      subtitle: "Zero-background academy on formal verification and proof gates",
      keywords: "academy course learn modules lessons signal desk",
      badge: "/academy",
      href: "/academy"
    },
    {
      group: "Learn & Docs",
      title: "First-Principles Whitepaper",
      subtitle: "Deep architectural and mathematical foundations of ProofGate",
      keywords: "whitepaper paper theory math architecture formal",
      badge: "/academy/whitepaper",
      href: "/academy/whitepaper"
    },
    {
      group: "Learn & Docs",
      title: "Solution Blueprint",
      subtitle: "Enterprise integration, CI/CD workflow, and deployment blueprint",
      keywords: "solution blueprint enterprise integration deployment",
      badge: "/academy/solution",
      href: "/academy/solution"
    },
    // Presentations
    {
      group: "Presentations",
      title: "18-Slide Conference Keynote",
      subtitle: "Interactive full-screen keynote presentation deck",
      keywords: "slides keynote talk conference deck presentation",
      badge: "/academy/slides",
      href: "/academy/slides"
    },
    {
      group: "Presentations",
      title: "14-Slide Investor Pitch Deck",
      subtitle: "Executive market, moat, and traction deck",
      keywords: "pitch investor deck fundraising executive",
      badge: "/academy/pitch",
      href: "/academy/pitch"
    },
    {
      group: "Presentations",
      title: "14-Slide System Architecture Deck",
      subtitle: "End-to-end architecture, system design decisions, and 6 design patterns",
      keywords: "architecture system design patterns technical deck diagrams",
      badge: "/academy/architecture",
      href: "/academy/architecture"
    },
    // Downloads & Community
    {
      group: "Downloads & Community",
      title: "Download Keynote PDF",
      subtitle: "ProofGate_Keynote_18_Slides.pdf (v1.1.0 release)",
      keywords: "pdf download keynote slides print",
      badge: "PDF",
      href: "https://github.com/mehtama1234/proofgate-platform/releases/download/v1.1.0/ProofGate_Keynote_18_Slides.pdf",
      external: true
    },
    {
      group: "Downloads & Community",
      title: "Download Investor Pitch PDF",
      subtitle: "ProofGate_Investor_Pitch_14_Slides.pdf (v1.1.0 release)",
      keywords: "pdf download pitch investor deck print",
      badge: "PDF",
      href: "https://github.com/mehtama1234/proofgate-platform/releases/download/v1.1.0/ProofGate_Investor_Pitch_14_Slides.pdf",
      external: true
    },
    {
      group: "Downloads & Community",
      title: "Download Whitepaper PDF",
      subtitle: "ProofGate_Whitepaper.pdf (v1.1.0 release)",
      keywords: "pdf download whitepaper paper print",
      badge: "PDF",
      href: "https://github.com/mehtama1234/proofgate-platform/releases/download/v1.1.0/ProofGate_Whitepaper.pdf",
      external: true
    },
    {
      group: "Downloads & Community",
      title: "Download Solution Blueprint PDF",
      subtitle: "ProofGate_Solution_Blueprint.pdf (v1.1.0 release)",
      keywords: "pdf download solution blueprint print",
      badge: "PDF",
      href: "https://github.com/mehtama1234/proofgate-platform/releases/download/v1.1.0/ProofGate_Solution_Blueprint.pdf",
      external: true
    },
    {
      group: "Downloads & Community",
      title: "GitHub Repository",
      subtitle: "Source code, releases, and issue tracker on GitHub",
      keywords: "github repo source code open source community",
      badge: "GITHUB",
      href: "https://github.com/mehtama1234/proofgate-platform",
      external: true
    },
    // Quick Actions
    {
      group: "Quick Actions",
      title: "Open 6 Plain Facts Guide",
      subtitle: "Zero-prior-knowledge primer on code, overflows, proofs, and quorums",
      keywords: "basics facts guide glossary help new to tech",
      badge: "ACTION",
      action: "open-basics"
    },
    {
      group: "Quick Actions",
      title: "Toggle Warm Dark Mode",
      subtitle: "Switch between archival cream paper and warm espresso dark mode",
      keywords: "theme dark light mode night appearance color",
      badge: "ACTION",
      action: "toggle-theme"
    }
  ];

  const style = document.createElement("style");
  style.textContent = `
    .pg-fab-dock {
      position: fixed; right: 18px; bottom: 18px; z-index: 9990;
      display: flex; align-items: center; gap: 7px;
      max-width: calc(100vw - 24px);
    }
    .pg-basics-fab {
      position: static;
      background: #211a16; color: #fbf8f2; border: 1.5px solid #6b5f54;
      min-height: 44px;
      border-radius: 999px; padding: 9px 15px; cursor: pointer;
      font-family: 'Inter Tight', 'Segoe UI', sans-serif;
      font-size: 14px; letter-spacing: 0.05em; text-transform: uppercase;
      box-shadow: 0 6px 20px rgba(33, 26, 22, 0.22);
      display: inline-flex; align-items: center; gap: 7px;
      white-space: nowrap; transition: background 160ms ease, transform 160ms ease;
    }
    .pg-basics-fab:hover { background: #3a2e26; }
    .pg-cmdk-fab {
      background: #fbf8f2; color: #211a16; border: 1.5px solid rgba(33, 26, 22, 0.34);
      border-radius: 999px; padding: 9px 12px; cursor: pointer;
      font-family: 'JetBrains Mono', Consolas, monospace;
      font-size: 14px; font-weight: 600; letter-spacing: 0.04em;
      box-shadow: 0 6px 20px rgba(33, 26, 22, 0.16);
      display: inline-flex; align-items: center; justify-content: center; gap: 4px;
      white-space: nowrap; flex-shrink: 0;
      min-height: 44px; min-width: 44px;
      transition: background 160ms ease, border-color 160ms ease, color 160ms ease;
    }
    .pg-cmdk-fab:hover {
      background: #ece3d3; border-color: #9b4019; color: #9b4019;
    }
    [data-theme="dark"] .pg-cmdk-fab,
    body.dark .pg-cmdk-fab,
    html.dark .pg-cmdk-fab {
      background: #1a1411; color: #f4ede1; border-color: rgba(243, 237, 226, 0.28);
      box-shadow: 0 6px 20px rgba(0, 0, 0, 0.36);
    }
    [data-theme="dark"] .pg-cmdk-fab:hover,
    body.dark .pg-cmdk-fab:hover,
    html.dark .pg-cmdk-fab:hover {
      background: #221a16; border-color: #d47949; color: #d47949;
    }
    @media (max-width: 640px) {
      .pg-fab-dock {
        right: 12px; bottom: 12px; gap: 6px;
        max-width: calc(100vw - 24px);
      }
      .pg-basics-fab {
        padding: 8px 11px !important;
        font-size: 14px !important;
        letter-spacing: 0.03em;
      }
      .pg-cmdk-fab {
        padding: 8px 10px !important;
        font-size: 14px !important;
      }
    }
    .pg-basics-overlay {
      position: fixed; inset: 0; z-index: 9995;
      background: rgba(28, 24, 21, 0.56);
      display: none; align-items: center; justify-content: center; padding: 18px;
    }
    .pg-basics-overlay.open { display: flex; }
    .pg-basics-panel {
      width: 100%; max-width: 760px; max-height: 86vh; overflow-y: auto;
      background: #fbf8f2; color: #211a16;
      border: 1.5px solid #9b4019; border-radius: 10px; padding: 24px 26px;
      font-family: 'Inter Tight', 'Segoe UI', sans-serif;
      box-shadow: 0 18px 48px rgba(28, 24, 21, 0.35);
    }
    [data-theme="dark"] .pg-basics-panel,
    body.dark .pg-basics-panel,
    html.dark .pg-basics-panel {
      background: #1a1411; color: #f4ede1; border-color: #c96d3b;
    }
    .pg-basics-head {
      display: flex; justify-content: space-between; align-items: baseline; gap: 12px;
      border-bottom: 1px solid rgba(33, 26, 22, 0.22); padding-bottom: 12px; margin-bottom: 16px;
    }
    [data-theme="dark"] .pg-basics-head,
    body.dark .pg-basics-head,
    html.dark .pg-basics-head { border-bottom-color: rgba(243, 237, 226, 0.2); }
    .pg-basics-title {
      font-family: 'Fraunces', Georgia, serif; font-size: 22px; font-weight: 600; margin: 0;
    }
    .pg-basics-close {
      background: #ece3d3; color: #211a16; border: 1px solid rgba(33, 26, 22, 0.35);
      padding: 5px 11px; border-radius: 6px; cursor: pointer;
      font-family: 'JetBrains Mono', Consolas, monospace; font-size: 14px;
    }
    [data-theme="dark"] .pg-basics-close,
    body.dark .pg-basics-close,
    html.dark .pg-basics-close { background: #221a16; color: #f4ede1; }
    .pg-basics-grid {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px;
    }
    @media (max-width: 680px) { .pg-basics-grid { grid-template-columns: 1fr; } }
    .pg-basics-card {
      background: #f4ede1; border: 1px solid rgba(33, 26, 22, 0.18);
      border-radius: 8px; padding: 13px 14px;
    }
    [data-theme="dark"] .pg-basics-card,
    body.dark .pg-basics-card,
    html.dark .pg-basics-card {
      background: #1c1815; border-color: rgba(243, 237, 226, 0.18);
    }
    .pg-basics-num {
      font-family: 'JetBrains Mono', Consolas, monospace; font-size: 14px;
      color: #9b4019; font-weight: 600; letter-spacing: 0.08em;
    }
    [data-theme="dark"] .pg-basics-num,
    body.dark .pg-basics-num,
    html.dark .pg-basics-num { color: #d47444; }
    .pg-basics-card h4 {
      font-family: 'Fraunces', Georgia, serif; font-size: 15.5px; margin: 4px 0 6px;
    }
    .pg-basics-card p { margin: 0; font-size: 14px; line-height: 1.5; opacity: 0.92; }

    /* Global Ctrl+K / Cmd+K Archival Command Palette */
    #pg-cmdk-backdrop {
      position: fixed; inset: 0; z-index: 9998;
      background: rgba(28, 24, 21, 0.56);
      backdrop-filter: blur(4px);
      -webkit-backdrop-filter: blur(4px);
      display: none; align-items: flex-start; justify-content: center;
      padding: 10vh 16px 24px;
      box-sizing: border-box;
    }
    #pg-cmdk-backdrop.open { display: flex; }
    .pg-cmdk-dialog {
      width: 100%; max-width: 620px; max-height: 76vh;
      display: flex; flex-direction: column; overflow: hidden;
      background: #fbf8f2; color: #211a16;
      border: 1.5px solid #9b4019; border-radius: 12px;
      box-shadow: 0 24px 60px rgba(28, 24, 21, 0.34), 0 2px 8px rgba(28, 24, 21, 0.14);
      font-family: 'Inter Tight', 'Segoe UI', sans-serif;
    }
    [data-theme="dark"] .pg-cmdk-dialog,
    body.dark .pg-cmdk-dialog,
    html.dark .pg-cmdk-dialog {
      background: #1a1411; color: #f4ede1; border-color: #c96d3b;
      box-shadow: 0 24px 64px rgba(0, 0, 0, 0.58);
    }
    .pg-cmdk-search-row {
      display: flex; align-items: center; gap: 10px;
      padding: 14px 16px;
      background: #f4ede1;
      border-bottom: 1px solid rgba(33, 26, 22, 0.18);
    }
    [data-theme="dark"] .pg-cmdk-search-row,
    body.dark .pg-cmdk-search-row,
    html.dark .pg-cmdk-search-row {
      background: #1c1815;
      border-bottom-color: rgba(243, 237, 226, 0.16);
    }
    .pg-cmdk-search-icon {
      font-family: 'JetBrains Mono', Consolas, monospace;
      font-size: 14px; font-weight: 600; color: #9b4019;
      letter-spacing: 0.04em; flex-shrink: 0;
      padding: 3px 7px; border-radius: 5px;
      border: 1px solid rgba(154, 74, 34, 0.35);
      background: #fbf8f2;
    }
    [data-theme="dark"] .pg-cmdk-search-icon,
    body.dark .pg-cmdk-search-icon,
    html.dark .pg-cmdk-search-icon {
      color: #d47949; background: #1a1411; border-color: rgba(212, 121, 73, 0.4);
    }
    .pg-cmdk-input {
      flex: 1; min-width: 0; border: 0; outline: none !important;
      background: transparent; color: inherit;
      font-family: 'Inter Tight', 'Segoe UI', sans-serif;
      font-size: 16px; line-height: 1.4;
    }
    .pg-cmdk-input::placeholder { color: #54493f; opacity: 0.78; }
    [data-theme="dark"] .pg-cmdk-input::placeholder,
    body.dark .pg-cmdk-input::placeholder,
    html.dark .pg-cmdk-input::placeholder { color: #c2b6a8; opacity: 0.72; }
    .pg-cmdk-esc {
      background: #ece3d3; color: #54493f;
      border: 1px solid rgba(33, 26, 22, 0.22);
      border-radius: 5px; padding: 3px 8px; cursor: pointer;
      font-family: 'JetBrains Mono', Consolas, monospace; font-size: 14px;
      flex-shrink: 0;
    }
    [data-theme="dark"] .pg-cmdk-esc,
    body.dark .pg-cmdk-esc,
    html.dark .pg-cmdk-esc {
      background: #221a16; color: #c2b6a8; border-color: rgba(243, 237, 226, 0.2);
    }
    .pg-cmdk-list {
      overflow-y: auto; padding: 8px 10px 10px; flex: 1;
    }
    .pg-cmdk-group-label {
      font-family: 'JetBrains Mono', Consolas, monospace;
      font-size: 14px; font-weight: 600; letter-spacing: 0.1em;
      text-transform: uppercase; color: #9b4019;
      padding: 10px 10px 5px;
    }
    [data-theme="dark"] .pg-cmdk-group-label,
    body.dark .pg-cmdk-group-label,
    html.dark .pg-cmdk-group-label { color: #d47949; }
    .pg-cmdk-item {
      width: 100%; text-align: left; border: 0;
      border-left: 2.5px solid transparent;
      border-radius: 7px; padding: 9px 11px;
      background: transparent; color: inherit; cursor: pointer;
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      transition: background 110ms ease, border-color 110ms ease;
      box-sizing: border-box;
    }
    .pg-cmdk-item.active,
    .pg-cmdk-item:hover {
      background: #ece3d3;
      border-left-color: #9b4019;
    }
    [data-theme="dark"] .pg-cmdk-item.active,
    [data-theme="dark"] .pg-cmdk-item:hover,
    body.dark .pg-cmdk-item.active,
    body.dark .pg-cmdk-item:hover,
    html.dark .pg-cmdk-item.active,
    html.dark .pg-cmdk-item:hover {
      background: #221a16;
      border-left-color: #d47949;
    }
    .pg-cmdk-item-main {
      min-width: 0; display: flex; flex-direction: column; gap: 2px;
    }
    .pg-cmdk-item-title {
      font-family: 'Fraunces', Georgia, serif;
      font-size: 15px; font-weight: 600; line-height: 1.25;
      display: flex; align-items: center; gap: 7px;
    }
    .pg-cmdk-here {
      font-family: 'JetBrains Mono', Consolas, monospace;
      font-size: 14px; font-weight: 600; letter-spacing: 0.08em;
      text-transform: uppercase; color: #fbf8f2; background: #9b4019;
      padding: 1px 6px; border-radius: 999px;
    }
    [data-theme="dark"] .pg-cmdk-here,
    body.dark .pg-cmdk-here,
    html.dark .pg-cmdk-here { background: #c96d3b; color: #1c1815; }
    .pg-cmdk-item-sub {
      font-size: 14px; line-height: 1.35; color: #54493f;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    [data-theme="dark"] .pg-cmdk-item-sub,
    body.dark .pg-cmdk-item-sub,
    html.dark .pg-cmdk-item-sub { color: #c2b6a8; }
    .pg-cmdk-badge {
      font-family: 'JetBrains Mono', Consolas, monospace;
      font-size: 14px; color: #54493f;
      background: #f4ede1; border: 1px solid rgba(33, 26, 22, 0.16);
      border-radius: 5px; padding: 2px 7px; flex-shrink: 0;
    }
    [data-theme="dark"] .pg-cmdk-badge,
    body.dark .pg-cmdk-badge,
    html.dark .pg-cmdk-badge {
      background: #1c1815; color: #c2b6a8; border-color: rgba(243, 237, 226, 0.18);
    }
    .pg-cmdk-empty {
      padding: 28px 16px; text-align: center;
      color: #54493f; font-size: 14px; font-style: italic;
    }
    [data-theme="dark"] .pg-cmdk-empty,
    body.dark .pg-cmdk-empty,
    html.dark .pg-cmdk-empty { color: #c2b6a8; }
    .pg-cmdk-foot {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      padding: 9px 16px;
      background: #f4ede1;
      border-top: 1px solid rgba(33, 26, 22, 0.16);
      font-family: 'JetBrains Mono', Consolas, monospace;
      font-size: 14px; color: #54493f;
    }
    [data-theme="dark"] .pg-cmdk-foot,
    body.dark .pg-cmdk-foot,
    html.dark .pg-cmdk-foot {
      background: #1c1815; color: #c2b6a8;
      border-top-color: rgba(243, 237, 226, 0.15);
    }
    .pg-cmdk-foot-keys { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
    @media (max-width: 640px) {
      #pg-cmdk-backdrop { padding: 5vh 10px 16px; }
      .pg-cmdk-dialog { max-height: 84vh; }
      .pg-cmdk-item-sub { white-space: normal; }
      .pg-cmdk-foot-brand { display: none; }
    }
    @media print {
      .pg-fab-dock, .pg-basics-fab, .pg-cmdk-fab, .pg-basics-overlay, #pg-cmdk-backdrop {
        display: none !important;
      }
    }
  `;
  document.head.appendChild(style);

  const dock = document.createElement("div");
  dock.className = "pg-fab-dock";

  const fab = document.createElement("button");
  fab.type = "button";
  fab.id = "pg-basics-fab";
  fab.className = "pg-basics-fab";
  fab.setAttribute("aria-label", "Open 6 Plain Facts zero-background guide");
  fab.innerHTML = `<span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#d47444;flex-shrink:0;"></span><span>New to Tech? 6 Plain Facts</span>`;

  const cmdkFab = document.createElement("button");
  cmdkFab.type = "button";
  cmdkFab.id = "pg-cmdk-fab";
  cmdkFab.className = "pg-cmdk-fab";
  cmdkFab.setAttribute("aria-label", "Open Command Palette (Ctrl+K or Cmd+K)");
  cmdkFab.title = "Quick Jump & Actions (Ctrl+K / ⌘K)";
  cmdkFab.textContent = "⌘K";

  dock.appendChild(fab);
  dock.appendChild(cmdkFab);

  const overlay = document.createElement("div");
  overlay.id = "pg-basics-backdrop";
  overlay.className = "pg-basics-overlay";
  overlay.setAttribute("role", "dialog");
  overlay.setAttribute("aria-modal", "true");
  overlay.innerHTML = `
    <div class="pg-basics-panel">
      <div class="pg-basics-head">
        <div>
          <div class="pg-basics-num">START HERE · ZERO PRIOR KNOWLEDGE NEEDED</div>
          <h3 class="pg-basics-title">Six Plain Computer Facts Behind Every Page</h3>
        </div>
        <button type="button" class="pg-basics-close" id="pgBasicsClose">Close (Esc)</button>
      </div>
      <div class="pg-basics-grid">
        ${FACTS.map(f => `
          <div class="pg-basics-card">
            <div class="pg-basics-num">FACT ${f.num}</div>
            <h4>${f.title}</h4>
            <p>${f.body}</p>
          </div>
        `).join("")}
      </div>
    </div>
  `;

  const cmdkBackdrop = document.createElement("div");
  cmdkBackdrop.id = "pg-cmdk-backdrop";
  cmdkBackdrop.setAttribute("role", "dialog");
  cmdkBackdrop.setAttribute("aria-modal", "true");
  cmdkBackdrop.setAttribute("aria-label", "ProofGate Command Palette");
  cmdkBackdrop.innerHTML = `
    <div class="pg-cmdk-dialog">
      <div class="pg-cmdk-search-row">
        <span class="pg-cmdk-search-icon" aria-hidden="true">⌘K</span>
        <input type="text" class="pg-cmdk-input" id="pg-cmdk-input" autocomplete="off" spellcheck="false" placeholder="Jump to any page, PDF, or action... (Esc to close)" aria-label="Search pages, PDFs, and actions" />
        <button type="button" class="pg-cmdk-esc" id="pg-cmdk-close">Esc</button>
      </div>
      <div class="pg-cmdk-list" id="pg-cmdk-list" role="listbox"></div>
      <div class="pg-cmdk-foot">
        <div class="pg-cmdk-foot-keys">
          <span>↑↓ Navigate</span>
          <span>↵ Open</span>
          <span>Esc Close</span>
        </div>
        <span class="pg-cmdk-foot-brand">PROOFGATE INDEX</span>
      </div>
    </div>
  `;

  document.body.appendChild(dock);
  document.body.appendChild(overlay);
  document.body.appendChild(cmdkBackdrop);

  function openBasicsModal() { overlay.classList.add("open"); }
  function closeModal() { overlay.classList.remove("open"); }
  fab.addEventListener("click", openBasicsModal);
  overlay.addEventListener("click", (e) => { if (e.target === overlay) closeModal(); });
  overlay.querySelector("#pgBasicsClose").addEventListener("click", closeModal);

  // Command Palette state & helpers
  const cmdkInput = cmdkBackdrop.querySelector("#pg-cmdk-input");
  const cmdkList = cmdkBackdrop.querySelector("#pg-cmdk-list");
  const cmdkCloseBtn = cmdkBackdrop.querySelector("#pg-cmdk-close");
  let filteredItems = CMDK_ITEMS.slice();
  let activeIndex = 0;
  let lastFocusedEl = null;

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function isCurrentRoute(href) {
    if (!href || href.startsWith("http") || href.includes("#")) return false;
    const norm = (p) => (p || "/").replace(/\/+$/, "") || "/";
    return norm(window.location.pathname) === norm(href);
  }

  function toggleWarmDarkMode() {
    const existingBtn = document.querySelector(
      "#themeToggle, #themeBtn, #theme-toggle, [data-theme-toggle], button[aria-label*='theme' i], button[title*='theme' i], button[onclick*='toggleTheme' i]"
    );
    if (existingBtn && existingBtn !== cmdkFab && existingBtn !== fab) {
      existingBtn.click();
      return;
    }
    const root = document.documentElement;
    const isDark = root.getAttribute("data-theme") === "dark";
    if (isDark) {
      root.removeAttribute("data-theme");
      try { localStorage.setItem("pg-theme", "light"); } catch (_) {}
    } else {
      root.setAttribute("data-theme", "dark");
      try { localStorage.setItem("pg-theme", "dark"); } catch (_) {}
    }
  }

  function runCmdkItem(item) {
    if (!item) return;
    closeCmdk();
    if (item.action === "open-basics") {
      openBasicsModal();
      return;
    }
    if (item.action === "toggle-theme") {
      toggleWarmDarkMode();
      return;
    }
    if (item.external) {
      window.open(item.href, "_blank", "noopener,noreferrer");
      return;
    }
    if (item.href) {
      window.location.href = item.href;
    }
  }

  function renderCmdkList() {
    if (!filteredItems.length) {
      cmdkList.innerHTML = `<div class="pg-cmdk-empty">No matching pages, PDFs, or actions.</div>`;
      return;
    }
    if (activeIndex < 0) activeIndex = 0;
    if (activeIndex >= filteredItems.length) activeIndex = filteredItems.length - 1;

    const groups = [];
    const groupMap = new Map();
    filteredItems.forEach((item, idx) => {
      if (!groupMap.has(item.group)) {
        const arr = [];
        groupMap.set(item.group, arr);
        groups.push({ name: item.group, entries: arr });
      }
      groupMap.get(item.group).push({ item, idx });
    });

    cmdkList.innerHTML = groups.map((g) => `
      <div class="pg-cmdk-group-label">${escapeHtml(g.name)}</div>
      ${g.entries.map(({ item, idx }) => {
        const here = isCurrentRoute(item.href) ? `<span class="pg-cmdk-here">HERE</span>` : "";
        return `
          <button type="button" class="pg-cmdk-item${idx === activeIndex ? " active" : ""}" role="option" aria-selected="${idx === activeIndex ? "true" : "false"}" data-idx="${idx}">
            <span class="pg-cmdk-item-main">
              <span class="pg-cmdk-item-title">${escapeHtml(item.title)}${here}</span>
              <span class="pg-cmdk-item-sub">${escapeHtml(item.subtitle)}</span>
            </span>
            <span class="pg-cmdk-badge">${escapeHtml(item.badge)}</span>
          </button>
        `;
      }).join("")}
    `).join("");

    const activeEl = cmdkList.querySelector(".pg-cmdk-item.active");
    if (activeEl) activeEl.scrollIntoView({ block: "nearest" });
  }

  function filterCmdk(query) {
    const q = (query || "").trim().toLowerCase();
    if (!q) {
      filteredItems = CMDK_ITEMS.slice();
    } else {
      const terms = q.split(/\s+/);
      filteredItems = CMDK_ITEMS.filter((item) => {
        const hay = `${item.group} ${item.title} ${item.subtitle} ${item.keywords || ""} ${item.badge}`.toLowerCase();
        return terms.every((t) => hay.includes(t));
      });
    }
    activeIndex = 0;
    renderCmdkList();
  }

  function openCmdk() {
    closeModal();
    lastFocusedEl = document.activeElement;
    cmdkBackdrop.classList.add("open");
    cmdkInput.value = "";
    filterCmdk("");
    requestAnimationFrame(() => cmdkInput.focus());
  }

  function closeCmdk() {
    if (!cmdkBackdrop.classList.contains("open")) return;
    cmdkBackdrop.classList.remove("open");
    if (lastFocusedEl && typeof lastFocusedEl.focus === "function") {
      try { lastFocusedEl.focus(); } catch (_) {}
    }
    lastFocusedEl = null;
  }

  cmdkFab.addEventListener("click", openCmdk);
  cmdkCloseBtn.addEventListener("click", closeCmdk);
  cmdkBackdrop.addEventListener("click", (e) => {
    if (e.target === cmdkBackdrop) closeCmdk();
  });

  cmdkInput.addEventListener("input", (e) => filterCmdk(e.target.value));
  cmdkInput.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (filteredItems.length) {
        activeIndex = (activeIndex + 1) % filteredItems.length;
        renderCmdkList();
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (filteredItems.length) {
        activeIndex = (activeIndex - 1 + filteredItems.length) % filteredItems.length;
        renderCmdkList();
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (filteredItems[activeIndex]) {
        runCmdkItem(filteredItems[activeIndex]);
      }
    } else if (e.key === "Escape") {
      e.preventDefault();
      closeCmdk();
    }
  });

  cmdkList.addEventListener("click", (e) => {
    const btn = e.target.closest(".pg-cmdk-item");
    if (!btn) return;
    const idx = Number(btn.getAttribute("data-idx"));
    if (!Number.isNaN(idx) && filteredItems[idx]) {
      runCmdkItem(filteredItems[idx]);
    }
  });

  cmdkList.addEventListener("mousemove", (e) => {
    const btn = e.target.closest(".pg-cmdk-item");
    if (!btn) return;
    const idx = Number(btn.getAttribute("data-idx"));
    if (!Number.isNaN(idx) && idx !== activeIndex) {
      activeIndex = idx;
      cmdkList.querySelectorAll(".pg-cmdk-item").forEach((el) => {
        const isAct = Number(el.getAttribute("data-idx")) === activeIndex;
        el.classList.toggle("active", isAct);
        el.setAttribute("aria-selected", isAct ? "true" : "false");
      });
    }
  });

  window.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (cmdkBackdrop.classList.contains("open")) {
        closeCmdk();
      } else {
        openCmdk();
      }
      return;
    }
    if (e.key === "Escape") {
      if (cmdkBackdrop.classList.contains("open")) {
        closeCmdk();
      } else {
        closeModal();
      }
    }
  });

  // Inject shared museum-grade archival polish stylesheet if not already linked
  if (!document.querySelector('link[href*="archival_polish.css"]')) {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "/academy/assets/archival_polish.css";
    document.head.appendChild(link);
  }

  // Whisper-quiet archival reading progress bar for scrollable pages (skip slide decks)
  const path = window.location.pathname || "";
  if (!path.includes("slides") && !path.includes("pitch")) {
    const bar = document.createElement("div");
    bar.id = "pg-read-progress";
    bar.setAttribute("aria-hidden", "true");
    document.body.appendChild(bar);
    const updateProgress = () => {
      const doc = document.documentElement;
      const max = Math.max(1, doc.scrollHeight - doc.clientHeight);
      const pct = Math.min(100, Math.max(0, (window.scrollY / max) * 100));
      bar.style.width = pct.toFixed(1) + "%";
    };
    window.addEventListener("scroll", updateProgress, { passive: true });
    window.addEventListener("resize", updateProgress, { passive: true });
    updateProgress();
  }
})();
