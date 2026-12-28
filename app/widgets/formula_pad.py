"""Where a formula is written with the pen, the finger or the mouse; what was read goes into the field above."""
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.core import localized_widget, msg
from app.design import CORNER, tokens
from app.widgets.tool_parts import icon_button

REST = 450                      # ms after the pen is lifted before the writing is read


class FormulaPad(QWidget):
    read = Signal(str)          # what the writing says; "" when it says nothing yet
    started = Signal()          # the first stroke on an empty pad

    def __init__(self, parent=None):
        super().__init__(parent)
        self.strokes, self.now, self.recogniser = [], None, None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMinimumHeight(170)
        self.setAccessibleName(str(msg("Handwriting")))
        self.rest = QTimer(self, interval=REST)
        self.rest.setSingleShot(True)
        self.rest.timeout.connect(self.ask)
        corner = QHBoxLayout()
        corner.setSpacing(2)
        corner.addStretch()
        self.undo_button = icon_button("undo", msg("Undo"), self.undo)
        self.clear_button = icon_button("delete", msg("Clear"), self.clear)
        for button in (self.undo_button, self.clear_button):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            corner.addWidget(button)
        column = QVBoxLayout(self)
        column.setContentsMargins(6, 6, 6, 6)
        column.addLayout(corner)
        column.addStretch()
        self.show_buttons()

    def showEvent(self, event):
        super().showEvent(event)
        for button in (self.undo_button, self.clear_button):
            button.draw()

    def show_buttons(self):
        for button in (self.undo_button, self.clear_button):
            button.setVisible(bool(self.strokes))

    def engine(self):
        if self.recogniser is None:
            from app.ink_math import Recogniser
            self.recogniser = Recogniser(self.window())
            self.recogniser.found.connect(self.answered)
        return self.recogniser

    def ask(self):
        if self.strokes:
            self.engine().read([[(p.x(), p.y()) for p in stroke] for stroke in self.strokes])

    def answered(self, words):
        if self.strokes and self.now is None:
            self.read.emit(words)

    def changed(self):
        self.show_buttons()
        self.update()
        if self.recogniser is not None:
            self.recogniser.waiting = False             # an older reading no longer counts
        self.rest.start()

    def undo(self):
        if self.strokes:
            self.strokes.pop()
            self.changed()
            if not self.strokes:
                self.read.emit("")

    def clear(self):
        """The writing and what was read from it."""
        self.wipe()
        self.read.emit("")

    def wipe(self):
        """The writing only: what was read stays in the formula."""
        self.strokes, self.now = [], None
        self.changed()

    def close_engine(self):
        self.rest.stop()
        if self.recogniser is not None:
            self.recogniser.close()

    # ----- the pen -----------------------------------------------------------------------------------------------------
    def down(self, spot):
        if not self.strokes:
            self.started.emit()
        self.now = [spot]
        self.strokes.append(self.now)
        self.rest.stop()
        if self.recogniser is not None:
            self.recogniser.waiting = False
        self.update()

    def move(self, spot):
        if self.now is not None:
            spot = QPointF(max(1, min(self.width() - 1, spot.x())), max(1, min(self.height() - 1, spot.y())))
            if (spot - self.now[-1]).manhattanLength() >= 1:
                self.now.append(spot)
                self.update()

    def up(self):
        if self.now is not None:
            self.now = None
            self.changed()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.down(event.position())

    def mouseMoveEvent(self, event):
        self.move(event.position())

    def mouseReleaseEvent(self, _event):
        self.up()

    def tabletEvent(self, event):
        {QEvent.Type.TabletPress: lambda: self.down(event.position()), QEvent.Type.TabletMove: lambda: self.move(event.position()),
         QEvent.Type.TabletRelease: self.up}.get(event.type(), lambda: None)()
        event.accept()

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(c["muted"]), 1))
        p.setBrush(QColor(c["field"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), CORNER, CORNER)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(c["ink"]), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        for stroke in self.strokes:
            path = QPainterPath(stroke[0])
            for one, two in zip(stroke[1:], stroke[2:]):
                path.quadTo(one, (one + two) / 2)
            path.lineTo(stroke[-1] + (QPointF(.1, 0) if len(stroke) == 1 else QPointF()))
            p.drawPath(path)

    def sizeHint(self):
        return QSize(500, 170)


def pad_page():
    """(page, pad): the pad, or why there is none on this computer (then the pad is None)."""
    from app.ink_math import available
    if available():
        pad = FormulaPad()
        return pad, pad
    page = QWidget()
    page.setObjectName("toolPlain")
    column = QVBoxLayout(page)
    column.setSpacing(10)
    words = localized_widget(QLabel, msg("Handwriting needs “Math Recognizer”, a free part of Windows. Add it under Optional features, then open this window again."))
    words.setWordWrap(True)
    column.addStretch()
    column.addWidget(words)
    go = localized_widget(QPushButton, msg("Open Windows settings"))
    go.setAutoDefault(False)
    go.setCursor(Qt.CursorShape.PointingHandCursor)
    go.clicked.connect(lambda _=False: QDesktopServices.openUrl(QUrl("ms-settings:optionalfeatures")))
    column.addWidget(go, 0, Qt.AlignmentFlag.AlignLeft)
    column.addStretch()
    return page, None
