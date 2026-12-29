// KB Harness safety & efficiency hooks for Pi Durable (ToolTask beforeTool & afterTool).
// Enforces disk_watchdog, tool_guard (no raw wiki/skills sweeps), parallel-chat file claims,
// and fail-open bash output filtering before tool results commit to durable storage.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, isAbsolute, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { defineExtension, hook, ToolTask } from "@earendil-works/pi-durable";

const HERE = dirname(fileURLToPath(import.meta.url));
const DEFAULT_KB_ROOT = resolve(HERE, "..", "..", "..");
const EDIT_TOOLS = new Set(["edit", "write"]);
const GUARD_TOOLS = new Set(["grep", "find", "ls", "bash"]);

export function kbRoot() {
  return process.env.KB_HARNESS_KB_ROOT || DEFAULT_KB_ROOT;
}

export function kbPython(root = kbRoot()) {
  if (process.env.KB_GUARD_PYTHON) return process.env.KB_GUARD_PYTHON;
  if (process.env.KB_CLAIMS_PYTHON) return process.env.KB_CLAIMS_PYTHON;
  const venvPy = join(root, ".venv", "bin", "python");
  return existsSync(venvPy) ? venvPy : "python3";
}

function runHook(py, script, payload) {
  return spawnSync(py, ["-I", script, "hook"], {
    input: JSON.stringify(payload),
    encoding: "utf8",
    timeout: 30000,
  });
}

function extractResultText(output) {
  if (typeof output === "string") return output;
  if (Array.isArray(output)) {
    return output
      .filter((c) => c && c.type === "text" && typeof c.text === "string")
      .map((c) => c.text)
      .join("\n");
  }
  return "";
}

export function createKbGuardsExtension({ workspacePath } = {}) {
  const cwd = workspacePath || process.cwd();
  return defineExtension({
    name: "kb-guards",
    hooks: [
      hook(ToolTask, {
        beforeTool(call) {
          const toolName = String(call?.name || "").toLowerCase();
          const input = (call?.arguments && typeof call.arguments === "object") ? call.arguments : {};
          const root = kbRoot();
          const py = kbPython(root);

          const diskScript = join(root, "core", "harness", "disk_watchdog.py");
          if (existsSync(diskScript)) {
            const r = runHook(py, diskScript, { tool_name: toolName, tool_input: input, cwd });
            if (r.status === 2) {
              return { block: (r.stderr || "").trim() || "KB-HARNESS DISK HALT: all work is stopped." };
            }
          }

          const guardScript = process.env.KB_TOOL_GUARD_SCRIPT || join(root, "core", "harness", "tool_guard.py");
          if (existsSync(guardScript) && process.env.KB_HARNESS_KB_ROOT && GUARD_TOOLS.has(toolName)) {
            const r = runHook(py, guardScript, { tool_name: toolName, tool_input: input, cwd });
            if (r.status === 2) {
              return { block: (r.stderr || "").trim() || "Blocked by KB tool guard; use kb_search / kb_read." };
            }
          }

          const claimsScript = process.env.KB_CLAIMS_SCRIPT || join(root, "core", "harness", "claims.py");
          if (existsSync(claimsScript) && process.env.KB_PARALLEL_DIR && EDIT_TOOLS.has(toolName)) {
            const rawPath = input.path || input.file_path || "";
            if (rawPath) {
              const file = isAbsolute(rawPath) ? rawPath : join(cwd, rawPath);
              const r = runHook(py, claimsScript, { tool_name: toolName, tool_input: { file_path: file }, cwd });
              if (r.status === 2) {
                return { block: (r.stderr || "").trim() || `KB-HARNESS PARALLEL: ${file} is held by another chat.` };
              }
            }
          }
          return undefined;
        },

        afterTool(call, result) {
          if (process.env.KB_TOOL_FILTER === "0") return undefined;
          const toolName = String(call?.name || "").toLowerCase();
          if (toolName !== "bash") return undefined;
          const cmd = String(call?.arguments?.command || call?.arguments?.cmd || "");
          if (!cmd) return undefined;
          const combined = extractResultText(result?.output);
          if (combined.length < 1500) return undefined;

          const root = kbRoot();
          const py = kbPython(root);
          const filterScript = process.env.KB_TOOL_FILTER_SCRIPT || join(root, "core", "harness", "tool_filter.py");
          if (!existsSync(filterScript)) return undefined;
          try {
            const r = spawnSync(py, ["-I", filterScript, "hook"], {
              input: JSON.stringify({ command: cmd, output: combined }),
              encoding: "utf8",
              timeout: 15000,
            });
            if (r.status === 0 && r.stdout) {
              const parsed = JSON.parse(r.stdout);
              if (parsed && parsed.filtered && typeof parsed.output === "string") {
                return { ...result, output: [{ type: "text", text: parsed.output }] };
              }
            }
          } catch {
            // Fail open: preserve original output on filter errors.
          }
          return undefined;
        },
      }),
    ],
  });
}
