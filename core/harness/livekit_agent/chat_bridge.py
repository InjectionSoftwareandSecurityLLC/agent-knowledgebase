"""Chat mode: each spoken turn goes to a harness chat over the harness's loopback bridge.

The harness starts this worker with KB_HARNESS_BRIDGE_TOKEN in its environment and puts the
bridge URL (always 127.0.0.1) in the job metadata. The token is only ever sent to a loopback
URL. The bridge streams NDJSON events: {"type": "ack"|"reply"|"error"|"working", "text": ...}.
"""
import base64
import copy
import json
import os
import time
from collections.abc import AsyncIterator
from urllib.parse import urlsplit

import httpx

TOKEN_ENV = "KB_HARNESS_BRIDGE_TOKEN"
TURN_PATH = "/api/livekit/bridge/turn"
CANCEL_PATH = "/api/livekit/bridge/cancel"
RENAME_PATH = "/api/livekit/bridge/rename"
CHATS_PATH = "/api/livekit/bridge/chats"
COLAB_PATH = "/api/livekit/bridge/colab"
AGENTS_PATH = "/api/livekit/bridge/agents"
RECALL_PATH = "/api/livekit/bridge/recall"
RECORD_VOICE_PATH = "/api/livekit/bridge/record_voice"
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
CHATS_CACHE_TTL_S = 4.0
_CHATS_CACHE: dict[tuple[str, str], tuple[float, list[dict]]] = {}


def is_loopback_url(url: str) -> bool:
    try:
        parts = urlsplit(url or "")
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and parts.hostname in LOOPBACK_HOSTS


async def stream_turn(
    bridge_url: str,
    session_id: str,
    text: str,
    frame: bytes | None = None,
    *,
    interrupt: bool = True,
    queue: bool = False,
) -> AsyncIterator[dict]:
    """Send one spoken turn to a harness chat and yield the bridge's events."""
    token = os.environ.get(TOKEN_ENV, "")
    if not token or not is_loopback_url(bridge_url):
        yield {"type": "error", "text": "I can't reach the harness right now."}
        return
    body = {
        "session_id": session_id,
        "text": text,
        "frame_b64": base64.b64encode(frame).decode("ascii") if frame else "",
        "interrupt": bool(interrupt),
        "queue": bool(queue),
    }
    # Loopback only (checked above); the harness may use a self-signed cert on 127.0.0.1.
    timeout = httpx.Timeout(15.0, read=None)
    async with httpx.AsyncClient(timeout=timeout, verify=False) as client:
        async with client.stream(
            "POST", bridge_url.rstrip("/") + TURN_PATH, json=body, headers={"X-KB-Bridge": token}
        ) as resp:
            if resp.status_code != 200:
                yield {"type": "error", "text": "The harness refused that request."}
                return
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(event, dict):
                    yield event


async def fire_turn(
    bridge_url: str,
    session_id: str,
    text: str,
    frame: bytes | None = None,
    *,
    interrupt: bool = True,
    queue: bool = False,
    wait_ack_s: float = 2.0,
) -> dict:
    """Dispatch a turn to a harness chat and return quickly once accepted/acked (the harness's
    _deliver task keeps running the turn in the background even after the HTTP stream closes)."""
    import asyncio

    gen = stream_turn(bridge_url, session_id, text, frame, interrupt=interrupt, queue=queue)
    try:
        try:
            ev = await asyncio.wait_for(gen.__anext__(), timeout=wait_ack_s)
            return ev if isinstance(ev, dict) else {"type": "ack", "text": ""}
        except asyncio.TimeoutError:
            return {"type": "started", "text": ""}
        except StopAsyncIteration:
            return {"type": "started", "text": ""}
    finally:
        try:
            await gen.aclose()
        except Exception:
            pass


async def cancel_chat(bridge_url: str, session_id: str) -> dict:
    """Cancel a running turn in a harness chat via the loopback bridge."""
    token = os.environ.get(TOKEN_ENV, "")
    if not token or not is_loopback_url(bridge_url):
        return {"ok": False, "detail": "I can't reach the harness right now."}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0), verify=False) as client:
            resp = await client.post(
                bridge_url.rstrip("/") + CANCEL_PATH,
                json={"session_id": session_id},
                headers={"X-KB-Bridge": token},
            )
        data = resp.json() if resp.content else {}
        return data if isinstance(data, dict) else {"ok": False}
    except (httpx.HTTPError, ValueError):
        return {"ok": False, "detail": "I couldn't reach the harness to cancel that chat."}


async def rename_chat(bridge_url: str, session_id: str, title: str) -> dict:
    """Rename a harness chat via the loopback bridge."""
    token = os.environ.get(TOKEN_ENV, "")
    if not token or not is_loopback_url(bridge_url):
        return {"ok": False, "detail": "I can't reach the harness right now."}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0), verify=False) as client:
            resp = await client.post(
                bridge_url.rstrip("/") + RENAME_PATH,
                json={"session_id": session_id, "title": title},
                headers={"X-KB-Bridge": token},
            )
        data = resp.json() if resp.content else {}
        return data if isinstance(data, dict) else {"ok": False}
    except (httpx.HTTPError, ValueError):
        return {"ok": False, "detail": "I couldn't reach the harness to rename that chat."}


async def agents_command(bridge_url: str, op: str, agent: str = "", text: str = "") -> dict:
    """List, read, message or stop any agent or subagent of the harness's chats."""
    token = os.environ.get(TOKEN_ENV, "")
    if not token or not is_loopback_url(bridge_url):
        return {"ok": False, "error": "I can't reach the harness right now."}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0), verify=False) as client:
            resp = await client.post(bridge_url.rstrip("/") + AGENTS_PATH, json={"op": op, "agent": agent, "text": text},
                                     headers={"X-KB-Bridge": token})
        data = resp.json() if resp.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        data = {}
    return data if isinstance(data, dict) and data else {"ok": False, "error": "I couldn't reach the harness."}


def format_agents_reply(op: str, data: dict) -> str:
    """What the assistant says about an agents_command result."""
    if not data.get("ok"):
        return str(data.get("error") or "That didn't work.")
    if op == "list":
        rows = [(c["title"], a) for c in data.get("chats") or [] for a in c.get("agents") or []]
        live = [r for r in rows if r[1].get("state") == "running"]
        if not rows:
            return "No chat has any subagents yet."
        shown = live or sorted(rows, key=lambda r: r[1].get("started") or 0)[-5:]
        lines = "; ".join(f"\"{a['label']}\" in the chat \"{title}\", {a['state']}" for title, a in shown[:8])
        return (f"{len(live)} running: {lines}." if live else f"None are running. Most recent: {lines}.")
    if op == "show":
        said = [e for e in data.get("entries") or [] if e.get("who") == "agent" and e.get("text")]
        step = next((e.get("label") for e in reversed(data.get("entries") or [])
                     if e.get("who") == "tool" and e.get("state") == "active"), "")
        words = " ".join(str(said[-1]["text"]).split())[:900] if said else "Nothing said yet."
        return f"\"{data['agent']}\" is {data['state']}." + (f" Now: {step}." if step else "") + f" It last said: {words}"
    return f"\"{data['agent']}\": {data.get('detail') or 'done.'}"


async def list_chats(bridge_url: str) -> list[dict]:
    """Recent harness chats (id, title, running, adapter, mode, last_user, last_brief)."""
    token = os.environ.get(TOKEN_ENV, "")
    if not token or not is_loopback_url(bridge_url):
        return []
    key = (bridge_url.rstrip("/"), token)
    hit = _CHATS_CACHE.get(key)
    if hit is not None and time.monotonic() - hit[0] < CHATS_CACHE_TTL_S:
        return copy.deepcopy(hit[1])
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0), verify=False) as client:
            resp = await client.get(bridge_url.rstrip("/") + CHATS_PATH, headers={"X-KB-Bridge": token})
        if resp.status_code != 200:
            return []
        data = resp.json()
    except (httpx.HTTPError, ValueError):
        return []
    chats = data.get("chats") if isinstance(data, dict) else None
    cleaned = [c for c in chats or [] if isinstance(c, dict) and c.get("id")]
    _CHATS_CACHE[key] = (time.monotonic(), copy.deepcopy(cleaned))
    return cleaned


async def colab_gpu(
    bridge_url: str, action: str = "status", profile: str = "", minutes: int = 0
) -> dict:
    """Call the harness's loopback Colab GPU controller for voice management."""
    token = os.environ.get(TOKEN_ENV, "")
    if not token or not is_loopback_url(bridge_url):
        return {"ok": False, "detail": "I can't reach the harness right now."}
    payload: dict = {"action": (action or "status").strip().lower()}
    if profile:
        payload["profile"] = profile.strip().lower()
    if minutes and int(minutes) > 0:
        payload["minutes"] = int(minutes)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0), verify=False) as client:
            resp = await client.post(
                bridge_url.rstrip("/") + COLAB_PATH,
                json=payload,
                headers={"X-KB-Bridge": token},
            )
        data = resp.json() if resp.content else {}
        if resp.status_code != 200 and isinstance(data, dict):
            return {"ok": False, "detail": data.get("detail") or f"HTTP {resp.status_code}"}
        return data if isinstance(data, dict) else {"ok": False, "detail": "Invalid response from harness."}
    except (httpx.HTTPError, ValueError):
        return {"ok": False, "detail": "I couldn't reach the harness Colab controller."}


def format_colab_reply(action: str, data: dict, minutes: int = 0) -> str:
    """Turn a Colab GPU controller JSON payload into a concise spoken reply."""
    if not isinstance(data, dict) or not data.get("ok"):
        return str((data or {}).get("detail") or "I couldn't complete that Colab GPU action.")

    act = (action or "status").strip().lower()
    hw = data.get("hardware") or "GPU"
    model = data.get("model") or "the model"
    state = data.get("state") or "stopped"
    profiles = data.get("profiles") if isinstance(data.get("profiles"), list) else []

    if act == "profiles":
        if not profiles:
            return "No Colab GPU models are configured."
        parts = []
        for p in profiles:
            st = p.get("state") or "stopped"
            lbl = p.get("label") or p.get("id")
            parts.append(f"{lbl} ({st})")
        return "Configured Colab models: " + "; ".join(parts) + "."

    if act == "status":
        if not data.get("installed") or not data.get("signed_in") or not data.get("colab_access"):
            return str(data.get("auth_message") or "Colab GPU is not ready. Check Google sign-in and Colab access.")
        if state == "starting":
            line = f" {data['last_line']}" if data.get("last_line") else ""
            return f"Your Colab {hw} GPU is starting up.{line}"
        if state == "stopping":
            return "Your Colab GPU is stopping."
        live = [p for p in profiles if p.get("state") in ("running", "loading")]
        if live:
            chunks = []
            for p in live:
                lbl = p.get("label") or p.get("id")
                rem = p.get("watchdog_remaining_min")
                rem_s = f", auto-stop in {rem} minutes" if isinstance(rem, int) else ""
                if p.get("state") == "running":
                    ctx = f" with {round(p['live_n_ctx'] / 1024)}K context" if isinstance(p.get("live_n_ctx"), int) else ""
                    chunks.append(f"{lbl} is live and healthy{ctx}{rem_s}")
                else:
                    chunks.append(f"{lbl} is up, tunnel {p.get('tunnel_state') or 'connecting'}")
            return "; ".join(chunks) + "."
        if state == "running":
            rem = data.get("watchdog_remaining_min")
            rem_s = f", auto-stop in {rem} minutes" if isinstance(rem, int) else ""
            return f"Your Colab {hw} GPU is running {model} and healthy{rem_s}."
        if state == "degraded":
            tstate = data.get("tunnel_state") or "connecting"
            return f"Your Colab {hw} session is up, tunnel is {tstate}, still waiting for the model server."
        names = ", ".join(str(p.get("id")) for p in profiles) if profiles else "free, a100"
        bal = f" Balance is {data['balance']}." if data.get("balance") else ""
        return f"All Colab GPUs are stopped ({names}). Google sign-in and Colab access are verified.{bal}"

    if act == "start":
        if state == "running":
            return f"Your Colab {hw} GPU is already running."
        return f"Starting your Colab {hw} GPU ({data.get('profile') or 'free'}) now. It will take a few minutes to provision and load the model."

    if act == "stop":
        if data.get("running"):
            return "Stopping your Colab GPU now."
        return "Your Colab GPU is stopped."

    if act == "extend":
        mins = minutes or data.get("watchdog_remaining_min") or 60
        return f"Auto-stop timer reset to {mins} minutes from now."

    if act == "restart":
        return f"Restarting the model server on your Colab {hw} GPU."

    if act in ("tunnel", "reset_tunnel", "reset-tunnel", "reconnect"):
        return "Reconnected the Colab SSH tunnel."


async def recall_memory(
    bridge_url: str,
    query: str,
    *,
    scope: str = "all",
    limit: int = 5,
) -> str:
    """Query the harness's shared FTS5 chat/voice memory and Knowledgebase over loopback."""
    token = os.environ.get(TOKEN_ENV, "")
    if not token or not is_loopback_url(bridge_url):
        return "Shared KB & chat recall is unavailable right now."
    q = (query or "").strip()
    if not q:
        return "Provide a search query."
    try:
        async with httpx.AsyncClient(timeout=10.0, verify=False) as client:
            resp = await client.post(
                bridge_url.rstrip("/") + RECALL_PATH,
                json={"query": q, "scope": scope or "all", "limit": int(limit)},
                headers={"X-KB-Bridge": token},
            )
            if resp.status_code != 200:
                return "Couldn't search shared history right now."
            data = resp.json()
            return str(data.get("summary") or "No matching history or KB articles found.")
    except (httpx.HTTPError, ValueError):
        return "Couldn't reach the harness for memory recall."


async def sync_voice_turn(
    bridge_url: str,
    turn_id: str,
    route: str = "general",
    tools_used: list[str] | None = None,
) -> bool:
    """Mirror a recorded voice exchange into harness.db (FTS5) + Efficiency Engine over loopback."""
    token = os.environ.get(TOKEN_ENV, "")
    if not token or not is_loopback_url(bridge_url):
        return False
    try:
        async with httpx.AsyncClient(timeout=6.0, verify=False) as client:
            resp = await client.post(
                bridge_url.rstrip("/") + RECORD_VOICE_PATH,
                json={"turn_id": turn_id, "route": route, "tools_used": list(tools_used or [])},
                headers={"X-KB-Bridge": token},
            )
            return resp.status_code == 200
    except httpx.HTTPError:
        return False

    return str(data.get("last_line") or "Done.")
