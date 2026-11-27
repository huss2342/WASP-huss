from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QGridLayout, QGroupBox, QHBoxLayout,
                             QLabel, QVBoxLayout, QWidget)

from gui.tabs.common import hint
from gui.widgets import (IntervalEditor, bind_checkbox, bind_combobox,
                         bind_spinbox, make_combo, spin)


def create_control_tab(win):
    s = win.settings
    tab = QWidget()
    layout = QVBoxLayout(tab)
    layout.setSpacing(8)

    group = QGroupBox("What to simulate")
    grid = QGridLayout()
    grid.setColumnStretch(1, 1)
    grid.setVerticalSpacing(8)
    row = 0

    # --- Mouse movement -------------------------------------------
    win.move_box = bind_checkbox(QCheckBox("Move mouse"), s, "move_enabled")
    move_opts = QWidget()
    mo = QHBoxLayout(move_opts)
    mo.setContentsMargins(0, 0, 0, 0)
    mo.addWidget(QLabel("Speed"))
    win.speed_spinbox = bind_spinbox(spin(0.1, 5.0, " x", double=True, step=0.1), s, "move_speed")
    mo.addWidget(win.speed_spinbox)
    mo.addWidget(QLabel("Area"))
    win.area_combo = bind_combobox(make_combo([("Whole screen", "screen"),
                                               ("Near the cursor", "nearby")]), s, "move_area")
    mo.addWidget(win.area_combo)
    mo.addStretch()
    grid.addWidget(win.move_box, row, 0)
    grid.addWidget(move_opts, row, 1)
    row += 1

    pause_opts = QWidget()
    po = QHBoxLayout(pause_opts)
    po.setContentsMargins(0, 0, 0, 0)
    po.addWidget(QLabel("Rest between moves"))
    win.pause_min = bind_spinbox(spin(0.0, 60.0, " s", double=True, step=0.5), s, "move_pause_min")
    win.pause_max = bind_spinbox(spin(0.0, 60.0, " s", double=True, step=0.5), s, "move_pause_max")
    win.pause_min.valueChanged.connect(
        lambda v: win.pause_max.setValue(v) if v > win.pause_max.value() else None)
    win.pause_max.valueChanged.connect(
        lambda v: win.pause_min.setValue(v) if v < win.pause_min.value() else None)
    po.addWidget(win.pause_min)
    po.addWidget(QLabel("to"))
    po.addWidget(win.pause_max)
    po.addStretch()
    grid.addWidget(pause_opts, row, 1)
    row += 1
    win._link_enabled(win.move_box, [move_opts, pause_opts])

    # --- Clicking ---------------------------------------------------
    win.click_box = bind_checkbox(QCheckBox("Click"), s, "click_enabled")
    win.click_box.setToolTip("Untick to never click - the mouse will only move")
    win.click_interval = IntervalEditor(s, "click", 1, 3600)
    grid.addWidget(win.click_box, row, 0)
    grid.addWidget(win.click_interval, row, 1)
    row += 1
    win._link_enabled(win.click_box, [win.click_interval])

    # --- Scrolling --------------------------------------------------
    win.scroll_box = bind_checkbox(QCheckBox("Scroll"), s, "scroll_enabled")
    grid.addWidget(win.scroll_box, row, 0)
    grid.addWidget(hint("1-3 wheel notches every few seconds"), row, 1)
    row += 1

    # --- Keyboard ---------------------------------------------------
    win.key_box = bind_checkbox(QCheckBox("Press a key"), s, "keyboard_enabled")
    key_opts = QWidget()
    ko = QVBoxLayout(key_opts)
    ko.setContentsMargins(0, 0, 0, 0)
    key_row = QHBoxLayout()
    key_row.addWidget(QLabel("Key"))
    win.key_combo = bind_combobox(make_combo([("Shift", "shift"), ("Ctrl", "ctrl"),
                                              ("F15 (Windows/macOS)", "f15")]),
                                  s, "keyboard_key")
    key_row.addWidget(win.key_combo)
    key_row.addStretch()
    ko.addLayout(key_row)
    win.key_interval = IntervalEditor(s, "keyboard", 5, 3600)
    ko.addWidget(win.key_interval)
    grid.addWidget(win.key_box, row, 0, Qt.AlignmentFlag.AlignTop)
    grid.addWidget(key_opts, row, 1)
    row += 1
    win._link_enabled(win.key_box, [key_opts])

    # --- Window switching (details on the Windows tab) --------------
    win.switch_box = bind_checkbox(QCheckBox("Switch windows"), s, "switch_enabled")
    win.switch_summary = hint("")
    grid.addWidget(win.switch_box, row, 0)
    grid.addWidget(win.switch_summary, row, 1)
    row += 1

    group.setLayout(grid)
    layout.addWidget(group)
    layout.addWidget(hint(
        "Changes apply immediately, even while running. Everything stops together "
        "when you press Stop or the panic key."))
    layout.addStretch()
    return tab
