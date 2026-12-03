"""Dictionnaire Æther : kana, pinyin, traits, construction de la base sur de petites sources, recherches, MCP."""
from __future__ import annotations

import bz2
import gzip
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from modules.dict_lab import agent, build, kana, strokes
from modules.dict_lab.dico import Dictionary, NoDatabase, guess_langs
from modules.dict_lab.mcp_server import SERVER
from modules.dict_lab.module import DictLabModule

JMDICT = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE JMdict [
<!ENTITY v1 "Ichidan verb">
<!ENTITY aux-v "auxiliary verb">
<!ENTITY n "noun (common) (futsuumeishi)">
]>
<JMdict>
<entry><k_ele><keb>食べる</keb><ke_pri>ichi1</ke_pri></k_ele><k_ele><keb>喰べる</keb></k_ele>
<r_ele><reb>たべる</reb><re_pri>ichi1</re_pri></r_ele>
<sense><pos>&v1;</pos><gloss>to eat</gloss></sense><sense><gloss xml:lang="fre">manger</gloss></sense></entry>
<entry><k_ele><keb>〼</keb></k_ele><r_ele><reb>ます</reb></r_ele>
<sense><pos>&aux-v;</pos><gloss>expresses politeness</gloss></sense></entry>
<entry><k_ele><keb>鱒</keb><ke_pri>news1</ke_pri></k_ele><r_ele><reb>ます</reb></r_ele>
<sense><pos>&n;</pos><gloss>trout</gloss></sense></entry>
<entry><r_ele><reb>コーヒー</reb><re_pri>gai1</re_pri></r_ele><sense><pos>&n;</pos><gloss>coffee</gloss></sense></entry>
</JMdict>
"""
KANJIDIC = """<?xml version="1.0" encoding="UTF-8"?>
<kanjidic2><character><literal>食</literal>
<reading_meaning><rmgroup><reading r_type="pinyin">shi2</reading><reading r_type="ja_on">ショク</reading>
<reading r_type="ja_kun">た.べる</reading><meaning>eat</meaning><meaning m_lang="fr">manger</meaning></rmgroup>
<nanori>け</nanori></reading_meaning><misc><grade>2</grade><stroke_count>9</stroke_count><freq>328</freq></misc>
</character></kanjidic2>
"""
KANJIVG = """<?xml version="1.0" encoding="UTF-8"?>
<kanjivg xmlns:kvg="http://kanjivg.tagaini.net">
<kanji id="kvg:kanji_04e00"><g><path d="M10,54 L99,54"/></g></kanji>
<kanji id="kvg:kanji_05341"><g><path d="M10,50 c 30,0 60,0 89,0"/><path d="M54,10 V 99"/></g></kanji>
<kanji id="kvg:kanji_05341-Kaisho"><g><path d="M1,1 L2,2"/></g></kanji>
<kanji id="kvg:kanji_053e3"><g><path d="M20,20 L20,80"/><path d="M20,20 L80,20 L80,80"/>
<path d="M20,80 L80,80"/></g></kanji>
</kanjivg>
"""


def _write_sources(root: Path) -> None:
    root.mkdir(parents=True)
    with gzip.open(root / "JMdict.gz", "wt", encoding="utf-8") as f:
        f.write(JMDICT)
    with gzip.open(root / "kanjidic2.xml.gz", "wt", encoding="utf-8") as f:
        f.write(KANJIDIC)
    with gzip.open(root / "kanjivg.xml.gz", "wt", encoding="utf-8") as f:
        f.write(KANJIVG)
    with zipfile.ZipFile(root / "kradzip.zip", "w") as z:
        z.writestr("radkfile", "# commentaire\n$ 口 3\n味\n$ 木 4\n味本\n".encode("euc_jp"))
        z.writestr("kradfile", "味 : 口 木\n".encode("euc_jp"))
    with gzip.open(root / "cedict.txt.gz", "wt", encoding="utf-8") as f:
        f.write("# CC-CEDICT\n中國 中国 [Zhong1 guo2] /China/Middle Kingdom/\n學習 学习 [xue2 xi2] /to learn/\n")
    rows = {
        "wikt_fr_ko.jsonl": [{"word": "하다", "pos": "verb", "senses": [{"glosses": ["Faire."]}],
                              "forms": [{"form": "hada", "tags": ["romanization"]}]},
                             {"word": "학교", "pos": "noun", "senses": [{"glosses": ["École."]}],
                              "forms": [{"form": "學校", "tags": ["hanja"]}]}],
        "wikt_fr_vi.jsonl": [{"word": "tôi", "senses": [{"glosses": ["Je, moi."]}]},
                             {"word": "đi học", "senses": [{"glosses": ["Aller à l'école."]}]},
                             {"word": "đi", "senses": [{"glosses": ["Aller."]}]}],
        "wikt_en_th.jsonl": [{"word": "ไทย", "senses": [{"glosses": ["Thai"]}]}],
    }
    for name, recs in rows.items():
        (root / name).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\nnot json\n",
                                 encoding="utf-8")
    (root / "jlpt_words.csv").write_text(
        "expression,reading,meaning,tags\n食べる,たべる,to eat,JLPT_5 JLPT\n食べる,たべる,to eat,JLPT_3 JLPT\n"
        "鱒,ます,trout,JLPT_1 JLPT\nコーヒー,コーヒー,coffee,JLPT_5 JLPT\nsans niveau,x,y,autre\n", encoding="utf-8")
    (root / "hsk_complete.json").write_text(json.dumps([
        {"s": "中国", "l": ["n1", "o1"], "f": [{"t": "中國"}]},
        {"s": "学习", "l": ["o1"], "f": [{"t": "學習"}]},
        {"s": "无", "l": []}], ensure_ascii=False), encoding="utf-8")
    (root / "kanjium_accents.txt").write_text("食べる\tたべる\t2\n鱒\tます\t0,1\n１０月\tじゅうがつ\t4\nmal\tformé\n",
                                              encoding="utf-8")
    for name, text in {"tatoeba_jpn.tsv.bz2": "1\tjpn\t食べる。\n3\tjpn\t訳なし。\n",
                       "tatoeba_jpn-fra.tsv.bz2": "1\t2\n", "tatoeba_fra.tsv.bz2": "2\tfra\tJe mange.\n"}.items():
        (root / name).write_bytes(bz2.compress(text.encode("utf-8")))


@pytest.fixture(scope="module")
def dico(tmp_path_factory) -> Dictionary:
    base = tmp_path_factory.mktemp("dict")
    _write_sources(base / "sources")
    report = build.build(base / "sources", base / "dico.sqlite", log=lambda _line: None)
    assert "wikt_fr_ja.jsonl" in report["manquantes"]  # absente : sautée et signalée
    assert report["entrees"]["ja:jmdict"] == 4 and report["entrees"]["zh:cedict"] == 2
    d = Dictionary(base / "dico.sqlite")
    yield d
    d.close()


# ---------------------------------------------------------------- kana, pinyin
@pytest.mark.parametrize("romaji, hira", [("taberu", "たべる"), ("kitte", "きって"), ("konnichiha", "こんにちは"),
                                          ("kin'en", "きんえん"), ("shinbun", "しんぶん"), ("gakkou", "がっこう")])
def test_romaji_to_hiragana(romaji, hira):
    assert kana.romaji_to_hiragana(romaji) == hira


def test_kana_roundtrip_and_pinyin():
    assert kana.hiragana_to_romaji("がっこう") == "gakkou"
    assert kana.hiragana_to_romaji("きんえん") == "kin'en"
    assert kana.hiragana_to_romaji("コーヒー") == "koohii"
    assert kana.to_katakana("たべる") == "タベル" and kana.to_hiragana("タベル") == "たべる"
    assert kana.pinyin_marks("zhong1 guo2") == "zhōng guó"
    assert kana.pinyin_marks("lu:4 nu:3 ma5") == "lǜ nǚ ma"
    assert kana.pinyin_plain("Zhōng guó") == "zhongguo"
    assert kana.is_romaji("taberu") and not kana.is_romaji("食べる")


def test_guess_langs():
    assert guess_langs("たべる") == ["ja"] and guess_langs("하다") == ["ko"] and guess_langs("ไทย") == ["th"]
    assert guess_langs("中国") == ["ja", "zh"] and guess_langs("trường") == ["vi"]
    assert guess_langs("máy") == [] and guess_langs("chat") == []  # á existe ailleurs : pas de langue imposée


# ---------------------------------------------------------------- traits
def test_svg_paths_and_features():
    pts = strokes.path_points("M10,50 c 30,0 60,0 89,0")
    assert pts[0] == (10.0, 50.0) and pts[-1] == pytest.approx((99.0, 50.0))
    assert strokes.path_points("M54,10 V 99")[-1] == (54.0, 99.0)
    feat = strokes.features([[(0, 0), (10, 0)], [(5, -5), (5, 5)]])
    assert feat.shape == (2, strokes.POINTS, 2) and feat.min() >= 0 and feat.max() <= 1


def test_handwriting_recognizes_drawn_strokes(dico):
    # 十 tracé à la main, plus petit et décalé : même ordre, même sens
    found = dico.handwriting([[[100, 160], [130, 161], [170, 159], [200, 160]], [[150, 110], [151, 160], [150, 210]]])
    assert found["candidats"][0]["kanji"] == "十"
    assert dico.handwriting([[[0, 0], [50, 1]]])["candidats"][0]["kanji"] == "一"
    with pytest.raises(ValueError):
        dico.handwriting([])
    assert len(dico.recognizer()) == 3  # la variante « Kaisho » est écartée
    assert isinstance(next(iter(dico.recognizer().groups.values()))[1], np.ndarray)


# ---------------------------------------------------------------- recherche
def test_lookup_japanese(dico):
    for query in ("食べる", "たべる", "taberu", "タベル", "喰べる"):
        r = dico.lookup(query)
        assert r["trouve"] and r["resultats"][0]["mot"] == "食べる", query
    e = dico.lookup("taberu")["resultats"][0]
    assert e["source"] == "JMdict (EDRDG)" and e["courant"] and e["formes"] == ["喰べる"]
    assert {s["langue"] for s in e["sens"]} == {"fr", "en"}
    assert dico.lookup("ko-hi-")["trouve"] is False or dico.lookup("koohii")["resultats"][0]["mot"] == "コーヒー"


def test_lookup_other_languages(dico):
    zh = dico.lookup("zhongguo", "zh")["resultats"][0]
    assert zh["mot"] == "中国" and zh["lecture"] == "Zhōng guó" and zh["traditionnel"] == "中國"
    assert dico.lookup("中國")["resultats"][0]["mot"] == "中国"
    ko = dico.lookup("하다")["resultats"][0]
    assert ko["sens"][0]["sens"] == "Faire." and ko["source"] == "Wiktionnaire (fr)"
    assert dico.lookup("학교")["resultats"][0]["hanja"] == ["學校"]
    assert dico.lookup("ไทย")["resultats"][0]["source"] == "Wiktionary (en)"
    assert dico.lookup("Tôi")["resultats"][0]["mot"] == "tôi"


def test_lookup_prefix_reverse_and_missing(dico):
    r = dico.lookup("食べ")
    assert r["recherche"] == "début du mot" and r["resultats"][0]["mot"] == "食べる"
    rev = dico.lookup("manger")
    assert rev["recherche"] == "sens" and rev["resultats"][0]["mot"] == "食べる"
    assert dico.lookup("trout", "ja")["resultats"][0]["mot"] == "鱒"
    miss = dico.lookup("xyzzyq")
    assert miss["trouve"] is False and "ne pas inventer" in miss["message"]
    with pytest.raises(ValueError):
        dico.lookup("  ")
    with pytest.raises(ValueError):
        dico.lookup("chat", "fr")


def test_kanji_radicals_examples(dico):
    k = dico.kanji("食")
    assert k["trouve"] and k["traits"] == 9 and k["on"] == ["ショク"] and k["kun"] == ["た.べる"]
    assert k["sens_fr"] == ["manger"] and k["pinyin"] == ["shi2"] and k["nanori"] == ["け"]
    assert dico.kanji("十")["trouve"] is False  # dans KanjiVG mais pas dans KANJIDIC2 : pas de fiche inventée
    assert dico.kanji("𠀋")["trouve"] is False
    assert [r["cle"] for r in dico.radicals()] == ["口", "木"]
    both = dico.by_radicals(["口", "木"])
    assert both["kanji"] == ["味"] and set(both["cles_possibles"]) == {"口", "木"}
    assert dico.by_radicals(["木"])["kanji"] == ["味", "本"]
    with pytest.raises(ValueError):
        dico.by_radicals([])
    ex = dico.examples("食べ")
    assert ex["trouve"] and ex["exemples"][0] == {"langue": "ja", "phrase": "食べる。", "fr": "Je mange.", "en": None,
                                                  "tatoeba": 1}
    assert dico.examples("訳なし")["trouve"] is False  # phrase sans traduction : non importée


def test_analyze_longest_match_and_grammar(dico):
    vi = dico.analyze("Tôi đi học.", "vi")
    assert [m["mot"] for m in vi["mots"]] == ["Tôi", "đi học", "."]
    assert vi["mots"][1]["entree"]["sens"] == ["Aller à l'école."] and vi["absents"] == []
    zh = dico.analyze("我学习")
    assert zh["langue"] == "zh"  # sinogrammes seuls : chinois
    assert "学习" in [m["mot"] for m in zh["mots"]]
    with pytest.raises(ValueError):
        dico.analyze("")


def test_analyze_japanese_with_sudachi(dico):
    pytest.importorskip("sudachipy")
    pytest.importorskip("sudachidict_core")
    r = dico.analyze("食べます")
    words = {m["mot"]: m for m in r["mots"]}
    assert words["食べ"]["forme_de_base"] == "食べる" and words["食べ"]["entree"]["mot"] == "食べる"
    assert words["ます"]["entree"]["mot"] == "〼"  # auxiliaire, pas la truite


def test_levels_and_accent(dico):
    e = dico.lookup("taberu")["resultats"][0]
    assert e["niveau"] == "JLPT N5" and "Waller" in e["niveau_source"]  # deux niveaux : le plus facile
    assert e["accent"] == [2] and e["accent_source"] == "Kanjium"
    trout = dico.lookup("trout", "ja")["resultats"][0]
    assert trout["niveau"] == "JLPT N1" and trout["accent"] == [0, 1]
    assert dico.lookup("koohii")["resultats"][0]["niveau"] == "JLPT N5"  # mot en kana, lecture seule
    zh = dico.lookup("中国")["resultats"][0]
    assert zh["niveau"] == "HSK 1" and "accent" not in zh
    assert dico.lookup("学习")["resultats"][0]["niveau"] == "HSK 1 (ancien)"
    assert dico.lookup("中國")["resultats"][0]["niveau"] == "HSK 1"


def test_ruby_and_furigana(dico):
    from modules.dict_lab.dico import ruby

    assert ruby("食べる", "たべる") == [{"texte": "食", "lecture": "た"}, {"texte": "べる"}]
    assert ruby("取り扱い", "とりあつかい") == [{"texte": "取", "lecture": "と"}, {"texte": "り"},
                                         {"texte": "扱", "lecture": "あつか"}, {"texte": "い"}]
    assert ruby("日々", "ひび") == [{"texte": "日々", "lecture": "ひび"}]
    assert ruby("コーヒー", "こーひー") == [{"texte": "コーヒー"}]
    assert ruby("鱒", "") == [{"texte": "鱒"}]
    r = dico.furigana("食べる\nコーヒー")
    assert r["morceaux"][0] == {"texte": "食", "lecture": "た"}
    assert "\n" in "".join(p["texte"] for p in r["morceaux"])
    with pytest.raises(ValueError):
        dico.furigana(" ")


def test_machine_translation_is_marked():
    from modules.dict_lab import machine

    seen = []

    def chat(messages, extra):
        seen.append(messages[0]["content"])
        return "INCONNU" if "xyz" in messages[0]["content"] else "<think>…</think>« nouilles »\nbanquet"

    r = machine.translate("xyz", "ja", chat)
    assert r["traduction"] == "" and r["automatique"] and "dictionnaire" in r["avertissement"]
    r = machine.translate("국수", None, chat, senses=["noodles", "wedding feast"])
    assert r["langue"] == "ko" and r["sens_fr"] == ["nouilles", "banquet"] and "noodles" in seen[-1]
    with pytest.raises(ValueError):
        machine.translate("", "ja", chat)
    with pytest.raises(ValueError):
        machine.translate("a", "fr", chat)


def test_missing_database(tmp_path):
    with pytest.raises(NoDatabase):
        Dictionary(tmp_path / "absente.sqlite")


# ---------------------------------------------------------------- outils, MCP, module
@pytest.fixture()
def tools(dico, monkeypatch):
    monkeypatch.setattr(agent, "_dico", dico)
    yield
    monkeypatch.setattr(agent, "_dico", None)


def test_agent_tools(tools):
    assert {s["function"]["name"] for s in agent.TOOL_SPECS} == {
        "dict_chercher", "dict_analyser", "dict_kanji", "dict_cles", "dict_exemples", "dict_furigana", "dict_etat"}
    r = agent.call_tool("dict_chercher", {"texte": "taberu"})
    assert r["ok"] and r["result"]["resultats"][0]["mot"] == "食べる"
    assert "chemins" not in agent.call_tool("dict_kanji", {"kanji": "食"})["result"]
    assert agent.call_tool("dict_cles", {"cles": ["口", "木"]})["result"]["kanji"] == ["味"]
    assert agent.call_tool("dict_etat", {})["result"]["kanji"] == 1
    assert agent.call_tool("dict_chercher", {"texte": ""})["ok"] is False
    assert agent.call_tool("dict_furigana", {"texte": "食べる"})["result"]["morceaux"][0]["lecture"] == "た"
    assert agent.call_tool("nope", {})["ok"] is False


def test_mcp_server_roundtrip(tools):
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
             {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
             {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
              "params": {"name": "dict_chercher", "arguments": {"texte": "zhongguo", "langue": "zh"}}}]
    out = io.StringIO()
    SERVER.serve(io.StringIO("\n".join(json.dumps(x) for x in lines) + "\n"), out)
    replies = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3]
    assert {t["name"] for t in replies[1]["result"]["tools"]} >= {"dict_chercher", "dict_analyser"}
    assert replies[2]["result"]["structuredContent"]["result"]["resultats"][0]["mot"] == "中国"


def test_module_commands(tools):
    m = DictLabModule.__new__(DictLabModule)
    m.installer = __import__("modules.dict_lab.module", fromlist=["Installer"]).Installer()
    assert m.run("lookup", {"text": "taberu"})["trouve"]
    assert m.run("kanji", {"char": "食"})["traits"] == 9
    assert m.run("by_radicals", {"keys": ["口"]})["kanji"] == ["味"]
    assert m.run("furigana", {"text": "食べる"})["morceaux"][0]["texte"] == "食"
    assert m.run("handwriting", {"strokes": [[[0, 0], [50, 0]]]})["candidats"][0]["kanji"] == "一"
    assert all(s["licence"] for s in m.run("sources", {}))
    with pytest.raises(ValueError):
        m.run("inconnue", {})


def test_page_wired():
    root = Path(__file__).resolve().parents[2]
    html = (root / "core/web/dashboard.html").read_text(encoding="utf-8")
    assert 'data-sub="Dictionnaire"' in html and 'id="dict-frame"' in html
    assert "dict_app.html" in (root / "core/web/labs_tool.js").read_text(encoding="utf-8")
    page = (root / "core/web/dict_app.html").read_text(encoding="utf-8")
    assert "style=" not in page and "<script>" not in page   # CSP : ni style ni script en ligne
    js = (root / "core/web/dict_app.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "localService" in js   # nœud par nœud ; voix locales seulement
    assert '"traduire"' in js and "avertissement" in js     # traduction automatique toujours marquée
    assert 'data-fn="furigana"' in page and 'data-fn="cards"' in page


# ---------------------------------------------------------------- bouton Son
def test_speech_pick_and_absent(monkeypatch):
    from modules.dict_lab import speech

    listing = "Microsoft Haruka|ja-JP|HKLM/Tokens/MSTTS_V110_jaJP_HarukaM\nbruit\nMicrosoft Julie|fr-FR|X\n"
    voices = speech.parse_onecore(listing) + [{"moteur": "piper", "nom": "zh_CN-huayan", "langue": "zh-CN",
                                               "id": "zh_CN-huayan"}]
    assert [v["nom"] for v in voices[:2]] == ["Haruka", "Julie"]
    table = speech.by_language(voices)
    assert table["ja"]["moteur"] == "windows" and table["zh"]["moteur"] == "piper" and table["ko"] is None
    absent = speech.speak("하다", "ko", voices=voices)
    assert absent["absent"] and "coréen" in absent["message"] and "Paramètres" in absent["message"]
    seen = {}

    def fake(text, voice_id, rate):
        seen.update(text=text, voice=voice_id, rate=rate)
        return b"RIFF" + b"\0" * 60

    monkeypatch.setattr(speech, "_synth_onecore", fake)
    out = speech.speak("  食べる \n", "ja", rate=9, voices=voices)
    assert out["voix"] == "Haruka" and out["moteur"] == "windows" and out["audio"]
    assert seen == {"text": "食べる", "voice": "HKLM/Tokens/MSTTS_V110_jaJP_HarukaM", "rate": 2.0}
    with pytest.raises(ValueError):
        speech.speak("x", "fr", voices=voices)     # jamais une voix d'une autre langue
    with pytest.raises(ValueError):
        speech.speak("   ", "ja", voices=voices)


def test_speech_page_uses_hub_first():
    js = (Path(__file__).resolve().parents[2] / "core/web/dict_app.js").read_text(encoding="utf-8")
    assert 'call("parler"' in js and "decodeAudioData" in js and "new Audio(" not in js  # CSP : pas de média data:
