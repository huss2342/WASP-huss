import random
from datetime import datetime, time

from core.timing import (format_duration, in_schedule_window, next_window_start,
                         parse_hhmm, sample_interval)


def test_fixed_interval_is_exact():
    assert sample_interval(False, 5, 1, 10) == 5.0


def test_random_interval_stays_in_range_and_varies():
    rng = random.Random(1)
    values = [sample_interval(True, 5, 2, 4, rng) for _ in range(500)]
    assert all(2 <= v <= 4 for v in values)
    assert max(values) - min(values) > 1.5


def test_random_interval_swapped_bounds():
    rng = random.Random(2)
    assert all(3 <= sample_interval(True, 0, 9, 3, rng) <= 9 for _ in range(100))


def test_random_interval_is_uniform_not_biased_to_minimum():
    # The old window switcher re-rolled every second, which made the real
    # interval cluster just above the minimum. One draw per event is uniform.
    rng = random.Random(3)
    values = [sample_interval(True, 0, 30, 120, rng) for _ in range(4000)]
    mean = sum(values) / len(values)
    assert 70 < mean < 80


def test_parse_hhmm():
    assert parse_hhmm("09:30") == time(9, 30)
    assert parse_hhmm("garbage", default=time(1, 2)) == time(1, 2)


def test_day_window():
    s, e = time(9, 0), time(17, 0)
    assert in_schedule_window(datetime(2026, 11, 25, 9, 0), s, e)
    assert in_schedule_window(datetime(2026, 11, 25, 16, 59), s, e)
    assert not in_schedule_window(datetime(2026, 11, 25, 17, 0), s, e)
    assert not in_schedule_window(datetime(2026, 11, 25, 8, 59), s, e)


def test_overnight_window():
    s, e = time(22, 0), time(6, 0)
    assert in_schedule_window(datetime(2026, 11, 25, 23, 0), s, e)
    assert in_schedule_window(datetime(2026, 11, 26, 2, 0), s, e)
    assert not in_schedule_window(datetime(2026, 11, 26, 12, 0), s, e)


def test_weekdays_only():
    s, e = time(9, 0), time(17, 0)
    saturday = datetime(2026, 11, 28, 10, 0)
    friday = datetime(2026, 11, 27, 10, 0)
    assert not in_schedule_window(saturday, s, e, weekdays_only=True)
    assert in_schedule_window(friday, s, e, weekdays_only=True)
    # Friday night shift continues into Saturday morning
    assert in_schedule_window(datetime(2026, 11, 28, 2, 0), time(22, 0), time(6, 0), True)


def test_same_start_and_end_means_all_day():
    assert in_schedule_window(datetime(2026, 11, 25, 3, 0), time(8, 0), time(8, 0))


def test_next_window_start_skips_weekend():
    friday_evening = datetime(2026, 11, 27, 18, 0)
    nxt = next_window_start(friday_evening, time(9, 0), time(17, 0), weekdays_only=True)
    assert nxt == datetime(2026, 11, 30, 9, 0)  # Monday


def test_format_duration():
    assert format_duration(0) == "00:00:00"
    assert format_duration(3725) == "01:02:05"
    assert format_duration(-5) == "00:00:00"
