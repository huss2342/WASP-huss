"""Locate bundled resource files (icons, license, ...) independent of the CWD."""

import os
import sys

# Repo root = parent of the ``core`` package directory.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(name):
    """Return the absolute path of resource ``name``, or None if not found.

    Looks in the PyInstaller bundle directory (``sys._MEIPASS``) first,
    then in the repository root.
    """
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(meipass)
    candidates.append(_REPO_ROOT)
    for base in candidates:
        path = os.path.join(base, name)
        if os.path.exists(path):
            return path
    return None
