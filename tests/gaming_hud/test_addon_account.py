"""Données de compte de l'addon 2.0 (`HermesAssistantDB`) côté application : lecture du vrai fichier SavedVariables
(les deux variables dans le même fichier), carnet gardé HORS de l'instantané partagé, prix de nos scans dans
`Market`, et les quatre outils MCP de l'agent (carnet, prix, GPS, compteur)."""
from __future__ import annotations

import json
import time
from pathlib import Path

NOW = int(time.time())
DAY = NOW // 86400

SAVED = f"""
HermesAssistantCharDB = {{
["characterData"] = {{ ["name"] = "Lyra", ["realm"] = "Hyjal", ["level"] = 60, ["updated"] = {NOW}, }},
["inventory"] = {{ ["items"] = {{ {{ ["id"] = 2589, ["name"] = "Étoffe de lin", ["count"] = 20, }}, }}, }},
}}
HermesAssistantDB = {{
["version"] = 1,
["players"] = {{
  ["Brok-Hyjal"] = {{ ["name"] = "Brok", ["realm"] = "Hyjal", ["level"] = 58, ["class"] = "Guerrier",
    ["classFile"] = "WARRIOR", ["race"] = "Orc", ["faction"] = "Horde", ["guild"] = "Les Marteaux",
    ["noted"] = true, ["note"] = "A volé le coffre du boss", ["rating"] = -1, ["seen"] = 3,
    ["firstSeen"] = {NOW - 86400 * 9}, ["lastSeen"] = {NOW - 3600}, ["lastZone"] = "Goulet des Chanteguerres",
    ["lastCtx"] = "champ de bataille",
    ["history"] = {{ {{ ["t"] = {NOW - 86400 * 9}, ["zone"] = "Orgrimmar", ["ctx"] = "groupe",
                       ["by"] = "Lyra-Hyjal", }},
                    {{ ["t"] = {NOW - 3600}, ["zone"] = "Goulet des Chanteguerres", ["ctx"] = "champ de bataille",
                      ["by"] = "Zed-Hyjal", }}, }}, }},
  ["Passant-Ysondre"] = {{ ["name"] = "Passant", ["realm"] = "Ysondre", ["seen"] = 1, ["lastSeen"] = {NOW - 60},
    ["history"] = {{ }}, }},
}},
["auction"] = {{
  ["Hyjal"] = {{ ["scanned"] = {NOW - 1800}, ["count"] = 2,
    ["prices"] = {{ [2589] = "100:25", [19019] = "5000000:1", }},
    ["history"] = {{ [2589] = "{DAY - 1}:120,{DAY}:100", }},
    ["names"] = {{ [2589] = "Étoffe de lin", [19019] = "Lame-tonnerre", }}, }},
  ["Archimonde"] = {{ ["scanned"] = {NOW - 86400 * 30}, ["prices"] = {{ [2589] = "999:1", }}, }},
}},
["waypoints"] = {{ {{ ["map"] = 37, ["x"] = 45.3, ["y"] = 60.1, ["title"] = "Loups",
                     ["zone"] = "Forêt d'Elwynn", }}, }},
["meter"] = {{ ["fights"] = {{ {{ ["t"] = {NOW - 120}, ["duration"] = 20, ["zone"] = "Mortemines", ["mode"] = "cleu",
    ["damage"] = 1050, ["healing"] = 300, ["me"] = "Lyra",
    ["rows"] = {{ {{ ["name"] = "Lyra", ["class"] = "MAGE", ["damage"] = 1000, ["healing"] = 0, }},
                 {{ ["name"] = "Brok", ["damage"] = 50, ["healing"] = 300, }}, }}, }}, }}, }},
["settings"] = {{ ["minimap"] = {{ ["angle"] = 200, }}, }},
}}
"""


def wow_folder(tmp_path: Path) -> Path:
    saved = tmp_path / "_retail_" / "WTF" / "Account" / "COMPTE" / "SavedVariables"
    saved.mkdir(parents=True)
    (saved / "HermesAssistant.lua").write_text(SAVED, encoding="utf-8")
    return tmp_path / "_retail_"


def test_account_data_is_read_but_kept_out_of_the_shared_snapshot(tmp_path: Path) -> None:
    from game_connection import GameConnection
    conn = GameConnection(str(wow_folder(tmp_path)))
    assert conn.refresh() is True
    players = conn.account["players"]
    assert [p["key"] for p in players] == ["Brok-Hyjal", "Passant-Ysondre"]      # notés d'abord
    brok = players[0]
    assert brok["ratingText"] == "à éviter" and brok["seen"] == 3
    assert brok["history"][1]["contexte"] == "champ de bataille"
    assert conn.account["waypoints"][0] == {"map": 37, "x": 45.3, "y": 60.1, "title": "Loups", "zone": "Forêt d'Elwynn"}
    assert conn.account["meter"][0]["rows"][0]["dps"] == 50
    shared = json.dumps(conn.snapshot, ensure_ascii=False, default=str)
    assert "Brok" not in shared and "coffre" not in shared        # rien du carnet dans l'instantané partagé


def test_our_scans_are_a_market_source(tmp_path: Path) -> None:
    from addon_data import Market
    market = Market(str(wow_folder(tmp_path)), "Hyjal").reload()
    assert market.hermes[2589]["price"] == 100 and market.hermes_names[19019] == "Lame-tonnerre"
    assert market.estimate(2589) == (100, "Hermes")
    assert market.history(2589) == [(DAY - 1, 120), (DAY, 100)]
    assert market.sources()[0] == ("Hermes (scan en jeu)", 2, NOW - 1800)      # méthode principale
    other = Market(str(wow_folder(tmp_path / "b")), "Archimonde").reload()
    assert other.hermes[2589]["price"] == 999                          # le royaume du personnage d'abord


class Game:
    def __init__(self, tmp_path: Path) -> None:
        from addon_data import Market
        from game_connection import GameConnection
        wow = wow_folder(tmp_path)
        self.conn = GameConnection(str(wow))
        self.conn.refresh()
        self._market = Market(str(wow), "Hyjal").reload()

    def snapshot(self):
        return self.conn.snapshot

    def account(self):
        return self.conn.account

    def market(self):
        return self._market


def call(game, name, **args):
    import hermes_mcp
    reply = hermes_mcp.call_tool(game, name, args)
    assert reply["isError"] is False, reply
    return json.loads(reply["content"][0]["text"])


def test_agent_tools_read_the_notebook_prices_gps_and_meter(tmp_path: Path) -> None:
    game = Game(tmp_path)
    one = call(game, "wow_players", query="brok")
    card = one["joueurs"][0]
    assert card["joueur"] == "Brok-Hyjal" and card["appréciation"] == "à éviter" and "coffre" in card["note"]
    assert len(card["historique"]) == 2 and "Zed-Hyjal" in card["historique"][0]     # fiche exacte : tout l'historique
    assert call(game, "wow_players", noted_only=True)["notés"] == 1
    assert [p["joueur"] for p in call(game, "wow_players", query="coffre")["joueurs"]] == ["Brok-Hyjal"]
    prices = call(game, "wow_auction_prices", query="étoffe")["prix"][0]
    assert prices["objet"] == "Étoffe de lin" and prices["sources"]["Hermes"]["prix"] == "0 po 1 pa 0 pc"
    assert len(prices["7_derniers_jours"]) == 2
    assert call(game, "wow_auction_prices", query="19019")["prix"][0]["objet"] == "Lame-tonnerre"
    gps = call(game, "wow_waypoints")
    assert gps["points_en_cours"] == ["1. Loups — Forêt d'Elwynn 45.3 60.1"]
    assert "/ha way" in gps["pour_guider_le_joueur"]
    fight = call(game, "wow_damage_meter")["combats"][0]
    assert fight["zone"] == "Mortemines" and fight["classement"][0] == "1. Lyra : 1000 dégâts (50/s)"


def test_tools_explain_what_to_do_when_there_is_nothing_yet(tmp_path: Path) -> None:
    from addon_account import normalize_account

    class Empty:
        def snapshot(self):
            return {}

        def account(self):
            return normalize_account(None)

        def market(self):
            return None

    assert "Ajouter au carnet" in call(Empty(), "wow_players")["conseil"]
    assert "Scanner (Hermes)" in call(Empty(), "wow_auction_prices", query="x")["conseil"]
    assert call(Empty(), "wow_damage_meter")["combats"] == []


def test_malformed_account_data_is_ignored() -> None:
    from addon_account import normalize_account
    out = normalize_account({"players": {"x": "pas une table", 3: {"name": "Sans clé"}, "Ok-R": {"name": "Ok",
                                                                                                "rating": 7}},
                             "auction": {"R": {"prices": {"a": "1:1", 5: "pas un prix", 6: "10:2"}}},
                             "waypoints": [{"map": 1}, {"map": 2, "x": 1, "y": 2}], "meter": "rien"})
    assert [p["key"] for p in out["players"]] == ["Ok-R"] and out["players"][0]["rating"] == 0
    assert list(out["auction"]["R"]["prices"]) == [6] and len(out["waypoints"]) == 1 and out["meter"] == []


def test_raid_fights_and_spell_details_reach_the_agent() -> None:
    from modules.gaming_hud.app.addon_account import normalize_meter
    fight = {"t": 100, "duration": 10, "mode": "cleu", "boss": "Ragnaros", "raid": True, "damage": 1000, "healing": 0,
             "rows": {1: {"name": "Lyra", "class": "MAGE", "damage": 1000, "healing": 0}},
             "details": {"Lyra": {"casts": 4, "act": 9, "spells": {133: {"d": 880, "ca": 2, "cr": 1},
                                                                     6603: {"d": 120, "pa": 1, "dg": 2}}}}}
    out = normalize_meter({"fights": {1: fight}, "raid": {1: fight, 2: dict(fight, t=200)}})
    assert [f["t"] for f in out] == [100, 200]                     # le même combat n'est pas compté deux fois
    row = out[0]["rows"][0]
    assert out[0]["boss"] == "Ragnaros" and out[0]["raid"] is True and row["casts"] == 4 and row["active_seconds"] == 9
    assert row["spells"][0] == {"spell": 133, "damage": 880, "healing": 0, "casts": 2, "crits": 1, "missed": 0,
                                "parried": 0, "dodged": 0}
    assert row["spells"][1]["parried"] == 1 and row["spells"][1]["dodged"] == 2


def test_reads_the_save_of_the_game_version_played_last(tmp_path: Path) -> None:
    """Dossier choisi = _retail_, mais on joue à une autre version installée à côté (_forever_) :
    après /ha save, c'est sa sauvegarde, plus récente, qui doit être lue."""
    import os

    from game_connection import GameConnection
    retail = wow_folder(tmp_path)
    old = NOW - 600
    os.utime(retail / "WTF" / "Account" / "COMPTE" / "SavedVariables" / "HermesAssistant.lua", (old, old))
    forever = tmp_path / "_forever_" / "WTF" / "Account" / "COMPTE" / "SavedVariables"
    forever.mkdir(parents=True)
    (forever / "HermesAssistant.lua").write_text(SAVED.replace('"Lyra"', '"Nyx"'), encoding="utf-8")
    (tmp_path / "Data").mkdir()   # dossier du lanceur, pas une version du jeu

    conn = GameConnection(str(retail))
    assert conn.refresh(force=True)
    assert "_forever_" in conn.file_path
    assert conn.get_character_data().get("name") == "Nyx"
    assert "(_forever_)" in conn.status_lines()[0]

    # Une sauvegarde plus récente en Retail reprend la main
    os.utime(forever / "HermesAssistant.lua", (old - 60, old - 60))
    os.utime(retail / "WTF" / "Account" / "COMPTE" / "SavedVariables" / "HermesAssistant.lua", (NOW, NOW))
    assert conn.refresh()
    assert "_retail_" in conn.file_path

    # Un dossier choisi hors de l'arborescence _version_ ne regarde pas à côté
    assert GameConnection(str(tmp_path)).account_folders() == [str(tmp_path / "WTF" / "Account")]
