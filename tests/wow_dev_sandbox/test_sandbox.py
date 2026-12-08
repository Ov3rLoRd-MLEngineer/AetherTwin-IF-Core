"""wow_dev_sandbox : exécution d'un addon dans l'API simulée (Lua 5.1), SavedVariables au format du jeu, combat
simulé lu par le bestiaire de WoW Assistant, outils des agents, serveur MCP, faux dossier du jeu, manifeste.

Sans fichiers du jeu : profil minimal écrit ici, addon de test écrit dans un dossier temporaire."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("lupa.lua51")

from core.module_api import load_manifest  # noqa: E402
from modules.wow_dev_sandbox import agent, mcp_server, profiles, world  # noqa: E402
from modules.wow_dev_sandbox.combat import Fight  # noqa: E402
from modules.wow_dev_sandbox.runtime import Runtime, parse_toc, plain, serialize_saved  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def _profile(version: str = "_retail_") -> dict:
    return {
        "id": "test-warrior",
        "version": version,
        "label": "Test · Guerrier",
        "projectId": 1,
        "expansion": 11,
        "build": "12.1.7",
        "buildNum": 1,
        "interface": 120107,
        "player": {
            "name": "Essai",
            "realm": "Bac-à-sable",
            "class": "WARRIOR",
            "className": "Guerrier",
            "classId": 1,
            "race": "Human",
            "raceName": "Humain",
            "raceId": 1,
            "level": 90,
            "faction": "Alliance",
            "guid": "Player-9999-0001",
            "health": 100,
            "healthMax": 100,
            "money": 12345,
            "isPlayer": True,
        },
        "zone": {"mapId": 84, "name": "Hurlevent", "subzone": "", "x": 0.5, "y": 0.5},
        "items": {},
        "equipment": {},
        "bags": {0: {"name": "Sac", "size": 16, "slots": {}}},
        "quests": [],
        "questsDone": {},
        "professions": [],
        "spells": [{"tab": "Guerrier", "id": 78, "name": "Frappe héroïque", "icon": 1}],
    }


ADDON = """local name, ns = ...
EssaiDB = EssaiDB or {}
local f = CreateFrame("Frame")
f:RegisterEvent("ADDON_LOADED")
f:RegisterEvent("PLAYER_LOGIN")
f:RegisterEvent("COMBAT_LOG_EVENT_UNFILTERED")
f:SetScript("OnEvent", function(_, event, arg)
    if event == "ADDON_LOADED" and arg == name then EssaiDB.loads = (EssaiDB.loads or 0) + 1 end
    if event == "PLAYER_LOGIN" then print("Essai prêt pour " .. UnitName("player") .. " " .. (bit.band(6, 3))) end
    if event == "COMBAT_LOG_EVENT_UNFILTERED" then
        local _, sub, _, _, _, _, _, _, dst = CombatLogGetCurrentEventInfo()
        if sub == "UNIT_DIED" then EssaiDB.kills = (EssaiDB.kills or 0) + 1 EssaiDB.last = dst end
    end
end)
SLASH_ESSAI1 = "/essai"
SlashCmdList.ESSAI = function(msg) print("commande reçue : " .. msg) end
"""


@pytest.fixture()
def addons(tmp_path: Path) -> Path:
    folder = tmp_path / "AddOns" / "Essai"
    folder.mkdir(parents=True)
    (folder / "Essai.toc").write_text(
        "## Interface: 120107\n## Title: Essai\n## SavedVariables: EssaiDB\nEssai.lua\n", encoding="utf-8"
    )
    (folder / "Essai.lua").write_text(ADDON, encoding="utf-8")
    return tmp_path / "AddOns"


def test_addon_runs_saves_and_reloads_its_saved_variables(tmp_path: Path, addons: Path) -> None:
    rt = Runtime(_profile(), [addons], tmp_path / "WTF")
    rt.start()
    rt.run_for(0.5)
    rt.command("/essai bonjour")
    texts = [plain(e["text"]) for e in rt.chat_log]
    assert "Essai prêt pour Essai 2" in texts and "commande reçue : bonjour" in texts and not rt.errors
    written = rt.save_variables()
    saved = Path(written[0]).read_text(encoding="utf-8")
    assert (
        written[0].endswith("Account\\SANDBOX\\SavedVariables\\Essai.lua".replace("\\", "/")) or "SANDBOX" in written[0]
    )
    assert "EssaiDB = {" in saved and '["loads"] = 1' in saved
    again = Runtime(_profile(), [addons], tmp_path / "WTF")
    again.start()
    assert again.lua.globals().EssaiDB.loads == 2  # relue au démarrage suivant, comme en jeu


def test_simulated_fight_feeds_addons_and_the_assistant_bestiary(tmp_path: Path, addons: Path) -> None:
    sys.path.insert(0, str(REPO / "modules" / "gaming_hud" / "app"))
    import bestiary

    rt = Runtime(_profile(), [addons], tmp_path / "WTF")
    rt.start()
    log = tmp_path / "Logs" / "WoWCombatLog.txt"
    result = Fight(rt, {"health": 5000}, log, force_log=True, seed=3).run()
    assert result["vaincu"] and rt.lua.globals().EssaiDB.kills == 1
    assert rt.lua.globals().EssaiDB.last == "Geôlier de l'Ethereum"

    class Store:
        def __init__(self):
            self.e = {}

        def entry(self, cid, name=""):
            return self.e.setdefault(cid, {"name": name})

    store = Store()
    reader = bestiary.CombatLogReader(store)
    for line in log.read_text(encoding="utf-8").splitlines():
        reader.feed(line)
    assert store.e[23008]["kills"] == 1 and store.e[23008]["level"] == 70


def test_combat_log_follows_the_game_switch(tmp_path: Path, addons: Path) -> None:
    rt = Runtime(_profile(), [addons], tmp_path / "WTF")
    rt.start()
    log = tmp_path / "combat.txt"
    assert Fight(rt, {"health": 100}, log, seed=1).run()["lignes_journal"] == 0 and not log.exists()
    rt.lua.globals().LoggingCombat(True)
    assert Fight(rt, {"health": 100}, log, seed=1).run()["lignes_journal"] > 0


def test_lua_51_limits_and_game_bit_library(tmp_path: Path, addons: Path) -> None:
    rt = Runtime(_profile("_classic_era_"), [addons], tmp_path / "WTF")
    rt.start()
    g = rt.lua.globals()
    assert rt.lua.eval("_VERSION") == "Lua 5.1"
    assert (g.bit.band(0xF0, 0x3C), g.bit.bor(1, 4), g.bit.lshift(1, 4), g.bit.rshift(256, 4)) == (0x30, 5, 16, 16)
    assert g.C_Engraving is None and g.GetQuestLogTitle is not None  # API « à l'ancienne » de Classic Era


def test_serialize_saved_is_valid_lua() -> None:
    text = serialize_saved({"DB": {"a": 1, 2: {1: 1, 2: 2}, "s": 'x"y\n', "t": True}, "Vide": None})
    assert text.startswith("\nDB = {") or "DB = {" in text
    from lupa.lua51 import LuaRuntime

    lua = LuaRuntime()
    lua.execute(text)
    db = lua.globals().DB
    assert db.a == 1 and db[2][2] == 2 and db.s == 'x"y\n' and db.t is True and lua.globals().Vide is None


def test_toc_and_quest_pack_parsing(tmp_path: Path, monkeypatch) -> None:
    toc = tmp_path / "A.toc"
    toc.write_text(
        "## Title: |cff00ff00A|r\n## SavedVariables: X, Y\n# commentaire\nA.lua\nsub\\B.lua\n", encoding="utf-8"
    )
    parsed = parse_toc(toc)
    assert parsed["files"] == ["A.lua", "sub/B.lua"] and plain(parsed["meta"]["Title"]) == "A"
    pack = tmp_path / "classic.lua"
    pack.write_text(
        'quests[2]={t="Claw",lvl=58,min=50,side=2}\nquests[5]={t="Gut \\"x\\"",lvl=60,side=1}\n'
        'quests[6]={t="Low",lvl=10,side=1}\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(profiles, "QUEST_PACKS", tmp_path)
    assert profiles._quests_from_pack("classic.lua", 60, 1) == [{"id": 5, "title": 'Gut "x"', "level": 60}]


def test_db2_row_ids_narrower_than_32_bits() -> None:
    sys.path.insert(0, str(REPO / "modules" / "gaming_hud" / "app"))
    from aetherwow3d.db2 import Table

    t = Table.__new__(Table)
    t.data = bytes([1, 5, 1, 1])  # id sur 8 bits suivi d'autres champs
    t.storage = [(0, 8, 0, 0, 0, 0, 0)]
    assert t._field(0, 0, None) == [1]


def test_world_copies_addons_without_touching_the_source(tmp_path: Path, addons: Path, monkeypatch) -> None:
    monkeypatch.setattr(world, "WORLD", tmp_path / "world" / "World of Warcraft")
    assert world.sync_addons("_retail_", addons) == ["Essai"]
    copy = world.addons_dir("_retail_") / "Essai" / "Essai.lua"
    copy.write_text("-- modifié", encoding="utf-8")
    world.sync_addons("_retail_", addons)
    assert (
        copy.read_text(encoding="utf-8") == ADDON
        and (addons / "Essai" / "Essai.lua").read_text(encoding="utf-8") == ADDON
    )
    env = world.assistant_env("_classic_")
    assert env["WOW_ASSISTANT_GAME_PATH"].endswith("_classic_") and env["WOW_ASSISTANT_SANDBOX"]


def test_agent_tools_never_raise_and_need_a_session() -> None:
    bench = agent.Bench()
    assert agent.call_tool(bench, "inconnu", {})["ok"] is False
    reply = agent.call_tool(bench, "wds_command", {"text": "/ha"})
    assert reply["ok"] is False and "wds_start" in reply["error"]
    assert {s["function"]["name"] for s in agent.TOOL_SPECS} == agent.TOOL_NAMES and len(agent.TOOL_NAMES) == 17


def test_mcp_server_lists_the_tools() -> None:
    bench = agent.Bench()
    init = mcp_server.handle(bench, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "aethertwin-wow-dev-sandbox"
    tools = mcp_server.handle(bench, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert len(tools) == 17 and all(t["inputSchema"]["type"] == "object" for t in tools)
    call = mcp_server.handle(
        bench, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "wds_report", "arguments": {}}}
    )
    assert call["result"]["isError"] is True


def test_manifest_and_tools_tab() -> None:
    manifest = load_manifest(REPO / "modules" / "wow_dev_sandbox")
    assert manifest.name == "wow_dev_sandbox"
    data = json.loads((REPO / "modules" / "wow_dev_sandbox" / "manifest.json").read_text(encoding="utf-8"))
    assert data["app"] == {"label": "WowDevSandbox", "module": "modules.wow_dev_sandbox.app"}
    page = (REPO / "core" / "web" / "dashboard.html").read_text(encoding="utf-8")
    assert 'data-sub="WowDevSandbox"' in page and 'id="wds-window"' in page


def test_audit_flags_profile_data_errors() -> None:
    from modules.wow_dev_sandbox import audit

    p = _profile()
    p["player"]["level"] = 80
    p["items"] = {
        10: {
            "name": "Plastron",
            "icon": 1,
            "ilvl": 200,
            "reqLevel": 90,
            "equipLoc": "INVTYPE_HEAD",
            "classId": 4,
            "subclassId": 4,
        },
        11: {
            "name": "Robe",
            "icon": 1,
            "ilvl": 200,
            "reqLevel": 95,
            "equipLoc": "INVTYPE_CHEST",
            "classId": 4,
            "subclassId": 1,
        },
    }
    p["equipment"] = {1: 10, 5: 11, 18: 10}
    p["quests"] = [{"id": 7, "title": "Q", "level": 90, "objectives": [{"text": "0/1", "done": True}]}]
    messages = [f["message"] for f in audit.check_profile_data(p)]
    assert any("niveau 80 au lieu de 90" in m for m in messages)
    assert any("emplacement 18 (distance) rempli" in m for m in messages)
    assert any("demande le niveau 95" in m for m in messages)
    assert any("tissu au lieu de plaques" in m for m in messages)
    assert any("emplacement 2 vide" in m for m in messages)
    assert any("marqué fait" in m for m in messages)


def test_audit_summary_groups_the_same_finding() -> None:
    from modules.wow_dev_sandbox import audit

    same = {"gravite": "erreur", "zone": "lua", "message": "boum"}
    res = audit.summarize(
        [
            {"profil": "a", "constats": [same]},
            {"profil": "b", "constats": [dict(same)]},
            {"profil": "c", "constats": [{"gravite": "avertissement", "zone": "x", "message": "y"}]},
        ]
    )
    assert res["erreurs"] == 1 and res["avertissements"] == 1 and res["constats"][0]["profils"] == ["a", "b"]


BROKEN = """local f = CreateFrame("Frame", "CasseFenetre", UIParent)
f:SetSize(200, 100)
f:SetPoint("CENTER")
local b = CreateFrame("Button", nil, f)
b:SetSize(80, 20)
b:SetPoint("TOPLEFT")
b:SetScript("OnClick", function() local t = nil; return t.boum end)
local fs = f:CreateFontString(nil, "OVERLAY")
fs:SetFont("Fonts\\FRIZQT__.TTF", 12)
fs:SetPoint("BOTTOMLEFT")
fs:SetWidth(20)
fs:SetWordWrap(false)
fs:SetText("Un texte bien trop long pour sa case")
"""


def test_audit_explorer_catches_a_broken_button_and_cut_text(tmp_path: Path) -> None:
    from modules.wow_dev_sandbox import audit

    folder = tmp_path / "AddOns" / "Casse"
    folder.mkdir(parents=True)
    (folder / "Casse.toc").write_text("## Interface: 120107\n## Title: Casse\nCasse.lua\n", encoding="utf-8")
    (folder / "Casse.lua").write_text(BROKEN, encoding="utf-8")
    rt = Runtime(_profile(), [tmp_path / "AddOns"], tmp_path / "WTF", size=(1280, 720))
    rt.start()

    class FakeSession:
        size = (1280, 720)

        def __init__(self):
            self.rt = rt

        def reload(self):
            pass

    findings: list[dict] = []
    session = FakeSession()
    assert audit._Explorer(session, findings, print).run(budget=10) >= 1
    audit._layout_checks(session, findings)
    assert any(
        f["zone"] == "lua" and "OnClick" in f["message"] and "nil value" in f.get("detail", "") for f in findings
    )
    assert any(f["zone"] == "mise en page" and "texte coupé" in f["message"] for f in findings)


def test_hermes_addon_does_not_carry_a_bank_to_the_next_character(tmp_path: Path) -> None:
    addons = REPO / "modules" / "gaming_hud" / "addon"
    first = _profile()
    rt = Runtime(first, [addons], tmp_path / "WTF", wanted=["HermesAssistant"])
    rt.start()
    rt.run_for(3)
    g = rt.lua.globals()
    assert g.HermesAssistantCharDB.owner == "Essai-Bac-à-sable"
    g.HermesAssistantCharDB.characterBank = rt.to_lua({"updated": 1, "money": 0, "tabs": {1: {"name": "Banque"}}})
    g.HermesAssistantCharDB.professions = rt.to_lua({1: {"name": "Minage", "level": 300, "max": 300}})
    rt.save_variables()

    second = _profile()
    second["player"].update(name="Autre", guid="Player-9999-0002")
    rt2 = Runtime(second, [addons], tmp_path / "WTF", wanted=["HermesAssistant"])
    rt2.start()
    rt2.run_for(3)
    db = rt2.lua.globals().HermesAssistantCharDB
    assert db.owner == "Autre-Bac-à-sable" and db.characterBank is None and db.professions is None
    assert db.characterData.name == "Autre" and not rt2.errors


def test_hermes_snapshot_refused_in_combat_is_retried_after(tmp_path: Path) -> None:
    """Combat dans les 2 s qui suivent la connexion : l'instantané refusé est repris à la sortie du combat."""
    addons = REPO / "modules" / "gaming_hud" / "addon"
    rt = Runtime(_profile(), [addons], tmp_path / "WTF", wanted=["HermesAssistant"])
    rt.start()
    rt.run_for(3)
    rt.save_variables()

    second = _profile()
    second["player"].update(name="Autre", guid="Player-9999-0002")
    rt2 = Runtime(second, [addons], tmp_path / "WTF", wanted=["HermesAssistant"])
    rt2.start()
    result = Fight(rt2, {"health": 20000}, tmp_path / "combat.txt", seed=3).run()
    assert result["secondes"] >= 2 and result["vaincu"]  # le combat couvre l'instantané de la connexion
    rt2.run_for(6)
    db = rt2.lua.globals().HermesAssistantCharDB
    assert db.owner == "Autre-Bac-à-sable" and db.characterData.name == "Autre" and not rt2.errors


@pytest.mark.parametrize("locale", ["frFR", "enUS"])
def test_addons_follow_the_client_locale(tmp_path: Path, locale: str) -> None:
    """Client anglais : textes des addons en anglais (phrase entière puis morceaux) ; client français : inchangés."""
    addons = REPO / "modules" / "gaming_hud" / "addon"
    prof = {**_profile(), "locale": locale}
    rt = Runtime(prof, [addons], tmp_path / "WTF", wanted=["HermesAssistant"])
    rt.start()
    rt.run_for(1)
    ns = rt.lua.globals().HermesAssistantNS
    english = locale == "enUS"
    assert ns.Translate("Hôtel des ventes") == ("Auction House" if english else "Hôtel des ventes")
    assert ns.Translate("Personnage : Essai — niveau 90") == (
        "Character: Essai — level 90" if english else "Personnage : Essai — niveau 90"
    )
    wrapped = rt.lua.eval('function(ns) return table.concat(ns.Chat.Wrap("Mode Raid arrêté", 90), "/") end')(ns)
    assert wrapped == ("Raid mode off" if english else "Mode Raid arrêté")
    assert ns.Translate(42) == 42 and not rt.errors
