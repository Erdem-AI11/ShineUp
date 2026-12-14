"""Phone remote: a phone that scans a QR code turns the slides, blanks the screen and reads the notes.

Shine Up and the phone meet on a Supabase Realtime broadcast channel named after a random token.
Only the QR code carries the token, in the address's #part, which a browser sends to no server.
Nothing is stored: messages pass through the channel and are gone. The first phone that says
hello becomes the remote; another phone that opens the same code is told the remote is taken.

A host (the single-screen show or Live Control) gives:
    phone_state()      -> {"slide", "total", "mode", "end", "notes", "elapsed", "thumb_key"}
    phone_thumbnail()  -> QImage of the slide, asked for only when thumb_key changes
    phone_action(name) -> "next", "previous", "black" or "white" from the phone
"""
import base64
import json
import secrets

from PySide6.QtCore import QBuffer, QIODevice, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage

from app.poll_items import KEY

REMOTE_PAGE = "https://erdem-ai11.github.io/ShineUp/r/"
SOCKET = f"wss://fiykzrspqpibppsijkvk.supabase.co/realtime/v1/websocket?apikey={KEY}&vsn=1.0.0"
ACTIONS = ("next", "previous", "black", "white")
NOTES_LIMIT = 6000


def _socket():
    from PySide6.QtWebSockets import QWebSocket
    return QWebSocket()


def encode_thumbnail(image):
    """A small JPEG of the slide as a data address the phone page can show."""
    if image is None or image.isNull():
        return ""
    image = image.scaled(480, 480, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    for quality in (72, 55, 40):
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.convertToFormat(QImage.Format.Format_RGB32).save(buffer, "JPEG", quality)
        data = bytes(buffer.data())
        if len(data) < 90_000:
            break
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


class PhoneRemote(QObject):
    """One pairing: a token, a channel, and the phone that took it first."""
    changed = Signal()

    def __init__(self, host, parent=None, socket_factory=None):
        super().__init__(parent)
        self.host = host
        self.token = secrets.token_hex(16)
        self.topic = f"realtime:shineup-remote-{self.token}"
        self.status = "connecting"      # connecting, waiting, paired, offline, stopped
        self.phone = None               # the id of the phone that is the remote
        self.factory = socket_factory or _socket
        self.socket = None
        self.joined = False
        self.ref = 0
        self.join_ref = None
        self.sent_state = None
        self.sent_thumb = None
        self.beat = QTimer(self)
        self.beat.setInterval(25_000)       # the server drops a socket that stays quiet for a minute
        self.beat.timeout.connect(self.heartbeat)
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.connect_socket)
        self.watch = QTimer(self)
        self.watch.setInterval(300)         # the phone follows the slide, the screen mode and the notes
        self.watch.timeout.connect(self.push_state)
        self.connect_socket()

    # ----- what the QR code opens ----------------------------------------------------------------
    def address(self):
        return f"{REMOTE_PAGE}#{self.token}"

    def set_status(self, status):
        if status != self.status:
            self.status = status
            self.changed.emit()

    # ----- the socket ----------------------------------------------------------------------------
    def connect_socket(self):
        if self.status == "stopped":
            return
        old, self.socket = self.socket, None
        if old is not None:
            old.abort()
            old.deleteLater()
        self.joined = False
        socket = self.socket = self.factory()
        socket.connected.connect(lambda: self.opened(socket))
        socket.disconnected.connect(lambda: self.closed(socket))
        socket.errorOccurred.connect(lambda *_: self.closed(socket))
        socket.textMessageReceived.connect(lambda text: self.received(socket, text))
        socket.open(QUrl(SOCKET))

    def next_ref(self):
        self.ref += 1
        return str(self.ref)

    def write(self, message):
        if self.socket is not None:
            self.socket.sendTextMessage(json.dumps(message, ensure_ascii=False))

    def opened(self, socket):
        if socket is not self.socket:
            return
        self.join_ref = self.next_ref()
        self.write({"topic": self.topic, "event": "phx_join", "ref": self.join_ref, "join_ref": self.join_ref,
                    "payload": {"config": {"broadcast": {"self": False, "ack": False},
                                           "presence": {"key": ""}, "private": False}}})

    def closed(self, socket):
        if socket is not self.socket or self.status == "stopped":
            return
        self.joined = False
        self.beat.stop()
        self.watch.stop()
        self.set_status("offline")
        if not self.retry.isActive():
            self.retry.start(3000)

    def heartbeat(self):
        self.write({"topic": "phoenix", "event": "heartbeat", "payload": {}, "ref": self.next_ref()})

    def send(self, payload):
        if self.joined:
            self.write({"topic": self.topic, "event": "broadcast", "ref": self.next_ref(), "join_ref": self.join_ref,
                        "payload": {"type": "broadcast", "event": "m", "payload": payload}})

    def received(self, socket, text):
        if socket is not self.socket:
            return
        try:
            message = json.loads(text)
        except ValueError:
            return
        event = message.get("event")
        payload = message.get("payload") or {}
        if event == "phx_reply" and message.get("ref") == self.join_ref:
            if payload.get("status") != "ok":
                self.closed(socket)
                return
            self.joined = True
            self.beat.start()
            self.watch.start()
            self.set_status("paired" if self.phone else "waiting")
            self.sent_state = self.sent_thumb = None
            self.send({"t": "here"})          # a phone that opened the page first says hello now
        elif event == "broadcast" and payload.get("event") == "m":
            self.handle(payload.get("payload") or {})
        elif event in ("phx_error", "phx_close") and message.get("topic") == self.topic:
            self.closed(socket)

    # ----- the phone ------------------------------------------------------------------------------
    def handle(self, message):
        kind, phone = message.get("t"), str(message.get("id") or "")[:64]
        if not phone or self.status == "stopped":
            return
        if kind == "hello":
            if self.phone is None:
                self.phone = phone
                self.set_status("paired")
            if phone == self.phone:
                self.send({"t": "welcome", "to": phone})
                self.sent_state = self.sent_thumb = None
                self.push_state()
            else:
                self.send({"t": "busy", "to": phone})
        elif kind == "cmd" and phone == self.phone and message.get("do") in ACTIONS:
            self.host.phone_action(message["do"])
            self.push_state()

    def push_state(self):
        if not self.joined or self.phone is None:
            return
        try:
            state = dict(self.host.phone_state())
        except RuntimeError:          # the show closed under us
            return
        thumb_key = state.pop("thumb_key", None)
        elapsed = state.pop("elapsed", None)
        state["notes"] = str(state.get("notes") or "")[:NOTES_LIMIT]
        if state == self.sent_state and thumb_key == self.sent_thumb:
            return
        message = {"t": "state", "to": self.phone, **state}
        if elapsed is not None:
            message["elapsed"] = int(elapsed)
        if thumb_key != self.sent_thumb:
            try:
                message["thumb"] = encode_thumbnail(self.host.phone_thumbnail())
            except Exception:
                message["thumb"] = ""
        self.sent_state, self.sent_thumb = state, thumb_key
        self.send(message)

    def stop(self):
        """The show ended or the remote was turned off: the phone says so, and the token is spent."""
        if self.status == "stopped":
            return
        if self.joined:
            self.send({"t": "bye"})
            if self.socket is not None:
                self.socket.flush()
        self.status = "stopped"
        self.joined = False
        for timer in (self.beat, self.retry, self.watch):
            timer.stop()
        if self.socket is not None:
            socket, self.socket = self.socket, None
            socket.close()
            socket.deleteLater()
        self.changed.emit()


# ----- for a host ------------------------------------------------------------------------------------
def phone_remote(host):
    remote = host.__dict__.get("_phone_remote")
    return remote if remote is not None and remote.status != "stopped" else None


def open_phone_remote(host, parent=None):
    """Shows the QR code; makes the pairing the first time."""
    remote = phone_remote(host)
    if remote is None:
        remote = host._phone_remote = PhoneRemote(host, parent or host)
    show_phone_card(parent or host, remote)
    return remote


def stop_phone_remote(host):
    remote = host.__dict__.pop("_phone_remote", None)
    if remote is not None:
        remote.stop()


def show_phone_card(parent, remote):
    from PySide6.QtCore import QRectF, QSize
    from PySide6.QtGui import QColor, QFont, QPainter
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

    from app.core import msg
    from app.import_dialogs import _Card
    from app.qr import paint_qr

    dialog = _Card(parent, 380)
    c = dialog.colors
    dialog.setStyleSheet(dialog.styleSheet() + f"""
        QLabel#phoneStatus {{ color: {c['muted']}; font-size: 10pt; }}
        QLabel#phoneStatus[ok="true"] {{ color: #22a861; font-weight: 600; }}
    """)
    layout = dialog.body_layout((26, 22, 26, 20))
    title = QLabel(str(msg("Phone remote")))
    title.setObjectName("cardTitle")
    layout.addWidget(title)
    layout.addSpacing(4)
    note = QLabel(str(msg("Scan the QR code with your phone's camera. The first phone that opens it becomes the remote.")))
    note.setObjectName("cardMuted")
    note.setWordWrap(True)
    layout.addWidget(note)
    layout.addSpacing(16)

    class Code(QWidget):
        def sizeHint(self):
            return QSize(208, 208)

        def paintEvent(self, event):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            box = QRectF(0, 0, 208, 208)
            box.moveCenter(QRectF(self.rect()).center())
            if remote.status in ("waiting", "paired"):
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#ffffff"))
                painter.drawRoundedRect(box, 8, 8)
                paint_qr(painter, box.adjusted(10, 10, -10, -10), remote.address(), "#111111", "#ffffff")
                if remote.status == "paired":
                    painter.setBrush(QColor(255, 255, 255, 215))
                    painter.drawRoundedRect(box, 8, 8)
                    painter.setPen(QColor("#22a861"))
                    painter.setFont(QFont("Segoe UI", 54, QFont.Weight.DemiBold))
                    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, "✓")
            else:
                painter.setPen(QColor(c["line"]))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 8, 8)

    code = Code()
    code.setFixedHeight(208)
    layout.addWidget(code)
    layout.addSpacing(12)
    status = QLabel()
    status.setObjectName("phoneStatus")
    status.setAlignment(Qt.AlignmentFlag.AlignCenter)
    status.setWordWrap(True)
    layout.addWidget(status)
    layout.addSpacing(6)
    privacy = QLabel(str(msg("Your notes and a small picture of the slide go only to that phone; nothing is stored.")))
    privacy.setObjectName("cardMuted")
    privacy.setWordWrap(True)
    privacy.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(privacy)
    layout.addSpacing(18)
    buttons = QHBoxLayout()
    buttons.setSpacing(8)
    turn_off = QPushButton(str(msg("Turn off the phone remote")))
    turn_off.setObjectName("cardSecondary")
    buttons.addWidget(turn_off)
    buttons.addStretch()
    close = QPushButton(str(msg("Close")))
    close.setObjectName("cardPrimary")
    close.setDefault(True)
    buttons.addWidget(close)
    layout.addLayout(buttons)

    host = remote.host

    def refresh():
        texts = {"connecting": "Connecting…", "waiting": "Waiting for the phone…",
                 "paired": "Phone connected ✓", "offline": "No internet connection", "stopped": ""}
        status.setText(str(msg(texts[remote.status])) if texts[remote.status] else "")
        status.setProperty("ok", remote.status == "paired")
        status.style().unpolish(status)
        status.style().polish(status)
        turn_off.setVisible(remote.status == "paired")
        code.update()

    def connected():
        refresh()
        if remote.status == "paired" and dialog.isVisible() and not getattr(dialog, "closing", False):
            dialog.closing = True
            QTimer.singleShot(1300, dialog.accept)    # the tick, then back to the slides

    remote.changed.connect(connected)
    dialog.finished.connect(lambda _: remote.changed.disconnect(connected))
    close.clicked.connect(dialog.accept)
    turn_off.clicked.connect(lambda: (stop_phone_remote(host), dialog.accept()))
    refresh()
    dialog.closing = remote.status == "paired"     # opened again while paired: stays until closed
    dialog.exec()
