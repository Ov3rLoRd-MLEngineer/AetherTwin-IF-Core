"""Traits des kanji (KanjiVG) : lecture des chemins SVG, traits ramenés à quelques points, reconnaissance de
l'écriture à la main.

La reconnaissance compare les traits tracés aux traits de KanjiVG, dans l'ordre : chaque trait est ramené à
`POINTS` points, le dessin entier est recadré (même échelle en largeur et en hauteur), puis la distance moyenne
entre points donne le score. Il faut donc respecter l'ordre et le sens des traits, comme sur un dictionnaire
électronique ; un trait en plus ou en moins reste toléré (pénalité).
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np

POINTS = 8
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_CMD = re.compile(r"[MmCcSsLlZzHhVvQqTt]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _bezier(p0, p1, p2, p3, steps: int = 8) -> list[tuple[float, float]]:
    t = np.linspace(0, 1, steps + 1)[1:, None]
    pts = ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3
    return [tuple(p) for p in pts]


def path_points(d: str) -> list[tuple[float, float]]:
    """Points d'un chemin SVG de KanjiVG (commandes M, C, S, L, H, V, absolues ou relatives)."""
    tokens = _CMD.findall(d)
    pts: list[tuple[float, float]] = []
    cur = np.zeros(2)
    last_ctrl = None
    cmd = ""
    i = 0

    def num() -> float:
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    while i < len(tokens):
        if not _NUM.fullmatch(tokens[i]):
            cmd = tokens[i]
            i += 1
            if cmd in "Zz":
                continue
        rel = cmd.islower()
        c = cmd.upper()
        base = cur if rel else np.zeros(2)
        if c == "M":
            cur = base + (num(), num())
            pts.append(tuple(cur))
            cmd = "l" if rel else "L"  # coordonnées suivantes : lignes
            last_ctrl = None
        elif c == "L":
            cur = base + (num(), num())
            pts.append(tuple(cur))
            last_ctrl = None
        elif c == "H":
            cur = np.array([(cur[0] if rel else 0) + num(), cur[1]])
            pts.append(tuple(cur))
        elif c == "V":
            cur = np.array([cur[0], (cur[1] if rel else 0) + num()])
            pts.append(tuple(cur))
        elif c == "C":
            p1, p2, p3 = base + (num(), num()), base + (num(), num()), base + (num(), num())
            pts.extend(_bezier(cur, p1, p2, p3))
            last_ctrl, cur = p2, p3
        elif c == "S":
            p1 = 2 * cur - last_ctrl if last_ctrl is not None else cur
            p2, p3 = base + (num(), num()), base + (num(), num())
            pts.extend(_bezier(cur, p1, p2, p3))
            last_ctrl, cur = p2, p3
        else:  # Q, T : absents de KanjiVG ; on avance sans planter
            i += 1
    return pts


def resample(points: list[tuple[float, float]] | np.ndarray, n: int = POINTS) -> np.ndarray:
    """`n` points régulièrement espacés le long du trait."""
    p = np.asarray(points, dtype=float).reshape(-1, 2)
    if len(p) == 1:
        return np.repeat(p, n, axis=0)
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    dist = np.concatenate([[0], np.cumsum(seg)])
    if dist[-1] == 0:
        return np.repeat(p[:1], n, axis=0)
    target = np.linspace(0, dist[-1], n)
    return np.stack([np.interp(target, dist, p[:, 0]), np.interp(target, dist, p[:, 1])], axis=1)


def normalize(strokes: list[np.ndarray]) -> np.ndarray:
    """Traits (chacun POINTS×2) recadrés dans [0, 1] : même échelle en x et en y, dessin centré."""
    arr = np.stack(strokes).astype(float)
    flat = arr.reshape(-1, 2)
    lo, hi = flat.min(axis=0), flat.max(axis=0)
    size = max(float((hi - lo).max()), 1e-6)
    center = (lo + hi) / 2
    return (arr - center) / size + 0.5


def features(stroke_points: list[list[tuple[float, float]]]) -> np.ndarray:
    return normalize([resample(s) for s in stroke_points if len(s)])


class Recognizer:
    """Modèles de traits groupés par nombre de traits : {n: (caractères, tableau n×POINTS×2 par caractère)}."""

    def __init__(self, templates: dict[str, np.ndarray]):
        groups: dict[int, list[tuple[str, np.ndarray]]] = {}
        for char, feat in templates.items():
            groups.setdefault(len(feat), []).append((char, feat))
        self.groups = {n: ([c for c, _ in items], np.stack([f for _, f in items])) for n, items in groups.items()}

    def __len__(self) -> int:
        return sum(len(chars) for chars, _ in self.groups.values())

    def recognize(self, strokes: list[list[list[float]]], limit: int = 12) -> list[dict[str, Any]]:
        drawn = [s for s in strokes if isinstance(s, list) and len(s) >= 1]
        if not drawn:
            return []
        user = features([[tuple(map(float, p[:2])) for p in s] for s in drawn])
        n = len(user)
        scored: list[tuple[float, str]] = []
        for m in (n, n - 1, n + 1, n - 2, n + 2):
            if m < 1 or m not in self.groups:
                continue
            chars, feats = self.groups[m]
            k = min(n, m)
            # distance moyenne entre points, traits comparés dans l'ordre ; pénalité par trait manquant ou en trop
            dist = np.linalg.norm(feats[:, :k] - user[None, :k], axis=3).mean(axis=(1, 2))
            dist = dist + 0.12 * abs(m - n)
            for idx in np.argsort(dist)[:limit]:
                scored.append((float(dist[idx]), chars[idx]))
        scored.sort()
        seen, out = set(), []
        for score, char in scored:
            if char not in seen:
                seen.add(char)
                out.append({"kanji": char, "score": round(max(0.0, 1 - score * 2.5), 3)})
            if len(out) >= limit:
                break
        return out
