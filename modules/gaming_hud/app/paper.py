"""
Matières dessinées pour l'interface (aucune image du jeu) : parchemin vieilli, cuir de reliure, lueurs. Calculées une
fois par taille avec numpy puis gardées en mémoire. Servent au grimoire, au détail des quêtes, aux sacs…
"""
import pygame

_CACHE = {}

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


def parchment(w, h, seed=7, strength=1.0):
    """Feuille de parchemin vieilli (w × h), bords brunis, taches et grain."""
    w, h = max(4, int(w)), max(4, int(h))
    key = ("parchment", w, h, seed, strength)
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
