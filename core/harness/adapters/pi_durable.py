"""Pi Durable (`pi-durable`) adapter running `@earendil-works/pi-durable` over SQLite.

Runs durable conversations, native KB tools & multi-phase `defineTask`/`defineSignal` jobs
(`core/harness/pi_durable/`), enforces KB guards + parallel claims + bash output filtering
via `ToolTask` hooks, supports mid-turn live steering (`req.control`), resolves Anthropic OAuth
from env -> `~/.pi/agent/auth.json` -> OS keystore fallback (Keychain/keyring), and reuses
live Claude 5h/weekly and GitHub Copilot quota readouts.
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
    CLAIMS_SCRIPT,
    KB_CLI_SCRIPT,
    MAX_STEP_OUTPUT,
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
    tool_step,
    track_process,
    watch_cancel_with_kill,
)

PI_DURABLE_DIR = Path(__file__).resolve().parent.parent / "pi_durable"
RUNNER_SCRIPT = PI_DURABLE_DIR / "runner.mjs"
FACTORY_DURABLE_EXT = Path(__file__).resolve().parent.parent / "factory_durable_ext.mjs"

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


def _probe_models_and_auth(node_bin: str, *, force: bool = False) -> dict:
    now = time.monotonic()
    if not force and _DETECT_CACHE["info"] is not None and (now - float(_DETECT_CACHE["ts"])) < _DETECT_CACHE_TTL:
        return dict(_DETECT_CACHE["info"])  # type: ignore[arg-type]
    env = dict(os.environ)
    env.update(_auth_env_overrides())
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
                        min_rem = min(
                            (b["remaining"] for b in cq["buckets"] if isinstance(b.get("remaining"), (int, float))),
                            default=None,
                        )
                        st = "exhausted" if (min_rem is not None and min_rem <= 0) else ("low" if (min_rem is not None and min_rem < 0.20) else "ok")
                        for m in models:
                            if m["id"].startswith("anthropic/"):
                                model_quota[m["id"]] = {
                                    "group": "Pi Durable · Anthropic",
                                    "remaining": min_rem,
                                    "status": st,
                                    "note": "shared Claude subscription window",
                                }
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

        for prov in ("google", "openai", "openrouter"):
            pinfo = auth_status.get(prov) or {}
            if not pinfo.get("ready"):
                continue
            any_ready = True
            is_key = str(pinfo.get("authType", "")).lower() == "api_key"
            st = "metered" if is_key else "unknown"
            buckets.append({
                "id": f"pi-durable-{prov}",
                "group": f"Pi Durable · {prov}",
                "label": f"{prov} · {'API key' if is_key else pinfo.get('authType', 'ready')}",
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

        sess_dir = ensure_private_dir(
            Path(os.environ.get("KB_HARNESS_CONFIG_DIR", str(DEFAULT_CONFIG_DIR))) / "pi_durable_sessions"
        )
        raw_sid = safe_cli_token(req.backend_session_id or f"kb-{req.session_id}", "session_id")
        sess_root = sess_dir.resolve()
        db_path = ""
        if raw_sid.endswith(".sqlite") and ("/" in raw_sid or "\\" in raw_sid):
            cand = Path(raw_sid).resolve()
            try:
                if os.path.commonpath([str(sess_root), str(cand)]) == str(sess_root):
                    db_path = str(cand)
            except ValueError:
                db_path = ""
        if not db_path:
            fname = re.sub(r"[^A-Za-z0-9._-]", "_", Path(raw_sid).stem or raw_sid).strip("._") or f"kb-{req.session_id}"
            db_path = str(sess_root / f"{fname}.sqlite")

        extra_env: dict[str, str] = {
            **_auth_env_overrides(),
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

        prompt = build_effective_prompt(req)
        yield StreamEvent(type="session_id", text=db_path)

        emitted_error = False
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
                await _send({"type": "abort"})

            stderr_task = asyncio.create_task(drain_stderr(proc.stderr))
            watcher = asyncio.create_task(watch_cancel_with_kill(proc, cancel_event, on_abort=_abort))

            # Optional mid-turn live steering via req.control (LiveControl.get() / close())
            steer_task: asyncio.Task | None = None
            ctrl = getattr(req, "control", None)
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
                        else:
                            txt = str(msg).strip()
                            if txt:
                                await _send({"type": "steer", "content": txt})

                if hasattr(ctrl, "get"):
                    steer_task = asyncio.create_task(_pump_steer())

            try:
                assert proc.stdin is not None and proc.stdout is not None
                await _send({
                    "type": "prompt",
                    "content": prompt,
                    "model": req.model or "anthropic/claude-sonnet-5-6",
                    "requestId": f"{req.session_id}-{int(time.time() * 1000)}",
                })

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
                        ev = tool_step(tid, tname, {}, state=ui_state)
                        out_txt = str(rec.get("output") or "")
                        if out_txt:
                            ev.data["output"] = _clip(out_txt, MAX_STEP_OUTPUT)
                        open_steps[tid] = dict(ev.data)
                        yield ev
                    elif rtype == "tool_result":
                        tid = str(rec.get("callId") or "")
                        base_data = open_steps.pop(tid, None)
                        if base_data is None:
                            base_data = tool_step(tid or f"pd-t-{step_seq + 1}", str(rec.get("name") or "tool"), {}, state="done").data
                        data = dict(base_data)
                        data["state"] = "error" if rec.get("isError") else "done"
                        out_txt = str(rec.get("output") or "")
                        if out_txt:
                            data["output"] = _clip(out_txt, MAX_STEP_OUTPUT)
                        yield StreamEvent(type="tool", text=data["label"], data=data)
                    elif rtype == "error":
                        emitted_error = True
                        yield StreamEvent(type="error", text=str(rec.get("text") or "Pi Durable error"))
                    elif rtype == "done":
                        await _send({"type": "close"})
                        break

                try:
                    proc.stdin.close()
                except Exception:
                    pass
                rc = await proc.wait()
                stderr_txt = await stderr_task
                if cancel_event.is_set():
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
