import math
import os
import random
import time

from PyQt6.QtCore import QSettings, Qt, QTime, QTimer
from PyQt6.QtGui import QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel,
                             QMainWindow, QMessageBox, QPushButton,
                             QTabWidget, QVBoxLayout, QWidget, QScrollArea)

from core.engine import PAUSED, RUNNING, STARTING, STOPPED, ActivityEngine
from core.hotkeys import HotkeyManager
from core.scheduler import Scheduler
from core.settings import DEFAULTS, HOTKEY_ACTIONS
from core.stealth import DISGUISE_TITLES
from core.timing import format_duration
from gui.about_tab import AboutTab
from gui.tabs import control, log, schedule, settings_tab, windows
from gui.tabs.settings_tab import HOTKEY_KEYS
from gui.tray import TrayController, status_icon
from gui.widgets import native_hotkey_text, validate_hotkey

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

STATS_KEYS = ("clicks", "keys", "switches", "active_seconds")
STATS_SAVE_EVERY = 60  # seconds between periodic counter saves


def _open_stats_store():
    """Store for the lifetime activity counters (``stats/`` keys).

    Fixed names on purpose: main.py randomises the Qt application and
    organisation names for stealth (see core/settings.py), which would
    otherwise move the counters to a new place on every launch.
    """
    return QSettings("WASP", "WASP")


def _read_count(store, key):
    try:
        return max(0, int(store.value(key, 0) or 0))
    except (TypeError, ValueError):
        return 0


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

        self.setWindowTitle(random.choice(DISGUISE_TITLES))
        self.setWindowIcon(status_icon(STOPPED))
        self.setMinimumSize(600, 640)
        self.resize(620, 700)

        # --- Core components -------------------------------------------
        self.engine = ActivityEngine(settings.snapshot())
        self.engine.switcher.exclude_titles.add(self.windowTitle())
        self.hotkeys = HotkeyManager()
        self.hotkeys.on_user_input = self.engine.note_user_input
        self.hotkeys.on_mouse_move = self.engine.note_mouse_move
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

        # Auto-start from a full stop once the user has been idle long enough
        self._auto_start_armed = True
        self._listener_check_ticks = 0
        self._last_activity = time.monotonic()
        self._last_pos = None
        self._auto_start_timer = QTimer(self, interval=1000)
        self._auto_start_timer.timeout.connect(self._poll_auto_start)
        self._auto_start_timer.start()

        # One-second UI tick (runtime counter)
        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self._tick)
        self.tick_timer.start(1000)

        if instance is not None:
            instance.command_received.connect(self.handle_command)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

        # Lifetime activity counters: the engine counts from 0 every launch,
        # the footer shows the persisted baseline plus the engine's count.
        self._stats = _open_stats_store()
        self._stats_base = {k: _read_count(self._stats, f"stats/{k}") for k in STATS_KEYS}
        self._active_seconds = self._stats_base["active_seconds"]
        self._stats_saved = dict(self._stats_base)
        self._ticks_since_save = 0
        self._refresh_counters()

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

    # Tab builders live in gui/tabs/; these wrappers keep the public API.
    def create_control_tab(self):
        return control.create_control_tab(self)

    def create_scheduler_tab(self):
        return schedule.create_scheduler_tab(self)

    def create_window_switcher_tab(self):
        return windows.create_window_switcher_tab(self)

    def create_settings_tab(self):
        return settings_tab.create_settings_tab(self)

    def create_status_tab(self):
        return log.create_status_tab(self)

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
        e.clicked.connect(lambda n: self.click_counter.setText(
            f"Clicks: {self._stats_base['clicks'] + n}"))
        e.key_pressed.connect(lambda n: self.key_counter.setText(
            f"Keys: {self._stats_base['keys'] + n}"))
        e.window_switched.connect(self.update_window_switch)

        self.scheduler.start_triggered.connect(lambda: self.start_activity(source="scheduler"))
        self.scheduler.stop_triggered.connect(lambda: self.stop_activity(source="scheduler"))
        self.scheduler.status_update.connect(self.update_status)
        self.scheduler.state_text.connect(self.scheduler_status.setText)

        self.hotkeys.triggered.connect(self.on_hotkey)
        self.hotkeys.status.connect(self.update_status)

        self.tray.toggle_activity.connect(self.toggle_activity)
        self.tray.toggle_pause.connect(self.pause_toggle)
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
        elif key == "auto_start_idle" and value:
            self._auto_start_armed = True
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
            ("hotkey_toggle", "Start/Stop"), ("hotkey_pause", "Pause/Resume"),
            ("hotkey_panic", "Panic stop"), ("hotkey_window", "Show/Hide")) if s[key]]
        if s["esc_hides"]:
            parts.append("Esc: Hide")
        self.hotkey_hint.setText("  |  ".join(parts))
        self.toggle_button.setToolTip("Start / Stop")
        self._refresh_toggle_button()
        self._refresh_tray()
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
            "hotkey_pause": self.pause_toggle,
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
        elif action == "hotkey_pause":
            self.pause_toggle(source="hotkey")
        elif action == "hotkey_panic":
            self.panic_stop()
        elif action == "hotkey_window":
            self.toggle_window()
        elif action == "hotkey_quit":
            self.quit_app()

    # ==================================================================
    # Start / stop
    # ==================================================================
    def _poll_auto_start(self):
        now = time.monotonic()
        if not self.settings["auto_start_idle"] or self.engine.state != STOPPED:
            self._last_activity = now
            self._last_pos = None
            return
        if not self._auto_start_armed:
            self._last_activity = now
            return
        if not self.hotkeys.is_running():
            # Without the global listener we cannot see the user typing:
            # never auto-start blind.
            self._last_activity = now
            return
        if self.settings["schedule_enabled"] and not self.scheduler.is_inside_window():
            self._last_activity = now
            return
        if self.engine.idle_seconds() < 1:
            self._last_activity = now
        try:
            pos = self.engine._position()
        except (Exception, SystemExit):  # pyautogui import can sys.exit()
            pos = None
        if pos is not None:
            if self._last_pos is None:
                self._last_pos = pos
            elif math.hypot(pos[0] - self._last_pos[0], pos[1] - self._last_pos[1]) > 2:
                self._last_pos = pos
                self._last_activity = now
        if now - self._last_activity >= float(self.settings["resume_after"]):
            self._last_activity = now
            self.start_activity(source="idle")
            self.update_status("Auto-started - you have been idle")

    def start_activity(self, source="button"):
        if self._quitting:
            return
        self._auto_start_armed = True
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
        if source in ("button", "hotkey", "panic"):
            # An explicit stop disarms auto-start until the next manual start
            self._auto_start_armed = False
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

    def pause_toggle(self, source="button"):
        """Pause activity (engine stays armed) or resume it."""
        if isinstance(source, bool):  # QAction.triggered may pass a bool
            source = "button"
        if not self.engine.isRunning() or self.engine.state not in (RUNNING, PAUSED):
            self.update_status("Nothing to pause - activity is not running")
            return
        if not self.engine.toggle_pause():
            return
        paused = self.engine.user_paused
        # The engine thread reports the state change shortly; show it now.
        self.on_engine_state(PAUSED if paused else RUNNING)
        if source == "hotkey" and not self.isVisible():
            if paused:
                self.tray.notify("WASP paused", "Activity on hold.", 1500)
            else:
                self.tray.notify("WASP resumed", "Activity is running.", 1500)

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
        elif state == PAUSED and self.engine.user_paused:
            hint = native_hotkey_text(self.settings["hotkey_pause"]) if self.settings["hotkey_pause"] else ""
            text = "● Paused - on hold" + (f" (press {hint} to resume)" if hint else "")
            color = "#f39c12"
        elif state == PAUSED:
            text, color = "● Paused - you are using the computer", "#f39c12"
        else:
            text, color = "● Stopped", "#888888"
        self.state_label.setText(text)
        self.state_label.setStyleSheet(f"font-size: 10pt; font-weight: bold; color: {color};")
        self._refresh_toggle_button()
        self.setWindowIcon(status_icon(state))
        self._refresh_tray(state)

    def _refresh_tray(self, state=None):
        s = self.settings
        self.tray.set_state(state or self.engine.state, self.windowTitle(),
                            native_hotkey_text(s["hotkey_toggle"]),
                            user_paused=self.engine.user_paused,
                            pause_hint=native_hotkey_text(s["hotkey_pause"]) if s["hotkey_pause"] else "")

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
        self._listener_check_ticks += 1
        if self._listener_check_ticks >= 5:
            self._listener_check_ticks = 0
            self._check_hotkey_listener()
        self._ticks_since_save += 1
        if self._ticks_since_save >= STATS_SAVE_EVERY:
            self.save_counters()

    def _counter_totals(self):
        base = self._stats_base
        return {
            "clicks": base["clicks"] + self.engine.clicks,
            "keys": base["keys"] + self.engine.keys,
            "switches": base["switches"] + self.engine.switches,
            "active_seconds": self._active_seconds,
        }

    def _refresh_counters(self):
        t = self._counter_totals()
        self.click_counter.setText(f"Clicks: {t['clicks']}")
        self.key_counter.setText(f"Keys: {t['keys']}")
        self.switch_counter.setText(f"Switches: {t['switches']}")
        self.runtime_label.setText(f"Active: {format_duration(t['active_seconds'])}")

    def save_counters(self):
        """Persist the lifetime counters so they survive a restart."""
        self._ticks_since_save = 0
        totals = self._counter_totals()
        if totals == self._stats_saved:
            return  # nothing new: skip the disk/registry write
        for key, value in totals.items():
            self._stats.setValue(f"stats/{key}", value)
        self._stats.sync()
        self._stats_saved = totals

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
                key = self.settings["hotkey_window"]
                hint = (f"Press {native_hotkey_text(key)} or click the tray icon to show it again."
                        if key else "Click the tray icon to show it again.")
                self.tray.notify("WASP is still running", hint)
        else:
            # No tray on this desktop: never hide completely or the window
            # could not be found again.
            self.showMinimized()

    # Backwards compatible name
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
        if self.settings["log_to_file"]:
            file_log = getattr(self, "_file_log", None)
            if file_log is None:
                from core.logfile import FileLog, default_path
                # Keep the log beside whatever settings store is in use
                # (tests pass a temp INI, so they never touch the real log).
                store = getattr(self.settings, "_store", None)
                file_log = self._file_log = FileLog(default_path(store))
            file_log.write(message)
        bar = self.status_display.verticalScrollBar()
        bar.setValue(bar.maximum())

    def update_window_switch(self, title):
        self.current_window_label.setText(f"📋 {title}")
        self.switch_counter.setText(
            f"Switches: {self._stats_base['switches'] + self.engine.switches}")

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
        self._auto_start_timer.stop()
        self.about_tab.stop_checker()
        self.engine.stop_engine(3000)
        self.save_counters()
        self.hotkeys.stop()
        self.settings.save()
        if self.instance is not None:
            self.instance.close()
        self.tray.hide()
        file_log = getattr(self, "_file_log", None)
        if file_log is not None:
            file_log.close()
