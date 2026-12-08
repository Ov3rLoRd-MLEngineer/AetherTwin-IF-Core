"""Coffre des jetons OAuth : Gestionnaire d'identification de Windows (CredWriteW / CredReadW), rien sur le disque.

Cible : « AetherTwin/mail/<adresse> », type générique, persistance « ordinateur local ». Aucun mot de passe de boîte
mail n'est jamais demandé ni gardé : seulement le jeton de renouvellement OAuth donné par le fournisseur.
Hors de Windows, le coffre refuse (VaultError) : le serveur le dit au lieu d'écrire un fichier.
"""

from __future__ import annotations

import ctypes
import sys
from typing import Any

PREFIX = "AetherTwin/mail/"
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
ERROR_NOT_FOUND = 1168


class VaultError(RuntimeError):
    pass


class _FILETIME(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]


class _CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
        ("TargetName", ctypes.c_wchar_p),
        ("Comment", ctypes.c_wchar_p),
        ("LastWritten", _FILETIME),
        ("CredentialBlobSize", ctypes.c_uint32),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", ctypes.c_uint32),
        ("AttributeCount", ctypes.c_uint32),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", ctypes.c_wchar_p),
        ("UserName", ctypes.c_wchar_p),
    ]


def _advapi() -> Any:
    if sys.platform != "win32":
        raise VaultError("coffre disponible sous Windows seulement")
    return ctypes.WinDLL("advapi32", use_last_error=True)


class WindowsVault:
    """Lecture, écriture et effacement d'un secret par compte."""

    def save(self, account: str, secret: str) -> None:
        api = _advapi()
        blob = secret.encode("utf-8")
        buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        cred = _CREDENTIAL(
            Type=CRED_TYPE_GENERIC,
            TargetName=PREFIX + account,
            CredentialBlobSize=len(blob),
            CredentialBlob=ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)),
            Persist=CRED_PERSIST_LOCAL_MACHINE,
            UserName=account,
            Comment="AetherTwin mail (OAuth)",
        )
        if not api.CredWriteW(ctypes.byref(cred), 0):
            raise VaultError(f"écriture refusée par Windows ({ctypes.get_last_error()})")

    def load(self, account: str) -> str | None:
        api = _advapi()
        ptr = ctypes.POINTER(_CREDENTIAL)()
        if not api.CredReadW(PREFIX + account, CRED_TYPE_GENERIC, 0, ctypes.byref(ptr)):
            if ctypes.get_last_error() == ERROR_NOT_FOUND:
                return None
            raise VaultError(f"lecture refusée par Windows ({ctypes.get_last_error()})")
        try:
            c = ptr.contents
            return bytes(c.CredentialBlob[: c.CredentialBlobSize]).decode("utf-8")
        finally:
            api.CredFree(ptr)

    def delete(self, account: str) -> bool:
        api = _advapi()
        return bool(api.CredDeleteW(PREFIX + account, CRED_TYPE_GENERIC, 0))


class MemoryVault:
    """Coffre en mémoire pour les tests."""

    def __init__(self) -> None:
        self.items: dict[str, str] = {}

    def save(self, account: str, secret: str) -> None:
        self.items[account] = secret

    def load(self, account: str) -> str | None:
        return self.items.get(account)

    def delete(self, account: str) -> bool:
        return self.items.pop(account, None) is not None
