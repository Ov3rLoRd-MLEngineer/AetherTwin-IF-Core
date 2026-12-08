"""Lecture seule d'une boîte IMAP : dossiers ouverts par EXAMINE, messages lus par BODY.PEEK (aucun « lu » posé).

Seules les commandes de lecture sont envoyées : LIST, EXAMINE, UID SEARCH, UID FETCH. Jamais STORE, COPY, MOVE,
EXPUNGE, APPEND ni DELETE : `ReadOnlyIMAP` refuse toute autre commande avant qu'elle parte.
"""

from __future__ import annotations

import email
import email.header
import email.policy
import html
import imaplib
import re
from collections.abc import Callable
from typing import Any

ALLOWED = {"LIST", "EXAMINE", "SEARCH", "FETCH", "UID", "LOGOUT", "AUTHENTICATE", "CAPABILITY", "NOOP"}
MAX_BODY = 20000
_TAGS = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.S | re.I)


class MailError(RuntimeError):
    pass


def guard(conn: Any) -> Any:
    """Enveloppe `conn._simple_command` : toute commande hors lecture lève MailError avant l'envoi."""
    original = conn._simple_command

    def checked(name: str, *args: Any) -> Any:
        word = name.upper()
        if word not in ALLOWED:
            raise MailError(f"commande refusée (lecture seule) : {word}")
        if word == "UID" and args and str(args[0]).upper() not in ("SEARCH", "FETCH"):
            raise MailError(f"commande refusée (lecture seule) : UID {str(args[0]).upper()}")
        return original(name, *args)

    conn._simple_command = checked
    return conn


def connect(
    host: str, address: str, auth: bytes, factory: Callable[[str], Any] = lambda h: imaplib.IMAP4_SSL(h, timeout=30)
) -> Any:
    conn = guard(factory(host))
    typ, _ = conn.authenticate("XOAUTH2", lambda _challenge: auth)
    if typ != "OK":
        raise MailError("connexion refusée par le serveur")
    return conn


def _decode(value: Any) -> str:
    if not value:
        return ""
    try:
        return str(email.header.make_header(email.header.decode_header(str(value))))
    except (ValueError, LookupError):
        return str(value)


def folders(conn: Any) -> list[str]:
    typ, data = conn.list()
    if typ != "OK":
        raise MailError("liste des dossiers refusée")
    out = []
    for raw in data or []:
        line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        m = re.search(r'\) "[^"]*" (.+)$', line) or re.search(r"\) NIL (.+)$", line)
        if m:
            out.append(m.group(1).strip().strip('"'))
    return out


def _examine(conn: Any, folder: str) -> None:
    typ, _ = conn.select(_quote(folder), readonly=True)  # readonly=True → EXAMINE
    if typ != "OK":
        raise MailError(f"dossier introuvable : {folder}")


def _quote(folder: str) -> str:
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def search(
    conn: Any,
    folder: str = "INBOX",
    text: str = "",
    sender: str = "",
    subject: str = "",
    since: str = "",
    unseen: bool = False,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Derniers messages correspondant aux critères (les plus récents d'abord), en-têtes seulement."""
    _examine(conn, folder)
    criteria: list[str] = []
    for key, value in (("TEXT", text), ("FROM", sender), ("SUBJECT", subject)):
        if value:
            criteria += [key, _quote(value)]
    if since:
        criteria += ["SINCE", since]
    if unseen:
        criteria.append("UNSEEN")
    typ, data = conn.uid("SEARCH", None, *(criteria or ["ALL"]))
    if typ != "OK":
        raise MailError("recherche refusée")
    uids = (data[0] or b"").split()[-max(1, min(int(limit), 100)) :][::-1]
    return [h for h in (headers(conn, u.decode()) for u in uids) if h]


def headers(conn: Any, uid: str) -> dict[str, Any] | None:
    typ, data = conn.uid("FETCH", uid, "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)])")
    if typ != "OK" or not data or not isinstance(data[0], tuple):
        return None
    msg = email.message_from_bytes(data[0][1])
    flags = data[0][0].decode("utf-8", "replace") if isinstance(data[0][0], bytes) else str(data[0][0])
    return {
        "uid": uid,
        "from": _decode(msg["From"]),
        "to": _decode(msg["To"]),
        "subject": _decode(msg["Subject"]),
        "date": _decode(msg["Date"]),
        "seen": "\\Seen" in flags,
    }


def _text_of(msg: email.message.EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        content = part.get_content()
    except (LookupError, ValueError):
        content = part.get_payload(decode=True).decode("utf-8", "replace") if part.get_payload(decode=True) else ""
    if part.get_content_type() == "text/html":
        content = html.unescape(_TAGS.sub(" ", content))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n\n", content)).strip()


def read(conn: Any, folder: str, uid: str) -> dict[str, Any]:
    """Un message complet en texte (pièces jointes : nom et taille seulement, jamais ouvertes)."""
    _examine(conn, folder)
    typ, data = conn.uid("FETCH", str(uid), "(BODY.PEEK[])")
    if typ != "OK" or not data or not isinstance(data[0], tuple):
        raise MailError(f"message introuvable : {uid}")
    msg = email.message_from_bytes(data[0][1], policy=email.policy.default)
    body = _text_of(msg)
    attachments = [
        {
            "name": _decode(p.get_filename()),
            "type": p.get_content_type(),
            "size": len(p.get_payload(decode=True) or b""),
        }
        for p in msg.iter_attachments()
    ]
    return {
        "uid": str(uid),
        "folder": folder,
        "from": _decode(msg["From"]),
        "to": _decode(msg["To"]),
        "cc": _decode(msg["Cc"]),
        "subject": _decode(msg["Subject"]),
        "date": _decode(msg["Date"]),
        "body": body[:MAX_BODY],
        "truncated": len(body) > MAX_BODY,
        "attachments": attachments,
    }
