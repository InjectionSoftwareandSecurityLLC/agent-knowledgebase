"""Cloud engine only: decide whether a spoken turn is a general question for Gemini or work for
the selected harness chat.

Explicit phrasings win ("quick question…", "ask Gemini…" → general; "tell the chat…" → chat).
Otherwise the cheap Gemini model classifies the turn. Any doubt, error or timeout keeps the turn
in the chat, so nothing meant for the harness is ever lost to the side pipeline.
"""
import asyncio
import logging
import re

logger = logging.getLogger("kb-harness.route")

CLASSIFY_TIMEOUT = 2.5
_GENERAL_PREFIX = re.compile(
    r"^\s*(?:(?:hey\s+)?(?:kb\s+assistant|assistant|hermes)[\s,.]*)?(?:quick\s+question|general\s+question|ask\s+gemini|gemini)\b[\s,.:-]*", re.I
)
_CHAT_PREFIX = re.compile(
    r"^\s*(?:(?:hey\s+)?(?:kb\s+assistant|assistant|hermes)[\s,.]*)?(?:tell|ask)\s+the\s+(?:chat|agent|harness)\b[\s,.:-]*(?:to\s+|that\s+)?", re.I
)
PROMPT = (
    "You route one utterance spoken to a voice assistant. The assistant is attached to a work chat "
    "titled {title!r}, where an agent can read and edit the user's files, projects, code, notes and "
    "knowledgebase, run commands and continue earlier work.\n"
    "Answer GENERAL only if the utterance is a self-contained question that general knowledge, a web "
    "search or the camera image can answer, with no need for the user's files, projects, the chat's "
    "history or any action on their computer (e.g. weather, a definition, a quick fact, 'what am I "
    "holding'). Answer CHAT for everything else: requests to do, change, build, check, remember or "
    "continue something, anything about their work, files or the chat's topic, and follow-ups like "
    "'and the other one?'. When unsure, answer CHAT.\n"
    "Utterance: {text!r}\nAnswer with exactly one word: GENERAL or CHAT."
)


def explicit_route(text: str) -> tuple[str, str] | None:
    """('general'|'chat', text without the routing phrase) when the user said where it goes."""
    m = _GENERAL_PREFIX.match(text or "")
    if m and text[m.end():].strip():
        return "general", text[m.end():].strip()
    m = _CHAT_PREFIX.match(text or "")
    if m and text[m.end():].strip():
        return "chat", text[m.end():].strip()
    return None


_clients: dict = {}


def _client(api_key: str):
    """One Gemini client per process, so each turn reuses the open connection."""
    if api_key not in _clients:
        from google import genai

        _clients[api_key] = genai.Client(api_key=api_key)
    return _clients[api_key]


async def warm(api_key: str, model: str) -> None:
    """Open the connection at call start so the first spoken turn isn't the slow one."""
    await classify("hello", "", api_key=api_key, model=model, timeout=8)


def parse_label(raw: str) -> str:
    word = re.sub(r"[^A-Za-z]", "", (raw or "").strip().split()[0] if (raw or "").strip() else "")
    return "general" if word.upper() == "GENERAL" else "chat"


HEDGE_AFTER = 1.0


async def classify(text: str, title: str, *, api_key: str, model: str, timeout: float = CLASSIFY_TIMEOUT) -> str:
    """'general' or 'chat'. Never raises.

    The model usually answers in about half a second but sometimes stalls for seconds, so a
    second identical request goes out after HEDGE_AFTER and the first answer wins.
    """
    if not text.strip() or not api_key:
        return "chat"
    try:
        from google.genai import types

        client = _client(api_key)

        async def ask() -> str:
            resp = await client.aio.models.generate_content(
                model=model,
                contents=PROMPT.format(title=title or "New chat", text=text[:600]),
                config=types.GenerateContentConfig(temperature=0, max_output_tokens=8),
            )
            return getattr(resp, "text", "") or ""

        tasks = [asyncio.ensure_future(ask())]
        done, _ = await asyncio.wait(tasks, timeout=min(HEDGE_AFTER, timeout))
        if not done:
            tasks.append(asyncio.ensure_future(ask()))
            done, _ = await asyncio.wait(tasks, timeout=max(0.1, timeout - HEDGE_AFTER), return_when=asyncio.FIRST_COMPLETED)
        for t in tasks:
            if t not in done:
                t.cancel()
        ok = [t for t in done if not t.exception()]
        if not ok:
            raise (next(iter(done)).exception() if done else asyncio.TimeoutError())
        label = parse_label(ok[0].result())
    except Exception as exc:  # timeout, quota, network: keep it in the chat
        code = getattr(exc, "code", "")
        logger.warning("route classifier failed (%s%s); keeping the turn in the chat",
                       type(exc).__name__, f" {code}" if code else "")
        return "chat"
    logger.info("route: %s", label)
    return label
