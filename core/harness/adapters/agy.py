"""Antigravity (`agy`) adapter using non-interactive NDJSON streaming.

Discovers `~/.gemini/bin/agy` or `agy` on PATH, lists live models (Gemini 4 and
Claude 5.5) via `agy models`, and streams multi-turn sessions via
`agy -p --output-format stream-json --mode <plan|accept-edits|auto> [--resume ID]`.
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import AsyncIterator

from ..quota import classify_remaining, format_reset_eta, format_reset_when

from ..usage import UsageMeter
from .base import (
    MAX_STEP_OUTPUT,
    STREAM_LIMIT,
    _clip,
    track_process,
    BaseAdapter,
    PushGuardEnv,
    RunRequest,
    StreamEvent,
    build_effective_prompt,
    drain_stderr,
    safe_cli_token,
    tool_result_text,
    watch_cancel_with_kill,
)

FALLBACK_MODELS = [
    {"id": "gemini-4-neon-high", "label": "Gemini 4 Neon (High)"},
    {"id": "gemini-4-neon-medium", "label": "Gemini 4 Neon (Medium)"},
    {"id": "gemini-4-carbon-medium", "label": "Gemini 4 Carbon (Medium)"},
    {"id": "gemini-4-hydrogen-high", "label": "Gemini 4 Hydrogen (High)"},
    {"id": "claude-opus-5-5-high", "label": "Claude Opus 5.5 (High)"},
    {"id": "claude-sonnet-5-5-medium", "label": "Claude Sonnet 5.5 (Medium)"},
]


def _find_binary(override: str | None = None) -> str | None:
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    found = shutil.which("agy")
    if found:
        return found
    for candidate in (
        Path.home() / ".gemini" / "bin" / "agy",
        Path.home() / ".local" / "bin" / "agy",
        Path("/usr/local/bin/agy"),
        Path("/opt/homebrew/bin/agy"),
    ):
        if candidate.is_file() and os.access(str(candidate), os.X_OK):
            return str(candidate)
    return None


def _format_tool_step(tname: str, params: dict, error_obj: dict | None = None) -> tuple[str, str]:
    """Build a crisp human-readable label and expandable detail string for a tool step."""
    p = params if isinstance(params, dict) else {}
    low = tname.lower()
    path = p.get("Path") or p.get("TargetFile") or p.get("AbsolutePath") or p.get("path") or ""
    base = os.path.basename(str(path)) if path else ""

    if low in ("read_file", "view_file"):
        rng = ""
        if p.get("StartLine") or p.get("EndLine"):
            rng = f" (L{p.get('StartLine', 1)}–{p.get('EndLine', '')})"
        label = f"Read {base or 'file'}{rng}"
        detail = str(path) + rng if path else json.dumps(p, indent=2)
    elif low in ("edit_file", "replace_file_content", "multi_replace_file_content"):
        label = f"Edit {base or 'file'}"
        detail = str(path) if path else json.dumps(p, indent=2)
    elif low in ("write_file", "write_to_file"):
        label = f"Write {base or 'file'}"
        detail = str(path) if path else json.dumps(p, indent=2)
    elif low == "run_command":
        summary = p.get("toolSummary") or ""
        cmd = str(p.get("CommandLine") or "")
        short = summary or (cmd.splitlines()[0][:68] if cmd else "shell command")
        label = f"Run: {short}"
        detail = cmd or summary
    elif low == "grep_search":
        q = p.get("Query") or ""
        label = f"Search: {str(q)[:50]}"
        detail = f"Query: {q}\nPath: {p.get('SearchPath', '')}"
    elif low == "find_by_name":
        pat = p.get("Pattern") or ""
        label = f"Find: {str(pat)[:50]}"
        detail = f"Pattern: {pat}\nDir: {p.get('SearchDirectory', '')}"
    elif low == "invoke_subagent":
        role = p.get("Role") or p.get("TypeName") or "subagent"
        label = f"Subagent: {role}"
        detail = str(p.get("Prompt") or "")[:600]
    else:
        label = f"{tname}" + (f" {base}" if base else "")
        detail = json.dumps(p, indent=2)[:800] if p else ""

    if isinstance(error_obj, dict) and error_obj.get("message"):
        err_msg = str(error_obj["message"]).strip()
        detail = (detail + "\n\nError:\n" + err_msg).strip() if detail else err_msg
    return label, detail


def _extract_stream_text(obj: dict) -> list[StreamEvent]:
    events: list[StreamEvent] = []
    # Capture conversation / session ID across top-level or nested init/step_update/result dicts.
    nested_res = obj.get("result") if isinstance(obj.get("result"), dict) else {}
    nested_step = obj.get("step_update") if isinstance(obj.get("step_update"), dict) else {}
    conv_id = (
        obj.get("conversation_id")
        or obj.get("conversationId")
        or obj.get("session_id")
        or obj.get("sessionId")
        or nested_res.get("conversation_id")
        or nested_step.get("conversation_id")
    )
    if isinstance(conv_id, str) and conv_id:
        events.append(StreamEvent(type="session_id", text=conv_id))

    etype = str(obj.get("event") or obj.get("type") or "").lower()
    if etype in ("error", "failure") or obj.get("is_error"):
        msg = obj.get("error") or nested_res.get("error") or obj.get("message") or json.dumps(obj)
        events.append(StreamEvent(type="error", text=str(msg)))
        return events

    # Antigravity `agy --output-format stream-json` native event shapes:
    if etype == "step_update" and nested_step:
        stype = str(nested_step.get("step_type") or "").lower()
        state_raw = str(nested_step.get("state") or "").upper()
        step_idx = nested_step.get("step_index")
        dur = nested_step.get("duration_seconds")
        usage = nested_step.get("usage")
        if isinstance(usage, dict) and usage:
            # One step's own tokens, not the turn's: stream() adds the steps up.
            events.append(StreamEvent(type="usage", data=dict(usage, step_index=step_idx)))

        if stype == "tool":
            tinfo = nested_step.get("tool_info") if isinstance(nested_step.get("tool_info"), dict) else {}
            tname = nested_step.get("tool_name") or tinfo.get("name") or "tool"
            params = tinfo.get("parameters") if isinstance(tinfo.get("parameters"), dict) else {}
            err_obj = tinfo.get("error") if isinstance(tinfo.get("error"), dict) else None

            if tname == "update_steps" and isinstance(params.get("steps"), list):
                events.append(StreamEvent(type="checklist", data={"steps": params["steps"]}))
                return events
            if tname == "update_focus" and params.get("focus"):
                events.append(StreamEvent(type="status", text=str(params["focus"])))
                return events

            label, detail = _format_tool_step(tname, params, err_obj)
            st_norm = "error" if state_raw == "ERROR" else ("done" if state_raw == "DONE" else "active")
            step_data = {
                "id": f"step-{step_idx}" if step_idx is not None else tname,
                "name": tname,
                "label": label,
                "state": st_norm,
                "detail": detail[:1200],
            }
            low = tname.lower()
            if low == "run_command" and params.get("CommandLine"):
                step_data["command"] = str(params["CommandLine"])
            elif low in ("read_file", "view_file", "edit_file", "write_file", "write_to_file", "replace_file_content", "multi_replace_file_content"):
                fpath = params.get("Path") or params.get("TargetFile") or params.get("AbsolutePath") or params.get("path") or ""
                if fpath:
                    step_data["path"] = str(fpath)
            raw_out = tinfo.get("output") or tinfo.get("result") or nested_step.get("output")
            if raw_out:
                out_txt = tool_result_text(raw_out) if not isinstance(raw_out, dict) else (
                    tool_result_text(raw_out.get("content"))
                    or str(raw_out.get("output") or raw_out.get("stdout") or raw_out.get("text") or "")
                )
                if out_txt:
                    step_data["output"] = _clip(out_txt, MAX_STEP_OUTPUT)
            if isinstance(dur, (int, float)):
                step_data["duration"] = round(float(dur), 2)
            events.append(StreamEvent(type="tool", text=label, data=step_data))
        elif stype == "agent_response":
            th = nested_step.get("thinking") or nested_step.get("thought") or ""
            if isinstance(th, str) and th:
                events.append(StreamEvent(type="thinking", text=th))
            txt = nested_step.get("delta") or nested_step.get("text") or nested_step.get("response") or ""
            if isinstance(txt, str) and txt:
                events.append(StreamEvent(type="delta", text=txt))
        return events

    if etype == "result" and nested_res:
        resp_txt = nested_res.get("response") or nested_res.get("text") or ""
        if isinstance(resp_txt, str) and resp_txt:
            events.append(StreamEvent(type="delta", text=resp_txt))
        denied = nested_res.get("denied_actions") or []
        if denied and not resp_txt:
            names = ", ".join(str(d.get("display_name") or d.get("action") or "tool") for d in denied if isinstance(d, dict))
            events.append(StreamEvent(
                type="error",
                text=f"Headless tool permission denied ({names}). Switch to Auto mode or allow the tool in settings.json.",
            ))
        return events

    if etype in ("tool_use", "tool_call", "tool"):
        name = obj.get("name") or obj.get("tool") or "tool"
        events.append(StreamEvent(type="tool", text=f"Running {name}", data={"name": name}))
        return events

    if etype in ("thinking", "thought", "reasoning"):
        txt = obj.get("text") or obj.get("delta") or obj.get("thinking") or ""
        if txt:
            events.append(StreamEvent(type="thinking", text=str(txt)))
        return events

    delta = obj.get("delta")
    if isinstance(delta, str) and delta:
        events.append(StreamEvent(type="delta", text=delta))
        return events
    if isinstance(delta, dict):
        t = delta.get("text") or delta.get("content") or ""
        if t:
            events.append(StreamEvent(type="delta", text=str(t)))
            return events

    msg = obj.get("message")
    if isinstance(msg, dict):
        content = msg.get("content")
        if isinstance(content, str) and content:
            events.append(StreamEvent(type="delta", text=content))
        elif isinstance(content, list):
            for blk in content:
                if not isinstance(blk, dict):
                    continue
                bt = blk.get("type")
                if bt == "text" and blk.get("text"):
                    events.append(StreamEvent(type="delta", text=str(blk["text"])))
                elif bt in ("thinking", "thought") and (blk.get("thinking") or blk.get("text")):
                    events.append(StreamEvent(type="thinking", text=str(blk.get("thinking") or blk.get("text"))))
                elif bt in ("tool_use", "toolCall"):
                    events.append(StreamEvent(type="tool", text=f"Tool: {blk.get('name', 'tool')}"))
        return events

    if etype in ("result", "final", "assistant"):
        txt = obj.get("result") or obj.get("text") or obj.get("content") or ""
        if isinstance(txt, str) and txt:
            events.append(StreamEvent(type="delta", text=txt))
    elif isinstance(obj.get("text"), str) and obj["text"]:
        events.append(StreamEvent(type="delta", text=obj["text"]))
    return events


def agy_quota_group(model_id: str) -> str:
    """Return '3p' for Claude/GPT models served via Antigravity, 'gemini' for Gemini/Orchestrator, else ''."""
    low = (model_id or "").strip().lower()
    if not low:
        return ""
    if any(tok in low for tok in ("claude", "gpt", "opus", "sonnet", "haiku", "fable", "mythos", "o1-", "o3-", "o4-")):
        return "3p"
    if "gemini" in low or "orchestrator" in low:
        return "gemini"
    return ""


def _bucket_quota_group(group_name: str, bucket_id: str = "") -> str:
    low = f"{group_name} {bucket_id}".lower()
    if any(tok in low for tok in ("claude", "gpt", "3p", "third-party", "third party")):
        return "3p"
    if "gemini" in low:
        return "gemini"
    return ""


class AgyAdapter(BaseAdapter):
    id = "agy"
    display_name = "Antigravity (agy)"
    description = "Google Antigravity CLI — drives Gemini 4 and Claude 5.5 models with native KB skills."

    def detect(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        if not binary:
            return {"available": False, "binary": None, "version": "", "models": FALLBACK_MODELS}
        models = list(FALLBACK_MODELS)
        try:
            r = subprocess.run([binary, "models"], capture_output=True, text=True, timeout=10)
            if r.returncode == 0:
                parsed = []
                for raw_ln in r.stdout.splitlines():
                    ln = raw_ln.split("\r")[-1].strip()
                    if not ln or ln.startswith("Fetching"):
                        continue
                    parts = re.split(r"\t+|\s{2,}", ln, maxsplit=1)
                    if len(parts) >= 2 and parts[0].strip():
                        parsed.append({"id": parts[0].strip(), "label": parts[1].strip()})
                if parsed:
                    models = parsed
        except Exception:
            pass
        return {"available": True, "binary": binary, "version": "installed", "models": models}

    def get_quota(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        if not binary:
            return {"adapter": self.id, "source": "unavailable", "auth_ready": False, "buckets": [], "model_quota": {}}
        try:
            r = subprocess.run([binary, "usage", "--json"], capture_output=True, text=True, timeout=12)
            if r.returncode != 0:
                return {
                    "adapter": self.id,
                    "source": "error",
                    "auth_ready": True,
                    "error": (r.stderr or r.stdout or f"agy usage exited {r.returncode}").strip()[:200],
                    "buckets": [],
                    "model_quota": {},
                }
            # Strip any spinner carriage returns before the JSON payload
            raw = r.stdout.strip()
            idx = raw.find("{")
            data = json.loads(raw[idx:] if idx >= 0 else raw)
        except Exception as exc:
            return {
                "adapter": self.id,
                "source": "error",
                "auth_ready": True,
                "error": str(exc)[:200],
                "buckets": [],
                "model_quota": {},
            }

        groups = ((data.get("command") or {}).get("data") or {}).get("groups") or []
        buckets: list[dict] = []
        group_summary: dict[str, dict] = {}

        for grp in groups:
            gname = str(grp.get("name") or "Models")
            gdesc = str(grp.get("description") or "")
            g_buckets = grp.get("buckets") or []
            qgroup = _bucket_quota_group(gname)
            five_h: float | None = None
            weekly: float | None = None
            limiting_reset: str | None = None
            limiting_win: str = ""
            min_rem: float | None = None
            g_windows: list[dict] = []

            for b in g_buckets:
                if b.get("disabled"):
                    continue
                rem_raw = b.get("remaining_fraction")
                rem = float(rem_raw) if isinstance(rem_raw, (int, float)) else None
                win = str(b.get("window") or "")
                rtime = b.get("reset_time")
                st = classify_remaining(rem)
                bid = str(b.get("id") or f"{gname}-{win}")
                bqg = qgroup or _bucket_quota_group(gname, bid)
                b_entry = {
                    "id": bid,
                    "group": gname,
                    "quota_group": bqg,
                    "label": f"{gname} · {win or b.get('name', 'window')}",
                    "window": win,
                    "remaining": rem,
                    "used_pct": round((1.0 - rem) * 100.0, 1) if rem is not None else None,
                    "reset_time": rtime,
                    "reset_eta": format_reset_eta(rtime),
                    "reset_when": format_reset_when(rtime),
                    "status": st,
                    "description": str(b.get("description") or ""),
                }
                buckets.append(b_entry)
                g_windows.append({
                    "window": win or str(b.get("name") or ""),
                    "remaining": rem,
                    "reset_time": rtime,
                    "reset_eta": b_entry["reset_eta"],
                    "reset_when": b_entry["reset_when"],
                    "status": st,
                })
                if win == "5h":
                    five_h = rem
                elif win == "weekly":
                    weekly = rem
                if rem is not None and (
                    min_rem is None
                    or rem < min_rem
                    or (rem == min_rem and win == "weekly")
                ):
                    min_rem = rem
                    limiting_reset = rtime
                    limiting_win = win

            summary_key = qgroup or gname.lower()
            group_summary[summary_key] = {
                "group": gname,
                "quota_group": qgroup,
                "description": gdesc,
                "remaining": min_rem,
                "five_hour": five_h,
                "weekly": weekly,
                "limiting": limiting_win,
                "windows": g_windows,
                "reset_time": limiting_reset,
                "reset_eta": format_reset_eta(limiting_reset),
                "reset_when": format_reset_when(limiting_reset),
                "status": classify_remaining(min_rem),
            }

        # Map each discovered model ID strictly to its matching quota group (Gemini vs 3p Claude/GPT)
        det = self.detect(override_path=override_path)
        gemini_grp = group_summary.get("gemini") or next((v for k, v in group_summary.items() if "gemini" in k), None)
        third_party_grp = group_summary.get("3p") or next(
            (v for k, v in group_summary.items() if "claude" in k or "gpt" in k or "3p" in k), None
        )
        model_quota: dict[str, dict] = {}
        for m in det.get("models") or []:
            mid = str(m.get("id") or "")
            qg = agy_quota_group(mid)
            if qg == "3p" and third_party_grp:
                model_quota[mid] = dict(third_party_grp)
            elif qg == "gemini" and gemini_grp:
                model_quota[mid] = dict(gemini_grp)

        return {
            "adapter": self.id,
            "source": "live_cli",
            "auth_ready": True,
            "plan": "Antigravity",
            "buckets": buckets,
            "model_quota": model_quota,
        }

    async def stream(self, req: RunRequest, cancel_event: asyncio.Event) -> AsyncIterator[StreamEvent]:
        binary = _find_binary(req.binary_override)
        if not binary:
            yield StreamEvent(type="error", text="Antigravity CLI (`agy`) is not installed or not found.")
            return

        mode_map = {"plan": "plan", "edit": "accept-edits", "auto": "auto"}
        agy_mode = mode_map.get(req.mode, "accept-edits")
        cmd = [binary, "--output-format", "stream-json", "--mode", agy_mode]
        # Headless print mode has no TTY to prompt for Bash/tool approvals; permit workspace
        # tools in edit/auto modes while PushGuardEnv enforces the OS-level git push guardrail.
        if req.mode in ("edit", "auto"):
            cmd.append("--dangerously-skip-permissions")
        if req.model:
            cmd.extend(["--model", safe_cli_token(req.model, "model")])
        if req.backend_session_id:
            cmd.extend(["--resume", safe_cli_token(req.backend_session_id, "session_id")])
        if os.path.realpath(req.workspace_path) != os.path.realpath(req.kb_root):
            cmd.extend(["--add-dir", req.kb_root])

        cmd.append(f"-p={build_effective_prompt(req)}")

        emitted_any_text = False
        meter = UsageMeter()
        with PushGuardEnv(allow_push=req.allow_push, req=req) as env:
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
                        emitted_any_text = True
                        yield StreamEvent(type="delta", text=line + "\n")
                        continue
                    if isinstance(obj, dict):
                        ev_kind = str(obj.get("event") or obj.get("type") or "").lower()
                        for ev in _extract_stream_text(obj):
                            if ev.type == "delta":
                                if ev_kind == "result" and emitted_any_text:
                                    continue
                                emitted_any_text = True
                            elif ev.type == "usage":
                                ev.data = meter.add(ev.data.get("step_index"), ev.data)
                                if not ev.data:
                                    continue
                            yield ev
                rc = await proc.wait()
                stderr_txt = await stderr_task
                if cancel_event.is_set():
                    yield StreamEvent(type="status", text="Turn cancelled.")
                elif rc != 0 and not emitted_any_text:
                    yield StreamEvent(type="error", text=stderr_txt or f"agy exited with status {rc}")
                yield StreamEvent(type="done", data={"exit_code": rc})
            finally:
                watcher.cancel()
                if not stderr_task.done():
                    stderr_task.cancel()
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()


ADAPTER_CLASS = AgyAdapter
