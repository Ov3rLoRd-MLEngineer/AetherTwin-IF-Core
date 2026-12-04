"""Orihime côté WoW Assistant : lignes [Ori], règles de tri pour Hermes, timers appris, vos alertes, packs de voix."""
import io
import math
import os
import struct
import wave
from pathlib import Path

import lupa
import orihime
import orihime_voice
import pytest
from bestiary import parse_line

BOSS = "Creature-0-1-2-3-4-200001-0000AAA"
ADD = "Creature-0-1-2-3-4-200002-0000BBB"
ME = "Player-1-AAA"
NPC_F, ME_F = "0xa48", "0x511"


def chat(ts, text):
    return f"11/30 {ts}.123  {text}"


def cast(ts, event, src, spell_id, name, flags=NPC_F):
    return (f"11/30/2026 {ts}.000-5  {event},{src},\"Gardien\",{flags},0x0,0000000000000000,nil,0x80000000,0x80000000,"
            f"{spell_id},\"{name}\",1")


def item(event, **fields):
    return {"event": event, "fields": {k: str(v) for k, v in fields.items()}, "t": None, "raw": event}


# --------------------------------------------------------------------------- lecture du journal de discussion
def test_ori_lines_are_parsed_from_any_chat_channel() -> None:
    got = orihime.parse_ori(chat("21:14:03", "To Lyra: [Ori] interruption ; sort=Trait de l'ombre ; id=686 ; rate=1"))
    assert got["event"] == "interruption"
    assert got["fields"] == {"sort": "Trait de l'ombre", "id": "686", "rate": "1"}
    assert orihime.parse_ori(chat("21:14:03", "[Ori] fin_combat ; duree=40 ; resume=pv_bas:1,proc:2"))["fields"][
        "resume"] == "pv_bas:1,proc:2"
    assert orihime.parse_ori(chat("21:14:03", "Brok dit : salut")) is None


def test_watcher_starts_at_the_end_drops_whisper_echoes_and_collects_channel_tests(tmp_path: Path) -> None:
    log = tmp_path / "WoWChatLog.txt"
    log.write_text(chat("20:00:00", "[Ori] proc ; sort=Ancien") + "\n", encoding="utf-8")
    w = orihime.ChatLogWatcher(str(tmp_path))
    assert w.poll(now=100) == []                                                # l'ancien contenu est ignoré
    with open(log, "a", encoding="utf-8") as f:
        f.write(chat("20:00:01", "To Lyra: [Ori] allie_mort ; unite=party1 ; role=TANK ; urgent=1") + "\n")
        f.write(chat("20:00:01", "Lyra whispers: [Ori] allie_mort ; unite=party1 ; role=TANK ; urgent=1") + "\n")
        f.write(chat("20:00:02", "[Ori] test ; canal=print ; n=4321") + "\n")
        f.write(chat("20:00:02", "To Lyra: [Ori] test ; canal=chuchoter ; n=4321") + "\n")
        f.write(chat("20:00:03", "[Ori] proc ; sort=pas fini"))               # ligne pas encore terminée
    items = w.poll(now=101)
    assert [i["event"] for i in items] == ["allie_mort"]
    assert w.test_report() == ("4321", ["chuchoter", "print"])
    with open(log, "a", encoding="utf-8") as f:
        f.write("\n")
    assert [i["fields"]["sort"] for i in w.poll(now=102)] == ["pas fini"]


# --------------------------------------------------------------------------- règles de tri
def test_urgent_events_are_spoken_at_once_and_the_rest_waits_for_the_window(tmp_path: Path) -> None:
    f = orihime.HermesFilter(str(tmp_path / "c.json"))
    assert f.push(item("allie_mort", unite="party1", role="TANK", urgent=1), 0) == ["Attention, le tank est mort."]
    assert f.push(item("proc", sort="Feu"), 1) == []                         # déjà géré à l'écran
    assert f.push(item("interruption", sort="Trait"), 1) == []               # pas ratée : déjà géré
    assert f.push(item("interruption", sort="Trait", rate=1), 2) == []
    assert f.push(item("interruption", sort="Nova", rate=1), 5) == []
    assert f.due(10) == []                                                    # fenêtre de 20 s
    assert f.due(22) == ["2 interruptions ratées : Nova, Trait."]
    f.push(item("interruption", sort="Trait", rate=1), 30)
    assert f.due(51) == []                                                    # 30 s minimum par type
    f.push(item("pv_bas", pv=20), 60)
    f.push(item("interruption", sort="Trait", rate=1), 60)
    assert sorted(f.due(81)) == ["Interruption ratée : Trait.", "Tes points de vie sont descendus bas."]


def test_budget_caps_hermes_at_four_messages_a_minute(tmp_path: Path) -> None:
    f = orihime.HermesFilter(str(tmp_path / "c.json"))
    said = []
    for i in range(6):
        said += f.push(item("allie_mort", unite=f"party{i}", urgent=1), i)
    assert len(said) == 4
    assert f.push(item("allie_mort", unite="party1", urgent=1), 61) != []


def test_raid_mode_holds_everything_until_a_single_end_of_combat_summary(tmp_path: Path) -> None:
    path = tmp_path / "combats.json"
    f = orihime.HermesFilter(str(path))
    f.push(item("reglage", raid=1), 0)
    assert f.raid
    assert f.push(item("allie_mort", unite="party2", urgent=1, raid=1), 1) == []
    assert f.push(item("interruption", sort="Trait", rate=1, raid=1), 2) == []
    assert f.push(item("pv_bas", pv=20, raid=1), 3) == []
    assert f.due(60) == []
    said = f.push(item("fin_combat", duree=90, resume="allie_mort:1,interruption:3,pv_bas:1", raid=1), 90)
    assert said == ["Combat terminé : 1 interruption ratée, 1 allié mort, 1 passage sous le seuil de vie."]
    import json
    saved = json.loads(path.read_text(encoding="utf-8"))["combats"][-1]
    assert saved["duree"] == 90 and saved["interruptions_ratees"] == ["Trait"] and saved["raid"] is True
    f.push(item("reglage", raid=0), 100)
    assert not f.raid


def test_orihime_ties_the_watcher_the_filter_and_the_voice(tmp_path: Path) -> None:
    (tmp_path / "WoWChatLog.txt").write_text("", encoding="utf-8")
    spoken = []
    settings = {"orihime.hermes": True}

    class S:
        def get(self, k, d=None):
            return settings.get(k, d)
    ori = orihime.Orihime(S(), str(tmp_path), speak=spoken.append, rules=orihime.RulesStore(str(tmp_path / "r.json")),
                          timers=orihime.BossTimers(str(tmp_path / "t.json")), combats_path=str(tmp_path / "c.json"))
    ori.poll(now=0)
    with open(tmp_path / "WoWChatLog.txt", "a", encoding="utf-8") as fh:
        fh.write(chat("20:00:00", "To Lyra: [Ori] allie_mort ; unite=party3 ; role=HEALER ; urgent=1") + "\n")
    assert ori.poll(now=5) == ["Attention, le soigneur est mort."]
    assert spoken == ["Attention, le soigneur est mort."] and ori.said[-1][1] == spoken[0]
    settings["orihime.hermes"] = False                                        # Hermes coupé : rien n'est dit
    with open(tmp_path / "WoWChatLog.txt", "a", encoding="utf-8") as fh:
        fh.write(chat("20:00:09", "[Ori] allie_mort ; unite=party4 ; urgent=1") + "\n")
    ori.poll(now=10)
    assert len(spoken) == 1


# --------------------------------------------------------------------------- timers de boss appris
def fight(start_min, casts, end_s=60, encounter=3001):
    lines = [f"11/30/2026 20:{start_min:02d}:00.000-5  ENCOUNTER_START,{encounter},\"Gardien\",16,20,2522"]
    for t, event, src, sid, name in casts:
        m, s = divmod(t, 60)
        lines.append(cast(f"20:{start_min + m:02d}:{s:02d}", event, src, sid, name))
    m, s = divmod(end_s, 60)
    lines.append(f"11/30/2026 20:{start_min + m:02d}:{s:02d}.000-5  ENCOUNTER_END,{encounter},\"Gardien\",16,20,1,"
                 f"{end_s * 1000}")
    return lines


def feed(timers, lines):
    for raw in lines:
        event, fields = parse_line(raw)
        timers.feed(event, fields, raw)


def test_boss_timers_learn_first_cast_and_median_interval_from_the_combat_log(tmp_path: Path) -> None:
    t = orihime.BossTimers(str(tmp_path / "timers.json"))
    breath = [(10, "SPELL_CAST_START", BOSS, 4321, "Souffle"), (30, "SPELL_CAST_START", BOSS, 4321, "Souffle"),
              (50, "SPELL_CAST_START", BOSS, 4321, "Souffle"),
              (50, "SPELL_CAST_SUCCESS", BOSS, 4321, "Souffle"),                # le début d'incantation fait foi
              (12, "SPELL_CAST_SUCCESS", ADD, 777, "Morsure"), (12, "SPELL_CAST_SUCCESS", ADD, 777, "Morsure"),
              (20, "SPELL_CAST_SUCCESS", ME, 116, "Éclair de givre")]            # un joueur : ignoré
    feed(t, fight(0, breath))
    feed(t, fight(5, [(12, "SPELL_CAST_START", BOSS, 4321, "Souffle"),
                      (34, "SPELL_CAST_START", BOSS, 4321, "Souffle")]))
    feed(t, fight(10, [(10, "SPELL_CAST_START", BOSS, 4321, "Souffle")], end_s=20))      # 20 s : rien n'est appris
    got = t.timers()["3001"]
    assert got["name"] == "Gardien" and got["n"] == 2
    # « Morsure » n'est vue que dans 1 combat sur 2 : écartée
    assert got["spells"] == [{"id": 4321, "name": "Souffle", "first": 11.0, "every": 20.0}]
    again = orihime.BossTimers(str(tmp_path / "timers.json"))              # gardé sur disque
    assert again.timers() == t.timers()
    assert again.forget("3001") and again.timers() == {}


# --------------------------------------------------------------------------- vos alertes, Orihime_Regles
def test_rules_are_validated_and_hermes_proposals_wait_for_the_player(tmp_path: Path) -> None:
    store = orihime.RulesStore(str(tmp_path / "rules.json"))
    rule = store.add({"kind": "incantation", "label": "Trait de l'ombre", "spell": "686", "danger": True})
    assert rule == {"kind": "incantation", "id": "trait_de_l_ombre", "label": "Trait de l'ombre",
                    "texte": "Trait de l'ombre", "spell": 686, "danger": True}
    for bad in ({"kind": "boum"}, {"kind": "incantation"}, {"kind": "pv", "seuil": 150}, {"kind": "aura"},
                {"kind": "pv", "seuil": 30, "unit": "raid40"}):
        with pytest.raises(ValueError):
            store.add(bad)
    store.propose({"kind": "pv", "seuil": 25, "label": "Vie critique"}, "tu meurs souvent à 20 %")
    assert len(store.rules) == 1 and store.proposals[0]["why"] == "tu meurs souvent à 20 %"
    assert store.accept("vie_critique")["seuil"] == 25 and not store.proposals
    store.propose({"kind": "aura", "aura": "Peste", "label": "Peste"})
    assert store.refuse("peste") and len(orihime.RulesStore(str(tmp_path / "rules.json")).rules) == 2


def test_rules_addon_is_valid_lua_that_orihime_loads(tmp_path: Path) -> None:
    roots = []
    for flavor in ("_retail_", "_classic_era_"):
        d = tmp_path / "World of Warcraft" / flavor / "Interface" / "AddOns"
        d.mkdir(parents=True)
        roots.append(d)
    (tmp_path / "World of Warcraft" / "_ptr_").mkdir()                       # pas de dossier AddOns : ignoré
    found = orihime.addon_roots(str(tmp_path / "World of Warcraft" / "_retail_"))
    assert sorted(found) == sorted(str(r) for r in roots)
    rules = [orihime.validate_rule({"kind": "incantation", "label": 'Le "grand" | sort', "spell": "Trait"})]
    timers = {"3001": {"name": "Gardien", "n": 2, "spells": [{"id": 4321, "name": "Souffle", "first": 11.0,
                                                               "every": 20.0}]}}
    written = orihime.export_rules(rules, timers, found)
    assert len(written) == 2
    target = Path(written[0])
    assert "## Dependencies: Orihime" in (target / "Orihime_Regles.toc").read_text(encoding="utf-8")
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute("LOADED = nil OrihimeNS = { LoadRules = function(d) LOADED = d end }")
    lua.execute((target / "Regles.lua").read_text(encoding="utf-8"))
    loaded = lua.globals().LOADED
    assert loaded.rules[1].label == 'Le "grand" || sort' and loaded.rules[1].spell == "Trait"
    assert loaded.timers[3001].spells[1].every == 20.0 and loaded.timers[3001].name == "Gardien"


# --------------------------------------------------------------------------- packs de voix
def tone_wav(seconds=0.3, rate=22050):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 8))) for i in range(int(seconds * rate))))
    return buf.getvalue()


def test_recorded_lines_are_matched_to_events_by_what_was_said() -> None:
    assert orihime_voice.match_event("Interromps-le vite !") == "interruption"
    assert orihime_voice.match_event("Attention, ta vie est basse") == "pv_bas"
    assert orihime_voice.match_event("Il te reste peu de mana") == "ressource_basse"
    assert orihime_voice.match_event("Bien joué, c'est terminé") == "fin_combat"
    assert orihime_voice.match_event("une phrase sans rapport") is None
    assert orihime_voice.pack_name("Siwis féminine !") == "siwis_feminine"


def test_voice_pack_is_synthesized_installed_and_registered_in_lua(tmp_path: Path) -> None:
    pytest.importorskip("av")
    texts = []

    def synth(text):
        texts.append(text)
        return tone_wav()
    pack = orihime_voice.VoicePack(str(tmp_path / "work"), "siwis", "Siwis", orihime_voice.VOICE_CREDITS[
        orihime_voice.DEFAULT_VOICE])
    lines = {"interruption": ["Interromps !", "Coupe son sort !"], "pv_bas": ["Attention, ta vie est basse !"]}
    assert pack.synthesize(synth, lines) == 3
    assert pack.synthesize(synth, lines) == 0                                 # déjà là : rien de refait
    recorded = tmp_path / "ma_voix.wav"
    recorded.write_bytes(tone_wav(0.2, 16000))
    heard = []
    result = pack.import_files([str(recorded)], lambda wav: heard.append(wav[:4]) or {"text": "Tu as l'aggro !"})
    assert result == [("ma_voix.wav", "aggro")] and heard == [b"RIFF"]
    root = tmp_path / "AddOns"
    root.mkdir()
    done = pack.install([str(root)])
    target = Path(done[0])
    assert sorted(os.listdir(target / "sons")) == ["aggro_1.mp3", "interruption_1.mp3", "interruption_2.mp3",
                                                   "pv_bas_1.mp3"]
    assert (target / "sons" / "interruption_1.mp3").read_bytes()[:3] in (b"ID3", b"\xff\xfb", b"\xff\xf3")
    assert not (target / "pack.json").exists()
    toc = (target / "Orihime_Voix_siwis.toc").read_text(encoding="utf-8")
    assert "## Dependencies: Orihime" in toc and "CC-BY 4.0" in toc
    assert "## IconTexture: Interface\\AddOns\\Orihime\\Media\\icon_voix\n" in toc   # Inoue et sa note
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute("PACK = nil OrihimeNS = { RegisterVoice = function(n, p) PACK = { n, p } end }")
    lua.execute((target / "pack.lua").read_text(encoding="utf-8"))
    name, data = lua.globals().PACK[1], lua.globals().PACK[2]
    assert name == "siwis" and data.base == "Interface\\AddOns\\Orihime_Voix_siwis\\sons\\"
    assert data.events.interruption[2] == "interruption_2.mp3" and data.events.aggro[1] == "aggro_1.mp3"
    assert [p.name for p in orihime_voice.list_packs(str(tmp_path / "work"))] == ["siwis"]


# --------------------------------------------------------------------------- onglet
def test_new_tab_is_appended_to_a_saved_order() -> None:
    import ui as ui_mod

    class S:
        def __init__(self, order):
            self.order = order

        def get(self, key, default=None):
            return self.order
    count = len(ui_mod.TAB_NAMES)
    assert ui_mod.TAB_NAMES[-1] == "Orihime"
    old = list(reversed(range(count - 1)))
    assert ui_mod.UI.saved_tab_order(S(old), count) == old + [count - 1]
    assert ui_mod.UI.saved_tab_order(S([0, 0, 1]), count) == list(range(count))
    import tabs
    assert tabs.DRAWERS[-1].__name__ == "draw_orihime" and len(tabs.DRAWERS) == count


def test_orihime_tab_draws_every_panel_without_cut_text(app, tmp_path: Path, monkeypatch) -> None:
    import tabs_orihime
    monkeypatch.setattr(tabs_orihime, "PACKS_DIR", str(tmp_path / "packs"))
    (tmp_path / "logs").mkdir()
    ori = orihime.Orihime(app.settings, str(tmp_path / "logs"), rules=orihime.RulesStore(str(tmp_path / "r.json")),
                          timers=orihime.BossTimers(str(tmp_path / "t.json")), combats_path=str(tmp_path / "c.json"))
    ori.rules.add({"kind": "incantation", "label": "Trait de l'ombre", "spell": "Trait de l'ombre", "danger": True})
    ori.rules.propose({"kind": "pv", "seuil": 25, "label": "Vie critique"}, "morts fréquentes sous 25 %")
    feed(ori.timers, fight(0, [(10, "SPELL_CAST_START", BOSS, 4321, "Souffle"),
                               (30, "SPELL_CAST_START", BOSS, 4321, "Souffle")]))
    ori.said.append((0, "Attention, le tank est mort."))
    ori.filter.summaries.append({"duree": 90, "resume_addon": "allie_mort:1", "allies_morts": 1, "alertes": {}})
    app.orihime = ori
    for kind in ("incantation", "aura", "pv"):
        app.state["ori_kind"] = kind
        app.screen.cut.clear()
        tabs_orihime.draw_orihime(app, app.test_ctx, (20, 60, app.W - 40, app.H - 160))
        assert app.screen.cut == []
