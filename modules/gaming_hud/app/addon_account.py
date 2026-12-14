"""Données de compte de l'addon HermesAssistant 2.0 (variable `HermesAssistantDB`, même fichier SavedVariables) :
carnet des rencontres, prix de l'hôtel des ventes relevés en jeu, file du GPS et résumés du compteur de dégâts.

Le carnet contient les noms d'AUTRES joueurs : il reste sur ce PC. Il n'entre pas dans l'instantané partagé
(`GameConnection.snapshot`, cache, mode Showcase, Hub) : seule `GameConnection.account` le porte, lue par les
outils MCP locaux de l'agent (`hermes_mcp.py`). Tout est normalisé ici, rien n'est exécuté.
"""

from __future__ import annotations

import glob
import os
import re
import time

DB_VARIABLE = "HermesAssistantDB"


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    """Tableau Lua lu par lua_parser : liste Python, ou dict {1: …, 2: …}."""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        keys = sorted(k for k in value if isinstance(k, int))
        return [value[k] for k in keys]
    return []


def _num(value, default=0):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def _str(value):
    return value if isinstance(value, str) else ""


def _date(ts):
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(ts)) if _num(ts) > 0 else ""


RATINGS = {1: "sympa", 0: "neutre", -1: "à éviter"}


def normalize_players(raw):
    """[{key, name, realm, …, note, rating, history}] triés : notés d'abord, puis par dernière rencontre."""
    out = []
    for key, entry in _dict(raw).items():
        e = _dict(entry)
        if not isinstance(key, str) or not _str(e.get("name")):
            continue
        history = [
            {
                "date": _date(_num(_dict(h).get("t"))),
                "t": _num(_dict(h).get("t")),
                "zone": _str(_dict(h).get("zone")),
                "contexte": _str(_dict(h).get("ctx")),
                "personnage": _str(_dict(h).get("by")),
            }
            for h in _list(e.get("history"))
        ]
        rating = int(_num(e.get("rating"), 0)) if _num(e.get("rating"), 0) in (-1, 0, 1) else 0
        out.append(
            {
                "key": key,
                "name": _str(e.get("name")),
                "realm": _str(e.get("realm")),
                "level": int(_num(e.get("level"))) or None,
                "class": _str(e.get("class")),
                "classFile": _str(e.get("classFile")),
                "race": _str(e.get("race")),
                "faction": _str(e.get("faction")),
                "guild": _str(e.get("guild")),
                "guildRank": _str(e.get("guildRank")),
                "noted": bool(e.get("noted")) or bool(_str(e.get("note"))),
                "note": _str(e.get("note")),
                "rating": rating,
                "ratingText": RATINGS[rating],
                "seen": int(_num(e.get("seen"), 1)),
                "firstSeen": _num(e.get("firstSeen")),
                "lastSeen": _num(e.get("lastSeen")),
                "lastZone": _str(e.get("lastZone")),
                "lastContext": _str(e.get("lastCtx")),
                "history": history,
            }
        )
    out.sort(key=lambda p: (not p["noted"], -p["lastSeen"]))
    return out


_PRICE = re.compile(r"^(\d+):(\d+)$")
_HIST = re.compile(r"(\d+):(\d+)")


def normalize_auction(raw):
    """{clé de royaume: {"scanned", "count", "prices": {id: {"price", "quantity", "history": [(jour, prix)]}},
    "names": {id: nom}}}"""
    out = {}
    for realm, block in _dict(raw).items():
        b = _dict(block)
        prices, history, names = _dict(b.get("prices")), _dict(b.get("history")), _dict(b.get("names"))
        items = {}
        for item_id, value in prices.items():
            m = _PRICE.match(_str(value))
            if not isinstance(item_id, int) or not m:
                continue
            points = [(int(d), int(p)) for d, p in _HIST.findall(_str(history.get(item_id)))]
            items[item_id] = {"price": int(m.group(1)), "quantity": int(m.group(2)), "history": sorted(points)}
        out[str(realm)] = {
            "scanned": _num(b.get("scanned")),
            "count": int(_num(b.get("count"), len(items))),
            "prices": items,
            "names": {k: v for k, v in names.items() if isinstance(k, int) and isinstance(v, str)},
        }
    return out


def normalize_waypoints(raw):
    out = []
    for p in _list(raw):
        p = _dict(p)
        if _num(p.get("map")) and isinstance(p.get("x"), (int, float)) and isinstance(p.get("y"), (int, float)):
            out.append(
                {
                    "map": int(p["map"]),
                    "x": round(float(p["x"]), 1),
                    "y": round(float(p["y"]), 1),
                    "title": _str(p.get("title")),
                    "zone": _str(p.get("zone")),
                }
            )
    return out


def _top_spells(detail, count=5):
    """Sorts principaux d'un joueur (identifiants du jeu) : dégâts, soins, lancers, ratés / parés / esquivés."""
    spells = []
    for key, s in _dict(_dict(detail).get("spells")).items():
        s = _dict(s)
        spells.append(
            {
                "spell": key,
                "damage": int(_num(s.get("d"))),
                "healing": int(_num(s.get("h"))),
                "casts": int(_num(s.get("ca"))),
                "crits": int(_num(s.get("cr"))),
                "missed": int(_num(s.get("ms")) + _num(s.get("rs")) + _num(s.get("im"))),
                "parried": int(_num(s.get("pa"))),
                "dodged": int(_num(s.get("dg"))),
            }
        )
    spells.sort(key=lambda s: (s["damage"] + s["healing"], s["casts"]), reverse=True)
    return spells[:count]


def normalize_meter(raw):
    """Combats du compteur (25 derniers) et ceux du mode Raid (tous), du plus ancien au plus récent, sans doublon."""
    raw = _dict(raw)
    fights, seen = [], set()
    for f in _list(raw.get("fights")) + _list(raw.get("raid")):
        f = _dict(f)
        stamp = (_num(f.get("t")), _num(f.get("damage")), _num(f.get("healing")))
        if stamp in seen:
            continue
        seen.add(stamp)
        duration = _num(f.get("duration"))
        details = _dict(f.get("details"))
        rows = []
        for r in _list(f.get("rows")):
            r = _dict(r)
            damage, healing = _num(r.get("damage")), _num(r.get("healing"))
            detail = _dict(details.get(_str(r.get("name"))))
            row = {
                "name": _str(r.get("name")),
                "class": _str(r.get("class")),
                "damage": int(damage),
                "healing": int(healing),
                "dps": round(damage / duration) if duration else None,
                "hps": round(healing / duration) if duration else None,
            }
            if detail:
                row["casts"] = int(_num(detail.get("casts")))
                row["active_seconds"] = int(_num(detail.get("act")))
                row["spells"] = _top_spells(detail)
            rows.append(row)
        fights.append(
            {
                "date": _date(_num(f.get("t"))),
                "t": _num(f.get("t")),
                "duration": duration,
                "zone": _str(f.get("zone")),
                "boss": _str(f.get("boss")),
                "raid": f.get("raid") is True,
                "source": "compteur du jeu" if f.get("mode") == "blizzard" else "compteur de l'addon",
                "damage": int(_num(f.get("damage"))),
                "healing": int(_num(f.get("healing"))),
                "me": _str(f.get("me")),
                "rows": rows,
            }
        )
    fights.sort(key=lambda f: f["t"])
    return fights


def normalize_account(raw):
    db = _dict(raw)
    return {
        "players": normalize_players(db.get("players")),
        "auction": normalize_auction(db.get("auction")),
        "waypoints": normalize_waypoints(db.get("waypoints")),
        "meter": normalize_meter(db.get("meter")),
        "settings": _dict(db.get("settings")),
    }


# --------------------------------------------------------------------------- prix pour Market (addon_data)
def _addon_file(wow_path):
    files = glob.glob(os.path.join(wow_path or "", "WTF", "Account", "*", "SavedVariables", "HermesAssistant.lua"))
    return max(files, key=os.path.getmtime) if files else None


def pick_realm(auction, realm=""):
    """Clé de royaume la plus proche du personnage (« Hyjal », « Hyjal-Horde »…), sinon le scan le plus récent."""
    if not auction:
        return None
    wanted = re.sub(r"[\s'\-]", "", realm or "").lower()
    for key in sorted(auction, key=lambda k: -auction[k]["scanned"]):
        if wanted and re.sub(r"[\s'\-]", "", key.split("-")[0]).lower() == wanted:
            return key
    return max(auction, key=lambda k: auction[k]["scanned"])


def hermes_prices(wow_path, realm=""):
    """({item_id: {"price", "quantity", "history"}}, date du fichier, noms) depuis les scans de l'addon."""
    path = _addon_file(wow_path)
    if not path:
        return {}, None, {}
    try:
        from lua_parser import parse_lua_file

        with open(path, encoding="utf-8", errors="replace") as f:
            raw = parse_lua_file(f.read()).get(DB_VARIABLE)
    except (OSError, ValueError, IndexError):
        return {}, None, {}
    auction = normalize_auction(_dict(raw).get("auction"))
    key = pick_realm(auction, realm)
    if not key:
        return {}, None, {}
    block = auction[key]
    return block["prices"], block["scanned"] or os.path.getmtime(path), block["names"]
