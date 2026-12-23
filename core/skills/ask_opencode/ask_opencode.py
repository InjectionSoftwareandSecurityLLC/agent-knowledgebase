#!/usr/bin/env python3
"""Delegate a coding task to OpenCode's free models and return a compact result.

Usage:
  ask_opencode.py [options] PROMPT
  ask_opencode.py [options] --prompt-file PATH
  echo "prompt" | ask_opencode.py [options] -

Options:
  -m, --model MODEL       Model (default: $ASK_OPENCODE_MODEL or opencode/deepseek-v4.1-flash-free, zero-retention)
  -C, --dir DIR           Working directory (default: cwd)
  --mode {edit,plan}      edit (default, --auto) or plan (read-only, --agent plan)
  -f, --file PATH         File to pass through to opencode (repeatable)
  --session ID            Continue an existing opencode session
  --timeout SECS          Timeout in seconds (default: 900)
  --log PATH              Raw JSONL event log path (default: $TMPDIR/ask_opencode/<ts>.jsonl)
  --detach                Start in background; print "PID <pid> LOG <path>" and exit
  --summarize LOG         Parse an existing log and print the summary
  --brief / --no-brief    Prefix scoped-task instructions (default: on)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# Zero-retention free model per https://opencode.ai/docs/zen/ (Privacy). Big Pickle and other
# free models "may" train on prompts — use them for public material only.
DEFAULT_MODEL = os.environ.get("ASK_OPENCODE_MODEL", "opencode/deepseek-v4.1-flash-free")


NO_TRAINING = ("opencode/deepseek-v4.1-flash-free", "opencode/hy4-flash-free")


def needs_approval(model: str) -> bool:
    """In a harness chat, only the user may approve a model that may train on what it is sent."""
    return bool(os.environ.get("KB_HARNESS_KB_ROOT")) and model.startswith("opencode/") and model not in NO_TRAINING


def child_env(workdir: str | None = None) -> dict[str, str]:
    """Run OpenCode with no inherited CLAUDE.md / AGENTS.md: the brief is the whole context.

    Without these, OpenCode loads ~/.claude/CLAUDE.md and the repo AGENTS.md, follows the
    session-start rule and reads private files (core/state.md, core/tasks.md).
    """
    env = dict(os.environ)
    env["OPENCODE_DISABLE_CLAUDE_CODE"] = "1"  # also drops the skill list (~40k tokens per request)
    env["OPENCODE_DISABLE_CLAUDE_CODE_PROMPT"] = "1"
    env["OPENCODE_DISABLE_PROJECT_CONFIG"] = "1"
    env["PWD"] = os.path.abspath(workdir or os.getcwd())  # OpenCode trusts PWD over its real cwd
    return env
DEFAULT_TIMEOUT = 900
BRIEF_PREFIX = (
    "Scoped task from a lead agent. Skip session-start rituals; do not read "
    "core/state.md, core/tasks.md or drafts; do not commit or push. Do only "
    "what is asked, then reply with a short summary of what you changed."
)


def eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def find_opencode() -> str | None:
    path = shutil.which("opencode")
    if path:
        return path
    fallback = "/opt/homebrew/bin/opencode"
    if os.path.isfile(fallback) and os.access(fallback, os.X_OK):
        return fallback
    return None


def default_log_path() -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = Path(os.environ.get("TMPDIR", tempfile.gettempdir())) / "ask_opencode"
    return base / f"{ts}.jsonl"


def read_prompt(args: argparse.Namespace) -> str:
    prompt = args.prompt
    if args.prompt_file:
        if prompt is not None:
            raise ValueError("Use PROMPT or --prompt-file, not both")
        return Path(args.prompt_file).read_text(encoding="utf-8")
    if prompt == "-":
        return sys.stdin.read()
    if prompt is None:
        if not sys.stdin.isatty():
            return sys.stdin.read()
        raise ValueError("Missing PROMPT (or use --prompt-file / stdin)")
    return prompt


def apply_brief(prompt: str, enabled: bool) -> str:
    prompt = prompt.strip()
    if not enabled:
        return prompt
    if not prompt:
        return BRIEF_PREFIX
    return BRIEF_PREFIX + "\n\n" + prompt


def parse_jsonl_lines(lines: list[str]) -> list[dict]:
    events: list[dict] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            events.append(obj)
    return events


def load_log(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return parse_jsonl_lines(text.splitlines())


def _stringify_error(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("message", "error", "detail", "text"):
            v = value.get(key)
            if isinstance(v, str) and v.strip():
                return v
        return json.dumps(value, ensure_ascii=False)
    if value is None:
        return "unknown error"
    return str(value)


def summarize_events(events: list[dict], model_arg: str | None = None) -> dict:
    session_id = ""
    text_parts: list[str] = []
    texts_after_last_tool: list[str] = []
    saw_tool = False
    tool_uses = 0
    tool_errors = 0
    files: list[str] = []
    seen_files: set[str] = set()
    tokens_total = 0
    cost_total = 0.0
    errors: list[str] = []
    last_finish_reason: str | None = None

    for ev in events:
        etype = ev.get("type")
        session_id = ev.get("sessionID") or session_id
        part = ev.get("part") if isinstance(ev.get("part"), dict) else {}

        if etype == "text":
            text = part.get("text")
            if isinstance(text, str) and text:
                text_parts.append(text)
                if saw_tool:
                    texts_after_last_tool.append(text)
        elif etype == "tool_use":
            saw_tool = True
            texts_after_last_tool = []
            tool_uses += 1
            state = part.get("state") if isinstance(part.get("state"), dict) else {}
            if state.get("status") == "error":
                tool_errors += 1
            tool_name = part.get("tool")
            inp = state.get("input") if isinstance(state.get("input"), dict) else {}
            if tool_name in {"edit", "write", "patch"}:
                fp = inp.get("filePath")
                if isinstance(fp, str) and fp and fp not in seen_files:
                    seen_files.add(fp)
                    files.append(fp)
        elif etype == "step_finish":
            reason = part.get("reason")
            if isinstance(reason, str):
                last_finish_reason = reason
            tokens = part.get("tokens")
            if isinstance(tokens, dict):
                total = tokens.get("total")
                if isinstance(total, (int, float)):
                    tokens_total += int(total)
            cost = part.get("cost")
            if isinstance(cost, (int, float)):
                cost_total += float(cost)
        elif etype == "error":
            err = ev.get("error")
            if err is None:
                err = part.get("error") or part.get("message") or ev
            errors.append(_stringify_error(err))

    final_text = "".join(texts_after_last_tool) if saw_tool else "".join(text_parts)
    final_text = final_text.strip()
    if not final_text and text_parts:
        final_text = text_parts[-1].strip()

    return {
        "session_id": session_id or "(unknown)",
        "model": model_arg or DEFAULT_MODEL,
        "tokens_total": tokens_total,
        "cost_total": cost_total,
        "tool_uses": tool_uses,
        "tool_errors": tool_errors,
        "files": files,
        "final_text": final_text or "(no assistant text)",
        "errors": errors,
        "last_finish_reason": last_finish_reason,
    }


def format_summary(summary: dict, running: bool = False) -> str:
    lines: list[str] = []
    if running:
        lines.append("status: running")
    lines.append(f"session: {summary['session_id']}")
    cost_s = f"{summary['cost_total']:g}"
    lines.append(
        f"model: {summary['model']}   tokens: {summary['tokens_total']}   cost: {cost_s}"
    )
    lines.append(f"tools: {summary['tool_uses']} ({summary['tool_errors']} errors)")
    files = summary["files"]
    lines.append("files touched: " + (", ".join(files) if files else "none"))
    lines.append("---")
    lines.append(summary["final_text"])
    if summary["errors"]:
        lines.append("---")
        lines.append("errors:")
        for err in summary["errors"]:
            lines.append(f"- {err}")
    return "\n".join(lines)


def is_running_summary(events: list[dict]) -> bool:
    if not events:
        return True
    last = events[-1]
    if last.get("type") == "step_finish":
        part = last.get("part") if isinstance(last.get("part"), dict) else {}
        return part.get("reason") != "stop"
    return True


def cmd_summarize(log_path: Path, model: str | None = None) -> int:
    try:
        events = load_log(log_path)
    except FileNotFoundError:
        eprint(f"ERROR: log not found: {log_path}")
        return 2
    summary = summarize_events(events, model_arg=model)
    running = is_running_summary(events)
    print(format_summary(summary, running=running))
    if summary["errors"]:
        return 1
    return 0


def build_command(args: argparse.Namespace, prompt: str) -> list[str]:
    opencode = find_opencode()
    if not opencode:
        raise FileNotFoundError(
            "opencode binary not found (tried PATH and /opt/homebrew/bin/opencode)"
        )
    cmd = [opencode, "run", "--pure", "--format", "json", "-m", args.model]
    if args.mode == "plan":
        cmd += ["--agent", "plan"]
    else:
        cmd += ["--auto"]
    if args.session:
        cmd += ["--session", args.session]
    for f in args.file:
        cmd += ["-f", f]
    cmd.append(" " + prompt if prompt.startswith("-") else prompt)
    return cmd


def ensure_log_path(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def run_opencode(args: argparse.Namespace, prompt: str) -> int:
    try:
        cmd = build_command(args, prompt)
    except FileNotFoundError as exc:
        eprint(f"ERROR: {exc}")
        return 2

    log_path = ensure_log_path(Path(args.log) if args.log else default_log_path())
    log_f = open(log_path, "a", encoding="utf-8")

    if args.detach:
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=args.dir,
                stdin=subprocess.DEVNULL,
                stdout=log_f,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env=child_env(args.dir),
                text=True,
            )
        except OSError as exc:
            log_f.close()
            eprint(f"ERROR: failed to start opencode: {exc}")
            return 1
        # Don't wait; detach.
        print(f"PID {proc.pid} LOG {log_path}")
        log_f.close()
        return 0

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=args.dir,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=child_env(args.dir),
            text=True,
            bufsize=1,
        )
    except OSError as exc:
        log_f.close()
        eprint(f"ERROR: failed to start opencode: {exc}")
        return 1

    timed_out = False
    try:
        assert proc.stdout is not None
        deadline = time.monotonic() + args.timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                break
            # readline with poll-like timeout via select
            line = None
            try:
                # use a small wait loop to honor timeout without blocking forever
                import select
                rlist, _, _ = select.select([proc.stdout], [], [], min(0.5, remaining))
                if rlist:
                    line = proc.stdout.readline()
                    if line == "":
                        if proc.poll() is not None:
                            break
                        continue
                else:
                    if proc.poll() is not None:
                        # drain remaining
                        rest = proc.stdout.read()
                        if rest:
                            log_f.write(rest)
                            log_f.flush()
                        break
                    continue
            except Exception:
                # fallback: blocking readline (should be rare)
                line = proc.stdout.readline()
                if line == "":
                    if proc.poll() is not None:
                        break
                    continue
            if line:
                log_f.write(line)
                log_f.flush()
        if timed_out:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            proc.wait(timeout=5)
    except KeyboardInterrupt:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass
        raise
    finally:
        try:
            if proc.stdout:
                # drain any buffered output
                leftover = proc.stdout.read()
                if leftover:
                    log_f.write(leftover)
                    log_f.flush()
        except Exception:
            pass
        log_f.close()

    events = load_log(log_path)
    summary = summarize_events(events, model_arg=args.model)
    if timed_out:
        summary["errors"].append(f"timeout after {args.timeout}s (process group killed)")
        print(format_summary(summary, running=False))
        return 4

    rc = proc.returncode if proc.returncode is not None else 1
    print(format_summary(summary, running=False))
    if summary["errors"] or rc != 0:
        if rc != 0 and not summary["errors"]:
            eprint(f"ERROR: opencode exited with code {rc}")
        return 1
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Delegate a coding task to OpenCode and return a compact summary.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("prompt", nargs="?", help="Prompt text, or '-' to read from stdin")
    p.add_argument("--prompt-file", help="Read prompt from file")
    p.add_argument("-m", "--model", default=DEFAULT_MODEL, help=f"Model (default: {DEFAULT_MODEL})")
    p.add_argument("-C", "--dir", default=os.getcwd(), help="Working directory (default: cwd)")
    p.add_argument("--mode", choices=["edit", "plan"], default="edit", help="Run mode (default: edit)")
    p.add_argument("-f", "--file", action="append", default=[], help="File to pass to opencode (repeatable)")
    p.add_argument("--session", help="Continue an existing session ID")
    p.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help=f"Timeout in seconds (default: {DEFAULT_TIMEOUT})")
    p.add_argument("--log", help="Path to raw JSONL log")
    p.add_argument("--detach", action="store_true", help="Run in background and return PID/LOG")
    p.add_argument("--summarize", metavar="LOG", help="Summarize an existing log and exit")
    brief = p.add_mutually_exclusive_group()
    brief.add_argument("--brief", dest="brief", action="store_true", default=True, help="Prefix scoped-task brief (default)")
    brief.add_argument("--no-brief", dest="brief", action="store_false", help="Do not prefix scoped-task brief")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])

    if args.summarize:
        return cmd_summarize(Path(args.summarize), model=args.model)
    if needs_approval(args.model):
        eprint(f"{args.model} may train on what it is sent. Only the user can approve that: open a harness chat on it.")
        return 2

    try:
        prompt = read_prompt(args)
    except (ValueError, OSError) as exc:
        eprint(f"ERROR: {exc}")
        return 2

    prompt = apply_brief(prompt, args.brief)
    if not prompt.strip():
        eprint("ERROR: prompt is empty")
        return 2

    if not os.path.isdir(args.dir):
        eprint(f"ERROR: working directory does not exist: {args.dir}")
        return 2
    for f in args.file:
        if not os.path.exists(f):
            eprint(f"ERROR: file not found: {f}")
            return 2

    return run_opencode(args, prompt)


if __name__ == "__main__":
    raise SystemExit(main())
