"""The recycle bin: the deleted presentations as cards on a pane of frosted glass, on the editor's ground.

Each card shows the first slide, the name, when it was deleted and how many slides it has. Pointing at a card
(or choosing it) shows two round keys on its picture: bring it back, delete it for good. Several cards can be
chosen at once (Ctrl / Shift); the keys at the top then act on all of them."""
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QStackedWidget, QStyle,
                               QStyledItemDelegate, QToolTip, QVBoxLayout, QWidget)

from app.core import msg, set_caption, localized_widget
from app.widgets.panels import ProjectRows

COVER = QSize(232, 130)
CARD = QSize(COVER.width() + 16, COVER.height() + 66)
GRID = QSize(CARD.width() + 14, CARD.height() + 14)
CHIP = 30
ROLE_TITLE, ROLE_META, ROLE_PICTURE = Qt.ItemDataRole.UserRole + 1, Qt.ItemDataRole.UserRole + 2, Qt.ItemDataRole.UserRole + 3


def _light(widget):
    return getattr(widget.window(), "_theme_is_light", True) if widget is not None else True


def _font(size, weight=QFont.Weight.Normal):
    font = QFont("Segoe UI")
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


def paint_symbol(p, kind, centre, colour, size=1.0):
    """The restore arrow or the bin, in strokes, around `centre`."""
    p.save()
    p.translate(centre)
    p.scale(size, size)
    p.setPen(QPen(colour, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if kind == "restore":
        p.drawArc(QRectF(-5.5, -5.5, 11, 11), 100 * 16, 260 * 16)
        head = QPainterPath(QPointF(-4.6, -7.4))
        head.lineTo(-1.2, -5.2)
        head.lineTo(-3.6, -2.2)
        p.drawPath(head)
    else:
        p.drawLine(QPointF(-6, -4.5), QPointF(6, -4.5))
        p.drawLine(QPointF(-2, -6.5), QPointF(2, -6.5))
        body = QPainterPath(QPointF(-4.6, -4.5))
        body.lineTo(-3.8, 6.5)
        body.lineTo(3.8, 6.5)
        body.lineTo(4.6, -4.5)
        p.drawPath(body)
        p.drawLine(QPointF(-1.3, -1.8), QPointF(-1.1, 4))
        p.drawLine(QPointF(1.3, -1.8), QPointF(1.1, 4))
    p.restore()


class TrashCardDelegate(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.view = view

    @staticmethod
    def card_rect(rect):
        box = QRectF(rect)
        return QRectF(box.center().x() - CARD.width() / 2, box.top() + 4, CARD.width(), CARD.height())

    def cover_rect(self, rect):
        card = self.card_rect(rect)
        return QRectF(card.left() + 8, card.top() + 8, COVER.width(), COVER.height())

    def chip_rects(self, rect):
        cover = self.cover_rect(rect)
        top = cover.top() + 8
        delete = QRectF(cover.right() - 8 - CHIP, top, CHIP, CHIP + 3)
        restore = QRectF(delete.left() - 6 - CHIP, top, CHIP, CHIP + 3)
        return {"restore": restore, "delete": delete}

    def sizeHint(self, option, index):
        return GRID

    def paint(self, p, option, index):
        from app import design
        from app.widgets.home_list import draw_cover
        from app.widgets.live_keys import paint_key
        light = _light(self.view)
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        over = index == self.view.hovered_index()
        card = self.card_rect(option.rect)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        lift = self.view.lift(index)
        card = card.translated(0, -2 * lift)
        p.setPen(Qt.PenStyle.NoPen)
        # The card: a field a shade off the pane, lit along its top.
        if light:
            p.setBrush(QColor(255, 255, 255, 235 if (over or chosen) else 205))
        else:
            p.setBrush(QColor(38, 43, 52, 235) if (over or chosen) else QColor(30, 34, 41, 225))
        p.drawRoundedRect(card, 12, 12)
        if not chosen:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(24, 36, 56, 20) if light else QColor(255, 255, 255, 16), 1))
            p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 12, 12)
            p.setPen(Qt.PenStyle.NoPen)
        if light and (over or chosen):
            for ring in (3, 2, 1):
                p.setBrush(QColor(30, 46, 72, 6))
                p.drawRoundedRect(card.adjusted(-ring, -ring + 3, ring, ring + 3), 12 + ring, 12 + ring)
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawRoundedRect(card, 12, 12)
        if chosen:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#ea3d14" if light else "#f2552d"), 2))
            p.drawRoundedRect(card.adjusted(1, 1, -1, -1), 11, 11)
        cover = self.cover_rect(option.rect).translated(0, -2 * lift)
        colours = design.LIGHT if light else design.DARK
        draw_cover(p, cover, index.data(ROLE_PICTURE), colours, corner=8)
        # Name and details under the picture.
        ink = QColor("#22262c" if light else "#eceef2")
        muted = QColor("#69707a" if light else "#a2a8b2")
        text_left, width = cover.left() + 2, cover.width() - 4
        p.setFont(_font(13, QFont.Weight.DemiBold))
        p.setPen(ink)
        name = p.fontMetrics().elidedText(str(index.data(ROLE_TITLE) or ""), Qt.TextElideMode.ElideRight, int(width))
        p.drawText(QRectF(text_left, cover.bottom() + 10, width, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        p.setFont(_font(11, QFont.Weight.Medium))
        p.setPen(muted)
        meta = p.fontMetrics().elidedText(str(index.data(ROLE_META) or ""), Qt.TextElideMode.ElideRight, int(width))
        p.drawText(QRectF(text_left, cover.bottom() + 30, width, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, meta)
        # The card's own keys, on its picture, while it is pointed at or chosen.
        if over or chosen:
            pressed = self.view.pressed_chip
            for kind, box in self.chip_rects(option.rect).items():
                box = box.translated(0, -2 * lift)
                state = "down" if pressed == (index.row(), kind) else ("over" if self.view.hover_chip == (index.row(), kind) else "rest")
                paint_key(p, box, light, state, False, CHIP / 2)
                colour = QColor("#d6453d" if light else "#ff7b72") if kind == "delete" else QColor("#ea3d14" if light else "#ff7a52")
                centre = QPointF(box.center().x(), box.top() + (CHIP - 2) / 2 + (1 if state == "down" else 0))
                paint_symbol(p, kind, centre, colour)
        p.restore()


class TrashGrid(ProjectRows):
    """The cards. Ctrl / Shift choose several; Delete deletes the chosen for good (after asking);
    a double click brings one back."""
    restoreRequested = Signal(list)
    deleteRequested = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("trashGrid")
        self.delegate = TrashCardDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setGridSize(GRID)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hovered = None
        self.hover_chip = None
        self.pressed_chip = None
        self._lifts = {}
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.valueChanged.connect(lambda _v: self.viewport().update())
        self.itemDoubleClicked.connect(lambda item: self.restoreRequested.emit([item]))

    # ----- pointing -------------------------------------------------------------------------------------
    def hovered_index(self):
        return self._hovered

    def lift(self, index):
        """How far a card has risen (0..1): it rises a little while pointed at."""
        if self._hovered is None or index != self._hovered:
            return 0.0
        if not self.window().settings.get("animations_enabled", True) if hasattr(self.window(), "settings") else False:
            return 1.0
        return float(self._anim.currentValue() or 0.0)

    def chip_at(self, point):
        item = self.itemAt(point)
        if item is None:
            return None, None
        index = self.indexFromItem(item)
        if not (item.isSelected() or index == self._hovered):
            return item, None
        for kind, box in self.delegate.chip_rects(self.visualItemRect(item)).items():
            if box.contains(QPointF(point)):
                return item, kind
        return item, None

    def mouseMoveEvent(self, event):
        point = event.position().toPoint()
        item = self.itemAt(point)
        index = self.indexFromItem(item) if item is not None else None
        if index != self._hovered:
            self._hovered = index if item is not None else None
            self._anim.stop()
            self._anim.start()
        hit_item, kind = self.chip_at(point)
        chip = (hit_item and self.row(hit_item), kind) if kind else None
        if chip != self.hover_chip:
            self.hover_chip = chip
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if item is not None else Qt.CursorShape.ArrowCursor)
        self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hovered = None
        self.hover_chip = None
        self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        item, kind = self.chip_at(event.position().toPoint())
        if kind and event.button() == Qt.MouseButton.LeftButton:
            self.pressed_chip = (self.row(item), kind)
            self.viewport().update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.pressed_chip is not None:
            row, kind = self.pressed_chip
            self.pressed_chip = None
            item, under = self.chip_at(event.position().toPoint())
            self.viewport().update()
            if item is not None and self.row(item) == row and under == kind:
                (self.restoreRequested if kind == "restore" else self.deleteRequested).emit([item])
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.ToolTip:
            item, kind = self.chip_at(event.position().toPoint() if hasattr(event, "position") else event.pos())
            if kind:
                QToolTip.showText(event.globalPos(), str(msg("Restore project" if kind == "restore" else "Delete permanently")), self)
                return True
            QToolTip.hideText()
        return super().viewportEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.selectedItems():
            self.restoreRequested.emit(self.selectedItems())
            return
        if event.key() == Qt.Key.Key_Delete and self.selectedItems():
            if not event.isAutoRepeat():
                self.deleteRequested.emit(self.selectedItems())
            return
        super().keyPressEvent(event)


class TrashEmpty(QWidget):
    """An empty bin: a quiet drawing of one, and the one line that says so."""

    def __init__(self):
        super().__init__()
        self.title = QLabel()
        self.note = QLabel()          # kept for callers; says nothing

    def paintEvent(self, _event):
        light = _light(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        centre = QPointF(self.width() / 2, self.height() / 2 - 26)
        ring = QColor(31, 134, 194, 22) if light else QColor(92, 194, 242, 26)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ring)
        p.drawEllipse(centre, 44, 44)
        paint_symbol(p, "bin", centre, QColor("#5d6672" if light else "#aeb4be"), 2.6)
        p.setFont(_font(15, QFont.Weight.DemiBold))
        p.setPen(QColor("#2a2f36" if light else "#e3e6eb"))
        p.drawText(QRectF(0, centre.y() + 60, self.width(), 24), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                   self.title.text())
        p.end()


def build_trash_page(window):
    """The page, and the parts the window works with: (page, grid, empty, keys)."""
    from app.widgets.common import FrostedSidebar, StudioBackdrop
    from app.widgets.live_keys import fit_width, skin
    page = StudioBackdrop()
    page.setObjectName("trashPage")
    root = QVBoxLayout(page)
    root.setContentsMargins(24, 20, 24, 18)
    pane = FrostedSidebar()
    pane.plain = True
    pane.setObjectName("trashPane")
    root.addWidget(pane, 1)
    column = QVBoxLayout(pane)
    column.setContentsMargins(24, 20, 20, 18)
    column.setSpacing(16)
    head = QHBoxLayout()
    head.setSpacing(10)
    title = localized_widget(QLabel, msg("Recycle bin"))
    title.setObjectName("trashTitle")
    from app.identity import serif_heading
    serif_heading(title, 28)
    count = QLabel()
    count.setObjectName("trashCount")
    head.addWidget(title)
    head.addWidget(count, 0, Qt.AlignmentFlag.AlignVCenter)
    head.addStretch()
    chosen = QLabel()
    chosen.setObjectName("trashCount")
    head.addWidget(chosen)
    keys = {}
    for name, caption, main in (("restore", "Restore project", True), ("delete", "Delete permanently", False),
                                ("empty", "Empty recycle bin", False)):
        key = localized_widget(__import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton, msg(caption))
        key.setFixedHeight(35)
        key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if name != "restore":
            key.setProperty("danger", True)
        skin(key, main=main)
        fit_width(key, 8)
        keys[name] = key
        if name == "empty":
            head.addSpacing(6)
        head.addWidget(key)
    column.addLayout(head)
    stack = QStackedWidget()
    grid = TrashGrid()
    empty = TrashEmpty()
    set_caption(empty.title, "setText", msg("The recycle bin is empty"))
    stack.addWidget(grid)
    stack.addWidget(empty)
    column.addWidget(stack, 1)
    page.setStyleSheet("""
        QWidget#trashPage QStackedWidget, QWidget#trashPage QLabel {background:transparent;}
        QListWidget#trashGrid {background:transparent;border:0;outline:0;}
        QListWidget#trashGrid::item, QListWidget#trashGrid::item:hover, QListWidget#trashGrid::item:selected {background:transparent;border:0;}
        QListWidget#trashGrid QScrollBar:vertical {background:transparent;width:8px;margin:2px;}
        QListWidget#trashGrid QScrollBar::handle:vertical {background:rgba(128,128,140,90);border-radius:4px;min-height:30px;}
        QListWidget#trashGrid QScrollBar::add-line:vertical, QListWidget#trashGrid QScrollBar::sub-line:vertical,
        QListWidget#trashGrid QScrollBar::add-page:vertical, QListWidget#trashGrid QScrollBar::sub-page:vertical {background:transparent;height:0;}
    """)
    page.trash = dict(title=title, count=count, chosen=chosen, keys=keys, stack=stack, grid=grid, empty=empty)
    return page


def style_trash_page(page, light):
    """Words in the theme's inks (the cards and keys read the theme as they paint)."""
    parts = page.trash
    ink = "#1f2328" if light else "#eef0f3"
    muted = "#69707a" if light else "#a2a8b2"
    from app.identity import direction
    face = "font-family:Georgia,'Times New Roman',serif;font-size:28px;font-weight:400;" if direction() else "font:700 20px 'Segoe UI';"
    parts["title"].setStyleSheet(f"color:{ink};{face}background:transparent;")
    for label in (parts["count"], parts["chosen"]):
        label.setStyleSheet(f"color:{muted};font:600 13px 'Segoe UI';background:transparent;padding-top:3px;")
    page.update()
