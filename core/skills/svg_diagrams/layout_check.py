"""Find layout faults in figure SVGs: labels that collide, labels on a stroke, arrows or stroke numbers
touching the figure, and anything cut off by the frame (maintainer's review, 2026-12-08).

    layout_check.py FILE.svg [...] [--clear N] [--quiet]

Prints one line per fault and a count per file; exit status 1 if any fault.
  ✗ LABEL/LABEL   two labels overlap
  ✗ LABEL/STROKE  a label sits on or crowds a line of the figure (its box within --clear px, default 4)
  ✗ MARK/STROKE   an arrow, arrowhead or stroke-number badge (the ACCENT2 magenta) touches the figure
  ✗ CLIPPED       a label runs outside the frame
Text boxes are estimated from font size and character count, so treat a fault within a pixel or two as
"look at it", not proof; render with svgkit.check() and look. Labels deliberately inside a filled shape
(a number in a sphere) are not faults: only strokes count. Pure Python, no dependencies.
"""
import math
import re
import sys
import xml.etree.ElementTree as ET

NS = "{http://www.w3.org/2000/svg}"
MARK = "#ff2bd6"  # svgkit.ACCENT2: arrows and stroke numbers
FRAME_FILLS = {"#0b0f1a", "#f2efe6"}  # svgkit.PANEL, svgkit.PAPER


# ------------------------------------------------------------------ affine
def mul(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3],
            a[1] * b[2] + a[3] * b[3], a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


I = (1, 0, 0, 1, 0, 0)


def parse_tf(s):
    m = I
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s or ""):
        v = [float(x) for x in re.split(r"[\s,]+", args.strip()) if x]
        if name == "translate":
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate":
            a = math.radians(v[0])
            c, s_ = math.cos(a), math.sin(a)
            t = (c, s_, -s_, c, 0, 0)
            if len(v) == 3:
                t = mul(mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        elif name == "matrix":
            t = tuple(v)
        else:
            continue
        m = mul(m, t)
    return m


def ap(m, p):
    return (m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5])


def scale_of(m):
    return math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1


# ---------------------------------------------------------------- geometry
def seg_dist(p, q, a, b):
    """Shortest distance between segments pq and ab."""
    if seg_cross(p, q, a, b):
        return 0.0
    return min(pt_seg(p, a, b), pt_seg(q, a, b), pt_seg(a, p, q), pt_seg(b, p, q))


def pt_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def seg_cross(p, q, a, b):
    def o(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])
    d1, d2, d3, d4 = o(a, b, p), o(a, b, q), o(p, q, a), o(p, q, b)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def inside(pt, poly):
    x, y, c = pt[0], pt[1], False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1:
            c = not c
    return c


def edges(poly):
    return [(poly[i - 1], poly[i]) for i in range(len(poly))]


def poly_seg_dist(poly, a, b):
    if inside(a, poly) or inside(b, poly):
        return 0.0
    return min(seg_dist(p, q, a, b) for p, q in edges(poly))


def poly_poly_overlap(P, Q, tol=1.0):
    if any(inside(p, Q) for p in P) or any(inside(q, P) for q in Q):
        return True
    return any(seg_dist(p, q, a, b) < tol for p, q in edges(P) for a, b in edges(Q))


# ------------------------------------------------------------------- text
def char_w(ch, family):
    o = ord(ch)
    if 0xFE00 <= o <= 0xFE0F:
        return 0.0  # variation selectors (text or emoji form) draw nothing
    if 0x2600 <= o <= 0x27BF or 0x1F700 <= o <= 0x1F77F or 0x2295 <= o <= 0x22A1:
        return 0.9  # astrological, alchemical and other symbols
    if 0x0590 <= o <= 0x05FF:
        return 0.62
    if "monospace" in family:
        return 0.6
    if ch in "il.,:;'|!":
        return 0.3
    return 0.55


def text_box(el, m):
    s = "".join(el.itertext())
    if not s.strip():
        return None, s
    size = float(re.sub(r"[^\d.]", "", el.get("font-size", "16")) or 16)
    fam = el.get("font-family", "")
    w = sum(char_w(c, fam) for c in s) * size
    h = size * 0.78
    x, y = float(el.get("x", 0)), float(el.get("y", 0))
    anc = el.get("text-anchor", "start")
    x0 = x - w / 2 if anc == "middle" else (x - w if anc == "end" else x)
    db = el.get("dominant-baseline", "")
    yc = y if db in ("middle", "central") else y - size * 0.33
    corners = [(x0, yc - h / 2), (x0 + w, yc - h / 2), (x0 + w, yc + h / 2), (x0, yc + h / 2)]
    m = mul(m, parse_tf(el.get("transform")))
    return [ap(m, c) for c in corners], s


# ------------------------------------------------------------------ shapes
def arc_pts(p, q, rx, ry, rot, large, sweep, n=16):
    """Points along an SVG elliptical arc from p to q (endpoint parametrisation, SVG spec F.6.5)."""
    if rx == 0 or ry == 0 or p == q:
        return [q]
    rx, ry, phi = abs(rx), abs(ry), math.radians(rot)
    c, s = math.cos(phi), math.sin(phi)
    dx, dy = (p[0] - q[0]) / 2, (p[1] - q[1]) / 2
    x1, y1 = c * dx + s * dy, -s * dx + c * dy
    lam = x1 * x1 / (rx * rx) + y1 * y1 / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num_ = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    k = math.sqrt(max(0, num_ / (rx * rx * y1 * y1 + ry * ry * x1 * x1)))
    if bool(large) == bool(sweep):
        k = -k
    cx1, cy1 = k * rx * y1 / ry, -k * ry * x1 / rx
    cx, cy = c * cx1 - s * cy1 + (p[0] + q[0]) / 2, s * cx1 + c * cy1 + (p[1] + q[1]) / 2
    a1 = math.atan2((y1 - cy1) / ry, (x1 - cx1) / rx)
    a2 = math.atan2((-y1 - cy1) / ry, (-x1 - cx1) / rx)
    da = a2 - a1
    if sweep and da < 0:
        da += 2 * math.pi
    elif not sweep and da > 0:
        da -= 2 * math.pi
    out = []
    for i in range(1, n + 1):
        a = a1 + da * i / n
        out.append((cx + rx * math.cos(a) * c - ry * math.sin(a) * s, cy + rx * math.cos(a) * s + ry * math.sin(a) * c))
    return out


def path_pts(d):
    toks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d*\.?\d+(?:e-?\d+)?", d)
    subs, cur, pos, start, cmd, i = [], [], (0.0, 0.0), (0.0, 0.0), "M", 0

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v
    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                cur.append(start)
                pos = start
                continue
        rel = cmd.islower()
        c = cmd.upper()
        bx, by = pos if rel else (0.0, 0.0)
        if c == "M":
            if len(cur) > 1:
                subs.append(cur)
            pos = (bx + num(), by + num())
            cur, start = [pos], pos
            cmd = "l" if rel else "L"
        elif c == "L":
            pos = (bx + num(), by + num()); cur.append(pos)
        elif c == "H":
            pos = ((bx if rel else 0) + num(), pos[1]); cur.append(pos)
        elif c == "V":
            pos = (pos[0], (by if rel else 0) + num()); cur.append(pos)
        elif c in "CSQT":
            n = {"C": 3, "S": 2, "Q": 2, "T": 1}[c]
            pts = [(bx + num(), by + num()) for _ in range(n)]
            ctrl = [pos] + pts
            for k in range(1, 9):
                t = k / 8
                pts_ = ctrl
                while len(pts_) > 1:
                    pts_ = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(pts_, pts_[1:])]
                cur.append(pts_[0])
            pos = pts[-1]
        elif c == "A":
            rx, ry, rot, large, sweep = num(), num(), num(), num(), num()
            end = (bx + num(), by + num())
            cur.extend(arc_pts(pos, end, rx, ry, rot, large, sweep))
            pos = end
        else:
            i += 1
    if len(cur) > 1:
        subs.append(cur)
    return subs


def walk(el, m, out, vb):
    tag = el.tag.replace(NS, "")
    if tag in ("defs", "title", "desc", "filter", "clipPath", "mask", "symbol"):
        return
    m = mul(m, parse_tf(el.get("transform"))) if tag != "text" else m
    stroke = (el.get("stroke") or "none").lower()
    fill = (el.get("fill") or ("#000" if tag in ("polygon", "path", "circle", "rect", "ellipse") else "none")).lower()
    sw = float(el.get("stroke-width", 1) or 1) * scale_of(m)
    f = lambda k: float(el.get(k, 0) or 0)
    segs, closed = [], None
    if tag == "text":
        box, s = text_box(el, m)
        if box:
            out["text"].append((box, s.strip()))
        return
    if tag == "line":
        segs = [(ap(m, (f("x1"), f("y1"))), ap(m, (f("x2"), f("y2"))))]
    elif tag in ("polyline", "polygon"):
        nums = [float(v) for v in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", el.get("points", ""))]
        pts = [ap(m, (nums[k], nums[k + 1])) for k in range(0, len(nums) - 1, 2)]
        segs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if tag == "polygon" and pts else [])
        if tag == "polygon":
            closed = pts
    elif tag in ("circle", "ellipse"):
        rx = f("r") if tag == "circle" else f("rx")
        ry = f("r") if tag == "circle" else f("ry")
        pts = [ap(m, (f("cx") + rx * math.cos(2 * math.pi * k / 48), f("cy") + ry * math.sin(2 * math.pi * k / 48)))
               for k in range(48)]
        segs, closed = list(zip(pts, pts[1:] + pts[:1])), pts
    elif tag == "rect":
        x, y, w, h = f("x"), f("y"), f("width"), f("height")
        if fill in FRAME_FILLS and (w >= vb[2] * 0.5 or h >= vb[3] * 0.5):
            out["frames"].append((x, y, w, h))
        else:
            pts = [ap(m, p) for p in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
            segs, closed = list(zip(pts, pts[1:] + pts[:1])), pts
    elif tag == "path":
        for sub in path_pts(el.get("d", "")):
            pts = [ap(m, p) for p in sub]
            segs += list(zip(pts, pts[1:]))
    is_mark = MARK in (stroke, fill)
    if segs and stroke != "none":
        out["mark" if is_mark else "stroke"].append((segs, sw, tag))
    elif closed and fill not in ("none", "transparent") and is_mark:  # arrowheads
        out["mark"].append((list(zip(closed, closed[1:] + closed[:1])), 0, "arrowhead"))
    for ch in el:
        walk(ch, m, out, vb)


def check_file(path, clear=4.0):
    root = ET.parse(path).getroot()
    vb = [float(v) for v in (root.get("viewBox") or "0 0 0 0").split()]
    out = {"text": [], "stroke": [], "mark": [], "frames": []}
    for ch in root:
        walk(ch, I, out, vb)
    faults = []
    T = out["text"]
    for i in range(len(T)):
        for j in range(i + 1, len(T)):
            if poly_poly_overlap(T[i][0], T[j][0], 0.5):
                faults.append(("LABEL/LABEL", f"'{T[i][1][:24]}' overlaps '{T[j][1][:24]}'"))
    for box, s in T:
        best = None
        for segs, sw, tag in out["stroke"]:
            for a, b in segs:
                d = poly_seg_dist(box, a, b) - sw / 2
                if d < clear and (best is None or d < best[0]):
                    best = (d, tag)
        if best:
            faults.append(("LABEL/STROKE", f"'{s[:24]}' {'on' if best[0] <= 0 else f'{best[0]:.1f}px from'} a {best[1]}"))
        x0, y0 = min(p[0] for p in box), min(p[1] for p in box)
        x1, y1 = max(p[0] for p in box), max(p[1] for p in box)
        if vb[2] and (x0 < vb[0] + 2 or y0 < vb[1] + 2 or x1 > vb[0] + vb[2] - 2 or y1 > vb[1] + vb[3] - 2):
            faults.append(("CLIPPED", f"'{s[:24]}' runs outside the frame"))
    for msegs, msw, mtag in out["mark"]:
        best = None
        for segs, sw, tag in out["stroke"]:
            for a, b in segs:
                for p, q in msegs:
                    d = seg_dist(p, q, a, b) - sw / 2 - msw / 2
                    if d < clear + 1 and (best is None or d < best[0]):
                        best = (d, tag)
        if best:
            c = msegs[0][0]
            faults.append(("MARK/STROKE", f"{mtag} at ({c[0]:.0f},{c[1]:.0f}) {'touches' if best[0] <= 0 else f'is {best[0]:.1f}px from'} a {best[1]}"))
    return faults


def main(argv):
    clear, quiet, files = 4.0, False, []
    it = iter(argv)
    for a in it:
        if a == "--clear":
            clear = float(next(it))
        elif a == "--quiet":
            quiet = True
        else:
            files.append(a)
    total = 0
    for p in files:
        fs = check_file(p, clear)
        total += len(fs)
        if fs or not quiet:
            print(f"{p}: {len(fs)} fault(s)")
        for k, msg in fs:
            print(f"  ✗ {k}  {msg}")
    print(f"{len(files)} file(s), {total} fault(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
