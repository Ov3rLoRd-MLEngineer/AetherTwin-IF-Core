"""
WowDevSandbox : profils de personnages simulés (toutes les classes de chaque version installée, niveau maximum,
équipement complet, sacs, quêtes, métiers, sorts).

Tout vient des fichiers du jeu installé sur ce PC (tables DB2 lues par le moteur local d'AetherWow3D) : noms
français, icônes, objets réellement portables par la classe. Les quêtes viennent des tâches du jeu (Retail) ou des
paquets Aether Quest installés sur ce PC (versions Classic). Le résultat est gardé dans
`data/wow_dev_sandbox/profiles/<version>.json` (jamais dans le dépôt) : la première construction d'une version
prend de quelques secondes à une demi-minute (lecture des objets), les suivantes sont immédiates.

Les profils sont SIMULÉS : niveaux d'objet et statistiques approximatifs, sans valeur en jeu.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HUD_APP = REPO_ROOT / "modules" / "gaming_hud" / "app"
DATA_DIR = REPO_ROOT / "data" / "wow_dev_sandbox"
PROFILE_DIR = DATA_DIR / "profiles"
QUEST_PACKS = REPO_ROOT / "modules" / "gaming_hud" / "addon" / "AetherQuest_Data"
PROFILE_FORMAT = 5

# dossier -> réglages de la version simulée
VERSIONS = {
    "_retail_": {"label": "Retail", "projectId": 1, "expansion": 11, "maxLevel": 90, "quests": None},
    "_classic_": {"label": "Classic (MoP)", "projectId": 19, "expansion": 4, "maxLevel": 90, "quests": "mists.lua"},
    "_anniversary_": {"label": "TBC", "projectId": 5, "expansion": 1, "maxLevel": 70, "quests": "tbc.lua"},
    "_classic_era_": {"label": "Classic Era", "projectId": 2, "expansion": 0, "maxLevel": 60, "quests": "classic.lua"},
    "_forever_": {"label": "Forever", "projectId": 2, "expansion": 0, "maxLevel": 60, "quests": "classic.lua"},
}

CLASS_TOKENS = {
    1: "WARRIOR",
    2: "PALADIN",
    3: "HUNTER",
    4: "ROGUE",
    5: "PRIEST",
    6: "DEATHKNIGHT",
    7: "SHAMAN",
    8: "MAGE",
    9: "WARLOCK",
    10: "MONK",
    11: "DRUID",
    12: "DEMONHUNTER",
    13: "EVOKER",
}
# armure portée au niveau maximum
ARMOR = {1: 4, 2: 4, 6: 4, 3: 3, 7: 3, 13: 3, 4: 2, 10: 2, 11: 2, 12: 2, 5: 1, 8: 1, 9: 1}
# races préférées (la première jouable avec la classe dans la version est prise), une sur deux de chaque faction
RACES = {
    1: (1, 2),
    2: (1, 10, 6),
    3: (4, 8, 2),
    4: (7, 5, 1),
    5: (11, 5, 1),
    6: (1, 2),
    7: (11, 6, 8),
    8: (7, 10, 1),
    9: (5, 1, 2),
    10: (24, 25, 26, 1),
    11: (4, 6),
    12: (4, 10),
    13: (52, 70),
}
NAMES = {
    1: "Brisefer",
    2: "Aubelame",
    3: "Traquevent",
    4: "Ombrelune",
    5: "Clairvoix",
    6: "Givremort",
    7: "Grondéclair",
    8: "Astrelin",
    9: "Noirsceau",
    10: "Paisepoing",
    11: "Ronceval",
    12: "Voilecendre",
    13: "Écailleflamme",
}
# sorts emblématiques (identifiants stables d'une version à l'autre ; ceux absents d'une version sont ignorés)
SPELLS = {
    1: (78, 100, 6673, 772),
    2: (635, 853, 19750, 465),
    3: (75, 1978, 5116, 136),
    4: (1752, 2098, 1784, 53),
    5: (585, 2061, 17, 589),
    6: (49998, 45477, 47541, 49576),
    7: (403, 331, 324, 8042, 188196, 77472, 192106),  # identifiants modernes en plus (Retail)
    8: (133, 116, 1459, 118),
    9: (686, 172, 702, 5782),
    10: (100780, 109132, 115178, 107428),
    11: (5176, 774, 8921, 5487),
    12: (162794, 198013, 195072, 188499),
    13: (361469, 355913, 357208, 361500),
}
# métiers (ligne de compétence) proposés par classe
PROFESSIONS = {
    1: (164, 186),
    2: (164, 186),
    3: (165, 393),
    4: (202, 186),
    5: (197, 333),
    6: (164, 186),
    7: (165, 393),
    8: (197, 333),
    9: (197, 333),
    10: (171, 182),
    11: (171, 182),
    12: (165, 393),
    13: (171, 182),
}
PROFESSION_MAX = {"_retail_": 100, "_classic_": 600, "_anniversary_": 375, "_classic_era_": 300, "_forever_": 300}
CAPITALS = {"Alliance": {"_retail_": (84, 72), "*": (1453, 72)}, "Horde": {"_retail_": (85, 76), "*": (1454, 76)}}
# armes : (types d'emplacement, classe d'objet, sous-classes) pour la main droite, puis la main gauche / à distance
WEAPONS = {
    1: [((17,), 2, (1, 5, 8))],
    2: [((17,), 2, (1, 5, 8))],
    6: [((17,), 2, (1, 5, 8))],
    3: [((15, 26), 2, (2, 3, 18)), ((17,), 2, (6, 10))],
    4: [((13, 21), 2, (15, 7)), ((13, 22), 2, (15, 7))],
    5: [((17,), 2, (10,)), ((26,), 2, (19,))],
    8: [((17,), 2, (10,)), ((26,), 2, (19,))],
    9: [((17,), 2, (10,)), ((26,), 2, (19,))],
    7: [((13, 21), 2, (4, 0)), ((14,), 4, (6,))],
    10: [((17,), 2, (10, 6))],
    11: [((17,), 2, (10, 6))],
    12: [((13, 21), 2, (9,)), ((13, 22), 2, (9,))],
    13: [((17,), 2, (10,))],
}
# Emplacement 18 avant Mists of Pandaria pour les classes sans arc ni baguette : (types, classe d'objet, sous-classes)
RANGED_EXTRA = {
    1: ((15, 26, 25), 2, (2, 3, 18, 16)),  # guerrier : arc, fusil, arbalète ou arme de jet
    4: ((15, 26, 25), 2, (2, 3, 18, 16)),  # voleur
    2: ((28,), 4, (7,)),  # paladin : libram
    11: ((28,), 4, (8,)),  # druide : idole
    7: ((28,), 4, (9,)),  # chaman : totem
}
INV_SLOTS = {
    1: [1],
    2: [2],
    3: [3],
    5: [5],
    20: [5],
    6: [6],
    7: [7],
    8: [8],
    9: [9],
    10: [10],
    11: [11, 12],
    12: [13, 14],
    16: [15],
}
EQUIP_LOC = {
    1: "INVTYPE_HEAD",
    2: "INVTYPE_NECK",
    3: "INVTYPE_SHOULDER",
    5: "INVTYPE_CHEST",
    20: "INVTYPE_ROBE",
    6: "INVTYPE_WAIST",
    7: "INVTYPE_LEGS",
    8: "INVTYPE_FEET",
    9: "INVTYPE_WRIST",
    10: "INVTYPE_HAND",
    11: "INVTYPE_FINGER",
    12: "INVTYPE_TRINKET",
    16: "INVTYPE_CLOAK",
    17: "INVTYPE_2HWEAPON",
    13: "INVTYPE_WEAPON",
    21: "INVTYPE_WEAPONMAINHAND",
    22: "INVTYPE_WEAPONOFFHAND",
    14: "INVTYPE_SHIELD",
    15: "INVTYPE_RANGED",
    26: "INVTYPE_RANGEDRIGHT",
    23: "INVTYPE_HOLDABLE",
    25: "INVTYPE_THROWN",
    28: "INVTYPE_RELIC",
}
BAG_ITEMS = (6948, 118, 929, 4306, 2589, 2770, 765, 2447)  # pierre de foyer, potions, tissus, minerai, herbes
RACE_NAMES = {
    "Human": "Humain",
    "Orc": "Orc",
    "Dwarf": "Nain",
    "NightElf": "Elfe de la nuit",
    "Scourge": "Mort-vivant",
    "Tauren": "Tauren",
    "Gnome": "Gnome",
    "Troll": "Troll",
    "Goblin": "Gobelin",
    "BloodElf": "Elfe de sang",
    "Draenei": "Draeneï",
    "Worgen": "Worgen",
    "Pandaren": "Pandaren",
    "Dracthyr": "Dracthyr",
}
JUNK = re.compile(r"deprecated|monster|test|\bqa\b|\[ph\]|unused|zzold|\bold\b|^\(|placeholder|tbd", re.I)


def game_root() -> Path | None:
    """Dossier « World of Warcraft » de ce PC (variable WDS_GAME_ROOT, sinon recherche sur les disques)."""
    env = os.environ.get("WDS_GAME_ROOT", "")
    candidates = [Path(env)] if env else []
    if os.name == "nt":
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            for sub in (
                "World of Warcraft",
                "Games/World of Warcraft",
                "Program Files (x86)/World of Warcraft",
                "Jeux/World of Warcraft",
            ):
                candidates.append(Path(f"{letter}:/") / sub)
    found = [p for p in candidates if p.is_dir() and any((p / v).is_dir() for v in VERSIONS)]
    if not found:
        return None
    if env and found[0] == Path(env):
        return found[0]
    return max(found, key=lambda p: sum((p / v).is_dir() for v in VERSIONS))  # l'installation la plus complète


def installed_versions(root: Path | None = None) -> list[str]:
    root = root or game_root()
    return [v for v in VERSIONS if root and (root / v).is_dir()]


def _engine(root: Path):
    if str(HUD_APP) not in sys.path:
        sys.path.insert(0, str(HUD_APP))
    from aetherwow3d.view import EngineView

    return EngineView(str(root), str(HUD_APP / "cache" / "aetherwow3d"))


def _interface(version_text: str) -> int:
    parts = [int(p) for p in version_text.split(".")[:3] if p.isdigit()]
    while len(parts) < 3:
        parts.append(0)
    return parts[0] * 10000 + parts[1] * 100 + parts[2]


def _build_info(root: Path, folder: str) -> dict:
    if str(HUD_APP) not in sys.path:
        sys.path.insert(0, str(HUD_APP))
    import gameversion

    return gameversion.build_info(str(root / folder)) or {}


class _Catalog:
    """Index des objets portables d'une version : (type d'emplacement, classe, sous-classe) → meilleurs objets."""

    def __init__(self, assets, max_level: int):
        self.assets = assets
        sparse, items = assets.table("ItemSparse"), assets.table("Item")
        self.by_key: dict[tuple, list] = {}
        self.info: dict[int, dict] = {}
        for row in sparse.rows():
            name = row.get("Display_lang") or ""
            quality = row.get("OverallQualityID", 0)
            if (
                not name
                or JUNK.search(name)
                or quality not in (3, 4)
                or row.get("RequiredLevel", 0) > max_level
                or row.get("RequiredSkill")
                or row.get("RequiredAbility")
                or row.get("MinFactionID")
                or row.get("RequiredPVPRank")
                or row.get("RequiredHoliday")
            ):
                continue
            inv = row.get("InventoryType", 0)
            if inv not in EQUIP_LOC:
                continue
            base = items.row(row["ID"])
            if not base:
                continue
            key = (inv, base["ClassID"], base["SubclassID"])
            self.by_key.setdefault(key, []).append((row.get("ItemLevel", 0), quality, row["ID"], row, base))
        for bucket in self.by_key.values():
            bucket.sort(key=lambda e: (-e[0], -e[1], e[2]))
            del bucket[60:]

    def describe(self, row, base) -> dict:
        return {
            "name": row["Display_lang"],
            "quality": row.get("OverallQualityID", 1),
            "ilvl": row.get("ItemLevel", 1),
            "reqLevel": row.get("RequiredLevel", 1),
            "icon": base.get("IconFileDataID") or 134400,
            "equipLoc": EQUIP_LOC.get(row.get("InventoryType", 0), ""),
            "classId": base["ClassID"],
            "subclassId": base["SubclassID"],
            "sellPrice": row.get("SellPrice", 0),
            "bind": row.get("Bonding", 0),
            "stack": row.get("Stackable", 1) or 1,
        }

    def best(self, invtypes, item_class, subclasses, class_id, race_bit, skip=()):
        mask = 1 << (class_id - 1)
        found = []
        for inv in invtypes:
            for sub in subclasses:
                for entry in self.by_key.get((inv, item_class, sub), []):
                    row = entry[3]
                    allowed = row.get("AllowableClass", -1)
                    races = row.get("AllowableRace") or [-1]
                    race_mask = races[0] if isinstance(races, list) else races
                    if entry[2] in skip or (allowed not in (-1, 0) and not allowed & mask):
                        continue
                    if race_mask not in (-1, 0) and race_bit and not race_mask & race_bit:
                        continue
                    found.append(entry)
                    break
        if not found:
            return None
        found.sort(key=lambda e: (-e[0], -e[1], e[2]))
        return found[0]


def _quests_from_pack(pack: str, level: int, side: int) -> list[dict]:
    path = QUEST_PACKS / pack
    if not path.is_file():
        return []
    pattern = re.compile(r'^quests\[(\d+)\]=\{t="((?:[^"\\]|\\.)*)",lvl=(\d+)(?:,min=\d+)?(?:,side=(\d))?')
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = pattern.match(line)
        if not m:
            continue
        qid, title, lvl, qside = int(m[1]), m[2].replace('\\"', '"'), int(m[3]), int(m[4] or 0)
        if level - 4 <= lvl <= level and qside in (0, side):
            out.append({"id": qid, "title": title, "level": lvl})
        if len(out) >= 10:
            break
    return out


def _quests_retail(assets) -> list[dict]:
    out = []
    try:
        for row in assets.table("QuestV2CliTask").rows():
            title = (row.get("QuestTitle_lang") or "").strip()
            if title and not JUNK.search(title):
                out.append({"id": int(row["ID"]), "title": title})
            if len(out) >= 10:
                break
    except Exception:  # noqa: BLE001 — table absente : pas de quêtes
        return []
    return out


def build_version(folder: str, root: Path | None = None, log=print) -> list[dict]:
    """Profils de toutes les classes jouables d'une version (lecture des fichiers du jeu)."""
    root = root or game_root()
    if root is None or not (root / folder).is_dir():
        raise FileNotFoundError(f"version {folder} non installée")
    conf = VERSIONS[folder]
    info = _build_info(root, folder)
    version_text = info.get("version") or "0.0.0.0"  # noqa: S104 — numéro de version, pas une adresse
    assets = _engine(root).assets(folder)
    log(f"{conf['label']} : lecture des objets…")
    catalog = _Catalog(assets, conf["maxLevel"])
    classes = assets.table("ChrClasses")
    races = assets.table("ChrRaces")
    combos = {}
    for row in assets.table("CharBaseInfo").rows():
        combos.setdefault(row["ClassID"], set()).add(row["RaceID"])
    spell_names, spell_misc = assets.table("SpellName"), assets.rows_by("SpellMisc", "SpellID")
    skills = assets.table("SkillLine")
    try:
        specs = assets.rows_by("ChrSpecialization", "ClassID")
    except Exception:  # noqa: BLE001 — pas de spécialisations (Classic Era)
        specs = {}
    retail_quests = _quests_retail(assets) if conf["quests"] is None else []
    profiles = []
    for class_id, token in CLASS_TOKENS.items():
        crow = classes.row(class_id)
        if crow is None or class_id not in combos:
            continue
        race_id = next((r for r in RACES[class_id] if r in combos[class_id]), min(combos[class_id]))
        rrow = races.row(race_id) or {}
        faction = "Alliance" if rrow.get("Alliance", 0) == 0 else "Horde"
        side = 1 if faction == "Alliance" else 2
        race_bit = 1 << rrow["PlayableRaceBit"] if rrow.get("PlayableRaceBit", -1) >= 0 else 0
        level = conf["maxLevel"]
        items, equipment = {}, {}
        armor = ARMOR[class_id]
        for inv, slots in INV_SLOTS.items():
            if any(s in equipment for s in slots) and inv != 11 and inv != 12:
                continue
            if inv in (2, 11, 12):
                wanted = (inv, 4, (0,))
            elif inv == 16:
                wanted = (16, 4, (1,))
            else:
                wanted = (inv, 4, (armor,))
            used = set()
            for slot in slots:
                if slot in equipment:
                    continue
                types = (5, 20) if wanted[0] in (5, 20) else (wanted[0],)  # torse ou robe : le meilleur des deux
                entry = catalog.best(types, wanted[1], wanted[2], class_id, race_bit, used)
                if entry:
                    used.add(entry[2])
                    equipment[slot] = entry[2]
                    items[entry[2]] = catalog.describe(entry[3], entry[4])
        for n, (invtypes, iclass, subs) in enumerate(WEAPONS[class_id]):
            ranged = bool(set(invtypes) & {15, 26})
            modern = folder in ("_retail_", "_classic_")  # plus d'emplacement à distance depuis Mists of Pandaria
            if modern and (subs == (19,) or (class_id == 3 and not ranged)):
                continue  # baguette retirée, le chasseur tire à l'arc en main droite
            slot = (16 if modern else 18) if ranged else (16 if n == 0 or class_id == 3 else 17)
            entry = catalog.best(invtypes, iclass, subs, class_id, race_bit, set(equipment.values()))
            if entry:
                equipment[slot] = entry[2]
                items[entry[2]] = catalog.describe(entry[3], entry[4])
        if folder not in ("_retail_", "_classic_") and 18 not in equipment and class_id in RANGED_EXTRA:
            entry = catalog.best(*RANGED_EXTRA[class_id], class_id, race_bit, set(equipment.values()))
            if entry:  # relique (paladin, druide, chaman) ou arme de jet (guerrier, voleur)
                equipment[18] = entry[2]
                items[entry[2]] = catalog.describe(entry[3], entry[4])
        bag_slots = {}
        for n, iid in enumerate(BAG_ITEMS, start=1):
            base, sparse = assets.table("Item").row(iid), assets.table("ItemSparse").row(iid)
            if base and sparse and sparse.get("Display_lang"):
                items[iid] = catalog.describe(sparse, base)
                stack = max(1, int(items[iid].get("stack") or 1))
                bag_slots[n] = {"id": iid, "count": 1 if iid == 6948 else min(5 + n, stack)}
        bags = {0: {"name": "Sac à dos", "size": 16, "slots": bag_slots}}
        for b in range(1, 5):
            bags[b] = {"name": "Sac simulé", "size": 16, "slots": {}}
        spells = [
            {
                "tab": "Général",
                "id": 6603,
                "name": (spell_names.row(6603) or {}).get("Name_lang", "Attaque"),
                "icon": 135641,
            }
        ]
        for sid in SPELLS[class_id]:
            srow = spell_names.row(sid)
            if srow:
                misc = spell_misc.get(sid) or [{}]
                spells.append(
                    {
                        "tab": crow.get("Name_lang", token),
                        "id": sid,
                        "name": srow["Name_lang"],
                        "icon": misc[0].get("SpellIconFileDataID") or 134400,
                    }
                )
        professions = []
        for skill in PROFESSIONS[class_id]:
            srow = skills.row(skill)
            if srow:
                professions.append(
                    {
                        "name": srow.get("DisplayName_lang", str(skill)),
                        "skillLine": skill,
                        "icon": srow.get("SpellIconFileID") or 136240,
                        "rank": PROFESSION_MAX[folder],
                        "max": PROFESSION_MAX[folder],
                    }
                )
        capital = CAPITALS[faction].get(folder) or CAPITALS[faction]["*"]
        map_row = assets.table("UiMap").row(capital[0]) or {}
        if not map_row:  # numéros de carte modernes (Mists)
            capital = CAPITALS[faction]["_retail_"]
            map_row = assets.table("UiMap").row(capital[0]) or {}
        faction_row = assets.table("Faction").row(capital[1]) or {}
        if conf["quests"]:
            quests = _quests_from_pack(conf["quests"], level, side)
        else:
            quests = [dict(q, level=level) for q in retail_quests]
        for i, q in enumerate(quests):
            done = i % 3 == 0
            q["objectives"] = [{"text": f"Objectif simulé : {int(done)}/1", "type": "monster", "done": done}]
            q["complete"] = i % 3 == 0
        spec = None
        for s in sorted(specs.get(class_id, []), key=lambda r: r.get("OrderIndex", 0)):
            if s.get("Name_lang"):
                spec = {
                    "index": 1,
                    "id": int(s["ID"]),
                    "name": s["Name_lang"],
                    "icon": s.get("SpellIconFileID") or 134400,
                    "role": "TANK" if s.get("Role") == 0 else ("HEALER" if s.get("Role") == 1 else "DAMAGER"),
                }
                break
        ilvls = [items[i]["ilvl"] for i in equipment.values()]
        name = NAMES[class_id]
        profiles.append(
            {
                "format": PROFILE_FORMAT,
                "id": f"{folder.strip('_')}-{token.lower()}",
                "version": folder,
                "label": f"{conf['label']} · {crow.get('Name_lang', token)}",
                "projectId": conf["projectId"],
                "expansion": conf["expansion"],
                "build": ".".join(version_text.split(".")[:3]),
                "buildNum": int(version_text.split(".")[-1]) if version_text.split(".")[-1].isdigit() else 0,
                "interface": _interface(version_text),
                "player": {
                    "name": name,
                    "realm": "Bac-à-sable",
                    "class": token,
                    "className": crow.get("Name_lang", token),
                    "classId": class_id,
                    "race": rrow.get("ClientFileString", ""),
                    "raceName": RACE_NAMES.get(rrow.get("ClientFileString", ""), rrow.get("ClientFileString", "")),
                    "raceId": race_id,
                    "sex": 2,
                    "level": level,
                    "faction": faction,
                    "guid": f"Player-9999-{class_id:04X}{race_id:04X}",
                    "health": level * 600,
                    "healthMax": level * 600,
                    "power": 100,
                    "powerMax": 100,
                    "xp": 0,
                    "xpMax": 1,
                    "money": 1234567 * (class_id + 1),
                    "ilvl": round(sum(ilvls) / len(ilvls), 1) if ilvls else 0,
                    "played": 3600 * 240,
                    "playedLevel": 3600 * 3,
                    "isPlayer": True,
                    **({"spec": spec} if spec else {}),
                },
                "zone": {"mapId": capital[0], "name": map_row.get("Name_lang", ""), "subzone": "", "x": 0.5, "y": 0.5},
                "items": items,
                "equipment": equipment,
                "bags": bags,
                "quests": quests,
                "questsDone": {},
                "professions": professions,
                "spells": spells,
                "reputations": [
                    {"id": capital[1], "name": faction_row.get("Name_lang", ""), "standing": 8, "value": 42000}
                ],
                "currencies": [],
                "achievementPoints": 12345 if folder == "_retail_" else 0,
            }
        )
    log(f"{conf['label']} : {len(profiles)} profils")
    return profiles


def load_version(folder: str, rebuild: bool = False, log=print) -> list[dict]:
    """Profils d'une version : depuis le cache, sinon construits puis gardés."""
    path = PROFILE_DIR / f"{folder.strip('_')}.json"
    if path.is_file() and not rebuild:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data and data[0].get("format") == PROFILE_FORMAT:
                return [_restore_keys(p) for p in data]
        except (OSError, ValueError):
            pass
    profiles = build_version(folder, log=log)
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profiles, ensure_ascii=False), encoding="utf-8")
    return [_restore_keys(p) for p in json.loads(path.read_text(encoding="utf-8"))]


def _restore_keys(profile: dict) -> dict:
    """JSON n'a que des clés texte : les tables indexées par numéro (objets, emplacements, sacs) le redeviennent."""
    for key in ("items", "equipment", "bags"):
        profile[key] = {int(k): v for k, v in (profile.get(key) or {}).items()}
    for bag in profile["bags"].values():
        bag["slots"] = {int(k): v for k, v in (bag.get("slots") or {}).items()}
    return profile


def all_profiles(rebuild: bool = False, log=print) -> list[dict]:
    out = []
    for folder in installed_versions():
        try:
            out += load_version(folder, rebuild, log)
        except Exception as exc:  # noqa: BLE001 — une version illisible n'arrête pas les autres
            log(f"{VERSIONS[folder]['label']} : profils impossibles ({type(exc).__name__}: {exc})")
    return out


def find_profile(profile_id: str, rebuild: bool = False) -> dict | None:
    folder = "_" + profile_id.split("-", 1)[0] + "_"
    if folder not in VERSIONS:
        return None
    return next((p for p in load_version(folder, rebuild, log=lambda _m: None) if p["id"] == profile_id), None)


__all__ = [
    "VERSIONS",
    "game_root",
    "installed_versions",
    "build_version",
    "load_version",
    "all_profiles",
    "find_profile",
]
