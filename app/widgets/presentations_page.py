"""All presentations: the home page's cards, every one of them, the pinned first and then the latest.

A click opens a presentation, the small arrow beside its name starts it, the rest is behind a right click."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPolygonF
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from app import design, identity
from app.core import msg, set_caption
from app.widgets.backdrop import Backdrop
from app.widgets.home_list import RecentCard, RecentList, Washed, Words


class Title(Words):
    """The page's name, in the face of the masthead."""

    def __init__(self):
        super().__init__(30)
        self.setFixedHeight(42)

    def sizeHint(self):
        return QSize(QFontMetrics(identity.display_font(30)).horizontalAdvance(self.words) + 4, self.height())

    def paintEvent(self, event):
        if not identity.direction():
            super().paintEvent(event)
            return
        p = QPainter(self)
        p.setFont(identity.display_font(30))
        p.setPen(QColor(design.tokens(self)["ink"]))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.words)
        p.end()


class PresentationCard(RecentCard):
    KEYS = 32                       # room for the arrow after the name
    startAsked = Signal()
    removeAsked = Signal()
    on_key = False

    def start_rect(self):
        return QRectF(self.width() - self.MARGIN - 30, self.height() - self.CAPTION + 10, 28, 28)

    def pin_rect(self):
        return self.start_rect().translated(-self.KEYS, 0)

    def press_at(self, point):
        # A finger is broader than the arrow.
        if self.start_rect().adjusted(-2, -6, 8, 8).contains(point):
            self.startAsked.emit()
        else:
            super().press_at(point)

    def mouseMoveEvent(self, event):
        on_key = self.start_rect().contains(event.position())
        if on_key != self.on_key:
            self.on_key = on_key
            self.setToolTip(str(msg("Start presentation")) if on_key else self.hint)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.on_key = False
        self.setToolTip(self.hint)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete:
            if not event.isAutoRepeat():
                self.removeAsked.emit()
        else:
            super().keyPressEvent(event)

    def paint_keys(self, p, c, hovered):
        spot, ink = self.start_rect(), c["muted"]
        p.setPen(Qt.PenStyle.NoPen)
        if hovered and self.on_key:
            p.setBrush(QColor(c["field_over"]))
            p.drawRoundedRect(spot, design.CORNER, design.CORNER)
            ink = c["accent"]
        x, y = spot.center().x(), spot.center().y()
        p.setBrush(QColor(ink))
        p.drawPolygon(QPolygonF([QPointF(x - 4, y - 6), QPointF(x + 6.5, y), QPointF(x - 4, y + 6)]))


class PresentationsPage(Washed):
    EDGE = 28

    def __init__(self, fill, foot, empty):
        super().__init__()
        self.fill, self.foot, self.empty = fill, foot, empty
        self.nav_name = "All presentations"
        self.title, self.list = Title(), RecentList()
        set_caption(self.title, "setText", msg("All presentations"))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.verticalScrollBar().setStyleSheet(design.SCROLL)
        self.scroll.setStyleSheet("QScrollArea {background:transparent;}")
        content = QWidget()
        self.rows = QVBoxLayout(content)
        self.rows.setSpacing(0)
        self.rows.addWidget(self.title)
        self.rows.addSpacing(10)
        self.rows.addWidget(self.list)
        self.rows.addWidget(empty, 1)
        self.rows.addStretch(0)
        self.scroll.setWidget(content)
        self.scroll.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.addWidget(self.scroll)
        Backdrop(content, empty, fade_top=90)
        self.scroll.viewport().installEventFilter(self)

    def fit(self):
        """The scroll bar lies in the right margin, so the cards keep their size when it comes."""
        edge = self.EDGE if self.width() >= 560 else 14
        taken = self.scroll.width() - self.scroll.viewport().width()
        self.rows.setContentsMargins(edge, 22, max(0, edge - taken), self.foot())

    def eventFilter(self, _watched, event):
        if event.type() == event.Type.Resize and self.isVisible():
            self.fit()
        return False

    def showEvent(self, event):
        if not event.spontaneous():
            self.fit()
            self.fill()                 # what changed while another page was in front
        super().showEvent(event)

    def show_cards(self, cards):
        self.list.fill(cards)
        self.list.setVisible(bool(cards))
        self.empty.setVisible(not cards)
