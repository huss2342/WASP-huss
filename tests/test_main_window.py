"""Window-level behaviour: shortcuts, close/quit, hide/show, start/stop."""
import os
import sys

import pytest
from PyQt6.QtCore import QSettings

import core.engine as engine_mod
from core.hotkeys import HotkeyManager
from core.settings import DEFAULTS, Settings
from gui.main_window import MainWindow
from gui.widgets import native_hotkey_text

# On macOS Qt renders "Ctrl" as the Command key and the parser follows suit.
TOGGLE_MOD = "cmd" if sys.platform == "darwin" else "ctrl"


@pytest.fixture
def win(tmp_path, monkeypatch, qapp):
    # No real global keyboard hook in tests
    monkeypatch.setattr(HotkeyManager, "start", lambda self: True)
    monkeypatch.setattr(HotkeyManager, "is_running", lambda self: True)
    # Engine must never touch the real mouse
    monkeypatch.setattr(engine_mod, "_load_pyautogui", lambda: (_ for _ in ()).throw(RuntimeError("no display")))
    settings = Settings(QSettings(os.path.join(tmp_path, "t.ini"), QSettings.Format.IniFormat))
    w = MainWindow(settings)
    w.show()
    yield w
    w.shutdown()
    w.deleteLater()


def record(win, key, text):
    edit = win.hotkey_edits[key]
    edit.set_portable_text(text)
    win._hotkey_edited(key)


def test_defaults_shown_in_header(win):
    assert "Start/Stop" in win.hotkey_hint.text() and "F9" in win.hotkey_hint.text()
    assert native_hotkey_text(DEFAULTS["hotkey_toggle"]) in win.toggle_button.text()


def test_rebinding_a_shortcut_updates_everything(win):
    record(win, "hotkey_toggle", "Ctrl+Alt+K")
    assert win.settings["hotkey_toggle"] == "Ctrl+Alt+K"
    assert win.hotkeys._bindings["hotkey_toggle"] == (frozenset({TOGGLE_MOD, "alt"}), "k")
    assert native_hotkey_text("Ctrl+Alt+K") in win.toggle_button.text()


def test_unsafe_shortcut_is_rejected_and_reverted(win):
    record(win, "hotkey_toggle", "S")  # would fire while typing
    assert win.settings["hotkey_toggle"] == DEFAULTS["hotkey_toggle"]
    assert win.hotkey_edits["hotkey_toggle"].portable_text() == DEFAULTS["hotkey_toggle"]
    assert "typing" in win.hotkey_status.text()


def test_duplicate_shortcut_is_taken_from_the_old_action(win):
    record(win, "hotkey_window", "F9")  # F9 was the panic key
    assert win.settings["hotkey_window"] == "F9"
    assert win.settings["hotkey_panic"] == ""
    assert "hotkey_panic" not in win.hotkeys._bindings


def test_disabling_the_toggle_shortcut_cleans_the_ui(win):
    win.settings.set("hotkey_toggle", "")
    assert "Start/Stop" not in win.hotkey_hint.text()
    assert "(" not in win.toggle_button.text()
    assert "not set" not in win.hotkey_hint.text()


def test_reset_shortcuts(win):
    record(win, "hotkey_quit", "Ctrl+Alt+J")
    win.settings.reset(["hotkey_quit"])
    assert win.settings["hotkey_quit"] == DEFAULTS["hotkey_quit"]
    assert win.hotkey_edits["hotkey_quit"].portable_text() == DEFAULTS["hotkey_quit"]


def test_x_button_quits_by_default(win):
    assert win.settings["close_action"] == "quit"
    win.close()
    assert win._quitting and not win.engine.isRunning()


def test_hide_and_show_toggle(win):
    # Offscreen has no system tray: hiding must minimise instead of vanishing
    win.toggle_window()
    assert win.isMinimized() or not win.isVisible()
    win.toggle_window()
    assert win.isVisible() and not win.isMinimized()


def test_commands_from_another_process(win):
    states = []
    win.engine.state_changed.connect(states.append)
    win.handle_command("start")
    assert states and states[0] == "starting"     # the engine really was started
    win.handle_command("stop")
    win.engine.wait(2000)
    assert not win.engine.isRunning()
    win.handle_command("quit")
    assert win._quitting


def test_start_failure_returns_to_stopped_state(win):
    win.start_activity()
    win.engine.wait(3000)
    from PyQt6.QtWidgets import QApplication
    QApplication.processEvents()
    assert not win.engine.isRunning()
    assert "Stopped" in win.state_label.text()
    assert "Start" in win.toggle_button.text()
    assert "Cannot control" in win.status_display.toPlainText()


def test_panic_stop_is_safe_when_idle(win):
    win.panic_stop()  # must not raise or log a bogus panic message
    assert "Panic" not in win.status_display.toPlainText()


# --- window exclude list -------------------------------------------------------

def _fake_windows(win, monkeypatch, titles):
    sw = win.engine.switcher
    monkeypatch.setattr(sw, "availability_problem", lambda: None)
    monkeypatch.setattr(sw, "_raw_windows", lambda: [(t, i) for i, t in enumerate(titles)])


def _listed(win):
    return [win.exclude_list.item(i).text() for i in range(win.exclude_list.count())]


def test_exclude_add_current_window(win, monkeypatch):
    from gui.tabs import windows as wtab
    _fake_windows(win, monkeypatch, [win.windowTitle(), "Outlook", "Editor"])
    wtab.add_current_window(win)
    assert win.settings["switch_exclude_titles"] == "Outlook"
    assert _listed(win) == ["Outlook"]
    # Next "current" skips what is already excluded
    wtab.add_current_window(win)
    assert _listed(win) == ["Outlook", "Editor"]


def test_exclude_add_from_list_and_remove(win, monkeypatch):
    from gui.tabs import windows as wtab
    _fake_windows(win, monkeypatch, ["Outlook", "Teams", "Editor", "a|b"])
    offered = []
    monkeypatch.setattr(wtab, "pick_windows",
                        lambda parent, titles: offered.extend(titles) or ["Teams", "Editor", "a|b"])
    wtab.add_from_list(win)
    assert offered == ["Outlook", "Teams", "Editor", "a|b"]
    assert win.settings["switch_exclude_titles"] == "Teams|Editor"
    win.exclude_list.item(0).setSelected(True)
    wtab.remove_selected(win)
    assert _listed(win) == ["Editor"]
    assert win.settings["switch_exclude_titles"] == "Editor"


def test_exclude_list_reflects_external_setting(win):
    win.settings.set("switch_exclude_titles", "A|B")
    assert _listed(win) == ["A", "B"]
def test_pause_shortcut_in_header_and_dispatch(win, monkeypatch):
    assert "Pause/Resume" in win.hotkey_hint.text()
    assert native_hotkey_text(DEFAULTS["hotkey_pause"]) in win.hotkey_hint.text()
    calls = []
    monkeypatch.setattr(win, "pause_toggle", lambda source="button": calls.append(source))
    win.on_hotkey("hotkey_pause")
    assert calls == ["hotkey"]


def test_pause_when_not_running_does_nothing(win):
    win.pause_toggle(source="hotkey")
    assert not win.engine.user_paused
    assert "Nothing to pause" in win.status_display.toPlainText()


def test_disabling_the_pause_shortcut_removes_hint(win):
    win.settings.set("hotkey_pause", "")
    assert "Pause/Resume" not in win.hotkey_hint.text()
