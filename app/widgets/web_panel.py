"""The right half of "Create with code" while the text is a page of HTML: its slide, and the page running in it."""
from PySide6.QtCore import QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from app import design, web_slides
from app.core import msg, set_caption
from app.slide_size import slide_size
from app.widgets.web_view import NEEDS_NET, Snapper, WebBox, page_width


class WebPanel(QWidget):
    said = Signal(str)                     # a line for the user, "" when all is well
    present = Signal()

    def __init__(self):
        super().__init__()
        self.html, self.size_, self.on = "", (960, 540), False
        self.pictures = {}                 # the page's text: its picture for the slide
        self.box = WebBox(self)
        self.box.hide()
        self.box.said.connect(self.heard)
        self.box.failed.connect(self.fail)
        self.snapper = Snapper(self)
        self.snapper.taken.connect(self.keep_picture)
        self.run_key, self.show_key = design.WorkButton(), design.WorkButton()
        for key, words, call in ((self.run_key, "Start", self.turn), (self.show_key, "Full screen", self.present.emit)):
            key.setParent(self)
            set_caption(key, "setText", msg(words))
            key.clicked.connect(lambda _=False, call=call: call())
        self.again = QTimer(self)
        self.again.setSingleShot(True)
        self.again.setInterval(900)
        self.again.timeout.connect(self.run)

    def show_page(self, html, size):
        size = slide_size({"size": size})
        if html == self.html and size == self.size_:
            return
        self.html, self.size_ = html, size
        self.arrange()
        self.update()
        if self.on:
            self.again.start()

    def turn(self):
        if self.on:
            self.stop()
        else:
            web_slides.trust(self.html)
            self.run()

    def run(self):
        self.on = True
        set_caption(self.run_key, "setText", msg("Stop"))
        self.said.emit("")
        self.arrange()
        self.box.show()
        self.box.run(self.html, page_width(self.size_))
        if self.on and self.html not in self.pictures:
            self.snapper.ask(self.html, self.size_)

    def stop(self):
        self.on = False
        self.again.stop()
        self.snapper.stop()
        self.box.stop()
        self.box.hide()
        set_caption(self.run_key, "setText", msg("Start"))
        self.arrange()
        self.update()

    def fail(self, words):
        self.stop()
        self.said.emit(words)

    def heard(self, word):
        if word == "missing":
            self.said.emit(str(msg(NEEDS_NET)))
        elif word == "full":
            self.present.emit()

    def keep_picture(self, html, image):
        self.pictures = {html: image}
        self.update()

    def picture(self):
        return self.pictures.get(self.html, QImage())

    # ----- places -----------------------------------------------------------------------------------------------
    def slide(self):
        wide, tall = self.size_
        room, high = max(40, self.width() - 6), max(40, self.height() - design.CONTROL - 18)
        scale = min(room / wide, high / tall)
        return QRect(3 + round((room - wide * scale) / 2), 3, round(wide * scale), round(tall * scale))

    def arrange(self):
        box = self.slide()
        self.box.setGeometry(box)
        x = box.left()
        for key in (self.run_key, self.show_key):
            key.setGeometry(x, box.bottom() + 13, key.sizeHint().width(), design.CONTROL)
            x += key.width() + 8

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.on:
            self.stop()

    def paintEvent(self, _event):
        p, c, box = QPainter(self), design.tokens(self), QRectF(self.slide())
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        image = self.picture()
        if image.isNull():
            image = web_slides.plain_picture(web_slides.title_of(self.html), round(box.width() * 1.5), round(box.height() * 1.5))
        p.drawImage(box, image)
        p.setPen(QPen(QColor(c["rule"]), 1))
        p.drawRect(box.adjusted(-.5, -.5, .5, .5))
        p.end()
