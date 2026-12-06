"""
Liste communautaire « numéro de fichier ; chemin » (wow-listfile, téléchargée une fois dans le cache). Le jeu ne
range ses fichiers que par numéro : la liste sert à retrouver les tables (dbfilesclient/*.db2) et, pour le
diagnostic, le nom d'un modèle. Un petit index des tables est gardé à côté pour ne pas relire 150 Mo à chaque fois.
"""
import json
import os

URL = "https://github.com/wowdev/wow-listfile/releases/latest/download/community-listfile.csv"


class Listfile:
    def __init__(self, csv_path):
        self.csv_path = csv_path
        self.index_path = os.path.splitext(csv_path)[0] + "_tables.json"
        self._tables = None
        self._names = None

    def _load_tables(self):
        if self._tables is not None:
            return
        try:
            if os.path.getmtime(self.index_path) >= os.path.getmtime(self.csv_path):
                with open(self.index_path, encoding="utf-8") as f:
                    self._tables = json.load(f)
                return
        except (OSError, ValueError):
            pass
        tables = {}
        with open(self.csv_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if "dbfilesclient/" in line:
                    fid, _, path = line.rstrip("\r\n").partition(";")
                    if path.endswith(".db2") and fid.isdigit():
                        tables[path.lower()] = int(fid)
        self._tables = tables
        tmp = f"{self.index_path}.{os.getpid()}.{id(self)}.tmp"     # plusieurs lecteurs possibles en même temps
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(tables, f)
        try:
            os.replace(tmp, self.index_path)
        except OSError:
            os.remove(tmp)

    def id_of(self, path):
        self._load_tables()
        return self._tables.get(path.lower())

    def under(self, folder):
        """{chemin: numéro} des fichiers d'un dossier (ex. « interface/talentframe/ »), index gardé sur disque."""
        folder = folder.lower()
        cache = getattr(self, "_folders", None)
        if cache is None:
            cache = self._folders = {}
        if folder in cache:
            return cache[folder]
        path = os.path.splitext(self.csv_path)[0] + "_" + folder.strip("/").replace("/", "_") + ".json"
        try:
            if os.path.getmtime(path) >= os.path.getmtime(self.csv_path):
                with open(path, encoding="utf-8") as f:
                    cache[folder] = json.load(f)
                    return cache[folder]
        except (OSError, ValueError):
            pass
        found = {}
        with open(self.csv_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                fid, _, name = line.rstrip("\r\n").partition(";")
                if name.lower().startswith(folder) and fid.isdigit():
                    found[name.lower()] = int(fid)
        cache[folder] = found
        tmp = f"{path}.{os.getpid()}.{id(self)}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(found, f)
        try:
            os.replace(tmp, path)
        except OSError:
            os.remove(tmp)
        return found

    def name_of(self, file_id):
        """Chemin d'un numéro de fichier (lecture complète la première fois : diagnostic seulement)."""
        if self._names is None:
            names = {}
            with open(self.csv_path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    fid, _, path = line.rstrip("\r\n").partition(";")
                    if fid.isdigit():
                        names[int(fid)] = path
            self._names = names
        return self._names.get(int(file_id), "")
