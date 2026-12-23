"""Resumable KB gate workflow backed by `StepJournal`.

Runs the KB verification pipeline in order, committing each step to disk before
starting the next:
  1. `code_check`   — `core/skills/write_wiki/code_check.py` (when markdown paths given)
  2. `merge_gate`   — `core/skills/delegate/merge_gate.py`
  3. `cite_review`  — `core/skills/research/cite_review.py` (when wiki/draft paths given)
  4. `integrity`    — `core/skills/integrity/kb_health.py --json --quick`

If any step fails or the turn is cut short by a quota stop, re-running with
`--resume <run_id>` replays already-passed steps from disk in 0 ms and resumes
from the exact failing or interrupted step.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import disk_watchdog
from .journal import StepJournal


def _kb_python(kb_root: Path) -> str:
    venv = kb_root / ".venv" / "bin" / "python"
    return str(venv) if venv.is_file() else sys.executable


def _run_script(kb_root: Path, cmd: list[str], timeout: int = 180) -> dict[str, Any]:
    try:
        r = subprocess.run(
            cmd,
            cwd=str(kb_root),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return {
            "ok": r.returncode == 0,
            "exit_code": r.returncode,
            "stdout": (r.stdout or "").strip()[-4000:],
            "stderr": (r.stderr or "").strip()[-2000:],
            "cmd": cmd,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "exit_code": 124, "stdout": "", "stderr": f"Timed out after {timeout}s", "cmd": cmd}
    except OSError as exc:
        return {"ok": False, "exit_code": 127, "stdout": "", "stderr": str(exc), "cmd": cmd}


def _filter_md(kb_root: Path, paths: list[str]) -> list[str]:
    out = []
    for p in paths:
        full = (kb_root / p).resolve() if not Path(p).is_absolute() else Path(p).resolve()
        if full.is_file() and full.suffix.lower() == ".md":
            try:
                out.append(full.relative_to(kb_root.resolve()).as_posix())
            except ValueError:
                out.append(str(full))
    return out


def _filter_wiki_md(md_paths: list[str]) -> list[str]:
    return [p for p in md_paths if p.startswith("wiki/") and not p.endswith("/README.md")]


def run_gate_workflow(
    kb_root: Path | str,
    *,
    paths: list[str] | None = None,
    resume_id: str | None = None,
    request_id: str = "",
    fetch_citations: bool = False,
    full_health: bool = False,
    journal_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Execute or resume the 4-stage KB gate workflow."""
    disk = disk_watchdog.status(by="gate")
    if disk["halted"]:
        return {"ok": False, "error": disk_watchdog.halt_message(disk)}
    root = Path(kb_root).resolve()
    journal = StepJournal(journal_dir=journal_dir)

    if resume_id:
        run = journal.create_or_resume("gate", run_id=resume_id)
        saved_inputs = run.state.get("inputs") or {}
        target_paths = list(paths) if paths is not None else list(saved_inputs.get("paths") or [])
        fetch_citations = fetch_citations or bool(saved_inputs.get("fetch_citations"))
        full_health = full_health or bool(saved_inputs.get("full_health"))
    else:
        target_paths = list(paths or [])
        run = journal.create_or_resume(
            "gate",
            request_id=request_id,
            inputs={
                "paths": target_paths,
                "fetch_citations": fetch_citations,
                "full_health": full_health,
            },
        )

    py = _kb_python(root)
    md_paths = _filter_md(root, target_paths)
    wiki_paths = _filter_wiki_md(md_paths)

    results: list[dict[str, Any]] = []
    failed_step: str | None = None

    def _exec_step(name: str, fn) -> bool:
        nonlocal failed_step
        replayed, out = run.step_do(name, fn, replay="safe")
        ok = bool(out.get("ok", True)) if isinstance(out, dict) else True
        results.append({
            "step": name,
            "replayed": replayed,
            "ok": ok,
            "skipped": bool(out.get("skipped")) if isinstance(out, dict) else False,
            "summary": out.get("summary") or (out.get("stderr") or out.get("stdout", ""))[:300]
            if isinstance(out, dict) else str(out)[:300],
            "output": out,
        })
        if not ok:
            failed_step = name
            return False
        return True

    # 1. code_check
    def _code_check() -> dict[str, Any]:
        if not md_paths:
            return {"ok": True, "skipped": True, "summary": "No markdown paths specified; skipped code_check."}
        script = root / "core" / "skills" / "write_wiki" / "code_check.py"
        if not script.is_file():
            return {"ok": True, "skipped": True, "summary": "code_check.py not present."}
        res = _run_script(root, [py, "-I", str(script), "--quiet", *md_paths])
        res["summary"] = "code_check passed" if res["ok"] else f"code_check failed (exit {res['exit_code']})"
        return res

    # 2. merge_gate
    def _merge_gate() -> dict[str, Any]:
        script = root / "core" / "skills" / "delegate" / "merge_gate.py"
        if not script.is_file():
            return {"ok": True, "skipped": True, "summary": "merge_gate.py not present."}
        cmd = [py, "-I", str(script), *target_paths]
        res = _run_script(root, cmd)
        res["summary"] = "merge_gate passed" if res["ok"] else f"merge_gate failed (exit {res['exit_code']})"
        return res

    # 3. cite_review
    def _cite_review() -> dict[str, Any]:
        if not wiki_paths:
            return {"ok": True, "skipped": True, "summary": "No wiki/draft paths specified; skipped cite_review."}
        script = root / "core" / "skills" / "research" / "cite_review.py"
        if not script.is_file():
            return {"ok": True, "skipped": True, "summary": "cite_review.py not present."}
        cmd = [py, "-I", str(script), "--quiet"]
        if fetch_citations:
            cmd.append("--fetch")
        cmd.extend(wiki_paths)
        res = _run_script(root, cmd, timeout=240)
        res["summary"] = "cite_review passed" if res["ok"] else f"cite_review failed (exit {res['exit_code']})"
        return res

    # 4. integrity (kb_health)
    def _integrity() -> dict[str, Any]:
        script = root / "core" / "skills" / "integrity" / "kb_health.py"
        if not script.is_file():
            return {"ok": True, "skipped": True, "summary": "kb_health.py not present."}
        cmd = [py, "-I", str(script), "--json"]
        if not full_health:
            cmd.append("--quick")
        res = _run_script(root, cmd, timeout=180)
        try:
            parsed = json.loads(res.get("stdout") or "{}")
            counts = parsed.get("counts") or {}
            errs = int(counts.get("errors", 0))
            warns = int(counts.get("warnings", 0))
            res["ok"] = errs == 0 and res["exit_code"] == 0
            res["counts"] = counts
            res["findings"] = (parsed.get("findings") or [])[:25]
            res["summary"] = f"integrity: {errs} error(s), {warns} warning(s)"
        except json.JSONDecodeError:
            res["summary"] = "integrity passed" if res["ok"] else f"integrity failed (exit {res['exit_code']})"
        return res

    for step_name, step_fn in (
        ("code_check", _code_check),
        ("merge_gate", _merge_gate),
        ("cite_review", _cite_review),
        ("integrity", _integrity),
    ):
        if not _exec_step(step_name, step_fn):
            break

    overall_ok = failed_step is None
    run.finish(
        status="completed" if overall_ok else "failed",
        summary={"ok": overall_ok, "failed_step": failed_step, "steps_run": len(results)},
    )
    return {
        "ok": overall_ok,
        "run_id": run.run_id,
        "failed_step": failed_step,
        "resume_cmd": "" if overall_ok else f"kb-tool gate --resume {run.run_id}",
        "steps": results,
    }
