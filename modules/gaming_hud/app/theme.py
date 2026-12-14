"""
Couleurs et petits utilitaires d'affichage partagés par l'interface et les onglets.
"""

import re

QUALITY_COLORS = {
    0: (157, 157, 157),
    1: (255, 255, 255),
    2: (30, 255, 0),
    3: (0, 112, 221),
    4: (163, 53, 238),
    5: (255, 128, 0),
    6: (230, 204, 128),
    7: (0, 204, 255),
}

C = {
    "bg_top": (34, 35, 40),
    "bg_bottom": (12, 12, 15),
    "frame": (88, 90, 98),
    "frame_hi": (140, 142, 150),
    "frame_lo": (24, 24, 28),
    "panel": (16, 16, 20),
    "panel_alt": (22, 22, 27),
    "row_hover": (34, 32, 24),
    "header": (38, 37, 40),
    "header_border": (120, 104, 62),
    "gold": (255, 209, 0),
    "text": (236, 230, 210),
    "label": (232, 200, 120),
    "gray": (140, 138, 130),
    "light_gray": (200, 198, 190),
    "green": (80, 220, 100),
    "red": (255, 90, 90),
    "orange": (255, 180, 60),
    "blue": (90, 160, 255),
    "xp": (140, 80, 220),
    "xp_back": (40, 30, 62),
}

# Métal du thème (or par défaut, bronze, argent) : titres, liserés des cadres et boutons, médaillon de la barre.
METALS = {
    "or": {
        "label": "Or",
        "gold": (255, 209, 0),
        "label_color": (232, 200, 120),
        "header_border": (120, 104, 62),
        "frame": ((190, 152, 78), (92, 72, 40)),
        "ring": (226, 182, 82),
        "title": [(0.0, (255, 242, 190)), (0.45, (255, 210, 80)), (1.0, (200, 132, 30))],
        "metal": [
            (0.0, (255, 246, 200)),
            (0.38, (247, 205, 96)),
            (0.52, (214, 146, 38)),
            (0.60, (176, 104, 22)),
            (0.82, (232, 170, 60)),
            (1.0, (128, 72, 18)),
        ],
    },
    "bronze": {
        "label": "Bronze",
        "gold": (236, 152, 88),
        "label_color": (222, 172, 128),
        "header_border": (128, 88, 56),
        "frame": ((184, 122, 76), (86, 52, 30)),
        "ring": (206, 132, 78),
        "title": [(0.0, (255, 220, 180)), (0.45, (228, 150, 88)), (1.0, (150, 80, 36))],
        "metal": [
            (0.0, (255, 226, 196)),
            (0.38, (232, 160, 100)),
            (0.52, (190, 112, 56)),
            (0.60, (150, 84, 40)),
            (0.82, (214, 140, 84)),
            (1.0, (110, 58, 26)),
        ],
    },
    "argent": {
        "label": "Argent",
        "gold": (222, 228, 238),
        "label_color": (200, 206, 218),
        "header_border": (112, 116, 128),
        "frame": ((184, 190, 202), (80, 84, 94)),
        "ring": (206, 212, 224),
        "title": [(0.0, (255, 255, 255)), (0.45, (210, 216, 228)), (1.0, (122, 128, 142))],
        "metal": [
            (0.0, (255, 255, 255)),
            (0.38, (220, 226, 236)),
            (0.52, (164, 170, 184)),
            (0.60, (128, 134, 148)),
            (0.82, (200, 206, 218)),
            (1.0, (90, 94, 106)),
        ],
    },
}


def metal(name):
    return METALS.get(name) or METALS["or"]


def apply_metal_colors(name):
    """Recolore les entrées partagées de C (titres de section, libellés, liserés) selon le métal choisi."""
    m = metal(name)
    C["gold"], C["label"], C["header_border"] = m["gold"], m["label_color"], m["header_border"]
    return m


# couleurs des types d'événements du journal d'activité
EVENT_COLORS = {
    "level": (255, 209, 0),
    "zone": (90, 160, 255),
    "gold": (232, 200, 120),
    "gear": (163, 53, 238),
    "quest": (80, 220, 100),
    "death": (255, 90, 90),
    "achievement": (255, 128, 0),
    "collection": (0, 204, 255),
    "spec": (244, 140, 186),
}

_WOW_CODES = [
    (re.compile(r"\|c[0-9a-fA-F]{8}"), ""),
    (re.compile(r"\|cn[^:|]*:"), ""),
    (re.compile(r"\|r"), ""),
    (re.compile(r"\|T[^|]*\|t"), ""),
    (re.compile(r"\|A[^|]*\|a"), ""),
    (re.compile(r"\|[TA][^|]*$"), ""),  # icône coupée par la limite de longueur de l'addon
    (re.compile(r"\|H[^|]*\|h"), ""),
    (re.compile(r"\|h"), ""),
    (re.compile(r"\|n"), " "),
]


def clean_wow_text(text):
    """Retire les codes de mise en forme de WoW (|cff...|r, icônes, liens)."""
    for pattern, repl in _WOW_CODES:
        text = pattern.sub(repl, text)
    return text


_MONEY_CODE = re.compile(r"(\d[\d\s\u00a0\u202f.,]*)\s*\|T[^|]*?(Gold|Silver|Copper)Icon[^|]*\|t", re.I)
_COIN_VALUE = {"gold": 10000, "silver": 100, "copper": 1}


def money_from_wow_text(text):
    """« 3200|T…GoldIcon…|t 24|T…SilverIcon…|t » (statistiques du jeu) → montant en cuivre ; None si ce n'en est pas."""
    text = str(text or "")
    found = _MONEY_CODE.findall(text)
    if not found or _MONEY_CODE.sub("", text).strip():
        return None
    total = 0
    for number, kind in found:
        digits = re.sub(r"\D", "", number)
        total += int(digits or 0) * _COIN_VALUE[kind.lower()]
    return total


def hex_to_rgb(value, default=(255, 255, 255)):
    try:
        return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))
    except (TypeError, ValueError):
        return default


def format_gold(copper):
    """12 345 600 -> '1 234 or'"""
    return f"{int(copper or 0) // 10000:,}".replace(",", " ") + " or"
