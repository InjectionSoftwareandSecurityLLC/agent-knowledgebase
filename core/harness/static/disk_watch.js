/* KB// disk watchdog banner. Shown on every view while disk space is low (warn), work is halted, or
 * an agent has proposed a cleanup. Ticking items and confirming stores the maintainer's yes
 * (POST /api/disk/clean), and the server deletes only what was approved (disk_api.py, disk_cleanup.py).
 * POST /api/disk/resume clears the halt. */
(function (global) {
  "use strict";

  const POLL_MS = 15000;
  const esc = (s) =>
    String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const app = () => global.KBApp || {};
  const st = { data: null, msg: "", review: null, armed: false };

  async function api(url, method, body) {
    const headers = method === "POST" ? { "Content-Type": "application/json", "X-CSRF-Token": (app().csrf && app().csrf()) || "" } : {};
    const res = await fetch(url, { method: method || "GET", credentials: "same-origin", headers, body: body && JSON.stringify(body) });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(j.detail || `HTTP ${res.status}`);
    return j;
  }

  function mount() {
    let el = document.getElementById("disk-banner");
    if (el) return el;
    const top = document.querySelector("#app-shell > .topbar");
    if (!top) return null;
    const style = document.createElement("style");
    style.textContent = `
      #disk-banner { flex: none; padding: 8px 16px; font-size: 13px; line-height: 1.4; background: #2b2108; color: #ffe2a0; border-bottom: 1px solid #a67c1a; }
      #disk-banner.halt { background: #3a0d12; color: #ffd9dc; border-bottom-color: #d8434f; }
      #disk-banner.hidden { display: none; }
      #disk-banner .disk-row { display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: center; }
      #disk-banner .disk-text { flex: 1 1 260px; }
      #disk-banner button { min-height: 32px; }
      #disk-review { margin-top: 8px; max-height: 38vh; overflow: auto; }
      #disk-review:empty { display: none; }
      #disk-review .disk-item { display: grid; grid-template-columns: 24px 76px 1fr auto; gap: 10px; padding: 4px 0; align-items: center; }
      #disk-review input { width: 20px; height: 20px; margin: 0; }
      #disk-review h4 { margin: 8px 0 2px; font-size: 13px; }
      #disk-review b { text-align: right; font-variant-numeric: tabular-nums; }
      #disk-review small { display: block; opacity: .8; overflow-wrap: anywhere; }
      @media (max-width: 760px) { #disk-banner button { min-height: 40px; } }`;
    document.head.appendChild(style);
    el = document.createElement("div");
    el.id = "disk-banner";
    el.className = "hidden";
    el.setAttribute("role", "alert");
    el.innerHTML = `<div class="disk-row"><span class="disk-text"></span>
      <button type="button" class="btn ghost sm" id="disk-review-btn">What's using space</button>
      <button type="button" class="btn primary sm" id="disk-resume-btn">Resume work</button></div>
      <div id="disk-review"></div>
      <div class="disk-row" id="disk-actions" hidden><span class="disk-text" id="disk-picked"></span>
        <button type="button" class="btn danger sm" id="disk-clean-btn" disabled>Delete selected</button></div>`;
    top.insertAdjacentElement("afterend", el);
    el.querySelector("#disk-review-btn").addEventListener("click", showReview);
    el.querySelector("#disk-resume-btn").addEventListener("click", resume);
    el.querySelector("#disk-clean-btn").addEventListener("click", clean);
    el.querySelector("#disk-review").addEventListener("change", () => { st.armed = false; renderPicked(); });
    el.querySelector("#disk-review").addEventListener("click", (e) => {
      const keep = e.target.closest("[data-keep]");
      if (keep) send({ reject: [keep.dataset.keep] });
    });
    return el;
  }

  function render() {
    const el = mount();
    const d = st.data;
    if (!el) return;
    const show = !!d && (d.level !== "ok" || d.pending > 0 || !!st.review);
    el.classList.toggle("hidden", !show);
    if (!show) {
      st.msg = "";
      return;
    }
    el.classList.toggle("halt", d.halted);
    const text = d.halted
      ? `Disk halt: ${d.free_gb} GB free. All agents are stopped until you've reviewed a cleanup. Resume needs ${d.resume_gb} GB free.`
      : d.level === "warn" ? `Disk is getting low: ${d.free_gb} GB free. All agents stop below ${d.halt_gb} GB.`
        : `Disk cleanup: ${d.free_gb} GB free.`;
    const waiting = d.pending ? `${d.pending} cleanup item${d.pending > 1 ? "s" : ""} waiting for your OK.` : "";
    el.querySelector(".disk-text").textContent = [text, waiting, st.msg].filter(Boolean).join(" ");
    el.querySelector("#disk-review-btn").textContent = st.review ? "Close" : d.pending ? "Review cleanup" : "What's using space";
    const btn = el.querySelector("#disk-resume-btn");
    btn.hidden = !d.halted;
    btn.disabled = d.free_gb < d.resume_gb;
  }

  const signedIn = () => !!document.querySelector("#app-shell:not(.hidden)");

  async function refresh() {
    if (!signedIn()) return;
    try { st.data = await api("/api/disk"); } catch (_) { return; }
    render();
  }

  const picked = () => [...document.querySelectorAll("#disk-review input:checked")];

  function renderPicked() {
    const boxes = picked();
    const gb = boxes.reduce((n, b) => n + Number(b.dataset.gb || 0), 0);
    const btn = document.getElementById("disk-clean-btn");
    document.getElementById("disk-actions").hidden = !st.review;
    document.getElementById("disk-picked").textContent = boxes.length ? `${boxes.length} selected, about ${gb.toFixed(1)} GB.` : "Tick what may be deleted.";
    btn.disabled = !boxes.length;
    btn.textContent = st.armed ? `Yes, delete ${boxes.length} for good` : "Delete selected";
  }

  function renderReview() {
    const box = document.getElementById("disk-review");
    const r = st.review;
    if (!r) { box.innerHTML = ""; renderPicked(); return; }
    const size = (i) => i.size_gb == null ? (i.count ? `${i.count}×` : "") : `${i.size_gb} GB`;
    const row = (i, sub, keep) => `<div class="disk-item">${i.can_approve === false ? "<span></span>"
      : `<input type="checkbox" value="${esc(i.id)}" data-gb="${esc(i.size_gb || 0)}" aria-label="Delete ${esc(i.label)}">`}<b>${esc(size(i))}</b>
      <span>${esc(i.label)}<small>${esc(sub)}</small></span>${keep ? `<button type="button" class="btn ghost sm" data-keep="${esc(i.id)}">Keep</button>` : "<span></span>"}</div>`;
    const all = r.items.concat(r.other);
    const fixed = all.filter((i) => i.can_approve), rest = all.filter((i) => !i.can_approve);
    box.innerHTML = (r.pending.length ? "<h4>Proposed by agents</h4>" + r.pending.map((p) => row(p, `${p.path} · ${p.why ? `agent's reason: ${p.why}` : "no reason given"}`, true)).join("") : "") +
      (fixed.length ? "<h4>Usual cleanups</h4>" + fixed.map((i) => row(i, i.clean)).join("") : "") +
      (rest.length ? "<h4>For your information (ask an agent to propose what to delete inside)</h4>" + rest.map((i) => row({ ...i, can_approve: false }, [i.path, i.clean].filter(Boolean).join(" · "))).join("") : "");
    renderPicked();
  }

  async function loadReview() {
    document.getElementById("disk-review").textContent = "Measuring…";
    try { st.review = await api("/api/disk/review"); renderReview(); } catch (e) { document.getElementById("disk-review").textContent = `Couldn't measure: ${e.message}`; }
    render();
  }

  async function showReview() {
    st.armed = false;
    if (st.review) { st.review = null; renderReview(); render(); return; }
    await loadReview();
  }

  function clean() {
    if (!st.armed) { st.armed = true; renderPicked(); return; }
    st.armed = false;
    send({ approve: picked().map((b) => b.value) });
  }

  async function send(body) {
    const btn = document.getElementById("disk-clean-btn");
    btn.disabled = true;
    try {
      const res = await api("/api/disk/clean", "POST", body);
      if (res.approved.length) {
        st.msg = "Deleting what you approved…";
        render();
        do { await new Promise((ok) => setTimeout(ok, 1000)); st.data = await api("/api/disk"); } while (st.data.job.running);
        const job = st.data.job, bad = job.results.filter((x) => !x.ok);
        st.msg = `Deleted ${job.results.length - bad.length} of ${job.results.length}; free space went from ${job.before_gb} to ${job.after_gb} GB.` +
          bad.map((x) => ` ${x.label || x.id}: ${x.message}.`).join("");
      } else st.data = await api("/api/disk");
    } catch (e) { st.msg = e.message; }
    render();
    if (st.review) await loadReview();
  }

  async function resume() {
    try { st.data = (await api("/api/disk/resume", "POST")).status; st.msg = ""; } catch (e) { st.msg = e.message; }
    render();
  }

  global.KBDisk = { refresh };
  const shell = document.getElementById("app-shell");
  if (shell) new MutationObserver(refresh).observe(shell, { attributes: true, attributeFilter: ["class"] });
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, POLL_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})(window);
