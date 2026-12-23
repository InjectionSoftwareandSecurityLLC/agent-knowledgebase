/* KB// Phase 5: Routing Combos card (Settings) + Cost-at-List-Price card (Quota/Usage).
 * Self-contained standalone script injected by server.py without modifying app.js / app.css / index.html. */
(function () {
  "use strict";

  const esc = (s) =>
    String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)kb_csrf=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  async function api(path, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (opts.method && opts.method !== "GET") {
      const tok = csrfToken();
      if (tok) headers["X-CSRF-Token"] = tok;
    }
    const res = await fetch(path, Object.assign({}, opts, { headers, credentials: "same-origin" }));
    if (!res.ok) {
      let msg = `${res.status}`;
      try {
        const j = await res.json();
        msg = j.detail || j.error || msg;
      } catch (_e) {}
      throw new Error(msg);
    }
    return res.json();
  }

  function ensureStyles() {
    if (document.getElementById("kb-combos-costs-style")) return;
    const style = document.createElement("style");
    style.id = "kb-combos-costs-style";
    style.textContent = `
      .kb-p5-card {
        margin-top: 14px;
        padding: 14px 16px;
        border: 1px solid var(--border, rgba(255,255,255,0.12));
        border-radius: 10px;
        background: rgba(255,255,255,0.025);
      }
      .kb-p5-hdr {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        margin-bottom: 10px;
      }
      .kb-p5-hdr h3 { margin: 0; font-size: 14px; font-weight: 600; }
      .kb-p5-sub { font-size: 12px; color: var(--muted, #9aa4b2); margin: 0 0 10px; }
      .kb-p5-row {
        display: flex;
        flex-direction: column;
        gap: 6px;
        padding: 8px 10px;
        border: 1px solid var(--border, rgba(255,255,255,0.09));
        border-radius: 8px;
        margin-bottom: 8px;
      }
      .kb-p5-row-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
      }
      .kb-p5-name { font-weight: 600; font-size: 13px; }
      .kb-p5-pill {
        font-size: 10.5px;
        padding: 1px 6px;
        border-radius: 99px;
        background: rgba(255,255,255,0.08);
        color: var(--muted, #9aa4b2);
      }
      .kb-p5-input {
        width: 100%;
        box-sizing: border-box;
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 12px;
        padding: 6px 8px;
        border-radius: 6px;
        border: 1px solid var(--border, rgba(255,255,255,0.14));
        background: rgba(0,0,0,0.25);
        color: inherit;
      }
      .kb-p5-btns { display: flex; gap: 6px; flex-wrap: wrap; }
      .kb-p5-trace {
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 11.5px;
        padding: 8px;
        border-radius: 6px;
        background: rgba(0,0,0,0.28);
        margin-top: 6px;
        white-space: pre-wrap;
      }
      .kb-cost-tiles {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
        gap: 8px;
        margin-bottom: 12px;
      }
      .kb-cost-tile {
        padding: 10px 12px;
        border-radius: 8px;
        border: 1px solid var(--border, rgba(255,255,255,0.1));
        background: rgba(0,0,0,0.2);
      }
      .kb-cost-tile .lbl { font-size: 11px; color: var(--muted, #9aa4b2); text-transform: uppercase; letter-spacing: 0.04em; }
      .kb-cost-tile .val { font-size: 18px; font-weight: 700; margin-top: 2px; }
      .kb-cost-tile .meta { font-size: 11px; color: var(--muted, #9aa4b2); margin-top: 2px; }
      .kb-cost-table { width: 100%; border-collapse: collapse; font-size: 12px; }
      .kb-cost-table th, .kb-cost-table td {
        text-align: left;
        padding: 5px 6px;
        border-bottom: 1px solid var(--border, rgba(255,255,255,0.08));
      }
      .kb-cost-table th { color: var(--muted, #9aa4b2); font-weight: 500; font-size: 11px; text-transform: uppercase; }
      .kb-cost-table td.num, .kb-cost-table th.num { text-align: right; font-variant-numeric: tabular-nums; }
    `;
    document.head.appendChild(style);
  }

  // ---------------- Routing Combos (Settings) ----------------

  function mountCombosCard() {
    if (document.getElementById("settings-combos-card")) return;
    const anchor = document.getElementById("settings-quota-summary");
    if (!anchor) return;
    const parentCard = anchor.closest(".card") || anchor.parentElement;
    if (!parentCard || !parentCard.parentElement) return;

    const card = document.createElement("div");
    card.id = "settings-combos-card";
    card.className = "kb-p5-card";
    card.innerHTML = `
      <div class="kb-p5-hdr">
        <h3>Routing Combos</h3>
        <button id="kb-combos-refresh" type="button" class="btn ghost sm">↻ Refresh</button>
      </div>
      <p class="kb-p5-sub">Ordered <code>adapter/model</code> chains walked for auto chats, quota fallback, and <code>kb-tool delegate</code>. Exhausted, busy, vetoed, and usage-credit models are skipped automatically.</p>
      <div id="kb-combos-check" class="alert warn hidden" role="status"></div>
      <div id="kb-combos-list">Loading combos…</div>
      <div class="kb-p5-row" style="margin-top:10px">
        <div class="kb-p5-row-top">
          <span class="kb-p5-name">Add custom combo</span>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <input id="kb-combo-new-name" class="kb-p5-input" style="max-width:160px" placeholder="name (e.g. research)" />
          <input id="kb-combo-new-entries" class="kb-p5-input" style="flex:1;min-width:220px" placeholder="claude/sonnet, agy/gemini-4-neon-medium, opencode/big-pickle" />
          <button id="kb-combo-new-add" type="button" class="btn ghost sm">Add</button>
        </div>
      </div>
      <div id="kb-combos-status" class="kb-p5-sub" style="margin-top:6px"></div>
    `;
    parentCard.insertAdjacentElement("afterend", card);

    card.querySelector("#kb-combos-refresh").addEventListener("click", loadCombos);
    card.querySelector("#kb-combo-new-add").addEventListener("click", async () => {
      const name = (card.querySelector("#kb-combo-new-name").value || "").trim();
      const raw = (card.querySelector("#kb-combo-new-entries").value || "").trim();
      const entries = raw.split(/[,\n]+/).map((s) => s.trim()).filter(Boolean);
      const status = card.querySelector("#kb-combos-status");
      if (!name || !entries.length) {
        status.textContent = "Enter a combo name and at least one adapter/model entry.";
        return;
      }
      try {
        await api("/api/combos", { method: "POST", body: JSON.stringify({ name, entries }) });
        card.querySelector("#kb-combo-new-name").value = "";
        card.querySelector("#kb-combo-new-entries").value = "";
        status.textContent = `Saved combo '${name}'.`;
        loadCombos();
      } catch (e) {
        status.textContent = `Error: ${e.message}`;
      }
    });

    loadCombos();
  }

  // Unknown-model alarm (model_audit.py): a model nobody has scored is never auto-picked.
  async function checkModels() {
    const box = document.getElementById("kb-combos-check");
    if (!box) return;
    let a;
    try { a = await api("/api/combos/check"); } catch (_e) { return; }
    const parts = [];
    if ((a.unranked || []).length) parts.push(`Not scored yet, so never picked automatically: ${a.unranked.join(", ")}.`);
    if ((a.missing || []).length) parts.push(`In a chain, but no agent offers it: ${a.missing.join(", ")}.`);
    box.textContent = parts.join(" ");
    box.classList.toggle("hidden", !parts.length);
    // Say it once per finding, wherever the user is; after that the notice in Settings is enough.
    const seen = parts.join(" ");
    let last = "";
    try { last = localStorage.getItem("kb_model_audit") || ""; localStorage.setItem("kb_model_audit", seen); } catch (_e) {}
    if (seen && seen !== last && window.KBApp && window.KBApp.toast) window.KBApp.toast("Some models need a look: Settings > Routing Combos.", "warn", 6000);
  }

  // Nothing loads on the login page: init() runs before sign-in, and every call would be a 401.
  const signedIn = () => !!(window.KBApp && window.KBApp.signedIn && window.KBApp.signedIn());

  async function loadCombos() {
    if (!signedIn()) return;
    checkModels();
    const list = document.getElementById("kb-combos-list");
    if (!list) return;
    try {
      const data = await api("/api/combos");
      const combos = data.combos || {};
      const overrides = new Set(data.overrides || []);
      const names = Object.keys(combos);
      if (!names.length) {
        list.innerHTML = `<div class="kb-p5-sub">No combos configured.</div>`;
        return;
      }
      list.innerHTML = names.map((name) => {
        const items = combos[name] || [];
        const custom = overrides.has(name);
        return `
          <div class="kb-p5-row" data-combo="${esc(name)}">
            <div class="kb-p5-row-top">
              <div>
                <span class="kb-p5-name">${esc(name)}</span>
                ${custom ? `<span class="kb-p5-pill">custom</span>` : `<span class="kb-p5-pill">default</span>`}
              </div>
              <div class="kb-p5-btns">
                <button type="button" class="btn ghost sm kb-cmb-test">Test live</button>
                <button type="button" class="btn ghost sm kb-cmb-save">Save</button>
                ${custom ? `<button type="button" class="btn ghost sm kb-cmb-reset">Reset</button>` : ""}
              </div>
            </div>
            <input type="text" class="kb-p5-input kb-cmb-val" value="${esc(items.join(", "))}" />
            <div class="kb-p5-trace hidden"></div>
          </div>
        `;
      }).join("");

      list.querySelectorAll(".kb-p5-row[data-combo]").forEach((row) => {
        const name = row.getAttribute("data-combo");
        const input = row.querySelector(".kb-cmb-val");
        const traceEl = row.querySelector(".kb-p5-trace");
        const status = document.getElementById("kb-combos-status");

        row.querySelector(".kb-cmb-save").addEventListener("click", async () => {
          const entries = (input.value || "").split(/[,\n]+/).map((s) => s.trim()).filter(Boolean);
          try {
            await api("/api/combos", { method: "POST", body: JSON.stringify({ name, entries }) });
            if (status) status.textContent = `Saved '${name}'.`;
            loadCombos();
          } catch (e) {
            if (status) status.textContent = `Save failed: ${e.message}`;
          }
        });

        const resetBtn = row.querySelector(".kb-cmb-reset");
        if (resetBtn) {
          resetBtn.addEventListener("click", async () => {
            try {
              await api("/api/combos", { method: "POST", body: JSON.stringify({ name, entries: null }) });
              if (status) status.textContent = `Reset '${name}' to default.`;
              loadCombos();
            } catch (e) {
              if (status) status.textContent = `Reset failed: ${e.message}`;
            }
          });
        }

        row.querySelector(".kb-cmb-test").addEventListener("click", async () => {
          traceEl.classList.remove("hidden");
          traceEl.textContent = "Testing against live quota & cooldowns…";
          try {
            const res = await api("/api/combos/test", { method: "POST", body: JSON.stringify({ combo: name }) });
            const p = res.picked;
            const head = p ? `Picked: ${p.adapter}/${p.model} (${p.status}) [source=${res.source}]` : `Picked: NONE [source=${res.source}]`;
            const lines = (res.trace || []).map((t) => `${t.status === "picked" ? "✓" : "·"} ${t.entry} -> ${t.reason}`);
            traceEl.textContent = [head, ...lines].join("\n");
          } catch (e) {
            traceEl.textContent = `Test failed: ${e.message}`;
          }
        });
      });
    } catch (e) {
      list.innerHTML = `<div class="kb-p5-sub">Unable to load combos (${esc(e.message)}).</div>`;
    }
  }

  // ---------------- Cost-at-List-Price (Settings + Quota Drawer) ----------------

  let costGroupBy = "model";
  let costData = null;

  function buildCostsCardHtml(prefix) {
    return `
      <div class="kb-p5-hdr">
        <h3>Cost-at-List-Price Estimates</h3>
        <div class="kb-p5-btns">
          <button type="button" class="btn ghost sm kb-cost-tab" data-by="model">By Model</button>
          <button type="button" class="btn ghost sm kb-cost-tab" data-by="adapter">By Adapter</button>
          <button type="button" class="btn ghost sm kb-cost-tab" data-by="session">By Session</button>
          <button type="button" class="btn ghost sm kb-costs-refresh">↻ Refresh</button>
        </div>
      </div>
      <p class="kb-p5-sub">What usage would cost at published API list prices (subscriptions &amp; free tiers show <code>$0.00</code> metered spend). <code>~</code> marks estimated token/tier rates.</p>
      <div class="kb-cost-tiles" data-role="tiles"></div>
      <div data-role="table">Loading cost rollups…</div>
    `;
  }

  function wireCostsCard(card) {
    card.querySelector(".kb-costs-refresh").addEventListener("click", loadCosts);
    card.querySelectorAll(".kb-cost-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        costGroupBy = btn.getAttribute("data-by") || "model";
        renderCosts();
      });
    });
  }

  function mountCostsCard() {
    // 1. Mount right below Routing Combos in Settings so it is immediately visible in Settings.
    const combosCard = document.getElementById("settings-combos-card");
    if (combosCard && !document.getElementById("settings-costs-card")) {
      const sCard = document.createElement("div");
      sCard.id = "settings-costs-card";
      sCard.className = "kb-p5-card kb-costs-card";
      sCard.innerHTML = buildCostsCardHtml("settings");
      combosCard.insertAdjacentElement("afterend", sCard);
      wireCostsCard(sCard);
    }

    // 2. Also mount inside the Model/Quota drawer sheet right below Live Usage Windows.
    const anchor = document.getElementById("quota-windows-grid");
    if (anchor && anchor.parentElement && !document.getElementById("quota-costs-card")) {
      const qCard = document.createElement("div");
      qCard.id = "quota-costs-card";
      qCard.className = "kb-p5-card kb-costs-card";
      qCard.innerHTML = buildCostsCardHtml("quota");
      anchor.insertAdjacentElement("afterend", qCard);
      wireCostsCard(qCard);
    }

    loadCosts();
  }

  function fmtUsd(v, est) {
    return `${est ? "~" : ""}$${Number(v || 0).toFixed(2)}`;
  }

  function fmtToks(n) {
    const x = Number(n || 0);
    if (x >= 1e6) return `${(x / 1e6).toFixed(2)}M`;
    if (x >= 1e3) return `${(x / 1e3).toFixed(1)}k`;
    return String(x);
  }

  function renderCosts() {
    const cards = document.querySelectorAll(".kb-costs-card");
    if (!cards.length || !costData) return;

    const wins = costData.windows || {};
    const labels = [["today", "Today"], ["7d", "7 Days"], ["30d", "30 Days"], ["all", "All Time"]];
    const tilesHtml = labels.map(([k, lbl]) => {
      const w = wins[k] || {};
      return `
        <div class="kb-cost-tile">
          <div class="lbl">${lbl}</div>
          <div class="val">${fmtUsd(w.list_usd, w.estimated)}</div>
          <div class="meta">Metered $${Number(w.metered_usd || 0).toFixed(2)} · ${fmtToks(w.tokens)} tok · ${w.turns || 0} turns</div>
        </div>
      `;
    }).join("");

    const rows = costData[`by_${costGroupBy}`] || [];
    let tableHtml = `<div class="kb-p5-sub">No recorded usage in this window yet.</div>`;
    if (rows.length) {
      const colLabel = costGroupBy === "session" ? "Session" : (costGroupBy === "adapter" ? "Adapter" : "Model");
      tableHtml = `
        <table class="kb-cost-table">
          <thead>
            <tr>
              <th>${colLabel}</th>
              <th class="num">Turns</th>
              <th class="num">Tokens</th>
              <th class="num">List Price</th>
              <th class="num">Metered</th>
            </tr>
          </thead>
          <tbody>
            ${rows.slice(0, 15).map((r) => {
              const name = r.key || r.adapter || r.title || "";
              return `
                <tr>
                  <td>${esc(name)}</td>
                  <td class="num">${r.turns || 0}</td>
                  <td class="num">${fmtToks(r.tokens)}</td>
                  <td class="num">${fmtUsd(r.list_usd, r.estimated)}</td>
                  <td class="num">$${Number(r.metered_usd || 0).toFixed(2)}</td>
                </tr>
              `;
            }).join("")}
          </tbody>
        </table>
      `;
    }

    cards.forEach((card) => {
      const t = card.querySelector('[data-role="tiles"]');
      const w = card.querySelector('[data-role="table"]');
      if (t) t.innerHTML = tilesHtml;
      if (w) w.innerHTML = tableHtml;
      card.querySelectorAll(".kb-cost-tab").forEach((b) => {
        b.style.borderColor = (b.getAttribute("data-by") === costGroupBy) ? "var(--accent, #00e5ff)" : "";
      });
    });
  }

  async function loadCosts() {
    if (!signedIn()) return;
    try {
      costData = await api("/api/costs?days=30");
      renderCosts();
    } catch (e) {
      document.querySelectorAll('.kb-costs-card [data-role="table"]').forEach((wrap) => {
        wrap.innerHTML = `<div class="kb-p5-sub">Unable to load costs (${esc(e.message)}).</div>`;
      });
    }
  }

  function init() {
    ensureStyles();
    mountCombosCard();
    mountCostsCard();
    document.addEventListener("kb:signed-in", () => { loadCombos(); loadCosts(); });
    // Refresh cards whenever the user clicks Settings or opens the Model/Quota drawer (e.g. after login).
    document.addEventListener("click", (ev) => {
      const btn = ev.target && ev.target.closest ? ev.target.closest('[data-view="settings"], #model-pill, #settings-refresh-quota-btn') : null;
      if (btn) {
        setTimeout(() => {
          loadCombos();
          loadCosts();
        }, 120);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
