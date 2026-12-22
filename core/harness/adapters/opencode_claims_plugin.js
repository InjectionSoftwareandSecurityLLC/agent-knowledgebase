// OpenCode plugin for the KB harness's parallel chats (loaded per run through
// OPENCODE_CONFIG_CONTENT by adapters/opencode.py; never installed globally).
// Before an edit tool runs, it claims each file through the same hook Claude Code and
// Gemini CLI use (`claims.py hook`): if another running chat holds the file, the hook
// waits, then refuses, and throwing here stops the edit before it happens.
import { spawnSync } from "node:child_process";
import { isAbsolute, join } from "node:path";

const EDIT_TOOLS = new Set(["edit", "write", "multiedit", "patch", "apply_patch"]);
const GUARD_TOOLS = new Set(["grep", "glob", "find", "list", "bash"]);

function pathsOf(tool, args, directory) {
  const out = [];
  const add = (p) => { if (p) out.push(isAbsolute(p) ? p : join(directory || process.cwd(), p)); };
  add(args?.filePath || args?.file_path || args?.path);
  // Patch tools name their files inside the patch text.
  const text = args?.patchText || args?.patch || args?.input || "";
  if (typeof text === "string") {
    for (const m of text.matchAll(/^\*\*\* (?:Add|Update|Delete) File: (.+)$/gm)) add(m[1].trim());
    for (const m of text.matchAll(/^\+\+\+ (?:b\/)?(.+)$/gm)) if (m[1].trim() !== "/dev/null") add(m[1].trim());
  }
  return [...new Set(out)];
}

export const KbParallelClaims = async ({ directory }) => ({
  "tool.execute.before": async (input, output) => {
    const toolLow = String(input?.tool || "").toLowerCase();
    const guardPy = process.env.KB_GUARD_PYTHON || process.env.KB_CLAIMS_PYTHON;
    const guardScript = process.env.KB_TOOL_GUARD_SCRIPT;
    if (guardPy && guardScript && process.env.KB_HARNESS_KB_ROOT && GUARD_TOOLS.has(toolLow)) {
      const gr = spawnSync(guardPy, ["-I", guardScript, "hook"], {
        input: JSON.stringify({ tool_name: input.tool, tool_input: output?.args || {}, cwd: directory }),
        encoding: "utf8",
        timeout: 30000,
      });
      if (gr.status === 2) throw new Error((gr.stderr || "").trim() || "KB-HARNESS TOOL GUARD: use kb-tool instead.");
    }
    const py = process.env.KB_CLAIMS_PYTHON, script = process.env.KB_CLAIMS_SCRIPT;
    if (!py || !script || !process.env.KB_PARALLEL_DIR || !EDIT_TOOLS.has(toolLow)) return;
    for (const file of pathsOf(input.tool, output?.args, directory)) {
      const r = spawnSync(py, ["-I", script, "hook"], {
        input: JSON.stringify({ tool_name: input.tool, tool_input: { file_path: file }, cwd: directory }),
        encoding: "utf8",
        timeout: 200000,
      });
      if (r.status === 2) throw new Error((r.stderr || "").trim() || `KB-HARNESS PARALLEL: ${file} is held by another chat.`);
    }
  },
});
