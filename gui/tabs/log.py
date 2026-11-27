from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QGroupBox, QPushButton, QTextEdit, QVBoxLayout,
                             QWidget)


def create_status_tab(win):
    tab = QWidget()
    layout = QVBoxLayout(tab)
    group = QGroupBox("Activity Log")
    gl = QVBoxLayout()
    win.status_display = QTextEdit()
    win.status_display.setReadOnly(True)
    win.status_display.document().setMaximumBlockCount(1000)
    clear_btn = QPushButton("Clear Log")
    clear_btn.setMaximumWidth(110)
    clear_btn.clicked.connect(win.status_display.clear)
    gl.addWidget(win.status_display)
    gl.addWidget(clear_btn, alignment=Qt.AlignmentFlag.AlignRight)
    group.setLayout(gl)
    layout.addWidget(group)
    return tab
