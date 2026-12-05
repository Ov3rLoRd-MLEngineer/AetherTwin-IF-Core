"""Logos d'Orihime (Inoue, chatte calico) et d'Aether Quest (Fuma, chat tigré gris-brun), dessinés par le code.

    .venv\\Scripts\\python.exe scripts\\gen_cat_icons.py

Deux visages de chat façon manga, inspirés des photos des chats d'Ov3rLoRd (Inoue et Fuma) : formes simples
(ellipses, polygones), rien n'est repris d'une image existante. Écrit des TGA 32 bits non compressés :

- `modules/gaming_hud/addon/Orihime/Media/icon.tga` et `AetherQuest/Media/icon.tga` (64×64) : le visage dans
  l'anneau doré du bouton de la minicarte (même anneau que le logo de Hermes Assistant) ;
- `portrait.tga` (128×128) dans les mêmes dossiers : le visage seul, sans anneau, pour l'en-tête des fenêtres.
- variantes pour les paquets qui dépendent de ces addons (icône de la liste des addons) :
  `AetherQuest/Media/icon_donnees.tga` (Fuma, fond vert, petit livre : données locales d'Aether Quest) et
  `Orihime/Media/icon_voix.tga` (Inoue, fond turquoise, note de musique : paquets de voix d'Orihime).

`--apercu <dossier>` écrit aussi des PNG agrandis pour vérifier le dessin.
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ADDONS = ROOT / "modules" / "gaming_hud" / "addon"
sys.path.insert(0, str(ROOT / "scripts"))
from gen_addon_media import gold_gradient  # noqa: E402

S = 512                      # toile de dessin (réduite ensuite)
LINE = (52, 34, 30, 255)     # trait d'encre brun très sombre, plus doux que le noir


@dataclass
class Cat:
    name: str
    fur: tuple[int, int, int]            # couleur de fond du pelage
    muzzle: tuple[int, int, int]         # museau et menton
    stripe: tuple[int, int, int]         # rayures
    iris: tuple[int, int, int]
    iris_dark: tuple[int, int, int]
    nose: tuple[int, int, int]
    ear_inner: tuple[int, int, int]
    backdrop: tuple[tuple[int, int, int], tuple[int, int, int]]   # dégradé du disque (haut, bas)
    lids: float = 0.0                    # paupière supérieure baissée (0 = grands yeux ronds)
    fluffy: bool = False                 # joues à longs poils
    patches: list = field(default_factory=list)    # taches (polygones) dans la couleur `patch`
    patch: tuple[int, int, int] = (0, 0, 0)
    patch_stripe: tuple[int, int, int] = (0, 0, 0)


def mirror(points):
    return [(S - x, y) for x, y in points]


def head_mask(cat: Cat) -> Image.Image:
    m = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(m)
    d.ellipse((92, 150, 420, 440), fill=255)                       # crâne et joues
    for ear in ([(112, 250), (128, 66), (238, 168)],):             # oreilles
        d.polygon(ear, fill=255)
        d.polygon(mirror(ear), fill=255)
    if cat.fluffy:   # touffes de poils longs sur les joues
        for side in (1, -1):
            pts = []
            for i in range(9):
                a = math.radians(150 + i * 9) if side == 1 else math.radians(30 - i * 9)
                r = 175 if i % 2 == 0 else 150
                pts.append((256 + r * math.cos(a) * 1.02, 330 + r * math.sin(a) * 0.62))
            d.polygon([(256, 330), *pts], fill=255)
    return m


def draw_cat(cat: Cat) -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    mask = head_mask(cat)
    fur = Image.new("RGBA", (S, S), (*cat.fur, 255))
    # léger dégradé : plus clair en haut à gauche (lumière)
    shade = Image.radial_gradient("L").resize((S * 2, S * 2)).crop((S // 2 - 120, S // 2 - 160, S // 2 - 120 + S,
                                                                      S // 2 - 160 + S))
    fur = Image.composite(fur, Image.new("RGBA", (S, S), (*[int(c * 0.82) for c in cat.fur], 255)),
                          ImageChops.invert(shade))
    img.paste(fur, (0, 0), mask)
    d = ImageDraw.Draw(img)

    # taches (calico) puis rayures dans les taches
    for poly in cat.patches:
        layer = Image.new("L", (S, S), 0)
        ImageDraw.Draw(layer).polygon(poly, fill=255)
        layer = ImageChops.multiply(layer, mask).filter(ImageFilter.GaussianBlur(2))
        img.paste((*cat.patch, 255), (0, 0), layer)
    if cat.patches:
        for x0, y0, x1, y1 in ((150, 175, 175, 225), (182, 160, 196, 214), (330, 168, 314, 222), (350, 190, 332, 236)):
            d.line((x0, y0, x1, y1), fill=(*cat.patch_stripe, 255), width=9)

    # oreilles : intérieur rose
    for inner in ([(140, 232), (150, 104), (218, 176)],):
        d.polygon(inner, fill=(*cat.ear_inner, 255))
        d.polygon(mirror(inner), fill=(*cat.ear_inner, 255))
    # poils clairs dans l'oreille
    for side in (1, -1):
        for k in range(3):
            x = 160 + k * 12
            if side == -1:
                x = S - x
            d.line((x, 220, x + side * 4, 180 + k * 8), fill=(250, 245, 240, 200), width=3)

    # museau clair
    d.ellipse((176, 318, 336, 432), fill=(*cat.muzzle, 255))
    d.ellipse((150, 372, 362, 448), fill=(*cat.muzzle, 255))

    # rayures du tigré (front en « M », joues)
    if cat.stripe != cat.fur:
        st = (*cat.stripe, 255)
        for pts in ([(256, 160), (256, 228)], [(226, 166), (238, 226)], [(286, 166), (274, 226)],
                    [(196, 176), (220, 230)], [(316, 176), (292, 230)]):
            d.line(pts, fill=st, width=11, joint="curve")
        for y in (318, 346, 374):
            d.line([(98, y - 6), (150, y + 2)], fill=st, width=10)
            d.line([(S - 98, y - 6), (S - 150, y + 2)], fill=st, width=10)
        d.line([(198, 300), (150, 270)], fill=st, width=8)     # trait au coin de l'œil
        d.line([(314, 300), (362, 270)], fill=st, width=8)

    # yeux façon manga : grands, iris en dégradé, pupille, deux reflets
    for cx in (190, 322):
        box = (cx - 56, 236, cx + 56, 344)
        iris = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        di = ImageDraw.Draw(iris)
        for i in range(30):          # dégradé vertical de l'iris : sombre en haut, clair en bas
            t = i / 29
            col = tuple(int(a + (b - a) * t) for a, b in zip(cat.iris_dark, cat.iris, strict=True))
            di.ellipse((box[0] + i * 0.4, box[1] + i * 1.6, box[2] - i * 0.4, box[3] - i * 0.2), fill=(*col, 255))
        img.alpha_composite(iris)
        d.ellipse((cx - 13, 252, cx + 13, 330), fill=(28, 24, 22, 255))             # pupille fendue
        d.ellipse(box, outline=LINE, width=7)
        d.ellipse((cx - 36, 254, cx - 12, 278), fill=(255, 255, 255, 255))         # reflets
        d.ellipse((cx + 16, 306, cx + 28, 318), fill=(255, 255, 255, 230))
        if cat.lids:   # paupière baissée : le pelage recouvre le haut de l'œil, regard « sérieux »
            cut = 236 + int(108 * cat.lids)
            d.chord((cx - 64, 200, cx + 64, cut * 2 - 200), 180, 360, fill=(*cat.fur, 255))
            d.line((cx - 58, cut - 4, cx + 58, cut + (8 if cx < 256 else -8) - 4), fill=LINE, width=8)
        else:
            d.arc((cx - 60, 228, cx + 60, 340), 200, 340, fill=LINE, width=10)      # trait de cil épais

    # nez, bouche en « ω »
    d.polygon([(236, 356), (276, 356), (256, 380)], fill=(*cat.nose, 255))
    d.line([(256, 380), (256, 392)], fill=LINE, width=5)
    d.arc((222, 372, 258, 410), 20, 160, fill=LINE, width=5)
    d.arc((254, 372, 290, 410), 20, 160, fill=LINE, width=5)
    # moustaches
    for k, dy in enumerate((-10, 6, 22)):
        d.line([(186, 386 + dy), (60, 366 + dy + k * 14)], fill=(255, 255, 255, 220), width=3)
        d.line([(326, 386 + dy), (452, 366 + dy + k * 14)], fill=(255, 255, 255, 220), width=3)

    # contour d'encre autour de la tête
    edge = mask.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(7))
    img.paste(LINE, (0, 0), edge)
    return img


INOUE = Cat(
    name="Inoue", fur=(250, 247, 242), muzzle=(255, 253, 250), stripe=(250, 247, 242),
    iris=(176, 196, 70), iris_dark=(92, 112, 38), nose=(242, 150, 160), ear_inner=(244, 186, 182),
    backdrop=((214, 160, 200), (120, 70, 120)), fluffy=True,
    patch=(214, 128, 58), patch_stripe=(156, 84, 38),
    patches=[[(96, 250), (112, 60), (246, 166), (236, 230), (196, 228), (150, 262)],      # oreille gauche, front
             [(416, 250), (400, 60), (266, 166), (276, 214), (320, 232), (368, 262)]],    # oreille droite
)
FUMA = Cat(
    name="Fuma", fur=(150, 132, 120), muzzle=(196, 182, 168), stripe=(82, 68, 60),
    iris=(214, 206, 70), iris_dark=(120, 118, 30), nose=(120, 92, 88), ear_inner=(214, 160, 150),
    backdrop=((86, 140, 180), (24, 50, 82)), lids=0.32,
)


def ring_icon(face: Image.Image, cat: Cat, size_out: int = 64) -> Image.Image:
    """Visage dans un disque coloré et l'anneau doré de Hermes Assistant (64×64)."""
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    disc = Image.new("L", (size, size), 0)
    ImageDraw.Draw(disc).ellipse((30, 30, size - 30, size - 30), fill=255)
    top, bottom = cat.backdrop
    grad = Image.new("RGBA", (size, size))
    for y in range(size):
        t = y / (size - 1)
        row = [int(a + (b - a) * t) for a, b in zip(top, bottom, strict=True)]
        ImageDraw.Draw(grad).line((0, y, size, y), fill=(*row, 255))
    img.paste(grad, (0, 0), disc)
    small = face.resize((204, 204), Image.LANCZOS)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    layer.alpha_composite(small, (26, 20))
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), disc))
    img.alpha_composite(layer)
    ring = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(ring)
    d.ellipse((8, 8, size - 8, size - 8), fill=255)
    d.ellipse((32, 32, size - 32, size - 32), fill=0)
    img.paste(gold_gradient((size, size)), (0, 0), ring)
    edge = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(edge)
    d.ellipse((6, 6, size - 6, size - 6), outline=255, width=4)
    d.ellipse((30, 30, size - 30, size - 30), outline=255, width=4)
    img.paste((70, 44, 10, 255), (0, 0), edge)
    shine = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(shine).arc((14, 14, size - 14, size - 14), 200, 340, fill=(255, 255, 235, 150), width=5)
    img.alpha_composite(shine.filter(ImageFilter.GaussianBlur(1.5)))
    return img if size_out == size else img.resize((size_out, size_out), Image.LANCZOS)


def write(img: Image.Image, path: Path) -> None:
    w, h = img.size
    if w & (w - 1) or h & (h - 1):
        raise ValueError(f"{path.name} : dimensions en puissances de deux attendues")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGBA").save(path, format="TGA", compression=None)


def _badge_disc(img: Image.Image, center: tuple[int, int], radius: int, fill: tuple[int, int, int]) -> None:
    """Pastille ronde cerclée d'or, en bas à droite de l'icône (toile 256×256)."""
    cx, cy = center
    d = ImageDraw.Draw(img)
    d.ellipse((cx - radius - 7, cy - radius - 7, cx + radius + 7, cy + radius + 7), fill=(70, 44, 10, 255))
    gold = Image.new("L", img.size, 0)
    ImageDraw.Draw(gold).ellipse((cx - radius - 5, cy - radius - 5, cx + radius + 5, cy + radius + 5), fill=255)
    img.paste(gold_gradient(img.size), (0, 0), gold)
    d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(*fill, 255), outline=LINE, width=3)


def badge_book(img: Image.Image) -> None:
    """Petit livre ouvert : les données locales d'Aether Quest."""
    cx, cy, r = 196, 196, 44
    _badge_disc(img, (cx, cy), r, (58, 96, 62))
    d = ImageDraw.Draw(img)
    page = (246, 236, 208, 255)
    d.polygon([(cx - 30, cy - 18), (cx - 2, cy - 12), (cx - 2, cy + 24), (cx - 30, cy + 18)], fill=page, outline=LINE)
    d.polygon([(cx + 30, cy - 18), (cx + 2, cy - 12), (cx + 2, cy + 24), (cx + 30, cy + 18)], fill=page, outline=LINE)
    for i in range(3):                                                   # lignes de texte
        y = cy - 6 + i * 9
        d.line((cx - 25, y - 3, cx - 8, y), fill=(120, 96, 70, 255), width=2)
        d.line((cx + 8, y, cx + 25, y - 3), fill=(120, 96, 70, 255), width=2)
    d.line((cx, cy - 13, cx, cy + 25), fill=(150, 40, 40, 255), width=3)   # signet


def badge_note(img: Image.Image) -> None:
    """Double croche : les paquets de voix d'Orihime."""
    cx, cy, r = 196, 196, 44
    _badge_disc(img, (cx, cy), r, (34, 110, 118))
    d = ImageDraw.Draw(img)
    ink = (250, 246, 236, 255)
    d.ellipse((cx - 26, cy + 8, cx - 8, cy + 22), fill=ink)               # têtes de note
    d.ellipse((cx + 6, cy + 2, cx + 24, cy + 16), fill=ink)
    d.line((cx - 10, cy + 14, cx - 10, cy - 22), fill=ink, width=5)      # hampes
    d.line((cx + 22, cy + 8, cx + 22, cy - 28), fill=ink, width=5)
    d.polygon([(cx - 12, cy - 24), (cx + 24, cy - 30), (cx + 24, cy - 20), (cx - 12, cy - 14)], fill=ink)  # barre


def variant_icon(face: Image.Image, cat: Cat, backdrop, badge) -> Image.Image:
    """Même visage dans l'anneau doré, autre fond et une pastille : icône d'un paquet lié (64×64)."""
    other = Cat(**{**cat.__dict__, "backdrop": backdrop})
    big = ring_icon(face, other, size_out=256)
    badge(big)
    return big.resize((64, 64), Image.LANCZOS)


def build() -> dict[str, dict[str, Image.Image]]:
    out = {}
    for addon, cat in (("Orihime", INOUE), ("AetherQuest", FUMA)):
        face = draw_cat(cat)
        out[addon] = {"icon": ring_icon(face, cat), "portrait": face.resize((128, 128), Image.LANCZOS)}
        if addon == "Orihime":
            out[addon]["icon_voix"] = variant_icon(face, cat, ((120, 214, 206), (22, 92, 104)), badge_note)
        else:
            out[addon]["icon_donnees"] = variant_icon(face, cat, ((176, 206, 140), (44, 84, 50)), badge_book)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apercu", type=Path, help="dossier où écrire des PNG agrandis")
    args = parser.parse_args()
    for addon, imgs in build().items():
        for kind, img in imgs.items():
            path = ADDONS / addon / "Media" / f"{kind}.tga"
            write(img, path)
            print(path.relative_to(ROOT), img.size)
            if args.apercu:
                args.apercu.mkdir(parents=True, exist_ok=True)
                img.resize((256, 256), Image.LANCZOS).save(args.apercu / f"{addon}_{kind}.png")


if __name__ == "__main__":
    main()
