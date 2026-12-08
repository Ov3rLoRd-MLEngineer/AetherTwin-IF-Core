"""Fenêtre du Hub : `python -m core.hub_window [--port 5750]`.

Le tableau de bord s'ouvre dans sa propre fenêtre d'application (Edge ou Chrome en mode « --app », profil
`data/hub/window-profile` qui garde sa taille et sa position), avec l'icône d'AetherTwin dans la barre de titre et
la barre des tâches. Sans Edge ni Chrome, il s'ouvre dans le navigateur par défaut.

Le démon lance ce module avec `--open` (raccourci « Lancer AetherTwin ») ; il attend que le Hub réponde avant
d'ouvrir la fenêtre. Fermer la fenêtre arrête le Hub (sauf `--keep-hub`) : la fenêtre **est** le Hub pour
l'utilisateur, et la console du lanceur se ferme alors d'elle-même.
"""
from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from collections.abc import Callable
from pathlib import Path

from core.app_window import REPO_ROOT, brand_window, open_app

PROFILE = REPO_ROOT / "data" / "hub" / "window-profile"
WINDOW_SIZE = (1480, 960)
APP_ID = "AetherTwin.Hub"
TITLE = "AetherTwin — Hub"
LAUNCHER = REPO_ROOT / "Lancer AetherTwin.bat"


def wait_for_hub(port: int, timeout_s: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.3)
    return False


def open_window(port: int) -> bool:
    """Ouvre la fenêtre du Hub ; `False` si elle a dû s'ouvrir dans le navigateur par défaut."""
    url = f"http://127.0.0.1:{port}/"
    command = f'"{LAUNCHER}"' if LAUNCHER.is_file() else f'"{sys.executable}" -m core.daemon --open'
    proc = open_app(url, PROFILE, WINDOW_SIZE, APP_ID, "AetherTwin", command)
    if proc is None:
        webbrowser.open(url)
        return False
    # on attend ici que l'icône soit posée (le fil d'`open_app` ne survivrait pas à la fin du processus)
    brand_window(proc.pid, APP_ID, "AetherTwin", command)
    return True


def window_open(profile: Path = PROFILE) -> bool:
    """Vrai tant qu'un processus du navigateur tourne avec le profil de la fenêtre du Hub (`--user-data-dir`)."""
    import psutil

    marker = f"--user-data-dir={profile}".lower()
    for proc in psutil.process_iter(["cmdline"]):
        try:
            if any(marker == str(arg).lower() for arg in proc.info["cmdline"] or ()):
                return True
        except (psutil.Error, TypeError):
            continue
    return False


def hub_alive(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def close_window(profile: Path = PROFILE) -> int:
    """Ferme la fenêtre du Hub (processus du navigateur lancés avec son profil) ; rend le nombre de processus."""
    import psutil

    marker = f"--user-data-dir={profile}".lower()
    closed = 0
    for proc in psutil.process_iter(["cmdline"]):
        try:
            if any(marker == str(arg).lower() for arg in proc.info["cmdline"] or ()):
                proc.terminate()
                closed += 1
        except (psutil.Error, TypeError):
            continue
    return closed


def stop_hub(port: int) -> bool:
    """Demande au Hub de s'arrêter (même chose que le bouton « Arrêter le Hub »)."""
    request = urllib.request.Request(f"http://127.0.0.1:{port}/shutdown", data=b"", method="POST")
    try:
        with urllib.request.urlopen(request, timeout=5):  # noqa: S310 — boucle locale seulement
            return True
    except OSError:
        return False


def confirm_stop() -> bool:
    """Boîte Windows « Arrêter le Hub ? » (Oui / Non), au premier plan. Ailleurs que sous Windows : oui."""
    if sys.platform != "win32":
        return True
    import ctypes

    yes, flags = 6, 0x4 | 0x20 | 0x40000 | 0x10000   # MB_YESNO | MB_ICONQUESTION | MB_TOPMOST | MB_SETFOREGROUND
    text = "\n".join(("La fenêtre du Hub est fermée.", "", "Arrêter le Hub AetherTwin ?",
                      "Les modules et WoW Assistant lancés par le Hub seront fermés.", "",
                      "Non : le Hub continue et sa fenêtre se rouvre."))
    return ctypes.windll.user32.MessageBoxW(None, text, TITLE, flags) == yes


def stop_hub_when_closed(port: int, is_open: Callable[[], bool] = window_open, stop: Callable[[int], bool] = stop_hub,
                         confirm: Callable[[], bool] = confirm_stop, reopen: Callable[[int], bool] | None = None,
                         poll_s: float = 2.0, appear_s: float = 30.0, sleep: Callable[[float], None] = time.sleep,
                         alive: Callable[[int], bool] = hub_alive, close: Callable[[], int] = close_window
                         ) -> bool:
    """Attend que la fenêtre se ferme, demande confirmation, puis arrête le Hub ; « Non » rouvre la fenêtre et on
    recommence. Deux lectures « fermée » de suite évitent un faux départ (le navigateur relance parfois ses
    processus) ; si la fenêtre n'apparaît jamais, on ne touche à rien. Vrai si le Hub a été arrêté.

    Hub déjà arrêté (bouton « Arrêter le Hub ») : aucune question ; si la fenêtre est encore ouverte, elle est
    fermée (deux lectures « Hub absent » de suite, pour ne pas la fermer pendant un redémarrage éclair)."""
    reopen = reopen or open_window
    while True:
        waited = 0.0
        while not is_open():
            if waited >= appear_s:
                return False
            sleep(poll_s)
            waited += poll_s
        closed = gone = 0
        while closed < 2:
            sleep(poll_s)
            closed = closed + 1 if not is_open() else 0
            gone = gone + 1 if not alive(port) else 0
            if gone >= 2:
                if closed < 2:
                    close()
                return False
        if not alive(port):
            return False
        if confirm():
            return stop(port)
        if not reopen(port):   # repli sur le navigateur : plus de fenêtre à surveiller, le Hub continue
            return False


def spawn(port: int) -> None:
    """Lance la fenêtre dans un processus à part (appelé par le démon : il ne l'attend pas)."""
    subprocess.Popen([sys.executable, "-m", "core.hub_window", "--port", str(port)],  # noqa: S603 — chemin fixe
                     stdin=subprocess.DEVNULL, cwd=str(REPO_ROOT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fenêtre du Hub AetherTwin.")
    parser.add_argument("--port", type=int, default=5750)
    parser.add_argument("--keep-hub", action="store_true", help="fermer la fenêtre n'arrête pas le Hub")
    args = parser.parse_args(argv)
    if not wait_for_hub(args.port):
        print(f"Le Hub ne répond pas sur le port {args.port}.")
        return 1
    if open_window(args.port) and not args.keep_hub:
        stop_hub_when_closed(args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
