"""Scantrad : préparer un raw, guillemets du lettrage, vérification des termes au dictionnaire."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from modules.scantrad import dico_check, raw_clean
from modules.scantrad.hub_stages import Glossary, Translator, translation_prompt, unwrap_quotes


# ---------------------------------------------------------------- guillemets
@pytest.mark.parametrize("read, kept", [
    ('"VENOM SPADA"!!', '"VENOM SPADA"!!'),   # guillemet ouvrant du lettrage : gardé (essai du 03/12)
    ('"ATHLETE"!!!', '"ATHLETE"!!!'),
    ('"hello"', "hello"),                      # le modèle a entouré sa réponse : retiré
    ("「こんにちは」", "こんにちは"),
    ("« bonjour »", "bonjour"),
    ('"A" et "B"', '"A" et "B"'),
    ("  texte  ", "texte"),
])
def test_unwrap_quotes(read, kept):
    assert unwrap_quotes(read) == kept


# ---------------------------------------------------------------- préparer un raw
def _photo_page(tilt: float = 2.0) -> np.ndarray:
    """Page synthétique : papier jauni et inégal, cases noires inclinées, bandeau sombre en bas."""
    h, w = 900, 640
    page = np.full((h, w), 255, np.uint8)
    for y0 in (60, 330, 600):
        cv2.rectangle(page, (40, y0), (600, y0 + 230), 0, 4)
    cv2.putText(page, "ABC", (200, 200), cv2.FONT_HERSHEY_SIMPLEX, 2, 0, 5)
    m = cv2.getRotationMatrix2D((w / 2, h / 2), tilt, 1.0)
    page = cv2.warpAffine(page, m, (w, h), borderValue=255)
    light = np.linspace(0.7, 1.0, w, dtype=np.float32)[None, :]  # éclairage inégal
    tinted = (page.astype(np.float32) * light * 0.9)
    color = np.dstack([tinted * 0.8, tinted * 0.95, tinted]).clip(0, 255).astype(np.uint8)  # papier jaune
    band = np.full((60, w, 3), 25, np.uint8)
    cv2.putText(band, "site.example", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (240, 240, 240), 2)
    return np.vstack([color, band])


def test_prepare_raw_steps():
    image = _photo_page(2.0)
    out, report = raw_clean.prepare(image, raw_clean.RawOptions(height=1200))
    steps = " | ".join(report["etapes"])
    assert "bandes retirées" in steps and "bas 60" in steps
    turned = float(steps.split("redressée de ")[1].split("°")[0])
    assert abs(abs(turned) - 2.0) < 0.2
    assert abs(raw_clean.skew_angle(cv2.cvtColor(out, cv2.COLOR_BGR2GRAY))) < 0.3  # la page est droite après
    assert out.shape[0] == 1200 and report["taille_apres"] == [out.shape[1], 1200]
    gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
    assert np.percentile(gray, 70) >= 240           # papier blanchi
    assert np.percentile(gray, 1) <= 40             # encre restée noire
    b, g, r = (out[..., i].astype(int).mean() for i in range(3))
    assert abs(b - r) < 2                            # gris : la teinte jaune a disparu


def test_prepare_raw_options():
    image = _photo_page(0.0)
    out, report = raw_clean.prepare(image, raw_clean.RawOptions(bands=False, deskew=False, paper=False,
                                                                levels=False, denoise=0, height=0, sharpen=0))
    assert report["etapes"] == [] and out.shape == image.shape
    o = raw_clean.RawOptions.from_dict({"gamma": "9", "denoise": "-3", "height": "50", "color": "true",
                                        "photocraft": "false", "inconnu": 1, "sharpen": ""})
    assert (o.gamma, o.denoise, o.height, o.color, o.photocraft, o.sharpen) == (3.0, 0, 400, True, False, 0.6)
    out, _ = raw_clean.prepare(_photo_page(0.0), raw_clean.RawOptions(color=True, height=0))
    assert out.ndim == 3


def test_photocraft_finish(tmp_path):
    cmd = raw_clean.photocraft_command("pc-cli", Path("a.png"), Path("b.png"))
    assert cmd[:3] == ["pc-cli", "run", "a.png"] and cmd[-2:] == ["--out", "b.png"]
    assert cmd.count("--cmd") == len(raw_clean.PHOTOCRAFT_STEPS) and "filter.noise.reduceNoise" in cmd
    assert "pas installé" in raw_clean.photocraft_finish(tmp_path / "a.png", tmp_path / "b.png", cli="")


# ---------------------------------------------------------------- vérification au dictionnaire
class FakeDictionary:
    def analyze(self, text, lang, limit_senses=3):
        words = {"海賊": {"mot": "海賊", "lecture": "かいぞく", "source": "JMdict (EDRDG)", "sens": ["pirate"]}}
        mots = []
        for token in ("ルフィ", "は", "海賊", "！"):
            if token not in text:
                continue
            if token in ("！",):
                mots.append({"mot": token})
            elif token == "は":
                mots.append({"mot": token, "entree": {"mot": "は", "lecture": "", "source": "x", "sens": ["topic"]}})
            else:
                mots.append({"mot": token, "entree": words.get(token)})
        return {"mots": mots}


def test_look_up_and_remarks():
    check = dico_check.look_up(["ルフィは海賊！", "は"], "ja", FakeDictionary())
    assert check.hints == {"海賊 (かいぞく)": "pirate"} and check.source == "JMdict (EDRDG)"
    assert check.absent == [["ルフィ"], []]
    notes = dico_check.remarks(check, ["ルフィは海賊！", "は"], ["Luffy, pirate !", "x"], {})
    assert notes == [["absent du dictionnaire : ルフィ"], []]
    # un nom du glossaire n'est pas signalé ; une entrée du glossaire non suivie l'est
    notes = dico_check.remarks(check, ["ルフィは海賊！"], ["Le pirate !"], {"ルフィ": "Luffy"})
    assert notes == [["glossaire non suivi : ルフィ = Luffy"]]
    assert dico_check.look_up(["hello"], "en").hints == {}
    assert dico_check.glossary_misses("Seraphim", "Séraphin", {"Seraphim": "Séraphin"}) == []


def test_translator_gets_hints_and_notes():
    prompts = []

    def chat(messages, extra):
        prompts.append(messages[0]["content"])
        return '{"1": "Luffy le pirate !"}'

    glossary = Glossary(Path("inutile.json"), characters={"ルフィ": "Luffy"})
    t = Translator(chat, glossary, lang="ja", lookup=lambda texts, lang: dico_check.look_up(texts, lang,
                                                                                           FakeDictionary()))
    assert t(["ルフィは海賊！"]) == ["Luffy le pirate !"]
    assert "Sens vérifiés au dictionnaire" in prompts[0] and "海賊 (かいぞく) = pirate" in prompts[0]
    assert t.notes == [[]] and t.hints == {"海賊 (かいぞく)": "pirate"}
    plain = Translator(chat, None, lang="en", dictionary=False)
    plain(["HELLO"])
    assert "Sens vérifiés" not in prompts[-1]
    assert "Sens vérifiés" not in translation_prompt(["a"], None)
