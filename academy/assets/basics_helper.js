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

  const style = document.createElement("style");
  style.textContent = `
    .pg-basics-fab {
      position: fixed; right: 18px; bottom: 18px; z-index: 9990;
      background: #2b2622; color: #fbf7f0; border: 1.5px solid #9a4a22;
      border-radius: 999px; padding: 9px 15px; cursor: pointer;
      font-family: 'IBM Plex Sans Condensed', 'Segoe UI', sans-serif;
      font-size: 13px; letter-spacing: 0.05em; text-transform: uppercase;
      box-shadow: 0 6px 20px rgba(43, 38, 34, 0.22);
      display: flex; align-items: center; gap: 7px;
    }
    .pg-basics-fab:hover { background: #9a4a22; }
    .pg-basics-overlay {
      position: fixed; inset: 0; z-index: 9995;
      background: rgba(28, 24, 21, 0.56);
      display: none; align-items: center; justify-content: center; padding: 18px;
    }
    .pg-basics-overlay.open { display: flex; }
    .pg-basics-panel {
      width: 100%; max-width: 760px; max-height: 86vh; overflow-y: auto;
      background: #fbf7f0; color: #2b2622;
      border: 1.5px solid #9a4a22; border-radius: 10px; padding: 24px 26px;
      font-family: 'Source Serif 4', Georgia, serif;
      box-shadow: 0 18px 48px rgba(28, 24, 21, 0.35);
    }
    [data-theme="dark"] .pg-basics-panel {
      background: #26211d; color: #f3ede2; border-color: #c96d3b;
    }
    .pg-basics-head {
      display: flex; justify-content: space-between; align-items: baseline; gap: 12px;
      border-bottom: 1px solid rgba(43, 38, 34, 0.22); padding-bottom: 12px; margin-bottom: 16px;
    }
    [data-theme="dark"] .pg-basics-head { border-bottom-color: rgba(243, 237, 226, 0.2); }
    .pg-basics-title {
      font-family: 'Fraunces', Georgia, serif; font-size: 22px; font-weight: 600; margin: 0;
    }
    .pg-basics-close {
      background: #ece4d5; color: #2b2622; border: 1px solid rgba(43, 38, 34, 0.35);
      padding: 5px 11px; border-radius: 6px; cursor: pointer;
      font-family: 'IBM Plex Mono', Consolas, monospace; font-size: 12px;
    }
    [data-theme="dark"] .pg-basics-close { background: #322b25; color: #f3ede2; }
    .pg-basics-grid {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px;
    }
    @media (max-width: 680px) { .pg-basics-grid { grid-template-columns: 1fr; } }
    .pg-basics-card {
      background: #f3ede2; border: 1px solid rgba(43, 38, 34, 0.18);
      border-radius: 8px; padding: 13px 14px;
    }
    [data-theme="dark"] .pg-basics-card {
      background: #1c1815; border-color: rgba(243, 237, 226, 0.18);
    }
    .pg-basics-num {
      font-family: 'IBM Plex Mono', Consolas, monospace; font-size: 11px;
      color: #9a4a22; font-weight: 600; letter-spacing: 0.08em;
    }
    [data-theme="dark"] .pg-basics-num { color: #d47444; }
    .pg-basics-card h4 {
      font-family: 'Fraunces', Georgia, serif; font-size: 15.5px; margin: 4px 0 6px;
    }
    .pg-basics-card p { margin: 0; font-size: 14px; line-height: 1.5; opacity: 0.92; }
    @media print { .pg-basics-fab, .pg-basics-overlay { display: none !important; } }
  `;
  document.head.appendChild(style);

  const fab = document.createElement("button");
  fab.type = "button";
  fab.className = "pg-basics-fab";
  fab.setAttribute("aria-label", "Open 6 Plain Facts zero-background guide");
  fab.innerHTML = `<span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#d47444;"></span><span>New to Tech? 6 Plain Facts</span>`;

  const overlay = document.createElement("div");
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

  document.body.appendChild(fab);
  document.body.appendChild(overlay);

  function closeModal() { overlay.classList.remove("open"); }
  fab.addEventListener("click", () => overlay.classList.add("open"));
  overlay.addEventListener("click", (e) => { if (e.target === overlay) closeModal(); });
  overlay.querySelector("#pgBasicsClose").addEventListener("click", closeModal);
  window.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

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
