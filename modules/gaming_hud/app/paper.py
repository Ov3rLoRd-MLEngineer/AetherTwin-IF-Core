"""
Matières dessinées pour l'interface (aucune image du jeu) : parchemin vieilli, cuir de reliure, lueurs. Calculées une
fois par taille avec numpy puis gardées en mémoire. Servent au grimoire, au détail des quêtes, aux sacs…
Quand elles sont présentes, les textures générées en local (dossier textures/, voir son LISEZMOI) remplacent
le dessin calculé : parchemin, papier du carnet, doublures de sac (cuir, coton, laine), pierre des banques.
"""
import os

import pygame

_CACHE = {}
TEXTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures")
LININGS = {"cuir": ((120, 74, 44), (40, 22, 12)), "coton": ((214, 200, 170), (110, 96, 74)),
           "laine": ((120, 36, 34), (40, 12, 12))}
STONE = ((120, 118, 114), (44, 42, 42))

PARCHMENT = ((242, 228, 192), (160, 118, 66))       # clair au centre, bords brunis
LEATHER = ((104, 60, 34), (34, 18, 10))
INK = (58, 38, 20)
INK_SOFT = (112, 84, 50)


def _noise(rng, w, h, cell):
    """Taches douces : grille aléatoire agrandie en bicubique."""
    import numpy as np
    from PIL import Image
    coarse = rng.random((max(2, h // cell + 2), max(2, w // cell + 2)))
    image = Image.fromarray((coarse * 255).astype("uint8")).resize((w, h), Image.BICUBIC)
    return np.asarray(image, dtype=float) / 255.0


def _material(w, h, tones, seed, vignette=0.55, blots=0.28, grain=0.07, fibers=False):
    import numpy as np
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    nx = xx / max(1, w - 1) * 2 - 1
    ny = yy / max(1, h - 1) * 2 - 1
    edge = np.clip(nx ** 4 * 0.9 + ny ** 4 * 0.9 + (nx ** 2 + ny ** 2) * 0.18, 0, 1.6)
    t = edge * vignette + (_noise(rng, w, h, 46) - 0.5) * blots + (_noise(rng, w, h, 9) - 0.5) * blots * 0.4
    t += (rng.random((h, w)) - 0.5) * grain
    if fibers:                                      # fibres du papier : traits horizontaux très légers
        t += (_noise(rng, w, max(2, -(-h // 3)), 3).repeat(3, axis=0)[:h] - 0.5) * 0.06
    t = np.clip(t, 0, 1)[..., None]
    light, dark = (np.array(c, dtype=float) for c in tones)
    img = light * (1 - t) + dark * t
    return pygame.surfarray.make_surface(img.transpose(1, 0, 2).astype("uint8"))


def texture(name):
    """Texture générée textures/<name>.jpg (Surface) ou None si elle manque."""
    key = ("tex", name)
    if key not in _CACHE:
        surf = None
        path = os.path.join(TEXTURE_DIR, name + ".jpg")
        if os.path.isfile(path):
            try:
                surf = pygame.image.load(path)
                if pygame.display.get_surface() is not None:
                    surf = surf.convert()
            except Exception:
                surf = None
        _CACHE[key] = surf
    return _CACHE[key]


def _cover(tex, w, h):
    """Texture agrandie pour couvrir w × h (sans déformation), recadrée au centre."""
    tw, th = tex.get_size()
    k = max(w / tw, h / th)
    big = pygame.transform.smoothscale(tex, (max(w, int(tw * k + 1)), max(h, int(th * k + 1))))
    out = pygame.Surface((w, h))
    out.blit(big, ((w - big.get_width()) // 2, (h - big.get_height()) // 2))
    return out


def _tile(tex, w, h, tile):
    """Texture répétée (raccords invisibles) en carreaux de `tile` pixels."""
    piece = pygame.transform.smoothscale(tex, (tile, tile))
    out = pygame.Surface((w, h))
    for ty in range(0, h, tile):
        for tx in range(0, w, tile):
            out.blit(piece, (tx, ty))
    return out


def _burn(surface, dark, amount):
    """Bords assombris vers la couleur `dark` (usure, ombre de la doublure)."""
    try:
        import numpy as np
    except Exception:
        return surface
    w, h = surface.get_size()
    yy, xx = np.mgrid[0:h, 0:w]
    nx = xx / max(1, w - 1) * 2 - 1
    ny = yy / max(1, h - 1) * 2 - 1
    t = np.clip(nx ** 6 * 0.9 + ny ** 6 * 0.9 + (nx ** 2 + ny ** 2) * 0.12, 0, 1)[..., None] * amount
    img = pygame.surfarray.array3d(surface).transpose(1, 0, 2).astype(float)
    img = img * (1 - t) + np.array(dark, dtype=float) * t
    return pygame.surfarray.make_surface(np.clip(img, 0, 255).transpose(1, 0, 2).astype("uint8"))


def _textured(key, name, w, h, dark, amount, tile=None, wash=None):
    """Texture générée posée sur w × h, bords brunis ; `wash` = (couleur, part) l'éclaircit pour l'écriture."""
    tex = texture(name)
    if tex is None:
        return None
    if key not in _CACHE:
        base = _tile(tex, w, h, tile) if tile else _cover(tex, w, h)
        if wash:
            veil = pygame.Surface((w, h))
            veil.fill(wash[0])
            veil.set_alpha(int(255 * wash[1]))
            base.blit(veil, (0, 0))
        _CACHE[key] = _burn(base, dark, amount)
    return _CACHE[key]


def parchment(w, h, seed=7, strength=1.0):
    """Feuille de parchemin vieilli (w × h), bords brunis, taches et grain."""
    w, h = max(4, int(w)), max(4, int(h))
    key = ("parchment", w, h, seed, strength)
    made = _textured(key, "parchemin", w, h, PARCHMENT[1], 0.75 * strength, wash=(PARCHMENT[0], 0.5))
    if made is not None:
        return made
    if key not in _CACHE:
        try:
            _CACHE[key] = _material(w, h, PARCHMENT, seed, vignette=0.62 * strength, blots=0.34 * strength,
                                    fibers=True)
        except Exception:                           # numpy ou PIL absents : aplat
            surf = pygame.Surface((w, h))
            surf.fill(PARCHMENT[0])
            _CACHE[key] = surf
    return _CACHE[key]


def leather(w, h, seed=3):
    """Cuir de reliure (w × h), grain serré et bords assombris."""
    w, h = max(4, int(w)), max(4, int(h))
    key = ("leather", w, h, seed)
    if key not in _CACHE:
        try:
            _CACHE[key] = _material(w, h, LEATHER, seed, vignette=0.75, blots=0.35, grain=0.16)
        except Exception:
            surf = pygame.Surface((w, h))
            surf.fill(LEATHER[0])
            _CACHE[key] = surf
    return _CACHE[key]


def notebook(w, h, line_gap=26, margin=44):
    """Page de carnet : papier, lignes bleues pâles, marge rouge (dessinées par-dessus la texture)."""
    w, h = max(4, int(w)), max(4, int(h))
    key = ("notebook", w, h, line_gap, margin)
    if key not in _CACHE:
        base = _textured(("notebook_base", w, h), "carnet", w, h, (150, 128, 96), 0.45)
        if base is None:
            base = parchment(w, h, seed=31, strength=0.45)
        page = base.copy()
        for ly in range(line_gap * 2, h - 8, line_gap):
            pygame.draw.line(page, (150, 170, 200), (8, ly), (w - 8, ly), 1)
        pygame.draw.line(page, (200, 110, 110), (margin, 6), (margin, h - 6), 1)
        _CACHE[key] = page
    return _CACHE[key]


def rings(screen, rect, count=None, color=(190, 190, 196)):
    """Anneaux de reliure en haut d'une page de carnet (trou dans la page + anneau métallique)."""
    r = pygame.Rect(rect)
    count = count or max(3, r.w // 70)
    step = r.w / count
    for i in range(count):
        cx = int(r.x + step * (i + 0.5))
        pygame.draw.circle(screen, (26, 22, 18), (cx, r.y + 14), 5)             # trou
        ring = pygame.Rect(cx - 6, r.y - 12, 12, 30)
        pygame.draw.ellipse(screen, (40, 40, 44), ring.move(1, 1), 3)          # ombre
        pygame.draw.ellipse(screen, color, ring, 3)
        pygame.draw.line(screen, (250, 250, 255), (cx - 3, r.y - 8), (cx - 3, r.y - 2), 1)


def lining(kind, w, h):
    """Fond de sac : doublure en cuir, coton ou laine (texture générée, sinon matière calculée)."""
    w, h = max(4, int(w)), max(4, int(h))
    tones = LININGS.get(kind, LININGS["cuir"])
    key = ("lining", kind, w, h)
    made = _textured(key, kind, w, h, tones[1], 0.65, tile=256)
    if made is not None:
        return made
    if key not in _CACHE:
        try:
            _CACHE[key] = _material(w, h, tones, 5, vignette=0.7, blots=0.3, grain=0.14)
        except Exception:
            surf = pygame.Surface((w, h))
            surf.fill(tones[0])
            _CACHE[key] = surf
    return _CACHE[key]


def stone(w, h):
    """Mur de pierre des banques (texture générée, sinon pierre calculée)."""
    w, h = max(4, int(w)), max(4, int(h))
    key = ("stone", w, h)
    made = _textured(key, "pierre", w, h, STONE[1], 0.6, tile=320)
    if made is not None:
        return made
    if key not in _CACHE:
        try:
            _CACHE[key] = _material(w, h, STONE, 9, vignette=0.6, blots=0.4, grain=0.2)
        except Exception:
            surf = pygame.Surface((w, h))
            surf.fill(STONE[0])
            _CACHE[key] = surf
    return _CACHE[key]


def rounded(surface, radius):
    """Copie de la surface aux coins arrondis (transparents)."""
    w, h = surface.get_size()
    key = ("round", id(surface), radius)
    if key not in _CACHE:
        out = pygame.Surface((w, h), pygame.SRCALPHA)
        out.blit(surface, (0, 0))
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h), border_radius=radius)
        out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        _CACHE[key] = out
    return _CACHE[key]


def glow(size, color, radius=6, spread=7):
    """Halo lumineux autour d'un carré de `size` (talent pris, sort choisi) : à poser décalé de -spread."""
    key = ("glow", size, color, radius, spread)
    if key not in _CACHE:
        w = size + spread * 2
        surf = pygame.Surface((w, w), pygame.SRCALPHA)
        for i in range(spread, 0, -1):
            alpha = int(150 * (1 - i / (spread + 1)) ** 2)
            pygame.draw.rect(surf, (*color, alpha), (spread - i, spread - i, size + 2 * i, size + 2 * i),
                             border_radius=radius + i)
        _CACHE[key] = surf
    return _CACHE[key]


def vertical_shade(w, h, top_alpha, bottom_alpha, color=(0, 0, 0)):
    """Voile en dégradé vertical (lisibilité d'un texte posé sur une image)."""
    key = ("shade", w, h, top_alpha, bottom_alpha, color)
    if key not in _CACHE:
        surf = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
        for y in range(h):
            a = int(top_alpha + (bottom_alpha - top_alpha) * y / max(1, h - 1))
            pygame.draw.line(surf, (*color, a), (0, y), (w, y))
        _CACHE[key] = surf
    return _CACHE[key]


def corner_ornaments(screen, rect, color, size=14):
    """Équerres dorées aux quatre coins d'un cadre (reliure, page de titre)."""
    r = pygame.Rect(rect)
    for cx, cy, dx, dy in ((r.x, r.y, 1, 1), (r.right - 1, r.y, -1, 1), (r.x, r.bottom - 1, 1, -1),
                           (r.right - 1, r.bottom - 1, -1, -1)):
        pygame.draw.line(screen, color, (cx, cy), (cx + dx * size, cy), 2)
        pygame.draw.line(screen, color, (cx, cy), (cx, cy + dy * size), 2)
        pygame.draw.circle(screen, color, (cx + dx * 5, cy + dy * 5), 2)
