"""Talents (06/12) : arbres lus dans le jeu pour toutes les classes, règles du simulateur, texte des sorts,
nouvel onglet Talents / Grimoire / Simulateur.

Les tests « vrai jeu » ne tournent que si AETHERWOW3D_WOW_ROOT désigne une installation (jamais en CI)."""
from __future__ import annotations

import os

import pytest
import talent_data as td

GAME = os.environ.get("AETHERWOW3D_WOW_ROOT", "")
CACHE = os.path.join(os.path.dirname(__file__), "..", "..", "modules", "gaming_hud", "app", "cache", "aetherwow3d")


# --------------------------------------------------------------------------------------------- règles (sans jeu)
def _tree(name="Arcanes"):
    """Arbre fictif : rangée 0 (2 talents à 5 rangs), rangée 1 (prérequis 3/3), rangée 2 (1 rang)."""
    def t(i, tier, col, mx, pre=0, pre_rank=0):
        return {"id": i, "tier": tier, "col": col, "ranks": list(range(mx)), "max": mx, "icon": 1, "name": f"T{i}",
                "approx": False, "prereq": pre, "prereq_rank": pre_rank}
    return {"id": 1, "name": name, "icon": 0, "background": [],
            "talents": [t(1, 0, 0, 5), t(2, 0, 1, 5), t(3, 1, 1, 3, pre=2, pre_rank=5), t(4, 2, 1, 1, pre=3,
                                                                                         pre_rank=3)]}


def test_points_follow_the_level() -> None:
    assert td.points_at(9, "_classic_era_") == 0
    assert td.points_at(10, "_classic_era_") == 1
    assert td.points_at(60, "_classic_era_") == 51 and td.points_at(70, "_anniversary_") == 61


def test_tiers_need_five_points_and_prerequisites_their_rank() -> None:
    tree = _tree()
    trees, ranks = [tree], {}
    t1, t2, t3, t4 = tree["talents"]
    assert not td.can_add(trees, tree, t3, ranks, 51)               # rangée 1 : 5 points au-dessus
    assert td.missing(tree, t3, ranks)[0] == "Nécessite 5 points en Arcanes"
    for _ in range(5):
        assert td.add_point(trees, tree, t1, ranks, 51)
    assert not td.add_point(trees, tree, t1, ranks, 51)             # rang maximal
    assert td.missing(tree, t3, ranks) == ["Nécessite 5 points en T2"]   # prérequis pas au rang voulu
    for _ in range(5):
        td.add_point(trees, tree, t2, ranks, 51)
    assert td.add_point(trees, tree, t3, ranks, 51)
    assert td.tree_points(tree, ranks) == 11


def test_removing_a_point_never_breaks_the_tree() -> None:
    tree = _tree()
    ranks = {1: 2, 2: 5, 3: 3, 4: 1}
    assert not td.can_remove(tree, tree["talents"][2], ranks)       # T4 dépend de T3 au rang 3
    assert not td.can_remove(tree, tree["talents"][0], ranks)       # T4 a besoin des 10 points au-dessus
    assert td.can_remove(tree, tree["talents"][0], {1: 3, 2: 5, 3: 3, 4: 1})
    assert td.remove_point(tree, tree["talents"][3], ranks) and 4 not in ranks
    assert td.remove_point(tree, tree["talents"][2], ranks) and ranks[3] == 2
    td.reset_tree(tree, ranks)
    assert ranks == {}


def test_total_is_capped_by_the_level() -> None:
    tree = _tree()
    trees, ranks = [tree], {}
    assert td.add_point(trees, tree, tree["talents"][0], ranks, 1)
    assert not td.add_point(trees, tree, tree["talents"][1], ranks, 1)


def test_character_export_maps_on_game_trees() -> None:
    trees = [_tree("A"), _tree("B")]
    nodes = [{"tab": 1, "x": 1, "y": 1, "rank": 4}, {"tab": 2, "x": 2, "y": 2, "rank": 9},
             {"tab": 2, "x": 4, "y": 7, "rank": 1}]                 # case absente : ignorée
    assert td.ranks_from_export(trees, nodes) == {1: 4, 3: 3}       # même id dans les 2 arbres fictifs
    assert td.mop_choices_from_export([{"x": 2, "y": 1, "rank": 1}, {"x": 3, "y": 6, "rank": 1},
                                       {"x": 1, "y": 2, "rank": 0}]) == {0: 1, 5: 2}


class _FakeTable:
    def __init__(self, rows):
        self._rows = rows

    def row(self, rid):
        return self._rows.get(rid)


class _FakeAssets:
    def __init__(self, desc, effects, misc=None, aura=None, durations=None):
        self.tables = {"Spell": _FakeTable({1: {"Description_lang": desc}}),
                       "SpellDuration": _FakeTable(durations or {})}
        self.groups = {"SpellEffect": {1: effects}, "SpellMisc": {1: misc or []}, "SpellAuraOptions": {1: aura or []}}

    def table(self, name):
        return self.tables[name]

    def rows_by(self, name, column):
        return self.groups[name]


def test_spell_text_replaces_game_variables() -> None:
    a = _FakeAssets("Rend $s1 $lpoint:points; de vie, $h% de chances, $n charges. Dure $d.$?s5[ Bonus.][ Sinon.]",
                    [{"EffectIndex": 0, "EffectBasePoints": 36, "EffectDieSides": 15}],
                    misc=[{"DurationIndex": 22}], aura=[{"ProcChance": 35, "ProcCharges": 1}],
                    durations={22: {"Duration": 45000}})
    assert td.spell_text(a, 1) == "Rend 37 à 51 points de vie, 35% de chances, 1 charges. Dure 45 s. Sinon."
    b = _FakeAssets("Inflige $o1 points en $d (toutes les $t1 s).",
                    [{"EffectIndex": 0, "EffectBasePoints": 10, "EffectAuraPeriod": 3000}],
                    misc=[{"DurationIndex": 1}], durations={1: {"Duration": 12000}})
    assert td.spell_text(b, 1) == "Inflige 40 points en 12 s (toutes les 3 s)."


# --------------------------------------------------------------------------------------------- onglet (sans jeu)
def test_talents_tab_views_draw_without_the_game(app) -> None:
    import tabs
    import tabs_talents

    assert tabs.DRAWERS[1] is tabs_talents.draw_talents_tab
    ctx = app.test_ctx
    ctx.data.spellbook = [{"name": "Général", "spells": [{"id": 6603, "name": "Attaque automatique", "icon": 0},
                                                         {"id": 133, "name": "Boule de feu", "rank": "Rang 1"}]},
                          {"name": "Feu", "spells": []}]
    for view in ("talents", "book", "sim"):
        app.state["talent_view"] = view
        app._buttons, app._tips = [], []
        app.screen.cut.clear()
        tabs_talents.draw_talents_tab(app, ctx, (20, 60, 1560, 760))
        assert app.screen.cut == [], view
    # sous-onglets : 3 pastilles cliquables qui changent la vue
    app.state["talent_view"] = "talents"
    app._buttons = []
    tabs_talents.draw_talents_tab(app, ctx, (20, 60, 1560, 760))
    labels = {"talents", "book", "sim"}
    for _rect, fn in list(app._buttons):
        before = app.state["talent_view"]
        fn()
        if app.state["talent_view"] != before:
            labels.discard(app.state["talent_view"])
    assert labels <= {"talents"}


def test_right_click_reaches_a_two_button_zone(app) -> None:
    import pygame

    hits = []
    app._buttons = []
    app.click2((10, 10, 40, 40), lambda: hits.append("gauche"), lambda: hits.append("droit"))
    app.handle_events([pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=(20, 20))])
    app._buttons[-1][1]()
    assert hits == ["droit", "gauche"]


# --------------------------------------------------------------------------------------------- vrai jeu (local)
needs_game = pytest.mark.skipif(not GAME, reason="jeu installé non désigné (AETHERWOW3D_WOW_ROOT)")


def _assets(folder):
    from aetherwow3d.assets import Assets
    from aetherwow3d.view import community_data_ready

    if not os.path.isdir(os.path.join(GAME, folder)):
        pytest.skip(f"{folder} non installé")
    if not community_data_ready(CACHE):
        pytest.skip("définitions et liste des fichiers pas encore téléchargées")
    return Assets(GAME, folder, CACHE)


@needs_game
@pytest.mark.parametrize("folder,limit", [("_classic_era_", 51), ("_anniversary_", 61), ("_forever_", 51)])
def test_real_trees_for_every_class(folder, limit) -> None:
    import tabs_talents

    assets = _assets(folder)
    fallback = _assets("_classic_era_") if folder == "_forever_" else None
    level = td.MAX_LEVEL[folder]
    assert td.points_at(level, folder) == limit
    for cls in tabs_talents.TREE_CLASSES:
        trees = td.classic_trees(assets, cls, fallback)
        assert len(trees) == 3, cls
        for tree in trees:
            assert tree["name"] and len(tree["background"]) == 4, (cls, tree["name"])
            assert len(tree["talents"]) >= 13, (cls, tree["name"])
            assert all(t["icon"] and t["name"] for t in tree["talents"]), (cls, tree["name"])
            ids = {t["id"] for t in tree["talents"]}
            assert all(not t["prereq"] or t["prereq"] in ids for t in tree["talents"]), (cls, tree["name"])
        # simulateur : le dernier talent de chaque arbre est accessible (rangées et prérequis cohérents), et le
        # total ne dépasse jamais les points du niveau
        for tree in trees:
            last = max(tree["talents"], key=lambda t: t["tier"])
            ranks = {}
            progress = True
            while progress:
                progress = any(t["tier"] < last["tier"] and td.add_point(trees, tree, t, ranks, 999)
                               for t in tree["talents"])
            assert td.missing(tree, last, ranks) == [], (cls, tree["name"], td.missing(tree, last, ranks))
            capped = {}
            while any(td.add_point(trees, tree, t, capped, limit) for t in tree["talents"]):
                pass
            assert td.spent(trees, capped) == min(limit, sum(t["max"] for t in tree["talents"])), (cls, tree["name"])
    for cls in ("DEATHKNIGHT", "MONK", "DEMONHUNTER", "EVOKER"):
        assert td.classic_trees(assets, cls) == []


@needs_game
def test_real_mop_rows_for_every_class() -> None:
    import tabs_talents

    assets = _assets("_classic_")
    for cls in tabs_talents.TIER_CLASSES:
        got = td.mop_talents(assets, cls)
        assert len(got["specs"]) == (4 if cls == "DRUID" else 3), (cls, [s["name"] for s in got["specs"]])
        assert all(s["icon"] and s["name"] for s in got["specs"])
        assert len(got["rows"]) == 6 and all(len(r) == 3 for r in got["rows"])
        assert all(t and t["icon"] and t["name"] and t["spell"] for r in got["rows"] for t in r), cls
    assert td.mop_talents(assets, "EVOKER") == {"specs": [], "rows": []}


@needs_game
def test_real_sparse_spell_table_gives_descriptions() -> None:
    era = _assets("_classic_era_")
    assert era.table("Spell").sparse
    assert td.spell_text(era, 5185) == "Rend 37 à 51 points de vie à une cible alliée."
    assert "35% de chances" in td.spell_text(era, 16689) and "Dure 45 s" in td.spell_text(era, 16689)
    mop = _assets("_classic_")
    text = td.spell_text(mop, 5185)
    assert text.startswith("Rend 37 à 51 points de vie") and "$" not in text


@needs_game
@pytest.mark.parametrize("folder", ["_classic_era_", "_anniversary_", "_forever_"])
def test_real_spellbook_tab_icons_belong_to_each_class(folder) -> None:
    """Grimoire (06/12) : chaque onglet a l'icône de sa classe (« Protection », « Sacré », « Restauration » existent
    pour deux classes), « Général » a le livre."""
    import tabs_talents

    assets = _assets(folder)
    seen = {}
    for cls in tabs_talents.TREE_CLASSES:
        icons = td.spellbook_icons(assets, cls)
        assert icons[td.book_key("Général")] == 133741
        mine = {k: v for k, v in icons.items() if v not in (133741, 136235)}     # hors Général et onglets annexes
        assert len(set(mine.values())) >= 3, (cls, icons)
        seen[cls] = icons
    assert seen["DRUID"][td.book_key("Restauration")] == 136041
    assert seen["SHAMAN"][td.book_key("Restauration")] == 136052
    assert seen["PALADIN"][td.book_key("Protection")] == 135893
    assert seen["WARRIOR"][td.book_key("Protection")] == 132341
    assert seen["DRUID"][td.book_key("Équilibre")] == 136096
    assert seen["MAGE"][td.book_key("Arcanes")] == 135932                       # « Arcane » dans la table


def test_spellbook_tab_icon_prefers_the_exported_one() -> None:
    import tabs_talents

    icons = {td.book_key("Équilibre"): 136096}
    assert tabs_talents._line_icon({"name": "Equilibre", "icon": 5, "spells": []}, icons) == ("icon", 5)
    assert tabs_talents._line_icon({"name": "Equilibre", "spells": []}, icons) == ("icon", 136096)
    assert tabs_talents._line_icon({"name": "Autre", "spells": [{"id": 9, "icon": 0}]}, icons) == ("spell", 9)


def test_mop_tier_click_checks_its_own_row_level(app) -> None:
    """Bug trouvé par ruff (B023, 14/12) : chaque clic recevait le niveau de la dernière rangée (90),
    donc un personnage sous le niveau 90 ne pouvait choisir aucun talent dans le simulateur."""
    import tabs_talents

    game = {"specs": [], "rows": [[{"name": f"T{t}{c}", "icon": 0, "spell": 0} for c in range(3)]
                                  for t in range(len(td.MOP_LEVELS))]}
    zones, picks = [], []
    app.click2 = lambda rect, left, right: zones.append((left, right))
    tabs_talents.draw_tiers(app, (20, 60, 1560, 760), game, {}, 30, interactive=True,
                            on_pick=lambda tier, col, need: picks.append((tier, col, need)))
    assert len(zones) == 3 * len(td.MOP_LEVELS)
    zones[0][0]()                      # rangée 0, colonne 0
    zones[-1][1]()                     # dernière rangée, clic droit
    assert picks == [(0, 0, td.MOP_LEVELS[0]), (len(td.MOP_LEVELS) - 1, None, td.MOP_LEVELS[-1])]
