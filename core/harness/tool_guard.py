#!/usr/bin/env python3
"""Code-enforced KB tool guard across all sub-harnesses.

Prevents sub-harnesses from doing broad raw `grep`/`rg`/`find`/`Glob`/`Grep`
sweeps over `wiki/` or `skills/` when `kb-tool` should be used instead.
Targeted single-file reads and all searches in `core/` or outside the KB repo
remain allowed.

Modes:
  1. `tool_guard.py hook`
     Reads a hook JSON payload from stdin (Claude PreToolUse, Gemini BeforeTool,
     OpenCode plugin, Pi extension). Exits 0 if allowed, exits 2 with the exact
     `kb-tool` replacement printed to stderr if blocked.
     No-op (exit 0) unless `KB_HARNESS_KB_ROOT` is set and `KB_TOOL_GUARD != "0"`.

  2. `tool_guard.py shell <tool_name> <real_binary> [args...]`
     Used by PATH-prepended shims (`rg`, `grep`, `find`) inside `PushGuardEnv`
     so harnesses without local hook APIs (e.g. `agy`) and shell subcommands
     follow the exact same rule. If allowed, `os.execv`s `<real_binary>`.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

SEARCH_TOOLS = {
    "grep", "glob", "find", "grep_search", "find_by_name",
    "search_files", "list_dir", "ls", "ripgrep", "rg",
}
SHELL_TOOLS = {"bash", "shell", "run_command", "terminal", "execute_command"}
SHELL_SWEEP_BINS = {"grep", "egrep", "fgrep", "rg", "find"}
READONLY_INSPECT_BINS = {"grep", "egrep", "fgrep", "rg", "sed", "awk", "cat", "head", "tail", "less", "more", "git", "wc", "ls", "stat"}
GUARDED_KB_TOP = ("wiki", "skills")

SELF_RESTART_MSG = (
    "KB-HARNESS TOOL GUARD: Don't restart or kill the live KB Harness server from inside "
    "a running agent turn (it cancels this turn and interrupts other chats). Finish your "
    "edits/tests and ask the maintainer to click Restart in the UI or run `/restart`."
)


def _norm_kb_root() -> Path | None:
    raw = os.environ.get("KB_HARNESS_KB_ROOT", "").strip()
    if not raw or os.environ.get("KB_TOOL_GUARD", "1").strip() == "0":
        return None
    try:
        return Path(raw).expanduser().resolve()
    except OSError:
        return None


def _targets_guarded_kb_dir(path_str: str, cwd: str, kb_root: Path) -> str | None:
    """Return 'wiki' or 'skills' if `path_str` is (or sits inside) `<kb_root>/wiki` or `<kb_root>/skills`."""
    if not path_str:
        return None
    cleaned = path_str.strip().strip("\"'")
    if not cleaned or cleaned.startswith("-"):
        return None
    # Strip trailing glob segments so `wiki/**/*.md` resolves to `wiki`.
    for glob_ch in ("*", "?", "["):
        idx = cleaned.find(glob_ch)
        if idx >= 0:
            cleaned = cleaned[:idx].rstrip("/") or "."
    try:
        p = Path(cleaned)
        if not p.is_absolute():
            p = Path(cwd or os.getcwd()) / p
        resolved = p.resolve()
        rel = resolved.relative_to(kb_root).as_posix()
    except (OSError, ValueError):
        return None
    top = rel.split("/", 1)[0]
    if top in GUARDED_KB_TOP:
        # Allow a targeted check on a single specific markdown file? Only directories/globs are sweeps.
        if resolved.is_file():
            return None
        return top
    return None


def _suggest_cmd(kind: str, query: str = "") -> str:
    q = (query or "<query>").replace('"', "'")[:60]
    return f'kb-tool search "{q}" --type {kind}'


def check_tool_call(tool_name: str, tool_input: dict, cwd: str, kb_root: Path) -> str | None:
    """Return a block reason string if the call should be blocked, else None."""
    tlow = (tool_name or "").strip().lower()
    inp = tool_input if isinstance(tool_input, dict) else {}

    if tlow in SEARCH_TOOLS:
        candidates = [
            inp.get("path"),
            inp.get("SearchPath"),
            inp.get("SearchDirectory"),
            inp.get("directory"),
            inp.get("dir"),
            inp.get("pattern"),
            inp.get("Pattern"),
            inp.get("glob"),
        ]
        query = str(inp.get("pattern") or inp.get("Query") or inp.get("query") or "")
        for c in candidates:
            if not isinstance(c, str) or not c.strip():
                continue
            hit = _targets_guarded_kb_dir(c, cwd, kb_root)
            if hit:
                return (
                    f"KB-HARNESS TOOL GUARD: Don't sweep `{hit}/` with raw `{tool_name}`. "
                    f"Use `{_suggest_cmd(hit, query)}` or `kb-tool read <path> --section <Heading>` instead."
                )
        return None

    if tlow in SHELL_TOOLS:
        cmd_str = str(inp.get("command") or inp.get("CommandLine") or inp.get("cmd") or "")
        if not cmd_str:
            return None
        return check_shell_command(cmd_str, cwd, kb_root)

    return None


def _check_self_restart(cmd_str: str) -> str | None:
    """Block commands that restart or kill the live KB Harness server from inside a turn."""
    low = cmd_str.lower()
    # Direct service-manager restarts targeting the KB Harness daemon
    if re.search(r"\blaunchctl\b.*\b(kickstart|stop|unload|bootout|kill)\b.*\bcom\.kb\.harness\b", low, re.S):
        return SELF_RESTART_MSG
    if re.search(r"\bsystemctl\b.*\b(restart|stop|reload|kill)\b.*\bkb[-_]?harness\b", low, re.S):
        return SELF_RESTART_MSG
    # Direct kill / pkill targeting the live harness server or its server.pid
    if re.search(r"\b(pkill|killall)\b.*core\.harness\.server", low):
        return SELF_RESTART_MSG
    if re.search(r"\bkill\b.*(kb-harness/server\.pid|server\.pid\b)", low):
        return SELF_RESTART_MSG
    # Calling POST /api/system/restart on the live harness (allow read-only grep/sed/git inspection)
    if "/api/system/restart" in low:
        segments = re.split(r"\s*(?:&&|\|\||;|\|)\s*", cmd_str)
        for seg in segments:
            seg_s = seg.strip()
            if "/api/system/restart" not in seg_s.lower():
                continue
            try:
                toks = shlex.split(seg_s)
            except ValueError:
                toks = seg_s.split()
            idx = 0
            while idx < len(toks) and "=" in toks[idx] and not toks[idx].startswith("-"):
                idx += 1
            prog = os.path.basename(toks[idx]).lower() if idx < len(toks) else ""
            if prog in READONLY_INSPECT_BINS:
                continue
            return SELF_RESTART_MSG
    return None


def check_shell_command(cmd_str: str, cwd: str, kb_root: Path) -> str | None:
    """Inspect a shell command line for raw `grep`/`rg`/`find` sweeps over `wiki/` or `skills/`
    and for commands that would restart or kill the live KB Harness server mid-turn."""
    restart_blk = _check_self_restart(cmd_str)
    if restart_blk:
        return restart_blk
    # Split chained commands on &&, ||, ;, |
    segments = re.split(r"\s*(?:&&|\|\||;|\|)\s*", cmd_str)
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        if not tokens:
            continue
        # Skip leading env assignments (FOO=bar rg ...)
        idx = 0
        while idx < len(tokens) and "=" in tokens[idx] and not tokens[idx].startswith("-"):
            idx += 1
        if idx >= len(tokens):
            continue
        prog = os.path.basename(tokens[idx]).lower()
        if prog not in SHELL_SWEEP_BINS:
            continue
        args = tokens[idx + 1 :]
        reason = check_shell_bin_args(prog, args, cwd, kb_root)
        if reason:
            return reason
    return None


def check_shell_bin_args(prog: str, args: list[str], cwd: str, kb_root: Path) -> str | None:
    """Check argv of `grep`/`rg`/`find` against `<kb_root>/wiki` and `<kb_root>/skills`."""
    non_flags = [a for a in args if a and not a.startswith("-")]
    query_hint = non_flags[0] if (prog in ("grep", "egrep", "fgrep", "rg") and len(non_flags) >= 2) else ""
    for tok in non_flags:
        hit = _targets_guarded_kb_dir(tok, cwd, kb_root)
        if hit:
            return (
                f"KB-HARNESS TOOL GUARD: Don't sweep `{hit}/` with raw `{prog}`. "
                f"Use `{_suggest_cmd(hit, query_hint)}` or `kb-tool read <path> --section <Heading>` instead."
            )
    # Also catch `rg <pattern>` run directly with cwd inside wiki/ or skills/ and no explicit path
    if prog in ("grep", "egrep", "fgrep", "rg", "find"):
        cwd_hit = _targets_guarded_kb_dir(".", cwd, kb_root)
        if cwd_hit:
            return (
                f"KB-HARNESS TOOL GUARD: Don't sweep `{cwd_hit}/` with raw `{prog}`. "
                f"Use `{_suggest_cmd(cwd_hit, non_flags[0] if non_flags else '')}` instead."
            )
    return None


def _run_hook() -> int:
    kb_root = _norm_kb_root()
    if kb_root is None:
        return 0
    raw = sys.stdin.read()
    if not raw.strip():
        return 0
    try:
        payload = json.loads(raw)
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    tool_name = str(payload.get("tool_name") or payload.get("tool") or payload.get("name") or "")
    tool_input = payload.get("tool_input") or payload.get("input") or payload.get("args") or {}
    cwd = str(payload.get("cwd") or os.getcwd())
    reason = check_tool_call(tool_name, tool_input, cwd, kb_root)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


def _run_shell_shim(argv: list[str]) -> int:
    if len(argv) < 2:
        return 2
    prog, real_bin, *rest = argv
    kb_root = _norm_kb_root()
    if kb_root is not None:
        reason = check_shell_bin_args(prog, rest, os.getcwd(), kb_root)
        if reason:
            print(reason, file=sys.stderr)
            return 126
    os.execv(real_bin, [real_bin, *rest])
    return 0  # unreachable


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        return 0
    if args[0] == "hook":
        return _run_hook()
    if args[0] == "shell":
        return _run_shell_shim(args[1:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
