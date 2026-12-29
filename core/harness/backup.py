"""Full KB Harness export & import (migration bundle) support.

Creates and restores portable `.tar.gz` archives containing:
  - `config/`: harness config.json (auth, TOTP, persona, combos, appearance),
    safe online SQLite backup of harness.db, optional livekit.json / voice data,
    journals, and review queue.
  - `kb/`: core/identity.md, core/state.md, core/tasks.md, core/efficiency_ledger.md,
    and all `wiki/` + `skills/` Markdown/assets.
  - `kb_bundle_manifest.json`: metadata for post-import verification & onboarding.

Security:
  - Rejects path traversal (`..`), absolute paths, symlinks, and device files on import.
  - Preserves 0600 permissions on secret files (`config.json`, `livekit.json`, `harness.db`).
  - Rewrites `kb_root` to the target host's path so migrated installs boot cleanly.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import platform
import sqlite3
import tarfile
import tempfile
from pathlib import Path
from typing import Any

MANIFEST_NAME = "kb_bundle_manifest.json"
BUNDLE_VERSION = 1

CONFIG_FILES_BASE = (
    "config.json",
    "review_queue.json",
    "quota_state.json",
    "model_usage.json",
    "gemini_usage.json",
)
CONFIG_FILES_VOICE = (
    "livekit.json",
    "provider_keys.json",
    "voice_history.json",
    "wake_templates.json",
)
CONFIG_DIRS_BASE = ("journals",)
CONFIG_DIRS_VOICE = ("custom_voice",)

KB_ROOT_FILES = (
    "core/identity.md",
    "core/state.md",
    "core/tasks.md",
    "core/efficiency_ledger.md",
)
KB_CONTENT_DIRS = ("wiki", "skills")
SKIP_NAMES = {".git", ".venv", "__pycache__", "node_modules", ".DS_Store"}

# OAuth / API-key sign-in guidance for adapters that cannot carry OS keychain tokens across hosts.
ADAPTER_AUTH_HINTS: dict[str, dict[str, str]] = {
    "claude": {
        "cmd": "claude login",
        "url": "https://console.anthropic.com/",
        "note": "Sign in via OAuth (`claude login`) or set `ANTHROPIC_API_KEY`.",
    },
    "gemini": {
        "cmd": "gemini",
        "url": "https://aistudio.google.com/apikey",
        "note": "Run `gemini` once to complete Google OAuth, or set `GEMINI_API_KEY`.",
    },
    "opencode": {
        "cmd": "opencode auth login",
        "url": "https://opencode.ai/docs",
        "note": "Free Zen models work without login; run `opencode auth login` for paid providers.",
    },
    "pi": {
        "cmd": "pi",
        "url": "https://github.com/badlogic/pi-mono",
        "note": "Configure provider API keys (Anthropic/OpenAI/Google) via environment or Pi config.",
    },
    "agy": {
        "cmd": "agy auth login",
        "url": "",
        "note": "Sign in via your Google Antigravity CLI on the new host.",
    },
}


def _add_file(tf: tarfile.TarFile, src: Path, arcname: str) -> bool:
    if not src.is_file() or src.is_symlink():
        return False
    tf.add(str(src), arcname=arcname, recursive=False)
    return True


def _add_tree(tf: tarfile.TarFile, root: Path, arc_prefix: str) -> int:
    if not root.is_dir():
        return 0
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_NAMES]
        dp = Path(dirpath)
        for fn in filenames:
            if fn in SKIP_NAMES or fn.endswith((".pyc", ".pyo")):
                continue
            full = dp / fn
            if full.is_symlink() or not full.is_file():
                continue
            rel = full.relative_to(root).as_posix()
            tf.add(str(full), arcname=f"{arc_prefix}/{rel}", recursive=False)
            count += 1
    return count


def _snapshot_sqlite(db_path: Path, dest_path: Path) -> bool:
    if not db_path.is_file():
        return False
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(dest_path))
    try:
        src.backup(dst)
        return True
    finally:
        dst.close()
        src.close()


def create_backup_archive(
    config_dir: Path,
    kb_root: Path,
    *,
    include_config: bool = True,
    include_voice_keys: bool = True,
    include_kb: bool = True,
) -> tuple[bytes, dict[str, Any]]:
    """Build a `.tar.gz` migration bundle in memory and return `(bytes, manifest)`."""
    buf = io.BytesIO()
    enabled_adapters: list[str] = []
    cfg_path = config_dir / "config.json"
    if cfg_path.is_file():
        try:
            cfg_data = json.loads(cfg_path.read_text(encoding="utf-8"))
            enabled_adapters = list((cfg_data.get("adapters") or {}).get("enabled") or [])
        except Exception:
            pass

    stats = {"config_files": 0, "kb_files": 0, "has_db": False, "has_livekit_keys": False}

    with tempfile.TemporaryDirectory(prefix="kb-export-") as td:
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            if include_config:
                for fn in CONFIG_FILES_BASE:
                    if _add_file(tf, config_dir / fn, f"config/{fn}"):
                        stats["config_files"] += 1
                db_snap = Path(td) / "harness.db"
                if _snapshot_sqlite(config_dir / "harness.db", db_snap):
                    tf.add(str(db_snap), arcname="config/harness.db", recursive=False)
                    stats["has_db"] = True
                    stats["config_files"] += 1
                for dn in CONFIG_DIRS_BASE:
                    stats["config_files"] += _add_tree(tf, config_dir / dn, f"config/{dn}")

            if include_voice_keys:
                for fn in CONFIG_FILES_VOICE:
                    if _add_file(tf, config_dir / fn, f"config/{fn}"):
                        stats["config_files"] += 1
                        if fn == "livekit.json":
                            stats["has_livekit_keys"] = True
                for dn in CONFIG_DIRS_VOICE:
                    stats["config_files"] += _add_tree(tf, config_dir / dn, f"config/{dn}")

            if include_kb:
                for rel in KB_ROOT_FILES:
                    if _add_file(tf, kb_root / rel, f"kb/{rel}"):
                        stats["kb_files"] += 1
                for dn in KB_CONTENT_DIRS:
                    stats["kb_files"] += _add_tree(tf, kb_root / dn, f"kb/{dn}")

            manifest: dict[str, Any] = {
                "version": BUNDLE_VERSION,
                "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                "source_platform": platform.system().lower(),
                "source_arch": platform.machine(),
                "include_config": include_config,
                "include_voice_keys": include_voice_keys,
                "include_kb": include_kb,
                "enabled_adapters": enabled_adapters,
                "stats": stats,
            }
            raw_manifest = json.dumps(manifest, indent=2).encode("utf-8")
            ti = tarfile.TarInfo(name=MANIFEST_NAME)
            ti.size = len(raw_manifest)
            tf.addfile(ti, io.BytesIO(raw_manifest))

    return buf.getvalue(), manifest


def _safe_rel_path(name: str, expected_prefix: str) -> Path | None:
    """Validate archive member path to prevent traversal, absolute paths, or escape."""
    norm = name.replace("\\", "/").lstrip("./")
    if not norm.startswith(expected_prefix + "/"):
        return None
    sub = norm[len(expected_prefix) + 1 :]
    if not sub or sub.startswith("/") or ".." in Path(sub).parts:
        return None
    return Path(sub)


def restore_backup_archive(
    archive_bytes: bytes,
    config_dir: Path,
    kb_root: Path,
    detected_adapters: list[dict] | None = None,
) -> dict[str, Any]:
    """Safely validate and restore a `.tar.gz` migration bundle into `config_dir` and `kb_root`."""
    if not archive_bytes:
        raise ValueError("Uploaded backup archive is empty.")
    if len(archive_bytes) > 512 * 1024 * 1024:
        raise ValueError("Backup archive exceeds 512 MB limit.")

    config_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(config_dir, 0o700)
    except OSError:
        pass

    manifest: dict[str, Any] = {}
    restored_config = 0
    restored_kb = 0
    secret_files = {"config.json", "livekit.json", "harness.db", "voice_history.json", "wake_templates.json"}

    try:
        tf_ctx = tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz")
    except (tarfile.TarError, OSError) as exc:
        raise ValueError(f"Invalid .tar.gz archive: {exc}") from exc

    with tf_ctx as tf:
        members = tf.getmembers()
        for m in members:
            if m.issym() or m.islnk() or m.isdev() or m.isfifo():
                raise ValueError(f"Unsafe archive entry rejected: {m.name}")
            if m.name == MANIFEST_NAME and m.isfile():
                fobj = tf.extractfile(m)
                if fobj:
                    manifest = json.loads(fobj.read().decode("utf-8"))

        if not manifest or manifest.get("version") != BUNDLE_VERSION:
            raise ValueError("Archive is missing a valid kb_bundle_manifest.json (not a KB Harness backup).")

        for m in members:
            if not m.isfile() or m.name == MANIFEST_NAME:
                continue
            rel_cfg = _safe_rel_path(m.name, "config")
            rel_kb = _safe_rel_path(m.name, "kb")
            if rel_cfg is not None:
                dest = (config_dir / rel_cfg).resolve()
                if config_dir.resolve() not in dest.parents:
                    raise ValueError(f"Path escape rejected: {m.name}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                fobj = tf.extractfile(m)
                if fobj is not None:
                    dest.write_bytes(fobj.read())
                    if dest.name in secret_files:
                        try:
                            os.chmod(dest, 0o600)
                        except OSError:
                            pass
                    restored_config += 1
            elif rel_kb is not None:
                dest = (kb_root / rel_kb).resolve()
                if kb_root.resolve() not in dest.parents:
                    raise ValueError(f"Path escape rejected: {m.name}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                fobj = tf.extractfile(m)
                if fobj is not None:
                    dest.write_bytes(fobj.read())
                    restored_kb += 1

    # Re-anchor config.json paths to this host's kb_root so migrated workspaces don't point to the old machine.
    cfg_path = config_dir / "config.json"
    enabled_adapters: list[str] = list(manifest.get("enabled_adapters") or [])
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            data["kb_root"] = str(kb_root)
            for ws in data.get("workspaces") or []:
                if ws.get("id") == "kb":
                    ws["path"] = str(kb_root)
            enabled_adapters = list((data.get("adapters") or {}).get("enabled") or enabled_adapters)
            cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            try:
                os.chmod(cfg_path, 0o600)
            except OSError:
                pass
        except Exception:
            pass

    # Build post-import checklist: which enabled adapters need install or OAuth sign-in on this host.
    by_id = {d["id"]: d for d in (detected_adapters or [])}
    missing_adapters = []
    auth_checklist = []
    for aid in enabled_adapters:
        info = by_id.get(aid)
        if info and not info.get("available"):
            missing_adapters.append({
                "id": aid,
                "display_name": info.get("display_name", aid),
                "installable": bool(info.get("installable")),
                "install_cmd": info.get("install_cmd", ""),
                "install_hint": info.get("install_hint", ""),
                "recommended": bool(info.get("recommended")),
            })
        hint = ADAPTER_AUTH_HINTS.get(aid)
        if hint:
            auth_checklist.append({"id": aid, **hint})

    return {
        "ok": True,
        "restored_config_files": restored_config,
        "restored_kb_files": restored_kb,
        "source_platform": manifest.get("source_platform", ""),
        "created_at": manifest.get("created_at", ""),
        "missing_adapters": missing_adapters,
        "auth_checklist": auth_checklist,
        "has_livekit_keys": (config_dir / "livekit.json").is_file(),
    }
