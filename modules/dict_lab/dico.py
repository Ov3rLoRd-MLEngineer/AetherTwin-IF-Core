"""Recherche dans la base du dictionnaire : mots, sens inverses (français/anglais → langue), kanji, clés, exemples,
analyse de phrases, écriture à la main.

Tout vient de la base construite par `build.py` ; rien n'est deviné. Une recherche sans résultat le dit
(`trouve: False`) : c'est ce qui permet aux agents de ne pas inventer de sens.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from modules.dict_lab import kana, strokes
from modules.dict_lab.build import DB_PATH, SOURCE_NAMES

LANGS = {"ja": "japonais", "zh": "chinois", "ko": "coréen", "vi": "vietnamien", "th": "thaï"}
SCRIPTS = {
    "kana": re.compile(r"[぀-ヿㇰ-ㇿｦ-ﾟ]"),
    "han": re.compile(r"[㐀-鿿豈-﫿\U00020000-\U0002ffff]"),
    "hangul": re.compile(r"[가-힯ᄀ-ᇿ㄰-㆏]"),
    "thai": re.compile(r"[฀-๿]"),
    "viet": re.compile(r"[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", re.IGNORECASE),
}
MAX_RESULTS = 30
# SudachiPy donne la lecture soutenue de quelques mots ; les furigana prennent la lecture courante
USUAL_READING = {("私", "わたくし"): "わたし"}
GRAMMAR_POS = {"助動詞": "auxiliary", "助詞": "particle"}  # nature SudachiPy → nature JMdict


class NoDatabase(RuntimeError):
    pass


def guess_langs(text: str) -> list[str]:
    """Langues possibles d'après l'écriture. Les sinogrammes seuls peuvent être du japonais ou du chinois."""
    if SCRIPTS["kana"].search(text):
        return ["ja"]
    if SCRIPTS["hangul"].search(text):
        return ["ko"]
    if SCRIPTS["thai"].search(text):
        return ["th"]
    if SCRIPTS["han"].search(text):
        return ["ja", "zh"]
    if SCRIPTS["viet"].search(text):
        return ["vi"]
    return []  # latin : romaji, pinyin, vietnamien sans accents, ou recherche inverse (sens)


class Dictionary:
    def __init__(self, path: Path = DB_PATH):
        if not Path(path).is_file():
            raise NoDatabase("base du dictionnaire absente : lance « Installer les dictionnaires » "
                             "(ou `python -m modules.dict_lab.sources` puis `python -m modules.dict_lab.build`)")
        self.path = Path(path)
        self._local = threading.local()
        self._recognizer: strokes.Recognizer | None = None
        self._lock = threading.RLock()
        self._conns: list[sqlite3.Connection] = []

    def close(self) -> None:
        """Ferme toutes les connexions (avant une reconstruction : Windows refuse de remplacer un fichier ouvert)."""
        with self._lock:
            for conn in self._conns:
                conn.close()
            self._conns.clear()
            self._local = threading.local()

    @property
    def db(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            self._local.conn = conn
            with self._lock:
                self._conns.append(conn)
        return conn

    # ------------------------------------------------------------ état
    def status(self) -> dict[str, Any]:
        rows = dict(self.db.execute("SELECT key, value FROM meta").fetchall())
        counts = {r["lang"]: r["n"] for r in self.db.execute("SELECT lang, count(*) n FROM entries GROUP BY lang")}
        return {"construit": rows.get("construit"), "entrees": counts,
                "kanji": self.db.execute("SELECT count(*) FROM kanji").fetchone()[0],
                "traits": self.db.execute("SELECT count(*) FROM kanjivg").fetchone()[0],
                "exemples": self.db.execute("SELECT count(*) FROM examples").fetchone()[0],
                "rapport": json.loads(rows.get("rapport", "{}"))}

    # ------------------------------------------------------------ entrées
    def _entries(self, ids: list[int]) -> list[dict[str, Any]]:
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        entries = {r["id"]: dict(r) for r in self.db.execute(f"SELECT * FROM entries WHERE id IN ({marks})", ids)}  # noqa: S608 — seulement des « ? »
        for r in self.db.execute(f"SELECT * FROM senses WHERE entry_id IN ({marks}) ORDER BY entry_id, n", ids):  # noqa: S608 — seulement des « ? »
            entries[r["entry_id"]].setdefault("sens", []).append(
                {"langue": r["glang"], "sens": r["gloss"], **({"nature": r["pos"]} if r["pos"] else {}),
                 **({"notes": r["info"]} if r["info"] else {})})
        out = []
        for eid in ids:
            e = entries.get(eid)
            if not e:
                continue
            extra = json.loads(e["extra"]) if e["extra"] else {}
            extra.update(self._level_accent(e["lang"], e["word"], e["reading"] or ""))
            out.append({"mot": e["word"], "langue": e["lang"], "lecture": e["reading"] or "",
                        "romanisation": e["roman"] or "", "nature": e["pos"] or "", "courant": bool(e["common"]),
                        "source": SOURCE_NAMES.get(e["source"], e["source"]), **extra, "sens": e.get("sens", [])})
        return out

    @property
    def tables(self) -> set[str]:
        """Tables présentes (une base construite avant l'ajout des niveaux n'a ni `levels` ni `accents`)."""
        cached = getattr(self._local, "tables", None)
        if cached is None:
            cached = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            self._local.tables = cached
        return cached

    def _level_accent(self, lang: str, word: str, reading: str) -> dict[str, Any]:
        """Niveau JLPT ou HSK, et accent tonal japonais (Kanjium), quand les listes le connaissent."""
        out: dict[str, Any] = {}
        if "levels" in self.tables and lang in ("ja", "zh"):
            row = self.db.execute(
                "SELECT level FROM levels WHERE lang = ? AND word = ? AND reading IN (?, '') "
                "ORDER BY reading = '' LIMIT 1", (lang, word, kana.to_hiragana(reading))).fetchone()
            if row is None and lang == "ja" and reading and SCRIPTS["han"].search(word) is None:
                row = self.db.execute("SELECT level FROM levels WHERE lang = 'ja' AND word = ? LIMIT 1",
                                      (kana.to_hiragana(reading),)).fetchone()
            if row:
                out["niveau"] = row["level"]
                out["niveau_source"] = ("listes JLPT de J. Waller (non officielles)" if lang == "ja"
                                        else "complete-hsk-vocabulary")
        if "accents" in self.tables and lang == "ja":
            hira = kana.to_hiragana(reading or word)
            row = self.db.execute("SELECT accent FROM accents WHERE word = ? AND reading = ?", (word, hira)).fetchone()
            if row:
                out["accent"] = [int(a) for a in row["accent"].split(",") if a.isdigit()]
                out["accent_source"] = "Kanjium"
        return out

    def _keys(self, key: str, langs: list[str] | None, prefix: bool = False, limit: int = MAX_RESULTS) -> list[int]:
        where = "k.key >= ? AND k.key < ?" if prefix else "k.key = ?"
        args: list[Any] = [key, key + "￿"] if prefix else [key]
        if langs:
            where += f" AND k.lang IN ({','.join('?' * len(langs))})"
            args += langs
        rows = self.db.execute(
            f"SELECT k.entry_id, min(k.kind) kind, e.common, e.source, length(k.key) len, e.word = ? same "  # noqa: S608 — seulement des « ? »
            f"FROM keys k JOIN entries e ON e.id = k.entry_id WHERE {where} GROUP BY k.entry_id "
            f"ORDER BY len, e.common DESC, same DESC, kind, CASE e.source WHEN 'jmdict' THEN 0 WHEN 'cedict' THEN 0 "
            f"WHEN 'wikt_fr' THEN 1 ELSE 2 END, k.entry_id LIMIT ?", [key, *args, limit]).fetchall()
        return [r["entry_id"] for r in rows]

    def lookup(self, text: str, lang: str | None = None, limit: int = 12) -> dict[str, Any]:
        """Cherche un mot (écriture, lecture, romaji, pinyin) ; sinon un sens en français ou en anglais."""
        query = (text or "").strip()
        if not query:
            raise ValueError("texte à chercher vide")
        if lang and lang not in LANGS:
            raise ValueError(f"langue inconnue : {lang!r} (attendu : {', '.join(LANGS)})")
        langs = [lang] if lang else guess_langs(query) or None
        candidates = [query]
        if kana.is_romaji(query) and (not lang or lang == "ja"):
            candidates.append(kana.romaji_to_hiragana(query))
        if SCRIPTS["kana"].search(query):
            candidates.append(kana.to_hiragana(query))
        if kana.is_romaji(query) or SCRIPTS["viet"].search(query):
            candidates += [query.lower(), kana.pinyin_plain(query)]
        ids: list[int] = []
        for cand in dict.fromkeys(candidates):
            for eid in self._keys(cand, langs, limit=limit):
                if eid not in ids:
                    ids.append(eid)
        mode = "mot"
        if not ids:
            for cand in dict.fromkeys(candidates):
                if len(cand) >= 2:
                    ids += [e for e in self._keys(cand, langs, prefix=True, limit=limit) if e not in ids]
            mode = "début du mot" if ids else mode
        if not ids and re.search(r"[A-Za-zÀ-ÿ]", query):
            ids = self.reverse(query, lang, limit)
            mode = "sens" if ids else mode
        results = self._entries(ids[:limit])
        out: dict[str, Any] = {"requete": query, "trouve": bool(results), "recherche": mode, "resultats": results}
        if not results:
            out["message"] = ("absent des dictionnaires locaux : ne pas inventer de sens ; proposer une autre "
                              "orthographe, la forme de base, ou dire qu'on ne sait pas")
        return out

    def reverse(self, text: str, lang: str | None = None, limit: int = 12) -> list[int]:
        """Recherche inverse : mots dont un sens contient ces mots français ou anglais."""
        words = re.findall(r"[\wÀ-ÿ'-]+", text)
        if not words:
            return []
        match = " ".join(f'"{w}"' for w in words)
        sql = ("SELECT f.entry_id FROM gloss_fts f JOIN entries e ON e.id = f.entry_id WHERE gloss_fts MATCH ? "  # noqa: S608 — seulement des « ? »
               + ("AND e.lang = ? " if lang else "")
               + "GROUP BY f.entry_id ORDER BY min(length(f.gloss)), e.common DESC LIMIT ?")
        args: list[Any] = [match, *([lang] if lang else []), limit]
        try:
            return [r[0] for r in self.db.execute(sql, args)]
        except sqlite3.OperationalError:
            return []

    # ------------------------------------------------------------ kanji
    def kanji(self, char: str) -> dict[str, Any]:
        char = (char or "").strip()[:1]
        if not char:
            raise ValueError("caractère vide")
        row = self.db.execute("SELECT * FROM kanji WHERE char = ?", (char,)).fetchone()
        if not row:
            return {"caractere": char, "trouve": False,
                    "message": "absent de KANJIDIC2 : ne pas inventer de lecture ni de sens"}
        vg = self.db.execute("SELECT paths FROM kanjivg WHERE char = ?", (char,)).fetchone()
        r = dict(row)
        return {"caractere": char, "trouve": True, "source": "KANJIDIC2 (EDRDG), traits KanjiVG",
                "traits": r["strokes"], "niveau_scolaire": r["grade"], "jlpt_ancien": r["jlpt"],
                "frequence": r["freq"], "on": _split(r["onyomi"], "、"), "kun": _split(r["kunyomi"], "、"),
                "nanori": _split(r["nanori"], "、"), "sens_fr": _split(r["mean_fr"], "; "),
                "sens_en": _split(r["mean_en"], "; "), "pinyin": _split(r["pinyin"], ", "),
                "coreen": _split(r["korean"], ", "), "vietnamien": _split(r["vietnam"], ", "),
                "cles": (r["parts"] or "").split(), "chemins": json.loads(vg["paths"]) if vg else []}

    def radicals(self) -> list[dict[str, Any]]:
        return [{"cle": r["radical"], "traits": r["strokes"]}
                for r in self.db.execute("SELECT radical, strokes FROM radicals ORDER BY strokes, radical")]

    def by_radicals(self, keys: list[str], limit: int = 200) -> dict[str, Any]:
        """Kanji qui contiennent toutes ces clés (RADKFILE), du plus simple au plus compliqué."""
        keys = [k for k in keys if isinstance(k, str) and k][:12]
        if not keys:
            raise ValueError("au moins une clé")
        sets = []
        for k in keys:
            row = self.db.execute("SELECT kanji FROM radicals WHERE radical = ?", (k,)).fetchone()
            sets.append(set(row["kanji"]) if row else set())
        found = set.intersection(*sets) if sets else set()
        rows = []
        if found:
            marks = ",".join("?" * len(found))
            rows = self.db.execute(f"SELECT char, strokes FROM kanji WHERE char IN ({marks}) ORDER BY strokes, "  # noqa: S608 — seulement des « ? »
                                   f"freq IS NULL, freq", list(found)).fetchall()
        known = {r["char"] for r in rows}
        chars = [r["char"] for r in rows] + sorted(found - known)
        # clés encore possibles avec ce choix : la page grise les autres
        possible = set()
        if found:
            for r in self.db.execute("SELECT radical, kanji FROM radicals"):
                if found & set(r["kanji"]):
                    possible.add(r["radical"])
        return {"cles": keys, "kanji": chars[:limit], "total": len(chars), "cles_possibles": sorted(possible)}

    # ------------------------------------------------------------ exemples
    def examples(self, text: str, lang: str | None = None, limit: int = 8) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise ValueError("texte vide")
        langs = [lang] if lang else guess_langs(text) or list(LANGS)
        marks = ",".join("?" * len(langs))
        rows = self.db.execute(
            f"SELECT id, lang, text, fr, en FROM examples WHERE lang IN ({marks}) AND instr(text, ?) > 0 "  # noqa: S608 — seulement des « ? »
            f"ORDER BY fr IS NULL, length(text) LIMIT ?", [*langs, text, limit]).fetchall()
        return {"requete": text, "trouve": bool(rows), "source": "Tatoeba (CC BY 2.0 FR)",
                "exemples": [{"langue": r["lang"], "phrase": r["text"], "fr": r["fr"], "en": r["en"],
                              "tatoeba": r["id"]} for r in rows]}

    # ------------------------------------------------------------ écriture à la main
    def recognizer(self) -> strokes.Recognizer:
        with self._lock:
            if self._recognizer is None:
                templates = {}
                for r in self.db.execute("SELECT char, feats FROM kanjivg"):
                    arr = np.frombuffer(r["feats"], dtype=np.float16).astype(np.float32)
                    templates[r["char"]] = arr.reshape(-1, strokes.POINTS, 2)
                self._recognizer = strokes.Recognizer(templates)
            return self._recognizer

    def handwriting(self, drawn: list[list[list[float]]], limit: int = 12) -> dict[str, Any]:
        if not isinstance(drawn, list) or not drawn or len(drawn) > 40:
            raise ValueError("`traits` : liste de 1 à 40 traits, chacun une liste de points [x, y]")
        found = self.recognizer().recognize(drawn, limit)
        return {"traits": len(drawn), "candidats": found}

    # ------------------------------------------------------------ furigana
    def furigana(self, text: str) -> dict[str, Any]:
        """Lectures au-dessus des kanji d'un texte japonais : liste de morceaux {texte, lecture?}. La lecture vient
        de SudachiPy (ou, sans lui, de l'entrée du dictionnaire) ; un mot sans lecture connue reste sans furigana."""
        text = (text or "").strip()
        if not text:
            raise ValueError("texte vide")
        if len(text) > 5000:
            raise ValueError("texte trop long (5 000 caractères au plus)")
        parts: list[dict[str, str]] = []
        engine = "SudachiPy (dictionnaire core)"
        for line_no, line in enumerate(text.split("\n")):
            if line_no:
                parts.append({"texte": "\n"})
            if not line.strip():
                continue
            tokens, engine = tokenize(self, line, "ja")
            pos = 0
            for tok in tokens:
                surface = tok["surface"]
                at = line.find(surface, pos)
                if at > pos:  # espaces sautés par le découpage
                    parts.append({"texte": line[pos:at]})
                pos = (at if at >= 0 else pos) + len(surface)
                reading = USUAL_READING.get((surface, tok.get("lecture") or ""), tok.get("lecture") or "")
                if not reading and SCRIPTS["han"].search(surface):
                    ids = self._keys(surface, ["ja"], limit=1)
                    entry = self._entries(ids)[:1]
                    reading = entry[0]["lecture"] if entry else ""
                parts += ruby(surface, kana.to_hiragana(reading))
            if pos < len(line):
                parts.append({"texte": line[pos:]})
        merged: list[dict[str, str]] = []
        for part in parts:  # morceaux sans lecture voisins : réunis
            if merged and "lecture" not in part and "lecture" not in merged[-1]:
                merged[-1] = {"texte": merged[-1]["texte"] + part["texte"]}
            else:
                merged.append(part)
        unread = [p["texte"] for p in merged if "lecture" not in p and SCRIPTS["han"].search(p["texte"])]
        return {"texte": text, "morceaux": merged, "decoupage": engine, "sans_lecture": unread}

    # ------------------------------------------------------------ analyse de phrase
    def analyze(self, sentence: str, lang: str | None = None, limit_senses: int = 3) -> dict[str, Any]:
        sentence = (sentence or "").strip()
        if not sentence:
            raise ValueError("phrase vide")
        if len(sentence) > 2000:
            raise ValueError("phrase trop longue (2 000 caractères au plus)")
        if not lang:  # une phrase japonaise a presque toujours des kana ; sinologrammes seuls : chinois
            guessed = guess_langs(sentence)
            lang = "zh" if guessed == ["ja", "zh"] else (guessed or ["vi"])[0]
        if lang not in LANGS:
            raise ValueError(f"langue inconnue : {lang!r}")
        tokens, engine = tokenize(self, sentence, lang)
        out = []
        for tok in tokens:
            surface, base = tok["surface"], tok.get("base") or tok["surface"]
            item: dict[str, Any] = {"mot": surface, **({"forme_de_base": base} if base != surface else {}),
                                    **({k: tok[k] for k in ("lecture", "nature") if tok.get(k)})}
            if tok.get("skip") or _is_punct(surface):
                out.append(item)
                continue
            ids = self._keys(base, [lang], limit=12)
            if not ids and base != surface:
                ids = self._keys(surface, [lang], limit=12)
            wanted = GRAMMAR_POS.get(tok.get("nature", ""))
            if wanted and ids:  # particule ou auxiliaire : l'entrée grammaticale plutôt qu'un homophone
                marks = ",".join("?" * len(ids))
                pos = dict(self.db.execute(f"SELECT id, pos FROM entries WHERE id IN ({marks})", ids).fetchall())  # noqa: S608 — seulement des « ? »
                ids = sorted(ids, key=lambda i: wanted not in (pos.get(i) or ""))
            if not ids and lang == "ja" and tok.get("lecture"):
                ids = self._keys(kana.to_hiragana(tok["lecture"]), [lang], limit=2)
            entries = self._entries(ids[:1])
            if entries:
                e = entries[0]
                item["entree"] = {"mot": e["mot"], "lecture": e["lecture"], "source": e["source"],
                                  "sens": [s["sens"] for s in _prefer_fr(e["sens"])[:limit_senses]]}
            else:
                item["entree"] = None
            out.append(item)
        return {"phrase": sentence, "langue": lang, "decoupage": engine, "mots": out,
                "absents": [t["mot"] for t in out if "entree" in t and t["entree"] is None]}


def ruby(surface: str, reading: str) -> list[dict[str, str]]:
    """Place la lecture sur les seuls kanji : 食べる/たべる → 食(た) + べる ; 取り扱い → 取(と) り 扱(あつか) い."""
    if not reading or not SCRIPTS["han"].search(surface) or kana.to_hiragana(surface) == reading:
        return [{"texte": surface}]
    runs = re.findall(r"[㐀-鿿豈-﫿々〆ヶ𠀀-𯿿]+|[^㐀-鿿豈-﫿々〆ヶ𠀀-𯿿]+", surface)
    is_han = [bool(SCRIPTS["han"].search(r) or "々" in r) for r in runs]
    pattern = "".join("(.+?)" if han else re.escape(kana.to_hiragana(r)) for r, han in zip(runs, is_han, strict=True))
    m = re.fullmatch(pattern, reading)
    if not m:
        return [{"texte": surface, "lecture": reading}]
    out, group = [], 1
    for r, han in zip(runs, is_han, strict=True):
        if han:
            out.append({"texte": r, "lecture": m.group(group)})
            group += 1
        else:
            out.append({"texte": r})
    return out


def _split(value: str | None, sep: str) -> list[str]:
    return [v for v in (value or "").split(sep) if v]


def _prefer_fr(senses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(senses, key=lambda s: s.get("langue") != "fr")


def _is_punct(text: str) -> bool:
    return not re.search(r"\w", text)


# ---------------------------------------------------------------- découpage des phrases
@lru_cache(maxsize=1)
def _sudachi() -> Any:
    from sudachipy import Dictionary as SudachiDictionary  # noqa: PLC0415

    sudachi = SudachiDictionary(dict="core")
    return sudachi.tokenizer() if hasattr(sudachi, "tokenizer") else sudachi.create()


@lru_cache(maxsize=1)
def _kiwi() -> Any:
    from kiwipiepy import Kiwi  # noqa: PLC0415

    return Kiwi()


def _jieba() -> Any:
    import jieba  # noqa: PLC0415

    jieba.setLogLevel(60)
    return jieba


def tokenize(d: Dictionary, sentence: str, lang: str) -> tuple[list[dict[str, Any]], str]:
    """Découpe en mots avec la bibliothèque de la langue si elle est installée, sinon par le plus long mot connu
    du dictionnaire (moins fin, mais sans rien inventer)."""
    try:
        if lang == "ja":
            from sudachipy import SplitMode  # noqa: PLC0415

            toks = []
            for m in _sudachi().tokenize(sentence, SplitMode.C):
                pos = m.part_of_speech()
                toks.append({"surface": m.surface(), "base": m.dictionary_form(),
                             "lecture": kana.to_hiragana(m.reading_form()), "nature": pos[0],
                             "skip": pos[0] in ("補助記号", "空白")})
            return toks, "SudachiPy (dictionnaire core)"
        if lang == "zh":
            return [{"surface": w, "skip": _is_punct(w)} for w in _jieba().lcut(sentence) if w.strip()], "jieba"
        if lang == "ko":
            toks = []
            for t in _kiwi().tokenize(sentence):
                base = t.form + "다" if t.tag in ("VV", "VA", "VX", "VCP", "VCN") else t.form
                grammar = t.tag.startswith(("J", "E", "X", "S"))  # particules, terminaisons, ponctuation
                toks.append({"surface": t.form, "base": base, "nature": t.tag, "skip": grammar and t.tag != "XR"})
            return toks, "Kiwi (kiwipiepy)"
        if lang == "th":
            from pythainlp.tokenize import word_tokenize  # noqa: PLC0415

            return ([{"surface": w, "skip": not w.strip() or _is_punct(w)} for w in word_tokenize(sentence)
                     if w.strip()], "PyThaiNLP (newmm)")
    except ImportError:
        pass
    return _longest_match(d, sentence, lang), "plus long mot connu (sans bibliothèque de découpage)"


def _longest_match(d: Dictionary, sentence: str, lang: str, max_len: int = 12) -> list[dict[str, Any]]:
    if lang == "vi":  # mots de une à quatre syllabes séparées par des espaces
        sylls = re.findall(r"[\wÀ-ỹ]+|[^\w\s]", sentence)
        toks, i = [], 0
        while i < len(sylls):
            for n in range(min(4, len(sylls) - i), 0, -1):
                cand = " ".join(sylls[i:i + n])
                if n == 1 or d._keys(cand.lower(), ["vi"], limit=1) or d._keys(cand, ["vi"], limit=1):
                    toks.append({"surface": cand, "base": cand.lower(), "skip": _is_punct(cand)})
                    i += n
                    break
        return toks
    toks, i = [], 0
    text = sentence
    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        for n in range(min(max_len, len(text) - i), 0, -1):
            cand = text[i:i + n]
            if n == 1 or d._keys(cand, [lang], limit=1):
                toks.append({"surface": cand, "skip": _is_punct(cand)})
                i += n
                break
    return toks
