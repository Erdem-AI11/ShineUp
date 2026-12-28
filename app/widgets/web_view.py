"""Running a page of HTML (app/web_slides.py) in Windows' own web view, closed off from the computer."""
import ctypes
import json
import os
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from app import core, design, web_slides
from app.core import msg
from app.video_links import valid

NEEDS_NET = "This page needs the internet. Parts of it could not be loaded."
NO_VIEW = "This computer has no Microsoft Edge WebView2, which shows web pages. Install it from Microsoft and try again."
VIDEO_NET = "This video needs the internet."
FAILED = "This page could not be shown."
_ready = False


def _prepare():
    global _ready
    if not _ready:
        # Its cache lies with Shine Up's other data; without these it would be made beside the program.
        os.environ.setdefault("WEBVIEW2_USER_DATA_FOLDER", str(Path(core.USER_DATA_DIR) / "web"))
        os.environ["QT_WEBVIEW_PLUGIN"] = "webview2"
        from PySide6.QtWebView import QtWebView
        QtWebView.initialize()
        # The page's box is the only part of Shine Up that is a window of its own.
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontCreateNativeWidgetSiblings)
        _ready = True


class WebBox(QWidget):
    """One running page. It is unseen until the page is there; `said` carries the page's few words."""
    said = Signal(str)
    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.view = self.holder = self.waiting = None
        self.here = self.ready = False
        self.asking = QTimer(self)               # the web view has no signal of its own for what a page says
        self.asking.setInterval(70)
        self.asking.timeout.connect(self.ask)
        self.whole = QVBoxLayout(self)
        self.whole.setContentsMargins(0, 0, 0, 0)

    def run(self, html, wide=0, show=False, more=False):
        """wide: the width the page is laid out for, however small the box; 0 is the box's own."""
        self.waiting, self.ready = (web_slides.framed(html[:web_slides.MOST]), wide, show, more), False
        if self.view is not None:
            self.fill()
            return
        self.open(lambda view: view.loadHtml(web_slides.SHELL))

    def play(self, web, quiet=False):
        """A YouTube video (app/video_links.py) in place of a page."""
        from PySide6.QtCore import QUrl
        from app import video_links
        self.open(lambda view: view.setUrl(QUrl(video_links.host().address(web, quiet))))

    def open(self, load):
        if not web_slides.available():
            self.failed.emit(str(msg(NO_VIEW)))
            return
        try:
            _prepare()
            self.become_window()
            from PySide6.QtWebView import QWebView, QWebViewSettings
            self.view = QWebView()
            settings, kind = self.view.settings(), QWebViewSettings.WebAttribute
            settings.setAttribute(kind.AllowFileAccess, False)
            settings.setAttribute(kind.LocalContentCanAccessFileUrls, False)
            settings.setAttribute(kind.LocalStorageEnabled, False)
            self.view.loadingChanged.connect(self.loading)
            self.holder = QWidget.createWindowContainer(self.view, self)
            self.whole.addWidget(self.holder)
            load(self.view)
        except (ImportError, RuntimeError):
            self.stop()
            self.failed.emit(str(msg(FAILED)))

    def become_window(self):
        """Only this box is a window of its own. Everything around it must not be: the library's thin outline, which lies
        over the whole page, covered it then. Qt keeps to that only for a box that has its place and was shown once."""
        if self.testAttribute(Qt.WidgetAttribute.WA_NativeWindow):
            return
        unseen = self.isHidden()
        self.show()
        self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setHidden(unseen)
        self.keep_place()

    def keep_place(self):
        """Qt puts such a window where the box lies in its own parent, not in Shine Up's window."""
        window, around = self.windowHandle(), self.nativeParentWidget()
        if window is not None and around is not None:
            spot = self.mapTo(around, QPoint())
            if window.position() != spot:
                window.setPosition(spot)

    def moveEvent(self, event):
        super().moveEvent(event)
        self.keep_place()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.keep_place()

    def showEvent(self, event):
        super().showEvent(event)
        self.keep_place()

    def loading(self, about):
        if about.status() == about.LoadStatus.Succeeded:
            self.here = True
            self.fill()
            self.asking.start()
        elif about.status() == about.LoadStatus.Failed and not self.here:
            self.failed.emit(str(msg(FAILED)))

    def fill(self):
        if not self.here or self.waiting is None:
            return
        (html, wide, show, more), self.waiting = self.waiting, None
        for at in range(0, len(html), 200_000):
            self.tell(f"part({json.dumps(html[at:at + 200_000])})")
        self.tell(f"start({int(wide)},{json.dumps(bool(show))},{json.dumps(bool(more))})")

    def tell(self, script):
        if self.view is not None:
            self.view.runJavaScript(script, lambda _answer: None)

    def ask(self):
        if self.view is not None:
            self.keep_place()              # something around it may have moved
            self.view.runJavaScript("take()", self.heard)

    def heard(self, words):
        for word in words.split() if isinstance(words, str) else ():
            if self.view is None:
                return
            if word == "ready":
                self.ready = True
            self.said.emit(word)

    def press(self, key):
        self.tell(f"key({json.dumps(key)})")

    def take_keys(self):
        if self.view is not None:
            self.holder.setFocus()
            self.view.requestActivate()
            self.tell("hold()")

    def stop(self):
        view, holder = self.view, self.holder
        self.asking.stop()
        self.view = self.holder = self.waiting = None
        self.here = self.ready = False
        if view is not None:
            view.loadingChanged.disconnect(self.loading)
        if holder is not None:
            holder.hide()
            holder.deleteLater()          # the view inside goes with it

    def picture(self):
        """What the page shows now."""
        if self.holder is None:
            return QImage()
        from ctypes import wintypes as w
        user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
        handle = w.HWND(int(self.window().winId()))
        area = w.RECT()
        user.GetClientRect(handle, ctypes.byref(area))
        for call in (user.GetDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, gdi.SelectObject):
            call.restype = ctypes.c_void_p
        screen = ctypes.c_void_p(user.GetDC(None))
        memory = ctypes.c_void_p(gdi.CreateCompatibleDC(screen))
        bitmap = ctypes.c_void_p(gdi.CreateCompatibleBitmap(screen, area.right, area.bottom))
        before = ctypes.c_void_p(gdi.SelectObject(memory, bitmap))
        try:
            user.PrintWindow(handle, memory, 3)        # 3: the window's inside, with what the graphics card draws
            gdi.SelectObject(memory, before)
            return QImage.fromHBITMAP(bitmap.value).copy()
        finally:
            gdi.DeleteObject(bitmap)
            gdi.DeleteDC(memory)
            user.ReleaseDC(None, screen)


class Snapper(QObject):
    """The page's picture for the slide, taken in a window beside every screen."""
    taken = Signal(str, QImage)
    WAIT = 1200                 # ms after loading: what comes in with a motion is there

    def __init__(self, parent=None):
        super().__init__(parent)
        self.window = self.box = None
        self.html, self.woken = "", False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.take)

    def ask(self, html, size):
        self.stop()
        self.html = html
        window = self.window = QWidget(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        ratio = window.devicePixelRatioF()
        scale = 1600 / max(size)
        window.setGeometry(QRect(-9000, -9000, round(size[0] * scale / ratio), round(size[1] * scale / ratio)))
        self.box = WebBox(window)
        self.box.setGeometry(window.rect())
        self.box.said.connect(self.heard)
        self.box.failed.connect(lambda _why: self.stop())
        window.show()
        self.box.run(html, page_width(size))

    def heard(self, word):
        if word == "ready":
            self.woken = False
            self.timer.start(self.WAIT)
        elif word == "missing":                 # without the internet it does not look as it should
            QTimer.singleShot(0, self, self.stop)

    def take(self):
        image = self.box.picture() if self.box is not None else QImage()
        if not self.woken and not image.isNull():
            self.woken = True              # a window nobody sees draws nothing new until it is asked: this one was old
            self.timer.start(500)
            return
        html = self.html
        self.stop()
        if not image.isNull():
            self.taken.emit(html, image)

    def stop(self):
        self.timer.stop()
        if self.window is not None:
            self.box.stop()
            self.window.hide()
            self.window.deleteLater()
            self.window = self.box = None


def page_width(size):
    """A page is laid out as on a screen of this many points across, in a small box too."""
    return round(1280 * size[0] / max(size)) if size[0] < size[1] else 1280


class WebStage(QObject):
    """The pages of a slide on show, over `host` where `place` says the slide lies.

    `step(way)` is asked for when the page has nothing more to show that way; `leave()` when Esc is pressed in it."""

    film = quiet = False         # a YouTube video; without sound

    def __init__(self, host, place, step, leave, menu, more):
        super().__init__(host)
        self.host, self.place, self.step, self.leave, self.menu, self.more = host, place, step, leave, menu, more
        self.item = self.box = self.key = self.note = None
        self.size, self.hidden = (960, 540), False
        host.installEventFilter(self)

    def enter(self, items, size):
        """The slide on show has these objects now. Only one page runs at a time: the one that lies on top."""
        item = next((i for i in reversed(items) if i.get("web") and not i.get("hidden") and ("video" not in i["web"] or valid(i["web"]))), None)
        self.size = size
        self.film = item is not None and "video" in item["web"]
        if item is not None and self.item is not None and item["web"].get("id") == self.item["web"].get("id") and self.box is not None:
            self.item = item
            self.arrange()
            return
        self.close()
        self.item = item
        if item is None:
            return
        if self.film or web_slides.trusted(item["web"].get("html", "")):
            self.start()
        else:
            self.key = design.WorkButton("main", self.host)
            self.key.setText(str(msg("Start")))
            self.key.setToolTip(str(msg("This page runs its own code. Start it only if you trust where it came from.")))
            self.key.setCursor(Qt.CursorShape.PointingHandCursor)
            self.key.clicked.connect(lambda _=False: self.allow())
            self.arrange()

    def allow(self):
        if self.item is not None:
            web_slides.trust(self.item["web"].get("html", ""))
            self.start()

    def start(self):
        if self.key is not None:
            self.key.hide()
            self.key.deleteLater()
            self.key = None
        self.box = WebBox(self.host)
        self.box.hide()
        self.box.said.connect(self.heard)
        self.box.failed.connect(self.tell)
        self.arrange()
        if self.film:
            self.box.play(self.item["web"], self.quiet)
        else:
            self.box.run(self.item["web"].get("html", ""), 0, True, bool(self.more()))

    def running(self):
        return self.box is not None and self.box.ready and not self.hidden

    def heard(self, word):
        if word == "ready":
            self.arrange()
            if self.box is not None and self.box.view is not None:
                self.box.view.installEventFilter(self)       # keys that Windows leaves with the frame around the page
            if self.running():
                self.box.take_keys()
        elif word in ("after", "before", "go-after", "go-before"):
            way = 1 if word.endswith("after") else -1
            QTimer.singleShot(0, self, lambda: self.step(way))
        elif word == "leave":
            QTimer.singleShot(0, self, self.leave)
        elif word == "menu" and self.menu is not None:
            QTimer.singleShot(0, self, self.menu)
        elif word == "missing":
            self.tell(str(msg(VIDEO_NET if self.film else NEEDS_NET)))

    def press(self, way):
        """A step from a remote or a key of the show's window goes to the page. False when none runs."""
        if not self.running():
            return False
        self.box.press("ArrowRight" if way > 0 else "ArrowLeft")
        return True

    NAMES = {Qt.Key.Key_Right: "ArrowRight", Qt.Key.Key_PageDown: "ArrowRight", Qt.Key.Key_Left: "ArrowLeft", Qt.Key.Key_PageUp: "ArrowLeft",
             Qt.Key.Key_Up: "ArrowUp", Qt.Key.Key_Down: "ArrowDown", Qt.Key.Key_Return: "Enter", Qt.Key.Key_Enter: "Enter",
             Qt.Key.Key_Home: "Home", Qt.Key.Key_End: "End"}

    def type(self, event):
        """A key that came to Shine Up's window, not to the page: it is the page's as well. False when none runs."""
        name = self.NAMES.get(event.key()) or (event.text() if event.text().isprintable() else "")
        if not name or not self.running() or event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            return False
        self.box.press(name)
        return True

    def tell(self, words):
        """A line over the page for a while; a small window, since nothing of ours is drawn over a web view."""
        from PySide6.QtWidgets import QLabel
        if self.note is not None:
            return
        note = self.note = QLabel(words, self.host, Qt.WindowType.ToolTip)
        note.setFont(design.face(design.TEXT))
        note.setWordWrap(True)
        note.setStyleSheet("QLabel {background:#1c1e23;color:#f2f3f5;padding:12px 16px;border:0;}")
        note.setFixedWidth(min(460, max(200, self.host.width() - 40)))
        note.adjustSize()
        note.move(self.host.mapToGlobal(self.host.rect().center()).x() - note.width() // 2, self.host.mapToGlobal(self.host.rect().topLeft()).y() + 24)
        if self.host.isVisible():
            note.show()
        QTimer.singleShot(6000, self, lambda: self.forget(note))

    def forget(self, note):
        if self.note is note and note is not None:
            self.note = None
            note.hide()
            note.deleteLater()

    def hide_page(self, hidden):
        if hidden != self.hidden:
            self.hidden = hidden
            self.arrange()
            if self.running():
                self.box.take_keys()

    def arrange(self):
        if self.item is None:
            return
        slide, (wide, tall) = self.place(), self.size
        if slide.isEmpty():
            return
        x, y = slide.width() / wide, slide.height() / tall
        box = QRect(round(slide.x() + self.item["x"] * x), round(slide.y() + self.item["y"] * y),
                    max(1, round(self.item["w"] * x)), max(1, round(self.item["h"] * y)))
        if self.box is not None:
            self.box.setGeometry(box)
            self.box.setVisible(not self.hidden)
            if not self.box.ready:
                self.box.lower()
            else:
                self.box.raise_()
        if self.key is not None:
            size = self.key.sizeHint()
            self.key.resize(max(140, size.width()), 44)
            self.key.move(box.center().x() - self.key.width() // 2, box.center().y() - 22)
            self.key.setVisible(not self.hidden)
            self.key.raise_()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and watched is not self.host:
            if event.key() == Qt.Key.Key_Escape:
                self.heard("leave")
            else:
                self.type(event)
            return True
        if watched is self.host and event.type() == QEvent.Type.Resize and self.item is not None:
            QTimer.singleShot(0, self, self.arrange)
        return False

    def close(self):
        if self.box is not None:
            self.box.said.disconnect(self.heard)
            self.box.stop()
            self.box.hide()
            self.box.deleteLater()
        if self.key is not None:
            self.key.hide()
            self.key.deleteLater()
        self.forget(self.note)
        self.item = self.box = self.key = None
