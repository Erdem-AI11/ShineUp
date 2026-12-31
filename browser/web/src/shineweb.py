"""Runs the real Shine Up in a browser page: what Windows does for it (files, threads, the network) is done by the page."""
import importlib
import io
import json
import os
import sys
import threading
import time
import weakref
from pathlib import Path

import js
from pyodide.ffi import create_once_callable, create_proxy, run_sync, to_js

HOME = Path("/home/web")
INBOX = Path("/tmp/inbox")
OUTBOX = Path("/İndirilenler")


_now = None                                    # the background job whose stack is running, None for the interface


def _wait(promise):
    """Every wait of a background job comes through here, so what runs meanwhile knows it is not that job."""
    global _now
    mine, _now = _now, None
    try:
        return run_sync(promise)
    finally:
        _now = mine


# ---- Threads: the browser gives one, so a background job is a second stack that runs while the first one waits.
_real_sleep = time.sleep


def sleep(seconds):
    _wait(js.shine.sleep(max(0, float(seconds)) * 1000))


class Lock:
    """Only one stack runs at a time, and it gives way only where it waits."""

    def __init__(self):
        self.held = False

    def acquire(self, blocking=True, timeout=-1):
        end = time.monotonic() + timeout if timeout is not None and timeout >= 0 else None
        while self.held:
            if not blocking or end is not None and time.monotonic() >= end:
                return False
            sleep(.004)
        self.held = True
        return True

    def release(self):
        if not self.held:
            raise RuntimeError("release unlocked lock")
        self.held = False

    def locked(self):
        return self.held

    __enter__ = acquire

    def __exit__(self, *_):
        self.release()

    def _at_fork_reinit(self):
        self.held = False


_count = 0


def _start(self):
    global _count
    if getattr(self, "_shine_started", False):
        raise RuntimeError("threads can only be started once")
    self._shine_started, self._shine_over = True, False
    _count += 1
    self._shine_ident = 1000 + _count

    def job():
        global _now
        _now = self
        try:
            self.run()
        except SystemExit:
            pass
        except BaseException:
            sys.excepthook(*sys.exc_info())
        finally:
            self._shine_over, _now = True, None
            proxy.destroy()

    proxy = create_proxy(job)
    js.shine.spawn(proxy)


def _join(self, timeout=None):
    end = None if timeout is None else time.monotonic() + timeout
    while not self._shine_over and (end is None or time.monotonic() < end):
        sleep(.004)


def _install_threads():
    threading.Thread.start = _start
    threading.Thread.join = _join
    threading.Thread.is_alive = lambda self: getattr(self, "_shine_started", False) and not self._shine_over
    threading.Thread.ident = property(lambda self: getattr(self, "_shine_ident", 1))
    main = threading.main_thread()
    threading.current_thread = lambda: _now or main
    threading._allocate_lock = threading.Lock = Lock
    threading._CRLock = None
    threading.RLock = threading._PyRLock
    time.sleep = sleep
    import queue

    class SimpleQueue(queue.Queue):
        def __init__(self):
            super().__init__()

    queue.SimpleQueue = SimpleQueue
    import concurrent.futures.thread as pools
    pools.queue.SimpleQueue = SimpleQueue
    # Its workers are looked after by a table of weak references that expects real threads.
    pools._global_shutdown_lock = Lock()


# ---- The network: urllib goes through the page's own fetch.
def _install_network():
    import email.message
    import urllib.error
    import urllib.request
    import urllib.response

    class Answer(urllib.response.addinfourl):
        pass

    def urlopen(url, data=None, timeout=None, **_):
        request = url if isinstance(url, urllib.request.Request) else urllib.request.Request(url, data)
        if data is not None:
            request.data = data
        if not request.full_url.startswith(("http:", "https:")):
            raise urllib.error.URLError("unknown url type")
        body = request.data
        if body is not None and not isinstance(body, (bytes, bytearray)):
            body = body.read() if hasattr(body, "read") else b"".join(body)
        headers = {k: v for k, v in request.header_items() if k.lower() not in ("user-agent", "host", "content-length", "connection")}
        got = _wait(js.shine.fetch(request.full_url, request.get_method(), to_js(headers, dict_converter=js.Object.fromEntries),
                                   to_js(bytes(body)) if body is not None else None, (timeout or 30) * 1000))
        if hasattr(got, "error"):
            raise urllib.error.URLError(TimeoutError(got.error) if got.late else OSError(got.error))
        message = email.message.Message()
        for name, value in got.headers.to_py():
            message[name] = value
        content = io.BytesIO(got.body.to_bytes())
        if got.status >= 400:
            raise urllib.error.HTTPError(request.full_url, got.status, got.reason, message, content)
        return Answer(content, message, got.url, got.status)

    urllib.request.urlopen = urlopen


# ---- The three compiled packages: fetched when the app first asks for one.
def _install_packages():
    from importlib.machinery import ModuleSpec, PathFinder
    where = {"numpy": "numpy", "lxml": "lxml", "PIL": "pillow"}

    class Fetched:
        """Asking whether numpy is there costs nothing; importing it brings it."""
        @staticmethod
        def create_module(spec):
            _wait(js.shine.py.loadPackage(where[spec.name]))
            importlib.invalidate_caches()
            real = PathFinder.find_spec(spec.name)
            if real is None:
                raise ModuleNotFoundError(f"No module named {spec.name!r}", name=spec.name)
            for name in ("loader", "origin", "submodule_search_locations", "cached", "has_location"):
                setattr(spec, name, getattr(real, name))

        @staticmethod
        def exec_module(module):
            pass

    class Fetcher:
        @staticmethod
        def find_spec(name, path=None, target=None):
            return ModuleSpec(name, Fetched, is_package=True) if name in where else None

    sys.meta_path.append(Fetcher)


# ---- What Qt's single-threaded web build leaves out.
def _install_qt():
    from PySide6 import QtCore, QtGui, QtNetwork
    from PySide6.QtCore import QObject, Signal

    class QThread(QObject):
        started = Signal()
        finished = Signal()

        class Priority:
            IdlePriority = LowestPriority = LowPriority = NormalPriority = HighPriority = InheritPriority = 0

        def __init__(self, parent=None):
            super().__init__(parent)
            self._job, self._stop = None, False

        def run(self):
            pass

        def start(self, _priority=None):
            if self.isRunning():
                return

            def job():
                self.started.emit()
                try:
                    self.run()
                finally:
                    self._job = None
                    self.finished.emit()

            self._stop = False
            self._job = threading.Thread(target=job, daemon=True)
            self._job.start()

        def isRunning(self):
            return self._job is not None

        def isFinished(self):
            return self._job is None

        def wait(self, msecs=None):
            if self._job:
                self._job.join(None if msecs is None or not isinstance(msecs, (int, float)) else msecs / 1000)
            return self._job is None

        def quit(self):
            pass

        def requestInterruption(self):
            self._stop = True

        def isInterruptionRequested(self):
            return self._stop

        @staticmethod
        def msleep(ms):
            sleep(ms / 1000)

        @staticmethod
        def currentThread():
            return ONLY

    # A signal from a background job reaches the interface in its own turn, as between real threads: run inside
    # the job, a window it opens would hold the job up and wait for it at once.
    emit, waiting = QtCore.SignalInstance.emit, []

    def deliver():
        while waiting:
            signal, words = waiting.pop(0)
            try:
                emit(signal, *words)
            except RuntimeError:               # its window is gone
                pass

    class Emit:
        def __get__(self, signal, kind=None):
            return emit.__get__(signal, kind) if _now is None or signal is None else lambda *words: later(signal, words)

    def later(signal, words):
        waiting.append((signal, words))
        if len(waiting) == 1:
            QtCore.QTimer.singleShot(0, deliver)
        return True

    QtCore.SignalInstance.emit = Emit()
    ONLY = object()
    QObject.thread = lambda self: ONLY
    class QThreadPool(QObject):
        @staticmethod
        def globalInstance():
            return None

    QtCore.QThread, QtCore.QThreadPool = QThread, QThreadPool

    class QNetworkInterface:
        allAddresses = allInterfaces = staticmethod(lambda: [])

    QtNetwork.QNetworkInterface = QNetworkInterface
    if not hasattr(QtNetwork.QNetworkRequest, "setTransferTimeout"):
        QtNetwork.QNetworkRequest.setTransferTimeout = lambda request, *_: None      # the browser has its own limit
    # 3D models: the same drawing code on the browser's WebGL in place of Direct3D (its shaders are in /shaders).
    QtGui.QRhiD3D11InitParams = lambda: None
    create, surface = QtGui.QRhi.create, QtGui.QWindow.setSurfaceType

    def make(_kind, _params, *flags):
        about = QtGui.QRhiGles2InitParams()
        about.fallbackSurface = make.spare = QtGui.QRhiGles2InitParams.newFallbackSurface()
        return create(QtGui.QRhi.Implementation.OpenGLES2, about, *flags)

    QtGui.QRhi.create = staticmethod(make)

    def kind_of(window, _kind):
        # A WebGL context belongs to one surface. Left uncreated, the small window that is never shown lets the
        # drawing go to the spare surface, where everything else of the models lies too.
        surface(window, QtGui.QSurface.SurfaceType.OpenGLSurface)
        window.create = lambda: None

    QtGui.QWindow.setSurfaceType = kind_of


# ---- Files: opening brings a copy into the page; saving hands the file to the browser's downloads.
def _patterns(kinds):
    """["*.png", ...] from Qt's "Pictures (*.png *.jpg);;All (*)"."""
    import re
    found = [p for group in re.findall(r"\(([^)]*)\)", kinds or "") for p in group.split()]
    return "" if any(p in ("*", "*.*") for p in found) else ",".join(dict.fromkeys(p.lstrip("*") for p in found if p.startswith("*.")))


_sent = {}


def _install_files():
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QFileDialog

    def pick(kinds, several):
        chosen = _wait(js.shine.pick(_patterns(kinds), several))
        paths = []
        for number, entry in enumerate(chosen):
            folder = INBOX / f"{time.time_ns()}-{number}"
            folder.mkdir(parents=True)
            path = folder / (os.path.basename(entry.name) or "dosya")
            path.write_bytes(_wait(entry.arrayBuffer()).to_bytes())
            paths.append(str(path))
        return paths

    def words(args, kw):
        return (args[3] if len(args) > 3 else kw.get("filter", "")) or ""

    def open_one(*args, **kw):
        got = pick(words(args, kw), False)
        return (got[0] if got else "", "")

    def open_many(*args, **kw):
        return pick(words(args, kw), True), ""

    def save(*args, **kw):
        wanted = (args[2] if len(args) > 2 else kw.get("dir", "")) or "Sunum"
        kinds = words(args, kw)
        name = os.path.basename(str(wanted)) or "Sunum"
        ends = [p for p in _patterns(kinds.split(";;")[0]).split(",") if p]
        if ends and not name.lower().endswith(tuple(ends)):
            name += ends[0]
        OUTBOX.mkdir(parents=True, exist_ok=True)
        path = OUTBOX / name
        path.unlink(missing_ok=True)
        _sent.pop(name, None)
        return str(path), kinds.split(";;")[0]

    QFileDialog.getOpenFileName = staticmethod(open_one)
    QFileDialog.getOpenFileNames = staticmethod(open_many)
    QFileDialog.getSaveFileName = staticmethod(save)
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")

    def open_url(url):
        url = QUrl(url)
        if url.isLocalFile():                  # "Play", "Open": the file in a tab of its own (a folder can't be shown)
            path = Path(url.toLocalFile())
            if path.is_file():
                js.shine.show(path.name, to_js(path.read_bytes()))
            return True
        if url.scheme().startswith("ms-settings"):
            return _settings(url.toString())
        js.window.open(url.toString(), "_blank", "noopener")
        return True

    QDesktopServices.openUrl = staticmethod(open_url)
    # "Show in folder": a page can't open the downloads folder, the browser itself shows what came.
    from PySide6.QtWidgets import QMessageBox
    from app.core import msg
    add = QMessageBox.addButton

    def add_button(box, *what):
        made = add(box, *what)
        if made is not None and str(what[0]) == str(msg("Show in folder")):
            made.hide()
        return made

    QMessageBox.addButton = add_button
    import webbrowser
    webbrowser.open = lambda url, *a, **k: open_url(QUrl(url))

    def deliver():
        if not OUTBOX.is_dir():
            return
        for path in OUTBOX.iterdir():
            if not path.is_file() or path.suffix in (".tmp", ".part"):
                continue
            seen = path.stat()
            now = (seen.st_size, seen.st_mtime_ns)
            state = _sent.get(path.name)
            if state == ("sent", now) or not seen.st_size:
                continue
            if state == ("still", now):        # unchanged for one round: it is written
                _sent[path.name] = ("sent", now)
                js.shine.download(path.name, to_js(path.read_bytes()))
            else:
                _sent[path.name] = ("still", now)

    timer = QTimer()
    timer.setInterval(600)
    timer.timeout.connect(deliver)
    timer.start()
    return timer


# ---- Paper: PDF pages drawn by pdf.js (Qt's own module is not made for browsers), and the browser's print window.
def _install_paper():
    import types
    from enum import Enum
    from PySide6.QtCore import QSizeF
    from PySide6.QtGui import QImage

    class QPdfDocument:
        Error = Enum("Error", {"None_": 0, "Unknown": 1, "InvalidFileFormat": 4, "IncorrectPassword": 5})

        def __init__(self, _parent=None):
            self.id, self.count = None, 0

        def load(self, path):
            try:
                self.id, self.count = _wait(js.shine.pdf.open(to_js(Path(str(path)).read_bytes()))).to_py()
            except Exception as error:
                return self.Error.IncorrectPassword if "assword" in str(error) else self.Error.InvalidFileFormat
            return self.Error.None_

        def pageCount(self):
            return self.count

        def pagePointSize(self, number):
            return QSizeF(*_wait(js.shine.pdf.size(self.id, number)).to_py())

        def render(self, number, size, *_options):
            try:
                data = _wait(js.shine.pdf.draw(self.id, number, size.width(), size.height())).to_bytes()
            except Exception:
                return QImage()
            return QImage(data, size.width(), size.height(), size.width() * 4, QImage.Format.Format_RGBA8888).copy()

        def close(self):
            if self.id is not None:
                js.shine.pdf.close(self.id)
            self.id = None

        def __del__(self):
            self.close()

    module = types.ModuleType("PySide6.QtPdf")
    module.QPdfDocument = QPdfDocument
    sys.modules["PySide6.QtPdf"] = module


# ---- Video files: the browser's encoders in place of Qt's recorder.
def _patch_video(module):
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtGui import QImage

    class VideoWriter(QObject):
        progress = Signal(int, int)
        finished = Signal(str)

        def __init__(self, path, frames, total, size, sound=None, fps=module.FPS, parent=None):
            super().__init__(parent)
            self.path, self.frames, self.total, self.size, self.sound, self.fps, self.error = path, frames, total, size, sound, fps, ""

        def start(self):
            threading.Thread(target=self.run, daemon=True).start()

        def cancel(self):
            self.error = self.error or "cancelled"

        def run(self):
            film = None
            try:
                film = _wait(js.shine.film())
                (w, h), rate, channels = self.size, module.RATE, module.CHANNELS
                _wait(film.open(w, h, self.fps, max(4_000_000, round(w * h * self.fps * .15)),
                                   rate if self.sound is not None else 0, channels))
                last, heard, sent = None, 0, 0
                for number, image in enumerate(self.frames):
                    if self.error or number >= self.total:
                        break
                    data = None
                    if image is not last:
                        last = image
                        data = to_js(image.convertToFormat(QImage.Format.Format_RGBX8888).constBits())
                    _wait(film.frame(number, data))
                    sent = number + 1
                    until = min(len(self.sound), round(sent / self.fps * rate) * channels) if self.sound is not None else 0
                    if until > heard and (until - heard >= rate // 4 or sent == self.total):
                        _wait(film.sound(heard / channels / rate, to_js(self.sound[heard:until].tobytes())))
                        heard = until
                    if sent % 5 == 0 or sent == self.total:
                        self.progress.emit(sent, self.total)
                        sleep(0)
                if self.error:
                    _wait(film.stop())
                else:
                    Path(self.path).write_bytes(_wait(film.end()).to_bytes())
            except Exception as error:
                self.error = self.error or str(error) or type(error).__name__
                if film is not None:
                    try:
                        _wait(film.stop())
                    except Exception:
                        pass
            self.finished.emit(self.error)

    def decode(path, cancelled=lambda: False):
        from array import array
        try:
            film = _wait(js.shine.film())
            data = _wait(film.heard(to_js(Path(path).read_bytes()), module.RATE, module.CHANNELS)).to_bytes()
        except Exception:
            return None
        return None if cancelled() else array("h", data)

    module.VideoWriter, module.decode = VideoWriter, decode


# ---- Pages of HTML and YouTube videos: a frame of the browser, laid inside the window's own element, in place of Windows' web view.
_SHOT = r"""const shoot=async()=>{const from=document.documentElement,copy=from.cloneNode(true),W=innerWidth,H=innerHeight,all=q=>[...from.querySelectorAll(q)],
 olds=[...from.querySelectorAll('*')],news=[...copy.querySelectorAll('*')],twin=new Map(olds.map((o,i)=>[o,news[i]]));
const data=async u=>{const b=await(await fetch(u)).blob();return new Promise(d=>{const r=new FileReader();r.onload=()=>d(r.result);r.readAsDataURL(b)})};
for(const a of document.getAnimations()){const t=a.effect&&a.effect.target,n=t&&twin.get(t);if(!n||!n.style||a.effect.pseudoElement)continue;const c=getComputedStyle(t);
 for(const k of['opacity','transform','translate','scale','rotate','color','background-color','clip-path','filter','width','height','left','top'])n.style.setProperty(k,c.getPropertyValue(k),'important');n.style.setProperty('animation','none','important');n.style.setProperty('transition','none','important')}
await new Promise(d=>requestAnimationFrame(()=>{for(const c of all('canvas')){try{const m=document.createElement('img'),k=getComputedStyle(c);m.src=c.toDataURL();m.id=c.id;m.className=c.className;
 m.style.cssText=c.style.cssText;m.style.width=k.width;m.style.height=k.height;m.style.display=k.display==='inline'?'inline-block':k.display;twin.get(c).replaceWith(m)}catch(e){}}d()}));
for(const i of all('img')){const u=i.currentSrc||i.src;if(/^(https?|blob):/.test(u))try{twin.get(i).removeAttribute('srcset');twin.get(i).src=await data(u)}catch(e){}}
for(const l of all('link[rel~=stylesheet]'))try{const s=document.createElement('style');s.textContent=await(await fetch(l.href)).text();twin.get(l).replaceWith(s)}catch(e){}
for(const x of copy.querySelectorAll('script,iframe,video,audio,noscript'))x.remove();
for(const x of copy.querySelectorAll('style'))x.textContent=x.textContent.replace(/:root/g,'html');
const paint=getComputedStyle(from),back=getComputedStyle(document.body||from);
if(paint.backgroundImage==='none'&&/, 0\)$|transparent/.test(paint.backgroundColor))copy.style.background=back.background;
copy.style.display='flow-root';copy.style.width=W+'px';copy.style.minHeight=H+'px';copy.style.fontSize=paint.fontSize;copy.style.marginTop=-scrollY+'px';
const svg='<svg xmlns="http://www.w3.org/2000/svg" width="'+W+'" height="'+H+'"><foreignObject width="100%" height="100%">'+new XMLSerializer().serializeToString(copy)+'</foreignObject></svg>';
const m=new Image();await new Promise((d,f)=>{m.onload=d;m.onerror=f;m.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg)});
const c=document.createElement('canvas');c.width=W;c.height=H;const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,W,H);g.drawImage(m,0,0);return c.toDataURL('image/png')};
addEventListener('message',e=>{if(e.source===parent&&e.data&&e.data.suShoot)shoot().catch(()=>'').then(u=>parent.postMessage({suShot:u},'*'))});
"""


def _patch_web_slides(module):
    module.available = lambda: True
    module._INNER = module._INNER.replace("addEventListener('load',()=>say('ready'));", _SHOT + "addEventListener('load',()=>say('ready'));")


def _patch_web_view(module):
    from PySide6.QtCore import QObject, QPoint, Signal
    from PySide6.QtGui import QImage
    from app import video_links

    class Loaded:
        class LoadStatus:
            Succeeded, Failed = 1, 2

        @staticmethod
        def status():
            return 1

    class View(QObject):
        loadingChanged = Signal(object)

        def __init__(self, box):
            super().__init__(box)
            self.box, self.number, self.last = box, None, None

        def loadHtml(self, html, closed=True):
            self.number = js.shine.web.open(self.home(), html, closed, create_once_callable(self.came))
            self.place()

        def home(self):                        # a page beside every screen is only there for its picture: "" keeps it awake, unseen
            window = self.box.window()
            return "" if window.x() < -5000 else str(int(window.winId()))

        def came(self):
            later(lambda: self.loadingChanged.emit(Loaded))

        def runJavaScript(self, script, answer=None):
            if self.number is not None:
                js.shine.web.run(self.number, script, create_once_callable(lambda word: answer and later(lambda: answer(word))))

        def place(self):
            box = self.box
            spot = box.mapTo(box.window(), QPoint())
            now = (self.home(), spot.x(), spot.y(), box.width(), box.height(), box.ready and box.isVisible())
            if now != self.last and self.number is not None:
                self.last = now
                js.shine.web.place(self.number, *now)

        def requestActivate(self):
            js.shine.web.focus(self.number)

        setFocus = requestActivate

        def close(self):
            if self.number is not None:
                js.shine.web.close(self.number)
            self.number = None
            self.deleteLater()

    from webmedia import later
    Box = module.WebBox

    def open_(self, load):
        self.view = self.holder = View(self)
        self.view.loadingChanged.connect(self.loading)
        load(self.view)

    def keep_place(self):
        if self.view is not None:
            self.view.place()

    def hidden(self, event):
        super(Box, self).hideEvent(event)
        self.keep_place()

    def stop(self):
        view = self.view
        self.asking.stop()
        self.view = self.holder = self.waiting = None
        self.here = self.ready = False
        if view is not None:
            view.close()

    def picture(self):
        if self.view is None:
            return QImage()
        import base64
        found = _wait(js.shine.web.picture(self.view.number))
        return QImage.fromData(base64.b64decode(found.split(",", 1)[1])) if found else QImage()

    Box.open, Box.keep_place, Box.hideEvent, Box.stop, Box.picture = open_, keep_place, hidden, stop, picture
    Box.become_window = lambda self: None
    Box.play = lambda self, web, quiet=False: self.open(lambda view: view.loadHtml(video_links.page(web, quiet), False))


def _patch_phone_direct(module):
    """The short way to the phone: a page can hold such a line itself, without the helpers Windows needs."""
    from PySide6.QtCore import QObject, Signal
    from webmedia import later

    class DirectLine(QObject):
        answered = Signal(str)
        heard = Signal(dict)
        changed = Signal(bool)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.open, self.line, self.tell = False, None, None

        def start(self, offer):
            if not isinstance(offer, str) or not offer.startswith("v=0") or len(offer) > module.MOST_SDP:
                return False
            self.stop()
            self.tell = create_proxy(lambda kind, value: later(lambda: self.said(line, kind, value)))
            line = self.line = js.shine.phone(offer, self.tell)
            return True

        def said(self, line, kind, value):
            if line is not self.line:
                return
            if kind == "answer":
                self.answered.emit(str(value))
            elif kind == "open":
                self.set_open(bool(value))
            else:
                self.read(str(value))

        read = module.DirectLine.read

        def set_open(self, now):
            if now != self.open:
                self.open = now
                self.changed.emit(now)

        def stop(self):
            line, self.line = self.line, None
            if line is not None:
                line.close()
            self.set_open(False)

    module.DirectLine = DirectLine


_REMOTE_NEEDS = {
    "en": "The phone remote works over the internet and can't connect right now. The code appears here once it does.",
    "tr": "Telefon kumandası internet üzerinden çalışır ve şu an bağlanamıyor. Bağlanınca kod burada görünür.",
    "de": "Die Fernbedienung braucht das Internet und kommt gerade nicht durch. Der Code erscheint hier, sobald es geht.",
    "fr": "La télécommande passe par internet et ne peut pas se connecter pour l'instant. Le code apparaîtra ici dès que possible.",
    "es": "El mando funciona por internet y ahora no puede conectarse. El código aparecerá aquí en cuanto se pueda.",
    "it": "Il telecomando usa internet e ora non riesce a collegarsi. Il codice apparirà qui appena possibile.",
    "pt": "O controle usa a internet e não consegue conectar agora. O código aparece aqui assim que for possível.",
    "nl": "De afstandsbediening werkt via internet en kan nu geen verbinding maken. De code verschijnt hier zodra het kan.",
    "az": "Telefon pultu internet üzərindən işləyir və hazırda qoşula bilmir. Qoşulan kimi kod burada görünəcək.",
    "ru": "Пульт работает через интернет и сейчас не может подключиться. Код появится здесь, как только получится.",
    "pl": "Pilot działa przez internet i teraz nie może się połączyć. Kod pojawi się tutaj, gdy tylko będzie to możliwe.",
    "id": "Remote ponsel memakai internet dan saat ini tidak bisa tersambung. Kode muncul di sini begitu bisa.",
}


def _patch_phone_remote(module):
    """Over the internet only: a page can't serve another page to a phone. So no hotspot is offered."""
    from app import core
    words = "Shine Up could not open the remote on this network. Allow Shine Up in the Windows firewall, or use the internet."
    core.LANGUAGE_TABLE[words] = tuple(_REMOTE_NEEDS.get(str(code)[:2], _REMOTE_NEEDS["en"]) for code in core.LANGUAGE_COLUMNS)
    module.local_addresses = lambda: ["0.0.0.0"] if js.navigator.onLine else []
    module.LocalServer = None
    Remote = module.PhoneRemote

    def judge(self):
        if self.mode != "cloud" or self.joined or self.status == "stopped" or self.online is None:
            return
        self.set_status("blocked" if not self.online or self.waited else "connecting")

    Remote.judge = judge
    begin = Remote.connect_socket

    def connect_socket(self):
        if self.status == "offline":
            self.status = "blocked"
        begin(self)

    Remote.connect_socket = connect_socket


# ---- Live captions: by the browser's own recognition and translation on this computer, in place of the libraries and their files.
_CAPTION_NEEDS = {
    "en": "Your browser downloads what captions need, once. What is said stays on this computer.",
    "tr": "Altyazı için gerekenleri tarayıcın bir kez indirir. Söylenenler bu bilgisayarda kalır.",
    "de": "Dein Browser lädt einmalig, was die Untertitel brauchen. Das Gesagte bleibt auf diesem Computer.",
    "fr": "Votre navigateur télécharge une seule fois ce qu'il faut pour les sous-titres. Ce qui est dit reste sur cet ordinateur.",
    "es": "Tu navegador descarga una sola vez lo que necesitan los subtítulos. Lo que se dice se queda en este ordenador.",
    "it": "Il browser scarica una sola volta ciò che serve ai sottotitoli. Quello che viene detto resta su questo computer.",
    "pt": "Seu navegador baixa uma única vez o que as legendas precisam. O que é dito fica neste computador.",
    "nl": "Je browser downloadt eenmalig wat de ondertiteling nodig heeft. Wat er gezegd wordt blijft op deze computer.",
    "az": "Altyazı üçün lazım olanları brauzerin bir dəfə yükləyir. Deyilənlər bu kompüterdə qalır.",
    "ru": "Браузер один раз скачает всё нужное для субтитров. Сказанное остаётся на этом компьютере.",
    "pl": "Przeglądarka jednorazowo pobierze to, czego potrzebują napisy. To, co mówisz, zostaje na tym komputerze.",
    "id": "Browser mengunduh sekali saja yang diperlukan teks. Yang diucapkan tetap di komputer ini.",
}


def _hears(code):
    return str(getattr(js.shine.hear.state, code, None) or "unavailable")


def _patch_caption_models(module):
    from PySide6.QtCore import QObject, Signal
    from app import core
    from webmedia import later
    core.LANGUAGE_TABLE["Needs a one-time download of {0}. Captions then work without the internet."] = tuple(
        _CAPTION_NEEDS.get(code[:2], _CAPTION_NEEDS["en"]) for code in core.LANGUAGE_COLUMNS)
    missing = module.missing

    def ways(speak, into):
        if not into or into == speak:
            return []
        return [f"{speak}-{into}"] if js.shine.hear.translates() else None

    def lacking(speak, into):
        if not module.spoken(speak):
            return missing(speak, into)
        return [*([] if _hears(speak) == "available" else [f"hear-{speak}"]),
                *(way for way in ways(speak, into) or [] if str(_wait(js.shine.hear.pair(*way.split("-")))) != "available")]

    class Fetch(QObject):
        progress = Signal(float)
        finished = Signal(str)

        def __init__(self, packs, parent=None):
            super().__init__(parent)
            self.packs, self.over = list(packs), False

        def start(self):
            if self.packs == ["cut"]:                      # the background of pictures: app/cutout.py
                address, size, mark, _name = module.files("cut")[0]
                tell = create_proxy(lambda have: later(lambda: None if self.over else self.progress.emit(min(1, have / size))))
                done = js.shine.cut.fetch(address, mark.split(":")[1], tell)
                done.then(create_once_callable(lambda problem: later(lambda: self.end(str(problem)))))
                return
            speech = next((pack[5:] for pack in self.packs if pack.startswith("hear-")), "")
            tell = create_proxy(lambda part: later(lambda: None if self.over else self.progress.emit(float(part))))
            done = js.shine.hear.fetch(speech, to_js([pack for pack in self.packs if not pack.startswith("hear-")]), tell)
            done.then(create_once_callable(lambda problem: later(lambda: self.end(str(problem)))))

        def end(self, problem):
            if not self.over:
                self.over = True
                self.finished.emit(problem)

        def cancel(self):
            self.over = True

    module.spoken = lambda speak: _hears(speak) != "unavailable"
    module.ways, module.missing, module.Fetch = ways, lacking, Fetch
    module.speech = lambda speak: ["hear", f"hear-{speak}"]
    size = module.size
    module.size = lambda packs: size([pack for pack in packs if "-" not in pack])     # the browser says nothing of its own


def _patch_caption_engines(module):
    class Translator:
        def __init__(self, folders):
            self.pair = folders[0].name

        def __call__(self, words):
            return str(_wait(js.shine.hear.translate(self.pair, words)))

    module.libraries = lambda *_: []
    module.runtime = lambda folder: folder
    module.Moonshine = lambda _library, _folder, language: language        # the browser has the model; see Work below
    module.Translator = Translator


def _patch_captions(module):
    from PySide6.QtCore import QObject, Signal
    from webmedia import later

    class Nowhere:
        def put(self, _piece):
            pass

    class Sound:
        """In the place of the format of a piece of sound."""
        name = "Float"
        sampleRate = channelCount = lambda self: 1

        def sampleFormat(self):
            return self

    class Work:
        """The browser listens and tells what it heard."""
        def __init__(self, make_speech, tell):
            self.make_speech, self.tell, self.sound, self.line = make_speech, tell, Nowhere(), None
            self.over = False

        def start(self):
            self.ear = create_proxy(lambda kind, words: later(lambda: self.heard(str(kind), str(words))))
            self.line = js.shine.hear.listen(self.make_speech(), self.ear)

        def heard(self, kind, words):
            if self.over:
                return
            if kind in ("open", "ended"):
                self.tell("heard", (" ".join(words.split()), kind == "ended"))
            else:
                self.tell(kind, words)

        def stop(self):
            self.over = True
            line, self.line = self.line, None
            if line is not None:
                line.close()

    class Microphone(QObject):
        heard = Signal(object, object)
        lost = Signal()

        def __init__(self, _ident="", parent=None, rate=16000):
            super().__init__(parent)
            self.line = None

        every = staticmethod(lambda: [])                   # the browser itself asks which one

        def open(self):
            self.close()
            self.tell = create_proxy(lambda kind, value: later(lambda: self.said(line, str(kind), float(value))))
            line = self.line = js.shine.hear.level(self.tell)
            return True

        def said(self, line, kind, value):
            if line is not self.line:
                return
            if kind == "level":
                self.heard.emit(value, Sound())
            else:
                self.close()
                self.lost.emit()

        def close(self):
            line, self.line = self.line, None
            if line is not None:
                line.close()

    module.Work, module.Microphone, module.loudness = Work, Microphone, lambda value, _sound: value


def _patch_cutout(module):
    class Model:
        def __init__(self, *_):
            pass

        def run(self, picture):
            import numpy as np
            picture = np.ascontiguousarray(picture, np.float32).reshape(-1)
            found = _wait(js.shine.cut.run(to_js(picture), module.SIDE))
            return np.asarray(found.to_py(), np.float32).reshape(module.SIDE, module.SIDE).copy()

        def close(self):
            pass

    module.missing = lambda: [] if js.shine.cut.here else ["cut"]
    module.Model = Model


def _patch_cutout_window(module):
    window = next(one for one in vars(module).values() if isinstance(one, type) and hasattr(one, "choose_folder") and one.__module__ == module.__name__)
    refresh = window.refresh

    def refreshed(self):
        refresh(self)
        self.change.hide()                                 # the browser keeps the file where it wants

    window.refresh = refreshed


def _patch_caption_window(module):
    from PySide6.QtCore import QTimer
    module.available = lambda: any(_hears(code) != "unavailable" for code in ("en", "de", "es"))
    refresh = module.CaptionWindow.refresh

    def refreshed(self):
        refresh(self)
        self.where.hide()                                  # the browser keeps the files where it wants
        self.change.hide()
        self.files.layout().activate()
        self.adjustSize()
        QTimer.singleShot(0, self.adjustSize)              # the text has its width only now

    module.CaptionWindow.refresh = refreshed


# ---- Presentations with a password: the browser's own AES-256-GCM in place of Windows'. The files are the same.
def _scrypt(password, *, salt, n, r, p, maxmem=0, dklen=64):
    import hmac

    def stretched(salt, length):               # PBKDF2 of one round
        return b"".join(hmac.digest(password, salt + number.to_bytes(4), "sha256") for number in range(1, length // 32 + 2))[:length]

    return stretched(js.shine.mix(to_js(stretched(salt, p * 128 * r)), n, r).to_bytes(), dklen)


def _patch_vault(module):
    import hashlib
    hashlib.scrypt = _scrypt

    class Aes:
        def __init__(self, key):
            assert len(key) == 32
            self.key = _wait(js.shine.aes.key(to_js(key)))

        def close(self):
            self.key = None

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.close()

        def seal(self, data, nonce, aad):
            return _wait(js.shine.aes.seal(self.key, to_js(bytes(data)), to_js(nonce), to_js(aad))).to_bytes()

        def open(self, data, nonce, aad):
            got = _wait(js.shine.aes.open(self.key, to_js(bytes(data)), to_js(nonce), to_js(aad))) if len(data) >= 16 else None
            if got is None:
                raise module.Damaged()
            return got.to_bytes()

    module.Aes, module.available = Aes, lambda: True


def _patch_canvas(module):
    """Ctrl+V brings whatever the browser's clipboard holds. An object copied here leaves its words there
    (or an invisible mark), so that it can be told from something copied in another program later."""
    from PySide6.QtWidgets import QApplication
    Canvas = module.SlideCanvas
    copy = Canvas.copy_selected
    mark = [""]

    def copy_selected(self):
        copy(self)
        if 0 <= self.selected < len(self.items):
            words = "\n".join(str(one["text"]) for one in self.clipboard_item if one.get("type") == "text" and one.get("text"))
            mark[0] = words or "\u2063\u2063"
            QApplication.clipboard().setText(mark[0])
            self.copied_elsewhere = False

    def note_copy(self):
        self.copied_elsewhere = not mark[0] or QApplication.clipboard().text() != mark[0]

    Canvas.copy_selected, Canvas.note_copy = copy_selected, note_copy


def _patch_deck_file(module):
    """A damaged file whose data is nested thousands deep is refused, as on the desktop: here Python can't
    notice in time that the browser's stack is used up, and the whole page would stop."""
    import re
    read, piece = module._json, re.compile(rb'"(?:[^"\\]|\\.)*"|[\[{]|[\]}]')

    def _json(data):
        deep = 0
        if data.count(b"[") + data.count(b"{") > 200:
            for one in piece.finditer(data):
                sign = data[one.start()]
                if sign in b"[{":
                    deep += 1
                    if deep > 200:
                        raise module.NotOurs()
                elif sign in b"]}":
                    deep -= 1
        return read(data)

    module._json = _json


def _patch_spelling(module):
    """Only the English word book is here. Beside another language it would call every word of that one wrong."""
    make = module._make
    module._make = lambda tag: make(tag) if tag.startswith("en") else []


def _patch_backups(module):
    """A page can't write into a folder by itself: the backup is one file that is downloaded, and comes back from it."""
    import shutil
    import zipfile
    from PySide6.QtWidgets import QFileDialog
    from app import deck_backup
    from app.core import msg, set_caption
    kind, place = module.DeckBackupMixin, Path("/tmp/backup")
    build, restore = kind.build_backup_settings, kind.restore_backup

    def build_backup_settings(self, section, row, button):
        rows = []

        def own(group, words, note, tool):
            if words in ("Backup folder", "Back up automatically when I save"):
                made = row(hidden, words, note, tool)
            else:
                made = row(group, words, note, tool)
                rows.append(tool)
            return made

        hidden = section()                     # the card these two lie in is never shown
        build(self, section, own, button)
        set_caption(rows[-1], "setText", msg("Open file"))
        card = self.backup_place_row.parentWidget()
        card.hide()

    def back_up(self, asked):
        if self._backup_busy or not asked:
            return
        from app.account import run_async
        self._backup_busy = True
        self.refresh_backup_settings()

        def work():
            shutil.rmtree(place, ignore_errors=True)
            place.mkdir(parents=True)
            count, failed = deck_backup.run(self.projects_dir, place, "web")
            if count:
                name = f"Shine Up {time.strftime('%Y-%m-%d')}.zip"
                part = OUTBOX / (name + ".part")
                with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as whole:
                    for one in sorted(place.glob("*.shineup")):
                        whole.write(one, one.name)
                _sent.pop(name, None)
                part.replace(OUTBOX / name)
            shutil.rmtree(place, ignore_errors=True)
            return count, failed

        run_async(self, work, lambda answer: self._backed_up(asked, *answer), lambda _why: self._backed_up(asked, 0, 1))

    def bring_back(self):
        chosen, _ = QFileDialog.getOpenFileName(self, "", "", "Shine Up (*.zip *.shineup)")
        if not chosen:
            return
        came = Path("/tmp/came-back")
        shutil.rmtree(came, ignore_errors=True)
        came.mkdir()
        try:
            if chosen.lower().endswith(".zip"):
                with zipfile.ZipFile(chosen) as whole:
                    for one in whole.infolist():       # a backup folder of the Windows app that was zipped will do too
                        name = Path(one.filename.replace("\\", "/")).name
                        if name.lower().endswith(".shineup"):
                            with whole.open(one) as get, open(came / name, "wb") as put:
                                shutil.copyfileobj(get, put)
            else:
                shutil.copy(chosen, came)
        except (OSError, zipfile.BadZipFile, RuntimeError) as error:
            module.QMessageBox.warning(self, msg("Backup"), str(error))
            return
        ask, QFileDialog.getExistingDirectory = QFileDialog.getExistingDirectory, staticmethod(lambda *a, **k: str(came))
        try:
            restore(self)
        finally:
            QFileDialog.getExistingDirectory = ask
            shutil.rmtree(came, ignore_errors=True)

    kind.build_backup_settings, kind.back_up_presentations, kind.restore_backup = build_backup_settings, back_up, bring_back


def _patch_import_dialogs(module):
    """The loading card goes at once; waiting to be deleted it stood behind the message that comes next."""
    card = module.ImportProgress
    later = card.deleteLater

    def gone(self):
        self.hide()
        later(self)

    card.deleteLater = gone


def _settings(address):
    """A page of Windows' own settings; the browser asks first. Elsewhere there is no way to open them."""
    if js.shine.settings(address):
        return True
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app.core import current_language
    words = ("Bunu bilgisayarının kendi ayarlarından aç." if current_language() == "tr"
             else "Open this in the settings of your computer.")
    QMessageBox.information(QApplication.activeWindow(), "Shine Up", words)
    return True


def _patch_displays(module):
    from PySide6.QtGui import QGuiApplication
    from app.core import msg

    def name(screen):
        return str(msg("This computer")) if screen is QGuiApplication.primaryScreen() else str(js.shine.second.name() or msg("Display")) + ("" if js.shine.second.name() else " 2")

    module.screen_name = module.qt_screen_name = name
    # The computer's own windows for screens: a page may ask Windows for them, nothing else has such an address.
    module.open_cast_panel = lambda: _settings("ms-settings-connectabledevices:devicediscovery")
    module.open_display_settings = lambda: _settings("ms-settings:display")
    module.extend_displays = lambda: False


def _patch_help(module):
    def web(one):
        if isinstance(one, str):
            return one.replace("Shine Up, Windows için bir sunum", "Shine Up, tarayıcıda çalışan bir sunum").replace("Shine Up is a presentation app for Windows", "Shine Up is a presentation app in your browser")
        if isinstance(one, (list, tuple)):
            return type(one)(map(web, one))
        return {key: web(value) for key, value in one.items()} if isinstance(one, dict) else one

    for name, value in list(vars(module).items()):
        if name.isupper() and isinstance(value, (list, tuple, dict)):
            setattr(module, name, web(value))


# ---- Google and Microsoft: they come back to a page of ours (signedin.html), which hands the one-time code over.
def _patch_account(module):
    page = str(js.URL.new("signedin.html", js.location.href).href).split("?")[0]

    class Back:
        def __init__(self):
            self.code, self.arrived = "", threading.Event()
            self.heard = create_proxy(self.hear)
            self.line = js.BroadcastChannel.new("shineup-signin")
            self.line.addEventListener("message", self.heard)

        def hear(self, event):
            if not self.arrived.is_set():
                self.code = str(event.data or "")
                self.arrived.set()

        def close(self):
            self.line.close()
            self.heard.destroy()

    encode = module.urlencode

    def urlencode(query, *more, **kw):
        return encode({**query, "redirect_to": page} if isinstance(query, dict) and "redirect_to" in query else query, *more, **kw)

    module._CallbackServer, module.urlencode = Back, urlencode


def _patch_about(module):
    module.windows_name = lambda: str(js.shine.browser())
    module.platform = type("platform", (), {"machine": staticmethod(lambda: "web")})


def _patch_print_window(module):
    from app.core import msg
    window, start = module.PrintWindow, module.PrintWindow.__init__

    def started(self, *args, **kw):
        start(self, *args, **kw)
        self.more.hide()                       # the printer's own settings are in the browser's print window

    window.__init__ = started
    window.find_printers = staticmethod(lambda: ([str(msg("Print"))], str(msg("Print"))))


def _patch_print_deck(module):
    def printed(window, _printer, job, in_grey):
        path = Path("/tmp/print.pdf")
        if window.write_print_pdf(path, job, in_grey):
            js.shine.print(to_js(path.read_bytes()))
        path.unlink(missing_ok=True)

    module.PrintMixin.ready_printer = staticmethod(lambda *_: None)
    module.PrintMixin.run_print = printed


# ---- Drawers: a long caption on a page that isn't shown must not push the right edge of the others out of sight.
def _patch_slide_look(module):
    build = module.SlideLookMixin._look_drawer

    def built(*args, **kw):
        drawer, body = build(*args, **kw)
        body.parentWidget().setMinimumWidth(1)
        return drawer, body

    module.SlideLookMixin._look_drawer = built


# ---- Modules that are changed the moment they are imported.
def _patch_video_links(module):
    ask = module.look_up

    def look_up(sign, timeout=6):
        try:
            return ask(sign, timeout)
        except module.NotShared:
            raise
        except OSError:                        # YouTube tells a page of another place nothing: the video still plays
            if not js.navigator.onLine:
                raise
            return "", None

    module.look_up = look_up


_changes = {"app.import_dialogs": _patch_import_dialogs, "app.window.deck_backups": _patch_backups, "app.spelling": _patch_spelling, "app.deck_file": _patch_deck_file, "app.widgets.canvas": _patch_canvas, "app.widgets.print_window": _patch_print_window, "app.window.print_deck": _patch_print_deck,
            "app.window.slide_look": _patch_slide_look, "app.video_links": _patch_video_links, "shine_video": _patch_video, "app.web_slides": _patch_web_slides, "app.widgets.web_view": _patch_web_view,
            "app.vault": _patch_vault, "app.displays": _patch_displays, "app.account": _patch_account, "app.help_content": _patch_help, "app.about": _patch_about, "app.phone_direct": _patch_phone_direct, "app.phone_remote": _patch_phone_remote,
            "app.caption_models": _patch_caption_models, "app.caption_engines": _patch_caption_engines, "app.captions": _patch_captions,
            "app.cutout": _patch_cutout, "app.widgets.cutout_window": _patch_cutout_window,
            "app.widgets.caption_window": _patch_caption_window}


def _install_changes():
    from importlib.machinery import PathFinder

    class Changer:
        @staticmethod
        def find_spec(name, path=None, target=None):
            change = _changes.pop(name, None)
            if change is None:
                return None
            spec = PathFinder.find_spec(name, path)
            if spec is not None:
                run = spec.loader.exec_module

                def changed(module):
                    run(module)
                    change(module)

                spec.loader.exec_module = changed
            return spec

    sys.meta_path.insert(0, Changer)


# ---- Keeping: the presentations live in the browser's own storage.
def _keep():
    from PySide6.QtCore import QTimer
    timer = QTimer()
    timer.setInterval(2000)
    told = []

    def draft(*_):
        main = globals().get("window")
        if main is not None:
            try:
                main.save_recovery_copy()
            except Exception:                  # noqa: BLE001 - the page is closing, the last copy stays
                pass

    def keep():
        main = globals().get("window")
        js.shine.keep()
        js.shine.unsaved = main is not None and bool(main.recovery_paths)
        if js.shine.full and main is not None and not told:
            told.append(1)
            from app.core import saved_language
            main.show_status("Tarayıcının depolama alanı doldu. Son değişiklikler tutulamıyor: sunumunu dosya olarak kaydet."
                             if saved_language() in ("tr", "az") else
                             "The browser's storage is full. The latest changes can't be kept: save your presentation as a file.", 15000)
        elif not js.shine.full:
            told.clear()

    js.shine.draft = create_proxy(draft)
    timer.timeout.connect(keep)
    timer.start()
    return timer


# ---- Progress windows: in the app's colour, and gone at once (one waiting to be deleted would cover what comes next).
def _install_progress(app):
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QProgressDialog
    colours = QPalette(app.palette())
    colours.setColor(QPalette.ColorRole.Highlight, QColor("#ea3d14"))
    colours.setColor(QPalette.ColorRole.Accent, QColor("#ea3d14"))
    app.setPalette(colours, "QProgressBar")
    later = QProgressDialog.deleteLater

    def gone(window):
        window.hide()
        later(window)

    QProgressDialog.deleteLater = gone


# ---- Whole screen: a window that asks for it takes the page there, and leaving it takes the page back.
def _whole_screen(app):
    from PySide6.QtCore import Qt, QTimer
    seen, soon = weakref.WeakSet(), QTimer(app)
    soon.setSingleShot(True)
    soon.setInterval(0)

    def look():
        main = globals().get("window")
        js.shine.light(main is None or main._theme_is_light)
        first = app.primaryScreen()
        seen_ones = [w for w in app.topLevelWidgets() if w.isVisible()]
        js.shine.whole(any(w.windowState() & Qt.WindowState.WindowFullScreen and w.screen() is first for w in seen_ones))
        js.shine.second.show(any(w.screen() is not first for w in seen_ones))

    def came(window):
        if window is not None and window not in seen:
            seen.add(window)
            window.windowStateChanged.connect(lambda _: soon.start())
            window.visibleChanged.connect(lambda _: soon.start())
        soon.start()

    soon.timeout.connect(look)
    app.focusWindowChanged.connect(came)
    return soon


def _install_fonts():
    from PySide6.QtGui import QFont, QFontDatabase
    for path in sorted(Path("/fonts").glob("*.ttf")) + sorted(Path("/fonts").glob("*.otf")):
        QFontDatabase.addApplicationFont(str(path))
    names, twins, forget = set(QFontDatabase.families()), dict(js.shine.twins.to_py()), QFont.removeSubstitutions

    def removed(face):                  # the app forgets its own stand-ins there, not ours
        forget(face)
        if face in twins:
            QFont.insertSubstitution(face, twins[face])

    QFont.removeSubstitutions = staticmethod(removed)
    for asked, twin in twins.items():
        QFont.insertSubstitution(asked, twin)
        names.add(asked)
    QFontDatabase.addApplicationEmojiFontFamily("Twemoji Mozilla")
    QFontDatabase.families = staticmethod(lambda *_: sorted(names))
    QFontDatabase.hasFamily = staticmethod(lambda name: name in names)
    from app import font_fallback
    font_fallback.FALLBACKS.insert(0, "Shine Up Sans")


def prepare():
    sys.frozen, sys._MEIPASS = True, "/app"
    os.environ.update(LOCALAPPDATA=str(HOME), SHINEUP_STORE="1", HOME=str(HOME))
    for folder in (HOME / "ShineUp", INBOX, OUTBOX):
        folder.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, "/app")
    sys.argv = ["ShineUp"]
    _install_threads()
    _install_network()
    _install_qt()
    _install_packages()
    _install_paper()
    import PySide6
    import webmedia
    sys.modules["PySide6.QtMultimedia"] = PySide6.QtMultimedia = webmedia
    _install_changes()


def settle(ms):
    """Lets the interface run for this long (used while trying things out)."""
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _install_models():
    from PySide6.QtCore import Qt
    from app import models
    models.memory = lambda: js.navigator.deviceMemory if hasattr(js.navigator, "deviceMemory") else 8
    measure = models.Models.measure

    def measured(self):
        from app import model_paint
        picture = model_paint.Painter.picture
        if not hasattr(picture, "plain"):              # WebGL's rows come from the bottom up
            def upright(painter, size, orders):
                return picture(painter, size, orders).flipped(Qt.Orientation.Vertical)
            upright.plain = picture
            model_paint.Painter.picture = upright
            start = model_paint.Painter.__init__

            def started(painter):
                # WebGL reads black from a picture that has no smaller copies of itself; one of 1 x 1 needs none.
                from PySide6.QtCore import QSize
                from PySide6.QtGui import QColor, QImage, QRhiTexture
                start(painter)
                for name, colour in (("white", (255, 255, 255)), ("flat", (128, 128, 255))):
                    image = QImage(1, 1, QImage.Format.Format_RGBA8888)
                    image.fill(QColor(*colour))
                    painter.plain[name] = painter.rhi.newTexture(QRhiTexture.Format.RGBA8, QSize(1, 1))
                    painter.plain[name].create()
                    painter.pending.uploadTexture(painter.plain[name], image)

            model_paint.Painter.__init__ = started
        return measure(self)

    models.Models.measure = measured


def furnish(app):
    """What needs Qt's application to be there. The caller keeps the answer: timers that must not go."""
    js.shine.dress()
    js.shine.light(True)
    _install_progress(app)
    _install_fonts()
    _install_models()
    return [_install_files(), _keep(), _whole_screen(app)]


def main(progress=lambda *_: None):
    prepare()
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_CompressHighFrequencyEvents, False)
    app = QApplication(sys.argv)
    kept = furnish(app)                        # noqa: F841
    from app.brand import brand_icon
    from app.core import saved_language, set_ui_language
    from app.tidy import Tidy
    tidy = Tidy()                              # noqa: F841
    app.setWindowIcon(brand_icon())
    set_ui_language(saved_language())
    from app.window.main_window import StageOne
    # Without a frame from its first moment: changing that later builds the whole window's surface twice.
    from app.window import main_window
    plain = main_window.set_caption

    def first(window, *words):
        main_window.set_caption = plain
        window.setWindowFlag(Qt.WindowType.FramelessWindowHint)        # the browser's own window has the frame
        plain(window, *words)

    main_window.set_caption = first
    launch = StageOne._launch_live_presentation

    def launched(self, folder, screens=None):
        """Live Control fills the page: a page has no taskbar to find a covered window with."""
        live = launch(self, folder, screens)
        if live is not None:
            live.setWindowFlag(Qt.WindowType.FramelessWindowHint)
            live.showMaximized()
            live.activateWindow()
        return live

    StageOne._launch_live_presentation = launched
    window = StageOne(lambda *step: js.shine.step(*step))
    window.showMaximized()
    globals().update(app_=app, window=window)
    js.shine.ready()
    app.exec()
    js.shine.over()
