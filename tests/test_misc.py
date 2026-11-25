import os

import pytest
from PyQt6.QtCore import QCoreApplication, QSettings

from core.settings import DEFAULTS, Settings
from gui.about_tab import version_tuple


@pytest.fixture(scope="module")
def app():
    return QCoreApplication.instance() or QCoreApplication([])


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
