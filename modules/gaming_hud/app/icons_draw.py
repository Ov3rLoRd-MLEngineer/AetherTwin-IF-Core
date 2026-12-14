"""
Pictogrammes dessinés (sans fichier image) pour les catégories de transmogrification.
Chaque forme est décrite en coordonnées relatives (0 à 1) dans le carré du pictogramme.
"""

import pygame

# Identifiants de catégorie = Enum.TransmogCollectionType de WoW
_BY_CATEGORY = {
    1: "helm",
    2: "shoulder",
    3: "cloak",
    4: "chest",
    5: "shirt",
    6: "tabard",
    7: "bracer",
    8: "glove",
    9: "belt",
    10: "legs",
    11: "boot",
    12: "wand",
    13: "axe",
    14: "sword",
    15: "mace",
    16: "dagger",
    17: "fist",
    18: "shield",
    19: "orb",
    20: "axe",
    21: "sword",
    22: "mace",
    23: "staff",
    24: "polearm",
    25: "bow",
    26: "gun",
    27: "crossbow",
    28: "glaive",
    29: "paired",
}

_SHAPES = {
    "helm": [
        (
            "poly",
            [
                (0.18, 0.88),
                (0.18, 0.46),
                (0.28, 0.2),
                (0.5, 0.1),
                (0.72, 0.2),
                (0.82, 0.46),
                (0.82, 0.88),
                (0.64, 0.88),
                (0.64, 0.6),
                (0.36, 0.6),
                (0.36, 0.88),
            ],
        )
    ],
    "shoulder": [
        ("poly", [(0.08, 0.75), (0.12, 0.35), (0.32, 0.18), (0.48, 0.3), (0.48, 0.75), (0.28, 0.85)]),
        ("poly", [(0.92, 0.75), (0.88, 0.35), (0.68, 0.18), (0.52, 0.3), (0.52, 0.75), (0.72, 0.85)]),
    ],
    "cloak": [("poly", [(0.28, 0.1), (0.72, 0.1), (0.88, 0.9), (0.12, 0.9)]), ("circle", (0.5, 0.16), 0.07)],
    "chest": [
        (
            "poly",
            [
                (0.12, 0.22),
                (0.35, 0.12),
                (0.65, 0.12),
                (0.88, 0.22),
                (0.78, 0.46),
                (0.72, 0.9),
                (0.28, 0.9),
                (0.22, 0.46),
            ],
        )
    ],
    "shirt": [
        (
            "poly",
            [
                (0.08, 0.26),
                (0.35, 0.12),
                (0.65, 0.12),
                (0.92, 0.26),
                (0.8, 0.46),
                (0.72, 0.4),
                (0.72, 0.9),
                (0.28, 0.9),
                (0.28, 0.4),
                (0.2, 0.46),
            ],
        )
    ],
    "tabard": [
        ("poly", [(0.28, 0.1), (0.72, 0.1), (0.72, 0.68), (0.5, 0.92), (0.28, 0.68)]),
        ("line", (0.5, 0.2), (0.5, 0.7), 2),
        ("line", (0.36, 0.38), (0.64, 0.38), 2),
    ],
    "bracer": [
        ("rect", 0.2, 0.3, 0.6, 0.4),
        ("line", (0.2, 0.42), (0.8, 0.42), 2),
        ("line", (0.2, 0.58), (0.8, 0.58), 2),
    ],
    "glove": [
        (
            "poly",
            [
                (0.25, 0.92),
                (0.18, 0.5),
                (0.28, 0.5),
                (0.28, 0.25),
                (0.38, 0.25),
                (0.38, 0.45),
                (0.44, 0.12),
                (0.54, 0.12),
                (0.54, 0.45),
                (0.6, 0.18),
                (0.7, 0.18),
                (0.68, 0.5),
                (0.8, 0.4),
                (0.86, 0.5),
                (0.72, 0.92),
            ],
        )
    ],
    "belt": [("rect", 0.08, 0.4, 0.84, 0.2), ("rect", 0.4, 0.32, 0.2, 0.36)],
    "legs": [("poly", [(0.25, 0.1), (0.75, 0.1), (0.82, 0.92), (0.56, 0.92), (0.5, 0.4), (0.44, 0.92), (0.18, 0.92)])],
    "boot": [("poly", [(0.3, 0.1), (0.58, 0.1), (0.58, 0.6), (0.88, 0.7), (0.88, 0.92), (0.24, 0.92)])],
    "wand": [("line", (0.2, 0.88), (0.72, 0.28), 3), ("circle", (0.8, 0.2), 0.09)],
    "sword": [
        ("line", (0.2, 0.86), (0.8, 0.14), 3),
        ("line", (0.28, 0.52), (0.48, 0.72), 3),
        ("circle", (0.16, 0.9), 0.05),
    ],
    "axe": [("line", (0.25, 0.92), (0.68, 0.14), 3), ("poly", [(0.55, 0.12), (0.9, 0.22), (0.82, 0.52), (0.58, 0.4)])],
    "mace": [("line", (0.22, 0.9), (0.62, 0.32), 3), ("circle", (0.7, 0.24), 0.17)],
    "dagger": [("line", (0.3, 0.8), (0.72, 0.28), 3), ("line", (0.26, 0.52), (0.44, 0.72), 3)],
    "fist": [
        ("rect", 0.24, 0.3, 0.52, 0.42),
        ("circle", (0.3, 0.3), 0.07),
        ("circle", (0.45, 0.27), 0.07),
        ("circle", (0.6, 0.27), 0.07),
        ("circle", (0.74, 0.3), 0.07),
        ("rect", 0.3, 0.72, 0.4, 0.14),
    ],
    "shield": [("poly", [(0.14, 0.14), (0.86, 0.14), (0.86, 0.56), (0.5, 0.92), (0.14, 0.56)])],
    "orb": [("circle", (0.5, 0.52), 0.3), ("circle", (0.4, 0.42), 0.07)],
    "staff": [("line", (0.2, 0.92), (0.74, 0.2), 3), ("circle", (0.8, 0.14), 0.1)],
    "polearm": [("line", (0.2, 0.92), (0.74, 0.2), 3), ("poly", [(0.7, 0.26), (0.9, 0.06), (0.88, 0.32)])],
    "bow": [
        ("line", (0.7, 0.1), (0.36, 0.3), 3),
        ("line", (0.36, 0.3), (0.26, 0.5), 3),
        ("line", (0.26, 0.5), (0.36, 0.7), 3),
        ("line", (0.36, 0.7), (0.7, 0.9), 3),
        ("line", (0.7, 0.1), (0.7, 0.9), 1),
    ],
    "gun": [
        (
            "poly",
            [
                (0.08, 0.38),
                (0.74, 0.38),
                (0.74, 0.52),
                (0.48, 0.52),
                (0.42, 0.86),
                (0.28, 0.86),
                (0.3, 0.52),
                (0.08, 0.52),
            ],
        )
    ],
    "crossbow": [
        ("line", (0.18, 0.2), (0.5, 0.34), 3),
        ("line", (0.82, 0.2), (0.5, 0.34), 3),
        ("line", (0.5, 0.34), (0.5, 0.9), 3),
        ("line", (0.18, 0.2), (0.82, 0.2), 1),
    ],
    "glaive": [
        ("poly", [(0.16, 0.18), (0.4, 0.5), (0.16, 0.82)]),
        ("poly", [(0.84, 0.18), (0.6, 0.5), (0.84, 0.82)]),
        ("line", (0.4, 0.5), (0.6, 0.5), 3),
    ],
    "paired": [("line", (0.2, 0.86), (0.8, 0.14), 3), ("line", (0.8, 0.86), (0.2, 0.14), 3)],
    "set": [("rect", 0.12, 0.58, 0.5, 0.3), ("rect", 0.38, 0.36, 0.5, 0.3), ("rect", 0.2, 0.12, 0.5, 0.3)],
}


def draw_icon(surface, key, rect, color):
    """Dessine le pictogramme d'une catégorie (identifiant TransmogCollectionType) ou 'set' dans rect."""
    shape = _SHAPES.get(_BY_CATEGORY.get(key, key) if not isinstance(key, str) else key, _SHAPES["orb"])
    rect = pygame.Rect(rect)
    fill = tuple(int(c * 0.45) for c in color)

    def pt(p):
        return (rect.x + int(p[0] * rect.w), rect.y + int(p[1] * rect.h))

    for op in shape:
        kind = op[0]
        if kind == "poly":
            points = [pt(p) for p in op[1]]
            pygame.draw.polygon(surface, fill, points)
            pygame.draw.polygon(surface, color, points, 2)
        elif kind == "line":
            pygame.draw.line(surface, color, pt(op[1]), pt(op[2]), op[3])
        elif kind == "circle":
            pygame.draw.circle(surface, fill, pt(op[1]), max(2, int(op[2] * rect.w)))
            pygame.draw.circle(surface, color, pt(op[1]), max(2, int(op[2] * rect.w)), 2)
        elif kind == "rect":
            r = pygame.Rect(
                rect.x + int(op[1] * rect.w), rect.y + int(op[2] * rect.h), int(op[3] * rect.w), int(op[4] * rect.h)
            )
            pygame.draw.rect(surface, fill, r, border_radius=2)
            pygame.draw.rect(surface, color, r, 2, border_radius=2)
