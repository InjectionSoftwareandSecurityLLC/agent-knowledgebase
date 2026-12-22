#!/usr/bin/env python3
"""Pull verbatim passages out of a book safely.

Implements the extraction rules in core/conventions/sources.md ("Extracting
from a source"). Text dumps go in the session's scratchpad, never the
repository, and are deleted when the articles are written.

Command line:
  extract.py dump BOOK.pdf OUT.txt          text of every page, with ====PAGE n==== markers
  extract.py find OUT.txt "phrase" [...]    every occurrence of each phrase, with its page
  extract.py toc OUT.txt                    lines that look like a table of contents (dot leaders)
  extract.py images BOOK.pdf OUTDIR PAGE... the images embedded on those pages

As a library (from the same folder, or with it on sys.path):
  t = load("OUT.txt")
  chunk = passage(t, "first words", "words after the end", pages=(113, 117))
  steps(chunk)  /  prose(chunk)

Needs pypdf (core/skills/write_wiki/requirements.txt). Page numbers here are
PDF page numbers: check them against the printed page numbers before citing.
"""
import re
import sys

PAGE_RE = re.compile(r"^====PAGE (\d+)====$", re.M)
LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}
TOC_RE = re.compile(r"\.{6,}\s*\d+\s*$|(?:\.\s){5,}")
CHARS_PER_PAGE = 4000  # generous; a passage longer than its page span allows is an overrun


class ExtractError(Exception):
    pass


# ----------------------------------------------------------------- dumping

def _quiet():
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # font warnings on every page otherwise


def dump(pdf, out):
    import pypdf
    _quiet()
    r = pypdf.PdfReader(pdf)
    with open(out, "w", encoding="utf-8") as f:
        for i, p in enumerate(r.pages, 1):
            f.write(f"\n====PAGE {i}====\n{p.extract_text() or ''}")
    return len(r.pages)


def images(pdf, outdir, pages):
    import pypdf
    _quiet()
    r = pypdf.PdfReader(pdf)
    written = []
    for n in pages:
        for k, im in enumerate(r.pages[n - 1].images):
            ext = im.name.rsplit(".", 1)[-1] if "." in im.name else "png"
            fn = f"{outdir}/p{n}_{k}.{ext}"
            with open(fn, "wb") as f:
                f.write(im.data)
            written.append(fn)
    return written


# ----------------------------------------------------------------- reading

def load(path):
    t = open(path, encoding="utf-8").read()
    for a, b in LIGATURES.items():
        t = t.replace(a, b)
    return t


def page_at(t, index):
    """The PDF page an index in the dump falls on."""
    last = 0
    for m in PAGE_RE.finditer(t):
        if m.start() > index:
            break
        last = int(m.group(1))
    return last


def page_span(t, pages):
    """(start, end) indexes of a page range in the dump."""
    a, b = pages
    ms = {int(m.group(1)): m for m in PAGE_RE.finditer(t)}
    if a not in ms:
        raise ExtractError(f"page {a} isn't in the dump")
    end = ms[b + 1].start() if b + 1 in ms else len(t)
    return ms[a].start(), end


def find(t, phrase):
    """Every (page, index) where phrase occurs."""
    return [(page_at(t, m.start()), m.start()) for m in re.finditer(re.escape(phrase), t)]


def passage(t, start, end, pages, include_end=False, max_chars=None):
    """The text from `start` up to `end`, searched only within `pages` (first, last).

    Refuses, rather than guessing, when:
      - `start` occurs anywhere but exactly once in the page range (a table of
        contents, a running header or a later recap can repeat it);
      - `end` doesn't follow it in the range;
      - the result is longer than the page range could hold;
      - the result looks like a table of contents.
    """
    lo, hi = page_span(t, pages)
    region = t[lo:hi]
    hits = [m.start() for m in re.finditer(re.escape(start), region)]
    if len(hits) != 1:
        where = [page_at(t, lo + h) for h in hits]
        raise ExtractError(f"start {start!r} occurs {len(hits)} times in pages {pages} (pages {where}); "
                           "make it longer or narrow the pages")
    i = hits[0]
    j = region.find(end, i + len(start))
    if j < 0:
        raise ExtractError(f"end {end!r} not found after the start within pages {pages}")
    if include_end:
        j += len(end)
    chunk = region[i:j]
    limit = max_chars or CHARS_PER_PAGE * (pages[1] - pages[0] + 1)
    if len(chunk) > limit:
        raise ExtractError(f"passage is {len(chunk)} characters, more than pages {pages} can hold ({limit}); "
                           "check the start and end")
    if len(TOC_RE.findall(chunk)) >= 3:
        raise ExtractError("passage looks like a table of contents (dot leaders); check the start")
    return chunk


def toc_lines(t):
    return [(page_at(t, m.start()), m.group(0).strip()) for m in re.finditer(r"^.*$", t, re.M)
            if TOC_RE.search(m.group(0))]


# ----------------------------------------------------------------- cleaning

def _keep(s, drop):
    return not (PAGE_RE.match(s) or re.fullmatch(r"\d{1,3}", s) or s in drop)


def join(lines):
    """Join wrapped lines; a line ending in '-' or a dash continues without a space."""
    out = ""
    for s in (x.strip() for x in lines):
        if not s:
            continue
        if not out:
            out = s
        elif out.endswith(("-", "—")) or s.startswith(("—", ",", ".", ";", ":", ")", "’")):
            out += s
        else:
            out += " " + s
    return re.sub(r"\s+", " ", out).strip()


def prose(chunk, drop=()):
    """A passage as one paragraph, page markers and bare page numbers removed."""
    return join(s for s in (x.strip() for x in chunk.split("\n")) if _keep(s, set(drop)))


def steps(chunk, drop=(), number_alone=False, first=1, allow_lead=False):
    """Numbered steps as [(n, text)].

    number_alone=False: "12. Text…" or "12.Text…" starts a line.
    number_alone=True:  "12." stands on its own line and the text follows.
    A number only starts a step if it's the next one in sequence, so numbers
    inside the text don't split it. Bullets ("•") become indented sub-items.
    Refuses text before the first number (a passage that starts mid-step would
    lose its first step) and a first step other than `first` (None to skip).
    """
    drop = set(drop)
    items, cur, before = [], None, []
    for raw in chunk.split("\n"):
        s = raw.strip()
        if not _keep(s, drop):
            continue
        m = re.fullmatch(r"(\d{1,3})\.", s) if number_alone else re.match(r"^(\d{1,3})\.\s?(\S.*)$", s)
        if m and (cur is None or int(m.group(1)) == cur[0] + 1):
            if cur:
                items.append(cur)
            cur = [int(m.group(1)), [] if number_alone else [m.group(2)]]
        elif cur is not None:
            cur[1].append(raw)
        elif s:
            before.append(s)
    if before and not allow_lead:
        raise ExtractError(f"text before the first step number ({before[0][:60]!r}): start the passage at the "
                           "step's number, or pass allow_lead=True if it's an introduction")
    if items and first is not None and items[0][0] != first:
        raise ExtractError(f"steps start at {items[0][0]}, expected {first}")
    if cur:
        items.append(cur)
    out = []
    for n, lines in items:
        parts, buf = [], []
        for ln in lines:
            if ln.strip().startswith("•"):
                parts.append(buf)
                buf = [ln.strip()[1:]]
            else:
                buf.append(ln)
        parts.append(buf)
        head = join(parts[0])
        subs = [join(p) for p in parts[1:] if join(p)]
        out.append((n, head + "".join("\n    - " + x for x in subs)))
    if out and [n for n, _ in out] != list(range(out[0][0], out[0][0] + len(out))):
        raise ExtractError("step numbers aren't consecutive; check the passage")
    return out


# ----------------------------------------------------------------- command line

def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[1]
    if cmd == "dump" and len(argv) == 4:
        print(f"{dump(argv[2], argv[3])} pages written to {argv[3]}")
    elif cmd == "find" and len(argv) >= 4:
        t = load(argv[2])
        for ph in argv[3:]:
            hits = find(t, ph)
            print(f"{ph!r}: {len(hits)} on pages {[p for p, _ in hits]}")
    elif cmd == "toc" and len(argv) == 3:
        for page, line in toc_lines(load(argv[2])):
            print(f"p{page}: {line}")
    elif cmd == "images" and len(argv) >= 5:
        for fn in images(argv[2], argv[3], [int(x) for x in argv[4:]]):
            print(fn)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
