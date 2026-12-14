"""
Accès aux fichiers d'une version du jeu installé : modèles, découpages, textures et tables, avec petits caches.
Tout est lu dans l'installation locale (lecture seule) ; seules les définitions de tables et la liste des fichiers
viennent de la communauté (téléchargées une fois dans le cache, voir THIRD_PARTY.md).
"""

import os
import threading
from collections import OrderedDict

import casc_local

from .db2 import Database
from .listfile import Listfile
from .m2 import Model, Skin
from .scene import decode_texture


class _LRU(OrderedDict):
    def __init__(self, size):
        super().__init__()
        self.size = size

    def put(self, key, value):
        self[key] = value
        self.move_to_end(key)
        while len(self) > self.size:
            self.popitem(last=False)
        return value


class Assets:
    """Fichiers d'une version (« _retail_ », « _classic_era_ »…). Sûr entre fils : un verrou autour du stockage."""

    def __init__(self, wow_root, version_folder, cache_dir):
        product = casc_local.PRODUCTS.get(version_folder, "wow")
        self.version_folder = version_folder
        self.casc = casc_local.LocalCasc(wow_root, product)
        self.cache_dir = cache_dir
        self.listfile = Listfile(os.path.join(cache_dir, "listfile", "community-listfile.csv"))
        self.db = Database(self.casc, os.path.join(cache_dir, "dbd"), self.listfile)
        self._lock = threading.RLock()
        self._models = _LRU(32)
        self._skins = _LRU(32)
        self._textures = _LRU(96)
        self._groups = {}

    def file(self, fid):
        with self._lock:
            return self.casc.get(fid)

    def has(self, fid):
        with self._lock:
            return bool(fid) and self.casc.has(fid)

    def table(self, name):
        with self._lock:
            return self.db[name]

    def model(self, fid):
        with self._lock:
            if fid in self._models:
                return self._models[fid]
            return self._models.put(fid, Model(self.casc.get(fid)))

    def skin(self, fid):
        with self._lock:
            if fid in self._skins:
                return self._skins[fid]
            return self._skins.put(fid, Skin(self.casc.get(fid)))

    def texture(self, fid):
        """Texture décodée (largeur, hauteur, RGBA) ou None si absente / illisible."""
        if not fid:
            return None
        with self._lock:
            if fid in self._textures:
                return self._textures[fid]
            try:
                value = decode_texture(self.casc.get(fid))
            except Exception:
                value = None
            return self._textures.put(fid, value)

    def rows_by(self, table, column):
        """Index « valeur de colonne → lignes » d'une table (construit une fois, ex. géosets par affichage)."""
        key = (table, column)
        with self._lock:
            if key not in self._groups:
                groups = {}
                for row in self.db[table].rows():
                    groups.setdefault(row.get(column), []).append(row)
                self._groups[key] = groups
            return self._groups[key]
