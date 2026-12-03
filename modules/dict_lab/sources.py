"""Sources ouvertes du dictionnaire : adresses, licences, téléchargement.

Les fichiers vont dans `data/dict_lab/sources/` (hors dépôt) ; `build.py` les transforme une fois pour toutes en
base SQLite. Rien n'est redistribué par le dépôt : chaque source garde sa licence (voir THIRD_PARTY.md).

    .venv\\Scripts\\python.exe -m modules.dict_lab.sources            télécharge ce qui manque
    .venv\\Scripts\\python.exe -m modules.dict_lab.sources --liste    affiche les sources sans rien télécharger
"""
from __future__ import annotations

import argparse
import shutil
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "dict_lab"
SOURCES_DIR = DATA_DIR / "sources"
USER_AGENT = "AetherTwin-dict_lab/0.1 (dictionnaire local)"


@dataclass(frozen=True)
class Source:
    key: str
    url: str
    file: str
    licence: str
    credit: str
    langs: tuple[str, ...]


def _kaikki(edition: str, name: str, file_lang: str) -> str:
    base = "https://kaikki.org/dictionary" if edition == "en" else "https://kaikki.org/frwiktionary"
    return f"{base}/{urllib.parse.quote(name)}/kaikki.org-dictionary-{urllib.parse.quote(file_lang)}.jsonl"


TATOEBA = "https://downloads.tatoeba.org/exports/per_language"
WIKI = "Wiktionnaire, extrait par kaikki.org (Tatu Ylonen, wiktextract)"
WIKI_LIC = "CC BY-SA 4.0 et GFDL (Wiktionary)"

SOURCES: list[Source] = [
    Source("jmdict", "http://ftp.edrdg.org/pub/Nihongo/JMdict.gz", "JMdict.gz", "CC BY-SA 4.0 (EDRDG)",
           "JMdict, Electronic Dictionary Research and Development Group", ("ja",)),
    Source("kanjidic2", "http://ftp.edrdg.org/pub/Nihongo/kanjidic2.xml.gz", "kanjidic2.xml.gz",
           "CC BY-SA 4.0 (EDRDG)", "KANJIDIC2, Electronic Dictionary Research and Development Group", ("ja",)),
    Source("kradzip", "http://ftp.edrdg.org/pub/Nihongo/kradzip.zip", "kradzip.zip", "CC BY-SA 4.0 (EDRDG)",
           "RADKFILE/KRADFILE (clés des kanji), Michael Raine, Jim Breen et EDRDG", ("ja",)),
    Source("kanjivg", "https://github.com/KanjiVG/kanjivg/releases/download/r20260714/kanjivg-20260714.xml.gz",
           "kanjivg.xml.gz", "CC BY-SA 3.0", "KanjiVG, Ulrich Apel et contributeurs", ("ja",)),
    Source("cedict", "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz", "cedict.txt.gz",
           "CC BY-SA 4.0", "CC-CEDICT, MDBG", ("zh",)),
    Source("wikt_fr_ja", _kaikki("fr", "Japonais", "Japonais"), "wikt_fr_ja.jsonl", WIKI_LIC, WIKI, ("ja",)),
    Source("wikt_fr_zh", _kaikki("fr", "Chinois", "Chinois"), "wikt_fr_zh.jsonl", WIKI_LIC, WIKI, ("zh",)),
    Source("wikt_fr_ko", _kaikki("fr", "Coréen", "Coréen"), "wikt_fr_ko.jsonl", WIKI_LIC, WIKI, ("ko",)),
    Source("wikt_fr_vi", _kaikki("fr", "Vietnamien", "Vietnamien"), "wikt_fr_vi.jsonl", WIKI_LIC, WIKI, ("vi",)),
    Source("wikt_fr_th", _kaikki("fr", "Thaï", "Thaï"), "wikt_fr_th.jsonl", WIKI_LIC, WIKI, ("th",)),
    Source("wikt_en_ko", _kaikki("en", "Korean", "Korean"), "wikt_en_ko.jsonl", WIKI_LIC, WIKI, ("ko",)),
    Source("wikt_en_vi", _kaikki("en", "Vietnamese", "Vietnamese"), "wikt_en_vi.jsonl", WIKI_LIC, WIKI, ("vi",)),
    Source("wikt_en_th", _kaikki("en", "Thai", "Thai"), "wikt_en_th.jsonl", WIKI_LIC, WIKI, ("th",)),
    Source("accents", "https://raw.githubusercontent.com/mifunetoshiro/kanjium/master/data/source_files/raw/"
           "accents.txt", "kanjium_accents.txt", "CC BY-SA 4.0", "Kanjium (accent tonal), mifunetoshiro", ("ja",)),
    Source("jlpt", "https://raw.githubusercontent.com/elzup/jlpt-word-list/master/out/all.csv", "jlpt_words.csv",
           "CC BY", "Listes JLPT de Jonathan Waller (tanos.co.uk), mises en forme par elzup/jlpt-word-list",
           ("ja",)),
    Source("hsk", "https://raw.githubusercontent.com/drkameleon/complete-hsk-vocabulary/main/complete.min.json",
           "hsk_complete.json", "MIT", "complete-hsk-vocabulary, Yanis Zafirópulos (drkameleon)", ("zh",)),
]
TATOEBA_LANGS = {"ja": "jpn", "zh": "cmn", "ko": "kor", "vi": "vie", "th": "tha"}
for _lang, _code in TATOEBA_LANGS.items():
    SOURCES.append(Source(f"tatoeba_{_code}", f"{TATOEBA}/{_code}/{_code}_sentences.tsv.bz2",
                          f"tatoeba_{_code}.tsv.bz2", "CC BY 2.0 FR", "Tatoeba (tatoeba.org)", (_lang,)))
    for _target in ("fra", "eng"):
        SOURCES.append(Source(f"tatoeba_{_code}_{_target}", f"{TATOEBA}/{_code}/{_code}-{_target}_links.tsv.bz2",
                              f"tatoeba_{_code}-{_target}.tsv.bz2", "CC BY 2.0 FR", "Tatoeba (tatoeba.org)",
                              (_lang,)))
for _code in ("fra", "eng"):
    SOURCES.append(Source(f"tatoeba_{_code}", f"{TATOEBA}/{_code}/{_code}_sentences.tsv.bz2",
                          f"tatoeba_{_code}.tsv.bz2", "CC BY 2.0 FR", "Tatoeba (tatoeba.org)", ()))


def path(key: str, root: Path = SOURCES_DIR) -> Path:
    return root / next(s.file for s in SOURCES if s.key == key)


def download(source: Source, root: Path = SOURCES_DIR) -> Path:
    """Télécharge une source dans un fichier temporaire, puis la renomme : un fichier présent est complet."""
    target = root / source.file
    if target.is_file():
        return target
    root.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    if not source.url.startswith(("http://", "https://")):
        raise ValueError(f"adresse refusée : {source.url}")
    request = urllib.request.Request(source.url, headers={"User-Agent": USER_AGENT})  # noqa: S310 — vérifiée ci-dessus
    with urllib.request.urlopen(request, timeout=120) as response, open(partial, "wb") as out:  # noqa: S310
        shutil.copyfileobj(response, out, 1 << 20)
    partial.replace(target)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sources ouvertes du dictionnaire Æther")
    parser.add_argument("--liste", action="store_true", help="affiche les sources, sans rien télécharger")
    args = parser.parse_args(argv)
    for source in SOURCES:
        here = (SOURCES_DIR / source.file).is_file()
        if args.liste:
            print(f"{'ok ' if here else '-- '} {source.key:20} {source.licence:28} {source.url}")
            continue
        if not here:
            print(f"téléchargement de {source.key}…", flush=True)
            download(source)
    return 0


if __name__ == "__main__":
    sys.exit(main())
