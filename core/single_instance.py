"""Make sure only one WASP runs at a time and let other processes control it.

Launching WASP while it is already running (perhaps hidden in the tray) no
longer starts a second copy that fights over the mouse; instead the running
copy is told what to do (show itself by default). This also powers the
command line switches such as ``python main.py --toggle`` or ``--quit``.
"""

import getpass
import hashlib

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

COMMANDS = ("show", "hide", "toggle-window", "start", "stop", "toggle", "quit")


def _server_name():
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    digest = hashlib.sha1(user.encode("utf-8")).hexdigest()[:12]
    return f"wasp-instance-{digest}"


class SingleInstance(QObject):
    command_received = pyqtSignal(str)

    def __init__(self, parent=None, name=None):
        super().__init__(parent)
        self.name = name or _server_name()
        self._server = None

    def send(self, command, timeout_ms=1000):
        """Send ``command`` to a running instance. Returns True on success."""
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(timeout_ms):
            return False
        socket.write((command + "\n").encode("utf-8"))
        socket.flush()
        # Best-effort: on Unix flush writes synchronously and waitForBytesWritten
        # can report False even though the command was delivered.
        socket.waitForBytesWritten(timeout_ms)
        # Wait for the acknowledgement so the command is not lost
        socket.waitForReadyRead(timeout_ms)
        socket.disconnectFromServer()
        return True

    def listen(self):
        """Become the primary instance. Returns False if that failed."""
        # Someone may already be alive: probe before touching the socket file,
        # otherwise a second launch would steal a live instance's server.
        probe = QLocalSocket()
        probe.connectToServer(self.name)
        if probe.waitForConnected(200):
            probe.disconnectFromServer()
            return False
        # A crashed instance can leave a stale socket file behind (Unix)
        QLocalServer.removeServer(self.name)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_new_connection)
        return self._server.listen(self.name)

    def close(self):
        if self._server is not None:
            self._server.close()
            self._server = None

    def _on_new_connection(self):
        while self._server is not None and self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            conn.readyRead.connect(lambda c=conn: self._read(c))
            conn.disconnected.connect(conn.deleteLater)

    def _read(self, conn):
        while conn.canReadLine():
            command = bytes(conn.readLine()).decode("utf-8", "ignore").strip()
            conn.write(b"ok\n")
            conn.flush()
            if command in COMMANDS:
                self.command_received.emit(command)
