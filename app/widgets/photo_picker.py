"""Photos from the internet beside the slide: a search line and the photos in two columns, more of them on the way down.
A click puts one on the slide, dragging puts it where it is let go."""
from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QDrag, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractScrollArea, QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QToolTip, QVBoxLayout, QWidget,
)

from app.core import current_language, localized_widget, msg, set_caption
from app.design import CORNER, NOTE, SCROLL, SMALL, face, tokens
from app.photo_search import HOME, MIME, PhotoSource

GAP, KEEP = 6, 240              # between photos; how many small pictures stay in memory


class PhotoGrid(QAbstractScrollArea):
    touch_way = "lift"                   # see app.touch
    picked = Signal(dict)
    wanted = Signal(dict)       # a small picture that came into view
    ended = Signal()            # the end is near: more, please

    def __init__(self):
        super().__init__()
        self.setObjectName("photoGrid")
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        set_caption(self, "setAccessibleName", msg("Photos"))
        self.photos, self.boxes, self.small, self.broken = [], [], {}, set()
        self.busy, self.note, self.loading, self.turn = set(), "", False, 0
        self.near = self.at = self.held = -1
        self.verticalScrollBar().valueChanged.connect(self.look)
        self.spin = QTimer(self)
        self.spin.setInterval(40)
        self.spin.timeout.connect(self.step)

    # ----- what is shown
    def clear(self):
        self.photos, self.boxes, self.small, self.broken = [], [], {}, set()
        self.near = self.at = self.held = -1
        self.arrange()
        self.verticalScrollBar().setValue(0)

    def add(self, photos):
        known = {photo["id"] for photo in self.photos}
        for photo in photos:
            if photo["id"] not in known:
                known.add(photo["id"])
                self.photos.append(photo)
        self.arrange()
        self.look()

    def arrange(self):
        """Each photo goes under the shorter column, whole and in its own proportions."""
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn if self.photos else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        wide = (self.viewport().width() - GAP - 4) / 2
        ends, self.boxes = [0.0, 0.0], []
        for photo in self.photos:
            column = 0 if ends[0] <= ends[1] + 1 else 1
            high = min(wide * 1.7, max(wide * .45, wide * photo["h"] / photo["w"]))
            self.boxes.append(QRectF(column * (wide + GAP), ends[column], wide, high))
            ends[column] += high + GAP
        bar = self.verticalScrollBar()
        bar.setPageStep(self.viewport().height())
        bar.setSingleStep(40)
        bar.setRange(0, max(0, round(max(ends)) + (34 if self.loading and self.photos else 0) - self.viewport().height()))
        self.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()
        self.look()

    def look(self, *_):
        """Asks for the small pictures in view and a screen further, and for more photos near the end."""
        top, high = self.verticalScrollBar().value(), self.viewport().height()
        for photo, box in zip(self.photos, self.boxes):
            if box.bottom() > top - high / 2 and box.top() < top + 2 * high and photo["id"] not in self.small and photo["id"] not in self.broken:
                self.wanted.emit(photo)
        self.near = -1
        if self.photos and top + 2 * high >= max(box.bottom() for box in self.boxes[-2:]):
            self.ended.emit()
        self.viewport().update()

    def put_small(self, number, image):
        if all(photo["id"] != number for photo in self.photos):
            return
        if image.isNull():
            self.broken.add(number)
        else:
            self.small[number] = QPixmap.fromImage(image)
            if len(self.small) > KEEP:
                top = self.verticalScrollBar().value()
                far = {photo["id"]: abs(box.center().y() - top) for photo, box in zip(self.photos, self.boxes)}
                self.small.pop(max(self.small, key=lambda one: far.get(one, 0)))
        self.viewport().update()

    def set_busy(self, number, on):
        (self.busy.add if on else self.busy.discard)(number)
        self.turning()

    def set_loading(self, on):
        self.loading = on
        self.arrange()
        self.turning()

    def turning(self):
        on = bool(self.busy or self.loading) and self.isVisible()
        if on != self.spin.isActive():
            self.spin.start() if on else self.spin.stop()
        self.viewport().update()

    def step(self):
        self.turn = (self.turn + 12) % 360
        self.viewport().update()

    def showEvent(self, event):
        super().showEvent(event)
        self.turning()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.spin.stop()

    # ----- drawing
    def ring(self, painter, middle, colour):
        painter.setPen(QPen(QColor(colour), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(middle.x() - 9, middle.y() - 9, 18, 18), -self.turn * 16, 270 * 16)

    def paintEvent(self, _event):
        colours, painter = tokens(self), QPainter(self.viewport())
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        shift, high = self.verticalScrollBar().value(), self.viewport().height()
        for number, (photo, whole) in enumerate(zip(self.photos, self.boxes)):
            box = whole.translated(0, -shift)
            if box.bottom() < 0 or box.top() > high:
                continue
            shape = QPainterPath()
            shape.addRoundedRect(box, CORNER, CORNER)
            picture = self.small.get(photo["id"])
            if picture is None:
                painter.fillPath(shape, QColor(colours["field"]))
            else:
                painter.save()
                painter.setClipPath(shape)
                size = picture.size()
                scale = max(box.width() / size.width(), box.height() / size.height())
                seen = QRectF(0, 0, box.width() / scale, box.height() / scale)
                seen.moveCenter(QRectF(picture.rect()).center())
                painter.drawPixmap(box, picture, seen)
                if number == self.near or number == self.at and self.hasFocus():
                    # Whose photo it is, over its lower edge.
                    shade = QLinearGradient(box.left(), box.bottom() - 34, box.left(), box.bottom())
                    shade.setColorAt(0, QColor(0, 0, 0, 0))
                    shade.setColorAt(1, QColor(0, 0, 0, 190))
                    painter.fillRect(QRectF(box.left(), box.bottom() - 34, box.width(), 34), shade)
                    painter.setPen(QColor("#ffffff"))
                    painter.setFont(face(NOTE))
                    line = painter.fontMetrics().elidedText(photo["by"], Qt.TextElideMode.ElideRight, int(box.width() - 12))
                    painter.drawText(box.adjusted(6, 0, -6, -5), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, line)
                painter.restore()
            if photo["id"] in self.busy:
                painter.fillPath(shape, QColor(0, 0, 0, 120))
                self.ring(painter, box.center(), "#ffffff")
            if number == self.at and self.hasFocus():
                painter.setPen(QPen(QColor(colours["mark"]), 2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(box.adjusted(1, 1, -1, -1), CORNER, CORNER)
        if self.loading:
            end = max((box.bottom() for box in self.boxes), default=0) - shift
            self.ring(painter, QPointF(self.viewport().width() / 2, end + 17 if self.photos else 60), colours["muted"])
        elif self.note and not self.photos:
            painter.setPen(QColor(colours["muted"]))
            painter.setFont(face(SMALL))
            painter.drawText(QRectF(8, 18, self.viewport().width() - 16, 80),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, str(msg(self.note)))
        painter.end()

    # ----- pointer
    def photo_at(self, point):
        spot = QPointF(point.x(), point.y() + self.verticalScrollBar().value())
        return next((number for number, box in enumerate(self.boxes) if box.contains(spot)), -1)

    def mouseMoveEvent(self, event):
        point = event.position()
        if self.held >= 0 and event.buttons() & Qt.MouseButton.LeftButton:
            if (point - self.pressed_at).manhattanLength() >= QApplication.startDragDistance():
                photo, self.held = self.photos[self.held], -1
                self.drag(photo)
            return
        near = self.photo_at(point)
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if near >= 0 else Qt.CursorShape.ArrowCursor)
        if near != self.near:
            self.near = near
            self.viewport().update()

    def drag(self, photo):
        mime = QMimeData()
        mime.setData(MIME, str(photo["id"]).encode())
        carried = QDrag(self)
        carried.setMimeData(mime)
        picture = self.small.get(photo["id"])
        if picture is not None:
            ratio = self.devicePixelRatioF()
            shown = picture.scaled(round(110 * ratio), round(110 * ratio), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            shown.setDevicePixelRatio(ratio)
            carried.setPixmap(shown)
            size = shown.deviceIndependentSize()
            carried.setHotSpot(QPoint(int(size.width() / 2), int(size.height() / 2)))
        carried.exec(Qt.DropAction.CopyAction)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.held, self.pressed_at = self.photo_at(event.position()), event.position()
            self.at = self.held

    def mouseReleaseEvent(self, event):
        held, self.held = self.held, -1
        if held >= 0 and self.photo_at(event.position()) == held:
            self.picked.emit(self.photos[held])

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.Leave and self.near >= 0:
            self.near = -1
            self.viewport().update()
        elif event.type() == QEvent.Type.ToolTip:
            number = self.photo_at(event.pos())
            if number >= 0:
                QToolTip.showText(event.globalPos(), self.photos[number]["tags"], self.viewport())
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if not self.photos or key not in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, Qt.Key.Key_Left, Qt.Key.Key_Right,
                                          Qt.Key.Key_Up, Qt.Key.Key_Down):
            return super().keyPressEvent(event)
        if self.at < 0:
            self.at = 0
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.picked.emit(self.photos[self.at])
            return
        else:
            here = self.boxes[self.at]
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                ways = [n for n, box in enumerate(self.boxes) if (box.x() > here.x() + 1 if key == Qt.Key.Key_Right else box.x() < here.x() - 1)]
            else:
                ways = [n for n, box in enumerate(self.boxes) if abs(box.x() - here.x()) < 1
                        and (box.y() > here.y() if key == Qt.Key.Key_Down else box.y() < here.y())]
            self.at = min(ways, key=lambda n: abs(self.boxes[n].center().y() - here.center().y()), default=self.at)
        box, bar = self.boxes[self.at], self.verticalScrollBar()
        if box.top() < bar.value():
            bar.setValue(int(box.top()))
        elif box.bottom() > bar.value() + self.viewport().height():
            bar.setValue(round(box.bottom() - self.viewport().height()))
        self.viewport().update()


class PhotoPicker(QWidget):
    fetched = Signal(int, str, object)          # the photo, its file, where it was let go (None: clicked)
    closeWanted = Signal()

    def __init__(self, source=None):
        super().__init__()
        self.setObjectName("effectSettings")
        self.source = source or PhotoSource(self)
        self.asked, self.page, self.more = None, 0, False       # what is shown: words and language
        self.places = {}                                        # photo -> where it goes once it is here
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        self.field = QLineEdit()
        self.field.setObjectName("photoSearch")
        self.field.setClearButtonEnabled(True)
        self.field.setMaxLength(100)
        self.field.setFixedHeight(34)
        set_caption(self.field, "setPlaceholderText", msg("Search photos"))
        set_caption(self.field, "setAccessibleName", msg("Search photos"))
        column.addWidget(self.field)
        self.pause = QTimer(self)
        self.pause.setSingleShot(True)
        self.pause.setInterval(700)                             # one search for a word, not one for each letter
        self.pause.timeout.connect(self.search)
        self.field.textChanged.connect(self.typed)
        self.field.returnPressed.connect(self.search)
        self.grid = PhotoGrid()
        self.grid.wanted.connect(self.source.want_small)
        self.grid.ended.connect(self.next_page)
        self.grid.picked.connect(lambda photo: self.take(photo))
        column.addWidget(self.grid, 1)
        self.lost = localized_widget(QLabel, msg("The photo could not be fetched. Check your internet connection and try again."))
        self.lost.setObjectName("photoLost")
        self.lost.setWordWrap(True)
        self.lost.hide()
        column.addWidget(self.lost)
        self.again = localized_widget(QPushButton, msg("Try again"))
        self.again.setObjectName("photoAgain")
        self.again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again.clicked.connect(lambda _=False: self.search(True))
        self.again.hide()
        column.addWidget(self.again)
        row = QHBoxLayout()
        self.origin = QPushButton("Pixabay")                    # Pixabay asks to be named wherever its photos are listed
        self.origin.setObjectName("photoOrigin")
        self.origin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.origin.setToolTip(HOME)
        self.origin.clicked.connect(lambda _=False: QDesktopServices.openUrl(QUrl(HOME)))
        row.addStretch(1)
        row.addWidget(self.origin)
        column.addLayout(row)
        self.source.found.connect(self.show_found)
        self.source.failed.connect(self.show_failed)
        self.source.small.connect(self.grid.put_small)
        self.source.fetched.connect(self.arrived)

    # ----- searching
    def typed(self, text):
        self.pause.stop()
        if len(text.strip()) != 1:                              # a single letter finds nothing worth showing
            self.pause.start()

    def search(self, again=False):
        self.pause.stop()
        asked = " ".join(self.field.text().split()), current_language()
        if asked == self.asked and not again:
            return
        self.asked, self.page, self.more = asked, 0, False
        self.source.forget_small()
        self.grid.note = ""
        self.grid.clear()
        self.again.hide()
        self.grid.set_loading(True)
        self.source.search(*asked)

    def next_page(self):
        if self.more and self.source.asking is None:
            self.more = False
            self.grid.set_loading(True)
            self.source.search(*self.asked, self.page + 1)

    def show_found(self, photos, more, page):
        self.page, self.more = page, more
        self.grid.note = "Nothing here matches. Try another word."
        self.grid.loading = False
        self.grid.add(photos)
        self.grid.turning()

    def show_failed(self, why):
        self.grid.note = "No internet connection" if why == "offline" else "Photos cannot be searched right now."
        self.grid.set_loading(False)
        self.again.setVisible(not self.grid.photos)
        if self.grid.photos:
            self.more = False                                   # what is here stays
        else:
            self.asked = None

    # ----- choosing
    def take(self, photo, place=None):
        if photo["id"] not in self.places:
            self.places[photo["id"]] = place
            self.lost.hide()
            self.grid.set_busy(photo["id"], True)
            self.source.fetch(photo)

    def take_dropped(self, number, place):
        photo = next((one for one in self.grid.photos if one["id"] == number), None)
        if photo is not None:
            self.take(photo, place)

    def arrived(self, number, path):
        self.grid.set_busy(number, False)
        place = self.places.pop(number, None)
        if path:
            self.fetched.emit(number, path, place)
        else:
            self.lost.show()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.field.clear() if self.field.text() else self.closeWanted.emit()
        elif event.key() == Qt.Key.Key_Down and self.field.hasFocus():
            self.grid.setFocus(Qt.FocusReason.TabFocusReason)
            self.grid.keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    def restyle(self):
        c = tokens(self)
        self.field.setStyleSheet(
            f"QLineEdit#photoSearch {{background:{c['field']};color:{c['ink']};border:1px solid {c['field']};border-radius:{CORNER}px;"
            f"padding:0 8px;font-size:13px;selection-background-color:{c['accent']};selection-color:#ffffff;}}"
            f"QLineEdit#photoSearch:focus {{border-color:{c['accent']};}}")
        self.again.setStyleSheet(
            f"QPushButton#photoAgain {{background:{c['field']};color:{c['ink']};border:0;border-radius:{CORNER}px;min-height:30px;max-height:30px;"
            f"padding:0 12px;font-size:13px;font-weight:400;}} QPushButton#photoAgain:hover {{background:{c['field_over']};}}")
        self.lost.setStyleSheet(f"QLabel#photoLost {{background:transparent;color:{c['ink']};font-size:12px;}}")
        self.origin.setStyleSheet(
            f"QPushButton#photoOrigin {{background:transparent;color:{c['muted']};border:0;min-height:18px;max-height:18px;padding:0;"
            f"font-size:12px;font-weight:400;}} QPushButton#photoOrigin:hover {{color:{c['ink']};text-decoration:underline;}}")
        self.grid.setStyleSheet("QAbstractScrollArea#photoGrid {background:transparent;border:0;}" + SCROLL
                                + "QScrollBar:vertical, QWidget#qt_scrollarea_vcontainer {background:transparent;}")
        self.update()
