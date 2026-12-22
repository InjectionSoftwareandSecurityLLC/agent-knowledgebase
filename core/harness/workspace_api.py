"""Workspace file explorer, reader, search, and atomic editor API for KB Harness.

Operates strictly within allowlisted workspace boundaries (resolved via
`HarnessConfig.resolve_allowed_path`), supporting the KB, `app_workspace`
projects, and any user-added workspace directories.
"""
import html as html_lib
import os
import shutil
import tempfile
from pathlib import Path

from .kb_api import _MD, split_front_matter

NOISE_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".next", "dist", "build"}
NOISE_FILES = {".DS_Store", "Thumbs.db"}
MAX_READ_BYTES = 1_500_000
MAX_SEARCH_WALK = 8000


def _safe_resolve(root: Path, rel_path: str) -> tuple[Path, str]:
    root_real = root.resolve()
    clean = (rel_path or "").strip().lstrip("/")
    target = (root_real / clean).resolve() if clean else root_real
    if os.path.commonpath([str(root_real), str(target)]) != str(root_real):
        raise PermissionError("Path escapes workspace boundary.")
    rel = "" if target == root_real else target.relative_to(root_real).as_posix()
    return target, rel


def _is_git_internal(rel: str) -> bool:
    parts = rel.split("/") if rel else []
    return ".git" in parts


def list_workspace_dir(root: Path, rel_path: str = "", show_hidden: bool = False) -> dict:
    target, rel = _safe_resolve(root, rel_path)
    if not target.exists():
        raise FileNotFoundError(f"Directory not found: {rel or '/'}")
    if not target.is_dir():
        raise NotADirectoryError(f"Not a directory: {rel}")

    entries: list[dict] = []
    try:
        with os.scandir(target) as it:
            for de in it:
                name = de.name
                if name in NOISE_FILES:
                    continue
                if not show_hidden and name.startswith("."):
                    continue
                if name == ".git":
                    continue
                try:
                    is_dir = de.is_dir(follow_symlinks=False)
                    if is_dir and not show_hidden and name in NOISE_DIRS:
                        continue
                    st = de.stat(follow_symlinks=False)
                except OSError:
                    continue
                child_rel = f"{rel}/{name}" if rel else name
                entries.append({
                    "name": name,
                    "path": child_rel,
                    "is_dir": is_dir,
                    "size": 0 if is_dir else st.st_size,
                    "mtime": st.st_mtime,
                    "ext": "" if is_dir else Path(name).suffix.lower(),
                })
    except PermissionError as exc:
        raise PermissionError(f"Cannot read directory: {exc}") from exc

    entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
    parent = "/".join(rel.split("/")[:-1]) if rel else None
    return {
        "path": rel,
        "parent": parent,
        "entries": entries,
    }


def search_workspace_files(root: Path, query: str, limit: int = 40) -> list[dict]:
    q = (query or "").strip().lower()
    if not q:
        return []
    terms = [t for t in q.split() if t]
    root_real = root.resolve()
    hits: list[dict] = []
    visited = 0

    for dp, dns, fns in os.walk(root_real):
        dns[:] = sorted(d for d in dns if d not in NOISE_DIRS and not d.startswith("."))
        for fn in sorted(fns):
            if fn in NOISE_FILES or fn.startswith("."):
                continue
            visited += 1
            if visited > MAX_SEARCH_WALK:
                break
            full = Path(dp) / fn
            rel = full.relative_to(root_real).as_posix()
            low_rel = rel.lower()
            low_name = fn.lower()
            if not all(t in low_rel for t in terms):
                continue
            score = 10
            if q in low_name:
                score += 40
            if low_name.startswith(q):
                score += 20
            hits.append({
                "name": fn,
                "path": rel,
                "ext": Path(fn).suffix.lower(),
                "score": score,
            })
        if visited > MAX_SEARCH_WALK:
            break

    hits.sort(key=lambda h: (-h["score"], len(h["path"]), h["path"]))
    return hits[:limit]


def read_workspace_file(root: Path, rel_path: str) -> dict:
    target, rel = _safe_resolve(root, rel_path)
    if not rel or _is_git_internal(rel):
        raise PermissionError("Cannot read this path.")
    if not target.exists():
        raise FileNotFoundError(f"File not found: {rel}")
    if target.is_dir():
        raise IsADirectoryError(f"Path is a directory: {rel}")

    st = target.stat()
    if st.st_size > MAX_READ_BYTES:
        return {
            "path": rel,
            "name": target.name,
            "ext": target.suffix.lower(),
            "size": st.st_size,
            "mtime": st.st_mtime,
            "binary": False,
            "too_large": True,
            "content": "",
            "lines": 0,
            "is_markdown": False,
            "html": "",
        }

    raw_bytes = target.read_bytes()
    sample = raw_bytes[:4096]
    if b"\x00" in sample:
        return {
            "path": rel,
            "name": target.name,
            "ext": target.suffix.lower(),
            "size": st.st_size,
            "mtime": st.st_mtime,
            "binary": True,
            "too_large": False,
            "content": "",
            "lines": 0,
            "is_markdown": False,
            "html": "",
        }

    text = raw_bytes.decode("utf-8", errors="replace")
    ext = target.suffix.lower()
    is_md = ext in (".md", ".markdown")
    rendered_html = ""
    if is_md:
        _, body = split_front_matter(text)
        rendered_html = _MD.render(body) if _MD is not None else f"<pre>{html_lib.escape(body)}</pre>"

    return {
        "path": rel,
        "name": target.name,
        "ext": ext,
        "size": st.st_size,
        "mtime": st.st_mtime,
        "binary": False,
        "too_large": False,
        "content": text,
        "lines": text.count("\n") + (1 if text else 0),
        "is_markdown": is_md,
        "html": rendered_html,
    }


def write_workspace_file(root: Path, rel_path: str, content: str, create_parents: bool = False) -> dict:
    target, rel = _safe_resolve(root, rel_path)
    if not rel or _is_git_internal(rel):
        raise PermissionError("Cannot write to this path.")
    if target.exists() and target.is_dir():
        raise IsADirectoryError(f"Path is a directory: {rel}")
    if not target.parent.exists():
        if create_parents:
            target.parent.mkdir(parents=True, exist_ok=True)
        else:
            raise FileNotFoundError(f"Parent directory does not exist: {target.parent.name}")

    encoded = content.encode("utf-8")
    if len(encoded) > MAX_READ_BYTES * 2:
        raise ValueError("File content exceeds maximum editable size.")

    fd, tmp_str = tempfile.mkstemp(prefix=".kb_edit_", suffix=".tmp", dir=str(target.parent))
    tmp = Path(tmp_str)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(encoded)
        if target.exists():
            try:
                os.chmod(tmp, target.stat().st_mode & 0o777)
            except OSError:
                pass
        os.replace(tmp, target)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise

    st = target.stat()
    ext = target.suffix.lower()
    is_md = ext in (".md", ".markdown")
    rendered_html = ""
    if is_md:
        _, body = split_front_matter(content)
        rendered_html = _MD.render(body) if _MD is not None else f"<pre>{html_lib.escape(body)}</pre>"
    return {
        "ok": True,
        "path": rel,
        "name": target.name,
        "size": st.st_size,
        "mtime": st.st_mtime,
        "lines": content.count("\n") + (1 if content else 0),
        "is_markdown": is_md,
        "html": rendered_html,
    }


def create_workspace_entry(root: Path, rel_path: str, is_dir: bool = False) -> dict:
    target, rel = _safe_resolve(root, rel_path)
    if not rel or _is_git_internal(rel):
        raise PermissionError("Cannot create at this path.")
    if target.exists():
        raise FileExistsError(f"Already exists: {rel}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if is_dir:
        target.mkdir(parents=False, exist_ok=False)
    else:
        target.write_text("", encoding="utf-8")
    return {"ok": True, "path": rel, "name": target.name, "is_dir": is_dir}


def rename_workspace_entry(root: Path, src_path: str, dst_path: str) -> dict:
    """Rename or move a file or folder within the workspace boundary."""
    src, src_rel = _safe_resolve(root, src_path)
    dst, dst_rel = _safe_resolve(root, dst_path)
    if not src_rel or _is_git_internal(src_rel):
        raise PermissionError("Cannot rename or move this path.")
    if not dst_rel or _is_git_internal(dst_rel):
        raise PermissionError("Cannot move to this destination.")
    if not src.exists() and not src.is_symlink():
        raise FileNotFoundError(f"Not found: {src_rel}")
    if src == dst:
        return {"ok": True, "old_path": src_rel, "path": dst_rel, "name": dst.name, "is_dir": src.is_dir()}
    if dst.exists() or dst.is_symlink():
        raise FileExistsError(f"Destination already exists: {dst_rel}")
    if src.is_dir():
        try:
            dst.relative_to(src)
            raise ValueError("Cannot move a folder inside itself.")
        except ValueError as e:
            if "inside itself" in str(e):
                raise
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return {"ok": True, "old_path": src_rel, "path": dst_rel, "name": dst.name, "is_dir": dst.is_dir()}


def delete_workspace_entry(root: Path, rel_path: str, recursive: bool = False) -> dict:
    """Delete a file or folder within the workspace boundary."""
    target, rel = _safe_resolve(root, rel_path)
    if not rel or _is_git_internal(rel):
        raise PermissionError("Cannot delete this path.")
    if not target.exists() and not target.is_symlink():
        raise FileNotFoundError(f"Not found: {rel}")
    is_dir = target.is_dir() and not target.is_symlink()
    if is_dir:
        has_children = any(target.iterdir())
        if has_children and not recursive:
            raise ValueError("Folder is not empty (pass recursive=true to delete its contents).")
        if has_children:
            shutil.rmtree(target)
        else:
            target.rmdir()
    else:
        target.unlink()
    return {"ok": True, "path": rel, "is_dir": is_dir}
