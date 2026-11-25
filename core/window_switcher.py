"""Switch focus to a random open window.

This is a plain helper; timing is handled by the ActivityEngine so that the
switcher starts and stops together with everything else.
"""

import random
import shutil
import subprocess
import sys

try:
    import pygetwindow as gw
except (ImportError, NotImplementedError):
    gw = None

SYSTEM_KEYWORDS = [
    "ProSlacker", "System Configuration", "Display Settings", "Volume Control",
    "Network Diagnostics", "Power Options", "Device Manager", "Windows Update",
    "Security Center", "Performance Monitor", "Task Scheduler",
]

# OS shell windows that should never be "switched to" (matched exactly)
SYSTEM_TITLES = {
    "Program Manager", "Windows Input Experience", "Settings", "Desktop",
    "Microsoft Text Input Application", "NVIDIA GeForce Overlay",
}

IS_LINUX = sys.platform.startswith("linux")


class WindowSwitcher:
    def __init__(self):
        self.ignore_system_windows = True
        self.exclude_titles = set()  # e.g. WASP's own window title
        self._last_title = None

    def availability_problem(self):
        """Return a human readable reason why switching can't work, or None."""
        if IS_LINUX:
            if shutil.which("wmctrl") is None:
                return "wmctrl is not installed (sudo apt-get install wmctrl)"
            return None
        if gw is None:
            if sys.platform == "darwin":
                return "window switching is not supported on macOS yet"
            return "pygetwindow is not installed (pip install pygetwindow)"
        return None

    def _raw_titles(self):
        if IS_LINUX:
            try:
                output = subprocess.check_output(
                    ["wmctrl", "-l"], text=True, timeout=3,
                    stderr=subprocess.DEVNULL)
            except (subprocess.SubprocessError, OSError):
                return []
            titles = []
            for line in output.splitlines():
                parts = line.split(maxsplit=3)
                # Desktop "-1" are sticky windows such as panels/docks
                if len(parts) > 3 and parts[1] != "-1":
                    titles.append(parts[3])
            return titles
        if gw is None:
            return []
        try:
            return gw.getAllTitles()
        except Exception:
            return []

    def get_all_windows(self):
        """Return the titles of windows we are allowed to switch to."""
        titles = []
        for title in self._raw_titles():
            if not title or not title.strip():
                continue
            if title in self.exclude_titles:
                continue
            if self.ignore_system_windows and (
                    title in SYSTEM_TITLES or any(k in title for k in SYSTEM_KEYWORDS)):
                continue
            if title not in titles:
                titles.append(title)
        return titles

    def switch_to_random_window(self):
        """Activate a random window. Returns ``(ok, title_or_error)``."""
        problem = self.availability_problem()
        if problem:
            return False, problem
        windows = self.get_all_windows()
        # Prefer a different window than last time
        choices = [w for w in windows if w != self._last_title] or windows
        if not choices:
            return False, "No windows available to switch to"
        target = random.choice(choices)
        try:
            if IS_LINUX:
                subprocess.run(["wmctrl", "-a", target], timeout=3,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                matches = gw.getWindowsWithTitle(target)
                if not matches:
                    return False, f"Window disappeared: {target}"
                window = matches[0]
                try:
                    window.activate()
                except Exception as exc:
                    # pygetwindow raises "Error code from Windows: 0 - The
                    # operation completed successfully" even on success.
                    if "Error code from Windows: 0" not in str(exc):
                        raise
        except Exception as exc:
            return False, f"Switch failed: {exc}"
        self._last_title = target
        return True, target
