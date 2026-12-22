/* KB// Settings -> Background Jobs (KB Wiki Server).
 * Mounts a zero-token control card inside #tab-settings under "System & security"
 * to start, rebuild, and stop `kbsite.py` directly from the harness without invoking an agent. */
(function (global) {
  "use strict";

  const esc = (s) =>
    String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const app = () => global.KBApp || {};
  const visible = () => !!(app().isViewVisible ? app().isViewVisible("settings") : document.querySelector("#tab-settings.active"));

  const st = { data: null, busy: false, timer: 0, mounted: false };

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
    const sysCards = document.getElementById("settings-system-cards");
    const hostCard = sysCards ? sysCards.closest(".card") : null;
    if (!hostCard || !hostCard.parentElement) return false;

    const card = document.createElement("div");
    card.className = "card wiki-job-card";
    card.id = "settings-jobs-card";
    card.innerHTML = `
      <div class="card-head">
        <h2>// BACKGROUND JOBS</h2>
        <span id="wiki-job-pill" class="pill small">Checking…</span>
      </div>
      <div class="wiki-job-row">
        <div class="wiki-job-info">
          <div class="wiki-job-title"><strong>KB// Wiki</strong> <span class="muted small">(<code>kbsite.py</code> · authenticated at <code>/wiki-site/</code>)</span></div>
          <div id="wiki-job-meta" class="muted small">Build and serve the human-readable wiki behind KB Harness auth without starting an agent turn.</div>
          <div id="wiki-job-links" class="wiki-job-links hidden"></div>
        </div>
        <div class="wiki-job-actions">
          <button id="wiki-job-start" type="button" class="btn primary sm">Start</button>
          <button id="wiki-job-rebuild" type="button" class="btn ghost sm" title="Rebuild _site/ from Markdown">Rebuild</button>
          <button id="wiki-job-stop" type="button" class="btn danger sm" disabled>Stop</button>
        </div>
      </div>
      <div class="wiki-job-opts">
        <label class="toggle-row wiki-job-auto">
          <input id="wiki-job-autostart" type="checkbox" />
          <span>Start automatically with harness</span>
        </label>
      </div>
      <div id="wiki-job-msg" class="alert hidden" role="status" aria-live="polite"></div>
    `;
    hostCard.parentElement.insertBefore(card, hostCard);
    bind(card);
    st.mounted = true;
    return true;
  }

  function showMsg(text, kind) {
    const el = document.getElementById("wiki-job-msg");
    if (!el) return;
    if (!text) {
      el.className = "alert hidden";
      el.textContent = "";
      return;
    }
    el.className = `alert ${kind || "ok"}`;
    el.textContent = text;
  }

  function render(d) {
    st.data = d;
    const pill = document.getElementById("wiki-job-pill");
    const meta = document.getElementById("wiki-job-meta");
    const links = document.getElementById("wiki-job-links");
    const startBtn = document.getElementById("wiki-job-start");
    const rebuildBtn = document.getElementById("wiki-job-rebuild");
    const stopBtn = document.getElementById("wiki-job-stop");
    const autoIn = document.getElementById("wiki-job-autostart");
    if (!pill) return;

    if (d.building) {
      pill.textContent = "BUILDING";
      pill.className = "pill small warn";
    } else if (d.running) {
      pill.textContent = "RUNNING · /wiki-site/";
      pill.className = "pill small ok";
    } else {
      pill.textContent = "STOPPED";
      pill.className = "pill small";
    }

    const parts = [];
    if (d.building) {
      parts.push("Building _site/ from Markdown…");
    } else if (d.running) {
      parts.push("Serving _site/ via KB Harness at /wiki-site/ (authenticated).");
    } else if (d.site_exists) {
      parts.push("KB// Wiki is built and ready to serve at /wiki-site/.");
    } else {
      parts.push("KB// Wiki not built yet — Start will build _site/ first.");
    }
    if (d.last_build_summary) parts.push(d.last_build_summary);
    meta.textContent = parts.join(" ");

    if (d.running) {
      links.innerHTML = `<a href="/wiki-site/" target="_blank" rel="noopener">Open KB// Wiki (/wiki-site/)</a>`;
      links.classList.remove("hidden");
    } else {
      links.innerHTML = "";
      links.classList.add("hidden");
    }

    startBtn.disabled = st.busy || d.building || d.running;
    rebuildBtn.disabled = st.busy || d.building;
    stopBtn.disabled = st.busy || (!d.running && !d.building);
    autoIn.checked = !!d.autostart;

    if (d.last_error) showMsg(d.last_error, "err");
  }

  const isAuthed = () => !!(app().csrf && app().csrf());

  async function refresh() {
    if (!mountCard()) return;
    if (!isAuthed()) {
      schedulePoll(500);
      return;
    }
    try {
      const d = await api("/api/system/wiki");
      render(d);
      schedulePoll(d.building ? 2000 : 10000);
    } catch {
      // Server restarting; retry gently.
      schedulePoll(6000);
    }
  }

  function schedulePoll(ms) {
    clearTimeout(st.timer);
    st.timer = setTimeout(() => {
      if (!isAuthed()) {
        refresh();
      } else if (visible() || (st.data && st.data.building) || !st.data) {
        refresh();
      } else {
        schedulePoll(8000);
      }
    }, ms);
  }

  function bind(card) {
    const startBtn = card.querySelector("#wiki-job-start");
    const rebuildBtn = card.querySelector("#wiki-job-rebuild");
    const stopBtn = card.querySelector("#wiki-job-stop");
    const autoIn = card.querySelector("#wiki-job-autostart");

    startBtn.addEventListener("click", async () => {
      st.busy = true;
      showMsg("", "");
      try {
        const d = await api("/api/system/wiki/start", { method: "POST", body: { rebuild: false } });
        render(d);
        showMsg(
          d.building ? "Building _site/ and starting KB// Wiki…" : "KB// Wiki running at /wiki-site/.",
          "ok",
        );
        schedulePoll(d.building ? 1500 : 8000);
      } catch (e) {
        showMsg(e.message || "Failed to start KB// Wiki.", "err");
      } finally {
        st.busy = false;
        if (st.data) render(st.data);
      }
    });

    rebuildBtn.addEventListener("click", async () => {
      st.busy = true;
      showMsg("", "");
      try {
        const d = await api("/api/system/wiki/build", { method: "POST", body: {} });
        render(d);
        showMsg("Rebuilding _site/ in background…", "ok");
        schedulePoll(1500);
      } catch (e) {
        showMsg(e.message || "Failed to start rebuild.", "err");
      } finally {
        st.busy = false;
        if (st.data) render(st.data);
      }
    });

    stopBtn.addEventListener("click", async () => {
      st.busy = true;
      showMsg("", "");
      try {
        const d = await api("/api/system/wiki/stop", { method: "POST", body: {} });
        render(d);
        showMsg("Wiki server stopped.", "ok");
      } catch (e) {
        showMsg(e.message || "Failed to stop wiki server.", "err");
      } finally {
        st.busy = false;
        if (st.data) render(st.data);
      }
    });

    const saveConfig = async () => {
      try {
        const d = await api("/api/system/wiki/config", { method: "POST", body: { autostart: autoIn.checked } });
        render(d);
        showMsg("Saved wiki job settings.", "ok");
      } catch (e) {
        showMsg(e.message || "Failed to save wiki settings.", "err");
      }
    };
    autoIn.addEventListener("change", saveConfig);
  }

  function boot() {
    mountCard();
    refresh();
    // Refresh immediately when the user switches to Settings.
    document.addEventListener("click", (e) => {
      const tab = e.target && e.target.closest && e.target.closest('[data-tab="settings"]');
      if (tab) setTimeout(refresh, 80);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  global.KBWikiJob = { refresh };
})(window);
