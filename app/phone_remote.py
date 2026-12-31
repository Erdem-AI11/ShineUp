"""Phone remote: a phone that scans a QR code turns the slides, blanks the screen and reads the notes.

Two ways to meet, with the same page and the same messages:

* Over the internet: Shine Up and the phone meet on a Supabase Realtime broadcast channel named
  after a random token. Only the QR code carries the token, in the address's #part, which a
  browser sends to no server. Nothing is stored: messages pass through and are gone.
* Without internet: Shine Up serves the remote page itself on this computer's local network, and
  the phone talks to it directly. Phone and computer only need one network between them: the
  same Wi-Fi, or the phone's own hotspot (Shine Up asks for it and shows how).

What a hand moves takes a shorter way when both are on the same network anyway: see app/phone_direct.py.

Either way the first phone that says hello becomes the remote; another phone that opens the
same code is told the remote is taken.

A host (the single-screen show or Live Control) gives:
    phone_state()      -> {"slide", "total", "mode", "end", "notes", "elapsed", "thumb_key"}
    phone_thumbnail()  -> QImage of the slide, asked for only when thumb_key changes
    phone_action(name) -> "next", "previous", "black" or "white" from the phone
    phone_laser        -> the show's app.phone_laser.PhoneLaser: the dot the phone moves (a host without one has none)
    phone_models       -> the show's app.phone_models.PhoneModels: the 3D models a finger on the phone turns
    phone_music        -> the show's app.phone_music.PhoneMusic (a host without music has none)
"""
import base64
import hmac
import json
import secrets
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage

from app.poll_items import KEY

REMOTE_PAGE = "https://erdem-ai11.github.io/ShineUp/r/"
PRIVACY_PAGE = "https://erdem-ai11.github.io/ShineUp/privacy.html"
SOCKET = f"wss://fiykzrspqpibppsijkvk.supabase.co/realtime/v1/websocket?apikey={KEY}&vsn=1.0.0"
ACTIONS = ("next", "previous", "black", "white")
MUSIC = ("toggle", "next", "previous", "play", "repeat", "seek", "volume")
MOVED = {"laser": "phone_laser", "turn": "phone_models"}         # what a hand moves -> who moves it in the host
NOTES_LIMIT = 6000
LOCAL_PORTS = range(8790, 8800)      # a fixed port first, so the phone's address stays the same
CLOUD_WAIT_MS = 8000                 # no channel by then: say so, and say why (see judge)
CHECK_TIMEOUT = 6                    # seconds for the internet check itself
VIRTUAL = ("vethernet", "virtualbox", "vmware", "hyper-v", "wsl", "docker", "loopback", "tailscale", "zerotier")


def _socket():
    from PySide6.QtWebSockets import QWebSocket
    return QWebSocket()


def look_for_internet():
    """Is there internet, and which proxies does Windows use? Runs on a thread of its own: asking
    Windows can take seconds. Returns (online, [(host, port), ...]).

    The remote's own channel says little about this: school and office networks often let web
    pages through and stop everything else, which is not the same as having no internet."""
    from urllib.error import HTTPError, URLError
    from urllib.request import Request, urlopen
    import ssl
    proxies = []
    try:
        from PySide6.QtNetwork import QNetworkProxy, QNetworkProxyFactory, QNetworkProxyQuery
        web = QUrl(SOCKET.split("?")[0].replace("wss://", "https://"))
        kinds = (QNetworkProxy.ProxyType.HttpProxy, QNetworkProxy.ProxyType.HttpCachingProxy)
        for proxy in QNetworkProxyFactory.systemProxyForQuery(QNetworkProxyQuery(web)):
            if proxy.type() in kinds and proxy.hostName():
                proxies.append((proxy.hostName(), proxy.port()))
    except Exception:
        pass
    try:
        with urlopen(Request(REMOTE_PAGE, headers={"User-Agent": "ShineUp"}), timeout=CHECK_TIMEOUT):
            online = True
    except HTTPError:
        online = True                # something answered
    except URLError as error:
        online = isinstance(error.reason, ssl.SSLError)      # reached, but its certificate was refused
    except Exception:
        online = False
    return online, proxies


def page_folder():
    """The remote page that Shine Up serves itself (a copy of docs/r, with its icon)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / "remote"


def local_addresses():
    """This computer's addresses on a real local network, Wi-Fi first."""
    from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface
    found = []
    for interface in QNetworkInterface.allInterfaces():
        flags = interface.flags()
        if not (flags & QNetworkInterface.InterfaceFlag.IsUp and flags & QNetworkInterface.InterfaceFlag.IsRunning):
            continue
        if flags & QNetworkInterface.InterfaceFlag.IsLoopBack:
            continue
        name = f"{interface.name()} {interface.humanReadableName()}".lower()
        # Hyper-V can move the real network card's address to a "vEthernet" of its own; only its
        # inner networks (Default Switch, WSL, ...) lead nowhere.
        bridged = "vethernet" in name and not any(w in name for w in ("default switch", "wsl", "docker", "nat"))
        if any(word in name for word in VIRTUAL) and not bridged:
            continue
        wifi = interface.type() == QNetworkInterface.InterfaceType.Wifi
        for entry in interface.addressEntries():
            ip = entry.ip()
            if ip.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                continue
            text = ip.toString()
            if text.startswith(("127.", "169.254.", "0.")):
                continue
            found.append((0 if wifi else 2 if bridged else 1, text))
    return [text for _, text in sorted(found)]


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


class LocalServer(QObject):
    """The remote page and its socket, on this computer, for phones on the same network."""
    FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/index.html": ("index.html", "text/html; charset=utf-8"),
             "/remote.css": ("remote.css", "text/css; charset=utf-8"),
             "/remote.js": ("remote.js", "text/javascript; charset=utf-8"),
             "/favicon.png": ("favicon.png", "image/png"), "/pattern.webp": ("pattern.webp", "image/webp")}

    def __init__(self, remote):
        from PySide6.QtNetwork import QTcpServer
        from PySide6.QtWebSockets import QWebSocketServer
        super().__init__(remote)
        self.remote = remote
        self.tcp = QTcpServer(self)
        self.tcp.newConnection.connect(self.incoming)
        self.ws = QWebSocketServer("ShineUp", QWebSocketServer.SslMode.NonSecureMode, self)
        self.ws.newConnection.connect(self.upgraded)
        self.sockets = []
        self.port = 0

    def listen(self):
        from PySide6.QtNetwork import QHostAddress
        for port in [*LOCAL_PORTS, 0]:
            if self.tcp.listen(QHostAddress(QHostAddress.SpecialAddress.AnyIPv4), port):
                self.port = self.tcp.serverPort()
                return True
        return False

    def incoming(self):
        while self.tcp.hasPendingConnections():
            socket = self.tcp.nextPendingConnection()
            socket.readyRead.connect(lambda s=socket: self.request(s))
            QTimer.singleShot(15_000, socket, lambda s=socket: self.idle(s))

    def idle(self, socket):
        # A connection that never finished asking is closed; one handed to the WebSocket server is not ours.
        if socket.property("upgraded") is not True:
            socket.abort()

    def request(self, socket):
        head = bytes(socket.peek(8192))
        if b"\r\n\r\n" not in head:
            if len(head) >= 8192:
                socket.abort()
            return
        lines = head.split(b"\r\n\r\n", 1)[0].split(b"\r\n")
        parts = lines[0].split(b" ")
        headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(b":") for line in lines[1:])}
        path = parts[1].decode("latin-1").split("?", 1)[0] if len(parts) >= 2 else "/"
        if headers.get(b"upgrade", b"").lower() == b"websocket" and path == "/ws":
            socket.readyRead.disconnect()
            socket.setProperty("upgraded", True)
            self.ws.handleConnection(socket)
            return
        socket.read(len(head))
        if parts[0] != b"GET" or path not in self.FILES:
            self.reply(socket, b"404 Not Found", "text/plain; charset=utf-8", b"Not found")
            return
        name, kind = self.FILES[path]
        try:
            body = (page_folder() / name).read_bytes()
        except OSError:
            self.reply(socket, b"404 Not Found", "text/plain; charset=utf-8", b"Not found")
            return
        if name == "index.html":
            body = self.local_page(body.decode("utf-8")).encode("utf-8")
        self.reply(socket, b"200 OK", kind, body)

    @staticmethod
    def local_page(text):
        """The published page, told it is served from this computer: its socket is plain ws:
        on the same address, and the privacy link goes to the website."""
        text = text.replace("connect-src wss://fiykzrspqpibppsijkvk.supabase.co", "connect-src 'self' ws:")
        text = text.replace("; upgrade-insecure-requests", "")
        text = text.replace('href="../privacy.html"', f'href="{PRIVACY_PAGE}"')
        return text.replace('<meta name="referrer"', '<meta name="shineup-local" content="1">\n  <meta name="referrer"', 1)

    @staticmethod
    def reply(socket, status, kind, body):
        socket.write(b"HTTP/1.1 " + status + b"\r\nContent-Type: " + kind.encode() + b"\r\nContent-Length: "
                     + str(len(body)).encode() + b"\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff"
                     + b"\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n\r\n" + body)
        socket.disconnectFromHost()

    def upgraded(self, *_):
        while self.ws.hasPendingConnections():
            socket = self.ws.nextPendingConnection()
            socket.setProperty("trusted", False)
            self.sockets.append(socket)
            socket.textMessageReceived.connect(lambda text, s=socket: self.remote.local_message(s, text))
            socket.disconnected.connect(lambda s=socket: self.gone(s))

    def gone(self, socket):
        if socket in self.sockets:
            self.sockets.remove(socket)
        socket.deleteLater()

    def send(self, text):
        for socket in self.sockets:
            if socket.property("trusted") is True:     # only phones that showed the token hear anything
                socket.sendTextMessage(text)

    def close(self):
        for socket in list(self.sockets):
            socket.flush()
            socket.close()
        self.sockets.clear()
        self.ws.close()
        self.tcp.close()


class PhoneRemote(QObject):
    """One pairing: a token, a way to meet the phone, and the phone that took it first."""
    changed = Signal()
    checked = Signal(bool, object)      # the internet check's answer, from its thread

    def __init__(self, host, parent=None, socket_factory=None, server_factory=None):
        super().__init__(parent)
        self.host = host
        self.token = secrets.token_hex(16)
        self.topic = f"realtime:shineup-remote-{self.token}"
        # connecting, offline (no internet: ask about the hotspot), unreachable (internet, but this
        # network does not let the remote through), network (waiting for one), waiting (QR shown),
        # paired, blocked (no local server) or stopped
        self.status = "connecting"
        self.mode = "cloud"
        self.phone = None               # the id of the phone that is the remote
        self.factory = socket_factory or _socket
        self.server_factory = server_factory or LocalServer
        self.socket = None
        self.server = None
        self.lan = ""                   # the address the local QR code uses
        self.known = set()              # addresses there were before the phone's hotspot
        self.joined = False
        self.ref = 0
        self.join_ref = None
        self.sent_state = None
        self.sent_thumb = None
        self.online = None              # what the internet check found (None: not known yet)
        self.checking, self.looked = False, 0.0
        self.proxies = []               # Windows' proxies, tried in turn with a direct connection
        self.tries = 0
        self.waited = False             # enough time has passed to say the channel does not open
        self.reason = ""                # the last connection error, in Qt's words
        self.checked.connect(self.internet_checked)
        self.direct = None              # app.phone_direct.DirectLine, once the phone asked for one
        self.beat = QTimer(self)
        self.beat.setInterval(25_000)       # the server drops a socket that stays quiet for a minute
        self.beat.timeout.connect(self.heartbeat)
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.connect_socket)
        self.watch = QTimer(self)
        self.watch.setInterval(300)         # the phone follows the slide, the screen mode and the notes
        self.watch.timeout.connect(self.push_state)
        self.watch.timeout.connect(self.push_music)
        self.give_up = QTimer(self)
        self.give_up.setSingleShot(True)
        self.give_up.setInterval(CLOUD_WAIT_MS)
        self.give_up.timeout.connect(self.gave_up)
        self.network = QTimer(self)
        self.network.setInterval(1500)      # a network the computer joins is noticed by itself
        self.network.timeout.connect(self.check_network)
        if not local_addresses():
            self.status = "offline"         # no network at all: no use waiting for the check
        self.connect_socket()
        self.check_internet()
        self.give_up.start()

    # ----- what the QR code opens ----------------------------------------------------------------
    def address(self):
        if self.mode == "local":
            return f"http://{self.lan}:{self.server.port}/#{self.token}" if self.lan and self.server else ""
        return f"{REMOTE_PAGE}#{self.token}"

    def set_status(self, status):
        if status != self.status:
            self.status = status
            self.changed.emit()

    # ----- over the internet ------------------------------------------------------------------------
    def connect_socket(self):
        if self.status == "stopped" or self.mode != "cloud":
            return
        old, self.socket = self.socket, None
        if old is not None:
            old.abort()
            old.deleteLater()
        self.joined = False
        socket = self.socket = self.factory()
        # Direct first, then through Windows' proxy, in turn: some networks need it.
        ways = [None, *self.proxies]
        way = ways[self.tries % len(ways)]
        self.tries += 1
        if way is not None and hasattr(socket, "setProxy"):
            from PySide6.QtNetwork import QNetworkProxy
            socket.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.HttpProxy, way[0], way[1]))
        socket.connected.connect(lambda: self.opened(socket))
        socket.disconnected.connect(lambda: self.closed(socket))
        socket.errorOccurred.connect(lambda *_: self.failed(socket))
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

    def failed(self, socket):
        if socket is self.socket and hasattr(socket, "errorString"):
            self.reason = socket.errorString()
        self.closed(socket)

    def closed(self, socket):
        if socket is not self.socket or self.status == "stopped" or self.mode != "cloud":
            return
        if self.joined:
            # It was working: a short drop mends itself, so look again before saying anything.
            self.joined, self.waited, self.online = False, False, None
            self.give_up.start()
        self.beat.stop()
        self.watch.stop()
        if not self.retry.isActive():
            self.retry.start(3000 if self.waited else 1000)
            self.check_internet()        # the network may have come or gone since the last look
        self.judge()

    def gave_up(self):
        self.waited = True
        self.judge()

    def check_internet(self):
        if self.checking or (self.online and time.monotonic() - self.looked < 15):
            return
        self.checking, self.looked = True, time.monotonic()

        def look():
            online, proxies = look_for_internet()
            try:
                self.checked.emit(online, proxies)
            except RuntimeError:
                pass                     # the remote was turned off meanwhile
        threading.Thread(target=look, daemon=True).start()

    def internet_checked(self, online, proxies):
        self.checking = False
        self.online = online
        new, self.proxies = proxies != self.proxies, list(proxies)
        if self.status == "stopped" or self.mode != "cloud" or self.joined:
            return
        if new and self.proxies:
            self.tries = 1               # through the proxy now, not after the direct try times out
            self.retry.stop()
            self.connect_socket()
        self.judge()

    def judge(self):
        """Says what is wrong only once it is known: no internet, or internet without the remote."""
        if self.mode != "cloud" or self.joined or self.status == "stopped" or self.online is None:
            return
        if not self.online:
            self.set_status("offline")
        elif self.waited:
            self.set_status("unreachable")
        elif self.status == "offline":
            self.set_status("connecting")       # the internet is back; the channel follows

    def heartbeat(self):
        self.write({"topic": "phoenix", "event": "heartbeat", "payload": {}, "ref": self.next_ref()})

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
            self.waited = True           # if it drops later there is no need to wait again
            self.online = True
            self.tries -= 1              # this way works: the next connection takes it again
            self.give_up.stop()
            self.beat.start()
            self.watch.start()
            self.set_status("paired" if self.phone else "waiting")
            self.sent_state = self.sent_thumb = None
            self.send({"t": "here"})          # a phone that opened the page first says hello now
        elif event == "broadcast" and payload.get("event") == "m":
            self.handle(payload.get("payload") or {})
        elif event in ("phx_error", "phx_close") and message.get("topic") == self.topic:
            self.closed(socket)

    # ----- without internet: this computer serves the page --------------------------------------
    def go_local(self, new_network=False):
        """Serve the remote here. With new_network, wait for a network the computer was not on
        yet (the phone's hotspot) before showing the code."""
        if self.status == "stopped":
            return
        self.mode = "local"
        for timer in (self.retry, self.give_up, self.beat):
            timer.stop()
        if self.socket is not None:
            socket, self.socket = self.socket, None
            socket.abort()
            socket.deleteLater()
        self.joined = False
        if self.server is None:
            self.server = self.server_factory(self)
            if not self.server.listen():
                self.server = None
                self.set_status("blocked")
                return
        self.known = set(local_addresses()) if new_network else set()
        self.lan = ""
        self.joined = True
        self.watch.start()
        self.network.start()
        self.check_network(force=True)

    def check_network(self, force=False):
        if self.mode != "local" or self.status == "stopped":
            return
        addresses = [a for a in local_addresses() if a not in self.known]
        if self.lan in addresses:
            return
        old = self.lan
        self.lan = addresses[0] if addresses else ""
        if self.lan:
            self.known = set()               # joined: from now on any address of this computer will do
        status = ("paired" if self.phone else "waiting") if self.lan else "network"
        if status != self.status:
            self.set_status(status)
        elif force or old != self.lan:
            self.changed.emit()

    def local_message(self, socket, text):
        if self.mode != "local" or self.status == "stopped":
            return
        try:
            message = json.loads(text)
        except ValueError:
            return
        if not isinstance(message, dict) or not hmac.compare_digest(str(message.get("key", "")), self.token):
            return
        socket.setProperty("trusted", True)
        self.handle(message)

    # ----- the phone ------------------------------------------------------------------------------
    def send(self, payload):
        if not self.joined:
            return
        if self.mode == "local":
            if self.server is not None:
                self.server.send(json.dumps(payload, ensure_ascii=False))
            return
        self.write({"topic": self.topic, "event": "broadcast", "ref": self.next_ref(), "join_ref": self.join_ref,
                    "payload": {"type": "broadcast", "event": "m", "payload": payload}})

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
                self.push_music(everything=True)
            else:
                self.send({"t": "busy", "to": phone})
        elif kind == "cmd" and phone == self.phone and message.get("do") in ACTIONS:
            self.host.phone_action(message["do"])
            self.push_state()
        elif kind in MOVED and phone == self.phone:
            self.moved({**message, "direct": self.mode == "local"})
        elif kind == "direct" and phone == self.phone and self.mode == "cloud":
            self.meet_directly(message.get("offer"))
        elif kind == "music" and phone == self.phone and message.get("do") in MUSIC:
            music = getattr(self.host, "phone_music", None)
            if music is not None:
                music.command(message.get("target"), message["do"], message.get("value"))
                self.push_music()

    def moved(self, message):
        """The laser or a model, moved by a hand on the phone."""
        mover = getattr(self.host, MOVED[message["t"]], None)
        if mover is not None:
            mover.message(message)

    # ----- the short way, on the same network ---------------------------------------------------------
    def meet_directly(self, offer):
        if self.direct is None:
            from app.phone_direct import DirectLine
            self.direct = DirectLine(self)
            self.direct.answered.connect(lambda answer: self.send({"t": "direct", "to": self.phone, "answer": answer}))
            self.direct.heard.connect(self.heard_directly)
        self.direct.start(offer)

    def heard_directly(self, message):
        """Only what a hand moves comes this way. The line was opened with a word from the paired phone."""
        if self.status != "stopped" and message.get("t") in MOVED and message.get("id") == self.phone:
            self.moved({**message, "direct": True})

    def push_music(self, everything=False):
        music = getattr(self.host, "phone_music", None)
        if music is None or not self.joined or self.phone is None:
            return
        try:
            changes = music.changes(everything)
        except RuntimeError:          # the show or its music window closed under us
            return
        if changes is not None:
            self.send({"t": "music", "to": self.phone, **changes})

    def push_state(self):
        if not self.joined or self.phone is None:
            return
        try:
            state = dict(self.host.phone_state())
            models = getattr(self.host, "phone_models", None)
            state["models"] = models.places() if models is not None else []
        except RuntimeError:          # the show closed under us
            return
        thumb_key = state.pop("thumb_key", None)
        elapsed = state.pop("elapsed", None)
        state["laser"] = hasattr(self.host, "phone_laser")      # an older page knows nothing of it, an older Shine Up says nothing
        state["direct"] = self.mode == "cloud"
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
        laser, models = self.host.__dict__.get("_phone_laser"), self.host.__dict__.get("_phone_models")
        if laser is not None:
            laser.stop()
        if models is not None:
            models.let_go()
        if self.direct is not None:
            self.direct.stop()
        if self.joined:
            self.send({"t": "bye"})
            if self.socket is not None:
                self.socket.flush()
        self.status = "stopped"
        self.joined = False
        for timer in (self.beat, self.retry, self.watch, self.give_up, self.network):
            timer.stop()
        if self.socket is not None:
            socket, self.socket = self.socket, None
            socket.close()
            socket.deleteLater()
        if self.server is not None:
            self.server.close()
            self.server = None
        self.changed.emit()


# ----- for a host ------------------------------------------------------------------------------------
def phone_remote(host):
    remote = host.__dict__.get("_phone_remote")
    return remote if remote is not None and remote.status != "stopped" else None


def open_phone_remote(host, parent=None):
    """Shows the QR code; makes the pairing the first time. The phone remote is part of Shine Up Pro."""
    from app import pro
    if not pro.allowed():
        pro.offer()
        return None
    remote = phone_remote(host)
    if remote is None:
        remote = host._phone_remote = PhoneRemote(host, parent or host)
    show_phone_card(parent or host, remote)
    return remote


def stop_phone_remote(host):
    remote = host.__dict__.pop("_phone_remote", None)
    if remote is not None:
        remote.stop()


def open_wifi_list():
    """Windows' list of Wi-Fi networks, where the phone's hotspot shows up."""
    from PySide6.QtGui import QDesktopServices
    if not QDesktopServices.openUrl(QUrl("ms-availablenetworks:")):
        QDesktopServices.openUrl(QUrl("ms-settings:network-wifi"))


def show_phone_card(parent, remote):
    from PySide6.QtCore import QRectF, QSize
    from PySide6.QtGui import QColor, QFont, QPainter
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

    from app.core import msg
    from app.import_dialogs import _Card
    from app.qr import paint_qr

    dialog = _Card(parent, 400)
    c = dialog.colors
    dialog.setStyleSheet(dialog.styleSheet() + f"""
        QLabel#phoneStatus {{ color: {c['muted']}; font-size: 10pt; }}
        QLabel#phoneStatus[ok="true"] {{ color: #22a861; font-weight: 600; }}
        QLabel#phoneStep {{ color: {c['ink']}; font-size: 10pt; }}
        QLabel#phoneHint {{ color: {c['muted']}; font-size: 9pt; }}
        QPushButton#phoneLink {{ background: transparent; border: none; color: {c['accent_hi']}; padding: 0;
            font-size: 9.5pt; text-align: left; }}
        QPushButton#phoneLink:hover {{ text-decoration: underline; }}
        QWidget#phoneView {{ background: transparent; }}
    """)
    layout = dialog.body_layout((26, 22, 26, 20))

    def label(text="", name="cardMuted", wrap=True, center=False):
        widget = QLabel(str(msg(text)) if text else "")
        widget.setObjectName(name)
        widget.setWordWrap(wrap)
        if center:
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return widget

    def push(text, kind):
        button = QPushButton(str(msg(text)))
        button.setObjectName(kind)
        return button

    title = label("Phone remote", "cardTitle", False)
    layout.addWidget(title)
    layout.addSpacing(4)

    # --- the QR code ---------------------------------------------------------------------------
    code_view = QWidget()
    code_view.setObjectName("phoneView")
    code_box = QVBoxLayout(code_view)
    code_box.setContentsMargins(0, 0, 0, 0)
    code_box.setSpacing(0)
    note = label("Scan the QR code with your phone's camera. The first phone that opens it becomes the remote.")
    code_box.addWidget(note)
    code_box.addSpacing(16)

    class Code(QWidget):
        def sizeHint(self):
            return QSize(208, 208)

        def paintEvent(self, event):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            box = QRectF(0, 0, 208, 208)
            box.moveCenter(QRectF(self.rect()).center())
            address = remote.address()
            if remote.status in ("waiting", "paired") and address:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#ffffff"))
                painter.drawRoundedRect(box, 8, 8)
                paint_qr(painter, box.adjusted(10, 10, -10, -10), address, "#111111", "#ffffff")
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
    code_box.addWidget(code)
    code_box.addSpacing(12)
    status = label("", "phoneStatus", center=True)
    code_box.addWidget(status)
    same_wifi = label("Your phone must be on the same Wi-Fi as this computer, or this computer on your phone's hotspot.",
                      "phoneHint", center=True)
    code_box.addWidget(same_wifi)
    code_box.addSpacing(6)
    privacy = label("Your notes and a small picture of the slide go only to that phone; nothing is stored.",
                    "cardMuted", center=True)
    code_box.addWidget(privacy)
    layout.addWidget(code_view)

    # --- no internet: ask about the phone's hotspot -------------------------------------------
    ask_view = QWidget()
    ask_view.setObjectName("phoneView")
    ask_box = QVBoxLayout(ask_view)
    ask_box.setContentsMargins(0, 6, 0, 0)
    ask_box.setSpacing(0)
    ask_title = label("No internet. Turn on your phone's hotspot?", "cardFile")
    ask_box.addWidget(ask_title)
    ask_box.addSpacing(8)
    ask_text = label("The phone remote needs your phone and this computer on the same network. Turn on your "
                            "phone's hotspot and connect this computer to it: the remote then works without internet, "
                            "and its messages stay between the two. If mobile data is on, this computer may also use "
                            "the phone's internet.")
    ask_box.addWidget(ask_text)
    ask_reason = label("")
    ask_box.addWidget(ask_reason)
    layout.addWidget(ask_view)

    # --- the hotspot, step by step ---------------------------------------------------------------
    guide_view = QWidget()
    guide_view.setObjectName("phoneView")
    guide_box = QVBoxLayout(guide_view)
    guide_box.setContentsMargins(0, 6, 0, 0)
    guide_box.setSpacing(0)
    guide_box.addWidget(label("1. On your phone, turn on the hotspot.", "phoneStep"))
    guide_box.addSpacing(3)
    phones = label("", "phoneHint")
    phones.setText(str(msg("Android: Settings › search for Hotspot.")) + "\n"
                   + str(msg("iPhone: Settings › Personal Hotspot › Allow Others to Join.")))
    guide_box.addWidget(phones)
    guide_box.addSpacing(12)
    guide_box.addWidget(label("2. On this computer, choose your phone's network.", "phoneStep"))
    guide_box.addSpacing(6)
    wifi = push("Open Wi-Fi networks", "cardSecondary")
    wifi.clicked.connect(open_wifi_list)
    wifi_row = QHBoxLayout()
    wifi_row.addWidget(wifi)
    wifi_row.addStretch()
    guide_box.addLayout(wifi_row)
    guide_box.addSpacing(14)
    guide_box.addWidget(label("The QR code appears here as soon as this computer joins the phone's network.", "phoneHint"))
    guide_box.addSpacing(6)
    guide_status = label("Waiting for the phone's network…", "phoneStatus")
    guide_box.addWidget(guide_status)
    layout.addWidget(guide_view)

    blocked_view = label("Shine Up could not open the remote on this network. Allow Shine Up in the Windows "
                         "firewall, or use the internet.")
    layout.addWidget(blocked_view)

    layout.addSpacing(18)
    buttons = QHBoxLayout()
    buttons.setSpacing(8)
    turn_off = push("Turn off the phone remote", "cardSecondary")
    same = push("We're on the same Wi-Fi", "cardSecondary")
    buttons.addWidget(turn_off)
    buttons.addWidget(same)
    buttons.addStretch()
    cancel = push("Cancel", "cardSecondary")
    buttons.addWidget(cancel)
    yes = push("Yes, I'll turn it on", "cardPrimary")
    buttons.addWidget(yes)
    close = push("Close", "cardPrimary")
    buttons.addWidget(close)
    layout.addLayout(buttons)

    host = remote.host
    texts = {"connecting": "Connecting…", "waiting": "Waiting for the phone…", "paired": "Phone connected ✓"}

    def fit():
        for view in (code_view, ask_view, guide_view):     # a text that changed has another height
            view.layout().invalidate()
            view.layout().activate()
            view.updateGeometry()
        layout.invalidate()
        dialog.layout().invalidate()
        dialog.layout().activate()
        height = dialog.layout().totalHeightForWidth(dialog.width())
        dialog.setFixedHeight(max(height, dialog.layout().totalMinimumSize().height()))

    def refresh():
        state = remote.status
        reached = state == "unreachable"        # there is internet, but not for the remote
        asking, guiding = state == "offline" or reached, state == "network"
        ask_title.setText(str(msg("There is internet, but this network does not let the phone remote through."
                                  if reached else "No internet. Turn on your phone's hotspot?")))
        ask_text.setVisible(not reached)
        ask_reason.setVisible(reached)
        ask_reason.setText(str(msg("School and office networks often do this. If your phone is on the same Wi-Fi, "
                                   "choose that below; otherwise use your phone's hotspot. Shine Up keeps trying over the "
                                   "internet meanwhile."))
                           + (f"\n({remote.reason})" if remote.reason else ""))
        showing = state in ("connecting", "waiting", "paired")
        code_view.setVisible(showing)
        ask_view.setVisible(asking)
        guide_view.setVisible(guiding)
        blocked_view.setVisible(state == "blocked")
        status.setText(str(msg(texts[state])) if state in texts else "")
        status.setProperty("ok", state == "paired")
        status.style().unpolish(status)
        status.style().polish(status)
        same_wifi.setVisible(remote.mode == "local" and state == "waiting")
        privacy.setVisible(state != "paired" or remote.mode == "cloud")
        turn_off.setVisible(state == "paired")
        same.setVisible(asking and bool(local_addresses()))
        yes.setVisible(asking)
        yes.setText(str(msg("Use the hotspot" if reached else "Yes, I'll turn it on")))
        yes.setMinimumWidth(yes.sizeHint().width())
        cancel.setVisible(asking or guiding)
        close.setVisible(not asking and not guiding)
        code.update()
        if dialog.isVisible():
            fit()

    def changed():
        refresh()
        if remote.status == "paired" and dialog.isVisible() and not getattr(dialog, "closing", False):
            dialog.closing = True
            QTimer.singleShot(1300, dialog.accept)    # the tick, then back to the slides

    def hotspot():
        remote.go_local(new_network=True)
        if remote.status == "network":
            open_wifi_list()

    remote.changed.connect(changed)
    dialog.finished.connect(lambda _: remote.changed.disconnect(changed))
    close.clicked.connect(dialog.accept)
    cancel.clicked.connect(dialog.reject)
    yes.clicked.connect(hotspot)
    same.clicked.connect(lambda: remote.go_local(new_network=False))
    turn_off.clicked.connect(lambda: (stop_phone_remote(host), dialog.accept()))
    refresh()
    dialog.closing = remote.status == "paired"     # opened again while paired: stays until closed
    dialog.exec()
