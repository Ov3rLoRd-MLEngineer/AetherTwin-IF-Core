"""Construit la base SQLite du dictionnaire (`data/dict_lab/dico.sqlite`) à partir des sources ouvertes.

    .venv\\Scripts\\python.exe -m modules.dict_lab.build             (après `python -m modules.dict_lab.sources`)

La base est écrite dans un fichier temporaire puis renommée : une base présente est complète. Chaque entrée garde
sa source (JMdict, CC-CEDICT, Wiktionnaire…) : les réponses la citent toujours.
"""
from __future__ import annotations

import bz2
import csv
import gzip
import io
import json
import re
import sqlite3
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np

from modules.dict_lab import kana, strokes
from modules.dict_lab.sources import DATA_DIR, SOURCES_DIR, TATOEBA_LANGS

DB_PATH = DATA_DIR / "dico.sqlite"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
COMMON = {"news1", "ichi1", "spec1", "spec2", "gai1"}
MAX_SENSES = 12
SOURCE_NAMES = {
    "jmdict": "JMdict (EDRDG)", "cedict": "CC-CEDICT", "wikt_fr": "Wiktionnaire (fr)", "wikt_en": "Wiktionary (en)",
}
KEY_WORD, KEY_READING, KEY_ROMAN, KEY_FORM = 0, 1, 2, 3

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE entries(id INTEGER PRIMARY KEY, lang TEXT, word TEXT, reading TEXT, roman TEXT, pos TEXT,
                     common INTEGER, source TEXT, extra TEXT);
CREATE TABLE senses(entry_id INTEGER, n INTEGER, glang TEXT, gloss TEXT, pos TEXT, info TEXT);
CREATE TABLE keys(lang TEXT, key TEXT, entry_id INTEGER, kind INTEGER);
CREATE VIRTUAL TABLE gloss_fts USING fts5(gloss, entry_id UNINDEXED, glang UNINDEXED,
                                         tokenize='unicode61 remove_diacritics 2');
CREATE TABLE kanji(char TEXT PRIMARY KEY, strokes INTEGER, grade INTEGER, jlpt INTEGER, freq INTEGER,
                   onyomi TEXT, kunyomi TEXT, nanori TEXT, mean_en TEXT, mean_fr TEXT, pinyin TEXT, korean TEXT,
                   vietnam TEXT, parts TEXT);
CREATE TABLE radicals(radical TEXT PRIMARY KEY, strokes INTEGER, kanji TEXT);
CREATE TABLE kanjivg(char TEXT PRIMARY KEY, paths TEXT, feats BLOB);
CREATE TABLE examples(id INTEGER PRIMARY KEY, lang TEXT, text TEXT, fr TEXT, en TEXT);
CREATE TABLE levels(lang TEXT, word TEXT, reading TEXT, level TEXT, rank INTEGER, PRIMARY KEY(lang, word, reading));
CREATE TABLE accents(word TEXT, reading TEXT, accent TEXT, PRIMARY KEY(word, reading));
"""
INDEXES = """
CREATE INDEX keys_key ON keys(key, lang);
CREATE INDEX senses_entry ON senses(entry_id);
CREATE INDEX entries_lang ON entries(lang);
CREATE INDEX examples_lang ON examples(lang);
"""


class Writer:
    """Accumule les lignes et les écrit par paquets."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.next_id = 1
        self.rows: dict[str, list[tuple]] = {"entries": [], "senses": [], "keys": [], "gloss_fts": []}
        self.counts: dict[str, int] = {}

    def entry(self, lang: str, word: str, reading: str, roman: str, pos: str, common: bool, source: str,
              senses: list[tuple[str, str, str, str]], keys: list[tuple[str, int]], extra: dict | None = None) -> None:
        if not senses or not word:
            return
        eid = self.next_id
        self.next_id += 1
        self.rows["entries"].append((eid, lang, word, reading, roman, pos, int(common), source,
                                     json.dumps(extra, ensure_ascii=False) if extra else None))
        for n, (glang, gloss, spos, info) in enumerate(senses[:MAX_SENSES], start=1):
            self.rows["senses"].append((eid, n, glang, gloss, spos, info))
            self.rows["gloss_fts"].append((gloss, eid, glang))
        seen = set()
        for key, kind in keys:
            key = key.strip().lower() if kind == KEY_ROMAN else key.strip()
            if key and (key, kind) not in seen:
                seen.add((key, kind))
                self.rows["keys"].append((lang, key, eid, kind))
        self.counts[f"{lang}:{source}"] = self.counts.get(f"{lang}:{source}", 0) + 1
        if len(self.rows["senses"]) > 50000:
            self.flush()

    def flush(self) -> None:
        sql = {"entries": "INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?)",
               "senses": "INSERT INTO senses VALUES (?,?,?,?,?,?)", "keys": "INSERT INTO keys VALUES (?,?,?,?)",
               "gloss_fts": "INSERT INTO gloss_fts(gloss, entry_id, glang) VALUES (?,?,?)"}
        for table, rows in self.rows.items():
            if rows:
                self.db.executemany(sql[table], rows)
                rows.clear()


# ---------------------------------------------------------------- japonais : JMdict
def _iter_xml(path: Path, tag: str) -> Iterator[ET.Element]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as f:
        # fichiers des sources connues, sur ce disque ; JMdict a besoin des entités internes de son DTD
        for _event, elem in ET.iterparse(f, events=("end",)):  # noqa: S314
            if elem.tag == tag:
                yield elem
                elem.clear()


def import_jmdict(w: Writer, path: Path) -> None:
    for entry in _iter_xml(path, "entry"):
        kebs = [k.findtext("keb") for k in entry.findall("k_ele")]
        rebs = [r.findtext("reb") for r in entry.findall("r_ele")]
        pri = {p.text for p in entry.iter() if p.tag in ("ke_pri", "re_pri")}
        senses: list[tuple[str, str, str, str]] = []
        last_pos = ""
        for sense in entry.findall("sense"):
            pos = "; ".join(p.text or "" for p in sense.findall("pos")) or last_pos
            last_pos = pos
            info = "; ".join(x.text or "" for x in sense if x.tag in ("misc", "field", "s_inf", "dial") and x.text)
            by_lang: dict[str, list[str]] = {}
            for g in sense.findall("gloss"):
                lang = g.get(XML_LANG, "eng")
                if lang in ("eng", "fre") and g.text:
                    by_lang.setdefault("fr" if lang == "fre" else "en", []).append(g.text)
            for glang in ("fr", "en"):
                if glang in by_lang:
                    senses.append((glang, "; ".join(by_lang[glang]), pos, info))
        if not rebs or not senses:
            continue
        word = kebs[0] if kebs and kebs[0] else rebs[0]
        reading = rebs[0]
        keys = [(k, KEY_WORD) for k in kebs if k] + [(r, KEY_READING) for r in rebs if r]
        keys += [(kana.to_hiragana(r), KEY_READING) for r in rebs if r]
        keys += [(kana.hiragana_to_romaji(r).replace("'", ""), KEY_ROMAN) for r in rebs if r]
        extra = {"formes": kebs[1:], "lectures": rebs[1:]} if len(kebs) > 1 or len(rebs) > 1 else None
        w.entry("ja", word, reading, kana.hiragana_to_romaji(reading), senses[0][2], bool(pri & COMMON), "jmdict",
                senses, keys, extra)


# ---------------------------------------------------------------- kanji : KANJIDIC2, RADK/KRADFILE, KanjiVG
def import_kanjidic(db: sqlite3.Connection, path: Path) -> int:
    rows = []
    for ch in _iter_xml(path, "character"):
        literal = ch.findtext("literal")
        misc = ch.find("misc")

        def num(tag: str, misc: ET.Element | None = misc) -> int | None:
            text = misc.findtext(tag) if misc is not None else None
            return int(text) if text and text.isdigit() else None

        readings: dict[str, list[str]] = {}
        means: dict[str, list[str]] = {"en": [], "fr": []}
        for r in ch.iter("reading"):
            readings.setdefault(r.get("r_type", ""), []).append(r.text or "")
        for m in ch.iter("meaning"):
            lang = m.get("m_lang", "en")
            if lang in means and m.text:
                means[lang].append(m.text)
        nanori = [n.text for n in ch.iter("nanori") if n.text]
        rows.append((literal, num("stroke_count"), num("grade"), num("jlpt"), num("freq"),
                     "、".join(readings.get("ja_on", [])), "、".join(readings.get("ja_kun", [])), "、".join(nanori),
                     "; ".join(means["en"]), "; ".join(means["fr"]), ", ".join(readings.get("pinyin", [])),
                     ", ".join(readings.get("korean_h", [])), ", ".join(readings.get("vietnam", [])), ""))
    db.executemany("INSERT OR REPLACE INTO kanji VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def import_radicals(db: sqlite3.Connection, path: Path) -> int:
    """RADKFILE (clé → kanji) et KRADFILE (kanji → clés), en EUC-JP dans l'archive kradzip.zip."""
    with zipfile.ZipFile(path) as z:
        names = {n.lower(): n for n in z.namelist()}

        def read(name: str) -> str:
            return z.read(names[name]).decode("euc_jp", errors="replace") if name in names else ""

        radk: dict[str, tuple[int, list[str]]] = {}
        for text in (read("radkfile"), read("radkfile2")):
            current = None
            for line in text.splitlines():
                if line.startswith("#"):
                    continue
                if line.startswith("$"):
                    parts = line.split()
                    current = parts[1]
                    strokes_n = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
                    radk.setdefault(current, (strokes_n, []))
                elif current:
                    radk[current][1].extend(c for c in line.strip() if c not in radk[current][1])
        parts_of: dict[str, list[str]] = {}
        for text in (read("kradfile"), read("kradfile2")):
            for line in text.splitlines():
                if " : " in line and not line.startswith("#"):
                    char, comps = line.split(" : ", 1)
                    parts_of[char.strip()] = comps.split()
    db.executemany("INSERT OR REPLACE INTO radicals VALUES (?,?,?)",
                   [(r, n, "".join(chars)) for r, (n, chars) in radk.items()])
    db.executemany("UPDATE kanji SET parts=? WHERE char=?", [(" ".join(p), c) for c, p in parts_of.items()])
    return len(radk)


def import_kanjivg(db: sqlite3.Connection, path: Path) -> int:
    rows = []
    for kanji in _iter_xml(path, "kanji"):
        kid = kanji.get("id", "")
        m = re.fullmatch(r"kvg:kanji_([0-9a-f]{5})", kid)
        if not m:
            continue  # variantes (Kaisho…) écartées
        char = chr(int(m.group(1), 16))
        paths = [p.get("d", "") for p in kanji.iter("path") if p.get("d")]
        if not paths:
            continue
        feat = strokes.features([strokes.path_points(d) for d in paths]).astype(np.float16)
        rows.append((char, json.dumps(paths), feat.tobytes()))
    db.executemany("INSERT OR REPLACE INTO kanjivg VALUES (?,?,?)", rows)
    return len(rows)


# ---------------------------------------------------------------- chinois : CC-CEDICT
_CEDICT = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /(.*)/\s*$")


def import_cedict(w: Writer, path: Path) -> None:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            m = _CEDICT.match(line)
            if not m:
                continue
            trad, simp, pin, defs = m.groups()
            glosses = [d for d in defs.split("/") if d]
            marks = kana.pinyin_marks(pin)
            keys = [(simp, KEY_WORD), (trad, KEY_WORD), (kana.pinyin_plain(marks), KEY_ROMAN)]
            senses = [("en", g, "", "") for g in glosses]
            w.entry("zh", simp, marks, marks, "", False, "cedict", senses, keys,
                    {"traditionnel": trad} if trad != simp else None)


# ---------------------------------------------------------------- Wiktionnaire / Wiktionary (kaikki.org)
def _wikt_reading(rec: dict[str, Any], lang: str) -> tuple[str, str]:
    reading = roman = ""
    for form in rec.get("forms") or []:
        tags = set(form.get("tags") or [])
        if not reading and lang == "ja" and "hiragana" in tags:
            reading = form.get("form", "")
        if not roman and tags & {"transcription", "romanization"}:
            roman = form.get("form", "")
    for sound in rec.get("sounds") or []:
        tags = set(sound.get("tags") or [])
        if lang == "zh" and not reading and "Pinyin" in tags and tags <= {"Pinyin", "Mandarin"}:
            reading = sound.get("zh_pron", "")
        if not roman and "romanization" in tags and sound.get("roman"):
            roman = sound["roman"]
    if lang == "zh":
        roman = roman or reading
    return reading, roman


def import_wikt(w: Writer, path: Path, lang: str, edition: str) -> None:
    glang = "fr" if edition == "fr" else "en"
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            word = rec.get("word") or ""
            senses = []
            for s in rec.get("senses") or []:
                glosses = [g for g in s.get("glosses") or [] if g]
                if glosses:
                    tags = ", ".join(t for t in s.get("tags") or [] if t not in ("form-of",))
                    senses.append((glang, " — ".join(glosses).lstrip("* "), rec.get("pos_title") or rec.get("pos", ""),
                                   tags))
            if not word or not senses:
                continue
            reading, roman = _wikt_reading(rec, lang)
            keys = [(word, KEY_WORD), (word.lower(), KEY_WORD)]
            if reading:
                keys.append((kana.to_hiragana(reading) if lang == "ja" else reading, KEY_READING))
            if roman:
                keys.append((kana.pinyin_plain(roman) if lang == "zh" else roman.lower(), KEY_ROMAN))
            for form in rec.get("forms") or []:  # formes conjuguées (Conjugaison:…) : mènent au mot de base
                if str(form.get("source", "")).startswith("Conjugaison") and form.get("form"):
                    keys.append((form["form"], KEY_FORM))
            extra = {}
            hanja = [f.get("form") for f in rec.get("forms") or [] if "hanja" in (f.get("tags") or [])]
            if hanja:
                extra["hanja"] = hanja[:3]
            w.entry(lang, word, reading, roman, rec.get("pos_title") or rec.get("pos", ""), False, f"wikt_{edition}",
                    senses, keys, extra or None)


# ---------------------------------------------------------------- exemples : Tatoeba
def _tsv_bz2(path: Path) -> Iterator[list[str]]:
    with bz2.open(path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            yield line.rstrip("\n").split("\t")


def import_tatoeba(db: sqlite3.Connection, root: Path) -> int:
    links: dict[str, dict[int, dict[str, int]]] = {}
    needed: dict[str, set[int]] = {"fra": set(), "eng": set()}
    for lang, code in TATOEBA_LANGS.items():
        pairs: dict[int, dict[str, int]] = {}
        for target in ("fra", "eng"):
            p = root / f"tatoeba_{code}-{target}.tsv.bz2"
            if not p.is_file():
                continue
            for row in _tsv_bz2(p):
                if len(row) >= 2 and row[0].isdigit() and row[1].isdigit():
                    pairs.setdefault(int(row[0]), {}).setdefault(target, int(row[1]))
                    needed[target].add(int(row[1]))
        links[lang] = pairs
    texts: dict[str, dict[int, str]] = {"fra": {}, "eng": {}}
    for target in ("fra", "eng"):
        p = root / f"tatoeba_{target}.tsv.bz2"
        if p.is_file():
            for row in _tsv_bz2(p):
                if len(row) >= 3 and row[0].isdigit() and int(row[0]) in needed[target]:
                    texts[target][int(row[0])] = row[2]
    rows = []
    for lang, code in TATOEBA_LANGS.items():
        p = root / f"tatoeba_{code}.tsv.bz2"
        if not p.is_file():
            continue
        for row in _tsv_bz2(p):
            if len(row) < 3 or not row[0].isdigit():
                continue
            sid = int(row[0])
            pair = links[lang].get(sid)
            if not pair:
                continue
            fr = texts["fra"].get(pair.get("fra", -1))
            en = texts["eng"].get(pair.get("eng", -1))
            if fr or en:
                rows.append((sid, lang, row[2], fr, en))
    db.executemany("INSERT OR REPLACE INTO examples VALUES (?,?,?,?,?)", rows)
    return len(rows)


# ---------------------------------------------------------------- niveaux et accent
def import_jlpt(db: sqlite3.Connection, path: Path) -> int:
    """Listes JLPT de Jonathan Waller (CSV : expression, reading, meaning, tags « JLPT_3 JLPT »). Ce ne sont pas
    des listes officielles (il n'y en a plus depuis 2010) : la page le dit. Un mot présent à deux niveaux garde le
    plus facile (N5 est le plus facile)."""
    best: dict[tuple[str, str], int] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            m = re.search(r"JLPT_(\d)", row.get("tags") or "")
            if not m:
                continue
            n = int(m.group(1))
            reading = kana.to_hiragana((row.get("reading") or "").strip())
            for word in re.split(r"[;、,／/]", row.get("expression") or ""):
                word = word.strip()
                if word:
                    key = (word, reading if reading != word else "")
                    best[key] = max(best.get(key, 0), n)
    db.executemany("INSERT OR REPLACE INTO levels VALUES ('ja',?,?,?,?)",
                   [(w, r, f"JLPT N{n}", n) for (w, r), n in best.items()])
    return len(best)


def import_hsk(db: sqlite3.Connection, path: Path) -> int:
    """Niveaux HSK (complete-hsk-vocabulary) : HSK 3.0 (« n1 » à « n7 », 7 = niveaux 7 à 9) en priorité, sinon
    l'ancien HSK 2.0 (« o1 » à « o6 »). Enregistré pour l'écriture simplifiée et la traditionnelle."""
    rows: dict[str, tuple[str, int]] = {}
    for rec in json.loads(path.read_text(encoding="utf-8")):
        codes = rec.get("l") or []
        new = sorted(int(c[1:]) for c in codes if re.fullmatch(r"n\d", c))
        old = sorted(int(c[1:]) for c in codes if re.fullmatch(r"o\d", c))
        if new:
            level, rank = ("HSK 7-9" if new[0] == 7 else f"HSK {new[0]}"), new[0]
        elif old:
            level, rank = f"HSK {old[0]} (ancien)", old[0]
        else:
            continue
        words = {rec.get("s") or ""} | {f.get("t") or "" for f in rec.get("f") or []}
        for word in words - {""}:
            if word not in rows or rows[word][1] > rank:
                rows[word] = (level, rank)
    db.executemany("INSERT OR REPLACE INTO levels VALUES ('zh',?,'',?,?)",
                   [(w, lv, rk) for w, (lv, rk) in rows.items()])
    return len(rows)


def import_accents(db: sqlite3.Connection, path: Path) -> int:
    """Accent tonal (Kanjium) : « mot<TAB>lecture<TAB>2 » ; plusieurs accents possibles (« 0,2 »)."""
    rows = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and re.fullmatch(r"[\d,]+", parts[2].strip()):
                word = unicodedata.normalize("NFKC", parts[0])
                rows.append((word, kana.to_hiragana(parts[1] or word), parts[2].strip()))
    db.executemany("INSERT OR REPLACE INTO accents VALUES (?,?,?)", rows)
    return len(rows)


# ---------------------------------------------------------------- assemblage
def build(root: Path = SOURCES_DIR, out: Path = DB_PATH, log: Callable[[str], None] = print) -> dict[str, Any]:
    """Construit toute la base. Les sources absentes sont sautées (et signalées)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)
    w = Writer(db)
    report: dict[str, Any] = {"manquantes": []}
    t0 = time.time()

    def step(name: str, file: str, fn: Callable[[Path], Any]) -> None:
        p = root / file
        if not p.is_file():
            report["manquantes"].append(file)
            log(f"absente : {file}")
            return
        t = time.time()
        result = fn(p)
        w.flush()
        db.commit()
        log(f"{name} : {result if result is not None else 'ok'} ({time.time() - t:.0f} s)")

    step("JMdict", "JMdict.gz", lambda p: import_jmdict(w, p))
    step("KANJIDIC2", "kanjidic2.xml.gz", lambda p: import_kanjidic(db, p))
    step("clés (RADKFILE)", "kradzip.zip", lambda p: import_radicals(db, p))
    step("KanjiVG", "kanjivg.xml.gz", lambda p: import_kanjivg(db, p))
    step("CC-CEDICT", "cedict.txt.gz", lambda p: import_cedict(w, p))
    for lang in ("ja", "zh", "ko", "vi", "th"):
        step(f"Wiktionnaire {lang}", f"wikt_fr_{lang}.jsonl", lambda p, lang=lang: import_wikt(w, p, lang, "fr"))
    for lang in ("ko", "vi", "th"):
        step(f"Wiktionary {lang}", f"wikt_en_{lang}.jsonl", lambda p, lang=lang: import_wikt(w, p, lang, "en"))
    step("niveaux JLPT", "jlpt_words.csv", lambda p: import_jlpt(db, p))
    step("niveaux HSK", "hsk_complete.json", lambda p: import_hsk(db, p))
    step("accent tonal (Kanjium)", "kanjium_accents.txt", lambda p: import_accents(db, p))
    if (root / "tatoeba_fra.tsv.bz2").is_file() or (root / "tatoeba_eng.tsv.bz2").is_file():
        t = time.time()
        log(f"Tatoeba : {import_tatoeba(db, root)} phrases ({time.time() - t:.0f} s)")
    w.flush()
    db.executescript(INDEXES)
    report["entrees"] = w.counts
    report["secondes"] = round(time.time() - t0)
    db.executemany("INSERT INTO meta VALUES (?,?)", [("rapport", json.dumps(report, ensure_ascii=False)),
                                                     ("construit", time.strftime("%Y-%m-%d %H:%M"))])
    db.commit()
    db.execute("PRAGMA optimize")
    db.close()
    tmp.replace(out)
    return report


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
    report = build()
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
