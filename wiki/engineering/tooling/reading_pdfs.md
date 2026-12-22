---
title: Reading Books from PDFs
summary: How to get accurate text, printed page numbers and figures out of PDFs with nothing more than pypdf and the tools built into macOS, and why each step is done the way it is.
sensitivity: public
skills:
  - ../../../core/skills/read_pdf/SKILL.md
  - ../../../core/skills/write_wiki/SKILL.md
external: []
last_verified: 2026-12-07
---

# Reading Books from PDFs

> **In short:** A PDF records where to print things, not what the text means, so text taken from it needs checking. A light toolkit (pypdf plus macOS's `sips`) can still do the job well: dump every page's text once, work out which printed page number each PDF page carries, list the pages whose symbols the text layer has probably garbled, use font information to tell headings, directions and footnotes apart, and crop high-resolution page images wherever the text can't be trusted.

Quoting a book accurately means quoting the right words from the right page. Both are harder than they look in a PDF: the text can come out with missing spaces, broken words and garbled symbols, and the page number the PDF viewer shows is often not the number printed on the page. This article explains how the knowledge base's PDF tools deal with each problem, and why they stay small.

## Why PDF text needs care

The pypdf documentation puts the root of the problem plainly: "The PDF file format is all about producing the desired visual result for printing. It was not created for parsing the content."[^pypdf-text] A PDF has no semantic layer, its text is "absolutely positioned", and that "makes it very hard to guarantee correct whitespaces".[^pypdf-text] Some PDFs hold an image of each page instead of its text, and pypdf "will also never be able to extract text from images"; a scanned book is readable only through the OCR text layer someone added to it.[^pypdf-text]

In practice the books met so far fall into four kinds, and the work differs for each:[^skill]

| Kind | Typical signs | What works |
|---|---|---|
| Clean e-book | Symbols come through; printed and PDF page numbers agree, or there are none | Take passages straight from the text dump |
| E-book with headings set as images | Headings missing from the text | Split on footer lines or the table of contents; rebuild paragraphs from line positions |
| E-text compilation | Words split by stray spaces ("tha t"), odd control characters, footnotes mid-text | Normalize characters and rejoin split words, with every change logged |
| OCR'd print scan | Running heads, paragraph numbers and misread symbols throughout | Use font styles to separate speech, directions and footnotes; check every symbol against the page image |

## Dump once, then work from the dump

The first step is a plain text dump of the whole book, with a marker line (`====PAGE n====`) before each page.[^extract] Everything else reads the dump, not the PDF, so a book is parsed once and every later search is fast and repeatable. Quotations are taken by anchors, not by eye: a passage runs from a start phrase to an end phrase within a stated page range, and the extractor refuses rather than guesses when the start phrase occurs more than once in that range (tables of contents and running heads repeat headings), when the result is longer than the pages could hold, or when it looks like a table of contents.[^extract] Numbered steps must start at step 1, so a passage that begins mid-list is caught before a step is lost.[^extract]

## Printed page numbers: the page map

Citations name the page printed in the book, and that usually differs from the PDF's own page count because of covers, front matter and inserted plates. A PDF may carry page labels that name each page as the book does (pypdf reads them as `page_labels`, "a list of labels for the pages in this document").[^pypdf-reader] Where a file has none, or they don't match the print, the numbers have to be read from the pages themselves.

The page map does that from the dump. For each page it looks for a bare number, or a number at the start or end of a short line, among the first and last two lines of text, where folios and running heads sit, and records the difference between the PDF page and that number. It then smooths these readings into **runs**: stretches of pages that share one offset, so that printed page = PDF page − offset. A lone reading that disagrees with the pages around it is reported as an anomaly (a misprinted running head, or a number that isn't a folio) instead of starting a new run.[^pdftools]

The offset can change inside one book; one book in the collection has three runs. So a citation uses the run that covers its own pages, and one page image is checked by eye to confirm it.[^skill]

## Finding garbled symbols before they spread

Text layers handle ordinary words far better than symbols. A **census** scans every page of the dump for patterns that usually mean trouble: grade signs like `5°=6°` read as `@ = 6`, a cross printed as `!`, stray control characters from old Windows encodings, private-use characters, Greek and Hebrew, look-alike signs (the increment sign ∆, the ohm sign Ω and the micro sign µ standing in for Greek letters), planetary glyphs, and the replacement character.[^pdftools] The result is a list of pages to check against images, made once per book before any page is written, so the checking can be done in one pass.

## Fonts tell structure apart

pypdf can hand each piece of text to a "visitor" function along with its position matrices, "full font dictionary" and font size.[^pypdf-text] From these the toolkit rebuilds every printed line with its position, its largest font size, its font names, and a style: italic, bold or roman, decided by which style covers most of the line's characters.[^pdftools]

This matters because many books mark structure with type alone. In a ritual text, italic lines are often directions and roman lines are words to be spoken; footnotes are set smaller. Even a scanned book usually keeps these styles in its OCR layer, so reading them is more reliable than guessing from wording, and much cheaper.[^skill]

## Repairing text without guessing

Repairs are deliberately strict:[^textclean]

- **Character normalization** replaces typographic ligatures (ﬁ, ﬂ), stray Windows-1252 control codes and soft hyphens, and swaps look-alike signs inside Greek words for the real Greek letters.
- **Line joining** removes a hyphen at the end of a line only when the joined word is in a dictionary and the two halves aren't both words, so "Mys-teries" becomes "Mysteries" while "self-control" keeps its hyphen.
- **Rejoining split words** ("tha t" → "that") happens only when neither half is a word and the join is.
- **Each fix must match exactly once.** A correction that matches nothing, or matches twice, raises an error listing every rule that failed, so a wrong guess never passes silently.
- **A ledger records every change,** and produces a sentence for the page's source note, so a reader can see exactly what was corrected.

Symbols are never taken from the text layer at all: they are read from page images, and anything still unreadable is marked as illegible rather than filled in.[^skill]

## Page images and crops without an imaging library

The toolkit avoids Pillow, PyMuPDF and `pdftotext`. Instead it uses pypdf to copy a single page into its own small PDF, and macOS's built-in `sips`, the "scriptable image processing system", to render it to PNG at a chosen size and to crop it.[^pdftools][^sips] For body text about 1,400 pixels is enough; Greek, Hebrew and small glyphs need 3,000 to 4,000.[^pdftools]

A crop can be placed by a box (fractions of the page height) or, better, by a **needle**: a few words from a line on that page. The crop then runs from a set distance above that line to a set distance below it, using the line's real coordinates from the font pass, so it frames the right figure even when the page layout is unknown. The needle must match exactly one line.[^pdftools] One trap is worth knowing: `sips` takes the crop size as height then width (`--cropToHeightWidth pixelsH pixelsW`), and the offset as y then x, which is easy to swap.[^sips] A second trap only shows at the edges. Tested on 2026-12-17 (sips-316), an offset of `0 0` cropped the centre of the image instead of its top-left corner, and an offset with x = 0 whose crop reached the bottom edge returned the image uncropped. The toolkit therefore adds a 1-pixel white border before cropping, so no offset is zero and no crop touches an edge.[^pdftools] Once a page image exists, `ink` measures it: the ink's bounding box, each connected shape's area, box and centre, the dark runs along chosen rows or columns, and a coarse text map. An agent tracing a symbol can then read coordinates instead of estimating them by eye.[^pdftools]

## Why so few dependencies

Every extra library is one more thing to install, pin and keep working on each machine that uses the knowledge base. pypdf is "a free and open source pure-python PDF library",[^pypdf-home] and `sips` ships with macOS, so the whole toolkit runs from the knowledge base's own small virtual environment.[^pdftools] The cost is that rendering depends on macOS; on another system the image functions would need a replacement, while the text, page-map and census functions would work unchanged.

## Further reading

- pypdf documentation, *Extract Text from a PDF*: the visitor interface, and a clear account of why extraction is hard.
- [Python Virtual Environments](../languages/python/python_virtual_environments.md): the isolated environment these tools run in.
- [Drawing Diagrams as Hand-Written SVG](svg_figures_from_python.md): what happens to the figures once they're cropped.

## References

[^pypdf-text]: pypdf documentation, *Extract Text from a PDF*, sections "Using a visitor" and "Why Text Extraction is hard". https://pypdf.readthedocs.io/en/stable/user/extract-text.html (accessed 2026-12-07).
[^pypdf-home]: pypdf documentation, home page. https://pypdf.readthedocs.io/en/stable/ (accessed 2026-12-07).
[^pypdf-reader]: pypdf documentation, *The PdfReader Class*, `page_labels`. https://pypdf.readthedocs.io/en/stable/modules/PdfReader.html (accessed 2026-12-07).
[^extract]: This knowledge base, [`core/skills/write_wiki/extract.py`](../../../core/skills/write_wiki/extract.py): `dump()`, `passage()` and `steps()`.
[^pdftools]: This knowledge base, [`core/skills/read_pdf/pdftools.py`](../../../core/skills/read_pdf/pdftools.py): `pagemap()`, `census()`, `lines()`, `render()`, `crop()` (with `_sips_crop()` and its note on the edge offsets, tested 2026-12-17) and `ink()`, with the module's notes.
[^textclean]: This knowledge base, [`core/skills/read_pdf/textclean.py`](../../../core/skills/read_pdf/textclean.py): `normalize_glyphs()`, `join_lines()`, `defrag()`, `apply_fixes()` and `Ledger`.
[^skill]: This knowledge base, [*Read a PDF*](../../../core/skills/read_pdf/SKILL.md) (skill), "Rules" and "Pitfalls", recording what was learned reading fifteen books on 2026-12-07.
[^sips]: Apple, `sips(1)` manual page, macOS: description and the `--cropToHeightWidth`, `--cropOffset` and `--resampleHeightWidthMax` options (read 2026-12-07).
