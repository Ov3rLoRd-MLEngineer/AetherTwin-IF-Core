"""Couvertures de cuir du carnet (addon) : trois cuirs au choix, dessinés par le code (appelé par gen_addon_media.py).

- « sellier »  : cuir brun grainé, couture sellier au fil ciré doré, rainure ;
- « patine »   : cuir lisse patiné (plis, usure), double filet estampé, couture droite ivoire ;
- « bordeaux » : reliure ancienne bordeaux, grain plus gros, couture sellier dorée.
"""
from __future__ import annotations

import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H = 1024, 512


def noise(size, scale, seed):
    from gen_addon_media import noise as _noise
    return _noise(size, scale, seed)


def emboss(height: Image.Image, strength: float = 1.0) -> Image.Image:
    """Ombrage d'un relief (lumière en haut à gauche) : renvoie une carte L centrée sur 128."""
    a = height.filter(ImageFilter.GaussianBlur(0.8))
    dx = ImageChops.subtract(a, a.transform(a.size, Image.AFFINE, (1, 0, 1, 0, 1, 1)), 1 / strength, 128)
    return dx


def shade(img: Image.Image, light: Image.Image, amount: float) -> Image.Image:
    """Applique une carte de lumière (128 = neutre) en éclaircissant / assombrissant."""
    rgb = img.convert("RGB")
    lit = light.point(lambda v: max(0, min(255, int(128 + (v - 128) * amount))))
    bright = ImageChops.add(rgb, Image.merge("RGB", [lit.point(lambda v: max(0, v - 128) * 2)] * 3))
    return ImageChops.subtract(bright, Image.merge("RGB", [lit.point(lambda v: max(0, 128 - v) * 2)] * 3))


def pebble(size, cell, seed):
    """Grain de cuir « galuchat » : cellules de Voronoï (plis entre petites bosses)."""
    w, h = size
    rnd = random.Random(seed)  # noqa: S311 — dessin reproductible
    small_w, small_h = w // 2, h // 2
    pts = [(rnd.uniform(0, small_w), rnd.uniform(0, small_h)) for _ in range(int(small_w * small_h / (cell * cell)))]
    grid = {}
    for x, y in pts:
        grid.setdefault((int(x // cell), int(y // cell)), []).append((x, y))
    img = Image.new("L", (small_w, small_h))
    px = img.load()
    for y in range(small_h):
        gy = int(y // cell)
        for x in range(small_w):
            gx = int(x // cell)
            d1 = d2 = 1e9
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    for (qx, qy) in grid.get((gx + i, gy + j), ()):
                        d = (qx - x) ** 2 + (qy - y) ** 2
                        if d < d1:
                            d1, d2 = d, d1
                        elif d < d2:
                            d2 = d
            px[x, y] = max(0, min(255, int((math.sqrt(d2) - math.sqrt(d1)) * 255 / cell * 1.6)))
    return img.resize(size, Image.BICUBIC)


def base_leather(color, dark, light, seed, pebble_cell=None, wrinkles=0.0):
    img = Image.new("RGB", (W, H), color)
    for scale, k, s in ((90, 70, 1), (24, 40, 2)):
        n = noise((W, H), scale, seed + s).point(lambda v, k=k: int(v * k / 255))
        img = Image.composite(Image.new("RGB", (W, H), dark), img, n)
    if pebble_cell:
        p = pebble((W, H), pebble_cell, seed + 7)
        img = shade(img, emboss(p, 1.0), 0.35)
        crease = p.point(lambda v: 255 - min(255, v * 4)).point(lambda v: int(v * 0.22))
        img = Image.composite(Image.new("RGB", (W, H), dark), img, crease)
    if wrinkles:
        rnd = random.Random(seed + 9)  # noqa: S311 — dessin reproductible
        wr = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(wr)
        for _ in range(140):
            x, y = rnd.uniform(0, W), rnd.uniform(0, H)
            ang, ln = rnd.uniform(0, math.pi), rnd.uniform(15, 70)
            pts = [(x + math.cos(ang) * t + rnd.uniform(-2, 2), y + math.sin(ang) * t + rnd.uniform(-2, 2))
                   for t in range(0, int(ln), 6)]
            if len(pts) > 1:
                d.line(pts, fill=rnd.randint(90, 200), width=1)
        img = shade(img, emboss(wr, 1.0), wrinkles)
    fine = noise((W, H), 2, seed + 3).point(lambda v: int(v * 26 / 255))
    img = Image.composite(Image.new("RGB", (W, H), light), img, fine)
    # usure : bords et coins plus foncés, centre légèrement plus clair (patine)
    vig = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vig).rounded_rectangle((40, 40, W - 40, H - 40), radius=60, fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(40))
    img = Image.composite(img, ImageChops.multiply(img, Image.new("RGB", (W, H), (150, 140, 135))), vig)
    return img


def stitches(img, inset, color, style, groove=True):
    """Coutures : rainure marquée dans le cuir, trous d'aiguille, points de fil en relief avec ombre."""
    img = img.convert("RGBA")
    w, h = img.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(layer), ImageDraw.Draw(shadow)
    if groove:
        g = Image.new("L", (w, h), 0)
        ImageDraw.Draw(g).rectangle((inset, inset, w - inset, h - inset), outline=255, width=7)
        g = g.filter(ImageFilter.GaussianBlur(1.6))
        img = Image.composite(Image.new("RGBA", (w, h), (20, 8, 4, 255)), img, g.point(lambda v: int(v * 0.45)))
        hl = Image.new("L", (w, h), 0)
        ImageDraw.Draw(hl).rectangle((inset + 5, inset + 5, w - inset - 3, h - inset - 3), outline=255, width=1)
        img = Image.composite(Image.new("RGBA", (w, h), (255, 220, 170, 255)), img,
                              hl.filter(ImageFilter.GaussianBlur(0.6)).point(lambda v: int(v * 0.22)))
    step, ln = (16, 9) if style != "saddle" else (15, 8)
    r, gg, b = color
    hi = (min(255, r + 60), min(255, gg + 55), min(255, b + 45), 255)
    lo = (int(r * 0.55), int(gg * 0.55), int(b * 0.55), 255)

    def stitch(x0, y0, x1, y1):
        # fil : corps, bord sombre, reflet ; trous d'aiguille aux deux bouts ; ombre portée
        for (hx, hy) in ((x0, y0), (x1, y1)):
            d.ellipse((hx - 1.4, hy - 1.4, hx + 1.4, hy + 1.4), fill=(15, 6, 3, 230))
        ds.line((x0 + 1.2, y0 + 1.6, x1 + 1.2, y1 + 1.6), fill=(0, 0, 0, 140), width=3)
        d.line((x0, y0, x1, y1), fill=lo, width=3)
        d.line((x0, y0, x1, y1), fill=(r, gg, b, 255), width=2)
        d.line((x0 - 0.5, y0 - 0.8, x1 - 0.5, y1 - 0.8), fill=hi, width=1)

    slant = 2 if style == "saddle" else 0
    for x in range(inset + 10, w - inset - 10, step):
        stitch(x, inset + slant, x + ln, inset - slant)
        stitch(x, h - inset + slant, x + ln, h - inset - slant)
    for y in range(inset + 10, h - inset - 10, step):
        stitch(inset - slant, y, inset + slant, y + ln)
        stitch(w - inset - slant, y, w - inset + slant, y + ln)
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(1.2)))
    img.alpha_composite(layer)
    return img


def tooled_border(img, inset, depth=0.5):
    """Filets estampés à chaud (cuir repoussé) entre la couture et les pages."""
    g = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(g)
    w, h = img.size
    for k, width in ((inset, 2), (inset + 6, 1)):
        d.rectangle((k, k, w - k, h - k), outline=255, width=width)
    light = emboss(g, 1.0)
    return shade(img, light, depth).convert("RGBA")


STYLES = ("sellier", "patine", "bordeaux")


def cover(style: str) -> Image.Image:
    """Couverture seule (RGBA 1024 x 512), coutures comprises."""
    if style == "sellier":
        b = base_leather((84, 40, 22), (34, 14, 8), (120, 70, 40), 11, pebble_cell=5)
        return stitches(b, 12, (205, 160, 72), "saddle")
    if style == "patine":
        c = base_leather((104, 50, 24), (52, 22, 10), (150, 88, 46), 31, wrinkles=0.5)
        return stitches(tooled_border(c, 19, 0.35), 11, (222, 196, 140), "straight")
    if style == "bordeaux":
        d = base_leather((62, 22, 18), (22, 6, 6), (100, 46, 36), 51, pebble_cell=11, wrinkles=0.4)
        return stitches(d, 12, (176, 140, 70), "saddle")
    raise ValueError(style)
