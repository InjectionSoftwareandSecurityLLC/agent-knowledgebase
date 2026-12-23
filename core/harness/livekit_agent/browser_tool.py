"""Headless Chrome (CDP) web navigation and scraping tool for KB Assistant.

Renders JavaScript-heavy pages, follows links/clicks buttons, scrolls lazy content, and extracts
visible text + links without adding any pip dependencies (uses Chrome/Chromium + websockets, the
same pattern as core/harness/ui_check.py).

Safety:
- SSRF-safe: validates the initial URL and intercepts every CDP network request via Fetch.enable,
  blocking any non-http(s) scheme or host that does not resolve to a public IP.
- Never bypasses login walls, paywalls, or anti-bot/CAPTCHA challenges: detects and reports them.
- Always kills the headless browser process and deletes its temporary profile directory on exit.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import socket
import subprocess
import tempfile
from urllib.parse import urlsplit

import httpx
import websockets

from .url_safety import is_safe_ip, is_safe_url

logger = logging.getLogger("kb-harness.browser")

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)
MAX_BROWSE_CHARS = 4500
MAX_BROWSE_LINKS = 30
NAV_TIMEOUT_S = 14.0
OVERALL_TIMEOUT_S = 25.0

_AUTH_OR_BOT_PATTERNS = (
    "authwall",
    "sign in to view",
    "join linkedin",
    "verify you are human",
    "just a moment...",
    "checking your browser",
    "captcha",
    "enable cookies and reload",
    "access denied",
)


def find_chrome() -> str | None:
    env = os.environ.get("KB_CHROME_PATH")
    for candidate in ([env] if env else []) + list(CHROME_CANDIDATES):
        if not candidate:
            continue
        found = shutil.which(candidate) if "/" not in candidate else (candidate if os.path.exists(candidate) else None)
        if found:
            return found
    return None


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _public_host(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    if not host:
        return False
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    return bool(infos) and all(is_safe_ip(info[4][0]) for info in infos)


def _is_url_allowed(url: str, host_cache: dict[str, bool]) -> bool:
    if not is_safe_url(url):
        return False
    host = (urlsplit(url).hostname or "").lower()
    if host not in host_cache:
        host_cache[host] = _public_host(url)
    return host_cache[host]


class _CDPClient:
    def __init__(self, ws, host_cache: dict[str, bool]) -> None:
        self._ws = ws
        self._host_cache = host_cache
        self._seq = 0
        self._pending: dict[int, asyncio.Future] = {}
        self._reader_task = asyncio.create_task(self._read_loop())

    async def _read_loop(self) -> None:
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                if "id" in msg:
                    fut = self._pending.pop(msg["id"], None)
                    if fut and not fut.done():
                        if "error" in msg:
                            fut.set_exception(RuntimeError(msg["error"].get("message", "CDP error")))
                        else:
                            fut.set_result(msg.get("result", {}))
                elif msg.get("method") == "Fetch.requestPaused":
                    asyncio.create_task(self._handle_paused(msg.get("params", {})))
        except Exception:
            pass
        finally:
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(RuntimeError("CDP connection closed"))
            self._pending.clear()

    async def _handle_paused(self, params: dict) -> None:
        req_id = params.get("requestId")
        req_url = (params.get("request") or {}).get("url", "")
        if not req_id:
            return
        try:
            # Allow data:/blob: inline assets; strictly gate all network URLs for SSRF.
            if req_url.startswith(("data:", "blob:", "about:")):
                await self.send("Fetch.continueRequest", requestId=req_id)
                return
            allowed = await asyncio.to_thread(_is_url_allowed, req_url, self._host_cache)
            if allowed:
                await self.send("Fetch.continueRequest", requestId=req_id)
            else:
                await self.send("Fetch.failRequest", requestId=req_id, errorReason="BlockedByClient")
        except Exception:
            pass

    async def send(self, method: str, **params) -> dict:
        self._seq += 1
        cid = self._seq
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending[cid] = fut
        await self._ws.send(json.dumps({"id": cid, "method": method, "params": params}))
        return await asyncio.wait_for(fut, timeout=NAV_TIMEOUT_S)

    async def js(self, expr: str):
        res = await self.send(
            "Runtime.evaluate",
            expression=expr,
            returnByValue=True,
            awaitPromise=True,
        )
        if "exceptionDetails" in res:
            raise RuntimeError("page script error")
        return (res.get("result") or {}).get("value")

    async def close(self) -> None:
        self._reader_task.cancel()
        try:
            await self._reader_task
        except (asyncio.CancelledError, Exception):
            pass


async def _wait_for_cdp_ws(port: int, timeout_s: float = 8.0) -> str:
    deadline = asyncio.get_running_loop().time() + timeout_s
    async with httpx.AsyncClient(timeout=1.5) as client:
        while asyncio.get_running_loop().time() < deadline:
            try:
                r = await client.get(f"http://127.0.0.1:{port}/json/list")
                if r.status_code == 200:
                    for target in r.json():
                        if target.get("type") == "page" and target.get("webSocketDebuggerUrl"):
                            return target["webSocketDebuggerUrl"]
            except Exception:
                pass
            await asyncio.sleep(0.15)
    raise RuntimeError("Headless Chrome did not start in time.")


_EXTRACT_JS = r"""(() => {
  const title = (document.title || "").trim();
  const metaDesc = (
    document.querySelector('meta[name="description"]')?.content ||
    document.querySelector('meta[property="og:description"]')?.content ||
    ""
  ).trim();
  const text = (document.body && document.body.innerText ? document.body.innerText : "")
    .replace(/\r/g, "")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  const seen = new Set();
  const links = [];
  for (const a of document.querySelectorAll("a[href]")) {
    const href = a.href || "";
    if (!href.startsWith("http://") && !href.startsWith("https://")) continue;
    const key = href.replace(/\/$/, "");
    if (seen.has(key)) continue;
    const label = (a.innerText || a.getAttribute("aria-label") || a.title || "").replace(/\s+/g, " ").trim();
    if (label.length < 2) continue;
    seen.add(key);
    links.push([label.slice(0, 120), href]);
    if (links.length >= 30) break;
  }
  return { url: location.href, title, metaDesc, text, links };
})()"""


def _filter_by_query(text: str, query: str, limit: int = MAX_BROWSE_CHARS) -> str:
    q = (query or "").strip().lower()
    if not q or not text:
        return text[:limit].rstrip() + ("..." if len(text) > limit else "")
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    hits = [p for p in paras if q in p.lower()]
    if not hits:
        return f"(no exact match for {query!r}; top of page)\n" + text[:limit].rstrip()
    joined = "\n".join(hits)
    return joined[:limit].rstrip() + ("..." if len(joined) > limit else "")


def _detect_gate(url: str, title: str, text: str) -> str:
    sample = f"{url} {title} {text[:800]}".lower()
    for pat in _AUTH_OR_BOT_PATTERNS:
        if pat in sample and len(text) < 1500:
            return (
                "This page requires sign-in or shows an anti-bot verification check; "
                "public content is limited. Try web_search for public mentions instead."
            )
    return ""


async def browse_url(
    url: str,
    *,
    click_text: str = "",
    wait_seconds: float = 2.0,
    scroll: bool = False,
    query: str = "",
) -> str:
    """Render a public web page in headless Chrome, optionally click/scroll, and extract text + links."""
    target = (url or "").strip()
    if not is_safe_url(target):
        return "Refused: only public http(s) URLs are allowed."
    if not await asyncio.to_thread(_public_host, target):
        return "Refused: host did not resolve to a public address."
    chrome = find_chrome()
    if not chrome:
        return "Headless browser unavailable on this machine (Chrome/Chromium not found). Use read_page instead."

    wait_s = max(0.5, min(float(wait_seconds or 2.0), 6.0))
    port = _pick_free_port()
    profile = tempfile.mkdtemp(prefix="kb-assistant-browse-")
    proc = None
    host_cache: dict[str, bool] = {}

    async def _run() -> str:
        nonlocal proc
        proc = subprocess.Popen(
            [
                chrome,
                "--headless=new",
                f"--remote-debugging-port={port}",
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-features=MacAppCodeSignClone",  # else Chrome leaves a ~1.5 GB app copy per launch
                "--mute-audio",
                "--window-size=1280,900",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ws_url = await _wait_for_cdp_ws(port)
        async with websockets.connect(ws_url, max_size=16 * 1024 * 1024) as ws:
            cdp = _CDPClient(ws, host_cache)
            try:
                await cdp.send("Page.enable")
                await cdp.send("Runtime.enable")
                await cdp.send("Fetch.enable", patterns=[{"urlPattern": "*"}])
                await cdp.send("Page.navigate", url=target)
                await asyncio.sleep(wait_s)
                if scroll:
                    await cdp.js("window.scrollTo(0, Math.min(document.body.scrollHeight, 2400))")
                    await asyncio.sleep(1.0)
                clicked = ""
                if (click_text or "").strip():
                    needle = json.dumps(click_text.strip().lower())
                    clicked = await cdp.js(
                        f"""(() => {{
                          const q = {needle};
                          const els = [...document.querySelectorAll('a, button, [role="button"]')];
                          const hit = els.find(el => (el.innerText || el.getAttribute('aria-label') || '').toLowerCase().includes(q));
                          if (!hit) return '';
                          hit.click();
                          return (hit.innerText || hit.getAttribute('aria-label') || '').trim().slice(0, 80);
                        }})()"""
                    ) or ""
                    if clicked:
                        await asyncio.sleep(1.8)
                data = await cdp.js(_EXTRACT_JS) or {}
            finally:
                await cdp.close()

        final_url = str(data.get("url") or target)
        if not is_safe_url(final_url):
            return "Refused: redirected to an unsafe URL."
        title = str(data.get("title") or "")
        meta = str(data.get("metaDesc") or "")
        text = str(data.get("text") or "")
        links = data.get("links") or []
        note = _detect_gate(final_url, title, text)
        parts = [f"URL: {final_url}"]
        if title:
            parts.append(f"Title: {title}")
        if meta:
            parts.append(f"Summary: {meta[:300]}")
        if clicked:
            parts.append(f"Clicked: {clicked}")
        elif (click_text or "").strip():
            parts.append(f"Click note: no button or link matched {click_text!r}")
        if note:
            parts.append(f"Note: {note}")
        parts.append("Content:\n" + (_filter_by_query(text, query) if text else "(no readable text)"))
        if links:
            parts.append("Links:\n" + "\n".join(f"- {lbl}: {href}" for lbl, href in links[:MAX_BROWSE_LINKS]))
        return "\n".join(parts)

    try:
        logger.info("browse_page: %s", urlsplit(target).hostname)
        return await asyncio.wait_for(_run(), timeout=OVERALL_TIMEOUT_S)
    except asyncio.TimeoutError:
        return "Timed out loading the page in the headless browser."
    except Exception as exc:
        logger.warning("browse_page error: %s", exc)
        return f"Could not browse the page ({type(exc).__name__})."
    finally:
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        shutil.rmtree(profile, ignore_errors=True)
