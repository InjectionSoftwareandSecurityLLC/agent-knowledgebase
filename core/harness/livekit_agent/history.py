"""KB Assistant's voice conversation, kept across calls and page reloads.

Every call is its own LiveKit room with a fresh agent session, so without this each wake word or
TALK started Gemini from nothing, and the Voice card's transcript was gone on a reload. The
worker saves each spoken exchange here (what you said, what KB Assistant answered, and where it went:
general, chat or command); the next call hands the recent ones back to Gemini, and the page shows
them (GET /api/livekit/history). "Forget our conversation" or the card's Clear empties it.

One small private file next to livekit.json (0600, in the harness's 0700 config folder), written
under a lock by every worker process. It is the working copy, kept to the last MAX_EXCHANGES
exchanges. The lasting record is harness.db: after each General or Command turn the harness adds
the new exchanges there (live_api._sync_voice_to_store) and never removes the older ones, so
emptying this file starts a fresh conversation but keeps the record. The call logs never hold
transcript text.
"""
try:
    import fcntl
except ImportError:  # Windows: no fcntl
    fcntl = None  # type: ignore[assignment]
import json
import os
import time
from pathlib import Path

from .config import CONFIG_PATH

MAX_EXCHANGES = 50      # kept on disk (and shown on the card)
CONTEXT_EXCHANGES = 12  # handed to Gemini at the start of a call
MAX_TEXT = 20000        # per side of an exchange
CONTEXT_TEXT = 2000     # per side, when handed to Gemini
ROUTES = ("general", "chat", "command")


def history_path() -> Path:
    # The harness's config folder (the worker inherits KB_HARNESS_CONFIG_DIR from the harness that
    # starts it, so both read the same file; the UI checks' disposable server gets its own).
    folder = os.environ.get("KB_HARNESS_CONFIG_DIR") or CONFIG_PATH.parent
    return Path(os.environ.get("KB_VOICE_HISTORY") or Path(folder) / "voice_history.json")


def _read(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return []
    items = data.get("exchanges") if isinstance(data, dict) else None
    return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []


def _update(change) -> list[dict]:
    path = history_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        items = _read(path)
        items = change(items)[-MAX_EXCHANGES:]
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"exchanges": items}, f, ensure_ascii=False, indent=1)
        tmp.replace(path)
        return items


def load() -> list[dict]:
    """Every kept exchange, oldest first: {id, t, route, you, hermes}."""
    return _read(history_path())


def record(turn_id: str, you: str, hermes: str, route: str) -> None:
    """Add an exchange, or update it (a General answer arrives over several tool steps)."""
    you, hermes = (you or "").strip()[:MAX_TEXT], (hermes or "").strip()[:MAX_TEXT]
    if not you or not turn_id:
        return
    route = route if route in ROUTES else "chat"

    def change(items: list[dict]) -> list[dict]:
        for x in items:
            if x.get("id") == turn_id:
                x["hermes"] = hermes or x.get("hermes", "")
                return items
        items.append({"id": turn_id, "t": round(time.time()), "route": route, "you": you, "hermes": hermes})
        return items

    _update(change)


def remove(turn_ids) -> None:
    """Drop some exchanges (`kb-tool forget`)."""
    gone = set(turn_ids)
    _update(lambda items: [x for x in items if x.get("id") not in gone])


def clear() -> None:
    _update(lambda items: [])


def context(exclude_ids=()) -> list[tuple[str, str]]:
    """The last CONTEXT_EXCHANGES exchanges as (role, text) messages for Gemini, oldest first.
    Chat commands ("next chat") are left out: they say nothing about the conversation."""
    skip = set(exclude_ids)
    out: list[tuple[str, str]] = []
    for x in [x for x in load() if x.get("route") != "command" and x.get("id") not in skip][-CONTEXT_EXCHANGES:]:
        out.append(("user", str(x.get("you") or "")[:CONTEXT_TEXT]))
        if x.get("hermes"):
            out.append(("assistant", str(x.get("hermes"))[:CONTEXT_TEXT]))
    return out
