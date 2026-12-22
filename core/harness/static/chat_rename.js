/* KB// Rename a chat. Adds a ✎ button to every row in #session-list (next to ↺ and ×), and makes
 * double-clicking a chat's title, or tapping the title in the phone chat header, rename it.
 * Saves through KBApp.renameSession → PATCH /api/sessions/{id} {title}; the server allows a
 * title change even while a turn is running. Loaded by server.py's index() script list. */
(function (global) {
  "use strict";

  const app = () => global.KBApp || {};

  async function rename(sid) {
    const a = app();
    if (!sid || !a.renameSession) return;
    const sess = (a.sessions ? a.sessions() : []).find((s) => s.id === sid);
    const current = (sess && sess.title) || "";
    const next = global.prompt("Rename chat", current);
    if (next == null) return;
    const title = next.trim();
    if (!title || title === current) return;
    try {
      await a.renameSession(sid, title);
      if (a.toast) a.toast("Chat renamed.", "ok", 1800);
    } catch (ex) {
      if (a.toast) a.toast((ex && ex.message) || "Rename failed.", "err", 4000);
    }
  }

  function ensureStyles() {
    if (document.getElementById("kb-chat-rename-style")) return;
    const style = document.createElement("style");
    style.id = "kb-chat-rename-style";
    style.textContent = `
      .sess-rename {
        background: none; border: 0; color: var(--muted); cursor: pointer;
        width: 28px; height: 28px; border-radius: 6px; font-size: 14px; opacity: 0.45;
        display: inline-flex; align-items: center; justify-content: center; flex: none;
      }
      .sess-rename:hover { color: var(--accent, #00e5ff); opacity: 1; background: var(--surface-2, rgba(255,255,255,0.06)); }
    `;
    document.head.appendChild(style);
  }

  function decorate(list) {
    list.querySelectorAll(".sess-row").forEach((row) => {
      if (row.querySelector(".sess-rename")) return;
      const item = row.querySelector(".sess-item");
      const sid = item && item.dataset.sessionId;
      if (!sid) return;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sess-rename";
      btn.textContent = "✎";
      btn.title = "Rename chat";
      btn.setAttribute("aria-label", "Rename chat");
      btn.addEventListener("click", (e) => { e.stopPropagation(); rename(sid); });
      const del = row.querySelector(".sess-del");
      row.insertBefore(btn, del || null);
      item.addEventListener("dblclick", (e) => { e.preventDefault(); rename(sid); });
    });
  }

  function init() {
    const list = document.getElementById("session-list");
    if (!list) return;
    ensureStyles();
    decorate(list);
    new MutationObserver(() => decorate(list)).observe(list, { childList: true });
    // Phone chat header: the title text renames; the model line under it keeps opening the model sheet.
    document.addEventListener("click", (e) => {
      const t = e.target.closest && e.target.closest(".m-nav-center-title");
      if (!t) return;
      const a = app();
      const sid = a.currentSessionId && a.currentSessionId();
      if (!sid) return;
      e.stopPropagation();
      e.preventDefault();
      rename(sid);
    }, true);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
