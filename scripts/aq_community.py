"""Base communautaire d'Aether Quest : fusion des données de quêtes envoyées par les joueurs, puis paquet de l'addon.

    .venv\\Scripts\\python.exe scripts\\aq_community.py ajouter <fichier.json> [...]
    .venv\\Scripts\\python.exe scripts\\aq_community.py construire [--min 1]
    .venv\\Scripts\\python.exe scripts\\aq_community.py etat

Chaque fichier vient du bouton « Préparer mes données de quêtes » de WoW Assistant (format
`aetherquest-contribution/1`, licence Apache-2.0), relu par le joueur puis envoyé par le formulaire « Données de
quêtes » des Issues. Ici, tout est revérifié par la même liste blanche que l'export (titres, niveaux, donneurs,
destinataires, objectifs et positions ; rien d'un paquet GPL, aucun nom de compte, de royaume ou de personnage
connu), fusionné par version du jeu dans `modules/gaming_hud/community/aetherquest/<version>.json`, puis
`construire` écrit `modules/gaming_hud/addon/AetherQuest/Communaute.lua`.

Dans le jeu, ce paquet est une source À PART, comme les paquets locaux : il aide le guide, il est cité (« Communauté
Aether Quest »), et rien de lui n'entre dans la base apprise du joueur (étanchéité de Data.lua).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "modules" / "gaming_hud" / "app"))
import quest_export  # noqa: E402

STORE = ROOT / "modules" / "gaming_hud" / "community" / "aetherquest"
LUA_OUT = ROOT / "modules" / "gaming_hud" / "addon" / "AetherQuest" / "Communaute.lua"
FLAVORS = ("classic", "forever", "tbc", "mists", "retail")
MAX_FILE = 8 * 1024 * 1024
MAX_QUESTS = 30000
CHUNK = 1500
CREDIT = {"name": "Communauté Aether Quest", "license": "Apache-2.0",
          "url": "https://github.com/Ov3rLoRd-MLEngineer/AetherTwin-IF-Core"}


class Refus(ValueError):
    """Contribution refusée (format, licence, taille)."""


def load_store(flavor: str) -> dict:
    path = STORE / f"{flavor}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"format": "aetherquest-community/1", "license": CREDIT["license"], "flavor": flavor,
            "contributions": [], "quests": {}}


def save_store(flavor: str, data: dict) -> Path:
    STORE.mkdir(parents=True, exist_ok=True)
    path = STORE / f"{flavor}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                    newline="\n")
    return path


def read_contribution(path: Path) -> tuple[str, dict]:
    raw = path.read_bytes()
    if len(raw) > MAX_FILE:
        raise Refus(f"{path.name} : fichier trop gros ({len(raw) // 1024} Ko)")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise Refus(f"{path.name} : JSON illisible ({e})") from e
    if not isinstance(data, dict) or data.get("format") != quest_export.FORMAT:
        raise Refus(f"{path.name} : format attendu {quest_export.FORMAT}")
    if data.get("license") != quest_export.LICENSE:
        raise Refus(f"{path.name} : licence attendue {quest_export.LICENSE}")
    if not isinstance(data.get("games"), dict):
        raise Refus(f"{path.name} : aucune version du jeu")
    return hashlib.sha256(raw).hexdigest()[:16], data


def add(paths: list[Path]) -> dict:
    """Ajoute les contributions ; renvoie {version: (quêtes nouvelles, quêtes complétées)}."""
    stores, report = {}, {}
    for path in paths:
        digest, data = read_contribution(path)
        for flavor, game in data["games"].items():
            if flavor not in FLAVORS or not isinstance(game, dict):
                continue
            store = stores.get(flavor) or load_store(flavor)
            stores[flavor] = store
            if digest in store["contributions"]:
                continue                                  # le même fichier n'est compté qu'une fois
            store["contributions"].append(digest)
            new = more = 0
            quests = game.get("quests") if isinstance(game.get("quests"), dict) else {}
            for qid, q in list(quests.items())[:MAX_QUESTS]:
                if not str(qid).isdigit() or int(qid) <= 0:
                    continue
                # JSON : les numéros d'objectif sont devenus du texte
                if isinstance(q, dict) and isinstance(q.get("obj"), dict):
                    q = {**q, "obj": {int(k): v for k, v in q["obj"].items() if str(k).isdigit()}}
                clean = quest_export._quest(q, set())    # même liste blanche que l'export, revérifiée ici
                if not clean:
                    continue
                key = str(int(qid))
                old = store["quests"].get(key)
                seen = (old or {}).get("seen", 0) + 1
                merged = quest_export._merge({k: v for k, v in (old or {}).items() if k != "seen"}, clean)
                merged["seen"] = seen
                store["quests"][key] = merged
                if old:
                    more += 1
                else:
                    new += 1
            n, m = report.get(flavor, (0, 0))
            report[flavor] = (n + new, m + more)
    for flavor, store in stores.items():
        save_store(flavor, store)
    return report


def _lua(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'
    if isinstance(v, list):
        return "{" + ",".join(_lua(x) for x in v) + "}"
    if isinstance(v, dict):
        parts = []
        for k, x in v.items():
            key = f"[{int(k)}]" if str(k).isdigit() else (k if str(k).isidentifier() else f'["{k}"]')
            parts.append(f"{key}={_lua(x)}")
        return "{" + ",".join(parts) + "}"
    raise TypeError(type(v))


def build(min_seen: int = 1) -> tuple[Path, dict]:
    """Écrit Communaute.lua ; renvoie (chemin, {version: nombre de quêtes})."""
    counts, blocks = {}, []
    for flavor in FLAVORS:
        store = load_store(flavor)
        ordered = sorted(store["quests"].items(), key=lambda kv: int(kv[0]))
        quests = [(qid, {k: v for k, v in q.items() if k != "seen"})
                  for qid, q in ordered if q.get("seen", 0) >= min_seen]
        counts[flavor] = len(quests)
        # une fonction par bloc de CHUNK quêtes : le nombre de constantes d'une fonction Lua est limité
        for i in range(0, len(quests), CHUNK):
            blocks.append(f"add(\"{flavor}\", function() return {_lua(dict(quests[i:i + CHUNK]))} end)")
    text = "\n".join([
        "-- Communaute.lua : base communautaire d'Aether Quest (GÉNÉRÉ par scripts/aq_community.py, ne pas modifier).",
        "-- Données de quêtes vues en jeu et envoyées par les joueurs, sous licence Apache-2.0. Source à part : citée",
        "-- dans le jeu, jamais recopiée dans la base apprise du joueur (Data.lua marque chaque table).",
        "local NS = HermesAssistantNS",
        "if not NS or not NS.QuestData or not NS.QuestData.Register then return end",
        "local flavor = NS.Flavor()",
        "local quests = {}",
        "local function add(f, block)",
        "  if f ~= flavor then return end",
        "  for id, q in pairs(block()) do quests[id] = q end",
        "end",
        *blocks,
        "if quests and next(quests) then",
        f"  NS.QuestData.Register(flavor, {{ quests = quests, community = true, credit = {_lua(CREDIT)} }})",
        "end",
        "",
    ])
    LUA_OUT.write_text(text, encoding="utf-8", newline="\n")
    return LUA_OUT, counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ajouter", help="ajoute des fichiers de contribution")
    a.add_argument("fichiers", nargs="+", type=Path)
    b = sub.add_parser("construire", help="écrit le paquet de l'addon")
    b.add_argument("--min", type=int, default=1, help="nombre de contributions où une quête doit apparaître")
    sub.add_parser("etat", help="quêtes et contributions par version")
    args = parser.parse_args()
    if args.cmd == "ajouter":
        try:
            for flavor, (new, more) in add(args.fichiers).items():
                print(f"{flavor} : {new} quête(s) nouvelle(s), {more} complétée(s)")
        except Refus as e:
            sys.exit(f"Refusé : {e}")
    elif args.cmd == "construire":
        path, counts = build(args.min)
        print(path.relative_to(ROOT), ", ".join(f"{f} {n}" for f, n in counts.items()))
    else:
        for flavor in FLAVORS:
            s = load_store(flavor)
            print(f"{flavor} : {len(s['quests'])} quête(s), {len(s['contributions'])} contribution(s)")


if __name__ == "__main__":
    main()
