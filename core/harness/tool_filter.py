#!/usr/bin/env python3
"""Fail-open tool-output filtering for noisy commands (Phase 4).

Allowlist only:
  - `git status`, `git log`, `git diff` (skips machine flags like `--porcelain`, `-z`)
  - `ls -R` / `ls --recursive`
  - `pytest` / `python -m pytest` / `python -m unittest`
  - `npm install` / `npm ci`

Guarantees:
  - Small output (<= 40 lines and <= 8,000 chars) passes through untouched.
  - Any filter error or output that grows passes the original through unchanged.
  - Full output is saved privately under `~/.config/kb-harness/filtered_output/` (0600)
    and referenced on the final line of the shortened output.
  - Only what the agent itself reads is shortened. Output sent to a file or another program
    (`git diff > x.patch`, `git diff | grep`, a script's subprocess) passes through whole.
  - `KB_TOOL_FILTER=0` disables filtering completely.
  - Non-allowlisted invocations `os.execv` the real binary immediately (zero overhead).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import secrets
import shlex
import stat
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

DEFAULT_MIN_LINES = 40
DEFAULT_MIN_CHARS = 8000
DEFAULT_OUTPUT_DIR = Path.home() / ".config" / "kb-harness" / "filtered_output"


def is_enabled(env: dict[str, str] | None = None) -> bool:
    src = os.environ if env is None else env
    return src.get("KB_TOOL_FILTER", "1").strip() != "0"


def _output_dir(env: dict[str, str] | None = None) -> Path:
    src = os.environ if env is None else env
    raw = src.get("KB_TOOL_FILTER_DIR", "").strip()
    return Path(raw).expanduser() if raw else DEFAULT_OUTPUT_DIR


def _thresholds(env: dict[str, str] | None = None) -> tuple[int, int]:
    src = os.environ if env is None else env
    try:
        min_lines = max(1, int(src.get("KB_TOOL_FILTER_MIN_LINES", DEFAULT_MIN_LINES)))
    except ValueError:
        min_lines = DEFAULT_MIN_LINES
    try:
        min_chars = max(100, int(src.get("KB_TOOL_FILTER_MIN_CHARS", DEFAULT_MIN_CHARS)))
    except ValueError:
        min_chars = DEFAULT_MIN_CHARS
    return min_lines, min_chars


def classify_command(prog: str, args: list[str]) -> str | None:
    """Return a filter kind if `(prog, args)` is in the allowlist, else None."""
    base = os.path.basename(prog or "").lower()
    if base == "git":
        sub = ""
        skip_next = False
        for a in args:
            if skip_next:
                skip_next = False
                continue
            if not sub:
                if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"):
                    skip_next = True
                    continue
                if a.startswith("-"):
                    continue
                sub = a
                break
        if sub == "status":
            if any(a.startswith("--porcelain") or a in ("-z", "--short", "-s") for a in args):
                return None
            return "git_status"
        if sub == "log":
            if any(a.startswith("--format") or a.startswith("--pretty=format:") or a == "-z" for a in args):
                return None
            return "git_log"
        if sub == "diff":
            if any(a in ("--stat", "--numstat", "--shortstat", "--name-only", "--name-status", "-z") for a in args):
                return None
            return "git_diff"
        return None

    if base == "ls":
        for a in args:
            if a == "--recursive":
                return "ls_recursive"
            if a.startswith("-") and not a.startswith("--") and "R" in a[1:]:
                return "ls_recursive"
        return None

    if base in ("pytest", "py.test"):
        return "pytest"

    if base in ("python", "python3") or base.startswith("python3."):
        for i, a in enumerate(args):
            if a == "-m" and i + 1 < len(args):
                mod = args[i + 1].lower()
                if mod == "pytest":
                    return "pytest"
                if mod == "unittest":
                    return "unittest"
        return None

    if base == "npm":
        non_flags = [a for a in args if a and not a.startswith("-")]
        if non_flags and non_flags[0] in ("install", "i", "ci", "add"):
            return "npm_install"
        return None

    return None


def classify_shell_line(cmd_str: str) -> str | None:
    """Classify a shell command string (used by Pi's tool_result hook)."""
    s = (cmd_str or "").strip()
    if not s:
        return None
    # Inspect the last simple command in a chain (e.g. `cd foo && pytest`)
    parts = re.split(r"\s*(?:&&|\|\||;)\s*", s)
    for seg in reversed(parts):
        seg = seg.strip()
        if not seg or "|" in seg:
            continue
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        idx = 0
        while idx < len(tokens) and "=" in tokens[idx] and not tokens[idx].startswith("-"):
            idx += 1
        if idx >= len(tokens):
            continue
        kind = classify_command(tokens[idx], tokens[idx + 1 :])
        if kind:
            return kind
    return None


# ---- Per-command deterministic filters ----

def _filter_git_status(text: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    section_items: list[str] = []
    in_list = False

    def flush() -> None:
        nonlocal section_items
        if not section_items:
            return
        if len(section_items) <= 15:
            out.extend(section_items)
        else:
            out.extend(section_items[:12])
            out.append(f"\t... (+{len(section_items) - 12} more entries)")
        section_items = []

    for ln in lines:
        if ln.startswith("\t"):
            in_list = True
            section_items.append(ln)
        else:
            if in_list:
                flush()
                in_list = False
            out.append(ln)
    flush()
    return "\n".join(out)


def _filter_git_log(text: str) -> str:
    lines = text.splitlines()
    # Compact full commit blocks into one-line summaries if standard `commit <hash>` format
    if any(ln.startswith("commit ") for ln in lines[:5]):
        entries: list[str] = []
        cur_hash = ""
        cur_date = ""
        cur_subj = ""
        for ln in lines:
            if ln.startswith("commit "):
                if cur_hash:
                    entries.append(f"{cur_hash[:10]} {cur_date} {cur_subj}".strip())
                cur_hash = ln.split()[1] if len(ln.split()) > 1 else ""
                cur_date = ""
                cur_subj = ""
            elif ln.startswith("Date:"):
                cur_date = ln[5:].strip()[:16]
            elif ln.startswith("    ") and not cur_subj and ln.strip():
                cur_subj = ln.strip()[:120]
        if cur_hash:
            entries.append(f"{cur_hash[:10]} {cur_date} {cur_subj}".strip())
        if entries:
            head = entries[:30]
            if len(entries) > 30:
                head.append(f"... (+{len(entries) - 30} more commits)")
            return "\n".join(head)
    # Already oneline-ish: keep head + tail
    if len(lines) > 35:
        return "\n".join(lines[:25] + [f"... ({len(lines) - 30} commits omitted) ..."] + lines[-5:])
    return text


def _filter_git_diff(text: str) -> str:
    lines = text.splitlines()
    files: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for ln in lines:
        if ln.startswith("diff --git "):
            if cur:
                files.append(cur)
            parts = ln.split()
            fname = parts[-1][2:] if len(parts) >= 4 and parts[-1].startswith("b/") else ln[11:]
            cur = {"file": fname, "added": 0, "removed": 0, "hunks": []}
        elif cur is not None:
            if ln.startswith("@@ "):
                if len(cur["hunks"]) < 4:
                    cur["hunks"].append(ln[:120])
            elif ln.startswith("+") and not ln.startswith("+++"):
                cur["added"] += 1
            elif ln.startswith("-") and not ln.startswith("---"):
                cur["removed"] += 1
    if cur:
        files.append(cur)
    if not files:
        if len(lines) > 40:
            return "\n".join(lines[:20] + [f"... ({len(lines) - 35} lines omitted) ..."] + lines[-15:])
        return text
    total_add = sum(f["added"] for f in files)
    total_del = sum(f["removed"] for f in files)
    out = [f"Diff summary: {len(files)} file(s), +{total_add}/-{total_del} lines"]
    for f in files[:40]:
        out.append(f"  {f['file']} (+{f['added']}/-{f['removed']})")
        for h in f["hunks"][:2]:
            out.append(f"    {h}")
    if len(files) > 40:
        out.append(f"  ... (+{len(files) - 40} more files)")
    return "\n".join(out)


def _filter_ls_recursive(text: str) -> str:
    lines = text.splitlines()
    dirs: list[tuple[str, list[str]]] = []
    cur_dir = "."
    cur_items: list[str] = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.endswith(":") and not s.startswith("total "):
            if cur_items:
                dirs.append((cur_dir, cur_items))
            cur_dir = s[:-1]
            cur_items = []
        elif not s.startswith("total "):
            cur_items.append(s)
    if cur_items:
        dirs.append((cur_dir, cur_items))
    if not dirs:
        return "\n".join(lines[:30] + [f"... (+{len(lines) - 30} more lines)"])
    total_items = sum(len(items) for _, items in dirs)
    out = [f"Recursive listing: {len(dirs)} directories, {total_items} entries"]
    for d, items in dirs[:25]:
        sample = ", ".join(items[:6])
        more = f" (+{len(items) - 6} more)" if len(items) > 6 else ""
        out.append(f"  {d}: {len(items)} items — {sample}{more}")
    if len(dirs) > 25:
        out.append(f"  ... (+{len(dirs) - 25} more directories)")
    return "\n".join(out)


def _filter_test_output(text: str) -> str:
    lines = text.splitlines()
    keep: list[str] = []
    # Keep header (first 4 lines), any FAILED/ERROR/AssertionError/Traceback blocks, and summary tail (last 20 lines)
    head = lines[:4]
    tail = lines[-20:]
    middle = lines[4:-20] if len(lines) > 24 else []
    important: list[str] = []
    in_fail = False
    fail_budget = 60
    for ln in middle:
        if re.search(r"\b(FAILED|ERROR|FAIL:|Traceback|AssertionError)\b", ln):
            in_fail = True
        if in_fail and fail_budget > 0:
            important.append(ln)
            fail_budget -= 1
            if not ln.strip():
                in_fail = False
    keep.extend(head)
    if important:
        keep.append(f"... ({len(middle) - len(important)} passing/verbose lines omitted) ...")
        keep.extend(important)
    elif middle:
        keep.append(f"... ({len(middle)} verbose lines omitted) ...")
    keep.extend(tail)
    return "\n".join(keep)


def _filter_npm_install(text: str) -> str:
    lines = text.splitlines()
    warns: list[str] = []
    errs: list[str] = []
    summary: list[str] = []
    for ln in lines:
        low = ln.lower()
        if "npm err" in low or "error" in low:
            if len(errs) < 20:
                errs.append(ln)
        elif "npm warn" in low:
            if len(warns) < 5:
                warns.append(ln)
        elif re.search(r"(added|removed|changed|audited|up to date|found \d+ vulnerabilit)", low):
            summary.append(ln)
    out: list[str] = []
    if errs:
        out.append("Errors:")
        out.extend(f"  {e}" for e in errs)
    if warns:
        out.append(f"Warnings (showing {len(warns)}):")
        out.extend(f"  {w}" for w in warns)
    if summary:
        out.extend(summary[-8:])
    if not out:
        out = lines[:5] + [f"... ({len(lines) - 15} lines omitted) ..."] + lines[-10:]
    return "\n".join(out)


_FILTER_DISPATCH = {
    "git_status": _filter_git_status,
    "git_log": _filter_git_log,
    "git_diff": _filter_git_diff,
    "ls_recursive": _filter_ls_recursive,
    "pytest": _filter_test_output,
    "unittest": _filter_test_output,
    "npm_install": _filter_npm_install,
}


def _save_full_output(kind: str, output: str, out_dir: Path) -> str | None:
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(out_dir, 0o700)
        except OSError:
            pass
        ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        fname = f"{ts}_{kind}_{secrets.token_hex(4)}.txt"
        fpath = out_dir / fname
        fpath.write_text(output, encoding="utf-8")
        try:
            os.chmod(fpath, 0o600)
        except OSError:
            pass
        return str(fpath)
    except OSError:
        return None


def _record_stat(out_dir: Path, kind: str, orig_chars: int, new_chars: int, orig_lines: int, new_lines: int) -> None:
    try:
        stats_path = out_dir / "stats.jsonl"
        rec = {
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
            "kind": kind,
            "orig_chars": orig_chars,
            "new_chars": new_chars,
            "saved_chars": max(0, orig_chars - new_chars),
            "orig_lines": orig_lines,
            "new_lines": new_lines,
        }
        with open(stats_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        try:
            os.chmod(stats_path, 0o600)
        except OSError:
            pass
    except OSError:
        pass


def filter_output(
    kind: str | None,
    output: str,
    *,
    env: dict[str, str] | None = None,
) -> tuple[str, bool, str | None]:
    """Fail-open filter. Returns `(result_text, was_filtered, saved_path)`."""
    if not kind or not output or not is_enabled(env):
        return output, False, None
    fn = _FILTER_DISPATCH.get(kind)
    if fn is None:
        return output, False, None

    min_lines, min_chars = _thresholds(env)
    orig_lines = output.count("\n") + (0 if output.endswith("\n") else 1)
    orig_chars = len(output)
    if orig_lines <= min_lines and orig_chars <= min_chars:
        return output, False, None

    try:
        shortened = fn(output)
    except Exception:
        # Fail open: never break the command output.
        return output, False, None

    if not shortened or not isinstance(shortened, str):
        return output, False, None

    out_dir = _output_dir(env)
    saved_path = _save_full_output(kind, output, out_dir)
    if not saved_path:
        # Couldn't save full output privately -> fail open so no detail is lost.
        return output, False, None

    new_lines = shortened.count("\n") + 1
    footer = (
        f"\n[kb-tool-filter ({kind}): shortened {orig_lines} lines ({orig_chars} chars) -> "
        f"{new_lines} lines; full output: {saved_path}]\n"
    )
    candidate = shortened.rstrip("\n") + footer
    if len(candidate) >= orig_chars:
        # Never return something longer than the original.
        try:
            Path(saved_path).unlink(missing_ok=True)
        except OSError:
            pass
        return output, False, None

    _record_stat(out_dir, kind, orig_chars, len(candidate), orig_lines, new_lines)
    return candidate, True, saved_path


def filter_stats(env: dict[str, str] | None = None) -> dict[str, Any]:
    """Aggregate before/after savings recorded by `tool_filter.py`."""
    stats_path = _output_dir(env) / "stats.jsonl"
    if not stats_path.is_file():
        return {"ok": True, "events": 0, "orig_chars": 0, "new_chars": 0, "saved_chars": 0, "by_kind": {}}
    by_kind: dict[str, dict[str, int]] = {}
    events = orig_total = new_total = saved_total = 0
    for ln in stats_path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(ln)
        except ValueError:
            continue
        k = str(rec.get("kind") or "unknown")
        oc = int(rec.get("orig_chars") or 0)
        nc = int(rec.get("new_chars") or 0)
        sc = int(rec.get("saved_chars") or 0)
        events += 1
        orig_total += oc
        new_total += nc
        saved_total += sc
        bk = by_kind.setdefault(k, {"events": 0, "orig_chars": 0, "saved_chars": 0})
        bk["events"] += 1
        bk["orig_chars"] += oc
        bk["saved_chars"] += sc
    pct = round(100.0 * saved_total / orig_total, 1) if orig_total else 0.0
    return {
        "ok": True,
        "events": events,
        "orig_chars": orig_total,
        "new_chars": new_total,
        "saved_chars": saved_total,
        "saved_pct": pct,
        "by_kind": by_kind,
    }


SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
WRAPPERS = {"timeout", "gtimeout", "time", "nice", "nohup"}  # they hand their own output on


def _parent_and_name(pid: int) -> tuple[int, str]:
    if sys.platform == "linux":
        # The name is in brackets and may hold spaces or brackets itself.
        name, rest = Path(f"/proc/{pid}/stat").read_text().split("(", 1)[1].rsplit(")", 1)
        return int(rest.split()[1]), name
    out = subprocess.run(["/bin/ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    parent, name = out.stdout.strip().split(None, 1)
    return int(parent), os.path.basename(name).lstrip("-")


def _same_stdout(pid: int, other: int) -> bool:
    if sys.platform == "linux":
        a, b = (os.stat(f"/proc/{p}/fd/1") for p in (pid, other))
        return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)
    out = subprocess.run(["/usr/sbin/lsof", "-nP", "-w", "-a", "-p", f"{pid},{other}", "-d", "1", "-F", "tdDin"],
                         capture_output=True, text=True, timeout=5).stdout
    seen = [part.strip().split("\n", 1)[1] for part in ("\n" + out).split("\np")[1:]]
    return len(seen) == 2 and seen[0] == seen[1]


def read_by_agent() -> bool:
    """Whether our output goes where the agent's command line sends its own, i.e. to the agent.

    The outermost shell above us is the one the agent started, so its stdout is what the agent
    reads. If ours is something else, it was redirected or piped. `bash -c "git diff"` leaves no
    shell behind; then the reader is our parent, which must be the agent (the harness's own child).
    When unsure: False (no filtering).
    """
    try:
        top, parent, pid = 0, 0, os.getppid()
        while pid > 1:
            parent, name = _parent_and_name(pid)
            if name in SHELLS:
                top = pid
            elif name not in WRAPPERS:
                break
            pid = parent
        if top:
            return _same_stdout(os.getpid(), top)
        return parent == int(os.environ.get("KB_HARNESS_PID", "-1")) and not stat.S_ISREG(os.fstat(1).st_mode)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return False


def _run_shell_shim(argv: list[str]) -> int:
    if len(argv) < 2:
        return 2
    prog, real_bin, *rest = argv
    kind = classify_command(prog, rest) if is_enabled() else None
    if not kind:
        os.execv(real_bin, [real_bin, *rest])
        return 0  # unreachable

    try:
        proc = subprocess.run([real_bin, *rest], stdout=subprocess.PIPE, stderr=None)
    except Exception:
        os.execv(real_bin, [real_bin, *rest])
        return 0

    raw_bytes = proc.stdout or b""
    try:
        text = raw_bytes.decode("utf-8", errors="replace")
        lines, chars = _thresholds()
        long = text.count("\n") >= lines or len(text) > chars
        filtered, was_filtered = text, False
        if long and read_by_agent():
            filtered, was_filtered, _ = filter_output(kind, text)
        if was_filtered:
            sys.stdout.write(filtered)
            sys.stdout.flush()
        else:
            sys.stdout.buffer.write(raw_bytes)
            sys.stdout.buffer.flush()
    except Exception:
        sys.stdout.buffer.write(raw_bytes)
        sys.stdout.buffer.flush()
    return proc.returncode


def _run_hook() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        print(json.dumps({"filtered": False, "output": "", "saved_path": None}))
        return 0
    try:
        payload = json.loads(raw)
    except ValueError:
        print(json.dumps({"filtered": False, "output": "", "saved_path": None}))
        return 0
    cmd = str(payload.get("command") or "")
    out = str(payload.get("output") or "")
    kind = classify_shell_line(cmd)
    res_text, was_filtered, saved_path = filter_output(kind, out)
    print(json.dumps({"filtered": was_filtered, "output": res_text, "saved_path": saved_path, "kind": kind}))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        return 0
    if args[0] == "shell":
        return _run_shell_shim(args[1:])
    if args[0] == "hook":
        return _run_hook()
    if args[0] == "stats":
        print(json.dumps(filter_stats(), indent=2))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
