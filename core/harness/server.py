#!/usr/bin/env python3
"""KB Harness server, multi-device WebSocket hub, guided setup wizard, and CLI.

Serves the private KB web interface on 127.0.0.1 (fronted by Tailscale Serve
for automatic tailnet-only HTTPS, or standalone --tls-cert/--tls-key).

Usage:
  .venv/bin/python -m core.harness.server setup [--port 8787]
  .venv/bin/python -m core.harness.server serve [--host 127.0.0.1] [--port 8787] [--tls-cert F --tls-key F]
  .venv/bin/python -m core.harness.server init [--password PW] [--enable-totp] [--adapters a,b] [--tailscale-user U]
  .venv/bin/python -m core.harness.server tailscale [--port 8787] [--off] [--dry-run]
  .venv/bin/python -m core.harness.server service [--platform macos|linux] [--install] [--dry-run]
"""
import argparse
import asyncio
import dataclasses
import datetime as dt
import getpass
import hmac
import json
import os
import logging
import platform
import re
import secrets
import select
import shlex
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
import xml.sax.saxutils as xmlutils
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .adapters import AdapterRegistry
from .adapters._installer import auth_spec, install_adapter, load_provider_keys, save_provider_key
from .adapters.base import RunRequest, prompt_requests_push, split_model_effort
from .backup import create_backup_archive, restore_backup_archive
from .auth import (
    WS_PROTOCOL,
    check_rate_limit,
    clear_failed_logins,
    clear_session_cookie,
    client_key,
    generate_totp_secret,
    hash_password,
    is_direct_localhost_request,
    issue_session_token,
    qr_svg_data_uri,
    record_failed_login,
    require_auth,
    session_of,
    set_session_cookie,
    totp_uri,
    verify_password,
    verify_totp,
    verify_ws_auth_and_origin,
)
from .checkpoints import create_checkpoint, restore_checkpoint, workspace_diff
from .capabilities import verify_parity
from .claims import Registry as ClaimsRegistry
from .compaction import build_continuity_context, should_auto_compact, soft_compact_session
from .pre_router import pre_route_prompt
from .review_queue import ReviewQueue, detect_turn_efficiencies
from .concurrency import ConcurrencyManager
from .config import BUILTIN_ADAPTERS, DEFAULT_CONFIG_DIR, DEFAULT_HOST, DEFAULT_PORT, HarnessConfig, KB_ROOT
from .kb_api import (
    get_git_status,
    list_kb_tree,
    read_kb_page,
    read_tasks_and_drafts,
    run_kb_health,
    run_kb_sync,
    search_kb,
)
from .quota import (
    QuotaManager,
    HARNESS_NAMES,
    best_harness_for,
    build_catalog,
    classify_task,
    extract_reset_time_from_error,
    format_reset_eta,
    format_reset_when,
    OVERLOAD_RETRY_DELAYS,
    classify_provider_error,
    looks_like_rate_limit,
    parse_iso_dt,
    parse_model,
    pick_fallback,
    rank_every_option,
    rank_options,
    recommend_best,
)
from .combos import (
    DEFAULT_COMBOS,
    format_entry,
    get_combos,
    normalize_entries,
    resolve_combo,
    validate_combo_name,
)
from .costs import summarize_costs
from .model_audit import audit_models
from .scheduled_tasks import Scheduler
from .store import SessionStore
from .usage import chat_usage, estimate_usage, normalize_usage
from .themes import (
    appearance_from,
    normalize_custom_color,
    resolve_theme,
    theme_catalog,
)
from . import pi_jobs
from .adapters.pi_durable import session_db
from .terminal_ws import run_pty_websocket
from . import voice as voice_api
from . import live_api
from . import agent_chats
from .agent_chats import LiveControl
from . import ops_api
from . import wiki_server
from . import disk_api
from . import disk_watchdog
from . import colab_gpu
from .plugins import HarnessPlugin, PluginRegistry
from .voice import HERMES_VOICE_PROMPT, voice_prompt_for
try:
    from . import oidc_provider
except ModuleNotFoundError as exc:  # updated, but its new packages aren't installed yet: only signing in to other apps is off
    if exc.name not in ("jwt", "cryptography"):
        raise
    oidc_provider = None
from .kb_api import complete_initial_setup_task, get_identity, save_app_workspace, save_identity
from .workspace_api import (
    create_workspace_entry,
    delete_workspace_entry,
    list_workspace_dir,
    read_workspace_file,
    rename_workspace_entry,
    search_workspace_files,
    write_workspace_file,
)

HERE = Path(__file__).resolve().parent
STATIC_DIR = HERE / "static"
HARNESS_FONTS_DIR = STATIC_DIR / "fonts"
SITE_FONTS_DIR = KB_ROOT / "core" / "site" / "static" / "fonts"

EDIT_TOOLS = ("edit", "multiedit", "write", "patch", "notebookedit", "apply_patch")


def git_head(path: str) -> str:
    """The workspace's HEAD commit, or "" when it isn't a git repo."""
    try:
        r = subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def interrupted_turn_note(partial: str, steps: list[dict], workspace: str, start_head: str) -> str:
    """What the next turn needs when the user's new message interrupted a running turn:
    keep the finished work, recover from the workspace, and follow the new instruction."""
    lines = [
        "[KB-HARNESS INTERRUPT] Your previous turn in this chat was interrupted by a new message "
        "from the user. Inspect the current workspace state (`git status`, `git diff`), keep the "
        "work already done without redoing it, and continue with the new message and whatever it adds."
    ]
    ctx = turn_resume_context(steps, workspace, start_head)
    if ctx:
        lines.append(ctx)
    text = (partial or "").strip()
    if text:
        lines.append("The interrupted turn had said or done so far:\n" + text[-2500:])
    return "\n\n".join(lines)


def turn_resume_context(steps: list[dict], workspace: str, start_head: str) -> str:
    """What a resumed agent needs to tell its own uncommitted work from other chats':
    the files this turn's edit tools touched and the commit the turn started from."""
    files: list[str] = []
    for s in steps:
        if (s.get("name") or "").lower() in EDIT_TOOLS and s.get("path"):
            p = s["path"]
            try:
                p = os.path.relpath(p, workspace) if os.path.isabs(p) else p
            except ValueError:
                pass
            if p not in files:
                files.append(p)
    shell = any((s.get("name") or "").lower() in ("bash", "shell", "run_command", "exec") for s in steps)
    lines = []
    if start_head:
        lines.append(f"The stopped turn started at commit {start_head[:12]}; commits after it are its own (`git log {start_head[:12]}..HEAD`).")
    if files:
        lines.append("Files the stopped turn edited with its edit tools:\n" + "\n".join(f"- {f}" for f in files[:60]))
    elif steps:
        lines.append("The stopped turn edited no files with its edit tools.")
    if shell:
        lines.append("It also ran shell commands, which may have changed other files.")
    if lines:
        lines.append("Uncommitted changes to any other file belong to another chat or to the maintainer: leave them alone.")
    return "\n".join(lines)


# --------------------------------------------------------------- Pydantic models

class InitRequest(BaseModel):
    password: str = Field(min_length=8)
    enable_totp: bool = False
    totp_code: str = ""
    adapters: list[str] = Field(default_factory=list)
    custom_adapter_note: str = ""
    allowed_tailscale_users: list[str] = Field(default_factory=list)
    agent_name: str = ""
    agent_aliases: list[str] = Field(default_factory=list)
    maintainer_name: str = ""
    maintainer_alias: str = ""
    maintainer_title: str = ""
    app_workspace: str = ""


class PersonaRequest(BaseModel):
    name: str = ""
    aliases: list[str] = Field(default_factory=list)


class TailscaleActionRequest(BaseModel):
    enable: bool = True
    port: int = DEFAULT_PORT


class TailscaleUsersRequest(BaseModel):
    allowed_tailscale_users: list[str] = Field(default_factory=list)


class ServiceInstallRequest(BaseModel):
    port: int = DEFAULT_PORT


class AdapterInstallRequest(BaseModel):
    adapter_id: str


class AdapterAuthRequest(BaseModel):
    adapter_id: str
    api_key: str = ""
    env_var: str = ""


class BackupExportRequest(BaseModel):
    include_config: bool = True
    include_voice_keys: bool = True
    include_kb: bool = True


class RestartRequest(BaseModel):
    delay: float = 0.4
    wait_for_turns: bool = True


class LoginRequest(BaseModel):
    password: str
    totp_code: str = ""


class CreateSessionRequest(BaseModel):
    title: str = "New chat"
    workspace_id: str = "kb"
    adapter: str = ""
    model: str = ""
    mode: str = "edit"
    write_scope: str = ""


class UpdateSessionRequest(BaseModel):
    title: str | None = None
    workspace_id: str | None = None
    adapter: str | None = None
    model: str | None = None
    mode: str | None = None
    write_scope: str | None = None


class ThemeRequest(BaseModel):
    theme: str


class AppearanceRequest(BaseModel):
    dynamic_themes: bool = True
    custom_color: str = ""


class ComboSetRequest(BaseModel):
    name: str
    entries: list[Any] | None = None


class ComboTestRequest(BaseModel):
    combo: str = "general"
    task_kind: str | None = None
    exclude: list[str] = Field(default_factory=list)


class SendPromptRequest(BaseModel):
    prompt: str = Field(min_length=1)
    allow_push: bool = False
    force: bool = False
    queue: bool = False
    voice: bool = False  # spoken turn: reply as the KB Assistant voice persona, briefly


class TrainingApprovalRequest(BaseModel):
    key: str = Field(min_length=1)


def training_key(sess: dict) -> str:
    """What an approval covers: this chat, on this model, in this workspace. Changing either asks again."""
    return f"{sess.get('adapter')}|{sess.get('model') or ''}|{sess.get('workspace_id')}"


class JobAnswerRequest(BaseModel):
    key: str = Field(min_length=1, max_length=300)  # the question that was on screen; refused if it has changed
    approved: bool = False
    note: str = Field(default="", max_length=4000)
    cancel: bool = False


class RewindRequest(BaseModel):
    message_id: int
    restore_files: bool = False


class WriteFileRequest(BaseModel):
    workspace_id: str = "kb"
    path: str
    content: str
    create_parents: bool = False


class CreateEntryRequest(BaseModel):
    workspace_id: str = "kb"
    path: str
    is_dir: bool = False


class RenameEntryRequest(BaseModel):
    workspace_id: str = "kb"
    path: str
    new_path: str


class DeleteEntryRequest(BaseModel):
    workspace_id: str = "kb"
    path: str
    recursive: bool = False


class ForkRequest(BaseModel):
    up_to_message_id: int | None = None


class AutoResumeSettingsRequest(BaseModel):
    enabled: bool = True
    max_attempts: int = 4
    fallback: bool | None = None  # continue on a stand-in agent while one is out of quota


class AddWorkspaceRequest(BaseModel):
    name: str = Field(min_length=1)
    path: str = Field(min_length=1)
    create_under_app_workspace: bool = False


class UpdateAdaptersRequest(BaseModel):
    enabled: list[str] = Field(default_factory=list)
    default_adapter: str = ""
    default_model: str = ""
    auto_select: bool | None = None
    custom_adapter_note: str = ""


class BillingRequest(BaseModel):
    adapter: str
    tier: str  # auto | free | paid


class TotpConfirmRequest(BaseModel):
    password: str
    code: str


class TotpDisableRequest(BaseModel):
    password: str


class GitCommitRequest(BaseModel):
    message: str = Field(min_length=1)
    files: list[str] = Field(default_factory=list)
    all: bool = True
    skip_gate: bool = False


class GitPushRequest(BaseModel):
    confirm: bool = False
    remote: str = "origin"


EDIT_HOOK_ADAPTERS = {"pi-durable", "claude", "gemini", "opencode", "pi"}  # stop an edit before it happens (claims.py hook)
EDIT_TOOL_NAMES = {"edit", "multiedit", "write", "patch", "notebookedit", "apply_patch", "write_file", "replace", "edit_file"}


# --------------------------------------------------------------- Live session hub

class SessionHub:
    """Broadcasts live turn events to every device/tab viewing a shared session."""

    def __init__(
        self,
        cfg: HarnessConfig,
        store: SessionStore,
        registry: AdapterRegistry,
        conc: ConcurrencyManager,
        quota_mgr: QuotaManager | None = None,
    ):
        self.cfg = cfg
        self.store = store
        self.registry = registry
        self.conc = conc
        self.quota_mgr = quota_mgr
        self._start_lock = asyncio.Lock()
        self.disk: disk_api.DiskWatch | None = None  # set by disk_api.register
        self.restart = None  # set by create_app: restart once every turn is done
        # Parallel chats: per-file claims shared with the agents' edit hook and git gate (claims.py).
        self.claims = ClaimsRegistry(Path(cfg.config_dir) / "parallel")
        self.claims.reset()
        conc.claims = self.claims
        self.review_queue = ReviewQueue(Path(cfg.config_dir) / "review_queue.json")
        self.subscribers: dict[str, set[WebSocket]] = defaultdict(set)
        self.active_tasks: dict[str, asyncio.Task] = {}
        self._gate_tasks: set[asyncio.Task] = set()  # KB integrity checks of replies already shown
        self.cancel_events: dict[str, asyncio.Event] = {}
        self.active_buffers: dict[str, dict] = {}
        self._session_events: dict[str, asyncio.Event] = {}
        self.queued_prompts: dict[str, list[dict]] = defaultdict(list)
        self.controls: dict[str, LiveControl] = {}  # the way into each running turn (agent_chats.py)
        # Dynamic theme requests from running agents (written by the `kb-theme` helper).
        self.theme_inbox = Path(cfg.config_dir) / "theme-inbox"
        self.theme_inbox.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.theme_inbox, 0o700)
        except OSError:
            pass
        for stale in self.theme_inbox.glob("*.json"):
            try:
                stale.unlink()
            except OSError:
                pass
        self.theme_tokens: dict[str, str] = {}

    def _drain_theme_inbox(self) -> list[dict]:
        """Consume authenticated `kb-theme` requests from running turns and return changed sessions."""
        changed: list[dict] = []
        if not self.theme_inbox.is_dir():
            return changed
        for path in sorted(self.theme_inbox.glob("*.json")):
            try:
                if path.stat().st_size > 4096:
                    continue
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            finally:
                try:
                    path.unlink()
                except OSError:
                    pass
            if not isinstance(data, dict):
                continue
            sid = str(data.get("session_id") or "")
            token = str(data.get("token") or "")
            expected = self.theme_tokens.get(sid, "")
            if not sid or not expected or not hmac.compare_digest(token, expected):
                continue
            if not self.is_running(sid):
                continue
            theme_id = resolve_theme(str(data.get("theme") or ""))
            if not theme_id:
                continue
            sess = self.store.set_session_theme(sid, theme_id)
            if sess:
                changed.append(sess)
        return changed

    async def theme_inbox_loop(self) -> None:
        while True:
            try:
                for sess in await asyncio.to_thread(self._drain_theme_inbox):
                    await self.broadcast(sess["id"], {"type": "theme", "theme": sess.get("theme", "core"), "session": sess})
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            await asyncio.sleep(0.15)

    def wake_event(self, session_id: str) -> asyncio.Event:
        ev = self._session_events.get(session_id)
        if ev is None:
            ev = asyncio.Event()
            self._session_events[session_id] = ev
        return ev

    def notify(self, session_id: str) -> None:
        ev = self._session_events.get(session_id)
        if ev is not None:
            ev.set()

    async def broadcast(self, session_id: str, event: dict) -> None:
        dead = []
        for ws in list(self.subscribers.get(session_id, ())):
            try:
                await asyncio.wait_for(ws.send_json(event), timeout=3.0)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.subscribers[session_id].discard(ws)

    def is_running(self, session_id: str) -> bool:
        t = self.active_tasks.get(session_id)
        return t is not None and not t.done()

    def live_state(self, session_id: str) -> dict:
        buf = self.active_buffers.get(session_id)
        return {
            "running": self.is_running(session_id),
            "buffer": buf or None,
            "queue": list(self.queued_prompts.get(session_id) or []),
            "jobs": self.jobs(session_id),
        }

    # --- durable jobs (pi_jobs.py) ---

    def jobs(self, session_id: str) -> list[dict]:
        """The chat's unfinished durable jobs: as its turn reports them, or from its database when none runs."""
        if self.is_running(session_id):
            return list((self.active_buffers.get(session_id) or {}).get("jobs") or [])
        sess = self.store.get_session(session_id)
        if not sess or sess["adapter"] != "pi-durable" or not sess.get("backend_session_id"):
            return []
        return pi_jobs.live_jobs(session_db(self.cfg.config_dir, session_id, sess["backend_session_id"]))

    def waits_for_user(self, session_id: str) -> bool:
        """No turn runs, and the chat can't go on until the user answers a job."""
        return not self.is_running(session_id) and pi_jobs.only_waiting(self.jobs(session_id))

    async def answer_job(self, session_id: str, job_id: int, body: "JobAnswerRequest") -> dict:
        """The user's answer to a waiting job: into the running turn, or with a new run of the chat that carries on."""
        job = next((j for j in self.jobs(session_id) if j["id"] == job_id and j.get("ask")), None)
        if not job or job["ask"].get("key") != body.key:
            raise HTTPException(status_code=409, detail="This isn't waiting for an answer any more. The chat shows what is.")
        ask, note = job["ask"], body.note.strip()
        title = str(ask.get("title") or job["kind"])
        if body.cancel:
            text, item = f"Stop this job: {title}", {"type": "cancel_job", "taskId": job_id}
        else:
            if body.approved and ask.get("canApprove") is False:
                raise HTTPException(status_code=400, detail="There is no saved work to approve. Send it back with a note.")
            if not body.approved and ask.get("needsNote") and not note:
                raise HTTPException(status_code=400, detail="Say what should change.")
            text = f"{'Approved' if body.approved else 'Not approved'}: {title}" + (f"\n\n{note}" if note else "")
            item = {"type": "answer", "taskId": job_id, "key": body.key, "approved": body.approved, "note": note, "by": "user"}
        meta = {"job_answer": {"job": job_id, "kind": job["kind"], "approved": body.approved, "cancel": body.cancel}}
        if self.is_running(session_id):
            control = self.controls.get(session_id)
            if control is None or not control.put(item):
                raise HTTPException(status_code=409, detail="The chat is between two steps. Try again in a moment.")
            msg = self._safe_add_message(session_id, "user", text, meta={"live": True, **meta})
            await self.broadcast(session_id, {"type": "user_message", "message": msg})
            return msg or {}
        return await self.start_turn(session_id, text, message_meta=meta,
                                     resume_job={"cancel": job_id} if body.cancel else {"answer": item})

    async def resume_left_jobs(self) -> None:
        """After a start: chats whose job was cut off or asleep go on, those that wait for the user say so."""
        for sess in self.store.list_sessions(limit=1000):
            sid = sess["id"]
            try:
                jobs = await asyncio.to_thread(self.jobs, sid)
                waits = pi_jobs.only_waiting(jobs)
                if waits != (sess["status"] == "waiting_approval"):
                    self.store.set_status(sid, "waiting_approval" if waits else "idle")
                while jobs and not waits and disk_api.halted():
                    await asyncio.sleep(30)
                if jobs and not waits and not self.is_running(sid):
                    await self.start_turn(sid, "[KB-HARNESS] The harness restarted. This chat's unfinished job goes on by itself.",
                                          message_meta={"job_resumed": True}, resume_job={})
            except Exception:
                logging.getLogger("kb_harness").exception("could not carry on the job of chat %s", sid)

    async def require_training_ok(self, sess: dict) -> bool:
        """Whether this chat's model may train on what it is sent; refuses (428) until the user has
        approved it. Checked before anything is saved or a running turn is interrupted."""
        if self.quota_mgr is None:
            return False
        overrides = (self.cfg.data.get("adapters") or {}).get("binary_overrides") or {}
        aid, model = sess["adapter"], sess.get("model", "")
        if not await asyncio.to_thread(self.quota_mgr.may_train, self.registry, aid, model, overrides.get(aid)):
            return False
        if sess.get("training_ok") != training_key(sess):
            raise HTTPException(
                status_code=428,
                detail=f"{model or aid} may train on what it is sent. Approve it for this chat before it starts.",
                headers={"X-KB-Training-Key": training_key(sess)},
            )
        return True

    async def enqueue_prompt(
        self,
        session_id: str,
        prompt: str,
        explicit_allow_push: bool = False,
        voice: bool = False,
        meta: dict | None = None,
    ) -> dict:
        sess = self.store.get_session(session_id)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        item = {
            "id": secrets.token_hex(4),
            "prompt": prompt,
            "allow_push": bool(explicit_allow_push),
            "voice": bool(voice),
            "meta": meta or {},
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        self.queued_prompts[session_id].append(item)
        await self.broadcast(session_id, {
            "type": "queue_updated",
            "session_id": session_id,
            "queue": list(self.queued_prompts[session_id]),
        })
        return item

    async def remove_queued(self, session_id: str, item_id: str) -> dict | None:
        q = self.queued_prompts.get(session_id)
        if not q:
            return None
        removed = None
        kept = []
        for it in q:
            if it["id"] == item_id and removed is None:
                removed = it
            else:
                kept.append(it)
        self.queued_prompts[session_id] = kept
        await self.broadcast(session_id, {
            "type": "queue_updated",
            "session_id": session_id,
            "queue": list(kept),
        })
        return removed

    async def say(self, session_id: str, text: str, meta: dict | None = None) -> bool:
        """Give the running agent a message without stopping it. False if it can't take one now."""
        control = self.controls.get(session_id)
        if not self.is_running(session_id) or control is None or not control.put({"type": "say", "text": text}):
            return False
        msg = self._safe_add_message(session_id, "user", text, meta={"live": True, **(meta or {})})
        if msg is not None:
            await self.broadcast(session_id, {"type": "user_message", "message": msg})
        return True

    async def deliver(self, session_id: str, text: str, meta: dict | None = None) -> str:
        """Get a message to a chat whatever it is doing: "live" (into the running turn), "queued" or "started"."""
        if not self.is_running(session_id) and not self.waits_for_user(session_id):
            try:
                await self.start_turn(session_id, text, message_meta=meta)
                return "started"
            except HTTPException as exc:
                if not (exc.status_code == 409 and self.is_running(session_id)):
                    raise  # else another message got there first
        if await self.say(session_id, text, meta):
            return "live"
        await self.enqueue_prompt(session_id, text, meta=meta)
        return "queued"

    async def cancel_turn(self, session_id: str) -> bool:
        ev = self.cancel_events.get(session_id)
        if ev:
            ev.set()
            await self.conc.notify_waiters()
            return True
        return False

    async def shutdown_all(self) -> None:
        for control in self.controls.values():
            control.detach = True  # durable jobs go on at the next start (resume_left_jobs)
        for sid in list(self.cancel_events.keys()):
            await self.cancel_turn(sid)
        tasks = [t for t in self.active_tasks.values() if not t.done()]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _resume_time(self, adapter_id: str, model: str, cooldown: dict | None, attempts: int):
        """When to retry a quota-stopped turn, and how we know. The reset time printed in the
        error wins; else the adapter's live usage report; else a growing back-off (15, 30, 60,
        120 min) so a guess never burns every attempt in the first hour."""
        now = dt.datetime.now(dt.timezone.utc)
        reason = (cooldown or {}).get("reason") or ""
        if (cooldown or {}).get("kind") == "overloaded":
            until = parse_iso_dt(cooldown.get("reset_time")) or now + dt.timedelta(minutes=5)
            mins = max(1, round((until - now).total_seconds() / 60))
            return until, f"trying again in {mins} min"
        stated = parse_iso_dt(extract_reset_time_from_error(reason))
        if stated and stated > now:
            return stated, "reset time from the provider"
        try:
            overrides = (self.cfg.data.get("adapters") or {}).get("binary_overrides") or {}
            live = await asyncio.to_thread(self.quota_mgr.live_reset, self.registry, adapter_id, model, overrides.get(adapter_id))
        except Exception:
            live = None
        live_dt = parse_iso_dt(live)
        if live_dt and live_dt > now:
            if self.quota_mgr:
                self.quota_mgr.record_rate_limit(adapter_id, model, reason, live_dt.isoformat())
            return live_dt, "reset time from its usage report"
        wait = min(120, 15 * (2 ** max(0, attempts)))
        guess = now + dt.timedelta(minutes=wait)
        if self.quota_mgr:
            self.quota_mgr.record_rate_limit(adapter_id, model, reason, guess.isoformat())
        return guess, f"reset time unknown; checking again in {wait} min"

    async def _pick_stand_in(self, sess: dict, ws: dict, limited_adapter: str, buf: dict):
        """(option, task kind) for the best agent to carry on this job now, or None."""
        try:
            overrides = (self.cfg.data.get("adapters") or {}).get("binary_overrides") or {}
            detected = await asyncio.to_thread(self.registry.detect_all, overrides)
            quotas = await asyncio.to_thread(self.quota_mgr.snapshot_all, self.registry, detected, overrides, False)
            enabled = (self.cfg.data.get("adapters") or {}).get("enabled") or None
            options = rank_every_option(detected, quotas, enabled)
        except Exception:
            return None
        paths = [s.get("path") or "" for s in buf.get("steps") or [] if s.get("path")]
        kind = classify_task(paths, bool(ws.get("is_kb")))
        # Exclude only what is actually spent. Antigravity keeps separate pools per model group
        # (Gemini vs third-party Claude/GPT): a spent Gemini pool must not rule out agy's Claude
        # models, which is what the old blanket (adapter, "*") exclusion did (2026-12-21: a code job
        # fell to a free flash model while agy Claude and Claude Code still had quota). Spent pools
        # and models are also caught by `cooled` (group cooldowns) and the quota status itself.
        exclude = {(limited_adapter, sess.get("model", ""))}
        primary = json.loads(sess.get("primary_json") or "{}")
        spent = [(limited_adapter, sess.get("model", ""))]
        if primary.get("adapter"):
            exclude.add((primary["adapter"], primary.get("model", "")))
            spent.append((primary["adapter"], primary.get("model", "")))
        grouped_spent = {(a, self.quota_mgr._quota_group_for(a, m)) for a, m in spent}
        for o in options:
            a, m = o.get("adapter", ""), o.get("model", "")
            grp = self.quota_mgr._quota_group_for(a, m)
            if (a, grp) in grouped_spent and grp:
                exclude.add((a, m))  # same shared pool as a spent model
            elif any(a == sa and not self.quota_mgr._quota_group_for(sa, sm) for sa, sm in spent):
                exclude.add((a, m))  # adapter with one shared pool (or unknown split): all of it is spent
        combos_map = get_combos(self.cfg.data)
        resolved = resolve_combo(
            kind,
            combos_map,
            options,
            task_kind=kind,
            exclude=exclude,
            cooled=lambda a, m: bool(self.quota_mgr.active_cooldown(a, m)),
        )
        opt = resolved.get("picked")
        return (opt, kind) if opt else None

    async def _ensure_model_available(self, sess: dict) -> dict:
        """Move a chat whose saved adapter/model disappeared (a provider was removed, or an
        effort id was renamed) to the best detected option for the same family and effort."""
        aid = sess["adapter"]
        mid = (sess.get("model") or "").strip()
        adapter = self.registry.get(aid)
        if adapter is not None and not mid:
            return sess
        overrides = (self.cfg.data.get("adapters") or {}).get("binary_overrides")
        detected = await asyncio.to_thread(self.registry.detect_all, overrides, False, True)
        info = next((d for d in detected if d["id"] == aid), None)
        model_ids = {str(m.get("id") or "") for m in ((info or {}).get("models") or [])}
        model_ids |= {split_model_effort(m)[0] for m in model_ids}  # an id without its effort still works
        if adapter is not None and (mid in model_ids or (info and info.get("available") and not model_ids)):
            return sess
        acfg = self.cfg.data.get("adapters") or {}
        enabled = list(acfg.get("enabled", [])) if acfg.get("configured") else []
        eligible, exhausted, unauth = rank_options(detected, {}, enabled or None, include_skipped=True)
        options = eligible + exhausted + unauth
        want = parse_model(aid, mid)
        same = [o for o in options if o["family"] == want["family"] and o["effort"] == want["effort"]]
        if not same:
            same = [o for o in options if o["family"] == want["family"]]
        pick = same[0] if same else (eligible[0] if eligible else (options[0] if options else None))
        if not pick:
            return sess
        updates = {"adapter": pick["adapter"], "model": pick["model"], "primary_json": ""}
        if pick["adapter"] != aid:
            updates["backend_session_id"] = ""
        sess = self.store.update_session(sess["id"], **updates) or sess
        old = f"{aid}/{mid}" if mid else aid
        await self.broadcast(sess["id"], {"type": "status", "text": f"Saved model {old} is no longer available; switched to {pick['label']} via {pick['adapter']}."})
        await self.broadcast(sess["id"], {"type": "session_updated", "session": sess})
        return sess

    async def _maybe_return_to_primary(self, sess: dict) -> dict:
        """A chat running on a quota stand-in goes back to its own agent once that has reset."""
        primary = json.loads(sess.get("primary_json") or "{}")
        if not primary.get("adapter"):
            return sess
        until = parse_iso_dt(primary.get("until"))
        if until and until > dt.datetime.now(dt.timezone.utc):
            return sess
        if self.quota_mgr and self.quota_mgr.active_cooldown(primary["adapter"], primary.get("model", "")):
            return sess
        if not self.registry.get(primary["adapter"]):
            return self.store.update_session(sess["id"], primary_json="") or sess
        sess = self.store.update_session(
            sess["id"], adapter=primary["adapter"], model=primary.get("model", ""), backend_session_id="", primary_json=""
        ) or sess
        await self.broadcast(sess["id"], {"type": "status", "text": f"Back on {HARNESS_NAMES.get(primary['adapter'], primary['adapter'])}: its quota has reset."})
        await self.broadcast(sess["id"], {"type": "session_updated", "session": sess})
        return sess

    async def start_turn(
        self,
        session_id: str,
        prompt: str,
        explicit_allow_push: bool = False,
        force: bool = False,
        voice: bool = False,
        message_meta: dict | None = None,
        resume_job: dict | None = None,
    ) -> dict:
        """`resume_job`: carry on the chat's unfinished run (RunRequest.resume_job); `prompt` is then only shown."""
        interrupted: dict | None = None
        cur = self.store.get_session(session_id)
        if cur and not (json.loads(cur.get("primary_json") or "{}").get("adapter")):
            await self.require_training_ok(cur)
        if force and self.is_running(session_id):
            old_buf = self.active_buffers.get(session_id)
            if isinstance(old_buf, dict):
                old_buf["interrupted"] = True
                interrupted = {
                    "text": (old_buf.get("text") or "").strip(),
                    "steps": list(old_buf.get("steps") or []),
                    "start_head": old_buf.get("start_head") or "",
                }
            old_task = self.active_tasks.get(session_id)
            await self.cancel_turn(session_id)
            if old_task and not old_task.done():
                try:
                    await asyncio.wait_for(asyncio.shield(old_task), timeout=5.0)
                except asyncio.TimeoutError:
                    old_task.cancel()
                    try:
                        await asyncio.wait_for(asyncio.shield(old_task), timeout=1.5)
                    except Exception:
                        pass
                except Exception:
                    pass
            await self.broadcast(session_id, {"type": "status", "text": "Interrupted previous turn — sending new message."})

        async with self._start_lock:
            sess = self.store.get_session(session_id)
            if not sess:
                raise HTTPException(status_code=404, detail="Session not found.")
            if self.is_running(session_id):
                raise HTTPException(status_code=409, detail="This session already has a turn running.")
            waits = resume_job is None and self.waits_for_user(session_id)
            if waits and not force:
                raise HTTPException(status_code=423, detail="This chat waits for your answer about a job. Answer it first, or stop the job.")

            ws = self.cfg.get_workspace(sess["workspace_id"])
            if not ws:
                raise HTTPException(status_code=400, detail="Session workspace is no longer configured.")

            if resume_job is None:  # an unfinished run can only go on where it is
                sess = await self._maybe_return_to_primary(sess)
                sess = await self._ensure_model_available(sess)
            adapter = self.registry.get(sess["adapter"])
            if not adapter:
                raise HTTPException(status_code=400, detail=f"Unknown adapter: {sess['adapter']}")

            disk_api.refuse_if_unhooked(adapter.id)
            await self.require_training_ok(sess)
            existing = self.store.list_messages(session_id, limit=2)
            if not existing and sess["title"] in ("New chat", ""):
                short = " ".join(prompt.strip().split())[:64]
                self.store.update_session(session_id, title=short or "Chat")

            user_msg = self.store.add_message(session_id, "user", prompt, meta=message_meta)
            # Any manual prompt supersedes a previously waiting auto-resume entry.
            if self.store.get_resume(session_id) and self.store.get_resume(session_id).get("status") == "waiting":
                self.store.cancel_resume(session_id)

            cancel_ev = asyncio.Event()
            self.cancel_events[session_id] = cancel_ev
            self.active_buffers[session_id] = {
                "text": "",
                # Work log: text written between tool calls is narration, not the answer.
                # "seg" is the text since the last tool; on the next tool it moves to "narration".
                "seg": "",
                "narration": [],
                "thinking": "",
                "tools": [],
                "steps": [],
                "agents": {},  # Claude subagents seen this turn: {agent id: state, label, call}
                "checklist": [],
                "usage": {},
                "status": "starting",
                "started_at": time.time(),
                "start_head": "",
                "prompt": prompt[:4000],  # the Command view shows what the turn was asked to do
            }

            # A scheduled prompt never approves a push: nobody is there to say it.
            allow_push = bool(explicit_allow_push or (resume_job is None and not (message_meta or {}).get("schedule")
                                                      and prompt_requests_push(prompt)))
            interrupt_note = ""
            if interrupted:
                interrupt_note = interrupted_turn_note(
                    interrupted["text"], interrupted["steps"], ws["path"], interrupted["start_head"]
                )
            theme_token = secrets.token_urlsafe(18)
            self.theme_tokens[session_id] = theme_token
            task = asyncio.create_task(
                self._run_turn(
                    sess, ws, adapter, prompt, allow_push, cancel_ev,
                    user_msg_id=user_msg["id"], voice=voice, theme_token=theme_token,
                    interrupt_note=interrupt_note, resume_job=resume_job, drop_jobs=waits,
                )
            )
            self.active_tasks[session_id] = task
            self.notify(session_id)

        # Broadcast outside the start lock so slow clients cannot block starting other sessions.
        await self.broadcast(session_id, {"type": "user_message", "message": user_msg})
        return user_msg

    async def _observe_claim(self, sid: str, sess: dict, ws: dict, buf: dict, path: str) -> None:
        full = path if os.path.isabs(path) else os.path.join(ws["path"], path)
        title = (self.store.get_session(sid) or sess).get("title", "")
        holder = self.claims.try_claim(sid, full, title)
        if not holder:
            return
        other = holder.get("session", "")
        note = (f"⚠ Parallel clash: this chat edited {path}, which the chat "
                f"\"{holder.get('title') or other[:8]}\" is also editing. Check that file before committing.")
        buf["narration"].append({"step": len(buf["steps"]), "text": note})
        self.notify(sid)
        await self.broadcast(sid, {"type": "status", "text": note})
        if other:
            await self.broadcast(other, {"type": "status", "text": f"⚠ Parallel clash: the chat \"{title or sid[:8]}\" also edited {path}."})

    @staticmethod
    def _estimate_turn(req: RunRequest, buf: dict) -> dict:
        read = sum(len(str(s.get("output") or "")) for s in buf["steps"])
        return estimate_usage(len(req.prompt or "") + read, len(buf["text"]))

    def _usage_baseline(self, sid: str, backend_sid: str) -> dict | None:
        """The CLI session's running token count after the last turn ({} for a new session)."""
        if not backend_sid:
            return {}
        last = next((m for m in reversed(self.store.list_messages(sid, limit=2000)) if m["role"] == "assistant"), None)
        return (((last or {}).get("meta") or {}).get("usage") or {}).get("session_usage")

    async def _start_queued(self, sid: str, item: dict) -> None:
        try:
            if disk_api.halted():
                raise HTTPException(status_code=423, detail="Disk halt. It goes out when you clear the halt.")
            await self.start_turn(sid, item["prompt"], explicit_allow_push=bool(item.get("allow_push")),
                                  force=False, voice=bool(item.get("voice")), message_meta=item.get("meta"))
        except HTTPException as exc:
            # Keep the message: it waits in the tray until the user sends it.
            self.queued_prompts[sid].insert(0, item)
            await self.broadcast(sid, {"type": "queue_updated", "session_id": sid, "queue": list(self.queued_prompts[sid])})
            await self.broadcast(sid, {"type": "status", "text": f"Queued message not sent: {exc.detail}"})

    def _safe_add_message(self, sid: str, role: str, content: str, meta: dict | None = None) -> dict | None:
        try:
            return self.store.add_message(sid, role, content, meta=meta)
        except sqlite3.IntegrityError:
            # Session was deleted mid-turn.
            return None

    async def _gate_reply(self, sid: str, message_id: int) -> None:
        """Check the KB after a write turn and attach the result to its saved reply."""
        try:
            result = await self.conc.run_kb_post_write_gate()
        except Exception as exc:
            result = {"ok": False, "exit_code": -1, "errors": [str(exc)[:300]], "summary": "the check could not run"}
        self.store.update_message_meta(sid, message_id, {"gate": result})
        await self.broadcast(sid, {"type": "gate_result", "message_id": message_id, "data": result})

    async def _run_turn(
        self,
        sess: dict,
        ws: dict,
        adapter,
        prompt: str,
        allow_push: bool,
        cancel_ev: asyncio.Event,
        user_msg_id: int | None = None,
        voice: bool = False,
        theme_token: str = "",
        interrupt_note: str = "",
        resume_job: dict | None = None,
        drop_jobs: bool = False,
    ):
        sid = sess["id"]
        mode = sess.get("mode", "edit")
        acquired_write = False
        wrote = mode != "plan"
        # Parallel chats (default): no whole-workspace lock; files are claimed as they're edited.
        # A chat with an explicit write scope still reserves that scope up front.
        parallel = wrote and bool((self.cfg.data.get("maintenance") or {}).get("parallel_writes", True))
        registered = False
        buf = self.active_buffers[sid]
        new_backend_sid = sess.get("backend_session_id", "")
        temp_before: set[str] | None = None

        try:
            temp_before = await asyncio.to_thread(disk_watchdog.temp_entries)
            if wrote and (not parallel or sess.get("write_scope", "").strip()):
                async def _on_wait(info):
                    buf["status"] = "queued"
                    self.store.update_session(sid, status="queued")
                    await self.broadcast(sid, {"type": "queued", "data": info})

                await self.conc.acquire_write(
                    sid, ws["id"], sess.get("write_scope", ""), on_wait=_on_wait, cancel_event=cancel_ev
                )
                acquired_write = True
            if parallel:
                self.claims.start(sid, sess.get("title", ""), ws["path"], adapter.id)
                registered = True
            if wrote:
                # Capture a lightweight non-invasive pre-turn filesystem checkpoint for Rewind.
                if user_msg_id is not None:
                    ckpt = await asyncio.to_thread(create_checkpoint, ws["path"])
                    if ckpt:
                        self.store.update_message_meta(sid, user_msg_id, {"checkpoint": ckpt})
                        await self.broadcast(sid, {"type": "checkpoint", "message_id": user_msg_id, "checkpoint": ckpt})

            buf["status"] = "running"
            buf["start_head"] = await asyncio.to_thread(git_head, ws["path"])
            self.store.update_session(sid, status="running")
            await self.broadcast(sid, {"type": "turn_start", "session_id": sid, "mode": mode})

            # If resuming after Rewind, Fork, Compact, or model switch (no backend_session_id),
            # carry prior conversation turns cleanly within a deterministic char budget (~24k):
            # recent turns verbatim + extractive summary of older turns.
            prompt_parts: list[str] = []
            if not new_backend_sid:
                prior = [m for m in self.store.list_messages(sid, limit=200, include_compacted=False) if m["id"] != user_msg_id]
                if prior:
                    ctx_block = build_continuity_context(prior)
                    if ctx_block:
                        prompt_parts.append(ctx_block)
            if interrupt_note:
                prompt_parts.append(interrupt_note + "\n\n")
            prompt_parts.append(prompt)
            effective_user_prompt = "".join(prompt_parts)

            overrides = (self.cfg.data.get("adapters") or {}).get("binary_overrides") or {}
            persona = self.cfg.data.get("persona") or {}
            pre_routed = pre_route_prompt(prompt, self.cfg.kb_root)
            pre_ctx = ""
            if pre_routed and pre_routed.get("context_block"):
                pre_ctx = str(pre_routed["context_block"])
                route_info = pre_routed.get("route") or {}
                route_lbl = f"Pre-routed KB {route_info.get('intent', 'tool')}"
                if route_info.get("query"):
                    route_lbl += f": {route_info['query']}"
                step_entry = {
                    "id": "kb-pre-router",
                    "name": "kb-tool",
                    "label": route_lbl,
                    "state": "done",
                    "detail": pre_ctx[:1200],
                }
                buf["steps"].append(step_entry)
                await self.broadcast(sid, {"type": "tool", "text": route_lbl, "data": step_entry})
            req = RunRequest(
                session_id=sid,
                prompt=effective_user_prompt,
                workspace_path=ws["path"],
                kb_root=str(self.cfg.kb_root),
                mode=mode,
                model=sess.get("model", ""),
                backend_session_id=new_backend_sid,
                write_scope=sess.get("write_scope", ""),
                allow_push=allow_push,
                binary_override=overrides.get(adapter.id),
                agent_name=str(persona.get("name") or "").strip(),
                agent_aliases=[str(a).strip() for a in (persona.get("aliases") or []) if str(a).strip()],
                voice_prompt=voice_prompt_for(self.cfg.data) if voice else "",
                parallel_dir=str(self.claims.root) if parallel else "",
                session_title=(self.store.get_session(sid) or sess).get("title", ""),
                theme_inbox_dir=str(self.theme_inbox),
                theme_token=theme_token,
                current_theme=(self.store.get_session(sid) or sess).get("theme", "core"),
                pre_routed_context=pre_ctx,
                cleanup_note=self.disk.take_note(sid) if self.disk else "",
                training_ok=bool(sess.get("training_ok")) and sess["training_ok"] == training_key(sess),
                usage_baseline=self._usage_baseline(sid, new_backend_sid),
            )

            req.agents_dir = str(Path(self.cfg.config_dir) / "agents")
            req.resume_job, req.drop_jobs, req.can_ask = resume_job, drop_jobs, True
            saw_rate_limit = False
            rate_limit_cd = None
            overload_tries = 0
            overload_text = ""
            try:
                retry_delays = tuple(float(x) for x in ((self.cfg.data.get("maintenance") or {}).get("overload_retry_delays") or OVERLOAD_RETRY_DELAYS))
            except (TypeError, ValueError):
                retry_delays = OVERLOAD_RETRY_DELAYS
            first_backend_sid = req.backend_session_id
            busy_name = f"{HARNESS_NAMES.get(adapter.id, adapter.id)} ({sess.get('model') or 'default'})"
            while True:
                saw_overload = False
                progress_mark = (len(buf["steps"]), len(buf["text"]))
                req.control = self.controls[sid] = LiveControl()
                async for ev in adapter.stream(req, cancel_ev):
                    if ev.type == "session_id" and ev.text:
                        new_backend_sid = ev.text
                        self.store.update_session(sid, backend_session_id=new_backend_sid)
                    elif ev.type == "delta":
                        buf["text"] += ev.text
                        buf["seg"] += ev.text
                        await self.broadcast(sid, ev.to_dict())
                    elif ev.type == "thinking":
                        buf["thinking"] += ev.text
                        await self.broadcast(sid, ev.to_dict())
                    elif ev.type == "tool":
                        step_data = dict(ev.data) if isinstance(ev.data, dict) else {}
                        step_id = step_data.get("id") or f"t-{len(buf['steps'])}"
                        step_entry = {
                            "id": step_id,
                            "name": step_data.get("name") or "tool",
                            "label": step_data.get("label") or ev.text,
                            "state": step_data.get("state") or "active",
                            "detail": step_data.get("detail") or "",
                            "duration": step_data.get("duration"),
                        }
                        for extra in ("command", "path", "output", "parent"):
                            if step_data.get(extra):
                                step_entry[extra] = step_data[extra]
                        # Adapters without an edit hook can't be stopped before an edit, so claim what
                        # they edit as it's seen and warn both chats on a clash. Claude Code (PreToolUse),
                        # Gemini CLI (BeforeTool) and OpenCode (plugin) claim through claims.py first.
                        if (parallel and adapter.id not in EDIT_HOOK_ADAPTERS and step_entry.get("path")
                                and step_entry["name"].lower() in EDIT_TOOL_NAMES):
                            await self._observe_claim(sid, sess, ws, buf, step_entry["path"])
                        # Update existing step in-place when it transitions active -> done/error.
                        existing_idx = next((i for i, s in enumerate(buf["steps"]) if s.get("id") == step_id), None)
                        if existing_idx is not None:
                            buf["steps"][existing_idx] = step_entry
                        else:
                            if buf["seg"].strip():
                                buf["narration"].append({"step": len(buf["steps"]), "text": buf["seg"].strip()[:6000]})
                                self.notify(sid)
                            buf["seg"] = ""
                            buf["steps"].append(step_entry)
                            buf["tools"].append(step_entry["label"])
                        await self.broadcast(sid, {"type": "tool", "text": step_entry["label"], "data": step_entry})
                        if not buf["usage"] or buf["usage"].get("estimated"):
                            # This agent hasn't reported tokens (some only do at the end): show an estimate.
                            buf["usage"] = self._estimate_turn(req, buf)
                            await self.broadcast(sid, {"type": "usage", "data": buf["usage"]})
                    elif ev.type in ("jobs", "parked"):
                        buf["jobs"] = ev.data.get("jobs") or []
                        buf["parked"] = ev.type == "parked"
                        await self.broadcast(sid, {"type": "jobs", "jobs": buf["jobs"]})
                    elif ev.type == "detached":
                        buf["detached"] = True
                    elif ev.type == "agent":
                        info = {"started": time.time(), **(buf["agents"].get(ev.data["id"]) or {}), **ev.data}
                        buf["agents"][ev.data["id"]] = info
                        await self.broadcast(sid, {"type": "agent", "data": info})
                    elif ev.type == "checklist":
                        steps_list = (ev.data or {}).get("steps") or []
                        buf["checklist"] = steps_list
                        await self.broadcast(sid, {"type": "checklist", "data": {"steps": steps_list}})
                    elif ev.type == "usage":
                        counted = normalize_usage(ev.data)
                        if counted:
                            buf["usage"] = counted
                            await self.broadcast(sid, {"type": "usage", "data": counted})
                    elif ev.type in ("error", "status"):
                        if ev.type == "error" and self.quota_mgr and classify_provider_error(ev.text) == "overloaded":
                            if not saw_overload and not overload_tries:
                                self.quota_mgr.log_limit_event(adapter.id, sess.get("model", ""), "overloaded", ev.text, None)
                            saw_overload = True
                            overload_text = ev.text
                            buf["status"] = "provider busy"
                            await self.broadcast(sid, {"type": "status", "text": f"{busy_name} is busy (provider overloaded)."})
                            continue
                        if ev.type == "error" and saw_overload and re.fullmatch(r"\S+ exited with status -?\d+", (ev.text or "").strip()):
                            continue  # the CLI's exit after the overload error: same failure, not progress
                        if ev.type == "status" and ev.text:
                            buf["status"] = ev.text
                        if ev.type == "error":
                            buf["text"] += f"\n\n**Error:** {ev.text}"
                            buf["seg"] += f"\n\n**Error:** {ev.text}"
                            if self.quota_mgr and looks_like_rate_limit(ev.text):
                                saw_rate_limit = True
                                cd = self.quota_mgr.record_rate_limit(adapter.id, sess.get("model", ""), ev.text)
                                if self.quota_mgr.learn_key_tier(adapter.id, ev.text):
                                    await self.broadcast(sid, {"type": "status", "text": "This API key is on the free tier; it won't be picked automatically again."})
                                rate_limit_cd = cd
                                await self.broadcast(sid, {"type": "quota_limited", "data": cd})
                        await self.broadcast(sid, ev.to_dict())
                # Provider overload (503/529, "high demand"): retry this turn with backoff before
                # giving up; the raw error blocks were replaced by a status line above.
                if not saw_overload or saw_rate_limit or cancel_ev.is_set():
                    break
                if overload_tries >= len(retry_delays):
                    break
                delay = retry_delays[overload_tries]
                overload_tries += 1
                await self.broadcast(sid, {"type": "provider_busy", "data": {
                    "adapter": adapter.id, "model": sess.get("model", ""), "retry_in": delay,
                    "try": overload_tries, "of": len(retry_delays), "text": overload_text[:300]}})
                buf["status"] = f"provider busy: retrying in {delay:g}s ({overload_tries}/{len(retry_delays)})"
                await self.broadcast(sid, {"type": "status", "text": f"{busy_name} is busy (provider overloaded): retrying in {delay:g}s, try {overload_tries} of {len(retry_delays)}."})
                try:
                    await asyncio.wait_for(cancel_ev.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass
                if cancel_ev.is_set():
                    break
                if ((len(buf["steps"]), len(buf["text"])) != progress_mark or resume_job is not None) and new_backend_sid:
                    # It got partway: continue in the same backend session instead of starting over.
                    req = dataclasses.replace(req, backend_session_id=new_backend_sid, resume_job=None, drop_jobs=False, prompt=(
                        "[KB-HARNESS] The provider was overloaded and cut off your last reply. "
                        "Continue exactly where you left off; don't redo finished steps."))
                else:
                    # Nothing happened yet: send the same request again from the same starting point.
                    if new_backend_sid != first_backend_sid:
                        new_backend_sid = first_backend_sid
                        self.store.update_session(sid, backend_session_id=first_backend_sid or "")
                    req = dataclasses.replace(req, backend_session_id=first_backend_sid)

            if saw_overload and not saw_rate_limit and not cancel_ev.is_set() and self.quota_mgr:
                # Still busy after the retries: a short cooldown (doubling on repeats) and the
                # normal auto-resume; a stand-in only takes over once the wait grows long.
                rate_limit_cd = self.quota_mgr.record_rate_limit(adapter.id, sess.get("model", ""), overload_text, kind="overloaded", log=False)
                saw_rate_limit = True
                note = (f"\n\n**Provider busy:** {busy_name} answered \"overloaded\" {overload_tries + 1} times. "
                        "That's the provider being busy for everyone, not your quota.")
                buf["text"] += note
                buf["seg"] += note
                await self.broadcast(sid, {"type": "provider_busy", "data": {"adapter": adapter.id, "model": sess.get("model", ""), "cooldown": rate_limit_cd, "text": overload_text[:300]}})

            if (not buf["usage"] or buf["usage"].get("estimated")) and (buf["text"].strip() or buf["steps"]) and not saw_rate_limit:
                buf["usage"] = self._estimate_turn(req, buf)
            # A stopped turn still spent its tokens, so it counts when the agent reported any.
            if self.quota_mgr and (not cancel_ev.is_set() or (buf["usage"] and not buf["usage"].get("estimated"))) \
                    and (buf["text"].strip() or buf["steps"]) \
                    and (rate_limit_cd or {}).get("kind") != "overloaded":
                try:
                    self.quota_mgr.record_usage(
                        adapter.id,
                        sess.get("model", ""),
                        buf.get("usage"),
                        prompt_chars=len(req.prompt or ""),
                        reply_chars=len(buf.get("text") or ""),
                    )
                except Exception:
                    pass
            if self.quota_mgr and not saw_rate_limit and not cancel_ev.is_set() and buf["text"].strip():
                self.quota_mgr.record_success(adapter.id, sess.get("model", ""))
                # Cleanly clear any active resume entry once a resumed turn completes without rate limiting.
                self.store.cancel_resume(sid)

            scheduled_resume = None
            maint_cfg = self.cfg.data.get("maintenance") or {}
            if saw_rate_limit and not cancel_ev.is_set() and maint_cfg.get("auto_resume_on_quota_refresh", True):
                max_att = max(1, min(10, int(maint_cfg.get("auto_resume_max_attempts", 4))))
                existing_r = self.store.get_resume(sid)
                cur_att = int(existing_r["attempts"]) if existing_r else 0
                if cur_att >= max_att:
                    self.store.mark_resume_status(sid, "exhausted")
                    buf["text"] += f"\n\n*Auto-resume paused after {max_att} attempts (retry cap reached).*"
                    buf["seg"] += f"\n\n*Auto-resume paused after {max_att} attempts (retry cap reached).*"
                else:
                    busy = (rate_limit_cd or {}).get("kind") == "overloaded"
                    resume_dt, how = await self._resume_time(adapter.id, sess.get("model", ""), rate_limit_cd, cur_att)
                    # Add a 30s buffer so the provider's quota clock has definitely reset.
                    resume_at = (resume_dt + dt.timedelta(seconds=30)).astimezone(dt.timezone.utc).isoformat()
                    eta_str = f"{format_reset_when(resume_at)}, {format_reset_eta(resume_at)}"
                    cont_prompt = (
                        ("Your previous turn stopped because the model provider was overloaded. " if busy else
                         "Your previous turn stopped due to a model quota limit. ")
                        + 
                        "Inspect current workspace state, pick up right where you left off without redoing completed work, "
                        "and finish the task cleanly."
                    )
                    own_work = turn_resume_context(buf["steps"], ws["path"], buf.get("start_head", ""))
                    if own_work:
                        cont_prompt += "\n\n" + own_work
                    stand_in = None
                    wait_min = (resume_dt - dt.datetime.now(dt.timezone.utc)).total_seconds() / 60
                    if maint_cfg.get("quota_fallback", "auto") == "auto" and wait_min > float(maint_cfg.get("quota_fallback_min_wait_min", 20)):
                        stand_in = await self._pick_stand_in(sess, ws, adapter.id, buf)
                    if stand_in:
                        opt, kind = stand_in
                        primary = json.loads(sess.get("primary_json") or "{}") or {"adapter": adapter.id, "model": sess.get("model", "")}
                        primary["until"] = resume_at if primary.get("adapter") == adapter.id else primary.get("until", resume_at)
                        self.store.update_session(sid, adapter=opt["adapter"], model=opt["model"], backend_session_id="", primary_json=json.dumps(primary))
                        from_name = f"{HARNESS_NAMES.get(adapter.id, adapter.id)} ({sess.get('model') or 'default'})"
                        to_name = f"{opt['harness']} ({opt['family_label']})"
                        steps_done = [s.get("label", "") for s in buf["steps"] if not s.get("parent")][-25:]
                        cont_prompt = (
                            f"[KB-HARNESS HANDOFF] This job was running on {from_name}, which "
                            f"{'is overloaded (provider busy)' if busy else 'ran out of quota'} "
                            f"(back {format_reset_when(resume_at)}). You are continuing it as a stand-in. The conversation so far "
                            "is above. Steps the previous agent completed in its last turn:\n"
                            + ("\n".join(f"- {x}" for x in steps_done) or "- (none recorded)")
                            + "\n\nFirst inspect the workspace (git status and git diff) to see what is already done. "
                            "Then pick up where it left off without redoing completed work, and finish the task cleanly. "
                            "If a step needs more capability or care than you can give, stop and say so instead of guessing."
                            + ("\n\n" + own_work if own_work else "")
                        )
                        scheduled_resume = self.store.schedule_resume(
                            sid=sid, adapter=opt["adapter"], model=opt["model"],
                            resume_at=dt.datetime.now(dt.timezone.utc).isoformat(),
                            resume_prompt=cont_prompt,
                            reason=f"Continuing on {to_name} while {from_name} is {'busy' if busy else 'out of quota'} ({kind} task)",
                            max_attempts=max_att,
                        )
                        note = (f"\n\n**⇄ Continuing on {to_name}** while {from_name} is {'busy' if busy else 'out of quota'} "
                                f"(back {eta_str}). Chosen for a {kind} task; it returns to {HARNESS_NAMES.get(primary['adapter'], primary['adapter'])} once that resets.")
                        buf["text"] += note
                        buf["seg"] += note
                        await self.broadcast(sid, {"type": "auto_resume_scheduled", "data": scheduled_resume})
                        await self.broadcast(sid, {"type": "session_updated", "session": self.store.get_session(sid)})
                    else:
                        scheduled_resume = self.store.schedule_resume(
                            sid=sid,
                            adapter=adapter.id,
                            model=sess.get("model", ""),
                            resume_at=resume_at,
                            resume_prompt=cont_prompt,
                            reason=f"Provider busy ({how})" if busy else f"Quota limit reached ({how})",
                            max_attempts=max_att,
                        )
                        note = f"\n\n**⏱ Auto-resume scheduled** for {eta_str} ({how}). It will continue on its own then."
                        buf["text"] += note
                        buf["seg"] += note
                        await self.broadcast(sid, {"type": "auto_resume_scheduled", "data": scheduled_resume})

            gate_due = False
            if (
                wrote
                and ws.get("is_kb")
                and (self.cfg.data.get("maintenance") or {}).get("auto_gate_after_kb_write", True)
                and not cancel_ev.is_set()
                and not disk_api.halted()
            ):
                gate_due = True  # runs once the reply is saved: it takes seconds, the answer shouldn't wait

            # The answer is what came after the last tool; earlier text is the work log.
            # If the model ended on a tool call, its last narration is the answer.
            narration = list(buf["narration"])
            answer = buf["seg"].strip()
            if not answer and narration:
                answer = narration.pop()["text"]
            final_text = answer or buf["text"].strip() or "(No text output returned.)"
            if buf.get("parked"):
                final_text = (answer + "\n\n" if answer else "") + f"**Waiting for your answer:** {pi_jobs.titles(buf['jobs'])}"
            elapsed = round(max(0.0, time.time() - float(buf.get("started_at", time.time()))), 1)
            meta = {
                "tools": buf["tools"],
                "steps": buf["steps"][-120:],
                "checklist": buf["checklist"],
                "usage": buf["usage"],
                "duration_seconds": elapsed,
                "mode": mode,
                "adapter": adapter.id,
                "model": sess.get("model", ""),
            }
            if adapter.id == "claude" and new_backend_sid:
                meta["backend_sid"] = new_backend_sid
            if cancel_ev.is_set():
                partial = "" if final_text == "(No text output returned.)" else final_text
                tag = ("*(Interrupted by a new message.)*" if buf.get("interrupted")
                       else "*(The harness restarted. This job goes on by itself.)*" if buf.get("detached") else "*(Turn cancelled.)*")
                final_text = (partial + "\n\n" if partial else "") + tag
                meta["cancelled"] = True
                if buf.get("interrupted"):
                    meta["interrupted"] = True
            if not cancel_ev.is_set():
                eff_hints = detect_turn_efficiencies(buf["steps"])
                if eff_hints:
                    meta["efficiency_suggestions"] = eff_hints
                    top = eff_hints[0]
                    await self.broadcast(sid, {
                        "type": "status",
                        "text": f"Efficiency suggestion: {top['title']} — {top['evidence']} (say yay or run `kb-tool review propose`)",
                    })
            if buf["thinking"]:
                meta["thinking"] = buf["thinking"][:8000]
            if narration:
                meta["narration"] = narration[-60:]

            saved = self._safe_add_message(sid, "assistant", final_text, meta=meta)
            if saved is not None:
                await self.broadcast(sid, {"type": "assistant_message", "message": saved})
                if gate_due:
                    gate = asyncio.create_task(self._gate_reply(sid, saved["id"]))
                    self._gate_tasks.add(gate)  # keep a reference: the loop only holds a weak one
                    gate.add_done_callback(self._gate_tasks.discard)
                # Phase 4: soft auto-compact past 40 messages or 60k chars (originals kept in DB).
                # Not while a job is unfinished: a compacted chat starts a new backend session, without it.
                if (self.cfg.data.get("maintenance") or {}).get("auto_compact", True) and not cancel_ev.is_set() and not buf.get("parked"):
                    try:
                        active_msgs = self.store.list_messages(sid, limit=500, include_compacted=False)
                        if should_auto_compact(active_msgs):
                            cres = soft_compact_session(self.store, sid)
                            if cres.get("compacted", 0) > 0:
                                await self.broadcast(sid, {
                                    "type": "status",
                                    "text": cres["message"],
                                })
                    except Exception:
                        pass
        except asyncio.CancelledError:
            partial = (buf.get("text") or "").strip()
            tag = "*(Interrupted by a new message.)*" if buf.get("interrupted") else "*(Turn cancelled.)*"
            saved = self._safe_add_message(sid, "assistant", (partial + "\n\n" if partial else "") + tag,
                                           meta={"cancelled": True, "usage": buf.get("usage") or {}, "adapter": adapter.id, "model": sess.get("model", "")})
            if saved is not None:
                await self.broadcast(sid, {"type": "assistant_message", "message": saved})
        except Exception as exc:
            err_msg = self._safe_add_message(sid, "assistant", f"**Harness error:** {exc}", meta={"error": True})
            if err_msg is not None:
                await self.broadcast(sid, {"type": "assistant_message", "message": err_msg})
        finally:
            if acquired_write:
                await self.conc.release_write(sid)
            if registered:
                self.claims.end(sid)
            pending_r = self.store.get_resume(sid)
            final_status = "paused_quota" if (pending_r and pending_r.get("status") == "waiting") else "idle"
            self.active_buffers.pop(sid, None)
            self.cancel_events.pop(sid, None)
            self.controls.pop(sid, None)
            self.active_tasks.pop(sid, None)
            jobs = self.jobs(sid)
            if final_status == "idle" and pi_jobs.only_waiting(jobs):
                final_status = "waiting_approval"
            self.store.update_session(sid, status=final_status)
            if jobs or buf.get("jobs"):
                await self.broadcast(sid, {"type": "jobs", "jobs": jobs})
            self.theme_tokens.pop(sid, None)
            self.notify(sid)
            await self.broadcast(sid, {"type": "turn_end", "session_id": sid})
            if self.disk and temp_before is not None:
                asyncio.create_task(self.disk.check_leftovers(sid, temp_before))
            # An agent scheduled a restart for after all turns complete (efficiency ledger: "restart after the current turn").
            sentinel = self.cfg.config_dir / "restart_after_turn"
            if sentinel.is_file():
                try:
                    sentinel.unlink()
                except OSError:
                    pass
                if self.restart:
                    self.restart()
            # Drain next queued prompt automatically if the turn ended normally (not force-interrupted or quota-paused).
            if final_status == "idle" and not (isinstance(buf, dict) and buf.get("interrupted")) and self.queued_prompts.get(sid):
                nxt = self.queued_prompts[sid].pop(0)
                await self.broadcast(sid, {
                    "type": "queue_updated",
                    "session_id": sid,
                    "queue": list(self.queued_prompts[sid]),
                })
                asyncio.create_task(self._start_queued(sid, nxt))


# --------------------------------------------------------------- FastAPI app factory

def create_app(config_dir: Path = DEFAULT_CONFIG_DIR, kb_root: Path = KB_ROOT) -> FastAPI:
    cfg = HarnessConfig(config_dir=config_dir, kb_root=kb_root)
    os.environ["KB_HARNESS_CONFIG_DIR"] = str(cfg.config_dir)  # the agents' hooks share this disk halt
    load_provider_keys(cfg.config_dir)
    store = SessionStore(cfg.db_path)
    store.reset_stale_statuses()
    registry = AdapterRegistry()
    conc = ConcurrencyManager(cfg.kb_root)
    quota_mgr = QuotaManager(cfg.config_dir)
    quota_mgr.billing_prefs = dict((cfg.data.get("adapters") or {}).get("billing") or {})
    hub = SessionHub(cfg, store, registry, conc, quota_mgr=quota_mgr)
    schedules = Scheduler(cfg, store, hub, disk_api.halted)
    pending_totp: dict[str, str] = {}
    pending_setup_totp: dict[str, str] = {"secret": ""}

    async def _chat_import_loop():
        """Every chat ends up in harness.db: bring in the ones held outside the harness (Claude Code,
        OpenCode and the rest in a terminal, and any voice exchange a failed sync left behind).
        `maintenance.import_chats` turns it on or off (chat_import.runs_by_itself)."""
        from .chat_import import import_all_sessions, runs_by_itself
        await asyncio.sleep(120)
        while True:
            try:
                if runs_by_itself(cfg.config_dir, cfg.data.get("maintenance") or {}) and not disk_api.halted():
                    # Only what changed since the last pass, so a chat deleted here for good stays deleted.
                    since, started = float(cfg.data["maintenance"].get("last_chat_import") or 0), time.time()
                    await asyncio.to_thread(
                        lambda: import_all_sessions(store, since=since, skip_ids=store.harness_run_ids(), skip_scratch=True))
                    cfg.data["maintenance"]["last_chat_import"] = round(started - 60)
                    cfg.save()
            except Exception:
                logging.getLogger("kb_harness").exception("chat import failed; trying again later")
            await asyncio.sleep(15 * 60)

    async def _auto_resume_loop():
        """Background watcher (zero LLM tokens): checks SQLite resume_queue every 30s
        and automatically resumes quota-paused sessions once their reset window passes."""
        while True:
            try:
                if (cfg.data.get("maintenance") or {}).get("auto_resume_on_quota_refresh", True) and not disk_api.halted():
                    due = store.due_resumes()
                    for item in due:
                        sid = item["session_id"]
                        if hub.is_running(sid):
                            continue
                        if int(item["attempts"]) >= int(item["max_attempts"]):
                            store.mark_resume_status(sid, "exhausted")
                            store.update_session(sid, status="idle")
                            continue
                        # Verify cooldown has cleared in QuotaManager too.
                        if quota_mgr.active_cooldown(item["adapter"], item["model"]):
                            continue
                        # The time was a guess: ask the adapter's usage report before spending an attempt.
                        if "unknown" in (item.get("reason") or ""):
                            try:
                                ov = ((cfg.data.get("adapters") or {}).get("binary_overrides") or {}).get(item["adapter"])
                                live = parse_iso_dt(await asyncio.to_thread(quota_mgr.live_reset, registry, item["adapter"], item["model"], ov))
                            except Exception:
                                live = None
                            if live and live > dt.datetime.now(dt.timezone.utc):
                                store.schedule_resume(
                                    sid=sid, adapter=item["adapter"], model=item["model"],
                                    resume_at=(live + dt.timedelta(seconds=30)).isoformat(),
                                    resume_prompt=item["resume_prompt"],
                                    reason="Quota limit reached (reset time from its usage report)",
                                    max_attempts=int(item["max_attempts"]),
                                )
                                continue
                        store.mark_resume_status(sid, "resuming", increment_attempt=True)
                        try:
                            await hub.start_turn(sid, item["resume_prompt"], explicit_allow_push=False)
                            await hub.broadcast(sid, {"type": "status", "text": "Auto-resumed after quota refresh!"})
                        except HTTPException as exc:
                            if exc.status_code == 428:
                                store.cancel_resume(sid)  # needs the user's approval; don't keep retrying
                                store.update_session(sid, status="idle")
                            else:
                                store.mark_resume_status(sid, "waiting")
                        except Exception:
                            # If busy/transient error, put back in waiting for next tick.
                            store.mark_resume_status(sid, "waiting")
            except Exception:
                pass
            await asyncio.sleep(30)

    async def _limit_recovery_loop():
        """Zero LLM decisions: while a model that supports ping() (OpenCode) is limited or busy,
        send it one tiny request on a backoff (busy: 2 min, limited: 5 min; doubling to 60) and
        clear its cooldown the moment it answers, which logs how long the outage lasted. A failed
        ping keeps the cooldown running past the next ping, so auto-resume doesn't spend an
        attempt on a model that's still limited."""
        next_at: dict[str, tuple[float, float]] = {}  # key -> (due monotonic, current interval s)
        while True:
            try:
                if (cfg.data.get("maintenance") or {}).get("limit_recovery_poll", True):
                    live_keys = set()
                    for cd in quota_mgr.active_cooldowns():
                        aid, model = cd.get("adapter", ""), cd.get("model", "")
                        adapter = registry.get(aid)
                        if not adapter or not hasattr(adapter, "ping") or model in ("", "*"):
                            continue
                        key = f"{aid}:{model}"
                        live_keys.add(key)
                        first = 120.0 if cd.get("kind") == "overloaded" else 300.0
                        due, interval = next_at.setdefault(key, (time.monotonic() + first, first))
                        if time.monotonic() < due:
                            continue
                        ov = ((cfg.data.get("adapters") or {}).get("binary_overrides") or {}).get(aid)
                        ok, err = await asyncio.to_thread(adapter.ping, model, ov)
                        if ok:
                            quota_mgr.record_success(aid, model, via="poll")
                            next_at.pop(key, None)
                            continue
                        interval = min(3600.0, interval * 2)
                        next_at[key] = (time.monotonic() + interval, interval)
                        kind = classify_provider_error(err) or cd.get("kind", "rate_limit")
                        until = parse_iso_dt(cd.get("reset_time"))
                        want = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=interval + 60)
                        if not until or until < want:
                            quota_mgr.record_rate_limit(aid, model, err or cd.get("reason", ""), want.isoformat(), kind=kind, log=False)
                    for key in list(next_at):
                        if key not in live_keys:
                            next_at.pop(key, None)
            except Exception:
                pass
            await asyncio.sleep(60)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        bg_schedules = asyncio.create_task(schedules.loop())
        bg_resume = asyncio.create_task(_auto_resume_loop())
        bg_import = asyncio.create_task(_chat_import_loop())
        bg_recover = asyncio.create_task(_limit_recovery_loop())
        bg_theme = asyncio.create_task(hub.theme_inbox_loop())
        bg_disk = asyncio.create_task(disk.loop())
        bg_agents = asyncio.create_task(agent_talk.rpc_loop())
        bg_jobs = asyncio.create_task(hub.resume_left_jobs())
        asyncio.create_task(_warm_caches())
        asyncio.create_task(live.autostart())  # KB Assistant Live worker, if turned on
        asyncio.create_task(wiki_srv.autostart())  # KB wiki server job, if turned on
        try:
            yield
        finally:
            await colab_mgr.shutdown()
            await wiki_srv.shutdown()
            await live.shutdown()
            bg_schedules.cancel()  # stops a command that is running
            await asyncio.gather(bg_schedules, return_exceptions=True)
            bg_resume.cancel()
            bg_import.cancel()
            bg_recover.cancel()
            bg_theme.cancel()
            bg_disk.cancel()
            bg_agents.cancel()
            bg_jobs.cancel()
            await hub.shutdown_all()

    app = FastAPI(title="KB Harness", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.cfg = cfg
    app.state.store = store
    app.state.registry = registry
    app.state.conc = conc
    app.state.quota_mgr = quota_mgr
    app.state.hub = hub
    app.state.schedules = schedules
    app.state.restart_requested = False
    app.state.restart_task = None
    app.state.restart_waiting = False
    app.state.uvicorn_server = None
    app.state.started_at = time.time()

    def _active_turn_count() -> int:
        """Turns a restart has to wait for: not one that only follows a sleeping job, which goes on after it."""
        return sum(1 for sid, t in hub.active_tasks.items()
                   if not t.done() and not pi_jobs.can_be_left((hub.active_buffers.get(sid) or {}).get("jobs") or []))

    def _schedule_restart(delay: float = 0.4, wait_for_turns: bool = True) -> dict:
        if app.state.restart_requested:
            # Allow an explicit immediate restart (e.g. user clicked Restart in the UI)
            # to override an earlier wait_for_turns=True request, without duplicating tasks.
            if not wait_for_turns and app.state.restart_waiting:
                prev = app.state.restart_task
                if prev is not None and not prev.done():
                    prev.cancel()
                app.state.restart_requested = False
                app.state.restart_waiting = False
            else:
                active = _active_turn_count()
                return {
                    "ok": True,
                    "status": "waiting_for_turns" if (app.state.restart_waiting and active) else "restarting",
                    "active_turns": active,
                    "pid": os.getpid(),
                }
        app.state.restart_requested = True
        app.state.restart_waiting = bool(wait_for_turns)

        async def _do_restart():
            await asyncio.sleep(max(0.15, min(15.0, float(delay))))
            if wait_for_turns:
                # Never force-kill active turns when wait_for_turns=True: wait until every
                # in-flight turn finishes (or an explicit wait_for_turns=False overrides us).
                while _active_turn_count() > 0:
                    await asyncio.sleep(0.25)
            app.state.restart_waiting = False
            srv = app.state.uvicorn_server
            if srv is not None:
                srv.should_exit = True
            else:
                os.kill(os.getpid(), signal.SIGTERM)

        app.state.restart_task = asyncio.create_task(_do_restart())
        active = _active_turn_count()
        return {
            "ok": True,
            "status": "waiting_for_turns" if (wait_for_turns and active) else "restarting",
            "active_turns": active,
            "pid": os.getpid(),
        }

    hub.restart = _schedule_restart

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    fonts_dir = HARNESS_FONTS_DIR if HARNESS_FONTS_DIR.is_dir() else SITE_FONTS_DIR
    if fonts_dir.is_dir():
        app.mount("/fonts", StaticFiles(directory=str(fonts_dir)), name="fonts")

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            # wasm-unsafe-eval: lets the on-device wake word compile its WebAssembly (no JS eval).
            "script-src 'self' 'wasm-unsafe-eval'; "
            # blob:/data: media: the KB Assistant voice plays TTS audio from a blob URL.
            "media-src 'self' blob: data:; "
            "style-src 'self' 'unsafe-inline'; "
            "font-src 'self'; "
            "img-src 'self' data:; "
            # KB Assistant Live: livekit-client also fetches the LiveKit project's https region list.
            f"connect-src 'self' ws: wss:{live.connect_src()}; "
            "base-uri 'none'; "
            "form-action 'self'; "
            "object-src 'none';"
        )
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-cache"
        return resp

    ICON_VER = "20261221c"

    def _serve_icon(filename: str) -> Response:
        icon = STATIC_DIR / "icons" / filename
        if icon.is_file():
            return Response(
                icon.read_bytes(),
                media_type="image/png",
                headers={"Cache-Control": "public, max-age=86400"},
            )
        return Response(status_code=204)

    @app.api_route("/favicon.ico", methods=["GET", "HEAD"], include_in_schema=False)
    async def favicon():
        return _serve_icon("favicon-32.png")

    @app.api_route("/apple-touch-icon.png", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/apple-touch-icon-precomposed.png", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/apple-touch-icon-180x180.png", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/apple-touch-icon-180x180-precomposed.png", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/apple-touch-icon-240x240.png", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/apple-touch-icon-240x240-precomposed.png", methods=["GET", "HEAD"], include_in_schema=False)
    async def apple_touch_icon():
        return _serve_icon("icon-180.png")

    # Add to Home Screen (iOS reads apple-touch-icon + root /apple-touch-icon*.png + meta tags;
    # Android/Chrome reads the manifest). Icons come from make_icons.py. HOME_SCREEN_NAME is the label.
    HOME_SCREEN_NAME = "KB//"

    @app.api_route("/manifest.webmanifest", methods=["GET", "HEAD"], include_in_schema=False)
    async def web_manifest():
        v = ICON_VER
        return JSONResponse({
            "name": "KB// Harness",
            "short_name": HOME_SCREEN_NAME,
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#060911",
            "theme_color": "#060911",
            "icons": [
                {"src": f"/static/icons/icon-180.png?v={v}", "sizes": "180x180", "type": "image/png", "purpose": "any"},
                {"src": f"/static/icons/icon-192.png?v={v}", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                {"src": f"/static/icons/icon-512.png?v={v}", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                {"src": f"/static/icons/icon-maskable-512.png?v={v}", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            ],
        }, media_type="application/manifest+json")

    plugin_registry = PluginRegistry()
    plugin_registry.add(HarnessPlugin(
        id="ui_extras",
        label="UI Enhancements",
        description="Native UI styles, cyber theme polish, chat search/rename, routing combos/costs, and settings controls.",
        optional=False,
        enabled=True,
        css_assets=["/static/native_ui.css?v=20261221n", "/static/cyber_fx.css?v=20261222a", "/static/agents.css?v=20261224a"],
        js_assets=[
            "/static/chat_search.js?v=20261221a",
            "/static/chat_rename.js?v=20261221a",
            "/static/combos_costs.js?v=20261223b",
            "/static/settings_ui.js?v=20261221b",
            "/static/file_manage.js?v=20261221a",
            "/static/disk_watch.js?v=20261223b",
            "/static/agents.js?v=20261224b",
        ],
    ))
    plugin_registry.add(HarnessPlugin(
        id="wiki_server",
        label="Static Wiki Server",
        description="Optional local/LAN static wiki builder and preview server (core/site).",
        optional=True,
        enabled=True,
        js_assets=["/static/wiki_job.js?v=20261221a"],
    ))
    plugin_registry.add(HarnessPlugin(
        id="colab_gpu",
        label="Colab GPU / Local LLM",
        description="Optional multi-model Colab GPU and local OpenAI-compatible LLM tunnel manager.",
        optional=True,
        enabled=True,
        requires_setup=True,
        js_assets=["/static/colab_job.js?v=20261221a"],
    ))
    plugin_registry.add(HarnessPlugin(
        id="voice_livekit",
        label="Voice & LiveKit",
        description="Optional local/cloud voice assistant, wake word, and LiveKit room bridge.",
        optional=True,
        enabled=True,
        requires_setup=True,
    ))
    if oidc_provider:
        oidc_provider.register(app, cfg)
    app.state.plugins = plugin_registry

    @app.get("/")
    async def index():
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        if "apple-touch-icon" not in html and "</head>" in html:
            v = ICON_VER
            html = html.replace("</head>", (
                f'  <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v={v}" />\n'
                f'  <link rel="apple-touch-icon-precomposed" sizes="180x180" href="/apple-touch-icon-precomposed.png?v={v}" />\n'
                f'  <link rel="icon" type="image/png" sizes="192x192" href="/static/icons/icon-192.png?v={v}" />\n'
                f'  <link rel="icon" type="image/png" sizes="32x32" href="/favicon.ico?v={v}" />\n'
                f'  <link rel="manifest" href="/manifest.webmanifest?v={v}" />\n'
                f'  <meta name="apple-mobile-web-app-title" content="{HOME_SCREEN_NAME}" />\n'
                '  <meta name="mobile-web-app-capable" content="yes" />\n'
                "</head>"), 1)
        html = plugin_registry.inject_html_assets(html)
        return HTMLResponse(html)

    @app.get("/api/plugins")
    async def list_plugins(request: Request):
        require_auth(request, cfg.data["auth"])
        return {"plugins": plugin_registry.summary()}

    @app.get("/api/identity")
    async def api_get_identity(request: Request):
        require_auth(request, cfg.data["auth"])
        return get_identity(Path(cfg.data.get("kb_root") or KB_ROOT))

    @app.put("/api/identity")
    async def api_put_identity(request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        body = await request.json()
        try:
            return save_identity(
                Path(cfg.data.get("kb_root") or KB_ROOT),
                name=str(body.get("name") or ""),
                alias=str(body.get("alias") or ""),
                title=str(body.get("title") or ""),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # --- Auth & first-run setup ---

    voice_api.register(app, cfg, require_auth)
    ops_api.register(app, hub, store, cfg, require_auth)
    agent_talk = agent_chats.register(app, hub, store, cfg, require_auth)
    app.state.agent_talk = agent_talk
    live = live_api.register(app, cfg, hub, store, require_auth, agent_talk)
    disk = disk_api.register(app, hub, cfg, require_auth)
    wiki_srv = wiki_server.register(app, cfg, require_auth)
    colab_mgr = colab_gpu.register(app, cfg, require_auth)
    app.state.colab_mgr = colab_mgr

    @app.get("/api/auth/status")
    async def auth_status(request: Request):
        auth_cfg = cfg.data["auth"]
        initialized = bool(auth_cfg.get("initialized"))
        payload = session_of(request, auth_cfg)
        can_setup = (not initialized) and is_direct_localhost_request(request)
        return {
            "initialized": initialized,
            "can_setup_here": can_setup,
            "authenticated": bool(payload),
            "csrf_token": payload.get("csrf") if payload else None,
            "totp_required": bool(auth_cfg.get("totp_enabled")),
        }

    @app.get("/api/setup/adapters")
    async def setup_adapters(request: Request):
        if cfg.data["auth"].get("initialized"):
            raise HTTPException(status_code=409, detail="Already initialized.")
        if not is_direct_localhost_request(request):
            raise HTTPException(status_code=403, detail="Setup wizard is restricted to direct localhost.")
        detected = await asyncio.to_thread(
            registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"), True
        )
        return {"adapters": detected}

    @app.post("/api/setup/adapters/install")
    async def setup_install_adapter(body: AdapterInstallRequest, request: Request):
        if cfg.data["auth"].get("initialized"):
            raise HTTPException(status_code=409, detail="Already initialized.")
        if not is_direct_localhost_request(request):
            raise HTTPException(status_code=403, detail="Setup wizard is restricted to direct localhost.")
        aid = (body.adapter_id or "").strip().lower()
        if not registry.get(aid):
            raise HTTPException(status_code=400, detail=f"Unknown adapter: {aid}")
        res = await asyncio.to_thread(install_adapter, aid)
        detected = await asyncio.to_thread(
            registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"), True
        )
        found = next((d for d in detected if d["id"] == aid), None)
        return {**res, "available": bool(found and found.get("available")), "adapters": detected}

    @app.post("/api/setup/adapters/auth")
    async def setup_adapter_auth(body: AdapterAuthRequest, request: Request):
        if cfg.data["auth"].get("initialized"):
            raise HTTPException(status_code=409, detail="Already initialized.")
        if not is_direct_localhost_request(request):
            raise HTTPException(status_code=403, detail="Setup wizard is restricted to direct localhost.")
        aid = (body.adapter_id or "").strip().lower()
        spec = auth_spec(aid)
        env_var = (body.env_var or spec.get("env_var") or "").strip()
        if not env_var or not body.api_key.strip():
            raise HTTPException(status_code=400, detail="API key is required.")
        save_provider_key(cfg.config_dir, env_var, body.api_key.strip())
        detected = await asyncio.to_thread(
            registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"), True
        )
        return {"ok": True, "adapter_id": aid, "env_var": env_var, "adapters": detected}

    @app.post("/api/adapters/auth")
    async def authed_adapter_auth(body: AdapterAuthRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        aid = (body.adapter_id or "").strip().lower()
        spec = auth_spec(aid)
        env_var = (body.env_var or spec.get("env_var") or "").strip()
        if not env_var or not body.api_key.strip():
            raise HTTPException(status_code=400, detail="API key is required.")
        save_provider_key(cfg.config_dir, env_var, body.api_key.strip())
        detected = await asyncio.to_thread(
            registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"), True
        )
        return {"ok": True, "adapter_id": aid, "env_var": env_var, "adapters": detected}

    @app.post("/api/adapters/install")
    async def authed_install_adapter(body: AdapterInstallRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        aid = (body.adapter_id or "").strip().lower()
        if not registry.get(aid):
            raise HTTPException(status_code=400, detail=f"Unknown adapter: {aid}")
        res = await asyncio.to_thread(install_adapter, aid)
        detected = await asyncio.to_thread(
            registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"), True
        )
        found = next((d for d in detected if d["id"] == aid), None)
        return {**res, "available": bool(found and found.get("available")), "adapters": detected}

    @app.post("/api/setup/totp/preview")
    async def setup_totp_preview(request: Request):
        if cfg.data["auth"].get("initialized"):
            raise HTTPException(status_code=409, detail="Already initialized.")
        if not is_direct_localhost_request(request):
            raise HTTPException(status_code=403, detail="Setup wizard is restricted to direct localhost.")
        sec = pending_setup_totp.get("secret") or generate_totp_secret()
        pending_setup_totp["secret"] = sec
        uri = totp_uri(sec)
        return {"secret": sec, "uri": uri, "qr_data_uri": qr_svg_data_uri(uri)}

    @app.post("/api/setup/init")
    async def setup_init(body: InitRequest, request: Request, response: Response):
        if not is_direct_localhost_request(request):
            raise HTTPException(
                status_code=403,
                detail="First-run initialization is only permitted from direct localhost (not via Tailscale/proxy) or via CLI `server.py init`.",
            )
        already_init = bool(cfg.data["auth"].get("initialized"))
        if already_init:
            # Allow stepping back and re-saving during the same authenticated localhost Setup Wizard session.
            try:
                require_auth(request, cfg.data["auth"], check_csrf=True)
            except HTTPException:
                raise HTTPException(status_code=409, detail="Already initialized.")

        totp_setup = None
        if body.enable_totp:
            if already_init and cfg.data["auth"].get("totp_enabled") and not pending_setup_totp.get("secret"):
                pass  # Keep existing verified TOTP secret when stepping back without regenerating
            else:
                sec = pending_setup_totp.get("secret") or generate_totp_secret()
                if body.totp_code.strip():
                    if not verify_totp(sec, body.totp_code):
                        raise HTTPException(status_code=400, detail="6-digit authenticator code did not match. Scan the QR code and try again.")
                elif pending_setup_totp.get("secret"):
                    raise HTTPException(status_code=400, detail="Enter the 6-digit code from your authenticator app to confirm the QR scan.")
                uri = totp_uri(sec)
                cfg.data["auth"]["totp_secret"] = sec
                cfg.data["auth"]["totp_enabled"] = True
                totp_setup = {"secret": sec, "uri": uri, "qr_data_uri": qr_svg_data_uri(uri)}
                pending_setup_totp["secret"] = ""
        elif already_init:
            cfg.data["auth"]["totp_enabled"] = False

        pw_hash, salt = hash_password(body.password)
        cfg.data["auth"]["password_hash"] = pw_hash
        cfg.data["auth"]["password_salt"] = salt
        cfg.data["auth"]["initialized"] = True
        cfg.data["auth"]["allowed_tailscale_users"] = [u.strip() for u in body.allowed_tailscale_users if u.strip()]

        detected = await asyncio.to_thread(
            registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"), True
        )
        avail_ids = [d["id"] for d in detected if d["available"]]
        chosen = [a for a in body.adapters if registry.get(a)]
        if not chosen:
            chosen = avail_ids or list(BUILTIN_ADAPTERS)
        cfg.data["adapters"]["configured"] = True
        cfg.data["adapters"]["enabled"] = chosen
        cfg.mark_auto_enable_seen(detected)
        cfg.data["adapters"]["default_adapter"] = next((a for a in chosen if a in avail_ids), chosen[0])
        if body.custom_adapter_note.strip():
            cfg.data["adapters"].setdefault("custom_requests", []).append({
                "note": body.custom_adapter_note.strip(),
                "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            })
        cfg.data["persona"] = {
            "name": body.agent_name.strip()[:60],
            "aliases": [a.strip()[:60] for a in body.agent_aliases if a.strip()][:8],
        }
        cfg.save()
        cfg.sync_agent_name_to_state_md()

        target_kb = Path(cfg.data.get("kb_root") or KB_ROOT)
        if body.maintainer_name.strip():
            save_identity(
                target_kb,
                name=body.maintainer_name.strip()[:80],
                alias=body.maintainer_alias.strip()[:60],
                title=body.maintainer_title.strip()[:80],
            )
        save_app_workspace(target_kb, body.app_workspace)
        complete_initial_setup_task(target_kb)

        token, csrf = issue_session_token(cfg.data["auth"])
        set_session_cookie(response, token, request, cfg.data["auth"])
        return {"ok": True, "csrf_token": csrf, "totp": totp_setup, "config": cfg.public_summary()}

    @app.post("/api/setup/import")
    async def setup_import_backup(request: Request, response: Response):
        if cfg.data["auth"].get("initialized"):
            raise HTTPException(status_code=409, detail="Already initialized. Import from Settings → Backup & Migration instead.")
        if not is_direct_localhost_request(request):
            raise HTTPException(status_code=403, detail="First-run import is restricted to direct localhost.")
        raw = await request.body()
        target_kb = Path(cfg.data.get("kb_root") or KB_ROOT)
        detected = await asyncio.to_thread(
            registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"), True
        )
        try:
            res = await asyncio.to_thread(restore_backup_archive, raw, cfg.config_dir, target_kb, detected)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        cfg.load()
        cfg.data["kb_root"] = str(target_kb)
        cfg.save()
        csrf = None
        if cfg.data["auth"].get("initialized"):
            token, csrf = issue_session_token(cfg.data["auth"])
            set_session_cookie(response, token, request, cfg.data["auth"])
        return {**res, "csrf_token": csrf, "config": cfg.public_summary()}

    @app.post("/api/backup/export")
    async def backup_export(body: BackupExportRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        target_kb = Path(cfg.data.get("kb_root") or KB_ROOT)
        data, _manifest = await asyncio.to_thread(
            create_backup_archive,
            cfg.config_dir,
            target_kb,
            include_config=body.include_config,
            include_voice_keys=body.include_voice_keys,
            include_kb=body.include_kb,
        )
        ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        return Response(
            content=data,
            media_type="application/gzip",
            headers={"Content-Disposition": f'attachment; filename="kb-backup-{ts}.tar.gz"'},
        )

    @app.post("/api/backup/import")
    async def backup_import(request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        raw = await request.body()
        target_kb = Path(cfg.data.get("kb_root") or KB_ROOT)
        detected = await asyncio.to_thread(
            registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"), True
        )
        try:
            res = await asyncio.to_thread(restore_backup_archive, raw, cfg.config_dir, target_kb, detected)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        cfg.load()
        cfg.data["kb_root"] = str(target_kb)
        cfg.save()
        return {**res, "config": cfg.public_summary()}

    @app.post("/api/auth/login")
    async def login(body: LoginRequest, request: Request, response: Response):
        auth_cfg = cfg.data["auth"]
        if not auth_cfg.get("initialized"):
            raise HTTPException(status_code=400, detail="Not initialized yet.")
        key = client_key(request, auth_cfg)
        check_rate_limit(key)

        if not verify_password(body.password, auth_cfg.get("password_hash", ""), auth_cfg.get("password_salt", "")):
            record_failed_login(key)
            raise HTTPException(status_code=401, detail="Invalid credentials.")

        if auth_cfg.get("totp_enabled"):
            if not verify_totp(auth_cfg.get("totp_secret", ""), body.totp_code):
                record_failed_login(key)
                raise HTTPException(status_code=401, detail="Invalid TOTP code.")

        clear_failed_logins(key)
        token, csrf = issue_session_token(auth_cfg)
        set_session_cookie(response, token, request, auth_cfg)
        return {"ok": True, "csrf_token": csrf}

    @app.post("/api/auth/logout")
    async def logout(request: Request, response: Response):
        payload = require_auth(request, cfg.data["auth"], check_csrf=True)
        pending_totp.pop(payload.get("sid", ""), None)
        clear_session_cookie(response)
        return {"ok": True}

    @app.post("/api/auth/logout-all")
    async def logout_all(request: Request, response: Response):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        pending_totp.clear()
        cfg.data["auth"]["token_version"] = int(cfg.data["auth"].get("token_version", 1)) + 1
        cfg.save()
        clear_session_cookie(response)
        return {"ok": True}

    @app.post("/api/auth/totp/begin")
    async def totp_begin(request: Request):
        payload = require_auth(request, cfg.data["auth"], check_csrf=True)
        sec = generate_totp_secret()
        pending_totp[payload.get("sid", "")] = sec
        uri = totp_uri(sec)
        return {"secret": sec, "uri": uri, "qr_data_uri": qr_svg_data_uri(uri)}

    @app.post("/api/auth/totp/confirm")
    async def totp_confirm(body: TotpConfirmRequest, request: Request):
        payload = require_auth(request, cfg.data["auth"], check_csrf=True)
        auth_cfg = cfg.data["auth"]
        if not verify_password(body.password, auth_cfg.get("password_hash", ""), auth_cfg.get("password_salt", "")):
            raise HTTPException(status_code=401, detail="Current password is incorrect.")
        sec = pending_totp.get(payload.get("sid", ""))
        if not sec:
            raise HTTPException(status_code=400, detail="No pending TOTP enrollment; start enrollment first.")
        if not verify_totp(sec, body.code):
            raise HTTPException(status_code=400, detail="TOTP code did not verify.")
        pending_totp.pop(payload.get("sid", ""), None)
        auth_cfg["totp_secret"] = sec
        auth_cfg["totp_enabled"] = True
        cfg.save()
        return {"ok": True}

    @app.post("/api/auth/totp/disable")
    async def totp_disable(body: TotpDisableRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        auth_cfg = cfg.data["auth"]
        if not verify_password(body.password, auth_cfg.get("password_hash", ""), auth_cfg.get("password_salt", "")):
            raise HTTPException(status_code=401, detail="Current password is incorrect.")
        auth_cfg["totp_enabled"] = False
        auth_cfg["totp_secret"] = ""
        cfg.save()
        return {"ok": True}

    # --- Bootstrap / Config / Adapters / Workspaces ---

    def _enabled_adapters(detected: list[dict]) -> list[str]:
        acfg = cfg.data.get("adapters") or {}
        if acfg.get("configured"):
            cfg.auto_enable_detected(detected)
            return list(acfg.get("enabled", []))
        return [d["id"] for d in detected if d["available"]]

    # Page load must not wait on live usage probes (agy usage ~4 s, Claude /usage ~1.3 s): the
    # bootstrap waits briefly, then answers with the last snapshot and `quotas_pending`, and the
    # page fetches fresh numbers from /api/quota right after it paints.
    quota_fast: dict = {"last": None, "task": None}

    async def _refresh_quotas_bg(detected, overrides):
        res = await asyncio.to_thread(quota_mgr.snapshot_all, registry, detected, overrides, False)
        quota_fast["last"] = res
        return res

    async def quotas_without_waiting(
        detected,
        overrides,
        wait_s: float = 0.4,
        allow_cached_immediate: bool = False,
    ):
        task = quota_fast["task"]
        if task is None or task.done():
            task = asyncio.ensure_future(_refresh_quotas_bg(detected, overrides))
            quota_fast["task"] = task
        if allow_cached_immediate and quota_fast["last"] is not None:
            return quota_fast["last"], False
        try:
            res = await asyncio.wait_for(asyncio.shield(task), wait_s)
            quota_fast["last"] = res
            return res, False
        except asyncio.TimeoutError:
            return (quota_fast["last"] or {}), True

    async def _warm_caches():
        """Detect the CLIs and probe usage once at startup, so the first page load is fast too."""
        try:
            overrides = (cfg.data.get("adapters") or {}).get("binary_overrides")
            detected = await asyncio.to_thread(registry.detect_all, overrides)
            quota_fast["last"] = await asyncio.to_thread(quota_mgr.snapshot_all, registry, detected, overrides, False)
        except Exception:
            pass

    @app.get("/api/bootstrap")
    async def bootstrap(request: Request):
        require_auth(request, cfg.data["auth"])
        overrides = (cfg.data.get("adapters") or {}).get("binary_overrides")
        detected = await asyncio.to_thread(registry.detect_all, overrides, False, True)
        enabled = _enabled_adapters(detected)
        quotas, quotas_pending = await quotas_without_waiting(detected, overrides)
        recommended = recommend_best(detected, quotas, enabled, preference="best")
        catalog = build_catalog(detected, quotas, enabled)
        presets = registry.presets(detected, enabled, quotas=quotas)
        git_st = await asyncio.to_thread(get_git_status, cfg.kb_root)
        health = store.latest_health_run()
        return {
            "config": cfg.public_summary(),
            "adapters": detected,
            "quotas": quotas,
            "recommended": recommended,
            "catalog": catalog,
            "presets": presets,
            "sessions": store.list_sessions(),
            "git": git_st,
            "health": health,
            "concurrency": conc.snapshot(),
            "resume_queue": store.list_resume_queue(status="waiting"),
            "themes": theme_catalog(),
            "appearance": appearance_from(cfg.data),
            "quotas_pending": quotas_pending,
        }

    @app.get("/api/quota")
    async def get_quota(request: Request, force: bool = False):
        require_auth(request, cfg.data["auth"])
        overrides = (cfg.data.get("adapters") or {}).get("binary_overrides")
        detected = await asyncio.to_thread(registry.detect_all, overrides, force)
        enabled = _enabled_adapters(detected)
        quotas = await asyncio.to_thread(quota_mgr.snapshot_all, registry, detected, overrides, force)
        quota_fast["last"] = quotas
        recommended = recommend_best(detected, quotas, enabled, preference="best")
        recommended_fast = recommend_best(detected, quotas, enabled, preference="fast")
        catalog = build_catalog(detected, quotas, enabled)
        presets = registry.presets(detected, enabled, quotas=quotas)
        return {
            "adapters": detected,
            "quotas": quotas,
            "recommended": recommended,
            "recommended_fast": recommended_fast,
            "catalog": catalog,
            "presets": presets,
            "auto_select": bool((cfg.data.get("adapters") or {}).get("auto_select", True)),
        }

    @app.post("/api/settings/adapters")
    async def update_adapters(body: UpdateAdaptersRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        registry.reload()
        enabled = [a for a in body.enabled if registry.get(a)]
        cfg.data["adapters"]["configured"] = True
        cfg.data["adapters"]["enabled"] = enabled
        cfg.mark_auto_enable_seen(
            await asyncio.to_thread(registry.detect_all, (cfg.data.get("adapters") or {}).get("binary_overrides"))
        )
        if body.default_adapter and body.default_adapter in enabled:
            cfg.data["adapters"]["default_adapter"] = body.default_adapter
        elif cfg.data["adapters"].get("default_adapter") not in enabled:
            cfg.data["adapters"]["default_adapter"] = enabled[0] if enabled else ""
        if body.default_model is not None:
            cfg.data["adapters"]["default_model"] = body.default_model
        if body.auto_select is not None:
            cfg.data["adapters"]["auto_select"] = bool(body.auto_select)
        if body.custom_adapter_note.strip():
            cfg.data["adapters"].setdefault("custom_requests", []).append({
                "note": body.custom_adapter_note.strip(),
                "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            })
        cfg.save()
        return {"ok": True, "adapters": cfg.data["adapters"]}

    @app.get("/api/settings/billing")
    async def get_billing(request: Request):
        require_auth(request, cfg.data["auth"])
        out = {}
        for aid in quota_mgr.KEY_ENV:
            if quota_mgr.key_fingerprint(aid):
                tier, how = quota_mgr.key_tier(aid)
                out[aid] = {"setting": quota_mgr.billing_prefs.get(aid, "auto"), "tier": tier, "how": how}
        return {"adapters": out}

    @app.post("/api/settings/billing")
    async def set_billing(body: BillingRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if body.adapter not in quota_mgr.KEY_ENV or body.tier not in ("auto", "free", "paid"):
            raise HTTPException(status_code=400, detail="Unknown adapter or tier.")
        cfg.data["adapters"].setdefault("billing", {})[body.adapter] = body.tier
        quota_mgr.billing_prefs = dict(cfg.data["adapters"]["billing"])
        quota_mgr.invalidate(body.adapter)
        cfg.save()
        tier, how = quota_mgr.key_tier(body.adapter)
        return {"ok": True, "tier": tier, "how": how}

    @app.post("/api/settings/persona")
    async def update_persona(body: PersonaRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        cfg.data["persona"] = {
            "name": body.name.strip()[:60],
            "aliases": [a.strip()[:60] for a in body.aliases if a.strip()][:8],
        }
        cfg.save()
        cfg.sync_agent_name_to_state_md()
        return {"ok": True, "persona": cfg.data["persona"]}

    @app.get("/api/themes")
    async def get_themes(request: Request):
        require_auth(request, cfg.data["auth"])
        return {"default": "core", "themes": theme_catalog(), "appearance": appearance_from(cfg.data)}

    @app.get("/api/combos")
    async def api_get_combos(request: Request):
        require_auth(request, cfg.data["auth"])
        eff = get_combos(cfg.data)
        return {
            "combos": {k: [format_entry(e) for e in v] for k, v in eff.items()},
            "combos_detail": eff,
            "defaults": {k: [format_entry(e) for e in v] for k, v in DEFAULT_COMBOS.items()},
            "overrides": list((cfg.data.get("combos") or {}).keys()),
        }

    @app.post("/api/combos")
    async def api_set_combo(body: ComboSetRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        try:
            cname = validate_combo_name(body.name)
            cur = cfg.data.setdefault("combos", {})
            if body.entries is None:
                cur.pop(cname, None)
            else:
                cur[cname] = normalize_entries(body.entries)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        cfg.save()
        eff = get_combos(cfg.data)
        return {
            "ok": True,
            "name": cname,
            "entries": [format_entry(e) for e in eff.get(cname, [])],
            "combos": {k: [format_entry(e) for e in v] for k, v in eff.items()},
            "overrides": list((cfg.data.get("combos") or {}).keys()),
        }

    @app.get("/api/combos/check")
    async def api_check_combos(request: Request):
        require_auth(request, cfg.data["auth"])
        overrides = (cfg.data.get("adapters") or {}).get("binary_overrides") or {}
        detected = await asyncio.to_thread(registry.detect_all, overrides)
        quotas = await asyncio.to_thread(quota_mgr.snapshot_all, registry, detected, overrides, False)
        return audit_models(detected, quotas, get_combos(cfg.data), _enabled_adapters(detected))

    @app.post("/api/combos/test")
    async def api_test_combo(body: ComboTestRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        acfg = cfg.data.get("adapters") or {}
        overrides = acfg.get("binary_overrides") or {}
        detected = await asyncio.to_thread(registry.detect_all, overrides)
        enabled = _enabled_adapters(detected)
        quotas = await asyncio.to_thread(quota_mgr.snapshot_all, registry, detected, overrides, False)
        options = rank_every_option(detected, quotas, enabled)
        ex: set[tuple[str, str]] = set()
        for item in body.exclude or []:
            s = str(item or "").strip()
            if "/" in s:
                a, m = s.split("/", 1)
                ex.add((a.strip().lower(), m.strip()))
            elif s:
                ex.add((s.lower(), "*"))
        resolved = resolve_combo(
            body.combo,
            get_combos(cfg.data),
            options,
            task_kind=body.task_kind,
            exclude=ex,
            cooled=lambda a, m: bool(quota_mgr.active_cooldown(a, m)),
        )
        picked = resolved.get("picked")
        return {
            "ok": True,
            "combo": resolved["combo"],
            "source": resolved["source"],
            "picked": {
                "adapter": picked["adapter"],
                "model": picked["model"],
                "label": picked.get("label") or picked["model"],
                "status": picked.get("status"),
                "remaining": picked.get("remaining"),
            } if picked else None,
            "trace": resolved["trace"],
        }

    @app.get("/api/costs")
    async def api_get_costs(request: Request, days: int = 30):
        require_auth(request, cfg.data["auth"])
        safe_days = max(0, min(365, int(days)))
        return await asyncio.to_thread(summarize_costs, cfg.config_dir, db_path=cfg.db_path, days=safe_days)

    @app.post("/api/settings/appearance")
    async def update_appearance(body: AppearanceRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        try:
            custom = normalize_custom_color(body.custom_color)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        cfg.data["appearance"] = {
            "dynamic_themes": bool(body.dynamic_themes),
            "custom_color": custom,
        }
        cfg.save()
        return {"ok": True, "appearance": appearance_from(cfg.data)}

    @app.post("/api/workspaces")
    async def add_workspace(body: AddWorkspaceRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        try:
            entry = cfg.add_workspace(body.name, body.path, create_if_under_app_workspace=body.create_under_app_workspace)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        return {"ok": True, "workspace": entry, "workspaces": cfg.data["workspaces"]}

    # --- Host Network (Tailscale Serve) & Background Service UI Controls ---

    @app.get("/api/system/status")
    async def system_status(request: Request):
        require_auth(request, cfg.data["auth"])
        return await asyncio.to_thread(_inspect_host_system, cfg.config_dir)

    @app.post("/api/settings/tailscale-users")
    async def update_tailscale_users(body: TailscaleUsersRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        cfg.data["auth"]["allowed_tailscale_users"] = [u.strip() for u in body.allowed_tailscale_users if u.strip()]
        cfg.save()
        return {"ok": True, "allowed_tailscale_users": cfg.data["auth"]["allowed_tailscale_users"]}

    @app.post("/api/system/tailscale")
    async def system_tailscale(body: TailscaleActionRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        port = int(body.port) if 1024 <= int(body.port) <= 65535 else DEFAULT_PORT
        res = await asyncio.to_thread(_run_tailscale_serve, body.enable, port)
        st = await asyncio.to_thread(_inspect_host_system, cfg.config_dir)
        return {**res, "system": st}

    @app.post("/api/system/service")
    async def system_service(body: ServiceInstallRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        port = int(body.port) if 1024 <= int(body.port) <= 65535 else DEFAULT_PORT
        res = await asyncio.to_thread(_install_host_service, cfg.config_dir, port)
        st = await asyncio.to_thread(_inspect_host_system, cfg.config_dir)
        return {**res, "system": st}

    @app.post("/api/system/restart")
    async def system_restart(body: RestartRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        return _schedule_restart(delay=body.delay, wait_for_turns=body.wait_for_turns)

    # --- Shared Sessions & Live Chat ---

    @app.get("/api/sessions")
    async def list_sessions(request: Request, include_imported: bool = False, include_archived: bool = False):
        require_auth(request, cfg.data["auth"])
        return {
            "sessions": store.list_sessions(include_imported=include_imported, include_archived=include_archived),
            "concurrency": conc.snapshot(),
        }

    @app.post("/api/sessions")
    async def create_session(body: CreateSessionRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if not cfg.get_workspace(body.workspace_id):
            raise HTTPException(status_code=400, detail="Unknown workspace.")
        acfg = cfg.data.get("adapters") or {}
        auto_enabled = bool(acfg.get("auto_select", True))
        adapter_id = body.adapter
        model_id = body.model
        if (not adapter_id or adapter_id == "auto" or model_id == "auto") and auto_enabled:
            overrides = acfg.get("binary_overrides")
            detected = await asyncio.to_thread(registry.detect_all, overrides, False, True)
            enabled = _enabled_adapters(detected)
            quotas, _ = await quotas_without_waiting(detected, overrides, wait_s=0.15, allow_cached_immediate=True)
            ws_obj = cfg.get_workspace(body.workspace_id) or {}
            combo_name = "knowledge" if ws_obj.get("is_kb") else "code"
            options = rank_every_option(detected, quotas, enabled)
            resolved = resolve_combo(
                combo_name,
                get_combos(cfg.data),
                options,
                task_kind=combo_name,
                cooled=lambda a, m: bool(quota_mgr.active_cooldown(a, m)),
            )
            picked = resolved.get("picked")
            if picked:
                adapter_id = picked["adapter"]
                model_id = picked["model"]
            else:
                usable = enabled if combo_name == "code" else [a for a in enabled if a != "opencode"]  # it only codes
                rec = recommend_best(detected, quotas, usable, preference="best")
                adapter_id = rec["adapter"]
                model_id = rec["model"]
        if not adapter_id or adapter_id == "auto":
            adapter_id = acfg.get("default_adapter") or next(
                (a for a in (acfg.get("enabled") or ()) if registry.get(a)),
                "pi-durable",
            )
        if model_id == "auto":
            model_id = acfg.get("default_model") or ""
        if not registry.get(adapter_id):
            raise HTTPException(status_code=400, detail=f"Unknown adapter: {adapter_id}")
        mode = body.mode if body.mode in ("plan", "edit", "auto") else "edit"
        sess = store.create_session(
            title=body.title,
            workspace_id=body.workspace_id,
            adapter=adapter_id,
            model=model_id,
            mode=mode,
            write_scope=body.write_scope,
        )
        return {"session": sess}

    @app.get("/api/sessions/{session_id}")
    async def get_session(session_id: str, request: Request, include_compacted: bool = False):
        require_auth(request, cfg.data["auth"])
        sess = store.get_session(session_id)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        return {
            "session": sess,
            "messages": store.list_messages(session_id, include_compacted=include_compacted),
            "usage": chat_usage(store.list_messages(session_id, limit=5000, include_compacted=True)),
            "live": hub.live_state(session_id),
            "auto_resume": store.get_resume(session_id),
            "concurrency": conc.snapshot(),
        }

    @app.patch("/api/sessions/{session_id}")
    async def patch_session(session_id: str, body: UpdateSessionRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        updates = {k: v for k, v in body.model_dump().items() if v is not None}
        if "title" in updates:
            clean_title = str(updates["title"]).strip()
            if not clean_title:
                raise HTTPException(status_code=400, detail="Chat title cannot be empty.")
            updates["title"] = clean_title[:120]
        non_title_keys = set(updates.keys()) - {"title"}
        if non_title_keys and hub.is_running(session_id):
            raise HTTPException(status_code=409, detail="Cannot modify session settings while a turn is running.")
        if "workspace_id" in updates and not cfg.get_workspace(updates["workspace_id"]):
            raise HTTPException(status_code=400, detail="Unknown workspace.")
        if "adapter" in updates and not registry.get(updates["adapter"]):
            raise HTTPException(status_code=400, detail="Unknown adapter.")
        if "mode" in updates and updates["mode"] not in ("plan", "edit", "auto"):
            raise HTTPException(status_code=400, detail="Invalid mode.")
        cur = store.get_session(session_id)
        if cur and "adapter" in updates and updates["adapter"] != cur.get("adapter"):
            if hub.waits_for_user(session_id):
                raise HTTPException(status_code=409, detail="A job in this chat waits for your answer, and only this agent can go on with it. Answer it or stop it first.")
            # Another agent can't resume this one's CLI session; it gets the chat history instead.
            updates["backend_session_id"] = ""
            updates["primary_json"] = ""  # a manual switch ends any quota stand-in
        sess = store.update_session(session_id, **updates)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        return {"session": sess}

    @app.post("/api/sessions/{session_id}/theme")
    async def set_session_theme(session_id: str, body: ThemeRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if not store.get_session(session_id):
            raise HTTPException(status_code=404, detail="Session not found.")
        theme_id = resolve_theme(body.theme)
        if not theme_id:
            available = ", ".join(e["id"] for e in theme_catalog())
            raise HTTPException(status_code=400, detail=f"Unknown theme. Available: {available}")
        sess = store.set_session_theme(session_id, theme_id)
        await hub.broadcast(session_id, {"type": "theme", "theme": theme_id, "session": sess})
        return {"session": sess}

    @app.delete("/api/sessions/{session_id}")
    async def delete_session(session_id: str, request: Request, permanent: bool = False):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        await hub.cancel_turn(session_id)
        if not store.delete_session(session_id, permanent=permanent):
            raise HTTPException(status_code=404, detail="Session not found.")
        return {"ok": True, "archived": not permanent, "permanent": permanent}

    @app.post("/api/sessions/{session_id}/unarchive")
    async def unarchive_session_ep(session_id: str, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        sess = store.unarchive_session(session_id)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        return {"ok": True, "session": sess}

    @app.post("/api/sessions/{session_id}/training-approval")
    async def approve_training(session_id: str, body: TrainingApprovalRequest, request: Request):
        """The user's button: this chat may use a model that may train on what it is sent."""
        require_auth(request, cfg.data["auth"], check_csrf=True)
        sess = store.get_session(session_id)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        if body.key != training_key(sess):
            raise HTTPException(status_code=409, detail="The chat's model or workspace changed. Send the message again.")
        return {"ok": True, "session": store.update_session(session_id, training_ok=body.key)}

    @app.post("/api/sessions/{session_id}/prompt")
    async def send_prompt(session_id: str, body: SendPromptRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if not (body.queue and hub.is_running(session_id)):
            try:
                msg = await hub.start_turn(
                    session_id,
                    body.prompt,
                    explicit_allow_push=body.allow_push,
                    force=body.force,
                    voice=body.voice,
                )
                return {"ok": True, "queued": False, "message": msg}
            except HTTPException as exc:
                # The turn before this one was still starting when we looked: queue behind it.
                # Or a job in this chat waits for the user's answer: the message goes out after it.
                if not (body.queue and exc.status_code == 409 and hub.is_running(session_id)) \
                        and not (exc.status_code == 423 and hub.waits_for_user(session_id)):
                    raise
        item = await hub.enqueue_prompt(
            session_id,
            body.prompt,
            explicit_allow_push=body.allow_push,
            voice=body.voice,
        )
        return {"ok": True, "queued": True, "item": item, "queue": list(hub.queued_prompts.get(session_id) or [])}

    @app.delete("/api/sessions/{session_id}/queue/{item_id}")
    async def delete_queued_prompt(session_id: str, item_id: str, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        removed = await hub.remove_queued(session_id, item_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Queued message not found.")
        return {"ok": True, "removed": removed, "queue": list(hub.queued_prompts.get(session_id) or [])}

    @app.post("/api/sessions/{session_id}/queue/{item_id}/say")
    async def say_queued_prompt(session_id: str, item_id: str, request: Request):
        """Give the running agent a queued message now, without stopping it."""
        require_auth(request, cfg.data["auth"], check_csrf=True)
        item = next((i for i in hub.queued_prompts.get(session_id) or [] if i["id"] == item_id), None)
        if not item:
            raise HTTPException(status_code=404, detail="Queued message not found.")
        if item.get("allow_push") or not await hub.say(session_id, item["prompt"]):
            raise HTTPException(status_code=409, detail="This agent can't take it mid-turn. It stays in the queue.")
        await hub.remove_queued(session_id, item_id)
        return {"ok": True, "queue": list(hub.queued_prompts.get(session_id) or [])}

    @app.post("/api/sessions/{session_id}/queue/{item_id}/force")
    async def force_queued_prompt(session_id: str, item_id: str, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        sess = store.get_session(session_id)
        if sess:
            await hub.require_training_ok(sess)  # before the message leaves the queue
        removed = await hub.remove_queued(session_id, item_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Queued message not found.")
        msg = await hub.start_turn(
            session_id,
            removed["prompt"],
            explicit_allow_push=bool(removed.get("allow_push")),
            force=True,
            voice=bool(removed.get("voice")),
        )
        return {"ok": True, "message": msg, "queue": list(hub.queued_prompts.get(session_id) or [])}

    @app.post("/api/sessions/{session_id}/cancel")
    async def cancel_session(session_id: str, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        ok = await hub.cancel_turn(session_id)
        return {"ok": ok}

    @app.post("/api/sessions/{session_id}/jobs/{job_id}/answer")
    async def answer_job(session_id: str, job_id: int, body: JobAnswerRequest, request: Request):
        """The user approves, declines or stops a durable job that waits for them."""
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if not store.get_session(session_id):
            raise HTTPException(status_code=404, detail="Session not found.")
        msg = await hub.answer_job(session_id, job_id, body)
        return {"ok": True, "message": msg}

    @app.post("/api/sessions/{session_id}/rewind")
    async def rewind_session(session_id: str, body: RewindRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if hub.is_running(session_id):
            raise HTTPException(status_code=409, detail="Stop the running turn before rewinding.")
        sess = store.get_session(session_id)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        target_msg = store.get_message(session_id, body.message_id)
        if not target_msg:
            raise HTTPException(status_code=404, detail="Message not found.")

        restore_res = None
        if body.restore_files:
            ws = cfg.get_workspace(sess["workspace_id"])
            ckpt = (target_msg.get("meta") or {}).get("checkpoint")
            if not ws or not ckpt:
                raise HTTPException(status_code=400, detail="No filesystem checkpoint is available for that message.")
            only = None
            if (cfg.data.get("maintenance") or {}).get("parallel_writes", True):
                # Parallel chats: undo only the files this chat edited since that message, so a
                # rewind never wipes another chat's work. (Edits made by shell commands aren't recorded.)
                only = sorted({
                    st["path"] for m in store.list_messages(session_id, include_compacted=True)
                    if m["id"] >= body.message_id and m["role"] == "assistant"
                    for st in ((m.get("meta") or {}).get("steps") or [])
                    if st.get("path") and str(st.get("name", "")).lower() in EDIT_TOOL_NAMES
                })
            restore_res = await conc.run_serialized_git(lambda: restore_checkpoint(ws["path"], ckpt, only_paths=only))
            if not restore_res.get("ok"):
                raise HTTPException(status_code=500, detail=restore_res.get("message") or "Checkpoint restore failed.")

        removed = store.truncate_from_message(session_id, body.message_id, inclusive=True)
        restored_prompt = target_msg["content"] if target_msg["role"] == "user" else ""
        return {
            "ok": True,
            "removed_messages": removed,
            "restored_prompt": restored_prompt,
            "file_restore": restore_res,
            "messages": store.list_messages(session_id),
        }

    @app.post("/api/sessions/{session_id}/fork")
    async def fork_session_ep(session_id: str, body: ForkRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        forked = store.fork_session(session_id, up_to_message_id=body.up_to_message_id)
        if not forked:
            raise HTTPException(status_code=404, detail="Session not found.")
        return {"ok": True, "session": forked}

    @app.post("/api/sessions/{session_id}/compact")
    async def compact_session_ep(session_id: str, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if hub.is_running(session_id):
            raise HTTPException(status_code=409, detail="Stop the running turn before compacting.")
        if hub.waits_for_user(session_id):
            raise HTTPException(status_code=409, detail="A job in this chat waits for your answer. Answer it or stop it before compacting.")
        sess = store.get_session(session_id)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        return soft_compact_session(store, session_id)

    @app.get("/api/chat-search")
    async def chat_search_ep(
        request: Request,
        q: str = "",
        source: str = "",
        limit: int = 20,
        include_imported: bool = True,
    ):
        require_auth(request, cfg.data["auth"])
        hits = store.search_messages(q, source=source, limit=limit, include_imported=include_imported)
        return {"ok": True, "query": q, "count": len(hits), "hits": hits}

    @app.get("/api/chat-search/stats")
    async def chat_search_stats_ep(request: Request):
        require_auth(request, cfg.data["auth"])
        return store.recall_stats()

    @app.get("/api/sessions/{session_id}/export")
    async def export_session_ep(session_id: str, request: Request):
        require_auth(request, cfg.data["auth"])
        md = store.export_session_markdown(session_id)
        if md is None:
            raise HTTPException(status_code=404, detail="Session not found.")
        return Response(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="kb-chat-{session_id}.md"'},
        )

    @app.get("/api/resume-queue")
    async def get_resume_queue(request: Request):
        require_auth(request, cfg.data["auth"])
        return {
            "enabled": bool((cfg.data.get("maintenance") or {}).get("auto_resume_on_quota_refresh", True)),
            "max_attempts": int((cfg.data.get("maintenance") or {}).get("auto_resume_max_attempts", 4)),
            "fallback": (cfg.data.get("maintenance") or {}).get("quota_fallback", "auto") == "auto",
            "items": store.list_resume_queue(),
        }

    @app.get("/api/review-queue")
    async def get_review_queue(request: Request, status: str = "pending", limit: int = 50):
        require_auth(request, cfg.data["auth"])
        return {"items": hub.review_queue.list_items(status=status, limit=limit)}

    @app.get("/api/capabilities")
    async def get_capabilities(request: Request):
        require_auth(request, cfg.data["auth"])
        return verify_parity(cfg.kb_root)

    @app.post("/api/review-queue")
    async def propose_review_item(body: dict, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        try:
            item = hub.review_queue.propose(
                kind=str(body.get("kind") or "efficiency"),
                title=str(body.get("title") or ""),
                summary=str(body.get("summary") or ""),
                evidence=str(body.get("evidence") or ""),
                target_path=str(body.get("target_path") or ""),
                patch_text=str(body.get("patch_text") or ""),
                session_id=str(body.get("session_id") or ""),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"ok": True, "item": item}

    @app.post("/api/review-queue/{item_id}/decide")
    async def decide_review_item(item_id: str, body: dict, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        try:
            res = hub.review_queue.decide(
                item_id,
                status=str(body.get("status") or ""),
                note=str(body.get("note") or ""),
                kb_root=cfg.kb_root,
                apply_ledger=bool(body.get("apply_ledger", False)),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"ok": True, **res}

    @app.post("/api/settings/auto-resume")
    async def set_auto_resume(body: AutoResumeSettingsRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        cfg.data.setdefault("maintenance", {})
        cfg.data["maintenance"]["auto_resume_on_quota_refresh"] = bool(body.enabled)
        cfg.data["maintenance"]["auto_resume_max_attempts"] = max(1, min(10, int(body.max_attempts)))
        if body.fallback is not None:
            cfg.data["maintenance"]["quota_fallback"] = "auto" if body.fallback else "off"
        cfg.save()
        return {"ok": True, "maintenance": cfg.data["maintenance"]}

    @app.post("/api/settings/parallel")
    async def set_parallel(body: dict, request: Request):
        """Parallel chats on (file claims) or off (one writing chat per workspace)."""
        require_auth(request, cfg.data["auth"], check_csrf=True)
        cfg.data.setdefault("maintenance", {})["parallel_writes"] = bool(body.get("enabled", True))
        cfg.save()
        return {"ok": True, "parallel_writes": cfg.data["maintenance"]["parallel_writes"]}

    @app.post("/api/sessions/{session_id}/resume-now")
    async def resume_session_now(session_id: str, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if hub.is_running(session_id):
            raise HTTPException(status_code=409, detail="Session is already running.")
        item = store.get_resume(session_id)
        prompt = (item or {}).get("resume_prompt") or (
            "Continue where you left off on the previous task without redoing completed work, and finish cleanly."
        )
        msg = await hub.start_turn(session_id, prompt, explicit_allow_push=False)
        store.cancel_resume(session_id)
        return {"ok": True, "message": msg}

    @app.delete("/api/sessions/{session_id}/auto-resume")
    async def cancel_auto_resume(session_id: str, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        store.cancel_resume(session_id)
        sess = store.get_session(session_id)
        if sess and sess.get("status") == "paused_quota":
            store.update_session(session_id, status="idle")
        return {"ok": True}

    @app.get("/api/workspace/diff")
    async def workspace_diff_ep(workspace_id: str = "kb", request: Request = None):
        require_auth(request, cfg.data["auth"])
        ws = cfg.get_workspace(workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        return await asyncio.to_thread(workspace_diff, ws["path"])

    # --- Workspace File Explorer & Editor ---

    @app.get("/api/files/list")
    async def api_files_list(
        workspace_id: str = "kb",
        path: str = "",
        show_hidden: bool = False,
        request: Request = None,
    ):
        require_auth(request, cfg.data["auth"])
        ws = cfg.get_workspace(workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        try:
            data = await asyncio.to_thread(list_workspace_dir, Path(ws["path"]), path, show_hidden)
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))
        except (FileNotFoundError, NotADirectoryError) as e:
            raise HTTPException(status_code=404, detail=str(e))
        return {"workspace": ws, **data}

    @app.get("/api/fs/dirs")
    async def api_fs_dirs(path: str = "~/", request: Request = None):
        """Folder names under a host directory, for tab-completing a new workspace's path."""
        require_auth(request, cfg.data["auth"])
        raw = (path or "~/").strip()
        target = Path(os.path.expanduser(raw))
        if not target.is_absolute():
            raise HTTPException(status_code=400, detail="Use an absolute path or ~.")

        def _dirs() -> list[str]:
            out: list[str] = []
            try:
                with os.scandir(target) as it:
                    for de in it:
                        try:
                            if de.is_dir():
                                out.append(de.name)
                        except OSError:
                            continue
            except (FileNotFoundError, NotADirectoryError, PermissionError):
                return []
            return sorted(out, key=str.lower)[:400]

        return {"path": raw, "dirs": await asyncio.to_thread(_dirs)}

    @app.get("/api/files/search")
    async def api_files_search(
        workspace_id: str = "kb",
        q: str = "",
        request: Request = None,
    ):
        require_auth(request, cfg.data["auth"])
        ws = cfg.get_workspace(workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        hits = await asyncio.to_thread(search_workspace_files, Path(ws["path"]), q)
        return {"workspace": ws, "hits": hits}

    @app.get("/api/files/read")
    async def api_files_read(
        workspace_id: str = "kb",
        path: str = "",
        request: Request = None,
    ):
        require_auth(request, cfg.data["auth"])
        ws = cfg.get_workspace(workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        try:
            data = await asyncio.to_thread(read_workspace_file, Path(ws["path"]), path)
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))
        except (FileNotFoundError, IsADirectoryError) as e:
            raise HTTPException(status_code=404, detail=str(e))
        return {"workspace": ws, **data}

    @app.post("/api/files/write")
    async def api_files_write(body: WriteFileRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        ws = cfg.get_workspace(body.workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        try:
            data = await asyncio.to_thread(
                write_workspace_file, Path(ws["path"]), body.path, body.content, body.create_parents
            )
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))
        except (FileNotFoundError, IsADirectoryError, ValueError) as e:
            raise HTTPException(status_code=400, detail=str(e))
        return {"workspace": ws, **data}

    @app.post("/api/files/create")
    async def api_files_create(body: CreateEntryRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        ws = cfg.get_workspace(body.workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        try:
            data = await asyncio.to_thread(
                create_workspace_entry, Path(ws["path"]), body.path, body.is_dir
            )
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))
        except FileExistsError as e:
            raise HTTPException(status_code=409, detail=str(e))
        except OSError as e:
            raise HTTPException(status_code=400, detail=str(e))
        return {"workspace": ws, **data}

    @app.post("/api/files/rename")
    async def api_files_rename(body: RenameEntryRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        ws = cfg.get_workspace(body.workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        try:
            data = await asyncio.to_thread(
                rename_workspace_entry, Path(ws["path"]), body.path, body.new_path
            )
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except FileExistsError as e:
            raise HTTPException(status_code=409, detail=str(e))
        except (ValueError, OSError) as e:
            raise HTTPException(status_code=400, detail=str(e))
        return {"workspace": ws, **data}

    @app.post("/api/files/delete")
    async def api_files_delete(body: DeleteEntryRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        ws = cfg.get_workspace(body.workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        try:
            data = await asyncio.to_thread(
                delete_workspace_entry, Path(ws["path"]), body.path, body.recursive
            )
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except (ValueError, OSError) as e:
            raise HTTPException(status_code=400, detail=str(e))
        return {"workspace": ws, **data}

    @app.websocket("/ws/terminal")
    async def ws_terminal(
        websocket: WebSocket,
        workspace_id: str = "kb",
        cols: int = 100,
        rows: int = 28,
    ):
        payload = verify_ws_auth_and_origin(websocket, cfg.data["auth"])
        if not payload:
            await websocket.close(code=4401)
            return
        ws = cfg.get_workspace(workspace_id)
        if not ws or not os.path.isdir(ws["path"]):
            await websocket.close(code=4404)
            return
        await websocket.accept(subprotocol=WS_PROTOCOL)
        await run_pty_websocket(websocket, Path(ws["path"]), cols=cols, rows=rows)

    @app.websocket("/ws/sessions/{session_id}")
    async def ws_session(websocket: WebSocket, session_id: str):
        payload = verify_ws_auth_and_origin(websocket, cfg.data["auth"])
        if not payload:
            await websocket.close(code=4401)
            return
        if not store.get_session(session_id):
            await websocket.close(code=4404)
            return
        await websocket.accept(subprotocol=WS_PROTOCOL)
        hub.subscribers[session_id].add(websocket)
        try:
            await websocket.send_json({"type": "sync", "live": hub.live_state(session_id)})
            while True:
                raw = await websocket.receive_text()
                if raw == "ping":
                    await websocket.send_text("pong")
        except WebSocketDisconnect:
            pass
        finally:
            hub.subscribers[session_id].discard(websocket)

    # --- KB Browser, Search, Tasks & Drafts ---

    @app.get("/api/kb/tree")
    async def kb_tree(request: Request):
        require_auth(request, cfg.data["auth"])
        return {"sections": await asyncio.to_thread(list_kb_tree, cfg.kb_root)}

    @app.get("/api/kb/page")
    async def kb_page(path: str, request: Request):
        require_auth(request, cfg.data["auth"])
        try:
            return await asyncio.to_thread(read_kb_page, cfg.kb_root, path)
        except PermissionError:
            raise HTTPException(status_code=403, detail="Forbidden path.")
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Page not found.")

    @app.get("/api/kb/search")
    async def kb_search(q: str, request: Request):
        require_auth(request, cfg.data["auth"])
        return {"query": q, "hits": await asyncio.to_thread(search_kb, cfg.kb_root, q)}

    @app.get("/api/kb/tasks")
    async def kb_tasks(request: Request):
        require_auth(request, cfg.data["auth"])
        return await asyncio.to_thread(read_tasks_and_drafts, cfg.kb_root)

    # --- Maintenance Health & Serialized Git ---

    @app.get("/api/health")
    async def health_latest(request: Request):
        require_auth(request, cfg.data["auth"])
        return {"report": store.latest_health_run(), "concurrency": conc.snapshot()}

    @app.post("/api/health/run")
    async def health_run(request: Request, quick: bool = True, skip_export: bool = False):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        rep = await asyncio.to_thread(run_kb_health, cfg.kb_root, quick, skip_export)
        store.save_health_run(rep)
        cfg.data["maintenance"]["last_health_scan"] = rep.get("checked_at")
        cfg.save()
        return {"report": rep}

    @app.get("/api/git/status")
    async def git_status_ep(request: Request):
        require_auth(request, cfg.data["auth"])
        return {"git": await asyncio.to_thread(get_git_status, cfg.kb_root), "concurrency": conc.snapshot()}

    @app.post("/api/git/pull")
    async def git_pull_ep(request: Request, remote: str = "origin"):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if remote.startswith("-"):
            raise HTTPException(status_code=400, detail="Invalid remote name.")
        res = await conc.run_serialized_git(lambda: run_kb_sync(cfg.kb_root, ["pull", f"--remote={remote}"]))
        return {"result": res, "git": await asyncio.to_thread(get_git_status, cfg.kb_root)}

    @app.post("/api/git/commit")
    async def git_commit_ep(body: GitCommitRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        for f in body.files:
            if f.startswith("-"):
                raise HTTPException(status_code=400, detail="Invalid file path.")
        args = ["commit", f"--message={body.message}"]
        if body.skip_gate:
            args.append("--skip-gate")
        if body.files:
            args.append("--")
            args.extend(body.files)
        elif body.all:
            args.append("--all")
        res = await conc.run_serialized_git(lambda: run_kb_sync(cfg.kb_root, args))
        return {"result": res, "git": await asyncio.to_thread(get_git_status, cfg.kb_root)}

    @app.post("/api/git/push")
    async def git_push_ep(body: GitPushRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if not body.confirm:
            raise HTTPException(status_code=400, detail="Explicit push confirmation required.")
        if body.remote.startswith("-"):
            raise HTTPException(status_code=400, detail="Invalid remote name.")
        res = await conc.run_serialized_git(
            lambda: run_kb_sync(cfg.kb_root, ["push", f"--remote={body.remote}", "--confirm"])
        )
        return {"result": res, "git": await asyncio.to_thread(get_git_status, cfg.kb_root)}

    return app


# --------------------------------------------------------------- CLI commands

def _service_path_env() -> str:
    """Build a reliable PATH for background services (launchd/systemd) so node & CLIs resolve."""
    candidates = [
        str(Path.home() / ".gemini" / "bin"),
        str(Path.home() / ".local" / "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        "/usr/bin",
        "/bin",
    ]
    for p in os.environ.get("PATH", "").split(os.pathsep):
        if p and p not in candidates:
            candidates.append(p)
    return os.pathsep.join(candidates)


def _run_tailscale_serve(enable: bool, port: int) -> dict:
    """Enable or reset Tailscale Serve without ever hanging on interactive tailnet approval.

    Uses a dedicated process group (`start_new_session=True`) and non-blocking `select`
    reads so even macOS's wrapper script + child binary are cleaned up immediately once
    Tailscale prints an interactive approval URL (typically <0.5s).
    """
    ts = shutil.which("tailscale")
    if not ts:
        return {"ok": False, "message": "Tailscale CLI is not installed on this host."}
    cmd = [ts, "serve", "--bg", f"http://127.0.0.1:{port}"] if enable else [ts, "serve", "reset"]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    chunks: list[bytes] = []
    deadline = time.monotonic() + 5.0
    found_url = ""
    try:
        assert proc.stdout is not None
        fd = proc.stdout.fileno()
        while time.monotonic() < deadline:
            remaining = max(0.05, deadline - time.monotonic())
            ready, _, _ = select.select([fd], [], [], min(0.25, remaining))
            if ready:
                data = os.read(fd, 4096)
                if not data:
                    break
                chunks.append(data)
                text_so_far = b"".join(chunks).decode("utf-8", errors="replace")
                m = re.search(r"https://login\.tailscale\.com/\S+", text_so_far)
                if m:
                    found_url = m.group(0)
                    break
            elif proc.poll() is not None:
                break
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                try:
                    proc.kill()
                except OSError:
                    pass
        try:
            if proc.stdout:
                proc.stdout.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=1.0)
        except Exception:
            pass

    out = b"".join(chunks).decode("utf-8", errors="replace").strip()
    if found_url:
        return {
            "ok": False,
            "needs_tailnet_enable": True,
            "enable_url": found_url,
            "message": "Serve is not enabled on your Tailscale account yet. Click the button below to enable it once in Tailscale Admin, then click Enable Private HTTPS again.",
            "stdout": out,
        }
    if proc.returncode == 0:
        msg = "Tailscale private HTTPS is now active!" if enable else "Tailscale Serve disabled."
        return {"ok": True, "message": msg, "stdout": out}
    return {
        "ok": False,
        "message": out or f"Tailscale Serve did not complete (exit {proc.returncode}). Make sure Tailscale is running and signed in.",
        "stdout": out,
    }


def _inspect_host_system(config_dir: Path) -> dict:
    """Inspect live Tailscale status, Serve HTTPS URL (+ phone QR), and OS background service."""
    plat = "macos" if platform.system() == "Darwin" else "linux"
    svc_path = (
        Path.home() / "Library" / "LaunchAgents" / "com.kb.harness.plist"
        if plat == "macos"
        else Path.home() / ".config" / "systemd" / "user" / "kb-harness.service"
    )
    ts_bin = shutil.which("tailscale")
    ts_info = {
        "installed": bool(ts_bin),
        "running": False,
        "backend_state": "NotInstalled" if not ts_bin else "Unknown",
        "dns_name": "",
        "self_user": "",
        "serve_active": False,
        "serve_url": "",
        "serve_qr_data_uri": None,
    }
    if ts_bin:
        try:
            r = subprocess.run([ts_bin, "status", "--json"], capture_output=True, text=True, timeout=5)
            if r.stdout.strip().startswith("{"):
                data = json.loads(r.stdout)
                ts_info["backend_state"] = str(data.get("BackendState") or "Unknown")
                ts_info["running"] = ts_info["backend_state"] == "Running"
                self_node = data.get("Self") or {}
                dns = str(self_node.get("DNSName") or "").rstrip(".")
                ts_info["dns_name"] = dns
                uid = str(self_node.get("UserID") or "")
                user_map = data.get("User") or {}
                if uid and uid in user_map:
                    ts_info["self_user"] = str(user_map[uid].get("LoginName") or "")
        except Exception:
            pass
        if ts_info["running"]:
            try:
                rs = subprocess.run([ts_bin, "serve", "status", "--json"], capture_output=True, text=True, timeout=5)
                if rs.returncode == 0 and rs.stdout.strip().startswith("{"):
                    sd = json.loads(rs.stdout)
                    web = sd.get("Web") or {}
                    if web:
                        ts_info["serve_active"] = True
                        host_port = next(iter(web.keys()))
                        host_only = host_port.split(":")[0]
                        url = f"https://{host_only}"
                        ts_info["serve_url"] = url
                        ts_info["serve_qr_data_uri"] = qr_svg_data_uri(url)
            except Exception:
                pass
    return {
        "platform": plat,
        "service_installed": svc_path.is_file(),
        "service_path": str(svc_path),
        "tailscale": ts_info,
    }


def _install_host_service(config_dir: Path, port: int) -> dict:
    """Install the macOS launchd or Linux systemd user unit."""
    plat = "macos" if platform.system() == "Darwin" else "linux"
    py = str(KB_ROOT / ".venv" / "bin" / "python")
    cfg_dir = str(Path(config_dir).expanduser().resolve())
    path_env = _service_path_env()
    prog_args = [
        py, "-m", "core.harness.server",
        "--config-dir", cfg_dir,
        "serve", "--host", "127.0.0.1", "--port", str(port),
    ]
    if plat == "macos":
        plist_path = Path.home() / "Library" / "LaunchAgents" / "com.kb.harness.plist"
        log_dir = Path(cfg_dir) / "logs"
        args_xml = "\n".join(f"    <string>{xmlutils.escape(a)}</string>" for a in prog_args)
        content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.kb.harness</string>
  <key>WorkingDirectory</key><string>{xmlutils.escape(str(KB_ROOT))}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>{xmlutils.escape(path_env)}</string>
  </dict>
  <key>ProgramArguments</key>
  <array>
{args_xml}
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>{xmlutils.escape(str(log_dir / "harness.out.log"))}</string>
  <key>StandardErrorPath</key><string>{xmlutils.escape(str(log_dir / "harness.err.log"))}</string>
</dict>
</plist>
"""
        log_dir.mkdir(parents=True, exist_ok=True)
        plist_path.parent.mkdir(parents=True, exist_ok=True)
        plist_path.write_text(content, encoding="utf-8")
        return {
            "ok": True,
            "path": str(plist_path),
            "message": f"Installed macOS LaunchAgent at {plist_path}. Auto-starts on login (or load now with `launchctl load -w {shlex.quote(str(plist_path))}`).",
        }

    unit_path = Path.home() / ".config" / "systemd" / "user" / "kb-harness.service"
    exec_line = " ".join(shlex.quote(a) for a in prog_args)
    content = f"""[Unit]
Description=KB Harness
After=network-online.target

[Service]
Type=simple
WorkingDirectory={KB_ROOT}
Environment="PATH={path_env}"
ExecStart={exec_line}
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
"""
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(content, encoding="utf-8")
    systemctl = shutil.which("systemctl")
    if systemctl:
        try:
            r = subprocess.run([systemctl, "--user", "daemon-reload"], capture_output=True, text=True, timeout=5)
            reloaded = r.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            reloaded = False
    else:
        reloaded = False
    if reloaded:
        msg = f"Installed systemd user unit at {unit_path}. Enable with `systemctl --user enable --now kb-harness.service`."
    else:
        msg = (
            f"Wrote systemd user unit to {unit_path} (systemctl user session is not active on this host, e.g. inside a container). "
            "On a systemd Linux host, run `systemctl --user daemon-reload && systemctl --user enable --now kb-harness.service`."
        )
    return {
        "ok": True,
        "path": str(unit_path),
        "message": msg,
    }


def _cmd_setup(args) -> int:
    """Start the local server and open the browser Setup Wizard automatically."""
    import uvicorn

    url = f"http://127.0.0.1:{args.port}/"
    app = create_app(config_dir=Path(args.config_dir), kb_root=KB_ROOT)
    config = uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="info", proxy_headers=False)
    server = uvicorn.Server(config)

    def _open_when_ready():
        for _ in range(50):
            if server.started:
                break
            time.sleep(0.1)
        print(f"\nKB Harness Setup Wizard ready at: {url}\n")
        if not args.no_browser:
            webbrowser.open(url)

    threading.Thread(target=_open_when_ready, daemon=True).start()
    server.run()
    return 0


def _cmd_init(args) -> int:
    cfg = HarnessConfig(config_dir=Path(args.config_dir), kb_root=KB_ROOT)
    pw = args.password
    if not pw:
        pw = getpass.getpass("Set KB Harness password (min 8 chars): ")
        pw2 = getpass.getpass("Confirm password: ")
        if pw != pw2:
            print("error: passwords did not match.", file=sys.stderr)
            return 1
    pw_hash, salt = hash_password(pw)
    cfg.data["auth"]["password_hash"] = pw_hash
    cfg.data["auth"]["password_salt"] = salt
    cfg.data["auth"]["initialized"] = True
    if args.tailscale_user:
        cfg.data["auth"]["allowed_tailscale_users"] = [u.strip() for u in args.tailscale_user if u.strip()]
    if args.enable_totp:
        sec = generate_totp_secret()
        cfg.data["auth"]["totp_secret"] = sec
        cfg.data["auth"]["totp_enabled"] = True
        print(f"TOTP Secret: {sec}")
        print(f"TOTP URI:    {totp_uri(sec)}")

    reg = AdapterRegistry()
    det = reg.detect_all()
    avail = [d["id"] for d in det if d["available"]]
    if args.adapters:
        chosen = [a.strip() for a in args.adapters.split(",") if a.strip()]
    else:
        chosen = avail or list(BUILTIN_ADAPTERS)
    cfg.data["adapters"]["configured"] = True
    cfg.data["adapters"]["enabled"] = chosen
    cfg.mark_auto_enable_seen(det)
    cfg.data["adapters"]["default_adapter"] = next((a for a in chosen if a in avail), chosen[0])
    cfg.save()
    print(f"Initialized config at {cfg.config_path}")
    print(f"Enabled adapters: {', '.join(chosen)} (detected available: {', '.join(avail) or 'none'})")
    return 0


def _cmd_serve(args) -> int:
    import uvicorn

    cfg_dir = Path(args.config_dir).expanduser().resolve()
    cfg = HarnessConfig(config_dir=cfg_dir, kb_root=KB_ROOT)
    if args.host not in ("127.0.0.1", "::1", "localhost"):
        if not cfg.data["auth"].get("initialized"):
            print("error: refusing to bind non-loopback address before auth is initialized. Run `init` first.", file=sys.stderr)
            return 1
        if not (args.tls_cert and args.tls_key):
            print("warning: binding non-loopback without --tls-cert/--tls-key; prefer 127.0.0.1 + Tailscale Serve.", file=sys.stderr)

    app = create_app(config_dir=cfg_dir, kb_root=KB_ROOT)
    kwargs = {"host": args.host, "port": args.port, "log_level": "info", "proxy_headers": False}
    if args.tls_cert and args.tls_key:
        kwargs["ssl_certfile"] = args.tls_cert
        kwargs["ssl_keyfile"] = args.tls_key

    pid_path = cfg_dir / "server.pid"
    pid_path.write_text(f"{os.getpid()}\n", encoding="utf-8")
    try:
        os.chmod(pid_path, 0o600)
    except OSError:
        pass

    server = uvicorn.Server(uvicorn.Config(app, **kwargs))
    app.state.uvicorn_server = server

    def _on_sigusr1(_signum, _frame):
        app.state.restart_requested = True
        server.should_exit = True

    if hasattr(signal, "SIGUSR1"):
        signal.signal(signal.SIGUSR1, _on_sigusr1)

    try:
        server.run()
    finally:
        if not app.state.restart_requested:
            try:
                if pid_path.is_file() and pid_path.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    pid_path.unlink()
            except OSError:
                pass

    if app.state.restart_requested:
        _announce_restart(cfg_dir)
        os.execv(sys.executable, [sys.executable, "-m", "core.harness.server", *sys.argv[1:]])
    return 0


def _announce_restart(cfg_dir: Path) -> None:
    """Log the in-place restart, moving stdout/stderr to the harness log if they are dead.

    A server started from an agent's shell or a since-closed terminal inherits a pipe or TTY
    that later goes away. Writing to it raises BrokenPipeError (or EIO), which used to kill
    the restart just before `execv`; the re-executed process would also inherit the dead fds.
    """
    msg = "KB Harness restarting in-place..."
    try:
        print(msg, flush=True)
        return
    except (OSError, ValueError):
        pass
    try:
        log_dir = cfg_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(log_dir / "harness.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.dup2(fd, 1)
        os.dup2(fd, 2)
        os.close(fd)
        os.write(1, (msg + " (previous stdout/stderr were closed; now logging here)\n").encode())
    except OSError:
        pass


def _cmd_restart(args) -> int:
    cfg_dir = Path(args.config_dir).expanduser().resolve()
    pid_path = cfg_dir / "server.pid"
    if not pid_path.is_file():
        print(f"error: no running server PID file at {pid_path}.", file=sys.stderr)
        return 1
    try:
        pid = int(pid_path.read_text(encoding="utf-8").strip())
    except ValueError:
        print(f"error: invalid PID in {pid_path}.", file=sys.stderr)
        return 1
    delay = max(0.0, float(args.delay or 0.0))
    if delay > 0:
        subprocess.Popen(
            [sys.executable, "-c", f"import os, signal, time; time.sleep({delay!r}); os.kill({pid}, signal.SIGUSR1)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        print(f"Scheduled graceful restart of KB Harness (PID {pid}) in {delay:.1f}s.")
        return 0
    try:
        os.kill(pid, signal.SIGUSR1)
    except ProcessLookupError:
        print(f"error: process {pid} is not running.", file=sys.stderr)
        return 1
    print(f"Sent graceful restart signal (SIGUSR1) to KB Harness (PID {pid}).")
    return 0


def _cmd_passwd(args) -> int:
    """Change only the login password (adapters, 2FA and settings untouched), then restart the
    running server so it picks the new one up: it holds the config in memory and saves it whole,
    so without a restart it could write the old password back."""
    cfg_dir = Path(args.config_dir).expanduser().resolve()
    cfg = HarnessConfig(config_dir=cfg_dir, kb_root=KB_ROOT)
    if not cfg.data.get("auth", {}).get("initialized"):
        print("error: the harness isn't set up yet; run `setup` or `init` instead.", file=sys.stderr)
        return 1
    pw = getpass.getpass("New KB// harness password (min 8 chars): ")
    if len(pw) < 8:
        print("error: use at least 8 characters.", file=sys.stderr)
        return 1
    if getpass.getpass("Confirm new password: ") != pw:
        print("error: passwords did not match.", file=sys.stderr)
        return 1
    pid_path = cfg_dir / "server.pid"
    pid = None
    if pid_path.is_file():
        try:
            pid = int(pid_path.read_text(encoding="utf-8").strip())
            os.kill(pid, 0)
        except (ValueError, ProcessLookupError, PermissionError):
            pid = None
    for attempt in range(3):
        cfg = HarnessConfig(config_dir=cfg_dir, kb_root=KB_ROOT)
        pw_hash, salt = hash_password(pw)
        cfg.data["auth"]["password_hash"] = pw_hash
        cfg.data["auth"]["password_salt"] = salt
        if args.sign_out_all:
            cfg.data["auth"]["token_version"] = int(cfg.data["auth"].get("token_version", 0)) + 1
        cfg.save()
        if pid is None:
            print("Password changed. The server isn't running; it will use the new password when started.")
            return 0
        os.kill(pid, signal.SIGUSR1)
        time.sleep(4)
        check = HarnessConfig(config_dir=cfg_dir, kb_root=KB_ROOT).data["auth"]
        if verify_password(pw, check.get("password_hash", ""), check.get("password_salt", "")):
            print("Password changed and the server restarted" + (" (all devices signed out)." if args.sign_out_all else "."))
            return 0
    print("error: the running server kept overwriting the config; stop it, run this again, then start it.", file=sys.stderr)
    return 1


def _cmd_tailscale(args) -> int:
    ts = shutil.which("tailscale")
    if not ts:
        print("error: tailscale CLI not found in PATH.", file=sys.stderr)
        return 1
    cmd = [ts, "serve", "reset"] if args.off else [ts, "serve", "--bg", f"http://127.0.0.1:{args.port}"]
    if args.dry_run:
        print("[dry-run] would run:", " ".join(cmd))
        return 0
    r = subprocess.run(cmd, text=True)
    if r.returncode == 0 and not args.off:
        subprocess.run([ts, "serve", "status"], text=True)
    return r.returncode


def _cmd_service(args) -> int:
    plat = args.platform or ("macos" if platform.system() == "Darwin" else "linux")
    py = str(KB_ROOT / ".venv" / "bin" / "python")
    cfg_dir = str(Path(args.config_dir).expanduser().resolve())
    path_env = _service_path_env()
    prog_args = [
        py, "-m", "core.harness.server",
        "--config-dir", cfg_dir,
        "serve", "--host", "127.0.0.1", "--port", str(args.port),
    ]

    if plat == "macos":
        plist_path = Path.home() / "Library" / "LaunchAgents" / "com.kb.harness.plist"
        log_dir = Path(cfg_dir) / "logs"
        args_xml = "\n".join(f"    <string>{xmlutils.escape(a)}</string>" for a in prog_args)
        content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.kb.harness</string>
  <key>WorkingDirectory</key><string>{xmlutils.escape(str(KB_ROOT))}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>{xmlutils.escape(path_env)}</string>
  </dict>
  <key>ProgramArguments</key>
  <array>
{args_xml}
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>{xmlutils.escape(str(log_dir / "harness.out.log"))}</string>
  <key>StandardErrorPath</key><string>{xmlutils.escape(str(log_dir / "harness.err.log"))}</string>
</dict>
</plist>
"""
        if not args.install or args.dry_run:
            print(f"# Target: {plist_path}\n{content}")
            return 0
        log_dir.mkdir(parents=True, exist_ok=True)
        plist_path.parent.mkdir(parents=True, exist_ok=True)
        plist_path.write_text(content, encoding="utf-8")
        print(f"Wrote {plist_path}\nLoad with: launchctl load -w {shlex.quote(str(plist_path))}")
        return 0

    unit_path = Path.home() / ".config" / "systemd" / "user" / "kb-harness.service"
    exec_line = " ".join(shlex.quote(a) for a in prog_args)
    content = f"""[Unit]
Description=KB Harness
After=network-online.target

[Service]
Type=simple
WorkingDirectory={KB_ROOT}
Environment="PATH={path_env}"
ExecStart={exec_line}
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
"""
    if not args.install or args.dry_run:
        print(f"# Target: {unit_path}\n{content}")
        return 0
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(content, encoding="utf-8")
    print(f"Wrote {unit_path}\nEnable with: systemctl --user daemon-reload && systemctl --user enable --now kb-harness.service")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KB Harness server and service CLI.")
    ap.add_argument("--config-dir", default=str(DEFAULT_CONFIG_DIR), help="Out-of-repo config directory")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_setup = sub.add_parser("setup", help="Launch the browser Setup Wizard (QR 2FA, adapters, persona, Tailscale)")
    p_setup.add_argument("--port", type=int, default=DEFAULT_PORT)
    p_setup.add_argument("--no-browser", action="store_true", help="Do not auto-open browser tab")
    p_setup.set_defaults(fn=_cmd_setup)

    p_init = sub.add_parser("init", help="Initialize auth password, optional TOTP, and adapter prefs via CLI")
    p_init.add_argument("--password", default="", help="Password (prompts interactively if omitted)")
    p_init.add_argument("--enable-totp", action="store_true")
    p_init.add_argument("--adapters", default="", help="Comma-separated adapter IDs to enable")
    p_init.add_argument("--tailscale-user", action="append", default=[], help="Allowlisted Tailscale login email (repeatable)")
    p_init.set_defaults(fn=_cmd_init)

    p_srv = sub.add_parser("serve", help="Run the FastAPI + WebSocket KB Harness server")
    p_srv.add_argument("--host", default=DEFAULT_HOST)
    p_srv.add_argument("--port", type=int, default=DEFAULT_PORT)
    p_srv.add_argument("--tls-cert", default="")
    p_srv.add_argument("--tls-key", default="")
    p_srv.set_defaults(fn=_cmd_serve)

    p_ts = sub.add_parser("tailscale", help="Configure Tailscale Serve (tailnet-only HTTPS, never Funnel)")
    p_ts.add_argument("--port", type=int, default=DEFAULT_PORT)
    p_ts.add_argument("--off", action="store_true", help="Reset Tailscale Serve")
    p_ts.add_argument("--dry-run", action="store_true")
    p_ts.set_defaults(fn=_cmd_tailscale)

    p_svc = sub.add_parser("service", help="Generate or install macOS launchd / Linux systemd user unit")
    p_svc.add_argument("--platform", choices=("macos", "linux"), default="")
    p_svc.add_argument("--port", type=int, default=DEFAULT_PORT)
    p_svc.add_argument("--install", action="store_true")
    p_svc.add_argument("--dry-run", action="store_true")
    p_svc.set_defaults(fn=_cmd_service)

    p_rst = sub.add_parser("restart", help="Gracefully restart the running KB Harness server in-place")
    p_rst.add_argument("--delay", type=float, default=0.0, help="Delay seconds before signaling (useful for deferred agent self-restarts)")
    p_rst.set_defaults(fn=_cmd_restart)

    p_pw = sub.add_parser("passwd", help="Change the login password only (prompts; restarts the running server)")
    p_pw.add_argument("--sign-out-all", action="store_true", help="Also sign out every device")
    p_pw.set_defaults(fn=_cmd_passwd)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
