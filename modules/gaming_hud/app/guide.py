"""Guide de démarrage : proposé au premier lancement (facultatif), rouvrable depuis les Paramètres généraux.

Il explique en quelques pages ce que fait l'appli, l'addon à installer, et surtout quel assistant IA choisir selon
la machine : la carte graphique et la mémoire sont détectées en local (nvidia-smi, mémoire de Windows), rien n'est
envoyé. Les modèles conseillés existent dans la bibliothèque d'Ollama (tailles lues dans son registre le 10/12/2026).
"""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import threading

import pygame
from theme import C

OLLAMA_URL = "https://ollama.com/download"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
# Mémoire unifiée (processeur et carte graphique partagent la même mémoire) : Ryzen AI Max (Radeon 8060S / 8050S).
UNIFIED_GPU = re.compile(r"Radeon\(TM\)? 80[56]0S", re.I)

# (modèle Ollama, taille du téléchargement en Go, rôle) ; les « mélanges d'experts » (MoE) n'activent qu'une petite
# partie du modèle à chaque mot : grands et rapides, à condition d'avoir la mémoire pour les charger.
MODELS = {
    "qwen3:1.7b": (1.4, "très petit, pour dépanner"),
    "qwen3:4b": (2.5, "petit et correct"),
    "qwen3:8b": (5.2, "bon équilibre"),
    "qwen3:14b": (9.3, "plus précis"),
    "gpt-oss:20b": (13.8, "mélange d'experts, rapide"),
    "qwen3:30b": (18.6, "mélange d'experts (3 milliards actifs), rapide et précis"),
    "gpt-oss:120b": (65.4, "mélange d'experts, très grand"),
}


# --------------------------------------------------------------------------- détection du matériel
def _ram_gb():
    if sys.platform != "win32":
        try:
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
        except (ValueError, OSError, AttributeError):
            return 0.0

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(MemoryStatus)
    try:
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    except (AttributeError, OSError):
        return 0.0
    return status.ullTotalPhys / 1024**3


def _run(args, timeout=6):
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
        return out.stdout if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _nvidia():
    """[(nom, Go de mémoire vidéo)] des cartes NVIDIA, par nvidia-smi (installé avec le pilote)."""
    gpus = []
    for line in _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]).splitlines():
        name, _, mem = line.rpartition(",")
        try:
            gpus.append((name.strip(), float(mem) / 1024))
        except ValueError:
            continue
    return gpus


def _other_gpus():
    """Noms des autres cartes graphiques (Windows) ; leur mémoire n'est pas lue de façon fiable."""
    if sys.platform != "win32":
        return []
    out = _run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"])
    return [n.strip() for n in out.splitlines() if n.strip() and "nvidia" not in n.lower()]


def detect():
    """Matériel utile au choix du modèle : mémoire, cartes NVIDIA (avec mémoire vidéo), autres cartes, cœurs."""
    nvidia = _nvidia()
    others = [] if nvidia else _other_gpus()
    return {
        "ram": round(_ram_gb(), 1),
        "nvidia": nvidia,
        "others": others,
        "threads": os.cpu_count() or 0,
        "unified": any(UNIFIED_GPU.search(n) for n in others),
    }


def recommend(hw):
    """Profil conseillé : {"title", "models": [noms], "lines": [explications]} selon la machine détectée."""
    ram = hw.get("ram") or 0
    cards = hw.get("nvidia") or []
    vram = sum(m for _, m in cards)  # Ollama répartit un modèle sur plusieurs cartes NVIDIA
    if hw.get("unified"):
        models = ["qwen3:30b", "gpt-oss:20b"] + (["gpt-oss:120b"] if ram >= 96 else [])
        return {
            "title": "Mémoire unifiée : les « mélanges d'experts » sont faits pour vous",
            "models": models,
            "lines": [
                "La carte graphique utilise la mémoire de l'ordinateur : de grands modèles tiennent.",
                "Prenez un mélange d'experts : seule une petite partie travaille à chaque mot, il reste "
                "rapide. Les grands modèles « denses » (27B, 70B) y sont lents.",
            ],
        }
    if vram >= 20:
        return {
            "title": (
                f"{len(cards)} cartes graphiques, {vram:.0f} Go au total : confortable"
                if len(cards) > 1
                else f"Carte graphique de {vram:.0f} Go : confortable"
            ),
            "models": ["qwen3:30b", "gpt-oss:20b"],
            "lines": [
                "Le modèle tient entier dans la carte graphique : réponses rapides.",
                "Le jeu partage la carte : fermez le modèle (Ollama le libère après 5 min) si le jeu rame.",
            ],
        }
    if vram >= 12:
        return {
            "title": f"Carte graphique de {vram:.0f} Go",
            "models": ["gpt-oss:20b", "qwen3:14b", "qwen3:8b"],
            "lines": [
                "gpt-oss:20b tient tout juste ; qwen3:14b laisse de la place au jeu.",
                "En jouant, le jeu prend 2 à 4 Go de la carte : prenez qwen3:8b si tout rame.",
            ],
        }
    if vram >= 6:
        return {
            "title": f"Carte graphique de {vram:.0f} Go",
            "models": ["qwen3:8b", "qwen3:4b"],
            "lines": ["qwen3:8b tient dans la carte hors jeu ; en jouant, qwen3:4b est plus sûr."],
        }
    if ram >= 32:
        return {
            "title": "Sans carte graphique utilisable : le processeur fera le travail",
            "models": ["qwen3:30b", "qwen3:4b"],
            "lines": [
                "Sur processeur, un mélange d'experts comme qwen3:30b reste utilisable (il faut 32 Go de "
                "mémoire). Mesuré sur un processeur de 6 cœurs (i7-8700K) : environ 14 jetons (morceaux de mots) "
                "par seconde, "
                "plus vite que qwen3:4b (12) tout en répondant mieux.",
                "Comptez quelques mots par seconde : posez des questions courtes, ou utilisez un autre "
                "PC (voir la page « Un autre ordinateur »).",
            ],
        }
    if ram >= 12:
        return {
            "title": "Petite machine : un petit modèle sur le processeur",
            "models": ["qwen3:4b", "qwen3:1.7b"],
            "lines": [
                "qwen3:4b tourne sur le processeur avec 16 Go de mémoire, lentement mais sûrement.",
                "Pour mieux, utilisez un modèle sur un autre PC ou un service en ligne (page suivante).",
            ],
        }
    return {
        "title": "Machine très légère",
        "models": ["qwen3:1.7b"],
        "lines": [
            "Un modèle local sera très limité : préférez un autre PC de la maison ou un service en ligne "
            "compatible OpenAI (page suivante).",
            "Tout le reste de l'appli marche sans assistant IA.",
        ],
    }


def hardware_line(hw):
    parts = [f"Mémoire : {hw.get('ram', 0):.0f} Go", f"processeur : {hw.get('threads', 0)} fils"]
    for name, mem in hw.get("nvidia") or []:
        parts.append(f"{name} ({mem:.0f} Go)")
    for name in hw.get("others") or []:
        parts.append(name)
    if not hw.get("nvidia") and not hw.get("others"):
        parts.append("aucune carte graphique détectée")
    return "  ·  ".join(parts)


# --------------------------------------------------------------------------- pages
def pages(hw):
    """[(titre, [lignes])] ; une ligne commençant par « $ » est une commande, par « - » un point de liste."""
    rec = recommend(hw) if hw else None
    first = (rec or {}).get("models", ["qwen3:4b"])[0]
    ai = [hardware_line(hw) if hw else "Détection du matériel en cours…", ""]
    if rec:
        ai += [rec["title"], *[f"- {line}" for line in rec["lines"]], ""]
        ai += ["Modèles conseillés (Ollama) :"]
        ai += [f"- {name} : {str(MODELS[name][0]).replace('.', ',')} Go, {MODELS[name][1]}" for name in rec["models"]]
    ai += [
        "",
        "Comment ça marche : le modèle est un gros fichier chargé en mémoire ; plus il est grand, mieux il "
        "répond, mais plus il lui faut de mémoire et de calcul. Sur une carte graphique il écrit vite ; sur le "
        "processeur, plusieurs fois moins vite. Un « mélange d'experts » (MoE) n'active qu'une petite partie de "
        "lui-même à chaque mot : grand mais rapide, il demande seulement la mémoire pour le charger.",
    ]
    return [
        (
            "Bienvenue",
            [
                "WoW Assistant lit ce que le jeu et ses addons écrivent sur le disque et l'affiche ici et en overlay.",
                "Il ne touche jamais au jeu, n'envoie rien, et marche sans compte.",
                "",
                "Ce guide prend deux minutes : l'addon, puis l'assistant IA (facultatif).",
                "Vous pouvez le rouvrir à tout moment : Paramètres généraux > Jeu > Guide de démarrage.",
            ],
        ),
        (
            "1. L'addon du jeu",
            [
                "- Paramètres généraux > Jeu : vérifiez le dossier de World of Warcraft (détecté seul en général).",
                "- Cliquez « Installer / mettre à jour les addons » : ils sont copiés dans chaque version trouvée.",
                "- Dans le jeu, tapez /reload : le personnage apparaît ici dès que le jeu écrit ses fichiers.",
                "",
                "Le jeu n'écrit qu'à la déconnexion, au /reload ou avec /ha save : c'est normal d'attendre un peu.",
            ],
        ),
        ("2. L'assistant IA : quel modèle pour votre PC ?", ai),
        (
            "3. Installer le modèle (Ollama)",
            [
                f"- Installez Ollama (gratuit) : {OLLAMA_URL}",
                "- Ouvrez un terminal (touche Windows, tapez « terminal ») et téléchargez le modèle :",
                f"$ ollama pull {first}",
                "- Paramètres généraux > Assistant IA : choisissez « Serveur API », adresse "
                "http://127.0.0.1:11434/v1 (Ollama), puis le modèle dans la liste.",
                "- Posez une question dans l'onglet Personnage ou dans l'overlay : la réponse s'appuie sur vos "
                "vraies données.",
                "",
                "LM Studio, vLLM ou llama.cpp marchent aussi : toute adresse compatible OpenAI convient.",
            ],
        ),
        (
            "4. Un autre ordinateur, ou rien du tout",
            [
                "- Autre PC de la maison (carte graphique, DGX Spark, Ryzen AI Max, Mac) : lancez Ollama dessus avec "
                "OLLAMA_HOST=0.0.0.0, puis mettez son adresse (http://IP-du-PC:11434/v1) dans l'Assistant IA.",
                "- Service en ligne compatible OpenAI : son adresse et votre clé dans l'Assistant IA ; vos questions "
                "et les données envoyées quittent alors votre PC.",
                "- Hermes Agent (onglet Hermes) : un agent plus complet, qui peut chercher sur le web.",
                "",
                "Sans assistant IA, tout le reste marche : fiches, quêtes, sacs, métiers, overlay, rapports.",
            ],
        ),
        (
            "5. Voix et overlay",
            [
                "- Dictée : elle passe sur le processeur s'il n'y a pas de carte NVIDIA, sans rien régler "
                "(modèle « small » par défaut ; « tiny » ou « base » sur une petite machine).",
                "- Lecture à voix haute : la voix de Windows, sans rien installer.",
                "- Overlay : bouton « Overlay » en haut ; les fenêtres se placent au-dessus du jeu, clics traversants.",
                "- La vue 3D du personnage est désactivée par défaut : elle demande une carte graphique.",
                "",
                "Bon jeu ! Un problème : Paramètres généraux > Jeu > Signaler un problème.",
            ],
        ),
    ]


# --------------------------------------------------------------------------- fenêtre
def open_guide(ui):
    """Ouvre le guide en fenêtre modale et lance la détection du matériel en arrière-plan."""
    m = {"type": "guide", "page": 0, "hw": None}

    def probe():
        m["hw"] = detect()

    threading.Thread(target=probe, daemon=True).start()
    ui.modal = m
    return m


def draw(ui, m):
    w, h = min(980, ui.W - 80), min(620, ui.H - 80)
    rect = pygame.Rect((ui.W - w) // 2, (ui.H - h) // 2, w, h)
    ui.frame(rect, "Guide de démarrage")
    all_pages = pages(m.get("hw"))
    m["page"] = max(0, min(m.get("page", 0), len(all_pages) - 1))
    title, lines = all_pages[m["page"]]
    x, y = rect.x + 32, rect.y + 52
    ui.text(title, "medium", "gold", (x, y), shadow=True)
    ui.text(f"{m['page'] + 1} / {len(all_pages)}", "small", "gray", (rect.right - 32, y + 4), anchor="topright")
    y += 44
    width = w - 64
    for line in lines:
        if not line:
            y += 10
            continue
        if line.startswith("$ "):
            box = pygame.Rect(x + 16, y, ui.width(line[2:], "small") + 24, 28)
            pygame.draw.rect(ui.screen, (14, 14, 18), box, border_radius=4)
            pygame.draw.rect(ui.screen, C["gold"], box, 1, border_radius=4)
            ui.text(line[2:], "small", "text", (box.x + 12, box.y + 4))
            y += 36
            continue
        bullet = line.startswith("- ")
        body = line[2:] if bullet else line
        indent = 22 if bullet else 0
        for k, part in enumerate(ui.wrap(body, "small", width - indent)):
            if bullet and k == 0:
                pygame.draw.circle(ui.screen, C["gold"], (x + 7, y + 11), 3)
            ui.text(part, "small", "text" if bullet else "light_gray", (x + indent, y))
            y += 24
        y += 2
    bottom = rect.bottom - 58
    ui.text("Proposé une seule fois ; à rouvrir dans Paramètres généraux > Jeu.", "tiny", "gray", (x, bottom + 12))

    def go(step):
        m["page"] += step

    if m["page"] > 0:
        ui.pill((rect.right - 32 - 420, bottom, 130, 38), "Précédent", False, lambda: go(-1))
    if m["page"] < len(all_pages) - 1:
        ui.pill((rect.right - 32 - 280, bottom, 130, 38), "Suivant", True, lambda: go(1))
    ui.pill((rect.right - 32 - 140, bottom, 140, 38), "Fermer", False, lambda: _close(ui))


def _close(ui):
    ui.settings.set("guide.seen", True)  # proposé une fois : on le rouvre depuis les Paramètres généraux
    ui.settings.save()
    ui.close_modal()
