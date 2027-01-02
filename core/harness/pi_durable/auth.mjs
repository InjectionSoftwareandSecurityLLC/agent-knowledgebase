// Credential store & multi-provider pi-ai registry for the KB Harness Pi Durable runtime.
// Wires built-in providers (anthropic, google, github-copilot, openai, openrouter) and
// optional user-installed Pi provider extensions (such as `pi-gemini-app`) to
// ~/.pi/agent/auth.json (writing back OAuth refreshes atomically at mode 0600) and
// environment variables (ANTHROPIC_OAUTH_TOKEN, ANTHROPIC_API_KEY, GEMINI_API_KEY, OPENAI_API_KEY, etc.).
import { chmodSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { registerHooks, stripTypeScriptTypes } from "node:module";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import * as piAi from "@earendil-works/pi-ai";
import { createModels, getSupportedThinkingLevels } from "@earendil-works/pi-ai/models";
import { anthropicProvider } from "@earendil-works/pi-ai/providers/anthropic";
import { githubCopilotProvider } from "@earendil-works/pi-ai/providers/github-copilot";
import { googleProvider } from "@earendil-works/pi-ai/providers/google";
import { openaiProvider } from "@earendil-works/pi-ai/providers/openai";
import { opencodeProvider } from "@earendil-works/pi-ai/providers/opencode";
import { openrouterProvider } from "@earendil-works/pi-ai/providers/openrouter";

const EFFORT_VARIANT_LEVELS = ["low", "medium", "high", "xhigh"];
const EFFORT_LABELS = { low: "Low", medium: "Medium", high: "High", xhigh: "XHigh", max: "Max" };
const PI_DURABLE_PKG_URL = pathToFileURL(join(dirname(fileURLToPath(import.meta.url)), "package.json")).href;
const TS_STRIP_PREFIXES = new Set();
const OPTIONAL_CLEANUP_FNS = new Set();
let tsHookInstalled = false;

function ensureTsHooksForPackage(pkgRoot) {
  const prefix = pathToFileURL(pkgRoot).href;
  TS_STRIP_PREFIXES.add(prefix.endsWith("/") ? prefix : `${prefix}/`);
  if (tsHookInstalled || typeof registerHooks !== "function" || typeof stripTypeScriptTypes !== "function") {
    return;
  }
  tsHookInstalled = true;
  registerHooks({
    resolve(specifier, context, nextResolve) {
      if (specifier === "@earendil-works/pi-ai" || specifier.startsWith("@earendil-works/pi-ai/")) {
        return nextResolve(specifier, { ...context, parentURL: PI_DURABLE_PKG_URL });
      }
      return nextResolve(specifier, context);
    },
    load(url, context, nextLoad) {
      if (url.endsWith(".ts")) {
        for (const pfx of TS_STRIP_PREFIXES) {
          if (url.startsWith(pfx)) {
            const src = readFileSync(fileURLToPath(url), "utf8");
            return {
              format: "module",
              shortCircuit: true,
              source: stripTypeScriptTypes(src, { mode: "strip", sourceUrl: url }),
            };
          }
        }
      }
      return nextLoad(url, context);
    },
  });
}

/**
 * Shut down any background subprocesses/servers started by optional providers (e.g. `agy acp`).
 */
export async function shutdownOptionalProviders() {
  const fns = Array.from(OPTIONAL_CLEANUP_FNS);
  OPTIONAL_CLEANUP_FNS.clear();
  if (!fns.length) return;
  await Promise.allSettled(fns.map((fn) => Promise.resolve().then(fn)));
}

export function piAgentDir() {
  return process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent");
}

export function authJsonPath() {
  return join(piAgentDir(), "auth.json");
}

function readJsonSafe(path) {
  if (!existsSync(path)) return {};
  try {
    const parsed = JSON.parse(readFileSync(path, "utf8"));
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function writePrivateJson(path, data) {
  mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
  const tmp = `${path}.${process.pid}.${Date.now()}.tmp`;
  writeFileSync(tmp, JSON.stringify(data, null, 2) + "\n", { mode: 0o600 });
  try {
    chmodSync(tmp, 0o600);
  } catch {
    // ignore on platforms without POSIX chmod
  }
  renameSync(tmp, path);
}

function raceAbort(promise, signal) {
  if (!signal) return promise;
  if (signal.aborted) return Promise.reject(signal.reason);
  return new Promise((res, rej) => {
    const onAbort = () => rej(signal.reason);
    signal.addEventListener("abort", onAbort, { once: true });
    promise.then(
      (v) => {
        signal.removeEventListener("abort", onAbort);
        res(v);
      },
      (e) => {
        signal.removeEventListener("abort", onAbort);
        rej(e);
      },
    );
  });
}

/**
 * Persistent CredentialStore backed by ~/.pi/agent/auth.json (same format as the Pi CLI).
 * Serializes writes per provider so concurrent OAuth refreshes never clobber each other.
 */
export class AuthJsonCredentialStore {
  constructor(filePath = authJsonPath()) {
    this.filePath = filePath;
    this.chains = new Map();
  }

  #enqueue(providerId, task, options) {
    const signal = options?.signal;
    const prev = this.chains.get(providerId) || Promise.resolve();
    const next = prev.catch(() => {}).then(async () => {
      signal?.throwIfAborted();
      return task();
    });
    const tail = next.catch(() => {});
    this.chains.set(providerId, tail);
    tail.finally(() => {
      if (this.chains.get(providerId) === tail) this.chains.delete(providerId);
    });
    return raceAbort(next, signal);
  }

  async read(providerId, options) {
    options?.signal?.throwIfAborted();
    const data = readJsonSafe(this.filePath);
    const cred = data[providerId];
    return cred && typeof cred === "object" ? cred : undefined;
  }

  async list(options) {
    options?.signal?.throwIfAborted();
    const data = readJsonSafe(this.filePath);
    return Object.entries(data)
      .filter(([, v]) => v && typeof v === "object" && (v.type === "api_key" || v.type === "oauth"))
      .map(([providerId, v]) => ({ providerId, type: v.type }));
  }

  async modify(providerId, fn, options) {
    return this.#enqueue(providerId, async () => {
      const initial = readJsonSafe(this.filePath);
      const current = initial[providerId] && typeof initial[providerId] === "object" ? initial[providerId] : undefined;
      const updated = await fn(current);
      // Per CredentialStore.modify contract, undefined means "leave unchanged" (e.g. another
      // concurrent caller already refreshed the OAuth token), not "delete".
      if (updated === undefined) {
        return current;
      }
      const latest = readJsonSafe(this.filePath);
      latest[providerId] = updated;
      writePrivateJson(this.filePath, latest);
      return updated;
    }, options);
  }

  async delete(providerId, options) {
    await this.#enqueue(providerId, async () => {
      const latest = readJsonSafe(this.filePath);
      if (Object.prototype.hasOwnProperty.call(latest, providerId)) {
        delete latest[providerId];
        writePrivateJson(this.filePath, latest);
      }
    }, options);
  }
}

/**
 * Create a pi-ai Models registry with all built-in providers wired to ~/.pi/agent/auth.json + env.
 */
export function buildModels(credentials = new AuthJsonCredentialStore()) {
  const models = createModels({ credentials });
  models.setProvider(anthropicProvider());
  models.setProvider(googleProvider());
  models.setProvider(githubCopilotProvider());
  models.setProvider(openaiProvider());
  models.setProvider(openrouterProvider());
  models.setProvider(opencodeProvider());
  return models;
}

/**
 * Locate an optional user-installed `pi-gemini-app` provider module under the Pi agent dir
 * (installed via `pi install npm:pi-gemini-app` or a local extension entry in settings.json).
 */
export function findPiGeminiAppProviderPath() {
  const agentDir = piAgentDir();
  const candidates = [
    join(agentDir, "npm", "node_modules", "pi-gemini-app", "extensions", "pi", "provider.js"),
  ];
  const settings = readJsonSafe(join(agentDir, "settings.json"));
  if (Array.isArray(settings.extensions)) {
    for (const rawEntry of settings.extensions) {
      if (typeof rawEntry !== "string" || !rawEntry.trim()) continue;
      const abs = resolve(rawEntry.trim());
      if (!/gemini-app/i.test(abs)) continue;
      candidates.push(
        abs.endsWith("provider.js") ? abs : join(abs, "provider.js"),
        join(abs, "extensions", "pi", "provider.js"),
      );
    }
  }
  for (const cand of candidates) {
    if (existsSync(cand)) return cand;
  }
  return null;
}

/**
 * Locate an optional user-installed `pi-antigravity` package under the Pi agent dir
 * (installed via `pi install npm:pi-antigravity` or a local extension entry in settings.json).
 */
export function findPiAntigravityDir() {
  const agentDir = piAgentDir();
  const candidates = [
    join(agentDir, "npm", "node_modules", "pi-antigravity"),
  ];
  const settings = readJsonSafe(join(agentDir, "settings.json"));
  if (Array.isArray(settings.extensions)) {
    for (const rawEntry of settings.extensions) {
      if (typeof rawEntry !== "string" || !rawEntry.trim()) continue;
      const abs = resolve(rawEntry.trim());
      if (!/antigravity/i.test(abs)) continue;
      candidates.push(abs, dirname(abs), dirname(dirname(abs)));
    }
  }
  for (const cand of candidates) {
    if (existsSync(join(cand, "src", "acp", "index.ts")) && existsSync(join(cand, "src", "models", "index.ts"))) {
      return cand;
    }
  }
  return null;
}

/**
 * Optionally load user-installed Pi provider packages (e.g. `pi-gemini-app`, `pi-antigravity`)
 * into a Models registry. Strictly additive and fail-open: never replaces or disables built-in providers.
 */
export async function loadOptionalProviders(models, { workspacePath } = {}) {
  const loaded = [];
  const geminiAppPath = findPiGeminiAppProviderPath();
  if (geminiAppPath) {
    try {
      const mod = await import(pathToFileURL(geminiAppPath).href);
      if (typeof mod?.createGeminiAppProvider === "function") {
        const provider = mod.createGeminiAppProvider({
          createProvider: piAi.createProvider,
          createAssistantMessageEventStream: piAi.createAssistantMessageEventStream,
          getCurrentSystemPrompt: piAi.getCurrentSystemPrompt,
          getCurrentTools: piAi.getCurrentTools,
          toToolDeclaration: piAi.toToolDeclaration,
        });
        if (provider && typeof provider === "object") {
          models.setProvider(provider);
          loaded.push(String(provider.id || "gemini-app"));
        }
      }
    } catch {
      // Optional user package failed to load; keep built-in providers working cleanly.
    }
  }

  const agyPkgDir = findPiAntigravityDir();
  if (agyPkgDir) {
    try {
      ensureTsHooksForPackage(agyPkgDir);
      const [acp, modelsMod] = await Promise.all([
        import(pathToFileURL(join(agyPkgDir, "src", "acp", "index.ts")).href),
        import(pathToFileURL(join(agyPkgDir, "src", "models", "index.ts")).href),
      ]);
      if (typeof acp?.isAgyAvailable === "function" && acp.isAgyAvailable() && typeof acp?.streamAntigravityAcp === "function") {
        const discovered = await acp.discoverAcpModels({ cwd: workspacePath || process.cwd() }).catch(() => null);
        const currentCatalog = modelsMod.getCurrentAntigravityCatalog();
        const nextCatalog = discovered?.catalog?.models?.length
          ? modelsMod.resolvedCatalog(discovered.catalog, currentCatalog)
          : currentCatalog;
        if (discovered?.catalog?.models?.length) {
          modelsMod.applyAntigravityCatalog(nextCatalog);
        }
        const stamped = typeof modelsMod.stampSideTurnCache === "function"
          ? modelsMod.stampSideTurnCache(nextCatalog.models)
          : nextCatalog.models;
        const providerId = String(modelsMod.PROVIDER_ID || "antigravity");
        const providerModels = stamped.map((m) => ({
          ...m,
          api: "antigravity-acp",
          provider: providerId,
          baseUrl: "https://antigravity.google",
          type: "chat",
        }));
        const acpManager = new acp.AcpSessionManager();
        OPTIONAL_CLEANUP_FNS.add(() => acpManager.shutdown());
        const streamHandler = (model, context, options) =>
          acp.streamAntigravityAcp(model, context, options, acpManager, {
            cwd: workspacePath || process.cwd(),
          });
        const provider = piAi.createProvider({
          id: providerId,
          name: "Antigravity (agy ACP)",
          baseUrl: "https://antigravity.google",
          auth: {
            apiKey: {
              name: "Antigravity CLI (agy)",
              check: async () => (acp.isAgyAvailable() ? { type: "oauth", source: "agy-cli" } : undefined),
              resolve: async () =>
                acp.isAgyAvailable()
                  ? { auth: { apiKey: acp.ACP_AUTH_SENTINEL || "antigravity-acp" }, source: "agy-cli" }
                  : undefined,
            },
          },
          models: providerModels,
          api: {
            stream: streamHandler,
            streamSimple: streamHandler,
          },
        });
        if (provider && typeof provider === "object") {
          models.setProvider(provider);
          loaded.push(providerId);
        }
      }
    } catch {
      // Optional pi-antigravity package failed to load; keep built-in providers working cleanly.
    }
  }
  return loaded;
}

/**
 * Create a pi-ai Models registry with built-in providers plus any optional installed Pi providers.
 */
export async function buildModelsAsync(credentials = new AuthJsonCredentialStore(), options = {}) {
  const models = buildModels(credentials);
  await loadOptionalProviders(models, options);
  return models;
}

/**
 * Query live Google Gemini App usage windows (`GetUsageInfo`) and subscription tier
 * (`GetUserStatus`) using the user-installed `pi-gemini-app` package.
 * Never returns tokens or secrets.
 */
export async function probeGeminiAppQuota() {
  const providerPath = findPiGeminiAppProviderPath();
  if (!providerPath) {
    return { ok: false, error: "pi-gemini-app not installed" };
  }
  const pkgRoot = dirname(dirname(dirname(providerPath)));
  const quotaTransportPath = join(pkgRoot, "src", "gateway", "quota-transport.mjs");
  const quotaDecodePath = join(pkgRoot, "src", "gateway", "quota.mjs");
  const subTransportPath = join(pkgRoot, "src", "gateway", "subscription-transport.mjs");
  const subDecodePath = join(pkgRoot, "src", "gateway", "subscription.mjs");
  if (!existsSync(quotaTransportPath) || !existsSync(quotaDecodePath)) {
    return { ok: false, error: "pi-gemini-app quota helpers unavailable" };
  }

  const credentials = new AuthJsonCredentialStore();
  const models = await buildModelsAsync(credentials);

  let token = "";
  let storedTier = "";
  try {
    const cred = await credentials.read("gemini-app");
    if (typeof cred?.subscriptionTier === "string" && cred.subscriptionTier.trim()) {
      storedTier = cred.subscriptionTier.trim();
    }
    const authRes = await models.getAuth("gemini-app");
    if (typeof authRes?.auth?.apiKey === "string" && authRes.auth.apiKey) {
      token = authRes.auth.apiKey;
    } else if (typeof authRes?.auth === "string" && authRes.auth) {
      token = authRes.auth;
    } else if (typeof cred?.access === "string" && cred.access) {
      token = cred.access;
    }
  } catch (err) {
    return { ok: false, error: String(err?.message || err || "auth_error") };
  }
  if (!token) {
    return { ok: false, error: "no_token" };
  }

  try {
    const [{ fetchGoogleUsageInfo }, { decodeUsageInfo }] = await Promise.all([
      import(pathToFileURL(quotaTransportPath).href),
      import(pathToFileURL(quotaDecodePath).href),
    ]);
    let fetchSub = null;
    let decodeSub = null;
    if (existsSync(subTransportPath) && existsSync(subDecodePath)) {
      try {
        const [stMod, sdMod] = await Promise.all([
          import(pathToFileURL(subTransportPath).href),
          import(pathToFileURL(subDecodePath).href),
        ]);
        fetchSub = stMod?.fetchGoogleSubscription || null;
        decodeSub = sdMod?.decodeSubscription || null;
      } catch {
        // subscription lookup is optional; fall back to stored tier
      }
    }

    const rpcOpts = { timeoutMs: 10_000 };
    const [usageRes, subRes] = await Promise.all([
      fetchGoogleUsageInfo(token, rpcOpts),
      fetchSub ? fetchSub(token, rpcOpts).catch(() => null) : Promise.resolve(null),
    ]);
    const decoded = decodeUsageInfo(usageRes.payload);
    let tier = storedTier;
    if (decodeSub && subRes?.payload) {
      try {
        const sub = decodeSub(subRes.payload);
        if (typeof sub?.tier === "string" && sub.tier && sub.tier !== "unknown") {
          tier = sub.tier;
        }
      } catch {
        // ignore subscription decode error
      }
    }
    return {
      ok: true,
      tier,
      usageRows: Array.isArray(decoded?.usageRows) ? decoded.usageRows : [],
    };
  } catch (err) {
    return { ok: false, error: String(err?.code || err?.message || err || "quota_fetch_failed") };
  }
}

/**
 * Check provider auth readiness (never emits secret values) and enumerate available chat models.
 */
export async function discoverModelsAndAuth() {
  const credentials = new AuthJsonCredentialStore();
  const models = buildModels(credentials);
  const optionalProviders = await loadOptionalProviders(models);
  const providers = ["anthropic", "google", "github-copilot", "openai", "openrouter", "opencode", ...optionalProviders];
  const authStatus = {};
  const availableModels = [];

  for (const provId of providers) {
    let ready = false;
    let authType = "none";
    let source = "";
    let tier = "";
    try {
      const check = await models.checkAuth(provId);
      if (check) {
        ready = true;
        authType = String(check.type || "configured");
        source = String(check.source || "");
      }
    } catch {
      ready = false;
    }
    if (ready && provId === "gemini-app") {
      try {
        const cred = await credentials.read(provId);
        if (typeof cred?.subscriptionTier === "string" && cred.subscriptionTier.trim()) {
          tier = cred.subscriptionTier.trim();
        }
      } catch {
        // ignore tier lookup failure
      }
    }
    authStatus[provId] = {
      ready,
      authType,
      ...(source ? { source } : {}),
      ...(tier ? { tier } : {}),
    };
    if (!ready) continue;
    try {
      const list = await models.getAvailable(provId);
      for (const m of list) {
        if (!m || (m.type && m.type !== "chat")) continue;
        const baseId = `${provId}/${m.id}`;
        const friendly = String(m.name || m.id);
        const contextWindow = Number(m.contextWindow || 0);
        availableModels.push({
          id: baseId,
          provider: provId,
          modelId: m.id,
          label: `${friendly} · ${provId}`,
          short_label: friendly,
          reasoning: Boolean(m.reasoning),
          contextWindow,
        });
        if (!m.reasoning) continue;
        let supported = [];
        try {
          supported = getSupportedThinkingLevels(m) || [];
        } catch {
          supported = [];
        }
        for (const level of EFFORT_VARIANT_LEVELS) {
          if (!supported.includes(level)) continue;
          const effortLabel = EFFORT_LABELS[level] || level;
          availableModels.push({
            id: `${baseId}-${level}`,
            provider: provId,
            modelId: m.id,
            label: `${friendly} (${effortLabel}) · ${provId}`,
            short_label: `${friendly} (${effortLabel})`,
            reasoning: true,
            effort: level,
            contextWindow,
          });
        }
      }
    } catch {
      // skip provider catalog error
    }
  }

  return { authStatus, models: availableModels };
}

export async function discoverModelsAndAuthClean() {
  try {
    return await discoverModelsAndAuth();
  } finally {
    await shutdownOptionalProviders();
  }
}
