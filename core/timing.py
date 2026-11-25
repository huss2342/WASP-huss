"""Pure timing helpers (no Qt / pyautogui imports so they are easy to test)."""

import random
from datetime import datetime, time as dtime, timedelta


def sample_interval(use_random, fixed, low, high, rng=random):
    """Return the number of seconds until the next event.

    In fixed mode this is simply ``fixed``. In random mode a fresh value is
    drawn uniformly from ``[low, high]`` (the bounds are swapped if the user
    entered them the wrong way round). The value is sampled ONCE per event;
    callers must not re-sample while waiting, otherwise short intervals are
    heavily over-represented.
    """
    if use_random:
        lo, hi = sorted((float(low), float(high)))
        value = rng.uniform(lo, hi)
    else:
        value = float(fixed)
    return max(0.0, value)


def parse_hhmm(text, default=dtime(9, 0)):
    """Parse ``"HH:MM"`` into a ``datetime.time``."""
    try:
        hours, minutes = str(text).strip().split(":")[:2]
        return dtime(int(hours) % 24, int(minutes) % 60)
    except (ValueError, AttributeError):
        return default


def _day_allowed(day, weekdays_only):
    return not weekdays_only or day.weekday() < 5


def in_schedule_window(now, start, end, weekdays_only=False):
    """Return True if ``now`` (a datetime) falls inside the schedule window.

    * ``start < end``  -> normal window on the same day (09:00-17:00)
    * ``start > end``  -> overnight window (22:00-06:00); the part after
      midnight belongs to the previous day for the weekday check
    * ``start == end`` -> runs all day
    """
    t = now.time().replace(microsecond=0)
    if start == end:
        return _day_allowed(now, weekdays_only)
    if start < end:
        return start <= t < end and _day_allowed(now, weekdays_only)
    # Overnight window
    if t >= start:
        return _day_allowed(now, weekdays_only)
    if t < end:
        return _day_allowed(now - timedelta(days=1), weekdays_only)
    return False


def next_window_start(now, start, end, weekdays_only=False):
    """Return the datetime of the next time the window opens (after ``now``)."""
    candidate = datetime.combine(now.date(), start)
    if candidate <= now:
        candidate += timedelta(days=1)
    for _ in range(8):
        if _day_allowed(candidate, weekdays_only):
            return candidate
        candidate += timedelta(days=1)
    return candidate


def format_duration(seconds):
    """Format seconds as ``HH:MM:SS``."""
    seconds = max(0, int(seconds))
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"
