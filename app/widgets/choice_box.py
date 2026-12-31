"""The app's one drop-down list and its number boxes: a filled field with no frame.

A list opens on a card of the same grey with a mark beside what is chosen; a number stands between − and +.
They paint themselves in the "Atölye" greys (app/design.py), so a style sheet only settles their height."""
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QDoubleSpinBox, QListView, QSpinBox, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem)

from app.design import CORNER, MEDIUM, SCROLL, SMALL, face, tokens

HEIGHT, ROW = 32, 34                             # a field, a line of an open list
SHADE, INSET = 12, 4                             # room for the list's shadow, and between its edge and the lines
SIGN = 28                                        # the width of − and of + that takes a press
FIRST, NEXT = 380, 65                            # ms: a held sign waits, then goes on


def colours(widget):
    """The greys of the window it is in; a window that does not know its theme has its parent's."""
    window = widget.window()
    while window is not None:
        if hasattr(window, "_theme_is_light"):
            return tokens(window)
        parent = window.parentWidget()
        window = parent.window() if parent is not None else None
    return tokens(widget)


def faint(c):
    return "#a9aeb5" if c["light"] else "#62676f"


def stroke(p, colour, points, width=1.5):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(path)


def field(p, box, fill, ring=None):
    """The field itself; `ring` goes all the way round it while the keys are here."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(QRectF(box), CORNER, CORNER)
    if ring:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(ring), 1))
        p.drawRoundedRect(QRectF(box).adjusted(.5, .5, -.5, -.5), CORNER, CORNER)


class ChoiceRow(QStyledItemDelegate):
    """A line of an open list."""
    LEFT, RIGHT = 32, 14                         # the mark stands in the left one

    def __init__(self, box):
        super().__init__(box)
        self.box = box

    def tail(self, index):
        """Quiet words at the line's end."""
        return ""

    def tail_font(self, index):
        return face(SMALL)

    def wide(self, index):
        words = QFontMetricsF(face(SMALL, True)).horizontalAdvance(str(index.data() or ""))
        end = self.tail(index)
        icon = self.box.iconSize().width() + 10 if index.data(Qt.ItemDataRole.DecorationRole) is not None else 0
        return round(self.LEFT + icon + words + self.RIGHT + (QFontMetricsF(self.tail_font(index)).horizontalAdvance(end) + 18 if end else 0))

    def sizeHint(self, _option, index):
        icon = self.box.iconSize().height() + 10 if index.data(Qt.ItemDataRole.DecorationRole) is not None else 0
        return QSize(0, max(ROW, icon))          # as wide as the list is

    def paint(self, p, option, index):
        c = colours(self.box)
        on = bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        chosen = index.row() == self.box.currentIndex()
        box = QRectF(option.rect)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if on and option.state & QStyle.StateFlag.State_Selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["field_over"]))
            p.drawRoundedRect(box, CORNER, CORNER)
        if chosen:
            x, y = box.x() + 16, box.center().y()
            stroke(p, c["mark"], ((x - 4.5, y), (x - 1.5, y + 3), (x + 4.5, y - 3.5)), 1.8)
        words = box.adjusted(self.LEFT, 0, -self.RIGHT, 0)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon is not None:
            size = self.box.iconSize()
            icon.paint(p, QRect(round(words.x()), round(box.center().y() - size.height() / 2), size.width(), size.height()))
            words.setLeft(words.left() + size.width() + 10)
        end = self.tail(index)
        if end:
            font = self.tail_font(index)
            p.setFont(font)
            p.setPen(QColor(c["muted"]))
            p.drawText(words, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, end)
            words.setRight(words.right() - QFontMetricsF(font).horizontalAdvance(end) - 12)
        font = face(SMALL, chosen)
        p.setFont(font)
        p.setPen(QColor(c["ink"] if on else faint(c)))
        p.drawText(words, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetricsF(font).elidedText(str(index.data() or ""), Qt.TextElideMode.ElideRight, words.width()))
        p.restore()


class ChoiceBox(QComboBox):
    """The drop-down list."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setStyleSheet("QComboBox {combobox-popup:0;}")      # a list with a scroll bar, no arrows over its first and last line
        view = QListView(self)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        view.setStyleSheet("QListView {background:transparent;border:0;outline:0;padding:0;margin:0;}" + SCROLL)
        self.setView(view)
        view.setItemDelegate(ChoiceRow(self))
        self.card = None                         # the window the open list lies in
        self.by_keys = False

    # ----- the field ---------------------------------------------------------------------------------
    def sizeHint(self):
        strong = QFontMetricsF(face(SMALL, True))
        icon = self.iconSize().width() + 8 if self.count() and not self.itemIcon(0).isNull() else 0
        if self.sizeAdjustPolicy() == QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon:
            words = strong.horizontalAdvance("n") * max(4, self.minimumContentsLength())
        else:
            words = max((strong.horizontalAdvance(self.itemText(n)) for n in range(self.count())), default=60)
        return QSize(round(words) + icon + 44, HEIGHT)

    def minimumSizeHint(self):
        return QSize(min(96, self.sizeHint().width()), HEIGHT)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
            self.by_keys = event.reason() not in (Qt.FocusReason.MouseFocusReason, Qt.FocusReason.OtherFocusReason)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()

    def paintEvent(self, _event):
        c, p, on = colours(self), QPainter(self), self.isEnabled()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shown = self.card is not None and self.card.isVisible()
        field(p, self.rect(), c["field_over"] if on and (self.underMouse() or shown) else c["field"],
              c["accent"] if self.hasFocus() and self.by_keys else None)
        words = QRectF(self.rect()).adjusted(12, 0, -30, 0)
        icon = self.itemIcon(self.currentIndex())
        if not icon.isNull():
            size = self.iconSize()
            icon.paint(p, QRect(round(words.x()), round(words.center().y() - size.height() / 2), size.width(), size.height()))
            words.setLeft(words.left() + size.width() + 8)
        font = face(SMALL, True)
        p.setFont(font)
        p.setPen(QColor(c["ink"] if on else faint(c)))
        text = self.currentText() or (self.placeholderText() if self.currentIndex() < 0 else "")
        p.drawText(words, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, words.width()))
        x, y = self.width() - 16, self.height() / 2
        stroke(p, c["ink"] if on else faint(c), ((x - 3.5, y - 1.75), (x, y + 1.75), (x + 3.5, y - 1.75)))
        p.end()

    # ----- the open list -----------------------------------------------------------------------------
    def dress(self):
        """The window Qt keeps the list in: our own card, its shadow in the room left round it."""
        card = self.card = self.view().parentWidget()
        card.setWindowFlags(card.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        card.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        card.setStyleSheet("background:transparent;border:0;")
        edge = SHADE + INSET
        card.layout().setContentsMargins(edge, edge, edge, edge)
        card.installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self.card:
            if event.type() == QEvent.Type.Paint:
                self.paint_card()
                return True
            if event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
                self.update()
            elif event.type() == QEvent.Type.MouseButtonPress and not self.surface().contains(event.position()):
                self.hidePopup()                 # in the shadow: beside the list
                return True
        return super().eventFilter(watched, event)

    def surface(self):
        return QRectF(self.card.rect()).adjusted(SHADE, SHADE, -SHADE, -SHADE)

    def paint_card(self):
        c, p, box = colours(self), QPainter(self.card), self.surface()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for step in range(SHADE - 4, 0, -1):
            p.setBrush(QColor(0, 0, 0, 5 if c["light"] else 13))
            p.drawRoundedRect(box.adjusted(-step, 3 - step, step, 3 + step), CORNER + step, CORNER + step)
        field(p, box, c["field"])
        p.end()

    def list_size(self):
        """How wide and high the open list's lines are, and whether they need a scroll bar."""
        view, model = self.view(), self.model()
        option, rows, wide = QStyleOptionViewItem(), [], 0
        for n in range(self.count()):
            index = model.index(n, self.modelColumn(), self.rootModelIndex())
            delegate = view.itemDelegate()
            rows.append(delegate.sizeHint(option, index).height())
            wide = max(wide, delegate.wide(index))
        shown = rows[:self.maxVisibleItems()]
        return wide, sum(shown), len(rows) > len(shown)

    def showPopup(self):
        if not self.count():
            return
        if self.card is None:
            self.dress()
        view, card = self.view(), self.card
        wide, high, long = self.list_size()
        frame = 2 * (SHADE + INSET)
        room = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        wide = min(max(wide + (12 if long else 0), self.width() - 2 * INSET), 460, room.width() - frame)
        top, foot = self.mapToGlobal(QPoint(0, 0)), self.mapToGlobal(QPoint(0, self.height()))
        below, above = room.bottom() - foot.y() - 2 * INSET - 8, top.y() - room.top() - 2 * INSET - 8
        up = high > below and above > below
        high = min(high, max(ROW, above if up else below))
        # Its right edge under the field's when it is wider than the field: the panels stand on the window's right.
        left = top.x() - SHADE
        if wide + 2 * INSET > self.width():
            window = self.window()
            if left + wide + frame > window.mapToGlobal(QPoint(window.width(), 0)).x():
                left = top.x() + self.width() + SHADE - wide - frame
        left = max(room.left() - SHADE, min(left, room.right() + 1 + SHADE - wide - frame))
        y = top.y() - 4 - high - frame + SHADE if up else foot.y() + 4 - SHADE
        card.setMinimumSize(0, 0)
        view.setMinimumSize(0, 0)
        index = self.model().index(self.currentIndex(), self.modelColumn(), self.rootModelIndex())
        view.selectionModel().setCurrentIndex(index, view.selectionModel().SelectionFlag.ClearAndSelect)
        card.setGeometry(left, y, wide + frame, high + frame)
        card.show()
        card.setGeometry(left, y, wide + frame, high + frame)     # Qt measures it anew as it shows it
        view.setFocus(Qt.FocusReason.PopupFocusReason)
        view.scrollTo(index, QListView.ScrollHint.EnsureVisible)
        self.update()


class _Number:
    """What the two number boxes share: − on the left, + on the right, the number between them."""

    def set_up(self):
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setMouseTracking(True)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lineEdit().installEventFilter(self)
        self.over = self.held = 0                # -1 over or on −, 1 over or on +
        self.ink = None
        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self.go_on)
        self.dress()

    def dress(self):
        """The number's own colours, again when the theme changes; and its place between the signs."""
        c = colours(self)
        ink = (c["ink"], faint(c), c["accent"])
        if ink != self.ink:
            self.ink = ink
            # Qt asks the box, not the line inside it, how that line looks.
            self.setStyleSheet(
                f"QAbstractSpinBox {{border:0;padding:0;background:transparent;color:{ink[0]};font-family:{MEDIUM};"
                f"font-size:{SMALL}px;font-weight:600;selection-background-color:{ink[2]};selection-color:#ffffff;}}"
                f"QAbstractSpinBox:disabled {{color:{ink[1]};}}")
        place = QRect(SIGN, 1, max(0, self.width() - 2 * SIGN), max(0, self.height() - 2))
        if self.lineEdit().geometry() != place:
            self.lineEdit().setGeometry(place)

    def event(self, event):
        done = super().event(event)
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.StyleChange, QEvent.Type.PaletteChange,
                            QEvent.Type.FontChange, QEvent.Type.ParentChange, QEvent.Type.Polish, QEvent.Type.LayoutRequest) \
                and hasattr(self, "ticker"):
            self.dress()
        return done

    def eventFilter(self, watched, event):
        if watched is self.lineEdit() and event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self.update()
        return super().eventFilter(watched, event)

    def sizeHint(self):
        measure = QFontMetricsF(face(SMALL, True))
        words = [self.prefix() + self.textFromValue(value) + self.suffix() for value in (self.minimum(), self.maximum())]
        wide = max(measure.horizontalAdvance(one) for one in (*words, self.specialValueText()))
        return QSize(round(wide) + 2 * SIGN + 10, HEIGHT)

    def minimumSizeHint(self):
        return self.sizeHint()

    def way(self, x):
        return -1 if x < SIGN else 1 if x >= self.width() - SIGN else 0

    def can(self, way):
        return self.isEnabled() and not self.isReadOnly() and bool(
            self.stepEnabled() & (QAbstractSpinBox.StepEnabledFlag.StepUpEnabled if way > 0
                                  else QAbstractSpinBox.StepEnabledFlag.StepDownEnabled))

    def paintEvent(self, _event):
        c, p = colours(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        typing = self.hasFocus() or self.lineEdit().hasFocus()
        field(p, self.rect(), c["field"])
        for way, x in ((-1, 0), (1, self.width() - SIGN)):
            can = self.can(way)
            if can and way in (self.over, self.held):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(c["field_over"]))
                p.drawRoundedRect(QRectF(x, 0, SIGN, self.height()), CORNER, CORNER)
            ink, mid, y = c["ink"] if can else faint(c), x + SIGN / 2, self.height() / 2
            stroke(p, ink, ((mid - 4, y), (mid + 4, y)))
            if way > 0:
                stroke(p, ink, ((mid, y - 4), (mid, y + 4)))
        if typing:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(c["accent"]), 1))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), CORNER, CORNER)
        p.end()

    def look_at(self, way):
        if way != self.over:
            self.over = way
            self.setCursor(Qt.CursorShape.PointingHandCursor if way else Qt.CursorShape.IBeamCursor)
            self.update()

    def mouseMoveEvent(self, event):
        self.look_at(self.way(event.position().x()))

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.look_at(0)

    def mousePressEvent(self, event):
        way = self.way(event.position().x())
        if event.button() != Qt.MouseButton.LeftButton or not way:
            return super().mousePressEvent(event)
        event.accept()
        self.held, self.turns = way, 0
        self.update()
        self.step()
        self.ticker.start(FIRST)

    def mouseDoubleClickEvent(self, event):
        self.mousePressEvent(event)              # two quick presses are two steps

    def mouseReleaseEvent(self, event):
        if not self.held:
            return super().mouseReleaseEvent(event)
        event.accept()
        self.let_go()

    def hideEvent(self, event):
        self.let_go()
        super().hideEvent(event)

    def let_go(self):
        self.held = 0
        self.ticker.stop()
        self.update()

    def go_on(self):
        self.ticker.setInterval(NEXT)
        self.turns += 1
        self.step(10 if self.isAccelerated() and self.turns > 30 else 1)

    def step(self, times=1):
        if not self.held or not self.can(self.held):
            return self.let_go()
        self.stepBy(self.held * times)
        self.lineEdit().deselect()


class NumberBox(_Number, QSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_up()


class DecimalBox(_Number, QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_up()
