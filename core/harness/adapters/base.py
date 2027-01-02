"""Base adapter contract, subprocess helpers, and git-push guardrail for KB Harness.

Every built-in or user-generated ("Other") adapter implements `BaseAdapter`.
`PushGuardEnv` prepends a hardened `git` shim onto the child process PATH
(defense-in-depth alongside harness hooks) that parses global git flags
(`-C`, `-c`, `--git-dir`, `--work-tree`, etc.), bakes the push permission directly
into the read-only shim script (not a child-controllable env var), and blocks
`git push`, `git reset --hard`, `git clean -f`, and `-c alias.*` bypasses unless
`req.allow_push` is explicitly True.
"""
import abc
import asyncio
import dataclasses
import json
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
from typing import AsyncIterator

from .. import disk_watchdog

STREAM_LIMIT = 4 * 1024 * 1024  # 4 MiB per JSONL line (prevents >64 KiB LimitOverrunError)
MAX_STDERR_BYTES = 128 * 1024

PUSH_GUARD_PROMPT = (
    "[KB-HARNESS GUARDRAIL] Never run `git push`, `git push --force`, `git reset --hard`, "
    "or `git clean -f` unless the user explicitly authorizes it in this message. "
    "Never restart or kill the live KB Harness server from inside a turn — ask the maintainer "
    "to click Restart or run `/restart`. Commit locally only when work is complete."
)

GIT_SHIM_TEMPLATE = """#!/usr/bin/env bash
set -eu
REAL_GIT="{real_git}"
ALLOW_PUSH="{allow_push_flag}"
GATE_PY="{gate_py}"
GATE_SCRIPT="{gate_script}"
FILTER_PY="{filter_py}"
FILTER_SCRIPT="{filter_script}"

sub=""
skip_next=0
alias_attempt=0
for arg in "$@"; do
  if [ "$skip_next" -eq 1 ]; then
    skip_next=0
    case "$arg" in
      alias.*) alias_attempt=1 ;;
    esac
    continue
  fi
  if [ -z "$sub" ]; then
    case "$arg" in
      -C|-c|--git-dir|--work-tree|--namespace|--super-prefix|--config-env)
        skip_next=1
        continue
        ;;
      -c*=*|-calias.*)
        case "$arg" in *alias.*) alias_attempt=1 ;; esac
        continue
        ;;
      --git-dir=*|--work-tree=*|--namespace=*|--super-prefix=*|--config-env=*|--exec-path*|--list-cmds=*)
        continue
        ;;
      --)
        break
        ;;
      -*)
        continue
        ;;
      *)
        sub="$arg"
        break
        ;;
    esac
  fi
done

if [ "$ALLOW_PUSH" != "1" ]; then
  if [ "$alias_attempt" -eq 1 ]; then
    echo "KB-HARNESS BLOCKED: inline git -c alias.* overrides are disabled while push guardrail is active." >&2
    exit 126
  fi
  if [ "$sub" = "push" ]; then
    echo "KB-HARNESS BLOCKED: git push is disabled unless explicitly authorized by the maintainer." >&2
    exit 126
  fi
  if [ "$sub" = "reset" ]; then
    for arg in "$@"; do
      if [ "$arg" = "--hard" ]; then
        echo "KB-HARNESS BLOCKED: git reset --hard is disabled from autonomous agent runs." >&2
        exit 126
      fi
    done
  fi
  if [ "$sub" = "clean" ]; then
    for arg in "$@"; do
      case "$arg" in
        --force|-*f*)
          echo "KB-HARNESS BLOCKED: git clean -f is disabled from autonomous agent runs." >&2
          exit 126
          ;;
      esac
    done
  fi
fi

# Parallel chats: commands that change the index or working tree go through the shared gate
# (one at a time across chats; no sweeping up another chat's files). See core/harness/claims.py.
if [ -n "$GATE_SCRIPT" ]; then
  case "$sub" in
    add|am|apply|checkout|cherry-pick|commit|merge|mv|pull|rebase|reset|restore|revert|rm|stash|switch|tag|update-index)
      exec "$GATE_PY" -I "$GATE_SCRIPT" git "$REAL_GIT" "$@"
      ;;
  esac
fi

# Phase 4 fail-open tool-output filter for noisy git status/log/diff.
if [ -n "$FILTER_SCRIPT" ] && [ "${{KB_TOOL_FILTER:-1}}" != "0" ]; then
  case "$sub" in
    status|log|diff)
      exec "$FILTER_PY" -I "$FILTER_SCRIPT" shell git "$REAL_GIT" "$@"
      ;;
  esac
fi

exec "$REAL_GIT" "$@"
"""

_NEGATION_RE = re.compile(
    r"\b(not|don't|dont|do not|never|without|no|avoid|refuse|block|stop|disable|prevent)\b",
    re.I,
)
_EXPLICIT_PUSH_RE = re.compile(
    r"\b(you may push|go ahead and push|ok to push|okay to push|approved to push|authorized to push|please push(?: to (?:origin|remote))?)\b",
    re.I,
)


# The agent CLI process currently running for each harness session (the Command view reads it
# to show and stop that turn's process tree). Overwritten per turn; liveness is checked with ps.
RUNNING_PROCS: dict[str, int] = {}


def track_process(session_id: str, pid: int | None) -> None:
    if session_id and pid:
        RUNNING_PROCS[session_id] = int(pid)


@dataclasses.dataclass
class RunRequest:
    session_id: str
    prompt: str
    workspace_path: str
    kb_root: str
    mode: str = "edit"  # plan | edit | auto
    model: str = ""
    backend_session_id: str = ""
    write_scope: str = ""
    allow_push: bool = False
    binary_override: str | None = None
    agent_name: str = ""
    agent_aliases: list[str] = dataclasses.field(default_factory=list)
    voice_prompt: str = ""  # set for spoken turns: persona + "reply will be read aloud" directive
    # Parallel chats (claims.py): the shared claims directory, set for write turns when other
    # chats may write at the same time. Turns on the git gate, the Claude edit hook and a prompt note.
    parallel_dir: str = ""
    session_title: str = ""
    # Dynamic UI theme: agent can request a domain color through the injected `kb-theme` helper.
    theme_inbox_dir: str = ""
    theme_token: str = ""
    current_theme: str = ""
    # Pre-routed KB tool output (computed in Python by pre_router.py before spawning the agent).
    pre_routed_context: str = ""
    cleanup_note: str = ""  # what this chat's last turn left in the temp folders (disk_watchdog.leftovers)
    training_ok: bool = False  # the user approved this model, which may train on prompts, for this chat
    # Claude reports subagents' tokens only in a figure that grows over the whole CLI session: its
    # value after the previous turn, or None if unknown (then only the main agent is counted).
    usage_baseline: dict | None = None
    # Talking to agents while they work (agent_chats.py): where messages to subagents wait, and the way
    # into this turn's own agent. An adapter that reads `control` sets `control.ready`.
    agents_dir: str = ""
    control: "object | None" = None
    # Durable jobs (pi_jobs.py). `resume_job`: carry on the run this chat left instead of sending the prompt, first with
    # {"answer": {...}} or {"cancel": job id}. `drop_jobs`: end the jobs that wait for the user, then send the prompt.
    resume_job: dict | None = None
    drop_jobs: bool = False
    can_ask: bool = False  # the user can answer a waiting job in this chat; a delegated agent has nobody to ask


@dataclasses.dataclass
class StreamEvent:
    type: str  # delta | thinking | tool | status | session_id | error | done
    text: str = ""
    data: dict = dataclasses.field(default_factory=dict)

    def to_dict(self) -> dict:
        out = {"type": self.type}
        if self.text:
            out["text"] = self.text
        if self.data:
            out["data"] = self.data
        return out


class PushGuardEnv:
    """Context manager creating a read-only PATH-prepended `git` guardrail shim."""

    def __init__(self, allow_push: bool = False, extra_env: dict | None = None, req: "RunRequest | None" = None):
        self.allow_push = allow_push
        self.extra_env = dict(extra_env or {})
        self.parallel_dir = (req.parallel_dir if req else "") or ""
        if self.parallel_dir:
            self.extra_env.update(parallel_env(req))
        self.theme_inbox = (req.theme_inbox_dir if req else "") or ""
        self.theme_token = (req.theme_token if req else "") or ""
        self.session_id = (req.session_id if req else "") or ""
        self.kb_root = (req.kb_root if req else "") or ""
        self.current_theme = (req.current_theme if req else "") or ""
        self.workspace = (req.workspace_path if req else "") or ""
        self._tmpdir: str | None = None

    def __enter__(self) -> dict:
        env = dict(os.environ)
        env.update(self.extra_env)
        if self.workspace:
            # Setting a child's cwd doesn't change the PWD it inherits, and some CLIs (OpenCode)
            # trust PWD: they'd run in the server's folder, with the wrong AGENTS.md and paths.
            env["PWD"] = self.workspace
        if self.kb_root:
            env["KB_HARNESS_KB_ROOT"] = self.kb_root
        if self.theme_inbox and self.theme_token:
            env["KB_HARNESS_THEME_INBOX"] = self.theme_inbox
            env["KB_HARNESS_THEME_TOKEN"] = self.theme_token
            env["KB_HARNESS_SESSION_ID"] = self.session_id
            env["KB_HARNESS_CURRENT_THEME"] = self.current_theme
        real_git = shutil.which("git")
        if real_git or self.kb_root or (self.theme_inbox and self.theme_token):
            self._tmpdir = tempfile.mkdtemp(prefix="kb-git-guard-")
        is_win = sys.platform == "win32"

        def _write_shim(name: str, py_script: str, extra_args: list[str] | None = None) -> None:
            args = extra_args or []
            if is_win:
                shim = os.path.join(self._tmpdir, f"{name}.cmd")
                quoted = " ".join(f'"{a}"' for a in args)
                tail = f" {quoted}" if quoted else ""
                with open(shim, "w", encoding="utf-8", newline="\r\n") as fh:
                    fh.write(f'@echo off\r\n"{sys.executable}" -I "{py_script}"{tail} %*\r\n')
            else:
                shim = os.path.join(self._tmpdir, name)
                quoted = " ".join(shlex.quote(a) for a in args)
                tail = f" {quoted}" if quoted else ""
                with open(shim, "w", encoding="utf-8") as fh:
                    fh.write(
                        "#!/usr/bin/env bash\nset -eu\n"
                        f"exec {shlex.quote(sys.executable)} -I {shlex.quote(py_script)}{tail} \"$@\"\n"
                    )
                os.chmod(shim, stat.S_IRUSR | stat.S_IXUSR)

        if real_git:
            if is_win:
                shim_path = os.path.join(self._tmpdir, "git.cmd")
                allow_flag = "1" if self.allow_push else "0"
                with open(shim_path, "w", encoding="utf-8", newline="\r\n") as fh:
                    fh.write(
                        "@echo off\r\n"
                        f'if "{allow_flag}"=="0" (\r\n'
                        '  if /I "%~1"=="push" (\r\n'
                        '    echo [KB-HARNESS GUARDRAIL] Blocked destructive or remote git command: git %* 1>&2\r\n'
                        "    exit /b 126\r\n"
                        "  )\r\n"
                        ")\r\n"
                        f'"{real_git}" %*\r\n'
                    )
            else:
                shim_path = os.path.join(self._tmpdir, "git")
                use_filter = bool(os.path.isfile(TOOL_FILTER_SCRIPT) and env.get("KB_TOOL_FILTER", "1") != "0")
                with open(shim_path, "w", encoding="utf-8") as fh:
                    fh.write(
                        GIT_SHIM_TEMPLATE.format(
                            real_git=real_git,
                            allow_push_flag="1" if self.allow_push else "0",
                            gate_py=sys.executable if self.parallel_dir else "",
                            gate_script=CLAIMS_SCRIPT if self.parallel_dir else "",
                            filter_py=sys.executable if use_filter else "",
                            filter_script=TOOL_FILTER_SCRIPT if use_filter else "",
                        )
                    )
                # Read + execute for owner only (prevent casual self-edit without chmod).
                os.chmod(shim_path, stat.S_IRUSR | stat.S_IXUSR)
        if os.path.isfile(TOOL_FILTER_SCRIPT) and env.get("KB_TOOL_FILTER", "1") != "0":
            env["KB_HARNESS_PID"] = str(os.getpid())  # tells the filter which process is the agent
            for prog in ("ls", "pytest", "npm"):
                real_bin = shutil.which(prog)
                if not real_bin:
                    continue
                if not self._tmpdir:
                    self._tmpdir = tempfile.mkdtemp(prefix="kb-git-guard-")
                _write_shim(prog, TOOL_FILTER_SCRIPT, ["shell", prog, real_bin])
        if self.kb_root and os.path.isfile(KB_CLI_SCRIPT):
            _write_shim("kb-tool", KB_CLI_SCRIPT)
        if self.kb_root and os.path.isfile(TOOL_GUARD_SCRIPT) and env.get("KB_TOOL_GUARD", "1") != "0":
            for prog in ("rg", "grep", "find"):
                real_bin = shutil.which(prog)
                if not real_bin:
                    continue
                _write_shim(prog, TOOL_GUARD_SCRIPT, ["shell", prog, real_bin])
        if self.theme_inbox and self.theme_token:
            _write_shim("kb-theme", THEME_CLI)
        if self._tmpdir:
            env["PATH"] = f"{self._tmpdir}{os.pathsep}{env.get('PATH', '')}"
        return env

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._tmpdir:
            shutil.rmtree(self._tmpdir, ignore_errors=True)
            self._tmpdir = None


CLAIMS_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "claims.py")
THEME_CLI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "theme_cli.py")
KB_CLI_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kb_cli.py")
AGENT_INBOX_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agent_inbox_hook.py")
TOOL_GUARD_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tool_guard.py")
DISK_WATCHDOG_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "disk_watchdog.py")
TOOL_FILTER_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tool_filter.py")

KB_TOOL_PROMPT = (
    "[KB-HARNESS TOOLS] `kb-tool` is on PATH for codified KB queries and durable workflows "
    "(`kb-tool search <q> [--type wiki|skills]`, `kb-tool read <path> [--section H] [--meta-only]`, "
    "`kb-tool tasks [--status open|waiting]`, `kb-tool gate [--resume ID]`, `kb-tool journal list|show`). "
    "Raw grep/rg/find sweeps over `wiki/` or `skills/` are blocked in code — use `kb-tool` instead."
)

# For an adapter whose agent has the same things as tools of its own (pi-durable): those calls are durable jobs that
# survive a restart and can wait for the user, which a bash command can't.
NATIVE_TOOL_PROMPT = (
    "[KB-HARNESS TOOLS] Use your own tools for the knowledgebase and its jobs, never their `kb-tool` twins in bash: "
    "`kb_search`, `kb_read`, `kb_tasks`, `kb_recall`, `kb_gate`, `kb_journal`, `kb_schedule`, `kb_delegate`, `kb_colab`, `kb_review`. "
    "They run as durable jobs that survive a restart. "
    "Raw grep/rg/find sweeps over `wiki/` or `skills/` are blocked in code."
)
ASK_PROMPT = (
    " When you need the user's go-ahead in the middle of a job, call `kb_journal` with action `park`, `signal` and "
    "`prompt`: they get Approve and Decline, and you carry on with the answer."
)

THEME_PROMPT = (
    "[KB-HARNESS THEME] The UI accent color follows the task domain. When the task clearly shifts domain, run "
    "`kb-theme <theme-id>` to recolor every connected screen for this chat: core (default cyan; the "
    "knowledgebase itself, including its harness, tools and scripts, even when that work is coding; writing "
    "wiki/skills; or unclear), offensive_security (offensive security / red team / attacking, scanning, "
    "pentesting, or exploiting targets, red; aliases `offensive`, `security`), defensive_security (defensive "
    "security / blue team / hardening, detection, patching, or DFIR — not attacking targets, dark blue), "
    "engineering (green; software work outside the knowledgebase). "
    "Run `kb-theme --list` to see all themes, including any additional domains. Switch back to `core` for "
    "knowledgebase work or when unsure; otherwise leave the color on the current task's domain. This changes "
    "only the UI and is allowed in plan mode."
)

DELEGATE_COMMAND = (
    "run `kb-tool delegate --combo cheap --prompt \"...\"` (or use your native subagent tool / `kb_delegate` on Pi)"
)
DELEGATE_TOOL = "call your `kb_delegate` tool with `combo: \"cheap\"`"

DELEGATION_PROMPT = (
    "[KB-HARNESS DELEGATION] The user's rule replaces any instruction to start subagents only when asked: "
    "use subagents in ways that are efficient to the task at hand given the current context, judged by the "
    "delegate skill ({skill}). Efficiency mostly comes from the cheaper model: hand bounded jobs (reading "
    "many files or long logs to learn a little, mechanical edits, web lookups, spec'd code, a fresh check of "
    "finished work) to the cheapest model that can do them (Haiku for mechanical or tool-backed work, Sonnet "
    "otherwise, or the skill's free-model tools), and always name the model. To kick off a subagent from any "
    "harness (or route a bounded job through a cheaper/free combo), " + DELEGATE_COMMAND + ". Keep connected work, quick "
    "back-and-forth and anything a script can do yourself. Say which you chose, in one line."
)

PARALLEL_PROMPT = (
    "[KB-HARNESS PARALLEL] Other chats may be editing this workspace at the same time. Stage and commit "
    "only your own files, by path (`git add <file>`, then `git commit -m \"...\" -- <file>...`); never "
    "`git add -A`/`.`, `git commit -a`, `git stash`, `git checkout <branch>` or a bare `git reset`. "
    "Leave changes you didn't make alone, even if they look unfinished. If an edit or git command is "
    "refused because another chat holds the file or is writing, work on something else or wait, and tell the user."
)


def parallel_env(req: "RunRequest") -> dict:
    return {
        "KB_PARALLEL_DIR": req.parallel_dir,
        "KB_SESSION_ID": req.session_id,
        "KB_SESSION_TITLE": (req.session_title or "")[:80],
    }


def prompt_requests_push(prompt: str) -> bool:
    """Return True ONLY on unambiguous, non-negated push authorization."""
    text = (prompt or "").strip()
    if not text or "?" in text:
        return False
    m = _EXPLICIT_PUSH_RE.search(text)
    if not m:
        return False
    # Reject if any negation appears in the 40 chars preceding the match.
    prefix = text[max(0, m.start() - 40):m.start()]
    if _NEGATION_RE.search(prefix):
        return False
    return True


def safe_cli_token(value: str, field_name: str = "value") -> str:
    """Reject leading '-' in option arguments to prevent CLI flag injection."""
    v = (value or "").strip()
    if v.startswith("-"):
        raise ValueError(f"Invalid {field_name}: must not start with '-'")
    return v


MODEL_EFFORT_LEVELS = ("low", "medium", "high", "xhigh")
_EFFORT_SUFFIX_RE = re.compile(r"^(?P<base>.+?)[-:](?P<effort>low|medium|high|xhigh|max)$", re.I)


def split_model_effort(model: str) -> tuple[str, str | None]:
    """Split a KB Harness effort-suffixed model id into (base_model, effort_level)."""
    raw = (model or "").strip()
    m = _EFFORT_SUFFIX_RE.match(raw)
    if not m:
        return raw, None
    return m.group("base"), m.group("effort").lower()


def build_effective_prompt(req: RunRequest, native_tools: str = "") -> str:
    """The prompt with the harness's notes. `native_tools`: the tools note for an agent that has them itself."""
    prefix_parts = []
    if req.agent_name:
        alias_note = f" (also responds to: {', '.join(req.agent_aliases)})" if req.agent_aliases else ""
        prefix_parts.append(
            f'[KB-HARNESS IDENTITY] The user calls you "{req.agent_name}"{alias_note}. '
            f'Recognize "{req.agent_name}" as your name and wake-word at all times, regardless of underlying model.'
        )
    if not req.allow_push:
        prefix_parts.append(PUSH_GUARD_PROMPT)
    prefix_parts.append(disk_watchdog.turn_notice(disk_watchdog.status(
        disk_watchdog.watched_paths([req.workspace_path]), by="turn")))
    if req.cleanup_note:
        prefix_parts.append(req.cleanup_note)
    if req.voice_prompt:
        prefix_parts.append(req.voice_prompt)
    if req.theme_inbox_dir and req.theme_token:
        prefix_parts.append(THEME_PROMPT)
    if req.mode == "plan":
        prefix_parts.append("[KB-HARNESS MODE: PLAN] Read-only mode: do not modify files or run mutating commands.")
    if req.kb_root:
        prefix_parts.append(native_tools or KB_TOOL_PROMPT)
        note = DELEGATION_PROMPT.format(skill=os.path.join(req.kb_root, "core", "skills", "delegate", "SKILL.md"))
        prefix_parts.append(note.replace(DELEGATE_COMMAND, DELEGATE_TOOL) if native_tools else note)
    if req.parallel_dir and req.mode != "plan":
        prefix_parts.append(PARALLEL_PROMPT)
    if req.write_scope and req.mode != "plan":
        prefix_parts.append(f"[KB-HARNESS WRITE SCOPE] Confine file edits to: {req.write_scope}")
    if req.pre_routed_context:
        prefix_parts.append(req.pre_routed_context)
    if not prefix_parts:
        return req.prompt
    return "\n".join(prefix_parts) + "\n\n" + req.prompt


MAX_STEP_DETAIL = 1500
MAX_STEP_OUTPUT = 6000


def _clip(text: str, limit: int) -> str:
    text = text or ""
    return text if len(text) <= limit else text[:limit] + f"\n… [{len(text) - limit} more chars]"


def tool_step(step_id: str, name: str, params: dict | None, state: str = "active") -> StreamEvent:
    """Build a viewable/interactive `tool` StreamEvent from a tool name + its input.

    Adds `command` (shell tools → "Run in terminal") and `path` (file tools → "Open in
    editor") so the UI can offer actions. Works for Claude Code, OpenCode and Pi tool names.
    """
    p = params if isinstance(params, dict) else {}
    low = (name or "tool").lower()
    path = str(p.get("file_path") or p.get("filePath") or p.get("path") or p.get("notebook_path") or "")
    base_name = os.path.basename(path) if path else ""
    command = ""
    if low in ("bash", "shell", "run_command", "exec"):
        command = str(p.get("command") or p.get("cmd") or "")
        desc = str(p.get("description") or "")
        first = command.strip().splitlines()[0] if command.strip() else "shell command"
        label = f"Run: {desc or first[:70]}"
        detail = f"$ {command}"
    elif low in ("read", "view", "read_file"):
        label, detail = f"Read {base_name or 'file'}", path
    elif low in ("edit", "multiedit", "write", "patch", "notebookedit", "apply_patch"):
        verb = "Write" if low == "write" else "Edit"
        label, detail = f"{verb} {base_name or 'file'}", path
    elif low in ("grep", "glob", "find", "ls", "list"):
        pat = str(p.get("pattern") or p.get("query") or p.get("path") or "")
        label = f"{name}: {pat[:60]}"
        detail = "\n".join(f"{k}: {v}" for k, v in p.items())
    elif low in ("task", "agent"):
        label = f"Subagent: {p.get('description') or p.get('subagent_type') or 'task'}"
        detail = str(p.get("prompt") or "")
    elif low in ("webfetch", "websearch", "fetch"):
        label = f"{name}: {str(p.get('url') or p.get('query') or '')[:70]}"
        detail = json.dumps(p, indent=2)
    else:
        label = name + (f" {base_name}" if base_name else "")
        detail = json.dumps(p, indent=2, default=str) if p else ""
    data = {"id": step_id, "name": name, "label": label, "state": state, "detail": _clip(detail, MAX_STEP_DETAIL)}
    if command:
        data["command"] = command
        if p.get("run_in_background"):
            data["background"] = True
        if p.get("workdir") or p.get("cwd"):
            data["cwd"] = str(p.get("workdir") or p.get("cwd"))
    if low in ("task", "agent"):
        # Which model and agent type a subagent runs on (the Command view shows it).
        for k_in, k_out in (("model", "agent_model"), ("subagent_type", "agent_type"), ("run_in_background", "background")):
            if p.get(k_in):
                data[k_out] = p.get(k_in)
    if path:
        data["path"] = path
    return StreamEvent(type="tool", text=label, data=data)


def tool_result_text(content) -> str:
    """Flatten a tool_result `content` (str or list of blocks) to text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for blk in content:
            if isinstance(blk, dict):
                if blk.get("type") == "text":
                    parts.append(str(blk.get("text") or ""))
                elif blk.get("type") == "image":
                    parts.append("[image]")
            elif isinstance(blk, str):
                parts.append(blk)
        return "\n".join(parts)
    return "" if content is None else str(content)


async def drain_stderr(stream: asyncio.StreamReader | None) -> str:
    """Concurrently drain subprocess stderr into a bounded buffer to prevent pipe deadlocks."""
    if stream is None:
        return ""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await stream.read(4096)
        if not chunk:
            break
        if total < MAX_STDERR_BYTES:
            keep = chunk[: MAX_STDERR_BYTES - total]
            chunks.append(keep)
            total += len(keep)
    return b"".join(chunks).decode("utf-8", errors="replace").strip()


async def watch_cancel_with_kill(
    proc: asyncio.subprocess.Process,
    cancel_event: asyncio.Event,
    on_abort=None,
) -> None:
    """Wait for cancel_event, attempt graceful stop, then escalate to SIGKILL after 2s."""
    await cancel_event.wait()
    if proc.returncode is not None:
        return
    if on_abort is not None:
        try:
            await on_abort()
        except Exception:
            pass
        await asyncio.sleep(0.3)
    if proc.returncode is None:
        try:
            proc.terminate()
        except ProcessLookupError:
            return
    try:
        await asyncio.wait_for(proc.wait(), timeout=2.0)
    except asyncio.TimeoutError:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass


class BaseAdapter(abc.ABC):
    id: str = ""
    display_name: str = ""
    description: str = ""

    @abc.abstractmethod
    def detect(self, override_path: str | None = None) -> dict:
        """Return {'available': bool, 'binary': str|None, 'version': str, 'models': list[dict]}."""

    def may_train(self, model: str) -> bool:
        """True if the provider may train on what this model is sent. The harness then asks the user
        to approve it before a chat's first turn on it, and `stream` must refuse without
        `req.training_ok`."""
        return False

    def get_quota(self, override_path: str | None = None) -> dict:
        """Return live usage-window / auth readiness info for this adapter.

        Default implementation reports runtime-tracked readiness with no static bucket limits.
        Adapters with CLI quota commands (like `agy usage --json`) override this.
        """
        return {
            "adapter": self.id,
            "source": "runtime",
            "auth_ready": True,
            "plan": "",
            "buckets": [],
            "model_quota": {},
        }

    @abc.abstractmethod
    async def stream(
        self,
        req: RunRequest,
        cancel_event: asyncio.Event,
    ) -> AsyncIterator[StreamEvent]:
        """Run one turn and yield StreamEvent items."""
        if False:  # pragma: no cover
            yield StreamEvent(type="done")
