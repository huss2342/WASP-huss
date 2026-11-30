"""Persistent application settings.

All options live in one place so the window, the tray menu, the hotkeys and
the activity engine always agree with each other. Values are saved to disk
(QSettings) so your choices survive a restart.
"""

import json

from PyQt6.QtCore import QObject, QSettings, QTimer, pyqtSignal

DEFAULTS = {
    # --- Mouse movement -------------------------------------------------
    "move_enabled": True,
    "move_speed": 1.0,               # 0.1x - 5.0x
    "move_area": "screen",           # "screen" | "nearby"
    "move_pause_min": 0.5,           # idle time between two movements
    "move_pause_max": 2.5,
    # --- Clicking -----------------------------------------------------
    "click_enabled": True,
    "click_random": False,
    "click_fixed": 5,
    "click_min": 1,
    "click_max": 10,
    # --- Scrolling ----------------------------------------------------
    "scroll_enabled": True,
    # --- Keyboard -----------------------------------------------------
    "keyboard_enabled": False,
    "keyboard_key": "shift",
    "keyboard_random": True,
    "keyboard_fixed": 30,
    "keyboard_min": 20,
    "keyboard_max": 60,
    # --- Window switching ----------------------------------------------
    "switch_enabled": False,
    "switch_random": True,
    "switch_fixed": 60,
    "switch_min": 30,
    "switch_max": 120,
    "switch_ignore_system": True,
    "switch_exclude_titles": "",     # "|"-separated titles never switched to
    # --- Scheduler ----------------------------------------------------
    "schedule_enabled": False,
    "schedule_start": "09:00",
    "schedule_end": "17:00",
    "schedule_weekdays_only": False,
    # --- Behaviour ------------------------------------------------------
    "on_user_input": "pause",        # "pause" | "stop" | "ignore"
    "resume_after": 30,              # seconds of inactivity before resuming
    "auto_start_idle": True,         # also start from a full stop after that idle wait
    "env_pause": True,               # hold paused while locked / fullscreen app in front
    "start_delay": 3,                # seconds before activity begins
    "log_to_file": True,             # append status lines to wasp.log
    "close_action": "quit",          # "quit" | "tray"
    "esc_hides": True,
    "start_hidden": False,
    "start_active": False,
    "autostart": False,
    "notifications": True,
    # --- Global hotkeys (Qt portable text, "" = disabled) ----------------
    "hotkey_toggle": "Ctrl+Alt+S",
    "hotkey_panic": "F9",
    "hotkey_window": "Ctrl+Alt+H",
    "hotkey_pause": "Ctrl+Alt+P",
    "hotkey_quit": "Ctrl+Alt+Q",
}

HOTKEY_ACTIONS = {
    "hotkey_toggle": "Start / Stop",
    "hotkey_panic": "Panic stop (stop everything)",
    "hotkey_window": "Show / Hide window",
    "hotkey_pause": "Pause / Resume",
    "hotkey_quit": "Quit WASP completely",
}


TITLE_SEPARATOR = "|"


def parse_title_list(text):
    """Split a ``"|"``-separated title list; strip blanks, drop empties/dupes."""
    titles = []
    for part in str(text or "").split(TITLE_SEPARATOR):
        part = part.strip()
        if part and part not in titles:
            titles.append(part)
    return titles


def format_title_list(titles):
    """Inverse of :func:`parse_title_list`.

    Titles containing the separator can't be stored and are skipped.
    """
    return TITLE_SEPARATOR.join(
        t.strip() for t in titles
        if t and t.strip() and TITLE_SEPARATOR not in t)


_TRUE_STRINGS = {"true", "1", "yes"}
_FALSE_STRINGS = {"false", "0", "no", ""}


def _to_bool(key, value):
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        if value in (0, 1):
            return bool(value)
    elif isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUE_STRINGS:
            return True
        if text in _FALSE_STRINGS:
            return False
    raise ValueError(f"Setting {key!r} expects a boolean, got {value!r}")


def _to_number(key, kind, value):
    # bool is an int subclass; True/False for a numeric setting is a bug,
    # not a value we should quietly turn into 1/0.
    if isinstance(value, bool):
        raise ValueError(f"Setting {key!r} expects {kind.__name__}, got {value!r}")
    try:
        if kind is int and not isinstance(value, int):
            number = float(value)
            if not number.is_integer():
                raise ValueError("not a whole number")
            return int(number)
        return kind(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"Setting {key!r} expects {kind.__name__}, got {value!r}") from exc


def coerce(key, value):
    """Convert ``value`` to the type of ``DEFAULTS[key]`` or raise ValueError.

    A plain ``bool(value)`` cast would turn the string "false" (as stored by
    QSettings/the registry) into True, so booleans are parsed explicitly.
    """
    kind = type(DEFAULTS[key])
    if kind is bool:
        return _to_bool(key, value)
    if kind in (int, float):
        return _to_number(key, kind, value)
    return kind(value)


class Settings(QObject):
    """Typed key/value store with change notifications and auto-save."""

    changed = pyqtSignal(str, object)

    def __init__(self, store=None, parent=None):
        super().__init__(parent)
        # A fixed name is used on purpose: main.py randomises the Qt
        # application/organisation names for stealth, which would otherwise
        # make QSettings write to a different place on every launch.
        self._store = store if store is not None else QSettings("WASP", "WASP")
        self._values = {}
        for key, default in DEFAULTS.items():
            self._values[key] = self._read(key, default)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self.save)

    def _read(self, key, default):
        try:
            value = self._store.value(key, default, type=type(default))
        except (TypeError, ValueError):
            value = default
        return default if value is None else value

    def get(self, key):
        return self._values[key]

    def __getitem__(self, key):
        return self._values[key]

    def snapshot(self):
        """Return a copy of all values (safe to hand to another thread)."""
        return dict(self._values)

    def set(self, key, value):
        if key not in DEFAULTS:
            raise KeyError(key)
        value = coerce(key, value)
        if self._values.get(key) == value:
            return
        self._values[key] = value
        self.changed.emit(key, value)
        self._save_timer.start()

    def reset(self, keys=None):
        for key in keys or DEFAULTS:
            self.set(key, DEFAULTS[key])

    def save(self):
        self._save_timer.stop()
        for key, value in self._values.items():
            self._store.setValue(key, value)
        self._store.sync()

    # --- Profiles (export / import) ---------------------------------------

    def export_profile(self, path):
        """Write every setting to ``path`` as a JSON object ``{key: value}``."""
        data = {key: self._values[key] for key in DEFAULTS}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")

    def import_profile(self, path):
        """Load settings from a JSON profile written by :meth:`export_profile`.

        Unknown keys are ignored (profiles from newer/older versions still
        load). Values that fail coercion are skipped and reported instead of
        aborting the whole import. Returns ``(applied_count, skipped_keys)``.
        Raises OSError / ValueError if the file can't be read or isn't a JSON
        object.
        """
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("Settings profile must be a JSON object")
        applied = 0
        skipped = []
        for key, value in data.items():
            if key not in DEFAULTS:
                continue
            # str() would happily accept these for text settings; they are
            # never valid profile values.
            if value is None or isinstance(value, (list, dict)):
                skipped.append(key)
                continue
            try:
                self.set(key, value)
            except (TypeError, ValueError):
                skipped.append(key)
                continue
            applied += 1
        return applied, skipped
