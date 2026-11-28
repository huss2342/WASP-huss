import os
import re

from PyQt6.QtCore import QSettings

from core import logfile
from core.logfile import FileLog, default_path

LINE_RE = re.compile(r"^\[\d{2}:\d{2}:\d{2}\] (.*)$")


def _lines(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read().splitlines()


def test_write_format_and_flush(tmp_path):
    path = os.path.join(tmp_path, "sub", "dir", "wasp.log")
    log = FileLog(path)
    log.write("hello")
    log.write("Found 3 windows • ünïcode")
    # Flushed on every write: readable before close.
    lines = _lines(path)
    assert [LINE_RE.match(line).group(1) for line in lines] == [
        "hello", "Found 3 windows • ünïcode"]
    log.close()


def test_appends_across_instances(tmp_path):
    path = os.path.join(tmp_path, "wasp.log")
    first = FileLog(path)
    first.write("one")
    first.close()
    second = FileLog(path)
    second.write("two")
    second.close()
    assert [LINE_RE.match(line).group(1) for line in _lines(path)] == ["one", "two"]


def test_rotation_keeps_three_backups(tmp_path):
    path = os.path.join(tmp_path, "wasp.log")
    log = FileLog(path, max_bytes=40)
    # Each line is ~25 bytes, so every write after the first rotates.
    for i in range(6):
        log.write(f"message {i}")
    log.close()

    assert _lines(path)[0].endswith("message 5")
    assert _lines(path + ".1")[0].endswith("message 4")
    assert _lines(path + ".2")[0].endswith("message 3")
    assert _lines(path + ".3")[0].endswith("message 2")
    assert not os.path.exists(path + ".4")


def test_no_rotation_under_limit(tmp_path):
    path = os.path.join(tmp_path, "wasp.log")
    log = FileLog(path, max_bytes=10_000)
    for i in range(5):
        log.write(f"m{i}")
    log.close()
    assert len(_lines(path)) == 5
    assert not os.path.exists(path + ".1")


def test_default_max_bytes_is_about_512kb():
    assert FileLog("x").max_bytes == 512 * 1024
    assert FileLog("x").backups == 3


def test_default_path_is_stable_and_beside_settings():
    first = default_path()
    second = default_path()
    assert first == second
    assert os.path.basename(first) == "wasp.log"
    expected_dir = os.path.dirname(os.path.abspath(QSettings(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope,
        "WASP", "WASP").fileName()))
    assert os.path.dirname(first) == expected_dir


def test_default_path_ignores_randomised_app_names(qapp):
    org, app = qapp.organizationName(), qapp.applicationName()
    try:
        before = default_path()
        qapp.setOrganizationName("Xq7Random")
        qapp.setApplicationName("Zz9Random")
        assert default_path() == before
    finally:
        qapp.setOrganizationName(org)
        qapp.setApplicationName(app)


def test_default_path_uses_ini_store_directory(tmp_path):
    store = QSettings(os.path.join(tmp_path, "t.ini"), QSettings.Format.IniFormat)
    assert default_path(store) == os.path.join(
        os.path.abspath(tmp_path), logfile.LOG_NAME)


def test_unwritable_path_does_not_raise(tmp_path):
    blocker = os.path.join(tmp_path, "not_a_dir")
    with open(blocker, "w") as fh:
        fh.write("x")
    # Parent "directory" is a regular file -> makedirs/open raise OSError.
    log = FileLog(os.path.join(blocker, "wasp.log"))
    log.write("must not crash")
    log.write("still fine")
    log.close()


def test_write_error_mid_stream_is_swallowed(tmp_path):
    class Broken:
        def write(self, _):
            raise OSError("disk full")

        def flush(self):
            pass

        def close(self):
            raise OSError("close failed too")

    log = FileLog(os.path.join(tmp_path, "wasp.log"))
    log._file = Broken()
    log.write("boom")  # no exception
    log.write("recovers")
    log.close()
    assert _lines(os.path.join(tmp_path, "wasp.log"))[-1].endswith("recovers")
