#!/usr/bin/env python3
"""Run a project's tests on real x64 Linux, from a Mac or a Linux machine (`kb-tool linux-test`).

The rule it serves is core/conventions/platforms.md: a pass on macOS says nothing about Linux.
It copies the project (what git tracks, plus new files git doesn't ignore; never ignored files,
so no `.env`) into throwaway containers and runs its tests there as a normal user:

  arch     x64 Arch Linux, what Omarchy is built on. Emulated on an Apple-silicon Mac, so slower.
  docker   with --docker: also inside a real Linux Docker daemon, for projects that start
           containers. Docker Desktop hides file-ownership faults; this doesn't.

Both use a user whose ID isn't 1000, a small in-memory /tmp and no unlocked keyring, which are
the usual ways "works on my Mac" breaks. The project folder itself is never changed. Containers
are removed afterwards, also on Ctrl-C, and so are images this run had to download (--keep-images
keeps them for the next run).

  kb-tool linux-test [REPO] [--cmd CMD] [--setup CMD] [--packages a,b] [--paths core,docs]
                     [--docker] [--images tag,tag] [--docker-packages a,b]
                     [--timeout MIN] [--lines N] [--keep-images] [--json]

Python, Node, Go and Rust projects are recognised; for anything else give --cmd. CMD and the
setup command run in bash, in the project's folder. Exit code: 0 passed, 1 tests failed,
2 couldn't run them.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.harness import disk_watchdog  # noqa: E402

ARCH_IMAGE = "archlinux:latest"
DOCKER_IMAGE = "docker:dind"
UID = 1234
# As systemd mounts it: small, in memory, and programs may run from it (Docker's default says no).
TMP = "/tmp:size=2g,mode=1777,exec,nosuid,nodev"
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "target", "dist"}

# file that marks the stack: (Arch packages, Alpine packages, setup, tests)
_PY = ("python uv", "python3 uv", "uv venv -q ~/venv && uv pip install -q pytest && ", "pytest -q")
STACKS = (
    ("pyproject.toml", *_PY[:2], _PY[2] + "{ uv pip install -q -e '.[dev]' || uv pip install -q -e .; }", _PY[3]),
    ("requirements.txt", *_PY[:2], _PY[2] + "uv pip install -q -r requirements.txt", _PY[3]),
    ("package.json", "nodejs npm", "nodejs npm", "if [ -f package-lock.json ]; then npm ci --silent; else npm install --silent; fi", "npm test"),
    ("go.mod", "go", "go", "go mod download", "go test ./..."),
    ("Cargo.toml", "rust base-devel", "rust cargo build-base", "cargo fetch", "cargo test"),
)
INSTALL = {
    # Arch's own package sandbox can't start under emulation.
    "arch": "pacman -Syu --disable-sandbox --noconfirm --needed",
    "docker": "apk add --no-cache",
}
BASE_PACKAGES = {"arch": "git procps-ng which", "docker": "bash git procps shadow which"}

# Exit codes of the script below, so a broken setup is never mistaken for a failed test.
PACKAGES_FAILED, SETUP_FAILED, TESTS_FAILED = 97, 98, 99
ROOT_SCRIPT = """\
{install} {packages} >/tmp/packages.log 2>&1 || {{ tail -20 /tmp/packages.log; exit %d; }}
useradd -m -u {uid} tester
if [ -S /var/run/docker.sock ]; then
  groupadd -f docker; usermod -aG docker tester; chgrp docker /var/run/docker.sock
fi
exec su tester -s /bin/bash -c "bash /linux-test/user.sh"
""" % PACKAGES_FAILED
USER_SCRIPT = """\
export HOME=/home/tester CI=1 PATH="/home/tester/venv/bin:$PATH" VIRTUAL_ENV=/home/tester/venv
mkdir ~/project && cd ~/project && tar xf /linux-test/project.tar --no-same-owner || exit %d
git config --global user.name tester; git config --global user.email tester@example.invalid
git config --global init.defaultBranch main
git init -q && git add -A && git commit -qm copy
bash /linux-test/setup.sh || exit %d
echo "::tests"
bash /linux-test/tests.sh || {{ echo "(exit code $?)"; exit %d; }}
""".replace("{{", "{").replace("}}", "}") % (SETUP_FAILED, SETUP_FAILED, TESTS_FAILED)


class LinuxTestError(RuntimeError):
    """The tests couldn't be run at all."""


def detect(repo: Path) -> tuple[str, str, str, str] | None:
    return next((stack[1:] for stack in STACKS if (repo / stack[0]).is_file()), None)


def project_files(repo: Path, only: list[str]) -> list[str]:
    """Paths to copy, relative to the project."""
    if any(Path(p).is_absolute() or ".." in Path(p).parts for p in only):
        raise LinuxTestError("--paths are relative to the project.")
    git = subprocess.run(["git", "-C", str(repo), "ls-files", "-coz", "--exclude-standard", "--", *only],
                         capture_output=True, text=True, check=False)
    if git.returncode == 0:
        return sorted({p for p in git.stdout.split("\0") if p and os.path.lexists(repo / p)})
    found: list[str] = []
    for root in [repo / p for p in only] or [repo]:
        if root.is_file():
            found.append(str(root.relative_to(repo)))
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            found += [str((Path(folder) / f).relative_to(repo)) for f in files]
    return sorted(found)


def pack(repo: Path, only: list[str], target: Path) -> int:
    files = project_files(repo, only)
    if not files:
        raise LinuxTestError(f"Nothing to copy from {repo}.")
    with tarfile.open(target, "w") as tar:
        for rel in files:
            tar.add(repo / rel, arcname=rel)
    return len(files)


def docker(*args: str, **kw) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=False, **kw)


def must(proc: subprocess.CompletedProcess[str], what: str) -> str:
    if proc.returncode != 0:
        raise LinuxTestError(f"{what}: {(proc.stderr or proc.stdout).strip()[-600:]}")
    return proc.stdout.strip()


class Runner:
    """One command's containers and images, all removed by close()."""

    def __init__(self, *, timeout_min: float, keep_images: bool) -> None:
        self.timeout = timeout_min * 60
        self.keep_images = keep_images
        self.names: list[str] = []
        self.pulled: list[str] = []
        self.stopping = False

    def pull(self, image: str, *platform: str) -> None:
        if docker("image", "inspect", image).returncode == 0:
            return
        self.pulled.append(image)
        must(docker("pull", "-q", *platform, image), f"Couldn't download {image}")

    def start(self, kind: str, scripts: Path) -> str:
        name = f"kb-linux-test-{kind}-{secrets.token_hex(4)}"
        image, platform = (ARCH_IMAGE, ("--platform", "linux/amd64")) if kind == "arch" else (DOCKER_IMAGE, ())
        self.pull(image, *platform)
        if self.stopping:
            raise LinuxTestError("Stopped.")
        self.names.append(name)
        # `timeout` inside the container ends it even if this program is killed outright.
        life = str(int(self.timeout + 300))
        main = ["sleep", life] if kind == "arch" else ["timeout", life, "dockerd-entrypoint.sh"]
        must(docker("run", "-d", "--rm", "--name", name, *platform, "--tmpfs", TMP,
                    *(["--privileged"] if kind == "docker" else ["--init"]), "--entrypoint", main[0], image, *main[1:]),
             f"Couldn't start {image}")
        must(docker("cp", f"{scripts}/.", f"{name}:/linux-test"), "Couldn't copy the project in")
        return name

    def load_images(self, name: str, images: list[str]) -> None:
        for _ in range(60):
            if docker("exec", name, "docker", "info").returncode == 0:
                break
            time.sleep(1)
        else:
            raise LinuxTestError("The Linux Docker daemon didn't start.")
        if images:
            save = subprocess.Popen(["docker", "save", *images], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            load = docker("exec", "-i", name, "docker", "load", stdin=save.stdout)
            if save.stdout:
                save.stdout.close()
            if save.wait() != 0:
                raise LinuxTestError(f"Couldn't read the images {', '.join(images)}. Build them first?")
            must(load, "Couldn't load the images")

    def run(self, kind: str, scripts: Path, images: list[str]) -> dict:
        began = time.monotonic()
        try:
            name = self.start(kind, scripts)
            if kind == "docker":
                self.load_images(name, images)
            try:
                proc = subprocess.run(["docker", "exec", name, "sh", "/linux-test/root.sh"], stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, errors="replace", timeout=self.timeout, check=False)
                code, out = proc.returncode, proc.stdout
            except subprocess.TimeoutExpired as exc:
                raw = exc.stdout or ""
                code, out = None, raw.decode(errors="replace") if isinstance(raw, bytes) else raw
        except LinuxTestError as exc:
            code, out = -1, str(exc)
        result = {0: "passed", TESTS_FAILED: "failed", PACKAGES_FAILED: "packages didn't install",
                  SETUP_FAILED: "setup failed", None: "timed out"}.get(code, "couldn't run")
        before, mark, after = out.partition("::tests\n")
        return {"where": kind, "result": result, "seconds": round(time.monotonic() - began), "output": after if mark else before}

    def close(self) -> None:
        self.stopping = True
        if self.names:
            docker("rm", "-f", "-v", *self.names)
        if self.pulled and not self.keep_images:
            docker("rmi", *self.pulled)  # one still used by another run stays


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="kb-tool linux-test", description="Run a project's tests on real x64 Linux.")
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--cmd", help="test command (default: from the kind of project)")
    ap.add_argument("--setup", help="command that installs what the tests need, instead of the default")
    ap.add_argument("--packages", default="", help="extra Arch packages, comma-separated")
    ap.add_argument("--paths", default="", help="copy only these files or folders, comma-separated")
    ap.add_argument("--docker", action="store_true", help="also run inside a real Linux Docker daemon")
    ap.add_argument("--images", default="", help="local images the tests need there, comma-separated (implies --docker)")
    ap.add_argument("--docker-packages", default="", help="extra Alpine packages for that run, comma-separated")
    ap.add_argument("--timeout", type=float, default=20, help="minutes per run (default 20)")
    ap.add_argument("--lines", type=int, default=30, help="lines of output to show per run")
    ap.add_argument("--keep-images", action="store_true", help="keep downloaded images for the next run")
    ap.add_argument("--json", action="store_true")
    return ap


def split(raw: str) -> list[str]:
    return [p.strip() for p in raw.split(",") if p.strip()]


def write_scripts(folder: Path, kind: str, args: argparse.Namespace, stack: tuple[str, str, str, str] | None) -> None:
    wanted = split(args.packages) if kind == "arch" else split(args.docker_packages)
    packages = [BASE_PACKAGES[kind], *((stack[0 if kind == "arch" else 1],) if stack else ()), *wanted]
    folder.mkdir()
    (folder / "root.sh").write_text(ROOT_SCRIPT.format(install=INSTALL[kind], packages=" ".join(packages), uid=UID))
    (folder / "user.sh").write_text(USER_SCRIPT)
    (folder / "setup.sh").write_text((args.setup if args.setup is not None else stack[2] if stack else "true") + "\n")
    (folder / "tests.sh").write_text((args.cmd or (stack[3] if stack else "")) + "\n")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = Path(args.repo).expanduser().resolve()
    runner = Runner(timeout_min=args.timeout, keep_images=args.keep_images)

    def stop(signum: int, _frame: object) -> None:
        for s in signals:
            signal.signal(s, signal.SIG_IGN)
        runner.close()
        raise SystemExit(128 + signum)

    signals = [getattr(signal, n) for n in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, n)]
    previous = {s: signal.signal(s, stop) for s in signals}
    try:
        if not repo.is_dir():
            raise LinuxTestError(f"No such folder: {repo}")
        stack = detect(repo)
        if not (args.cmd or stack):
            raise LinuxTestError("Can't tell how to test this project: give --cmd (and --setup, --packages).")
        if shutil.which("docker") is None or docker("info").returncode != 0:
            raise LinuxTestError("Docker isn't running, or your user can't use it.")
        disk = disk_watchdog.status(by="linux-test")
        if disk["level"] != "ok":
            raise LinuxTestError(f"Only {disk['free_gb']} GB of disk space free; this downloads up to 2 GB. Free some first.")
        kinds = ["arch"] + (["docker"] if args.docker or args.images else [])
        with tempfile.TemporaryDirectory(prefix="kb-linux-test-") as tmp:
            tar = Path(tmp) / "project.tar"
            count = pack(repo, split(args.paths), tar)
            if not args.json:
                print(f"Testing {repo.name} ({count} files) on: {', '.join(kinds)}. This takes a few minutes.", file=sys.stderr)
            for kind in kinds:
                write_scripts(Path(tmp) / kind, kind, args, stack)
                shutil.copy(tar, Path(tmp) / kind / "project.tar")
            with ThreadPoolExecutor(len(kinds)) as pool:
                results = list(pool.map(lambda k: runner.run(k, Path(tmp) / k, split(args.images)), kinds))
    except LinuxTestError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}) if args.json else f"linux-test: {exc}", file=sys.stdout if args.json else sys.stderr)
        return 2
    finally:
        runner.close()
        for s, handler in previous.items():
            signal.signal(s, handler)
    ok = all(r["result"] == "passed" for r in results)
    for r in results:
        r["output"] = "\n".join(r["output"].rstrip().splitlines()[-args.lines:])
    if args.json:
        print(json.dumps({"ok": ok, "runs": results}, indent=2))
    else:
        for r in results:
            print(f"\n=== {r['where']}: {r['result']} ({r['seconds']} s)\n{r['output']}")
    return 0 if ok else 1 if all(r["result"] in ("passed", "failed") for r in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
