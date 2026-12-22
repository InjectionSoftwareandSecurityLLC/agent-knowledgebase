/* Tab completion for the harness UI.
 *
 * One small engine, attached to any text field:
 *   - Chat composer: `/` commands at the start, `@path` to a file or folder in the chat's workspace.
 *   - Write-scope field: comma-separated paths in the selected workspace.
 *   - New-workspace path field: folders on this machine (~ allowed).
 *   - Mobile terminal line and the editor's `:` command line.
 *
 * Keys: Tab completes (the shared prefix first, then the highlighted item), Shift+Tab and the
 * arrows move, Enter picks when you've moved to an item (slash commands: always), Esc closes.
 * On phones, tap an item.
 */
(function (global) {
  "use strict";

  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function commonPrefix(list) {
    if (!list.length) return "";
    let p = list[0];
    for (const s of list.slice(1)) {
      let i = 0;
      while (i < p.length && i < s.length && p[i].toLowerCase() === s[i].toLowerCase()) i++;
      p = p.slice(0, i);
      if (!p) break;
    }
    return p;
  }

  // ------------------------------------------------------------------ data sources

  const listCache = new Map(); // key -> {at, entries}
  async function getJSON(url) {
    const res = await fetch(url, { credentials: "same-origin" });
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  }
  async function cachedList(key, url, pick) {
    const hit = listCache.get(key);
    if (hit && Date.now() - hit.at < 15000) return hit.entries;
    let entries = [];
    try { entries = pick(await getJSON(url)); } catch { entries = []; }
    listCache.set(key, { at: Date.now(), entries });
    return entries;
  }

  // Paths inside a workspace: "core/har" lists core/ and keeps names starting with "har".
  async function workspacePaths(wsId, query, { dirsOnly = false } = {}) {
    const q = query.replace(/^\.\//, "");
    const slash = q.lastIndexOf("/");
    const dir = slash >= 0 ? q.slice(0, slash) : "";
    const base = slash >= 0 ? q.slice(slash + 1) : q;
    const entries = await cachedList(`ws:${wsId}:${dir}`,
      `/api/files/list?workspace_id=${encodeURIComponent(wsId)}&path=${encodeURIComponent(dir)}&show_hidden=${base.startsWith(".")}`,
      (d) => d.entries || []);
    const low = base.toLowerCase();
    return entries
      .filter((e) => (!dirsOnly || e.is_dir) && e.name.toLowerCase().startsWith(low))
      .slice(0, 60)
      .map((e) => ({ value: e.path + (e.is_dir ? "/" : ""), label: e.name + (e.is_dir ? "/" : ""), desc: e.is_dir ? "folder" : "", isDir: e.is_dir }));
  }

  // Folders on this machine, for adding a workspace.
  async function hostDirs(query) {
    const q = query || "~/";
    const slash = q.lastIndexOf("/");
    const dir = slash >= 0 ? q.slice(0, slash + 1) : "";
    const base = slash >= 0 ? q.slice(slash + 1) : q;
    if (!dir) return [];
    const entries = await cachedList(`host:${dir}`, `/api/fs/dirs?path=${encodeURIComponent(dir)}`, (d) => d.dirs || []);
    const low = base.toLowerCase();
    return entries
      .filter((n) => n.toLowerCase().startsWith(low) && (base.startsWith(".") || !n.startsWith(".")))
      .slice(0, 60)
      .map((n) => ({ value: dir + n + "/", label: n + "/", desc: "", isDir: true }));
  }

  // ------------------------------------------------------------------ engine

  class Completer {
    /**
     * opts.context(value, caret) -> {start, end, query, kind} | null   (the token being completed)
     * opts.items(ctx) -> Promise<[{value, label, desc, isDir}]>
     * opts.menu: an existing element to render into (else a floating menu is made)
     * opts.onAccept(item, ctx): optional; return true to stop the default insert
     * opts.enterAccepts(ctx): Enter picks the highlighted item even before the arrows are used
     */
    constructor(input, opts) {
      this.input = input;
      this.opts = opts;
      this.items = [];
      this.active = 0;
      this.moved = false;
      this.ctx = null;
      this.seq = 0;
      this.menu = opts.menu || this._floatingMenu();
      input.setAttribute("autocomplete", "off");
      input.addEventListener("input", () => this.refresh());
      input.addEventListener("keydown", (e) => this._key(e), true);
      input.addEventListener("blur", () => setTimeout(() => this.close(), 150));
      if (opts.openOnFocus) input.addEventListener("focus", () => this.refresh());
    }

    _floatingMenu() {
      const m = document.createElement("div");
      m.className = "slash-menu complete-menu complete-float hidden";
      m.setAttribute("role", "listbox");
      document.body.appendChild(m);
      return m;
    }

    _place() {
      if (!this.menu.classList.contains("complete-float")) return;
      const r = this.input.getBoundingClientRect();
      const vv = global.visualViewport;
      const viewH = vv ? vv.height : global.innerHeight;
      const below = viewH - r.bottom;
      this.menu.style.left = `${Math.max(4, r.left)}px`;
      this.menu.style.width = `${Math.max(220, r.width)}px`;
      if (below < 200 && r.top > below) {
        this.menu.style.top = "";
        this.menu.style.bottom = `${global.innerHeight - r.top + 4}px`;
      } else {
        this.menu.style.bottom = "";
        this.menu.style.top = `${r.bottom + 4}px`;
      }
    }

    isOpen() { return !this.menu.classList.contains("hidden") && this.items.length > 0; }

    close() {
      this.menu.classList.add("hidden");
      this.items = [];
      this.moved = false;
    }

    async refresh() {
      const ctx = this.opts.context(this.input.value, this.input.selectionStart ?? this.input.value.length);
      const mySeq = ++this.seq;
      if (!ctx) { this.close(); return; }
      const items = await this.opts.items(ctx);
      if (mySeq !== this.seq) return; // a newer keystroke won
      this.ctx = ctx;
      this.items = items || [];
      this.active = 0;
      this.moved = false;
      this.render();
    }

    render() {
      if (!this.items.length) { this.close(); return; }
      this.menu.innerHTML = this.items
        .map((it, i) => `<button type="button" tabindex="-1" class="slash-item ${i === this.active ? "active" : ""}" data-i="${i}"><span class="slash-cmd">${esc(it.label)}</span>${it.desc ? `<span class="slash-desc">${esc(it.desc)}</span>` : ""}</button>`)
        .join("");
      this.menu.querySelectorAll(".slash-item").forEach((b) => {
        b.addEventListener("pointerdown", (e) => e.preventDefault()); // keep focus (and the phone keyboard) in the field
        b.addEventListener("click", () => this.accept(this.items[Number(b.dataset.i)], { viaClick: true }));
      });
      this.menu.classList.remove("hidden");
      this._place();
      const act = this.menu.querySelector(".slash-item.active");
      if (act && act.scrollIntoView) act.scrollIntoView({ block: "nearest" });
    }

    move(d) {
      if (!this.items.length) return;
      this.active = (this.active + d + this.items.length) % this.items.length;
      this.moved = true;
      this.render();
    }

    replaceToken(text) {
      const v = this.input.value;
      const { start, end } = this.ctx;
      this.input.value = v.slice(0, start) + text + v.slice(end);
      const caret = start + text.length;
      this.input.setSelectionRange(caret, caret);
      this.input.dispatchEvent(new Event("input", { bubbles: true }));
    }

    accept(item, how = {}) {
      if (!item || !this.ctx) return;
      if (this.opts.onAccept && this.opts.onAccept(item, this.ctx, how) === true) { this.close(); return; }
      const suffix = item.isDir || item.noSpace ? "" : (this.opts.suffix ?? " ");
      this.replaceToken(item.value + suffix); // input event re-opens the menu inside a folder
      if (!item.isDir) this.close();
      this.input.focus();
    }

    _key(e) {
      if (e.isComposing) return;
      if (e.key === "Tab" && !e.altKey && !e.ctrlKey && !e.metaKey) {
        if (!this.isOpen()) {
          // Tab on a field with something to complete opens the list; otherwise leave Tab alone.
          const ctx = this.opts.context(this.input.value, this.input.selectionStart ?? this.input.value.length);
          if (!ctx) return;
          e.preventDefault();
          this.refresh().then(() => { if (this.items.length === 1) this.accept(this.items[0]); });
          return;
        }
        e.preventDefault();
        e.stopPropagation();
        if (e.shiftKey) { this.move(-1); return; }
        if (this.items.length === 1) { this.accept(this.items[0]); return; }
        if (!this.moved) {
          const pre = commonPrefix(this.items.map((i) => i.value));
          if (pre.length > this.ctx.query.length) { this.replaceToken(pre); return; }
        }
        // First Tab marks the top item, the next Tab takes it (arrows pick another).
        if (this.moved) this.accept(this.items[this.active]);
        else this.move(0);
        return;
      }
      if (!this.isOpen()) return;
      if (e.key === "ArrowDown") { e.preventDefault(); e.stopPropagation(); this.move(1); return; }
      if (e.key === "ArrowUp") { e.preventDefault(); e.stopPropagation(); this.move(-1); return; }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); this.close(); return; }
      if (e.key === "Enter" && !e.shiftKey && (this.moved || (this.opts.enterAccepts && this.opts.enterAccepts(this.ctx)))) {
        e.preventDefault();
        e.stopImmediatePropagation();
        this.accept(this.items[this.active], { viaEnter: true });
      }
    }
  }

  // ------------------------------------------------------------------ wiring

  // The token under the caret that starts with `@` (path) or the whole line starting with `/` (command).
  function chatContext(value, caret) {
    const before = value.slice(0, caret);
    if (/^\/[^\n]*$/.test(before) && !/\s{2}/.test(before)) {
      return { kind: "slash", start: 0, end: value.indexOf("\n") >= 0 ? value.indexOf("\n") : value.length, query: before };
    }
    const m = before.match(/(^|\s)@([^\s@]*)$/);
    if (m) {
      const start = caret - m[2].length;
      let end = caret;
      while (end < value.length && !/\s/.test(value[end])) end++;
      return { kind: "path", start, end, query: m[2] };
    }
    return null;
  }

  function attachChat(app) {
    const ta = document.getElementById("chat-input");
    if (!ta || ta.dataset.completer) return null;
    ta.dataset.completer = "1";
    const c = new Completer(ta, {
      menu: document.getElementById("slash-menu"),
      context: chatContext,
      items: async (ctx) => {
        if (ctx.kind === "slash") {
          const q = ctx.query.toLowerCase();
          return app.slashCommands()
            .filter((s) => s.cmd.startsWith(q) && s.cmd !== ctx.query.trimEnd())
            .map((s) => ({ value: s.cmd, label: s.cmd, desc: s.desc, slash: true }));
        }
        return workspacePaths(app.currentWorkspaceId(), ctx.query);
      },
      enterAccepts: (ctx) => ctx.kind === "slash",
      onAccept: (item, ctx, how) => {
        // Picking a command by click or Enter runs it, like before; Tab only fills it in.
        if (item.slash && (how.viaClick || how.viaEnter)) {
          ta.value = "";
          ta.dispatchEvent(new Event("input", { bubbles: true }));
          app.runSlash(item.value);
          return true;
        }
        return false;
      },
    });
    return c;
  }

  function attachScope(app) {
    const inp = document.getElementById("ctrl-scope");
    if (!inp || inp.dataset.completer) return;
    inp.dataset.completer = "1";
    new Completer(inp, {
      suffix: "",
      openOnFocus: false,
      context: (v, caret) => {
        const before = v.slice(0, caret);
        const start = before.lastIndexOf(",") + 1;
        const lead = before.slice(start).match(/^\s*/)[0].length;
        let end = v.indexOf(",", caret);
        if (end < 0) end = v.length;
        return { kind: "path", start: start + lead, end, query: before.slice(start + lead) };
      },
      items: (ctx) => workspacePaths(app.scopeWorkspaceId(), ctx.query, { dirsOnly: false }),
    });
  }

  function attachWorkspacePath() {
    const inp = document.getElementById("ws-path");
    if (!inp || inp.dataset.completer) return;
    inp.dataset.completer = "1";
    new Completer(inp, {
      suffix: "",
      context: (v, caret) => {
        const q = v.slice(0, caret);
        if (!q.startsWith("/") && !q.startsWith("~")) return null;
        return { kind: "host", start: 0, end: v.length, query: q === "~" ? "~/" : q };
      },
      items: (ctx) => hostDirs(ctx.query),
    });
  }

  const KBComplete = {
    Completer,
    workspacePaths,
    hostDirs,
    chatContext,
    commonPrefix,
    // Called by app.js once the UI exists.
    init(app) {
      KBComplete.chat = attachChat(app);
      attachScope(app);
      attachWorkspacePath();
    },
    invalidate() { listCache.clear(); },
  };
  global.KBComplete = KBComplete;
})(window);
