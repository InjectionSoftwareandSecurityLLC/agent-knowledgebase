"""LiveKit voice worker for the KB Harness: one agent, two engines.

KB_LIVE_SERVER (set by the harness) picks the LiveKit server this worker registers on: `local`
(the server on this Mac) or `cloud` (LiveKit Cloud). The engine (the voice pipeline) is chosen per
call, from the call's dispatch metadata:
- local: Whisper speech-to-text and the macOS `say` voice.
- cloud: LiveKit's hosted speech-to-text and the maintainer's ElevenLabs voice (+ Gemini).
The worker on this Mac's server runs both pipelines, so a Cloud call whose browser can't reach
LiveKit Cloud's media falls back to this Mac's server with the same voice.

Both engines behave the same. Every spoken turn is one of:
- a chat command ("next chat", "new chat in plan mode", "switch to the shop chat"): the browser,
  which owns the chat picker, carries it out over RPC (`kb.control`) and KB Assistant confirms it;
- work for the selected harness chat (the default): sent over the harness's loopback bridge with
  the latest camera frame; KB Assistant speaks the model's acknowledgment and the closing brief, and the
  full reply lands in the chat. With no chat selected, the first such turn starts a new one;
- cloud only, when "general questions" is on: a self-contained question goes to a Gemini pipeline
  (camera, web search, page reader) instead of the chat.

Caller attributes (set by the browser): kb.session_id, kb.general ("1"), kb.say_voice,
kb.say_rate, kb.ack ("0" = no acknowledgment), kb.speak ("0" = don't read replies),
kb.progress ("1" = "still working" on long jobs).

The harness starts this worker itself (core/harness/live_api.py). By hand:
    KB_LIVE_SERVER=local .venv/bin/python -m core.harness.livekit_agent.agent dev
"""
import asyncio
import json
import logging
import os
import random
import time

os.environ.setdefault("TQDM_DISABLE", "1")

from livekit import agents, rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    FlushSentinel,
    TurnHandlingOptions,
    function_tool,
    get_job_context,
    inference,
    llm,
    tokenize,
    tts,
)

from . import general_route, history
from .chat_bridge import (
    cancel_chat,
    colab_gpu,
    fire_turn,
    format_colab_reply,
    agents_command,
    format_agents_reply,
    list_chats,
    recall_memory,
    rename_chat,
    stream_turn,
    sync_voice_turn,
)
from .commands import match_chat, match_chats, parse_command
from .config import Config, load_config
from .routed_llm import BridgeLLM, RoutedLLM
from .vision import Assistant

SERVER = os.environ.get("KB_LIVE_SERVER") or os.environ.get("KB_LIVE_ENGINE") or "cloud"
if SERVER not in ("local", "cloud"):
    SERVER = "cloud"

def _prewarm(proc) -> None:
    if SERVER == "local":
        try:
            from .local_plugins import WhisperSTT

            WhisperSTT(model=load_config(engine="local").local_stt_model).preload()
        except Exception as exc:  # Whisper missing: this server still carries Cloud-voice calls
            logger.warning("Whisper not preloaded: %s", type(exc).__name__)
    # Preload MLX custom voice in a background daemon thread so worker registration is instant.
    import threading

    def _warm_custom() -> None:
        try:
            from . import custom_voice

            # Preload lightweight Apple Silicon MLX models in idle workers; PyTorch engines
            # (~3.5 GB each) load lazily inside the active call so spawning a replacement idle
            # worker never doubles RAM usage or triggers swap/OOM.
            if (
                custom_voice.is_available()
                and custom_voice.is_configured()
                and custom_voice.active_engine() in custom_voice.MLX_ENGINES
            ):
                custom_voice.preload()
                for phrase in (*ACKS, *FILLERS):
                    custom_voice.prewarm_phrase(phrase)
        except Exception as exc:
            logger.warning("Custom voice not preloaded: %s", type(exc).__name__)

    threading.Thread(target=_warm_custom, name="kb-mlx-prewarm", daemon=True).start()


# port=0: the worker's own health endpoint takes any free port (8081 may be taken).
# load_threshold=inf: a one-person worker must never refuse a call because the Mac is busy (the
# production default, 0.7 CPU, marked it "at full capacity" whenever two agents were running).
server = AgentServer(num_idle_processes=1, setup_fnc=_prewarm, port=0, load_threshold=float("inf"))
logger = logging.getLogger("kb-harness.agent")

ACKS = ("On it.", "One moment.", "Working on it.", "Let me see.")
FILLERS = ("Checking that...", "One moment.")
ACK_AFTER_SECONDS = 1.2
FILLER_AFTER_SECONDS = 1.2


class _SpokenFiller(str):
    """A latency filler that is spoken but never saved to voice history."""
# When your turn ends. LiveKit's defaults (0.5 s of silence, at most 3 s when the turn detector
# thinks you're mid-thought) split the maintainer's longer requests into two at a pause.
MAX_TOOL_STEPS = 6
ENDPOINTING = {"min_delay": 0.8, "max_delay": 6.0}
PROGRESS_AFTER_SECONDS = 90
GREETING = "KB Assistant here."
CONTROL_RPC = "kb.control"


def _last_user_text(chat_ctx) -> str:
    for item in reversed(chat_ctx.items):
        if getattr(item, "role", None) == "user":
            return (getattr(item, "text_content", "") or "").strip()
    return ""


def _last_user_item(chat_ctx):
    for item in reversed(chat_ctx.items):
        if getattr(item, "role", None) == "user":
            return item
    return None


def _chunk_text(chunk) -> str:
    if isinstance(chunk, str):
        return chunk
    delta = getattr(chunk, "delta", None)
    return (getattr(delta, "content", None) or "") if delta is not None else ""


def _caller(room: rtc.Room):
    for p in room.remote_participants.values():
        if p.kind == rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD:
            return p
    return None



def _gemini_failure_text(exc: Exception) -> str:
    text = str(exc)
    if "429" in text or "quota" in text.lower() or "RESOURCE_EXHAUSTED" in text:
        return "All free-tier Gemini models are out of requests for today. Turn General off to route straight to your chat's model instead."
    return "Gemini didn't answer just now. Try again in a moment."

class HermesAgent(Assistant):
    def __init__(self, cfg: Config, meta: dict, engine: str) -> None:
        super().__init__()
        self._cfg = cfg
        self._meta = meta
        self._engine = engine
        self._sid = str(meta.get("session_id") or "")
        self._sid_set_at = 0.0
        self._title = ""
        self._decided: tuple[str, dict] | None = None  # (text, route) for the turn in progress
        self.answer_pending = False
        self.answers = 0
        self.last_reply = ""
        self._current_user_text = ""
        self._turn_frame: bytes | None = None
        # The conversation before this call (history.py): Gemini gets it with every General turn.
        # Read once, at the start of the call; this call's own turns are already in its context.
        try:
            self._prior = history.context()
        except Exception:
            logger.exception("voice history unreadable")
            self._prior = []
        self._rec: dict | None = None  # the exchange being saved: {id, route, you, hermes}

    # ------------------------------------------------------------- timers (General tools)
    # A timer lives in the page, not in this call: a one-request call hangs up right after the
    # answer, and the page speaks the timer when it's due (and keeps it through a reload).
    async def _timer(self, payload: dict) -> dict:
        res = await self._control({"action": "timer", **payload})
        return res if isinstance(res, dict) else {"error": "rpc"}

    @function_tool
    async def set_timer(self, minutes: float, label: str = "") -> str:
        """Set a timer or reminder that KB Assistant speaks out loud when it's due, even after this
        call ends. minutes: from now (fractions allowed). label: what it's for, e.g. "pasta" or
        "call Sam". For a clock time ("remind me at 5 pm"), call now first and work out the
        minutes."""
        if not 0 < minutes <= 7 * 24 * 60:
            return "Timers run from a few seconds up to a week."
        res = await self._timer({"op": "set", "seconds": round(minutes * 60), "label": label.strip()[:80]})
        return "Couldn't set it: the page didn't answer." if res.get("error") else f"Set: {res.get('text', '')}"

    @function_tool
    async def show_on_screen(
        self, title: str, body: str = "", links: list[str] | None = None, kind: str = ""
    ) -> str:
        """Send clickable links, IP addresses, DNS/OSINT records, CVE IDs, commands, or detailed
        results directly to the user's Voice screen so they can click and copy them without you
        reading raw URLs or long lists out loud. links: optional list of http(s) URLs or
        "Label | https://..." strings. kind: optional category ("search", "osint", "code", "info").
        Use this whenever the user asks for links, URLs, IPs, or raw lookup data."""
        clean_title = " ".join((title or "").split())[:120] or "Details"
        clean_body = (body or "").strip()[:4000]
        clean_kind = (kind or "").strip().lower()[:24]
        if clean_kind not in ("search", "osint", "code", "info", "weather"):
            clean_kind = ""
        clean_links: list[dict[str, str]] = []
        for raw in (links or [])[:20]:
            item = str(raw or "").strip()
            if not item:
                continue
            if "|" in item:
                lbl, url = [p.strip() for p in item.split("|", 1)]
            else:
                lbl, url = "", item
            if url.lower().startswith(("http://", "https://")):
                clean_links.append({"label": (lbl or url)[:120], "url": url[:500]})
        if not clean_body and not clean_links:
            return "Provide body text or at least one http(s) link to show on screen."
        res = await self._control({
            "action": "show_card",
            "title": clean_title,
            "body": clean_body,
            "links": clean_links,
            "kind": clean_kind,
        })
        return "Couldn't show it: the page didn't answer." if res.get("error") else "Shown on the user's screen."

    @function_tool
    async def list_timers(self) -> str:
        """The timers and reminders that are running, with the time left on each."""
        res = await self._timer({"op": "list"})
        return "Couldn't read the timers." if res.get("error") else (res.get("text") or "No timers are running.")

    @function_tool
    async def cancel_timer(self, label: str = "") -> str:
        """Cancel a timer or reminder by its label; with no label, cancel them all."""
        res = await self._timer({"op": "cancel", "label": label.strip()})
        return "Couldn't cancel it." if res.get("error") else (res.get("text") or "Done.")

    @function_tool
    async def manage_colab_gpu(self, action: str = "status", profile: str = "", minutes: int = 0) -> str:
        """Check Google sign-in and Colab access, list configured Colab models, or start, stop,
        extend, restart, reset the SSH tunnel, or check live status of any configured Google Colab
        GPU setup.
        action: 'status', 'profiles', 'start', 'stop', 'extend', 'restart', or 'reset_tunnel'.
        profile: profile id, model alias, or GPU name (e.g. 'free', 'a100', or any custom model id).
        minutes: optional auto-stop timer minutes (for 'start' or 'extend', 1-720)."""
        act = (action or "status").strip().lower()
        if act not in ("status", "profiles", "start", "stop", "extend", "restart", "reset_tunnel", "reset-tunnel", "tunnel"):
            return "Supported Colab GPU actions are status, profiles, start, stop, extend, restart, and reset_tunnel."
        prof = (profile or "").strip().lower()
        data = await colab_gpu(self._meta.get("bridge_url", ""), act, prof, int(minutes or 0))
        return format_colab_reply(act, data, minutes=int(minutes or 0))

    @function_tool
    async def list_open_chats(self) -> str:
        """List the user's recent harness chats with their title, running status, model/adapter,
        mode, and latest brief, marking which chat is currently open on screen."""
        chats = await list_chats(self._meta.get("bridge_url", ""))
        if not chats:
            return "No harness chats exist yet."
        lines = []
        for c in chats[:15]:
            cur = " [OPEN ON SCREEN]" if c["id"] == self._sid else ""
            run = " [RUNNING]" if c.get("running") else ""
            meta = " ".join(p for p in (c.get("adapter"), c.get("mode")) if p)
            snip = c.get("last_brief") or c.get("last_user") or ""
            lines.append(f"- {c.get('title') or 'Untitled'}{cur}{run} ({meta}): {snip[:100]}")
        return "\n".join(lines)

    @function_tool
    async def send_to_chat(
        self,
        message: str,
        target_chat: str = "",
        focus: bool = False,
        interrupt: bool = False,
        queue: bool = False,
        create_new: bool = False,
        new_title: str = "",
        mode: str = "",
        adapter: str = "",
    ) -> str:
        """Send a coding/project instruction to a harness chat.
        message: the instruction for the chat.
        target_chat: name/topic of a specific chat (leave empty to use the chat currently open on screen).
        focus: True ONLY when the user explicitly asked to go to / open / switch to / show that chat.
        interrupt: True when the user explicitly asked to interrupt/force-send to a busy chat.
        queue: True when the user asked to queue the message behind a busy chat's current turn instead of interrupting.
        create_new: True ONLY when the user explicitly asked to start a new chat or confirmed creating one.
        new_title: short descriptive title for a newly created chat (e.g. 'Hack The Box Recon').
        mode: optional 'plan', 'edit', or 'auto' for a new chat.
        adapter: optional adapter id ('claude', 'gemini', 'opencode', 'pi', 'agy') for a new chat."""
        prompt = (message or "").strip()
        if not prompt:
            return "Provide a non-empty message to send to the chat."
        burl = self._meta.get("bridge_url", "")
        frame, self._turn_frame = self._turn_frame, None
        clean_mode = (mode or "").strip().lower()
        if clean_mode not in ("plan", "edit", "auto"):
            clean_mode = ""
        clean_adapter = (adapter or "").strip().lower()
        if clean_adapter not in ("claude", "gemini", "opencode", "pi", "agy", "auto"):
            clean_adapter = ""

        if create_new:
            title = " ".join((new_title or target_chat or prompt).split())[:60] or "Voice chat"
            res = await self._control({
                "action": "new",
                "title": title,
                "mode": clean_mode,
                "adapter": clean_adapter,
                "focus": bool(focus),
            })
            if res.get("error") or not res.get("session_id"):
                return "I couldn't create a new chat right now."
            sid = str(res["session_id"])
            created_title = str(res.get("title") or title)
            ev = await fire_turn(burl, sid, prompt, frame, interrupt=True)
            if ev.get("type") == "error":
                return ev.get("text") or "The harness couldn't start that turn."
            if not focus:
                await self._control({"action": "toast", "text": f"Started “{created_title}”"})
            return f"Started new chat '{created_title}' and sent your request."

        chats = await list_chats(burl)
        target_q = (target_chat or "").strip()
        # Extract any explicit "<X> chat" reference from the user's spoken utterance (e.g. "Over in
        # our integration chat, ..." or "tell my Hack the Box chat to ..."). If present and it
        # matches an existing chat, prefer it over a stale target_chat copied from prior history.
        if self._current_user_text:
            import re as _re
            explicit_m = _re.search(
                r"\b(?:over\s+in|in|to|into|on|open|go\s+to|switch\s+to|tell)\s+(?:our|my|the)\s+([a-z0-9][a-z0-9\s_-]{1,36}?)\s+chat\b",
                self._current_user_text,
                _re.I,
            )
            if explicit_m:
                cand = explicit_m.group(1).strip()
                if cand.lower() not in ("this", "current", "open", "same", "new", "other"):
                    if match_chats(cand, chats):
                        if cand.lower() != target_q.lower():
                            logger.info("send_to_chat: using explicit utterance target %r (was %r)", cand, target_q)
                        target_q = cand
        # Guardrail (Q1: current-first): never let the LLM hallucinate a switch to a different chat
        # when the user didn't actually mention that chat/topic in their utterance (e.g. they said
        # "this one got interrupted, keep trying" while another chat was open on screen).
        if target_q and self._sid and self._current_user_text:
            import re as _re
            stop = {"the", "my", "our", "a", "an", "chat", "session", "window", "tab", "one", "for", "about", "current", "open"}
            q_words = [w for w in _re.findall(r"[a-z0-9]+", target_q.lower()) if w not in stop and len(w) > 2]
            u_words = set(_re.findall(r"[a-z0-9]+", self._current_user_text.lower()))
            mentioned = any(
                any(u == w or (len(w) >= 4 and u.startswith(w)) or (len(u) >= 4 and w.startswith(u)) for u in u_words)
                for w in q_words
            )
            if not mentioned:
                logger.info("send_to_chat: ignoring unmentioned target_chat=%r; staying on open chat %s", target_q, self._sid)
                target_q = ""
                prompt = self._current_user_text
        if target_q:
            matches = match_chats(target_q, chats)
            if not matches:
                return f"NO_MATCH: No existing chat matches '{target_q}'. Ask the user if they want you to start a new chat for it?"
            if len(matches) > 1:
                names = ", ".join(f"'{m.get('title') or 'Untitled'}'" for m in matches)
                return f"AMBIGUOUS: Multiple chats match '{target_q}': {names}. Ask the user which one they mean?"
            chosen = matches[0]
            sid = str(chosen["id"])
            title = str(chosen.get("title") or "Untitled chat")
            is_bg = sid != self._sid
            if is_bg and chosen.get("running") and not interrupt and not queue:
                return (
                    f"BUSY_BACKGROUND: '{title}' is currently working on another turn. "
                    f"Ask the user whether to interrupt it or queue this after it finishes?"
                )
            ev = await fire_turn(burl, sid, prompt, frame, interrupt=(not queue and (not is_bg or interrupt)), queue=bool(queue))
            if ev.get("type") == "error":
                return ev.get("text") or f"Couldn't send that to '{title}'."
            if focus:
                await self._control({"action": "select", "session_id": sid})
                await self._control({"action": "focus", "session_id": sid})
            else:
                await self._control({"action": "toast", "text": f"Sent to “{title}”"})
            kind = ev.get("type")
            if kind == "queued":
                return f"Queued your request for '{title}' behind its current turn."
            if kind == "interrupting":
                return f"Interrupted '{title}' with your new request."
            return f"Sent to '{title}'."

        # Default: currently open chat on screen (current-first)
        # Preserve the user's verbatim words when staying on the open chat so Gemini never
        # hallucinates or rewrites their request using context from another chat.
        if self._current_user_text and not target_q:
            prompt = self._current_user_text
        if not self._sid:
            title = " ".join((new_title or prompt).split())[:60] or "Voice chat"
            res = await self._control({
                "action": "new", "title": title, "mode": clean_mode, "adapter": clean_adapter, "focus": bool(focus),
            })
            if res.get("error") or not res.get("session_id"):
                return "I couldn't start a chat right now."
            sid = str(res["session_id"])
            title = str(res.get("title") or title)
        else:
            sid = self._sid
            cur = next((c for c in chats if c["id"] == sid), None)
            title = str((cur or {}).get("title") or self._title or "the current chat")
        ev = await fire_turn(burl, sid, prompt, frame, interrupt=(not queue), queue=bool(queue))
        if ev.get("type") == "error":
            return ev.get("text") or f"Couldn't send that to '{title}'."
        if focus:
            await self._control({"action": "focus", "session_id": sid})
        else:
            await self._control({"action": "toast", "text": f"{'Queued for' if ev.get('type') == 'queued' else 'Sent to'} “{title}”"})
        if ev.get("type") == "queued":
            return f"Queued your request for '{title}' behind its current turn."
        if ev.get("type") == "interrupting":
            return f"Interrupted '{title}' with your new request."
        return f"Sent to '{title}'."

    @function_tool
    async def check_chat_status(self, target_chat: str = "") -> str:
        """Check whether a specific chat (or all running chats if target_chat is empty) is
        working or finished, and read back its latest brief."""
        chats = await list_chats(self._meta.get("bridge_url", ""))
        if not chats:
            return "You don't have any chats yet."
        q = (target_chat or "").strip()
        if q:
            matches = match_chats(q, chats)
            if not matches:
                return f"No chat matches '{q}'."
            if len(matches) > 1:
                names = ", ".join(f"'{m.get('title') or 'Untitled'}'" for m in matches)
                return f"Multiple chats match '{q}': {names}. Ask which one they mean?"
            c = matches[0]
            st_lbl = "currently working" if c.get("running") else "idle"
            brief = c.get("last_brief") or "No assistant reply yet."
            return f"'{c.get('title') or 'Untitled'}' is {st_lbl}. Latest: {brief}"
        running = [c for c in chats if c.get("running")]
        if running:
            body = "\n".join(f"- {c.get('title') or 'Untitled'} ({c.get('adapter') or 'auto'}): working" for c in running)
            await self._control({"action": "show_card", "title": f"Running Chats ({len(running)})", "body": body, "links": [], "kind": "info"})
            names = ", ".join(c.get("title") or "Untitled" for c in running[:5])
            return f"{len(running)} chat{'s are' if len(running) != 1 else ' is'} currently running: {names}."
        top = chats[:4]
        names = ", ".join(c.get("title") or "Untitled" for c in top)
        return f"No chats are running right now. Most recent: {names}."

    @function_tool
    async def stop_chat(self, target_chat: str = "") -> str:
        """Stop/cancel a running turn in the named chat (or the currently open chat if empty)."""
        burl = self._meta.get("bridge_url", "")
        chats = await list_chats(burl)
        q = (target_chat or "").strip()
        if q:
            matches = match_chats(q, chats)
            if not matches:
                return f"No chat matches '{q}'."
            if len(matches) > 1:
                names = ", ".join(f"'{m.get('title') or 'Untitled'}'" for m in matches)
                return f"Multiple chats match '{q}': {names}. Ask which one to stop?"
            sid, title = str(matches[0]["id"]), str(matches[0].get("title") or "Untitled")
        else:
            if not self._sid:
                return "No chat is currently selected."
            sid = self._sid
            cur = next((c for c in chats if c["id"] == sid), None)
            title = str((cur or {}).get("title") or "the current chat")
        res = await cancel_chat(burl, sid)
        if not res.get("ok"):
            return str(res.get("detail") or f"Couldn't stop '{title}'.")
        if res.get("cancelled"):
            return f"Stopped '{title}'."
        return f"'{title}' wasn't running."

    @function_tool
    async def focus_chat(self, target_chat: str = "") -> str:
        """Switch the harness UI to open and focus a specific chat on screen."""
        chats = await list_chats(self._meta.get("bridge_url", ""))
        q = (target_chat or "").strip()
        if not q:
            if self._sid:
                await self._control({"action": "focus", "session_id": self._sid})
                return "Focused the current chat on screen."
            return "No chat is selected to focus."
        matches = match_chats(q, chats)
        if not matches:
            return f"No chat matches '{q}'."
        if len(matches) > 1:
            names = ", ".join(f"'{m.get('title') or 'Untitled'}'" for m in matches)
            return f"Multiple chats match '{q}': {names}. Ask which one to open?"
        sid, title = str(matches[0]["id"]), str(matches[0].get("title") or "Untitled")
        await self._control({"action": "select", "session_id": sid})
        await self._control({"action": "focus", "session_id": sid})
        return f"Opened '{title}' on screen."

    @function_tool
    async def rename_open_chat(self, new_title: str, target_chat: str = "") -> str:
        """Rename/relabel a harness chat (or the currently open chat if target_chat is empty)."""
        clean = " ".join((new_title or "").split()).strip()[:80]
        if not clean:
            return "Provide a new title for the chat."
        burl = self._meta.get("bridge_url", "")
        chats = await list_chats(burl)
        q = (target_chat or "").strip()
        if q:
            matches = match_chats(q, chats)
            if not matches:
                return f"No chat matches '{q}'."
            if len(matches) > 1:
                names = ", ".join(f"'{m.get('title') or 'Untitled'}'" for m in matches)
                return f"Multiple chats match '{q}': {names}. Ask which one to rename?"
            sid = str(matches[0]["id"])
        else:
            if not self._sid:
                return "No chat is currently selected."
            sid = self._sid
        res = await rename_chat(burl, sid, clean)
        if not res.get("ok"):
            return str(res.get("detail") or "Couldn't rename that chat.")
        if sid == self._sid:
            self._title = clean
        await self._control({"action": "toast", "text": f"Renamed chat to “{clean}”"})
        return f"Renamed chat to '{clean}'."

    @function_tool
    async def list_agents(self) -> str:
        """List the agents and subagents working inside the user's harness chats, at every level,
        with what each is called and whether it is running."""
        return format_agents_reply("list", await agents_command(self._meta.get("bridge_url", ""), "list"))

    @function_tool
    async def read_agent(self, agent: str) -> str:
        """Say what one agent or subagent is doing and what it last said. `agent` is its name or part of it."""
        return format_agents_reply("show", await agents_command(self._meta.get("bridge_url", ""), "show", agent))

    @function_tool
    async def message_agent(self, agent: str, message: str) -> str:
        """Give one named agent or subagent a message from the user, in the user's own words. Use it only
        when the user asks to tell, ask or correct a particular agent; for the chat itself use send_to_chat."""
        return format_agents_reply("tell", await agents_command(self._meta.get("bridge_url", ""), "tell", agent, message))

    @function_tool
    async def stop_agent(self, agent: str) -> str:
        """Stop one named agent or subagent, leaving the rest of the chat running. Only when the user asks."""
        return format_agents_reply("stop", await agents_command(self._meta.get("bridge_url", ""), "stop", agent))

    @function_tool
    async def recall_kb_and_chats(self, query: str, scope: str = "all") -> str:
        """Search the user's shared Knowledgebase (skills & wiki) and past chat/voice history
        in harness.db (FTS5) so the voice assistant can learn from prior sessions and KB rules."""
        burl = self._meta.get("bridge_url", "")
        return await recall_memory(burl, query, scope=scope or "all", limit=5)

    # ------------------------------------------------------------- caller state
    def _attrs(self) -> dict:
        try:
            p = _caller(get_job_context().room)
        except RuntimeError:
            return {}
        return dict(p.attributes) if p else {}

    def on_attributes(self, changed: dict) -> None:
        if "kb.session_id" in changed and time.monotonic() - self._sid_set_at > 1.5:
            self._sid = changed.get("kb.session_id") or ""
            self._title = ""
            logger.info("target chat: %s (picker)", self._sid or "new")

    def _general_on(self) -> bool:
        return self._attrs().get("kb.general") == "1" and self._cfg.general_ready()

    def _unified_on(self) -> bool:
        cfg = getattr(self, "_cfg", None)
        return bool(cfg and cfg.general_ready()) and not self._general_on()

    def _flag(self, name: str, default: bool) -> bool:
        v = self._attrs().get(name)
        return default if v in (None, "") else v == "1"

    async def _control(self, payload: dict) -> dict:
        """Ask the browser to change the chat picker; returns {session_id, title} or {error}."""
        room = get_job_context().room
        p = _caller(room)
        if p is None:
            return {"error": "no caller"}
        try:
            raw = await room.local_participant.perform_rpc(
                destination_identity=p.identity, method=CONTROL_RPC,
                payload=json.dumps(payload), response_timeout=10,
            )
            res = json.loads(raw or "{}")
        except Exception as exc:  # the page closed or is too old to answer
            logger.warning("control rpc failed: %s", type(exc).__name__)
            return {"error": "rpc"}
        if res.get("session_id") is not None:
            self._sid = str(res.get("session_id") or "")
            self._title = str(res.get("title") or "")
            self._sid_set_at = time.monotonic()
        return res

    # ------------------------------------------------------------- routing
    async def _decide(self, text: str) -> dict:
        """Where this turn goes: a chat command, Gemini (General on) or the chat. Decided from the
        text and the caller's switch alone, so every step that asks gets the same answer."""
        cached = self._decided
        if cached and cached[0] == text:
            return cached[1]
        cmd = parse_command(text)
        if cmd and cmd["action"] == "open":
            hit = match_chat(cmd.get("query", ""), await list_chats(self._meta.get("bridge_url", "")))
            if hit:
                cmd = {"action": "select", "session_id": hit["id"], "query": cmd["query"]}
            elif not cmd.get("explicit"):
                cmd = None  # "switch to the next step…": words for the chat, not a chat name
        if cmd:
            route = {"kind": "command", "cmd": cmd}
        else:
            # General ON = forced Gemini scope (unless explicit "tell the chat ...").
            # General OFF = Unified KB Assistant (Gemini + multi-chat orchestrator across Local & Cloud)
            # whenever Gemini is configured; falls back to direct chat turn if no Gemini key.
            general = self._general_on()
            explicit = general_route.explicit_route(text) if general else None
            if general:
                route = {"kind": "chat" if (explicit and explicit[0] == "chat") else "general"}
            elif self._unified_on():
                route = {"kind": "unified"}
            else:
                route = {"kind": "chat"}
        route["general_on"] = self._general_on()
        self._decided = (text, route)
        return route

    async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
        # Only adds the camera frame to a Gemini turn. LiveKit can skip this hook (mid-interruption),
        # so the route itself is decided again in llm_node, never handed over from here.
        text = (new_message.text_content or "").strip()
        if (await self._decide(text))["kind"] in ("general", "unified"):
            await super().on_user_turn_completed(turn_ctx, new_message)

    async def llm_node(self, chat_ctx, tools, model_settings):
        try:
            async for chunk in self._answer(chat_ctx, tools, model_settings):
                yield chunk
        finally:
            # Once this answer has been spoken (the agent goes back to listening), the page is
            # told, so a one-request call can hang up (kb.turn_done, see kb_agent).
            self.answer_pending = True

    def _with_prior(self, chat_ctx, live_note: str = ""):
        """This call's context with the earlier conversation and optional live-chat state inserted."""
        if not self._prior and not live_note:
            return chat_ctx
        ctx = chat_ctx.copy()
        i = 0
        while i < len(ctx.items) and getattr(ctx.items[i], "role", None) in ("system", "developer"):
            i += 1
        extra = [llm.ChatMessage(role=role, content=[text]) for role, text in self._prior]
        if live_note:
            extra.insert(0, llm.ChatMessage(role="system", content=[live_note]))
        ctx.items[i:i] = extra
        return ctx

    def _save(self, turn_id: str, route: str, you: str, said: str) -> None:
        """Add what KB Assistant said to this exchange (a General answer can span several tool steps)."""
        if not turn_id or not you:
            return
        if not self._rec or self._rec["id"] != turn_id:
            self._rec = {"id": turn_id, "route": route, "you": you, "hermes": ""}
        if said.strip():
            self._rec["hermes"] = (self._rec["hermes"] + " " + said.strip()).strip()
        try:
            history.record(turn_id, you, self._rec["hermes"], route)
            if route in ("general", "command"):
                burl = self._meta.get("bridge_url", "")
                if burl:
                    asyncio.create_task(sync_voice_turn(burl, turn_id, route))
        except Exception:  # saving must never sink the spoken turn
            logger.exception("voice history not saved")

    async def _answer(self, chat_ctx, tools, model_settings):
        item = _last_user_item(chat_ctx)
        text = (getattr(item, "text_content", "") or "").strip() if item else ""
        turn_id = str(getattr(item, "id", "") or "")
        self._current_user_text = text
        route = await self._decide(text)
        self._decided = None
        logger.info("route: %s (general %s)", route["kind"] if route["kind"] != "command" else "command " + route["cmd"]["action"],
                    "on" if route.get("general_on") else "off")
        self._turn_timing(chat_ctx)
        said: list[str] = []
        try:
            async for chunk in self._route(route, chat_ctx, tools, model_settings):
                if not isinstance(chunk, _SpokenFiller):
                    said.append(_chunk_text(chunk))
                yield chunk
        finally:
            full_said = "".join(said).strip()
            if full_said:
                self.last_reply = full_said
            # Saved even when the caller cuts in (what was generated so far). "Forget" isn't saved.
            if not (route["kind"] == "command" and route["cmd"]["action"] == "forget"):
                self._save(turn_id, route["kind"], text, "".join(said))

    async def _route(self, route: dict, chat_ctx, tools, model_settings):
        if route["kind"] == "command":
            yield await self._run_command(route["cmd"])
            return
        if route["kind"] in ("general", "unified"):
            spoke = False
            live_note = ""
            if route["kind"] == "unified":
                self._turn_frame = self._take_frame_jpeg()
                chats = await list_chats(self._meta.get("bridge_url", ""))
                cur = next((c for c in chats if c["id"] == self._sid), None)
                running = [c.get("title") or "Untitled" for c in chats if c.get("running")]
                cur_desc = (
                    f"{cur.get('title')!r} (adapter={cur.get('adapter') or 'auto'}, "
                    f"running={bool(cur.get('running'))}, last_user={cur.get('last_user')!r}, "
                    f"last_brief={cur.get('last_brief')!r})"
                    if cur else "none (will create new)"
                )
                recent_titles = ", ".join(
                    f"{(c.get('title') or 'Untitled')!r}{'[OPEN]' if c['id'] == self._sid else ''}"
                    for c in chats[:10]
                )
                live_note = (
                    f"[LIVE HARNESS STATE] Mode: UNIFIED (General scope OFF). "
                    f"Open chat on screen: {cur_desc}. "
                    f"Running chats ({len(running)}): {', '.join(running[:5]) or 'none'}. "
                    f"Recent chats: {recent_titles or 'none'}."
                )
            try:
                state = self._turn_timing(chat_ctx)
                base = Agent.default.llm_node(self, self._with_prior(chat_ctx, live_note), tools, model_settings)
                async for chunk in self._first_text_with_filler(base, state):
                    if not isinstance(chunk, _SpokenFiller) and _chunk_text(chunk).strip():
                        spoke = True
                    yield chunk
            except Exception as exc:
                # Every Gemini model failed (free-tier daily quota, overload).
                logger.warning("general/unified answer failed: %s", str(exc).splitlines()[0][:300])
                if not spoke:
                    if route["kind"] == "unified":
                        # General is OFF: fall back straight to the open chat's harness model
                        # (which has its own free-tier/subscription combos like OpenCode/Agy/Claude).
                        logger.info("unified Gemini pool exhausted/failed; falling back to direct chat turn")
                        async for chunk in self._chat_turn(chat_ctx):
                            yield chunk
                    else:
                        yield _gemini_failure_text(exc)
            return
        self._turn_frame = self._take_frame_jpeg()
        async for chunk in self._chat_turn(chat_ctx):
            yield chunk

    def _turn_timing(self, chat_ctx) -> dict:
        try:
            item = _last_user_item(chat_ctx)
        except Exception:
            item = None
        if item is not None:
            key = str(getattr(item, "id", "") or getattr(item, "text_content", "") or "")
        else:
            key = ""
        state = getattr(self, "_turn_timing_state", None)
        if not isinstance(state, dict) or state.get("key") != key:
            state = {"key": key, "started": time.monotonic(), "text": False, "filler": False}
            self._turn_timing_state = state
        return state

    async def _first_text_with_filler(self, agen, state: dict):
        pending = None
        try:
            while True:
                if not state["text"] and not state["filler"]:
                    elapsed = time.monotonic() - state["started"]
                    if elapsed >= FILLER_AFTER_SECONDS:
                        state["filler"] = True
                        yield _SpokenFiller(random.choice(FILLERS))
                        yield FlushSentinel()
                        continue
                    timeout = FILLER_AFTER_SECONDS - elapsed
                else:
                    timeout = None
                if pending is None:
                    pending = asyncio.ensure_future(agen.__anext__())
                try:
                    if timeout is None:
                        chunk = await pending
                    else:
                        done, _ = await asyncio.wait({pending}, timeout=timeout)
                        if not done:
                            state["filler"] = True
                            yield _SpokenFiller(random.choice(FILLERS))
                            yield FlushSentinel()
                            continue
                        chunk = pending.result()
                except StopAsyncIteration:
                    return
                pending = None
                if _chunk_text(chunk).strip():
                    state["text"] = True
                yield chunk
        finally:
            if pending is not None and not pending.done():
                pending.cancel()
                try:
                    await pending
                except BaseException:
                    pass
            try:
                aclose = getattr(agen, "aclose", None)
                if callable(aclose):
                    await aclose()
            except Exception:
                pass

    async def _run_command(self, cmd: dict) -> str:
        action = cmd["action"]
        if action == "open":
            return f"I couldn't find a chat called {cmd.get('query', '')}."
        if action == "colab":
            op = str(cmd.get("op") or "status")
            prof = str(cmd.get("profile") or "")
            mins = int(cmd.get("minutes") or 0)
            data = await colab_gpu(self._meta.get("bridge_url", ""), op, prof, mins)
            return format_colab_reply(op, data, minutes=mins)
        if action == "forget":
            try:
                history.clear()
            except Exception:
                logger.exception("voice history not cleared")
                return "I couldn't clear the conversation just now."
            self._prior, self._rec = [], None
            try:
                await self.update_chat_ctx(llm.ChatContext.empty())
            except Exception:  # this call keeps its context; later calls start fresh anyway
                logger.warning("call context not cleared")
            await self._control({"action": "history_cleared"})
            return "Done. I've forgotten our conversation."
        if action == "select":
            res = await self._control({"action": "select", "session_id": cmd["session_id"]})
        elif action in ("general_on", "general_off"):
            if action == "general_on" and not self._cfg.general_ready():
                return "General scope needs a Gemini key first."
            res = await self._control({"action": action})
            if not res.get("error"):
                return "General scope is on — staying in Gemini." if action == "general_on" else "General scope is off — unified mode across Gemini and your chats."
        else:
            res = await self._control(cmd)
        if res.get("error"):
            return "I couldn't change the chat from here. Use the picker on screen."
        title = res.get("title") or "the new chat"
        if action == "new":
            return f"New chat started{', in ' + cmd['mode'] + ' mode' if cmd.get('mode') else ''}."
        if action == "which":
            return f"You're in {title}." if res.get("session_id") else "No chat yet. Your next request starts a new one."
        return f"Now in {title}." if res.get("session_id") else "Back to a new chat."

    async def _chat_turn(self, chat_ctx):
        text = _last_user_text(chat_ctx)
        frame, self._turn_frame = self._turn_frame, None
        if not text:
            return
        if not self._sid:
            res = await self._control({"action": "new"})
            if not self._sid:
                yield "I couldn't start a chat. Pick one on screen."
                return
            logger.info("started a new chat for this turn")
        else:
            # Focus the chat window in parallel; never hold up the bridge turn for the RPC.
            self._focus_task = asyncio.create_task(
                self._control({"action": "focus", "session_id": self._sid})
            )

            def _focus_failed(task):
                if not task.cancelled() and task.exception() is not None:
                    logger.warning("chat focus failed: %s", task.exception())

            self._focus_task.add_done_callback(_focus_failed)
        logger.info("chat turn -> %s", self._sid)
        ack_on = self._flag("kb.ack", True)
        speak_on = self._flag("kb.speak", True)
        progress_on = self._flag("kb.progress", True)

        queue: asyncio.Queue = asyncio.Queue()

        async def pump() -> None:
            try:
                async for event in stream_turn(self._meta.get("bridge_url", ""), self._sid, text, frame):
                    await queue.put(event)
            except Exception:  # network trouble: say so rather than hang
                await queue.put({"type": "error", "text": "I lost the connection to the harness."})
            finally:
                await queue.put(None)

        task = asyncio.create_task(pump())
        acked = not ack_on
        last_spoke = time.monotonic()
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=None if acked else ACK_AFTER_SECONDS)
                except asyncio.TimeoutError:
                    yield random.choice(ACKS)
                    yield FlushSentinel()
                    acked, last_spoke = True, time.monotonic()
                    continue
                if event is None:
                    break
                kind, said = event.get("type"), (event.get("text") or "").strip()
                if kind == "interrupting" and said:
                    # The chat was mid-turn: the harness interrupts it with this request (as a
                    # typed message would) and sends it even if the call ends first.
                    yield said
                    yield FlushSentinel()
                    acked, last_spoke = True, time.monotonic()
                elif kind == "ack" and said and not acked:
                    yield said
                    yield FlushSentinel()
                    acked, last_spoke = True, time.monotonic()
                elif kind == "working" and progress_on and time.monotonic() - last_spoke > PROGRESS_AFTER_SECONDS:
                    yield "Still working."
                    yield FlushSentinel()
                    last_spoke = time.monotonic()
                elif kind == "error" and said:
                    yield said
                elif kind == "reply":
                    if speak_on and said:
                        yield said
                    elif not speak_on:
                        yield "Done. It's on screen."
        finally:
            # The chat turn itself keeps running in the harness if the caller interrupts.
            task.cancel()


def _resolve_tts_mode(mode: str, engine: str, custom_ready: bool) -> str:
    m = (mode or "auto").strip().lower()
    if m == "system":
        return "system"
    if m == "custom":
        return "custom" if custom_ready else ("elevenlabs" if engine == "cloud" else "system")
    if m == "elevenlabs":
        return "elevenlabs" if engine == "cloud" else ("custom" if custom_ready else "system")
    # Default ("auto"): once a user configures a custom local voice, default to it!
    if custom_ready:
        return "custom"
    return "elevenlabs" if engine == "cloud" else "system"


def _build_tts(cfg: Config, engine: str, attrs: dict, say_tts):
    """Build a SwitchableTTS supporting real-time switching between System, Custom clone, and
    ElevenLabs. Defaults to Custom clone whenever a user has configured one."""
    from . import custom_voice
    from .local_plugins import ClonedTTS, CodeSafeSentenceTokenizer, SwitchableTTS

    def _stream(t):
        tokenizer = CodeSafeSentenceTokenizer(
            min_sentence_len=10, stream_context_len=3, first_clause=True
        )
        return tts.StreamAdapter(tts=t, sentence_tokenizer=tokenizer)

    custom_ready = custom_voice.is_available() and custom_voice.is_configured()
    say_stream = _stream(say_tts)
    backends: dict[str, tts.TTS] = {"system": say_stream}
    if custom_ready:
        backends["custom"] = tts.FallbackAdapter([_stream(ClonedTTS()), say_stream], max_retry_per_tts=0)
    if engine == "cloud" and cfg.eleven_api_key and cfg.voice_id:
        from livekit.plugins import elevenlabs
        el_tts = elevenlabs.TTS(api_key=cfg.eleven_api_key, voice_id=cfg.voice_id, model=cfg.tts_model)
        chain: list[tts.TTS] = [el_tts]
        if custom_ready:
            chain.append(_stream(ClonedTTS()))
        chain.append(say_stream)
        backends["elevenlabs"] = tts.FallbackAdapter(chain, max_retry_per_tts=1)

    initial = _resolve_tts_mode(attrs.get("kb.tts_mode") or "auto", engine, custom_ready)
    if initial not in backends:
        initial = "system"
    return SwitchableTTS(backends, initial)


def _session(cfg: Config, engine: str, attrs: dict) -> AgentSession:
    from .local_plugins import SayTTS

    rate = attrs.get("kb.say_rate") or ""
    say_tts = SayTTS(voice=attrs.get("kb.say_voice") or None, rate=int(rate) if rate.isdigit() else None)
    chosen_tts = _build_tts(cfg, engine, attrs, say_tts)
    if engine == "local":
        from .local_plugins import WhisperSTT

        s = AgentSession(
            stt=WhisperSTT(model=cfg.local_stt_model),
            tts=chosen_tts,
            llm=RoutedLLM(cfg) if cfg.general_ready() else BridgeLLM(),
            max_tool_steps=MAX_TOOL_STEPS,
            vad=inference.VAD(),
            turn_handling=TurnHandlingOptions(
                turn_detection=inference.TurnDetector(version="v1-mini"),
                preemptive_generation={"enabled": False},
                endpointing=ENDPOINTING,
            ),
        )
        s._say_tts = say_tts  # type: ignore[attr-defined]
        return s

    s = AgentSession(
        stt=inference.STT(model=cfg.stt_model),
        # Used only for general questions; chat turns replace the LLM step with the harness bridge.
        llm=RoutedLLM(cfg) if cfg.general_ready() else BridgeLLM(),
        # A search, then a page or two that may block the reader: LiveKit's default of 3 steps ran
        # out mid-lookup and the forced final step came back as an ignored tool call (silence).
        max_tool_steps=MAX_TOOL_STEPS,
        tts=chosen_tts,
        turn_handling=TurnHandlingOptions(
            turn_detection=inference.TurnDetector(),
            # Off: preemptive generation runs the LLM step on interim transcripts, and for chat
            # turns that step starts a real turn in the harness chat (duplicates, no frame).
            preemptive_generation={"enabled": False},
            endpointing=ENDPOINTING,
        ),
    )
    s._say_tts = say_tts  # type: ignore[attr-defined]
    return s


@server.rtc_session(agent_name=os.environ.get("KB_LIVE_AGENT_NAME") or "kb-harness")
async def kb_agent(ctx: agents.JobContext) -> None:
    cfg = load_config(engine=SERVER)
    if cfg.room_prefix and not ctx.room.name.startswith(cfg.room_prefix):
        return
    try:
        meta = json.loads(ctx.job.metadata or "{}")
    except json.JSONDecodeError:
        meta = {}
    meta = meta if isinstance(meta, dict) else {}
    engine = meta.get("engine") if meta.get("engine") in ("local", "cloud") else SERVER
    if engine == "cloud" and SERVER == "local":
        cfg = load_config(engine="cloud")  # Cloud voice on this Mac's server (the browser's fallback)
    await ctx.connect()
    p = _caller(ctx.room)
    attrs = dict(p.attributes) if p else {}
    session = _session(cfg, engine, attrs)
    agent = HermesAgent(cfg, meta, engine)

    def _apply_voice(participant) -> None:
        if participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD:
            a = participant.attributes
            rate = a.get("kb.say_rate") or ""
            say_tts = getattr(session, "_say_tts", None)
            if say_tts is not None:
                say_tts.update_options(voice=a.get("kb.say_voice") or None, rate=int(rate) if rate.isdigit() else None)

    from .local_plugins import SwitchableTTS

    def _apply_tts_mode(mode_val: str) -> None:
        if isinstance(session.tts, SwitchableTTS):
            from . import custom_voice
            resolved = _resolve_tts_mode(mode_val, engine, custom_voice.is_available() and custom_voice.is_configured())
            prev = session.tts.mode
            now_mode = session.tts.set_mode(resolved)
            if now_mode != prev:
                logger.info("tts mode switched live: %s -> %s", prev, now_mode)

    if isinstance(session.tts, SwitchableTTS):
        el_backend = session.tts._backends.get("elevenlabs")
        if isinstance(el_backend, tts.FallbackAdapter):
            @el_backend.on("tts_availability_changed")
            def _tts_avail(ev):
                if not ev.available and "elevenlabs" in str(getattr(ev.tts, "provider", "")).lower():
                    from . import custom_voice
                    fb_to = "custom" if (custom_voice.is_available() and custom_voice.is_configured()) else "say"
                    logger.warning("ElevenLabs TTS unavailable; falling back to %s", fb_to)
                    asyncio.ensure_future(ctx.room.local_participant.set_attributes({"kb.tts_fallback": fb_to}))

    @ctx.room.on("participant_connected")
    def _joined(participant):
        _apply_voice(participant)
        if participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD:
            if "kb.tts_mode" in participant.attributes:
                _apply_tts_mode(participant.attributes["kb.tts_mode"])

    @ctx.room.on("participant_attributes_changed")
    def _attrs_changed(changed, participant):
        if participant.kind != rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD:
            return
        agent.on_attributes(changed)
        if "kb.say_voice" in changed or "kb.say_rate" in changed:
            _apply_voice(participant)
        if "kb.tts_mode" in changed:
            _apply_tts_mode(changed["kb.tts_mode"])

    @session.on("agent_state_changed")
    def _answered(ev):
        if ev.new_state == "listening" and agent.answer_pending:
            agent.answer_pending = False
            agent.answers += 1
            # If KB Assistant ended with a question, keep the line open for the user's follow-up.
            asking = agent.last_reply.rstrip(" \"'”’)\n\t").endswith("?")
            val = f"{agent.answers}:ask" if asking else str(agent.answers)
            asyncio.ensure_future(ctx.room.local_participant.set_attributes({"kb.turn_done": val}))

    _log_session(ctx, session)
    logger.info("call started: engine %s on the %s server, chat %s", engine, SERVER, meta.get("session_id") or "new")
    from livekit.agents.voice import room_io
    pub_opts = rtc.TrackPublishOptions(dtx=False, red=True)
    pub_opts.audio_encoding.max_bitrate = 96_000
    await session.start(
        room=ctx.room,
        agent=agent,
        room_options=room_io.RoomOptions(
            audio_output=room_io.AudioOutputOptions(
                sample_rate=48000,
                num_channels=1,
                track_publish_options=pub_opts,
            )
        ),
    )
    greeting_enabled = meta.get("greeting_enabled", True)
    raw_list = meta.get("greetings")
    greetings = [
        " ".join(str(g or "").split()).strip()
        for g in (raw_list if isinstance(raw_list, list) else [])
        if str(g or "").strip()
    ]
    if not greetings:
        fallback = " ".join(str(meta.get("greeting_text") or GREETING).split()).strip()
        if fallback:
            greetings = [fallback]
    if greeting_enabled and greetings:
        session.say(random.choice(greetings), add_to_chat_ctx=False)


def _log_session(ctx: agents.JobContext, session: AgentSession) -> None:
    """One log line per call event (never transcript text), so a failed call shows where it stopped:
    no audio track, no speech detected, nothing transcribed, or no reply spoken."""
    room = ctx.room

    @room.on("track_subscribed")
    def _track(track, publication, participant):
        logger.info("caller track subscribed: %s from %s", rtc.TrackKind.Name(track.kind), participant.identity)

    @room.on("track_muted")
    def _muted(participant, publication):
        logger.info("caller track muted: %s", publication.sid)

    @room.on("track_unmuted")
    def _unmuted(participant, publication):
        logger.info("caller track unmuted: %s", publication.sid)

    @session.on("user_state_changed")
    def _user(ev):
        logger.info("user state: %s -> %s", ev.old_state, ev.new_state)

    @session.on("agent_state_changed")
    def _agent(ev):
        logger.info("agent state: %s -> %s", ev.old_state, ev.new_state)

    @session.on("user_input_transcribed")
    def _heard(ev):
        if ev.is_final:
            logger.info("user transcript: final, %d chars", len(ev.transcript or ""))

    @session.on("error")
    def _error(ev):
        logger.warning("session error from %s: %s", type(ev.source).__name__, ev.error)

    @session.on("close")
    def _close(ev):
        logger.info("session closed: %s", getattr(ev, "reason", ""))


def _apply_env() -> None:
    cfg = load_config(engine=SERVER)
    url, key, secret = cfg.server(SERVER)
    os.environ["LIVEKIT_URL"] = url
    os.environ["LIVEKIT_API_KEY"] = key
    os.environ["LIVEKIT_API_SECRET"] = secret
    # The Cloud voice's hosted speech-to-text and turn detector sign in with the LiveKit Cloud
    # project's keys, also when the call runs on this Mac's server.
    if cfg.api_key and cfg.api_secret:
        os.environ["LIVEKIT_INFERENCE_API_KEY"] = cfg.api_key
        os.environ["LIVEKIT_INFERENCE_API_SECRET"] = cfg.api_secret
    if cfg.eleven_api_key:
        os.environ.setdefault("ELEVEN_API_KEY", cfg.eleven_api_key)
    if cfg.google_api_key:
        os.environ.setdefault("GOOGLE_API_KEY", cfg.google_api_key)


def _exit_with_harness() -> None:
    """If the harness that started this worker dies without stopping it, stop too (no orphans)."""
    import threading

    parent = int(os.environ.get("KB_HARNESS_PID") or 0)
    if not parent:
        return

    def watch() -> None:
        while True:
            time.sleep(2)
            try:
                os.kill(parent, 0)
            except OSError:
                os._exit(0)

    threading.Thread(target=watch, name="kb-harness-watch", daemon=True).start()


if __name__ == "__main__":
    _apply_env()
    _exit_with_harness()
    agents.cli.run_app(server)
