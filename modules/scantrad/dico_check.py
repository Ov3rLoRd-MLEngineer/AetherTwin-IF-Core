"""Vérification des termes au Dictionnaire Æther (module `dict_lab`) avant et après la traduction.

Avant : pour une page en japonais, chinois ou coréen, chaque bulle est découpée en mots (SudachiPy, jieba, Kiwi)
et les mots pleins trouvés au dictionnaire sont donnés au modèle comme « sens au dictionnaire » : il traduit avec
des sens vérifiés au lieu de deviner un mot rare ou ambigu.

Après : chaque bulle reçoit des remarques que la page affiche à côté de la traduction :
- les mots **absents** du dictionnaire (nom propre, faute d'OCR, argot) : à vérifier à la main ;
- une entrée du **glossaire** présente dans le texte d'origine mais pas dans la traduction.

Sans dictionnaire installé, ou pour l'anglais, seule la vérification du glossaire a lieu. Rien ne lève : un
problème de dictionnaire ne bloque jamais la traduction.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

DICT_LANGS = ("ja", "zh", "ko")
MAX_HINTS = 30
CONTENT = re.compile(r"[㐀-鿿豈-﫿가-힯ァ-ヿ]")  # sinogrammes, hangeul, katakana : mots pleins


@dataclass
class Check:
    hints: dict[str, str] = field(default_factory=dict)       # « 食べる (たべる) » → « manger ; … »
    absent: list[list[str]] = field(default_factory=list)      # par bulle
    source: str = ""                                            # dictionnaires utilisés


def _dictionary() -> Any | None:
    try:
        from modules.dict_lab import agent
        from modules.dict_lab.build import DB_PATH
    except ImportError:
        return None
    if not DB_PATH.is_file():
        return None
    try:
        return agent.dictionary()
    except Exception:  # noqa: BLE001 — dictionnaire illisible : la traduction continue sans
        return None


def look_up(texts: list[str], lang: str, dictionary: Any | None = None) -> Check:
    """Sens au dictionnaire des mots pleins de la page, et mots absents de chaque bulle."""
    check = Check(absent=[[] for _ in texts])
    if lang not in DICT_LANGS:
        return check
    d = dictionary if dictionary is not None else _dictionary()
    if d is None:
        return check
    sources: set[str] = set()
    for i, text in enumerate(texts):
        try:
            result = d.analyze(text, lang, limit_senses=2)
        except Exception:  # noqa: BLE001, S112 — une bulle illisible n'empêche pas les autres
            continue
        for mot in result.get("mots", []):
            if "entree" not in mot:  # particule, terminaison, ponctuation
                continue
            word = mot.get("forme_de_base") or mot["mot"]
            entry = mot["entree"]
            if entry is None:
                if CONTENT.search(mot["mot"]) and mot["mot"] not in check.absent[i]:
                    check.absent[i].append(mot["mot"])
                continue
            if not CONTENT.search(word) or len(check.hints) >= MAX_HINTS:
                continue
            reading = entry.get("lecture") or ""
            key = f"{word} ({reading})" if reading and reading != word else word
            if key not in check.hints and entry.get("sens"):
                check.hints[key] = " ; ".join(entry["sens"][:2])
                sources.add(entry.get("source", ""))
    check.source = ", ".join(sorted(s for s in sources if s))
    return check


def glossary_misses(source: str, translation: str, entries: dict[str, str]) -> list[str]:
    """Entrées du glossaire présentes dans le texte d'origine mais absentes de la traduction."""
    out = []
    low = translation.casefold()
    for original, target in entries.items():
        if original and target and original.casefold() in source.casefold() and target.casefold() not in low:
            out.append(f"{original} = {target}")
    return out


def remarks(check: Check, sources: list[str], translations: list[str], glossary: dict[str, str]) -> list[list[str]]:
    """Remarques par bulle, dans l'ordre : mots absents du dictionnaire, glossaire non suivi."""
    out = []
    for i, (src, tr) in enumerate(zip(sources, translations, strict=True)):
        notes = []
        absent = [w for w in (check.absent[i] if i < len(check.absent) else [])
                  if not any(w in key or key in w for key in glossary)]  # un nom du glossaire est connu
        if absent:
            notes.append("absent du dictionnaire : " + "、".join(absent))
        misses = glossary_misses(src, tr, glossary)
        if misses:
            notes.append("glossaire non suivi : " + " ; ".join(misses))
        out.append(notes)
    return out
