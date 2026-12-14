"""
Modèle d'une créature par son numéro de PNJ, lu dans le cache du jeu (Cache/WDB/<langue>/creaturecache.wdb).

Le lien « PNJ -> modèle » n'est pas dans les tables du jeu (il vient du serveur) et l'API Battle.net ne le donne que
pour quelques créatures (surtout bêtes et mascottes). Le jeu, lui, garde dans ce cache chaque créature qu'il a
affichée : tout ce qui est passé dans le bestiaire y est normalement.

Format d'un enregistrement : en-tête (champs compactés, noms en chaînes terminées par 0), puis « nombre de modèles,
probabilité totale, [numéro de modèle, échelle, probabilité]… ». L'en-tête variant selon les versions, le bloc des
modèles est cherché puis vérifié (valeurs plausibles) plutôt que lu à une position fixe.
"""

import glob
import json
import os
import struct


def _plausible(data, at):
    if at + 8 > len(data):
        return None
    count, total = struct.unpack_from("<If", data, at)
    if not 1 <= count <= 8 or not 0.0 < total <= 16.0 or at + 8 + count * 12 > len(data):
        return None
    displays = []
    for i in range(count):
        display, scale, prob = struct.unpack_from("<Iff", data, at + 8 + i * 12)
        if not 0 < display < 10_000_000 or not 0.01 <= scale <= 50.0 or not 0.0 <= prob <= 16.0:
            return None
        displays.append((display, prob))
    return displays


def parse_record(data):
    """Numéro du modèle le plus probable d'un enregistrement, ou 0."""
    name_end = data.find(b"\x00", 15)
    start = max(0, name_end) if name_end >= 0 else 0
    for at in range(start, len(data) - 8):
        found = _plausible(data, at)
        if found:
            return max(found, key=lambda d: d[1])[0]
    return 0


def read_cache(path):
    """{numéro de PNJ: numéro de modèle} d'un fichier creaturecache.wdb (vide si illisible)."""
    out = {}
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return out
    if data[:4] != b"BOMW":
        return out
    at = 24
    while at + 8 <= len(data):
        npc, size = struct.unpack_from("<II", data, at)
        if npc == 0 and size == 0:
            break
        record = data[at + 8 : at + 8 + size]
        display = parse_record(record)
        if display:
            out[npc] = display
        at += 8 + size
    return out


class CreatureCache:
    """Caches de toutes les langues d'une version, relus quand le jeu les a modifiés. Ce qui y a été vu est gardé
    dans `memory_path` (le jeu vide son cache à chaque mise à jour)."""

    def __init__(self, wow_root, memory_path=""):
        self.wow_root, self.memory_path = wow_root, memory_path
        self._files = {}
        self._memory = None

    def _remembered(self):
        if self._memory is None:
            self._memory = {}
            try:
                with open(self.memory_path, encoding="utf-8") as f:
                    self._memory = {k: {int(n): int(d) for n, d in v.items()} for k, v in json.load(f).items()}
            except (OSError, ValueError, AttributeError, TypeError):
                pass
        return self._memory

    def _remember(self, folder, found):
        memory = self._remembered().setdefault(folder, {})
        new = {n: d for n, d in found.items() if memory.get(n) != d}
        if new and self.memory_path:
            memory.update(new)
            from atomic_io import write_atomic

            write_atomic(self.memory_path, json.dumps(self._memory))

    def display_id(self, folder, npc_id):
        folder = folder or "_retail_"
        paths = glob.glob(os.path.join(self.wow_root, folder, "Cache", "WDB", "*", "creaturecache.wdb"))
        for path in paths:
            mtime = os.path.getmtime(path)
            known = self._files.get(path)
            if known is None or known[0] != mtime:
                known = self._files[path] = (mtime, read_cache(path))
                self._remember(folder, known[1])
            display = known[1].get(int(npc_id))
            if display:
                return display
        return self._remembered().get(folder, {}).get(int(npc_id), 0)
