"""Data-driven model catalog, quota families, default combos, and pricing registry.

Loads bundled defaults from `core/harness/models.json` and merges optional user
overrides from `~/.config/kb-harness/models.json` so no model IDs, tiers, or prices
need to be hardcoded in Python source.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

BUNDLED_MODELS_PATH = Path(__file__).resolve().parent / "models.json"


def user_models_path(config_dir: Path | None = None) -> Path:
    base = config_dir or Path(os.environ.get("KB_HARNESS_CONFIG_DIR", Path.home() / ".config" / "kb-harness"))
    return base / "models.json"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_registry(config_dir: Path | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {}
    if BUNDLED_MODELS_PATH.is_file():
        try:
            data = json.loads(BUNDLED_MODELS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
    u_path = user_models_path(config_dir)
    if u_path.is_file():
        try:
            override = json.loads(u_path.read_text(encoding="utf-8"))
            if isinstance(override, dict):
                data = _deep_merge(data, override)
        except (OSError, json.JSONDecodeError):
            pass
    return data


def default_combos(config_dir: Path | None = None) -> dict[str, list[dict[str, str]]]:
    reg = load_registry(config_dir)
    combos = reg.get("default_combos")
    return combos if isinstance(combos, dict) else {}


def pricing_table(config_dir: Path | None = None) -> dict[str, dict[str, float]]:
    reg = load_registry(config_dir)
    tbl = reg.get("pricing_per_million_usd")
    return tbl if isinstance(tbl, dict) else {}


def auto_skip_substrings(config_dir: Path | None = None) -> tuple[str, ...]:
    reg = load_registry(config_dir)
    items = reg.get("auto_skip_substrings")
    if isinstance(items, list):
        return tuple(str(x) for x in items if x)
    return ("colab-deepseek", "orchestrator")


def local_llm_defaults(config_dir: Path | None = None) -> list[dict[str, Any]]:
    reg = load_registry(config_dir)
    items = reg.get("local_llm_defaults")
    return items if isinstance(items, list) else []
