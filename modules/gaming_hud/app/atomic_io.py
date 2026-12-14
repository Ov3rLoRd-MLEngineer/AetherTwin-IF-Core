"""
Écriture sûre des fichiers de cache quand plusieurs fils d'exécution écrivent ou lisent le même fichier.

Windows refuse de remplacer un fichier ouvert ailleurs (WinError 32 / 5) : chaque écriture passe par un fichier
temporaire propre au fil, puis le remplacement est retenté quelques fois. S'il échoue encore, le cache n'est
simplement pas mis à jour (un autre fil vient de l'écrire) : jamais d'erreur pour l'appelant.
"""

import os
import threading
import time


def write_atomic(path, data, retries=8):
    """Écrit `data` (bytes ou str en UTF-8) dans `path`. Rend True si le fichier a été remplacé."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    for attempt in range(retries):
        try:
            os.replace(tmp, path)
            return True
        except PermissionError:
            time.sleep(0.03 * (attempt + 1))
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False
