"""
Onglet « Talents et grimoire » : trois sous-onglets.

- Talents : les arbres du personnage tels que dans le jeu, lus dans les fichiers installés (fond de chaque arbre,
  icônes, rangs, flèches des prérequis, textes des sorts). Classic Era / TBC / Forever : 3 arbres à rangs ;
  MoP : spécialisations, 6 rangées de 3 talents et glyphes ; Retail : arbre de classe, sous-arbre de héros et arbre
  de spécialisation tels qu'exportés par l'addon (positions du jeu) ; Season of Discovery : runes gravées.
- Grimoire : les sorts du personnage dans un livre ouvert (pages de parchemin, signets des écoles, pages tournées).
- Simulateur : les mêmes arbres, toutes les classes de la version, à remplir au clic (gauche +1, droit -1) avec les
  règles du jeu (5 points par rangée, prérequis, total selon le niveau).
"""

import os
import threading
import time

import paper
import pygame
import talent_data as td
from tabutil import hover as _hover
from tabutil import message as _message
from theme import C
from wowhead import spell_url, talent_calc_url

CLASS_NAMES = {
    "WARRIOR": "Guerrier",
    "PALADIN": "Paladin",
    "HUNTER": "Chasseur",
    "ROGUE": "Voleur",
    "PRIEST": "Prêtre",
    "DEATHKNIGHT": "Chevalier de la mort",
    "SHAMAN": "Chaman",
    "MAGE": "Mage",
    "WARLOCK": "Démoniste",
    "MONK": "Moine",
    "DRUID": "Druide",
    "DEMONHUNTER": "Chasseur de démons",
    "EVOKER": "Évocateur",
}
TREE_CLASSES = ("WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "SHAMAN", "MAGE", "WARLOCK", "DRUID")
TIER_CLASSES = (
    "WARRIOR",
    "PALADIN",
    "HUNTER",
    "ROGUE",
    "PRIEST",
    "DEATHKNIGHT",
    "SHAMAN",
    "MAGE",
    "WARLOCK",
    "MONK",
    "DRUID",
)
ROLES = {0: "Tank", 1: "Soins", 2: "Dégâts"}
VIEWS = (("talents", "Talents"), ("book", "Grimoire"), ("sim", "Simulateur"))

GOLD = (255, 209, 0)
GREEN = (64, 210, 90)
LOCKED = (70, 70, 74)
ARROW_ON, ARROW_OFF = (255, 200, 40), (96, 96, 100)


# ============================================================================================ données du jeu
def _folder():
    import features

    return features.current_folder()


def game_data(ui, folder, class_file):
    """Arbres de la classe lus dans les fichiers du jeu : dict prêt, None pendant la lecture (en arrière-plan),
    False si indisponible (jeu absent, version Retail…)."""
    store = ui.__dict__.setdefault("_talent_game", {})
    key = (folder, str(class_file or "").upper())
    cached = store.get(key, "absent")
    if isinstance(cached, dict) and cached.get("style") == "error" and time.time() - cached.get("at", 0) > 30:
        cached = "absent"  # lecture ratée (jeu en cours de mise à jour…) : on réessaie
    if cached != "absent":
        return cached
    style = td.STYLE.get(folder)
    engine = getattr(ui, "engine3d", None)
    if engine is None or style not in ("trees", "tiers") or not td.class_id(class_file):
        store[key] = False
        return False
    store[key] = None

    def run():
        try:
            assets = engine.assets(folder)
            if style == "trees":
                fallback = None
                if folder == "_forever_" and os.path.isdir(os.path.join(engine.wow_root, "_classic_era_")):
                    fallback = engine.assets("_classic_era_")
                result = {"style": "trees", "trees": td.classic_trees(assets, key[1], fallback)}
            else:
                result = {"style": "tiers", **td.mop_talents(assets, key[1])}
                fallback = None
            for table in ("SpellEffect", "SpellAuraOptions", "SpellMisc"):  # infobulles instantanées ensuite
                assets.rows_by(table, "SpellID")
            assets.table("Spell")
            icons = td.spellbook_icons(assets, key[1])
            for item in result.get("trees", []) + result.get("specs", []):  # arbres / spés : même nom que l'onglet
                if item.get("icon"):
                    icons.setdefault(td.book_key(item["name"]), item["icon"])
            result.update(assets=assets, fallback=fallback, texts={}, book_icons=icons)
            store[key] = result
        except Exception as exc:  # tables illisibles : l'onglet garde l'affichage exporté
            store[key] = {"style": "error", "error": str(exc), "at": time.time()}

    threading.Thread(target=run, daemon=True, name="talents-jeu").start()
    return None


def _spell_desc(game, spell_id):
    texts = game.setdefault("texts", {})
    if spell_id not in texts:
        try:
            texts[spell_id] = td.spell_text(game["assets"], spell_id, game.get("fallback"))
        except Exception:
            texts[spell_id] = ""
    return texts[spell_id]


def _texture(ui, file_id, folder):
    """Image du jeu (numéro de fichier) en surface pygame ; None tant qu'elle n'est pas extraite."""
    cache = ui.__dict__.setdefault("_talent_textures", {})
    found = cache.get(file_id)
    if isinstance(found, pygame.Surface) or found is False:
        return found or None
    if isinstance(found, tuple):  # extraite en arrière-plan : chargée ici (fil de l'affichage)
        try:
            cache[file_id] = pygame.image.load(found[1]).convert_alpha() if found[1] else False
        except pygame.error:
            cache[file_id] = False
        return cache[file_id] or None
    if found is None:
        game = ui.icons._game() if hasattr(ui.icons, "_game") else None
        if game is None:
            cache[file_id] = False
            return None
        cache[file_id] = "loading"
        threading.Thread(
            target=lambda: cache.__setitem__(file_id, ("path", game.png_path(file_id, folder))), daemon=True
        ).start()
    return None


def _tree_background(ui, tree, size, folder):
    """Fond d'un arbre (4 morceaux du jeu assemblés), recadré pour couvrir `size`, ou None."""
    parts = tree.get("background") or []
    if len(parts) != 4:
        return None
    cache = ui.__dict__.setdefault("_talent_bg", {})
    key = (tuple(parts), size)
    if key in cache:
        return cache[key]
    surfs = [_texture(ui, fid, folder) for fid in parts]
    if not all(surfs):
        return None
    tl, tr, bl, br = surfs
    whole = pygame.Surface((tl.get_width() + tr.get_width(), tl.get_height() + bl.get_height()))
    whole.blit(tl, (0, 0))
    whole.blit(tr, (tl.get_width(), 0))
    whole.blit(bl, (0, tl.get_height()))
    whole.blit(br, (tl.get_width(), tl.get_height()))
    # le jeu n'en montre que la partie utile (le reste de la texture est vide) : ~296 × 330 sur 320 × 384
    useful = whole.subsurface((0, 0, min(whole.get_width(), 298), min(whole.get_height(), 336)))
    w, h = size
    scale = max(w / useful.get_width(), h / useful.get_height())
    scaled = pygame.transform.smoothscale(
        useful, (int(useful.get_width() * scale) + 1, int(useful.get_height() * scale) + 1)
    )
    out = pygame.Surface((w, h))
    out.blit(scaled, ((w - scaled.get_width()) // 2, 0))
    cache[key] = out
    return out


def _icon_surface(ui, file_id, size, gray=False):
    surf = ui.icons.get(file_id, size, "icon") if file_id else None
    if surf is None or not gray:
        return surf
    cache = ui.__dict__.setdefault("_talent_gray", {})
    key = (file_id, size)
    if key not in cache:
        g = pygame.transform.grayscale(surf)
        g.fill((150, 150, 150), special_flags=pygame.BLEND_RGB_MULT)
        cache[key] = g
    return cache[key]


# ============================================================================================ dessin commun
def _talent_icon(ui, rect, file_id, name, rank, max_rank, state, hovered, badge=True):
    """Icône d'un talent : `state` 'taken' (pris), 'open' (disponible), 'locked' (bloqué)."""
    rect = pygame.Rect(rect)
    if state == "taken":
        color = GOLD if rank >= max_rank else GREEN
        ui.screen.blit(paper.glow(rect.w, color, 5, 6), (rect.x - 6, rect.y - 6))
    elif state == "open":
        color = (120, 200, 120)
    else:
        color = LOCKED
    pygame.draw.rect(ui.screen, (6, 6, 8), rect.inflate(4, 4), border_radius=6)
    surf = _icon_surface(ui, file_id, rect.w - 4, gray=state == "locked")
    if surf:
        ui.screen.blit(surf, (rect.x + 2, rect.y + 2))
    else:
        pygame.draw.rect(ui.screen, (24, 22, 20), rect.inflate(-4, -4), border_radius=4)
        ui.text((name or "?")[:2].upper(), "small", color, rect.center, anchor="center")
    if state == "locked":
        shade = pygame.Surface(rect.size, pygame.SRCALPHA)
        shade.fill((0, 0, 0, 90))
        ui.screen.blit(shade, rect.topleft)
    pygame.draw.rect(ui.screen, color, rect, 2, border_radius=5)
    if hovered:
        pygame.draw.rect(ui.screen, (255, 255, 255), rect.inflate(2, 2), 1, border_radius=6)
    if badge and (state != "locked" or rank):
        label = f"{rank}/{max_rank}"
        font = "tiny"
        tw = ui.width(label, font) + 8
        badge = pygame.Rect(rect.right - tw + 6, rect.bottom - 9, tw, 15)
        pygame.draw.rect(ui.screen, (8, 8, 10), badge, border_radius=4)
        pygame.draw.rect(ui.screen, color if state != "open" else (90, 150, 90), badge, 1, border_radius=4)
        ui.text(label, font, color if rank else (170, 200, 170), badge.center, anchor="center")


def _arrow(ui, color, points, head=True):
    """Flèche épaisse à liseré sombre (prérequis), pointe sur le dernier point."""
    for width, col in ((7, (0, 0, 0)), (3, color)):
        pygame.draw.lines(ui.screen, col, False, points, width)
    if head:
        (x0, y0), (x1, y1) = points[-2], points[-1]
        if x0 == x1:
            d = 1 if y1 > y0 else -1
            tri = [(x1 - 6, y1 - 7 * d), (x1 + 6, y1 - 7 * d), (x1, y1)]
        else:
            d = 1 if x1 > x0 else -1
            tri = [(x1 - 7 * d, y1 - 6), (x1 - 7 * d, y1 + 6), (x1, y1)]
        pygame.draw.polygon(ui.screen, (0, 0, 0), [(x + (1 if i < 2 else 0), y) for i, (x, y) in enumerate(tri)])
        pygame.draw.polygon(ui.screen, color, tri)


def _panel(ui, rect, radius=8):
    rect = pygame.Rect(rect)
    pygame.draw.rect(ui.screen, (5, 5, 7), rect.inflate(6, 6), border_radius=radius + 2)
    pygame.draw.rect(ui.screen, (120, 98, 52), rect.inflate(4, 4), 2, border_radius=radius + 2)
    pygame.draw.rect(ui.screen, (50, 42, 26), rect, 1, border_radius=radius)


def draw_tree(
    ui,
    panel,
    tree,
    ranks,
    game,
    folder,
    *,
    available,
    trees,
    interactive=False,
    tiers=7,
    on_change=None,
    export_icon=None,
    on_reset=None,
):
    """Un arbre à rangs (Classic, TBC, Forever) : fond du jeu, en-tête (icône, nom, points), grille des talents
    (4 colonnes), flèches des prérequis, infobulles avec le texte des sorts."""
    panel = pygame.Rect(panel)
    _panel(ui, panel)
    bg = _tree_background(ui, tree, panel.size, folder)
    if bg:
        ui.screen.blit(bg, panel.topleft)
    else:
        ui.screen.blit(paper.vertical_shade(panel.w, panel.h, 255, 255, (18, 17, 20)), panel.topleft)
    ui.screen.blit(paper.vertical_shade(panel.w, 58, 235, 0), panel.topleft)
    ui.screen.blit(paper.vertical_shade(panel.w, 46, 0, 220), (panel.x, panel.bottom - 46))
    points = td.tree_points(tree, ranks)
    ui.icon(
        "icon",
        tree.get("icon") or export_icon,
        (panel.x + 10, panel.y + 9, 34, 34),
        border=GOLD if points else (120, 98, 52),
        fallback=tree["name"],
    )
    ui.title(
        ui.fit(tree["name"], "medium", panel.w - (210 if on_reset else 110)), "medium", (panel.x + 52, panel.y + 12)
    )
    num = ui.text(
        str(points),
        "large",
        "gold" if points else "light_gray",
        (panel.right - 14, panel.y + 9),
        anchor="topright",
        shadow=True,
    )
    if on_reset and points:  # simulateur : vider cet arbre
        reset = pygame.Rect(num.x - 104, panel.y + 12, 94, 26)
        ui.pill(reset, "Réinitialiser", False, on_reset, font="tiny")

    head, foot = 56, 44
    cell_w = (panel.w - 24) / 4
    cell_h = (panel.h - head - foot) / max(1, tiers)
    size = int(max(26, min(46, cell_w * 0.62, cell_h * 0.74)))
    cells = {}
    for t in tree["talents"]:
        cx = panel.x + 12 + cell_w * (t["col"] + 0.5)
        cy = panel.y + head + cell_h * (t["tier"] + 0.5)
        cells[t["id"]] = pygame.Rect(int(cx - size / 2), int(cy - size / 2), size, size)
    index = {t["id"]: t for t in tree["talents"]}
    for t in tree["talents"]:  # flèches d'abord, sous les icônes
        req = index.get(t["prereq"])
        if not req:
            continue
        a, b = cells[req["id"]], cells[t["id"]]
        color = ARROW_ON if ranks.get(req["id"], 0) >= t["prereq_rank"] else ARROW_OFF
        if a.centerx == b.centerx:
            _arrow(ui, color, [(a.centerx, a.bottom + 2), (b.centerx, b.y - 3)])
        elif a.centery == b.centery:
            start = (a.right + 2, a.centery) if b.x > a.x else (a.x - 2, a.centery)
            end = (b.x - 3, b.centery) if b.x > a.x else (b.right + 3, b.centery)
            _arrow(ui, color, [start, end])
        else:
            start = (a.right + 2, a.centery) if b.x > a.x else (a.x - 2, a.centery)
            _arrow(ui, color, [start, (b.centerx, a.centery), (b.centerx, b.y - 3)])
    mouse = ui.mouse_pos()
    for t in tree["talents"]:
        cell = cells[t["id"]]
        rank = ranks.get(t["id"], 0)
        blockers = td.missing(tree, t, ranks)
        room = td.spent(trees, ranks) < available
        state = "taken" if rank else ("open" if not blockers and room else "locked")
        _talent_icon(ui, cell, t["icon"], t["name"], rank, t["max"], state, cell.collidepoint(mouse))
        ui.tip(
            cell.inflate(6, 6),
            lambda t=t, rank=rank, blockers=blockers: _talent_tip(game, t, rank, blockers, interactive),
        )
        if interactive and on_change:
            ui.click2(
                cell.inflate(6, 6), lambda t=t: on_change("add", tree, t), lambda t=t: on_change("remove", tree, t)
            )
    return panel


def _talent_tip(game, t, rank, blockers, interactive):
    rows = [(t["name"] or "Talent", C["gold"], f"Rang {rank}/{t['max']}")]
    if t.get("approx"):
        rows.append(("Texte de Classic Era (talent retouché dans cette version)", C["orange"], ""))
    if game and t["ranks"]:
        shown = t["ranks"][max(0, rank - 1)]
        desc = _spell_desc(game, shown)
        if desc:
            rows.append((desc, (255, 255, 255), ""))
        if 0 < rank < t["max"]:
            nxt = _spell_desc(game, t["ranks"][rank])
            if nxt:
                rows.append(("Rang suivant :", C["label"], ""))
                rows.append((nxt, (255, 255, 255), ""))
    for reason in blockers:
        rows.append((reason, C["red"], ""))
    tip = {"rows": rows, "border": GOLD if rank >= t["max"] else GREEN if rank else None}
    if interactive:
        tip["footer"] = "Clic gauche : +1 point   ·   clic droit : -1 point"
    return tip


# ============================================================================================ MoP (rangées)
def draw_tiers(ui, rect, game, choices, level, *, current_spec="", interactive=False, on_pick=None, glyphs=None):
    """MoP : colonne des spécialisations (et glyphes du personnage dessous), puis 6 rangées de 3 talents (niveaux
    15 à 90)."""
    x, y, w, h = rect
    spec_w = 250
    _panel(ui, (x, y, spec_w, h))
    ui.screen.blit(paper.vertical_shade(spec_w, h, 255, 255, (16, 15, 18)), (x, y))
    ui.title("Spécialisations", "medium", (x + spec_w // 2, y + 14), anchor="midtop")
    cy = y + 50
    for spec in game.get("specs", []):
        card = pygame.Rect(x + 10, cy, spec_w - 20, 58)
        active = current_spec and spec["name"].lower() == current_spec.lower()
        pygame.draw.rect(ui.screen, (34, 30, 22) if active else (22, 21, 24), card, border_radius=6)
        pygame.draw.rect(ui.screen, GOLD if active else (70, 64, 52), card, 2 if active else 1, border_radius=6)
        if active:
            ui.screen.blit(paper.glow(44, GOLD, 5, 5), (card.x + 4, card.y + 2))
        ui.icon(
            "icon",
            spec["icon"],
            (card.x + 9, card.y + 7, 44, 44),
            border=GOLD if active else None,
            fallback=spec["name"],
        )
        ui.text(
            ui.fit(spec["name"], "medium", card.w - 70),
            "medium",
            "gold" if active else "text",
            (card.x + 62, card.y + 9),
        )
        ui.text(ROLES.get(spec.get("role"), ""), "tiny", "light_gray", (card.x + 62, card.y + 34))
        cy += 66
    if glyphs:
        draw_glyphs(ui, pygame.Rect(x + 10, cy + 6, spec_w - 20, y + h - cy - 16), glyphs)
    gx = x + spec_w + 18
    gw = w - spec_w - 18
    _panel(ui, (gx, y, gw, h))
    ui.screen.blit(paper.vertical_shade(gw, h, 255, 255, (14, 13, 16)), (gx, y))
    row_h = (h - 20) / len(td.MOP_LEVELS)
    card_w = (gw - 110) / 3
    mouse = ui.mouse_pos()
    for tier, need in enumerate(td.MOP_LEVELS):
        ry = int(y + 10 + tier * row_h)
        unlocked = level >= need
        medal = pygame.Rect(gx + 18, ry + int(row_h / 2) - 24, 48, 48)
        pygame.draw.circle(ui.screen, (8, 8, 10), medal.center, 25)
        pygame.draw.circle(ui.screen, GOLD if unlocked else LOCKED, medal.center, 25, 2)
        ui.text(str(need), "medium", "gold" if unlocked else "gray", medal.center, anchor="center")
        chosen = choices.get(tier)
        for col, talent in enumerate(game.get("rows", [[None] * 3] * 6)[tier] if game.get("rows") else []):
            card = pygame.Rect(int(gx + 90 + col * card_w), ry + 4, int(card_w - 12), int(row_h - 8))
            if not talent:
                continue
            picked = chosen == col
            dim = not unlocked or (chosen is not None and not picked)
            hovered = card.collidepoint(mouse)
            pygame.draw.rect(ui.screen, (40, 34, 20) if picked else (24, 23, 26), card, border_radius=8)
            if picked:
                ui.screen.blit(paper.vertical_shade(card.w, card.h, 60, 0, (255, 200, 60)), card.topleft)
            pygame.draw.rect(
                ui.screen,
                GOLD if picked else (120, 120, 126) if hovered else (60, 58, 56),
                card,
                2 if picked else 1,
                border_radius=8,
            )
            size = int(min(46, card.h - 14))
            icon = pygame.Rect(card.x + 10, card.centery - size // 2, size, size)
            _talent_icon(
                ui,
                icon,
                talent["icon"],
                talent["name"],
                1 if picked else 0,
                1,
                "taken" if picked else ("locked" if dim else "open"),
                hovered,
            )
            ui.text(
                ui.fit(talent["name"], "small", card.w - size - 30),
                "small",
                "gold" if picked else ("gray" if dim else "text"),
                (icon.right + 12, card.centery - 9),
            )
            ui.tip(
                card,
                lambda talent=talent, need=need, unlocked=unlocked: _tier_tip(
                    game, talent, need, unlocked, interactive
                ),
            )
            if interactive and on_pick:
                ui.click2(
                    card,
                    lambda tier=tier, col=col, need=need: on_pick(tier, col, need),
                    lambda tier=tier, need=need: on_pick(tier, None, need),
                )


def _tier_tip(game, talent, need, unlocked, interactive):
    rows = [(talent["name"], C["gold"], f"Niveau {need}")]
    desc = _spell_desc(game, talent["spell"]) if talent.get("spell") else ""
    if desc:
        rows.append((desc, (255, 255, 255), ""))
    if not unlocked:
        rows.append((f"Disponible au niveau {need}", C["red"], ""))
    tip = {"rows": rows}
    if interactive:
        tip["footer"] = "Clic gauche : choisir   ·   clic droit : retirer"
    return tip


GLYPH_KINDS = ((1, "Glyphes majeurs"), (2, "Glyphes mineurs"))


def draw_glyphs(ui, rect, glyphs):
    """MoP : glyphes majeurs et mineurs du personnage (export de l'addon)."""
    rect = pygame.Rect(rect)
    groups = [(label, [g for g in glyphs if g.get("type") == kind]) for kind, label in GLYPH_KINDS]
    groups = [(label, items) for label, items in groups if items]
    lines = sum(len(items) + 1 for _, items in groups)
    if not lines or rect.h < 60:
        return
    row = int(max(20, min(34, rect.h / lines)))
    size = row - 6
    yy = rect.y
    mouse = ui.mouse_pos()
    for label, items in groups:
        ui.text(label, "small", "gold", (rect.x + 2, yy + 2))
        yy += row
        for g in items:
            line = pygame.Rect(rect.x, yy, rect.w, row - 2)
            name = g.get("name") or ("Emplacement libre" if g.get("enabled") else "Emplacement verrouillé")
            filled = bool(g.get("spellID"))
            box = pygame.Rect(line.x + 4, line.y + 2, size, size)
            if filled:
                _talent_icon(ui, box, g.get("icon"), name, 1, 1, "taken", line.collidepoint(mouse), badge=False)
            else:
                pygame.draw.rect(ui.screen, (10, 10, 12), box, border_radius=size // 2)
                pygame.draw.rect(
                    ui.screen, (90, 86, 74) if g.get("enabled") else LOCKED, box, 1, border_radius=size // 2
                )
            ui.text(
                ui.fit(name, "small", line.w - size - 18),
                "small",
                "text" if filled else "gray",
                (box.right + 8, line.centery - 9),
            )
            yy += row


RUNE_SLOTS = {
    1: "Tête",
    5: "Torse",
    6: "Taille",
    7: "Jambes",
    8: "Pieds",
    9: "Poignets",
    10: "Mains",
    11: "Doigt",
    12: "Doigt",
    15: "Dos",
}


def draw_runes(ui, rect, slots):
    """Season of Discovery : une case par emplacement gravable (rune gravée, runes connues sur le total)."""
    rect = pygame.Rect(rect)
    _panel(ui, rect, 6)
    ui.screen.blit(paper.vertical_shade(rect.w, rect.h, 255, 255, (18, 17, 20)), rect.topleft)
    ui.text("Runes", "medium", "gold", (rect.x + 14, rect.y + 8))
    ui.text("gravées", "tiny", "light_gray", (rect.x + 14, rect.y + 36))
    x0 = rect.x + 100
    cell = min(150, (rect.w - 110) // max(1, len(slots)))
    size = min(44, rect.h - 24)
    mouse = ui.mouse_pos()
    for i, slot in enumerate(slots):
        area = pygame.Rect(x0 + i * cell, rect.y + 6, cell - 8, rect.h - 12)
        runes = slot.get("runes") or []
        engraved = next((r for r in runes if r.get("engraved")), None)
        known = sum(1 for r in runes if r.get("known"))
        box = pygame.Rect(area.x, area.y + (area.h - size) // 2, size, size)
        if engraved:
            _talent_icon(
                ui,
                box,
                engraved.get("icon"),
                engraved.get("name"),
                1,
                1,
                "taken",
                area.collidepoint(mouse),
                badge=False,
            )
        else:
            pygame.draw.rect(ui.screen, (10, 10, 12), box, border_radius=6)
            pygame.draw.rect(ui.screen, LOCKED, box, 1, border_radius=6)
        label = RUNE_SLOTS.get(slot.get("slot"), f"Emplacement {slot.get('slot')}")
        ui.text(ui.fit(label, "small", area.w - size - 10), "small", "text", (box.right + 8, area.y + 6))
        ui.text(f"{known}/{len(runes)}", "tiny", "green" if known else "gray", (box.right + 8, area.y + 30))
        ui.tip(area, lambda slot=slot, label=label: _rune_tip(slot, label))


def _rune_tip(slot, label):
    rows = [(label, C["gold"], "Runes")]
    for r in slot.get("runes") or []:
        state = "gravée" if r.get("engraved") else "connue" if r.get("known") else "à trouver"
        color = GOLD if r.get("engraved") else (255, 255, 255) if r.get("known") else C["gray"]
        rows.append((r.get("name") or "?", color, state))
    return {"rows": rows}


# ============================================================================================ Retail (C_Traits)
TRAIT_CHOICE, TRAIT_SUBTREE = 2, 3


def _retail_game(ui):
    """Tables du jeu Retail pour le texte des sorts (infobulles), lues en arrière-plan ; None sinon."""
    store = ui.__dict__.setdefault("_talent_game", {})
    key = ("_retail_", "*traits*")
    if key in store:
        return store[key] or None
    engine = getattr(ui, "engine3d", None)
    store[key] = False
    if engine is None:
        return None

    def run():
        try:
            assets = engine.assets("_retail_")
            for table in ("SpellEffect", "SpellAuraOptions", "SpellMisc"):
                assets.rows_by(table, "SpellID")
            assets.table("Spell")
            store[key] = {"assets": assets, "fallback": None, "texts": {}}
        except Exception:
            store[key] = False

    threading.Thread(target=run, daemon=True, name="talents-retail").start()
    return None


def split_trait_tree(tree):
    """Nœuds de l'arbre Retail en trois parties : classe, héros (sous-arbre actif), spécialisation. Classe et
    spécialisation sont séparées par le plus grand écart horizontal (deux blocs distincts dans le jeu)."""
    subs = tree.get("subs") or []
    hero = tree.get("heroID") or next((s.get("id") for s in subs if s.get("active")), 0)
    nodes = [n for n in tree.get("nodes") or [] if n.get("type") != TRAIT_SUBTREE and n.get("entries")]
    hero_nodes = [n for n in nodes if n.get("sub") and n.get("sub") == hero]
    main = [n for n in nodes if not n.get("sub")]
    xs = sorted({n.get("x", 0) for n in main})
    cut = None
    if len(xs) > 2:
        gaps = [(b - a, a) for a, b in zip(xs, xs[1:], strict=False)]
        widest, at = max(gaps)
        steps = sorted(g for g, _ in gaps)
        if widest > 1.5 * steps[len(steps) // 2]:
            cut = at
    class_nodes = [n for n in main if cut is None or n.get("x", 0) <= cut]
    spec_nodes = [n for n in main if cut is not None and n.get("x", 0) > cut]
    hero_name = next((s.get("name") for s in subs if s.get("id") == hero), "")
    return class_nodes, hero_nodes, spec_nodes, hero_name


def trait_points(nodes):
    """Points dépensés dans une partie (les rangs offerts par le jeu ne comptent pas)."""
    return sum(int(n.get("rank") or 0) for n in nodes if not n.get("free"))


def _trait_entry(node):
    entries = node.get("entries") or []
    return next((e for e in entries if e.get("id") == node.get("active")), None) or (entries[0] if entries else {})


def draw_trait_part(ui, panel, title, nodes, game, sim=None, part=""):
    """Une partie de l'arbre Retail : positions du jeu ramenées au cadre, liens, nœuds (choix : octogone).
    Avec `sim` (trait_sim.TraitSim) : rangs simulés, nœuds ouverts / fermés, clic gauche ajoute, clic droit retire."""
    panel = pygame.Rect(panel)
    _panel(ui, panel)
    ui.screen.blit(paper.vertical_shade(panel.w, panel.h, 255, 255, (16, 15, 19)), panel.topleft)
    ui.screen.blit(paper.vertical_shade(panel.w, 54, 230, 0), panel.topleft)
    points = sim.spent(part) if sim else trait_points(nodes)
    label = f"{points} / {sim.budget.get(part, 0)}" if sim else str(points)
    num = ui.text(
        label,
        "large",
        "gold" if points else "light_gray",
        (panel.right - 14, panel.y + 9),
        anchor="topright",
        shadow=True,
    )
    ui.title(ui.fit(title, "medium", max(40, num.x - panel.x - 24)), "medium", (panel.x + 14, panel.y + 12))
    if not nodes:
        ui.text("—", "medium", "gray", panel.center, anchor="center")
        return {}
    top, pad = 56, 26
    xs = [n.get("x", 0) for n in nodes]
    ys = [n.get("y", 0) for n in nodes]
    dx, dy = max(xs) - min(xs) or 1, max(ys) - min(ys) or 1
    inner_w, inner_h = panel.w - 2 * pad, panel.h - top - 2 * pad
    scale = min(inner_w / dx, inner_h / dy)
    pts = sorted({round(v) for v in xs + ys})
    steps = [b - a for a, b in zip(pts, pts[1:], strict=False) if b - a > 0] or [600]
    step = sorted(steps)[len(steps) // 2] * scale
    size = int(max(20, min(42, step * 0.66)))
    ox = panel.x + pad + (inner_w - dx * scale) / 2
    oy = panel.y + top + pad + (inner_h - dy * scale) / 2
    cells = {}
    ranks = {n["id"]: (sim.ranks[n["id"]] if sim else int(n.get("rank") or 0)) for n in nodes}
    for n in nodes:
        cx = ox + (n.get("x", 0) - min(xs)) * scale
        cy = oy + (n.get("y", 0) - min(ys)) * scale
        cells[n["id"]] = pygame.Rect(int(cx - size / 2), int(cy - size / 2), size, size)
    for n in nodes:  # liens d'abord, sous les nœuds
        for target in n.get("edges") or []:
            if target not in cells:
                continue
            a, b = cells[n["id"]], cells[target]
            on = ranks[n["id"]] > 0 and ranks[target] > 0
            for width, col in ((6, (0, 0, 0)), (2, ARROW_ON if on else ARROW_OFF)):
                pygame.draw.line(ui.screen, col, a.center, b.center, width)
    mouse = ui.mouse_pos()
    for n in nodes:
        cell = cells[n["id"]]
        entry = _trait_entry(dict(n, active=sim.active.get(n["id"])) if sim else n)
        rank, top_rank = ranks[n["id"]], int(n.get("max") or 1)
        if sim:
            blockers = sim.blockers(n["id"])
            state = "taken" if rank else ("open" if not blockers and sim.left(part) > 0 else "locked")
        else:
            blockers, state = [], "taken" if rank else "locked"
        _talent_icon(ui, cell, entry.get("icon"), entry.get("name"), rank, top_rank, state, cell.collidepoint(mouse))
        if n.get("type") == TRAIT_CHOICE:  # nœud à choix : liseré octogonal
            r, k = cell.inflate(8, 8), 7
            octo = [
                (r.x + k, r.y),
                (r.right - k, r.y),
                (r.right, r.y + k),
                (r.right, r.bottom - k),
                (r.right - k, r.bottom),
                (r.x + k, r.bottom),
                (r.x, r.bottom - k),
                (r.x, r.y + k),
            ]
            pygame.draw.polygon(ui.screen, GOLD if rank else (150, 120, 70), octo, 2)
        if sim:
            shown = dict(n, rank=rank, active=sim.active.get(n["id"]))
            ui.tip(cell.inflate(6, 6), lambda n=shown, b=blockers: _trait_tip(game, n, b, True))
            ui.click2(cell.inflate(6, 6), lambda nid=n["id"]: sim.add(nid), lambda nid=n["id"]: sim.remove(nid))
        else:
            ui.tip(cell.inflate(6, 6), lambda n=n: _trait_tip(game, n))
    return cells


def _trait_tip(game, node, blockers=(), interactive=False):
    rank, top_rank = int(node.get("rank") or 0), int(node.get("max") or 1)
    entries = node.get("entries") or []
    choice = node.get("type") == TRAIT_CHOICE and len(entries) > 1
    rows = [("Nœud à choix", C["label"], f"Rang {rank}/{top_rank}")] if choice else []
    for e in entries if choice else [_trait_entry(node)]:
        chosen = bool(rank) and e.get("id") == node.get("active")
        rows.append(
            (
                e.get("name") or "Talent",
                C["gold"] if chosen or not choice else C["light_gray"],
                ("choisi" if chosen else "") if choice else f"Rang {rank}/{top_rank}",
            )
        )
        desc = _spell_desc(game, e["spellID"]) if game and e.get("spellID") else ""
        if desc:
            rows.append((desc, (255, 255, 255), ""))
    if node.get("free"):
        rows.append(("Rang offert par le jeu", C["green"], ""))
    for reason in blockers:
        rows.append((reason, C["red"], ""))
    if interactive and not node.get("free"):
        rows.append(
            (
                "Clic gauche : ajouter un point" + ("  ·  sur un choix pris : l'autre talent" if choice else ""),
                C["gray"],
                "",
            )
        )
        rows.append(("Clic droit : retirer un point", C["gray"], ""))
    return {"rows": rows, "border": GOLD if rank >= top_rank else GREEN if rank else None}


def draw_trait_tree(ui, ctx, rect):
    """Retail : arbre de classe, sous-arbre de héros actif et arbre de spécialisation (export de l'addon)."""
    c, t = ctx.character, ctx.data.talents
    game = _retail_game(ui)
    class_nodes, hero_nodes, spec_nodes, hero_name = split_trait_tree(t["tree"])
    x, y, w, h = rect
    foot = 44
    area = pygame.Rect(x, y, w, h - foot - 8)
    gap = 14
    hero_w = int(area.w * 0.2) if hero_nodes else 0
    side = (area.w - hero_w - gap * (2 if hero_nodes else 1)) // 2
    draw_trait_part(
        ui,
        (area.x, area.y, side, area.h),
        CLASS_NAMES.get(c.class_file.upper(), c.class_name or "Classe"),
        class_nodes,
        game,
    )
    hx = area.x + side + gap
    if hero_nodes:
        draw_trait_part(ui, (hx, area.y, hero_w, area.h), hero_name or "Héros", hero_nodes, game)
        hx += hero_w + gap
    draw_trait_part(ui, (hx, area.y, area.right - hx, area.h), c.spec or "Spécialisation", spec_nodes, game)
    bar = pygame.Rect(x, y + h - foot, w, foot)
    _panel(ui, bar, 6)
    ui.screen.blit(paper.vertical_shade(bar.w, bar.h, 255, 255, (18, 17, 20)), bar.topleft)
    parts = [f"Classe : {trait_points(class_nodes)}", f"Spécialisation : {trait_points(spec_nodes)}"]
    if hero_nodes:
        parts.append(f"Héros : {trait_points(hero_nodes)}")
    ui.text("Points dépensés  ·  " + "  ·  ".join(parts), "small", "text", (bar.x + 14, bar.y + 13))
    if t.get("loadout"):
        calc_url = talent_calc_url(t["loadout"])
        ui.pill(
            (bar.right - 232, bar.y + 7, 222, 30),
            "Calculateur en ligne",
            False,
            lambda u=calc_url: ui._open_url(u),
        )


# ============================================================================================ onglet
def draw_talents_tab(ui, ctx, rect):
    x, y, w, h = rect
    c = ctx.character
    view = ui.state.setdefault("talent_view", "talents")
    # bandeau : personnage à gauche (pas dans le simulateur : la classe simulée est dans la rangée des classes),
    # sous-onglets à droite
    if view != "sim":
        ui.text(
            c.spec or CLASS_NAMES.get(c.class_file.upper(), c.class_name or ""),
            "large",
            c.class_color,
            (x + 4, y + 2),
            shadow=True,
        )
        ui.text(f"{c.class_name} · niveau {c.level}", "small", "light_gray", (x + 6, y + 34))
    px = x + w
    for key, label in reversed(VIEWS):
        pw = max(120, ui.width(label, "medium") + 40)
        px -= pw + 8
        ui.pill((px, y + 6, pw, 38), label, view == key, lambda k=key: ui.state.update(talent_view=k), font="medium")
    body = pygame.Rect(x, y + 60, w, h - 60)
    if view == "book":
        draw_spellbook(ui, ctx, body)
    elif view == "sim":
        draw_simulator(ui, ctx, body)
    else:
        draw_character_talents(ui, ctx, body)


def _legacy(ui, ctx, rect):
    """Retail ou tables illisibles : affichage de l'export de l'addon (ancien onglet)."""
    import tabs

    tabs.draw_talents_list(ui, ctx, rect)


def draw_character_talents(ui, ctx, rect):
    c, data = ctx.character, ctx.data
    folder = _folder()
    t = data.talents
    if (t.get("tree") or {}).get("nodes"):  # Retail : arbre moderne exporté par l'addon
        draw_trait_tree(ui, ctx, rect)
        return
    game = game_data(ui, folder, c.class_file)
    if game is None:
        _message(ui, rect, ["Lecture des arbres de talents dans les fichiers du jeu…"])
        return
    if not game or game.get("style") == "error":
        _legacy(ui, ctx, rect)
        return
    x, y, w, h = rect
    foot = 44
    area = pygame.Rect(x, y, w, h - foot - 8)
    runes = [s for s in t.get("runes") or [] if s.get("runes")]
    if runes and game["style"] == "trees":  # Season of Discovery : bande des runes sous les arbres
        band = 78
        area.h -= band + 10
        draw_runes(ui, pygame.Rect(x, area.bottom + 10, w, band), runes)
    if game["style"] == "trees":
        trees = game["trees"]
        ranks = td.ranks_from_export(trees, t.get("nodes"))
        available = td.points_at(c.level, folder)
        tiers = max([tt["tier"] for tree in trees for tt in tree["talents"]] + [6]) + 1
        gap = 14
        tw = (area.w - gap * (len(trees) - 1)) // max(1, len(trees))
        tabs_export = t.get("tabs") or []
        for i, tree in enumerate(trees):
            icon = tabs_export[i].get("icon") if i < len(tabs_export) else None
            draw_tree(
                ui,
                (area.x + i * (tw + gap), area.y, tw, area.h),
                tree,
                ranks,
                game,
                folder,
                available=available,
                trees=trees,
                tiers=tiers,
                export_icon=icon,
            )
        used = td.spent(trees, ranks)
        summary = [(f"{td.tree_points(tree, ranks)}", tree["name"]) for tree in trees]
        _footer(
            ui,
            (x, y + h - foot, w, foot),
            used,
            available,
            " / ".join(p for p, _ in summary),
            ctx,
            ranks=ranks,
            trees=trees,
        )
        if not t.get("nodes"):
            ui.text(
                "Talents du personnage pas encore exportés (/ha save en jeu) : arbres vides.",
                "small",
                "orange",
                (x + 6, y + h - foot - 4),
                anchor="bottomleft",
            )
    else:
        choices = td.mop_choices_from_export(t.get("nodes"))
        draw_tiers(ui, area, game, choices, c.level, current_spec=c.spec or "", glyphs=t.get("glyphs"))
        _footer(
            ui,
            (x, y + h - foot, w, foot),
            len(choices),
            sum(1 for lv in td.MOP_LEVELS if c.level >= lv),
            "",
            ctx,
            mop=choices,
        )


def _footer(ui, rect, used, available, detail, ctx, ranks=None, trees=None, mop=None):
    x, y, w, h = rect
    _panel(ui, rect, 6)
    ui.screen.blit(paper.vertical_shade(w, h, 255, 255, (18, 17, 20)), (x, y))
    left = max(0, available - used)
    ui.text(f"Points dépensés : {used}" + (f"  ({detail})" if detail else ""), "small", "text", (x + 14, y + 13))
    ui.text(f"Points restants : {left}", "small", "green" if left else "light_gray", (x + 330, y + 13))
    bx = x + w - 10
    loadout = ctx.data.talents.get("loadout")
    if loadout:
        bx -= 230
        talent_url = talent_calc_url(loadout)
        ui.pill((bx, y + 7, 222, 30), "Calculateur en ligne", False, lambda u=talent_url: ui._open_url(u))
    bx -= 250

    def to_sim():
        sim = _sim_state(ui, ctx)
        cls = ctx.character.class_file.upper()
        sim["class"] = cls
        if ranks is not None:
            sim["ranks"][cls] = dict(ranks)
        if mop is not None:
            sim["mop"][cls] = dict(mop)
        ui.state["talent_view"] = "sim"

    ui.pill((bx, y + 7, 242, 30), "Ouvrir dans le simulateur", False, to_sim)


# ============================================================================================ simulateur
def _sim_state(ui, ctx):
    sim = ui.state.setdefault("talent_sim", {})
    sim.setdefault("class", ctx.character.class_file.upper() or "WARRIOR")
    sim.setdefault("level", "max")
    sim.setdefault("ranks", {})
    sim.setdefault("mop", {})
    return sim


def _retail_sim(ui, ctx):
    """Simulateur Retail de l'arbre exporté (refait quand l'export change : autre spé, nouveaux talents)."""
    import trait_sim

    tree = ctx.data.talents.get("tree") or {}
    class_nodes, hero_nodes, spec_nodes, hero_name = split_trait_tree(tree)
    key = (
        ctx.character.class_file,
        ctx.character.spec,
        tuple((n["id"], n.get("rank"), n.get("active")) for n in tree.get("nodes") or []),
    )
    held = ui.__dict__.get("_trait_sim")
    if not held or held[0] != key:
        sim = trait_sim.TraitSim(tree, {"class": class_nodes, "hero": hero_nodes, "spec": spec_nodes})
        held = ui.__dict__["_trait_sim"] = (key, sim, (class_nodes, hero_nodes, spec_nodes, hero_name))
    return held[1], held[2]


def draw_retail_simulator(ui, ctx, rect):
    """Retail : l'arbre du personnage, modifiable (classe, héros actif, spécialisation), avec les règles du jeu."""
    c, t = ctx.character, ctx.data.talents
    if not (t.get("tree") or {}).get("nodes"):
        _message(
            ui, rect, ["Arbre de talents pas encore exporté.", "En jeu : /ha save (addon à jour), puis Actualiser."]
        )
        return
    sim, (class_nodes, hero_nodes, spec_nodes, hero_name) = _retail_sim(ui, ctx)
    game = _retail_game(ui)
    x, y, w, h = rect
    foot = 44
    area = pygame.Rect(x, y, w, h - foot - 8)
    gap = 14
    hero_w = int(area.w * 0.2) if hero_nodes else 0
    side = (area.w - hero_w - gap * (2 if hero_nodes else 1)) // 2
    draw_trait_part(
        ui,
        (area.x, area.y, side, area.h),
        CLASS_NAMES.get(c.class_file.upper(), c.class_name or "Classe"),
        class_nodes,
        game,
        sim,
        "class",
    )
    hx = area.x + side + gap
    if hero_nodes:
        draw_trait_part(ui, (hx, area.y, hero_w, area.h), hero_name or "Héros", hero_nodes, game, sim, "hero")
        hx += hero_w + gap
    draw_trait_part(
        ui, (hx, area.y, area.right - hx, area.h), c.spec or "Spécialisation", spec_nodes, game, sim, "spec"
    )
    bar = pygame.Rect(x, y + h - foot, w, foot)
    _panel(ui, bar, 6)
    ui.screen.blit(paper.vertical_shade(bar.w, bar.h, 255, 255, (18, 17, 20)), bar.topleft)
    parts = [f"classe {sim.left('class')}", f"spé {sim.left('spec')}"] + (
        [f"héros {sim.left('hero')}"] if hero_nodes else []
    )
    ui.text(
        "Points restants : " + "  ·  ".join(parts) + ("   (modifié)" if sim.changed() else ""),
        "small",
        "green" if sim.changed() else "text",
        (bar.x + 14, bar.y + 13),
    )
    ui.pill((bar.right - 200, bar.y + 7, 190, 30), "Tout vider", False, sim.clear)
    ui.pill((bar.right - 450, bar.y + 7, 240, 30), "Reprendre mes talents", False, sim.reset)
    if not (t.get("tree") or {}).get("currency"):
        ui.text(
            "Budget : points dépensés par le personnage (addon à mettre à jour pour le total exact).",
            "tiny",
            "orange",
            (x + 6, bar.y - 4),
            anchor="bottomleft",
        )


def draw_simulator(ui, ctx, rect):
    c = ctx.character
    folder = _folder()
    style = td.STYLE.get(folder)
    if folder == "_retail_":
        draw_retail_simulator(ui, ctx, rect)
        return
    if style not in ("trees", "tiers"):
        _message(
            ui,
            rect,
            [
                "Simulateur des arbres modernes : pas encore disponible pour cette version.",
                "Le calculateur en ligne reste accessible depuis l'onglet Talents.",
            ],
        )
        return
    sim = _sim_state(ui, ctx)
    classes = TREE_CLASSES if style == "trees" else TIER_CLASSES
    if sim["class"] not in classes:
        sim["class"] = classes[0]
    x, y, w, h = rect
    # classes : une pastille par classe, à la couleur de la classe
    from character import CLASS_COLORS

    cw = (w - 8 * (len(classes) - 1)) / len(classes)
    for i, cls in enumerate(classes):
        r = pygame.Rect(int(x + i * (cw + 8)), y, int(cw), 34)
        active = sim["class"] == cls
        color = CLASS_COLORS.get(cls, (255, 255, 255))
        pygame.draw.rect(ui.screen, (30, 28, 26) if active else (18, 18, 21), r, border_radius=6)
        if active:
            ui.screen.blit(paper.vertical_shade(r.w, r.h, 70, 0, color), r.topleft)
        pygame.draw.rect(ui.screen, color if active else (64, 62, 60), r, 2 if active else 1, border_radius=6)
        ui.text(
            ui.fit(CLASS_NAMES[cls], "small", r.w - 10),
            "small",
            color if active else "light_gray",
            r.center,
            anchor="center",
        )
        ui.click(r, lambda cls=cls: sim.update({"class": cls}))
    cls = sim["class"]
    max_level = td.MAX_LEVEL.get(folder, 60)
    own = cls == c.class_file.upper()
    level = c.level if sim["level"] == "char" and own else max_level
    ty = y + 44
    game = game_data(ui, folder, cls)
    ui.pill(
        (x, ty, 210, 32),
        f"Niveau maximum ({max_level})",
        level == max_level and sim["level"] == "max",
        lambda: sim.update(level="max"),
    )
    if own:
        ui.pill(
            (x + 218, ty, 230, 32),
            f"Niveau du personnage ({c.level})",
            sim["level"] == "char",
            lambda: sim.update(level="char"),
        )
    if game is None:
        _message(ui, pygame.Rect(x, ty + 44, w, h - 44 - 44), ["Lecture des arbres dans les fichiers du jeu…"])
        return
    if not game or game.get("style") == "error":
        _message(
            ui,
            pygame.Rect(x, ty + 44, w, h - 88),
            ["Arbres de talents illisibles pour cette version", (game or {}).get("error", "")],
        )
        return
    area = pygame.Rect(x, ty + 44, w, h - 44 - 52)
    if game["style"] == "trees":
        ranks = sim["ranks"].setdefault(cls, {})
        trees = game["trees"]
        available = td.points_at(level, folder)
        used = td.spent(trees, ranks)
        left = available - used
        ui.title(
            f"Points restants : {max(0, left)}",
            "medium",
            (x + w - 8, ty + 4),
            anchor="topright",
            color="green" if left > 0 else None,
        )

        def change(kind, tree, talent):
            if kind == "add":
                td.add_point(trees, tree, talent, ranks, available)
            else:
                td.remove_point(tree, talent, ranks)

        tiers = max([tt["tier"] for tree in trees for tt in tree["talents"]] + [6]) + 1
        gap = 14
        tw = (area.w - gap * (len(trees) - 1)) // max(1, len(trees))
        for i, tree in enumerate(trees):
            draw_tree(
                ui,
                (area.x + i * (tw + gap), area.y, tw, area.h),
                tree,
                ranks,
                game,
                folder,
                available=available,
                trees=trees,
                tiers=tiers,
                interactive=True,
                on_change=change,
                on_reset=lambda tree=tree: td.reset_tree(tree, ranks),
            )
        bar = pygame.Rect(x, y + h - 44, w, 44)
        _panel(ui, bar, 6)
        ui.screen.blit(paper.vertical_shade(bar.w, bar.h, 255, 255, (18, 17, 20)), bar.topleft)
        parts = " / ".join(str(td.tree_points(tree, ranks)) for tree in trees)
        ui.text(
            f"{CLASS_NAMES[cls]}  ·  {parts}  ·  {used} / {available} points  ·  niveau {level}",
            "small",
            "text",
            (bar.x + 14, bar.y + 13),
        )
        ui.pill((bar.right - 200, bar.y + 7, 190, 30), "Tout réinitialiser", False, ranks.clear)
        if own:
            mine = td.ranks_from_export(trees, ctx.data.talents.get("nodes"))
            ui.pill(
                (bar.right - 450, bar.y + 7, 240, 30),
                "Reprendre mes talents",
                False,
                lambda: (ranks.clear(), ranks.update(mine)),
            )
    else:
        choices = sim["mop"].setdefault(cls, {})

        def pick(tier, col, need):
            if col is None:
                choices.pop(tier, None)
            elif level >= need:
                choices[tier] = col

        draw_tiers(ui, area, game, choices, level, interactive=True, on_pick=pick)
        bar = pygame.Rect(x, y + h - 44, w, 44)
        _panel(ui, bar, 6)
        ui.screen.blit(paper.vertical_shade(bar.w, bar.h, 255, 255, (18, 17, 20)), bar.topleft)
        ui.text(
            f"{CLASS_NAMES[cls]}  ·  {len(choices)} talents choisis  ·  niveau {level}",
            "small",
            "text",
            (bar.x + 14, bar.y + 13),
        )
        ui.pill((bar.right - 200, bar.y + 7, 190, 30), "Tout réinitialiser", False, choices.clear)
        if own:
            mine = td.mop_choices_from_export(ctx.data.talents.get("nodes"))
            ui.pill(
                (bar.right - 450, bar.y + 7, 240, 30),
                "Reprendre mes talents",
                False,
                lambda: (choices.clear(), choices.update(mine)),
            )


# ============================================================================================ grimoire
PER_PAGE_ROWS, PER_PAGE_COLS = 6, 2


def draw_spellbook(ui, ctx, rect):
    data = ctx.data
    book = data.spellbook
    x, y, w, h = rect
    if not book:
        _message(ui, rect, ["Grimoire non exporté", "(tapez /ha save en jeu)"])
        return
    line_index = min(ui.state.get("spell_line", 0), len(book) - 1)
    game = game_data(ui, _folder(), ctx.character.class_file)  # icônes des onglets + textes des sorts
    book_icons = game.get("book_icons", {}) if isinstance(game, dict) else {}
    query = ui.input_box((x + 4, y, 320, 30), "spell_search", "Rechercher un sort…")
    ui.text(f"{data.spell_count()} sorts", "small", "light_gray", (x + 336, y + 6))
    spells = [s for s in book[line_index]["spells"] if query in s["name"].lower()]

    # livre : couverture de cuir, deux pages de parchemin, signets des écoles à droite
    tab_w = 58
    bh = h - 44
    bw = min(w - tab_w - 10, int(bh * 1.62))
    bx = x + (w - tab_w - bw) // 2
    by = y + 40
    cover = pygame.Rect(bx, by, bw, bh)
    pygame.draw.rect(ui.screen, (0, 0, 0), cover.move(5, 7), border_radius=14)
    ui.screen.blit(paper.rounded(paper.leather(bw, bh), 14), cover.topleft)
    pygame.draw.rect(ui.screen, (150, 110, 50), cover, 2, border_radius=14)
    pygame.draw.rect(ui.screen, (90, 62, 30), cover.inflate(-14, -14), 1, border_radius=10)
    paper.corner_ornaments(ui.screen, cover.inflate(-10, -10), (200, 160, 80), 22)

    # signets (onglets des écoles de sorts), comme ceux du jeu sur le bord du livre
    sy = by + 30
    for i, line in enumerate(book):
        r = pygame.Rect(cover.right - 6, sy, tab_w, 48)
        active = i == line_index
        ribbon = pygame.Rect(r.x, r.y, r.w + (8 if active else 0), r.h)
        pygame.draw.rect(ui.screen, (0, 0, 0), ribbon.move(2, 3), border_radius=6)
        ui.screen.blit(paper.rounded(paper.leather(ribbon.w, ribbon.h, seed=11 + i), 6), ribbon.topleft)
        pygame.draw.rect(ui.screen, GOLD if active else (130, 96, 46), ribbon, 2 if active else 1, border_radius=6)
        kind, ident = _line_icon(line, book_icons)
        ui.icon(
            kind, ident, (ribbon.x + 14, ribbon.y + 7, 34, 34), border=GOLD if active else None, fallback=line["name"]
        )
        ui.tip(ribbon, {"rows": [(line["name"], C["gold"], f"{len(line['spells'])} sorts")]})
        ui.click(ribbon, lambda i=i: (ui.state.update(spell_line=i), ui.state.update(spell_page=0)))
        sy += 54
        if sy + 48 > cover.bottom - 20:
            break

    inner = cover.inflate(-36, -34)
    page_w = inner.w // 2
    pages = [
        pygame.Rect(inner.x, inner.y, page_w - 2, inner.h),
        pygame.Rect(inner.x + page_w + 2, inner.y, page_w - 2, inner.h),
    ]
    for i, page in enumerate(pages):
        pygame.draw.rect(ui.screen, (40, 26, 14), page.move(0, 3), border_radius=6)  # tranche des pages
        ui.screen.blit(paper.rounded(paper.parchment(page.w, page.h, seed=21 + i, strength=0.8), 6), page.topleft)
    spine = pygame.Rect(inner.x + page_w - 22, inner.y, 44, inner.h)  # creux de la reliure
    ui.screen.blit(_spine_shadow(spine.w, spine.h), spine.topleft)

    per_page = PER_PAGE_ROWS * PER_PAGE_COLS
    total_pages = max(1, (len(spells) + per_page - 1) // per_page)
    spread = min(ui.state.get("spell_page", 0), (total_pages - 1) // 2)
    ui.state["spell_page"] = spread
    ink, soft = paper.INK, paper.INK_SOFT
    for side, page in enumerate(pages):
        number = spread * 2 + side
        if side == 0:
            ui.title(
                ui.fit(book[line_index]["name"], "medium", page.w - 60),
                "medium",
                (page.centerx, page.y + 14),
                anchor="midtop",
                color=(92, 56, 20),
            )
            pygame.draw.line(ui.screen, (150, 116, 70), (page.x + 40, page.y + 42), (page.right - 40, page.y + 42))
        chunk = spells[number * per_page : (number + 1) * per_page]
        top = page.y + 56
        col_w = (page.w - 40) // PER_PAGE_COLS
        row_h = (page.h - 56 - 40) // PER_PAGE_ROWS
        for k, spell in enumerate(chunk):
            cell = pygame.Rect(
                page.x + 20 + (k % PER_PAGE_COLS) * col_w, top + (k // PER_PAGE_COLS) * row_h, col_w - 8, row_h - 6
            )
            hovered = _hover(cell)
            if hovered:
                hl = pygame.Surface(cell.size, pygame.SRCALPHA)
                hl.fill((120, 80, 20, 40))
                ui.screen.blit(hl, cell.topleft)
            size = min(44, cell.h - 8)
            icon = pygame.Rect(cell.x + 4, cell.centery - size // 2, size, size)
            pygame.draw.rect(ui.screen, (60, 40, 20), icon.inflate(6, 6), border_radius=5)
            kind_icon, ident = ("icon", spell["icon"]) if spell.get("icon") else ("spell", spell.get("id"))
            ui.icon(
                kind_icon,
                ident,
                icon,
                border=(130, 96, 46) if spell.get("passive") else (196, 150, 70),
                fallback=spell["name"],
            )
            name_x = icon.right + 10
            _ink(ui, spell["name"], "small", ink, (name_x, cell.centery - 18), cell.right - name_x - 4)
            kind = "Passif" if spell.get("passive") else ""
            if spell.get("rank"):
                kind = f"{spell['rank']}" + (f" · {kind}" if kind else "")
            if kind:
                ui.text(ui.fit(kind, "tiny", cell.right - name_x - 4), "tiny", soft, (name_x, cell.centery + 4))
            ui.tip(cell, lambda spell=spell: _spell_tip(ui, spell))
            ui.link(cell, spell_url(spell.get("id")))
        ui.text(str(number + 1), "small", soft, (page.centerx, page.bottom - 26), anchor="midtop")
    if not spells:
        _message(ui, pages[1], ["Aucun sort ne correspond"])
    # coins de page cornés : page précédente / suivante
    for side, (enabled, delta) in enumerate(((spread > 0, -1), (spread * 2 + 2 < total_pages, 1))):
        page = pages[side]
        corner = (
            pygame.Rect(page.x + 6, page.bottom - 40, 34, 34)
            if side == 0
            else pygame.Rect(page.right - 40, page.bottom - 40, 34, 34)
        )
        color = (120, 70, 20) if enabled else (190, 170, 130)
        if enabled and _hover(corner):
            color = (170, 100, 20)
        cx, cy = corner.center
        d = -1 if side == 0 else 1
        pygame.draw.polygon(ui.screen, color, [(cx - 7 * d, cy - 10), (cx + 8 * d, cy), (cx - 7 * d, cy + 10)])
        if enabled:
            ui.click(
                corner, lambda delta=delta: ui.state.update(spell_page=max(0, ui.state.get("spell_page", 0) + delta))
            )
            ui.tip(corner, {"rows": [("Page précédente" if delta < 0 else "Page suivante", C["gold"], "")]})


def _ink(ui, text, font, color, pos, max_width):
    """Texte à l'encre sur le parchemin : police des titres, sans ombre ni contour ; un cran plus petite si le nom
    est trop long, raccourci seulement en dernier recours."""
    f = ui.title_font(font)
    text = ui._glyphs(text)
    if f.size(text)[0] > max_width and font == "small":
        f = ui.title_font("tiny")
        pos = (pos[0], pos[1] + 2)
    if f.size(text)[0] > max_width:
        while text and f.size(text + "…")[0] > max_width:
            text = text[:-1]
        text += "…"
    ui.screen.blit(f.render(text, True, color), pos)


def _line_icon(line, book_icons):
    """Icône d'un onglet du grimoire : celle exportée par l'addon (icône de l'onglet dans le jeu), sinon celle des
    tables du jeu pour ce nom d'onglet, sinon le premier sort."""
    if line.get("icon"):
        return "icon", line["icon"]
    found = book_icons.get(td.book_key(line.get("name", "")))
    if found:
        return "icon", found
    if line.get("iconName"):
        return "icon", line["iconName"]
    first = next((s for s in line["spells"] if s.get("icon") or s.get("id")), {})
    return ("icon", first["icon"]) if first.get("icon") else ("spell", first.get("id"))


def _spine_shadow(w, h):
    key = ("spine", w, h)
    cache = paper._CACHE
    if key not in cache:
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        for i in range(w):
            d = abs(i - w / 2) / (w / 2)
            pygame.draw.line(surf, (40, 22, 8, int(150 * (1 - d) ** 1.6)), (i, 0), (i, h))
        cache[key] = surf
    return cache[key]


def _spell_tip(ui, spell):
    rows = [(spell["name"], C["gold"], spell.get("rank") or "")]
    rows.append(("Passif" if spell.get("passive") else "Sort actif", C["light_gray"], ""))
    c = None
    try:
        import features

        folder = features.current_folder()
        store = ui.__dict__.get("_talent_game", {})
        c = next((g for (f, _), g in store.items() if f == folder and isinstance(g, dict) and g.get("assets")), None)
    except Exception:
        c = None
    if c and spell.get("id"):
        desc = _spell_desc(c, int(spell["id"]))
        if desc:
            rows.append((desc, (255, 255, 255), ""))
    return {"rows": rows, "footer": "Clic : ouvrir sur Wowhead"}
