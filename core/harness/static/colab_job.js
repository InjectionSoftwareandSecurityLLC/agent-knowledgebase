/* KB// Settings -> Colab GPU (multi-model registry + live per-model status & controls).
 * Mounts a zero-token control card inside #tab-settings to verify Google sign-in +
 * Colab access, show accurate live status for every configured Colab setup, start/stop/
 * extend/restart/reset-tunnel any model, and add or remove custom models. */
(function (global) {
  "use strict";

  const esc = (s) =>
    String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const app = () => global.KBApp || {};
  const visible = () => !!(app().isViewVisible ? app().isViewVisible("settings") : document.querySelector("#tab-settings.active"));

  const st = { data: null, busy: false, timer: 0, mounted: false, addOpen: false };

  async function api(url, opts) {
    const method = (opts && opts.method) || "GET";
    const headers = {};
    if (method !== "GET") {
      headers["Content-Type"] = "application/json";
      headers["X-CSRF-Token"] = (app().csrf && app().csrf()) || "";
    }
    const res = await fetch(url, {
      method,
      credentials: "same-origin",
      headers,
      body: opts && opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(j.detail || `HTTP ${res.status}`);
    return j;
  }

  function mountCard() {
    if (st.mounted) return true;
    const settings = document.getElementById("tab-settings");
    if (!settings) return false;
    const wikiCard = document.getElementById("settings-jobs-card");
    const sysCards = document.getElementById("settings-system-cards");
    const hostCard = sysCards ? sysCards.closest(".card") : null;
    const anchor = wikiCard ? wikiCard.nextSibling : hostCard;
    const parent = (wikiCard && wikiCard.parentElement) || (hostCard && hostCard.parentElement);
    if (!parent) return false;

    const card = document.createElement("div");
    card.className = "card colab-job-card";
    card.id = "settings-colab-card";
    card.innerHTML = `
      <div class="card-head">
        <h2>// COLAB GPU</h2>
        <span id="colab-job-pill" class="pill small">Checking…</span>
      </div>
      <div class="colab-top-bar">
        <div class="colab-top-info">
          <div id="colab-job-auth" class="colab-job-auth muted small">Checking Google sign-in and Colab access…</div>
          <div id="colab-job-balance" class="muted small"></div>
        </div>
        <div class="colab-job-actions">
          <button id="colab-job-check" type="button" class="btn ghost sm" title="Re-check Google sign-in, Colab access, and live sessions">Check</button>
          <button id="colab-job-add-toggle" type="button" class="btn ghost sm">+ Add model</button>
        </div>
      </div>
      <div id="colab-job-progress" class="colab-job-detail muted small hidden"></div>
      <div id="colab-profiles-list" class="colab-profiles-list"></div>
      <form id="colab-add-form" class="colab-add-form hidden" autocomplete="off">
        <div class="colab-add-title small"><strong>Add Colab GGUF model</strong> <span class="muted">(saved to <code>profiles.json</code> &amp; synced to Pi)</span></div>
        <div class="colab-add-grid">
          <label><span class="muted small">Profile ID</span><input id="colab-f-id" type="text" placeholder="e.g. qwen32b" required pattern="[a-z0-9][a-z0-9_-]{0,31}" /></label>
          <label><span class="muted small">Display Name</span><input id="colab-f-label" type="text" placeholder="e.g. L4 · Qwen3 32B" /></label>
          <label><span class="muted small">GPU</span>
            <select id="colab-f-gpu">
              <option value="T4">T4 (Free / 15 GB)</option>
              <option value="L4">L4 (24 GB)</option>
              <option value="A100">A100 (40/80 GB)</option>
              <option value="V100">V100 (16 GB)</option>
            </select>
          </label>
          <label><span class="muted small">Model Alias</span><input id="colab-f-model" type="text" placeholder="e.g. qwen3-32b" required /></label>
          <label class="colab-span-2"><span class="muted small">HuggingFace Repo</span><input id="colab-f-repo" type="text" placeholder="org/repo-GGUF" required /></label>
          <label class="colab-span-2"><span class="muted small">GGUF Filename</span><input id="colab-f-file" type="text" placeholder="model.Q4_K_M.gguf" required /></label>
          <label><span class="muted small">Context Size</span><input id="colab-f-ctx" type="number" min="4096" max="262144" step="4096" value="65536" /></label>
          <label><span class="muted small">Auto-stop (min)</span><input id="colab-f-mins" type="number" min="1" max="720" value="60" /></label>
          <label class="toggle-row colab-f-hm"><input id="colab-f-highmem" type="checkbox" /><span>High-RAM runtime</span></label>
        </div>
        <div class="colab-add-actions">
          <button type="submit" class="btn primary sm">Save model</button>
          <button id="colab-f-cancel" type="button" class="btn ghost sm">Cancel</button>
        </div>
      </form>
      <div id="colab-job-msg" class="alert hidden" role="status" aria-live="polite"></div>
    `;
    if (anchor) {
      parent.insertBefore(card, anchor);
    } else {
      parent.appendChild(card);
    }
    bind(card);
    st.mounted = true;
    return true;
  }

  function showMsg(text, kind) {
    const el = document.getElementById("colab-job-msg");
    if (!el) return;
    if (!text) {
      el.className = "alert hidden";
      el.textContent = "";
      return;
    }
    el.className = `alert ${kind || "ok"}`;
    el.textContent = text;
  }

  function fmtCtx(n) {
    if (!n) return "";
    return n >= 1024 ? `${Math.round(n / 1024)}K ctx` : `${n} ctx`;
  }

  function profileBadge(p) {
    if (p.state === "running") {
      const ctx = p.live_n_ctx ? ` · ${fmtCtx(p.live_n_ctx)}` : "";
      return { text: `LIVE · ${p.live_hardware || p.gpu}${ctx}`, cls: "ok", dot: "live" };
    }
    if (p.state === "starting") return { text: "STARTING…", cls: "warn", dot: "busy" };
    if (p.state === "stopping") return { text: "STOPPING…", cls: "warn", dot: "busy" };
    if (p.state === "restarting") return { text: "RESTARTING…", cls: "warn", dot: "busy" };
    if (p.state === "loading") return { text: `LOADING · ${p.live_hardware || p.gpu}`, cls: "warn", dot: "busy" };
    return { text: "STOPPED", cls: "", dot: "off" };
  }

  function render(d) {
    st.data = d;
    const pill = document.getElementById("colab-job-pill");
    const authEl = document.getElementById("colab-job-auth");
    const balEl = document.getElementById("colab-job-balance");
    const progEl = document.getElementById("colab-job-progress");
    const listEl = document.getElementById("colab-profiles-list");
    const checkBtn = document.getElementById("colab-job-check");
    if (!pill || !listEl) return;

    const ready = !!(d.installed && d.script_found && d.signed_in && d.colab_access);
    const profiles = Array.isArray(d.profiles) ? d.profiles : [];
    const liveProfiles = profiles.filter((p) => p.state === "running" || p.state === "loading");

    // Top summary pill
    if (d.state === "starting") {
      pill.textContent = `STARTING · ${(d.profile || "").toUpperCase()}`;
      pill.className = "pill small warn";
    } else if (d.state === "stopping") {
      pill.textContent = "STOPPING…";
      pill.className = "pill small warn";
    } else if (!d.installed) {
      pill.textContent = "CLI MISSING";
      pill.className = "pill small err";
    } else if (!d.signed_in) {
      pill.textContent = "SIGN IN NEEDED";
      pill.className = "pill small warn";
    } else if (!d.colab_access) {
      pill.textContent = "NO COLAB ACCESS";
      pill.className = "pill small err";
    } else if (liveProfiles.length > 1) {
      pill.textContent = `${liveProfiles.length} LIVE`;
      pill.className = "pill small ok";
    } else if (liveProfiles.length === 1) {
      const lp = liveProfiles[0];
      pill.textContent = lp.state === "running"
        ? `LIVE · ${lp.live_hardware || lp.gpu}`
        : `LOADING · ${lp.live_hardware || lp.gpu}`;
      pill.className = lp.state === "running" ? "pill small ok" : "pill small warn";
    } else {
      pill.textContent = "ALL STOPPED";
      pill.className = "pill small";
    }

    // Auth line
    if (!d.installed) {
      authEl.className = "colab-job-auth err small";
      authEl.textContent = d.auth_message || "Colab CLI is not installed.";
    } else if (!d.signed_in) {
      authEl.className = "colab-job-auth warn small";
      authEl.textContent = d.auth_message || "Not signed into Google. Run `colab usage` in a terminal to sign in.";
    } else if (!d.colab_access) {
      authEl.className = "colab-job-auth err small";
      authEl.textContent = d.auth_message || "Signed into Google, but this account does not have Colab access.";
    } else if (!d.script_found) {
      authEl.className = "colab-job-auth err small";
      authEl.textContent = "Google Colab access verified, but colab-deepseek script was not found.";
    } else {
      authEl.className = "colab-job-auth ok small";
      authEl.textContent = "Google signed in · Colab access verified";
    }

    // Balance & rate
    const balParts = [];
    if (d.balance) balParts.push(`Balance: ${d.balance}`);
    if (d.usage_rate) balParts.push(`Rate: ${d.usage_rate}`);
    if (typeof d.active_assignments === "number") balParts.push(`Active VMs: ${d.active_assignments}`);
    balEl.textContent = balParts.join(" · ");

    // Live progress banner
    if (d.busy && d.last_line) {
      progEl.textContent = d.last_line;
      progEl.classList.remove("hidden");
    } else {
      progEl.textContent = "";
      progEl.classList.add("hidden");
    }

    checkBtn.disabled = st.busy;

    // Render each configured profile row
    listEl.innerHTML = profiles.map((p) => {
      const b = profileBadge(p);
      const isLive = p.running || p.state === "running" || p.state === "loading";
      const isStarting = p.state === "starting";
      const meta = [];
      meta.push(`<code>${esc(p.model)}</code>`);
      meta.push(`${esc(p.gpu)}${p.high_mem ? " High-RAM" : ""}`);
      meta.push(fmtCtx(p.live_n_ctx || p.ctx_size));
      if (isLive) {
        meta.push(`session <code>${esc(p.session)}</code>`);
        if (p.healthy) {
          meta.push(`ready at <code>${esc(p.endpoint)}</code>`);
        } else {
          meta.push(`tunnel: ${esc(p.tunnel_state || "connecting")}`);
        }
        if (typeof p.watchdog_remaining_min === "number") {
          meta.push(`auto-stop in ${p.watchdog_remaining_min}m`);
        }
      } else {
        meta.push(`default ${p.default_minutes}m`);
      }

      const disStart = st.busy || !ready || d.busy || isLive ? "disabled" : "";
      const disStop = st.busy || !ready || (!isLive && !isStarting) ? "disabled" : "";
      const disLive = st.busy || !ready || d.busy || !isLive ? "disabled" : "";

      const liveBtns = isLive ? `
        <button type="button" class="btn ghost sm" data-colab-act="extend" data-prof="${esc(p.id)}" data-mins="60" ${disLive} title="Reset auto-stop timer to 60 minutes">+60m</button>
        <button type="button" class="btn ghost sm" data-colab-act="extend-custom" data-prof="${esc(p.id)}" ${disLive} title="Set a custom auto-stop timer (1–720 min)">Extend…</button>
        <button type="button" class="btn ghost sm" data-colab-act="restart" data-prof="${esc(p.id)}" ${disLive} title="Restart llama-server in-place without reprovisioning VM">Restart</button>
        <button type="button" class="btn ghost sm" data-colab-act="tunnel" data-prof="${esc(p.id)}" ${disLive} title="Reconnect SSH tunnel without restarting VM">Reset tunnel</button>
      ` : "";
      const delBtn = (!p.builtin && !isLive && !isStarting)
        ? `<button type="button" class="btn ghost sm" data-colab-act="delete" data-prof="${esc(p.id)}" ${st.busy ? "disabled" : ""} title="Remove this custom model">Remove</button>`
        : "";

      return `
        <div class="colab-prof-row ${isLive ? "is-live" : ""}" data-profile-id="${esc(p.id)}">
          <div class="colab-prof-head">
            <div class="colab-prof-title">
              <span class="colab-dot ${b.dot}" aria-hidden="true"></span>
              <strong>${esc(p.label || p.id)}</strong>
              <span class="pill small ${b.cls}">${esc(b.text)}</span>
            </div>
            <div class="colab-prof-meta muted small">${meta.join(" · ")}</div>
          </div>
          <div class="colab-prof-acts">
            ${!isLive ? `<button type="button" class="btn primary sm" data-colab-act="start" data-prof="${esc(p.id)}" ${disStart}>Start</button>` : ""}
            ${(isLive || isStarting) ? `<button type="button" class="btn danger sm" data-colab-act="stop" data-prof="${esc(p.id)}" ${disStop}>Stop</button>` : ""}
            ${liveBtns}
            ${delBtn}
          </div>
        </div>
      `;
    }).join("");

    if (d.last_error) showMsg(d.last_error, "err");
  }

  const isAuthed = () => !!(app().csrf && app().csrf());

  async function refresh(force) {
    if (!mountCard()) return;
    if (!isAuthed()) {
      schedulePoll(500);
      return;
    }
    try {
      const q = force ? "?refresh=1" : "";
      const d = await api(`/api/system/colab${q}`);
      render(d);
      const fast = d.busy || (d.profiles || []).some((p) => p.state === "loading");
      schedulePoll(fast ? 3000 : 15000);
    } catch {
      schedulePoll(8000);
    }
  }

  function schedulePoll(ms) {
    clearTimeout(st.timer);
    st.timer = setTimeout(() => {
      if (!isAuthed()) {
        refresh(false);
      } else if (visible() || (st.data && (st.data.busy || st.data.state === "degraded")) || !st.data) {
        refresh(false);
      } else {
        schedulePoll(12000);
      }
    }, ms);
  }

  async function runProfileAction(act, prof, extra) {
    st.busy = true;
    showMsg("", "");
    if (st.data) render(st.data);
    try {
      let d;
      if (act === "start") {
        d = await api("/api/system/colab/start", { method: "POST", body: { profile: prof } });
        showMsg(`Starting Colab model '${prof}'… provisioning & loading takes a few minutes.`, "ok");
      } else if (act === "stop") {
        d = await api("/api/system/colab/stop", { method: "POST", body: { profile: prof } });
        showMsg(`Stopped Colab model '${prof}'.`, "ok");
      } else if (act === "extend") {
        const mins = Number(extra) || 60;
        d = await api("/api/system/colab/extend", { method: "POST", body: { profile: prof, minutes: mins } });
        showMsg(`Auto-stop for '${prof}' reset to ${mins} minutes from now.`, "ok");
      } else if (act === "restart") {
        d = await api("/api/system/colab/restart", { method: "POST", body: { profile: prof } });
        showMsg(`Restarting llama-server in-place on '${prof}'…`, "ok");
      } else if (act === "tunnel") {
        d = await api("/api/system/colab/tunnel", { method: "POST", body: { profile: prof } });
        showMsg(`Reconnected SSH tunnel for '${prof}'.`, "ok");
      } else if (act === "delete") {
        d = await api(`/api/system/colab/profiles/${encodeURIComponent(prof)}`, { method: "DELETE" });
        showMsg(`Removed custom Colab model '${prof}'.`, "ok");
      }
      if (d) {
        render(d);
        schedulePoll(d.busy ? 2500 : 12000);
      }
    } catch (e) {
      showMsg(e.message || `Colab action '${act}' failed.`, "err");
    } finally {
      st.busy = false;
      if (st.data) render(st.data);
    }
  }

  function bind(card) {
    const checkBtn = card.querySelector("#colab-job-check");
    const addToggle = card.querySelector("#colab-job-add-toggle");
    const addForm = card.querySelector("#colab-add-form");
    const cancelBtn = card.querySelector("#colab-f-cancel");
    const listEl = card.querySelector("#colab-profiles-list");

    const setAddOpen = (open) => {
      st.addOpen = !!open;
      addForm.classList.toggle("hidden", !st.addOpen);
      addToggle.textContent = st.addOpen ? "Close" : "+ Add model";
    };

    addToggle.addEventListener("click", () => setAddOpen(!st.addOpen));
    cancelBtn.addEventListener("click", () => setAddOpen(false));

    addForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      st.busy = true;
      showMsg("", "");
      try {
        const body = {
          id: card.querySelector("#colab-f-id").value.trim().toLowerCase(),
          label: card.querySelector("#colab-f-label").value.trim(),
          gpu: card.querySelector("#colab-f-gpu").value,
          model: card.querySelector("#colab-f-model").value.trim(),
          hf_repo: card.querySelector("#colab-f-repo").value.trim(),
          hf_file: card.querySelector("#colab-f-file").value.trim(),
          ctx_size: parseInt(card.querySelector("#colab-f-ctx").value, 10) || 65536,
          default_minutes: parseInt(card.querySelector("#colab-f-mins").value, 10) || 60,
          high_mem: card.querySelector("#colab-f-highmem").checked,
          sync_pi: true,
        };
        const d = await api("/api/system/colab/profiles", { method: "POST", body });
        render(d);
        addForm.reset();
        setAddOpen(false);
        showMsg(`Saved Colab model '${body.id}'. Ready to start from Settings, Voice, or kb-tool.`, "ok");
      } catch (err) {
        showMsg(err.message || "Failed to save Colab model.", "err");
      } finally {
        st.busy = false;
        if (st.data) render(st.data);
      }
    });

    listEl.addEventListener("click", (e) => {
      const btn = e.target && e.target.closest && e.target.closest("[data-colab-act]");
      if (!btn || btn.disabled) return;
      const act = btn.getAttribute("data-colab-act");
      const prof = btn.getAttribute("data-prof") || "free";
      if (act === "extend-custom") {
        const raw = global.prompt(`Reset auto-stop timer for '${prof}' to how many minutes from now? (1–720)`, "120");
        if (raw == null) return;
        const mins = parseInt(String(raw).trim(), 10);
        if (!mins || mins < 1 || mins > 720) {
          showMsg("Minutes must be between 1 and 720.", "err");
          return;
        }
        runProfileAction("extend", prof, mins);
        return;
      }
      runProfileAction(act, prof, btn.getAttribute("data-mins"));
    });

    checkBtn.addEventListener("click", async () => {
      st.busy = true;
      showMsg("", "");
      if (st.data) render(st.data);
      try {
        const d = await api("/api/system/colab?refresh=1");
        render(d);
        if (d.signed_in && d.colab_access) {
          showMsg("Verified Google sign-in, Colab access, and live sessions.", "ok");
        } else {
          showMsg(d.auth_message || "Colab access check failed.", "err");
        }
      } catch (e) {
        showMsg(e.message || "Failed to check Colab status.", "err");
      } finally {
        st.busy = false;
        if (st.data) render(st.data);
      }
    });
  }

  function boot() {
    mountCard();
    refresh(false);
    document.addEventListener("click", (e) => {
      const tab = e.target && e.target.closest && e.target.closest('[data-tab="settings"]');
      if (tab) setTimeout(() => refresh(false), 80);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  global.KBColabJob = { refresh };
})(window);
