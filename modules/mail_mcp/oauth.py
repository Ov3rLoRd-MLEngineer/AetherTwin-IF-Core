"""Connexion OAuth aux boîtes Gmail et Outlook, sans jamais voir le mot de passe de la boîte.

Le joueur crée lui-même son identifiant d'application (« client ID ») chez Google ou Microsoft : rien de tel n'est
livré dans le dépôt. La connexion se fait dans son navigateur, sur la page du fournisseur :
  * Microsoft : code d'appareil (une adresse et un code à taper, montrés dans la console) ;
  * Google : page de consentement, puis retour sur http://127.0.0.1:<port> (PKCE), une seule requête acceptée.
Seul le jeton de renouvellement est gardé, dans le coffre de Windows (`vault.py`).
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

PROVIDERS: dict[str, dict[str, str]] = {
    "google": {
        "label": "Gmail",
        "auth": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "scope": "https://mail.google.com/",
        "imap": "imap.gmail.com",
    },
    "microsoft": {
        "label": "Outlook",
        "device": "https://login.microsoftonline.com/common/oauth2/v2.0/devicecode",
        "token": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "scope": "https://outlook.office.com/IMAP.AccessAsUser.All offline_access",
        "imap": "outlook.office365.com",
    },
}

Post = Callable[[str, dict[str, str]], dict[str, Any]]


class OAuthError(RuntimeError):
    pass


def post_form(url: str, data: dict[str, str]) -> dict[str, Any]:
    """POST application/x-www-form-urlencoded, réponse JSON (les erreurs OAuth reviennent aussi en JSON)."""
    if not url.startswith("https://"):
        raise OAuthError(f"adresse refusée (https seulement) : {url}")
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json"})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except ValueError:
            raise OAuthError(f"HTTP {e.code}") from None


def provider(name: str) -> dict[str, str]:
    if name not in PROVIDERS:
        raise OAuthError(f"fournisseur inconnu : {name} (google ou microsoft)")
    return PROVIDERS[name]


def refresh(
    name: str, client_id: str, refresh_token: str, client_secret: str = "", post: Post = post_form
) -> dict[str, Any]:
    """Nouveau jeton d'accès (durée courte) à partir du jeton de renouvellement."""
    p = provider(name)
    data = {"grant_type": "refresh_token", "client_id": client_id, "refresh_token": refresh_token}
    if client_secret:
        data["client_secret"] = client_secret
    if name == "microsoft":
        data["scope"] = p["scope"]
    reply = post(p["token"], data)
    if "access_token" not in reply:
        raise OAuthError(reply.get("error_description") or reply.get("error") or "jeton refusé")
    return reply


def device_login(
    client_id: str, show: Callable[[str], None], post: Post = post_form, sleep: Callable[[float], None] = time.sleep
) -> dict[str, Any]:
    """Microsoft : code d'appareil. `show` affiche l'adresse et le code ; renvoie la réponse du jeton."""
    p = provider("microsoft")
    start = post(p["device"], {"client_id": client_id, "scope": p["scope"]})
    if "device_code" not in start:
        raise OAuthError(start.get("error_description") or "code d'appareil refusé")
    show(start.get("message") or f"Ouvre {start.get('verification_uri')} et tape le code {start.get('user_code')}")
    interval = float(start.get("interval", 5))
    deadline = time.time() + float(start.get("expires_in", 900))
    while time.time() < deadline:
        sleep(interval)
        reply = post(
            p["token"],
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": client_id,
                "device_code": start["device_code"],
            },
        )
        if "access_token" in reply:
            return reply
        err = reply.get("error")
        if err == "slow_down":
            interval += 5
        elif err != "authorization_pending":
            raise OAuthError(reply.get("error_description") or err or "connexion refusée")
    raise OAuthError("délai dépassé : recommence")


def pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def browser_login(
    client_id: str, client_secret: str, open_browser: Callable[[str], Any], post: Post = post_form, timeout: float = 300
) -> dict[str, Any]:
    """Google : consentement dans le navigateur, retour sur 127.0.0.1 (une requête, puis le serveur s'arrête)."""
    p = provider("google")
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(16)
    got: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            got.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<p>Connexion reçue : tu peux fermer cette page.</p>".encode())

        def log_message(self, *args: Any) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = timeout
    redirect = f"http://127.0.0.1:{server.server_port}/"
    open_browser(
        p["auth"]
        + "?"
        + urllib.parse.urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect,
                "response_type": "code",
                "scope": p["scope"],
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": state,
                "access_type": "offline",
                "prompt": "consent",
            }
        )
    )
    try:
        server.handle_request()
    finally:
        server.server_close()
    if got.get("state") != state or "code" not in got:
        raise OAuthError(got.get("error") or "réponse de Google absente ou invalide")
    reply = post(
        p["token"],
        {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "client_secret": client_secret,
            "code": got["code"],
            "code_verifier": verifier,
            "redirect_uri": redirect,
        },
    )
    if "refresh_token" not in reply:
        raise OAuthError(reply.get("error_description") or reply.get("error") or "jeton refusé")
    return reply


def xoauth2(address: str, access_token: str) -> bytes:
    """Chaîne d'authentification IMAP XOAUTH2."""
    return f"user={address}\x01auth=Bearer {access_token}\x01\x01".encode()
