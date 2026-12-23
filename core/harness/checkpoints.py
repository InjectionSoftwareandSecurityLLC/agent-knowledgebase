"""Non-invasive git workspace checkpoints, file rewind, and live diff inspection.

Captures pre-turn workspace snapshots using a temporary `GIT_INDEX_FILE` +
`git write-tree` so snapshots NEVER pollute `git status`, `git stash`, or the
user's real git staging index. Restoring a checkpoint safely reverts modified
tracked files back to the exact pre-turn tree snapshot.
"""
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


def _run_git(cwd: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )


def is_git_repo(workspace_path: str) -> bool:
    r = _run_git(workspace_path, "rev-parse", "--is-inside-work-tree")
    return r.returncode == 0 and r.stdout.strip() == "true"


def _copy_index(workspace_path: str, dest: str) -> bool:
    r = _run_git(workspace_path, "rev-parse", "--git-path", "index")
    src = os.path.join(workspace_path, r.stdout.strip())  # an absolute path wins the join
    if r.returncode != 0 or not os.path.isfile(src):
        return False
    try:
        shutil.copyfile(src, dest)
        return True
    except OSError:
        return False


def create_checkpoint(workspace_path: str) -> dict | None:
    """Capture the exact tracked+untracked working-tree state as a git tree SHA
    without touching the repository's real index or stash. None if there is nothing to capture
    or git is too slow: a busy disk costs the turn its rewind point, never the turn itself."""
    try:
        return _snapshot(workspace_path)
    except subprocess.TimeoutExpired:
        return None


def _snapshot(workspace_path: str) -> dict | None:
    if not is_git_repo(workspace_path):
        return None
    head_r = _run_git(workspace_path, "rev-parse", "HEAD")
    head_sha = head_r.stdout.strip() if head_r.returncode == 0 else ""

    fd, tmp_idx = tempfile.mkstemp(prefix="kb-ckpt-idx-")
    os.close(fd)
    env = dict(os.environ, GIT_INDEX_FILE=tmp_idx)
    try:
        # Start from a copy of the real index: it remembers each file's size and time, so `add -A`
        # reads only what changed. From an empty index it would re-read every file on every turn.
        if not _copy_index(workspace_path, tmp_idx):
            os.unlink(tmp_idx)  # git read-tree creates a fresh index file cleanly
            if head_sha:
                _run_git(workspace_path, "read-tree", head_sha, env=env)
        add_r = _run_git(workspace_path, "add", "-A", env=env)
        if add_r.returncode != 0:
            return None
        tree_r = _run_git(workspace_path, "write-tree", env=env)
        if tree_r.returncode != 0 or not tree_r.stdout.strip():
            return None
        return {
            "tree_sha": tree_r.stdout.strip(),
            "head_sha": head_sha,
            "created_at": time.time(),
        }
    finally:
        try:
            os.unlink(tmp_idx)
        except OSError:
            pass


def restore_checkpoint(workspace_path: str, checkpoint: dict, only_paths: list[str] | None = None) -> dict:
    """Restore workspace files to a previously captured git tree SHA.

    `only_paths` (absolute or workspace-relative) limits the restore to those files, so a
    rewind in one chat leaves other chats' changes alone. An empty list restores nothing."""
    if not checkpoint or not checkpoint.get("tree_sha"):
        return {"ok": False, "message": "No filesystem checkpoint recorded for this turn."}
    if not is_git_repo(workspace_path):
        return {"ok": False, "message": "Workspace is not a git repository."}

    tree_sha = str(checkpoint["tree_sha"]).strip()
    # Verify tree object exists in git object store.
    chk = _run_git(workspace_path, "cat-file", "-t", tree_sha)
    if chk.returncode != 0 or chk.stdout.strip() != "tree":
        return {"ok": False, "message": f"Checkpoint tree {tree_sha[:10]} is no longer in git object store."}

    # Find files that exist now (tracked + untracked non-ignored) vs checkpoint tree.
    cur_ckpt = create_checkpoint(workspace_path)
    diff_files = []
    if cur_ckpt and cur_ckpt.get("tree_sha"):
        dr = _run_git(workspace_path, "diff-tree", "-r", "--name-status", tree_sha, cur_ckpt["tree_sha"])
        for ln in dr.stdout.splitlines():
            parts = ln.split("\t", 1)
            if len(parts) == 2:
                diff_files.append((parts[0].strip(), parts[1].strip()))

    ws_real = os.path.realpath(workspace_path)
    if only_paths is not None:
        wanted = set()
        for p in only_paths:
            full = os.path.realpath(p if os.path.isabs(p) else os.path.join(ws_real, p))
            if os.path.commonpath([ws_real, full]) == ws_real:
                wanted.add(os.path.relpath(full, ws_real).replace(os.sep, "/"))
        diff_files = [(st, rel) for st, rel in diff_files if rel in wanted]
        if not diff_files:
            return {"ok": True, "tree_sha": tree_sha[:10], "reverted_count": 0, "removed_new_files": 0,
                    "message": "No files this chat edited have changed since that point; nothing to restore."}

    # Remove files that were newly added after the checkpoint.
    removed = 0
    for status, rel in diff_files:
        if status == "A":
            target = os.path.realpath(os.path.join(ws_real, rel))
            if os.path.commonpath([ws_real, target]) == ws_real and os.path.isfile(target):
                try:
                    os.unlink(target)
                    removed += 1
                except OSError:
                    pass

    # Restore all files from checkpoint tree using a temporary index (never touches real index).
    fd, tmp_idx = tempfile.mkstemp(prefix="kb-restore-idx-")
    os.close(fd)
    try:
        os.unlink(tmp_idx)
    except OSError:
        pass
    env = dict(os.environ, GIT_INDEX_FILE=tmp_idx)
    try:
        r1 = _run_git(workspace_path, "read-tree", tree_sha, env=env)
        if r1.returncode != 0:
            return {"ok": False, "message": r1.stderr.strip() or "git read-tree failed."}
        if only_paths is not None:
            keep = [rel for st, rel in diff_files if st != "A"]
            r2 = _run_git(workspace_path, "checkout-index", "-f", "--", *keep, env=env) if keep else r1
        else:
            r2 = _run_git(workspace_path, "checkout-index", "-a", "-f", env=env)
        if r2.returncode != 0:
            return {"ok": False, "message": r2.stderr.strip() or "git checkout-index failed."}
    finally:
        try:
            os.unlink(tmp_idx)
        except OSError:
            pass

    return {
        "ok": True,
        "tree_sha": tree_sha[:10],
        "reverted_count": len(diff_files),
        "removed_new_files": removed,
        "message": (f"Restored this chat's {len(diff_files)} edited file(s) to checkpoint {tree_sha[:10]}; other chats' changes were left alone."
                    if only_paths is not None else
                    f"Restored workspace to checkpoint {tree_sha[:10]} ({len(diff_files)} file change(s) undone)."),
    }


def workspace_diff(workspace_path: str, max_bytes: int = 120_000) -> dict:
    """Return changed file summary and unified diff for any git workspace."""
    if not is_git_repo(workspace_path):
        return {"is_git": False, "files": [], "diff": ""}
    st = _run_git(workspace_path, "status", "--porcelain")
    files = []
    for ln in st.stdout.splitlines():
        if len(ln) >= 4:
            files.append({"status": ln[:2].strip() or "M", "path": ln[3:]})
    df = _run_git(workspace_path, "diff", "HEAD")
    diff_text = df.stdout
    truncated = False
    if len(diff_text) > max_bytes:
        diff_text = diff_text[:max_bytes] + "\n... (diff truncated)"
        truncated = True
    return {
        "is_git": True,
        "files": files,
        "diff": diff_text,
        "truncated": truncated,
    }
