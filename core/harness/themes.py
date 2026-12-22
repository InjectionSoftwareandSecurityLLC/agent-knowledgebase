"""Domain color themes for the harness UI.

The knowledgebase site's theme CSS is the single source of color values. A harness
session remembers a theme id (a domain such as `security` or `creative`); the agent
changes it with the injected `kb-theme` helper as the task context changes, and the
server broadcasts the new id to every connected screen.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parents[2]
THEME_DIR = KB_ROOT / "core" / "site" / "static" / "css" / "themes"
HARNESS_THEME_DIR = Path(__file__).resolve().parent / "static" / "themes"
USER_THEME_DIR = Path(os.environ.get("KB_HARNESS_CONFIG_DIR", Path.home() / ".config" / "kb-harness")) / "themes"
DEFAULT_THEME = "core"

THEME_ORDER = ("core", "defensive_security", "offensive_security", "engineering")
THEME_LABELS = {
    "core": "Core · cyan",
    "defensive_security": "Defensive security · blue",
    "offensive_security": "Offensive security · red",
    "engineering": "Engineering · green",
}
THEME_ALIASES = {
    "base": "core",
    "default": "core",
    "kb": "core",
    "knowledgebase": "core",
    "cyan": "core",
    "defensive": "defensive_security",
    "defense": "defensive_security",
    "blue": "defensive_security",
    "blue_team": "defensive_security",
    "blueteam": "defensive_security",
    "dfir": "defensive_security",
    "offensive": "offensive_security",
    "offense": "offensive_security",
    "security": "offensive_security",
    "red": "offensive_security",
    "red_team": "offensive_security",
    "redteam": "offensive_security",
    "pentest": "offensive_security",
    "code": "engineering",
    "dev": "engineering",
    "software": "engineering",
    "art": "creative",
    "music": "creative",
    "writing": "creative",
    "video": "creative",
    "magick": "esoteric",
    "magic": "esoteric",
    "ritual": "esoteric",
}
_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_VAR_RE = re.compile(r"--([a-zA-Z0-9_-]+)\s*:\s*([^;]+);")


def canonical_name(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower()).strip("_")
    if not slug:
        return ""
    return THEME_ALIASES.get(slug, slug)


def _read_vars(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    out: dict[str, str] = {}
    for key, val in _VAR_RE.findall(text):
        clean = val.strip()
        if clean and key not in out:
            out[key] = clean
    return out


def _label(theme_id: str) -> str:
    return THEME_LABELS.get(theme_id, theme_id.replace("_", " ").title())


def _entry(path: Path) -> dict | None:
    theme_id = path.stem
    if theme_id not in THEME_LABELS and not re.fullmatch(r"[a-z0-9_]+", theme_id):
        return None
    values = _read_vars(path)
    accent = values.get("accent", "")
    if not _HEX_RE.match(accent):
        return None
    entry = {
        "id": theme_id,
        "label": _label(theme_id),
        "accent": accent.lower(),
    }
    for key, out_key in (("accent-2", "accent_2"), ("accent-text", "accent_text"), ("link", "link")):
        val = values.get(key, "")
        if _HEX_RE.match(val):
            entry[out_key] = val.lower()
    return entry


def _theme_dirs() -> list[Path]:
    # User overrides win first, then harness-bundled themes, then KB site themes.
    return [USER_THEME_DIR, HARNESS_THEME_DIR, THEME_DIR]


def theme_catalog() -> list[dict]:
    entries = []
    seen = set()
    for tdir in _theme_dirs():
        if not tdir.is_dir():
            continue
        for path in sorted(tdir.glob("*.css")):
            entry = _entry(path)
            if entry and entry["id"] not in seen:
                seen.add(entry["id"])
                entries.append(entry)
    if DEFAULT_THEME not in seen:
        entries.insert(0, {
            "id": DEFAULT_THEME,
            "label": _label(DEFAULT_THEME),
            "accent": "#00e5ff",
            "accent_2": "#ff2bd6",
            "accent_text": "#6ef0ff",
            "link": "#74ecff",
        })
    order = {name: i for i, name in enumerate(THEME_ORDER)}
    entries.sort(key=lambda e: (order.get(e["id"], len(order)), e["id"]))
    return entries


def theme_ids() -> set[str]:
    return {e["id"] for e in theme_catalog()}


def resolve_theme(value: str) -> str | None:
    name = canonical_name(value)
    if not name:
        return None
    return name if name in theme_ids() else None


def normalize_custom_color(value: str) -> str:
    raw = (value or "").strip().lower()
    if not raw:
        return ""
    if not raw.startswith("#"):
        raw = "#" + raw
    if not _HEX_RE.match(raw):
        raise ValueError("Custom color must be a hex color like #4da3ff.")
    if len(raw) == 4:
        raw = "#" + "".join(ch * 2 for ch in raw[1:])
    return raw


def appearance_from(cfg_data: dict) -> dict:
    ap = cfg_data.get("appearance") if isinstance(cfg_data.get("appearance"), dict) else {}
    try:
        custom = normalize_custom_color(str(ap.get("custom_color") or ""))
    except ValueError:
        custom = ""
    return {
        "dynamic_themes": bool(ap.get("dynamic_themes", True)),
        "custom_color": custom,
    }
