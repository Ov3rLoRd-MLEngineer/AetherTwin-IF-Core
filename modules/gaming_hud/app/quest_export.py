"""
« Préparer mes données de quêtes » : fichier anonymisé de la base apprise d'Aether Quest, à relire avant tout envoi.

Lit AetherQuestDB (SavedVariables de chaque compte et de chaque version du jeu, lecture seule) et n'en garde que
ce que le jeu a montré : quêtes (numéro, titre, niveau), donneurs et destinataires (PNJ, carte, position), objectifs
(texte, cible, positions). Liste blanche champ par champ, comme `Q.ExportLearned` dans l'addon :
  * rien d'un paquet de données (bases GPL locales) : toute table marquée `pack` est ignorée ;
  * ni nom de compte, ni personnage, ni royaume, ni chemin : les noms des dossiers de personnages et de royaumes
    sont cherchés dans chaque texte gardé, et un texte qui en contient un est retiré ;
  * positions arrondies au dixième de pourcent de carte.

Le fichier est écrit sur le PC, montré au joueur (dossier ouvert), et n'est envoyé par personne d'autre que lui,
par le formulaire « Données de quêtes » des Issues GitHub, sous licence Apache-2.0.
"""

import glob
import json
import os
import re
import time

import gameversion
from lua_parser import LuaParseError, parse_lua_file
from snapcache import version_label

FORMAT = "aetherquest-contribution/1"
LICENSE = "Apache-2.0"
MAX_SPOTS = 12
MAX_TEXT = 200
HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT_DIR = os.path.join(HERE, "exports")
_CODES = re.compile(r"\|c[0-9a-fA-F]{8}|\|r|\|T[^|]*\|t|\|A[^|]*\|a|\|H[^|]*\|h|\|h")


def _text(v, banned):
    if not isinstance(v, str):
        return None
    v = " ".join(_CODES.sub("", v).split())[:MAX_TEXT]
    if not v:
        return None
    low = v.lower()
    if any(b in low for b in banned):
        return None
    return v


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _items(t):
    """Paires (clé, valeur) d'une table Lua lue (dict ou liste)."""
    if isinstance(t, dict):
        return list(t.items())
    if isinstance(t, list):
        return list(enumerate(t, 1))
    return []


def _from_pack(t):
    return isinstance(t, dict) and t.get("pack") is True


def _spot(s, banned):
    if not isinstance(s, dict) or _from_pack(s):
        return None
    m, x, y = _num(s.get("map")), _num(s.get("x")), _num(s.get("y"))
    if m is None or x is None or y is None:
        return None
    out = {"map": int(m), "x": round(float(x), 1), "y": round(float(y), 1)}
    if _num(s.get("npc")) is not None:
        out["npc"] = int(s["npc"])
    name = _text(s.get("name"), banned)
    if name:
        out["name"] = name
    return out


def _quest(q, banned):
    """Copie d'une quête apprise par liste blanche, ou None."""
    if not isinstance(q, dict) or _from_pack(q):
        return None
    e = {}
    title = _text(q.get("t"), banned)
    if title:
        e["t"] = title
    if _num(q.get("lvl")) is not None:
        e["lvl"] = int(q["lvl"])
    for key in ("giver", "ender"):
        s = _spot(q.get(key), banned)
        if s:
            e[key] = s
    objs = {}
    for i, o in _items(q.get("obj")):
        if not isinstance(i, int) or not isinstance(o, dict) or _from_pack(o):
            continue
        spots = [s for s in (_spot(v, banned) for _, v in _items(o.get("spots"))) if s][:MAX_SPOTS]
        entry = {k: v for k, v in (("text", _text(o.get("text"), banned)), ("mob", _text(o.get("mob"), banned))) if v}
        if spots:
            entry["spots"] = spots
        if entry:
            objs[str(i)] = entry
    if objs:
        e["obj"] = objs
    return e or None


def _merge(a, b):
    """Deux comptes ont vu la même quête : on garde les champs de l'un, complétés par l'autre."""
    if not a:
        return b
    out = dict(a)
    for k, v in b.items():
        if k not in out:
            out[k] = v
    objs = {**b.get("obj", {}), **a.get("obj", {})}
    for i, o in b.get("obj", {}).items():
        mine = objs[i]
        if mine is not o:
            seen = {(s["map"], s["x"], s["y"]) for s in mine.get("spots", [])}
            extra = [s for s in o.get("spots", []) if (s["map"], s["x"], s["y"]) not in seen]
            if extra:
                mine = {**mine, "spots": (mine.get("spots", []) + extra)[:MAX_SPOTS]}
                objs[i] = mine
    if objs:
        out["obj"] = objs
    return out


def private_names(game_dir):
    """Noms des dossiers de comptes, royaumes et personnages (WTF/Account/<compte>/<royaume>/<perso>), en minuscules."""
    names = set()
    account_root = os.path.join(game_dir, "WTF", "Account")
    for account in glob.glob(os.path.join(account_root, "*")):
        if not os.path.isdir(account):
            continue
        names.add(os.path.basename(account))
        for realm in glob.glob(os.path.join(account, "*")):
            if os.path.isdir(realm) and os.path.basename(realm) != "SavedVariables":
                names.add(os.path.basename(realm))
                names.update(os.path.basename(c) for c in glob.glob(os.path.join(realm, "*")) if os.path.isdir(c))
    return {n.lower() for n in names if len(n) >= 3}


def collect(game_dirs):
    """{flavor: {"version": "Retail", "patch": "12.1.5", "quests": {id: {...}}}} pour chaque version du jeu."""
    games = {}
    for game_dir in game_dirs:
        banned = private_names(game_dir)
        files = glob.glob(os.path.join(game_dir, "WTF", "Account", "*", "SavedVariables", "AetherQuest.lua"))
        for path in sorted(files):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    db = parse_lua_file(f.read()).get("AetherQuestDB")
            except (OSError, ValueError, IndexError, LuaParseError):
                continue
            questdb = db.get("questdb") if isinstance(db, dict) else None
            for flavor, store in _items(questdb):
                if not isinstance(flavor, str) or not isinstance(store, dict) or _from_pack(store):
                    continue
                game = games.setdefault(
                    flavor,
                    {
                        "version": version_label(os.path.basename(os.path.normpath(game_dir)).lower()),
                        "patch": gameversion.patch_for(game_dir),
                        "quests": {},
                    },
                )
                for qid, q in _items(store.get("quests")):
                    if isinstance(qid, int) and qid > 0:
                        e = _quest(q, banned)
                        if e:
                            game["quests"][str(qid)] = _merge(game["quests"].get(str(qid)), e)
    return games


def build(game_dirs, app_version="?"):
    """Contenu complet du fichier (dict prêt pour JSON)."""
    return {
        "format": FORMAT,
        "license": LICENSE,
        "source": "appris en jeu (Aether Quest)",
        "app": app_version,
        "games": collect(game_dirs),
    }


def summary(data):
    """Résumé court pour l'appli : « 152 quêtes (Retail 120, Classic Era 32) »."""
    games = data.get("games", {})
    total = sum(len(g["quests"]) for g in games.values())
    parts = ", ".join(f"{g['version'] or f} {len(g['quests'])}" for f, g in sorted(games.items()) if g["quests"])
    return f"{total} quête(s)" + (f" ({parts})" if parts else "")


def write(game_dirs, out_dir=EXPORT_DIR, app_version="?"):
    """Écrit le fichier ; renvoie (chemin, données). Rien n'est envoyé."""
    import atomic_io

    data = build(game_dirs, app_version)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, time.strftime("donnees_quetes_%Y%m%d_%H%M%S.json"))
    atomic_io.write_atomic(path, json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    return path, data


def game_dirs_of(addon_roots):
    """Dossiers des versions du jeu (_retail_…) d'après leurs dossiers Interface/AddOns."""
    return [os.path.dirname(os.path.dirname(os.path.normpath(r))) for r in addon_roots]
