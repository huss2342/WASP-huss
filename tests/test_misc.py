import os

import pytest
from PyQt6.QtCore import QSettings

from core.settings import DEFAULTS, Settings
from gui.about_tab import version_tuple


@pytest.fixture(scope="module")
def app(qapp):
    return qapp


def test_version_compare():
    assert version_tuple("v1.0.10") > version_tuple("1.0.9")
    assert not version_tuple("1.0.1") > version_tuple("v1.0.1")
    assert version_tuple("v2.0.0-huss") == (2, 0, 0)


def test_settings_roundtrip(app, tmp_path):
    path = os.path.join(tmp_path, "wasp.ini")
    s = Settings(QSettings(path, QSettings.Format.IniFormat))
    assert s["click_enabled"] is True
    changes = []
    s.changed.connect(lambda k, v: changes.append((k, v)))
    s.set("click_enabled", False)
    s.set("click_enabled", False)  # no duplicate signal
    s.set("move_speed", 2.5)
    s.save()
    assert changes == [("click_enabled", False), ("move_speed", 2.5)]

    again = Settings(QSettings(path, QSettings.Format.IniFormat))
    assert again["click_enabled"] is False
    assert again["move_speed"] == 2.5
    assert again["hotkey_toggle"] == DEFAULTS["hotkey_toggle"]

    again.reset()
    assert again.snapshot() == DEFAULTS


def test_update_checker_sends_user_agent(monkeypatch):
    import io
    import json
    import urllib.request

    from core import VERSION
    from gui.about_tab import UpdateChecker

    seen = {}

    class FakeResponse(io.BytesIO):
        status = 200

    def fake_urlopen(request, timeout=None):
        seen["ua"] = request.get_header("User-agent")
        seen["url"] = request.full_url
        return FakeResponse(json.dumps({"tag_name": "v0.0.1"}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    checker = UpdateChecker()
    results = []
    checker.finished.connect(results.append)
    checker.run()  # synchronous, no thread
    assert seen["ua"] == "WASP/" + VERSION
    assert seen["url"].endswith("/releases/latest")
    assert results == [{"success": True, "data": {"tag_name": "v0.0.1"}}]


def test_about_tab_loads_license(app):
    from core.resources import resource_path
    from gui.about_tab import AboutTab

    tab = AboutTab()
    text = tab.license_text.toPlainText()
    if resource_path("LICENSE"):
        assert text and "not found" not in text and not text.startswith("Error")
    else:
        assert text == "License file not found."
