"""The open presentations along the window's top: one pill each, in the same line as the window's own buttons.

The pills are drawn by hand. Under the mouse one swells a little like a balloon, and it wobbles back like jelly
when the mouse leaves; a press blows it up further and letting go does the same. Only the pill's shape moves:
its name is never scaled (so it stays sharp) and no neighbour is pushed. Held and carried sideways, a pill takes
another place and the others glide out of its way; carried out of the window it gets a window of its own."""
from PySide6.QtCore import QElapsedTimer, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtGui import QPainterPath
from PySide6.QtWidgets import QAbstractButton, QApplication, QTabBar, QToolButton

from app import design
from app.core import LIVE_TAB, UPDATE_TAB, msg, presentation_menu, set_caption

RIGHT = QTabBar.ButtonPosition.RightSide


class Jelly:
    """How far one pill is blown up (0 at rest, 1 under the mouse, more while pressed), on a soft spring."""
    STIFF, DAMP, FIRM = design.STIFF, design.DAMP, design.FIRM      # FIRM: while it swells, hardly any wobble

    def __init__(self):
        self.size = self.speed = 0.0
        self.goal = 0.0
        self.shift = 0.0                         # how far it still is from its place, px

    def step(self, seconds, carried):
        damp = self.FIRM if self.goal > 1 else self.DAMP
        while seconds > 0:                       # short steps: a late frame must not blow it up
            dt = min(seconds, .004)
            seconds -= dt
            self.speed += ((self.goal - self.size) * self.STIFF - self.speed * damp) * dt
            self.size += self.speed * dt
            if not carried:
                self.shift *= 1 - min(1.0, dt * 16)
        if abs(self.shift) < .3 and not carried:
            self.shift = 0.0
        if abs(self.goal - self.size) < .01 and abs(self.speed) < .2:
            self.size, self.speed = self.goal, 0.0
        return self.size != self.goal or (self.shift != 0 and not carried)

    def growth(self):
        """(sideways, up and down) in pixels at each edge. While it swings one gives what the other takes."""
        sway = max(-1.0, min(1.0, self.speed / 22))
        return (max(-3.0, min(4.6, self.size * 2.8 + sway * 2.2)),
                max(-3.0, min(4.6, self.size * 2.4 - sway * 1.8)))


class TabCloseButton(QAbstractButton):
    """A tab's cross: a round spot of its own under the mouse, and more room to hit than it shows.

    The tab bar draws it together with its pill (see `draw`): as a widget it lies over every pill, so drawn by
    itself it would show through a tab that is carried over it."""
    SIDE, SPOT = 26, 20

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("workspaceTabClose")
        self.setFixedSize(self.SIDE, self.SIDE)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)         # Ctrl+W closes from the keyboard

    def sizeHint(self):
        return QSize(self.SIDE, self.SIDE)

    def moveEvent(self, event):
        super().moveEvent(event)
        self.parentWidget().seat(self)              # Qt lays it out by the style; its place is in the pill

    def enterEvent(self, event):
        super().enterEvent(event)
        self.parentWidget().hover(self)

    def paintEvent(self, _event):
        pass                                        # the bar behind it has just drawn it

    def draw(self, p, c, ink, quiet=False):
        over, down = self.underMouse() and self.parentWidget().under is self, self.isDown()
        if quiet and (over or down):
            # Shine Up's tabs: a faint square spot, the cross stays in ink.
            spot = QColor(ink)
            spot.setAlphaF(.16 if down else .10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(spot)
            p.drawRoundedRect(QRectF(c.x() - 9, c.y() - 9, 18, 18), 3, 3)
        elif over or down:
            r = self.SPOT / 2 - (1 if down else 0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#c42b3c" if down else "#e0394b"))
            p.drawEllipse(c, r, r)
            ink = QColor("#ffffff")
        p.setPen(QPen(ink, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        r = 3.5
        p.drawLine(c - QPointF(r, r), c + QPointF(r, r))
        p.drawLine(c + QPointF(r, -r), c + QPointF(-r, r))


FRIEND, FRIEND_LIT = QColor("#0f8f7e"), QColor("#4fc7b5")      # a presentation edited with a friend


def tinted(ground):
    return design.shade(QColor(ground), FRIEND, .2)


class WorkspaceTabBar(QTabBar):
    HEIGHT, PILL, INSET = 38, 28, 5              # the line, a pill, the room at each of its ends
    NARROW, WIDE, PAD = 108, 220, 14
    LINE, FOOT = 2, 8                            # the line round the open tab, and how far its foot curves out
    SURE = 8                                     # how far past a neighbour's middle the two change places
    detachRequested = Signal(int)
    newRequested = Signal()
    renameRequested = Signal(int)
    countChanged = Signal()
    textChanged = Signal(int)                    # a tab's name was changed

    def setTabText(self, index, text):
        super().setTabText(index, text)
        self.textChanged.emit(index)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.shared = {}                         # presentations edited with a friend: {key: the friend is here}
        self.jellies = {}                        # by close button: that stays with its tab wherever it goes
        self.under = self.held = None            # the tab under the mouse, and the pressed one
        self.carried = False
        self.top = None                          # the one last held: over the others until it lies in its place
        self.setMouseTracking(True)
        self.clock = QElapsedTimer()
        self.ticker = QTimer(self, interval=15, timerType=Qt.TimerType.PreciseTimer)
        self.ticker.timeout.connect(self.tick)
        from app.identity import masthead
        self.flat = masthead()                   # Shine Up's tabs: flat, in the title row, a new-tab key after them
        self.plus = None
        if self.flat:
            self.plus = QToolButton(self)
            self.plus.setObjectName("workspaceNewTab")
            self.plus.setCursor(Qt.CursorShape.PointingHandCursor)
            self.plus.setFixedSize(28, 28)
            self.plus.setAutoRaise(True)
            set_caption(self.plus, "setToolTip", msg("New presentation"))
            set_caption(self.plus, "setAccessibleName", msg("New presentation"))
            self.plus.clicked.connect(self.newRequested.emit)
            self.plus.paintEvent = self.paint_plus

    def paint_plus(self, _event):
        trial = self.trial()
        p = QPainter(self.plus)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = QColor(trial["ink"]) if trial else QColor("#888888")
        if self.plus.underMouse() or self.plus.isDown():
            spot = QColor(ink)
            spot.setAlphaF(.14 if self.plus.isDown() else .08)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(spot)
            p.drawRoundedRect(QRectF(self.plus.rect()).adjusted(2, 2, -2, -2), 3, 3)
        p.setPen(QPen(ink, 1.5))
        m = QRectF(self.plus.rect()).center()
        p.drawLine(m - QPointF(6, 0), m + QPointF(6, 0))
        p.drawLine(m - QPointF(0, 6), m + QPointF(0, 6))
        p.end()

    def shared_changed(self):
        """A tab became shared, or no longer is: its colour, its symbol and the room for it."""
        self.setIconSize(self.iconSize())        # measures the tabs again
        self.updateGeometry()
        self.place_plus()
        self.update()

    def trial(self):
        from app.identity import look
        return look(bool(getattr(self.window(), "_theme_is_light", False)))

    def place_plus(self):
        if self.plus is None:
            return
        last = self.tabRect(self.count() - 1) if self.count() else self.rect()
        x = min(last.right() + 6, self.width() - self.plus.width() - 2)
        self.plus.move(round(x), round((self.height() - self.plus.height()) / 2 + 2))
        self.plus.raise_()

    # ----- the tabs ------------------------------------------------------------------------------
    def addTab(self, title):
        index = super().addTab(title)
        if index:
            button = TabCloseButton(self)
            set_caption(button, "setAccessibleName", msg("Close tab"))
            set_caption(button, "setToolTip", msg("Close tab"))
            self.jellies[button] = Jelly()
            self.setTabButton(index, RIGHT, button)
            button.show()

            def close():
                current = self.index_of(button)
                if current > 0:
                    self.tabCloseRequested.emit(current)
            button.clicked.connect(close)
        return index

    def tabInserted(self, index):
        super().tabInserted(index)
        self.countChanged.emit()

    def tabRemoved(self, index):
        super().tabRemoved(index)
        alive = {self.tabButton(i, RIGHT) for i in range(self.count())}
        self.jellies = {button: jelly for button, jelly in self.jellies.items() if button in alive}
        self.under = self.under if self.under in alive else None
        self.held = self.held if self.held in alive else None
        self.top = self.top if self.top in alive else None
        self.countChanged.emit()
        QTimer.singleShot(0, self.look)

    def index_of(self, button):
        return next((i for i in range(1, self.count()) if self.tabButton(i, RIGHT) is button), -1)

    def words(self, index, strong=True):
        return QFontMetricsF(design.face(design.SMALL, strong)).horizontalAdvance(self.tabText(index))

    def tabSizeHint(self, index):
        if index == 0:
            return QSize(46 + self.FOOT if self.flat else 66, self.HEIGHT)
        # Measured in the fuller weight, so nothing moves when it becomes the open one. Many tabs share the
        # line evenly before it starts to scroll.
        wish = self.INSET * 2 + self.PAD + round(self.words(index)) + 4 + TabCloseButton.SIDE + 2 + (30 if self.flat else 0) \
            + (22 if self.tabData(index) in self.shared else 0)
        share = (self.width() - (86 + self.FOOT if self.flat else 0)) // max(1, self.count() - 1)
        return QSize(max(self.NARROW, min(self.WIDE, wish, max(share, self.NARROW))), self.HEIGHT)

    def minimumTabSizeHint(self, index):
        return self.tabSizeHint(index)

    # ----- where a pill lies ---------------------------------------------------------------------
    def pill(self, index):
        box = QRectF(self.tabRect(index))
        jelly = self.jellies.get(self.tabButton(index, RIGHT))
        if jelly:
            box.translate(jelly.shift, 0)
        return QRectF(box.x() + self.INSET, (self.height() - self.PILL) / 2, box.width() - self.INSET * 2, self.PILL)

    def above(self):
        """The pill lying over the others now, by its close button, or None."""
        jelly = self.jellies.get(self.top)
        return self.top if jelly and (self.top is self.held or jelly.shift) else None

    def tab_under(self, at):
        """The tab seen at this point: the carried one before whatever it covers."""
        top = self.above()
        index = self.index_of(top) if top else -1
        return index if index > 0 and self.pill(index).contains(QPointF(at)) else self.tabAt(at)

    def seat(self, button):
        index = self.index_of(button)
        if index > 0:
            box = self.pill(index)
            spot = QPoint(round(box.right()) - TabCloseButton.SIDE - 1, round(box.center().y() - TabCloseButton.SIDE / 2))
            if button.pos() != spot:
                button.move(spot)

    def seat_all(self):
        top = self.above()
        cover = self.pill(self.index_of(top)).adjusted(-5, -5, 5, 5) if top else QRectF()
        for button in self.jellies:
            self.seat(button)
            # A cross under the carried tab can be neither pressed nor lit.
            hidden = button is not top and cover.intersects(QRectF(button.geometry()))
            if hidden != button.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents):
                button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, hidden)
        self.update()

    def tabLayoutChange(self):
        super().tabLayoutChange()
        if hasattr(self, "jellies"):
            self.seat_all()
            self.place_plus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.seat_all()
        self.place_plus()

    # ----- the balloon ---------------------------------------------------------------------------
    def lively(self):
        settings = getattr(self.window(), "settings", None)
        return bool(settings.get("animations_enabled", True)) if isinstance(settings, dict) else True

    def settle(self):
        """Each pill's goal from what the mouse does now, and the spring that takes it there."""
        lively = self.lively()
        for button, jelly in self.jellies.items():
            jelly.goal = 0.0 if not lively or self.flat else 1.7 if button is self.held else 1.0 if button is self.under else 0.0
            if not lively:
                jelly.size = jelly.speed = 0.0
                if button is not self.held:
                    jelly.shift = 0.0
        if lively and not self.ticker.isActive():
            self.clock.start()
            self.ticker.start()
        self.seat_all()

    def tick(self):
        seconds = min(.05, self.clock.restart() / 1000)
        moving = [jelly.step(seconds, self.carried and button is self.held) for button, jelly in self.jellies.items()]
        self.seat_all()
        if not any(moving):
            self.ticker.stop()

    def hover(self, button):
        if button is not self.under:
            self.under = button
            self.settle()

    def look(self):
        """After a tab went: the mouse may lie on another one without having moved."""
        at = self.mapFromGlobal(QCursor.pos())
        index = self.tab_under(at) if self.underMouse() and self.rect().contains(at) else -1
        self.hover(self.tabButton(index, RIGHT) if index > 0 else None)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.hover(None)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.under = self.held = None
        self.carried = False
        self.ticker.stop()
        for jelly in self.jellies.values():
            jelly.size = jelly.speed = jelly.goal = jelly.shift = 0.0

    # ----- pressing and carrying -----------------------------------------------------------------
    def mousePressEvent(self, event):
        index = self.tab_under(event.position().toPoint())
        if index > 0 and event.button() == Qt.MouseButton.MiddleButton:
            self.tabCloseRequested.emit(index)          # as in a browser
            return
        if index > 0 and event.button() == Qt.MouseButton.LeftButton:
            self.held, self.carried = self.tabButton(index, RIGHT), False
            self.top = self.under = self.held
            self.grip = event.position().x()
            self.grip_offset = self.grip - self.tabRect(index).x()
            self.settle()
        super().mousePressEvent(event)
        # Opening the page may have moved the line along to show this tab.
        index = self.index_of(self.held) if self.held else -1
        if index > 0:
            self.grip_offset = max(0, min(self.grip_offset, self.tabRect(index).width()))

    def mouseMoveEvent(self, event):
        if self.held is None:
            super().mouseMoveEvent(event)
            index = self.tab_under(event.position().toPoint())
            self.hover(self.tabButton(index, RIGHT) if index > 0 else None)
            return
        if not event.buttons() & Qt.MouseButton.LeftButton:
            self.let_go()
            return
        x = event.position().x()
        if not self.carried and abs(x - self.grip) < QApplication.startDragDistance():
            return
        self.carried = True
        self.carry(x - self.grip_offset)

    def carry(self, x):
        """The held tab's left edge is at `x`; past the middle of a neighbour the two change places."""
        button = self.held
        index = self.index_of(button)
        if index < 1:
            return
        wide = self.tabRect(index).width()
        x = max(self.tabRect(1).x(), min(x, self.tabRect(self.count() - 1).right() + 1 - wide))
        while True:
            # A little past the middle, not right at it: there an unsteady hand would swap them to and fro.
            index = self.index_of(button)
            if index > 1 and x < self.tabRect(index - 1).center().x() - self.SURE:
                other = index - 1
            elif index < self.count() - 1 and x + wide > self.tabRect(index + 1).center().x() + self.SURE:
                other = index + 1
            else:
                break
            neighbour = self.tabButton(other, RIGHT)
            before = self.tabRect(other).x()
            self.moveTab(index, other)
            if self.lively() and neighbour in self.jellies:
                self.jellies[neighbour].shift += before - self.tabRect(index).x()
        self.jellies[button].shift = x - self.tabRect(self.index_of(button)).x()
        self.settle()

    def let_go(self):
        self.held, self.carried = None, False
        self.settle()

    def finger_cancel(self):
        if self.held is not None:
            self.let_go()

    def mouseReleaseEvent(self, event):
        held, at = self.held, event.position().toPoint()
        super().mouseReleaseEvent(event)
        if held is None or event.button() != Qt.MouseButton.LeftButton:
            return
        outside = not self.rect().adjusted(-20, -20, 20, 20).contains(at)
        index = self.tab_under(at) if self.rect().contains(at) else -1
        self.under = self.tabButton(index, RIGHT) if index > 0 else None
        self.let_go()
        index = self.index_of(held)
        if outside and index > 0:
            self.detachRequested.emit(index)

    def mouseDoubleClickEvent(self, event):
        index = self.tab_under(event.position().toPoint())
        if index > 0 and event.button() == Qt.MouseButton.LeftButton:
            self.renameRequested.emit(index)
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        index = self.tabAt(event.pos())
        if index > 0:
            menu = presentation_menu(self)
            rename = menu.addAction(str(msg("Rename")))
            rename.setEnabled(self.tabData(index) not in (LIVE_TAB, UPDATE_TAB))
            action = menu.addAction(str(msg("Move to new window")))
            action.setEnabled(self.tabData(index) != UPDATE_TAB)
            chosen = menu.exec(event.globalPos())
            if chosen is action:
                self.detachRequested.emit(index)
            elif chosen is rename:
                self.renameRequested.emit(index)
            menu.deleteLater()

    # ----- drawing -------------------------------------------------------------------------------
    def paintEvent(self, _event):
        from app.widgets.bar_colour import bar_colours
        c, bar = design.tokens(self), bar_colours(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        trial = self.trial() if self.flat else None
        if trial:
            self.paint_flat(p, trial)
            p.end()
            return
        # The one that rises lies over its neighbours, the carried one over all.
        order = [i for i in range(1, self.count()) if self.isTabVisible(i)]
        top = self.above()
        order.sort(key=lambda i: (self.tabButton(i, RIGHT) is top, self.tabButton(i, RIGHT) is self.under))
        for index in order:
            button = self.tabButton(index, RIGHT)
            jelly, pill = self.jellies.get(button), self.pill(index)
            if pill.right() < -8 or pill.left() > self.width() + 8:
                continue
            wider, taller = jelly.growth() if jelly else (0, 0)
            shape = pill.adjusted(-wider, -taller, wider, taller)
            open_, over = index == self.currentIndex(), button in (self.under, self.held)
            if open_:
                # The open one wears the colour of the bar below.
                fill = QLinearGradient(shape.topLeft(), shape.bottomLeft())
                fill.setColorAt(0, QColor(bar["tab"][0]))
                fill.setColorAt(1, QColor(bar["tab"][1]))
                ink = QColor(bar["ink"])
            else:
                fill = QColor(c["field" if over else "panel"])
                ink = QColor(c["ink" if over else "muted"])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(shape, shape.height() / 2, shape.height() / 2)
            if open_ and self.hasFocus():
                p.setPen(QPen(ink, 1.4))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(shape.adjusted(2, 2, -2, -2), shape.height() / 2 - 2, shape.height() / 2 - 2)
            font = design.face(design.SMALL, open_)
            room = pill.adjusted(self.PAD, 0, -TabCloseButton.SIDE - 4, 0)
            p.setFont(font)
            p.setPen(ink)
            p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       QFontMetricsF(font).elidedText(self.tabText(index), Qt.TextElideMode.ElideRight, room.width() + 1))
            if button is not None:
                button.draw(p, QPointF(pill.right() - 1 - TabCloseButton.SIDE / 2, pill.center().y()), ink)
        p.end()

    @staticmethod
    def paint_people(p, middle, here, light, muted):
        """Two people: in the friend's colour once they are here, quiet while waiting for them."""
        from app.widgets.menu_symbols import draw_symbol
        colour = (FRIEND if light else FRIEND_LIT) if here else muted
        p.save()
        p.translate(middle - QPointF(8, 8.5))
        p.scale(16 / 24, 16 / 24)
        p.setPen(QPen(colour, 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        draw_symbol(p, "people", colour)
        p.restore()

    def flat_shape(self, box, r=8.0, closed=True):
        """A tab of the title row: rounded at its top, and curving out into the row at its foot, so the open
        one and the masthead under it are one surface. Not `closed`: only the line round it, open at its foot."""
        left, right, top, foot = box.left(), box.right(), box.top(), box.bottom()
        path = QPainterPath(QPointF(left - r, foot))
        path.arcTo(QRectF(left - 2 * r, foot - 2 * r, 2 * r, 2 * r), 270, 90)
        path.lineTo(left, top + r)
        path.arcTo(QRectF(left, top, 2 * r, 2 * r), 180, -90)
        path.lineTo(right - r, top)
        path.arcTo(QRectF(right - 2 * r, top, 2 * r, 2 * r), 90, -90)
        path.lineTo(right, foot - r)
        path.arcTo(QRectF(right, foot - 2 * r, 2 * r, 2 * r), 180, 90)
        if closed:
            path.closeSubpath()
        return path

    def paint_flat(self, p, trial):
        """Shine Up's tabs, as a browser's: the open one is the masthead's own surface rising into the row,
        with a thin line of the one colour round it; the others lie flat on the row, parted by short
        rules that step aside next to the open one and the one under the pointer."""
        from app.identity import text_font
        from app.widgets.rail_icons import paint_symbol
        sheet, ink, muted, rule = (QColor(trial[k]) for k in ("sheet", "ink", "muted", "rule"))
        accent = QColor(trial["accent"])
        hover_fill = QColor(ink)
        hover_fill.setAlphaF(.05)
        strip = QColor(trial["strip"])
        ratio = self.devicePixelRatioF() or 1.0
        hair = max(1, round(ratio)) / ratio
        visible = [i for i in range(self.count()) if self.isTabVisible(i)]
        current = self.currentIndex()
        boxes = {}
        for index in visible:
            rect = QRectF(self.tabRect(index))
            jelly = self.jellies.get(self.tabButton(index, RIGHT))
            if jelly:
                rect.translate(jelly.shift, 0)
            room = self.FOOT if index == 0 else 0            # home stands at the row's end: its foot needs its own
            boxes[index] = QRectF(rect.left() + 1 + room, 6, rect.width() - 2 - room, self.height() - 6)
        under = self.index_of(self.under) if self.under else -1
        # The rules between neighbours, first, under everything.
        for a, b in zip(visible, visible[1:]):
            if {a, b} & {current, under}:
                continue
            x = round((boxes[a].right() + boxes[b].left()) / 2 * ratio) / ratio
            p.fillRect(QRectF(x, 14, hair, self.height() - 22), rule)
        order = sorted(visible, key=lambda i: (i == current, self.tabButton(i, RIGHT) is self.above()))
        for index in order:
            box = boxes[index]
            if box.right() < -8 or box.left() > self.width() + 8:
                continue
            button = self.tabButton(index, RIGHT)
            together = self.shared.get(self.tabData(index))      # None: not shared, True: the friend is here
            open_, over = index == current, (index == under or (index == 0 and self.underMouse()
                                                               and box.contains(QPointF(self.mapFromGlobal(QCursor.pos())))))
            if open_:
                shape = self.flat_shape(box)
                p.setPen(Qt.PenStyle.NoPen)
                p.fillPath(shape, tinted(sheet) if together else sheet)
                # One line all the way round, down both sides and out along the curves at its foot.
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(accent if together is None else FRIEND, self.LINE, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                half = self.LINE / 2
                p.drawPath(self.flat_shape(box.adjusted(half, half, -half, -half), closed=False))
            elif over or together:
                shade = QPainterPath()
                shade.addRoundedRect(box.adjusted(2, 3, -2, -4), 6, 6)
                if together:
                    p.fillPath(shade, tinted(strip))
                if over:
                    p.fillPath(shade, hover_fill)
            fill = sheet if open_ else strip
            if together:
                fill = tinted(fill)
            if index == 0:
                paint_symbol(p, "home", box.center().x() - 9, box.center().y() - 9, trial["light"], size=18,
                             mono=(ink if open_ else muted).name())
                continue
            # A small sheet for the presentation, then its name, fading out where it is cut.
            glyph = QRectF(box.left() + 12, box.center().y() - 5, 14, 10)
            p.setPen(QPen(FRIEND if together is not None else accent if open_ else muted, 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(glyph, 1.5, 1.5)
            font = text_font(13, QFont.Weight.DemiBold if open_ else QFont.Weight.Normal)
            show_close = open_ or over
            room = QRectF(glyph.right() + 8, box.top(), box.right() - glyph.right() - 8 - (TabCloseButton.SIDE + 4)
                          - (0 if together is None else 22), box.height())
            if together is not None:
                self.paint_people(p, QPointF(box.right() - 4 - TabCloseButton.SIDE - 10, box.center().y()),
                                  together, trial["light"], muted)
            p.setFont(font)
            p.setPen(ink if open_ or over else muted)
            p.save()
            p.setClipRect(room)
            p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.tabText(index))
            p.restore()
            if QFontMetricsF(font).horizontalAdvance(self.tabText(index)) > room.width():
                under_colour = fill
                fade = QLinearGradient(room.right() - 22, 0, room.right(), 0)
                gone = QColor(under_colour)
                gone.setAlpha(0)
                fade.setColorAt(0, gone)
                fade.setColorAt(1, under_colour)
                p.fillRect(QRectF(room.right() - 22, box.top() + 2, 22, box.height() - 4), fade)
            if button is not None:
                button.setVisible(show_close)
                if show_close:
                    button.draw(p, QPointF(box.right() - 4 - TabCloseButton.SIDE / 2, box.center().y()), ink, quiet=True)
