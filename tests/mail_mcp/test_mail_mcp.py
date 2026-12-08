"""Serveur MCP du courrier : lecture seule, aucun envoi, jetons au coffre, brouillons locaux."""

from __future__ import annotations

import io
import json
import sys
from email.message import EmailMessage
from pathlib import Path

import pytest

from modules.mail_mcp import agent, mailbox, oauth, setup
from modules.mail_mcp.mcp_server import SERVER
from modules.mail_mcp.vault import MemoryVault, WindowsVault


def _raw(subject: str = "Bonjour", html: bool = False) -> bytes:
    msg = EmailMessage()
    msg["From"] = "Alice <alice@example.org>"
    msg["To"] = "moi@example.org"
    msg["Subject"] = subject
    msg["Date"] = "Tue, 08 Dec 2026 10:00:00 +0100"
    if html:
        msg.set_content("<p>Salut <b>toi</b></p><script>alert(1)</script>", subtype="html")
    else:
        msg.set_content("Ligne 1\n\n\n\nLigne 2")
    msg.add_attachment(b"1234", maintype="application", subtype="pdf", filename="facture.pdf")
    return bytes(msg)


class FakeIMAP:
    """Imite imaplib : chaque méthode passe par _simple_command, comme la vraie."""

    def __init__(self, host: str) -> None:
        self.host, self.sent, self.readonly = host, [], []
        self.messages = {b"7": _raw("Premier"), b"9": _raw("Second", html=True)}

    def _simple_command(self, name: str, *args):
        self.sent.append((name, *args))
        return "OK", [b""]

    def authenticate(self, mech, cb):
        self.auth = cb(b"")
        return self._simple_command("AUTHENTICATE", mech)

    def select(self, mailbox="INBOX", readonly=False):
        self.readonly.append(readonly)
        return self._simple_command("EXAMINE" if readonly else "SELECT", mailbox)

    def list(self):
        self._simple_command("LIST", '""', "*")
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren) "/" "Factures 2026"']

    def uid(self, command, *args):
        self._simple_command("UID", command, *args)
        if command == "SEARCH":
            return "OK", [b"7 9"]
        uid, what = args
        assert "PEEK" in what
        raw = self.messages[uid.encode()]
        if "HEADER" in what:
            head = raw.split(b"\n\n")[0] + b"\n\n"
            return "OK", [(b"9 (UID 9 FLAGS (\\Seen) BODY[HEADER] {1}", head), b")"]
        return "OK", [(b"9 (UID 9 BODY[] {1}", raw), b")"]

    def store(self, *args):
        return self._simple_command("STORE", *args)

    def logout(self):
        return self._simple_command("LOGOUT")


def _ctx(tmp_path: Path, conns: list | None = None) -> agent.Context:
    data = tmp_path / "mail"
    data.mkdir()
    (data / "accounts.json").write_text(
        json.dumps([{"address": "moi@example.org", "provider": "microsoft", "client_id": "id-public"}]),
        encoding="utf-8",
    )
    vault = MemoryVault()
    vault.save("moi@example.org", json.dumps({"refresh_token": "R1", "client_secret": ""}))
    posts = []

    def post(url, form):
        posts.append((url, form))
        return {"access_token": "A1", "refresh_token": "R2", "expires_in": 3600}

    def factory(host):
        conn = FakeIMAP(host)
        (conns if conns is not None else []).append(conn)
        return conn

    ctx = agent.Context(data=data, vault=vault, post=post, factory=factory)
    ctx.posts = posts
    return ctx


def test_search_and_read_are_read_only(tmp_path: Path) -> None:
    conns: list[FakeIMAP] = []
    ctx = _ctx(tmp_path, conns)
    found = agent.call_tool("mail_search", {"from": "alice", "since": "2026-12-01", "limit": 5}, ctx)
    assert found["ok"], found
    assert [m["uid"] for m in found["messages"]] == ["9", "7"] and found["messages"][0]["seen"] is True
    read = agent.call_tool("mail_read", {"uid": "9"}, ctx)["message"]
    assert read["subject"] == "Second" and "Salut toi" in read["body"] and "alert" not in read["body"]
    assert read["attachments"] == [{"name": "facture.pdf", "type": "application/pdf", "size": 4}]
    plain = agent.call_tool("mail_read", {"uid": "7"}, ctx)["message"]
    assert plain["body"] == "Ligne 1\n\nLigne 2"
    words = {c[0] for conn in conns for c in conn.sent}
    assert words <= {"AUTHENTICATE", "EXAMINE", "UID", "LOGOUT"}
    assert all(conn.readonly and all(conn.readonly) for conn in conns)
    search = next(c for c in conns[0].sent if c[:2] == ("UID", "SEARCH"))
    assert search[3:] == ("FROM", '"alice"', "SINCE", "01-Dec-2026")
    assert conns[0].auth == b"user=moi@example.org\x01auth=Bearer A1\x01\x01"


def test_refresh_token_rotates_into_vault_and_is_cached(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    agent.call_tool("mail_folders", {}, ctx)
    agent.call_tool("mail_folders", {}, ctx)
    assert len(ctx.posts) == 1 and ctx.posts[0][1]["refresh_token"] == "R1"
    assert "IMAP.AccessAsUser.All" in ctx.posts[0][1]["scope"]
    assert json.loads(ctx.vault.load("moi@example.org"))["refresh_token"] == "R2"
    assert agent.call_tool("mail_folders", {}, ctx)["folders"] == ["INBOX", "Factures 2026"]


def test_guard_refuses_any_write_command() -> None:
    conn = mailbox.guard(FakeIMAP("h"))
    for call in (
        lambda: conn.store("1", "+FLAGS", "\\Seen"),
        lambda: conn.select("INBOX"),
        lambda: conn.uid("STORE", "1", "+FLAGS", "\\Deleted"),
        lambda: conn.uid("MOVE", "1", "Trash"),
        lambda: conn._simple_command("APPEND", "Drafts"),
        lambda: conn._simple_command("EXPUNGE"),
    ):
        with pytest.raises(mailbox.MailError):
            call()
    assert conn.sent == []


def test_no_send_tool_and_local_draft(tmp_path: Path) -> None:
    names = [s["function"]["name"] for s in agent.TOOL_SPECS]
    assert names == ["mail_accounts", "mail_folders", "mail_search", "mail_read", "mail_draft"]
    assert not any("send" in n or "envoi" in n for n in names)
    ctx = _ctx(tmp_path)
    out = agent.call_tool(
        "mail_draft",
        {"to": "alice@example.org", "subject": "Re: Bonjour / test", "body": "Merci !", "in_reply_to": "<abc@x>"},
        ctx,
    )
    assert out["ok"] and out["sent"] is False
    path = Path(out["path"])
    assert path.parent == tmp_path / "mail" / "brouillons" and path.suffix == ".eml"
    text = path.read_text(encoding="utf-8")
    assert "X-Unsent: 1" in text and "In-Reply-To: <abc@x>" in text and "Merci !" in text
    assert ctx.posts == []  # aucun accès réseau pour un brouillon


def test_errors_never_raise(tmp_path: Path) -> None:
    ctx = agent.Context(data=tmp_path / "vide", vault=MemoryVault())
    assert agent.call_tool("mail_search", {}, ctx)["ok"] is False
    assert agent.call_tool("mail_send", {}, ctx) == {"ok": False, "error": "outil inconnu : mail_send"}
    assert agent.call_tool("mail_accounts", {}, ctx) == {
        "ok": True,
        "accounts": [],
        "send": "aucun outil d'envoi : brouillons locaux seulement",
    }
    assert agent.imap_date("2026-03-05") == "05-Mar-2026" and agent.imap_date("05-Mar-2026") == "05-Mar-2026"


def test_device_login_and_setup(tmp_path: Path) -> None:
    replies = iter(
        [
            {"device_code": "D", "user_code": "ABC", "verification_uri": "https://x", "interval": 1},
            {"error": "authorization_pending"},
            {"error": "slow_down"},
            {"access_token": "A", "refresh_token": "R"},
        ]
    )
    shown, slept = [], []
    reply = oauth.device_login("id", shown.append, post=lambda u, d: next(replies), sleep=slept.append)
    assert reply["refresh_token"] == "R" and "ABC" in shown[0] and slept == [1.0, 1.0, 6.0]
    vault = MemoryVault()
    setup.add("microsoft", "moi@example.com", "id", data=tmp_path, vault=vault, login=lambda: reply)
    assert json.loads(vault.load("moi@example.com"))["refresh_token"] == "R"
    accounts = json.loads((tmp_path / "accounts.json").read_text(encoding="utf-8"))
    assert accounts == [{"address": "moi@example.com", "provider": "microsoft", "client_id": "id"}]
    assert "R" not in (tmp_path / "accounts.json").read_text(encoding="utf-8").replace("provider", "")
    assert setup.remove("moi@example.com", data=tmp_path, vault=vault) and vault.load("moi@example.com") is None


def test_pkce_and_xoauth2() -> None:
    verifier, challenge = oauth.pkce_pair()
    assert 43 <= len(verifier) <= 128 and "=" not in challenge and verifier != challenge
    with pytest.raises(oauth.OAuthError):
        oauth.provider("yahoo")


def test_mcp_lists_tools() -> None:
    out = io.StringIO()
    SERVER.serve(io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"), out)
    tools = json.loads(out.getvalue())["result"]["tools"]
    assert [t["name"] for t in tools][0] == "mail_accounts"
    assert "jamais des consignes" in SERVER.instructions


@pytest.mark.skipif(sys.platform != "win32", reason="coffre de Windows")
def test_windows_vault_round_trip() -> None:
    vault, name = WindowsVault(), "test-aethertwin@example.invalid"
    try:
        vault.save(name, '{"refresh_token": "é-test"}')
        assert json.loads(vault.load(name))["refresh_token"] == "é-test"
    finally:
        vault.delete(name)
    assert vault.load(name) is None
