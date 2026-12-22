/* KB// on-device wake word ("KB Assistant", "Hey KB Assistant", or any phrase the user sets).
 *
 * Nothing leaves the device while listening. Pipeline (all in the browser):
 *   mic -> AudioWorklet -> 16 kHz int16-scale frames of 1280 samples (80 ms)
 *   -> openWakeWord melspectrogram.onnx (8 mel frames / chunk, x/10+2)
 *   -> openWakeWord embedding_model.onnx (76 mel frames -> 96-d, every chunk)
 *   -> match the last few embeddings against the user's own recordings of each phrase
 *      (cosine-distance DTW; lower = closer). A phrase fires when the distance drops
 *      under the sensitivity threshold.
 * The user "trains" a phrase by saying it 3-5 times (enroll()); templates stay in this
 * browser's localStorage. Assets come from /static/vendor (core/harness/voice_assets.py).
 *
 * API (window.KBWake): supported(), load(), start(onWake), stop(), running(),
 *   record(ms) -> {emb, energy}, enroll(phrase, recordings), phrases(), templates(phrase),
 *   forget(phrase), threshold / setThreshold(), onLevel(cb) for a live mic meter.
 */
(function (global) {
  "use strict";
  const LS_KEY = "kb.wake.templates.v1";
  const LS_SENS = "kb.wake.threshold.v1";
  const CHUNK = 1280, MEL_CTX = 480, MEL_WIN = 76, KEEP_EMB = 32, KEEP_MEL = 120;
  const DEFAULT_THRESHOLD = 0.075, REFRACTORY_MS = 2000, MAX_ADAPTIVE = 0.14;
  const VENDOR = "/static/vendor/";
  // Health: 1.6 s of near-full-scale input (speech never stays this loud; AGC keeps it lower) or
  // 3 s with no audio at all means the shared mic stream went bad. Reopen it, at most every 4 s.
  // A freshly opened mic is loud for a moment while the browser's auto-gain settles (Firefox, after
  // every call): the level isn't judged for the first WARMUP_MS, or each reopen caused the next one (a
  // loop of reopens, the wake word deaf for 12 s and more, in the 2026-12-19 call logs). A mic the
  // page just renewed (KBMic.renewedAt) surges for longer (~6-16 s in the 2026-12-21 call logs: it was
  // still pegged 6 s after the open, so every 4 s warm-up renewed it again and again), so after a
  // renew the stream gets RENEW_SETTLE_MS before its level is judged. Heals in a row back off
  // (4, 8, 16, 30 s) so a mic that stays bad can't keep the detector churning.
  const STUCK_RMS = 12000, STUCK_CHUNKS = 20, ZERO_CHUNKS = 18, STALL_MS = 3000, HEAL_GAP_MS = 4000;
  const WARMUP_MS = 8000, RENEW_SETTLE_MS = 10000, SILENT_WARMUP_MS = 1200, HEAL_GAP_MAX_MS = 30000, HEAL_STREAK_RESET_MS = 30000;

  const st = {
    ort: null, mel: null, emb: null, loading: null,
    ctx: null, ctxCreatedAt: 0, stream: null, node: null, src: null,
    raw: new Float32Array(0), melBuf: [], embBuf: [], energy: [],
    busy: false, queue: [], onWake: null, onLevel: null, lastFire: 0, zeroChunks: 0, lastRms: 0, chunks: 0,
    recording: null, held: false, threshold: DEFAULT_THRESHOLD, templates: {}, minSeen: Infinity,
  };

  function loadTemplates() {
    try { st.templates = JSON.parse(localStorage.getItem(LS_KEY) || "{}") || {}; } catch { st.templates = {}; }
    const t = Number(localStorage.getItem(LS_SENS));
    if (t > 0.01 && t < 0.3) st.threshold = t;
  }
  function saveTemplates(push) {
    try { localStorage.setItem(LS_KEY, JSON.stringify(st.templates)); } catch { /* storage full */ }
    if (push !== false) pushToServer();
  }
  function pushToServer() {
    const api = global.KBApp && global.KBApp.api;
    if (!api) return Promise.resolve(false);
    return api("/api/livekit/wake-templates", {
      method: "POST",
      body: JSON.stringify({ templates: st.templates, threshold: st.threshold }),
    }).then(() => true).catch(() => false);
  }
  let syncPending = null;
  function sync() {
    const api = global.KBApp && global.KBApp.api;
    if (!api) return Promise.resolve(false);
    if (syncPending) return syncPending;
    syncPending = api("/api/livekit/wake-templates").then((res) => {
      const srv = (res && res.templates && typeof res.templates === "object") ? res.templates : {};
      const merged = {};
      const keys = new Set([...Object.keys(srv), ...Object.keys(st.templates)]);
      let localChanged = false;
      let serverNeedsPush = false;
      for (const k of keys) {
        const a = st.templates[k];
        const b = srv[k];
        if (a && !b) {
          merged[k] = a;
          serverNeedsPush = true;
        } else if (b && !a) {
          merged[k] = b;
          localChanged = true;
        } else if (a && b) {
          const aAt = Number(a.at || 0), bAt = Number(b.at || 0);
          if (bAt > aAt) {
            merged[k] = b;
            localChanged = true;
          } else {
            merged[k] = a;
            if (aAt > bAt) serverNeedsPush = true;
          }
        }
      }
      const srvThr = Number(res && res.threshold);
      const hasLocalThr = Number(localStorage.getItem(LS_SENS)) > 0.01;
      if (srvThr > 0.01 && srvThr < 0.3 && (!hasLocalThr || (localChanged && !Object.keys(st.templates).length))) {
        st.threshold = srvThr;
        try { localStorage.setItem(LS_SENS, String(srvThr)); } catch { /* storage */ }
        localChanged = true;
      } else if (hasLocalThr && (!srvThr || Math.abs(srvThr - st.threshold) > 1e-4) && Object.keys(merged).length) {
        serverNeedsPush = true;
      }
      if (localChanged) {
        st.templates = merged;
        compiled = null;
        saveTemplates(false);
      }
      if (serverNeedsPush) pushToServer();
      return localChanged;
    }).catch(() => false).finally(() => { syncPending = null; });
    return syncPending;
  }
  const key = (p) => String(p || "").trim().toLowerCase().replace(/\s+/g, " ");

  function supported() {
    return !!(global.AudioWorkletNode && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && global.WebAssembly && global.isSecureContext);
  }
  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src; s.async = true;
      s.onload = resolve; s.onerror = () => reject(new Error("could not load " + src));
      document.head.appendChild(s);
    });
  }
  // Load onnxruntime-web and the two openWakeWord feature models once.
  function load() {
    if (st.loading) return st.loading;
    st.loading = (async () => {
      if (!global.ort) await loadScript(VENDOR + "ort/ort.wasm.min.js");
      const ort = global.ort;
      ort.env.wasm.wasmPaths = VENDOR + "ort/";
      ort.env.wasm.numThreads = 1;  // threads need cross-origin isolation; one is plenty here
      const opts = { executionProviders: ["wasm"] };
      st.ort = ort;
      st.mel = await ort.InferenceSession.create(VENDOR + "oww/melspectrogram.onnx", opts);
      st.emb = await ort.InferenceSession.create(VENDOR + "oww/embedding_model.onnx", opts);
    })();
    st.loading.catch(() => { st.loading = null; });
    return st.loading;
  }

  // ---- feature pipeline ------------------------------------------------------
  async function melFrames(samples) {
    const t = new st.ort.Tensor("float32", samples, [1, samples.length]);
    const out = await st.mel.run({ [st.mel.inputNames[0]]: t });
    const d = out[st.mel.outputNames[0]].data;  // [time,1,frames,32]
    const frames = [];
    for (let i = 0; i + 32 <= d.length; i += 32) {
      const f = new Float32Array(32);
      for (let j = 0; j < 32; j++) f[j] = d[i + j] / 10 + 2;
      frames.push(f);
    }
    return frames;
  }
  async function embedding(frames) {
    const flat = new Float32Array(MEL_WIN * 32);
    for (let i = 0; i < MEL_WIN; i++) flat.set(frames[i], i * 32);
    const t = new st.ort.Tensor("float32", flat, [1, MEL_WIN, 32, 1]);
    const out = await st.emb.run({ [st.emb.inputNames[0]]: t });
    return Float32Array.from(out[st.emb.outputNames[0]].data);
  }
  function resetBuffers() { st.raw = new Float32Array(0); st.melBuf = []; st.embBuf = []; st.energy = []; }
  // One 80 ms chunk (int16-scale floats at 16 kHz) through mel -> embedding -> detection.
  async function processChunk(chunk) {
    let e = 0;
    for (let i = 0; i < chunk.length; i++) e += chunk[i] * chunk[i];
    const rms = Math.sqrt(e / chunk.length);
    st.lastRms = rms; st.chunks = (st.chunks || 0) + 1;
    if (st.onLevel) { try { st.onLevel(Math.min(1, rms / 6000)); } catch { /* ui only */ } }
    st.loud = rms > STUCK_RMS && Date.now() > (st.judgeAfter || 0) ? (st.loud || 0) + 1 : 0;
    if (st.loud >= STUCK_CHUNKS && !st.offline) { st.loud = 0; heal("pegged"); }
    // Detect a dead/silent MediaStreamAudioSourceNode (Firefox post-WebRTC / USB mic glitch where
    // the worklet keeps firing but audio is < -90 dBFS, i.e. rms < 1 on the 0..32767 int16 scale).
    const trk = st.stream && st.stream.getAudioTracks()[0];
    const inCall = !!(global.HermesLive && global.HermesLive.active && global.HermesLive.active());
    const zeroNow = rms < 1.0 && !st.offline && !inCall && st.onWake && Date.now() > (st.openedAt || 0) + SILENT_WARMUP_MS && trk && trk.readyState === "live" && !trk.muted;
    st.zeroChunks = zeroNow ? (st.zeroChunks || 0) + 1 : 0;
    if (st.zeroChunks >= ZERO_CHUNKS) { st.zeroChunks = 0; heal("silent"); }
    const raw = new Float32Array(Math.min(st.raw.length, MEL_CTX) + chunk.length);
    raw.set(st.raw.subarray(Math.max(0, st.raw.length - MEL_CTX)), 0);
    raw.set(chunk, raw.length - chunk.length);
    st.raw = raw;
    const frames = await melFrames(raw.length >= CHUNK + MEL_CTX ? raw : padFront(raw, CHUNK + MEL_CTX));
    st.melBuf.push(...frames.slice(-8));
    if (st.melBuf.length > KEEP_MEL) st.melBuf.splice(0, st.melBuf.length - KEEP_MEL);
    if (st.melBuf.length < MEL_WIN) return;
    const v = await embedding(st.melBuf.slice(-MEL_WIN));
    st.embBuf.push(v); st.energy.push(rms);
    if (st.embBuf.length > KEEP_EMB) { st.embBuf.shift(); st.energy.shift(); }
    if (st.recording) { st.recording.emb.push(v); st.recording.energy.push(rms); }
    else if (st.onWake) detect();
  }
  function padFront(a, n) { const o = new Float32Array(n); o.set(a, n - a.length); return o; }

  // ---- matching --------------------------------------------------------------
  function unit(v) {
    let n = 0; for (let i = 0; i < v.length; i++) n += v[i] * v[i];
    n = Math.sqrt(n) || 1;
    const o = new Float32Array(v.length); for (let i = 0; i < v.length; i++) o[i] = v[i] / n;
    return o;
  }
  // Cosine-distance DTW normalised by path length (inputs already unit vectors).
  function dtw(a, b) {
    const n = a.length, m = b.length;
    const D = new Float64Array((n + 1) * (m + 1)).fill(Infinity), L = new Float64Array((n + 1) * (m + 1));
    D[0] = 0;
    const W = m + 1;
    for (let i = 1; i <= n; i++) {
      for (let j = 1; j <= m; j++) {
        let dot = 0; const x = a[i - 1], y = b[j - 1];
        for (let k = 0; k < x.length; k++) dot += x[k] * y[k];
        const c = 1 - dot;
        let best = (i - 1) * W + (j - 1);
        if (D[(i - 1) * W + j] < D[best]) best = (i - 1) * W + j;
        if (D[i * W + (j - 1)] < D[best]) best = i * W + (j - 1);
        D[i * W + j] = c + D[best]; L[i * W + j] = L[best] + 1;
      }
    }
    return D[n * W + m] / L[n * W + m];
  }
  function score(tmpl, buf) {
    // Try windows a little shorter/longer than the template to absorb speaking speed.
    let best = Infinity;
    for (const extra of [-1, 0, 1, 2]) {
      const len = tmpl.length + extra;
      if (len < 2 || len > buf.length) continue;
      best = Math.min(best, dtw(tmpl, buf.slice(buf.length - len)));
    }
    return best;
  }
  let compiled = null;
  function compiledTemplates() {
    if (compiled) return compiled;
    compiled = Object.entries(st.templates).map(([phrase, rec]) => ({
      phrase: rec.label || phrase, spread: Number(rec.spread) || 0,
      samples: (rec.samples || []).map((s) => s.map((v) => unit(Float32Array.from(v)))),
    })).filter((p) => p.samples.length);
    return compiled;
  }
  // Real voices vary more between takes than synthetic ones: if the user's own takes differ by
  // `spread`, a live match must be allowed about that much too. The slider is the floor.
  function phraseThreshold(p) { return Math.max(st.threshold, Math.min((p.spread || 0) * 1.25, MAX_ADAPTIVE)); }
  function detect() {
    const now = Date.now();
    if (now - st.lastFire < REFRACTORY_MS) return;
    const tail = st.energy.slice(-3);
    if (!tail.length || Math.max(...tail) < 150) return;  // silence: skip the maths
    const buf = st.embBuf.slice(-14).map(unit);
    let hit = null, best = null;
    for (const p of compiledTemplates()) {
      const thr = phraseThreshold(p);
      for (const t of p.samples) {
        const d = score(t, buf);
        if (d < st.minSeen) st.minSeen = d;
        // Compare as a fraction of each phrase's own threshold, so phrases trained loosely and tightly rank fairly.
        if (!best || d / thr < best.distance / best.threshold) best = { phrase: p.phrase, distance: d, threshold: thr };
        if (d < thr && (!hit || d / thr < hit.distance / hit.threshold)) hit = { phrase: p.phrase, distance: d, threshold: thr };
      }
    }
    if (best && st.onScore) { try { st.onScore(best); } catch { /* ui only */ } }
    if (hit) { st.lastFire = now; st.embBuf = []; st.energy = []; try { st.onWake(hit); } catch { /* caller's problem */ } }
  }

  // ---- audio capture ---------------------------------------------------------
  // The AudioWorklet lives in its own static file: the page CSP allows scripts from 'self' only.
  const WORKLET_URL = "/static/wake_worklet.js?v=20261221a";

  function pump() {
    if (st.busy) return;
    const next = st.queue.shift();
    if (!next) return;
    st.busy = true;
    processChunk(next).catch(() => {}).finally(() => { st.busy = false; pump(); });
  }
  // Browsers start an AudioContext suspended until the user clicks (autoplay policy), and Firefox
  // only honours a click that is still "fresh" when the context is created. Training and the wake
  // toggle await the model load and the mic permission prompt first, so the click is stale by
  // then. prime() must be called synchronously in the click handler: it creates (or resumes) one
  // context that is kept for the whole page, suspended between uses rather than closed.
  const modulesLoaded = new WeakSet();
  function newContext(rate) {
    const AC = global.AudioContext || global.webkitAudioContext;
    return rate ? new AC({ sampleRate: rate }) : new AC();
  }
  function prime() {
    if (!(global.AudioContext || global.webkitAudioContext)) return;
    try {
      if (!st.keepCtx || st.keepCtx.state === "closed") { st.keepCtx = newContext(0); st.ctxCreatedAt = Date.now(); }
      if (st.keepCtx.state === "suspended") st.keepCtx.resume().catch(() => {});
    } catch { /* unsupported: openMic reports it */ }
  }
  async function withModule(ctx) {
    if (!modulesLoaded.has(ctx)) { await ctx.audioWorklet.addModule(WORKLET_URL); modulesLoaded.add(ctx); }
    return ctx;
  }
  // Firefox also can't connect a microphone to a context running at a different sample rate
  // ("Connecting AudioNodes from AudioContexts with different sample-rate is currently not
  // supported"), and it doesn't report the mic's rate. Try the kept context first, then fresh
  // ones at the mic's rate (where reported) and the common hardware rates.
  // Always try the kept (user-gesture-primed) AudioContext FIRST: creating a brand-new
  // AudioContext inside an async heal() or post-call timer starts suspended in Firefox and throws
  // AudioBlocked. Only fall back to fresh contexts if the kept one rejects the stream's rate.
  async function openContextFor(stream, rates) {
    const track = stream.getAudioTracks()[0];
    const micRate = track && track.getSettings ? (track.getSettings() || {}).sampleRate : 0;
    const tries = [...new Set(rates || ["keep", micRate || 0, 48000, 44100, 32000, 16000])];
    let lastErr = null;
    for (const rate of tries) {
      let ctx = null;
      try {
        ctx = rate === "keep" ? (st.keepCtx && st.keepCtx.state !== "closed" ? st.keepCtx : newContext(0)) : newContext(rate);
        const src = ctx.createMediaStreamSource(stream);
        await withModule(ctx);
        if (ctx !== st.keepCtx) {
          try { if (st.keepCtx) st.keepCtx.close(); } catch { /* gone */ }
          st.keepCtx = ctx;
          st.ctxCreatedAt = Date.now();
        }
        st.ctx = ctx; st.src = src;
        return;
      } catch (e) {
        lastErr = e;
        try { if (ctx && ctx !== st.keepCtx) ctx.close(); } catch { /* gone */ }
      }
    }
    throw lastErr || new Error("No usable audio context");
  }
  // Resume, but never wait forever: a context the browser is holding stays suspended and its
  // resume() promise never settles.
  async function ensureRunning(ctx) {
    if (ctx.state === "running") return;
    await Promise.race([ctx.resume().catch(() => {}), new Promise((r) => setTimeout(r, 2500))]);
    if (ctx.state !== "running") {
      const e = new Error("the browser is holding audio until you click; press the button again");
      e.name = "AudioBlocked";
      throw e;
    }
  }

  // makeSource (tests only): (ctx) => AudioNode used instead of the microphone.
  // One open at a time: a second caller waits for the first instead of opening a second stream
  // (that one would leak, still feeding audio after closeMic).
  function openMic(makeSource, makeCtx) {
    if (!st.opening) st.opening = openMicNow(makeSource, makeCtx).finally(() => { st.opening = null; });
    return st.opening;
  }
  async function openMicNow(makeSource, makeCtx) {
    if (st.stream || st.ctx) return;
    await load();
    try {
      // The page's shared mic (live.js): one permission prompt for the wake word and calls.
      if (!makeSource) st.stream = global.KBMic ? new MediaStream([await global.KBMic.clone()])
        : await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      if (makeCtx || makeSource) {
        st.ctx = makeCtx ? makeCtx() : newContext(0);
        await withModule(st.ctx);
        st.src = makeSource ? await makeSource(st.ctx) : st.ctx.createMediaStreamSource(st.stream);
      } else {
        await openContextFor(st.stream);
      }
      st.node = new AudioWorkletNode(st.ctx, "kb-wake-tap");
      const track = st.stream && st.stream.getAudioTracks()[0];
      if (track) track.addEventListener("ended", () => { if (st.stream && st.stream.getAudioTracks()[0] === track) heal("ended"); });
      st.lastChunk = st.openedAt = Date.now();
      st.judgeAfter = st.openedAt + (global.KBMic && global.KBMic.renewedAt && st.openedAt - global.KBMic.renewedAt < 5000 ? RENEW_SETTLE_MS : WARMUP_MS);
      st.node.port.onmessage = (e) => {
        st.lastChunk = Date.now();
        st.queue.push(e.data);
        if (!st.offline && st.queue.length > 6) st.queue.splice(0, st.queue.length - 6);  // fall behind -> drop oldest
        pump();
      };
      st.src.connect(st.node);
      // The tap outputs silence; connecting it keeps every browser pulling audio through it.
      st.node.connect(st.ctx.destination);
      st.offline = typeof OfflineAudioContext !== "undefined" && st.ctx instanceof OfflineAudioContext;
      if (!st.offline) {
        await ensureRunning(st.ctx);
        clearInterval(st.health);
        st.health = setInterval(() => {
          if (!st.ctx || st.healing) return;
          // A suspended AudioContext (e.g. background tab or autoplay policy) isn't a broken mic;
          // don't tear down the stream in a heal loop while hidden.
          if (st.ctx.state !== "running") {
            if (typeof document !== "undefined" && document.hidden) return;
            st.ctx.resume().catch(() => {});
            return;
          }
          if (Date.now() - st.lastChunk > STALL_MS) heal("stalled");
        }, 1000);
      }
    } catch (e) {
      closeMic();
      throw e;
    }
    resetBuffers();
  }
  // Release the microphone entirely (so speech recognition or other apps can use it). The kept
  // context is only suspended, so the next open needs no fresh click.
  function closeMic() {
    clearInterval(st.health); st.health = 0; st.loud = 0; st.zeroChunks = 0;
    if (st.onLevel) { try { st.onLevel(0); } catch { /* ui only */ } }  // a closed mic reads empty, not frozen
    try { if (st.src) st.src.disconnect(); } catch { /* gone */ }
    try { if (st.node) { st.node.port.onmessage = null; st.node.disconnect(); } } catch { /* gone */ }
    try { if (st.stream) st.stream.getTracks().forEach((t) => (global.KBMic ? global.KBMic.release(t) : t.stop())); } catch { /* gone */ }
    try {
      if (st.ctx && !st.offline) { if (st.ctx === st.keepCtx) st.ctx.suspend().catch(() => {}); else st.ctx.close(); }
    } catch { /* gone */ }
    st.src = st.node = st.stream = st.ctx = null;
    st.queue = [];
    resetBuffers();
  }

  // Reopen the mic under the running detector (shared stream renewed first, see KBMic.renew).
  async function heal(why) {
    if (st.healing || !st.stream || !st.onWake || st.held || st.recording) return;
    const since = Date.now() - (st.healedAt || 0);
    const streak = since > HEAL_STREAK_RESET_MS ? 0 : (st.healStreak || 0);
    const wait = Math.min(HEAL_GAP_MAX_MS, HEAL_GAP_MS * 2 ** Math.max(0, streak - 1)) - since;
    if (wait > 0) {
      // Healed moments ago. A pegged or stalled mic is noticed again by the checks if it's still
      // bad, so nothing is queued (a queued retry reopened a mic that had already recovered).
      // A cut track sends "ended" only once: retry that one when the gap is over.
      if (why === "ended" && !st.healRetry) st.healRetry = setTimeout(() => { st.healRetry = 0; heal(why); }, wait);
      return;
    }
    st.healing = true; st.healedAt = Date.now(); st.healStreak = streak + 1;
    const cb = st.onWake;
    if (st.onHeal) { try { st.onHeal(why); } catch { /* ui only */ } }
    try {
      closeMic();
      if (global.KBMic && global.KBMic.renew) {
        try { await global.KBMic.renew(why); } catch { /* try reopening with existing/new stream */ }
      }
      if (st.onWake === cb) await openMic();
    } catch (e) {
      // Never swallow a failed heal silently: closeMic() already tore down the stream, so the
      // caller must know the detector stopped and needs to re-arm (e.g. on next user gesture).
      if (st.onWake === cb && st.onError) { try { st.onError(e, why); } catch { /* ui only */ } }
    } finally { st.healing = false; }
  }
  async function start(onWake) {
    st.onWake = onWake;
    await openMic();
    // stop() ran while the mic was opening: don't leave it open.
    if (st.onWake !== onWake && !st.recording && !st.held) closeMic();
  }
  function stop() { st.onWake = null; if (!st.recording && !st.held) closeMic(); }

  // Record `ms` of audio for training; returns the embeddings captured (and their energies).
  // The mic stays open between takes while held (hold()/release()), so the ~1 s feature
  // warm-up happens once per training session, not once per take.
  async function record(ms) {
    await openMic();
    st.embBuf = []; st.energy = [];
    st.recording = { emb: [], energy: [] };
    await new Promise((r) => setTimeout(r, ms));
    const rec = st.recording;
    st.recording = null;
    if (!st.onWake && !st.held) closeMic();
    return rec;
  }
  async function hold() { st.held = true; await openMic(); }
  function release() { st.held = false; if (!st.onWake) closeMic(); }
  // Keep just the embeddings that cover the spoken phrase (by energy), as in the prototype.
  function trim(rec) {
    const e = rec.energy;
    if (!e.length) return null;
    const peak = Math.max(...e);
    if (peak < 400) return null;  // nothing said
    const thr = Math.max(peak * 0.1, 200);
    let s0 = e.findIndex((v) => v > thr), s1 = e.length - 1 - [...e].reverse().findIndex((v) => v > thr);
    // Each embedding spans 760 ms, so the phrase is "in view" from ~3 chunks after it starts
    // until ~1 chunk after it ends.
    const a = Math.min(e.length - 1, s0 + 3), b = Math.min(e.length - 1, s1 + 1);
    const out = rec.emb.slice(a, b + 1);
    return out.length >= 2 ? out : null;
  }
  // Save a phrase from 3+ recordings. Returns {ok, samples, spread} or {ok:false, error}.
  function enroll(phrase, recordings) {
    const k = key(phrase);
    if (!k) return { ok: false, error: "empty phrase" };
    const samples = recordings.map(trim).filter(Boolean);
    if (samples.length < 3) return { ok: false, error: `only ${samples.length} usable recording(s); say the phrase clearly each time` };
    const u = samples.map((s) => s.map(unit));
    let spread = 0;
    for (let i = 0; i < u.length; i++) for (let j = i + 1; j < u.length; j++) spread = Math.max(spread, dtw(u[i], u[j]));
    st.templates[k] = { label: String(phrase).trim(), at: Date.now(), spread,
      samples: samples.map((s) => s.map((v) => Array.from(v, (x) => Math.round(x * 1e4) / 1e4))) };
    compiled = null;
    saveTemplates();
    return { ok: true, samples: samples.length, spread };
  }
  function forget(phrase) { delete st.templates[key(phrase)]; compiled = null; saveTemplates(); }
  function trained(phrase) {
    const t = st.templates[key(phrase)];
    return t ? { samples: t.samples.length, at: t.at, spread: t.spread, threshold: phraseThreshold({ spread: t.spread }) } : null;
  }
  function setThreshold(v) {
    const n = Number(v);
    if (!(n > 0.01 && n < 0.3)) return;
    st.threshold = n;
    try { localStorage.setItem(LS_SENS, String(n)); } catch { /* storage */ }
    pushToServer();
  }

  loadTemplates();
  global.KBWake = {
    supported, load, prime, start, stop, record, hold, release, enroll, forget, trained, setThreshold, sync,
    running: () => !!(st.ctx && st.onWake),
    get threshold() { return st.threshold; },
    phrases: () => Object.values(st.templates).map((t) => t.label),
    onLevel(cb) { st.onLevel = cb; },
    onHeal(cb) { st.onHeal = cb; },
    onError(cb) { st.onError = cb; },
    _heal: (why) => { st.healedAt = 0; st.healStreak = 0; return heal(why); },
    // Live closest match while listening: {phrase, distance, threshold} every 80 ms of sound.
    onScore(cb) { st.onScore = cb; },
    // For tests: feed raw 16 kHz int16-scale samples without a microphone.
    async feed(samples, onWake) {
      await load();
      const prev = st.onWake;
      if (onWake) st.onWake = onWake;
      for (let i = 0; i + CHUNK <= samples.length; i += CHUNK) await processChunk(Float32Array.from(samples.subarray(i, i + CHUNK)));
      st.onWake = prev;
    },
    _dtw: dtw, _trim: trim, _unit: unit, _reset() { resetBuffers(); st.lastFire = 0; st.minSeen = Infinity; },
    get _minSeen() { return st.minSeen; },
    _openContextFor: openContextFor,
    _keepCtx() { return st.keepCtx; },
    _diag: () => ({ rms: Math.round((st.lastRms || 0) * 100) / 100, chunks: st.chunks || 0, lastChunkAgo: st.lastChunk ? Date.now() - st.lastChunk : -1, busy: !!st.busy, queue: st.queue.length, zeroChunks: st.zeroChunks || 0, loud: st.loud || 0 }),
    async _startWithSource(onWake, makeSource, makeCtx) { st.onWake = onWake; await openMic(makeSource, makeCtx); return st.ctx; },
    _idle: () => !st.busy && !st.queue.length,
    _beginRecord() { st.recording = { emb: [], energy: [] }; resetBuffers(); },
    _endRecord() { const r = st.recording; st.recording = null; return r; },
  };
})(window);
