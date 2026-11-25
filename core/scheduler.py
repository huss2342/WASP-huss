"""Start/stop activity automatically during your "working hours".

The schedule is read live from Settings, so editing the times takes effect
immediately (previously the times were only read when the checkbox was
ticked). Overnight windows such as 22:00-06:00 are supported.
"""

from datetime import datetime

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from core.timing import in_schedule_window, next_window_start, parse_hhmm


class Scheduler(QObject):
    start_triggered = pyqtSignal()
    stop_triggered = pyqtSignal()
    status_update = pyqtSignal(str)     # log line
    state_text = pyqtSignal(str)        # short description for the UI

    def __init__(self, settings, parent=None, clock=datetime.now):
        super().__init__(parent)
        self.settings = settings
        self.clock = clock
        self._was_inside = None
        self._started_by_us = False
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.check_schedule)
        settings.changed.connect(self._on_setting_changed)

    def start(self):
        """Begin watching (call once at application start)."""
        self._was_inside = None
        if self.settings["schedule_enabled"]:
            self.timer.start()
            self.check_schedule()
        else:
            self.state_text.emit("Scheduler: Disabled")

    def stop(self):
        self.timer.stop()

    def _window(self):
        s = self.settings
        return (parse_hhmm(s["schedule_start"]), parse_hhmm(s["schedule_end"]),
                bool(s["schedule_weekdays_only"]))

    def _on_setting_changed(self, key, value):
        if key == "schedule_enabled":
            if value:
                self.status_update.emit("Scheduler enabled")
                self._was_inside = None
                self.timer.start()
                self.check_schedule()
            else:
                self.timer.stop()
                self._was_inside = None
                self._started_by_us = False
                self.status_update.emit("Scheduler disabled")
                self.state_text.emit("Scheduler: Disabled")
        elif key.startswith("schedule_") and self.settings["schedule_enabled"]:
            self.check_schedule()

    def is_inside_window(self, now=None):
        start, end, weekdays = self._window()
        return in_schedule_window(now or self.clock(), start, end, weekdays)

    def check_schedule(self):
        if not self.settings["schedule_enabled"]:
            return
        now = self.clock()
        start, end, weekdays = self._window()
        inside = in_schedule_window(now, start, end, weekdays)

        if inside and self._was_inside is not True:
            self._started_by_us = True
            self.start_triggered.emit()
            self.status_update.emit(f"Scheduler: started at {now:%H:%M:%S}")
        elif not inside and self._was_inside is True and self._started_by_us:
            self._started_by_us = False
            self.stop_triggered.emit()
            self.status_update.emit(f"Scheduler: stopped at {now:%H:%M:%S}")
        self._was_inside = inside

        if inside:
            self.state_text.emit(f"Scheduler: Active until {end:%H:%M}")
        else:
            nxt = next_window_start(now, start, end, weekdays)
            when = nxt.strftime("%H:%M") if nxt.date() == now.date() else nxt.strftime("%a %H:%M")
            self.state_text.emit(f"Scheduler: Waiting - next start {when}")
