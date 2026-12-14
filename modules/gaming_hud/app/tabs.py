"""
Contenu des onglets de WoW Assistant (sauf Personnage, qui est dans ui.py).
Chaque fonction reçoit l'interface (ui), le contexte (ctx) et le rectangle de contenu.
"""

import i18n
import paper
import pygame
from character import Character
from tabutil import format_age
from tabutil import hover as _hover
from tabutil import message as _message
from theme import QUALITY_COLORS, C
from wowhead import item_url, quest_url, spell_url, talent_calc_url

# ===========================================================================
#  Talents et grimoire
# ===========================================================================
TREE_CELL, TREE_ICON, TREE_GAP = 46, 36, 8  # pas de la grille, taille des icônes, écart entre arbres


def _arrow(ui, color, start, end):
    pygame.draw.line(ui.screen, color, start, end, 3)


def _derive_talent_tabs(t):
    """Anciens exports Classic / TBC : talents placés (arbre, x, y) mais sans la liste des arbres. On la refait
    à partir des talents (nom de l'arbre, points dépensés) pour afficher les 3 arbres comme dans le jeu."""
    nodes = t.get("nodes") or []
    if t.get("tabs") or not nodes or not all(n.get("tab") and n.get("x") and n.get("y") for n in nodes):
        return
    tabs = []
    for index in range(1, max(n["tab"] for n in nodes) + 1):
        mine = [n for n in nodes if n["tab"] == index]
        tabs.append(
            {
                "name": next((n.get("tree") for n in mine if n.get("tree")), f"Arbre {index}"),
                "points": sum(n.get("rank", 0) for n in mine),
            }
        )
    t["tabs"] = tabs


def _fill_talent_icons(ui, c, t):
    """Classic / TBC : icônes des talents et des arbres retrouvées dans les tables du jeu (une fois, en
    arrière-plan)."""
    import threading

    import features

    done = ui.__dict__.setdefault("_talent_icons_done", set())
    key = (features.current_folder(), c.realm, c.name)
    if key in done or not ui.icons.local_ready():
        return
    done.add(key)
    threading.Thread(
        target=ui.icons.local_ids.talent_icons,
        daemon=True,
        args=(c.class_file, t["nodes"], t["tabs"], features.current_folder()),
    ).start()


def draw_talent_trees(ui, t, area):
    """Classic / TBC : 3 arbres côte à côte, rangées × 4 colonnes ; talents pris en couleur (doré au rang maximal),
    les autres assombris ; flèches des prérequis. Icônes : numéro de fichier du jeu, nom lu sur Wowhead."""
    tabs = t["tabs"]
    tree_w = (area.w - TREE_GAP * (len(tabs) - 1)) // max(1, len(tabs))
    tiers = max([n.get("y", 1) for n in t["nodes"]] + [1])
    content_h = 40 + tiers * TREE_CELL + 6
    top = ui.scroll_begin("talents", area, content_h)
    for index, tab in enumerate(tabs, 1):
        ox = area.x + (index - 1) * (tree_w + TREE_GAP)
        panel = pygame.Rect(ox, top, tree_w, content_h)
        pygame.draw.rect(ui.screen, (14, 14, 18), panel, border_radius=6)
        pygame.draw.rect(ui.screen, C["frame"], panel, 1, border_radius=6)
        ui.icon(
            "icon", tab.get("icon") or tab.get("iconName"), (ox + 6, top + 6, 26, 26), fallback=tab.get("name", "?")
        )
        ui.text(ui.fit(tab.get("name", ""), "small", tree_w - 76), "small", "gold", (ox + 38, top + 10))
        ui.text(str(tab.get("points", 0)), "small", "text", (panel.right - 8, top + 10), anchor="topright")
        left = ox + (tree_w - 4 * TREE_CELL) // 2 + (TREE_CELL - TREE_ICON) // 2
        mine = [n for n in t["nodes"] if n.get("tab") == index]
        cells, by_cell = {}, {}
        for n in mine:
            key = (n.get("x", 1), n.get("y", 1))
            cells[key] = pygame.Rect(
                left + (key[0] - 1) * TREE_CELL, top + 40 + (key[1] - 1) * TREE_CELL, TREE_ICON, TREE_ICON
            )
            by_cell[key] = n
        for n in mine:  # flèches d'abord, sous les icônes
            req_key = (n.get("reqX"), n.get("reqY"))
            req = cells.get(req_key)
            if not req:
                continue
            cell = cells[(n.get("x", 1), n.get("y", 1))]
            done = by_cell[req_key].get("rank", 0) >= by_cell[req_key].get("maxRank", 1)
            color = C["gold"] if done else C["frame_hi"]
            if req.centerx == cell.centerx:
                _arrow(ui, color, (req.centerx, req.bottom), (cell.centerx, cell.y - 1))
            elif req.centery == cell.centery:  # même rangée : flèche horizontale
                _arrow(
                    ui,
                    color,
                    (req.right, req.centery) if cell.x > req.x else (req.x, req.centery),
                    (cell.x - 1, cell.centery) if cell.x > req.x else (cell.right + 1, cell.centery),
                )
            else:  # en équerre : de côté, puis vers le bas
                corner = (cell.centerx, req.centery)
                _arrow(ui, color, (req.right, req.centery) if cell.x > req.x else (req.x, req.centery), corner)
                _arrow(ui, color, corner, (cell.centerx, cell.y - 1))
        for n in mine:
            cell = cells[(n.get("x", 1), n.get("y", 1))]
            rank, max_rank = n.get("rank", 0), n.get("maxRank", 1)
            border = C["gold"] if rank >= max_rank else C["green"] if rank else C["frame"]
            ui.icon("icon", n.get("icon") or n.get("iconName"), cell, border=border, fallback=n.get("name", "?"))
            if not rank:  # pas pris : assombri comme dans le jeu
                shade = pygame.Surface(cell.size, pygame.SRCALPHA)
                shade.fill((0, 0, 0, 160))
                ui.screen.blit(shade, cell.topleft)
            else:  # rang dans un petit encart, en bas à droite
                badge = pygame.Rect(cell.right - 12, cell.bottom - 10, 16, 14)
                pygame.draw.rect(ui.screen, (8, 8, 10), badge, border_radius=3)
                pygame.draw.rect(ui.screen, border, badge, 1, border_radius=3)
                ui.text(str(rank), "tiny", "gold" if rank >= max_rank else "green", badge.center, anchor="center")
            ui.tip(
                cell,
                {
                    "rows": [
                        (n.get("name", ""), C["gold"], ""),
                        (f"Rang {rank}/{max_rank}", C["text"], ""),
                        (f"Arbre : {n.get('tree') or tab.get('name', '')}", C["light_gray"], ""),
                    ]
                },
            )
    ui.scroll_end()


def draw_talents_list(ui, ctx, rect):
    """Talents tels qu'exportés par l'addon, sans le grimoire (Retail, ou tables du jeu illisibles)."""
    draw_talents(ui, ctx, rect, with_book=False)


def draw_talents(ui, ctx, rect, with_book=True):
    x, y, w, h = rect
    c, data = ctx.character, ctx.data
    _derive_talent_tabs(data.talents)
    trees = bool(data.talents.get("tabs") and data.talents["nodes"])  # Classic / TBC : 3 arbres, plus large
    lw = 3 * 4 * TREE_CELL + 2 * TREE_GAP + 3 * 12 + 20 if trees else 520
    if not with_book:
        lw = w
    left = (x, y, lw, h)
    right = (x + lw + 16, y, w - lw - 16, h)

    # ---------------- Talents
    t = data.talents
    ui.frame(left, "Talents")
    ui.text(c.spec or "Spécialisation inconnue", "large", c.class_color, (x + 16, y + 48), shadow=True)
    ui.text(f"{c.class_name} · niveau {c.level}", "small", "light_gray", (x + 16, y + 80))
    info = f"Points dépensés : {t['points']}"
    if t.get("hero"):
        info += f"   ·   Héros : {t['hero']}"
    if t.get("trees") and not trees:  # points par arbre : déjà en tête de chaque arbre
        info += f"   ·   {t['trees']}"
    ui.text(ui.fit(info, "small", lw - 32), "small", "label", (x + 16, y + 102))
    if t.get("loadout"):
        url = talent_calc_url(t["loadout"])
        ui.pill((x + 16, y + 126, 310, 28), "Ouvrir dans le calculateur Wowhead", False, lambda u=url: ui._open_url(u))

    area = pygame.Rect(x + 10, y + 166, 500, h - 178)
    nodes = t["nodes"]
    if t.get("tabs") and nodes:  # Classic / TBC : les 3 arbres comme dans le jeu
        if any(not n.get("icon") and not n.get("iconName") for n in nodes):
            _fill_talent_icons(ui, c, t)
        draw_talent_trees(ui, t, pygame.Rect(x + 10, y + 130, lw - 20, h - 142))
    elif not nodes:
        _message(ui, area, ["Aucun talent exporté", "(niveau < 10, ou tapez /ha save en jeu)"])
    else:
        top = ui.scroll_begin("talents", area, len(nodes) * 44)
        for i, node in enumerate(nodes):
            ry = top + i * 44
            if ry + 44 < area.y or ry > area.bottom:
                continue
            row = pygame.Rect(area.x, ry, area.w - 12, 40)
            if _hover(row):
                pygame.draw.rect(ui.screen, C["row_hover"], row, border_radius=4)
            maxed = node.get("rank", 1) >= node.get("maxRank", 1)
            ui.icon(
                "spell",
                node.get("spellID"),
                (area.x + 4, ry + 2, 36, 36),
                border=C["gold"] if maxed else C["frame_hi"],
                fallback=node.get("name", "?"),
            )
            ui.text(
                ui.fit(node.get("name") or f"Sort {node.get('spellID')}", "small", 340),
                "small",
                "text",
                (area.x + 50, ry + 11),
            )
            ui.text(
                f"{node.get('rank', 1)}/{node.get('maxRank', 1)}",
                "small",
                "gold" if maxed else "light_gray",
                (area.right - 22, ry + 11),
                anchor="topright",
            )
            rows = [
                (node.get("name", ""), C["gold"], ""),
                (f"Rang {node.get('rank', 1)}/{node.get('maxRank', 1)}", C["text"], ""),
            ]
            if node.get("tree"):
                rows.append((f"Arbre : {node['tree']}", C["light_gray"], ""))
            if node.get("spellID"):
                ui.tip(row, {"rows": rows, "footer": "Clic : ouvrir sur Wowhead"})
                ui.link(row, spell_url(node.get("spellID")))
            else:  # Classic / TBC : le jeu ne donne pas l'identifiant du sort
                ui.tip(row, {"rows": rows})
        ui.scroll_end()

    # ---------------- Grimoire
    if not with_book:
        return
    book = data.spellbook
    ui.frame(right, f"Grimoire ({data.spell_count()} sorts)")
    if not book:
        _message(ui, right, ["Grimoire non exporté", "(tapez /ha save en jeu)"])
        return
    px, py = right[0] + 16, right[1] + 48
    line_index = min(ui.state["spell_line"], len(book) - 1)
    for i, line in enumerate(book):
        pw = max(90, ui.width(line["name"], "small") + 26)
        ui.pill((px, py, pw, 28), line["name"], i == line_index, lambda i=i: ui.state.update(spell_line=i))
        px += pw + 6
    query = ui.input_box((right[0] + 16, right[1] + 86, 320, 28), "spell_search", "Rechercher un sort…")

    spells = [s for s in book[line_index]["spells"] if query in s["name"].lower()]
    area = pygame.Rect(right[0] + 10, right[1] + 126, right[2] - 20, h - 138)
    cols = 3
    cell_w = (area.w - 14) // cols
    rows = (len(spells) + cols - 1) // cols
    top = ui.scroll_begin("spellbook", area, rows * 46)
    for i, spell in enumerate(spells):
        ry = top + (i // cols) * 46
        if ry + 46 < area.y or ry > area.bottom:
            continue
        cell = pygame.Rect(area.x + (i % cols) * cell_w, ry, cell_w - 6, 42)
        if _hover(cell):
            pygame.draw.rect(ui.screen, C["row_hover"], cell, border_radius=4)
        # icône lue dans les fichiers du jeu quand l'addon donne son numéro de fichier, sinon par le sort (Wowhead)
        kind_icon, ident = ("icon", spell["icon"]) if spell.get("icon") else ("spell", spell.get("id"))
        ui.icon(
            kind_icon,
            ident,
            (cell.x + 4, cell.y + 3, 36, 36),
            border=C["frame"] if spell.get("passive") else C["light_gray"],
            fallback=spell["name"],
        )
        ui.text(ui.fit(spell["name"], "small", cell.w - 56), "small", "text", (cell.x + 48, cell.y + 5))
        kind = "Passif" if spell.get("passive") else "Actif"
        if spell.get("rank"):  # Classic / TBC : rang le plus haut appris
            kind = f"{spell['rank']} · {kind}"
        ui.text(ui.fit(kind, "tiny", cell.w - 56), "tiny", "gray", (cell.x + 48, cell.y + 24))
        ui.tip(
            cell,
            {
                "rows": [
                    (spell["name"], C["gold"], ""),
                    (
                        kind if spell.get("rank") else ("Passif" if spell.get("passive") else "Sort actif"),
                        C["light_gray"],
                        "",
                    ),
                ],
                "footer": "Clic : ouvrir sur Wowhead",
            },
        )
        ui.link(cell, spell_url(spell.get("id")))
    ui.scroll_end()
    if not spells:
        _message(ui, area, ["Aucun sort ne correspond"])


# ===========================================================================
#  Journal des quêtes
# ===========================================================================
_STATUS_COLOR = {"complete": "green", "failed": "red", "incomplete": "text"}
_INK = (40, 24, 10)
_INK_SOFT = (92, 64, 34)
_INK_GREEN = (36, 120, 48)
_INK_RED = (176, 40, 32)
_INK_ORANGE = (170, 96, 20)
_INK_BLUE = (40, 62, 120)


def _hand_check(screen, x, y, color=_INK_GREEN):
    """V tracé à la main (quête terminée) : deux traits épais un peu irréguliers."""
    pygame.draw.lines(screen, color, False, [(x, y + 7), (x + 5, y + 13), (x + 7, y + 14), (x + 17, y - 2)], 3)
    pygame.draw.line(screen, color, (x + 6, y + 13), (x + 15, y), 1)


def _hand_cross(screen, x, y, color=_INK_RED):
    """Croix tracée à la main (quête échouée)."""
    pygame.draw.line(screen, color, (x, y), (x + 14, y + 14), 3)
    pygame.draw.line(screen, color, (x + 15, y + 1), (x + 1, y + 13), 3)


def _pencil_strike(screen, x, y, width, seed=0):
    """Rature au crayon sur un objectif fait : trait gris légèrement tremblé."""
    pts, step = [], 10
    for i in range(0, max(step, int(width)) + 1, step):
        pts.append((x + i, y + ((i // step + seed) % 3) - 1))
    if len(pts) > 1:
        pygame.draw.lines(screen, (92, 86, 80), False, pts, 2)


def _ink_text(ui, text, font, color, pos, anchor="topleft", title=False):
    """Texte à l'encre sur le papier : trait doublé (la police fine pâlit sur la texture) ; `title` : police des
    titres, comme le grimoire."""
    f = ui.title_font(font) if title else ui.fonts[font]
    surf = f.render(ui._glyphs(i18n.tr(text)), True, color)
    rect = surf.get_rect(**{anchor: pos})
    ui.screen.blit(surf, rect)
    if not title:
        ui.screen.blit(surf, rect.move(1, 0))
    if ui._track_y is not None:
        ui._track_y = max(ui._track_y, rect.bottom)
    return rect


def _ink_heading(ui, text, x, y, w):
    """Titre de section à l'encre, souligné d'un filet orné."""
    r = _ink_text(ui, text, "medium", _INK, (x, y), title=True)
    tw = r.w
    ly = r.bottom + 2
    pygame.draw.line(ui.screen, _INK_SOFT, (x, ly), (x + w, ly), 1)
    pygame.draw.polygon(
        ui.screen, _INK_SOFT, [(x + tw + 10, ly - 3), (x + tw + 14, ly), (x + tw + 10, ly + 3), (x + tw + 6, ly)]
    )
    return ly + 10


def _reward_tip(ui, reward):
    quality = QUALITY_COLORS.get(reward.get("quality", 1), (255, 255, 255))
    rows = [(reward["name"], quality, "")]
    if reward.get("count", 1) > 1:
        rows.append((f"Quantité : {reward['count']}", C["text"], ""))
    if reward.get("choice"):
        rows.append(("Récompense au choix", C["gold"], ""))
    if reward.get("id"):
        import tabs_collections

        rows += [(text, color, "") for text, color in tabs_collections.tooltip_detail(ui, reward["id"])]
    return {"rows": rows, "border": quality, "footer": "Clic : ouvrir sur Wowhead" if reward.get("id") else ""}


def draw_quest_journal(ui, ctx, rect):
    x, y, w, h = rect
    tracker = ctx.quests
    left = (x, y, 640, h)
    right = (x + 656, y, w - 656, h)

    ui.frame(left, f"Journal ({tracker.count()}/{tracker.max_quests})")
    ready = len(tracker.ready_to_turn_in())
    ongoing = len(tracker.get_incomplete_quests())
    ui.text(
        f"{ready} à rendre   ·   {ongoing} en cours   ·   {tracker.completed_total} terminées au total",
        "small",
        "label",
        (x + 16, y + 46),
    )

    # carnet : page lignée, anneaux en haut pour tenir les pages
    page = pygame.Rect(x + 14, y + 84, 612, h - 98)
    ui.screen.blit(paper.rounded(paper.notebook(page.w, page.h), 6), page.topleft)
    pygame.draw.rect(ui.screen, (70, 52, 30), page, 1, border_radius=6)
    paper.rings(ui.screen, page)
    area = pygame.Rect(page.x + 4, page.y + 30, page.w - 8, page.h - 36)
    if not tracker.quests:
        ui.text("Aucune quête dans le journal", "small", _INK_SOFT, area.center, anchor="center")
        _draw_quest_parchment(ui, tracker, None, right)
        return

    rows = []
    for zone, quests in tracker.group_by_zone().items():
        rows.append(("zone", zone, 32))
        rows.extend(("quest", q, 26) for q in quests)
    total_h = sum(r[2] for r in rows)

    selected_id = ui.state["quest_id"]
    if tracker.get_quest_by_id(selected_id) is None:
        selected_id = next(r[1]["id"] for r in rows if r[0] == "quest")
        ui.state["quest_id"] = selected_id

    top = ui.scroll_begin("quests", area, total_h)
    ry = top
    for kind, item, rh in rows:
        if ry + rh >= area.y and ry <= area.bottom:
            if kind == "zone":
                _ink_text(ui, ui.fit(item, "small", 520), "small", _INK_BLUE, (area.x + 48, ry + 7), title=True)
            else:
                quest = item
                row = pygame.Rect(area.x + 40, ry, area.w - 58, rh - 2)
                if quest["id"] == selected_id:  # surligné au feutre jaune
                    mark = pygame.Surface(row.size, pygame.SRCALPHA)
                    mark.fill((255, 214, 70, 110))
                    ui.screen.blit(mark, row.topleft)
                elif _hover(row):
                    mark = pygame.Surface(row.size, pygame.SRCALPHA)
                    mark.fill((120, 90, 40, 40))
                    ui.screen.blit(mark, row.topleft)
                status = quest["status"]
                if status == "complete":
                    _hand_check(ui.screen, area.x + 14, ry + 5)
                elif status == "failed":
                    _hand_cross(ui.screen, area.x + 16, ry + 5)
                ink = {"complete": _INK_GREEN, "failed": _INK_RED}.get(status, _INK)
                _ink_text(
                    ui, ui.fit(f"[{quest['level']}] {quest['name']}", "small", 420), "small", ink, (row.x + 8, ry + 4)
                )
                done, count = tracker.progress(quest)
                label = tracker.status_label(quest)
                if count and status == "incomplete":
                    label = f"{done}/{count}"
                _ink_text(
                    ui,
                    label,
                    "small",
                    ink if status != "incomplete" else _INK_SOFT,
                    (row.right - 6, ry + 4),
                    anchor="topright",
                )
                ui.click(row, lambda q=quest["id"]: ui.state.update(quest_id=q))
        ry += rh
    ui.scroll_end()

    _draw_quest_parchment(ui, tracker, tracker.get_quest_by_id(selected_id), right)


def _draw_quest_parchment(ui, tracker, quest, right):
    """Détail de la quête sur une page de parchemin, écrit à l'encre (défilant si le texte est long)."""
    ui.frame(right, "Détail de la quête")
    sheet = pygame.Rect(right[0] + 12, right[1] + 44, right[2] - 24, right[3] - 108)
    ui.screen.blit(paper.rounded(paper.parchment(sheet.w, sheet.h, seed=17), 8), sheet.topleft)
    pygame.draw.rect(ui.screen, (90, 64, 34), sheet, 1, border_radius=8)
    if quest is None:
        ui.text("Aucune quête sélectionnée", "small", _INK_SOFT, sheet.center, anchor="center")
        return
    rw = sheet.w - 48
    area = sheet.inflate(-8, -12)
    top = ui.scroll_begin("quest_detail", area, ui.state.get("quest_detail_h", area.h))
    rx, ry = sheet.x + 22, top + 14
    start = ry

    status = quest["status"]
    ink = {"complete": _INK_GREEN, "failed": _INK_RED}.get(status, _INK_ORANGE)
    status_w = ui.width(tracker.status_label(quest), "small") + 20
    for line in ui.wrap(quest["name"], "large", rw - status_w - 10):
        _ink_text(ui, line, "large", _INK, (rx, ry), title=True)
        ry += 30
    _ink_text(ui, tracker.status_label(quest), "small", ink, (sheet.right - 22, start + 6), anchor="topright")
    if status == "complete":
        _hand_check(ui.screen, sheet.right - 22 - status_w, start + 6)
    elif status == "failed":
        _hand_cross(ui.screen, sheet.right - 20 - status_w, start + 6)
    meta = f"Niveau {quest['level']}  ·  {quest['zone'] or 'Zone inconnue'}"
    if quest.get("task"):
        meta += "  ·  Bonus / monde"
    if quest.get("freq") == 1:
        meta += "  ·  Quotidienne"
    elif quest.get("freq") == 2:
        meta += "  ·  Hebdomadaire"
    _ink_text(ui, meta, "small", _INK_SOFT, (rx, ry + 2))
    ry += 28
    unknown = "pas encore noté (l'addon le note en prenant ou rendant une quête)"
    for label, who in (("Donnée par", quest.get("giver")), ("À rendre à", quest.get("finisher"))):
        _ink_text(ui, f"{label} :", "small", _INK, (rx, ry))
        lx = rx + ui.width(f"{label} :", "small") + 8
        _ink_text(
            ui, ui.fit(who or unknown, "small", rw - (lx - rx)), "small", _INK_BLUE if who else _INK_SOFT, (lx, ry)
        )
        ry += 24
    ry += 4

    tags = [
        label
        for label, on in (("Quête suivie", quest.get("tracked")), ("Objectif suivi (flèche)", quest.get("focus")))
        if on
    ]
    questie = quest.get("questie") or {}
    if questie.get("required"):
        tags.append(f"niveau requis {questie['required']}")
    if tags:
        _ink_text(ui, ui.fit("  ·  ".join(tags), "small", rw), "small", _INK_SOFT, (rx, ry))
        ry += 24
    way = waypoints.quest_way(quest)
    if way:
        way_rect = pygame.Rect(rx, ry + 2, 170, 26)
        ui.pill(way_rect, "Copier le point de route", False, lambda wp=way: waypoints.copy(ui, wp), font="tiny")
        zone = (quest.get("way") or {}).get("zone") or ""
        ui.tip(
            way_rect,
            {
                "rows": [
                    (way["cmd"] + (f"  ({zone})" if zone else ""), C["light_gray"], ""),
                    ("À coller dans la discussion du jeu : flèche vers l'objectif (addon 1.10).", C["gray"], ""),
                ]
            },
        )
        ry += 34
    ry += 10

    # objectifs : case cochée et rature au crayon quand c'est fait
    ry = _ink_heading(ui, "Objectifs", rx, ry, rw)
    if quest["objectives"]:
        done_count = sum(1 for o in quest["objectives"] if o["done"])
        ui.text(
            f"{done_count}/{len(quest['objectives'])}",
            "small",
            _INK_SOFT,
            (sheet.right - 26, ry - 32),
            anchor="topright",
        )
    else:
        _ink_text(ui, "Aucun objectif détaillé (quête à rendre ou sans compteur)", "small", _INK_SOFT, (rx, ry))
        ry += 26
    for n, obj in enumerate(quest["objectives"]):
        box = pygame.Rect(rx + 2, ry + 3, 14, 14)
        pygame.draw.rect(ui.screen, _INK_SOFT, box, 2, border_radius=2)
        if obj["done"]:
            _hand_check(ui.screen, rx + 2, ry + 2)
        for line in ui.wrap(obj["text"], "small", rw - 40):
            r = _ink_text(ui, line, "small", _INK_SOFT if obj["done"] else _INK, (rx + 28, ry))
            if obj["done"]:
                _pencil_strike(ui.screen, r.x - 2, r.centery, r.w + 4, seed=n)
            ry += 22
        if obj.get("need", 0) > 1 and not obj["done"]:
            bw = min(320, rw - 110)
            pct = 100 * min(obj.get("have", 0), obj["need"]) / obj["need"]
            ui.bar((rx + 28, ry + 2, bw, 10), pct, _INK_ORANGE, (196, 172, 128))
            ui.text(f"{obj.get('have', 0)}/{obj['need']}", "tiny", _INK_SOFT, (rx + 36 + bw, ry - 2))
            ry += 18
        ry += 6

    # récompenses : expérience, pièces comme à l'hôtel des ventes, objets en icônes avec infobulle
    rewards = quest.get("rewards") or []
    if quest.get("reward_xp") or quest.get("reward_money") or rewards:
        ry += 10
        ry = _ink_heading(ui, "Récompenses", rx, ry, rw)
        if quest.get("reward_xp"):
            _ink_text(
                ui, f"{quest['reward_xp']:,} points d'expérience".replace(",", " "), "small", (86, 34, 140), (rx, ry)
            )
            ry += 26
        if quest.get("reward_money"):
            _ink_text(ui, "Argent :", "small", _INK_SOFT, (rx, ry))
            ui.money(quest["reward_money"], "small", (rx + 70, ry), anchor="topleft", color=_INK)
            ry += 28
        for group, label in ((False, "Vous recevrez :"), (True, "Au choix :")):
            items = [r for r in rewards if bool(r.get("choice")) == group]
            if not items:
                continue
            _ink_text(ui, label, "small", _INK_SOFT, (rx, ry))
            ry += 24
            col_w = max(200, (rw - 10) // 2)
            for i, reward in enumerate(items):
                cx = rx + (i % 2) * col_w
                cy = ry + (i // 2) * 52
                cell = pygame.Rect(cx, cy, col_w - 10, 46)
                quality = QUALITY_COLORS.get(reward.get("quality", 1), (255, 255, 255))
                pygame.draw.rect(ui.screen, (226, 206, 160), cell, border_radius=5)
                pygame.draw.rect(ui.screen, (150, 116, 70), cell, 1, border_radius=5)
                ui.icon(
                    "item",
                    reward.get("id") or 0,
                    (cell.x + 3, cell.y + 3, 40, 40),
                    border=quality,
                    fallback=reward["name"],
                )
                if reward.get("count", 1) > 1:
                    ui.text(
                        str(reward["count"]),
                        "tiny",
                        "text",
                        (cell.x + 41, cell.y + 41),
                        anchor="bottomright",
                        shadow=True,
                    )
                name_ink = tuple(int(c * 0.55) for c in quality) if quality != (255, 255, 255) else _INK
                for k, line in enumerate(ui.wrap(reward["name"], "small", cell.w - 58)[:2]):
                    _ink_text(ui, line, "small", name_ink, (cell.x + 50, cell.y + 4 + k * 19))
                ui.tip(cell, lambda rw_=reward: _reward_tip(ui, rw_))
                if reward.get("id"):
                    ui.link(cell, item_url(reward["id"]))
            ry += ((len(items) + 1) // 2) * 52 + 4

    # récit de la quête (le texte de la fenêtre de quête en jeu)
    if quest.get("text"):
        ry += 10
        ry = _ink_heading(ui, "Récit", rx, ry, rw)
        for para in quest["text"].split("\n"):
            if not para.strip():
                ry += 8
                continue
            for line in ui.wrap(para.strip(), "small", rw):
                _ink_text(ui, line, "small", (62, 42, 20), (rx, ry))
                ry += 21
    ui.state["quest_detail_h"] = ry - top + 16
    ui.scroll_end()

    ui.detail_buttons(
        right[0] + 20,
        right[1] + right[3] - 52,
        quest_url(quest["id"]),
        f"Quête : {quest['name']}",
        _quest_context(quest, tracker),
    )


def _quest_context(quest, tracker):
    lines = [
        f"Quête World of Warcraft : « {quest['name']} » (niveau {quest['level']}, zone : "
        f"{quest['zone'] or 'inconnue'}).",
        f"Statut : {tracker.status_label(quest)}.",
    ]
    if quest["objectives"]:
        lines.append("Objectifs :")
        for obj in quest["objectives"]:
            lines.append(f"- [{'x' if obj['done'] else ' '}] {obj['text']}")
    if quest.get("rewards"):
        lines.append("Récompenses : " + ", ".join(r["name"] for r in quest["rewards"]))
    lines.append(f"Lien Wowhead : {quest_url(quest['id'])}")
    return "\n".join(lines)


# ===========================================================================
#  Sacs
# ===========================================================================
def _item_grid(ui, items, area, key, empty_lines):
    """Grille d'objets (icône, nom, quantité) avec infobulle et lien Wowhead."""
    if not items:
        _message(ui, area, empty_lines)
        return
    cols = max(1, (area.w - 14) // 236)
    cell_w = (area.w - 14) // cols
    rows = (len(items) + cols - 1) // cols
    top = ui.scroll_begin(key, area, rows * 56)
    for i, item in enumerate(items):
        ry = top + (i // cols) * 56
        if ry + 56 < area.y or ry > area.bottom:
            continue
        cell = pygame.Rect(area.x + (i % cols) * cell_w, ry, cell_w - 6, 52)
        if _hover(cell):
            pygame.draw.rect(ui.screen, C["row_hover"], cell, border_radius=4)
        quality = QUALITY_COLORS.get(item.get("quality", 1), (255, 255, 255))
        name = item.get("name") or ui.icons.display_name(item["id"]) or f"Objet {item['id']}"
        quantity = item.get("quantity", item.get("count", 1))
        kind = item.get("type") or ""
        ui.icon("item", item["id"], (cell.x + 4, cell.y + 4, 44, 44), border=quality, fallback=name)
        ui.text(ui.fit(name, "small", cell.w - 120), "small", quality, (cell.x + 56, cell.y + 6))
        if kind:
            ui.text(ui.fit(kind, "tiny", cell.w - 120), "tiny", "gray", (cell.x + 56, cell.y + 28))
        ui.text(f"x{quantity}", "small", "text", (cell.right - 8, cell.y + 6), anchor="topright")
        ui.tip(
            cell,
            {
                "rows": [
                    (name, quality, ""),
                    *([(kind, C["light_gray"], "")] if kind else []),
                    (f"Quantité : {quantity}", C["text"], ""),
                ],
                "border": quality,
                "footer": "Clic : ouvrir sur Wowhead",
            },
        )
        ui.link(cell, item_url(item["id"]))
    ui.scroll_end()


_BAG_SLOT, _BAG_GAP, _BAG_COLS = 42, 4, 4


def _bag_name(ui, bag):
    if bag["bag"] == 0:
        return "Sac à dos"
    return (ui.icons.display_name(bag["id"]) if bag.get("id") else "") or f"Sac {bag['bag']}"


BACKPACK_ICON = 130716  # interface/buttons/button-backpack-up : le bouton du sac à dos en jeu


def bag_icon(ui, bag, cell, border):
    """Icône d'un sac de la barre : le bouton du sac à dos du jeu pour le sac 0, l'objet pour les autres."""
    if bag["bag"] == 0 and not bag.get("id"):
        ui.icon("icon", BACKPACK_ICON, cell, border=border, fallback="Sac")
    else:
        ui.icon("item", bag.get("id") or 0, cell, border=border, fallback=_bag_name(ui, bag))


def _bag_lining(name):
    """Doublure d'après la matière du sac : laine, tissu (coton) ou cuir par défaut."""
    low = name.lower()
    if any(w in low for w in ("laine", "lainage", "wool", "feutre")):
        return "laine"
    if any(
        w in low
        for w in (
            "étoffe",
            "tisse",
            "soie",
            "lin",
            "tissu",
            "toile",
            "cloth",
            "silk",
            "runetissu",
            "tisse-mage",
            "tisse-ombre",
        )
    ):
        return "coton"
    return "cuir"


def _bag_item_tip(ui, item, quality):
    rows = [(item.get("name") or ui.icons.display_name(item["id"]) or f"Objet {item['id']}", quality, "")]
    if item.get("count", 1) > 1:
        rows.append((f"Quantité : {item['count']}", C["text"], ""))
    import tabs_collections

    rows += [(text, color, "") for text, color in tabs_collections.tooltip_detail(ui, item["id"])]
    return {"rows": rows, "border": quality, "footer": "Clic : ouvrir sur Wowhead"}


def _bag_window(ui, bag, pos, slot, matches):
    """Un sac ouvert comme en jeu : doublure, emplacements occupés et vides, jauge en bas."""
    name = _bag_name(ui, bag)
    cols = _BAG_COLS
    rows = (bag["slots"] + cols - 1) // cols
    pad, head, foot = 12, 34, 26
    w = pad * 2 + cols * slot + (cols - 1) * _BAG_GAP
    h = head + rows * (slot + _BAG_GAP) - _BAG_GAP + pad + foot
    box = pygame.Rect(pos[0], pos[1], w, h)
    pygame.draw.rect(ui.screen, (6, 5, 4), box.move(0, 3), border_radius=9)  # ombre
    ui.screen.blit(paper.rounded(paper.lining(_bag_lining(name), w, h), 9), box.topleft)
    pygame.draw.rect(ui.screen, (120, 92, 56), box, 2, border_radius=9)
    strip = pygame.Rect(box.x + 2, box.y + 2, w - 4, head - 6)
    shade = pygame.Surface(strip.size, pygame.SRCALPHA)
    shade.fill((0, 0, 0, 120))
    ui.screen.blit(shade, strip.topleft)
    ui.text(ui.fit(name, "small", w - 70), "small", "gold", (box.x + 10, box.y + 6), shadow=True)
    ui.text(f"{bag['slots']} empl.", "tiny", "light_gray", (box.right - 10, box.y + 8), anchor="topright")
    used = 0
    for s in range(1, bag["slots"] + 1):
        i = s - 1
        cell = pygame.Rect(
            box.x + pad + (i % cols) * (slot + _BAG_GAP), box.y + head + (i // cols) * (slot + _BAG_GAP), slot, slot
        )
        item = bag["contents"].get(s)
        if not item:  # emplacement vide : creux sombre
            pygame.draw.rect(ui.screen, (16, 13, 10), cell, border_radius=4)
            pygame.draw.rect(ui.screen, (74, 60, 44), cell, 1, border_radius=4)
            pygame.draw.line(ui.screen, (6, 5, 4), (cell.x + 2, cell.y + 1), (cell.right - 3, cell.y + 1), 2)
            continue
        used += 1
        quality = QUALITY_COLORS.get(item.get("quality", 1), (255, 255, 255))
        ui.icon("item", item["id"], cell, border=quality, fallback=item.get("name") or "?")
        if item.get("count", 1) > 1:
            ui.text(
                str(item["count"]), "tiny", "text", (cell.right - 3, cell.bottom - 1), anchor="bottomright", shadow=True
            )
        if not matches(item):  # filtre ou recherche : objet voilé
            veil = pygame.Surface(cell.size, pygame.SRCALPHA)
            veil.fill((0, 0, 0, 175))
            ui.screen.blit(veil, cell.topleft)
        ui.tip(cell, lambda it=item, q=quality: _bag_item_tip(ui, it, q))
        ui.link(cell, item_url(item["id"]))
    gauge = (box.x + pad, box.bottom - foot + 6, w - pad * 2, 10)
    pct = 100 * used / bag["slots"] if bag["slots"] else 0
    ui.bar(gauge, pct, C["red"] if pct >= 95 else C["green"], (28, 26, 22))
    ui.text(f"{used}/{bag['slots']}", "tiny", "light_gray", (box.right - pad, gauge[1] - 15), anchor="topright")
    return box


def _draw_open_bags(ui, inv, right, type_filter, query):
    """Barre des sacs équipés (clic : ouvrir un sac, ou tous) et sacs ouverts dessous."""
    rx, ry, rw, rh = right
    types = {it["id"]: it.get("type") for it in inv.items}

    def matches(item):
        name = (item.get("name") or ui.icons.display_name(item["id"]) or "").lower()
        return (type_filter is None or types.get(item["id"]) == type_filter) and (not query or query in name)

    opened = ui.state.get("bag_open", -1)
    if opened != -1 and not any(b["bag"] == opened for b in inv.bags):
        opened = ui.state["bag_open"] = -1
    bx, by = rx + 16, ry + 84
    ui.pill((bx, by + 6, 74, 36), "Tous", opened == -1, lambda: ui.state.update(bag_open=-1))
    bx += 86
    for bag in inv.bags:
        cell = pygame.Rect(bx, by, 46, 46)
        sel = opened == bag["bag"]
        if sel:
            pygame.draw.rect(ui.screen, C["gold"], cell.inflate(6, 6), 2, border_radius=6)
        bag_icon(ui, bag, cell, C["gold"] if sel else (110, 90, 60))
        used = sum(1 for _ in bag["contents"])
        ui.text(f"{bag['slots']}", "tiny", "text", (cell.right - 3, cell.bottom - 1), anchor="bottomright", shadow=True)
        ui.tip(
            cell,
            {
                "rows": [
                    (_bag_name(ui, bag), C["gold"], ""),
                    (f"{used}/{bag['slots']} emplacements occupés", C["light_gray"], ""),
                    ("Clic : ouvrir ce sac seul", C["gray"], ""),
                ]
            },
        )
        ui.click(cell, lambda b=bag["bag"]: ui.state.update(bag_open=b))
        bx += 56
    total_used = sum(len(b["contents"]) for b in inv.bags)
    total = sum(b["slots"] for b in inv.bags)
    ui.text(
        f"{total_used}/{total} emplacements  ·  {total - total_used} libres",
        "small",
        "light_gray",
        (rx + rw - 20, by + 14),
        anchor="topright",
    )

    area = pygame.Rect(rx + 12, ry + 146, rw - 24, rh - 158)
    shown = [b for b in inv.bags if opened in (-1, b["bag"])]
    slot = _BAG_SLOT if opened == -1 else 54
    # placement en colonnes, de gauche à droite (comme les sacs ouverts en jeu)
    win_w = 24 + _BAG_COLS * slot + (_BAG_COLS - 1) * _BAG_GAP
    per_row = max(1, (area.w - 14) // (win_w + 14))
    heights = [34 + ((b["slots"] + 3) // 4) * (slot + _BAG_GAP) - _BAG_GAP + 38 for b in shown]
    cols_h = [0] * per_row
    places = []
    for hgt in heights:
        c = cols_h.index(min(cols_h))
        places.append((c, cols_h[c]))
        cols_h[c] += hgt + 14
    content_h = max(cols_h) if cols_h else 0
    used_w = per_row * (win_w + 14) - 14 if len(shown) >= per_row else len(shown) * (win_w + 14) - 14
    left = area.x + max(0, (area.w - 14 - used_w) // 2)
    top = ui.scroll_begin("bags_open", area, content_h)
    for bag, (c, off) in zip(shown, places, strict=False):
        _bag_window(ui, bag, (left + c * (win_w + 14), top + off), slot, matches)
    ui.scroll_end()


def draw_bags(ui, ctx, rect):
    x, y, w, h = rect
    inv, data = ctx.inventory, ctx.data
    left = (x, y, 340, h)
    right = (x + 356, y, w - 356, h)
    view = ui.state["bag_view"]

    ui.frame(left, "Sacs et banques")
    import features

    warband = features.has("warband")
    if view == "warband" and not warband:
        view = ui.state["bag_view"] = "bags"
    for i, (key, label) in enumerate(
        (
            ("bags", "Sacs du personnage"),
            ("character", "Banque du personnage"),
            ("warband", "Banque de bataillon"),
            ("guild", "Banque de guilde"),
        )
    ):
        pill = pygame.Rect(x + 16, y + 48 + i * 34, 308, 28)
        if key == "warband" and not warband:  # absente de cette version : grisée, inactive
            pygame.draw.rect(ui.screen, (20, 20, 23), pill, border_radius=5)
            pygame.draw.rect(ui.screen, (52, 50, 48), pill, 1, border_radius=5)
            ui.text(label, "small", (90, 88, 84), pill.center, anchor="center")
            ui.tip(
                pill,
                {
                    "rows": [
                        ("Banque de bataillon", C["gray"], ""),
                        (f"N'existe pas dans {features.label()}.", C["light_gray"], ""),
                    ]
                },
            )
            continue
        ui.pill(pill, label, view == key, lambda k=key: ui.state.update(bag_view=k, bank_tab=0))

    py = y + 194
    if view == "bags":
        used = inv.slots_used if inv.slots_used is not None else inv.get_total_items()
        percent = 100 * used / inv.capacity if inv.capacity else 0
        ui.bar((x + 16, py, 308, 16), percent, C["red"] if percent >= 95 else C["green"], (28, 46, 32))
        ui.text(
            f"{used}/{inv.capacity} emplacements  ·  {inv.free_slots()} libres",
            "small",
            "light_gray",
            (x + 16, py + 22),
        )
        ui.text(
            f"{len(inv.items)} objets différents  ·  {inv.get_total_items()} au total",
            "small",
            "gray",
            (x + 16, py + 44),
        )
        ui.text("Filtrer par type", "small", "label", (x + 16, py + 78))
        selected = ui.state["bag_type"]
        ui.pill(
            (x + 16, py + 102, 308, 28),
            f"Tout ({len(inv.items)})",
            selected is None,
            lambda: ui.state.update(bag_type=None),
        )
        ty = py + 136
        for type_name, count in inv.count_by_type().items():
            if ty > y + h - 40:
                break
            ui.pill(
                (x + 16, ty, 308, 28),
                f"{type_name} ({count})",
                selected == type_name,
                lambda t=type_name: ui.state.update(bag_type=t),
            )
            ty += 32
        ui.frame(right, "Sacs du personnage" if inv.bags else "Contenu des sacs")
        query = ui.input_box((right[0] + 16, right[1] + 46, 340, 28), "bag_search", "Rechercher un objet…")
        if inv.bags:  # addon à jour : les sacs tels qu'en jeu
            _draw_open_bags(ui, inv, right, selected, query)
            return
        items = [i for i in inv.items if (selected is None or i["type"] == selected) and query in i["name"].lower()]
        items.sort(key=lambda i: (i["type"], -i.get("quality", 1), i["name"]))
        area = pygame.Rect(right[0] + 10, right[1] + 86, right[2] - 20, h - 98)
        _item_grid(ui, items, area, "bags", ["Aucun objet" if not inv.items else "Aucun objet ne correspond"])
        return

    # --- banques (lues par l'addon quand elles sont ouvertes en jeu)
    if view == "character":
        bank = getattr(data, "characterBank", None) or {"updated": 0, "money": 0, "tabs": []}
        banks_tabs = bank["tabs"]
        title, money, updated = "Banque du personnage", None, bank["updated"]
        never = [
            "Banque du personnage jamais consultée",
            "Ouvrez-la une fois en jeu (chez le banquier)",
            "avec l'addon 1.8, puis /ha save.",
        ]
    elif view == "warband":
        bank = data.warbandBank
        banks_tabs = bank["tabs"]
        title, money, updated = "Banque de bataillon", bank["money"], bank["updated"]
        never = [
            "Banque de bataillon jamais consultée",
            "Ouvrez-la une fois en jeu (chez le banquier),",
            "puis /ha save.",
        ]
    else:
        bank = data.guildBank
        banks_tabs = bank["tabs"]
        title = f"Banque de guilde — {bank['guild']}" if bank["guild"] else "Banque de guilde"
        money, updated = bank["money"], bank["updated"]
        never = [
            "Banque de guilde jamais consultée",
            "Ouvrez-la en jeu et parcourez ses onglets",
            "(chaque onglet est lu à l'ouverture), puis /ha save.",
        ]
    ui.text(f"Dernière consultation : {format_age(updated)}", "small", "gray", (x + 16, py))
    if money is not None:
        ui.text("Or :  " + Character.format_money(money), "small", "gold", (x + 16, py + 24))
    ui.text("Onglets", "small", "label", (x + 16, py + 62))
    for i, tab in enumerate(banks_tabs[:10]):
        ui.pill(
            (x + 16, py + 86 + i * 32, 308, 28),
            f"{tab['name'] or 'Onglet ' + str(i + 1)} ({len(tab['items'])})",
            ui.state["bank_tab"] == i,
            lambda n=i: ui.state.update(bank_tab=n),
        )
    ui.frame(right, title)
    area = pygame.Rect(right[0] + 10, right[1] + 86, right[2] - 20, h - 98)
    wall = pygame.Rect(right[0] + 6, right[1] + 40, right[2] - 12, h - 46)  # banques : murs de pierre
    ui.screen.blit(paper.rounded(paper.stone(wall.w, wall.h), 8), wall.topleft)
    veil = pygame.Surface(wall.size, pygame.SRCALPHA)
    veil.fill((8, 8, 10, 175))
    ui.screen.blit(veil, wall.topleft)
    if not banks_tabs:
        _message(ui, (right[0], right[1], right[2], h), never)
        return
    tab = banks_tabs[min(ui.state["bank_tab"], len(banks_tabs) - 1)]
    query = ui.input_box((right[0] + 16, right[1] + 46, 340, 28), "bank_search", "Rechercher un objet…")
    items = [i for i in tab["items"] if query in (i.get("name") or "").lower()]
    _item_grid(ui, items, area, "bank_" + view, ["Onglet vide" if not tab["items"] else "Aucun objet ne correspond"])


# ===========================================================================
#  Métiers
# ===========================================================================
def _material_rows(ui, ctx, recipe):
    """[(texte gauche, couleur, texte droit)] : composants avec possédé/nécessaire."""
    inv, craft = ctx.inventory, ctx.craft
    rows = [(recipe["name"], C["gold"], ""), ("Composants :", C["label"], "")]
    if not recipe["materials"]:
        rows.append(("Aucun composant connu", C["gray"], ""))
    for m in recipe["materials"]:
        ids = m.get("item_ids") or ([m["item_id"]] if m.get("item_id") is not None else [])
        name = m.get("name") or (inv.name_of(ids[0]) if ids else "") or (ui.item_name(ids[0]) if ids else "")
        if not name and ids:
            ui.icons.request(ids[0])
        have = craft._owned(m, inv)
        need = m.get("quantity", 1)
        rows.append(
            (name or (f"Objet {ids[0]}" if ids else "?"), C["green"] if have >= need else C["red"], f"{have}/{need}")
        )
    return rows


def _recipe_url(recipe):
    """Les recettes de métier ont pour identifiant l'identifiant de sort : lien Wowhead direct."""
    if recipe.get("url"):
        return recipe["url"]
    return spell_url(recipe["id"]) if recipe.get("source") == "game" and recipe.get("id") else ""


# Métiers : nom court sous l'icône et sort du métier (icône du jeu), français et anglais
# (mots du nom, nom court, fichier de l'icône du métier dans le jeu : interface/icons/trade_*…) ; les icônes sont
# lues dans les fichiers de la version installée, sans réseau, et existent dans toutes les versions qui ont le métier
_PROFESSIONS = (
    (("alchimie", "alchemy"), "Alchi", 136240),
    (("forge", "blacksmith"), "Forge", 136241),
    (("enchantement", "enchant"), "Enchant", 136244),
    (("ingénierie", "engineering"), "Ingé", 136243),
    (("herboristerie", "herbalism"), "Bota", 136246),
    (("travail du cuir", "leatherworking"), "Cuir", 133611),
    (("minage", "mining"), "Mineur", 136248),
    (("dépeçage", "skinning"), "Dépeceur", 134366),
    (("couture", "tailoring"), "Couture", 136249),
    (("joaillerie", "jewelcrafting"), "Joaill.", 134071),
    (("calligraphie", "inscription"), "Calli", 237171),
    (("cuisine", "cooking"), "Cuisine", 133971),
    (("pêche", "fishing"), "Pêche", 136245),
    (("secourisme", "first aid"), "Secours", 135966),
    (("archéologie", "archaeology"), "Archéo", 441139),
)


def _profession_look(name):
    """(nom court, fichier de l'icône) d'un métier ; le nom lui-même si inconnu."""
    low = name.lower()
    for words, short, spell in _PROFESSIONS:
        if any(word in low for word in words):
            return short, spell
    return name[:8], 0


def _recipe_icon(ui, recipe, rect, border=None):
    if recipe.get("icon"):
        ui.icon("icon", recipe["icon"], rect, border=border, fallback=recipe["name"])
    elif recipe.get("out"):
        ui.icon("item", recipe["out"], rect, border=border, fallback=recipe["name"])
    else:
        ui.icon("spell", recipe.get("id"), rect, border=border, fallback=recipe["name"])


def _draw_recipe_detail(ui, ctx, recipe, rect):
    """Fiche d'une recette : icône, catégorie, objet créé, composants en icônes avec possédé / nécessaire."""
    x, y, w, h = rect
    craft, inv = ctx.craft, ctx.inventory
    pygame.draw.rect(ui.screen, (20, 19, 23), rect, border_radius=6)
    pygame.draw.rect(ui.screen, C["frame"], rect, 1, border_radius=6)
    if recipe is None:
        ui.text("Choisissez une recette", "small", "gray", (x + w // 2, y + 40), anchor="center")
        return
    _recipe_icon(ui, recipe, (x + 14, y + 14, 52, 52), border=C["gold"])
    for k, line in enumerate(ui.wrap(recipe["name"], "medium", w - 96)[:2]):
        ui.text(line, "medium", "gold", (x + 78, y + 14 + k * 24))
    sub = recipe.get("category") or ""
    learned = recipe.get("learned") is not False
    ui.text(
        ((sub + "  ·  ") if sub else "") + ("Apprise" if learned else "Non apprise"),
        "small",
        "green" if learned else "orange",
        (x + 78, y + 66),
    )
    ry = y + 98
    if recipe.get("out"):
        ui.text("Crée :", "small", "label", (x + 14, ry))
        cell = pygame.Rect(x + 14, ry + 22, 40, 40)
        ui.icon("item", recipe["out"], cell, fallback="?")
        name = ui.item_name(recipe["out"]) or f"Objet {recipe['out']}"
        qty = recipe.get("outQty", 1) or 1
        ui.text(ui.fit(name + (f"  x{qty:g}" if qty != 1 else ""), "small", w - 80), "small", "text", (x + 64, ry + 32))
        zone = pygame.Rect(x + 14, ry + 22, w - 28, 40)
        ui.tip(zone, lambda iid=recipe["out"], nm=name: _bag_item_tip(ui, {"id": iid, "name": nm}, C["text"]))
        ui.link(zone, item_url(recipe["out"]))
        ry += 74
    ui.text("Composants", "small", "label", (x + 14, ry))
    ry += 24
    if not recipe["materials"]:
        ui.text("Aucun composant connu", "small", "gray", (x + 14, ry))
    for m in recipe["materials"]:
        ids = m.get("item_ids") or ([m["item_id"]] if m.get("item_id") is not None else [])
        name = m.get("name") or (inv.name_of(ids[0]) if ids else "") or (ui.item_name(ids[0]) if ids else "")
        if not name and ids:
            ui.icons.request(ids[0])  # nom demandé : affiché dès qu'il est connu
            name = f"Objet {ids[0]}"
        have, need = craft._owned(m, inv), m.get("quantity", 1)
        cell = pygame.Rect(x + 14, ry, 36, 36)
        ui.icon("item", ids[0] if ids else 0, cell, fallback=name or "?")
        ui.text(ui.fit(name or "?", "small", w - 140), "small", "text", (x + 58, ry + 8))
        ui.text(f"{have}/{need}", "small", "green" if have >= need else "red", (x + w - 14, ry + 8), anchor="topright")
        if ids:
            zone = pygame.Rect(x + 14, ry, w - 28, 36)
            ui.tip(zone, lambda iid=ids[0], nm=name: _bag_item_tip(ui, {"id": iid, "name": nm}, C["text"]))
            ui.link(zone, item_url(ids[0]))
        ry += 42
    url = _recipe_url(recipe)
    if url:
        ui.pill((x + 14, y + h - 42, 190, 30), "Ouvrir sur Wowhead", False, lambda u=url: ui._open_url(u), font="tiny")


def _table_recipes(ui, craft, profession):
    """Versions Classic : toutes les recettes du métier lues dans les tables du jeu (en arrière-plan, une fois).
    Rend « ready », « loading » ou « none » (Retail : le jeu les liste déjà ; jeu ou tables absents)."""
    import features

    folder = features.current_folder()
    engine = getattr(ui, "engine3d", None)
    if not profession or folder == "_retail_" or engine is None:
        return "none"
    store = ui.__dict__.setdefault("_recipe_tables", {})
    key = (folder, profession)
    value = store.get(key, "absent")
    if value == "absent":
        store[key] = None

        def run():
            import recipe_db

            try:
                store[key] = recipe_db.profession_recipes(engine.assets(folder), profession, folder)
            except Exception:  # tables illisibles : on garde les recettes lues en jeu
                store[key] = []

        import threading

        threading.Thread(target=run, daemon=True, name="recettes-jeu").start()
        return "loading"
    if value is None:
        return "loading"
    if craft.db_folder != folder or profession not in craft.db_recipes:
        craft.set_db_recipes(folder, profession, value)
    return "ready" if value else "none"


def draw_professions(ui, ctx, rect):
    x, y, w, h = rect
    craft, inv = ctx.craft, ctx.inventory
    left = (x, y, 440, h)
    right = (x + 456, y, w - 456, h)

    ui.frame(left, "Métiers")
    names = list(craft.professions.keys())
    if not names:
        _message(ui, left, ["Aucun métier détecté"])
    selected = ui.state["profession"]
    if selected not in craft.professions and names:
        selected = names[0]
        ui.state["profession"] = selected

    # grille d'icônes : 3 × 2, ou 4 colonnes au-delà de six métiers ; nom court centré sous l'icône
    cols = 3 if len(names) <= 6 else 4
    cell_w = (416 - 8 * (cols - 1)) // cols
    for i, name in enumerate(names):
        short, spell = _profession_look(name)
        cell = pygame.Rect(x + 12 + (i % cols) * (cell_w + 8), y + 50 + (i // cols) * 112, cell_w, 104)
        active = name == selected
        pygame.draw.rect(ui.screen, (44, 40, 30) if active else C["panel_alt"], cell, border_radius=8)
        pygame.draw.rect(ui.screen, C["gold"] if active else C["frame"], cell, 2 if active else 1, border_radius=8)
        icon = pygame.Rect(0, 0, 60, 60)
        icon.midtop = (cell.centerx, cell.y + 10)
        if active:
            ui.screen.blit(paper.glow(60, (255, 200, 80), 6, 6), (icon.x - 6, icon.y - 6))
        ui.icon("icon", spell, icon, border=C["gold"] if active else C["frame"], fallback=short)
        ui.text(
            ui.fit(short, "small", cell_w - 8),
            "small",
            "gold" if active else "text",
            (cell.centerx, cell.y + 76),
            anchor="midtop",
        )
        info = craft.professions[name]
        level, maxl = info["level"], info.get("max_level", 0)
        ui.tip(
            cell,
            {
                "rows": [
                    (name, C["gold"], ""),
                    (f"Niveau {level}/{maxl}" if maxl else f"Niveau {level}", C["text"], ""),
                    (f"{len(craft.recipes_for(name))} recette(s) lue(s)", C["light_gray"], ""),
                ]
            },
        )
        ui.click(cell, lambda n=name: ui.state.update(profession=n, recipe_sel=None))
    if selected:
        info = craft.professions[selected]
        level, maxl = info["level"], info.get("max_level", 0)
        gy = y + 50 + ((len(names) + cols - 1) // cols) * 112 + 10
        ui.text(selected, "medium", "gold", (x + 16, gy), shadow=True)
        ui.bar((x + 16, gy + 32, 300, 12), 100 * level / maxl if maxl else 0, C["green"], (28, 46, 32))
        ui.text(f"{level}/{maxl}" if maxl else str(level), "small", "light_gray", (x + 424, gy + 28), anchor="topright")
        tables = _table_recipes(ui, craft, selected)
        recipes_all = craft.recipes_for(selected)
        known = sum(1 for r in recipes_all if r.get("learned") is not False)
        unknown = len(recipes_all) - known
        lines = [f"{known} recette(s) apprise(s)" + (f"  ·  {unknown} non apprise(s)" if unknown else "")]
        if tables == "loading":
            lines.append("Lecture de toutes les recettes dans les fichiers du jeu…")
        elif tables == "ready" and not known:
            lines.append("Apprises : ouvrez la fenêtre du métier en jeu, puis /ha save.")
        elif tables == "ready":
            lines.append("Non apprises : lues dans les fichiers du jeu installé.")
        elif recipes_all and not unknown:
            lines.append("Non apprises : listées par le jeu sur Retail (addon à jour, fenêtre du métier).")
        for k, line in enumerate(lines):
            ui.text(line, "tiny", "label" if k == 0 else "gray", (x + 16, gy + 54 + k * 18))

    ui.frame(right, f"Recettes — {selected}" if selected else "Recettes")
    if not selected:
        return
    recipes = craft.recipes_for(selected)
    known = [r for r in recipes if r.get("learned") is not False]
    show = ui.state.get("recipe_show", "all")
    px = right[0] + 16
    for key, label in (
        ("all", f"Toutes ({len(recipes)})"),
        ("known", f"Apprises ({len(known)})"),
        ("unknown", f"Non apprises ({len(recipes) - len(known)})"),
    ):
        ui.pill(
            (px, right[1] + 46, 150, 28), label, show == key, lambda k=key: ui.state.update(recipe_show=k), font="tiny"
        )
        px += 156
    ui.pill(
        (px, right[1] + 46, 140, 28),
        "Fabricables",
        ui.state["craftable_only"],
        lambda: ui.state.update(craftable_only=not ui.state["craftable_only"]),
        font="tiny",
    )
    query = ui.input_box((right[0] + 16, right[1] + 82, 340, 28), "recipe_search", "Rechercher une recette…")
    ui.text("fabricables : d'après le contenu de vos sacs", "tiny", "gray", (right[0] + 372, right[1] + 90))

    list_w = int((right[2] - 30) * 0.56)
    area = pygame.Rect(right[0] + 10, right[1] + 122, list_w, h - 134)
    detail = pygame.Rect(area.right + 10, area.y, right[0] + right[2] - 12 - area.right - 10, area.h)
    if not recipes:
        _message(
            ui,
            (right[0], right[1] + 40, right[2], h - 40),
            [
                "Recettes non importées pour ce métier",
                "Ouvrez la fenêtre du métier en jeu : elles sont lues automatiquement,",
                "puis tapez /ha save pour les envoyer à l'application.",
            ],
        )
        return
    rows = []
    for recipe in recipes:
        learned = recipe.get("learned") is not False
        if (show == "known" and not learned) or (show == "unknown" and learned):
            continue
        count = craft.max_crafts(recipe, inv) if recipe["materials"] and learned else 0
        if query and query not in recipe["name"].lower():
            continue
        if ui.state["craftable_only"] and count < 1:
            continue
        rows.append((recipe, count, learned))
    # catégories comme dans la fenêtre du jeu, puis fabricables d'abord, puis par nom
    rows.sort(key=lambda r: (r[0].get("category") or "~", not r[2], -(r[1] > 0), r[0]["name"]))
    sel_id = ui.state.get("recipe_sel")
    current = next((r for r in recipes if r["id"] == sel_id), None)
    if current is None and rows:  # fiche de la première recette par défaut
        current = rows[0][0]
        sel_id = ui.state["recipe_sel"] = current["id"]
    _draw_recipe_detail(ui, ctx, current, detail)
    if not rows:
        _message(ui, area, ["Aucune recette ne correspond"])
        return
    lines, last = [], None
    for recipe, count, learned in rows:
        cat = recipe.get("category") or ""
        if cat != last and (cat or last is not None):
            lines.append(("cat", cat or "Autres", 30))
            last = cat
        lines.append(("recipe", (recipe, count, learned), 38))
    top = ui.scroll_begin("recipes", area, sum(r[2] for r in lines))
    ry = top
    for kind, item, rh in lines:
        if ry + rh >= area.y and ry <= area.bottom:
            if kind == "cat":
                ui.text(ui.fit(item, "small", area.w - 30), "small", "gold", (area.x + 6, ry + 7))
                pygame.draw.line(
                    ui.screen, C["header_border"], (area.x + 4, ry + rh - 3), (area.right - 16, ry + rh - 3)
                )
            else:
                recipe, count, learned = item
                row = pygame.Rect(area.x + 4, ry, area.w - 20, rh - 4)
                if recipe["id"] == sel_id:
                    pygame.draw.rect(ui.screen, (44, 40, 30), row, border_radius=4)
                    pygame.draw.rect(ui.screen, C["gold"], row, 1, border_radius=4)
                elif _hover(row):
                    pygame.draw.rect(ui.screen, C["row_hover"], row, border_radius=4)
                _recipe_icon(ui, recipe, (row.x + 4, row.y + 2, 30, 30))
                if not learned:
                    veil = pygame.Surface((30, 30), pygame.SRCALPHA)
                    veil.fill((0, 0, 0, 150))
                    ui.screen.blit(veil, (row.x + 4, row.y + 2))
                color = "green" if count else ("text" if learned else "gray")
                ui.text(ui.fit(recipe["name"], "small", row.w - 110), "small", color, (row.x + 42, ry + 8))
                ui.text(
                    f"x{count}" if count else ("—" if learned else "non apprise"),
                    "tiny" if not learned else "small",
                    "green" if count else "gray",
                    (row.right - 8, ry + 9),
                    anchor="topright",
                )
                url = _recipe_url(recipe)
                ui.tip(
                    row,
                    lambda r=recipe, u=url: {
                        "rows": _material_rows(ui, ctx, r),
                        "border": C["header_border"],
                        "footer": "Clic : fiche de la recette",
                    },
                )
                ui.click(row, lambda rid=recipe["id"]: ui.state.update(recipe_sel=rid))
        ry += rh
    ui.scroll_end()


# ===========================================================================
#  Onglets déplacés dans tabs_data.py et tabs_collections.py
# ===========================================================================
import waypoints  # noqa: E402
from tabs_bestiary import draw_bestiary  # noqa: E402
from tabs_collections import draw_collections  # noqa: E402
from tabs_data import draw_achievements, draw_activity, draw_instances, draw_reputations  # noqa: E402
from tabs_hermes import draw_hermes  # noqa: E402
from tabs_market import draw_market  # noqa: E402
from tabs_orihime import draw_orihime  # noqa: E402
from tabs_reports import draw_reports  # noqa: E402
from tabs_routine import draw_week  # noqa: E402
from tabs_talents import draw_talents_tab  # noqa: E402

DRAWERS = [
    None,
    draw_talents_tab,
    draw_quest_journal,
    draw_bags,
    draw_professions,
    draw_achievements,
    draw_collections,
    draw_activity,
    draw_reputations,
    draw_week,
    draw_instances,
    draw_market,
    draw_reports,
    draw_bestiary,
    draw_hermes,
    draw_orihime,
]
