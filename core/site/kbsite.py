#!/usr/bin/env python3
"""Build the knowledgebase wiki site from its Markdown.

Usage:
  .venv/bin/python core/site/kbsite.py build [--source DIR] [--out DIR] [--check]
  .venv/bin/python core/site/kbsite.py serve [--out DIR] [--port 8000] [--bind ADDR]

build          Render every Markdown file under the source into a static site.
  --source DIR   What to build from. Default: this knowledgebase (everything,
                 private files included). Point it at a share.py export to build
                 a public site.
  --out DIR      Where to write the site. Default: <source>/_site.
  --check        Build in memory, compare with --out, change nothing. Exits 1 if
                 the site is out of date (or a theme fails the contrast check).
serve          Serve the built site. Reachable from other devices on the network
               by default (phone testing); --bind 127.0.0.1 keeps it on this machine.

Needs the packages in core/site/requirements.txt, in a .venv:
  python3 -m venv .venv && .venv/bin/pip install -r core/site/requirements.txt
See core/site/README.md for the design and how to extend it.
"""
import argparse
import copy
import hashlib
import html
import json
import os
import posixpath
import re
import shutil
import sys
from string import Template

try:
    import yaml
    from markdown_it import MarkdownIt
    from mdit_py_plugins.anchors import anchors_plugin
    from mdit_py_plugins.footnote import footnote_plugin
    from pygments import highlight as pyg_highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import get_lexer_by_name
    from pygments.util import ClassNotFound
except ImportError as e:  # pragma: no cover
    sys.exit(f"missing dependency ({e.name}). Set up the venv:\n"
             "  python3 -m venv .venv && .venv/bin/pip install -r core/site/requirements.txt")

SITE_DIR = os.path.dirname(os.path.abspath(__file__))
KB_ROOT = os.path.dirname(os.path.dirname(SITE_DIR))
STATIC = os.path.join(SITE_DIR, "static")
TEMPLATES = os.path.join(SITE_DIR, "templates")
MARKER = ".kb-site"  # marks a folder this script owns, so stale files can be removed safely

SKIP_DIRS = {".git", ".venv", "_site", "node_modules", "__pycache__"}
SKIP_PATHS = {"core/site/static", "core/site/templates", "core/harness/static"}
AUDIO_EXT = {".mp3", ".ogg", ".wav", ".m4a", ".flac", ".opus"}
WORKBENCH = {"core/state.md", "core/tasks.md"}

# Domain themes. Add one per new top-level domain (and per large subdomain, keyed
# "domain/sub"): a CSS file in static/css/themes/, a glyph below, and a row here.
THEMES = {
    "engineering": "engineering",
    "projects": "engineering",
    "offensive_security": "offensive_security",
    "creative": "creative",
    "esoteric": "esoteric",
    "core": "core",
    "defensive_security": "defensive_security",
}
DOMAIN_NAMES = {
    "engineering": "Engineering", "offensive_security": "Offensive Security", "creative": "Creative",
    "esoteric": "Esoteric", "projects": "Projects", "core": "System",
    "defensive_security": "Defensive Security",
}
GLYPHS = {  # 24x24 line icons, stroke = currentColor; parts split so each can animate on hover (base.css)
    "engineering": '<path class="g-l" d="M8 6l-6 6 6 6"/><path class="g-r" d="M16 6l6 6-6 6"/>'
                   '<path class="g-s" d="M14 4l-4 16"/>',
    "offensive_security": '<circle class="g-ring" cx="12" cy="12" r="8"/><circle class="g-dot" cx="12" cy="12" r="3"/>'
                '<path class="g-ticks" d="M12 1v5M12 18v5M1 12h5M18 12h5"/>',
    "creative": '<path d="M3 12h2M21 12h1"/><path class="g-bar" d="M7 8v8"/><path class="g-bar" d="M11 4v16"/>'
                '<path class="g-bar" d="M15 7v10"/><path class="g-bar" d="M19 10v4"/>',
    "esoteric": '<path class="g-up" d="M12 2l8.66 15H3.34z"/><path class="g-down" d="M12 22L3.34 7h17.32z"/>',
    "core": '<rect x="6" y="6" width="12" height="12" rx="1"/><rect class="g-die" x="9.5" y="9.5" width="5" height="5"/>'
            '<path class="g-pins" d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    "defensive_security": '<polygon class="g-shield" pathLength="100" points="12 2 21 7 21 17 12 22 3 17 3 7"/>'
                          '<circle class="g-dot" cx="12" cy="12" r="3"/><circle class="g-ping" cx="12" cy="12" r="3"/>',
}

BANNERS = {
    "skill": ("agent", "Agent resource",
              "Instructions an AI agent follows. To study the topic, read the linked articles."),
    "draft": ("draft", "Draft, not reviewed", "Findings and sources may not be checked yet."),
    "grill": ("private", "Grill session notes", "A private working record of decisions. Never cited in the wiki."),
    "workbench": ("private", "Working state", "The agent's private working state. Never exported."),
    "template": ("agent", "Template", "A blank form to copy. Its label is the one new files start with."),
}
LABEL_NOTES = {
    "private": "Private: never exported without a triple confirmation.",
    "personal": "Personal: exported only when the maintainer declares it.",
}


# ----------------------------------------------------------------- utilities

def slugify(s):
    s = re.sub(r"[^\w\s-]", "", s.lower(), flags=re.U).strip()
    return re.sub(r"[\s_-]+", "-", s) or "section"


def esc(s):
    return html.escape(str(s), quote=True)


def rel_url(from_url, to_url):
    """Relative link between two output paths (works under any base path)."""
    base = posixpath.dirname(from_url)
    return posixpath.relpath(to_url, base or ".")


def out_path_for(rel):
    """Source .md path -> output .html path."""
    d, f = posixpath.split(rel)
    if f == "README.md":
        if d == "":
            return "about.html"  # the root README; the home page is generated
        return posixpath.join(d, "index.html")
    return posixpath.join(d, f[:-3] + ".html")


def split_front_matter(text):
    m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1)) or {}
        if not isinstance(meta, dict):
            meta = {}
    except yaml.YAMLError:
        meta = {}
    return meta, text[m.end():]


def contrast(c1, c2):
    def lum(h):
        h = h.lstrip("#")
        if len(h) == 3:
            h = "".join(x * 2 for x in h)
        rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    a, b = sorted((lum(c1), lum(c2)), reverse=True)
    return (a + 0.05) / (b + 0.05)


# ----------------------------------------------------------------- pages

class Page:
    def __init__(self, rel, text):
        self.rel = rel
        self.meta, self.body = split_front_matter(text)
        self.url = out_path_for(rel)
        parts = rel.split("/")
        self.label = self.meta.get("sensitivity") or "unlabeled"
        # kind
        if "_drafts" in parts:
            self.kind = "draft"
        elif parts[0] == "wiki":
            self.kind = "index" if parts[-1] == "README.md" else "article"
        elif parts[0] == "skills":
            self.kind = "skill"
        elif parts[0] == "grill_sessions":
            self.kind = "grill" if parts[-1] != "README.md" else "core"
        elif rel in WORKBENCH:
            self.kind = "workbench"
        elif rel.startswith("core/templates/") and parts[-1] != "README.md":
            self.kind = "template"
        else:
            self.kind = "core"
        # domain (drafts carry it in front matter, e.g. creative/music)
        if self.kind == "draft":
            dom = str(self.meta.get("domain", "core")).split()[0]
            self.domain, _, self.sub = dom.partition("/")
        elif parts[0] in ("wiki", "skills") and len(parts) > 2:
            self.domain, self.sub = parts[1], (parts[2] if len(parts) > 3 else "")
        else:
            self.domain, self.sub = "core", ""
        if self.domain not in DOMAIN_NAMES:
            DOMAIN_NAMES.setdefault(self.domain, self.domain.replace("_", " ").title())
        h1 = re.search(r"^#\s+(.+)$", self.body, re.M)
        self.title = str(self.meta.get("title") or (h1.group(1).strip() if h1 else parts[-1][:-3]))
        if self.kind == "skill" and self.meta.get("name") and not h1:
            self.title = str(self.meta["name"])
        self.summary = str(self.meta.get("summary") or self.meta.get("description") or "").strip()
        self.family = str(self.meta["family"]) if self.meta.get("family") else ""
        self.html = ""
        self.toc = []
        self.text = ""
        self.has_mermaid = False

    @property
    def theme(self):
        return THEMES.get(f"{self.domain}/{self.sub}") or THEMES.get(self.domain) or "core"


# ----------------------------------------------------------------- markdown

def make_md(state):
    def highlight(code, lang, attrs):
        lang = (lang or "").strip().lower()
        if lang == "mermaid":
            state["mermaid"] = True
            return f'<pre class="mermaid">{esc(code)}</pre>'
        if not lang:
            return ""
        try:
            lexer = get_lexer_by_name(lang)
        except ClassNotFound:
            return ""
        return pyg_highlight(code, lexer, HtmlFormatter(nowrap=True))

    md = (MarkdownIt("commonmark", {"html": True, "highlight": highlight})
          .enable(["table", "strikethrough"])
          .use(footnote_plugin)
          .use(anchors_plugin, min_level=2, max_level=4, slug_func=slugify))

    def render_image(self, tokens, idx, options, env):
        tok = tokens[idx]
        src = tok.attrGet("src") or ""
        alt = self.renderInlineAsText(tok.children or [], options, env)
        title = tok.attrGet("title")
        cap = f"<figcaption>{esc(title)}</figcaption>" if title else ""
        ext = posixpath.splitext(src.split("?")[0])[1].lower()
        if ext in AUDIO_EXT:
            return (f'<figure class="audio"><div class="audio-viz"><canvas></canvas></div>'
                    f'<audio controls preload="metadata" src="{esc(src)}" aria-label="{esc(alt)}"></audio>'
                    f'{cap or f"<figcaption>{esc(alt)}</figcaption>"}</figure>')
        # Recreated figures and the originals they were made from are marked apart (maintainer, 2026-12-07).
        kind = next((k for k in ("Recreation", "Original", "Redrawn") if (title or "").startswith(k)), "")
        extra = {"Recreation": " recreation", "Redrawn": " recreation", "Original": " original"}.get(kind, "")
        return (f'<figure class="image{extra}"><img src="{esc(src)}" alt="{esc(alt)}" loading="lazy">'
                f'{cap}</figure>')

    def table_open(self, tokens, idx, options, env):
        return '<div class="table-wrap"><table class="sortable">\n'

    def table_close(self, tokens, idx, options, env):
        return "</table></div>\n"

    def footnote_caption(self, tokens, idx, options, env):
        return f"[{tokens[idx].meta['id'] + 1}]"  # repeated references show [1], not [1:1]

    md.add_render_rule("footnote_caption", footnote_caption)
    md.add_render_rule("image", render_image)
    md.add_render_rule("table_open", table_open)
    md.add_render_rule("table_close", table_close)
    return md


def rewrite_links(tokens, page, pages_by_rel, present):
    """Point .md links at .html pages; flag links to things not in this build."""
    def fix(href):
        if not href or re.match(r"^[a-z][a-z0-9+.-]*:", href) or href.startswith(("#", "/")):
            return href, True
        path, _, frag = href.partition("#")
        target = posixpath.normpath(posixpath.join(posixpath.dirname(page.rel), path))
        if path.endswith("/") or target in present["dirs"]:
            for idx in ("README.md", "SKILL.md"):
                cand = posixpath.join(target, idx)
                if cand in pages_by_rel:
                    return rel_url(page.url, pages_by_rel[cand].url) + (f"#{frag}" if frag else ""), True
            return href, False
        if target in pages_by_rel:
            return rel_url(page.url, pages_by_rel[target].url) + (f"#{frag}" if frag else ""), True
        if target in present["files"]:
            return rel_url(page.url, target), True
        return href, False

    for tok in tokens:
        for child in ([tok] + (tok.children or [])):
            if child.type == "link_open":
                new, ok = fix(child.attrGet("href"))
                child.attrSet("href", new)
                if not ok:
                    child.attrSet("class", "dead")
                    child.attrSet("title", "Not included in this build")
            elif child.type == "image":
                src = child.attrGet("src")
                if src and not re.match(r"^[a-z]+:", src):
                    target = posixpath.normpath(posixpath.join(posixpath.dirname(page.rel), src))
                    child.attrSet("src", rel_url(page.url, target))


def render_page(page, pages_by_rel, present):
    state = {"mermaid": False}
    md_local = make_md(state)
    env = {}
    tokens = md_local.parse(page.body, env)
    rewrite_links(tokens, page, pages_by_rel, present)
    toc = []
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open" and tok.tag in ("h2", "h3"):
            text = tokens[i + 1].content
            toc.append((tok.tag, tok.attrGet("id"), re.sub(r"[*_`]", "", text)))
    page.html = collapse_analysis(md_local.renderer.render(tokens, md_local.options, env))
    page.toc = toc
    page.has_mermaid = state["mermaid"]
    plain = re.sub(r"<[^>]+>", " ", page.html)
    page.text = re.sub(r"\s+", " ", html.unescape(plain))[:20000]


AI_TAG_RE = re.compile(r"<p>(Generated by AI\..*?)</p>", re.S)
VERIFIED_RE = re.compile(r"<p>((?:Modernization and analysis|Analysis) by .*?, verified \d{4}-\d{2}-\d{2}\.)</p>", re.S)


def collapse_analysis(body):
    """Fold a "Modern Analysis" section into a toggle, and style its closing tag line:
    "Generated by AI. ..." until the maintainer verifies it, then "Modernization and analysis by <credit>, verified <date>." (or "Analysis by …")."""
    m = re.search(r'<h2 id="modern-analysis"[^>]*>.*?</h2>', body, re.S)
    if not m:
        return body
    rest = body[m.end():]
    end = re.search(r'<h2[ >]|<hr class="footnotes-sep"|<section class="footnotes"', rest)
    inner, after = (rest[:end.start()], rest[end.start():]) if end else (rest, "")
    if VERIFIED_RE.search(inner):
        status = "verified"
        inner = VERIFIED_RE.sub(r'<p class="ai-tag verified">\1</p>', inner)
    else:
        status = "generated by AI, not yet verified"
        inner = AI_TAG_RE.sub(r'<p class="ai-tag">\1</p>', inner)
    return (body[:m.start()] + '<details class="analysis" id="modern-analysis"><summary>Modern Analysis'
            f'<span>{status}</span></summary>{inner}</details>' + after)


# ----------------------------------------------------------------- dependencies
# A page that builds on another lists it under `depends:` and has a step
# "**Perform:** [Title](path#steps)". Agents follow the link; the site also
# generates <page>.full.html with every dependency's ## Steps expanded in place.
# A page may also have "## Revised steps": the corrected practice, beside the
# steps as printed. The full page's revised view uses every page's revised
# steps where they exist; a Perform: link to "path#revised-steps" always does.

PERFORM_RE = re.compile(r"\*\*Perform:\*\*\s*\[[^\]]*\]\(([^)#\s]+)(?:#([^)\s]*))?\)")
STEPS, REVISED = "Steps", "Revised steps"


def section(page, name):
    """The Markdown of a page's `## <name>` section, or None."""
    m = re.search(r"^## " + re.escape(name) + r"[ \t]*$(.*?)(?=^## |\Z)", page.body, re.S | re.M)
    return m.group(1) if m else None


def steps_section(page):
    return section(page, STEPS)


def strip_code(text):
    """Examples in code blocks and `code spans` aren't real dependencies."""
    text = re.sub(r"^(```|~~~).*?^\1[ \t]*$", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", text)


def perform_links(page, md_text=None):
    """(target rel, section name) for each Perform: step."""
    text = strip_code(page.body if md_text is None else md_text)
    return [(posixpath.normpath(posixpath.join(posixpath.dirname(page.rel), m.group(1))),
             REVISED if m.group(2) == "revised-steps" else STEPS)
            for m in PERFORM_RE.finditer(text)]


def perform_targets(page, md_text=None):
    return [t for t, _ in perform_links(page, md_text)]


def full_url(page):
    return page.url[:-5] + ".full.html"


# ----------------------------------------------------------------- families
# A variant's header carries `family: <id>`. Its family page, rituals/families/<id>.md
# or practices/families/<id>.md (beside the tradition folders), holds a hand-written
# comparison and the line <!-- family-table -->, which the build replaces with a
# table of every page tagged with that id in this build. A page left out of an export
# (a private one, say) is simply not in the build, so its row disappears with it.

FAMILY_PAGE_RE = re.compile(r"^(.*?)/?(?:rituals|practices)/families/([^/]+)\.md$")
FAMILY_TABLE = "<!-- family-table -->"


def family_root(rel):
    """(root folder, tradition, kind) for a page under <root>/rituals/<tradition>/ or practices/, else None."""
    m = re.match(r"^(.*?)/?(rituals|practices)/([^/]+)/", rel)
    if not m or m.group(3) == "families":
        return None
    return m.group(1), m.group(3), m.group(2)


def family_purpose(rel):
    """The sub-kind folder a variant sits in (banishing/, invoking/, ...), as a label, or ""."""
    m = re.search(r"(?:rituals|practices)/[^/]+/[^/]+/([^/]+)/[^/]+\.md$", rel)
    return m.group(1).replace("_", " ").capitalize() if m and m.group(1) != "assets" else ""


def family_table(page, pages):
    m = FAMILY_PAGE_RE.match(page.rel)
    if not m or posixpath.basename(page.rel) == "README.md":
        return None
    root, fid = m.group(1), m.group(2)
    rows = []
    cell = lambda s: str(s).replace("|", "\\|")
    for p in pages:
        loc = family_root(p.rel)
        if p.family != fid or not loc or loc[0] != root:
            continue
        label, _, source = p.title.rpartition(": ")
        tradition = loc[1].replace("_", " ").title() + (" (practice)" if loc[2] == "practices" else "")
        link = posixpath.relpath(p.rel, posixpath.dirname(page.rel))
        rows.append((family_purpose(p.rel), loc[1], p.rel,
                     [f"[{cell(label or p.title)}]({link})", cell(tradition), cell(source or "")]))
    if not rows:
        return "*No variants in this build.*"
    # A Purpose column only where the versions differ in purpose; sorted by purpose, then tradition.
    show = len({r[0] for r in rows}) > 1
    rows.sort(key=lambda r: ((r[0] == "", r[0]) if show else (), r[1], r[2]))
    head = ["Variant"] + (["Purpose"] if show else []) + ["Tradition", "Source"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for purpose, _, _, (v, t, src) in rows:
        cols = [v] + ([purpose or "—"] if show else []) + [t, src]
        lines.append("| " + " | ".join(cols) + " |")
    return "\n".join(lines)


def inject_family_tables(pages):
    for p in pages:
        if FAMILY_TABLE in p.body:
            table = family_table(p, pages)
            if table is not None:
                p.body = re.sub(r"^[ \t]*" + re.escape(FAMILY_TABLE) + r"[ \t]*$",
                                lambda _: table, p.body, flags=re.M)


# ----------------------------------------------------------------- content checks
# Problems that slip past a reader: a footnote with no definition, and signs of
# a runaway extract (a page far larger than any article needs, or a table of
# contents' dot leaders copied in). See core/conventions/sources.md.

PAGE_SIZE_WARN = 40_000  # characters of Markdown


def lint_pages(pages):
    errors, warnings = [], []
    for p in pages:
        text = strip_code(p.body)
        used = set(re.findall(r"\[\^([^\]\s]+)\](?!:)", text))
        defined = set(re.findall(r"^\[\^([^\]\s]+)\]:", text, re.M))
        for ref in sorted(used - defined):
            errors.append(f"{p.rel}: footnote [^{ref}] is used but never defined")
        if len(p.body) > PAGE_SIZE_WARN:
            warnings.append(f"{p.rel}: {len(p.body):,} characters; check for a runaway extract")
        if len(re.findall(r"\.{8,}\s*\d+", text)) >= 3:
            warnings.append(f"{p.rel}: looks like it contains a table of contents (dot leaders)")
    return errors, warnings


def check_dependencies(pages, pages_by_rel):
    """Problems that must fail the build: cycles, missing ## Steps, undeclared dependencies."""
    problems = []
    for p in pages:
        links = perform_links(p)
        declared = {posixpath.normpath(posixpath.join(posixpath.dirname(p.rel), str(d)))
                    for d in (p.meta.get("depends") or [])}
        if (links or declared or section(p, REVISED) is not None) and steps_section(p) is None:
            problems.append(f"{p.rel}: has dependencies or revised steps but no '## Steps' section")
        for t, sec in links:
            if t not in declared:
                problems.append(f"{p.rel}: 'Perform:' links to {t}, which isn't listed under depends:")
            if t in pages_by_rel and section(pages_by_rel[t], sec) is None:
                problems.append(f"{p.rel}: dependency {t} has no '## {sec}' section")
    # cycles
    graph = {p.rel: [t for t in perform_targets(p) if t in pages_by_rel] for p in pages}
    seen, stack = set(), []

    def visit(n):
        if n in stack:
            problems.append("circular dependency: " + " -> ".join(stack[stack.index(n):] + [n]))
            return
        if n in seen:
            return
        seen.add(n)
        stack.append(n)
        for t in graph.get(n, []):
            visit(t)
        stack.pop()
    for n in graph:
        visit(n)
    return problems


def has_revisions(page, pages_by_rel, seen=None):
    """True if the page or anything it builds on has ## Revised steps."""
    seen = seen if seen is not None else set()
    if page.rel in seen:
        return False
    seen.add(page.rel)
    return section(page, REVISED) is not None or any(
        has_revisions(pages_by_rel[t], pages_by_rel, seen) for t in perform_targets(page) if t in pages_by_rel)


def expand_steps(page, url, pages_by_rel, present, depth=0, which=None, revised=False):
    """Render a page's steps as HTML for `url`, with each Perform: step's steps nested inside.

    revised=False: the steps as printed, all the way down (unless a link asks for #revised-steps).
    revised=True: each page's ## Revised steps where it has them, else its ## Steps.
    """
    if which is None:
        which = REVISED if revised and section(page, REVISED) is not None else STEPS
    md_text = section(page, which) or ""
    md_text = re.sub(r"^\[\^[^\]]+\]:.*(?:\n(?:[ \t]+.*)?)*", "", md_text, flags=re.M)  # footnotes stay
    md_text = re.sub(r"\[\^[^\]]+\]", "", md_text)                                         # on the article
    deps = []

    def mark(m):
        deps.append((posixpath.normpath(posixpath.join(posixpath.dirname(page.rel), m.group(1))),
                     REVISED if m.group(2) == "revised-steps" else STEPS))
        return m.group(0) + f" KBDEP{len(deps) - 1}KB"
    md_text = PERFORM_RE.sub(mark, md_text)

    class Shim:  # resolve links from the page's own path, but write them for the full page's URL
        pass
    shim = Shim()
    shim.rel, shim.url = page.rel, url
    md_local = make_md({"mermaid": False})
    env = {}
    tokens = md_local.parse(md_text, env)
    rewrite_links(tokens, shim, pages_by_rel, present)
    out = md_local.renderer.render(tokens, md_local.options, env)

    for i, (t, sec) in enumerate(deps):
        if t in pages_by_rel and depth < 20:
            d = pages_by_rel[t]
            dw = REVISED if sec == REVISED or (revised and section(d, REVISED) is not None) else STEPS
            label = "Revised steps" if dw == REVISED else "Steps"
            block = (f'<div class="dep"><div class="dep-head">{glyph(d.domain, "glyph sm")}{label} from '
                     f'<a href="{esc(rel_url(url, d.url))}">{esc(d.title)}</a></div>'
                     f'{expand_steps(d, url, pages_by_rel, present, depth + 1, dw, revised)}</div>')
        else:
            block = (f'<div class="dep missing"><div class="dep-head">{esc(posixpath.basename(t))}: '
                     'not included in this export</div></div>')
        out = out.replace(f"KBDEP{i}KB", block)
    return out


# ----------------------------------------------------------------- layout pieces

def glyph(domain, cls="glyph"):
    key = THEMES.get(domain, domain)
    key = key if key in GLYPHS else "core"
    return (f'<svg class="{cls}" data-glyph="{key}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{GLYPHS[key]}</svg>')


def nav_tree(pages, current, prefix, title, open_default):
    """A collapsible tree of every page under `prefix` (e.g. 'wiki/')."""
    items = sorted((p for p in pages if p.rel.startswith(prefix) and "_drafts" not in p.rel),
                   key=lambda p: p.rel)
    if not items:
        return ""
    tree = {}
    for p in items:
        parts = p.rel[len(prefix):].split("/")
        node = tree
        for d in parts[:-1]:
            node = node.setdefault(d, {})
        node.setdefault("__pages__", []).append(p)

    def render(node, path):
        out = []
        pages_here = node.get("__pages__", [])
        index = next((p for p in pages_here if p.rel.endswith(("README.md", "SKILL.md"))), None)
        for p in sorted(pages_here, key=lambda p: (p is not index, p.title.lower())):
            if p is index and path:
                continue
            cur = ' aria-current="page"' if p is current else ""
            name = "Overview" if (p is index and not path) else p.title
            out.append(f'<li><a href="{esc(rel_url(current.url, p.url))}"{cur}>{esc(name)}</a></li>')
        for d in sorted(k for k in node if k != "__pages__"):
            sub = node[d]
            sub_index = next((p for p in sub.get("__pages__", []) if p.rel.endswith(("README.md", "SKILL.md"))), None)
            label = DOMAIN_NAMES.get(d) if not path else (sub_index.title if sub_index else d.replace("_", " "))
            label = label or d
            leaf = sub_index and len(sub.get("__pages__", [])) == 1 and not any(k != "__pages__" for k in sub)
            if leaf and path:  # a folder holding one page (e.g. a skill) is just a link
                cur = ' aria-current="page"' if sub_index is current else ""
                out.append(f'<li><a href="{esc(rel_url(current.url, sub_index.url))}"{cur}>{esc(label)}</a></li>')
                continue
            is_open = current.rel.startswith(prefix + "/".join(path + [d]) + "/")
            cur_attr = ' aria-current="page"' if sub_index is current else ""
            head = (f'<a href="{esc(rel_url(current.url, sub_index.url))}"{cur_attr}>{esc(label)}</a>'
                    if sub_index else esc(label))
            dom = d if not path else None
            g = glyph(d, "glyph sm") if dom else ""
            out.append(f'<li><details{" open" if is_open else ""}><summary>{g}{head}</summary>'
                       f'<ul>{render(sub, path + [d])}</ul></details></li>')
        return "".join(out)

    is_open = open_default or current.rel.startswith(prefix)
    return (f'<details class="nav-section"{" open" if is_open else ""}><summary>{esc(title)}</summary>'
            f'<ul class="tree">{render(tree, [])}</ul></details>')


def workbench_links(pages, current):
    wb = [p for p in pages if p.kind in ("workbench", "grill", "draft")
          or p.rel in ("grill_sessions/README.md",)]
    if not wb:
        return ""
    order = {"workbench": 0, "draft": 1, "grill": 2, "core": 3}
    def row(p):
        cur = ' aria-current="page"' if p is current else ""
        return (f'<li><a href="{esc(rel_url(current.url, p.url))}"{cur}>'
                f'<span class="tag tag-{p.kind}">{p.kind}</span>{esc(p.title)}</a></li>')
    rows = "".join(row(p) for p in sorted(wb, key=lambda p: (order.get(p.kind, 9), p.title.lower())))
    is_open = current.kind in ("workbench", "grill", "draft")
    return (f'<details class="nav-section local"{" open" if is_open else ""}><summary>Workbench '
            f'<span class="tag tag-private">local</span></summary><ul class="tree">{rows}</ul></details>')


def link_list(page, paths, pages_by_rel, present):
    out = []
    for p in paths or []:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(page.rel), str(p)))
        if target in pages_by_rel:
            t = pages_by_rel[target]
            out.append(f'<li><a href="{esc(rel_url(page.url, t.url))}">{glyph(t.domain, "glyph sm")}'
                       f'{esc(t.title)}</a></li>')
        else:
            name = posixpath.basename(posixpath.dirname(target)) if target.endswith("SKILL.md") else posixpath.basename(target)
            out.append(f'<li><span class="dead" title="Not included in this build">{esc(name)}</span></li>')
    return "".join(out)


def related_panel(page, pages_by_rel, present):
    parts = []
    m = page.meta
    if page.kind in ("article", "draft") and m.get("skills"):
        parts.append('<h4>Agent resources</h4><p class="hint">Skills an agent follows for this topic.</p>'
                     f'<ul class="rel">{link_list(page, m.get("skills"), pages_by_rel, present)}</ul>')
    if page.kind == "skill" and m.get("wiki"):
        parts.append('<h4>Study</h4><p class="hint">Wiki articles behind this skill.</p>'
                     f'<ul class="rel">{link_list(page, m.get("wiki"), pages_by_rel, present)}</ul>')
    ext = m.get("external") or []
    if ext:
        rows = []
        for e in ext:
            if not isinstance(e, dict):
                continue
            path = e.get("path", "")
            lst = link_list(page, [path], pages_by_rel, present)
            by = f'<span class="by">by {esc(e.get("by", "?"))}</span>'
            rows.append(f'{lst[:-5]}{by}<span class="sum">{esc(e.get("summary", ""))}</span></li>')
        parts.append('<h4>Cross-domain</h4><ul class="rel ext">' + "".join(rows) + "</ul>")
    return "".join(parts)


def toc_panel(page):
    if len(page.toc) < 2:
        return ""
    rows = "".join(f'<li class="{tag}"><a href="#{esc(i)}">{esc(t)}</a></li>' for tag, i, t in page.toc)
    return f'<h4>On this page</h4><ul class="toc">{rows}</ul>'


def badges(page):
    out = [f'<span class="badge dom">{glyph(page.domain, "glyph sm")}{esc(DOMAIN_NAMES.get(page.domain, page.domain))}'
           f'{(" / " + esc(page.sub.replace("_", " "))) if page.sub else ""}</span>',
           f'<span class="badge label label-{esc(page.label)}">{esc(page.label)}</span>']
    kind_names = {"article": "article", "skill": "agent resource", "draft": "draft", "grill": "grill session",
                  "workbench": "working state", "index": "index", "core": "system", "template": "template"}
    out.append(f'<span class="badge kind">{kind_names.get(page.kind, page.kind)}</span>')
    if page.meta.get("last_verified"):
        out.append(f'<span class="badge date">verified {esc(page.meta["last_verified"])}</span>')
    return "".join(out)


def banners(page):
    out = []
    if page.kind in BANNERS:
        cls, head, text = BANNERS[page.kind]
        out.append(f'<div class="banner banner-{cls}"><strong>{esc(head)}.</strong> {esc(text)}</div>')
    if page.label in LABEL_NOTES and page.kind not in ("grill", "workbench", "template"):
        out.append(f'<div class="banner banner-private">{esc(LABEL_NOTES[page.label])}</div>')
    return "".join(out)


# ----------------------------------------------------------------- home page

def home_page(pages, pages_by_rel):
    class Home:  # a minimal stand-in so nav helpers can compute relative URLs
        rel, url, kind, domain, sub, label, title = "", "index.html", "home", "core", "", "public", "Home"
    home = Home()
    wiki_index = pages_by_rel.get("wiki/README.md")
    intro = ""
    if wiki_index:
        body = re.sub(r"^#\s+.+$", "", wiki_index.body, count=1, flags=re.M)
        para = next((b.strip() for b in body.split("\n\n") if b.strip() and not b.strip().startswith(("|", "#"))), "")
        intro = MarkdownIt().render(para)
    cards = []
    domains = sorted({p.rel.split("/")[1] for p in pages if p.rel.startswith("wiki/") and p.rel.count("/") >= 2
                      and "_drafts" not in p.rel})
    for d in domains:
        idx = pages_by_rel.get(f"wiki/{d}/README.md")
        n = sum(1 for p in pages if p.kind == "article" and p.domain == d)
        desc = ""
        if idx:
            body = re.sub(r"^#\s+.+$", "", idx.body, count=1, flags=re.M)
            desc = next((b.strip() for b in body.split("\n\n") if b.strip() and not b.strip().startswith(("|", "#"))), "")
            desc = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", desc)
        href = rel_url(home.url, idx.url) if idx else "#"
        cards.append(f'<a class="card" data-theme="{THEMES.get(d, "core")}" href="{esc(href)}">{glyph(d, "glyph lg")}'
                     f'<span class="card-title">{esc(DOMAIN_NAMES.get(d, d))}</span>'
                     f'<span class="card-desc">{esc(desc)}</span>'
                     f'<span class="card-count">{n} article{"s" if n != 1 else ""}</span></a>')
    extra = []
    if "skills/README.md" in pages_by_rel:
        n = sum(1 for p in pages if p.kind == "skill" and p.rel.endswith("SKILL.md"))
        extra.append(f'<a class="card small" data-theme="core" href="skills/index.html">{glyph("core", "glyph lg")}'
                     f'<span class="card-title">Agent resources</span><span class="card-desc">The skills agents follow. '
                     f'Readable, but written for agents; study the wiki.</span><span class="card-count">{n} skills</span></a>')
    if "about.html" in {p.url for p in pages}:
        extra.append(f'<a class="card small" data-theme="core" href="about.html">{glyph("core", "glyph lg")}'
                     f'<span class="card-title">About this knowledgebase</span><span class="card-desc">What it is, '
                     f'how it is organized, how to set it up.</span><span class="card-count">README</span></a>')
    wb = [p for p in pages if p.kind in ("workbench", "draft", "grill")]
    if wb:
        tasks = pages_by_rel.get("core/tasks.md")
        href = tasks.url if tasks else wb[0].url
        extra.append(f'<a class="card small local" data-theme="core" href="{esc(href)}">{glyph("core", "glyph lg")}'
                     f'<span class="card-title">Workbench <span class="tag tag-private">local</span></span>'
                     f'<span class="card-desc">Tasks, drafts and grill sessions. Only in local builds.</span>'
                     f'<span class="card-count">{len(wb)} files</span></a>')
    total = sum(1 for p in pages if p.kind == "article")
    body = (f'<section class="hero"><p class="boot" aria-hidden="true"><span>&gt; mount /knowledgebase</span>'
            f'<span>&gt; index {total} articles across {len(domains)} domains</span><span>&gt; ready_</span></p>'
            f'<h1 class="decrypt glitch" data-text="AGENT_KNOWLEDGEBASE">AGENT_KNOWLEDGEBASE</h1>'
            f'<div class="intro">{intro}</div>'
            f'<button class="search-cta" data-search>&gt; search the wiki <kbd>/</kbd></button></section>'
            f'<section class="cards">{"".join(cards)}</section>'
            f'<section class="cards secondary">{"".join(extra)}</section>')
    return home, body


# ----------------------------------------------------------------- build

def collect(source):
    pages, files, dirs = [], set(), set()
    for d, subdirs, fs in os.walk(source):
        reld = os.path.relpath(d, source).replace(os.sep, "/")
        reld = "" if reld == "." else reld
        subdirs[:] = sorted(s for s in subdirs if s not in SKIP_DIRS and not s.startswith(".")
                            and posixpath.join(reld, s) not in SKIP_PATHS)
        if reld:
            dirs.add(reld)
        for f in sorted(fs):
            if f.startswith("."):
                continue
            rel = posixpath.join(reld, f) if reld else f
            if f.endswith(".md"):
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    pages.append(Page(rel, fh.read()))
            else:
                files.add(rel)
    return pages, files, dirs


def check_contrast():
    """Every theme's text colours must reach WCAG AA (4.5:1) on its backgrounds."""
    def vars_in(css, selector_re):
        out = {}
        for m in re.finditer(selector_re + r"\s*\{(.*?)\}", css, re.S):
            out.update(dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\b", m.group(1))))
        return out
    base = vars_in(open(os.path.join(STATIC, "css", "base.css")).read(), r":root")
    problems = []
    themes_dir = os.path.join(STATIC, "css", "themes")
    for f in sorted(os.listdir(themes_dir)):
        theme = dict(base)
        theme.update(vars_in(open(os.path.join(themes_dir, f)).read(), r"\[data-theme=\"?[\w-]+\"?\]"))
        for fg in ("--text", "--muted", "--link", "--accent-text"):
            for bg in ("--bg", "--surface", "--surface-2"):
                if fg in theme and bg in theme:
                    r = contrast(theme[fg], theme[bg])
                    if r < 4.5:
                        problems.append(f"{f}: {fg} {theme[fg]} on {bg} {theme[bg]} = {r:.2f}:1 (needs 4.5)")
    return problems


def build(source, out, check=False):
    pages, files, dirs = collect(source)
    pages_by_rel = {p.rel: p for p in pages}
    present = {"files": files, "dirs": dirs}
    inject_family_tables(pages)
    for p in pages:
        render_page(p, pages_by_rel, present)

    layout = Template(open(os.path.join(TEMPLATES, "page.html"), encoding="utf-8").read())
    themes = sorted(f[:-4] for f in os.listdir(os.path.join(STATIC, "css", "themes")) if f.endswith(".css"))
    outputs = {}  # output rel path -> bytes

    def sidebar(cur):
        return (nav_tree(pages, cur, "wiki/", "Wiki", True)
                + nav_tree(pages, cur, "skills/", "Agent resources", False)
                + nav_tree(pages, cur, "core/", "System", False)
                + workbench_links(pages, cur))

    def emit(cur, title, body, theme, aside="", mermaid=False, kind="page"):
        root = rel_url(cur.url, "index.html")[: -len("index.html")] or "./"
        theme_links = "".join(f'<link rel="stylesheet" href="{root}static/css/themes/{t}.css">' for t in themes)
        outputs[cur.url] = layout.substitute(
            title=esc(title), root=root, theme=theme, kind=kind, themes=theme_links,
            sidebar=sidebar(cur), body=body, aside=aside, mermaid="1" if mermaid else "",
            logo=glyph("core", "glyph logo-glyph"),
        ).encode("utf-8")

    lint_errors, lint_warnings = lint_pages(pages)
    for w in lint_warnings:
        print(f"warning: {w}", file=sys.stderr)
    if lint_errors:
        for e in lint_errors:
            print(f"content: {e}", file=sys.stderr)
        sys.exit("build failed: fix the content problems above")

    dep_problems = check_dependencies(pages, pages_by_rel)
    if dep_problems:
        for pr in dep_problems:
            print(f"dependencies: {pr}", file=sys.stderr)
        sys.exit("build failed: fix the dependencies above")

    for p in pages:
        has_deps = bool(perform_targets(p))
        button = (f'<a class="full-btn" href="{esc(posixpath.basename(full_url(p)))}">&#9654; See full instructions</a>'
                  if has_deps else "")
        body = (f'<div class="meta">{badges(p)}</div>{banners(p)}{button}'
                f'<article class="content">{p.html}</article>')
        aside = toc_panel(p) + related_panel(p, pages_by_rel, present)
        emit(p, p.title, body, p.theme, aside, p.has_mermaid, p.kind)
        if has_deps:
            f = copy.copy(p)  # same page for navigation, different URL
            f.url = full_url(p)
            steps = f'<h2 id="steps">Steps</h2>{expand_steps(p, f.url, pages_by_rel, present)}'
            if has_revisions(p, pages_by_rel):
                steps = (f'<h2 id="revised-steps">Revised steps</h2>'
                         f'<p class="muted">With every correction applied: this ritual\'s and those of the rituals it builds on.</p>'
                         f'{expand_steps(p, f.url, pages_by_rel, present, revised=True)}'
                         + steps.replace('>Steps</h2>', '>Steps as printed</h2>', 1))
            fbody = (f'<div class="meta">{badges(p)}</div>'
                     f'<div class="banner banner-agent"><strong>Full instructions.</strong> Every step in order, '
                     f'with the rituals and procedures this one builds on expanded in place. Citations and notes '
                     f'are on each source\'s own page.</div>'
                     f'<a class="full-btn" href="{esc(posixpath.basename(p.url))}">&#9664; Back to the article</a>'
                     f'<article class="content full"><h1>{esc(p.title)}</h1>'
                     f'{steps}</article>')
            emit(f, f"Full instructions: {p.title}", fbody, p.theme, "", False, "full")

    home, home_body = home_page(pages, pages_by_rel)
    emit(home, "Agent Knowledgebase", home_body, "core", "", False, "home")

    index = [{"u": p.url, "t": p.title, "s": p.summary[:300], "d": DOMAIN_NAMES.get(p.domain, p.domain),
              "k": p.kind, "l": p.label, "x": p.text} for p in pages]
    outputs["search.json"] = json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    pyg = HtmlFormatter(style="monokai").get_style_defs("pre")
    outputs["static/css/pygments.css"] = pyg.encode("utf-8")
    for d, _, fs in os.walk(STATIC):
        for f in fs:
            if f.startswith("."):
                continue
            full = os.path.join(d, f)
            outputs["static/" + os.path.relpath(full, STATIC).replace(os.sep, "/")] = open(full, "rb").read()
    for rel in files:  # assets and scripts linked from pages
        outputs[rel] = open(os.path.join(source, rel), "rb").read()
    outputs[MARKER] = b"Built by core/site/kbsite.py. Safe to delete; rebuild with kbsite.py build.\n"

    problems = check_contrast()
    for pr in problems:
        print(f"contrast: {pr}", file=sys.stderr)

    # Compare with what's on disk.
    existing = set()
    if os.path.isdir(out):
        for d, _, fs in os.walk(out):
            for f in fs:
                existing.add(os.path.relpath(os.path.join(d, f), out).replace(os.sep, "/"))
    changed = [r for r, data in outputs.items()
               if r not in existing or open(os.path.join(out, r), "rb").read() != data]
    stale = sorted(existing - set(outputs))

    if check:
        for r in changed:
            print(f"out of date: {r}")
        for r in stale:
            print(f"stale: {r}")
        ok = not changed and not stale and not problems
        print("site is up to date" if ok else f"{len(changed)} to write, {len(stale)} to remove")
        return 0 if ok else 1

    if os.path.isdir(out) and os.listdir(out) and MARKER not in existing:
        sys.exit(f"refusing to write into {out}: it isn't a site folder made by this script")
    for r in changed:
        dst = os.path.join(out, r)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(outputs[r])
    for r in stale:
        os.remove(os.path.join(out, r))
    for d, subdirs, fs in os.walk(out, topdown=False):
        if d != out and not os.listdir(d):
            os.rmdir(d)
    n_pages = sum(1 for r in outputs if r.endswith(".html"))
    print(f"built {n_pages} pages into {out}: {len(changed)} written, {len(stale)} removed")
    return 1 if problems else 0


def serve(out, port, bind):
    import http.server
    import functools
    import socket
    if not os.path.isfile(os.path.join(out, "index.html")):
        sys.exit(f"nothing to serve in {out}; run: kbsite.py build")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=out)
    httpd = http.server.ThreadingHTTPServer((bind, port), handler)
    print(f"serving {out}\n  http://localhost:{port}/", flush=True)
    if bind in ("", "0.0.0.0"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("192.0.2.1", 80))  # no packet is sent; this just picks the LAN interface
            print(f"  http://{s.getsockname()[0]}:{port}/  (other devices on this network)", flush=True)
            s.close()
        except OSError:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print()


def main():
    ap = argparse.ArgumentParser(description="Build or serve the knowledgebase wiki site.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--source", default=KB_ROOT)
    b.add_argument("--out")
    b.add_argument("--check", action="store_true")
    s = sub.add_parser("serve")
    s.add_argument("--source", default=KB_ROOT)
    s.add_argument("--out")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--bind", default="0.0.0.0")
    a = ap.parse_args()
    source = os.path.abspath(os.path.expanduser(a.source))
    out = os.path.abspath(os.path.expanduser(a.out)) if a.out else os.path.join(source, "_site")
    if a.cmd == "build":
        return build(source, out, a.check)
    serve(out, a.port, a.bind)
    return 0


if __name__ == "__main__":
    sys.exit(main())
