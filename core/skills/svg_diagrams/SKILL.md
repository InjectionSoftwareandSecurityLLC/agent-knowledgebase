---
name: svg_diagrams
description: >
  Generate clean, accessible, theme-consistent SVG diagrams (architecture,
  network topology, attack paths, data flows, state machines) from Python,
  render previews cross-platform, and verify zero label collisions or clipping.
  Use when a wiki article or doc needs a custom vector diagram.
sensitivity: public
wiki:
  - ../../../wiki/engineering/tooling/svg_figures_from_python.md
external: []
---

# SVG Diagrams

**Use this when:** a technical article, runbook, or README needs a clean vector diagram that Mermaid cannot lay out reliably (layered architecture, network zones, memory layouts, custom geometry).

## Tools (this folder)
- [`svgkit.py`](svgkit.py): `Figure`, `paper`, `line`, `rect`, `poly`, `circle`, `path`, `text`, `arrow`, `number`, `point_label`, `stroke_path`, and cross-platform `check(svg_path, outdir)` (`rsvg-convert`, `resvg`, `cairosvg`, or macOS `qlmanage`).
- [`layout_check.py`](layout_check.py): `layout_check.py FILE.svg [...] [--clear N]` — flags `LABEL/LABEL` collisions, `LABEL/STROKE` overlaps, `MARK/STROKE` collisions, and `CLIPPED` labels outside the frame. Pure Python, zero dependencies.

## Rules
- **No scripts, event handlers, or remote hrefs** in SVGs — keep them pure static vector markup.
- **Always include `<title>` and `<desc>`** (`Figure` adds them automatically for accessibility).
- **Use `filterUnits="userSpaceOnUse"` on glow filters** so horizontal/vertical strokes never vanish (`Figure` handles this).
- **Run `layout_check.py` and visually inspect** (`svgkit.check()`) before committing any diagram.
- **Keep generator scripts reproducible** if a diagram is complex enough that edits should regenerate it cleanly.

## Steps
1. Sketch the coordinate grid (width, height, margins, node boxes, label clearance) before coding.
2. Build the SVG with `svgkit.Figure(...)` and save to the article's `assets/` folder.
3. Run `python3 core/skills/svg_diagrams/layout_check.py <file.svg>` and fix any collisions or clipping.
4. Render a preview with `svgkit.check(<file.svg>, <tmp_dir>)`, inspect it, and delete temporary preview PNGs when done.

## Decisions
- If Mermaid renders the diagram cleanly (simple sequence/flowchart) → use Mermaid instead of hand-coded SVG.
- If converting a raster image/logo into vector paths → use [`trace_image`](../trace_image/SKILL.md) first, then embed the path in `svgkit.Figure`.
- If unsure → grill the maintainer.
