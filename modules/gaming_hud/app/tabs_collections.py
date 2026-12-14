"""
Onglet Collections du bataillon : Montures, Codex des mascottes, Jouets, Héritage, Transmoglyphe.
Chaque collection s'affiche sur deux colonnes, avec un emplacement réservé au futur modèle 3D à droite.
"""

import json
import threading

import pygame

try:
    import i18n
except ImportError:  # outils sans l'interface
    i18n = None

import model3d
from icons_draw import draw_icon
from tabutil import format_age, hover, message
from theme import QUALITY_COLORS, C, clean_wow_text, format_gold, money_from_wow_text
from wowhead import battle_pet_url, item_url, spell_url, transmog_set_url

SUBTABS = [
    ("mounts", "Montures"),
    ("pets", "Codex des mascottes"),
    ("toys", "Jouets"),
    ("heirlooms", "Héritage"),
    ("transmog", "Transmoglyphe"),
    ("decor", "Décors du logis"),
]

PET_TYPES = {
    1: "Humanoïde",
    2: "Draconien",
    3: "Volant",
    4: "Mort-vivant",
    5: "Bestiole",
    6: "Magique",
    7: "Élémentaire",
    8: "Bête",
    9: "Aquatique",
    10: "Mécanique",
}
PET_TYPE_COLORS = {
    1: (200, 160, 100),
    2: (90, 180, 90),
    3: (120, 170, 230),
    4: (150, 120, 190),
    5: (190, 190, 120),
    6: (80, 160, 230),
    7: (230, 130, 60),
    8: (200, 90, 90),
    9: (60, 180, 200),
    10: (170, 170, 175),
}
PET_RARITY = {1: "Médiocre", 2: "Commune", 3: "Inhabituelle", 4: "Rare"}

CLASSES = [
    (1, "Guerrier", "WARRIOR"),
    (2, "Paladin", "PALADIN"),
    (3, "Chasseur", "HUNTER"),
    (4, "Voleur", "ROGUE"),
    (5, "Prêtre", "PRIEST"),
    (6, "DK", "DEATHKNIGHT"),
    (7, "Chaman", "SHAMAN"),
    (8, "Mage", "MAGE"),
    (9, "Démoniste", "WARLOCK"),
    (10, "Moine", "MONK"),
    (11, "Druide", "DRUID"),
    (12, "DH", "DEMONHUNTER"),
    (13, "Évocateur", "EVOKER"),
]
CLASS_FULL = {6: "Chevalier de la mort", 12: "Chasseur de démons"}
# type d'armure de chaque classe (1 tissu, 2 cuir, 3 mailles, 4 plaques)
ARMOR_OF_CLASS = {5: 1, 8: 1, 9: 1, 4: 2, 10: 2, 11: 2, 12: 2, 3: 3, 7: 3, 13: 3, 1: 4, 2: 4, 6: 4}
ARMOR_NAMES = {1: "tissu", 2: "cuir", 3: "mailles", 4: "plaques"}
ALL_CLASS_SLOTS = ("INVTYPE_CLOAK", "INVTYPE_BODY", "INVTYPE_TABARD")


def _has_data(ctx, key):
    """Le jeu a-t-il exporté quelque chose pour ce sous-onglet (liste ou compteurs) ?"""
    d = ctx.data
    counts = d.collections.get(key) or {}
    if key == "transmog":
        return bool(d.transmog.get("cats") or d.transmog.get("sets"))
    listed = getattr(d, key, None)
    if isinstance(listed, dict) and listed.get("list"):
        return True
    return bool(counts.get("total"))


def _color(rgb, dim=False):
    return tuple(int(v * 0.55) for v in rgb) if dim else rgb


def draw_collections(ui, ctx, rect):
    import features

    x, y, w, h = rect
    px = x
    subtabs = [(k, label) for k, label in SUBTABS if k != "decor" or features.has("housing")]
    forever = features.flavor() == "forever"
    if forever:  # Forever : seulement ce que le jeu a vraiment exporté pour cette version
        subtabs = [(k, label) for k, label in subtabs if _has_data(ctx, k)] or subtabs[:1]
    if ui.state["collection"] not in dict(subtabs):
        ui.state["collection"] = subtabs[0][0]
    for key, label in subtabs:
        pw = ui.width(label, "small") + 36
        ui.pill((px, y, pw, 32), label, ui.state["collection"] == key, lambda k=key: ui.state.update(collection=k))
        px += pw + 6
    if features.has("warband") and not forever:
        ui.text(
            "Or du bataillon : " + format_gold(ctx.data.collections.get("warbandMoney", 0)),
            "small",
            "gold",
            (x + w, y + 8),
            anchor="topright",
        )
    body = (x, y + 44, w, h - 44)
    view = ui.state["collection"]
    {"mounts": _mounts, "pets": _pets, "toys": _toys, "heirlooms": _heirlooms, "transmog": _transmog, "decor": _decor}[
        view
    ](ui, ctx, body)


# ===========================================================================
#  Mise en page commune : liste sur deux colonnes + panneau de détail avec modèle 3D
# ===========================================================================
def _selected(ui, view, entries, keyfn):
    key = ui.state["sel"].get(view)
    for entry in entries:
        if keyfn(entry) == key:
            return entry
    return entries[0] if entries else None


def _two_columns(ui, area, scroll_key, entries, view, keyfn, draw_cell):
    """Liste défilante sur 2 colonnes ; draw_cell(cell, entry, selected) dessine une cellule."""
    if not entries:
        message(ui, area, ["Aucun résultat"])
        return
    selected_key = keyfn(_selected(ui, view, entries, keyfn))
    cell_w = (area.w - 20) // 2
    rows = (len(entries) + 1) // 2
    top = ui.scroll_begin(scroll_key, area, rows * 54)
    for i, entry in enumerate(entries):
        ry = top + (i // 2) * 54
        if ry + 54 < area.y or ry > area.bottom:
            continue
        cell = pygame.Rect(area.x + (i % 2) * cell_w, ry, cell_w - 6, 50)
        entry_key = keyfn(entry)
        selected = entry_key == selected_key
        if selected:
            pygame.draw.rect(ui.screen, (44, 40, 30), cell, border_radius=5)
            pygame.draw.rect(ui.screen, C["gold"], cell, 1, border_radius=5)
        elif hover(cell):
            pygame.draw.rect(ui.screen, C["row_hover"], cell, border_radius=5)
        draw_cell(cell, entry, selected)
        ui.click(cell, lambda k=entry_key: ui.state["sel"].update({view: k}))
    ui.scroll_end()


LINE_H, GAP, TITLE_H, BUTTONS_H, MIN_PREVIEW = 21, 4, 40, 66, 220
NO_ITEM_RENDER = "Icône du jeu : Battle.net ne propose pas de rendu des objets"
NEEDS_BNET = "image : API Battle.net (onglet Hôtel des ventes)"


def _text_rows(ui, lines, width):
    """[(ligne, couleur) ou None (espace)] : les textes vides sont sautés ; (texte, couleur, "tight") : sans espace
    après (lignes d'une même rubrique, comme « Vendeur » puis « Région »)."""
    rows = []
    for entry in lines:
        text, color = entry[0], entry[1]
        if text:
            rows += [(line, color) for line in ui.wrap(text, "small", width)]
            if len(entry) < 3:
                rows.append(None)
    while rows and rows[-1] is None:
        rows.pop()
    return rows


# Source des montures absente des fichiers de Forever et de MoP Classic : reprise des tables de Retail (même
# identifiant de monture), lues une fois en arrière-plan et signalées comme telles.
_RETAIL_MOUNTS = {"state": None, "rows": {}}


def _retail_mount_text(ui, mount_id):
    """(source, description) de la monture dans les tables de Retail, ou None (absent / en cours de lecture)."""
    st = _RETAIL_MOUNTS
    engine = getattr(ui, "engine3d", None)
    if st["state"] is None and engine is not None:
        st["state"] = "loading"

        def load():
            try:
                table = engine.assets("_retail_").table("Mount")
                st["rows"] = {
                    int(r["ID"]): (r.get("SourceText_lang") or "", r.get("Description_lang") or "")
                    for r in table.rows()
                }
                st["state"] = "ready"
            except Exception:
                st["state"] = "absent"

        threading.Thread(target=load, daemon=True).start()
    return st["rows"].get(int(mount_id)) if st["state"] == "ready" else None


def _source_lines(raw):
    """Texte « source » du jeu → lignes « Vendeur : … », « Région : … », « Coût : 1 po » (montant lisible)."""
    out = []
    for part in str(raw or "").replace("|N", "|n").split("|n"):
        money = None
        if "|T" in part:
            money = money_from_wow_text(part[part.find("|r") + 2 :] if "|r" in part else part)
        text = clean_wow_text(part).replace(" ", " ").strip()
        if not text:
            continue
        if money and ":" in text:
            text = text.split(":", 1)[0].strip() + " : " + format_gold(money)
        out.append((text, C["text"], "tight"))
    return out


def _preview_box(rect, rows, reserve=0):
    """Zone de l'aperçu : tout ce que le texte (titre + lignes) et les boutons laissent, au moins MIN_PREVIEW."""
    x, y, w, h = rect
    text_h = TITLE_H + sum(GAP if r is None else LINE_H for r in rows) + reserve
    box_h = max(MIN_PREVIEW, h - 46 - 14 - text_h - BUTTONS_H)
    return (x + 16, y + 46, w - 32, box_h)


def _icon_preview(ui, box, item_id, border, fallback=""):
    """Grande icône de l'objet : Battle.net n'a pas de rendu pour les objets (jouets, héritage, apparences)."""
    bx, by, bw, bh = box
    pygame.draw.rect(ui.screen, (8, 8, 11), box, border_radius=4)
    size = max(40, min(168, bw - 40, bh - 50))
    ui.icon(
        "item",
        item_id,
        (bx + (bw - size) // 2, by + (bh - size) // 2 - 8, size, size),
        border=border,
        fallback=fallback,
    )
    pygame.draw.rect(ui.screen, C["frame_lo"], box, 1, border_radius=4)
    ui.text(ui.fit(NO_ITEM_RENDER, "tiny", bw - 12), "tiny", "gray", (bx + bw - 6, by + bh - 4), anchor="bottomright")


def _draw_text(ui, rect, top, title, title_color, rows, bottom):
    x, y, w, h = rect
    ui.text(ui.fit(title, "large", w - 32), "large", title_color, (x + 16, top), shadow=True)
    ry = top + TITLE_H
    for row in rows:
        if row is None:
            ry += GAP
            continue
        if ry + LINE_H > bottom:
            break
        ui.text(row[0], "small", row[1], (x + 16, ry))
        ry += LINE_H


def _detail(
    ui,
    rect,
    caption,
    tint,
    shape,
    title,
    title_color,
    lines,
    url,
    llm_title,
    llm_context,
    media=None,
    icon=None,
    view3d=None,
):
    """L'aperçu prend toute la hauteur que le texte laisse libre.
    `media` : (clé, fonction qui rend le chemin de l'image) pour une image Battle.net (montures, mascottes) ;
    `icon` : (id de l'objet, couleur du cadre) pour les objets, que Battle.net ne rend pas."""
    x, y, w, h = rect
    ui.frame(rect, "Détail")
    rows = _text_rows(ui, lines, w - 36)
    box = _preview_box(rect, rows)
    if icon:  # une icône n'a pas besoin de toute la hauteur : place au texte (effets, ambiance)
        box = (box[0], box[1], box[2], min(box[3], 150))
        _icon_preview(ui, box, icon[0], icon[1], fallback=title)
    elif media and ui.bnet_images():  # sans moteur 3D local seulement
        ui.media.request(*media)
        ui.media_view(box, media[0], caption, tint, shape)
    elif view3d and ui.engine3d_active():
        ui.model_placeholder(box, caption, tint, shape, note="")
    else:
        ui.model_placeholder(box, caption, tint, shape, note=NEEDS_BNET if media else "à venir")
    if view3d:
        ui.view3d_box(box, *view3d)
    _draw_text(ui, rect, box[1] + box[3] + 14, title, title_color, rows, y + h - BUTTONS_H + 6)
    ui.detail_buttons(x + 16, y + h - 50, url, llm_title, llm_context)


def _filters(ui, x, y, key, options):
    px = x
    for value, label in options:
        pw = ui.width(label, "small") + 26
        ui.pill((px, y, pw, 28), label, ui.state[key] == value, lambda v=value: ui.state.update({key: v}))
        px += pw + 6


def _layout(rect):
    x, y, w, h = rect
    left_w = 790
    return (x, y, left_w, h), (x + left_w + 16, y, w - left_w - 16, h)


def _owned_filter(entries, mode, owned_fn):
    if mode == "owned":
        return [e for e in entries if owned_fn(e)]
    if mode == "missing":
        return [e for e in entries if not owned_fn(e)]
    return entries


def _context(kind, name, status, extra, url):
    lines = [f"{kind} World of Warcraft : « {name} » ({status})."]
    lines += [e for e in extra if e]
    lines.append(f"Lien Wowhead : {url}")
    return "\n".join(lines)


# ===========================================================================
#  Montures
# ===========================================================================
def _mounts(ui, ctx, rect):
    data = ctx.data
    entries = list(data.mounts["list"])
    if not entries:  # pas d'analyse complète : on se rabat sur la liste des montures obtenues
        entries = [
            {"id": m["id"], "spellID": m["spellID"], "name": m["name"], "collected": True, "source": "", "desc": ""}
            for m in data.collections["mounts"]["list"]
        ]
    left, right = _layout(rect)
    owned = sum(1 for e in entries if e["collected"])
    ui.frame(left, f"Montures — {owned} obtenues / {len(entries)}")
    _filters(
        ui,
        left[0] + 16,
        left[1] + 44,
        "mount_filter",
        [("all", "Toutes"), ("owned", "Obtenues"), ("missing", "Manquantes")],
    )
    query = ui.input_box((left[0] + 16, left[1] + 80, 360, 28), "mount_search", "Rechercher une monture…")
    ui.text(
        "Analyse : " + format_age(data.mounts["updated"]),
        "small",
        "gray",
        (left[0] + left[2] - 20, left[1] + 52),
        anchor="topright",
    )
    shown = [
        e
        for e in _owned_filter(entries, ui.state["mount_filter"], lambda m: m["collected"])
        if query in e["name"].lower()
    ]
    shown.sort(key=lambda e: e["name"])
    area = pygame.Rect(left[0] + 10, left[1] + 120, left[2] - 20, left[3] - 132)

    def cell(rc, m, selected):
        ui.icon(
            "spell",
            m["spellID"],
            (rc.x + 5, rc.y + 5, 40, 40),
            border=C["gold"] if m["collected"] else C["frame"],
            fallback=m["name"],
        )
        ui.text(
            ui.fit(m["name"], "small", rc.w - 70), "small", "text" if m["collected"] else "gray", (rc.x + 54, rc.y + 8)
        )
        ui.text(
            "Obtenue" if m["collected"] else "Manquante",
            "tiny",
            "green" if m["collected"] else "orange",
            (rc.x + 54, rc.y + 28),
        )

    _two_columns(ui, area, "mounts", shown, "mounts", lambda m: m["id"], cell)

    m = _selected(ui, "mounts", shown, lambda e: e["id"])
    if m is None:
        ui.frame(right, "Détail")
        return
    url = spell_url(m["spellID"])
    raw_source, raw_desc, note = m["source"], m["desc"], ""
    if not raw_source.strip():  # Forever, MoP Classic : le jeu ne donne pas la source
        found = _retail_mount_text(ui, m["id"])
        if found and found[0]:
            raw_source, raw_desc = found[0], raw_desc or found[1]
            note = "Source d'après les données de Retail : elle peut différer dans cette version."
        elif found is None and _RETAIL_MOUNTS["state"] == "loading":
            note = "Recherche des conditions d'obtention…"
    source_rows = _source_lines(raw_source)
    source = " · ".join(r[0] for r in source_rows)
    desc = clean_wow_text(raw_desc).strip()
    lines = [("Obtenue" if m["collected"] else "Pas encore obtenue", C["green"] if m["collected"] else C["orange"])]
    lines.append(("Comment l'obtenir", C["gold"], "tight"))
    lines += source_rows or [("Conditions d'obtention non fournies par le jeu.", C["gray"], "tight")]
    lines.append(("", None))
    if note:
        lines.append((note, C["gray"]))
    lines.append((desc, (190, 180, 150)))
    lines = [ln for ln in lines if ln[0]]
    if lines and len(lines[-1]) > 2:
        lines[-1] = lines[-1][:2]
    # dernière ligne de la rubrique : un espace avant la suite
    for i, ln in enumerate(lines[:-1]):
        if len(ln) > 2 and len(lines[i + 1]) < 3 and lines[i + 1][0] != "Comment l'obtenir":
            lines[i] = ln[:2]
    _detail(
        ui,
        right,
        "Image de la monture",
        (40, 44, 60),
        "object",
        m["name"],
        C["gold"],
        lines,
        url,
        f"Monture : {m['name']}",
        _context(
            "Monture",
            m["name"],
            "obtenue" if m["collected"] else "pas encore obtenue",
            [f"Source : {source}", desc],
            url,
        ),
        media=(f"mount:{m['id']}", lambda mid=m["id"]: ui.media.bnet.mount_image(mid)),
        view3d=(f"mount:{m['id']}", lambda mid=m["id"], n=m["name"]: ui.mount_3d(mid, n)),
    )


# ===========================================================================
#  Codex des mascottes
# ===========================================================================
def _pets(ui, ctx, rect):
    data = ctx.data
    entries = data.pets["list"]
    left, right = _layout(rect)
    owned = sum(1 for e in entries if e["owned"])
    ui.frame(left, f"Codex des mascottes — {owned} possédées / {len(entries)}")
    _filters(
        ui,
        left[0] + 16,
        left[1] + 44,
        "pet_filter",
        [("all", "Toutes"), ("owned", "Possédées"), ("missing", "Manquantes")],
    )
    query = ui.input_box((left[0] + 16, left[1] + 80, 360, 28), "pet_search", "Rechercher une mascotte…")
    ui.text(
        "Analyse : " + format_age(data.pets["updated"]),
        "small",
        "gray",
        (left[0] + left[2] - 20, left[1] + 52),
        anchor="topright",
    )
    # filtre par famille
    px, py = left[0] + 16, left[1] + 116
    for tid, name in [(None, "Toutes familles")] + list(PET_TYPES.items()):
        pw = ui.width(name, "tiny") + 22
        if px + pw > left[0] + left[2] - 14:
            px, py = left[0] + 16, py + 30
        ui.pill(
            (px, py, pw, 24), name, ui.state["pet_type"] == tid, lambda t=tid: ui.state.update(pet_type=t), font="tiny"
        )
        px += pw + 4
    shown = [
        e
        for e in _owned_filter(entries, ui.state["pet_filter"], lambda p: p["owned"])
        if query in e["name"].lower() and (ui.state["pet_type"] is None or e["type"] == ui.state["pet_type"])
    ]
    shown.sort(key=lambda e: e["name"])
    if not entries:
        message(ui, left, ["Codex non exporté", "Tapez /ha scan en jeu, puis /ha save."])
    area = pygame.Rect(left[0] + 10, py + 36, left[2] - 20, left[3] - (py - left[1]) - 48)

    resolver = getattr(getattr(ui.media, "bnet", None), "pet_icon_name", None)
    if "battle-pet" not in ui.icons.resolvers and resolver is not None and ui.media.available():
        ui.icons.resolvers["battle-pet"] = resolver  # icônes des mascottes : Battle.net

    def cell(rc, p, selected):
        tint = PET_TYPE_COLORS.get(p["type"], (150, 150, 150))
        icon = pygame.Rect(rc.x + 5, rc.y + 5, 40, 40)
        surf = (
            ui.icons.get(p["id"], 36, "battle-pet")
            if "battle-pet" in ui.icons.resolvers or ui.icons.local_ready()
            else None
        )
        if surf is not None:  # vraie icône, bordée de la couleur de la famille
            pygame.draw.rect(ui.screen, (9, 9, 12), icon, border_radius=5)
            if not p["owned"]:
                surf = surf.copy()
                surf.fill((110, 110, 110), special_flags=pygame.BLEND_RGB_MULT)
            ui.screen.blit(surf, (icon.x + 2, icon.y + 2))
            pygame.draw.rect(ui.screen, _color(tint, dim=not p["owned"]), icon, 2, border_radius=5)
        else:  # sans Battle.net : pastille de la famille
            pygame.draw.rect(ui.screen, _color(tint, dim=not p["owned"]), icon, border_radius=5)
            ui.text(PET_TYPES.get(p["type"], "?")[:2].upper(), "small", (10, 10, 12), icon.center, anchor="center")
        ui.text(ui.fit(p["name"], "small", rc.w - 70), "small", "text" if p["owned"] else "gray", (rc.x + 54, rc.y + 8))
        if p["owned"]:
            rarity = PET_RARITY.get(p["rarity"], "")
            ui.text(
                f"Niv. {p['level']}  ·  {rarity}" + (f"  ·  ×{p['owned']}" if p["owned"] > 1 else ""),
                "tiny",
                QUALITY_COLORS.get(max(0, p["rarity"] - 1), (200, 200, 200)),
                (rc.x + 54, rc.y + 28),
            )
        else:
            ui.text("Manquante", "tiny", "orange", (rc.x + 54, rc.y + 28))

    _two_columns(ui, area, "pets", shown, "pets", lambda p: p["id"], cell)

    p = _selected(ui, "pets", shown, lambda e: e["id"])
    if p is None:
        ui.frame(right, "Détail")
        return
    url = battle_pet_url(p["id"])
    lines = [(f"Famille : {PET_TYPES.get(p['type'], '?')}", PET_TYPE_COLORS.get(p["type"], C["light_gray"]))]
    if p["owned"]:
        lines.append(
            (f"Possédée ×{p['owned']}  ·  niveau max. {p['level']}  ·  {PET_RARITY.get(p['rarity'], '')}", C["green"])
        )
    else:
        lines.append(("Pas encore possédée", C["orange"]))
    lines.append(("Combat de mascottes : " + ("oui" if p["battle"] else "non"), C["gray"]))
    source, desc = clean_wow_text(p["source"]).strip(), clean_wow_text(p["desc"]).strip()
    creature = p.get("creature", 0)
    lines += [(source, C["light_gray"]), (desc, C["gray"])]
    _detail(
        ui,
        right,
        "Image de la mascotte",
        PET_TYPE_COLORS.get(p["type"], (60, 60, 70)),
        "object",
        p["name"],
        C["gold"],
        lines,
        url,
        f"Mascotte : {p['name']}",
        _context(
            "Mascotte de combat",
            p["name"],
            "possédée" if p["owned"] else "pas encore possédée",
            [f"Famille : {PET_TYPES.get(p['type'], '?')}", f"Source : {source}", desc],
            url,
        ),
        media=(f"pet:{p['id']}", lambda sid=p["id"], cid=creature: ui.media.bnet.pet_image(sid, cid)),
        view3d=(f"pet:{p['id']}", lambda sid=p["id"], cid=creature, n=p["name"]: ui.pet_3d(sid, cid, n)),
    )


# ===========================================================================
#  Jouets et héritage
# ===========================================================================
def _simple_collection(
    ui, ctx, rect, view, title, entries, filter_key, search_key, subtitle_fn, caption, detail_lines_fn, kind_label
):
    left, right = _layout(rect)
    owned = sum(1 for e in entries if e["owned"])
    ui.frame(left, f"{title} — {owned} obtenus / {len(entries)}")
    _filters(
        ui, left[0] + 16, left[1] + 44, filter_key, [("all", "Tous"), ("owned", "Obtenus"), ("missing", "Manquants")]
    )
    query = ui.input_box((left[0] + 16, left[1] + 80, 360, 28), search_key, "Rechercher…")
    if not entries:
        message(ui, left, [f"{title} non exporté(s)", "Tapez /ha scan en jeu, puis /ha save."])
    shown = [
        e
        for e in _owned_filter(entries, ui.state[filter_key], lambda t: t["owned"])
        if query in (e["name"] or "").lower()
    ]
    shown.sort(key=lambda e: e["name"] or "")
    area = pygame.Rect(left[0] + 10, left[1] + 120, left[2] - 20, left[3] - 132)

    def cell(rc, it, selected):
        name = it["name"] or ui.icons.display_name(it["id"]) or f"Objet {it['id']}"
        quality = QUALITY_COLORS.get(it.get("quality", 1), (255, 255, 255)) if it["owned"] else C["frame"]
        ui.icon("item", it["id"], (rc.x + 5, rc.y + 5, 40, 40), border=quality, fallback=name)
        ui.text(ui.fit(name, "small", rc.w - 70), "small", "text" if it["owned"] else "gray", (rc.x + 54, rc.y + 8))
        ui.text(subtitle_fn(it), "tiny", "green" if it["owned"] else "orange", (rc.x + 54, rc.y + 28))

    _two_columns(ui, area, view, shown, view, lambda t: t["id"], cell)

    it = _selected(ui, view, shown, lambda e: e["id"])
    if it is None:
        ui.frame(right, "Détail")
        return
    name = it["name"] or ui.icons.display_name(it["id"]) or f"Objet {it['id']}"
    url = item_url(it["id"])
    lines = detail_lines_fn(it) + tooltip_detail(ui, it["id"])
    color = QUALITY_COLORS.get(it.get("quality", 1), C["gold"]) if it["owned"] else C["gold"]
    _detail(
        ui,
        right,
        caption,
        (46, 46, 56),
        "object",
        name,
        color,
        lines,
        url,
        f"{kind_label} : {name}",
        _context(kind_label, name, "obtenu" if it["owned"] else "pas encore obtenu", [t for t, _ in lines], url),
        icon=(it["id"], color if it["owned"] else C["frame"]),
    )


def tooltip_detail(ui, item_id):
    """Effets et texte d'ambiance de l'objet (infobulle Wowhead, en cache) : lignes colorées comme dans le jeu."""
    texts = getattr(ui, "item_texts", None)
    if texts is None:
        from wowhead import ItemTexts

        texts = ui.item_texts = ItemTexts(
            enabled=bool(getattr(ui.icons, "enabled", False)), locale=i18n.language() if i18n else "fr"
        )
    lines = texts.get(item_id)
    if lines is None:
        return [("Description : chargement depuis Wowhead…", C["gray"])] if texts.enabled else []
    out = []
    for line in lines:
        low = line.lower()
        if low.startswith(("utilisation", "use:", "équipé", "equip:", "chance", "chances")):
            out.append((line, C["green"]))
        elif line[:1] in '"“«':
            out.append((line, (255, 209, 0)))
        else:
            out.append((line, C["light_gray"]))
    return out


def _toys(ui, ctx, rect):
    _simple_collection(
        ui,
        ctx,
        rect,
        "toys",
        "Jouets",
        ctx.data.toys["list"],
        "toy_filter",
        "toy_search",
        lambda t: "Obtenu" if t["owned"] else "Manquant",
        "Jouet",
        lambda t: [("Obtenu" if t["owned"] else "Pas encore obtenu", C["green"] if t["owned"] else C["orange"])],
        "Jouet",
    )


def _heirlooms(ui, ctx, rect):
    def lines(h):
        out = [("Obtenu" if h["owned"] else "Pas encore obtenu", C["green"] if h["owned"] else C["orange"])]
        if h.get("slot"):
            out.append((f"Emplacement : {h['slot'].replace('INVTYPE_', '').title()}", C["light_gray"]))
        if h.get("source"):
            out.append((clean_wow_text(h["source"]), C["gray"]))
        return out

    _simple_collection(
        ui,
        ctx,
        rect,
        "heirlooms",
        "Héritage",
        ctx.data.heirlooms["list"],
        "toy_filter",
        "heirloom_search",
        lambda t: "Obtenu" if t["owned"] else "Manquant",
        "Objet d'héritage",
        lines,
        "Objet d'héritage",
    )


def _decor(ui, ctx, rect):
    """Décors du logis (addon 1.11, « /ha scan logis ») : compteurs du jeu et décors possédés (rangés / placés)."""
    decor = getattr(ctx.data, "decor", None) or {}
    entries = [dict(d, owned=True, id=d["id"] or 900_000_000 + d.get("record", 0)) for d in decor.get("list") or []]
    if not entries:
        left, right = _layout(rect)
        count = decor.get("owned", 0)
        ui.frame(left, "Décors du logis" + (f" — {count} possédés" if count else ""))
        lines = ["Liste des décors pas encore lue.", "En jeu : /ha scan logis, puis /ha save (addon 1.11)."]
        if count:
            lines.insert(
                0, f"{count} décors possédés" + (f" sur {decor['max']} au maximum" if decor.get("max") else "")
            )
        message(ui, left, lines)
        ui.frame(right, "Détail")
        message(
            ui,
            right,
            [
                "La lecture du catalogue du logis n'a pas encore été vérifiée en jeu :",
                "si la liste reste vide après /ha scan logis, les compteurs restent justes.",
            ],
        )
        return

    def subtitle(d):
        return f"Rangés : {d['stored']} · placés : {d['placed']}"

    def lines(d):
        out = [(subtitle(d), C["green"])]
        if d.get("redeemable"):
            out.append((f"Encore {d['redeemable']} à récupérer", C["orange"]))
        if d.get("source"):
            out.append((clean_wow_text(d["source"]), C["gray"]))
        if decor.get("max"):
            out.append((f"Décors possédés : {decor.get('owned', 0)} / {decor['max']}", C["light_gray"]))
        return out

    _simple_collection(
        ui,
        ctx,
        rect,
        "decor",
        "Décors du logis",
        entries,
        "toy_filter",
        "decor_search",
        subtitle,
        "Décor",
        lines,
        "Décor du logis",
    )


# ===========================================================================
#  Transmoglyphe (apparences obtenues par le compte + ensembles)
# ===========================================================================
def _item_ok(item, class_id):
    if class_id is None:
        return True
    if item["equipLoc"] in ALL_CLASS_SLOTS or item["classID"] != 4:
        return True
    sub = item["subClassID"]
    return sub not in ARMOR_NAMES or ARMOR_OF_CLASS.get(class_id) == sub


def _set_ok(tm_set, class_id):
    return class_id is None or tm_set["classMask"] == 0 or bool(tm_set["classMask"] & (1 << (class_id - 1)))


def _classes_of_item(item):
    if item["equipLoc"] in ALL_CLASS_SLOTS or item["classID"] != 4 or item["subClassID"] not in ARMOR_NAMES:
        return "Toutes les classes"
    sub = item["subClassID"]
    names = [CLASS_FULL.get(cid, name) for cid, name, _ in CLASSES if ARMOR_OF_CLASS[cid] == sub]
    return f"Armure en {ARMOR_NAMES[sub]} : " + ", ".join(names)


def _classes_of_set(tm_set):
    if tm_set["classMask"] == 0:
        return "Toutes les classes"
    return ", ".join(CLASS_FULL.get(cid, name) for cid, name, _ in CLASSES if tm_set["classMask"] & (1 << (cid - 1)))


def _transmog(ui, ctx, rect):
    x, y, w, h = rect
    tm = ctx.data.transmog
    class_id = None  # plus de choix de classe : toutes les apparences du compte
    sel = ui.state["tm_sel"]
    info = _tm_selection(ui, ctx, sel)

    left = (x, y, 760, h)
    right = (x + 776, y, w - 776, h)
    ui.frame(left, "Apparences obtenues par le compte")
    # recherche juste sous le titre, date de l'analyse à côté
    query = ui.input_box((left[0] + 16, left[1] + 46, 420, 30), "tm_search", "Rechercher une apparence ou un ensemble…")
    ui.text(
        "Analyse : " + format_age(tm["updated"]),
        "small",
        "gray",
        (left[0] + left[2] - 20, left[1] + 52),
        anchor="topright",
    )
    if not tm["cats"] and not tm["sets"]:
        message(
            ui, left, ["Transmogrification non exportée", "Tapez /ha scan en jeu (transmog, ensembles), puis /ha save."]
        )
        _tm_detail(ui, ctx, right, info)
        return

    # ------------------------------------------------ liste dépliable
    opened = ui.state["tm_open"]
    rows = []
    for cat in tm["cats"]:
        items = [it for it in tm["items"].get(str(cat["id"]), []) if _item_ok(it, class_id)]
        names = {}
        for it in items:
            names[it["source"]] = it["name"] or ui.icons.display_name(it["id"]) or f"Objet {it['id']}"
        if query:
            items = [it for it in items if query in names[it["source"]].lower()]
        if class_id is not None and not items:
            continue
        if query and not items:
            continue
        rows.append(("cat", cat, len(items)))
        if cat["id"] in opened or query:
            rows += [("item", (cat["id"], it, names[it["source"]]), 0) for it in items]
    sets = [
        s
        for s in tm["sets"]
        if _set_ok(s, class_id) and (not query or query in s["name"].lower() or query in s["label"].lower())
    ]
    owned_sets = [s for s in sets if s["total"] and s["have"] >= s["total"]]
    todo_sets = [s for s in sets if not (s["total"] and s["have"] >= s["total"])]
    if tm["sets"]:
        rows.append(("setsec", None, len(sets)))
        if "sets" in opened or query:
            rows.append(("subhead", f"Ensembles possédés ({len(owned_sets)})", 0))
            rows += [("set", s, 0) for s in sorted(owned_sets, key=lambda s: s["name"])]
            rows.append(("subhead", f"Ensembles à obtenir ({len(todo_sets)})", 0))
            rows += [
                ("set", s, 0) for s in sorted(todo_sets, key=lambda s: (-s["have"] / max(1, s["total"]), s["name"]))
            ]
    heights = {"cat": 44, "setsec": 44, "item": 30, "set": 34, "subhead": 30}
    area = pygame.Rect(left[0] + 10, left[1] + 88, left[2] - 20, left[3] - 100)
    top = ui.scroll_begin("tm_list", area, sum(heights[r[0]] for r in rows) + 8)
    ry = top
    for kind, data, count in rows:
        rh = heights[kind]
        if ry + rh >= area.y and ry <= area.bottom:
            row = pygame.Rect(area.x + 2, ry, area.w - 22, rh - 2)
            if kind in ("cat", "setsec"):
                key = data["id"] if kind == "cat" else "sets"
                is_open = key in opened or bool(query)
                pygame.draw.rect(ui.screen, C["header"], row, border_radius=5)
                pygame.draw.rect(ui.screen, C["header_border"], row, 1, border_radius=5)
                draw_icon(ui.screen, data["id"] if kind == "cat" else "set", (row.x + 8, row.y + 7, 28, 28), C["gold"])
                label = data["name"] if kind == "cat" else "Ensembles"
                ui.text(("▾ " if is_open else "▸ ") + label, "medium", "gold", (row.x + 46, row.y + 10), shadow=True)
                if kind == "cat":
                    ui.text(
                        f"{count} affichées  ·  {data['collected']}/{data['total']} dans le jeu",
                        "small",
                        "light_gray",
                        (row.right - 12, row.y + 12),
                        anchor="topright",
                    )
                else:
                    ui.text(
                        f"{len(owned_sets)} possédés  ·  {len(todo_sets)} à obtenir",
                        "small",
                        "light_gray",
                        (row.right - 12, row.y + 12),
                        anchor="topright",
                    )
                ui.click(row, lambda k=key: opened.remove(k) if k in opened else opened.append(k))
            elif kind == "subhead":
                ui.text(data, "small", "label", (row.x + 20, ry + 7))
            elif kind == "item":
                cat_id, item, name = data
                active = sel == ("item", cat_id, item["source"])
                if active:
                    pygame.draw.rect(ui.screen, (44, 40, 30), row, border_radius=4)
                    pygame.draw.rect(ui.screen, C["gold"], row, 1, border_radius=4)
                elif hover(row):
                    pygame.draw.rect(ui.screen, C["row_hover"], row, border_radius=4)
                quality = QUALITY_COLORS.get(item["quality"], (255, 255, 255))
                if not item["name"] and not ui.icons.display_name(item["id"]):
                    ui.icons.request(item["id"])  # nom dans la langue de l'appli, lu sur Wowhead
                ui.text(ui.fit(name, "small", row.w - 60), "small", quality, (row.x + 30, ry + 5))
                ui.click(row, lambda c=cat_id, s=item["source"]: ui.state.update(tm_sel=("item", c, s)))
            else:
                s = data
                active = sel == ("set", s["id"])
                if active:
                    pygame.draw.rect(ui.screen, (44, 40, 30), row, border_radius=4)
                    pygame.draw.rect(ui.screen, C["gold"], row, 1, border_radius=4)
                elif hover(row):
                    pygame.draw.rect(ui.screen, C["row_hover"], row, border_radius=4)
                complete = s["total"] and s["have"] >= s["total"]
                ui.text(
                    ui.fit(s["name"] + (f"  —  {s['label']}" if s["label"] else ""), "small", row.w - 150),
                    "small",
                    "green" if complete else "text",
                    (row.x + 30, ry + 7),
                )
                ui.text(
                    f"{s['have']}/{s['total']}",
                    "small",
                    "green" if complete else "orange",
                    (row.right - 12, ry + 7),
                    anchor="topright",
                )
                ui.click(row, lambda sid=s["id"]: ui.state.update(tm_sel=("set", sid)))
        ry += rh
    ui.scroll_end()
    if not rows:
        message(ui, area, ["Aucune apparence ne correspond"])
    _tm_detail(ui, ctx, right, info)


def _tm_selection(ui, ctx, sel):
    """Description de la sélection courante (apparence ou ensemble) : titre, lignes, liens, contexte pour
    l'assistant."""
    tm = ctx.data.transmog
    if not sel:
        return None
    if sel[0] == "item":
        for item in tm["items"].get(str(sel[1]), []):
            if item["source"] == sel[2]:
                name = item["name"] or ui.icons.display_name(item["id"]) or f"Objet {item['id']}"
                if not item["name"]:
                    ui.icons.request(item["id"])
                cat = next((c["name"] for c in tm["cats"] if c["id"] == sel[1]), "")
                url = item_url(item["id"])
                lines = [
                    (f"Catégorie : {cat}", C["light_gray"]),
                    (_classes_of_item(item), C["gray"]),
                    ("Apparence obtenue par le compte", C["green"]),
                ]
                return {
                    "title": name,
                    "color": QUALITY_COLORS.get(item["quality"], C["gold"]),
                    "lines": lines,
                    "url": url,
                    "caption": "Apparence",
                    "item": item["id"],
                    "equipLoc": item["equipLoc"],
                    "quality": item["quality"],
                    "llm_title": f"Apparence : {name}",
                    "llm_context": _context(
                        "Apparence de transmogrification",
                        name,
                        "obtenue",
                        [f"Catégorie : {cat}", _classes_of_item(item)],
                        url,
                    ),
                }
    else:
        for s in tm["sets"]:
            if s["id"] == sel[1]:
                url = transmog_set_url(s["id"])
                complete = s["total"] and s["have"] >= s["total"]
                lines = [
                    (s["label"], C["light_gray"]),
                    (_classes_of_set(s), C["gray"]),
                    (f"{s['have']}/{s['total']} pièces obtenues", C["green"] if complete else C["orange"]),
                ]
                return {
                    "title": s["name"],
                    "color": C["gold"],
                    "lines": lines,
                    "url": url,
                    "caption": "Ensemble",
                    "set": s["id"],
                    "llm_title": f"Ensemble : {s['name']}",
                    "llm_context": _context(
                        "Ensemble de transmogrification",
                        s["name"],
                        f"{s['have']}/{s['total']} pièces obtenues",
                        [s["label"], _classes_of_set(s)],
                        url,
                    ),
                }
    return None


# ===========================================================================
#  Essayage : fenêtre de personnage où l'on pose des apparences et des ensembles
# ===========================================================================
TM_LEFT = [(1, "Tête"), (3, "Épaules"), (15, "Dos"), (5, "Torse"), (4, "Chemise"), (19, "Tabard"), (9, "Poignets")]
TM_RIGHT = [(10, "Mains"), (6, "Taille"), (7, "Jambes"), (8, "Pieds")]
TM_BOTTOM = [(16, "Main droite"), (17, "Main gauche")]
# emplacement de l'objet (addon : INVTYPE_… ; Battle.net : type d'apparence) → emplacement du personnage
TM_SLOT = {
    "HEAD": 1,
    "SHOULDER": 3,
    "SHOULDERS": 3,
    "CLOAK": 15,
    "BACK": 15,
    "CHEST": 5,
    "ROBE": 5,
    "BODY": 4,
    "SHIRT": 4,
    "TABARD": 19,
    "WRIST": 9,
    "WRISTS": 9,
    "HAND": 10,
    "HANDS": 10,
    "WAIST": 6,
    "LEGS": 7,
    "FEET": 8,
    "WEAPON": 16,
    "WEAPONMAINHAND": 16,
    "2HWEAPON": 16,
    "TWOHWEAPON": 16,
    "RANGED": 16,
    "RANGEDRIGHT": 16,
    "WEAPONOFFHAND": 17,
    "SHIELD": 17,
    "HOLDABLE": 17,
}


def tm_slot_of(kind):
    return TM_SLOT.get(str(kind or "").replace("INVTYPE_", "").upper())


def _tm_apply(ui, info):
    """Pose la sélection sur le personnage : une apparence dans son emplacement, un ensemble en entier."""
    tried = ui.state.setdefault("tm_try", {})
    if info.get("item"):
        slot = tm_slot_of(info.get("equipLoc"))
        if slot:
            tried[slot] = {
                "item": info["item"],
                "name": info["title"],
                "quality": info.get("quality", 1),
                "display": None,
            }
        return True
    if info.get("set"):
        if ui.media is None or not ui.media.available():
            return True  # sans Battle.net, pas de liste des pièces : rien à poser
        key = f"set:{info['set']}"
        ui.media.request(key, lambda sid=info["set"]: ui.media.bnet.set_pieces(sid))
        pieces = ui.media.value(key)
        if not pieces:
            return ui.media.state(key) == "erreur"  # pas encore chargé : on réessaiera à l'image suivante
        for piece in pieces:
            slot = tm_slot_of(piece.get("slotType"))
            if slot:
                tried[slot] = {
                    "item": piece["item"],
                    "name": piece.get("name", ""),
                    "quality": 4,
                    "display": piece.get("display"),
                }
        return True
    return True


def _tm_3d_loader(ui, c, tried):
    """Le personnage (vue locale : fichiers du jeu) avec les pièces essayées ; apparences lues dans les tables du jeu,
    Battle.net seulement sans vue locale."""
    pieces = sorted((slot, t["item"], t.get("display")) for slot, t in tried.items())

    def load():
        import features

        base = ui.character_3d(c)
        displays = []
        local = ui.engine3d_active()
        for slot, item, display in pieces:
            if local:
                from aetherwow3d import snapshot

                assets = ui.engine3d.assets(features.current_folder())
                found = (snapshot.view_slot(assets, slot, item), snapshot.display_id(assets, item))
                found = found if found[0] and found[1] else None
            else:
                found = model3d.appearance_display(ui.media.bnet, item)
            if found:
                displays.append((found[0], int(display) if display else found[1]))
        return dict(model3d.try_on(base, displays), caption="Essayage")

    return f"tm:{c.realm}:{c.name}:" + json.dumps(pieces), load  # par personnage : pas de mélange


def _tm_slot(ui, rect, slot_id, label, tried, worn):
    rect = pygame.Rect(rect)
    piece = tried.get(slot_id)
    pygame.draw.rect(ui.screen, (9, 9, 12), rect, border_radius=4)
    if piece:
        quality = QUALITY_COLORS.get(piece.get("quality", 1), C["gold"])
        ui.icon("item", piece["item"], rect, border=C["gold"], fallback=piece.get("name", ""))
        pygame.draw.rect(ui.screen, C["gold"], rect.inflate(4, 4), 1, border_radius=6)
        ui.tip(
            rect,
            {
                "rows": [
                    (piece.get("name") or f"Objet {piece['item']}", quality, ""),
                    (f"{label} : essayé", C["gold"], ""),
                ],
                "footer": "Clic : retirer",
            },
        )
        ui.click(rect, lambda s=slot_id: ui.state["tm_try"].pop(s, None))
    elif worn:
        ui.icon(
            "item",
            worn["id"],
            rect,
            border=QUALITY_COLORS.get(worn.get("quality", 1), C["frame"]),
            fallback=worn.get("name", label),
        )
        ui.tip(
            rect,
            {
                "rows": [
                    (worn.get("name") or label, QUALITY_COLORS.get(worn.get("quality", 1), C["text"]), ""),
                    (f"{label} : porté", C["light_gray"], ""),
                ]
            },
        )
    else:
        pygame.draw.rect(ui.screen, (52, 52, 58), rect, 1, border_radius=4)
        ui.text(label[:4] + ".", "tiny", (78, 78, 86), rect.center, anchor="center")


def _tm_detail(ui, ctx, rect, info):
    x, y, w, h = rect
    ui.frame(rect, "Essayage")
    c = ctx.character
    tried = ui.state.setdefault("tm_try", {})
    if info and ui.state.get("tm_applied") != ui.state.get("tm_sel"):
        if _tm_apply(ui, info):
            ui.state["tm_applied"] = ui.state.get("tm_sel")

    # tailles calculées sur la hauteur du cadre : 7 rangées + les armes, puis le bloc de la sélection (aide,
    # nom, 2 lignes, boutons Wowhead / Hermes) séparé de l'essayage
    text_h = 18 + 38 + 2 * 21 + 8 + 58
    pitch = max(36, min(58, (h - 46 - text_h - 10) // (len(TM_LEFT) + 1)))
    size = pitch - 8
    top = y + 46
    # vue 3D deux fois moins large que la place disponible, centrée, emplacements collés de chaque côté
    model_w = max(160, (w - 32 - 2 * size - 24) // 2)
    left_x = x + (w - (model_w + 2 * size + 24)) // 2
    right_x = left_x + size + 12 + model_w + 12
    model = (left_x + size + 12, top, model_w, len(TM_LEFT) * pitch - (pitch - size))
    for row, (slot, label) in enumerate(TM_LEFT):
        _tm_slot(ui, (left_x, top + row * pitch, size, size), slot, label, tried, c.equipment.get(slot))
    for row, (slot, label) in enumerate(TM_RIGHT):
        _tm_slot(ui, (right_x, top + row * pitch, size, size), slot, label, tried, c.equipment.get(slot))
    wy = top + len(TM_LEFT) * pitch - 4
    for i, (slot, label) in enumerate(TM_BOTTOM):
        wx = model[0] + model[2] // 2 - size - 6 + i * (size + 12)
        _tm_slot(ui, (wx, wy, size, size), slot, label, tried, c.equipment.get(slot))

    # le personnage : rendu Battle.net (fixe) ; l'essayage se voit dans la vue 3D
    if c.name and c.realm and ui.bnet_images():
        key = f"char:{c.realm}:{c.name}"
        ui.media.request(key, lambda: ui.media.bnet.character_render(c.realm, c.name))
        ui.media_view(model, key, "Votre personnage", (46, 46, 56), "person")
        loader_key, loader = _tm_3d_loader(ui, c, tried)
        ui.view3d_box(model, loader_key, loader)
        ui.barber_hint(c, model)
    elif c.name and ui.engine3d_active() and ui.view3d_enabled():  # vue locale : aucune clé Battle.net
        ui.model_placeholder(model, "Votre personnage", (46, 46, 56), "person")
        loader_key, loader = _tm_3d_loader(ui, c, tried)
        ui.view3d_box(model, loader_key, loader)
        ui.barber_hint(c, model)
    else:
        ui.model_placeholder(
            model, "Votre personnage", (46, 46, 56), "person", note="image : API Battle.net (Paramètres > Jeu)"
        )

    by = wy + size + 10
    n = len(tried)
    if ui.view3d_enabled():
        hint = "Cliquez une apparence ou un ensemble : il se pose sur le personnage (vue 3D)."
    else:
        hint = "Cliquez une apparence ou un ensemble pour le poser. Voir l'essayage : Paramètres > Jeu > Vue 3D."
    ui.text(ui.fit(hint, "tiny", w - 32), "tiny", "gray", (x + 16, by))
    ui.pill(
        (x + w - 16 - 190, by + 20, 190, 28),
        f"Tout retirer ({n})" if n else "Rien d'essayé",
        False,
        lambda: (ui.state["tm_try"].clear(), ui.state.update(tm_applied=ui.state.get("tm_sel"))),
    )
    # bloc de la sélection : fond à part, sous un filet, boutons en bas
    block = pygame.Rect(x + 8, by + 54, w - 16, y + h - 8 - (by + 54))
    pygame.draw.line(ui.screen, C["header_border"], (x + 16, by + 50), (x + w - 16, by + 50), 1)
    if block.h > 20:
        pygame.draw.rect(ui.screen, (20, 19, 24), block, border_radius=6)
        pygame.draw.rect(ui.screen, C["frame"], block, 1, border_radius=6)
    if not info:
        ui.text("Choisissez une apparence ou un ensemble dans la liste", "small", "gray", (x + 16, by + 24))
        return
    ui.text(ui.fit(info["title"], "large", w - 48), "large", info["color"], (x + 18, block.y + 8), shadow=True)
    ry = block.y + 44
    for text, color in info["lines"]:
        if text and ry + 20 < block.bottom - 46:
            ui.text(ui.fit(text, "small", w - 40), "small", color, (x + 18, ry))
            ry += 21
    ui.detail_buttons(x + 18, block.bottom - 42, info["url"], info["llm_title"], info["llm_context"])
