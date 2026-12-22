/* KB// Dock — resizable, rearrangeable split-pane layout for the harness views.
 *
 * Every view (chat, files/editor, terminal, tasks, health, settings) lives in a pane.
 * The layout is a tree: { t: "pane", v } | { t: "split", d: "row" | "col", c: [...], s: [fractions] }.
 * Desktop: split right/down, drag gutters to resize, drag a pane header onto another pane
 * (or the dock's outer edge) to move it, maximize, presets. Mobile (≤ 820px): at most two
 * panes stacked, touch-draggable gutter, swap; one-pane mode shows the view full-screen.
 * View elements are moved (never re-created), so terminal sessions, editors and chat keep state.
 */
(function (global) {
  "use strict";

  const VIEWS = {
    chat: { title: "Chat", el: "tab-chat" },
    kb: { title: "Files", el: "tab-kb" },
    terminal: { title: "Terminal", el: "tab-terminal" },
    voice: { title: "Voice", el: "tab-voice" },
    ops: { title: "Command", el: "tab-ops" },
    tasks: { title: "Tasks", el: "tab-tasks" },
    health: { title: "Health & Git", el: "tab-health" },
    settings: { title: "Settings", el: "tab-settings" },
  };
  const SPLIT_ORDER = ["terminal", "kb", "chat", "ops", "voice", "tasks", "health", "settings"];
  const LS_KEY = "kb.dock.v1";
  const MOBILE_MQ = global.matchMedia("(max-width: 820px)");
  const MAX_MOBILE_PANES = 2;

  const pane = (v) => ({ t: "pane", v });
  const split = (d, c, s) => ({ t: "split", d, c, s: s || c.map(() => 1 / c.length) });

  const PRESETS_DESKTOP = {
    "Chat": () => pane("chat"),
    "Chat | Files": () => split("row", [pane("chat"), pane("kb")], [0.42, 0.58]),
    "Chat | Terminal": () => split("row", [pane("chat"), pane("terminal")], [0.5, 0.5]),
    "Chat / Terminal": () => split("col", [pane("chat"), pane("terminal")], [0.64, 0.36]),
    "IDE: Chat | Files / Terminal": () =>
      split("row", [pane("chat"), split("col", [pane("kb"), pane("terminal")], [0.62, 0.38])], [0.36, 0.64]),
    "Files | Terminal": () => split("row", [pane("kb"), pane("terminal")], [0.56, 0.44]),
    "Voice | Chat": () => split("row", [pane("voice"), pane("chat")], [0.4, 0.6]),
    "Chat | Command": () => split("row", [pane("chat"), pane("ops")], [0.5, 0.5]),
    "Chat | Voice / Terminal": () =>
      split("row", [pane("chat"), split("col", [pane("voice"), pane("terminal")], [0.58, 0.42])], [0.5, 0.5]),
  };
  const PRESETS_MOBILE = {
    "Chat": () => pane("chat"),
    "Chat / Terminal": () => split("col", [pane("chat"), pane("terminal")], [0.6, 0.4]),
    "Files / Chat": () => split("col", [pane("kb"), pane("chat")], [0.55, 0.45]),
    "Files / Terminal": () => split("col", [pane("kb"), pane("terminal")], [0.6, 0.4]),
    "Voice": () => pane("voice"),
    "Voice / Chat": () => split("col", [pane("voice"), pane("chat")], [0.45, 0.55]),
    "Command / Chat": () => split("col", [pane("ops"), pane("chat")], [0.5, 0.5]),
  };

  // ------------------------------------------------------------------ state

  const st = {
    root: null,
    dock: null,
    stash: null,
    desktop: { tree: pane("chat"), focus: "chat" },
    mobile: { tree: pane("chat"), focus: "chat" },
    custom: {},
    max: null,
    listeners: [],
    ready: false,
  };

  const isMobile = () => MOBILE_MQ.matches;
  const cur = () => (isMobile() ? st.mobile : st.desktop);
  const clone = (x) => JSON.parse(JSON.stringify(x));

  function load() {
    try {
      const raw = JSON.parse(localStorage.getItem(LS_KEY) || "null");
      if (raw && typeof raw === "object") {
        for (const k of ["desktop", "mobile"]) {
          if (raw[k] && raw[k].tree) {
            const t = normalize(raw[k].tree, k === "mobile");
            if (t) st[k] = { tree: t, focus: raw[k].focus || viewsOf(t)[0] };
          }
        }
        if (raw.custom && typeof raw.custom === "object") st.custom = raw.custom;
      }
    } catch { /* corrupt layout: fall back to defaults */ }
  }

  function save() {
    try {
      localStorage.setItem(LS_KEY, JSON.stringify({ desktop: st.desktop, mobile: st.mobile, custom: st.custom }));
    } catch { /* storage full or disabled */ }
  }

  // ------------------------------------------------------------------ tree helpers

  function viewsOf(node, out = []) {
    if (!node) return out;
    if (node.t === "pane") out.push(node.v);
    else node.c.forEach((c) => viewsOf(c, out));
    return out;
  }

  function normalize(node, mobile = false, seen = new Set()) {
    if (!node) return null;
    if (node.t === "pane") {
      if (!VIEWS[node.v] || seen.has(node.v)) return null;
      seen.add(node.v);
      return pane(node.v);
    }
    if (node.t !== "split" || !Array.isArray(node.c)) return null;
    const kids = [];
    const sizes = [];
    node.c.forEach((c, i) => {
      const n = normalize(c, mobile, seen);
      if (!n) return;
      const sz = Number((node.s || [])[i]) || 1 / node.c.length;
      // Flatten a child split with the same direction into this one.
      if (n.t === "split" && n.d === node.d) {
        n.c.forEach((cc, j) => { kids.push(cc); sizes.push(sz * n.s[j]); });
      } else {
        kids.push(n);
        sizes.push(sz);
      }
    });
    if (!kids.length) return null;
    if (kids.length === 1) return kids[0];
    const total = sizes.reduce((a, b) => a + b, 0) || 1;
    let out = split(node.d === "col" ? "col" : "row", kids, sizes.map((x) => x / total));
    if (mobile) {
      // Mobile: a single column of at most two panes.
      const vs = viewsOf(out).slice(0, MAX_MOBILE_PANES);
      out = vs.length === 1 ? pane(vs[0]) : split("col", vs.map(pane), out.d === "col" && out.c.length === 2 ? out.s : [0.55, 0.45]);
    }
    return out;
  }

  function findPane(node, v, parent = null, idx = -1) {
    if (!node) return null;
    if (node.t === "pane") return node.v === v ? { node, parent, idx } : null;
    for (let i = 0; i < node.c.length; i++) {
      const r = findPane(node.c[i], v, node, i);
      if (r) return r;
    }
    return null;
  }

  function removeView(tree, v) {
    const t = clone(tree);
    const hit = findPane(t, v);
    if (!hit) return t;
    if (!hit.parent) return null;
    const p = hit.parent;
    const freed = p.s[hit.idx];
    p.c.splice(hit.idx, 1);
    p.s.splice(hit.idx, 1);
    const n = Math.min(hit.idx, p.s.length - 1);
    if (n >= 0) p.s[n] += freed;
    return normalize(t, isMobile());
  }

  function insertNear(tree, target, v, zone) {
    let t = clone(tree);
    if (viewsOf(t).includes(v)) t = removeView(t, v) || pane(target);
    if (!findPane(t, target)) target = viewsOf(t)[0];
    if (zone === "center") return replaceView(t, target, v);
    const d = zone === "left" || zone === "right" ? "row" : "col";
    const before = zone === "left" || zone === "top";
    const wrap = (node) => {
      if (node.t === "pane") {
        if (node.v !== target) return node;
        const kids = before ? [pane(v), pane(target)] : [pane(target), pane(v)];
        return split(d, kids, [0.5, 0.5]);
      }
      node.c = node.c.map(wrap);
      return node;
    };
    return normalize(wrap(t), isMobile());
  }

  function insertAtRoot(tree, v, zone) {
    let t = clone(tree);
    if (viewsOf(t).includes(v)) t = removeView(t, v);
    if (!t) return pane(v);
    const d = zone === "left" || zone === "right" ? "row" : "col";
    const before = zone === "left" || zone === "top";
    return normalize(split(d, before ? [pane(v), t] : [t, pane(v)], before ? [0.34, 0.66] : [0.66, 0.34]), isMobile());
  }

  function replaceView(tree, oldV, newV) {
    const t = clone(tree);
    const a = findPane(t, oldV);
    const b = findPane(t, newV);
    if (a && b) { a.node.v = newV; b.node.v = oldV; return t; } // swap
    if (a) a.node.v = newV;
    return t;
  }

  // ------------------------------------------------------------------ rendering

  function emit() {
    const c = cur();
    const info = { visible: visibleViews(), focused: c.focus, mobile: isMobile(), maximized: st.max };
    st.listeners.forEach((fn) => { try { fn(info); } catch (e) { console.error(e); } });
    global.dispatchEvent(new CustomEvent("dock:layout", { detail: info }));
  }

  function visibleViews() {
    return st.max ? [st.max] : viewsOf(cur().tree);
  }

  function stashAll() {
    Object.values(VIEWS).forEach((meta) => {
      const el = document.getElementById(meta.el);
      if (el && el.parentElement !== st.stash) st.stash.appendChild(el);
    });
  }

  function render() {
    if (!st.dock) return;
    const c = cur();
    if (!viewsOf(c.tree).includes(c.focus)) c.focus = viewsOf(c.tree)[0];
    if (st.max && !viewsOf(c.tree).includes(st.max)) st.max = null;
    stashAll();
    st.dock.innerHTML = "";
    const tree = st.max ? pane(st.max) : c.tree;
    const single = tree.t === "pane";
    st.dock.classList.toggle("dock-mobile", isMobile());
    st.dock.classList.toggle("dock-single", single);
    st.dock.appendChild(build(tree, single));
    save();
    emit();
  }

  function build(node, single) {
    if (node.t === "pane") return buildPane(node.v, single);
    const el = document.createElement("div");
    el.className = `dock-split ${node.d}`;
    node.c.forEach((child, i) => {
      if (i > 0) el.appendChild(buildGutter(node, i - 1));
      const ce = build(child, false);
      ce.style.flex = `${node.s[i]} 1 0px`;
      el.appendChild(ce);
    });
    return el;
  }

  function optionList(selected) {
    return Object.entries(VIEWS)
      .map(([id, m]) => `<option value="${id}" ${id === selected ? "selected" : ""}>${m.title}</option>`)
      .join("");
  }

  function buildPane(v, single) {
    const c = cur();
    const mobile = isMobile();
    const count = viewsOf(c.tree).length;
    const canSplit = SPLIT_ORDER.some((x) => !viewsOf(c.tree).includes(x)) && (!mobile || count < MAX_MOBILE_PANES);
    const el = document.createElement("div");
    el.className = `dock-pane${c.focus === v ? " focused" : ""}`;
    el.dataset.view = v;
    const btn = (act, label, title, show = true) =>
      show ? `<button type="button" class="dock-btn" data-dock="${act}" title="${title}" aria-label="${title}">${label}</button>` : "";
    el.innerHTML = `
      <div class="dock-head">
        ${mobile ? "" : `<span class="dock-grip" title="Drag to move this pane" aria-hidden="true">⠿</span>`}
        <select class="dock-view-select" aria-label="View shown in this pane">${optionList(v)}</select>
        ${v === "chat" ? `<button type="button" class="dock-btn dock-x-sessions" data-dock="sessions" title="Chat sessions" aria-label="Chat sessions">☰</button>` : ""}
        <span class="dock-spacer"></span>
        <div class="dock-acts">
          ${btn("split-row", "◫", "Split right", canSplit && !mobile && !st.max)}
          ${btn("split-col", "⊟", "Split down", canSplit && !st.max)}
          ${btn("swap", "⇅", "Swap panes", mobile && count === 2 && !st.max)}
          ${btn("max", st.max ? "🗗" : "⤢", st.max ? "Restore layout" : "Maximize", count > 1)}
          ${btn("close", "✕", "Close pane", count > 1 && !st.max)}
        </div>
      </div>
      <div class="dock-body"></div>`;
    const body = el.querySelector(".dock-body");
    const viewEl = document.getElementById(VIEWS[v].el);
    if (viewEl) {
      viewEl.classList.add("active");
      body.appendChild(viewEl);
    }
    el.querySelector(".dock-view-select").addEventListener("change", (e) => {
      const nv = e.target.value;
      c.tree = replaceView(c.tree, v, nv);
      c.focus = nv;
      render();
    });
    el.querySelectorAll("[data-dock]").forEach((b) => b.addEventListener("click", (e) => {
      e.stopPropagation();
      paneAction(v, b.dataset.dock);
    }));
    el.addEventListener("pointerdown", () => setFocus(v), true);
    el.addEventListener("focusin", () => setFocus(v));
    if (!mobile) wireDrag(el.querySelector(".dock-head"), v);
    if (single && mobile) el.classList.add("dock-pane-solo");
    return el;
  }

  function setFocus(v) {
    const c = cur();
    if (c.focus === v) return;
    c.focus = v;
    st.dock.querySelectorAll(".dock-pane").forEach((p) => p.classList.toggle("focused", p.dataset.view === v));
    save();
    emit();
  }

  function nextFreeView() {
    const vs = viewsOf(cur().tree);
    return SPLIT_ORDER.find((x) => !vs.includes(x)) || null;
  }

  function paneAction(v, act) {
    const c = cur();
    if (act === "split-row" || act === "split-col") {
      const nv = nextFreeView();
      if (!nv) return;
      c.tree = insertNear(c.tree, v, nv, act === "split-row" ? "right" : "bottom");
      c.focus = nv;
    } else if (act === "close") {
      const t = removeView(c.tree, v);
      if (t) c.tree = t;
    } else if (act === "max") {
      st.max = st.max ? null : v;
    } else if (act === "swap") {
      if (c.tree.t === "split") { c.tree.c.reverse(); c.tree.s.reverse(); }
    } else if (act === "sessions") {
      global.dispatchEvent(new CustomEvent("dock:action", { detail: { view: v, action: "sessions" } }));
      return;
    }
    render();
  }

  // ------------------------------------------------------------------ gutters (resize)

  function buildGutter(node, i) {
    const g = document.createElement("div");
    g.className = "dock-gutter";
    g.setAttribute("role", "separator");
    g.setAttribute("aria-orientation", node.d === "row" ? "vertical" : "horizontal");
    g.tabIndex = 0;
    g.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      const parentEl = g.parentElement;
      const rect = parentEl.getBoundingClientRect();
      const total = node.d === "row" ? rect.width : rect.height;
      const a = g.previousElementSibling;
      const b = g.nextElementSibling;
      const start = node.d === "row" ? e.clientX : e.clientY;
      const s0 = node.s[i];
      const s1 = node.s[i + 1];
      const minFrac = Math.min((isMobile() ? 70 : 120) / Math.max(total, 1), (s0 + s1) / 2);
      try { g.setPointerCapture(e.pointerId); } catch { /* synthetic or already-released pointer */ }
      g.classList.add("dragging");
      document.body.classList.add("dock-resizing", node.d === "row" ? "dock-resizing-x" : "dock-resizing-y");
      const move = (ev) => {
        const pos = node.d === "row" ? ev.clientX : ev.clientY;
        let d = (pos - start) / Math.max(total, 1);
        d = Math.max(minFrac - s0, Math.min(s1 - minFrac, d));
        node.s[i] = s0 + d;
        node.s[i + 1] = s1 - d;
        a.style.flex = `${node.s[i]} 1 0px`;
        b.style.flex = `${node.s[i + 1]} 1 0px`;
      };
      const up = () => {
        g.removeEventListener("pointermove", move);
        g.removeEventListener("pointerup", up);
        g.removeEventListener("pointercancel", up);
        g.classList.remove("dragging");
        document.body.classList.remove("dock-resizing", "dock-resizing-x", "dock-resizing-y");
        save();
        emit();
      };
      g.addEventListener("pointermove", move);
      g.addEventListener("pointerup", up);
      g.addEventListener("pointercancel", up);
    });
    // Keyboard resize for accessibility: arrows move the split by 5%.
    g.addEventListener("keydown", (e) => {
      const keys = node.d === "row" ? ["ArrowLeft", "ArrowRight"] : ["ArrowUp", "ArrowDown"];
      const k = keys.indexOf(e.key);
      if (k < 0) return;
      e.preventDefault();
      const d = k === 0 ? -0.05 : 0.05;
      if (node.s[i] + d < 0.1 || node.s[i + 1] - d < 0.1) return;
      node.s[i] += d;
      node.s[i + 1] -= d;
      g.previousElementSibling.style.flex = `${node.s[i]} 1 0px`;
      g.nextElementSibling.style.flex = `${node.s[i + 1]} 1 0px`;
      save();
      emit();
    });
    g.addEventListener("dblclick", () => {
      const sum = node.s[i] + node.s[i + 1];
      node.s[i] = node.s[i + 1] = sum / 2;
      render();
    });
    return g;
  }

  // ------------------------------------------------------------------ drag to move (desktop)

  function wireDrag(head, v) {
    head.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.target.closest("select, button")) return;
      const sx = e.clientX;
      const sy = e.clientY;
      let dragging = false;
      let ghost = null;
      let drop = null;
      let target = null;
      const indicator = () => {
        if (!drop) {
          drop = document.createElement("div");
          drop.className = "dock-drop";
          document.body.appendChild(drop);
        }
        return drop;
      };
      const move = (ev) => {
        if (!dragging) {
          if (Math.hypot(ev.clientX - sx, ev.clientY - sy) < 6) return;
          dragging = true;
          ghost = document.createElement("div");
          ghost.className = "dock-ghost";
          ghost.textContent = VIEWS[v].title;
          document.body.appendChild(ghost);
          document.body.classList.add("dock-dragging");
        }
        ghost.style.left = `${ev.clientX + 12}px`;
        ghost.style.top = `${ev.clientY + 10}px`;
        target = hitTest(ev.clientX, ev.clientY, v);
        const ind = indicator();
        if (!target) { ind.style.display = "none"; return; }
        const r = target.rect;
        const z = target.zone;
        let box = { l: r.left, t: r.top, w: r.width, h: r.height };
        if (z === "left") box.w = r.width / 2;
        if (z === "right") { box.l = r.left + r.width / 2; box.w = r.width / 2; }
        if (z === "top") box.h = r.height / 2;
        if (z === "bottom") { box.t = r.top + r.height / 2; box.h = r.height / 2; }
        Object.assign(ind.style, { display: "block", left: `${box.l}px`, top: `${box.t}px`, width: `${box.w}px`, height: `${box.h}px` });
        ind.dataset.label = target.root ? `Dock ${z} edge` : z === "center" ? `Swap with ${VIEWS[target.view].title}` : `Place ${z}`;
      };
      const up = () => {
        document.removeEventListener("pointermove", move);
        document.removeEventListener("pointerup", up);
        document.removeEventListener("pointercancel", up);
        document.body.classList.remove("dock-dragging");
        if (ghost) ghost.remove();
        if (drop) drop.remove();
        if (!dragging || !target) return;
        const c = cur();
        c.tree = target.root ? insertAtRoot(c.tree, v, target.zone) : insertNear(c.tree, target.view, v, target.zone);
        c.focus = v;
        st.max = null;
        render();
      };
      document.addEventListener("pointermove", move);
      document.addEventListener("pointerup", up);
      document.addEventListener("pointercancel", up);
    });
  }

  function hitTest(x, y, self) {
    const dr = st.dock.getBoundingClientRect();
    const EDGE = 18;
    if (x < dr.left || x > dr.right || y < dr.top || y > dr.bottom) return null;
    const edges = { left: x - dr.left, right: dr.right - x, top: y - dr.top, bottom: dr.bottom - y };
    const nearest = Object.entries(edges).sort((a, b) => a[1] - b[1])[0];
    if (nearest[1] < EDGE && viewsOf(cur().tree).length > 1) {
      return { root: true, zone: nearest[0], rect: dr };
    }
    const el = document.elementFromPoint(x, y);
    const p = el && el.closest(".dock-pane");
    if (!p || p.dataset.view === self) return null;
    const r = p.getBoundingClientRect();
    const rx = (x - r.left) / r.width;
    const ry = (y - r.top) / r.height;
    const dists = { left: rx, right: 1 - rx, top: ry, bottom: 1 - ry };
    const [zone, dist] = Object.entries(dists).sort((a, b) => a[1] - b[1])[0];
    return { root: false, view: p.dataset.view, zone: dist > 0.28 ? "center" : zone, rect: r };
  }

  // ------------------------------------------------------------------ public API

  const api = {
    VIEWS,
    get ready() { return st.ready; },

    init(rootEl) {
      st.root = rootEl;
      st.dock = document.createElement("div");
      st.dock.id = "dock";
      st.dock.className = "dock";
      st.stash = document.createElement("div");
      st.stash.id = "dock-stash";
      st.stash.className = "hidden";
      rootEl.appendChild(st.dock);
      rootEl.appendChild(st.stash);
      load();
      MOBILE_MQ.addEventListener("change", () => { st.max = null; render(); });
      global.addEventListener("keydown", (e) => {
        // Alt+1..8 focuses/opens a view; Alt+\ splits the focused pane to the right.
        if (!e.altKey || e.ctrlKey || e.metaKey) return;
        const ids = Object.keys(VIEWS);
        const n = Number(e.key);
        if (n >= 1 && n <= ids.length) { e.preventDefault(); api.show(ids[n - 1], { split: e.shiftKey }); }
        if (e.key === "\\") { e.preventDefault(); paneAction(cur().focus, isMobile() ? "split-col" : "split-row"); }
      });
      st.ready = true;
      render();
    },

    /** Focus a view; if hidden, replace the focused pane (or open beside it with {split: true}). */
    show(v, opts = {}) {
      if (!VIEWS[v]) return;
      const c = cur();
      if (st.max && st.max !== v) st.max = null;
      if (viewsOf(c.tree).includes(v)) {
        c.focus = v;
        render();
        const p = st.dock.querySelector(`.dock-pane[data-view="${v}"]`);
        if (p) { p.classList.add("dock-flash"); setTimeout(() => p.classList.remove("dock-flash"), 450); }
        return;
      }
      const mobile = isMobile();
      const count = viewsOf(c.tree).length;
      if (opts.split && (!mobile || count < MAX_MOBILE_PANES)) {
        c.tree = insertNear(c.tree, c.focus, v, mobile || opts.dir === "col" ? "bottom" : "right");
      } else if (opts.split && mobile) {
        // Two panes already: replace the one that isn't focused.
        const other = viewsOf(c.tree).find((x) => x !== c.focus);
        c.tree = replaceView(c.tree, other, v);
      } else {
        c.tree = replaceView(c.tree, c.focus, v);
      }
      c.focus = v;
      render();
    },

    hide(v) {
      const c = cur();
      if (st.max === v) st.max = null;
      const t = removeView(c.tree, v);
      if (t) { c.tree = t; render(); }
    },

    toggle(v, opts = {}) {
      if (api.isVisible(v)) api.hide(v);
      else api.show(v, { split: true, ...opts });
    },

    isVisible(v) { return visibleViews().includes(v); },
    focused() { return cur().focus; },
    onChange(fn) { st.listeners.push(fn); },

    presets() {
      const builtin = Object.keys(isMobile() ? PRESETS_MOBILE : PRESETS_DESKTOP);
      return { builtin, custom: Object.keys(st.custom) };
    },

    applyPreset(name) {
      const c = cur();
      const make = (isMobile() ? PRESETS_MOBILE : PRESETS_DESKTOP)[name];
      const tree = make ? make() : st.custom[name] ? clone(st.custom[name]) : null;
      const t = normalize(tree, isMobile());
      if (!t) return;
      c.tree = t;
      c.focus = viewsOf(t)[0];
      st.max = null;
      render();
    },

    saveCustom(name) {
      const n = String(name || "").trim().slice(0, 40);
      if (!n) return;
      st.custom[n] = clone(cur().tree);
      save();
    },

    deleteCustom(name) { delete st.custom[name]; save(); },
    reset() { api.applyPreset("Chat"); },
    render,
  };

  global.KBDock = api;
})(window);
