---
name: read_pdf
description: >
  Read a book from PDF accurately: prepare it once (text dump, printed-page
  map, font-aware lines, symbol census), repair the scan without guessing,
  check symbols against page images, and crop figures. Use before extracting
  verbatim text, rituals or figures from any PDF, and when briefing agents
  who will.
sensitivity: public
wiki:
  - ../../../wiki/engineering/tooling/reading_pdfs.md
external: []
---

# Read a PDF

**Use this when:** text, procedures or figures are to be taken from a PDF. Verbatim extraction itself follows [write_wiki](../write_wiki/SKILL.md) and [sources](../../conventions/sources.md#extracting-from-a-source); this skill is how to get clean, correctly paged text out of the PDF first.

## Tools (this folder; cross-platform: `pypdf` + `pypdfium2`/`pymupdf`/`pdftoppm` + `Pillow`, with macOS `sips` fallback)
- `extract.py dump BOOK.pdf OUT.txt` ([write_wiki](../write_wiki/extract.py)): text with `====PAGE n====` markers; `find`, `toc`, `passage()`, `steps()`.
- [`pdftools.py`](pdftools.py): `find DUMP "phrase"` (where a quote or claim is in the book, with its printed page: use it to verify and cite, instead of writing a search script); `pagemap DUMP` (printed page per PDF page, as offset runs, plus misprinted heads); `census DUMP` (pages whose symbols the text layer garbled); `lines BOOK.pdf A B` (every line with style I/B/R, size, x, y, fonts); `render` (page PNGs); `crop --needle "words"` (a high-resolution crop around a line, placed by its real coordinates); `ink IMAGE.png [--map 80] [--row Y] [--col X]` (where the ink is, in pixels: bounding box, shapes with area, box and centre, dark runs, a text map; use it to measure a figure or symbol before tracing, never hand-parse an image).
- [`textclean.py`](textclean.py): `normalize_glyphs`, `join_lines` (hyphen-aware), `defrag` (split words), `strip_heads`, `apply_fixes` (each fix must match exactly once), and a `Ledger` that writes the Source section's list of corrections; `textclean.py fixes RULES.json` edits files the same way.
- [`cite_review.py`](../research/cite_review.py): pages, folders or `@LIST`, against the dump.

## Rules
- **Prepare each book once, before anyone extracts** (and give agents the outputs): dump, `pagemap`, `census`, `toc`. Every agent that prepared its own wasted 15–30 calls.
- **Know which kind of book it is**; the work differs:

| Kind | Signs | What works |
|---|---|---|
| Clean e-book | census nearly empty; no folios, or printed = PDF | anchors over the dump; no repair; cite chapters if there are no printed pages |
| E-book with image titles | headings missing from the dump | split on footer lines or the TOC; rebuild paragraphs from `lines` (x indent = step, y gap = paragraph) |
| E-text compilation | words split by spaces ("tha t"), cp1252 controls, footnotes mid-text | `normalize_glyphs` + `defrag`; strip footnote digits only with a review list |
| OCR'd print scan | census full; running heads, `<106>` paragraph numbers, 0 for O | `lines` styles (italic = direction, roman = speech, size < 9 = footnote); per-page exact-once fixes; images for every symbol |

- **Fonts before heuristics.** On a scan with an OCR layer, `lines` still gives the italic and the footnote size. The two agents who skipped it wrote speech/direction guessers and took 4–9 calls per page.
- **Symbols never come from the text layer.** Math operators, technical symbols, Greek/non-Latin characters, and table cells often get garbled by OCR: read the page image (`crop` at 3000–4000 px) and mark truly unreadable characters `[illegible]`, never guess.
- **Look-alike characters:** ∆ (increment), Ω (ohm), µ (micro) inside Greek or technical text should use the proper Unicode character (Δ, Ω, μ).
- **Tracing figures from a PDF page:** render/crop the region with `pdftools.py`, then hand the PNG to [`trace_image`](../trace_image/SKILL.md) (for raster-to-SVG tracing) or [`svg_diagrams`](../svg_diagrams/SKILL.md) (for clean vector redraws).
- **Page numbers drift.** One PDF had three offsets (−19, −18, −17) and a misprinted head; cite the printed page from the `pagemap` run that covers it, and spot-check one page image.
- **Every correction goes in the ledger** and from there into the page's Source section; corrections are expected ✗ in the citation review, so say what they are.
- **Fixes fail loudly.** A fix that matches 0 or 2+ times is an error, never skipped (`apply_fixes`).

## Pitfalls (each seen in the run)
- Hyphen at a line end: rejoin only if the joined word is a word ("Mys-teries"), keep it if both halves are words ("self-control"); a dictionary can still be wrong ("Para-dies"), so check the ledger.
- Drop caps arrive as a separate letter, or vanish ("houghtforms"): restore from the image.
- Footnote digits stripped by regex take real numbers with them (the year 1582): review every strip.
- Running heads with changing numbers survive exact-repeat stripping: give `strip_heads` a pattern.
- Figure captions leak into the text ("Figure 11."), and image captions become "steps": drop them, and check the steps of figure-heavy pages.
- Nested numbered lists get flattened by a sequential step parser; anchors break across lines: match whitespace-tolerantly and require one match.
- A source's own unclosed quotation mark throws the citation review's quote pairing for the rest of the page: note it, don't "fix" the source.
- Wholly italic lines are skipped by the citation review: check italic rubrics against the image yourself.

## Steps
1. `extract.py dump`, then `pdftools.py pagemap` and `census` (and `extract.py toc`). Note the book kind and the offset runs in the progress file.
2. If the census lists symbol pages: plan one image pass (crops) and record the readings as fixes, before writing pages, not as markers afterwards.
3. Extract by script from the dump: anchors → `lines` where structure needs fonts → `textclean` → page writer. Re-runnable generators, plan in files.
4. Put the ledger's note in each Source section; run `cite_review.py` on every page; explain each ✗ by cause.
5. Delete the dumps and page images when the pages are written ([sources](../../conventions/sources.md#extracting-from-a-source)).

## Decisions
- If the census is empty and the page map is flat → treat it as a clean e-book; skip images.
- If a passage can't be split reliably by fonts or anchors → read the page image and write that page's fixes by hand.
- If a reading is uncertain after the image → `[illegible]` or a question for the maintainer, never a guess.
