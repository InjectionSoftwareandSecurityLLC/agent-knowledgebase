---
name: trace_image
description: >
  Trace a raster image (scan, logo, schematic, glyph, or cropped diagram) into
  measured connected components and clean SVG path data using pure-Python
  contour tracing. Use when converting a bitmap figure into vector paths or
  measuring ink regions before redrawing.
sensitivity: public
wiki: []
external: []
---

# Trace an Image

**Use this when:** you need to measure ink bounding boxes / connected components in a raster image (PNG, BMP, JPEG) or convert a clean monochrome scan/graphic into simplified SVG `<path d="...">` geometry.

## Tool
- [`trace.py`](trace.py) — cross-platform (uses `Pillow` on Windows/Linux/macOS, with automatic macOS `sips` fallback if Pillow isn't installed):
  - `load(path, rotate=None) -> Img` (8-bit greyscale image)
  - `Img.sub(x0, y0, x1, y1)` — crop to a pixel sub-rectangle
  - `Img.mask(thr=140)` — threshold ink (`grey < thr`)
  - `Mask.components()` — 8-connected components `(area, x0, y0, x1, y1, pixels)`
  - `Mask.only(pixels)` / `Mask.bbox()` — isolate selected components and measure bounds
  - `trace(mask, eps=0.9, min_area=0)` — extract outer/hole boundary loops and RDP-simplify
  - `path_d(polys, fn=..., smooth=True, nd=4)` — emit quadratic-smoothed SVG path `d`

## Rules
- **Measure first, trace second.** Inspect component areas and bounding boxes to drop speckles (`min_area`) and isolate the target shape before emitting paths.
- **Tune threshold (`thr`) to the scan.** Clean high-contrast scans work around `140`; faint ink needs `170–200`; noisy paper needs `100–120`.
- **Keep simplification (`eps`) proportional to resolution.** `0.8–1.2` px preserves curves on 500–1500 px crops; larger `eps` reduces node count for simple geometric shapes.
- **Pair with [`svg_diagrams`](../svg_diagrams/SKILL.md)** when embedding traced paths inside a styled SVG diagram and checking layout.

## Steps
1. Load the image with `trace.load(path)` and threshold with `img.mask(thr)`.
2. Inspect `mask.components()` sorted by area to pick the target components (excluding noise or page borders).
3. Run `trace.trace(mask.only(selected), eps=0.9, min_area=20)`.
4. Map pixel coordinates into your target SVG viewBox with `trace.path_d(polys, fn=...)` and inspect the rendered SVG.

## Decisions
- If the source is geometric (boxes, arrows, graphs, circuits) → draw it cleanly with [`svg_diagrams`](../svg_diagrams/SKILL.md) primitives instead of tracing pixels.
- If the source is organic or irregular (logos, handwriting, scanned artwork) → trace with `trace.py` and verify visually.
- If unsure → grill the maintainer.
