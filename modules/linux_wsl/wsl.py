"""Ubuntu sous WSL, pour les agents du Hub : état, commandes, fichiers.

Chaque appel passe par `wsl.exe -d <distribution> --exec bash …` avec l'utilisateur par défaut de la distribution :
jamais `-u root`, et une commande refuse de tourner si cet utilisateur est root. `sudo` demande un mot de passe que
personne ne fournit (entrée standard fermée) : il échoue au lieu d'élever les droits.

Garde-fous :
- durée bornée **côté Linux** (`timeout`, puis arrêt forcé) : arrêter seulement `wsl.exe` laisserait tourner la
  commande dans Ubuntu ;
- sorties tronquées (début et fin gardés), fichiers lus jusqu'à 1 Mo ;
- écriture de fichiers limitée au dossier personnel Linux ; les commandes, elles, voient aussi les disques de
  Windows (`/mnt/c`…), comme tout programme de WSL : c'est écrit dans la description de l'outil ;
- chaque commande et chaque écriture est notée dans `data/linux_wsl/journal.jsonl` (visible dans le Hub).
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
JOURNAL = REPO_ROOT / "data" / "linux_wsl" / "journal.jsonl"
DEFAULT_DISTRO = "Ubuntu"
WORKDIR = "~/aethertwin"              # dossier de travail des agents dans Ubuntu (créé au besoin)
DEFAULT_TIMEOUT, MAX_TIMEOUT = 120, 900
MAX_OUTPUT = 20_000                   # caractères gardés par sortie (stdout, stderr)
MAX_FILE = 1_000_000                  # octets lus ou écrits au plus
MAX_COMMAND = 20_000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DISTRO_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

# $1 : dossier (« ~ » accepté), $2 : commande, $3 : durée maximale en secondes
RUN_SCRIPT = r'''
[ "$(id -u)" = 0 ] && { echo "refusé : l'utilisateur par défaut de la distribution est root" >&2; exit 98; }
mkdir -p "$HOME/aethertwin"
d="${1/#\~/$HOME}"
cd -- "$d" 2>/dev/null || { echo "dossier introuvable : $1" >&2; exit 97; }
exec timeout --kill-after=5 "$3" bash -lc "$2" </dev/null
'''
# $1 : chemin, $2 : octets au plus
READ_SCRIPT = r'''
p="${1/#\~/$HOME}"
[ -f "$p" ] || { echo "fichier introuvable : $1" >&2; exit 97; }
stat -c %s -- "$p"
head -c "$2" -- "$p"
'''
# $1 : chemin, $2 : « a » pour ajouter ; contenu sur l'entrée standard
WRITE_SCRIPT = r'''
[ "$(id -u)" = 0 ] && { echo "refusé : l'utilisateur par défaut de la distribution est root" >&2; exit 98; }
p="$(realpath -m -- "${1/#\~/$HOME}")"
case "$p" in "$HOME"/*) ;; *) echo "écriture refusée hors du dossier personnel : $1" >&2; exit 96;; esac
mkdir -p -- "$(dirname -- "$p")"
if [ "$2" = a ]; then cat >> "$p"; else cat > "$p"; fi
echo "$p"
'''
STATUS_SCRIPT = r'''
echo "user=$(id -un)"; echo "uid=$(id -u)"; . /etc/os-release 2>/dev/null; echo "os=$PRETTY_NAME"
echo "kernel=$(uname -r)"; echo "cpus=$(nproc)"
echo "mem_mb=$(free -m | awk '/^Mem:/ {print $2}')"; echo "free_mb=$(free -m | awk '/^Mem:/ {print $7}')"
echo "disk_free=$(df -h "$HOME" | awk 'NR==2 {print $4}')"; echo "home=$HOME"
echo "python3=$(python3 --version 2>&1)"; echo "git=$(git --version 2>&1)"
'''


def clip(text: str, limit: int = MAX_OUTPUT) -> tuple[str, bool]:
    """Garde le début et la fin d'une sortie trop longue (la fin porte souvent l'erreur)."""
    if len(text) <= limit:
        return text, False
    head = limit // 5
    return text[:head] + f"\n… [{len(text) - limit} caractères coupés] …\n" + text[-(limit - head):], True


class Wsl:
    def __init__(self, distro: str | None = None, journal: Path | None = None,
                 runner: Callable[..., Any] = subprocess.run, exe: str | None = None,
                 clock: Callable[[], float] = time.time) -> None:
        distro = distro or os.environ.get("AETHERTWIN_WSL_DISTRO") or DEFAULT_DISTRO
        if not DISTRO_NAME.match(distro):
            raise ValueError(f"nom de distribution invalide : {distro!r}")
        self.distro, self.journal, self.runner, self.clock = distro, journal or JOURNAL, runner, clock
        self.exe = exe if exe is not None else (shutil.which("wsl.exe") or "" if sys.platform == "win32" else "")
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ bas niveau
    def _wsl(self, args: list[str], timeout: float, data: bytes | None = None) -> subprocess.CompletedProcess:
        if not self.exe:
            raise RuntimeError("WSL n'est pas disponible sur ce PC (Windows avec WSL requis)")
        env = {**os.environ, "WSL_UTF8": "1"}     # messages de wsl.exe en UTF-8 (sinon en UTF-16)
        return self.runner([self.exe, *args], input=data if data is not None else b"", capture_output=True,
                           timeout=timeout, env=env, creationflags=NO_WINDOW)

    def _bash(self, script: str, args: list[str], timeout: float, data: bytes | None = None
              ) -> subprocess.CompletedProcess:
        # `--exec` : arguments transmis tels quels. Sans lui, wsl.exe recolle la ligne et la fait relire par le shell
        # de la distribution, qui développerait « $1 » et retirerait les guillemets avant bash.
        return self._wsl(["-d", self.distro, "--exec", "bash", "-c", script, "aethertwin", *args], timeout, data)

    def note(self, entry: dict[str, Any]) -> None:
        """Journal des actions des agents (une ligne JSON par action)."""
        entry = {"t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.clock())), "distro": self.distro,
                 **entry}
        with self._lock, contextlib.suppress(OSError):
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            with self.journal.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def recent(self, limit: int = 30) -> list[dict[str, Any]]:
        try:
            lines = self.journal.read_text(encoding="utf-8").splitlines()[-max(1, min(limit, 500)):]
        except OSError:
            return []
        out = []
        for line in lines:
            with contextlib.suppress(ValueError):
                out.append(json.loads(line))
        return out[::-1]

    # ------------------------------------------------------------------ outils
    def distros(self) -> list[dict[str, Any]]:
        """Distributions installées (`wsl -l -v`) : nom, état, version de WSL, par défaut ou non."""
        proc = self._wsl(["-l", "-v"], timeout=20)
        text = proc.stdout.decode("utf-8", "replace").replace("\x00", "")
        out = []
        for line in text.splitlines()[1:]:
            parts = line.replace("*", " ").split()
            if len(parts) >= 3:
                out.append({"name": parts[0], "state": parts[1], "version": parts[2],
                            "default": line.lstrip().startswith("*")})
        return out

    def status(self) -> dict[str, Any]:
        if not self.exe:
            return {"available": False, "reason": "WSL absent (Windows avec WSL requis)", "distro": self.distro}
        installed = self.distros()
        names = [d["name"] for d in installed]
        if self.distro not in names:
            return {"available": False, "reason": f"distribution « {self.distro} » non installée",
                    "distro": self.distro, "installed": installed}
        proc = self._bash(STATUS_SCRIPT, [], timeout=60)
        info = dict(line.split("=", 1) for line in proc.stdout.decode("utf-8", "replace").splitlines() if "=" in line)
        root = info.get("uid") == "0"
        return {"available": not root, "distro": self.distro, "installed": installed, "workdir": WORKDIR, **info,
                **({"reason": "l'utilisateur par défaut est root : les commandes sont refusées"} if root else {})}

    def run(self, command: str, cwd: str = WORKDIR, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
        command = str(command or "").strip()
        if not command:
            raise ValueError("commande vide")
        if len(command) > MAX_COMMAND:
            raise ValueError(f"commande trop longue (plus de {MAX_COMMAND} caractères)")
        if "\x00" in command or "\x00" in str(cwd):
            raise ValueError("caractère nul refusé")
        seconds = int(max(1, min(float(timeout or DEFAULT_TIMEOUT), MAX_TIMEOUT)))
        start = time.monotonic()
        try:
            proc = self._bash(RUN_SCRIPT, [str(cwd or WORKDIR), command, str(seconds)], timeout=seconds + 30)
            code = proc.returncode
            out, err = proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            code, out, err = 124, "", "wsl.exe ne répond plus"
        timed_out = code in (124, 137)
        stdout, cut_out = clip(out)
        stderr, cut_err = clip(err)
        result = {"exit_code": code, "stdout": stdout, "stderr": stderr, "seconds": round(time.monotonic() - start, 2),
                  "timed_out": timed_out, "truncated": cut_out or cut_err, "cwd": str(cwd or WORKDIR)}
        if timed_out:
            result["note"] = f"arrêtée au bout de {seconds} s"
        self.note({"action": "run", "command": command[:2000], "cwd": result["cwd"], "exit_code": code,
                   "seconds": result["seconds"]})
        return result

    def read_file(self, path: str, max_bytes: int = 200_000) -> dict[str, Any]:
        path = str(path or "").strip()
        if not path:
            raise ValueError("chemin vide")
        limit = int(max(1, min(int(max_bytes or 200_000), MAX_FILE)))
        proc = self._bash(READ_SCRIPT, [path, str(limit)], timeout=60)
        if proc.returncode != 0:
            raise ValueError(proc.stderr.decode("utf-8", "replace").strip() or "lecture impossible")
        size_line, _, data = proc.stdout.partition(b"\n")
        size = int(size_line or 0)
        if b"\x00" in data[:8192]:
            return {"path": path, "size": size, "binary": True, "text": "", "truncated": size > limit}
        return {"path": path, "size": size, "binary": False, "text": data.decode("utf-8", "replace"),
                "truncated": size > limit}

    def write_file(self, path: str, content: str, append: bool = False) -> dict[str, Any]:
        path = str(path or "").strip()
        if not path:
            raise ValueError("chemin vide")
        data = str(content if content is not None else "").encode("utf-8")
        if len(data) > MAX_FILE:
            raise ValueError(f"contenu trop long (plus de {MAX_FILE} octets)")
        proc = self._bash(WRITE_SCRIPT, [path, "a" if append else "w"], timeout=60, data=data)
        if proc.returncode != 0:
            raise ValueError(proc.stderr.decode("utf-8", "replace").strip() or "écriture impossible")
        written = proc.stdout.decode("utf-8", "replace").strip()
        self.note({"action": "append" if append else "write", "path": written, "bytes": len(data)})
        return {"path": written, "bytes": len(data), "append": bool(append)}
