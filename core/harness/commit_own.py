"""Commit only this chat's changes to files other chats are also changing.

    .venv/bin/python -I core/harness/commit_own.py -m "message" [--dry-run] <file>...

When several chats share a working tree, a file can hold this chat's edits and another chat's
uncommitted edits at once. `git commit -- <file>` would take both, and a bare `git commit` is
refused while others are writing (it takes whatever is staged). This tool commits just this
chat's part of each file, in a private index, so nothing else in the shared index or working
tree is touched.

This chat's part of a file is, in order of preference:
  1. snapshot: the change since this chat first edited the file. The edit hook in claims.py
     keeps a copy of each file the first time a chat edits it; the change (working tree minus
     that copy) is merged onto the file as last committed (`git merge-file`). If it overlaps
     another chat's committed change the tool stops and says so; nothing is committed.
  2. staged: if there is no snapshot but the file's staged version differs from HEAD, the
     staged version (hunks this chat staged itself, e.g. with `git update-index --cacheinfo`).
  3. whole file: otherwise the working-tree file, but only with `--whole` (it may hold another
     chat's edits), or when nothing else in it differs from HEAD's version but this chat's.

Then: one commit on the current branch from HEAD plus those versions, made under the parallel
chats' git lock and moved onto the branch only if HEAD hasn't moved meanwhile; the shared
index is updated for those files only where it still held HEAD's (or this chat's) version;
the used snapshots are deleted. Session and lock directory come from KB_SESSION_ID and
KB_PARALLEL_DIR (set by the harness); without them it still works, minus the lock and snapshots.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from claims import Registry  # noqa: E402  (claims.py imports nothing local)


def real_git() -> str:
    """Git itself, not the harness's guard shim (which would wait on the lock this tool holds)."""
    for cand in (os.environ.get("KB_REAL_GIT", ""), "/opt/homebrew/bin/git", "/usr/local/bin/git", "/usr/bin/git"):
        if cand and os.access(cand, os.X_OK):
            return cand
    return "git"


GIT = real_git()


class Refused(Exception):
    pass


def git(*args: str, input: bytes | None = None, env: dict | None = None, check: bool = True) -> bytes:
    r = subprocess.run([GIT, *args], input=input, capture_output=True, env=env)
    if check and r.returncode != 0:
        raise Refused(f"git {' '.join(args[:3])}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def blob_of(spec: str) -> bytes | None:
    r = subprocess.run([GIT, "cat-file", "-p", spec], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def index_entry(rel: str) -> tuple[str, str] | None:
    """(mode, sha) of the shared index's entry for rel, or None."""
    out = git("ls-files", "-s", "--", rel).decode().strip()
    if not out:
        return None
    mode, sha, _stage = out.split("\t", 1)[0].split(" ")
    return mode, sha


def head_entry(rel: str) -> tuple[str, str] | None:
    out = git("ls-tree", "HEAD", "--", rel).decode().strip()
    if not out:
        return None
    meta = out.split("\t", 1)[0].split(" ")
    return meta[0], meta[2]


def merge_onto_head(rel: str, base: bytes, mine: bytes, head: bytes) -> bytes:
    """HEAD's version plus (mine - base). Refuses on overlap."""
    with tempfile.TemporaryDirectory(prefix="kb-commit-own-") as td:
        paths = {}
        for name, data in (("head", head), ("base", base), ("mine", mine)):
            paths[name] = os.path.join(td, name)
            Path(paths[name]).write_bytes(data)
        r = subprocess.run([GIT, "merge-file", "-p", "-L", "HEAD", "-L", "before this chat", "-L", "this chat",
                            paths["head"], paths["base"], paths["mine"]], capture_output=True)
        if r.returncode != 0:
            raise Refused(f"{rel}: this chat's changes overlap changes committed by someone else since; "
                          "resolve by hand (nothing was committed)")
        return r.stdout


def pick(rel: str, reg: Registry | None, session: str, whole: bool) -> tuple[bytes | None, str, Path | None]:
    """This chat's version of rel: (content or None for a deletion, how, snapshot meta to delete)."""
    work = Path(rel)
    mine = work.read_bytes() if work.is_file() else None
    head = blob_of(f"HEAD:{rel}")
    if reg and session:
        key = hashlib.sha1(os.path.realpath(rel).encode("utf-8")).hexdigest()
        d = reg.snapshot_dir(session)
        meta = d / f"{key}.json"
        if meta.exists():
            base_p = d / f"{key}.base"
            base = base_p.read_bytes() if base_p.exists() else None
            if mine is None:
                return None, "snapshot (deleted)", meta
            if base is None or head is None:  # new file, or new to HEAD
                return mine, "snapshot (new file)", meta
            if base == head:
                return mine, "snapshot", meta
            return merge_onto_head(rel, base, mine, head), "snapshot, merged onto HEAD", meta
    if mine == head:
        return head, "unchanged", None
    staged = blob_of(f":{rel}")
    if staged is not None and staged != head:
        return staged, "staged", None
    if whole or head is None:
        return mine, "whole file", None
    raise Refused(f"{rel}: no snapshot of it from before this chat's edits and nothing staged; stage your hunks, "
                  "or pass --whole if every change in it is this chat's")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Commit only this chat's changes to the given files.")
    ap.add_argument("-m", "--message", required=True)
    ap.add_argument("--whole", action="store_true", help="files with no snapshot and nothing staged: take the whole working file")
    ap.add_argument("--dry-run", action="store_true", help="show what each file contributes; commit nothing")
    ap.add_argument("files", nargs="+")
    a = ap.parse_args(argv)

    top = git("rev-parse", "--show-toplevel").decode().strip()
    os.chdir(top)
    rels = [os.path.relpath(os.path.realpath(f), top) if os.path.isabs(f) else os.path.normpath(f) for f in a.files]
    root, session = os.environ.get("KB_PARALLEL_DIR", ""), os.environ.get("KB_SESSION_ID", "")
    reg = Registry(root) if root else None
    locked = False
    if reg and not a.dry_run:
        if not reg.git_lock(session or "commit_own"):
            print("commit_own: another chat's git command has held the git lock for 90 s; try again shortly.", file=sys.stderr)
            return 75
        locked = True
    try:
        old_head = git("rev-parse", "HEAD").decode().strip()
        branch = git("symbolic-ref", "-q", "HEAD", check=False).decode().strip()
        if not branch:
            raise Refused("HEAD is detached; commit_own only commits onto a branch")
        picks = []
        for rel in rels:
            content, how, meta = pick(rel, reg, session, a.whole)
            head = blob_of(f"HEAD:{rel}")
            if content == head:
                print(f"  {rel}: no change of this chat's to commit ({how})")
                continue
            picks.append((rel, content, how, meta))
            print(f"  {rel}: {how}")
        if not picks:
            print("commit_own: nothing to commit")
            return 1
        if a.dry_run:
            return 0
        with tempfile.TemporaryDirectory(prefix="kb-commit-own-idx-") as td:
            env = dict(os.environ, GIT_INDEX_FILE=os.path.join(td, "index"))
            git("read-tree", "HEAD", env=env)
            new_entries = {}
            for rel, content, _how, _meta in picks:
                if content is None:
                    git("update-index", "--force-remove", "--", rel, env=env)
                    new_entries[rel] = None
                    continue
                sha = git("hash-object", "-w", "--stdin", input=content).decode().strip()
                he = head_entry(rel)
                mode = he[0] if he else ("100755" if os.access(rel, os.X_OK) else "100644")
                git("update-index", "--add", "--cacheinfo", f"{mode},{sha},{rel}", env=env)
                new_entries[rel] = (mode, sha)
            tree = git("write-tree", env=env).decode().strip()
        commit = git("commit-tree", tree, "-p", old_head, input=a.message.encode()).decode().strip()
        # Moves the branch only if it still points at old_head (another chat may have committed).
        git("update-ref", "-m", "commit_own", branch, commit, old_head)
        # Shared index: for these files only, follow the new commit where it still held HEAD's
        # old version or this chat's staged version; anything else staged there is left alone.
        for rel, content, how, meta in picks:
            ie, he = index_entry(rel), None
            old_sha = git("rev-parse", f"{old_head}:{rel}", check=False).decode().strip()
            ne = new_entries[rel]
            if ie is None or ie[1] == old_sha or (how == "staged") or (ne and ie[1] == ne[1]):
                if ne is None:
                    git("update-index", "--force-remove", "--", rel)
                else:
                    git("update-index", "--add", "--cacheinfo", f"{ne[0]},{ne[1]},{rel}")
            if meta is not None:
                for p in (meta, meta.with_suffix(".base")):
                    try:
                        p.unlink()
                    except FileNotFoundError:
                        pass
        print(git("log", "--oneline", "-1", commit).decode().strip())
        return 0
    except Refused as exc:
        print(f"commit_own: {exc}", file=sys.stderr)
        return 2
    finally:
        if locked:
            reg.git_unlock()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
