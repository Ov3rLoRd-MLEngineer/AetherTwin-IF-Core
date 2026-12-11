"""Logo du Cartographe : une rose des vents sur un parchemin, dessinée par le code.

    .venv\\Scripts\\python.exe scripts\\gen_carto_icon.py [--apercu <dossier>]

Même anneau doré que Hermes Assistant, Orihime et Aether Quest (`gen_cat_icons.ring_icon`). Formes simples
(polygones, cercles), rien n'est repris d'une image existante. Écrit des TGA 32 bits non compressés :
`modules/gaming_hud/addon/Cartographe/Media/icon.tga` (64×64) et `portrait.tga` (128×128).
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from gen_cat_icons import LINE, ring_icon, write  # noqa: E402

S = 512
OUT = ROOT / "modules" / "gaming_hud" / "addon" / "Cartographe" / "Media"


def rose() -> Image.Image:
    """Rose des vents à huit branches, nord rouge, et un tracé de trajet en pointillé."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S / 2
    # tracé d'un trajet (pointillés) derrière la rose
    path = [(70, 400), (130, 330), (210, 360), (260, 290), (330, 300), (400, 210), (450, 120)]
    for (x0, y0), (x1, y1) in zip(path, path[1:], strict=False):
        n = 6
        for i in range(0, n, 2):
            a, b = i / n, (i + 1) / n
            d.line((x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b),
                   fill=(150, 60, 40, 255), width=10)
    d.ellipse((c - 150, c - 150, c + 150, c + 150), outline=LINE, width=8)
    for k in range(8):
        ang = math.pi / 2 - k * math.pi / 4
        long = k % 2 == 0
        r, w = (215, 46) if long else (130, 32)
        tip = (c + r * math.cos(ang), c - r * math.sin(ang))
        left = (c + w * math.cos(ang + math.pi / 2), c - w * math.sin(ang + math.pi / 2))
        right = (c + w * math.cos(ang - math.pi / 2), c - w * math.sin(ang - math.pi / 2))
        north = k == 0
        dark = (178, 40, 32, 255) if north else ((60, 48, 40, 255) if long else (120, 100, 80, 255))
        light = (232, 96, 80, 255) if north else ((236, 222, 190, 255) if long else (210, 196, 166, 255))
        d.polygon([tip, left, (c, c)], fill=light, outline=LINE)
        d.polygon([tip, right, (c, c)], fill=dark, outline=LINE)
    d.ellipse((c - 26, c - 26, c + 26, c + 26), fill=(212, 170, 70, 255), outline=LINE, width=6)
    return img


def build() -> dict[str, Image.Image]:
    face = rose()
    parchment = SimpleNamespace(backdrop=((240, 226, 190), (196, 168, 118)))
    return {"icon": ring_icon(face, parchment), "portrait": face.resize((128, 128), Image.LANCZOS)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apercu", type=Path, help="dossier où écrire des PNG agrandis")
    args = parser.parse_args()
    for kind, img in build().items():
        path = OUT / f"{kind}.tga"
        write(img, path)
        print(path.relative_to(ROOT), img.size)
        if args.apercu:
            args.apercu.mkdir(parents=True, exist_ok=True)
            img.resize((256, 256), Image.LANCZOS).save(args.apercu / f"carto_{kind}.png")


if __name__ == "__main__":
    main()
