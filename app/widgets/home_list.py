"""The home page's parts: the card of the presentation worked on last, the row of ways to start a new one,
and the presentations themselves as even cards."""
from PySide6.QtCore import QElapsedTimer, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, QEasingCurve, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QScrollArea, QToolButton, QWidget

from app import design
from app.design import paint_shadow
from app.core import msg
from app.widgets.bar_colour import bar_colours

MIDDLE = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
ROUND, COVER_ROUND = design.ROUND, 6       # a card's corners, and those of a small picture inside one


def read_cover(path, size):
    """A slide's picture read at the size it is shown, filling a 16:9 frame."""
    reader = QImageReader(str(path))
    whole = reader.size()
    if whole.isValid():
        reader.setScaledSize(whole.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding))
    image = reader.read()
    if image.isNull():
        return QPixmap()
    left, top = max(0, (image.width() - size.width()) // 2), max(0, (image.height() - size.height()) // 2)
    return QPixmap.fromImage(image.copy(left, top, min(size.width(), image.width()), min(size.height(), image.height())))


_brightness = {}


def brightness(picture):
    """How light a picture is on the whole, 0..1, worked out once per picture."""
    key = picture.cacheKey()
    if key not in _brightness:
        colour = picture.toImage().scaled(1, 1, Qt.AspectRatioMode.IgnoreAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation).pixelColor(0, 0)
        _brightness[key] = (.2126 * colour.redF() + .7152 * colour.greenF() + .0722 * colour.blueF())
        if len(_brightness) > 400:
            _brightness.pop(next(iter(_brightness)))
    return _brightness[key]


def draw_cover(p, box, picture, c, marked=False, corner=COVER_ROUND):
    """A slide's picture, with nothing drawn around it; marked (under the pointer, or where you left off): a frame.
    In the dark theme a light picture is shown turned dark, near black with a breath of the bar's colour (its
    writing turns light), and every cover gets an edge in the bar's colour so even a dark one stands apart."""
    shape = QPainterPath()
    shape.addRoundedRect(box, corner, corner)
    bar = bar_colours(p.device()) if not c["light"] and isinstance(p.device(), QWidget) else None
    if isinstance(picture, QPixmap) and not picture.isNull():
        p.save()
        p.setClipPath(shape)
        p.drawPixmap(box, picture, QRectF(picture.rect()))
        if bar is not None and brightness(picture) > .55:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Difference)
            p.fillRect(box, QColor("#ffffff"))          # white ground to black, dark writing to light
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            tint = QColor(bar["foot"])
            tint.setAlpha(70)
            p.fillRect(box, tint)
        p.restore()
    else:
        p.fillPath(shape, QColor(c["field"]))
    if bar is not None and not marked:
        edge = design.shade(QColor(bar["top"]), QColor("#ffffff"), .22)
        edge.setAlpha(150)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(edge, 1.2))
        p.drawRoundedRect(box.adjusted(.6, .6, -.6, -.6), corner, corner)
    if marked:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#ea4015" if c["light"] else "#f57a5b"), 2))
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), corner, corner)


def begin(widget):
    p = QPainter(widget)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    return p


def line_of(p, box, text, size, strong, colour, display=False):
    """One line of text, shortened to its room."""
    font = design.face(size, strong, display)
    p.setFont(font)
    p.setPen(QColor(colour))
    p.drawText(box, MIDDLE, QFontMetrics(font).elidedText(text, Qt.TextElideMode.ElideRight, int(box.width())))


class Washed(QWidget):
    """The home page itself: its ground turns faintly towards the bar's colour as it nears the bar."""

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.arrive)    # once the page has laid out what it shows

    def arrive(self):
        """The tiles and cards come in one by one, top to bottom and left to right; not when animations are off."""
        settings = getattr(self.window(), "settings", None)
        cards = [card for card in self.findChildren(QWidget) if isinstance(card, Swelling) and card.isVisible()]
        cards.sort(key=lambda card: (card.mapTo(self, QPoint(0, 0)).y() // 40, card.mapTo(self, QPoint(0, 0)).x()))
        if not cards:
            return
        if isinstance(settings, dict) and not settings.get("animations_enabled", True):
            for card in cards:
                card.arrival = 1.0
                card.update()
            return
        last = min(len(cards) - 1, 14)
        motion = getattr(self, "motion", None)
        if motion is None:
            motion = self.motion = QVariantAnimation(self)
            motion.valueChanged.connect(lambda value: self.place_arrivals(float(value)))
        motion.stop()
        self.arrivals = cards
        motion.setDuration(design.ENTER_MS + last * design.STAGGER_MS)
        motion.setStartValue(0.0)
        motion.setEndValue(float(motion.duration()))
        self.place_arrivals(0.0)
        motion.start()

    def place_arrivals(self, now):
        for number, card in enumerate(self.arrivals):
            try:
                card.arrival = max(0.0, min(1.0, (now - min(number, 14) * design.STAGGER_MS) / design.ENTER_MS))
                card.update()
            except RuntimeError:             # a card the list has just replaced
                pass

    def paintEvent(self, _event):
        top, foot = design.wash(self)
        fill = QLinearGradient(0, 0, 0, self.height())
        fill.setColorAt(0, top)
        fill.setColorAt(1, foot)
        p = QPainter(self)
        p.fillRect(self.rect(), fill)
        p.end()


class Ground(QWidget):
    """A plain field of one of the rule's greys; without one (None), the page shows through."""

    def __init__(self, tone="page", parent=None):
        super().__init__(parent)
        self.tone = tone

    def paintEvent(self, _event):
        if self.tone:
            p = QPainter(self)
            p.fillRect(self.rect(), QColor(design.tokens(self)[self.tone]))
            p.end()


class Words(QWidget):
    """One line of text in the rule's faces, shortened when there is no room."""

    def __init__(self, size=design.TITLE, strong=True, tone="ink", parent=None):
        super().__init__(parent)
        self.words, self.size_px, self.strong, self.tone = "", size, strong, tone
        self.setFixedHeight(size + 10)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def setText(self, text):
        self.words = str(text)
        self.setAccessibleName(self.words)
        self.updateGeometry()
        self.update()

    def text(self):
        return self.words

    def sizeHint(self):
        return QSize(QFontMetrics(design.face(self.size_px, self.strong, self.size_px >= design.TITLE)).horizontalAdvance(self.words) + 2, self.height())

    def minimumSizeHint(self):
        return QSize(20, self.height())

    def paintEvent(self, _event):
        p = QPainter(self)
        line_of(p, QRectF(self.rect()), self.words, self.size_px, self.strong, design.tokens(self)[self.tone], self.size_px >= design.TITLE)
        p.end()


class Pressable(QWidget):
    """Something painted by hand that can be clicked, reached with Tab and opened with Enter."""
    opened = Signal()
    menuAsked = Signal(object)                 # the place on the screen
    moved = Signal(int, int)                   # an arrow key: across, down

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setMouseTracking(True)

    def press_at(self, _point):
        self.opened.emit()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.press_at(event.position())

    def contextMenuEvent(self, event):
        self.menuAsked.emit(event.globalPos())

    def keyPressEvent(self, event):
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.opened.emit()
        elif event.key() in steps:
            self.moved.emit(*steps[event.key()])
        else:
            super().keyPressEvent(event)


class SlideStrip(QWidget):
    """The slides around the one you left off at, small, in one line. A click opens the presentation there."""
    chosen = Signal(int)
    TALL, SPACE = 58, 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.paths, self.pictures, self.marked, self.over = [], {}, 0, -1
        self.setFixedHeight(self.TALL)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reader = QTimer(self, interval=0)
        self.reader.timeout.connect(self.read_next)

    def show_slides(self, paths, marked):
        self.paths, self.marked = [str(path) for path in paths], marked
        # A slide's file is named after its content, so a picture once read stays right.
        self.pictures = {path: self.pictures[path] for path in self.paths if path in self.pictures}
        self.reader.start()
        self.update()

    def spots(self):
        """(slide, its place): as many as fit, the marked one among them."""
        wide = self.TALL * 16 / 9
        fits = max(1, int((self.width() + self.SPACE) // (wide + self.SPACE)))
        first = max(0, min(self.marked - fits // 2, len(self.paths) - fits))
        return [(n, QRectF((n - first) * (wide + self.SPACE), 0, wide, self.TALL))
                for n in range(first, min(len(self.paths), first + fits))]

    def read_next(self):
        """One picture at a time, so the page is there at once."""
        path = next((self.paths[n] for n, _box in self.spots() if self.paths[n] not in self.pictures), None)
        if path is None or not self.isVisible():
            self.reader.stop()
            return
        self.pictures[path] = read_cover(path, QSize(208, 117))
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.reader.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reader.start()

    def number_at(self, point):
        return next((n for n, box in self.spots() if box.contains(point)), -1)

    def mouseMoveEvent(self, event):
        over = self.number_at(event.position())
        if over != self.over:
            self.over = over
            self.setToolTip(str(msg("Slide {0}", over + 1)) if over >= 0 else "")
            self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.over = -1
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        number = self.number_at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and number >= 0:
            self.chosen.emit(number)

    def paintEvent(self, _event):
        c, p = design.tokens(self), begin(self)
        for number, box in self.spots():
            p.setOpacity(1 if number in (self.marked, self.over) else .62)
            draw_cover(p, box, self.pictures.get(self.paths[number]), c, number == self.marked, 4)
        p.end()


class ContinueCard(Pressable):
    """Across the page: the presentation worked on last, at the slide you left it at. Without any presentation
    it invites you to make the first one."""
    edit = Signal(int)                         # at this slide
    present = Signal()
    create = Signal()
    PAD = 16

    def __init__(self, parent=None):
        super().__init__(parent)
        self.paths, self.at, self.name, self.details, self.picture, self.path = [], 0, "", "", None, ""
        self.edit_button, self.present_button = design.WorkButton("main", self), design.WorkButton("plain", self)
        self.edit_button.pill = self.present_button.pill = True      # round ends, like the tabs and the bar
        self.edit_button.clicked.connect(lambda: self.press_at(None))
        self.present_button.clicked.connect(self.present)
        self.strip = SlideStrip(self)
        self.strip.chosen.connect(self.edit)
        self.opened.connect(lambda: self.press_at(None))
        self.layer = self.layer_key = None

    def press_at(self, _point):
        if self.paths:
            self.edit.emit(self.at)
        else:
            self.create.emit()

    def show_presentation(self, name, details, paths, at):
        self.paths, self.at, self.name, self.details = list(paths), at, name, details
        path = str(paths[at]) if paths else ""
        if path != self.path:
            self.path, self.picture = path, read_cover(path, QSize(960, 540)) if path else None
        self.edit_button.setText(str(msg("Edit" if paths else "New presentation")))
        from app.identity import leads_with_blank
        self.edit_button.setVisible(bool(paths) or not leads_with_blank())     # the large block below says it
        self.present_button.setText(str(msg("Present")))
        self.strip.show_slides(paths, at)
        self.setAccessibleName(name or str(msg("No presentations yet")))
        self.arrange()
        self.update()

    def arrange(self):
        """Beside each other; in a narrow window the words go under the picture."""
        width, pad = self.width(), self.PAD
        stacked = width < 560 and bool(self.paths)
        if stacked:
            wide = min(width - 2 * pad, 460)
            self.cover = QRectF(pad, pad, wide, round(wide * 9 / 16))
            x, y = pad, self.cover.bottom() - 9            # no label above the name
        elif self.paths:
            wide = max(240, min(352, round(width * .32)))
            self.cover = QRectF(pad, pad, wide, round(wide * 9 / 16))
            x, y = self.cover.right() + 24, pad - 17     # no label above the name: it starts at the top
        else:
            from app.identity import direction
            self.cover, x, y = QRectF(), 28 if width < 700 or direction() else 190, 48
        room = max(60, width - x - pad - 4)
        self.lines = [QRectF(x, y, room, 18), QRectF(x, y + 21, room, 32), QRectF(x, y + 56, room, 20)]
        top = round(y + 90)
        for button in (self.edit_button, self.present_button):
            button.setFixedWidth(max(96, button.sizeHint().width()))
            button.setFixedHeight(34)
        self.edit_button.move(round(x), top)
        self.present_button.move(round(x) + self.edit_button.width() + 8, top)
        self.present_button.setVisible(bool(self.paths))
        floor = max(self.cover.bottom(), top + 34) + pad
        spare = self.cover.bottom() - (top + 34)
        self.strip.setVisible(len(self.paths) > 1 and not stacked and spare >= SlideStrip.TALL + 12)
        self.strip.setGeometry(round(x), round(self.cover.bottom()) - SlideStrip.TALL, round(room), SlideStrip.TALL)
        from app.identity import leads_with_blank
        self.setFixedHeight(round(floor if self.paths else 128 if leads_with_blank() else 196))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.arrange()

    def paint_trial(self, p, trial):
        _paint_trial_hero(self, p, trial)

    def paintEvent(self, _event):
        from app.brand import paint_mark
        from app.widgets.backdrop import pattern_layer
        c, bar, p = design.tokens(self), bar_colours(self), begin(self)
        if bar.get("identity"):
            self.paint_trial(p, bar["identity"])
            p.end()
            return
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), ROUND, ROUND)
        ground = QLinearGradient(0, 0, self.width(), self.height())      # the blue of the bar below
        ground.setColorAt(0, QColor(bar["top"]))
        ground.setColorAt(1, QColor(bar["foot"]))
        p.fillPath(shape, ground)
        muted = QColor(bar["ink"])
        muted.setAlphaF(.72)
        if self.paths:
            paint_shadow(p, self.cover, design.COVER, 0, c["light"])
            draw_cover(p, self.cover, self.picture, c, self.hasFocus(), design.COVER)
            words = ("", self.name, self.details)         # the name and when: no label telling you what this is
        else:
            key = (self.width(), self.height(), self.devicePixelRatioF(), c["light"])
            if key != self.layer_key:
                self.layer_key = key
                self.layer = pattern_layer(self.size(), key[2], key[3], QPointF(min(self.width() * .4, 420), self.height() / 2), 420)
            p.setClipPath(shape)
            p.drawPixmap(0, 0, self.layer)
            if self.width() >= 700:
                paint_mark(p, QRectF(44, self.height() / 2 - 45, 112, 90))
            words = ("", str(msg("No presentations yet")), "")
        for box, text, size, strong, colour in zip(self.lines, words, (design.SMALL, 24, design.TEXT), (False, True, False),
                                                   (muted, bar["ink"], muted)):
            line_of(p, box, text, size, strong, colour, size == 24)
        p.end()


def _paint_trial_hero(self, p, trial):
    """The home page's head in a trial identity: no card, no pattern; type does the work.
    Print: a big serif line on the paper, a short orange rule over it, the cover on a hairline sheet.
    Instrument: the grotesk, a 1 px rule under the whole head, square corners everywhere."""
    from app.identity import display_font, text_font
    ink, muted, rule, accent = (QColor(trial[k]) for k in ("ink", "muted", "rule", "accent"))
    print_look = trial["direction"] == "A"
    if self.paths:
        p.setPen(QPen(rule, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        draw_cover(p, self.cover, self.picture, design.tokens(self), self.hasFocus(), 3 if print_look else 0)
        p.drawRect(self.cover.adjusted(-.5, -.5, .5, .5))
        name, details = self.name, self.details
    else:
        name, details = str(msg("No presentations yet")), ""
    head = self.lines[1]
    if print_look:
        p.fillRect(QRectF(head.left(), head.top() - 10, 28, 3), accent)
    p.setFont(display_font(34 if print_look else 30, QFont.Weight.Normal if print_look else QFont.Weight.DemiBold))
    p.setPen(ink)
    metrics = QFontMetrics(p.font())
    p.drawText(QRectF(head.left(), head.top() - 4, head.width(), metrics.height() + 6),
               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               metrics.elidedText(name, Qt.TextElideMode.ElideRight, int(head.width())))
    if details:
        p.setFont(text_font(13))
        p.setPen(muted)
        p.drawText(self.lines[2].translated(0, 8), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, details)
    if not print_look:
        p.fillRect(QRectF(0, self.height() - 1, self.width(), 1), rule)


class Swelling:
    """Swells a little under the pointer and wobbles back like the tabs; more while pressed. None when animations
    are off. Mixed in before Pressable."""

    def start_swelling(self):
        from app.widgets.tab_bar import Jelly
        self.jelly = Jelly()
        self.clock = QElapsedTimer()
        self.ticker = QTimer(self, interval=15, timerType=Qt.TimerType.PreciseTimer)
        self.ticker.timeout.connect(self.tick)

        self.arrival = 1.0                   # 0 while it waits to come in as the page opens, 1 once it is there

    def arriving(self, p):
        """Lets a card come in: rising a little into place as it fades in. Call first in paintEvent."""
        if self.arrival < 1.0:
            eased = 1 - (1 - self.arrival) ** 3
            p.setOpacity(eased)
            p.translate(0, (1 - eased) * 16)

    def swell(self, goal):
        settings = getattr(self.window(), "settings", None)
        lively = bool(settings.get("animations_enabled", True)) if isinstance(settings, dict) else True
        self.jelly.goal = goal if lively else 0.0
        if not lively:
            self.jelly.size = self.jelly.speed = 0.0
            self.update()
        elif not self.ticker.isActive():
            self.clock.start()
            self.ticker.start()

    def tick(self):
        if not self.jelly.step(min(.05, self.clock.restart() / 1000), False):
            self.ticker.stop()
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.raise_()                        # it swells over its neighbours' shadows
        self.swell(1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.swell(0.0)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.swell(1.7)

    def mouseReleaseEvent(self, event):
        self.swell(1.0 if self.underMouse() else 0.0)
        super().mouseReleaseEvent(event)


class StartTile(Swelling, Pressable):
    """One way to start: an empty presentation, an import, or a template by its first slide. Like a presentation
    card it floats and swells under the pointer; the widget is larger than the tile by MARGIN at its sides and top."""
    WIDE, FOOT, MARGIN = 190, 30, 8

    def __init__(self, caption, kind, hint="", parent=None):
        super().__init__(parent)
        self.caption, self.kind, self.hint, self.picture = caption, kind, hint, None
        self.start_swelling()
        self.size_to(self.WIDE)
        self.say()

    def size_to(self, wide, tall=None):
        self.wide, self.tall = wide, (round(wide * 9 / 16) if tall is None else tall)
        self.setFixedSize(wide + 2 * self.MARGIN, self.MARGIN + self.tall + self.FOOT)

    def say(self):
        """The words in the language chosen now."""
        self.setAccessibleName(str(msg(self.caption)))
        self.setToolTip(str(msg(self.caption)) + (f" ({self.hint})" if self.hint else ""))
        self.update()

    def swollen(self):
        m = self.MARGIN
        box = QRectF(m, m, self.wide, self.tall)
        wider, taller = self.jelly.growth()
        wider, taller = wider * .9, taller * .7
        if self.x() < 0:                     # the first of a line grows inwards
            return box.adjusted(0, -taller, 2 * wider, taller)
        return box.adjusted(-wider, -taller, wider, taller)

    def paintEvent(self, _event):
        c, p = design.tokens(self), begin(self)
        self.arriving(p)
        box = self.swollen()
        trial = bar_colours(self).get("identity")
        if not (trial and self.kind != "template"):
            paint_shadow(p, box, trial["radius"] if trial else design.COVER, max(0.0, min(1.0, self.jelly.size)), c["light"])
        if trial and self.kind != "template":
            self.paint_trial(p, box, trial, c)
            p.end()
            return
        if self.kind == "template":
            draw_cover(p, box, self.picture, c, self.hasFocus(), trial["radius"] if trial else design.COVER)
        else:
            # The two ways that are not templates on the bar's own surface, so they read as tools.
            bar = bar_colours(self)
            draw_cover(p, box, None, dict(c, field=design.shade(QColor(bar["top"]), QColor(bar["foot"]), .5).name()),
                       self.hasFocus(), design.COVER)
            middle, ink = box.center(), QColor("#ea4015" if c["light"] else "#f57a5b")
            p.setPen(QPen(ink, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            if self.kind == "blank":
                p.drawLine(middle - QPointF(13, 0), middle + QPointF(13, 0))
                p.drawLine(middle - QPointF(0, 13), middle + QPointF(0, 13))
            elif self.kind == "board":
                self.draw_board(p, middle)
            else:
                p.drawLine(middle - QPointF(0, 15), middle + QPointF(0, 5))
                p.drawPolyline([middle + QPointF(-8, -3), middle + QPointF(0, 5), middle + QPointF(8, -3)])
                p.drawPolyline([middle + QPointF(-15, 5), middle + QPointF(-15, 14), middle + QPointF(15, 14), middle + QPointF(15, 5)])
        line_of(p, QRectF(self.MARGIN + 1, self.MARGIN + self.tall + 6, self.wide - 2, 22), str(msg(self.caption)),
                design.SMALL, True, c["ink"])
        p.end()


    @staticmethod
    def draw_board(p, middle):
        p.drawRoundedRect(QRectF(middle.x() - 17, middle.y() - 15, 34, 24), 2, 2)
        p.drawLine(middle + QPointF(-6, 9), middle + QPointF(-9, 16))
        p.drawLine(middle + QPointF(6, 9), middle + QPointF(9, 16))
        p.drawPolyline([middle + QPointF(-9, 1), middle + QPointF(-3, -7), middle + QPointF(2, 0), middle + QPointF(9, -8)])

    def paint_trial(self, p, box, trial, c):
        """The two ways that are not templates in a trial identity: a hairline sheet with a line symbol in ink;
        where the page leads with it, the blank one is a large block in the one colour, its name inside."""
        from app.identity import display_font, leads_with_blank
        corner = trial["radius"]
        featured = self.kind == "blank" and leads_with_blank()
        ink = QColor(trial["on_accent"] if featured else trial["ink"])
        shape = QPainterPath()
        shape.addRoundedRect(box, corner, corner)
        if featured:
            p.fillPath(shape, QColor(trial["accent"]))
        else:
            p.fillPath(shape, QColor(trial["sheet"]))
            p.setPen(QPen(QColor(trial["ink"] if self.hasFocus() else trial["rule"]), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(shape)
        if featured and self.hasFocus():
            p.setPen(QPen(QColor(trial["ink"]), 2))
            p.drawRoundedRect(box.adjusted(-3, -3, 3, 3), corner + 2, corner + 2)
        size = 22 if featured else 13
        middle = QPointF(box.left() + 28 + size, box.top() + 28 + size) if featured else box.center()
        p.setPen(QPen(ink, 2.4 if featured else 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.MiterJoin))
        if self.kind == "blank":
            p.drawLine(middle - QPointF(size, 0), middle + QPointF(size, 0))
            p.drawLine(middle - QPointF(0, size), middle + QPointF(0, size))
        elif self.kind == "board":
            self.draw_board(p, middle)
        else:
            p.drawLine(middle - QPointF(0, 15), middle + QPointF(0, 5))
            p.drawPolyline([middle + QPointF(-8, -3), middle + QPointF(0, 5), middle + QPointF(8, -3)])
            p.drawPolyline([middle + QPointF(-15, 5), middle + QPointF(-15, 14), middle + QPointF(15, 14), middle + QPointF(15, 5)])
        if featured:
            p.setFont(display_font(34))
            p.setPen(ink)
            p.drawText(box.adjusted(28, 0, -28, -24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                       str(msg("Blank presentation")))
        else:
            line_of(p, QRectF(self.MARGIN + 1, self.MARGIN + self.tall + 6, self.wide - 2, 22), str(msg(self.caption)),
                    design.SMALL, True, c["ink"])


class StartRow(QScrollArea):
    """The tiles in one line; the arrows in the heading carry it sideways where they do not all fit. Spread, they
    are larger and fill the page line by line."""
    SPACE = 14
    reach = Signal(bool, bool)                 # more to the left, more to the right

    def __init__(self, tiles, parent=None):
        super().__init__(parent)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setStyleSheet("QScrollArea {background:transparent;}")
        self.viewport().setAutoFillBackground(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tiles, self.wrapped, holder = tiles, False, Ground(None)
        for number, tile in enumerate(tiles):
            tile.setParent(holder)
            tile.moved.connect(lambda across, down, n=number: self.step(n + across + down * (self.count if self.wrapped else 0)))
        self.setWidget(holder)
        self.arrange()
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(320)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(lambda value: self.horizontalScrollBar().setValue(int(value)))
        self.horizontalScrollBar().valueChanged.connect(lambda _value: self.tell())
        self.horizontalScrollBar().rangeChanged.connect(lambda _low, _high: self.tell())

    def spread(self, wrapped):
        if wrapped != self.wrapped:
            self.wrapped = wrapped
            self.arrange()

    def arrange(self):
        from app.identity import leads_with_blank
        if leads_with_blank():
            self.arrange_led()
            return
        self.count = max(2, min(4, round(self.width() / 320))) if self.wrapped else len(self.tiles)
        wide = (self.width() - (self.count - 1) * self.SPACE) // self.count if self.wrapped else StartTile.WIDE
        for number, tile in enumerate(self.tiles):
            tile.size_to(max(100, wide))
            # Each widget reaches MARGIN past its tile: the first of a line lies partly off the row's left edge.
            tile.move(number % self.count * (tile.wide + self.SPACE) - tile.MARGIN, number // self.count * (tile.height() + self.SPACE))
        last = self.tiles[-1].geometry()
        across = min(self.count, len(self.tiles))
        self.widget().setFixedSize(across * (tile.wide + self.SPACE) - self.SPACE, last.bottom() + 1)
        self.setFixedHeight(last.bottom() + 1)

    def arrange_led(self):
        """The first tile as one block two places wide and two lines tall; the import beside it as tall as the
        block where that leaves the templates an even count; the templates in two lines after them. The places
        widen to fill the row; only where they would get too small does the row scroll."""
        first, rest = self.tiles[0], self.tiles[1:]
        if not rest:
            return
        tall_import = len(rest) > 1 and len(rest) % 2 == 1      # then the templates make two full lines
        columns = 2 + (1 if tall_import else 0) + -(-(len(rest) - (1 if tall_import else 0)) // 2)
        wide = (self.width() - (columns - 1) * self.SPACE) // columns
        if wide < 150:
            wide = StartTile.WIDE
        self.count = 1 if self.wrapped else columns      # templates run down in pairs: a line down is the next one
        for tile in rest:
            tile.size_to(wide)
        m, line = first.MARGIN, rest[-1].height() + self.SPACE
        block = m + 2 * rest[-1].tall + first.FOOT + self.SPACE
        first.size_to(2 * wide + self.SPACE, block)
        first.move(-m, 0)
        column = 2
        others = rest
        if tall_import:
            rest[0].size_to(wide, block)
            rest[0].move(column * (wide + self.SPACE) - m, 0)
            column, others = 3, rest[1:]
        for number, tile in enumerate(others):
            tile.move((column + number // 2) * (wide + self.SPACE) - m, (number % 2) * line)
        right = columns * (wide + self.SPACE) - self.SPACE
        bottom = max(tile.geometry().bottom() for tile in self.tiles) + 1
        self.widget().setFixedSize(right, bottom)
        self.setFixedHeight(bottom)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        from app.identity import leads_with_blank
        if (self.wrapped or leads_with_blank()) and event.size().width() != event.oldSize().width():
            self.arrange()

    def tell(self):
        bar = self.horizontalScrollBar()
        self.reach.emit(bar.value() > 0, bar.value() < bar.maximum())

    def step(self, number):
        if 0 <= number < len(self.tiles):
            self.tiles[number].setFocus(Qt.FocusReason.TabFocusReason)
            self.ensureWidgetVisible(self.tiles[number], 0, 0)

    def turn(self, way):
        bar = self.horizontalScrollBar()
        whole = StartTile.WIDE + self.SPACE
        end = max(0, min(bar.maximum(), bar.value() + way * max(1, self.width() // whole) * whole))
        self.motion.stop()
        if not getattr(self.window(), "settings", {}).get("animations_enabled", True):
            bar.setValue(end)
            return
        self.motion.setStartValue(bar.value())
        self.motion.setEndValue(end)
        self.motion.start()

    def wheelEvent(self, event):
        # Sideways moves the tiles; up and down belongs to the page.
        across = event.angleDelta().x() or (event.angleDelta().y() if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 0)
        if across:
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - across)
            event.accept()
        else:
            event.ignore()


class ArrowButton(QToolButton):
    def __init__(self, way, parent=None):
        super().__init__(parent)
        self.way = way
        self.setFixedSize(28, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _event):
        c, p = design.tokens(self), begin(self)
        if self.isEnabled() and (self.underMouse() or self.hasFocus()):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["field"]))
            p.drawRoundedRect(QRectF(self.rect()), COVER_ROUND, COVER_ROUND)
        ink = QColor(c["ink"])
        ink.setAlphaF(1 if self.isEnabled() else .28)
        p.setPen(QPen(ink, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        x = self.way * 2.5
        p.drawPolyline([QPointF(14 - x, 9), QPointF(14 + x, 14), QPointF(14 - x, 19)])
        p.end()


class RecentCard(Swelling, Pressable):
    """A presentation: its first slide as a card floating on the page, its name and when it was edited plainly
    under it. Under the pointer it swells a little and wobbles back like the tabs. Pin on hover; everything else
    with a right click. The widget is larger than the card by MARGIN all round, the room its shadow and its
    swelling take."""
    MARGIN, CAPTION = 12, 52
    pinToggled = Signal()

    def __init__(self, name, details, picture=None, pinned=False, parent=None):
        super().__init__(parent)
        self.name, self.details, self.picture, self.pinned = name, details, picture, pinned
        self.fitted = None
        self.start_swelling()
        self.setAccessibleName(name)

    def cover_rect(self):
        """Where the picture lies at rest."""
        m = self.MARGIN
        return QRectF(m, m, self.width() - 2 * m, self.height() - m - self.CAPTION)

    def swollen(self):
        box = self.cover_rect()
        wider, taller = self.jelly.growth()
        wider, taller = wider * 1.3, taller * 1.1
        if self.x() < 0:                     # the first of a line: it grows inwards, not out of the page
            return box.adjusted(0, -taller, 2 * wider, taller)
        return box.adjusted(-wider, -taller, wider, taller)

    def pin_rect(self):
        return QRectF(self.width() - self.MARGIN - 30, self.height() - self.CAPTION + 10, 28, 28)

    def fitted_picture(self):
        """The picture at exactly the size it is shown at rest, so its small print stays clean."""
        if not isinstance(self.picture, QPixmap) or self.picture.isNull():
            return None
        ratio, box = self.devicePixelRatioF(), self.cover_rect().size()
        size = QSize(round(box.width() * ratio), round(box.height() * ratio))
        if self.fitted is None or self.fitted.size() != size:
            self.fitted = self.picture.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return self.fitted

    def press_at(self, point):
        (self.pinToggled if self.pin_rect().contains(point) else self.opened).emit()

    def mouseMoveEvent(self, event):
        self.update()
        super().mouseMoveEvent(event)

    def paintEvent(self, _event):
        from app.graphics import ui_icon_pixmap
        c, p = design.tokens(self), begin(self)
        self.arriving(p)
        hovered = self.underMouse()
        box = self.swollen()
        lift = max(0.0, min(1.0, self.jelly.size))
        paint_shadow(p, box, design.COVER, lift, c["light"])
        draw_cover(p, box, self.fitted_picture(), c, self.hasFocus(), design.COVER)
        top = self.height() - self.CAPTION
        left = self.MARGIN + 2
        room = self.width() - 2 * self.MARGIN - 4 - (30 if self.pinned or hovered else 0)
        line_of(p, QRectF(left, top + 9, room, 21), self.name, design.TEXT, True, c["ink"])
        line_of(p, QRectF(left, top + 29, room, 18), self.details, design.NOTE, False, c["muted"])
        if self.pinned or hovered:
            spot = self.pin_rect()
            if hovered and spot.contains(QPointF(self.mapFromGlobal(self.cursor().pos()))):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(c["field_over"]))
                p.drawRoundedRect(spot, spot.height() / 2, spot.height() / 2)
            ink = ("#ea4015" if c["light"] else "#f57a5b") if self.pinned else c["muted"]
            icon = ui_icon_pixmap("pin", ink, 16, self.devicePixelRatioF())
            side = icon.width() / icon.devicePixelRatio()
            p.drawPixmap(QPointF(spot.center().x() - side / 2, spot.center().y() - side / 2), icon)
        p.end()


class RecentList(QWidget):
    """The presentations as cards of one size, in lines that fill the page."""
    WIDE, SPACE = 268, 16                      # about how wide a card is, and between cards

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def clear(self):
        for card in self.rows:
            card.hide()
            card.deleteLater()
        self.rows = []
        self.arrange()

    def add_row(self, card):
        card.setParent(self)
        card.moved.connect(lambda across, down, card=card: self.step(card, across, down))
        card.show()
        self.rows.append(card)
        self.arrange()

    def across(self):
        return max(1, round((self.width() + self.SPACE) / (self.WIDE + self.SPACE)))

    def arrange(self):
        count = self.across()
        wide = max(100, (self.width() - (count - 1) * self.SPACE) // count)
        tall = round(wide * 9 / 16) + RecentCard.CAPTION
        m = RecentCard.MARGIN
        for number, card in enumerate(self.rows):
            # The picture fills the place; the widget's margin round it holds the shadow.
            card.setGeometry(number % count * (wide + self.SPACE) - m, number // count * (tall + self.SPACE) - m + 6,
                             wide + 2 * m, tall + m)
        lines = -(-len(self.rows) // count)
        self.setFixedHeight(lines * (tall + self.SPACE) + 6)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.arrange()

    def step(self, card, across, down):
        number = self.rows.index(card) + across + down * self.across()
        if 0 <= number < len(self.rows):
            self.rows[number].setFocus(Qt.FocusReason.TabFocusReason)

