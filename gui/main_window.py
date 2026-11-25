import os
import random

from PyQt6.QtCore import Qt, QTime, QTimer
from PyQt6.QtGui import QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QCheckBox, QFrame, QGridLayout,
                             QGroupBox, QHBoxLayout, QLabel, QMainWindow,
                             QMessageBox, QPushButton, QTabWidget, QTextEdit,
                             QTimeEdit, QVBoxLayout, QWidget, QScrollArea)

from core.engine import PAUSED, RUNNING, STARTING, STOPPED, ActivityEngine
from core.hotkeys import HotkeyManager
from core.scheduler import Scheduler
from core.settings import DEFAULTS, HOTKEY_ACTIONS
from core.timing import format_duration
from gui.about_tab import AboutTab
from gui.tray import TrayController, status_icon
from gui.widgets import (HotkeyEdit, IntervalEditor, bind_checkbox,
                         bind_combobox, bind_spinbox, bind_time, make_combo,
                         native_hotkey_text, spin, validate_hotkey)

RANDOM_TITLES = [
    "System Configuration", "Display Settings", "Volume Control",
    "Network Diagnostics", "Power Options", "Device Manager",
    "Windows Update", "Security Center", "Performance Monitor",
    "Task Scheduler",
]

SLOGANS = [
    "Defending Your Right to Rest",
    "Because Surveillance Isn't Trust",
    "Reclaim Your Humanity at Work",
    "Work-Life Balance, Automated",
    "Fighting Micromanagement, One Break at a Time",
    "Dignity and Breaks for All Workers",
    "Because You're Human, Not a Metric",
    "Liberating Workers from Digital Chains",
    "Restoring Balance in the Age of Surveillance",
    "Your Well-Being Over Their Metrics",
]

HOTKEY_KEYS = list(HOTKEY_ACTIONS)


def _hint(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("hint")
    return label


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self, settings, instance=None):
        super().__init__()
        self.settings = settings
        self.instance = instance
        self._quitting = False
        self._shut_down = False
        self._hide_hint_shown = False
        self._active_seconds = 0
        self._fallback_shortcuts = []

        self.setWindowTitle(random.choice(RANDOM_TITLES))
        self.setWindowIcon(status_icon(STOPPED))
        self.setMinimumSize(600, 640)
        self.resize(620, 700)

        # --- Core components -------------------------------------------
        self.engine = ActivityEngine(settings.snapshot())
        self.engine.switcher.exclude_titles.add(self.windowTitle())
        self.hotkeys = HotkeyManager()
        self.hotkeys.on_user_input = self.engine.note_user_input
        self.scheduler = Scheduler(settings)

        self.init_ui()
        self.tray = TrayController(settings, self)
        self.connect_signals()

        # Global hotkeys
        self.apply_hotkeys()
        if not self.hotkeys.start():
            self._enable_fallback_shortcuts()
        QTimer.singleShot(1500, self._check_hotkey_listener)

        self.on_engine_state(STOPPED)
        self.scheduler.start()   # may start the engine right away

        # One-second UI tick (runtime counter)
        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self._tick)
        self.tick_timer.start(1000)

        if instance is not None:
            instance.command_received.connect(self.handle_command)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

    # ==================================================================
    # UI construction
    # ==================================================================
    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)

        self.create_header(layout)

        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self._scrollable(self.create_control_tab()), "🎯 Control")
        self.tab_widget.addTab(self._scrollable(self.create_scheduler_tab()), "⏰ Schedule")
        self.tab_widget.addTab(self._scrollable(self.create_window_switcher_tab()), "🪟 Windows")
        self.tab_widget.addTab(self._scrollable(self.create_settings_tab()), "⚙️ Settings")
        self.tab_widget.addTab(self.create_status_tab(), "📊 Log")
        self.about_tab = AboutTab()
        self.tab_widget.addTab(self.about_tab, "ℹ️ About")
        layout.addWidget(self.tab_widget)

        self.create_footer(layout)

    @staticmethod
    def _scrollable(widget):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(widget)
        return area

    def create_header(self, layout):
        title = QLabel(f"WASP - {random.choice(SLOGANS)}")
        title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #3daee9;")
        title.setWordWrap(True)
        layout.addWidget(title)

        row = QHBoxLayout()
        self.toggle_button = QPushButton("▶ Start")
        self.toggle_button.setObjectName("startButton")
        self.toggle_button.setMinimumHeight(44)
        self.toggle_button.clicked.connect(self.toggle_activity)
        row.addWidget(self.toggle_button, 3)

        self.hide_button = QPushButton("Hide")
        self.hide_button.setObjectName("secondaryButton")
        self.hide_button.setMinimumHeight(44)
        self.hide_button.setToolTip("Hide the window (WASP keeps running)")
        self.hide_button.clicked.connect(self.hide_window)
        row.addWidget(self.hide_button, 1)
        layout.addLayout(row)

        self.state_label = QLabel()
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state_label.setStyleSheet("font-size: 10pt; font-weight: bold;")
        layout.addWidget(self.state_label)

        self.hotkey_hint = QLabel()
        self.hotkey_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hotkey_hint.setWordWrap(True)
        self.hotkey_hint.setStyleSheet("color: #f39c12; font-size: 9pt;")
        layout.addWidget(self.hotkey_hint)

    def create_control_tab(self):
        s = self.settings
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)

        group = QGroupBox("What to simulate")
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setVerticalSpacing(8)
        row = 0

        # --- Mouse movement -------------------------------------------
        self.move_box = bind_checkbox(QCheckBox("Move mouse"), s, "move_enabled")
        move_opts = QWidget()
        mo = QHBoxLayout(move_opts)
        mo.setContentsMargins(0, 0, 0, 0)
        mo.addWidget(QLabel("Speed"))
        self.speed_spinbox = bind_spinbox(spin(0.1, 5.0, " x", double=True, step=0.1), s, "move_speed")
        mo.addWidget(self.speed_spinbox)
        mo.addWidget(QLabel("Area"))
        self.area_combo = bind_combobox(make_combo([("Whole screen", "screen"),
                                                    ("Near the cursor", "nearby")]), s, "move_area")
        mo.addWidget(self.area_combo)
        mo.addStretch()
        grid.addWidget(self.move_box, row, 0)
        grid.addWidget(move_opts, row, 1)
        row += 1

        pause_opts = QWidget()
        po = QHBoxLayout(pause_opts)
        po.setContentsMargins(0, 0, 0, 0)
        po.addWidget(QLabel("Rest between moves"))
        self.pause_min = bind_spinbox(spin(0.0, 60.0, " s", double=True, step=0.5), s, "move_pause_min")
        self.pause_max = bind_spinbox(spin(0.0, 60.0, " s", double=True, step=0.5), s, "move_pause_max")
        self.pause_min.valueChanged.connect(
            lambda v: self.pause_max.setValue(v) if v > self.pause_max.value() else None)
        self.pause_max.valueChanged.connect(
            lambda v: self.pause_min.setValue(v) if v < self.pause_min.value() else None)
        po.addWidget(self.pause_min)
        po.addWidget(QLabel("to"))
        po.addWidget(self.pause_max)
        po.addStretch()
        grid.addWidget(pause_opts, row, 1)
        row += 1
        self._link_enabled(self.move_box, [move_opts, pause_opts])

        # --- Clicking ---------------------------------------------------
        self.click_box = bind_checkbox(QCheckBox("Click"), s, "click_enabled")
        self.click_box.setToolTip("Untick to never click - the mouse will only move")
        self.click_interval = IntervalEditor(s, "click", 1, 3600)
        grid.addWidget(self.click_box, row, 0)
        grid.addWidget(self.click_interval, row, 1)
        row += 1
        self._link_enabled(self.click_box, [self.click_interval])

        # --- Scrolling --------------------------------------------------
        self.scroll_box = bind_checkbox(QCheckBox("Scroll"), s, "scroll_enabled")
        grid.addWidget(self.scroll_box, row, 0)
        grid.addWidget(_hint("1-3 wheel notches every few seconds"), row, 1)
        row += 1

        # --- Keyboard ---------------------------------------------------
        self.key_box = bind_checkbox(QCheckBox("Press a key"), s, "keyboard_enabled")
        key_opts = QWidget()
        ko = QVBoxLayout(key_opts)
        ko.setContentsMargins(0, 0, 0, 0)
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("Key"))
        self.key_combo = bind_combobox(make_combo([("Shift", "shift"), ("Ctrl", "ctrl"),
                                                   ("F15 (Windows/macOS)", "f15")]),
                                       s, "keyboard_key")
        key_row.addWidget(self.key_combo)
        key_row.addStretch()
        ko.addLayout(key_row)
        self.key_interval = IntervalEditor(s, "keyboard", 5, 3600)
        ko.addWidget(self.key_interval)
        grid.addWidget(self.key_box, row, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(key_opts, row, 1)
        row += 1
        self._link_enabled(self.key_box, [key_opts])

        # --- Window switching (details on the Windows tab) --------------
        self.switch_box = bind_checkbox(QCheckBox("Switch windows"), s, "switch_enabled")
        self.switch_summary = _hint("")
        grid.addWidget(self.switch_box, row, 0)
        grid.addWidget(self.switch_summary, row, 1)
        row += 1

        group.setLayout(grid)
        layout.addWidget(group)
        layout.addWidget(_hint(
            "Changes apply immediately, even while running. Everything stops together "
            "when you press Stop or the panic key."))
        layout.addStretch()
        return tab

    def create_scheduler_tab(self):
        s = self.settings
        tab = QWidget()
        layout = QVBoxLayout(tab)

        group = QGroupBox("Time Schedule")
        g = QGridLayout()
        self.scheduler_checkbox = bind_checkbox(QCheckBox("Enable Scheduler"), s, "schedule_enabled")
        g.addWidget(self.scheduler_checkbox, 0, 0, 1, 2)
        g.addWidget(QLabel("Start:"), 1, 0)
        self.start_time_edit = bind_time(QTimeEdit(), s, "schedule_start")
        g.addWidget(self.start_time_edit, 1, 1)
        g.addWidget(QLabel("End:"), 2, 0)
        self.end_time_edit = bind_time(QTimeEdit(), s, "schedule_end")
        g.addWidget(self.end_time_edit, 2, 1)
        self.weekdays_box = bind_checkbox(QCheckBox("Weekdays only (Mon-Fri)"), s, "schedule_weekdays_only")
        g.addWidget(self.weekdays_box, 3, 0, 1, 2)
        g.setColumnStretch(2, 1)
        group.setLayout(g)
        layout.addWidget(group)

        status_group = QGroupBox("Current Status")
        sl = QVBoxLayout()
        self.scheduler_status = QLabel("Scheduler: Disabled")
        self.scheduler_status.setStyleSheet("font-weight: bold; color: #888888;")
        sl.addWidget(self.scheduler_status)
        status_group.setLayout(sl)
        layout.addWidget(status_group)

        layout.addWidget(_hint(
            "Activity starts when the window opens and stops when it closes. Edits apply "
            "immediately. Overnight windows such as 22:00 - 06:00 work too. If you stop "
            "WASP manually during the window it stays stopped until the next window."))
        layout.addStretch()
        return tab

    def create_window_switcher_tab(self):
        s = self.settings
        tab = QWidget()
        layout = QVBoxLayout(tab)

        group = QGroupBox("Window Switcher Settings")
        gl = QVBoxLayout()
        self.window_switcher_enable = bind_checkbox(QCheckBox("Enable Window Switching"), s, "switch_enabled")
        gl.addWidget(self.window_switcher_enable)
        interval_row = QHBoxLayout()
        interval_row.addWidget(QLabel("Switch"))
        self.switch_interval = IntervalEditor(s, "switch", 10, 3600)
        interval_row.addWidget(self.switch_interval)
        gl.addLayout(interval_row)
        self.ignore_system_checkbox = bind_checkbox(QCheckBox("Ignore system windows"), s, "switch_ignore_system")
        gl.addWidget(self.ignore_system_checkbox)
        refresh_btn = QPushButton("Refresh Window List")
        refresh_btn.setMaximumWidth(180)
        refresh_btn.clicked.connect(self.refresh_windows_list)
        gl.addWidget(refresh_btn)
        group.setLayout(gl)
        layout.addWidget(group)

        current_group = QGroupBox("Last Switched Window")
        cl = QVBoxLayout()
        self.current_window_label = QLabel("None")
        self.current_window_label.setObjectName("monoBox")
        self.current_window_label.setWordWrap(True)
        cl.addWidget(self.current_window_label)
        current_group.setLayout(cl)
        layout.addWidget(current_group)

        layout.addWidget(_hint("Window switching only happens while WASP is running (Start)."))
        layout.addStretch()
        return tab

    def create_settings_tab(self):
        s = self.settings
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # --- Hotkeys ------------------------------------------------------
        hk_group = QGroupBox("Keyboard shortcuts (work even when the window is hidden)")
        hk = QGridLayout()
        self.hotkey_edits = {}
        for row, key in enumerate(HOTKEY_KEYS):
            hk.addWidget(QLabel(HOTKEY_ACTIONS[key]), row, 0)
            edit = HotkeyEdit()
            edit.set_portable_text(s[key])
            edit.focus_changed.connect(self.hotkeys.set_suspended)
            edit.editingFinished.connect(lambda k=key: self._hotkey_edited(k))
            # The clear button empties the sequence without "finishing" an edit
            edit.keySequenceChanged.connect(
                lambda seq, k=key: self._hotkey_edited(k) if seq.isEmpty() else None)
            hk.addWidget(edit, row, 1)
            self.hotkey_edits[key] = edit
        reset_btn = QPushButton("Reset shortcuts")
        reset_btn.setObjectName("secondaryButton")
        reset_btn.clicked.connect(lambda: s.reset(HOTKEY_KEYS))
        hk.addWidget(reset_btn, len(HOTKEY_KEYS), 1, Qt.AlignmentFlag.AlignRight)
        self.hotkey_status = _hint("")
        hk.addWidget(self.hotkey_status, len(HOTKEY_KEYS) + 1, 0, 1, 2)
        hk.setColumnStretch(1, 1)
        hk_group.setLayout(hk)
        layout.addWidget(hk_group)

        # --- User activity ----------------------------------------------
        ua_group = QGroupBox("When I use the mouse or keyboard while WASP runs")
        ua = QGridLayout()
        self.user_input_combo = bind_combobox(make_combo([
            ("Pause, and resume once I'm idle again", "pause"),
            ("Stop completely", "stop"),
            ("Keep going (ignore me)", "ignore"),
        ]), s, "on_user_input")
        ua.addWidget(self.user_input_combo, 0, 0, 1, 2)
        ua.addWidget(QLabel("Resume after being idle for"), 1, 0)
        self.resume_spin = bind_spinbox(spin(5, 3600), s, "resume_after")
        ua.addWidget(self.resume_spin, 1, 1)
        ua.addWidget(QLabel("Delay after pressing Start"), 2, 0)
        self.delay_spin = bind_spinbox(spin(0, 30), s, "start_delay")
        self.delay_spin.setToolTip("Gives you time to let go of the mouse")
        ua.addWidget(self.delay_spin, 2, 1)
        ua.setColumnStretch(2, 1)
        ua_group.setLayout(ua)
        layout.addWidget(ua_group)
        self.user_input_combo.currentIndexChanged.connect(
            lambda _i: self.resume_spin.setEnabled(self.settings["on_user_input"] == "pause"))
        self.resume_spin.setEnabled(s["on_user_input"] == "pause")

        # --- Window & tray ----------------------------------------------
        wt_group = QGroupBox("Window and tray")
        wt = QGridLayout()
        wt.addWidget(QLabel("Close button (X)"), 0, 0)
        self.close_combo = bind_combobox(make_combo([
            ("Quits WASP completely", "quit"),
            ("Hides WASP to the tray", "tray"),
        ]), s, "close_action")
        wt.addWidget(self.close_combo, 0, 1)
        wt.addWidget(bind_checkbox(QCheckBox("Esc hides the window"), s, "esc_hides"), 1, 0, 1, 2)
        wt.addWidget(bind_checkbox(QCheckBox("Start hidden in the tray"), s, "start_hidden"), 2, 0, 1, 2)
        wt.addWidget(bind_checkbox(QCheckBox("Start activity automatically when WASP opens"), s,
                                   "start_active"), 3, 0, 1, 2)
        wt.addWidget(bind_checkbox(QCheckBox("Show tray notifications"), s, "notifications"), 4, 0, 1, 2)
        wt.setColumnStretch(2, 1)
        wt_group.setLayout(wt)
        layout.addWidget(wt_group)

        reset_all = QPushButton("Reset all settings to defaults")
        reset_all.setObjectName("secondaryButton")
        reset_all.clicked.connect(self._reset_all_settings)
        layout.addWidget(reset_all, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addStretch()
        return tab

    def create_status_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        group = QGroupBox("Activity Log")
        gl = QVBoxLayout()
        self.status_display = QTextEdit()
        self.status_display.setReadOnly(True)
        self.status_display.document().setMaximumBlockCount(1000)
        clear_btn = QPushButton("Clear Log")
        clear_btn.setMaximumWidth(110)
        clear_btn.clicked.connect(self.status_display.clear)
        gl.addWidget(self.status_display)
        gl.addWidget(clear_btn, alignment=Qt.AlignmentFlag.AlignRight)
        group.setLayout(gl)
        layout.addWidget(group)
        return tab

    def create_footer(self, layout):
        frame = QFrame()
        frame.setFrameStyle(QFrame.Shape.StyledPanel)
        fl = QHBoxLayout(frame)
        self.click_counter = QLabel("Clicks: 0")
        self.click_counter.setStyleSheet("color: #3daee9; font-weight: bold;")
        self.key_counter = QLabel("Keys: 0")
        self.key_counter.setStyleSheet("color: #2ecc71; font-weight: bold;")
        self.switch_counter = QLabel("Switches: 0")
        self.switch_counter.setStyleSheet("color: #9b59b6; font-weight: bold;")
        self.runtime_label = QLabel("Active: 00:00:00")
        self.runtime_label.setStyleSheet("color: #888888;")
        fl.addWidget(self.click_counter)
        fl.addStretch()
        fl.addWidget(self.key_counter)
        fl.addStretch()
        fl.addWidget(self.switch_counter)
        fl.addStretch()
        fl.addWidget(self.runtime_label)
        layout.addWidget(frame)

    @staticmethod
    def _link_enabled(checkbox, widgets):
        def update(checked):
            for w in widgets:
                w.setEnabled(checked)
        checkbox.toggled.connect(update)
        update(checkbox.isChecked())

    # ==================================================================
    # Signals
    # ==================================================================
    def connect_signals(self):
        e = self.engine
        e.state_changed.connect(self.on_engine_state)
        e.status.connect(self.update_status)
        e.countdown.connect(self._on_countdown)
        e.clicked.connect(lambda n: self.click_counter.setText(f"Clicks: {n}"))
        e.key_pressed.connect(lambda n: self.key_counter.setText(f"Keys: {n}"))
        e.window_switched.connect(self.update_window_switch)

        self.scheduler.start_triggered.connect(lambda: self.start_activity(source="scheduler"))
        self.scheduler.stop_triggered.connect(lambda: self.stop_activity(source="scheduler"))
        self.scheduler.status_update.connect(self.update_status)
        self.scheduler.state_text.connect(self.scheduler_status.setText)

        self.hotkeys.triggered.connect(self.on_hotkey)
        self.hotkeys.status.connect(self.update_status)

        self.tray.toggle_activity.connect(self.toggle_activity)
        self.tray.toggle_window.connect(self.toggle_window)
        self.tray.quit_requested.connect(self.quit_app)

        self.settings.changed.connect(self.on_setting_changed)
        self._update_switch_summary()

    def on_setting_changed(self, key, value):
        self.engine.update_config(self.settings.snapshot())
        if key in HOTKEY_ACTIONS:
            self.hotkey_edits[key].set_portable_text(value)
            self.apply_hotkeys()
        elif key == "esc_hides":
            self.apply_hotkeys()
        if key.startswith("switch_"):
            self._update_switch_summary()

    def _update_switch_summary(self):
        self.switch_summary.setText(self.switch_interval.describe() + " - more on the Windows tab")

    # ==================================================================
    # Hotkeys
    # ==================================================================
    def apply_hotkeys(self):
        s = self.settings
        self.hotkeys.set_hotkeys({k: s[k] for k in HOTKEY_KEYS})
        parts = [f"{native_hotkey_text(s[key])}: {label}" for key, label in (
            ("hotkey_toggle", "Start/Stop"), ("hotkey_panic", "Panic stop"),
            ("hotkey_window", "Show/Hide")) if s[key]]
        if s["esc_hides"]:
            parts.append("Esc: Hide")
        self.hotkey_hint.setText("  |  ".join(parts))
        self.toggle_button.setToolTip("Start / Stop")
        self._refresh_toggle_button()
        for shortcut, key in self._fallback_shortcuts:
            shortcut.setKey(QKeySequence.fromString(s[key], QKeySequence.SequenceFormat.PortableText))

    def _hotkey_edited(self, key):
        edit = self.hotkey_edits[key]
        text = edit.portable_text()
        error = validate_hotkey(text)
        if error:
            self.hotkey_status.setText("⚠️ " + error)
            edit.set_portable_text(self.settings[key])
            return
        for other in HOTKEY_KEYS:
            if other != key and text and self.settings[other] == text:
                self.settings.set(other, "")
                self.update_status(f"{text} was removed from '{HOTKEY_ACTIONS[other]}'")
        self.settings.set(key, text)
        self.hotkey_status.setText(f"Saved: {HOTKEY_ACTIONS[key]} = {native_hotkey_text(text)}")

    def _enable_fallback_shortcuts(self):
        """If global hotkeys can't work, at least make them work in the window."""
        if self._fallback_shortcuts:
            return
        handlers = {
            "hotkey_toggle": self.toggle_activity,
            "hotkey_panic": self.panic_stop,
            "hotkey_window": self.hide_window,
            "hotkey_quit": self.quit_app,
        }
        for key, handler in handlers.items():
            shortcut = QShortcut(QKeySequence.fromString(
                self.settings[key], QKeySequence.SequenceFormat.PortableText), self)
            shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
            shortcut.activated.connect(handler)
            self._fallback_shortcuts.append((shortcut, key))

    def _check_hotkey_listener(self):
        if self.hotkeys.is_running():
            self.hotkey_status.setText("✅ Global shortcuts are active.")
        else:
            reason = self.hotkeys.error or "the keyboard listener stopped"
            self.hotkey_status.setText(
                f"⚠️ Global shortcuts unavailable ({reason}). They only work while this window "
                "is focused. Tip: bind a system shortcut to 'python main.py --toggle'.")
            self._enable_fallback_shortcuts()

    def on_hotkey(self, action):
        if action == "hotkey_toggle":
            self.toggle_activity(source="hotkey")
        elif action == "hotkey_panic":
            self.panic_stop()
        elif action == "hotkey_window":
            self.toggle_window()
        elif action == "hotkey_quit":
            self.quit_app()

    # ==================================================================
    # Start / stop
    # ==================================================================
    def is_active(self):
        return self.engine.isRunning()

    def start_activity(self, source="button"):
        if self._quitting:
            return
        if self.engine.isRunning():
            if self.engine.state != STOPPED:
                return
            # The thread reported "stopped" but is still unwinding
            self.engine.wait(1000)
        self.engine.update_config(self.settings.snapshot())
        self.engine.start_engine()
        if source == "hotkey" and not self.isVisible():
            self.tray.notify("WASP started", "Activity is running.", 1500)

    def stop_activity(self, source="button"):
        if not self.engine.isRunning():
            return
        if not self.engine.stop_engine(3000):
            self.update_status("⚠️ Activity thread did not stop in time")
        if source == "hotkey" and not self.isVisible():
            self.tray.notify("WASP stopped", "All activity stopped.", 1500)

    def toggle_activity(self, source="button"):
        if isinstance(source, bool):  # QPushButton.clicked passes a bool
            source = "button"
        if self.engine.isRunning():
            self.stop_activity(source)
        else:
            self.start_activity(source)

    def panic_stop(self):
        """Stop everything immediately (mouse, clicks, keys, window switching)."""
        was_running = self.engine.isRunning()
        self.stop_activity(source="panic")
        if was_running:
            self.update_status("⚠️ Panic stop - everything stopped")
            if not self.isVisible():
                self.tray.notify("WASP stopped", "Panic stop - everything stopped.", 1500)

    def on_engine_state(self, state):
        if state == RUNNING:
            text, color = "● Running", "#2ecc71"
        elif state == STARTING:
            text, color = "● Starting...", "#3daee9"
        elif state == PAUSED:
            text, color = "● Paused - you are using the computer", "#f39c12"
        else:
            text, color = "● Stopped", "#888888"
        self.state_label.setText(text)
        self.state_label.setStyleSheet(f"font-size: 10pt; font-weight: bold; color: {color};")
        self._refresh_toggle_button()
        self.setWindowIcon(status_icon(state))
        self.tray.set_state(state, self.windowTitle(),
                            native_hotkey_text(self.settings["hotkey_toggle"]))

    def _refresh_toggle_button(self):
        running = self.engine.isRunning() and self.engine.state != STOPPED
        hint = native_hotkey_text(self.settings["hotkey_toggle"]) if self.settings["hotkey_toggle"] else ""
        suffix = f"   ({hint})" if hint else ""
        self.toggle_button.setText(("⏹ Stop" if running else "▶ Start") + suffix)
        name = "stopButton" if running else "startButton"
        if self.toggle_button.objectName() != name:
            self.toggle_button.setObjectName(name)
            self.toggle_button.style().unpolish(self.toggle_button)
            self.toggle_button.style().polish(self.toggle_button)

    def _on_countdown(self, text):
        if text:
            self.state_label.setText(f"● {text}")
        else:
            self.on_engine_state(self.engine.state)

    def _tick(self):
        if self.engine.state == RUNNING:
            self._active_seconds += 1
            self.runtime_label.setText(f"Active: {format_duration(self._active_seconds)}")

    # ==================================================================
    # Window visibility
    # ==================================================================
    def show_window(self):
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def hide_window(self):
        if self.tray.available:
            self.hide()
            if not self._hide_hint_shown:
                self._hide_hint_shown = True
                self.tray.notify(
                    "WASP is still running",
                    f"Press {native_hotkey_text(self.settings['hotkey_window'])} or click the "
                    "tray icon to show it again.")
        else:
            # No tray on this desktop: never hide completely or the window
            # could not be found again.
            self.showMinimized()

    # Backwards compatible name
    hide_to_tray = hide_window

    def toggle_window(self):
        if self.isVisible() and not self.isMinimized():
            self.hide_window()
        else:
            self.show_window()

    def handle_command(self, command):
        """Commands from another WASP process (see core/single_instance.py)."""
        if command == "show":
            self.show_window()
        elif command == "hide":
            self.hide_window()
        elif command == "toggle-window":
            self.toggle_window()
        elif command == "start":
            self.start_activity(source="hotkey")
        elif command == "stop":
            self.stop_activity(source="hotkey")
        elif command == "toggle":
            self.toggle_activity(source="hotkey")
        elif command == "quit":
            self.quit_app()

    # ==================================================================
    # Misc actions
    # ==================================================================
    def refresh_windows_list(self):
        problem = self.engine.switcher.availability_problem()
        if problem:
            self.update_status(f"Window switch: {problem}")
            return
        windows = self.engine.switcher.get_all_windows()
        self.update_status(f"Found {len(windows)} available windows")
        for title in windows[:15]:
            self.update_status(f"   • {title[:60]}")

    def update_status(self, message):
        timestamp = QTime.currentTime().toString("HH:mm:ss")
        self.status_display.append(f"[{timestamp}] {message}")
        if os.environ.get("WASP_DEBUG"):
            print(f"[{timestamp}] {message}", flush=True)
        bar = self.status_display.verticalScrollBar()
        bar.setValue(bar.maximum())

    def update_window_switch(self, title):
        self.current_window_label.setText(f"📋 {title}")
        self.switch_counter.setText(f"Switches: {self.engine.switches}")

    def _reset_all_settings(self):
        reply = QMessageBox.question(self, "Reset settings",
                                     "Reset every setting (including shortcuts) to its default?")
        if reply == QMessageBox.StandardButton.Yes:
            self.settings.reset(list(DEFAULTS))
            self.update_status("All settings were reset to defaults")

    # ==================================================================
    # Closing / quitting
    # ==================================================================
    def showEvent(self, event):
        super().showEvent(event)
        self.tray.set_window_visible(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.tray.set_window_visible(False)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.settings["esc_hides"]:
            self.hide_window()
            event.accept()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        if (not self._quitting and self.settings["close_action"] == "tray"
                and self.tray.available):
            event.ignore()
            self.hide_window()
            return
        event.accept()
        self.quit_app()

    def quit_app(self):
        """Stop everything and exit the process."""
        if self._quitting:
            return
        self._quitting = True
        self.shutdown()
        self.hide()
        QApplication.quit()

    def shutdown(self):
        """Stop all background work. Safe to call more than once."""
        if self._shut_down:
            return
        self._shut_down = True
        self._quitting = True
        self.scheduler.stop()
        self.tick_timer.stop()
        self.engine.stop_engine(3000)
        self.hotkeys.stop()
        self.settings.save()
        if self.instance is not None:
            self.instance.close()
        self.tray.hide()
