"""Prépare et compile l'installateur Windows de WoW Assistant (Inno Setup 6, gratuit). Non signé pour le moment.

    python scripts/build_installer.py                         # vérifie seulement : liste et contrôle du contenu
    python scripts/build_installer.py --build --python-embed python-3.11.9-embed-amd64.zip [--iscc ISCC.exe]

Le contenu vient d'un commit Git (`--ref`, HEAD par défaut) : l'application `modules/gaming_hud/app`, les addons
HermesAssistant, AetherQuest et Orihime (jamais `AetherQuest_Data`, généré chez le joueur), la licence et
THIRD_PARTY.md. Avant d'écrire quoi que ce soit, le contenu passe par le même contrôle que l'archive du projet
(secrets, chemins personnels, fichiers interdits).

`--build` ajoute un Python 3.11 « embarqué » 64 bits (l'archive officielle `python-3.11.x-embed-amd64.zip`,
téléchargée à part et donnée ici), y installe les dépendances de `requirements.txt` (roues Windows seulement), puis
appelle ISCC : `dist/installer/WoWAssistant-Setup-<version>.exe` et son empreinte `.sha256`.
Limite connue : le Python embarqué n'a pas tkinter ; le bouton « Parcourir… » des réglages le dit, et le champ du
dossier, la détection automatique et le reste fonctionnent sans.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_release import FORBIDDEN_NAMES, FORBIDDEN_SUFFIXES, git, scan_archive  # noqa: E402

APP = "modules/gaming_hud/app/"
ADDON = "modules/gaming_hud/addon/"
ADDONS = ("HermesAssistant", "AetherQuest", "Orihime", "Cartographe", "Artisan")
EXTRA = {"LICENSE": "LICENSE.txt", "THIRD_PARTY.md": "THIRD_PARTY.md", "core/web/logo.ico": "wowassistant.ico"}
ISS = ROOT / "installer" / "WoWAssistant.iss"
OUT = ROOT / "dist" / "installer"
# Dépendances en pur Python publiées seulement en source (proxy_tools, requis par pywebview).
PURE_SDIST = ("proxy_tools",)
ISCC_CANDIDATES = (r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe")


class InstallerError(RuntimeError):
    pass


def payload_map(ref: str = "HEAD") -> dict[str, str]:
    """{chemin dans le dépôt: chemin dans l'installateur} des fichiers commités à livrer."""
    out: dict[str, str] = {}
    for path in git("ls-tree", "-r", "--name-only", ref).splitlines():
        name = Path(path).name
        if name in FORBIDDEN_NAMES or Path(path).suffix.lower() in FORBIDDEN_SUFFIXES or "__pycache__" in path:
            continue
        if path.startswith(APP):
            out[path] = "app/" + path[len(APP):]
        elif any(path.startswith(f"{ADDON}{a}/") for a in ADDONS):
            out[path] = "addon/" + path[len(ADDON):]
        elif path in EXTRA:
            out[path] = EXTRA[path]
    return out


def app_version(ref: str = "HEAD") -> str:
    """Version de WoW Assistant : celle de l'addon HermesAssistant (## Version du .toc)."""
    toc = git("show", f"{ref}:{ADDON}HermesAssistant/HermesAssistant.toc")
    m = re.search(r"##\s*Version\s*:\s*([\w.\-]+)", toc)
    return m.group(1) if m else "0.0.0"


def check(ref: str = "HEAD") -> tuple[dict[str, str], list[str]]:
    """Contenu prévu et problèmes trouvés (liste vide : rien ne bloque)."""
    files = payload_map(ref)
    problems = []
    for needed in ("app/main.py", "app/addon_install.py", "app/requirements.txt",
                   "addon/HermesAssistant/HermesAssistant.toc", "addon/HermesAssistant/Locale.lua",
                   "addon/AetherQuest/AetherQuest.toc", "addon/Orihime/Orihime.toc", "LICENSE.txt",
                   "wowassistant.ico"):
        if needed not in files.values():
            problems.append(f"{needed} — absent du commit {ref}")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for src, dst in files.items():
            zf.writestr(dst, _blob(ref, src))
    with zipfile.ZipFile(buf) as zf:
        problems += scan_archive(zf)
    return files, problems


def _blob(ref: str, path: str) -> bytes:
    proc = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, capture_output=True)
    if proc.returncode != 0:
        raise InstallerError(f"git show {ref}:{path} : {proc.stderr.decode(errors='replace').strip()}")
    return proc.stdout


def patch_pth(python_dir: Path) -> Path:
    """Le Python embarqué ne voit que les chemins de son fichier ._pth : on y ajoute site-packages et l'appli."""
    pth = next(python_dir.glob("python3*._pth"), None)
    if pth is None:
        raise InstallerError(f"fichier python3*._pth introuvable dans {python_dir} : archive « embed » attendue")
    lines = [ln.strip() for ln in pth.read_text(encoding="utf-8").splitlines()]
    lines = [ln for ln in lines if ln and ln not in ("#import site", "import site")]
    for extra in ("Lib\\site-packages", "..\\app"):
        if extra not in lines:
            lines.append(extra)
    lines.append("import site")
    pth.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return pth


def write_licences(python_dir: Path, out: Path) -> list[str]:
    """Relevé des paquets livrés dans le Python embarqué (nom, version, licence), lu dans leurs `*.dist-info`."""
    rows = ["Python 3.11 (embarqué) — Python Software Foundation License — " + python_dir.name]
    for meta in sorted((python_dir / "Lib" / "site-packages").glob("*.dist-info/METADATA")):
        fields: dict[str, str] = {}
        classifiers = []
        for line in meta.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                break                                   # fin de l'en-tête, la description suit
            key, _, value = line.partition(":")
            if key == "Classifier" and value.strip().startswith("License ::"):
                classifiers.append(value.strip().split("::")[-1].strip())
            elif key in ("Name", "Version", "License", "License-Expression"):
                fields.setdefault(key, value.strip())
        licence = fields.get("License-Expression") or ", ".join(classifiers) or fields.get("License", "?")
        rows.append(f"{fields.get('Name', meta.parent.name)} {fields.get('Version', '')} — {licence[:120]}")
    head = "Paquets livrés avec WoW Assistant (textes complets dans python/Lib/site-packages/*.dist-info)"
    out.write_text(head + "\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return rows


def find_iscc(given: str | None = None) -> Path | None:
    for candidate in ([given] if given else []) + list(ISCC_CANDIDATES) + [shutil.which("ISCC") or ""]:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def build(ref: str, python_embed: Path, iscc: str | None = None, log=print) -> Path:
    files, problems = check(ref)
    if problems:
        raise InstallerError("contenu refusé :\n  " + "\n  ".join(problems))
    compiler = find_iscc(iscc)
    if compiler is None:
        raise InstallerError("ISCC.exe (Inno Setup 6) introuvable : installez-le ou donnez --iscc")
    payload = OUT / "payload"
    if payload.exists():
        shutil.rmtree(payload)
    for src, dst in files.items():
        target = payload / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_blob(ref, src))
    python_dir = payload / "python"
    with zipfile.ZipFile(python_embed) as zf:
        zf.extractall(python_dir)
    patch_pth(python_dir)
    log("Dépendances (roues Windows 64 bits, Python 3.11)…")
    wheelhouse = OUT / "wheelhouse"           # paquets en pur Python publiés sans roue : roue construite ici
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--quiet", "--no-deps", "-w", str(wheelhouse),
                    *PURE_SDIST], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--only-binary=:all:",
                    "--find-links", str(wheelhouse),
                    "--platform", "win_amd64", "--python-version", "3.11", "--implementation", "cp",
                    "--target", str(python_dir / "Lib" / "site-packages"),
                    "-r", str(payload / "app" / "requirements.txt")], check=True)
    write_licences(python_dir, payload / "LICENCES_PYTHON.txt")
    version = app_version(ref)
    log(f"Compilation de l'installateur {version}…")
    subprocess.run([str(compiler), f"/DAppVersion={version}", f"/DPayload={payload}", f"/DOutputDir={OUT}",
                    str(ISS)], check=True)
    exe = OUT / f"WoWAssistant-Setup-{version}.exe"
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    exe.with_suffix(".exe.sha256").write_text(f"{digest}  {exe.name}\n", encoding="utf-8")
    log(f"{exe} (non signé)\nSHA-256 : {digest}")
    return exe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Installateur Windows de WoW Assistant (Inno Setup).")
    parser.add_argument("--ref", default="HEAD", help="commit, branche ou étiquette à livrer")
    parser.add_argument("--build", action="store_true", help="prépare le contenu et compile (sinon : vérifie)")
    parser.add_argument("--python-embed", type=Path, help="archive python-3.11.x-embed-amd64.zip")
    parser.add_argument("--iscc", help="chemin de ISCC.exe s'il n'est pas à sa place habituelle")
    args = parser.parse_args(argv)
    try:
        if not args.build:
            files, problems = check(args.ref)
            apps = sum(1 for d in files.values() if d.startswith("app/"))
            addons = sum(1 for d in files.values() if d.startswith("addon/"))
            print(f"WoW Assistant {app_version(args.ref)} : {apps} fichiers de l'appli, {addons} des addons, "
                  f"{len(files) - apps - addons} autres ; ISCC : {find_iscc(args.iscc) or 'introuvable'}")
            for p in problems:
                print("  !", p)
            return 1 if problems else 0
        if not args.python_embed or not args.python_embed.is_file():
            raise InstallerError("--python-embed : archive python-3.11.x-embed-amd64.zip introuvable")
        build(args.ref, args.python_embed, args.iscc)
        return 0
    except (InstallerError, subprocess.CalledProcessError, OSError) as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.exit(main())
