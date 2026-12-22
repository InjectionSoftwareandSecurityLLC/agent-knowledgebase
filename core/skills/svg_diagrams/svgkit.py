#!/usr/bin/env python3
"""General-purpose SVG diagram toolkit: dark rounded panels, optional light paper
insets, crisp glowing strokes, arrows, numbered badges, and cross-platform preview rendering.

Library:
  fig = Figure(w, h, title, desc)          # title/desc become <title>/<desc> for screen readers
  fig.add(line(...), poly(...), rect(...), circle(...), path(...), text(...), arrow(...), number(...))
  fig.save(path)
  point_label(pt, centre, s)               # place a label cleanly outside a vertex
  stroke_path(points, order, col)          # draw an ordered polyline with numbered starts and arrows
  check(svg_path, outdir)                  # render to PNG for visual inspection (cross-platform)

Pair with `layout_check.py FILE.svg` to catch label collisions, overlaps, and clipping.
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

# ------------------------------------------------------------ default theme
PANEL, EDGE = "#0b0f1a", "#22324a"
TEXT, MUTED = "#d6dfeb", "#8d9ab0"
ACCENT, ACCENT2 = "#00e5ff", "#ff2bd6"
PAPER, INK, INK_MUTED = "#f2efe6", "#000000", "#5a5650"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SANS = "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
SERIF = "Georgia, 'Times New Roman', serif"


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


class Figure:
    def __init__(self, w, h, title, desc="", panel=True, paper=False, margin=24):
        """paper=True adds a light PAPER inset inside the dark frame (use glow=False on paper)."""
        self.w, self.h, self.title, self.desc = w, h, title, desc
        self.parts, self.panel = [], panel
        if paper:
            self.parts.append(globals()["paper"](margin, margin, w - 2 * margin, h - 2 * margin))

    def add(self, *parts):
        self.parts.extend(p for p in parts if p)
        return self

    def svg(self):
        w, h = self.w, self.h
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-labelledby="t d">\n<title id="t">{esc(self.title)}</title>\n'
            f'<desc id="d">{esc(self.desc)}</desc>\n<defs>\n'
            f'<filter id="glow" filterUnits="userSpaceOnUse" x="0" y="0" width="{w}" height="{h}">'
            f'<feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/>'
            f'<feMergeNode in="SourceGraphic"/></feMerge></filter>\n</defs>\n'
        )
        frame = (
            f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16" fill="{PANEL}" '
            f'stroke="{EDGE}" stroke-width="2"/>\n'
        ) if self.panel else ""
        return head + frame + "\n".join(self.parts) + "\n</svg>\n"

    def save(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.svg())
        return path


# --------------------------------------------------------------- primitives

def paper(x, y, w, h, rx=10):
    """Light paper inset inside a dark frame for high-contrast ink diagrams."""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{PAPER}"/>'


def _g(glow):
    return ' filter="url(#glow)"' if glow else ""


def line(x1, y1, x2, y2, col=ACCENT, w=3, dash=None, glow=True):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{col}" '
        f'stroke-width="{w}" stroke-linecap="round"{d}{_g(glow)}/>'
    )


def rect(x, y, w, h, col=ACCENT, sw=2, fill="none", rx=8, dash=None, glow=False):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
        f'fill="{fill}" stroke="{col}" stroke-width="{sw}"{d}{_g(glow)}/>'
    )


def poly(pts, col=ACCENT, w=3, fill="none", close=True, dash=None, glow=True):
    p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    d = f' stroke-dasharray="{dash}"' if dash else ""
    tag = "polygon" if close else "polyline"
    return (
        f'<{tag} points="{p}" fill="{fill}" stroke="{col}" stroke-width="{w}" '
        f'stroke-linejoin="round" stroke-linecap="round"{d}{_g(glow)}/>'
    )


def circle(cx, cy, r, col=ACCENT, w=2.5, fill="none", dash=None, glow=True):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{col}" '
        f'stroke-width="{w}"{d}{_g(glow)}/>'
    )


def path(d, col=ACCENT, w=2.5, fill="none", glow=False):
    return f'<path d="{d}" fill="{fill}" stroke="{col}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"{_g(glow)}/>'


def text(x, y, s, size=14, col=TEXT, anchor="middle", weight="normal", font=MONO, italic=False):
    st = ' font-style="italic"' if italic else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" fill="{col}" font-family="{font}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}" dominant-baseline="central"{st}>{esc(s)}</text>'
    )


def arrow(x1, y1, x2, y2, col=ACCENT2, w=2.2, head=9, glow=True):
    ang = math.atan2(y2 - y1, x2 - x1)
    a1, a2 = ang + 2.55, ang - 2.55
    p1 = (x2 + head * math.cos(a1), y2 + head * math.sin(a1))
    p2 = (x2 + head * math.cos(a2), y2 + head * math.sin(a2))
    return (
        line(x1, y1, x2, y2, col=col, w=w, glow=glow) + "\n"
        + poly([(x2, y2), p1, p2], col=col, w=1.2, fill=col, close=True, glow=glow)
    )


def number(cx, cy, n, col=ACCENT2, r=11):
    return (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{PANEL}" stroke="{col}" stroke-width="2"/>\n'
        + text(cx, cy, str(n), size=12, col=col, weight="bold")
    )


def point_label(pt, centre, s, offset=24, size=14, col=TEXT, font=MONO):
    dx, dy = pt[0] - centre[0], pt[1] - centre[1]
    L = math.hypot(dx, dy) or 1.0
    return text(pt[0] + dx / L * offset, pt[1] + dy / L * offset, s, size=size, col=col, font=font)


def stroke_path(points, order, col=ACCENT, arrow_col=ACCENT2, w=3, glow=True):
    """Draw an ordered sequence of strokes with numbered start badges and direction arrows."""
    out = []
    for idx, (a, b) in enumerate(order, 1):
        p1, p2 = points[a], points[b]
        out.append(line(p1[0], p1[1], p2[0], p2[1], col=col, w=w, glow=glow))
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        out.append(arrow(mx - dx / L * 12 + nx * 12, my - dy / L * 12 + ny * 12,
                         mx + dx / L * 12 + nx * 12, my + dy / L * 12 + ny * 12,
                         col=arrow_col, w=1.8, head=7, glow=False))
        if idx == 1:
            out.append(number(p1[0] + nx * 18, p1[1] + ny * 18, idx, col=arrow_col))
    return "\n".join(out)


def check(svg_path, outdir, size=1000):
    """Render an SVG to PNG for visual inspection (cross-platform: rsvg-convert, resvg, cairosvg, or macOS qlmanage)."""
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(svg_path))[0]
    out_png = os.path.join(outdir, f"{stem}.png")
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-w", str(size), svg_path, "-o", out_png], check=True)
        return out_png
    if shutil.which("resvg"):
        subprocess.run(["resvg", "--width", str(size), svg_path, out_png], check=True)
        return out_png
    try:
        import cairosvg
        cairosvg.svg2png(url=svg_path, write_to=out_png, output_width=size)
        return out_png
    except ImportError:
        pass
    if sys.platform == "darwin" and shutil.which("qlmanage"):
        txt = open(svg_path, encoding="utf-8").read()
        m = re.search(r'viewBox="0 0 (\d+) (\d+)"', txt)
        with tempfile.TemporaryDirectory() as tmp:
            src = svg_path
            if m and m.group(1) != m.group(2):
                w, h = int(m.group(1)), int(m.group(2))
                s = max(w, h)
                padded = txt.replace(f'viewBox="0 0 {w} {h}"', f'viewBox="0 0 {s} {s}"', 1)
                padded = padded.replace(f'width="{w}" height="{h}"', f'width="{s}" height="{s}"', 1)
                src = os.path.join(tmp, os.path.basename(svg_path))
                open(src, "w", encoding="utf-8").write(padded)
            subprocess.run(["qlmanage", "-t", "-s", str(size), "-o", outdir, src], capture_output=True, check=True)
            ql_out = os.path.join(outdir, os.path.basename(src) + ".png")
            if os.path.exists(ql_out) and ql_out != out_png:
                os.replace(ql_out, out_png)
        return out_png
    raise RuntimeError("No SVG renderer found (install rsvg-convert, resvg, or cairosvg)")
