"""Entry-point behaviour: argument parsing, command forwarding, signal wiring."""
import pytest

import main as entry
from core.stealth import APP_NAMES, DISGUISE_TITLES


def test_parse_args_commands():
    assert entry.parse_args(["--start"]).command == "start"
    assert entry.parse_args([]).command is None
    assert entry.parse_args(["--hidden"]).hidden is True
    with pytest.raises(SystemExit):
        entry.parse_args(["--start", "--stop"])


def test_app_names_reuse_disguise_titles():
    assert APP_NAMES[:4] == DISGUISE_TITLES[:4]


def test_forwarding_to_running_instance_needs_no_qapp(monkeypatch, capsys):
    monkeypatch.setattr(entry.SingleInstance, "send", lambda self, cmd, **k: True)
    assert entry.main(["--toggle"]) == 0
    assert "already running" in capsys.readouterr().out


def test_stop_without_running_instance(monkeypatch, capsys):
    monkeypatch.setattr(entry.SingleInstance, "send", lambda self, cmd, **k: False)
    assert entry.main(["--stop"]) == 0
    assert "not running" in capsys.readouterr().out


def test_signal_handlers_return_a_live_timer(qapp):
    class FakeWindow:
        def quit_app(self):
            pass

    timer = entry._install_signal_handlers(FakeWindow())
    assert timer.isActive()
    timer.stop()
