/* KB// KB Assistant voice — speak to the harness and hear KB Assistant answer.
 *
 * Calls go through HermesLive (live.js): the Talk button, the wake word, the composer mic and
 * Alt+M all start a LiveKit call on the engine picked in the Voice view (Local or Cloud), aimed
 * at the chat in the picker (the composer mic: the chat on screen). This file keeps the wake
 * word, the Voice view's stage, and the voice preferences the call uses (system voice + rate,
 * acknowledgment, spoken replies, progress). The older browser-speech path below remains only
 * as a fallback for pages without live.js.
 *
 * Wake word, two engines:
 *   on-device (default): wake_local.js (openWakeWord features + the user's own recordings of
 *     each phrase). Nothing leaves the device until a wake phrase is heard.
 *   browser: the browser's SpeechRecognition transcribes continuously and we look for the
 *     phrase in the text (Chrome sends that audio to Google).
 * After the wake phrase, the command itself is captured with SpeechRecognition.
 * Wake phrases = the agent name + its aliases (Settings / Voice panel; synced across devices).
 *
 * Speech out: /api/voice/tts (macOS `say`, same voice on every device), falling back to the
 * browser's speechSynthesis, through one queue so nothing cuts anything else off.
 * Feedback during a spoken turn: a chime at once, the model's own one-line acknowledgment
 * (or a short "On it" if it's slow), "Still working" on long silent stretches, then the brief.
 *
 * UI: the Voice view (#tab-voice, a dock pane) + a floating status orb when that pane is hidden.
 * Contract: KBApp.sendVoice / csrf / wakeWords / saveWakePhrases / showView / isViewVisible;
 *   the app calls HermesVoice.speak(reply), turnText(text), turnStep(step), cancelTurn().
 */
(function (global) {
  "use strict";
  // The orb's idle color follows the UI accent (domain theme or custom color, theme.js).
  let accentRgbCache = "";
  const accentRgb = () => {
    if (!accentRgbCache) {
      const v = getComputedStyle(document.documentElement).getPropertyValue("--accent-rgb").replace(/\s+/g, "");
      accentRgbCache = /^\d+,\d+,\d+$/.test(v) ? v : "0,229,255";
      if (window.KBTheme && !accentRgb.hooked) { accentRgb.hooked = true; window.KBTheme.onChange(() => { accentRgbCache = ""; }); }
    }
    return accentRgbCache;
  };
  const LS_KEY = "kb.voice.v1";
  const DEFAULTS = { engine: "server", voice: null, rate: null, wake: false, wakeEngine: "local", autoSpeak: true, ack: true, progress: true, stayOn: false };
  const SR = global.SpeechRecognition || global.webkitSpeechRecognition;
  const ORB_ID = "hermes-orb";
  // Default assistant orb sigil (cross over seven triangles), centred at 100,100.
  const SIGIL_PATHS = '<path d="M67 54H133L100 100ZM67 92.6H133L100 138.6ZM67 100H133L100 146ZM67 100H133L100 54ZM67 115.3H133L100 69.3ZM67 134.9H133L100 88.9ZM67 146H133L100 100Z"/><path class="h-sigil-cross" d="M100 30.3V154.3M49 89H151"/>';
  const ACK_FALLBACK_MS = 2200, PROGRESS_MS = 90 * 1000, COMMAND_WAIT_MS = 8000;
  const TRAIN_SAMPLES = 4, TRAIN_MS = 2200;
  const ACKS = ["On it.", "Very well. Working on it.", "As you wish. One moment.", "Understood. I'm on it."];
  // Spoken progress names the kind of work, never the raw command.
  const STEP_WORDS = [[/^(bash|shell|run|exec|command)/i, "running commands"], [/^(edit|write|multiedit|notebook|patch)/i, "editing files"],
    [/^(read|grep|glob|ls|list|find|search)/i, "reading through files"], [/^(web|fetch)/i, "researching"], [/^(agent|task)/i, "working with a helper agent"]];
  const ORB_TEXT = { listening: "Listening…", awaiting: "Speak your command…", thinking: "{n} is contemplating…", speaking: "{n} speaks…" };
  // The assistant's name is the maintainer's choice (persona); "KB Assistant" if unset.
  const NAME = () => (global.KBApp && global.KBApp.agentName && global.KBApp.agentName()) || "KB Assistant";
  const TAG_NAME = () => (global.KBApp && global.KBApp.agentName && global.KBApp.agentName()) || "Assistant";
  const testText = () => `I am ${NAME()}. Ask, and I'll help.`;
  const MIC_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0"/><line x1="12" y1="17" x2="12" y2="21"/><line x1="8" y1="21" x2="16" y2="21"/></svg>';
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const st = {
    initialized: false, settings: Object.assign({}, DEFAULTS), info: null, serverAvailable: false,
    audio: null, audioUrl: null, audioUnlocked: false, recog: null, listening: false, pttErr: false,
    wake: false, wakeRecog: null, localOn: false, lock: null, lockSeq: 0, lockRelease: null, wakePaused: false, awaiting: false, awaitingTimer: 0,
    speaking: false, thinking: false, thinkingTimer: 0, orbHideTimer: 0, resumeTimer: 0,
    queue: [], actx: null, lastSpokeAt: 0, level: 0, phase: "idle", phaseText: "", heard: "", lastWake: null,
    training: null, said: [], speechId: 0, score: null, scoreTimer: 0,
    // The spoken turn in flight: what was already said early, and whether work followed it.
    turn: { active: false, text: "", spoken: "", workAfter: false, filler: 0, progress: 0, step: "", stepObj: null },
  };

  // ------------------------------------------------------------------ settings & helpers
  function loadSettings() {
    try {
      const raw = JSON.parse(localStorage.getItem(LS_KEY) || "null");
      if (raw && typeof raw === "object") st.settings = Object.assign({}, DEFAULTS, raw);
    } catch { /* corrupt or unavailable storage */ }
  }
  function saveSettings() { try { localStorage.setItem(LS_KEY, JSON.stringify(st.settings)); } catch { /* storage full or disabled */ } }
  const app = () => global.KBApp || {};
  function csrf() { try { return typeof app().csrf === "function" ? app().csrf() : ""; } catch { return ""; } }
  function wakePhrases() {
    let words = [];
    try { words = (app().wakeWords && app().wakeWords()) || []; } catch { /* app not ready */ }
    const seen = new Set();
    return words.filter((w) => { const k = w.toLowerCase(); if (seen.has(k)) return false; seen.add(k); return true; });
  }
  const K = () => global.KBWake;
  const L = () => global.HermesLive;
  /** Start or end a call (falls back to the old browser-speech turn without live.js). */
  function liveToggle(opts) {
    if (!L()) return false;
    L().toggle(opts);
    return true;
  }
  function prefs() {
    return { voice: st.settings.voice || "", rate: st.settings.rate || null, ack: !!st.settings.ack, autoSpeak: !!st.settings.autoSpeak, progress: !!st.settings.progress, stayOn: !!st.settings.stayOn };
  }
  function localCapable() { return !!(K() && K().supported() && st.info && st.info.wake_local); }
  function trainedPhrases() { return localCapable() ? wakePhrases().filter((p) => K().trained(p)) : []; }
  function wakeEngine() { return st.settings.wakeEngine === "local" && localCapable() ? "local" : "browser"; }
  function audioEl() { if (!st.audio) { st.audio = new Audio(); st.audio.preload = "auto"; } return st.audio; }
  function silentWav() {
    const rate = 8000, samples = Math.round(rate * 0.1);
    const buf = new ArrayBuffer(44 + samples * 2), dv = new DataView(buf);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
    w(0, "RIFF"); dv.setUint32(4, 36 + samples * 2, true); w(8, "WAVE");
    w(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
    dv.setUint32(24, rate, true); dv.setUint32(28, rate * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
    w(36, "data"); dv.setUint32(40, samples * 2, true);
    const bytes = new Uint8Array(buf);
    let bin = ""; for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return "data:audio/wav;base64," + btoa(bin);
  }
  function unlockAudio() {
    // Every click: wake the mic's audio context while the click still counts (Firefox).
    try { if (K() && K().prime) K().prime(); } catch { /* best-effort */ }
    if (st.audioUnlocked) return;
    st.audioUnlocked = true;
    try { const a = audioEl(); a.src = silentWav(); const p = a.play(); if (p && p.catch) p.catch(() => {}); } catch { /* best-effort */ }
    try { if (global.speechSynthesis) { const u = new SpeechSynthesisUtterance(""); u.volume = 0; global.speechSynthesis.speak(u); } } catch { /* best-effort */ }
    try { audioCtx(); } catch { /* best-effort */ }
  }
  // Plain advice for a microphone failure. When the operating system blocks the browser (macOS:
  // System Settings > Privacy & Security > Microphone), browsers report a generic error.
  function micErrorText(e) {
    const n = String((e && e.name) || ""), m = String((e && e.message) || e || "");
    const os = /Mac/i.test(navigator.platform || navigator.userAgent) ? " Also check System Settings > Privacy & Security > Microphone for this browser (then restart the browser)." : "";
    if (n === "AudioBlocked") return "Audio is paused by the browser: press the button again.";
    if (/NotAllowed|Permission|Security/i.test(n + m)) return "Microphone blocked. Allow it for this site (the icon left of the address bar)." + os;
    if (/NotFound|Overconstrained/i.test(n)) return "No microphone found." + os;
    if (/NotReadable|Abort|TrackStart/i.test(n + m)) return "The microphone couldn't start: the system or another app is holding it." + os;
    return "Microphone failed: " + (m || n) + "." + os;
  }
  function audioCtx() {
    const AC = global.AudioContext || global.webkitAudioContext;
    if (!AC) return null;
    if (!st.actx) st.actx = new AC();
    if (st.actx.state === "suspended") st.actx.resume();
    return st.actx;
  }
  // Short local tones: "sent" (rising pair), "wake" (single bright note), "done" (falling pair).
  function tone(kind) {
    try {
      const ctx = audioCtx();
      if (!ctx) return;
      const notes = {
        sent: [[659.25, 0], [987.77, 0.11]],
        wake: [[880, 0], [1318.5, 0.08]],
        ready: [[523.25, 0], [659.25, 0.055], [783.99, 0.11]],
        done: [[987.77, 0], [659.25, 0.1]],
        err: [[330, 0], [262, 0.12]],
      }[kind] || [];
      const peak = kind === "ready" ? 0.06 : 0.08;
      const tail = kind === "ready" ? 0.22 : 0.32;
      const t0 = ctx.currentTime + 0.01;
      notes.forEach(([f, dt]) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = "sine"; o.frequency.value = f;
        g.gain.setValueAtTime(0.0001, t0 + dt);
        g.gain.exponentialRampToValueAtTime(peak, t0 + dt + 0.018);
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + dt + tail);
        o.connect(g).connect(ctx.destination);
        o.start(t0 + dt); o.stop(t0 + dt + tail + 0.03);
      });
    } catch { /* audio is a nicety */ }
  }

  // ------------------------------------------------------------------ status (orb + panel)
  function ensureOrb() {
    let orb = document.getElementById(ORB_ID);
    if (orb) return orb;
    if (!document.body) return null;
    orb = document.createElement("div");
    orb.id = ORB_ID;
    orb.className = "hermes-orb hidden";
    orb.setAttribute("role", "status");
    orb.setAttribute("aria-live", "polite");
    orb.innerHTML = '<button type="button" class="hermes-orb-open" aria-label="Open the Voice panel"><span class="hermes-orb-core"><svg class="hermes-sigil" viewBox="28 28 144 144" aria-hidden="true">' + SIGIL_PATHS + '</svg></span><span class="hermes-text"></span></button><button type="button" class="hermes-stop" aria-label="Stop">■</button>';
    orb.querySelector(".hermes-stop").addEventListener("click", () => { stop(); stopListening(); });
    orb.querySelector(".hermes-orb-open").addEventListener("click", () => { if (app().showView) app().showView("voice", { split: true }); });
    document.body.appendChild(orb);
    window.addEventListener("dock:layout", () => orbRefresh());
    return orb;
  }
  // With Chat on screen the chip docks onto the top edge of the composer; otherwise it floats.
  function placeOrb(orb) {
    const form = document.getElementById("chat-form");
    const dock = form && form.parentElement;
    const inChat = !!(dock && app().isViewVisible && app().isViewVisible("chat") && dock.offsetParent);
    if (inChat && orb.parentElement !== dock) dock.insertBefore(orb, form);
    else if (!inChat && orb.parentElement !== document.body) document.body.appendChild(orb);
    orb.classList.toggle("docked", inChat);
  }
  function orbRefresh() {
    const orb = document.getElementById(ORB_ID);
    if (!orb) return;
    placeOrb(orb);
    const panelShown = app().isViewVisible && app().isViewVisible("voice");
    orb.classList.toggle("hidden", panelShown || !(st.phase && st.phase !== "idle" || st.wake));
  }
  function idleText() {
    if (!st.wake) return "Voice idle";
    const ph = wakeEngine() === "local" ? trainedPhrases() : wakePhrases();
    return ph.length ? `Say “${ph[ph.length > 1 ? 1 : 0]}…”` : "Wake word on";
  }
  function orbState(state, text) {
    clearTimeout(st.orbHideTimer);
    st.orbHideTimer = 0;
    st.phase = state;
    st.phaseText = state === "idle" ? idleText() : (text || (ORB_TEXT[state] || "").replace("{n}", NAME()) || "");
    const orb = ensureOrb();
    if (orb) {
      const label = orb.querySelector(".hermes-text");
      orb.dataset.state = state;
      const panelShown = app().isViewVisible && app().isViewVisible("voice");
      const show = !panelShown && (state !== "idle" || st.wake);
      orb.classList.toggle("hidden", !show);
      placeOrb(orb);
      if (label) label.textContent = st.phaseText;
    }
    if (state === "message") st.orbHideTimer = setTimeout(() => orbState(st.thinking ? "thinking" : "idle", st.thinking ? st.turn.step : undefined), 3200);
    renderStage();
  }
  function micClass(name, on) {
    const b = document.getElementById("mic-btn");
    if (b) b.classList.toggle(name, !!on);
    document.querySelectorAll(".vp-talk").forEach((t) => t.classList.toggle(name, !!on));
  }
  function setHeard(t) { st.heard = String(t || ""); renderStage(); }
  function setInputText(t) {
    const inp = document.getElementById("chat-input");
    if (!inp) return;
    inp.value = t;
    inp.dispatchEvent(new Event("input", { bubbles: true }));
  }
  function clearInput() { setInputText(""); }

  // ------------------------------------------------------------------ turns
  function sendTurn(text) {
    if (!app().sendVoice) { orbState("message", "Voice chat isn't available"); return; }
    setHeard(text);
    setThinking(true);
    turnStart();
    try {
      const p = app().sendVoice(text);
      if (p && p.catch) p.catch(() => { endTurn(); setThinking(false); orbState("message", `${NAME()} could not hear that`); });
    } catch { endTurn(); setThinking(false); }
  }
  function setThinking(on) {
    st.thinking = !!on;
    clearTimeout(st.thinkingTimer);
    if (st.thinking) {
      // Safety net: if the reply never reaches this view (chat switched, error), don't spin forever.
      st.thinkingTimer = setTimeout(() => { if (st.thinking) { endTurn(); setThinking(false); } }, 10 * 60 * 1000);
      orbState("thinking");
      return;
    }
    if (st.speaking) return;
    if (st.wake && st.wakePaused) { clearTimeout(st.resumeTimer); st.resumeTimer = setTimeout(() => { if (!st.thinking && !st.speaking && st.wake && st.wakePaused) resumeWake(); }, 400); return; }
    orbState("idle");
  }
  function stepWords(step) {
    const name = String((step && (step.name || step.label)) || "");
    for (const [re, words] of STEP_WORDS) if (re.test(name)) return words;
    return "working";
  }
  function endTurn() {
    const t = st.turn;
    t.active = false;
    clearTimeout(t.filler); clearInterval(t.progress);
    t.filler = 0; t.progress = 0;
  }
  // A spoken turn was sent: chime now, a short "On it" if the model hasn't acknowledged within
  // ~2 s, and a spoken progress note during long silent stretches of work.
  function turnStart() {
    endTurn();
    const t = st.turn;
    Object.assign(t, { active: true, text: "", spoken: "", workAfter: false, step: "", stepObj: null });
    tone("sent");
    if (st.settings.ack) {
      t.filler = setTimeout(() => {
        t.filler = 0;
        if (t.active && !t.spoken && !st.speaking && !t.text) enqueue(ACKS[Math.floor(Math.random() * ACKS.length)]);
      }, ACK_FALLBACK_MS);
    }
    if (st.settings.progress) {
      t.progress = setInterval(() => {
        if (!t.active || st.speaking || !t.step) return;
        if (Date.now() - st.lastSpokeAt < PROGRESS_MS) return;
        enqueue(`Still ${stepWords(t.stepObj)}.`);
      }, 5000);
    }
  }
  // The model's text before its first tool is its spoken acknowledgment: say it right away.
  function speakEarly(text) {
    const t = st.turn;
    const brief = spokenBrief(text);
    if (!brief) return;
    t.spoken = brief;
    clearTimeout(t.filler); t.filler = 0;
    if (st.settings.ack) enqueue(brief);
  }
  function turnText(fullText) {
    const t = st.turn;
    if (!t.active) return;
    t.text = String(fullText || "");
    if (t.text.trim()) { clearTimeout(t.filler); t.filler = 0; }
    if (!t.spoken) {
      const i = t.text.indexOf("\n\n");
      if (i > 0 && t.text.slice(0, i).trim()) speakEarly(t.text.slice(0, i));
    }
  }
  function turnStep(step) {
    const t = st.turn;
    if (!t.active) return;
    t.stepObj = step || {};
    t.step = String((step && step.label) || "").slice(0, 80);
    if (!t.spoken && t.text.trim()) speakEarly(t.text);
    else if (t.spoken) t.workAfter = true;
    if (st.thinking && !st.speaking) orbState("thinking", t.step ? `${NAME()}: ${t.step}` : undefined);
  }
  // Spoken turns open with a short "spoken brief" paragraph (see HERMES_VOICE_PROMPT); only that
  // is read aloud. Fallback for replies without one: the first prose paragraph, max 3 sentences.
  function spokenBrief(text) {
    const paras = String(text || "").replace(/```[\s\S]*?```/g, "\n\n").split(/\n\s*\n/)
      .map((p) => p.trim()).filter((p) => p && !/^(#|[-*+]\s|\d+[.)]\s|\|)/.test(p));
    const first = paras[0] || "";
    // A sentence ends at . ! ? followed by space or the end, so "server.py" stays whole.
    const sentences = first.match(/\S[\s\S]*?(?:[.!?]+["')\]]*(?=\s|$)|$)/g) || [first];
    let out = sentences.slice(0, 3).map((x) => x.trim()).join(" ").trim();
    if (out.length > 420) out = out.slice(0, 420).replace(/\s+\S*$/, "") + "…";
    return out;
  }
  // The final reply. If the acknowledgment was already spoken, speak only the closing brief, and
  // only when work happened after it; a no-work answer was fully spoken already.
  async function speak(text) {
    const t = st.turn;
    const content = String(text || "");
    let say = "";
    if (t.active && t.spoken) {
      if (t.workAfter) {
        const at = content.indexOf(t.spoken);
        say = spokenBrief(at >= 0 ? content.slice(at + t.spoken.length) : content);
      }
    } else {
      say = spokenBrief(content);
    }
    const wasTurn = t.active;
    endTurn();
    setThinking(false);
    if (wasTurn && !st.speaking && !st.queue.length) tone("done");
    if (!st.info) await loadInfo();  // first call may have run before login
    if (!say.trim() || !st.settings.autoSpeak) { if (!st.speaking) onSpeechEnd(); return; }
    enqueue(say);
  }

  // ------------------------------------------------------------------ speech out (queued)
  function haltSpeech() {
    st.speechId += 1;  // whatever is still loading or playing is no longer wanted
    if (st.audio) { try { st.audio.pause(); } catch { /* no source */ } }
    try { if (global.speechSynthesis) global.speechSynthesis.cancel(); } catch { /* unsupported */ }
    st.speaking = false;
  }
  function stop() {
    const wasSpeaking = st.speaking;
    st.queue.length = 0;
    haltSpeech(); clearAwaiting();
    if (wasSpeaking && st.wake) resumeWake();
    orbState(st.thinking ? "thinking" : "idle", st.thinking ? st.turn.step : undefined);
  }
  function onSpeechEnd() {
    st.speaking = false;
    if (st.queue.length) { playNext(); return; }
    if (st.wake) resumeWake();
    if (st.thinking) orbState("thinking", st.turn.step || undefined);
    else orbState("idle");
  }
  function speakNow(clean) {
    st.speaking = true;  // set before the async TTS fetch so queued text waits its turn
    st.lastSpokeAt = Date.now();
    const id = st.speechId += 1;
    if (st.settings.engine === "server" && st.serverAvailable) serverSpeak(clean, id).catch(() => browserSpeak(clean, id));
    else browserSpeak(clean, id);
  }
  function playNext() { const next = st.queue.shift(); if (next) speakNow(next); else onSpeechEnd(); }
  function enqueue(text) {
    const clean = String(text || "").slice(0, 4000).trim();
    if (!clean || !st.settings.autoSpeak) return;
    st.said.push(clean); if (st.said.length > 20) st.said.shift();  // for UI checks
    st.queue.push(clean);
    if (!st.speaking) playNext();
  }
  function stripMarkdown(t) {
    return String(t || "")
      .replace(/```[\s\S]*?```/g, " ").replace(/`[^`]*`/g, " ")
      .replace(/!\[[^\]]*\]\([^)]*\)/g, " ").replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
      .replace(/[*_#>|]/g, " ").replace(/^\s*[-+]\s+/gm, " ").replace(/\s+/g, " ").trim();
  }
  function pickVoice() {
    const synth = global.speechSynthesis;
    if (!synth) return null;
    const voices = synth.getVoices() || [];
    // Same voice every time: KB Assistant is a calm male voice, British first. Only male voices are
    // matched by name; a bare "en-GB" match could land on a female voice (2026-12-17 report).
    const MALE = [/^Daniel\b/i, /^Arthur\b/i, /^Oliver\b/i, /Google UK English Male/i, /Microsoft (Ryan|George|Thomas)\b/i,
      /^Reed\b/i, /^Rishi\b/i, /^Aaron\b/i, /^Gordon\b/i, /^Fred\b/i, /^Ralph\b/i, /^Alex\b/i, /Microsoft (Guy|Andrew|Brian|Christopher|Eric|Roger|Steffan|David|Mark)\b/i, /\bmale\b/i];
    const english = voices.filter((v) => /^en/i.test(v.lang || ""));
    for (const re of MALE) {
      const hit = english.find((v) => re.test(v.name) && !/female/i.test(v.name));
      if (hit) return hit;
    }
    return english[0] || voices[0] || null;
  }
  function voicesReady() {
    const synth = global.speechSynthesis;
    if (!synth || (synth.getVoices() || []).length) return Promise.resolve();
    // Chrome/Safari load the voice list asynchronously; speaking before it arrives uses the system voice.
    return new Promise((resolve) => {
      const done = () => { synth.removeEventListener("voiceschanged", done); resolve(); };
      synth.addEventListener("voiceschanged", done);
      setTimeout(done, 1500);
    });
  }
  // `id`: this speech, so one stopped while its audio was loading stays silent and its late
  // events can't end the speech that replaced it.
  async function browserSpeak(text, id) {
    if (id !== st.speechId) return;
    const synth = global.speechSynthesis;
    if (!synth) { onSpeechEnd(); return; }
    await voicesReady();
    if (id !== st.speechId) return;
    const clean = stripMarkdown(text);
    if (!clean) { onSpeechEnd(); return; }
    st.speaking = true;
    pauseWake();
    orbState("speaking", clean.length > 70 ? clean.slice(0, 68) + "…" : clean);
    const u = new SpeechSynthesisUtterance(clean);
    const v = pickVoice();
    if (v) u.voice = v;
    u.rate = 0.92; u.pitch = 0.82;
    u.onend = u.onerror = () => { if (id === st.speechId) onSpeechEnd(); };
    try { synth.cancel(); synth.speak(u); } catch { onSpeechEnd(); }
  }
  async function serverSpeak(text, id) {
    const body = { text };
    if (st.settings.voice) body.voice = st.settings.voice;
    if (st.settings.rate) body.rate = st.settings.rate;
    const res = await fetch("/api/voice/tts", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() }, body: JSON.stringify(body) });
    if (!res.ok) throw new Error("tts " + res.status);
    const blob = await res.blob();
    if (id !== st.speechId) return;
    const url = URL.createObjectURL(blob);
    if (st.audioUrl) { try { URL.revokeObjectURL(st.audioUrl); } catch { /* already revoked */ } }
    st.audioUrl = url;
    const a = audioEl();
    a.src = url;
    st.speaking = true;
    pauseWake();
    const plain = stripMarkdown(text);
    orbState("speaking", plain.length > 70 ? plain.slice(0, 68) + "…" : plain);
    a.onended = () => {
      if (st.audioUrl === url) { try { URL.revokeObjectURL(url); } catch { /* already revoked */ } st.audioUrl = null; }
      if (id === st.speechId) onSpeechEnd();
    };
    a.onerror = () => { if (id === st.speechId) onSpeechEnd(); };
    await a.play();
  }
  async function testVoice() {
    unlockAudio();
    if (!st.info) await loadInfo();
    st.queue.length = 0; haltSpeech();
    enqueue(testText());
  }

  // ------------------------------------------------------------------ speech in
  function clearAwaiting() { st.awaiting = false; clearTimeout(st.awaitingTimer); st.awaitingTimer = 0; }
  function stopListening() {
    if (st.recog) { try { st.recog.stop(); } catch { /* already ended */ } }
    st.listening = false;
    micClass("listening", false);
  }
  // One utterance with SpeechRecognition. Used for push-to-talk and for the command after an
  // on-device wake. `awaitingCommand` = the wake phrase was just heard.
  function startPTT(awaitingCommand) {
    if (!SR) { orbState("message", "This browser can't transcribe speech; type instead"); if (st.wake) resumeWake(); return; }
    try {
      const r = new SR();
      r.lang = navigator.language || "en-US";
      r.interimResults = true;
      r.continuous = false;
      let gotAny = false;
      r.onresult = (e) => {
        let interim = "", final = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const res = e.results[i];
          if (res.isFinal) final += res[0].transcript; else interim += res[0].transcript;
        }
        if (interim) { gotAny = true; setInputText(interim); setHeard(interim); }
        if (final.trim()) {
          gotAny = true;
          clearInput();
          let cmd = final.trim();
          // "KB Assistant, do X" said in one breath: drop the wake phrase from the command.
          if (awaitingCommand) { const m = wakeRegex().exec(cmd); if (m && m[1].trim()) cmd = m[1].trim(); }
          sendTurn(cmd);
        }
      };
      r.onerror = (e) => {
        st.listening = false;
        micClass("listening", false);
        if (e.error === "aborted" || e.error === "no-speech") return;
        st.pttErr = true;
        if (e.error === "not-allowed" || e.error === "service-not-allowed") orbState("message", "Microphone permission denied");
        else orbState("message", "Speech input stopped");
      };
      r.onend = () => {
        st.listening = false;
        micClass("listening", false);
        st.recog = null;
        if (st.pttErr) { st.pttErr = false; if (st.wake) resumeWake(); return; }
        if (!gotAny && awaitingCommand) orbState("message", "I didn't catch a command");
        if (st.wake && !st.thinking && !st.speaking) { resumeWake(); return; }
        if (!st.thinking && !st.speaking && !st.awaiting && st.phase !== "message") orbState("idle");
      };
      st.recog = r;
      st.listening = true;
      micClass("listening", true);
      pauseWake();
      orbState(awaitingCommand ? "awaiting" : "listening");
      r.start();
    } catch {
      st.listening = false;
      micClass("listening", false);
      st.recog = null;
      orbState("message", "Couldn't start listening");
    }
  }
  function onMicClick() {
    if (st.speaking) { stop(); return; }
    if (liveToggle({ via: "talk" })) return;
    unlockAudio();
    if (!st.info) loadInfo();
    if (st.speaking) { stop(); return; }
    if (st.listening) { stopListening(); return; }
    if (!SR) { orbState("message", "Speech input isn't supported in this browser"); return; }
    startPTT(false);
  }
  // Wake phrases + common "KB Assistant" mishearings, for the browser engine's transcripts.
  function wakeRegex() {
    const extra = wakePhrases()
      .filter((w) => !/^(hey\s+)?herm[eè]s$/i.test(w))
      .map((w) => w.replace(/^(hey|okay|ok)\s+/i, "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+"))
      .filter(Boolean);
    const alts = ["her+\\s*m[eèé]s", "hermies", "her\\s+mess", ...extra];
    return new RegExp(`^\\s*(?:(?:hey|okay|ok|o)\\s+)?(?:${alts.join("|")})\\b[\\s,.!?:-]*(.*)$`, "i");
  }
  function handleWakeTranscript(text) {
    if (st.awaiting) {
      const cmd = String(text || "").trim();
      if (!cmd) return;
      clearAwaiting();
      sendTurn(cmd);
      return;
    }
    const m = wakeRegex().exec(String(text || ""));
    if (!m) return;
    tone("wake");
    if (L()) { if (!L().active()) L().goLive({ via: "wake" }); return; }
    const rest = (m[1] || "").trim();
    if (rest.split(/\s+/).filter(Boolean).length >= 2) { sendTurn(rest); return; }
    st.awaiting = true;
    clearTimeout(st.awaitingTimer);
    st.awaitingTimer = setTimeout(() => { st.awaiting = false; st.awaitingTimer = 0; orbState("idle"); }, COMMAND_WAIT_MS);
    orbState("awaiting");
  }
  function startBrowserWake() {
    if (!SR || st.wakeRecog || !st.wake || !holdsListener()) return;
    try {
      const r = new SR();
      r.lang = navigator.language || "en-US";
      r.continuous = true;
      r.interimResults = false;
      r.onresult = (e) => {
        if (!st.wake || st.wakePaused || !holdsListener()) return;
        for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) handleWakeTranscript(e.results[i][0].transcript);
      };
      r.onerror = (e) => {
        if (e.error === "not-allowed" || e.error === "service-not-allowed") { orbState("message", "Microphone permission denied"); setWake(false); }
      };
      r.onend = () => {
        st.wakeRecog = null;
        if (st.wake && !st.wakePaused && !st.listening && wakeEngine() === "browser") setTimeout(() => { if (st.wake && !st.wakePaused && !st.wakeRecog && !st.listening && holdsListener()) startBrowserWake(); }, 300);
      };
      st.wakeRecog = r;
      r.start();
    } catch { st.wakeRecog = null; }
  }
  function stopBrowserWake() {
    const r = st.wakeRecog;
    st.wakeRecog = null;
    if (r) { try { r.onend = null; r.stop(); } catch { /* already ended */ } }
  }
  function onLocalWake(hit) {
    // A hit while the wake word is off or paused (a detector that outlived its switch): drop it.
    if (!st.wake || st.wakePaused || !holdsListener()) { stopLocalWake(); return; }
    st.lastWake = { phrase: hit.phrase, distance: hit.distance, threshold: hit.threshold, at: Date.now() };
    if (L() && L()._log) L()._log("wake-hit", { phrase: hit.phrase, d: Math.round((hit.distance || 0) * 1000) / 1000 });
    tone("wake");
    renderWakeTest();
    if (st.training) return;
    if (L()) { if (!L().active()) L().goLive({ via: "wake" }); return; }
    // Hand the microphone to speech recognition for the command.
    startPTT(true);
  }
  function handleLocalWakeError(e) {
    st.localOn = false;
    try { K().stop(); } catch { /* idle */ }  // start() already armed the detector; disarm it
    const name = String((e && e.name) || "");
    const msg = String((e && e.message) || "");
    if (L() && L()._log) L()._log("wake-err", { name: name.slice(0, 40), msg: msg.slice(0, 120) });
    const micProblem = e && /NotAllowed|Permission|Security|NotFound|NotReadable|Abort|TrackStart|AudioBlocked/i.test(name + msg);
    const denied = /NotAllowed|Permission|Security/i.test(name);  // a real denial turns wake off; transient/device errors retry
    const blocked = name === "AudioBlocked" || /holding audio until you click/i.test(msg);  // needs a user gesture to resume audio
    orbState("message", blocked ? "Tap anywhere to re-arm the wake word" : (micProblem ? micErrorText(e) : "On-device wake word failed to start; using the browser"));
    if (blocked && app().toast) app().toast("Tap anywhere to re-arm the wake word", "info", 5000);
    if (!micProblem && SR) { st.settings.wakeEngine = "browser"; saveSettings(); if (st.wake && !st.wakePaused && holdsListener()) startBrowserWake(); renderPanel(); }
    else if (denied) setWake(false);
    else if (st.wake && !st.wakePaused) {
      clearTimeout(st.wakeRetry);
      if (st.wakeRetryClick) { document.removeEventListener('pointerdown', st.wakeRetryClick, true); document.removeEventListener('keydown', st.wakeRetryClick, true); st.wakeRetryClick = null; }
      const retry = () => { clearTimeout(st.wakeRetry); st.wakeRetry = 0; if (st.wakeRetryClick) { document.removeEventListener('pointerdown', st.wakeRetryClick, true); document.removeEventListener('keydown', st.wakeRetryClick, true); st.wakeRetryClick = null; } if (st.wake && !st.wakePaused && (!st.localOn || !K().running())) startLocalWake(); };
      st.wakeRetryClick = () => { unlockAudio(); retry(); };
      if (!blocked) st.wakeRetry = setTimeout(retry, 4000);  // transient device error: retry soon
      // AudioBlocked needs a real user gesture; any click/tap re-arms it.
      document.addEventListener('pointerdown', st.wakeRetryClick, true);
      document.addEventListener('keydown', st.wakeRetryClick, true);
    }
  }
  async function startLocalWake() {
    if (st.localOn && K() && K().running && K().running()) return;
    st.localOn = true;
    clearTimeout(st.wakeRetry); st.wakeRetry = 0;
    try {
      await K().start(onLocalWake);
      if (!st.localOn || !st.wake || st.wakePaused || !holdsListener()) { K().stop(); st.localOn = false; }
      else if (st.phase === "message" && /re-arm the wake word|holding audio/i.test(st.phaseText || "")) orbState("idle");
    } catch (e) {
      handleLocalWakeError(e);
    }
  }
  // Always disarm the detector, even if this tab thinks it never started (a failed start leaves it armed).
  function stopLocalWake() { st.localOn = false; try { if (K()) K().stop(); } catch { /* idle */ } }
  function listenNow() {
    if (L() && (L().active() || L().callElsewhere())) return;
    if (wakeEngine() === "local") startLocalWake(); else startBrowserWake();
  }
  // After a call the detector can end up quiet (a stream the browser broke, a heal that failed, or
  // autoplay blocking audio until a click that never came). Check on a timer that it is still
  // listening, and re-arm it: the wake word must come back by itself, not only after a reload.
  function wakeWatchdog() {
    if (!st.wake || st.wakePaused || st.training || !holdsListener() || wakeEngine() !== "local" || !localCapable()) return;
    if (document.hidden || !trainedPhrases().length) return;
    if (L() && (L().active() || (L().callElsewhere && L().callElsewhere()))) return;
    const running = !!(K() && K().running && K().running());
    if (st.localOn && running) return;
    const now = Date.now();
    if (now - (st.wakeDogAt || 0) < 6000) return;
    st.wakeDogAt = now;
    if (L() && L()._log) L()._log("wake-rearm", { running, localOn: !!st.localOn });
    startLocalWake();
  }
  // The wake switch is per browser (all its tabs share it); only one tab listens, or every open tab
  // would answer. Tabs elect the listener with a Web Lock; the tab you switch to takes over.
  const LOCK = "kb-hermes-wake";
  const hasLocks = () => !!(global.navigator && navigator.locks && navigator.locks.request);
  function holdsListener() { return !hasLocks() || st.lock === "held"; }
  function claimListener(steal) {
    if (!st.wake) return;
    if (holdsListener()) { st.lock = hasLocks() ? "held" : st.lock; listenNow(); return; }
    if (st.lock === "waiting" && !steal) return;
    const id = ++st.lockSeq;
    st.lock = "waiting";
    renderPanel();
    navigator.locks.request(LOCK, steal ? { steal: true } : {}, () => new Promise((release) => {
      if (id !== st.lockSeq || !st.wake) { release(); return; }  // superseded or switched off meanwhile
      st.lock = "held"; st.lockRelease = release;
      if (!st.wakePaused) listenNow();
      renderPanel();
    })).catch(() => {
      // Another tab took the listener (steal): stand by and queue to take it back when that tab closes.
      if (id !== st.lockSeq) return;
      st.lock = null; st.lockRelease = null;
      stopWake();
      if (st.awaiting) { clearAwaiting(); if (!st.thinking && !st.speaking) orbState("idle"); }
      claimListener(false);
      renderPanel();
    });
  }
  function releaseListener() {
    st.lockSeq++;
    const r = st.lockRelease;
    st.lock = null; st.lockRelease = null;
    stopWake();
    if (r) r();
  }
  function startWake() { claimListener(false); }
  function stopWake() { clearTimeout(st.wakeRetry); st.wakeRetry = 0; if (st.wakeRetryClick) { document.removeEventListener('pointerdown', st.wakeRetryClick, true); document.removeEventListener('keydown', st.wakeRetryClick, true); st.wakeRetryClick = null; } stopLocalWake(); stopBrowserWake(); }
  function pauseWake() { if (!st.wake) return; st.wakePaused = true; stopWake(); }
  function resumeWake() {
    if (!st.wake || st.training) return;
    st.wakePaused = false;
    startWake();
    if (!st.thinking && !st.speaking) orbState("idle");
  }
  function setWake(on, opts) {
    const want = !!on;
    if (opts && opts.keepSetting && !want) { st.wake = false; micClass("wake", false); releaseListener(); renderPanel(); return; }
    unlockAudio();
    if (want && wakeEngine() === "browser" && !SR) {
      st.wake = false; st.settings.wake = false; saveSettings(); micClass("wake", false);
      orbState("message", localCapable() ? "Train a wake phrase first (Voice panel)" : "Speech input isn't supported in this browser"); renderPanel(); return;
    }
    if (want && st.settings.wakeEngine === "local" && localCapable() && !trainedPhrases().length) {
      // On-device needs the user's recordings; open the panel and start training the first phrase.
      orbState("message", "Train your wake phrase first");
      if (app().showView) app().showView("voice", { split: true });
      renderPanel();
      return;
    }
    st.wake = want;
    st.settings.wake = want;
    saveSettings();
    micClass("wake", st.wake);
    clearAwaiting();
    st.wakePaused = false;
    if (st.wake) { stopWake(); claimListener(true); orbState("message", `Wake word on — ${idleText().toLowerCase()}`); }
    else { releaseListener(); orbState("idle"); }
    renderPanel();
  }
  function toggleWake() { setWake(!st.wake); }
  function restartWakeIfOn() { if (st.wake && holdsListener()) { stopWake(); if (!st.wakePaused) startWake(); orbState("idle"); } }

  // ------------------------------------------------------------------ training
  async function train(phrase) {
    if (!localCapable() || st.training) return;
    unlockAudio();
    stopWake();
    st.training = { phrase, step: 0, recs: [], msg: "Getting the microphone ready…", state: "prep" };
    renderTraining();
    try {
      await K().load();
      await K().hold();
      // Warm the pipeline: it needs ~1 s of audio before the first embedding.
      await new Promise((r) => setTimeout(r, 1200));
      for (let i = 0; i < TRAIN_SAMPLES; i++) {
        if (!st.training) return;
        Object.assign(st.training, { step: i + 1, state: "rec", msg: `Say “${phrase}” now` });
        renderTraining();
        tone("wake");
        const rec = await K().record(TRAIN_MS);
        if (!st.training) return;
        st.training.recs.push(rec);
        Object.assign(st.training, { state: "gap", msg: i + 1 < TRAIN_SAMPLES ? "Got it. Again in a moment…" : "Learning your voice…" });
        renderTraining();
        await new Promise((r) => setTimeout(r, 700));
      }
      const res = K().enroll(phrase, st.training.recs);
      if (!res.ok) { Object.assign(st.training, { state: "fail", msg: `Couldn't learn it: ${res.error}.` }); tone("err"); renderTraining(); return; }
      Object.assign(st.training, { state: "done", msg: `Learned “${phrase}” from ${res.samples} takes. Try saying it below.` });
      tone("done");
      renderTraining();
    } catch (e) {
      if (st.training) { Object.assign(st.training, { state: "fail", msg: micErrorText(e) }); renderTraining(); }
    } finally {
      try { K().release(); } catch { /* idle */ }
      if (st.training && st.training.state !== "done" && st.training.state !== "fail") st.training = null;
      // Restart only if the wake word is on now (it may have been switched off during training).
      if (st.wake) { st.wakePaused = false; startWake(); }
      renderPanel();
    }
  }
  function closeTraining() { st.training = null; renderPanel(); }

  // ------------------------------------------------------------------ Voice panel
  function panelEl() { return document.getElementById("tab-voice"); }
  function buildPanel() {
    const sec = panelEl();
    if (!sec || sec.dataset.built) return;
    sec.dataset.built = "1";
    sec.innerHTML = `
<div class="vp">
  <section class="vp-stage" aria-label="${esc(NAME())} voice status">
    <div class="vp-hud-top" aria-hidden="true"><span class="vp-tag">KB<b>//</b>${esc(TAG_NAME())}</span><span class="vp-ro vp-ro-engine"></span></div>
    <div class="vp-orb" data-state="idle">
      <canvas class="vp-wave" width="360" height="360" aria-hidden="true"></canvas>
      <svg class="vp-hud" viewBox="0 0 200 200" aria-hidden="true">
        <circle class="h-ticks" cx="100" cy="100" r="92"/>
        <g class="h-spin"><path class="h-arc" d="M100 14 A86 86 0 0 1 174.5 57"/><path class="h-arc a2" d="M100 186 A86 86 0 0 1 25.5 143"/></g>
        <g class="h-spin rev"><path class="h-arc a3" d="M186 100 A86 86 0 0 1 160.8 160.8"/><path class="h-arc a3" d="M14 100 A86 86 0 0 1 39.2 39.2"/></g>
        <circle class="h-core" cx="100" cy="100" r="58"/>
        <circle class="h-inner" cx="100" cy="100" r="66"/>
        <path class="h-cross" d="M100 2v10M100 188v10M2 100h10M188 100h10"/>
      </svg>
      <svg class="vp-sigil" viewBox="0 0 200 200" aria-hidden="true"><g class="h-sigil">${SIGIL_PATHS}</g></svg>
      <span class="vp-glyph glitch" data-text="☤" aria-hidden="true">☤</span>
    </div>
    <div class="vp-phase" aria-live="polite"></div>
    <div class="vp-heard" aria-live="polite"></div>
    <div class="vp-hud-bot" aria-hidden="true"><span class="vp-ro">MIC <i class="vp-lvl"><b></b><b></b><b></b><b></b><b></b><b></b><b></b><b></b></i></span><span class="vp-ro vp-ro-state"></span></div>
    <div class="vp-actions">
      <div class="vp-engine-slot" aria-label="Voice engine"></div>
      <button type="button" class="vp-talk" aria-label="Talk to ${esc(NAME())}">${MIC_SVG}<span>TALK</span></button>
      <button type="button" class="vp-wake-toggle" role="switch" aria-checked="false"><span class="vp-switch"></span><span class="vp-wake-label">WAKE</span></button>
      <button type="button" class="vp-stop btn ghost sm" aria-label="Stop speaking">STOP</button>
    </div>
    <div class="vp-hint muted small">Alt+M talk / hang up · Alt+Shift+M wake word · Alt+E swap Local/Cloud · Alt+[ ] switch chat</div>
  </section>
  <div class="vp-cards">
    <section class="vp-card" aria-labelledby="vp-h-wake">
      <h3 id="vp-h-wake">// WAKE PHRASES</h3>
      <div class="vp-seg" role="radiogroup" aria-label="Wake engine">
        <button type="button" data-engine="local" role="radio">On-device</button>
        <button type="button" data-engine="browser" role="radio">Browser</button>
      </div>
      <p class="vp-engine-note muted small"></p>
      <ul class="vp-phrases"></ul>
      <form class="vp-add"><input type="text" maxlength="60" placeholder="Add a phrase, e.g. Hey ${esc(NAME())}" aria-label="New wake phrase"><button type="submit" class="btn ghost sm">Add</button></form>
      <div class="vp-train-box hidden" aria-live="polite"></div>
      <div class="vp-local-only">
        <label class="vp-slider"><span>Sensitivity <b class="vp-sens-val"></b></span>
          <input type="range" class="vp-sens" min="0.04" max="0.12" step="0.005" aria-label="Wake sensitivity"></label>
        <div class="vp-test">
          <div class="vp-meter" aria-hidden="true"><i></i></div>
          <span class="vp-test-out muted small">Turn the wake word on, then say a phrase to test it.</span>
        </div>
      </div>
    </section>
    <section class="vp-card" aria-labelledby="vp-h-voice">
      <h3 id="vp-h-voice">// LOCAL VOICE</h3>
      <p class="muted small">The system voice ${esc(NAME())} speaks with on the Local engine (Cloud uses your ElevenLabs voice).</p>
      <label class="vp-row hidden"><span>Engine</span><select class="vp-engine"><option value="server">Host TTS</option><option value="browser">Browser voice</option></select></label>
      <label class="vp-row vp-server-only"><span>Voice</span><select class="vp-voice"></select></label>
      <label class="vp-slider vp-server-only"><span>Rate <b class="vp-rate-val"></b></span><input type="range" class="vp-rate" min="120" max="220" step="5"></label>
      <button type="button" class="btn ghost sm vp-test-voice">Test voice</button>
      <div id="lv-custom-voice-slot" class="lv-cv-slot"></div>
      <div id="lv-greeting-slot" class="lv-cv-slot"></div>
    </section>
    <section class="vp-card" aria-labelledby="vp-h-fb">
      <h3 id="vp-h-fb">// WHILE ASSISTANT WORKS</h3>
      <label class="vp-check"><input type="checkbox" class="vp-auto"><span>Speak replies <small class="muted">the short spoken brief; the full reply stays on screen</small></span></label>
      <label class="vp-check"><input type="checkbox" class="vp-ack"><span>Acknowledge at once <small class="muted">“On it” or what it's about to do</small></span></label>
      <label class="vp-check"><input type="checkbox" class="vp-progress"><span>Progress updates <small class="muted">a short “Still working” after long silent stretches</small></span></label>
      <label class="vp-check"><input type="checkbox" class="vp-stay"><span>Stay on the line <small class="muted">off: one request per TALK or wake word, then KB Assistant hangs up after the answer; on: a conversation until you end it</small></span></label>
    </section>
    <section id="lv-gemini-card" class="vp-card hidden" aria-labelledby="vp-h-gemini"></section>
    <section class="vp-card vp-privacy">
      <h3>// PRIVACY</h3>
      <p class="muted small"><b>Local</b>: your voice and camera stay on this host (the local LiveKit server, Whisper, and system voice all run here); the chat's model sees what the chat always sees. <b>Cloud</b>: the call runs through LiveKit Cloud; speech is transcribed by LiveKit's speech service and spoken by ElevenLabs; with general questions on, those questions (and the camera frame) go to Gemini. Wake word, on-device: detected in this browser; your trained phrase embeddings sync privately to this host (<code>wake_templates.json</code>) so desktop and phone share them. Browser wake engine: everything said while it listens goes to the browser's speech service.</p>
    </section>
  </div>
</div>`;
    const $ = (s) => sec.querySelector(s);
    $(".vp-talk").addEventListener("click", onMicClick);
    $(".vp-wake-toggle").addEventListener("click", toggleWake);
    $(".vp-stop").addEventListener("click", () => { stop(); stopListening(); });
    sec.querySelectorAll(".vp-seg button").forEach((b) => b.addEventListener("click", () => {
      st.settings.wakeEngine = b.dataset.engine; saveSettings(); restartWakeIfOn(); renderPanel();
    }));
    $(".vp-add").addEventListener("submit", async (e) => {
      e.preventDefault();
      const inp = $(".vp-add input");
      const v = inp.value.trim().replace(/\s+/g, " ");
      if (!v) return;
      const list = wakePhrases();
      if (list.some((p) => p.toLowerCase() === v.toLowerCase())) { inp.value = ""; return; }
      await savePhrases([...list.slice(1), v]);
      inp.value = "";
      if (localCapable() && st.settings.wakeEngine === "local") train(v);
    });
    $(".vp-phrases").addEventListener("click", async (e) => {
      const b = e.target.closest("button[data-act]");
      if (!b) return;
      const phrase = b.dataset.phrase;
      if (b.dataset.act === "train") train(phrase);
      else if (b.dataset.act === "forget") { K().forget(phrase); renderPanel(); restartWakeIfOn(); }
      else if (b.dataset.act === "remove") {
        if (K()) K().forget(phrase);
        await savePhrases(wakePhrases().slice(1).filter((p) => p.toLowerCase() !== phrase.toLowerCase()));
      }
    });
    $(".vp-train-box").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-act]");
      if (!b) return;
      if (b.dataset.act === "close") closeTraining();
      if (b.dataset.act === "retry") { const p = st.training && st.training.phrase; st.training = null; if (p) train(p); }
    });
    $(".vp-sens").addEventListener("input", (e) => { if (K()) K().setThreshold(Number(e.target.value)); renderSens(); });
    $(".vp-engine").addEventListener("change", (e) => { st.settings.engine = e.target.value === "browser" ? "browser" : "server"; saveSettings(); renderPanel(); });
    $(".vp-voice").addEventListener("change", (e) => { st.settings.voice = e.target.value || null; saveSettings(); });
    $(".vp-rate").addEventListener("input", (e) => { st.settings.rate = Number(e.target.value) || 180; saveSettings(); renderPanel(); });
    $(".vp-test-voice").addEventListener("click", testVoice);
    [["vp-auto", "autoSpeak"], ["vp-ack", "ack"], ["vp-progress", "progress"], ["vp-stay", "stayOn"]].forEach(([c, k]) => {
      $("." + c).addEventListener("change", (e) => { st.settings[k] = !!e.target.checked; saveSettings(); });
    });
    if (K()) K().onLevel((lv) => {
      st.level = lv === 0 ? 0 : st.level * 0.6 + lv * 0.4;
      const m = sec.querySelector(".vp-meter i"); if (m) m.style.transform = `scaleX(${Math.min(1, st.level * 1.6)})`;
      const segs = sec.querySelectorAll(".vp-lvl b"), on = Math.round(Math.min(1, st.level * 2) * segs.length);
      segs.forEach((b, i) => b.classList.toggle("on", i < on));
    });
    if (K() && K().onHeal) K().onHeal((why) => { if (L() && L()._log) L()._log("wake-mic-heal", { why }); });
    if (K() && K().onError) K().onError((err, why) => {
      if (L() && L()._log) L()._log("wake-mic-error", { why: why || "", err: String((err && (err.name || err.message)) || err) });
      handleLocalWakeError(err);
    });
    // Live closest match: hold the best score of the last ~1.5 s so it can be read.
    if (K() && K().onScore) K().onScore((b) => {
      const now = Date.now(), cur = st.score;
      if (!cur || now - cur.at > 1500 || b.distance / b.threshold < cur.distance / cur.threshold) st.score = Object.assign({ at: now }, b);
      if (!st.scoreTimer) st.scoreTimer = setTimeout(() => { st.scoreTimer = 0; renderWakeTest(); }, 150);
    });
    // Short pane (e.g. stacked over Chat on a phone): switch to a compact stage so Talk stays visible.
    if (global.ResizeObserver) new ResizeObserver((entries) => {
      const h = entries[0].contentRect.height;
      if (h > 0) sec.classList.toggle("vp-short", h < 600);
    }).observe(sec);
    startWaveLoop();
  }
  async function savePhrases(aliases) {
    try { if (app().saveWakePhrases) await app().saveWakePhrases(aliases); } catch (e) { orbState("message", "Couldn't save: " + ((e && e.message) || e)); }
    renderPanel();
    restartWakeIfOn();
  }
  function renderSens() {
    const sec = panelEl();
    if (!sec || !K()) return;
    const v = K().threshold;
    const s = sec.querySelector(".vp-sens"), out = sec.querySelector(".vp-sens-val");
    if (s && document.activeElement !== s) s.value = String(v);
    if (out) out.textContent = v < 0.06 ? "strict" : v > 0.09 ? "loose" : "balanced";
  }
  function renderWakeTest() {
    const out = document.querySelector("#tab-voice .vp-test-out");
    if (!out) return;
    const w = st.lastWake, sc = st.score, now = Date.now();
    out.classList.remove("hit", "near");
    if (w && now - w.at < 4000) {
      out.textContent = `> HEARD “${w.phrase}” · ${w.distance.toFixed(3)} < ${(w.threshold || 0).toFixed(3)}`;
      out.classList.add("hit"); setTimeout(renderWakeTest, 4100);
    } else if (sc && now - sc.at < 2500) {
      const near = sc.distance < sc.threshold * 1.5;
      out.textContent = `> closest “${sc.phrase}” · ${sc.distance.toFixed(3)} (fires below ${sc.threshold.toFixed(3)})${near ? " · almost: loosen sensitivity or retrain" : ""}`;
      if (near) out.classList.add("near");
      setTimeout(renderWakeTest, 2600);
    } else {
      out.textContent = st.wake && !holdsListener() ? "> another tab of this browser is listening · switch to this tab to listen here"
        : st.wake && wakeEngine() === "local" ? "> listening on this device · say a phrase to test it" : "> turn the wake word on, then say a phrase to test it";
    }
  }
  function renderTraining() {
    const box = document.querySelector("#tab-voice .vp-train-box");
    if (!box) return;
    const t = st.training;
    box.classList.toggle("hidden", !t);
    if (!t) { box.innerHTML = ""; return; }
    const dots = Array.from({ length: TRAIN_SAMPLES }, (_, i) => `<i class="${i < t.recs.length ? "done" : i + 1 === t.step && t.state === "rec" ? "rec" : ""}"></i>`).join("");
    box.dataset.state = t.state;
    box.innerHTML = `<div class="vp-train-head"><b>Training “${esc(t.phrase)}”</b><span class="vp-dots">${dots}</span></div>
      <div class="vp-train-msg">${esc(t.msg)}</div>
      ${t.state === "rec" ? '<div class="vp-meter big"><i></i></div>' : ""}
      ${t.state === "done" || t.state === "fail" ? `<div class="vp-train-actions">${t.state === "fail" ? '<button type="button" class="btn sm" data-act="retry">Try again</button>' : ""}<button type="button" class="btn ghost sm" data-act="close">${t.state === "done" ? "Done" : "Cancel"}</button></div>` : ""}`;
  }
  function renderPhrases(sec) {
    const ul = sec.querySelector(".vp-phrases");
    const list = wakePhrases();
    const local = localCapable() && st.settings.wakeEngine === "local";
    ul.innerHTML = list.map((p, i) => {
      const tr = local ? K().trained(p) : null;
      const status = !local ? "" : tr ? `<span class="vp-badge ok" title="Your takes differed by ${(tr.spread || 0).toFixed(3)}; a match fires below ${tr.threshold.toFixed(3)}">trained · ${tr.samples} takes · &lt;${tr.threshold.toFixed(3)}</span>` : '<span class="vp-badge warn">not trained</span>';
      return `<li class="vp-phrase${tr ? " trained" : ""}"><span class="vp-phrase-name">${esc(p)}</span>${i === 0 ? '<span class="vp-badge">name</span>' : ""}${status}
        <span class="vp-phrase-actions">${local ? `<button type="button" class="btn ghost xs" data-act="train" data-phrase="${esc(p)}">${tr ? "Retrain" : "Train"}</button>` : ""}
        ${local && tr ? `<button type="button" class="btn ghost xs" data-act="forget" data-phrase="${esc(p)}" title="Delete the recordings">Forget</button>` : ""}
        ${i > 0 ? `<button type="button" class="icon-x" data-act="remove" data-phrase="${esc(p)}" aria-label="Remove ${esc(p)}">×</button>` : ""}</span></li>`;
    }).join("");
  }
  function fillVoices(sel) {
    const voices = (st.info && st.info.voices) || [];
    const sig = voices.map((v) => (v.name || "") + "|" + (v.lang || "")).join(",");
    if (sel.dataset.sig === sig && sel.options.length) { sel.value = st.settings.voice || ""; return; }
    sel.dataset.sig = sig;
    const list = voices.slice().sort((a, b) => {
      const ae = /^en/i.test(a.lang || "") ? 0 : 1, be = /^en/i.test(b.lang || "") ? 0 : 1;
      return ae - be || String(a.lang || "").localeCompare(String(b.lang || "")) || String(a.name || "").localeCompare(String(b.name || ""));
    });
    sel.innerHTML = "";
    const def = document.createElement("option");
    def.value = "";
    def.textContent = "Default" + (st.info && st.info.default_voice ? ` (${st.info.default_voice})` : "");
    sel.appendChild(def);
    list.forEach((v) => {
      const o = document.createElement("option");
      o.value = v.name || "";
      o.textContent = `${v.name || "Voice"} (${v.lang || "?"})`;
      sel.appendChild(o);
    });
    sel.value = st.settings.voice || "";
  }
  function renderStage() {
    const sec = panelEl();
    if (!sec || !sec.dataset.built) return;
    const orb = sec.querySelector(".vp-orb");
    orb.dataset.state = st.phase;
    sec.querySelector(".vp-phase").textContent = st.phaseText || idleText();
    const code = { idle: st.wake ? "ARMED" : "STANDBY", listening: "RX", awaiting: "RX·CMD", thinking: "WORKING", speaking: "TX", message: "NOTICE" }[st.phase] || st.phase.toUpperCase();
    sec.querySelector(".vp-ro-state").textContent = `STATE ${code}`;
    sec.querySelector(".vp-ro-engine").textContent = "WAKE " + (wakeEngine() === "local" ? "ON-DEVICE" : "BROWSER") + (!st.wake ? " ○" : holdsListener() ? " ●" : " ◐ OTHER TAB");
    sec.querySelector(".vp-heard").textContent = st.heard ? `“${st.heard}”` : "";
    const tg = sec.querySelector(".vp-wake-toggle");
    tg.setAttribute("aria-checked", st.wake ? "true" : "false");
    tg.classList.toggle("on", st.wake);
    sec.querySelector(".vp-talk").classList.toggle("listening", st.listening);
    sec.querySelector(".vp-stop").disabled = !st.speaking && !st.listening && !st.queue.length;
  }
  function renderPanel() {
    const sec = panelEl();
    if (!sec) return;
    buildPanel();
    const tag = sec.querySelector(".vp-tag");
    if (tag) tag.innerHTML = `KB<b>//</b>${esc(TAG_NAME())}`;
    const local = localCapable();
    sec.querySelectorAll(".vp-seg button").forEach((b) => {
      const on = (b.dataset.engine === "local") === (wakeEngine() === "local" || (st.settings.wakeEngine === "local" && local));
      b.classList.toggle("active", on);
      b.setAttribute("aria-checked", on ? "true" : "false");
      if (b.dataset.engine === "local") b.disabled = !local;
      if (b.dataset.engine === "browser") b.disabled = !SR;
    });
    const note = sec.querySelector(".vp-engine-note");
    const wantLocal = st.settings.wakeEngine === "local" && local;
    if (!local) {
      if (K() && !K().supported()) {
        note.textContent = "On-device needs a secure (HTTPS) page with Web Audio support.";
      } else {
        note.innerHTML = 'On-device wake-word assets aren\'t installed yet. <button type="button" class="btn primary xs vp-install-assets" style="margin-left:6px">Install Wake-Word Assets</button>';
        const btn = note.querySelector(".vp-install-assets");
        if (btn) {
          btn.onclick = async () => {
            btn.disabled = true;
            btn.textContent = "Installing…";
            try {
              const res = await app().api("/api/livekit/install", {
                method: "POST",
                body: JSON.stringify({ components: ["assets"] }),
              });
              if (res && res.ok) {
                if (app().showToast) app().showToast("Wake-word assets installed!", "ok");
                await loadInfo();
                renderPanel();
              } else {
                const msg = (res && res.errors && res.errors.join("; ")) || "Asset install failed.";
                if (app().showToast) app().showToast(msg, "err", 7000);
                btn.disabled = false;
                btn.textContent = "Install Wake-Word Assets";
              }
            } catch (err) {
              if (app().showToast) app().showToast((err && err.message) || "Asset install failed", "err", 7000);
              btn.disabled = false;
              btn.textContent = "Install Wake-Word Assets";
            }
          };
        }
      }
    } else {
      note.textContent = wantLocal ? "Private and offline. Train each phrase with your own voice (4 short takes)." : "Uses the browser's speech service continuously while listening.";
    }
    sec.querySelector(".vp-local-only").classList.toggle("hidden", !wantLocal);
    renderPhrases(sec);
    renderTraining();
    renderSens();
    renderWakeTest();
    const eng = sec.querySelector(".vp-engine");
    eng.value = st.settings.engine === "browser" ? "browser" : "server";
    const serverOk = st.serverAvailable;
    eng.querySelector('option[value="server"]').disabled = !serverOk;
    sec.querySelectorAll(".vp-server-only").forEach((el) => el.classList.toggle("hidden", st.settings.engine === "browser" || !serverOk));
    fillVoices(sec.querySelector(".vp-voice"));
    const r = st.settings.rate != null ? st.settings.rate : (st.info && st.info.default_rate) || 180;
    const rate = sec.querySelector(".vp-rate");
    if (document.activeElement !== rate) rate.value = String(r);
    sec.querySelector(".vp-rate-val").textContent = `${Math.round(r)} wpm`;
    sec.querySelector(".vp-auto").checked = !!st.settings.autoSpeak;
    sec.querySelector(".vp-ack").checked = !!st.settings.ack;
    sec.querySelector(".vp-progress").checked = !!st.settings.progress;
    sec.querySelector(".vp-stay").checked = !!st.settings.stayOn;
    renderStage();
  }
  // Canvas halo around the orb: it moves only while KB Assistant speaks (following KB Assistant's voice level
  // during a call), and is a still, faint ring otherwise. The user's own voice shows on the MIC
  // meter below, never on the orb. Paused when the panel isn't on screen.
  function startWaveLoop() {
    const reduce = global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let t0 = performance.now();
    const draw = (now) => {
      const sec = panelEl();
      const cv = sec && sec.querySelector(".vp-wave");
      if (!cv) return;
      requestAnimationFrame(draw);
      if (!cv.offsetParent || document.hidden) return;
      const ctx = cv.getContext("2d"), W = cv.width, H = cv.height, cx = W / 2, cy = H / 2;
      const t = (now - t0) / 1000;
      ctx.clearRect(0, 0, W, H);
      // The orb's data-state is set by whichever engine is talking (this file, or live.js in a call).
      const phase = (cv.closest(".vp-orb") || {}).dataset?.state || st.phase;
      const speaking = phase === "speaking";
      const L = global.HermesLive;
      const inCall = !!(L && L.active && L.active());
      const voiceLvl = inCall && L.agentLevel ? L.agentLevel() : 0;
      st.haloLevel = (st.haloLevel || 0) * 0.7 + voiceLvl * 0.3;
      const amp = !speaking ? 0.05
        : inCall ? Math.min(1, 0.15 + st.haloLevel * 2.5)
          : 0.5 + 0.5 * Math.abs(Math.sin(t * 5.3) * Math.sin(t * 2.1));
      st.haloAmp = amp;
      const col = speaking ? "255,43,214" : phase === "thinking" ? "255,184,48" : accentRgb();
      const bars = 96, r0 = W * 0.335;
      for (let i = 0; i < bars; i++) {
        const a = (i / bars) * Math.PI * 2;
        const wob = reduce || !speaking ? 0.5 : 0.5 + 0.5 * Math.sin(i * 0.9 + t * 3.1) * Math.cos(i * 0.37 - t * 1.7);
        const len = W * 0.02 + W * 0.13 * amp * wob;
        ctx.strokeStyle = `rgba(${col},${0.25 + 0.6 * wob * amp})`;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0);
        ctx.lineTo(cx + Math.cos(a) * (r0 + len), cy + Math.sin(a) * (r0 + len));
        ctx.stroke();
      }
    };
    requestAnimationFrame(draw);
  }

  // ------------------------------------------------------------------ boot
  async function loadInfo() {
    if (!csrf()) return;  // not logged in yet: skip (avoids a 401); speak() and the panel retry later
    try {
      const res = await fetch("/api/voice/info", { credentials: "same-origin" });
      if (!res.ok) return;
      const info = await res.json();
      st.info = info || {};
      st.serverAvailable = !!info.available;
      ensureSettingsLink();
      renderPanel();
      // Wake was on last time: start it now that we know which engine is available.
      if (st.wake && !st.localOn && !st.wakeRecog && !st.wakePaused) claimListener(document.visibilityState === "visible");
      orbState(st.phase === "idle" ? "idle" : st.phase, st.phaseText);
    } catch { /* info is optional */ }
  }
  // Settings keeps a pointer to the Voice panel instead of a second copy of the controls.
  function ensureSettingsLink() {
    const grid = document.querySelector("#tab-settings .panel-grid");
    if (!grid || document.getElementById("hermes-voice-card")) return;
    const card = document.createElement("div");
    card.className = "card";
    card.id = "hermes-voice-card";
    card.innerHTML = '<h3>// KB ASSISTANT VOICE</h3><p class="muted small">Wake phrases, on-device training, voice and spoken feedback live in the Voice panel.</p><button type="button" class="btn ghost sm" id="hv-open">Open Voice panel</button>';
    card.querySelector("#hv-open").addEventListener("click", () => app().showView && app().showView("voice"));
    grid.appendChild(card);
  }
  function wireMic(btn) {
    let pressTimer = 0, suppress = false;
    const cancelPress = () => { clearTimeout(pressTimer); pressTimer = 0; };
    btn.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      suppress = false;
      cancelPress();
      pressTimer = setTimeout(() => { suppress = true; toggleWake(); }, 550);
    });
    btn.addEventListener("pointerup", cancelPress); btn.addEventListener("pointerleave", cancelPress);
    btn.addEventListener("pointercancel", cancelPress);
    btn.addEventListener("contextmenu", (e) => { e.preventDefault(); cancelPress(); if (suppress) return; suppress = true; toggleWake(); });
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      if (suppress) { suppress = false; return; }
      if (st.speaking) { stop(); return; }
      const sid = app().currentSessionId ? app().currentSessionId() || "" : "";
      if (liveToggle({ via: "composer", sessionId: sid })) return;
      onMicClick();
    });
  }
  function injectMic() {
    if (document.getElementById("mic-btn")) return;
    const right = document.querySelector("#chat-form .composer-right");
    if (!right) return;
    const btn = document.createElement("button");
    btn.id = "mic-btn";
    btn.type = "button";
    btn.className = "mic-fab";
    btn.setAttribute("aria-label", `Speak to ${NAME()}`);
    btn.setAttribute("title", `Talk to ${NAME()} in this chat (Alt+M in the Voice view) · long-press for wake word`);
    btn.innerHTML = MIC_SVG;
    wireMic(btn);
    const send = document.getElementById("send-btn");
    if (send && send.parentElement === right) right.insertBefore(btn, send);
    else right.appendChild(btn);
  }
  function wireKeys() {
    global.addEventListener("keydown", (e) => {
      // e.code, not e.key: on macOS Option+M types "µ".
      if (e.altKey && !e.ctrlKey && !e.metaKey && e.code === "KeyM") {
        e.preventDefault();
        if (e.shiftKey) toggleWake(); else onMicClick();
        return;
      }
      if (e.key === "Escape" && (st.speaking || st.queue.length)) stop();
    });
  }
  // Another tab of this browser changed the voice settings: follow it. The wake switch is shared by
  // every tab; the listener election above decides which one tab actually listens.
  function onStorage(e) {
    if (L() && e.key === L().CALL_KEY) {
      // Another tab's call holds the mic: stop listening; listen again once its heartbeat stops.
      if (e.newValue && st.wake) { stopWake(); clearTimeout(st.callTimer); st.callTimer = setTimeout(function check() {
        if (L().callElsewhere()) { st.callTimer = setTimeout(check, 3000); return; }
        restartWakeIfOn();
      }, 3000); }
      else if (!e.newValue) restartWakeIfOn();
      return;
    }
    if (e.key !== LS_KEY) return;
    let raw = null;
    try { raw = JSON.parse(e.newValue || "null"); } catch { return; }
    if (!raw || typeof raw !== "object") return;
    const was = st.wake, engineWas = wakeEngine();
    st.settings = Object.assign({}, DEFAULTS, raw);
    st.wake = !!st.settings.wake;
    micClass("wake", st.wake);
    if (was && !st.wake) { clearAwaiting(); st.wakePaused = false; releaseListener(); if (!st.thinking && !st.speaking) orbState("idle"); }
    else if (!was && st.wake) { st.wakePaused = false; claimListener(false); orbState("idle"); }
    else if (st.wake && engineWas !== wakeEngine()) restartWakeIfOn();
    renderPanel();
  }
  // The tab you switch to becomes the listener (its chat is the one you're looking at).
  function onVisible() {
    if (document.visibilityState !== "visible" || !st.wake) return;
    if (hasLocks() && st.lock !== "held") claimListener(true);
    else if (!st.wakePaused && wakeEngine() === "local" && K() && K().running && !K().running()) listenNow();
  }
  function syncWakeTemplates() {
    if (!K() || !K().sync) return;
    const app = global.KBApp;
    if (!app || (app.signedIn && !app.signedIn())) return;  // login page; kb:sessions calls again after
    K().sync().then((changed) => {
      if (!changed) return;
      renderPanel();
      if (st.wake && !st.wakePaused && wakeEngine() === "local" && !K().running()) listenNow();
    });
  }
  function init() {
    if (st.initialized) return;
    if (!document.getElementById("chat-form")) return;
    st.initialized = true;
    loadSettings();
    st.wake = !!st.settings.wake;
    ensureOrb();
    injectMic();
    wireKeys();
    global.addEventListener("storage", onStorage);
    document.addEventListener("visibilitychange", onVisible);
    document.addEventListener("kb:sessions", syncWakeTemplates);
    setInterval(wakeWatchdog, 2500);
    buildPanel();
    loadInfo();
    syncWakeTemplates();
    micClass("wake", st.wake);
    orbState("idle");
    if (global.KBDock && global.KBDock.onChange) global.KBDock.onChange(() => { orbState(st.phase, st.phaseText); renderPanel(); });
  }
  const api = {
    init, speak, stop, setThinking, turnText, turnStep, spokenBrief, train, setWake, prefs, tone,
    callEnded: () => { orbState("idle"); },
    // A spoken notice outside any turn (a timer going off): a chime, then the text.
    announce: (text) => { tone("done"); enqueue(text); },
    cancelTurn: () => { endTurn(); setThinking(false); },
    refresh: () => loadInfo(),
    isSupported() { return !!SR || localCapable(); },
    // For UI checks.
    _state: () => ({ phase: st.phase, text: st.phaseText, halo: st.haloAmp || 0, wake: st.wake, listener: holdsListener(), lock: st.lock, engine: wakeEngine(), queue: st.queue.slice(), turn: Object.assign({}, st.turn, { filler: !!st.turn.filler, progress: !!st.turn.progress }), localCapable: localCapable(), said: st.said.slice() }),
    _enqueue: enqueue, _turnStart: turnStart, _onLocalWake: onLocalWake,
  };
  global.HermesVoice = api;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => { if (document.getElementById("chat-form")) init(); });
  else if (document.getElementById("chat-form")) init();
})(window);
