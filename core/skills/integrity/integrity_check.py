#!/usr/bin/env python3
"""Check the whole knowledgebase holds together: wiki, skills, conventions and
tools as one system. The merge gate checks the files a change touched; this
checks that everything that should know about a change does.

  integrity_check.py [--quick]

Runs from anywhere; exit 1 on any error. --quick skips the site build.

ERRORS
  gate        the merge gate over every .md in wiki/, skills/, core/ and
              AGENTS.md (front matter, dead links, links missing '](',
              public->private links, families), with --build unless --quick
  routers     a core skill (core/skills/<x>/SKILL.md) not listed in the core
              router (core/SKILL.md); a domain skill not linked from any
              other SKILL.md or README (unreachable)
  tools       every script (.py/.sh) under core/ and skills/:
                - must compile (python) and have a module docstring
                - must be named in its own folder's SKILL.md (or, for the
                  site, its README), so the skill that owns it documents it
                - a core/skills tool must be named in the delegate skill
                  (core/skills/delegate/SKILL.md), so the subagent strategy
                  knows it exists and which model can run it
  references  a script named in backticks or a link (`name.py`, `name.sh`)
              anywhere in the Markdown that matches no file in the repo
              (not in skills/projects/, which map other repositories, nor
              in core's private working logs)
Known, accepted errors (each with its reason and the decision it waits on)
are listed in known_exceptions.txt beside this script; an entry that no
longer matches anything is reported, so the list can't go stale.
WARNINGS
  orphans     a wiki page (not a README, not a draft) that no other page
              links to

Run it after any change to tools, skills, conventions or the folder layout,
after every merge of subagent work, and before ending a session. Written
2026-12-08 (maintainer: keep the integrity of the entire knowledgebase).
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SKIP_DIRS = {".git", ".venv", "_site", "__pycache__", "node_modules"}
LINK = re.compile(r"\]\(([^)#\s]+)")
SCRIPT_REF = re.compile(r"`([\w./-]*?([\w-]+\.(?:py|sh)))\b[^`]*`|\]\(([^)\s#]*?([\w-]+\.(?:py|sh)))\)")


def walk(top, exts):
    for dp, dns, fns in os.walk(os.path.join(ROOT, top)):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for f in fns:
            if f.endswith(exts):
                yield os.path.join(dp, f)


def rel(p):
    return os.path.relpath(p, ROOT)


def main(argv):
    quick = "--quick" in argv
    errs, warns = [], []
    E = lambda m: errs.append(m)
    W = lambda m: warns.append(m)
    mds = sorted(set(walk("wiki", (".md",))) | set(walk("skills", (".md",))) | set(walk("core", (".md",)))
                 | {os.path.join(ROOT, "AGENTS.md")})
    texts = {p: open(p, encoding="utf-8").read() for p in mds}

    # gate over everything (unique temp list so concurrent runs never race)
    fd, lst = tempfile.mkstemp(prefix="kb-integrity-", suffix=".txt")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(rel(p) for p in mds))
        cmd = [sys.executable, "-I", os.path.join(ROOT, "core/skills/delegate/merge_gate.py"), "--list", lst]
        if not quick:
            cmd.append("--build")
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    finally:
        try:
            os.remove(lst)
        except OSError:
            pass
    for line in (r.stdout + r.stderr).splitlines():
        if line.strip().startswith("✗"):
            E("gate " + line.strip()[2:])
        elif line.startswith("build:") and "error" in line.lower():
            E("gate " + line)

    # routers
    core_router = texts[os.path.join(ROOT, "core/SKILL.md")]
    for d in sorted(os.listdir(os.path.join(ROOT, "core/skills"))):
        if os.path.exists(os.path.join(ROOT, "core/skills", d, "SKILL.md")) and f"skills/{d}/SKILL.md" not in core_router:
            E(f"routers core skill not in core/SKILL.md: core/skills/{d}/SKILL.md")
    inbound = set()
    for p, t in texts.items():
        for m in LINK.finditer(t):
            if "://" not in m.group(1):
                inbound.add(os.path.normpath(os.path.join(os.path.dirname(p), m.group(1))))
    for p in walk("skills", ("SKILL.md",)):
        if "/_drafts/" not in p and p not in inbound and os.path.dirname(os.path.dirname(p)) != os.path.join(ROOT, "skills") \
                and p != os.path.join(ROOT, "skills/README.md"):
            E(f"routers skill linked from nowhere: {rel(p)}")

    # tools
    delegate = texts[os.path.join(ROOT, "core/skills/delegate/SKILL.md")]
    scripts = sorted(set(walk("core", (".py", ".sh"))) | set(walk("skills", (".py", ".sh"))))
    names = {os.path.basename(s) for s in scripts}
    for s in scripts:
        name, d = os.path.basename(s), os.path.dirname(s)
        if s.endswith(".py"):
            try:
                tree = ast.parse(open(s, encoding="utf-8").read(), s)
                compile(tree, s, "exec")
                if not ast.get_docstring(tree):
                    E(f"tools no module docstring (usage): {rel(s)}")
            except SyntaxError as e:
                E(f"tools does not compile: {rel(s)}: line {e.lineno}: {e.msg}")
        own = [os.path.join(d, "SKILL.md"), os.path.join(d, "README.md")]
        if not any(os.path.exists(o) and name in open(o, encoding="utf-8").read() for o in own):
            E(f"tools not named in its folder's SKILL.md/README: {rel(s)}")
        if rel(s).startswith("core/skills/") and name not in delegate and name.rsplit(".", 1)[0] not in delegate:
            E(f"tools not in the delegate skill's tool list: {rel(s)}")

    # references to scripts that don't exist
    for p, t in texts.items():
        if "/_drafts/" in p or "/skills/projects/" in p:  # project maps name scripts in their own repos
            continue
        if os.path.dirname(p) == os.path.join(ROOT, "core") and "sensitivity: private" in t:
            continue  # working logs (tasks, state, progress) record scratch and other repos' scripts
        for m in SCRIPT_REF.finditer(re.sub(r"^```.*?^```", "", t, flags=re.M | re.S)):
            name = m.group(2) or m.group(4)
            full = m.group(1) or m.group(3) or ""
            # Only a reference that carries a path points at a repo location (a KB tool,
            # e.g. `core/skills/.../tool.py` or a ../ link). A bare `setup.py`, `app.py`,
            # `conftest.py` or `__main__.py` in backticks is a source filename being
            # discussed in prose, not a KB script. Dead markdown links are caught by the gate.
            if "/" not in full or "<" in full:
                continue
            target = os.path.normpath(os.path.join(os.path.dirname(p), full))
            if name not in names and not os.path.exists(target) and not os.path.exists(os.path.join(ROOT, full)):
                # A path that isn't KB-relative and resolves nowhere in the tree is a
                # file inside another repo cited in prose (e.g. a security article citing
                # `Auth_Attacks/SMB/smb_brute.py` inside the maintainer's repo), not a
                # broken KB-script reference. KB references start core/, skills/, wiki/ or ../.
                if not full.startswith(("core/", "skills/", "wiki/", "../", "./")):
                    continue
                E(f"references names a script that doesn't exist: {rel(p)}: {full}")

    # orphans
    for p in walk("wiki", (".md",)):
        if p.endswith("README.md") or "/_drafts/" in p or os.path.basename(p) == "figure_review.md":
            continue
        if p not in inbound:
            W(f"orphans no page links here: {rel(p)}")

    errs, warns = list(dict.fromkeys(errs)), list(dict.fromkeys(warns))
    known_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "known_exceptions.txt")
    known = [l.split("  #")[0].strip() for l in open(known_path, encoding="utf-8")
             if l.strip() and not l.startswith("#")] if os.path.exists(known_path) else []
    accepted = [m for m in errs if any(k in m for k in known)]
    errs = [m for m in errs if m not in accepted]
    unused = [k for k in known if not any(k in m for m in accepted)]
    for k in unused:
        warns.append(f"known_exceptions.txt entry no longer needed: {k}")
    if accepted:
        print(f"  ({len(accepted)} known exception(s) accepted: see known_exceptions.txt)")
    for m in errs:
        print("  ✗", m)
    for m in warns:
        print("  ?", m)
    print(f"integrity: {len(mds)} pages, {len(scripts)} tools, {len(errs)} errors, {len(warns)} warnings")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
