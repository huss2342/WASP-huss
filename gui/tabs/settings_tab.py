from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QGroupBox,
                             QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                             QWidget)

from core import autostart
from core.settings import HOTKEY_ACTIONS
from gui.tabs.common import hint
from gui.widgets import (HotkeyEdit, bind_checkbox, bind_combobox,
                         bind_spinbox, make_combo, spin)

HOTKEY_KEYS = list(HOTKEY_ACTIONS)
PROFILE_FILTER = "WASP settings (*.json);;All files (*)"


def _export_settings(win):
    path, _ = QFileDialog.getSaveFileName(
        win, "Export settings", "wasp-settings.json", PROFILE_FILTER)
    if not path:
        return
    if not path.lower().endswith(".json"):
        path += ".json"
    try:
        win.settings.export_profile(path)
    except OSError as exc:
        win.update_status(f"Export failed: {exc}")
        return
    win.update_status(f"Settings exported to {path}")


def _import_settings(win):
    path, _ = QFileDialog.getOpenFileName(
        win, "Import settings", "", PROFILE_FILTER)
    if not path:
        return
    try:
        applied, skipped = win.settings.import_profile(path)
    except (OSError, ValueError) as exc:
        win.update_status(f"Import failed: {exc}")
        return
    message = f"Imported {applied} setting(s) from {path}"
    if skipped:
        message += f"; skipped {len(skipped)} invalid: {', '.join(skipped)}"
    win.update_status(message)


def _sync_resume_spin(win):
    # The idle wait also drives auto-start, so it stays editable in Stop/Ignore mode
    win.resume_spin.setEnabled(
        win.settings["on_user_input"] == "pause" or win.settings["auto_start_idle"])


def create_settings_tab(win):
    s = win.settings
    tab = QWidget()
    layout = QVBoxLayout(tab)

    # --- Hotkeys ------------------------------------------------------
    hk_group = QGroupBox("Keyboard shortcuts (work even when the window is hidden)")
    hk = QGridLayout()
    win.hotkey_edits = {}
    for row, key in enumerate(HOTKEY_KEYS):
        hk.addWidget(QLabel(HOTKEY_ACTIONS[key]), row, 0)
        edit = HotkeyEdit()
        edit.set_portable_text(s[key])
        edit.focus_changed.connect(win.hotkeys.set_suspended)
        edit.editingFinished.connect(lambda k=key: win._hotkey_edited(k))
        # The clear button empties the sequence without "finishing" an edit
        edit.keySequenceChanged.connect(
            lambda seq, k=key: win._hotkey_edited(k) if seq.isEmpty() else None)
        hk.addWidget(edit, row, 1)
        win.hotkey_edits[key] = edit
    reset_btn = QPushButton("Reset shortcuts")
    reset_btn.setObjectName("secondaryButton")
    reset_btn.clicked.connect(lambda: s.reset(HOTKEY_KEYS))
    hk.addWidget(reset_btn, len(HOTKEY_KEYS), 1, Qt.AlignmentFlag.AlignRight)
    win.hotkey_status = hint("")
    hk.addWidget(win.hotkey_status, len(HOTKEY_KEYS) + 1, 0, 1, 2)
    hk.setColumnStretch(1, 1)
    hk_group.setLayout(hk)
    layout.addWidget(hk_group)

    # --- User activity ----------------------------------------------
    ua_group = QGroupBox("When I use the mouse or keyboard")
    ua = QGridLayout()
    win.user_input_combo = bind_combobox(make_combo([
        ("Pause, and resume once I'm idle again", "pause"),
        ("Stop completely", "stop"),
        ("Keep going (ignore me)", "ignore"),
    ]), s, "on_user_input")
    ua.addWidget(win.user_input_combo, 0, 0, 1, 2)
    ua.addWidget(QLabel("Resume after being idle for"), 1, 0)
    win.resume_spin = bind_spinbox(spin(5, 3600), s, "resume_after")
    ua.addWidget(win.resume_spin, 1, 1)
    ua.addWidget(QLabel("Delay after pressing Start"), 2, 0)
    win.delay_spin = bind_spinbox(spin(0, 30), s, "start_delay")
    win.delay_spin.setToolTip("Gives you time to let go of the mouse")
    ua.addWidget(win.delay_spin, 2, 1)
    win.auto_start_box = bind_checkbox(
        QCheckBox("Auto-start from a full stop once I've been idle this long"), s, "auto_start_idle")
    win.auto_start_box.setToolTip(
        "WASP arms itself: after the idle wait above it starts on its own, "
        "and taking over the mouse or keyboard pauses it again")
    ua.addWidget(win.auto_start_box, 3, 0, 1, 2)
    win.env_pause_box = bind_checkbox(
        QCheckBox("Pause while the screen is locked or a fullscreen app is in front"),
        s, "env_pause")
    win.env_pause_box.setToolTip("Games, meetings and presentations get the desk to themselves")
    ua.addWidget(win.env_pause_box, 4, 0, 1, 2)
    ua.setColumnStretch(2, 1)
    ua_group.setLayout(ua)
    layout.addWidget(ua_group)
    win.user_input_combo.currentIndexChanged.connect(lambda _i: _sync_resume_spin(win))
    win.auto_start_box.toggled.connect(lambda _v: _sync_resume_spin(win))
    _sync_resume_spin(win)

    # --- Window & tray ----------------------------------------------
    wt_group = QGroupBox("Window and tray")
    wt = QGridLayout()
    wt.addWidget(QLabel("Close button (X)"), 0, 0)
    win.close_combo = bind_combobox(make_combo([
        ("Quits WASP completely", "quit"),
        ("Hides WASP to the tray", "tray"),
    ]), s, "close_action")
    wt.addWidget(win.close_combo, 0, 1)
    wt.addWidget(bind_checkbox(QCheckBox("Esc hides the window"), s, "esc_hides"), 1, 0, 1, 2)
    wt.addWidget(bind_checkbox(QCheckBox("Start hidden in the tray"), s, "start_hidden"), 2, 0, 1, 2)
    wt.addWidget(bind_checkbox(QCheckBox("Start activity automatically when WASP opens"), s,
                               "start_active"), 3, 0, 1, 2)
    _sync_autostart(win)
    win.autostart_check = bind_checkbox(QCheckBox("Start WASP when I log in"), s, "autostart")
    wt.addWidget(win.autostart_check, 4, 0, 1, 2)
    wt.addWidget(bind_checkbox(QCheckBox("Show tray notifications"), s, "notifications"), 5, 0, 1, 2)
    wt.addWidget(bind_checkbox(QCheckBox("Write a log file next to the settings file"), s,
                               "log_to_file"), 6, 0, 1, 2)
    wt.setColumnStretch(2, 1)
    wt_group.setLayout(wt)
    layout.addWidget(wt_group)

    bottom = QHBoxLayout()
    bottom.addStretch()
    export_btn = QPushButton("Export settings...")
    export_btn.setObjectName("secondaryButton")
    export_btn.clicked.connect(lambda: _export_settings(win))
    bottom.addWidget(export_btn)
    import_btn = QPushButton("Import settings...")
    import_btn.setObjectName("secondaryButton")
    import_btn.clicked.connect(lambda: _import_settings(win))
    bottom.addWidget(import_btn)
    reset_all = QPushButton("Reset all settings to defaults")
    reset_all.setObjectName("secondaryButton")
    reset_all.clicked.connect(win._reset_all_settings)
    bottom.addWidget(reset_all)
    layout.addLayout(bottom)
    layout.addStretch()
    return tab


def _sync_autostart(win):
    """Mirror the real login-item state into the setting, then follow changes.

    The OS entry is the source of truth (the user may have removed it by hand),
    so it is read first; the change handler is connected only afterwards so
    this sync never writes anything back.
    """
    s = win.settings
    try:
        s.set("autostart", autostart.is_enabled())
    except Exception:
        pass  # keep the saved value if the platform can't be queried

    def on_changed(key, value):
        if key != "autostart":
            return
        try:
            autostart.set_enabled(value)
        except Exception as exc:
            win.update_status(f"Could not change start-at-login: {exc}")
            return
        win.update_status("WASP will start when you log in" if value
                          else "WASP will no longer start when you log in")

    s.changed.connect(on_changed)
