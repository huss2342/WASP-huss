from core.hotkeys import normalize_key, parse_hotkey
from gui.widgets import validate_hotkey


def test_parse_simple_and_combos():
    assert parse_hotkey("F9", "linux") == (frozenset(), "f9")
    assert parse_hotkey("Ctrl+Alt+S", "linux") == (frozenset({"ctrl", "alt"}), "s")
    assert parse_hotkey("Shift+F12", "win32") == (frozenset({"shift"}), "f12")
    assert parse_hotkey("Ctrl+PgUp", "linux") == (frozenset({"ctrl"}), "page_up")


def test_parse_macos_swaps_ctrl_and_meta():
    assert parse_hotkey("Ctrl+H", "darwin") == (frozenset({"cmd"}), "h")
    assert parse_hotkey("Meta+H", "darwin") == (frozenset({"ctrl"}), "h")


def test_parse_rejects_empty_and_unknown():
    assert parse_hotkey("", "linux") is None
    assert parse_hotkey("Ctrl+Hyper+X", "linux") is None
    assert parse_hotkey("Ctrl+VolumeUp", "linux") is None


def test_normalize_modifiers():
    assert normalize_key(name="ctrl_l") == "ctrl"
    assert normalize_key(name="alt_gr") == "alt"
    assert normalize_key(name="f9") == "f9"


def test_normalize_windows_ctrl_alt_letter_uses_vk():
    # With Ctrl+Alt held, Windows reports no usable char - only the vk code.
    assert normalize_key(char=None, vk=0x53, platform="win32") == "s"
    assert normalize_key(char="\x13", vk=0x53, platform="win32") == "s"


def test_normalize_control_characters():
    assert normalize_key(char="\x08", vk=None, platform="linux") == "h"


def test_normalize_x11_keysym():
    assert normalize_key(char="S", vk=0x53, platform="linux") == "s"
    assert normalize_key(char="s", vk=0x73, platform="linux") == "s"


def test_normalize_macos_keycode():
    assert normalize_key(char="\xdf", vk=0x01, platform="darwin") == "s"


def test_validate_hotkey():
    assert validate_hotkey("F9") is None
    assert validate_hotkey("Ctrl+Alt+S") is None
    assert validate_hotkey("") is None  # disabled
    assert validate_hotkey("S")  # would fire while typing
    assert validate_hotkey("Shift+S")  # capital letters


def test_mouse_events_route_to_take_over_callbacks():
    from core.hotkeys import HotkeyManager
    mgr = HotkeyManager()
    keys, moves = [], []
    mgr.on_user_input = lambda: keys.append(1)
    mgr.on_mouse_move = lambda x, y: moves.append((x, y))
    mgr._on_mouse_event(0, 0, 1, True)
    mgr._on_mouse_move(3, 4)
    assert keys == [1] and moves == [(3, 4)]
    mgr._suspended = True
    mgr._on_mouse_move(5, 6)
    mgr._on_mouse_event(0, 0, 1, True)
    assert keys == [1] and moves == [(3, 4)]


def test_stale_key_press_does_not_suppress_hotkey():
    import time
    from types import SimpleNamespace
    from core.hotkeys import HotkeyManager
    mgr = HotkeyManager()
    mgr.set_hotkeys({"hotkey_toggle": "F9"})
    fired = []
    mgr.triggered.connect(fired.append)
    mgr._keys_down["f9"] = time.monotonic() - 10  # the release was missed
    mgr._on_press(SimpleNamespace(name="f9"))
    assert fired == ["hotkey_toggle"]
    mgr._on_press(SimpleNamespace(name="f9"))  # fresh press: genuine repeat
    assert fired == ["hotkey_toggle"]
