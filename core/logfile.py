"""Persistent, size-rotated log file.

Every status line shown in the window is also appended to ``wasp.log`` so a
session can be reviewed after the app has closed. The file is rotated once it
grows past ``max_bytes`` (``wasp.log`` -> ``wasp.log.1`` -> ... ->
``wasp.log.<backups>``), so it never grows without bound.

Logging is strictly best effort: any OSError (read-only disk, permissions,
file locked by another process, ...) is swallowed. A failed log write must
never take the jiggler down.
"""

import os
import time

from PyQt6.QtCore import QSettings

LOG_NAME = "wasp.log"
MAX_BYTES = 512 * 1024
BACKUPS = 3


def default_path(store=None):
    """Return the log file path: ``wasp.log`` next to the settings file.

    main.py randomises the Qt application/organisation names for stealth, so
    QStandardPaths (which is derived from those names) would point somewhere
    new on every launch. Like core/settings.py, use the fixed "WASP"/"WASP"
    names instead. The INI format is used for the lookup because the native
    Windows format reports a registry key rather than a file path.

    ``store`` may be an existing file-backed QSettings; its directory is used
    instead (lets tests and portable setups keep the log beside their INI).
    """
    if store is None or store.format() != QSettings.Format.IniFormat:
        store = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                          "WASP", "WASP")
    folder = os.path.dirname(os.path.abspath(store.fileName()))
    return os.path.join(folder, LOG_NAME)


class FileLog:
    """Append-only text log with simple size-based rotation."""

    def __init__(self, path, max_bytes=MAX_BYTES, backups=BACKUPS):
        self.path = path
        self.max_bytes = max_bytes
        self.backups = backups
        self._file = None

    def write(self, message):
        """Append ``[HH:MM:SS] message``. Never raises OSError."""
        line = f"[{time.strftime('%H:%M:%S')}] {message}\n"
        try:
            self._rotate_if_needed(len(line.encode("utf-8")))
            if self._file is None:
                self._open()
            self._file.write(line)
            self._file.flush()
        except OSError:
            self._close_quietly()

    def close(self):
        self._close_quietly()

    # ------------------------------------------------------------------
    def _open(self):
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._file = open(self.path, "a", encoding="utf-8")

    def _size(self):
        try:
            return os.path.getsize(self.path)
        except OSError:
            return 0

    def _rotate_if_needed(self, incoming):
        size = self._size()
        if size == 0 or size + incoming <= self.max_bytes:
            return
        self._close_quietly()
        if self.backups <= 0:
            os.remove(self.path)
            return
        for index in range(self.backups - 1, 0, -1):
            src = f"{self.path}.{index}"
            if os.path.exists(src):
                os.replace(src, f"{self.path}.{index + 1}")
        os.replace(self.path, f"{self.path}.1")

    def _close_quietly(self):
        if self._file is None:
            return
        try:
            self._file.close()
        except OSError:
            pass
        self._file = None
