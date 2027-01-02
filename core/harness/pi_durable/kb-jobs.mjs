// Native Pi Durable KB extension: replay-safe KB query tools + multi-phase crash-proof durable jobs
// (`kb.gate`, `kb.workflow` with human-in-the-loop signals, `kb.delegate`, `kb.colab`).
// Public & OSS-exportable via `share.py --oss`.
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { existsSync } from "node:fs";
import { join } from "node:path";

import {
  defineExtension,
  defineSignal,
  defineTask,
  defineTool,
} from "@earendil-works/pi-durable";
import { arr, bool, lit, num, obj, opt, str, union } from "@earendil-works/pi-schema";

import { kbPython, kbRoot } from "./kb-guards.mjs";

export function safeTaskKey(prefix, callId) {
  const clean = String(callId || "call").replace(/[^A-Za-z0-9._-]/g, "_").slice(0, 96) || "call";
  return `${prefix}-${clean}`;
}

function rejectLeadingDash(values, label) {
  for (const v of values) {
    if (typeof v === "string" && v.startsWith("-")) {
      throw new Error(`Invalid ${label}: value may not start with '-' (${v})`);
    }
  }
}

// One id per process: a job that finds another one in its checkpoint was cut off by a restart.
const INSTANCE = randomUUID();

/**
 * Run a command without blocking the event loop, so Stop, steering and approvals still get through while it works.
 * Rejects when `signal` aborts (Stop, or the harness closing), after ending the command.
 */
export function runCommand(cmd, args, { cwd, timeoutMs = 240000, signal } = {}) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(signal.reason ?? new Error("aborted"));
    const child = spawn(cmd, args, { cwd, stdio: ["ignore", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    let timedOut = false;
    let killTimer;
    child.stdout.setEncoding("utf8").on("data", (d) => { stdout += d; });
    child.stderr.setEncoding("utf8").on("data", (d) => { stderr += d; });
    const stop = () => {
      child.kill("SIGTERM");
      killTimer = setTimeout(() => child.kill("SIGKILL"), 1500);
    };
    const timer = setTimeout(() => { timedOut = true; stop(); }, timeoutMs);
    signal?.addEventListener("abort", stop, { once: true });
    const done = (code, error) => {
      clearTimeout(timer);
      clearTimeout(killTimer);
      signal?.removeEventListener("abort", stop);
      if (signal?.aborted) return reject(signal.reason ?? new Error("aborted"));
      if (error) stderr += String(error.message || error);
      if (timedOut) stderr += `\nstopped after ${Math.round(timeoutMs / 1000)} s`;
      // No exit code means it was killed or never started: never a success.
      resolve({ exitCode: timedOut ? 124 : code ?? 1, stdout: stdout.trim(), stderr: stderr.trim() });
    };
    child.on("error", (err) => done(127, err));
    child.on("close", (code) => done(code));
  });
}

async function runKbCli(args, { positional = [], timeoutMs = 240000, signal } = {}) {
  const root = kbRoot();
  const cli = process.env.KB_CLI_SCRIPT || join(root, "core", "harness", "kb_cli.py");
  const fullArgs = ["-I", cli, "--kb-root", root, ...args, "--json"];
  if (positional.length > 0) {
    fullArgs.push("--", ...positional.map((v) => String(v)));
  }
  const r = await runCommand(kbPython(root), fullArgs, { cwd: root, timeoutMs, signal });
  const text = r.stdout || r.stderr || `kb-tool exited with status ${r.exitCode}`;
  let parsed = null;
  try {
    parsed = JSON.parse(text);
  } catch {
    parsed = null;
  }
  return { exitCode: r.exitCode, text, parsed };
}

async function runPythonScript(relPath, args, { timeoutMs = 180000, signal } = {}) {
  const root = kbRoot();
  const full = join(root, relPath);
  if (!existsSync(full)) {
    return { exitCode: 0, text: `skipped: ${relPath} not present`, skipped: true };
  }
  const r = await runCommand(kbPython(root), ["-I", full, ...args], { cwd: root, timeoutMs, signal });
  const out = [r.stdout, r.stderr].filter(Boolean).join("\n");
  return { exitCode: r.exitCode, text: out || `exit ${r.exitCode}`, skipped: false };
}

export function textResult(text, isError = false, details = {}) {
  return {
    output: [{ type: "text", text: String(text) }],
    isError: Boolean(isError),
    details,
  };
}

// ---- Signals ----

export const KbWorkflowSignal = defineSignal({
  name: "kb.workflow.signal",
  version: 1,
  schema: obj({
    value: str(),
    by: opt(str()),
    approved: opt(bool()),
    note: opt(str()),
  }),
});

/**
 * How a person's answer reaches a waiting job, by signal name: its token, and the signal's value made from the answer
 * (`{ approved, note, by }`) and the `ask` in the job's checkpoint. Private extensions add theirs with
 * `registerJobSignal`. A job that waits for a person sleeps on one such signal, without a deadline, with
 * `ask: { signal, key, title, detail }` in its checkpoint: that is what the harness shows and answers.
 */
export const kbJobSignals = {
  [KbWorkflowSignal.name]: {
    token: KbWorkflowSignal,
    encode: ({ approved, note, by }) => ({ value: approved ? "approved" : "declined", approved, note: note || "", by: by || "user" }),
  },
};

// ---- Multi-phase durable tasks ----

/**
 * Crash-proof 4-stage KB gate job (`code_check` -> `merge_gate` -> `cite_review` -> `integrity`).
 * Each stage commits its result before advancing so restarts never repeat passed stages.
 */
export const KbGateTask = defineTask({
  name: "kb.gate",
  version: 1,
  initial: () => ({ phase: "code_check", stages: {} }),
  phases: {
    code_check: async (task, runtime, context) => {
      const paths = task.input.paths || [];
      try {
        rejectLeadingDash(paths, "path");
      } catch (err) {
        await runtime.commit(() => ({
          status: "terminal",
          outcome: { status: "completed", result: { ok: false, failedStage: "code_check", error: err.message } },
        }), context);
        return;
      }
      const res = paths.length
        ? await runPythonScript("core/skills/write_wiki/code_check.py", paths, { signal: runtime.signal })
        : { exitCode: 0, text: "no paths given; code_check skipped", skipped: true };
      const stages = { ...task.state.checkpoint.stages, code_check: { ok: res.exitCode === 0, output: res.text.slice(-2000) } };
      if (res.exitCode !== 0) {
        await runtime.commit(() => ({
          status: "terminal",
          outcome: { status: "completed", result: { ok: false, failedStage: "code_check", stages } },
        }), context);
        return;
      }
      await runtime.commit(() => ({ status: "running", checkpoint: { phase: "merge_gate", stages } }), context);
    },
    merge_gate: async (task, runtime, context) => {
      const paths = task.input.paths || [];
      const res = paths.length
        ? await runPythonScript("core/skills/delegate/merge_gate.py", paths, { signal: runtime.signal })
        : { exitCode: 0, text: "no paths given; merge_gate skipped", skipped: true };
      const stages = { ...task.state.checkpoint.stages, merge_gate: { ok: res.exitCode === 0, output: res.text.slice(-2000) } };
      if (res.exitCode !== 0) {
        await runtime.commit(() => ({
          status: "terminal",
          outcome: { status: "completed", result: { ok: false, failedStage: "merge_gate", stages } },
        }), context);
        return;
      }
      await runtime.commit(() => ({ status: "running", checkpoint: { phase: "cite_review", stages } }), context);
    },
    cite_review: async (task, runtime, context) => {
      const paths = task.input.paths || [];
      const args = task.input.fetch ? ["--fetch", ...paths] : paths;
      const res = paths.length
        ? await runPythonScript("core/skills/research/cite_review.py", args, { signal: runtime.signal })
        : { exitCode: 0, text: "no paths given; cite_review skipped", skipped: true };
      const stages = { ...task.state.checkpoint.stages, cite_review: { ok: res.exitCode === 0, output: res.text.slice(-2000) } };
      if (res.exitCode !== 0) {
        await runtime.commit(() => ({
          status: "terminal",
          outcome: { status: "completed", result: { ok: false, failedStage: "cite_review", stages } },
        }), context);
        return;
      }
      await runtime.commit(() => ({ status: "running", checkpoint: { phase: "integrity", stages } }), context);
    },
    integrity: async (task, runtime, context) => {
      const res = task.input.full
        ? await runPythonScript("core/skills/integrity/kb_health.py", [], { signal: runtime.signal })
        : await runPythonScript("core/skills/integrity/integrity_check.py", [], { signal: runtime.signal });
      const stages = { ...task.state.checkpoint.stages, integrity: { ok: res.exitCode === 0, output: res.text.slice(-2000) } };
      await runtime.commit(() => ({
        status: "terminal",
        outcome: {
          status: "completed",
          result: { ok: res.exitCode === 0, failedStage: res.exitCode === 0 ? null : "integrity", stages },
        },
      }), context);
    },
  },
  abort: async (task, runtime, context) => {
    await runtime.commit(() => ({ status: "terminal", outcome: { status: "aborted" } }), context);
  },
});

/**
 * Generic multi-phase durable workflow task with zero-process signal parking (`KbWorkflowSignal`).
 */
export const KbWorkflowTask = defineTask({
  name: "kb.workflow",
  version: 1,
  initial: (input) => ({
    phase: input.waitSignal ? "wait_signal" : "run",
    workflow: input.workflow || "workflow",
    signalKey: input.waitSignal || "",
    prompt: input.prompt || "",
    steps: [],
  }),
  phases: {
    run: async (task, runtime, context) => {
      const args = ["journal", "start"];
      if (task.input.requestId) args.push("--request-id", String(task.input.requestId));
      const res = await runKbCli(args, { positional: [String(task.input.workflow || "workflow")], signal: runtime.signal });
      await runtime.commit(() => ({
        status: "terminal",
        outcome: { status: "completed", result: { ok: res.exitCode === 0, output: res.text, data: res.parsed } },
      }), context);
    },
    // A value that came early wakes the sleep at once, so there is nothing to check first.
    wait_signal: async (task, runtime, context) => {
      const key = String(task.state.checkpoint.signalKey || "approval");
      const ask = {
        signal: KbWorkflowSignal.name,
        key,
        title: `${task.input.workflow || "workflow"}: ${key}`.slice(0, 200),
        detail: String(task.input.prompt || "").slice(0, 6000),
      };
      await runtime.commit(() => ({
        status: "sleeping",
        signals: [KbWorkflowSignal.key(key)],
        ...(task.input.timeoutMs ? { until: Date.now() + Number(task.input.timeoutMs) } : {}),
        checkpoint: { ...task.state.checkpoint, phase: "resumed", ask },
      }), context);
    },
    resumed: async (task, runtime, context) => {
      const key = String(task.state.checkpoint.signalKey || "approval");
      const sig = await runtime.readSignal(KbWorkflowSignal, key, context);
      const v = sig && sig.kind === "value" ? sig.value : null;
      await runtime.commit(() => ({
        status: "terminal",
        outcome: {
          status: "completed",
          result: v
            ? {
              ok: true, signal: key, value: v.value, by: v.by || "",
              ...(v.approved === undefined ? {} : { approved: v.approved }), ...(v.note ? { note: v.note } : {}),
            }
            : { ok: false, signal: key, expired: true },
        },
      }), context);
    },
  },
  abort: async (_task, runtime, context) => {
    await runtime.commit(() => ({ status: "terminal", outcome: { status: "aborted" } }), context);
  },
});

const CUT_OFF = {
  ok: false,
  interrupted: true,
  output: "A restart cut this off part-way, so it may have done some of its work. Check what is there before starting it again.",
};

/**
 * Phases of a job whose command must not run twice: the start is stored first, and a run that finds another process's
 * start says it was cut off instead of repeating the work.
 */
function runOnce(command) {
  return {
    start: async (_task, runtime, context) => {
      await runtime.commit(() => ({ status: "running", checkpoint: { phase: "run", by: INSTANCE } }), context);
    },
    run: async (task, runtime, context) => {
      let result = CUT_OFF;
      if (task.state.checkpoint.by === INSTANCE) {
        const { args, timeoutMs } = command(task.input);
        const res = await runKbCli(args, { timeoutMs, signal: runtime.signal });
        result = { ok: res.exitCode === 0, output: res.text, data: res.parsed };
      }
      await runtime.commit(() => ({ status: "terminal", outcome: { status: "completed", result } }), context);
    },
  };
}

/**
 * Durable subagent delegation task (routes via kb-tool delegate so combos, guards, and cost tracking apply).
 */
export const KbDelegateTask = defineTask({
  name: "kb.delegate",
  version: 1,
  initial: () => ({ phase: "start" }),
  phases: runOnce((p) => {
    const args = ["delegate", "--prompt", String(p.prompt || "")];
    if (p.combo) args.push("--combo", String(p.combo));
    if (p.adapter) args.push("--adapter", String(p.adapter));
    if (p.model) args.push("--model", String(p.model));
    if (p.mode) args.push("--mode", String(p.mode));
    if (p.workspace) args.push("--workspace", String(p.workspace));
    if (p.timeout) args.push("--timeout", String(Math.round(Number(p.timeout))));
    return { args, timeoutMs: (Number(p.timeout || 300) + 30) * 1000 };
  }),
  abort: async (_task, runtime, context) => {
    await runtime.commit(() => ({ status: "terminal", outcome: { status: "aborted" } }), context);
  },
});

/**
 * Durable Colab GPU lifecycle task (start/stop/extend/status/profiles via kb-tool colab).
 */
export const KbColabTask = defineTask({
  name: "kb.colab",
  version: 1,
  initial: () => ({ phase: "start" }),
  phases: runOnce((p) => {
    const act = String(p.action || "status");
    const args = ["colab", act];
    if (act === "status" && p.refresh) args.push("--refresh");
    if (["start", "stop", "extend", "restart", "reset-tunnel"].includes(act) && p.profile) args.push("--profile", String(p.profile));
    if (["start", "extend"].includes(act) && p.minutes) args.push("--minutes", String(Math.round(Number(p.minutes))));
    return { args, timeoutMs: 300000 };
  }),
  abort: async (_task, runtime, context) => {
    await runtime.commit(() => ({ status: "terminal", outcome: { status: "aborted" } }), context);
  },
});

/**
 * Run a job from inside a tool call: the call owns it, parks until it is done, and returns its result. `stopped` is
 * what the agent reads when the user ended the job.
 */
export async function runChildTask(api, context, taskDef, input, key, stopped = "The user stopped this job") {
  if (!api.wake) {
    const taskId = await api.createTask(taskDef, input, { key, ownership: { kind: "task", taskId: api.taskId } }, context);
    return { kind: "wait", on: [taskId], policy: "allSettled", checkpoint: { taskId } };
  }
  const { taskId } = api.checkpoint;
  const { outcome } = (await api.getTask(taskId, context))?.state ?? {};
  if (outcome?.status !== "completed") {
    const why = outcome?.status === "aborted" ? stopped : "The job failed";
    return textResult(`${why} (${outcome?.status ?? "no outcome"}).${outcome?.error ? ` ${JSON.stringify(outcome.error)}` : ""}`, true, { taskId });
  }
  const { result } = outcome;
  return textResult(typeof result === "string" ? result : JSON.stringify(result, null, 2), result?.ok === false, { taskId });
}

// ---- Tool definitions ----

const kbSearchTool = defineTool({
  name: "kb_search",
  description: "Structured search across KB wiki, skills, and core docs (returns paths, titles, headings, snippets).",
  replay: "safe",
  parameters: obj({
    query: str(),
    type: opt(union([lit("all"), lit("wiki"), lit("skills"), lit("core")])),
    domain: opt(str()),
    limit: opt(num()),
  }),
  async execute(args, _api, context) {
    const cliArgs = ["search"];
    if (args.type) cliArgs.push("--type", args.type);
    if (args.domain) cliArgs.push("--domain", args.domain);
    if (args.limit) cliArgs.push("--limit", String(Math.round(args.limit)));
    const r = await runKbCli(cliArgs, { positional: [args.query], signal: context?.abortSignal });
    return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
  },
});

const kbReadTool = defineTool({
  name: "kb_read",
  description: "Targeted read of a KB file by heading section, line range, or front-matter/heading outline.",
  replay: "safe",
  parameters: obj({
    path: str(),
    section: opt(str()),
    lines: opt(str()),
    meta_only: opt(bool()),
  }),
  async execute(args, _api, context) {
    const cliArgs = ["read"];
    if (args.section) cliArgs.push("--section", args.section);
    if (args.lines) cliArgs.push("--lines", args.lines);
    if (args.meta_only) cliArgs.push("--meta-only");
    const r = await runKbCli(cliArgs, { positional: [args.path], signal: context?.abortSignal });
    return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
  },
});

const kbTasksTool = defineTool({
  name: "kb_tasks",
  description: "Structured query over core/tasks.md filtered by status.",
  replay: "safe",
  parameters: obj({
    status: opt(union([lit("all"), lit("open"), lit("doing"), lit("waiting"), lit("done")])),
  }),
  async execute(args, _api, context) {
    const cliArgs = ["tasks"];
    if (args.status) cliArgs.push("--status", args.status);
    const r = await runKbCli(cliArgs, { signal: context?.abortSignal });
    return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
  },
});

const kbRecallTool = defineTool({
  name: "kb_recall",
  description: "Full-text search across past harness chats and imported CLI sessions (FTS5).",
  replay: "safe",
  parameters: obj({
    query: str(),
    source: opt(str()),
    limit: opt(num()),
  }),
  async execute(args, _api, context) {
    const cliArgs = ["recall"];
    if (args.source) cliArgs.push("--source", args.source);
    if (args.limit) cliArgs.push("--limit", String(Math.round(args.limit)));
    const r = await runKbCli(cliArgs, { positional: [args.query], signal: context?.abortSignal });
    return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
  },
});

const kbReviewTool = defineTool({
  name: "kb_review",
  description: "List or stage Efficiency Engine / skill-patch proposals in the maintainer review queue.",
  replay: "safe",
  parameters: obj({
    action: union([lit("list"), lit("propose")]),
    status: opt(union([lit("pending"), lit("approved"), lit("rejected"), lit("all")])),
    kind: opt(union([lit("efficiency"), lit("skill_patch"), lit("memory"), lit("rule")])),
    title: opt(str()),
    summary: opt(str()),
    evidence: opt(str()),
    target: opt(str()),
  }),
  async execute(args, _api, context) {
    if (args.action === "list") {
      const cliArgs = ["review", "list"];
      if (args.status) cliArgs.push("--status", args.status);
      const r = await runKbCli(cliArgs, { signal: context?.abortSignal });
      return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
    }
    const cliArgs = [
      "review", "propose",
      "--kind", args.kind || "efficiency",
      "--title", args.title || "",
      "--summary", args.summary || "",
    ];
    if (args.evidence) cliArgs.push("--evidence", args.evidence);
    if (args.target) cliArgs.push("--target", args.target);
    const r = await runKbCli(cliArgs, { signal: context?.abortSignal });
    return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
  },
});

const kbGateTool = defineTool({
  name: "kb_gate",
  description: "Run the crash-proof 4-stage durable KB gate job (code_check -> merge_gate -> cite_review -> integrity).",
  replay: "safe",
  parameters: obj({
    paths: opt(arr(str())),
    fetch: opt(bool()),
    full: opt(bool()),
  }),
  async execute(args, api, context) {
    return runChildTask(
      api,
      context,
      KbGateTask,
      { paths: args.paths || [], fetch: Boolean(args.fetch), full: Boolean(args.full) },
      safeTaskKey("gate", api.callId),
    );
  },
});

const kbJournalTool = defineTool({
  name: "kb_journal",
  description: "Run, checkpoint, park on signals, or inspect multi-phase durable KB workflows. To ask the user for a go-ahead and wait for it however long it takes: action `park` with `signal` (what it is for), `prompt` (what they need to know to decide) and no `run_id`; the chat shows them Approve and Decline, and the result says which.",
  replay: "safe",
  parameters: obj({
    action: union([lit("list"), lit("show"), lit("start"), lit("checkpoint"), lit("park"), lit("resolve"), lit("finish"), lit("schedule_restart")]),
    run_id: opt(str()),
    workflow: opt(str()),
    request_id: opt(str()),
    step: opt(str()),
    output: opt(str()),
    signal: opt(str()),
    prompt: opt(str()),
    value: opt(str()),
    status: opt(union([lit("completed"), lit("failed")])),
  }),
  async execute(args, api, context) {
    if (args.action === "schedule_restart") {
      // Write a sentinel file; the server picks it up after the current turn ends and restarts.
      const cfgDir = process.env.KB_HARNESS_CONFIG_DIR || join(process.env.HOME || "/tmp", ".config", "kb-harness");
      const { writeFileSync } = await import("node:fs");
      writeFileSync(join(cfgDir, "restart_after_turn"), new Date().toISOString(), { mode: 0o600 });
      return { ok: true, status: "scheduled", detail: "The harness will restart after all active turns finish." };
    }
    if (args.action === "park" && args.signal && !args.run_id) {
      // Native pi-durable zero-process signal wait when no legacy Python journal run_id is specified.
      return runChildTask(
        api,
        context,
        KbWorkflowTask,
        { workflow: args.workflow || "workflow", waitSignal: args.signal, prompt: args.prompt || "" },
        safeTaskKey("wf-park", api.callId),
      );
    }
    const cliArgs = ["journal", args.action];
    const positional = [];
    if (args.action === "list" && args.workflow) cliArgs.push("--workflow", args.workflow);
    else if (args.action === "show" && args.run_id) positional.push(args.run_id);
    else if (args.action === "start") {
      if (args.request_id) cliArgs.push("--request-id", args.request_id);
      positional.push(args.workflow || "workflow");
    } else if (args.action === "checkpoint") {
      if (args.output) cliArgs.push("--output", args.output);
      positional.push(args.run_id || "", args.step || "");
    } else if (args.action === "park") {
      positional.push(args.run_id || "", args.signal || "", args.prompt || "");
    } else if (args.action === "resolve") {
      positional.push(args.run_id || "", args.signal || "", args.value || "");
    } else if (args.action === "finish") {
      if (args.status) cliArgs.push("--status", args.status);
      positional.push(args.run_id || "");
    }
    const r = await runKbCli(cliArgs, { positional, signal: context?.abortSignal });
    return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
  },
});

const kbScheduleTool = defineTool({
  name: "kb_schedule",
  description: "Jobs the harness runs by itself at set times, each with its own chat for the results. Only add what the user asked for. `add` needs `name`, `when` (local time: \"sun 09:00\", \"mon,thu 18:30\", \"daily 08:00\", \"weekdays 9am\", \"every 6h\") and either `command` (a shell command, costs nothing; prefer it when one will do) or `prompt` (a message to an agent, spends model allowance on every run); the same name again changes the job. `quiet`: a command that worked says nothing. `run` runs it now as well.",
  replay: "safe",
  parameters: obj({
    action: union([lit("list"), lit("add"), lit("pause"), lit("resume"), lit("remove"), lit("run")]),
    name: opt(str()),
    when: opt(str()),
    command: opt(str()),
    prompt: opt(str()),
    quiet: opt(bool()),
    mode: opt(union([lit("plan"), lit("edit")])),
  }),
  async execute(args, _api, context) {
    const cliArgs = ["schedule", args.action];
    if (args.action === "add") {
      // `--flag=value`, so a value that starts with a dash stays a value.
      for (const key of ["when", "command", "prompt", "mode"]) if (args[key]) cliArgs.push(`--${key}=${args[key]}`);
      if (args.quiet) cliArgs.push("--quiet");
    }
    const r = await runKbCli(cliArgs, { positional: args.action === "list" ? [] : [args.name || ""], signal: context?.abortSignal });
    return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
  },
});

const kbDelegateTool = defineTool({
  name: "kb_delegate",
  description: "Run a bounded subagent turn as a durable child task via the unified KB harness routing combos (`combo: \"cheap\"` for bounded jobs). Use this rather than `kb-tool delegate` in bash.",
  replay: "unsafe",
  parameters: obj({
    prompt: str(),
    combo: opt(str()),
    adapter: opt(str()),
    model: opt(str()),
    mode: opt(union([lit("plan"), lit("edit")])),
    workspace: opt(str()),
    timeout: opt(num()),
  }),
  async execute(args, api, context) {
    return runChildTask(api, context, KbDelegateTask, args, safeTaskKey("delegate", api.callId));
  },
});

const kbColabTool = defineTool({
  name: "kb_colab",
  description: "Manage Colab GPU runtimes as a durable job (status, profiles, start, stop, extend, restart, reset-tunnel).",
  replay: "unsafe",
  parameters: obj({
    action: union([lit("status"), lit("profiles"), lit("start"), lit("stop"), lit("extend"), lit("restart"), lit("reset-tunnel")]),
    profile: opt(str()),
    minutes: opt(num()),
    refresh: opt(bool()),
  }),
  async execute(args, api, context) {
    return runChildTask(api, context, KbColabTask, args, safeTaskKey("colab", api.callId));
  },
});

const kbContextBridgeTool = defineTool({
  name: "kb_context_bridge",
  description: "Read another chat's key decisions, outcomes and file paths as a deterministic summary (zero LLM calls). Use for handoffs between sessions without reading raw transcripts.",
  replay: "safe",
  parameters: obj({
    session_id: opt(str()),
    budget: opt(num()),
    list_recent: opt(bool()),
  }),
  async execute(args, _api, context) {
    const cliArgs = ["--json"];
    if (args.list_recent || !args.session_id) {
      cliArgs.push("--list");
    } else {
      cliArgs.push(args.session_id);
      if (args.budget) cliArgs.push("--budget", String(args.budget));
    }
    const r = await runPythonScript("core/harness/context_bridge.py", cliArgs, { signal: context?.abortSignal });
    if (r.skipped) return { ok: false, error: "context_bridge.py not present" };
    try { return JSON.parse(r.text); } catch { return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode }); }
  },
});

export function createKbDurableJobsExtension() {
  return defineExtension({
    name: "kb-durable-jobs",
    tools: [
      kbSearchTool,
      kbReadTool,
      kbTasksTool,
      kbRecallTool,
      kbReviewTool,
      kbGateTool,
      kbJournalTool,
      kbScheduleTool,
      kbDelegateTool,
      kbColabTool,
      kbContextBridgeTool,
    ],
    tasks: [
      KbGateTask,
      KbWorkflowTask,
      KbDelegateTask,
      KbColabTask,
    ],
  });
}
