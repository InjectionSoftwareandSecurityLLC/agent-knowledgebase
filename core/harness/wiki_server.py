"""Managed KB// Wiki static site build & authenticated serve job for the harness.

Lets the maintainer build, start, and stop serving `_site/` through the harness's
authenticated `/wiki-site/` route (zero LLM tokens, works identically on macOS,
Linux, and Docker without exposing an unauthenticated sidecar port). For
standalone unauthenticated browsing outside the harness, run `kbsite.py serve`.
"""
from __future__ import annotations

import asyncio
import contextlib
import hmac
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel

from .auth import COOKIE_NAME, check_tailscale_user, session_key, verify_session_token

DEFAULT_WIKI_PORT = 8000


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_port(port: int) -> int:
    p = int(port)
    if not (1024 <= p <= 65535):
        raise HTTPException(status_code=400, detail="Port must be between 1024 and 65535.")
    return p


class WikiStartRequest(BaseModel):
    port: Optional[int] = None
    rebuild: bool = False


class WikiConfigRequest(BaseModel):
    port: Optional[int] = None
    autostart: Optional[bool] = None


class WikiServerManager:
    """Builds `_site/` via `kbsite.py build` and gates authenticated `/wiki-site/` serving."""

    def __init__(
        self,
        cfg: Any,
        kb_root: Optional[Path] = None,
        python_bin: Optional[str] = None,
        kbsite_script: Optional[Path] = None,
    ) -> None:
        self.cfg = cfg
        self.kb_root = Path(kb_root) if kb_root else Path(__file__).resolve().parents[2]
        if python_bin:
            self.python_bin = str(python_bin)
        else:
            venv_py = self.kb_root / ".venv" / "bin" / "python"
            self.python_bin = str(venv_py) if venv_py.is_file() else sys.executable
        self.kbsite_script = Path(kbsite_script) if kbsite_script else (self.kb_root / "core" / "site" / "kbsite.py")
        self.site_dir = self.kb_root / "_site"

        self._lock = asyncio.Lock()
        self._serving: bool = False
        self._started_at: Optional[str] = None
        self._build_proc: Optional[asyncio.subprocess.Process] = None
        self._build_task: Optional[asyncio.Task] = None
        self._build_status: str = "idle"  # idle | building | ok | error
        self._last_built_at: Optional[str] = None
        self._last_build_summary: str = ""
        self._last_error: str = ""
        self._start_after_build: bool = False

    def _job_cfg(self) -> dict[str, Any]:
        jobs = self.cfg.data.setdefault("jobs", {})
        w = jobs.setdefault("wiki_server", {})
        w.setdefault("port", DEFAULT_WIKI_PORT)
        w.setdefault("autostart", False)
        return w

    @property
    def configured_port(self) -> int:
        try:
            p = int(self._job_cfg().get("port", DEFAULT_WIKI_PORT))
            return p if 1024 <= p <= 65535 else DEFAULT_WIKI_PORT
        except (TypeError, ValueError):
            return DEFAULT_WIKI_PORT

    def status(self) -> dict[str, Any]:
        wcfg = self._job_cfg()
        running = self._serving
        building = self._build_task is not None and not self._build_task.done()
        site_index = self.site_dir / "index.html"
        site_exists = site_index.is_file()
        site_mtime = None
        if site_exists:
            with contextlib.suppress(OSError):
                site_mtime = datetime.fromtimestamp(site_index.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        in_docker = Path("/.dockerenv").exists()
        return {
            "ok": True,
            "running": running,
            "managed": running,
            "external": False,
            "pid": None,
            "port": self.configured_port,
            "configured_port": self.configured_port,
            "autostart": bool(wcfg.get("autostart", False)),
            "building": building,
            "build_status": "building" if building else self._build_status,
            "last_built_at": self._last_built_at or site_mtime,
            "last_build_summary": self._last_build_summary,
            "last_error": self._last_error,
            "site_exists": site_exists,
            "started_at": self._started_at if running else None,
            "in_docker": in_docker,
            "proxy_url": "/wiki-site/",
            "local_url": "/wiki-site/",
            "lan_url": None,
        }

    async def _terminate_proc(self, proc: Optional[asyncio.subprocess.Process]) -> None:
        if proc is None or proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), timeout=2.0)

    async def _run_build_bg(self) -> None:
        self._build_status = "building"
        self._last_error = ""
        try:
            proc = await asyncio.create_subprocess_exec(
                self.python_bin,
                str(self.kbsite_script),
                "build",
                "--out",
                str(self.site_dir),
                cwd=str(self.kb_root),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            self._build_proc = proc
            out_b, _ = await proc.communicate()
            out = (out_b or b"").decode("utf-8", errors="replace").strip()
            self._build_proc = None
            if proc.returncode != 0:
                self._build_status = "error"
                tail = "\n".join(out.splitlines()[-4:]) if out else f"exit code {proc.returncode}"
                self._last_error = f"Build failed: {tail}"
                self._start_after_build = False
                return
            lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
            summary = next((ln for ln in reversed(lines) if ln.lower().startswith("built ")), lines[-1] if lines else "Build complete")
            summary = re.sub(r"\s+into\s+\S+:", ":", summary)
            self._last_build_summary = summary
            self._last_built_at = _iso_now()
            self._build_status = "ok"
            if self._start_after_build:
                self._start_after_build = False
                async with self._lock:
                    self._serving = True
                    self._started_at = _iso_now()
        except asyncio.CancelledError:
            await self._terminate_proc(self._build_proc)
            self._build_proc = None
            self._build_status = "idle"
            self._start_after_build = False
            raise
        except Exception as exc:
            self._build_status = "error"
            self._last_error = str(exc)
            self._start_after_build = False

    async def start(self, port: Optional[int] = None, rebuild: bool = False) -> dict[str, Any]:
        async with self._lock:
            if port is not None:
                target_port = _validate_port(port)
                wcfg = self._job_cfg()
                if wcfg.get("port") != target_port:
                    wcfg["port"] = target_port
                    self.cfg.save()

            site_ready = (self.site_dir / "index.html").is_file()
            if rebuild or not site_ready:
                if not self.kbsite_script.is_file():
                    self._last_error = f"Missing {self.kbsite_script}"
                    raise HTTPException(status_code=500, detail=self._last_error)
                self._start_after_build = True
                if self._build_task is None or self._build_task.done():
                    self._build_task = asyncio.create_task(self._run_build_bg())
                return self.status()

            self._serving = True
            self._started_at = _iso_now()
            self._last_error = ""
            return self.status()

    async def build(self) -> dict[str, Any]:
        async with self._lock:
            if not self.kbsite_script.is_file():
                raise HTTPException(status_code=500, detail=f"Missing {self.kbsite_script}")
            if self._build_task is None or self._build_task.done():
                self._build_task = asyncio.create_task(self._run_build_bg())
            return self.status()

    async def stop(self) -> dict[str, Any]:
        async with self._lock:
            self._start_after_build = False
            if self._build_task is not None and not self._build_task.done():
                self._build_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await self._build_task
            self._serving = False
            self._started_at = None
            self._last_error = ""
            return self.status()

    async def set_config(self, port: Optional[int] = None, autostart: Optional[bool] = None) -> dict[str, Any]:
        async with self._lock:
            wcfg = self._job_cfg()
            changed = False
            if port is not None:
                p = _validate_port(port)
                if wcfg.get("port") != p:
                    wcfg["port"] = p
                    changed = True
            if autostart is not None:
                b = bool(autostart)
                if bool(wcfg.get("autostart", False)) != b:
                    wcfg["autostart"] = b
                    changed = True
            if changed:
                self.cfg.save()
            return self.status()

    async def autostart(self) -> None:
        if not self._job_cfg().get("autostart"):
            return
        with contextlib.suppress(Exception):
            await self.start(port=self.configured_port, rebuild=False)

    async def shutdown(self) -> None:
        with contextlib.suppress(Exception):
            await self.stop()


OPEN_PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="dark">
<style>body{background:#05060c;color:#2de2f5;font:16px "Share Tech Mono",monospace;padding:1rem}</style>
<title>KB// Wiki</title><p id="say">Opening the wiki.</p>
<script src="/static/page_key.js"></script><script src="/static/wiki_open.js"></script>"""


def register(app: FastAPI, cfg: Any, require_auth: Callable[..., Any]) -> WikiServerManager:
    mgr = WikiServerManager(cfg)
    app.state.wiki_server = mgr

    @app.get("/api/system/wiki")
    async def wiki_status(request: Request):
        require_auth(request, cfg.data["auth"])
        return mgr.status()

    @app.post("/api/system/wiki/start")
    async def wiki_start(body: WikiStartRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        return await mgr.start(port=body.port, rebuild=body.rebuild)

    @app.post("/api/system/wiki/stop")
    async def wiki_stop(request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        return await mgr.stop()

    @app.post("/api/system/wiki/build")
    async def wiki_build(request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        return await mgr.build()

    @app.post("/api/system/wiki/config")
    async def wiki_config(body: WikiConfigRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        return await mgr.set_config(port=body.port, autostart=body.autostart)

    # The wiki is plain linked pages, and a link can't carry the page key. So each session has its own
    # private address for it (`/wiki-site/~…/`), which the site's relative links keep. It opens nothing without
    # that session's cookie, and only reads the wiki.
    @app.get("/api/system/wiki/address")
    async def wiki_address(request: Request):
        session = require_auth(request, cfg.data["auth"])
        return {"address": f"/wiki-site/~{session_key(session, cfg.data['auth'], 'wiki')}/"}

    @app.get("/wiki-site")
    async def wiki_site_root():
        return RedirectResponse(url="/wiki-site/", status_code=307)

    @app.get("/wiki-site/{subpath:path}")
    async def wiki_site_serve(subpath: str, request: Request):
        if not subpath.startswith("~"):
            return HTMLResponse(OPEN_PAGE)
        key, slash, subpath = subpath[1:].partition("/")
        check_tailscale_user(request, cfg.data["auth"])
        session = verify_session_token(request.cookies.get(COOKIE_NAME), cfg.data["auth"])
        if not session or not hmac.compare_digest(key.encode("utf-8"), session_key(session, cfg.data["auth"], "wiki").encode("ascii")):
            return HTMLResponse(OPEN_PAGE) if not session else RedirectResponse(f"/wiki-site/{quote(subpath)}", 307)
        if not slash:
            return RedirectResponse(f"/wiki-site/~{key}/", 307)
        if not mgr.status().get("running"):
            raise HTTPException(status_code=503, detail="KB Wiki is stopped. Click Start under Settings -> Background Jobs.")
        site_root = mgr.site_dir.resolve()
        if not (site_root / "index.html").is_file():
            raise HTTPException(status_code=404, detail="KB Wiki has not been built yet. Click Start or Rebuild first.")
        rel = (subpath or "").lstrip("/")
        target = (site_root / rel).resolve() if rel else site_root
        try:
            target.relative_to(site_root)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="Forbidden") from exc
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Page not found")
        return FileResponse(target)

    return mgr
