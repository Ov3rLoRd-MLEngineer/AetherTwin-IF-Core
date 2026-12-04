"""Paquets de données d'Aether Quest, générés sur VOTRE PC à partir d'une base de données d'émulateur libre.

    python scripts\\aetherquest_data.py --dump chemin\\ClassicDB.sql --flavor classic --flavor forever
    python scripts\\aetherquest_data.py --dump world.sql --flavor tbc --locale frFR --source "cMaNGOS tbc-db"

Le script lit un ou plusieurs vidages MySQL (CREATE TABLE + INSERT) d'une base « world » de cMaNGOS (classic-db,
tbc-db…), d'AzerothCore ou de SkyFire 5.4.8 (Mists of Pandaria), et écrit l'addon `AetherQuest_Data` (dossier
ignoré par git) :

- `AetherQuest_Data.toc` : dépend d'Aether Quest, liste les fichiers de données présents ;
- `<version>.lua` : un paquet « monde » (NS.QuestData.RegisterWorld : donneurs, destinataires, zones d'objectifs,
  niveau, faction, race, classe, quête précédente) et des parcours par zone (NS.Guides.Register), marqués
  « généré, à vérifier ».

Ces bases sont sous licence GPL : leur contenu n'entre JAMAIS dans le dépôt (Apache-2.0). Le script et les tests
n'embarquent aucune donnée de jeu ; c'est à vous de fournir le vidage, et le résultat reste sur votre machine.

Les noms de tables et de colonnes des deux familles sont reconnus :

- quêtes : quest_template (cMaNGOS : entry, Title… ; AzerothCore : ID, LogTitle… + quest_template_addon ;
  SkyFire : Id, Level… + quest_objective, une ligne par objectif) ;
- donneurs / rendus : creature_questrelation / creature_involvedrelation (cMaNGOS),
  creature_queststarter / creature_questender (AzerothCore), et leurs équivalents gameobject_… (coffres, plantes…) ;
- apparitions : creature (id ou id1), gameobject ;
- noms traduits : locales_quest, locales_creature (cMaNGOS) ; quest_template_locale,
  creature_template_locale (AzerothCore).
"""
from __future__ import annotations

import argparse
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "modules" / "gaming_hud" / "addon" / "AetherQuest_Data"
INTERFACES = "11509, 20506, 50504, 120107, 120105, 120100, 120007, 16001"

LOCALES = {"koKR": 1, "frFR": 2, "deDE": 3, "zhCN": 4, "zhTW": 5, "esES": 6, "esMX": 7, "ruRU": 8}
ALLIANCE_RACES = (1, 3, 4, 7, 11, 22, 25)       # humain, nain, elfe de la nuit, gnome, draeneï, worgen, pandaren
HORDE_RACES = (2, 5, 6, 8, 9, 10, 26)           # orc, mort-vivant, tauren, troll, gobelin, elfe de sang, pandaren
ALLIANCE_MASK = sum(1 << (r - 1) for r in ALLIANCE_RACES)
HORDE_MASK = sum(1 << (r - 1) for r in HORDE_RACES)
SKIPPED_TYPES = {1, 41, 62, 81, 82, 83, 85, 88, 89}   # groupe, JcJ, raid, donjon, événement, légendaire, héroïque…
BAD_TITLE = re.compile(r"^\s*[<\[]|\bunused\b|deprecated|\bnyi\b|^\s*zz", re.I)
CLUSTER = 60.0                                  # mètres : apparitions regroupées en un point d'objectif
MAX_AREA = 12
MAX_SPAWNS = 3
SOURCE_DEFAULT = "une base d'émulateur"

TABLES = {
    "quest_template", "quest_template_addon", "creature_questrelation", "creature_queststarter",
    "creature_involvedrelation", "creature_questender", "gameobject_questrelation", "gameobject_queststarter",
    "gameobject_involvedrelation", "gameobject_questender", "creature", "gameobject", "creature_template",
    "gameobject_template", "locales_quest", "locales_creature", "locales_gameobject", "quest_template_locale",
    "creature_template_locale", "gameobject_template_locale", "creature_loot_template", "gameobject_loot_template",
    "quest_objective",
}
OBJECTIVE_NPC, OBJECTIVE_ITEM, OBJECTIVE_GO, OBJECTIVE_TALK = 0, 1, 2, 3   # quest_objective.type (SkyFire 5.4.8)

# Bases reconnues : le travail de leurs contributeurs est cité dans chaque paquet et affiché en jeu (/aq quetes).
CREDITS = {
    "cmangos": {"name": "cMaNGOS (classic-db, tbc-db)", "license": "GPL-3.0", "url": "https://github.com/cmangos"},
    "azerothcore": {"name": "AzerothCore", "license": "GPL-2.0",
                    "url": "https://github.com/azerothcore/azerothcore-wotlk"},
    "skyfire": {"name": "Project SkyFire 5.4.8", "license": "GPL-3.0",
                "url": "https://codeberg.org/ProjectSkyfire/database"},
}


# --------------------------------------------------------------------------- lecture du vidage SQL
TOKEN = re.compile(r"\s*(?:'((?:[^'\\]|\\.|'')*)'|(NULL)\b|(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)|([(),]))", re.S | re.I)
ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "Z": "\x1a"}


def _unescape(text: str) -> str:
    text = re.sub(r"\\(.)", lambda m: ESCAPES.get(m.group(1), m.group(1)), text, flags=re.S)
    return text.replace("''", "'")


def parse_values(text: str) -> list[list]:
    """`(1,'a',NULL),(2,'b''c',3.5)` → [[1, 'a', None], [2, "b'c", 3.5]]."""
    rows, row, pos = [], None, 0
    while pos < len(text):
        m = TOKEN.match(text, pos)
        if not m:
            break
        pos = m.end()
        string, null, number, punct = m.groups()
        if punct == "(":
            row = []
        elif punct == ")":
            if row is not None:
                rows.append(row)
            row = None
        elif punct == ",":
            continue
        elif row is not None:
            if string is not None:
                row.append(_unescape(string))
            elif null:
                row.append(None)
            else:
                row.append(float(number) if any(c in number for c in ".eE") else int(number))
    return rows


def _statements(path: Path):
    """Instructions SQL complètes (une même instruction peut tenir sur des milliers de lignes)."""
    buf, quoted = [], False
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not buf and not quoted:
                head = line.lstrip()
                if not head or head.startswith(("--", "/*", "#")):
                    continue
            buf.append(line)
            if re.sub(r"\\.", "", line).count("'") % 2:
                quoted = not quoted
            if not quoted and line.rstrip().endswith(";"):
                yield "".join(buf)
                buf = []
    if buf:
        yield "".join(buf)


CREATE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?(\w+)`?\s*\(", re.I)
INSERT = re.compile(r"(?:INSERT|REPLACE)\s+(?:IGNORE\s+)?INTO\s+`?(\w+)`?\s*(\(([^)]*)\))?\s*VALUES\s*", re.I)


def _create_columns(body: str) -> list[str]:
    """Colonnes d'un CREATE TABLE (une par ligne ou plusieurs sur la même), sans les clés ni les index."""
    out, depth, part = [], 0, []
    body = re.sub(r"'(?:[^'\\]|\\.|'')*'", "''", body)       # commentaires : ni virgules ni parenthèses
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(part))
            part = []
        else:
            part.append(ch)
    out.append("".join(part))
    names = []
    for item in out:
        m = re.match(r"\s*`(\w+)`", item)
        if m:
            names.append(m.group(1))
    return names


def read_dumps(paths: list[Path], tables: set[str] = TABLES) -> dict[str, list[dict]]:
    """{table: [ {colonne: valeur} ]} pour les tables utiles, tous fichiers confondus."""
    columns: dict[str, list[str]] = {}
    data: dict[str, list[dict]] = defaultdict(list)
    for path in paths:
        for stmt in _statements(path):
            m = CREATE.match(stmt.lstrip())
            if m:
                name = m.group(1).lower()
                if name in tables:
                    columns[name] = _create_columns(stmt[stmt.index("(", m.end() - 1) + 1:])
                continue
            m = INSERT.match(stmt.lstrip())
            if not m or m.group(1).lower() not in tables:
                continue
            name = m.group(1).lower()
            cols = re.findall(r"`?(\w+)`?", m.group(3)) if m.group(2) else columns.get(name)
            if not cols:
                continue
            for row in parse_values(stmt.lstrip()[m.end():]):
                data[name].append(dict(zip(cols, row, strict=False)))
    return data


def detect_family(data: dict[str, list[dict]]) -> str | None:
    """cmangos, azerothcore ou skyfire, d'après les tables et colonnes présentes."""
    if data.get("quest_objective"):
        return "skyfire"
    first = {k.lower() for k in (data.get("quest_template") or [{}])[0]}
    if "logtitle" in first or data.get("quest_template_addon"):
        return "azerothcore"
    if "entry" in first or data.get("creature_questrelation"):
        return "cmangos"
    return None


# --------------------------------------------------------------------------- modèle
def _get(row: dict, *names, default=None):
    lower = {k.lower(): v for k, v in row.items()}
    for name in names:
        value = lower.get(name.lower())
        if value is not None:
            return value
    return default


def _side_of_races(races: int) -> int | None:
    if not races:
        return None
    a, h = bool(races & ALLIANCE_MASK), bool(races & HORDE_MASK)
    return 1 if a and not h else 2 if h and not a else None


def _round(v: float) -> float:
    return round(float(v), 1)


def _cluster(points: list[tuple]) -> list[tuple]:
    """Apparitions regroupées par carré de CLUSTER mètres ; les groupes les plus fournis d'abord."""
    cells: dict[tuple, list] = defaultdict(list)
    for m, x, y in points:
        cells[(m, math.floor(x / CLUSTER), math.floor(y / CLUSTER))].append((x, y))
    groups = sorted(cells.items(), key=lambda kv: -len(kv[1]))[:MAX_AREA]
    return [(key[0], _round(sum(p[0] for p in pts) / len(pts)), _round(sum(p[1] for p in pts) / len(pts)))
            for key, pts in groups]


MAX_SOURCES = 6          # monstres ou coffres retenus par objet de quête (les plus fortes chances de butin)


def _drops(data: dict[str, list[dict]], spawns: dict) -> dict[int, list[int]]:
    """{objet: [PNJ (ou -objet du décor) qui le font tomber]} via les tables de butin (coffres : type 3, data1)."""
    owners: dict[int, list[int]] = defaultdict(list)
    for row in data.get("creature_template", []):
        loot = _get(row, "LootId", "lootid", default=0) or 0
        if loot:
            owners[int(loot)].append(int(_get(row, "entry", "ID")))
    chests: dict[int, list[int]] = defaultdict(list)
    for row in data.get("gameobject_template", []):
        if int(_get(row, "type", default=0) or 0) == 3 and _get(row, "data1"):
            chests[int(_get(row, "data1"))].append(-int(_get(row, "entry", "ID")))
    found: dict[int, dict[int, float]] = defaultdict(dict)
    for table, by_loot in (("creature_loot_template", owners), ("gameobject_loot_template", chests)):
        for row in data.get(table, []):
            loot, item = _get(row, "entry", "Entry"), _get(row, "item", "Item")
            if loot is None or not item:
                continue
            chance = abs(float(_get(row, "ChanceOrQuestChance", "Chance", default=0) or 0))
            for npc in by_loot.get(int(loot), []):
                if spawns.get(npc):
                    found[int(item)][npc] = max(chance, found[int(item)].get(npc, 0))
    return {item: [n for n, _ in sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_SOURCES]]
            for item, by in found.items()}


def build_model(data: dict[str, list[dict]], locale: str | None = None) -> dict:
    loc = LOCALES.get(locale or "")
    names: dict[int, str] = {}
    for row in data.get("creature_template", []):
        names[int(_get(row, "entry", "ID"))] = _get(row, "name", "Name", default="")
    for row in data.get("gameobject_template", []):
        names[-int(_get(row, "entry", "ID"))] = _get(row, "name", "Name", default="")
    titles: dict[int, str] = {}
    if loc:
        for table, sign in (("locales_creature", 1), ("locales_gameobject", -1)):
            for row in data.get(table, []):
                value = _get(row, f"name_loc{loc}")
                if value:
                    names[sign * int(_get(row, "entry"))] = value
        for table, sign in (("creature_template_locale", 1), ("gameobject_template_locale", -1)):
            for row in data.get(table, []):
                if _get(row, "locale") == locale and _get(row, "Name", "name"):
                    names[sign * int(_get(row, "entry", "ID"))] = _get(row, "Name", "name")
        for row in data.get("locales_quest", []):
            if _get(row, f"Title_loc{loc}"):
                titles[int(_get(row, "entry", "Id"))] = _get(row, f"Title_loc{loc}")
        for row in data.get("quest_template_locale", []):
            if _get(row, "locale") == locale and _get(row, "Title"):
                titles[int(_get(row, "ID", "entry"))] = _get(row, "Title")

    spawns: dict[int, list[tuple]] = defaultdict(list)
    for table, sign in (("creature", 1), ("gameobject", -1)):
        for row in data.get(table, []):
            npc = _get(row, "id", "id1")
            x, y = _get(row, "position_x"), _get(row, "position_y")
            if npc is None or x is None or y is None:
                continue
            spawns[sign * int(npc)].append((int(_get(row, "map", default=0)), float(x), float(y)))

    starters, enders = defaultdict(list), defaultdict(list)
    for tables, target in ((("creature_questrelation", "creature_queststarter"), starters),
                           (("creature_involvedrelation", "creature_questender"), enders),
                           (("gameobject_questrelation", "gameobject_queststarter"), starters),
                           (("gameobject_involvedrelation", "gameobject_questender"), enders)):
        sign = -1 if tables[0].startswith("gameobject") else 1
        for table in tables:
            for row in data.get(table, []):
                target[int(_get(row, "quest"))].append(sign * int(_get(row, "id")))

    drops = _drops(data, spawns)
    addon = {int(_get(r, "ID")): r for r in data.get("quest_template_addon", [])}
    split: dict[int, tuple[list, list]] = defaultdict(lambda: ([], []))   # SkyFire : (cibles, objets) par quête
    for row in sorted(data.get("quest_objective", []), key=lambda r: int(_get(r, "index", default=0) or 0)):
        kind, target = int(_get(row, "type", default=-1)), int(_get(row, "objectId", default=0) or 0)
        if not target or _get(row, "questId") is None:
            continue
        targets, items = split[int(_get(row, "questId"))]
        if kind in (OBJECTIVE_NPC, OBJECTIVE_TALK):
            targets.append(target)
        elif kind == OBJECTIVE_GO:
            targets.append(-target)
        elif kind == OBJECTIVE_ITEM:
            items.append(target)
    quests: dict[int, dict] = {}
    for row in data.get("quest_template", []):
        qid = int(_get(row, "entry", "ID"))
        extra = addon.get(qid, {})
        title = titles.get(qid) or _get(row, "Title", "LogTitle", default="")
        if not title or BAD_TITLE.search(_get(row, "Title", "LogTitle", default="") or ""):
            continue
        races = int(_get(row, "RequiredRaces", "AllowableRaces", default=0) or 0)
        targets, items = (list(v) for v in split.get(qid, ([], [])))
        for i in range(1, 5):
            target = _get(row, f"ReqCreatureOrGOId{i}", f"RequiredNpcOrGo{i}", default=0) or 0
            if target:
                targets.append(int(target))                      # négatif = objet du décor
        for i in range(1, 7):
            item = _get(row, f"ReqItemId{i}", f"RequiredItemId{i}", default=0) or 0
            if item:
                items.append(int(item))
        objectives = list(targets)
        for item in items:                                       # objets à rapporter : qui les fait tomber
            objectives.extend(n for n in drops.get(item, []) if spawns.get(n))
        quests[qid] = {
            # niveau -1 : suit le joueur
            "t": title, "lvl": max(0, int(_get(row, "QuestLevel", "Level", default=0) or 0)) or None,
            "min": int(_get(row, "MinLevel", default=0) or 0) or None, "races": races,
            "classes": int(_get(row, "RequiredClasses", default=0) or _get(extra, "AllowableClasses", default=0) or 0),
            "prev": int(_get(row, "PrevQuestId", default=0) or _get(extra, "PrevQuestID", default=0) or 0),
            "type": int(_get(row, "Type", "QuestInfoID", default=0) or 0),
            "zone": int(_get(row, "ZoneOrSort", "QuestSortID", default=0) or 0),
            "flags": int(_get(row, "SpecialFlags", default=0) or _get(extra, "SpecialFlags", default=0) or 0),
            "start": sorted(set(starters.get(qid, []))), "finish": sorted(set(enders.get(qid, []))),
            "area": _cluster([p for npc in objectives for p in spawns.get(npc, [])]),
            "side": _side_of_races(races),
        }
    _infer_sides(quests, spawns)
    used = {n for q in quests.values() for n in q["start"] + q["finish"]}
    npcs = {n: (names.get(n, ""), [(m, _round(x), _round(y)) for m, x, y in spawns[n][:MAX_SPAWNS]])
            for n in sorted(used) if spawns.get(n)}
    return {"quests": quests, "npcs": npcs}


def _infer_sides(quests: dict, spawns: dict) -> None:
    """Quêtes sans race imposée : la faction des autres quêtes du même donneur, sinon celle des voisines."""
    by_npc: dict[int, Counter] = defaultdict(Counter)
    for q in quests.values():
        if q["side"]:
            for npc in q["start"] + q["finish"]:
                by_npc[npc][q["side"]] += 1
    placed = [(spawns[q["start"][0]][0], q["side"]) for q in quests.values()
              if q["side"] and q["start"] and spawns.get(q["start"][0])]
    for q in quests.values():
        if q["side"] or q["races"]:
            continue
        votes = Counter()
        for npc in q["start"] + q["finish"]:
            votes.update(by_npc.get(npc, {}))
        if not votes and q["start"] and spawns.get(q["start"][0]):
            m, x, y = spawns[q["start"][0]][0]
            for (pm, px, py, *_), side in placed:
                if pm == m and (px - x) ** 2 + (py - y) ** 2 < 200 ** 2:
                    votes[side] += 1
        if votes:
            (best, n), *rest = votes.most_common()
            if not rest or n > rest[0][1]:
                q["side"] = best
                q["inferred"] = True


# --------------------------------------------------------------------------- parcours par zone
def _point(model: dict, npcs: list[int]):
    for n in npcs:
        spot = model["npcs"].get(n)
        if spot and spot[1]:
            return spot[1][0]
    return None


def _dist(a, b) -> float:
    if a is None or b is None or a[0] != b[0]:
        return 1e6
    return math.hypot(a[1] - b[1], a[2] - b[2])


def eligible(model: dict, qid: int, side: int) -> bool:
    q = model["quests"][qid]
    mask = ALLIANCE_MASK if side == 1 else HORDE_MASK
    if q["side"] not in (None, side) or (q["races"] and not q["races"] & mask) or q["classes"]:
        return False
    if q["flags"] & 1 or q["type"] in SKIPPED_TYPES or q["zone"] <= 0 or not q["lvl"]:
        return False
    a, b = _point(model, q["start"]), _point(model, q["finish"])
    return a is not None and b is not None and a[0] == b[0]


def build_route(model: dict, qids: list[int], log_size: int = 20) -> list[dict]:
    """Plus proche voisin sous contraintes : prendre → (objectifs) → rendre, quête précédente rendue d'abord,
    journal limité, quêtes trop hautes pour le niveau atteint pénalisées."""
    quests = model["quests"]
    todo = set(qids)
    accepted, completed, turned = set(), set(), set()
    level = min(quests[q]["lvl"] for q in qids)
    first = min(qids, key=lambda q: (quests[q]["lvl"], q))
    here = _point(model, quests[first]["start"])
    steps = []
    while todo or accepted:
        options = []
        for q in sorted(todo):
            prev = quests[q]["prev"]
            if len(accepted) < log_size and (prev <= 0 or prev not in qids or prev in turned):
                spot = _point(model, quests[q]["start"])
                penalty = 150 * max(0, (quests[q]["lvl"] or level) - (level + 2))
                options.append((_dist(here, spot) + penalty, q, "accept", spot))
        for q in sorted(accepted):
            area = quests[q]["area"]
            if area and q not in completed:
                spot = min(area, key=lambda p: _dist(here, p))
                options.append((_dist(here, spot), q, "complete", spot))
            else:
                spot = _point(model, quests[q]["finish"])
                options.append((_dist(here, spot) * 0.8, q, "turnin", spot))
        if not options:                       # quête précédente hors d'atteinte : on lâche celles qui restent
            break
        _, q, kind, spot = min(options, key=lambda o: (o[0], o[1], o[2]))
        steps.append({kind: q})
        here = spot
        if kind == "accept":
            todo.discard(q)
            accepted.add(q)
        elif kind == "complete":
            completed.add(q)
        else:
            accepted.discard(q)
            turned.add(q)
            level = max(level, (quests[q]["lvl"] or level) - 1)
    return steps


def build_routes(model: dict, log_size: int = 20) -> list[dict]:
    routes = []
    for side, faction in ((1, "Alliance"), (2, "Horde")):
        zones: dict[int, list[int]] = defaultdict(list)
        for qid, q in model["quests"].items():
            if eligible(model, qid, side):
                zones[q["zone"]].append(qid)
        for zone, qids in zones.items():
            median = statistics.median(model["quests"][q]["lvl"] for q in qids)
            qids = [q for q in qids if abs(model["quests"][q]["lvl"] - median) <= 6]
            if len(qids) < 4:
                continue
            levels = [model["quests"][q]["lvl"] for q in qids]
            routes.append({"id": f"aq-{faction[0].lower()}-{zone}", "faction": faction, "median": median,
                           "levels": f"{min(levels)}–{max(levels)}", "steps": build_route(model, qids, log_size)})
    routes.sort(key=lambda r: (r["faction"], r["median"], r["id"]))
    return routes


# --------------------------------------------------------------------------- écriture Lua
def _lua(value) -> str:
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(int(value)) if float(value).is_integer() else repr(value)
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "") + '"'
    if isinstance(value, (list, tuple)):
        return "{" + ",".join(_lua(v) for v in value) + "}"
    if isinstance(value, dict):
        parts = []
        for k, v in value.items():
            if v is None:
                continue
            key = k if isinstance(k, str) and re.match(r"^[A-Za-z_]\w*$", k) else f"[{_lua(k)}]"
            parts.append(f"{key}={_lua(v)}")
        return "{" + ",".join(parts) + "}"
    raise TypeError(type(value))


def render_pack(model: dict, routes: list[dict], flavors: list[str], source: str, chunk: int = 800,
                credit: dict | None = None) -> str:
    """Un fichier Lua chargé par l'addon AetherQuest_Data. Les affectations sont réparties en petites fonctions :
    le Lua du jeu limite le nombre de constantes par fonction."""
    wanted = "{" + ",".join(f"{f}=true" for f in flavors) + "}"
    lines = [
        f"-- Aether Quest : données générées sur ce PC par scripts/aetherquest_data.py à partir de {source}.",
        "-- Données sous licence GPL : NE PAS PUBLIER, ne pas ajouter au dépôt. Parcours générés : à vérifier en jeu.",
        *([f"-- Base : {credit['name']} ({credit['license']}), {credit['url']} — merci à ses contributeurs."]
          if credit else []),
        "local NS = HermesAssistantNS",
        "if not NS or not NS.QuestData or not NS.QuestData.RegisterWorld then return end",
        f"local FLAVORS = {wanted}",
        "local flavor = NS.Flavor()",
        "if not FLAVORS[flavor] then return end",
        "local npcs, quests = {}, {}",
    ]
    statements = [f"npcs[{n}]={_lua([name, spots])}" for n, (name, spots) in model["npcs"].items()]
    for qid, q in sorted(model["quests"].items()):
        entry = {"t": q["t"], "lvl": q["lvl"], "min": q["min"], "side": q["side"], "races": q["races"] or None,
                 "classes": q["classes"] or None, "prev": q["prev"] or None, "start": q["start"] or None,
                 "finish": q["finish"] or None, "area": q["area"] or None}
        statements.append(f"quests[{qid}]={_lua(entry)}")
    for i in range(0, len(statements), chunk):
        lines.append("do (function()")
        lines.extend(statements[i:i + chunk])
        lines.append("end)() end")
    lines.append(f"NS.QuestData.RegisterWorld(flavor, {{ npcs = npcs, quests = quests, "
                 f"credit = {_lua(credit or {})} }})")
    lines.append("local G = NS.Guides")
    lines.append("if not G then return end")
    for route in routes:
        guide = {"id": route["id"], "zone": True, "levels": route["levels"], "note": "généré, à vérifier",
                 "title": f"Zone {route['id'].rsplit('-', 1)[1]} — niveaux {route['levels']} (généré, à vérifier)",
                 "faction": route["faction"], "steps": route["steps"], "pack": True,
                 "source": credit["name"] if credit else None}
        lines.append(f"G.Register({_lua(guide)[:-1]},flavor=FLAVORS}})")
    return "\n".join(lines) + "\n"


def write_addon(out: Path, name: str, text: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{name}.lua"
    target.write_text(text, encoding="utf-8", newline="\n")
    files = sorted(p.name for p in out.glob("*.lua"))
    toc = [f"## Interface: {INTERFACES}", "## Title: Aether Quest — données locales",
           "## Notes: Généré sur ce PC par scripts/aetherquest_data.py (données GPL d'un émulateur) : ne pas publier",
           "## Dependencies: AetherQuest", r"## IconTexture: Interface\AddOns\AetherQuest\Media\icon_donnees", "",
           *files]
    (out / "AetherQuest_Data.toc").write_text("\n".join(toc) + "\n", encoding="utf-8", newline="\n")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dump", action="append", required=True, type=Path, help="vidage .sql (plusieurs possibles)")
    parser.add_argument("--flavor", action="append", required=True,
                        choices=["classic", "forever", "tbc", "mists", "retail"], help="versions du jeu servies")
    parser.add_argument("--locale", choices=sorted(LOCALES), help="titres et noms traduits si la base les a")
    parser.add_argument("--source", default=SOURCE_DEFAULT, help="nom de la base, écrit en tête du fichier")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="dossier de l'addon AetherQuest_Data")
    parser.add_argument("--no-routes", action="store_true", help="paquet seul, sans parcours")
    args = parser.parse_args(argv)
    for dump in args.dump:
        if not dump.is_file():
            parser.error(f"vidage introuvable : {dump}")
    data = read_dumps(args.dump)
    credit = CREDITS.get(detect_family(data) or "")
    if credit and args.source == SOURCE_DEFAULT:
        args.source = credit["name"]
    model = build_model(data, args.locale)
    log_size = 20 if args.flavor[0] in ("classic", "forever") else 25
    routes = [] if args.no_routes else build_routes(model, log_size)
    target = write_addon(args.out, args.flavor[0], render_pack(model, routes, args.flavor, args.source,
                                                                credit=credit))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")    # console Windows (cp1252)
    print(f"{len(model['quests'])} quêtes, {len(model['npcs'])} PNJ, {len(routes)} parcours -> {target}")
    print("Copiez le dossier AetherQuest_Data dans Interface/AddOns de la version visée (jamais dans le dépôt).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
