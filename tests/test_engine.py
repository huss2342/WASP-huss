"""Headless tests of the ActivityEngine using a fake pyautogui backend."""
import time
from collections import namedtuple

import pytest

import core.engine as engine_mod
from core.engine import PAUSED, RUNNING, STOPPED, ActivityEngine
from core.settings import DEFAULTS

Point = namedtuple("Point", "x y")


class FakePyAutoGUI:
    def __init__(self):
        self.pos = (640, 400)
        self.downs = []
        self.keys = []
        self.scrolls = []

    def position(self):
        return Point(*self.pos)

    def size(self):
        return (1280, 800)

    def moveTo(self, x, y, _pause=True):
        self.pos = (int(x), int(y))

    def mouseDown(self, _pause=True):
        self.downs.append(time.monotonic())

    def mouseUp(self, _pause=True):
        pass

    def scroll(self, amount, _pause=True):
        self.scrolls.append(amount)

    def press(self, key, _pause=True):
        self.keys.append(key)


@pytest.fixture(scope="module")
def app(qapp):
    return qapp


@pytest.fixture
def fake(monkeypatch):
    pg = FakePyAutoGUI()
    monkeypatch.setattr(engine_mod, "_load_pyautogui", lambda: pg)
    return pg


def make_engine(**overrides):
    cfg = dict(DEFAULTS)
    cfg.update(start_delay=0, move_pause_min=0.0, move_pause_max=0.1,
               on_user_input="ignore")
    cfg.update(overrides)
    return ActivityEngine(cfg)


def run_for(engine, seconds):
    engine.start_engine()
    time.sleep(seconds)
    t = time.monotonic()
    assert engine.stop_engine(2000)
    return time.monotonic() - t


def test_click_interval_independent_of_slow_movement(app, fake):
    eng = make_engine(click_fixed=1, move_speed=0.1, scroll_enabled=False)
    start = time.monotonic()
    run_for(eng, 3.6)
    gaps = [b - a for a, b in zip([start] + fake.downs, fake.downs)]
    assert len(fake.downs) == 3
    assert all(0.9 < g < 1.2 for g in gaps), gaps


def test_clicking_can_be_disabled(app, fake):
    eng = make_engine(click_enabled=False, click_fixed=1)
    run_for(eng, 2.5)
    assert fake.downs == []


def test_stop_is_fast(app, fake):
    eng = make_engine(move_speed=0.1)
    assert run_for(eng, 0.5) < 0.3
    assert eng.state == STOPPED
    assert not eng.isRunning()


def test_engine_can_restart(app, fake):
    eng = make_engine(click_fixed=1)
    run_for(eng, 1.3)
    run_for(eng, 1.3)
    assert len(fake.downs) == 2


def test_live_interval_change_applies_immediately(app, fake):
    eng = make_engine(click_fixed=60, move_enabled=False, scroll_enabled=False)
    eng.start_engine()
    time.sleep(0.3)
    cfg = dict(eng._cfg)
    cfg["click_fixed"] = 1
    eng.update_config(cfg)
    time.sleep(1.5)
    eng.stop_engine()
    assert len(fake.downs) == 1


def test_keyboard_presses_configured_key(app, fake):
    eng = make_engine(keyboard_enabled=True, keyboard_random=False, keyboard_fixed=1,
                      keyboard_key="ctrl", click_enabled=False, move_enabled=False)
    run_for(eng, 2.3)
    assert fake.keys == ["ctrl", "ctrl"]


def test_user_mouse_movement_pauses_and_resumes(app, fake):
    eng = make_engine(on_user_input="pause", resume_after=1, move_enabled=False,
                      scroll_enabled=False, click_fixed=60)
    eng.start_engine()
    time.sleep(0.3)
    assert eng.state == RUNNING
    fake.pos = (10, 10)  # the "user" grabs the mouse
    time.sleep(0.4)
    assert eng.state == PAUSED
    time.sleep(1.6)  # idle for longer than resume_after
    assert eng.state == RUNNING
    eng.stop_engine()


def test_user_input_can_stop_completely(app, fake):
    eng = make_engine(on_user_input="stop", move_enabled=False)
    eng.start_engine()
    time.sleep(1.3)  # past the input grace period
    eng.note_user_input()
    time.sleep(0.4)
    assert not eng.isRunning()


def test_own_keypress_does_not_count_as_user_input(app, fake):
    eng = make_engine(on_user_input="pause", keyboard_enabled=True, keyboard_random=False,
                      keyboard_fixed=1, move_enabled=False, click_enabled=False)
    original_press = fake.press

    def press_and_echo(key, _pause=True):
        original_press(key)
        eng.note_user_input()  # the global listener sees our own key press

    fake.press = press_and_echo
    eng.start_engine()
    time.sleep(1.6)
    assert eng.state == RUNNING
    eng.stop_engine()


def test_start_reports_starting_immediately(app, fake):
    """The UI must not keep offering "Start" while the worker is booting."""
    eng = make_engine(start_delay=2)
    states = []
    eng.state_changed.connect(states.append)
    assert eng.start_engine()
    assert states == ["starting"]          # emitted synchronously, before the thread ran
    assert eng.isRunning()
    assert eng.stop_engine(2000)
    assert eng.state == STOPPED


def test_stop_during_start_delay_never_runs_activity(app, fake):
    eng = make_engine(start_delay=2, click_fixed=1)
    eng.start_engine()
    time.sleep(0.4)
    assert eng.stop_engine(2000)
    assert fake.downs == [] and fake.keys == []


def test_config_syncs_switcher_exclude_list(app):
    eng = make_engine(switch_exclude_titles=" Outlook | |Teams ")
    eng.switcher.exclude_titles.add("WASP")
    eng._apply_config_changes()
    assert eng.switcher.exclude_config == {"Outlook", "Teams"}
    cfg = dict(eng._cfg, switch_exclude_titles="")
    eng.update_config(cfg)
    eng._apply_config_changes()
    assert eng.switcher.exclude_config == set()
    assert eng.switcher.exclude_titles == {"WASP"}
# ---------------------------------------------------------------- pause / resume

def _wait_for(pred, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.01)
    return pred()


def test_pause_is_rejected_when_not_running(app, fake):
    eng = make_engine()
    assert eng.pause() is False
    assert eng.toggle_pause() is False
    assert eng.resume() is False
    assert not eng.user_paused


def test_pause_stops_activity_promptly(app, fake):
    eng = make_engine(click_fixed=1, move_speed=0.1, scroll_enabled=False)
    eng.start_engine()
    assert _wait_for(lambda: eng.state == RUNNING)
    time.sleep(0.3)
    t = time.monotonic()
    assert eng.pause()
    assert _wait_for(lambda: eng.state == PAUSED, 0.5)
    assert time.monotonic() - t < 0.2
    assert eng.user_paused and eng.isRunning()
    # Nothing moves or clicks while paused, even past the click deadline
    pos, downs = fake.pos, len(fake.downs)
    time.sleep(1.5)
    assert fake.pos == pos
    assert len(fake.downs) == downs
    eng.stop_engine()


def test_pause_twice_is_noop_and_toggle_resumes(app, fake):
    eng = make_engine(move_enabled=False, scroll_enabled=False, click_fixed=60)
    eng.start_engine()
    assert _wait_for(lambda: eng.state == RUNNING)
    assert eng.toggle_pause() is True
    assert eng.pause() is False
    assert _wait_for(lambda: eng.state == PAUSED)
    assert eng.toggle_pause() is True
    assert not eng.user_paused
    assert _wait_for(lambda: eng.state == RUNNING, 0.2)
    eng.stop_engine()


def test_resume_restarts_activity_without_resetting_counters(app, fake):
    eng = make_engine(click_fixed=1, move_enabled=False, scroll_enabled=False)
    eng.start_engine()
    time.sleep(1.3)
    assert eng.clicks == 1
    eng.pause()
    time.sleep(1.2)  # the old click deadline passes while paused
    assert eng.clicks == 1
    t = time.monotonic()
    assert eng.resume()
    assert _wait_for(lambda: eng.state == RUNNING, 0.2)
    assert time.monotonic() - t < 0.1
    # Deadlines are fresh after resume: no burst of overdue clicks
    time.sleep(0.5)
    assert eng.clicks == 1
    time.sleep(0.8)
    assert eng.clicks == 2
    assert len(fake.downs) == 2
    eng.stop_engine()


def test_config_applies_while_paused(app, fake):
    eng = make_engine(click_fixed=60, move_enabled=False, scroll_enabled=False)
    eng.start_engine()
    assert _wait_for(lambda: eng.state == RUNNING)
    eng.pause()
    assert _wait_for(lambda: eng.state == PAUSED)
    cfg = dict(eng._cfg)
    cfg["click_fixed"] = 1
    cfg["switch_ignore_system"] = False
    eng.update_config(cfg)
    time.sleep(0.4)
    assert eng._active["click_fixed"] == 1
    assert eng.switcher.ignore_system_windows is False
    assert fake.downs == []
    eng.resume()
    time.sleep(1.3)  # the new 1 s interval is used right after resuming
    eng.stop_engine()
    assert len(fake.downs) == 1


def test_stop_while_paused_is_fast(app, fake):
    eng = make_engine(move_speed=0.1)
    eng.start_engine()
    assert _wait_for(lambda: eng.state == RUNNING)
    eng.pause()
    assert _wait_for(lambda: eng.state == PAUSED)
    time.sleep(0.1)
    t = time.monotonic()
    assert eng.stop_engine(2000)
    assert time.monotonic() - t < 0.1
    assert eng.state == STOPPED
    assert not eng.user_paused
    assert not eng.isRunning()


def test_restart_after_paused_stop_is_not_paused(app, fake):
    eng = make_engine(click_fixed=1, move_enabled=False, scroll_enabled=False)
    eng.start_engine()
    assert _wait_for(lambda: eng.state == RUNNING)
    eng.pause()
    eng.stop_engine()
    run_for(eng, 1.3)
    assert len(fake.downs) == 1


def test_user_pause_wins_over_auto_pause(app, fake):
    eng = make_engine(on_user_input="pause", resume_after=1, move_enabled=False,
                      scroll_enabled=False, click_fixed=60)
    eng.start_engine()
    assert _wait_for(lambda: eng.state == RUNNING)
    fake.pos = (10, 10)  # the "user" grabs the mouse -> auto-pause
    assert _wait_for(lambda: eng.state == PAUSED)
    assert eng.pause()  # pausing from auto-pause is allowed
    time.sleep(1.6)  # idle longer than resume_after: must NOT auto-resume
    assert eng.state == PAUSED and eng.user_paused
    eng.resume()
    assert _wait_for(lambda: eng.state == RUNNING, 0.2)
    # Auto-pause still works after the user resumed
    time.sleep(1.1)  # past the input grace period
    fake.pos = (300, 300)
    assert _wait_for(lambda: eng.state == PAUSED, 0.5)
    assert not eng.user_paused
    assert _wait_for(lambda: eng.state == RUNNING, 2.0)
    eng.stop_engine()


def test_environment_pause_holds_and_resumes(fake, monkeypatch):
    import core.environment as env
    reasons = ["the screen is locked"] * 5 + [None]
    monkeypatch.setattr(env, "pause_reason",
                        lambda: reasons.pop(0) if reasons else None)
    eng = make_engine()
    eng.start_engine()
    assert _wait_for(lambda: eng.state == PAUSED, 1.0)
    assert _wait_for(lambda: eng.state == RUNNING, 4.0)
    eng.stop_engine(2000)


def test_env_pause_can_be_disabled(fake, monkeypatch):
    import core.environment as env
    monkeypatch.setattr(env, "pause_reason", lambda: "the screen is locked")
    eng = make_engine(env_pause=False)
    eng.start_engine()
    time.sleep(0.4)
    assert eng.state == RUNNING
    eng.stop_engine(2000)


def test_lagged_own_move_is_ignored_within_age(app, fake):
    eng = make_engine()
    eng._expected.append((100, 100, time.monotonic() - 0.3))
    before = eng._user_input_at
    eng.note_mouse_move(100, 100)
    assert eng._user_input_at == before


def test_stale_expected_positions_expire(app, fake):
    eng = make_engine()
    eng._expected.append((100, 100, time.monotonic() - 2.0))
    before = eng._user_input_at
    eng.note_mouse_move(900, 900)
    assert eng._user_input_at > before
    assert not eng._expected


def test_env_resume_refreshes_deadlines(fake, monkeypatch):
    import core.environment as env
    reasons = ["the screen is locked"] * 4 + [None]
    monkeypatch.setattr(env, "pause_reason",
                        lambda: reasons.pop(0) if reasons else None)
    eng = make_engine(click_fixed=1, move_enabled=False, scroll_enabled=False)
    eng.start_engine()
    assert _wait_for(lambda: eng.state == PAUSED, 1.0)
    assert _wait_for(lambda: eng.state == RUNNING, 4.0)
    time.sleep(0.5)
    assert eng.clicks == 0
    time.sleep(0.8)
    assert eng.clicks == 1
    eng.stop_engine(2000)


def test_stop_during_env_pause_does_not_resume(app, fake, monkeypatch):
    import core.environment as env
    monkeypatch.setattr(env, "pause_reason", lambda: "the screen is locked")
    eng = make_engine()
    states = []
    eng.state_changed.connect(states.append)
    eng.start_engine()
    assert _wait_for(lambda: eng.state == PAUSED, 1.0)
    assert eng.stop_engine(2000)
    app.processEvents()
    assert states[-1] == STOPPED
    assert RUNNING not in states[states.index(PAUSED):]
