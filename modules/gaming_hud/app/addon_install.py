"""
Installe ou met à jour les addons de WoW Assistant (HermesAssistant, AetherQuest, Orihime) dans chaque version du
jeu trouvée (_retail_, _classic_, _classic_era_, _anniversary_, _forever_…).

Copie prudente :
- seuls les fichiers absents ou différents sont écrits (écriture atomique : jamais de fichier à moitié copié) ;
- rien n'est jamais supprimé : un fichier en trop chez le joueur est seulement signalé ;
- `AetherQuest_Data` (généré sur le PC du joueur) et `Orihime_Regles` (écrit par l'onglet Orihime) ne sont jamais
  touchés, et les données sauvegardées (WTF/…/SavedVariables) non plus.

Le jeu ne relit les fichiers d'un addon qu'au /reload (et un nouveau fichier .lua demande de relancer le jeu).

    python addon_install.py                    # dossier du jeu des réglages, sinon recherche sur les disques
    python addon_install.py --wow "D:/Jeux/World of Warcraft/_retail_" --dry-run
"""

import argparse
import filecmp
import os
import re
import sys

from atomic_io import write_atomic
from orihime import addon_roots

ADDONS = ("HermesAssistant", "AetherQuest", "Orihime", "Cartographe", "Artisan")
NEVER_TOUCH = ("AetherQuest_Data", "Orihime_Regles")
SOURCE_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon"))


def _toc_version(folder, name):
    try:
        with open(os.path.join(folder, name + ".toc"), encoding="utf-8", errors="replace") as f:
            for line in f:
                m = re.match(r"##\s*Version\s*:\s*(.+)", line.strip())
                if m:
                    return m.group(1).strip()
    except OSError:
        pass
    return ""


def _files(folder):
    """Chemins relatifs (avec /) des fichiers d'un dossier d'addon, sans fichiers cachés ni caches Python."""
    out = []
    for dirpath, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        for name in sorted(files):
            if name.startswith(".") or name.endswith(".pyc"):
                continue
            out.append(os.path.relpath(os.path.join(dirpath, name), folder).replace("\\", "/"))
    return out


def plan(roots, source=SOURCE_DIR, addons=ADDONS):
    """Ce qu'une installation ferait : [{root, addon, before, after, copy: [...], same, extra: [...]}]."""
    steps = []
    for root in roots:
        for addon in addons:
            if addon in NEVER_TOUCH:
                continue
            src = os.path.join(source, addon)
            if not os.path.isdir(src):
                continue
            dst = os.path.join(root, addon)
            wanted = _files(src)
            copy = [
                rel
                for rel in wanted
                if not os.path.isfile(os.path.join(dst, rel))
                or not filecmp.cmp(os.path.join(src, rel), os.path.join(dst, rel), shallow=False)
            ]
            extra = [rel for rel in _files(dst) if rel not in set(wanted)] if os.path.isdir(dst) else []
            steps.append(
                {
                    "root": root,
                    "addon": addon,
                    "before": _toc_version(dst, addon),
                    "after": _toc_version(src, addon),
                    "copy": copy,
                    "same": len(wanted) - len(copy),
                    "extra": extra,
                }
            )
    return steps


def install(roots, source=SOURCE_DIR, addons=ADDONS, dry_run=False):
    """Copie ce que `plan` annonce ; chaque étape reçoit `written` (fichiers écrits) et `errors`."""
    steps = plan(roots, source, addons)
    for step in steps:
        step["written"], step["errors"] = [], []
        if dry_run:
            continue
        for rel in step["copy"]:
            src = os.path.join(source, step["addon"], rel)
            dst = os.path.join(step["root"], step["addon"], rel)
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(src, "rb") as f:
                    data = f.read()
                if write_atomic(dst, data):
                    step["written"].append(rel)
                else:
                    step["errors"].append(f"{rel} : fichier occupé")
            except OSError as e:
                step["errors"].append(f"{rel} : {e}")
    return steps


def summary(steps, dry_run=False):
    """Lignes lisibles du résultat, une par addon et par version du jeu."""
    lines = []
    for s in steps:
        version = os.path.basename(os.path.dirname(os.path.dirname(os.path.normpath(s["root"]))))
        if s.get("errors"):
            state = f"{len(s['errors'])} erreur(s) : " + "; ".join(s["errors"][:3])
        elif not s["copy"]:
            state = "déjà à jour"
        elif dry_run:
            state = f"{len(s['copy'])} fichier(s) à copier"
        else:
            state = f"{len(s.get('written', []))} fichier(s) copié(s)"
        change = f" ({s['before'] or 'absent'} → {s['after']})" if s["copy"] and s["before"] != s["after"] else ""
        extra = f" ; {len(s['extra'])} fichier(s) en trop laissé(s) en place" if s["extra"] else ""
        lines.append(f"{version} · {s['addon']}{change} : {state}{extra}")
    return lines


def default_roots(wow_path=None):
    """Dossiers AddOns de toutes les versions : à partir du dossier donné, des réglages, sinon de la recherche."""
    if not wow_path:
        try:
            from config import WoWConfig

            wow_path = WoWConfig.WOW_PATH if os.path.isdir(WoWConfig.WOW_PATH or "") else ""
            if not wow_path:
                found = WoWConfig.detect_installs()
                wow_path = found[0] if found else ""
        except Exception:
            wow_path = ""
    return addon_roots(wow_path)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Installe ou met à jour les addons de WoW Assistant.")
    parser.add_argument("--wow", help="dossier d'une version du jeu (celui qui contient Interface et WTF)")
    parser.add_argument("--dry-run", action="store_true", help="montre ce qui serait copié, sans rien écrire")
    args = parser.parse_args(argv)
    roots = default_roots(args.wow)
    if not roots:
        print("Aucun dossier Interface/AddOns trouvé : indiquez le dossier du jeu avec --wow.")
        return 1
    steps = install(roots, dry_run=args.dry_run)
    for line in summary(steps, args.dry_run):
        print(line)
    if not args.dry_run:
        print("En jeu : /reload (relancer le jeu si un addon vient d'être ajouté).")
    return 1 if any(s.get("errors") for s in steps) else 0


if __name__ == "__main__":
    sys.exit(main())
