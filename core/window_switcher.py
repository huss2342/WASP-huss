"""Switch focus to a random open window.

This is a plain helper; timing is handled by the ActivityEngine so that the
switcher starts and stops together with everything else.

Windows uses user32 directly through ctypes. A plain SetForegroundWindow call
is frequently refused by the OS "foreground lock" (only the process that owns
the foreground may hand it over), and it fails silently, so after activating
we always check that the target really became the foreground window.
Linux uses ``wmctrl``.
"""

import os
import random
import shutil
import subprocess
import sys
import time

from core.stealth import DISGUISE_TITLES

SYSTEM_KEYWORDS = DISGUISE_TITLES

# OS shell windows that should never be "switched to" (matched exactly)
SYSTEM_TITLES = {
    "Program Manager", "Windows Input Experience", "Settings", "Desktop",
    "Microsoft Text Input Application", "NVIDIA GeForce Overlay",
}

IS_LINUX = sys.platform.startswith("linux")
IS_WINDOWS = sys.platform == "win32"


# ----------------------------------------------------------------------
# Win32 backend
# ----------------------------------------------------------------------
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
SW_RESTORE = 9
GA_ROOTOWNER = 3
DWMWA_CLOAKED = 14

# How long to wait for the activation to land before calling it a failure.
_VERIFY_ATTEMPTS = 10
_VERIFY_DELAY = 0.02

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        _dwmapi = ctypes.WinDLL("dwmapi")
    except OSError:
        _dwmapi = None

    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _sig(fn, restype, *argtypes):
        fn.restype = restype
        fn.argtypes = argtypes
        return fn

    _EnumWindows = _sig(_user32.EnumWindows, wintypes.BOOL, _WNDENUMPROC, wintypes.LPARAM)
    _IsWindow = _sig(_user32.IsWindow, wintypes.BOOL, wintypes.HWND)
    _IsWindowVisible = _sig(_user32.IsWindowVisible, wintypes.BOOL, wintypes.HWND)
    _IsIconic = _sig(_user32.IsIconic, wintypes.BOOL, wintypes.HWND)
    _GetWindowTextLengthW = _sig(_user32.GetWindowTextLengthW, ctypes.c_int, wintypes.HWND)
    _GetWindowTextW = _sig(_user32.GetWindowTextW, ctypes.c_int,
                           wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    _GetWindowLongW = _sig(_user32.GetWindowLongW, wintypes.LONG, wintypes.HWND, ctypes.c_int)
    _GetForegroundWindow = _sig(_user32.GetForegroundWindow, wintypes.HWND)
    _SetForegroundWindow = _sig(_user32.SetForegroundWindow, wintypes.BOOL, wintypes.HWND)
    _BringWindowToTop = _sig(_user32.BringWindowToTop, wintypes.BOOL, wintypes.HWND)
    _ShowWindow = _sig(_user32.ShowWindow, wintypes.BOOL, wintypes.HWND, ctypes.c_int)
    _GetAncestor = _sig(_user32.GetAncestor, wintypes.HWND, wintypes.HWND, wintypes.UINT)
    _GetWindowThreadProcessId = _sig(_user32.GetWindowThreadProcessId, wintypes.DWORD,
                                     wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    _AttachThreadInput = _sig(_user32.AttachThreadInput, wintypes.BOOL,
                              wintypes.DWORD, wintypes.DWORD, wintypes.BOOL)
    _GetCurrentThreadId = _sig(_kernel32.GetCurrentThreadId, wintypes.DWORD)
    if _dwmapi is not None:
        _DwmGetWindowAttribute = _sig(_dwmapi.DwmGetWindowAttribute, ctypes.c_long,
                                      wintypes.HWND, wintypes.DWORD,
                                      ctypes.c_void_p, wintypes.DWORD)

    def _win_is_cloaked(hwnd):
        """UWP/suspended apps can be "visible" yet cloaked (not on screen)."""
        if _dwmapi is None:
            return False
        cloaked = wintypes.DWORD(0)
        hr = _DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked),
                                    ctypes.sizeof(cloaked))
        return hr == 0 and cloaked.value != 0

    def _win_title(hwnd):
        length = _GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        _GetWindowTextW(hwnd, buf, length + 1)
        return buf.value

    def _win_enum_windows():
        """Return ``[(hwnd, title), ...]`` for visible, titled app windows."""
        found = []

        def callback(hwnd, _lparam):
            try:
                if not _IsWindowVisible(hwnd):
                    return True
                if _GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
                    return True
                if _win_is_cloaked(hwnd):
                    return True
                title = _win_title(hwnd)
                if title:
                    found.append((hwnd, title))
            except Exception:
                pass  # never let an exception escape into the C callback
            return True

        _EnumWindows(_WNDENUMPROC(callback), 0)
        return found

    def _win_root(hwnd):
        return _GetAncestor(hwnd, GA_ROOTOWNER) or hwnd

    def _win_is_foreground(hwnd):
        fg = _GetForegroundWindow()
        if not fg:
            return False
        # An owner window with a modal dialog hands activation to the dialog;
        # that still counts as "the app is in front".
        return fg == hwnd or _win_root(fg) == _win_root(hwnd)

    def _win_activate(hwnd):
        """Bring ``hwnd`` to the foreground. Returns ``(ok, error_or_None)``."""
        if not _IsWindow(hwnd):
            return False, "window no longer exists"
        current_tid = _GetCurrentThreadId()
        fg = _GetForegroundWindow()
        fg_tid = _GetWindowThreadProcessId(fg, None) if fg else 0
        attached = False
        try:
            # Joining the foreground thread's input queue lets us take the
            # foreground away from it despite the foreground lock.
            if fg_tid and fg_tid != current_tid:
                attached = bool(_AttachThreadInput(current_tid, fg_tid, True))
            if _IsIconic(hwnd):
                _ShowWindow(hwnd, SW_RESTORE)
            _BringWindowToTop(hwnd)
            _SetForegroundWindow(hwnd)
        finally:
            if attached:
                _AttachThreadInput(current_tid, fg_tid, False)

        for _ in range(_VERIFY_ATTEMPTS):
            if _win_is_foreground(hwnd):
                return True, None
            time.sleep(_VERIFY_DELAY)
        return False, "foreground lock: Windows refused to bring the window to the front"
else:
    def _win_enum_windows():
        return []

    def _win_activate(hwnd):
        return False, "not running on Windows"


class WindowSwitcher:
    def __init__(self):
        self.ignore_system_windows = True
        self.exclude_titles = set()  # e.g. WASP's own window title
        self.exclude_config = set()  # user's "never switch to" list (settings)
        self._last_title = None

    def availability_problem(self):
        """Return a human readable reason why switching can't work, or None."""
        if IS_LINUX:
            if os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland":
                return "window switching needs X11 - Wayland is not supported"
            if shutil.which("wmctrl") is None:
                return "wmctrl is not installed (sudo apt-get install wmctrl)"
            return None
        if IS_WINDOWS:
            return None
        if sys.platform == "darwin":
            return "window switching is not supported on macOS yet"
        return f"window switching is not supported on {sys.platform}"

    def _raw_windows(self):
        """Return ``[(title, handle), ...]``; handle is None on Linux."""
        if IS_LINUX:
            try:
                output = subprocess.check_output(
                    ["wmctrl", "-l"], text=True, timeout=3,
                    stderr=subprocess.DEVNULL)
            except (subprocess.SubprocessError, OSError):
                return []
            windows = []
            for line in output.splitlines():
                parts = line.split(maxsplit=3)
                # Desktop "-1" are sticky windows such as panels/docks
                if len(parts) > 3 and parts[1] != "-1":
                    windows.append((parts[3], None))
            return windows
        if IS_WINDOWS:
            try:
                return [(title, hwnd) for hwnd, title in _win_enum_windows()]
            except Exception:
                return []
        return []

    def _allowed(self, title):
        if not title or not title.strip():
            return False
        if title in self.exclude_titles or title in self.exclude_config:
            return False
        if self.ignore_system_windows and (
                title in SYSTEM_TITLES or any(k in title for k in SYSTEM_KEYWORDS)):
            return False
        return True

    def _candidates(self):
        """Return ``{title: handle}`` (insertion ordered) of switchable windows."""
        candidates = {}
        for title, handle in self._raw_windows():
            if self._allowed(title) and title not in candidates:
                candidates[title] = handle
        return candidates

    def get_all_windows(self):
        """Return the titles of windows we are allowed to switch to."""
        return list(self._candidates())

    def switch_to_random_window(self):
        """Activate a random window. Returns ``(ok, title_or_error)``."""
        problem = self.availability_problem()
        if problem:
            return False, problem
        candidates = self._candidates()
        windows = list(candidates)
        # Prefer a different window than last time
        choices = [w for w in windows if w != self._last_title] or windows
        if not choices:
            return False, "No windows available to switch to"
        target = random.choice(choices)
        try:
            if IS_LINUX:
                done = subprocess.run(["wmctrl", "-a", target], timeout=3,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if done.returncode != 0:
                    return False, f"wmctrl could not activate ({target})"
            else:
                ok, error = _win_activate(candidates[target])
                if not ok:
                    return False, f"{error} ({target})"
        except Exception as exc:
            return False, f"Switch failed: {exc}"
        self._last_title = target
        return True, target
