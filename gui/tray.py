"""System tray icon with a status-coloured icon and quick controls."""

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap, QPolygonF
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from core.engine import PAUSED, RUNNING, STARTING, STOPPED

STATE_COLORS = {
    RUNNING: "#2ecc71",
    STARTING: "#3daee9",
    PAUSED: "#f39c12",
    STOPPED: "#7f8c8d",
}

STATE_LABELS = {
    RUNNING: "Running",
    STARTING: "Starting...",
    PAUSED: "Paused (you are active)",
    STOPPED: "Stopped",
}
# Shown instead of STATE_LABELS[PAUSED] when the user paused on purpose.
USER_PAUSED_LABEL = "Paused (on hold)"

# (label, settings key) for the quick toggles in the tray menu
ACTIVITY_TOGGLES = [
    ("Move mouse", "move_enabled"),
    ("Click", "click_enabled"),
    ("Scroll", "scroll_enabled"),
    ("Press keys", "keyboard_enabled"),
    ("Switch windows", "switch_enabled"),
]

_icon_cache = {}


def status_icon(state, size=64):
    """Draw a round icon: green play (running), amber pause, grey stop."""
    if (state, size) in _icon_cache:
        return _icon_cache[(state, size)]
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = QColor(STATE_COLORS.get(state, STATE_COLORS[STOPPED]))
    painter.setPen(color.darker(140))
    painter.setBrush(color)
    m = size * 0.06
    painter.drawEllipse(QRectF(m, m, size - 2 * m, size - 2 * m))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("white"))
    s = size
    if state in (RUNNING, STARTING):
        painter.drawPolygon(QPolygonF([QPointF(s * 0.40, s * 0.30),
                                       QPointF(s * 0.40, s * 0.70),
                                       QPointF(s * 0.72, s * 0.50)]))
    elif state == PAUSED:
        painter.drawRect(QRectF(s * 0.34, s * 0.30, s * 0.11, s * 0.40))
        painter.drawRect(QRectF(s * 0.55, s * 0.30, s * 0.11, s * 0.40))
    else:
        painter.drawRect(QRectF(s * 0.34, s * 0.34, s * 0.32, s * 0.32))
    painter.end()
    icon = QIcon(pixmap)
    _icon_cache[(state, size)] = icon
    return icon


class TrayController(QObject):
    toggle_activity = pyqtSignal()
    toggle_pause = pyqtSignal()
    toggle_window = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.available = QSystemTrayIcon.isSystemTrayAvailable()
        self.tray = None
        self._state = STOPPED
        if not self.available:
            return

        self.tray = QSystemTrayIcon(status_icon(STOPPED), parent)
        menu = QMenu()

        self.status_action = QAction("Stopped", menu)
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        menu.addSeparator()

        self.toggle_action = QAction("Start", menu)
        self.toggle_action.triggered.connect(self.toggle_activity.emit)
        menu.addAction(self.toggle_action)

        # Pause / Resume: only meaningful while the engine is armed.
        self.pause_action = QAction("Pause", menu)
        self.pause_action.triggered.connect(self.toggle_pause.emit)
        self.pause_action.setVisible(False)
        menu.addAction(self.pause_action)

        activities = menu.addMenu("Activities")
        self.activity_actions = {}
        for label, key in ACTIVITY_TOGGLES:
            action = QAction(label, activities)
            action.setCheckable(True)
            action.setChecked(bool(settings[key]))
            action.toggled.connect(lambda checked, k=key: settings.set(k, checked))
            activities.addAction(action)
            self.activity_actions[key] = action
        settings.changed.connect(self._on_setting_changed)

        menu.addSeparator()
        self.window_action = QAction("Show window", menu)
        self.window_action.triggered.connect(self.toggle_window.emit)
        menu.addAction(self.window_action)

        menu.addSeparator()
        quit_action = QAction("Quit WASP", menu)
        quit_action.triggered.connect(self.quit_requested.emit)
        menu.addAction(quit_action)

        self._menu = menu  # keep a reference
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.show()

    # ------------------------------------------------------------------
    def _on_setting_changed(self, key, value):
        action = self.activity_actions.get(key)
        if action is not None and action.isChecked() != bool(value):
            action.setChecked(bool(value))

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_window.emit()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self.toggle_activity.emit()

    def set_state(self, state, title, toggle_hint="", user_paused=False, pause_hint=""):
        self._state = state
        if not self.tray:
            return
        self.tray.setIcon(status_icon(state))
        if user_paused and state == PAUSED:
            label = USER_PAUSED_LABEL
        else:
            label = STATE_LABELS.get(state, state)
        self.tray.setToolTip(f"{title} - {label}")
        self.status_action.setText(f"Status: {label}")
        verb = "Start" if state == STOPPED else "Stop"
        self.toggle_action.setText(f"{verb}\t{toggle_hint}" if toggle_hint else verb)
        pause_verb = "Resume" if user_paused else "Pause"
        self.pause_action.setText(f"{pause_verb}\t{pause_hint}" if pause_hint else pause_verb)
        self.pause_action.setVisible(state in (RUNNING, PAUSED))

    def set_window_visible(self, visible):
        if self.tray:
            self.window_action.setText("Hide window" if visible else "Show window")

    def notify(self, title, message, msecs=3000):
        if self.tray and self.settings["notifications"] and self.tray.supportsMessages():
            self.tray.showMessage(title, message, status_icon(self._state), msecs)

    def hide(self):
        if self.tray:
            self.tray.hide()
