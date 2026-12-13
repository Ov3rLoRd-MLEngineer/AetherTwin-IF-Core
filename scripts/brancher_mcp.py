"""Branche nos serveurs MCP chez Hermes et dans Claude Code (portée utilisateur), et corrige les chemins périmés.

    .venv\\Scripts\\python.exe scripts\\brancher_mcp.py            montre ce qui serait fait
    .venv\\Scripts\\python.exe scripts\\brancher_mcp.py --faire    le fait (config.yaml de Hermes sauvegardé avant)

Serveurs : ceux de modules/dev_launcher/launch.py (OWN_SERVERS) et `dev_launcher.mcp_extra` de config/local.yaml
(Claude Code seulement : Hermes a déjà les siens). Les logiciels ArtCraft déjà déclarés dans Claude Code dont le
programme a changé de place (mise à jour) sont corrigés. Claude Code local du Hub n'a rien à brancher : il reçoit la
même liste à chaque lancement. Les serveurs sont en stdio : chaque client les lance lui-même, rien à démarrer.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules.dev_launcher import claude_link, hermes_link, launch  # noqa: E402


def extra() -> dict:
    import yaml

    try:
        cfg = yaml.safe_load((ROOT / "config" / "local.yaml").read_text(encoding="utf-8")) or {}
    except OSError:
        return {}
    return (cfg.get("dev_launcher") or {}).get("mcp_extra") or {}


def artcraft_fixes() -> dict:
    """Logiciels ArtCraft déclarés chez Claude Code dont le programme n'existe plus : nouveau chemin."""
    from modules.artcraft.suite import CATALOG, Suite

    suite, out = Suite(ROOT / "data" / "artcraft"), {}
    for name, spec in claude_link.servers().items():
        if name in CATALOG and not Path(str(spec.get("command", ""))).is_file():
            try:
                info = suite.mcp(name)
            except ValueError as exc:
                print(f"  {name} : {exc}")
                continue
            out[name] = {"command": info["command"], "args": info["args"]}
    return out


def main(argv: list[str]) -> int:
    do = "--faire" in argv
    own = launch.own_servers()
    from modules.genesis_lab.sources import hermes_exe

    exe = hermes_exe()
    config = hermes_link.hermes_home() / "config.yaml"
    text = config.read_text(encoding="utf-8", errors="replace") if config.is_file() else ""
    print("Hermes :" if exe else "Hermes : pas installé")
    for name, spec in own.items() if exe else ():
        if hermes_link.registered(text, name):
            print(f"  {name} : déjà branché")
        elif do:
            hermes_link.register_server(exe, name, spec["args"])
            print(f"  {name} : branché")
        else:
            print(f"  {name} : à brancher")
    print("Claude Code (portée utilisateur) :")
    current = claude_link.servers()
    wanted = {**own, **extra(), **artcraft_fixes()}
    for name, spec in wanted.items():
        args = [str(a) for a in spec.get("args") or []]
        if name in current and claude_link.same(current[name], str(spec["command"]), args):
            print(f"  {name} : déjà branché")
        elif do:
            print(f"  {name} : {claude_link.set_server(name, str(spec['command']), args)}")
        else:
            print(f"  {name} : {'à corriger' if name in current else 'à brancher'}")
    if not do:
        print("Rien n'a été changé : relancer avec --faire.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
