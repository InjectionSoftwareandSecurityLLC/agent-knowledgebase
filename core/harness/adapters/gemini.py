"""Standalone Gemini CLI (`gemini`) adapter using stream-json output.

Auto-detects `gemini` (`@google/gemini-cli`), maps Plan/Edit/Auto approval
modes, resumes sessions when supported, and enforces `PushGuardEnv`.
"""
import asyncio
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import AsyncIterator

from .base import (
    CLAIMS_SCRIPT,
    STREAM_LIMIT,
    DISK_WATCHDOG_SCRIPT,
    TOOL_GUARD_SCRIPT,
    track_process,
    BaseAdapter,
    PushGuardEnv,
    RunRequest,
    StreamEvent,
    build_effective_prompt,
    drain_stderr,
    safe_cli_token,
    watch_cancel_with_kill,
)

DEFAULT_MODELS = [
    {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro"},
    {"id": "gemini-3.5-flash", "label": "Gemini 3.5 Flash"},
    {"id": "gemini-3.1-flash-lite", "label": "Gemini 3.1 Flash Lite"},
    {"id": "auto", "label": "Auto (Gemini CLI)"},
]


def _find_binary(override: str | None = None) -> str | None:
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    found = shutil.which("gemini")
    if found:
        return found
    for c in (
        Path("/opt/homebrew/bin/gemini"),
        Path("/usr/local/bin/gemini"),
        Path.home() / ".local" / "bin" / "gemini",
    ):
        if c.is_file() and os.access(str(c), os.X_OK):
            return str(c)
    return None


GEMINI_USER_SETTINGS = Path.home() / ".gemini" / "settings.json"
CLAIMS_HOOK_NAME = "kb-parallel-claims"
TOOL_GUARD_HOOK_NAME = "kb-tool-guard"
DISK_HOOK_NAME = "kb-disk-watchdog"


def ensure_claims_hook(settings_path: Path = GEMINI_USER_SETTINGS) -> str:
    """Make sure Gemini CLI's user settings carry the KB BeforeTool hooks (claims, tool guard, disk watchdog).

    Gemini CLI only honours a per-run settings file from a root-owned folder, so the hooks live
    in ~/.gemini/settings.json under fixed names. The first two are inert outside the harness
    (claims.py requires KB_PARALLEL_DIR; tool_guard.py requires KB_HARNESS_KB_ROOT); the disk
    watchdog also covers Gemini in a plain terminal, because a full disk stops everyone. Merges into an existing
    file and never rewrites one it can't parse. Returns a warning for the chat, or "" on success."""
    import sys
    claims_cmd = f"{shlex.quote(sys.executable)} -I {shlex.quote(CLAIMS_SCRIPT)} hook"
    guard_cmd = f"{shlex.quote(sys.executable)} -I {shlex.quote(TOOL_GUARD_SCRIPT)} hook"
    disk_cmd = f"{shlex.quote(sys.executable)} -I {shlex.quote(DISK_WATCHDOG_SCRIPT)} hook"
    data: dict = {}
    if settings_path.exists():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8") or "{}")
        except (OSError, ValueError):
            return (f"Parallel chats: couldn't add the edit hook to {settings_path} (not plain JSON), "
                    "so Gemini's edits are only watched, not stopped, when another chat holds a file.")
        if not isinstance(data, dict):
            return f"Parallel chats: {settings_path} isn't a JSON object; Gemini's edits are only watched."
    groups = data.setdefault("hooks", {}).setdefault("BeforeTool", [])
    desired = [
        (CLAIMS_HOOK_NAME, {
            "matcher": "write_file|replace",
            "hooks": [{"type": "command", "name": CLAIMS_HOOK_NAME, "command": claims_cmd, "timeout": 200000,
                       "description": "KB harness parallel chats: claim a file before editing it (no-op outside the harness)"}],
        }),
        (TOOL_GUARD_HOOK_NAME, {
            "matcher": "grep|glob|find|search_file_content|list_directory|run_shell_command",
            "hooks": [{"type": "command", "name": TOOL_GUARD_HOOK_NAME, "command": guard_cmd, "timeout": 30000,
                       "description": "KB harness tool guard: redirect raw wiki/skills sweeps to kb-tool (no-op outside the harness)"}],
        }),
        (DISK_HOOK_NAME, {
            "matcher": ".*",
            "hooks": [{"type": "command", "name": DISK_HOOK_NAME, "command": disk_cmd, "timeout": 30000,
                       "description": "KB disk watchdog: when free space falls below the floor, only checks and approved cleanup run"}],
        }),
    ]
    changed = False
    for hname, entry in desired:
        existing = None
        for g in groups:
            if any(h.get("name") == hname for h in (g.get("hooks") or []) if isinstance(h, dict)):
                existing = g
                break
        if existing == entry:
            continue
        if existing is not None:
            groups.remove(existing)
        groups.append(entry)
        changed = True
    if not changed:
        return ""
    try:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = settings_path.with_suffix(".json.kbtmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, settings_path)
    except OSError as exc:
        return f"Parallel chats: couldn't write {settings_path} ({exc}); Gemini's edits are only watched."
    return ""


class GeminiAdapter(BaseAdapter):
    id = "gemini"
    display_name = "Gemini CLI (gemini)"
    description = "Google Gemini CLI — standalone terminal agent loading ~/.gemini/GEMINI.md and skills."

    def detect(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        if not binary:
            return {"available": False, "binary": None, "version": "", "models": DEFAULT_MODELS}
        ver = "installed"
        try:
            r = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0 and r.stdout.strip():
                ver = r.stdout.strip().splitlines()[0]
        except Exception:
            pass
        models = list(DEFAULT_MODELS)
        try:
            lm = subprocess.run([binary, "--list-models"], capture_output=True, text=True, timeout=8)
            if lm.returncode == 0 and lm.stdout.strip():
                parsed = []
                for ln in lm.stdout.splitlines():
                    s = ln.strip()
                    if not s or s.startswith("Available") or s.startswith("Description:") or s.startswith("Context limit:"):
                        continue
                    # Lines look like: "gemini-2.5-pro (gemini-2.5-pro)" or "auto (Auto)"
                    if "(" in s and s.endswith(")"):
                        mid = s.split("(", 1)[0].strip()
                        lbl = s.split("(", 1)[1][:-1].strip() or mid
                        if mid and " " not in mid:
                            parsed.append({"id": mid, "label": lbl})
                if parsed:
                    models = parsed
        except Exception:
            pass
        return {"available": True, "binary": binary, "version": ver, "models": models}

    def get_quota(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        if not binary:
            return {"adapter": self.id, "source": "unavailable", "auth_ready": False, "buckets": [], "model_quota": {}}

        # Check real Gemini CLI auth sources (settings.json selected auth type or env vars).
        settings_path = Path.home() / ".gemini" / "settings.json"
        selected_auth = ""
        if settings_path.is_file():
            try:
                cfg = json.loads(settings_path.read_text(encoding="utf-8"))
                selected_auth = str(
                    ((cfg.get("security") or {}).get("auth") or {}).get("selectedType")
                    or cfg.get("selectedAuthType")
                    or ""
                ).strip()
            except Exception:
                pass

        has_key = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        has_vertex = bool(os.environ.get("GOOGLE_GENAI_USE_VERTEXAI") or os.environ.get("GOOGLE_GENAI_USE_GCA"))
        has_oauth_creds = (Path.home() / ".gemini" / "oauth_creds.json").is_file()
        has_oauth = bool(selected_auth and "oauth" in selected_auth.lower() and has_oauth_creds)

        auth_ready = has_key or has_vertex or bool(selected_auth)
        if not auth_ready:
            plan = "Not configured"
            st = "unauthenticated"
            auth_err = "Run `gemini` to set an auth method in ~/.gemini/settings.json, or set GEMINI_API_KEY."
            buckets = [{
                "id": "gemini-cli",
                "group": "Gemini CLI",
                "label": "Gemini CLI · not configured",
                "window": "auth",
                "remaining": None,
                "reset_time": None,
                "reset_eta": "",
                "reset_when": "",
                "status": "unauthenticated",
                "description": auth_err,
            }]
        elif has_key and not has_oauth:
            plan = "Gemini API Key (metered)"
            st = "metered"
            auth_err = ""
            buckets = [{
                "id": "gemini-cli",
                "group": "Gemini CLI",
                "label": "Gemini CLI · API key (pay-per-token)",
                "window": "metered",
                "remaining": None,
                "reset_time": None,
                "reset_eta": "",
                "reset_when": "",
                "status": "metered",
                "description": "Pay-per-token API key — no 5h/weekly cap; 429 rate limits tracked at runtime.",
            }]
        else:
            plan = f"Gemini CLI ({selected_auth or 'Vertex/GCA'})"
            st = "unknown"
            auth_err = ""
            buckets = [{
                "id": "gemini-cli",
                "group": "Gemini CLI",
                "label": f"{plan} · runtime tracked",
                "window": "runtime",
                "remaining": None,
                "reset_time": None,
                "reset_eta": "",
                "reset_when": "",
                "status": "unknown",
                "description": "Gemini CLI does not expose a headless usage-window API; rate limits are tracked at runtime.",
            }]

        mq = {
            m["id"]: {
                "group": "Gemini CLI",
                "remaining": None,
                "status": st,
                "note": auth_err or ("pay-per-token API" if st == "metered" else "usage not reported by CLI"),
            }
            for m in DEFAULT_MODELS
        }
        return {
            "adapter": self.id,
            "source": "auth_probe",
            "auth_ready": auth_ready,
            "auth_error": auth_err,
            "plan": plan,
            "buckets": buckets,
            "model_quota": mq,
        }

    async def stream(self, req: RunRequest, cancel_event: asyncio.Event) -> AsyncIterator[StreamEvent]:
        binary = _find_binary(req.binary_override)
        if not binary:
            yield StreamEvent(type="error", text="Gemini CLI (`gemini`) is not installed or not found.")
            return

        cmd = [binary, "-p", build_effective_prompt(req), "--output-format", "stream-json"]
        if req.model:
            cmd.extend(["-m", safe_cli_token(req.model, "model")])
        if req.mode == "auto":
            cmd.extend(["--approval-mode", "yolo"])
        elif req.mode == "edit":
            cmd.extend(["--approval-mode", "auto_edit"])
        elif req.mode == "plan":
            cmd.extend(["--approval-mode", "plan"])
        if req.backend_session_id:
            cmd.extend(["--resume", safe_cli_token(req.backend_session_id, "session_id")])

        emitted = False
        if (req.parallel_dir and req.mode != "plan") or req.kb_root:
            # Ensure BeforeTool hooks (parallel file claims + KB tool guard) are installed.
            note = ensure_claims_hook()
            if note:
                yield StreamEvent(type="status", text=note)
        async for ev in self._run(cmd, req, cancel_event, {}):
            yield ev

    async def _run(self, cmd: list[str], req: RunRequest, cancel_event: asyncio.Event, extra_env: dict) -> AsyncIterator[StreamEvent]:
        emitted = False
        with PushGuardEnv(allow_push=req.allow_push, extra_env=extra_env, req=req) as env:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=req.workspace_path,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=STREAM_LIMIT,
                env=env,
            )
            track_process(req.session_id, proc.pid)  # for the Command view
            stderr_task = asyncio.create_task(drain_stderr(proc.stderr))
            watcher = asyncio.create_task(watch_cancel_with_kill(proc, cancel_event))
            try:
                assert proc.stdout is not None
                while True:
                    line_b = await proc.stdout.readline()
                    if not line_b:
                        break
                    line = line_b.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        emitted = True
                        yield StreamEvent(type="delta", text=line + "\n")
                        continue

                    sid = obj.get("session_id") or obj.get("sessionId")
                    if isinstance(sid, str) and sid:
                        yield StreamEvent(type="session_id", text=sid)

                    otype = str(obj.get("type") or "").lower()
                    if otype in ("message", "delta") and obj.get("role", "assistant") == "assistant":
                        txt = obj.get("content") or obj.get("text") or obj.get("delta") or ""
                        if txt:
                            emitted = True
                            yield StreamEvent(type="delta", text=str(txt))
                    elif otype in ("tool_use", "tool_call"):
                        yield StreamEvent(type="tool", text=f"Running {obj.get('tool_name') or obj.get('name') or 'tool'}")
                    elif otype == "error":
                        yield StreamEvent(type="error", text=str(obj.get("message") or obj.get("error") or "Gemini CLI error"))
                    elif otype == "result":
                        u = obj.get("stats") or obj.get("usage")
                        if isinstance(u, dict) and u:
                            yield StreamEvent(type="usage", data=dict(u))
                        if not emitted:
                            txt = obj.get("response") or obj.get("text") or ""
                            if txt:
                                emitted = True
                                yield StreamEvent(type="delta", text=str(txt))

                rc = await proc.wait()
                stderr_txt = await stderr_task
                if cancel_event.is_set():
                    yield StreamEvent(type="status", text="Turn cancelled.")
                elif rc != 0 and not emitted:
                    yield StreamEvent(type="error", text=stderr_txt or f"gemini exited with status {rc}")
                yield StreamEvent(type="done", data={"exit_code": rc})
            finally:
                watcher.cancel()
                if not stderr_task.done():
                    stderr_task.cancel()
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()


ADAPTER_CLASS = GeminiAdapter
