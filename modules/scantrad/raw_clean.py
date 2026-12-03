"""Préparer un raw : rendre exploitable une page photographiée ou mal numérisée **avant** la traduction.

Un raw « public » est souvent une photo de magazine : page de travers, papier jauni, éclairage inégal, bruit JPEG,
petite définition, bandeau du site qui l'a publié. Les équipes de scantrad le passent à la main dans un logiciel de
retouche (niveaux, redressement, débruitage, agrandissement). Ce module fait les mêmes étapes, chacune réglable et
désactivable :

1. **bandes** : retire les bandes sombres ou unies des bords (bandeau de site, fond autour de la photo) ;
2. **redresser** : mesure l'inclinaison des traits de cases (Hough) et la corrige (jusqu'à ±5°) ;
3. **papier** : divise par le fond estimé (grand flou de l'image) : le papier devient blanc et l'éclairage égal ;
4. **niveaux** : point noir et point blanc d'après l'histogramme, plus un gamma ;
5. **débruiter** : filtre « non-local means » d'OpenCV, réglable (0 = désactivé) ;
6. **agrandir** : à la hauteur voulue (Lanczos), puis netteté (masque flou).

Ensuite, si PhotoCraft (suite libre ArtCraft) est installé, **finition PhotoCraft** facultative : sa réduction de
bruit avec suppression des artefacts JPEG, puis son masque flou, par `photocraft-cli run` (sans fenêtre).

Ce que ce module ne fait pas : redessiner le dessin caché sous du texte ou sous un logo (outil « Reconstruire »
du mode manuel, LaMa), ni retrouver ce qu'une photo n'a pas capté. Usage personnel : voir le README.
"""
from __future__ import annotations

import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np


@dataclass
class RawOptions:
    bands: bool = True
    deskew: bool = True
    paper: bool = True
    levels: bool = True
    gamma: float = 1.0          # < 1 : plus sombre, > 1 : plus clair
    denoise: int = 6            # force du débruitage (0 à 20)
    height: int = 2000          # hauteur visée en pixels (0 = garder la taille)
    sharpen: float = 0.6        # force du masque flou (0 à 2)
    color: bool = False         # garder la couleur (pages couleur) ; sinon niveaux de gris
    photocraft: bool = False    # finition par PhotoCraft si installé

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> RawOptions:
        data = data or {}
        out = cls()
        for key, default in asdict(cls()).items():
            if key not in data or data[key] is None or data[key] == "":
                continue
            value = data[key]
            if isinstance(default, bool):
                setattr(out, key, value is True or str(value).lower() in ("1", "true", "on", "oui"))
            elif isinstance(default, int):
                setattr(out, key, int(float(value)))
            else:
                setattr(out, key, float(value))
        out.gamma = min(3.0, max(0.3, out.gamma))
        out.denoise = min(20, max(0, out.denoise))
        out.height = 0 if out.height <= 0 else min(6000, max(400, out.height))
        out.sharpen = min(2.0, max(0.0, out.sharpen))
        return out


# ---------------------------------------------------------------- étapes
def crop_bands(gray: np.ndarray, dark: int = 80, flat: float = 4.0, max_part: float = 0.2) -> tuple[int, int, int, int]:
    """Cadre (haut, bas, gauche, droite) sans les bandes sombres ou unies des bords (au plus 20 % par côté)."""
    h, w = gray.shape

    def trim(lines: np.ndarray, limit: int) -> int:
        med = np.median(lines, axis=1)
        std = lines.std(axis=1)
        n = 0
        while n < limit and (med[n] < dark or std[n] < flat):
            n += 1
        return n

    top = trim(gray, int(h * max_part))
    bottom = trim(gray[::-1], int(h * max_part))
    left = trim(gray.T, int(w * max_part))
    right = trim(gray.T[::-1], int(w * max_part))
    return top, h - bottom, left, w - right


def skew_angle(gray: np.ndarray, max_deg: float = 5.0) -> float:
    """Inclinaison (degrés) mesurée sur les longs traits presque horizontaux ou verticaux (bords de cases)."""
    small = gray
    scale = 1.0
    if max(gray.shape) > 1400:
        scale = 1400 / max(gray.shape)
        small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    edges = cv2.Canny(small, 50, 150)
    min_len = int(min(small.shape) * 0.25)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 720, threshold=120, minLineLength=min_len, maxLineGap=6)
    if lines is None:
        return 0.0
    angles = []
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        a = float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
        for ref in (0.0, 90.0, -90.0, 180.0, -180.0):
            if abs(a - ref) <= max_deg:
                angles.append(a - ref)
                break
    if len(angles) < 3:
        return 0.0
    return float(np.median(angles))


def rotate(image: np.ndarray, angle: float) -> np.ndarray:
    h, w = image.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    border = (255, 255, 255) if image.ndim == 3 else 255
    return cv2.warpAffine(image, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=border)


def flatten_paper(gray: np.ndarray) -> np.ndarray:
    """Divise par le fond (fermeture + grand flou sur une image réduite) : papier blanc, éclairage égal."""
    h, w = gray.shape
    scale = 600 / max(h, w)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray.copy()
    k = max(7, (min(small.shape) // 10) | 1)
    bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = cv2.GaussianBlur(bg, (0, 0), k / 2)
    bg = cv2.resize(bg, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    out = gray.astype(np.float32) / np.maximum(bg, 1.0) * 255.0
    return np.clip(out, 0, 255).astype(np.uint8)


def auto_levels(gray: np.ndarray, gamma: float = 1.0, low_pct: float = 3.0, high_pct: float = 92.0) -> np.ndarray:
    """Point noir au 3e centile, point blanc au 92e (le papier domine une page de manga), puis gamma."""
    lo, hi = np.percentile(gray, [low_pct, high_pct])
    if hi - lo < 20:
        return gray
    lut = np.clip((np.arange(256, dtype=np.float32) - lo) / (hi - lo), 0, 1) ** (1.0 / gamma) * 255.0
    return cv2.LUT(gray, lut.astype(np.uint8))


def unsharp(image: np.ndarray, amount: float, radius: float = 1.2) -> np.ndarray:
    if amount <= 0:
        return image
    blur = cv2.GaussianBlur(image, (0, 0), radius)
    return cv2.addWeighted(image, 1 + amount, blur, -amount, 0)


def prepare(image: np.ndarray, options: RawOptions | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    """Applique les étapes choisies à une image BGR ; rend l'image (BGR) et le compte rendu de chaque étape."""
    o = options or RawOptions()
    report: dict[str, Any] = {"taille_avant": [int(image.shape[1]), int(image.shape[0])], "etapes": []}
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    work = image if o.color else gray
    if o.bands:
        top, bottom, left, right = crop_bands(gray)
        if (top, bottom, left, right) != (0, gray.shape[0], 0, gray.shape[1]):
            work, gray = work[top:bottom, left:right], gray[top:bottom, left:right]
            report["etapes"].append(f"bandes retirées : haut {top}, bas {image.shape[0] - bottom}, gauche {left}, "
                                    f"droite {image.shape[1] - right} px")
    if o.deskew:
        angle = skew_angle(gray)
        if abs(angle) >= 0.15:
            work, gray = rotate(work, angle), rotate(gray, angle)
            report["etapes"].append(f"redressée de {angle:+.2f}°")
        else:
            report["etapes"].append("déjà droite")
    if o.color:
        lab = cv2.cvtColor(work, cv2.COLOR_BGR2LAB)
        light = lab[:, :, 0]
    else:
        light = work
    if o.paper:
        light = flatten_paper(light)
        report["etapes"].append("papier blanchi, éclairage égalisé")
    if o.levels:
        light = auto_levels(light, o.gamma)
        report["etapes"].append(f"niveaux automatiques (gamma {o.gamma:g})")
    if o.denoise:
        light = cv2.fastNlMeansDenoising(light, None, h=float(o.denoise), templateWindowSize=7, searchWindowSize=21)
        report["etapes"].append(f"débruitée (force {o.denoise})")
    if o.color:
        lab[:, :, 0] = light
        work = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    else:
        work = light
    if o.height and work.shape[0] != o.height:
        f = o.height / work.shape[0]
        work = cv2.resize(work, None, fx=f, fy=f, interpolation=cv2.INTER_LANCZOS4 if f > 1 else cv2.INTER_AREA)
        report["etapes"].append(f"{'agrandie' if f > 1 else 'réduite'} à {work.shape[1]} × {work.shape[0]} px")
    if o.sharpen:
        work = unsharp(work, o.sharpen)
        report["etapes"].append(f"netteté {o.sharpen:g}")
    out = work if work.ndim == 3 else cv2.cvtColor(work, cv2.COLOR_GRAY2BGR)
    report["taille_apres"] = [int(out.shape[1]), int(out.shape[0])]
    return out, report


# ---------------------------------------------------------------- finition PhotoCraft (ArtCraft)
def photocraft_cli() -> str:
    """Chemin de `photocraft-cli` installé par l'onglet ArtCraft du Hub, ou ""."""
    try:
        from modules.artcraft.suite import DATA_DIR, REPO_ROOT, Suite
    except ImportError:
        return ""
    try:
        _exe, cli = Suite(REPO_ROOT / DATA_DIR).find_exe("photocraft")
    except Exception:  # noqa: BLE001 — suite absente ou illisible : pas de finition
        return ""
    return cli or ""


PHOTOCRAFT_STEPS: list[tuple[str, dict[str, Any]]] = [
    ("filter.noise.reduceNoise", {"strength": 5, "preserveDetails": 70, "reduceColorNoise": 50,
                                  "sharpenDetails": 20, "removeJpegArtifact": True}),
    ("filter.sharpen.unsharpMask", {"amount": 60, "radius": 1.0, "threshold": 2}),
]


def photocraft_command(cli: str, source: Path, target: Path,
                       steps: list[tuple[str, dict[str, Any]]] = PHOTOCRAFT_STEPS) -> list[str]:
    import json

    args = [cli, "run", str(source)]
    for command, params in steps:
        args += ["--cmd", command, "--params", json.dumps(params)]
    return [*args, "--out", str(target)]


def photocraft_finish(source: Path, target: Path, cli: str | None = None, timeout_s: float = 300) -> str:
    """Passe la page dans PhotoCraft ; rend un message (vide si tout va bien)."""
    cli = cli if cli is not None else photocraft_cli()
    if not cli:
        return "PhotoCraft n'est pas installé (onglet Outils › ArtCraft) : finition sautée"
    try:
        done = subprocess.run(photocraft_command(cli, source, target), capture_output=True, text=True,  # noqa: S603
                              timeout=timeout_s, encoding="utf-8", errors="replace", check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"PhotoCraft : {type(exc).__name__}"
    if done.returncode != 0 or not target.is_file():
        return "PhotoCraft : " + (done.stderr.strip().splitlines() or ["échec"])[-1][:300]
    return ""
