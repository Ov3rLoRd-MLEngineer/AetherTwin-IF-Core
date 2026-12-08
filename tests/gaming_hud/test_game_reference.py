"""Base de référence du jeu (noms français des tables), lexique français/anglais et listes d'actions SimulationCraft."""

from __future__ import annotations

import urllib.error
from pathlib import Path

import game_reference
import pytest
import simc_data

SPELLS = """// 3 spells, wow build level 12.1.7.71319
static spell_data_t __spell_data[3] = {
  { "Frozen Orb"                ,   84714, 2, 0.0 },
  { "Power Word: Shield"        ,      17, 2, 0.0 },
  { "Frozen Orb"                ,   84721, 2, 0.0 },
  { "Fireball"                  ,     133, 2, 0.0 },
"""
ITEMS = """static const dbc_item_data_t __item_data[2] = {
  { "Thunderfury, Blessed Blade of the Windseeker",  19019, 0x00000000 },
  { "Warleader's Belt",  14864, 0x00000000 },
"""
APL = """# Executed before combat begins.
actions.precombat=arcane_intellect
actions.precombat+=/frozen_orb

# Executed every time the actor is available.
actions=call_action_list,name=cds
actions+=/run_action_list,name=aoe,if=active_enemies>=3
actions+=/frozen_orb,if=buff.x.up&cooldown.y.ready
actions+=/power_word_shield

# Cooldowns.
actions.cds=potion,if=fight_remains<30
actions.aoe=frozen_orb
actions.unused=fireball
"""

FRENCH = {
    "SpellName": [{"ID": 84714, "Name_lang": "Orbe gelé"}, {"ID": 84721, "Name_lang": "Orbe gelé"},
                  {"ID": 17, "Name_lang": "Mot de pouvoir\xa0: Bouclier"}, {"ID": 9053, "Name_lang": "Boule de feu"},
                  {"ID": 133, "Name_lang": "Boule de feu"}, {"ID": 5, "Name_lang": ""}],
    "ItemSparse": [{"ID": 19019, "Display_lang": "Lame-tonnerre, épée bénie du Cherchevent"},
                   {"ID": 6948, "Display_lang": "Pierre de foyer"}],
    "Achievement": [{"ID": 6, "Title_lang": "Niveau 10"}],
    "CurrencyTypes": [{"ID": 42, "Name_lang": "Écusson de justice"}],
}


def _game(tmp_path: Path, version: str = "12.1.7.71319") -> Path:
    game = tmp_path / "World of Warcraft" / "_retail_"
    game.mkdir(parents=True)
    (game.parent / ".build.info").write_text(
        f"Branch!STRING:0|Active!DEC:1|Version!STRING:0|Product!STRING:0\neu|1|{version}|wow\n", encoding="utf-8"
    )
    return game


class _Table:
    def __init__(self, rows):
        self._rows = rows

    def rows(self):
        return iter(self._rows)


def _reference(tmp_path: Path, opened: list, english=None, version="12.1.7.71319"):
    class Assets:
        def table(self, name):
            opened.append(name)
            return _Table(FRENCH[name])

    def factory(root, folder):
        assert folder == "_retail_" and Path(root).name == "World of Warcraft"
        return Assets()

    def eng(kind):
        return simc_data.parse_names(SPELLS) if kind == "spell" else ("12.1.7.71319", simc_data.parse_names(ITEMS)[1])

    return game_reference.Reference(str(_game(tmp_path, version)), str(tmp_path / "cache"), factory,
                                    english or eng)


def test_parse_names_and_tokens() -> None:
    build, names = simc_data.parse_names(SPELLS)
    assert build == "12.1.7.71319" and names[17] == "Power Word: Shield" and len(names) == 4
    assert simc_data.tokenize("Power Word: Shield") == "power_word_shield"
    assert simc_data.tokenize("Warleader's Belt") == "warleaders_belt"
    assert simc_data.spell_tokens(names)["frozen_orb"] == [84714, 84721]
    assert simc_data.parse_names(ITEMS)[1][19019].startswith("Thunderfury")


def test_class_and_spec_in_french_or_english() -> None:
    assert simc_data.class_token("Chevalier de la mort") == "DEATHKNIGHT"
    assert simc_data.class_token("death knight") == "DEATHKNIGHT"
    assert simc_data.class_token("Démoniste") == "WARLOCK"
    assert simc_data.spec_token("Maîtrise des bêtes") == "beast_mastery"
    assert simc_data.spec_token("frost") == "frost"
    assert simc_data.apl_file("DEATHKNIGHT", "unholy") == "deathknight_unholy.simc"
    with pytest.raises(ValueError):
        simc_data.class_token("barde")


def test_parse_apl_in_priority_order() -> None:
    lists = simc_data.parse_apl(APL)
    assert [e["action"] for e in lists["precombat"]] == ["arcane_intellect", "frozen_orb"]
    main = lists["default"]
    assert main[0] == {"action": "call_action_list", "options": {"name": "cds"}, "condition": "",
                       "comment": "Executed every time the actor is available."}
    assert main[1]["condition"] == "active_enemies>=3" and main[2]["condition"] == "buff.x.up&cooldown.y.ready"
    assert lists["cds"][0]["comment"] == "Cooldowns."
    # avant le combat, la liste principale, puis les sous-listes dans l'ordre d'appel, les autres à la fin
    assert simc_data.ordered_lists(lists) == ["precombat", "default", "cds", "aoe", "unused"]


def test_annotate_links_actions_to_spells() -> None:
    lists = simc_data.parse_apl(APL)
    _build, english = simc_data.parse_names(SPELLS)
    french = {84721: "Orbe gelé", 17: "Mot de pouvoir : Bouclier"}
    simc_data.annotate(lists, english, french)
    orb = lists["default"][2]["spell"]
    assert orb == {"id": 84721, "en": "Frozen Orb", "fr": "Orbe gelé"}     # le premier numéro qui a un nom français
    assert lists["default"][3]["spell"]["fr"] == "Mot de pouvoir : Bouclier"
    assert lists["cds"][0]["meaning"] == "potion" and "spell" not in lists["cds"][0]
    assert "spell" not in lists["precombat"][0]                              # sort inconnu : rien d'inventé


def test_fetch_caches_a_week_and_survives_offline(tmp_path: Path) -> None:
    calls = []

    def download(url):
        calls.append(url)
        return APL

    text, meta = simc_data.fetch("ActionPriorityLists/default/mage_frost.simc", str(tmp_path), download, now=1000.0)
    assert text == APL and meta["license"] == "GPL-3.0" and calls[0].startswith("https://raw.githubusercontent.com/")
    simc_data.fetch("ActionPriorityLists/default/mage_frost.simc", str(tmp_path), download, now=2000.0)
    assert len(calls) == 1                                                   # en cache

    def offline(url):
        raise OSError("hors ligne")

    later = 1000.0 + simc_data.MAX_AGE + 1
    text, meta = simc_data.fetch("ActionPriorityLists/default/mage_frost.simc", str(tmp_path), offline, now=later)
    assert text == APL and meta["stale"] is True                             # ancienne copie, signalée
    with pytest.raises(OSError):
        simc_data.fetch("ActionPriorityLists/default/autre.simc", str(tmp_path), offline)


def test_rotation_without_list_says_so(tmp_path: Path) -> None:
    def missing(url):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    with pytest.raises(FileNotFoundError, match="soigneur"):
        simc_data.rotation("PRIEST", "discipline", str(tmp_path), missing)
    rot = simc_data.rotation("MAGE", "frost", str(tmp_path), lambda url: APL)
    assert rot["file"] == "mage_frost.simc" and list(rot["lists"])[:3] == ["precombat", "default", "cds"]


def test_reference_search_french_english_and_number(tmp_path: Path) -> None:
    opened = []
    ref = _reference(tmp_path, opened)
    res = ref.search("spell", "boule de feu")
    assert res["found"] == 2
    assert res["results"][0] == {"kind": "spell", "id": 133, "fr": "Boule de feu", "en": "Fireball"}  # connu de SimC
    assert "SpellName.Name_lang" in res["sources"]["fr"] and "12.1.7.71319" in res["sources"]["fr"]
    assert "SimulationCraft" in res["sources"]["en"] and "attention" not in res["sources"]
    assert ref.search("spell", "mot de pouvoir : bouclier")["results"][0]["id"] == 17      # espace insécable
    assert ref.search("spell", "fireball")["results"][0]["id"] == 133                     # en anglais aussi
    assert ref.search("item", "19019")["result"]["en"].startswith("Thunderfury")
    assert ref.search("currency", "ecusson")["results"][0]["id"] == 42                   # sans accent
    assert ref.get("achievement", 6)["result"]["fr"] == "Niveau 10"
    assert ref.get("spell", 5)["found"] is False                                         # nom vide ignoré
    with pytest.raises(ValueError):
        ref.search("quest", "x")
    with pytest.raises(ValueError):
        ref.search("spell", "  ")


def test_reference_names_are_cached_per_version(tmp_path: Path) -> None:
    opened = []
    _reference(tmp_path, opened).names("spell")
    again = game_reference.Reference(str(tmp_path / "World of Warcraft" / "_retail_"), str(tmp_path / "cache"),
                                     lambda root, folder: pytest.fail("tables relues"), lambda kind: ("", {}))
    assert again.names("spell")[133] == "Boule de feu" and opened == ["SpellName"]
    assert list((tmp_path / "cache").glob("_retail__12.1.7.71319_spell.json.gz"))


def test_translate_groups_pairs_and_warns_on_other_build(tmp_path: Path) -> None:
    ref = _reference(tmp_path, [], version="12.2.0.80000")
    out = ref.translate("Frozen Orb")
    rows = out["kinds"]["spell"]["results"]
    assert rows == [{"fr": "Orbe gelé", "en": "Frozen Orb", "ids": [84714, 84721], "count": 2}]
    assert "12.1.7.71319" in out["kinds"]["spell"]["sources"]["attention"]
    assert ref.translate("Lame-tonnerre")["kinds"]["item"]["results"][0]["en"].startswith("Thunderfury")
    none = ref.translate("Pierre de foyer")
    assert none["found"] == 0 and "SimulationCraft" in none["note"]


def test_reference_without_english_keeps_french(tmp_path: Path) -> None:
    def offline(kind):
        raise OSError("hors ligne")

    ref = _reference(tmp_path, [], english=offline)
    res = ref.search("spell", "orbe")
    assert res["results"][0]["fr"] == "Orbe gelé" and res["results"][0]["en"] == ""
    assert res["sources"]["en"].startswith("indisponible (OSError")
