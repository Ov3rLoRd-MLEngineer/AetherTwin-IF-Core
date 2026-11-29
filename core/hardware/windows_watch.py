"""Fenêtres ouvertes sous Windows : titres des fenêtres visibles et programme au premier plan.

Appels Win32 directs (`ctypes`) : `EnumWindows`, `IsWindowVisible`, `GetWindowTextW`, `GetForegroundWindow`,
`GetWindowThreadProcessId`. C'est ce que fait `pygetwindow`, sans dépendance de plus. Hors de Windows, ou si un
appel échoue, les fonctions rendent `None` : le Hub passe alors en mode dégradé (déclencheurs par processus seuls).

Les titres peuvent contenir des informations privées (onglet de navigateur, nom de fichier) : le Hub ne les
publie pas. Il ne garde que le fait qu'un déclencheur de module corresponde, et le nom du programme au premier plan.
"""
from __future__ import annotations

import sys
from collections.abc import Iterable
from typing import Any

MAX_TITLE = 256


def window_titles() -> list[str] | None:
    """Titres non vides des fenêtres visibles de premier niveau, ou None hors de Windows / en cas d'échec."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        titles: list[str] = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def visit(hwnd: Any, _lparam: Any) -> bool:
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buffer = ctypes.create_unicode_buffer(min(length, MAX_TITLE) + 1)
                    user32.GetWindowTextW(hwnd, buffer, len(buffer))
                    if buffer.value.strip():
                        titles.append(buffer.value)
            return True

        if not user32.EnumWindows(proto(visit), 0):
            return None
        return titles
    except (OSError, AttributeError, ValueError):
        return None


def foreground_process() -> str | None:
    """Nom du programme dont la fenêtre est au premier plan (ex. « Wow.exe »), ou None."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        import psutil

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return psutil.Process(pid.value).name() if pid.value else None
    except Exception:  # noqa: BLE001 — processus disparu entre-temps, droits insuffisants, psutil absent
        return None


def matching(patterns: Iterable[str], titles: Iterable[str]) -> list[str]:
    """Motifs (déclencheurs `windows` d'un manifeste) trouvés dans au moins un titre, sans tenir compte de la casse."""
    lowered = [t.lower() for t in titles]
    return [p for p in patterns if p.strip() and any(p.lower() in t for t in lowered)]
