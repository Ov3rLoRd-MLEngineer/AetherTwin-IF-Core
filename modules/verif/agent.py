"""Réponses vérifiées plutôt qu'inventées (point 9 de PROJECT_STATUS) : des outils qui comptent, cherchent et
citent au lieu de laisser le modèle estimer.

  * verif_grep        : recherche exacte dans les fichiers (dépôt, notes), avec le compte exact et chaque ligne citée ;
  * verif_count       : compte exact dans un texte (caractères, mots, lignes, occurrences) ;
  * verif_python_api  : fonctions réellement présentes dans une bibliothèque Python installée, avec leur signature ;
  * verif_lua_api     : API Lua du jeu documentée par le jeu installé lui-même (Blizzard_APIDocumentationGenerated) ;
  * verif_edge_values : valeurs limites à essayer avant de déclarer un code juste (NaN, vide, très grand…) ;
  * verif_game_ref    : base de référence du jeu installé (sorts, objets, hauts faits, monnaies), noms français
                        des tables du jeu et noms anglais de SimulationCraft, reliés par numéro ;
  * verif_lexicon     : lexique français/anglais des sorts et de l'équipement ;
  * verif_rotation    : priorités d'une spécialisation d'après la liste d'actions par défaut de SimulationCraft.

Les outils ne lèvent jamais : erreur → {"ok": False, "error": …}. Lecture seule partout.
"""

from __future__ import annotations

import fnmatch
import importlib
import importlib.metadata
import inspect
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "modules" / "gaming_hud" / "app"
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", "cache"}
MAX_FILE = 2 * 1024 * 1024
MAX_FILES = 20000


def roots() -> list[Path]:
    """Dossiers où chercher : le dépôt, plus ceux de AETHERTWIN_VERIF_ROOTS (séparés par « ; »)."""
    extra = [Path(p) for p in os.environ.get("AETHERTWIN_VERIF_ROOTS", "").split(os.pathsep) if p.strip()]
    return [REPO_ROOT.resolve(), *(p.resolve() for p in extra if p.is_dir())]


def _inside(path: Path, allowed: list[Path]) -> bool:
    return any(path == r or r in path.parents for r in allowed)


def grep(
    pattern: str,
    path: str = "",
    regex: bool = False,
    ignore_case: bool = False,
    glob: str = "",
    max_results: int = 50,
    allowed: list[Path] | None = None,
) -> dict[str, Any]:
    allowed = allowed or roots()
    base = (
        (allowed[0] / path).resolve() if path and not Path(path).is_absolute() else Path(path or allowed[0]).resolve()
    )
    if not _inside(base, allowed):
        raise PermissionError(f"hors des dossiers autorisés : {base}")
    if not pattern:
        raise ValueError("motif vide")
    flags = re.IGNORECASE if ignore_case else 0
    rx = re.compile(pattern if regex else re.escape(pattern), flags)
    files = [base] if base.is_file() else []
    if base.is_dir():
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                if not glob or fnmatch.fnmatch(name, glob):
                    files.append(Path(dirpath) / name)
            if len(files) > MAX_FILES:
                break
    hits, total, matched_files, scanned = [], 0, 0, 0
    for f in files[:MAX_FILES]:
        try:
            if f.stat().st_size > MAX_FILE:
                continue
            data = f.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:4096]:
            continue
        scanned += 1
        found_here = 0
        for no, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            n = len(rx.findall(line))
            if n:
                total += n
                found_here += 1
                if len(hits) < max(1, min(int(max_results), 500)):
                    hits.append(
                        {
                            "file": str(f.relative_to(allowed[0])) if _inside(f, allowed[:1]) else str(f),
                            "line": no,
                            "count": n,
                            "text": line.strip()[:300],
                        }
                    )
        matched_files += bool(found_here)
    return {
        "pattern": pattern,
        "occurrences": total,
        "files_with_match": matched_files,
        "files_scanned": scanned,
        "shown": len(hits),
        "hits": hits,
    }


def count(text: str, needle: str = "", regex: bool = False, ignore_case: bool = False) -> dict[str, Any]:
    out = {
        "characters": len(text),
        "characters_without_spaces": len(re.sub(r"\s", "", text)),
        "words": len(re.findall(r"\w+(?:['’-]\w+)*", text)),
        "lines": len(text.splitlines()),
        "letters": sum(ch.isalpha() for ch in text),
        "digits": sum(ch.isdigit() for ch in text),
    }
    if needle:
        rx = re.compile(needle if regex else re.escape(needle), re.IGNORECASE if ignore_case else 0)
        out["occurrences"] = len(rx.findall(text))
    return out


def _describe(obj: Any) -> dict[str, Any]:
    kind = (
        "module"
        if inspect.ismodule(obj)
        else "class"
        if inspect.isclass(obj)
        else "function"
        if callable(obj)
        else type(obj).__name__
    )
    entry: dict[str, Any] = {"kind": kind}
    if callable(obj):
        try:
            entry["signature"] = str(inspect.signature(obj))
        except (TypeError, ValueError):
            entry["signature"] = "(signature non lisible : fonction en C)"
    doc = inspect.getdoc(obj) or ""
    if doc:
        entry["doc"] = doc.split("\n\n")[0][:400]
    return entry


def python_api(name: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z_][\w]*(\.[A-Za-z_][\w]*)*", name or ""):
        raise ValueError("nom attendu : module ou module.objet (ex. json.dumps)")
    parts = name.split(".")
    obj, module_name = None, ""
    for i in range(len(parts), 0, -1):
        try:
            obj = importlib.import_module(".".join(parts[:i]))
            module_name = ".".join(parts[:i])
            rest = parts[i:]
            break
        except ImportError:
            continue
    if obj is None:
        return {"exists": False, "name": name, "note": "aucun module de ce nom n'est installé"}
    for attr in rest:
        if not hasattr(obj, attr):
            near = sorted(a for a in dir(obj) if not a.startswith("_") and attr.lower()[:4] in a.lower())[:15]
            return {"exists": False, "name": name, "missing": attr, "similar": near}
        obj = getattr(obj, attr)
    top = module_name.split(".")[0]
    try:
        version = importlib.metadata.version(top)
    except importlib.metadata.PackageNotFoundError:
        version = "bibliothèque standard" if top in sys.stdlib_module_names else "?"
    out = {"exists": True, "name": name, "version": version, "python": sys.version.split()[0], **_describe(obj)}
    if inspect.ismodule(obj) or inspect.isclass(obj):
        members = {}
        for attr in sorted(dir(obj)):
            if attr.startswith("_") or len(members) >= 200:
                continue
            try:
                members[attr] = _describe(getattr(obj, attr)).get("signature", "")
            except Exception:  # noqa: BLE001 (attribut paresseux qui échoue à la lecture)
                members[attr] = "?"
        out["members"] = members
    return out


EDGE_VALUES = {
    "number": [
        "0",
        "-0.0",
        "1",
        "-1",
        "0.1 + 0.2",
        "1e308 * 10 (inf)",
        "-inf",
        "nan",
        "2**53 + 1",
        "très grand entier",
        "arrondi de 2.5 et 3.5 (Python arrondit au pair)",
        "division par zéro",
    ],
    "text": [
        '""',
        '" " (espace seul)',
        "texte très long (100 000 caractères)",
        "accents « éàç »",
        "émoji 🙂",
        "retours à la ligne \\r\\n",
        "guillemets ' et \"",
        "caractère nul \\0",
        "nom avec tiret ou apostrophe",
    ],
    "collection": [
        "liste vide",
        "un seul élément",
        "doublons",
        "éléments non triés",
        "None dans la liste",
        "très grande liste",
        "dictionnaire avec clés numériques et textes mélangées",
    ],
    "lua": [
        "nil",
        "table vide {}",
        "tableau avec trou {1, nil, 3}",
        "nombre comme clé de chaîne ('1' ~= 1)",
        "secret value (Retail 12) : valeur non lisible en combat",
        "chaîne de couleur |cff...|r",
        "objet sans lien (GetItemInfo pas encore chargé : nil au premier appel)",
    ],
    "date": ["29 février", "changement d'heure", "fuseau horaire différent", "date avant 1970", "an 2038"],
}


def _spec(name: str, description: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": props, "required": required},
        },
    }


TOOL_SPECS: list[dict[str, Any]] = [
    _spec(
        "verif_grep",
        "Recherche EXACTE dans les fichiers texte (dépôt AetherTwin et dossiers autorisés) : rend le "
        "nombre exact d'occurrences et chaque ligne trouvée avec son fichier et son numéro. À utiliser au lieu "
        "d'estimer un compte ou de citer de mémoire.",
        {
            "pattern": {"type": "string", "description": "Texte cherché (ou expression régulière si regex)."},
            "path": {"type": "string", "description": "Dossier ou fichier, relatif au dépôt (défaut : tout le dépôt)."},
            "regex": {"type": "boolean"},
            "ignore_case": {"type": "boolean"},
            "glob": {"type": "string", "description": "Filtre de noms de fichiers, ex. *.lua"},
            "max_results": {
                "type": "number",
                "description": "Lignes montrées (50 par défaut) ; le compte reste total.",
            },
        },
        ["pattern"],
    ),
    _spec(
        "verif_count",
        "Compte EXACT dans un texte : caractères, sans espaces, mots, lignes, lettres, chiffres, et "
        "occurrences d'un texte ou d'une expression. À utiliser au lieu de compter de tête.",
        {
            "text": {"type": "string"},
            "needle": {"type": "string"},
            "regex": {"type": "boolean"},
            "ignore_case": {"type": "boolean"},
        },
        ["text"],
    ),
    _spec(
        "verif_python_api",
        "Vérifie qu'une fonction, classe ou module Python existe VRAIMENT dans l'environnement "
        "installé, avec sa signature et sa version (ex. « json.dumps », « pygame.Rect », « numpy »). Si elle "
        "n'existe pas : noms proches réels.",
        {"name": {"type": "string"}},
        ["name"],
    ),
    _spec(
        "verif_lua_api",
        "API Lua de World of Warcraft documentée par le JEU INSTALLÉ (Blizzard_APIDocumentation"
        "Generated) : fonctions avec arguments et retours, événements avec leurs données, tables. Correspondance "
        "exacte d'abord. Ce qui n'y figure pas n'est pas prouvé : le dire plutôt que d'inventer.",
        {
            "query": {"type": "string", "description": "Nom ou partie du nom, ex. GetQuestObjectives, UNIT_HEALTH."},
            "kind": {"type": "string", "enum": ["all", "functions", "events", "tables"]},
            "game": {
                "type": "string",
                "description": "Dossier de version : _retail_ (défaut : celui de WoW "
                "Assistant), _classic_, _classic_era_, _anniversary_…",
            },
            "limit": {"type": "number"},
        },
        ["query"],
    ),
    _spec(
        "verif_edge_values",
        "Valeurs limites à essayer avant de déclarer un code juste (nombres, textes, collections, Lua, dates).",
        {"kind": {"type": "string", "enum": ["all", *EDGE_VALUES]}},
        [],
    ),
    _spec(
        "verif_game_ref",
        "Base de référence du JEU INSTALLÉ : sorts et effets, objets, hauts faits, monnaies. Nom français tiré "
        "des tables du jeu (version exacte), nom anglais de SimulationCraft pour les sorts et l'équipement, "
        "numéro. Un numéro cherche directement. Les titres de quêtes n'y sont pas (base d'Aether Quest).",
        {
            "kind": {"type": "string", "enum": ["spell", "item", "achievement", "currency"]},
            "query": {"type": "string", "description": "Nom (français ou anglais, sans souci des accents) ou numéro."},
            "game": {"type": "string", "description": "Dossier de version, défaut : celui de WoW Assistant."},
            "limit": {"type": "number"},
        },
        ["kind", "query"],
    ),
    _spec(
        "verif_lexicon",
        "Lexique français/anglais vérifié : un nom de sort ou d'équipement dans l'autre langue, avec les "
        "numéros. Pour traduire un guide anglais ou répondre avec les noms du client français.",
        {"term": {"type": "string"}, "game": {"type": "string"}, "limit": {"type": "number"}},
        ["term"],
    ),
    _spec(
        "verif_rotation",
        "Priorités d'une spécialisation d'après la liste d'actions par défaut de SimulationCraft (GPL), "
        "chaque action reliée à son sort (numéro, nom anglais, nom français du jeu installé), avec ses "
        "conditions et les commentaires des auteurs. À citer ; ne pas inventer de rotation sans elle.",
        {
            "class": {"type": "string", "description": "Classe, en français ou en anglais (ex. mage, chaman)."},
            "spec": {"type": "string", "description": "Spécialisation (ex. givre, frost, maîtrise des bêtes)."},
            "list": {"type": "string", "description": "Une seule liste (ex. cds, aoe) ; défaut : toutes."},
            "game": {"type": "string"},
        },
        ["class", "spec"],
    ),
]


def _game_path(game: str = "") -> str:
    """Dossier de version du jeu : celui choisi dans WoW Assistant, ou un frère (`_classic_era_`…)."""
    if str(APP_DIR) not in sys.path:
        sys.path.insert(0, str(APP_DIR))
    from config import WoWConfig

    game_path = WoWConfig.WOW_PATH
    try:  # le dossier choisi dans WoW Assistant (Réglages > Jeu) passe avant la détection automatique
        saved = json.loads((APP_DIR / "settings.json").read_text(encoding="utf-8")).get("game", {}).get("path")
        game_path = WoWConfig.normalize_path(saved) or game_path
    except (OSError, ValueError, AttributeError):
        pass
    if game:
        if not re.fullmatch(r"_[a-z_]+_", game):
            raise ValueError("dossier de version attendu, ex. _retail_ ou _classic_era_")
        game_path = os.path.join(os.path.dirname(os.path.normpath(game_path)), game)
    if not os.path.isdir(game_path):
        raise FileNotFoundError(f"version du jeu introuvable : {game_path}")
    return game_path


def lua_api(query: str, kind: str = "all", game: str = "", limit: int = 20) -> dict[str, Any]:
    game_path = _game_path(game)
    import api_docs

    index = api_docs.index_for(game_path)
    hits = api_docs.search(index, query, kind if kind in ("functions", "events", "tables") else "all", limit)
    return {
        "game": index.get("version"),
        "flavor": index.get("flavor"),
        "source": index.get("source"),
        "found": len(hits),
        "results": hits,
        "note": ""
        if hits
        else (
            "absent de la documentation générée par le jeu. Les anciennes fonctions globales (surtout en "
            "Classic) n'y figurent pas toujours : ne pas l'affirmer sans autre preuve (code de "
            "l'interface de Blizzard, essai en jeu ou dans WowDevSandbox)."
        ),
    }


_REFERENCES: dict[str, Any] = {}


def _reference(game: str = "") -> Any:
    game_path = _game_path(game)
    import game_reference

    if game_path not in _REFERENCES:  # les noms restent en mémoire : la deuxième question est immédiate
        _REFERENCES[game_path] = game_reference.Reference(game_path)
    return _REFERENCES[game_path]


def game_ref(kind: str, query: str, game: str = "", limit: int = 20) -> dict[str, Any]:
    ref = _reference(game)
    res = ref.search(kind, query, limit)
    return {"game": ref.version, "flavor": ref.flavor, **res}


def lexicon(term: str, game: str = "", limit: int = 10) -> dict[str, Any]:
    ref = _reference(game)
    return {"game": ref.version, **ref.translate(term, limit)}


def rotation(cls: str, spec: str, list_name: str = "", game: str = "") -> dict[str, Any]:
    _game_path(game)
    import simc_data

    class_file = simc_data.class_token(cls)
    rot = simc_data.rotation(class_file, simc_data.spec_token(spec))
    ref = _reference(game)
    build, english, _meta = simc_data.english_names("spell")
    simc_data.annotate(rot["lists"], english, ref.names("spell"))
    lists = rot["lists"]
    if list_name:
        if list_name not in lists:
            raise ValueError(f"liste inconnue : {list_name} (listes : {', '.join(lists)})")
        lists = {list_name: lists[list_name]}
    src = rot["source"]
    return {
        "file": rot["file"],
        "order": list(rot["lists"]),
        "lists": lists,
        "source": f"SimulationCraft (GPL-3.0), {src.get('url', '')}",
        "stale": bool(src.get("stale")),
        "game": ref.version,
        "spell_data_build": build,
        "note": "Liste d'actions par défaut de SimulationCraft : priorités pour la simulation, conditions écrites "
        "dans sa syntaxe (talent.x, buff.y.up, active_enemies…). Elle suppose les talents de la simulation : "
        "le dire si le personnage en a d'autres. Citer la source.",
    }


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    args = args if isinstance(args, dict) else {}
    try:
        if name == "verif_grep":
            return {
                "ok": True,
                **grep(
                    str(args["pattern"]),
                    str(args.get("path") or ""),
                    bool(args.get("regex")),
                    bool(args.get("ignore_case")),
                    str(args.get("glob") or ""),
                    int(args.get("max_results") or 50),
                ),
            }
        if name == "verif_count":
            return {
                "ok": True,
                **count(
                    str(args["text"]),
                    str(args.get("needle") or ""),
                    bool(args.get("regex")),
                    bool(args.get("ignore_case")),
                ),
            }
        if name == "verif_python_api":
            return {"ok": True, **python_api(str(args["name"]))}
        if name == "verif_lua_api":
            return {
                "ok": True,
                **lua_api(
                    str(args["query"]),
                    str(args.get("kind") or "all"),
                    str(args.get("game") or ""),
                    int(args.get("limit") or 20),
                ),
            }
        if name == "verif_edge_values":
            kind = str(args.get("kind") or "all")
            return {"ok": True, "values": EDGE_VALUES if kind == "all" else {kind: EDGE_VALUES[kind]}}
        if name == "verif_game_ref":
            return {
                "ok": True,
                **game_ref(
                    str(args["kind"]),
                    str(args["query"]),
                    str(args.get("game") or ""),
                    int(args.get("limit") or 20),
                ),
            }
        if name == "verif_lexicon":
            return {
                "ok": True,
                **lexicon(str(args["term"]), str(args.get("game") or ""), int(args.get("limit") or 10)),
            }
        if name == "verif_rotation":
            return {
                "ok": True,
                **rotation(
                    str(args["class"]),
                    str(args["spec"]),
                    str(args.get("list") or ""),
                    str(args.get("game") or ""),
                ),
            }
        return {"ok": False, "error": f"outil inconnu : {name}"}
    except Exception as e:  # les outils ne lèvent jamais
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
