/* KB// reading place: a live view never moves what someone is reading.
 *
 * The reader's own scrolling decides what is on screen. A view follows the newest content only while the
 * reader is at the newest end; anywhere else it keeps the line they are on exactly where it is, and a small
 * button says something new has arrived and goes there. Every view that updates by itself uses this file:
 *
 *   KBReading.view(box, options).update(draw, mark)   redraw a scrolling box; `mark` changes when there is something new
 *   KBReading.patch(el, html)                         like innerHTML, but only what differs is touched, so inner scroll
 *                                                     positions, opened folds, focus and selected text survive
 *   KBReading.keep(el, draw)                          redraw part of a page inside some scrolling pane, without moving it
 *
 * Options: newest "end" (chats, logs) or "start" (lists with the newest first); button: an element to use instead of
 * a new one; always: show the button whenever the reader is away from the newest; slot: where to put a new button;
 * stay: never follow; more(): the reader got to the end of what is drawn: draw more below and return true, or return
 * false if that is all; followed(): the view follows the newest again; jumped(): the button was pressed.
 */
(function (global) {
  "use strict";
  const views = new WeakMap();
  const ARROW = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>';
  const FOLLOW = 4;   // this close to the newest end counts as being there
  const CATCH = 40;   // scrolling towards the end and getting this close does too

  // ---- patching ------------------------------------------------------------
  const ours = (n) => n.nodeType === 1 && n.hasAttribute("data-reading");
  const keyOf = (n) => (n.nodeType === 1 && (n.dataset.key || n.id || n.dataset.stepKey || n.dataset.step)) || "";

  // A spinner is never turned into something else: phones can keep the old spin going on a reused element, so a
  // finished step's check mark would turn too. It is replaced instead.
  const spins = (n) => n.nodeType === 1 && n.matches(".spinner, .ops-ico.run");

  function patch(el, html) {
    const t = document.createElement("template");
    t.innerHTML = html;
    children(el, t.content);
  }
  function children(to, from) {
    const wanted = [...from.childNodes], need = new Set(wanted.map(keyOf).filter(Boolean)), keyed = new Map();
    for (const n of to.childNodes) {
      const k = keyOf(n);
      if (k && !ours(n)) keyed.has(k) ? keyed.get(k).push(n) : keyed.set(k, [n]);
    }
    let at = to.firstChild;
    const drop = () => { const n = at; at = at.nextSibling; n.remove(); };
    for (const want of wanted) {
      const key = keyOf(want);
      // What is gone goes first: the nodes that stay are then in place, and moving one would lose its scroll position.
      while (at && (ours(at) || (keyOf(at) && !need.has(keyOf(at))))) ours(at) ? (at = at.nextSibling) : drop();
      let have = null;
      if (key) {
        have = (keyed.get(key) || []).shift() || null;
        if (have) while (at && at !== have && !ours(at) && !keyOf(at)) drop();
        if (have && have.nodeName !== want.nodeName) { if (have === at) at = at.nextSibling; have.remove(); have = null; }
      } else if (at && !keyOf(at)) {
        let n = at;
        while (n && !keyOf(n) && n.nodeName !== want.nodeName) n = n.nextSibling;
        if (n && !keyOf(n) && !ours(n)) { while (at !== n) drop(); have = n; }
      }
      if (have && spins(have) !== spins(want)) { if (have === at) at = at.nextSibling; have.remove(); have = null; }
      if (!have) { to.insertBefore(want, at); continue; }
      if (have === at) at = at.nextSibling; else to.insertBefore(have, at);
      node(have, want);
    }
    while (at) ours(at) ? (at = at.nextSibling) : drop();
  }
  function node(have, want) {
    if (have.nodeType !== 1) { text(have, want.data); return; }
    if (have.isEqualNode(want)) return;
    const fold = have.nodeName === "DETAILS";  // whether a fold is open is the reader's choice
    for (const a of want.attributes) if (!(fold && a.name === "open") && have.getAttribute(a.name) !== a.value) have.setAttribute(a.name, a.value);
    for (const a of [...have.attributes]) if (!(fold && a.name === "open") && !want.hasAttribute(a.name)) have.removeAttribute(a.name);
    children(have, want);
  }
  function text(n, now) {
    if (n.data === now) return;
    if (now.startsWith(n.data)) n.appendData(now.slice(n.data.length)); else n.data = now;
  }

  // ---- the line being read -------------------------------------------------
  const scrolls = (el) => /auto|scroll/.test(getComputedStyle(el).overflowY);

  // The element at the top edge of the box, and those around it, each with its distance from that edge. After a redraw
  // the innermost one that is still there goes back to its distance.
  function place(box, held) {
    const r = box.getBoundingClientRect(), edge = r.top, chain = [];
    const note = (el) => chain.unshift({ el, key: keyOf(el), top: el.getBoundingClientRect().top - edge });
    if (held && box.contains(held)) {
      const h = held.getBoundingClientRect();
      if (h.height && h.bottom > edge && h.top < r.bottom) {
        for (let el = held; el !== box; el = el.parentElement) chain.push({ el, key: keyOf(el), top: el.getBoundingClientRect().top - edge });
        return chain;
      }
    }
    for (let el = box; el;) {
      let next = null, top = 0;
      for (const c of el.children) {
        if (ours(c)) continue;
        const cr = c.getBoundingClientRect();
        if (!cr.height || cr.bottom <= edge + 1) continue;
        if (cr.top < r.bottom) { next = c; top = cr.top; }
        break;
      }
      if (next) note(next);
      el = next && top < edge && !scrolls(next) ? next : null;
    }
    return chain;
  }
  // How far the line moved. `moved` finds what took the place of an element that is gone.
  function drift(box, chain, moved) {
    const edge = box.getBoundingClientRect().top;
    for (const c of chain || []) {
      let el = c.el;
      if (!box.contains(el)) el = (moved && moved(el)) || (c.key && [...box.querySelectorAll(el.nodeName)].find((n) => keyOf(n) === c.key));
      const r = el && el.getBoundingClientRect();
      if (r && r.height) { c.el = el; return r.top - edge - c.top; }
    }
    return 0;
  }
  const scrollTo = (box, top) => { if (Math.abs(box.scrollTop - top) > 0.5) box.scrollTo({ top, behavior: "instant" }); };

  class View {
    constructor(box, o) {
      this.box = box;
      this.o = o;
      this.end = o.newest !== "start";
      this.stay = !!o.stay;
      this.following = !this.stay;
      this.fresh = false;
      this.mark = undefined;
      this.held = null;
      this.top = box.scrollTop;
      this.size = this.measure();
      this.chain = null;
      box.style.overflowAnchor = "none";  // this file does it, the same way in every browser
      this.button = o.button || this.makeButton();
      this.button.addEventListener("click", () => {
        this.jump();
        if (o.jumped) o.jumped();
        if (box.tabIndex >= 0) box.focus({ preventScroll: true });
      });
      box.addEventListener("scroll", () => this.scrolled(), { passive: true });
      box.addEventListener("click", (e) => {
        const s = e.target instanceof Element && e.target.closest("summary");
        if (s && box.contains(s)) requestAnimationFrame(() => this.opened(s));
      });
      if (global.ResizeObserver) new ResizeObserver(() => this.restore()).observe(box);
    }
    makeButton() {
      const slot = document.createElement("div");
      slot.className = `jump-slot ${this.end ? "at-end" : "at-start"}`;
      slot.setAttribute("data-reading", "");
      slot.innerHTML = `<button type="button" class="jump-new hidden"></button>`;
      if (this.o.slot) this.o.slot(slot); else if (this.end) this.box.after(slot); else this.box.before(slot);
      return slot.firstChild;
    }
    measure() { return `${this.box.clientWidth}x${this.box.clientHeight}`; }
    gap() { const b = this.box; return this.end ? b.scrollHeight - b.scrollTop - b.clientHeight : b.scrollTop; }
    selecting() {
      const s = global.getSelection && global.getSelection();
      return !!(s && !s.isCollapsed && this.box.contains(s.anchorNode));
    }

    scrolled() {
      const b = this.box, was = this.top;
      if (!b.clientHeight || this.measure() !== this.size) return;  // hidden or resized: restore() puts it back
      if (b.scrollTop === was) return;                              // our own correction
      this.top = b.scrollTop;
      const towards = this.end ? this.top > was : this.top < was, gap = this.gap();
      const there = gap <= FOLLOW || (towards && gap <= CATCH);
      if (there && !this.following && this.o.more && this.o.more()) return;
      this.follow(there);
      if (!this.following && !this.noting) {
        this.noting = requestAnimationFrame(() => { this.noting = 0; if (b.clientHeight && this.measure() === this.size) this.chain = place(b, this.held); });
      }
    }
    // Opening a fold is reading: from then on it is the line to keep still.
    opened(summary) {
      if (!this.box.contains(summary) || !this.box.clientHeight) return;
      this.held = summary;
      this.follow(this.gap() <= FOLLOW && (this.end || !summary.parentElement.open));
      this.chain = place(this.box, this.held);
    }
    follow(on) {
      const was = this.following;
      this.following = on && !this.stay;
      if (this.following && !was && this.o.followed) this.o.followed();
      if (on) { this.fresh = false; this.held = null; }
      this.paint();
    }
    paint() {
      const show = !this.following && (this.fresh || !!this.o.always) && this.gap() > FOLLOW;
      this.button.classList.toggle("hidden", !show);
      if (this.button.dataset.fresh !== String(this.fresh)) {
        this.button.dataset.fresh = String(this.fresh);
        this.button.innerHTML = `${ARROW}${this.fresh ? "<span>New</span>" : ""}`;
        this.button.setAttribute("aria-label", this.fresh ? "Something new: go to the newest" : "Go to the newest");
      }
    }

    update(draw, mark) {
      const b = this.box, fits = b.clientHeight > 0 && this.measure() === this.size;
      if (fits && b.scrollTop !== this.top) this.scrolled();  // a scroll the browser hasn't reported yet
      if (this.following && this.selecting()) this.follow(false);
      if (fits && !this.following) this.chain = place(b, this.held);
      const moved = draw();
      if (mark !== undefined && mark !== this.mark) {
        if (this.mark !== undefined && !this.following) this.fresh = true;
        this.mark = mark;
      }
      this.settle(typeof moved === "function" ? moved : null);
    }
    settle(moved) {
      const b = this.box;
      if (!b.clientHeight) return;
      if (this.following) scrollTo(b, this.end ? b.scrollHeight : 0);
      else {
        const by = drift(b, this.chain, moved);
        if (Math.abs(by) > 0.5) scrollTo(b, b.scrollTop + by);
        if (this.gap() <= FOLLOW && !this.selecting() && !(this.held && b.contains(this.held))) this.follow(true);
      }
      this.top = b.scrollTop;
      this.size = this.measure();
      this.paint();
    }
    // After the box was hidden, shown or resized.
    restore() { this.settle(null); }
    // To the newest, and follow it again.
    jump() { this.follow(true); this.settle(null); }
    // A different thing is shown in the same box: start over.
    reset(stay) {
      this.stay = !!stay;
      this.mark = undefined;
      this.chain = null;
      this.following = !this.stay;
      this.fresh = false;
      this.held = null;
      if (this.stay) this.box.scrollTo({ top: 0, behavior: "instant" });
      this.settle(null);
    }
  }

  function view(box, options) {
    let v = views.get(box);
    if (!v) views.set(box, (v = new View(box, options || {})));
    return v;
  }

  function keep(el, draw) {
    let pane = el;
    while (pane && pane !== document.body && !scrolls(pane)) pane = pane.parentElement;
    if (!pane || pane === document.body || !pane.clientHeight || views.has(pane)) { draw(); return; }
    const top = pane.scrollTop, chain = top > 0 ? place(pane) : null;
    draw();
    if (chain) {
      scrollTo(pane, top);
      // Everything at the top edge was redrawn: the nearest thing around it that was not is what stays put.
      scrollTo(pane, pane.scrollTop + drift(pane, chain));
    }
  }

  global.KBReading = { view, patch, keep, text };
})(window);
