"""Artisan : livre de fabrication du compte, composants possédés, coût et marge, liste d'achats (Lua réel)."""
from __future__ import annotations

import re

from tests.gaming_hud.test_addon_modules import ART_DIR, ART_TOC, load_addon, lupa, toc_files  # noqa: F401

RECIPES = """
HermesAssistantCharDB = { owner = "Lyra-Mirage Raceway", recipes = { ["Alchimie"] = { updated = 1, list = {
  { id = 1, name = "Potion de soins", out = 929, outQty = 1, learned = true, cat = "Potions",
    mats = { { ids = { 2447 }, quantity = 2, name = "Pacifique" },
             { ids = { 3371 }, quantity = 1, name = "Fiole vide" } } },
  { id = 2, name = "Élixir inconnu", out = 5997, learned = false, mats = {} } } } } }
"""


def load():
    lua, g, ns = load_addon("classic", art=True)
    lua.execute(RECIPES)
    ns.A.ScanClassicRecipes(ns.A, False)          # le jeu ne lit rien ici : la lecture de Hermes déjà faite suffit
    ns.Vault.SaveBags(lua.eval("{ capacity = 16, items = { { id = 2447, count = 5, name = 'Pacifique' } } }"))
    store, _key = ns.Auction.Store()
    store.prices[2447], store.prices[3371], store.prices[929] = "20:100", "5:50", "100:30"
    return lua, g, ns, g.ArtisanNS


def say(g) -> str:
    return "\n".join(str(v) for v in g.LOGS.values())


def test_toc_depends_on_hermes_and_lists_its_files() -> None:
    text = ART_TOC.read_text(encoding="utf-8")
    assert "## Dependencies: HermesAssistant" in text and "## SavedVariables: ArtisanDB" in text
    interfaces = {int(v) for v in re.search(r"## Interface:\s*(.+)", text).group(1).split(",")}
    assert {11509, 20506, 50504, 120107, 16001} <= interfaces
    for name in toc_files(ART_TOC):
        assert (ART_DIR / name).is_file(), name
    assert (ART_DIR / "Media" / "icon.tga").is_file()


def test_book_keeps_learned_recipes_and_computes_cost_margin_and_missing() -> None:
    lua, g, ns, art = load()
    assert art.Book.Count() == (1, 1)                                 # la recette non apprise n'est pas gardée
    hit = art.Book.Find("potion")[1]
    a = art.Book.Analyze(hit.r, 1)
    mats = [(m.name, m.have, m.need, m.missing) for m in a.mats.values()]
    assert mats == [("Pacifique", 5, 2, 0), ("Fiole vide", 0, 1, 1)]
    assert (a.cost, a.sale, a.net, a.margin, a.craftable) == (45, 100, 95, 50, 0)
    g.SlashCmdList.ARTISAN("Potion de soins x3")                    # « /art <objet> » suffit
    text = say(g)
    assert "Potion de soins ×3" in text and "Fiole vide : 0 / 3" in text and "Marge" in text
    g.SlashCmdList.ARTISAN("achats Potion de soins x3")
    shopping = g.HermesAssistantDB.shopping
    assert shopping[3371].max == 5 and shopping[2447] is not None        # 6 Pacifique pour 5 possédés
    g.SlashCmdList.ARTISAN("rentable")
    assert "1. Potion de soins" in say(g)


def test_tooltips_tell_who_crafts_and_what_uses_an_item() -> None:
    lua, g, ns, art = load()
    made = art.Tooltip.Lines(929)
    assert made[1][1] == "Fabriqué par" and "Lyra" in made[1][2] and "marge" in made[1][2]
    used = art.Tooltip.Lines(2447)
    assert used[1][1] == "Composant de" and used[1][2] == "Potion de soins"
    g.SlashCmdList.ARTISAN("infobulle off")
    assert len(art.Tooltip.Lines(929)) == 0


def test_window_lists_profitable_recipes_and_common_words_work() -> None:
    lua, g, ns, art = load()
    g.SlashCmdList.ARTISAN("window")
    assert g.ArtisanFrame.shown and art.UI.Refresh() == 1
    assert "Potion de soins" in art.UI.Frame().lines[1].left.text
    art.UI.tab = "fabricable"
    assert art.UI.Refresh() == 0                                      # la fiole manque
    assert ns.Chat.Canonical("art", "icon") == "icone" and ns.Chat.Canonical("art", "help") == "aide"
    g.SlashCmdList.ARTISAN("artisans")
    assert "Alchimie (1)" in say(g)


def test_loads_on_every_version() -> None:
    for flavor in ("classic", "tbc", "mists", "retail"):
        lua, g, ns = load_addon(flavor, art=True)
        g.SlashCmdList.ARTISAN("")
        assert "Artisans connus" in say(g)


def test_english_client_sees_no_french_sentence() -> None:
    lua, g, ns = load_addon("classic", "GetLocale = function() return 'enUS' end", art=True)
    lua.execute(RECIPES.replace("Potion de soins", "Healing Potion").replace("Pacifique", "Peacebloom")
                 .replace("Fiole vide", "Empty Vial").replace("Alchimie", "Alchemy"))   # noms donnés par le jeu
    ns.A.ScanClassicRecipes(ns.A, False)
    store, _key = ns.Auction.Store()
    store.prices[2447], store.prices[929] = "20:100", "100:30"
    for cmd in ("", "aide tout", "Healing Potion", "rentable", "fabricable", "achats Healing Potion x2", "artisans",
                "infobulle off", "zzzz"):
        g.SlashCmdList.ARTISAN(cmd)
    g.SlashCmdList.ARTISAN("fenetre")
    frame = g.ArtisanFrame
    text = "\n".join([str(v) for v in g.LOGS.values()] + [str(frame.info.text)])
    names = "(recette|rentable|fabricable|achats|artisans|infobulle)"
    commands = rf"/art {names}|· {names}"
    leftovers = [line for line in text.splitlines()
                 if re.search(r"[éèêàùçô«»]|\b(recette|vous|pour|aucun|composants?|marge|objet)\b",
                              re.sub(commands, "", line), re.I)]   # les noms des commandes restent en français
    assert leftovers == []
