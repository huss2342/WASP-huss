"""The activity engine: ONE background thread that performs every simulated
activity (mouse movement, clicks, scrolling, key presses, window switching).

Why one thread?
  * Start / Stop / Panic always stop *everything* - nothing keeps running in
    the background on its own.
  * Every activity has its own deadline that is sampled once per event, so
    the configured intervals are honoured exactly (clicks no longer depend on
    how long a mouse movement takes, random intervals are not re-rolled every
    second, and changed settings take effect immediately).
  * All waits use a threading.Event, so a stop request interrupts sleeps and
    movements within a few milliseconds and the thread can be joined cleanly.
  * Pause / Resume (user-requested) keeps the thread alive and armed but
    performs no activity until resumed; it wins over the automatic
    pause-on-user-input and Stop still ends everything at once.
"""

import math
import random
import threading
import time
from collections import deque

from PyQt6.QtCore import QThread, pyqtSignal

from core import environment
from core.mouse_controller import MouseMover, random_target
from core.settings import parse_title_list
from core.timing import sample_interval
from core.window_switcher import WindowSwitcher

STOPPED = "stopped"
STARTING = "starting"
RUNNING = "running"
PAUSED = "paused"

# The cursor must be this far (px) from where WASP put it before we decide
# that a human moved it.
USER_MOVE_THRESHOLD = 12
EXPECTED_MOVE_AGE = 0.5
# Key presses within this many seconds after (re)starting are ignored, so the
# Start hotkey itself does not immediately pause the engine.
INPUT_GRACE_SECONDS = 1.0
# Scrolling has its own (random) schedule.
SCROLL_INTERVAL = (4.0, 12.0)

# Minimum intervals, protecting against accidental 0-second settings.
MIN_INTERVAL = {"click": 0.5, "keyboard": 1.0, "switch": 5.0}

TIMED_ACTIVITIES = ("click", "keyboard", "switch")


def _load_pyautogui():
    import pyautogui
    pyautogui.FAILSAFE = False
    return pyautogui


class ActivityEngine(QThread):
    state_changed = pyqtSignal(str)
    status = pyqtSignal(str)          # log line
    countdown = pyqtSignal(str)       # transient info ("Starting in 3s")
    clicked = pyqtSignal(int)
    key_pressed = pyqtSignal(int)
    window_switched = pyqtSignal(str)

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self._cfg = dict(config)
        self._cfg_version = 0
        self._seen_version = -1
        self._active = dict(config)
        self._stop_evt = threading.Event()
        # Set by stop/pause/resume requests to cut short the worker's sleeps.
        self._wake_evt = threading.Event()
        self._user_pause = threading.Event()
        self._state = STOPPED
        self._next = {}
        self._expected = deque(maxlen=64)
        self._user_input_at = 0.0
        self._ignore_input_until = 0.0
        self._grace_until = 0.0
        self._last_switch_error = None
        self._pg = None
        self.mouse = None
        self.switcher = WindowSwitcher()
        self.clicks = 0
        self.keys = 0
        self.switches = 0

    # ------------------------------------------------------------------
    # Public API (called from the GUI thread)
    # ------------------------------------------------------------------
    @property
    def state(self):
        return self._state

    @property
    def user_paused(self):
        """True while the user has paused activity (engine stays armed)."""
        return self._user_pause.is_set()

    def update_config(self, config):
        self._cfg = dict(config)
        self._cfg_version += 1

    def start_engine(self):
        if self.isRunning():
            return False
        self._stop_evt.clear()
        self._user_pause.clear()
        self._wake_evt.clear()
        self._seen_version = -1
        # Report "starting" right away: the worker may need a moment (e.g. to
        # import pyautogui), and until then the UI would still offer "Start",
        # so a second press would stop the engine again.
        self._state = STARTING
        self.start()
        self.state_changed.emit(STARTING)
        return True

    def stop_engine(self, timeout_ms=3000):
        """Request a stop and wait for the thread to finish."""
        self._stop_evt.set()
        self._wake_evt.set()
        if self.isRunning() and QThread.currentThread() is not self:
            return self.wait(timeout_ms)
        return True

    def pause(self):
        """Stop all activity right away but keep the engine armed.
        Returns True if the engine was paused by this call."""
        if (not self.isRunning() or self._stopping() or self._user_pause.is_set()
                or self._state not in (RUNNING, PAUSED)):
            return False
        self._user_pause.set()
        self._wake_evt.set()
        return True

    def resume(self):
        """Undo pause(). Returns True if the engine was resumed by this call."""
        if not self._user_pause.is_set():
            return False
        self._user_pause.clear()
        self._wake_evt.set()
        return True

    def toggle_pause(self):
        """Pause if running, resume if paused. Returns True if anything changed."""
        return self.resume() if self._user_pause.is_set() else self.pause()

    def note_user_input(self):
        """Called (from any thread) whenever the user presses a key."""
        now = time.monotonic()
        if now >= self._ignore_input_until:
            self._user_input_at = now

    def idle_seconds(self):
        """Seconds since the last user key press (own injections excluded)."""
        return time.monotonic() - self._user_input_at

    def note_mouse_move(self, x, y):
        """Mouse listener callback: our own injected steps are not take-over.

        Listener events can lag a step behind, so match against the recent
        injected positions, not just the last one.
        """
        pos = (int(x), int(y))
        self._prune_expected()
        if self._expected and not self._mouse_moved_by_user(pos):
            return
        self.note_user_input()

    # ------------------------------------------------------------------
    # Thread body
    # ------------------------------------------------------------------
    def run(self):
        try:
            self._run()
        except Exception as exc:  # never die silently
            self.status.emit(f"Error: {exc}")
        finally:
            self._user_pause.clear()
            self.countdown.emit("")
            self._set_state(STOPPED)

    def _stopping(self):
        return self._stop_evt.is_set()

    def _halted(self):
        """True when no activity may happen: stop requested or user-paused."""
        return self._stop_evt.is_set() or self._user_pause.is_set()

    def _wait(self, timeout):
        """Sleep up to `timeout`, waking early on stop / pause / resume.
        Callers re-check the flags afterwards (they are set before the event)."""
        if self._wake_evt.wait(timeout):
            self._wake_evt.clear()

    def _set_state(self, state):
        if state != self._state:
            self._state = state
            self.state_changed.emit(state)

    def _run(self):
        try:
            self._pg = _load_pyautogui()
        except BaseException as exc:  # pyautogui may call sys.exit() on import
            self.status.emit(f"Cannot control the mouse/keyboard: {exc}")
            return
        self.mouse = MouseMover(self._pg)
        self._apply_config_changes()

        if not self._start_delay():
            return
        self._begin_running()
        self.status.emit("Activity started (" + self._summary() + ")")

        while not self._stopping():
            self._apply_config_changes()
            if self._user_pause.is_set():
                if not self._hold_user_pause():
                    break
                continue
            if self._active.get("env_pause", True) and environment.pause_reason():
                if not self._hold_environment_pause():
                    break
                continue
            if self._user_took_over():
                if not self._handle_user_takeover():
                    break
                continue
            self._do_due_work()
            self._idle_until_next()

        self.status.emit("Activity stopped")

    def _hold_environment_pause(self):
        reason = environment.pause_reason()
        self._set_state(PAUSED)
        self.status.emit(f"Paused - {reason}")
        while not self._stopping():
            self._apply_config_changes()
            if self._user_pause.is_set():
                return True  # the user's own pause takes over from here
            if not self._active.get("env_pause", True):
                break
            if not environment.pause_reason():
                break
            self._stop_evt.wait(0.5)
        if self._stopping():
            return False
        self._begin_running()
        self.status.emit("Resumed - the screen is back")
        return True

    def _start_delay(self):
        delay = float(self._active.get("start_delay", 0))
        if delay <= 0:
            return True
        self._set_state(STARTING)
        end = time.monotonic() + delay
        shown = None
        while not self._stopping():
            remaining = end - time.monotonic()
            if remaining <= 0:
                return True
            secs = math.ceil(remaining)
            if secs != shown:
                shown = secs
                self.countdown.emit(f"Starting in {secs}s - let go of the mouse")
            self._stop_evt.wait(min(remaining, 0.2))
        return False

    def _begin_running(self):
        now = time.monotonic()
        for name in TIMED_ACTIVITIES:
            self._next[name] = now + self._interval(name)
        self._next["move"] = now
        self._next["scroll"] = now + random.uniform(*SCROLL_INTERVAL)
        self._expected.clear()
        self._remember_position()
        self._grace_until = now + INPUT_GRACE_SECONDS
        self.countdown.emit("")
        self._set_state(RUNNING)

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    def _interval(self, name, cfg=None):
        c = cfg or self._active
        value = sample_interval(c[f"{name}_random"], c[f"{name}_fixed"],
                                c[f"{name}_min"], c[f"{name}_max"])
        return max(MIN_INTERVAL[name], value)

    def _advance(self, name):
        """Schedule the next event relative to the previous deadline, so fixed
        intervals don't drift by the time the action itself took."""
        now = time.monotonic()
        nxt = self._next.get(name, now) + self._interval(name)
        if nxt <= now:  # fell behind (e.g. a slow window switch): don't burst
            nxt = now + self._interval(name)
        self._next[name] = nxt

    def _move_pause(self):
        c = self._active
        return sample_interval(True, 0, c["move_pause_min"], c["move_pause_max"])

    def _apply_config_changes(self):
        version = self._cfg_version
        if version == self._seen_version:
            return
        old, new = self._active, self._cfg
        self._seen_version = version
        self._active = new
        self.switcher.ignore_system_windows = new.get("switch_ignore_system", True)
        self.switcher.exclude_config = set(
            parse_title_list(new.get("switch_exclude_titles", "")))
        if self._state not in (RUNNING, PAUSED):
            return
        now = time.monotonic()
        # Reschedule activities whose timing changed so the new interval is
        # used right away instead of after the old (maybe very long) one.
        for name in TIMED_ACTIVITIES:
            keys = [f"{name}_{k}" for k in ("enabled", "random", "fixed", "min", "max")]
            if any(old.get(k) != new.get(k) for k in keys):
                self._next[name] = now + self._interval(name)
        if (old.get("move_pause_min") != new.get("move_pause_min")
                or old.get("move_pause_max") != new.get("move_pause_max")):
            self._next["move"] = min(self._next.get("move", now), now + self._move_pause())
        if new.get("move_enabled") and not old.get("move_enabled"):
            self._next["move"] = now

    def _summary(self):
        c = self._active
        parts = []
        if c["move_enabled"]:
            parts.append("move")
        if c["click_enabled"]:
            parts.append("click")
        if c["scroll_enabled"]:
            parts.append("scroll")
        if c["keyboard_enabled"]:
            parts.append("keys")
        if c["switch_enabled"]:
            parts.append("windows")
        return ", ".join(parts) if parts else "nothing enabled"

    # ------------------------------------------------------------------
    # Pause / resume requested by the user
    # ------------------------------------------------------------------
    def _hold_user_pause(self):
        """Do nothing until resumed. Returns True to keep running, False to stop."""
        self._set_state(PAUSED)
        self.countdown.emit("")  # drop any auto-pause countdown
        self.status.emit("Paused - activity on hold")
        while not self._stopping():
            self._apply_config_changes()
            if not self._user_pause.is_set():
                break
            self._wait(0.25)
        if self._stopping():
            return False
        # Fresh deadlines, grace period and cursor baseline; counters are kept.
        self._begin_running()
        self.status.emit("Resumed")
        return True

    # ------------------------------------------------------------------
    # User take-over detection
    # ------------------------------------------------------------------
    def _position(self):
        if self._pg is None:
            self._pg = _load_pyautogui()
        pos = self._pg.position()
        return int(pos[0]), int(pos[1])

    def _remember_position(self, pos=None):
        x, y = pos if pos is not None else self._position()
        self._expected.append((int(x), int(y), time.monotonic()))

    def _prune_expected(self):
        now = time.monotonic()
        while self._expected and now - self._expected[0][2] > EXPECTED_MOVE_AGE:
            self._expected.popleft()

    def _mouse_moved_by_user(self, pos):
        # No pruning here: the polling take-over check needs the last injected
        # baseline even when it is older than the listener-lag window.
        if not self._expected:
            return False
        return all(math.hypot(pos[0] - ex, pos[1] - ey) > USER_MOVE_THRESHOLD
                   for ex, ey, _t in self._expected)

    def _user_took_over(self):
        if self._active.get("on_user_input", "pause") == "ignore":
            return False
        if self._user_input_at > self._grace_until:
            return True
        return self._mouse_moved_by_user(self._position())

    def _handle_user_takeover(self):
        """Returns True to keep running (after resuming), False to stop."""
        if self._active.get("on_user_input") == "stop":
            self.status.emit("Stopped because you used the mouse/keyboard")
            return False

        self._set_state(PAUSED)
        self.status.emit("Paused - you are using the computer")
        last_pos = self._position()
        idle_since = time.monotonic()
        shown = None
        while not self._stopping():
            self._apply_config_changes()
            mode = self._active.get("on_user_input", "pause")
            if mode == "stop":
                self.status.emit("Stopped because you used the mouse/keyboard")
                return False
            if mode == "ignore":
                break
            if self._user_pause.is_set():
                return True  # the user's own pause wins; main loop holds it
            pos = self._position()
            if math.hypot(pos[0] - last_pos[0], pos[1] - last_pos[1]) > 2 \
                    or self._user_input_at > idle_since:
                idle_since = time.monotonic()
                last_pos = pos
            remaining = float(self._active.get("resume_after", 30)) - (time.monotonic() - idle_since)
            if remaining <= 0:
                break
            secs = math.ceil(remaining)
            if secs != shown:
                shown = secs
                self.countdown.emit(f"Paused - resumes after {secs}s without input")
            self._wait(0.25)

        if self._stopping():
            return False
        self._begin_running()
        self.status.emit("Resumed - you have been idle")
        return True

    # ------------------------------------------------------------------
    # Activities
    # ------------------------------------------------------------------
    def _due(self, name):
        if self._halted():
            return False
        return self._active.get(f"{name}_enabled") and time.monotonic() >= self._next.get(name, 0)

    def _do_due_work(self):
        # Each _do_X schedules its own next deadline; this only dispatches.
        if self._due("switch"):
            self._do_switch()
        if self._halted():
            return
        if self._due("keyboard"):
            self._do_key()
        if self._due("click"):
            self._do_click()
        if self._due("scroll"):
            self._do_scroll()
        if self._due("move"):
            self._do_move()

    def _idle_until_next(self):
        names = [n for n in ("move", "scroll") + TIMED_ACTIVITIES
                 if self._active.get(f"{n}_enabled")]
        now = time.monotonic()
        wait = min((self._next.get(n, now) for n in names), default=now + 0.1) - now
        # Wake up at least every 100 ms to notice the user touching the mouse
        self._wait(min(max(wait, 0.005), 0.1))

    def _do_click(self):
        self._ignore_input_until = time.monotonic() + 0.1
        self.mouse.human_click()
        self._ignore_input_until = time.monotonic() + 0.15
        self._advance("click")
        self.clicks += 1
        self.clicked.emit(self.clicks)
        x, y = self._position()
        self.status.emit(f"Clicked at ({x}, {y})")

    def _do_scroll(self):
        self._ignore_input_until = time.monotonic() + 0.1
        notches = self.mouse.scroll_a_little()
        self._ignore_input_until = time.monotonic() + 0.15
        self._next["scroll"] = time.monotonic() + random.uniform(*SCROLL_INTERVAL)
        self.status.emit(f"Scrolled {'up' if notches > 0 else 'down'} {abs(notches)}")

    def _do_key(self):
        key = self._active.get("keyboard_key", "shift")
        # Our own key press is seen by the global keyboard listener - make
        # sure it is not mistaken for the user typing.
        self._ignore_input_until = time.monotonic() + 0.1
        try:
            self._pg.press(key, _pause=False)
        finally:
            self._ignore_input_until = time.monotonic() + 0.2
        self.keys += 1
        self._advance("keyboard")
        self.key_pressed.emit(self.keys)
        self.status.emit(f"Pressed {key.upper()}")

    def _do_switch(self):
        ok, info = self.switcher.switch_to_random_window()
        self._advance("switch")
        if ok:
            self._last_switch_error = None
            self.switches += 1
            self.window_switched.emit(info)
            self.status.emit(f"Switched to: {info[:50]}")
        elif info != self._last_switch_error:
            # Don't spam the same error every interval
            self._last_switch_error = info
            self.status.emit(f"Window switch: {info}")

    def _do_move(self):
        pos = self._position()
        from core.mouse_controller import move_duration, virtual_screen_bounds
        bounds = virtual_screen_bounds(self._pg.size())  # all monitors, not just primary
        tx, ty = random_target(pos, bounds, self._active.get("move_area", "screen"))
        distance = math.hypot(tx - pos[0], ty - pos[1])
        duration = move_duration(distance, self._active.get("move_speed", 1.0))

        def on_step():
            if self._halted():
                return False
            current = self._position()
            if self._active.get("on_user_input", "pause") != "ignore" and (
                    self._mouse_moved_by_user(current) or self._user_input_at > self._grace_until):
                return False
            # Clicks happen on time, even in the middle of a slow movement
            if self._due("click"):
                self._do_click()
            return True

        def on_moved(x, y):
            self._remember_position((int(x), int(y)))

        # Note: we must NOT record the cursor position after an aborted move,
        # otherwise the spot the user dragged the mouse to would be treated as
        # "ours" and the take-over would go unnoticed.
        self.mouse.move_naturally(tx, ty, duration, on_step=on_step, on_moved=on_moved)
        # Pause counts from the end of the movement, not its start.
        self._next["move"] = time.monotonic() + self._move_pause()
