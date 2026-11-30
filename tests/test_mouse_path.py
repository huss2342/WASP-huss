import math
import random

import pytest

from core.mouse_controller import (ease_in_out_quad, natural_path, random_target,
                                   virtual_screen_bounds)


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


@pytest.mark.parametrize("bounds", [
    (0, 0, 1280, 800),
    (-1920, 0, 3840, 1080),       # monitor left of primary
    (-1280, -1024, 3200, 2104),   # monitors left of and above primary
])
def test_random_target_stays_within_bounds(bounds):
    x0, y0, w, h = bounds
    rng = random.Random(7)
    corners = [(x0, y0), (x0 + w, y0 + h), (x0 + w // 2, y0 + h // 2)]
    for _ in range(500):
        for cur in corners:
            x, y = random_target(cur, bounds, "nearby", rng)
            assert x0 + 10 <= x <= x0 + w - 10 and y0 + 10 <= y <= y0 + h - 10
        x, y = random_target(corners[2], bounds, "screen", rng)
        assert x0 + 100 <= x <= x0 + w - 100 and y0 + 100 <= y <= y0 + h - 100


def test_random_target_reaches_negative_origin_monitor():
    rng = random.Random(3)
    xs = [random_target((0, 0), (-1920, 0, 3840, 1080), "screen", rng)[0] for _ in range(500)]
    assert min(xs) < 0 < max(xs)


def test_random_target_two_tuple_matches_zero_origin_rect():
    a = [random_target((640, 400), (1280, 800), area, random.Random(11))
         for area in ("screen", "nearby")]
    b = [random_target((640, 400), (0, 0, 1280, 800), area, random.Random(11))
         for area in ("screen", "nearby")]
    assert a == b


def test_virtual_screen_bounds_shape_and_fallback(monkeypatch):
    x0, y0, w, h = virtual_screen_bounds((1280, 800))
    assert w > 0 and h > 0
    monkeypatch.setattr("core.mouse_controller.sys.platform", "linux")
    assert virtual_screen_bounds((1280, 800)) == (0, 0, 1280, 800)


def test_move_duration_scales_with_distance():
    from core.mouse_controller import move_duration
    assert move_duration(100) < move_duration(1500)
    assert move_duration(100000) <= 1.4
    assert move_duration(500, 2.0) == move_duration(500) / 2.0


class _FakePG:
    def __init__(self):
        self.pos = (0, 0)
        self.moves = []

    def position(self):
        return self.pos

    def moveTo(self, x, y, _pause=False):
        self.pos = (x, y)
        self.moves.append((x, y))


class _ForcedRng:
    def random(self):
        return 0.0  # always overshoot and hesitate

    def randint(self, a, b):
        return 20

    def uniform(self, a, b):
        return a


def test_move_naturally_overshoots_and_lands_on_target():
    from core.mouse_controller import MouseMover
    pg = _FakePG()
    mover = MouseMover(pg)
    assert mover.move_naturally(500, 500, 0.05, rng=_ForcedRng()) is True
    assert pg.moves[-1] == (500, 500)
    assert any(x > 500 or y > 500 for x, y in pg.moves)


class _ClippingPG(_FakePG):
    def moveTo(self, x, y, _pause=False):
        super().moveTo(max(0, min(1279, x)), max(0, min(799, y)), _pause)


def test_on_moved_reports_actual_clipped_position():
    from core.mouse_controller import MouseMover
    pg = _ClippingPG()
    pg.pos = (640, 400)
    seen = []
    MouseMover(pg).move_naturally(-500, -500, 0.2,
                                  on_moved=lambda x, y: seen.append((x, y)))
    assert seen
    assert all(0 <= x <= 1279 and 0 <= y <= 799 for x, y in seen)
    assert seen[-1] == (0, 0)
