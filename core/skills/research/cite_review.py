#!/usr/bin/env python3
"""Citation review: check a batch of articles against their sources.

Implements the citation review step in core/skills/research/SKILL.md. It
finds what a machine can find; the reviewer still reads every claim beside
its citation.

  cite_review.py PAGE.md [PAGE.md ...]
      Footnote bookkeeping for each page: footnotes used but not defined,
      defined but never used, book citations without a page/chapter/folio,
      web citations without an access date. Then a checklist: every
      footnote, its citation, and the sentences that use it.

  cite_review.py --source DUMP.txt PAGE.md [...]
      Also checks the verbatim text against a text dump of the source
      (write_wiki/extract.py dump): every quotation “…” and, unless the page
      says otherwise, every line of its ## Steps must appear in the source,
      word for word. Whitespace, line breaks, quote styles, dashes and Markdown
      formatting are ignored; nothing else is.

  cite_review.py --fetch PAGE.md [...]
      Also downloads every URL each page cites (web pages and PDFs), turns it
      into text, and checks the page's quotations against it, together with
      any --source dumps (a page that quotes both books and web pages needs
      both). A URL that can't be fetched is reported for checking by hand.
      Nothing downloaded is kept, unless --cache DIR names a scratchpad
      folder (shared with webdoc.py) to keep page texts in for the batch.

  cite_review.py --urls PAGE.md [...]
      Only requests every URL and reports any that don't answer 2xx/3xx.

Exit status 1 if anything fails, so it can gate a commit.
"""
import argparse
import hashlib
import html.parser
import io
import os
import re
import sys
import urllib.request

USER_AGENT = "Mozilla/5.0 (compatible; cite-review/1.0)"

FOOT_DEF = re.compile(r"^\[\^([^\]\s]+)\]:\s*(.*)$", re.M)
FOOT_USE = re.compile(r"\[\^([^\]\s]+)\](?!:)")
QUOTE = re.compile(r"“([^”]{20,}?)”")
STRAIGHT = re.compile(r'"([^"\n]*)"')        # pairs straight quotes in order, so a short quote can't pair across
CODE = re.compile(r"```.*?```", re.S)       # code blocks; inline `code` inside a quote is kept, backticks dropped


def quotations(md):
    """Every quotation of 20+ characters, curly or straight, outside code."""
    md = CODE.sub(" ", md).replace("`", "")
    md = re.sub(r'\]\([^()\s]*\s+"[^"\n]*"\)', "]()", md)   # link and image titles: ![alt](src "title")
    return QUOTE.findall(md) + [q for q in STRAIGHT.findall(md) if len(q) >= 20]
URL = re.compile(r"https?://(?:[^\s()<>\]]|\([^\s()]*\))+")  # keeps balanced (parentheses), as in Wikipedia titles
LOCATOR = re.compile(r"\bpp?\.\s*\d|\bch\.\s*\d|\bchs?\.|\bfol\.|\bsection\b|\bBook [IVX]+|\bn\.\s*\d|\bVol\.", re.I)
MIN_FRAGMENT = 18


def strip_code(text):
    text = re.sub(r"^(```|~~~).*?^\1[ \t]*$", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", text)


def body_of(text):
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4:]
    return text


def norm(s):
    """Compare text ignoring layout, not wording."""
    for a, b in (("\ufb03", "ffi"), ("\ufb04", "ffl"), ("\ufb01", "fi"), ("\ufb02", "fl"), ("\ufb00", "ff")):
        s = s.replace(a, b)
    s = re.sub(r"\\(?=\s|$)", " ", s)              # Markdown hard line break (backslash at line end)
    s = re.sub(r"-\s*\n\s*", "-", s)             # hyphen at a line break
    s = re.sub(r"</?[A-Za-z][^<>\n]*>", " ", s)    # <br> and other tags (one line; a stray "<" mustn't eat text)
    s = re.sub(r"<\s*\d+\s*>", " ", s)            # a book's bracketed paragraph numbers, e.g. <106>
    s = re.sub(r"(?m)^[ \t]*>[ \t]?", "", s)        # Markdown blockquote markers
    s = re.sub(r"\[\^[^\]]+\]", "", s)            # footnote markers
    s = re.sub(r"\*\*?|__?", "", s)               # Markdown emphasis
    for a, b in (("\x93", '"'), ("\x94", '"'), ("\x91", "'"), ("\x92", "'"), ("\x96", "-"), ("\x97", "-"),
                 ("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("—", "-"), ("–", "-"), ("…", "...")):
        s = s.replace(a, b)
    return re.sub(r"\s+", "", s)


def prepare_source(raw):
    """Drop layout that interrupts sentences at page breaks: page markers, bare page
    numbers, and running heads (short lines repeated on many pages)."""
    pages = re.split(r"^====PAGE \d+====$", raw, flags=re.M)
    edges = {}
    for pg in pages:                              # running heads sit at the top or bottom of a page
        lines = [ln.strip() for ln in pg.split("\n") if ln.strip()]
        for k in set(lines[:2] + lines[-2:]):
            if len(k) < 60:
                edges[k] = edges.get(k, 0) + 1
    heads = {k for k, n in edges.items() if n >= 8 and not re.fullmatch(r"\d+\.?", k)}
    out = []
    for pg in pages:
        lines = pg.split("\n")
        idx = [i for i, ln in enumerate(lines) if ln.strip()]
        edge = set(idx[:2] + idx[-2:])
        out += [ln for i, ln in enumerate(lines)
                if not re.fullmatch(r"\s*\d{1,4}\s*", ln) and not (i in edge and ln.strip() in heads)]
    return norm("\n".join(out))


def diagnose(frag, src):
    """Where a fragment stops matching: the longest matching prefix, and what follows it on each side."""
    f = norm(frag)
    lo, hi = 0, len(f)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if f[:mid] in src:
            lo = mid
        else:
            hi = mid - 1
    if lo < 12:
        return "not found at all"
    at = src.find(f[:lo])
    return f"matches {lo}/{len(f)} chars; then page has “{f[lo:lo + 30]}”, source has “{src[at + lo:at + lo + 30]}”"


def loose(normed):
    """A looser comparison for scanned sources: case, hyphens, digits and light
    punctuation ignored (OCR drops colons, splits words, inserts footnote numbers)."""
    return re.sub(r"[-:;,.'\"()\[\]0-9@°□]", "", normed.lower())


def fragments(text):
    """Split a quotation at editorial breaks: ellipses and [bracketed insertions]."""
    parts = re.split(r"\.\.\.|…|\[[^\]]*\]", text)
    return [p.strip() for p in parts if len(p.strip()) >= MIN_FRAGMENT]


def section(body, name):
    m = re.search(r"^## " + re.escape(name) + r"[ \t]*$(.*?)(?=^## |\Z)", body, re.S | re.M)
    return m.group(1) if m else None


def step_lines(steps_md):
    """Verbatim lines of a Steps section: list items and quoted lines, minus editorial Perform: links."""
    out = []
    for raw in steps_md.split("\n"):
        s = raw.strip()
        if not s or s.startswith(("#", ">", "|", "!")):
            continue
        s = re.sub(r"^(\d+\.|\(\w+\)|[-*])\s+", "", s)
        if re.fullmatch(r"\*\*[^*].*\*\*|\*[^*].*\*|_[^_].*_", s):
            continue                              # a wholly bold or italic line is editorial (headings, notes)
        if "**Perform:**" in s or "**✎ Revision:**" in s:
            continue                              # editorial; its quoted words are checked as quotes
        s = re.sub(r"\[\^[^\]]+\]", "", s)
        out.extend(fragments(s.strip("“” ")))
    return out


class _Text(html.parser.HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote", "section", "td"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


# Plain-client UA for the fallback fetch (generic browser string, no bot identifier).
_FALLBACK_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def _decode_response(data, ctype):
    """Turn raw bytes + Content-Type into text (HTML→text or PDF→text)."""
    if "pdf" in ctype or data[:5] == b"%PDF-":
        import logging
        import pypdf
        logging.getLogger("pypdf").setLevel(logging.ERROR)
        reader = pypdf.PdfReader(io.BytesIO(data))
        return "\n".join(f"====PAGE {i}====\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages, 1))
    charset = re.search(r"charset=([\w-]+)", ctype)
    text = data.decode(charset.group(1) if charset else "utf-8", errors="replace")
    parser = _Text()
    parser.feed(text)
    return "".join(parser.out)


def fetch_text(url):
    """The text of a cited URL (HTML or PDF), or raise. Kept in memory only.

    Tries the standard UA first; on timeout/refusal, falls back to a plain-client
    GET with a generic browser UA (sites that block bots but serve browsers)."""
    for attempt, ua in enumerate([(USER_AGENT, 30), (_FALLBACK_UA, 20)]):
        agent, timeout = ua
        req = urllib.request.Request(url, headers={"User-Agent": agent})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data, ctype = r.read(), r.headers.get("Content-Type", "")
            return _decode_response(data, ctype)
        except Exception:
            if attempt == 1:
                raise  # both attempts failed; let the caller handle it
            continue  # try the fallback UA


def cached_fetch(url, cache=None):
    """fetch_text, kept as a text file under cache (if given) so a batch downloads each page once."""
    url = url.split("#")[0]
    if not cache:
        return fetch_text(url)
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, hashlib.sha256(url.encode()).hexdigest()[:24] + ".txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read().split("\n", 1)[1]
    text = fetch_text(url)
    with open(path, "w", encoding="utf-8") as f:
        f.write(url + "\n" + text)
    return text


_FETCHED = {}


def review(path, source=None, check_urls=False, fetch=False, cache=None):
    text = open(path, encoding="utf-8").read()
    raw = body_of(text)                           # quotations may contain inline `code`
    body = strip_code(raw)
    problems, checklist, notes = [], [], []

    defs = dict(FOOT_DEF.findall(body))
    uses = FOOT_USE.findall(FOOT_DEF.sub("", body))
    for ref in sorted(set(uses) - set(defs)):
        problems.append(f"footnote [^{ref}] is used but not defined")
    for ref in sorted(set(defs) - set(uses)):
        problems.append(f"footnote [^{ref}] is defined but never used")
    for ref, cite in defs.items():
        is_web = bool(URL.search(cite))
        if is_web and "accessed" not in cite:
            problems.append(f"[^{ref}] has a URL but no access date")
        statement = re.search(r"\), \d{4}-\d{2}-\d{2}\.$", cite.strip())  # the maintainer's word: name (title), date
        if "*" in cite and not is_web and not statement and not LOCATOR.search(cite):
            problems.append(f"[^{ref}] cites a work without a page, chapter or folio: {cite[:90]}")

    prose = FOOT_DEF.sub("", body)
    for ref, cite in defs.items():
        sentences = [s.strip() for s in re.split(r"(?<=[.!?”])\s+", prose) if f"[^{ref}]" in s]
        checklist.append((ref, cite, sentences))

    if fetch:
        fetched = []
        for url in sorted(set(u.rstrip(".,;") for u in URL.findall(body))):
            if url not in _FETCHED:
                try:
                    _FETCHED[url] = cached_fetch(url, cache)
                except Exception as e:  # noqa: BLE001 - report any failure
                    _FETCHED[url] = e
            got = _FETCHED[url]
            if isinstance(got, Exception):
                problems.append(f"couldn't fetch {url} ({getattr(got, 'code', None) or type(got).__name__}); "
                                "check its quotations by hand")
            else:
                fetched.append(got)
        source = "\n".join(([source] if source else []) + fetched) or None

    counted = 0
    if source:
        src = prepare_source(source)
        src_loose = loose(src)
        checked = FOOT_DEF.sub("", raw)            # titles in footnotes are checked by eye; revised steps and analyses differ from the source on purpose
        for name in ("Revised steps", "Modern Analysis", "LLM Interpretation"):
            sec = section(checked, name)
            if sec:
                checked = checked.replace(sec, "")
        quotes = [f for q in quotations(checked) for f in fragments(q)]
        steps_md = section(body, "Steps")
        verbatim_steps = steps_md is not None and "verbatim" in (section(body, "Source") or "").lower()
        lines = step_lines(steps_md) if verbatim_steps else []
        for kind, items in (("quotation", quotes), ("step text", lines)):
            for frag in items:
                counted += 1
                if norm(frag) in src:
                    continue
                if loose(norm(frag)) in src_loose:
                    notes.append(f"{kind} matches only loosely (case, hyphens, digits or punctuation differ); "
                                 f"check by eye: “{frag[:70]}…”")
                    continue
                if True:
                    problems.append(f"{kind} not found in the source: “{frag[:70]}…”\n      {diagnose(frag, src)}")

    if check_urls:
        for url in sorted(set(URL.findall(body))):
            url = url.rstrip(".,;")
            try:
                req = urllib.request.Request(url, method="GET", headers={"User-Agent": "cite-review/1.0"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    status = r.status
            except Exception as e:  # noqa: BLE001 - report any failure
                status = getattr(e, "code", None) or type(e).__name__
            if not (isinstance(status, int) and status < 400):
                problems.append(f"URL didn't answer: {url} ({status})")
    return problems, checklist, notes, counted


def expand_pages(args):
    """Pages from paths, folders and @list files. Refuses one argument that is
    really several paths: zsh doesn't split an unquoted $files, which crashed
    this tool for seven agents in one run. Pass an array, xargs or @list."""
    import os
    out = []
    for a in args:
        if a.startswith("@"):
            out += [l.strip() for l in open(a[1:], encoding="utf-8") if l.strip()]
        elif os.path.isdir(a):
            out += sorted(os.path.join(d, f) for d, _, fs in os.walk(a) for f in fs if f.endswith(".md"))
        elif not os.path.exists(a) and (" " in a or "\n" in a) and ".md" in a:
            sys.exit(f"one argument holds several paths ({a[:80]}...): in zsh pass an array "
                     '"${F[@]}", pipe through xargs, or write them to a file and pass @FILE')
        else:
            out.append(a)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pages", nargs="+", help="pages, folders (every .md under them), or @LIST (a file of paths, one per line)")
    ap.add_argument("--source", action="append", help="text dump of a source the pages quote (extract.py dump); "
                    "repeat for pages that quote several sources")
    ap.add_argument("--urls", action="store_true", help="request every URL")
    ap.add_argument("--fetch", action="store_true", help="download every cited URL and check quotations against it")
    ap.add_argument("--cache", metavar="DIR", help="with --fetch: keep page texts in DIR (the scratchpad) and reuse them")
    ap.add_argument("--quiet", action="store_true", help="problems only, no checklist")
    a = ap.parse_args()
    a.pages = expand_pages(a.pages)
    source = "\n".join(open(s, encoding="utf-8").read() for s in a.source) if a.source else None
    failed = 0
    for page in a.pages:
        problems, checklist, notes, counted = review(page, source, a.urls and not a.fetch, a.fetch, a.cache)
        print(f"\n## {page}: {'OK' if not problems else f'{len(problems)} problem(s)'}"
              + (f", {len(notes)} to check by eye" if notes else "")
              + (f" ({counted} quotations/steps compared with the source)" if (source or a.fetch) else ""))
        for p in problems:
            print(f"  ✗ {p}")
        for n in notes:
            print(f"  ? {n}")
        if not a.quiet:
            for ref, cite, sentences in checklist:
                print(f"  [ ] [^{ref}] {cite}")
                for s in sentences[:4]:
                    print(f"        ← {s[:160]}")
        failed += bool(problems)
    print(f"\n{len(a.pages) - failed} of {len(a.pages)} pages passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
