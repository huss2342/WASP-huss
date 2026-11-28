"""TrayController and status_icon under the offscreen Qt platform."""

import os

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QSystemTrayIcon

import gui.tray as tray_mod
from core.engine import PAUSED, RUNNING, STARTING, STOPPED
from core.settings import Settings
from gui.tray import ACTIVITY_TOGGLES, STATE_LABELS, TrayController, status_icon

STATES = (RUNNING, STARTING, PAUSED, STOPPED)


class FakeTrayIcon(QSystemTrayIcon):
    """Real QSystemTrayIcon that claims a tray exists (offscreen has none)
    and records balloon messages instead of showing them."""

    messages = []

    @staticmethod
    def isSystemTrayAvailable():
        return True

    def supportsMessages(self):
        return True

    def showMessage(self, title, message, icon, msecs):
        FakeTrayIcon.messages.append((title, message, msecs))


@pytest.fixture
def settings(tmp_path):
    store = QSettings(os.path.join(tmp_path, "tray.ini"), QSettings.Format.IniFormat)
    s = Settings(store)
    yield s
    s._save_timer.stop()


@pytest.fixture
def tray(settings, monkeypatch):
    monkeypatch.setattr(tray_mod, "QSystemTrayIcon", FakeTrayIcon)
    FakeTrayIcon.messages = []
    ctl = TrayController(settings)
    assert ctl.available is True
    yield ctl
    ctl.hide()


@pytest.fixture
def no_tray(settings, monkeypatch):
    class NoTray(QSystemTrayIcon):
        @staticmethod
        def isSystemTrayAvailable():
            return False

    monkeypatch.setattr(tray_mod, "QSystemTrayIcon", NoTray)
    return TrayController(settings)


def _image(icon, size=64):
    return icon.pixmap(size, size).toImage()


# ---------------------------------------------------------------- icons
def test_status_icon_distinct_per_state():
    images = {state: _image(status_icon(state)) for state in STATES}
    for state in STATES:
        assert not status_icon(state).isNull()
    for i, a in enumerate(STATES):
        for b in STATES[i + 1:]:
            assert images[a] != images[b], f"{a} and {b} icons look identical"


def test_status_icon_colour_matches_state():
    for state in STATES:
        img = _image(status_icon(state))
        # A point inside the circle but outside the white glyph
        px = img.pixelColor(32, 8)
        expected = tray_mod.QColor(tray_mod.STATE_COLORS[state])
        assert (px.red(), px.green(), px.blue()) == (
            expected.red(), expected.green(), expected.blue())


def test_status_icon_cache(monkeypatch):
    monkeypatch.setattr(tray_mod, "_icon_cache", {})
    first = status_icon(RUNNING)
    assert (RUNNING, 64) in tray_mod._icon_cache
    assert status_icon(RUNNING) is first
    # Different size is a different cache entry
    small = status_icon(RUNNING, size=16)
    assert small is not first
    assert status_icon(RUNNING, size=16) is small
    assert len(tray_mod._icon_cache) == 2


def test_unknown_state_falls_back_to_stopped_look(monkeypatch):
    monkeypatch.setattr(tray_mod, "_icon_cache", {})
    assert _image(status_icon("bogus")) == _image(status_icon(STOPPED))


# ---------------------------------------------------------------- set_state
@pytest.mark.parametrize("state", STATES)
def test_set_state_updates_tooltip_and_actions(tray, state):
    tray.set_state(state, "WASP")
    label = STATE_LABELS[state]
    assert tray.tray.toolTip() == f"WASP - {label}"
    assert tray.status_action.text() == f"Status: {label}"
    expected_verb = "Start" if state == STOPPED else "Stop"
    assert tray.toggle_action.text() == expected_verb
    assert tray._state == state
    assert _image(tray.tray.icon()) == _image(status_icon(state))


def test_set_state_with_hotkey_hint(tray):
    tray.set_state(RUNNING, "WASP", toggle_hint="Ctrl+Alt+S")
    assert tray.toggle_action.text() == "Stop\tCtrl+Alt+S"
    tray.set_state(STOPPED, "WASP", toggle_hint="Ctrl+Alt+S")
    assert tray.toggle_action.text() == "Start\tCtrl+Alt+S"


def test_set_state_unknown_label_falls_back_to_raw(tray):
    tray.set_state("weird", "T")
    assert tray.tray.toolTip() == "T - weird"
    assert tray.status_action.text() == "Status: weird"


def test_initial_menu_text(tray):
    assert tray.status_action.text() == "Stopped"
    assert not tray.status_action.isEnabled()
    assert tray.toggle_action.text() == "Start"
    assert tray.window_action.text() == "Show window"


def test_set_window_visible(tray):
    tray.set_window_visible(True)
    assert tray.window_action.text() == "Hide window"
    tray.set_window_visible(False)
    assert tray.window_action.text() == "Show window"


# ---------------------------------------------------------------- no tray
def test_no_tray_path_is_safe(no_tray, settings):
    assert no_tray.available is False
    assert no_tray.tray is None
    no_tray.set_state(RUNNING, "WASP", toggle_hint="F9")
    assert no_tray._state == RUNNING
    no_tray.set_window_visible(True)
    no_tray.notify("t", "m")
    no_tray.hide()
    # Not wired to settings, so changes do not blow up
    settings.set("move_enabled", not settings["move_enabled"])
    assert not hasattr(no_tray, "activity_actions")


# ---------------------------------------------------------------- activities
def test_activity_actions_reflect_initial_settings(settings, monkeypatch):
    settings.set("move_enabled", False)
    settings.set("keyboard_enabled", True)
    monkeypatch.setattr(tray_mod, "QSystemTrayIcon", FakeTrayIcon)
    ctl = TrayController(settings)
    try:
        assert set(ctl.activity_actions) == {key for _, key in ACTIVITY_TOGGLES}
        for key, action in ctl.activity_actions.items():
            assert action.isCheckable()
            assert action.isChecked() == bool(settings[key])
    finally:
        ctl.hide()


@pytest.mark.parametrize("key", [k for _, k in ACTIVITY_TOGGLES])
def test_action_toggle_updates_settings(tray, settings, key):
    action = tray.activity_actions[key]
    start = settings[key]
    action.setChecked(not start)
    assert settings[key] == (not start)
    action.setChecked(start)
    assert settings[key] == start


@pytest.mark.parametrize("key", [k for _, k in ACTIVITY_TOGGLES])
def test_settings_change_updates_action(tray, settings, key):
    action = tray.activity_actions[key]
    start = settings[key]
    settings.set(key, not start)
    assert action.isChecked() == (not start)
    settings.set(key, start)
    assert action.isChecked() == start


def test_sync_does_not_loop(tray, settings):
    emitted = []
    settings.changed.connect(lambda k, v: emitted.append((k, v)))
    settings.set("click_enabled", not settings["click_enabled"])
    tray.activity_actions["scroll_enabled"].trigger()
    keys = [k for k, _ in emitted]
    assert keys.count("click_enabled") == 1
    assert keys.count("scroll_enabled") == 1


def test_unrelated_setting_ignored(tray, settings):
    before = {k: a.isChecked() for k, a in tray.activity_actions.items()}
    settings.set("move_speed", 3.0)
    assert {k: a.isChecked() for k, a in tray.activity_actions.items()} == before


# ---------------------------------------------------------------- signals
def test_menu_and_click_signals(tray):
    got = []
    tray.toggle_activity.connect(lambda: got.append("activity"))
    tray.toggle_window.connect(lambda: got.append("window"))
    tray.quit_requested.connect(lambda: got.append("quit"))

    tray.toggle_action.trigger()
    tray.window_action.trigger()
    quit_action = [a for a in tray._menu.actions() if a.text() == "Quit WASP"][0]
    quit_action.trigger()
    assert got == ["activity", "window", "quit"]

    got.clear()
    reason = QSystemTrayIcon.ActivationReason
    tray._on_activated(reason.Trigger)
    tray._on_activated(reason.MiddleClick)
    tray._on_activated(reason.Context)
    tray._on_activated(reason.DoubleClick)
    assert got == ["window", "activity"]


def test_notify_respects_setting(tray, settings):
    settings.set("notifications", True)
    tray.notify("Title", "Body", msecs=1234)
    assert FakeTrayIcon.messages == [("Title", "Body", 1234)]
    settings.set("notifications", False)
    tray.notify("Title", "Again")
    assert len(FakeTrayIcon.messages) == 1


# ---------------------------------------------------------------- pause / resume
@pytest.mark.parametrize("state,visible", [(RUNNING, True), (PAUSED, True),
                                           (STARTING, False), (STOPPED, False)])
def test_pause_action_visible_only_while_armed(tray, state, visible):
    tray.set_state(state, "WASP")
    assert tray.pause_action.isVisible() is visible
    assert tray.pause_action.text() == "Pause"


def test_pause_action_offers_resume_when_user_paused(tray):
    tray.set_state(PAUSED, "WASP", user_paused=True, pause_hint="Ctrl+Alt+P")
    assert tray.pause_action.text() == "Resume\tCtrl+Alt+P"
    assert tray.status_action.text() == f"Status: {tray_mod.USER_PAUSED_LABEL}"
    assert tray.toggle_action.text() == "Stop"  # Stop is still offered
    tray.set_state(RUNNING, "WASP", pause_hint="Ctrl+Alt+P")
    assert tray.pause_action.text() == "Pause\tCtrl+Alt+P"
    assert tray.status_action.text() == f"Status: {STATE_LABELS[RUNNING]}"


def test_pause_action_emits_toggle_pause(tray):
    got = []
    tray.toggle_pause.connect(lambda: got.append("pause"))
    tray.pause_action.trigger()
    assert got == ["pause"]
