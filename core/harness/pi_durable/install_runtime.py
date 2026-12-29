"""Find, check and install the Pi Durable runtime (Python stdlib only).

One source of truth for the setup script (`core/skills/setup/install.py`) and the harness's
one-click installer (`core/harness/adapters/_installer.py`); both load this file by path, so it
must not import anything outside the standard library.

The runtime is the npm project next to this file. "Installed" means its `node_modules` holds
`@earendil-works/pi-durable`; the KB's durable tools and jobs (`kb-jobs.mjs`, `kb-guards.mjs`)
then load on every run without further setup.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

RUNTIME_DIR = Path(__file__).resolve().parent
PACKAGE = "@earendil-works/pi-durable"
NODE_REQUIREMENT = "Node.js 22.13+ (built-in node:sqlite) and npm"
INSTALL_TIMEOUT = 900


def find_node(override: str | None = None) -> str | None:
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    found = shutil.which("node")
    if found:
        return found
    for candidate in (Path("/opt/homebrew/bin/node"), Path("/usr/local/bin/node"), Path("/usr/bin/node")):
        if candidate.is_file() and os.access(str(candidate), os.X_OK):
            return str(candidate)
    return None


def find_npm(node: str | None = None) -> str | None:
    if sys.platform == "win32":
        found = shutil.which("npm.cmd") or shutil.which("npm")
    else:
        found = shutil.which("npm")
    if found:
        return found
    if node:  # npm ships next to node (Homebrew, nvm, Volta, official installers)
        for name in ("npm.cmd", "npm") if sys.platform == "win32" else ("npm",):
            cand = Path(node).parent / name
            if cand.is_file() and os.access(str(cand), os.X_OK):
                return str(cand)
    return None


def node_version(node: str) -> str:
    try:
        r = subprocess.run([node, "-v"], capture_output=True, text=True, timeout=5, check=False)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def node_has_sqlite(node: str) -> bool:
    """True when this Node loads `node:sqlite` without flags (what the runtime's storage needs)."""
    probe = "import('node:sqlite').then(()=>process.exit(0),()=>process.exit(1))"
    try:
        r = subprocess.run([node, "--no-warnings", "-e", probe], capture_output=True, text=True, timeout=10, check=False)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def runtime_installed(runtime_dir: Path = RUNTIME_DIR) -> bool:
    return (runtime_dir / "runner.mjs").is_file() and (
        runtime_dir / "node_modules" / "@earendil-works" / "pi-durable" / "package.json"
    ).is_file()


def install_argv(npm: str, runtime_dir: Path = RUNTIME_DIR) -> list[str]:
    # `--prefix` on the command line pins the install to this folder even when the user's
    # npm config sets a global prefix (e.g. NPM_CONFIG_PREFIX in Docker).
    verb = "ci" if (runtime_dir / "package-lock.json").is_file() else "install"
    return [npm, verb, "--prefix", str(runtime_dir), "--no-audit", "--no-fund"]


def display_cmd(runtime_dir: Path = RUNTIME_DIR) -> str:
    verb = "ci" if (runtime_dir / "package-lock.json").is_file() else "install"
    return f"cd core/harness/pi_durable && npm {verb}"


def status(runtime_dir: Path = RUNTIME_DIR, node_override: str | None = None) -> dict:
    """Installed state plus what's missing to install it. Cheap when already installed."""
    node = find_node(node_override)
    installed = bool(node) and runtime_installed(runtime_dir)
    out = {
        "installed": installed,
        "node": node,
        "node_version": "",
        "npm": None,
        "missing_prereq": None,
        "install_cmd": display_cmd(runtime_dir),
    }
    if installed:
        return out
    if not node:
        out["missing_prereq"] = f"Pi Durable needs {NODE_REQUIREMENT}; Node.js was not found."
        return out
    out["node_version"] = node_version(node)
    if not node_has_sqlite(node):
        out["missing_prereq"] = (
            f"Pi Durable needs {NODE_REQUIREMENT}; found Node {out['node_version'] or '(unknown)'}, "
            "which lacks node:sqlite. Upgrade Node, then install again."
        )
        return out
    out["npm"] = find_npm(node)
    if not out["npm"]:
        out["missing_prereq"] = f"Pi Durable needs {NODE_REQUIREMENT}; npm was not found next to {node}."
    return out


def install(runtime_dir: Path = RUNTIME_DIR, timeout: int = INSTALL_TIMEOUT) -> dict:
    """Install the runtime's npm dependencies. Returns {ok, command, error, output}."""
    st = status(runtime_dir)
    res = {"ok": False, "command": st["install_cmd"], "error": "", "output": ""}
    if st["installed"]:
        res["ok"] = True
        return res
    if st["missing_prereq"]:
        res["error"] = st["missing_prereq"]
        return res
    try:
        r = subprocess.run(
            install_argv(st["npm"], runtime_dir),
            cwd=str(runtime_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
            env=dict(os.environ),
        )
    except subprocess.TimeoutExpired:
        res["error"] = f"npm timed out after {timeout}s."
        return res
    except OSError as exc:
        res["error"] = f"Failed to launch npm: {exc}"
        return res
    res["output"] = ((r.stdout or "") + (r.stderr or ""))[-4000:]
    res["ok"] = r.returncode == 0 and runtime_installed(runtime_dir)
    if not res["ok"]:
        res["error"] = f"npm exited with status {r.returncode}." if r.returncode else "npm finished, but the runtime was not found."
    return res
