"""The bar along the window's foot: a rounded, softly blue shape that swells in the middle round the logo.

The places you work in stand on both sides of the logo and can be put in another order: hold one and it rises
towards you, carry it sideways and the others make room, let go and it settles. The logo itself never moves.
The bell, your picture and the help stand at the left end, the presentation's own menu, the recycle bin and the
settings at the right one. In a narrow window the names leave first; in a very narrow one the two ends fold
into one "more" button."""
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from app import design
from app.core import menu_caption, msg, presentation_menu, set_caption
from app.widgets.bar_colour import bar_colours, chosen, contrast
from app.widgets.rail_icons import paint_symbol


def popup_above(button, menu):
    """A menu that grows upwards from a button of the bar."""
    menu.aboutToShow.emit()         # it takes the theme's style here, which its size depends on
    size = menu.sizeHint()
    spot = button.mapToGlobal(QPoint((button.width() - size.width()) // 2, -size.height() - 8))
    if getattr(button.parentWidget(), "top", False):
        spot = button.mapToGlobal(QPoint((button.width() - size.width()) // 2, button.height() + 4))     # the masthead
    area = button.screen().availableGeometry()
    spot.setX(max(area.left() + 4, min(spot.x(), area.right() - size.width() - 4)))
    menu.popup(spot)


def label_font():
    """The names in the bar: the variable face a step heavier than the text, opened a hair."""
    font = design.face(design.TEXT, True)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, .15)
    return font


class NavButton(QAbstractButton):
    HEIGHT, SYMBOL, PAD, BETWEEN = 40, 26, 11, 9
    HOLD_MS, RISE = 260, .14         # how long until a held button rises, and by how much it grows

    def __init__(self, label, symbol, parent, movable=False):
        super().__init__(parent)
        self.label, self.symbol, self.named, self.active, self.movable = label, symbol, True, False, movable
        self.menu = None
        self.note = ""                      # a small word after the name in the masthead: "Coming soon"
        self.noted = True                   # there is room for it
        self.lift = 0.0                     # 0 lying in the bar, 1 risen
        self.slot = QRectF()                # where it lies, or is carried to
        self.grip = None                    # the press that may become a drag
        self.carried = False
        set_caption(self, "setText", msg(label))
        set_caption(self, "setAccessibleName", msg(label))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.hold = QTimer(self, singleShot=True, interval=self.HOLD_MS)
        self.hold.timeout.connect(self.rise)
        self.lift_motion = QVariantAnimation(self)
        self.lift_motion.valueChanged.connect(self._lifted)
        self.glide = QVariantAnimation(self)
        self.glide.valueChanged.connect(self._glided)

    def setText(self, text):
        super().setText(text)
        self.setToolTip("" if getattr(self, "named", True) else text)
        if isinstance(self.parentWidget(), NavBar):
            self.parentWidget().arrange()

    def set_note(self, note):
        """Shown after the name, and read out and shown as a tip with it."""
        if note == self.note:
            return
        self.note = note
        name = str(msg(self.label))
        self.setAccessibleName(f"{name}, {msg(note)}" if note else name)
        self.parentWidget().arrange()
        self.update()

    def note_width(self):
        from app.identity import text_font
        return QFontMetricsF(text_font(11, QFont.Weight.DemiBold)).horizontalAdvance(str(msg(self.note))) + 12 if self.note and self.noted else 0

    def pad(self):
        return 5 if getattr(self.parentWidget(), "tight", False) else self.PAD

    def width_for(self, named):
        bar = self.parentWidget()
        if getattr(bar, "top", False):
            if self.movable and named:
                from app.identity import text_font
                return round(QFontMetricsF(text_font(14, QFont.Weight.DemiBold)).horizontalAdvance(self.text()) + 28
                             + (self.note_width() + 7 if self.note and self.noted else 0))
            return 36
        # Measured in the fuller weight, so nothing moves when this becomes the open page.
        text = QFontMetricsF(label_font()).horizontalAdvance(self.text()) if named else 0
        return round(self.pad() * 2 + self.SYMBOL + (self.BETWEEN + text if named else 0))

    def sizeHint(self):
        return QSize(self.width_for(self.named), self.HEIGHT)

    # ----- where it stands -----------------------------------------------------------------------
    def place(self):
        """The widget is the button itself, and larger only while it has risen."""
        spare_x, spare_y = self.lift * self.slot.width() * .12 + 1, self.lift * self.slot.height() * .16 + 1
        box = self.slot.adjusted(-spare_x, -spare_y, spare_x, spare_y) if self.lift else self.slot
        self.setGeometry(box.toAlignedRect())
        self.update()

    def go_to(self, slot, animated):
        self.glide.stop()
        if not animated or self.slot.isNull():
            self.slot = QRectF(slot)
            self.place()
            return
        self.from_x, self.to_slot = self.slot.x(), QRectF(slot)
        self.slot = QRectF(self.from_x, slot.y(), slot.width(), slot.height())
        self.glide.setStartValue(0.0)
        self.glide.setEndValue(1.0)
        self.glide.setDuration(240)
        self.glide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.glide.start()

    def _glided(self, value):
        self.slot.moveLeft(self.from_x + (self.to_slot.x() - self.from_x) * float(value))
        self.place()

    def _lifted(self, value):
        self.lift = float(value)
        self.place()

    def _lift_to(self, end, duration, curve):
        self.lift_motion.stop()
        self.lift_motion.setStartValue(float(self.lift))
        self.lift_motion.setEndValue(float(end))
        self.lift_motion.setDuration(duration if self.parentWidget().lively() else 1)
        self.lift_motion.setEasingCurve(curve)
        self.lift_motion.start()

    # ----- holding and carrying ------------------------------------------------------------------
    def rise(self):
        if self.grip is None or self.carried:
            return
        self.hold.stop()
        self.carried = True
        self.glide.stop()
        self.raise_()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._lift_to(1, 190, QEasingCurve.Type.OutBack)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if self.movable and event.button() == Qt.MouseButton.LeftButton:
            at = self.mapToParent(event.position())
            self.grip, self.grip_offset, self.moved = at, at.x() - self.slot.x(), False
            self.hold.start()

    def mouseMoveEvent(self, event):
        if self.grip is None:
            super().mouseMoveEvent(event)
            return
        at = self.mapToParent(event.position())
        if not self.moved and abs(at.x() - self.grip.x()) < QApplication.startDragDistance():
            return
        self.moved = True
        self.rise()
        self.parentWidget().carry(self, at.x() - self.grip_offset)

    def mouseReleaseEvent(self, event):
        if self.grip is None or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        moved = self.moved
        self.settle()
        if moved:
            self.setDown(False)             # it was carried, not pressed
        else:
            super().mouseReleaseEvent(event)

    def settle(self):
        self.hold.stop()
        self.grip = None
        if self.carried:
            self.carried = False
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self._lift_to(0, 260, QEasingCurve.Type.OutCubic)
            self.parentWidget().put_down()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.grip is not None:
            self.settle()

    def paintEvent(self, _event):
        c = bar_colours(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = self.slot.size() if not self.slot.isNull() else QRectF(self.rect()).size()
        p.translate(QRectF(self.rect()).center())
        scale = 1 + self.RISE * self.lift
        p.scale(scale, scale)
        p.translate(-size.width() / 2, -size.height() / 2)
        box = QRectF(QPointF(0, 0), size)
        if self.lift > .01:
            # Risen, it has a ground of its own, so its neighbours do not show through.
            ground = QColor(c["top"])
            ground.setAlphaF(min(1.0, self.lift))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ground)
            p.drawRoundedRect(box, 11, 11)
        # No field behind a place (it showed as a grey blot): the page you are on has a short sky-blue line
        # under its symbol, a place pointed at a fainter one, and a pressed one sinks by a pixel.
        sink = 1 if self.isDown() else 0
        marked = self.active or self.isDown()
        trial = c.get("identity")
        if trial and getattr(self.parentWidget(), "top", False):
            self.paint_masthead(p, size, trial, marked)
            p.end()
            return
        if trial:
            self.paint_trial(p, size, trial, marked, sink)
            p.end()
            return
        if marked or self.underMouse() or self.hasFocus():
            line = QColor("#1f9be0" if c["light"] else "#ff7a52")
            if not marked:
                line.setAlpha(110)
            middle = self.pad() + self.SYMBOL / 2
            width = 18 if marked else 12
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(line)
            p.drawRoundedRect(QRectF(middle - width / 2, size.height() - 5, width, 3), 1.5, 1.5)
        paint_symbol(p, self.symbol, self.pad(), (size.height() - self.SYMBOL) / 2 - 1 + sink, c["light"], c["symbols"])
        if self.named:
            p.setFont(label_font())
            # The open page's name in the accent; one weight for all, so nothing moves when it changes.
            p.setPen(QColor(("#1782c4" if c["light"] else "#6fcaf5") if self.active else c["ink"]))
            p.drawText(box.adjusted(self.pad() + self.SYMBOL + self.BETWEEN, 0, 8, 0),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()


    def paint_masthead(self, p, size, trial, marked):
        """In the masthead: a page by its name alone, the open one in ink with a line of the one colour under
        it on the masthead's rule; a tool by its line symbol, a faint square under the pointer."""
        from app.identity import text_font
        accent, ink, muted = QColor(trial["accent"]), QColor(trial["ink"]), QColor(trial["muted"])
        over = self.underMouse() or self.hasFocus()
        box = QRectF(QPointF(0, 0), size)
        if self.movable and self.named:
            p.setFont(text_font(14, QFont.Weight.DemiBold))
            p.setPen(ink if marked or over else muted)
            if self.note and self.noted:
                wide = self.note_width()
                p.drawText(box.adjusted(14, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
                chip = QRectF(size.width() - 14 - wide, size.height() / 2 - 8.5, wide, 18)
                ground = QColor(accent)
                ground.setAlphaF(.12 if trial["light"] else .2)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(ground)
                p.drawRoundedRect(chip, design.CORNER, design.CORNER)
                p.setFont(text_font(11, QFont.Weight.DemiBold))
                p.setPen(QColor("#b52d0c") if trial["light"] else QColor("#ff9d80"))
                p.drawText(chip, Qt.AlignmentFlag.AlignCenter, str(msg(self.note)))
            else:
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.text())
            if marked or over:
                line = QColor(accent if marked else trial["rule"])
                p.fillRect(QRectF(12, size.height() - 2, size.width() - 24, 2), line)
            return
        if over or self.isDown() or (marked and not self.movable):
            fill = QColor(ink)
            fill.setAlphaF(.12 if self.isDown() else .06)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(QRectF((size.width() - 32) / 2, (size.height() - 32) / 2, 32, 32), 3, 3)
        side = 20
        paint_symbol(p, self.symbol, (size.width() - side) / 2, (size.height() - side) / 2, trial["light"], size=side,
                     mono=(accent if marked and self.movable else ink).name())
        if marked and self.movable:
            p.fillRect(QRectF(8, size.height() - 2, size.width() - 16, 2), accent)

    def paint_trial(self, p, size, trial, marked, sink):
        """The place in a trial identity: one line for the symbol, the open page marked in the one colour."""
        from app.identity import text_font
        accent, ink, muted = QColor(trial["accent"]), QColor(trial["ink"]), QColor(trial["muted"])
        x = self.pad()
        top = (size.height() - self.SYMBOL) / 2 - 1 + sink
        if trial["direction"] == "A":
            # Print: a small square of signal orange beside the symbol, like a mark in the margin.
            if marked or self.underMouse() or self.hasFocus():
                spot = QColor(accent)
                if not marked:
                    spot.setAlpha(90)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(spot)
                p.drawRect(QRectF(x + self.SYMBOL / 2 - 2.5, size.height() - 6, 5, 5))
        else:
            # Instrument: a straight 2 px line along the whole place, like a selected channel.
            if marked or self.underMouse() or self.hasFocus():
                line = QColor(accent if marked else ink)
                if not marked:
                    line.setAlpha(60)
                p.fillRect(QRectF(x - 2, size.height() - 2, size.width() - 2 * x + 4, 2), line)
        paint_symbol(p, self.symbol, x + 2, top + 2, trial["light"], size=self.SYMBOL - 4,
                     mono=(accent if marked else ink).name())
        if self.named:
            p.setFont(text_font(13, QFont.Weight.DemiBold if trial["direction"] == "A" else QFont.Weight.Medium))
            p.setPen(ink if marked else muted)
            p.drawText(QRectF(QPointF(0, 0), size).adjusted(x + self.SYMBOL + self.BETWEEN, 0, 8, 0),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class NavBar(QWidget):
    HUMP, BODY, FOOT, SIDE = 20, 54, 8, 10      # the swelling, the bar, the room under it and at its ends
    HEIGHT, EDGE, GAP, CORNER = HUMP + BODY + FOOT, 10, 4, design.ROUND
    HUB, SWELL = 62, 108                        # half of the logo's room, half of the swelling's width
    MAST = 52                                   # the masthead's height
    orderChanged = Signal(list)

    def __init__(self, places, right, logo, order=(), parent=None):
        """`places` (movable) and `right`: (name, symbol, what it does, or a menu to open). `logo`: the button
        in the middle. `order`: the names of the places as they were last put."""
        super().__init__(parent)
        self.setObjectName("navBar")
        from app.identity import masthead
        self.top = masthead()
        self.search = self.editor_row = None
        if self.top:
            # The masthead: one flat row under the tabs, the logo and the name at its left.
            self.HUMP, self.BODY, self.FOOT, self.HEIGHT = 0, self.MAST, 0, self.MAST
            logo.MARK = 30
            logo.setFixedSize(40, 40)
        self.setFixedHeight(self.HEIGHT)
        self.logo = logo
        logo.setParent(self)
        self.places = [self._add(*entry, movable=True) for entry in places]
        wanted = [name for name in order if isinstance(name, str)]
        self.places.sort(key=lambda b: wanted.index(b.label) if b.label in wanted else len(wanted))
        self.left = []                          # the bell, the account and the help join later
        self.right = [self._add(*entry) for entry in right]
        self.more = self._add("More tools", "more", self.open_more)
        self.carrying = None
        self.tight = False                      # a window as narrow as a phone
        self.ready = True
        self.arrange()

    def _add(self, label, symbol, action, movable=False):
        button = NavButton(label, symbol, self, movable)
        if callable(action):
            button.clicked.connect(lambda checked=False: action())
        else:
            button.menu = action
            button.clicked.connect(lambda checked=False: popup_above(button, action))
        return button

    def add_left(self, widget, index=None):
        """One more at the left end: a widget of its own, or (name, symbol, action)."""
        if isinstance(widget, tuple):
            widget = self._add(*widget)
        widget.setParent(self)
        self.left.insert(len(self.left) if index is None else index, widget)
        widget.setVisible(not widget.property("absent"))
        self.arrange()
        return widget

    def lively(self):
        settings = getattr(self.window(), "settings", None)
        return bool(settings.get("animations_enabled", True)) if isinstance(settings, dict) else True

    def set_active(self, label):
        self.update()                           # its ground follows the page (see paintEvent)
        for button in self.places + self.right:
            button.active = button.label == label
            button.update()

    # ----- the order of the places ---------------------------------------------------------------
    def hub(self):
        return 38 if self.tight else 42 if self.width() < 700 else self.HUB

    def slots(self, order):
        """Where the places lie in this order: half of them on each side of the logo."""
        if self.top:
            x, found = getattr(self, "places_from", self.width() / 2), {}
            for button in order:
                width = button.width_for(button.named)
                found[button] = QRectF(x, 0, width, self.HEIGHT)
                x += width + 2
            return found
        y, middle = self.HUMP + (self.BODY - NavButton.HEIGHT) / 2, self.width() / 2
        half = (len(order) + 1) // 2
        found, hub, gap = {}, self.hub(), getattr(self, "spread", self.GAP)
        x = middle - hub - gap / 2
        for button in reversed(order[:half]):
            width = button.width_for(button.named)
            x -= width
            found[button] = QRectF(x, y, width, NavButton.HEIGHT)
            x -= gap
        x = middle + hub + gap / 2
        for button in order[half:]:
            width = button.width_for(button.named)
            found[button] = QRectF(x, y, width, NavButton.HEIGHT)
            x += width + gap
        return found

    def carry(self, button, x):
        """`button` is held with its left edge at `x`: the others make room where it would fall."""
        self.carrying = button
        x = max(self.SIDE, min(x, self.width() - self.SIDE - button.slot.width()))
        button.slot.moveLeft(x)
        button.place()
        others = [b for b in self.places if b is not button]
        orders = [others[:i] + [button] + others[i:] for i in range(len(self.places))]
        best = min(orders, key=lambda order: abs(self.slots(order)[button].x() - x))
        if best != self.places:
            self.places = best
            for other, slot in self.slots(best).items():
                if other is not button:
                    other.go_to(slot, self.lively())

    def put_down(self):
        button, self.carrying = self.carrying, None
        if button is not None:
            button.go_to(self.slots(self.places)[button], self.lively())
            self.orderChanged.emit([b.label for b in self.places])

    # ----- laying out ----------------------------------------------------------------------------
    def set_search(self, widget):
        """The presentation search, at the masthead's right, where it never moves."""
        widget.setParent(self)
        self.search = widget
        widget.show()
        self.arrange()

    def set_editor_row(self, widget):
        """The editor's commands: in the masthead's middle while a slide is open, in place of the pages."""
        widget.setParent(self)
        self.editor_row = widget
        self.arrange()

    def wordmark_rect(self):
        from app.identity import display_font
        x = self.logo.geometry().right() + 8
        width = QFontMetricsF(display_font(21)).horizontalAdvance("Shine Up") + 4
        return QRectF(x, 0, width, self.HEIGHT)

    def arrange_top(self):
        left = [w for w in self.left if not w.property("absent")]
        middle = self.HEIGHT / 2
        self.logo.move(14, round(middle - self.logo.height() / 2))
        mark = self.wordmark_rect()
        show_mark = self.width() >= 720
        self.show_mark = show_mark
        start = (mark.right() if show_mark else self.logo.geometry().right()) + 20
        editing = self.editor_row is not None and not self.editor_row.isHidden()
        tools = left + self.right
        tools_wide = 36 * len(tools) + 2 * max(0, len(tools) - 1)
        search_wide = 0
        if self.search is not None:
            self.search.setVisible(not editing)
            if not editing:
                search_wide = max(160, min(280, round(self.width() * .2)))
        right_wide = tools_wide + (search_wide + 12 if search_wide else 0)
        for button in self.places:
            button.setVisible(not editing)
        room = self.width() - 14 - right_wide - start - 16
        for noted in (True, False):             # in a narrower window the small word leaves before the names do
            for button in self.places:
                button.noted = noted
            named = sum(b.width_for(True) for b in self.places) + 2 * len(self.places) <= room
            if named:
                break
        if not named and self.search is not None and not editing and search_wide:
            search_wide = 160
        for button in self.places:
            button.named = named
            button.setToolTip("" if named else button.text())
        across = sum(b.width_for(named) for b in self.places) + 2 * max(0, len(self.places) - 1)
        x = self.width() - 14 - right_wide
        if search_wide:
            self.search.setGeometry(round(x), round(middle - 16), search_wide, 32)
            x += search_wide + 12
        shown_tools = tools if room >= across or editing else [self.more]
        for widget in tools + [self.more]:
            widget.setVisible(widget in shown_tools)
        if shown_tools == [self.more]:
            x = self.width() - 14 - 36
            if search_wide:
                self.search.move(round(x - search_wide - 12), round(middle - 16))
                self.search.setVisible(self.search.x() >= start + across + 8)      # never over the pages' symbols
        for widget in shown_tools:
            if isinstance(widget, NavButton):
                widget.named = False
                widget.setToolTip(widget.text())
                widget.go_to(QRectF(x, 0, 36, self.HEIGHT), False)
            else:
                widget.move(round(x + (36 - widget.width()) / 2), round(middle - widget.height() / 2))
            x += 38
        end = self.width() - 14 - right_wide - 28
        if editing:
            self.editor_row.setGeometry(round(start), 0, max(0, round(end - start)), self.HEIGHT)
            self.editor_row.raise_()
        self.places_from = max(start, min((self.width() - across) / 2, end - across))
        for button, slot in self.slots(self.places).items():
            button.go_to(slot, False)
        self.update()

    def mousePressEvent(self, event):
        if self.top and getattr(self, "show_mark", False) and self.wordmark_rect().contains(event.position()):
            self.logo.click()                   # the name belongs to the logo
            return
        super().mousePressEvent(event)

    def arrange(self):
        if not getattr(self, "ready", False) or self.carrying is not None:
            return
        if self.top:
            self.arrange_top()
            return
        left = [w for w in self.left if not w.property("absent")]
        self.tight = self.width() < 470
        edge = 4 if self.tight else self.EDGE
        inner = self.width() / 2 - self.SIDE - edge

        def across(widgets, named):
            wide = [w.width_for(named) if isinstance(w, NavButton) else w.width() for w in widgets]
            return sum(wide) + self.GAP * max(0, len(wide) - 1)

        def fits(places_named, right_named, ends=True):
            # The widest half the places could make, so reordering them never changes the names' showing.
            half = (len(self.places) + 1) // 2
            widest = sorted(self.places, key=lambda b: -b.width_for(places_named))[:half]
            ends_wide = max(across(left, False), across(self.right, right_named)) if ends else 44
            hub = self.hub()
            return hub + across(widest, places_named) + 14 + ends_wide <= inner

        named, right_named, ends = next((choice for choice in ((True, True, True), (True, False, True),
                                                               (False, False, True)) if fits(*choice)),
                                        (False, False, False))
        # The places spread out through the room each side leaves (up to a point), so a wide window has
        # no great empty stretches between them and the ends.
        half = (len(self.places) + 1) // 2
        widest = sorted(self.places, key=lambda b: -b.width_for(named))[:half]
        ends_wide = max(across(left, False), across(self.right, right_named)) if ends else 44
        room = inner - self.hub() - ends_wide - 28 - sum(b.width_for(named) for b in widest)
        self.spread = max(self.GAP, min(44, room / (half + 1.5)))
        middle = self.HUMP + self.BODY / 2
        size = self.logo.size()
        self.logo.move(round((self.width() - size.width()) / 2), round((self.HEIGHT - self.FOOT - size.height()) / 2))
        for button in self.places:
            button.named = named
            button.setToolTip("" if named else button.text())
        for button, slot in self.slots(self.places).items():
            button.go_to(slot, False)
        x = self.SIDE + edge
        for index, widget in enumerate(left):
            # A very narrow window keeps only the bell here.
            widget.setVisible(ends or index == 0)
            if isinstance(widget, NavButton):
                widget.named = False
                widget.setToolTip(widget.text())
                widget.go_to(QRectF(x, middle - widget.HEIGHT / 2, widget.width_for(False), widget.HEIGHT), False)
            else:
                widget.move(round(x), round(middle - widget.height() / 2))
            x += widget.width() - 2               # the three at the left end stand close, as one group
        shown = self.right if ends else [self.more]
        for button in self.right + [self.more]:
            button.setVisible(button in shown)
            button.named = right_named and button is not self.more
            button.setToolTip("" if button.named else button.text())
        x = self.width() - self.SIDE - edge - across(shown, right_named and ends)
        for button in shown:
            wide = button.width_for(button.named)
            button.go_to(QRectF(x, middle - button.HEIGHT / 2, wide, button.HEIGHT), False)
            x += wide + self.GAP
        self.update()

    def open_more(self):
        """What a very narrow window has no room for."""
        menu = presentation_menu(self.more)
        menu.aboutToHide.connect(menu.deleteLater)
        for widget in self.left[1:] + self.right:
            if widget.property("absent"):
                continue
            if getattr(widget, "menu", None) is not None and isinstance(widget, NavButton):
                widget.menu.setTitle(widget.text())
                menu.addMenu(widget.menu)
            else:
                label = msg(widget.label) if isinstance(widget, NavButton) else widget.accessibleName()
                menu_caption(menu, "addAction", label).triggered.connect(lambda checked=False, w=widget: w.click())
        popup_above(self.more, menu)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    # ----- the shape -----------------------------------------------------------------------------
    def outline(self):
        left, right = self.SIDE, self.width() - self.SIDE
        top, foot, r, middle = self.HUMP, self.HUMP + self.BODY, self.CORNER, self.width() / 2
        swell = min(self.SWELL, middle - left - r)
        path = QPainterPath(QPointF(left + r, top))
        path.lineTo(middle - swell, top)
        path.cubicTo(middle - swell * .56, top, middle - swell * .52, .5, middle, .5)
        path.cubicTo(middle + swell * .52, .5, middle + swell * .56, top, middle + swell, top)
        path.lineTo(right - r, top)
        path.arcTo(QRectF(right - 2 * r, top, 2 * r, 2 * r), 90, -90)
        path.arcTo(QRectF(right - 2 * r, foot - 2 * r, 2 * r, 2 * r), 0, -90)
        path.arcTo(QRectF(left, foot - 2 * r, 2 * r, 2 * r), 270, -90)
        path.arcTo(QRectF(left, top, 2 * r, 2 * r), 180, -90)
        path.closeSubpath()
        return path

    def paintEvent(self, _event):
        c = bar_colours(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.top:
            from app.identity import display_font
            trial = c.get("identity") or {}
            p.fillRect(self.rect(), QColor(c["top"]))
            ratio = self.devicePixelRatioF() or 1.0
            width = max(1, round(ratio)) / ratio
            p.fillRect(QRectF(0, self.height() - width, self.width(), width), QColor(c["rim"]))
            if getattr(self, "show_mark", False):
                p.setFont(display_font(21))
                p.setPen(QColor(trial.get("ink", c["ink"])))
                p.drawText(self.wordmark_rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Shine Up")
            p.end()
            return
        outline = self.outline()
        if c.get("identity"):
            # A trial identity: a flat sheet, one hairline along its top, no shade, no lit edge.
            p.fillPath(outline, QColor(c["top"]))
            ratio = self.devicePixelRatioF() or 1.0
            p.setPen(QPen(QColor(c["rim"]), max(1, round(ratio)) / ratio))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(outline.translated(0, .5))
            p.end()
            return
        height = self.HUMP + self.BODY
        # A raised key, as the keys of the top line: a soft shade under it (day only: a dark shade on the
        # night's dark page would read as a black rim), a thin darker side at its foot for its thickness,
        # the body a touch cooler toward the foot, and its top edge catching the light.
        p.setPen(Qt.PenStyle.NoPen)
        if c["light"]:
            for spread in (6, 4, 2):
                p.setBrush(QColor(20, 40, 70, 7))
                p.drawPath(outline.translated(0, 2 + spread * .3))
        p.fillPath(outline.translated(0, 2), QColor(c.get("lip", c["foot"])))
        fill = QLinearGradient(0, 0, 0, height)
        fill.setColorAt(0, QColor(c["top"]))
        fill.setColorAt(1, QColor(c["foot"]))
        p.fillPath(outline, fill)
        rim = QColor(c.get("rim", QColor(255, 255, 255, 40)))
        gone = QColor(rim)
        gone.setAlpha(0)
        edge = QLinearGradient(0, 0, 0, height)
        edge.setColorAt(0, rim)
        edge.setColorAt((self.HUMP + 1) / height, rim)
        edge.setColorAt((self.HUMP + 12) / height, gone)
        edge.setColorAt(1, gone)
        p.setPen(QPen(edge, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Where a dock stands on the bar (the insert bar, the page and zoom keys) the two are one piece:
        # the bar's edge would show as a line through it there.
        free = QRegion(self.rect())
        from app.widgets.tool_dock import ToolDock
        host = self.parentWidget()
        for dock in host.findChildren(ToolDock) if host is not None else ():
            if dock.isVisible() and getattr(dock, "attached", None) is not None:
                spot = QRect(dock.mapTo(host, QPoint(0, 0)) - self.mapTo(host, QPoint(0, 0)), dock.size())
                free = free.subtracted(QRegion(spot.adjusted(-1, 0, 1, self.HUMP + 6)))
        p.setClipRegion(free)
        if c["light"]:
            # By day a white bar on a near-white page has no edge of its own, the swelling least of all:
            # a hairline a breath darker than the page round its top, the same over the swelling as along the
            # bar, so the two read as one piece; the lit edge then sits just inside it.
            line = QColor(28, 48, 80, 40)
            fade = QColor(line)
            fade.setAlpha(0)
            hair = QLinearGradient(0, 0, 0, height)
            hair.setColorAt(0, line)
            hair.setColorAt((self.HUMP + 2) / height, line)
            hair.setColorAt((self.HUMP + 16) / height, fade)
            hair.setColorAt(1, fade)
            p.setPen(QPen(hair, 1))
            p.drawPath(outline)
            p.setPen(QPen(edge, 1))
            p.drawPath(outline.translated(0, 1))
        else:
            p.drawPath(outline.translated(0, .5))
        p.end()
