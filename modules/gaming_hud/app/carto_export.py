"""
« Exporter mes cartes » : les cartes du Cartographe (trajets enregistrés en jeu), dessinées en SVG sur le PC.

Lit CartographeDB (SavedVariables de chaque compte et de chaque version du jeu, lecture seule). Une carte par
endroit (carte du jeu « m<id> » ou instance en coordonnées du monde « w<id> ») : les trajets en traits de couleur,
les repères (boss, victoires, morts, notes), les cases explorées en fond. Une page index.html les rassemble.

Rien n'est envoyé. Les noms des personnages (champ `char` des trajets) ne sont jamais écrits dans les fichiers.
"""

import glob
import html
import os
import re
import time

from lua_parser import LuaParseError, parse_lua_file
from snapcache import version_label

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT_DIR = os.path.join(HERE, "exports", "cartographe")
COLORS = ("#ffd14d", "#73ccff", "#99ff80", "#ff80bf", "#cca6ff", "#ff9959")
MARKS = {
    "boss": ("#ff6650", "Boss"),
    "victoire": ("#ffd933", "Victoire"),
    "mort": ("#bfbfbf", "Mort"),
    "note": ("#80e6ff", "Note"),
}
CELL = {"map": 2, "world": 8}
WIDTH, HEIGHT, PAD = 900, 640, 30


def _items(t):
    if isinstance(t, dict):
        return list(t.items())
    if isinstance(t, list):
        return list(enumerate(t, 1))
    return []


def _values(t):
    return [v for _, v in sorted(_items(t), key=lambda kv: kv[0] if isinstance(kv[0], int) else 0)]


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def project(space, x, y):
    """Mêmes axes que l'addon (MapView.Project) : u vers la droite, v vers le bas."""
    if space == "world":
        return -x, -y
    return x * 1.5, y


def places_of(db, flavor=None):
    """Endroits d'une base CartographeDB : {key: {zone, space, segs: [(trace_index, [(x, y)…])], marks, cells}}."""
    out = {}
    if not isinstance(db, dict):
        return out
    for ti, trace in enumerate(_values(db.get("traces")), 1):
        if not isinstance(trace, dict) or (flavor and trace.get("flavor") not in (None, flavor)):
            continue
        for seg in _values(trace.get("segments")):
            if not isinstance(seg, dict) or not isinstance(seg.get("key"), str):
                continue
            nums = [_num(v) for v in _values(seg.get("pts"))]
            pts = [
                (nums[i], nums[i + 1])
                for i in range(0, len(nums) - 1, 2)
                if nums[i] is not None and nums[i + 1] is not None
            ]
            if len(pts) < 2:
                continue
            p = out.setdefault(
                seg["key"],
                {
                    "zone": None,
                    "space": seg.get("space") or "map",
                    "segs": [],
                    "marks": [],
                    "cells": [],
                    "traces": set(),
                },
            )
            p["zone"] = p["zone"] or seg.get("zone")
            p["segs"].append((ti, pts))
            p["traces"].add(ti)
        for m in _values(trace.get("marks")):
            if isinstance(m, dict) and m.get("key") in out and _num(m.get("x")) is not None:
                out[m["key"]]["marks"].append({"kind": m.get("kind"), "text": m.get("text"), "x": m["x"], "y": m["y"]})
    explored = db.get("explored") if isinstance(db.get("explored"), dict) else {}
    for fl, book in _items(explored):
        if flavor and fl != flavor:
            continue
        for key, e in _items(book):
            if not isinstance(e, dict) or not isinstance(key, str):
                continue
            p = out.setdefault(
                key,
                {
                    "zone": e.get("zone"),
                    "space": e.get("space") or "map",
                    "segs": [],
                    "marks": [],
                    "cells": [],
                    "traces": set(),
                },
            )
            for cell, _ in _items(e.get("cells")):
                mm = re.match(r"^(-?\d+):(-?\d+)$", str(cell))
                if mm:
                    p["cells"].append((int(mm.group(1)), int(mm.group(2))))
    return out


def svg(place, title=""):
    """Dessin SVG d'un endroit (texte), cadré sur tout ce qui y a été parcouru."""
    space = place["space"]
    size = CELL.get(space, 2)
    pts = [project(space, x, y) for _, seg in place["segs"] for x, y in seg]
    pts += [project(space, m["x"], m["y"]) for m in place["marks"]]
    pts += [project(space, (cx + 0.5) * size, (cy + 0.5) * size) for cx, cy in place["cells"]]
    if not pts:
        return None
    u0, u1 = min(p[0] for p in pts), max(p[0] for p in pts)
    v0, v1 = min(p[1] for p in pts), max(p[1] for p in pts)
    du, dv = max(u1 - u0, 1e-3), max(v1 - v0, 1e-3)
    scale = min((WIDTH - 2 * PAD) / du, (HEIGHT - 2 * PAD - 30) / dv)
    ox = PAD + ((WIDTH - 2 * PAD) - du * scale) / 2
    oy = PAD + 30 + ((HEIGHT - 2 * PAD - 30) - dv * scale) / 2

    def at(x, y):
        u, v = project(space, x, y)
        return round(ox + (u - u0) * scale, 1), round(oy + (v - v0) * scale, 1)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#0d0b09"/>',
        f'<text x="{WIDTH / 2}" y="30" fill="#ffd166" font-family="sans-serif" font-size="20" '
        f'text-anchor="middle">{html.escape(title or place.get("zone") or "?")}</text>',
    ]
    cw = max(1.5, size * scale * (1.5 if space == "map" else 1))
    ch = max(1.5, size * scale)
    for cx, cy in place["cells"]:
        x, y = at((cx + 0.5) * size, (cy + 0.5) * size)
        parts.append(
            f'<rect x="{x - cw / 2:.1f}" y="{y - ch / 2:.1f}" width="{cw:.1f}" height="{ch:.1f}" '
            'fill="#d9bf80" fill-opacity="0.16"/>'
        )
    for ti, seg in place["segs"]:
        line = " ".join(f"{a},{b}" for a, b in (at(x, y) for x, y in seg))
        parts.append(
            f'<polyline points="{line}" fill="none" stroke="{COLORS[(ti - 1) % len(COLORS)]}" '
            'stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'
        )
    for m in place["marks"]:
        color, label = MARKS.get(m.get("kind"), MARKS["note"])
        x, y = at(m["x"], m["y"])
        text = html.escape(str(m.get("text") or label))
        parts.append(
            f'<circle cx="{x}" cy="{y}" r="6" fill="{color}" stroke="#000" stroke-width="1"/>'
            f'<text x="{x + 9}" y="{y + 4}" fill="{color}" font-family="sans-serif" font-size="12">{text}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def collect(game_dirs):
    """[(version, key, place)] pour chaque version du jeu et chaque endroit enregistré."""
    found = []
    for game_dir in game_dirs:
        label = version_label(os.path.basename(os.path.normpath(game_dir)).lower()) or os.path.basename(game_dir)
        for path in sorted(
            glob.glob(os.path.join(game_dir, "WTF", "Account", "*", "SavedVariables", "Cartographe.lua"))
        ):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    db = parse_lua_file(f.read()).get("CartographeDB")
            except (OSError, ValueError, IndexError, LuaParseError):
                continue
            for key, place in sorted(places_of(db).items()):
                found.append((label, key, place))
    return found


def _slug(text):
    text = re.sub(r"[^\w\-]+", "_", str(text or "carte"), flags=re.UNICODE).strip("_")
    return text[:60] or "carte"


def write(game_dirs, out_dir=EXPORT_DIR):
    """Écrit un SVG par endroit et index.html ; renvoie (dossier, nombre de cartes). Rien n'est envoyé."""
    import atomic_io

    stamp = time.strftime("%Y%m%d_%H%M%S")
    folder = os.path.join(out_dir, stamp)
    os.makedirs(folder, exist_ok=True)
    rows = []
    for label, key, place in collect(game_dirs):
        drawing = svg(place, f"{place.get('zone') or key} — {label}")
        if not drawing:
            continue
        name = f"{_slug(label)}_{_slug(place.get('zone'))}_{_slug(key)}.svg"
        atomic_io.write_atomic(os.path.join(folder, name), drawing + "\n")
        n = sum(len(seg) for _, seg in place["segs"])
        rows.append(
            f'<figure><img src="{html.escape(name)}" alt=""><figcaption>{html.escape(str(place.get("zone") or key))}'
            f" — {html.escape(label)} · {len(place['traces'])} trajet(s), {n} positions, "
            f"{len(place['marks'])} repère(s)</figcaption></figure>"
        )
    page = (
        '<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><title>Mes cartes — Cartographe</title>'
        "<style>body{background:#14110d;color:#e8dcc0;font-family:sans-serif;margin:24px}"
        "figure{margin:0 0 28px}img{max-width:100%;border:1px solid #6b5530}</style>"
        "<h1>Mes cartes (Cartographe)</h1>"
        + ("".join(rows) or "<p>Aucun trajet enregistré : /carto rec en jeu, puis /reload ou déconnexion.</p>")
    )
    atomic_io.write_atomic(os.path.join(folder, "index.html"), page + "\n")
    return folder, len(rows)


def summary(count):
    return f"{count} carte(s) dessinée(s)" if count else "Aucune carte : /carto rec en jeu, puis /reload"
