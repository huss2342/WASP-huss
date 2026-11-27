from PyQt6.QtWidgets import (QCheckBox, QGridLayout, QGroupBox, QLabel,
                             QTimeEdit, QVBoxLayout, QWidget)

from gui.tabs.common import hint
from gui.widgets import bind_checkbox, bind_time


def create_scheduler_tab(win):
    s = win.settings
    tab = QWidget()
    layout = QVBoxLayout(tab)

    group = QGroupBox("Time Schedule")
    g = QGridLayout()
    win.scheduler_checkbox = bind_checkbox(QCheckBox("Enable Scheduler"), s, "schedule_enabled")
    g.addWidget(win.scheduler_checkbox, 0, 0, 1, 2)
    g.addWidget(QLabel("Start:"), 1, 0)
    win.start_time_edit = bind_time(QTimeEdit(), s, "schedule_start")
    g.addWidget(win.start_time_edit, 1, 1)
    g.addWidget(QLabel("End:"), 2, 0)
    win.end_time_edit = bind_time(QTimeEdit(), s, "schedule_end")
    g.addWidget(win.end_time_edit, 2, 1)
    win.weekdays_box = bind_checkbox(QCheckBox("Weekdays only (Mon-Fri)"), s, "schedule_weekdays_only")
    g.addWidget(win.weekdays_box, 3, 0, 1, 2)
    g.setColumnStretch(2, 1)
    group.setLayout(g)
    layout.addWidget(group)

    status_group = QGroupBox("Current Status")
    sl = QVBoxLayout()
    win.scheduler_status = QLabel("Scheduler: Disabled")
    win.scheduler_status.setStyleSheet("font-weight: bold; color: #888888;")
    sl.addWidget(win.scheduler_status)
    status_group.setLayout(sl)
    layout.addWidget(status_group)

    layout.addWidget(hint(
        "Activity starts when the window opens and stops when it closes. Edits apply "
        "immediately. Overnight windows such as 22:00 - 06:00 work too. If you stop "
        "WASP manually during the window it stays stopped until the next window."))
    layout.addStretch()
    return tab
