import os

# Version resolution order (first non-empty value wins):
#   1. core/version.txt - written by CI from the release tag (e.g. "v0.0.7")
#   2. VERSION at the repository root - the committed source of truth
#   3. "0.0.0" - compares older than any release tag, so an unversioned
#      checkout still sees updates.
# A leading "v" is stripped so VERSION is always bare ("0.1.0").
_FALLBACK_VERSION = "0.0.0"

_CORE_DIR = os.path.dirname(os.path.abspath(__file__))
_VERSION_FILES = (
    os.path.join(_CORE_DIR, "version.txt"),
    os.path.join(os.path.dirname(_CORE_DIR), "VERSION"),
)


def _read_version(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read().strip().lstrip("vV").strip()
    except OSError:
        return None
    return text or None


def _resolve_version():
    for path in _VERSION_FILES:
        version = _read_version(path)
        if version:
            return version
    return _FALLBACK_VERSION


VERSION = _resolve_version()

# GitHub repository used by the About tab and the update checker.
REPO = "huss2342/WASP-huss"
