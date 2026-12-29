#!/usr/bin/env node
// KB Harness Pi Durable runtime bridge (`--list-models`, `--rpc`, `--run-task`).
// Runs `@earendil-works/pi-durable` over SQLite (`openNodeSqliteStorage`) with KB guards,
// multi-phase durable KB jobs, optional extra extensions (e.g. private Software Factory jobs),
// live streaming (`delta`, `thinking`, `tool`, `task_graph`, `usage`), and mid-turn steering.
import { chmodSync, existsSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";

import { BACKGROUND_CONTEXT } from "@earendil-works/chord/context";
import {
  AssistantEntry,
  createRegistry,
  defineExtension,
  defineSignal,
  defineTask,
  defineTool,
  Harness,
  hook,
  ToolResultEntry,
  ToolTask,
} from "@earendil-works/pi-durable";
import * as piSchema from "@earendil-works/pi-schema";
import { NodeExecutionEnv } from "@earendil-works/pi-durable/env/node";
import { openNodeSqliteStorage } from "@earendil-works/pi-durable/storage/sqlite/node";
import { createCodingTools, createReadTool } from "@earendil-works/pi-durable/tools";

import { buildModels, discoverModelsAndAuth } from "./auth.mjs";
import { createKbGuardsExtension } from "./kb-guards.mjs";
import { createKbDurableJobsExtension, KbWorkflowSignal } from "./kb-jobs.mjs";

const ctx = BACKGROUND_CONTEXT;

function emit(obj) {
  process.stdout.write(JSON.stringify(obj) + "\n");
}

function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const tok = argv[i];
    if (tok.startsWith("--")) {
      const key = tok.slice(2);
      const next = argv[i + 1];
      if (next !== undefined && !next.startsWith("--")) {
        out[key] = next;
        i++;
      } else {
        out[key] = true;
      }
    } else {
      out._.push(tok);
    }
  }
  return out;
}

async function loadExtraExtensions(workspacePath) {
  const raw = (process.env.KB_PI_DURABLE_EXTRA_EXTENSIONS || "").trim();
  if (!raw) return [];
  const sdk = { defineExtension, defineSignal, defineTask, defineTool, hook, ToolTask, schema: piSchema };
  const exts = [];
  for (const item of raw.split(",").map((s) => s.trim()).filter(Boolean)) {
    const abs = resolve(item);
    if (!existsSync(abs)) continue;
    try {
      const mod = await import(pathToFileURL(abs).href);
      const factory = mod.createExtension || mod.default;
      if (typeof factory === "function") {
        const ext = await factory({ workspacePath, sdk });
        if (ext) exts.push(ext);
      }
    } catch (err) {
      process.stderr.write(`pi-durable: failed loading extra extension ${abs}: ${err?.message || err}\n`);
    }
  }
  return exts;
}

function parseModelRef(spec) {
  const raw = String(spec || "").trim();
  if (!raw) return null;
  let thinking;
  let base = raw;
  const colonIdx = raw.lastIndexOf(":");
  if (colonIdx > 0) {
    const maybe = raw.slice(colonIdx + 1).toLowerCase();
    if (["off", "minimal", "low", "medium", "high", "xhigh", "max"].includes(maybe)) {
      thinking = maybe;
      base = raw.slice(0, colonIdx);
    }
  }
  if (base.includes("/")) {
    const idx = base.indexOf("/");
    return { provider: base.slice(0, idx), modelId: base.slice(idx + 1), thinking };
  }
  return { provider: "anthropic", modelId: base, thinking };
}

function extractTextFromMessage(msg) {
  const content = msg?.content;
  if (!Array.isArray(content)) return { text: "", thinking: "" };
  let text = "";
  let thinking = "";
  for (const block of content) {
    if (!block || typeof block !== "object") continue;
    if (block.type === "text" && typeof block.text === "string") text += block.text;
    else if (block.type === "thinking" && typeof block.thinking === "string") thinking += block.thinking;
  }
  return { text, thinking };
}

function sumUsageDoc(usageDoc) {
  const totals = { input_tokens: 0, output_tokens: 0, cached_tokens: 0, total_tokens: 0, requests: 0 };
  const models = usageDoc?.models;
  if (!models || typeof models !== "object") return totals;
  for (const u of Object.values(models)) {
    if (!u || typeof u !== "object") continue;
    const inp = Number(u.input || u.inputTokens || 0);
    const outp = Number(u.output || u.outputTokens || 0);
    const cached = Number(u.cacheRead || 0);
    totals.input_tokens += inp;
    totals.output_tokens += outp;
    totals.cached_tokens += cached;
    totals.total_tokens += Number(u.totalTokens || 0) || (inp + outp + cached);
    totals.requests += 1;
  }
  return totals;
}

function chmodPrivateSqlite(dbPath) {
  if (!dbPath || dbPath === ":memory:") return;
  for (const p of [dbPath, `${dbPath}-wal`, `${dbPath}-shm`]) {
    if (existsSync(p)) {
      try {
        chmodSync(p, 0o600);
      } catch {
        // ignore on filesystems without POSIX chmod
      }
    }
  }
}

async function openDurableHarness({ dbPath, workspacePath, mode }) {
  if (dbPath && dbPath !== ":memory:") {
    mkdirSync(dirname(dbPath), { recursive: true, mode: 0o700 });
  }
  const storage = await openNodeSqliteStorage(dbPath || ":memory:", { prefix: "pi_" });
  chmodPrivateSqlite(dbPath);
  const models = buildModels();
  const registry = createRegistry();

  if (mode === "plan") {
    const readOnly = { name: "coding-read-only", tools: [createReadTool()] };
    registry.install(readOnly);
  } else {
    registry.install(createCodingTools());
  }
  registry.install(createKbGuardsExtension({ workspacePath }));
  registry.install(createKbDurableJobsExtension());
  for (const ext of await loadExtraExtensions(workspacePath)) {
    registry.install(ext);
  }

  const env = new NodeExecutionEnv({ cwd: workspacePath || process.cwd(), shellEnv: process.env });
  const harness = await Harness.open(storage, {
    models,
    registry,
    env: () => env,
  }, ctx);
  chmodPrivateSqlite(dbPath);
  harness.resume();
  return { harness, registry, models };
}

async function runTaskCli(args) {
  const taskName = String(args["run-task"] || "").trim();
  const dbPath = String(args.db || ":memory:");
  const workspacePath = resolve(String(args.cwd || process.cwd()));
  const input = args.input ? JSON.parse(String(args.input)) : {};
  const { harness, registry } = await openDurableHarness({ dbPath, workspacePath, mode: "auto" });
  try {
    const snap = registry.snapshot();
    const taskDef = snap.tasks().find((t) => t.definition.name === taskName);
    if (!taskDef) {
      emit({ ok: false, error: `Unknown durable task: ${taskName}`, registered: snap.tasks().map((t) => t.definition.name) });
      process.exitCode = 1;
      return;
    }
    const root = await harness.root(ctx);
    const taskId = await root.commit(
      (tx) => tx.createTask(taskDef, input, { conversationId: root.id, ownership: { kind: "conversation" } }),
      ctx,
    );
    const outcome = await harness.waitForTask(taskId, ctx);
    const finalStatus = outcome?.state?.outcome?.status || outcome?.status || "unknown";
    const result = outcome?.state?.outcome?.result;
    const ok = finalStatus === "completed" && !(result && typeof result === "object" && result.ok === false);
    emit({ ok, taskId, status: finalStatus, result, outcome });
    if (!ok) process.exitCode = 1;
  } finally {
    await harness.close(ctx);
  }
}

async function runRpc(args) {
  const dbPath = String(args.db || ":memory:");
  const workspacePath = resolve(String(args.cwd || process.cwd()));
  const mode = String(args.mode || "auto");
  const { harness } = await openDurableHarness({ dbPath, workspacePath, mode });

  let root = await harness.root(ctx);
  let lastText = "";
  let lastThinking = "";
  let lastGenKey = "";
  let emittedAnyText = false;
  let needParagraphSep = false;
  let lastUsageJson = "";
  let initialViewSeeded = false;
  let resolveInitialView;
  const initialViewReady = new Promise((res) => {
    resolveInitialView = res;
  });
  const seenToolResults = new Set();
  const lastToolStates = new Map();

  const viewWatch = await root.watch(ctx, { min: 25, max: 50 });
  viewWatch.start(async (call) => {
    if (call.kind !== "value") return;
    const view = call.value;
    const live = view.docs?.["pi.live"];
    const usage = view.docs?.["pi.usage"];

    if (!initialViewSeeded) {
      initialViewSeeded = true;
      for (const entry of view.entries || []) {
        if (entry.kind === ToolResultEntry.kind) seenToolResults.add(entry.id);
      }
      if (usage) {
        lastUsageJson = JSON.stringify(sumUsageDoc(usage));
      }
      resolveInitialView();
      return;
    }

    if (usage) {
      const u = sumUsageDoc(usage);
      const serialized = JSON.stringify(u);
      if (serialized !== lastUsageJson && u.total_tokens > 0) {
        lastUsageJson = serialized;
        emit({ type: "usage", data: u });
      }
    }

    const gen = live?.generation;
    if (gen?.message) {
      const genKey = `${live?.run?.taskId ?? ""}:${live?.run?.turns ?? 0}:${gen.attempt ?? 0}`;
      if (genKey !== lastGenKey) {
        lastGenKey = genKey;
        lastText = "";
        lastThinking = "";
        needParagraphSep = emittedAnyText;
      }
      const { text, thinking } = extractTextFromMessage(gen.message);
      if (thinking && thinking !== lastThinking) {
        const tChunk = thinking.startsWith(lastThinking) ? thinking.slice(lastThinking.length) : thinking;
        if (tChunk) emit({ type: "thinking", text: tChunk });
        lastThinking = thinking;
      }
      if (text && text !== lastText) {
        let delta = "";
        if (text.startsWith(lastText)) {
          delta = text.slice(lastText.length);
        } else {
          needParagraphSep = emittedAnyText;
          delta = text;
        }
        if (delta) {
          emit({ type: "delta", text: (needParagraphSep ? "\n\n" : "") + delta });
          needParagraphSep = false;
          emittedAnyText = true;
        }
        lastText = text;
      }
    }

    const slots = Array.isArray(live?.tools) ? live.tools : [];
    for (const slot of slots) {
      const key = `${slot.callId}:${slot.status}:${(slot.output || "").length}`;
      if (lastToolStates.get(slot.callId) === key) continue;
      lastToolStates.set(slot.callId, key);
      emit({
        type: "tool",
        callId: slot.callId,
        name: slot.name,
        status: slot.status,
        output: slot.output || "",
        details: slot.details || null,
      });
    }

    for (const entry of view.entries || []) {
      if (entry.kind === ToolResultEntry.kind && !seenToolResults.has(entry.id)) {
        seenToolResults.add(entry.id);
        const tr = (Array.isArray(entry.model) && entry.model[0]) || entry.data;
        const callId = tr?.toolCallId || entry.id;
        const out = extractTextFromMessage({ content: tr?.content }).text;
        emit({
          type: "tool_result",
          callId,
          name: tr?.toolName || "tool",
          isError: Boolean(tr?.isError),
          output: out,
        });
      }
    }
  });

  await Promise.race([
    initialViewReady,
    new Promise((res) => setTimeout(() => {
      initialViewSeeded = true;
      res();
    }, 1000)),
  ]);

  const graphWatch = await harness.watchTaskGraph(ctx);
  let lastGraphJson = "";
  graphWatch.start(async (call) => {
    if (call.kind !== "value") return;
    const summary = Object.values(call.value.tasks || {}).map((t) => ({
      id: t.id,
      kind: t.kind,
      status: t.state?.status || "unknown",
    }));
    const j = JSON.stringify(summary);
    if (j !== lastGraphJson) {
      lastGraphJson = j;
      emit({ type: "task_graph", tasks: summary });
    }
  });

  emit({ type: "ready", conversationId: root.id, dbPath });

  const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
  let activeSubmission = null;
  let cmdChain = Promise.resolve();
  let closed = false;

  async function shutdown(fromSignal = false) {
    if (closed) return;
    closed = true;
    try {
      if (fromSignal) await root.abort(ctx);
    } catch {}
    try {
      rl.close();
    } catch {}
    try {
      await viewWatch.stop();
    } catch {}
    try {
      await graphWatch.stop();
    } catch {}
    try {
      await harness.close(ctx);
    } catch {}
    chmodPrivateSqlite(dbPath);
  }

  const onSigTerm = () => {
    void shutdown(true).finally(() => process.exit(143));
  };
  const onSigInt = () => {
    void shutdown(true).finally(() => process.exit(130));
  };
  process.once("SIGTERM", onSigTerm);
  process.once("SIGINT", onSigInt);

  async function handleCommand(rawLine) {
    const line = rawLine.trim();
    if (!line || closed) return;
    let cmd;
    try {
      cmd = JSON.parse(line);
    } catch {
      emit({ type: "error", text: "Invalid JSON command on stdin" });
      return;
    }

    try {
      if (cmd.type === "prompt") {
        const modelRef = parseModelRef(cmd.model);
        const agentChange = {};
        if (modelRef) {
          agentChange.model = { provider: modelRef.provider, modelId: modelRef.modelId };
          if (modelRef.thinking) agentChange.thinkingLevel = modelRef.thinking;
        }
        if (cmd.thinking) agentChange.thinkingLevel = cmd.thinking;
        if (typeof cmd.systemPrompt === "string" && cmd.systemPrompt.trim()) {
          agentChange.instructions = cmd.systemPrompt;
        }
        if (Object.keys(agentChange).length > 0) {
          await root.configure(agentChange, ctx);
        }
        lastText = "";
        lastThinking = "";
        lastGenKey = "";
        emittedAnyText = false;
        needParagraphSep = false;

        const sub = await root.submit({
          type: "input",
          content: String(cmd.content || ""),
          ...(cmd.requestId ? { requestId: String(cmd.requestId) } : {}),
          whenBusy: "followUp",
        }, ctx);
        activeSubmission = sub;
        sub.wait(ctx).then(async (settled) => {
          if (settled.status === "done" && settled.type === "input") {
            const ans = await root.commit((tx) => tx.entry(AssistantEntry, settled.answer), ctx);
            const finalParts = extractTextFromMessage(ans?.model?.[0]);
            if (finalParts.text) {
              if (finalParts.text.startsWith(lastText)) {
                const rem = finalParts.text.slice(lastText.length);
                if (rem) {
                  emit({ type: "delta", text: (needParagraphSep ? "\n\n" : "") + rem });
                  needParagraphSep = false;
                  emittedAnyText = true;
                }
              } else {
                emit({ type: "delta", text: (emittedAnyText ? "\n\n" : "") + finalParts.text });
                needParagraphSep = false;
                emittedAnyText = true;
              }
              lastText = finalParts.text;
            }
            emit({ type: "done", status: "done", exit_code: 0 });
          } else {
            const reason = settled.reason || settled.status || "unanswered";
            const detail = settled.detail || "";
            if (reason !== "aborted") {
              emit({ type: "error", text: detail ? `${reason}: ${detail}` : String(reason) });
            }
            emit({ type: "done", status: String(reason), exit_code: reason === "aborted" ? 130 : 1 });
          }
          if (activeSubmission === sub) activeSubmission = null;
        }).catch((err) => {
          emit({ type: "error", text: String(err?.message || err) });
          emit({ type: "done", status: "error", exit_code: 1 });
        });
      } else if (cmd.type === "steer") {
        await root.submit({
          type: "input",
          content: String(cmd.content || ""),
          whenBusy: "steer",
        }, ctx);
        emit({ type: "steered" });
      } else if (cmd.type === "signal") {
        const res = await harness.commit(
          (tx) => tx.signal(
            Number(cmd.taskId),
            KbWorkflowSignal,
            String(cmd.key || "approval"),
            { value: String(cmd.value ?? ""), by: String(cmd.by || "user") },
          ),
          ctx,
        );
        emit({ type: "signaled", taskId: cmd.taskId, key: cmd.key, result: res });
      } else if (cmd.type === "abort") {
        await root.abort(ctx);
        emit({ type: "aborted" });
      } else if (cmd.type === "close") {
        rl.close();
      }
    } catch (err) {
      emit({ type: "error", text: String(err?.message || err) });
    }
  }

  rl.on("line", (rawLine) => {
    cmdChain = cmdChain.then(() => handleCommand(rawLine)).catch((err) => {
      emit({ type: "error", text: String(err?.message || err) });
    });
  });

  await new Promise((resolveDone) => rl.once("close", resolveDone));
  await cmdChain;
  process.removeListener("SIGTERM", onSigTerm);
  process.removeListener("SIGINT", onSigInt);
  await shutdown(false);
}

const args = parseArgs(process.argv.slice(2));
if (args["list-models"]) {
  const info = await discoverModelsAndAuth();
  process.stdout.write(JSON.stringify(info) + "\n");
} else if (args["run-task"]) {
  await runTaskCli(args);
} else if (args.rpc) {
  await runRpc(args);
} else {
  process.stderr.write("Usage: runner.mjs --list-models | --rpc [--db PATH] [--cwd DIR] [--mode auto|edit|plan] | --run-task NAME [--input JSON]\n");
  process.exit(2);
}
