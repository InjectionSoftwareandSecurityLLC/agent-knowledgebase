#!/usr/bin/env python3
"""Look at a PDF the way a careful reader would: lines with their fonts,
the printed page numbers, the pages whose symbols the text layer garbles,
and page images (whole or cropped) to check them against.

Only needs pypdf and macOS `sips` (Pillow, PyMuPDF and pdftotext are not
installed; don't reach for them). Text dumps come from
core/skills/write_wiki/extract.py (`dump`), with ====PAGE n==== markers.

Command line:
  pdftools.py lines BOOK.pdf FIRST LAST [OUT.jsonl]  one JSON record per printed line:
                                                     page, x, y, size, style (I/B/R/?), font, text
  pdftools.py pagemap DUMP.txt                       printed page number of each PDF page, as offset runs
  pdftools.py census DUMP.txt [FIRST LAST]           pages whose text layer probably garbled symbols
  pdftools.py find DUMP.txt "PHRASE" [--max 10]      where a phrase is: PDF page, printed page, context.
                                                     Matching ignores case, line breaks, hyphenation and
                                                     curly-vs-straight quotes; use it to verify a quote or
                                                     a claim and to get its locator
  pdftools.py render BOOK.pdf OUTDIR PAGE... [--width 1400]
  pdftools.py crop BOOK.pdf PAGE OUT.png --needle "words on the line" [--above 40] [--below 220] [--width 3000]
  pdftools.py crop BOOK.pdf PAGE OUT.png --box TOP BOTTOM [--left L --right R]   (fractions of the page, 0-1, from the top-left)
  pdftools.py ink IMAGE.png [--thr 140] [--top 15] [--map 80] [--row Y ...] [--col X ...]
                                                     where the ink is in a render or crop, in pixels: its bounding
                                                     box, the largest shapes (area, box, centre), an ASCII map
                                                     of the ink box, and dark runs along given rows or columns.
                                                     For tracing a figure or symbol: measure, don't eyeball.
                                                     Reads the PNG with make_figures/trace.py (sips, no Pillow)

As a library: from pdftools import lines, pagemap, census, find, render, crop, ink

Run it as `.venv/bin/python -I core/skills/read_pdf/pdftools.py ...`. To import it
from a script run with -I, put `sys.path.insert(0, "<this folder>")` first.
"""
import json
import logging
import os
import re
import subprocess
import sys
import tempfile

logging.getLogger("pypdf").setLevel(logging.ERROR)
PAGE_RE = re.compile(r"\n?====PAGE (\d+)====\n")


def _reader(pdf, _cache={}):
    import pypdf
    if pdf not in _cache:
        _cache[pdf] = pypdf.PdfReader(pdf)
    return _cache[pdf]


# ------------------------------------------------------------------ lines

def lines(pdf, page):
    """The printed lines of a PDF page (1-based) with font facts.

    style: I italic, B bold, R roman, ? no font (an image or empty run).
    size: the largest font size on the line, in points (footnotes are usually < 9).
    x, y: start of the line in PDF points; y grows upward from the page bottom.
    fonts: every font name on the line, so a symbol font (Helvetica runs in a
    serif book, a Symbol or Hebrew font) can be spotted.

    In a scanned book with an OCR layer the fonts still mark italic stage
    directions, roman speech and small footnotes: use them before inventing
    heuristics (the run that ignored them spent 4-9 tool calls per page)."""
    segs = []

    def visit(text, cm, tm, fd, fs):
        font = str(fd.get("/BaseFont")) if fd else ""
        size = fs * tm[0] if tm[0] else fs
        segs.append((font, round(abs(size), 1), round(tm[4]), round(tm[5]), text))

    _reader(pdf).pages[page - 1].extract_text(visitor_text=visit)
    out, cur = [], None
    for font, size, x, y, text in segs:
        parts = text.split("\n")
        for k, part in enumerate(parts):
            if part:
                if cur is None:
                    cur = {"page": page, "x": x, "y": y, "runs": []}
                cur["runs"].append((font, size, part))
            if k < len(parts) - 1 and cur is not None:
                out.append(cur)
                cur = None
    if cur:
        out.append(cur)
    for L in out:
        L["text"] = "".join(r[2] for r in L["runs"])
        weighted = {}
        for font, size, part in L["runs"]:
            n = len(part.strip())
            if not n:
                continue
            st = "I" if re.search(r"Italic|Oblique|-It\b", font) else "B" if "Bold" in font else "R"
            weighted[st] = weighted.get(st, 0) + n
        L["style"] = max(weighted, key=weighted.get) if weighted else "?"
        L["size"] = max((r[1] for r in L["runs"] if r[2].strip()), default=0)
        L["fonts"] = sorted({r[0] for r in L["runs"] if r[0]})
        del L["runs"]
    return out


def page_size(pdf, page):
    box = _reader(pdf).pages[page - 1].mediabox
    return float(box.left), float(box.bottom), float(box.width), float(box.height)


# ---------------------------------------------------------------- pagemap

def _pages(dump_text):
    parts = PAGE_RE.split(dump_text)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts), 2)}


def pagemap(dump_text):
    """Printed page number for each PDF page, read from numbers at the top or
    bottom edge of the page text, then smoothed into runs of one offset.

    Returns (runs, anomalies): runs = [(first_pdf, last_pdf, offset)] where
    printed = pdf - offset; anomalies = [(pdf, printed_read, expected)] for
    edges that disagree with their run (a misprinted running head, or a
    number that isn't a folio). The offset can drift inside one book (the
    Golden Dawn PDF has three), so check the run that covers your pages."""
    reads = {}
    for n, text in _pages(dump_text).items():
        ls = [l.strip() for l in text.strip().split("\n") if l.strip()]
        cands = []
        for l in ls[:2] + ls[-2:]:
            m = re.fullmatch(r"(\d{1,4})|(\d{1,4})\s+\D.{0,60}|.{0,60}\D\s+(\d{1,4})", l)
            if m:
                cands.append(int(next(g for g in m.groups() if g)))
        offs = [n - c for c in cands if 0 <= n - c < 200]
        if offs:
            reads[n] = (n - offs[0], offs[0])
    runs, anomalies = [], []
    keys = sorted(reads)
    i = 0
    while i < len(keys):
        off = reads[keys[i]][1]
        j = i
        while j + 1 < len(keys):
            nxt = reads[keys[j + 1]][1]
            if nxt == off:
                j += 1
                continue
            ahead = [reads[k][1] for k in keys[j + 2:j + 5]]
            if ahead and ahead.count(off) >= 2:  # a lone stray reading inside a run
                anomalies.append((keys[j + 1], reads[keys[j + 1]][0], keys[j + 1] - off))
                j += 1
                continue
            break
        if j - i >= 2:
            runs.append((keys[i], keys[j], off))
        i = j + 1
    return runs, anomalies


# ----------------------------------------------------------------- find

def _norm(t):
    t = t.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    t = t.replace("\u00ad", "")
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)  # a word hyphenated across a line break
    return re.sub(r"\s+", " ", t).lower()


def printed_page(runs, pdf_page):
    """Printed page for a PDF page from pagemap's runs: (number, exact).
    exact is False when the page falls between runs (inferred from the nearest)."""
    for f_, l_, off in runs:
        if f_ <= pdf_page <= l_:
            return pdf_page - off, True
    near = min(runs, key=lambda r: min(abs(pdf_page - r[0]), abs(pdf_page - r[1])), default=None)
    return (pdf_page - near[2], False) if near else (None, False)


def find(dump_text, phrase, limit=10):
    """Every place the phrase occurs: [(pdf_page, printed, exact, context)]."""
    runs, _ = pagemap(dump_text)
    want, out = _norm(phrase), []
    for n, text in sorted(_pages(dump_text).items()):
        flat = _norm(text)
        i = flat.find(want)
        while i != -1 and len(out) < limit:
            pr, exact = printed_page(runs, n)
            out.append((n, pr, exact, flat[max(0, i - 60):i + len(want) + 60]))
            i = flat.find(want, i + 1)
    return out


# ----------------------------------------------------------------- census

CENSUS = [
    ("grade sign garbled", re.compile(r"(?<![\w°])[@0a8]\s?=\s?(?:\d|[A-Z])")),
    ("stray ! (a symbol font? ✠ crosses came out as !)", re.compile(r"(?:^|\s)\d?!(?=\s|\d|,|$)", re.M)),
    ("cp1252 control character", re.compile(r"[\x80-\x9f]")),
    ("private-use glyph", re.compile(r"[-]")),
    ("Greek", re.compile(r"[Ͱ-Ͽἀ-῿]")),
    ("Hebrew", re.compile(r"[֐-׿]")),
    ("lookalike sign (∆ Ω µ): use the Greek letter", re.compile(r"[∆Ωµ]")),
    ("astro/planet glyph", re.compile(r"[☉-♓☽☾]")),
    ("replacement or unknown", re.compile(r"[�□]")),
    ("[illegible] or ?", re.compile(r"\[illegible\]|\?\?")),
]


def census(dump_text, first=None, last=None):
    """Pages whose text layer probably holds garbled symbols: one image pass
    should settle all of them before any page is written (decide per book,
    not per agent). Returns {pdf_page: [(label, sample), ...]}."""
    hits = {}
    for n, text in _pages(dump_text).items():
        if (first and n < first) or (last and n > last):
            continue
        for label, rx in CENSUS:
            m = rx.search(text)
            if m:
                s = max(0, m.start() - 25)
                hits.setdefault(n, []).append((label, text[s:m.end() + 25].replace("\n", " ")))
    return hits


# ---------------------------------------------------------------- images

import shutil


def _one_page_pdf(pdf, page, path):
    import pypdf
    w = pypdf.PdfWriter()
    w.add_page(_reader(pdf).pages[page - 1])
    w.write(path)


def _sips(*args):
    r = subprocess.run(["sips", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr or r.stdout)
    return r.stdout


def _render_one_page(pdf, page, png, width, tmp):
    """Cross-platform single-page PDF -> PNG renderer (pypdfium2, PyMuPDF, pdftoppm, or macOS sips)."""
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(pdf)
        pg = doc[page - 1]
        pw, ph = pg.get_size()
        scale = width / max(pw, ph)
        bmp = pg.render(scale=scale)
        bmp.to_pil().save(png)
        doc.close()
        return
    except ImportError:
        pass
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(pdf)
        pg = doc[page - 1]
        scale = width / max(pg.rect.width, pg.rect.height)
        pg.get_pixmap(matrix=fitz.Matrix(scale, scale)).save(png)
        doc.close()
        return
    except ImportError:
        pass
    if shutil.which("pdftoppm"):
        prefix = os.path.join(tmp, f"ppm_{page}")
        subprocess.run(
            ["pdftoppm", "-png", "-singlefile", "-scale-to", str(width), "-f", str(page), "-l", str(page), pdf, prefix],
            check=True, capture_output=True,
        )
        os.replace(prefix + ".png", png)
        return
    if sys.platform == "darwin" and shutil.which("sips"):
        p = os.path.join(tmp, f"p{page}.pdf")
        _one_page_pdf(pdf, page, p)
        _sips("-s", "format", "png", "-Z", str(width), p, "--out", png)
        return
    raise RuntimeError(
        "No PDF renderer available on this platform. Install `pypdfium2`, `pymupdf`, or poppler (`pdftoppm`)."
    )


def render(pdf, pages, outdir, width=1400):
    """PNG of each page (longest side = width px). 1400 reads body text;
    use 3000-4000 for small glyphs, diagrams, or crop instead."""
    os.makedirs(outdir, exist_ok=True)
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for n in pages:
            png = os.path.join(outdir, f"p{n}.png")
            _render_one_page(pdf, n, png, width, tmp)
            out.append(png)
    return out


def _pixels(png):
    try:
        from PIL import Image
        with Image.open(png) as im:
            return im.size
    except ImportError:
        if sys.platform == "darwin" and shutil.which("sips"):
            o = _sips("-g", "pixelWidth", "-g", "pixelHeight", png)
            w = int(re.search(r"pixelWidth: (\d+)", o).group(1))
            h = int(re.search(r"pixelHeight: (\d+)", o).group(1))
            return w, h
        raise RuntimeError("Pillow is required to inspect/crop images on this platform (pip install Pillow)")


def _crop_image(src, out, cy, cx, ch, cw, W, H):
    """Cross-platform image crop: uses Pillow when installed, macOS sips otherwise."""
    ch, cw = min(ch, H - cy), min(cw, W - cx)
    try:
        from PIL import Image
        with Image.open(src) as im:
            im.crop((cx, cy, cx + cw, cy + ch)).save(out)
        return
    except ImportError:
        if sys.platform == "darwin" and shutil.which("sips"):
            _sips_crop(src, out, cy, cx, ch, cw, W, H)
            return
        raise RuntimeError("Pillow is required to crop images on this platform (pip install Pillow)")


def _sips_crop(src, out, cy, cx, ch, cw, W, H):
    """Crop src to ch x cw pixels from (cy, cx). `sips -c` misreads offsets at the
    edges (checked 2026-12-17, sips-316): `--cropOffset 0 0` crops the centre, and
    x = 0 with the crop reaching the bottom edge returns the image uncropped. So the
    image gets a 1 px white border first; every offset is then >= 1 and no crop
    touches an edge."""
    ch, cw = min(ch, H - cy), min(cw, W - cx)
    pad = out + ".pad.png"
    try:
        _sips("-p", str(H + 2), str(W + 2), "--padColor", "FFFFFF", src, "--out", pad)
        _sips("-c", str(ch), str(cw), "--cropOffset", str(cy + 1), str(cx + 1), pad, "--out", out)
    finally:
        if os.path.exists(pad):
            os.remove(pad)


def crop(pdf, page, out, needle=None, above=40, below=220, box=None, left=0.0, right=1.0, width=3000):
    """Crop part of a page at high resolution.

    needle: words from a line on the page; the crop runs from `above` points
    over that line to `below` points under it (PDF points; a body line is
    ~12-14 pt), found from the line's real coordinates, not guessed.
    box: (top, bottom) as fractions of the page height from the top.
    `sips -c` takes height, width, then --cropOffset y x: easy to swap
    (and misreads edge offsets: see _sips_crop)."""
    x0, y0, pw, ph = page_size(pdf, page)
    if needle:
        rx = re.compile(r"\s*".join(re.escape(c) for c in needle.replace(" ", "")))
        hit = [L for L in lines(pdf, page) if rx.search(L["text"].replace(" ", ""))]
        if len(hit) != 1:
            raise ValueError(f"needle {needle!r} matches {len(hit)} lines on page {page}")
        y = hit[0]["y"] - y0
        top, bottom = (ph - y - above) / ph, (ph - y + below) / ph
    elif box:
        top, bottom = box
    else:
        raise ValueError("give needle or box")
    top, bottom = max(0.0, top), min(1.0, bottom)
    with tempfile.TemporaryDirectory() as tmp:
        big = render(pdf, [page], tmp, width)[0]
        W, H = _pixels(big)
        cy, ch = int(top * H), max(1, int((bottom - top) * H))
        cx, cw = int(left * W), max(1, int((right - left) * W))
        _crop_image(big, out, cy, cx, ch, cw, W, H)
    return out


# -------------------------------------------------------------------- ink

def _runs(vals):
    """(start, end) pairs of consecutive truthy values; end exclusive."""
    out, start = [], None
    for i, v in enumerate(list(vals) + [0]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i)); start = None
    return out


def ink(png, thr=140, top=15, map_width=0, rows=(), cols=()):
    """Measure the ink in an image (a `render` or `crop`): a report as text.

    Pixels darker than `thr` (0-255 grey) are ink. Shapes are 8-connected
    components, largest first, with their area, box (x0,y0)-(x1,y1) and centre.
    `map_width` > 0 adds an ASCII map of the ink box ('#' ink, '.' paper),
    each cell the share of ink under it, with its scale. `rows`/`cols` list
    the dark runs crossing those pixel rows (y) or columns (x)."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for rel_dir in ("trace_image", "make_figures"):
        cand = os.path.join(base_dir, "..", rel_dir)
        if os.path.isfile(os.path.join(cand, "trace.py")):
            if cand not in sys.path:
                sys.path.insert(0, cand)
            break
    import trace as _trace
    if not os.path.isfile(png):
        raise FileNotFoundError(png)
    img = _trace.load(png)
    m = img.mask(thr)
    w, h = m.w, m.h
    out = [f"image {w}x{h} px, ink = grey < {thr}"]
    ys = [i // w for i in range(w * h) if m.m[i]]
    if not ys:
        return "\n".join(out + ["no ink (try a higher --thr)"])
    xs = [i % w for i in range(w * h) if m.m[i]]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    out.append(f"ink box ({x0},{y0})-({x1},{y1}), {x1 - x0}x{y1 - y0} px, {len(xs)} ink px")
    comps = sorted(m.components(), key=lambda c: -c[0])
    out.append(f"shapes: {len(comps)} (largest {min(top, len(comps))}: area, box, centre)")
    for a, cx0, cy0, cx1, cy1, _ in comps[:top]:
        out.append(f"  {a:>8}  ({cx0},{cy0})-({cx1},{cy1})  centre ({(cx0 + cx1) / 2:.1f},{(cy0 + cy1) / 2:.1f})")
    for y in rows:
        y = int(y)
        if 0 <= y < h:
            out.append(f"row y={y}: " + (" ".join(f"{a}-{b}" for a, b in _runs(m.m[y * w:(y + 1) * w])) or "no ink"))
    for x in cols:
        x = int(x)
        if 0 <= x < w:
            out.append(f"col x={x}: " + (" ".join(f"{a}-{b}" for a, b in _runs(m.m[x::w])) or "no ink"))
    if map_width:
        cell = max(1, -(-(x1 - x0) // map_width))
        cell_h = cell * 2  # terminal cells are about twice as tall as wide
        out.append(f"map of the ink box: 1 char = {cell}x{cell_h} px, top-left = ({x0},{y0})")
        for cy in range(y0, y1, cell_h):
            line = []
            for cx in range(x0, x1, cell):
                n = sum(m.m[yy * w + xx] for yy in range(cy, min(cy + cell_h, y1)) for xx in range(cx, min(cx + cell, x1)))
                frac = n / (cell * cell_h)
                line.append("#" if frac > 0.35 else "+" if frac > 0.1 else "." if frac == 0 else ",")
            out.append("".join(line).rstrip("."))
    return "\n".join(out)


# -------------------------------------------------------------------- cli

def _main(a):
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd = a[0]
    if cmd == "lines":
        pdf, first, last = a[1], int(a[2]), int(a[3])
        f = open(a[4], "w", encoding="utf-8") if len(a) > 4 else sys.stdout
        for n in range(first, last + 1):
            for L in lines(pdf, n):
                f.write(json.dumps(L, ensure_ascii=False) + "\n")
    elif cmd == "pagemap":
        runs, anomalies = pagemap(open(a[1], encoding="utf-8").read())
        for f_, l_, off in runs:
            print(f"PDF {f_}-{l_}: printed = PDF - {off}")
        for n, read, exp in anomalies:
            print(f"  anomaly: PDF {n} reads {read}, run expects {exp}")
    elif cmd == "find":
        lim = int(a[a.index("--max") + 1]) if "--max" in a else 10
        hits = find(open(a[1], encoding="utf-8").read(), a[2], lim)
        for n, pr, exact, ctx in hits:
            where = "front matter (roman pages?)" if pr is not None and pr < 1 else f"p. {pr if pr is not None else '?'}{'' if exact else ' (inferred)'}"
            print(f"PDF {n}\t{where}\t…{ctx}…")
        if not hits:
            sys.exit("not found (try a shorter phrase: the dump may split or garble it)")
    elif cmd == "census":
        rng = (int(a[2]), int(a[3])) if len(a) > 3 else (None, None)
        for n, hs in sorted(census(open(a[1], encoding="utf-8").read(), *rng).items()):
            for label, sample in hs:
                print(f"p{n}\t{label}\t{sample}")
    elif cmd == "render":
        w = 1400
        if "--width" in a:
            i = a.index("--width"); w = int(a[i + 1]); a = a[:i] + a[i + 2:]
        for p in render(a[1], [int(x) for x in a[3:]], a[2], w):
            print(p)
    elif cmd == "crop":
        pdf, page, out = a[1], int(a[2]), a[3]
        opt = {a[i]: a[i + 1] for i in range(4, len(a) - 1) if a[i].startswith("--") and a[i] != "--box"}
        box = None
        if "--box" in a:
            i = a.index("--box"); box = (float(a[i + 1]), float(a[i + 2]))
        print(crop(pdf, page, out, needle=opt.get("--needle"), above=float(opt.get("--above", 40)),
                   below=float(opt.get("--below", 220)), box=box, left=float(opt.get("--left", 0)),
                   right=float(opt.get("--right", 1)), width=int(opt.get("--width", 3000))))
    elif cmd == "ink":
        def opts(flag):
            return [a[i + 1] for i in range(len(a) - 1) if a[i] == flag]
        one = lambda f, d: (opts(f) or [d])[-1]
        print(ink(a[1], thr=int(one("--thr", 140)), top=int(one("--top", 15)), map_width=int(one("--map", 0)),
                  rows=opts("--row"), cols=opts("--col")))
    else:
        sys.exit(f"unknown command {cmd!r}; see --help")


if __name__ == "__main__":
    _main(sys.argv[1:])
