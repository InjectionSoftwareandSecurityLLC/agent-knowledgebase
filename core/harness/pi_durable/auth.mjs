// Credential store & multi-provider pi-ai registry for the KB Harness Pi Durable runtime.
// Wires built-in providers (anthropic, google, github-copilot, openai, openrouter) to
// ~/.pi/agent/auth.json (writing back OAuth refreshes atomically at mode 0600) and
// environment variables (ANTHROPIC_OAUTH_TOKEN, ANTHROPIC_API_KEY, GEMINI_API_KEY, OPENAI_API_KEY, etc.).
import { chmodSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

import { createModels } from "@earendil-works/pi-ai/models";
import { anthropicProvider } from "@earendil-works/pi-ai/providers/anthropic";
import { githubCopilotProvider } from "@earendil-works/pi-ai/providers/github-copilot";
import { googleProvider } from "@earendil-works/pi-ai/providers/google";
import { openaiProvider } from "@earendil-works/pi-ai/providers/openai";
import { openrouterProvider } from "@earendil-works/pi-ai/providers/openrouter";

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

/**
 * Persistent CredentialStore backed by ~/.pi/agent/auth.json (same format as the Pi CLI).
 * Serializes writes per provider so concurrent OAuth refreshes never clobber each other.
 */
export class AuthJsonCredentialStore {
  constructor(filePath = authJsonPath()) {
    this.filePath = filePath;
    this.chains = new Map();
  }

  #enqueue(providerId, task) {
    const prev = this.chains.get(providerId) || Promise.resolve();
    const next = prev.catch(() => {}).then(task);
    this.chains.set(providerId, next);
    return next;
  }

  async read(providerId) {
    const data = readJsonSafe(this.filePath);
    const cred = data[providerId];
    return cred && typeof cred === "object" ? cred : undefined;
  }

  async list() {
    const data = readJsonSafe(this.filePath);
    return Object.entries(data)
      .filter(([, v]) => v && typeof v === "object" && (v.type === "api_key" || v.type === "oauth"))
      .map(([providerId, v]) => ({ providerId, type: v.type }));
  }

  async modify(providerId, fn) {
    return this.#enqueue(providerId, async () => {
      const data = readJsonSafe(this.filePath);
      const current = data[providerId] && typeof data[providerId] === "object" ? data[providerId] : undefined;
      const updated = await fn(current);
      if (updated === undefined) {
        delete data[providerId];
      } else {
        data[providerId] = updated;
      }
      writePrivateJson(this.filePath, data);
      return updated;
    });
  }

  async delete(providerId) {
    await this.modify(providerId, async () => undefined);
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
  return models;
}

/**
 * Check provider auth readiness (never emits secret values) and enumerate available chat models.
 */
export async function discoverModelsAndAuth() {
  const credentials = new AuthJsonCredentialStore();
  const models = buildModels(credentials);
  const providers = ["anthropic", "google", "github-copilot", "openai", "openrouter"];
  const authStatus = {};
  const availableModels = [];

  for (const provId of providers) {
    let ready = false;
    let authType = "none";
    let source = "";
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
    authStatus[provId] = { ready, authType, ...(source ? { source } : {}) };
    if (!ready) continue;
    try {
      const list = await models.getAvailable(provId);
      for (const m of list) {
        if (!m || (m.type && m.type !== "chat")) continue;
        availableModels.push({
          id: `${provId}/${m.id}`,
          provider: provId,
          modelId: m.id,
          label: `${provId}/${m.id}`,
          reasoning: Boolean(m.reasoning),
          contextWindow: Number(m.contextWindow || 0),
        });
      }
    } catch {
      // skip provider catalog error
    }
  }

  return { authStatus, models: availableModels };
}
