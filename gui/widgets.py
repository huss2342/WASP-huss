"""Small reusable widgets and helpers that keep the UI in sync with Settings."""

from PyQt6.QtCore import QTime, pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout,
                             QKeySequenceEdit, QLabel, QSpinBox, QWidget)

from core.hotkeys import parse_hotkey


# ----------------------------------------------------------------------
# Two-way bindings between widgets and Settings
# ----------------------------------------------------------------------
def _sync_from_settings(settings, key, apply):
    def on_changed(changed_key, value):
        if changed_key == key:
            apply(value)
    settings.changed.connect(on_changed)


def bind_checkbox(checkbox, settings, key):
    checkbox.setChecked(bool(settings[key]))
    checkbox.toggled.connect(lambda v: settings.set(key, v))
    _sync_from_settings(settings, key, lambda v: checkbox.setChecked(bool(v)))
    return checkbox


def bind_spinbox(spinbox, settings, key):
    spinbox.setValue(settings[key])
    spinbox.valueChanged.connect(lambda v: settings.set(key, v))
    _sync_from_settings(settings, key, spinbox.setValue)
    return spinbox


def bind_combobox(combo, settings, key):
    """Combo items must carry the setting value as item data."""
    def select(value):
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)
    select(settings[key])
    combo.currentIndexChanged.connect(lambda _i: settings.set(key, combo.currentData()))
    _sync_from_settings(settings, key, select)
    return combo


def bind_time(edit, settings, key):
    edit.setDisplayFormat("HH:mm")
    edit.setTime(QTime.fromString(settings[key], "HH:mm"))
    edit.timeChanged.connect(lambda t: settings.set(key, t.toString("HH:mm")))
    _sync_from_settings(settings, key, lambda v: edit.setTime(QTime.fromString(v, "HH:mm")))
    return edit


def link_min_max(min_box, max_box):
    """Keep two spinboxes ordered while the user edits either."""
    min_box.valueChanged.connect(
        lambda v: max_box.setValue(v) if v > max_box.value() else None)
    max_box.valueChanged.connect(
        lambda v: min_box.setValue(v) if v < min_box.value() else None)


def make_combo(items):
    """``items``: list of (label, data)."""
    combo = QComboBox()
    for label, data in items:
        combo.addItem(label, data)
    return combo


def spin(minimum, maximum, suffix=" s", double=False, step=None):
    box = QDoubleSpinBox() if double else QSpinBox()
    box.setRange(minimum, maximum)
    if step is not None:
        box.setSingleStep(step)
    box.setSuffix(suffix)
    return box


# ----------------------------------------------------------------------
# Interval editor: [ ] Random   every [5] s   /   [1] - [10] s
# ----------------------------------------------------------------------
class IntervalEditor(QWidget):
    """Edits ``<prefix>_random``, ``_fixed``, ``_min`` and ``_max``."""

    def __init__(self, settings, prefix, minimum, maximum, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.prefix = prefix
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.random_box = bind_checkbox(QCheckBox("Random"), settings, f"{prefix}_random")
        self.random_box.setToolTip("Pick a new random interval between min and max after every event")

        self.every_label = QLabel("every")
        self.fixed = bind_spinbox(spin(minimum, maximum), settings, f"{prefix}_fixed")

        self.min_box = bind_spinbox(spin(minimum, maximum), settings, f"{prefix}_min")
        self.dash = QLabel("to")
        self.max_box = bind_spinbox(spin(minimum, maximum), settings, f"{prefix}_max")

        # Keep min <= max while the user edits
        link_min_max(self.min_box, self.max_box)

        for w in (self.random_box, self.every_label, self.fixed,
                  self.min_box, self.dash, self.max_box):
            layout.addWidget(w)
        layout.addStretch()

        self.random_box.toggled.connect(self._update_mode)
        self._update_mode(self.random_box.isChecked())

    def _update_mode(self, is_random):
        self.fixed.setVisible(not is_random)
        self.min_box.setVisible(is_random)
        self.dash.setVisible(is_random)
        self.max_box.setVisible(is_random)
        self.every_label.setText("between" if is_random else "every")

    def describe(self):
        s = self.settings
        p = self.prefix
        if s[f"{p}_random"]:
            return f"every {s[f'{p}_min']}-{s[f'{p}_max']} s (random)"
        return f"every {s[f'{p}_fixed']} s"


# ----------------------------------------------------------------------
# Hotkey recorder
# ----------------------------------------------------------------------
def validate_hotkey(text):
    """Return an error message, or None if the hotkey is usable globally."""
    if not text:
        return None
    parsed = parse_hotkey(text)
    if parsed is None:
        return f"'{text}' is not supported. Use F1-F24 or a combination like Ctrl+Alt+Letter."
    mods, key = parsed
    standalone_ok = (key.startswith("f") and key[1:].isdigit()) or key in (
        "pause", "scroll_lock", "print_screen", "insert")
    if not mods and not standalone_ok:
        return f"'{text}' would trigger while typing. Add Ctrl/Alt or use an F-key."
    if mods == {"shift"} and not standalone_ok:
        return f"'{text}' would trigger while typing capitals. Add Ctrl or Alt."
    return None


class HotkeyEdit(QKeySequenceEdit):
    """QKeySequenceEdit limited to one key combination.

    Emits ``focus_changed(True)`` while recording so global hotkeys can be
    suspended (otherwise pressing Ctrl+Alt+H to record it would hide the
    window).
    """

    focus_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        if hasattr(self, "setMaximumSequenceLength"):
            self.setMaximumSequenceLength(1)
        if hasattr(self, "setClearButtonEnabled"):
            self.setClearButtonEnabled(True)

    def portable_text(self):
        seq = self.keySequence()
        if seq.isEmpty():
            return ""
        return QKeySequence(seq[0]).toString(QKeySequence.SequenceFormat.PortableText)

    def set_portable_text(self, text):
        self.setKeySequence(QKeySequence.fromString(text, QKeySequence.SequenceFormat.PortableText))

    def focusInEvent(self, event):
        self.focus_changed.emit(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.focus_changed.emit(False)
        super().focusOutEvent(event)


def native_hotkey_text(text):
    """Pretty, platform-native version of a portable hotkey string."""
    if not text:
        return "not set"
    return QKeySequence.fromString(text, QKeySequence.SequenceFormat.PortableText).toString(
        QKeySequence.SequenceFormat.NativeText)
