"""Start WASP automatically when the user logs in.

One small public API, ``is_enabled()`` / ``set_enabled(bool)``, backed by the
native per-user mechanism of each platform:

* Windows - a value named ``WASP`` under
  ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``.
* Linux   - an XDG autostart entry ``$XDG_CONFIG_HOME/autostart/wasp.desktop``
  (``~/.config`` when the variable is unset).
* macOS   - a LaunchAgent ``~/Library/LaunchAgents/com.wasp.autostart.plist``
  with ``RunAtLoad``. The file is only written/removed; launchd picks it up at
  the next login, so nothing is loaded or started right now.

Nothing here needs administrator rights.
"""

import os
import plistlib
import sys
from pathlib import Path

APP_NAME = "WASP"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
DESKTOP_FILE = "wasp.desktop"
PLIST_LABEL = "com.wasp.autostart"

_MAIN_SCRIPT = Path(__file__).resolve().parent.parent / "main.py"


# ---------------------------------------------------------------------------
# What to launch
# ---------------------------------------------------------------------------

def launch_args():
    """Program + arguments that start WASP, all as absolute paths.

    A frozen build (PyInstaller etc.) is its own executable. From source we run
    ``main.py`` with the current interpreter - on Windows with ``pythonw.exe``
    next to it so no console window pops up at login.
    """
    if getattr(sys, "frozen", False):
        return [os.path.abspath(sys.executable)]
    python = os.path.abspath(sys.executable)
    if sys.platform == "win32":
        folder, name = os.path.split(python)
        if name.lower() == "python.exe":
            candidate = os.path.join(folder, "pythonw.exe")
            if os.path.exists(candidate):
                python = candidate
    return [python, str(_MAIN_SCRIPT)]


def windows_command(args=None):
    """Command line for the Run key; every part double-quoted."""
    return " ".join(f'"{part}"' for part in (args or launch_args()))


def _desktop_quote(arg):
    # Desktop Entry spec: quote with "..." and backslash-escape " ` $ \
    escaped = "".join("\\" + ch if ch in '"`$\\' else ch for ch in arg)
    # A literal % must be doubled so it is not read as a field code
    return '"' + escaped.replace("%", "%%") + '"'


def desktop_exec(args=None):
    return " ".join(_desktop_quote(part) for part in (args or launch_args()))


# ---------------------------------------------------------------------------
# Windows: registry Run key
# ---------------------------------------------------------------------------

def _winreg():
    import winreg
    return winreg


def _win_is_enabled():
    reg = _winreg()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_READ) as key:
            value, _kind = reg.QueryValueEx(key, APP_NAME)
    except OSError:
        return False
    return bool(value)


def _win_set_enabled(enabled):
    reg = _winreg()
    if enabled:
        with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
            reg.SetValueEx(key, APP_NAME, 0, reg.REG_SZ, windows_command())
        return
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
            reg.DeleteValue(key, APP_NAME)
    except FileNotFoundError:
        pass  # already gone


# ---------------------------------------------------------------------------
# Linux: XDG autostart .desktop entry
# ---------------------------------------------------------------------------

def _home():
    return Path.home()


def desktop_path():
    base = os.environ.get("XDG_CONFIG_HOME", "").strip()
    # The spec says to ignore a relative XDG_CONFIG_HOME
    config = Path(base) if base and os.path.isabs(base) else _home() / ".config"
    return config / "autostart" / DESKTOP_FILE


def desktop_entry(args=None):
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "Comment=Start WASP when you log in\n"
        f"Exec={desktop_exec(args)}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def _linux_is_enabled():
    return desktop_path().is_file()


def _linux_set_enabled(enabled):
    path = desktop_path()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(desktop_entry(), encoding="utf-8")
    else:
        path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# macOS: LaunchAgent plist (file only, not loaded now)
# ---------------------------------------------------------------------------

def plist_path():
    return _home() / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"


def plist_data(args=None):
    return {
        "Label": PLIST_LABEL,
        "ProgramArguments": list(args or launch_args()),
        "RunAtLoad": True,
        "ProcessType": "Interactive",
    }


def _mac_is_enabled():
    return plist_path().is_file()


def _mac_set_enabled(enabled):
    path = plist_path()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            plistlib.dump(plist_data(), fh)
    else:
        path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _backend():
    if sys.platform == "win32":
        return _win_is_enabled, _win_set_enabled
    if sys.platform == "darwin":
        return _mac_is_enabled, _mac_set_enabled
    return _linux_is_enabled, _linux_set_enabled


def is_enabled():
    """True when WASP is registered to start at login."""
    return _backend()[0]()


def set_enabled(enabled):
    """Register (True) or unregister (False) WASP to start at login.

    Raises OSError if the platform refuses the change.
    """
    _backend()[1](bool(enabled))
