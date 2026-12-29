#!/usr/bin/env python3
"""Unified cross-platform installer for Agent Knowledgebase & KB Harness (Windows, Linux, macOS).

Safe to run repeatedly. Never overwrites files it did not create.

Usage:
  python3 core/skills/setup/install.py [--check] [--venv] [--with-pdf] [--with-voice] [--with-pi-durable | --no-pi-durable]
                                      [--target all|claude|antigravity|gemini|pi|pi-durable|opencode]
  python3 core/skills/setup/install.py --uninstall [--keep-repo] [--dry-run] [--yes]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
START_MARK = "<!-- agent_knowledgebase:start (managed by core/skills/setup/install.py; edits inside this block are overwritten) -->"
LEGACY_START_RE = re.compile(r"<!-- agent_knowledgebase:start.*?-->", re.S)
END_MARK = "<!-- agent_knowledgebase:end -->"

STATE_TEMPLATE = """---
sensitivity: private
---

# Knowledgebase State

Used by the draft-review reminder ([conventions/drafts.md](conventions/drafts.md)). Agents update this file; people can too.

| Key | Value |
|---|---|
| last_draft_review | never |
| declines | 0 |
| snoozed_until | none |
| app_workspace | not set: ask |
| pushing | Never push or put anything online, in any project, unless the maintainer authorizes that push. One approval covers one push. |
| agent_name | none |
"""

TASKS_TEMPLATE = """---
sensitivity: private
---

# Tasks

What's left, in the agreed order. See [workflow](conventions/workflow.md).

Status: `[ ]` open · `[>]` in progress · `[?]` waiting on the maintainer · `[x]` done.

## Now
- [ ] **Run initial setup** — configure your workspace & identity in KB Harness (or `core/state.md` and `core/identity.md`).
"""


def pointer_block(kb_root: Path) -> str:
    r = kb_root.as_posix()
    return "\n".join([
        START_MARK,
        "## Agent knowledgebase",
        "",
        f"My personal skills + wiki knowledgebase lives at `{r}`.",
        f"- Its rules for agents are in `{r}/AGENTS.md`. Follow them whenever you use or change the knowledgebase.",
        f"- At the start of every session, read `{r}/core/state.md` and apply the draft-review rule in `{r}/core/conventions/drafts.md`, then read `{r}/core/tasks.md` (the open work).",
        f"- Never stop silently: keep working, ask me, or tell me everything is done (`{r}/core/conventions/workflow.md`).",
        "- Subagents: use them in ways that are efficient to the task at hand given the current context (the knowledgebase's delegate skill).",
        f"- If a task is uncertain, grill me first (`{r}/core/skills/grill/SKILL.md`).",
        END_MARK,
    ])


OPENCODE_PLUGIN_MARK = "// agent_knowledgebase: managed by core/skills/setup/install.py"


def opencode_plugin_text(kb_root: Path) -> str:
    """The file OpenCode loads in a terminal. Harness chats load the plugin themselves, so it stands aside there."""
    url = (kb_root / "core" / "harness" / "adapters" / "opencode_claims_plugin.js").as_uri()
    return (
        f"{OPENCODE_PLUGIN_MARK}\n"
        "export const KbRules = async (ctx) =>\n"
        f"  process.env.KB_CLAIMS_SCRIPT ? {{}} : (await import({json.dumps(url)})).KbParallelClaims(ctx);\n"
    )


def sync_opencode_plugin(path: Path, kb_root: Path, check_only: bool) -> list[str]:
    if not (kb_root / "core" / "harness" / "adapters" / "opencode_claims_plugin.js").is_file():
        return []  # an export without the harness
    want = opencode_plugin_text(kb_root)
    have = path.read_text(encoding="utf-8", errors="ignore") if path.is_file() else None
    if have == want:
        return []
    if have is not None and not have.startswith(OPENCODE_PLUGIN_MARK):
        return [f"PROBLEM: {path} exists and isn't ours (refusing to overwrite)"]
    if check_only:
        return [f"PROBLEM: OpenCode plugin {'out of date' if have else 'missing'}: {path}"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(want, encoding="utf-8")
    return []


def _remove_opencode_plugin(path: Path, dry_run: bool) -> str | None:
    if not path.is_file() or not path.read_text(encoding="utf-8", errors="ignore").startswith(OPENCODE_PLUGIN_MARK):
        return None
    if not dry_run:
        path.unlink()
    return f"remove OpenCode plugin {path}"


def harness_targets() -> dict[str, dict[str, Path]]:
    home = Path.home()
    opencode = home / ".config" / "opencode"
    return {
        "claude": {
            "detect": home / ".claude",
            "instructions": home / ".claude" / "CLAUDE.md",
            "skills_dir": home / ".claude" / "skills",
        },
        "antigravity": {
            "detect": home / ".gemini" / "config",
            "instructions": home / ".gemini" / "GEMINI.md",
            "skills_dir": home / ".gemini" / "config" / "skills",
        },
        "gemini": {
            "detect": home / ".gemini",
            "instructions": home / ".gemini" / "GEMINI.md",
            "skills_dir": home / ".gemini" / "skills",
        },
        "pi": {
            "detect": home / ".pi",
            "instructions": home / ".pi" / "agent" / "AGENTS.md",
            "skills_dir": home / ".pi" / "agent" / "skills",
        },
        # OpenCode also reads ~/.claude/CLAUDE.md and ~/.claude/skills, so it shares Claude's links when
        # that folder exists. It gets no pointer file (a global AGENTS.md would hide CLAUDE.md): the
        # plugin loads the KB's rules when nothing else points to them.
        "opencode": {
            "detect": opencode,
            "skills_dir": (home / ".claude" if (home / ".claude").exists() else opencode) / "skills",
            "plugin": opencode / "plugins" / "agent_knowledgebase.js",
        },
    }


def discover_routers(kb_root: Path) -> dict[str, Path]:
    routers: dict[str, Path] = {}
    if (kb_root / "core" / "SKILL.md").is_file():
        routers["knowledgebase"] = kb_root / "core"
    skills_dir = kb_root / "skills"
    if skills_dir.is_dir():
        for child in sorted(skills_dir.iterdir()):
            if child.name.startswith("_") or not child.is_dir():
                continue
            if (child / "SKILL.md").is_file():
                routers[child.name] = child
    return routers


def _is_link_to(link: Path, target: Path) -> bool:
    try:
        return link.resolve() == target.resolve()
    except OSError:
        return False


def _create_dir_link(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(str(target), str(link), target_is_directory=True)
        return
    except OSError:
        if sys.platform == "win32":
            # Windows non-admin fallback: NTFS directory junction (requires no elevation)
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(target)],
                check=True,
                capture_output=True,
            )
            return
        raise


def _remove_dir_link(link: Path) -> None:
    if sys.platform == "win32" and not link.is_symlink() and link.is_dir():
        # Directory junction on Windows
        os.rmdir(link)
    else:
        link.unlink()


def sync_pointer_file(path: Path, block: str, check_only: bool) -> list[str]:
    problems: list[str] = []
    if path.is_file():
        text = path.read_text(encoding="utf-8", errors="ignore")
    else:
        text = ""
    has_block = bool(LEGACY_START_RE.search(text) and END_MARK in text)
    if check_only:
        if not has_block:
            problems.append(f"PROBLEM: pointer block missing in {path}")
        elif block not in text:
            problems.append(f"PROBLEM: pointer block out of date in {path}")
        return problems
    path.parent.mkdir(parents=True, exist_ok=True)
    if has_block:
        new_text = re.sub(
            r"<!-- agent_knowledgebase:start.*?<!-- agent_knowledgebase:end -->",
            block,
            text,
            flags=re.S,
        )
    else:
        sep = "\n\n" if text.strip() else ""
        new_text = text.rstrip() + sep + block + "\n"
    path.write_text(new_text, encoding="utf-8")
    return problems


def sync_skills_dir(skills_dir: Path, routers: dict[str, Path], kb_root: Path, check_only: bool) -> list[str]:
    problems: list[str] = []
    kb_real = kb_root.resolve()
    if skills_dir.is_dir():
        for entry in sorted(skills_dir.iterdir()):
            if entry.is_symlink() or (sys.platform == "win32" and entry.is_dir()):
                try:
                    resolved = entry.resolve()
                except OSError:
                    resolved = None
                points_into_kb = resolved is not None and (resolved == kb_real or kb_real in resolved.parents)
                if points_into_kb and entry.name not in routers:
                    if check_only:
                        problems.append(f"PROBLEM: stale link {entry} -> {resolved}")
                    else:
                        _remove_dir_link(entry)
    for name, target in routers.items():
        link = skills_dir / name
        if link.exists() or link.is_symlink():
            if _is_link_to(link, target):
                continue
            if link.is_symlink():
                if check_only:
                    problems.append(f"PROBLEM: wrong symlink target {link}")
                else:
                    _remove_dir_link(link)
                    _create_dir_link(link, target)
            else:
                problems.append(f"PROBLEM: name collision at {link} (not a link into this KB; refusing to overwrite)")
        else:
            if check_only:
                problems.append(f"PROBLEM: missing skill link {link} -> {target}")
            else:
                _create_dir_link(link, target)
    return problems


def venv_python(kb_root: Path) -> Path:
    if sys.platform == "win32":
        return kb_root / ".venv" / "Scripts" / "python.exe"
    return kb_root / ".venv" / "bin" / "python"


def _find_python_for_venv() -> str:
    """Return a Python >= 3.10 executable for creating .venv (handles macOS /usr/bin/python3 3.9)."""
    if sys.version_info >= (3, 10):
        return sys.executable
    candidates = [
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
        *[shutil.which(f"python3.{minor}") for minor in (14, 13, 12, 11, 10)],
    ]
    for cand in candidates:
        if not cand or not Path(cand).is_file():
            continue
        try:
            res = subprocess.run(
                [cand, "-c", "import sys; print(sys.version_info >= (3, 10))"],
                capture_output=True, text=True, timeout=5,
            )
            if res.returncode == 0 and res.stdout.strip() == "True":
                return cand
        except OSError:
            continue
    raise RuntimeError(
        f"Python 3.10+ is required (current: {sys.version_info.major}.{sys.version_info.minor}). "
        "Install a newer Python (e.g. `brew install python` on macOS or `apt install python3` on Linux) "
        "and re-run with that python3."
    )


def ensure_venv(kb_root: Path, with_pdf: bool = False, with_voice: bool = False) -> None:
    vpy = venv_python(kb_root)
    if not vpy.is_file():
        base_py = _find_python_for_venv()
        print(f"Creating virtual environment at {kb_root / '.venv'} (using {base_py}) ...")
        subprocess.run([base_py, "-m", "venv", str(kb_root / ".venv")], check=True)
    subprocess.run([str(vpy), "-m", "pip", "install", "--quiet", "--upgrade", "pip"], check=True)
    extras = ["site"]
    if with_pdf:
        extras.append("pdf")
    if with_voice:
        extras.append("voice")
    if (kb_root / "pyproject.toml").is_file():
        spec = f"{kb_root}[{','.join(extras)}]"
        print(f"Installing editable package ({spec}) ...")
        subprocess.run([str(vpy), "-m", "pip", "install", "--quiet", "-e", spec], check=True)
    else:
        for req in ("core/site/requirements.txt", "core/harness/requirements.txt"):
            rp = kb_root / req
            if rp.is_file():
                subprocess.run([str(vpy), "-m", "pip", "install", "--quiet", "-r", str(rp)], check=True)


def _load_pi_durable_runtime(kb_root: Path):
    """The stdlib-only helper shared with the harness installer, or None in an export without it."""
    path = kb_root / "core" / "harness" / "pi_durable" / "install_runtime.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("kb_pi_durable_install_runtime", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PI_DURABLE_PITCH = (
    "Pi Durable is recommended over plain Pi: same Pi sign-ins (~/.pi/agent/auth.json), plus crash-proof "
    "SQLite checkpoints and the KB's durable tools and jobs (kb.gate, kb.workflow, kb.delegate, kb.colab)."
)


def setup_pi_durable(kb_root: Path, mode: str, check_only: bool, interactive: bool) -> list[str]:
    """Report or install the Pi Durable runtime. mode: 'yes' (install), 'no' (skip), 'ask' (offer).

    Once installed there is nothing else to wire: the runner loads the KB's durable tools and jobs on
    every run, and the harness turns the adapter on the first time it detects it.
    """
    rt = _load_pi_durable_runtime(kb_root)
    if rt is None or mode == "no":
        return []
    st = rt.status()
    if st["installed"]:
        print("Pi Durable: installed (durable KB tools and jobs load automatically; the harness enables it on detection)")
        return []
    if check_only:
        print(f"Pi Durable: not installed (optional). {PI_DURABLE_PITCH} Install: rerun with --with-pi-durable")
        return []
    if st["missing_prereq"]:
        if mode == "yes":
            return [f"PROBLEM: {st['missing_prereq']}"]
        print(f"Pi Durable: skipped. {st['missing_prereq']}")
        return []
    if mode == "ask":
        if not interactive:
            print(f"Pi Durable: not installed (optional). {PI_DURABLE_PITCH} Install: rerun with --with-pi-durable")
            return []
        print(PI_DURABLE_PITCH)
        try:
            answer = input("Install Pi Durable now? [Y/n] ").strip().lower()
        except EOFError:
            answer = "n"
        if answer not in ("", "y", "yes"):
            print("Pi Durable: skipped (install later with --with-pi-durable or from the harness's adapter list).")
            return []
    print(f"Installing Pi Durable runtime ({st['install_cmd']}) ...")
    res = rt.install()
    if not res["ok"]:
        tail = (res.get("output") or "").strip().splitlines()[-5:]
        return [f"PROBLEM: Pi Durable install failed: {res['error']}"] + [f"  {line}" for line in tail]
    print("Pi Durable: installed. Durable KB tools and jobs are active; the harness enables it on detection.")
    return []


def ensure_working_files(kb_root: Path, check_only: bool) -> list[str]:
    problems: list[str] = []
    for rel, content in (("core/state.md", STATE_TEMPLATE), ("core/tasks.md", TASKS_TEMPLATE)):
        p = kb_root / rel
        if not p.is_file():
            if check_only:
                problems.append(f"PROBLEM: missing {rel}")
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding="utf-8")
    return problems


def detect_host_lan_ip() -> str:
    """Return this host's active non-loopback IPv4 address without sending any network packets."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return ""


def launch_docker(kb_root: Path, *, build: bool = False) -> int:
    """Start KB Harness via Docker Compose, auto-detecting host LAN IP for Firefox WebRTC."""
    docker = shutil.which("docker")
    if not docker:
        print("error: `docker` not found on PATH. Install Docker Desktop (macOS/Windows) or Docker Engine (Linux).", file=sys.stderr)
        return 1
    compose = kb_root / "docker-compose.yml"
    if not compose.is_file():
        print(f"error: {compose} not found.", file=sys.stderr)
        return 1
    env = os.environ.copy()
    node_ip = (env.get("KB_LIVEKIT_NODE_IP") or "").strip() or detect_host_lan_ip()
    if node_ip:
        env["KB_LIVEKIT_NODE_IP"] = node_ip
        print(f"Detected host LAN IP: {node_ip} (enables local LiveKit voice in Firefox, Chrome, Safari & Edge)")
    else:
        print("Note: Could not detect host LAN IP (offline?). Local voice will use 127.0.0.1.")
    cmd = [docker, "compose", "up", "-d"]
    if build:
        cmd.append("--build")
    print(f"Running: {' '.join(cmd)}")
    res = subprocess.run(cmd, cwd=str(kb_root), env=env)
    if res.returncode != 0:
        return res.returncode
    print("\nKB Harness is starting in Docker:")
    print("  Open: http://127.0.0.1:8787")
    return 0


def _strip_pointer_block(path: Path, dry_run: bool) -> str | None:
    """Remove only the managed agent_knowledgebase block from an instruction file."""
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not (LEGACY_START_RE.search(text) and END_MARK in text):
        return None
    new_text = re.sub(
        r"\n*<!-- agent_knowledgebase:start.*?<!-- agent_knowledgebase:end -->\n*",
        "\n\n",
        text,
        flags=re.S,
    ).strip()
    if not new_text:
        if not dry_run:
            path.unlink()
        return f"remove empty instruction file {path} (contained only KB pointer block)"
    if not dry_run:
        path.write_text(new_text + "\n", encoding="utf-8")
    return f"remove KB pointer block from {path} (preserved existing content)"


def _unlink_kb_skills(skills_dir: Path, kb_root: Path, dry_run: bool) -> list[str]:
    """Remove only symlinks/junctions in skills_dir that point into kb_root."""
    actions: list[str] = []
    if not skills_dir.is_dir():
        return actions
    kb_real = kb_root.resolve()
    kb_str = str(kb_real)
    kb_orig = str(kb_root)
    for entry in sorted(skills_dir.iterdir()):
        is_link = entry.is_symlink() or (sys.platform == "win32" and entry.is_dir())
        if not is_link:
            continue
        points_into_kb = False
        try:
            resolved = entry.resolve(strict=False)
            if resolved == kb_real or kb_real in resolved.parents:
                points_into_kb = True
        except OSError:
            pass
        if not points_into_kb and entry.is_symlink():
            try:
                raw = os.readlink(entry)
                if raw == kb_str or raw.startswith(kb_str + os.sep) or raw == kb_orig or raw.startswith(kb_orig + os.sep):
                    points_into_kb = True
            except OSError:
                pass
        if points_into_kb:
            if not dry_run:
                _remove_dir_link(entry)
            actions.append(f"unlink skill {entry}")
    return actions


def _clean_gemini_hooks(settings_path: Path, dry_run: bool) -> str | None:
    """Remove only KB BeforeTool hooks from ~/.gemini/settings.json without breaking other settings."""
    if not settings_path.is_file():
        return None
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        return f"skip {settings_path} (not valid JSON; left untouched)"
    if not isinstance(data, dict):
        return None
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return None
    before = hooks.get("BeforeTool")
    if not isinstance(before, list):
        return None
    kb_names = {"kb-parallel-claims", "kb-tool-guard", "kb-disk-watchdog"}
    kept = []
    removed = 0
    for group in before:
        if isinstance(group, dict):
            g_hooks = group.get("hooks") or []
            if any(isinstance(h, dict) and h.get("name") in kb_names for h in g_hooks):
                removed += 1
                continue
        kept.append(group)
    if not removed:
        return None
    if not dry_run:
        if kept:
            hooks["BeforeTool"] = kept
        else:
            hooks.pop("BeforeTool", None)
        if not hooks:
            data.pop("hooks", None)
        tmp = settings_path.with_suffix(".json.kbtmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, settings_path)
    return f"remove {removed} KB hook(s) from {settings_path} (preserved other settings)"


def _remove_os_service(dry_run: bool) -> list[str]:
    actions: list[str] = []
    home = Path.home()
    if sys.platform == "darwin":
        plist = home / "Library" / "LaunchAgents" / "com.kb.harness.plist"
        if plist.exists():
            if not dry_run:
                subprocess.run(
                    ["launchctl", "bootout", f"gui/{os.getuid()}", str(plist)],
                    capture_output=True,
                )
                plist.unlink(missing_ok=True)
            actions.append(f"unload and remove launchd service {plist}")
    elif sys.platform.startswith("linux"):
        unit = home / ".config" / "systemd" / "user" / "kb-harness.service"
        if unit.exists():
            if not dry_run:
                if shutil.which("systemctl"):
                    subprocess.run(["systemctl", "--user", "disable", "--now", "kb-harness.service"], capture_output=True)
                unit.unlink(missing_ok=True)
                if shutil.which("systemctl"):
                    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
            actions.append(f"disable and remove systemd user service {unit}")
    return actions


def _kb_config_dirs() -> list[Path]:
    dirs: list[Path] = []
    default_cfg = Path.home() / ".config" / "kb-harness"
    env_cfg = os.environ.get("KB_HARNESS_CONFIG_DIR", "").strip()
    for p in ([Path(env_cfg).expanduser()] if env_cfg else []) + [default_cfg]:
        rp = p.resolve() if p.exists() else p
        if rp not in dirs and p.exists():
            dirs.append(rp)
    return dirs


def uninstall_kb(kb_root: Path, keep_repo: bool = False, dry_run: bool = False, assume_yes: bool = False) -> int:
    home = Path.home().resolve()
    kb_real = kb_root.resolve()
    if not keep_repo:
        if kb_real == Path("/") or kb_real == home or kb_real in home.parents:
            print(f"error: refusing to delete unsafe path {kb_real}", file=sys.stderr)
            return 1

    targets = harness_targets()
    plan: list[str] = []
    seen_instr: set[Path] = set()
    for info in targets.values():
        instr = info.get("instructions")
        if instr and instr not in seen_instr:
            seen_instr.add(instr)
            act = _strip_pointer_block(instr, dry_run=True)
            if act:
                plan.append(act)
        plan.extend(a for a in _unlink_kb_skills(info["skills_dir"], kb_real, dry_run=True) if a not in plan)
        act = _remove_opencode_plugin(info["plugin"], dry_run=True) if "plugin" in info else None
        if act:
            plan.append(act)

    g_act = _clean_gemini_hooks(Path.home() / ".gemini" / "settings.json", dry_run=True)
    if g_act:
        plan.append(g_act)
    plan.extend(_remove_os_service(dry_run=True))
    cfg_dirs = _kb_config_dirs()
    for d in cfg_dirs:
        plan.append(f"delete KB Harness config/data dir {d}")
    if not keep_repo:
        plan.append(f"obliterate KB repository {kb_real}")

    print(f"KB Uninstall ({'DRY RUN' if dry_run else 'LIVE'}):")
    if not plan:
        print("  Nothing to remove.")
        return 0
    for item in plan:
        print(f"  - {item}")

    if dry_run:
        print("\nDry run complete. No files were modified or deleted.")
        return 0

    if not assume_yes:
        if not sys.stdin.isatty():
            print("error: refusing to uninstall non-interactively without --yes", file=sys.stderr)
            return 1
        prompt = "Type 'uninstall' to proceed: "
        try:
            ans = input(prompt).strip()
        except EOFError:
            ans = ""
        if ans != "uninstall":
            print("Aborted.")
            return 1

    # Execute uninstall
    seen_instr.clear()
    for info in targets.values():
        instr = info.get("instructions")
        if instr and instr not in seen_instr:
            seen_instr.add(instr)
            _strip_pointer_block(instr, dry_run=False)
        _unlink_kb_skills(info["skills_dir"], kb_real, dry_run=False)
        if "plugin" in info:
            _remove_opencode_plugin(info["plugin"], dry_run=False)
    _clean_gemini_hooks(Path.home() / ".gemini" / "settings.json", dry_run=False)
    _remove_os_service(dry_run=False)
    for d in cfg_dirs:
        shutil.rmtree(d, ignore_errors=False)

    if not keep_repo:
        try:
            os.chdir(str(home))
        except OSError:
            pass
        if sys.platform == "win32" and (kb_real / ".venv").exists() and str(kb_real) in str(Path(sys.executable).resolve()):
            # On Windows, a running .venv python.exe cannot delete itself; schedule immediate cleanup.
            subprocess.Popen(
                ["cmd", "/c", f'ping -n 2 127.0.0.1 >nul & rmdir /s /q "{kb_real}"'],
                creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
            )
            print(f"Scheduled repository deletion for {kb_real} (completes in ~2s).")
        else:
            shutil.rmtree(kb_real)

    print("Uninstall complete.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Unified cross-platform installer for Agent Knowledgebase & KB Harness.")
    ap.add_argument("--check", action="store_true", help="Report setup status without modifying anything.")
    ap.add_argument("--venv", action="store_true", help="Create/update .venv and install Python dependencies.")
    ap.add_argument("--docker", action="store_true", help="Launch KB Harness in Docker Compose with auto-detected LAN IP for local voice.")
    ap.add_argument("--build", action="store_true", help="Rebuild the Docker image when used with --docker.")
    ap.add_argument("--uninstall", action="store_true", help="Remove KB edits from other harnesses, delete KB dotfiles/configs, and delete the KB repo.")
    ap.add_argument("--keep-repo", action="store_true", help="With --uninstall, keep the KB repository folder on disk.")
    ap.add_argument("--dry-run", action="store_true", help="With --uninstall, preview everything that would be removed without modifying anything.")
    ap.add_argument("-y", "--yes", action="store_true", help="With --uninstall, skip interactive confirmation.")
    ap.add_argument("--with-pdf", action="store_true", help="Also install optional cross-platform PDF/image dependencies.")
    ap.add_argument("--with-voice", action="store_true", help="Also install optional Voice/LiveKit dependencies.")
    pd = ap.add_mutually_exclusive_group()
    pd.add_argument("--with-pi-durable", action="store_true",
                    help="Install the Pi Durable runtime (recommended over plain Pi; needs Node.js 22.13+ and npm).")
    pd.add_argument("--no-pi-durable", action="store_true", help="Don't install or offer Pi Durable.")
    ap.add_argument("--target", action="append", default=[], choices=["all", "claude", "antigravity", "gemini", "pi", "pi-durable", "opencode"],
                    help="Target agent CLI(s) to wire (default: auto-detect installed). pi-durable installs its runtime.")
    ap.add_argument("--kb-root", default=str(ROOT), help="Path to the knowledgebase root.")
    args = ap.parse_args(argv)

    kb_root = Path(args.kb_root).expanduser().resolve()
    if not (kb_root / "AGENTS.md").is_file() or not (kb_root / "core" / "SKILL.md").is_file():
        print(f"error: {kb_root} does not look like an Agent Knowledgebase (missing AGENTS.md or core/SKILL.md)", file=sys.stderr)
        return 1

    if args.uninstall:
        return uninstall_kb(kb_root, keep_repo=args.keep_repo, dry_run=args.dry_run, assume_yes=args.yes)

    if args.docker:
        return launch_docker(kb_root, build=args.build)

    targets = harness_targets()
    wanted = [t for t in dict.fromkeys(args.target) if t in targets]  # `pi-durable` is a runtime, not a CLI to wire
    if "all" in args.target:
        selected = list(targets.keys())
    elif wanted:
        selected = wanted
    else:
        selected = [name for name, info in targets.items() if info["detect"].exists()]

    routers = discover_routers(kb_root)
    block = pointer_block(kb_root)
    problems: list[str] = []

    print(f"KB Root:  {kb_root}")
    print(f"Platform: {sys.platform}")
    print(f"Routers:  {', '.join(sorted(routers))}")
    print(f"Targets:  {', '.join(selected) if selected else '(none auto-detected; pass --target ...)'}")

    problems.extend(ensure_working_files(kb_root, check_only=args.check))

    seen_instructions: set[Path] = set()
    for name in selected:
        info = targets[name]
        instr = info.get("instructions")
        if instr and instr not in seen_instructions:
            seen_instructions.add(instr)
            problems.extend(sync_pointer_file(instr, block, check_only=args.check))
        if "plugin" in info:
            problems.extend(sync_opencode_plugin(info["plugin"], kb_root, check_only=args.check))
        problems.extend(sync_skills_dir(info["skills_dir"], routers, kb_root, check_only=args.check))
        if name == "pi" and not args.check and sys.platform != "win32":
            for p in (Path.home() / ".pi", Path.home() / ".pi" / "agent"):
                if p.is_dir():
                    try:
                        os.chmod(p, 0o700)
                    except OSError:
                        pass

    if args.venv and not args.check:
        ensure_venv(kb_root, with_pdf=args.with_pdf, with_voice=args.with_voice)
    elif args.check and not venv_python(kb_root).is_file():
        problems.append(f"PROBLEM: .venv not created yet (run with --venv)")

    if args.no_pi_durable:
        pd_mode = "no"
    elif args.with_pi_durable or "pi-durable" in args.target or "all" in args.target:
        pd_mode = "yes"
    else:
        pd_mode = "ask"
    # Only offer interactively on an install run (--venv), so plain re-checks never prompt.
    interactive = bool(args.venv and sys.stdin.isatty() and sys.stdout.isatty())
    problems.extend(setup_pi_durable(kb_root, pd_mode, check_only=args.check, interactive=interactive))

    if problems:
        for line in problems:
            print(line)
        return 1
    print("All good.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
