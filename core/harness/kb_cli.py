#!/usr/bin/env python3
"""Codified explicit KB tool CLI (`kb-tool`) injected on PATH for all sub-harnesses.

Replaces ad-hoc `grep`/`find`/`cat` sweeps over `wiki/`, `skills/`, and `core/`
with fast, structured queries and durable workflows:
  kb-tool search <query> [--domain D] [--type wiki|skills|core|all] [--limit N] [--json]
  kb-tool read <path> [--section Heading] [--lines A-B] [--meta-only] [--json]
  kb-tool tasks [--status open|doing|waiting|done|all] [--json]
  kb-tool gate [--resume RUN_ID] [--request-id ID] [--fetch] [--full] [PATHS...] [--json]
  kb-tool journal list [--workflow W] [--limit N] [--json]
  kb-tool journal show <run_id> [--json]
  kb-tool journal resolve <run_id> <signal> <value> [--json]
  kb-tool forget WORDS... | --remove REF... [--yes]   (erase a conversation for good)
  kb-tool disk [status|review [--deep]|propose PATH... --why TEXT|pending] [--json]
  kb-tool test [REPO] [-j JOBS] [--alone GLOB] [--json] [FILE...]
  kb-tool linux-test [REPO] [--cmd CMD] [--setup CMD] [--docker] [--images TAGS] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

# Support running both as `python3 -I core/harness/kb_cli.py` and `from core.harness import kb_cli`
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from core.harness import scheduled_tasks  # noqa: E402
from core.harness.capabilities import verify_parity  # noqa: E402
from core.harness.chat_import import ALL_SOURCES, import_all_sessions  # noqa: E402
from core.harness.config import DEFAULT_CONFIG_DIR  # noqa: E402
from core.harness.gate_workflow import run_gate_workflow  # noqa: E402
from core.harness.journal import StepJournal  # noqa: E402
from core.harness.kb_api import SKIP_DIRS, parse_task_board, split_front_matter  # noqa: E402
from core.harness.review_queue import ReviewQueue  # noqa: E402
from core.harness.store import SessionStore  # noqa: E402
from core.harness.tool_filter import filter_stats  # noqa: E402
from core.skills.integrity.skill_lint import lint_kb_skills  # noqa: E402

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_SECTION_TOP_DIRS = {
    "wiki": ("wiki",),
    "skills": ("skills",),
    "core": ("core",),
    "all": ("wiki", "skills", "core", "grill_sessions"),
}


def resolve_kb_root(explicit: str | None = None) -> Path:
    cand = explicit or os.environ.get("KB_HARNESS_KB_ROOT") or str(_REPO_ROOT)
    return Path(cand).expanduser().resolve()


def _extract_headings(body: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    in_fence = False
    for idx, raw in enumerate(body.splitlines(), 1):
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(raw)
        if m:
            out.append({"line": idx, "level": len(m.group(1)), "title": m.group(2).strip()})
    return out


def _extract_section(body: str, section_query: str) -> tuple[str | None, str]:
    q = section_query.strip().lower()
    lines = body.splitlines()
    in_fence = False
    start_idx: int | None = None
    start_level = 0
    matched_title: str | None = None

    for i, raw in enumerate(lines):
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(raw)
        if not m:
            continue
        lvl = len(m.group(1))
        title = m.group(2).strip()
        if start_idx is None:
            if q == title.lower() or q in title.lower():
                start_idx = i
                start_level = lvl
                matched_title = title
        else:
            if lvl <= start_level:
                return matched_title, "\n".join(lines[start_idx:i]).strip()
    if start_idx is not None:
        return matched_title, "\n".join(lines[start_idx:]).strip()
    return None, ""


def cmd_search(
    kb_root: Path,
    query: str,
    *,
    domain: str = "",
    kind: str = "all",
    limit: int = 12,
) -> dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {"ok": True, "query": "", "count": 0, "hits": []}
    q_low = q.lower()
    terms = [t for t in re.split(r"\s+", q_low) if len(t) > 1 or len(q_low) == 1]
    if not terms:
        terms = [q_low]

    tops = _SECTION_TOP_DIRS.get(kind, _SECTION_TOP_DIRS["all"])
    dom_norm = (domain or "").strip().strip("/").lower()
    hits: list[dict[str, Any]] = []

    for top in tops:
        base = kb_root / top
        if not base.is_dir():
            continue
        for dp, dns, fns in os.walk(base):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and d != "static")
            for f in sorted(fns):
                if not f.endswith(".md"):
                    continue
                full = Path(dp) / f
                rel = full.relative_to(kb_root).as_posix()
                rel_low = rel.lower()
                if dom_norm and f"/{dom_norm}/" not in f"/{rel_low}/" and not rel_low.startswith(f"{top}/{dom_norm}"):
                    continue
                try:
                    raw = full.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                low = raw.lower()
                if not all(t in low or t in rel_low for t in terms):
                    continue

                meta, body = split_front_matter(raw)
                headings = _extract_headings(body)
                title = str(meta.get("title") or meta.get("name") or (headings[0]["title"] if headings else f))
                score = 0
                if q_low in rel_low:
                    score += 50
                if q_low in title.lower():
                    score += 40
                matched_headings = [h["title"] for h in headings if any(t in h["title"].lower() for t in terms)][:4]
                score += 15 * len(matched_headings)
                score += min(30, sum(low.count(t) for t in terms))
                if rel.startswith("wiki/") and not rel.startswith("wiki/_drafts/"):
                    score += 10
                elif rel.startswith("skills/") and f == "SKILL.md":
                    score += 8

                idx = low.find(q_low)
                if idx < 0:
                    idx = low.find(terms[0])
                snippet = ""
                if idx >= 0:
                    start = max(0, idx - 80)
                    end = min(len(raw), idx + 180)
                    snippet = re.sub(r"\s+", " ", raw[start:end]).strip()

                hits.append({
                    "path": rel,
                    "title": title,
                    "score": score,
                    "headings": matched_headings,
                    "snippet": snippet,
                })

    hits.sort(key=lambda h: (-h["score"], h["path"]))
    trimmed = hits[: max(1, min(limit, 50))]
    return {"ok": True, "query": q, "domain": dom_norm, "type": kind, "count": len(trimmed), "total": len(hits), "hits": trimmed}


def cmd_read(
    kb_root: Path,
    rel_path: str,
    *,
    section: str = "",
    lines_spec: str = "",
    meta_only: bool = False,
    max_chars: int = 12000,
) -> dict[str, Any]:
    clean = (rel_path or "").strip().lstrip("/")
    target = (kb_root / clean).resolve()
    root_real = kb_root.resolve()
    if os.path.commonpath([str(root_real), str(target)]) != str(root_real):
        return {"ok": False, "error": "Path escapes KB root."}
    if not target.is_file():
        return {"ok": False, "error": f"File not found: {clean}"}

    rel = target.relative_to(root_real).as_posix()
    raw = target.read_text(encoding="utf-8", errors="replace")
    meta, body = split_front_matter(raw)
    headings = _extract_headings(body)

    if meta_only:
        return {
            "ok": True,
            "path": rel,
            "meta": meta,
            "headings": headings,
            "line_count": len(raw.splitlines()),
        }

    if section:
        matched, content = _extract_section(body, section)
        if matched is None:
            return {
                "ok": False,
                "path": rel,
                "error": f"Section '{section}' not found.",
                "available_headings": [h["title"] for h in headings[:25]],
            }
        truncated = len(content) > max_chars
        return {
            "ok": True,
            "path": rel,
            "section": matched,
            "content": content[:max_chars],
            "truncated": truncated,
        }

    if lines_spec:
        m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", lines_spec)
        if not m:
            return {"ok": False, "error": f"Invalid --lines range '{lines_spec}' (expected START-END)."}
        a, b = max(1, int(m.group(1))), max(1, int(m.group(2)))
        if b < a:
            a, b = b, a
        all_lines = raw.splitlines()
        sliced = "\n".join(all_lines[a - 1 : b])
        return {
            "ok": True,
            "path": rel,
            "lines": f"{a}-{min(b, len(all_lines))}",
            "content": sliced[:max_chars],
            "truncated": len(sliced) > max_chars,
        }

    truncated = len(body) > max_chars
    return {
        "ok": True,
        "path": rel,
        "meta": meta,
        "headings": [h["title"] for h in headings[:30]],
        "content": body[:max_chars],
        "truncated": truncated,
    }


def _strip_tags(html_text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html_text or "")).strip()


def cmd_tasks(kb_root: Path, *, status: str = "all") -> dict[str, Any]:
    tasks_path = kb_root / "core" / "tasks.md"
    if not tasks_path.is_file():
        return {"ok": False, "error": "core/tasks.md not found."}
    raw = tasks_path.read_text(encoding="utf-8", errors="replace")
    _, body = split_front_matter(raw)
    board = parse_task_board(body)
    want = (status or "all").strip().lower()

    def _flatten(items: list[dict[str, Any]], depth: int = 0) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for it in items:
            st = it.get("status", "note")
            children = _flatten(it.get("children") or [], depth + 1)
            match = want == "all" or st == want
            if match or children:
                title = _strip_tags(it.get("title_html", ""))
                text = _strip_tags(it.get("html", ""))
                rec: dict[str, Any] = {"status": st, "depth": depth}
                if title:
                    rec["title"] = title
                if text:
                    rec["text"] = text[:280]
                if children:
                    rec["children"] = children
                out.append(rec)
        return out

    sections = []
    total = 0
    for sec in board:
        items = _flatten(sec.get("items") or [])
        if not items:
            continue
        total += len(items)
        sections.append({
            "section": sec.get("title", ""),
            "counts": sec.get("counts", {}),
            "items": items,
        })
    return {"ok": True, "status_filter": want, "section_count": len(sections), "item_count": total, "sections": sections}


def _print_human(cmd: str, res: dict[str, Any]) -> None:
    if not res.get("ok", True):
        print(f"ERROR: {res.get('error') or res.get('failed_step') or 'command failed'}", file=sys.stderr)
        if res.get("available_headings"):
            print("Available headings: " + ", ".join(res["available_headings"]), file=sys.stderr)
        if res.get("resume_cmd"):
            print(f"Resume with: {res['resume_cmd']}", file=sys.stderr)
        return

    if cmd == "search":
        print(f"KB search '{res['query']}' ({res['count']}/{res.get('total', res['count'])} hits):")
        for h in res.get("hits") or []:
            hd = f" | headings: {', '.join(h['headings'])}" if h.get("headings") else ""
            print(f"- {h['path']} — {h['title']}{hd}")
            if h.get("snippet"):
                print(f"  {h['snippet']}")
    elif cmd == "read":
        hdr = f"{res['path']}"
        if res.get("section"):
            hdr += f" § {res['section']}"
        elif res.get("lines"):
            hdr += f" (L{res['lines']})"
        print(hdr)
        if res.get("content") is not None:
            print(res["content"])
            if res.get("truncated"):
                print("\n[truncated — use --section or --lines for targeted reads]")
        else:
            print("Front matter:", json.dumps(res.get("meta") or {}))
            for h in res.get("headings") or []:
                print(f"  {'#' * h['level']} {h['title']} (L{h['line']})")
    elif cmd == "tasks":
        print(f"KB tasks (filter={res['status_filter']}, {res['item_count']} top items):")
        for sec in res.get("sections") or []:
            print(f"\n## {sec['section']}")
            for it in sec["items"]:
                prefix = f"[{it['status']}] "
                title = f"{it['title']}: " if it.get("title") else ""
                print(f"- {prefix}{title}{it.get('text', '')}")
    elif cmd == "gate":
        print(f"Gate run {res['run_id']} — {'PASS' if res['ok'] else 'FAIL'}")
        for st in res.get("steps") or []:
            tag = "REPLAY" if st.get("replayed") else ("SKIP" if st.get("skipped") else ("PASS" if st.get("ok") else "FAIL"))
            print(f"  [{tag}] {st['step']}: {st.get('summary', '')}")
        if res.get("resume_cmd"):
            print(f"Resume: {res['resume_cmd']}")
    elif cmd == "lint":
        print(f"Skill lint: checked {res.get('checked', 0)} skills — {res.get('errors', 0)} error(s), {res.get('warnings', 0)} warning(s)")
        for f in res.get("findings") or []:
            print(f"  [{f['severity'].upper()}] {f['path']}: {f['message']}")
    elif cmd == "review":
        if "items" in res:
            items = res["items"]
            print(f"Review queue ({len(items)} item(s)):")
            for it in items:
                print(f"- [{it['status']}] {it['id']} ({it['kind']}): {it['title']}")
                if it.get("summary"):
                    print(f"  {it['summary'][:180]}")
        elif "item" in res:
            it = res["item"]
            extra = f" -> applied to {it['applied_to']}" if it.get("applied_to") else ""
            print(f"[{it['status']}] {it['id']} ({it['kind']}): {it['title']}{extra}")
        else:
            print(json.dumps(res, indent=2))
    elif cmd == "parity":
        print(f"Capability parity: {'PASS' if res['ok'] else 'GAPS FOUND'} ({len(res['adapters'])} adapters)")
        hdr = f"{'capability':<17} " + " ".join(f"{a:<14}" for a in res["adapters"])
        print(hdr)
        print("-" * len(hdr))
        for cap in res["capabilities"]:
            vals = [str((res["matrix"].get(a) or {}).get(cap, "missing"))[:14] for a in res["adapters"]]
            print(f"{cap:<17} " + " ".join(f"{v:<14}" for v in vals))
        for m in res.get("missing_assets") or []:
            print(f"MISSING ASSET: {m}")
        for g in res.get("gaps") or []:
            print(f"GAP: {g}")
    elif cmd == "run-pi":
        print(res.get("output") or "")
    elif cmd == "recall":
        if "hits" in res:
            print(f"Recall '{res.get('query', '')}' ({res.get('count', 0)} hit(s)):")
            for h in res.get("hits") or []:
                print(f"- [{h['source']}] {h['session_title']} ({h['created_at'][:10]}, {h['role']}, msg#{h['message_id']}):")
                print(f"  {h['snippet']}")
        elif "totals" in res:
            t = res["totals"]
            tag = " (DRY RUN)" if res.get("dry_run") else ""
            print(f"Recall import{tag}: {t['sessions_found']} sessions, {t['messages']} messages "
                  f"(inserted={t['inserted']}, updated={t['updated']}, unchanged={t['unchanged']})")
            for s, st in (res.get("by_source") or {}).items():
                print(f"  {s:<10} sessions={st['sessions_found']:<4} messages={st['messages']:<6} "
                      f"(+{st['inserted']} ~{st['updated']} ={st['unchanged']})")
        elif "by_source" in res:
            print(f"Recall index: {res.get('total_sessions', 0)} sessions, "
                  f"{res.get('total_messages', 0)} messages, {res.get('fts_indexed', 0)} FTS rows")
            for s, st in (res.get("by_source") or {}).items():
                print(f"  {s:<10} sessions={st['sessions']:<4} messages={st['messages']}")
        elif "indexed" in res:
            print(f"Rebuilt FTS5 index: {res['indexed']} messages indexed.")
        else:
            print(json.dumps(res, indent=2))
    elif cmd == "forget":
        rows = res.get("found", res.get("conversations")) or []
        if "found" in res:
            print(f"{len(rows)} conversation(s) mention it. Nothing was removed." if rows else "No conversation mentions it.")
        else:
            print("Erased for good:" if res["removed"] else "Would be erased for good (add --yes to do it):")
        for r in rows:
            print(f"- {r['ref']}  [{r['source']}] {r['title']}: {r['messages']} messages, {str(r.get('from', ''))[:16]} to {str(r.get('to', ''))[:16]}")
            print(f"  starts: {r.get('starts', '')}")
            if r.get("subagents"):
                print(f"  with the chats of {r['subagents']} subagent(s)")
            if r.get("match"):
                print(f"  match:  {' '.join(r['match'].split())}")
        if res.get("removed"):
            if not res["scrubbed"]:
                print("The database was busy, so traces of the text may remain in its file: run the same kind of removal again later.")
            for k in res["kept"]:
                print(f"Not touched: {k}")
            print("Not touched: backups, such as Time Machine, and other chats that quoted it (their work logs too).")
    elif cmd == "filter-stats":
        print(f"Tool filter: {res.get('events', 0)} filtered runs, "
              f"saved {res.get('saved_chars', 0)}/{res.get('orig_chars', 0)} chars ({res.get('saved_pct', 0.0)}%)")
        for k, v in (res.get("by_kind") or {}).items():
            print(f"  {k:<14} events={v['events']:<4} saved={v['saved_chars']}/{v['orig_chars']} chars")
    elif cmd == "combos":
        if "check" in res:
            for key, what in (("unranked", "Not scored (add to quota.FAMILIES)"), ("missing", "In a chain, but no agent offers it"),
                              ("unpriced", "No price in pricing.json")):
                print(f"{what}: " + (", ".join(res.get(key) or []) or "none"))
        elif "trace" in res:
            picked = res.get("picked")
            pstr = f"{picked['adapter']}/{picked['model']} ({picked.get('status')})" if picked else "NONE"
            print(f"Combo '{res.get('combo')}' -> {pstr} [source={res.get('source')}]")
            for step in res.get("trace") or []:
                mark = "✓" if step["status"] == "picked" else "·"
                print(f"  {mark} {step['entry']:<32} -> {step['reason']}")
        elif "combos" in res:
            overrides = set(res.get("overrides") or [])
            for name, items in (res.get("combos") or {}).items():
                tag = " (custom)" if name in overrides else ""
                print(f"{name}{tag}: " + " -> ".join(items))
        elif "entries" in res:
            print(f"{res.get('name')}: " + " -> ".join(res.get("entries") or []))
        else:
            print(json.dumps(res, indent=2))
    elif cmd == "cost":
        wins = res.get("windows") or {}
        print(f"Cost-at-list-price ({res.get('currency', 'USD')}, pricing {res.get('pricing_updated', '')}):")
        for wk in ("today", "7d", "30d", "all"):
            w = wins.get(wk) or {}
            est = "~" if w.get("estimated") else ""
            print(f"  {wk:<6} list={est}${w.get('list_usd', 0):.4f}  metered=${w.get('metered_usd', 0):.4f}  "
                  f"turns={w.get('turns', 0)}  tokens={w.get('tokens', 0):,}")
        by = res.get("_by") or "model"
        rows = res.get(f"by_{by}") or []
        if rows:
            print(f"\nTop by {by} (last {res.get('days', 30)}d):")
            for r in rows[:15]:
                lbl = r.get("key") or r.get("adapter") or r.get("title") or r.get("day") or ""
                est = "~" if r.get("estimated") else ""
                print(f"  {str(lbl)[:38]:<38} list={est}${r.get('list_usd', 0):.4f}  "
                      f"turns={r.get('turns', 0):<4} tokens={r.get('tokens', 0):,}")
    elif cmd == "agents":
        if "chats" in res:
            if not any(c["agents"] for c in res["chats"]):
                print("No agents in recent chats.")
            for c in res["chats"]:
                print(f"{c['title']}  [chat {c['session']}]{'  running' if c['running'] else ''}")
                for a in c["agents"]:
                    print(f"{'  ' * a['depth']}{a['state']:<9} {a['label']}  ({a['model'] or a['type']}) {a['id']}")
        elif "entries" in res:
            print(f"{res['agent']}: {res['state']}")
            for e in res["entries"]:
                who = e.get("by") or {"you": "USER", "lead": "BRIEF", "agent": "AGENT", "tool": "tool"}.get(e["who"], e["who"])
                print(f"[{who}{', not read yet' if e.get('waiting') else ''}] {e.get('text') or e.get('label') or ''}")
        else:
            print(f"{res['agent']}: {res.get('detail') or 'done'}")
    elif cmd == "schedule":
        print(scheduled_tasks.describe(res))
    elif cmd == "delegate":
        if res.get("dry_run"):
            print(f"Delegate dry-run: {res.get('adapter')}/{res.get('model')} [combo={res.get('combo')}, source={res.get('source')}]")
            for step in res.get("trace") or []:
                mark = "✓" if step["status"] == "picked" else "·"
                print(f"  {mark} {step['entry']:<32} -> {step['reason']}")
        elif res.get("ok"):
            print(res.get("output") or "")
        else:
            print(f"Delegate failed: {res.get('error') or 'unknown error'}")
    else:
        print(json.dumps(res, indent=2))


def _cmd_sso(args: argparse.Namespace) -> dict[str, Any]:
    from core.harness.config import HarnessConfig
    try:
        from core.harness.oidc_provider import OidcStore, connect_app
    except ModuleNotFoundError:
        return {"ok": False, "error": "Its packages aren't installed yet: .venv/bin/python -m pip install -r core/harness/requirements.txt"}

    kb_root = resolve_kb_root(args.kb_root)
    store = OidcStore(DEFAULT_CONFIG_DIR)
    if args.scmd == "connect":
        address = args.address or f"http://127.0.0.1:{HarnessConfig(kb_root=kb_root).data['port']}"
        try:
            return connect_app(store, args.client_id, args.name, args.return_to, address)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
    if args.scmd == "disconnect":
        done = store.disconnect(args.client_id)
        return {"ok": done, **({"disconnected": args.client_id} if done else {"error": f"No connected app {args.client_id!r}."})}
    clients = (store.load() or {}).get("clients", {})
    return {"ok": True, "apps": [{"id": cid, "name": c["name"], "comes_back_to": c["redirect_uris"]} for cid, c in clients.items()]}


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", dest="as_json", action="store_true", default=argparse.SUPPRESS, help="Emit JSON output.")

    parser = argparse.ArgumentParser(prog="kb-tool", description="Explicit codified KB query and workflow CLI.")
    parser.add_argument("--kb-root", default=None, help="Override KB root path.")
    parser.add_argument("--json", dest="as_json", action="store_true", default=False, help="Emit JSON output.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_search = sub.add_parser("search", parents=[common], help="Structured search across KB markdown.")
    p_search.add_argument("query", nargs="+", help="Search terms.")
    p_search.add_argument("--domain", default="", help="Filter by domain folder.")
    p_search.add_argument("--type", dest="kind", choices=("all", "wiki", "skills", "core"), default="all")
    p_search.add_argument("--limit", type=int, default=12)

    p_read = sub.add_parser("read", parents=[common], help="Targeted read of a KB file (section, lines, or outline).")
    p_read.add_argument("path", help="Path relative to KB root.")
    p_read.add_argument("--section", default="", help="Read only this heading section.")
    p_read.add_argument("--lines", default="", help="Line range START-END.")
    p_read.add_argument("--meta-only", action="store_true", help="Return front matter and heading outline only.")

    p_tasks = sub.add_parser("tasks", parents=[common], help="Structured query over core/tasks.md.")
    p_tasks.add_argument("--status", choices=("all", "open", "doing", "waiting", "done"), default="all")

    p_gate = sub.add_parser("gate", parents=[common], help="Run or resume the durable 4-stage KB gate workflow.")
    p_gate.add_argument("paths", nargs="*", help="Optional target paths for code_check/merge_gate/cite_review.")
    p_gate.add_argument("--resume", default="", help="Resume an existing journal run_id.")
    p_gate.add_argument("--request-id", default="", help="Idempotent request ID.")
    p_gate.add_argument("--fetch", action="store_true", help="Pass --fetch to cite_review.")
    p_gate.add_argument("--full", action="store_true", help="Run full kb_health instead of --quick.")

    p_j = sub.add_parser("journal", parents=[common], help="Inspect or resolve durable step-journal runs.")
    jsub = p_j.add_subparsers(dest="jcmd", required=True)
    p_jl = jsub.add_parser("list", parents=[common], help="List recent durable runs.")
    p_jl.add_argument("--workflow", default=None)
    p_jl.add_argument("--limit", type=int, default=20)
    p_js = jsub.add_parser("show", parents=[common], help="Show full state of a run.")
    p_js.add_argument("run_id")
    p_jst = jsub.add_parser("start", parents=[common], help="Start (or idempotently resume) a durable workflow run.")
    p_jst.add_argument("workflow")
    p_jst.add_argument("--request-id", default="")
    p_jcp = jsub.add_parser("checkpoint", parents=[common], help="Record a completed durable step checkpoint.")
    p_jcp.add_argument("run_id")
    p_jcp.add_argument("step")
    p_jcp.add_argument("--output", default="")
    p_jpk = jsub.add_parser("park", parents=[common], help="Park a run on a maintainer signal.")
    p_jpk.add_argument("run_id")
    p_jpk.add_argument("signal")
    p_jpk.add_argument("prompt")
    p_jr = jsub.add_parser("resolve", parents=[common], help="Resolve a parked signal on a run.")
    p_jr.add_argument("run_id")
    p_jr.add_argument("signal")
    p_jr.add_argument("value")
    p_jfn = jsub.add_parser("finish", parents=[common], help="Mark a durable run completed or failed.")
    p_jfn.add_argument("run_id")
    p_jfn.add_argument("--status", choices=("completed", "failed"), default="completed")

    sub.add_parser("parity", parents=[common], help="Verify KB capability parity across all harness adapters.")

    p_rpi = sub.add_parser("run-pi", parents=[common], help="Run a bounded KB workflow prompt via Pi with native KB tools.")
    p_rpi.add_argument("prompt", nargs="+", help="Prompt to run via Pi.")
    p_rpi.add_argument("--model", default="", help="Optional Pi provider/model override.")
    p_rpi.add_argument("--mode", choices=("plan", "edit"), default="plan")
    p_rpi.add_argument("--timeout", type=int, default=180)

    p_lint = sub.add_parser("lint", parents=[common], help="Lint SKILL.md files for size caps and log-shaped content.")
    p_lint.add_argument("paths", nargs="*", help="Optional skill files/folders.")
    p_lint.add_argument("--strict", action="store_true", help="Treat grandfathered oversized core skills as errors.")

    p_rev = sub.add_parser("review", parents=[common], help="Manage the staged Efficiency/skill review queue.")
    rsub = p_rev.add_subparsers(dest="rcmd", required=True)
    p_rl = rsub.add_parser("list", parents=[common], help="List staged review proposals.")
    p_rl.add_argument("--status", choices=("pending", "approved", "rejected", "all"), default="pending")
    p_rl.add_argument("--limit", type=int, default=50)
    p_rp = rsub.add_parser("propose", parents=[common], help="Stage a new proposal for maintainer approval.")
    p_rp.add_argument("--kind", choices=("efficiency", "skill_patch", "memory", "rule"), default="efficiency")
    p_rp.add_argument("--title", required=True)
    p_rp.add_argument("--summary", required=True)
    p_rp.add_argument("--evidence", default="")
    p_rp.add_argument("--target", default="")
    p_rp.add_argument("--session-id", default="")
    p_ra = rsub.add_parser("approve", parents=[common], help="Approve a staged proposal.")
    p_ra.add_argument("item_id")
    p_ra.add_argument("--apply-ledger", action="store_true", help="Append approved efficiency candidate to core/efficiency_ledger.md.")
    p_ra.add_argument("--note", default="")
    p_rx = rsub.add_parser("reject", parents=[common], help="Reject a staged proposal.")
    p_rx.add_argument("item_id")
    p_rx.add_argument("--note", default="")

    p_rec = sub.add_parser("recall", parents=[common], help="Search, reindex, inspect, import, unarchive, or purge past chats (FTS5).")
    p_rec.add_argument("terms", nargs="+", help="Search query, or subcommand: reindex | stats | import | unarchive <sid> | purge <sid>")
    p_rec.add_argument("--db", default="", help="Override harness.db path.")
    p_rec.add_argument("--source", default="", help="Filter by source (harness, claude, opencode, agy, agy-cli, gemini, pi, or all).")
    p_rec.add_argument("--limit", type=int, default=15)
    p_rec.add_argument("--no-imported", action="store_true", help="Search native harness chats only.")
    p_rec.add_argument("--dry-run", action="store_true", help="For `import`: scan without writing to harness.db.")
    p_rec.add_argument("--no-subagents", action="store_true", help="For `import`: exclude Claude subagent logs.")

    p_forget = sub.add_parser("forget", parents=[common], help="Find a past conversation and erase it from harness.db for good. Agents: only what the user asked to erase, after showing them the list.")
    p_forget.add_argument("terms", nargs="*", help="Words from the conversation: lists the ones that match, removes nothing.")
    p_forget.add_argument("--remove", nargs="+", metavar="REF", default=[], help="Conversations to erase, as listed. Without --yes it only shows them.")
    p_forget.add_argument("--yes", action="store_true", help="Really erase them. This can't be undone.")
    p_forget.add_argument("--source", default="", help="Only this source (voice, harness, claude, ...).")
    p_forget.add_argument("--limit", type=int, default=10)

    sub.add_parser("filter-stats", parents=[common], help="Show tool-output filtering before/after savings.")

    p_col = sub.add_parser("colab", parents=[common], help="Manage Google Colab GPU runtimes and configured models (zero-token).")
    csub = p_col.add_subparsers(dest="ccmd", required=True)
    p_cst = csub.add_parser("status", parents=[common], help="Show Google auth/Colab access and live status of all configured models.")
    p_cst.add_argument("--refresh", action="store_true", help="Force a fresh Google/Colab access check.")
    csub.add_parser("profiles", parents=[common], help="List all configured Colab model profiles and their live status.")
    p_cs = csub.add_parser("start", parents=[common], help="Start a configured Colab model profile.")
    p_cs.add_argument("--profile", default="free", help="Profile id, model alias, or GPU name (default: free).")
    p_cs.add_argument("--minutes", type=int, default=0, help="Optional auto-stop watchdog duration in minutes (1–720).")
    p_cx = csub.add_parser("stop", parents=[common], help="Stop a running Colab model profile.")
    p_cx.add_argument("--profile", default="", help="Optional profile id/name.")
    p_ce = csub.add_parser("extend", parents=[common], help="Reset auto-stop watchdog timer.")
    p_ce.add_argument("--profile", default="", help="Optional profile id/name.")
    p_ce.add_argument("--minutes", type=int, default=60, help="Minutes from now (1–720, default 60).")
    p_cr = csub.add_parser("restart", parents=[common], help="Restart llama-server in-place on the running Colab VM.")
    p_cr.add_argument("--profile", default="", help="Optional profile id/name.")
    p_ct = csub.add_parser("reset-tunnel", parents=[common], help="Reconnect the local SSH tunnel without touching the Colab VM.")
    p_ct.add_argument("--profile", default="", help="Optional profile id/name.")
    p_ca = csub.add_parser("add-profile", parents=[common], help="Add or update a Colab model profile (synced to Pi models.json).")
    p_ca.add_argument("--id", required=True, help="Short slug id (e.g. qwen32b).")
    p_ca.add_argument("--label", default="", help="Human display name.")
    p_ca.add_argument("--session", default="", help="Colab session name (default: colab-<id>).")
    p_ca.add_argument("--gpu", default="T4", help="Colab GPU type (T4, L4, A100, V100).")
    p_ca.add_argument("--high-mem", action="store_true", help="Request high-RAM Colab runtime.")
    p_ca.add_argument("--hf-repo", required=True, help="HuggingFace repo id.")
    p_ca.add_argument("--hf-file", required=True, help="GGUF filename inside the repo.")
    p_ca.add_argument("--model", required=True, help="Model alias served by llama-server.")
    p_ca.add_argument("--ctx", type=int, default=65536, help="Context window tokens (default 65536).")
    p_ca.add_argument("--parallel", type=int, default=2, help="Parallel server slots (default 2).")
    p_ca.add_argument("--minutes", type=int, default=60, help="Default auto-stop minutes (default 60).")
    p_ca.add_argument("--no-sync-pi", action="store_true", help="Do not sync into ~/.pi/agent/models.json.")
    p_cd = csub.add_parser("remove-profile", parents=[common], help="Remove a custom Colab model profile.")
    p_cd.add_argument("profile_id", help="Custom profile id to remove.")

    p_sso = sub.add_parser("sso", parents=[common], help="The harness as a sign-in service for the maintainer's own apps.")
    ssub = p_sso.add_subparsers(dest="scmd", required=True)
    p_so = ssub.add_parser("connect", parents=[common], help="Let people sign in to an app with the harness (OpenID Connect). Prints the app's secret once; again renews it.")
    p_so.add_argument("client_id", help="A short id for the app, such as my-app.")
    p_so.add_argument("--return-to", action="append", required=True, metavar="URL", help="The app's callback address (again for more).")
    p_so.add_argument("--name", default="", help="The app's name (default: its id).")
    p_so.add_argument("--address", default="", help="Where the app and the browser reach the harness, such as https://host.tailnet.ts.net (default: this machine).")
    ssub.add_parser("list", parents=[common], help="List the connected apps.")
    p_sd = ssub.add_parser("disconnect", parents=[common], help="Stop letting an app use the harness to sign in.")
    p_sd.add_argument("client_id")

    p_cmb = sub.add_parser("combos", parents=[common], help="Manage and test explicit routing combos.")
    cmb_sub = p_cmb.add_subparsers(dest="cmb_cmd", required=True)
    cmb_sub.add_parser("list", parents=[common], help="List all routing combos.")
    p_cmbs = cmb_sub.add_parser("show", parents=[common], help="Show one routing combo.")
    p_cmbs.add_argument("name", help="Combo name (knowledge, code, cheap, general, or custom).")
    p_cmbset = cmb_sub.add_parser("set", parents=[common], help="Set ordered adapter/model entries for a combo.")
    p_cmbset.add_argument("name", help="Combo name.")
    p_cmbset.add_argument("entries", nargs="+", help="Ordered adapter/model entries (e.g. claude/sonnet agy/gemini-4-neon-medium).")
    p_cmbr = cmb_sub.add_parser("reset", parents=[common], help="Reset a combo back to built-in default (or delete custom).")
    p_cmbr.add_argument("name", help="Combo name.")
    cmb_sub.add_parser("check", parents=[common], help="List models nobody has scored, chain entries no agent offers, and missing prices.")
    p_cmbt = cmb_sub.add_parser("test", parents=[common], help="Dry-run a combo against live quota and cooldown state.")
    p_cmbt.add_argument("name", nargs="?", default="general", help="Combo name (default: general).")
    p_cmbt.add_argument("--exclude", action="append", default=[], help="Exclude adapter or adapter/model (repeatable).")

    p_cost = sub.add_parser("cost", parents=[common], help="Show cost-at-list-price usage rollups.")
    p_cost.add_argument("--days", type=int, default=30, help="Lookback window in days (default: 30; 0 for all).")
    p_cost.add_argument("--by", choices=["model", "adapter", "session", "day"], default="model", help="Grouping table.")

    p_del = sub.add_parser("delegate", parents=[common], help="Launch a bounded subagent turn via the unified harness dispatcher.")
    p_del.add_argument("--prompt", required=True, help="Task prompt for the subagent.")
    p_del.add_argument("--combo", default="cheap", help="Routing combo to resolve (default: cheap).")
    p_del.add_argument("--adapter", default="", help="Optional explicit adapter override.")
    p_del.add_argument("--model", default="", help="Optional explicit model override.")
    p_del.add_argument("--mode", choices=["plan", "edit"], default="plan", help="Subagent mode (default: plan).")
    p_del.add_argument("--workspace", default=None, help="Workspace path (default: KB root).")
    p_del.add_argument("--timeout", type=int, default=300, help="Timeout in seconds (default: 300).")
    p_del.add_argument("--label", default="", help="Short name for the agent, shown to the user (default: the prompt's first line).")
    p_del.add_argument("--dry-run", action="store_true", help="Resolve combo/model without executing.")

    p_ag = sub.add_parser("agents", parents=[common], help="Every agent and subagent of the harness's chats: list, show, tell, stop.")
    p_ag.add_argument("op", nargs="?", choices=["list", "show", "tell", "stop"], default="list")
    p_ag.add_argument("agent", nargs="?", default="", help="Agent id, or part of its name.")
    p_ag.add_argument("text", nargs="?", default="", help="For `tell`: the message.")
    p_ag.add_argument("--chat", default="", help="Only this chat (its id).")
    p_ag.add_argument("--last", type=int, default=20, help="For `show`: how many entries (default: 20).")

    p_sch = sub.add_parser("schedule", parents=[common], help="Jobs the harness runs by itself at set times: list, add, pause, resume, remove, run.")
    scheduled_tasks.add_arguments(p_sch, common)

    sub.add_parser("disk", help="Disk watchdog: status, review, propose PATH... --why TEXT, pending (see disk_watchdog.py).")
    sub.add_parser("linux-test", help="Run a project's tests on x64 Arch Linux, and with --docker on a real Linux Docker daemon.")
    sub.add_parser("move", help="Move everything to another machine: list, pack, finish (see move.py).")
    sub.add_parser("test", help="Run a Python project's test files side by side, slowest first (see parallel_test.py).")
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["disk"]:  # its own command line
        from core.harness import disk_watchdog

        return disk_watchdog.main(raw[1:])
    if raw[:1] == ["test"]:
        from core.harness import parallel_test

        return parallel_test.main(raw[1:])
    if raw[:1] == ["move"]:
        from core.harness import move

        return move.main(raw[1:])
    if raw[:1] == ["linux-test"]:
        from core.harness import linux_test

        return linux_test.main(raw[1:])

    args = parser.parse_args(argv)
    kb_root = resolve_kb_root(args.kb_root)

    if args.cmd == "search":
        res = cmd_search(kb_root, " ".join(args.query), domain=args.domain, kind=args.kind, limit=args.limit)
    elif args.cmd == "read":
        res = cmd_read(kb_root, args.path, section=args.section, lines_spec=args.lines, meta_only=args.meta_only)
    elif args.cmd == "tasks":
        res = cmd_tasks(kb_root, status=args.status)
    elif args.cmd == "gate":
        res = run_gate_workflow(
            kb_root,
            paths=args.paths if args.paths else (None if args.resume else []),
            resume_id=args.resume or None,
            request_id=args.request_id,
            fetch_citations=args.fetch,
            full_health=args.full,
        )
    elif args.cmd == "journal":
        j = StepJournal()
        if args.jcmd == "list":
            res = {"ok": True, "runs": j.list_runs(limit=args.limit, workflow=args.workflow)}
        elif args.jcmd == "show":
            try:
                res = {"ok": True, "run": j.load_run(args.run_id)}
            except FileNotFoundError as exc:
                res = {"ok": False, "error": str(exc)}
        elif args.jcmd == "start":
            run = j.create_or_resume(args.workflow, request_id=args.request_id)
            res = {"ok": True, "run_id": run.run_id, "run": run.state}
        elif args.jcmd == "checkpoint":
            try:
                run = j.create_or_resume("workflow", run_id=args.run_id)
                out_val: Any = args.output
                if out_val:
                    try:
                        out_val = json.loads(out_val)
                    except ValueError:
                        pass
                replayed, recorded = run.step_do(args.step, lambda: out_val or {"ok": True}, replay="safe")
                res = {"ok": True, "run_id": run.run_id, "step": args.step, "replayed": replayed, "output": recorded}
            except FileNotFoundError as exc:
                res = {"ok": False, "error": str(exc)}
        elif args.jcmd == "park":
            try:
                j.load_run(args.run_id)
                j.append_event(args.run_id, {"event": "signal_parked", "signal": args.signal, "prompt": args.prompt})
                res = {"ok": True, "run": j.load_run(args.run_id)}
            except FileNotFoundError as exc:
                res = {"ok": False, "error": str(exc)}
        elif args.jcmd == "finish":
            try:
                run = j.create_or_resume("workflow", run_id=args.run_id)
                res = {"ok": True, "run": run.finish(status=args.status)}
            except FileNotFoundError as exc:
                res = {"ok": False, "error": str(exc)}
        else:
            try:
                res = {"ok": True, "run": j.resolve_signal(args.run_id, args.signal, args.value)}
            except FileNotFoundError as exc:
                res = {"ok": False, "error": str(exc)}
    elif args.cmd == "parity":
        res = verify_parity(kb_root)
    elif args.cmd == "run-pi":
        import shutil
        import subprocess
        from core.harness.adapters.base import PushGuardEnv, RunRequest
        pi_bin = shutil.which("pi")
        ext_path = kb_root / "core" / "harness" / "pi_package" / "extensions" / "kb-tools.mjs"
        if not pi_bin:
            res = {"ok": False, "error": "Pi (`pi`) binary not found on PATH."}
        elif not ext_path.is_file():
            res = {"ok": False, "error": f"KB Pi extension missing: {ext_path}"}
        else:
            cmd = [pi_bin, "-p", "--extension", str(ext_path)]
            if args.mode == "plan":
                cmd.extend(["--tools", "read,grep,find,ls"])
            if args.model:
                if "/" in args.model:
                    prov, mid = args.model.split("/", 1)
                    cmd.extend(["--provider", prov, "--model", mid])
                else:
                    cmd.extend(["--model", args.model])
            cmd.append(" ".join(args.prompt))
            req = RunRequest(session_id="kb-run-pi", prompt="", workspace_path=str(kb_root), kb_root=str(kb_root), mode=args.mode)
            with PushGuardEnv(allow_push=False, req=req) as env:
                try:
                    r = subprocess.run(cmd, cwd=str(kb_root), env=env, capture_output=True, text=True, timeout=args.timeout)
                    res = {
                        "ok": r.returncode == 0,
                        "exit_code": r.returncode,
                        "output": (r.stdout or "").strip(),
                        "stderr": (r.stderr or "").strip()[-1000:],
                    }
                except subprocess.TimeoutExpired:
                    res = {"ok": False, "error": f"Pi run timed out after {args.timeout}s"}
    elif args.cmd == "lint":
        res = lint_kb_skills(kb_root, paths=args.paths or None, strict=args.strict)
    elif args.cmd == "review":
        rq = ReviewQueue()
        if args.rcmd == "list":
            res = {"ok": True, "items": rq.list_items(status=args.status, limit=args.limit)}
        elif args.rcmd == "propose":
            item = rq.propose(
                kind=args.kind,
                title=args.title,
                summary=args.summary,
                evidence=args.evidence,
                target_path=args.target,
                session_id=args.session_id,
            )
            res = {"ok": True, "item": item}
        elif args.rcmd == "approve":
            try:
                out = rq.decide(args.item_id, status="approved", note=args.note, kb_root=kb_root, apply_ledger=args.apply_ledger)
                res = {"ok": True, **out}
            except KeyError as exc:
                res = {"ok": False, "error": str(exc)}
        else:
            try:
                out = rq.decide(args.item_id, status="rejected", note=args.note)
                res = {"ok": True, **out}
            except KeyError as exc:
                res = {"ok": False, "error": str(exc)}
    elif args.cmd == "recall":
        db_path = Path(args.db).expanduser() if args.db else (DEFAULT_CONFIG_DIR / "harness.db")
        st = SessionStore(db_path)
        first = (args.terms[0] or "").strip().lower()
        if first == "reindex" and len(args.terms) == 1:
            res = st.rebuild_fts()
        elif first == "stats" and len(args.terms) == 1:
            res = st.recall_stats()
        elif first == "import" and len(args.terms) == 1:
            srcs = [s.strip() for s in args.source.split(",") if s.strip()] if args.source else list(ALL_SOURCES)
            res = import_all_sessions(
                st,
                sources=srcs,
                include_subagents=not args.no_subagents,
                dry_run=args.dry_run,
            )
        elif first == "unarchive" and len(args.terms) == 2:
            sess = st.unarchive_session(args.terms[1])
            res = {"ok": bool(sess), "session": sess} if sess else {"ok": False, "error": f"Session not found: {args.terms[1]}"}
        elif first == "purge" and len(args.terms) == 2:
            ok = st.delete_session(args.terms[1], permanent=True)
            res = {"ok": ok, "purged": args.terms[1]} if ok else {"ok": False, "error": f"Session not found: {args.terms[1]}"}
        else:
            q = " ".join(args.terms)
            hits = st.search_messages(
                q,
                source=args.source,
                limit=args.limit,
                include_imported=not args.no_imported,
            )
            res = {"ok": True, "query": q, "count": len(hits), "hits": hits}
    elif args.cmd == "forget":
        from core.harness import forget

        st = SessionStore(Path(os.environ.get("KB_HARNESS_CONFIG_DIR") or DEFAULT_CONFIG_DIR) / "harness.db")
        if args.remove and not args.terms:
            res = forget.remove(st, args.remove, yes=args.yes)
        elif args.terms and not args.remove:
            res = {"ok": True, "found": forget.find(st, " ".join(args.terms), source=args.source, limit=args.limit)}
        else:
            res = {"ok": False, "error": "Give words to look for, or --remove REF."}
    elif args.cmd == "schedule":
        res = scheduled_tasks.command(args, SessionStore(Path(os.environ.get("KB_HARNESS_CONFIG_DIR") or DEFAULT_CONFIG_DIR) / "harness.db"))
    elif args.cmd == "filter-stats":
        res = filter_stats()
    elif args.cmd == "colab":
        import asyncio
        from fastapi import HTTPException
        from core.harness.colab_gpu import ColabGpuManager, ColabProfileUpsertRequest

        mgr = ColabGpuManager()
        try:
            if args.ccmd == "status":
                res = asyncio.run(mgr.status(refresh=bool(args.refresh)))
            elif args.ccmd == "profiles":
                st = asyncio.run(mgr.status(refresh=False))
                res = {"ok": True, "signed_in": st["signed_in"], "colab_access": st["colab_access"], "profiles": st["profiles"]}
            elif args.ccmd == "start":
                mins = int(args.minutes) if args.minutes else None
                res = asyncio.run(mgr.start(profile=args.profile, max_minutes=mins))
            elif args.ccmd == "stop":
                res = asyncio.run(mgr.stop(profile=args.profile or None))
            elif args.ccmd == "extend":
                res = asyncio.run(mgr.extend(minutes=int(args.minutes), profile=args.profile or None))
            elif args.ccmd == "restart":
                res = asyncio.run(mgr.restart(profile=args.profile or None))
            elif args.ccmd == "reset-tunnel":
                res = asyncio.run(mgr.reset_tunnel(profile=args.profile or None))
            elif args.ccmd == "add-profile":
                entry = mgr.upsert_profile(ColabProfileUpsertRequest(
                    id=args.id,
                    label=args.label,
                    session=args.session,
                    gpu=args.gpu,
                    high_mem=bool(args.high_mem),
                    hf_repo=args.hf_repo,
                    hf_file=args.hf_file,
                    model=args.model,
                    ctx_size=int(args.ctx),
                    parallel=int(args.parallel),
                    default_minutes=int(args.minutes),
                    sync_pi=not bool(args.no_sync_pi),
                ))
                res = {"ok": True, "profile": entry}
            elif args.ccmd == "remove-profile":
                removed = mgr.delete_profile(args.profile_id)
                res = {"ok": True, "deleted": removed}
            else:
                res = {"ok": False, "error": f"Unknown colab subcommand: {args.ccmd}"}
        except HTTPException as exc:
            res = {"ok": False, "status_code": exc.status_code, "error": exc.detail}
    elif args.cmd == "sso":
        res = _cmd_sso(args)
    elif args.cmd == "combos":
        from core.harness.adapters import AdapterRegistry
        from core.harness.combos import format_entry, get_combos, normalize_entries, resolve_combo, validate_combo_name
        from core.harness.config import HarnessConfig
        from core.harness.quota import QuotaManager, rank_every_option

        cfg = HarnessConfig(kb_root=kb_root)
        try:
            if args.cmb_cmd == "list":
                eff = get_combos(cfg.data)
                res = {
                    "ok": True,
                    "combos": {k: [format_entry(e) for e in v] for k, v in eff.items()},
                    "overrides": list((cfg.data.get("combos") or {}).keys()),
                }
            elif args.cmb_cmd == "show":
                cname = validate_combo_name(args.name)
                eff = get_combos(cfg.data)
                if cname not in eff:
                    res = {"ok": False, "error": f"Unknown combo: {cname}"}
                else:
                    res = {"ok": True, "name": cname, "entries": [format_entry(e) for e in eff[cname]]}
            elif args.cmb_cmd == "set":
                cname = validate_combo_name(args.name)
                entries = normalize_entries(args.entries)
                cfg.data.setdefault("combos", {})[cname] = entries
                cfg.save()
                res = {"ok": True, "name": cname, "entries": [format_entry(e) for e in entries]}
            elif args.cmb_cmd == "reset":
                cname = validate_combo_name(args.name)
                (cfg.data.get("combos") or {}).pop(cname, None)
                cfg.save()
                eff = get_combos(cfg.data)
                res = {"ok": True, "name": cname, "entries": [format_entry(e) for e in eff.get(cname, [])]}
            elif args.cmb_cmd == "check":
                from core.harness.model_audit import audit_models
                reg = AdapterRegistry()
                qm = QuotaManager(cfg.config_dir)
                qm.billing_prefs = dict((cfg.data.get("adapters") or {}).get("billing") or {})
                overrides = (cfg.data.get("adapters") or {}).get("binary_overrides") or {}
                detected = reg.detect_all(overrides)
                enabled = (cfg.data.get("adapters") or {}).get("enabled") or None
                audit = audit_models(detected, qm.snapshot_all(reg, detected, overrides, False), get_combos(cfg.data), enabled)
                res = {**audit, "ok": True, "check": "ok" if audit["ok"] else "attention"}
            elif args.cmb_cmd == "test":
                reg = AdapterRegistry()
                qm = QuotaManager(cfg.config_dir)
                acfg = cfg.data.get("adapters") or {}
                overrides = acfg.get("binary_overrides") or {}
                detected = reg.detect_all(overrides)
                enabled = acfg.get("enabled") or None
                quotas = qm.snapshot_all(reg, detected, overrides, False)
                options = rank_every_option(detected, quotas, enabled)
                ex: set[tuple[str, str]] = set()
                for item in args.exclude or []:
                    s = str(item or "").strip()
                    if "/" in s:
                        a, m = s.split("/", 1)
                        ex.add((a.strip().lower(), m.strip()))
                    elif s:
                        ex.add((s.lower(), "*"))
                resolved = resolve_combo(
                    args.name,
                    get_combos(cfg.data),
                    options,
                    exclude=ex,
                    cooled=lambda a, m: bool(qm.active_cooldown(a, m)),
                )
                picked = resolved.get("picked")
                res = {
                    "ok": True,
                    "combo": resolved["combo"],
                    "source": resolved["source"],
                    "picked": {
                        "adapter": picked["adapter"],
                        "model": picked["model"],
                        "status": picked.get("status"),
                    } if picked else None,
                    "trace": resolved["trace"],
                }
            else:
                res = {"ok": False, "error": f"Unknown combos subcommand: {args.cmb_cmd}"}
        except ValueError as exc:
            res = {"ok": False, "error": str(exc)}
    elif args.cmd == "cost":
        from core.harness.costs import summarize_costs

        res = summarize_costs(DEFAULT_CONFIG_DIR, days=args.days)
        res["ok"] = True
        res["_by"] = args.by
    elif args.cmd == "delegate":
        from core.harness.subagent import dispatch_subagent_sync

        res = dispatch_subagent_sync(
            prompt=args.prompt,
            workspace=args.workspace or kb_root,
            combo=args.combo,
            adapter_id=args.adapter,
            model_id=args.model,
            mode=args.mode,
            timeout=args.timeout,
            label=args.label,
            kb_root=kb_root,
            dry_run=bool(args.dry_run),
        )
    elif args.cmd == "agents":
        from core.harness.agent_chats import ask_harness

        # Run by an agent (rather than typed by a person), the message says who passed it on.
        by_agent = os.environ.get("KB_SESSION_ID") or os.environ.get("KB_HARNESS_SESSION_ID") or os.environ.get("CLAUDECODE")
        title = os.environ.get("KB_SESSION_TITLE") or "another chat"
        res = ask_harness(Path(os.environ.get("KB_HARNESS_CONFIG_DIR") or DEFAULT_CONFIG_DIR), {
            "op": args.op, "agent": args.agent, "text": args.text, "session": args.chat, "last": args.last,
            "relay": f'the assistant in the chat "{title}"' if by_agent else "",
        })
    else:
        res = {"ok": False, "error": f"Unknown command: {args.cmd}"}

    if getattr(args, "as_json", False):
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        _print_human(args.cmd, res)
    return 0 if res.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
