"""Scheduler: automatic start/stop driven by an injected fake clock."""

import os
from datetime import datetime, timedelta

import pytest
from PyQt6.QtCore import QSettings

from core.scheduler import Scheduler
from core.settings import Settings

MONDAY = datetime(2026, 11, 23)     # a Monday
FRIDAY = datetime(2026, 11, 27)
SATURDAY = datetime(2026, 11, 28)


class FakeClock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now

    def set(self, day, hhmm):
        h, m = map(int, hhmm.split(":"))
        self.now = day.replace(hour=h, minute=m, second=0, microsecond=0)

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class Recorder:
    """Collects every signal the scheduler emits, in order."""

    def __init__(self, sched):
        self.events = []
        self.states = []
        self.logs = []
        sched.start_triggered.connect(lambda: self.events.append("start"))
        sched.stop_triggered.connect(lambda: self.events.append("stop"))
        sched.state_text.connect(self.states.append)
        sched.status_update.connect(self.logs.append)


@pytest.fixture
def settings(tmp_path):
    store = QSettings(os.path.join(tmp_path, "sched.ini"), QSettings.Format.IniFormat)
    s = Settings(store)
    yield s
    s._save_timer.stop()


def make(settings, now, start="09:00", end="17:00", weekdays_only=False, enabled=True):
    settings.set("schedule_start", start)
    settings.set("schedule_end", end)
    settings.set("schedule_weekdays_only", weekdays_only)
    settings.set("schedule_enabled", enabled)
    clock = FakeClock(now)
    sched = Scheduler(settings, clock=clock)
    rec = Recorder(sched)
    return sched, clock, rec


def test_disabled_does_nothing(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=10), enabled=False)
    sched.start()
    assert not sched.timer.isActive()
    assert rec.events == []
    assert rec.states[-1] == "Scheduler: Disabled"
    sched.check_schedule()
    assert rec.events == []


def test_starts_at_window_open(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=8, minute=59))
    sched.start()
    assert sched.timer.isActive()
    assert rec.events == []
    assert rec.states[-1] == "Scheduler: Waiting - next start 09:00"

    clock.set(MONDAY, "09:00")
    sched.check_schedule()
    assert rec.events == ["start"]
    assert rec.states[-1] == "Scheduler: Active until 17:00"
    assert any("started at 09:00:00" in line for line in rec.logs)
    sched.stop()
    assert not sched.timer.isActive()


def test_starts_immediately_when_launched_inside_window(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=12))
    sched.start()
    assert rec.events == ["start"]


def test_stops_at_window_close(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=16, minute=59))
    sched.start()
    assert rec.events == ["start"]
    clock.set(MONDAY, "17:00")
    sched.check_schedule()
    assert rec.events == ["start", "stop"]
    assert any("stopped at 17:00:00" in line for line in rec.logs)
    # Next window is tomorrow: shown with the weekday name
    assert rec.states[-1] == "Scheduler: Waiting - next start Tue 09:00"


def test_repeated_checks_emit_once(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=8))
    sched.start()
    for _ in range(5):
        clock.advance(minutes=30)       # 08:30 ... 10:30
        sched.check_schedule()
    assert rec.events == ["start"]


def test_manual_stop_stays_stopped_until_next_window(settings):
    """After the scheduler starts, a manual stop is respected: the scheduler
    only fires on transitions, so it does not restart inside the same window,
    still sends its stop at window close (it started this run), and starts
    again when the next window opens."""
    sched, clock, rec = make(settings, MONDAY.replace(hour=8, minute=59))
    sched.start()
    clock.set(MONDAY, "09:00")
    sched.check_schedule()
    assert rec.events == ["start"]
    assert sched._started_by_us is True

    # User stops activity manually (outside the scheduler) at 10:00; the
    # scheduler keeps ticking through the rest of the window.
    for hhmm in ("10:00", "12:00", "16:59"):
        clock.set(MONDAY, hhmm)
        sched.check_schedule()
    assert rec.events == ["start"], "must not restart inside the same window"

    clock.set(MONDAY, "17:00")
    sched.check_schedule()
    assert rec.events == ["start", "stop"]
    assert sched._started_by_us is False

    # Outside the window: nothing more happens
    clock.set(MONDAY, "23:00")
    sched.check_schedule()
    assert rec.events == ["start", "stop"]

    # Next day's window opens: start again
    clock.set(MONDAY + timedelta(days=1), "09:00")
    sched.check_schedule()
    assert rec.events == ["start", "stop", "start"]


def test_no_stop_when_not_started_by_us(settings):
    """A stop is only sent for a run the scheduler started itself."""
    sched, clock, rec = make(settings, MONDAY.replace(hour=12))
    sched.start()
    assert rec.events == ["start"]
    sched._started_by_us = False        # e.g. run taken over manually
    clock.set(MONDAY, "17:00")
    sched.check_schedule()
    assert rec.events == ["start"]


def test_overnight_window(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=21, minute=59),
                             start="22:00", end="06:00")
    sched.start()
    assert rec.events == []
    assert rec.states[-1] == "Scheduler: Waiting - next start 22:00"

    clock.set(MONDAY, "22:00")
    sched.check_schedule()
    assert rec.events == ["start"]
    assert rec.states[-1] == "Scheduler: Active until 06:00"

    # Across midnight: still inside, no extra signals
    tue = MONDAY + timedelta(days=1)
    for hhmm in ("23:59", "00:00", "03:00", "05:59"):
        clock.set(MONDAY if hhmm >= "22:00" else tue, hhmm)
        sched.check_schedule()
    assert rec.events == ["start"]

    clock.set(tue, "06:00")
    sched.check_schedule()
    assert rec.events == ["start", "stop"]
    assert rec.states[-1] == "Scheduler: Waiting - next start 22:00"


def test_overnight_launched_after_midnight(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=2),
                             start="22:00", end="06:00")
    sched.start()
    assert rec.events == ["start"]


def test_weekdays_only_skips_weekend(settings):
    sched, clock, rec = make(settings, SATURDAY.replace(hour=8),
                             weekdays_only=True)
    sched.start()
    clock.set(SATURDAY, "09:00")
    sched.check_schedule()
    clock.set(SATURDAY, "12:00")
    sched.check_schedule()
    assert rec.events == []
    assert rec.states[-1] == "Scheduler: Waiting - next start Mon 09:00"
    assert not sched.is_inside_window()

    monday = SATURDAY + timedelta(days=2)
    clock.set(monday, "09:00")
    sched.check_schedule()
    assert rec.events == ["start"]
    assert sched.is_inside_window()


def test_weekdays_only_friday_overnight_runs_into_saturday(settings):
    """Overnight window that opens on Friday belongs to Friday."""
    sched, clock, rec = make(settings, FRIDAY.replace(hour=23),
                             start="22:00", end="06:00", weekdays_only=True)
    sched.start()
    assert rec.events == ["start"]
    clock.set(SATURDAY, "03:00")
    sched.check_schedule()
    assert rec.events == ["start"]
    clock.set(SATURDAY, "06:00")
    sched.check_schedule()
    assert rec.events == ["start", "stop"]
    # Saturday 22:00 must not start
    clock.set(SATURDAY, "22:00")
    sched.check_schedule()
    assert rec.events == ["start", "stop"]


def test_toggling_weekdays_only_live(settings):
    sched, clock, rec = make(settings, SATURDAY.replace(hour=12))
    sched.start()
    assert rec.events == ["start"]
    settings.set("schedule_weekdays_only", True)    # Saturday now excluded
    assert rec.events == ["start", "stop"]


def test_live_start_edit_triggers_recheck(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=8))
    sched.start()
    assert rec.events == []
    settings.set("schedule_start", "07:30")         # 08:00 is now inside
    assert rec.events == ["start"]
    assert rec.states[-1] == "Scheduler: Active until 17:00"


def test_live_end_edit_triggers_recheck(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=12))
    sched.start()
    assert rec.events == ["start"]
    settings.set("schedule_end", "18:30")           # still inside, new label
    assert rec.events == ["start"]
    assert rec.states[-1] == "Scheduler: Active until 18:30"
    settings.set("schedule_end", "11:00")           # 12:00 now outside
    assert rec.events == ["start", "stop"]


def test_edits_ignored_while_disabled(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=8), enabled=False)
    sched.start()
    settings.set("schedule_start", "07:00")
    assert rec.events == []
    assert not sched.timer.isActive()


def test_enable_and_disable_live(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=12), enabled=False)
    sched.start()
    assert rec.events == []

    settings.set("schedule_enabled", True)
    assert sched.timer.isActive()
    assert rec.events == ["start"]
    assert "Scheduler enabled" in rec.logs

    settings.set("schedule_enabled", False)
    assert not sched.timer.isActive()
    assert sched._started_by_us is False
    assert rec.states[-1] == "Scheduler: Disabled"
    assert "Scheduler disabled" in rec.logs
    # Disabling does not stop a running session by itself
    assert rec.events == ["start"]

    # Window closes while disabled: nothing; re-enable outside: nothing
    clock.set(MONDAY, "18:00")
    sched.check_schedule()
    settings.set("schedule_enabled", True)
    assert rec.events == ["start"]


def test_timer_tick_calls_check(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=8))
    sched.start()
    assert sched.timer.interval() == 1000
    clock.set(MONDAY, "09:00")
    sched.timer.timeout.emit()
    assert rec.events == ["start"]
    sched.stop()


def test_unrelated_setting_does_not_recheck(settings):
    sched, clock, rec = make(settings, MONDAY.replace(hour=8))
    sched.start()
    n = len(rec.states)
    clock.set(MONDAY, "10:00")          # would start if re-checked
    settings.set("move_speed", 2.0)
    assert rec.events == []
    assert len(rec.states) == n
