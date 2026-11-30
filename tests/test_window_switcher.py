import sys
from types import SimpleNamespace

import pytest

from core import window_switcher as ws
from core.window_switcher import WindowSwitcher

on_windows = pytest.mark.skipif(sys.platform != "win32", reason="Win32 only")


def make_switcher(monkeypatch, windows, platform="win32"):
    """Switcher whose window list is ``windows`` = [(title, handle), ...]."""
    monkeypatch.setattr(ws, "IS_WINDOWS", platform == "win32")
    monkeypatch.setattr(ws, "IS_LINUX", platform == "linux")
    sw = WindowSwitcher()
    monkeypatch.setattr(sw, "_raw_windows", lambda: list(windows))
    return sw


# ----------------------------------------------------------------------
# Title filtering
# ----------------------------------------------------------------------
def test_filters_system_titles_keywords_blanks_and_duplicates(monkeypatch):
    sw = make_switcher(monkeypatch, [
        ("Notepad", 1),
        ("", 2),
        ("   ", 3),
        ("Program Manager", 4),
        ("Settings", 5),
        ("Device Manager - Something", 6),
        ("Notepad", 7),
        ("Chrome", 8),
    ])
    assert sw.get_all_windows() == ["Notepad", "Chrome"]


def test_duplicate_title_keeps_first_handle(monkeypatch):
    sw = make_switcher(monkeypatch, [("Notepad", 1), ("Notepad", 7)])
    assert sw._candidates() == {"Notepad": 1}


def test_exclude_titles(monkeypatch):
    sw = make_switcher(monkeypatch, [("WASP", 1), ("Editor", 2)])
    sw.exclude_titles.add("WASP")
    assert sw.get_all_windows() == ["Editor"]


def test_exclude_config_filters_titles(monkeypatch):
    sw = make_switcher(monkeypatch, [("Outlook", 1), ("Editor", 2), ("Teams", 3)])
    sw.exclude_config = {"Outlook", "Teams"}
    assert sw.get_all_windows() == ["Editor"]


def test_exclude_config_unions_with_exclude_titles(monkeypatch):
    sw = make_switcher(monkeypatch, [("WASP", 1), ("Outlook", 2), ("Editor", 3)])
    sw.exclude_titles.add("WASP")
    sw.exclude_config = {"Outlook"}
    assert sw.get_all_windows() == ["Editor"]
    # Clearing the config list must not drop the manual exclusion
    sw.exclude_config = set()
    assert sw.get_all_windows() == ["Outlook", "Editor"]


def test_exclude_config_is_exact_match(monkeypatch):
    sw = make_switcher(monkeypatch, [("Outlook - Inbox", 1), ("Outlook", 2)])
    sw.exclude_config = {"Outlook"}
    assert sw.get_all_windows() == ["Outlook - Inbox"]


def test_switch_never_picks_excluded(monkeypatch):
    monkeypatch.setattr(ws, "_win_activate", lambda h: (True, None))
    sw = make_switcher(monkeypatch, [("Outlook", 1)])
    sw.exclude_config = {"Outlook"}
    assert sw.switch_to_random_window() == (False, "No windows available to switch to")


def test_system_windows_allowed_when_not_ignored(monkeypatch):
    sw = make_switcher(monkeypatch, [("Program Manager", 1), ("Editor", 2)])
    sw.ignore_system_windows = False
    assert sw.get_all_windows() == ["Program Manager", "Editor"]


# ----------------------------------------------------------------------
# switch_to_random_window return shape
# ----------------------------------------------------------------------
def test_switch_success_returns_title_and_uses_handle(monkeypatch):
    calls = []
    monkeypatch.setattr(ws, "_win_activate", lambda h: (calls.append(h), (True, None))[1])
    sw = make_switcher(monkeypatch, [("Editor", 42)])
    assert sw.switch_to_random_window() == (True, "Editor")
    assert calls == [42]


def test_switch_reports_foreground_lock(monkeypatch):
    monkeypatch.setattr(ws, "_win_activate",
                        lambda h: (False, "foreground lock: refused"))
    sw = make_switcher(monkeypatch, [("Editor", 42)])
    ok, info = sw.switch_to_random_window()
    assert ok is False
    assert info.startswith("foreground lock:")
    assert "Editor" in info
    # A failed switch must not count as the "last" window
    assert sw._last_title is None


def test_switch_exception_becomes_error(monkeypatch):
    def boom(_h):
        raise OSError("kaboom")
    monkeypatch.setattr(ws, "_win_activate", boom)
    sw = make_switcher(monkeypatch, [("Editor", 42)])
    assert sw.switch_to_random_window() == (False, "Switch failed: kaboom")


def test_switch_no_windows(monkeypatch):
    sw = make_switcher(monkeypatch, [("Program Manager", 1)])
    assert sw.switch_to_random_window() == (False, "No windows available to switch to")


def test_switch_prefers_a_different_window(monkeypatch):
    monkeypatch.setattr(ws, "_win_activate", lambda h: (True, None))
    sw = make_switcher(monkeypatch, [("A", 1), ("B", 2)])
    first = sw.switch_to_random_window()[1]
    for _ in range(10):
        ok, title = sw.switch_to_random_window()
        assert ok and title != first
        first = title


def test_switch_single_window_repeats(monkeypatch):
    monkeypatch.setattr(ws, "_win_activate", lambda h: (True, None))
    sw = make_switcher(monkeypatch, [("A", 1)])
    assert sw.switch_to_random_window() == (True, "A")
    assert sw.switch_to_random_window() == (True, "A")


def test_unsupported_platform_reports_problem(monkeypatch):
    monkeypatch.setattr(ws, "IS_WINDOWS", False)
    monkeypatch.setattr(ws, "IS_LINUX", False)
    monkeypatch.setattr(ws.sys, "platform", "darwin")
    sw = WindowSwitcher()
    assert "macOS" in sw.availability_problem()
    ok, info = sw.switch_to_random_window()
    assert ok is False and "macOS" in info


def test_linux_parses_wmctrl(monkeypatch):
    monkeypatch.setattr(ws, "IS_WINDOWS", False)
    monkeypatch.setattr(ws, "IS_LINUX", True)
    output = ("0x01 0 host Terminal\n"
              "0x02 -1 host Panel\n"
              "0x03 1 host Firefox - Page title\n")
    monkeypatch.setattr(ws.subprocess, "check_output", lambda *a, **k: output)
    sw = WindowSwitcher()
    assert sw.get_all_windows() == ["Terminal", "Firefox - Page title"]


def test_linux_switch_uses_wmctrl(monkeypatch):
    monkeypatch.setattr(ws.shutil, "which", lambda name: "/usr/bin/wmctrl")
    runs = []
    monkeypatch.setattr(ws.subprocess, "run",
                        lambda cmd, **k: runs.append(cmd) or SimpleNamespace(returncode=0))
    sw = make_switcher(monkeypatch, [("Terminal", None)], platform="linux")
    assert sw.switch_to_random_window() == (True, "Terminal")
    assert runs == [["wmctrl", "-a", "Terminal"]]


def test_linux_switch_failure_is_reported(monkeypatch):
    monkeypatch.setattr(ws.shutil, "which", lambda name: "/usr/bin/wmctrl")
    monkeypatch.setattr(ws.subprocess, "run", lambda cmd, **k: SimpleNamespace(returncode=1))
    sw = make_switcher(monkeypatch, [("Terminal", None)], platform="linux")
    ok, info = sw.switch_to_random_window()
    assert ok is False and "wmctrl" in info


def test_linux_wayland_is_unsupported(monkeypatch):
    monkeypatch.setattr(ws, "IS_LINUX", True)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setattr(ws.shutil, "which", lambda name: "/usr/bin/wmctrl")
    assert "Wayland" in WindowSwitcher().availability_problem()


# ----------------------------------------------------------------------
# Real Win32 calls
# ----------------------------------------------------------------------
@on_windows
def test_win32_no_availability_problem():
    assert WindowSwitcher().availability_problem() is None


@on_windows
def test_win32_enum_windows_shape():
    windows = ws._win_enum_windows()
    assert isinstance(windows, list)
    for hwnd, title in windows:
        assert hwnd
        assert isinstance(title, str) and title
        assert ws._IsWindowVisible(hwnd)
        assert not ws._GetWindowLongW(hwnd, ws.GWL_EXSTYLE) & ws.WS_EX_TOOLWINDOW


@on_windows
def test_win32_activate_invalid_handle_fails():
    ok, error = ws._win_activate(0x7FFFFFF0)
    assert ok is False
    assert "no longer exists" in error


@on_windows
def test_win32_activate_current_foreground_succeeds():
    fg = ws._GetForegroundWindow()
    if not fg:
        pytest.skip("no foreground window (headless session)")
    assert ws._win_activate(fg) == (True, None)


@on_windows
def test_win32_activate_reports_foreground_lock_when_not_applied(monkeypatch):
    # Simulate Windows silently refusing the switch.
    monkeypatch.setattr(ws, "_IsWindow", lambda h: True)
    monkeypatch.setattr(ws, "_IsIconic", lambda h: False)
    monkeypatch.setattr(ws, "_BringWindowToTop", lambda h: True)
    monkeypatch.setattr(ws, "_SetForegroundWindow", lambda h: True)
    monkeypatch.setattr(ws, "_win_is_foreground", lambda h: False)
    monkeypatch.setattr(ws, "_VERIFY_DELAY", 0)
    ok, error = ws._win_activate(12345)
    assert ok is False
    assert error.startswith("foreground lock:")


@on_windows
def test_win32_activate_restores_minimized_and_detaches(monkeypatch):
    calls = []
    monkeypatch.setattr(ws, "_IsWindow", lambda h: True)
    monkeypatch.setattr(ws, "_GetForegroundWindow", lambda: 999)
    monkeypatch.setattr(ws, "_GetWindowThreadProcessId", lambda h, p: 77)
    monkeypatch.setattr(ws, "_GetCurrentThreadId", lambda: 11)
    monkeypatch.setattr(ws, "_AttachThreadInput",
                        lambda a, b, attach: calls.append(("attach", a, b, bool(attach))) or True)
    monkeypatch.setattr(ws, "_IsIconic", lambda h: True)
    monkeypatch.setattr(ws, "_ShowWindow", lambda h, cmd: calls.append(("show", h, cmd)))
    monkeypatch.setattr(ws, "_BringWindowToTop", lambda h: True)
    monkeypatch.setattr(ws, "_SetForegroundWindow", lambda h: calls.append(("fg", h)) or True)
    monkeypatch.setattr(ws, "_win_is_foreground", lambda h: True)
    assert ws._win_activate(5) == (True, None)
    assert calls == [
        ("attach", 11, 77, True),
        ("show", 5, ws.SW_RESTORE),
        ("fg", 5),
        ("attach", 11, 77, False),
    ]
