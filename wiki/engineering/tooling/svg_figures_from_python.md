---
title: Drawing Diagrams as Hand-Written SVG
summary: How the knowledge base draws its figures as SVG written directly from Python, with small geometry helpers, rendering checks through Quick Look, letters of non-Unicode scripts stored as paths, and a raster tracer in pure Python.
sensitivity: public
skills:
  - ../../../core/skills/svg_diagrams/SKILL.md
external: []
last_verified: 2026-12-07
---

# Drawing Diagrams as Hand-Written SVG

> **In short:** SVG is plain text, so a short Python module can write a figure directly: a frame, lines, polygons, arrows and labels, placed by a few geometry helpers. Each figure is rendered to a PNG with macOS Quick Look and compared with the original by eye. Letters of scripts that Unicode doesn't encode are traced once from a printed alphabet table into SVG paths, using a tracer written in plain Python, and reused everywhere.

Many of the wiki's pages depend on figures: the order in which a shape is drawn, the layout of a room, a seal ringed with letters. Scans of old books are often hard to read, so the figures are redrawn in one consistent style and checked against the originals. This article explains the toolkit that does it and the choices behind it.

## Why write SVG by hand

An SVG file is a text document of shapes. Writing it directly from Python, with string formatting and no drawing library, has several advantages here:

- **Nothing to install.** The module needs only the Python standard library.[^svgkit]
- **Exact geometry.** Every point is computed, so a pentagram's points are truly 72° apart and two figures of the same shape match.
- **Reviewable.** A figure is a small text file whose changes show up line by line in version control.
- **Accessible.** Each figure gets a `<title>` and `<desc>`. The `<title>` element "provides an accessible, short-text description" of the graphic and is usually shown as a tooltip.[^mdn-title]

## The frame and its building blocks

A `Figure` holds a width, a height, a title and a description, and a list of parts. When saved, it writes the SVG header, a filter for a soft glow, and a dark rounded panel, then the parts.[^svgkit] The parts are small functions that return SVG strings: `line`, `poly` (a polygon or open polyline), `circle`, `text`, `arrow` (a line with a triangular head, and optionally feathers at the tail) and `number` (a stroke-order number in a small ring).

Two kinds of colour are kept apart. The **frame** (panel, labels, arrows and numbers) always uses the site's theme. The **subject** (a pentagram, a sphere, a letter) takes the colours its own source gives, passed in by the caller; the module's few built-in palettes each state where their colours come from.[^svgkit] Where black in a source carries meaning, it is drawn as true black on a light "paper" inset inside the dark frame, rather than being turned into the frame's light text colour.[^svgkit]

### A glow that doesn't eat straight lines

The glow is an SVG filter (a Gaussian blur merged under the original shape). By default a filter's region is measured against the shape's own bounding box (`filterUnits="objectBoundingBox"`).[^mdn-filterunits] The SVG specification warns that this keyword "should not be used when the geometry of the applicable element has no width or no height, such as the case of a horizontal or vertical line", because stroke width is ignored in the bounding box; in that case "the given effect … will be ignored".[^svg-bbox] In practice, perfectly horizontal and vertical strokes disappeared from the first figures. The fix is to declare the filter region in user space (`filterUnits="userSpaceOnUse"`) covering the whole canvas, which `Figure` always does.[^svgkit]

## Geometry helpers

The helpers encode shapes that recur:[^svgkit]

| Helper | What it gives |
|---|---|
| `pent_points` | Five points of a pentagram, clockwise from the top (or from the bottom, for an inverted one) |
| `hex_triangles` | The two triangles of a hexagram, apex first |
| `stroke_path` | A shape drawn in a given order, with an arrow beside each stroke and the starting point numbered 1 |
| `ring_text` | Letters spaced evenly round a circle, each turned to follow it |
| `tree_of_life` | A ten-sphere diagram with its connecting paths, from a fixed grid |
| `quarters` | Labels at the four compass points, with the plan's orientation stated |

`stroke_path` shows the kind of detail these helpers carry. An arrow centred on each stroke of a star crosses the other strokes and can't be read. So each arrow runs beside its stroke, offset a little to one side, over the first part of the stroke near its start; if that would put it on the inside of the figure, it is moved to the other side.[^svgkit]

## Checking the result: rendering with Quick Look

A figure is only right when it matches the original, and that needs eyes on a picture. macOS ships `qlmanage`, the Quick Look management tool; `qlmanage -t` "displays the Quick Look generated thumbnails" for files, and its help lists options to set the thumbnail's size and write the result to a folder.[^qlmanage] That turns any SVG into an image with no extra software.

Quick Look's thumbnails are square, and tall figures came out cropped. The checking function therefore pads the figure's `viewBox` to a square (centring the drawing) in a temporary copy before rendering it.[^svgkit] The rendered image is then viewed beside a high-resolution crop of the original page, and the figure is adjusted until the drawing order, arrows, letters and colours agree.[^skill]

## Letters Unicode doesn't have

Hebrew and Greek are ordinary Unicode text, drawn with a font that has them. Some scripts that appear in the figures, such as the Theban and Enochian alphabets, have no Unicode characters at all,[^unicode] so no font can be relied on to draw them, and a figure that used a private font would break wherever that font was missing.

The solution is to draw each letter as a filled SVG **path**, traced once from a printed alphabet table and stored in a Python module.[^alphabets] Each letter is kept in a box of 1,000 units, with a typical letter spanning 0 to 1,000 vertically and centred on (500, 500), together with its width relative to that height. Three functions use them:

- `glyph` places one letter: it translates the path so the letter is centred on a point, rotates it if asked, and scales it to the requested size.
- `word` lays out a row of letters from their widths, left to right or right to left.
- `ring` spaces letters round a circle with the same arithmetic as `ring_text`, so traced letters and Unicode letters can share a design.

Every set of letters names its source table and page, so a caption can say exactly which alphabet a figure uses.[^alphabets] Because the paths are filled with the `evenodd` rule, an inner outline becomes a hole: a point is inside the shape when a ray from it crosses an odd number of path segments.[^mdn-fillrule]

## Tracing a printed letter in pure Python

The traced paths were produced from 3,000-pixel-plus crops of the alphabet tables[^alphabets] by a small tracer that, like the rest of the toolkit, uses no imaging library.[^trace] Its steps:

1. **Read the pixels.** `sips` converts the PNG crop to an uncompressed BMP, whose header and rows are simple enough to unpack with Python's `struct` module; each pixel becomes one grey value.
2. **Separate ink from paper** with a brightness threshold.
3. **Find the letters.** Connected groups of ink pixels (touching in any of eight directions) are collected by a flood fill; groups that overlap horizontally are merged into one letter, and specks below a minimum size are dropped.
4. **Trace the outlines.** Every edge between an ink pixel and a paper pixel becomes a short directed segment, oriented so the ink is always on the same side. Chained end to end, the segments form closed loops: one round the outside of each stroke, and one round each hole.
5. **Smooth and simplify.** The loops are staircases of pixel edges. Taking the midpoint of each edge softens the steps, and the Ramer–Douglas–Peucker method then drops points that lie within a small tolerance of a straight line between their neighbours; Douglas and Peucker introduced it for reducing "the number of points required to represent the line".[^douglas-peucker]
6. **Write curves.** The simplified points become quadratic Bézier curves: each point acts as the control point of a `Q` command running between the midpoints on either side, and `Z` closes the loop.[^mdn-d]

The result is one to five kilobytes of path data per letter, which scales to any size without pixelation.

## Pairing figures with their originals

Each redrawn figure appears on its page with the original crop directly beneath it, folded away, and both carry captions that start in a fixed way ("Recreation…", "Original…"). A small script reads every page, pairs each recreation with the original that follows it by those captions, and builds a review table, keeping any ticks and notes already made when it is rebuilt.[^review-page] Figures whose image contradicts the source's own text are captioned as critical and listed first.[^review-page]

## Safety

An SVG document can contain scripts: the SVG `<script>` element "allows you to add scripts to an SVG document".[^mdn-script] Figures here are generated without scripts, event handlers or remote links, and the knowledge base's merge check rejects any SVG that contains them.[^skill]

## Further reading

- MDN, *SVG: Scalable Vector Graphics*: the elements and attributes used here, with examples.
- Douglas and Peucker (1973): the original description of the line-simplification method.
- [Reading Books from PDFs](reading_pdfs.md): how the original figures are cropped.

## References

[^svgkit]: This knowledge base, `svgkit.py` (not included in this export): `Figure`, the primitives, the geometry helpers, `check()`, and the module's notes.
[^alphabets]: This knowledge base, `alphabets.py` (not included in this export): module notes, `SOURCES`, `glyph()`, `word()` and `ring()`.
[^review-page]: This knowledge base, `review_page.py` (not included in this export).
[^skill]: This knowledge base, *Make Figures* (not included in this export) (skill), "Rules" and "Steps".
[^trace]: `trace.py` (not included in this export), the tracer used to build `alphabets.py` on 2026-12-07.
[^mdn-title]: MDN Web Docs, *&lt;title&gt;* (SVG element). https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Element/title (accessed 2026-12-07).
[^mdn-filterunits]: MDN Web Docs, *filterUnits*. https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Attribute/filterUnits (accessed 2026-12-07).
[^svg-bbox]: W3C, *Scalable Vector Graphics (SVG) 1.1 (Second Edition)*, §7.11 "Object bounding box units". https://www.w3.org/TR/SVG11/coords.html (accessed 2026-12-07).
[^qlmanage]: Apple, `qlmanage(1)` manual page, macOS, and `qlmanage -h` for the `-s` (thumbnail size) and `-o` (output folder) options (read 2026-12-07).
[^unicode]: Checked 2026-12-07 by searching every character name in the Unicode Character Database, version 16.0.0 (as shipped in Python's `unicodedata` module), for "THEBAN" and "ENOCHIAN": no character has either.
[^mdn-fillrule]: MDN Web Docs, *fill-rule*, "evenodd". https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Attribute/fill-rule (accessed 2026-12-07).
[^douglas-peucker]: David H. Douglas and Thomas K. Peucker, "Algorithms for the Reduction of the Number of Points Required to Represent a Digitized Line or Its Caricature", *Cartographica* 10, no. 2 (December 1973): 112–122, abstract. https://doi.org/10.3138/FM57-6770-U75U-7727 (metadata accessed 2026-12-07).
[^mdn-d]: MDN Web Docs, *d* (SVG attribute), path commands `Q` and `Z`. https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Attribute/d (accessed 2026-12-07).
[^mdn-script]: MDN Web Docs, *&lt;script&gt;* (SVG element). https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Element/script (accessed 2026-12-07).
