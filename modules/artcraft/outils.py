"""Outils externes de la machine : ce qu'on utilise à côté d'AetherTwin (IA locale, Claude, création, jeu, socle).

Intégration **externe**, comme la suite ArtCraft : ces logiciels appartiennent à leurs auteurs et ne sont ni fournis
avec AetherTwin ni affiliés au projet. L'onglet ne télécharge et n'installe **rien** lui-même :

- il dit si chaque outil est là (et sa version, quand l'outil la donne en ligne de commande) ;
- il l'ouvre, ou ouvre son dossier ;
- il donne la page de téléchargement officielle (ouverte dans le navigateur) et, pour les outils distribués par npm,
  la commande officielle à copier ;
- il écrit un **plan de redéploiement** (`data/artcraft/redeploiement.md`) : outils, versions, emplacements, pages,
  modèles Ollama, pour tout réinstaller sur une machine neuve.

Les emplacements propres à une machine (`C:/outils/llama.cpp`…) se déclarent dans `config/local.yaml` (non versionné),
section `artcraft`, clé `outils_dossiers` ; sinon les emplacements standard de Windows et le PATH sont cherchés.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

FAMILIES = ("IA locale", "Claude", "Création et diffusion", "Jeu", "Matériel", "Socle de développement")
NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
DETACHED = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) \
    if sys.platform == "win32" else 0
VERSION_TTL = 600

# Chaque outil : nom, rôle, famille, page officielle, puis comment le trouver et l'ouvrir.
#   which    : commandes cherchées dans le PATH
#   exe      : fichiers cherchés dans le dossier déclaré et les emplacements standard (relatifs à ces dossiers)
#   places   : emplacements standard (variables d'environnement Windows permises)
#   marker   : fichier qui prouve l'installation quand il n'y a pas de programme (ex. ComfyUI/main.py)
#   open     : "gui" (programme fenêtré), "console" (fenêtre de commande), "folder" (dossier), "hub:<onglet>", None
#   version  : arguments qui affichent la version (outil en ligne de commande) ; "npm:<paquet>" lit son package.json
#   npm      : commande d'installation officielle par npm
#   icons    : fichiers d'icône livrés avec l'outil (relatifs à son dossier), essayés avant l'icône du programme
#   exe_icon : False quand l'icône du programme n'est pas celle de l'outil (lanceur générique)
#   appx     : paquet du Microsoft Store dont le logo sert d'icône ; icon_of : prendre l'icône d'un autre outil
#   paths    : programmes à emplacement fixe (outils du matériel, repris de core.hardware.system_info)
#   process  : nom du processus, pour dire si l'outil est ouvert
#   open "system:<id>" : ouverture par core.hardware.system_info (Windows demande l'autorisation si besoin)
TOOLS: dict[str, dict[str, Any]] = {
    "ollama": {
        "name": "Ollama", "role": "modèles de langage locaux (serveur du port 11434)", "family": "IA locale",
        "page": "https://ollama.com/download", "which": ["ollama"],
        "exe": ["ollama app.exe", "ollama.exe"], "places": ["%LOCALAPPDATA%/Programs/Ollama"],
        "open": "gui", "version": ["--version"], "icons": ["app.ico"],
    },
    "llamacpp": {
        "name": "llama.cpp", "role": "llama-server : modèles réglés finement (lanceurs .bat)", "family": "IA locale",
        "page": "https://github.com/ggml-org/llama.cpp/releases", "which": ["llama-server"],
        "exe": ["llama-server.exe", "*/llama-server.exe"], "places": [], "open": "folder", "version": ["--version"],
        # aucune icône à côté du programme : on prend celle de son interface web, rangée (compressée) dans le serveur
        "embedded": ["llama-server-impl.dll", "llama-server.exe"],
    },
    "comfyui": {
        "name": "ComfyUI", "role": "génération d'images locale (FLUX, SDXL)", "family": "IA locale",
        "page": "https://github.com/comfyanonymous/ComfyUI", "which": [],
        "exe": [], "marker": ["main.py", "ComfyUI/main.py"], "places": [], "open": "folder",
        "icons": [f"{venv}/Lib/site-packages/comfyui_frontend_package/static/assets/favicon.ico"
                  for venv in (".venv", "ComfyUI/.venv", "venv", "python_embeded")],
    },
    "hermes": {
        "name": "Hermes Agent", "role": "agent local de Nous Research : coach de WoW Assistant, pont MCP",
        "family": "IA locale",
        "page": "https://github.com/NousResearch/hermes-agent", "which": ["hermes"],
        "exe": ["bin/hermes.exe", "bin/hermes"], "places": ["%LOCALAPPDATA%/hermes"],
        "open": "console", "version": ["--version"],
        "exe_icon": False,       # son programme porte l'icône générique du lanceur Python, pas celle de Hermes
        "icons": ["hermes-agent/apps/desktop/assets/icon.png", "hermes-agent/apps/desktop/assets/icon.ico",
                  "hermes-agent/web/public/favicon.ico"],
    },
    "omniroute": {
        "name": "OmniRoute", "role": "routeur de modèles (facultatif : Ollama suffit sans lui)", "family": "IA locale",
        "page": "https://github.com/diegosouzapw/OmniRoute", "which": ["omniroute"], "exe": [], "places": [],
        "open": "console", "version": "npm:omniroute",
        "icons": ["node_modules/omniroute/dist/public/icon-512.png", "node_modules/omniroute/bin/cli/tray/icon.png"],
    },
    "n8n": {
        "name": "n8n", "role": "automatisations visuelles sans code (port 5678)", "family": "IA locale",
        "page": "https://docs.n8n.io/hosting/installation/npm/", "which": [],
        "exe": ["lancer_n8n.bat"], "marker": ["node_modules/n8n/package.json"], "places": [],
        "open": "console", "version": "npm:n8n", "npm": "npm install n8n",
        "icons": ["node_modules/n8n-editor-ui/dist/favicon.ico"],
    },
    "claude_app": {
        "name": "Claude (application)", "role": "application de bureau : conversations, Code, navigateur",
        "family": "Claude", "page": "https://claude.ai/download", "which": [],
        "exe": [], "marker": ["."], "places": ["%LOCALAPPDATA%/AnthropicClaude"], "packages": "Claude_",
        "open": None, "appx": ("Claude", "assets/Square150x150Logo.scale-200.png"),
    },
    "claude_code": {
        "name": "Claude Code", "role": "agent de développement dans le terminal", "family": "Claude",
        "page": "https://docs.anthropic.com/en/docs/claude-code/setup", "which": ["claude"],
        "exe": [], "places": [], "open": "console", "version": ["--version"],
        "npm": "npm install -g @anthropic-ai/claude-code", "icon_of": "claude_app",
    },
    "claude_local": {
        "name": "Claude Code local", "role": "Claude Code sur un modèle local (lanceur du Hub)", "family": "Claude",
        "page": "", "which": [], "exe": [], "places": [], "open": "hub:developpement", "same_as": "claude_code",
        "icon_of": "claude_app",
    },
    "obs": {
        "name": "OBS Studio", "role": "enregistrement et diffusion vidéo", "family": "Création et diffusion",
        "page": "https://obsproject.com/download", "which": [],
        "exe": ["bin/64bit/obs64.exe"], "places": ["%ProgramFiles%/obs-studio"], "open": "gui",
    },
    "broadcast": {
        "name": "NVIDIA Broadcast", "role": "micro et caméra nettoyés par IA (cartes RTX)",
        "family": "Création et diffusion",
        "page": "https://www.nvidia.com/fr-fr/geforce/broadcasting/broadcast-app/", "which": [],
        "exe": ["NVIDIA Broadcast.exe"], "places": ["%ProgramFiles%/NVIDIA Corporation/NVIDIA Broadcast"],
        "open": "gui",
    },
    "battlenet": {
        "name": "Battle.net", "role": "lanceur officiel des jeux (WoW et ses versions)", "family": "Jeu",
        "page": "https://download.battle.net/", "which": [],
        "exe": ["Battle.net Launcher.exe", "Battle.net.exe"], "places": ["%ProgramFiles(x86)%/Battle.net"],
        "open": "gui",
    },
    "git": {
        "name": "Git", "role": "historique du code, dépôts GitHub", "family": "Socle de développement",
        "page": "https://git-scm.com/download/win", "which": ["git"], "exe": [], "places": [],
        "open": None, "version": ["--version"], "icons": ["../../git-bash.exe", "../git-bash.exe"],
    },
    "node": {
        "name": "Node.js", "role": "moteur de Claude Code, n8n et des outils web", "family": "Socle de développement",
        "page": "https://nodejs.org/fr/download", "which": ["node"], "exe": [], "places": [],
        "open": None, "version": ["--version"],
    },
    "python": {
        "name": "Python", "role": "moteur du Hub d'AetherTwin", "family": "Socle de développement",
        "page": "https://www.python.org/downloads/windows/", "which": ["python"], "exe": [], "places": [],
        "open": None, "version": ["--version"],
    },
    "windows_terminal": {
        "name": "Windows Terminal", "role": "terminal de Windows : Claude Code s'y ouvre",
        "family": "Socle de développement",
        "page": "https://aka.ms/terminal", "which": ["wt"], "exe": ["wt.exe"],
        "places": ["%LOCALAPPDATA%/Microsoft/WindowsApps"], "open": "gui",   # alias du Microsoft Store
        "packages": "Microsoft.WindowsTerminal_",
        "appx": ("Microsoft.WindowsTerminal", "Images/Square150x150Logo.scale-200.png"),
    },
    "vscode": {
        "name": "Visual Studio Code", "role": "éditeur de code", "family": "Socle de développement",
        "page": "https://code.visualstudio.com/Download", "which": ["code"],
        "exe": ["Code.exe"],
        "places": ["%LOCALAPPDATA%/Programs/Microsoft VS Code", "%ProgramFiles%/Microsoft VS Code"],
        "open": "gui",
    },
}


def _hardware() -> dict[str, dict[str, Any]]:
    """Outils du matériel (ASUS, CPUID, LibreHardwareMonitor), repris de la liste de core.hardware.system_info."""
    from core.hardware import system_info

    out: dict[str, dict[str, Any]] = {}
    for key, tool in system_info.TOOLS.items():
        spec: dict[str, Any] = {"name": tool["nom"], "role": tool["role"], "family": "Matériel",
                                "page": tool.get("telecharger", ""), "which": [], "exe": [], "places": [],
                                "paths": list(tool.get("paths", [])), "process": tool.get("process", ""),
                                "open": f"system:{key}"}
        if tool.get("appx"):
            family = tool["appx"].split("!")[0]
            spec["packages"] = family.split("_")[0] + "_"
            spec["appx"] = (family.split("_")[0], "Assets/MediumTile/Square150x150Logo.scale-200.png")
        out[key] = spec
    return out


TOOLS.update({k: v for k, v in _hardware().items() if k not in TOOLS})
# ordre d'affichage : famille par famille (tri stable : l'ordre des outils dans une famille ne change pas)
TOOLS = dict(sorted(TOOLS.items(), key=lambda kv: FAMILIES.index(kv[1]["family"])))

# Logiciels dont AetherTwin a besoin (core.setup_jobs) : marqués sur leur carte, pas répétés ailleurs.
DEPENDENCY_OF = {"python": "python", "git": "git", "ollama": "ollama", "claude_code": "claude_code",
                 "windows_terminal": "windows_terminal", "hermes": "hermes", "omniroute": "omniroute",
                 "comfyui": "comfyui"}


def dependencies() -> dict[str, dict[str, str]]:
    """{outil: {"need": "requis"|"facultatif", "why": rôle pour AetherTwin}} d'après core.setup_jobs."""
    from core import setup_jobs

    out = {}
    for dep_id, _group, name, role, _link, _test in setup_jobs.EXTERNAL:
        tool = next((t for t, d in DEPENDENCY_OF.items() if d == dep_id), None)
        if tool:
            out[tool] = {"need": "facultatif" if "facultatif" in name else "requis", "why": role}
    return out


def check_tool(tool: Any) -> str:
    key = str(tool or "").strip().lower()
    if key not in TOOLS:
        raise ValueError(f"outil inconnu : {key!r}")
    return key


def expand(place: str) -> Path:
    return Path(os.path.expandvars(place.replace("/", os.sep)))


class Tools:
    """Détection, ouverture et plan de redéploiement des outils externes."""

    def __init__(self, data_dir: Path, folders: dict[str, Any] | None = None, which=shutil.which,
                 run=subprocess.run, popen=subprocess.Popen, env: dict[str, str] | None = None) -> None:
        self.root = data_dir
        self.folders = {str(k).lower(): str(v) for k, v in (folders or {}).items() if v}
        self.which, self.run, self.popen = which, run, popen
        self.env = env if env is not None else os.environ
        self._versions: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()
        self.icons_dir: Path | None = None       # icônes extraites (le module y range data/artcraft/icons/outils)

    # ---------- détection ----------
    def _dirs(self, key: str) -> list[Path]:
        spec = TOOLS[key]
        dirs = [Path(self.folders[key])] if key in self.folders else []
        for place in spec.get("places", []):
            path = expand(place)
            if "%" not in str(path):        # variable absente sur cette machine : emplacement ignoré
                dirs.append(path)
        return dirs

    def locate(self, key: str) -> dict[str, str]:
        """{"exe": programme, "dir": dossier} ; vide si l'outil n'est pas trouvé."""
        spec = TOOLS[key]
        if spec.get("same_as"):
            found = self.locate(spec["same_as"])
            return {**found, "dir": self.folders.get(key, found.get("dir", ""))} if found else {}
        for path in spec.get("paths", []):
            if Path(path).is_file():
                return {"exe": str(path), "dir": str(Path(path).parent)}
        for d in self._dirs(key):
            if not d.is_dir():
                continue
            for pattern in spec.get("exe", []):
                hit = next(iter(sorted(d.glob(pattern))), None)
                if hit and hit.is_file():
                    return {"exe": str(hit), "dir": str(d)}
            for marker in spec.get("marker", []):
                if (d / marker).exists():
                    return {"exe": "", "dir": str(d)}
        for name in spec.get("which", []):
            path = self.which(name)
            if path:
                return {"exe": str(path), "dir": str(Path(path).parent)}
        prefix = spec.get("packages")
        if prefix:      # application du Microsoft Store : son dossier de données existe
            packages = Path(self.env.get("LOCALAPPDATA", "")) / "Packages"
            if self.env.get("LOCALAPPDATA") and packages.is_dir() and any(packages.glob(f"{prefix}*")):
                return {"exe": "", "dir": ""}
        return {}

    # ---------- versions (lues en arrière-plan, gardées 10 minutes) ----------
    def version(self, key: str, found: dict[str, str]) -> str:
        spec = TOOLS[key]
        how = spec.get("version")
        if not how or not found:
            return ""
        if isinstance(how, str) and how.startswith("npm:"):
            pkg = Path(found.get("dir", "")) / "node_modules" / how[4:] / "package.json"
            try:
                return str(json.loads(pkg.read_text(encoding="utf-8")).get("version", ""))
            except (OSError, ValueError):
                return ""
        exe = found.get("exe") or ""
        if not exe:
            return ""
        with self._lock:
            cached = self._versions.get(key)
        if cached and time.time() - cached[0] < VERSION_TTL:
            return cached[1]
        threading.Thread(target=self._read_version, args=(key, exe, list(how)), daemon=True).start()
        return cached[1] if cached else ""

    def _read_version(self, key: str, exe: str, args: list[str]) -> None:
        if os.path.basename(exe).lower() == "ollama app.exe":
            exe = str(Path(exe).with_name("ollama.exe"))
        try:
            out = self.run([exe, *args], capture_output=True, text=True, timeout=15,  # noqa: S603 — outil installé
                           encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            text = (out.stdout or out.stderr or "").strip().splitlines()
            line = next((t for t in text if any(c.isdigit() for c in t)), "")
        except (OSError, subprocess.SubprocessError, ValueError):
            line = ""
        with self._lock:
            self._versions[key] = (time.time(), line[:80])

    def running(self) -> set[str]:
        """Noms des processus en cours (minuscules), pour dire « ouvert » sur les outils du matériel."""
        try:
            import psutil
            return {(p.info.get("name") or "").lower() for p in psutil.process_iter(["name"])}
        except Exception:
            return set()

    def catalog(self) -> list[dict[str, Any]]:
        out = []
        deps = dependencies()
        procs = self.running() if any(s.get("process") for s in TOOLS.values()) else set()
        for key, spec in TOOLS.items():
            found = self.locate(key)
            opener = spec.get("open")
            dep = deps.get(key, {})
            out.append({"tool": key, "name": spec["name"], "role": spec["role"], "family": spec["family"],
                        "page": spec.get("page", ""), "npm": spec.get("npm", ""),
                        "installed": bool(found), "exe": found.get("exe", ""), "dir": found.get("dir", ""),
                        "version": self.version(key, found), "open": opener or "",
                        "icon": bool(self.icons_dir and (self.icons_dir / f"{key}.png").is_file()),
                        "running": bool(found) and bool(spec.get("process")) and spec["process"].lower() in procs,
                        "aethertwin": dep.get("need", ""), "aethertwin_role": dep.get("why", ""),
                        "can_open": bool(found) and bool(opener) and (opener != "gui" or bool(found.get("exe")))})
        return out

    # ---------- ouverture ----------
    def open(self, tool: Any) -> dict[str, Any]:
        key = check_tool(tool)
        spec, found = TOOLS[key], self.locate(key)
        opener = spec.get("open")
        if not found:
            raise ValueError(f"{spec['name']} n'est pas installé")
        if not opener:
            raise ValueError(f"{spec['name']} ne s'ouvre pas depuis le Hub")
        if opener.startswith("hub:"):
            return {"tool": key, "hub": opener[4:]}
        if opener.startswith("system:"):
            from core.hardware import system_info
            return {"tool": key, "exe": found.get("exe", ""), "name": system_info.launch_tool(opener[7:])}
        exe, folder = found.get("exe", ""), found.get("dir", "")
        if opener == "folder" or (opener == "console" and not exe):
            return self.open_folder(key)
        if opener == "gui":
            self.popen([exe], cwd=str(Path(exe).parent), creationflags=DETACHED,  # noqa: S603 — programme installé
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"tool": key, "exe": exe}
        # console : une fenêtre de commande visible ; un lanceur .bat (n8n) part de son dossier, un agent (Claude
        # Code, Hermes) du dossier personnel
        cwd = folder if exe.lower().endswith(".bat") else str(Path.home())
        self.popen(["cmd.exe", "/k", exe], cwd=cwd, creationflags=NEW_CONSOLE)  # noqa: S603, S607
        return {"tool": key, "exe": exe, "console": True}

    def open_folder(self, tool: Any) -> dict[str, Any]:
        key = check_tool(tool)
        found = self.locate(key)
        folder = found.get("dir") or (str(Path(found["exe"]).parent) if found.get("exe") else "")
        if not folder or not Path(folder).is_dir():
            raise ValueError(f"dossier de {TOOLS[key]['name']} introuvable")
        self.popen(["explorer.exe", folder], creationflags=DETACHED)  # noqa: S603, S607 — explorateur de Windows
        return {"tool": key, "dir": folder}

    # ---------- icônes officielles (prises dans les fichiers installés, gardées sur ce PC) ----------
    def _appx_dir(self, name: str) -> Path | None:
        """Dossier d'installation d'un paquet du Microsoft Store (lu par PowerShell, sans droits particuliers)."""
        try:
            out = self.run(["powershell", "-NoProfile", "-Command",  # noqa: S603, S607 — commande fixe
                            f"(Get-AppxPackage -Name '{name}' | Select-Object -First 1).InstallLocation"],
                           capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            path = (out.stdout or "").strip()
        except (OSError, subprocess.SubprocessError):
            return None
        return Path(path) if path and Path(path).is_dir() else None

    def icon_sources(self, key: str) -> list[Path]:
        """Fichiers où chercher l'icône de l'outil, du plus fidèle au plus générique."""
        spec = TOOLS[key]
        if spec.get("icon_of"):
            return self.icon_sources(spec["icon_of"])
        if spec.get("appx"):
            name, logo = spec["appx"]
            where = self._appx_dir(name)
            return [where / logo] if where else []
        found = self.locate(key)
        if not found:
            return []
        exe, folder = found.get("exe", ""), found.get("dir", "")
        base = Path(folder) if folder else Path(exe).parent
        out = [(base / rel).resolve() for rel in spec.get("icons", [])]
        out += [(Path(exe).parent / rel).resolve() for rel in spec.get("embedded", []) if exe]
        if exe and exe.lower().endswith(".exe") and spec.get("exe_icon", True):
            out.append(Path(exe))
        return out

    def fetch_icons(self, dest: Path) -> dict[str, Any]:
        """Extrait l'icône de chaque outil installé en PNG 128 px dans `dest` (rien n'est téléchargé)."""
        from modules.artcraft import icones

        dest.mkdir(parents=True, exist_ok=True)
        got, failed = [], []
        for key, spec in TOOLS.items():
            sources = [p for p in self.icon_sources(key) if p.is_file()]
            for source in sources:
                try:
                    if source.name in spec.get("embedded", []):
                        ico = icones.web_favicon(source)
                        if ico is None:
                            raise ValueError("pas d'icône dans son interface web")
                        source = ico
                    (dest / f"{key}.png").write_bytes(icones.to_png(source))
                    got.append(key)
                    break
                except (OSError, ValueError) as exc:
                    last = f"{spec['name']} : {exc}"
            else:
                if self.locate(key):
                    failed.append(last if sources else f"{spec['name']} : pas d'icône livrée")
        return {"icons": got, "failed": failed}

    # ---------- plan de redéploiement ----------
    def ollama_models(self, url: str = "http://127.0.0.1:11434") -> list[str]:
        try:
            with urllib.request.urlopen(f"{url}/api/tags", timeout=3) as r:  # noqa: S310 — serveur local
                return sorted(m.get("name", "") for m in json.load(r).get("models", []) if m.get("name"))
        except (OSError, ValueError):
            return []

    def plan(self, artcraft: list[dict[str, Any]] | None = None, models: list[str] | None = None) -> dict[str, Any]:
        """Écrit `redeploiement.md` (et .json) : de quoi tout réinstaller sur une machine neuve, dans l'ordre."""
        tools = self.catalog()
        models = self.ollama_models() if models is None else models
        order = ("Socle de développement", "IA locale", "Claude", "Création et diffusion", "Jeu", "Matériel")
        lines = ["# Plan de redéploiement", "",
                 f"Écrit par le Hub d'AetherTwin le {time.strftime('%d/%m/%Y à %H:%M')}. Réinstaller dans cet ordre,",
                 "depuis les pages officielles (rien n'est fourni par AetherTwin). Les emplacements sont ceux de",
                 "cette machine : à reporter dans `config/local.yaml` (section `artcraft`, `outils_dossiers`).", ""]
        for family in order:
            lines += [f"## {family}", "", "| Outil | État | Version | Emplacement | Installation |",
                      "|---|---|---|---|---|"]
            for t in (t for t in tools if t["family"] == family):
                how = f"`{t['npm']}`" if t["npm"] else (f"[page officielle]({t['page']})" if t["page"] else "Hub")
                where = (t["dir"] or t["exe"]).replace("\\", "/")
                lines.append(f"| {t['name']} | {'installé' if t['installed'] else 'absent'} | {t['version'] or '—'} "
                             f"| {where or '—'} | {how} |")
            lines.append("")
        if artcraft:
            lines += ["## Suite ArtCraft", "", "Depuis l'onglet Outils externes (bouton Installer : publication "
                      "officielle, empreinte vérifiée).", ""]
            lines += [f"- {a['name']} : {'installé' if a['installed'] else 'absent'}"
                      f"{' — ' + a['version'] if a.get('version') else ''}" for a in artcraft]
            lines.append("")
        lines += ["## Modèles Ollama", ""]
        lines += [f"- `ollama pull {m}`" if ":" in m and "-64k" not in m else f"- {m} (variante créée ici : "
                  "Modelfile à refaire)" for m in models] or ["- (Ollama arrêté : liste non lue)"]
        lines.append("")
        self.root.mkdir(parents=True, exist_ok=True)
        md = self.root / "redeploiement.md"
        md.write_text("\n".join(lines), encoding="utf-8")
        (self.root / "redeploiement.json").write_text(json.dumps({"outils": tools, "artcraft": artcraft or [],
                                                                  "modeles_ollama": models}, ensure_ascii=False,
                                                                 indent=1), encoding="utf-8")
        return {"path": str(md), "text": "\n".join(lines)}
