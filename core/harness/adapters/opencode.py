"""OpenCode (`opencode`) adapter using JSON event output.

Auto-detects `opencode`, discovers models via `opencode models`, and runs
headless turns with `opencode run --format json`. Free Zen models work with
no login; configured providers are surfaced as-is. Push-guard env and cancel
semantics match the other harness adapters.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import AsyncIterator

from ..quota import classify_provider_error
from .base import (
    CLAIMS_SCRIPT,
    STREAM_LIMIT,
    TOOL_GUARD_SCRIPT,
    track_process,
    BaseAdapter,
    PushGuardEnv,
    RunRequest,
    StreamEvent,
    build_effective_prompt,
    MAX_STEP_OUTPUT,
    _clip,
    safe_cli_token,
    tool_step,
    watch_cancel_with_kill,
)

# Max seconds to wait with zero JSON events from `opencode run --format json` before
# treating the process as stalled/capped (OpenCode can silently spin on 429 retries).
FIRST_EVENT_IDLE_TIMEOUT = int(os.environ.get("KB_OPENCODE_FIRST_TIMEOUT", "75"))
MID_TURN_IDLE_TIMEOUT = int(os.environ.get("KB_OPENCODE_IDLE_TIMEOUT", "150"))
MAX_RETRY_EVENTS = 2

# Free Zen models whose provider keeps no data and does not train on it, per
# https://opencode.ai/docs/zen/ ("Free models" and "Privacy", read 2026-12-17).
# Other free models (e.g. Big Pickle, Iceman, Flint) "may" use prompts to improve
# the model during their free period: keep private material off them.
CLAIMS_PLUGIN = str(Path(__file__).with_name("opencode_claims_plugin.js"))
ZERO_RETENTION_FREE = ("opencode/deepseek-v4.1-flash-free", "opencode/hy4-flash-free")
DEFAULT_MODEL = ZERO_RETENTION_FREE[0]

FALLBACK_MODELS = [
    "opencode/deepseek-v4.1-flash-free",
    "opencode/hy4-flash-free",
    "opencode/big-pickle",
]

# Keep the maintainer's instructions and skills away from a run: no CLAUDE.md, no project
# AGENTS.md, and no skill list (names and descriptions alone are ~40k tokens, and some are private).
NO_RULES_ENV = {
    "OPENCODE_DISABLE_CLAUDE_CODE": "1",
    "OPENCODE_DISABLE_CLAUDE_CODE_PROMPT": "1",
    "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
}

_MODEL_CACHE: dict[str, object] = {"ts": 0.0, "models": []}
_MODEL_CACHE_TTL = 300.0


def _find_binary(override: str | None = None) -> str | None:
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    found = shutil.which("opencode") or (shutil.which("opencode.cmd") if sys.platform == "win32" else None)
    if found:
        return found
    candidates = [
        Path("/opt/homebrew/bin/opencode"),
        Path("/usr/local/bin/opencode"),
        Path.home() / ".opencode" / "bin" / "opencode",
    ]
    if sys.platform == "win32":
        candidates.extend([
            Path.home() / ".opencode" / "bin" / "opencode.exe",
            Path(os.environ.get("APPDATA", "")) / "npm" / "opencode.cmd",
        ])
    for c in candidates:
        if c.is_file() and (sys.platform == "win32" or os.access(str(c), os.X_OK)):
            return str(c)
    return None


def _model_label(model_id: str) -> str:
    if model_id in ZERO_RETENTION_FREE:
        return model_id + " · free · zero-retention"
    if model_id.startswith("opencode/") and (model_id.endswith("-free") or model_id == "opencode/big-pickle"):
        return model_id + " · free · may train on prompts"
    return model_id


def _order(models: list[dict]) -> list[dict]:
    """Zero-retention free models first, so pickers default to the private-safe choice."""
    return sorted(models, key=lambda m: (m["id"] not in ZERO_RETENTION_FREE, ZERO_RETENTION_FREE.index(m["id"]) if m["id"] in ZERO_RETENTION_FREE else 0))


def _discover_models(binary: str) -> list[dict]:
    now = time.monotonic()
    cached_ts = float(_MODEL_CACHE.get("ts") or 0.0)
    cached = _MODEL_CACHE.get("models")
    if isinstance(cached, list) and cached and (now - cached_ts) < _MODEL_CACHE_TTL:
        return list(cached)
    try:
        r = subprocess.run(
            [binary, "models"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if r.returncode == 0 and r.stdout.strip():
            models: list[dict] = []
            seen: set[str] = set()
            for ln in r.stdout.splitlines():
                mid = ln.strip()
                if not mid or "/" not in mid or mid in seen:
                    continue
                seen.add(mid)
                models.append({"id": mid, "label": _model_label(mid)})
            if models:
                models = _order(models)
                _MODEL_CACHE["ts"] = now
                _MODEL_CACHE["models"] = list(models)
                return models
    except Exception:
        pass
    return [{"id": m, "label": _model_label(m)} for m in FALLBACK_MODELS]


def _extract_error(obj: dict) -> str:
    err = obj.get("error")
    if isinstance(err, dict):
        data = err.get("data")
        if isinstance(data, dict):
            for k in ("message", "error", "name"):
                v = data.get(k)
                if isinstance(v, str) and v.strip():
                    return v.strip()
        for k in ("message", "error", "name"):
            v = err.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return json.dumps(err, ensure_ascii=False)
    if isinstance(err, str) and err.strip():
        return err.strip()
    msg = obj.get("message")
    if isinstance(msg, str) and msg.strip():
        return msg.strip()
    return "OpenCode error"


def inspect_retry_or_limit(obj: dict) -> tuple[str | None, str, int]:
    """Detect OpenCode retry/status/error events that signal a rate limit or cap.

    Returns `(kind, message, attempt)` where `kind` is `'rate_limit'`, `'overloaded'`,
    `'retry'`, or `None`.
    """
    etype = str(obj.get("type") or "").lower()
    part = obj.get("part") if isinstance(obj.get("part"), dict) else {}
    props = obj.get("properties") if isinstance(obj.get("properties"), dict) else {}
    status_obj = obj.get("status") if isinstance(obj.get("status"), dict) else (
        props.get("status") if isinstance(props.get("status"), dict) else {}
    )

    if etype == "error":
        msg = _extract_error(obj)
        return classify_provider_error(msg) or "error", msg, 0

    is_retry = (
        etype in ("retry", "session.retry")
        or str(part.get("type") or "").lower() == "retry"
        or str(status_obj.get("type") or "").lower() == "retry"
    )
    if is_retry:
        msg = ""
        for src in (status_obj, part, props, obj):
            for k in ("message", "error", "reason"):
                v = src.get(k)
                if isinstance(v, str) and v.strip():
                    msg = v.strip()
                    break
            if msg:
                break
        attempt = 1
        for src in (status_obj, part, props, obj):
            if isinstance(src.get("attempt"), int):
                attempt = max(attempt, int(src["attempt"]))
        kind = classify_provider_error(msg) if msg else None
        return kind or "retry", msg or "OpenCode retrying upstream request", attempt

    return None, "", 0


async def _watch_stderr(
    stderr: asyncio.StreamReader | None,
    limit_hit: asyncio.Event,
    limit_holder: list[str],
    max_bytes: int = 128 * 1024,
) -> str:
    """Stream stderr line-by-line so rate-limit/429 retry loops are caught immediately."""
    if stderr is None:
        return ""
    buf: list[str] = []
    total = 0
    try:
        while True:
            raw = await stderr.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            if total < max_bytes:
                buf.append(line)
                total += len(line) + 1
            kind = classify_provider_error(line)
            if kind == "rate_limit" and not limit_hit.is_set():
                limit_holder.append(line)
                limit_hit.set()
    except asyncio.CancelledError:
        pass
    except Exception:
        pass
    return "\n".join(buf)





class OpenCodeAdapter(BaseAdapter):
    id = "opencode"
    display_name = "OpenCode (opencode)"
    description = "OpenCode coding agent — free Zen models (no login) plus any configured provider, via `opencode run --format json`."

    def detect(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        if not binary:
            return {
                "available": False,
                "binary": None,
                "version": "",
                "models": [{"id": m, "label": _model_label(m)} for m in FALLBACK_MODELS],
            }
        ver = "installed"
        try:
            r = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0 and r.stdout.strip():
                ver = r.stdout.strip().splitlines()[0]
        except Exception:
            pass
        return {"available": True, "binary": binary, "version": ver, "models": _discover_models(binary)}

    def get_quota(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        if not binary:
            return {"adapter": self.id, "source": "unavailable", "auth_ready": False, "buckets": [], "model_quota": {}}
        models = _discover_models(binary)
        by_provider: dict[str, list[str]] = {}
        for m in models:
            mid = str(m.get("id") or "")
            if "/" not in mid:
                continue
            prov = mid.split("/", 1)[0]
            by_provider.setdefault(prov, []).append(mid)

        buckets: list[dict] = []
        model_quota: dict[str, dict] = {}
        for prov, mids in by_provider.items():
            if prov == "opencode":
                bucket = {
                    "id": "opencode-zen",
                    "group": "OpenCode · Zen",
                    "label": "Zen free models · no login",
                    "window": "free",
                    "remaining": None,
                    "reset_time": None,
                    "reset_eta": "",
                    "reset_when": "",
                    "status": "free",
                    "description": "Free OpenCode Zen models; rate limits tracked at runtime. Zero-retention: " + ", ".join(m.split("/", 1)[1] for m in ZERO_RETENTION_FREE) + ". Others may train on prompts — keep private material off them.",
                }
                note = "free model"  # refined per model below
                status = "free"
            else:
                bucket = {
                    "id": f"opencode-{prov}",
                    "group": f"OpenCode · {prov}",
                    "label": f"{prov} · configured",
                    "window": "runtime",
                    "remaining": None,
                    "reset_time": None,
                    "reset_eta": "",
                    "reset_when": "",
                    "status": "unknown",
                    "description": "Usage not reported by OpenCode; rate limits tracked at runtime.",
                }
                note = "usage not reported"
                status = "unknown"
            buckets.append(bucket)
            for mid in mids:
                n = note
                if prov == "opencode":
                    n = "free · zero-retention" if mid in ZERO_RETENTION_FREE else "free · may train on prompts"
                model_quota[mid] = {"group": bucket["group"], "remaining": None, "status": status, "note": n}
                if prov == "opencode" and mid not in ZERO_RETENTION_FREE:
                    model_quota[mid]["auto_eligible"] = False  # never auto-pick a model that may train on prompts

        return {
            "adapter": self.id,
            "source": "model_list",
            "auth_ready": True,
            "plan": "OpenCode",
            "buckets": buckets,
            "model_quota": model_quota,
        }

    def ping(self, model: str, binary_override: str | None = None, timeout: int = 45) -> tuple[bool, str]:
        """One tiny request to see whether a limited model answers again (the harness's recovery
        poller; no agent decides anything). Runs in an empty temp folder with the read-only plan
        agent and no project instructions. Returns (answered, error text)."""
        import tempfile
        binary = _find_binary(binary_override)
        if not binary:
            return False, "OpenCode (`opencode`) is not installed or not found."
        try:
            with tempfile.TemporaryDirectory(prefix="kb-ping-") as d:
                env = dict(os.environ, **NO_RULES_ENV, PWD=d)
                r = subprocess.run(
                    [binary, "run", "--pure", "--format", "json", "--agent", "plan", "-m", safe_cli_token(model, "model"), "Reply with just: ok"],
                    cwd=d, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
                )
        except subprocess.TimeoutExpired:
            return False, f"rate limit / stalled: no answer within {timeout}s"
        except OSError as exc:
            return False, str(exc)
        answered, err = False, ""
        for line in (r.stdout or "").splitlines():
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            et = str(obj.get("type") or "").lower()
            if et == "text":
                answered = True
            else:
                rkind, rmsg, _ = inspect_retry_or_limit(obj)
                if rkind in ("rate_limit", "overloaded", "error") and rmsg:
                    err = rmsg
        if not answered and not err:
            err = (r.stderr or "").strip()[-400:] or f"opencode exited with status {r.returncode}"
        return answered and not err, err

    async def stream(self, req: RunRequest, cancel_event: asyncio.Event) -> AsyncIterator[StreamEvent]:
        binary = _find_binary(req.binary_override)
        if not binary:
            yield StreamEvent(type="error", text="OpenCode (`opencode`) is not installed or not found.")
            return

        cmd = [binary, "run", "--format", "json"]
        # Never fall through to OpenCode's own default (may be a training-eligible free model).
        cmd.extend(["-m", safe_cli_token(req.model or DEFAULT_MODEL, "model")])
        if req.mode == "plan":
            cmd.extend(["--agent", "plan"])
        elif req.mode in ("auto", "edit"):
            # Headless run cannot answer permission prompts; --auto avoids hangs.
            cmd.append("--auto")
        if req.backend_session_id:
            cmd.extend(["--session", safe_cli_token(req.backend_session_id, "session_id")])

        prompt = build_effective_prompt(req)
        # `--` is not documented by opencode run --help; pass prompt as final
        # positional and prefix a space if it starts with '-' to avoid flag parsing.
        if prompt.startswith("-"):
            prompt = " " + prompt
        cmd.append(prompt)

        emitted = False
        last_text = ""
        seen_session = False
        # One step_finish per model request; its tokens feed the harness's per-model usage stats.
        usage = {"requests": 0, "input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0, "total_tokens": 0}
        model_used = req.model or DEFAULT_MODEL
        extra_env: dict[str, str] = {}
        if model_used.startswith("opencode/") and model_used not in ZERO_RETENTION_FREE:
            # Training-eligible free model: don't load CLAUDE.md/AGENTS.md, whose session-start
            # rule makes the agent read private KB files (state.md, tasks.md).
            extra_env = dict(NO_RULES_ENV)
            yield StreamEvent(type="status", text=f"{model_used} may train on prompts — KB instructions not loaded.")
        if (req.parallel_dir and req.mode != "plan") or req.kb_root:
            # Per-run plugin enforces parallel-chat file claims and KB tool guard before tools run.
            cfg: dict = {}
            try:
                cfg = json.loads(os.environ.get("OPENCODE_CONFIG_CONTENT") or "{}")
                if not isinstance(cfg, dict):
                    cfg = {}
            except ValueError:
                cfg = {}
            if "OPENCODE_DISABLE_CLAUDE_CODE" in extra_env:
                cfg["permission"] = {"skill": {"*": "deny"}}  # also hides skills linked outside ~/.claude
            cfg["plugin"] = list(cfg.get("plugin") or []) + [Path(CLAIMS_PLUGIN).as_uri()]
            extra_env.update({
                "OPENCODE_CONFIG_CONTENT": json.dumps(cfg),
                "KB_CLAIMS_PYTHON": sys.executable,
                "KB_CLAIMS_SCRIPT": CLAIMS_SCRIPT,
                "KB_GUARD_PYTHON": sys.executable,
                "KB_TOOL_GUARD_SCRIPT": TOOL_GUARD_SCRIPT,
            })
        with PushGuardEnv(allow_push=req.allow_push, extra_env=extra_env, req=req) as env:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=req.workspace_path,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=STREAM_LIMIT,
                env=env,
                start_new_session=True,
            )
            track_process(req.session_id, proc.pid)  # for the Command view
            stderr_limit_ev = asyncio.Event()
            stderr_limit_msg: list[str] = []
            stderr_task = asyncio.create_task(_watch_stderr(proc.stderr, stderr_limit_ev, stderr_limit_msg))
            watcher = asyncio.create_task(watch_cancel_with_kill(proc, cancel_event))
            retry_count = 0
            aborted_for_limit = False
            try:
                assert proc.stdout is not None
                while True:
                    idle_s = MID_TURN_IDLE_TIMEOUT if emitted else FIRST_EVENT_IDLE_TIMEOUT
                    read_task = asyncio.create_task(proc.stdout.readline())
                    limit_wait = asyncio.create_task(stderr_limit_ev.wait())
                    done, pending = await asyncio.wait(
                        {read_task, limit_wait},
                        timeout=idle_s,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for t in pending:
                        t.cancel()
                    if limit_wait in done and stderr_limit_ev.is_set():
                        emitted = True
                        aborted_for_limit = True
                        msg = stderr_limit_msg[0] if stderr_limit_msg else f"OpenCode ({model_used}) rate limit reached"
                        yield StreamEvent(type="error", text=msg)
                        break
                    if not done:
                        # OpenCode hung with zero stdout activity (often a silent 429 retry loop).
                        emitted = True
                        aborted_for_limit = True
                        err_hint = stderr_limit_msg[0] if stderr_limit_msg else ""
                        msg = err_hint or (
                            f"OpenCode ({model_used}) stalled for {idle_s}s with no response — "
                            "model appears capped or rate limited (usage limit)."
                        )
                        yield StreamEvent(type="error", text=msg)
                        break
                    line_b = read_task.result()
                    if not line_b:
                        break
                    line = line_b.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if not isinstance(obj, dict):
                        continue

                    sid = obj.get("sessionID") or obj.get("sessionId")
                    if isinstance(sid, str) and sid and not seen_session:
                        seen_session = True
                        yield StreamEvent(type="session_id", text=sid)

                    etype = str(obj.get("type") or "").lower()
                    part = obj.get("part") if isinstance(obj.get("part"), dict) else {}

                    rkind, rmsg, rattempt = inspect_retry_or_limit(obj)
                    if rkind == "rate_limit":
                        emitted = True
                        aborted_for_limit = True
                        yield StreamEvent(type="error", text=rmsg)
                        break
                    if rkind in ("overloaded", "retry"):
                        retry_count = max(retry_count + 1, rattempt)
                        yield StreamEvent(type="status", text=f"OpenCode retry {retry_count}: {rmsg[:180]}")
                        if retry_count >= MAX_RETRY_EVENTS:
                            emitted = True
                            aborted_for_limit = True
                            yield StreamEvent(
                                type="error",
                                text=rmsg if classify_provider_error(rmsg) else f"OpenCode ({model_used}) repeated retries ({retry_count}): {rmsg} (rate limit / capped)",
                            )
                            break
                        continue

                    if etype == "text":
                        txt = part.get("text")
                        if not isinstance(txt, str) or not txt:
                            txt = obj.get("text") if isinstance(obj.get("text"), str) else ""
                        if txt:
                            if emitted and last_text and not last_text.endswith("\n"):
                                txt = "\n\n" + txt
                            emitted = True
                            last_text = txt
                            yield StreamEvent(type="delta", text=txt)
                    elif etype == "reasoning" or part.get("type") == "reasoning":
                        txt = part.get("text")
                        if not isinstance(txt, str):
                            txt = obj.get("text") if isinstance(obj.get("text"), str) else ""
                        if txt:
                            yield StreamEvent(type="thinking", text=str(txt))
                    elif etype == "tool_use":
                        tool = str(part.get("tool") or obj.get("tool") or "tool")
                        tstate = part.get("state") if isinstance(part.get("state"), dict) else {}
                        st_raw = str(tstate.get("status") or "")
                        ev = tool_step(
                            str(part.get("callID") or part.get("id") or f"t-{tool}"),
                            tool,
                            tstate.get("input"),
                            state="error" if st_raw == "error" else ("done" if st_raw == "completed" else "active"),
                        )
                        out = tstate.get("output") if st_raw == "completed" else tstate.get("error")
                        if out:
                            ev.data["output"] = _clip(str(out), MAX_STEP_OUTPUT)
                        yield ev
                    elif etype == "step_finish" or part.get("type") == "step-finish":
                        tok = part.get("tokens") if isinstance(part.get("tokens"), dict) else {}
                        if tok:
                            def _n(v):
                                try:
                                    return int(v or 0)
                                except (TypeError, ValueError):
                                    return 0
                            usage["requests"] += 1
                            usage["input_tokens"] += _n(tok.get("input"))
                            usage["output_tokens"] += _n(tok.get("output"))
                            usage["reasoning_tokens"] += _n(tok.get("reasoning"))
                            usage["total_tokens"] += _n(tok.get("total")) or _n(tok.get("input")) + _n(tok.get("output"))
                            yield StreamEvent(type="usage", data=dict(usage))
                    elif etype == "error":
                        emitted = True
                        err_txt = _extract_error(obj)
                        yield StreamEvent(type="error", text=err_txt)
                        if classify_provider_error(err_txt):
                            aborted_for_limit = True
                            break

                if aborted_for_limit:
                    if proc.returncode is None:
                        try:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except OSError:
                            proc.kill()
                    if not stderr_task.done():
                        stderr_task.cancel()
                rc = await proc.wait()
                stderr_txt = ""
                if not aborted_for_limit:
                    try:
                        stderr_txt = await asyncio.wait_for(stderr_task, timeout=2.0)
                    except (asyncio.TimeoutError, asyncio.CancelledError):
                        stderr_task.cancel()
                if cancel_event.is_set():
                    yield StreamEvent(type="status", text="Turn cancelled.")
                elif rc != 0 and not emitted:
                    yield StreamEvent(type="error", text=stderr_txt or f"opencode exited with status {rc}")
                yield StreamEvent(type="done", data={"exit_code": rc})
            finally:
                watcher.cancel()
                if not stderr_task.done():
                    stderr_task.cancel()
                if proc.returncode is None:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError:
                        proc.kill()
                    await proc.wait()


ADAPTER_CLASS = OpenCodeAdapter
