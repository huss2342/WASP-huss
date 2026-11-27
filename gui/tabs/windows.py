from PyQt6.QtWidgets import (QCheckBox, QGroupBox, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout, QWidget)

from gui.tabs.common import hint
from gui.widgets import IntervalEditor, bind_checkbox


def create_window_switcher_tab(win):
    s = win.settings
    tab = QWidget()
    layout = QVBoxLayout(tab)

    group = QGroupBox("Window Switcher Settings")
    gl = QVBoxLayout()
    win.window_switcher_enable = bind_checkbox(QCheckBox("Enable Window Switching"), s, "switch_enabled")
    gl.addWidget(win.window_switcher_enable)
    interval_row = QHBoxLayout()
    interval_row.addWidget(QLabel("Switch"))
    win.switch_interval = IntervalEditor(s, "switch", 10, 3600)
    interval_row.addWidget(win.switch_interval)
    gl.addLayout(interval_row)
    win.ignore_system_checkbox = bind_checkbox(QCheckBox("Ignore system windows"), s, "switch_ignore_system")
    gl.addWidget(win.ignore_system_checkbox)
    refresh_btn = QPushButton("Refresh Window List")
    refresh_btn.setMaximumWidth(180)
    refresh_btn.clicked.connect(win.refresh_windows_list)
    gl.addWidget(refresh_btn)
    group.setLayout(gl)
    layout.addWidget(group)

    current_group = QGroupBox("Last Switched Window")
    cl = QVBoxLayout()
    win.current_window_label = QLabel("None")
    win.current_window_label.setObjectName("monoBox")
    win.current_window_label.setWordWrap(True)
    cl.addWidget(win.current_window_label)
    current_group.setLayout(cl)
    layout.addWidget(current_group)

    layout.addWidget(hint("Window switching only happens while WASP is running (Start)."))
    layout.addStretch()
    return tab
