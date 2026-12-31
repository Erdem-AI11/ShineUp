"""The phone and this computer speaking to each other directly, when they are on the same network.

What a hand moves (the laser, a 3D model) should be on the screen at once, and the way over the internet takes too long for
that. A web page may open such a line only by WebRTC. Windows' own web view (app/widgets/web_view.py) has all of it, so a
page of our own runs there unseen, holds the line and passes on what it hears through a socket inside this computer. The two
ends find each other with one message each way over the remote's own channel. No other server takes part. Where it does not
work (another network, one that keeps its guests apart, no WebView2) everything goes on over the internet."""
import json
import re
import secrets

from PySide6.QtCore import QObject, QRect, Qt, QTimer, QUrl, Signal
from PySide6.QtNetwork import QHostAddress, QTcpServer

MOST_SDP = 20_000
PLACES = 16                 # at most so many places where this computer may be found

PAGE = """<!DOCTYPE html><meta charset="utf-8"><script>
let pc = null, turn = 0;
const line = new WebSocket("ws://127.0.0.1:%PORT%/%NAME%");
const say = (what) => { if (line.readyState === 1) line.send(JSON.stringify(what)); };
line.onmessage = async (event) => {
  const offer = JSON.parse(event.data).offer, mine = ++turn;
  if (pc) pc.close();
  const here = pc = new RTCPeerConnection({ iceServers: [] });
  here.ondatachannel = (arrival) => {
    const channel = arrival.channel;
    channel.onopen = () => { if (mine === turn) say({ open: true }); };
    channel.onclose = () => { if (mine === turn) say({ open: false }); };
    channel.onmessage = (message) => { if (mine === turn && typeof message.data === "string") line.send(message.data); };
  };
  try {
    await here.setRemoteDescription({ type: "offer", sdp: offer });
    await here.setLocalDescription(await here.createAnswer());
    if (here.iceGatheringState !== "complete")
      await new Promise((done) => { here.onicegatheringstatechange = () => { if (here.iceGatheringState === "complete") done(); }; setTimeout(done, 1000); });
    if (mine === turn) say({ answer: here.localDescription.sdp });
  } catch (_) { say({ open: false }); }
};
</script>"""


def named(sdp, addresses):
    """The web view hides this computer's addresses behind made-up names, which a phone may fail to look up. The phone that
    holds the QR code's key gets the addresses themselves."""
    lines, given = [], set()
    for line in sdp.split("\r\n"):
        parts = line.split(" ")
        if line.startswith("a=candidate:") and len(parts) > 5 and parts[4].endswith(".local"):
            for address in addresses:
                key = (address, parts[5])
                if key not in given and len(given) < PLACES:
                    given.add(key)
                    # Every place needs a number of its own.
                    lines.append(" ".join([f"a=candidate:{9000 + len(given)}", *parts[1:4], address, *parts[5:]]))
        lines.append(line)
    return "\r\n".join(lines)


class DirectLine(QObject):
    answered = Signal(str)          # what the phone needs to find this computer
    heard = Signal(dict)            # a message that came directly
    changed = Signal(bool)          # the line is open, or gone

    def __init__(self, parent=None):
        super().__init__(parent)
        self.window = self.box = self.line = self.offer = None
        self.name, self.open = secrets.token_hex(16), False
        self.pages = QTcpServer(self)
        self.pages.newConnection.connect(self.meet)
        from PySide6.QtWebSockets import QWebSocketServer
        self.sockets = QWebSocketServer("ShineUp", QWebSocketServer.SslMode.NonSecureMode, self)
        self.sockets.newConnection.connect(self.joined)

    def start(self, offer):
        """Answers a phone's offer; False when this computer can not."""
        from app import web_slides
        if not isinstance(offer, str) or not offer.startswith("v=0") or len(offer) > MOST_SDP or not web_slides.available():
            return False
        self.offer = offer
        if self.line is not None:
            self.ask()
        elif self.window is None:
            inside = QHostAddress(QHostAddress.SpecialAddress.LocalHost)
            if not self.sockets.listen(inside, 0) or not self.pages.listen(inside, 0):
                self.stop()
                return False
            self.show_page(f"http://127.0.0.1:{self.pages.serverPort()}/{self.name}")
        return True

    def show_page(self, address):
        from PySide6.QtWidgets import QWidget
        from app.widgets.web_view import WebBox
        window = self.window = QWidget(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        window.setGeometry(QRect(-9000, -9000, 64, 64))             # beside every screen
        self.box = WebBox(window)
        self.box.setGeometry(window.rect())
        self.box.failed.connect(lambda _why: QTimer.singleShot(0, self, self.stop))
        window.show()
        self.box.open(lambda view: view.setUrl(QUrl(address)))
        if self.box is not None and self.box.view is not None:
            self.box.view.loadingChanged.connect(lambda _about: self.box is not None and self.box.asking.stop())

    # ----- the page and its socket, inside this computer -----------------------------------------------------------------
    def meet(self):
        while self.pages.hasPendingConnections():
            line = self.pages.nextPendingConnection()
            line.heard = b""
            line.readyRead.connect(lambda one=line: self.hand_out(one))
            line.disconnected.connect(line.deleteLater)
            if line.bytesAvailable():
                self.hand_out(line)

    def hand_out(self, line):
        line.heard += bytes(line.readAll())
        if len(line.heard) > 65536:
            line.abort()
            return
        if b"\r\n\r\n" not in line.heard:
            return
        right = line.heard.split(b"\r\n", 1)[0].split(b" ")[1:2] == [b"/" + self.name.encode()]
        body = PAGE.replace("%PORT%", str(self.sockets.serverPort())).replace("%NAME%", self.name).encode() if right else b""
        line.write((f"HTTP/1.1 {'200 OK' if right else '404 Not Found'}\r\nContent-Type: text/html; charset=utf-8\r\n"
                    f"Content-Length: {len(body)}\r\nCache-Control: no-store\r\nContent-Security-Policy: default-src 'none'; "
                    f"script-src 'unsafe-inline'; connect-src ws://127.0.0.1:{self.sockets.serverPort()}\r\nConnection: close\r\n\r\n").encode() + body)
        line.disconnectFromHost()

    def joined(self):
        while self.sockets.hasPendingConnections():
            line = self.sockets.nextPendingConnection()
            if self.line is not None or line.requestUrl().path() != "/" + self.name:
                line.abort()
                line.deleteLater()
                continue
            self.line = line
            line.textMessageReceived.connect(self.read)
            line.disconnected.connect(self.lost)
            self.ask()

    def ask(self):
        offer, self.offer = self.offer, None
        if offer:
            self.set_open(False)
            self.line.sendTextMessage(json.dumps({"offer": offer}))

    def lost(self):
        QTimer.singleShot(0, self, self.stop)

    def set_open(self, now):
        if now != self.open:
            self.open = now
            self.changed.emit(now)

    def read(self, text):
        try:
            message = json.loads(text)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        if "answer" in message:
            from app.phone_remote import local_addresses
            self.answered.emit(named(re.sub(r"\r?\n", "\r\n", str(message["answer"])), local_addresses()))
        elif "open" in message and "t" not in message:
            self.set_open(bool(message["open"]))
        elif "t" in message:
            self.heard.emit(message)

    def stop(self):
        self.set_open(False)
        self.offer = None
        line, self.line = self.line, None
        if line is not None:
            line.disconnected.disconnect(self.lost)
            line.abort()
            line.deleteLater()
        self.sockets.close()
        self.pages.close()
        box, self.box = self.box, None
        window, self.window = self.window, None
        if box is not None:
            box.stop()
        if window is not None:
            window.hide()
            window.deleteLater()
