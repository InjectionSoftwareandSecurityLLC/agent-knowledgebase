/* KB// agent chats: every agent working in the open chat, at every layer, each with a chat of its own.
 *
 * A bar over the composer counts the chat's agents and opens the panel: first the tree, then one agent's
 * chat (brief, its words, its steps, what people wrote), with a composer and a Stop button. Subagent
 * steps in the work log and in the Command view open the same panel (KBAgents.open(sid, id)).
 * A running agent gets a message after its current step; a finished one goes on from where it was.
 * Server side: agent_chats.py. Contract: KBApp.api/toast/currentSessionId/signedIn/markdown.
 */
(function (global) {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const app = () => global.KBApp || {};
  const st = { sid: "", agents: [], open: false, agent: "", data: null, v: "", drafts: new Map(), openSteps: new Set(), timer: 0, back: null, note: "", noteWaits: false };
  const STATE = { running: "working", finished: "finished", stopped: "stopped", failed: "failed" };
  const url = (rest) => `/api/sessions/${encodeURIComponent(st.sid)}/agents${rest || ""}`;
  const agentUrl = (rest) => url(`/${encodeURIComponent(st.agent)}${rest || ""}`);
  const post = (u, body) => app().api(u, { method: "POST", body: JSON.stringify(body || {}) });
  const view = () => global.KBReading.view(panel().querySelector(".ag-body"));
  const panel = () => document.getElementById("agent-panel");
  const stateHtml = (s) => `<span class="ag-state ag-${esc(s)}"><i aria-hidden="true"></i>${esc(STATE[s] || s)}</span>`;

  function build() {
    if (panel()) return;
    const dock = document.querySelector("#tab-chat .composer-dock");
    if (!dock) return;
    const bar = document.createElement("button");
    bar.type = "button";
    bar.id = "agents-bar";
    bar.className = "agents-bar hidden";
    bar.addEventListener("click", () => open(app().currentSessionId()));
    dock.prepend(bar);
    const el = document.createElement("aside");
    el.id = "agent-panel";
    el.className = "agent-panel hidden";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-label", "Agents");
    el.innerHTML = `
      <header class="ag-head">
        <nav class="ag-trail" aria-label="Agent layers"></nav>
        <button type="button" class="btn ghost sm ag-close" aria-label="Close agents">✕</button>
      </header>
      <div class="ag-info"></div>
      <div class="ag-body" tabindex="0"></div>
      <form class="ag-form">
        <div class="ag-note" role="status"></div>
        <div class="ag-row"><textarea rows="2" maxlength="8000" aria-label="Message to this agent"></textarea>
        <button type="submit" class="btn primary ag-send">Send</button></div>
      </form>`;
    document.body.appendChild(el);
    el.querySelector(".ag-close").addEventListener("click", close);
    el.querySelector(".ag-form").addEventListener("submit", send);
    const ta = el.querySelector("textarea");
    ta.addEventListener("input", () => st.drafts.set(st.agent, ta.value));
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing && global.matchMedia("(pointer: fine)").matches) { e.preventDefault(); send(e); }
    });
    el.addEventListener("click", onClick);
    el.addEventListener("toggle", (e) => {
      const key = e.target.dataset && e.target.dataset.step;
      if (key) st.openSteps[e.target.open ? "add" : "delete"](key);
    }, true);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && st.open) close(); });
    // The work log in the chat: a subagent's step opens its chat.
    document.addEventListener("click", (e) => {
      const b = e.target instanceof Element && e.target.closest("[data-agent-call], [data-agent-open]");
      if (!b) return;
      e.preventDefault();
      e.stopPropagation();
      openCall(b.dataset.agentSid || app().currentSessionId(), b.dataset.agentCall || "", b.dataset.agentOpen || "");
    }, true);
  }

  async function openCall(sid, call, id) {
    await loadList(sid);
    const a = st.agents.find((x) => (call ? x.call === call : x.id === id));
    if (!a) app().toast("That agent's chat isn't there yet. Try again in a moment.", "warn", 3500);
    open(sid, a ? a.id : "");
  }

  async function onClick(e) {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.go !== undefined) { show(b.dataset.go); return; }
    try {
      if (b.dataset.act === "stop") {
        if (!global.confirm("Stop this agent? The rest of the chat goes on, without the part it hadn't finished.")) return;
        b.disabled = true;
        note((await post(agentUrl("/stop"))).detail);
      } else if (b.dataset.act === "lead") {
        b.disabled = true;
        const res = await post(agentUrl("/to-lead"));
        app().toast(res.detail, "ok", 3000);
      }
      refresh();
    } catch (ex) { b.disabled = false; note(ex.message, true); }
  }

  function note(text, bad) {
    st.note = text || "";
    st.noteWaits = false;
    const el = panel().querySelector(".ag-note");
    el.textContent = st.note;
    el.classList.toggle("bad", !!bad);
  }

  async function send(e) {
    e.preventDefault();
    const ta = panel().querySelector("textarea"), text = ta.value.trim(), btn = panel().querySelector(".ag-send"), to = st.agent;
    if (!text || btn.disabled || !to) return;
    btn.disabled = true;
    note("Sending…");
    try {
      const res = await post(agentUrl("/message"), { text });
      st.drafts.delete(to);
      if (st.agent === to) { ta.value = ""; view().jump(); note(res.detail); st.noteWaits = res.delivery === "waiting"; }
      await refresh(true);
    } catch (ex) { note(ex.message, true); } finally { btn.disabled = false; }
  }

  async function loadList(sid) {
    const res = await app().api(`/api/sessions/${encodeURIComponent(sid)}/agents`);
    st.sid = sid;
    st.agents = res.agents || [];
  }

  function renderBar() {
    const bar = document.getElementById("agents-bar");
    if (!bar) return;
    const n = st.agents.length, live = st.agents.filter((a) => a.state === "running").length;
    bar.classList.toggle("hidden", !n || st.sid !== app().currentSessionId());
    bar.classList.toggle("live", live > 0);
    bar.innerHTML = `<i aria-hidden="true"></i><span>${live ? `${live} agent${live === 1 ? "" : "s"} working` : `${n} agent${n === 1 ? "" : "s"}`}${live && n > live ? ` · ${n} in all` : ""}</span><b>Open</b>`;
  }

  function treeHtml() {
    if (!st.agents.length) return `<p class="ag-empty">No agents in this chat yet. When the chat hands work to one, it shows up here and you can talk to it.</p>`;
    return `<ul class="ag-tree">` + st.agents.map((a) => `<li data-key="${esc(a.id)}" style="--depth:${Math.min(a.depth, 5) - 1}">
        <button type="button" data-go="${esc(a.id)}"><span class="ag-name">${esc(a.label)}</span>
        <span class="ag-sub">${stateHtml(a.state)}<span>${esc(a.model || a.type)}</span>${a.chat ? "<span>you talked to it</span>" : ""}</span></button></li>`).join("") + `</ul>`;
  }

  function entryHtml(e, i) {
    const md = (t) => (app().markdown ? app().markdown(t) : esc(t));
    if (e.who === "mark") return `<div class="ag-mark">${esc(e.text)}</div>`;
    if (e.who === "tool") {
      const key = `${st.agent}:${e.id || i}`, word = e.state === "active" ? "running" : e.state === "error" ? "failed" : "done";
      return `<details class="ag-step ag-step-${esc(e.state)}" data-step="${esc(key)}" ${st.openSteps.has(key) ? "open" : ""}><summary><span class="ag-step-lbl">${esc(e.label)}</span><span class="ag-step-st">${word}</span></summary>
        ${e.detail ? `<pre>${esc(e.detail)}</pre>` : ""}${e.output ? `<pre>${esc(e.output)}</pre>` : ""}</details>`;
    }
    const who = { you: "You", relay: e.by || "Assistant", lead: "Brief from the agent above", agent: "Agent" }[e.who] || e.who;
    const long = e.who === "lead" && e.text.length > 500;
    const body = `<div class="msg-md">${md(e.text)}</div>`;
    return `<div class="ag-msg ag-from-${esc(e.who)}"><div class="ag-who">${esc(who)}${e.waiting ? " · waiting for its current step to end" : ""}${e.live ? " · writing" : ""}</div>${long ? `<details data-step="${esc(st.agent)}:brief" ${st.openSteps.has(`${st.agent}:brief`) ? "open" : ""}><summary>${esc(e.text.slice(0, 160))}…</summary>${body}</details>` : body}</div>`;
  }

  function render() {
    renderBar();
    const el = panel();
    if (!el || !st.open) return;
    const d = st.agent ? st.data : null, a = d && d.agent;
    const trail = [{ id: "", label: "Agents" }].concat((d && d.trail) || []);
    el.querySelector(".ag-trail").innerHTML = trail.map((t, i) => i === trail.length - 1
      ? `<span aria-current="page">${esc(t.label)}</span>` : `<button type="button" data-go="${esc(t.id)}">${esc(t.label)}</button><span class="ag-sep" aria-hidden="true">›</span>`).join("");
    const kids = a ? st.agents.filter((x) => x.parent === a.id) : [];
    const answered = d && d.entries.some((e) => e.who === "agent" && !e.live);
    el.querySelector(".ag-info").innerHTML = a ? `<div class="ag-line">${stateHtml(a.state)}<span class="ag-model">${esc(a.model || a.type)}</span>
        ${a.state === "running" ? '<button type="button" class="btn danger sm" data-act="stop">Stop agent</button>' : ""}
        ${a.chat && a.state !== "running" && answered ? '<button type="button" class="btn ghost sm" data-act="lead">Send its answer to the main chat</button>' : ""}</div>
        ${kids.length ? `<div class="ag-kids">${kids.map((k) => `<button type="button" data-go="${esc(k.id)}">↳ ${esc(k.label)} ${stateHtml(k.state)}</button>`).join("")}</div>` : ""}` : "";
    const html = !st.agent ? treeHtml() : d ? (d.entries.map(entryHtml).join("") || '<p class="ag-empty">Nothing yet. It has only just started.</p>') : '<p class="ag-empty">Loading…</p>';
    const news = !st.agent ? st.agents.length : d ? d.entries.map((e) => (e.text || "").length + e.state).join() : undefined;
    view().update(() => global.KBReading.patch(el.querySelector(".ag-body"), html), news);
    el.querySelector(".ag-form").classList.toggle("hidden", !a);
    if (a) el.querySelector("textarea").placeholder = a.state === "running" ? "Write to this agent while it works" : "It has finished. Write to go on talking to it";
  }

  function selecting() {
    const s = global.getSelection && global.getSelection();
    return !!(s && !s.isCollapsed && panel() && panel().contains(s.anchorNode));
  }

  async function refresh(force) {
    const sid = st.open ? st.sid : app().currentSessionId && app().currentSessionId();
    if (!sid || !(app().signedIn && app().signedIn())) return;
    const agent = st.agent, noteWaits = st.noteWaits;  // an answer asked for before a send knows nothing of it
    try {
      await loadList(sid);
      if (st.open && agent) {
        const res = await app().api(url(`/${encodeURIComponent(agent)}?v=${encodeURIComponent(force ? "" : st.v)}`));
        if (agent !== st.agent) return;
        if (res.same) { renderBar(); return; }
        if (!force && selecting()) return;  // keep what is being copied; the next poll catches up
        st.data = res;
        st.v = res.v;
        if (noteWaits && st.noteWaits && !res.entries.some((e) => e.waiting)) note("");  // it has arrived
      } else if (st.open && !force && selecting()) return;
      render();
    } catch (ex) { if (st.open && agent === st.agent) note(ex.message, true); }
  }

  function show(id) {
    st.agent = id;
    st.data = null;
    st.v = "";
    note("");
    const ta = panel().querySelector("textarea");
    ta.value = st.drafts.get(id) || "";
    panel().querySelector(".ag-body").textContent = "";
    view().reset(!id);  // a chat opens at its newest and follows it; the list of agents just stays
    render();
    refresh(true);
  }

  function open(sid, id) {
    build();
    if (!sid || !panel()) return;
    if (!st.open) st.back = document.activeElement;
    if (st.sid !== sid) st.agents = [];
    st.sid = sid;
    st.open = true;
    panel().classList.remove("hidden");
    document.body.classList.add("agents-open");
    show(id || "");
    panel().querySelector(".ag-close").focus({ preventScroll: true });
    loop();
  }

  function close() {
    st.open = false;
    st.agent = "";
    panel().classList.add("hidden");
    document.body.classList.remove("agents-open");
    if (st.back && st.back.isConnected) st.back.focus({ preventScroll: true });
    refresh();
  }

  function loop() {
    clearTimeout(st.timer);
    const wait = document.hidden ? 15000 : st.open ? 1500 : 4000;
    st.timer = setTimeout(() => refresh().finally(loop), wait);
  }

  function init() { build(); refresh(); loop(); }
  global.KBAgents = { open, close, refresh, _state: () => st };
  document.addEventListener("kb:signed-in", refresh);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})(window);
