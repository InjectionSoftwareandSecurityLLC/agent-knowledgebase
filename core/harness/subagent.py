"""Unified cross-harness subagent dispatcher for KB Harness.

Lets ANY integrated harness (Claude Code, Antigravity, Gemini CLI, OpenCode, Pi,
or any future adapter) kick off bounded subagent work via `kb-tool delegate` (or
`kb_delegate` on Pi), routed through the Phase 5 combo + eligibility gate
(defaulting to the `cheap` combo) with `PushGuardEnv` enforced (`allow_push=False`)
and automatic usage + list-price cost accounting.
"""
from __future__ import annotations

import asyncio
import os
import secrets
import time
from pathlib import Path
from typing import Any

from . import disk_watchdog
from .adapters import AdapterRegistry
from .adapters.base import RunRequest
from .combos import get_combos, resolve_combo
from .config import DEFAULT_CONFIG_DIR, KB_ROOT, HarnessConfig
from .costs import estimate_cost
from .quota import QuotaManager, rank_options
from .usage import normalize_usage

MAX_SUBAGENT_DEPTH = 2


async def dispatch_subagent(
    prompt: str,
    *,
    workspace: Path | str | None = None,
    combo: str = "cheap",
    adapter_id: str = "",
    model_id: str = "",
    mode: str = "plan",
    timeout: int = 300,
    config_dir: Path = DEFAULT_CONFIG_DIR,
    kb_root: Path = KB_ROOT,
    dry_run: bool = False,
    registry: AdapterRegistry | None = None,
    quota_mgr: QuotaManager | None = None,
) -> dict[str, Any]:
    """Resolve the target adapter/model (via combo or explicit pick) and run a bounded subagent turn."""
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return {"ok": False, "error": "Subagent prompt is required."}

    disk = disk_watchdog.status(by="delegate")
    if disk["halted"]:
        return {"ok": False, "error": disk_watchdog.halt_message(disk)}

    depth = int(os.environ.get("KB_SUBAGENT_DEPTH", "0") or "0")
    if depth >= MAX_SUBAGENT_DEPTH and not dry_run:
        return {
            "ok": False,
            "error": f"Subagent nesting limit reached (KB_SUBAGENT_DEPTH={depth}, max={MAX_SUBAGENT_DEPTH}).",
        }

    cfg = HarnessConfig(config_dir=config_dir, kb_root=kb_root)
    reg = registry or AdapterRegistry()
    qm = quota_mgr or QuotaManager(config_dir / "quota_state.json")
    acfg = cfg.data.get("adapters") or {}
    overrides = acfg.get("binary_overrides") or {}
    enabled = acfg.get("enabled") or None

    detected = await asyncio.to_thread(reg.detect_all, overrides)
    quotas = await asyncio.to_thread(qm.snapshot_all, reg, detected, overrides, False)
    eligible, _, _ = rank_options(detected, quotas, enabled, "best", include_skipped=True)

    trace: list[dict[str, Any]] = []
    source = "explicit"
    chosen_adapter = (adapter_id or "").strip().lower()
    chosen_model = (model_id or "").strip()

    if not chosen_adapter:
        combos_map = get_combos(cfg.data)
        resolved = resolve_combo(
            combo or "cheap",
            combos_map,
            eligible,
            task_kind="code" if combo == "cheap" else combo,
            cooled=lambda a, m: bool(qm.active_cooldown(a, m)),
        )
        trace = resolved.get("trace") or []
        source = str(resolved.get("source") or "none")
        picked = resolved.get("picked")
        if not picked:
            return {
                "ok": False,
                "error": f"No eligible adapter/model available for combo '{combo}'.",
                "combo": combo,
                "trace": trace,
            }
        chosen_adapter = picked["adapter"]
        chosen_model = picked["model"]

    adapter = reg.get(chosen_adapter)
    if not adapter:
        return {"ok": False, "error": f"Unknown adapter: {chosen_adapter}", "trace": trace}

    if await asyncio.to_thread(qm.may_train, reg, chosen_adapter, chosen_model, overrides.get(chosen_adapter)):
        # Only a person can approve this, with the button in a chat; a subagent has no one to ask.
        return {
            "ok": False,
            "error": f"{chosen_model or chosen_adapter} may train on what it is sent, so it needs the user's approval "
                     "in a chat. Subagents can't use it; pick another model or combo.",
            "adapter": chosen_adapter, "model": chosen_model, "trace": trace,
        }

    ws_path = str(Path(workspace).expanduser().resolve()) if workspace else str(Path(kb_root).resolve())
    eff_mode = mode if mode in ("plan", "edit") else "plan"

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "adapter": chosen_adapter,
            "model": chosen_model,
            "combo": combo,
            "source": source,
            "mode": eff_mode,
            "workspace": ws_path,
            "trace": trace,
        }

    req = RunRequest(
        session_id=f"subagent-{secrets.token_hex(6)}",
        prompt=clean_prompt,
        workspace_path=ws_path,
        kb_root=str(Path(kb_root).resolve()),
        model=chosen_model,
        mode=eff_mode,
        allow_push=False,
        binary_override=overrides.get(chosen_adapter),
    )

    cancel_event = asyncio.Event()
    started = time.monotonic()
    chunks: list[str] = []
    errors: list[str] = []
    usage: dict[str, Any] = {}

    async def _collect() -> None:
        nonlocal usage
        async for ev in adapter.stream(req, cancel_event):
            if ev.type == "delta" and ev.text:
                chunks.append(ev.text)
            elif ev.type == "error" and ev.text:
                errors.append(ev.text)
            elif ev.type == "usage" and isinstance(ev.data, dict):
                usage = dict(ev.data)
            elif ev.type == "done" and isinstance(ev.data, dict):
                if isinstance(ev.data.get("usage"), dict):
                    usage = ev.data["usage"]

    prev_depth = os.environ.get("KB_SUBAGENT_DEPTH")
    os.environ["KB_SUBAGENT_DEPTH"] = str(depth + 1)
    try:
        await asyncio.wait_for(_collect(), timeout=max(10, int(timeout)))
    except asyncio.TimeoutError:
        cancel_event.set()
        errors.append(f"Subagent timed out after {timeout}s.")
    except Exception as exc:
        cancel_event.set()
        errors.append(str(exc))
    finally:
        if prev_depth is None:
            os.environ.pop("KB_SUBAGENT_DEPTH", None)
        else:
            os.environ["KB_SUBAGENT_DEPTH"] = prev_depth

    usage = normalize_usage(usage)
    elapsed = round(time.monotonic() - started, 2)
    output = "".join(chunks).strip()
    qm.record_usage(
        chosen_adapter,
        chosen_model,
        usage,
        prompt_chars=len(clean_prompt),
        reply_chars=len(output),
    )

    cost = estimate_cost(
        chosen_adapter,
        chosen_model,
        input_tokens=int(usage.get("input_tokens") or 0),
        output_tokens=int(usage.get("output_tokens") or 0),
        cached_tokens=int(usage.get("cached_tokens") or 0),
        content_chars=len(clean_prompt) + len(output),
    )

    ok = bool(output) and not errors
    return {
        "ok": ok,
        "adapter": chosen_adapter,
        "model": chosen_model,
        "combo": combo,
        "source": source,
        "mode": eff_mode,
        "workspace": ws_path,
        "output": output,
        "error": "; ".join(errors) if errors else "",
        "usage": usage,
        "cost": cost,
        "duration_s": elapsed,
        "trace": trace,
    }


def dispatch_subagent_sync(**kwargs: Any) -> dict[str, Any]:
    return asyncio.run(dispatch_subagent(**kwargs))
