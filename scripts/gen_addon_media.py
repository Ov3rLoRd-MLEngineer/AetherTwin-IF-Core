"""Textures de l'addon HermesAssistant (en jeu), dessinées par le code : rien n'est repris des fichiers du jeu.

    .venv\\Scripts\\python.exe scripts\\gen_addon_media.py

Écrit dans `modules/gaming_hud/addon/HermesAssistant/Media/` des TGA 32 bits non compressés, aux dimensions en
puissances de deux (lus par toutes les versions du jeu, de Classic Era à Retail) :

- `icon.tga` (64×64)      : logo AetherTwin dans un anneau doré, pour le bouton de la minicarte ;
- `book.tga` (1024×512)   : livre ouvert, couverture de cuir, deux pages de vieux papier, reliure ;
- `paper.tga` (256×256)   : vieux papier seul (fonds de fenêtres secondaires) ;
- `panel.tga` (256×256)   : fond sombre des fenêtres « premium » (dégradé et grain léger) ;
- `corner.tga` (64×64)    : ornement doré d'angle (retourné par coordonnées pour les quatre coins) ;
- `arrow.tga` (128×128)   : flèche dorée du GPS, pointe vers le haut (tournée en jeu) ;
- `divider.tga` (256×32)  : séparateur orné du carnet (blanc, teinté en jeu) ;
- `ribbon.tga` (32×128)   : signet de soie rouge du carnet ;
- `btn.tga` / `btnedge.tga` (64×32) : fond et contour des boutons, bouts arrondis (blancs, teintés en jeu, découpés
  en trois : bouts 0–0,25 et 0,75–1, milieu étiré) ;
- `round.tga` / `ring.tga` / `cross.tga` (32×32) : disque, anneau et croix du bouton de fermeture (blancs, teintés).

Le hasard est fixé (graine) : relancer le script redonne les mêmes fichiers.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "modules" / "gaming_hud" / "addon" / "HermesAssistant" / "Media"
LOGO = ROOT / "core" / "web" / "logo-256.png"

GOLD_STOPS = [(0.0, (255, 246, 196)), (0.35, (247, 206, 96)), (0.55, (196, 140, 40)), (0.8, (240, 196, 90)),
              (1.0, (120, 80, 20))]


def ramp(t: float, stops=GOLD_STOPS) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    for (t0, c0), (t1, c1) in zip(stops, stops[1:], strict=False):
        if t <= t1:
            k = 0 if t1 == t0 else (t - t0) / (t1 - t0)
            return tuple(round(a + (b - a) * k) for a, b in zip(c0, c1, strict=True))
    return stops[-1][1]


def noise(size: tuple[int, int], scale: int, seed: int) -> Image.Image:
    """Bruit doux (valeurs agrandies puis floutées), niveaux de gris."""
    rnd = random.Random(seed)  # noqa: S311 — dessin reproductible, pas de sécurité
    w, h = max(2, size[0] // scale), max(2, size[1] // scale)
    small = Image.new("L", (w, h))
    small.putdata([rnd.randint(0, 255) for _ in range(w * h)])
    return small.resize(size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(scale / 3))


def paper(size: tuple[int, int], seed: int) -> Image.Image:
    """Vieux papier : teinte chaude, fibres, taches, bords plus sombres."""
    w, h = size
    base = Image.new("RGB", size, (226, 205, 160))
    for scale, strength, s in ((64, 34, 1), (16, 18, 2), (4, 10, 3)):
        n = noise(size, scale, seed + s)
        dark = Image.new("RGB", size, (150, 112, 62))
        base = Image.composite(dark, base, n.point(lambda v, k=strength: int(v * k / 255)))
    rnd = random.Random(seed + 9)  # noqa: S311 — idem
    stains = Image.new("L", size, 0)
    draw = ImageDraw.Draw(stains)
    for _ in range(7):
        r = rnd.randint(w // 14, w // 5)
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=rnd.randint(18, 40))
    stains = stains.filter(ImageFilter.GaussianBlur(w / 30))
    base = Image.composite(Image.new("RGB", size, (140, 96, 44)), base, stains)
    fibers = Image.new("L", size, 0)
    draw = ImageDraw.Draw(fibers)
    for _ in range(w * h // 900):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        a = rnd.uniform(0, math.pi)
        ln = rnd.randint(4, 14)
        draw.line((x, y, x + ln * math.cos(a), y + ln * math.sin(a)), fill=rnd.randint(20, 55))
    base = Image.composite(Image.new("RGB", size, (120, 86, 40)), base, fibers)
    # bords assombris (vignette)
    vignette = Image.new("L", size, 0)
    vd = ImageDraw.Draw(vignette)
    steps = 40
    for i in range(steps):
        inset = i * min(w, h) / (steps * 5)
        vd.rectangle((inset, inset, w - inset, h - inset), outline=int(120 * (1 - i / steps) ** 2))
    vignette = vignette.filter(ImageFilter.GaussianBlur(min(w, h) / 40))
    return Image.composite(Image.new("RGB", size, (92, 60, 26)), base, vignette)


def gold_gradient(size: tuple[int, int], vertical: bool = True) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = ramp((y / max(1, h - 1)) if vertical else (x / max(1, w - 1)))
    return img


def icon() -> Image.Image:
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ring = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(ring)
    d.ellipse((8, 8, size - 8, size - 8), fill=255)
    d.ellipse((34, 34, size - 34, size - 34), fill=0)
    img.paste(gold_gradient((size, size)), (0, 0), ring)
    # filet sombre de part et d'autre de l'anneau
    edge = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(edge)
    d.ellipse((6, 6, size - 6, size - 6), outline=255, width=4)
    d.ellipse((32, 32, size - 32, size - 32), outline=255, width=4)
    img.paste((70, 44, 10, 255), (0, 0), edge)
    logo = Image.open(LOGO).convert("RGBA").resize((size - 72, size - 72), Image.LANCZOS)
    disc = Image.new("L", logo.size, 0)
    ImageDraw.Draw(disc).ellipse((0, 0, logo.size[0] - 1, logo.size[1] - 1), fill=255)
    logo.putalpha(ImageChops.multiply(logo.getchannel("A"), disc))
    img.alpha_composite(logo, (36, 36))
    # reflet en haut de l'anneau
    shine = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(shine).arc((14, 14, size - 14, size - 14), 200, 340, fill=(255, 255, 235, 150), width=5)
    img.alpha_composite(shine.filter(ImageFilter.GaussianBlur(1.5)))
    return img.resize((64, 64), Image.LANCZOS)


def corner() -> Image.Image:
    """Ornement d'angle (haut gauche) : équerre dorée, volute et perle."""
    size = 256
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rectangle((0, 0, size, 22), fill=255)
    d.rectangle((0, 0, 22, size), fill=255)
    d.rectangle((34, 34, 150, 44), fill=255)
    d.rectangle((34, 34, 44, 150), fill=255)
    d.arc((40, 40, 170, 170), 180, 270, fill=255, width=12)
    d.ellipse((52, 52, 92, 92), fill=255)
    d.polygon([(0, 0), (110, 0), (0, 110)], fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(gold_gradient((size, size)), (0, 0), mask)
    dark = mask.filter(ImageFilter.MaxFilter(9))
    shadow = Image.new("RGBA", (size, size), (40, 24, 6, 0))
    shadow.putalpha(ImageChops.subtract(dark, mask))
    shadow.alpha_composite(out)
    return shadow.resize((64, 64), Image.LANCZOS)


def arrow() -> Image.Image:
    size = 512
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    pts = [(256, 30), (440, 440), (256, 350), (72, 440)]
    d.polygon(pts, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    left = Image.new("L", (size, size), 0)
    ImageDraw.Draw(left).polygon([(256, 30), (256, 350), (72, 440)], fill=255)
    gold = gold_gradient((size, size))
    darker = gold.point(lambda v: int(v * 0.72))
    out.paste(gold, (0, 0), mask)
    out.paste(darker, (0, 0), ImageChops.multiply(left, mask))
    outline = mask.filter(ImageFilter.MaxFilter(13))
    edge = Image.new("RGBA", (size, size), (30, 18, 4, 0))
    edge.putalpha(ImageChops.subtract(outline, mask))
    edge.alpha_composite(out)
    return edge.resize((128, 128), Image.LANCZOS)


def panel() -> Image.Image:
    size = (256, 256)
    top, bottom = (34, 30, 40), (14, 12, 18)
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(size[1]):
        t = y / (size[1] - 1)
        c = tuple(round(a + (b - a) * t) for a, b in zip(top, bottom, strict=True))
        for x in range(size[0]):
            px[x, y] = c
    grain = noise(size, 2, 77).point(lambda v: int(v * 14 / 255))
    img = Image.composite(Image.new("RGB", size, (70, 60, 80)), img, grain)
    return img.convert("RGBA")


def book() -> Image.Image:
    """Livre ouvert : couverture de cuir surpiquée d'or, deux pages de vieux papier, reliure, coins dorés."""
    w, h = 1024, 512
    cover = Image.new("RGB", (w, h), (74, 34, 20))
    leather = noise((w, h), 6, 11).point(lambda v: int(v * 60 / 255))
    cover = Image.composite(Image.new("RGB", (w, h), (36, 14, 8)), cover, leather)
    grain = noise((w, h), 2, 12).point(lambda v: int(v * 30 / 255))
    cover = Image.composite(Image.new("RGB", (w, h), (110, 60, 34)), cover, grain)
    img = cover.convert("RGBA")
    d = ImageDraw.Draw(img)
    # surpiqûres dorées de la couverture
    inset = 10
    for x in range(inset + 6, w - inset - 6, 14):
        d.line((x, inset, x + 7, inset), fill=(196, 150, 60, 255), width=2)
        d.line((x, h - inset, x + 7, h - inset), fill=(196, 150, 60, 255), width=2)
    for y in range(inset + 6, h - inset - 6, 14):
        d.line((inset, y, inset, y + 7), fill=(196, 150, 60, 255), width=2)
        d.line((w - inset, y, w - inset, y + 7), fill=(196, 150, 60, 255), width=2)
    # tranches des pages (empilement) puis les deux pages
    margin, spine = 26, 16
    page_w, page_h = (w - 2 * margin - spine) // 2, h - 2 * margin
    for i in range(4, 0, -1):
        d.rectangle((margin - i, margin + i, w - margin + i, h - margin + i),
                    fill=(200 - i * 14, 180 - i * 14, 140 - i * 14, 255))
    img.paste(paper((page_w, page_h), 21), (margin, margin))
    img.paste(paper((page_w, page_h), 22), (margin + page_w + spine, margin))
    # pli central : ombre de la reliure sur les deux pages
    fold = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fold)
    cx = w // 2
    for i in range(60):
        a = int(150 * (1 - i / 60) ** 2)
        fd.line((cx - spine // 2 - i, margin, cx - spine // 2 - i, h - margin), fill=(40, 22, 6, a))
        fd.line((cx + spine // 2 + i, margin, cx + spine // 2 + i, h - margin), fill=(40, 22, 6, a))
    fd.rectangle((cx - spine // 2, margin - 4, cx + spine // 2, h - margin + 4), fill=(52, 24, 12, 255))
    img.alpha_composite(fold)
    # coins dorés de la couverture
    c = corner().resize((52, 52), Image.LANCZOS)
    img.alpha_composite(c, (2, 2))
    img.alpha_composite(c.transpose(Image.FLIP_LEFT_RIGHT), (w - 54, 2))
    img.alpha_composite(c.transpose(Image.FLIP_TOP_BOTTOM), (2, h - 54))
    img.alpha_composite(c.transpose(Image.ROTATE_180), (w - 54, h - 54))
    return img


def divider() -> Image.Image:
    """Séparateur orné (blanc, teinté à l'encre en jeu) : filet effilé, losange central, volutes."""
    w, h = 1024, 128
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    cy = h // 2
    for x in range(40, w - 40):
        t = abs(x - w / 2) / (w / 2 - 40)            # 0 au centre, 1 aux bouts
        half = max(0.6, 5 * (1 - t) ** 1.6)
        d.line((x, cy - half, x, cy + half), fill=255)
    d.polygon([(w / 2, cy - 26), (w / 2 + 26, cy), (w / 2, cy + 26), (w / 2 - 26, cy)], fill=255)
    d.polygon([(w / 2, cy - 12), (w / 2 + 12, cy), (w / 2, cy + 12), (w / 2 - 12, cy)], fill=0)
    for sign in (-1, 1):
        cx = w / 2 + sign * 70
        d.arc((cx - 30, cy - 34, cx + 30, cy + 2), 180 if sign < 0 else 270, 360 if sign < 0 else 90, fill=255, width=6)
        d.arc((cx - 30, cy - 2, cx + 30, cy + 34), 0 if sign < 0 else 90, 180 if sign < 0 else 180, fill=255, width=6)
        d.ellipse((w / 2 + sign * 120 - 7, cy - 7, w / 2 + sign * 120 + 7, cy + 7), fill=255)
    out = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    out.putalpha(mask.filter(ImageFilter.GaussianBlur(1)))
    return out.resize((256, 32), Image.LANCZOS)


def ribbon() -> Image.Image:
    """Signet de soie rouge, bout en V, reflet sur la longueur."""
    w, h = 128, 512
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon([(20, 0), (108, 0), (108, h), (64, h - 70), (20, h)], fill=255)
    img = Image.new("RGB", (w, h))
    px = img.load()
    for x in range(w):
        k = 0.55 + 0.45 * math.sin(math.pi * (x - 20) / 88) if 20 <= x <= 108 else 0.5
        for y in range(h):
            px[x, y] = (int(150 * k + 40), int(22 * k + 8), int(26 * k + 10))
    weave = noise((w, h), 2, 41).point(lambda v: int(v * 26 / 255))
    img = Image.composite(Image.new("RGB", (w, h), (60, 6, 8)), img, weave)
    out = img.convert("RGBA")
    out.putalpha(mask)
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle((20, 0, 108, 40), fill=(20, 0, 0, 110))   # passe sous la reliure en haut
    out.alpha_composite(shade.filter(ImageFilter.GaussianBlur(10)))
    out.putalpha(ImageChops.multiply(out.getchannel("A"), mask))
    return out.resize((32, 128), Image.LANCZOS)


SS = 8   # suréchantillonnage : bords lisses une fois réduits


def _pill(w: int, h: int, inset: float) -> Image.Image:
    """Masque d'un rectangle aux bouts en demi-cercles, dessiné en grand puis réduit (anticrénelage)."""
    big = Image.new("L", (w * SS, h * SS), 0)
    i = inset * SS
    ImageDraw.Draw(big).rounded_rectangle((i, i, w * SS - 1 - i, h * SS - 1 - i), radius=(h * SS - 2 * i) / 2, fill=255)
    return big.resize((w, h), Image.LANCZOS)


def _white(mask: Image.Image, shade: Image.Image | None = None) -> Image.Image:
    out = Image.new("RGBA", mask.size, (255, 255, 255, 0))
    if shade is not None:
        out = Image.merge("RGBA", (shade, shade, shade, Image.new("L", mask.size, 0)))
    out.putalpha(mask)
    return out


def button_fill() -> Image.Image:
    """Fond de bouton : pilule blanche, plus claire en haut (reflet), un peu plus sombre en bas (relief)."""
    w, h = 64, 32
    shade = Image.new("L", (w, h))
    shade.putdata([int(255 - 70 * (y / (h - 1)) ** 1.4 + (18 if y < h * 0.45 else 0))
                   for y in range(h) for _ in range(w)])
    return _white(_pill(w, h, 1.0), shade.point(lambda v: min(255, v)))


def button_edge() -> Image.Image:
    """Contour de bouton : anneau de 2 px qui suit la pilule."""
    w, h = 64, 32
    outer, inner = _pill(w, h, 0.5), _pill(w, h, 2.6)
    return _white(ImageChops.subtract(outer, inner))


def round_fill() -> Image.Image:
    size = 32
    big = Image.new("L", (size * SS, size * SS), 0)
    ImageDraw.Draw(big).ellipse((SS, SS, size * SS - 1 - SS, size * SS - 1 - SS), fill=255)
    shade = Image.new("L", (size, size))
    shade.putdata([int(255 - 80 * (y / (size - 1)) ** 1.3) for y in range(size) for _ in range(size)])
    return _white(big.resize((size, size), Image.LANCZOS), shade)


def ring() -> Image.Image:
    size = 32
    big = Image.new("L", (size * SS, size * SS), 0)
    ImageDraw.Draw(big).ellipse((SS // 2, SS // 2, size * SS - 1 - SS // 2, size * SS - 1 - SS // 2),
                                outline=255, width=int(2.2 * SS))
    return _white(big.resize((size, size), Image.LANCZOS))


def cross() -> Image.Image:
    size = 32
    big = Image.new("L", (size * SS, size * SS), 0)
    d = ImageDraw.Draw(big)
    a, b = 10.5 * SS, (size - 10.5) * SS
    d.line((a, a, b, b), fill=255, width=int(3 * SS))
    d.line((a, b, b, a), fill=255, width=int(3 * SS))
    return _white(big.resize((size, size), Image.LANCZOS))


def write(img: Image.Image, name: str) -> Path:
    w, h = img.size
    if w & (w - 1) or h & (h - 1):
        raise ValueError(f"{name} : dimensions en puissances de deux attendues")
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    img.convert("RGBA").save(path, format="TGA", compression=None)
    return path


def main() -> None:
    for img, name in ((icon(), "icon.tga"), (book(), "book.tga"), (paper((256, 256), 5).convert("RGBA"), "paper.tga"),
                      (panel(), "panel.tga"), (corner(), "corner.tga"), (arrow(), "arrow.tga"),
                      (divider(), "divider.tga"), (ribbon(), "ribbon.tga"), (button_fill(), "btn.tga"),
                      (button_edge(), "btnedge.tga"), (round_fill(), "round.tga"), (ring(), "ring.tga"),
                      (cross(), "cross.tga")):
        path = write(img, name)
        print(path.relative_to(ROOT), img.size)


if __name__ == "__main__":
    main()
