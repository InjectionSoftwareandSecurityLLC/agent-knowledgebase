#!/usr/bin/env python3
"""Agent helper injected as `kb-theme`: request a domain color for this chat."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path


def _load_themes():
    kb_root = os.environ.get("KB_HARNESS_KB_ROOT", "")
    if kb_root and kb_root not in sys.path:
        sys.path.insert(0, kb_root)
    try:
        from core.harness import themes as mod
        return mod
    except Exception:
        return None


def _usage() -> int:
    print("Usage: kb-theme <theme-id> | kb-theme --list", file=sys.stderr)
    return 2


def main(argv: list[str]) -> int:
    mod = _load_themes()
    if argv and argv[0] in ("-h", "--help"):
        print("Set the harness UI color for this chat: kb-theme <theme-id>. List themes: kb-theme --list")
        return 0
    if not argv:
        return _usage()
    if argv[0] in ("--list", "-l", "list"):
        if mod is None:
            print("Themes are unavailable: cannot load the knowledgebase theme catalog.", file=sys.stderr)
            return 1
        current = os.environ.get("KB_HARNESS_CURRENT_THEME", "")
        for entry in mod.theme_catalog():
            mark = "*" if entry["id"] == current else " "
            note = "  (default)" if entry["id"] == mod.DEFAULT_THEME else ""
            print(f"{mark} {entry['id']:20s} {entry['label']}{note}")
        return 0
    if len(argv) != 1:
        return _usage()
    if mod is None:
        print("Theme switching is unavailable: cannot load the knowledgebase theme catalog.", file=sys.stderr)
        return 1
    theme_id = mod.resolve_theme(argv[0])
    if not theme_id:
        print(f"Unknown theme: {argv[0]}\nAvailable themes:", file=sys.stderr)
        for entry in mod.theme_catalog():
            print(f"  {entry['id']}", file=sys.stderr)
        return 2
    inbox = os.environ.get("KB_HARNESS_THEME_INBOX", "")
    token = os.environ.get("KB_HARNESS_THEME_TOKEN", "")
    session_id = os.environ.get("KB_HARNESS_SESSION_ID", "") or os.environ.get("KB_SESSION_ID", "")
    if not inbox or not token or not session_id:
        print("Theme switching is not enabled for this session.", file=sys.stderr)
        return 1
    try:
        inbox_path = Path(inbox)
        inbox_path.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix="theme-", suffix=".tmp", dir=str(inbox_path))
        try:
            os.chmod(tmp_name, 0o600)
            payload = {
                "session_id": session_id,
                "token": token,
                "theme": theme_id,
                "requested_at": time.time(),
            }
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh)
            final = inbox_path / f"theme-{os.getpid()}-{int(time.time() * 1000)}.json"
            os.replace(tmp_name, final)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        print(f"Could not request theme change: {exc}", file=sys.stderr)
        return 1
    label = next((e["label"] for e in mod.theme_catalog() if e["id"] == theme_id), theme_id)
    print(f"Theme set to {label} ({theme_id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
