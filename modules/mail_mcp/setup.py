"""Ajouter, lister ou retirer un compte de courrier. La connexion OAuth se fait dans le navigateur de l'utilisateur.

    python -m modules.mail_mcp.setup add microsoft moi@example.com <client_id>
    python -m modules.mail_mcp.setup add google moi@example.net <client_id>     (le secret d'application est demandé)
    python -m modules.mail_mcp.setup list
    python -m modules.mail_mcp.setup remove moi@example.net

L'identifiant d'application (client ID) se crée chez Google (Google Cloud, « application de bureau ») ou chez
Microsoft (Entra, « applications publiques », autorisation IMAP.AccessAsUser.All). Il n'est jamais livré dans le
dépôt. Le mot de passe de la boîte n'est jamais demandé ; le jeton de renouvellement va dans le coffre de Windows.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import webbrowser
from pathlib import Path

if __package__ in (None, ""):
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from modules.mail_mcp import oauth  # noqa: E402
from modules.mail_mcp.agent import DATA  # noqa: E402
from modules.mail_mcp.vault import WindowsVault  # noqa: E402


def _load(data: Path) -> list[dict[str, str]]:
    try:
        return json.loads((data / "accounts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(data: Path, accounts: list[dict[str, str]]) -> None:
    data.mkdir(parents=True, exist_ok=True)
    (data / "accounts.json").write_text(json.dumps(accounts, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def add(provider: str, address: str, client_id: str, data: Path = DATA, vault=None, login=None) -> None:
    vault = vault or WindowsVault()
    oauth.provider(provider)
    secret = ""
    if login is None:
        if provider == "microsoft":
            reply = oauth.device_login(client_id, print)
        else:
            secret = getpass.getpass("Secret de l'application Google (non affiché) : ")
            reply = oauth.browser_login(client_id, secret, webbrowser.open)
    else:
        reply = login()
    if not reply.get("refresh_token"):
        raise oauth.OAuthError("le fournisseur n'a pas donné de jeton de renouvellement")
    vault.save(address, json.dumps({"refresh_token": reply["refresh_token"], "client_secret": secret}))
    accounts = [a for a in _load(data) if a.get("address", "").lower() != address.lower()]
    accounts.append({"address": address, "provider": provider, "client_id": client_id})
    _save(data, accounts)


def remove(address: str, data: Path = DATA, vault=None) -> bool:
    vault = vault or WindowsVault()
    accounts = _load(data)
    kept = [a for a in accounts if a.get("address", "").lower() != address.lower()]
    _save(data, kept)
    vault.delete(address)
    return len(kept) != len(accounts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Comptes de courrier du serveur MCP (lecture seule).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("provider", choices=sorted(oauth.PROVIDERS))
    a.add_argument("address")
    a.add_argument("client_id")
    sub.add_parser("list")
    r = sub.add_parser("remove")
    r.add_argument("address")
    args = parser.parse_args(argv)
    if args.cmd == "add":
        add(args.provider, args.address, args.client_id)
        print(f"Compte ajouté : {args.address}")
    elif args.cmd == "list":
        for acc in _load(DATA):
            print(f"{acc['address']} ({acc['provider']})")
    else:
        print("Retiré." if remove(args.address) else "Compte inconnu.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
