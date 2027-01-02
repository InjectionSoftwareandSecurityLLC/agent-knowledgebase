#!/usr/bin/env node
// KB Harness Pi Durable runtime bridge (`--list-models`, `--rpc`, `--run-task`).
// Runs `@earendil-works/pi-durable` over SQLite (`openNodeSqliteStorage`) with KB guards,
// multi-phase durable KB jobs, optional extra extensions (e.g. private Software Factory jobs),
// live streaming (`delta`, `thinking`, `tool`, `task_graph`, `jobs`, `usage`), and mid-turn steering.
// A turn whose jobs all wait for a person ends `parked`: the process exits, the work stays in the database, and a later
// run gets the person's answer with `{type: "resume", answer}` and carries on.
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

import { buildModelsAsync, discoverModelsAndAuthClean, probeGeminiAppQuota, shutdownOptionalProviders } from "./auth.mjs";
import { collectToolArgs } from "./tool-args.mjs";
import { createKbGuardsExtension } from "./kb-guards.mjs";
import { createKbDurableJobsExtension, kbJobSignals } from "./kb-jobs.mjs";

const ctx = BACKGROUND_CONTEXT;
const JOB_KIND = /^(kb|factory)\./;
const jobSignals = new Map(Object.entries(kbJobSignals));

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
        const ext = await factory({ workspacePath, sdk, registerJobSignal: (s) => jobSignals.set(s.token.name, s) });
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
  const models = await buildModelsAsync(undefined, { workspacePath });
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
  // Not resumed here: left work starts with the first command (submit, wait and abort all start it), when the watches are up.
  return { harness, registry, models };
}

/** The live durable jobs, as the harness shows them; `ask` is what one waits for a person to answer. */
async function liveJobs(harness) {
  const { tasks } = await harness.inspect(ctx);
  const jobs = [];
  for (const { record: rec } of tasks) {
    if (!JOB_KIND.test(rec.kind) || rec.abortRequested) continue;
    const ask = rec.state.status === "sleeping" && rec.state.signals?.length ? rec.state.checkpoint?.ask : null;
    jobs.push({ id: rec.id, kind: rec.kind, status: rec.state.status, ask: ask || null });
  }
  return jobs;
}

/** Deliver a person's answer to the job that asked, only for the question they were shown. */
async function answerJob(harness, { taskId, key, approved, note, by }) {
  const rec = await harness.getTask(Number(taskId), ctx);
  const ask = rec?.state?.checkpoint?.ask;
  if (rec?.state?.status !== "sleeping" || !ask || ask.key !== key) throw new Error("This job isn't waiting for that answer any more.");
  const sig = jobSignals.get(ask.signal);
  if (!sig) throw new Error(`Nothing here can deliver ${ask.signal}.`);
  const value = sig.encode({ approved: Boolean(approved), note: String(note || ""), by: String(by || "user") }, ask);
  const result = await harness.signal(rec.id, sig.token, ask.key, value, ctx);
  if (result !== "delivered") throw new Error(`The answer wasn't taken (${result}).`);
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
    await shutdownOptionalProviders();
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
  const toolArgs = new Map();

  const viewWatch = await root.watch(ctx, { min: 25, max: 50 });
  viewWatch.start(async (call) => {
    if (call.kind !== "value") return;
    const view = call.value;
    const live = view.docs?.["pi.live"];
    const usage = view.docs?.["pi.usage"];
    collectToolArgs(view.entries, toolArgs);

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
      const args = toolArgs.get(slot.callId);
      const key = `${slot.callId}:${slot.status}:${(slot.output || "").length}:${Boolean(args)}`;
      if (lastToolStates.get(slot.callId) === key) continue;
      lastToolStates.set(slot.callId, key);
      emit({
        type: "tool",
        callId: slot.callId,
        name: slot.name,
        args: args || {},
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
          args: toolArgs.get(callId) || {},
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

  let closed = false;
  let following = false; // a submission is being waited for
  let leaving = false; // the turn ended with its jobs still live: their work stays, nothing more is said
  let lastJobsJson = "[]";
  let parkTimer = null;

  async function reportJobs() {
    if (leaving || closed) return;
    const jobs = await liveJobs(harness);
    const j = JSON.stringify(jobs);
    if (j !== lastJobsJson) {
      lastJobsJson = j;
      emit({ type: "jobs", jobs });
    }
    clearTimeout(parkTimer);
    if (jobs.some((x) => x.ask)) parkTimer = setTimeout(() => void parkIfOnlyWaiting().catch(() => {}), 200);
  }

  /** End the turn once nothing can go on without a person: no task runs, and none wakes up by itself. */
  async function parkIfOnlyWaiting() {
    const idle = () => { const w = harness.wake(); return !w.active && w.at === undefined; };
    if (leaving || closed || !following || !idle()) return;
    const jobs = await liveJobs(harness);
    if (leaving || closed || !idle() || !jobs.some((x) => x.ask)) return;
    leaving = true;
    emit({ type: "parked", jobs });
    emit({ type: "done", status: "parked", exit_code: 0 });
  }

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
      await reportJobs();
    }
  });

  emit({ type: "ready", conversationId: root.id, dbPath });

  const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
  let cmdChain = Promise.resolve();
  let aborting = false;
  let shuttingDown = null;

  function shutdown(abort = false) {
    shuttingDown ??= (async () => {
      closed = true;
      clearTimeout(parkTimer);
      try {
        if (abort) await root.abort(ctx);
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
      try {
        await shutdownOptionalProviders();
      } catch {}
      chmodPrivateSqlite(dbPath);
    })();
    return shuttingDown;
  }

  // Killed without being told to stop (the machine shuts down): live jobs stay in the database and go on later.
  const onSignal = async (code) => {
    const keep = leaving || (!aborting && (await liveJobs(harness).catch(() => [])).length > 0);
    await shutdown(!keep).finally(() => process.exit(code));
  };
  const onSigTerm = () => void onSignal(143);
  const onSigInt = () => void onSignal(130);
  process.once("SIGTERM", onSigTerm);
  process.once("SIGINT", onSigInt);

  /** Wait for a submission and report how it ended. */
  function follow(sub) {
    following = true;
    sub.wait(ctx).then(async (settled) => {
      if (leaving) return;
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
    }).catch((err) => {
      if (leaving) return;
      emit({ type: "error", text: String(err?.message || err) });
      emit({ type: "done", status: "error", exit_code: 1 });
    }).finally(() => { following = false; });
    void reportJobs().catch(() => {}); // a resumed run may be waiting already, with no change to come
  }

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
        // The user went on without answering: what waited for them ends first, or this message would wait behind it.
        if (cmd.dropJobs) await root.abort(ctx);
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
        follow(sub);
      } else if (cmd.type === "steer") {
        await root.submit({
          type: "input",
          content: String(cmd.content || ""),
          whenBusy: "steer",
        }, ctx);
        emit({ type: "steered" });
      } else if (cmd.type === "answer") {
        await answerJob(harness, cmd);
        emit({ type: "answered", taskId: cmd.taskId });
      } else if (cmd.type === "cancel_job") {
        await harness.abortTask(Number(cmd.taskId), ctx);
      } else if (cmd.type === "resume") {
        // Carry on the run an earlier process left, first with the person's answer when there is one.
        const { submissions } = await harness.inspect(ctx);
        const open = submissions.filter((x) => x.type === "input").at(-1);
        const sub = open && await harness.submission(open.id, ctx);
        if (!sub) throw new Error("Nothing is waiting to go on in this chat.");
        if (cmd.answer) await answerJob(harness, cmd.answer);
        if (cmd.cancelJob) await harness.abortTask(Number(cmd.cancelJob), ctx);
        follow(sub);
      } else if (cmd.type === "detach") {
        // The harness restarts: keep durable jobs for the next start; a turn without any is stopped as usual.
        if ((await liveJobs(harness)).length) {
          leaving = true;
          emit({ type: "done", status: "detached", exit_code: 0 });
          rl.close();
        } else {
          aborting = true;
          await root.abort(ctx);
          emit({ type: "aborted" });
        }
      } else if (cmd.type === "abort") {
        aborting = true;
        await root.abort(ctx);
        emit({ type: "aborted" });
      } else if (cmd.type === "close") {
        rl.close();
      }
    } catch (err) {
      emit({ type: "error", text: String(err?.message || err) });
      if (cmd.type === "resume") emit({ type: "done", status: "error", exit_code: 1 });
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
  const info = await discoverModelsAndAuthClean();
  process.stdout.write(JSON.stringify(info) + "\n");
} else if (args["gemini-app-quota"]) {
  const quota = await probeGeminiAppQuota();
  process.stdout.write(JSON.stringify(quota) + "\n");
} else if (args["run-task"]) {
  await runTaskCli(args);
} else if (args.rpc) {
  await runRpc(args);
} else {
  process.stderr.write("Usage: runner.mjs --list-models | --gemini-app-quota | --rpc [--db PATH] [--cwd DIR] [--mode auto|edit|plan] | --run-task NAME [--input JSON]\n");
  process.exit(2);
}
