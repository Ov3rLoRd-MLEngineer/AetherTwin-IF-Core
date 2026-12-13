"""Outils externes de la machine : détection, ouverture, plan de redéploiement — sans réseau ni vrai programme."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from modules.artcraft import outils as O


def make_tools(tmp_path: Path, folders=None, which=None, launched=None):
    calls = launched if launched is not None else []

    def popen(cmd, **kw):
        calls.append((cmd, kw.get("cwd")))

    def run(cmd, **kw):
        class R:
            stdout = f"{Path(cmd[0]).stem} version 1.2.3\n"
            stderr = ""
        return R()

    return O.Tools(tmp_path / "data", folders or {}, which=which or (lambda name: None), run=run, popen=popen,
                   env={"LOCALAPPDATA": str(tmp_path / "local")})


def test_catalog_lists_every_family_and_finds_declared_folders(tmp_path: Path) -> None:
    llama = tmp_path / "llama.cpp" / "b100"
    llama.mkdir(parents=True)
    (llama / "llama-server.exe").write_bytes(b"")
    n8n = tmp_path / "n8n"
    (n8n / "node_modules" / "n8n").mkdir(parents=True)
    (n8n / "node_modules" / "n8n" / "package.json").write_text('{"version": "2.50.8"}', encoding="utf-8")
    (n8n / "lancer_n8n.bat").write_text("@echo off\n", encoding="utf-8")
    tools = make_tools(tmp_path, {"llamacpp": str(tmp_path / "llama.cpp"), "n8n": str(n8n)})
    cat = {t["tool"]: t for t in tools.catalog()}
    assert {t["family"] for t in cat.values()} == set(O.FAMILIES)
    assert cat["llamacpp"]["installed"] and cat["llamacpp"]["exe"].endswith("llama-server.exe")
    assert cat["n8n"]["installed"] and cat["n8n"]["version"] == "2.50.8" and cat["n8n"]["npm"] == "npm install n8n"
    assert not cat["obs"]["installed"] and cat["obs"]["page"].startswith("https://")
    # chaque outil a une page officielle en https (sauf le lanceur du Hub, interne)
    assert all(t["page"].startswith("https://") for k, t in cat.items() if k != "claude_local")


def test_path_and_store_detection_and_version_in_background(tmp_path: Path) -> None:
    exe = tmp_path / "bin" / "ollama.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    (tmp_path / "local" / "Packages" / "Claude_abc").mkdir(parents=True)
    tools = make_tools(tmp_path, which=lambda name: str(exe) if name == "ollama" else None)
    cat = {t["tool"]: t for t in tools.catalog()}
    assert cat["ollama"]["installed"] and cat["claude_app"]["installed"] and not cat["claude_app"]["can_open"]
    for thread in list(__import__("threading").enumerate()):
        if thread.name.startswith("Thread") and thread.daemon:
            thread.join(timeout=2)
    assert "1.2.3" in {t["tool"]: t for t in tools.catalog()}["ollama"]["version"]


def test_open_uses_the_right_way_for_each_tool(tmp_path: Path) -> None:
    calls: list = []
    obs = tmp_path / "obs" / "bin" / "64bit"
    obs.mkdir(parents=True)
    (obs / "obs64.exe").write_bytes(b"")
    n8n = tmp_path / "n8n"
    n8n.mkdir()
    (n8n / "lancer_n8n.bat").write_text("@echo off\n", encoding="utf-8")
    claude = tmp_path / "npm" / "claude.cmd"
    claude.parent.mkdir()
    claude.write_bytes(b"")
    tools = make_tools(tmp_path, {"obs": str(tmp_path / "obs"), "n8n": str(n8n)},
                       which=lambda name: str(claude) if name == "claude" else None, launched=calls)
    assert tools.open("obs")["exe"].endswith("obs64.exe") and calls[-1][1] == str(obs)   # OBS veut son dossier
    tools.open("n8n")
    assert calls[-1][0][:2] == ["cmd.exe", "/k"] and calls[-1][1] == str(n8n)
    assert tools.open("claude_local") == {"tool": "claude_local", "hub": "developpement"}
    with pytest.raises(ValueError, match="pas installé"):
        tools.open("battlenet")
    with pytest.raises(ValueError, match="inconnu"):
        tools.open("rien")


def test_redeploy_plan_lists_tools_versions_and_ollama_models(tmp_path: Path) -> None:
    n8n = tmp_path / "n8n"
    (n8n / "node_modules" / "n8n").mkdir(parents=True)
    (n8n / "node_modules" / "n8n" / "package.json").write_text('{"version": "2.50.8"}', encoding="utf-8")
    tools = make_tools(tmp_path, {"n8n": str(n8n)})
    plan = tools.plan([{"name": "PhotoCraft", "installed": True, "version": "v0.23.1"}],
                      models=["qwen3-coder:30b-a3b-q4_K_M", "qwen4:35b-a3b-64k"])
    text = plan["text"]
    assert text.index("## Socle de développement") < text.index("## IA locale") < text.index("## Jeu")
    assert "| n8n | installé | 2.50.8 |" in text and "`npm install n8n`" in text
    assert "PhotoCraft : installé — v0.23.1" in text
    assert "`ollama pull qwen3-coder:30b-a3b-q4_K_M`" in text and "qwen4:35b-a3b-64k (variante créée ici" in text
    saved = json.loads((tmp_path / "data" / "redeploiement.json").read_text(encoding="utf-8"))
    assert saved["modeles_ollama"][1] == "qwen4:35b-a3b-64k" and Path(plan["path"]).is_file()


# ---------- icônes officielles (prises dans les fichiers installés, rien n'est téléchargé) ----------
def _ico_bytes(size: int = 48) -> bytes:
    import io

    from PIL import Image

    img = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
    img.paste((200, 40, 40, 255), (size // 2, size // 2, size * 3 // 2, size * 3 // 2))   # logo entouré de marges
    out = io.BytesIO()
    img.save(out, "ICO", sizes=[(size * 2, size * 2)])
    return out.getvalue()


def test_icons_are_square_png_cropped_to_the_logo(tmp_path: Path) -> None:
    import io

    from PIL import Image

    from modules.artcraft import icones

    png = icones.to_png(_ico_bytes())
    with Image.open(io.BytesIO(png)) as img:
        assert img.size == (128, 128) and img.getpixel((64, 64))[3] == 255
        assert img.getpixel((2, 64))[3] == 255          # marges transparentes retirées : le logo remplit le carré
    not_pe = tmp_path / "faux.exe"
    not_pe.write_bytes(b"ceci n'est pas un programme" * 10)
    with pytest.raises(icones.PEError):
        icones.to_png(not_pe)


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="lit les ressources d'un vrai programme Windows")
def test_icon_is_read_from_a_real_windows_program() -> None:
    import sys

    from modules.artcraft import icones

    ico = icones.exe_ico(Path(sys.executable))
    assert ico is None or ico[:4] == b"\0\0\1\0"        # en-tête d'un fichier .ico


def test_fetch_icons_uses_shipped_files_store_logo_and_shared_icons(tmp_path: Path) -> None:
    ollama = tmp_path / "ollama"
    ollama.mkdir()
    (ollama / "ollama.exe").write_bytes(b"MZ")                  # programme sans icône…
    (ollama / "app.ico").write_bytes(_ico_bytes())               # …mais l'icône livrée à côté
    store = tmp_path / "Claude_1.0_x64__abc"
    (store / "assets").mkdir(parents=True)
    from PIL import Image

    Image.new("RGBA", (300, 300), (217, 119, 87, 255)).save(store / "assets" / "Square150x150Logo.scale-200.png")
    claude = tmp_path / "npm" / "claude.cmd"
    claude.parent.mkdir()
    claude.write_bytes(b"")

    def which(name):
        return {"ollama": str(ollama / "ollama.exe"), "claude": str(claude)}.get(name)

    tools = make_tools(tmp_path, which=which)

    class PS:
        stdout, stderr = str(store) + "\n", ""
    tools.run = lambda cmd, **kw: PS()                            # Get-AppxPackage → dossier du paquet
    dest = tmp_path / "icones"
    result = tools.fetch_icons(dest)
    assert {"ollama", "claude_app", "claude_code", "claude_local"} <= set(result["icons"])
    assert (dest / "claude_code.png").read_bytes() == (dest / "claude_app.png").read_bytes()
    tools.icons_dir = dest
    cat = {t["tool"]: t for t in tools.catalog()}
    assert cat["ollama"]["icon"] and not cat["obs"]["icon"]


def test_llama_server_icon_is_read_from_its_bundled_web_interface(tmp_path: Path) -> None:
    import gzip
    import io

    from PIL import Image

    def ico(color) -> bytes:
        out = io.BytesIO()
        Image.new("RGBA", (48, 48), color).save(out, "ICO", sizes=[(48, 48)])
        return out.getvalue()

    big = io.BytesIO()
    Image.new("RGBA", (256, 256), (255, 200, 0, 255)).save(big, "ICO", sizes=[(256, 256)])
    llama = tmp_path / "llama"
    llama.mkdir()
    (llama / "llama-server.exe").write_bytes(b"MZ")
    (llama / "llama-server-impl.dll").write_bytes(           # autre icône (256 px), variante sombre, puis la claire
        b"MZ" + gzip.compress(big.getvalue()) + gzip.compress(ico((17, 17, 17, 255)))
        + gzip.compress(ico((250, 250, 250, 255))))
    tools = make_tools(tmp_path, which=lambda name: str(llama / "llama-server.exe") if name == "llama-server" else None)
    result = tools.fetch_icons(tmp_path / "icones")
    assert "llamacpp" in result["icons"]
    with Image.open(tmp_path / "icones" / "llamacpp.png") as img:
        assert img.convert("RGBA").getpixel((64, 64))[:3] == (250, 250, 250)


def test_hardware_tools_and_aethertwin_dependencies_are_on_their_cards(tmp_path: Path) -> None:
    """13/12 (demande d'Ov3rLoRd) : les outils ASUS/CPUID sont dans Outils externes et les dépendances d'AetherTwin
    sont marquées sur la carte de leur logiciel, sans être répétées ailleurs."""
    from core import setup_jobs
    from core.hardware import system_info

    assert set(system_info.TOOLS) <= set(O.TOOLS)
    assert all(O.TOOLS[k]["family"] == "Matériel" and O.TOOLS[k]["open"] == f"system:{k}" for k in system_info.TOOLS)
    families = [s["family"] for s in O.TOOLS.values()]
    assert families == sorted(families, key=O.FAMILIES.index)          # une famille d'un seul tenant
    # chaque logiciel externe de core.setup_jobs a sa carte
    assert {d[0] for d in setup_jobs.EXTERNAL} == set(O.DEPENDENCY_OF.values())
    deps = O.dependencies()
    assert deps["python"]["need"] == "requis" and deps["omniroute"]["need"] == "facultatif"
    cat = {t["tool"]: t for t in make_tools(tmp_path).catalog()}
    assert cat["git"]["aethertwin"] == "requis" and cat["obs"]["aethertwin"] == ""
    assert "running" in cat["gpu_tweak"]


def test_hardware_tool_opens_through_system_info(tmp_path: Path, monkeypatch) -> None:
    from core.hardware import system_info

    exe = tmp_path / "cpuz.exe"
    exe.write_bytes(b"")
    monkeypatch.setitem(O.TOOLS, "cpu_z", {**O.TOOLS["cpu_z"], "paths": [str(exe)]})
    started: list = []
    monkeypatch.setattr(system_info, "launch_tool", lambda key: started.append(key) or "ROG CPU-Z")
    assert make_tools(tmp_path).open("cpu_z")["name"] == "ROG CPU-Z" and started == ["cpu_z"]
