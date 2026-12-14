"""
Documentation de l'API Lua livrée par le jeu lui-même (Blizzard_APIDocumentationGenerated), lue dans les fichiers
du jeu installé (lecture seule, stockage CASC) : la seule source fiable des fonctions qui existent vraiment dans
CETTE version. Sert à répondre et à écrire du code d'addon sans fonction inventée.

Les fichiers sont trouvés par la liste communautaire wow-listfile (déjà en cache pour la vue 3D) puis lus par
`casc_local`. Un index (fonctions, événements, tables) est gardé par numéro de version dans
`cache/api_docs/<version>.json` : la première lecture prend quelques secondes à quelques minutes, les suivantes
sont immédiates. Rien n'est redistribué : l'index reste sur le PC du joueur.
"""

import json
import os
import re

import gameversion
from lua_parser import LuaParseError, parse_lua_file

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "api_docs")
FOLDER = "interface/addons/blizzard_apidocumentationgenerated/"
LISTFILE = os.path.join(HERE, "cache", "aetherwow3d", "listfile", "community-listfile.csv")


def _list(t):
    if isinstance(t, dict):
        return [t[k] for k in sorted(k for k in t if isinstance(k, int))]
    return t if isinstance(t, list) else []


def _params(t):
    out = []
    for p in _list(t):
        if isinstance(p, dict) and p.get("Name"):
            entry = {"name": p["Name"], "type": p.get("Type", "?")}
            if p.get("Nilable"):
                entry["nilable"] = True
            if p.get("Default") is not None:
                entry["default"] = p["Default"]
            if p.get("InnerType"):
                entry["inner"] = p["InnerType"]
            out.append(entry)
    return out


def parse_doc(text, path=""):
    """Un fichier de documentation → {"system", "namespace", "functions", "events", "tables"}."""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        doc = parse_lua_file("X = " + text[start : end + 1] + "\n").get("X")
    except (LuaParseError, ValueError, IndexError):
        return None
    if not isinstance(doc, dict):
        return None
    ns = doc.get("Namespace") or ""
    file = path.rsplit("/", 1)[-1]
    functions = [
        {
            "name": (ns + "." if ns else "") + f["Name"],
            "args": _params(f.get("Arguments")),
            "returns": _params(f.get("Returns")),
            "file": file,
        }
        for f in _list(doc.get("Functions"))
        if isinstance(f, dict) and f.get("Name")
    ]
    events = [
        {"name": e.get("LiteralName") or e["Name"], "payload": _params(e.get("Payload")), "file": file}
        for e in _list(doc.get("Events"))
        if isinstance(e, dict) and e.get("Name")
    ]
    tables = [
        {"name": t["Name"], "kind": t.get("Type", ""), "fields": _params(t.get("Fields")), "file": file}
        for t in _list(doc.get("Tables"))
        if isinstance(t, dict) and t.get("Name")
    ]
    return {"system": doc.get("Name", ""), "namespace": ns, "functions": functions, "events": events, "tables": tables}


def build_index(read_file, paths):
    """Index de tous les fichiers lisibles ; `read_file(chemin)` rend les octets ou lève."""
    index = {"functions": [], "events": [], "tables": [], "files": 0, "unreadable": 0}
    for path in sorted(paths):
        try:
            doc = parse_doc(read_file(path).decode("utf-8", "replace"), path)
        except Exception:  # noqa: BLE001 (fichier absent de cette version, chiffré…)
            doc = None
        if doc is None:
            index["unreadable"] += 1
            continue
        index["files"] += 1
        for key in ("functions", "events", "tables"):
            index[key] += doc[key]
    return index


def signature(f):
    args = ", ".join(a["name"] + ("?" if a.get("nilable") else "") for a in f.get("args", []))
    rets = ", ".join(r["name"] for r in f.get("returns", []))
    return f"{f['name']}({args})" + (f" -> {rets}" if rets else "")


def search(index, query, kind="all", limit=20):
    """Correspondance exacte d'abord, puis contenant le texte (sans casse)."""
    q = (query or "").strip().lower()
    hits = []
    for key in ("functions", "events", "tables") if kind == "all" else (kind,):
        for item in index.get(key, []):
            name = item["name"].lower()
            short = name.rsplit(".", 1)[-1]
            if q and (q == name or q == short):
                hits.append((0, key, item))
            elif q and q in name:
                hits.append((1, key, item))
    hits.sort(key=lambda h: (h[0], h[2]["name"]))
    out = []
    for _, key, item in hits[: max(1, min(int(limit), 100))]:
        entry = {"kind": key[:-1], **item}
        if key == "functions":
            entry["signature"] = signature(item)
        out.append(entry)
    return out


def _product(game_path):
    folder = os.path.basename(os.path.normpath(game_path or "")).lower()
    return gameversion.FOLDER_PRODUCTS.get(folder) or folder.strip("_") or "wow"


def index_for(game_path, listfile_path=LISTFILE, cache_dir=CACHE, casc_factory=None):
    """Index de la version du jeu de `game_path` (dossier _retail_…), depuis le cache ou construit une fois."""
    info = gameversion.build_info(game_path)
    version = info.get("version") or "inconnue"
    path = os.path.join(cache_dir, re.sub(r"[^\w.-]", "_", f"{_product(game_path)}_{version}") + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        pass
    if not os.path.isfile(listfile_path):
        raise FileNotFoundError("liste wow-listfile absente : ouvrez une fois la vue 3D de WoW Assistant")
    from aetherwow3d.listfile import Listfile

    files = Listfile(listfile_path).under(FOLDER)
    if casc_factory is None:
        from casc_local import LocalCasc

        def casc_factory(root, product):
            return LocalCasc(root, product)

    casc = casc_factory(os.path.dirname(os.path.normpath(game_path)), _product(game_path))
    index = build_index(lambda p: casc.get(files[p]), files)
    index.update(
        {"version": version, "flavor": info.get("flavor", ""), "source": "fichiers du jeu installé : " + FOLDER}
    )
    if index["files"]:
        os.makedirs(cache_dir, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False)
        os.replace(tmp, path)
    return index
