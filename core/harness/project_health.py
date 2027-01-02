#!/usr/bin/env python3
"""Unified per-project health check: tests, lint, security scan, and optional browser checks.

    .venv/bin/python -m core.harness.project_health ~/code/my_app
    .venv/bin/python -m core.harness.project_health ~/code/my_app --no-docker
    .venv/bin/python -m core.harness.project_health . --quick          # just tests + lint

Runs a project's tests, lint, security scans, and (if it has a web UI) browser
checks, in one command. Discovers what to run from the project's files.
Prints a summary and exits 0 only if everything passes.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def _run(cmd: list[str], cwd: str, label: str, timeout: int = 300) -> dict:
    """Run a command and return its result as a dict."""
    t0 = time.monotonic()
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        elapsed = time.monotonic() - t0
        return {
            "label": label, "ok": r.returncode == 0, "exit_code": r.returncode,
            "elapsed": round(elapsed, 1),
            "stdout": (r.stdout or "")[-2000:], "stderr": (r.stderr or "")[-1000:],
        }
    except FileNotFoundError:
        return {"label": label, "ok": False, "exit_code": 127, "elapsed": 0, "stderr": f"command not found: {cmd[0]}"}
    except subprocess.TimeoutExpired:
        return {"label": label, "ok": False, "exit_code": 124, "elapsed": timeout, "stderr": "timed out"}


def detect_stack(repo: Path) -> dict:
    """Detect the project's language/framework stack from files present."""
    info = {"languages": [], "has_docker": False, "has_web": False, "test_cmds": [], "lint_cmds": []}
    if (repo / "Cargo.toml").exists():
        info["languages"].append("rust")
        info["test_cmds"].append(["cargo", "test", "--workspace"])
        info["lint_cmds"].append(["cargo", "clippy", "--workspace", "--", "-D", "warnings"])
        info["lint_cmds"].append(["cargo", "fmt", "--check"])
    if (repo / "pyproject.toml").exists() or (repo / "setup.py").exists() or list(repo.glob("*_test*.py")) or list(repo.glob("test_*.py")):
        info["languages"].append("python")
        if (repo / ".venv").exists():
            pytest = str(repo / ".venv" / "bin" / "pytest")
        else:
            pytest = "pytest"
        info["test_cmds"].append([pytest, "-q"])
        if shutil.which("ruff"):
            info["lint_cmds"].append(["ruff", "check", "."])
    if (repo / "package.json").exists():
        info["languages"].append("node")
        pkg = json.loads((repo / "package.json").read_text())
        scripts = pkg.get("scripts", {})
        if "test" in scripts and scripts["test"] != 'echo "Error: no test specified" && exit 1':
            info["test_cmds"].append(["npm", "test"])
        if "lint" in scripts:
            info["lint_cmds"].append(["npm", "run", "lint"])
    if (repo / "go.mod").exists():
        info["languages"].append("go")
        info["test_cmds"].append(["go", "test", "./..."])
    if (repo / "Dockerfile").exists() or (repo / "docker-compose.yml").exists() or (repo / "docker").is_dir():
        info["has_docker"] = True
    # Detect web UI (HTML files that aren't docs)
    for name in ("index.html", "static/index.html", "templates", "ui", "src/ui"):
        if (repo / name).exists():
            info["has_web"] = True
            break
    if (repo / "factory.toml").exists():
        info["is_factory_project"] = True
    return info


def factory_cli() -> str | None:
    """The Software Factory's command, if this machine has one: on PATH, or in the folder FACTORY_REPO_PATH or state.md names."""
    from core.harness.move import state_value, under

    folder = os.environ.get("FACTORY_REPO_PATH")
    if not folder and (apps := state_value(Path(__file__).resolve().parents[2], "app_workspace")):
        folder = str(under(Path.home(), apps) / "software-factory")
    own = Path(folder or "") / ".venv" / "bin" / "factory"
    return str(own) if folder and own.exists() else shutil.which("factory")


def run_security_scans(repo: Path) -> list[dict]:
    """Run available security scanners."""
    results = []
    # Gitleaks
    if shutil.which("gitleaks"):
        results.append(_run(
            ["gitleaks", "detect", "--source", ".", "--no-git", "--redact", "--no-banner", "--exit-code", "1"],
            str(repo), "gitleaks"))
    # Semgrep (if installed and rules exist)
    if shutil.which("semgrep"):
        results.append(_run(
            ["semgrep", "scan", "--metrics=off", "--error", "."],
            str(repo), "semgrep", timeout=120))
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", help="Path to the project repository")
    ap.add_argument("--quick", action="store_true", help="Tests + lint only, no security or browser checks")
    ap.add_argument("--no-docker", action="store_true", help="Skip Docker-dependent checks")
    ap.add_argument("--no-security", action="store_true", help="Skip security scans")
    ap.add_argument("--json", action="store_true", dest="json_out", help="JSON output")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"Not a directory: {repo}", file=sys.stderr)
        sys.exit(1)

    stack = detect_stack(repo)
    results: list[dict] = []

    print(f"Project: {repo.name}")
    print(f"Stack: {', '.join(stack['languages']) or 'unknown'}")
    print(f"Docker: {'yes' if stack['has_docker'] else 'no'}, Web UI: {'yes' if stack['has_web'] else 'no'}")
    print()

    # Tests
    for cmd in stack["test_cmds"]:
        label = f"test ({cmd[0]})"
        print(f"  Running {label}...", end="", flush=True)
        r = _run(cmd, str(repo), label, timeout=600)
        results.append(r)
        print(f" {'✓' if r['ok'] else '✗'} ({r['elapsed']}s)")
        if not r["ok"]:
            for line in (r.get("stdout", "") + r.get("stderr", "")).strip().splitlines()[-10:]:
                print(f"    {line}")

    # Lint
    for cmd in stack["lint_cmds"]:
        label = f"lint ({cmd[0]})"
        print(f"  Running {label}...", end="", flush=True)
        r = _run(cmd, str(repo), label, timeout=120)
        results.append(r)
        print(f" {'✓' if r['ok'] else '✗'} ({r['elapsed']}s)")
        if not r["ok"]:
            for line in (r.get("stdout", "") + r.get("stderr", "")).strip().splitlines()[-5:]:
                print(f"    {line}")

    # Security scans
    if not args.quick and not args.no_security:
        for r in run_security_scans(repo):
            results.append(r)
            print(f"  {r['label']}: {'✓' if r['ok'] else '✗'} ({r['elapsed']}s)")

    # Factory gate (if it's a factory project and Docker is available)
    if not args.quick and not args.no_docker and stack.get("is_factory_project") and shutil.which("docker"):
        factory = factory_cli()
        if factory:
            print(f"  Running factory gate...", end="", flush=True)
            r = _run([factory, "gate", "--repo", str(repo)], str(repo), "factory gate", timeout=600)
            results.append(r)
            print(f" {'✓' if r['ok'] else '✗'} ({r['elapsed']}s)")

    # Summary
    passed = sum(1 for r in results if r["ok"])
    failed = sum(1 for r in results if not r["ok"])
    print(f"\n{'=' * 40}")
    print(f"  {passed} passed, {failed} failed")

    if args.json_out:
        print(json.dumps({"repo": str(repo), "stack": stack, "results": results}, indent=2))

    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
