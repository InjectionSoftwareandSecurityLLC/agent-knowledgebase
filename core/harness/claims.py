"""Parallel chats: per-file claims and a shared git gate, so several chats can write at once.

Instead of one write lock per workspace, a chat claims each file the first time it edits it
and keeps the claim until its turn ends. Another chat that wants the same file waits a while,
then is refused with a message naming the holder. Git commands that change the index or
working tree run one at a time across chats, and the ones that would sweep up another chat's
work (`git add -A`, `git commit -a`, a bare `git commit` while others are writing, `git stash`,
`git checkout -- .`) are refused while another chat is writing in the same repository.

Everything lives in plain files under one directory, so the harness server, the Claude Code
PreToolUse hook and the git shim all share it without talking to each other:

    <dir>/active/<session>.json   a turn is running (the server writes it; removed at turn end)
    <dir>/claims/<sha1>.json      one claimed file: {path, session, title, at}
    <dir>/git.lock/               mkdir mutex around mutating git commands
    <dir>/snapshots/<session>/    each file as it was before this chat first edited it (kept until
                                  commit_own.py commits the chat's changes, so they survive turns)

This file runs standalone (`python -I claims.py hook|git ...`), so it imports nothing local.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

CLAIM_WAIT_S = float(os.environ.get("KB_CLAIM_WAIT", "120"))
GIT_LOCK_WAIT_S = 90.0
GIT_LOCK_STALE_S = 300.0

# Git subcommands that write the index, HEAD or the working tree.
MUTATING_GIT = {
    "add", "am", "apply", "checkout", "cherry-pick", "commit", "merge", "mv", "pull", "rebase",
    "reset", "restore", "revert", "rm", "stash", "switch", "tag", "update-index",
}


# ------------------------------------------------------------------ registry

class Registry:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.active_dir = self.root / "active"
        self.claims_dir = self.root / "claims"
        for d in (self.active_dir, self.claims_dir):
            d.mkdir(parents=True, exist_ok=True)

    # --- turns
    def start(self, session: str, title: str = "", workspace: str = "", adapter: str = "") -> None:
        rec = {"session": session, "title": title, "workspace": os.path.realpath(workspace) if workspace else "",
               "adapter": adapter, "at": time.time()}
        _write_json(self.active_dir / f"{_safe(session)}.json", rec)

    def end(self, session: str) -> None:
        for p in self.claims_dir.glob("*.json"):
            rec = _read_json(p)
            if rec and rec.get("session") == session:
                _unlink(p)
        _unlink(self.active_dir / f"{_safe(session)}.json")

    def reset(self) -> None:
        """Server start: no turn survives a restart, so every claim is stale."""
        for d in (self.active_dir, self.claims_dir):
            for p in d.glob("*.json"):
                _unlink(p)

    def active(self) -> list[dict]:
        out = []
        for p in self.active_dir.glob("*.json"):
            rec = _read_json(p)
            if rec:
                out.append(rec)
        return out

    def is_active(self, session: str) -> bool:
        return (self.active_dir / f"{_safe(session)}.json").exists()

    def others_writing(self, session: str, repo_root: str) -> list[dict]:
        """Other running turns whose workspace is inside (or contains) this repository."""
        root = os.path.realpath(repo_root)
        hits = []
        for rec in self.active():
            if rec.get("session") == session:
                continue
            ws = rec.get("workspace") or ""
            if ws and (ws == root or ws.startswith(root + os.sep) or root.startswith(ws + os.sep)):
                hits.append(rec)
        return hits

    # --- files
    def _claim_path(self, path: str) -> Path:
        return self.claims_dir / (hashlib.sha1(path.encode("utf-8")).hexdigest() + ".json")

    def holder(self, path: str) -> dict | None:
        rec = _read_json(self._claim_path(os.path.realpath(path)))
        if rec and self.is_active(rec.get("session", "")):
            return rec
        return None

    def try_claim(self, session: str, path: str, title: str = "") -> dict | None:
        """Claim `path` for `session`. Returns None on success, else the live holder's record."""
        real = os.path.realpath(path)
        cp = self._claim_path(real)
        for _ in range(3):
            rec = _read_json(cp)
            if rec:
                if rec.get("session") == session:
                    return None
                if self.is_active(rec.get("session", "")):
                    return rec
                _unlink(cp)  # holder's turn is over
            try:
                fd = os.open(cp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                continue  # raced another claimer; look again
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"path": real, "session": session, "title": title, "at": time.time()}, fh)
            return None
        return _read_json(cp)

    def claims(self) -> list[dict]:
        out = []
        for p in self.claims_dir.glob("*.json"):
            rec = _read_json(p)
            if rec and self.is_active(rec.get("session", "")):
                out.append(rec)
        return sorted(out, key=lambda r: r.get("at", 0))

    # --- snapshots (the base commit_own.py diffs this chat's changes against)
    def snapshot_dir(self, session: str) -> Path:
        return self.root / "snapshots" / _safe(session)

    def snapshot(self, session: str, path: str) -> None:
        """Keep `path` as it is now, the first time `session` edits it (later edits keep the first)."""
        real = os.path.realpath(path)
        d = self.snapshot_dir(session)
        key = hashlib.sha1(real.encode("utf-8")).hexdigest()
        meta = d / f"{key}.json"
        if meta.exists():
            return
        d.mkdir(parents=True, exist_ok=True)
        exists = os.path.isfile(real)
        if exists:
            data = Path(real).read_bytes()
            tmp = d / f"{key}.base.tmp"
            tmp.write_bytes(data)
            os.replace(tmp, d / f"{key}.base")
        _write_json(meta, {"path": real, "exists": exists, "at": time.time()})

    # --- git mutex
    def git_lock(self, session: str, wait_s: float = GIT_LOCK_WAIT_S) -> bool:
        lock = self.root / "git.lock"
        deadline = time.time() + wait_s
        while True:
            try:
                lock.mkdir()
                (lock / "owner").write_text(json.dumps({"session": session, "pid": os.getpid(), "at": time.time()}))
                return True
            except FileExistsError:
                try:
                    age = time.time() - lock.stat().st_mtime
                except FileNotFoundError:
                    continue
                if age > GIT_LOCK_STALE_S:
                    self.git_unlock(force=True)
                    continue
                if time.time() > deadline:
                    return False
                time.sleep(0.15)

    def git_unlock(self, force: bool = False) -> None:
        lock = self.root / "git.lock"
        _unlink(lock / "owner")
        try:
            lock.rmdir()
        except OSError:
            pass


def _safe(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in s)[:120] or "_"


def _read_json(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json(p: Path, data: dict) -> None:
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, p)


def _unlink(p: Path) -> None:
    try:
        p.unlink()
    except OSError:
        pass


def holder_label(rec: dict) -> str:
    t = (rec.get("title") or "").strip()
    return f'the chat "{t}"' if t else f"chat {rec.get('session', '?')[:8]}"


# ------------------------------------------------------------------ Claude Code PreToolUse hook

def run_hook() -> int:
    """Claim the file an Edit/Write/MultiEdit/NotebookEdit is about to change.

    Exit 0 = go ahead. Exit 2 = refused (Claude Code shows stderr to the model)."""
    root, session = os.environ.get("KB_PARALLEL_DIR"), os.environ.get("KB_SESSION_ID")
    if not root or not session:
        return 0
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    ti = payload.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("notebook_path") or ti.get("path") or ""
    if not path:
        return 0
    if not os.path.isabs(path):
        path = os.path.join(payload.get("cwd") or os.getcwd(), path)
    reg = Registry(root)
    title = os.environ.get("KB_SESSION_TITLE", "")
    deadline = time.time() + CLAIM_WAIT_S
    rec = reg.try_claim(session, path, title)
    while rec and time.time() < deadline:
        time.sleep(1.0)
        rec = reg.try_claim(session, path, title)
    if rec:
        sys.stderr.write(
            f"KB-HARNESS PARALLEL: {path} is being edited by {holder_label(rec)}, which is still running "
            f"(waited {int(CLAIM_WAIT_S)} s). Don't edit it now: work on other files, or finish and tell the user "
            "this file is waiting on the other chat.\n"
        )
        return 2
    try:
        reg.snapshot(session, path)
    except OSError:
        pass  # best effort: commit_own.py falls back to staged hunks or the whole file
    return 0


# ------------------------------------------------------------------ git gate (called by the shim)

def _git_sub_and_args(args: list[str]) -> tuple[str, list[str]]:
    skip = False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"):
            skip = True
            continue
        if a.startswith("-"):
            continue
        return a, args[i + 1:]
    return "", []


def _has_pathspec(rest: list[str], opts_with_value: set[str]) -> bool:
    """True if the command names paths (anything after `--`, or a non-option argument)."""
    skip = False
    for a in rest:
        if skip:
            skip = False
            continue
        if a == "--":
            return True
        if a in opts_with_value:
            skip = True
            continue
        if a.startswith("-"):
            continue
        return True
    return False


COMMIT_VALUE_OPTS = {"-m", "--message", "-F", "--file", "-C", "-c", "--reuse-message", "--reedit-message",
                     "--author", "--date", "--fixup", "--squash", "-t", "--template", "--cleanup", "--trailer"}


def _commit_all(rest: list[str]) -> bool:
    """`git commit -a`, `--all`, or a short-flag cluster with `a` before any value flag (`-am`)."""
    skip = False
    for a in rest:
        if skip:
            skip = False
            continue
        if a == "--":
            return False
        if a in ("-a", "--all"):
            return True
        if a in COMMIT_VALUE_OPTS:
            skip = True
            continue
        if a.startswith("-") and not a.startswith("--") and len(a) > 2:
            for ch in a[1:]:
                if ch == "a":
                    return True
                if ch in "mFCct":  # the rest of the cluster is this flag's value
                    break
    return False


def sweeping_reason(sub: str, rest: list[str], cwd: str = ".") -> str:
    """Why this git command would take or undo another chat's changes ('' if it wouldn't)."""
    flags = set(rest)
    if sub == "add" and flags & {"-A", "--all", "-u", "--update", ".", ":/", "*", "--no-ignore-removal"}:
        return "`git add -A` / `git add .` stages other chats' files"
    if sub == "commit":
        if _commit_all(rest):
            return "`git commit -a` commits other chats' changes"
        if not _has_pathspec(rest, COMMIT_VALUE_OPTS):
            return "a bare `git commit` commits whatever is staged, including other chats' files"
    if sub == "stash":
        return "`git stash` takes other chats' uncommitted changes"
    if sub in ("checkout", "restore") and ("." in rest or ":/" in rest):
        return f"`git {sub} .` discards other chats' changes"
    if sub == "checkout" and "--" not in rest:
        # `git checkout <file>` restores a file; `git checkout <branch>` swaps the whole tree.
        names = [a for a in rest if not a.startswith("-")]
        if any(not os.path.exists(os.path.join(cwd, a)) for a in names) or not names:
            return "`git checkout <branch>` swaps the working tree under other chats"
    if sub == "reset" and not _has_pathspec(rest, set()):
        return "`git reset` without paths unstages other chats' files"
    if sub in ("rebase", "merge", "pull", "cherry-pick", "revert", "am", "switch"):
        return f"`git {sub}` rewrites the working tree under other chats"
    return ""


def run_git(real_git: str, args: list[str]) -> int:
    root, session = os.environ.get("KB_PARALLEL_DIR"), os.environ.get("KB_SESSION_ID", "")
    sub, rest = _git_sub_and_args(args)
    if not root or sub not in MUTATING_GIT:
        os.execv(real_git, [real_git, *args])
    reg = Registry(root)
    top = subprocess.run([real_git, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    repo = top.stdout.strip() if top.returncode == 0 else os.getcwd()
    others = reg.others_writing(session, repo)
    if others:
        why = sweeping_reason(sub, rest, os.getcwd())
        if why:
            names = ", ".join(holder_label(o) for o in others[:3])
            sys.stderr.write(
                f"KB-HARNESS PARALLEL: refused, because {names} is writing in this repository right now and {why}. "
                "Stage and commit only your own files by path: `git add <file>...` then "
                "`git commit -m \"...\" -- <file>...`; for files another chat also changed, "
                "`.venv/bin/python -I core/harness/commit_own.py -m \"...\" <file>...` commits only your changes.\n"
            )
            return 126
    if not reg.git_lock(session):
        sys.stderr.write("KB-HARNESS PARALLEL: another chat's git command has held the git lock for 90 s; try again shortly.\n")
        return 75
    try:
        return subprocess.run([real_git, *args]).returncode
    finally:
        reg.git_unlock()


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "hook":
        return run_hook()
    if len(argv) >= 3 and argv[1] == "git":
        return run_git(argv[2], argv[3:])
    sys.stderr.write("usage: claims.py hook | claims.py git <real-git> [args...]\n")
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv))
