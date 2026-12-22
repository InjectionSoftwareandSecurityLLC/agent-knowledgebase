#!/usr/bin/env python3
"""Scaffold a new top-level domain cleanly in one deterministic step.

Creates the domain router (`skills/<d>/SKILL.md`), wiki index (`wiki/<d>/README.md`),
registers the domain in `skills/README.md`, `wiki/README.md`, and root `README.md`,
generates a WCAG-AA-checked KB// site theme (`core/site/static/css/themes/<d>.css`
plus rows in `core/site/kbsite.py`), and re-runs `setup.sh` so every configured
harness immediately loads the new router.

Always run the scope grill (core/skills/add_domain/SKILL.md) with the maintainer
before running this script.

Usage:
  .venv/bin/python -I core/skills/add_domain/scaffold_domain.py \
    --name cooking \
    --summary "Cooking techniques, recipes, kitchen prep, and ingredient pairing." \
    [--display "Cooking"] [--accent "#ff9f43"] [--accent-2 "#ff6b6b"] \
    [--skip-setup] [--dry-run]

Exit codes:
  0  Scaffolded (or dry-run succeeded)
  1  Refused (domain already exists or anchor missing)
  2  Bad arguments
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
BG_DARKEST = "#121826"  # --surface-2 in base.css (strictest contrast surface)


def contrast(c1, c2):
    def lum(h):
        h = h.lstrip("#")
        rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.7220 * 0 + 0.0722 * lin[2]
    a, b = sorted((lum(c1), lum(c2)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def lighten(hex_color, factor):
    h = hex_color.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    r = min(255, int(r + (255 - r) * factor))
    g = min(255, int(g + (255 - g) * factor))
    b = min(255, int(b + (255 - b) * factor))
    return f"#{r:02x}{g:02x}{b:02x}"


def ensure_aa_color(hex_color, min_ratio=4.6):
    c = hex_color
    for step in range(1, 20):
        if contrast(c, BG_DARKEST) >= min_ratio:
            return c
        c = lighten(hex_color, step * 0.05)
    return "#e2ecff"


def hex_to_rgb_tuple(hex_color):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def escape_md_cell(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("|", r"\|")).strip()


def plan_table_row(path, new_row, check_token):
    text = open(path, encoding="utf-8").read()
    if check_token in text:
        return None, f"already present in {os.path.relpath(path, ROOT)}"
    lines = text.splitlines()
    # Insert after the last row that names an existing domain (other than projects, which
    # stays last), so the row lands in the domain table, not in a later table of the file.
    skills_dir = os.path.join(ROOT, "skills")
    domains = [d for d in os.listdir(skills_dir)
               if not d.startswith("_") and d != "projects" and os.path.isdir(os.path.join(skills_dir, d))]
    tokens = [t for d in domains for t in (f"| `{d}` |", f"]({d}/SKILL.md)", f"]({d}/README.md)")]
    last_table_idx = last_domain_idx = -1
    for i, ln in enumerate(lines):
        if ln.startswith("|") and ln.endswith("|"):
            last_table_idx = i
            if any(t in ln for t in tokens):
                last_domain_idx = i
    if last_table_idx < 0:
        raise RuntimeError(f"Could not find Markdown table in {path}")
    lines.insert((last_domain_idx if last_domain_idx >= 0 else last_table_idx) + 1, new_row)
    return "\n".join(lines) + "\n", f"updated {os.path.relpath(path, ROOT)}"


def _insert_into_py_dict(text: str, var_name: str, entry_line: str) -> str:
    """Insert `entry_line` right before the closing `}` of top-level `var_name = { ... }`."""
    pat = re.compile(rf"(^{var_name}\s*=\s*\{{.*?)(\n\}})", re.M | re.S)
    matches = list(pat.finditer(text))
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly 1 {var_name} dict block in core/site/kbsite.py")
    m = matches[0]
    body = m.group(1)
    if not body.rstrip().endswith(","):
        body = body.rstrip() + ","
    return text[:m.start()] + body + "\n" + entry_line + m.group(2) + text[m.end():]


def plan_kbsite(name, display):
    kbsite_path = os.path.join(ROOT, "core", "site", "kbsite.py")
    text = open(kbsite_path, encoding="utf-8").read()
    if re.search(rf'^\s*"{re.escape(name)}"\s*:', text, re.M):
        return None, "already registered in core/site/kbsite.py"

    glyph = '<polygon points="12 2 21 7 21 17 12 22 3 17 3 7"/><circle cx="12" cy="12" r="3"/>'
    text = _insert_into_py_dict(text, "THEMES", f'    {json.dumps(name)}: {json.dumps(name)},')
    text = _insert_into_py_dict(text, "DOMAIN_NAMES", f'    {json.dumps(name)}: {json.dumps(display)},')
    text = _insert_into_py_dict(text, "GLYPHS", f'    {json.dumps(name)}: {json.dumps(glyph)},')
    return text, "registered theme in core/site/kbsite.py"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Scaffold a new top-level KB domain.")
    ap.add_argument("--name", required=True, help="Single underscore_case domain name (e.g. cooking)")
    ap.add_argument("--summary", required=True, help="One-line description of what this domain covers")
    ap.add_argument("--display", default="", help="Display title (default: Title Case of --name)")
    ap.add_argument("--accent", default="#ffb020", help="Hex accent color for KB// site theme")
    ap.add_argument("--accent-2", default="#00e5ff", help="Secondary hex accent color")
    ap.add_argument("--skip-setup", action="store_true", help="Skip re-running setup.sh")
    ap.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files")
    args = ap.parse_args(argv)

    name = args.name.strip().lower()
    if not NAME_RE.match(name) or name in ("core", "_drafts", "projects"):
        print(f"error: invalid domain name '{name}' (use lowercase underscore_case, e.g. cooking).", file=sys.stderr)
        return 2
    if not HEX_RE.match(args.accent) or not HEX_RE.match(args.accent_2):
        print("error: --accent and --accent-2 must be 6-digit hex colors like #ffb020.", file=sys.stderr)
        return 2

    display = re.sub(r"[\r\n]+", " ", args.display.strip() or name.replace("_", " ").title()).strip()
    summary = re.sub(r"[\r\n]+", " ", args.summary.strip()).strip()
    if not summary:
        print("error: --summary must not be empty.", file=sys.stderr)
        return 2

    skill_dir = os.path.join(ROOT, "skills", name)
    wiki_dir = os.path.join(ROOT, "wiki", name)
    theme_css = os.path.join(ROOT, "core", "site", "static", "css", "themes", f"{name}.css")

    if os.path.exists(skill_dir) or os.path.exists(wiki_dir):
        print(f"error: domain '{name}' already exists.", file=sys.stderr)
        return 1

    # Validate and plan ALL edits before touching disk (atomic failure, no half-scaffolds).
    cell_summary = escape_md_cell(summary)
    cell_display = escape_md_cell(display)
    planned_writes = []
    actions = []

    for path, row, tok in (
        (os.path.join(ROOT, "skills", "README.md"), f"| [{name}]({name}/SKILL.md) | {cell_summary} |", f"[{name}]({name}/SKILL.md)"),
        (os.path.join(ROOT, "wiki", "README.md"), f"| [{cell_display}]({name}/README.md) | {cell_summary} |", f"({name}/README.md)"),
        (os.path.join(ROOT, "README.md"), f"| `{name}` | {cell_summary} |", f"| `{name}` |"),
    ):
        updated, msg = plan_table_row(path, row, tok)
        if updated is not None:
            planned_writes.append((path, updated))
        actions.append(msg)

    kbsite_updated, kbsite_msg = plan_kbsite(name, display)
    if kbsite_updated is not None:
        planned_writes.append((os.path.join(ROOT, "core", "site", "kbsite.py"), kbsite_updated))
    actions.append(kbsite_msg)

    accent_text = ensure_aa_color(args.accent, 4.8)
    link_color = ensure_aa_color(lighten(args.accent, 0.2), 5.0)
    r, g, b = hex_to_rgb_tuple(args.accent)
    border_hex = f"#{max(20, r // 6):02x}{max(24, g // 6):02x}{max(32, b // 6):02x}"

    router_desc = json.dumps(f"{display} skills, done the maintainer's way: {summary}")
    router_md = f"""---
name: {name}
description: {router_desc}
sensitivity: public
---

# {display}

Router for {display.lower()} skills. Follow **one** link that matches the task.

| Subdomain | Use when |
|---|---|

*(No subdomains yet — add the first subdomain when its first skill arrives.)*
"""

    wiki_md = f"""---
sensitivity: public
---

# {display}

{summary}

| Subdomain | Covers |
|---|---|

*(No subdomains yet — add the first subdomain when its first article arrives.)*
"""

    css_text = f"""/* {display}: custom domain theme generated by scaffold_domain.py */
[data-theme="{name}"] {{
  --accent: {args.accent};
  --accent-2: {args.accent_2};
  --accent-text: {accent_text};
  --link: {link_color};
  --border: {border_hex};
  --glow: 0 0 4px rgba({r}, {g}, {b}, .55), 0 0 18px rgba({r}, {g}, {b}, .22);
  --pattern:
    radial-gradient(circle at 16px 16px, rgba({r}, {g}, {b}, .07) 1.3px, transparent 2px) 0 0 / 32px 32px;
}}
"""

    theme_exists = os.path.exists(theme_css)
    if args.dry_run:
        actions = [
            f"[dry-run] create skills/{name}/SKILL.md",
            f"[dry-run] create wiki/{name}/README.md",
            (f"[dry-run] keep existing core/site/static/css/themes/{name}.css"
             if theme_exists else
             f"[dry-run] create core/site/static/css/themes/{name}.css (AA text={accent_text}, link={link_color})"),
        ] + actions
    else:
        os.makedirs(skill_dir, exist_ok=True)
        os.makedirs(wiki_dir, exist_ok=True)
        with open(os.path.join(skill_dir, "SKILL.md"), "w", encoding="utf-8") as fh:
            fh.write(router_md)
        with open(os.path.join(wiki_dir, "README.md"), "w", encoding="utf-8") as fh:
            fh.write(wiki_md)
        if not theme_exists:  # a hand-made theme (e.g. the harness's) wins
            with open(theme_css, "w", encoding="utf-8") as fh:
                fh.write(css_text)
        for path, content in planned_writes:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
        actions = [
            f"created skills/{name}/SKILL.md",
            f"created wiki/{name}/README.md",
            (f"kept existing core/site/static/css/themes/{name}.css" if theme_exists
             else f"created core/site/static/css/themes/{name}.css"),
        ] + actions

    if not args.skip_setup and not args.dry_run:
        setup_sh = os.path.join(ROOT, "core", "skills", "setup", "setup.sh")
        rs = subprocess.run(["bash", setup_sh], cwd=ROOT, capture_output=True, text=True)
        if rs.returncode != 0:
            print("warning: setup.sh reported issues:\n" + rs.stdout + rs.stderr, file=sys.stderr)
        else:
            actions.append("re-linked routers via core/skills/setup/setup.sh")
    elif args.dry_run and not args.skip_setup:
        actions.append("[dry-run] re-run core/skills/setup/setup.sh")

    for a in actions:
        print(f"  - {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
