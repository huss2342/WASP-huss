import os

# Must be set before Qt is imported anywhere: run all GUI tests headless.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """One QApplication for the whole test run (Qt allows only one)."""
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


@pytest.fixture(autouse=True)
def isolated_stats_store(tmp_path, monkeypatch):
    """Keep MainWindow's lifetime counters out of the real user store."""
    from PyQt6.QtCore import QSettings

    import gui.main_window as main_window

    path = str(tmp_path / "stats.ini")
    monkeypatch.setattr(main_window, "_open_stats_store",
                        lambda: QSettings(path, QSettings.Format.IniFormat))
    return path
