"""Pluggable adapter registry with auto-discovery and dynamic KB-tier presets.

Loads built-in adapters (`agy`, `pi`, `claude`, `gemini`, `opencode`) plus any custom
adapter modules dropped into `core/harness/adapters/*.py` that define
`ADAPTER_CLASS` (subclass of `BaseAdapter`).
"""
import importlib
import logging
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .base import BaseAdapter
from ._installer import auth_spec, install_spec

LOG = logging.getLogger("kb.harness.adapters")
PREFERRED_ORDER = ("pi-durable", "agy", "pi", "claude", "gemini", "opencode")


DETECT_TTL_S = 300.0  # re-detect CLIs every 5 min, or on demand (setup, quota refresh)


def _pick_model(models: list[dict], keywords: tuple[str, ...]) -> str:
    for kw in keywords:
        for m in models:
            mid = str(m.get("id", ""))
            if kw in mid.lower():
                return mid
    return str(models[0].get("id", "")) if models else ""


class AdapterRegistry:
    def __init__(self):
        self._adapters: dict[str, BaseAdapter] = {}
        self._detect_cache: dict[str, tuple[float, str | None, dict]] = {}
        self._detect_lock = threading.Lock()
        self._bg_refreshing = False
        self.reload()

    def reload(self) -> None:
        self._adapters.clear()
        self._detect_cache = {}
        pkg_dir = Path(__file__).resolve().parent
        mod_names = sorted(
            p.stem for p in pkg_dir.glob("*.py")
            if p.stem not in ("__init__", "base") and not p.stem.startswith("_")
        )
        ordered = [m for m in PREFERRED_ORDER if m in mod_names] + [m for m in mod_names if m not in PREFERRED_ORDER]
        for mod_name in ordered:
            full_name = f"{__name__}.{mod_name}"
            try:
                if full_name in sys.modules:
                    mod = importlib.reload(sys.modules[full_name])
                else:
                    mod = importlib.import_module(full_name)
                cls = getattr(mod, "ADAPTER_CLASS", None)
                if cls is not None and issubclass(cls, BaseAdapter):
                    inst = cls()
                    self._adapters[inst.id or mod_name] = inst
            except Exception as exc:
                LOG.warning("Failed to load adapter module %s: %s", mod_name, exc)

    def get(self, adapter_id: str) -> BaseAdapter | None:
        return self._adapters.get(adapter_id)

    def ids(self) -> list[str]:
        return list(self._adapters.keys())

    def _probe_adapters(self, adapter_ids: list[str], overrides: dict) -> None:
        if not adapter_ids:
            return
        with ThreadPoolExecutor(max_workers=len(adapter_ids)) as pool:
            futs = {
                aid: pool.submit(self._adapters[aid].detect, override_path=overrides.get(aid))
                for aid in adapter_ids if aid in self._adapters
            }
            for aid, fut in futs.items():
                try:
                    info = fut.result()
                except Exception as exc:  # one broken CLI mustn't break the page
                    info = {"available": False, "binary": None, "version": "", "models": [], "error": str(exc)[:200]}
                with self._detect_lock:
                    self._detect_cache[aid] = (time.monotonic(), overrides.get(aid), info)

    def detect_all(
        self,
        binary_overrides: dict | None = None,
        force: bool = False,
        allow_stale: bool = False,
    ) -> list[dict]:
        """Every adapter's detection (binary, version, models). The CLIs are probed in parallel and
        cached for DETECT_TTL_S per (adapter, override): some take seconds (`gemini --list-models`,
        `agy`), and every page load used to wait for all of them one after another.

        When `allow_stale=True` (and not `force`), an already-populated cache is returned
        immediately and any expired entries are refreshed in a background thread so interactive
        paths like creating a new chat never block on CLI probes."""
        overrides = binary_overrides or {}
        now = time.monotonic()
        with self._detect_lock:
            missing = [
                aid for aid in self._adapters
                if not (c := self._detect_cache.get(aid)) or c[1] != overrides.get(aid)
            ]
            stale = [
                aid for aid in self._adapters
                if aid not in missing and (now - self._detect_cache[aid][0]) > DETECT_TTL_S
            ]
        if force:
            self._probe_adapters(list(self._adapters.keys()), overrides)
        elif missing:
            self._probe_adapters(missing + stale, overrides)
        elif stale:
            if allow_stale:
                should_spawn = False
                with self._detect_lock:
                    if not self._bg_refreshing:
                        self._bg_refreshing = True
                        should_spawn = True
                if should_spawn:
                    overrides_copy = dict(overrides)
                    stale_ids = list(stale)

                    def _bg():
                        try:
                            self._probe_adapters(stale_ids, overrides_copy)
                        finally:
                            with self._detect_lock:
                                self._bg_refreshing = False

                    threading.Thread(target=_bg, name="kb-detect-refresh", daemon=True).start()
            else:
                self._probe_adapters(stale, overrides)
        results = []
        with self._detect_lock:
            for aid, adapter in self._adapters.items():
                entry = self._detect_cache.get(aid)
                info = entry[2] if entry else {"available": False, "binary": None, "version": "", "models": []}
                results.append({
                    "id": aid,
                    "display_name": adapter.display_name,
                    "description": adapter.description,
                    "builtin": aid in PREFERRED_ORDER,
                    **install_spec(aid),
                    "auth": auth_spec(aid),
                    **info,
                })
        return results

    def presets(
        self,
        detected: list[dict],
        enabled_ids: list[str] | None = None,
        quotas: dict[str, dict] | None = None,
    ) -> list[dict]:
        """KB-tier presets mapped to delegate/SKILL.md tiers dynamically from available models & live quotas."""
        from ..quota import recommend_best

        by_id = {d["id"]: d for d in detected if d.get("available")}
        if enabled_ids is not None:
            by_id = {k: v for k, v in by_id.items() if k in enabled_ids}

        presets: list[dict] = []
        if quotas is not None and by_id:
            best = recommend_best(detected, quotas, enabled_ids, preference="best")
            presets.append({
                "id": "auto",
                "label": "⚡ Auto (Best)",
                "adapter": best["adapter"],
                "model": best["model"],
                "auto": True,
                "description": best.get("reason") or "Automatically selects the best available model & harness.",
            })
            fast = recommend_best(detected, quotas, enabled_ids, preference="fast")
            presets.append({
                "id": "fast",
                "label": "Fast / Structured",
                "adapter": fast["adapter"],
                "model": fast["model"],
                "description": f"Fast structured work ({fast['label']} via {fast['adapter_name']}).",
            })
        else:
            if "agy" in by_id:
                m = _pick_model(by_id["agy"].get("models", []), ("opus", "neon-high", "high"))
                presets.append({
                    "id": "lead",
                    "label": "Lead / Judgement",
                    "adapter": "agy",
                    "model": m,
                    "description": "High-judgement planning, architecture, and reviews (Antigravity).",
                })
            elif "claude" in by_id:
                presets.append({
                    "id": "lead",
                    "label": "Lead / Judgement",
                    "adapter": "claude",
                    "model": "opus",
                    "description": "High-judgement planning and reviews (Claude Code Opus).",
                })

            if "agy" in by_id:
                m = _pick_model(by_id["agy"].get("models", []), ("sonnet", "carbon-medium", "medium"))
                presets.append({
                    "id": "fast",
                    "label": "Fast / Structured",
                    "adapter": "agy",
                    "model": m,
                    "description": "Fast structured authoring and edits (Antigravity).",
                })
            elif "pi" in by_id:
                m = _pick_model(by_id["pi"].get("models", []), ("flash", "google/"))
                presets.append({
                    "id": "fast",
                    "label": "Fast / Structured",
                    "adapter": "pi",
                    "model": m,
                    "description": "Fast read/edit turns (Pi).",
                })
            elif "gemini" in by_id:
                presets.append({
                    "id": "fast",
                    "label": "Fast / Structured",
                    "adapter": "gemini",
                    "model": _pick_model(by_id["gemini"].get("models", []), ("flash", "")),
                    "description": "Fast structured work (Gemini CLI).",
                })

        if "opencode" in by_id:
            oc_models = [str(m.get("id", "")) for m in by_id["opencode"].get("models", [])]
            from .opencode import ZERO_RETENTION_FREE
            free = next((m for m in ZERO_RETENTION_FREE if m in oc_models), None)
            if free:
                presets.append({
                    "id": "free",
                    "label": "Free / OpenCode",
                    "adapter": "opencode",
                    "model": free,
                    "description": "No-cost, zero-retention OpenCode Zen model for routine coding.",
                })
        if "pi" in by_id:
            pi_models = [str(m.get("id", "")) for m in by_id["pi"].get("models", [])]
            ds = next((m for m in pi_models if "deepseek" in m.lower()), None)
            if ds:
                presets.append({
                    "id": "uncensored",
                    "label": "Uncensored / DeepSeek",
                    "adapter": "pi",
                    "model": ds,
                    "description": "Open-weight DeepSeek via Pi.",
                })
        return presets
