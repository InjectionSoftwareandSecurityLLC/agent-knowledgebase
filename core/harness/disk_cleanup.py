"""Approved cleanup: the maintainer's stored yes or no decides what is deleted, and code checks it.

    agent:       kb-tool disk propose PATH... --why "..."   -> approved: null
    maintainer:  ticks items on the harness banner, or      -> approved: true / false
                 `disk_watchdog.py approve` in a terminal
    this file:   run() deletes the items whose record says approved: true, and nothing else

Records live in `<config dir>/disk_cleanup.json`; decisions and results are also appended to
`disk_history.jsonl`. During a disk halt agents can't delete anything themselves (the hook in
disk_watchdog.py refuses it), so an approved record is the only way anything goes.

What an approval covers can't change after it is given: a proposal's id is derived from its path,
its inode is checked again before deleting, and built-in items (caches, snapshots) run the fixed
actions in builtins(), never text that came from an agent or the browser.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    from . import disk_watchdog as dw
except ImportError:  # run through `python3 -I disk_watchdog.py`
    import disk_watchdog as dw

STORE_NAME = "disk_cleanup.json"
KEEP_DAYS = 30  # how long a decision is remembered
KB_ROOT = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------- the record

def store_path() -> Path:
    return dw.config_dir() / STORE_NAME


def load() -> dict[str, dict]:
    try:
        data = json.loads(store_path().read_text(encoding="utf-8"))
        items = data.get("items")
        return items if isinstance(items, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


@contextlib.contextmanager
def _editing():
    """Read, change and write the record under a lock (agents propose while the server decides)."""
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        try:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        except ImportError:
            pass
        old = time.time() - KEEP_DAYS * 86400
        items = {k: v for k, v in load().items() if v.get("approved") is None or v.get("decided_ts", 0) > old}
        yield items
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"items": items}, indent=2), encoding="utf-8")
        os.replace(tmp, path)


# --------------------------------------------------------------------------- what may be deleted

def _within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def why_not(raw: str) -> str | None:
    """Why this path can never go through approval, or None if it may be proposed."""
    p = Path(raw)
    if not p.is_absolute():
        return "not a full path"
    if not os.path.lexists(p):
        return "doesn't exist"
    home = Path.home().resolve()
    p = p.parent.resolve() / p.name  # a link is deleted as a link, never what it points to
    temp = [r.resolve() for r in {Path(tempfile.gettempdir()), Path("/tmp")}]
    if not any(_within(p, r) and p != r for r in [home, *temp]):
        return "outside the home and temp folders"
    cfg, kb = dw.config_dir().resolve(), KB_ROOT.resolve()
    whole = [home / n for n in ("Library", "Library/Caches", "Library/Application Support", "Library/Containers",
                                "Documents", "Desktop", "Downloads", "Pictures", "Music", "Movies",
                                ".config", ".claude", ".cache", ".local")]
    if any(_within(k, p) for k in [*whole, cfg, kb]):
        return "too broad, or holds something that must stay; name what is inside it"
    if any(_within(p, home / n) for n in (".ssh", ".gnupg", "Library/Keychains", "Library/Mobile Documents")):
        return "keys, passwords and iCloud files are never cleaned up this way"
    if _within(p, kb):
        return "inside the knowledgebase; use git for that"
    if _within(p, cfg) and not any(_within(p, cfg / n) for n in ("logs", "filtered_output")):
        return "harness data (chats, settings, this record)"
    return None


def _identity(path: str) -> list[int] | None:
    try:
        s = os.lstat(path)
        return [s.st_dev, s.st_ino]
    except OSError:
        return None


def _snapshots() -> list[str]:
    try:
        out = subprocess.run(["tmutil", "listlocalsnapshots", "/"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return re.findall(r"com\.apple\.TimeMachine\.(\d{4}-\d\d-\d\d-\d{6})", out)


def builtins() -> dict[str, dict]:
    """The usual space users that have one fixed, safe way to clean them. Ids match the review's."""
    home, out = Path.home(), {}

    def command(cid: str, *argv: str) -> None:
        exe = shutil.which(argv[0])
        if exe:
            out[cid] = {"action": "run", "argv": [[exe, *argv[1:]]], "does": " ".join(argv)}

    def empty(cid: str, path: Path) -> None:
        try:
            if any(path.iterdir()):
                out[cid] = {"action": "empty", "path": str(path), "does": f"delete everything inside {path}"}
        except OSError:
            pass  # missing, or macOS won't let this process read it

    command("npm", "npm", "cache", "clean", "--force")
    command("uv", "uv", "cache", "clean")
    command("pip", "pip3", "cache", "purge")
    command("go_build", "go", "clean", "-cache")
    command("docker", "docker", "system", "prune", "-f")
    if sys.platform == "darwin":
        command("brew", "brew", "cleanup", "--prune=all")
        command("simulators", "xcrun", "simctl", "delete", "unavailable")
        empty("chrome_clones", Path(tempfile.gettempdir()).parent / "X" / "com.google.Chrome.code_sign_clone")
        empty("xcode", home / "Library" / "Developer" / "Xcode" / "DerivedData")
        empty("trash", home / ".Trash")
        dates = _snapshots()
        if dates:
            out["tm_snapshots"] = {"action": "run", "argv": [["/usr/bin/tmutil", "deletelocalsnapshots", d] for d in dates],
                                   "does": f"delete {len(dates)} local snapshot(s); real backups aren't touched"}
    else:
        empty("trash", home / ".local" / "share" / "Trash")
    return out


# --------------------------------------------------------------------------- propose, decide, run

def propose(paths: list[str], why: str = "", by: str = "agent") -> list[dict]:
    """Add paths for the maintainer to approve. Sizes are measured here, not taken from the agent."""
    results = []
    for raw in paths:
        path = os.path.abspath(os.path.expanduser(raw))
        path = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
        cid = "p-" + hashlib.sha256(path.encode()).hexdigest()[:12]
        refused = why_not(path)
        if refused:
            results.append({"path": path, "ok": False, "message": refused})
            continue
        size = dw._du_bytes(Path(path), 60.0)
        with _editing() as items:
            old = items.get(cid)
            if old and old.get("approved") is False:
                results.append({"path": path, "ok": False, "id": cid, "message": "the maintainer already said no"})
                continue
            items[cid] = {"id": cid, "action": "delete", "path": path, "label": os.path.basename(path), "why": why[:300],
                          "by": by, "size_gb": None if size is None else round(size / dw.GB, 2),
                          "identity": _identity(path), "proposed_at": dw._now(), "approved": None}
        results.append({"path": path, "ok": True, "id": cid, "message": "waiting for the maintainer"})
    return results


def pending() -> list[dict]:
    items = [v for v in load().values() if v.get("approved") is None]
    return sorted(items, key=lambda v: -(v.get("size_gb") or 0))


def decide(approve: list[str], reject: list[str], by: str) -> list[str]:
    """Store the maintainer's yes or no. Returns the ids now approved. Callers must be the maintainer:
    the signed-in harness route, or an interactive terminal."""
    fixed = builtins() if any(not c.startswith("p-") for c in approve) else {}
    approved = []
    with _editing() as items:
        for cid, answer in [(c, True) for c in approve] + [(c, False) for c in reject]:
            if cid in fixed and answer:
                items[cid] = {"id": cid, "label": cid, "approved": None, **fixed[cid]}
            item = items.get(cid)
            if not item or item.get("approved") is not None:
                continue
            item.update({"approved": answer, "decided_by": by, "decided_at": dw._now(), "decided_ts": time.time()})
            if answer:
                approved.append(cid)
            dw._log({"event": "cleanup_decision", "id": cid, "approved": answer, "by": by,
                     "what": item.get("path") or item.get("does")})
    return approved


def _rm(path: str) -> str:
    r = subprocess.run(["/bin/rm", "-rf", "--", path], capture_output=True, text=True, timeout=1800)
    return "" if not os.path.lexists(path) else (r.stderr.strip()[-300:] or "still there")


def _execute(item: dict) -> str:
    """Do one approved item. Returns "" or what went wrong."""
    if item["action"] == "run":
        for argv in item["argv"]:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
            if r.returncode:
                return (r.stderr or r.stdout).strip()[-300:] or f"exit {r.returncode}"
        return ""
    if item["action"] == "empty":
        errors = [e for e in (_rm(str(c)) for c in list(Path(item["path"]).iterdir())) if e]
        return "; ".join(errors)[:300]
    refused = why_not(item["path"])
    if refused:
        return refused
    if _identity(item["path"]) != item.get("identity"):
        return "it was replaced after it was proposed; propose it again"
    return _rm(item["path"])


def run(ids: list[str]) -> list[dict]:
    """Delete the items whose stored record says approved: true and that haven't run yet."""
    fixed = builtins() if any(not c.startswith("p-") for c in ids) else {}
    results = []
    for cid in ids:
        item = load().get(cid) or {}
        if item.get("approved") is not True or item.get("result"):
            results.append({"id": cid, "ok": False, "message": "not approved"})
            continue
        if not cid.startswith("p-"):
            if cid not in fixed:
                continue
            item = {**item, **fixed[cid]}  # always the action defined here, whatever the record says
        try:
            error = _execute(item)
        except (OSError, subprocess.SubprocessError) as exc:
            error = str(exc)[:300]
        with _editing() as items:
            if cid in items:
                items[cid]["result"] = error or "done"
        dw._log({"event": "cleanup_done", "id": cid, "ok": not error, "message": error or "done"})
        results.append({"id": cid, "label": item.get("label"), "ok": not error, "message": error or "done"})
    return results


# --------------------------------------------------------------------------- the maintainer's terminal

def approve_in_terminal() -> int:
    """List what can go, store the maintainer's choice, then run it (for when the harness is down)."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Only the maintainer approves a cleanup: tick the items on the harness banner, "
              "or run this in your own terminal.", file=sys.stderr)
        return 2
    rows = [(p["id"], f"{p['size_gb'] or 0:>7.2f} GB  {p['path']}  ({p.get('why') or 'no reason given'})") for p in pending()]
    rows += [(cid, f"{'':>10}  {b['does']}") for cid, b in builtins().items()]
    for n, (_cid, text) in enumerate(rows, 1):
        print(f"{n:>3}. {text}")
    if not rows:
        print("Nothing is waiting.")
        return 0
    try:
        picked = [int(x) for x in re.findall(r"\d+", input("Delete which numbers? (Enter for none) "))]
        ids = [rows[n - 1][0] for n in picked if 0 < n <= len(rows)]
        if not ids or input(f"Type DELETE to approve {len(ids)} item(s): ").strip() != "DELETE":
            print("Nothing deleted.")
            return 1
    except EOFError:
        return 1
    results = run(decide(ids, [], "maintainer:terminal"))
    for r in results:
        print(f"{'ok  ' if r['ok'] else 'FAIL'} {r.get('label') or r['id']}: {r['message']}")
    dw._print_status(dw.status())
    return 0 if all(r["ok"] for r in results) else 1
