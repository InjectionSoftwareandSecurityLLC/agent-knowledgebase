// KB Harness Pi extension:
// 1. Registers native first-class KB & durable-workflow tools backed by kb_cli.py:
//    kb_search, kb_read, kb_tasks, kb_gate, kb_review, kb_journal.
// 2. Enforces the KB tool guard (no raw grep/find sweeps over wiki/ or skills/)
//    and parallel-chat file claims (claims.py hook) on every tool_call, plus the disk watchdog
//    (disk_watchdog.py hook: below the free-space floor only checks and approved cleanup run).
//
// Works both when auto-loaded per run by core/harness/adapters/pi.py (--extension)
// and when installed standalone via `pi install ./core/harness/pi_package`.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, isAbsolute, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const DEFAULT_KB_ROOT = resolve(HERE, "..", "..", "..", "..");
const EDIT_TOOLS = new Set(["edit", "write"]);
const GUARD_TOOLS = new Set(["grep", "find", "ls", "bash"]);

function kbRoot() {
  return process.env.KB_HARNESS_KB_ROOT || DEFAULT_KB_ROOT;
}

function kbPython(root) {
  if (process.env.KB_GUARD_PYTHON) return process.env.KB_GUARD_PYTHON;
  if (process.env.KB_CLAIMS_PYTHON) return process.env.KB_CLAIMS_PYTHON;
  const venvPy = join(root, ".venv", "bin", "python");
  return existsSync(venvPy) ? venvPy : "python3";
}

function runKbCli(args) {
  const root = kbRoot();
  const py = kbPython(root);
  const cli = process.env.KB_CLI_SCRIPT || join(root, "core", "harness", "kb_cli.py");
  const r = spawnSync(py, ["-I", cli, "--kb-root", root, ...args, "--json"], {
    cwd: root,
    encoding: "utf8",
    timeout: 240000,
  });
  const text = (r.stdout || "").trim() || (r.stderr || "").trim() || `kb-tool exited with status ${r.status}`;
  return {
    content: [{ type: "text", text }],
    details: { exitCode: r.status ?? 0 },
  };
}

function runHook(py, script, payload) {
  return spawnSync(py, ["-I", script, "hook"], {
    input: JSON.stringify(payload),
    encoding: "utf8",
    timeout: 30000,
  });
}

export default function (pi) {
  // ---- Code-enforced tool guard + parallel file claims ----
  pi.on("tool_call", async (event, ctx) => {
    const toolName = String(event?.toolName || "").toLowerCase();
    const input = event?.input || {};
    const cwd = ctx?.cwd || process.cwd();
    const root = kbRoot();
    const py = kbPython(root);

    const diskScript = join(root, "core", "harness", "disk_watchdog.py");
    if (existsSync(diskScript)) {
      const r = runHook(py, diskScript, { tool_name: toolName, tool_input: input, cwd });
      if (r.status === 2) return { block: true, reason: (r.stderr || "").trim() || "KB-HARNESS DISK HALT: all work is stopped." };
    }

    const guardScript = process.env.KB_TOOL_GUARD_SCRIPT || join(root, "core", "harness", "tool_guard.py");
    if (existsSync(guardScript) && process.env.KB_HARNESS_KB_ROOT && GUARD_TOOLS.has(toolName)) {
      const r = runHook(py, guardScript, { tool_name: toolName, tool_input: input, cwd });
      if (r.status === 2) {
        return { block: true, reason: (r.stderr || "").trim() || "Blocked by KB tool guard; use kb_search / kb_read." };
      }
    }

    const claimsScript = process.env.KB_CLAIMS_SCRIPT || join(root, "core", "harness", "claims.py");
    if (existsSync(claimsScript) && process.env.KB_PARALLEL_DIR && EDIT_TOOLS.has(toolName)) {
      const rawPath = input.path || input.file_path || "";
      if (rawPath) {
        const file = isAbsolute(rawPath) ? rawPath : join(cwd, rawPath);
        const r = runHook(py, claimsScript, { tool_name: toolName, tool_input: { file_path: file }, cwd });
        if (r.status === 2) {
          return { block: true, reason: (r.stderr || "").trim() || `KB-HARNESS PARALLEL: ${file} is held by another chat.` };
        }
      }
    }
  });

  // ---- Fail-open tool-output filtering for noisy bash commands ----
  pi.on("tool_result", async (event) => {
    if (process.env.KB_TOOL_FILTER === "0") return;
    const toolName = String(event?.toolName || "").toLowerCase();
    if (toolName !== "bash") return;
    const cmd = String(event?.input?.command || event?.input?.cmd || "");
    if (!cmd) return;
    const content = Array.isArray(event?.content) ? event.content : [];
    const textParts = content.filter((c) => c && c.type === "text" && typeof c.text === "string");
    if (!textParts.length) return;
    const combined = textParts.map((c) => c.text).join("\n");
    if (combined.length < 1500) return;

    const root = kbRoot();
    const py = kbPython(root);
    const filterScript = process.env.KB_TOOL_FILTER_SCRIPT || join(root, "core", "harness", "tool_filter.py");
    if (!existsSync(filterScript)) return;
    try {
      const r = spawnSync(py, ["-I", filterScript, "hook"], {
        input: JSON.stringify({ command: cmd, output: combined }),
        encoding: "utf8",
        timeout: 15000,
      });
      if (r.status === 0 && r.stdout) {
        const parsed = JSON.parse(r.stdout);
        if (parsed && parsed.filtered && typeof parsed.output === "string") {
          return { content: [{ type: "text", text: parsed.output }] };
        }
      }
    } catch {
      // Fail open: keep original output on any filter error.
    }
  });

  // ---- Native first-class KB tools ----
  pi.registerTool({
    name: "kb_search",
    label: "KB Search",
    description: "Structured search across KB wiki, skills, and core docs (returns paths, titles, matching headings, and snippets).",
    parameters: {
      type: "object",
      properties: {
        query: { type: "string", description: "Search terms." },
        type: { type: "string", enum: ["all", "wiki", "skills", "core"], description: "Restrict search scope." },
        domain: { type: "string", description: "Optional domain folder filter (e.g. engineering, defensive_security)." },
        limit: { type: "number", description: "Max hits to return (default 12)." },
      },
      required: ["query"],
    },
    async execute(_id, params) {
      const args = ["search", String(params.query || "")];
      if (params.type) args.push("--type", String(params.type));
      if (params.domain) args.push("--domain", String(params.domain));
      if (params.limit) args.push("--limit", String(Math.round(Number(params.limit))));
      return runKbCli(args);
    },
  });

  pi.registerTool({
    name: "kb_read",
    label: "KB Read",
    description: "Targeted read of a KB file by heading section, line range, or front-matter/heading outline.",
    parameters: {
      type: "object",
      properties: {
        path: { type: "string", description: "Path relative to KB root." },
        section: { type: "string", description: "Optional heading name to read only that section." },
        lines: { type: "string", description: "Optional line range START-END." },
        meta_only: { type: "boolean", description: "Return front matter and heading outline only." },
      },
      required: ["path"],
    },
    async execute(_id, params) {
      const args = ["read", String(params.path || "")];
      if (params.section) args.push("--section", String(params.section));
      if (params.lines) args.push("--lines", String(params.lines));
      if (params.meta_only) args.push("--meta-only");
      return runKbCli(args);
    },
  });

  pi.registerTool({
    name: "kb_tasks",
    label: "KB Tasks",
    description: "Structured query over core/tasks.md filtered by status.",
    parameters: {
      type: "object",
      properties: {
        status: { type: "string", enum: ["all", "open", "doing", "waiting", "done"], description: "Task status filter." },
      },
    },
    async execute(_id, params) {
      const args = ["tasks"];
      if (params.status) args.push("--status", String(params.status));
      return runKbCli(args);
    },
  });

  pi.registerTool({
    name: "kb_gate",
    label: "KB Gate",
    description: "Run or resume the durable 4-stage KB gate workflow (code_check -> merge_gate -> cite_review -> integrity).",
    parameters: {
      type: "object",
      properties: {
        paths: { type: "array", items: { type: "string" }, description: "Target markdown/file paths." },
        resume: { type: "string", description: "Existing journal run_id to resume." },
        request_id: { type: "string", description: "Optional idempotent request_id." },
        fetch: { type: "boolean", description: "Pass --fetch to cite_review." },
        full: { type: "boolean", description: "Run full kb_health instead of --quick." },
      },
    },
    async execute(_id, params) {
      const args = ["gate"];
      if (params.resume) args.push("--resume", String(params.resume));
      if (params.request_id) args.push("--request-id", String(params.request_id));
      if (params.fetch) args.push("--fetch");
      if (params.full) args.push("--full");
      if (Array.isArray(params.paths)) {
        for (const p of params.paths) args.push(String(p));
      }
      return runKbCli(args);
    },
  });

  pi.registerTool({
    name: "kb_review",
    label: "KB Review Queue",
    description: "List or stage proposals in the maintainer review queue (never auto-edits KB files).",
    parameters: {
      type: "object",
      properties: {
        action: { type: "string", enum: ["list", "propose"], description: "Queue action." },
        status: { type: "string", enum: ["pending", "approved", "rejected", "all"] },
        kind: { type: "string", enum: ["efficiency", "skill_patch", "memory", "rule"] },
        title: { type: "string" },
        summary: { type: "string" },
        evidence: { type: "string" },
        target: { type: "string" },
      },
      required: ["action"],
    },
    async execute(_id, params) {
      if (params.action === "list") {
        const args = ["review", "list"];
        if (params.status) args.push("--status", String(params.status));
        return runKbCli(args);
      }
      const args = [
        "review", "propose",
        "--kind", String(params.kind || "efficiency"),
        "--title", String(params.title || ""),
        "--summary", String(params.summary || ""),
      ];
      if (params.evidence) args.push("--evidence", String(params.evidence));
      if (params.target) args.push("--target", String(params.target));
      return runKbCli(args);
    },
  });

  pi.registerTool({
    name: "kb_journal",
    label: "KB Durable Journal",
    description: "Checkpoint, inspect, park signals, or resume multi-phase durable workflows (pi-durable style).",
    parameters: {
      type: "object",
      properties: {
        action: { type: "string", enum: ["list", "show", "start", "checkpoint", "park", "resolve", "finish"] },
        run_id: { type: "string" },
        workflow: { type: "string" },
        request_id: { type: "string" },
        step: { type: "string" },
        output: { type: "string", description: "Step output summary or JSON string." },
        signal: { type: "string" },
        prompt: { type: "string" },
        value: { type: "string" },
        status: { type: "string", enum: ["completed", "failed"] },
      },
      required: ["action"],
    },
    async execute(_id, params) {
      const act = String(params.action || "list");
      const args = ["journal", act];
      if (act === "list") {
        if (params.workflow) args.push("--workflow", String(params.workflow));
      } else if (act === "show") {
        args.push(String(params.run_id || ""));
      } else if (act === "start") {
        args.push(String(params.workflow || "workflow"));
        if (params.request_id) args.push("--request-id", String(params.request_id));
      } else if (act === "checkpoint") {
        args.push(String(params.run_id || ""), String(params.step || ""));
        if (params.output) args.push("--output", String(params.output));
      } else if (act === "park") {
        args.push(String(params.run_id || ""), String(params.signal || ""), String(params.prompt || ""));
      } else if (act === "resolve") {
        args.push(String(params.run_id || ""), String(params.signal || ""), String(params.value || ""));
      } else if (act === "finish") {
        args.push(String(params.run_id || ""));
        if (params.status) args.push("--status", String(params.status));
      }
      return runKbCli(args);
    },
  });

  pi.registerTool({
    name: "kb_recall",
    label: "KB Recall Past Chats",
    description: "Full-text search across past harness chats (including archived) and imported CLI sessions. Prefer codified tools/skills/wiki via kb_search/kb_read when available; use kb_recall when researching prior conversation context is more efficient.",
    parameters: {
      type: "object",
      properties: {
        query: { type: "string", description: "Search query (FTS5 terms or phrase)." },
        source: { type: "string", description: "Optional source filter (harness, claude, opencode, agy, agy-cli, gemini, pi)." },
        limit: { type: "number", description: "Max matching messages to return (default 15)." },
      },
      required: ["query"],
    },
    async execute(_id, params) {
      const args = ["recall", String(params.query || "")];
      if (params.source) args.push("--source", String(params.source));
      if (params.limit) args.push("--limit", String(Math.round(Number(params.limit))));
      return runKbCli(args);
    },
  });

  pi.registerTool({
    name: "kb_colab",
    label: "KB Colab GPU Manager",
    description: "Check Google sign-in & Colab access, inspect live per-model status, start/stop/extend/restart/reset-tunnel any configured Colab GPU model, or add/remove custom Colab model profiles (zero-token codified controller).",
    parameters: {
      type: "object",
      properties: {
        action: {
          type: "string",
          enum: ["status", "profiles", "start", "stop", "extend", "restart", "reset-tunnel", "add-profile", "remove-profile"],
          description: "Operation to perform.",
        },
        profile: { type: "string", description: "Profile id, model alias, or GPU name (e.g. 'free', 'a100', or a custom profile id)." },
        minutes: { type: "number", description: "Auto-stop timer minutes (1-720) for start or extend." },
        refresh: { type: "boolean", description: "Force a fresh Google/Colab access check (status)." },
        id: { type: "string", description: "For add-profile: slug id." },
        label: { type: "string", description: "For add-profile: human display name." },
        gpu: { type: "string", description: "For add-profile: GPU type (T4, L4, A100, V100)." },
        high_mem: { type: "boolean", description: "For add-profile: request High-RAM runtime." },
        hf_repo: { type: "string", description: "For add-profile: HuggingFace repo id." },
        hf_file: { type: "string", description: "For add-profile: GGUF filename." },
        model: { type: "string", description: "For add-profile: llama-server model alias." },
        ctx_size: { type: "number", description: "For add-profile: context window tokens (default 65536)." },
      },
      required: ["action"],
    },
    async execute(_id, params) {
      const act = String(params.action || "status");
      const args = ["colab", act];
      if (act === "status") {
        if (params.refresh) args.push("--refresh");
      } else if (act === "start") {
        if (params.profile) args.push("--profile", String(params.profile));
        if (params.minutes) args.push("--minutes", String(Math.round(Number(params.minutes))));
      } else if (act === "stop" || act === "restart" || act === "reset-tunnel") {
        if (params.profile) args.push("--profile", String(params.profile));
      } else if (act === "extend") {
        if (params.profile) args.push("--profile", String(params.profile));
        if (params.minutes) args.push("--minutes", String(Math.round(Number(params.minutes))));
      } else if (act === "add-profile") {
        if (params.id) args.push("--id", String(params.id));
        if (params.label) args.push("--label", String(params.label));
        if (params.gpu) args.push("--gpu", String(params.gpu));
        if (params.high_mem) args.push("--high-mem");
        if (params.hf_repo) args.push("--hf-repo", String(params.hf_repo));
        if (params.hf_file) args.push("--hf-file", String(params.hf_file));
        if (params.model) args.push("--model", String(params.model));
        if (params.ctx_size) args.push("--ctx", String(Math.round(Number(params.ctx_size))));
        if (params.minutes) args.push("--minutes", String(Math.round(Number(params.minutes))));
      } else if (act === "remove-profile") {
        args.push(String(params.profile || params.id || ""));
      }
      return runKbCli(args);
    },
  });

  pi.registerTool({
    name: "kb_delegate",
    label: "KB Delegate Subagent",
    description: "Launch a bounded subagent turn via the unified KB harness dispatcher (defaults to the `cheap` routing combo, enforces PushGuardEnv, records usage/cost).",
    parameters: {
      type: "object",
      properties: {
        prompt: { type: "string", description: "Clear bounded task prompt for the subagent." },
        combo: { type: "string", description: "Routing combo name (default: cheap; also code, knowledge, general, or custom)." },
        adapter: { type: "string", description: "Optional explicit adapter override (claude, agy, gemini, opencode, pi)." },
        model: { type: "string", description: "Optional explicit model override." },
        mode: { type: "string", enum: ["plan", "edit"], description: "Subagent mode (default: plan)." },
        workspace: { type: "string", description: "Optional workspace path." },
        timeout: { type: "number", description: "Timeout in seconds (default: 300)." },
      },
      required: ["prompt"],
    },
    async execute(_id, params) {
      const args = ["delegate", "--prompt", String(params.prompt || "")];
      if (params.combo) args.push("--combo", String(params.combo));
      if (params.adapter) args.push("--adapter", String(params.adapter));
      if (params.model) args.push("--model", String(params.model));
      if (params.mode) args.push("--mode", String(params.mode));
      if (params.workspace) args.push("--workspace", String(params.workspace));
      if (params.timeout) args.push("--timeout", String(Math.round(Number(params.timeout))));
      return runKbCli(args);
    },
  });
}
