"""Keeps Shine Up to one running copy: launching it again brings the open window forward."""
import getpass
import re
import sys

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

ACTIVATE = b"activate\n"
OPEN = b"open "
TASK = b"task "
PROJECT = b"project "


def server_name():
    """One name per Windows user, so two people on one PC each get their own copy."""
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return "ShineUp-" + (re.sub(r"[^A-Za-z0-9_-]", "_", user) or "user")


def hand_over(name=None, timeout=500, files=(), task=None, project=None):
    """If Shine Up is already running, ask it to come forward (and open `files`) and return True."""
    socket = QLocalSocket()
    socket.connectToServer(name or server_name())
    if not socket.waitForConnected(timeout):
        return False
    if sys.platform == "win32":
        import ctypes
        # This process was started by the user, so it may let the running copy take the foreground.
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
    message = ACTIVATE + b"".join(OPEN + str(path).encode("utf-8") + b"\n" for path in files)
    if task:
        message += TASK + task.encode("utf-8") + b"\n"
    if project:
        message += PROJECT + str(project).encode("utf-8") + b"\n"
    socket.write(message)
    socket.flush()
    socket.waitForBytesWritten(timeout)
    socket.disconnectFromServer()
    return True


class InstanceServer(QObject):
    """Listens for later launches and emits `activated` for each one."""

    activated = Signal()
    opened = Signal(str)
    task = Signal(str)       # a taskbar Jump List task: new, open, import, present, feedback
    project = Signal(str)    # a presentation picked from the Jump List

    def __init__(self, name=None, parent=None):
        super().__init__(parent)
        self.name = name or server_name()
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not self.server.listen(self.name):
            # A crashed copy can leave a stale name behind; clear it and try once more.
            QLocalServer.removeServer(self.name)
            self.server.listen(self.name)
        self.server.newConnection.connect(self._accept)

    def _accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.pending = b""
            socket.readyRead.connect(lambda s=socket: self._read(s))
            socket.disconnected.connect(socket.deleteLater)
            if socket.bytesAvailable():
                # The message can arrive before readyRead is connected.
                self._read(socket)

    def _read(self, socket):
        data = getattr(socket, "pending", b"") + bytes(socket.readAll())
        *lines, rest = data.split(b"\n")
        socket.pending = rest
        for line in lines:
            if line == ACTIVATE.strip():
                self.activated.emit()
            elif line.startswith(OPEN):
                self.opened.emit(line[len(OPEN):].decode("utf-8", "replace"))
            elif line.startswith(TASK):
                self.task.emit(line[len(TASK):].decode("utf-8", "replace"))
            elif line.startswith(PROJECT):
                self.project.emit(line[len(PROJECT):].decode("utf-8", "replace"))


def bring_forward(window):
    """Restore a minimised window and put it in front of other applications."""
    if window.isMinimized():
        window.setWindowState((window.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
    if not window.isVisible():
        window.show()
    window.raise_()
    window.activateWindow()
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.SetForegroundWindow(int(window.winId()))
