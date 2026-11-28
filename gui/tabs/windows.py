from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog,
                             QDialogButtonBox, QGroupBox, QHBoxLayout, QLabel,
                             QListWidget, QPushButton, QVBoxLayout, QWidget)

from core.settings import TITLE_SEPARATOR, format_title_list, parse_title_list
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

    layout.addWidget(_create_exclude_group(win))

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


EXCLUDE_KEY = "switch_exclude_titles"


def excluded_titles(win):
    return parse_title_list(win.settings[EXCLUDE_KEY])


def set_excluded_titles(win, titles):
    win.settings.set(EXCLUDE_KEY, format_title_list(titles))


def _open_window_titles(win):
    """Titles WASP could switch to right now, minus the ones already excluded.

    The window list is in z-order, so the first entry is the window the user
    was on most recently (WASP's own window is always filtered out).
    Returns ``None`` (after logging why) when switching isn't available.
    """
    switcher = win.engine.switcher
    problem = switcher.availability_problem()
    if problem:
        win.update_status(f"Window switch: {problem}")
        return None
    excluded = set(excluded_titles(win))
    return [t for t in switcher.get_all_windows() if t not in excluded]


def add_excluded(win, titles):
    skipped = [t for t in titles if TITLE_SEPARATOR in t]
    for title in skipped:
        win.update_status(f"Can't exclude a title containing '{TITLE_SEPARATOR}': {title[:60]}")
    current = excluded_titles(win)
    added = [t for t in titles if t not in skipped and t not in current]
    if added:
        set_excluded_titles(win, current + added)
        for title in added:
            win.update_status(f"Never switching to: {title[:60]}")
    return added


def add_current_window(win):
    titles = _open_window_titles(win)
    if titles is None:
        return
    if not titles:
        win.update_status("No other window found to exclude")
        return
    add_excluded(win, titles[:1])


def pick_windows(parent, titles):
    """Let the user pick some of ``titles``; returns the chosen ones."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Never switch to...")
    dl = QVBoxLayout(dialog)
    dl.addWidget(QLabel("Select the windows WASP should never switch to:"))
    lst = QListWidget()
    lst.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    lst.addItems(titles)
    dl.addWidget(lst)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                               | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    dl.addWidget(buttons)
    dialog.resize(420, 320)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return []
    return [item.text() for item in lst.selectedItems()]


def add_from_list(win):
    titles = _open_window_titles(win)
    if titles is None:
        return
    if not titles:
        win.update_status("No open windows left to exclude")
        return
    add_excluded(win, pick_windows(win, titles))


def remove_selected(win):
    selected = {item.text() for item in win.exclude_list.selectedItems()}
    if selected:
        set_excluded_titles(win, [t for t in excluded_titles(win) if t not in selected])


def _create_exclude_group(win):
    group = QGroupBox("Never switch to these windows")
    gl = QVBoxLayout()
    win.exclude_list = QListWidget()
    win.exclude_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    win.exclude_list.setMaximumHeight(110)
    gl.addWidget(win.exclude_list)

    def reload():
        win.exclude_list.clear()
        win.exclude_list.addItems(excluded_titles(win))

    def on_changed(key, _value):
        if key == EXCLUDE_KEY:
            reload()

    win.settings.changed.connect(on_changed)
    reload()

    row = QHBoxLayout()
    for text, slot in (("Add current window", add_current_window),
                       ("Add from list...", add_from_list),
                       ("Remove selected", remove_selected)):
        btn = QPushButton(text)
        btn.clicked.connect(lambda _checked=False, f=slot: f(win))
        row.addWidget(btn)
    row.addStretch()
    gl.addLayout(row)
    gl.addWidget(hint("Matched by exact window title. 'Add current window' picks "
                      "the top-most open window other than WASP."))
    group.setLayout(gl)
    return group
