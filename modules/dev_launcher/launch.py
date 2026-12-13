"""Lancement de Claude Code local : fichier de lancement (.bat), Windows Terminal ou terminal du Hub.

Le fichier de lancement ne contient aucun secret : le jeton « ollama » est une valeur factice attendue par Ollama
et OmniRoute, et `ANTHROPIC_API_KEY` est vidée (une vraie clé ne doit jamais partir vers un serveur local).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from modules.dev_launcher.catalog import MODEL_ID

BRIDGE = Path(__file__).with_name("bridge_mcp.py")
LINUX_MCP = Path(__file__).resolve().parents[1] / "linux_wsl" / "mcp_server.py"   # Ubuntu (WSL), module linux_wsl
VOICE_MCP = Path(__file__).resolve().parents[1] / "voice" / "mcp_server.py"   # voix et studio audio, module voice
WDS_MCP = Path(__file__).resolve().parents[1] / "wow_dev_sandbox" / "mcp_server.py"   # bac à sable des addons
INHERITED_SESSION_VARS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_SESSION_ID",
                          "CLAUDE_CODE_HOST_SESSION_ID", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN",
                          "CLAUDE_CODE_SIMPLE", "CLAUDE_CODE_MAX_OUTPUT_TOKENS", "CLAUDE_EFFORT")

# Outils essentiels (option du lanceur) : avec les ~20 outils de Claude Code, les modèles locaux écrivent souvent
# leurs appels en texte au lieu de les émettre. Les outils MCP (Hermes, Hub) restent disponibles. Avec cette
# option, seuls les serveurs MCP passés au lancement sont chargés (`--strict-mcp-config`) : les serveurs globaux de
# l'utilisateur (ex. un serveur de ~300 outils) remplissaient le contexte et le modèle appelait le mauvais outil.
ESSENTIAL_TOOLS = "Read,Write,Edit,Glob,Grep,Bash"


class LaunchError(ValueError):
    """Modèle, dossier ou mode de lancement refusé."""


def claude_command(claude_dir: Path | None) -> list[str]:
    """Claude Code installé dans le dossier du Claude Code local, sinon celui du PATH, sinon npx."""
    if claude_dir:
        local = Path(claude_dir) / "node_modules" / ".bin" / "claude.cmd"
        if local.is_file():
            return [str(local)]
    found = shutil.which("claude")
    if found:
        return [found]
    return ["npx", "--yes", "@anthropic-ai/claude-code"]


def windows_terminal() -> str:
    found = shutil.which("wt")
    if found:
        return found
    candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WindowsApps" / "wt.exe"
    return str(candidate) if os.environ.get("LOCALAPPDATA") and candidate.exists() else ""


def route_env(route: str, model: str, context: int, ollama_url: str, omniroute_url: str,
              llamacpp_url: str = "http://127.0.0.1:8092") -> dict[str, str]:
    """Variables d'environnement de Claude Code pour la route choisie."""
    if not MODEL_ID.match(model or ""):
        raise LaunchError("identifiant de modèle invalide")
    if route == "ollama":
        base, name = ollama_url.rstrip("/"), model
    elif route == "llamacpp":
        base, name = llamacpp_url.rstrip("/"), model     # llama-server sert /v1/messages, comme Ollama
    elif route == "omniroute":
        base = omniroute_url.rstrip("/")
        base = base if base.endswith("/v1") else base + "/v1"
        name = model
    else:
        raise LaunchError("route inconnue (ollama, llamacpp ou omniroute)")
    window = max(4096, min(int(context or 0) or 32768, 2_000_000))
    return {
        "ANTHROPIC_BASE_URL": base,
        "ANTHROPIC_AUTH_TOKEN": "ollama",  # valeur factice attendue par le serveur local
        "ANTHROPIC_API_KEY": "",
        "ANTHROPIC_MODEL": name,
        # Tâches de fond de Claude Code (titres, résumés) : même modèle, sinon il demande un « haiku » inexistant.
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": name, "ANTHROPIC_DEFAULT_SONNET_MODEL": name,
        "ANTHROPIC_DEFAULT_OPUS_MODEL": name,
        # Contexte réel du modèle : sinon Claude Code suppose 200 k et ne résume pas la conversation à temps.
        "CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(window),
        "ANTHROPIC_CONTEXT_LENGTH": str(window),  # lu par OmniRoute
        # Réserve de réponse : par défaut 32 k pour un modèle inconnu, retirés du contexte ; avec 64 k et ~25 k de
        # prompt, Claude Code se croyait plein dès le premier message (« 0 % until auto-compact »).
        "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(min(8192, window // 8)),
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }


# Nos serveurs MCP (stdio, lancés par le client lui-même) : nom, module. Une seule liste, pour Claude Code local et
# pour la déclaration chez Hermes et Claude Code (scripts/brancher_mcp.py). Le courrier (lecture seule, aucun envoi)
# y est depuis le 13/12, à la demande d'Ov3rLoRd.
OWN_SERVERS: tuple[tuple[str, str], ...] = (
    ("aethertwin_voice", "voice"), ("aethertwin_wowsandbox", "wow_dev_sandbox"), ("aethertwin_linux", "linux_wsl"),
    ("aethertwin_calc", "calc_cas"), ("aethertwin_pixel", "pixel_studio"), ("aethertwin_dico", "dict_lab"),
    ("aethertwin_chimie", "chem_lab"), ("aethertwin_donnees", "data_lab"), ("aethertwin_verif", "verif"),
    ("aethertwin_navigateur", "browser"), ("aethertwin_courrier", "mail_mcp"),
)
MODULES_DIR = Path(__file__).resolve().parents[1]


def hub_python() -> str:
    python = sys.executable
    return python[:-5] + ".exe" if python.lower().endswith("pythonw.exe") else python


def own_servers(linux: bool | None = None) -> dict[str, dict[str, Any]]:
    """{nom: {"command", "args"}} de nos serveurs présents sur ce PC (Ubuntu seulement si WSL est là)."""
    if linux is None:
        linux = sys.platform == "win32" and bool(shutil.which("wsl.exe"))
    out = {}
    for name, module in OWN_SERVERS:
        script = MODULES_DIR / module / "mcp_server.py"
        if script.is_file() and (linux or module != "linux_wsl"):
            out[name] = {"command": hub_python(), "args": ["-I", str(script)]}
    return out


def mcp_config(path: Path, role: str = "claude", linux: bool | None = None,
               extra: dict[str, Any] | None = None) -> Path:
    """Configuration MCP passée à Claude Code local (`--mcp-config`) : le pont vers Hermes et le Hub, puis tous nos
    serveurs (OWN_SERVERS), puis `extra` (`dev_launcher.mcp_extra` de config/local.yaml : serveurs d'autres
    dépôts, ex. le JRPG ; leurs chemins restent sur ce PC)."""
    servers: dict[str, Any] = {"aethertwin": {"command": hub_python(), "args": ["-I", str(BRIDGE), role]}}
    servers.update(own_servers(linux))
    for name, spec in (extra or {}).items():
        if isinstance(spec, dict) and spec.get("command"):
            servers[str(name)] = {"command": str(spec["command"]), "args": [str(a) for a in spec.get("args") or []]}
    data = {"mcpServers": servers}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def _safe(text: str, what: str) -> str:
    if any(ch in text for ch in '"%^&|<>\r\n'):
        raise LaunchError(f"{what} : caractère interdit")
    return text


def batch_script(env: dict[str, str], folder: Path, command: list[str], title: str,
                 mcp: Path | None = None, tools: str = "", confirm: bool = False, prompt: str = "") -> str:
    """Contenu du .bat : variables, dossier de travail, puis Claude Code (`prompt` : premier message, facultatif)."""
    lines = ["@echo off", "chcp 65001 >nul", f"title {_safe(title, 'titre')[:60]}"]
    # Variables d'une session Claude Code qui aurait lancé le Hub : la nouvelle session part d'un état propre.
    lines += [f'set "{name}="' for name in INHERITED_SESSION_VARS]
    lines += [f'set "{key}={_safe(value, key)}"' for key, value in env.items()]
    lines += [f'cd /d "{_safe(str(folder), "dossier")}"',
              "echo Claude Code local : " + _safe(env["ANTHROPIC_MODEL"], "modèle") + " via "
              + env["ANTHROPIC_BASE_URL"]]
    args = " ".join(f'"{_safe(part, "commande")}"' for part in command)
    extra = f' --mcp-config "{_safe(str(mcp), "mcp")}"' if mcp else ""
    extra += f' --tools "{_safe(tools, "outils")}" --strict-mcp-config' if tools else ""
    # « default » : Claude Code demande avant chaque modification ou commande, même si le mode « auto » est réglé
    # dans les réglages globaux (son classificateur tournerait alors sur le modèle local).
    extra += ' --permission-mode "default"' if confirm else ""
    extra += f' "{_safe(prompt, "premier message")}"' if prompt else ""
    lines.append(f'call {args} --model "{env["ANTHROPIC_MODEL"]}"{extra}')
    return "\r\n".join(lines) + "\r\n"


def write_launch(launches: Path, script: str, keep: int = 30) -> Path:
    """Écrit le fichier de lancement (dossier du module, ignoré par Git) ; garde les 30 derniers."""
    launches.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    n = time.time_ns() % 1000000
    path = launches / f"claude_{stamp}_{n:06d}.bat"
    while path.exists():  # horloge grossière (Windows) : deux lancements dans le même tic auraient le même nom
        n += 1
        path = launches / f"claude_{stamp}_{n:06d}.bat"
    path.write_text(script, encoding="utf-8")
    for old in sorted(launches.glob("claude_*.bat"))[:-keep]:
        old.unlink(missing_ok=True)
    return path


def open_in_windows_terminal(bat: Path, folder: Path, title: str, spawner: Any = subprocess.Popen) -> str:
    """Ouvre le lancement dans Windows Terminal (repli : une console classique)."""
    from core.terminals import child_env

    wt = windows_terminal()
    env = child_env()
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    if wt:
        spawner([wt, "-w", "new", "--title", title[:60], "-d", str(folder), "cmd", "/k", str(bat)],
                cwd=str(folder), env=env, creationflags=flags, close_fds=True)
        return "Windows Terminal"
    spawner(["cmd", "/c", "start", "", "cmd", "/k", str(bat)], cwd=str(folder), env=env, creationflags=flags,
            close_fds=True)
    return "console Windows"
