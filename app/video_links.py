"""A YouTube video on a slide: finding which video an address means, its picture and name, and the small page it plays in.

On the slide it is a picture with `web` beside it, {"id", "video", "start", "title"}: only the video's own sign is kept, never an
address, so nothing else can be opened through it. It plays in Windows' own web view (app/widgets/web_view.py). YouTube plays
only inside a page that says where it is, so this computer hands that page to itself (127.0.0.1); nobody else can reach it."""
import base64
import json
import re
import time
import uuid
from socket import gaierror
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF
from PySide6.QtNetwork import QHostAddress, QTcpServer

SIGN = re.compile(r"[A-Za-z0-9_-]{11}")
PLACES = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com")


class NotShared(ValueError):
    """Its owner does not let it play outside YouTube, or it is gone."""


def seconds(text):
    """1m30s, 90s, 90 -> 90"""
    found = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", str(text or "").strip().lower())
    return min(86400, sum(int(part or 0) * unit for part, unit in zip(found.groups(), (3600, 60, 1)))) if found else 0


def read(text):
    """(the video's sign, where it starts in seconds) from an address, or None."""
    text = str(text or "").strip()
    found = re.search(r"<iframe\b[^>]*\bsrc=[\"']([^\"']+)", text, re.I)          # YouTube's own "Embed" code
    address = found[1] if found else text
    if not address or len(address) > 2000 or re.search(r"\s", address):
        return None
    if "://" not in address:
        address = "https:" + address if address.startswith("//") else "https://" + address
    try:
        parts = urlparse(address)
        asked = parse_qs(parts.query)
    except ValueError:
        return None
    host, way = (parts.hostname or "").lower(), [one for one in parts.path.split("/") if one]
    if parts.scheme not in ("http", "https"):
        return None
    if host in ("youtu.be", "www.youtu.be"):
        sign = way[0] if way else ""
    elif host in PLACES:
        sign = way[1] if len(way) > 1 and way[0] in ("embed", "shorts", "live", "v") else asked.get("v", [""])[0]
    else:
        return None
    start = (asked.get("t") or asked.get("start") or [parts.fragment[2:] if parts.fragment.startswith("t=") else ""])[0]
    return (sign, seconds(start)) if SIGN.fullmatch(sign) else None


def valid(web):
    return isinstance(web, dict) and isinstance(web.get("video"), str) and bool(SIGN.fullmatch(web["video"]))


def begins(web):
    start = web.get("start")
    return min(86400, max(0, int(start))) if type(start) in (int, float) and start == start and abs(start) < 1e9 else 0


def address(web):
    """Where the video is on the internet, for a link."""
    return f"https://www.youtube.com/watch?v={web['video']}" + (f"&t={begins(web)}s" if begins(web) else "")


def look_up(sign, timeout=6):
    """(name, picture or None), asked from YouTube. NotShared when it may not be shown; OSError without the internet."""
    def get(url, most):
        end = time.monotonic() + 12
        for left in range(14, -1, -1):           # some networks break most connections at once: one of the next gets through
            try:
                with urlopen(Request(url, headers={"User-Agent": "ShineUp"}), timeout=timeout) as answer:
                    return answer.read(most)
            except HTTPError:
                raise
            except OSError as error:
                if not left or time.monotonic() > end or isinstance(getattr(error, "reason", None), gaierror):
                    raise
    try:
        about = json.loads(get("https://www.youtube.com/oembed?format=json&url="
                               + quote(f"https://www.youtube.com/watch?v={sign}", safe=""), 200000))
    except HTTPError as error:
        if error.code in (400, 401, 403, 404):
            raise NotShared() from None
        raise
    except ValueError:
        raise OSError("YouTube") from None
    picture = None
    for name in ("maxresdefault", "hqdefault"):
        try:
            image = QImage.fromData(get(f"https://i.ytimg.com/vi/{sign}/{name}.jpg", 5_000_000))
        except OSError:
            continue
        if not image.isNull():
            picture = image
            break
    return " ".join(str(about.get("title") or "").split())[:120] if isinstance(about, dict) else "", picture


def cover(picture, title):
    """The video's picture in 16:9 with the sign that it plays."""
    from app.web_slides import plain_picture
    image = QImage(1280, 720, QImage.Format.Format_RGB32)
    image.fill(QColor("#111214"))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    if picture is None or picture.isNull():
        p.drawImage(0, 0, plain_picture(title or "YouTube"))
        middle = QPointF(640, 560)
    else:
        # Filled from side to side: YouTube's older pictures are 4:3 with black bars above and below.
        tall = round(1280 * picture.height() / picture.width())
        p.drawImage(QRectF(0, (720 - tall) / 2, 1280, tall), picture)
        middle = QPointF(640, 360)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(16, 17, 20, 205))
    p.drawEllipse(middle, 74, 74)
    p.setBrush(QColor("#ffffff"))
    p.drawPolygon(QPolygonF([middle + QPointF(-20, -32), middle + QPointF(36, 0), middle + QPointF(-20, 32)]))
    p.end()
    return image


def web_part(sign, start, title, ident=None):
    return {"id": ident or uuid.uuid4().hex, "video": sign, "start": int(start), "title": title}


def new_item(sign, start, title, picture, size):
    """In the middle of the slide, most of it wide."""
    import hashlib
    from app.web_slides import packed
    data = packed(cover(picture, title))
    wide, tall = size
    w = min(wide * .75, tall * .75 * 16 / 9)
    h = w * 9 / 16
    return {"type": "image", "path": "web-" + hashlib.sha256(data).hexdigest()[:16], "x": round((wide - w) / 2), "y": round((tall - h) / 2),
            "w": round(w), "h": round(h), "font": 36, "color": QColor("#FFFFFF"), "opacity": 100,
            "poster": base64.b64encode(data).decode("ascii"), "web": web_part(sign, start, title)}


# ----- playing it --------------------------------------------------------------------------------------------------
_PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="referrer" content="strict-origin-when-cross-origin"><style>
html,body{margin:0;height:100%%;overflow:hidden;background:#000}iframe{border:0;width:100%%;height:100%%;display:block}</style></head><body>
<iframe id="f" sandbox="allow-scripts allow-same-origin allow-presentation" allow="autoplay; encrypted-media"
 referrerpolicy="strict-origin-when-cross-origin" src="https://www.youtube-nocookie.com/embed/%s?%s"></iframe><script>
const frame=document.getElementById('f');let words=[],state=-1,shown=false;
const tell=w=>{if(words.length<40)words.push(w)},take=()=>words.splice(0).join(' ');
const ask=(func,args)=>frame.contentWindow.postMessage(JSON.stringify({event:'command',func:func,args:args||[]}),'*');
const toggle=()=>ask(state===1?'pauseVideo':'playVideo');
const press=k=>{if(k==='ArrowRight'||k==='PageDown')tell('go-after');else if(k==='ArrowLeft'||k==='PageUp')tell('go-before');
 else if(k==='Escape')tell('leave');else if(k===' '||k==='Enter'||k==='k')toggle();else return false;return true};
const key=k=>press(k),hold=()=>window.focus();
const start=()=>{},part=()=>{};
/* Only a player answers. A page that says there is no connection does not: it is asked for again a few times. */
const from=frame.src;let tries=0,wait=0;
const hear=()=>{if(!shown)frame.contentWindow.postMessage(JSON.stringify({event:'listening',id:1,channel:'widget'}),'*')};
const again=()=>{if(shown)return;if(++tries>12){tell('missing');return}frame.src=from;wait=setTimeout(again,6000)};
frame.addEventListener('load',()=>{if(shown)return;for(const ms of [0,300,900,1800])setTimeout(hear,ms);clearTimeout(wait);wait=setTimeout(again,3000)});
wait=setTimeout(again,8000);if(!navigator.onLine)tell('missing');
addEventListener('message',e=>{if(e.source!==frame.contentWindow)return;let d;try{d=JSON.parse(e.data)}catch(x){return}
 if(!shown&&d&&d.event){shown=true;clearTimeout(wait);tell('ready')}
 const i=d&&d.info;if(d&&d.event==='onStateChange'&&typeof i==='number')state=i;else if(i&&typeof i==='object'&&typeof i.playerState==='number')state=i.playerState});
addEventListener('keydown',e=>{if(e.ctrlKey||/^F\\d/.test(e.key)||press(e.key))e.preventDefault()});
/* a click on the video takes the keys away from the show: they are taken back, so that the remote still turns the slide */
addEventListener('blur',()=>setTimeout(()=>{if(document.activeElement===frame){frame.blur();window.focus()}},60));
addEventListener('contextmenu',e=>e.preventDefault());
</script></body></html>"""
_RULES = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
          "frame-src https://www.youtube-nocookie.com https://www.youtube.com")


def page(web, quiet=False):
    asked = f"enablejsapi=1&rel=0&playsinline=1&fs=0&start={begins(web)}" + ("&mute=1" if quiet else "")
    return _PAGE % (web["video"], asked)


class Host(QObject):
    """Hands the page of one video to the web view on this computer, and to nobody without its own long name."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pages = {}
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self.meet)
        self.server.listen(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)

    def address(self, web, quiet=False):
        name = uuid.uuid4().hex
        self.pages = {name: page(web, quiet).encode("utf-8")}
        return f"http://127.0.0.1:{self.server.serverPort()}/{name}"

    def meet(self):
        while self.server.hasPendingConnections():
            line = self.server.nextPendingConnection()
            line.heard = b""
            line.readyRead.connect(lambda one=line: self.answer(one))
            line.disconnected.connect(line.deleteLater)
            if line.bytesAvailable():
                self.answer(line)

    def answer(self, line):
        line.heard += bytes(line.readAll())
        if len(line.heard) > 65536:
            line.abort()
            return
        if b"\r\n\r\n" not in line.heard:
            return
        first = line.heard.split(b"\r\n", 1)[0].decode("latin-1").split(" ")
        data = self.pages.get(first[1].strip("/")) if len(first) == 3 and first[0] == "GET" else None
        head = "HTTP/1.1 " + ("200 OK" if data is not None else "404 Not Found")
        data = data or b""
        line.write((f"{head}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(data)}\r\nCache-Control: no-store\r\n"
                    f"Content-Security-Policy: {_RULES}\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n").encode("ascii") + data)
        line.disconnectFromHost()


_host = None


def host():
    global _host
    if _host is None:
        _host = Host()
    return _host
