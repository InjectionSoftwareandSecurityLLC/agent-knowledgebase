"""Claude Code (`claude`) adapter using headless stream-json output.

Auto-detects `claude` in PATH or standard user locations, maps Plan/Edit/Auto
to Claude Code's `--permission-mode`, resumes sessions with `--resume`, and
applies the OS-level `PushGuardEnv`.
"""
import asyncio
import datetime as dt
import json
import sys
import shlex
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import AsyncIterator
from zoneinfo import ZoneInfo

from ..quota import EFFORT_LABELS, EFFORT_ORDER, classify_remaining, format_reset_eta, format_reset_when
from ..usage import UsageMeter, add_usage, normalize_usage
from .base import (
    AGENT_INBOX_SCRIPT,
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
    tool_result_text,
    tool_step,
    watch_cancel_with_kill,
    _clip,
    MAX_STEP_OUTPUT,
)

def _effort_variants(slug: str, name: str, section: str = "main") -> list[dict]:
    out = []
    for e in EFFORT_ORDER:
        el = EFFORT_LABELS[e]
        out.append({
            "id": f"{slug}-{e}",
            "label": f"Claude {name} ({el})",
            "short_label": f"{name} {el}",
            "effort": e,
            "section": section,
        })
    return out


DEFAULT_MODELS = (
    _effort_variants("claude-opus-5-6", "Opus 5.6")
    + _effort_variants("claude-sonnet-5-6", "Sonnet 5.6")
    + _effort_variants("claude-haiku-5-5", "Haiku 5.5")
    + _effort_variants("claude-opus-5-5", "Opus 5.5")
    + _effort_variants("claude-sonnet-5-5", "Sonnet 5.5")
)


def _turn_usage(result: dict, baseline: dict | None) -> dict:
    """This turn's tokens from the final report.

    `usage` covers this turn's main agent only. `modelUsage` includes subagents but keeps growing
    over a resumed session, so the turn is its increase since the last turn (`session_usage`).
    """
    out = normalize_usage(result.get("usage"))
    session = add_usage([
        {"input_tokens": m.get("inputTokens"), "output_tokens": m.get("outputTokens"),
         "cached_tokens": m.get("cacheReadInputTokens"), "cache_write_tokens": m.get("cacheCreationInputTokens")}
        for m in (result.get("modelUsage") or {}).values() if isinstance(m, dict)
    ])
    if session and baseline is not None:
        keys = ("input_tokens", "output_tokens", "cached_tokens")
        grown = {k: session[k] - int(baseline.get(k) or 0) for k in keys}
        if all(grown[k] >= int(out.get(k) or 0) for k in keys):
            out = normalize_usage(grown)
    if out:
        out["requests"] = int(result.get("num_turns") or 0)
        if session:
            out["session_usage"] = {k: session[k] for k in ("input_tokens", "output_tokens", "cached_tokens")}
    return out


def _alias_env() -> dict[str, str]:
    """Pin the CLI's `opus`/`sonnet`/`haiku` aliases (used by subagents) to the newest listed model.

    The aliases can lag a release: 2.1.346 mapped opus and sonnet to 5.5 with 5.6 out (2.1.357 maps both to 5.6).
    The catalog lists each family newest first. A value the user already set wins.
    """
    out: dict[str, str] = {}
    for m in _catalog_models():
        mm = re.match(r"^(claude-(opus|sonnet|haiku)-\d+(?:-\d{1,2})?)(?:-(?:low|medium|high|xhigh|max))?$", m["id"])
        if not mm or m.get("section", "main") != "main" or m.get("billing") == "usage_credits":
            continue
        key = f"ANTHROPIC_DEFAULT_{mm.group(2).upper()}_MODEL"
        if key not in os.environ:
            out.setdefault(key, mm.group(1))
    return out


def _catalog_models() -> list[dict]:
    override = os.environ.get("KB_CLAUDE_MODEL_CATALOG", "").strip()
    files: list[Path] = []
    if override:
        p = Path(override)
        if p.is_dir():
            files = sorted(p.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
        elif p.is_file():
            files = [p]
    else:
        d = Path.home() / ".claude" / "cache" / "model-catalog"
        if d.is_dir():
            files = sorted(d.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
    for p in files[:1]:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        raw = ((data.get("catalog") or {}).get("config") or {}).get("models") or []
        out: list[dict] = []
        for m in raw:
            if not isinstance(m, dict):
                continue
            mid = str(m.get("id") or "").strip()
            if not mid:
                continue
            name = str(m.get("name") or mid).strip()
            if name.lower().startswith("claude "):
                name = name[7:].strip()
            rt = m.get("runtime") or {}
            efforts = [str(e).lower() for e in (rt.get("effort_levels") or []) if str(e).lower() in EFFORT_LABELS]
            meta = {"section": str(m.get("section") or "main")}
            if m.get("billing"):
                meta["billing"] = str(m["billing"])
            badge = m.get("badge")
            if isinstance(badge, dict) and badge.get("message"):
                meta["badge"] = str(badge["message"])
            elif isinstance(badge, str) and badge:
                meta["badge"] = badge
            if not efforts:
                out.append({"id": mid, "label": f"Claude {name}", "short_label": name, **meta})
                continue
            for e in EFFORT_ORDER:
                if e not in efforts:
                    continue
                el = EFFORT_LABELS[e]
                out.append({
                    "id": f"{mid}-{e}",
                    "label": f"Claude {name} ({el})",
                    "short_label": f"{name} {el}",
                    "effort": e,
                    **meta,
                })
        if out:
            return out
    return [dict(m) for m in DEFAULT_MODELS]


def _find_binary(override: str | None = None) -> str | None:
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    found = shutil.which("claude")
    if found:
        return found
    for c in (
        Path.home() / ".local" / "bin" / "claude",
        Path.home() / ".claude" / "local" / "claude",
        Path("/opt/homebrew/bin/claude"),
        Path("/usr/local/bin/claude"),
    ):
        if c.is_file() and os.access(str(c), os.X_OK):
            return str(c)
    return None


_USAGE_LINE_RE = re.compile(
    r"^(?P<label>Current\s+(?:session|week(?:\s*\([^)]*\))?)):\s*(?P<used>\d+(?:\.\d+)?)%\s*used(?P<rest>.*)$",
    re.I | re.M,
)
_RESETS_RE = re.compile(r"resets\s+(?P<when>.+?)(?:\s*\((?P<tz>[^)]+)\))?\s*$", re.I)


def _parse_claude_reset(when_str: str, tz_name: str | None = None) -> str | None:
    """Parse Claude /usage reset phrases like 'Dec 17 at 12am' or '3:30pm' into UTC ISO-8601."""
    s = (when_str or "").strip().rstrip(".")
    if not s:
        return None
    tz: dt.tzinfo
    try:
        tz = ZoneInfo(tz_name.strip()) if tz_name else dt.datetime.now().astimezone().tzinfo or dt.timezone.utc
    except Exception:
        tz = dt.datetime.now().astimezone().tzinfo or dt.timezone.utc
    now_local = dt.datetime.now(tz)

    def _parse_clock(tok: str) -> tuple[int, int] | None:
        m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)$", tok.strip(), re.I)
        if not m:
            return None
        hh = int(m.group(1))
        mm = int(m.group(2) or 0)
        ap = m.group(3).lower()
        if ap == "pm" and hh != 12:
            hh += 12
        elif ap == "am" and hh == 12:
            hh = 0
        return hh, mm

    # Format 1: "Dec 17 at 12am" or "Dec 17, 12:00am"
    m_date = re.match(r"^([A-Za-z]{3,9})\s+(\d{1,2})(?:\s+at|\s*,)?\s+(.+)$", s, re.I)
    if m_date:
        mon_s, day_s, clk_s = m_date.group(1), m_date.group(2), m_date.group(3)
        clk = _parse_clock(clk_s)
        if clk:
            for fmt in ("%b", "%B"):
                try:
                    mon = dt.datetime.strptime(mon_s[:3] if fmt == "%b" else mon_s, fmt).month
                    cand = dt.datetime(now_local.year, mon, int(day_s), clk[0], clk[1], tzinfo=tz)
                    if cand < now_local - dt.timedelta(days=2):
                        cand = cand.replace(year=now_local.year + 1)
                    return cand.astimezone(dt.timezone.utc).isoformat()
                except ValueError:
                    continue

    # Format 2: time-only like "3:30pm" or "12am"
    clk = _parse_clock(s)
    if clk:
        cand = now_local.replace(hour=clk[0], minute=clk[1], second=0, microsecond=0)
        if cand <= now_local:
            cand += dt.timedelta(days=1)
        return cand.astimezone(dt.timezone.utc).isoformat()

    return None


def _probe_claude_usage(binary: str) -> dict | None:
    """Run zero-cost `claude -p /usage --output-format json --no-session-persistence` and parse windows."""
    try:
        r = subprocess.run(
            [binary, "-p", "/usage", "--output-format", "json", "--no-session-persistence"],
            capture_output=True,
            text=True,
            timeout=14,
            stdin=subprocess.DEVNULL,
        )
        if r.returncode != 0 or not r.stdout.strip():
            return None
        raw = r.stdout.strip()
        idx = raw.find("{")
        payload = json.loads(raw[idx:] if idx >= 0 else raw)
        text = str(payload.get("result") or "")
        if not text:
            return None
    except Exception:
        return None

    parsed: dict[str, dict] = {}
    for m in _USAGE_LINE_RE.finditer(text):
        label = m.group("label").strip()
        used_pct = max(0.0, min(100.0, float(m.group("used"))))
        rem = round(max(0.0, min(1.0, 1.0 - used_pct / 100.0)), 4)
        rest = m.group("rest") or ""
        reset_iso: str | None = None
        rm = _RESETS_RE.search(rest)
        if rm:
            reset_iso = _parse_claude_reset(rm.group("when"), rm.group("tz"))
        low = label.lower()
        key = "5h" if "session" in low else "weekly"
        if key == "weekly" and key in parsed and "all models" not in low:
            continue  # a limit for one model must not stand in for the week's
        parsed[key] = {
            "label": label,
            "used_pct": used_pct,
            "remaining": rem,
            "reset_time": reset_iso,
            "reset_eta": format_reset_eta(reset_iso),
            "reset_when": format_reset_when(reset_iso),
            "status": classify_remaining(rem),
        }
    return parsed or None


class _LiveInput:
    """The CLI's stdin during a turn: the prompt, then messages and stop requests while it works.

    The CLI runs until stdin is closed, so it is closed once the turn has ended, no subagent is still
    working and nothing waits to be sent. Closing early is safe: the CLI finishes what it has first.
    """

    def __init__(self, stdin: asyncio.StreamWriter, control) -> None:
        self._stdin = stdin
        self._control = control
        self._agents: set[str] = set()
        self._ended = False
        self._task: asyncio.Task | None = None

    def start(self, prompt: str) -> None:
        self._task = asyncio.create_task(self._pump(prompt))
        if self._control is not None:
            self._control.ready = True

    async def _send(self, obj: dict) -> None:
        self._stdin.write((json.dumps(obj) + "\n").encode())
        await self._stdin.drain()

    async def _say(self, text: str) -> None:
        await self._send({"type": "user", "parent_tool_use_id": None,
                          "message": {"role": "user", "content": [{"type": "text", "text": text}]}})

    async def _pump(self, prompt: str) -> None:
        try:
            await self._say(prompt)
            while self._control is not None:
                item = await self._control.get()
                if item.get("type") == "say":
                    self._ended = False
                    await self._say(item["text"])
                elif item.get("type") == "stop_agent":
                    await self._send({"type": "control_request", "request_id": f"stop-{item['id']}",
                                      "request": {"subtype": "stop_task", "task_id": item["id"]}})
        except (BrokenPipeError, ConnectionResetError, RuntimeError):
            self.close()  # the CLI has gone: its exit says why

    def subagent_event(self, obj: dict) -> dict | None:
        aid, kind = str(obj.get("task_id") or ""), obj.get("subtype")
        if kind == "task_started" and obj.get("task_type") == "local_agent":
            self._agents.add(aid)
            state = "running"
        elif kind == "task_notification" and aid in self._agents:
            self._agents.discard(aid)
            state = "finished" if obj.get("status") == "completed" else "stopped"
            self._close_if_done()
        else:
            return None
        return {"id": aid, "state": state, "call": str(obj.get("tool_use_id") or ""),
                "label": str(obj.get("description") or "")}

    def turn_ended(self) -> None:
        self._ended = True
        self._close_if_done()

    def _close_if_done(self) -> None:
        if self._ended and not self._agents and (self._control is None or self._control.empty()):
            self.close()

    def close(self) -> None:
        if self._control is not None:
            self._control.close()
        if self._task is not None and self._task is not asyncio.current_task():
            self._task.cancel()
        if not self._stdin.is_closing():
            self._stdin.close()


class ClaudeAdapter(BaseAdapter):
    id = "claude"
    display_name = "Claude Code (claude)"
    description = "Anthropic Claude Code CLI — streams NDJSON turns with session resume and KB CLAUDE.md/skills."
    quota_ttl = 120.0

    def detect(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        models = _catalog_models()
        if not binary:
            return {"available": False, "binary": None, "version": "", "models": models}
        ver = "installed"
        try:
            r = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0 and r.stdout.strip():
                ver = r.stdout.strip().splitlines()[0]
        except Exception:
            pass
        return {"available": True, "binary": binary, "version": ver, "models": models}

    def get_quota(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        if not binary:
            return {"adapter": self.id, "source": "unavailable", "auth_ready": False, "buckets": [], "model_quota": {}}
        models = _catalog_models()
        auth_ready = True
        plan = "Claude Code"
        auth_err = ""
        auth_method = ""
        try:
            r = subprocess.run([binary, "auth", "status"], capture_output=True, text=True, timeout=6)
            if r.returncode == 0 and r.stdout.strip():
                info = json.loads(r.stdout.strip())
                auth_ready = bool(info.get("loggedIn"))
                auth_method = str(info.get("authMethod") or "").strip().lower()
                sub = str(info.get("subscriptionType") or info.get("planTier") or "").strip()
                if sub:
                    plan = f"Claude {sub.capitalize()}"
                if not auth_ready:
                    auth_err = "Not logged in (`claude auth login`)"
        except Exception:
            pass

        if not auth_ready:
            buckets = [{
                "id": "claude-sub",
                "group": plan,
                "label": f"{plan} · not signed in",
                "window": "auth",
                "remaining": 0.0,
                "reset_time": None,
                "reset_eta": "",
                "reset_when": "",
                "status": "unauthenticated",
                "description": auth_err or "Run `claude auth login` to authenticate.",
            }]
            mq = {
                m["id"]: {"group": plan, "remaining": None, "status": "unauthenticated", "note": auth_err}
                for m in models
            }
            return {
                "adapter": self.id,
                "source": "auth_probe",
                "auth_ready": False,
                "auth_error": auth_err,
                "plan": plan,
                "buckets": buckets,
                "model_quota": mq,
            }

        # Metered API key has no subscription window
        if auth_method == "api_key":
            buckets = [{
                "id": "claude-api",
                "group": "Claude API",
                "label": "Anthropic API key · pay-per-token",
                "window": "metered",
                "remaining": None,
                "reset_time": None,
                "reset_eta": "",
                "reset_when": "",
                "status": "metered",
                "description": "Metered API billing (no 5-hour or weekly cap).",
            }]
            mq = {
                m["id"]: {
                    "group": "Claude API",
                    "remaining": None,
                    "status": "metered",
                    **({"note": "billed on usage credits"} if m.get("billing") == "usage_credits" else {}),
                }
                for m in models
            }
            return {
                "adapter": self.id,
                "source": "auth_probe",
                "auth_ready": True,
                "auth_error": "",
                "plan": "Claude API (metered)",
                "buckets": buckets,
                "model_quota": mq,
            }

        live = _probe_claude_usage(binary)
        if live:
            buckets = []
            five_h_entry = live.get("5h")
            wk_entry = live.get("weekly")
            if five_h_entry:
                buckets.append({
                    "id": "claude-5h",
                    "group": plan,
                    "label": f"{plan} · Session (5h)",
                    "window": "5h",
                    "remaining": five_h_entry["remaining"],
                    "used_pct": five_h_entry["used_pct"],
                    "reset_time": five_h_entry["reset_time"],
                    "reset_eta": five_h_entry["reset_eta"],
                    "reset_when": five_h_entry["reset_when"],
                    "status": five_h_entry["status"],
                    "description": f"{int(round(five_h_entry['used_pct']))}% used in current session window.",
                })
            if wk_entry:
                buckets.append({
                    "id": "claude-weekly",
                    "group": plan,
                    "label": f"{plan} · Weekly (all models)",
                    "window": "weekly",
                    "remaining": wk_entry["remaining"],
                    "used_pct": wk_entry["used_pct"],
                    "reset_time": wk_entry["reset_time"],
                    "reset_eta": wk_entry["reset_eta"],
                    "reset_when": wk_entry["reset_when"],
                    "status": wk_entry["status"],
                    "description": f"{int(round(wk_entry['used_pct']))}% used of weekly allowance.",
                })
            five_rem = five_h_entry["remaining"] if five_h_entry else None
            wk_rem = wk_entry["remaining"] if wk_entry else None
            cands = [
                ("weekly", wk_rem, wk_entry["reset_time"] if wk_entry else None),
                ("5h", five_rem, five_h_entry["reset_time"] if five_h_entry else None),
            ]
            valid = [c for c in cands if c[1] is not None]
            limiting_name, min_rem, limiting_reset = min(valid, key=lambda c: c[1]) if valid else ("", None, None)
            st = classify_remaining(min_rem)
            mq = {}
            for m in models:
                if m.get("billing") == "usage_credits":
                    mq[m["id"]] = {
                        "group": "Claude usage credits",
                        "remaining": None,
                        "status": "unknown",
                        "note": "billed on usage credits",
                    }
                    continue
                mq[m["id"]] = {
                    "group": plan,
                    "remaining": min_rem,
                    "five_hour": five_rem,
                    "weekly": wk_rem,
                    "limiting": limiting_name,
                    "reset_time": limiting_reset,
                    "reset_eta": format_reset_eta(limiting_reset),
                    "reset_when": format_reset_when(limiting_reset),
                    "status": st,
                }
            return {
                "adapter": self.id,
                "source": "live_cli",
                "auth_ready": True,
                "auth_error": "",
                "plan": plan,
                "buckets": buckets,
                "model_quota": mq,
            }

        # Fallback if /usage could not be parsed: report honestly as unknown
        buckets = [{
            "id": "claude-sub",
            "group": plan,
            "label": f"{plan} · usage unavailable",
            "window": "runtime",
            "remaining": None,
            "reset_time": None,
            "reset_eta": "",
            "reset_when": "",
            "status": "unknown",
            "description": "Could not read live /usage report; rate limits will still be detected at runtime.",
        }]
        mq = {
            m["id"]: (
                {"group": "Claude usage credits", "remaining": None, "status": "unknown", "note": "billed on usage credits"}
                if m.get("billing") == "usage_credits" else
                {"group": plan, "remaining": None, "status": "unknown", "note": "usage unavailable"}
            )
            for m in models
        }
        return {
            "adapter": self.id,
            "source": "auth_probe",
            "auth_ready": True,
            "auth_error": "",
            "plan": plan,
            "buckets": buckets,
            "model_quota": mq,
        }

    async def stream(self, req: RunRequest, cancel_event: asyncio.Event) -> AsyncIterator[StreamEvent]:
        binary = _find_binary(req.binary_override)
        if not binary:
            yield StreamEvent(type="error", text="Claude Code (`claude`) is not installed or not found.")
            return

        perm_map = {"plan": "plan", "edit": "acceptEdits", "auto": "bypassPermissions"}
        cmd = [
            binary,
            "-p",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--verbose",
            "--permission-mode",
            perm_map.get(req.mode, "acceptEdits"),
        ]
        if req.model:
            raw_model = safe_cli_token(req.model, "model")
            effort = None
            mm = re.match(r"^(?P<base>.+?)-(?P<effort>low|medium|high|xhigh|max)$", raw_model, re.I)
            if mm:
                raw_model, effort = mm.group("base"), mm.group("effort").lower()
            cmd.extend(["--model", raw_model])
            if effort:
                cmd.extend(["--effort", effort])
        if req.backend_session_id:
            cmd.extend(["--resume", safe_cli_token(req.backend_session_id, "session_id")])
        if os.path.realpath(req.workspace_path) != os.path.realpath(req.kb_root):
            cmd.extend(["--add-dir", req.kb_root])
        # Disk watchdog on every tool: below the floor only checks and approved cleanup run.
        disk_hook = f"{shlex.quote(sys.executable)} -I {shlex.quote(DISK_WATCHDOG_SCRIPT)} hook"
        pre_hooks: list[dict] = [{
            "matcher": "*",
            "hooks": [{"type": "command", "command": disk_hook, "timeout": 30}],
        }]
        if req.kb_root and os.path.isfile(TOOL_GUARD_SCRIPT):
            guard_hook = f"{shlex.quote(sys.executable)} -I {shlex.quote(TOOL_GUARD_SCRIPT)} hook"
            pre_hooks.append({
                "matcher": "Grep|Glob|Bash",
                "hooks": [{"type": "command", "command": guard_hook, "timeout": 30}],
            })
        if req.parallel_dir and req.mode != "plan":
            # Parallel chats: claim each file before editing it; wait, then refuse, if another chat holds it.
            hook = f"{shlex.quote(sys.executable)} -I {shlex.quote(CLAIMS_SCRIPT)} hook"
            pre_hooks.append({
                "matcher": "Edit|MultiEdit|Write|NotebookEdit",
                "hooks": [{"type": "command", "command": hook, "timeout": 200}],
            })
        hooks = {"PreToolUse": pre_hooks}
        if req.agents_dir:
            # A person's message to a subagent. The shell test keeps the usual case (none waiting) cheap.
            box = shlex.quote(os.path.join(req.agents_dir, "inbox"))
            cmd_in = (f'[ -n "$(ls -A {box} 2>/dev/null)" ] || exit 0; exec {shlex.quote(sys.executable)} -I '
                      f"{shlex.quote(AGENT_INBOX_SCRIPT)} {shlex.quote(req.agents_dir)}")
            entry = {"matcher": "*", "hooks": [{"type": "command", "command": cmd_in, "timeout": 30}]}
            pre_hooks.append(entry)
            hooks["SubagentStop"] = [entry]
        cmd.extend(["--settings", json.dumps({"hooks": hooks})])

        emitted = False
        sub_notes = 0
        open_steps: dict[str, dict] = {}
        meter = UsageMeter()  # live count; the final report replaces it
        with PushGuardEnv(allow_push=req.allow_push, extra_env=_alias_env(), req=req) as env:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=req.workspace_path,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=STREAM_LIMIT,
                env=env,
            )
            track_process(req.session_id, proc.pid)  # for the Command view
            stderr_task = asyncio.create_task(drain_stderr(proc.stderr))
            watcher = asyncio.create_task(watch_cancel_with_kill(proc, cancel_event))
            typed = _LiveInput(proc.stdin, req.control)
            typed.start(build_effective_prompt(req))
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

                    sid = obj.get("session_id")
                    if isinstance(sid, str) and sid:
                        yield StreamEvent(type="session_id", text=sid)

                    otype = obj.get("type")
                    if otype == "system" and obj.get("task_type", "local_agent") == "local_agent":
                        info = typed.subagent_event(obj)
                        if info:
                            step = open_steps.get(info["call"]) or {}
                            yield StreamEvent(type="agent", data={**info, "parent_call": step.get("parent") or "",
                                                                  "type": step.get("agent_type") or ""})
                    # Subagent traffic carries the id of the Agent/Task call that spawned it.
                    parent = obj.get("parent_tool_use_id") or ""
                    if otype == "assistant" and isinstance((obj.get("message") or {}).get("usage"), dict):
                        msg = obj["message"]
                        live = meter.add((parent, msg.get("id")), msg["usage"])
                        if live:
                            yield StreamEvent(type="usage", data=live)
                    if otype == "assistant" and parent:
                        msg = obj.get("message") or {}
                        for blk in msg.get("content") or []:
                            bt = blk.get("type")
                            if bt == "text" and blk.get("text"):
                                # A subagent's own words: keep them on its card, out of the chat.
                                sub_notes += 1
                                txt = str(blk["text"])
                                yield StreamEvent(type="tool", text=txt[:80], data={
                                    "id": f"{parent}-note-{sub_notes}", "name": "note", "label": txt.strip().splitlines()[0][:120] if txt.strip() else "note",
                                    "state": "done", "detail": "", "output": _clip(txt, MAX_STEP_OUTPUT), "parent": parent})
                            elif bt == "tool_use":
                                tid = str(blk.get("id") or f"t-{len(open_steps)}")
                                ev = tool_step(tid, str(blk.get("name") or "tool"), blk.get("input"))
                                ev.data["parent"] = parent
                                open_steps[tid] = ev.data
                                yield ev
                    elif otype == "assistant":
                        msg = obj.get("message") or {}
                        for blk in msg.get("content") or []:
                            bt = blk.get("type")
                            if bt == "text" and blk.get("text"):
                                # Separate text blocks from different assistant messages (e.g. the
                                # spoken acknowledgment before tools and the final reply after them).
                                sep = "\n\n" if emitted else ""
                                emitted = True
                                yield StreamEvent(type="delta", text=sep + str(blk["text"]))
                            elif bt == "thinking" and blk.get("thinking"):
                                yield StreamEvent(type="thinking", text=str(blk["thinking"]))
                            elif bt == "tool_use":
                                tid = str(blk.get("id") or f"t-{len(open_steps)}")
                                ev = tool_step(tid, str(blk.get("name") or "tool"), blk.get("input"))
                                open_steps[tid] = ev.data
                                yield ev
                    elif otype == "user":
                        # Tool results come back as user messages; close the matching step with its output.
                        msg = obj.get("message") or {}
                        for blk in msg.get("content") or []:
                            if not isinstance(blk, dict) or blk.get("type") != "tool_result":
                                continue
                            tid = str(blk.get("tool_use_id") or "")
                            base_data = open_steps.pop(tid, None)
                            if base_data is None:
                                continue
                            data = dict(base_data)
                            data["state"] = "error" if blk.get("is_error") else "done"
                            data["output"] = _clip(tool_result_text(blk.get("content")), MAX_STEP_OUTPUT)
                            yield StreamEvent(type="tool", text=data["label"], data=data)
                    elif otype == "result":
                        typed.turn_ended()
                        u = obj.get("usage")
                        u_out = _turn_usage(obj, req.usage_baseline) if isinstance(u, dict) and u else {}
                        if u_out:
                            yield StreamEvent(type="usage", data=u_out)
                        if obj.get("is_error"):
                            yield StreamEvent(type="error", text=str(obj.get("result") or "Claude error"))
                        elif not emitted and obj.get("result"):
                            emitted = True
                            yield StreamEvent(type="delta", text=str(obj["result"]))

                rc = await proc.wait()
                stderr_txt = await stderr_task
                if cancel_event.is_set():
                    yield StreamEvent(type="status", text="Turn cancelled.")
                elif rc != 0 and not emitted:
                    yield StreamEvent(type="error", text=stderr_txt or f"claude exited with status {rc}")
                yield StreamEvent(type="done", data={"exit_code": rc})
            finally:
                watcher.cancel()
                typed.close()
                if not stderr_task.done():
                    stderr_task.cancel()
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()


ADAPTER_CLASS = ClaudeAdapter
