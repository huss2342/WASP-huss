"""Lifetime activity counters survive a restart (stats/ keys in QSettings)."""
import os

import pytest
from PyQt6.QtCore import QSettings

import core.engine as engine_mod
import gui.main_window as main_window_mod
from core.hotkeys import HotkeyManager
from core.settings import Settings
from gui.main_window import MainWindow


@pytest.fixture
def make_win(tmp_path, monkeypatch, qapp, isolated_stats_store):
    # No real global keyboard hook in tests
    monkeypatch.setattr(HotkeyManager, "start", lambda self: True)
    monkeypatch.setattr(HotkeyManager, "is_running", lambda self: True)
    # Engine must never touch the real mouse
    monkeypatch.setattr(engine_mod, "_load_pyautogui", lambda: (_ for _ in ()).throw(RuntimeError("no display")))
    settings_path = os.path.join(tmp_path, "t.ini")
    windows = []

    def factory():
        settings = Settings(QSettings(settings_path, QSettings.Format.IniFormat))
        w = MainWindow(settings)
        windows.append(w)
        return w

    yield factory
    for w in windows:
        w.shutdown()
        w.deleteLater()


def stored(path):
    store = QSettings(path, QSettings.Format.IniFormat)
    return {k: int(store.value(f"stats/{k}", 0)) for k in main_window_mod.STATS_KEYS}


def seed(path, **values):
    store = QSettings(path, QSettings.Format.IniFormat)
    for key, value in values.items():
        store.setValue(f"stats/{key}", value)
    store.sync()


def test_fresh_install_shows_zero(make_win):
    w = make_win()
    assert w.click_counter.text() == "Clicks: 0"
    assert w.key_counter.text() == "Keys: 0"
    assert w.switch_counter.text() == "Switches: 0"
    assert w.runtime_label.text() == "Active: 00:00:00"


def test_labels_show_persisted_values(make_win, isolated_stats_store):
    seed(isolated_stats_store, clicks=12, keys=34, switches=5, active_seconds=3661)
    w = make_win()
    assert w.click_counter.text() == "Clicks: 12"
    assert w.key_counter.text() == "Keys: 34"
    assert w.switch_counter.text() == "Switches: 5"
    assert w.runtime_label.text() == "Active: 01:01:01"


def test_corrupt_values_fall_back_to_zero(make_win, isolated_stats_store):
    seed(isolated_stats_store, clicks="lots", keys=-4)
    w = make_win()
    assert w.click_counter.text() == "Clicks: 0"
    assert w.key_counter.text() == "Keys: 0"


def test_engine_signals_add_to_baseline(make_win, isolated_stats_store):
    seed(isolated_stats_store, clicks=10, keys=20, switches=3)
    w = make_win()
    w.engine.clicked.emit(2)
    w.engine.key_pressed.emit(5)
    w.engine.switches = 1
    w.engine.window_switched.emit("Notepad")
    assert w.click_counter.text() == "Clicks: 12"
    assert w.key_counter.text() == "Keys: 25"
    assert w.switch_counter.text() == "Switches: 4"


def test_shutdown_saves_totals(make_win, isolated_stats_store):
    seed(isolated_stats_store, clicks=10, keys=20, switches=3, active_seconds=100)
    w = make_win()
    w.engine.clicks, w.engine.keys, w.engine.switches = 2, 5, 1
    w._active_seconds += 7
    w.shutdown()
    assert stored(isolated_stats_store) == {
        "clicks": 12, "keys": 25, "switches": 4, "active_seconds": 107}


def test_counters_survive_restart(make_win):
    first = make_win()
    first.engine.clicks, first.engine.keys, first.engine.switches = 3, 4, 2
    first._active_seconds = 65
    first.shutdown()

    second = make_win()
    assert second.click_counter.text() == "Clicks: 3"
    assert second.key_counter.text() == "Keys: 4"
    assert second.switch_counter.text() == "Switches: 2"
    assert second.runtime_label.text() == "Active: 00:01:05"
    second.engine.clicked.emit(1)
    assert second.click_counter.text() == "Clicks: 4"


def test_tick_saves_periodically(make_win, isolated_stats_store, monkeypatch):
    w = make_win()
    monkeypatch.setattr(type(w.engine), "state", property(lambda self: engine_mod.RUNNING))
    for _ in range(main_window_mod.STATS_SAVE_EVERY - 1):
        w._tick()
    assert stored(isolated_stats_store)["active_seconds"] == 0
    w._tick()
    assert stored(isolated_stats_store)["active_seconds"] == main_window_mod.STATS_SAVE_EVERY
