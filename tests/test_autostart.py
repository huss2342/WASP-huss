"""Start-at-login: per-platform backends and the Settings tab wiring.

Nothing here touches the real registry, ~/.config or ~/Library: winreg is
replaced by an in-memory fake and file locations point into tmp_path.
"""
import os
import plistlib
import sys

import pytest
from PyQt6.QtCore import QSettings

import core.autostart as autostart
from core.settings import DEFAULTS, Settings


# --- fake winreg -------------------------------------------------------------

class FakeKey:
    def __init__(self, store, path):
        self.store, self.path = store, path

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeWinreg:
    HKEY_CURRENT_USER = "HKCU"
    KEY_READ = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self):
        self.keys = {}  # (hive, path) -> {name: value}

    def OpenKey(self, hive, path, reserved=0, access=0):
        if (hive, path) not in self.keys:
            raise FileNotFoundError(path)
        return FakeKey(self.keys[(hive, path)], path)

    def CreateKeyEx(self, hive, path, reserved=0, access=0):
        return FakeKey(self.keys.setdefault((hive, path), {}), path)

    def QueryValueEx(self, key, name):
        if name not in key.store:
            raise FileNotFoundError(name)
        return key.store[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        key.store[name] = value

    def DeleteValue(self, key, name):
        if name not in key.store:
            raise FileNotFoundError(name)
        del key.store[name]

    def run_values(self):
        return self.keys.get((self.HKEY_CURRENT_USER, autostart.RUN_KEY), {})


@pytest.fixture
def fake_reg(monkeypatch):
    reg = FakeWinreg()
    monkeypatch.setattr(autostart, "_winreg", lambda: reg)
    return reg


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(autostart, "_home", lambda: home)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    return home


# --- launch command ----------------------------------------------------------

def test_launch_args_from_source_runs_main_py(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    args = autostart.launch_args()
    assert len(args) == 2
    assert os.path.isabs(args[0]) and os.path.isabs(args[1])
    assert os.path.basename(args[1]) == "main.py"
    assert os.path.isfile(args[1])


def test_launch_args_frozen_uses_executable(monkeypatch, tmp_path):
    exe = str(tmp_path / "WASP.exe")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", exe)
    assert autostart.launch_args() == [exe]


def test_windows_prefers_pythonw(monkeypatch, tmp_path):
    (tmp_path / "python.exe").write_text("")
    (tmp_path / "pythonw.exe").write_text("")
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    assert os.path.basename(autostart.launch_args()[0]) == "pythonw.exe"


def test_windows_command_quotes_every_part():
    cmd = autostart.windows_command([r"C:\Program Files\Py\pythonw.exe", r"C:\my apps\main.py"])
    assert cmd == r'"C:\Program Files\Py\pythonw.exe" "C:\my apps\main.py"'


def test_desktop_exec_quotes_and_escapes():
    line = autostart.desktop_exec(["/opt/my app/python", '/home/u/we$ird "x"/main.py'])
    assert line == '"/opt/my app/python" "/home/u/we\\$ird \\"x\\"/main.py"'


# --- Windows backend ---------------------------------------------------------

def test_windows_disabled_when_clean(fake_reg):
    assert autostart._win_is_enabled() is False
    autostart._win_set_enabled(False)  # removing nothing is fine
    assert autostart._win_is_enabled() is False


def test_windows_roundtrip(fake_reg):
    autostart._win_set_enabled(True)
    assert autostart._win_is_enabled() is True
    assert fake_reg.run_values()["WASP"] == autostart.windows_command()
    assert fake_reg.run_values()["WASP"].startswith('"')
    autostart._win_set_enabled(False)
    assert autostart._win_is_enabled() is False
    assert "WASP" not in fake_reg.run_values()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows dispatch")
def test_public_api_uses_registry_on_windows(fake_reg):
    assert autostart.is_enabled() is False
    autostart.set_enabled(True)
    assert autostart.is_enabled() is True and "WASP" in fake_reg.run_values()
    autostart.set_enabled(False)
    assert autostart.is_enabled() is False


# --- Linux backend -----------------------------------------------------------

def test_linux_disabled_when_clean(fake_home):
    assert autostart._linux_is_enabled() is False
    autostart._linux_set_enabled(False)
    assert autostart._linux_is_enabled() is False


def test_linux_roundtrip_default_config_dir(fake_home):
    autostart._linux_set_enabled(True)
    path = fake_home / ".config" / "autostart" / "wasp.desktop"
    assert path.is_file() and autostart._linux_is_enabled() is True
    text = path.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in text
    assert "X-GNOME-Autostart-enabled=true" in text
    assert f"Exec={autostart.desktop_exec()}\n" in text
    autostart._linux_set_enabled(False)
    assert not path.exists() and autostart._linux_is_enabled() is False


def test_linux_respects_xdg_config_home(fake_home, tmp_path, monkeypatch):
    xdg = tmp_path / "xdg"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    autostart._linux_set_enabled(True)
    assert (xdg / "autostart" / "wasp.desktop").is_file()
    assert not (fake_home / ".config").exists()


def test_linux_ignores_relative_xdg_config_home(fake_home, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative/dir")
    assert autostart.desktop_path() == fake_home / ".config" / "autostart" / "wasp.desktop"


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux dispatch")
def test_public_api_uses_desktop_file_on_linux(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert autostart.is_enabled() is False
    autostart.set_enabled(True)
    assert (tmp_path / "autostart" / "wasp.desktop").is_file()
    autostart.set_enabled(False)
    assert autostart.is_enabled() is False


# --- macOS backend -----------------------------------------------------------

def test_mac_disabled_when_clean(fake_home):
    assert autostart._mac_is_enabled() is False
    autostart._mac_set_enabled(False)
    assert autostart._mac_is_enabled() is False


def test_mac_roundtrip(fake_home):
    autostart._mac_set_enabled(True)
    path = fake_home / "Library" / "LaunchAgents" / "com.wasp.autostart.plist"
    assert path.is_file() and autostart._mac_is_enabled() is True
    with open(path, "rb") as fh:
        data = plistlib.load(fh)
    assert data["Label"] == "com.wasp.autostart"
    assert data["RunAtLoad"] is True
    assert data["ProgramArguments"] == autostart.launch_args()
    autostart._mac_set_enabled(False)
    assert not path.exists() and autostart._mac_is_enabled() is False


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS dispatch")
def test_public_api_uses_launch_agent_on_mac(fake_home):
    assert autostart.is_enabled() is False
    autostart.set_enabled(True)
    assert autostart.plist_path().is_file()
    autostart.set_enabled(False)
    assert autostart.is_enabled() is False


# --- Settings tab wiring -------------------------------------------------------

def test_autostart_default_is_off():
    assert DEFAULTS["autostart"] is False


class TabWin:
    """Just enough of MainWindow for _sync_autostart."""

    def __init__(self, settings):
        self.settings = settings
        self.messages = []

    def update_status(self, message):
        self.messages.append(message)


@pytest.fixture
def tab_win(tmp_path):
    settings = Settings(QSettings(os.path.join(tmp_path, "t.ini"), QSettings.Format.IniFormat))
    return TabWin(settings)


@pytest.fixture
def fake_backend(monkeypatch):
    state = {"enabled": False, "calls": [], "fail": False}

    def set_enabled(value):
        state["calls"].append(value)
        if state["fail"]:
            raise PermissionError("access denied")
        state["enabled"] = value

    monkeypatch.setattr(autostart, "is_enabled", lambda: state["enabled"])
    monkeypatch.setattr(autostart, "set_enabled", set_enabled)
    return state


def test_tab_reads_os_state_without_writing(tab_win, fake_backend):
    from gui.tabs.settings_tab import _sync_autostart
    fake_backend["enabled"] = True
    _sync_autostart(tab_win)
    assert tab_win.settings["autostart"] is True
    assert fake_backend["calls"] == []


def test_tab_toggle_calls_backend_and_reports(tab_win, fake_backend):
    from gui.tabs.settings_tab import _sync_autostart
    _sync_autostart(tab_win)
    tab_win.settings.set("autostart", True)
    assert fake_backend["calls"] == [True] and fake_backend["enabled"] is True
    tab_win.settings.set("autostart", False)
    assert fake_backend["calls"] == [True, False]
    assert len(tab_win.messages) == 2
    tab_win.settings.set("notifications", False)  # other keys ignored
    assert fake_backend["calls"] == [True, False]


def test_tab_reports_backend_failure(tab_win, fake_backend):
    from gui.tabs.settings_tab import _sync_autostart
    _sync_autostart(tab_win)
    fake_backend["fail"] = True
    tab_win.settings.set("autostart", True)
    assert "access denied" in tab_win.messages[-1]
