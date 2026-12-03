"""Le dictionnaire comme outil des agents locaux (bus du Hub et serveur MCP `aethertwin_dico`).

Même idée que la calculatrice : le modèle cherche au lieu de deviner. Chaque réponse cite sa source (JMdict,
CC-CEDICT, Wiktionnaire, KANJIDIC2, Tatoeba) ; un mot absent est dit absent (`trouve: False`), et l'agent ne doit
alors pas inventer de sens. Les outils ne lèvent jamais : erreur → {"ok": False, "error": …}.
"""
from __future__ import annotations

import threading
from typing import Any

from modules.dict_lab.dico import LANGS, Dictionary, NoDatabase

LANG = {"type": "string", "enum": list(LANGS),
        "description": "Langue : " + ", ".join(f"{k} = {v}" for k, v in LANGS.items())
                       + ". Facultatif : devinée d'après l'écriture."}

_dico: Dictionary | None = None
_dico_lock = threading.Lock()


def dictionary() -> Dictionary:
    global _dico
    with _dico_lock:
        if _dico is None:
            _dico = Dictionary()
        return _dico


def release() -> None:
    """Ferme la base (avant une reconstruction)."""
    global _dico
    with _dico_lock:
        if _dico is not None:
            _dico.close()
        _dico = None


def _spec(name: str, description: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": props, "required": required}}}


TOOL_SPECS: list[dict[str, Any]] = [
    _spec("dict_chercher", "Cherche un mot japonais, chinois, coréen, vietnamien ou thaï dans les dictionnaires "
          "locaux : écriture, lecture en kana, romaji (« taberu »), pinyin sans tons (« zhongguo »). Un mot "
          "français ou anglais fait une recherche inverse dans les sens. Si `trouve` est faux, ne pas inventer "
          "de sens : le dire.",
          {"texte": {"type": "string"}, "langue": LANG,
           "limite": {"type": "integer", "description": "12 par défaut, 30 au plus."}}, ["texte"]),
    _spec("dict_analyser", "Découpe une phrase en mots (SudachiPy, jieba, Kiwi, PyThaiNLP ; vietnamien par "
          "plus long mot connu), donne la forme de base et le sens de chaque mot d'après le dictionnaire. "
          "`absents` liste les mots non trouvés : ne pas leur inventer de sens.",
          {"phrase": {"type": "string"}, "langue": LANG}, ["phrase"]),
    _spec("dict_kanji", "Fiche d'un kanji (KANJIDIC2) : lectures on/kun, sens, nombre de traits, niveau, clés "
          "(RADKFILE), pinyin, lectures coréenne et vietnamienne.",
          {"kanji": {"type": "string", "description": "Un seul caractère."}}, ["kanji"]),
    _spec("dict_cles", "Kanji qui contiennent toutes les clés données (recherche par clés, RADKFILE), du moins "
          "au plus de traits.",
          {"cles": {"type": "array", "items": {"type": "string"}, "description": "Ex. [\"口\", \"木\"]."}},
          ["cles"]),
    _spec("dict_exemples", "Phrases d'exemple réelles (Tatoeba) contenant un mot, avec leur traduction "
          "française ou anglaise.",
          {"texte": {"type": "string"}, "langue": LANG,
           "limite": {"type": "integer", "description": "8 par défaut, 30 au plus."}}, ["texte"]),
    _spec("dict_furigana", "Lectures en hiragana au-dessus des kanji d'un texte japonais (SudachiPy, sinon "
          "dictionnaire) : morceaux {texte, lecture}. `sans_lecture` liste les kanji dont la lecture est inconnue.",
          {"texte": {"type": "string"}}, ["texte"]),
    _spec("dict_etat", "État des dictionnaires installés : nombre d'entrées par langue, kanji, exemples, date.",
          {}, []),
]


def _limit(value: Any, default: int, top: int) -> int:
    try:
        return max(1, min(top, int(value)))
    except (TypeError, ValueError):
        return default


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    args = args or {}
    try:
        d = dictionary()
        if name == "dict_chercher":
            result: Any = d.lookup(str(args.get("texte", "")), args.get("langue") or None,
                                   _limit(args.get("limite"), 12, 30))
        elif name == "dict_analyser":
            result = d.analyze(str(args.get("phrase", "")), args.get("langue") or None)
        elif name == "dict_kanji":
            result = d.kanji(str(args.get("kanji", "")))
            result.pop("chemins", None)  # tracés SVG : utiles à la page, pas au modèle
        elif name == "dict_cles":
            cles = args.get("cles")
            result = d.by_radicals(list(cles) if isinstance(cles, list) else list(str(cles or "")), limit=60)
        elif name == "dict_exemples":
            result = d.examples(str(args.get("texte", "")), args.get("langue") or None,
                                _limit(args.get("limite"), 8, 30))
        elif name == "dict_furigana":
            result = d.furigana(str(args.get("texte", "")))
        elif name == "dict_etat":
            result = d.status()
        else:
            return {"ok": False, "error": f"outil inconnu : {name}"}
    except NoDatabase as exc:
        return {"ok": False, "error": str(exc)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc) or type(exc).__name__}
    return {"ok": True, "result": result}
