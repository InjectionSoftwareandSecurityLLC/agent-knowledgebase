// OpenCode plugin for the knowledgebase. Loaded two ways, with the same rules:
//   - harness chats: per run, through OPENCODE_CONFIG_CONTENT (adapters/opencode.py)
//   - OpenCode in a terminal: a small file in ~/.config/opencode/plugins that core/skills/setup/
//     install.py writes; it stands aside inside harness chats so nothing runs twice.
//
// config: OpenCode finds every nested SKILL.md through the linked routers and lists them all in the
// system prompt (342 skills, ~166k characters, on 2026-12-23), which buries AGENTS.md. Hide the
// nested ones so only the routers are listed, as in the other harnesses; agents follow the routers'
// links with the read tool. In a terminal it also asks before git commands that push or destroy
// work (harness chats have the git shim), and loads AGENTS.md if no CLAUDE.md points to the KB.
//
// tool.execute.before, everywhere: the disk watchdog (disk_watchdog.py hook) refuses everything but
// checks and approved cleanup while free space is below the floor.
// tool.execute.before, harness chats only: before an edit tool runs, it claims each file through the same hook Claude Code and
// Gemini CLI use (`claims.py hook`): if another running chat holds the file, the hook
// waits, then refuses, and throwing here stops the edit before it happens.
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, isAbsolute, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const KB_ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
const RISKY_GIT = ["push", "reset --hard", "clean -f", "clean -d", "branch -D", "checkout -- ", "stash drop", "stash clear"];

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

function skillName(file) {
  const m = /^name:\s*["']?([^"'\n]+?)["']?\s*$/m.exec(readFileSync(file, "utf8").slice(0, 2000));
  return m ? m[1] : "";
}

// Names of the KB's skills below its routers (core/SKILL.md and skills/<domain>/SKILL.md).
// Case-insensitive like OpenCode's own search, which also picks up core/templates/skill.md.
export function nestedSkillNames(root = KB_ROOT) {
  const routers = new Set(), nested = new Set();
  const walk = (dir, depth, routerDepth) => {
    let entries;
    try { entries = readdirSync(dir, { withFileTypes: true }); } catch { return; }
    for (const e of entries) {
      if (e.isFile() && e.name.toLowerCase() === "skill.md") {
        try { const n = skillName(join(dir, e.name)); if (n) (depth === routerDepth ? routers : nested).add(n); } catch {}
      } else if (e.isDirectory() && !e.name.startsWith(".") && e.name !== "node_modules") walk(join(dir, e.name), depth + 1, routerDepth);
    }
  };
  walk(join(root, "core"), 0, 0);
  walk(join(root, "skills"), 0, 1);
  return [...nested].filter((n) => !routers.has(n)).sort();
}

const asRules = (v) => (typeof v === "string" ? { "*": v } : { ...(v || {}) });

function applyConfig(cfg, directory) {
  const perm = asRules(cfg.permission);
  const skill = asRules(perm.skill);
  // The user's own rules come last, because the last match wins.
  perm.skill = { ...Object.fromEntries(nestedSkillNames().map((n) => [n, "deny"])), ...skill };
  if (skill["*"] === "deny") perm.skill = skill;
  if (!process.env.KB_HARNESS_KB_ROOT) {
    const ask = {};
    for (const g of RISKY_GIT) { ask[`git ${g}*`] = "ask"; ask[`git * ${g}*`] = "ask"; }
    const bash = perm.bash === undefined ? asRules(perm["*"] || "allow") : asRules(perm.bash);
    perm.bash = { ...bash, ...Object.fromEntries(Object.entries(ask).filter(([k]) => !(k in bash) && bash["*"] !== "deny")) };
    const inKb = !relative(KB_ROOT, directory || process.cwd()).startsWith("..");
    const pointed = [join(homedir(), ".claude", "CLAUDE.md"), join(homedir(), ".config", "opencode", "AGENTS.md")]
      .some((f) => { try { return readFileSync(f, "utf8").includes(join(KB_ROOT, "AGENTS.md")); } catch { return false; } });
    const rules = join(KB_ROOT, "AGENTS.md");
    if (!inKb && !pointed && existsSync(rules)) cfg.instructions = [...new Set([...(cfg.instructions || []), rules])];
  }
  cfg.permission = perm;
}

export const KbParallelClaims = async ({ directory }) => ({
  config: async (cfg) => {
    try { applyConfig(cfg, directory); } catch (e) { console.error("KB plugin: config not applied:", e?.message || e); }
  },
  "tool.execute.before": async (input, output) => {
    const toolLow = String(input?.tool || "").toLowerCase();
    const guardPy = process.env.KB_GUARD_PYTHON || process.env.KB_CLAIMS_PYTHON;
    const dr = spawnSync(guardPy || "python3", ["-I", join(KB_ROOT, "core", "harness", "disk_watchdog.py"), "hook"], {
      input: JSON.stringify({ tool_name: input.tool, tool_input: output?.args || {}, cwd: directory }),
      encoding: "utf8",
      timeout: 30000,
    });
    if (dr.status === 2) throw new Error((dr.stderr || "").trim() || "KB-HARNESS DISK HALT: all work is stopped.");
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
