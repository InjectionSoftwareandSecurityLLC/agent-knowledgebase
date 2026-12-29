#!/usr/bin/env python3
"""Export part of the knowledgebase as a clean copy someone else can adopt.

Implements core/skills/share/SKILL.md. Standard library only.

Usage:
  share.py --domains engineering[,security...] --out DIR [options]
  share.py --pack devsecops --out DIR [options]

Options:
  --domains LIST        Comma-separated domains to export (skills/<d> and wiki/<d>).
  --pack NAME           Export a curated pack instead of whole domains: the paths
                        listed in core/skills/share/packs/NAME.md, plus the wiki
                        articles each chosen skill's `wiki:` header names, plus
                        the routers and indexes above them (rows for anything
                        not in the pack are dropped). The pack file itself is
                        exported as PACK.md, the recipient's starting point.
                        Content-only by default (no core/ or root KB files);
                        pass --with-core to include the adoptable KB scaffold.
  --content-only        Export only the selected skills/ and wiki/ content (plus
                        PACK.md for --pack), omitting core/ and root KB files
                        (README.md, AGENTS.md, CLAUDE.md, .gitignore). Default
                        when --pack is used.
  --with-core           Include the adoptable KB scaffold (core/, README.md,
                        AGENTS.md, CLAUDE.md, .gitignore) in a --pack export.
  --include-harness     Include core/harness/ and core/third_party/ in a full KB
                        export (excluded by default even with --domains or
                        --with-core).
  --oss                 Open-source distribution profile: exports engineering,
                        offensive_security, and defensive_security with core/
                        and KB Harness, excludes private/esoteric-only tools
                        and fixtures, writes clean stubs for identity and the
                        efficiency ledger, overlays core/skills/share/oss_docs/
                        if present, and runs the full-source secret scanner.
  --strict-leaks        Exit with code 1 if any possible secret/leak is found.
  --out DIR             Destination folder. Must be outside the repository and
                        must not exist yet (or be empty).
  --declare LABEL[:PATH]
                        Include `attributed` or `personal` files, everywhere or
                        only under PATH (repo-relative). Repeatable.
                        e.g. --declare attributed  --declare personal:skills/projects/jonesrx
  --project NAME        Also export skills/projects/NAME (labels still apply). Repeatable.
  --drafts              Also export the chosen domains' _drafts.
  --private PATH        Request a `private` file (e.g. a grill session). Asks for
                        confirmation three separate times, naming the files, and
                        stops at the first answer that isn't "yes". Repeatable.
  --dry-run             Show what would be exported; write nothing.
  --worktree            Export the working folder as it is, uncommitted changes
                        and untracked files included. By default a git repository
                        is exported from its last commit (HEAD), so another
                        chat's unfinished work never ends up in an export.
  --rev COMMIT          Export this commit instead of the last one (port.py uses it).
  -h, --help            Show this help.

Never pushes, uploads or publishes anything. Exit code 0 on success, 1 if the
export was refused or failed, 2 on bad arguments.
"""
import argparse
import atexit
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
LABELS = ("public", "attributed", "personal", "private")
ALWAYS_EXCLUDED = {"core/state.md", "core/tasks.md", "core/efficiency_ledger.md"}
ALWAYS_EXCLUDED_EXTS = {".db", ".sqlite", ".sqlite3", ".sqlite-wal", ".sqlite-shm", ".pem", ".key", ".p12", ".pfx"}
ALWAYS_EXCLUDED_NAMES = {".env", ".env.local", ".env.production", "harness.db"}
CORE_EXCLUDED_DIRS = ("core/harness/", "core/third_party/")
OSS_EXCLUDED_PATHS = (
    "core/skills/make_figures/alphabets.py",
    "core/skills/make_figures/review_app.py",
    "core/skills/make_figures/review_page.py",
    "core/skills/make_figures/review_round.py",
    "core/skills/write_wiki/text_review_app.py",
    "core/skills/write_wiki/text_review_app.html",
    "core/skills/write_wiki/text_check.py",
    "core/skills/write_wiki/edition_compare.py",
    "core/skills/wiki_tools/variant_survey.py",
    "core/site/static/css/themes/creative.css",
    "core/site/static/css/themes/esoteric.css",
    "core/harness/factory_plugin.py",
    "core/harness/factory_plugin_tests.py",
    "core/harness/factory_durable_ext.mjs",
    "core/harness/static/factory_ui.js",
    "core/harness/ui_checks/zfactory.json",
    "core/harness/terminal_disk_hooks.py",
    "core/harness/terminal_disk_hooks_tests.py",
    "core/harness/ui_checks/models.json",
    "core/third_party/band_hq.md",
    "wiki/engineering/projects/catalogue.md",
    "wiki/engineering/projects/README.md",
)
OSS_EXCLUDED_PREFIXES = (
    "core/skills/make_figures/",
    "core/harness/ui_checks/fixtures/",
    "core/harness/static/vendor/",
    "core/skills/share/oss_docs/",
)
SETUP_CREATED = ALWAYS_EXCLUDED  # setup creates these for the recipient, so links to them stay
EFFICIENCY_LEDGER_STUB = """---
sensitivity: private
---

# Efficiency Ledger

Repeatable manual work logged by the [Efficiency Engine](skills/efficiency/SKILL.md) so it can be turned into ordinary software.

| Date | Candidate | Evidence | Status |
|---|---|---|---|
"""
IDENTITY = "core/identity.md"
IDENTITY_STUB = """---
sensitivity: attributed
---

# Identity

How the maintainer of this knowledgebase is credited in `attributed` files. See [sources](conventions/sources.md#crediting-the-maintainer).

- **Name:** <your name>. One name everywhere.
- **Title:** shown in parentheses after the name; it explains why your word is relevant. One per domain; leave a domain out to use the name alone.

| Domain | Title | Credited as |
|---|---|---|
| anything else | none | <your name> |
"""
ROOT_FILES = ["README.md", "AGENTS.md", "CLAUDE.md", ".gitignore", "pyproject.toml", "Dockerfile", "docker-compose.yml", ".dockerignore"]
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+?)\)")


def die(msg, code=1):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


TEMPLATES = os.path.join("core", "templates") + os.sep


def label_of(path):
    """Return the file's sensitivity label, or None for files without one.
    A template in core/templates/ is a blank form: its `sensitivity:` line is
    the default for files made from it, so the template itself is public."""
    if not path.endswith(".md"):
        return None
    if os.path.relpath(os.path.abspath(path), ROOT).startswith(TEMPLATES):
        return "public"
    with open(path, encoding="utf-8") as fh:
        head = fh.read(2000)
    m = re.match(r"---\n(.*?)\n---", head, re.S)
    if not m:
        return None
    m2 = re.search(r"^sensitivity:\s*([a-z]+)\s*$", m.group(1), re.M)
    return m2.group(1) if m2 else None


SKIP_EXPORT_DIRS = {".git", ".venv", "_site", "__pycache__", "node_modules", ".pytest_cache"}
TEXT_SCAN_EXTS = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".css", ".html", ".htm",
    ".json", ".yaml", ".yml", ".toml", ".sh", ".bash", ".zsh", ".ps1",
    ".cmd", ".bat", ".txt", ".cfg", ".ini", ".md", ".xml", ".svg",
}


def repo_files():
    """Tracked-looking files: everything under ROOT except git/cache/build dirs."""
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_EXPORT_DIRS]
        for f in files:
            if f == ".DS_Store" or f.endswith(".pyc") or f in ALWAYS_EXCLUDED_NAMES:
                continue
            if os.path.splitext(f)[1].lower() in ALWAYS_EXCLUDED_EXTS:
                continue
            full = os.path.join(d, f)
            yield os.path.relpath(full, ROOT).replace(os.sep, "/")


PACK_LINE = re.compile(r"^\s*[-*]\s+`((?:skills|wiki)/[^`]+)`")


def front_matter_paths(rel):
    """Repo-relative targets of a file's wiki:/skills: header lists."""
    try:
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    except OSError:
        return []
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    if not m:
        return []
    out, key = [], None
    for line in m.group(1).split("\n"):
        k = re.match(r"^([a-z_]+):", line)
        if k:
            key = k.group(1)
            continue
        item = re.match(r"^\s*-\s*([.\w/-]+\.md)\s*$", line)
        if item and key in ("wiki", "skills"):
            out.append(os.path.normpath(os.path.join(os.path.dirname(rel), item.group(1))).replace(os.sep, "/"))
    return out


def rebase_links(text, from_dir):
    """Rewrite relative links written from repo folder FROM_DIR so they work from the repo root."""
    def sub(m):
        t, href = m.group(1), m.group(2)
        if re.match(r"^[a-z]+:", href) or href.startswith("#"):
            return m.group(0)
        path, _, frag = href.partition("#")
        new = os.path.normpath(os.path.join(from_dir, path)).replace(os.sep, "/")
        return f"[{t}]({new}{'#' + frag if frag else ''})"
    return LINK_RE.sub(sub, text)


def load_pack(name, all_files):
    """The files a pack selects: listed paths, their header pairs, and the indexes above them."""
    path = os.path.join(ROOT, "core", "skills", "share", "packs", f"{name}.md")
    if not os.path.isfile(path):
        die(f"no such pack: {name} (looked for {os.path.relpath(path, ROOT)})", 2)
    listed = []
    for line in open(path, encoding="utf-8"):
        m = PACK_LINE.match(line)
        if m:
            listed.append(m.group(1).rstrip("/"))
    if not listed:
        die(f"pack {name} lists no paths (lines like: - `skills/<d>/<s>/`)", 2)
    chosen = set()
    for item in listed:
        hits = [f for f in all_files if f == item or f.startswith(item + "/")]
        if not hits:
            die(f"pack {name}: nothing at {item}", 2)
        chosen.update(hits)
    for f in list(chosen):  # each chosen skill brings the articles that explain it (not the reverse,
        if f.endswith("/SKILL.md"):  # which would pull in skills nobody chose)
            chosen.update(t for t in front_matter_paths(f) if t in all_files and t.startswith("wiki/"))
    for f in list(chosen):  # routers and indexes above every chosen file
        d = os.path.dirname(f)
        while d.count("/") >= 1:
            for idx in ("README.md", "SKILL.md"):
                cand = f"{d}/{idx}"
                if cand in all_files and cand != f:
                    chosen.add(cand)
            d = os.path.dirname(d)
    domains = sorted({f.split("/")[1] for f in chosen})
    return chosen, domains, path


def in_scope(rel, args):
    """Is this path inside what the maintainer asked to export (before labels)?"""
    if rel in ALWAYS_EXCLUDED:
        return False
    if getattr(args, "oss", False):
        if rel in OSS_EXCLUDED_PATHS or rel.startswith(OSS_EXCLUDED_PREFIXES):
            return False
    if rel in ROOT_FILES:
        return not args.content_only
    if rel.startswith("core/"):
        if args.content_only:
            return False
        if not args.include_harness and rel.startswith(CORE_EXCLUDED_DIRS):
            return False
        return True
    if rel.startswith(("grill_sessions/", "learning/")):
        return rel in args.private
    parts = rel.split("/")
    if parts[0] in ("skills", "wiki"):
        if len(parts) == 2:  # skills/README.md, wiki/README.md
            return True
        dom = parts[1]
        if dom == "_drafts":
            # drafts sit in one folder per side, tagged with `domain:` in front matter
            if not args.drafts or len(parts) != 3 or parts[2] == "README.md":
                return False
            return draft_domain(os.path.join(ROOT, rel)) in args.domains
        if dom == "projects":
            if parts[0] != "skills":
                return False
            if len(parts) == 3:  # the projects router and index
                return bool(args.project)
            return parts[2] in args.project
        if dom not in args.domains:
            return False
        if "_drafts" in parts and not args.drafts:
            return False
        if args.pack_files is not None:
            return rel in args.pack_files
        return True
    return False


def draft_domain(path):
    if not path.endswith(".md"):
        return None
    head = open(path, encoding="utf-8").read(2000)
    m = re.search(r"^domain:\s*([a-z_]+)", head, re.M)
    return m.group(1) if m else None


def allowed(rel, label, args):
    if rel.startswith("core/templates/"):
        return True  # a template's label is the label of the files made from it
    if label is None or label == "public":
        return True
    if label in ("attributed", "personal"):
        for lab, prefix in args.declare:
            if lab == label and (prefix is None or rel == prefix or rel.startswith(prefix.rstrip("/") + "/")):
                return True
        return False
    if label == "private":
        return rel in args.private
    return False


def triple_confirm(files):
    print("\nThese PRIVATE files were requested for export:")
    for f in files:
        print(f"  - {f}")
    for i in range(1, 4):
        try:
            ans = input(f"Confirmation {i} of 3: export these private files? Type 'yes': ").strip().lower()
        except EOFError:
            ans = ""
        if ans != "yes":
            print("Not confirmed. Private files will not be exported.")
            return False
    return True


def load_identity():
    """Parse core/identity.md into {domain key: 'Name (title)'}."""
    path = os.path.join(ROOT, "core", "identity.md")
    table = {}
    if not os.path.exists(path):
        return table
    for line in open(path, encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[0] not in ("Domain", "") and not set(cells[0]) <= set("-: "):
            table[cells[0]] = cells[2]
    return table


def load_published_works():
    """Titles on the "Published works:" line of core/identity.md: the maintainer's books, cited like any source."""
    path = os.path.join(ROOT, "core", "identity.md")
    if not os.path.exists(path):
        return set()
    m = re.search(r"^- \*\*Published works:\*\*(.*)$", open(path, encoding="utf-8").read(), re.M)
    return set(re.findall(r"\*([^*]+)\*", m.group(1))) if m else set()


def load_public_aliases():
    """Handles on the '**Public alias(es):**' line(s) of core/identity.md: pen-names
    the maintainer publishes under (e.g. 3ndG4me), allowed in public files."""
    path = os.path.join(ROOT, "core", "identity.md")
    if not os.path.exists(path):
        return set()
    aliases = set()
    for line in re.findall(r"\*\*Public alias(?:es)?:\*\*\s*(.+)", open(path, encoding="utf-8").read()):
        for a, b in re.findall(r"`([^`]+)`|\b([A-Za-z0-9][\w.-]{2,38})\b", line.split("—")[0]):
            if a or b:
                aliases.add(a or b)
    return aliases


def credit_for(rel, identity):
    parts = rel.split("/")
    dom = parts[1] if len(parts) > 2 and parts[0] in ("skills", "wiki") else None
    sub = parts[2] if dom and len(parts) > 3 else None
    if dom == "_drafts":  # drafts carry their domain in front matter, e.g. creative/music
        head = open(os.path.join(ROOT, rel), encoding="utf-8").read(2000)
        m = re.search(r"^domain:\s*([a-z_]+)(?:/([a-z_]+))?", head, re.M)
        dom, sub = (m.group(1), m.group(2)) if m else (None, None)
    for key in ([f"{dom}: {sub}"] if sub else []) + ([dom] if dom else []):
        if key in identity:
            return identity[key]
    if dom == "creative" and "creative: other art" in identity:
        return identity["creative: other art"]
    return identity.get("anything else")


def add_header(text, credit):
    line = f'> "The maintainer" in this file is {credit}.\n\n'
    m = re.match(r"---\n.*?\n---\n", text, re.S)
    if m:
        return text[: m.end()] + "\n" + line + text[m.end():].lstrip("\n")
    return line + text


def fix_links(rel, text, exported, content_only=False):
    """Drop index rows whose link target isn't exported; mark other dead links."""
    base = os.path.dirname(rel)
    dangling = []

    def target_ok(href):
        if re.match(r"^[a-z]+:", href) or href.startswith("#") or "<" in href:
            return True
        path = href.split("#")[0]
        if not path:
            return True
        norm = os.path.normpath(os.path.join(base, path)).replace(os.sep, "/")
        if norm in exported or (not content_only and norm in SETUP_CREATED):
            return True
        # a link to a folder counts if anything under it was exported
        return any(e.startswith(norm.rstrip("/") + "/") for e in exported)

    out = []
    in_code = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if in_code:
            out.append(line)
            continue
        links = LINK_RE.findall(line)
        bad = [(t, h) for t, h in links if not target_ok(h)]
        if bad and line.lstrip().startswith("|") and not line.lstrip().startswith("|--"):
            dangling.extend(h for _, h in bad)
            continue  # drop the table row
        for t, h in bad:
            dangling.append(h)
            label = t
            # If the link text itself is a backticked KB-relative path (e.g. `core/skills/.../foo.py`),
            # shorten to its basename so integrity_check doesn't flag it as a missing KB script.
            if label.startswith("`") and label.endswith("`") and "/" in label:
                inner = label[1:-1]
                if inner.startswith(("core/", "skills/", "wiki/", "../", "./")):
                    label = f"`{os.path.basename(inner)}`"
            line = line.replace(f"[{t}]({h})", f"{label} (not included in this export)")
        out.append(line)
    return "\n".join(out), dangling


def prune_frontmatter_paths(rel, text, exported):
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    if not m:
        return text, []
    base = os.path.dirname(rel)
    fm_lines = m.group(1).split("\n")
    kept = []
    missing = []
    pruned_under_key = False
    skip_indent = None
    for line in fm_lines:
        indent = len(line) - len(line.lstrip(" "))
        if skip_indent is not None:
            if line.strip() and indent > skip_indent and not line.lstrip().startswith("-"):
                continue
            skip_indent = None
        pm = re.match(r"^\s*-\s*(?:path:\s*)?([.\w/-]+\.md)\s*$", line)
        if pm:
            p = pm.group(1)
            norm = os.path.normpath(os.path.join(base, p)).replace(os.sep, "/")
            if norm not in exported:
                missing.append(p)
                pruned_under_key = True
                skip_indent = indent
                continue
        else:
            if pruned_under_key and kept and re.match(r"^[a-zA-Z0-9_-]+:\s*$", kept[-1]):
                kept[-1] = kept[-1].rstrip() + " []"
            pruned_under_key = False
        kept.append(line)
    if pruned_under_key and kept and re.match(r"^[a-zA-Z0-9_-]+:\s*$", kept[-1]):
        kept[-1] = kept[-1].rstrip() + " []"
    if not missing:
        return text, []
    new_fm = "---\n" + "\n".join(kept) + "\n---"
    return new_fm + text[m.end():], missing


SAFE_EMAIL_DOMAINS = (
    "@example.com", "@example.org", "@example.net", ".example", ".test",
    "@anthropic.com", "@noreply.github.com", "@users.noreply.github.com",
    "@examp1e.com", "@mail-example.test", "@mailer.examp1e.com",
)
CODE_SECRET_PATTERNS = [
    (r"\bsk-ant-[A-Za-z0-9_-]{20,}\b", "Anthropic API key"),
    (r"\bsk-(?:proj|live|svcacct)-[A-Za-z0-9_-]{20,}\b", "OpenAI/Stripe-style secret key"),
    (r"\bAIza[0-9A-Za-z_-]{35}\b", "Google API key"),
    (r"\b(?:ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{36}\b", "GitHub token"),
    (r"\bgithub_pat_[0-9A-Za-z_]{40,}\b", "GitHub fine-grained PAT"),
    (r"\bxox[baprs]-[0-9A-Za-z-]{15,}\b", "Slack token"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key id"),
    (r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", "private key PEM block"),
    (r"\beyJ[A-Za-z0-9_-]{12,}\.eyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\b", "JWT token"),
    (r"/Users/[A-Za-z0-9_.-]+", "macOS home-directory path"),
    (r"C:\\\\Users\\\\[A-Za-z0-9_.-]+", "Windows home-directory path"),
    (r"\b[a-z0-9-]+\.[a-z0-9-]+\.ts\.net\b", "Tailscale MagicDNS hostname"),
    (r"\$1\$[./A-Za-z0-9]{1,8}\$[./A-Za-z0-9]{22}", "md5crypt hash"),
]


def scan_code_leaks(rel, text):
    """Scan non-Markdown source/config files for secrets, tokens, accounts, and host paths."""
    findings = []
    # Skip self-referential regex definitions in share.py itself
    if rel == "core/skills/share/share.py":
        return findings
    for pat, what in CODE_SECRET_PATTERNS:
        for m in re.finditer(pat, text):
            val = m.group(0)
            if what == "Tailscale MagicDNS hostname" and ("example" in val or "tailnet" in val or "your-" in val or "my-host" in val):
                continue
            if what in ("macOS home-directory path", "Windows home-directory path") and any(
                ph in val.lower() for ph in ("/users/you", "/users/name", "/users/alice", "/users/bob", "/users/user", "\\users\\you", "\\users\\user")
            ):
                continue
            findings.append(f"{what}: {val[:60]}")
    for m in re.finditer(r"(?i)(api[_-]?key|secret[_-]?key|access[_-]?token|refresh[_-]?token|password)\s*[:=]\s*['\"]([^'\"\n]{12,})['\"]", text):
        val = m.group(2)
        if any(ph in val.lower() for ph in ("example", "placeholder", "your-", "changeme", "dummy", "fake", "test-", "xxxx", "0000", "redact")):
            continue
        findings.append(f"credential-like assignment: {m.group(0)[:60]}")
    return findings


def leak_scan(rel, text, label, identity):
    findings = []
    names = set()
    for credit in identity.values():
        names.add(credit.split(" (")[0])
        m = re.search(r"\((.*)\)", credit)
        if m:
            names.add(m.group(1).replace("*", ""))
        names.update(re.findall(r"\*([^*]+)\*", credit))  # the maintainer's works, e.g. a book title in the title
    # A verified Modern Analysis credits the maintainer by name, even in public files
    # (maintainer, 2026-12-06: crediting their own research avoids self-plagiarism).
    credits = "|".join(re.escape(c.replace("*", "")) for c in identity.values())
    plain = text.replace("*", "")
    if credits:
        plain = re.sub(r"(?m)^(?:Modernization and analysis|Analysis) by (?:" + credits
                       + r"), verified \d{4}-\d{2}-\d{2}\.[ \t]*$", "", plain)
    # The maintainer's published books are public and cited like any source (maintainer,
    # 2026-12-07): the book title is not a leak, and neither is the maintainer's name
    # on a line that cites one of those books.
    books = {b for c in identity.values() for b in re.findall(r"\*([^*]+)\*", c)} | load_published_works()
    names.update(books)
    # The maintainer's public aliases (e.g. 3ndG4me for security) are pen-names they
    # publish under and allow in public files (maintainer, 2026-12-12): never a leak.
    names -= load_public_aliases()
    if label in (None, "public"):
        lines = [l for l in plain.splitlines() if not any(b in l for b in books)]
        rest = "\n".join(lines)
        for n in sorted(names - books):
            if n and n in rest:
                findings.append(f"maintainer name or title '{n}' in a public file")
    for pat, what in [
        (r"/Users/[A-Za-z0-9_.-]+", "home-directory path"),
        (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "email address"),
        (r"\$1\$[./A-Za-z0-9]{1,8}\$[./A-Za-z0-9]{22}", "md5crypt hash"),
        (r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "credential-like assignment"),
        (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key id"),
        (r"\bsk-ant-[A-Za-z0-9_-]{20,}\b", "Anthropic API key"),
        (r"\bAIza[0-9A-Za-z_-]{35}\b", "Google API key"),
        (r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", "private key PEM block"),
        (r"(?i)meta[- ]?harness", "legacy Meta-Harness branding"),
    ]:
        for m in re.finditer(pat, text):
            val = m.group(0)
            if what == "email address" and any(val.lower().endswith(dom) for dom in SAFE_EMAIL_DOMAINS):
                continue
            findings.append(f"{what}: {val[:60]}")
    return findings


def rewrite_domain_tables(rel, text, domains, projects):
    """Root README: drop domain rows like | `security` | ... for unexported domains."""
    if rel != "README.md":
        return text
    keep = set(domains) | ({"projects"} if projects else set())
    skills_dir = os.path.join(ROOT, "skills")
    known_domains = {
        d for d in os.listdir(skills_dir)
        if not d.startswith("_") and os.path.isdir(os.path.join(skills_dir, d))
    } if os.path.isdir(skills_dir) else {"engineering", "offensive_security", "defensive_security", "creative", "esoteric", "projects"}
    lines = []
    for line in text.split("\n"):
        m = re.match(r"\|\s*`([a-z0-9_]+)`\s*\|", line)
        if m and m.group(1) not in keep and m.group(1) in known_domains:
            continue
        lines.append(line)
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--domains", default="")
    ap.add_argument("--pack")
    ap.add_argument("--out")
    ap.add_argument("--declare", action="append", default=[])
    ap.add_argument("--project", action="append", default=[])
    ap.add_argument("--drafts", action="store_true")
    ap.add_argument("--private", action="append", default=[])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--worktree", action="store_true")
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--content-only", action="store_true")
    ap.add_argument("--with-core", action="store_true")
    ap.add_argument("--include-harness", action="store_true")
    ap.add_argument("--oss", action="store_true")
    ap.add_argument("--strict-leaks", action="store_true")
    ap.add_argument("-h", "--help", action="store_true")
    args = ap.parse_args()
    if args.help:
        print(__doc__)
        return 0
    if args.oss:
        if not args.domains and not args.pack:
            args.domains = "engineering,offensive_security,defensive_security"
        args.include_harness = True
    if args.content_only and args.with_core:
        die("use --content-only or --with-core, not both", 2)
    args.content_only = args.content_only or (bool(args.pack) and not args.with_core)
    if args.content_only and args.include_harness:
        die("--include-harness cannot be combined with content-only export (pass --with-core too)", 2)

    repo = ROOT
    snapshot_note = "working folder (--worktree)"
    if not args.worktree and os.path.isdir(os.path.join(repo, ".git")):
        # Export the last commit, not the working folder: parallel chats leave
        # uncommitted and untracked work around that isn't ready to share.
        try:
            tar = subprocess.run(["git", "-C", repo, "archive", args.rev], capture_output=True, check=True).stdout
            head = subprocess.run(["git", "-C", repo, "rev-parse", "--short", args.rev],
                                  capture_output=True, check=True, text=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError) as e:
            die(f"couldn't snapshot HEAD ({e}); commit first, or use --worktree", 1)
        snap = tempfile.mkdtemp(prefix="kb-share-")
        atexit.register(shutil.rmtree, snap, True)
        with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
            extract_kwargs = {"filter": "data"} if sys.version_info >= (3, 12) else {}
            tf.extractall(snap, **extract_kwargs)
        globals()["ROOT"] = snap
        snapshot_note = f"{'last commit' if args.rev == 'HEAD' else 'commit'} {head} (uncommitted changes not included)"
    args.domains = [d.strip() for d in args.domains.split(",") if d.strip()]
    args.pack_files, pack_path = None, None
    if args.pack:
        if args.domains:
            die("use --pack or --domains, not both", 2)
        args.pack_files, args.domains, pack_path = load_pack(args.pack, set(repo_files()))
    if not args.domains and not args.project:
        die("choose at least one domain (--domains) or project (--project)", 2)
    for d in args.domains:
        if not (os.path.isdir(os.path.join(ROOT, "skills", d)) or os.path.isdir(os.path.join(ROOT, "wiki", d))):
            die(f"unknown domain: {d}", 2)
        if d in ("projects", "_drafts"):
            die(f"'{d}' isn't a shareable domain; use --project or --drafts", 2)
    decl = []
    for item in args.declare:
        lab, _, prefix = item.partition(":")
        if lab not in ("attributed", "personal"):
            die(f"--declare takes attributed or personal (private needs --private): {item}", 2)
        decl.append((lab, prefix.strip("/") or None))
    args.declare = decl
    args.private = {p.strip("/") for p in args.private}
    for p in args.private:
        if label_of(os.path.join(ROOT, p)) != "private" and not p.startswith("grill_sessions/"):
            die(f"--private is only for files labeled private: {p}", 2)
        if p in ALWAYS_EXCLUDED:
            die(f"{p} is always excluded", 2)
        if not os.path.exists(os.path.join(ROOT, p)):
            die(f"no such file: {p}", 2)

    if not args.dry_run:
        if not args.out:
            die("--out is required (or use --dry-run)", 2)
        out = os.path.abspath(os.path.expanduser(args.out))
        if out == repo or out.startswith(repo + os.sep):
            die("the export folder must be outside the repository", 2)
        if os.path.exists(out) and os.listdir(out):
            die(f"the export folder isn't empty: {out}", 2)

    if args.private and not args.dry_run:
        if not triple_confirm(sorted(args.private)):
            args.private = set()

    # Select files.
    selected, excluded = [], []
    for rel in sorted(repo_files()):
        if not in_scope(rel, args):
            continue
        label = label_of(os.path.join(ROOT, rel))
        if label is not None and label not in LABELS:
            excluded.append((rel, f"unknown label '{label}'"))
        elif allowed(rel, label, args):
            selected.append((rel, label))
        else:
            excluded.append((rel, f"label {label}, not declared"))
    # Files other than Markdown under wiki/ (images, audio, other assets) carry no label of their own:
    # export one only if an exported Markdown file links to it, so an attributed or private
    # article's assets never ride along with a public export.
    linked = set()
    for rel, _ in selected:
        if rel.endswith(".md"):
            text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            for href in re.findall(r"\]\(([^)\s#]+)", text):
                if not re.match(r"^[a-z]+:", href):
                    linked.add(os.path.normpath(os.path.join(os.path.dirname(rel), href)).replace(os.sep, "/"))
    kept = []
    for rel, label in selected:
        if rel.startswith("wiki/") and not rel.endswith(".md") and rel not in linked:
            excluded.append((rel, "asset not linked from any exported file"))
        else:
            kept.append((rel, label))
    selected = kept
    exported = {r for r, _ in selected}
    identity_shared = IDENTITY in exported
    identity_stub = (not args.content_only) and (not identity_shared)
    if identity_stub:
        exported.add(IDENTITY)  # a blank one is written instead

    identity = load_identity()
    report_dangling, report_fm, report_leaks, headers = [], [], [], []
    outputs = {}
    for rel, label in selected:
        src = os.path.join(ROOT, rel)
        if not rel.endswith(".md"):
            ext = os.path.splitext(rel)[1].lower()
            if ext in TEXT_SCAN_EXTS:
                try:
                    raw_text = open(src, encoding="utf-8", errors="ignore").read()
                    report_leaks += [(rel, f) for f in scan_code_leaks(rel, raw_text)]
                except OSError:
                    pass
            outputs[rel] = None  # copied byte for byte
            continue
        text = open(src, encoding="utf-8").read()
        text = rewrite_domain_tables(rel, text, args.domains, args.project)
        text, dang = fix_links(rel, text, exported, content_only=args.content_only)
        report_dangling += [(rel, h) for h in dang]
        text, fm_missing = prune_frontmatter_paths(rel, text, exported)
        report_fm += [(rel, p) for p in fm_missing]
        if label == "attributed" and rel != IDENTITY:
            credit = credit_for(rel, identity)
            if credit:
                text = add_header(text, credit)
                headers.append((rel, credit))
            else:
                report_leaks.append((rel, "attributed file but no credit found in core/identity.md"))
        # The maintainer's name in public files is a leak only when the maintainer's identity isn't being shared.
        report_leaks += [(rel, f) for f in leak_scan(rel, text, label, identity if not identity_shared else {})]
        outputs[rel] = text

    if identity_stub:
        outputs[IDENTITY] = IDENTITY_STUB
    if not args.content_only:
        outputs["core/efficiency_ledger.md"] = EFFICIENCY_LEDGER_STUB
    if args.oss:
        oss_docs_dir = os.path.join(ROOT, "core", "skills", "share", "oss_docs")
        if os.path.isdir(oss_docs_dir):
            for d, _, files in os.walk(oss_docs_dir):
                for fname in files:
                    full = os.path.join(d, fname)
                    rel_dst = os.path.relpath(full, oss_docs_dir).replace(os.sep, "/")
                    if rel_dst.endswith(".tmpl"):
                        rel_dst = rel_dst[:-5]
                    raw = open(full, "rb").read()
                    try:
                        text = raw.decode("utf-8")
                    except UnicodeDecodeError:
                        outputs[rel_dst] = raw
                    else:
                        report_leaks += [(rel_dst, f) for f in scan_code_leaks(rel_dst, text)]
                        outputs[rel_dst] = text
    if pack_path:  # the pack's own description is the recipient's starting point
        prel = os.path.relpath(pack_path, ROOT).replace(os.sep, "/")
        ptext = rebase_links(open(pack_path, encoding="utf-8").read(), os.path.dirname(prel))
        ptext, dang = fix_links("PACK.md", ptext, exported, content_only=args.content_only)
        report_dangling += [("PACK.md", h) for h in dang]
        report_leaks += [("PACK.md", f) for f in leak_scan(prel, ptext, label_of(pack_path), identity if not identity_shared else {})]
        outputs["PACK.md"] = ptext
    if not args.dry_run:
        for rel, text in outputs.items():
            dst = os.path.join(out, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if text is None:
                shutil.copy2(os.path.join(ROOT, rel), dst)
            elif isinstance(text, bytes):
                with open(dst, "wb") as fh:
                    fh.write(text)
            else:
                with open(dst, "w", encoding="utf-8") as fh:
                    fh.write(text)

    # Report.
    by_label = {}
    unlabeled_files = []
    for rel, lab in selected:
        key = "template" if rel.startswith("core/templates/") else (lab or "unlabeled")
        by_label[key] = by_label.get(key, 0) + 1
        if key == "unlabeled":
            unlabeled_files.append(rel)
    by_folder = {}
    for rel in sorted(outputs):
        parts = rel.split("/")
        bucket = "/".join(parts[:2]) + "/" if len(parts) >= 3 else (parts[0] + "/" if len(parts) == 2 else rel)
        by_folder[bucket] = by_folder.get(bucket, 0) + 1
    mode_desc = (
        "content-only (skills/ + wiki/ only; no core/ or root KB files)"
        if args.content_only
        else (
            "adoptable KB (core/ included, including core/harness/ and core/third_party/)"
            if args.include_harness
            else "adoptable KB (core/ included; core/harness/ and core/third_party/ excluded)"
        )
    )
    print(("DRY RUN: nothing written.\n" if args.dry_run else f"Exported to {out}\n"))
    print(f"Source: {snapshot_note}")
    print(f"Mode: {mode_desc}")
    if args.pack:
        print(f"Pack: {args.pack} ({len(args.pack_files)} files selected before labels)")
    print(f"Domains: {', '.join(args.domains) or '-'}   Projects: {', '.join(args.project) or '-'}   Drafts: {'yes' if args.drafts else 'no'}")
    print("Files exported: " + ", ".join(f"{k} {v}" for k, v in sorted(by_label.items())) + f" (total written: {len(outputs)})")
    print("\nManifest (by folder):")
    for bucket, count in sorted(by_folder.items()):
        print(f"  {bucket}: {count}")
    if unlabeled_files:
        print(f"\nUnlabeled files exported ({len(unlabeled_files)}):")
        for rel in unlabeled_files[:30]:
            print(f"  ~ {rel}")
        if len(unlabeled_files) > 30:
            print(f"  … and {len(unlabeled_files) - 30} more")
    if args.dry_run:
        for rel, lab in selected:
            print(f"  + {rel} ({lab or 'unlabeled'})")
    print(f"\nExcluded by label ({len(excluded)}):")
    for rel, why in excluded:
        print(f"  - {rel}: {why}")
    print(f"\nAlways excluded: {', '.join(sorted(ALWAYS_EXCLUDED))}" + ("" if args.private else "; grill_sessions/ (not requested)"))
    if identity_stub:
        print(f"\n{IDENTITY}: not declared, so a blank one for the recipient was written instead.")
    if headers:
        print(f"\nOwner header added ({len(headers)}):")
        for rel, c in headers:
            print(f"  - {rel}: {c}")
    if report_dangling:
        print(f"\nLinks to content not exported ({len(report_dangling)}): rows dropped or marked 'not included'")
        for rel, h in report_dangling:
            print(f"  - {rel} -> {h}")
    if report_fm:
        print(f"\nHeader links (wiki:/skills:/external:) to content not exported ({len(report_fm)}), kept as declarations:")
        for rel, p in report_fm:
            print(f"  - {rel} -> {p}")
    print(f"\nPossible leaks ({len(report_leaks)}): review these; nothing was changed for them.")
    for rel, f in report_leaks:
        print(f"  ! {rel}: {f}")
    if args.strict_leaks and report_leaks:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
