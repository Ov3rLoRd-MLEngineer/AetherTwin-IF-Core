"""Bus d'événements (dont un vrai second processus)."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core.bus import BusClient, EventBus
from core.module_api import Event

REPO_ROOT = Path(__file__).resolve().parents[2]

ECHO_CLIENT = """
import sys
from core.bus import BusClient
from core.module_api import Event
client = BusClient.from_env("enfant")
client.subscribe("demo.ping")
client.publish(Event("demo.ready", source="enfant"))
event = client.recv(timeout=20)
client.publish(Event("demo.pong", {"echo": event.payload["text"].upper()}, source="enfant"))
import time; time.sleep(0.3)
"""


@pytest.fixture
def bus():
    hub = EventBus()
    hub.start()
    yield hub
    hub.stop()


def wait_for(predicate, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_bus_only_listens_on_loopback() -> None:
    with pytest.raises(ValueError, match="boucle locale"):
        EventBus(host="0.0.0.0")  # noqa: S104 — c'est justement ce qui doit être refusé


def test_local_subscribers_and_history(bus: EventBus) -> None:
    seen: list[str] = []
    bus.subscribe("gpu", lambda e: seen.append(e.topic))
    bus.subscribe("*", lambda e: 1 / 0)  # un abonné défaillant ne bloque pas les autres
    bus.publish(Event("gpu.alert.temperature"))
    bus.publish(Event("process.started"))
    assert seen == ["gpu.alert.temperature"]
    assert [e.topic for e in bus.history] == ["gpu.alert.temperature", "process.started"]


def test_client_receives_only_subscribed_topics(bus: EventBus) -> None:
    client = BusClient(bus.address, bus.authkey, "test")
    client.subscribe("module.demo.cmd", "hub")
    bus.publish(Event("module.autre.cmd.stop"))
    bus.publish(Event("module.demo.cmd.stop", {"why": "test"}))
    event = client.recv(timeout=5)
    assert event is not None and event.topic == "module.demo.cmd.stop" and event.payload == {"why": "test"}
    assert client.recv(timeout=0.2) is None
    assert wait_for(lambda: bus.clients() == ["test"])
    client.close()
    assert wait_for(lambda: bus.clients() == [])


def test_wrong_key_is_rejected(bus: EventBus) -> None:
    with pytest.raises(Exception):  # noqa: B017, PT011 — AuthenticationError ou connexion coupée selon la plateforme
        BusClient(bus.address, b"mauvaise-cle", "intrus")
    assert bus.clients() == []
    good = BusClient(bus.address, bus.authkey, "ok")  # le bus continue de servir après un refus
    good.subscribe("x")
    good.close()


def test_event_crosses_process_boundary(bus: EventBus, tmp_path: Path) -> None:
    received: list[Event] = []
    bus.subscribe("demo", received.append)
    script = tmp_path / "echo_client.py"
    script.write_text(ECHO_CLIENT, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(REPO_ROOT), **bus.child_env())
    proc = subprocess.Popen([sys.executable, str(script)], env=env, cwd=str(REPO_ROOT))
    try:
        assert wait_for(lambda: any(e.topic == "demo.ready" for e in received)), "le processus enfant n'a pas rejoint"
        bus.publish(Event("demo.ping", {"text": "bonjour"}))
        assert wait_for(lambda: any(e.topic == "demo.pong" for e in received))
        pong = next(e for e in received if e.topic == "demo.pong")
        assert pong.payload == {"echo": "BONJOUR"} and pong.source == "enfant"
        assert proc.wait(timeout=20) == 0
    finally:
        if proc.poll() is None:
            proc.kill()


def test_client_notices_when_the_hub_stops() -> None:
    hub = EventBus()
    hub.start()
    client = BusClient(hub.address, hub.authkey, "c")
    client.subscribe("x")
    hub.stop()
    assert wait_for(lambda: client.closed)
