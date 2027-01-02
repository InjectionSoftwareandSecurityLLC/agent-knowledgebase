(() => {
  "use strict";

  const state = {
    csrf: null,
    config: null,
    adapters: [],
    quotas: {},
    recommended: null,
    catalog: [],
    presets: [],
    themes: [],
    appearance: { dynamic_themes: true, custom_color: "" },
    sessions: [],
    currentSessionId: null,
    openSeq: 0,  // bumped by every openSession/createNewSession; stale loads are dropped
    currentPagePath: null,
    filesWorkspaceId: "kb",
    filesDir: "",
    currentFile: null,
    fileViewMode: "preview",
    vimEditor: null,
    terminal: null,
    terminalOpen: false,
    ws: null,
    wsPing: null,
    wsReconnect: null,
    isStreaming: false,
    liveBuf: { text: "", thinking: "", tools: [], status: "running" },
    git: null,
    health: null,
    sysPollTimer: null,
    sysActionBusy: false,
    lastSystemStatus: null,
    lastTsFeedback: null,
    lastSvcFeedback: null,
    sessionFilter: "",
    resumeQueue: [],
    currentAutoResume: null,
  };

  const $ = (id) => document.getElementById(id);
  const isCoarsePointer = () => window.matchMedia && window.matchMedia("(pointer: coarse)").matches;

  function escapeHtml(s) {
    return String(s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function showToast(message, kind = "info", durationMs = 4000) {
    const stack = $("toast-stack");
    if (!stack) return;
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = message;
    // Keep at most three on screen: quick successive actions replace the oldest.
    while (stack.children.length >= 3) stack.firstElementChild.remove();
    stack.appendChild(el);
    setTimeout(() => el.remove(), durationMs);
  }

  function setButtonLoading(btn, loading, busyLabel = "Working...") {
    if (!btn) return;
    if (loading) {
      btn.dataset.origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span> ${escapeHtml(busyLabel)}`;
    } else {
      btn.disabled = false;
      if (btn.dataset.origHtml) btn.innerHTML = btn.dataset.origHtml;
    }
  }

  // ------------------------------------------------------------------ Rich Safe Markdown

  function renderInlineMd(raw) {
    let h = escapeHtml(raw);
    h = h.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    h = h.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
    h = h.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
    h = h.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    return h;
  }

  function renderMarkdownBlock(chunk) {
    const lines = chunk.split("\n");
    const out = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i++; continue; }

      // Headings
      const hm = line.match(/^(#{1,4})\s+(.+)$/);
      if (hm) {
        const lvl = Math.min(4, hm[1].length + 1);
        out.push(`<h${lvl}>${renderInlineMd(hm[2])}</h${lvl}>`);
        i++;
        continue;
      }

      // Horizontal rule
      if (/^(\-{3,}|\*{3,}|_{3,})$/.test(line.trim())) {
        out.push("<hr />");
        i++;
        continue;
      }

      // Blockquote
      if (/^>\s?/.test(line)) {
        const bq = [];
        while (i < lines.length && /^>\s?/.test(lines[i])) {
          bq.push(renderInlineMd(lines[i].replace(/^>\s?/, "")));
          i++;
        }
        out.push(`<blockquote>${bq.join("<br>")}</blockquote>`);
        continue;
      }

      // Markdown table
      if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
        const parseRow = (r) => r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
        const headers = parseRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
          rows.push(parseRow(lines[i]));
          i++;
        }
        const th = headers.map((c) => `<th>${renderInlineMd(c)}</th>`).join("");
        const tb = rows.map((r) => `<tr>${r.map((c) => `<td>${renderInlineMd(c)}</td>`).join("")}</tr>`).join("");
        out.push(`<div class="table-wrap"><table><thead><tr>${th}</tr></thead><tbody>${tb}</tbody></table></div>`);
        continue;
      }

      // Unordered list
      if (/^\s*[-*+]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
          items.push(`<li>${renderInlineMd(lines[i].replace(/^\s*[-*+]\s+/, ""))}</li>`);
          i++;
        }
        out.push(`<ul>${items.join("")}</ul>`);
        continue;
      }

      // Ordered list
      if (/^\s*\d+\.\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          items.push(`<li>${renderInlineMd(lines[i].replace(/^\s*\d+\.\s+/, ""))}</li>`);
          i++;
        }
        out.push(`<ol>${items.join("")}</ol>`);
        continue;
      }

      // Paragraph
      const para = [];
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^(#{1,4})\s+/.test(lines[i]) &&
        !/^>\s?/.test(lines[i]) &&
        !/^\s*[-*+]\s+/.test(lines[i]) &&
        !/^\s*\d+\.\s+/.test(lines[i])
      ) {
        para.push(renderInlineMd(lines[i]));
        i++;
      }
      out.push(`<p>${para.join("<br>")}</p>`);
    }
    return out.join("");
  }

  function renderSafeMarkdown(text) {
    const raw = String(text || "");
    const parts = raw.split(/(```[\s\S]*?```)/g);
    return parts.map((part) => {
      if (part.startsWith("```") && part.endsWith("```")) {
        const body = part.slice(3, -3);
        const nl = body.indexOf("\n");
        const lang = nl >= 0 ? body.slice(0, nl).trim() : "";
        const code = nl >= 0 ? body.slice(nl + 1) : body;
        return `
          <div class="code-block">
            <div class="code-head">
              <span>${escapeHtml(lang || "code")}</span>
              <button type="button" class="msg-copy code-copy-btn">Copy</button>
            </div>
            <pre><code>${escapeHtml(code)}</code></pre>
          </div>`;
      }
      return renderMarkdownBlock(part);
    }).join("");
  }

  function wireCodeCopyButtons(container) {
    if (!container) return;
    container.querySelectorAll(".code-copy-btn").forEach((btn) => {
      btn.onclick = () => {
        const code = btn.closest(".code-block")?.querySelector("code")?.textContent || "";
        if (navigator.clipboard) navigator.clipboard.writeText(code).catch(() => {});
        btn.textContent = "Copied";
        setTimeout(() => { btn.textContent = "Copy"; }, 1400);
      };
    });
  }

  function wirePasswordToggles() {
    document.querySelectorAll(".pw-toggle").forEach((btn) => {
      btn.onclick = () => {
        const inp = $(btn.dataset.target);
        if (!inp) return;
        const isPw = inp.type === "password";
        inp.type = isPw ? "text" : "password";
        btn.textContent = isPw ? "Hide" : "Show";
      };
    });
  }

  async function api(url, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (state.csrf && opts.method && opts.method !== "GET") {
      headers["X-CSRF-Token"] = state.csrf;
    }
    const res = await fetch(url, Object.assign({}, opts, { headers, credentials: "same-origin" }));
    const data = await res.json().catch(() => ({}));
    if (res.status === 428 && !opts.asked) {
      // The chat's model may train on what it's sent: ask, then send the same request again.
      const sid = (url.match(/\/api\/sessions\/([^/]+)\//) || [])[1];
      if (sid && await askTrainingApproval(data.detail)) {
        await api(`/api/sessions/${sid}/training-approval`, { method: "POST", body: JSON.stringify({ key: res.headers.get("X-KB-Training-Key") }) });
        return api(url, Object.assign({}, opts, { asked: true }));
      }
      throw new Error("Not sent. Approve the model, or pick another one.");
    }
    if (!res.ok) {
      throw new Error(data.detail || `Request failed (${res.status})`);
    }
    return data;
  }

  function askTrainingApproval(detail) {
    const modal = $("training-modal");
    if (!modal) return Promise.resolve(false);
    $("training-what").textContent = detail || "This model may train on what it is sent.";
    modal.classList.remove("hidden");
    const back = document.activeElement;
    $("training-cancel-btn").focus();
    return new Promise((resolve) => {
      const done = (ok) => {
        modal.classList.add("hidden");
        document.removeEventListener("keydown", onKey, true);
        if (back && back.focus) back.focus();
        resolve(ok);
      };
      const onKey = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); done(false); } };
      document.addEventListener("keydown", onKey, true);
      $("training-approve-btn").onclick = () => done(true);
      $("training-cancel-btn").onclick = () => done(false);
      modal.onclick = (e) => { if (e.target === modal) done(false); };
    });
  }

  // ------------------------------------------------------------------ Mobile Visual Viewport & Auto-Grow

  // Phones: pin the app to the *visible* viewport. iOS Safari ignores interactive-widget and,
  // when the keyboard opens, scrolls the whole page up instead of resizing it (the "screen
  // pushes up" bug). The shell is position:fixed at the visual viewport's offset and height,
  // and any page scroll the browser forces is undone, so the top bar stays put and only the
  // content area shrinks above the keyboard.
  function wireVisualViewport() {
    const root = document.documentElement;
    let maxH = 0, raf = 0;
    const isTyping = () => {
      const a = document.activeElement;
      return !!a && (a.tagName === "TEXTAREA" || (a.tagName === "INPUT" && !/^(checkbox|radio|range|button|submit)$/i.test(a.type)) || a.isContentEditable);
    };
    const apply = () => {
      raf = 0;
      const vv = window.visualViewport;
      if (!vv) { root.style.setProperty("--vvh", "100dvh"); return; }
      maxH = Math.max(maxH, vv.height, window.innerHeight);
      root.style.setProperty("--vvh", `${Math.round(vv.height)}px`);
      root.style.setProperty("--vvtop", `${Math.round(Math.max(0, vv.offsetTop))}px`);
      // Works whether the browser resizes the layout (Android) or not (iOS).
      document.body.classList.toggle("kbd-open", isTyping() && maxH - vv.height > 140);
      const shell = document.getElementById("app-shell");
      if (window.scrollY !== 0 && shell && !shell.classList.contains("hidden")) window.scrollTo(0, 0);
    };
    const update = () => { if (!raf) raf = requestAnimationFrame(apply); };
    apply();
    if (window.visualViewport) {
      window.visualViewport.addEventListener("resize", update);
      window.visualViewport.addEventListener("scroll", update);
    }
    window.addEventListener("resize", update);
    window.addEventListener("orientationchange", () => { maxH = 0; setTimeout(update, 300); });
    document.addEventListener("focusin", update);
    document.addEventListener("focusout", () => setTimeout(update, 50));
  }

  function autoResizeComposer() {
    const ta = $("chat-input");
    if (!ta) return;
    ta.style.height = "auto";
    const maxPx = window.innerWidth <= 820 ? Math.round(window.innerHeight * 0.32) : 220;
    const next = Math.min(Math.max(ta.scrollHeight, 40), maxPx);
    ta.style.height = `${next}px`;
    updateSendButtonState();
  }

  function updateSendButtonState() {
    const btn = $("send-btn");
    const stopBtn = $("stop-btn");
    const queueBtn = $("queue-btn");
    const ta = $("chat-input");
    const hint = $("composer-kbd-hint");
    if (!btn || !ta) return;
    const sendIcon = btn.querySelector(".icon-send");
    const forceIcon = btn.querySelector(".icon-force");
    const hasText = Boolean(ta.value.trim());

    if (stopBtn) stopBtn.classList.toggle("hidden", !state.isStreaming);
    if (queueBtn) {
      queueBtn.classList.toggle("hidden", !state.isStreaming);
      queueBtn.disabled = !hasText;
    }

    if (state.isStreaming) {
      btn.type = "submit";
      btn.disabled = !hasText;
      btn.classList.toggle("force-mode", hasText);
      btn.classList.remove("stopping");
      btn.setAttribute("aria-label", hasText ? "Interrupt & force send" : "Type to force send");
      btn.title = hasText ? "Interrupt running turn & send now" : "Type a message to interrupt & force send";
      if (sendIcon) sendIcon.classList.add("hidden");
      if (forceIcon) forceIcon.classList.remove("hidden");
      if (hint) hint.textContent = hasText ? "⚡ ↵ Force Send" : "Running… type to interrupt";
    } else {
      btn.type = "submit";
      btn.classList.remove("stopping", "force-mode");
      btn.disabled = !hasText;
      btn.setAttribute("aria-label", "Send message");
      btn.title = "Send message";
      if (sendIcon) sendIcon.classList.remove("hidden");
      if (forceIcon) forceIcon.classList.add("hidden");
      if (hint) hint.textContent = "↵ Send";
    }
  }

  // ------------------------------------------------------------------ Auth & Setup

  function hideBootLoader() {
    const el = $("boot-loader");
    if (el) el.classList.add("hidden");
  }

  // Small public surface for sibling modules (voice.js).
  window.KBApp = {
    csrf: () => state.csrf || "",
    // False on the login page. Modules wait for the `kb:signed-in` event before calling the API.
    signedIn: () => !!state.signedIn,
    toast: (...a) => showToast(...a),
    currentSessionId: () => state.currentSessionId,
    // Wake words for voice.js: the agent name and its aliases from Settings → Agent name & wake-word.
    wakeWords: () => {
      const p = (state.config && state.config.persona) || {};
      return [p.name || "KB assistant", ...(p.aliases || [])].map((w) => String(w || "").trim()).filter(Boolean);
    },
    agentName: () => ((state.config && state.config.persona && state.config.persona.name) || "KB assistant"),
    // Wake phrases are the persona's aliases (synced across devices); the name is always one too.
    saveWakePhrases: async (aliases) => {
      const p = (state.config && state.config.persona) || {};
      await api("/api/settings/persona", { method: "POST", body: JSON.stringify({ name: p.name || "KB assistant", aliases }) });
      await refreshBootstrap();
    },
    // Tab completion (complete.js).
    slashCommands: () => SLASH_COMMANDS,
    runSlash: (cmd) => handleSlashCommand(cmd),
    currentWorkspaceId: () => ($("ctrl-workspace") && $("ctrl-workspace").value) || "kb",
    scopeWorkspaceId: () => ($("ctrl-workspace") && $("ctrl-workspace").value) || "kb",
    openChat: async (sid) => { switchTab("chat"); if (sid && sid !== state.currentSessionId) await openSession(sid); },
    showView: (v, opts) => { if (window.KBDock && window.KBDock.ready) window.KBDock.show(v, opts || {}); },
    isViewVisible: (v) => !!(window.KBDock && window.KBDock.ready && window.KBDock.isVisible(v)),
    // KB Assistant Live (live.js): the chat cycler, new-chat launcher and LiveKit session.
    api: (url, opts) => api(url, opts),
    markdown: (text) => renderSafeMarkdown(text),
    toast: (msg, kind, ms) => showToast(msg, kind, ms),
    sessions: () => state.sessions.slice(),
    enabledAdapters: () => {
      const enabled = (state.config && state.config.adapters && state.config.adapters.enabled) || [];
      return (state.adapters || []).filter((a) => !enabled.length || enabled.includes(a.id));
    },
    setLaunchDefaults: (prefs) => { state.launch = prefs || null; },
    createSession: (overrides) => createNewSession(overrides || {}),
    // chat_rename.js: rename a chat (works while a turn is running; the server trims to 120 chars).
    renameSession: async (sid, title) => {
      const res = await api(`/api/sessions/${sid}`, { method: "PATCH", body: JSON.stringify({ title }) });
      const i = state.sessions.findIndex((x) => x.id === sid);
      if (i >= 0) state.sessions[i] = Object.assign({}, state.sessions[i], (res && res.session) || { title });
      renderSessionList();
      return state.sessions[i];
    },
    // Show a chat beside the current view (split on desktop) without stealing focus.
    focusChat: async (sid) => {
      if (window.KBDock && window.KBDock.ready) { if (!window.KBDock.isVisible("chat")) window.KBDock.show("chat", { split: true }); }
      else switchTab("chat");
      if (sid && sid !== state.currentSessionId) await openSession(sid);
    },
    sendVoice: async (text) => {
      const t = String(text || "").trim();
      if (!t || !$("chat-form")) return;
      if (window.KBDock && window.KBDock.ready && !window.KBDock.isVisible("chat")) window.KBDock.show("chat", { split: true });
      $("chat-input").value = t;
      state.nextVoice = true;
      $("chat-form").requestSubmit();
    },
  };

  async function boot() {
    wireVisualViewport();
    wirePasswordToggles();
    const st = await api("/api/auth/status");
    if (!st.initialized) {
      if (!st.can_setup_here) {
        hideBootLoader();
        document.body.innerHTML = `<div class="auth-shell"><div class="auth-card"><div class="brand-lg">KB<span class="slash">//</span> HARNESS</div><p class="alert err">First-run initialization is restricted to direct localhost or CLI (<code>.venv/bin/python -m core.harness.server init</code>).</p></div></div>`;
        return;
      }
      renderSetup();
      $("setup-view").classList.remove("hidden");
      hideBootLoader();
      return;
    }
    if (!st.authenticated) {
      $("login-view").classList.remove("hidden");
      if (st.totp_required) $("login-totp-wrap").classList.remove("hidden");
      hideBootLoader();
      return;
    }
    state.csrf = st.csrf_token;
    await enterApp();
    hideBootLoader();
  }

  function renderAdapterCheckboxes(container, adapters, enabledList, isInitial) {
    const anyDetected = adapters.some((a) => a.available);
    container.innerHTML = "";
    for (const a of adapters) {
      const checked = isInitial ? (anyDetected ? a.available : false) : (enabledList || []).includes(a.id);
      const badge = a.available
        ? `<span class="pill ok">detected</span>`
        : `<span class="pill">not installed</span>`;
      const installAction = !a.available
        ? (a.installable
          ? `<div style="margin-top:6px;display:flex;align-items:center;gap:8px;flex-wrap:wrap">
               <button type="button" class="btn ghost sm adapter-install-btn" data-adapter-id="${escapeHtml(a.id)}">Install ${escapeHtml(a.display_name)}</button>
               ${a.install_cmd ? `<code class="small muted">${escapeHtml(a.install_cmd)}</code>` : ""}
             </div>`
          : (a.install_hint ? `<div class="muted small" style="margin-top:4px">${escapeHtml(a.install_hint)}</div>` : ""))
        : "";
      const auth = a.auth || {};
      const providers = Array.isArray(auth.providers) && auth.providers.length ? auth.providers : null;
      const authBadge = a.available && auth.auth_configured ? ` <span class="pill ok">key saved</span>` : "";
      const recBadge = a.recommended ? ` <span class="pill rec" title="${escapeHtml(a.recommended_note || "")}">recommended</span>` : "";
      const recNote = a.recommended && a.recommended_note
        ? `<div class="small" style="margin-top:2px;color:var(--accent)">${escapeHtml(a.recommended_note)}</div>`
        : "";
      const providerPicker = providers
        ? `<select class="adapter-provider-select" aria-label="API key provider" style="max-width:220px">${providers.map((p) =>
            `<option value="${escapeHtml(p.env_var)}" data-url="${escapeHtml(p.url || "")}" data-ph="${escapeHtml(p.placeholder || p.env_var)}">${escapeHtml(p.label)}</option>`
          ).join("")}</select>`
        : (auth.env_var ? `<code class="small muted">${escapeHtml(auth.env_var)}</code>` : "");
      const defaultUrl = providers ? (providers[0].url || auth.key_url || "") : (auth.key_url || "");
      const defaultPh = providers ? (providers[0].placeholder || providers[0].env_var) : (auth.key_placeholder || auth.env_var || "");
      const defaultEnv = providers ? providers[0].env_var : (auth.env_var || "");
      const authPanel = a.available && (auth.env_var || auth.oauth_cmd || providers)
        ? `<details class="adapter-auth-box" style="margin-top:6px">
             <summary class="small muted" style="cursor:pointer;user-select:none">Sign in / Configure API Key</summary>
             <div style="display:grid;gap:6px;margin-top:6px">
               ${auth.note ? `<div class="muted small">${escapeHtml(auth.note)}</div>` : ""}
               ${defaultEnv ? `<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
                 ${providerPicker}
                 <input type="password" class="adapter-key-input" placeholder="${escapeHtml(defaultPh)}" style="flex:1;min-width:160px" autocomplete="off" />
                 <button type="button" class="btn primary xs adapter-save-key-btn" data-adapter-id="${escapeHtml(a.id)}" data-env-var="${escapeHtml(defaultEnv)}">Save Key</button>
                 ${defaultUrl ? `<a href="${escapeHtml(defaultUrl)}" target="_blank" rel="noopener" class="small muted adapter-key-link">Get Key ↗</a>` : ""}
               </div>` : ""}
               ${auth.oauth_cmd ? `<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                 <span class="small muted">OAuth CLI: <code>${escapeHtml(auth.oauth_cmd)}</code></span>
                 ${container.id !== "setup-adapters-list" ? `<button type="button" class="btn ghost xs adapter-oauth-term-btn" data-cmd="${escapeHtml(auth.oauth_cmd)}">Open Terminal to Sign In</button>` : ""}
               </div>` : ""}
             </div>
           </details>`
        : "";
      const row = document.createElement("div");
      row.className = "check-row";
      row.innerHTML = `
        <input type="checkbox" value="${escapeHtml(a.id)}" ${checked ? "checked" : ""} />
        <div style="flex:1;min-width:0">
          <div><strong>${escapeHtml(a.display_name)}</strong> ${badge}${recBadge}${authBadge}</div>
          <div class="muted small">${escapeHtml(a.description)}</div>
          ${recNote}
          ${installAction}
          ${authPanel}
        </div>
      `;
      const provSel = row.querySelector(".adapter-provider-select");
      if (provSel) {
        provSel.addEventListener("change", () => {
          const opt = provSel.options[provSel.selectedIndex];
          const inp = row.querySelector(".adapter-key-input");
          const link = row.querySelector(".adapter-key-link");
          const sbtn = row.querySelector(".adapter-save-key-btn");
          if (sbtn) sbtn.dataset.envVar = provSel.value;
          if (inp && opt && opt.dataset.ph) inp.placeholder = opt.dataset.ph;
          if (link && opt && opt.dataset.url) link.href = opt.dataset.url;
        });
      }
      const saveKeyBtn = row.querySelector(".adapter-save-key-btn");
      if (saveKeyBtn) {
        saveKeyBtn.addEventListener("click", async (ev) => {
          ev.preventDefault();
          const inp = row.querySelector(".adapter-key-input");
          const val = (inp && inp.value || "").trim();
          if (!val) { showToast("Paste an API key first.", "err"); return; }
          saveKeyBtn.disabled = true;
          saveKeyBtn.textContent = "Saving…";
          const authEp = container.id === "setup-adapters-list" ? "/api/setup/adapters/auth" : "/api/adapters/auth";
          try {
            const res = await api(authEp, {
              method: "POST",
              body: JSON.stringify({ adapter_id: a.id, env_var: saveKeyBtn.dataset.envVar, api_key: val }),
            });
            showToast(`Saved ${saveKeyBtn.dataset.envVar} (mode 0600)!`, "ok");
            const curChecked = Array.from(container.querySelectorAll("input[type=checkbox]:checked")).map((i) => i.value);
            if (!curChecked.includes(a.id)) curChecked.push(a.id);
            renderAdapterCheckboxes(container, res.adapters || adapters, curChecked, false);
          } catch (ex) {
            showToast(ex.message || "Could not save key", "err");
            saveKeyBtn.disabled = false;
            saveKeyBtn.textContent = "Save Key";
          }
        });
      }
      const oauthBtn = row.querySelector(".adapter-oauth-term-btn");
      if (oauthBtn) {
        oauthBtn.addEventListener("click", (ev) => {
          ev.preventDefault();
          const cmd = oauthBtn.dataset.cmd || "";
          if (navigator.clipboard && cmd) navigator.clipboard.writeText(cmd).catch(() => {});
          if (window.KBApp && window.KBApp.showView) window.KBApp.showView("terminal");
          showToast(`Terminal opened — run \`${cmd}\` (copied to clipboard) to complete OAuth sign-in.`, "info", 6000);
        });
      }
      const btn = row.querySelector(".adapter-install-btn");
      if (btn) {
        btn.addEventListener("click", async (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          const prevText = btn.textContent;
          btn.disabled = true;
          btn.textContent = `Installing ${a.display_name}...`;
          const endpoint = container.id === "setup-adapters-list" ? "/api/setup/adapters/install" : "/api/adapters/install";
          try {
            const res = await api(endpoint, {
              method: "POST",
              body: JSON.stringify({ adapter_id: a.id }),
            });
            const nextAdapters = res.adapters || adapters;
            if (res.ok && res.available) {
              showToast(`${a.display_name} installed and detected!`, "ok");
              const curChecked = Array.from(container.querySelectorAll("input[type=checkbox]:checked")).map((i) => i.value);
              if (!curChecked.includes(a.id)) curChecked.push(a.id);
              renderAdapterCheckboxes(container, nextAdapters, curChecked, false);
            } else {
              const detail = res.error || (res.output ? res.output.slice(-200) : "Installer finished, but CLI was not detected on PATH.");
              showToast(`${a.display_name}: ${detail}`, "err", 7000);
              btn.disabled = false;
              btn.textContent = prevText;
            }
          } catch (ex) {
            showToast(`${a.display_name} install failed: ${ex.message}`, "err", 7000);
            btn.disabled = false;
            btn.textContent = prevText;
          }
        });
      }
      container.appendChild(row);
    }
  }

  function stopSystemPoll() {
    if (state.sysPollTimer) {
      clearInterval(state.sysPollTimer);
      state.sysPollTimer = null;
    }
  }

  function startSystemPoll(containerId) {
    stopSystemPoll();
    const tick = async () => {
      if (state.sysActionBusy) return;
      const box = $(containerId);
      if (!box || box.offsetParent === null) return;
      try {
        const sys = await api("/api/system/status");
        if (state.sysActionBusy) return;
        state.lastSystemStatus = sys;
        renderInteractiveSystemCards(containerId, sys);
      } catch (_) {}
    };
    tick();
    state.sysPollTimer = setInterval(tick, 3500);
  }

  function renderInteractiveSystemCards(containerId, sys) {
    const box = $(containerId);
    if (box) window.KBReading.keep(box, () => drawSystemCards(containerId, box, sys));
  }

  function drawSystemCards(containerId, box, sys) {
    const ts = (sys && sys.tailscale) || {};
    const allowUsers = ((state.config && state.config.auth && state.config.auth.allowed_tailscale_users) || []).join(", ");

    const tsStatePill = ts.running
      ? `<span class="pill ok">Connected</span>`
      : `<span class="pill warn">${escapeHtml(ts.backend_state || "Stopped")}</span>`;
    const servePill = ts.serve_active
      ? `<span class="pill ok">✓ Private HTTPS Active</span>`
      : `<span class="pill">Private HTTPS: Off</span>`;

    let tsFeedbackHtml = "";
    if (state.lastTsFeedback) {
      const fb = state.lastTsFeedback;
      if (fb.needs_tailnet_enable && fb.enable_url) {
        tsFeedbackHtml = `
          <div class="alert warn">
            <div><strong>One-time Tailscale approval needed:</strong> ${escapeHtml(fb.message)}</div>
            <div class="btn-row">
              <a class="btn primary sm" href="${escapeHtml(fb.enable_url)}" target="_blank" rel="noopener">Open Tailscale Admin to Enable Serve ↗</a>
            </div>
          </div>`;
      } else {
        tsFeedbackHtml = `<div class="alert ${fb.ok ? "ok" : "err"}">${escapeHtml(fb.message)}</div>`;
      }
    }

    const phoneQrHtml = ts.serve_active && ts.serve_url
      ? `<div class="qr-panel">
           ${ts.serve_qr_data_uri ? `<div class="qr-frame"><img src="${ts.serve_qr_data_uri}" alt="Scan on phone over Tailscale" /></div>` : ""}
           <div class="qr-meta">
             <div><strong>Open on your phone (with Tailscale on)</strong></div>
             <div><a href="${escapeHtml(ts.serve_url)}" target="_blank" rel="noopener">${escapeHtml(ts.serve_url)}</a></div>
           </div>
         </div>`
      : "";

    const tsActionBtn = !ts.installed
      ? `<button type="button" class="btn ghost sm" disabled>Install Tailscale first</button>`
      : !ts.running
        ? `<button type="button" class="btn ghost sm" disabled>Start Tailscale.app to enable</button>`
        : ts.serve_active
          ? `<button type="button" class="btn ghost sm" data-sys-act="ts-off">Disable Private HTTPS</button>`
          : `<button type="button" class="btn primary sm" data-sys-act="ts-on">Enable Private HTTPS</button>`;

    const svcPill = sys.service_installed
      ? `<span class="pill ok">✓ Installed</span>`
      : `<span class="pill">Not installed</span>`;
    const svcBtn = sys.service_installed
      ? `<button type="button" class="btn ghost sm" data-sys-act="svc-install">Reinstall / Update Service</button>`
      : `<button type="button" class="btn primary sm" data-sys-act="svc-install">Install Background Service</button>`;
    const svcFbHtml = state.lastSvcFeedback
      ? `<div class="alert ${state.lastSvcFeedback.ok ? "ok" : "err"}">${escapeHtml(state.lastSvcFeedback.message)}</div>`
      : "";

    const existingInput = box.querySelector("[data-sys-ts-users]");
    const preservedUsers = existingInput ? existingInput.value : allowUsers;

    box.innerHTML = `
      <div class="sys-card ${ts.serve_active ? "active-ok" : ""}">
        <div class="sys-card-head">
          <span class="sys-card-title">1. Tailscale Private HTTPS</span>
          <div class="meta-row">${tsStatePill} ${servePill}</div>
        </div>
        <div class="muted small">
          ${ts.dns_name ? `Host: <code>${escapeHtml(ts.dns_name)}</code>` : "No active tailnet host detected."}
          ${ts.self_user ? ` · Account: <code>${escapeHtml(ts.self_user)}</code>` : ""}
        </div>
        ${!ts.running ? `<div class="muted small">Start Tailscale on this machine — this panel updates automatically once connected.</div>` : ""}
        ${phoneQrHtml}
        ${tsFeedbackHtml}
        <div class="btn-row">${tsActionBtn}</div>
        <label class="field" style="margin:4px 0 0">
          <span>Allowed Tailscale users (optional, comma-separated emails)</span>
          <div class="inline-form" style="margin:0">
            <input type="text" data-sys-ts-users value="${escapeHtml(preservedUsers)}" placeholder="${escapeHtml(ts.self_user || "you@example.com")}" />
            <button type="button" class="btn ghost sm" data-sys-act="save-ts-users">Save</button>
          </div>
        </label>
      </div>

      <div class="sys-card ${sys.service_installed ? "active-ok" : ""}">
        <div class="sys-card-head">
          <span class="sys-card-title">2. Background Auto-Start (${sys.platform === "macos" ? "macOS launchd" : "Linux systemd"})</span>
          ${svcPill}
        </div>
        <div class="muted small">Runs KB// Harness automatically on login: <code>${escapeHtml(sys.service_path || "")}</code></div>
        ${svcFbHtml}
        <div class="btn-row">${svcBtn}</div>
      </div>
    `;

    const bind = (sel, fn) => {
      const el = box.querySelector(sel);
      if (el) el.onclick = () => fn(el);
    };

    bind('[data-sys-act="ts-on"]', async (btn) => {
      state.sysActionBusy = true;
      setButtonLoading(btn, true, "Contacting Tailscale...");
      state.lastTsFeedback = null;
      try {
        const res = await api("/api/system/tailscale", {
          method: "POST",
          body: JSON.stringify({ enable: true, port: Number(location.port) || 8787 }),
        });
        state.lastTsFeedback = res;
        showToast(res.message || (res.ok ? "Tailscale HTTPS enabled!" : "Action needed for Tailscale Serve."), res.ok ? "ok" : (res.needs_tailnet_enable ? "warn" : "err"), 6500);
        if (res.system) {
          state.lastSystemStatus = res.system;
          renderInteractiveSystemCards(containerId, res.system);
        } else {
          renderInteractiveSystemCards(containerId, sys);
        }
      } catch (ex) {
        state.lastTsFeedback = { ok: false, message: ex.message };
        showToast(ex.message, "err", 6000);
        renderInteractiveSystemCards(containerId, sys);
      } finally {
        state.sysActionBusy = false;
      }
    });

    bind('[data-sys-act="ts-off"]', async (btn) => {
      state.sysActionBusy = true;
      setButtonLoading(btn, true, "Disabling...");
      try {
        const res = await api("/api/system/tailscale", {
          method: "POST",
          body: JSON.stringify({ enable: false, port: Number(location.port) || 8787 }),
        });
        state.lastTsFeedback = res;
        showToast(res.message || "Tailscale Serve disabled.", res.ok ? "ok" : "err");
        if (res.system) {
          state.lastSystemStatus = res.system;
          renderInteractiveSystemCards(containerId, res.system);
        }
      } catch (ex) {
        state.lastTsFeedback = { ok: false, message: ex.message };
        showToast(ex.message, "err");
      } finally {
        state.sysActionBusy = false;
      }
    });

    bind('[data-sys-act="save-ts-users"]', async (btn) => {
      state.sysActionBusy = true;
      const inp = box.querySelector("[data-sys-ts-users]");
      const users = (inp ? inp.value : "").split(",").map((s) => s.trim()).filter(Boolean);
      setButtonLoading(btn, true, "Saving...");
      try {
        await api("/api/settings/tailscale-users", { method: "POST", body: JSON.stringify({ allowed_tailscale_users: users }) });
        if (state.config && state.config.auth) state.config.auth.allowed_tailscale_users = users;
        showToast(users.length ? `Saved Tailscale allowlist (${users.length})` : "Cleared Tailscale allowlist.", "ok");
      } catch (ex) {
        showToast(ex.message, "err");
      } finally {
        state.sysActionBusy = false;
        setButtonLoading(btn, false);
      }
    });

    bind('[data-sys-act="svc-install"]', async (btn) => {
      state.sysActionBusy = true;
      setButtonLoading(btn, true, "Installing...");
      try {
        const res = await api("/api/system/service", { method: "POST", body: JSON.stringify({ port: Number(location.port) || 8787 }) });
        state.lastSvcFeedback = res;
        showToast("Background service installed!", "ok", 5000);
        if (res.system) {
          state.lastSystemStatus = res.system;
          renderInteractiveSystemCards(containerId, res.system);
        }
      } catch (ex) {
        state.lastSvcFeedback = { ok: false, message: ex.message };
        showToast(ex.message, "err", 6000);
        renderInteractiveSystemCards(containerId, sys);
      } finally {
        state.sysActionBusy = false;
      }
    });
  }

  function renderSetup() {
    let totpLoaded = false;
    let adaptersLoaded = false;

    const loadAdaptersAsync = async () => {
      if (adaptersLoaded) return;
      const listEl = $("setup-adapters-list");
      listEl.innerHTML = `<div class="loading-row"><span class="spinner"></span> Detecting installed agent harnesses (agy, pi, claude, gemini)...</div>`;
      try {
        const res = await api("/api/setup/adapters");
        adaptersLoaded = true;
        renderAdapterCheckboxes(listEl, res.adapters || [], null, true);
      } catch (ex) {
        listEl.innerHTML = `<div class="alert err">${escapeHtml(ex.message)}</div>`;
      }
    };
    loadAdaptersAsync();

    let maxStepReached = 1;
    const showStep = (n) => {
      if (n > maxStepReached) maxStepReached = n;
      document.querySelectorAll("#wizard-stepper .step").forEach((el) => {
        const s = Number(el.dataset.step);
        el.classList.toggle("active", s === n);
        el.classList.toggle("done", s < n);
        el.style.cursor = s <= maxStepReached ? "pointer" : "default";
      });
      document.querySelectorAll(".wizard-pane").forEach((p) => {
        p.classList.toggle("hidden", Number(p.dataset.step) !== n);
      });
      if (n === 2 && $("setup-totp").checked && !totpLoaded) loadSetupTotpPreview();
      if (n === 3 && !adaptersLoaded) loadAdaptersAsync();
      if (n === 4) startSystemPoll("wiz-system-cards");
      else stopSystemPoll();
      if (n === 5) loadWizardVoiceStatus();
    };
    document.querySelectorAll("#wizard-stepper .step").forEach((el) => {
      el.addEventListener("click", () => {
        const target = Number(el.dataset.step);
        if (target <= maxStepReached) showStep(target);
      });
    });

    const loadWizardVoiceStatus = async () => {
      const badge = $("wiz-voice-badge");
      const msg = $("wiz-voice-status");
      const btnLocal = $("wiz-install-local-voice");
      const btnClone = $("wiz-install-voice-clone");
      if (!badge) return;
      try {
        const lk = await api("/api/livekit/status");
        const loc = (lk.engines && lk.engines.local) || {};
        const cv = lk.custom_voice || {};
        const missing = Array.isArray(loc.missing) ? loc.missing : [];
        if (!missing.length) {
          badge.textContent = "Local voice ready";
          badge.className = "pill ok";
          if (btnLocal) { btnLocal.textContent = "✓ Local Voice Installed"; btnLocal.disabled = true; }
        } else {
          badge.textContent = `Missing: ${missing.join(", ")}`;
          badge.className = "pill";
          if (btnLocal) { btnLocal.textContent = "Install Local Voice"; btnLocal.disabled = false; }
        }
        if (btnClone) {
          if (cv.installed) {
            btnClone.textContent = `✓ Voice Cloning (${cv.backend_label || "ready"})`;
            btnClone.disabled = true;
          } else {
            btnClone.textContent = cv.install_label || "Install Local Voice Cloning";
            btnClone.disabled = false;
          }
        }
        if (msg) {
          const bits = [];
          if (!missing.length) bits.push("LiveKit + Whisper ready");
          if (cv.installed) bits.push(`Cloning engine: ${cv.engine || "ready"}`);
          if (lk.general_ready) bits.push("Gemini key saved");
          msg.textContent = bits.join(" · ");
        }
      } catch (ex) {
        badge.textContent = "Unavailable";
        if (msg) msg.textContent = ex.message || "";
      }
    };

    const updatePwHint = () => {
      const pw = $("setup-password").value;
      const pw2 = $("setup-password2").value;
      const hint = $("setup-pw-hint");
      if (!pw) { hint.textContent = ""; return; }
      if (pw.length < 8) { hint.textContent = `${8 - pw.length} more character(s) needed.`; return; }
      if (pw2 && pw !== pw2) { hint.textContent = "Passwords do not match yet."; return; }
      hint.textContent = pw2 && pw === pw2 ? "✓ Passwords match." : "✓ Good length.";
    };
    $("setup-password").addEventListener("input", updatePwHint);
    $("setup-password2").addEventListener("input", updatePwHint);

    const loadSetupTotpPreview = async () => {
      $("setup-totp-secret").textContent = "Generating QR...";
      try {
        const prev = await api("/api/setup/totp/preview", { method: "POST" });
        totpLoaded = true;
        $("setup-totp-secret").textContent = prev.secret;
        if (prev.qr_data_uri) $("setup-qr-img").src = prev.qr_data_uri;
      } catch (ex) {
        $("setup-err-2").textContent = ex.message;
        $("setup-err-2").classList.remove("hidden");
      }
    };

    $("setup-totp").addEventListener("change", (e) => {
      $("setup-totp-box").classList.toggle("hidden", !e.target.checked);
      if (e.target.checked && !totpLoaded) loadSetupTotpPreview();
    });

    $("copy-setup-secret").onclick = () => {
      const txt = $("setup-totp-secret").textContent;
      if (navigator.clipboard) navigator.clipboard.writeText(txt).catch(() => {});
      showToast("Copied TOTP secret key.", "ok", 2000);
    };

    $("setup-other-toggle").addEventListener("change", (e) => {
      $("setup-other-note").classList.toggle("hidden", !e.target.checked);
    });

    $("wiz-next-1").onclick = () => {
      const err = $("setup-err-1");
      err.classList.add("hidden");
      const pw = $("setup-password").value;
      const pw2 = $("setup-password2").value;
      if (pw.length < 8) { err.textContent = "Password must be at least 8 characters."; err.classList.remove("hidden"); return; }
      if (pw !== pw2) { err.textContent = "Passwords do not match."; err.classList.remove("hidden"); return; }
      showStep(2);
    };
    $("wiz-back-2").onclick = () => showStep(1);
    if ($("wiz-skip-2")) {
      $("wiz-skip-2").onclick = () => {
        $("setup-totp").checked = false;
        $("setup-totp-box").classList.add("hidden");
        $("setup-err-2").classList.add("hidden");
        showStep(3);
      };
    }
    $("wiz-next-2").onclick = () => {
      const err = $("setup-err-2");
      err.classList.add("hidden");
      if ($("setup-totp").checked) {
        const code = $("setup-totp-code").value.replace(/\s+/g, "");
        if (!/^\d{6}$/.test(code)) {
          err.textContent = "Scan the QR code in Authy / your authenticator app and enter the 6-digit code to verify.";
          err.classList.remove("hidden");
          return;
        }
      }
      showStep(3);
    };
    $("wiz-back-3").onclick = () => showStep(2);
    $("wiz-finish-init").onclick = async () => {
      const err = $("setup-err-3");
      err.classList.add("hidden");
      const btn = $("wiz-finish-init");
      setButtonLoading(btn, true, "Saving & verifying...");
      const chosen = Array.from($("setup-adapters-list").querySelectorAll("input:checked")).map((i) => i.value);
      const otherNote = $("setup-other-toggle").checked ? $("setup-other-note").value.trim() : "";
      try {
        const res = await api("/api/setup/init", {
          method: "POST",
          body: JSON.stringify({
            password: $("setup-password").value,
            enable_totp: $("setup-totp").checked,
            totp_code: $("setup-totp-code").value.trim(),
            adapters: chosen,
            custom_adapter_note: otherNote,
            allowed_tailscale_users: [],
            agent_name: ($("setup-agent-name").value || "").trim(),
            maintainer_name: ($("setup-maintainer-name") ? $("setup-maintainer-name").value : "").trim(),
            maintainer_alias: ($("setup-maintainer-alias") ? $("setup-maintainer-alias").value : "").trim(),
            maintainer_title: ($("setup-maintainer-title") ? $("setup-maintainer-title").value : "").trim(),
            app_workspace: ($("setup-app-workspace") ? $("setup-app-workspace").value : "").trim(),
          }),
        });
        state.csrf = res.csrf_token;
        state.config = res.config;
        showToast("Master password & agents configured!", "ok");
        showStep(4);
      } catch (ex) {
        err.textContent = ex.message;
        err.classList.remove("hidden");
        if (ex.message.toLowerCase().includes("6-digit") || ex.message.toLowerCase().includes("authenticator")) {
          $("setup-err-2").textContent = ex.message;
          $("setup-err-2").classList.remove("hidden");
          showStep(2);
        }
      } finally {
        setButtonLoading(btn, false);
      }
    };
    const finishWizardToApp = async () => {
      stopSystemPoll();
      $("setup-view").classList.add("hidden");
      await enterApp();
    };
    if ($("wiz-back-4")) $("wiz-back-4").onclick = () => showStep(3);
    if ($("wiz-skip-4")) $("wiz-skip-4").onclick = () => showStep(5);
    if ($("wiz-next-4")) $("wiz-next-4").onclick = () => showStep(5);
    if ($("wiz-back-5")) $("wiz-back-5").onclick = () => showStep(4);
    if ($("wiz-skip-5")) $("wiz-skip-5").onclick = finishWizardToApp;
    $("wiz-enter-app").onclick = finishWizardToApp;

    if ($("wiz-install-local-voice")) {
      $("wiz-install-local-voice").onclick = async () => {
        const btn = $("wiz-install-local-voice");
        setButtonLoading(btn, true, "Installing LiveKit + Whisper…");
        try {
          const res = await api("/api/livekit/install", { method: "POST", body: JSON.stringify({ engine: "local" }) });
          if (res.ok) showToast("Local voice components installed!", "ok");
          else showToast((res.errors || []).join("; ") || "Install incomplete", "err", 8000);
        } catch (ex) {
          showToast(ex.message || "Local voice install failed", "err", 7000);
        } finally {
          setButtonLoading(btn, false);
          await loadWizardVoiceStatus();
        }
      };
    }
    if ($("wiz-install-voice-clone")) {
      $("wiz-install-voice-clone").onclick = async () => {
        const btn = $("wiz-install-voice-clone");
        setButtonLoading(btn, true, "Installing voice cloning (1–3 min)…");
        try {
          const res = await api("/api/livekit/install", { method: "POST", body: JSON.stringify({ components: ["custom_voice"] }) });
          if (res.ok) showToast("Local voice cloning installed! Upload a voice sample in the Voice tab.", "ok");
          else showToast((res.errors || []).join("; ") || "Voice cloning install failed", "err", 9000);
        } catch (ex) {
          showToast(ex.message || "Voice cloning install failed", "err", 7000);
        } finally {
          setButtonLoading(btn, false);
          await loadWizardVoiceStatus();
        }
      };
    }
    if ($("wiz-save-voice-keys")) {
      $("wiz-save-voice-keys").onclick = async () => {
        const btn = $("wiz-save-voice-keys");
        const stEl = $("wiz-keys-status");
        const payload = {};
        const add = (id, key) => { const v = ($(id) && $(id).value || "").trim(); if (v) payload[key] = v; };
        add("wiz-gemini-key", "google_api_key");
        add("wiz-eleven-key", "eleven_api_key");
        add("wiz-eleven-voice", "voice_id");
        add("wiz-lk-url", "livekit_url");
        add("wiz-lk-key", "api_key");
        add("wiz-lk-secret", "api_secret");
        if (!Object.keys(payload).length) { showToast("Enter at least one key to save, or click Skip.", "err"); return; }
        setButtonLoading(btn, true, "Saving…");
        try {
          await api("/api/livekit/credentials", { method: "POST", body: JSON.stringify(payload) });
          showToast("Voice & Cloud keys saved (mode 0600)!", "ok");
          if (stEl) stEl.textContent = "✓ Saved";
          ["wiz-gemini-key", "wiz-eleven-key", "wiz-lk-key", "wiz-lk-secret"].forEach((id) => { if ($(id)) $(id).value = ""; });
          await loadWizardVoiceStatus();
        } catch (ex) {
          showToast(ex.message || "Failed to save keys", "err");
        } finally {
          setButtonLoading(btn, false);
        }
      };
    }
    if ($("setup-import-btn")) {
      $("setup-import-btn").onclick = async () => {
        const inp = $("setup-import-file");
        const out = $("setup-import-result");
        const file = inp && inp.files && inp.files[0];
        if (!file) { showToast("Choose a .tar.gz KB backup file first.", "err"); return; }
        const btn = $("setup-import-btn");
        setButtonLoading(btn, true, "Importing...");
        out.innerHTML = "";
        try {
          const resp = await fetch("/api/setup/import", {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/gzip" },
            body: await file.arrayBuffer(),
          });
          const res = await resp.json();
          if (!resp.ok) throw new Error(res.detail || `Import failed (${resp.status})`);
          if (res.csrf_token) state.csrf = res.csrf_token;
          if (res.config) state.config = res.config;
          showToast(`Imported ${res.restored_config_files} config & ${res.restored_kb_files} KB files!`, "ok");
          renderImportSummary(out, res, true);
        } catch (ex) {
          out.innerHTML = `<div class="alert err">${escapeHtml(ex.message)}</div>`;
        } finally {
          setButtonLoading(btn, false);
        }
      };
    }
    showStep(1);
  }

  function renderImportSummary(container, res, isSetup) {
    const missing = res.missing_adapters || [];
    const auths = res.auth_checklist || [];
    let html = `<div class="alert ok">Restored <strong>${res.restored_config_files}</strong> config files and <strong>${res.restored_kb_files}</strong> KB files.</div>`;
    if (missing.length) {
      html += `<div class="small" style="margin-top:8px"><strong>Tools to install on this host:</strong></div><div style="display:grid;gap:6px;margin-top:4px">`;
      for (const a of missing) {
        html += `<div class="check-row" style="align-items:center;justify-content:space-between">
          <span><strong>${escapeHtml(a.display_name || a.id)}</strong>${a.recommended ? ` <span class="pill rec">recommended</span>` : ""}${a.install_cmd ? ` <code class="small muted">${escapeHtml(a.install_cmd)}</code>` : ""}</span>
          ${a.installable ? `<button type="button" class="btn primary xs imp-install-btn" data-aid="${escapeHtml(a.id)}">Install</button>` : `<span class="muted small">${escapeHtml(a.install_hint || "Manual install")}</span>`}
        </div>`;
      }
      html += `</div>`;
    }
    if (auths.length) {
      html += `<div class="small" style="margin-top:8px"><strong>CLI OAuth / API-key sign-in (if not carried over):</strong></div><ul class="small muted" style="margin:4px 0 0 18px;padding:0">`;
      for (const a of auths) {
        html += `<li><strong>${escapeHtml(a.id)}</strong>: ${escapeHtml(a.note)} ${a.url ? `<a href="${escapeHtml(a.url)}" target="_blank" rel="noopener">Open portal ↗</a>` : ""}</li>`;
      }
      html += `</ul>`;
    }
    if (isSetup) {
      html += `<div style="margin-top:12px"><button type="button" class="btn primary imp-open-app">Open KB// Harness →</button></div>`;
    }
    container.innerHTML = html;
    container.querySelectorAll(".imp-install-btn").forEach((b) => {
      b.onclick = async () => {
        const aid = b.dataset.aid;
        b.disabled = true;
        b.textContent = "Installing…";
        try {
          const r = await api("/api/adapters/install", { method: "POST", body: JSON.stringify({ adapter_id: aid }) });
          if (r.ok && r.available) {
            b.textContent = "Installed ✓";
            showToast(`${aid} installed!`, "ok");
          } else {
            showToast(r.error || `Could not install ${aid}`, "err", 7000);
            b.disabled = false;
            b.textContent = "Install";
          }
        } catch (ex) {
          showToast(ex.message, "err", 7000);
          b.disabled = false;
          b.textContent = "Install";
        }
      };
    });
    const openBtn = container.querySelector(".imp-open-app");
    if (openBtn) {
      openBtn.onclick = async () => {
        stopSystemPoll();
        $("setup-view").classList.add("hidden");
        await enterApp();
      };
    }
  }

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("login-error");
    err.classList.add("hidden");
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          password: $("login-password").value,
          totp_code: $("login-totp").value.trim(),
        }),
      });
      state.csrf = res.csrf_token;
      $("login-view").classList.add("hidden");
      await enterApp();
    } catch (ex) {
      err.textContent = ex.message;
      err.classList.remove("hidden");
    }
  });

  // ------------------------------------------------------------------ Main App

  async function enterApp() {
    state.signedIn = true;
    document.dispatchEvent(new CustomEvent("kb:signed-in"));
    $("app-shell").classList.remove("hidden");
    wireNavigation();
    wireChatControls();
    if (window.KBComplete) window.KBComplete.init(window.KBApp);
    wireModelSheet();
    wireKbControls();
    wireTerminalControls();
    if ($("restart-server-btn")) {
      $("restart-server-btn").onclick = () => triggerServerRestart($("restart-server-btn"));
    }
    wireHealthAndGit();
    wireSettings();
    if (window.KBTheme) {
      window.KBTheme.onChange(() => {
        if (state.sessions && state.sessions.length) renderSessionList();
        renderAppearanceState();
      });
    }
    await refreshBootstrap();
    startLiveUsage();
    if (state.openSeq > 0) {
      // The user already tapped a chat or "+ New" while the page loaded: don't yank them away.
    } else if (state.sessions.length > 0) {
      await openSession(state.sessions[0].id);
    } else {
      await createNewSession();
    }
    loadKbTree();
    loadTasks();
  }

  async function refreshBootstrap() {
    const data = await api("/api/bootstrap");
    state.config = data.config;
    state.adapters = data.adapters || [];
    state.quotas = data.quotas || {};
    state.recommended = data.recommended || null;
    state.catalog = data.catalog || [];
    state.presets = data.presets || [];
    populateWorkspaceSelects();
    state.sessions = data.sessions || [];
    state.themes = data.themes || state.themes || [];
    state.appearance = data.appearance || state.appearance || { dynamic_themes: true, custom_color: "" };
    if (window.KBTheme) {
      window.KBTheme.init({ themes: state.themes, appearance: state.appearance });
      const curSess = state.sessions.find((s) => s.id === state.currentSessionId);
      if (curSess) window.KBTheme.setSessionTheme(curSess.theme || "core");
    }
    state.resumeQueue = data.resume_queue || [];
    state.git = data.git;
    state.health = data.health;

    renderWorkspaceSelect();
    renderAdapterSelect();
    renderPresets();
    renderQuotaViews();
    renderSessionList();
    renderGitStatus(data.git, data.concurrency);
    renderHealthReport(data.health);
    applyPersonaUI();
    renderSettingsPanel();
    updateComposerPills();
    // Voice needs a session to load its info; wake phrases come from the persona just loaded.
    if (window.HermesVoice && window.HermesVoice.refresh) window.HermesVoice.refresh();
    // The server answered before its usage probes finished: fetch the live numbers now.
    if (data.quotas_pending) setTimeout(() => refreshQuotasOnly(false).catch(() => {}), 0);
  }

  // Live usage: refresh quotas every 30 s while the page is visible, and on coming back to it,
  // without re-rendering under an open dropdown. /api/quota serves cached probes (45 s TTL).
  function startLiveUsage() {
    if (state.liveUsageTimer) return;
    let last = Date.now();
    const tick = (minAgeMs) => {
      if (document.hidden || Date.now() - last < minAgeMs) return;
      const a = document.activeElement;
      if (a && a.tagName === "SELECT") return;
      last = Date.now();
      refreshQuotasOnly(false).catch(() => {});
    };
    state.liveUsageTimer = setInterval(() => tick(25000), 30000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) tick(10000); });
  }

  async function refreshQuotasOnly(force = true) {
    const res = await api(`/api/quota?force=${force ? "true" : "false"}`);
    if (res.adapters) state.adapters = res.adapters;
    state.quotas = res.quotas || {};
    state.recommended = res.recommended || null;
    state.catalog = res.catalog || [];
    state.presets = res.presets || [];
    const curAdapter = $("ctrl-adapter").value;
    const curModel = $("ctrl-model").value;
    renderAdapterSelect();
    if (curAdapter) setAdapterSelectValue(curAdapter);
    populateModelSelect($("ctrl-adapter").value, curModel);
    renderPresets();
    renderQuotaViews();
    updateComposerPills();
    return res;
  }

  function agentDisplayName() {
    return (state.config && state.config.persona && state.config.persona.name) || "";
  }

  function applyPersonaUI() {
    const name = agentDisplayName();
    const input = $("chat-input");
    if (input) {
      input.placeholder = name ? `Message ${name}...` : "Message your agent...";
    }
    const brand = document.querySelector(".topbar .brand");
    if (brand) {
      brand.innerHTML = name
        ? `KB<span class="slash">//</span> ${escapeHtml(name.toUpperCase())}`
        : `KB<span class="slash">//</span> HARNESS`;
    }
    const vpTag = document.querySelector(".vp-tag");
    if (vpTag) {
      vpTag.innerHTML = `KB<b>//</b>${escapeHtml(name || "Assistant")}`;
    }
  }

  function setDrawerOpen(open) {
    $("session-drawer").classList.toggle("open", open);
    $("drawer-backdrop").classList.toggle("hidden", !open);
  }

  function setModelSheetOpen(open) {
    setComposerMenuOpen(false);
    $("model-sheet").classList.toggle("hidden", !open);
    $("model-sheet-backdrop").classList.toggle("hidden", !open);
    if (open) {
      renderQuotaViews();
      $("close-sheet-btn").focus();
    }
  }

  // Views live in the dock (dock.js). Programmatic jumps open beside the current pane;
  // nav clicks replace the focused pane unless Shift/Ctrl/Cmd is held.
  function switchTab(name, opts = { split: true }) {
    setDrawerOpen(false);
    if (window.KBDock && window.KBDock.ready) {
      window.KBDock.show(name, opts);
      return;
    }
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `tab-${name}`));
  }

  let settingsPolling = false;
  function onDockLayout(info) {
    const visible = info.visible || [];
    document.querySelectorAll(".tab[data-tab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === info.focused);
      b.classList.toggle("shown", visible.includes(b.dataset.tab));
    });
    const showSettings = visible.includes("settings");
    if (showSettings && window.HermesVoice && window.HermesVoice.refresh) window.HermesVoice.refresh();
    if (showSettings && !settingsPolling) {
      settingsPolling = true;
      startSystemPoll("settings-system-cards");
      renderQuotaViews();
      refreshResumeQueue().catch(() => {});
      refreshBilling();
    } else if (!showSettings && settingsPolling) {
      settingsPolling = false;
      stopSystemPoll();
    }
    const termShown = visible.includes("terminal");
    state.terminalOpen = termShown;
    const tbtn = $("topbar-terminal-btn");
    if (tbtn) tbtn.classList.toggle("active", termShown);
    if (termShown) {
      const term = ensureTerminal();
      const wsId = ($("terminal-ws-select") && $("terminal-ws-select").value) || state.filesWorkspaceId || "kb";
      if (term && !term.connected) term.connect(wsId);
      else if (term) requestAnimationFrame(() => term.resize());
    }
  }

  function renderLayoutMenu() {
    const menu = $("layout-menu");
    if (!menu || !window.KBDock) return;
    const { builtin, custom } = window.KBDock.presets();
    const item = (attr, label, extra = "") =>
      `<button type="button" role="menuitem" class="layout-item" ${attr}>${escapeHtml(label)}${extra}</button>`;
    menu.innerHTML = `
      <div class="layout-sec">Presets</div>
      ${builtin.map((n) => item(`data-preset="${escapeHtml(n)}"`, n)).join("")}
      ${custom.length ? `<div class="layout-sec">Saved</div>` : ""}
      ${custom.map((n) => `<div class="layout-row">${item(`data-preset="${escapeHtml(n)}"`, n)}<button type="button" class="layout-del" data-del="${escapeHtml(n)}" aria-label="Delete ${escapeHtml(n)}">✕</button></div>`).join("")}
      <div class="layout-sec">This layout</div>
      ${item('data-act="split"', "Split focused pane")}
      ${item('data-act="save"', "Save as preset…")}
      ${item('data-act="reset"', "Reset to Chat only")}
      <div class="layout-hint desktop-only">Drag a pane's header to move it · drag the gaps to resize · double-click a gap to even it · Alt+1…8 open views</div>
      <div class="layout-hint mobile-only">Use ⊟ in a pane to stack a second view · drag the bar between them to resize · ⇅ swaps</div>`;
  }

  function setLayoutMenuOpen(open) {
    const menu = $("layout-menu");
    const btn = $("layout-btn");
    if (!menu || !btn) return;
    if (open) renderLayoutMenu();
    menu.classList.toggle("hidden", !open);
    btn.setAttribute("aria-expanded", String(open));
  }

  function wireLayoutMenu() {
    const btn = $("layout-btn");
    const menu = $("layout-menu");
    if (!btn || !menu) return;
    btn.onclick = (e) => { e.stopPropagation(); setLayoutMenuOpen(menu.classList.contains("hidden")); };
    menu.addEventListener("click", (e) => {
      e.stopPropagation();
      const t = e.target.closest("button");
      if (!t) return;
      if (t.dataset.del) {
        window.KBDock.deleteCustom(t.dataset.del);
        renderLayoutMenu();
        return;
      }
      if (t.dataset.preset) window.KBDock.applyPreset(t.dataset.preset);
      else if (t.dataset.act === "split") {
        const vs = Object.keys(window.KBDock.VIEWS).filter((v) => !window.KBDock.isVisible(v));
        const next = ["terminal", "kb", "chat"].find((v) => vs.includes(v)) || vs[0];
        if (next) window.KBDock.show(next, { split: true });
        else showToast("Every view is already open.", "info", 2500);
      } else if (t.dataset.act === "save") {
        const name = prompt("Name this layout:");
        if (name) { window.KBDock.saveCustom(name); showToast(`Saved layout “${name}”.`, "info", 2500); }
      } else if (t.dataset.act === "reset") window.KBDock.reset();
      setLayoutMenuOpen(false);
    });
    document.addEventListener("click", () => setLayoutMenuOpen(false));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") setLayoutMenuOpen(false); });
  }

  function wireNavigation() {
    if (window.KBDock && !window.KBDock.ready) {
      window.KBDock.init($("main-area"));
      window.KBDock.onChange(onDockLayout);
      onDockLayout({ visible: Object.keys(window.KBDock.VIEWS).filter((v) => window.KBDock.isVisible(v)), focused: window.KBDock.focused() });
      window.addEventListener("dock:action", (e) => {
        if (e.detail && e.detail.action === "sessions") setDrawerOpen(!$("session-drawer").classList.contains("open"));
      });
    }
    document.querySelectorAll(".tab[data-tab]").forEach((b) => {
      b.title = b.title || "Click: show here · Shift-click: open beside";
      b.onclick = (e) => switchTab(b.dataset.tab, { split: e.shiftKey || e.metaKey || e.ctrlKey });
    });
    wireLayoutMenu();
    $("drawer-toggle").onclick = () => setDrawerOpen(!$("session-drawer").classList.contains("open"));
    $("drawer-backdrop").onclick = () => setDrawerOpen(false);
    $("kb-back-btn").onclick = () => $("kb-split").classList.remove("reading");
    const doLogout = async () => {
      await api("/api/auth/logout", { method: "POST" });
      location.reload();
    };
    $("logout-btn").onclick = doLogout;
    if ($("mobile-logout-btn")) $("mobile-logout-btn").onclick = doLogout;
    if ($("mobile-new-chat-btn")) $("mobile-new-chat-btn").onclick = () => createNewSession();
  }

  // ------------------------------------------------------------------ Quota & Model Sheet

  function getModelQuota(adapterId, modelId) {
    const q = state.quotas[adapterId];
    if (!q) return null;
    if (q.model_quota && q.model_quota[modelId]) return q.model_quota[modelId];
    return null;
  }

  // What is left, as shown beside a model's name. A provider with time windows shows each one, always
  // in the same order: `remaining` is the lower of them, so on its own it jumps from one window to
  // the other. "" when nothing is reported (pay-as-you-go, free models).
  function usageLeft(mq) {
    if (!mq) return "";
    const pct = (v) => `${Math.round(v * 100)}%`;
    const wins = [["5h", mq.five_hour], ["wk", mq.weekly]].filter((w) => typeof w[1] === "number");
    if (wins.length) return wins.map(([name, v]) => `${name} ${pct(v)}`).join(" · ");
    return typeof mq.remaining === "number" ? pct(mq.remaining) : "";
  }

  function shortModelLabel(adapterId, modelId) {
    const ad = state.adapters.find((a) => a.id === adapterId);
    const m = ad && (ad.models || []).find((x) => x.id === modelId);
    let lbl = (m && (m.short_label || m.label)) || modelId || (ad && ad.display_name) || adapterId || "Auto";
    lbl = lbl.replace(/^[a-z0-9._-]+\//i, "").replace(/\s*\(default\)/i, "");
    lbl = lbl.replace(/^Claude\s+/i, "");
    lbl = lbl.replace(/\s*\((Low|Medium|High|XHigh|Max)\)\s*$/i, " $1");
    return lbl;
  }

  function modelPoolTag(adapterId, modelId) {
    const aid = String(adapterId || "").toLowerCase();
    const mid = String(modelId || "");
    if (aid === "agy" && /gemini|orchestrator/i.test(mid)) return "Antigravity";
    if (aid === "pi-durable" || aid === "pi") {
      if (mid.startsWith("antigravity/")) return "Antigravity";
      if (mid.startsWith("gemini-app/")) return "Gemini App";
      if (mid.startsWith("google/")) return "API key";
      if (mid.startsWith("github-copilot/")) return "Copilot";
    }
    return "";
  }

  function adapterDisplayLabel(adapterId) {
    const ad = state.adapters.find((a) => a.id === adapterId);
    return (ad && ad.display_name) || adapterId || "";
  }

  function renderQuotaBoardInto(containerId) {
    const box = $(containerId);
    if (!box) return;
    const enabled = (state.config && state.config.adapters && state.config.adapters.enabled) || [];
    const list = state.adapters.filter((a) => a.available && (!enabled.length || enabled.includes(a.id)));
    if (!list.length) {
      box.innerHTML = `<div class="muted small">No available adapters detected.</div>`;
      return;
    }

    box.innerHTML = list.map((ad) => {
      const q = state.quotas[ad.id] || {};
      const buckets = q.buckets || [];
      const planBadge = q.plan ? `<span class="pill">${escapeHtml(q.plan)}</span>` : "";
      const rows = buckets.length ? buckets.map((b) => {
        const hasPct = typeof b.remaining === "number";
        const pctLeft = hasPct ? Math.round(b.remaining * 100) : null;
        const pctUsed = hasPct ? Math.round((1 - b.remaining) * 100) : null;
        const st = b.status || "unknown";
        const resetLbl = b.reset_when ? ` · resets ${b.reset_when}` : (b.reset_eta ? ` · resets ${b.reset_eta}` : "");
        let valText = "";
        if (hasPct) {
          if (pctLeft <= 0) {
            valText = `100% used (0% left)${resetLbl}`;
          } else {
            valText = `${pctLeft}% left (${pctUsed}% used)${resetLbl}`;
          }
        } else if (st === "free") {
          valText = "Free · no usage cap";
        } else if (st === "metered") {
          valText = "Pay-per-token API";
        } else if (st === "free-tier") {
          valText = "Free-tier API key · small daily limits · not auto-picked";
        } else if (st === "key-unknown") {
          valText = "API key · free or paid? Set it in Settings";
        } else if (st === "unauthenticated") {
          valText = "Not signed in";
        } else if (st === "exhausted") {
          valText = `Rate limited${resetLbl}`;
        } else {
          valText = "Usage not reported by CLI";
        }
        const barWidth = hasPct ? Math.max(0, Math.min(100, pctLeft)) : (st === "metered" || st === "free" ? 100 : st === "exhausted" || st === "unauthenticated" ? 0 : 35);
        return `
          <div class="quota-bucket">
            <div class="quota-bucket-row">
              <span class="quota-bucket-lbl">${escapeHtml(b.label || b.group || b.id)}</span>
              <span class="quota-bucket-val ${escapeHtml(st)}">${escapeHtml(valText)}</span>
            </div>
            <div class="quota-bar"><div class="quota-bar-fill ${escapeHtml(st)}" style="width:${barWidth}%"></div></div>
          </div>`;
      }).join("") : `<div class="muted small">Usage not reported (tracked on rate limit)</div>`;

      return `
        <div class="quota-adapter-card">
          <div class="quota-adapter-head">
            <span class="quota-adapter-name">${escapeHtml(ad.display_name)}</span>
            ${planBadge}
          </div>
          ${rows}
        </div>`;
    }).join("");
  }

  function catalogFamilyHtml(fam, curAid, curMid) {
    const opts = (fam.options || []).slice().sort((a, b) => (b.score || 0) - (a.score || 0));
    if (!opts.length) return "";
    const curOpt = opts.find((o) => o.adapter === curAid && o.model === curMid);
    const bestFor = {};
    for (const o of opts) {
      const e = o.effort || "default";
      if (!bestFor[e] || (o.score || 0) > (bestFor[e].score || 0)) bestFor[e] = o;
    }
    const order = ["low", "medium", "high", "xhigh", "max", "default"];
    const listed = Array.isArray(fam.efforts) && fam.efforts.length ? fam.efforts : Object.keys(bestFor);
    const efforts = listed.slice().sort((a, b) => {
      const ia = order.indexOf(a), ib = order.indexOf(b);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
    });
    const active = !!curOpt;
    const st = active ? (curOpt.status || "unknown") : (fam.status || "unknown");
    const billing = fam.billing || (opts.find((o) => o.billing) || {}).billing || "";
    const chosen = curOpt || bestFor[efforts[0]] || opts[0];
    const harnesses = fam.harnesses || [];
    const pillAid = chosen.adapter || (fam.best && fam.best.adapter) || "";
    const pillText = fam.pill_label || chosen.pill_label || pillAid;
    const poolTitle = fam.pool_label || chosen.pool_label || pillText;
    const chips = efforts.map((e) => {
      const o = bestFor[e];
      if (!o) return "";
      const label = e === "default" ? "Use" : (o.effort_label || e);
      const isCur = !!curOpt && (curOpt.effort || "default") === e;
      const ost = o.status || "unknown";
      const via = o.pill_label || o.harness || o.adapter;
      const title = `${fam.label}${e === "default" ? "" : " · " + label} via ${via}: ${o.usage_text || ost}`;
      return `<button type="button" class="effort-chip st-${escapeHtml(ost)}${isCur ? " active" : ""}" data-adapter="${escapeHtml(o.adapter)}" data-model="${escapeHtml(o.model)}" data-effort="${escapeHtml(e)}" title="${escapeHtml(title)}" aria-label="${escapeHtml(title)}" aria-pressed="${isCur ? "true" : "false"}">${escapeHtml(label)}</button>`;
    }).join("");
    return `
      <div class="catalog-card${active ? " active" : ""}">
        <div class="catalog-head">
          <div class="catalog-title-row">
            <span class="q-dot ${escapeHtml(st)}"></span>
            <span class="catalog-name">${escapeHtml(fam.label)}</span>
            ${billing === "usage_credits" ? `<span class="catalog-badge">usage credits</span>` : ""}
            ${chosen.asks_first ? `<span class="catalog-badge" title="The provider may train on what it is sent. You approve it before a chat starts.">may train · asks first</span>` : ""}
          </div>
          <div class="catalog-meta">
            <span class="catalog-harness-pill" title="${escapeHtml(poolTitle)}">${escapeHtml(pillText)}</span>
            <span class="catalog-tier">${escapeHtml(fam.tier || "")}</span>
          </div>
        </div>
        <div class="catalog-sub" title="${escapeHtml(chosen.usage_text || "")}">${escapeHtml(chosen.usage_text || "")}${harnesses.length > 1 ? ` · via ${escapeHtml(harnesses.join(" · "))}` : ""}</div>
        <div class="effort-row" role="group" aria-label="${escapeHtml(fam.label)} effort">${chips}</div>
      </div>`;
  }

  function renderModelCatalog() {
    const box = $("model-catalog-grid");
    if (!box) return;
    const olderBox = $("model-catalog-older");
    const cat = state.catalog || [];
    if (!cat.length) {
      box.innerHTML = `<div class="muted small">Loading model catalog...</div>`;
      if (olderBox) olderBox.innerHTML = "";
      return;
    }
    const curAid = $("ctrl-adapter").value;
    const curMid = $("ctrl-model").value;
    const searchEl = $("model-catalog-search");
    const query = ((searchEl && searchEl.value) || "").trim();
    const tokens = query.toLowerCase().split(/\s+/).filter(Boolean);
    const matches = (f) => {
      if (!tokens.length) return true;
      const hay = [
        f.label, f.family, f.tier, f.vendor, f.status, f.billing,
        f.adapter, f.harness, f.provider, f.pool_label, f.pill_label,
        ...(f.harnesses || []),
        ...(f.options || []).flatMap((o) => [
          o.adapter, o.harness, o.provider, o.pool_label, o.pill_label,
          o.model, o.label, o.effort, o.effort_label, o.usage_text, o.billing, o.section,
        ]),
      ].filter(Boolean).join(" ").toLowerCase();
      return tokens.every((t) => hay.includes(t));
    };
    const main = cat.filter((f) => (f.section || "main") !== "overflow").filter(matches);
    const older = cat.filter((f) => f.section === "overflow").filter(matches);
    if (!main.length && !older.length) {
      box.innerHTML = `<div class="muted small">No models match "${escapeHtml(query)}".</div>`;
    } else {
      box.innerHTML = main.length
        ? main.map((f) => catalogFamilyHtml(f, curAid, curMid)).join("")
        : `<div class="muted small">No main models reported.</div>`;
    }
    if (olderBox) {
      olderBox.innerHTML = older.map((f) => catalogFamilyHtml(f, curAid, curMid)).join("");
      const det = $("older-models-details");
      const sum = $("older-models-summary");
      if (det) {
        det.classList.toggle("hidden", !older.length);
        if (tokens.length && older.length) det.open = true;
      }
      if (sum) sum.textContent = `OLDER & EXTRA MODELS (${older.length})`;
    }
    [box, olderBox].filter(Boolean).forEach((grid) => {
      grid.querySelectorAll(".effort-chip[data-adapter]").forEach((btn) => {
        btn.onclick = async () => {
          const aid = btn.dataset.adapter;
          const mid = btn.dataset.model;
          if (!aid) return;
          setAdapterSelectValue(aid);
          populateModelSelect(aid, mid);
          updateComposerPills();
          await syncCurrentSessionSettings();
          renderModelCatalog();
          showToast(`Switched to ${shortModelLabel(aid, mid)} via ${adapterDisplayLabel(aid)}`, "ok", 2200);
          setModelSheetOpen(false);
        };
      });
    });
  }

  function renderQuotaViews() {
    const rec = state.recommended;
    if (rec) {
      const label = rec.family_label
        ? `${rec.family_label}${rec.effort_label && rec.effort_label !== "Default" ? ` (${rec.effort_label})` : ""}`
        : (rec.label || rec.model);
      const harness = rec.pill_label || rec.harness || rec.adapter_name || rec.adapter;
      const usage = rec.usage_text ? ` · ${rec.usage_text}` : "";
      $("auto-rec-title").textContent = `${label} via ${harness}${usage}`;
      $("auto-rec-reason").textContent = rec.reason || "";
    }
    // These refresh every 30 seconds, perhaps while someone reads them.
    const keep = (id, draw) => $(id) && window.KBReading.keep($(id), draw);
    keep("model-catalog-grid", renderModelCatalog);
    for (const id of ["quota-windows-grid", "settings-quota-summary"]) keep(id, () => renderQuotaBoardInto(id));
  }

  function updateComposerPills() {
    const aid = $("ctrl-adapter").value || (state.recommended && state.recommended.adapter) || "agy";
    const mid = $("ctrl-model").value || "";
    const mode = $("ctrl-mode").value || "edit";
    const wsOpt = $("ctrl-workspace").selectedOptions[0];
    const wsLabel = wsOpt ? wsOpt.textContent.replace(/^(KB|WS):\s*/i, "") : "KB";
    const scope = ($("ctrl-scope").value || "").trim();

    const mq = getModelQuota(aid, mid);
    const status = (mq && mq.status) || "ok";
    const isBest = state.recommended && state.recommended.adapter === aid && state.recommended.model === mid;
    const left = status === "busy" ? "busy" : usageLeft(mq);
    const leftTitle = left && status !== "busy" ? ` · ${left.replace("5h", "5-hour window").replace("wk", "week")} left` : (left ? " · provider busy" : "");
    const shortLbl = shortModelLabel(aid, mid);
    const poolTag = modelPoolTag(aid, mid);
    const pillName = poolTag ? `${shortLbl} · ${poolTag}` : shortLbl;
    const viaLabel = poolTag ? `${aid} (${poolTag})` : aid;
    // Two parts: when space is short the name is cut, never the numbers.
    const label = `<span class="pill-name">${escapeHtml(`${isBest ? "⚡ " : ""}${pillName}`)}</span>`
      + (left ? `<span class="pill-usage"> · ${escapeHtml(left)}</span>` : "");

    $("composer-model-label").innerHTML = label;
    $("composer-model-btn").title = `${isBest ? "Best available · " : ""}${shortLbl} via ${viaLabel}${leftTitle}. Tap for models, effort & usage.`;
    $("composer-q-dot").className = `q-dot ${status}`;

    $("topbar-quota-label").innerHTML = label;
    $("topbar-quota-btn").title = `Usage & models: ${shortLbl} via ${viaLabel}${leftTitle}`;
    $("topbar-quota-dot").className = `q-dot ${status}`;

    const modeBtn = $("composer-mode-btn");
    modeBtn.className = `ctx-pill composer-secondary mode-${mode}`;
    $("composer-mode-label").textContent = mode.charAt(0).toUpperCase() + mode.slice(1);

    $("composer-ws-label").textContent = scope ? `${wsLabel} (${scope.split(",")[0]})` : wsLabel;

    const actionsBtn = $("composer-actions-btn");
    if (actionsBtn) actionsBtn.className = `ctx-pill composer-actions-btn mobile-only mode-${mode}`;
    refreshComposerMenu();
  }

  function composerMenuOpen() {
    return !!$("composer-actions-menu") && !$("composer-actions-menu").classList.contains("hidden");
  }

  function refreshComposerMenu() {
    const menu = $("composer-actions-menu");
    if (!menu) return;
    const wsSel = $("menu-workspace");
    if (wsSel) {
      const cur = $("ctrl-workspace").value || wsSel.value;
      wsSel.innerHTML = "";
      for (const w of (state.config && state.config.workspaces) || []) {
        const opt = document.createElement("option");
        opt.value = w.id;
        opt.textContent = w.is_kb ? `KB: ${w.name}` : `WS: ${w.name}`;
        wsSel.appendChild(opt);
      }
      if (cur) wsSel.value = cur;
    }
    const curMode = $("ctrl-mode").value || "edit";
    menu.querySelectorAll(".composer-menu-chip").forEach((b) => {
      const on = b.dataset.menuMode === curMode;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    });
  }

  function setComposerMenuOpen(open) {
    const menu = $("composer-actions-menu");
    if (!menu) return;
    if (open) refreshComposerMenu();
    menu.classList.toggle("hidden", !open);
    const btn = $("composer-actions-btn");
    if (btn) btn.setAttribute("aria-expanded", String(open));
  }

  function wireModelSheet() {
    $("composer-model-btn").onclick = () => setModelSheetOpen(true);
    $("composer-ws-btn").onclick = () => setModelSheetOpen(true);
    $("topbar-quota-btn").onclick = () => setModelSheetOpen(true);
    $("close-sheet-btn").onclick = () => setModelSheetOpen(false);
    $("model-sheet-backdrop").onclick = () => setModelSheetOpen(false);
    const catSearch = $("model-catalog-search");
    if (catSearch) catSearch.addEventListener("input", renderModelCatalog);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && composerMenuOpen()) {
        setComposerMenuOpen(false);
        return;
      }
      if (e.key === "Escape" && !$("model-sheet").classList.contains("hidden")) {
        setModelSheetOpen(false);
      }
    });

    const actionsBtn = $("composer-actions-btn");
    const menu = $("composer-actions-menu");
    if (actionsBtn && menu) {
      actionsBtn.onclick = (e) => {
        e.stopPropagation();
        setComposerMenuOpen(!composerMenuOpen());
      };
      menu.addEventListener("click", (e) => {
        const modeChip = e.target.closest("[data-menu-mode]");
        if (!modeChip) return;
        $("ctrl-mode").value = modeChip.dataset.menuMode;
        updateComposerPills();
        syncCurrentSessionSettings().catch((ex) => showToast(ex.message, "err"));
      });
      $("menu-workspace").onchange = async (e) => {
        $("ctrl-workspace").value = e.target.value;
        updateComposerPills();
        try { await syncCurrentSessionSettings(); } catch (ex) { showToast(ex.message, "err"); }
      };
      $("menu-diff-btn").onclick = () => {
        setComposerMenuOpen(false);
        openDiffModal();
      };
      $("menu-all-controls-btn").onclick = () => setModelSheetOpen(true);
      document.addEventListener("click", (e) => {
        if (!composerMenuOpen()) return;
        if (e.target.closest("#composer-actions-menu") || e.target.closest("#composer-actions-btn")) return;
        setComposerMenuOpen(false);
      });
    }

    $("composer-mode-btn").onclick = async () => {
      const order = ["edit", "plan", "auto"];
      const cur = $("ctrl-mode").value || "edit";
      const next = order[(order.indexOf(cur) + 1) % order.length];
      $("ctrl-mode").value = next;
      updateComposerPills();
      try {
        await syncCurrentSessionSettings();
        showToast(`Mode switched to ${next.toUpperCase()}`, "info", 1800);
      } catch (ex) {
        showToast(ex.message, "err");
      }
    };

    $("apply-auto-btn").onclick = async () => {
      const btn = $("apply-auto-btn");
      setButtonLoading(btn, true, "Routing...");
      try {
        const res = await refreshQuotasOnly(true);
        const rec = res.recommended || state.recommended;
        if (rec) {
          setAdapterSelectValue(rec.adapter);
          populateModelSelect(rec.adapter, rec.model);
          await syncCurrentSessionSettings();
          showToast(`Switched to ${rec.label} (${rec.adapter})`, "ok", 3000);
          setModelSheetOpen(false);
        }
      } catch (ex) {
        showToast(ex.message, "err");
      } finally {
        setButtonLoading(btn, false);
      }
    };

    const doRefreshQuota = async (btn) => {
      setButtonLoading(btn, true, "Checking...");
      try {
        await refreshQuotasOnly(true);
        showToast("Live usage windows refreshed.", "ok", 2200);
      } catch (ex) {
        showToast(ex.message, "err");
      } finally {
        setButtonLoading(btn, false);
      }
    };
    $("refresh-quota-btn").onclick = () => doRefreshQuota($("refresh-quota-btn"));
    $("settings-refresh-quota-btn").onclick = () => doRefreshQuota($("settings-refresh-quota-btn"));
  }

  // ------------------------------------------------------------------ Chat & Live WebSocket

  function renderWorkspaceSelect() {
    const sel = $("ctrl-workspace");
    sel.innerHTML = "";
    for (const w of state.config.workspaces || []) {
      const opt = document.createElement("option");
      opt.value = w.id;
      opt.textContent = w.is_kb ? `KB: ${w.name}` : `WS: ${w.name}`;
      sel.appendChild(opt);
    }
  }

  function renderAdapterSelect() {
    const sel = $("ctrl-adapter");
    const enabled = (state.config.adapters && state.config.adapters.enabled) || [];
    sel.innerHTML = "";
    for (const a of state.adapters) {
      if (enabled.length && !enabled.includes(a.id)) continue;
      const opt = document.createElement("option");
      opt.value = a.id;
      opt.textContent = a.available ? a.display_name : `${a.display_name} (unavailable)`;
      sel.appendChild(opt);
    }
    populateModelSelect(sel.value);
  }

  // A chat may still name an adapter that is no longer enabled/installed. Keep it selectable
  // (and visibly marked) instead of letting the select silently fall back to the first one.
  function setAdapterSelectValue(adapterId) {
    const sel = $("ctrl-adapter");
    if (!adapterId) return;
    if (![...sel.options].some((o) => o.value === adapterId)) {
      const opt = document.createElement("option");
      opt.value = adapterId;
      opt.textContent = `${adapterId} (unavailable)`;
      sel.appendChild(opt);
    }
    sel.value = adapterId;
  }

  function populateModelSelect(adapterId, selectedModel = "") {
    const sel = $("ctrl-model");
    sel.innerHTML = "";
    const found = state.adapters.find((a) => a.id === adapterId);
    const models = (found && found.models) || [];
    const missing = Boolean(selectedModel) && !models.some((m) => m.id === selectedModel);
    if (missing) {
      const opt = document.createElement("option");
      opt.value = selectedModel;
      opt.textContent = `⚠ ${selectedModel} (no longer available)`;
      sel.appendChild(opt);
    }
    if (!models.length) {
      if (!missing) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "(default model)";
        sel.appendChild(opt);
      }
      return;
    }
    const filterEl = $("ctrl-model-filter");
    const tokens = ((filterEl && filterEl.value) || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
    const matches = (m) => {
      if (!tokens.length) return true;
      const hay = `${m.id || ""} ${m.label || ""} ${m.short_label || ""} ${m.effort || ""}`.toLowerCase();
      return tokens.every((t) => hay.includes(t));
    };
    const shown = models.filter((m) => matches(m) || (selectedModel && m.id === selectedModel));
    for (const m of shown) {
      const opt = document.createElement("option");
      opt.value = m.id;
      const mq = getModelQuota(adapterId, m.id);
      let suffix = "";
      if (mq) {
        if (mq.status === "busy") {
          suffix = ` — provider busy (retry ${mq.reset_eta || "soon"})`;
        } else if (mq.status === "exhausted") {
          suffix = ` — ${usageLeft(mq) || "0%"} (resets ${mq.reset_eta || "soon"})`;
        } else if (usageLeft(mq)) {
          suffix = ` — ${usageLeft(mq)} left`;
        }
      }
      opt.textContent = `${m.label || m.id || "(default)"}${suffix}`;
      sel.appendChild(opt);
    }
    if (!shown.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "(no matching models)";
      sel.appendChild(opt);
      return;
    }
    if (selectedModel) sel.value = selectedModel;
    if (!sel.value && shown.length) sel.value = shown[0].id;
  }

  function renderPresets() {
    const bar = $("preset-bar");
    bar.innerHTML = "";
    for (const p of state.presets) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "preset-chip";
      btn.title = p.description;
      btn.textContent = p.label;
      btn.onclick = async () => {
        setAdapterSelectValue(p.adapter);
        populateModelSelect(p.adapter, p.model);
        await syncCurrentSessionSettings();
        showToast(`Preset: ${p.label} → ${p.model || p.adapter}`, "ok", 2200);
        setModelSheetOpen(false);
      };
      bar.appendChild(btn);
    }
  }

  function renderSessionList() {
    document.dispatchEvent(new CustomEvent("kb:sessions"));  // live.js keeps its chat cycler in sync
    window.KBReading.keep($("session-list"), drawSessionList);
  }

  function drawSessionList() {
    const list = $("session-list");
    list.innerHTML = "";
    const q = state.sessionFilter.trim().toLowerCase();
    const visible = q
      ? state.sessions.filter((s) => `${s.title} ${s.adapter} ${s.model} ${s.workspace_id}`.toLowerCase().includes(q))
      : state.sessions;

    if (!visible.length) {
      list.innerHTML = `<div class="muted small" style="padding:12px">No matching chats.</div>`;
      return;
    }
    for (const s of visible) {
      const row = document.createElement("div");
      row.className = "sess-row";
      row.dataset.key = s.id;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sess-item" + (s.id === state.currentSessionId ? " active" : "");
      btn.dataset.sessionId = s.id;
      const sidTheme = s.theme || "core";
      const themeEntry = window.KBTheme ? window.KBTheme.entry(sidTheme) : null;
      const themeAccent = themeEntry ? themeEntry.accent : (window.KBTheme ? window.KBTheme.defaultAccent() : "#00e5ff");
      const themeLabel = themeEntry ? themeEntry.label : sidTheme;
      const isQuotaPaused = s.status === "paused_quota" || state.resumeQueue.some((r) => r.session_id === s.id && r.status === "waiting");
      const statusTag = isQuotaPaused
        ? ` <span class="sess-badge-quota">⏱ auto-resume</span>`
        : s.status === "waiting_approval" ? ` <span class="sess-badge-quota">needs your answer</span>`
        : (s.status !== "idle" ? ` · ${escapeHtml(s.status)}` : "");
      btn.innerHTML = `
        <div class="sess-title"><span class="sess-theme-dot" aria-hidden="true"></span><span class="sess-title-text">${escapeHtml(s.title)}</span></div>
        <div class="sess-sub"><span>${escapeHtml(adapterDisplayLabel(s.adapter))}${s.model ? "/" + escapeHtml(shortModelLabel(s.adapter, s.model)) : ""}${statusTag}</span><span>${escapeHtml(s.workspace_id)}</span></div>
      `;
      const dot = btn.querySelector(".sess-theme-dot");
      if (dot) {
        dot.style.setProperty("--dot-color", themeAccent);
        dot.title = `Agent color: ${themeLabel}`;
      }
      btn.onclick = () => {
        setDrawerOpen(false);
        openSession(s.id);
      };
      const resetTheme = document.createElement("button");
      resetTheme.type = "button";
      resetTheme.className = "sess-theme-reset" + (sidTheme === "core" ? " hidden" : "");
      resetTheme.textContent = "↺";
      resetTheme.title = "Use default cyan theme";
      resetTheme.setAttribute("aria-label", `Reset ${s.title} to default cyan`);
      resetTheme.onclick = async (e) => {
        e.stopPropagation();
        await resetSessionTheme(s);
      };
      const del = document.createElement("button");
      del.type = "button";
      del.className = "sess-del";
      del.title = "Delete chat";
      del.setAttribute("aria-label", `Delete ${s.title}`);
      del.textContent = "×";
      del.onclick = async (e) => {
        e.stopPropagation();
        if (!confirm(`Delete "${s.title}"?`)) return;
        await api(`/api/sessions/${s.id}`, { method: "DELETE" });
        state.sessions = state.sessions.filter((x) => x.id !== s.id);
        if (state.currentSessionId === s.id) {
          if (state.sessions.length) await openSession(state.sessions[0].id);
          else await createNewSession();
        } else {
          renderSessionList();
        }
        showToast("Chat deleted.", "ok", 2000);
      };
      row.appendChild(btn);
      row.appendChild(resetTheme);
      row.appendChild(del);
      list.appendChild(row);
    }
  }

  async function resetSessionTheme(sess) {
    try {
      const res = await api(`/api/sessions/${sess.id}/theme`, {
        method: "POST",
        body: JSON.stringify({ theme: "core" }),
      });
      const updated = res.session || { theme: "core" };
      const i = state.sessions.findIndex((x) => x.id === sess.id);
      if (i >= 0) state.sessions[i] = Object.assign({}, state.sessions[i], updated);
      if (state.currentSessionId === sess.id && window.KBTheme) window.KBTheme.setSessionTheme("core");
      renderSessionList();
      renderAppearanceState();
      showToast("Chat color reset to default cyan.", "ok", 2000);
    } catch (ex) {
      showToast(ex.message, "err", 4000);
    }
  }

  async function createNewSession(overrides = {}) {
    const autoOn = state.config && state.config.adapters && state.config.adapters.auto_select !== false;
    // Launch defaults (Settings via the "+ New" options): model and start mode for new chats.
    const launch = state.launch || {};
    const launchModel = launch.adapter && launch.adapter !== "auto" ? { adapter: launch.adapter, model: launch.model || "" } : {};
    const body = Object.assign({
      title: "New chat",
      workspace_id: "kb",
      adapter: autoOn ? "auto" : ((state.config.adapters && state.config.adapters.default_adapter) || $("ctrl-adapter").value || "agy"),
      model: autoOn ? "auto" : ($("ctrl-model").value || ""),
      mode: ["plan", "edit", "auto"].includes(launch.mode) ? launch.mode : "edit",
      write_scope: "",
    }, launchModel, overrides);
    // Show an empty chat at once: on phones the chat pane opens on tap, and it used to show the
    // previous chat until the (slow) POST came back. Any older openSession still loading is dropped.
    const navToken = ++state.openSeq;
    state.currentSessionId = null;
    state.chatUsage = {};
    renderChatUsage();
    renderSessionList();
    renderMessages([]);
    const res = await api("/api/sessions", { method: "POST", body: JSON.stringify(body) });
    state.sessions.unshift(res.session);
    if (navToken !== state.openSeq) {  // the user opened another chat meanwhile: keep theirs
      renderSessionList();
      return res.session;
    }
    await openSession(res.session.id);
    if (!isCoarsePointer()) $("chat-input").focus();
    return res.session;
  }

  async function openSession(sid) {
    const token = ++state.openSeq;
    state.currentSessionId = sid;
    renderSessionList();
    const data = await api(`/api/sessions/${sid}`);
    if (token !== state.openSeq) return;  // a newer open/new-chat won while this one loaded
    const s = data.session;
    if (window.KBTheme) window.KBTheme.setSessionTheme(s.theme || "core");
    $("ctrl-workspace").value = s.workspace_id;
    setAdapterSelectValue(s.adapter);
    populateModelSelect(s.adapter, s.model);
    $("ctrl-mode").value = s.mode;
    $("ctrl-scope").value = s.write_scope || "";
    updateComposerPills();

    renderMessages(data.messages || []);
    state.currentAutoResume = data.auto_resume || null;
    renderAutoResumeBanner(state.currentAutoResume);
    state.chatUsage = data.usage || {};
    applyLiveState(data.live);
    renderChatUsage();
    renderQueueTray((data.live && data.live.queue) || []);
    connectSessionWs(sid);
    if (window.KBAgents) window.KBAgents.refresh();
  }

  function formatResumeEta(isoStr) {
    if (!isoStr) return "when quota resets";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return isoStr;
    const diffSec = Math.max(0, Math.round((dt.getTime() - Date.now()) / 1000));
    const localTime = dt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    if (diffSec < 60) return `shortly (${localTime})`;
    const mins = Math.round(diffSec / 60);
    if (mins < 60) return `in ${mins}m (${localTime})`;
    const hrs = Math.floor(mins / 60);
    const remM = mins % 60;
    return `in ${hrs}h ${remM}m (${localTime})`;
  }

  function renderAutoResumeBanner(item) {
    const banner = $("auto-resume-banner");
    if (!banner) return;
    if (!item || item.status !== "waiting") {
      banner.classList.add("hidden");
      return;
    }
    const attempts = Number(item.attempts || 0);
    const maxAtt = Number(item.max_attempts || 4);
    $("auto-resume-title").textContent = `Auto-resume scheduled ${formatResumeEta(item.resume_at)}`;
    $("auto-resume-meta").textContent = `${item.reason || "Quota limit reached"} · attempt ${attempts + 1}/${maxAtt}`;
    banner.classList.remove("hidden");

    const nowBtn = $("auto-resume-now-btn");
    const cancelBtn = $("auto-resume-cancel-btn");
    if (nowBtn) {
      nowBtn.onclick = async () => {
        if (!state.currentSessionId) return;
        setButtonLoading(nowBtn, true, "Resuming...");
        try {
          await api(`/api/sessions/${state.currentSessionId}/resume-now`, { method: "POST" });
          state.currentAutoResume = null;
          renderAutoResumeBanner(null);
          showToast("Resuming chat now...", "ok", 2500);
          refreshResumeQueue().catch(() => {});
        } catch (ex) {
          showToast(ex.message, "err", 4500);
        } finally {
          setButtonLoading(nowBtn, false);
        }
      };
    }
    if (cancelBtn) {
      cancelBtn.onclick = async () => {
        if (!state.currentSessionId) return;
        try {
          await api(`/api/sessions/${state.currentSessionId}/auto-resume`, { method: "DELETE" });
          state.currentAutoResume = null;
          renderAutoResumeBanner(null);
          showToast("Auto-resume cancelled.", "info", 2200);
          refreshResumeQueue().catch(() => {});
          refreshSessionListOnly().catch(() => {});
        } catch (ex) {
          showToast(ex.message, "err", 4000);
        }
      };
    }
  }

  async function refreshBilling() {
    const card = $("billing-card"), box = $("billing-list");
    if (!card || !box) return;
    let res;
    try { res = await api("/api/settings/billing"); } catch { return; }
    const rows = Object.entries(res.adapters || {});
    card.classList.toggle("hidden", !rows.length);
    const names = { gemini: "Gemini CLI · Google API key", pi: "Pi · Google provider API key" };
    const tierText = { free: "free tier", paid: "pay-as-you-go", unknown: "not known yet" };
    box.innerHTML = rows.map(([aid, b]) => `
      <div class="inline-form" style="margin-top:8px;align-items:center">
        <label class="field" style="flex:1;margin:0">
          <span>${escapeHtml(names[aid] || aid)} · now: <strong>${escapeHtml(tierText[b.tier] || b.tier)}</strong> <span class="muted">(${escapeHtml(b.how)})</span></span>
          <select data-billing="${escapeHtml(aid)}">
            ${["auto", "free", "paid"].map((t) => `<option value="${t}"${b.setting === t ? " selected" : ""}>${{ auto: "Auto (detect)", free: "Free tier", paid: "Paid (pay-as-you-go)" }[t]}</option>`).join("")}
          </select>
        </label>
      </div>`).join("");
    box.querySelectorAll("select[data-billing]").forEach((sel) => {
      sel.onchange = async () => {
        try {
          await api("/api/settings/billing", { method: "POST", body: JSON.stringify({ adapter: sel.dataset.billing, tier: sel.value }) });
          showToast("Billing tier saved.", "ok", 2000);
          refreshBilling();
        } catch (ex) { showToast(ex.message, "err", 4000); }
      };
    });
  }

  async function refreshResumeQueue() {
    const res = await api("/api/resume-queue");
    state.resumeQueue = res.items || [];
    if ($("settings-auto-resume")) $("settings-auto-resume").checked = res.enabled !== false;
    if ($("settings-auto-resume-max")) $("settings-auto-resume-max").value = String(res.max_attempts || 4);
    if ($("settings-quota-fallback")) $("settings-quota-fallback").checked = res.fallback !== false;
    renderResumeQueue();
    renderSessionList();
  }

  function renderResumeQueue() {
    const box = $("resume-queue-list");
    if (!box) return;
    const active = (state.resumeQueue || []).filter((r) => r.status === "waiting" || r.status === "exhausted");
    if (!active.length) {
      box.innerHTML = `<div class="muted small" style="margin-top:10px">No quota-paused jobs queued right now.</div>`;
      return;
    }
    box.innerHTML = active.map((r) => {
      const sess = state.sessions.find((s) => s.id === r.session_id);
      const title = (sess && sess.title) || r.session_id;
      const badge = r.status === "waiting"
        ? `<span class="pill warn">waiting · ${escapeHtml(formatResumeEta(r.resume_at))}</span>`
        : `<span class="pill err">cap reached (${r.attempts}/${r.max_attempts})</span>`;
      return `
        <div class="resume-queue-item" data-sid="${escapeHtml(r.session_id)}">
          <div>
            <div><strong>${escapeHtml(title)}</strong> ${badge}</div>
            <div class="muted small">${escapeHtml(r.adapter)}/${escapeHtml((r.model || "").split("/").pop() || "default")} · ${escapeHtml(r.reason || "")}</div>
          </div>
          <div class="btn-row">
            <button type="button" class="btn ghost sm rq-open">Open</button>
            <button type="button" class="btn primary sm rq-now">Resume Now</button>
            <button type="button" class="btn ghost sm rq-cancel">Cancel</button>
          </div>
        </div>`;
    }).join("");
    box.querySelectorAll(".resume-queue-item").forEach((row) => {
      const sid = row.dataset.sid;
      row.querySelector(".rq-open").onclick = () => {
        switchTab("chat");
        openSession(sid);
      };
      row.querySelector(".rq-now").onclick = async () => {
        try {
          await api(`/api/sessions/${sid}/resume-now`, { method: "POST" });
          showToast("Resuming chat now...", "ok", 2500);
          await refreshResumeQueue();
        } catch (ex) {
          showToast(ex.message, "err", 4000);
        }
      };
      row.querySelector(".rq-cancel").onclick = async () => {
        try {
          await api(`/api/sessions/${sid}/auto-resume`, { method: "DELETE" });
          showToast("Cancelled scheduled auto-resume.", "info", 2200);
          await refreshResumeQueue();
          if (state.currentSessionId === sid) {
            state.currentAutoResume = null;
            renderAutoResumeBanner(null);
          }
        } catch (ex) {
          showToast(ex.message, "err", 4000);
        }
      };
    });
  }

  // The chat follows the newest message only while the reader is there (reading.js).
  function chatView() {
    return window.KBReading.view($("chat-messages"), {
      button: $("scroll-bottom-btn"), always: true,
      jumped: () => { const log = document.querySelector("#inline-live-msg .activity-list"); if (log) window.KBReading.view(log).jump(); },
    });
  }
  let chatNews = 0;  // counts what arrived, so the jump button can say there is something new
  const updateChat = (draw, isNews = true) => chatView().update(draw, isNews ? ++chatNews : chatNews);

  function renderMessages(messages) {
    const box = $("chat-messages");
    if (!messages.length) {
      const name = agentDisplayName();
      const heading = name ? `${escapeHtml(name.toUpperCase())} // READY` : "READY FOR INPUT";
      const rec = state.recommended;
      const recLine = rec
        ? `<button type="button" id="empty-auto-chip" class="auto-status-chip"><span class="q-dot ${escapeHtml(rec.status || "ok")}"></span><span>${escapeHtml(rec.reason || `Auto-selected ${rec.label}`)}</span></button>`
        : "";
      box.innerHTML = `
        <div class="empty-state">
          <p class="machine-title">${heading}</p>
          ${recLine}
          <div class="starter-grid">
            <button type="button" class="starter-card" data-starter="Read core/tasks.md and tell me what's next.">
              <span class="starter-card-title">What's next in tasks?</span>
              <span class="starter-card-sub">Review open priorities from core/tasks.md</span>
            </button>
            <button type="button" class="starter-card" data-starter="Run core/skills/integrity/kb_health.py --quick and summarize what needs attention.">
              <span class="starter-card-title">Run KB health audit</span>
              <span class="starter-card-sub">Zero-token integrity, freshness &amp; budget check</span>
            </button>
            <button type="button" class="starter-card" data-starter="Let's add a new domain to my KB — start the scope grill.">
              <span class="starter-card-title">Add a new domain</span>
              <span class="starter-card-sub">Start a guided scope grill &amp; scaffold</span>
            </button>
            <button type="button" class="starter-card" data-starter="Start a grill sesh.">
              <span class="starter-card-title">Start a grill sesh</span>
              <span class="starter-card-sub">Work through open design &amp; KB questions</span>
            </button>
          </div>
        </div>`;
      const chip = $("empty-auto-chip");
      if (chip) chip.onclick = () => setModelSheetOpen(true);
      box.querySelectorAll("[data-starter]").forEach((b) => {
        b.onclick = () => {
          $("chat-input").value = b.dataset.starter;
          autoResizeComposer();
          $("chat-input").focus();
        };
      });
      return;
    }
    box.innerHTML = "";
    for (const m of messages) appendMessageEl(m);
    chatView().jump();
  }

  function gateNoteHtml(gate) {
    if (!gate) return "";
    const detail = gate.ok
      ? (gate.summary || "ok")
      : ((gate.errors && gate.errors.length) ? gate.errors.join("; ") : (gate.summary || "check failed"));
    return `<div class="alert msg-gate ${gate.ok ? "ok" : "err"}">KB auto-gate: ${gate.ok ? "PASS" : "ERRORS FOUND"} — ${escapeHtml(detail)}</div>`;
  }

  function appendMessageEl(m) {
    const box = $("chat-messages");
    const empty = box.querySelector(".empty-state");
    if (empty) empty.remove();
    const liveEl = $("inline-live-msg");

    const el = document.createElement("div");
    el.className = `msg ${m.role}`;
    if (m.id != null) el.dataset.messageId = m.id;
    // Stored times are UTC; show the reader's local clock (full date on hover).
    const created = m.created_at ? new Date(m.created_at) : null;
    const tsOk = created && !isNaN(created);
    const ts = escapeHtml(tsOk ? created.toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" }) : "");
    const tsTitle = escapeHtml(tsOk ? created.toLocaleString() : "");

    if (m.role === "user") {
      const hasCkpt = Boolean(m.meta && m.meta.checkpoint && m.meta.checkpoint.tree_sha);
      const ckptTag = hasCkpt ? `<span class="ckpt-badge" title="Filesystem checkpoint saved">● ckpt</span>` : "";
      el.innerHTML = `
        <div class="msg-bubble">${escapeHtml(m.content)}</div>
        <div class="msg-user-actions">
          ${ckptTag}
          <button type="button" class="msg-act-btn" data-act="rewind" title="Rewind to this turn">↶ Rewind</button>
          <button type="button" class="msg-act-btn" data-act="fork" title="Fork chat from here">⑂ Fork</button>
          <span class="msg-meta" title="${tsTitle}">${ts}</span>
        </div>
      `;
      el.querySelector('[data-act="rewind"]').onclick = () => openRewindModal(m);
      el.querySelector('[data-act="fork"]').onclick = () => forkCurrentSession(m.id);
    } else {
      const meta = m.meta || {};
      const activityHtml = renderActivityDrawer(meta.steps, meta.tools, meta.checklist, meta.usage, meta.duration_seconds, false, meta.narration);
      const thinkHtml = meta.thinking
        ? `<details class="thinking"><summary>Thinking</summary><pre>${escapeHtml(meta.thinking)}</pre></details>`
        : "";
      const name = agentDisplayName() || "HERMES";
      const modelTag = meta.adapter
        ? `${adapterDisplayLabel(meta.adapter)}${meta.model ? " / " + shortModelLabel(meta.adapter, meta.model) : ""}`
        : "";
      const modelTagTitle = meta.adapter ? `${meta.adapter}${meta.model ? " / " + meta.model : ""}` : "";
      el.innerHTML = `
        <div class="msg-head">
          <span class="msg-author">${escapeHtml(name.toUpperCase())}${modelTag ? ` <span class="msg-model-tag" title="${escapeHtml(modelTagTitle)}">${escapeHtml(modelTag)}</span>` : ""}</span>
          <span class="msg-actions">
            <button type="button" class="msg-act-btn" data-act="retry" title="Regenerate this response">↻ Retry</button>
            <button type="button" class="msg-act-btn" data-act="fork" title="Fork chat from here">⑂ Fork</button>
            <button type="button" class="msg-copy">Copy</button>
            <span title="${tsTitle}">${ts}</span>
          </span>
        </div>
        ${thinkHtml}${activityHtml}
        <div class="msg-md">${renderSafeMarkdown(m.content)}</div>
        ${gateNoteHtml(meta.gate)}
      `;
      el.querySelector('[data-act="retry"]').onclick = () => regenerateFromAssistant(m.id);
      el.querySelector('[data-act="fork"]').onclick = () => forkCurrentSession(m.id);
      const cb = el.querySelector(".msg-copy");
      if (cb) {
        cb.onclick = () => {
          if (navigator.clipboard) navigator.clipboard.writeText(m.content || "").catch(() => {});
          showToast("Copied response.", "ok", 1800);
        };
      }
      wireCodeCopyButtons(el);
    }

    if (liveEl) box.insertBefore(el, liveEl);
    else box.appendChild(el);
    return el;
  }

  // The finished reply takes the place of the live one. Whoever is reading the live one stays on the same line:
  // same paragraph, same step, and the work log stays open if it is on screen.
  function finishLive(message) {
    updateChat(() => {
      const live = $("inline-live-msg"), box = $("chat-messages").getBoundingClientRect();
      const pairs = [];
      const log = live && live.querySelector(".activity-drawer"), logAt = log && log.getBoundingClientRect();
      const reading = !chatView().following && live;
      const el = appendMessageEl(message);
      if (reading) {
        const now = el.querySelector(".activity-drawer");
        if (log && now) {
          pairs.push([log, now]);
          if (log.open && logAt.bottom > box.top && logAt.top < box.bottom) {
            now.open = true;
            const inner = (d) => [d.querySelector(".activity-list"), ...d.querySelectorAll(".step-detail")];
            const to = inner(now);
            inner(log).forEach((from, i) => { if (from && to[i]) to[i].scrollTop = from.scrollTop; });
          }
        }
        pairs.push([live.querySelector("#live-text"), el.querySelector(":scope > .msg-md")], [live, el]);
      }
      removeInlineLiveEl();
      return (gone) => {
        const pair = pairs.find(([from, to]) => from && to && from.contains(gone));
        if (!pair) return null;
        const path = [];
        for (let n = gone; n !== pair[0]; n = n.parentElement) path.unshift([...n.parentElement.children].indexOf(n));
        return pair[0] === live && path.length ? null : path.reduce((n, i) => n && n.children[i], pair[1]);
      };
    });
  }

  function fmtElapsed(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return m > 0 ? `${m}m ${String(rem).padStart(2, "0")}s` : `${rem}s`;
  }

  function fmtTokens(usage) {
    // Every agent's usage arrives in one shape (core/harness/usage.py): new tokens, then cached ones.
    if (!usage || typeof usage !== "object" || !Number(usage.total_tokens)) return "";
    const n = (v) => v >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v);
    const cached = Number(usage.cached_tokens) || 0;
    return `${usage.estimated ? "~" : ""}${n(Number(usage.fresh_tokens) || 0)} tok${cached ? ` + ${n(cached)} cached` : ""}`;
  }

  // The open chat's total: finished replies (from the server) plus the running turn.
  function renderChatUsage() {
    const el = $("chat-usage");
    if (!el) return;
    const base = state.chatUsage || {};
    const live = state.isStreaming && state.liveBuf ? state.liveBuf.usage || {} : {};
    const sum = {};
    for (const k of ["fresh_tokens", "cached_tokens", "total_tokens"]) sum[k] = (Number(base[k]) || 0) + (Number(live[k]) || 0);
    sum.estimated = Boolean(base.estimated || live.estimated);
    const txt = fmtTokens(sum);
    const missing = (base.replies || 0) - (base.replies_counted || 0);
    el.textContent = txt ? `This chat: ${txt}${missing > 0 ? ` · ${missing} older ${missing === 1 ? "reply" : "replies"} not counted` : ""}` : "";
    el.title = "New tokens (input and output), then input re-read from the provider's cache. ~ marks an estimate.";
    el.classList.toggle("hidden", !txt);
  }

  function renderChecklistHtml(checklist) {
    if (!Array.isArray(checklist) || !checklist.length) return "";
    const rows = checklist.map((c) => {
      const st = String(c.status || "pending");
      const icon = st === "done" ? "✓" : st === "in_progress" ? "⟳" : st === "failed" ? "✗" : "○";
      return `<div class="chk-row chk-${escapeHtml(st)}"><span class="chk-ico">${icon}</span><span>${escapeHtml(c.title || "")}</span></div>`;
    }).join("");
    return `<div class="live-checklist">${rows}</div>`;
  }

  // Step viewer: keep expanded steps open across live re-renders and wire step actions.
  const stepRegistry = new Map();
  const openStepIds = new Set();

  function toWorkspaceRelative(absPath) {
    const wss = ((state.config && state.config.workspaces) || []).filter((w) => w && w.path)
      .sort((a, b) => b.path.length - a.path.length);
    const ws = wss.find((w) => absPath.startsWith(w.path.replace(/\/$/, "") + "/"));
    if (ws) return { wsId: ws.id, rel: absPath.slice(ws.path.replace(/\/$/, "").length + 1) };
    return { wsId: null, rel: absPath };
  }

  document.addEventListener("toggle", (e) => {
    const el = e.target;
    if (!(el instanceof HTMLElement) || !el.classList.contains("act-step")) return;
    const key = el.dataset.stepKey;
    if (!key) return;
    if (el.open) openStepIds.add(key); else openStepIds.delete(key);
  }, true);

  document.addEventListener("click", async (e) => {
    const btn = e.target instanceof Element ? e.target.closest("[data-step-act]") : null;
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    const s = stepRegistry.get(btn.dataset.stepKey || "");
    if (!s) return;
    const act = btn.dataset.stepAct;
    if (act === "copy") {
      const txt = [s.command ? `$ ${s.command}` : s.detail, s.output].filter(Boolean).join("\n\n");
      try { await navigator.clipboard.writeText(txt); showToast("Step copied.", "info", 2000); }
      catch { showToast("Clipboard unavailable on this connection.", "warn", 3000); }
    } else if (act === "term" && s.command) {
      setTerminalOpen(true);
      const term = ensureTerminal();
      const paste = () => { if (term && term.connected) { term.send(s.command.replace(/\n+$/, "")); term.focus(); return true; } return false; };
      if (!paste()) {
        let tries = 0;
        const iv = setInterval(() => { if (paste() || ++tries > 30) clearInterval(iv); }, 150);
      }
      showToast("Command pasted into the terminal — review it, then press Enter.", "info", 3500);
    } else if (act === "open" && s.path) {
      const { wsId, rel } = toWorkspaceRelative(s.path);
      switchTab("kb");
      openWorkspaceFile(rel, wsId).catch((ex) => showToast(ex.message || "Could not open file.", "err", 4000));
    }
  });

  function renderActivityDrawer(steps, legacyTools, checklist, usage, durationSec, isLive, narration) {
    // Subagents' inner steps (parent set) live in the Command view, not the chat's work log.
    if (Array.isArray(steps)) steps = steps.filter((s) => !s.parent);
    const stepList = Array.isArray(steps) && steps.length
      ? steps
      : (Array.isArray(legacyTools) ? legacyTools.map((t, i) => ({ id: `l-${i}`, label: t, state: isLive ? "active" : "done", detail: "" })) : []);
    const chkHtml = renderChecklistHtml(checklist);
    const notes = Array.isArray(narration) ? narration.filter((n) => n && n.text) : [];
    if (!stepList.length && !chkHtml && !notes.length) {
      const line = [durationSec ? fmtElapsed(durationSec) : "", fmtTokens(usage)].filter(Boolean).join(" · ");
      return line && !isLive ? `<div class="reply-usage">${escapeHtml(line)}</div>` : "";
    }

    const parts = [];
    if (stepList.length) parts.push(`${stepList.length} step${stepList.length === 1 ? "" : "s"}`);
    if (notes.length) parts.push(`${notes.length} note${notes.length === 1 ? "" : "s"}`);
    if (durationSec) parts.push(fmtElapsed(durationSec));
    const tok = fmtTokens(usage);
    if (tok) parts.push(tok);
    const summaryLabel = isLive
      ? `Work log · live · ${parts.join(" · ") || "starting"}`
      : `Work log · ${parts.join(" · ")}`;

    // Narration notes sit just before the step they led into.
    const noteHtml = (n) => `<div class="act-note">${renderSafeMarkdown(n.text)}</div>`;
    const notesAt = (i) => notes.filter((n) => (n.step | 0) === i).map(noteHtml).join("");
    const itemsHtml = stepList.map((s, i) => notesAt(i) + renderStepItem(s)).join("")
      + notes.filter((n) => (n.step | 0) >= stepList.length).map(noteHtml).join("");

    return `
      ${chkHtml}
      ${stepList.length || notes.length ? `<details class="activity-drawer" ${isLive ? "open" : ""}><summary>${escapeHtml(summaryLabel)}</summary><div class="activity-list">${itemsHtml}</div></details>` : ""}
    `;
  }

  function renderStepItem(s) {
    {
      const st = s.state || "done";
      const ico = st === "active"
        ? `<span class="spinner step-spin"></span>`
        : st === "error"
          ? `<span class="step-ico err">✗</span>`
          : `<span class="step-ico ok">✓</span>`;
      const durTxt = typeof s.duration === "number" ? `<span class="step-dur">${s.duration.toFixed(1)}s</span>` : "";
      if (s.detail || s.output || s.command || s.path) {
        const key = String(s.id || s.label);
        stepRegistry.set(key, s);
        const isOpen = openStepIds.has(key) ? "open" : "";
        const inputHtml = s.detail ? `<div class="step-sec-lbl">Input</div><pre class="step-detail">${escapeHtml(s.detail)}</pre>` : "";
        const outHtml = s.output
          ? `<div class="step-sec-lbl">Output</div><pre class="step-detail step-output">${escapeHtml(s.output)}</pre>`
          : (st === "active" ? `<div class="step-sec-lbl muted">Running… output appears when the step finishes.</div>` : "");
        const acts = [`<button type="button" class="step-act" data-step-act="copy" data-step-key="${escapeHtml(key)}">Copy</button>`];
        if (s.command) acts.push(`<button type="button" class="step-act" data-step-act="term" data-step-key="${escapeHtml(key)}" title="Paste into the terminal without running it">Run in terminal</button>`);
        if (/^(agent|task)$/i.test(s.name || "")) acts.push(`<button type="button" class="step-act" data-agent-call="${escapeHtml(s.id)}" title="Read this agent's chat and write to it">Open its chat</button>`);
        if (s.path) acts.push(`<button type="button" class="step-act" data-step-act="open" data-step-key="${escapeHtml(key)}">Open file</button>`);
        return `<details class="act-step act-${escapeHtml(st)}" data-step-key="${escapeHtml(key)}" ${isOpen}><summary>${ico}<span class="step-lbl">${escapeHtml(s.label)}</span>${durTxt}</summary>${inputHtml}${outHtml}<div class="step-acts">${acts.join("")}</div></details>`;
      }
      return `<div class="act-step act-${escapeHtml(st)}" data-step-key="${escapeHtml(String(s.id || s.label))}"><div class="act-step-line">${ico}<span class="step-lbl">${escapeHtml(s.label)}</span>${durTxt}</div></div>`;
    }
  }

  function startLiveTimer() {
    if (state.liveTimer) return;
    state.liveTimer = setInterval(() => {
      const el = $("live-timer");
      if (!el || !state.isStreaming || !state.liveBuf.startedAt) return;
      el.textContent = fmtElapsed((Date.now() / 1000) - state.liveBuf.startedAt);
    }, 1000);
  }

  function stopLiveTimer() {
    if (state.liveTimer) {
      clearInterval(state.liveTimer);
      state.liveTimer = null;
    }
  }

  function ensureInlineLiveEl() {
    const box = $("chat-messages");
    const empty = box.querySelector(".empty-state");
    if (empty) empty.remove();
    let el = $("inline-live-msg");
    if (!el) {
      el = document.createElement("div");
      el.id = "inline-live-msg";
      el.className = "msg assistant streaming";
      const name = (agentDisplayName() || "HERMES").toUpperCase();
      el.innerHTML = `
        <div class="msg-head">
          <span class="msg-author">
            ${escapeHtml(name)}
            <span id="live-status" class="pill warn"><span class="spinner step-spin"></span> working</span>
            <span id="live-timer" class="mono small muted">0s</span>
            <span id="live-tokens" class="mono small muted"></span>
          </span>
          <span class="msg-actions"><button id="inline-cancel-btn" type="button" class="btn danger sm">Stop</button></span>
        </div>
        <details id="live-thinking-wrap" class="thinking hidden">
          <summary>Thinking</summary>
          <pre id="live-thinking"></pre>
        </details>
        <div id="live-activity"></div>
        <div id="live-text" class="msg-md"></div>
      `;
      el.querySelector("#inline-cancel-btn").onclick = () => cancelActiveTurn();
      box.appendChild(el);
    }
    return el;
  }

  function removeInlineLiveEl() {
    stopLiveTimer();
    const el = $("inline-live-msg");
    if (el) el.remove();
  }

  function renderInlineLive(isNews = true) {
    updateChat(drawInlineLive, isNews);
  }

  function drawInlineLive() {
    ensureInlineLiveEl();
    startLiveTimer();
    const b = state.liveBuf;
    const stEl = $("live-status");
    if (stEl) stEl.innerHTML = `<span class="spinner step-spin"></span> ${escapeHtml(b.status || "working")}`;
    const timerEl = $("live-timer");
    if (timerEl && b.startedAt) timerEl.textContent = fmtElapsed((Date.now() / 1000) - b.startedAt);
    const tokEl = $("live-tokens");
    if (tokEl) tokEl.textContent = fmtTokens(b.usage);
    renderChatUsage();

    const actEl = $("live-activity");
    if (actEl) {
      const { view, patch } = window.KBReading;
      const draw = () => patch(actEl, renderActivityDrawer(b.steps, b.tools, b.checklist, b.usage, null, true, b.narration));
      const list = actEl.querySelector(".activity-list");
      const steps = b.steps || [];
      if (list) view(list).update(draw, `${steps.length}/${steps.filter((s) => s.state !== "active").length}/${(b.narration || []).length}`);
      else {
        draw();
        const made = actEl.querySelector(".activity-list");
        if (made) view(made).jump();
      }
    }

    const thWrap = $("live-thinking-wrap");
    const thEl = $("live-thinking");
    if (thWrap && thEl) {
      if (b.thinking) {
        thWrap.classList.remove("hidden");
        window.KBReading.patch(thEl, escapeHtml(b.thinking));
      } else {
        thWrap.classList.add("hidden");
      }
    }
    const txtEl = $("live-text");
    if (txtEl) {
      const latestStep = (b.steps && b.steps.length) ? b.steps[b.steps.length - 1].label : "";
      const cur = b.seg != null ? b.seg : b.text;
      window.KBReading.patch(txtEl, cur && cur.trim()
        ? `${renderSafeMarkdown(cur)}<span class="stream-cursor" aria-hidden="true"></span>`
        : `<span class="muted small"><span class="spinner" style="width:12px;height:12px;vertical-align:-2px;margin-right:6px"></span> ${escapeHtml(latestStep || "Thinking...")}</span>`);
    }
  }

  function applyLiveState(live) {
    if (window.KBJobs) window.KBJobs.render(state.currentSessionId, live && live.jobs);
    if (!live || !live.running || !live.buffer) {
      state.isStreaming = false;
      updateChat(removeInlineLiveEl, false);
      updateSendButtonState();
      return;
    }
    state.isStreaming = true;
    state.liveBuf = {
      text: live.buffer.text || "",
      seg: live.buffer.seg != null ? live.buffer.seg : (live.buffer.text || ""),
      narration: listCopy(live.buffer.narration),
      thinking: live.buffer.thinking || "",
      tools: listCopy(live.buffer.tools),
      steps: listCopy(live.buffer.steps),
      checklist: listCopy(live.buffer.checklist),
      usage: live.buffer.usage || {},
      status: live.buffer.status || "running",
      startedAt: live.buffer.started_at || (Date.now() / 1000),
    };
    renderInlineLive();
    updateSendButtonState();
  }

  function listCopy(arr) {
    return Array.isArray(arr) ? arr.slice() : [];
  }

  async function cancelActiveTurn() {
    if (!state.currentSessionId) return;
    try {
      await api(`/api/sessions/${state.currentSessionId}/cancel`, { method: "POST" });
      showToast("Stopping turn...", "warn", 1800);
    } catch (ex) {
      showToast(ex.message, "err");
    }
  }

  async function downloadChat(sid) {
    const res = await fetch(`/api/sessions/${sid}/export`);
    if (!res.ok) { showToast("The chat couldn't be exported.", "err"); return; }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = `kb-chat-${sid}.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }

  // After a dropped connection: the messages that came while it was down.
  async function fetchMissed(sid) {
    const data = await api(`/api/sessions/${sid}`).catch(() => null);
    if (!data || state.currentSessionId !== sid) return;
    const s = data.session;
    if (s && (s.adapter !== $("ctrl-adapter").value || (s.model || "") !== $("ctrl-model").value)) {
      setAdapterSelectValue(s.adapter);
      populateModelSelect(s.adapter, s.model || "");
      updateComposerPills();
    }
    const shown = new Set([...$("chat-messages").querySelectorAll("[data-message-id]")].map((n) => n.dataset.messageId));
    const missed = (data.messages || []).filter((m) => m.id != null && !shown.has(String(m.id)));
    if (missed.length) updateChat(() => { missed.forEach(appendMessageEl); });
  }

  function connectSessionWs(sid, again = false) {
    if (state.wsPing) { clearInterval(state.wsPing); state.wsPing = null; }
    if (state.wsReconnect) { clearTimeout(state.wsReconnect); state.wsReconnect = null; }
    if (state.ws) { try { state.ws.close(); } catch (_) {} state.ws = null; }

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/sessions/${sid}`);
    state.ws = ws;
    ws.onopen = () => {
      state.wsPing = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) ws.send("ping");
      }, 25000);
    };
    ws.onclose = () => {
      if (state.wsPing) { clearInterval(state.wsPing); state.wsPing = null; }
      if (state.currentSessionId === sid) {
        state.wsReconnect = setTimeout(() => {
          if (state.currentSessionId === sid) connectSessionWs(sid, true);
        }, 2500);
      }
    };
    ws.onmessage = (evt) => {
      if (evt.data === "pong") return;
      let ev;
      try { ev = JSON.parse(evt.data); } catch (_) { return; }
      if (state.currentSessionId !== sid) return;

      if (ev.type === "sync") {
        applyLiveState(ev.live);
        if (again) {
          // After a dropped connection (often a server restart) the page's model catalog,
          // adapters and session settings may all be stale: refresh them before filling gaps.
          refreshQuotasOnly(false).catch(() => {}).finally(() => {
            if (state.currentSessionId === sid) fetchMissed(sid);
          });
        }
      } else if (ev.type === "user_message") {
        updateChat(() => { appendMessageEl(ev.message); });
      } else if (ev.type === "queued") {
        state.isStreaming = true;
        state.liveBuf.status = "queued (waiting for another chat's write scope)";
        renderInlineLive(false);
        updateSendButtonState();
      } else if (ev.type === "turn_start") {
        state.isStreaming = true;
        state.currentAutoResume = null;
        renderAutoResumeBanner(null);
        state.liveBuf = {
          text: "",
          seg: "",
          narration: [],
          thinking: "",
          tools: [],
          steps: [],
          checklist: [],
          usage: {},
          status: `running (${ev.mode})`,
          startedAt: Date.now() / 1000,
        };
        renderInlineLive();
        updateSendButtonState();
      } else if (ev.type === "delta") {
        state.liveBuf.text += ev.text || "";
        state.liveBuf.seg = (state.liveBuf.seg || "") + (ev.text || "");
        renderInlineLive();
        if (state.voiceReplyFor === state.currentSessionId && window.HermesVoice && window.HermesVoice.turnText) window.HermesVoice.turnText(state.liveBuf.text);
      } else if (ev.type === "thinking") {
        state.liveBuf.thinking += ev.text || "";
        renderInlineLive();
      } else if (ev.type === "tool") {
        const d = ev.data || {};
        const step = {
          id: d.id || `t-${(state.liveBuf.steps || []).length}`,
          name: d.name || "tool",
          label: d.label || ev.text || "tool",
          state: d.state || "active",
          detail: d.detail || "",
          duration: d.duration,
          command: d.command || "",
          path: d.path || "",
          output: d.output || "",
          parent: d.parent || "",
        };
        if (!Array.isArray(state.liveBuf.steps)) state.liveBuf.steps = [];
        const idx = state.liveBuf.steps.findIndex((s) => s.id === step.id);
        if (idx >= 0) state.liveBuf.steps[idx] = step;
        else {
          // Text written before a tool is narration: it moves into the work log.
          const seg = (state.liveBuf.seg || "").trim();
          if (seg) (state.liveBuf.narration = state.liveBuf.narration || []).push({ step: state.liveBuf.steps.length, text: seg });
          state.liveBuf.seg = "";
          state.liveBuf.steps.push(step);
        }
        state.liveBuf.tools.push(step.label);
        if (/^(agent|task)$/i.test(step.name) && window.KBAgents) window.KBAgents.refresh();
        renderInlineLive();
        if (state.voiceReplyFor === state.currentSessionId && window.HermesVoice && window.HermesVoice.turnStep) window.HermesVoice.turnStep(step);
      } else if (ev.type === "agent") {
        if (window.KBAgents) window.KBAgents.refresh();
      } else if (ev.type === "jobs") {
        if (window.KBJobs) window.KBJobs.render(sid, ev.jobs);
      } else if (ev.type === "checklist") {
        state.liveBuf.checklist = (ev.data && ev.data.steps) || [];
        renderInlineLive();
      } else if (ev.type === "usage") {
        state.liveBuf.usage = ev.data || {};
        renderInlineLive(false);
      } else if (ev.type === "status") {
        state.liveBuf.status = ev.text || "working";
        renderInlineLive(false);
      } else if (ev.type === "provider_busy") {
        // Provider overloaded (503/529): the server retries in-turn, then cools down briefly.
        const d = ev.data || {};
        if (d.cooldown) {
          showToast(`Provider still busy — trying again ${d.cooldown.reset_eta || "in a few minutes"}.`, "warn", 6000);
          refreshQuotasOnly(true).catch(() => {});
        } else if (d.try === 1) {
          showToast(`Provider busy — retrying (${d.of || 3} tries).`, "warn", 4000);
        }
      } else if (ev.type === "quota_limited") {
        showToast("Rate limit detected — refreshing best available model...", "warn", 5000);
        refreshQuotasOnly(true).catch(() => {});
      } else if (ev.type === "session_updated" && ev.session) {
        // The server moved this chat to a quota stand-in (or back): follow it in the picker.
        const i = state.sessions.findIndex((x) => x.id === ev.session.id);
        if (i >= 0) state.sessions[i] = Object.assign({}, state.sessions[i], ev.session);
        if (ev.session.id === state.currentSessionId) {
          setAdapterSelectValue(ev.session.adapter);
          populateModelSelect(ev.session.adapter, ev.session.model);
          if (ev.session.theme && window.KBTheme) window.KBTheme.setSessionTheme(ev.session.theme);
          updateComposerPills();
        }
        renderSessionList();
      } else if (ev.type === "theme" && ev.session) {
        const i = state.sessions.findIndex((x) => x.id === ev.session.id);
        if (i >= 0) state.sessions[i] = Object.assign({}, state.sessions[i], ev.session);
        if (ev.session.id === state.currentSessionId && window.KBTheme) {
          window.KBTheme.setSessionTheme(ev.session.theme || "core");
        }
        renderSessionList();
        renderAppearanceState();
      } else if (ev.type === "auto_resume_scheduled") {
        state.currentAutoResume = ev.data || null;
        renderAutoResumeBanner(state.currentAutoResume);
        const why = (ev.data && ev.data.reason) || "";
        showToast(/^Continuing on/.test(why) ? why
          : /^Provider busy/.test(why) ? "Auto-resume scheduled — will try again once the provider is less busy."
          : "Auto-resume scheduled — will continue automatically once tokens refresh.", "warn", 5500);
        refreshResumeQueue().catch(() => {});
      } else if (ev.type === "error") {
        state.liveBuf.status = "error";
        state.liveBuf.text += `\n\n**Error:** ${ev.text || "unknown error"}`;
        renderInlineLive();
      } else if (ev.type === "gate_result") {
        // The check finishes after the reply is on screen: add its line to that reply.
        const el = document.querySelector(`#chat-messages .msg[data-message-id="${Number(ev.message_id)}"]`);
        if (el && !el.querySelector(".msg-gate")) {
          updateChat(() => { el.insertAdjacentHTML("beforeend", gateNoteHtml(ev.data || {})); }, false);
        }
      } else if (ev.type === "assistant_message") {
        finishLive(ev.message);
        {
          const u = (ev.message && ev.message.meta && ev.message.meta.usage) || {};
          const c = state.chatUsage = Object.assign({}, state.chatUsage);
          for (const k of ["fresh_tokens", "cached_tokens", "total_tokens"]) c[k] = (Number(c[k]) || 0) + (Number(u[k]) || 0);
          c.estimated = Boolean(c.estimated || u.estimated);
          c.replies = (c.replies || 0) + 1;
          c.replies_counted = (c.replies_counted || 0) + (u.total_tokens ? 1 : 0);
          if (state.liveBuf) state.liveBuf.usage = {};
          renderChatUsage();
        }
        if (state.voiceReplyFor && state.voiceReplyFor === state.currentSessionId && window.HermesVoice) {
          state.voiceReplyFor = null;
          window.HermesVoice.speak((ev.message && ev.message.content) || "");
        }
      } else if (ev.type === "queue_updated") {
        renderQueueTray(ev.queue || []);
      } else if (ev.type === "turn_end") {
        refreshResumeQueue().catch(() => {});  // a finished resume clears its badge
        if (state.voiceReplyFor === state.currentSessionId && window.HermesVoice) {
          state.voiceReplyFor = null;  // turn ended without a reply (cancelled / error)
          if (window.HermesVoice.cancelTurn) window.HermesVoice.cancelTurn(); else window.HermesVoice.setThinking(false);
        }
        state.isStreaming = false;
        updateChat(removeInlineLiveEl, false);
        updateSendButtonState();
        refreshGitOnly().catch(() => {});
        refreshSessionListOnly().catch(() => {});
        refreshQuotasOnly(false).catch(() => {});
      }
    };
  }

  async function refreshSessionListOnly() {
    const res = await api("/api/sessions");
    state.sessions = res.sessions || [];
    renderSessionList();
    renderConcurrencyPill(res.concurrency);
  }

  async function syncCurrentSessionSettings() {
    if (!state.currentSessionId) return;
    await api(`/api/sessions/${state.currentSessionId}`, {
      method: "PATCH",
      body: JSON.stringify({
        workspace_id: $("ctrl-workspace").value,
        adapter: $("ctrl-adapter").value,
        model: $("ctrl-model").value,
        mode: $("ctrl-mode").value,
        write_scope: $("ctrl-scope").value.trim(),
      }),
    });
    updateComposerPills();
    await refreshSessionListOnly();
  }

  const SLASH_COMMANDS = [
    { cmd: "/rewind", desc: "Rewind to the previous turn (optionally restoring workspace files)" },
    { cmd: "/resume", desc: "Resume a quota-paused chat immediately" },
    { cmd: "/fork", desc: "Fork this chat into an independent branch" },
    { cmd: "/compact", desc: "Summarize older turns & reset backend context" },
    { cmd: "/diff", desc: "Inspect live git diff for the active workspace" },
    { cmd: "/mode plan", desc: "Switch to Plan (read-only) mode" },
    { cmd: "/mode edit", desc: "Switch to Edit mode" },
    { cmd: "/mode auto", desc: "Switch to Auto mode" },
    { cmd: "/clear", desc: "Start a fresh chat session" },
    { cmd: "/export", desc: "Download this chat transcript as Markdown" },
    { cmd: "/health", desc: "Open KB Health & Serialized Git panel" },
    { cmd: "/restart", desc: "Gracefully restart the KB// Harness server & reload" },
    { cmd: "/help", desc: "Show available slash commands" },
  ];

  let pendingRewindMsg = null;

  function openRewindModal(msg) {
    if (state.isStreaming) {
      showToast("Stop the active turn before rewinding.", "warn");
      return;
    }
    pendingRewindMsg = msg;
    const hasCkpt = Boolean(msg.meta && msg.meta.checkpoint && msg.meta.checkpoint.tree_sha);
    const ckptBox = $("rewind-ckpt-info");
    const filesBtn = $("rewind-with-files-btn");
    if (hasCkpt) {
      ckptBox.textContent = `Checkpoint ${msg.meta.checkpoint.tree_sha.slice(0, 10)} saved right before this turn — you can restore modified/new workspace files too.`;
      ckptBox.classList.remove("hidden");
      filesBtn.classList.remove("hidden");
    } else {
      ckptBox.classList.add("hidden");
      filesBtn.classList.add("hidden");
    }
    $("rewind-modal").classList.remove("hidden");
  }

  async function executeRewind(restoreFiles) {
    if (!pendingRewindMsg || !state.currentSessionId) return;
    const msg = pendingRewindMsg;
    $("rewind-modal").classList.add("hidden");
    try {
      const res = await api(`/api/sessions/${state.currentSessionId}/rewind`, {
        method: "POST",
        body: JSON.stringify({ message_id: msg.id, restore_files: restoreFiles }),
      });
      renderMessages(res.messages || []);
      if (res.restored_prompt) {
        $("chat-input").value = res.restored_prompt;
        autoResizeComposer();
        $("chat-input").focus();
      }
      const note = res.file_restore ? res.file_restore.message : `Rewound ${res.removed_messages} message(s).`;
      showToast(note, "ok", 4500);
      refreshGitOnly().catch(() => {});
    } catch (ex) {
      showToast(ex.message, "err", 5000);
    }
  }

  async function regenerateFromAssistant(assistantMsgId) {
    if (state.isStreaming || !state.currentSessionId) return;
    try {
      const data = await api(`/api/sessions/${state.currentSessionId}`);
      const msgs = data.messages || [];
      const idx = msgs.findIndex((m) => m.id === assistantMsgId);
      const prevUser = idx > 0 ? msgs.slice(0, idx).reverse().find((m) => m.role === "user") : null;
      if (!prevUser) { showToast("No preceding user prompt found.", "warn"); return; }
      const rew = await api(`/api/sessions/${state.currentSessionId}/rewind`, {
        method: "POST",
        body: JSON.stringify({ message_id: prevUser.id, restore_files: false }),
      });
      renderMessages(rew.messages || []);
      try {
        await api(`/api/sessions/${state.currentSessionId}/prompt`, {
          method: "POST",
          body: JSON.stringify({ prompt: prevUser.content }),
        });
      } catch (ex) {
        $("chat-input").value = prevUser.content;  // already rewound: don't lose the message
        autoResizeComposer();
        throw ex;
      }
      showToast("Regenerating response...", "ok", 2200);
    } catch (ex) {
      showToast(ex.message, "err");
    }
  }

  async function forkCurrentSession(upToMessageId = null) {
    if (!state.currentSessionId) return;
    try {
      const res = await api(`/api/sessions/${state.currentSessionId}/fork`, {
        method: "POST",
        body: JSON.stringify({ up_to_message_id: upToMessageId }),
      });
      state.sessions.unshift(res.session);
      renderSessionList();
      await openSession(res.session.id);
      showToast(`Forked into "${res.session.title}"`, "ok", 3000);
    } catch (ex) {
      showToast(ex.message, "err");
    }
  }

  async function compactCurrentSession() {
    if (!state.currentSessionId) return;
    try {
      const res = await api(`/api/sessions/${state.currentSessionId}/compact`, { method: "POST" });
      renderMessages(res.messages || []);
      showToast(res.message || "Compacted session.", "ok", 3500);
    } catch (ex) {
      showToast(ex.message, "err");
    }
  }

  async function openDiffModal() {
    const wsId = $("ctrl-workspace").value || "kb";
    $("diff-modal-title").textContent = `// WORKSPACE DIFF (${wsId})`;
    $("diff-files-bar").innerHTML = `<span class="muted small">Loading diff...</span>`;
    $("diff-content").innerHTML = "";
    $("diff-modal").classList.remove("hidden");
    try {
      const res = await api(`/api/workspace/diff?workspace_id=${encodeURIComponent(wsId)}`);
      if (!res.is_git) {
        $("diff-files-bar").innerHTML = `<span class="pill">Not a git repository</span>`;
        $("diff-content").textContent = "This workspace is not tracked by git.";
        return;
      }
      if (!res.files || !res.files.length) {
        $("diff-files-bar").innerHTML = `<span class="pill ok">Working tree clean</span>`;
        $("diff-content").textContent = "No uncommitted changes in this workspace.";
        return;
      }
      $("diff-files-bar").innerHTML = res.files
        .map((f) => `<span class="pill warn">${escapeHtml(f.status)} ${escapeHtml(f.path)}</span>`)
        .join("");
      const lines = (res.diff || "(Untracked files only — no tracked diff yet)").split("\n");
      $("diff-content").innerHTML = lines.map((ln) => {
        if (ln.startsWith("+") && !ln.startsWith("+++")) return `<span class="diff-add">${escapeHtml(ln)}</span>`;
        if (ln.startsWith("-") && !ln.startsWith("---")) return `<span class="diff-del">${escapeHtml(ln)}</span>`;
        if (ln.startsWith("@@") || ln.startsWith("diff --git")) return `<span class="diff-hunk">${escapeHtml(ln)}</span>`;
        return escapeHtml(ln) + "\n";
      }).join("");
    } catch (ex) {
      $("diff-content").textContent = ex.message;
    }
  }

  async function handleSlashCommand(raw) {
    const parts = raw.trim().split(/\s+/);
    const cmd = parts[0].toLowerCase();
    const arg = (parts[1] || "").toLowerCase();
    if (cmd === "/clear" || cmd === "/new") {
      await createNewSession();
      showToast("Started fresh chat.", "ok", 2000);
      return true;
    }
    if (cmd === "/diff") { await openDiffModal(); return true; }
    if (cmd === "/resume") {
      if (!state.currentSessionId) return true;
      try {
        await api(`/api/sessions/${state.currentSessionId}/resume-now`, { method: "POST" });
        state.currentAutoResume = null;
        renderAutoResumeBanner(null);
        showToast("Resuming chat...", "ok", 2200);
        refreshResumeQueue().catch(() => {});
      } catch (ex) {
        showToast(ex.message, "err", 4500);
      }
      return true;
    }
    if (cmd === "/fork") { await forkCurrentSession(null); return true; }
    if (cmd === "/compact") { await compactCurrentSession(); return true; }
    if (cmd === "/health") { switchTab("health"); return true; }
    if (cmd === "/restart") { await triggerServerRestart(); return true; }
    if (cmd === "/export") {
      if (state.currentSessionId) await downloadChat(state.currentSessionId);
      return true;
    }
    if (cmd === "/rewind") {
      if (!state.currentSessionId) return true;
      const data = await api(`/api/sessions/${state.currentSessionId}`);
      const lastUser = (data.messages || []).slice().reverse().find((m) => m.role === "user");
      if (!lastUser) { showToast("Nothing to rewind yet.", "warn"); return true; }
      openRewindModal(lastUser);
      return true;
    }
    if (cmd === "/mode" && ["plan", "edit", "auto"].includes(arg)) {
      $("ctrl-mode").value = arg;
      await syncCurrentSessionSettings();
      showToast(`Switched mode to ${arg}.`, "ok", 2000);
      return true;
    }
    if (cmd === "/help") {
      showToast("Commands: /rewind /resume /fork /compact /diff /mode plan|edit|auto /clear /export /health /restart", "info", 7000);
      return true;
    }
    return false;
  }

  async function triggerServerRestart(btn = null) {
    if (btn) setButtonLoading(btn, true, "Restarting...");
    showToast("Restarting KB// Harness server...", "info", 5000);
    try {
      await api("/api/system/restart", {
        method: "POST",
        body: JSON.stringify({ delay: 0.35, wait_for_turns: false }),
      });
    } catch (ex) {
      if (btn) setButtonLoading(btn, false);
      showToast("Restart failed: " + ex.message, "err", 5000);
      return;
    }
    // Wait briefly for the old process to re-exec, then poll until healthy and reload.
    await new Promise((r) => setTimeout(r, 900));
    for (let i = 0; i < 30; i++) {
      try {
        const res = await fetch("/api/auth/status", { cache: "no-store" });
        if (res.ok) {
          showToast("Server back online — reloading...", "ok", 1800);
          window.location.reload();
          return;
        }
      } catch {}
      await new Promise((r) => setTimeout(r, 500));
    }
    if (btn) setButtonLoading(btn, false);
    showToast("Server is taking longer than expected — refresh manually.", "warn", 6000);
  }

  function wirePowerHarnessModals() {
    if ($("rewind-close-btn")) $("rewind-close-btn").onclick = () => $("rewind-modal").classList.add("hidden");
    if ($("rewind-modal")) $("rewind-modal").onclick = (e) => { if (e.target === $("rewind-modal")) $("rewind-modal").classList.add("hidden"); };
    if ($("rewind-chat-only-btn")) $("rewind-chat-only-btn").onclick = () => executeRewind(false);
    if ($("rewind-with-files-btn")) $("rewind-with-files-btn").onclick = () => executeRewind(true);
    if ($("composer-diff-btn")) $("composer-diff-btn").onclick = openDiffModal;
    if ($("diff-refresh-btn")) $("diff-refresh-btn").onclick = openDiffModal;
    if ($("diff-close-btn")) $("diff-close-btn").onclick = () => $("diff-modal").classList.add("hidden");
    if ($("diff-modal")) $("diff-modal").onclick = (e) => { if (e.target === $("diff-modal")) $("diff-modal").classList.add("hidden"); };
  }

  function wireChatControls() {
    wirePowerHarnessModals();
    $("new-chat-btn").onclick = () => createNewSession();
    $("session-search").addEventListener("input", (e) => {
      state.sessionFilter = e.target.value || "";
      renderSessionList();
    });

    $("ctrl-adapter").onchange = async (e) => {
      populateModelSelect(e.target.value);
      updateComposerPills();
      await syncCurrentSessionSettings();
    };
    $("ctrl-workspace").onchange = syncCurrentSessionSettings;
    const modelFilter = $("ctrl-model-filter");
    if (modelFilter) {
      modelFilter.addEventListener("input", () => {
        populateModelSelect($("ctrl-adapter").value || "", $("ctrl-model").value || "");
      });
    }
    $("ctrl-model").onchange = syncCurrentSessionSettings;
    $("ctrl-mode").onchange = syncCurrentSessionSettings;
    $("ctrl-scope").onchange = syncCurrentSessionSettings;

    // Hiding the chat (another tab on a phone, a dock move, the keyboard) resets or squeezes its scroll box; the view
    // puts the reader back when it gets a size again. A hide-and-show inside one frame gives no resize, so ask then too.
    chatView();
    window.addEventListener("dock:layout", () => requestAnimationFrame(() => chatView().restore()));

    // Auto-growing textarea + ergonomic Enter behavior
    const ta = $("chat-input");
    ta.addEventListener("input", () => {
      autoResizeComposer(); // the slash menu is tab completion now (complete.js)
    });
    ta.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      if (e.metaKey || e.ctrlKey) {
        e.preventDefault();
        if (ta.value.trim()) $("chat-form").requestSubmit();
        return;
      }
      // On desktop (fine pointer), Enter sends (or force-sends if running) and Shift+Enter inserts newline.
      // On touch mobile, Enter inserts newline naturally and Send FAB sends.
      if (!e.shiftKey && !e.isComposing && !isCoarsePointer()) {
        e.preventDefault();
        if (ta.value.trim()) $("chat-form").requestSubmit();
      }
    });

    if ($("stop-btn")) {
      $("stop-btn").onclick = (e) => {
        e.preventDefault();
        cancelActiveTurn();
      };
    }

    $("chat-form").onsubmit = async (e) => {
      e.preventDefault();
      const text = ta.value.trim();
      if (!text) return;
      const isVoice = Boolean(state.nextVoice);
      state.nextVoice = false;
      const wasRunning = state.isStreaming;
      $("slash-menu").classList.add("hidden");
      if (!isVoice && !wasRunning && text.startsWith("/")) {
        const handled = await handleSlashCommand(text);
        if (handled) {
          ta.value = "";
          autoResizeComposer();
          return;
        }
      }
      if (!state.currentSessionId) await createNewSession();
      ta.value = "";
      autoResizeComposer();
      state.isStreaming = true;
      chatView().jump();
      updateSendButtonState();
      if (wasRunning) {
        showToast("Interrupting current turn & sending...", "info", 2400);
      }
      try {
        // Spoken turns: the server adds the KB Assistant voice persona; the reply is read aloud on arrival.
        state.voiceReplyFor = isVoice ? state.currentSessionId : null;
        state.sending = api(`/api/sessions/${state.currentSessionId}/prompt`, {
          method: "POST",
          body: JSON.stringify({ prompt: text, force: wasRunning, voice: isVoice }),
        });
        const sent = await state.sending;
        if (sent && sent.queued && !wasRunning) {  // a job in this chat waits for an answer first
          state.isStreaming = false;
          renderQueueTray(sent.queue || []);
          updateSendButtonState();
          showToast("This chat waits for your answer above. Your message goes out after that.", "warn", 5000);
        }
      } catch (ex) {
        if (isVoice && window.HermesVoice) window.HermesVoice.setThinking(false);
        state.voiceReplyFor = null;
        state.isStreaming = false;
        ta.value = text;
        autoResizeComposer();
        showToast(ex.message, "err", 5000);
      }
    };
    const queueBtnEl = $("queue-btn");
    if (queueBtnEl) {
      queueBtnEl.onclick = async () => {
        const text = ta.value.trim();
        const sid = state.currentSessionId;
        if (!text || !sid) return;
        ta.value = "";
        autoResizeComposer();
        updateSendButtonState();
        try {
          // The message ahead may still be on its way; this one must not overtake it.
          await Promise.resolve(state.sending).catch(() => {});
          const res = await api(`/api/sessions/${sid}/prompt`, {
            method: "POST",
            body: JSON.stringify({ prompt: text, queue: true, force: false, voice: false }),
          });
          if (res && Array.isArray(res.queue)) { if (sid === state.currentSessionId) renderQueueTray(res.queue); }
          else showToast("Message queued. It runs when this turn finishes.", "ok", 2500);  // the tray shows it otherwise
        } catch (ex) {
          ta.value = text;
          autoResizeComposer();
          showToast(ex.message || "Could not queue message", "err", 4000);
        }
      };
    }
    autoResizeComposer();
  }

  function renderQueueTray(items) {
    const tray = $("composer-queue-tray");
    if (!tray) return;
    const list = Array.isArray(items) ? items : [];
    if (!list.length) {
      tray.innerHTML = "";
      tray.classList.add("hidden");
      return;
    }
    tray.classList.remove("hidden");
    tray.innerHTML = `<div class="queue-head"><strong>Queued (${list.length})</strong><span class="queue-hint"> · ${window.KBJobs && window.KBJobs.waiting() && !state.isStreaming ? "sent after your answer" : "sent when this turn ends"}</span></div>` +
      `<div class="queue-list">` + list.map((it, idx) => `
        <div class="queue-item">
          <span class="queue-text" title="${escapeHtml((it.prompt || "").slice(0, 600))}">${idx + 1}. ${escapeHtml((it.prompt || "").slice(0, 280))}</span>
          <button type="button" class="btn ghost xs q-say-btn" data-qid="${escapeHtml(it.id)}" title="Give it to the agent now, without stopping it" aria-label="Add queued message ${idx + 1} to the running turn">↳<span class="q-force-label"> Add now</span></button>
          <button type="button" class="btn ghost xs q-force-btn" data-qid="${escapeHtml(it.id)}" title="Interrupt the current turn, or end the job that waits, and send now" aria-label="Send queued message ${idx + 1} now">⚡<span class="q-force-label"> Send now</span></button>
          <button type="button" class="btn ghost xs q-del-btn" data-qid="${escapeHtml(it.id)}" title="Remove from queue" aria-label="Remove queued message ${idx + 1}">×</button>
        </div>
      `).join("") + `</div>`;
    tray.querySelectorAll(".q-del-btn").forEach((b) => {
      b.onclick = async () => {
        if (!state.currentSessionId) return;
        try {
          const res = await api(`/api/sessions/${state.currentSessionId}/queue/${b.dataset.qid}`, { method: "DELETE" });
          renderQueueTray(res.queue || []);
        } catch (ex) { showToast(ex.message, "err"); }
      };
    });
    tray.querySelectorAll(".q-say-btn").forEach((b) => {
      b.onclick = async () => {
        if (!state.currentSessionId) return;
        try {
          const res = await api(`/api/sessions/${state.currentSessionId}/queue/${b.dataset.qid}/say`, { method: "POST" });
          renderQueueTray(res.queue || []);
          showToast("Sent. The agent reads it after its current step.", "ok", 2600);
        } catch (ex) { showToast(ex.message, "err"); }
      };
    });
    tray.querySelectorAll(".q-force-btn").forEach((b) => {
      b.onclick = async () => {
        if (!state.currentSessionId) return;
        try {
          const res = await api(`/api/sessions/${state.currentSessionId}/queue/${b.dataset.qid}/force`, { method: "POST" });
          renderQueueTray(res.queue || []);
          showToast("Interrupting current turn & sending queued message...", "info", 2400);
        } catch (ex) { showToast(ex.message, "err"); }
      };
    });
  }

  async function launchPreseededChat(title, prompt, mode = "edit", writeScope = "") {
    switchTab("chat");
    const s = await createNewSession({ title, workspace_id: "kb", mode, write_scope: writeScope });
    $("chat-input").value = prompt;
    autoResizeComposer();
    $("chat-input").focus();
    return s;
  }

  // ------------------------------------------------------------------ Workspace Files, Vim Editor & Terminal

  function populateWorkspaceSelects() {
    const wss = (state.config && state.config.workspaces) || [{ id: "kb", name: "Knowledgebase", is_kb: true }];
    for (const selId of ["files-ws-select", "terminal-ws-select"]) {
      const sel = $(selId);
      if (!sel) continue;
      const prev = sel.value;
      sel.innerHTML = wss
        .map((w) => `<option value="${escapeHtml(w.id)}">${escapeHtml(w.is_kb ? `KB: ${w.name}` : `WS: ${w.name}`)}</option>`)
        .join("");
      if (prev && wss.some((w) => w.id === prev)) sel.value = prev;
      else sel.value = wss[0].id;
    }
    state.filesWorkspaceId = ($("files-ws-select") && $("files-ws-select").value) || "kb";
  }

  function ensureVimEditor() {
    if (state.vimEditor) return state.vimEditor;
    const mount = $("vim-editor-mount");
    if (!mount || typeof window.VimEditor !== "function") return null;
    state.vimEditor = new window.VimEditor(mount, {
      onSave: async (filePath, content) => {
        const res = await api("/api/files/write", {
          method: "POST",
          body: JSON.stringify({
            workspace_id: state.filesWorkspaceId,
            path: filePath,
            content,
          }),
        });
        if (state.currentFile && state.currentFile.path === filePath) {
          state.currentFile.content = content;
          if (res.is_markdown) state.currentFile.html = res.html;
        }
        showToast(`Saved ${filePath}`, "ok", 1800);
      },
      onClose: () => {
        closeCurrentFile(true);
      },
      onDirtyChange: (dirty) => {
        const saveBtn = $("file-save-btn");
        const discBtn = $("file-discard-btn");
        if (saveBtn) saveBtn.textContent = dirty ? "Save*" : "Save";
        if (discBtn) discBtn.classList.toggle("hidden", !dirty || state.fileViewMode !== "edit");
      },
      onVimToggle: (enabled) => {
        const vb = $("file-vim-toggle-btn");
        if (vb) {
          vb.textContent = enabled ? "Vim: ON" : "Vim: OFF";
          vb.classList.toggle("active", enabled);
        }
      },
    });
    const vb = $("file-vim-toggle-btn");
    if (vb) {
      vb.textContent = state.vimEditor.vimEnabled ? "Vim: ON" : "Vim: OFF";
      vb.classList.toggle("active", state.vimEditor.vimEnabled);
    }
    return state.vimEditor;
  }

  function closeCurrentFile(force = false) {
    if (!force && state.vimEditor && state.vimEditor.dirty && state.fileViewMode === "edit") {
      if (!window.confirm(`Discard unsaved changes to "${state.currentFile ? state.currentFile.name : "this file"}"?`)) {
        return;
      }
    }
    if (state.vimEditor) state.vimEditor.dirty = false;
    state.currentFile = null;
    state.currentPagePath = null;
    $("kb-page-head").classList.add("hidden");
    $("vim-editor-mount").classList.add("hidden");
    $("kb-page-body").classList.remove("hidden");
    $("kb-page-body").innerHTML = `<p class="muted">Select any file from your Knowledgebase or project workspaces to view or edit.</p>`;
    $("kb-split").classList.remove("reading");
  }

  function setFileViewMode(mode) {
    state.fileViewMode = mode;
    const body = $("kb-page-body");
    const mount = $("vim-editor-mount");
    const toggleBtn = $("file-mode-toggle-btn");
    const saveBtn = $("file-save-btn");
    const vimBtn = $("file-vim-toggle-btn");
    const discBtn = $("file-discard-btn");
    if (!state.currentFile) return;

    if (mode === "edit") {
      body.classList.add("hidden");
      mount.classList.remove("hidden");
      if (saveBtn) saveBtn.classList.remove("hidden");
      if (vimBtn) vimBtn.classList.remove("hidden");
      if (discBtn) discBtn.classList.add("hidden");
      if (toggleBtn) {
        toggleBtn.classList.toggle("hidden", !state.currentFile.is_markdown);
        toggleBtn.textContent = "Preview";
      }
      const ed = ensureVimEditor();
      if (ed) {
        ed.load(state.currentFile.path, state.currentFile.content || "");
        ed.focus();
      }
    } else {
      mount.classList.add("hidden");
      body.classList.remove("hidden");
      if (saveBtn) saveBtn.classList.add("hidden");
      if (vimBtn) vimBtn.classList.add("hidden");
      if (discBtn) discBtn.classList.add("hidden");
      if (toggleBtn) {
        toggleBtn.classList.remove("hidden");
        toggleBtn.textContent = "Edit";
      }
      if (state.currentFile.is_markdown) {
        body.innerHTML = state.currentFile.html || `<pre>${escapeHtml(state.currentFile.content || "")}</pre>`;
      } else {
        body.innerHTML = `<pre class="code-preview">${escapeHtml(state.currentFile.content || "")}</pre>`;
      }
    }
  }

  function renderFilesBreadcrumbs(relDir) {
    const bar = $("files-breadcrumbs");
    if (!bar) return;
    const parts = relDir ? relDir.split("/").filter(Boolean) : [];
    const crumbs = [`<button type="button" class="crumb-btn" data-dir="">/</button>`];
    let acc = "";
    for (const p of parts) {
      acc = acc ? `${acc}/${p}` : p;
      crumbs.push(`<span class="crumb-sep">/</span><button type="button" class="crumb-btn" data-dir="${escapeHtml(acc)}">${escapeHtml(p)}</button>`);
    }
    bar.innerHTML = crumbs.join("");
    bar.querySelectorAll(".crumb-btn").forEach((b) => {
      b.onclick = () => loadWorkspaceDir(b.dataset.dir || "");
    });
  }

  // File icons: inline SVG, coloured per type through CSS (.fi-*), so they match the theme and scale.
  const FILE_ICON_UP = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 5 4 11l6 6M4.5 11H14a6 6 0 0 1 6 6v2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const FILE_ICON_DIR = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6.5A1.5 1.5 0 0 1 4.5 5h4.6l2 2.2h8.4A1.5 1.5 0 0 1 21 8.7v9.8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z" fill="currentColor" fill-opacity=".16" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M3 10h18" stroke="currentColor" stroke-width="1.2" opacity=".55"/></svg>`;
  const FILE_TYPES = [
    [/^(md|markdown|mdx)$/, "MD", "md"], [/^(py|pyi|ipynb)$/, "PY", "py"], [/^(js|mjs|cjs)$/, "JS", "js"],
    [/^(ts|mts|cts)$/, "TS", "ts"], [/^(jsx|tsx)$/, "JSX", "ts"], [/^json[c5]?$/, "{ }", "json"],
    [/^(sh|bash|zsh|fish|command)$/, "$_", "sh"], [/^(css|scss|sass|less)$/, "#", "css"],
    [/^(html?|xml|xhtml)$/, "</>", "html"], [/^svg$/, "SVG", "img"], [/^(ya?ml|toml|ini|cfg|conf|plist)$/, "CFG", "cfg"],
    [/^go$/, "GO", "go"], [/^(c|h)$/, "C", "c"], [/^(cpp|cc|cxx|hpp|hh)$/, "C++", "c"], [/^rs$/, "RS", "rs"],
    [/^(swift|kt|java)$/, ext => ext.toUpperCase().slice(0, 3), "c"], [/^(rb|php|lua|pl)$/, ext => ext.toUpperCase(), "py"],
    [/^(sql|db|sqlite3?)$/, "DB", "cfg"], [/^(csv|tsv|xlsx?)$/, "CSV", "data"], [/^(txt|log|rst)$/, "TXT", "txt"],
    [/^pdf$/, "PDF", "pdf"], [/^(zip|tar|gz|tgz|bz2|xz|7z|rar)$/, "ZIP", "zip"], [/^(lock)$/, "LCK", "txt"],
    [/^(env)$/, "ENV", "cfg"], [/^(onnx|wasm|bin|pkl|pt|safetensors)$/, "BIN", "zip"],
  ];
  const FILE_GLYPH = {
    img: `<rect x="7.5" y="11" width="9" height="6.5" rx="1" fill="none" stroke="currentColor" stroke-width="1.2"/><path d="m8 17 2.6-3 2 2 1.4-1.5 2 2.5" fill="none" stroke="currentColor" stroke-width="1.1" stroke-linejoin="round"/>`,
    audio: `<path d="M10.5 17.5V11l5-1.2v6.2" fill="none" stroke="currentColor" stroke-width="1.3"/><circle cx="9.3" cy="17.5" r="1.3" fill="currentColor"/><circle cx="14.3" cy="16.2" r="1.3" fill="currentColor"/>`,
    video: `<path d="m10 10.8 5.2 3.2-5.2 3.2z" fill="currentColor"/>`,
    lines: `<path d="M8 11.5h8M8 14h8M8 16.5h5" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" opacity=".8"/>`,
  };
  function fileIcon(entry) {
    if (entry.is_dir) return { cls: `fi-dir${entry.name.startsWith(".") ? " fi-hidden" : ""}`, svg: FILE_ICON_DIR };
    const name = String(entry.name || "").toLowerCase();
    const ext = (entry.ext || "").replace(/^\./, "").toLowerCase() || (name.startsWith(".env") ? "env" : "");
    let label = "", kind = "txt", glyph = "";
    if (/^(png|jpe?g|gif|webp|bmp|ico|heic|avif|tiff?)$/.test(ext)) { kind = "img"; glyph = FILE_GLYPH.img; }
    else if (/^(mp3|wav|flac|ogg|m4a|aiff?)$/.test(ext)) { kind = "audio"; glyph = FILE_GLYPH.audio; }
    else if (/^(mp4|mov|webm|mkv|avi)$/.test(ext)) { kind = "video"; glyph = FILE_GLYPH.video; }
    else if (/^(dockerfile|makefile|justfile|procfile)$/.test(name)) { label = name === "dockerfile" ? "DKR" : "MK"; kind = "cfg"; }
    else if (name === "readme.md" || name === "skill.md" || name === "agents.md" || name === "claude.md") { label = name === "skill.md" ? "SKL" : name === "readme.md" ? "i" : "AI"; kind = "doc"; }
    else if (name.startsWith(".git") || name === ".gitignore") { label = "GIT"; kind = "git"; }
    else {
      const hit = FILE_TYPES.find(([re]) => re.test(ext));
      if (hit) { label = typeof hit[1] === "function" ? hit[1](ext) : hit[1]; kind = hit[2]; }
      else glyph = FILE_GLYPH.lines;
    }
    const hidden = name.startsWith(".") ? " fi-hidden" : "";
    if (!glyph) return { cls: `fi-badge fi-${kind}${hidden}`, svg: `<span class="fi-label${label.length >= 3 ? " long" : ""}">${escapeHtml(label)}</span>` };
    const inner = glyph;
    const svg = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 2.8h8.2L19 7.6v12.1a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19.7V4.3a1.5 1.5 0 0 1 1-1.5z" fill="currentColor" fill-opacity=".1" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/><path d="M14 3v4.8h4.8" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>${inner}</svg>`;
    return { cls: `fi-${kind}${hidden}`, svg };
  }

  async function loadWorkspaceDir(relDir = "") {
    state.filesDir = relDir;
    const wsId = state.filesWorkspaceId || "kb";
    renderFilesBreadcrumbs(relDir);
    const box = $("kb-tree");
    if (!box) return;
    box.innerHTML = `<div class="muted small" style="padding:10px">Loading...</div>`;
    try {
      const res = await api(`/api/files/list?workspace_id=${encodeURIComponent(wsId)}&path=${encodeURIComponent(relDir)}`);
      box.innerHTML = "";
      if (res.parent !== null && res.parent !== undefined) {
        const up = document.createElement("button");
        up.type = "button";
        up.className = "tree-link is-dir";
        up.innerHTML = `<span class="file-ico fi-up">${FILE_ICON_UP}</span><span class="file-name">..</span>`;
        up.onclick = () => loadWorkspaceDir(res.parent || "");
        box.appendChild(up);
      }
      if (!res.entries || !res.entries.length) {
        box.innerHTML += `<div class="muted small" style="padding:10px">Empty folder</div>`;
        return;
      }
      for (const entry of res.entries) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `tree-link ${entry.is_dir ? "is-dir" : "is-file"}`;
        const ico = fileIcon(entry);
        btn.innerHTML = `<span class="file-ico ${ico.cls}">${ico.svg}</span><span class="file-name">${escapeHtml(entry.name)}</span>`;
        btn.title = entry.path;
        btn.onclick = () => {
          if (entry.is_dir) loadWorkspaceDir(entry.path);
          else openWorkspaceFile(entry.path, wsId);
        };
        box.appendChild(btn);
      }
    } catch (ex) {
      box.innerHTML = `<div class="alert err">${escapeHtml(ex.message)}</div>`;
    }
  }

  async function loadKbTree() {
    populateWorkspaceSelects();
    return loadWorkspaceDir(state.filesDir || "");
  }

  async function openWorkspaceFile(path, wsId = null) {
    const targetWs = wsId || state.filesWorkspaceId || "kb";
    state.filesWorkspaceId = targetWs;
    if ($("files-ws-select")) $("files-ws-select").value = targetWs;
    try {
      const file = await api(`/api/files/read?workspace_id=${encodeURIComponent(targetWs)}&path=${encodeURIComponent(path)}`);
      state.currentPagePath = file.path;
      state.currentFile = file;
      $("kb-page-head").classList.remove("hidden");
      $("kb-page-title").textContent = file.name;
      $("kb-page-meta").innerHTML = `
        <span class="pill">${escapeHtml(file.workspace ? file.workspace.name : targetWs)}</span>
        <span class="pill mono">${escapeHtml(file.path)}</span>
        <span class="pill">${file.lines || 0} lines</span>
      `;
      $("kb-split").classList.add("reading");
      if (file.binary || file.too_large) {
        $("vim-editor-mount").classList.add("hidden");
        $("kb-page-body").classList.remove("hidden");
        $("file-mode-toggle-btn").classList.add("hidden");
        $("file-save-btn").classList.add("hidden");
        $("kb-page-body").innerHTML = `<div class="alert">${file.binary ? "Binary file — cannot be edited as text." : "File is too large for the in-browser editor."}</div>`;
        return;
      }
      // Markdown defaults to rendered Preview (with 1-click Edit in Vim); code/text opens straight in Vim!
      setFileViewMode(file.is_markdown ? "preview" : "edit");
    } catch (ex) {
      showToast(ex.message, "err", 4000);
    }
  }

  async function loadKbPage(path) {
    return openWorkspaceFile(path, "kb");
  }

  function wireKbControls() {
    if ($("files-ws-select")) {
      $("files-ws-select").onchange = (e) => {
        state.filesWorkspaceId = e.target.value;
        state.filesDir = "";
        $("kb-search-input").value = "";
        $("kb-search-results").classList.add("hidden");
        $("kb-tree").classList.remove("hidden");
        loadWorkspaceDir("");
      };
    }

    if ($("files-new-btn")) {
      $("files-new-btn").onclick = async () => {
        const prefix = state.filesDir ? `${state.filesDir}/` : "";
        const rel = window.prompt(`New file path in ${state.filesWorkspaceId}:`, prefix);
        if (!rel || !rel.trim()) return;
        try {
          await api("/api/files/create", {
            method: "POST",
            body: JSON.stringify({ workspace_id: state.filesWorkspaceId, path: rel.trim(), is_dir: false }),
          });
          await loadWorkspaceDir(state.filesDir);
          await openWorkspaceFile(rel.trim(), state.filesWorkspaceId);
          setFileViewMode("edit");
        } catch (ex) {
          showToast(ex.message, "err", 4000);
        }
      };
    }

    if ($("file-mode-toggle-btn")) {
      $("file-mode-toggle-btn").onclick = () => {
        setFileViewMode(state.fileViewMode === "edit" ? "preview" : "edit");
      };
    }

    if ($("file-save-btn")) {
      $("file-save-btn").onclick = () => {
        if (state.vimEditor) state.vimEditor.save();
      };
    }

    if ($("file-vim-toggle-btn")) {
      $("file-vim-toggle-btn").onclick = () => {
        const ed = ensureVimEditor();
        if (ed) {
          ed.setVimEnabled(!ed.vimEnabled);
          ed.focus();
        }
      };
    }

    if ($("file-discard-btn")) {
      $("file-discard-btn").onclick = () => {
        if (state.vimEditor && window.confirm("Revert all unsaved edits?")) {
          state.vimEditor.discardChanges();
        }
      };
    }

    if ($("file-close-btn")) {
      $("file-close-btn").onclick = () => closeCurrentFile(false);
    }

    let timer = null;
    $("kb-search-input").addEventListener("input", (e) => {
      clearTimeout(timer);
      const q = e.target.value.trim();
      const box = $("kb-search-results");
      if (!q) {
        box.classList.add("hidden");
        $("kb-tree").classList.remove("hidden");
        return;
      }
      timer = setTimeout(async () => {
        const wsId = state.filesWorkspaceId || "kb";
        const [fileRes, kbRes] = await Promise.all([
          api(`/api/files/search?workspace_id=${encodeURIComponent(wsId)}&q=${encodeURIComponent(q)}`).catch(() => ({ hits: [] })),
          wsId === "kb" ? api(`/api/kb/search?q=${encodeURIComponent(q)}`).catch(() => ({ hits: [] })) : Promise.resolve({ hits: [] }),
        ]);
        const seen = new Set();
        const combined = [];
        for (const h of fileRes.hits || []) {
          if (!seen.has(h.path)) { seen.add(h.path); combined.push({ title: h.name, path: h.path }); }
        }
        for (const h of kbRes.hits || []) {
          if (!seen.has(h.path)) { seen.add(h.path); combined.push({ title: h.title, path: h.path }); }
        }
        $("kb-tree").classList.add("hidden");
        box.classList.remove("hidden");
        box.innerHTML = "";
        if (!combined.length) {
          box.innerHTML = `<p class="muted small">No matches for "${escapeHtml(q)}".</p>`;
          return;
        }
        for (const h of combined) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "sess-item";
          btn.innerHTML = `<div class="sess-title">${escapeHtml(h.title)}</div><div class="sess-sub">${escapeHtml(h.path)}</div>`;
          btn.onclick = () => openWorkspaceFile(h.path, wsId);
          box.appendChild(btn);
        }
      }, 220);
    });

    $("kb-chat-page-btn").onclick = () => {
      if (!state.currentPagePath) return;
      launchPreseededChat(
        `Discuss ${state.currentPagePath.split("/").pop()}`,
        `Read \`${state.currentPagePath}\` and help me with it: `,
        "plan",
        state.currentPagePath
      );
    };
  }

  function ensureTerminal() {
    if (state.terminal) return state.terminal;
    const mount = $("terminal-mount");
    if (!mount || typeof window.WebPtyTerminal !== "function") return null;
    if (typeof ResizeObserver === "function") {
      // Panes resize without window resize events; keep the PTY's rows/cols in sync.
      let raf = 0;
      new ResizeObserver(() => {
        cancelAnimationFrame(raf);
        raf = requestAnimationFrame(() => { if (state.terminal && state.terminal.connected) state.terminal.resize(); });
      }).observe(mount);
    }
    state.terminal = new window.WebPtyTerminal(mount, {
      onStatus: (st) => {
        const pill = $("terminal-status-pill");
        if (pill) {
          pill.textContent = st;
          pill.className = `pill small term-st-${st}`;
        }
      },
    });
    return state.terminal;
  }

  function setTerminalOpen(open) {
    if (!window.KBDock || !window.KBDock.ready) return;
    if (open) {
      window.KBDock.show("terminal", { split: true, dir: "col" });
      const term = ensureTerminal();
      if (term && term.connected) term.focus();
    } else {
      window.KBDock.hide("terminal");
    }
  }

  function wireTerminalControls() {
    if ($("topbar-terminal-btn")) {
      $("topbar-terminal-btn").onclick = () => setTerminalOpen(!state.terminalOpen);
    }
    if ($("terminal-close-btn")) {
      $("terminal-close-btn").onclick = () => setTerminalOpen(false);
    }
    if ($("terminal-clear-btn")) {
      $("terminal-clear-btn").onclick = () => { if (state.terminal) state.terminal.clear(); };
    }
    if ($("terminal-reconnect-btn")) {
      $("terminal-reconnect-btn").onclick = () => {
        const term = ensureTerminal();
        const wsId = ($("terminal-ws-select") && $("terminal-ws-select").value) || "kb";
        if (term) term.connect(wsId);
      };
    }
    if ($("terminal-ws-select")) {
      $("terminal-ws-select").onchange = (e) => {
        if (state.terminalOpen) {
          const term = ensureTerminal();
          if (term) term.connect(e.target.value);
        }
      };
    }
    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.key === "`") {
        e.preventDefault();
        setTerminalOpen(!state.terminalOpen);
      }
    });
  }

  // ------------------------------------------------------------------ Tasks & Drafts

  // Task board: core/tasks.md as sections of cards (parsed server-side, the file itself is unchanged).
  const TASK_LABEL = { open: "Open", doing: "In progress", waiting: "Waiting on you", done: "Done" };
  const TASK_MARK = { open: "○", doing: "◐", waiting: "?", done: "✓", note: "•" };
  function renderTaskBoard(box, board) {
    const totals = { open: 0, doing: 0, waiting: 0, done: 0 };
    board.forEach((s) => Object.entries(s.counts || {}).forEach(([k, v]) => { if (k in totals) totals[k] += v; }));
    const filter = state.taskFilter || "all";
    const children = (items) => items.length ? `<ul class="tb-checks">${items.map((it) => `
      <li class="tb-check st-${escapeHtml(it.status)}"><span class="tb-mark" title="${escapeHtml(TASK_LABEL[it.status] || "")}">${TASK_MARK[it.status] || "•"}</span>
        <div class="tb-check-text">${it.title_html ? `<strong>${it.title_html}</strong> ` : ""}${it.html}${children(it.children)}</div></li>`).join("")}</ul>` : "";
    const statusesOf = (it) => [it.status, ...it.children.flatMap(statusesOf)];
    const card = (it) => {
      const sts = new Set(statusesOf(it));
      const long = (it.html || "").replace(/<[^>]+>/g, "").length > 260;
      return `<article class="tb-card st-${escapeHtml(it.status)}" data-statuses="${[...sts].join(" ")}">
        <header class="tb-card-head">${it.status !== "note" ? `<span class="tb-badge st-${escapeHtml(it.status)}">${TASK_MARK[it.status]} ${TASK_LABEL[it.status]}</span>` : ""}
          ${it.title_html ? `<h4 class="tb-title">${it.title_html}</h4>` : ""}</header>
        ${it.html ? `<div class="tb-body${long ? " clamp" : ""}">${it.html}</div>${long ? `<button type="button" class="tb-more">More</button>` : ""}` : ""}
        ${children(it.children)}</article>`;
    };
    const chips = `<div class="tb-summary">${["all", "open", "doing", "waiting", "done"].map((k) => `
      <button type="button" class="tb-chip st-${k}${filter === k ? " active" : ""}" data-filter="${k}">${k === "all" ? "All" : TASK_LABEL[k]}${k === "all" ? "" : ` <b>${totals[k]}</b>`}</button>`).join("")}</div>`;
    const secs = board.map((s, i) => {
      if (!s.title) return s.intro_html ? `<p class="tb-intro tb-lead">${s.intro_html}</p>` : "";
      const c = s.counts || {};
      const openN = (c.open || 0) + (c.doing || 0) + (c.waiting || 0);
      const closed = /^(done|parked)/i.test(s.title) && filter === "all";
      return `<details class="tb-sec lvl-${s.level}" data-key="${escapeHtml(s.title)}" data-sec="${i}"${closed ? "" : " open"}>
        <summary><span class="tb-sec-title">${s.title_html}</span><span class="tb-sec-count">${openN ? `${openN} open` : ""}${c.done ? `${openN ? " · " : ""}${c.done} done` : ""}</span></summary>
        ${s.intro_html ? `<p class="tb-intro">${s.intro_html}</p>` : ""}
        <div class="tb-cards">${s.items.map(card).join("")}</div></details>`;
    }).join("");
    box.classList.add("task-board");
    window.KBReading.keep(box, () => {
      window.KBReading.patch(box, chips + secs);
      applyTaskFilter(box, filter);
    });
    box.querySelectorAll(".tb-chip").forEach((b) => b.onclick = () => {
      state.taskFilter = b.dataset.filter;
      box.querySelectorAll(".tb-chip").forEach((x) => x.classList.toggle("active", x === b));
      applyTaskFilter(box, state.taskFilter);
    });
    box.querySelectorAll(".tb-more").forEach((b) => b.onclick = () => {
      const body = b.previousElementSibling;
      const open = body.classList.toggle("clamp");
      b.textContent = open ? "More" : "Less";
    });
    // Links in tasks.md are relative to core/: open knowledgebase files in the Files view.
    box.querySelectorAll("a[href]").forEach((a) => {
      const href = a.getAttribute("href") || "";
      if (/^(https?:|mailto:|#)/i.test(href)) { a.target = "_blank"; a.rel = "noopener"; return; }
      a.onclick = (e) => {
        e.preventDefault();
        const parts = ("core/" + href.split("#")[0]).split("/");
        const out = [];
        for (const p of parts) { if (p === "..") out.pop(); else if (p && p !== ".") out.push(p); }
        openWorkspaceFile(out.join("/"), "kb");
      };
    });
  }
  function applyTaskFilter(box, filter) {
    box.querySelectorAll(".tb-card").forEach((c) => {
      c.classList.toggle("hidden", filter !== "all" && !c.dataset.statuses.split(" ").includes(filter));
    });
    box.querySelectorAll(".tb-sec").forEach((sec) => {
      const any = [...sec.querySelectorAll(".tb-card")].some((c) => !c.classList.contains("hidden"));
      sec.classList.toggle("hidden", filter !== "all" && !any);
      if (filter !== "all" && any) sec.open = true;
    });
  }

  async function loadTasks() {
    const res = await api("/api/kb/tasks");
    const tbox = $("tasks-body");
    if (res.tasks_board && res.tasks_board.length) renderTaskBoard(tbox, res.tasks_board);
    else tbox.innerHTML = res.tasks_html || `<p class="muted">No tasks found.</p>`;
    const dbox = $("drafts-list");
    if (!res.drafts || !res.drafts.length) {
      dbox.innerHTML = `<p class="muted">No unreviewed drafts.</p>`;
    } else {
      dbox.innerHTML = res.drafts
        .map((d) => `<div class="ws-item"><span><code>${escapeHtml(d.path)}</code></span><button type="button" class="btn ghost sm" data-draft="${escapeHtml(d.path)}">Open</button></div>`)
        .join("");
      dbox.querySelectorAll("[data-draft]").forEach((b) => {
        b.onclick = () => {
          switchTab("kb");
          loadKbPage(b.dataset.draft);
        };
      });
    }
    $("refresh-tasks-btn").onclick = loadTasks;
    $("start-draft-review-btn").onclick = () =>
      launchPreseededChat("Draft review", "Let's run a draft review following core/conventions/drafts.md.", "edit");
  }

  // ------------------------------------------------------------------ Health & Serialized Git

  function renderConcurrencyPill(conc) {
    const pill = $("lock-pill");
    if (!conc) return;
    const n = (conc.active_writes || []).length + (conc.git_busy ? 1 : 0);
    if (n > 0) {
      pill.classList.remove("hidden");
      pill.className = "pill warn";
      pill.textContent = conc.git_busy ? "git busy" : `${n} active write(s)`;
    } else {
      pill.classList.add("hidden");
    }
  }

  function renderGitStatus(g, conc) {
    renderConcurrencyPill(conc);
    const pill = $("git-pill");
    if (!g || g.error) {
      pill.textContent = "git: ?";
      return;
    }
    const dirty = (g.modified || []).length + (g.staged || []).length + (g.untracked || []).length;
    pill.textContent = `${g.branch} · ${dirty ? dirty + " dirty" : "clean"}`;
    pill.className = "pill desktop-only " + (dirty ? "warn" : "ok");

    const remotes = g.remotes && Object.keys(g.remotes).length ? Object.entries(g.remotes).map(([k, v]) => `${k}: ${v}`).join(", ") : "none (local-only)";
    $("git-details").innerHTML = `
      <div><strong>Branch:</strong> ${escapeHtml(g.branch)} @ ${escapeHtml(g.head)}</div>
      <div><strong>Last:</strong> ${escapeHtml(g.last_commit)}</div>
      <div><strong>Remote:</strong> ${escapeHtml(remotes)}</div>
      <div><strong>Ahead/Behind:</strong> +${g.ahead || 0} / -${g.behind || 0}</div>
      <div><strong>Changes:</strong> staged=${(g.staged || []).length}, modified=${(g.modified || []).length}, untracked=${(g.untracked || []).length}</div>
    `;
  }

  async function refreshGitOnly() {
    const res = await api("/api/git/status");
    renderGitStatus(res.git, res.concurrency);
  }

  function renderHealthReport(rep) {
    const dot = $("health-dot");
    const metricsBox = $("health-metrics");
    const listBox = $("health-findings");
    if (!rep) {
      dot.className = "dot";
      metricsBox.innerHTML = `<p class="muted">No health scan run yet. Click "Run Audit" (zero LLM tokens).</p>`;
      listBox.innerHTML = "";
      return;
    }
    dot.className = "dot " + (rep.status || "");
    const tb = (rep.metrics && rep.metrics.token_budget) || {};
    const st = (rep.metrics && rep.metrics.structure) || {};
    const fr = (rep.metrics && rep.metrics.freshness) || {};
    metricsBox.innerHTML = `
      <div class="metric"><div class="metric-val">${escapeHtml((rep.status || "?").toUpperCase())}</div><div class="metric-lbl">Overall status</div></div>
      <div class="metric"><div class="metric-val">~${tb.always_loaded_est_tokens || 0}</div><div class="metric-lbl">Always-loaded tokens</div></div>
      <div class="metric"><div class="metric-val">${st.integrity_errors || 0}</div><div class="metric-lbl">Integrity errors</div></div>
      <div class="metric"><div class="metric-val">${fr.draft_count || 0} / ${fr.provisional_count || 0}</div><div class="metric-lbl">Drafts / Provisional</div></div>
    `;
    const findings = rep.findings || [];
    if (!findings.length) {
      listBox.innerHTML = `<div class="alert ok">All health checks clean.</div>`;
      return;
    }
    listBox.innerHTML = "";
    for (const f of findings) {
      const card = document.createElement("div");
      card.className = `finding ${f.severity}`;
      card.innerHTML = `
        <div>
          <div><strong>[${escapeHtml(f.severity.toUpperCase())}]</strong> <span class="muted">${escapeHtml(f.category)}</span> ${f.path ? `<code>${escapeHtml(f.path)}</code>` : ""}</div>
          <div class="small">${escapeHtml(f.message)}</div>
        </div>
        <button type="button" class="btn ghost sm">Fix with agent</button>
      `;
      card.querySelector("button").onclick = () => {
        launchPreseededChat(
          `Fix ${f.category} finding`,
          `Fix this KB health finding reported by kb_health.py:\n- Severity: ${f.severity}\n- Category: ${f.category}\n- Path: ${f.path || "(repo)"}\n- Details: ${f.message}\n\nInspect the relevant file(s), apply a clean minimal fix following KB conventions, and run integrity_check.py.`,
          "edit",
          f.path || ""
        );
      };
      listBox.appendChild(card);
    }
  }

  function wireHealthAndGit() {
    $("run-health-btn").onclick = async () => {
      const btn = $("run-health-btn");
      setButtonLoading(btn, true, "Scanning...");
      try {
        const res = await api("/api/health/run?quick=true", { method: "POST" });
        renderHealthReport(res.report);
      } finally {
        setButtonLoading(btn, false);
      }
    };

    $("git-refresh-btn").onclick = refreshGitOnly;

    const showGitOut = (r) => {
      const pre = $("git-output");
      pre.classList.remove("hidden");
      pre.textContent = [r.stdout, r.stderr].filter(Boolean).join("\n") || (r.ok ? "OK" : "Failed");
    };

    $("git-pull-btn").onclick = async () => {
      const res = await api("/api/git/pull", { method: "POST" });
      showGitOut(res.result);
      renderGitStatus(res.git);
    };

    $("git-commit-form").onsubmit = async (e) => {
      e.preventDefault();
      const msg = $("git-commit-msg").value.trim();
      if (!msg) return;
      const res = await api("/api/git/commit", { method: "POST", body: JSON.stringify({ message: msg, all: true }) });
      showGitOut(res.result);
      renderGitStatus(res.git);
      if (res.result.ok) $("git-commit-msg").value = "";
    };

    $("git-push-confirm").onchange = (e) => {
      $("git-push-btn").disabled = !e.target.checked;
    };

    $("git-push-btn").onclick = async () => {
      if (!$("git-push-confirm").checked) return;
      const res = await api("/api/git/push", { method: "POST", body: JSON.stringify({ confirm: true }) });
      showGitOut(res.result);
      renderGitStatus(res.git);
      $("git-push-confirm").checked = false;
      $("git-push-btn").disabled = true;
    };
  }

  // ------------------------------------------------------------------ Settings & Adapters

  function normalizeHexColor(value) {
    let s = String(value || "").trim().toLowerCase();
    if (!s) return "";
    if (!s.startsWith("#")) s = "#" + s;
    if (/^#[0-9a-f]{3}$/.test(s)) s = "#" + [...s.slice(1)].map((c) => c + c).join("");
    return /^#[0-9a-f]{6}$/.test(s) ? s : null;
  }

  function renderAppearanceState() {
    const dyn = $("settings-dynamic-themes");
    if (!dyn) return;
    const ap = state.appearance || { dynamic_themes: true, custom_color: "" };
    dyn.checked = ap.dynamic_themes !== false;
    const th = window.KBTheme;
    const coreAccent = th ? th.defaultAccent() : "#00e5ff";
    const custom = /^#[0-9a-f]{6}$/i.test(ap.custom_color || "") ? ap.custom_color.toLowerCase() : "";
    const colorInput = $("settings-custom-color");
    if (colorInput) colorInput.value = custom || coreAccent;
    const hexInput = $("settings-custom-color-hex");
    if (hexInput && document.activeElement !== hexInput) hexInput.value = custom;
    const clearBtn = $("settings-custom-color-clear");
    if (clearBtn) clearBtn.disabled = !custom;

    const palette = $("settings-theme-palette");
    if (palette) {
      const themes = th ? th.catalog() : (state.themes || []);
      const sig = themes.map((t) => `${t.id}:${t.accent}`).join(",");
      if (palette.dataset.sig !== sig) {
        palette.innerHTML = "";
        for (const t of themes) {
          const sw = document.createElement("div");
          sw.className = "theme-swatch";
          sw.title = t.label || t.id;
          const dot = document.createElement("span");
          dot.className = "theme-swatch-dot";
          dot.style.setProperty("--swatch", /^#[0-9a-f]{6}$/i.test(t.accent || "") ? t.accent : coreAccent);
          const label = document.createElement("span");
          label.textContent = t.label || t.id;
          sw.append(dot, label);
          palette.appendChild(sw);
        }
        palette.dataset.sig = sig;
      }
    }

    const cur = th ? th.current() : null;
    if (cur) {
      const labelEl = $("settings-theme-label");
      if (labelEl) labelEl.textContent = cur.label;
      const pill = $("settings-theme-pill");
      if (pill) pill.textContent = cur.effective === "custom" ? "Custom" : (cur.dynamic ? "Dynamic" : "Default");
      const mode = $("settings-theme-mode");
      if (mode) {
        mode.textContent = cur.custom
          ? "Custom accent · overrides dynamic colors"
          : (cur.dynamic ? "Following the task domain" : "Dynamic colors off · default cyan");
      }
      const intro = $("settings-intro-theme");
      if (intro) intro.textContent = cur.label;
      const curDot = document.querySelector("#appearance-card .appearance-current-dot");
      if (curDot) curDot.style.background = cur.accent;
    }
  }

  async function saveAppearance(next, message = "") {
    const res = await api("/api/settings/appearance", {
      method: "POST",
      body: JSON.stringify({
        dynamic_themes: next.dynamic_themes !== false,
        custom_color: next.custom_color || "",
      }),
    });
    state.appearance = res.appearance || {
      dynamic_themes: next.dynamic_themes !== false,
      custom_color: next.custom_color || "",
    };
    if (state.config) state.config.appearance = state.appearance;
    if (window.KBTheme) window.KBTheme.setAppearance(state.appearance);
    renderAppearanceState();
    const status = $("settings-appearance-status");
    if (status) status.textContent = message;
    return state.appearance;
  }

  function renderSettingsPanel() {
    renderAppearanceState();
    const persona = (state.config && state.config.persona) || {};
    $("settings-agent-name").value = persona.name || "";
    $("settings-agent-aliases").value = (persona.aliases || []).join(", ");

    const acfg = (state.config && state.config.adapters) || {};
    $("settings-auto-select").checked = acfg.auto_select !== false;

    const mcfg = (state.config && state.config.maintenance) || {};
    if ($("settings-auto-resume")) $("settings-auto-resume").checked = mcfg.auto_resume_on_quota_refresh !== false;
    if ($("settings-parallel")) {
      $("settings-parallel").checked = mcfg.parallel_writes !== false;
      $("settings-parallel").onchange = async (e) => {
        try {
          await api("/api/settings/parallel", { method: "POST", body: JSON.stringify({ enabled: e.target.checked }) });
          mcfg.parallel_writes = e.target.checked;
          showToast(e.target.checked ? "Parallel chats on: chats claim files as they edit them." : "Parallel chats off: one writing chat per workspace.", "ok");
        } catch (ex) {
          e.target.checked = !e.target.checked;
          showToast(ex.message, "err");
        }
      };
    }
    if ($("settings-auto-resume-max")) $("settings-auto-resume-max").value = String(mcfg.auto_resume_max_attempts || 4);
    renderResumeQueue();

    const enabled = acfg.enabled || [];
    renderAdapterCheckboxes($("settings-adapters-list"), state.adapters, enabled, false);

    const wsBox = $("workspaces-list");
    wsBox.innerHTML = (state.config.workspaces || [])
      .map((w) => `<div class="ws-item"><div><strong>${escapeHtml(w.name)}</strong><div class="muted small"><code>${escapeHtml(w.path)}</code></div></div><span class="pill">${w.is_kb ? "KB" : "workspace"}</span></div>`)
      .join("");

    const totpBox = $("totp-section");
    if (state.config.auth.totp_enabled) {
      totpBox.innerHTML = `<p class="pill ok">TOTP 2FA: ENABLED</p><div class="inline-form"><input id="disable-totp-pw" type="password" placeholder="Current password to disable TOTP" /><button id="disable-totp-btn" type="button" class="btn danger sm">Disable TOTP</button></div>`;
      $("disable-totp-btn").onclick = async () => {
        try {
          await api("/api/auth/totp/disable", {
            method: "POST",
            body: JSON.stringify({ password: $("disable-totp-pw").value }),
          });
          await refreshBootstrap();
        } catch (ex) {
          showToast(ex.message, "err");
        }
      };
    } else {
      totpBox.innerHTML = `
        <p class="pill">TOTP 2FA: OFF</p>
        <div class="btn-row"><button id="begin-totp-btn" type="button" class="btn primary sm">Enable TOTP 2FA</button></div>
        <div id="totp-enroll" class="hidden" style="margin-top:10px"></div>
      `;
      $("begin-totp-btn").onclick = async () => {
        try {
          const res = await api("/api/auth/totp/begin", { method: "POST" });
          const box = $("totp-enroll");
          box.classList.remove("hidden");
          const qrHtml = res.qr_data_uri
            ? `<div class="qr-frame"><img src="${res.qr_data_uri}" alt="Scan TOTP QR code" /></div>`
            : "";
          box.innerHTML = `
            <div class="qr-panel">
              ${qrHtml}
              <div class="qr-meta">
                <div class="muted small">Scan with Authy, Apple Passwords, or KeePassXC, or enter manually:</div>
                <code>${escapeHtml(res.secret)}</code>
              </div>
            </div>
            <div class="stack-form">
              <input id="totp-verify-pw" type="password" placeholder="Current master password" />
              <input id="totp-verify-code" type="text" inputmode="numeric" placeholder="Enter 6-digit code to verify" />
              <button id="totp-verify-btn" type="button" class="btn primary sm">Confirm TOTP</button>
            </div>
          `;
          $("totp-verify-btn").onclick = async () => {
            try {
              await api("/api/auth/totp/confirm", {
                method: "POST",
                body: JSON.stringify({
                  password: $("totp-verify-pw").value,
                  code: $("totp-verify-code").value.trim(),
                }),
              });
              await refreshBootstrap();
            } catch (ex) {
              showToast(ex.message, "err");
            }
          };
        } catch (ex) {
          showToast(ex.message, "err");
        }
      };
    }

    if (state.lastSystemStatus) {
      renderInteractiveSystemCards("settings-system-cards", state.lastSystemStatus);
    }
  }

  function wireSettings() {
    if ($("settings-dynamic-themes")) {
      $("settings-dynamic-themes").onchange = async (e) => {
        const prev = state.appearance;
        const next = Object.assign({}, state.appearance, { dynamic_themes: e.target.checked });
        try {
          await saveAppearance(next, e.target.checked ? "Dynamic domain colors on." : "Dynamic colors off: chats keep the default cyan.");
          showToast(e.target.checked ? "Dynamic domain colors enabled." : "Dynamic colors disabled: default cyan.", "ok", 2400);
        } catch (ex) {
          state.appearance = prev;
          if (window.KBTheme) window.KBTheme.setAppearance(prev);
          renderAppearanceState();
          showToast(ex.message, "err", 4000);
        }
      };
      const colorInput = $("settings-custom-color");
      const hexInput = $("settings-custom-color-hex");
      const clearBtn = $("settings-custom-color-clear");
      if (colorInput) {
        colorInput.oninput = () => {
          if (hexInput) hexInput.value = colorInput.value.toLowerCase();
        };
        colorInput.onchange = async () => {
          try {
            await saveAppearance(Object.assign({}, state.appearance, { custom_color: colorInput.value.toLowerCase() }), "Custom accent saved for every chat.");
            showToast("Custom accent applied.", "ok", 2200);
          } catch (ex) {
            renderAppearanceState();
            showToast(ex.message, "err", 4000);
          }
        };
      }
      if (hexInput) {
        hexInput.onchange = async () => {
          const raw = hexInput.value.trim();
          if (!raw) {
            try {
              await saveAppearance(Object.assign({}, state.appearance, { custom_color: "" }), "Custom accent cleared: using the default color.");
            } catch (ex) { showToast(ex.message, "err", 4000); }
            renderAppearanceState();
            return;
          }
          const normalized = normalizeHexColor(raw);
          if (!normalized) {
            showToast("Enter a hex color like #4da3ff.", "err", 3200);
            renderAppearanceState();
            return;
          }
          try {
            await saveAppearance(Object.assign({}, state.appearance, { custom_color: normalized }), "Custom accent saved for every chat.");
            showToast("Custom accent applied.", "ok", 2200);
          } catch (ex) {
            renderAppearanceState();
            showToast(ex.message, "err", 4000);
          }
        };
      }
      if (clearBtn) {
        clearBtn.onclick = async () => {
          try {
            await saveAppearance(Object.assign({}, state.appearance, { custom_color: "" }), "Custom accent cleared: using the default color.");
            showToast("Custom accent cleared.", "ok", 2200);
          } catch (ex) {
            renderAppearanceState();
            showToast(ex.message, "err", 4000);
          }
        };
      }
    }

    $("settings-auto-select").onchange = async (e) => {
      const enabled = (state.config && state.config.adapters && state.config.adapters.enabled) || [];
      try {
        await api("/api/settings/adapters", {
          method: "POST",
          body: JSON.stringify({ enabled, auto_select: e.target.checked }),
        });
        if (state.config && state.config.adapters) state.config.adapters.auto_select = e.target.checked;
        showToast(e.target.checked ? "Auto-select best model enabled." : "Auto-select disabled (manual default).", "ok", 2500);
      } catch (ex) {
        showToast(ex.message, "err");
      }
    };

    if ($("save-auto-resume-btn")) {
      $("save-auto-resume-btn").onclick = async () => {
        const btn = $("save-auto-resume-btn");
        setButtonLoading(btn, true, "Saving...");
        try {
          const enabled = $("settings-auto-resume").checked;
          const maxAttempts = Math.max(1, Math.min(10, parseInt($("settings-auto-resume-max").value, 10) || 4));
          const res = await api("/api/settings/auto-resume", {
            method: "POST",
            body: JSON.stringify({ enabled, max_attempts: maxAttempts, fallback: !!($("settings-quota-fallback") && $("settings-quota-fallback").checked) }),
          });
          if (state.config) state.config.maintenance = res.maintenance;
          showToast(enabled ? `Auto-resume enabled (max ${maxAttempts} attempts).` : "Auto-resume disabled.", "ok", 3000);
        } catch (ex) {
          showToast(ex.message, "err", 4000);
        } finally {
          setButtonLoading(btn, false);
        }
      };
    }
    if ($("refresh-resume-queue-btn")) {
      $("refresh-resume-queue-btn").onclick = async () => {
        try {
          await refreshResumeQueue();
          showToast("Auto-resume queue refreshed.", "ok", 1800);
        } catch (ex) {
          showToast(ex.message, "err");
        }
      };
    }

    if ($("backup-export-btn")) {
      $("backup-export-btn").onclick = async () => {
        const btn = $("backup-export-btn");
        setButtonLoading(btn, true, "Exporting...");
        try {
          const resp = await fetch("/api/backup/export", {
            method: "POST",
            credentials: "same-origin",
            headers: {
              "Content-Type": "application/json",
              "X-CSRF-Token": state.csrf || "",
            },
            body: JSON.stringify({
              include_config: !!($("exp-inc-config") && $("exp-inc-config").checked),
              include_voice_keys: !!($("exp-inc-voice") && $("exp-inc-voice").checked),
              include_kb: !!($("exp-inc-kb") && $("exp-inc-kb").checked),
            }),
          });
          if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            throw new Error(err.detail || `Export failed (${resp.status})`);
          }
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `kb-backup-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.tar.gz`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          URL.revokeObjectURL(url);
          showToast("Full KB backup downloaded!", "ok");
        } catch (ex) {
          showToast(ex.message, "err", 6000);
        } finally {
          setButtonLoading(btn, false);
        }
      };
    }
    if ($("backup-import-btn")) {
      $("backup-import-btn").onclick = async () => {
        const inp = $("backup-import-file");
        const out = $("backup-import-result");
        const file = inp && inp.files && inp.files[0];
        if (!file) { showToast("Choose a .tar.gz backup file first.", "err"); return; }
        const btn = $("backup-import-btn");
        setButtonLoading(btn, true, "Importing...");
        out.innerHTML = "";
        try {
          const resp = await fetch("/api/backup/import", {
            method: "POST",
            credentials: "same-origin",
            headers: {
              "Content-Type": "application/gzip",
              "X-CSRF-Token": state.csrf || "",
            },
            body: await file.arrayBuffer(),
          });
          const res = await resp.json();
          if (!resp.ok) throw new Error(res.detail || `Import failed (${resp.status})`);
          if (res.config) state.config = res.config;
          showToast(`Imported ${res.restored_config_files} config & ${res.restored_kb_files} KB files!`, "ok");
          renderImportSummary(out, res, false);
        } catch (ex) {
          out.innerHTML = `<div class="alert err">${escapeHtml(ex.message)}</div>`;
        } finally {
          setButtonLoading(btn, false);
        }
      };
    }

    $("save-persona-btn").onclick = async () => {
      const btn = $("save-persona-btn");
      setButtonLoading(btn, true, "Saving...");
      try {
        const name = $("settings-agent-name").value.trim();
        const aliases = $("settings-agent-aliases").value.split(",").map((s) => s.trim()).filter(Boolean);
        await api("/api/settings/persona", { method: "POST", body: JSON.stringify({ name, aliases }) });
        const msg = $("settings-persona-msg");
        msg.textContent = name
          ? `Saved! All agents will now recognize "${name}" (and synced to core/state.md).`
          : "Cleared custom agent name.";
        msg.classList.remove("hidden");
        showToast(name ? `Renamed agents to "${name}"` : "Cleared custom agent name.", "ok");
        await refreshBootstrap();
      } catch (ex) {
        showToast(ex.message, "err");
      } finally {
        setButtonLoading(btn, false);
      }
    };

    $("save-adapters-btn").onclick = async () => {
      const enabled = Array.from($("settings-adapters-list").querySelectorAll("input:checked")).map((i) => i.value);
      const note = $("settings-other-note").value.trim();
      await api("/api/settings/adapters", {
        method: "POST",
        body: JSON.stringify({
          enabled,
          auto_select: $("settings-auto-select").checked,
          custom_adapter_note: note,
        }),
      });
      const msg = $("settings-adapters-msg");
      msg.textContent = "Adapter settings saved.";
      msg.classList.remove("hidden");
      await refreshBootstrap();
    };

    $("build-custom-adapter-btn").onclick = () => {
      const note = $("settings-other-note").value.trim() || "Describe the CLI/API adapter I want to add.";
      launchPreseededChat(
        "Build custom adapter",
        `Read \`core/harness/adapters/README.md\` and \`core/harness/adapters/base.py\`, then implement a new pluggable adapter for:\n\n${note}\n\nRegister its file in \`core/harness/adapters/README.md\`, verify it compiles and passes \`integrity_check.py\`.`,
        "edit",
        "core/harness/adapters"
      );
    };

    $("add-workspace-form").onsubmit = async (e) => {
      e.preventDefault();
      const msg = $("ws-msg");
      msg.classList.add("hidden");
      try {
        await api("/api/workspaces", {
          method: "POST",
          body: JSON.stringify({
            name: $("ws-name").value.trim(),
            path: $("ws-path").value.trim(),
            create_under_app_workspace: $("ws-create").checked,
          }),
        });
        $("ws-name").value = "";
        $("ws-path").value = "";
        msg.className = "alert ok";
        msg.textContent = "Workspace added.";
        msg.classList.remove("hidden");
        await refreshBootstrap();
      } catch (ex) {
        msg.className = "alert err";
        msg.textContent = ex.message;
        msg.classList.remove("hidden");
      }
    };

    $("logout-all-btn").onclick = async () => {
      if (!confirm("Invalidate every active browser session across all devices?")) return;
      await api("/api/auth/logout-all", { method: "POST" });
      location.reload();
    };
  }

  boot().catch((err) => {
    hideBootLoader();
    document.body.innerHTML = `<div class="auth-shell"><div class="auth-card"><div class="brand-lg">KB<span class="slash">//</span> ERROR</div><p class="alert err">${escapeHtml(err.message)}</p></div></div>`;
  });
})();
