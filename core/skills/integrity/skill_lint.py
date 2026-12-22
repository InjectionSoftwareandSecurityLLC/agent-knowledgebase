#!/usr/bin/env python3
"""Skill lint and hard size-cap enforcement ("lessons, not logs").

Checks every `SKILL.md` in `skills/` and `core/skills/` (plus `core/SKILL.md`)
for:
  1. Hard size caps (no silent truncation):
     - Normal `SKILL.md`: warn > 6,000 chars, error > 12,000 chars.
     - Router `SKILL.md` front-matter `description`: warn > 450 chars, error > 700 chars.
  2. "Lessons, not logs": warns when a skill reads like a dated session diary
     or incident timeline instead of reusable instructions.

Usage:
  skill_lint.py [PATH ...] [--strict] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SKILL_WARN_CHARS = 6000
SKILL_MAX_CHARS = 12000
ROUTER_DESC_WARN_CHARS = 450
ROUTER_DESC_MAX_CHARS = 700

# Existing core framework skills that predated the 12,000-char cap: warned in
# normal health runs, errored under --strict or on new writes.
GRANDFATHERED_OVERSIZED = {
    "core/skills/make_figures/SKILL.md",
    "core/skills/delegate/SKILL.md",
}

_FM_RE = re.compile(r"^---\n(.*?)\n---\n?", re.S)
_DESC_LINE_RE = re.compile(r"^description:\s*(.*)$", re.M)
_DATED_LOG_RE = re.compile(r"^\s*(?:[-*+]|#{2,4})\s*\*?\*?20\d{2}-\d{2}-\d{2}\b", re.M)
_DIARY_PHRASE_RE = re.compile(
    r"\b(?:in (?:this|our|the last) session|earlier today|last night we|today we fixed|we tried .+ then)\b",
    re.I,
)


def _extract_router_description(raw: str) -> str:
    m = _FM_RE.match(raw)
    if not m:
        return ""
    fm = m.group(1)
    dm = _DESC_LINE_RE.search(fm)
    if not dm:
        return ""
    first = dm.group(1).strip()
    if first in (">", "|", ">-", "|-"):
        # Multi-line folded/literal block scalar
        lines = fm[dm.end():].splitlines()
        out = []
        for ln in lines:
            if not ln.strip():
                out.append("")
            elif ln.startswith((" ", "\t")):
                out.append(ln.strip())
            else:
                break
        return " ".join(x for x in out if x).strip()
    return first.strip("\"'")


def is_router_skill(rel_path: str) -> bool:
    norm = (rel_path or "").replace("\\", "/").strip("/")
    if norm == "core/SKILL.md":
        return True
    parts = norm.split("/")
    return len(parts) == 3 and parts[0] == "skills" and parts[2] == "SKILL.md"


def validate_skill_content(
    raw: str,
    *,
    rel_path: str = "",
    is_router: bool | None = None,
    strict: bool = True,
) -> list[dict[str, Any]]:
    """Lint a single SKILL.md string. Returns list of `{severity, category, path, message}`."""
    findings: list[dict[str, Any]] = []
    norm = (rel_path or "").replace("\\", "/").lstrip("/")
    router = is_router_skill(norm) if is_router is None else bool(is_router)
    chars = len(raw)

    # 1. Size caps
    if chars > SKILL_MAX_CHARS:
        sev = "error" if (strict or norm not in GRANDFATHERED_OVERSIZED) else "warning"
        findings.append({
            "severity": sev,
            "category": "skill_lint",
            "path": norm,
            "message": f"Skill is {chars} chars (hard cap {SKILL_MAX_CHARS}); split details into a paired wiki article or script.",
        })
    elif chars > SKILL_WARN_CHARS:
        findings.append({
            "severity": "warning",
            "category": "skill_lint",
            "path": norm,
            "message": f"Skill is {chars} chars (soft cap {SKILL_WARN_CHARS}); keep skills lean and move explanations to the wiki.",
        })

    # 2. Router description cap
    if router:
        desc = _extract_router_description(raw)
        dlen = len(desc)
        if dlen > ROUTER_DESC_MAX_CHARS:
            findings.append({
                "severity": "error",
                "category": "skill_lint",
                "path": norm,
                "message": f"Router description is {dlen} chars (hard cap {ROUTER_DESC_MAX_CHARS}); tighten it so every session stays lean.",
            })
        elif dlen > ROUTER_DESC_WARN_CHARS:
            findings.append({
                "severity": "warning",
                "category": "skill_lint",
                "path": norm,
                "message": f"Router description is {dlen} chars (soft cap {ROUTER_DESC_WARN_CHARS}).",
            })

    # 3. "Lessons, not logs" check
    body = _FM_RE.sub("", raw, count=1)
    dated_hits = len(_DATED_LOG_RE.findall(body))
    diary_hits = len(_DIARY_PHRASE_RE.findall(body))
    if dated_hits >= 3 or diary_hits >= 2:
        reasons = []
        if dated_hits >= 3:
            reasons.append(f"{dated_hits} dated log bullets")
        if diary_hits >= 2:
            reasons.append(f"{diary_hits} session-diary phrases")
        findings.append({
            "severity": "warning",
            "category": "skill_lint",
            "path": norm,
            "message": f"Looks like an incident/session log ({', '.join(reasons)}) — distill into reusable procedures ('lessons, not logs').",
        })

    return findings


def lint_kb_skills(
    kb_root: Path | str,
    *,
    paths: list[str] | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    root = Path(kb_root).resolve()
    targets: list[Path] = []
    if paths:
        for p in paths:
            full = (root / p).resolve() if not Path(p).is_absolute() else Path(p).resolve()
            if full.is_file():
                targets.append(full)
            elif full.is_dir():
                targets.extend(sorted(full.rglob("SKILL.md")))
    else:
        core_router = root / "core" / "SKILL.md"
        if core_router.is_file():
            targets.append(core_router)
        for base in (root / "skills", root / "core" / "skills"):
            if base.is_dir():
                for p in sorted(base.rglob("SKILL.md")):
                    if "/_drafts/" in p.as_posix():
                        continue
                    targets.append(p)

    findings: list[dict[str, Any]] = []
    checked = 0
    for p in targets:
        try:
            rel = p.relative_to(root).as_posix()
        except ValueError:
            rel = str(p)
        try:
            raw = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        checked += 1
        findings.extend(validate_skill_content(raw, rel_path=rel, strict=strict))

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    return {
        "ok": errors == 0,
        "checked": checked,
        "errors": errors,
        "warnings": warnings,
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Lint KB SKILL.md files for size caps and log-shaped content.")
    ap.add_argument("paths", nargs="*", help="Specific SKILL.md files or folders (default: all KB skills).")
    ap.add_argument("--strict", action="store_true", help="Treat grandfathered oversized core skills as errors.")
    ap.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = ap.parse_args(argv)

    kb_root = Path(__file__).resolve().parents[3]
    res = lint_kb_skills(kb_root, paths=args.paths or None, strict=args.strict)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Skill lint: checked {res['checked']} skills — {res['errors']} error(s), {res['warnings']} warning(s)")
        for f in res["findings"]:
            print(f"  [{f['severity'].upper()}] {f['path']}: {f['message']}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
