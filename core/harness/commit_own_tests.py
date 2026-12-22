"""Tests for commit_own.py: two chats sharing one working tree (temporary git repos, no network)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOL = HERE / "commit_own.py"
CLAIMS = HERE / "claims.py"
GIT = "/opt/homebrew/bin/git" if os.access("/opt/homebrew/bin/git", os.X_OK) else "/usr/bin/git"


def run(repo, *args, env=None, check=True):
    r = subprocess.run(list(args), cwd=repo, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise AssertionError(f"{args}: {r.stdout}{r.stderr}")
    return r


def git(repo, *args):
    return run(repo, GIT, *args).stdout


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.invalid")
    git(repo, "config", "user.name", "t")
    (repo / "shared.txt").write_text("".join(f"line {i}\n" for i in range(1, 21)))
    (repo / "other.txt").write_text("theirs\n")
    git(repo, "add", "shared.txt", "other.txt")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def env_for(tmp_path, session):
    return dict(os.environ, KB_PARALLEL_DIR=str(tmp_path / "parallel"), KB_SESSION_ID=session, KB_REAL_GIT=GIT)


def edit_as(repo, env, rel, change):
    """An Edit by one chat: the hook claims the file (and snapshots it), then the edit lands."""
    payload = json.dumps({"tool_input": {"file_path": str(repo / rel)}, "cwd": str(repo)})
    subprocess.run([sys.executable, "-I", str(CLAIMS), "hook"], input=payload, text=True, env=env, check=True)
    p = repo / rel
    p.write_text(change(p.read_text()))


def end_turn(tmp_path, session):
    sys.path.insert(0, str(HERE))
    from claims import Registry
    Registry(tmp_path / "parallel").end(session)


def commit_own(repo, env, *args, check=True):
    return run(repo, sys.executable, "-I", str(TOOL), *args, env=env, check=check)


def test_commits_only_this_chats_hunk_of_a_shared_file(repo, tmp_path):
    a, b = env_for(tmp_path, "chat-a"), env_for(tmp_path, "chat-b")
    edit_as(repo, a, "shared.txt", lambda t: t.replace("line 2\n", "line 2 (chat A)\n"))
    end_turn(tmp_path, "chat-a")
    edit_as(repo, b, "shared.txt", lambda t: t.replace("line 18\n", "line 18 (chat B)\n"))
    # chat B's base snapshot already holds A's edit, so B commits only its own line.
    out = commit_own(repo, b, "-m", "B's change", "shared.txt").stdout
    assert "snapshot" in out
    committed = git(repo, "show", "HEAD:shared.txt")
    assert "line 18 (chat B)" in committed and "chat A" not in committed
    # A's edit is still uncommitted in the working tree, and the shared index matches HEAD for B's part.
    assert "line 2 (chat A)" in (repo / "shared.txt").read_text()
    assert git(repo, "diff", "--cached", "--name-only").strip() == ""


def test_other_chats_staged_files_are_not_swept_up(repo, tmp_path):
    a, b = env_for(tmp_path, "chat-a"), env_for(tmp_path, "chat-b")
    (repo / "other.txt").write_text("theirs, edited and staged by chat A\n")
    git(repo, "add", "other.txt")
    edit_as(repo, b, "shared.txt", lambda t: t.replace("line 5\n", "line 5 (B)\n"))
    commit_own(repo, b, "-m", "B only", "shared.txt")
    assert git(repo, "show", "--name-only", "--format=", "HEAD").split() == ["shared.txt"]
    assert git(repo, "diff", "--cached", "--name-only").split() == ["other.txt"]  # A's staging intact


def test_staged_hunks_when_there_is_no_snapshot(repo, tmp_path):
    b = env_for(tmp_path, "chat-b")
    text = (repo / "shared.txt").read_text()
    mine = text.replace("line 7\n", "line 7 (staged by B)\n")
    sha = subprocess.run([GIT, "hash-object", "-w", "--stdin"], cwd=repo, input=mine, capture_output=True, text=True).stdout.strip()
    git(repo, "update-index", "--cacheinfo", f"100644,{sha},shared.txt")
    (repo / "shared.txt").write_text(mine.replace("line 9\n", "line 9 (someone else, unstaged)\n"))
    out = commit_own(repo, b, "-m", "staged", "shared.txt").stdout
    assert "staged" in out
    committed = git(repo, "show", "HEAD:shared.txt")
    assert "staged by B" in committed and "someone else" not in committed


def test_refuses_without_snapshot_or_staging_unless_whole(repo, tmp_path):
    b = env_for(tmp_path, "chat-b")
    (repo / "shared.txt").write_text("rewritten\n")
    r = commit_own(repo, b, "-m", "x", "shared.txt", check=False)
    assert r.returncode == 2 and "--whole" in r.stderr
    assert git(repo, "log", "--oneline").count("\n") == 1
    commit_own(repo, b, "-m", "whole", "--whole", "shared.txt")
    assert git(repo, "show", "HEAD:shared.txt") == "rewritten\n"


def test_merges_onto_a_head_that_moved_and_refuses_overlap(repo, tmp_path):
    b = env_for(tmp_path, "chat-b")
    edit_as(repo, b, "shared.txt", lambda t: t.replace("line 15\n", "line 15 (B)\n"))
    # Another chat commits a different line of the same file meanwhile.
    head_text = git(repo, "show", "HEAD:shared.txt").replace("line 3\n", "line 3 (committed by A)\n")
    sha = subprocess.run([GIT, "hash-object", "-w", "--stdin"], cwd=repo, input=head_text, capture_output=True, text=True).stdout.strip()
    git(repo, "update-index", "--cacheinfo", f"100644,{sha},shared.txt")
    git(repo, "commit", "-q", "-m", "A")
    git(repo, "update-index", "--cacheinfo", f"100644,{sha},shared.txt")
    out = commit_own(repo, b, "-m", "B", "shared.txt").stdout
    assert "merged onto HEAD" in out
    committed = git(repo, "show", "HEAD:shared.txt")
    assert "line 3 (committed by A)" in committed and "line 15 (B)" in committed

    # Overlap: B edits a line A then changes differently in a commit -> refused, nothing committed.
    edit_as(repo, b, "shared.txt", lambda t: t.replace("line 11\n", "line 11 (B)\n"))
    head_text = git(repo, "show", "HEAD:shared.txt").replace("line 11\n", "line 11 (A)\n")
    sha = subprocess.run([GIT, "hash-object", "-w", "--stdin"], cwd=repo, input=head_text, capture_output=True, text=True).stdout.strip()
    git(repo, "update-index", "--cacheinfo", f"100644,{sha},shared.txt")
    git(repo, "commit", "-q", "-m", "A2")
    before = git(repo, "rev-parse", "HEAD")
    r = commit_own(repo, b, "-m", "B2", "shared.txt", check=False)
    assert r.returncode == 2 and "overlap" in r.stderr and git(repo, "rev-parse", "HEAD") == before


def test_snapshot_is_used_once_then_dropped(repo, tmp_path):
    b = env_for(tmp_path, "chat-b")
    edit_as(repo, b, "shared.txt", lambda t: t.replace("line 1\n", "line 1 (B)\n"))
    commit_own(repo, b, "-m", "one", "shared.txt")
    snaps = list((tmp_path / "parallel" / "snapshots" / "chat-b").glob("*"))
    assert snaps == []
    r = commit_own(repo, b, "-m", "again", "shared.txt", check=False)
    assert r.returncode == 1 and "nothing to commit" in r.stdout
