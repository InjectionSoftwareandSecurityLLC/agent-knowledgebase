/* KB// KB Assistant voice — talk to your harness chats over LiveKit, on the engine you pick.
 *
 * Engines (the card's switch; the server sets up and starts the chosen one, stops the other):
 *   Local — LiveKit server on this host, Whisper speech-to-text, and system voice. Signaling goes
 *           through this harness (wss://<this host>/lk), so it works wherever the harness does.
 *   Cloud — LiveKit Cloud, the ElevenLabs voice, and optionally Gemini for general questions
 *           (self-contained questions skip the chat).
 * Both work the same: what you say goes to the chat in the picker ("+ New chat" starts one on
 * your first request), and spoken commands — "next chat", "new chat in plan mode", "switch to
 * the shop chat", "which chat" — move the picker. The worker asks this page to do that over the
 * `kb.control` RPC, because this page owns the picker.
 *
 * Every voice entry point uses this: the Voice view's Talk button, the wake word, the composer
 * mic (talks to the chat on screen), Alt+L. Alt+[ / Alt+] switch chats; "+ New ▾" (sessions
 * drawer) and the picker's "change" open the new-chat launcher (model + plan/edit/auto).
 * Server side: core/harness/live_api.py. Worker: core/harness/livekit_agent/.
 */
(function (global) {
  "use strict";

  const LK = () => global.LivekitClient;
  const LK_SRC = "/static/vendor/livekit/livekit-client.umd.js?v=2.26.3";
  let lkLoading = null;
  // livekit-client (640 KB) loads on first use, not with every page.
  function loadLK() {
    if (LK()) return Promise.resolve(LK());
    if (!lkLoading) {
      lkLoading = new Promise((resolve, reject) => {
        const el = document.createElement("script");
        el.src = LK_SRC;
        el.onload = () => (LK() ? resolve(LK()) : reject(new Error("the LiveKit client didn't start")));
        el.onerror = () => { lkLoading = null; el.remove(); reject(new Error("LiveKit client missing: run .venv/bin/python -m core.harness.voice_assets")); };
        document.head.appendChild(el);
      });
    }
    return lkLoading;
  }
  // One microphone for the whole page: opened once (one permission prompt), shared by calls and
  // the wake word as clones, and only DISABLED between uses (the browser shows it as paused and
  // releases the device, but the grant stays: Firefox re-asks whenever every stream from a grant
  // has been stopped, unless "Remember this decision" was ticked).
  const MIC_CONSTRAINTS = { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 };
  const KBMic = global.KBMic = global.KBMic || {
    stream: null, opening: null, renewing: null, users: new Set(), opens: 0, renews: 0, renewedAt: 0,
    live() { const t = this.stream && this.stream.getAudioTracks()[0]; return !!t && t.readyState === "live"; },
    // Reopen the device when the stream has genuinely gone bad (ended, pegged, or dead-silent).
    // Stop the old capture FIRST and pause briefly so macOS CoreAudio / Firefox cubeb cleanly
    // releases USB microphones (e.g. Logitech C920) before opening the new stream; overlapping
    // two captures on the same USB mic and then stopping the old one leaves the new stream dead.
    renew(why) {
      if (this.renewing) return this.renewing;
      const old = this.stream;
      this.stream = null;
      if (old) old.getTracks().forEach((t) => { try { t.stop(); } catch { /* gone */ } });
      let timedOut = false;
      const p = new Promise((resolve, reject) => {
        const timer = setTimeout(() => { timedOut = true; reject(new Error("mic renew timed out")); }, 5000);
        setTimeout(() => {
          if (timedOut) return;
          navigator.mediaDevices.getUserMedia({ audio: MIC_CONSTRAINTS }).then((s) => {
            clearTimeout(timer);
            if (timedOut) { s.getTracks().forEach((t) => { try { t.stop(); } catch { /* gone */ } }); return; }
            this.stream = s; this.opens++; this.renews++; this.renewedAt = Date.now();
            s.getAudioTracks().forEach((x) => { x.enabled = false; });  // clone() enables it
            if (global.HermesLive && global.HermesLive._log) global.HermesLive._log("mic-renewed", { why: why || "", n: this.renews });
            resolve(s);
          }, (err) => {
            clearTimeout(timer);
            if (!timedOut) reject(err);
          });
        }, old ? 150 : 0);
      }).finally(() => { this.renewing = null; });
      this.renewing = p;
      return p;
    },
    async clone() {
      if (this.renewing) { try { await this.renewing; } catch { /* reopen below */ } }
      if (!this.live()) {
        if (!this.opening) {
          this.opening = navigator.mediaDevices.getUserMedia({ audio: MIC_CONSTRAINTS })
            .then((s) => { this.stream = s; this.opens++; return s; })
            .finally(() => { this.opening = null; });
        }
        await this.opening;
      }
      const src = this.stream.getAudioTracks()[0];
      src.enabled = true;
      const t = src.clone();
      this.users.add(t);
      return t;
    },
    release(t) {
      if (t) { try { t.stop(); } catch { /* gone */ } this.users.delete(t); }
      for (const u of [...this.users]) if (u.readyState === "ended") this.users.delete(u);
      if (!this.users.size && this.stream) this.stream.getAudioTracks().forEach((x) => { x.enabled = false; });
    },
  };
  const A = () => global.KBApp || {};
  // The assistant's name is the maintainer's choice (Settings > persona); "KB assistant" if unset.
  const NAME = () => (A().agentName && A().agentName()) || "KB assistant";
  const V = () => global.HermesVoice || {};
  const MODES = [["plan", "Plan"], ["edit", "Edit"], ["auto", "Auto"]];
  const ENGINES = {
    local: { name: "Local", parts: ["System voice", "Whisper", "this host"] },
    cloud: { name: "Cloud", parts: ["ElevenLabs voice", "Gemini", "LiveKit Cloud"] },
  };
  const ENGINE_KEY = "kb.live.engine";        // this browser's current engine (the default lives on the server)
  const CLOUD_FAIL_KEY = "kb.live.cloudRoomFail";  // when LiveKit Cloud's media last failed here
  const CLOUD_FAIL_MS = 6 * 3600 * 1000;
  const ROUTE_DEADLINE_MS = 8000;
  const PEGGED_LEVEL = 0.97, PEGGED_TICKS = 10;  // the call meter ticks every 200 ms
  const STATE_TEXT = {
    connecting: "Opening the line…", initializing: "Summoning {n}…", listening: "Listening…",
    thinking: "{n} is contemplating…", speaking: "{n} speaks…", idle: "Connected",
  };
  const ORB_STATE = { initializing: "awaiting", listening: "listening", thinking: "thinking", speaking: "speaking" };
  const IDLE_HANGUP_S = 15;  // one-request calls: nothing said this long after KB Assistant is ready -> hang up
  const STAGE_TIMEOUT_MS = 6500;  // safety reveal if KB Assistant takes unusually long to start speaking
  const stayOn = () => { const p = V().prefs ? V().prefs() : {}; return !!p.stayOn; };
  const CALL_KEY = "kb.live.call";  // localStorage heartbeat: other tabs pause their wake word

  const lsGet = (k) => { try { return localStorage.getItem(k) || ""; } catch { return ""; } };
  const lsSet = (k, v) => { try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k); } catch { /* private mode */ } };
  const defaultFacing = () => {
    const saved = lsGet("kb.live.facing");
    if (saved === "user" || saved === "environment") return saved;
    const ua = (global.navigator && global.navigator.userAgent) || "";
    const mobile = /Android|iPhone|iPad|iPod|Mobile/i.test(ua)
      || !!(global.matchMedia && global.matchMedia("(pointer: coarse)").matches);
    return mobile ? "environment" : "user";
  };

  const st = {
    status: null, launch: { adapter: "auto", model: "auto", mode: "edit" },
    items: [{ id: "", isNew: true }], idx: 0,
    camera: false, facing: defaultFacing(),
    camTrack: null, camBusy: false, micOn: true,
    room: null, connecting: false, agentState: "", liveSid: "", audioBlocked: false,
    lines: [], past: [], segs: new Map(), cardVisible: false, wakeWas: null, busy: false,
    attempt: 0, problem: "", micLevel: 0, meter: 0, beat: 0, micRecoveries: 0, poll: 0,
    readyChimed: false, idleSince: 0, greetingBusy: false, greetingDraft: null,
    textBusy: false,
    stagedCards: [], stageTimer: 0, speakingCardId: "", expandedCards: new Set(), freshCards: new Set(),
  };

  const $ = (sel, root) => (root || document).querySelector(sel);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const api = (url, opts) => A().api(url, opts);
  const post = (url, body) => api(url, { method: "POST", body: JSON.stringify(body || {}) });
  const toast = (msg, kind) => { if (A().toast) A().toast(msg, kind || "ok", 4000); else console[kind === "err" ? "error" : "log"](msg); };
  const live = () => !!st.room;
  const defaultEngine = () => (st.status && st.status.engine) || "local";
  const engine = () => (ENGINES[lsGet(ENGINE_KEY)] ? lsGet(ENGINE_KEY) : defaultEngine());
  const general = () => !!(st.status && st.status.general && st.status.general_ready);

  // ------------------------------------------------------------------ chat picker
  function rebuildItems() {
    const keep = (st.items[st.idx] || {}).id;
    // Newest-created first, NOT last-active: chats reorder by activity while they work, and the
    // arrows must not step through a list that shuffles under them.
    const sessions = (A().sessions ? A().sessions() : []).slice()
      .sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")));
    st.items = [{ id: "", isNew: true }, ...sessions];
    const at = keep ? st.items.findIndex((s) => s.id === keep) : 0;
    st.idx = at >= 0 ? at : 0;
  }
  function current() { return st.items[st.idx] || st.items[0]; }
  function followOpenChat() {
    const a = A();
    const sid = a.currentSessionId ? a.currentSessionId() || "" : "";
    if (!sid) return;
    const listed = (a.sessions ? a.sessions() : []).some((s) => s.id === sid);
    // A chat opened the moment it was created may not be in the list yet: follow it once it is,
    // unless you picked another chat in the meantime.
    const late = sid === st.unlisted && listed && !(st.pickedAt > st.openedAt);
    if (sid === st.lastOpen && !late) return;
    if (sid !== st.lastOpen) { st.lastOpen = sid; st.openedAt = Date.now(); }
    st.unlisted = listed ? "" : sid;
    if (live() || st.connecting) return;  // mid-call the target only changes when you say so
    selectSid(sid);
    render();
  }
  function selectSid(sid) {
    rebuildItems();
    const at = sid ? st.items.findIndex((s) => s.id === sid) : 0;
    st.idx = at >= 0 ? at : 0;
  }
  function modelLabel(adapter, model) {
    if (!adapter || adapter === "auto") return "Auto model";
    const a = (A().enabledAdapters ? A().enabledAdapters() : []).find((x) => x.id === adapter);
    const m = a && (a.models || []).find((x) => x.id === model);
    return `${(a && a.display_name) || adapter}${model ? " · " + ((m && m.label) || model.split("/").pop()) : ""}`;
  }
  function modeLabel(mode) { return (MODES.find((m) => m[0] === mode) || MODES[1])[1]; }

  function cycle(delta) {
    const n = st.items.length;
    const next = Math.max(0, Math.min(n - 1, st.idx + delta));
    if (next === st.idx) { bump(delta); return; }
    st.idx = next;
    st.pickedAt = Date.now();
    render();
    if (live()) setTarget(current().id || "");
  }
  function bump(delta) {
    for (const el of document.querySelectorAll(".lv-cycler")) {
      el.classList.remove("lv-bump-l", "lv-bump-r");
      void el.offsetWidth;
      el.classList.add(delta < 0 ? "lv-bump-l" : "lv-bump-r");
    }
  }
  // Point the call at a chat ("" = a new chat, started by the first request). Mid-call this is
  // just an attribute change: no reconnect.
  async function setTarget(sid) {
    st.liveSid = sid || "";
    selectSid(sid);
    logEv("target", { sid: st.liveSid || "new" });
    render();
    if (st.room) {
      try { await st.room.localParticipant.setAttributes({ "kb.session_id": st.liveSid }); }
      catch (e) { toast(`Couldn't switch chats: ${e.message}`, "err"); }
    }
    if (sid && A().focusChat) A().focusChat(sid);
  }
  async function newChat(overrides, select = true) {
    try {
      const s = await A().createSession(Object.assign({ title: "Voice chat" }, overrides || {}));
      if (select) selectSid(s.id);
      render();
      return s;
    } catch (e) { toast(e.message, "err"); return null; }
  }

  // The worker's spoken commands, carried out here (this page owns the picker).
  async function onControl(data) {
    let req = {};
    try { req = JSON.parse(data.payload || "{}"); } catch { /* empty */ }
    logEv("control", { action: req.action });
    const done = () => { const c = current(); return JSON.stringify({ session_id: c.isNew ? "" : c.id, title: c.isNew ? "a new chat" : (c.title || "Untitled chat") }); };
    switch (req.action) {
      case "next": case "prev": {
        rebuildItems();
        const n = st.items.length;
        st.idx = Math.max(0, Math.min(n - 1, st.idx + (req.action === "next" ? 1 : -1)));
        await setTarget(current().id || "");
        return done();
      }
      case "select": await setTarget(req.session_id || ""); return done();
      case "new": {
        const over = {};
        if (req.title) over.title = String(req.title).slice(0, 80);
        if (req.mode) over.mode = req.mode;
        if (req.adapter) over.adapter = req.adapter;
        const shouldFocus = req.focus !== false;
        const s = await newChat(over, shouldFocus);
        if (!s) return JSON.stringify({ error: "create" });
        if (shouldFocus) {
          await setTarget(s.id);
          if (A().focusChat) A().focusChat(s.id);
        }
        return JSON.stringify({ session_id: s.id, title: s.title || over.title || "Voice chat" });
      }
      case "which": return done();
      case "focus": if (req.session_id && A().focusChat) A().focusChat(req.session_id); return JSON.stringify({ ok: true });
      case "toast": if (req.text) toast(String(req.text).slice(0, 140), "info"); return JSON.stringify({ ok: true });
      case "show_card": addScreenCard(req); return JSON.stringify({ ok: true });
      case "general_on": case "general_off": await setGeneral(req.action === "general_on"); return JSON.stringify({ ok: true });
      case "timer": return JSON.stringify(timerControl(req));
      case "history_cleared": st.past = []; st.lines = []; st.segs.clear(); renderTranscript(); return JSON.stringify({ ok: true });
      default: return JSON.stringify({ error: "unknown" });
    }
  }

  // ------------------------------------------------------------------ screen cards (show_on_screen)
  // Structured results KB Assistant sends to the Voice view (links, IPs, CVEs, snippets) so the user can
  // read, click, and copy them without opening the Chat window or hearing raw URLs read aloud.
  // While a live call is still synthesizing its spoken summary, incoming cards stage cleanly and
  // unfold in sync the instant KB Assistant begins speaking (with a "Show now" escape hatch).
  const CARDS_KEY = "kb.voice.cards.v1";
  const CARD_KINDS = {
    search: { label: "SEARCH", icon: "◎" },
    osint:  { label: "INTEL",  icon: "◈" },
    code:   { label: "CODE",   icon: ">_" },
    weather:{ label: "WEATHER",icon: "☀" },
    info:   { label: "BRIEF",  icon: "✦" },
  };
  function loadScreenCards() { try { const c = JSON.parse(localStorage.getItem(CARDS_KEY) || "[]"); return Array.isArray(c) ? c : []; } catch { return []; } }
  function saveScreenCards(list) { try { localStorage.setItem(CARDS_KEY, JSON.stringify(list.slice(0, 10))); } catch { /* private mode */ } renderScreenCards(); }
  function detectCardKind(card) {
    if (card.kind && CARD_KINDS[card.kind]) return card.kind;
    const hay = `${card.title || ""}\n${card.body || ""}`;
    if (/\b(CVE-\d{4}-\d{4,}|RDAP|Shodan|OSINT|WHOIS|DMARC|SPF|ASN|TLS|crt\.sh|DNS\b|PTR\b|\d{1,3}(?:\.\d{1,3}){3})\b/i.test(hay)) return "osint";
    if (/```|^\s*\$\s+\S/m.test(card.body || "")) return "code";
    if (/\b(weather|forecast|humidity|°[FC])\b/i.test(hay)) return "weather";
    if ((card.links && card.links.length) || /\b(search|news|results|links)\b/i.test(card.title || "")) return "search";
    return "info";
  }
  const CARD_PRIORITY = { osint: 5, code: 4, weather: 3, search: 2, info: 1 };
  const COALESCE_MS = 12000;
  function cardRank(kind) { return CARD_PRIORITY[kind] || 1; }
  function normalizeCard(req) {
    const title = String(req.title || "Details").trim().slice(0, 120) || "Details";
    const body = String(req.body || "").trim().slice(0, 4000);
    const kind = String(req.kind || "").trim().toLowerCase().slice(0, 24);
    const links = Array.isArray(req.links)
      ? req.links
          .filter((l) => l && /^https?:\/\//i.test(String(l.url || "")))
          .slice(0, 20)
          .map((l) => ({ label: String(l.label || l.title || l.url).slice(0, 120), url: String(l.url).slice(0, 500) }))
      : [];
    if (!body && !links.length) return null;
    const card = { id: Math.random().toString(36).slice(2, 9), at: Date.now(), title, body, links, kind };
    card.kind = detectCardKind(card);
    return card;
  }
  // Combine multiple cards from the same turn into ONE singular card classified by the
  // highest-specificity category (osint > code > weather > search > info) with deduplicated links.
  function mergeCardGroup(cards) {
    if (!cards || !cards.length) return null;
    if (cards.length === 1) return cards[0];
    // Pick the highest-priority category; prefer its title unless it's generic.
    let best = cards[0];
    for (const c of cards) {
      const kC = detectCardKind(c), kB = detectCardKind(best);
      if (cardRank(kC) > cardRank(kB)) best = c;
      else if (cardRank(kC) === cardRank(kB) && /^search\b|^details$/i.test(best.title || "") && !/^search\b|^details$/i.test(c.title || "")) best = c;
    }
    const mergedKind = detectCardKind(best);
    const bodies = [];
    const seenBody = new Set();
    // Put highest-priority card's body first, then any distinct details from sibling cards.
    const ordered = [best, ...cards.filter((c) => c !== best)];
    for (const c of ordered) {
      const b = String(c.body || "").trim();
      if (!b || seenBody.has(b)) continue;
      seenBody.add(b);
      if (c !== best && c.title && c.title.toLowerCase() !== best.title.toLowerCase() && !/^search:/i.test(c.title)) {
        bodies.push(`**${c.title}**\n${b}`);
      } else {
        bodies.push(b);
      }
    }
    const links = [];
    const seenUrl = new Set();
    for (const c of ordered) {
      for (const l of (c.links || [])) {
        const u = String(l.url || "").trim();
        if (!u || seenUrl.has(u)) continue;
        seenUrl.add(u);
        links.push({ label: String(l.label || u).slice(0, 120), url: u.slice(0, 500) });
        if (links.length >= 20) break;
      }
      if (links.length >= 20) break;
    }
    return {
      id: best.id,
      at: Math.max(...cards.map((c) => c.at || 0)) || Date.now(),
      title: best.title,
      body: bodies.join("\n\n").slice(0, 4000),
      links,
      kind: mergedKind,
    };
  }
  function clearStagedCards() {
    clearTimeout(st.stageTimer);
    st.stageTimer = 0;
    st.stagedCards = [];
  }
  function commitScreenCards(batch, speakingNow) {
    if (!batch || !batch.length) return;
    const single = mergeCardGroup(batch);
    if (!single) return;
    const existing = loadScreenCards();
    // If another card was just committed in the same turn (within COALESCE_MS), merge into it
    // instead of stacking separate search + intel cards for one question.
    const head = existing[0];
    let nextList;
    if (head && Math.abs((single.at || Date.now()) - (head.at || 0)) <= COALESCE_MS) {
      const combined = mergeCardGroup([head, single]);
      combined.id = head.id;
      nextList = [combined, ...existing.slice(1)];
      st.freshCards.add(combined.id);
      if (speakingNow) st.speakingCardId = combined.id;
      setTimeout(() => { st.freshCards.delete(combined.id); }, 900);
    } else {
      nextList = [single, ...existing].slice(0, 10);
      st.freshCards.add(single.id);
      if (speakingNow) st.speakingCardId = single.id;
      setTimeout(() => { st.freshCards.delete(single.id); }, 900);
    }
    saveScreenCards(nextList);
  }
  function revealStagedCards(why) {
    clearTimeout(st.stageTimer);
    st.stageTimer = 0;
    if (!st.stagedCards.length) return;
    const batch = st.stagedCards.splice(0, st.stagedCards.length);
    logEv("show-card-reveal", { n: batch.length, why: why || "" });
    commitScreenCards(batch, live() && (st.agentState === "speaking" || why === "speaking" || why === "transcript"));
  }
  function addScreenCard(req) {
    const card = normalizeCard(req);
    if (!card) return;
    logEv("show-card", { links: card.links.length, chars: card.body.length, kind: card.kind, staged: !!(live() && st.agentState !== "speaking") });
    if (live() && st.agentState !== "speaking") {
      st.stagedCards.push(card);
      clearTimeout(st.stageTimer);
      st.stageTimer = setTimeout(() => revealStagedCards("timeout"), STAGE_TIMEOUT_MS);
      renderScreenCards();
      return;
    }
    commitScreenCards([card], live() && st.agentState === "speaking");
  }
  function removeScreenCard(id) {
    if (st.speakingCardId === id) st.speakingCardId = "";
    st.expandedCards.delete(id);
    saveScreenCards(loadScreenCards().filter((c) => c.id !== id));
  }
  function clearScreenCards() {
    clearStagedCards();
    st.speakingCardId = "";
    st.expandedCards.clear();
    saveScreenCards([]);
  }
  function cardPlainText(c) {
    const parts = [c.title];
    if (c.body) parts.push(c.body);
    if (c.links && c.links.length) parts.push(c.links.map((l) => (l.label && l.label !== l.url ? `${l.label}: ${l.url}` : l.url)).join("\n"));
    return parts.join("\n\n");
  }
  function formatInlineRich(raw) {
    // Safe inline formatting on already-escaped text: inline code, bold, URLs, CVE/IP copyable pills.
    const tokens = [];
    const stash = (html) => { tokens.push(html); return `\u0000T${tokens.length - 1}\u0000`; };
    let s = esc(raw);
    s = s.replace(/`([^`\n]{1,120})`/g, (_, code) => stash(`<button type="button" class="lv-pill-copy" data-copy="${code}" title="Click to copy">${code}</button>`));
    s = s.replace(/\bhttps?:\/\/[^\s<>"')]+/gi, (u) => {
      const clean = u.replace(/[.,;:!?]+$/, "");
      const trail = u.slice(clean.length);
      return stash(`<a class="lv-inline-link" href="${clean}" target="_blank" rel="noopener noreferrer">${clean}</a>`) + trail;
    });
    s = s.replace(/\b(CVE-\d{4}-\d{4,7})\b/gi, (m) => stash(`<button type="button" class="lv-pill-copy lv-pill-cve" data-copy="${m.toUpperCase()}" title="Copy ${m.toUpperCase()}">${m.toUpperCase()}</button>`));
    s = s.replace(/\b((?:\d{1,3}\.){3}\d{1,3}(?:\/\d{1,2})?)\b/g, (m) => {
      const octs = m.split("/")[0].split(".").map(Number);
      if (octs.some((n) => n > 255)) return m;
      return stash(`<button type="button" class="lv-pill-copy lv-pill-ip" data-copy="${m}" title="Copy ${m}">${m}</button>`);
    });
    s = s.replace(/\*\*([^*\n]{1,160})\*\*/g, "<strong>$1</strong>");
    return s.replace(/\u0000T(\d+)\u0000/g, (_, i) => tokens[Number(i)] || "");
  }
  function formatCardBody(body) {
    if (!body) return "";
    const out = [];
    const blocks = String(body).split(/(```[\s\S]*?```)/g);
    for (const blk of blocks) {
      if (!blk) continue;
      if (blk.startsWith("```") && blk.endsWith("```") && blk.length >= 6) {
        const inner = blk.slice(3, -3).replace(/^[a-zA-Z0-9_+-]*\n/, "").trim();
        if (inner) {
          out.push(`<div class="lv-drop-code"><pre><code>${esc(inner)}</code></pre><button type="button" class="btn ghost xs lv-code-copy" data-copy="${esc(inner)}">Copy</button></div>`);
        }
        continue;
      }
      const lines = blk.split(/\r?\n/);
      let i = 0;
      while (i < lines.length) {
        const ln = lines[i].trim();
        if (!ln) { i++; continue; }
        // Key: Value metadata block (at least 1 line like "Registrar: Cloudflare" or "IP: 1.1.1.1")
        const kvMatch = (s) => /^([A-Za-z][A-Za-z0-9 /_-]{1,26}):\s+(.+)$/.exec(s);
        if (kvMatch(ln) && !/^https?:/i.test(ln)) {
          const pairs = [];
          while (i < lines.length) {
            const t = lines[i].trim();
            const m = t && !/^https?:/i.test(t) ? kvMatch(t) : null;
            if (!m) break;
            pairs.push([m[1].trim(), m[2].trim()]);
            i++;
          }
          if (pairs.length >= 2 || (pairs.length === 1 && pairs[0][0].length <= 18)) {
            out.push(`<dl class="lv-drop-kv">${pairs.map(([k, v]) => `<div class="lv-kv-row"><dt>${esc(k)}</dt><dd>${formatInlineRich(v)}</dd></div>`).join("")}</dl>`);
            continue;
          }
          out.push(`<p class="lv-drop-p"><strong>${esc(pairs[0][0])}:</strong> ${formatInlineRich(pairs[0][1])}</p>`);
          continue;
        }
        // Bullet or numbered list
        if (/^(?:[-*•]|\d+[.)])\s+/.test(ln)) {
          const items = [];
          while (i < lines.length) {
            const t = lines[i].trim();
            const m = /^(?:[-*•]|\d+[.)])\s+(.+)$/.exec(t);
            if (!m) break;
            items.push(m[1]);
            i++;
          }
          out.push(`<ul class="lv-drop-list">${items.map((it) => `<li>${formatInlineRich(it)}</li>`).join("")}</ul>`);
          continue;
        }
        // Heading line
        const hm = /^#{1,3}\s+(.+)$/.exec(ln);
        if (hm) {
          out.push(`<h4 class="lv-drop-h">${formatInlineRich(hm[1])}</h4>`);
          i++;
          continue;
        }
        // Paragraph (group consecutive plain lines)
        const para = [];
        while (i < lines.length) {
          const t = lines[i].trim();
          if (!t || /^(?:[-*•]|\d+[.)]|#{1,3})\s+/.test(t) || (kvMatch(t) && !/^https?:/i.test(t))) break;
          para.push(t);
          i++;
        }
        if (para.length) out.push(`<p class="lv-drop-p">${formatInlineRich(para.join(" "))}</p>`);
      }
    }
    return out.join("");
  }
  function linkMeta(url) {
    try {
      const u = new URL(url);
      const host = u.hostname.replace(/^www\./, "");
      const path = (u.pathname && u.pathname !== "/" ? u.pathname : "").replace(/\/$/, "");
      return { host, path: path.length > 36 ? path.slice(0, 35) + "…" : path };
    } catch { return { host: url.slice(0, 32), path: "" }; }
  }
  function copyText(txt, btn) {
    if (!txt || !navigator.clipboard || !navigator.clipboard.writeText) return;
    navigator.clipboard.writeText(txt).then(() => {
      if (btn) {
        const orig = btn.textContent;
        btn.textContent = "✓ Copied";
        btn.classList.add("copied");
        setTimeout(() => { btn.textContent = orig; btn.classList.remove("copied"); }, 1400);
      } else {
        toast("Copied", "ok", 1600);
      }
    }, () => toast("Copy failed", "err"));
  }
  function renderScreenCards() {
    const box = $("#lv-card .lv-drops");
    if (!box) return;
    const list = loadScreenCards();
    const staged = st.stagedCards;
    const any = list.length || staged.length;
    box.classList.toggle("hidden", !any);
    if (!any) { box.innerHTML = ""; return; }
    const stagedHtml = staged.length
      ? `<div class="lv-drop-staged" role="status">
           <span class="lv-staged-dot" aria-hidden="true"></span>
           <span class="lv-staged-msg"><b>${esc(staged[0].title)}</b>${staged.length > 1 ? ` (+${staged.length - 1} more)` : ""} · syncing with ${esc(NAME())}…</span>
           <button type="button" class="btn ghost xs lv-staged-now">Show now</button>
         </div>`
      : "";
    const cardsHtml = list.map((c, idx) => {
      const kind = detectCardKind(c);
      const meta = CARD_KINDS[kind] || CARD_KINDS.info;
      const isSpeaking = live() && st.agentState === "speaking" && st.speakingCardId === c.id;
      const isFresh = st.freshCards.has(c.id);
      const longBody = (c.body || "").length > 420 || ((c.body || "").match(/\n/g) || []).length > 7;
      const autoCollapsed = idx >= 2 && !st.expandedCards.has(c.id);
      const bodyExpanded = st.expandedCards.has(c.id);
      const linksHtml = (c.links || []).length
        ? `<div class="lv-drop-links">${c.links.map((l) => {
            const lm = linkMeta(l.url);
            const title = l.label && l.label !== l.url ? l.label : lm.host;
            return `<a class="lv-link-card" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">
              <span class="lv-link-main"><b>${esc(title)}</b><small>${esc(lm.host)}${lm.path ? ` · ${esc(lm.path)}` : ""}</small></span>
              <span class="lv-link-arrow" aria-hidden="true">↗</span>
            </a>`;
          }).join("")}</div>`
        : "";
      const bodyHtml = c.body
        ? `<div class="lv-drop-body${longBody && !bodyExpanded ? " clamped" : ""}">${formatCardBody(c.body)}</div>`
        : "";
      const expandBtn = (longBody || autoCollapsed)
        ? `<button type="button" class="btn ghost xs lv-drop-more" data-id="${esc(c.id)}">${bodyExpanded ? "Show less" : (autoCollapsed ? "Open" : "Show more")}</button>`
        : "";
      const eqHtml = isSpeaking ? `<span class="lv-eq" title="${esc(NAME())} is speaking this" aria-label="Speaking"><i></i><i></i><i></i></span>` : "";
      const summaryLine = autoCollapsed
        ? `<div class="lv-drop-summary muted small">${esc((c.body || "").replace(/\s+/g, " ").slice(0, 110))}${c.links && c.links.length ? `${c.body ? " · " : ""}${c.links.length} link${c.links.length === 1 ? "" : "s"}` : ""}</div>`
        : "";
      return `<article class="lv-drop kind-${esc(kind)}${isSpeaking ? " is-speaking" : ""}${isFresh ? " is-fresh" : ""}${autoCollapsed ? " is-compact" : ""}" data-id="${esc(c.id)}">
        <div class="lv-drop-top">
          <span class="lv-drop-badge" aria-hidden="true">${esc(meta.icon)} ${esc(meta.label)}</span>
          <b>${esc(c.title)}</b>
          ${eqHtml}
          <span class="lv-drop-time muted small">${esc(clock(c.at))}</span>
          ${expandBtn}
          <button type="button" class="btn ghost xs lv-drop-copy" data-id="${esc(c.id)}">Copy</button>
          <button type="button" class="btn ghost xs lv-drop-x" data-id="${esc(c.id)}" aria-label="Dismiss">×</button>
        </div>
        ${autoCollapsed ? summaryLine : `${bodyHtml}${linksHtml}`}
      </article>`;
    }).join("");
    box.innerHTML = `<div class="lv-drops-head"><span class="muted small">Sent by ${esc(NAME())}${list.length > 1 ? ` · ${list.length}` : ""}</span>${list.length ? `<button type="button" class="btn ghost xs lv-drops-clear">Clear</button>` : ""}</div>${stagedHtml}${cardsHtml}`;
    const clr = $(".lv-drops-clear", box);
    if (clr) clr.onclick = clearScreenCards;
    const nowBtn = $(".lv-staged-now", box);
    if (nowBtn) nowBtn.onclick = () => revealStagedCards("user");
    box.querySelectorAll(".lv-drop-x").forEach((b) => { b.onclick = () => removeScreenCard(b.dataset.id); });
    box.querySelectorAll(".lv-drop-more").forEach((b) => {
      b.onclick = () => {
        const id = b.dataset.id;
        if (st.expandedCards.has(id)) st.expandedCards.delete(id);
        else st.expandedCards.add(id);
        renderScreenCards();
      };
    });
    box.querySelectorAll(".lv-drop-copy").forEach((b) => {
      b.onclick = () => {
        const item = loadScreenCards().find((x) => x.id === b.dataset.id);
        if (item) copyText(cardPlainText(item), b);
      };
    });
    box.querySelectorAll(".lv-code-copy, .lv-pill-copy").forEach((b) => {
      b.onclick = () => copyText(b.dataset.copy || b.textContent, b.classList.contains("lv-code-copy") ? b : null);
    });
  }

  // ------------------------------------------------------------------ timers (General's set_timer)
  // Timers live here, not in the call: a one-request call hangs up right after "Set", and the
  // page speaks the timer when it's due. Kept in localStorage, so a reload keeps them; every
  // tab arms them and the first to fire removes the timer, so it's spoken once.
  const TIMERS_KEY = "kb.timers";
  const MISSED_MAX_MS = 12 * 3600e3;
  const timerHandles = new Map();
  function loadTimers() { try { const t = JSON.parse(localStorage.getItem(TIMERS_KEY) || "[]"); return Array.isArray(t) ? t : []; } catch { return []; } }
  function saveTimers(list) { try { localStorage.setItem(TIMERS_KEY, JSON.stringify(list)); } catch { /* private mode */ } armTimers(); }
  function timerName(t) { return t.label ? `“${t.label}”` : "the timer"; }
  function fmtLeft(ms) {
    const s = Math.max(0, Math.round(ms / 1000)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    return h ? `${h} h ${m} min` : m ? `${m} min${r && m < 10 ? ` ${r} s` : ""}` : `${r} s`;
  }
  function clock(ts) { return new Date(ts).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); }
  function armTimers() {
    const list = loadTimers(), ids = new Set(list.map((t) => t.id));
    for (const [id, h] of timerHandles) if (!ids.has(id)) { clearTimeout(h); timerHandles.delete(id); }
    for (const t of list) {
      if (timerHandles.has(t.id)) continue;
      timerHandles.set(t.id, setTimeout(() => fireTimer(t.id), Math.min(2 ** 31 - 1, Math.max(0, t.due - Date.now()))));
    }
  }
  function fireTimer(id) {
    timerHandles.delete(id);
    const list = loadTimers(), t = list.find((x) => x.id === id);
    if (!t) return;  // another tab spoke it, or it was cancelled
    saveTimers(list.filter((x) => x.id !== id));
    const late = Date.now() - t.due;
    if (late > MISSED_MAX_MS) return;
    const text = late > 60e3 ? `Missed while the page was closed: ${t.label ? "reminder, " + t.label : "a timer"}, due at ${clock(t.due)}.`
      : t.label ? `Reminder: ${t.label}.` : "Your timer is done.";
    logEv("timer-fired", { late: Math.round(late / 1000) });
    if (A().toast) A().toast(`⏱ ${text}`, "info", 15000);
    if (V().announce) V().announce(text);
  }
  function timerControl(req) {
    const list = loadTimers(), nowMs = Date.now();
    if (req.op === "set") {
      const secs = Math.max(1, Math.min(7 * 86400, Number(req.seconds) || 0));
      const t = { id: Math.random().toString(36).slice(2, 10), due: nowMs + secs * 1000, label: String(req.label || "").slice(0, 80) };
      saveTimers([...list, t]);
      if (A().toast) A().toast(`⏱ ${t.label || "Timer"}: ${fmtLeft(secs * 1000)} (at ${clock(t.due)})`, "info", 6000);
      return { ok: true, text: `${timerName(t)} in ${fmtLeft(secs * 1000)}, at ${clock(t.due)}` };
    }
    if (req.op === "list") {
      if (!list.length) return { text: "No timers are running." };
      return { text: list.slice().sort((a, b) => a.due - b.due).map((t) => `${timerName(t)}: ${fmtLeft(t.due - nowMs)} left (at ${clock(t.due)})`).join("; ") };
    }
    if (req.op === "cancel") {
      const q = String(req.label || "").trim().toLowerCase();
      const gone = q ? list.filter((t) => t.label.toLowerCase().includes(q)) : list;
      if (!gone.length) return { text: q ? `No timer called ${req.label}.` : "No timers are running." };
      saveTimers(list.filter((t) => !gone.includes(t)));
      return { text: `Cancelled ${gone.map(timerName).join(", ")}.` };
    }
    return { error: "unknown" };
  }

  // ------------------------------------------------------------------ saved conversation
  // Every call is a fresh room, so the worker saves each exchange (livekit_agent/history.py) and
  // hands the recent ones back to Gemini on the next call. The card shows the same history, so a
  // reload (or another device) keeps the conversation on screen too.
  async function loadHistory() {
    let data;
    try { data = await api("/api/livekit/history"); } catch { return; }
    st.past = [];
    (data.exchanges || []).forEach((x) => {
      if (x.you) st.past.push({ who: "you", text: String(x.you), route: x.route || "" });
      if (x.hermes) st.past.push({ who: "hermes", text: String(x.hermes), route: x.route || "" });
    });
    // This call's live lines are in the saved history now: show them once.
    if (!live() && !st.connecting) { st.lines = []; st.segs.clear(); }
    renderTranscript();
  }
  async function clearHistory() {
    if (!global.confirm(`Start fresh with ${NAME()}? Later calls won't pick up this conversation. The record stays in your saved chats.`)) return;
    try { await api("/api/livekit/history", { method: "DELETE" }); } catch (e) { toast(`Couldn't clear it: ${e.message}`, "err"); return; }
    st.past = []; if (!live()) { st.lines = []; st.segs.clear(); }
    renderTranscript();
  }

  // ------------------------------------------------------------------ status + engine
  async function refresh() {
    try {
      st.status = await api("/api/livekit/status");
      st.launch = st.status.launch || st.launch;
      if (A().setLaunchDefaults) A().setLaunchDefaults(st.launch);
    } catch { st.status = null; }
    if (st.status) global.dispatchEvent(new CustomEvent("kb-live-status", { detail: st.status }));
    if (st.status && st.status.client_ok !== false) loadLK().catch(() => {});
    rebuildItems();
    render();
    // While an engine starts, follow it closely.
    clearTimeout(st.poll);
    if (st.status && st.status.starting) st.poll = setTimeout(refresh, 1500);
  }
  // One tap swaps the engine for this browser, at once (both engines stay up on the server). A
  // call in progress moves to the other engine on the same chat.
  async function setEngine(e) {
    if (!ENGINES[e] || e === engine()) return;
    lsSet(ENGINE_KEY, e === defaultEngine() ? "" : e);
    logEv("engine", { engine: e });
    const wasLive = live() || st.connecting;
    if (wasLive) { await hangUp("engine-switch"); goLive({ via: "engine-switch" }); }
    render();
    if (st.status && !(st.status.engines || {})[e]?.ready) { clearTimeout(st.poll); st.poll = setTimeout(refresh, 800); }
  }
  function swapEngine() { setEngine(engine() === "local" ? "cloud" : "local"); }
  async function makeDefault() {
    const e = engine();
    try { st.status = await post("/api/livekit/settings", { engine: e }); }
    catch (err) { toast(err.message, "err"); return; }
    lsSet(ENGINE_KEY, "");
    toast(`${ENGINES[e].name} is now the default voice`);
    render();
  }
  async function setGeneral(on) {
    try { st.status = await post("/api/livekit/settings", { general: !!on }); }
    catch (err) { toast(err.message, "err"); return; }
    if (st.room) { try { await st.room.localParticipant.setAttributes({ "kb.general": general() ? "1" : "0" }); } catch { /* next call */ } }
    render();
  }
  async function restartEngine() {
    st.busy = true; render();
    try { st.status = await post("/api/livekit/worker", { action: "restart" }); }
    catch (e) { toast(e.message, "err"); }
    st.busy = false; render();
  }

  // ------------------------------------------------------------------ call log
  // Call events go to the server (logs/livekit_client.log): no transcript text, no secrets.
  const clog = { queue: [], timer: 0, call: "" };
  function logEv(ev, data) {
    clog.queue.push(Object.assign({ t: Date.now(), call: clog.call, ev }, data || {}));
    if (!clog.timer) clog.timer = setTimeout(flushLog, 1500);
  }
  function flushLog() {
    clog.timer = 0;
    const events = clog.queue.splice(0, 200);
    if (events.length && A().api) post("/api/livekit/clientlog", { events }).catch(() => { /* best-effort */ });
  }

  // ------------------------------------------------------------------ call
  // Audio playback must be unlocked inside the tap itself: Safari and Firefox refuse audio that
  // starts after the network waits below. A silent clip + a resumed AudioContext do that.
  let unlockCtx = null;
  function unlockAudio() {
    try {
      const C = global.AudioContext || global.webkitAudioContext;
      if (C) { unlockCtx = unlockCtx || new C(); unlockCtx.resume(); }
      const a = new Audio("data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=");
      a.muted = true; a.playsInline = true;
      const pr = a.play(); if (pr && pr.catch) pr.catch(() => {});
    } catch { /* best-effort */ }
  }

  // Start or end a call. While a call is starting, a second tap cancels it (never a second call).
  function toggle(opts) {
    if (live() || st.connecting) { hangUp("tap"); return; }
    goLive(opts);
  }

  function defaultTtsMode() {
    const saved = (st.status && st.status.tts_mode) || "auto";
    if (saved !== "auto") return saved;
    const cv = (st.status && st.status.custom_voice) || {};
    if (cv.ready) return "custom";
    return engine() === "cloud" ? "elevenlabs" : "system";
  }
  function ttsMode() {
    const v = lsGet("kb.live.tts_mode");
    if (v === "system" || v === "custom" || v === "elevenlabs") return v;
    return defaultTtsMode();
  }
  async function setTtsMode(mode) {
    lsSet("kb.live.tts_mode", mode);
    render();
    // Switch voice in real time if a call is currently live!
    if (st.room) {
      try { await st.room.localParticipant.setAttributes({ "kb.tts_mode": mode }); }
      catch (e) { toast(`Couldn't switch voice live: ${e.message}`, "err"); }
    }
  }
  async function makeDefaultTtsMode() {
    const m = ttsMode();
    try {
      st.status = await post("/api/livekit/settings", { tts_mode: m });
      lsSet("kb.live.tts_mode", "");
      toast(`Default voice set to ${m === "custom" ? "Custom clone" : m === "elevenlabs" ? "ElevenLabs" : "System"}`, "ok");
      render();
    } catch (e) { toast(e.message || "Could not save default voice", "err"); }
  }
  function voicePrefs() {
    const p = V().prefs ? V().prefs() : {};
    return {
      "kb.say_voice": p.voice || "", "kb.say_rate": p.rate ? String(Math.round(p.rate)) : "",
      "kb.ack": p.ack === false ? "0" : "1", "kb.speak": p.autoSpeak === false ? "0" : "1",
      "kb.progress": p.progress === false ? "0" : "1",
      "kb.tts_mode": ttsMode(),
    };
  }

  // The wake word talks to the chat open on screen: the one the maintainer is working in. Not in
  // General mode (Gemini answers, no chat), and not when no chat is on screen (the picker decides).
  function focusedChat() {
    if (general()) return "";
    const a = A();
    if (!(a.isViewVisible && a.isViewVisible("chat")) || !a.currentSessionId) return "";
    const sid = a.currentSessionId() || "";
    rebuildItems();
    return st.items.some((x) => x.id === sid) ? sid : "";
  }

  /** opts.sessionId: talk to this chat (composer mic); opts.via "wake": the chat on screen;
   *  otherwise the picker's chat. */
  async function goLive(opts) {
    if (live() || st.connecting) return;
    const o = opts || {};
    const attempt = ++st.attempt;
    const stale = () => attempt !== st.attempt;
    clog.call = Math.random().toString(36).slice(2, 8);
    st.connecting = true; st.agentState = "connecting"; st.lines = []; st.segs.clear(); st.problem = ""; st.micRecoveries = 0; st.heard = false;
    st.readyChimed = false; st.idleSince = 0; st.speakingCardId = ""; clearStagedCards();
    unlockAudio();
    // Created inside the tap when the client is already loaded, so startAudio() counts as user-initiated.
    let room = LK() ? newRoom(LK()) : null;
    if (room) { const pr = room.startAudio(); if (pr && pr.catch) pr.catch(() => {}); }
    // Which chat: the one on screen (wake word), else the one you last opened, unless you picked
    // another with ‹ › since you opened it. Never a chat left over from an earlier call.
    if (o.sessionId === undefined && !general()) {
      const focused = o.via === "wake" ? focusedChat() : "";
      const open = A().currentSessionId ? A().currentSessionId() || "" : "";
      rebuildItems();
      const pickedSince = st.pickedAt && st.pickedAt > (st.openedAt || 0);
      if (focused) o.sessionId = focused;
      else if (open && !pickedSince && st.items.some((x) => x.id === open)) o.sessionId = open;
    }
    if (o.sessionId !== undefined) selectSid(o.sessionId);
    const sid = current().isNew ? "" : current().id;
    logEv("start", { ua: navigator.userAgent, engine: engine(), preloaded: !!room, secure: global.isSecureContext, via: o.via || "tap" });
    // Free the mic: this tab's wake word now, other tabs through the heartbeat.
    const hv = V();
    if (hv._state) { st.wakeWas = !!hv._state().wake; if (st.wakeWas && hv.setWake) hv.setWake(false, { keepSetting: true }); }
    if (hv.stop) hv.stop();
    beat(true);
    render();
    try {
      const lk = await loadLK();
      hookClientLogs(lk);
      if (!room) room = newRoom(lk);
      const tok = await post("/api/livekit/session", { session_id: sid, engine: engine(), general: general(), tts_mode: ttsMode() });
      if (stale()) throw new Error("cancelled");
      room = await connectRoutes(room, lk, tok, stale);
      if (stale()) { await room.disconnect(); throw new Error("cancelled"); }
      st.room = room; st.liveSid = sid; st.micOn = true; st.roomsOpened = (st.roomsOpened || 0) + 1;
      try { await room.localParticipant.setAttributes(voicePrefs()); } catch { /* defaults apply */ }
      await enableMic(room, lk);
      // Stay on the user's current screen on every call; UI only switches when the user explicitly
      // directs KB Assistant to open/focus a chat (via kb.control action "focus").
      if (st.camera) await publishCamera();
      try { await room.startAudio(); } catch { /* shown as "tap to hear" */ }
      st.audioBlocked = !room.canPlaybackAudio;
      logEv("audio", { canPlayback: room.canPlaybackAudio });
      st.agentState = agentPresent(room) ? (st.agentState || "initializing") : "initializing";
      watch(room, attempt);
    } catch (e) {
      const cancelled = e && e.message === "cancelled";
      logEv("start-failed", { error: String(e && e.message), cancelled });
      if (!cancelled) { st.problem = e.message; toast(`${NAME()}: ${e.message}`, "err"); }
      if (room && room !== st.room) { try { await room.disconnect(); } catch { /* gone */ } }
      if (!stale()) await hangUp("error", true);
    } finally {
      if (!stale()) st.connecting = false;
      render();
    }
  }

  // Try each route the server offers, in order: for Cloud, a LiveKit Cloud room first, then this
  // host's server with the same Cloud voice. A route that can't connect within a few seconds is
  // dropped (LiveKit's client would otherwise spend 15 s per region retrying media that a browser
  // setup blocks), and a failed LiveKit Cloud route is skipped on this browser for a while.
  async function connectRoutes(room, lk, tok, stale) {
    let routes = (tok.routes && tok.routes.length) ? tok.routes.slice() : [tok];
    const recentFail = Date.now() - Number(lsGet(CLOUD_FAIL_KEY) || 0) < CLOUD_FAIL_MS;
    if (recentFail && routes.length > 1) routes = routes.filter((r) => r.server !== "cloud").concat(routes.filter((r) => r.server === "cloud"));
    let lastErr = null;
    for (let i = 0; i < routes.length; i++) {
      const r = routes[i];
      if (stale()) throw new Error("cancelled");
      if (i > 0) room = newRoom(lk);
      const url = r.proxy ? `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/lk` : r.url;
      const t0 = Date.now();
      logEv("route", { server: r.server || (r.proxy ? "local" : "cloud"), n: i + 1, of: routes.length });
      const last = i === routes.length - 1;
      let timer = 0;
      try {
        const deadline = new Promise((_, rej) => { timer = setTimeout(() => rej(new Error("timed out")), last ? 30000 : ROUTE_DEADLINE_MS); });
        await Promise.race([room.connect(url, r.token, { peerConnectionTimeout: last ? 15000 : ROUTE_DEADLINE_MS - 1000 }), deadline]);
        clearTimeout(timer);
        st.route = r.server || (r.proxy ? "local" : "cloud");
        logEv("connected", { engine: tok.engine, server: st.route, ms: Date.now() - t0 });
        if (st.route === "cloud") lsSet(CLOUD_FAIL_KEY, "");
        return room;
      } catch (e) {
        clearTimeout(timer);
        lastErr = e;
        logEv("route-failed", { server: r.server, ms: Date.now() - t0, error: String(e && e.message).slice(0, 200) });
        try { await room.disconnect(); } catch { /* never connected */ }
        if (r.server === "cloud" && !last) lsSet(CLOUD_FAIL_KEY, String(Date.now()));
      }
    }
    throw new Error(lastErr && lastErr.message === "cancelled" ? "cancelled"
      : `couldn't connect (${lastErr ? lastErr.message : "no route"}). Details: logs/livekit_client.log`);
  }

  // Publishes a clone of the page's shared mic (no new permission prompt per call).
  async function enableMic(room, lk) {
    try {
      const clone = await KBMic.clone();
      st.micClone = clone;
      const track = new lk.LocalAudioTrack(clone, MIC_CONSTRAINTS, true);
      await room.localParticipant.publishTrack(track, { source: lk.Track.Source.Microphone });
      const settings = clone.getSettings();
      logEv("mic", { ok: true, shared: true, opens: KBMic.opens, trackMuted: !!clone.muted, sampleRate: settings.sampleRate, channels: settings.channelCount });
      // The browser (not you) cut the mic: Firefox does this when the OS denies it or another
      // capture grabs the device. Reopen it once or twice, then say so plainly.
      watchMic(room, lk, clone);
    } catch (e) {
      logEv("mic", { ok: false, error: String(e && (e.name + ": " + e.message)) });
      st.problem = `Microphone: ${micErrorText(e)}`;
    }
  }
  function watchMic(room, lk, mst) {
    mst.addEventListener("mute", () => { if (st.room === room && st.micOn && st.micClone === mst) recoverMic(room, lk, "track-mute"); });
    mst.addEventListener("ended", () => { if (st.room === room && st.micOn && st.micClone === mst) recoverMic(room, lk, "track-ended"); });
  }
  // Swap the call's mic for a clone of a freshly reopened device (see KBMic.renew).
  async function healMic(room, lk, why) {
    const pub = room.localParticipant.getTrackPublication(lk.Track.Source.Microphone);
    const mst = st.micClone;
    logEv("mic-heal", { why });
    try {
      await KBMic.renew(why);
      if (st.room !== room) return;
      const fresh = await KBMic.clone();
      KBMic.release(mst);
      st.micClone = fresh;
      if (pub && pub.track) await pub.track.replaceTrack(fresh, true);
      watchMic(room, lk, fresh);
    } catch (e) { logEv("mic-heal-failed", { error: String(e && (e.name + ": " + e.message)) }); }
  }
  async function recoverMic(room, lk, why) {
    const pub = room.localParticipant.getTrackPublication(lk.Track.Source.Microphone);
    const mst = st.micClone;
    logEv("mic-cut", { why, n: st.micRecoveries, readyState: mst && mst.readyState, label: mst ? String(mst.label).slice(0, 60) : "" });
    if (st.micRecoveries >= 2) {
      st.problem = /Firefox/.test(navigator.userAgent)
        ? "Firefox keeps cutting off your microphone. Check macOS System Settings → Privacy & Security → Microphone → Firefox, close other tabs using the mic, or use Chrome or Safari."
        : "The browser keeps cutting off your microphone. Check the mic permission and that no other app is holding it.";
      render();
      return;
    }
    st.micRecoveries++;
    try {
      const fresh = await KBMic.clone();  // reopens the shared mic only if the browser ended it
      KBMic.release(mst);
      st.micClone = fresh;
      if (pub && pub.track) await pub.track.replaceTrack(fresh, true);
      if (pub && pub.isMuted) await pub.unmute();
      watchMic(room, lk, fresh);
      logEv("mic-recovered", {});
    } catch (e) {
      logEv("mic-recover-failed", { error: String(e && e.name) });
    }
  }

  function micErrorText(e) {
    const n = e && e.name;
    if (n === "NotAllowedError") return "blocked. Allow the microphone for this site in the browser, then try again.";
    if (n === "NotFoundError") return "no microphone found.";
    if (n === "NotReadableError") return "in use by another app or tab.";
    return (e && e.message) || "unavailable.";
  }

  // Tell other tabs a call holds the mic (they pause their wake word), every few seconds.
  function beat(on) {
    clearInterval(st.beat);
    try {
      if (!on) { localStorage.removeItem(CALL_KEY); return; }
      localStorage.setItem(CALL_KEY, String(Date.now()));
      st.beat = setInterval(() => localStorage.setItem(CALL_KEY, String(Date.now())), 4000);
    } catch { /* storage disabled */ }
  }

  // Watchdog + mic meter: say plainly what's missing instead of a silent call.
  function watch(room, attempt) {
    const t0 = Date.now();
    let peak = 0, heardSince = 0, warnedAgent = false, warnedMic = false, pegged = 0, healed = 0;
    clearInterval(st.meter);
    st.meter = setInterval(() => {
      if (st.room !== room || attempt !== st.attempt) { clearInterval(st.meter); return; }
      const lvl = room.localParticipant.audioLevel || 0;
      peak = Math.max(peak, lvl);
      // A mic stuck at full level for 2 s isn't speech: the shared stream went bad. Reopen it.
      pegged = st.micOn && lvl >= PEGGED_LEVEL ? pegged + 1 : 0;
      if (pegged >= PEGGED_TICKS && healed < 2 && LK()) { pegged = 0; healed++; healMic(room, LK(), "pegged"); }
      st.micLevel = lvl;
      document.querySelectorAll(".lv-meter i").forEach((el) => { el.style.width = `${Math.min(100, Math.round(lvl * 300))}%`; });
      const secs = (Date.now() - t0) / 1000;
      if (!warnedAgent && secs > 20 && !agentPresent(room)) {
        warnedAgent = true;
        st.problem = `${NAME()} hasn't joined. Press Restart below.`;
        logEv("no-agent", {}); render();
      }
      const idleSecs = st.idleSince ? (Date.now() - st.idleSince) / 1000 : 0;
      if (!stayOn() && !st.heard && idleSecs > IDLE_HANGUP_S && st.agentState === "listening" && agentPresent(room)) {
        logEv("idle-hangup", { idle: Math.round(idleSecs) });
        hangUp("idle");
        return;
      }
      if (!warnedMic && st.micOn && secs > 12 && peak < 0.01) {
        warnedMic = true;
        st.problem = st.problem || "Your microphone is silent. Check the browser's mic permission and input device.";
        logEv("mic-silent", {}); render();
      }
      if (Math.floor(secs) % 5 === 0 && Math.floor(secs) !== heardSince && secs < 61) {
        heardSince = Math.floor(secs);
        logEv("level", { s: heardSince, peak: Math.round(peak * 1000) / 1000, agent: st.agentState, blocked: st.audioBlocked });
        peak = 0;
      }
    }, 200);
  }

  // LiveKit's own warnings and errors (ICE failures, region retries) go to the call log, so a
  // call that hangs shows why. Access tokens are stripped.
  let logsHooked = false;
  function hookClientLogs(lk) {
    if (logsHooked || !lk.setLogExtension) return;
    logsHooked = true;
    lk.setLogExtension((level, msg) => {
      if (level < 3 || !clog.call) return;  // 3 = warn
      logEv("lk", { level, msg: String(msg).replace(/(access_token|token)=[^&\s]+/gi, "$1=…").slice(0, 200) });
    });
  }

  function newRoom(lk) {
    const room = new lk.Room({
      adaptiveStream: true, dynacast: true,
      audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    wireRoom(room, lk);
    return room;
  }

  function agentPresent(room) {
    return [...room.remoteParticipants.values()].some((p) => p.isAgent);
  }

  function playAudio(el) {
    el.playsInline = true; el.autoplay = true;
    const pr = el.play();
    if (pr && pr.catch) pr.catch((e) => { st.audioBlocked = true; logEv("play-blocked", { error: String(e && e.name) }); render(); });
  }

  function wireRoom(room, lk) {
    const E = lk.RoomEvent;
    const mine = () => st.room === room || st.connecting;
    room.registerRpcMethod("kb.control", (data) => onControl(data));
    room.on(E.TrackSubscribed, (track, pub, p) => {
      logEv("track", { kind: track.kind, agent: !!(p && p.isAgent) });
      if (track.kind !== lk.Track.Kind.Audio) return;
      const el = track.attach();
      el.classList.add("lv-audio");
      document.body.appendChild(el);
      playAudio(el);
    });
    room.on(E.TrackUnsubscribed, (track) => { track.detach().forEach((el) => el.remove()); });
    room.on(E.TrackMuted, (pub, p) => {
      if (p && p === room.localParticipant) logEv("local-muted", { source: pub && pub.source, byUs: !st.micOn });
    });
    room.on(E.ParticipantConnected, (p) => {
      if (!p.isAgent) return;
      logEv("agent-joined", {});
      if (st.problem.startsWith(`${NAME()} hasn't joined`)) st.problem = "";
      st.agentState = p.attributes["lk.agent.state"] || "initializing";
      if (st.agentState === "listening") {
        st.idleSince = Date.now();
        if (!st.readyChimed && st.room === room) {
          st.readyChimed = true;
          logEv("ready-chime", {});
          if (V().tone) V().tone("ready");
        }
      }
      if (mine()) render();
    });
    room.on(E.ParticipantDisconnected, (p) => { if (p.isAgent && live()) { logEv("agent-left", {}); st.agentState = "initializing"; st.idleSince = 0; render(); } });
    room.on(E.ParticipantAttributesChanged, (changed, p) => {
      if (!p || !p.isAgent) return;
      if (changed["lk.agent.state"]) {
        const was = st.agentState;
        st.agentState = changed["lk.agent.state"];
        logEv("agent-state", { s: st.agentState });
        if (st.agentState === "listening") {
          st.idleSince = Date.now();
          if (!st.readyChimed && st.room === room) {
            st.readyChimed = true;
            logEv("ready-chime", {});
            if (V().tone) V().tone("ready");
          }
          if (st.speakingCardId) { st.speakingCardId = ""; renderScreenCards(); }
        } else {
          st.idleSince = 0;
        }
        if (st.agentState === "speaking") {
          revealStagedCards("speaking");
        }
        // One request per TALK / wake word (like the old local voice): once you've finished
        // speaking, stop listening. Tap MIC to add something.
        if (st.agentState === "thinking" && was === "listening" && st.room === room && !stayOn() && st.micOn) {
          st.heard = true;
          setMic(false, "turn-ended");
        }
        if (mine()) render();
      }
      if (changed["kb.tts_fallback"] && st.room === room) {
        const to = changed["kb.tts_fallback"];
        logEv("tts-fallback", { to });
        const msg = to === "custom"
          ? "ElevenLabs voice unavailable (check quota) — using your custom local voice"
          : "ElevenLabs voice unavailable (check quota) — using Mac voice";
        if (A().toast) A().toast(msg, "info", 6000);
      }
      if (changed["kb.turn_done"] && st.room === room && !stayOn()) {
        const asking = String(changed["kb.turn_done"]).endsWith(":ask");
        if (asking) {
          // KB Assistant asked a follow-up question: reopen the mic for 15 s instead of hanging up!
          logEv("follow-up", {});
          st.heard = false;
          st.idleSince = Date.now();
          setMic(true, "follow-up");
          if (V().tone) V().tone("ready");
        } else {
          logEv("answered", {});
          setTimeout(() => { if (st.room === room && st.agentState !== "speaking" && !st.micOn) hangUp("answered"); }, 900);
        }
      }
    });
    room.on(E.AudioPlaybackStatusChanged, () => { st.audioBlocked = !room.canPlaybackAudio; logEv("audio", { canPlayback: room.canPlaybackAudio }); render(); });
    room.on(E.ConnectionStateChanged, (s) => logEv("conn", { s }));
    room.on(E.MediaDevicesError, (e) => { logEv("media-error", { error: String(e && (e.name + ": " + e.message)) }); st.problem = `Microphone: ${micErrorText(e)}`; render(); });
    room.on(E.Disconnected, (reason) => { logEv("disconnected", { reason }); flushLog(); if (st.room === room) cleanup(); });
    room.registerTextStreamHandler("lk.transcription", async (reader, info) => {
      try {
        const who = info.identity === room.localParticipant.identity ? "you" : "hermes";
        if (who === "you") st.heard = true;
        const segId = reader.info.attributes["lk.segment_id"] || reader.info.id;
        let line = st.segs.get(segId);
        if (!line) {
          line = { who, text: "" };
          st.segs.set(segId, line);
          st.lines.push(line);
          if (st.lines.length > 40) st.lines.splice(0, st.lines.length - 40);
          logEv("transcript", { who });
        }
        // User transcripts arrive whole per update; agent transcripts stream in chunks.
        if (who === "you") line.text = await reader.readAll();
        else {
          revealStagedCards("transcript");
          for await (const chunk of reader) { line.text += chunk; renderTranscript(); }
        }
        renderTranscript();
      } catch { /* the call ended mid-sentence */ }
    });
  }

  async function hangUp(why, keepProblem) {
    clearInterval(st.meter);
    st.attempt++;  // cancels a call still starting
    const room = st.room;
    logEv("hangup", { why: why || "user" });
    if (room) { try { await room.disconnect(); } catch { /* already gone */ } }
    cleanup(keepProblem);
    flushLog();
    if (room && general()) refresh();  // the card's "Gemini today" count
    if (room) setTimeout(loadHistory, 700);  // this call's exchanges, as the worker saved them
  }
  function cleanup(keepProblem) {
    st.room = null; st.connecting = false; st.agentState = ""; st.audioBlocked = false; st.micLevel = 0; st.route = "";
    st.readyChimed = false; st.idleSince = 0; st.speakingCardId = "";
    revealStagedCards("call-ended");
    stopCallWake();
    if (st.micClone) { KBMic.release(st.micClone); st.micClone = null; }
    if (!keepProblem) st.problem = "";
    clearInterval(st.meter);
    beat(false);
    document.querySelectorAll("audio.lv-audio").forEach((el) => el.remove());
    const hv = V();
    // Firefox's mic stream often breaks as a call closes (a click, then no audio or a pegged
    // level, and the wake word goes deaf for ~15 s until the heal catches it). Reopen the mic
    // first, as a reload would, and only then bring the wake word back.
    const wakeBack = !!(st.wakeWas && hv.setWake);
    st.wakeWas = null;
    if (wakeBack) {
      // Reuse the existing healthy shared mic instead of unconditionally tearing down and
      // reopening it on every call end (reopening a USB mic like a C920 right after WebRTC
      // teardown in Firefox leaves the renewed stream silent). If the stream actually went bad,
      // wake_local.js's pegged / silent / stalled self-heal renews it cleanly.
      setTimeout(() => { if (!live() && !st.connecting) hv.setWake(true); }, 450);
    }
    if (hv.callEnded) hv.callEnded();
    render();
  }

  async function setMic(on, why) {
    if (!st.room) return;
    st.micOn = !!on;
    const lk = LK();
    const pub = lk && st.room.localParticipant.getTrackPublication(lk.Track.Source.Microphone);
    if (pub && pub.track) { try { await (st.micOn ? pub.track.unmute() : pub.track.mute()); } catch { /* call ending */ } }
    if (why) logEv("mic-auto", { on: st.micOn, why });
    if (st.micOn) stopCallWake(); else if (why === "turn-ended") startCallWake(st.room);
    render();
  }
  // While the assistant works on (or speaks) your request, the call's mic is off but the wake
  // word still listens, on the same shared mic: saying it cuts in exactly like a new request
  // (the mic reopens, the assistant stops talking, and what you say interrupts the chat's turn).
  function startCallWake(room) {
    const K = global.KBWake;
    if (!st.wakeWas || !K || !K.phrases || !K.phrases().length || st.callWake) return;
    st.callWake = true;
    K.start(() => {
      if (st.room !== room || !live()) return;
      logEv("wake-mid-call", {});
      const v = V();
      if (v.tone) { try { v.tone("wake"); } catch { /* ui only */ } }
      document.querySelectorAll("audio.lv-audio").forEach((el) => { el.muted = true; setTimeout(() => { el.muted = false; }, 1200); });
      st.heard = false;
      setMic(true, "wake");
    }).catch((e) => { st.callWake = false; logEv("wake-mid-call-failed", { error: String(e && e.name) }); });
  }
  function stopCallWake() {
    if (!st.callWake) return;
    st.callWake = false;
    try { global.KBWake.stop(); } catch { /* idle */ }
  }
  async function toggleMic() { await setMic(!st.micOn); }

  // ------------------------------------------------------------------ camera
  // One local track, previewed in the card before and during the call; published on connect.
  function facingLabel(f) { return (f || st.facing) === "environment" ? "BACK" : "FRONT"; }
  function syncFacingFromTrack(track, fallback) {
    const fm = track && track.mediaStreamTrack && track.mediaStreamTrack.getSettings
      ? track.mediaStreamTrack.getSettings().facingMode : "";
    if (fm === "user" || fm === "environment") return fm;
    return fallback;
  }
  async function pickCameraDevice(targetFacing, excludeId) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return "";
    try {
      const cams = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput" && d.deviceId);
      if (cams.length < 2) return "";
      const wantBack = targetFacing === "environment";
      const re = wantBack ? /back|rear|environment|world/i : /front|user|face/i;
      const match = cams.find((d) => d.deviceId !== excludeId && re.test(d.label || ""));
      if (match) return match.deviceId;
      const other = cams.find((d) => d.deviceId !== excludeId);
      return other ? other.deviceId : "";
    } catch { return ""; }
  }
  async function createCameraTrack(lk, targetFacing, excludeId) {
    const res = lk.VideoPresets.h540.resolution;
    // Mobile browsers: request exact facingMode first so iOS/Android don't silently stick on front cam.
    try {
      return await lk.createLocalVideoTrack({ facingMode: { exact: targetFacing }, resolution: res });
    } catch (eExact) {
      const devId = await pickCameraDevice(targetFacing, excludeId);
      if (devId) {
        try {
          return await lk.createLocalVideoTrack({ deviceId: { exact: devId }, resolution: res });
        } catch { /* fall through to ideal facingMode */ }
      }
      // If switching cameras explicitly and no second camera exists, rethrow so caller can report cleanly.
      if (excludeId) throw eExact;
      return await lk.createLocalVideoTrack({ facingMode: targetFacing, resolution: res });
    }
  }
  async function startCamera() {
    const lk = await loadLK();
    if (st.camTrack) return st.camTrack;
    st.camTrack = await createCameraTrack(lk, st.facing, "");
    st.facing = syncFacingFromTrack(st.camTrack, st.facing);
    return st.camTrack;
  }
  function stopCamera() {
    const t = st.camTrack;
    st.camTrack = null;
    if (t) { try { t.stop(); } catch { /* gone */ } }
  }
  async function publishCamera() {
    if (!st.room || !st.camTrack) return;
    const lk = LK();
    if (st.room.localParticipant.getTrackPublication(lk.Track.Source.Camera)) return;
    try { await st.room.localParticipant.publishTrack(st.camTrack, { source: lk.Track.Source.Camera, simulcast: false }); logEv("camera", { on: true, facing: st.facing }); }
    catch (e) { toast(`Camera: ${e.message}`, "err"); }
  }
  async function toggleCamera() {
    if (st.camBusy) return;
    if (!st.camera) {
      st.camera = true; st.camBusy = true; render();
      try { await startCamera(); }
      catch (e) { st.camera = false; st.camBusy = false; stopCamera(); toast(`Camera: ${e.message}`, "err"); render(); return; }
      st.camBusy = false;
      await publishCamera();
    } else {
      st.camera = false;
      if (st.room && st.camTrack) { try { await st.room.localParticipant.unpublishTrack(st.camTrack); } catch { /* gone */ } logEv("camera", { on: false }); }
      stopCamera();
    }
    render();
  }
  async function flipCamera() {
    if (st.camBusy) return;
    const prevFacing = st.facing;
    const nextFacing = prevFacing === "user" ? "environment" : "user";
    if (!st.camTrack) {
      st.facing = nextFacing;
      lsSet("kb.live.facing", nextFacing);
      render();
      return;
    }
    st.camBusy = true; render();
    const lk = await loadLK();
    const prevDevId = st.camTrack.mediaStreamTrack && st.camTrack.mediaStreamTrack.getSettings
      ? (st.camTrack.mediaStreamTrack.getSettings().deviceId || "") : "";
    let switched = false;
    try {
      // Fast path: in-place restart with exact facingMode (no renegotiation when supported).
      await st.camTrack.restartTrack({ facingMode: { exact: nextFacing }, resolution: lk.VideoPresets.h540.resolution });
      switched = true;
    } catch {
      // Mobile Safari / Android often require releasing the active camera hardware before opening the other lens.
      const wasPublished = !!(st.room && st.room.localParticipant.getTrackPublication(lk.Track.Source.Camera));
      if (wasPublished) {
        try { await st.room.localParticipant.unpublishTrack(st.camTrack); } catch { /* gone */ }
      }
      stopCamera();
      try {
        st.camTrack = await createCameraTrack(lk, nextFacing, prevDevId);
        switched = true;
      } catch (e2) {
        // Restore previous camera cleanly (e.g. desktop with only one webcam).
        try { st.camTrack = await createCameraTrack(lk, prevFacing, ""); } catch { st.camera = false; }
        const msg = /overconstrained|notfound/i.test(String(e2 && (e2.name || e2.message)))
          ? "Only one camera available on this device"
          : (e2 && e2.message) || "Could not switch camera";
        toast(msg, "err");
      }
      if (wasPublished && st.camTrack) await publishCamera();
    }
    if (switched) {
      st.facing = syncFacingFromTrack(st.camTrack, nextFacing);
      lsSet("kb.live.facing", st.facing);
      logEv("camera_flip", { facing: st.facing });
    }
    st.camBusy = false;
    render();
  }

  // ------------------------------------------------------------------ launcher
  function modelOptions(selAdapter, selModel) {
    const adapters = A().enabledAdapters ? A().enabledAdapters() : [];
    let html = `<option value="auto"${!selAdapter || selAdapter === "auto" ? " selected" : ""}>Auto — best available</option>`;
    for (const a of adapters) {
      const models = (a.models && a.models.length) ? a.models : [{ id: "", label: "(default model)" }];
      html += `<optgroup label="${esc(a.display_name || a.id)}${a.available ? "" : " (unavailable)"}">`;
      for (const m of models) {
        const v = `${a.id}::${m.id || ""}`;
        const sel = a.id === selAdapter && (m.id || "") === (selModel || "");
        html += `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(m.label || m.id || "(default model)")}</option>`;
      }
      html += `</optgroup>`;
    }
    return html;
  }

  function closeLauncher() {
    const pop = $("#lv-launch");
    if (pop) pop.remove();
    document.removeEventListener("pointerdown", onLauncherOutside, true);
  }
  function onLauncherOutside(e) {
    const pop = $("#lv-launch");
    if (pop && !pop.contains(e.target) && !e.target.closest("#new-chat-opts-btn,.lv-opts")) closeLauncher();
  }

  /** The new-chat launcher. opts.anchor: element to sit under; opts.onStart(session). */
  function openLauncher(opts) {
    closeLauncher();
    const o = opts || {};
    const l = st.launch;
    const pop = document.createElement("div");
    pop.id = "lv-launch";
    pop.className = "lv-launch";
    pop.setAttribute("role", "dialog");
    pop.setAttribute("aria-label", "New chat: model and start mode");
    pop.innerHTML = `
      <h4>// NEW CHAT</h4>
      <label class="lv-field"><span>Model</span><select class="lv-l-model">${modelOptions(l.adapter, l.model)}</select></label>
      <div class="lv-field"><span>Start in</span>
        <div class="vp-seg lv-l-mode" role="radiogroup" aria-label="Start mode">
          ${MODES.map(([v, t]) => `<button type="button" role="radio" data-mode="${v}" class="${v === l.mode ? "active" : ""}" aria-checked="${v === l.mode}">${t}</button>`).join("")}
        </div>
      </div>
      <p class="lv-l-hint muted small"></p>
      <label class="vp-check lv-l-remember"><input type="checkbox" class="lv-l-def"><span>Make this the default for new chats</span></label>
      <div class="lv-l-actions">
        <button type="button" class="btn ghost sm lv-l-cancel">Cancel</button>
        <button type="button" class="btn primary sm lv-l-go">${esc(o.goLabel || "Start chat")}</button>
      </div>`;
    document.body.appendChild(pop);
    let mode = l.mode;
    const hint = $(".lv-l-hint", pop);
    const HINTS = { plan: "Read-only: it plans and asks before changing anything.", edit: "Edits files; asks before risky steps.", auto: "Works unattended: edits and runs without asking." };
    const setHint = () => { hint.textContent = HINTS[mode] || ""; };
    setHint();
    pop.querySelectorAll(".lv-l-mode button").forEach((b) => {
      b.onclick = () => {
        mode = b.dataset.mode;
        pop.querySelectorAll(".lv-l-mode button").forEach((x) => { x.classList.toggle("active", x === b); x.setAttribute("aria-checked", String(x === b)); });
        setHint();
      };
    });
    $(".lv-l-cancel", pop).onclick = closeLauncher;
    $(".lv-l-go", pop).onclick = async () => {
      const v = $(".lv-l-model", pop).value;
      const [adapter, model] = v === "auto" ? ["auto", "auto"] : v.split("::");
      const choice = { adapter, model: model || "", mode };
      if ($(".lv-l-def", pop).checked || o.saveOnly) {
        try {
          const res = await post("/api/settings/launch", choice);
          st.launch = res.launch;
          if (A().setLaunchDefaults) A().setLaunchDefaults(st.launch);
        } catch (e) { toast(e.message, "err"); return; }
      }
      closeLauncher();
      if (o.saveOnly) { render(); return; }
      const over = { mode };
      if (adapter !== "auto") Object.assign(over, { adapter, model: model || "" });
      const s = await newChat(Object.assign(over, { title: o.title || "New chat" }), !!o.select);
      if (s && o.onStart) o.onStart(s);
    };
    if (o.saveOnly) { $(".lv-l-remember", pop).classList.add("hidden"); }
    // Place under the anchor, kept on screen; a bottom sheet on phones (CSS).
    const r = o.anchor ? o.anchor.getBoundingClientRect() : null;
    if (r && !matchMedia("(max-width: 720px)").matches) {
      const w = pop.offsetWidth;
      pop.style.left = `${Math.max(8, Math.min(innerWidth - w - 8, r.left))}px`;
      pop.style.top = `${Math.min(innerHeight - pop.offsetHeight - 8, r.bottom + 6)}px`;
    } else pop.classList.add("lv-sheet");
    setTimeout(() => document.addEventListener("pointerdown", onLauncherOutside, true), 0);
    const first = $(".lv-l-model", pop);
    if (first) first.focus();
  }

  // ------------------------------------------------------------------ rendering
  function cyclerHtml(compact) {
    const cur = current();
    const n = st.items.length;
    const l = st.launch;
    const isLiveTarget = live() && (cur.isNew ? !st.liveSid : cur.id === st.liveSid);
    const title = cur.isNew ? "New chat" : (cur.title || "Untitled chat");
    const sub = cur.isNew
      ? `${esc(modelLabel(l.adapter, l.model))} · ${esc(modeLabel(l.mode))} · starts with your first request`
      : `${esc(cur.adapter || "")}${cur.model ? "/" + esc(String(cur.model).split("/").pop()) : ""} · ${esc(modeLabel(cur.mode))}`;
    const dots = [];
    const maxDots = compact ? 0 : 9;
    if (maxDots) {
      const start = Math.max(0, Math.min(st.idx - Math.floor(maxDots / 2), n - maxDots));
      for (let i = start; i < Math.min(n, start + maxDots); i++) {
        dots.push(`<button type="button" class="lv-dot${i === st.idx ? " on" : ""}${i === 0 ? " new" : ""}" data-idx="${i}" aria-label="${i === 0 ? "New chat" : esc(st.items[i].title || "Chat")}"></button>`);
      }
    }
    return `
      <div class="lv-cycler${compact ? " compact" : ""}" role="group" aria-label="Choose the chat ${esc(NAME())} works in">
        <button type="button" class="lv-nav lv-prev" aria-label="Previous chat" ${st.idx <= 0 ? "disabled" : ""}>‹</button>
        <div class="lv-chat${cur.isNew ? " is-new" : ""}${isLiveTarget ? " is-live" : ""}" tabindex="0" aria-live="polite">
          <div class="lv-chat-title">${cur.isNew ? `<span class="lv-plus">＋</span>` : `<span class="lv-chat-dot"></span>`}<span>${esc(title)}</span></div>
          <div class="lv-chat-sub">${sub}${cur.isNew && !compact ? ` <button type="button" class="lv-opts" aria-label="Change model and start mode">change</button>` : ""}</div>
        </div>
        <button type="button" class="lv-nav lv-next" aria-label="Next chat" ${st.idx >= n - 1 ? "disabled" : ""}>›</button>
      </div>
      ${maxDots ? `<div class="lv-dots"><span class="lv-dots-row">${dots.join("")}</span><span class="lv-count">${st.idx === 0 ? "new" : `${st.idx} / ${n - 1}`}</span></div>` : ""}`;
  }

  function stateText() {
    if (st.connecting) return STATE_TEXT.connecting;
    if (!live()) return "";
    return (STATE_TEXT[st.agentState] || STATE_TEXT.idle).replace("{n}", NAME());
  }

  function engineState(e) {
    const s = st.status;
    if (!s) return { cls: "", text: "" };
    const es = (s.engines || {})[e] || {};
    if ((es.problems || []).length) return { cls: "warn", text: "setup needed" };
    if (es.ready) return { cls: "ok", text: "ready" };
    if (s.starting || st.busy) return { cls: "busy", text: "starting…" };
    const w = es.worker || {};
    return w.last_error ? { cls: "warn", text: "stopped" } : { cls: "", text: "" };  // starts on TALK
  }

  // The engine switch: ONE button that swaps Local <-> Cloud, on the Voice tab's orb panel and
  // the floating live bar. "Make default" saves the current one for new pages and devices.
  function swapHtml(compact) {
    const e = engine();
    const es = engineState(e);
    const other = e === "local" ? "cloud" : "local";
    const isDefault = e === defaultEngine();
    const viaMac = live() && e === "cloud" && st.route === "local";
    return `
      <button type="button" class="lv-swap-btn${compact ? " sm" : ""}" data-on="${e}" aria-label="Voice: ${ENGINES[e].name}. Switch to ${ENGINES[other].name}" title="Switch to ${ENGINES[other].name}">
        <span class="lv-swap-opt${e === "local" ? " on" : ""}">LOCAL</span><span class="lv-swap-opt${e === "cloud" ? " on" : ""}">CLOUD</span>
      </button>
      ${compact ? "" : `<div class="lv-swap-sub">
        <span class="lv-swap-parts">${ENGINES[e].parts.map(esc).join(" · ")}${viaMac ? " · <b>via local server</b>" : ""}</span>
        ${es.text && es.cls !== "ok" ? `<i class="lv-pill ${es.cls}">${es.text}</i>` : ""}
        ${isDefault ? `<span class="lv-default">★ default</span>` : `<button type="button" class="lv-make-default">Make default</button>`}
      </div>`}`;
  }
  function renderSwap() {
    const slot = document.querySelector("#tab-voice .vp-engine-slot");
    if (!slot) return;
    const html = swapHtml(false);
    if (slot._html !== html) { slot._html = html; slot.innerHTML = html; wire(slot); }
  }

  function dynHtml() {
    const s = st.status;
    const e = engine();
    const probs = s ? (((s.engines || {})[e] || {}).problems || []) : [];
    const es = (s && s.engines && s.engines[e]) || {};
    const w = es.worker || {};
    const srv = (s && s.engines && s.engines.local && s.engines.local.server) || {};
    const err = s && !st.busy && !s.starting && !es.ready ? (w.last_error || (e === "local" ? srv.last_error : "")) : "";
    const generalOk = !!(s && s.general_ready);
    const showGeneral = generalOk || e === "cloud";
    const generalRow = !showGeneral ? "" : `
      <button type="button" class="lv-general${general() ? " on" : ""}" role="switch" aria-checked="${general()}" ${generalOk ? "" : "disabled"}>
        <span class="vp-switch"></span>
        <span><b>General scope only → Gemini</b><small>${generalOk ? (general() ? "ON (forced scope): stays in Gemini for lookups, web search, and OSINT unless you explicitly name a chat." : "OFF (unified): free-tier Gemini handles searches, OSINT, timers, and smart routing across all your chats (both Local and Cloud); falls back to your open chat if all Gemini models are out.") : "Needs a Gemini key: add <code>\"google_api_key\"</code> to <code>~/.config/kb-harness/livekit.json</code>, then press Restart."}</small>${generalOk && geminiSummaryText() ? `<small class="lv-gemini-summary">${esc(geminiSummaryText())}</small>` : ""}</span>
      </button>`;
    return `
      <div class="lv-head"><h3 id="lv-h">// ${esc(NAME().toUpperCase())} DRIVES</h3><span class="lv-head-engine">${esc(ENGINES[e].name.toUpperCase())} VOICE</span></div>
      ${probs.length ? `<div class="lv-note small">${probs.map(esc).join("<br>")}${es.installable ? `<div style="margin-top:8px"><button type="button" class="btn primary sm lv-install"${st.installing ? " disabled" : ""}>${st.installing ? "Installing voice components…" : "Install Voice Components"}</button></div>` : ""}</div>` : ""}
      ${err ? `<p class="lv-note small">${esc(err)} <button type="button" class="btn ghost xs lv-restart">Restart</button></p>` : ""}
      ${cyclerHtml(false)}
      ${generalNote(false)}
      <div class="lv-live-row">
        <button type="button" class="lv-tool lv-mic${st.micOn ? "" : " off"}" ${live() ? "" : "disabled"} aria-pressed="${!st.micOn}" aria-label="${st.micOn ? "Mute" : "Unmute"} microphone">${st.micOn ? "MIC" : "MUTED"}</button>
        <button type="button" class="lv-tool lv-cam${st.camera ? " on" : ""}" ${st.camBusy ? "disabled" : ""} aria-pressed="${st.camera}" aria-label="Camera">CAM</button>
        <button type="button" class="lv-tool lv-flip" ${st.camBusy ? "disabled" : ""} title="Switch between front and back camera" aria-label="Switch to ${st.facing === "user" ? "back" : "front"} camera">⟲ ${facingLabel()}</button>
        <span class="lv-status${stateText() ? "" : " empty"}" aria-live="polite">${esc(stateText()) || "Tap TALK or say your wake word"}${live() ? ` <span class="lv-meter" title="Your microphone level"><i></i></span>` : ""}</span>
      </div>
      ${st.audioBlocked ? `<button type="button" class="lv-unmute">🔊 Tap to hear ${esc(NAME())}</button>` : ""}
      ${st.problem ? `<p class="lv-note small lv-problem" role="alert">${esc(st.problem)}</p>` : ""}
      ${generalRow}
      <details class="lv-creds-box" style="margin-top:8px">
        <summary class="small muted" style="cursor:pointer;user-select:none">Configure API Keys &amp; Cloud Voice Sign-In</summary>
        <div style="display:grid;gap:6px;margin-top:8px">
          <input type="password" class="lv-cred-google" placeholder="Gemini API key (aistudio.google.com/apikey)" autocomplete="off" />
          <input type="text" class="lv-cred-url" placeholder="LiveKit Cloud URL (wss://...livekit.cloud)" autocomplete="off" />
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
            <input type="password" class="lv-cred-key" placeholder="LiveKit API key" autocomplete="off" />
            <input type="password" class="lv-cred-secret" placeholder="LiveKit API secret" autocomplete="off" />
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
            <input type="password" class="lv-cred-eleven" placeholder="ElevenLabs API key" autocomplete="off" />
            <input type="text" class="lv-cred-voice" placeholder="ElevenLabs Voice ID" autocomplete="off" />
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn primary xs lv-save-creds">Save Keys (0600)</button>
            <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener" class="small muted">Get Gemini Key ↗</a>
            <a href="https://cloud.livekit.io/" target="_blank" rel="noopener" class="small muted">LiveKit Cloud ↗</a>
            <a href="https://elevenlabs.io/" target="_blank" rel="noopener" class="small muted">ElevenLabs ↗</a>
          </div>
        </div>
      </details>
      ${ttsBoxHtml()}`;
  }

  function greetingEnabled() { return !st.status || st.status.greeting_enabled !== false; }
  function greetingsList() {
    const arr = st.status && Array.isArray(st.status.greetings) ? st.status.greetings.filter((x) => String(x || "").trim()) : [];
    if (arr.length) return arr;
    const single = (st.status && st.status.greeting_text) || `${NAME()} here.`;
    return [single];
  }
  async function saveGreetings(enabled, list, prewarm) {
    st.greetingBusy = true; render();
    try {
      const payload = { greeting_enabled: !!enabled, prewarm: !!prewarm };
      if (Array.isArray(list)) payload.greetings = list;
      st.status = await post("/api/livekit/settings", payload);
      st.greetingDraft = "";
      toast(!enabled ? "Check-in greetings off (chime only)" : (st.status.greeting_cached ? "Greetings saved & cached" : "Greetings saved"), "ok");
    } catch (e) { toast(e.message || "Could not save greetings", "err"); }
    finally { st.greetingBusy = false; render(); }
  }

  function ttsBoxHtml() {
    const cv = (st.status && st.status.custom_voice) || {};
    const mode = ttsMode();
    const isDef = mode === defaultTtsMode();
    const e = engine();
    const opts = [
      ["system", "System"],
      ["custom", "Custom clone", !cv.ready],
    ];
    if (e === "cloud") opts.push(["elevenlabs", "ElevenLabs"]);
    const btns = opts.map(([id, label, dis]) =>
      `<button type="button" class="lv-tts-opt${mode === id ? " on" : ""}" data-tts="${id}" ${dis ? "disabled" : ""}>${esc(label)}</button>`
    ).join("");
    const defCtrl = isDef
      ? `<span class="lv-default small">★ default</span>`
      : `<button type="button" class="lv-make-default lv-tts-default small">Make default</button>`;
    // Several cloned voices: pick which one KB Assistant speaks with (switches live, mid-call too).
    const voices = Array.isArray(cv.voices) ? cv.voices : [];
    const picker = mode === "custom" && cv.ready && voices.length > 1
      ? `<div class="lv-tts-row"><span class="muted small">Custom voice</span><select class="lv-cv-pick" aria-label="Custom voice"${st.cvBusy ? " disabled" : ""}>${voices.map((v) =>
          `<option value="${esc(v.id)}"${v.id === cv.active_id ? " selected" : ""}>${esc(v.name || v.id)}</option>`).join("")}</select></div>`
      : "";
    return `<div class="lv-tts-box">
      <div class="lv-tts-row"><span class="muted small">Voice output</span>${defCtrl}<div class="lv-tts-seg" role="group" aria-label="Voice output">${btns}</div></div>
      ${picker}
    </div>`;
  }

  function greetingSlotHtml() {
    const cv = (st.status && st.status.custom_voice) || {};
    const mode = ttsMode();
    const customOn = mode === "custom" && cv.ready;
    const gOn = greetingEnabled();
    const list = greetingsList();
    const cachedMap = (st.status && st.status.greetings_cached) || {};
    const allCached = !!(st.status && st.status.greeting_cached);
    const dis = st.greetingBusy ? " disabled" : "";
    const statusPill = !gOn
      ? `<span class="lv-greet-tag muted small">Chime only</span>`
      : (customOn
        ? `<span class="lv-greet-tag small${allCached ? " ok" : ""}">${st.greetingBusy ? "Caching…" : (allCached ? "✓ All cached" : "Needs cache")}</span>`
        : `<span class="lv-greet-tag muted small">Chime + voice</span>`);
    const rows = !gOn ? "" : `<ul class="lv-greet-list">${list.map((phrase, idx) => {
      const isC = !!cachedMap[phrase];
      const tag = customOn ? `<span class="lv-greet-tag small${isC ? " ok" : ""}">${isC ? "✓ cached" : "uncached"}</span>` : "";
      const edit = `<button type="button" class="btn ghost xs lv-greet-edit-btn" data-idx="${idx}" aria-label="Edit greeting"${dis}>Edit</button>`;
      const del = list.length > 1 ? `<button type="button" class="btn ghost xs lv-greet-del" data-idx="${idx}" aria-label="Remove greeting"${dis}>×</button>` : "";
      return `<li class="lv-cv-row lv-greet-item"><span class="lv-greet-phrase">${esc(phrase)}</span>${tag}${edit}${del}</li>`;
    }).join("")}</ul>`;
    const addRow = !gOn ? "" : `<div class="lv-greet-edit">
      <input type="text" class="lv-greet-input" value="${esc(st.greetingDraft || "")}" maxlength="160" placeholder="Add another greeting (e.g. Listening, what's up?)…" aria-label="New check-in greeting"${dis}>
      <button type="button" class="btn ghost xs lv-greet-add"${dis}>${st.greetingBusy ? "Saving…" : (customOn ? "+ Add & Cache" : "+ Add")}</button>
      ${customOn && !allCached ? `<button type="button" class="btn ghost xs lv-greet-cache-all"${dis}>Cache all</button>` : ""}
    </div>`;
    return `<div class="lv-cv-head">
      <div class="lv-tts-row">
        <b>Check-in greetings</b>
        ${statusPill}
        <button type="button" class="lv-tts-opt lv-greet-toggle${gOn ? " on" : ""}" role="switch" aria-checked="${gOn}"${dis}>${gOn ? "On" : "Off"}</button>
      </div>
      <span class="muted small">${gOn ? "Spoken right after the ready chime (picks one at random when you add several; cached per custom voice)." : "Spoken check-in is off — you'll hear the ready-to-listen chime alone."}</span>
    </div>${rows}${addRow}`;
  }

  function renderGreetingSlot() {
    const slot = $("#lv-greeting-slot");
    if (!slot) return;
    const typing = document.activeElement && slot.contains(document.activeElement) && document.activeElement.classList.contains("lv-greet-input");
    if (typing) return;
    const html = greetingSlotHtml();
    if (slot._html !== html) { slot._html = html; slot.innerHTML = html; wire(slot); }
  }

  function customVoiceSlotHtml() {
    const cv = (st.status && st.status.custom_voice) || {};
    if (!cv.installed) {
      const pkg = cv.install_pkg || "chatterbox-tts";
      const lbl = cv.install_label || `Install Local Voice Cloning (${pkg})`;
      const backend = cv.backend_label || "this machine";
      return `<div class="lv-cv-head"><b>Custom cloned voice</b></div>
        <p class="muted small">Local zero-shot voice cloning runs privately on ${esc(backend)} (never uploaded to the cloud).</p>
        <button type="button" class="btn primary xs lv-cv-install"${st.cvBusy ? " disabled" : ""}>${st.cvBusy === "install" ? `Installing ${esc(pkg)}…` : esc(lbl)}</button>`;
    }
    const voices = Array.isArray(cv.voices) ? cv.voices : [];
    const engines = Array.isArray(cv.engines) ? cv.engines : [];
    const dis = st.cvBusy ? " disabled" : "";
    const isReady = !!cv.ready;
    const prepState = cv.prep_state || (isReady ? "ready" : "idle");
    const engineRow = engines.length > 1
      ? `<div class="lv-tts-row"><span class="muted small">Local engine</span><select class="lv-cv-engine" aria-label="Local voice cloning engine"${dis}>${engines.map((e) =>
          `<option value="${esc(e.id)}"${e.id === cv.engine ? " selected" : ""}${e.installed ? "" : " disabled"}>${esc(e.label)}${e.installed ? "" : " (not installed)"}</option>`).join("")}</select></div>`
      : "";
    let prepRow = "";
    if (voices.length) {
      if (prepState === "preparing") {
        const secs = Math.max(0, Math.round(Number(cv.prep_elapsed_s || 0)));
        const stage = cv.prep_stage || "Preparing local voice model…";
        prepRow = `<div class="lv-cv-prep" role="status" aria-live="polite" style="margin:6px 0 8px;padding:8px 10px;border:1px solid var(--border);border-radius:6px;background:rgba(255,255,255,.02);">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:5px;">
            <span class="small"><b>⏳ Preparing voice…</b> ${esc(stage)}</span>
            <span class="muted small">${secs}s</span>
          </div>
          <div style="height:4px;border-radius:2px;background:rgba(255,255,255,.08);overflow:hidden;">
            <div style="height:100%;width:45%;background:var(--accent);border-radius:2px;animation:lv-pulse 1.4s ease-in-out infinite alternate;"></div>
          </div>
          <div class="muted small" style="margin-top:4px;">Test and Custom clone will unlock automatically once the model is loaded.</div>
        </div>`;
      } else if (prepState === "error") {
        prepRow = `<div class="lv-cv-prep err" role="alert" style="margin:6px 0 8px;padding:8px 10px;border:1px solid var(--danger,#f87171);border-radius:6px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <span class="small"><b>Voice failed to load:</b> ${esc(cv.prep_error || "Unknown error")}</span>
            <button type="button" class="btn ghost xs lv-cv-retry"${dis}>Retry</button>
          </div>
        </div>`;
      } else if (isReady) {
        prepRow = `<div class="lv-cv-prep ok" style="margin:4px 0 6px;"><span class="small" style="color:var(--ok,#4ade80);">● Voice model ready</span></div>`;
      } else {
        prepRow = `<div class="lv-cv-prep" style="margin:6px 0 8px;display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span class="muted small">Voice model not loaded yet.</span>
          <button type="button" class="btn ghost xs lv-cv-retry"${dis}>Load model</button>
        </div>`;
      }
    }
    const useDis = (st.cvBusy || !isReady) ? " disabled" : "";
    const rows = voices.map((v) => {
      const active = v.id === cv.active_id;
      const busy = (k) => st.cvBusy === `${k}:${v.id}`;
      return `<li class="lv-cv-row lv-cv-item${active ? " on" : ""}" data-vid="${esc(v.id)}">
           <span class="muted small lv-cv-name"><b>${esc(v.name || v.id)}</b> (${v.duration_s ? `${v.duration_s}s` : "ready"})</span>
           ${active ? `<span class="lv-default small">${isReady ? "★ in use" : "⏳ loading"}</span>` : `<button type="button" class="btn ghost xs lv-cv-use"${dis}>Use</button>`}
           <button type="button" class="btn ghost xs lv-cv-test"${useDis} title="${isReady ? "Play a short sample in this voice" : "Available once the voice model finishes loading"}">${busy("test") ? "Testing…" : "Test"}</button>
           <button type="button" class="btn ghost xs lv-cv-rename"${dis}>Rename</button>
           <button type="button" class="btn ghost xs lv-cv-del"${dis}>${busy("del") ? "Removing…" : "Remove"}</button></li>`;
    }).join("");
    const list = voices.length ? `<ul class="lv-cv-list">${rows}</ul>` : "";
    const add = `<div class="lv-cv-row"><span class="muted small">${voices.length ? "Add another voice" : "Upload a 6–15 s voice clip (.mp3/.wav/.m4a) to clone locally."}</span>
           <button type="button" class="btn ghost xs lv-cv-upload"${dis}>${st.cvBusy === "upload" ? "Cloning…" : (voices.length ? "+ Add voice" : "Upload sample")}</button></div>`;
    const body = engineRow + prepRow + list + add;
    const backend = cv.backend_label || "this machine";
    const inDocker = !!(st.status && st.status.in_docker);
    const nodeIp = (st.status && st.status.local_node_ip) || "";
    const dockerBox = inDocker
      ? `<details class="lv-docker-ip" style="margin-top:8px;padding-top:6px;border-top:1px solid var(--border)"${nodeIp === "127.0.0.1" ? " open" : ""}>
          <summary class="small muted" style="cursor:pointer;user-select:none">Docker + Firefox Local Voice IP (${esc(nodeIp || "auto")})</summary>
          <p class="muted small" style="margin:5px 0">Firefox blocks <code>127.0.0.1</code> WebRTC ICE candidates by default. Start Docker with <code>python3 core/skills/setup/install.py --docker</code>, or enter your host LAN IP below (or enable <code>media.peerconnection.ice.loopback</code> in <code>about:config</code>).</p>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <input type="text" class="lv-node-ip-input" value="${esc(nodeIp === "127.0.0.1" ? "" : nodeIp)}" placeholder="Host LAN IP (e.g. 192.168.1.50)" style="flex:1;min-width:160px" />
            <button type="button" class="btn ghost xs lv-node-ip-save">Apply &amp; Restart Voice</button>
          </div>
        </details>`
      : "";
    return `<div class="lv-cv-head"><b>Custom cloned voice</b><span class="muted small">Runs locally on ${esc(backend)} (never uploaded to the cloud).</span></div>${body}${dockerBox}<input type="file" class="lv-cv-file hidden" accept="audio/*">`;
  }

  let _cvPrepTimer = null;
  let _cvAutoPrepTried = false;
  function scheduleCvPrepPoll() {
    clearTimeout(_cvPrepTimer);
    _cvPrepTimer = null;
    const cv = (st.status && st.status.custom_voice) || {};
    if (!cv.installed || !cv.configured) { _cvAutoPrepTried = false; return; }
    if (cv.ready) { _cvAutoPrepTried = false; return; }
    if (cv.prep_state === "idle" && !_cvAutoPrepTried) {
      _cvAutoPrepTried = true;
      post("/api/livekit/custom-voice/prepare", {}).then((res) => {
        if (res && st.status) { st.status.custom_voice = res; render(); }
      }).catch(() => {});
      return;
    }
    if (cv.prep_state === "preparing") {
      _cvPrepTimer = setTimeout(async () => {
        try {
          const r = await fetch("/api/livekit/custom-voice", { credentials: "same-origin" });
          if (r.ok) {
            const next = await r.json();
            const wasReady = !!(st.status && st.status.custom_voice && st.status.custom_voice.ready);
            if (st.status) st.status.custom_voice = next;
            if (!wasReady && next.ready) {
              toast("Custom voice model is ready! You can test or use it now.", "ok");
              await setTtsMode("custom");
            } else if (next.prep_state === "error") {
              toast(`Voice model failed to load: ${next.prep_error || "error"}`, "err", 8000);
            }
            render();
          }
        } catch {}
      }, 2000);
    }
  }

  function renderCustomVoiceSlot() {
    const slot = $("#lv-custom-voice-slot");
    if (!slot) return;
    const html = customVoiceSlotHtml();
    if (slot._html !== html) { slot._html = html; slot.innerHTML = html; wire(slot); }
    scheduleCvPrepPoll();
  }

  async function uploadCustomVoice(file) {
    if (!file) return;
    if (file.size > 25 * 1024 * 1024) { toast("Audio sample must be under 25 MB", "err"); return; }
    const guess = (file.name || "Custom voice").replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim().slice(0, 60) || "Custom voice";
    const asked = window.prompt("Name this voice", guess);
    if (asked === null) return;  // cancelled: nothing uploaded
    const name = asked.trim().slice(0, 60) || guess;
    st.cvBusy = "upload"; render();
    try {
      const b64 = await new Promise((resolve, reject) => {
        const r = new FileReader();
        r.onload = () => resolve(String(r.result || ""));
        r.onerror = () => reject(new Error("Could not read file"));
        r.readAsDataURL(file);
      });
      const res = await post("/api/livekit/custom-voice", { audio_b64: b64, filename: file.name || "sample.mp3", name });
      cvApplied(res);
      if (res && res.ready) {
        await setTtsMode("custom");
        // First voice ever: it becomes the saved default. Later voices never override a saved default.
        if ((res.voices || []).length === 1) {
          try { st.status = await post("/api/livekit/settings", { tts_mode: "custom" }); lsSet("kb.live.tts_mode", ""); } catch { /* localStorage still holds custom */ }
        }
        toast(`Custom voice ready (${res.name || name})`, "ok");
      } else {
        toast(`Voice clip saved (${res.name || name}) — preparing model now…`, "info", 5000);
      }
    } catch (e) { toast(e.message || "Voice upload failed", "err"); }
    finally { st.cvBusy = ""; render(); }
  }
  function cvApplied(res) { if (st.status && res) st.status.custom_voice = res; }
  async function selectCustomVoice(vid) {
    if (!vid) return;
    st.cvBusy = `use:${vid}`; render();
    try {
      const res = await post("/api/livekit/custom-voice/select", { voice_id: vid });
      cvApplied(res);
      // The worker reads the chosen voice on every sentence, so a live call switches right away.
      if (ttsMode() !== "custom") await setTtsMode("custom");
      const v = (res.voices || []).find((x) => x.id === vid);
      toast(`Voice: ${(v && v.name) || vid}`, "ok");
    } catch (e) { toast(e.message || "Couldn't switch voice", "err"); }
    finally { st.cvBusy = ""; render(); }
  }
  async function selectCustomEngine(eng) {
    if (!eng) return;
    st.cvBusy = `eng:${eng}`; render();
    try {
      const res = await post("/api/livekit/custom-voice/engine", { engine: eng });
      cvApplied(res);
      await refresh();
      const item = (res.engines || []).find((x) => x.id === res.engine);
      toast(`Local voice engine: ${(item && item.label) || eng}`, "ok");
    } catch (e) { toast(e.message || "Couldn't switch engine", "err"); }
    finally { st.cvBusy = ""; render(); }
  }
  async function renameCustomVoice(vid) {
    const cur = (((st.status && st.status.custom_voice) || {}).voices || []).find((x) => x.id === vid);
    const name = (window.prompt("Rename voice", (cur && cur.name) || vid) || "").trim().slice(0, 60);
    if (!name || (cur && name === cur.name)) return;
    try { cvApplied(await post("/api/livekit/custom-voice/rename", { voice_id: vid, name })); render(); }
    catch (e) { toast(e.message || "Rename failed", "err"); }
  }
  async function previewCustomVoice(vid) {
    st.cvBusy = `test:${vid || ""}`; render();
    try {
      const csrf = A().csrf ? A().csrf() : "";
      const r = await fetch("/api/livekit/custom-voice/preview", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ text: `${NAME()} here. Your custom local voice is ready.`, voice_id: vid || "" }),
      });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`);
      const url = URL.createObjectURL(await r.blob());
      const a = new Audio(url);
      a.onended = () => URL.revokeObjectURL(url);
      await a.play();
    } catch (e) { toast(e.message || "Preview failed", "err"); }
    finally { st.cvBusy = ""; render(); }
  }
  async function removeCustomVoice(vid) {
    const cur = (((st.status && st.status.custom_voice) || {}).voices || []).find((x) => x.id === vid);
    if (!window.confirm(`Remove the voice “${(cur && cur.name) || vid}”? This deletes its sample from this host.`)) return;
    st.cvBusy = `del:${vid}`; render();
    try {
      const csrf = A().csrf ? A().csrf() : "";
      const r = await fetch(`/api/livekit/custom-voice?voice_id=${encodeURIComponent(vid || "")}`, { method: "DELETE", credentials: "same-origin", headers: { "X-CSRF-Token": csrf } });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const res = await r.json();
      cvApplied(res);
      if (!res.configured && ttsMode() === "custom") lsSet("kb.live.tts_mode", "auto");
      toast("Custom voice removed", "info");
    } catch (e) { toast(e.message || "Remove failed", "err"); }
    finally { st.cvBusy = ""; render(); }
  }

  // General on: say plainly that requests stay with the assistant (Gemini) and never reach the
  // chat on screen or in the picker, so nobody waits for a chat that was never asked.
  function generalNote(compact) {
    if (!general()) return "";
    const a = A();
    const sid = (current() && !current().isNew && current().id) || (a.currentSessionId && a.currentSessionId()) || "";
    const chat = sid && (a.sessions ? a.sessions() : []).find((x) => x.id === sid);
    const title = chat ? `“${chat.title || "this chat"}”` : "a chat";
    if (compact) return `<span class="lv-general-note sm" title="General is on: requests go to ${esc(NAME())} (Gemini), not to ${esc(title)}">GENERAL · not sent to the chat</span>`;
    return `<p class="lv-note small lv-general-note" role="note">General is on: what you say stays with ${esc(NAME())} (Gemini) and is <b>not sent to ${esc(title)}</b>. Say “tell the chat …” to send one request there, or turn General off below.</p>`;
  }

  function barHtml() {
    const dotState = st.connecting ? "connecting" : (st.agentState || "idle");
    return `
      <span class="lv-bar-dot" data-state="${esc(dotState)}" aria-hidden="true"></span>
      ${swapHtml(true)}
      ${cyclerHtml(true)}
      ${generalNote(true)}
      <span class="lv-bar-state">${esc(st.problem || stateText())}</span>
      ${live() ? `<span class="lv-meter" title="Your microphone level"><i></i></span>` : ""}
      ${st.audioBlocked ? `<button type="button" class="lv-unmute sm">🔊 Tap to hear</button>` : ""}
      <button type="button" class="lv-tool lv-mic${st.micOn ? "" : " off"}" aria-label="${st.micOn ? "Mute" : "Unmute"} microphone">${st.micOn ? "MIC" : "MUTED"}</button>
      <button type="button" class="lv-tool lv-cam${st.camera ? " on" : ""}" ${st.camBusy ? "disabled" : ""} aria-label="Camera">CAM</button>
      ${st.camera ? `<button type="button" class="lv-tool lv-flip" ${st.camBusy ? "disabled" : ""} title="Switch front/back camera" aria-label="Switch to ${st.facing === "user" ? "back" : "front"} camera">⟲ ${facingLabel()}</button>` : ""}
      <button type="button" class="lv-call end sm" aria-label="End the call">■</button>`;
  }

  function wire(root) {
    root.querySelectorAll(".lv-prev").forEach((b) => { b.onclick = () => cycle(-1); });
    root.querySelectorAll(".lv-next").forEach((b) => { b.onclick = () => cycle(1); });
    root.querySelectorAll(".lv-dot").forEach((b) => { b.onclick = () => { st.idx = Number(b.dataset.idx); st.pickedAt = Date.now(); render(); if (live()) setTarget(current().id || ""); }; });
    root.querySelectorAll(".lv-chat").forEach((el) => {
      el.onkeydown = (e) => { if (e.key === "ArrowLeft") { e.preventDefault(); cycle(-1); } if (e.key === "ArrowRight") { e.preventDefault(); cycle(1); } };
      let x0 = null;
      el.ontouchstart = (e) => { x0 = e.touches[0].clientX; };
      el.ontouchend = (e) => { if (x0 == null) return; const dx = e.changedTouches[0].clientX - x0; x0 = null; if (Math.abs(dx) > 40) cycle(dx < 0 ? 1 : -1); };
      el.onclick = (e) => { if (!e.target.closest(".lv-opts") && !current().isNew && A().focusChat) A().focusChat(current().id); };
    });
    root.querySelectorAll(".lv-opts").forEach((b) => { b.onclick = (e) => { e.stopPropagation(); openLauncher({ anchor: b, saveOnly: true, goLabel: "Save" }); }; });
    root.querySelectorAll(".lv-call").forEach((b) => { b.onclick = () => toggle({ via: "button" }); });
    root.querySelectorAll(".lv-mic").forEach((b) => { b.onclick = toggleMic; });
    root.querySelectorAll(".lv-cam").forEach((b) => { b.onclick = toggleCamera; });
    root.querySelectorAll(".lv-flip").forEach((b) => { b.onclick = flipCamera; });
    root.querySelectorAll(".lv-swap-btn").forEach((b) => { b.onclick = swapEngine; });
    root.querySelectorAll(".lv-make-default").forEach((b) => { b.onclick = makeDefault; });
    root.querySelectorAll(".lv-general").forEach((b) => { b.onclick = () => setGeneral(!general()); });
    root.querySelectorAll(".lv-gemini-probe").forEach((b) => { b.onclick = probeGeminiPool; });
    root.querySelectorAll(".lv-tts-opt").forEach((b) => { if (b.dataset.tts) b.onclick = () => setTtsMode(b.dataset.tts); });
    root.querySelectorAll(".lv-tts-default").forEach((b) => { b.onclick = makeDefaultTtsMode; });
    root.querySelectorAll(".lv-greet-toggle").forEach((b) => {
      b.onclick = () => {
        const next = !greetingEnabled();
        saveGreetings(next, undefined, next);
      };
    });
    const gInp = $(".lv-greet-input", root);
    const addFromInput = () => {
      const val = ((gInp && gInp.value) || "").trim();
      if (!val) return;
      const next = [...greetingsList(), val].slice(0, 12);
      saveGreetings(true, next, true);
    };
    if (gInp) {
      gInp.oninput = () => { st.greetingDraft = gInp.value; };
      gInp.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); addFromInput(); } };
    }
    root.querySelectorAll(".lv-greet-add").forEach((b) => { b.onclick = addFromInput; });
    root.querySelectorAll(".lv-greet-cache-all").forEach((b) => { b.onclick = () => saveGreetings(true, greetingsList(), true); });
    root.querySelectorAll(".lv-greet-edit-btn").forEach((b) => {
      b.onclick = () => {
        const idx = Number(b.dataset.idx);
        const cur = greetingsList();
        const nextVal = window.prompt("Edit check-in greeting:", cur[idx] || "");
        if (nextVal === null) return;
        const cleaned = nextVal.trim().slice(0, 160);
        if (!cleaned || cleaned === cur[idx]) return;
        const next = cur.slice();
        next[idx] = cleaned;
        saveGreetings(true, next, ttsMode() === "custom");
      };
    });
    root.querySelectorAll(".lv-cv-install").forEach((b) => {
      b.onclick = async () => {
        if (st.cvBusy) return;
        st.cvBusy = "install";
        renderCustomVoiceSlot();
        const pkg = ((st.status && st.status.custom_voice) || {}).install_pkg || "local voice cloning";
        toast(`Installing ${pkg} for local voice cloning (1–3 min)...`, "info", 7000);
        try {
          const res = await post("/api/livekit/install", { components: ["custom_voice"] });
          if (res && res.status) st.status = res.status;
          if (res && res.ok && st.status && st.status.custom_voice && st.status.custom_voice.installed) {
            toast("Local voice cloning installed! You can now upload a voice sample.", "ok");
          } else {
            toast((res && res.errors && res.errors.join("; ")) || "Install completed, but the voice engine could not be loaded.", "err", 9000);
          }
        } catch (err) {
          toast((err && err.message) || "Install failed", "err", 7000);
        } finally {
          st.cvBusy = "";
          render();
        }
      };
    });
    root.querySelectorAll(".lv-greet-del").forEach((b) => {
      b.onclick = () => {
        const idx = Number(b.dataset.idx);
        const next = greetingsList().filter((_, i) => i !== idx);
        if (next.length) saveGreetings(true, next, false);
      };
    });
    root.querySelectorAll(".lv-node-ip-save").forEach((b) => {
      b.onclick = async () => {
        const inp = root.querySelector(".lv-node-ip-input");
        const val = (inp && inp.value || "").trim();
        b.disabled = true;
        b.textContent = "Applying…";
        try {
          const res = await post("/api/livekit/node-ip", { node_ip: val });
          if (res && res.status) st.status = res.status;
          toast(val ? `Local voice IP set to ${val} and restarted.` : "Local voice IP reset to default.", "ok");
          render();
        } catch (err) {
          toast((err && err.message) || "Could not update host IP", "err", 7000);
          b.disabled = false;
          b.textContent = "Apply & Restart Voice";
        }
      };
    });
    root.querySelectorAll(".lv-cv-retry").forEach((b) => {
      b.onclick = async () => {
        if (st.cvBusy) return;
        try {
          const res = await post("/api/livekit/custom-voice/prepare", {});
          if (res && st.status) st.status.custom_voice = res;
          render();
        } catch (err) {
          toast((err && err.message) || "Failed to prepare voice model", "err", 6000);
        }
      };
    });
    const cvFile = $(".lv-cv-file", root);
    if (cvFile) cvFile.onchange = () => { if (cvFile.files && cvFile.files[0]) uploadCustomVoice(cvFile.files[0]); cvFile.value = ""; };
    root.querySelectorAll(".lv-cv-upload").forEach((b) => { b.onclick = () => { if (cvFile) cvFile.click(); }; });
    const vidOf = (b) => { const li = b.closest(".lv-cv-item"); return li ? li.dataset.vid : ""; };
    root.querySelectorAll(".lv-cv-test").forEach((b) => { b.onclick = () => previewCustomVoice(vidOf(b)); });
    root.querySelectorAll(".lv-cv-del").forEach((b) => { b.onclick = () => removeCustomVoice(vidOf(b)); });
    root.querySelectorAll(".lv-cv-use").forEach((b) => { b.onclick = () => selectCustomVoice(vidOf(b)); });
    root.querySelectorAll(".lv-cv-rename").forEach((b) => { b.onclick = () => renameCustomVoice(vidOf(b)); });
    root.querySelectorAll(".lv-cv-pick").forEach((s) => { s.onchange = () => selectCustomVoice(s.value); });
    root.querySelectorAll(".lv-cv-engine").forEach((s) => { s.onchange = () => selectCustomEngine(s.value); });
    root.querySelectorAll(".lv-restart").forEach((b) => { b.onclick = restartEngine; });
    root.querySelectorAll(".lv-save-creds").forEach((b) => {
      b.onclick = async () => {
        const box = b.closest(".lv-creds-box");
        const val = (sel) => ((box && box.querySelector(sel) && box.querySelector(sel).value) || "").trim();
        const payload = {
          google_api_key: val(".lv-cred-google"),
          livekit_url: val(".lv-cred-url"),
          api_key: val(".lv-cred-key"),
          api_secret: val(".lv-cred-secret"),
          eleven_api_key: val(".lv-cred-eleven"),
          voice_id: val(".lv-cred-voice"),
        };
        if (!Object.values(payload).some(Boolean)) {
          toast("Enter at least one key to save.", "err");
          return;
        }
        b.disabled = true;
        b.textContent = "Saving…";
        try {
          const res = await post("/api/livekit/credentials", payload);
          if (res && res.status) st.status = res.status;
          toast("API keys saved (mode 0600)!", "ok");
          render();
        } catch (err) {
          toast((err && err.message) || "Could not save API keys", "err");
          b.disabled = false;
          b.textContent = "Save Keys (0600)";
        }
      };
    });
    root.querySelectorAll(".lv-install").forEach((b) => {
      b.onclick = async () => {
        if (st.installing) return;
        st.installing = true;
        render();
        toast("Installing Voice & LiveKit components (this can take 1–2 min)...", "info", 6000);
        try {
          const res = await post("/api/livekit/install", { engine: engine() });
          if (res && res.status) st.status = res.status;
          if (res && res.ok) {
            toast("Voice components installed!", "ok");
          } else {
            const msg = (res && res.errors && res.errors.length) ? res.errors.join("; ") : "Some voice components failed to install.";
            toast(msg, "err", 8000);
          }
          if (global.HermesVoice && global.HermesVoice.refresh) {
            try { await global.HermesVoice.refresh(); } catch (_) {}
          }
        } catch (err) {
          toast((err && err.message) || "Voice install failed", "err", 8000);
        } finally {
          st.installing = false;
          render();
        }
      };
    });
    root.querySelectorAll(".lv-unmute").forEach((b) => { b.onclick = async () => {
      unlockAudio();
      if (!st.room) return;
      try { await st.room.startAudio(); } catch { /* still blocked */ }
      document.querySelectorAll("audio.lv-audio").forEach(playAudio);
      st.audioBlocked = !st.room.canPlaybackAudio; logEv("unmute-tap", { canPlayback: st.room.canPlaybackAudio }); render();
    }; });
  }

  // The card: a re-rendered part, plus a camera preview and transcript that stay put (so the
  // video doesn't flicker or restart on every render).
  function ensureCard() {
    const cards = document.querySelector("#tab-voice .vp-cards");
    if (!cards) return null;
    let card = $("#lv-card");
    if (!card) {
      card = document.createElement("section");
      card.id = "lv-card";
      card.className = "vp-card lv-card";
      card.setAttribute("aria-labelledby", "lv-h");
      card.innerHTML = `<div class="lv-dyn"></div>
        <div class="lv-cam-wrap hidden">
          <video class="lv-preview" muted playsinline autoplay></video>
          <div class="lv-cam-hud">
            <span class="lv-cam-pill"><i class="lv-cam-dot" aria-hidden="true"></i><span class="lv-cam-lens">BACK CAM</span></span>
            <div class="lv-cam-actions">
              <button type="button" class="lv-cam-btn lv-cam-flip" title="Switch front/back camera" aria-label="Switch camera">⟲ Flip</button>
              <button type="button" class="lv-cam-btn lv-cam-close" title="Turn camera off" aria-label="Turn camera off">✕</button>
            </div>
          </div>
          <div class="lv-cam-foot"><span class="lv-cam-tag">${esc(NAME())} sees this frame on voice &amp; text turns</span></div>
        </div>
        <div class="lv-drops hidden" aria-live="polite"></div>
        <div class="lv-chat-box">
          <div class="lv-chat-head">
            <span class="lv-chat-label">// ${esc(NAME().toUpperCase())} CHAT</span>
            <span class="lv-chat-mode"></span>
            <button type="button" class="btn ghost xs lv-clear hidden">Clear</button>
          </div>
          <div class="lv-transcript" aria-live="polite"></div>
          <form class="lv-text-form" autocomplete="off">
            <span class="lv-text-cam hidden" title="Camera snapshot will be attached">📷</span>
            <input type="text" class="lv-text-input" maxlength="4000" placeholder="Message ${esc(NAME())}…" aria-label="Text ${esc(NAME())}">
            <button type="submit" class="lv-text-send">Send</button>
          </form>
        </div>
        <p class="muted small lv-keys">‹ › picks the chat ${esc(NAME())} works in (＋ New chat starts one with your first request). Mid-call, say “next chat”, “new chat in plan mode”, “switch to the … chat”, “which chat”.<span class="lv-shortcuts"> Alt+L talk · Alt+[ ] switch chat · Alt+E swap Local/Cloud</span></p>`;
      cards.insertBefore(card, cards.firstChild);
      $(".lv-clear", card).onclick = clearHistory;
      const camFlip = $(".lv-cam-flip", card);
      if (camFlip) camFlip.onclick = flipCamera;
      const camClose = $(".lv-cam-close", card);
      if (camClose) camClose.onclick = toggleCamera;
      const tForm = $(".lv-text-form", card);
      if (tForm) tForm.onsubmit = onTextSubmit;
      if ("IntersectionObserver" in global) {
        new IntersectionObserver((entries) => { st.cardVisible = entries.some((e) => e.isIntersecting); renderBar(); }).observe(card);
      }
    }
    return card;
  }
  function ensureBar() {
    let bar = $("#lv-bar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "lv-bar";
      bar.className = "lv-bar hidden";
      bar.setAttribute("role", "region");
      bar.setAttribute("aria-label", `${NAME()} call`);
      document.body.appendChild(bar);
    }
    return bar;
  }

  // With Chat on screen the call bar docks onto the top edge of the composer (like the voice
  // status chip), so it never hovers over the messages; in other views it floats bottom-right.
  function placeBar(bar) {
    const form = document.getElementById("chat-form");
    const dock = form && form.parentElement;
    const inChat = !!(dock && A().isViewVisible && A().isViewVisible("chat") && dock.offsetParent);
    // Keep the voice chip immediately above the composer so its own docking placement stays valid.
    const orb = dock && dock.querySelector("#hermes-orb");
    if (inChat && bar.parentElement !== dock) dock.insertBefore(bar, orb && orb.parentElement === dock ? orb : form);
    else if (!inChat && bar.parentElement !== document.body) document.body.appendChild(bar);
    bar.classList.toggle("docked", inChat);
  }

  function render() {
    const card = ensureCard();
    // Only rebuild what changed: a rebuild between mouse-down and mouse-up loses the click,
    // and never clobber the greeting text input while the user is typing in it.
    if (card) {
      const dyn = $(".lv-dyn", card);
      const typingGreeting = document.activeElement && dyn.contains(document.activeElement) && document.activeElement.classList.contains("lv-greet-input");
      if (!typingGreeting) {
        const html = dynHtml();
        if (dyn._html !== html) { dyn._html = html; dyn.innerHTML = html; wire(dyn); }
      }
    }
    renderSwap();
    renderCustomVoiceSlot();
    renderGreetingSlot();
    renderGeminiCard();
    renderBar();
    renderScreenCards();
    renderTranscript();
    renderPreview();
    renderOrb();
  }
  function renderBar() {
    const bar = ensureBar();
    const show = (live() || st.connecting) && !st.cardVisible;
    bar.classList.toggle("hidden", !show);
    if (show) { const html = barHtml(); if (bar._html !== html) { bar._html = html; bar.innerHTML = html; wire(bar); } }
    else bar._html = "";
    placeBar(bar);
  }
  function renderTranscript() {
    const box = $("#lv-card .lv-transcript");
    if (!box) return;
    const all = st.past.map((l) => ({ ...l, old: true })).concat(st.lines).filter((l) => l.text.trim()).map((l, i) => ({ ...l, i })).slice(-40);
    const clr = $("#lv-card .lv-clear");
    if (clr) clr.classList.toggle("hidden", !st.past.length);
    const modeEl = $("#lv-card .lv-chat-mode");
    if (modeEl) {
      const gOk = !!(st.status && st.status.general_ready);
      modeEl.textContent = !gOk ? "CHAT ONLY" : (general() ? "GEMINI ONLY" : "UNIFIED");
    }
    const camChip = $("#lv-card .lv-text-cam");
    if (camChip) camChip.classList.toggle("hidden", !(st.camera && st.camTrack));
    let html = "";
    if (!all.length) {
      html = `<div class="lv-chat-empty">Ask ${esc(NAME())} by voice or type below — shared thread, attaches camera automatically when CAM is on.</div>`;
    } else {
      html = all.map((l) => {
        const isYou = l.who === "you";
        const thinking = !isYou && l.thinking;
        const routeBadge = l.old && isYou && l.route === "chat" ? `<span class="lv-msg-tag">→ chat</span>` : "";
        const camBadge = l.withCam ? `<span class="lv-msg-tag">📷</span>` : "";
        const body = thinking
          ? `<span class="lv-thinking"><i></i><i></i><i></i> Thinking…</span>`
          : esc(l.text);
        return `<div data-key="line-${l.i}" class="lv-msg ${isYou ? "you" : "hermes"}${l.old ? " past" : ""}">
          <div class="lv-msg-meta"><b>${isYou ? "YOU" : esc(NAME().toUpperCase())}</b>${camBadge}${routeBadge}</div>
          <div class="lv-msg-body">${body}</div>
        </div>`;
      }).join("");
    }
    if (box._html !== html) {
      box._html = html;
      window.KBReading.view(box).update(() => window.KBReading.patch(box, html), html);
    }
  }
  function renderPreview() {
    const wrap = $("#lv-card .lv-cam-wrap");
    if (!wrap) return;
    const v = $("video", wrap);
    const t = st.camTrack;
    const show = !!(t && st.camera);
    wrap.classList.toggle("hidden", !show);
    wrap.classList.toggle("is-live", live());
    v.classList.toggle("mirror", st.facing === "user");
    const lens = $(".lv-cam-lens", wrap);
    if (lens) lens.textContent = `${live() ? "LIVE · " : ""}${facingLabel()} CAM`;
    const camFlip = $(".lv-cam-flip", wrap);
    if (camFlip) {
      camFlip.disabled = !!st.camBusy;
      camFlip.setAttribute("aria-label", `Switch to ${st.facing === "user" ? "back" : "front"} camera`);
    }
    const camTag = $(".lv-cam-tag", wrap);
    if (camTag) camTag.textContent = `${NAME()} sees this frame on voice & text turns`;
    const camChip = $("#lv-card .lv-text-cam");
    if (camChip) camChip.classList.toggle("hidden", !show);
    if (show) {
      if (!v.srcObject || v.srcObject.getVideoTracks()[0] !== t.mediaStreamTrack) v.srcObject = new MediaStream([t.mediaStreamTrack]);
      const pr = v.play(); if (pr && pr.catch) pr.catch(() => {});
    } else if (v.srcObject) v.srcObject = null;
  }
  function captureCameraSnapshot() {
    if (!st.camera || !st.camTrack) return "";
    const v = $("#lv-card .lv-cam-wrap video");
    if (!v || !v.videoWidth || !v.videoHeight) return "";
    try {
      const maxW = 640;
      const scale = Math.min(1, maxW / v.videoWidth);
      const c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(v.videoWidth * scale));
      c.height = Math.max(1, Math.round(v.videoHeight * scale));
      c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
      return c.toDataURL("image/jpeg", 0.78);
    } catch { return ""; }
  }
  async function onTextSubmit(e) {
    e.preventDefault();
    if (st.textBusy) return;
    const inp = $("#lv-card .lv-text-input");
    const btn = $("#lv-card .lv-text-send");
    const text = (inp ? inp.value : "").trim();
    if (!text) return;
    if (!(st.status && st.status.general_ready)) {
      toast("Texting KB Assistant needs google_api_key in ~/.config/kb-harness/livekit.json", "err");
      return;
    }
    const image_b64 = captureCameraSnapshot();
    st.textBusy = true;
    if (inp) { inp.value = ""; inp.disabled = true; }
    if (btn) { btn.disabled = true; btn.textContent = "…"; }
    // Optimistically show the user's typed message + thinking placeholder in the transcript.
    st.lines = [{ who: "you", text, withCam: !!image_b64 }, { who: "hermes", text: "Thinking…", thinking: true }];
    renderTranscript();
    { const box = $("#lv-card .lv-transcript"); if (box) window.KBReading.view(box).jump(); }
    try {
      const res = await post("/api/livekit/text", {
        text,
        session_id: (current() && current().id) || "",
        general: general(),
        image_b64,
      });
      st.lines = [];
      if (res && Array.isArray(res.exchanges)) {
        st.past = [];
        for (const x of res.exchanges) {
          if (x.you) st.past.push({ who: "you", text: x.you, route: x.route });
          if (x.hermes) st.past.push({ who: "hermes", text: x.hermes, route: x.route });
        }
      }
      if (res && res.gemini_today && st.status) st.status.gemini_today = res.gemini_today;
      if (res && Array.isArray(res.cards) && res.cards.length) {
        for (const c of res.cards) addScreenCard(c);
      }
      render();
    } catch (err) {
      st.lines = [];
      toast((err && err.message) || "Couldn't reach KB Assistant", "err");
      renderTranscript();
    } finally {
      st.textBusy = false;
      if (inp) { inp.disabled = false; inp.focus(); }
      if (btn) { btn.disabled = false; btn.textContent = "Send"; }
    }
  }
  async function probeGeminiPool() {
    if (st.geminiProbing) return;
    st.geminiProbing = true; render();
    try {
      const res = await post("/api/livekit/gemini-probe", {});
      if (st.status && res && res.gemini_today) st.status.gemini_today = res.gemini_today;
      const g = (res && res.gemini_today) || {};
      const total = Array.isArray(g.pool) ? g.pool.length : 0;
      toast(`Gemini pool checked: ${g.ready_count || 0}/${total} ready`, "ok");
    } catch (e) { toast(e.message || "Live Gemini check failed", "err"); }
    finally { st.geminiProbing = false; render(); }
  }
  function geminiPoolData() {
    const g = st.status && st.status.gemini_today;
    if (!g || (!g.pool && !g.models)) return null;
    const pool = Array.isArray(g.pool) && g.pool.length
      ? g.pool
      : Object.entries(g.models || {}).map(([model, u]) => ({
          model,
          state: u.used_up ? "used_up" : "ready",
          requests: u.requests || 0,
          failed: u.failed || 0,
          limit: u.limit || 0,
          reset_at: u.reset_at || "",
        }));
    const readyCount = typeof g.ready_count === "number"
      ? g.ready_count
      : pool.filter((r) => r.state === "ready").length;
    return { g, pool, readyCount };
  }
  function geminiSummaryText() {
    const d = geminiPoolData();
    if (!d || !d.pool.length) return "";
    return `${d.readyCount}/${d.pool.length} free Gemini models ready · ${d.g.total || 0} req here today (details below)`;
  }
  function renderGeminiCard() {
    const card = $("#lv-gemini-card");
    if (!card) return;
    const generalOk = !!(st.status && st.status.general_ready);
    const d = generalOk ? geminiPoolData() : null;
    if (!d || !d.pool.length) {
      card.classList.add("hidden");
      card._html = "";
      return;
    }
    card.classList.remove("hidden");
    const rows = d.pool.map((r) => {
      const short = String(r.model || "").replace(/^gemini-/, "");
      const req = r.requests || 0;
      const lim = r.limit || 0;
      const lat = r.latency_ms ? `${(r.latency_ms / 1000).toFixed(1)}s` : "";
      let badge = "ready";
      let detail = req > 0 ? `${req}${lim ? "/" + lim : ""} req` : "0 req";
      if (r.state === "used_up") {
        badge = "used up";
        const cap = lim ? (req < lim ? `limit ${lim}/d · ${req} here` : `${req}/${lim}`) : `${req} here`;
        const rst = r.reset_at ? ` · resets ${r.reset_at}` : "";
        detail = `${cap}${rst}`;
      } else if (r.state === "cooling") {
        badge = "cooling";
        const why = r.last_error === "rate_limit" ? "RPM" : (r.last_error || "busy");
        detail = `${r.cooldown_s || 0}s (${why})`;
      } else {
        if (lat) detail += ` · ${lat}`;
        if (r.failed) detail += ` · ${r.failed} err`;
      }
      return `<div class="lv-gp-row is-${esc(r.state || "ready")}">
        <span class="lv-gp-name">${esc(short)}</span>
        <span class="lv-gp-badge">${esc(badge)}</span>
        <span class="lv-gp-meta">${esc(detail)}</span>
      </div>`;
    }).join("");
    const html = `
      <div class="lv-gp-head">
        <h3 id="vp-h-gemini">// GEMINI FREE-TIER POOL</h3>
        <button type="button" class="btn ghost xs lv-gemini-probe" ${st.geminiProbing ? "disabled" : ""}>${st.geminiProbing ? "Checking…" : "Check live"}</button>
      </div>
      <p class="lv-gp-sub muted small">${d.readyCount}/${d.pool.length} models ready · ${d.g.total || 0} req here today · resets midnight Pacific</p>
      <div class="lv-gp-list">${rows}</div>
      <p class="lv-gp-foot muted small">Counts track this host only; tap <b>Check live</b> for real-time Google status (1 token/model).</p>`;
    if (card._html !== html) {
      card._html = html;
      card.innerHTML = html;
      wire(card);
    }
  }
  // General questions' Gemini free-tier pool & local counts today.
  function geminiTodayText() {
    const g = st.status && st.status.gemini_today;
    if (!g || (!g.pool && !g.models)) return "";
    const pool = Array.isArray(g.pool) && g.pool.length
      ? g.pool
      : Object.entries(g.models || {}).map(([model, u]) => ({
          model,
          state: u.used_up ? "used_up" : "ready",
          requests: u.requests || 0,
          failed: u.failed || 0,
          limit: u.limit || 0,
          reset_at: u.reset_at || "",
        }));
    const readyCount = typeof g.ready_count === "number"
      ? g.ready_count
      : pool.filter((r) => r.state === "ready").length;
    const parts = pool.map((r) => {
      const short = String(r.model || "").replace(/^gemini-/, "");
      const req = r.requests || 0;
      const lim = r.limit || 0;
      if (r.state === "used_up") {
        const cap = lim ? (req < lim ? `limit ${lim}/day, ${req} here` : `${req}/${lim}`) : `${req} here`;
        const rst = r.reset_at ? `, resets ${r.reset_at}` : "";
        return `${short} USED UP (${cap}${rst})`;
      }
      if (r.state === "cooling") {
        const why = r.last_error === "rate_limit" ? "RPM" : (r.last_error || "busy");
        return `${short} cooling ${r.cooldown_s || 0}s (${why})`;
      }
      const count = req > 0 ? `${req}${lim ? "/" + lim : ""}` : "ready";
      const errs = r.failed ? ` (${r.failed} err)` : "";
      return `${short} ${count}${errs}`;
    });
    const head = `Gemini pool (${readyCount}/${pool.length} ready · ${g.total || 0} req here today)`;
    return `${head}: ${parts.join(" · ")} · resets midnight Pacific`;
  }
  // Drive the Voice tab's orb from the agent's state while a call is up.
  function renderOrb() {
    const talk = document.querySelector("#tab-voice .vp-talk span");
    if (talk) talk.textContent = live() || st.connecting ? "END" : "TALK";
    if (!live() && !st.connecting) return;
    const orb = document.querySelector("#tab-voice .vp-orb");
    const phase = document.querySelector("#tab-voice .vp-phase");
    if (orb) orb.dataset.state = ORB_STATE[st.agentState] || (st.connecting ? "awaiting" : "idle");
    if (phase) phase.textContent = stateText();
  }

  // ------------------------------------------------------------------ boot
  function onKey(e) {
    if (!e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.code === "BracketLeft" || e.code === "BracketRight") {
      const voiceShown = st.cardVisible || (A().isViewVisible && A().isViewVisible("voice"));
      if (!live() && !voiceShown) return;
      e.preventDefault();
      cycle(e.code === "BracketLeft" ? -1 : 1);
    } else if (e.code === "KeyL") {
      e.preventDefault();
      toggle({ via: "key" });
    } else if (e.code === "KeyE") {
      e.preventDefault();
      swapEngine();
    }
  }

  function init() {
    if (st.inited || !document.getElementById("chat-form")) return;
    st.inited = true;
    // Fires whenever the chat list changes (including right after sign-in).
    document.addEventListener("kb:sessions", () => {
      if (!st.status && !st.loading) { st.loading = true; refresh().finally(() => { st.loading = false; }); loadHistory(); return; }
      rebuildItems();
      render();
    });
    global.addEventListener("keydown", onKey);
    global.addEventListener("dock:layout", () => renderBar());
    // The picker follows the chat you last opened (in Chat, the drawer, anywhere): TALK and the
    // wake word then talk to it without scrolling. A pick with ‹ › holds until you open another.
    setInterval(followOpenChat, 600);
    armTimers();
    global.addEventListener("storage", (e) => { if (e.key === TIMERS_KEY) armTimers(); });
    global.addEventListener("pagehide", () => { if (live()) beat(false); });
    const opts = document.getElementById("new-chat-opts-btn");
    if (opts) opts.onclick = (e) => { e.stopPropagation(); if ($("#lv-launch")) closeLauncher(); else openLauncher({ anchor: opts }); };
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $("#lv-launch")) closeLauncher(); });
    // The Voice tab is built by voice.js; mount once it exists, and refresh on sign-in.
    const tryMount = () => { if (ensureCard()) { render(); return true; } return false; };
    if (!tryMount()) {
      const mo = new MutationObserver(() => { if (tryMount()) mo.disconnect(); });
      mo.observe(document.body, { childList: true, subtree: true });
    }
    // First status load comes with the first kb:sessions event (after sign-in).
    setInterval(() => { if (st.status && !document.hidden && (st.cardVisible || live())) refresh(); }, 30000);
  }

  /** A call is live in another tab of this browser (it holds the mic). */
  function callElsewhere() {
    if (live() || st.connecting) return false;
    try { return Date.now() - Number(localStorage.getItem(CALL_KEY) || 0) < 10000; } catch { return false; }
  }

  global.HermesLive = {
    init, refresh, goLive, hangUp, toggle, cycle, openLauncher, callElsewhere, CALL_KEY, setEngine, swapEngine, engine, focusedChat, _timerControl: timerControl,
    active: () => live() || st.connecting,
    _log: (ev, data) => { logEv(ev, data); },
    _loadHistory: loadHistory, _past: () => st.past.slice(),
    _follow: followOpenChat, _current: () => current().id || "", _generalNote: generalNote, _name: NAME,
    _startCallWake: (on) => { if (on) { st.wakeWas = true; startCallWake(st.room); } else stopCallWake(); return !!st.callWake; },
    // KB Assistant's own voice level (0-1) while a call is up: the orb's halo follows it.
    agentLevel: () => {
      const a = st.room && [...st.room.remoteParticipants.values()].find((p) => p.isAgent);
      return a ? a.audioLevel || 0 : 0;
    },
    _state: () => ({ ...st, room: !!st.room, segs: st.segs.size, camTrack: !!st.camTrack, staged: st.stagedCards.length }),
    _addCard: addScreenCard,
    _revealStaged: revealStagedCards,
    // For UI checks: show the bar's "calling" state without a room.
    _connecting: (on) => { st.connecting = !!on; render(); },
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
