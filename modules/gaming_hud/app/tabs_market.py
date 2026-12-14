"""
Onglet « Hôtel des ventes et addons » : prix des objets (API Battle.net, TradeSkillMaster, Auctionator), valeur des
sacs et des banques, recherche d'un objet avec l'historique des prix, et explorateur des données de tous les addons
installés. Lecture seule : l'appli n'achète ni ne vend rien, et n'écrit jamais dans les fichiers du jeu.
"""

import threading
import time

import profit
import pygame
from addon_data import Market, installed_addons, load_saved_variables, saved_variable_files, tree_rows
from bnet import REGIONS, BnetError
from character import Character
from tabutil import format_age, hover, message
from theme import QUALITY_COLORS, C
from wowhead import item_url

from config import WoWConfig


def _banks(data):
    """Banques du personnage affiché (bataillon seulement là où la version l'a)."""
    import features

    names = ("characterBank", "warbandBank", "guildBank") if features.has("warband") else ("characterBank", "guildBank")
    return [getattr(data, name, None) for name in names]


VIEWS = (
    ("value", "Valeur des sacs"),
    ("banks", "Valeur des banques"),
    ("craft", "Rentabilité des recettes"),
    ("search", "Rechercher un prix"),
    ("addons", "Données des addons"),
)


def _money(copper):
    return Character.format_money(int(copper)) if copper else "—"


# champs des sources de prix (TSM surtout) : libellé français, et s'il s'agit d'un prix ou d'un nombre
FIELDS = {
    "minimum": ("prix minimum", True),
    "en vente": ("quantité en vente", False),
    "minBuyout": ("achat immédiat minimum (royaume)", True),
    "numAuctions": ("enchères (royaume)", False),
    "marketValueRecent": ("valeur de marché récente (royaume)", True),
    "historical": ("historique (royaume)", True),
    "regionMarketValue": ("valeur de marché (région)", True),
    "regionHistorical": ("historique (région)", True),
    "regionSale": ("prix de vente moyen (région)", True),
    "regionSoldPerDay": ("ventes par jour (région)", False),
    "regionSalePercent": ("taux de vente (région)", False),
}


def _field(key, value):
    label, is_price = FIELDS.get(key, (key, True))
    if is_price:
        return label, _money(value)
    # nombres affichés tels que la source les écrit (l'échelle de certains champs de TSM n'est pas documentée)
    return label, f"{value:,}".replace(",", " ")


# ===========================================================================
#  Chargement des prix (dans un fil : les fichiers d'addons peuvent peser plusieurs Mo)
# ===========================================================================
def _market(ui, realm):
    store = ui.state.setdefault("market_job", {"busy": False, "note": "", "ok": True})
    if ui.market is None or ui.market.realm != realm or ui.market.wow_path != WoWConfig.WOW_PATH:
        ui.market = Market(WoWConfig.WOW_PATH, realm)
        _reload(ui, with_bnet=False)
    return ui.market, store


def _reload(ui, with_bnet=True):
    store = ui.state.setdefault("market_job", {"busy": False, "note": "", "ok": True})
    if store["busy"]:
        return
    store.update(busy=True, note="Lecture des prix…", ok=True)
    import features

    market, media = ui.market, ui.media
    flavor = features.flavor()

    def work():
        notes = []
        try:
            market.reload()
            if with_bnet and bnet_enabled(ui) and media is not None and media.available():
                if flavor == "retail":
                    prices = dict(media.bnet.commodities())
                    if market.realm:
                        prices.update(media.bnet.realm_auctions(market.realm))
                else:  # royaumes Classic : autre espace de l'API, hôtel de la faction
                    if not market.realm:
                        raise BnetError("royaume du personnage inconnu (tapez /ha save en jeu)")
                    prices = dict(media.bnet.classic_auctions(market.realm, flavor, getattr(market, "faction", "")))
                market.set_bnet(prices)
                notes.append(f"Battle.net : {len(prices)} objets en vente")
        except BnetError as e:
            notes.append(f"Battle.net : {e}")
            store["ok"] = False
        except Exception as e:  # fichier d'addon illisible : les autres sources restent utilisables
            notes.append(f"Erreur : {e}")
            store["ok"] = False
        store.update(busy=False, note="  ·  ".join(notes) or "Prix relus.")

    threading.Thread(target=work, daemon=True).start()


# ===========================================================================
#  Onglet
# ===========================================================================
def draw_market(ui, ctx, rect):
    x, y, w, h = rect
    character = getattr(ctx, "character", None)
    realm = getattr(character, "realm", "") or ""
    region = str(getattr(character, "region", "") or "").lower()
    if ui.settings is not None and not ui.settings.get("bnet.region") and region in REGIONS:
        ui.settings.set("bnet.region", region)  # région du compte lue par l'addon : rien à choisir
        ui.settings.save()
    market, job = _market(ui, realm)
    market.faction = getattr(character, "faction", "") or ""
    left = (x, y, 340, h)
    right = (x + 356, y, w - 356, h)
    view = ui.state.setdefault("market_view", "value")

    ui.frame(left, "Hôtel des ventes")
    py = y + 46
    for i, (key, label) in enumerate(VIEWS):
        ui.pill((x + 16, py + i * 40, 308, 30), label, view == key, lambda k=key: ui.state.update(market_view=k))
    py += len(VIEWS) * 40 + 16

    ui.text("Sources de prix", "small", "label", (x + 16, py))
    py += 24
    for name, count, when in market.sources():
        color = "green" if count else "gray"
        ui.text(ui.fit(name, "small", 190), "small", color, (x + 16, py))
        ui.text(f"{count} objets" if count else "aucune donnée", "tiny", "gray", (x + 324, py + 2), anchor="topright")
        if when:
            ui.text(f"données {format_age(when)}", "tiny", "gray", (x + 324, py + 18), anchor="topright")
        py += 36
    ui.pill(
        (x + 16, py, 308, 28), "Relire les prix" + (" (en cours…)" if job["busy"] else ""), False, lambda: _reload(ui)
    )
    py += 34
    if job["note"]:
        for line in ui.wrap(job["note"], "tiny", 308)[:3]:
            ui.text(line, "tiny", "green" if job["ok"] else "orange", (x + 16, py))
            py += 16
    _bnet_status(ui, (x + 16, py + 8, 308, y + h - py - 16))

    if view == "value":
        _draw_value(
            ui,
            right,
            market,
            getattr(ctx, "inventory", None) and ctx.inventory.items or [],
            "Valeur des sacs",
            "Sacs vides, ou personnage pas encore lu.",
        )
    elif view == "banks":
        data = getattr(ctx, "data", None)
        items = []
        for bank in _banks(data):
            for tab in (bank or {}).get("tabs", []):
                items += tab.get("items", [])
        import features

        _draw_value(
            ui,
            right,
            market,
            items,
            "Valeur des banques (personnage, bataillon, guilde)"
            if features.has("warband")
            else "Valeur des banques (personnage, guilde)",
            "Banques jamais consultées : ouvrez-les une fois en jeu, puis /ha save.",
        )
    elif view == "craft":
        _draw_profit(ui, right, market, getattr(ctx, "craft", None))
    elif view == "search":
        _draw_search(ui, right, market, ctx)
    else:
        _draw_addons(ui, right)


# ---------------------------------------------------------------------------
#  Réglages Battle.net (dans le panneau de gauche)
# ---------------------------------------------------------------------------
def _bnet_configured(ui):
    return bool(ui.settings and ui.settings.get("bnet.client_id") and ui.settings.get("bnet.client_secret"))


def bnet_enabled(ui):
    """Scan de l'HdV par l'API Battle.net : option (activée d'office si une clé était déjà réglée)."""
    if ui.settings is None:
        return False
    return bool(ui.settings.get("market.bnet", _bnet_configured(ui)))


def _toggle_bnet(ui):
    ui.settings.set("market.bnet", not bnet_enabled(ui))
    ui.settings.save()


def _bnet_status(ui, rect):
    """État de l'API dans l'onglet ; les identifiants se règlent dans Paramètres généraux > Jeu."""
    x, y, w, h = rect
    if h < 80 or ui.settings is None:
        return
    pygame.draw.line(ui.screen, C["header_border"], (x, y), (x + w, y), 1)
    ui.text("Scan en jeu (méthode principale)", "small", "gold", (x, y + 8))
    ty = y + 30
    for line in ui.wrap(
        "Hôtel des ventes ouvert : « Scanner (Hermes) » ou « Auto : oui », puis /ha save. Aucune clé API.", "tiny", w
    )[:3]:
        ui.text(line, "tiny", "light_gray", (x, ty))
        ty += 16
    if h < ty - y + 100:
        return
    ty += 8
    ui.text("API Battle.net (option)", "small", "gold", (x, ty))
    ok = _bnet_configured(ui)
    on = bnet_enabled(ui)
    ui.text("Identifiants enregistrés" if ok else "Aucun identifiant", "tiny", "green" if ok else "gray", (x, ty + 22))
    ui.pill((x, ty + 42, w // 2 - 4, 28), "Activée" if on else "Désactivée", on, lambda: _toggle_bnet(ui))
    ui.pill((x + w // 2 + 4, ty + 42, w // 2 - 4, 28), "Régler la clé", False, lambda: ui.open_settings("game"))


def bnet_settings(ui, rect):
    """Identifiants Battle.net (Paramètres généraux > Jeu). Enregistrés dans settings.json sur ce PC."""
    x, y, w, h = rect
    if ui.settings is None:
        return
    if "bn_id" not in ui.inputs:
        ui.inputs["bn_id"] = str(ui.settings.get("bnet.client_id", "") or "")
        ui.inputs["bn_secret"] = str(ui.settings.get("bnet.client_secret", "") or "")
    region = str(ui.settings.get("bnet.region", "") or "eu")
    ui.text("API Battle.net (facultative)", "medium", "gold", (x, y), shadow=True)
    ok = _bnet_configured(ui)
    ui.text(
        "Identifiants enregistrés" if ok else "Aucun identifiant enregistré",
        "small",
        "green" if ok else "gray",
        (x + w, y + 6),
        anchor="topright",
    )
    y += 40
    for line in (
        "Prix de l'Hôtel des ventes sans être en jeu (le scan en jeu reste la méthode principale) ;",
        "apparence Retail seulement si la vue 3D locale (AetherWow3D) n'est pas disponible.",
    ):
        ui.text(line, "small", "gray", (x, y))
        y += 24
    y += 14
    ui.text("Client ID", "small", "label", (x, y + 6))
    ui.input_box((x + 150, y, w - 150, 30), "bn_id", "Client ID")
    y += 46
    ui.text("Client secret", "small", "label", (x, y + 6))
    ui.input_box((x + 150, y, w - 150 - 40, 30), "bn_secret", "Client secret", mask=True)
    ui.pill((x + w - 34, y, 34, 30), "×", False, lambda: _clear_bnet(ui))
    y += 48
    ui.text("Région", "small", "label", (x, y + 5))
    for i, code in enumerate(REGIONS):
        ui.pill(
            (x + 150 + i * 56, y, 50, 28),
            code.upper(),
            region == code,
            lambda c=code: (ui.settings.set("bnet.region", c), ui.settings.save()),
        )
    ui.pill((x + w - 170, y, 170, 28), "Enregistrer", True, lambda: _save_bnet(ui))
    y += 46
    link = pygame.Rect(x, y, 420, 18)
    ui.text(
        "Créer des identifiants (gratuit) : develop.battle.net",
        "tiny",
        "light_gray" if not hover(link) else "gold",
        (x, y),
    )
    ui.link(link, "https://develop.battle.net/access/clients")
    y += 44
    enabled = bool(ui.settings.get("model3d.enabled", False))
    ui.pill(
        (x, y, 300, 28),
        "Vue 3D : " + ("activée" if enabled else "désactivée"),
        enabled,
        lambda: ui._toggle_setting("model3d.enabled"),
    )
    local = ui.settings.get("model3d.engine", "aetherwow3d") == "aetherwow3d" and ui.engine3d is not None
    ui.pill(
        (x, y + 44, 300, 28),
        "Moteur : " + ("AetherWow3D (local)" if local else "Wowhead (web)"),
        local,
        lambda: (ui.settings.set("model3d.engine", "wowhead" if local else "aetherwow3d"), ui.settings.save()),
    )
    for i, line in enumerate(
        (
            "Facultatif. Personnage, montures, mascottes, créatures et essayage en 3D, incrustés",
            "dans les aperçus (souris : tourner, molette : zoom, Ctrl+glisser : déplacer).",
            "AetherWow3D : modèles lus dans le jeu installé, rendu local (OpenGL), animations.",
            "Wowhead : visionneuse web (usage personnel), identifiants Battle.net requis.",
        )
    ):
        ui.text(line, "tiny", "gray", (x + 316, y + 1 + i * 18))
    y += 84


def _save_bnet(ui):
    ui.settings.set("bnet.client_id", ui.inputs.get("bn_id", "").strip())
    ui.settings.set("bnet.client_secret", ui.inputs.get("bn_secret", "").strip())
    if ui.settings.get("bnet.client_id") and not ui.settings.get("bnet.region"):
        ui.settings.set("bnet.region", "eu")
    if not ui.settings.save():
        ui.notify("Impossible d'enregistrer les identifiants (settings.json) : voir la console", 8)
        return
    if ui.media is not None and ui.media.bnet is not None:
        ui.media.bnet._token = ""  # nouveaux identifiants : nouveau jeton
    ui.notify("Identifiants Battle.net enregistrés (pour toutes les copies de l'appli)")
    _reload(ui)


def _clear_bnet(ui):
    ui.inputs["bn_secret"] = ""
    ui.settings.set("bnet.client_secret", "")
    ui.settings.save()
    ui.notify("Secret Battle.net effacé de settings.json")


# ---------------------------------------------------------------------------
#  Valeur d'une liste d'objets
# ---------------------------------------------------------------------------
def _item_tip(ui, market, item_id, name, quality):
    rows = [(name, quality, "")]
    for source, info in market.details(item_id).items():
        rows.append((f"{source} : {_money(info.get('prix'))}", C["gold"], ""))
        for key, value in info.items():
            if key == "prix":
                continue
            label, shown = _field(key, value)
            rows.append((f"   {label} : {shown}", C["light_gray"], ""))
    if len(rows) == 1:
        rows.append(("Aucun prix connu", C["gray"], ""))
    return {"rows": rows, "border": quality, "footer": "Clic : ouvrir sur Wowhead"}


def _draw_value(ui, rect, market, items, title, empty):
    x, y, w, h = rect
    ui.frame(rect, title)
    if not items:
        message(ui, rect, [empty])
        return
    total, rows = market.value_of(items)
    priced = sum(1 for _i, price, _t, _s in rows if price)
    ui.text(f"Valeur estimée : {_money(total)}", "large", "gold", (x + 16, y + 44), shadow=True)
    ui.text(f"{priced} objets sur {len(rows)} ont un prix connu", "small", "gray", (x + 16, y + 76))
    context = [
        f"{(i.get('name') or i['id'])} x{i.get('quantity', i.get('count', 1))} : {_money(p)} l'unité ({s})"
        for i, p, _t, s in rows[:30]
        if p
    ]
    ui.pill(
        (x + w - 226, y + 44, 210, 32),
        "Conseil de vente (Hermes)",
        False,
        lambda: ui.ask_assistant(
            f"Hôtel des ventes : {title.lower()}",
            "Prix estimés (cuivre → or) des objets les plus précieux :\n" + "\n".join(context),
            suggestions=[
                "Que devrais-je vendre en priorité, et à quel prix ?",
                "Qu'est-ce que je devrais garder ?",
                "Ces prix sont-ils intéressants pour revendre ?",
            ],
        ),
    )
    area = pygame.Rect(x + 10, y + 104, w - 20, h - 116)
    top = ui.scroll_begin("market_" + title, area, len(rows) * 40)
    for n, (item, price, line_total, source) in enumerate(rows):
        ry = top + n * 40
        if ry + 40 < area.y or ry > area.bottom:
            continue
        row = pygame.Rect(area.x, ry, area.w - 12, 36)
        if hover(row):
            pygame.draw.rect(ui.screen, C["row_hover"], row, border_radius=4)
        quality = QUALITY_COLORS.get(item.get("quality", 1), (255, 255, 255))
        name = item.get("name") or ui.icons.display_name(item["id"]) or f"Objet {item['id']}"
        quantity = item.get("quantity", item.get("count", 1))
        ui.icon("item", item["id"], (row.x + 2, row.y + 2, 32, 32), border=quality, fallback=name)
        ui.text(ui.fit(f"{name}  x{quantity}", "small", row.w - 420), "small", quality, (row.x + 44, row.y + 8))
        if price:
            ui.money(price, "small", (row.right - 250, row.y + 8), color="light_gray")
            ui.money(line_total, "small", (row.right - 80, row.y + 8), color="gold")
        else:
            ui.text("prix inconnu", "small", "gray", (row.right - 250, row.y + 8), anchor="topright")
        ui.text(source or "", "tiny", "gray", (row.right - 6, row.y + 10), anchor="topright")
        ui.tip(row, lambda iid=item["id"], nm=name, q=quality: _item_tip(ui, market, iid, nm, q))
        ui.link(row, item_url(item["id"]))
    ui.scroll_end()


# ---------------------------------------------------------------------------
#  Rentabilité des recettes (profit.py)
# ---------------------------------------------------------------------------
def _signed(copper):
    return ("-" if copper < 0 else "+") + _money(abs(copper)) if copper else "0"


def _draw_profit(ui, rect, market, craft):
    x, y, w, h = rect
    ui.frame(rect, "Rentabilité des recettes")
    recipes = [
        r
        for r in (craft.recipes if craft is not None else [])
        if r.get("source") == "game" and r.get("learned") is not False
    ]
    rows = profit.ranking(recipes, market)
    if not rows:
        lines = (
            [
                "Ouvrez la fenêtre d'un métier en jeu (addon 1.11), puis /ha save :",
                "l'addon lit alors l'objet fabriqué par chaque recette.",
            ]
            if recipes
            else ["Recettes pas encore lues : ouvrez la fenêtre d'un métier en jeu,", "puis tapez /ha save."]
        )
        message(ui, rect, lines + ["Les prix viennent des sources à gauche (Battle.net, TSM, Auctionator)."])
        return
    priced = [r for r in rows if r["profit"] is not None]
    ui.text(f"{len(priced)} recette(s) chiffrée(s) sur {len(rows)}", "small", "light_gray", (x + 16, y + 46))
    ui.text("Composants de base au prix de l'HdV · vente moins 5 % de commission", "tiny", "gray", (x + 16, y + 70))
    ui.pill((x + w - 226, y + 44, 210, 32), "Conseil (Hermes)", False, lambda: _ask_profit(ui, rows))
    # trois colonnes de montants alignées à droite, larges assez pour « 12 345 [or] 67 [arg] 89 [cu] »
    col = 170
    cols = ((w - 34 - 2 * col, "Coût"), (w - 34 - col, "Vente nette"), (w - 34, "Bénéfice"))
    for cx, label in cols:
        ui.text(label, "tiny", "label", (x + cx, y + 96), anchor="topright")
    area = pygame.Rect(x + 10, y + 116, w - 20, h - 128)
    top = ui.scroll_begin("market_profit", area, len(rows) * 36)
    for n, r in enumerate(rows):
        ry = top + n * 36
        if ry + 36 < area.y or ry > area.bottom:
            continue
        row = pygame.Rect(area.x, ry, area.w - 12, 32)
        if hover(row):
            pygame.draw.rect(ui.screen, C["row_hover"], row, border_radius=4)
        ui.icon("item", r["out"], (row.x + 2, row.y + 2, 28, 28), border=C["frame"], fallback=r["name"])
        ui.text(
            ui.fit(f"{r['name']}  ·  {r['profession']}", "small", cols[0][0] - col - 50),
            "small",
            "text",
            (row.x + 40, row.y + 7),
        )
        ui.money(r["cost"], "small", (x + cols[0][0], row.y + 7), color="light_gray")
        if r["value"] is not None:
            ui.money(r["value"], "small", (x + cols[1][0], row.y + 7), color="light_gray")
        else:
            ui.text("prix inconnu", "small", "gray", (x + cols[1][0], row.y + 7), anchor="topright")
        if r["profit"] is None:
            ui.text("incomplet", "small", "gray", (x + cols[2][0], row.y + 7), anchor="topright")
        else:
            ui.money(
                abs(r["profit"]),
                "small",
                (x + cols[2][0], row.y + 7),
                color="green" if r["profit"] > 0 else "red",
                sign="+" if r["profit"] > 0 else "-",
            )
        tip = [(r["name"], C["gold"], "")]
        if r["missing"]:
            tip.append(("Sans prix : " + ", ".join(r["missing"][:4]), C["orange"], ""))
        if r["quantity"] != 1:
            tip.append((f"Quantité fabriquée : {r['quantity']:g} en moyenne", C["light_gray"], ""))
        tip.append(("Estimation : rangs de qualité et composants optionnels non comptés.", C["gray"], ""))
        ui.tip(row, lambda t=tip: {"rows": t, "border": C["header_border"], "footer": "Clic : ouvrir sur Wowhead"})
        ui.link(row, item_url(r["out"]))
    ui.scroll_end()


def _ask_profit(ui, rows):
    text = profit.ADVICE_PROMPT + profit.describe(rows, _money)
    chat = getattr(ui, "chat", None)
    if chat is not None and chat.uses_hermes() and "Hermes" in ui.TABS:
        import chatview

        if chatview.send_from(ui, chat, "hermes_msg", text):
            ui._switch_tab(ui.TABS.index("Hermes"))
        return
    ui.ask_assistant(
        "Rentabilité des recettes",
        text,
        suggestions=["Que devrais-je fabriquer cette semaine ?", "Quels composants récolter moi-même ?"],
    )


# ---------------------------------------------------------------------------
#  Recherche d'un objet et historique
# ---------------------------------------------------------------------------
def _known_items(ctx):
    """Objets connus de l'appli (sacs, banques, équipement) : {id: (nom, qualité)}."""
    known = {}
    pools = [getattr(getattr(ctx, "inventory", None), "items", []) or []]
    data = getattr(ctx, "data", None)
    for bank in _banks(data):
        for tab in (bank or {}).get("tabs", []):
            pools.append(tab.get("items", []))
    equipment = getattr(getattr(ctx, "character", None), "equipment", {}) or {}
    pools.append([i for i in equipment.values() if i])
    for pool in pools:
        for item in pool:
            if item.get("id") and item.get("name"):
                known[int(item["id"])] = (item["name"], item.get("quality", 1))
    return known


def _draw_search(ui, rect, market, ctx):
    x, y, w, h = rect
    ui.frame(rect, "Rechercher un prix")
    query = ui.input_box((x + 16, y + 46, 360, 28), "market_search", "Nom ou numéro d'objet…").strip().lower()
    known = _known_items(ctx)
    if query.isdigit():
        matches = [(int(query), known.get(int(query), (f"Objet {query}", 1)))]
    elif len(query) >= 2:
        matches = sorted(((i, v) for i, v in known.items() if query in v[0].lower()), key=lambda kv: kv[1][0])[:12]
    else:
        matches = []
    ui.text(
        "Objets de vos sacs, banques et équipement ; un numéro d'objet marche pour tout le reste.",
        "tiny",
        "gray",
        (x + 392, y + 54),
    )
    if not matches:
        message(
            ui,
            (x, y + 60, w, h - 60),
            ["Tapez au moins deux lettres du nom d'un objet,", "ou son numéro (visible sur Wowhead)."],
        )
        return
    selected = ui.state.get("market_item")
    if selected not in [m[0] for m in matches]:
        selected = matches[0][0]
    py = y + 90
    for item_id, (name, _quality) in matches:
        cell = pygame.Rect(x + 16, py, 300, 30)
        active = item_id == selected
        ui.pill(cell, ui.fit(name, "small", 280), active, lambda i=item_id: ui.state.update(market_item=i))
        py += 34
    name, quality = dict(matches)[selected]
    dx, dy, dw = x + 336, y + 90, w - 352
    color = QUALITY_COLORS.get(quality, (255, 255, 255))
    ui.icon("item", selected, (dx, dy, 44, 44), border=color, fallback=name)
    ui.text(ui.fit(name, "large", dw - 60), "large", color, (dx + 56, dy + 8), shadow=True)
    ui.link(pygame.Rect(dx, dy, dw, 44), item_url(selected))
    dy += 60
    details = market.details(selected)
    if not details:
        ui.text("Aucun prix connu pour cet objet dans les sources disponibles.", "small", "gray", (dx, dy))
    for source, info in details.items():
        ui.text(f"{source} : {_money(info.get('prix'))}", "medium", "gold", (dx, dy))
        dy += 26
        for key, value in list(info.items())[1:6]:
            label, shown = _field(key, value)
            ui.text(f"{label} : {shown}", "small", "light_gray", (dx + 16, dy))
            dy += 22
        dy += 8
    _history_chart(ui, (dx, dy + 6, dw, min(220, y + h - dy - 70)), market.history(selected))
    ui.detail_buttons(
        dx,
        y + h - 48,
        item_url(selected),
        f"Prix : {name}",
        "\n".join([f"Objet : {name} (n° {selected})"] + [f"{s} : {_money(i.get('prix'))}" for s, i in details.items()]),
    )


def _history_chart(ui, rect, points):
    """Courbe du prix relevé par Auctionator, jour par jour."""
    x, y, w, h = rect
    if h < 80:
        return
    pygame.draw.rect(ui.screen, (10, 10, 14), rect, border_radius=4)
    pygame.draw.rect(ui.screen, C["frame_lo"], rect, 1, border_radius=4)
    if len(points) < 2:
        ui.text(
            "Historique : scannez l'HdV avec Auctionator plusieurs jours de suite",
            "small",
            "gray",
            (x + w // 2, y + h // 2),
            anchor="center",
        )
        return
    points = points[-60:]
    days = [d for d, _p in points]
    prices = [p for _d, p in points]
    low, high = min(prices), max(prices)
    span_d, span_p = max(1, days[-1] - days[0]), max(1, high - low)
    coords = [
        (x + 10 + (d - days[0]) * (w - 20) / span_d, y + h - 24 - (p - low) * (h - 44) / span_p) for d, p in points
    ]
    pygame.draw.lines(ui.screen, C["gold"], False, coords, 2)
    ui.text(f"Historique Auctionator ({len(points)} relevés)", "tiny", "gray", (x + 8, y + 4))
    ui.text(f"max {_money(high)}", "tiny", "light_gray", (x + w - 8, y + 4), anchor="topright")
    ui.text(f"min {_money(low)}", "tiny", "light_gray", (x + w - 8, y + h - 18), anchor="topright")


# ---------------------------------------------------------------------------
#  Explorateur des données d'addons
# ---------------------------------------------------------------------------
def _addons_state(ui):
    state = ui.state.setdefault(
        "addons", {"at": 0.0, "addons": [], "files": [], "open": None, "rows": [], "error": "", "busy": False}
    )
    if time.time() - state["at"] > 30:
        state.update(
            at=time.time(), addons=installed_addons(WoWConfig.WOW_PATH), files=saved_variable_files(WoWConfig.WOW_PATH)
        )
    return state


def _open_file(ui, state, entry):
    state.update(open=entry["path"], rows=[], error="", busy=True)

    def work():
        try:
            data = load_saved_variables(entry["path"])
            rows = []
            for name, value in data.items():
                rows += tree_rows(value, prefix=name, limit=600 - len(rows))
            state.update(rows=rows, busy=False)
        except (ValueError, OSError) as e:
            state.update(error=str(e), busy=False)

    threading.Thread(target=work, daemon=True).start()


def _draw_addons(ui, rect):
    x, y, w, h = rect
    ui.frame(rect, "Données des addons")
    state = _addons_state(ui)
    col = (x + 16, y + 46, 330, h - 62)
    ui.text(
        f"{len(state['addons'])} addons installés · {len(state['files'])} fichiers de données",
        "small",
        "light_gray",
        (col[0], col[1]),
    )
    area = pygame.Rect(col[0], col[1] + 28, col[2], col[3] - 28)
    top = ui.scroll_begin("addon_files", area, len(state["files"]) * 46 + 10)
    for n, entry in enumerate(state["files"]):
        cell = pygame.Rect(area.x, top + n * 46, area.w - 12, 42)
        if cell.bottom < area.y or cell.y > area.bottom:
            continue
        active = entry["path"] == state["open"]
        if active or hover(cell):
            pygame.draw.rect(ui.screen, (44, 40, 30) if active else C["row_hover"], cell, border_radius=4)
        ui.text(
            ui.fit(entry["addon"], "small", cell.w - 90),
            "small",
            "gold" if active else "text",
            (cell.x + 6, cell.y + 4),
        )
        ui.text(f"{entry['size'] // 1024} Ko", "tiny", "gray", (cell.right - 6, cell.y + 6), anchor="topright")
        ui.text(ui.fit(entry["scope"], "tiny", cell.w - 12), "tiny", "gray", (cell.x + 6, cell.y + 24))
        ui.click(cell, lambda e=entry: _open_file(ui, state, e))
    ui.scroll_end()
    if not state["files"]:
        message(ui, (col[0], col[1] + 30, col[2], 120), ["Aucune donnée d'addon trouvée", "(dossier WTF/Account)."])

    tx, tw = x + 362, w - 378
    if state["busy"]:
        ui.text("Lecture…", "small", "gray", (tx, y + 46))
        return
    if state["error"]:
        ui.text(state["error"], "small", "orange", (tx, y + 46))
        return
    if not state["rows"]:
        lines = [
            "Choisissez un fichier à gauche pour voir ce que l'addon enregistre.",
            "Lecture seule : rien n'est jamais modifié.",
        ]
        names = [a["title"] for a in state["addons"]]
        if names:
            lines += ["", "Addons installés :"] + [
                ", ".join(names[i : i + 4]) for i in range(0, min(len(names), 24), 4)
            ]
        for i, line in enumerate(lines):
            ui.text(ui.fit(line, "small", tw), "small", "gray" if i < 2 else "light_gray", (tx, y + 46 + i * 22))
        return
    opened = next((f for f in state["files"] if f["path"] == state["open"]), None)
    summary = "\n".join(f"{'  ' * d}{k} = {v}" for d, k, v in state["rows"][:120])
    ui.pill(
        (x + w - 226, y + 40, 210, 30),
        "Expliquer (Hermes)",
        False,
        lambda: ui.ask_assistant(
            f"Données de l'addon {opened['addon'] if opened else ''}",
            "Aperçu des données sauvegardées par l'addon (World of Warcraft) :\n" + summary,
            suggestions=["À quoi servent ces données ?", "Qu'est-ce que je peux en tirer ?"],
        ),
    )
    area = pygame.Rect(tx, y + 80, tw, h - 92)
    top = ui.scroll_begin("addon_tree", area, len(state["rows"]) * 20 + 10)
    for n, (depth, key, value) in enumerate(state["rows"]):
        ry = top + n * 20
        if ry + 20 < area.y or ry > area.bottom:
            continue
        indent = tx + depth * 18
        ui.text(ui.fit(str(key), "small", 240), "small", "gold" if depth == 0 else "text", (indent, ry))
        ui.text(ui.fit(value, "small", max(40, tx + tw - indent - 262)), "small", "light_gray", (indent + 250, ry))
    ui.scroll_end()
