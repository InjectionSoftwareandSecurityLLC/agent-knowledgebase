"""Text chat backend for KB Assistant — same Gemini free-tier pool, tools, and history as voice, silently over HTTP.

Lets the user type to KB Assistant directly from the Voice card when they can't speak out loud,
sharing `history.py` (voice + text in one continuous thread), `usage.py` (per-model free-tier
tracking), `tools.py` (web search, page reading, weather, currency, math, units, time), and
optional camera snapshot + unified chat routing.
"""
from __future__ import annotations

import asyncio
import base64
import inspect
import logging
import re
import time
import uuid
from typing import Any, Callable

from . import history, tools as htools, usage
from .config import Config

logger = logging.getLogger("kb-harness.text_chat")

MAX_TOOL_STEPS = 6
MAX_IMAGE_BYTES = 1_500_000

_URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+")

SYSTEM_PROMPT = (
    "You are KB Assistant, the user's fast, concise personal assistant inside their local knowledgebase harness. "
    "The user is texting you silently (instead of speaking). "
    "Answer clearly in plain text: when returning multiple tools, repos, vulnerabilities, or items, "
    "give a brief overview plus a quick 1-2 line debrief on each item (what it is and how it works "
    "to achieve its purpose). "
    "Clickable links from your searches are automatically shown in a screen card above, so do NOT "
    "paste raw URLs or duplicate a bare link list in your reply. "
    "Use your tools (web_search, read_page, weather, convert_currency, now, calculate, convert_units, recall_kb_and_chats) "
    "whenever a question needs live facts, web lookups, math, or conversions. "
    "Never fabricate facts, URLs, or tool results."
)


def _ordered_pool(cfg: Config) -> list[str]:
    """Active free-tier Gemini models, skipping used_up and putting cooling models last."""
    pool = cfg.gemini_pool()
    live = [m for m in pool if not usage.used_up(m)]
    if not live:
        return pool
    ready = [m for m in live if usage.cooldown_remaining(m) <= 0.0]
    cooling = [m for m in live if usage.cooldown_remaining(m) > 0.0]
    return ready + cooling


def _clean_chat_reply(reply_text: str) -> str:
    """Keep KB Assistant's full debrief for the chat bubble while stripping raw URLs already shown in the card."""
    out_lines: list[str] = []
    for raw in (reply_text or "").splitlines():
        # Convert markdown links [Label](https://...) to just Label so the debrief stays readable.
        line = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", raw)
        line = _URL_RE.sub("", line)
        line = re.sub(r"\(\s*\)", "", line)
        line = re.sub(r"[ \t]{2,}", " ", line).rstrip(" \t:-")
        if line.strip() or (out_lines and out_lines[-1] != ""):
            out_lines.append(line.rstrip())
    return "\n".join(out_lines).strip() or (reply_text or "").strip()


def _extract_links_from_tool(name: str, result: str) -> list[dict[str, str]]:
    """Extract normalized {label, url} links from web_search / read_page outputs."""
    links: list[dict[str, str]] = []
    if name in ("web_search", "read_page") and result:
        cur_title = ""
        for line in result.splitlines():
            s = line.strip()
            if not s:
                continue
            m = _URL_RE.search(s)
            if m:
                url = m.group(0).rstrip(".,;:")
                links.append({"label": (cur_title or url)[:120], "url": url[:500]})
                cur_title = ""
            elif len(s) < 160 and not s.startswith("http"):
                cur_title = re.sub(r"^\d+\.\s*", "", s)
    return links


def _classify_turn_card(tools_used: list[str], title: str, body: str, links: list[dict]) -> str:
    """Pick one single highest-specificity category for the turn's unified card."""
    hay = f"{title}\n{body}"
    if any(t.startswith("osint_") for t in tools_used) or re.search(
        r"\b(CVE-\d{4}-\d{4,}|RDAP|Shodan|OSINT|WHOIS|DMARC|SPF|ASN|TLS|crt\.sh|DNS\b|PTR\b|\d{1,3}(?:\.\d{1,3}){3})\b",
        hay,
        re.I,
    ):
        return "osint"
    if "```" in body:
        return "code"
    if "weather" in tools_used or re.search(r"\b(weather|forecast|humidity|°[FC])\b", hay, re.I):
        return "weather"
    if links or "web_search" in tools_used or "read_page" in tools_used:
        return "search"
    return "info"


def _build_turn_card(
    query: str,
    reply_text: str,
    tools_used: list[str],
    raw_links: list[dict[str, str]],
) -> list[dict]:
    """Consolidate all links/findings from a text turn into at most ONE unified screen card."""
    dedup: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw_links:
        u = str(item.get("url") or "").strip()
        if not u or u in seen:
            continue
        seen.add(u)
        dedup.append({"label": str(item.get("label") or u)[:120], "url": u[:500]})
        if len(dedup) >= 12:
            break
    if not dedup:
        return []
    title = " ".join((query or "Details").split()).strip()[:90] or "Details"
    kind = _classify_turn_card(tools_used, title, reply_text, dedup)
    # Keep the card focused on reference links & extracted identifiers (CVEs/IPs) without
    # duplicating the prose debrief that appears in the KB Assistant chat bubble.
    cves = sorted(set(re.findall(r"\bCVE-\d{4}-\d{4,7}\b", reply_text or "", re.I)))
    ips = sorted(set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", reply_text or "")))
    meta_parts: list[str] = []
    if cves:
        meta_parts.append("CVEs: " + ", ".join(c.upper() for c in cves[:8]))
    if ips:
        meta_parts.append("IPs: " + ", ".join(ips[:8]))
    return [{
        "id": "txt-" + uuid.uuid4().hex[:8],
        "kind": kind,
        "title": title,
        "body": "\n".join(meta_parts),
        "links": dedup,
    }]


def _tool_declarations() -> list[dict]:
    """OpenAPI-style Gemini function declarations for KB Assistant's stock tools."""
    return [
        {
            "name": "web_search",
            "description": "Search the web for current information, news, documentation, or facts.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING", "description": "Search query."},
                    "site": {"type": "STRING", "description": "Optional domain to restrict search (e.g. github.com)."},
                    "topic": {"type": "STRING", "description": "'web' (default) or 'news'."},
                },
                "required": ["query"],
            },
        },
        {
            "name": "read_page",
            "description": "Fetch and read the text of a public web page URL.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "url": {"type": "STRING", "description": "Full https:// URL to read."},
                    "query": {"type": "STRING", "description": "Optional keywords to focus on."},
                },
                "required": ["url"],
            },
        },
        {
            "name": "now",
            "description": "Get the current date and time, optionally in a specific IANA timezone or city.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "timezone": {"type": "STRING", "description": "Optional timezone like America/New_York or Asia/Tokyo."},
                },
            },
        },
        {
            "name": "calculate",
            "description": "Evaluate an exact arithmetic or math expression.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "expression": {"type": "STRING", "description": "Math expression, e.g. '(142 * 1.08) / 3'."},
                },
                "required": ["expression"],
            },
        },
        {
            "name": "convert_units",
            "description": "Convert a value between physical units (length, weight, temp, volume, data, etc.).",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "value": {"type": "NUMBER", "description": "Numeric value."},
                    "from_unit": {"type": "STRING", "description": "Source unit."},
                    "to_unit": {"type": "STRING", "description": "Target unit."},
                },
                "required": ["value", "from_unit", "to_unit"],
            },
        },
        {
            "name": "convert_currency",
            "description": "Convert between world currencies using live Frankfurter exchange rates.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "amount": {"type": "NUMBER", "description": "Amount to convert."},
                    "from_currency": {"type": "STRING", "description": "Source currency (e.g. USD, dollars)."},
                    "to_currency": {"type": "STRING", "description": "Target currency (e.g. EUR, yen)."},
                },
                "required": ["amount", "from_currency", "to_currency"],
            },
        },
        {
            "name": "weather",
            "description": "Get current weather and today's forecast for a city.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "city": {"type": "STRING", "description": "City name (e.g. 'Austin, TX' or 'Tokyo')."},
                },
                "required": ["city"],
            },
        },
    ]


def _unified_declarations() -> list[dict]:
    return [
        {
            "name": "list_chats",
            "description": "List recent harness coding/project chats and whether any are currently running.",
            "parameters": {"type": "OBJECT", "properties": {}},
        },
        {
            "name": "list_agents",
            "description": "List the agents and subagents working inside the user's harness chats, at every level, and whether each is running.",
            "parameters": {"type": "OBJECT", "properties": {}},
        },
        {
            "name": "read_agent",
            "description": "Say what one agent or subagent is doing and what it last said.",
            "parameters": {
                "type": "OBJECT",
                "properties": {"agent": {"type": "STRING", "description": "Its name, or part of it."}},
                "required": ["agent"],
            },
        },
        {
            "name": "message_agent",
            "description": "Give one named agent or subagent a message from the user, in the user's own words. Only when the user asks to tell, ask or correct a particular agent.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "agent": {"type": "STRING", "description": "Its name, or part of it."},
                    "message": {"type": "STRING", "description": "The user's message, verbatim."},
                },
                "required": ["agent", "message"],
            },
        },
        {
            "name": "stop_agent",
            "description": "Stop one named agent or subagent; the rest of the chat goes on. Only when the user asks.",
            "parameters": {
                "type": "OBJECT",
                "properties": {"agent": {"type": "STRING", "description": "Its name, or part of it."}},
                "required": ["agent"],
            },
        },
        {
            "name": "recall_kb_and_chats",
            "description": "Search the user's shared Knowledgebase (skills & wiki) and past chat/voice history in harness.db (FTS5) to recall prior decisions, workflows, or facts.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING", "description": "Keywords or question to search for across past chats and the Knowledgebase."},
                    "scope": {"type": "STRING", "description": "Optional scope: 'all' (default), 'chats', or 'kb'."},
                },
                "required": ["query"],
            },
        },
        {
            "name": "send_to_chat",
            "description": "Send a coding, file, or project task to the user's open harness chat (or a specifically named chat).",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "message": {"type": "STRING", "description": "The instruction to send verbatim to the chat."},
                    "target_chat": {"type": "STRING", "description": "Optional chat title ONLY if the user explicitly named another chat."},
                },
                "required": ["message"],
            },
        },
    ]


async def _exec_tool(
    name: str,
    args: dict[str, Any],
    bridge: dict[str, Callable[..., Any]] | None,
) -> str:
    try:
        if name == "web_search":
            return await htools.web_search(
                str(args.get("query") or ""),
                site=str(args.get("site") or ""),
                topic=str(args.get("topic") or "web"),
            )
        if name == "read_page":
            return await htools.read_page(str(args.get("url") or ""), query=str(args.get("query") or ""))
        if name == "now":
            return await htools.now(str(args.get("timezone") or ""))
        if name == "calculate":
            return await htools.calculate(str(args.get("expression") or ""))
        if name == "convert_units":
            return await htools.convert_units(
                float(args.get("value") or 0),
                str(args.get("from_unit") or ""),
                str(args.get("to_unit") or ""),
            )
        if name == "convert_currency":
            return await htools.convert_currency(
                float(args.get("amount") or 0),
                str(args.get("from_currency") or ""),
                str(args.get("to_currency") or ""),
            )
        if name == "weather":
            return await htools.weather(str(args.get("city") or ""))
        if bridge and name in bridge:
            fn = bridge[name]
            res = fn(**args)
            if inspect.isawaitable(res):
                res = await res
            return str(res or "Done.")
        return f"Unknown tool: {name}"
    except Exception as exc:
        logger.warning("text_chat tool %s failed: %s", name, exc)
        return f"Tool {name} failed: {exc}"


async def handle_text_turn(
    cfg: Config,
    text: str,
    *,
    general: bool = False,
    image_b64: str = "",
    live_note: str = "",
    bridge: dict[str, Callable[..., Any]] | None = None,
) -> dict[str, Any]:
    """Run one silent text turn through KB Assistant's Gemini free-tier pool with tools + shared history."""
    msg = (text or "").strip()
    if not msg:
        raise ValueError("Message cannot be empty.")
    if not cfg.google_api_key:
        raise RuntimeError("google_api_key is not configured in ~/.config/kb-harness/livekit.json.")

    from google import genai
    from google.genai import types

    turn_id = "txt-" + uuid.uuid4().hex[:10]
    route = "general" if general else "general"

    # Build conversation history (shared with voice turns)
    contents: list[types.Content] = []
    for role, prior_text in history.context():
        g_role = "model" if role == "assistant" else "user"
        contents.append(types.Content(role=g_role, parts=[types.Part.from_text(text=prior_text)]))

    user_parts: list[types.Part] = [types.Part.from_text(text=msg)]
    if image_b64:
        try:
            raw_b64 = image_b64.split(",", 1)[1] if "," in image_b64 else image_b64
            raw_img = base64.b64decode(raw_b64, validate=False)
            if 0 < len(raw_img) <= MAX_IMAGE_BYTES:
                user_parts.append(types.Part.from_bytes(data=raw_img, mime_type="image/jpeg"))
        except Exception:
            pass
    contents.append(types.Content(role="user", parts=user_parts))

    decls = _tool_declarations()
    if not general and bridge:
        decls.extend(_unified_declarations())

    sys_text = SYSTEM_PROMPT
    if live_note:
        sys_text = f"{SYSTEM_PROMPT}\n\n{live_note}"

    gen_cfg = types.GenerateContentConfig(
        system_instruction=sys_text,
        tools=[types.Tool(function_declarations=decls)],
        temperature=0.4,
    )

    client = genai.Client(api_key=cfg.google_api_key, http_options={"api_version": "v1beta"})
    candidates = _ordered_pool(cfg)
    raw_links: list[dict[str, str]] = []
    tools_used: list[str] = []
    used_model = ""
    reply_text = ""
    last_error = ""

    for model_name in candidates:
        turn_contents = list(contents)
        ok_model = False
        for _step in range(MAX_TOOL_STEPS):
            t0 = time.monotonic()
            try:
                resp = await asyncio.to_thread(
                    client.models.generate_content,
                    model=model_name,
                    contents=turn_contents,
                    config=gen_cfg,
                )
            except Exception as exc:
                ms = int(round((time.monotonic() - t0) * 1000))
                last_error = str(exc)
                usage.record(model_name, False, last_error, latency_ms=ms)
                logger.warning("text_chat model %s failed (%dms): %s", model_name, ms, last_error[:200])
                ok_model = False
                break

            ms = int(round((time.monotonic() - t0) * 1000))
            usage.record(model_name, True, latency_ms=ms)
            used_model = model_name
            ok_model = True

            fn_calls = list(getattr(resp, "function_calls", None) or [])
            if not fn_calls:
                reply_text = (getattr(resp, "text", None) or "").strip()
                break

            # Append the model's candidate content (preserving any thought_signature!)
            cand = (getattr(resp, "candidates", None) or [None])[0]
            if cand and getattr(cand, "content", None):
                turn_contents.append(cand.content)

            resp_parts: list[types.Part] = []
            for fc in fn_calls:
                fname = str(getattr(fc, "name", "") or "")
                fargs = dict(getattr(fc, "args", None) or {})
                tool_out = await _exec_tool(fname, fargs, bridge if not general else None)
                if fname == "send_to_chat":
                    route = "chat"
                tools_used.append(fname)
                raw_links.extend(_extract_links_from_tool(fname, tool_out))
                resp_parts.append(types.Part.from_function_response(name=fname, response={"result": tool_out}))
            turn_contents.append(types.Content(role="user", parts=resp_parts))

        if ok_model and reply_text:
            break

    if not reply_text:
        if not general and bridge and "fallback_chat" in bridge:
            fb_res = bridge["fallback_chat"](message=msg)
            if inspect.isawaitable(fb_res):
                fb_res = await fb_res
            reply_text = str(fb_res or "Sent to your open chat.")
            route = "chat"
            used_model = "chat-fallback"
        elif "429" in last_error or "RESOURCE_EXHAUSTED" in last_error or "quota" in last_error.lower():
            reply_text = "All free-tier Gemini models are out of requests for today. Turn General off to send straight to your chat's model."
        else:
            reply_text = "KB Assistant couldn't reach Gemini right now. Try again in a moment."

    cards = _build_turn_card(msg, reply_text, tools_used, raw_links)
    chat_reply = _clean_chat_reply(reply_text) if cards else reply_text
    history.record(turn_id, msg, chat_reply, route)
    return {
        "id": turn_id,
        "reply": chat_reply,
        "model": used_model,
        "route": route,
        "tools_used": tools_used,
        "cards": cards,
        "exchanges": history.load(),
        "gemini_today": usage.snapshot(pool=cfg.gemini_pool()),
    }
