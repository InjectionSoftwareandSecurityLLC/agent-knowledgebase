/* KB// Command view: watch every running agent turn, its subagents and its processes; stop any of them.
 *
 * Polls GET /api/ops (every 1.5 s while the view is visible, every 6 s otherwise for the tab badge).
 * Each live turn is a card: status, current step, the text it's writing now, steps with output,
 * subagents (Claude Agent/Task calls) with their own steps, and the CLI's process tree with
 * per-process Stop (SIGTERM) and Force (SIGKILL). "Other processes" lists everything else the
 * harness started (terminal shells, helpers). The server only signals its own descendants.
 * With parallel chats on, each card also lists the files that chat holds (FILES HELD).
 * "What and where": each card shows the workspace path, write scope, backend session and the
 * prompt; NOW shows the running step's exact command (or file, or subagent brief) and the folder
 * it runs in; every step shows its command or path; subagents show their model and type (and
 * flag one that inherits the lead's model); processes show full command lines and their cwd.
 * Contract: KBApp.csrf(), KBApp.openChat(sid), KBApp.isViewVisible("ops").
 */
(function (global) {
  "use strict";
  const st = { data: null, timer: 0, open: new Set(["steps", "procs"]), showOther: false, shown: [], termed: new Map(), busy: false, built: false };
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const app = () => global.KBApp || {};
  const el = () => document.getElementById("tab-ops");
  const visible = () => !!(app().isViewVisible && app().isViewVisible("ops"));

  function fmtDur(sec) {
    const s = Math.max(0, Math.floor(sec || 0)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    return h ? `${h}h ${String(m).padStart(2, "0")}m` : m ? `${m}m ${String(r).padStart(2, "0")}s` : `${r}s`;
  }
  function stateIco(state) {
    return state === "active" ? '<span class="ops-ico run" aria-label="running"></span>'
      : state === "error" ? '<span class="ops-ico err" aria-label="failed">✗</span>' : '<span class="ops-ico ok" aria-label="done">✓</span>';
  }
  async function post(url, body) {
    const res = await fetch(url, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRF-Token": (app().csrf && app().csrf()) || "" }, body: body ? JSON.stringify(body) : "{}" });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(j.detail || `HTTP ${res.status}`);
    return j;
  }
  function countProcs(node) { return node ? 1 + (node.children || []).reduce((n, c) => n + countProcs(c), 0) : 0; }

  // ---- rendering ----------------------------------------------------------
  const firstLine = (s) => String(s || "").trim().split("\n")[0];
  // Subagent model and type; a missing model means it inherits the lead's (usually the priciest).
  function agentChips(s) {
    if (!/^(agent|task)$/i.test(String(s.name || ""))) return "";
    return `${s.agent_type ? `<span class="ops-chip dim">${esc(s.agent_type)}</span>` : ""}`
      + (s.agent_model ? `<span class="ops-chip">${esc(s.agent_model)}</span>` : `<span class="ops-chip warn" title="No model passed: it runs on the lead's model">inherits lead model</span>`)
      + (s.background ? '<span class="ops-chip dim">background</span>' : "");
  }
  // The exact thing a step runs: its shell command, the file it touches, or the subagent's brief.
  function stepWhat(s) {
    if (s.command) return `<code class="ops-what">$ ${esc(firstLine(s.command))}${s.command.trim().includes("\n") ? " …" : ""}</code>${s.cwd ? `<span class="ops-dim">in ${esc(s.cwd)}</span>` : ""}${s.background ? '<span class="ops-chip dim">background</span>' : ""}`;
    if (s.path) return `<code class="ops-what">${esc(s.path)}</code>`;
    return "";
  }
  function stepRow(s, key) {
    const hasMore = s.detail || s.output;
    const what = stepWhat(s), chips = agentChips(s);
    const head = `${stateIco(s.state)}<span class="ops-step-lbl">${esc(s.label)}</span>${chips}${typeof s.duration === "number" ? `<span class="ops-dim">${s.duration.toFixed(1)}s</span>` : ""}${what ? `<span class="ops-step-sub">${what}</span>` : ""}`;
    const k = `${key}:${s.id}`;
    if (!hasMore) return `<div class="ops-step" data-key="${esc(k)}">${head}</div>`;
    return `<details class="ops-step" data-key="${esc(k)}" ${st.open.has(k) ? "open" : ""}><summary>${head}</summary>
      ${s.detail ? `<pre class="ops-pre">${esc(s.detail)}</pre>` : ""}${s.output ? `<pre class="ops-pre out">${esc(s.output)}</pre>` : ""}</details>`;
  }
  function procRows(node, depth) {
    if (!node) return "";
    const termedAt = st.termed.get(node.pid);
    const forceBtn = termedAt && Date.now() - termedAt > 2500
      ? `<button type="button" class="ops-btn danger" data-act="kill" data-pid="${node.pid}" data-force="1" title="SIGKILL">Force</button>` : "";
    const row = `<div class="ops-proc" data-key="pid-${node.pid}" style="--d:${depth}">
        <span class="ops-pid">${node.pid}</span>
        <div class="ops-proc-main"><code class="ops-cmd">${esc(node.command)}</code>${node.cwd ? `<div class="ops-cwd">in ${esc(node.cwd)}</div>` : ""}</div>
        <span class="ops-dim">${node.cpu.toFixed(0)}% · ${node.rss_mb}MB · ${fmtDur(node.elapsed)}</span>
        <span class="ops-proc-acts">${termedAt ? '<span class="ops-dim">stopping…</span>' : `<button type="button" class="ops-btn" data-act="kill" data-pid="${node.pid}" title="Send SIGTERM">Stop</button>`}${forceBtn}</span>
      </div>`;
    return row + (node.children || []).map((c) => procRows(c, depth + 1)).join("");
  }
  function section(key, title, count, body) {
    return `<details class="ops-sec" data-key="${esc(key)}" ${st.open.has(key.split(":").pop()) || st.open.has(key) ? "open" : ""}>
      <summary><span>${esc(title)}</span><span class="ops-count">${count}</span></summary><div class="ops-sec-body">${body}</div></details>`;
  }
  function turnCard(t) {
    const steps = t.steps || [], subs = t.subagents || [];
    const cur = [...steps].reverse().find((s) => s.state === "active");
    const subActive = subs.filter((s) => s.state === "active").length;
    const key = t.session_id;
    const now = (t.current_text || "").trim();
    const tok = t.usage && (t.usage.total_tokens || ((t.usage.input_tokens || 0) + (t.usage.output_tokens || 0)));
    const where = t.workspace_path || t.workspace || "";
    const subHtml = subs.map((a) => `<div class="ops-sub ${a.state === "active" ? "live" : ""}" data-key="${esc(`${key}:sub:${a.id}`)}">
        <div class="ops-sub-head">${stateIco(a.state)}<span class="ops-step-lbl">${esc(a.label)}</span>${agentChips(Object.assign({ name: "agent" }, a))}<span class="ops-dim">${(a.steps || []).length} steps</span><button type="button" class="ops-btn" data-agent-call="${esc(a.id)}" data-agent-sid="${esc(key)}">Open its chat</button></div>
        ${(a.steps || []).slice(-12).map((s) => stepRow(s, `${key}:${a.id}`)).join("")}
        ${a.output ? `<details class="ops-step" data-key="${esc(key + ":" + a.id + ":out")}" ${st.open.has(key + ":" + a.id + ":out") ? "open" : ""}><summary><span class="ops-ico ok">↳</span><span class="ops-step-lbl">Result</span></summary><pre class="ops-pre out">${esc(a.output)}</pre></details>` : ""}
      </div>`).join("");
    return `<article class="ops-card" data-key="card:${esc(key)}" data-sid="${esc(key)}">
      <header class="ops-card-head">
        <div class="ops-card-title">${t.over ? "" : '<span class="ops-live" aria-hidden="true"></span>'}<b>${esc(t.title)}</b>${t.over ? '<span class="ops-chip">Finished</span>' : ""}
          <span class="ops-chip">${esc(t.adapter)}${t.model ? " / " + esc(t.model) : ""}</span><span class="ops-chip dim">${esc(t.workspace_name || t.workspace)}</span>${t.mode ? `<span class="ops-chip dim">${esc(t.mode)}</span>` : ""}</div>
        <div class="ops-card-acts">
          <button type="button" class="ops-btn" data-act="open" data-sid="${esc(key)}">Open chat</button>
          ${t.over ? "" : `<button type="button" class="ops-btn danger" data-act="stop" data-sid="${esc(key)}">Stop turn</button>`}
        </div>
      </header>
      <div class="ops-meta"><span>${fmtDur(t.elapsed)}</span><span>${steps.length} steps</span>${subs.length ? `<span>${subs.length} subagent${subs.length === 1 ? "" : "s"}${subActive ? ` · ${subActive} live` : ""}</span>` : ""}${tok ? `<span>${tok >= 1000 ? (tok / 1000).toFixed(1) + "k" : tok} tok</span>` : ""}<span class="ops-status">${esc(t.status || "")}</span></div>
      <dl class="ops-where">
        <dt>WHERE</dt><dd><code>${esc(where)}</code></dd>
        ${t.write_scope ? `<dt>SCOPE</dt><dd><code>${esc(t.write_scope)}</code></dd>` : ""}
        ${t.backend_session_id ? `<dt>SESSION</dt><dd><code>${esc(t.backend_session_id)}</code></dd>` : ""}
      </dl>
      ${t.prompt ? `<details class="ops-ask" data-key="${esc(key + ":ask")}" ${st.open.has(key + ":ask") ? "open" : ""}><summary><span class="ops-k">ASKED</span><span class="ops-ask-line">${esc(firstLine(t.prompt.replace(/^\[KB-HARNESS[^\n]*\n+/gm, "")))}</span></summary><pre class="ops-pre">${esc(t.prompt)}</pre></details>` : ""}
      <div class="ops-now">${cur ? `<div class="ops-now-head"><span class="ops-ico run"></span> ${esc(cur.label)}${agentChips(cur)}</div>`
        + (cur.command ? `<pre class="ops-run">$ ${esc(cur.command)}</pre><div class="ops-cwd">in ${esc(cur.cwd || where)}${cur.background ? " · background" : ""}</div>`
          : cur.path ? `<div class="ops-cwd"><code>${esc(cur.path)}</code></div>`
          : /^(agent|task)$/i.test(cur.name || "") && cur.detail ? `<pre class="ops-run">${esc(cur.detail.slice(0, 600))}${cur.detail.length > 600 ? " …" : ""}</pre>` : "")
        : '<span class="ops-dim">thinking…</span>'}</div>
      ${now ? `<div class="ops-text">${esc(now.length > 400 ? "…" + now.slice(-400) : now)}</div>` : ""}
      ${subs.length ? section(`${key}:subs`, "SUBAGENTS", subs.length, subHtml) : ""}
      ${section(`${key}:steps`, "STEPS", steps.length, steps.slice(-40).reverse().map((s) => stepRow(s, key)).join("") || '<div class="ops-dim">No steps yet.</div>')}
      ${(t.claims || []).length ? section(`${key}:claims`, "FILES HELD", t.claims.length, t.claims.map((c) => `<div class="ops-step ops-claim" title="${esc(c.full || c.path)}"><span class="ops-ico ok" aria-hidden="true">✎</span><span class="ops-step-lbl">${esc(c.path)}</span>${c.at ? `<span class="ops-dim">${fmtDur(Date.now() / 1000 - c.at)}</span>` : ""}</div>`).join("")) : ""}
      ${section(`${key}:procs`, "PROCESSES", countProcs(t.process), t.process ? procRows(t.process, 0) : '<div class="ops-dim">No live process (finished, or this adapter runs in-process).</div>')}
    </article>`;
  }
  // The page and each list in it scroll on their own, and each keeps its reader's place. Steps come newest first.
  const inner = () => [...el().querySelectorAll(".ops-sec-body")].map((box) => {
    const steps = box.parentElement.dataset.key.endsWith(":steps");
    return { steps, sid: box.closest(".ops-card").dataset.sid, view: global.KBReading.view(box, { newest: "start", stay: !steps }) };
  });
  const view = () => global.KBReading.view(el(), {
    newest: "start",
    slot: (s) => el().querySelector(".ops").prepend(s),
    jumped: () => { inner().forEach((x) => x.view.jump()); render(); },
  });
  const reading = () => !view().following || inner().some((x) => x.steps && !x.view.following);
  const turnsNow = () => (st.data && st.data.turns) || [];
  // What counts as something new: a turn, a step, a step's result.
  const last = (x) => { const s = (x.steps || []).slice(-1)[0]; return s ? `${s.id}/${s.state}` : ""; };
  const newsOf = (t) => [t.session_id, last(t), ...(t.subagents || []).map((a) => `${a.state} ${last(a)}`)].join();

  function render() {
    if (!el()) return;
    build();
    // A turn that ends while someone is reading its card stays, marked as finished, until they go back to the top.
    const live = turnsNow(), gone = st.shown.filter((t) => !live.some((x) => x.session_id === t.session_id));
    const over = !reading() ? [] : gone.map((t) => Object.assign({}, t, { over: true, process: null, claims: [] }));
    const places = new Map(st.shown.map((t, i) => [t.session_id, i]));
    const at = (t) => (places.has(t.session_id) ? places.get(t.session_id) : places.size);
    st.shown = over.length ? live.concat(over).sort((a, b) => at(a) - at(b)) : live;
    const all = inner().reduce((next, x) => () => {
      const t = x.steps && st.shown.find((s) => s.session_id === x.sid);
      x.view.update(next, t ? last(t) : undefined);
    }, draw);
    view().update(all, live.map(newsOf).join(" "));
    inner();
  }
  function draw() {
    const root = el(), d = st.data;
    const turns = (d && d.turns) || [], other = (d && d.other) || [];
    const subs = turns.reduce((n, t) => n + (t.subagents || []).length, 0);
    const procs = turns.reduce((n, t) => n + countProcs(t.process), 0) + other.reduce((n, o) => n + countProcs(o), 0);
    const held = turns.reduce((n, t) => n + (t.claims || []).length, 0);
    root.querySelector(".ops-stats").innerHTML =
      `<span class="ops-stat${turns.length ? " active" : ""}"><b>${turns.length}</b> agent${turns.length === 1 ? "" : "s"}</span>`
      + `<span class="ops-stat${subs ? " active" : ""}"><b>${subs}</b> subagent${subs === 1 ? "" : "s"}</span>`
      + `<span class="ops-stat${procs ? " active" : ""}"><b>${procs}</b> proc${procs === 1 ? "" : "s"}</span>`
      + (held ? `<span class="ops-stat active"><b>${held}</b> held</span>` : "");
    const list = root.querySelector(".ops-list");
    global.KBReading.patch(list, st.shown.length ? st.shown.map(turnCard).join("")
      : `<div class="ops-empty"><div class="ops-empty-glyph" aria-hidden="true">◎</div><div class="ops-empty-title">No agents running</div><div class="ops-dim">Start a task in Chat to watch its live steps, subagents, and processes here.</div></div>`);
    const ot = root.querySelector(".ops-other");
    ot.classList.toggle("hidden", !st.showOther);
    global.KBReading.patch(ot, st.showOther ? `<h3>Other harness processes</h3>${other.length ? other.map((o) => procRows(o, 0)).join("") : '<div class="ops-dim">None running.</div>'}` : "");
    root.querySelector(".ops-other-toggle").setAttribute("aria-pressed", st.showOther ? "true" : "false");
    badge(turns.length);
  }
  function badge(n) {
    document.querySelectorAll('.tab[data-tab="ops"]').forEach((t) => {
      let b = t.querySelector(".ops-badge");
      if (!b) { b = document.createElement("span"); b.className = "ops-badge"; t.appendChild(b); }
      b.textContent = n ? String(n) : "";
      b.classList.toggle("hidden", !n);
    });
  }
  function build() {
    const root = el();
    if (!root || st.built) return;
    st.built = true;
    root.innerHTML = `<div class="ops">
      <header class="ops-head">
        <div class="ops-head-top">
          <h2>Command</h2>
          <button type="button" class="ops-btn ops-other-toggle" aria-pressed="false">Other processes</button>
        </div>
        <div class="ops-stats"></div>
      </header>
      <div class="ops-list"></div>
      <section class="ops-other hidden"></section>
    </div>`;
    root.addEventListener("toggle", (e) => {
      const d = e.target;
      if (!(d instanceof HTMLDetailsElement) || !d.dataset.key) return;
      if (d.open) st.open.add(d.dataset.key); else st.open.delete(d.dataset.key);
      // Section defaults ("steps"/"procs") apply until the user toggles that section explicitly.
      const short = d.dataset.key.split(":").pop();
      if (!d.open && (short === "steps" || short === "procs")) st.open.delete(short);
    }, true);
    root.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.classList.contains("ops-other-toggle")) { st.showOther = !st.showOther; render(); return; }
      const act = b.dataset.act;
      try {
        if (act === "open") { if (app().openChat) app().openChat(b.dataset.sid); return; }
        if (act === "stop") {
          if (!global.confirm("Stop this agent's turn? Work so far is kept.")) return;
          b.disabled = true; await post(`/api/ops/stop/${encodeURIComponent(b.dataset.sid)}`);
        }
        if (act === "kill") {
          const pid = Number(b.dataset.pid), force = b.dataset.force === "1";
          if (!global.confirm(`${force ? "Force-kill" : "Stop"} process ${pid}?`)) return;
          await post("/api/ops/kill", { pid, force });
          st.termed.set(pid, Date.now());
          setTimeout(refresh, 2600);
        }
        refresh();
      } catch (ex) { global.alert(ex.message || String(ex)); }
    });
  }
  // Pause re-rendering while the user is reading a selection or pressing a button.
  function interacting() {
    const sel = global.getSelection && global.getSelection();
    return !!(sel && !sel.isCollapsed && el() && el().contains(sel.anchorNode));
  }
  async function refresh() {
    if (st.busy || !(app().csrf && app().csrf())) return;
    st.busy = true;
    try {
      const res = await fetch("/api/ops", { credentials: "same-origin" });
      if (res.ok) {
        st.data = await res.json();
        for (const [pid] of st.termed) if (!JSON.stringify(st.data).includes(`"pid":${pid},`)) st.termed.delete(pid);
        if (visible() && !interacting()) render(); else badge((st.data.turns || []).length);
      }
    } catch { /* offline: keep the last view */ } finally { st.busy = false; }
  }
  function loop() {
    clearTimeout(st.timer);
    refresh().finally(() => { st.timer = setTimeout(loop, visible() ? 1500 : 6000); });
  }
  function init() {
    if (!el()) return;
    build();
    render();
    loop();
    if (global.KBDock && global.KBDock.onChange) global.KBDock.onChange(() => { if (visible()) { render(); refresh(); } });
  }
  global.KBOps = { refresh, render, _state: () => st };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})(window);
