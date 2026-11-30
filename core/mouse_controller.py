"""Human-like mouse movement (cubic Bezier path + ease-in-out acceleration).

See docs/move_naturally_full_detailed_explanation.md for the maths.

The path calculation is kept free of pyautogui so it can be unit tested; the
``MouseMover`` executes a path step by step and can be interrupted at any
point (stop requested, user grabbed the mouse, a click is due, ...).
"""

import math
import random
import sys
import time


def bezier_point(t, start, c1, c2, end):
    """Calculate a point on a cubic Bezier curve."""
    x = (1 - t) ** 3 * start[0] + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t ** 2 * c2[0] + t ** 3 * end[0]
    y = (1 - t) ** 3 * start[1] + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t ** 2 * c2[1] + t ** 3 * end[1]
    return x, y


def ease_in_out_quad(t):
    """Accelerate until halfway, then decelerate."""
    return 2 * t * t if t < 0.5 else -1 + (4 - 2 * t) * t


def natural_path(start, end, duration, rng=random):
    """Return a list of ``(x, y)`` points from ``start`` to ``end``.

    Points are meant to be visited at a fixed rate of 60 per second, so the
    number of points encodes the movement duration.
    """
    start_x, start_y = start
    x, y = end
    dist = math.hypot(x - start_x, y - start_y)
    if dist < 5:
        return [(x, y)]

    dx, dy = x - start_x, y - start_y
    # Unit vector perpendicular to the movement, used to bend the path
    px, py = -dy / dist, dx / dist
    arc_scale = rng.uniform(-0.2, 0.2)
    offset_x = px * dist * arc_scale
    offset_y = py * dist * arc_scale

    c1 = (start_x + dx * 0.25 + offset_x, start_y + dy * 0.25 + offset_y)
    c2 = (start_x + dx * 0.75 + offset_x, start_y + dy * 0.75 + offset_y)

    steps = max(int(duration * 60), 10)
    return [bezier_point(ease_in_out_quad(i / steps), start, c1, c2, end)
            for i in range(steps + 1)]


def virtual_screen_bounds(fallback_size):
    """Return the desktop rectangle spanning all monitors as ``(x0, y0, w, h)``.

    On Windows this is the virtual screen, whose origin is negative when a
    monitor sits left of / above the primary one. Elsewhere (or if the query
    fails) it falls back to ``(0, 0, w, h)`` from ``fallback_size`` - usually
    ``pyautogui.size()``, the primary monitor.
    """
    if sys.platform.startswith("win"):
        try:
            import ctypes
            metrics = ctypes.windll.user32.GetSystemMetrics
            # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN
            x0, y0, w, h = (metrics(i) for i in (76, 77, 78, 79))
            if w > 0 and h > 0:
                return (x0, y0, w, h)
        except Exception:
            pass
    width, height = fallback_size
    return (0, 0, width, height)


def _as_bounds(screen):
    """Normalise ``(w, h)`` or ``(x0, y0, w, h)`` to ``(x0, y0, w, h)``."""
    if len(screen) == 2:
        return (0, 0, screen[0], screen[1])
    x0, y0, w, h = screen
    return (x0, y0, w, h)


def random_target(current, screen_size, area="screen", rng=random,
                  margin=100, nearby_radius=150):
    """Pick the next destination for the cursor.

    ``screen_size`` is either ``(w, h)`` (origin 0, 0) or a bounds rectangle
    ``(x0, y0, w, h)`` such as returned by :func:`virtual_screen_bounds`.
    """
    x0, y0, width, height = _as_bounds(screen_size)
    if area == "nearby":
        cx, cy = current
        tx = cx + rng.randint(-nearby_radius, nearby_radius)
        ty = cy + rng.randint(-nearby_radius, nearby_radius)
        return (min(max(tx, x0 + 10), x0 + width - 10),
                min(max(ty, y0 + 10), y0 + height - 10))
    margin_x = min(margin, max(0, width // 4))
    margin_y = min(margin, max(0, height // 4))
    return (rng.randint(x0 + margin_x, x0 + width - margin_x),
            rng.randint(y0 + margin_y, y0 + height - margin_y))


def move_duration(distance, speed=1.0):
    """Longer sweeps take longer, like a real hand - not a fixed 0.5 s."""
    return min(1.4, 0.18 + distance / 1400.0) / max(0.1, float(speed))


class MouseMover:
    """Executes natural mouse movements with pyautogui."""

    STEP_SECONDS = 1 / 60

    def __init__(self, pyautogui_module):
        self.pg = pyautogui_module

    def move_naturally(self, x, y, duration, on_step=None, on_moved=None, rng=random):
        """Move the cursor to (x, y) along a natural curve.

        ``on_step()`` is called before every step; if it returns False the
        movement is aborted immediately. ``on_moved(x, y)`` is called right
        after the cursor was moved. Returns True if the target was reached.
        """
        start = self.pg.position()
        start = (start[0], start[1])
        target = (x, y)
        distance = math.hypot(x - start[0], y - start[1])
        if distance > 150 and rng.random() < 0.12:
            # overshoot a little, then correct - humans rarely land dead-on
            over = (x + rng.randint(-35, 35), y + rng.randint(-35, 35))
            path = natural_path(start, over, duration * 0.8, rng)
            path += natural_path(over, target, duration * 0.2, rng)[1:]
        else:
            path = natural_path(start, target, duration, rng)
        hesitate_at = int(len(path) * 0.6) if rng.random() < 0.2 else -1
        next_step = time.monotonic()
        for i, (px, py) in enumerate(path):
            if i == hesitate_at:
                remaining = rng.uniform(0.08, 0.25)
                while remaining > 0:
                    if on_step is not None and on_step() is False:
                        return False
                    time.sleep(min(0.05, remaining))
                    remaining -= 0.05
            if on_step is not None and on_step() is False:
                return False
            self.pg.moveTo(px, py, _pause=False)
            if on_moved is not None:
                # Record where the cursor actually landed: the OS clips
                # off-screen points, so the requested point can be a lie.
                actual = self.pg.position()
                on_moved(actual[0], actual[1])
            next_step += self.STEP_SECONDS
            delay = next_step - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            elif delay < -self.STEP_SECONDS:
                # fell behind (hesitation, mid-move click): repace instead of
                # firing a burst of zero-delay catch-up steps
                next_step = time.monotonic()
        return True

    def human_click(self):
        """Perform a quick human-like click at the current position."""
        self.pg.mouseDown(_pause=False)
        time.sleep(random.uniform(0.02, 0.05))
        self.pg.mouseUp(_pause=False)

    def scroll_a_little(self, rng=random):
        """Scroll 1-3 wheel notches up or down.

        pyautogui uses different units per platform: on Windows one notch is
        120 units, on Linux/macOS one unit is one notch/line.
        """
        notches = rng.choice([-3, -2, -1, 1, 2, 3])
        amount = notches * 120 if sys.platform.startswith("win") else notches
        self.pg.scroll(amount, _pause=False)
        return notches
