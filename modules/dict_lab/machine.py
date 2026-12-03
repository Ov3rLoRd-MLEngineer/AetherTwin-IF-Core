"""Traduction automatique d'appoint, par le modèle local du Hub, **séparée** des réponses du dictionnaire.

Deux cas, demandés depuis la page (jamais par les outils des agents, pour qu'un modèle ne prenne pas une traduction
devinée pour un sens de dictionnaire) :

- un mot absent des dictionnaires : le modèle propose une traduction ;
- une entrée dont les sens n'existent qu'en anglais : le modèle les met en français.

Chaque réponse porte `automatique: True` et un avertissement que la page affiche à côté du texte.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from modules.dict_lab.dico import LANGS, guess_langs

Chat = Callable[[list[dict[str, Any]], dict[str, Any]], str]
WARNING = ("Traduction automatique par le modèle local : elle ne vient d'aucun dictionnaire et peut être fausse. "
           "À vérifier.")
MAX_TEXT = 300


def _lines(answer: str) -> list[str]:
    """Lignes de la réponse, sans réflexion, puces ni guillemets autour."""
    answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.S)
    return [ln for ln in (raw.strip().strip("-•*\t«»\"' ").strip() for raw in answer.splitlines()) if ln]


def translate(text: str, lang: str | None, chat: Chat, senses: list[str] | None = None,
              model: str = "") -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise ValueError("texte vide")
    if len(text) > MAX_TEXT:
        raise ValueError(f"texte trop long ({MAX_TEXT} caractères au plus)")
    if lang and lang not in LANGS:
        raise ValueError(f"langue inconnue : {lang!r}")
    if not lang:
        guessed = guess_langs(text)
        lang = guessed[0] if guessed else ""
    name = LANGS.get(lang or "", "d'une langue asiatique")
    extra: dict[str, Any] = {"think": False, "temperature": 0.2}
    if model:
        extra["model"] = model
    senses = [s for s in (senses or []) if isinstance(s, str) and s.strip()][:12]
    if senses:
        prompt = (f"Voici les sens anglais du mot {name} « {text} », un par ligne. Traduis chaque ligne en "
                  "français, dans le même ordre, une par ligne, sans numéro ni commentaire.\n" + "\n".join(senses))
        lines = _lines(chat([{"role": "user", "content": prompt}], extra))
        out: dict[str, Any] = {"texte": text, "langue": lang, "sens_fr": lines[:len(senses)]}
    else:
        prompt = (f"Mot ou expression en {name} : « {text} ». Donne sa traduction en français, en quelques mots "
                  "(plusieurs sens séparés par « ; » s'il y en a). Si tu ne le connais pas, réponds exactement : "
                  "INCONNU. Aucune explication.")
        answer = _lines(chat([{"role": "user", "content": prompt}], extra))
        first = answer[0] if answer else ""
        out = {"texte": text, "langue": lang, "traduction": "" if "INCONNU" in first.upper() else first}
    out.update({"automatique": True, "avertissement": WARNING})
    return out
