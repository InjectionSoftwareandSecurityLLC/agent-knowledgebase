"""Spoken chat-control commands, the same on every voice engine.

parse_command() turns a short utterance into a control action for the browser (which owns the
chat cycler), or None when the words are meant for the chat itself. Only short, whole-utterance
phrasings count, so "can you switch to the next step" still goes to the chat.

Actions: next, prev, new (optional mode plan/edit/auto), open (query), which, general_on,
general_off, forget (clear KB Assistant's saved voice conversation, history.py).
"""
import re

MAX_WORDS = 10
_WAKE = re.compile(r"^\s*(?:(?:hey|okay|ok|o)\s+)?(?:kb\s+assistant|assistant|her+\s*m[eèé]s|hermies|her\s+mess)\b[\s,.!?:-]*", re.I)
_TRAIL = re.compile(r"[\s.!?,]+$")
_POLITE = re.compile(r"^(?:please\s+|can you\s+|could you\s+)|\s+(?:please|for me|now)$", re.I)
_MODES = {"plan": "plan", "planning": "plan", "edit": "edit", "editing": "edit", "auto": "auto", "automatic": "auto"}
_MODE_WORDS = "plan|planning|edit|editing|auto|automatic"

_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^(?:go\s+to\s+|switch\s+to\s+|open\s+)?(?:the\s+)?next\s+(?:chat|conversation|session)$"), "next"),
    (re.compile(r"^(?:go\s+(?:back\s+)?to\s+|switch\s+(?:back\s+)?to\s+|open\s+)?(?:the\s+)?(?:previous|prior|last)\s+(?:chat|conversation|session)$"), "prev"),
    (re.compile(r"^(?:go\s+back(?:\s+a\s+chat)?|back\s+one\s+chat)$"), "prev"),
    (re.compile(rf"^(?:(?:start|open|make|create|begin)\s+)?(?:a\s+)?(?:new|fresh)\s+(?:chat|conversation|session)"
                rf"(?:\s+(?:in|with)\s+(?P<mode>{_MODE_WORDS})(?:\s+mode)?)?$"), "new"),
    (re.compile(r"^(?:which|what)\s+(?:chat|conversation|session)(?:\s+(?:is\s+this|am\s+i\s+in|are\s+we\s+in))?$"), "which"),
    (re.compile(r"^(?:turn\s+on|enable)\s+(?:general|gemini)(?:\s+(?:questions|mode|answers))?$"), "general_on"),
    (re.compile(r"^(?:turn\s+off|disable)\s+(?:general|gemini)(?:\s+(?:questions|mode|answers))?$"), "general_off"),
    (re.compile(r"^(?:forget|clear|erase|wipe)\s+(?:(?:this|our|the|my)\s+)?(?:whole\s+)?(?:conversation|history|chat\s+history|voice\s+history)$"), "forget"),
    (re.compile(r"^forget\s+everything(?:\s+we\s+(?:said|talked\s+about))?$"), "forget"),
    (re.compile(r"^(?:switch|go|change|move|jump)\s+(?:back\s+)?to\s+(?:the\s+|my\s+)?(?P<q>.+?)(?:\s+(?:chat|conversation|session))?$"), "open"),
    (re.compile(r"^open\s+(?:the\s+|my\s+)?(?P<q>.+?)\s+(?:chat|conversation|session)$"), "open"),
    (re.compile(r"^(?:start(?:\s+up)?|boot(?:\s+up)?|launch|spin\s+up|turn\s+on)\s+(?:the\s+|my\s+)?(?:(?P<prof1>free|t4|a100)\s+)?colab(?:\s+(?:(?P<prof2>free|t4|a100)\s+)?)?(?:gpu|server|runtime|vm)?(?:\s+(?P<prof3>free|t4|a100))?$"), "colab_start"),
    (re.compile(r"^(?:stop|shut\s*down|kill|turn\s+off)\s+(?:the\s+|my\s+)?colab(?:\s+(?:gpu|server|runtime|vm))?$"), "colab_stop"),
    (re.compile(r"^(?:check\s+)?(?:the\s+|my\s+)?colab(?:\s+(?:gpu|server|runtime|vm))?\s+status$"), "colab_status"),
    (re.compile(r"^(?:is|check\s+if)\s+(?:the\s+|my\s+)?colab(?:\s+(?:gpu|server|runtime|vm))?\s+(?:up|running|on|ready)$"), "colab_status"),
    (re.compile(r"^(?:list|what\s+are)\s+(?:the\s+|my\s+)?colab\s+(?:models|profiles|gpus|setups)$"), "colab_profiles"),
    (re.compile(r"^restart\s+(?:the\s+|my\s+)?colab(?:\s+(?:gpu|server|runtime|vm))?$"), "colab_restart"),
    (re.compile(r"^(?:reset|reconnect)\s+(?:the\s+|my\s+)?colab\s+tunnel$"), "colab_tunnel"),
    (re.compile(r"^extend\s+(?:the\s+|my\s+)?colab(?:\s+(?:gpu|server|runtime|vm))?(?:\s+(?:by|for|to))?\s+(?P<num>\d+)\s*(?P<unit>m|min|mins|minute|minutes|h|hr|hrs|hour|hours)$"), "colab_extend"),
]


def normalize(text: str) -> str:
    t = _WAKE.sub("", text or "")
    t = _TRAIL.sub("", t.strip()).lower()
    t = re.sub(r"\s+", " ", t)
    for _ in range(2):
        t = _POLITE.sub("", t).strip()
    return t


def parse_command(text: str) -> dict | None:
    t = normalize(text)
    if not t or len(t.split()) > MAX_WORDS:
        return None
    for pattern, action in _PATTERNS:
        m = pattern.match(t)
        if not m:
            continue
        if action == "new":
            mode = _MODES.get((m.groupdict().get("mode") or "").lower(), "")
            return {"action": "new", "mode": mode} if mode else {"action": "new"}
        if action == "open":
            q = m.group("q").strip()
            # "switch to plan mode" changes how a chat works; that's for the chat, not the cycler.
            if not q or re.fullmatch(rf"(?:{_MODE_WORDS})(?:\s+mode)?", q) or q in ("it", "that", "this"):
                return None
            if re.fullmatch(r"(?:the\s+)?(?:next|previous|prior|last)", q):
                return {"action": "next" if q.endswith("next") else "prev"}
            if re.fullmatch(r"(?:a\s+)?new", q):
                return {"action": "new"}
            if len(q.split()) > 6:
                return None
            # Without the word "chat" it's only a command if a chat title matches (the agent checks).
            explicit = bool(re.search(r"\s(?:chat|conversation|session)$", t))
            return {"action": "open", "query": q, "explicit": explicit}
        if action == "colab_start":
            raw_prof = (m.groupdict().get("prof1") or m.groupdict().get("prof2") or m.groupdict().get("prof3") or "").lower()
            prof = "a100" if raw_prof == "a100" else "free"
            return {"action": "colab", "op": "start", "profile": prof}
        if action in ("colab_stop", "colab_status", "colab_restart", "colab_profiles"):
            return {"action": "colab", "op": action.split("_", 1)[1]}
        if action == "colab_tunnel":
            return {"action": "colab", "op": "reset_tunnel"}
        if action == "colab_extend":
            num = int(m.group("num"))
            unit = m.group("unit").lower()
            mins = num * 60 if unit.startswith("h") else num
            return {"action": "colab", "op": "extend", "minutes": max(1, min(720, mins))}
        return {"action": action}
    return None


def match_chats(query: str, chats: list[dict]) -> list[dict]:
    """Return matching chats for a spoken chat name/topic: exact id, or word-prefix match across
    title (weight 1.0) and theme/last_user (weight 0.55). If one match clearly leads, returns
    [best]; if multiple tie closely, returns up to 3 so the caller can ask for clarification."""
    q = (query or "").strip()
    if not q:
        return []
    for chat in chats:
        if str(chat.get("id") or "") == q:
            return [chat]
    stop = {"the", "my", "a", "an", "chat", "session", "window", "tab", "one", "for", "about"}
    words = [w for w in re.findall(r"[a-z0-9]+", q.lower()) if w not in stop]
    if not words:
        return []
    scored: list[tuple[float, int, dict]] = []
    for idx, chat in enumerate(chats):
        title_raw = str(chat.get("title") or "").lower()
        title_words = re.findall(r"[a-z0-9]+", title_raw)
        extra_words = re.findall(
            r"[a-z0-9]+",
            f"{chat.get('theme') or ''} {chat.get('last_user') or ''}".lower(),
        )
        if not title_words and not extra_words:
            continue
        if title_raw.strip() == q.lower():
            return [chat]
        t_hits = sum(
            1 for w in words
            if any(t.startswith(w) or (w.startswith(t) and len(t) > 2) for t in title_words)
        )
        e_hits = sum(
            1 for w in words
            if any(t.startswith(w) or (w.startswith(t) and len(t) > 2) for t in extra_words)
        )
        score = max(t_hits / len(words), (t_hits + 0.55 * max(0, e_hits - t_hits)) / len(words))
        if score >= 0.6:
            scored.append((score, -idx, chat))
    if not scored:
        return []
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    top = scored[0][0]
    tied = [c for s, _, c in scored if top - s < 0.25][:3]
    return tied


def match_chat(query: str, chats: list[dict]) -> dict | None:
    """Best title match for a spoken chat name: most recent wins among top matches."""
    hits = match_chats(query, chats)
    return hits[0] if hits else None
