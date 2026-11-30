"""Auto-start from a full stop after the idle wait, and the Esc-hides option."""
import os
import time

import pytest
from PyQt6.QtCore import QEvent, QSettings, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication

import core.engine as engine_mod
from core.hotkeys import HotkeyManager
from core.settings import Settings
from gui.main_window import MainWindow


@pytest.fixture
def win(tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(HotkeyManager, "start", lambda self: True)
    monkeypatch.setattr(HotkeyManager, "is_running", lambda self: True)
    monkeypatch.setattr(engine_mod, "_load_pyautogui", lambda: (_ for _ in ()).throw(RuntimeError("no display")))
    settings = Settings(QSettings(os.path.join(tmp_path, "t.ini"), QSettings.Format.IniFormat))
    w = MainWindow(settings)
    w.show()
    # Polling is driven by hand below so tests never depend on real time
    w._auto_start_timer.stop()
    yield w
    w.shutdown()
    w.deleteLater()


def test_auto_start_is_on_by_default_and_shown_in_settings(win):
    assert win.settings["auto_start_idle"] is True
    assert win.auto_start_box.isChecked()
    assert win._auto_start_timer.interval() == 1000


def test_idle_wait_starts_the_engine(win):
    states = []
    win.engine.state_changed.connect(states.append)
    win._last_activity = time.monotonic() - 60
    win._poll_auto_start()
    assert states and states[0] == "starting"
    assert "Auto-started" in win.status_display.toPlainText()
    win.stop_activity()
    win.engine.wait(2000)


def test_recent_key_press_blocks_auto_start(win):
    win._last_activity = time.monotonic() - 60
    win.engine.note_user_input()
    win._poll_auto_start()
    assert win.engine.state == "stopped"


def test_moving_mouse_blocks_auto_start(win, monkeypatch):
    win._last_pos = (100, 100)
    monkeypatch.setattr(win.engine, "_position", lambda: (140, 100))
    win._last_activity = time.monotonic() - 60
    win._poll_auto_start()          # movement resets the idle clock
    assert win.engine.state == "stopped"


def test_a_still_mouse_does_not_block_auto_start(win, monkeypatch):
    states = []
    win.engine.state_changed.connect(states.append)
    win._last_pos = (100, 100)
    monkeypatch.setattr(win.engine, "_position", lambda: (100, 100))
    win._last_activity = time.monotonic() - 60
    win._poll_auto_start()
    assert states and states[0] == "starting"
    win.stop_activity()
    win.engine.wait(2000)


def test_disabled_auto_start_never_starts(win):
    win.settings.set("auto_start_idle", False)
    win._last_activity = time.monotonic() - 60
    win._poll_auto_start()
    assert win.engine.state == "stopped"


def test_esc_hide_can_be_turned_off(win):
    esc = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    win.settings.set("esc_hides", False)
    win.keyPressEvent(esc)
    QApplication.processEvents()
    assert win.isVisible() and not win.isMinimized()
    win.settings.set("esc_hides", True)
    win.keyPressEvent(esc)
    QApplication.processEvents()
    assert win.isMinimized() or not win.isVisible()
