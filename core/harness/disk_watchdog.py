#!/usr/bin/env python3
"""Disk watchdog: halt every agent when free disk space falls below the floor.

The rule (maintainer, 2026-12-23; `core/conventions/host_resources.md`): when free space on the
machine drops below 10 GB, all work stops until the maintainer has reviewed a cleanup. The halt
stays on (it is "latched") even if space comes back by itself; only a human clears it.

The latch contract (any tool may implement it; the software factory does):
  * file: `<config dir>/disk_halt.json` (config dir = `$KB_HARNESS_CONFIG_DIR`, else
    `~/.config/kb-harness`), a JSON object with at least `halted_at`, `free_gb`, `halt_gb`, `by`.
  * whoever sees free space below the floor writes the file if it isn't there;
  * while it exists, nothing starts new work; only the maintainer removes it (`resume`).
  * events are appended to `<config dir>/disk_history.jsonl`.

Stdlib only: the hook runs as `python3 -I disk_watchdog.py hook` for every tool call.

Modes:
  status [--json]          free space, level (ok / warn / halt), thresholds
  check [--json]           same, but exits 3 while halted (for scripts and CI)
  review [--json] [--deep] sizes of the usual leak spots, for the cleanup review
  propose PATH... --why T  put paths in front of the maintainer to approve (disk_cleanup.py)
  pending                  what is waiting, and the latest answers
  approve                  the maintainer picks what goes, and it is deleted (interactive terminal only)
  resume                   the maintainer clears the halt (interactive terminal only)
  hook                     tool-call hook: reads the hook payload on stdin; exit 2 = blocked
                           (Antigravity payloads get its JSON decision instead)
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GB = 1024 ** 3
HALT_GB_DEFAULT = 10.0
WARN_GB_DEFAULT = 20.0
RESUME_MARGIN_GB_DEFAULT = 5.0
# A volume smaller than this never halts anything unless it is the home volume: a USB stick, a
# mounted installer or a Linux tmpfs would otherwise sit below the floor for good.
MIN_EXTRA_VOLUME_GB = 30.0
LATCH_NAME = "disk_halt.json"
HISTORY_NAME = "disk_history.jsonl"


# --------------------------------------------------------------------------- settings

def config_dir() -> Path:
    raw = os.environ.get("KB_HARNESS_CONFIG_DIR", "").strip()
    return Path(raw).expanduser() if raw else Path.home() / ".config" / "kb-harness"


def latch_path() -> Path:
    return config_dir() / LATCH_NAME


def history_path() -> Path:
    return config_dir() / HISTORY_NAME


def _maintenance_cfg() -> dict:
    try:
        data = json.loads((config_dir() / "config.json").read_text(encoding="utf-8"))
        m = data.get("maintenance") if isinstance(data, dict) else None
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def _num(env: str, key: str, default: float, cfg: dict) -> float:
    for raw in (os.environ.get(env), cfg.get(key)):
        if raw is None or raw == "":
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError):
            continue
        if val >= 0:
            return val
    return default


def thresholds() -> dict:
    cfg = _maintenance_cfg()
    halt = _num("KB_DISK_HALT_GB", "disk_halt_gb", HALT_GB_DEFAULT, cfg)
    warn = max(halt, _num("KB_DISK_WARN_GB", "disk_warn_gb", WARN_GB_DEFAULT, cfg))
    margin = _num("KB_DISK_RESUME_MARGIN_GB", "disk_resume_margin_gb", RESUME_MARGIN_GB_DEFAULT, cfg)
    return {"halt_gb": halt, "warn_gb": warn, "resume_gb": halt + margin}


# --------------------------------------------------------------------------- measuring

def watched_paths(extra: list[str] | None = None) -> list[str]:
    """Home first (always counts), then the other places agents write."""
    paths = [str(Path.home()), str(config_dir()), tempfile.gettempdir()]
    paths.extend(p for p in (extra or []) if p)
    return paths


def _read_only(path: Path) -> bool:
    try:
        return bool(os.statvfs(path).f_flag & os.ST_RDONLY)
    except (AttributeError, OSError):
        return False


def measure(paths: list[str] | None = None) -> tuple[int, int, str]:
    """(free bytes, total bytes, path) for the fullest volume among `paths` (one entry per volume).

    The first path always counts; later ones are skipped if read-only or very small."""
    best: tuple[int, int, str] | None = None
    seen: set = set()
    for n, raw in enumerate(paths or watched_paths()):
        p = Path(raw).expanduser()
        while not p.exists() and p != p.parent:
            p = p.parent
        try:
            dev = os.stat(p).st_dev
            if dev in seen:
                continue
            seen.add(dev)
            du = shutil.disk_usage(p)
        except OSError:
            continue
        if n and (du.total < MIN_EXTRA_VOLUME_GB * GB or _read_only(p)):
            continue
        if best is None or du.free < best[0]:
            best = (du.free, du.total, str(p))
    return best or (0, 0, "")


def read_latch() -> dict | None:
    try:
        data = json.loads(latch_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"halted_at": "unknown"}
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {"halted_at": "unknown"}  # an unreadable latch still halts


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _log(event: dict) -> None:
    try:
        history_path().parent.mkdir(parents=True, exist_ok=True)
        with history_path().open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": _now(), **event}) + "\n")
    except OSError:
        pass


def _write_latch(data: dict) -> None:
    path = latch_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def status(paths: list[str] | None = None, latch: bool = True, by: str = "check") -> dict:
    """Current disk state. With `latch`, a reading below the floor turns the halt on."""
    th = thresholds()
    held = read_latch()
    paths = list(paths or watched_paths())
    if held and held.get("path"):
        paths.append(str(held["path"]))  # keep measuring the volume that tripped it
    free, total, where = measure(paths)
    free_gb = round(free / GB, 1)
    if held is None and latch and total and free / GB < th["halt_gb"]:
        held = {"halted_at": _now(), "halted_ts": time.time(), "free_gb": free_gb, "halt_gb": th["halt_gb"], "path": where, "by": by}
        try:
            _write_latch(held)
            _log({"event": "halt", **held})
        except OSError:
            pass  # still reported as halted below
    if held is not None:
        level = "halt"
    elif total and free / GB < th["halt_gb"]:
        level = "halt"  # below the floor, measured without latching
    elif total and free / GB < th["warn_gb"]:
        level = "warn"
    else:
        level = "ok"
    return {
        "level": level,
        "halted": level == "halt",
        "latched": held is not None,
        "free_gb": free_gb,
        "total_gb": round(total / GB, 1),
        "path": where,
        **th,
        "halted_at": (held or {}).get("halted_at", ""),
        "halted_ts": (held or {}).get("halted_ts") or 0,
        "halt_free_gb": (held or {}).get("free_gb"),
        "halted_by": (held or {}).get("by", ""),
    }


def resume(by: str = "maintainer") -> dict:
    """Clear the halt. Refused while free space is still below the resume level."""
    st = status(latch=False)
    if not st["latched"]:
        return {"ok": True, "changed": False, "status": st, "message": "No disk halt is on."}
    if st["free_gb"] < st["resume_gb"]:
        need = round(st["resume_gb"] - st["free_gb"], 1)
        return {"ok": False, "changed": False, "status": st,
                "message": (f"Still only {st['free_gb']} GB free. Clearing the halt needs at least "
                            f"{st['resume_gb']:g} GB ({need} GB more), so it doesn't trip again at once.")}
    try:
        latch_path().unlink()
    except FileNotFoundError:
        pass
    _log({"event": "resume", "by": by, "free_gb": st["free_gb"]})
    return {"ok": True, "changed": True, "status": status(latch=False),
            "message": f"Disk halt cleared at {st['free_gb']} GB free."}


def halt_message(st: dict) -> str:
    me = f"python3 {shlex.quote(os.path.abspath(__file__))}"
    since = f" since {st['halted_at']}" if st.get("halted_at") else ""
    return (
        f"KB-HARNESS DISK HALT: {st['free_gb']} GB free on this machine (the floor is "
        f"{st['halt_gb']:g} GB){since}. All work is stopped until the maintainer has reviewed a cleanup. "
        "Don't continue the task, and don't delete anything yourself: deletes are refused. "
        f"Look with `{me} review`, then put what should go in front of the maintainer with "
        f"`{me} propose PATH... --why \"...\"`. They approve or refuse each item on the harness banner "
        f"(or with `{me} approve` in their own terminal), and approved items are deleted for you; "
        f"`{me} pending` shows the answers. Then ask them to clear the halt (Resume on the banner, or "
        f"`{me} resume` in their terminal)."
    )


def turn_notice(st: dict) -> str:
    """The line added to every harness turn: the cleanup rule plus the live disk state."""
    if st["halted"]:
        return "[KB-HARNESS DISK HALT] " + halt_message(st).split(": ", 1)[1]
    low = (f" Disk is getting low ({st['free_gb']} GB free; work halts below {st['halt_gb']:g} GB): "
           "don't start large downloads or builds, and clean up as you go." if st["level"] == "warn"
           else f" Disk now: {st['free_gb']} GB free; below {st['halt_gb']:g} GB every agent is halted "
                "for a cleanup review with the maintainer.")
    return ("[KB-HARNESS CLEANUP] Before you finish a task, remove the temporary files, builds, downloads, "
            "containers and background processes it created, unless they're meant to be permanent; say "
            "what you kept, where, and how big." + low)


# --------------------------------------------------------------------------- the hook

# Tools that only read (any harness's naming). Everything else is refused during a halt.
READ_TOOLS = {
    "read", "view", "read_file", "read_many_files", "grep", "glob", "ls", "list", "list_dir",
    "list_directory", "find", "find_by_name", "grep_search", "search_file_content", "todowrite",
    "todo_write", "todoread", "toolsearch", "askuserquestion", "exitplanmode", "websearch",
    "google_web_search", "kb_search", "kb_read", "kb_tasks", "kb_recall", "kb_review",
    # following or stopping work that is already running
    "bashoutput", "taskoutput", "taskget", "tasklist", "taskstop", "killshell", "killbash", "command_status",
}
SHELL_TOOLS = {"bash", "shell", "run_command", "run_shell_command", "terminal", "execute_command", "exec"}

_ANY = None  # any arguments
# Programs allowed during a halt. A dict maps allowed first arguments (subcommands), nested.
AGENT_COMMANDS = ("status", "check", "review", "propose", "pending")  # of this script
HALT_PROGRAMS: dict[str, object] = {
    **{p: _ANY for p in (
        "df", "du", "ls", "stat", "cat", "head", "tail", "wc", "sort", "uniq", "cut", "tr", "grep",
        "egrep", "fgrep", "rg", "echo", "printf", "date", "pwd", "which", "type", "file", "ps", "pgrep",
        "lsof", "uptime", "uname", "sw_vers", "whoami", "id", "test", "[", "true", "false", ":", "cd",
        "basename", "dirname", "realpath", "readlink", "numfmt", "column", "jq", "tree", "nproc",
        "free", "vm_stat", "kb-theme",
        "kill", "pkill", "killall",  # stopping work is fine; deleting goes through an approval
    )},
    "find": _ANY,  # FIND_UNSAFE is checked separately
    "diskutil": {"info": _ANY, "list": _ANY},
    "tmutil": {"listlocalsnapshots": _ANY, "listlocalsnapshotdates": _ANY},
    "docker": {
        "ps": _ANY, "images": _ANY, "stop": _ANY, "kill": _ANY,
        "system": {"df": _ANY, "info": _ANY}, "image": {"ls": _ANY}, "volume": {"ls": _ANY}, "network": {"ls": _ANY},
        "container": {"ls": _ANY, "stop": _ANY, "kill": _ANY}, "builder": {"du": _ANY}, "buildx": {"du": _ANY},
    },
    "git": {"status": _ANY, "log": _ANY, "diff": _ANY, "show": _ANY, "count-objects": _ANY, "rev-parse": _ANY,
            "ls-files": _ANY, "worktree": {"list": _ANY}},
    "kb-tool": {"disk": {c: _ANY for c in AGENT_COMMANDS}, "tasks": _ANY, "read": _ANY, "search": _ANY},
}
FIND_UNSAFE = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
_GIT_GLOBAL_ARG_FLAGS = {"-C", "-c", "--git-dir", "--work-tree"}


def _subcommand_ok(spec: object, args: list[str]) -> bool:
    if spec is _ANY:
        return True
    if not isinstance(spec, dict):
        return False
    words = [a for a in args if not a.startswith("-") or a in spec]
    if not words:
        return False
    return words[0] in spec and _subcommand_ok(spec[words[0]], args[args.index(words[0]) + 1:])


def _segments(cmd: str) -> tuple[list[list[str]], str | None]:
    """Split a shell command into simple commands. Returns (segments, refusal reason)."""
    if "`" in cmd or "$(" in cmd or "<(" in cmd or ">(" in cmd:
        return [], "command substitution"
    lex = shlex.shlex(cmd.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""  # a "#" inside a word isn't a comment; never hide what follows it
    try:
        tokens = list(lex)
    except ValueError:
        return [], "a command the watchdog can't parse"
    segs: list[list[str]] = [[]]
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in ("&&", "||", ";", "|", "&", "|&"):
            segs.append([])
        elif t and set(t) <= set("();<>|&") and set(t) & set("();"):
            return [], "a subshell"
        elif set(t) <= set("<>&|") and ">" in t:
            target = tokens[i + 1] if i + 1 < len(tokens) else ""
            if segs[-1] and segs[-1][-1].isdigit():
                segs[-1].pop()  # the "2" of "2>"
            if not (target == "/dev/null" or (t == ">&" and target.isdigit())):
                return [], f"writing to a file (`{t} {target}`)"
            i += 1
        elif set(t) <= set("<&") and "<" in t:
            i += 1  # input redirect: skip its source
        elif t and set(t) <= set("<>|&"):
            return [], f"`{t}`"
        else:
            segs[-1].append(t)
        i += 1
    return [s for s in segs if s], None


def check_halted_shell(cmd: str, cwd: str = "") -> str | None:
    cwd = cwd or os.getcwd()
    segs, why = _segments(cmd)
    if why:
        return f"During a disk halt the watchdog refuses {why}."
    for seg in segs:
        idx = 0
        while idx < len(seg) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[idx]):
            idx += 1
        if idx >= len(seg):
            continue
        prog = os.path.basename(seg[idx])
        args = seg[idx + 1:]
        if prog in ("python", "python3"):
            rest = args[1:] if args[:1] == ["-I"] else args
            if len(rest) > 1 and os.path.realpath(os.path.join(cwd, rest[0])) == os.path.realpath(__file__) \
                    and rest[1] in AGENT_COMMANDS:
                continue
        if prog == "git":
            while args and (args[0] in _GIT_GLOBAL_ARG_FLAGS):
                args = args[2:]
        spec = HALT_PROGRAMS.get(prog, False)
        if spec is False or not _subcommand_ok(spec, args):
            shown = " ".join([prog] + args[:2])
            return f"During a disk halt agents may only look and propose; `{shown}` isn't allowed."
        if prog == "find" and FIND_UNSAFE.intersection(args):
            return "During a disk halt `find` may only list."
    return None


def check_tool(tool_name: str, tool_input: dict, st: dict, cwd: str = "") -> str | None:
    """Block reason for this tool call, or None to allow it."""
    if not st["halted"]:
        return None
    tlow = (tool_name or "").strip().lower()
    if tlow in READ_TOOLS:
        return None
    if tlow in SHELL_TOOLS:
        inp = tool_input if isinstance(tool_input, dict) else {}
        cmd = str(inp.get("command") or inp.get("CommandLine") or inp.get("cmd") or "")
        why = check_halted_shell(cmd, str(inp.get("Cwd") or cwd))
        return f"{halt_message(st)}\n{why}" if why else None
    return f"{halt_message(st)}\nThe `{tool_name}` tool is paused until then."


def run_hook() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    call = payload.get("toolCall")  # Antigravity's shape; it reads a JSON decision, not the exit code
    antigravity = isinstance(call, dict)
    if antigravity:
        tool_name, tool_input = str(call.get("name") or ""), call.get("args") or {}
    else:
        tool_name = str(payload.get("tool_name") or payload.get("tool") or payload.get("name") or "")
        tool_input = payload.get("tool_input") or payload.get("input") or payload.get("args") or {}
    cwd = str(payload.get("cwd") or os.getcwd())
    try:
        st = status(watched_paths([cwd]), latch=True, by=f"hook:{tool_name or 'tool'}")
        reason = check_tool(tool_name, tool_input, st, cwd)
    except Exception:  # noqa: BLE001 - never wedge an agent on a watchdog bug
        reason = None
    if antigravity:
        print(json.dumps({"decision": "deny", "reason": reason} if reason else {}))
        return 0
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


# --------------------------------------------------------------------------- what a turn leaves behind

# The harness's own short-lived files, safe to clear once they are this old.
SELF_CLEAN_DAYS = {"temp": 2, "filtered_output": 14}
# Command shims, and what a killed UI check leaves (its throwaway server config and browser profile).
SELF_CLEAN_TEMP = ("kb-git-guard-*", "kb-ui-cfg-*", "kb-ui-chrome-*")
LEFTOVER_MIN_MB = 50


def _temp_roots() -> list[Path]:
    roots: list[Path] = []
    for raw in (tempfile.gettempdir(), "/tmp"):
        p = Path(raw)
        if p.is_dir() and p.resolve() not in [r.resolve() for r in roots]:
            roots.append(p)
    return roots


def temp_entries() -> set[str]:
    """Top-level entries of the temp folders; compare before and after a job."""
    out: set[str] = set()
    for root in _temp_roots():
        try:
            out.update(e.path for e in os.scandir(root) if not e.name.startswith("kb-git-guard-"))
        except OSError:
            continue
    return out


def leftovers(before: set[str], min_mb: float = LEFTOVER_MIN_MB) -> list[dict]:
    """Temp entries that appeared since `before` and are big enough to matter, largest first."""
    found = []
    for path in temp_entries() - before:
        size = _du_bytes(Path(path), 20.0)
        if size and size >= min_mb * 1024 ** 2:
            found.append({"path": path, "size_mb": round(size / 1024 ** 2)})
    return sorted(found, key=lambda x: -x["size_mb"])


def self_clean() -> int:
    """Delete the harness's own stale files (SELF_CLEAN_TEMP, archived command output). Returns how many."""
    gone, now = 0, time.time()
    temp = [e for r in _temp_roots() for pat in SELF_CLEAN_TEMP for e in r.glob(pat)]
    archive = list((config_dir() / "filtered_output").glob("*.txt"))
    for kind, paths in (("temp", temp), ("filtered_output", archive)):
        for p in paths:
            try:
                if now - p.lstat().st_mtime < SELF_CLEAN_DAYS[kind] * 86400:
                    continue
                shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
                gone += 1
            except OSError:
                continue
    return gone


# --------------------------------------------------------------------------- the review

def _du_bytes(path: Path, timeout: float) -> int | None:
    try:
        out = subprocess.run(["du", "-sk", str(path)], capture_output=True, text=True, timeout=timeout)
        first = (out.stdout or "").split("\t", 1)[0].strip()
        return int(first) * 1024 if first.isdigit() else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def _candidates(deep: bool) -> list[dict]:
    home = Path.home()
    tmp = Path(tempfile.gettempdir())
    mac = sys.platform == "darwin"
    caches = home / "Library" / "Caches" if mac else home / ".cache"
    c: list[dict] = []

    def add(cid, label, path, kind, how, note=""):
        if Path(path).exists():
            c.append({"id": cid, "label": label, "path": str(path), "kind": kind, "clean": how, "note": note})

    add("tmp", "Temp folder (this user)", tmp, "temp", f"delete old items inside {tmp}",
        "agent runs, builds and test servers leave things here")
    if mac:
        add("chrome_clones", "Headless Chrome app copies", tmp.parent / "X" / "com.google.Chrome.code_sign_clone",
            "agent-leftover", "rm -rf the folders inside", "launches without --disable-features=MacAppCodeSignClone")
    add("caches", "App and tool caches", caches, "cache", "delete per app; they rebuild when needed")
    add("npm", "npm cache", home / ".npm", "cache", "npm cache clean --force")
    add("uv", "uv cache", home / ".cache" / "uv", "cache", "uv cache clean (or uv cache prune)")
    add("pip", "pip cache", caches / "pip", "cache", "pip cache purge")
    add("go_build", "Go build cache", caches / "go-build", "cache", "go clean -cache")
    if mac:
        add("brew", "Homebrew downloads", caches / "Homebrew", "cache", "brew cleanup --prune=all")
        add("xcode", "Xcode build products", home / "Library" / "Developer" / "Xcode" / "DerivedData", "cache",
            "delete the folders inside")
        add("simulators", "iOS simulators", home / "Library" / "Developer" / "CoreSimulator", "user-data",
            "xcrun simctl delete unavailable")
        add("trash", "Trash", home / ".Trash", "user-data", "empty the Trash")
    else:
        add("trash", "Trash", home / ".local" / "share" / "Trash", "user-data", "empty the Trash")
    add("downloads", "Downloads", home / "Downloads", "user-data", "the maintainer decides file by file")
    add("claude", "Claude Code transcripts", home / ".claude" / "projects", "agent-data",
        "delete folders for projects that no longer exist")
    add("harness", "KB Harness data (logs, chats, output archive)", config_dir(), "agent-data",
        "logs/ and filtered_output/ can be trimmed; harness.db holds every chat")
    add("docker_desktop", "Docker Desktop disk image", home / "Library" / "Containers" / "com.docker.docker",
        "cache", "docker system prune (images and build cache rebuild when needed)")
    if deep:
        try:
            for child in sorted(home.iterdir()):
                if child.is_dir() and not child.is_symlink() and child.name not in ("Library",):
                    add(f"home:{child.name}", f"~/{child.name}", child, "user-data", "the maintainer decides")
        except OSError:
            pass
    return c


def _extra_reports() -> list[dict]:
    out: list[dict] = []
    if sys.platform == "darwin" and shutil.which("tmutil"):
        try:
            r = subprocess.run(["tmutil", "listlocalsnapshots", "/"], capture_output=True, text=True, timeout=15)
            snaps = [ln for ln in r.stdout.splitlines() if "com.apple" in ln]
            out.append({"id": "tm_snapshots", "label": "Time Machine local snapshots", "count": len(snaps),
                        "kind": "system", "clean": "tmutil deletelocalsnapshots <date>",
                        "note": "each one keeps everything deleted since it was taken on disk; real backups aren't affected"})
        except (OSError, subprocess.TimeoutExpired):
            pass
    if sys.platform == "darwin":
        try:
            r = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True, timeout=5)
            m = re.search(r"total = ([\d.]+)M", r.stdout)
            if m and float(m.group(1)) >= 1024:
                out.append({"id": "swap", "label": f"Swap files ({float(m.group(1)) / 1024:.0f} GB): memory spilled to disk",
                            "kind": "system", "clean": "quit memory-heavy apps and parallel test runs, or restart the Mac",
                            "note": "grows and shrinks by itself; many browsers or agents at once can use gigabytes"})
        except (OSError, subprocess.TimeoutExpired):
            pass
    if shutil.which("docker"):
        try:
            r = subprocess.run(["docker", "system", "df"], capture_output=True, text=True, timeout=15)
            if r.returncode == 0:
                out.append({"id": "docker", "label": "Docker images, containers, volumes, build cache",
                            "detail": r.stdout.strip(), "kind": "cache",
                            "clean": "docker system prune / docker builder prune"})
        except (OSError, subprocess.TimeoutExpired):
            pass
    return out


def _cleanup():
    """disk_cleanup.py, whether this file runs as part of the package or on its own."""
    if __package__:
        from . import disk_cleanup
        return disk_cleanup
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.append(here)
    import disk_cleanup
    return disk_cleanup


def review(deep: bool = False, timeout: float = 45.0) -> dict:
    items = _candidates(deep)
    with ThreadPoolExecutor(max_workers=8) as pool:
        sizes = list(pool.map(lambda it: _du_bytes(Path(it["path"]), timeout), items))
    for it, size in zip(items, sizes):
        it["size_gb"] = None if size is None else round(size / GB, 2)
    items.sort(key=lambda it: -(it["size_gb"] or 0))
    cleanup, other = _cleanup(), _extra_reports()
    fixed = cleanup.builtins()
    for it in items + other:
        it["can_approve"] = it["id"] in fixed
        if it["can_approve"]:
            it["clean"] = fixed[it["id"]]["does"]
    return {"status": status(latch=True, by="review"), "items": items, "other": other, "pending": cleanup.pending(),
            "note": "Nothing here has been deleted. The maintainer picks what goes."}


# --------------------------------------------------------------------------- CLI

def _print_status(st: dict) -> None:
    line = f"Disk: {st['free_gb']} GB free of {st['total_gb']} GB ({st['path']}). Level: {st['level'].upper()}."
    print(line)
    print(f"Halt below {st['halt_gb']:g} GB, warn below {st['warn_gb']:g} GB, resume needs {st['resume_gb']:g} GB.")
    if st["latched"]:
        print(f"HALTED since {st['halted_at']} (at {st['halt_free_gb']} GB, by {st['halted_by'] or 'unknown'}).")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv and not argv[0].startswith("-") else "status"
    as_json = "--json" in argv
    if cmd == "hook":
        return run_hook()
    if cmd in ("status", "check"):
        st = status(latch=True, by="cli")
        print(json.dumps(st, indent=2)) if as_json else _print_status(st)
        return 3 if (cmd == "check" and st["halted"]) else 0
    if cmd == "review":
        res = review(deep="--deep" in argv)
        if as_json:
            print(json.dumps(res, indent=2))
            return 0
        _print_status(res["status"])
        print("\nWhere the space is (nothing deleted):")
        for it in res["items"]:
            size = "?" if it["size_gb"] is None else f"{it['size_gb']:.2f} GB"
            print(f"  {size:>10}  {it['label']}  [{it['kind']}]  {it['path']}\n              clean: {it['clean']}")
        for it in res["other"]:
            extra = f" ({it['count']})" if "count" in it else ""
            print(f"\n  {it['label']}{extra}: clean with {it['clean']}")
            if it.get("detail"):
                print("    " + it["detail"].replace("\n", "\n    "))
        return 0
    if cmd == "propose":
        why = argv[argv.index("--why") + 1] if "--why" in argv[:-1] else ""
        paths = [a for n, a in enumerate(argv[1:], 1) if not a.startswith("--") and argv[n - 1] != "--why"]
        results = _cleanup().propose(paths, why, os.environ.get("KB_SESSION_TITLE") or "agent")
        for r in results:
            print(f"{'proposed' if r['ok'] else 'refused '}  {r['path']}: {r['message']}")
        return 0 if results and all(r["ok"] for r in results) else 1
    if cmd == "pending":
        answers = {None: "waiting", True: "approved", False: "refused"}
        for it in sorted(_cleanup().load().values(), key=lambda v: v.get("decided_ts") or 1e12):
            print(f"{answers.get(it.get('approved'), '?'):>8}  {it.get('path') or it.get('does')}  {it.get('result') or ''}")
        return 0
    if cmd == "approve":
        return _cleanup().approve_in_terminal()
    if cmd == "resume":
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            print("Only the maintainer can clear a disk halt: run this in your own terminal, "
                  "or press Resume on the harness banner.", file=sys.stderr)
            return 2
        st = status(latch=False)
        if not st["latched"]:
            print("No disk halt is on.")
            return 0
        _print_status(st)
        try:
            typed = input("Type RESUME to clear the disk halt: ").strip()
        except EOFError:
            typed = ""
        if typed != "RESUME":
            print("Left the halt on.")
            return 1
        res = resume(by="maintainer:terminal")
        print(res["message"])
        return 0 if res["ok"] else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
