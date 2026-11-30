"""SingleInstance: local-socket command channel between WASP processes."""

import threading
import time
import uuid

import pytest
from PyQt6.QtCore import QCoreApplication

from core.single_instance import COMMANDS, SingleInstance, _server_name


def _unique_name():
    return f"wasp-test-{uuid.uuid4().hex}"


def _send_and_pump(client, command, timeout=5.0):
    """Send from a worker thread while the main thread runs the Qt event
    loop, so the in-process server can accept, read and acknowledge."""
    result = {}
    t = threading.Thread(target=lambda: result.setdefault("ok", client.send(command)))
    t.start()
    deadline = time.monotonic() + timeout
    while t.is_alive() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.005)
    t.join(1)
    # Let the server finish handling anything still queued
    for _ in range(20):
        QCoreApplication.processEvents()
        time.sleep(0.002)
    return result.get("ok")


@pytest.fixture
def server():
    name = _unique_name()
    srv = SingleInstance(name=name)
    assert srv.listen() is True
    received = []
    srv.command_received.connect(received.append)
    yield srv, received
    srv.close()


def test_default_server_name_is_stable():
    assert _server_name() == _server_name()
    assert _server_name().startswith("wasp-instance-")
    assert SingleInstance().name == _server_name()


@pytest.mark.parametrize("command", COMMANDS)
def test_each_command_is_delivered(server, command):
    srv, received = server
    client = SingleInstance(name=srv.name)
    assert _send_and_pump(client, command) is True
    assert received == [command]


def test_all_commands_in_sequence(server):
    srv, received = server
    client = SingleInstance(name=srv.name)
    for command in COMMANDS:
        assert _send_and_pump(client, command) is True
    assert received == list(COMMANDS)


def test_unknown_command_is_ignored(server):
    srv, received = server
    client = SingleInstance(name=srv.name)
    # The server still acknowledges, so send() reports success...
    assert _send_and_pump(client, "format-c-drive") is True
    assert _send_and_pump(client, "") is True
    # ...but nothing is emitted
    assert received == []
    # and the server keeps working afterwards
    assert _send_and_pump(client, "show") is True
    assert received == ["show"]


def test_send_to_absent_server_returns_false():
    client = SingleInstance(name=_unique_name())
    assert client.send("show", timeout_ms=200) is False


def test_close_stops_listening(server):
    srv, received = server
    srv.close()
    srv.close()     # idempotent
    client = SingleInstance(name=srv.name)
    assert client.send("show", timeout_ms=200) is False
    assert received == []


def test_second_listener_takes_over_name():
    """listen() removes a stale server first, so a fresh listen succeeds."""
    name = _unique_name()
    first = SingleInstance(name=name)
    assert first.listen() is True
    first.close()
    second = SingleInstance(name=name)
    try:
        assert second.listen() is True
        got = []
        second.command_received.connect(got.append)
        assert _send_and_pump(SingleInstance(name=name), "quit") is True
        assert got == ["quit"]
    finally:
        second.close()


def test_listen_refuses_when_primary_alive(server):
    srv, _received = server
    second = SingleInstance(name=srv.name)
    assert second.listen() is False
    second.close()
