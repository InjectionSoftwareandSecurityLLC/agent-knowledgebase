"""Interactive PTY WebSocket terminal for KB Harness.

Spawns the user's shell inside an allowlisted workspace directory attached to
a real POSIX PTY, streams raw ANSI output over WebSocket, accepts keystrokes
and resize events, and cleans up the process group cleanly on disconnect.
"""
import asyncio
import codecs
import json
import os
import signal
import struct
from pathlib import Path

try:
    import fcntl
    import pty
    import termios
except ImportError:  # Windows does not provide POSIX PTY modules.
    fcntl = None  # type: ignore[assignment]
    pty = None  # type: ignore[assignment]
    termios = None  # type: ignore[assignment]

from fastapi import WebSocket, WebSocketDisconnect


def _set_winsize(fd: int, rows: int, cols: int) -> None:
    rows = max(4, min(200, int(rows)))
    cols = max(16, min(400, int(cols)))
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    try:
        fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)
    except OSError:
        pass


async def run_pty_websocket(ws: WebSocket, cwd: Path, cols: int = 100, rows: int = 28) -> None:
    """Attach an already-accepted WebSocket to a fresh PTY shell in `cwd`."""
    if pty is None or fcntl is None or termios is None:
        await ws.send_json({
            "type": "output",
            "data": "\r\nInteractive PTY terminal is not yet supported on native Windows (use your host terminal or WSL).\r\n",
        })
        await ws.close()
        return
    master_fd, slave_fd = pty.openpty()
    _set_winsize(master_fd, rows, cols)

    shell = os.environ.get("SHELL") or "/bin/zsh"
    if not os.path.isfile(shell):
        shell = "/bin/sh"

    env = dict(os.environ)
    env["TERM"] = "xterm-256color"
    env["COLORTERM"] = "truecolor"
    env.setdefault("LANG", "en_US.UTF-8")

    def _preexec() -> None:
        os.setsid()
        try:
            fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)
        except OSError:
            pass

    proc = await asyncio.create_subprocess_exec(
        shell,
        "-i",
        cwd=str(cwd),
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        env=env,
        preexec_fn=_preexec,
    )
    os.close(slave_fd)

    loop = asyncio.get_running_loop()
    out_q: asyncio.Queue[bytes | None] = asyncio.Queue(maxsize=256)
    closed = False

    def _on_pty_readable() -> None:
        nonlocal closed
        try:
            data = os.read(master_fd, 8192)
            if not data:
                closed = True
                loop.remove_reader(master_fd)
                out_q.put_nowait(None)
                return
            try:
                out_q.put_nowait(data)
            except asyncio.QueueFull:
                pass
        except OSError:
            closed = True
            try:
                loop.remove_reader(master_fd)
            except Exception:
                pass
            try:
                out_q.put_nowait(None)
            except asyncio.QueueFull:
                pass

    loop.add_reader(master_fd, _on_pty_readable)

    async def _pump_out() -> None:
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while True:
            chunk = await out_q.get()
            if chunk is None:
                tail = decoder.decode(b"", final=True)
                if tail:
                    await ws.send_json({"type": "output", "data": tail})
                break
            text = decoder.decode(chunk, final=False)
            if text:
                await ws.send_json({"type": "output", "data": text})

    async def _pump_in() -> None:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                os.write(master_fd, raw.encode("utf-8", errors="replace"))
                continue
            mtype = msg.get("type")
            if mtype == "input":
                data = str(msg.get("data") or "")
                if data:
                    os.write(master_fd, data.encode("utf-8", errors="replace"))
            elif mtype == "resize":
                _set_winsize(master_fd, int(msg.get("rows", 28)), int(msg.get("cols", 100)))
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGWINCH)
                except OSError:
                    pass
            elif mtype == "ping":
                await ws.send_json({"type": "pong"})

    out_task = asyncio.create_task(_pump_out())
    in_task = asyncio.create_task(_pump_in())
    try:
        done, pending = await asyncio.wait({out_task, in_task}, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for t in done:
            try:
                t.result()
            except WebSocketDisconnect:
                pass
            except Exception:
                pass
    finally:
        if not closed:
            try:
                loop.remove_reader(master_fd)
            except Exception:
                pass
        try:
            os.close(master_fd)
        except OSError:
            pass
        if proc.returncode is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGHUP)
            except OSError:
                try:
                    proc.terminate()
                except ProcessLookupError:
                    pass
            try:
                await asyncio.wait_for(proc.wait(), timeout=2.0)
            except asyncio.TimeoutError:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except OSError:
                    proc.kill()
                await proc.wait()
