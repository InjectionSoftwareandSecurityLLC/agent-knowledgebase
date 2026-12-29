// Native Pi Durable KB extension: replay-safe KB query tools + multi-phase crash-proof durable jobs
// (`kb.gate`, `kb.workflow` with human-in-the-loop signals, `kb.delegate`, `kb.colab`).
// Public & OSS-exportable via `share.py --oss`.
import { spawnSync } from "node:child_process";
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

function safeTaskKey(prefix, callId) {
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

function runKbCli(args, { positional = [], timeoutMs = 240000 } = {}) {
  const root = kbRoot();
  const py = kbPython(root);
  const cli = process.env.KB_CLI_SCRIPT || join(root, "core", "harness", "kb_cli.py");
  const fullArgs = ["-I", cli, "--kb-root", root, ...args, "--json"];
  if (positional.length > 0) {
    fullArgs.push("--", ...positional.map((v) => String(v)));
  }
  const r = spawnSync(py, fullArgs, {
    cwd: root,
    encoding: "utf8",
    timeout: timeoutMs,
  });
  const text = (r.stdout || "").trim() || (r.stderr || "").trim() || `kb-tool exited with status ${r.status}`;
  let parsed = null;
  try {
    parsed = JSON.parse(text);
  } catch {
    parsed = null;
  }
  return { exitCode: r.status ?? 0, text, parsed };
}

function runPythonScript(relPath, args, { timeoutMs = 180000 } = {}) {
  const root = kbRoot();
  const py = kbPython(root);
  const full = join(root, relPath);
  if (!existsSync(full)) {
    return { exitCode: 0, text: `skipped: ${relPath} not present`, skipped: true };
  }
  const r = spawnSync(py, ["-I", full, ...args], {
    cwd: root,
    encoding: "utf8",
    timeout: timeoutMs,
  });
  const out = [r.stdout, r.stderr].filter(Boolean).join("\n").trim();
  return { exitCode: r.status ?? 0, text: out || `exit ${r.status ?? 0}`, skipped: false };
}

function textResult(text, isError = false, details = {}) {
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
  }),
});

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
        ? runPythonScript("core/skills/write_wiki/code_check.py", paths)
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
        ? runPythonScript("core/skills/delegate/merge_gate.py", paths)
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
        ? runPythonScript("core/skills/research/cite_review.py", args)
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
        ? runPythonScript("core/skills/integrity/kb_health.py", [])
        : runPythonScript("core/skills/integrity/integrity_check.py", []);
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
      const res = runKbCli(args, { positional: [String(task.input.workflow || "workflow")] });
      await runtime.commit(() => ({
        status: "terminal",
        outcome: { status: "completed", result: { ok: res.exitCode === 0, output: res.text, data: res.parsed } },
      }), context);
    },
    wait_signal: async (task, runtime, context) => {
      const key = String(task.state.checkpoint.signalKey || "approval");
      const existing = await runtime.readSignal(KbWorkflowSignal, key, context);
      if (existing && existing.kind === "value") {
        await runtime.commit(() => ({
          status: "terminal",
          outcome: {
            status: "completed",
            result: { ok: true, signal: key, value: existing.value.value, by: existing.value.by || "" },
          },
        }), context);
        return;
      }
      await runtime.commit(() => ({
        status: "sleeping",
        signals: [KbWorkflowSignal.key(key)],
        ...(task.input.timeoutMs ? { until: Date.now() + Number(task.input.timeoutMs) } : {}),
        checkpoint: { ...task.state.checkpoint, phase: "resumed" },
      }), context);
    },
    resumed: async (task, runtime, context) => {
      const key = String(task.state.checkpoint.signalKey || "approval");
      const sig = await runtime.readSignal(KbWorkflowSignal, key, context);
      const delivered = sig && sig.kind === "value";
      await runtime.commit(() => ({
        status: "terminal",
        outcome: {
          status: "completed",
          result: delivered
            ? { ok: true, signal: key, value: sig.value.value, by: sig.value.by || "" }
            : { ok: false, signal: key, expired: true },
        },
      }), context);
    },
  },
  abort: async (_task, runtime, context) => {
    await runtime.commit(() => ({ status: "terminal", outcome: { status: "aborted" } }), context);
  },
});

/**
 * Durable subagent delegation task (routes via kb-tool delegate so combos, guards, and cost tracking apply).
 */
export const KbDelegateTask = defineTask({
  name: "kb.delegate",
  version: 1,
  initial: () => ({ phase: "dispatch" }),
  phases: {
    dispatch: async (task, runtime, context) => {
      const p = task.input;
      const args = ["delegate", "--prompt", String(p.prompt || "")];
      if (p.combo) args.push("--combo", String(p.combo));
      if (p.adapter) args.push("--adapter", String(p.adapter));
      if (p.model) args.push("--model", String(p.model));
      if (p.mode) args.push("--mode", String(p.mode));
      if (p.workspace) args.push("--workspace", String(p.workspace));
      if (p.timeout) args.push("--timeout", String(Math.round(Number(p.timeout))));
      const timeoutMs = (Number(p.timeout || 300) + 30) * 1000;
      const res = runKbCli(args, { timeoutMs });
      await runtime.commit(() => ({
        status: "terminal",
        outcome: { status: "completed", result: { ok: res.exitCode === 0, output: res.text, data: res.parsed } },
      }), context);
    },
  },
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
  initial: () => ({ phase: "execute" }),
  phases: {
    execute: async (task, runtime, context) => {
      const p = task.input;
      const act = String(p.action || "status");
      const args = ["colab", act];
      if (act === "status" && p.refresh) args.push("--refresh");
      if ((act === "start" || act === "stop" || act === "extend" || act === "restart" || act === "reset-tunnel") && p.profile) {
        args.push("--profile", String(p.profile));
      }
      if ((act === "start" || act === "extend") && p.minutes) {
        args.push("--minutes", String(Math.round(Number(p.minutes))));
      }
      const res = runKbCli(args, { timeoutMs: 300000 });
      await runtime.commit(() => ({
        status: "terminal",
        outcome: { status: "completed", result: { ok: res.exitCode === 0, output: res.text, data: res.parsed } },
      }), context);
    },
  },
  abort: async (_task, runtime, context) => {
    await runtime.commit(() => ({ status: "terminal", outcome: { status: "aborted" } }), context);
  },
});

// Helper: execute a child durable task from inside a tool call with idempotent park/resume.
async function runChildTask(api, context, taskDef, input, key) {
  if (api.wake && api.checkpoint?.taskId) {
    const outcomes = await api.outcomes([api.checkpoint.taskId], context);
    const out = outcomes[api.checkpoint.taskId];
    if (!out) return textResult("Child durable task produced no outcome.", true, { taskId: api.checkpoint.taskId });
    if (out.status === "completed") {
      const val = out.result;
      const txt = typeof val === "string" ? val : JSON.stringify(val, null, 2);
      const ok = !(val && typeof val === "object" && val.ok === false);
      return textResult(txt, !ok, { taskId: api.checkpoint.taskId, outcome: out.status });
    }
    return textResult(`Durable task ended with status: ${out.status}`, true, { taskId: api.checkpoint.taskId, outcome: out.status });
  }
  const taskId = await api.createTask(taskDef, input, { key }, context);
  return {
    kind: "wait",
    on: [taskId],
    policy: "allSettled",
    checkpoint: { taskId },
  };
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
  async execute(args) {
    const cliArgs = ["search"];
    if (args.type) cliArgs.push("--type", args.type);
    if (args.domain) cliArgs.push("--domain", args.domain);
    if (args.limit) cliArgs.push("--limit", String(Math.round(args.limit)));
    const r = runKbCli(cliArgs, { positional: [args.query] });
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
  async execute(args) {
    const cliArgs = ["read"];
    if (args.section) cliArgs.push("--section", args.section);
    if (args.lines) cliArgs.push("--lines", args.lines);
    if (args.meta_only) cliArgs.push("--meta-only");
    const r = runKbCli(cliArgs, { positional: [args.path] });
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
  async execute(args) {
    const cliArgs = ["tasks"];
    if (args.status) cliArgs.push("--status", args.status);
    const r = runKbCli(cliArgs);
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
  async execute(args) {
    const cliArgs = ["recall"];
    if (args.source) cliArgs.push("--source", args.source);
    if (args.limit) cliArgs.push("--limit", String(Math.round(args.limit)));
    const r = runKbCli(cliArgs, { positional: [args.query] });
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
  async execute(args) {
    if (args.action === "list") {
      const cliArgs = ["review", "list"];
      if (args.status) cliArgs.push("--status", args.status);
      const r = runKbCli(cliArgs);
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
    const r = runKbCli(cliArgs);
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
  description: "Run, checkpoint, park on signals, or inspect multi-phase durable KB workflows.",
  replay: "safe",
  parameters: obj({
    action: union([lit("list"), lit("show"), lit("start"), lit("checkpoint"), lit("park"), lit("resolve"), lit("finish")]),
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
    const r = runKbCli(cliArgs, { positional });
    return textResult(r.text, r.exitCode !== 0, { exitCode: r.exitCode });
  },
});

const kbDelegateTool = defineTool({
  name: "kb_delegate",
  description: "Run a bounded subagent turn as a durable child task via the unified KB harness routing combos.",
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
      kbDelegateTool,
      kbColabTool,
    ],
    tasks: [
      KbGateTask,
      KbWorkflowTask,
      KbDelegateTask,
      KbColabTask,
    ],
  });
}
