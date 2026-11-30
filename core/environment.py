"""Detect screen lock / fullscreen foreground apps so WASP yields the desk.

Injected input during a lock screen or a game/presentation is both useless
and a detection signal, so the engine holds paused while one is detected.
Every probe is best-effort: a missing tool or API means "no problem".
"""

import os
import subprocess
import sys
import time

_CACHE = {}
_TTL = 1.0


def pause_reason():
    """Human readable reason to hold paused, or None. Cached for ~1 s."""
    now = time.monotonic()
    hit = _CACHE.get("r")
    if hit is not None and now - hit[0] < _TTL:
        return hit[1]
    reason = _detect()
    _CACHE["r"] = (now, reason)
    return reason


def _detect():
    try:
        if sys.platform == "win32":
            return _windows_reason()
        if sys.platform.startswith("linux"):
            return _linux_reason()
        if sys.platform == "darwin":
            return _macos_reason()
    except Exception:
        return None
    return None


def _run(cmd, timeout=0.5):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _desktop_name(user32, handle):
    import ctypes
    buf = ctypes.create_unicode_buffer(256)
    needed = ctypes.c_ulong()
    if user32.GetUserObjectInformationW(handle, 2, buf, ctypes.sizeof(buf),
                                        ctypes.byref(needed)):
        return buf.value
    return None


def _windows_reason():
    import ctypes
    import ctypes.wintypes as wt
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    h_input = u.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not h_input:
        return "the screen is locked"
    try:
        h_thread = u.GetThreadDesktop(k.GetCurrentThreadId())
        input_name = _desktop_name(u, h_input)
        thread_name = _desktop_name(u, h_thread)
        if input_name and thread_name and input_name != thread_name:
            return "the screen is locked"
    finally:
        u.CloseDesktop(h_input)

    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return None
    rect = wt.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(rect))
    monitor = u.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
                    ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]

    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if u.GetMonitorInfoW(monitor, ctypes.byref(info)):
        m = info.rcMonitor
        if (rect.left <= m.left and rect.top <= m.top
                and rect.right >= m.right and rect.bottom >= m.bottom):
            return "a fullscreen app is in front"
    return None


def _linux_reason():
    try:
        session = os.environ.get("XDG_SESSION_ID")
        if session:
            done = _run(["loginctl", "show-session", session, "-p", "LockedHint", "--value"])
            if done.returncode == 0 and done.stdout.strip() == "yes":
                return "the screen is locked"
        root = _run(["xprop", "-root", "_NET_ACTIVE_WINDOW"])
        if root.returncode != 0:
            return None
        wid = root.stdout.strip().split()[-1]
        state = _run(["xprop", "-id", wid, "_NET_WM_STATE"])
        if state.returncode == 0 and "_NET_WM_STATE_FULLSCREEN" in state.stdout:
            return "a fullscreen app is in front"
    except Exception:
        return None
    return None


def _macos_reason():
    try:
        done = _run(["ioreg", "-n", "Root", "-d", "1", "-w", "0"])
        if done.returncode == 0 and '"CGSSessionScreenIsLocked" = Yes' in done.stdout:
            return "the screen is locked"
    except Exception:
        return None
    return None
