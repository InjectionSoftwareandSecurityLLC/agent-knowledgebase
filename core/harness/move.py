#!/usr/bin/env python3
"""Move everything to another machine: the knowledgebase, the harness, its apps, and your agents' settings and chats.

  kb-tool move list                    what would be packed, how big, and what is left out
  kb-tool move pack [--out FILE] [--skip PATH]... [--also PATH]...
                                       one file with all of it, only readable by you (default ~/kb-move.tar.gz)
  on the new machine, next to that file:
      tar xzf kb-move.tar.gz && ./kb-move/restore
  kb-tool move finish                  what the restore ends with, and safe to run again: it does what isn't done
                                       yet and says what only you can do (sign-ins)

Everything goes back to the same place under your home folder, whatever the two homes are called. Something that
is already there is renamed to `NAME.before-move`, never overwritten. Uncommitted work, private files that git
ignores and full git history come along. What a machine makes for itself (.venv, node_modules, caches, logs,
the built wiki) doesn't; `finish` makes the knowledgebase's again.

The file holds passwords' hashes, keys and sign-in tokens. Send it over Tailscale (`tailscale file cp`), and delete
it afterwards. SSH keys and what is in the macOS Keychain stay behind.

Something new keeps its data outside the knowledgebase and app_workspace? Add its folder to SETTINGS.
Restoring needs only Python's standard library, because the new machine has nothing yet.
"""
from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

VERSION = 1
FOLDER = "kb-move"
CHATS = ".claude/projects"
# Folders and files under the home folder that hold settings, and what in them stays behind.
SETTINGS: dict[str, tuple[str, ...]] = {
    ".config/kb-harness": ("filtered_output", "logs", "parallel", "theme-inbox", "*.pid", "*.lock", "disk_halt.json"),
    ".config/colab-cli": ("*.log", "*.lock"),
    ".config/colab-deepseek": ("*.log", "tunnel.state"),
    ".config/opencode": (),
    ".config/git": (),
    ".gitconfig": (),
    ".claude/CLAUDE.md": (),
    ".claude/settings.json": (),
    ".gemini/GEMINI.md": (),
    ".gemini/settings.json": (),
    ".gemini/projects.json": (),
    ".gemini/google_accounts.json": (),
    ".gemini/oauth_creds.json": (),
    ".gemini/config": (),
    ".local/share/opencode": ("repos", "snapshot", "log", "tool-output"),
    ".pi": ("agent/bin",),
}
MADE_AGAIN = {"node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".DS_Store"}
PACKAGES = {  # program -> Arch package
    "git": "git", "python3": "python", "uv": "uv", "node": "nodejs", "npm": "npm", "docker": "docker",
    "tailscale": "tailscale", "curl": "curl",
}

RESTORE = r"""#!/usr/bin/env bash
# Puts everything in this folder where it belongs, then sets the machine up. Safe to run again.
set -eu
cd "$(dirname "$0")"
if [ "$(id -u)" = 0 ]; then echo "Run this as yourself, not as root."; exit 1; fi
missing=""; packages=""
for pair in @PAIRS@; do
  command -v "${pair%%=*}" >/dev/null 2>&1 || { missing="$missing ${pair%%=*}"; packages="$packages ${pair#*=}"; }
done
if [ -n "$missing" ]; then
  if command -v pacman >/dev/null 2>&1; then
    echo "Installing:$packages"
    # shellcheck disable=SC2086
    sudo pacman -S --needed --noconfirm $packages || echo "Some packages didn't install. Run 'sudo pacman -Syu', then this again."
  else
    echo "Not installed:$missing. Install what you can with this system's package manager, then run this again if it stops."
  fi
fi
if [ "$(uname)" = Linux ] && [ -d /run/systemd/system ]; then
  for unit in docker tailscaled; do
    systemctl is-active -q "$unit" || sudo systemctl enable --now "$unit" || true
  done
  id -nG | grep -qw docker || ! getent group docker >/dev/null || sudo usermod -aG docker "$(id -un)" || true
fi
exec python3 move.py restore "$@"
"""


def chat_name(folder: str) -> str:
    """The name Claude Code gives a project's folder of chats."""
    return re.sub(r"[^A-Za-z0-9]", "-", folder)


def state_value(kb: Path, key: str) -> str:
    state = kb / "core" / "state.md"
    m = re.search(rf"^\|\s*{key}\s*\|\s*`?([^`|]+?)`?\s*\|$", state.read_text(encoding="utf-8"), re.MULTILINE) if state.is_file() else None
    return "" if not m or m[1].strip().lower() == "none" else m[1].strip()


def under(home: Path, raw: str) -> Path:
    return home / raw[2:] if raw.startswith("~/") else Path(raw)


# ---------------------------------------------------------------- what to pack


def projects(home: Path, kb: Path, also: list[str]) -> list[Path]:
    """The knowledgebase, everything in app_workspace, and the projects and workspaces it knows elsewhere."""
    found = [kb]
    if raw := state_value(kb, "app_workspace"):
        folder = under(home, raw)
        found += sorted(p for p in folder.iterdir() if p.name not in MADE_AGAIN) if folder.is_dir() else []
    maps = kb / "skills" / "projects" / "SKILL.md"
    if maps.is_file():
        found += [under(home, p) for p in re.findall(r"^\|[^|]*\|\s*`(~/[^`]+)`", maps.read_text(encoding="utf-8"), re.MULTILINE)]
    with contextlib.suppress(OSError, ValueError):
        config = json.loads((home / ".config/kb-harness/config.json").read_text(encoding="utf-8"))
        found += [Path(w["path"]) for w in config.get("workspaces") or [] if w.get("path")]
    found += [under(home, a).absolute() for a in also]
    workspace = under(home, raw) if raw else None
    out: list[Path] = []
    for p in found:
        if p == workspace or p == home or home not in p.parents or not os.path.lexists(p):
            continue
        if not any(p == q or q in p.parents for q in out):
            out.append(p)
    return out


def matches(rel: str, patterns: tuple[str, ...]) -> bool:
    return any(rel == p or (p.startswith("*") and rel.endswith(p[1:])) for p in patterns)


def walk(top: Path, skip: Callable[[Path], bool]) -> Iterator[Path]:
    """Every file, link and empty folder below `top` that a machine doesn't make for itself."""
    if top.is_symlink() or not top.is_dir():
        yield top
        return
    names = sorted(os.scandir(top), key=lambda e: e.name)
    if not names:
        yield top
    for e in names:
        p = Path(e.path)
        if e.name in MADE_AGAIN or skip(p):
            continue
        if e.is_dir(follow_symlinks=False):
            if os.path.lexists(p / "pyvenv.cfg") or (e.name == "target" and (top / "Cargo.toml").exists()):
                continue
            yield from walk(p, skip)
        elif e.is_symlink() or e.is_file():
            yield p


def is_sqlite(p: Path) -> bool:
    if p.suffix not in (".db", ".sqlite", ".sqlite3") or p.is_symlink():
        return False
    with contextlib.suppress(OSError), p.open("rb") as f:
        return f.read(15) == b"SQLite format 3"
    return False


def plan(home: Path, kb: Path, skip: list[str], also: list[str]) -> list[dict]:
    """What to pack: a path under the home folder, its files, and whether they are settings (which name this home)."""
    dropped = [under(home, s).absolute() for s in skip]
    out = []

    def add(p: Path, kind: str, leave: tuple[str, ...] = ()) -> None:
        if p in dropped or not os.path.lexists(p):
            return

        def skipped(q: Path) -> bool:
            if q in dropped or (p == kb and q == kb / "_site") or q.name.endswith(("-wal", "-shm", "-journal")) and is_sqlite(q.with_name(q.name.rsplit("-", 1)[0])):
                return True
            # The links to the knowledgebase's skills are made again by setup.sh.
            return matches(q.relative_to(p).as_posix(), leave) or (kind == "settings" and q.is_symlink() and kb in Path(os.path.realpath(q)).parents)

        files = list(walk(p, skipped))
        out.append({"path": p.relative_to(home).as_posix(), "kind": kind, "files": files, "bytes": sum(f.lstat().st_size for f in files)})

    moving = projects(home, kb, also)
    for p in moving:
        add(p, "project")
    for rel, leave in SETTINGS.items():
        add(home / rel, "settings", leave)
    kept = [chat_name(str(p)) for p in moving if p not in dropped]
    for folder in sorted((home / CHATS).glob("*")):
        if any(folder.name == k or folder.name.startswith(k + "-") for k in kept):
            add(folder, "chats")
    return out


def left_out(home: Path, entries: list[dict]) -> list[str]:
    packed = {e["path"] for e in entries}
    chats = [f"~/{CHATS}/{p.name}" for p in sorted((home / CHATS).glob("*")) if f"{CHATS}/{p.name}" not in packed]
    other = [f"~/{p}" for p in (".ssh", ".gemini/antigravity", ".gemini/antigravity-cli") if (home / p).exists()]
    return other + chats


# ---------------------------------------------------------------- packing


def uv_tools() -> list[str]:
    with contextlib.suppress(subprocess.SubprocessError, OSError):
        r = subprocess.run(["uv", "tool", "list"], capture_output=True, text=True, timeout=30, check=False)
        return re.findall(r"^([A-Za-z0-9._-]+) v", r.stdout, re.MULTILINE)
    return []


def pack(home: Path, kb: Path, out: Path, skip: list[str], also: list[str], tools: list[str] | None = None) -> dict:
    entries = [e for e in plan(home, kb, [*skip, str(out)], also) if e["files"]]
    size = sum(e["bytes"] for e in entries)
    if shutil.disk_usage(out.parent).free < size + 10 * 10**9:
        raise SystemExit(f"This needs up to {size / 1e9:.1f} GB in {out.parent}, and 10 GB must stay free.")
    manifest = {"version": VERSION, "home": str(home), "kb": kb.relative_to(home).as_posix(), "host": socket.gethostname(),
                "entries": [{"path": e["path"], "kind": e["kind"]} for e in entries], "uv_tools": tools or []}
    part = out.with_name(out.name + ".part")
    changed: list[str] = []
    try:
        with open(os.open(part, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as raw, \
                tarfile.open(fileobj=raw, mode="w:gz", compresslevel=1) as tar, tempfile.TemporaryDirectory(prefix="kb-move-") as tmp:

            def text(name: str, content: str, mode: int) -> None:
                f = Path(tmp) / "text"
                f.write_text(content, encoding="utf-8")
                info = tar.gettarinfo(f, f"{FOLDER}/{name}")
                info.mode = mode
                with f.open("rb") as data:
                    tar.addfile(info, data)

            text("restore", RESTORE.replace("@PAIRS@", " ".join(f"{k}={v}" for k, v in PACKAGES.items())), 0o755)
            text("move.py", Path(__file__).read_text(encoding="utf-8"), 0o644)
            text("manifest.json", json.dumps(manifest, indent=2), 0o600)
            for e in entries:
                for f in e["files"]:
                    name = f"{FOLDER}/home/{f.relative_to(home).as_posix()}"
                    try:
                        if is_sqlite(f):  # it may be in use: take one consistent copy
                            copy = Path(tmp) / "copy.db"
                            copy.unlink(missing_ok=True)
                            with contextlib.closing(sqlite3.connect(f"{f.as_uri()}?mode=ro", uri=True, timeout=20)) as a, contextlib.closing(sqlite3.connect(copy)) as b:
                                a.backup(b)
                            info = tar.gettarinfo(copy, name)
                            info.mode = f.stat().st_mode & 0o777
                            with copy.open("rb") as data:
                                tar.addfile(info, data)
                        else:
                            tar.add(f, name, recursive=False)
                    except (OSError, sqlite3.Error) as exc:
                        if isinstance(exc, OSError) and exc.errno == 28:
                            raise
                        changed.append(f"{f}: {exc}")
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return {"file": str(out), "bytes": out.stat().st_size, "entries": entries, "not_read": changed}


# ---------------------------------------------------------------- putting it back


def rename_home(top: Path, old: str, new: str) -> None:
    """Point settings and chats at this machine's home folder."""
    pattern = re.compile(re.escape(old.encode()) + rb"(?![A-Za-z0-9_.-])")
    for p in [top] if top.is_file() else [q for q in top.rglob("*") if q.is_file() and not q.is_symlink()]:
        data = p.read_bytes()
        if old.encode() not in data or b"\0" in data[:8192]:
            continue
        times = p.stat()
        p.write_bytes(pattern.sub(lambda _: new.encode(), data))
        os.utime(p, ns=(times.st_atime_ns, times.st_mtime_ns))  # chats are listed by their time


def fix_config(folder: Path, old: str, new: str) -> None:
    config = folder / "config.json"
    if config.is_file():
        data = json.loads(config.read_text(encoding="utf-8"))
        overrides = (data.get("adapters") or {}).get("binary_overrides")
        if isinstance(overrides, dict):  # where the old machine kept its programs
            data["adapters"]["binary_overrides"] = {k: v for k, v in overrides.items() if v and Path(v).exists()}
        config.write_text(json.dumps(data, indent=2), encoding="utf-8")
    if (folder / "harness.db").is_file():
        with contextlib.closing(sqlite3.connect(folder / "harness.db")) as db, db, contextlib.suppress(sqlite3.OperationalError):
            db.execute("UPDATE sessions SET backend_session_id = replace(backend_session_id, ?, ?) WHERE instr(backend_session_id, ?)", (old + "/", new + "/", old + "/"))


def restore(here: Path, home: Path) -> Path:
    """Move what was unpacked into place. Run again, it goes on with what is left. Returns the knowledgebase."""
    manifest = json.loads((here / "manifest.json").read_text(encoding="utf-8"))
    if manifest["version"] != VERSION:
        raise SystemExit("This was packed by another version of move.py. Pack it again.")
    old, new, kb = manifest["home"], str(home), home / manifest["kb"]
    for e in manifest["entries"]:
        src, rel = here / "home" / e["path"], e["path"]
        if not os.path.lexists(src):
            continue  # done by an earlier run
        if old != new:
            if e["kind"] != "project":
                rename_home(src, old, new)
            if rel == ".config/kb-harness":
                fix_config(src, old, new)
            if e["kind"] == "chats":
                rel = f"{CHATS}/{chat_name(new)}{src.name[len(chat_name(old)):]}"
            for link in [src] if src.is_symlink() else [q for q in src.rglob("*") if q.is_symlink()] if src.is_dir() else []:
                target = os.readlink(link)
                if target.startswith(old + "/"):
                    link.unlink()
                    link.symlink_to(new + target[len(old):])
        dst = home / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if os.path.lexists(dst):
            aside, n = dst.with_name(dst.name + ".before-move"), 2
            while os.path.lexists(aside):
                aside, n = dst.with_name(f"{dst.name}.before-move-{n}"), n + 1
            dst.rename(aside)
            print(f"  kept     ~/{aside.relative_to(home)} (it was already here)")
        shutil.move(src, dst)
        print(f"  restored ~/{rel}")
    for private in (".config/kb-harness", ".pi"):
        if (home / private).is_dir():
            (home / private).chmod(0o700)
    if manifest.get("uv_tools"):
        (home / ".config/kb-harness").mkdir(parents=True, exist_ok=True)
        (home / ".config/kb-harness/uv_tools.json").write_text(json.dumps(manifest["uv_tools"]), encoding="utf-8")
    return kb


# ---------------------------------------------------------------- setting the machine up


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status < 500
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except (OSError, ValueError):
        return False


class Setup:
    """Each step looks first, does only what is missing, and never stops the ones after it."""

    def __init__(self, home: Path, kb: Path) -> None:
        self.home, self.kb = home, kb
        self.python = kb / ".venv" / "bin" / "python"
        self.config = home / ".config" / "kb-harness"
        self.linux = sys.platform.startswith("linux")
        self.todo: list[str] = []
        self.failed = 0
        with contextlib.suppress(OSError, ValueError):
            self.data = json.loads((self.config / "config.json").read_text(encoding="utf-8"))
        self.data = getattr(self, "data", {})
        self.port = int(self.data.get("port") or 8787)
        os.environ["PATH"] = os.pathsep.join([str(home / ".local/bin"), str(home / ".opencode/bin"), os.environ.get("PATH", "")])

    def call(self, *argv: object, cwd: Path | None = None, timeout: int = 900) -> tuple[bool, str]:
        try:
            r = subprocess.run([str(a) for a in argv], cwd=cwd or self.kb, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors="replace", timeout=timeout, check=False)
            return r.returncode == 0, r.stdout.strip()
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)

    def step(self, name: str, done: bool, *argvs: list, cwd: Path | None = None, timeout: int = 900) -> bool:
        if done:
            print(f"  ok       {name}")
            return True
        print(f"  doing    {name} …", flush=True)
        for argv in argvs:
            ok, out = self.call(*argv, cwd=cwd, timeout=timeout)
            if not ok:
                self.failed += 1
                print(f"  FAILED   {name}: {' '.join(map(str, argv))[:120]}\n" + "\n".join("           " + line for line in out.splitlines()[-6:]))
                return False
        print(f"  ok       {name}")
        return True

    def run(self) -> int:
        self.environments()
        self.agents()
        self.service()
        self.tailscale()
        self.check()
        return 1 if self.failed else 0

    def environments(self) -> None:
        works = self.python.exists() and self.call(self.python, "-c", "import fastapi, markdown_it, jwt")[0]
        setup = self.kb / "core/skills/setup/setup.sh"
        self.step("the knowledgebase's Python environment", works, ["bash", setup, "--venv"])
        self.step("the agents' links to the knowledgebase", self.call("bash", setup, "--check")[0], ["bash", setup])
        self.launcher()
        self.step("the wiki site", (self.kb / "_site/index.html").exists(), [self.python, "core/site/kbsite.py", "build"], timeout=1800)
        with contextlib.suppress(OSError, ValueError):
            for tool in json.loads((self.config / "uv_tools.json").read_text(encoding="utf-8")):
                self.step(tool, (self.home / ".local/share/uv/tools" / tool).exists(), ["uv", "tool", "install", "-q", tool])

    def launcher(self) -> None:
        """`kb-tool` for an ordinary terminal; inside harness chats it is there already."""
        script = self.home / ".local/bin/kb-tool"
        text = f'#!/bin/sh\ncd "{self.kb}" && exec .venv/bin/python -m core.harness.kb_cli "$@"\n'
        if os.path.lexists(script) and not (script.is_file() and "core.harness.kb_cli" in script.read_text(errors="replace")):
            self.todo.append(f"{script} is something else, so `kb-tool` wasn't installed there.")
            return
        if not script.exists() or script.read_text() != text:
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text(text)
            script.chmod(0o755)
        self.on_path()
        print("  ok       the kb-tool command")

    def on_path(self) -> None:
        """A plain Arch login doesn't look in ~/.local/bin, where kb-tool and the agents' programs are."""
        shell = Path(os.environ.get("SHELL") or "/bin/bash")
        folder = str(self.home / ".local/bin")
        try:
            r = subprocess.run([str(shell), "-ic", 'printf "\\n%s" "$PATH"'], capture_output=True, text=True, timeout=20,
                               stdin=subprocess.DEVNULL, check=False, env={**os.environ, "PATH": "/usr/local/bin:/usr/bin:/bin"})
            if folder in re.split(r"[:\s]", r.stdout):
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
        rc = {"bash": ".bashrc", "zsh": ".zshrc"}.get(shell.name)
        if rc is None:
            self.todo.append(f"Add {folder} to your shell's PATH: kb-tool and the agents' programs are there.")
            return
        line = 'export PATH="$HOME/.local/bin:$PATH"'
        old = (self.home / rc).read_text(errors="replace") if (self.home / rc).exists() else ""
        if line not in old:
            with (self.home / rc).open("a") as f:
                f.write(("" if not old or old.endswith("\n") else "\n") + line + "\n")
        self.todo.append("Open a new terminal: this one doesn't find `kb-tool` and `claude` yet.")

    def agents(self) -> None:
        wanted = (self.data.get("adapters") or {}).get("enabled") or []
        code = "import sys; from core.harness.adapters._installer import install_adapter as i; r = i(sys.argv[1]); print(r); sys.exit(not r.get('ok'))"
        for a in wanted:
            if a == "agy":
                if not (shutil.which("agy") or (self.home / ".gemini/bin/agy").exists()):
                    self.todo.append("Install Antigravity's `agy` and sign in: `agy auth login`.")
            else:
                runs = [a, "--version"]  # finding it isn't enough: npm can leave a stub that only prints an error
                self.step(f"the {a} program", bool(shutil.which(a)) and self.call(*runs, timeout=90)[0], [self.python, "-c", code, a], runs)
        if "claude" in wanted and self.linux and not (self.home / ".claude/.credentials.json").exists():
            self.todo.append("Sign in to Claude: run `claude`, then /login. The old machine kept that sign-in in its Keychain.")

    def service(self) -> None:
        name = "the harness, started with this machine"
        on = answers(f"http://127.0.0.1:{self.port}/api/auth/status")
        install = [self.python, "-m", "core.harness.server", "service", "--install", "--port", self.port]
        if not self.linux:
            plist = self.home / "Library/LaunchAgents/com.kb.harness.plist"
            started = self.step(name, on and plist.exists(), install, ["launchctl", "load", "-w", plist])
        elif self.call("systemctl", "--user", "show-environment")[0]:
            enabled = self.call("systemctl", "--user", "is-enabled", "kb-harness.service")[0]
            started = self.step(name, on and enabled, install, ["systemctl", "--user", "daemon-reload"],
                                ["systemctl", "--user", "enable", "--now", "kb-harness.service"])
            lingers = self.call("loginctl", "show-user", getpass.getuser(), "-p", "Linger")[1] == "Linger=yes"
            if not lingers and not self.call("loginctl", "--no-ask-password", "enable-linger")[0]:
                self.todo.append('Keep the harness running while you\'re signed out: `sudo loginctl enable-linger "$USER"`.')
        else:
            started = on
            if not on:
                self.todo.append(f"No systemd here, so start the harness yourself: `cd {self.kb} && .venv/bin/python -m core.harness.server serve`.")
        for _ in range(60 if started else 0):
            if answers(f"http://127.0.0.1:{self.port}/api/auth/status"):
                break
            time.sleep(1)

    def tailscale(self) -> None:
        ok, out = self.call("tailscale", "status", "--json", timeout=20)
        status = {}
        with contextlib.suppress(ValueError):
            status = json.loads(out) if ok else {}
        host = ((status.get("Self") or {}).get("DNSName") or "").rstrip(".")
        if status.get("BackendState") != "Running" or not host:
            self.todo.append("Join your tailnet: `sudo tailscale up --operator=$USER`, then `kb-tool move finish`. It turns on the private https addresses.")
            return
        served = self.call("tailscale", "serve", "status")[1]
        self.step(f"https://{host}", f"http://127.0.0.1:{self.port}" in served,
                  ["tailscale", "serve", "--bg", "--https=443", f"http://127.0.0.1:{self.port}"], timeout=30)

    def check(self) -> None:
        print("\nChecks")
        url = f"http://127.0.0.1:{self.port}"
        print(f"  {'answers ' if answers(url + '/api/auth/status') else 'SILENT  '} the harness ({url})")
        ok, out = self.call(self.python, "-I", "core/skills/integrity/integrity_check.py", "--quick")
        print(f"  {'ok      ' if ok else 'PROBLEM '} {out.splitlines()[-1] if out else 'integrity check'}")
        if self.todo:
            print("\nOnly you can do these:")
            for n, line in enumerate(self.todo, 1):
                print(f"  {n}. {line}")
        else:
            print("\nEverything is set up. Stop the harness on the old machine: two at once would both answer your voice calls.")
        if self.failed:
            print(f"\n{self.failed} step(s) failed, see above. `kb-tool move finish` tries them again.")


# ---------------------------------------------------------------- command line


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kb-tool move", description="Move everything to another machine.")
    sub = ap.add_subparsers(dest="action", required=True)
    for name, text in (("list", "Show what would be packed"), ("pack", "Pack everything into one file")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--skip", action="append", default=[], metavar="PATH", help="Leave this out, such as ~/tools/old-thing (again for more)")
        p.add_argument("--also", action="append", default=[], metavar="PATH", help="Another folder under the home folder, with its Claude chats (again for more)")
        if name == "pack":
            p.add_argument("--out", type=Path, default=Path.home() / f"{FOLDER}.tar.gz")
    for name, text in (("finish", "Set up what isn't set up yet"), ("restore", "On the new machine; `./kb-move/restore` runs it")):
        sub.add_parser(name, help=text)
    args = ap.parse_args(argv)
    home, here = Path.home().resolve(), Path(__file__).resolve()

    if args.action == "restore":
        if not (here.parent / "manifest.json").is_file():
            raise SystemExit("Run ./kb-move/restore from the unpacked file.")
        print("Putting everything in place")
        kb = restore(here.parent, home)
        print("\nSetting this machine up")
        code = Setup(home, kb).run()
        print(f"\nWhen all is well, delete {here.parent} and the file it came from: they hold your keys.")
        return code
    kb = here.parents[2]
    if args.action == "finish":
        print("Setting this machine up")
        return Setup(home, kb).run()
    if args.action == "list":
        entries = plan(home, kb, args.skip, args.also)
        for e in entries:
            print(f"{e['bytes'] / 1e6:9.1f} MB  ~/{e['path']}")
        print(f"{sum(e['bytes'] for e in entries) / 1e6:9.1f} MB  in all, before compression\n\nLeft out: " + ", ".join(left_out(home, entries)))
        return 0
    out = args.out.expanduser().absolute()
    print("Packing. This takes a few minutes.", flush=True)
    done = pack(home, kb, out, args.skip, args.also, uv_tools())
    for line in done["not_read"]:
        print(f"  not packed: {line}")
    print(f"\n{done['file']} ({done['bytes'] / 1e9:.2f} GB). It holds your keys: send it over Tailscale, and delete it afterwards.\n"
          f"  here:                tailscale file cp {out} NEW-MACHINE:\n"
          f"  on the new machine:  sudo tailscale file get . && sudo chown $USER {out.name} && tar xzf {out.name} && ./{FOLDER}/restore")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
