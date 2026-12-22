"""Cross-platform pure-Python raster tracing: turn a scanned figure or raster graphic into SVG paths.

Supports Pillow (Windows, Linux, macOS) with an automatic macOS `sips` fallback when Pillow is absent.

load(png)            -> Img (w, h, gray bytes)
Img.sub(x0,y0,x1,y1) -> Img
Img.mask(thr)        -> Mask (1 = ink)
Mask.components()    -> list of (area, x0, y0, x1, y1, pixels-set)  (8-connected)
Mask.only(pixels)    -> Mask with only those pixels
trace(mask, eps)     -> list of closed polygons (pixel-corner coordinates), outer and holes
path_d(polys, fn)    -> SVG path d (quadratic smoothing through edge midpoints), fn maps (x,y)
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile


class Img:
    def __init__(self, w, h, g):
        self.w, self.h, self.g = w, h, g

    def px(self, x, y):
        return self.g[y * self.w + x]

    def sub(self, x0, y0, x1, y1):
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(self.w, int(x1)), min(self.h, int(y1))
        w = x1 - x0
        rows = [self.g[(y * self.w + x0):(y * self.w + x0 + w)] for y in range(y0, y1)]
        return Img(w, y1 - y0, b"".join(rows))

    def mask(self, thr=140):
        return Mask(self.w, self.h, bytearray(1 if v < thr else 0 for v in self.g))


def _load_via_pillow(path, rotate=None):
    from PIL import Image
    im = Image.open(path)
    if rotate:
        im = im.rotate(-float(rotate), expand=True, fillcolor="white")
    if im.mode in ("RGBA", "LA") or ("transparency" in im.info):
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im.convert("RGBA"))
        im = bg.convert("L")
    else:
        im = im.convert("L")
    return Img(im.width, im.height, im.tobytes())


def _load_via_sips(path, rotate=None):
    with tempfile.TemporaryDirectory() as tmp:
        src = path
        if rotate:
            src = os.path.join(tmp, "r.png")
            subprocess.run(["sips", "-r", str(rotate), path, "--out", src], capture_output=True, check=True)
        bmp = os.path.join(tmp, "x.bmp")
        subprocess.run(["sips", "-s", "format", "bmp", src, "--out", bmp], capture_output=True, check=True)
        data = open(bmp, "rb").read()
    off = struct.unpack_from("<I", data, 10)[0]
    w, h = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    bottom_up = h > 0
    h = abs(h)
    bp = bpp // 8
    stride = (w * bp + 3) & ~3
    out = bytearray(w * h)
    for row in range(h):
        y = h - 1 - row if bottom_up else row
        base = off + row * stride
        line = data[base:base + w * bp]
        b = line[0::bp]; gg = line[1::bp]; r = line[2::bp]
        if bp == 4:
            a = line[3::bp]
            out[y * w:(y + 1) * w] = bytes(
                (255 - ((255 - (r[i] * 77 + gg[i] * 150 + b[i] * 29 >> 8)) * a[i] >> 8)) for i in range(w))
        else:
            out[y * w:(y + 1) * w] = bytes((r[i] * 77 + gg[i] * 150 + b[i] * 29) >> 8 for i in range(w))
    return Img(w, h, bytes(out))


def load(png, rotate=None):
    """Load an image file into an 8-bit greyscale Img (Pillow on all OSes, or macOS sips fallback)."""
    try:
        return _load_via_pillow(png, rotate=rotate)
    except ImportError:
        if sys.platform == "darwin" and shutil.which("sips"):
            return _load_via_sips(png, rotate=rotate)
        raise RuntimeError(
            "Pillow is required to load images on this platform (install with: pip install Pillow)"
        )


class Mask:
    def __init__(self, w, h, m):
        self.w, self.h, self.m = w, h, m

    def at(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h and self.m[y * self.w + x]

    def components(self):
        w, h, m = self.w, self.h, self.m
        seen = bytearray(w * h)
        comps = []
        for i in range(w * h):
            if m[i] and not seen[i]:
                stack, pix = [i], []
                seen[i] = 1
                while stack:
                    j = stack.pop()
                    pix.append(j)
                    y, x = divmod(j, w)
                    for dy in (-1, 0, 1):
                        yy = y + dy
                        if yy < 0 or yy >= h:
                            continue
                        for dx in (-1, 0, 1):
                            xx = x + dx
                            if 0 <= xx < w:
                                k = yy * w + xx
                                if m[k] and not seen[k]:
                                    seen[k] = 1
                                    stack.append(k)
                xs = [p % w for p in pix]; ys = [p // w for p in pix]
                comps.append((len(pix), min(xs), min(ys), max(xs) + 1, max(ys) + 1, pix))
        return comps

    def only(self, pixels):
        m = bytearray(self.w * self.h)
        for p in pixels:
            m[p] = 1
        return Mask(self.w, self.h, m)

    def bbox(self):
        xs, ys = [], []
        for i, v in enumerate(self.m):
            if v:
                ys.append(i // self.w); xs.append(i % self.w)
        return min(xs), min(ys), max(xs) + 1, max(ys) + 1


def trace(mask, eps=0.9, min_area=0):
    """Boundary loops between ink and paper, ink on the left. Returns simplified polygons."""
    w, h = mask.w, mask.h
    at = mask.at
    out = {}

    def add(p, q):
        out.setdefault(p, []).append(q)

    for y in range(h):
        for x in range(w):
            if not at(x, y):
                continue
            if not at(x, y - 1):
                add((x, y), (x + 1, y))
            if not at(x + 1, y):
                add((x + 1, y), (x + 1, y + 1))
            if not at(x, y + 1):
                add((x + 1, y + 1), (x, y + 1))
            if not at(x - 1, y):
                add((x, y + 1), (x, y))
    loops = []
    while out:
        s = next(iter(out))
        loop = [s]
        cur = s
        while True:
            nxt = out[cur]
            n = nxt.pop(0)
            if not nxt:
                del out[cur]
            cur = n
            if cur == s:
                break
            loop.append(cur)
        a = area(loop)
        if abs(a) >= min_area:
            loops.append(simplify(loop, eps))
    return loops


def area(p):
    return sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p))) / 2


def _rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    L = (dx * dx + dy * dy) ** 0.5 or 1e-9
    best, bi = -1, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * (pts[i][0] - x1) - dx * (pts[i][1] - y1)) / L
        if d > best:
            best, bi = d, i
    if best > eps:
        return _rdp(pts[:bi + 1], eps)[:-1] + _rdp(pts[bi:], eps)
    return [pts[0], pts[-1]]


def simplify(loop, eps):
    n = len(loop)
    mids = [((loop[i][0] + loop[(i + 1) % n][0]) / 2, (loop[i][1] + loop[(i + 1) % n][1]) / 2) for i in range(n)]
    far = max(range(len(mids)), key=lambda i: (mids[i][0] - mids[0][0]) ** 2 + (mids[i][1] - mids[0][1]) ** 2)
    a = _rdp(mids[:far + 1], eps)
    b = _rdp(mids[far:] + [mids[0]], eps)
    return a[:-1] + b[:-1]


def path_d(polys, fn=lambda x, y: (x, y), smooth=True, nd=4):
    f = f"{{:.{nd}f}}"
    parts = []
    for p in polys:
        q = [fn(x, y) for x, y in p]
        n = len(q)
        if n < 3:
            continue
        if not smooth:
            parts.append("M" + " L".join(f"{f.format(x)} {f.format(y)}" for x, y in q) + "Z")
            continue
        m = [((q[i][0] + q[(i + 1) % n][0]) / 2, (q[i][1] + q[(i + 1) % n][1]) / 2) for i in range(n)]
        s = f"M{f.format(m[-1][0])} {f.format(m[-1][1])}"
        for i in range(n):
            s += f"Q{f.format(q[i][0])} {f.format(q[i][1])} {f.format(m[i][0])} {f.format(m[i][1])}"
        parts.append(s + "Z")
    return "".join(parts)
