#!/usr/bin/env python3
"""Serialized git sync, gated commit, and manual-approval push helper for the KB.

Prevents concurrent git index collisions across devices and web sessions by
serializing all git mutations behind `<git-common-dir>/kb-git.lock`, enforcing
fast-forward pulls, running `integrity_check.py --quick` inside the lock before
commits, and requiring an explicit `--confirm` flag for every push (matching
core/conventions/git.md).

Usage:
  .venv/bin/python -I core/skills/wiki_tools/kb_sync.py status [--json]
  .venv/bin/python -I core/skills/wiki_tools/kb_sync.py pull [--remote origin] [--dry-run]
  .venv/bin/python -I core/skills/wiki_tools/kb_sync.py commit -m "msg" [--all | -- PATH ...] [--skip-gate] [--dry-run]
  .venv/bin/python -I core/skills/wiki_tools/kb_sync.py push [--remote origin] --confirm [--dry-run]

Exit codes:
  0  Success
  1  Refused (dirty tree on pull, detached HEAD, diverged branch, integrity failure, missing --confirm, or git error)
  2  Bad arguments
"""
import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import time

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
URL_CRED_RE = re.compile(r"(https?://)([^/@\s]+)@")


def _kb_python():
    venv_py = os.path.join(ROOT, ".venv", "bin", "python")
    return venv_py if os.path.exists(venv_py) else sys.executable


def run_git(*args, check=False):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=check)


def _lock_path():
    r = run_git("rev-parse", "--git-common-dir")
    if r.returncode == 0 and r.stdout.strip():
        gd = r.stdout.strip()
        if not os.path.isabs(gd):
            gd = os.path.normpath(os.path.join(ROOT, gd))
        return os.path.join(gd, "kb-git.lock")
    return os.path.join(ROOT, ".git", "kb-git.lock")


def _redact_url(url: str) -> str:
    return URL_CRED_RE.sub(r"\1***@", url)


@contextlib.contextmanager
def git_lock(timeout=30.0):
    """Exclusive cross-process advisory lock around git mutations."""
    lp = _lock_path()
    os.makedirs(os.path.dirname(lp), exist_ok=True)
    fh = open(lp, "a+", encoding="utf-8")
    deadline = time.monotonic() + timeout
    acquired = False
    try:
        if fcntl is not None:
            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    acquired = True
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Timed out waiting for {lp}")
                    time.sleep(0.15)
        fh.seek(0)
        fh.truncate()
        fh.write(json.dumps({"pid": os.getpid(), "time": time.time()}))
        fh.flush()
        yield
    finally:
        if acquired and fcntl is not None:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def get_status():
    br_r = run_git("branch", "--show-current")
    branch = br_r.stdout.strip() if br_r.returncode == 0 else ""
    detached = not bool(branch)
    if detached:
        branch = "(detached)"

    remotes_raw = run_git("remote", "-v").stdout.strip().splitlines()
    remotes = {}
    for ln in remotes_raw:
        parts = ln.split()
        if len(parts) >= 2:
            remotes[parts[0]] = _redact_url(parts[1])

    st_r = run_git("status", "--porcelain")
    if st_r.returncode != 0:
        return {
            "error": (st_r.stderr or st_r.stdout or "git status failed").strip(),
            "branch": branch,
            "detached": detached,
            "clean": False,
            "remotes": remotes,
        }
    porcelain = st_r.stdout.splitlines()
    staged, modified, untracked = [], [], []
    for ln in porcelain:
        if len(ln) < 4:
            continue
        x, y, path = ln[0], ln[1], ln[3:]
        if x == "?" and y == "?":
            untracked.append(path)
        else:
            if x != " ":
                staged.append(path)
            if y != " ":
                modified.append(path)

    ahead, behind, upstream = 0, 0, None
    up = run_git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if up.returncode == 0:
        upstream = up.stdout.strip()
        ab = run_git("rev-list", "--left-right", "--count", f"HEAD...{upstream}")
        if ab.returncode == 0:
            parts = ab.stdout.strip().split()
            if len(parts) == 2:
                ahead, behind = int(parts[0]), int(parts[1])

    head_sha = run_git("rev-parse", "--short", "HEAD").stdout.strip()
    head_msg = run_git("log", "-1", "--pretty=%s").stdout.strip()

    return {
        "branch": branch,
        "detached": detached,
        "head": head_sha,
        "last_commit": head_msg,
        "remotes": remotes,
        "upstream": upstream,
        "ahead": ahead,
        "behind": behind,
        "clean": len(porcelain) == 0,
        "staged": staged,
        "modified": modified,
        "untracked": untracked,
    }


def cmd_status(args):
    st = get_status()
    if args.json:
        print(json.dumps(st, indent=2))
        return 0 if "error" not in st else 1
    if "error" in st:
        print(f"error: {st['error']}", file=sys.stderr)
        return 1
    print(f"Branch:   {st['branch']} @ {st['head']} ({st['last_commit']})")
    print(f"Remotes:  {st['remotes'] or 'none (local-only)'}")
    if st["upstream"]:
        print(f"Upstream: {st['upstream']} (ahead {st['ahead']}, behind {st['behind']})")
    print(f"Tree:     {'clean' if st['clean'] else 'dirty'} "
          f"(staged={len(st['staged'])}, modified={len(st['modified'])}, untracked={len(st['untracked'])})")
    return 0


def cmd_pull(args):
    with git_lock():
        st = get_status()
        if "error" in st:
            print(f"error: {st['error']}", file=sys.stderr)
            return 1
        if st.get("detached"):
            print("error: HEAD is detached; checkout a branch before pulling.", file=sys.stderr)
            return 1
        if args.remote not in st["remotes"]:
            print(f"error: remote '{args.remote}' is not configured. Add a private remote first.", file=sys.stderr)
            return 1
        if not st["clean"]:
            print("error: working tree is dirty; commit or stash local changes before pulling.", file=sys.stderr)
            return 1
        if args.dry_run:
            print(f"[dry-run] would fetch {args.remote} and run git pull --ff-only {args.remote} {st['branch']}")
            return 0
        rf = run_git("fetch", "--", args.remote)
        if rf.returncode != 0:
            print(rf.stderr or rf.stdout, file=sys.stderr)
            return 1
        rp = run_git("pull", "--ff-only", "--", args.remote, st["branch"])
        print((rp.stdout + rp.stderr).strip())
        if rp.returncode != 0:
            print("hint: branches diverged; resolve manually rather than auto-merging.", file=sys.stderr)
            return 1
    return 0


def cmd_commit(args):
    if not args.message.strip():
        print("error: commit message must not be empty.", file=sys.stderr)
        return 2
    files = list(args.files or []) + list(args.paths or [])
    for f in files:
        if f.startswith("-"):
            print(f"error: invalid file path '{f}' (must not start with '-').", file=sys.stderr)
            return 2
    if not args.all and not files:
        print("error: specify --all or explicit paths (after --).", file=sys.stderr)
        return 2

    with git_lock():
        if not args.skip_gate:
            ic = os.path.join(ROOT, "core", "skills", "integrity", "integrity_check.py")
            rg = subprocess.run([_kb_python(), "-I", ic, "--quick"], cwd=ROOT, capture_output=True, text=True)
            if rg.returncode != 0:
                print("error: integrity_check.py --quick failed; refusing to commit:\n" + rg.stdout + rg.stderr, file=sys.stderr)
                return 1

        if args.dry_run:
            target = "all tracked/untracked changes" if args.all else ", ".join(files)
            print(f"[dry-run] would stage ({target}) and commit: {args.message}")
            return 0

        if args.all:
            ra = run_git("add", "-A")
        else:
            ra = run_git("add", "--", *files)
        if ra.returncode != 0:
            print(ra.stderr or ra.stdout, file=sys.stderr)
            return 1
        staged = run_git("diff", "--cached", "--name-only").stdout.strip().splitlines()
        if not staged:
            print("nothing staged to commit.")
            return 0
        rc = run_git("commit", "-m", args.message)
        print((rc.stdout + rc.stderr).strip())
        return rc.returncode


def cmd_push(args):
    if not args.confirm:
        print("refused: pushing requires explicit --confirm (one approval covers one push).", file=sys.stderr)
        return 1
    with git_lock():
        st = get_status()
        if "error" in st:
            print(f"error: {st['error']}", file=sys.stderr)
            return 1
        if st.get("detached"):
            print("error: HEAD is detached; checkout a branch before pushing.", file=sys.stderr)
            return 1
        if args.remote not in st["remotes"]:
            print(f"error: remote '{args.remote}' is not configured.", file=sys.stderr)
            return 1
        if args.dry_run:
            print(f"[dry-run] would push {st['branch']} to {args.remote}")
            return 0
        rp = run_git("push", "--", args.remote, st["branch"])
        print((rp.stdout + rp.stderr).strip())
        return rp.returncode


def main(argv=None):
    ap = argparse.ArgumentParser(description="Serialized KB git sync helper.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status", help="Show git branch, remote, ahead/behind, and tree cleanliness")
    p_st.add_argument("--json", action="store_true")
    p_st.set_defaults(fn=cmd_status)

    p_pl = sub.add_parser("pull", help="Fetch and fast-forward pull from private remote")
    p_pl.add_argument("--remote", default="origin")
    p_pl.add_argument("--dry-run", action="store_true")
    p_pl.set_defaults(fn=cmd_pull)

    p_cm = sub.add_parser("commit", help="Gate with integrity_check --quick and commit under lock")
    p_cm.add_argument("-m", "--message", required=True)
    p_cm.add_argument("--files", nargs="+", default=[])
    p_cm.add_argument("paths", nargs="*", help="Paths to stage (pass after --)")
    p_cm.add_argument("--all", action="store_true")
    p_cm.add_argument("--skip-gate", action="store_true")
    p_cm.add_argument("--dry-run", action="store_true")
    p_cm.set_defaults(fn=cmd_commit)

    p_ps = sub.add_parser("push", help="Push to remote (requires explicit --confirm)")
    p_ps.add_argument("--remote", default="origin")
    p_ps.add_argument("--confirm", action="store_true", help="Explicit one-time maintainer confirmation")
    p_ps.add_argument("--dry-run", action="store_true")
    p_ps.set_defaults(fn=cmd_push)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
