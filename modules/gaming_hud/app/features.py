"""
Fonctions du jeu selon sa version (Retail, WoW Forever, MoP Classic, TBC Anniversary, Classic Era) : l'appli cache
ce qui n'existe pas dans la version jouée au lieu d'afficher des cadres ou des onglets vides.

La version suivie est celle du personnage affiché (dossier `_classic_`, `_anniversary_`... du fichier de l'addon lu,
ou du personnage chargé depuis « Personnages ») ; à défaut, le dossier du jeu choisi dans les réglages.

WoW Forever (relevé du 23/11/2026, sites de joueurs : à confirmer sur les notes officielles) : niveau 60, pas de
Mythique+, pas de Gouffres, pas de Grande Chambre forte (pas de saisons), pas de logis (ses décors ne servent que
sur Retail), pas de vol ; à la place : Camping et Héritage (« Legacy »). Raidbots / SimulationCraft ne simulent pas
Forever. Questie (base de quêtes) a une version Forever : l'addon HermesAssistant s'en sert s'il est installé.
Classic Era (SoD, Hardcore compris) et TBC : ni hauts faits ni collections (arrivés avec WotLK puis MoP).
"""

import os

import gameversion

# dossier de version du jeu -> version suivie par l'appli
FOLDERS = {
    "_retail_": "retail",
    "_ptr_": "retail",
    "_xptr_": "retail",
    "_beta_": "retail",
    "_forever_": "forever",
    "_classic_": "mists",
    "_classic_ptr_": "mists",
    "_classic_beta_": "mists",
    "_anniversary_": "tbc",
    "_classic_era_": "classic",
    "_classic_era_ptr_": "classic",
}
_MODERN_ABSENT = {"mythicplus", "delves", "vault", "housing", "raidbots", "hero_talents"}
ABSENT = {
    "retail": set(),
    "forever": _MODERN_ABSENT | {"warband"},
    "mists": _MODERN_ABSENT | {"warband"},
    "tbc": _MODERN_ABSENT | {"warband", "achievements", "collections"},
    "classic": _MODERN_ABSENT | {"warband", "achievements", "collections"},
}
LABELS = {
    "retail": "Retail",
    "forever": "WoW Forever",
    "mists": "MoP Classic",
    "tbc": "TBC Anniversary",
    "classic": "Classic Era",
}
MAX_LEVEL = {"forever": 60, "classic": 60, "tbc": 70, "mists": 90}
# onglet -> fonction du jeu dont il dépend (caché si elle n'existe pas)
TAB_NEEDS = {"Hauts Faits": "achievements", "Collections du bataillon": "collections"}

_current = {"folder": ""}


def set_current(folder):
    """Dossier de version (_classic_, _forever_...) du personnage affiché ; '' : celui des réglages."""
    _current["folder"] = (folder or "").lower()


def current_folder():
    """Dossier de version suivi (celui du personnage affiché, sinon celui des réglages)."""
    if _current["folder"]:
        return _current["folder"]
    from config import WoWConfig

    return os.path.basename(os.path.normpath(WoWConfig.WOW_PATH or "")).lower()


def flavor(game_path=None):
    """« retail », « forever », « mists », « tbc » ou « classic »."""
    if game_path is None and _current["folder"] in FOLDERS:
        return FOLDERS[_current["folder"]]
    if game_path is None:
        from config import WoWConfig

        game_path = WoWConfig.WOW_PATH
    folder = os.path.basename(os.path.normpath(game_path or "")).lower()
    return FOLDERS.get(folder) or gameversion.flavor(game_path)


def has(feature, game_path=None):
    """La fonction `feature` existe-t-elle dans la version du jeu suivie ?"""
    return feature not in ABSENT.get(flavor(game_path), set())


def label(game_path=None):
    return LABELS.get(flavor(game_path), "Retail")


def tab_available(name, game_path=None):
    need = TAB_NEEDS.get(name)
    return need is None or has(need, game_path)


def tab_title(name, game_path=None):
    """Titre affiché d'un onglet : sans « du bataillon » ni « Chambre » là où ils n'existent pas."""
    if name == "Collections du bataillon" and flavor(game_path) == "forever":
        return "Collection"
    if name == "Collections du bataillon" and not has("warband", game_path):
        return "Collections"
    if name == "Instances et Chambre" and not has("vault", game_path):
        return "Instances"
    return name


def version_note(game_path=None):
    """« Version du jeu : Retail 12.1.5.70961. » : ajouté à chaque question à l'assistant, qui sinon devine."""
    if game_path is None:
        from config import WoWConfig

        game_path = WoWConfig.WOW_PATH
    build = gameversion.build_info(game_path).get("version", "")
    return f"Version du jeu : {label(game_path)}" + (f" {build}." if build else " (numéro de version inconnu).")


def coach_note(game_path=None):
    """Phrase ajoutée au contexte de l'assistant : la version change les conseils (pas de M+ sur Forever...)."""
    f = flavor(game_path)
    if f == "forever":
        return (
            "Le joueur est sur WoW Forever (niveau maximum 60, pas de Mythique+, de Gouffres, de Grande Chambre "
            "forte, de logis ni de vol ; Camping et Héritage existent) : ne conseille que ce qui existe "
            "sur Forever."
        )
    if f in ("classic", "tbc", "mists"):
        return (
            f"Le joueur est sur {LABELS[f]} (niveau maximum {MAX_LEVEL[f]}) : ne conseille que ce qui existe "
            "dans cette version."
        )
    return ""
