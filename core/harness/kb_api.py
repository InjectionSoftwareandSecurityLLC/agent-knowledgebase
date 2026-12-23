"""Knowledgebase browsing, rendering, search, tasks/drafts, and maintenance wrappers.

Reads the live KB directory directly so edits made by any agent or local CLI
appear immediately across all connected devices.
"""
import html as html_lib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
    from markdown_it import MarkdownIt
    from mdit_py_plugins.anchors import anchors_plugin
    from mdit_py_plugins.footnote import footnote_plugin
    from pygments import highlight as pyg_highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import get_lexer_by_name
    from pygments.util import ClassNotFound
except ImportError:  # pragma: no cover
    yaml = None
    MarkdownIt = None

SKIP_DIRS = {".git", ".venv", "_site", "__pycache__", "node_modules"}
FM_RE = re.compile(r"^---\n(.*?)\n---\n?", re.S)


def _highlight(code: str, lang: str, _attrs: str) -> str:
    if not lang:
        return ""
    try:
        lexer = get_lexer_by_name(lang, stripall=True)
        return pyg_highlight(code, lexer, HtmlFormatter(nowrap=False, cssclass="codehilite"))
    except ClassNotFound:
        return ""


def _build_md():
    if MarkdownIt is None:
        return None
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "highlight": _highlight})
    md.enable(["table", "strikethrough"])
    md.use(footnote_plugin)
    md.use(anchors_plugin, max_level=4)
    return md


_MD = _build_md()


def split_front_matter(text: str) -> tuple[dict, str]:
    m = FM_RE.match(text)
    if not m:
        return {}, text
    body = text[m.end():]
    if yaml is not None:
        try:
            meta = yaml.safe_load(m.group(1)) or {}
            if isinstance(meta, dict):
                return meta, body
        except Exception:
            pass
    return {}, body


def list_kb_tree(kb_root: Path) -> list[dict]:
    """Return top-level sections and their markdown files for the KB browser."""
    sections = []
    for top in ("skills", "wiki", "core", "grill_sessions"):
        base = kb_root / top
        if not base.is_dir():
            continue
        items = []
        for dp, dns, fns in os.walk(base):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and d != "static")
            for f in sorted(fns):
                if not f.endswith(".md"):
                    continue
                full = Path(dp) / f
                rel = full.relative_to(kb_root).as_posix()
                items.append(rel)
        sections.append({"section": top, "count": len(items), "files": items})
    for root_md in ("README.md", "AGENTS.md"):
        if (kb_root / root_md).is_file():
            sections.insert(0, {"section": "root", "count": 1, "files": [root_md]})
    # Merge root files into one section cleanly.
    merged = []
    root_files = []
    for s in sections:
        if s["section"] == "root":
            root_files.extend(s["files"])
        else:
            merged.append(s)
    if root_files:
        merged.insert(0, {"section": "root", "count": len(root_files), "files": sorted(root_files)})
    return merged


def read_kb_page(kb_root: Path, rel_path: str) -> dict:
    clean = rel_path.strip().lstrip("/")
    target = (kb_root / clean).resolve()
    root_real = kb_root.resolve()
    if os.path.commonpath([str(root_real), str(target)]) != str(root_real):
        raise PermissionError("Path escapes KB root.")
    rel = target.relative_to(root_real).as_posix()
    parts = set(rel.split("/"))
    if parts & SKIP_DIRS or not target.name.endswith(".md"):
        raise PermissionError("Only Markdown KB pages may be viewed.")
    if not target.is_file():
        raise FileNotFoundError(f"Page not found: {clean}")
    raw = target.read_text(encoding="utf-8", errors="replace")
    meta, body = split_front_matter(raw)
    rendered = _MD.render(body) if _MD is not None else f"<pre>{html_lib.escape(body)}</pre>"
    title = meta.get("title") or meta.get("name")
    if not title:
        m = re.search(r"^#\s+(.+)$", body, re.M)
        title = m.group(1).strip() if m else target.name
    return {
        "path": rel,
        "title": str(title),
        "meta": meta,
        "sensitivity": str(meta.get("sensitivity", "unlabeled")),
        "markdown": raw,
        "html": rendered,
    }


def search_kb(kb_root: Path, query: str, limit: int = 30) -> list[dict]:
    q = (query or "").strip().lower()
    if not q:
        return []
    terms = [t for t in re.split(r"\s+", q) if t]
    hits = []
    root_real = kb_root.resolve()
    for top in ("wiki", "skills", "core", "grill_sessions"):
        base = root_real / top
        if not base.is_dir():
            continue
        for dp, dns, fns in os.walk(base):
            dns[:] = [d for d in dns if d not in SKIP_DIRS and d != "static"]
            for f in fns:
                if not f.endswith(".md"):
                    continue
                full = Path(dp) / f
                rel = full.relative_to(root_real).as_posix()
                try:
                    txt = full.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                low = txt.lower()
                if not all(t in low or t in rel.lower() for t in terms):
                    continue
                score = 0
                if q in rel.lower():
                    score += 50
                first_h1 = re.search(r"^#\s+(.+)$", txt, re.M)
                title = first_h1.group(1).strip() if first_h1 else f
                if q in title.lower():
                    score += 40
                score += sum(low.count(t) for t in terms)
                if rel.startswith("wiki/"):
                    score += 10
                idx = low.find(terms[0])
                snippet = ""
                if idx >= 0:
                    start = max(0, idx - 80)
                    end = min(len(txt), idx + 160)
                    snippet = re.sub(r"\s+", " ", txt[start:end]).strip()
                hits.append({"path": rel, "title": title, "score": score, "snippet": snippet})
    hits.sort(key=lambda x: (-x["score"], x["path"]))
    return hits[:limit]


TASK_STATUS = {" ": "open", ">": "doing", "?": "waiting", "x": "done", "X": "done"}
_TASK_ITEM = re.compile(r"^(?P<indent>[ \t]*)(?:[-*+]|\d+[.)])\s+(?:\[(?P<st>[ >?xX])\]\s+)?(?P<text>.*)$")
_TASK_HEAD = re.compile(r"^(?P<hashes>#{2,4})\s+(?P<title>.+?)\s*#*\s*$")
_TASK_TITLE = re.compile(r"^\*\*(?P<title>.+?)\*\*[:.]?\s*(?P<rest>.*)$")


def _inline(text: str) -> str:
    return _MD.renderInline(text) if _MD else html_lib.escape(text)


def parse_task_board(body: str) -> list[dict]:
    """Turn tasks.md into sections of task cards for the Tasks view. Read-only: the file's
    format (headings, `- [ ]` items, nesting by indent) is what agents write and stays as is."""
    sections: list[dict] = []
    cur: dict | None = None
    stack: list[tuple[int, dict]] = []  # (indent, item) for nesting
    last_item: dict | None = None
    in_fence = False

    def new_section(title: str, level: int) -> dict:
        sec = {"title": title, "title_html": _inline(title), "level": level, "intro": [], "items": []}
        sections.append(sec)
        return sec

    for raw in body.splitlines():
        line = raw.rstrip()
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if in_fence:
            continue
        h = _TASK_HEAD.match(line)
        if h:
            cur = new_section(h.group("title"), len(h.group("hashes")))
            stack, last_item = [], None
            continue
        if line.startswith("# "):
            continue
        if cur is None:
            cur = new_section("", 2)
        m = _TASK_ITEM.match(line)
        if m:
            indent = len(m.group("indent").replace("\t", "    "))
            text = m.group("text").strip()
            st = m.group("st")
            t = _TASK_TITLE.match(text)
            item = {
                "status": TASK_STATUS.get(st, "note") if st is not None else "note",
                "title_html": _inline(t.group("title")) if t else "",
                "html": _inline(t.group("rest") if t else text),
                "children": [],
            }
            while stack and stack[-1][0] >= indent:
                stack.pop()
            (stack[-1][1]["children"] if stack else cur["items"]).append(item)
            stack.append((indent, item))
            last_item = item
            continue
        if not line.strip():
            continue
        if last_item is not None and line.startswith((" ", "\t")):
            last_item["html"] += " " + _inline(line.strip())  # wrapped continuation of an item
        else:
            cur["intro"].append(_inline(line.strip()))
            stack, last_item = [], None
    for sec in sections:
        sec["intro_html"] = " ".join(sec.pop("intro"))
        counts: dict[str, int] = {}

        def walk(items):
            for it in items:
                counts[it["status"]] = counts.get(it["status"], 0) + 1
                walk(it["children"])
        walk(sec["items"])
        sec["counts"] = counts
    return [s for s in sections if s["items"] or s["intro_html"] or s["title"]]


def read_tasks_and_drafts(kb_root: Path) -> dict:
    tasks_path = kb_root / "core" / "tasks.md"
    tasks_raw = tasks_path.read_text(encoding="utf-8") if tasks_path.is_file() else ""
    body = split_front_matter(tasks_raw)[1] if tasks_raw else ""
    tasks_html = _MD.render(body) if (_MD and body) else (f"<pre>{html_lib.escape(body)}</pre>" if body else "")

    drafts = []
    for folder in ("wiki/_drafts", "skills/_drafts"):
        base = kb_root / folder
        if not base.is_dir():
            continue
        for p in sorted(base.glob("*.md")):
            if p.name == "README.md":
                continue
            drafts.append({
                "path": p.relative_to(kb_root).as_posix(),
                "name": p.name,
                "size": p.stat().st_size,
            })
    try:
        board = parse_task_board(body) if body else []
    except Exception:  # the plain rendering above is the fallback
        board = []
    return {"tasks_markdown": tasks_raw, "tasks_html": tasks_html, "tasks_board": board, "drafts": drafts}


def _kb_python(kb_root: Path) -> str:
    if sys.platform == "win32":
        venv_py = kb_root / ".venv" / "Scripts" / "python.exe"
    else:
        venv_py = kb_root / ".venv" / "bin" / "python"
    return str(venv_py) if venv_py.exists() else sys.executable


def run_kb_health(kb_root: Path, quick: bool = True, skip_export: bool = False) -> dict:
    script = str(kb_root / "core" / "skills" / "integrity" / "kb_health.py")
    cmd = [_kb_python(kb_root), "-I", script, "--json"]
    if quick:
        cmd.append("--quick")
    if skip_export:
        cmd.append("--skip-export")
    r = subprocess.run(cmd, cwd=str(kb_root), capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {
            "status": "error",
            "counts": {"errors": 1, "warnings": 0, "info": 0},
            "metrics": {},
            "findings": [{"severity": "error", "category": "health", "path": "", "message": (r.stderr or r.stdout)[-500:]}],
        }


def run_kb_sync(kb_root: Path, subcmd: list[str]) -> dict:
    script = str(kb_root / "core" / "skills" / "wiki_tools" / "kb_sync.py")
    r = subprocess.run([_kb_python(kb_root), "-I", script, *subcmd], cwd=str(kb_root), capture_output=True, text=True)
    return {"ok": r.returncode == 0, "exit_code": r.returncode, "stdout": r.stdout.strip(), "stderr": r.stderr.strip()}


def get_git_status(kb_root: Path) -> dict:
    res = run_kb_sync(kb_root, ["status", "--json"])
    if res["ok"] and res["stdout"]:
        try:
            return json.loads(res["stdout"])
        except json.JSONDecodeError:
            pass
    return {"error": res["stderr"] or "Unable to read git status", "clean": True}


def get_identity(kb_root: Path) -> dict:
    """Read core/identity.md and report whether it still holds the blank OSS stub."""
    path = kb_root / "core" / "identity.md"
    if not path.is_file():
        return {"exists": False, "configured": False, "name": "", "alias": "", "raw": ""}
    raw = path.read_text(encoding="utf-8", errors="ignore")
    m_name = re.search(r"^\-\s+\*\*Name:\*\*\s*(.+)$", raw, re.M)
    name = m_name.group(1).strip() if m_name else ""
    m_alias = re.search(r"^\-\s+\*\*Public alias(?:es)?:\*\*\s*`?([^`\n—]+)`?", raw, re.M)
    alias = m_alias.group(1).strip() if m_alias else ""
    configured = bool(name) and "<your name>" not in name.lower()
    return {"exists": True, "configured": configured, "name": "" if not configured else name, "alias": alias, "raw": raw}


def save_identity(kb_root: Path, name: str, alias: str = "", title: str = "") -> dict:
    """Write a clean core/identity.md from first-run web setup."""
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Name is required.")
    clean_alias = (alias or "").strip()
    clean_title = (title or "").strip()
    lines = [
        "---",
        "sensitivity: attributed",
        "---",
        "",
        "# Identity",
        "",
        "How the maintainer of this knowledgebase is credited in `attributed` files. See [sources](conventions/sources.md#crediting-the-maintainer).",
        "",
        f"- **Name:** {clean_name}",
    ]
    if clean_alias:
        lines.append(f"- **Public alias:** `{clean_alias}`")
    lines.extend([
        "- **Title:** shown in parentheses after the name; one per domain.",
        "",
        "| Domain | Title | Credited as |",
        "|---|---|---|",
    ])
    credited = f"{clean_name} ({clean_title})" if clean_title else clean_name
    lines.append(f"| anything else | {clean_title or 'none'} | {credited} |")
    lines.append("")
    path = kb_root / "core" / "identity.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return get_identity(kb_root)


def save_app_workspace(kb_root: Path, workspace_path: str) -> str:
    """Update `app_workspace` in core/state.md so agents never block asking for it.

    Blank keeps the maintainer's existing choice, and means the KB root only when there is none."""
    val = (workspace_path or "").strip()
    state_path = kb_root / "core" / "state.md"
    if not val and state_path.is_file():
        m = re.search(r"^\|\s*app_workspace\s*\|\s*`?([^|`\n]*?)`?\s*\|", state_path.read_text(encoding="utf-8", errors="ignore"), re.M)
        if m and m.group(1) and not m.group(1).startswith("not set"):
            return m.group(1)
    val = val or str(kb_root)
    if not state_path.is_file():
        return val
    raw = state_path.read_text(encoding="utf-8", errors="ignore")
    row = f"| app_workspace | {val} |"
    if re.search(r"^\|\s*app_workspace\s*\|.*\|$", raw, re.M):
        updated = re.sub(r"^\|\s*app_workspace\s*\|.*\|$", row, raw, count=1, flags=re.M)
    else:
        updated = raw.rstrip() + "\n" + row + "\n"
    state_path.write_text(updated, encoding="utf-8")
    return val


def complete_initial_setup_task(kb_root: Path) -> bool:
    """Mark the bootstrap 'Run initial setup' task done in core/tasks.md after setup completes."""
    tasks_path = kb_root / "core" / "tasks.md"
    if not tasks_path.is_file():
        return False
    raw = tasks_path.read_text(encoding="utf-8", errors="ignore")
    updated = re.sub(
        r"^- \[ \] \*\*Run initial setup\*\*",
        "- [x] **Run initial setup**",
        raw,
        count=1,
        flags=re.M,
    )
    if updated != raw:
        tasks_path.write_text(updated, encoding="utf-8")
        return True
    return False
