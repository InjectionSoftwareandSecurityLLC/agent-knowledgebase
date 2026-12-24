"""Unified cross-harness subagent dispatcher for KB Harness.

Lets ANY integrated harness (Claude Code, Antigravity, Gemini CLI, OpenCode, Pi,
or any future adapter) kick off bounded subagent work via `kb-tool delegate` (or
`kb_delegate` on Pi), routed through the Phase 5 combo + eligibility gate
(defaulting to the `cheap` combo) with `PushGuardEnv` enforced (`allow_push=False`)
and automatic usage + list-price cost accounting.
"""
from __future__ import annotations

import asyncio
import dataclasses
import os
import secrets
import time
from pathlib import Path
from typing import Any

from . import disk_watchdog
from .agent_chats import Inbox, LiveControl, Run
from .agent_inbox_hook import as_turn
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
    label: str = "",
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

    agents_dir = Path(config_dir) / "agents"
    inbox = Inbox(agents_dir)
    run = Run(agents_dir, f"subagent-{secrets.token_hex(6)}")
    req = RunRequest(
        session_id=run.id,
        prompt=clean_prompt,
        workspace_path=ws_path,
        kb_root=str(Path(kb_root).resolve()),
        model=chosen_model,
        mode=eff_mode,
        allow_push=False,
        binary_override=overrides.get(chosen_adapter),
        agents_dir=str(agents_dir),
    )
    run.start(
        session=os.environ.get("KB_SESSION_ID") or os.environ.get("KB_HARNESS_SESSION_ID") or "",
        parent=os.environ.get("KB_AGENT_ID", ""), label=(label or clean_prompt.splitlines()[0])[:120],
        adapter=chosen_adapter, model=chosen_model, mode=eff_mode, workspace=ws_path, backend_session_id="",
    )
    run.add({"who": "lead", "text": clean_prompt})

    deadline = time.monotonic() + max(10, int(timeout))
    stopped = False
    cancel_event = asyncio.Event()
    started = time.monotonic()
    chunks: list[str] = []
    errors: list[str] = []
    usage: dict[str, Any] = {}

    def _note(messages: list[dict]) -> None:
        nonlocal deadline
        for m in messages:
            run.add({"who": "relay" if m.get("relay") else "you", "by": m.get("relay") or "", "text": m["text"]})
        deadline += max(10, int(timeout))  # what a person asks for on top gets time of its own

    async def _listen(control: LiveControl) -> None:
        """Pass on what people write to this agent, and stop it or one of its subagents when asked."""
        nonlocal stopped
        while True:
            await asyncio.sleep(0.4)
            for target in run.stops():
                if target == run.id:
                    stopped = True
                    cancel_event.set()
                else:
                    control.put({"type": "stop_agent", "id": target})
            if not inbox.waiting(run.id):
                continue
            if not control.ready:
                if run.meta.get("backend_session_id"):
                    cancel_event.set()  # this CLI takes no messages mid-turn: stop, then resume with it
            elif not control.closed:
                messages = inbox.take(run.id)
                if messages and control.put({"type": "say", "text": as_turn(messages)}):
                    _note(messages)

    async def _turn() -> None:
        nonlocal usage
        async for ev in adapter.stream(req, cancel_event):
            if ev.type == "delta" and ev.text:
                chunks.append(ev.text)
                run.add({"who": "agent", "text": ev.text})
            elif ev.type == "tool" and not (ev.data or {}).get("parent"):
                run.add({"who": "tool", **{k: ev.data.get(k) or "" for k in ("id", "label", "state", "detail", "output")}})
            elif ev.type == "session_id" and ev.text and ev.text != run.meta.get("backend_session_id"):
                run.save(backend_session_id=ev.text)
            elif ev.type == "error" and ev.text:
                errors.append(ev.text)
                run.add({"who": "mark", "text": ev.text})
            elif ev.type == "usage" and isinstance(ev.data, dict):
                usage = dict(ev.data)
            elif ev.type == "done" and isinstance(ev.data, dict):
                if isinstance(ev.data.get("usage"), dict):
                    usage = ev.data["usage"]

    async def _collect() -> None:
        nonlocal req, cancel_event
        while True:
            control = LiveControl()
            req = dataclasses.replace(req, control=control)
            listener = asyncio.create_task(_listen(control))
            try:
                await _turn()
            finally:
                listener.cancel()
            messages = [] if stopped or errors else inbox.take(run.id)
            if not messages:
                return
            _note(messages)
            backend, again = run.meta.get("backend_session_id") or "", as_turn(messages)
            if not backend:  # a CLI that can't resume: give it the conversation so far
                again = f"Your task was:\n{clean_prompt}\n\nYour answer so far:\n{''.join(chunks)[-12000:]}\n\n{again}"
            chunks.append("\n\n")
            cancel_event = asyncio.Event()
            req = dataclasses.replace(req, prompt=again, backend_session_id=backend)

    async def _until_deadline() -> None:
        work = asyncio.create_task(_collect())
        try:
            while not work.done():
                left = deadline - time.monotonic()
                if left <= 0:
                    raise asyncio.TimeoutError
                await asyncio.wait({work}, timeout=min(left, 5))
            await work
        finally:
            work.cancel()

    prev_depth = os.environ.get("KB_SUBAGENT_DEPTH")
    prev_agent = os.environ.get("KB_AGENT_ID")
    os.environ["KB_SUBAGENT_DEPTH"] = str(depth + 1)
    os.environ["KB_AGENT_ID"] = run.id
    try:
        await _until_deadline()
        if stopped:
            errors.append("The user stopped this agent.")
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
        if prev_agent is None:
            os.environ.pop("KB_AGENT_ID", None)
        else:
            os.environ["KB_AGENT_ID"] = prev_agent
        run.save(state="stopped" if stopped else "failed" if errors else "finished")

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
