import math
import random

from core.mouse_controller import ease_in_out_quad, natural_path, random_target


def test_path_starts_and_ends_at_targets():
    path = natural_path((100, 100), (900, 500), 0.5, random.Random(0))
    assert path[0] == (100, 100)
    assert math.isclose(path[-1][0], 900) and math.isclose(path[-1][1], 500)


def test_path_length_matches_duration_at_60fps():
    assert len(natural_path((0, 0), (500, 500), 1.0)) == 61
    assert len(natural_path((0, 0), (500, 500), 0.01)) == 11  # minimum 10 steps


def test_tiny_move_is_single_step():
    assert natural_path((10, 10), (12, 11), 1.0) == [(12, 11)]


def test_easing_is_monotonic_and_bounded():
    values = [ease_in_out_quad(i / 100) for i in range(101)]
    assert values[0] == 0 and math.isclose(values[-1], 1)
    assert all(b >= a for a, b in zip(values, values[1:]))


def test_random_target_stays_on_screen():
    rng = random.Random(5)
    for _ in range(500):
        x, y = random_target((5, 5), (1280, 800), "nearby", rng)
        assert 10 <= x <= 1270 and 10 <= y <= 790
        x, y = random_target((640, 400), (1280, 800), "screen", rng)
        assert 100 <= x <= 1180 and 100 <= y <= 700
