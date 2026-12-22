"""Draw the KB// Harness home-screen icon (Add to Home Screen / PWA) with Pillow, no SVG tools needed.

    .venv/bin/python core/harness/make_icons.py

Writes static/icons/icon-{180,192,512}.png, icon-maskable-512.png and favicon-32.png.
The design: bold geometric "KB" in crisp ice-white paired with glowing cyan "//" slashes on the
harness's dark #060911 background with subtle instrument corner ticks.
Re-run after changing the colours below; the files are committed, the server only serves them.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent / "static" / "icons"
S = 1024  # master size; every output is a LANCZOS downscale of this
BG_IN, BG_OUT = (16, 30, 52), (6, 9, 17)  # #060911 is the UI's theme-color
WHITE = (238, 246, 255)
CYAN = (0, 229, 255)
TICK = (0, 229, 255, 85)


def _background(size: int) -> Image.Image:
    img = Image.new("RGB", (size, size), BG_OUT)
    px = img.load()
    cx, cy, r = size * 0.56, size * 0.44, size * 0.78
    for y in range(size):
        for x in range(size):
            t = min(1.0, math.hypot(x - cx, y - cy) / r)
            px[x, y] = tuple(int(BG_IN[i] + (BG_OUT[i] - BG_IN[i]) * t) for i in range(3))
    return img


def _layers(size: int, scale: float) -> tuple[Image.Image, Image.Image, Image.Image]:
    """Return (frame_layer, white_kb_layer, cyan_slashes_layer) in RGBA."""
    frame = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    kb = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    slashes = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    df = ImageDraw.Draw(frame)
    dk = ImageDraw.Draw(kb)
    ds = ImageDraw.Draw(slashes)
    c = size / 2

    def P(x: float, y: float) -> tuple[float, float]:
        return (c + x * c * scale, c + y * c * scale)

    # Subtle cyber-instrument corner ticks around the safe frame
    m, arm, tw = 0.80, 0.16, 0.022
    for sx in (-1, 1):
        for sy in (-1, 1):
            x0, y0 = sx * m, sy * m
            x1, y1 = sx * (m - arm), sy * (m - arm)
            # horizontal tick
            df.polygon([
                P(x0, y0), P(x1, y0),
                P(x1, y0 - sy * tw), P(x0, y0 - sy * tw),
            ], fill=TICK)
            # vertical tick
            df.polygon([
                P(x0, y0), P(x0, y1),
                P(x0 - sx * tw, y1), P(x0 - sx * tw, y0),
            ], fill=TICK)

    # Vertical span for the KB// mark
    top, bot = -0.36, 0.36
    sw = 0.115  # primary stroke width

    # --- K (x: -0.74 .. -0.30) ---
    kx = -0.74
    dk.polygon([P(kx, top), P(kx + sw, top), P(kx + sw, bot), P(kx, bot)], fill=WHITE)
    # Upper diagonal leg of K
    dk.polygon([
        P(kx + sw - 0.01, -0.02),
        P(-0.42, top),
        P(-0.29, top),
        P(kx + sw + 0.09, 0.04),
        P(kx + sw - 0.01, 0.08),
    ], fill=WHITE)
    # Lower diagonal leg of K (joins cleanly into the upper diagonal)
    dk.polygon([
        P(kx + sw + 0.01, 0.00),
        P(kx + sw + 0.11, -0.06),
        P(-0.28, bot),
        P(-0.41, bot),
    ], fill=WHITE)

    # --- B (x: -0.21 .. +0.20) ---
    bx0, bx1 = -0.21, 0.18
    mid = -0.02
    ch = 0.075  # chamfer for crisp geometric bowls
    # Left spine
    dk.polygon([P(bx0, top), P(bx0 + sw, top), P(bx0 + sw, bot), P(bx0, bot)], fill=WHITE)
    # Top bar + upper bowl right wall
    dk.polygon([
        P(bx0 + sw - 0.01, top),
        P(bx1 - ch, top),
        P(bx1, top + ch),
        P(bx1, mid - ch * 0.7),
        P(bx1 - ch, mid + 0.03),
        P(bx0 + sw - 0.01, mid + 0.03),
        P(bx0 + sw - 0.01, mid - 0.06),
        P(bx1 - sw - 0.02, mid - 0.06),
        P(bx1 - sw, mid - 0.08),
        P(bx1 - sw, top + sw + 0.01),
        P(bx1 - sw - 0.02, top + sw - 0.01),
        P(bx0 + sw - 0.01, top + sw - 0.01),
    ], fill=WHITE)
    # Bottom bowl (slightly wider for optical balance)
    bx2 = 0.21
    dk.polygon([
        P(bx0 + sw - 0.01, mid - 0.03),
        P(bx2 - ch, mid - 0.03),
        P(bx2, mid + ch * 0.8),
        P(bx2, bot - ch),
        P(bx2 - ch, bot),
        P(bx0 + sw - 0.01, bot),
        P(bx0 + sw - 0.01, bot - sw + 0.01),
        P(bx2 - sw - 0.02, bot - sw + 0.01),
        P(bx2 - sw, bot - sw - 0.01),
        P(bx2 - sw, mid + sw * 0.7),
        P(bx2 - sw - 0.02, mid + sw * 0.52),
        P(bx0 + sw - 0.01, mid + sw * 0.52),
    ], fill=WHITE)

    # --- // (glowing cyan double slashes, x: +0.30 .. +0.76) ---
    sl_top, sl_bot = -0.44, 0.44
    sl_w, slant = 0.11, 0.125
    for cx0 in (0.41, 0.62):
        ds.polygon([
            P(cx0 - sl_w / 2 + slant, sl_top),
            P(cx0 + sl_w / 2 + slant, sl_top),
            P(cx0 + sl_w / 2 - slant, sl_bot),
            P(cx0 - sl_w / 2 - slant, sl_bot),
        ], fill=CYAN)

    return frame, kb, slashes


def render(size: int, scale: float = 0.90) -> Image.Image:
    base = _background(S).convert("RGBA")
    frame, kb, slashes = _layers(S, scale)
    # Soft cyan bloom behind the "//" slashes
    glow = slashes.filter(ImageFilter.GaussianBlur(S * 0.036))
    glow.putalpha(glow.getchannel("A").point(lambda a: int(a * 0.85)))
    base.alpha_composite(frame)
    base.alpha_composite(glow)
    base.alpha_composite(kb)
    base.alpha_composite(slashes)
    return base.convert("RGB").resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    master = render(S, scale=0.90)
    for px in (180, 192, 512):
        master.resize((px, px), Image.LANCZOS).save(OUT / f"icon-{px}.png", optimize=True)
    master.resize((32, 32), Image.LANCZOS).save(OUT / "favicon-32.png", optimize=True)
    render(512, scale=0.68).save(OUT / "icon-maskable-512.png", optimize=True)  # Android crops to a circle
    print(f"wrote icons to {OUT}")


if __name__ == "__main__":
    main()
