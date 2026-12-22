/* KB// Phase 4: Full-text past-chat message search in the chats sidebar.
 * Hooks into #session-search without modifying app.js / index.html / app.css.
 * Queries GET /api/chat-search (SQLite FTS5 across active + imported sessions),
 * shows highlighted snippets, and jumps to the matching session & message on click. */
(function (global) {
  "use strict";

  const esc = (s) =>
    String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function renderSnippet(raw) {
    // Server wraps FTS5 matches in «...»
    return esc(raw || "").replace(/«([^»]+)»/g, "<mark class=\"kb-recall-mark\">$1</mark>");
  }

  let debounceTimer = 0;
  let lastQuery = "";
  let reqSeq = 0;

  function ensureStyles() {
    if (document.getElementById("kb-chat-search-style")) return;
    const style = document.createElement("style");
    style.id = "kb-chat-search-style";
    style.textContent = `
      #chat-msg-search-results {
        border-top: 1px solid var(--border, rgba(255,255,255,0.1));
        margin-top: 6px;
        padding: 6px 4px 10px;
      }
      #chat-msg-search-results.hidden { display: none; }
      .kb-recall-hdr {
        font-size: 11px;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        color: var(--muted, #9aa4b2);
        padding: 4px 8px 6px;
        display: flex;
        justify-content: space-between;
        align-items: center;
      }
      .kb-recall-hit {
        display: block;
        width: 100%;
        text-align: left;
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 6px 8px;
        margin-bottom: 4px;
        cursor: pointer;
        color: inherit;
      }
      .kb-recall-hit:hover {
        background: rgba(255,255,255,0.05);
        border-color: var(--border, rgba(255,255,255,0.12));
      }
      .kb-recall-top {
        display: flex;
        justify-content: space-between;
        gap: 6px;
        font-size: 12px;
        font-weight: 600;
        margin-bottom: 2px;
      }
      .kb-recall-title {
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }
      .kb-recall-badge {
        font-size: 10px;
        font-weight: 500;
        padding: 1px 5px;
        border-radius: 4px;
        background: rgba(255,255,255,0.08);
        color: var(--muted, #9aa4b2);
        flex-shrink: 0;
      }
      .kb-recall-snip {
        font-size: 11.5px;
        line-height: 1.35;
        color: var(--muted, #aab4c2);
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
        overflow: hidden;
      }
      .kb-recall-mark {
        background: rgba(0, 229, 255, 0.22);
        color: inherit;
        border-radius: 2px;
        padding: 0 2px;
      }
      .kb-recall-flash {
        outline: 2px solid var(--accent, #00e5ff);
        outline-offset: 2px;
        transition: outline-color 1.4s ease;
      }
      .kb-recall-actions {
        display: flex;
        gap: 6px;
        margin-top: 4px;
      }
      .kb-recall-act {
        font-size: 10.5px;
        padding: 1px 6px;
        border-radius: 4px;
        border: 1px solid var(--border, rgba(255,255,255,0.14));
        background: transparent;
        color: var(--muted, #9aa4b2);
        cursor: pointer;
      }
      .kb-recall-act:hover { color: inherit; border-color: var(--accent, #00e5ff); }
      .kb-recall-act.danger:hover { border-color: #ff5577; color: #ff7792; }
    `;
    document.head.appendChild(style);
  }

  function ensureContainer() {
    let box = document.getElementById("chat-msg-search-results");
    if (box) return box;
    const list = document.getElementById("session-list");
    if (!list || !list.parentElement) return null;
    box = document.createElement("div");
    box.id = "chat-msg-search-results";
    box.className = "hidden";
    list.parentElement.insertBefore(box, list.nextSibling);
    return box;
  }

  async function fetchSearch(q) {
    const app = global.KBApp || {};
    const url = `/api/chat-search?q=${encodeURIComponent(q)}&limit=20&include_imported=1`;
    if (typeof app.api === "function") {
      return await app.api(url);
    }
    const r = await fetch(url, { credentials: "same-origin" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  }

  function scrollToMessage(messageId, snippetPlain) {
    const tryFind = (attemptsLeft) => {
      const container = document.getElementById("messages");
      if (!container) return;
      let target =
        container.querySelector(`[data-message-id="${messageId}"]`) ||
        container.querySelector(`[data-msg-id="${messageId}"]`);
      if (!target && snippetPlain) {
        const needle = snippetPlain.replace(/[«»…]/g, "").trim().slice(0, 48).toLowerCase();
        if (needle.length >= 6) {
          for (const el of container.querySelectorAll(".msg, .message, article")) {
            if ((el.textContent || "").toLowerCase().includes(needle)) {
              target = el;
              break;
            }
          }
        }
      }
      if (target) {
        target.scrollIntoView({ behavior: "smooth", block: "center" });
        target.classList.add("kb-recall-flash");
        setTimeout(() => target.classList.remove("kb-recall-flash"), 1800);
        return;
      }
      if (attemptsLeft > 0) {
        setTimeout(() => tryFind(attemptsLeft - 1), 150);
      }
    };
    setTimeout(() => tryFind(10), 120);
  }

  function renderHits(box, query, hits) {
    if (!query || query.length < 2) {
      box.classList.add("hidden");
      box.innerHTML = "";
      return;
    }
    box.classList.remove("hidden");
    if (!hits || !hits.length) {
      box.innerHTML = `<div class="kb-recall-hdr"><span>Message matches</span><span>0</span></div>`;
      return;
    }
    const hdr = `<div class="kb-recall-hdr"><span>Message matches</span><span>${hits.length}</span></div>`;
    const rows = hits
      .map((h, idx) => {
        const src = h.source && h.source !== "harness" ? h.source : (h.adapter || "chat");
        const date = (h.created_at || "").slice(0, 10);
        const stateTag = h.archived ? "archived · " : "";
        const badge = `${stateTag}${src}${date ? " · " + date : ""}`;
        const restoreBtn = h.archived
          ? `<button type="button" class="kb-recall-act" data-restore-idx="${idx}" title="Restore chat to active sidebar">Restore</button>`
          : "";
        const purgeBtn = `<button type="button" class="kb-recall-act danger" data-purge-idx="${idx}" title="Permanently delete from harness DB and search">Permanently delete</button>`;
        return `
          <div class="kb-recall-hit" data-hit-idx="${idx}" role="button" tabindex="0">
            <div class="kb-recall-top">
              <span class="kb-recall-title">${esc(h.session_title || "Chat")}</span>
              <span class="kb-recall-badge">${esc(badge)}</span>
            </div>
            <div class="kb-recall-snip">${renderSnippet(h.snippet)}</div>
            <div class="kb-recall-actions">${restoreBtn}${purgeBtn}</div>
          </div>
        `;
      })
      .join("");
    box.innerHTML = hdr + rows;
    box.querySelectorAll(".kb-recall-hit").forEach((el) => {
      el.addEventListener("click", async (ev) => {
        if (ev.target.closest(".kb-recall-act")) return;
        const hit = hits[Number(el.dataset.hitIdx)];
        if (!hit) return;
        const app = global.KBApp || {};
        if (typeof app.openChat === "function") {
          await app.openChat(hit.session_id);
        }
        scrollToMessage(hit.message_id, hit.snippet);
      });
    });
    box.querySelectorAll("[data-restore-idx]").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const hit = hits[Number(btn.dataset.restoreIdx)];
        if (!hit) return;
        const app = global.KBApp || {};
        try {
          if (typeof app.api === "function") {
            await app.api(`/api/sessions/${hit.session_id}/unarchive`, { method: "POST" });
          }
          if (typeof app.toast === "function") app.toast("Chat restored to sidebar.", "ok", 2200);
          runSearch(lastQuery);
        } catch (err) {
          if (typeof app.toast === "function") app.toast(String(err.message || err), "err", 3000);
        }
      });
    });
    box.querySelectorAll("[data-purge-idx]").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const hit = hits[Number(btn.dataset.purgeIdx)];
        if (!hit) return;
        if (!confirm(`Permanently delete "${hit.session_title || "Chat"}" from harness.db and past-chat search? This cannot be undone.`)) return;
        const app = global.KBApp || {};
        try {
          if (typeof app.api === "function") {
            await app.api(`/api/sessions/${hit.session_id}?permanent=1`, { method: "DELETE" });
          }
          if (typeof app.toast === "function") app.toast("Chat permanently deleted.", "ok", 2200);
          runSearch(lastQuery);
        } catch (err) {
          if (typeof app.toast === "function") app.toast(String(err.message || err), "err", 3000);
        }
      });
    });
  }

  function runSearch(q) {
    const box = ensureContainer();
    if (!box) return;
    const trimmed = (q || "").trim();
    lastQuery = trimmed;
    if (trimmed.length < 2) {
      box.classList.add("hidden");
      box.innerHTML = "";
      return;
    }
    const seq = ++reqSeq;
    box.classList.remove("hidden");
    box.innerHTML = `<div class="kb-recall-hdr"><span>Searching messages…</span></div>`;
    fetchSearch(trimmed)
      .then((res) => {
        if (seq !== reqSeq || trimmed !== lastQuery) return;
        renderHits(box, trimmed, (res && res.hits) || []);
      })
      .catch(() => {
        if (seq !== reqSeq) return;
        box.classList.add("hidden");
      });
  }

  function relabelArchiveButtons() {
    const list = document.getElementById("session-list");
    if (!list) return;
    list.querySelectorAll(".sess-del").forEach((btn) => {
      btn.title = "Archive chat (hides from sidebar, keeps in past-chat search)";
    });
  }

  function init() {
    ensureStyles();
    const input = document.getElementById("session-search");
    if (!input) return;
    input.placeholder = "Filter chats or search messages...";
    input.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      const val = input.value;
      debounceTimer = setTimeout(() => runSearch(val), 220);
    });
    document.addEventListener("kb:sessions", () => setTimeout(relabelArchiveButtons, 0));
    relabelArchiveButtons();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})(window);
