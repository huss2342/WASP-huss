"""Auto-start from a full stop after the idle wait, and the Esc-hides option."""
import os
import time
from types import SimpleNamespace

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


def test_auto_start_respects_schedule_window(win, monkeypatch):
    # Pin the clock outside the default window and patch before enabling:
    # enabling the schedule starts the engine right away when the real clock
    # happens to be inside 09:00-17:00 (check_schedule uses its own clock).
    from datetime import datetime
    monkeypatch.setattr(win.scheduler, "clock", lambda: datetime(2026, 1, 1, 3, 0))
    monkeypatch.setattr(win.scheduler, "is_inside_window", lambda now=None: False)
    win.settings.set("schedule_enabled", True)
    win._last_activity = time.monotonic() - 60
    win._poll_auto_start()
    assert win.engine.state == "stopped"
    monkeypatch.setattr(win.scheduler, "is_inside_window", lambda now=None: True)
    states = []
    win.engine.state_changed.connect(states.append)
    win._last_activity = time.monotonic() - 60
    win._poll_auto_start()
    assert states and states[0] == "starting"
    win.stop_activity(source="scheduler")
    win.engine.wait(2000)


def test_manual_stop_disarms_auto_start(win):
    win.stop_activity(source="button")
    win._last_activity = time.monotonic() - 60
    win._poll_auto_start()
    assert win.engine.state == "stopped"
    win.start_activity()
    assert win._auto_start_armed is True
    win.stop_activity(source="scheduler")
    win.engine.wait(2000)


def test_scheduler_stop_keeps_auto_start_armed(win):
    win.stop_activity(source="scheduler")
    assert win._auto_start_armed is True


def test_position_loads_pyautogui_lazily(win, monkeypatch):
    fake = SimpleNamespace(position=lambda: (7, 8))
    monkeypatch.setattr(engine_mod, "_load_pyautogui", lambda: fake)
    win.engine._pg = None
    assert win.engine._position() == (7, 8)


def test_own_injected_moves_are_not_take_over(win):
    now = time.monotonic()
    win.engine._expected.extend([(10, 10, now), (12, 10, now), (14, 10, now), (16, 10, now)])
    before = win.engine._user_input_at
    win.engine.note_mouse_move(12, 10)  # listener event lagging one step
    assert win.engine._user_input_at == before
    win.engine.note_mouse_move(400, 400)
    assert win.engine._user_input_at > before


def test_dead_listener_blocks_auto_start(win, monkeypatch):
    monkeypatch.setattr(win.hotkeys, "is_running", lambda: False)
    win._last_activity = time.monotonic() - 60
    win._poll_auto_start()
    assert win.engine.state == "stopped"


def test_resume_spin_stays_editable_for_auto_start(win):
    from gui.tabs.settings_tab import _sync_resume_spin
    win.settings.set("on_user_input", "stop")
    _sync_resume_spin(win)
    assert win.resume_spin.isEnabled()
    win.settings.set("auto_start_idle", False)
    _sync_resume_spin(win)
    assert not win.resume_spin.isEnabled()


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
