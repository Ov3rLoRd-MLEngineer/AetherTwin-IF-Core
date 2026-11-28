"""linux_wsl : appels à `wsl.exe` (SIMULÉ par un faux lanceur), outils des agents, journal, module du Hub, serveur
MCP stdio (protocole réel, dans un sous-processus) et scripts bash essayés pour de vrai sous Linux."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from modules.linux_wsl import agent, wsl
from modules.linux_wsl.module import LinuxWslModule
from modules.linux_wsl.wsl import Wsl

ROOT = Path(__file__).resolve().parents[2]
LIST = "  NAME      STATE           VERSION\n* Ubuntu    Running         2\n  Debian    Stopped         2\n"


class FakeRunner:
    """Remplace subprocess.run : note chaque appel et rend la réponse prévue pour ce script."""

    def __init__(self, replies: dict[str, tuple[int, bytes, bytes]] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.replies = replies or {}

    def __call__(self, cmd: list[str], **kw: Any) -> subprocess.CompletedProcess:
        self.calls.append({"cmd": cmd, **kw})
        if cmd[1:] == ["-l", "-v"]:
            return subprocess.CompletedProcess(cmd, 0, LIST.encode("utf-16-le"), b"")
        script = cmd[cmd.index("-c") + 1]
        for key, (code, out, err) in self.replies.items():
            if key in script:
                return subprocess.CompletedProcess(cmd, code, out, err)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")


def make(tmp_path: Path, replies: dict | None = None, exe: str = "wsl.exe") -> tuple[Wsl, FakeRunner]:
    runner = FakeRunner(replies)
    return Wsl(distro="Ubuntu", journal=tmp_path / "journal.jsonl", runner=runner, exe=exe), runner


def test_arguments_go_through_exec_untouched(tmp_path: Path) -> None:
    w, runner = make(tmp_path, {"timeout --kill-after": (0, b"ok\n", b"")})
    result = w.run('echo "$HOME" && ls -la', cwd="/srv", timeout=5)
    call = runner.calls[-1]
    cmd = call["cmd"]
    # `--exec` : wsl.exe ne relit pas la ligne avec un shell (sinon « $1 » serait développé trop tôt)
    assert cmd[:5] == ["wsl.exe", "-d", "Ubuntu", "--exec", "bash"] and cmd[5] == "-c"
    assert cmd[7:] == ["aethertwin", "/srv", 'echo "$HOME" && ls -la', "5"]
    assert call["env"]["WSL_UTF8"] == "1" and call["timeout"] == 35
    assert "-u" not in cmd and "root" not in cmd
    assert result["exit_code"] == 0 and result["stdout"] == "ok\n" and not result["timed_out"]


def test_run_clamps_the_duration_and_rejects_bad_commands(tmp_path: Path) -> None:
    w, runner = make(tmp_path)
    w.run("true", timeout=99999)
    assert runner.calls[-1]["cmd"][-1] == str(wsl.MAX_TIMEOUT)
    w.run("true", timeout=0)
    assert runner.calls[-1]["cmd"][-1] == str(wsl.DEFAULT_TIMEOUT)
    for bad in ("", "   ", "a\x00b", "x" * (wsl.MAX_COMMAND + 1)):
        with pytest.raises(ValueError):
            w.run(bad)


def test_timeouts_and_errors_are_reported(tmp_path: Path) -> None:
    w, _ = make(tmp_path, {"timeout --kill-after": (124, b"", b"")})
    out = agent.call_tool("linux_run", {"command": "sleep 30", "timeout": 2}, w)
    assert out["ok"] is False and out["timed_out"] and "2 s" in out["note"]
    w, _ = make(tmp_path, {"timeout --kill-after": (3, b"", "oups é\n".encode())})
    out = agent.call_tool("linux_run", {"command": "exit 3"}, w)
    assert out == {**out, "ok": False, "exit_code": 3, "stderr": "oups é\n", "error": "code de sortie 3"}


def test_wsl_exe_hanging_is_a_timeout(tmp_path: Path) -> None:
    def hang(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess:
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    w = Wsl(journal=tmp_path / "j.jsonl", runner=hang, exe="wsl.exe")
    result = w.run("sleep 999", timeout=1)
    assert result["timed_out"] and result["exit_code"] == 124


def test_long_output_keeps_head_and_tail() -> None:
    text = "début\n" + "x" * 50_000 + "\nERREUR FINALE"
    clipped, cut = wsl.clip(text, 1000)
    assert cut and clipped.startswith("début") and clipped.endswith("ERREUR FINALE") and len(clipped) < 1100
    assert wsl.clip("court") == ("court", False)


def test_journal_records_every_action(tmp_path: Path) -> None:
    w, _ = make(tmp_path, {"cat >": (0, b"/home/u/aethertwin/a.txt\n", b"")})
    w.run("make test")
    w.write_file("~/aethertwin/a.txt", "bonjour")
    w.write_file("~/aethertwin/a.txt", "suite", append=True)
    entries = w.recent()
    assert [e["action"] for e in entries] == ["append", "write", "run"]   # le plus récent d'abord
    assert entries[2]["command"] == "make test" and entries[1]["bytes"] == 7
    assert all(e["distro"] == "Ubuntu" and e["t"] for e in entries)


def test_write_sends_content_on_stdin_and_reports_refusals(tmp_path: Path) -> None:
    w, runner = make(tmp_path, {"cat >": (0, b"/home/u/f.txt\n", b"")})
    w.write_file("~/f.txt", "Æther ✓", append=True)
    call = runner.calls[-1]
    assert call["input"] == "Æther ✓".encode() and call["cmd"][-2:] == ["~/f.txt", "a"]
    w, _ = make(tmp_path, {"cat >": (96, b"", "écriture refusée hors du dossier personnel : /etc/x\n".encode())})
    out = agent.call_tool("linux_write_file", {"path": "/etc/x", "content": "non"}, w)
    assert out == {"ok": False, "error": "écriture refusée hors du dossier personnel : /etc/x"}
    with pytest.raises(ValueError):
        w.write_file("~/gros", "x" * (wsl.MAX_FILE + 1))


def test_read_detects_binary_and_truncation(tmp_path: Path) -> None:
    w, _ = make(tmp_path, {"head -c": (0, b"5000\nbonjour", b"")})
    out = w.read_file("~/a.txt", max_bytes=7)
    assert out == {"path": "~/a.txt", "size": 5000, "binary": False, "text": "bonjour", "truncated": True}
    w, _ = make(tmp_path, {"head -c": (0, b"4\n\x7fELF\x00", b"")})
    assert w.read_file("/bin/ls")["binary"] is True
    w, _ = make(tmp_path, {"head -c": (97, b"", b"fichier introuvable : ~/x\n")})
    assert agent.call_tool("linux_read_file", {"path": "~/x"}, w) == {"ok": False, "error": "fichier introuvable : ~/x"}


def test_status_lists_distros_and_reads_the_script(tmp_path: Path) -> None:
    w, _ = make(tmp_path, {"os-release": (0, b"user=jo\nuid=1000\nos=Ubuntu 26.04 LTS\ncpus=12\n", b"")})
    s = w.status()
    assert s["available"] and s["os"] == "Ubuntu 26.04 LTS" and s["user"] == "jo"
    assert [d["name"] for d in s["installed"]] == ["Ubuntu", "Debian"] and s["installed"][0]["default"]
    root, _ = make(tmp_path, {"os-release": (0, b"user=root\nuid=0\n", b"")})
    assert root.status()["available"] is False
    other = Wsl(distro="Arch", journal=tmp_path / "j", runner=FakeRunner(), exe="wsl.exe")
    assert "non installée" in other.status()["reason"]
    absent, _ = make(tmp_path, exe="")
    assert absent.status()["available"] is False
    assert agent.call_tool("linux_run", {"command": "ls"}, absent)["ok"] is False


def test_bad_distro_names_and_unknown_tools(tmp_path: Path) -> None:
    for bad in ("", "-u root", "a b", "x;rm"):
        if bad:
            with pytest.raises(ValueError):
                Wsl(distro=bad)
    w, _ = make(tmp_path)
    assert agent.call_tool("rm_rf", {}, w) == {"ok": False, "error": "outil inconnu : rm_rf"}


def test_tool_specs_are_valid_function_schemas() -> None:
    names = [s["function"]["name"] for s in agent.TOOL_SPECS]
    assert names == ["linux_status", "linux_run", "linux_read_file", "linux_write_file"]
    for spec in agent.TOOL_SPECS:
        params = spec["function"]["parameters"]
        assert params["type"] == "object" and set(params["required"]) <= set(params["properties"])


def test_module_commands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    w, _ = make(tmp_path)
    monkeypatch.setattr(agent, "_WSL", w)
    module = LinuxWslModule.__new__(LinuxWslModule)
    assert module.run("tools", {})["mcp"] == "aethertwin_linux"
    assert module.run("tool", {"name": "linux_run", "arguments": {"command": "true"}})["ok"] is True
    assert module.run("journal", {"limit": 5})["entries"][0]["command"] == "true"
    with pytest.raises(ValueError):
        module.run("inconnue", {})


def test_hermes_registration_uses_the_mcp_script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from modules.dev_launcher import hermes_link
    from modules.genesis_lab import sources
    seen: dict[str, Any] = {}

    def fake_register(exe: str, name: str, args: list[str]) -> dict[str, Any]:
        seen.update(exe=exe, name=name, args=args)
        return {"ok": True}
    monkeypatch.setattr(sources, "hermes_exe", lambda: "hermes.exe")
    monkeypatch.setattr(hermes_link, "register_server", fake_register)
    monkeypatch.setattr(hermes_link, "hermes_home", lambda: tmp_path)
    module = LinuxWslModule.__new__(LinuxWslModule)
    out = module.run("hermes_register", {})
    assert seen["name"] == "aethertwin_linux" and seen["args"][0] == "-I"
    assert seen["args"][1].endswith(str(Path("modules") / "linux_wsl" / "mcp_server.py"))
    assert out["installe"] is True and out["nom"] == "aethertwin_linux"


def test_mcp_server_subprocess_lists_the_tools() -> None:
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    stdin = "".join(json.dumps(r) + "\n" for r in requests)
    proc = subprocess.run([sys.executable, "-I", str(ROOT / "modules" / "linux_wsl" / "mcp_server.py")],
                          input=stdin.encode("utf-8"), capture_output=True, cwd=ROOT, timeout=60, check=False)
    lines = [json.loads(line) for line in proc.stdout.decode("utf-8").splitlines() if line.strip()]
    assert [m["id"] for m in lines] == [1, 2], proc.stderr.decode("utf-8", "replace")
    assert lines[0]["result"]["serverInfo"]["name"] == "aethertwin-linux"
    assert [t["name"] for t in lines[1]["result"]["tools"]][:2] == ["linux_status", "linux_run"]


# ---------------------------------------------------------------------- scripts bash, pour de vrai (Linux)
LINUX = sys.platform.startswith("linux") and shutil.which("bash") and shutil.which("timeout") \
    and shutil.which("realpath") and hasattr(os, "geteuid") and os.geteuid() != 0
real = pytest.mark.skipif(not LINUX, reason="scripts bash essayés sous Linux (CI Ubuntu), utilisateur non root")


def bash(script: str, *args: str, home: Path, data: bytes = b"") -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", script, "aethertwin", *args], input=data, capture_output=True, timeout=60,
                          env={**os.environ, "HOME": str(home)}, check=False)


@real
def test_real_run_script(tmp_path: Path) -> None:
    proc = bash(wsl.RUN_SCRIPT, "~/aethertwin", 'pwd; echo "é $((6*7))"', "10", home=tmp_path)
    assert proc.returncode == 0 and proc.stdout.decode() == f"{tmp_path}/aethertwin\né 42\n"
    assert bash(wsl.RUN_SCRIPT, "~", "exit 3", "10", home=tmp_path).returncode == 3
    assert bash(wsl.RUN_SCRIPT, "~/absent", "true", "10", home=tmp_path).returncode == 97
    slow = bash(wsl.RUN_SCRIPT, "~", "sleep 20", "1", home=tmp_path)
    assert slow.returncode == 124
    # l'entrée clavier est fermée : une commande qui attend une saisie ne bloque pas
    assert bash(wsl.RUN_SCRIPT, "~", "read x; echo fin", "10", home=tmp_path).stdout == b"fin\n"


@real
def test_real_write_and_read_scripts(tmp_path: Path) -> None:
    out = bash(wsl.WRITE_SCRIPT, "~/aethertwin/d/f.txt", "w", home=tmp_path, data="Æther\n".encode())
    target = tmp_path / "aethertwin" / "d" / "f.txt"
    assert out.returncode == 0 and out.stdout.decode().strip() == str(target)
    bash(wsl.WRITE_SCRIPT, "~/aethertwin/d/f.txt", "a", home=tmp_path, data=b"2\n")
    assert target.read_text(encoding="utf-8") == "Æther\n2\n"
    for outside in ("/srv/hors.txt", "~/../hors.txt", f"{tmp_path}-voisin/x"):
        assert bash(wsl.WRITE_SCRIPT, outside, "w", home=tmp_path, data=b"x").returncode == 96, outside
    read = bash(wsl.READ_SCRIPT, "~/aethertwin/d/f.txt", "3", home=tmp_path)
    assert read.returncode == 0 and read.stdout == b"9\n\xc3\x86t"
    assert bash(wsl.READ_SCRIPT, "~/absent", "10", home=tmp_path).returncode == 97


@real
def test_real_status_script(tmp_path: Path) -> None:
    proc = bash(wsl.STATUS_SCRIPT, home=tmp_path)
    info = dict(line.split("=", 1) for line in proc.stdout.decode().splitlines() if "=" in line)
    assert info["uid"] == str(os.geteuid()) and int(info["cpus"]) >= 1 and info["home"] == str(tmp_path)
