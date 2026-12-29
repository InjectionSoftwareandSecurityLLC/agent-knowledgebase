"""Cross-platform one-click installer for supported agent harness CLIs.

Works across macOS, Linux, and Windows:
  - opencode: official shell installer on macOS/Linux (curl | bash), npm fallback / Windows (`npm i -g opencode-ai`)
  - claude:   `npm i -g @anthropic-ai/claude-code`
  - gemini:   `npm i -g @google/gemini-cli`
  - pi:       `npm i -g @mariozechner/pi-coding-agent`
  - pi-durable: `npm ci` inside `core/harness/pi_durable/` (Node 22.13+; recommended over pi)
  - agy:      manual install (Google Antigravity distribution)
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

NPM_PACKAGES: dict[str, str] = {
    "opencode": "opencode-ai",
    "claude": "@anthropic-ai/claude-code",
    "gemini": "@google/gemini-cli",
    "pi": "@mariozechner/pi-coding-agent",
}

MANUAL_HINTS: dict[str, str] = {
    "agy": "Install the Antigravity CLI from your Google Antigravity distribution, then click Re-detect.",
}

# Adapters the UI marks as recommended (shown first, with this note); enabling stays the user's choice.
RECOMMENDED: dict[str, str] = {
    "pi-durable": (
        "Recommended over Pi: uses the same Pi sign-ins (~/.pi/agent/auth.json) and adds crash-proof "
        "SQLite checkpoints plus the KB's durable tools and jobs, which load automatically once installed."
    ),
}


_PI_DURABLE_PLAN_CACHE: dict = {}


def _pi_durable_runtime():
    """Load `core/harness/pi_durable/install_runtime.py` (stdlib-only, shared with the setup script)."""
    path = Path(__file__).resolve().parent.parent / "pi_durable" / "install_runtime.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("kb_pi_durable_install_runtime", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

MULTI_PROVIDERS: list[dict[str, str]] = [
    {"label": "Anthropic (ANTHROPIC_API_KEY)", "env_var": "ANTHROPIC_API_KEY", "url": "https://console.anthropic.com/settings/keys", "placeholder": "sk-ant-..."},
    {"label": "OpenAI (OPENAI_API_KEY)", "env_var": "OPENAI_API_KEY", "url": "https://platform.openai.com/api-keys", "placeholder": "sk-..."},
    {"label": "Google Gemini (GEMINI_API_KEY)", "env_var": "GEMINI_API_KEY", "url": "https://aistudio.google.com/apikey", "placeholder": "AIza..."},
    {"label": "OpenRouter (OPENROUTER_API_KEY)", "env_var": "OPENROUTER_API_KEY", "url": "https://openrouter.ai/keys", "placeholder": "sk-or-..."},
]

AUTH_SPECS: dict[str, dict] = {
    "claude": {
        "env_var": "ANTHROPIC_API_KEY",
        "oauth_cmd": "claude login",
        "key_url": "https://console.anthropic.com/settings/keys",
        "key_label": "Anthropic (ANTHROPIC_API_KEY)",
        "key_placeholder": "sk-ant-...",
        "note": "Paste an Anthropic API key (ANTHROPIC_API_KEY) or run OAuth (`claude login`).",
    },
    "gemini": {
        "env_var": "GEMINI_API_KEY",
        "oauth_cmd": "gemini",
        "key_url": "https://aistudio.google.com/apikey",
        "key_label": "Google Gemini (GEMINI_API_KEY)",
        "key_placeholder": "AIza...",
        "note": "Paste a Gemini API key (GEMINI_API_KEY) from Google AI Studio, or run `gemini` for Google OAuth.",
    },
    "opencode": {
        "env_var": "OPENAI_API_KEY",
        "providers": MULTI_PROVIDERS,
        "oauth_cmd": "opencode auth login",
        "key_url": "https://opencode.ai/docs",
        "key_label": "Provider API Key (optional)",
        "key_placeholder": "Select provider & paste key (optional — free Zen models work with no key)",
        "note": "Free zero-retention Zen models work immediately; pick a provider to save an API key or run `opencode auth login`.",
    },
    "pi-durable": {
        "env_var": "ANTHROPIC_OAUTH_TOKEN",
        "providers": MULTI_PROVIDERS,
        "oauth_cmd": "pi auth login anthropic",
        "key_url": "https://console.anthropic.com/settings/keys",
        "key_label": "Anthropic OAuth / Provider API Key",
        "key_placeholder": "sk-ant-...",
        "note": "Uses ANTHROPIC_OAUTH_TOKEN (or Keychain fallback), ~/.pi/agent/auth.json (`pi auth login anthropic`), or provider API keys.",
    },
    "pi": {
        "env_var": "ANTHROPIC_API_KEY",
        "providers": MULTI_PROVIDERS,
        "oauth_cmd": "pi",
        "key_url": "https://console.anthropic.com/settings/keys",
        "key_label": "Provider API Key",
        "key_placeholder": "Select provider & paste key",
        "note": "Pick a provider to save an API key, or run `pi` in Terminal for OAuth (e.g. GitHub Copilot / Google).",
    },
    "agy": {
        "env_var": "",
        "oauth_cmd": "agy auth login",
        "key_url": "",
        "key_label": "",
        "key_placeholder": "",
        "note": "Sign in via Google Antigravity OAuth (`agy auth login`).",
    },
}


def provider_keys_path(config_dir: Path) -> Path:
    return config_dir / "provider_keys.json"


def load_provider_keys(config_dir: Path) -> dict[str, str]:
    """Load saved provider API keys (mode 0600) and inject into os.environ for spawned CLIs."""
    import json

    p = provider_keys_path(config_dir)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        cleaned = {str(k): str(v) for k, v in data.items() if k and v}
        for k, v in cleaned.items():
            os.environ.setdefault(k, v)
        return cleaned
    except Exception:
        return {}


def save_provider_key(config_dir: Path, env_var: str, value: str) -> dict[str, str]:
    import json

    k = (env_var or "").strip()
    v = (value or "").strip()
    if not k or not v:
        raise ValueError("Both environment variable name and API key value are required.")
    config_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(config_dir, 0o700)
    except OSError:
        pass
    cur = load_provider_keys(config_dir)
    cur[k] = v
    os.environ[k] = v
    p = provider_keys_path(config_dir)
    tmp = p.with_name(p.name + ".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # never readable by others, even briefly
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(cur, indent=2) + "\n")
    os.replace(tmp, p)
    return cur


def auth_spec(adapter_id: str) -> dict:
    aid = (adapter_id or "").strip().lower()
    spec = dict(AUTH_SPECS.get(aid) or {})
    env_var = spec.get("env_var", "")
    spec["auth_configured"] = bool(env_var and os.environ.get(env_var))
    return spec


def _find_npm() -> str | None:
    if sys.platform == "win32":
        return shutil.which("npm.cmd") or shutil.which("npm")
    found = shutil.which("npm")
    if found:
        return found
    home = Path.home()
    candidates = [
        Path("/opt/homebrew/bin/npm"),
        Path("/usr/local/bin/npm"),
        Path("/usr/bin/npm"),
        home / ".volta" / "bin" / "npm",
    ]
    nvm_dir = home / ".nvm" / "versions" / "node"
    if nvm_dir.is_dir():
        for ver in sorted(nvm_dir.iterdir(), reverse=True):
            candidates.append(ver / "bin" / "npm")
    for c in candidates:
        if c.is_file() and os.access(str(c), os.X_OK):
            return str(c)
    return None


def _npm_prefix(npm: str) -> list[str]:
    """`npm install -g` writes next to npm itself. Where that belongs to root (Linux packages), use ~/.local."""
    if sys.platform == "win32":
        return []
    npmrc = Path.home() / ".npmrc"
    if os.environ.get("NPM_CONFIG_PREFIX") or (npmrc.is_file() and "prefix" in npmrc.read_text(encoding="utf-8", errors="replace")):
        return []
    lib = Path(npm).parent.parent / "lib"
    folder = lib / "node_modules" if (lib / "node_modules").is_dir() else lib
    return [] if os.access(folder, os.W_OK) else ["--prefix", str(Path.home() / ".local")]


# npm 12 skips install scripts unless they are allowed by name; without its own, `claude` is only a stub.
ALLOW_SCRIPTS = {"claude": ["--allow-scripts=@anthropic-ai/claude-code"]}


def _install_plan(adapter_id: str) -> dict:
    """Return install metadata and argv for `adapter_id` on the current platform."""
    aid = (adapter_id or "").strip().lower()
    if aid in MANUAL_HINTS:
        return {
            "installable": False,
            "install_cmd": "",
            "install_hint": MANUAL_HINTS[aid],
            "argv": None,
            "missing_prereq": None,
        }
    if aid == "opencode":
        if sys.platform != "win32":
            bash = shutil.which("bash")
            curl = shutil.which("curl")
            if bash and curl:
                return {
                    "installable": True,
                    "install_cmd": "curl -fsSL https://opencode.ai/install | bash",
                    "install_hint": "Installs OpenCode into ~/.opencode/bin.",
                    "argv": [bash, "-lc", "curl -fsSL https://opencode.ai/install | bash"],
                    "missing_prereq": None,
                }
        npm = _find_npm()
        if npm:
            return {
                "installable": True,
                "install_cmd": "npm install -g opencode-ai",
                "install_hint": "Installs OpenCode globally via npm.",
                "argv": [npm, "install", "-g", *_npm_prefix(npm), "opencode-ai"],
                "missing_prereq": None,
            }
        prereq = (
            "Node.js / npm is required on Windows (install via `winget install OpenJS.NodeJS.LTS`, then run `npm install -g opencode-ai`)."
            if sys.platform == "win32"
            else "Requires `curl` + `bash` or `npm` on PATH."
        )
        return {
            "installable": True,
            "install_cmd": "npm install -g opencode-ai" if sys.platform == "win32" else "curl -fsSL https://opencode.ai/install | bash",
            "install_hint": prereq,
            "argv": None,
            "missing_prereq": prereq,
        }

    if aid == "pi-durable":
        cached = _PI_DURABLE_PLAN_CACHE.get("plan")
        if cached and time.monotonic() - _PI_DURABLE_PLAN_CACHE.get("at", 0.0) < 30:
            return dict(cached)
        rt = _pi_durable_runtime()
        if rt is None:
            return {
                "installable": False,
                "install_cmd": "",
                "install_hint": "This copy has no core/harness/pi_durable/ runtime.",
                "argv": None,
                "missing_prereq": None,
            }
        st = rt.status()
        plan = {
            "installable": True,
            "install_cmd": st["install_cmd"],
            "install_hint": st["missing_prereq"] or "Installs the Pi Durable runtime into core/harness/pi_durable/.",
            "argv": rt.install_argv(st["npm"]) if st["npm"] else None,
            "cwd": str(rt.RUNTIME_DIR),
            "timeout": rt.INSTALL_TIMEOUT,
            "missing_prereq": st["missing_prereq"],
        }
        # Not-installed checks spawn `node` (version + node:sqlite probe); detect_all asks often.
        _PI_DURABLE_PLAN_CACHE.update(plan=dict(plan), at=time.monotonic())
        return plan

    pkg = NPM_PACKAGES.get(aid)
    if pkg:
        npm = _find_npm()
        cmd_str = f"npm install -g {pkg}"
        if npm:
            prefix = _npm_prefix(npm)
            allow = ALLOW_SCRIPTS.get(aid, [])
            cmd_str = " ".join(["npm install -g", *(["--prefix ~/.local"] if prefix else []), *allow, pkg])
            return {
                "installable": True,
                "install_cmd": cmd_str,
                "install_hint": f"Installs {aid} globally via npm.",
                "argv": [npm, "install", "-g", *prefix, *allow, pkg],
                "missing_prereq": None,
            }
        prereq = (
            f"Node.js / npm is required (install via `winget install OpenJS.NodeJS.LTS` on Windows or your package manager, then run `{cmd_str}`)."
        )
        return {
            "installable": True,
            "install_cmd": cmd_str,
            "install_hint": prereq,
            "argv": None,
            "missing_prereq": prereq,
        }

    return {
        "installable": False,
        "install_cmd": "",
        "install_hint": f"No automatic installer configured for {aid}.",
        "argv": None,
        "missing_prereq": None,
    }


def install_spec(adapter_id: str) -> dict:
    """Public metadata attached to each adapter in detect_all()."""
    plan = _install_plan(adapter_id)
    aid = (adapter_id or "").strip().lower()
    return {
        "installable": bool(plan["installable"]),
        "install_cmd": plan["install_cmd"],
        "install_hint": plan["install_hint"],
        "recommended": aid in RECOMMENDED,
        "recommended_note": RECOMMENDED.get(aid, ""),
    }


def _augment_process_path() -> None:
    """Ensure common user-level CLI bin dirs are on os.environ['PATH'] for immediate re-detection."""
    home = Path.home()
    if sys.platform == "win32":
        extra = [
            home / ".opencode" / "bin",
            Path(os.environ.get("APPDATA", "")) / "npm",
            home / ".local" / "bin",
        ]
    else:
        extra = [
            home / ".opencode" / "bin",
            home / ".local" / "bin",
            Path("/opt/homebrew/bin"),
            Path("/usr/local/bin"),
        ]
    cur = os.environ.get("PATH", "")
    parts = cur.split(os.pathsep) if cur else []
    added = False
    for p in extra:
        s = str(p)
        if s and p.is_dir() and s not in parts:
            parts.insert(0, s)
            added = True
    if added:
        os.environ["PATH"] = os.pathsep.join(parts)


def install_adapter(adapter_id: str, timeout: int = 180) -> dict:
    """Run the official installer for `adapter_id` and return structured status."""
    _PI_DURABLE_PLAN_CACHE.clear()
    plan = _install_plan(adapter_id)
    if not plan["installable"]:
        return {
            "ok": False,
            "adapter_id": adapter_id,
            "command": plan["install_cmd"],
            "error": plan["install_hint"],
            "output": "",
        }
    if plan["missing_prereq"] or not plan["argv"]:
        return {
            "ok": False,
            "adapter_id": adapter_id,
            "command": plan["install_cmd"],
            "error": plan["missing_prereq"] or "Required installer tool not found on PATH.",
            "output": "",
        }
    try:
        timeout = max(timeout, int(plan.get("timeout") or 0))
        r = subprocess.run(
            plan["argv"],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=plan.get("cwd") or None,
            env=dict(os.environ),
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "adapter_id": adapter_id,
            "command": plan["install_cmd"],
            "error": f"Installer timed out after {timeout}s.",
            "output": "",
        }
    except OSError as exc:
        return {
            "ok": False,
            "adapter_id": adapter_id,
            "command": plan["install_cmd"],
            "error": f"Failed to launch installer: {exc}",
            "output": "",
        }

    _augment_process_path()
    combined = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
    if len(combined) > 4000:
        combined = combined[-4000:]
    if r.returncode != 0:
        return {
            "ok": False,
            "adapter_id": adapter_id,
            "command": plan["install_cmd"],
            "error": f"Installer exited with code {r.returncode}.",
            "output": combined,
        }
    return {
        "ok": True,
        "adapter_id": adapter_id,
        "command": plan["install_cmd"],
        "error": "",
        "output": combined,
    }
