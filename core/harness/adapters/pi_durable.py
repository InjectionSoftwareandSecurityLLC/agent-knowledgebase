"""Pi Durable (`pi-durable`) adapter running `@earendil-works/pi-durable` over SQLite.

Runs durable conversations, native KB tools & multi-phase `defineTask`/`defineSignal` jobs
(`core/harness/pi_durable/`), enforces KB guards + parallel claims + bash output filtering
via `ToolTask` hooks, supports mid-turn live steering (`req.control`), resolves Anthropic OAuth
from env -> `~/.pi/agent/auth.json` -> OS keystore fallback (Keychain/keyring), and queries
live Claude 5h/weekly, GitHub Copilot, and Google Gemini App (`GetUsageInfo`) quota readouts.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import AsyncIterator

from ..config import DEFAULT_CONFIG_DIR, ensure_private_dir
from .base import (
    ASK_PROMPT,
    CLAIMS_SCRIPT,
    KB_CLI_SCRIPT,
    MAX_STEP_OUTPUT,
    NATIVE_TOOL_PROMPT,
    STREAM_LIMIT,
    TOOL_GUARD_SCRIPT,
    BaseAdapter,
    PushGuardEnv,
    RunRequest,
    StreamEvent,
    _clip,
    build_effective_prompt,
    drain_stderr,
    safe_cli_token,
    split_model_effort,
    tool_step,
    track_process,
    watch_cancel_with_kill,
)

PI_DURABLE_DIR = Path(__file__).resolve().parent.parent / "pi_durable"
RUNNER_SCRIPT = PI_DURABLE_DIR / "runner.mjs"
FACTORY_DURABLE_EXT = Path(__file__).resolve().parent.parent / "factory_durable_ext.mjs"

FACTORY_TOOL_PROMPT = (
    " For the Software Factory: `factory_plan`, `factory_build`, `factory_status`, `factory_gate`, not `factory plan`, "
    "`build`, `resume` or `decide` in bash. They follow a run to its end and ask the user whatever needs deciding; "
    "never answer for the user."
)

_KEYCHAIN_SERVICE = "kb-harness-factory"
_KEYCHAIN_ACCOUNT = "claude-oauth-token"
_DETECT_CACHE: dict[str, object] = {"ts": 0.0, "info": None}
_DETECT_CACHE_TTL = 60.0


def _find_node(override: str | None = None) -> str | None:
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    found = shutil.which("node")
    if found:
        return found
    for candidate in (Path("/opt/homebrew/bin/node"), Path("/usr/local/bin/node"), Path("/usr/bin/node")):
        if candidate.is_file() and os.access(str(candidate), os.X_OK):
            return str(candidate)
    return None


def _runtime_installed() -> bool:
    return RUNNER_SCRIPT.is_file() and (PI_DURABLE_DIR / "node_modules" / "@earendil-works" / "pi-durable").is_dir()


def _pi_agent_dir() -> Path:
    return Path(os.environ.get("PI_CODING_AGENT_DIR") or (Path.home() / ".pi" / "agent"))


def _auth_json_has_provider(provider: str) -> bool:
    p = _pi_agent_dir() / "auth.json"
    if not p.is_file():
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return isinstance(data, dict) and isinstance(data.get(provider), dict)
    except Exception:
        return False


def _lookup_keystore_claude_token() -> str:
    """Read an existing Claude OAuth token from OS keystore or private 0600 fallback file (never logged)."""
    if sys.platform == "darwin" and shutil.which("security"):
        try:
            r = subprocess.run(
                ["security", "find-generic-password", "-s", _KEYCHAIN_SERVICE, "-a", _KEYCHAIN_ACCOUNT, "-w"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
    elif sys.platform == "linux" and shutil.which("secret-tool"):
        try:
            r = subprocess.run(
                ["secret-tool", "lookup", "service", _KEYCHAIN_SERVICE, "account", _KEYCHAIN_ACCOUNT],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
    cfg_dir = Path(os.environ.get("KB_HARNESS_CONFIG_DIR") or DEFAULT_CONFIG_DIR)
    tok_file = cfg_dir / "factory_token"
    try:
        if tok_file.is_file() and (tok_file.stat().st_mode & 0o077) == 0:
            raw = tok_file.read_text(encoding="utf-8").strip()
            if raw:
                return raw
    except OSError:
        pass
    return ""


def _auth_env_overrides() -> dict[str, str]:
    """Resolve ANTHROPIC_OAUTH_TOKEN fallback without modifying host env or writing secrets to disk."""
    env: dict[str, str] = {}
    if not (
        os.environ.get("ANTHROPIC_OAUTH_TOKEN")
        or os.environ.get("ANTHROPIC_API_KEY")
        or _auth_json_has_provider("anthropic")
    ):
        tok = _lookup_keystore_claude_token()
        if tok:
            env["ANTHROPIC_OAUTH_TOKEN"] = tok
    return env


def _agy_bin_env_overrides() -> dict[str, str]:
    """Pass official `agy` binary path to `pi-antigravity` when LaunchAgent/systemd PATH omits ~/.gemini/bin."""
    if os.environ.get("ANTIGRAVITY_ACP_BIN"):
        return {}
    try:
        from .agy import _find_binary as _find_agy_binary

        agy_bin = _find_agy_binary()
        if agy_bin:
            return {"ANTIGRAVITY_ACP_BIN": agy_bin}
    except Exception:
        pass
    return {}


def _extra_extensions_env() -> str:
    """Attach private Software Factory durable extension when present (omitted cleanly in OSS exports)."""
    extras: list[str] = []
    existing = os.environ.get("KB_PI_DURABLE_EXTRA_EXTENSIONS", "").strip()
    if existing:
        extras.extend(x.strip() for x in existing.split(",") if x.strip())
    if FACTORY_DURABLE_EXT.is_file():
        factory_repo = Path(os.environ.get("FACTORY_REPO_PATH") or (Path.home() / "tools" / "software-factory"))
        if factory_repo.is_dir():
            extras.append(str(FACTORY_DURABLE_EXT))
    return ",".join(dict.fromkeys(extras))


def session_db(config_dir: str | os.PathLike, session_id: str, backend_session_id: str = "") -> Path:
    """The chat's database: the one its backend id names, if that is inside our folder, else the one for its id."""
    root = (Path(config_dir) / "pi_durable_sessions").resolve()
    raw = safe_cli_token(backend_session_id or f"kb-{session_id}", "session_id")
    if raw.endswith(".sqlite") and ("/" in raw or "\\" in raw):
        cand = Path(raw).resolve()
        if cand.is_relative_to(root):
            return cand
    fname = re.sub(r"[^A-Za-z0-9._-]", "_", Path(raw).stem or raw).strip("._") or f"kb-{session_id}"
    return root / f"{fname}.sqlite"


def _probe_models_and_auth(node_bin: str, *, force: bool = False) -> dict:
    now = time.monotonic()
    if not force and _DETECT_CACHE["info"] is not None and (now - float(_DETECT_CACHE["ts"])) < _DETECT_CACHE_TTL:
        return dict(_DETECT_CACHE["info"])  # type: ignore[arg-type]
    env = dict(os.environ)
    env.update(_auth_env_overrides())
    env.update(_agy_bin_env_overrides())
    try:
        r = subprocess.run(
            [node_bin, str(RUNNER_SCRIPT), "--list-models"],
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
            check=False,
        )
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout.strip())
            if isinstance(data, dict):
                _DETECT_CACHE.update({"ts": now, "info": data})
                return data
    except Exception:
        pass
    return {"authStatus": {}, "models": []}


_GEMINI_APP_TIER_LABELS = {
    "free": "Free",
    "plus": "AI Plus",
    "pro": "AI Pro",
    "ultra": "AI Ultra",
    "ultra_neon": "AI Ultra",
}


def _probe_gemini_app_quota(node_bin: str) -> dict | None:
    """Query live `GetUsageInfo` / `GetUserStatus` for `gemini-app` via `runner.mjs --gemini-app-quota`."""
    env = dict(os.environ)
    try:
        r = subprocess.run(
            [node_bin, str(RUNNER_SCRIPT), "--gemini-app-quota"],
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
            check=False,
        )
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout.strip())
            if isinstance(data, dict) and data.get("ok"):
                return data
    except Exception:
        pass
    return None


def _build_gemini_app_quota(
    probe: dict | None,
    gapp: dict,
    models: list[dict],
) -> tuple[list[dict], dict[str, dict], str] | None:
    """Format real `pi-gemini-app` `GetUsageInfo` rows into KB Harness buckets and model_quota."""
    if not isinstance(probe, dict) or not probe.get("ok"):
        return None
    rows = probe.get("usageRows")
    if not isinstance(rows, list) or not rows:
        return None

    from ..quota import classify_remaining, format_reset_eta, format_reset_when

    tier_raw = str(probe.get("tier") or gapp.get("tier") or "").strip().lower()
    tier_label = _GEMINI_APP_TIER_LABELS.get(tier_raw, tier_raw.title() if tier_raw else "")
    plan_label = f"Gemini {tier_label}" if tier_label else "Gemini App"

    gem_buckets: list[dict] = []
    windows: list[dict] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        pct_raw = row.get("providerPercent")
        if isinstance(pct_raw, (int, float)):
            used_pct = round(max(0.0, min(100.0, float(pct_raw))), 1)
            rem: float | None = round(max(0.0, min(1.0, 1.0 - float(pct_raw) / 100.0)), 4)
        else:
            used_pct = None
            rem = None

        raw_label = str(row.get("label") or "").strip()
        low_label = raw_label.lower()
        gtype = row.get("groupType")
        if "weekly" in low_label or gtype == 2:
            win = "weekly"
            bid = "pi-durable-gemini-app-weekly"
            blabel = "Gemini App · weekly"
        elif "current" in low_label or "5-hour" in low_label or "5h" in low_label or gtype == 1:
            win = "5h"
            bid = "pi-durable-gemini-app-5h"
            blabel = "Gemini App · 5h"
        else:
            slug = re.sub(r"[^a-z0-9]+", "-", low_label).strip("-") or str(idx)
            win = slug
            bid = f"pi-durable-gemini-app-{slug}"
            blabel = f"Gemini App · {raw_label or 'usage'}"

        rtime = row.get("providerTimestamp")
        rtime_s = str(rtime).strip() if isinstance(rtime, str) and rtime.strip() else None
        st = classify_remaining(rem)
        eta = format_reset_eta(rtime_s)
        when = format_reset_when(rtime_s)

        desc = ""
        for hi in row.get("helpItems") or []:
            if isinstance(hi, dict) and str(hi.get("label") or "").strip().lower() == low_label:
                desc = str(hi.get("description") or "").strip()
                break
        if not desc:
            desc = "Gemini App 5-hour usage window (separate from Antigravity)." if win == "5h" else (
                "Gemini App weekly usage window (separate from Antigravity)." if win == "weekly" else
                "Gemini App subscription usage window."
            )

        gem_buckets.append({
            "id": bid,
            "group": "Pi Durable · Gemini App",
            "quota_group": "gemini-app",
            "label": blabel,
            "window": win,
            "remaining": rem,
            "used_pct": used_pct,
            "reset_time": rtime_s,
            "reset_eta": eta,
            "reset_when": when,
            "status": st,
            "description": desc,
        })
        windows.append({
            "window": win,
            "remaining": rem,
            "reset_time": rtime_s,
            "reset_eta": eta,
            "reset_when": when,
            "status": st,
        })

    if not gem_buckets:
        return None

    valid_gb = [b for b in gem_buckets if isinstance(b.get("remaining"), (int, float))]
    limiting_gb = min(valid_gb, key=lambda b: (b["remaining"], 0 if b.get("window") == "weekly" else 1)) if valid_gb else None
    min_rem = limiting_gb["remaining"] if limiting_gb else None
    st = classify_remaining(min_rem)
    five_gb = next((b for b in valid_gb if b.get("window") == "5h"), None)
    wk_gb = next((b for b in valid_gb if b.get("window") == "weekly"), None)
    note = f"{plan_label} · Gemini App window (separate from Antigravity)"

    mq: dict[str, dict] = {}
    for m in models:
        if m["id"].startswith("gemini-app/"):
            mq_entry: dict = {
                "group": "Pi Durable · Gemini App",
                "quota_group": "gemini-app",
                "remaining": min_rem,
                "status": st,
                "note": note,
                "windows": windows,
            }
            if five_gb is not None:
                mq_entry["five_hour"] = five_gb["remaining"]
            if wk_gb is not None:
                mq_entry["weekly"] = wk_gb["remaining"]
            if limiting_gb is not None:
                if limiting_gb.get("window"):
                    mq_entry["limiting"] = limiting_gb["window"]
                for k in ("reset_time", "reset_eta", "reset_when"):
                    if limiting_gb.get(k):
                        mq_entry[k] = limiting_gb[k]
            mq[m["id"]] = mq_entry

    return gem_buckets, mq, plan_label


def _node_version(node_bin: str) -> str:
    try:
        r = subprocess.run([node_bin, "-v"], capture_output=True, text=True, timeout=5, check=False)
        if r.returncode == 0:
            return r.stdout.strip()
    except Exception:
        pass
    return ""


class PiDurableAdapter(BaseAdapter):
    id = "pi-durable"
    display_name = "Pi Durable"
    description = "Crash-proof Pi Durable runtime (SQLite checkpoints, native KB & multi-phase durable jobs, Claude/Gemini/Copilot)."

    def detect(self, override_path: str | None = None) -> dict:
        node_bin = _find_node(override_path)
        if not node_bin or not _runtime_installed():
            return {"available": False, "binary": node_bin, "version": "", "models": []}
        info = _probe_models_and_auth(node_bin)
        models = list(info.get("models") or [])
        ver = _node_version(node_bin)
        return {
            "available": True,
            "binary": node_bin,
            "version": f"pi-durable ({ver})" if ver else "pi-durable",
            "models": models,
        }

    def get_quota(self, override_path: str | None = None) -> dict:
        node_bin = _find_node(override_path)
        if not node_bin or not _runtime_installed():
            return {"adapter": self.id, "source": "unavailable", "auth_ready": False, "buckets": [], "model_quota": {}}

        info = _probe_models_and_auth(node_bin, force=True)
        auth_status = info.get("authStatus") if isinstance(info.get("authStatus"), dict) else {}
        models = list(info.get("models") or [])
        buckets: list[dict] = []
        model_quota: dict[str, dict] = {}
        any_ready = False
        plan_parts: list[str] = []

        # Reuse Claude Code's live 5h/weekly quota readout when Anthropic OAuth is active.
        anth = auth_status.get("anthropic") or {}
        if anth.get("ready"):
            any_ready = True
            claude_buckets_added = False
            is_anth_oauth = (
                str(anth.get("authType", "")).lower() == "oauth"
                or "OAUTH" in str(anth.get("source", "")).upper()
            )
            if is_anth_oauth:
                try:
                    from .claude import ClaudeAdapter

                    cq = ClaudeAdapter().get_quota()
                    if cq.get("buckets"):
                        for b in cq["buckets"]:
                            nb = dict(b)
                            nb["id"] = f"pi-durable-{b.get('id', 'claude')}"
                            nb["group"] = "Pi Durable · Anthropic"
                            buckets.append(nb)
                        if cq.get("plan"):
                            plan_parts.append(str(cq["plan"]))
                        claude_buckets_added = True
                        valid_b = [b for b in cq["buckets"] if isinstance(b.get("remaining"), (int, float))]
                        limiting_b = min(valid_b, key=lambda b: (b["remaining"], 0 if b.get("window") == "weekly" else 1)) if valid_b else None
                        min_rem = limiting_b["remaining"] if limiting_b else None
                        st = "exhausted" if (min_rem is not None and min_rem <= 0.001) else ("low" if (min_rem is not None and min_rem <= 0.10) else "ok")
                        five_b = next((b for b in valid_b if b.get("window") == "5h"), None)
                        wk_b = next((b for b in valid_b if b.get("window") == "weekly"), None)
                        for m in models:
                            if m["id"].startswith("anthropic/"):
                                mq_entry = {
                                    "group": "Pi Durable · Anthropic",
                                    "remaining": min_rem,
                                    "status": st,
                                    "note": "shared Claude subscription window",
                                }
                                if five_b is not None:
                                    mq_entry["five_hour"] = five_b["remaining"]
                                if wk_b is not None:
                                    mq_entry["weekly"] = wk_b["remaining"]
                                if limiting_b is not None:
                                    if limiting_b.get("window"):
                                        mq_entry["limiting"] = limiting_b["window"]
                                    for k in ("reset_time", "reset_eta", "reset_when"):
                                        if limiting_b.get(k):
                                            mq_entry[k] = limiting_b[k]
                                model_quota[m["id"]] = mq_entry
                except Exception:
                    pass
            if not claude_buckets_added:
                is_key = str(anth.get("authType", "")).lower() == "api_key"
                st = "metered" if is_key else "unknown"
                buckets.append({
                    "id": "pi-durable-anthropic",
                    "group": "Pi Durable · Anthropic",
                    "label": "anthropic · API key" if is_key else "anthropic · OAuth",
                    "window": "metered" if is_key else "runtime",
                    "remaining": None,
                    "reset_time": None,
                    "reset_eta": "",
                    "status": st,
                    "description": "Anthropic provider inside Pi Durable.",
                })
                for m in models:
                    if m["id"].startswith("anthropic/"):
                        model_quota[m["id"]] = {"group": "Pi Durable · Anthropic", "remaining": None, "status": st}

        # Reuse Pi's live GitHub Copilot quota readout when signed in.
        if (auth_status.get("github-copilot") or {}).get("ready"):
            any_ready = True
            try:
                from .pi import _build_copilot_quota

                cop_q = _build_copilot_quota(_pi_agent_dir(), models)
                if cop_q is not None:
                    cbuckets, cmq, cplan = cop_q
                    for b in cbuckets:
                        nb = dict(b)
                        nb["id"] = f"pi-durable-{b.get('id', 'copilot')}"
                        nb["group"] = "Pi Durable · Copilot"
                        buckets.append(nb)
                    model_quota.update(cmq)
                    if cplan:
                        plan_parts.append(cplan)
            except Exception:
                pass

        # Query Google Gemini App's own live 5h/weekly GetUsageInfo window (separate from Antigravity).
        gapp = auth_status.get("gemini-app") or {}
        if gapp.get("ready"):
            any_ready = True
            gemini_buckets_added = False
            try:
                gq = _build_gemini_app_quota(_probe_gemini_app_quota(node_bin), gapp, models)
                if gq is not None:
                    gbuckets, gmq, gplan = gq
                    buckets.extend(gbuckets)
                    model_quota.update(gmq)
                    if gplan:
                        plan_parts.append(gplan)
                    gemini_buckets_added = True
            except Exception:
                pass
            if not gemini_buckets_added:
                tier = str(gapp.get("tier") or "").strip()
                tier_suffix = f" ({tier})" if tier else ""
                buckets.append({
                    "id": "pi-durable-gemini-app",
                    "group": "Pi Durable · Gemini App",
                    "quota_group": "gemini-app",
                    "label": f"gemini-app · {str(gapp.get('authType', 'ready'))}{tier_suffix}",
                    "window": "runtime",
                    "remaining": None,
                    "reset_time": None,
                    "reset_eta": "",
                    "status": "unknown",
                    "description": "gemini-app provider inside Pi Durable (separate from Antigravity).",
                })
                for m in models:
                    if m["id"].startswith("gemini-app/"):
                        model_quota[m["id"]] = {
                            "group": "Pi Durable · Gemini App",
                            "quota_group": "gemini-app",
                            "remaining": None,
                            "status": "unknown",
                        }

        # Reuse Antigravity's real 5h/weekly quota readout for `antigravity/*` models (backed by official `agy acp`).
        ag = auth_status.get("antigravity") or {}
        if ag.get("ready"):
            any_ready = True
            agy_buckets_added = False
            try:
                from .agy import AgyAdapter, agy_quota_group

                aq = AgyAdapter().get_quota()
                raw_buckets = [b for b in (aq.get("buckets") or []) if isinstance(b, dict)]
                if raw_buckets:
                    by_qgroup: dict[str, list[dict]] = {}
                    for b in raw_buckets:
                        qg = str(b.get("quota_group") or "").strip().lower()
                        if qg not in ("gemini", "3p"):
                            bid_l = str(b.get("id") or "").lower()
                            qg = "3p" if ("3p" in bid_l or "claude" in bid_l) else "gemini"
                        pd_qg = f"antigravity-{qg}"
                        nb = dict(b)
                        nb["id"] = f"pi-durable-antigravity-{b.get('id', qg)}"
                        nb["group"] = "Pi Durable · Antigravity (3p)" if qg == "3p" else "Pi Durable · Antigravity"
                        nb["quota_group"] = pd_qg
                        buckets.append(nb)
                        by_qgroup.setdefault(qg, []).append(nb)
                    plan_parts.append("Antigravity")
                    agy_buckets_added = True

                    for m in models:
                        if not m["id"].startswith("antigravity/"):
                            continue
                        bare = m["id"].split("/", 1)[1]
                        qg = agy_quota_group(bare) or "gemini"
                        grp_buckets = by_qgroup.get(qg) or by_qgroup.get("gemini") or []
                        valid_b = [b for b in grp_buckets if isinstance(b.get("remaining"), (int, float))]
                        limiting_b = min(valid_b, key=lambda b: (b["remaining"], 0 if b.get("window") == "weekly" else 1)) if valid_b else None
                        min_rem = limiting_b["remaining"] if limiting_b else None
                        st = "exhausted" if (min_rem is not None and min_rem <= 0.001) else ("low" if (min_rem is not None and min_rem <= 0.10) else ("ok" if min_rem is not None else "unknown"))
                        five_b = next((b for b in valid_b if b.get("window") == "5h"), None)
                        wk_b = next((b for b in valid_b if b.get("window") == "weekly"), None)
                        mq_entry: dict = {
                            "group": "Pi Durable · Antigravity (3p)" if qg == "3p" else "Pi Durable · Antigravity",
                            "quota_group": f"antigravity-{qg}",
                            "remaining": min_rem,
                            "status": st,
                            "note": "Antigravity 3p pool (via agy ACP)" if qg == "3p" else "Antigravity pool (via agy ACP — separate from Gemini App)",
                        }
                        if five_b is not None:
                            mq_entry["five_hour"] = five_b["remaining"]
                        if wk_b is not None:
                            mq_entry["weekly"] = wk_b["remaining"]
                        if limiting_b is not None:
                            if limiting_b.get("window"):
                                mq_entry["limiting"] = limiting_b["window"]
                            for k in ("reset_time", "reset_eta", "reset_when"):
                                if limiting_b.get(k):
                                    mq_entry[k] = limiting_b[k]
                        model_quota[m["id"]] = mq_entry
            except Exception:
                pass
            if not agy_buckets_added:
                buckets.append({
                    "id": "pi-durable-antigravity",
                    "group": "Pi Durable · Antigravity",
                    "quota_group": "antigravity-gemini",
                    "label": "antigravity · agy ACP",
                    "window": "runtime",
                    "remaining": None,
                    "reset_time": None,
                    "reset_eta": "",
                    "status": "unknown",
                    "description": "Antigravity provider inside Pi Durable (via official agy ACP).",
                })
                for m in models:
                    if m["id"].startswith("antigravity/"):
                        model_quota[m["id"]] = {
                            "group": "Pi Durable · Antigravity",
                            "quota_group": "antigravity-gemini",
                            "remaining": None,
                            "status": "unknown",
                        }

        for prov in ("google", "openai", "openrouter", "opencode"):
            pinfo = auth_status.get(prov) or {}
            if not pinfo.get("ready"):
                continue
            any_ready = True
            is_key = str(pinfo.get("authType", "")).lower() == "api_key"
            st = "metered" if is_key else "unknown"
            tier = str(pinfo.get("tier") or "").strip()
            tier_suffix = f" ({tier})" if tier else ""
            buckets.append({
                "id": f"pi-durable-{prov}",
                "group": f"Pi Durable · {prov}",
                "label": f"{prov} · {'API key' if is_key else str(pinfo.get('authType', 'ready')) + tier_suffix}",
                "window": "metered" if is_key else "runtime",
                "remaining": None,
                "reset_time": None,
                "reset_eta": "",
                "status": st,
                "description": f"{prov} provider inside Pi Durable.",
            })
            for m in models:
                if m["id"].startswith(f"{prov}/"):
                    model_quota[m["id"]] = {"group": f"Pi Durable · {prov}", "remaining": None, "status": st}

        return {
            "adapter": self.id,
            "source": "live_quota" if plan_parts else "auth_probe",
            "auth_ready": any_ready,
            "plan": " · ".join(plan_parts) if plan_parts else "Pi Durable Multi-Provider",
            "buckets": buckets,
            "model_quota": model_quota,
        }

    async def stream(self, req: RunRequest, cancel_event: asyncio.Event) -> AsyncIterator[StreamEvent]:
        node_bin = _find_node(req.binary_override)
        if not node_bin or not _runtime_installed():
            yield StreamEvent(
                type="error",
                text="Pi Durable runtime is not installed. Run `cd core/harness/pi_durable && npm install` (requires Node 22+).",
            )
            return

        config_dir = Path(os.environ.get("KB_HARNESS_CONFIG_DIR", str(DEFAULT_CONFIG_DIR)))
        ensure_private_dir(config_dir / "pi_durable_sessions")
        db_path = str(session_db(config_dir, req.session_id, req.backend_session_id))

        extra_env: dict[str, str] = {
            **_auth_env_overrides(),
            **_agy_bin_env_overrides(),
            "KB_GUARD_PYTHON": sys.executable,
            "KB_TOOL_GUARD_SCRIPT": TOOL_GUARD_SCRIPT,
            "KB_CLI_SCRIPT": KB_CLI_SCRIPT,
            "KB_CLAIMS_PYTHON": sys.executable,
            "KB_CLAIMS_SCRIPT": CLAIMS_SCRIPT,
        }
        extras = _extra_extensions_env()
        if extras:
            extra_env["KB_PI_DURABLE_EXTRA_EXTENSIONS"] = extras

        cmd = [
            node_bin,
            str(RUNNER_SCRIPT),
            "--rpc",
            "--db",
            db_path,
            "--cwd",
            req.workspace_path,
            "--mode",
            req.mode or "auto",
        ]

        prompt = build_effective_prompt(
            req, native_tools=NATIVE_TOOL_PROMPT + (ASK_PROMPT if req.can_ask else "")
            + (FACTORY_TOOL_PROMPT if str(FACTORY_DURABLE_EXT) in extras else ""))
        yield StreamEvent(type="session_id", text=db_path)

        emitted_error = False
        how_it_ended = ""
        with PushGuardEnv(allow_push=req.allow_push, extra_env=extra_env, req=req) as env:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=req.workspace_path,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=STREAM_LIMIT,
                env=env,
            )
            track_process(req.session_id, proc.pid)

            async def _send(payload: dict) -> None:
                if proc.stdin and not proc.stdin.is_closing():
                    proc.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
                    await proc.stdin.drain()

            async def _abort() -> None:
                await _send({"type": "detach" if getattr(ctrl, "detach", False) else "abort"})

            ctrl = getattr(req, "control", None)
            stderr_task = asyncio.create_task(drain_stderr(proc.stderr))
            watcher = asyncio.create_task(watch_cancel_with_kill(proc, cancel_event, on_abort=_abort))

            # Optional mid-turn live steering via req.control (LiveControl.get() / close())
            steer_task: asyncio.Task | None = None
            if ctrl is not None:
                ctrl.ready = True

                async def _pump_steer() -> None:
                    while not cancel_event.is_set() and not getattr(ctrl, "closed", False):
                        try:
                            msg = await ctrl.get()
                        except asyncio.CancelledError:
                            break
                        except Exception:
                            break
                        if msg is None:
                            break
                        if isinstance(msg, dict):
                            mtype = msg.get("type", "say")
                            if mtype == "say":
                                txt = str(msg.get("text") or "").strip()
                                if txt:
                                    await _send({"type": "steer", "content": txt})
                            elif mtype in ("answer", "cancel_job"):  # the user, about a job that waits for them
                                await _send(msg)
                        else:
                            txt = str(msg).strip()
                            if txt:
                                await _send({"type": "steer", "content": txt})

                if hasattr(ctrl, "get"):
                    steer_task = asyncio.create_task(_pump_steer())

            try:
                assert proc.stdin is not None and proc.stdout is not None
                base_model, effort = split_model_effort(req.model or "anthropic/claude-sonnet-5-6")
                prompt_cmd = {
                    "type": "prompt",
                    "content": prompt,
                    "model": base_model,
                    "requestId": f"{req.session_id}-{int(time.time() * 1000)}",
                }
                if effort:
                    prompt_cmd["thinking"] = effort
                if req.drop_jobs:
                    prompt_cmd["dropJobs"] = True
                if req.resume_job is not None:
                    prompt_cmd = {"type": "resume", "answer": req.resume_job.get("answer"), "cancelJob": req.resume_job.get("cancel")}
                await _send(prompt_cmd)

                open_steps: dict[str, dict] = {}
                step_seq = 0
                while True:
                    line_b = await proc.stdout.readline()
                    if not line_b:
                        break
                    line = line_b.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    rtype = rec.get("type")
                    if rtype == "delta" and rec.get("text"):
                        yield StreamEvent(type="delta", text=str(rec["text"]))
                    elif rtype == "thinking" and rec.get("text"):
                        yield StreamEvent(type="thinking", text=str(rec["text"]))
                    elif rtype == "usage" and isinstance(rec.get("data"), dict):
                        yield StreamEvent(type="usage", data=rec["data"])
                    elif rtype == "tool":
                        step_seq += 1
                        tid = str(rec.get("callId") or f"pd-t-{step_seq}")
                        tname = str(rec.get("name") or "tool")
                        st = str(rec.get("status") or "running")
                        ui_state = "done" if st == "done" else "active"
                        ev = tool_step(tid, tname, rec.get("args"), state=ui_state)
                        out_txt = str(rec.get("output") or "")
                        if out_txt:
                            ev.data["output"] = _clip(out_txt, MAX_STEP_OUTPUT)
                        open_steps[tid] = dict(ev.data)
                        yield ev
                    elif rtype == "tool_result":
                        tid = str(rec.get("callId") or "")
                        base_data = open_steps.pop(tid, None)
                        if base_data is None:
                            base_data = tool_step(tid or f"pd-t-{step_seq + 1}", str(rec.get("name") or "tool"), rec.get("args"), state="done").data
                        data = dict(base_data)
                        data["state"] = "error" if rec.get("isError") else "done"
                        out_txt = str(rec.get("output") or "")
                        if out_txt:
                            data["output"] = _clip(out_txt, MAX_STEP_OUTPUT)
                        yield StreamEvent(type="tool", text=data["label"], data=data)
                    elif rtype == "parked" and not req.can_ask:
                        await _send({"type": "abort"})
                        emitted_error = True
                        yield StreamEvent(type="error", text="Stopped: this needs the user's answer, and they can only be asked in a chat of their own.")
                    elif rtype in ("jobs", "parked"):
                        yield StreamEvent(type=rtype, data={"jobs": rec.get("jobs") or []})
                    elif rtype == "error":
                        emitted_error = True
                        yield StreamEvent(type="error", text=str(rec.get("text") or "Pi Durable error"))
                    elif rtype == "done":
                        how_it_ended = str(rec.get("status") or "")
                        await _send({"type": "close"})
                        break

                try:
                    proc.stdin.close()
                except Exception:
                    pass
                rc = await proc.wait()
                stderr_txt = await stderr_task
                if how_it_ended == "detached":
                    yield StreamEvent(type="detached")
                elif cancel_event.is_set():
                    yield StreamEvent(type="status", text="Turn cancelled.")
                elif rc != 0 and not emitted_error:
                    yield StreamEvent(type="error", text=stderr_txt or f"pi-durable exited with status {rc}")
                yield StreamEvent(type="done", data={"exit_code": rc})
            finally:
                if ctrl is not None and hasattr(ctrl, "close"):
                    ctrl.close()
                if steer_task is not None and not steer_task.done():
                    steer_task.cancel()
                watcher.cancel()
                if not stderr_task.done():
                    stderr_task.cancel()
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()


ADAPTER_CLASS = PiDurableAdapter
