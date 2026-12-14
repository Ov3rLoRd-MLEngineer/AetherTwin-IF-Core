"""
Mémorisation du dernier état connu (par personnage) : au lancement, l'interface affiche tout de suite
le stuff, les statistiques, les sacs, les métiers, les quêtes... du dernier personnage, même si le fichier
du jeu est absent, vide ou en cours d'écriture.
"""

import json
import os
import time

from gamedata import is_empty


def _quests_empty(quests):
    return not quests or (not quests.get("list") and not quests.get("completedTotal"))


class SnapshotCache:
    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) and data.get("character") else None
        except (OSError, ValueError):
            return None

    def save(self, snapshot):
        snapshot = dict(snapshot, cachedAt=int(time.time()))
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except (OSError, TypeError, ValueError) as e:
            print(f"Cache non sauvegardé : {e}")

    @staticmethod
    def merge(new, cached):
        """Snapshot du jeu complété par le cache : une section vide ou absente garde la valeur mémorisée.
        Le cache n'est utilisé que pour le même personnage."""
        if not cached:
            return new
        same_character = new.get("character", {}).get("name") == cached.get("character", {}).get("name") and new.get(
            "character", {}
        ).get("realm", "") == cached.get("character", {}).get("realm", "")
        if not same_character:
            return new
        merged = dict(new)
        for key, old in cached.items():
            if key in ("cachedAt", "fileTime"):
                continue
            value = merged.get(key)
            empty = _quests_empty(value) if key == "quests" else is_empty(value)
            if empty and not is_empty(old):
                merged[key] = old
        return merged


VERSION_LABELS = {
    "_retail_": "Retail",
    "_classic_": "Classic (MoP)",
    "_classic_era_": "Classic Era",
    "_anniversary_": "TBC",
    "_forever_": "Forever",
    "_ptr_": "PTR",
    "_beta_": "Bêta",
}


def version_label(folder):
    """Nom lisible d'un dossier de version du jeu (_classic_era_ -> « Classic Era »)."""
    if not folder:
        return ""
    return VERSION_LABELS.get(folder, folder.strip("_").replace("_", " ").capitalize())


class CharacterLibrary:
    """Personnages déjà vus (un fichier par personnage et par version du jeu) : on peut en recharger un quand le jeu
    est fermé. L'addon ne garde que le dernier personnage joué de chaque version ; l'appli garde tous les autres."""

    def __init__(self, folder):
        self.folder = folder

    @staticmethod
    def key(snapshot, version=""):
        c = snapshot.get("character") or {}
        raw = f"{version.strip('_') or 'jeu'}-{c.get('realm', '')}-{c.get('name', '')}"
        return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in raw).strip("-_") or "perso"

    def _path(self, key):
        return os.path.join(self.folder, key + ".json")

    def save(self, snapshot, version=""):
        """Mémorise le personnage ; une copie plus ancienne que celle déjà gardée ne la remplace pas."""
        if not (snapshot.get("character") or {}).get("name"):
            return None
        key = self.key(snapshot, version)
        old = self.load(key)
        if old and (old.get("fileTime") or 0) > (snapshot.get("fileTime") or 0):
            return key
        data = dict(snapshot, gameVersion=version, cachedAt=int(time.time()))
        tmp = self._path(key) + ".tmp"
        try:
            os.makedirs(self.folder, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, self._path(key))
        except (OSError, TypeError, ValueError) as e:
            print(f"Personnage non mémorisé : {e}")
            return None
        return key

    def load(self, key):
        try:
            with open(self._path(key), encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) and data.get("character") else None
        except (OSError, ValueError):
            return None

    def entries(self):
        """Résumé de chaque personnage, le plus récent d'abord."""
        out = []
        try:
            names = sorted(n for n in os.listdir(self.folder) if n.endswith(".json"))
        except OSError:
            return out
        for name in names:
            data = self.load(name[:-5])
            if not data:
                continue
            c = data["character"]
            out.append(
                {
                    "key": name[:-5],
                    "name": c.get("name", ""),
                    "realm": c.get("realm", ""),
                    "level": c.get("level", 0),
                    "class": c.get("class", ""),
                    "classFile": c.get("classFile", ""),
                    "spec": c.get("specialization", ""),
                    "version": data.get("gameVersion", ""),
                    "when": data.get("fileTime") or data.get("cachedAt") or 0,
                }
            )
        out.sort(key=lambda e: e["when"], reverse=True)
        return out
