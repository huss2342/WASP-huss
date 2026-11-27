import argparse
import os
import random
import signal
import sys
import threading

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from core.resources import resource_path
from core.single_instance import SingleInstance

APP_NAMES = [
    "System Configuration",
    "Display Settings",
    "Volume Control",
    "Network Diagnostics",
    "Canva",
    "Adobe Photoshop 2025",
    "Adobe Acrobat Reader",
    "Visual Studio Code",
    "ChatGPT",
]

ORG_NAMES = ["Microsoft", "Apple", "Google", "Amazon", "Adobe", "Canva", "OpenAI"]
ORG_DOMAINS = ["microsoft.com", "apple.com", "google.com", "amazon.com",
               "adobe.com", "canva.com", "openai.com"]


class WASP(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        # Random names for the process list
        self.setApplicationName(random.choice(APP_NAMES))
        self.setOrganizationName(random.choice(ORG_NAMES))
        self.setOrganizationDomain(random.choice(ORG_DOMAINS))
        # We decide when to quit (the window may be hidden in the tray)
        self.setQuitOnLastWindowClosed(False)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="wasp",
        description="WASP - Workplace Activity Simulation Program. If WASP is already "
                    "running, these options control the running copy instead of "
                    "starting a new one.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--start", dest="command", action="store_const", const="start",
                       help="start activity (launches WASP if needed)")
    group.add_argument("--stop", dest="command", action="store_const", const="stop",
                       help="stop activity")
    group.add_argument("--toggle", dest="command", action="store_const", const="toggle",
                       help="start or stop activity (launches WASP if needed)")
    group.add_argument("--show", dest="command", action="store_const", const="show",
                       help="show the window (default)")
    group.add_argument("--hide", dest="command", action="store_const", const="hide",
                       help="hide the window to the tray")
    group.add_argument("--quit", dest="command", action="store_const", const="quit",
                       help="quit a running WASP completely")
    parser.add_argument("--hidden", action="store_true",
                        help="when launching, start hidden in the tray")
    return parser.parse_args(argv)


def _install_signal_handlers(window):
    """Ctrl+C / kill in a terminal quits cleanly instead of leaving threads."""
    def handler(*_args):
        QTimer.singleShot(0, window.quit_app)

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                signal.signal(sig, handler)
            except (ValueError, OSError):
                pass
    # Python only runs signal handlers when it gets control back from Qt
    timer = QTimer()
    timer.timeout.connect(lambda: None)
    timer.start(300)
    return timer


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    command = args.command or "show"

    app = WASP(sys.argv)

    # Is WASP already running? Then just forward the command and exit.
    instance = SingleInstance()
    if instance.send(command):
        print(f"WASP is already running - sent '{command}'.")
        return 0
    if command in ("stop", "quit"):
        print("WASP is not running.")
        return 0
    if not instance.listen():
        print("Warning: could not register single-instance server; "
              "remote commands (--toggle, --quit, ...) will not reach this copy.")

    from gui.main_window import MainWindow
    from gui.styles import MAIN_STYLE
    from core.settings import Settings

    app.setStyleSheet(MAIN_STYLE)
    icon_path = resource_path("icon.ico")
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))

    # Import pyautogui on the main thread (macOS prefers this) and turn
    # failures into a readable message instead of a silent exit.
    control_error = None
    try:
        import importlib
        importlib.import_module("pyautogui")
    except BaseException as exc:  # mouseinfo calls sys.exit() without tkinter
        control_error = str(exc) or exc.__class__.__name__

    settings = Settings()
    window = MainWindow(settings, instance)
    if control_error:
        window.update_status(
            f"⚠️ Mouse/keyboard control unavailable: {control_error}. "
            "On Linux install python3-tk (sudo apt-get install python3-tk python3-dev).")

    start_hidden = args.hidden or command == "hide" or settings["start_hidden"]
    if not (start_hidden and window.tray.available):
        window.show()

    if command in ("start", "toggle") or settings["start_active"]:
        QTimer.singleShot(300, window.start_activity)

    app.signal_timer = _install_signal_handlers(window)  # keep a reference

    exit_code = app.exec()
    window.shutdown()

    # Last line of defence: never leave a zombie process behind. If anything
    # is still running (e.g. a stuck system call) exit hard.
    lingering = [t for t in threading.enumerate()
                 if t is not threading.main_thread() and not t.daemon]
    if window.engine.isRunning() or lingering:
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:  # None in windowed (no console) builds
                stream.flush()
        os._exit(exit_code)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
