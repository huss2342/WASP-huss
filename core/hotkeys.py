"""System-wide hotkeys.

Hotkeys are stored in Qt's portable text format ("Ctrl+Alt+S", "F9") so they
can be edited with a normal QKeySequenceEdit. A pynput keyboard listener runs
in the background and matches key presses against them.

We deliberately do NOT use ``pynput.keyboard.GlobalHotKeys``: it compares the
*character* produced by a key, which on Windows/macOS changes when Ctrl/Alt
are held (Ctrl+Alt+S never matches "s"). Instead every key is normalised to a
stable id using its virtual-key code where possible.
"""

import sys
import threading
import time

from PyQt6.QtCore import QObject, pyqtSignal

MODIFIERS = ("ctrl", "alt", "shift", "cmd")

# pynput Key names -> our canonical names
_KEY_ALIASES = {
    "ctrl_l": "ctrl", "ctrl_r": "ctrl",
    "alt_l": "alt", "alt_r": "alt", "alt_gr": "alt",
    "shift_l": "shift", "shift_r": "shift",
    "cmd_l": "cmd", "cmd_r": "cmd",
}

# Qt portable-text tokens -> our canonical names
_QT_TOKENS = {
    "space": "space", "esc": "esc", "escape": "esc", "tab": "tab",
    "return": "enter", "enter": "enter", "backspace": "backspace",
    "del": "delete", "delete": "delete", "ins": "insert", "insert": "insert",
    "home": "home", "end": "end", "pgup": "page_up", "pgdown": "page_down",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "pause": "pause", "print": "print_screen", "scrolllock": "scroll_lock",
    "menu": "menu",
}

# macOS virtual key codes for letters and digits (ANSI layout)
_MAC_VK = {
    0x00: "a", 0x01: "s", 0x02: "d", 0x03: "f", 0x04: "h", 0x05: "g",
    0x06: "z", 0x07: "x", 0x08: "c", 0x09: "v", 0x0B: "b", 0x0C: "q",
    0x0D: "w", 0x0E: "e", 0x0F: "r", 0x10: "y", 0x11: "t", 0x12: "1",
    0x13: "2", 0x14: "3", 0x15: "4", 0x16: "6", 0x17: "5", 0x19: "9",
    0x1A: "7", 0x1C: "8", 0x1D: "0", 0x1F: "o", 0x20: "u", 0x22: "i",
    0x23: "p", 0x25: "l", 0x26: "j", 0x28: "k", 0x2D: "n", 0x2E: "m",
}


def parse_hotkey(text, platform=sys.platform):
    """Convert Qt portable text ("Ctrl+Alt+S") into ``(frozenset(mods), key)``.

    Returns ``None`` for an empty or unsupported hotkey.
    """
    if not text:
        return None
    text = text.split(",")[0].strip()  # only the first chord is used
    if not text:
        return None
    if text.endswith("++"):  # the "+" key itself
        parts = text[:-2].split("+") + ["+"]
    else:
        parts = text.split("+")
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        return None

    mods = set()
    for token in parts[:-1]:
        t = token.lower()
        if t == "ctrl":
            # Qt calls the macOS Command key "Ctrl" in portable text
            mods.add("cmd" if platform == "darwin" else "ctrl")
        elif t == "meta":
            mods.add("ctrl" if platform == "darwin" else "cmd")
        elif t == "alt":
            mods.add("alt")
        elif t == "shift":
            mods.add("shift")
        else:
            return None

    key = parts[-1].lower()
    if len(key) == 1:
        pass
    elif key[0] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        pass
    elif key in _QT_TOKENS:
        key = _QT_TOKENS[key]
    else:
        return None
    return frozenset(mods), key


def normalize_key(name=None, char=None, vk=None, platform=sys.platform):
    """Return a canonical id for a pressed key.

    ``name`` is set for special keys (pynput ``Key`` members), otherwise
    ``char``/``vk`` describe a normal key.
    """
    if name:
        return _KEY_ALIASES.get(name, name)

    if vk is not None:
        if platform.startswith("win"):
            if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
                return chr(vk).lower()
            if 0x70 <= vk <= 0x87:  # VK_F1..VK_F24
                return f"f{vk - 0x6F}"
        elif platform == "darwin":
            if vk in _MAC_VK:
                return _MAC_VK[vk]
        else:  # X11: vk is the keysym
            if 0x41 <= vk <= 0x5A or 0x61 <= vk <= 0x7A or 0x30 <= vk <= 0x39:
                return chr(vk).lower()

    if char:
        if len(char) == 1 and ord(char) < 32:  # Ctrl+letter control chars
            return chr(ord(char) + 96)
        return char.lower()
    if vk is not None:
        return f"vk{vk}"
    return None


def _key_parts(key):
    """Extract (name, char, vk) from a pynput key object."""
    name = getattr(key, "name", None)
    if name is not None and not hasattr(key, "char"):
        # pynput.keyboard.Key enum member
        return name, None, None
    return None, getattr(key, "char", None), getattr(key, "vk", None)


class HotkeyManager(QObject):
    """Listens for global hotkeys and reports user keyboard activity."""

    triggered = pyqtSignal(str)       # settings key, e.g. "hotkey_toggle"
    status = pyqtSignal(str)

    # A modifier that has not been seen for this long is considered released
    # (protects against "stuck" modifiers after Ctrl+Alt+Del, Win+L, ...).
    STALE_MODIFIER_SECONDS = 5.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bindings = {}
        self._listener = None
        self._mouse_listener = None
        self._lock = threading.Lock()
        self._mods_down = {}
        self._keys_down = {}
        self._suspended = False
        self.on_user_input = None      # optional callable(), any thread
        self.on_mouse_move = None      # optional callable(x, y), any thread
        self.error = None

    # ----------------------------------------------------------------- API
    def set_hotkeys(self, mapping):
        """``mapping``: {action: "Ctrl+Alt+S"}. Invalid entries are ignored."""
        bindings = {}
        for action, text in mapping.items():
            parsed = parse_hotkey(text)
            if parsed:
                bindings[action] = parsed
        with self._lock:
            self._bindings = bindings

    def set_suspended(self, suspended):
        """Temporarily ignore hotkeys (e.g. while the user records a new one)."""
        self._suspended = suspended

    def is_running(self):
        return self._listener is not None and self._listener.is_alive()

    def start(self):
        if self.is_running():
            return True
        try:
            from pynput import keyboard
            self._listener = keyboard.Listener(
                on_press=self._on_press, on_release=self._on_release)
            self._listener.daemon = True
            self._listener.start()
            try:
                from pynput import mouse
                self._mouse_listener = mouse.Listener(
                    on_move=self._on_mouse_move,
                    on_click=self._on_mouse_event,
                    on_scroll=self._on_mouse_event)
                self._mouse_listener.daemon = True
                self._mouse_listener.start()
            except Exception as exc:
                self._mouse_listener = None
                self.status.emit(f"Mouse tracking unavailable: {exc}")
            self.error = None
            return True
        except Exception as exc:  # no X server, no permission, ...
            self._listener = None
            self.error = str(exc)
            self.status.emit(f"Global hotkeys unavailable: {exc}")
            return False

    def stop(self):
        listener, self._listener = self._listener, None
        mouse_listener, self._mouse_listener = self._mouse_listener, None
        for owned in (listener, mouse_listener):
            if owned is not None:
                try:
                    owned.stop()
                    if owned is not threading.current_thread():
                        owned.join(1.0)
                except Exception:
                    pass

    def _on_mouse_move(self, x, y):
        if self._suspended:
            return
        if self.on_mouse_move is not None:
            self.on_mouse_move(x, y)
        elif self.on_user_input is not None:
            self.on_user_input()

    def _on_mouse_event(self, *args):
        if self._suspended:
            return
        if self.on_user_input is not None:
            self.on_user_input()

    # ------------------------------------------------------------ internals
    def _active_modifiers(self, now):
        mods = {m for m, t in self._mods_down.items()
                if now - t < self.STALE_MODIFIER_SECONDS}
        if sys.platform.startswith("win"):
            mods = self._verify_windows_modifiers(mods)
        return frozenset(mods)

    @staticmethod
    def _verify_windows_modifiers(mods):
        try:
            import ctypes
            state = ctypes.windll.user32.GetAsyncKeyState
            vk = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12}
            checked = set()
            for mod in mods:
                if mod == "cmd":
                    if state(0x5B) & 0x8000 or state(0x5C) & 0x8000:
                        checked.add(mod)
                elif state(vk[mod]) & 0x8000:
                    checked.add(mod)
            return checked
        except Exception:
            return mods

    def _on_press(self, key):
        try:
            now = time.monotonic()
            kid = normalize_key(*_key_parts(key))
            if kid is None:
                return
            if kid in MODIFIERS:
                self._mods_down[kid] = now
            else:
                repeat = (kid in self._keys_down
                          and now - self._keys_down[kid] < self.STALE_MODIFIER_SECONDS)
                self._keys_down[kid] = now
                if not repeat and not self._suspended:
                    combo = (self._active_modifiers(now), kid)
                    with self._lock:
                        actions = [a for a, b in self._bindings.items() if b == combo]
                    for action in actions:
                        self.triggered.emit(action)
            callback = self.on_user_input
            if callback is not None:
                callback()
        except Exception:
            # Never let an exception kill the listener thread
            pass

    def _on_release(self, key):
        try:
            kid = normalize_key(*_key_parts(key))
            self._mods_down.pop(kid, None)
            self._keys_down.pop(kid, None)
        except Exception:
            pass
