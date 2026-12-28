"""The whiteboard: a full screen to write on, over a running show or on its own.

The finished ink lies in one picture; while a line is drawn only the few pixels round its tip are painted,
so the hand is followed however much stands on the board. Several fingers or pens write at once."""
import math

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QEventPoint, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QApplication, QHBoxLayout, QToolButton, QWidget

from app import design
from app.board import GROUNDS, INKS, LINES, MARKS, TALL, WIDE, Notebook, as_slide, dressed, is_light, paint_ground, stroke
from app.core import USER_DATA_DIR, msg, set_caption
from app.graphics import ink_path, paint_stroke, spline_segment
from app.ink_erase import cut_stroke, near_segment
from app.ink_shape import SteadyLine
from app.widgets.board_kit import FINGER, Arc, EdgeLine, Kit

FOLDER = USER_DATA_DIR / "board"
# The thinnest and the thickest, in slide units, and what is in hand at first.
THICK = {"pen": (1.4, 22, 4.5), "highlighter": (8, 60, 22), "eraser": (10, 110, 28)}
SAVE_MS = 2500      # saved after the hand has rested this long


class Line:
    """One line while it is drawn. Its finished spans are kept in short paths with their bounds."""
    PIECE = 14

    def __init__(self, x, y, spacing, ink, mark, thickness):
        self.way = SteadyLine(x, y, spacing)
        self.ink, self.mark, self.thickness = ink, mark, thickness
        self.pieces, self.open, self.done = [], None, 0
        self.tip = QRectF()         # where the unfinished end was painted last

    def add(self, x, y):
        self.way.add(x, y)
        steady = self.way.steady
        while self.done + 2 < len(steady):          # a span is final once the point after it is
            at = self.done
            if at % self.PIECE == 0:
                self.open = QPainterPath(QPointF(*steady[at]))
                self.pieces.append([self.open, QRectF()])
            spline_segment(self.open, steady[max(0, at - 1)], steady[at], steady[at + 1], steady[at + 2])
            self.pieces[-1][1] = self.open.controlPointRect()
            self.done += 1

    def tail(self):
        points = self.way.points
        if not self.done:
            return ink_path(points[:1] if len(points) == 2 and points[0] == points[1] else points)
        path = QPainterPath(QPointF(*points[self.done]))
        for at in range(self.done, len(points) - 1):
            spline_segment(path, points[at - 1], points[at], points[at + 1], points[min(at + 2, len(points) - 1)])
        return path

    def reach(self):
        """What the last move may have changed."""
        near = self.way.points[max(0, self.done - 2):]
        xs, ys = [x for x, _ in near], [y for _, y in near]
        room = self.thickness * .75 + 2
        now = QRectF(QPointF(min(xs) - room, min(ys) - room), QPointF(max(xs) + room, max(ys) + room))
        changed, self.tip = now.united(self.tip), now
        return changed

    def path(self, area):
        room = self.thickness / 2 + 1
        area = area.adjusted(-room, -room, room, room)
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        for piece, bounds in self.pieces:
            # A straight line's bounds have no height, and touch nothing.
            if bounds.adjusted(-.1, -.1, .1, .1).intersects(area):
                path.addPath(piece)
        path.addPath(self.tail())
        return path


def apart(item):
    """What a rub left of a line, each piece a stroke of its own: the next rub looks only at the near ones."""
    if len(item.get("parts") or ()) < 2:
        return [item]
    made = []
    for part in item["parts"]:
        xs, ys = [x for x, _ in part], [y for _, y in part]
        x, y, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
        wide, tall = max(1.0, w * item["w"]), max(1.0, h * item["h"])
        one = {key: value for key, value in item.items() if key != "parts"}
        one.update(x=item["x"] + x * item["w"], y=item["y"] + y * item["h"], w=wide, h=tall,
                   points=[((px - x) * item["w"] / wide, (py - y) * item["h"] / tall) for px, py in part])
        made.append(one)
    return made


class Key(QToolButton):
    """A flat button of the board's bar: a line symbol, a colour or a few words."""

    def __init__(self, bar, kind, caption, wide=36):
        super().__init__(bar)
        self.bar, self.kind, self.colour, self.words = bar, kind, None, ""
        self.setFixedSize(wide, 40)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        set_caption(self, "setToolTip", msg(caption))
        set_caption(self, "setAccessibleName", msg(caption))

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, _event):
        from app.widgets.slide_menu import menu_icon
        c, p, box = self.bar.colours, QPainter(self), QRectF(self.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(1 if self.isEnabled() else .32)
        chosen = self.isChecked()
        plate = box.adjusted(1, 3, -1, -3)
        p.setPen(Qt.PenStyle.NoPen)
        if self.isEnabled() and (self.isDown() or self.underMouse() or (chosen and self.colour is None)):
            p.setBrush(QColor(c["press"] if self.isDown() or chosen else c["field"]))
            p.drawRoundedRect(plate, design.CORNER, design.CORNER)
        middle = box.center()
        if self.colour is not None:
            p.setBrush(QColor(self.colour))
            p.setPen(QPen(QColor(128, 134, 142, 130), 1))
            p.drawEllipse(middle, 8.5, 8.5)
            if chosen:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(c["ink"]), 1.6))
                p.drawEllipse(middle, 12.5, 12.5)
        elif self.words:
            p.setFont(design.face(design.SMALL))
            p.setPen(QColor(c["ink"]))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.words)
        else:
            menu_icon(self.kind, c["ink"], 22).paint(p, QRectF(middle.x() - 11, middle.y() - 11, 22, 22).toRect())
        p.end()


class Thickness(QWidget):
    """The thickness as a wedge that grows from thin to thick, filled in the ink's colour up to the knob.
    While it is pulled, the line's real size stands above it."""
    moved = Signal(float)
    WIDE, EDGE = 132, 13

    def __init__(self, bar):
        super().__init__(bar)
        self.bar, self.at, self.colour, self.held = bar, 0.0, "#111827", False
        self.setFixedSize(self.WIDE, 40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self, "setToolTip", msg("Thickness"))
        set_caption(self, "setAccessibleName", msg("Thickness"))

    def knob(self):
        return QPointF(self.EDGE + self.at * (self.width() - 2 * self.EDGE), self.height() / 2)

    def show_value(self, at, colour):
        self.at, self.colour = at, colour
        self.update()

    def pull(self, x):
        self.at = max(0.0, min(1.0, (x - self.EDGE) / (self.width() - 2 * self.EDGE)))
        self.moved.emit(self.at)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.held = True
            self.pull(event.position().x())
        event.accept()

    def mouseMoveEvent(self, event):
        if self.held:
            self.pull(event.position().x())
        event.accept()

    def mouseReleaseEvent(self, event):
        self.held = False
        self.moved.emit(self.at)
        self.update()
        event.accept()

    def wheelEvent(self, event):
        self.pull(self.knob().x() + (4 if event.angleDelta().y() > 0 else -4))
        event.accept()

    def paintEvent(self, _event):
        c, p = self.bar.colours, QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        left, right, middle = self.EDGE - 4, self.width() - self.EDGE + 4, self.height() / 2
        thin, thick = 1.25, 6.5
        wedge = QPainterPath(QPointF(left, middle - thin))
        wedge.lineTo(right - thick, middle - thick)
        wedge.arcTo(QRectF(right - 2 * thick, middle - thick, 2 * thick, 2 * thick), 90, -180)
        wedge.lineTo(left, middle + thin)
        wedge.arcTo(QRectF(left - thin, middle - thin, 2 * thin, 2 * thin), -90, -180)
        wedge.closeSubpath()
        p.fillPath(wedge, QColor("#cdd2d9" if c["light"] else "#43474e"))
        knob = self.knob()
        p.save()
        p.setClipRect(QRectF(0, 0, knob.x(), self.height()))
        p.fillPath(wedge, QColor(self.colour))
        p.restore()
        p.setPen(QPen(QColor(0, 0, 0, 60 if c["light"] else 120), 1))
        p.setBrush(QColor("#ffffff"))
        size = 9.5 if self.held or self.underMouse() else 8.5
        p.drawEllipse(knob, size, size)
        p.setPen(QPen(QColor(0, 0, 0, 45), .8))
        p.setBrush(QColor(self.colour))
        p.drawEllipse(knob, 4, 4)
        p.end()

    enterEvent = leaveEvent = lambda self, event: self.update()


class Sample(QWidget):
    """The real size of the line, above the knob while the thickness is pulled."""

    def __init__(self, board):
        super().__init__(board)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.across, self.colour, self.seen, self.colours = 1.0, "#000000", 1.0, design.LIGHT
        self.hide()

    def tell(self, across, colour, seen, colours, foot):
        """A panel round the dot, its lower edge standing at `foot`."""
        self.across, self.colour, self.seen, self.colours = across, colour, seen, colours
        side = round(max(40, across + 24))
        x = max(4, min(self.parentWidget().width() - side - 4, foot.x() - side / 2))
        self.setGeometry(round(x), round(foot.y() - side), side, side)
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(self.colours["rule"]), 1))
        p.setBrush(QColor(self.colours["panel"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 6, 6)
        middle = QRectF(self.rect()).center()
        ring = self.colour is None
        p.setPen(QPen(QColor(120, 126, 134), 1.2) if ring else Qt.PenStyle.NoPen)
        p.setBrush(QColor(140, 146, 154, 40) if ring else QColor(self.colour))
        p.setOpacity(self.seen)
        p.drawEllipse(middle, self.across / 2, self.across / 2)
        p.end()


class Bar(QWidget):
    def __init__(self, board):
        super().__init__(board)
        self.colours = design.LIGHT
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.line = QHBoxLayout(self)
        self.line.setContentsMargins(6, 3, 6, 3)
        self.line.setSpacing(0)
        self.gaps = []          # the buttons a thin line stands after

    def gap(self):
        self.gaps.append(self.line.itemAt(self.line.count() - 1).widget())
        self.line.addSpacing(13)

    def mousePressEvent(self, event):
        event.accept()          # between two buttons nothing is drawn on the board

    def paintEvent(self, _event):
        c, p = self.colours, QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(c["rule"]), 1))
        p.setBrush(QColor(c["panel"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 6, 6)
        for button in self.gaps:
            if button.isHidden():
                continue
            x = button.geometry().right() + 7.5
            p.drawLine(QPointF(x, 13), QPointF(x, self.height() - 13))
        p.end()


class Board(QWidget):
    closed = Signal()
    slidesAsked = Signal(list)      # the written pages, as slides for the editor

    def __init__(self, parent=None, folder=None, window=False):
        super().__init__(parent)
        self.alone = window
        if window:
            self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
            set_caption(self, "setWindowTitle", msg("Whiteboard"))
        self.setObjectName("whiteboard")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
        self.touch_way = "own"
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.book = Notebook(folder or FOLDER)
        self.tool, self.ink, self.mark, self.size_at = "pen", 0, 0, {name: first for name, (_, _, first) in THICK.items()}
        self.lines = {}             # what is being drawn, by finger, pen or mouse
        self.rubs = {}              # where each eraser was last
        self.kit = Kit()            # the ruler, the protractor and the compass
        self.held = {}              # who moves which of them
        self.over = None            # what the mouse is over: its cursor
        self.hover = None
        self.paper = None
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(SAVE_MS)
        self.rest.timeout.connect(self.save)
        from app.pointer_trail import PointerTrail
        self.trail = PointerTrail(self)
        self.build_bar()
        self.sync()

    # ----- the bar ---------------------------------------------------------------------------------
    def build_bar(self):
        bar = self.bar = Bar(self)

        def key(kind, caption, action, wide=36, checkable=False):
            button = Key(bar, kind, caption, wide)
            button.setCheckable(checkable)
            button.clicked.connect(lambda _checked=False: (action(), self.sync()))
            bar.line.addWidget(button)
            return button

        self.tools = {name: key(icon, caption, lambda name=name: self.take(name), checkable=True) for name, icon, caption in
                      (("pen", "edit", "Pen"), ("highlighter", "marker", "Highlighter"), ("eraser", "eraser", "Eraser"))}
        self.kit_key = key("geometry", "Geometry", self.open_kit, checkable=True)
        bar.gap()
        self.dyes = [key("dye", "Color", lambda n=n: self.dye(n), 30, True) for n in range(6)]
        bar.gap()
        self.thickness = Thickness(bar)
        self.thickness.moved.connect(self.set_thickness)
        bar.line.addWidget(self.thickness)
        self.sample = Sample(self)
        bar.gap()
        self.undo_key = key("undo", "Undo", lambda: self.step(True))
        self.redo_key = key("redo", "Redo", lambda: self.step(False))
        self.clear_key = key("delete", "Clear page", self.clear)
        self.look_key = key("squares", "Paper", self.open_looks)
        bar.gap()
        self.back_key = key("back", "Previous page", lambda: self.turn(-1))
        self.count = Key(bar, "count", "Page", 52)
        self.count.setEnabled(True)
        self.count.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        bar.line.addWidget(self.count)
        self.next_key = key("forward", "Next page", lambda: self.turn(1, True))
        bar.gap()
        self.slides_key = key("slide-plus", "Turn into slides", self.ask_slides)
        self.slides_key.setVisible(self.alone)
        self.close_key = key("close", "Close", self.leave)

    def sync(self):
        """The bar shows what is in hand and what can be done now."""
        page, light = self.book.now, is_light(self.book.now.ground)
        self.bar.colours = design.LIGHT if light else design.DARK
        for name, button in self.tools.items():
            button.setChecked(name == self.tool)
        self.kit_key.setChecked(bool(self.kit.out))
        for number, button in enumerate(self.dyes):
            button.colour = MARKS[number] if self.tool == "highlighter" else INKS[light][number]
            button.setChecked(self.tool != "eraser" and number == (self.mark if self.tool == "highlighter" else self.ink))
        low, high, _ = THICK[self.tool]
        self.thickness.show_value(math.log(self.size_at[self.tool] / low) / math.log(high / low), self.ink_colour()
                                  or ("#6b727b" if light else "#a4aab3"))
        self.undo_key.setEnabled(bool(page.undo))
        self.redo_key.setEnabled(bool(page.redo))
        self.clear_key.setEnabled(bool(page.items))
        self.back_key.setEnabled(self.book.at > 0)
        last = self.book.at == len(self.book) - 1
        self.next_key.kind = "plus" if last else "forward"
        caption = msg("New page" if last else "Next page")
        set_caption(self.next_key, "setToolTip", caption)
        set_caption(self.next_key, "setAccessibleName", caption)
        self.next_key.setEnabled(not last or bool(page.items))      # no pile of empty pages
        self.count.words = f"{self.book.at + 1} / {len(self.book)}"
        self.slides_key.setEnabled(any(self.book.page(n).items for n in range(len(self.book))) if self.alone else False)
        self.over = None
        self.show_cursor(None)
        compass = self.kit.find("compass")
        if compass is not None and compass.colour != self.pencil():
            compass.colour = self.pencil()
            self.show_soon(compass.bounds())
        self.bar.update()
        for button in self.bar.findChildren(Key):
            button.update()
        self.place_bar()

    def ink_colour(self):
        """The colour in hand; none for the eraser."""
        if self.tool == "eraser":
            return None
        return MARKS[self.mark] if self.tool == "highlighter" else INKS[is_light(self.book.now.ground)][self.ink]

    def pencil(self):
        """The colour the compass draws in; with the eraser in hand, the pen's."""
        return self.ink_colour() or INKS[is_light(self.book.now.ground)][self.ink]

    def set_thickness(self, at):
        """Each step along the bar grows the line by the same share, so the thin ones can be told apart too."""
        low, high, _ = THICK[self.tool]
        self.size_at[self.tool] = round(low * (high / low) ** at, 2)
        if not self.thickness.held:
            self.sample.hide()
            return
        look = dressed({"mark": self.tool == "highlighter"}, self.book.now.ground)
        spot = self.thickness.mapTo(self, self.thickness.knob())
        self.sample.tell(self.size_at[self.tool] * self.fit()[0], self.ink_colour(), look["opacity"] / 100, self.bar.colours,
                         QPointF(spot.x(), self.bar.y() - 8))

    def place_bar(self):
        """In the middle at the foot. Where the bar does not fit, what is needed least steps aside, in this order."""
        spare = (*self.dyes[:3:-1], self.thickness, self.redo_key, *self.dyes[3:1:-1], self.look_key, self.back_key, self.count,
                 self.next_key, self.kit_key, self.dyes[1], self.dyes[0], self.clear_key)
        for part in spare:
            part.setVisible(True)
        for part in spare:
            self.bar.line.invalidate()
            if self.bar.line.sizeHint().width() <= self.width() - 8:
                break
            part.setVisible(False)
        size = self.bar.line.sizeHint()
        self.bar.setGeometry(round((self.width() - size.width()) / 2), self.height() - size.height() - 14, size.width(), size.height())

    def take(self, tool):
        self.tool = tool
        self.hover = None
        self.update()

    def dye(self, number):
        if self.tool == "eraser":
            self.tool = "pen"
        if self.tool == "highlighter":
            self.mark = number
        else:
            self.ink = number

    def open_looks(self):
        page = self.book.now

        def fill(menu):
            for name, caption in zip(LINES, ("Plain", "Squared", "Lined")):
                self.choice(menu, caption, page.lines == name, lambda name=name: self.look(lines=name))
            menu.addSeparator()
            for name, caption in zip(GROUNDS, ("White", "Black", "Green")):
                self.choice(menu, caption, page.ground == name, lambda name=name: self.look(ground=name))
        self.pop_up(self.look_key, fill)

    def pop_up(self, button, fill):
        """A menu standing on a button of the bar."""
        from app.widgets.slide_menu import styled_menu
        menu, window = styled_menu(self, 14), self.window()
        fill(menu)
        spot = button.mapToGlobal(button.rect().topLeft())
        spot.setY(spot.y() - menu.sizeHint().height() - 6)
        # The menu takes its greys from its window: here from the board, not from the show under it.
        kept, window._theme_is_light = getattr(window, "_theme_is_light", False), is_light(self.book.now.ground)
        try:
            self.run_menu(menu, spot)
        finally:
            window._theme_is_light = kept
            menu.deleteLater()

    def open_kit(self):
        self.pop_up(self.kit_key, lambda menu: [
            self.choice(menu, caption, self.kit.find(kind) is not None, lambda kind=kind: self.lay(kind))
            for kind, caption in (("ruler", "Ruler"), ("protractor", "Protractor"), ("compass", "Compass"))])

    def lay(self, kind):
        """The ruler, the protractor or the compass onto the board, or away again."""
        thing = self.kit.lay(kind)
        self.held = {who: one for who, one in self.held.items() if one is not thing}
        thing.hands.clear()
        thing.keep_in(self.view())
        self.show_soon(thing.bounds())
        self.sync()

    @staticmethod
    def choice(menu, caption, on, action):
        entry = menu.addAction(str(msg(caption)), action)
        entry.setCheckable(True)
        entry.setChecked(on)

    @staticmethod
    def run_menu(menu, spot):
        menu.exec(spot)

    # ----- pages -------------------------------------------------------------------------------------
    def changed(self):
        self.paper = None
        self.update()
        self.sync()
        self.rest.start()

    def look(self, ground=None, lines=None):
        page = self.book.now
        page.remember()
        if ground is not None:
            page.turn_ground(ground)
        if lines is not None:
            page.lines = lines
        self.changed()

    def step(self, back):
        if not self.busy() and self.book.now.step(back):
            self.changed()

    def clear(self):
        if self.book.now.items and not self.busy():
            self.book.now.remember()
            self.book.now.items = []
            self.changed()

    def turn(self, step, begin=False):
        """Another page; past the last one a new one, when that is what the button says."""
        book = self.book
        target = book.at + step
        if self.busy() or target < 0 or (target >= len(book) and not (begin and book.now.items)):
            return
        self.save()
        if target >= len(book):
            book.add(book.now)
        else:
            book.at = target
        self.paper = None
        self.update()
        self.sync()

    def save(self):
        self.rest.stop()
        if self.busy():
            self.rest.start()
            return
        try:
            self.book.save()
        except OSError:
            self.rest.start()       # a full or locked disk: tried again, the page itself is still here

    def ask_slides(self):
        self.save()
        pages = [self.book.page(number) for number in range(len(self.book))]
        slides = [as_slide(page) for page in pages if page.items]
        if slides:
            self.leave()
            self.slidesAsked.emit(slides)

    def leave(self):
        self.finish_all()
        self.save()
        self.hide()
        self.closed.emit()

    def closeEvent(self, event):
        self.finish_all()
        self.save()
        super().closeEvent(event)
        self.closed.emit()

    # ----- where things lie ----------------------------------------------------------------------------
    def fit(self):
        """How large a slide unit is here, and where the slide's corner lies."""
        scale = max(.01, min(self.width() / WIDE, self.height() / TALL))
        return scale, (self.width() - WIDE * scale) / 2, (self.height() - TALL * scale) / 2

    def view(self):
        """All that is in sight, in slide units."""
        scale, left, top = self.fit()
        return QRectF(-left / scale, -top / scale, self.width() / scale, self.height() / scale)

    def to_board(self, point):
        scale, left, top = self.fit()
        return (point.x() - left) / scale, (point.y() - top) / scale

    def to_screen(self, area):
        scale, left, top = self.fit()
        return QRectF(area.x() * scale + left, area.y() * scale + top, area.width() * scale, area.height() * scale)

    # ----- painting --------------------------------------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.paper = None
        for thing in self.kit.out:
            thing.keep_in(self.view())
        self.place_bar()

    def paint_paper(self, area=None):
        """The ground and the finished ink, all of it or only inside an area (slide units)."""
        ratio = self.devicePixelRatioF()
        size = QSize(math.ceil(self.width() * ratio), math.ceil(self.height() * ratio))
        if self.paper is None or self.paper.size() != size:
            self.paper = QPixmap(size)
            self.paper.setDevicePixelRatio(ratio)
            area = None
        page = self.book.now
        scale, left, top = self.fit()
        whole = self.view()
        p = QPainter(self.paper)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if area is not None:
            p.setClipRect(self.to_screen(area).toAlignedRect())
        p.translate(left, top)
        p.scale(scale, scale)
        paint_ground(p, whole, page.ground, page.lines)
        for item in page.items:
            room = item["thickness"]
            if area is None or QRectF(item["x"], item["y"], item["w"], item["h"]).adjusted(-room, -room, room, room).intersects(area):
                self.paint_item(p, item)
        p.end()

    @staticmethod
    def paint_item(p, item):
        p.setOpacity(item["opacity"] / 100)
        paint_stroke(p, item)
        p.setOpacity(1)

    def paintEvent(self, event):
        if self.paper is None:
            self.paint_paper()
        p = QPainter(self)
        ratio = self.paper.devicePixelRatio()
        for part in event.region():
            area = QRectF(part)
            p.drawPixmap(area, self.paper, QRectF(area.x() * ratio, area.y() * ratio, area.width() * ratio, area.height() * ratio))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale, left, top = self.fit()
        p.translate(left, top)
        p.scale(scale, scale)
        seen = event.rect()
        area = QRectF((seen.x() - left) / scale, (seen.y() - top) / scale, seen.width() / scale, seen.height() / scale)
        for line in self.lines.values():
            look = dressed({"ink": line.ink, "mark": line.mark}, self.book.now.ground)
            p.save()
            p.setOpacity(look["opacity"] / 100)
            if look["tool"] == "highlighter":
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
            p.strokePath(line.path(area), QPen(QColor(look["color"]), line.thickness, Qt.PenStyle.SolidLine,
                                               Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.restore()
        spots = list(self.rubs.values()) or ([self.hover] if self.hover and self.tool == "eraser" else [])
        if spots:
            p.setPen(QPen(QColor(120, 126, 134), 1.2 / scale))
            p.setBrush(QColor(140, 146, 154, 40))
            for spot in spots:
                p.drawEllipse(QPointF(*spot), self.reach(), self.reach())
        if self.kit.out:
            p.resetTransform()
            light = is_light(self.book.now.ground)
            for thing in self.kit.out:
                if thing.bounds().adjusted(-2, -2, 2, 2).intersects(area):
                    thing.paint(p, lambda x, y: QPointF(x * scale + left, y * scale + top), scale, ratio, light)
        p.end()

    # ----- writing ----------------------------------------------------------------------------------------
    def busy(self):
        return bool(self.lines or self.rubs)

    def reach(self):
        return self.size_at["eraser"] / 2

    def begin(self, who, point):
        x, y = self.to_board(point)
        if self.kit.out and self.take_hold(who, x, y):
            return QRectF()
        if self.tool == "eraser":
            if not self.rubs:
                self.before = self.book.now.state()
                self.rubbed = False
            self.rubs[who] = (x, y)
            return self.rub(who, x, y)
        mark = self.tool == "highlighter"
        line = self.lines[who] = Line(x, y, 1.2 / self.fit()[0], self.mark if mark else self.ink, mark,
                                      self.size_at[self.tool])
        return line.reach()

    def finger(self):
        """How near a finger has to come, in slide units."""
        return FINGER / self.fit()[0]

    def take_hold(self, who, x, y):
        """A press on the ruler, the protractor or the compass, or beside an edge. False: it is none of theirs."""
        mark = self.tool == "highlighter"
        look = self.mark if mark else self.ink, mark, self.size_at["pen" if self.tool == "eraser" else self.tool]
        thing, part = self.kit.at(x, y, self.finger())
        if self.tool != "eraser" and part in (None, "body"):
            ruler, edge = self.kit.edge_at(x, y, self.finger())
            if ruler is not None and thing in (None, ruler):
                self.lines[who] = line = EdgeLine(ruler, edge, x, y, *look)
                self.show_soon(line.reach(), ruler.bounds())
                return True
        if thing is None:
            return False
        self.kit.out.remove(thing)
        self.kit.out.append(thing)
        if part == "turn" and thing.kind == "compass":
            if not thing.still:
                thing.colour = self.pencil()
                self.lines[who] = Arc(thing, x, y, *look)
        else:
            thing.grab(who, part, x, y)
            self.held[who] = thing
        self.show_soon(thing.bounds())
        return True

    def move(self, who, points):
        """Follows one finger, pen or the mouse; the area (slide units) that has to be painted."""
        changed = QRectF()
        thing = self.held.get(who) or getattr(self.lines.get(who), "thing", None)
        if thing is not None:
            before = thing.bounds()
            for point in points:
                x, y = self.to_board(point)
                if who in self.held:
                    thing.pull(who, x, y)
                else:
                    self.lines[who].add(x, y)
                    changed = changed.united(self.lines[who].reach())
            if who in self.held:
                thing.keep_in(self.view())
            else:
                self.show_arc(self.lines[who])
            self.show_soon(before, thing.bounds())
            return changed
        for point in points:
            x, y = self.to_board(point)
            if who in self.lines:
                line = self.lines[who]
                line.add(x, y)
                changed = changed.united(line.reach())
            elif who in self.rubs:
                changed = changed.united(self.rub(who, x, y))
        return changed

    def end(self, who):
        thing = self.held.pop(who, None)
        if thing is not None:
            part, x, y = thing.hands[who]
            thing.let_go(who)
            self.show_soon(thing.bounds())
            if part == "close" and thing.part_at(x, y, self.finger()) == "close":
                self.lay(thing.kind)
            return QRectF()
        line = self.lines.pop(who, None)
        page = self.book.now
        if line is not None and hasattr(line, "thing"):
            self.show_arc(line)
            self.show_soon(line.thing.bounds())
            if not line.done():
                self.sync()
                return QRectF()
        if line is not None:
            item = stroke(line.way.points, line.ink, line.mark, line.thickness, page.ground)
            page.remember()
            page.items.append(item)
            room = line.thickness + 2
            area = QRectF(item["x"], item["y"], item["w"], item["h"]).adjusted(-room, -room, room, room)
            if self.paper is not None:
                scale, left, top = self.fit()
                p = QPainter(self.paper)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.translate(left, top)
                p.scale(scale, scale)
                self.paint_item(p, item)
                p.end()
        elif who in self.rubs:
            x, y = self.rubs.pop(who)
            room = self.reach() + 2
            area = QRectF(x - room, y - room, 2 * room, 2 * room)
            if not self.rubs and self.rubbed:
                page.undo.append(self.before)
                page.redo.clear()
        else:
            return QRectF()
        self.rest.start()
        self.sync()
        return area

    def finish_all(self):
        for who in [*self.lines, *self.rubs, *self.held]:
            self.end(who)

    def rub(self, who, x, y):
        """Takes away the ink between the eraser's last place and this one."""
        page, reach, last = self.book.now, self.reach(), self.rubs[who]
        self.rubs[who] = (x, y)
        way = QRectF(QPointF(*last), QPointF(x, y)).normalized().adjusted(-reach, -reach, reach, reach)
        left, touched = [], QRectF()
        for item in page.items:
            room = item["thickness"] / 2
            if QRectF(item["x"], item["y"], item["w"], item["h"]).adjusted(-room, -room, room, room).intersects(way):
                cut = cut_stroke(item, near_segment(last, (x, y), reach + room * .6))
                if cut is not None:
                    touched = way.adjusted(-2 * room - 2, -2 * room - 2, 2 * room + 2, 2 * room + 2).united(touched)
                    left.extend(apart(cut) if cut else ())
                    continue
            left.append(item)
        if not touched.isEmpty():
            page.items = left
            self.rubbed = True
            if self.paper is not None:
                self.paint_paper(touched)
        return way.united(touched).adjusted(-2, -2, 2, 2)

    def show_arc(self, line):
        if isinstance(line, Arc):
            self.show_soon(line.whole())

    def show_soon(self, *areas):
        """Painted with the next picture: a hand sends more moves than the screen can show."""
        for area in areas:
            self.update(self.to_screen(area).toAlignedRect().adjusted(-2, -2, 2, 2))

    def show_cursor(self, spot):
        """Over the ruler and the others a hand, elsewhere what the tool has."""
        thing, part = self.kit.at(*spot, self.finger()) if spot and self.kit.out else (None, None)
        if part == "body" and self.tool != "eraser" and self.kit.edge_at(*spot, self.finger())[0] is thing:
            part = None
        over = part or self.tool
        if over != self.over:
            self.over = over
            self.setCursor({"body": Qt.CursorShape.SizeAllCursor, "eraser": Qt.CursorShape.BlankCursor}.get(
                over, Qt.CursorShape.PointingHandCursor if part else Qt.CursorShape.CrossCursor))
        return thing

    def show_now(self, *areas):
        region = QRegion()
        for area in areas:
            if not area.isEmpty():
                region = region.united(QRegion(self.to_screen(area).toAlignedRect().adjusted(-2, -2, 2, 2)))
        if not region.isEmpty():
            self.repaint(region)

    # ----- mouse ------------------------------------------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and "mouse" not in self.lines and "mouse" not in self.held:
            self.trail.start()
            self.hover = None
            self.show_now(self.begin("mouse", event.position()))
        event.accept()

    mouseDoubleClickEvent = mousePressEvent

    def mouseMoveEvent(self, event):
        if "mouse" in self.lines or "mouse" in self.rubs or "mouse" in self.held:
            self.show_now(self.move("mouse", self.trail.places(event)))
        else:
            spot = self.to_board(event.position())
            thing = self.show_cursor(spot) if self.kit.out else None
            if self.tool == "eraser" and (thing is None or self.hover is not None):
                self.move_ring(spot if thing is None else None)
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            moved = self.move("mouse", [event.position()])
            self.show_now(moved, self.end("mouse"))
        event.accept()

    def move_ring(self, spot):
        room, areas = self.reach() + 2, []
        for one in (self.hover, spot):
            if one is not None:
                areas.append(QRectF(one[0] - room, one[1] - room, 2 * room, 2 * room))
        self.hover = spot
        self.show_now(*areas)

    def leaveEvent(self, event):
        if self.hover is not None:
            self.move_ring(None)
        super().leaveEvent(event)

    def contextMenuEvent(self, event):
        event.accept()          # a long press is still writing

    # ----- fingers and pens -----------------------------------------------------------------------------------
    def event(self, event):
        kind = event.type()
        if kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd):
            return self.touch(event)
        if kind == QEvent.Type.TouchCancel:
            self.finish_all()
            self.update()
            return True
        return super().event(event)

    def touch(self, event):
        points = event.points()
        if event.type() == QEvent.Type.TouchBegin and any(self.bar.geometry().contains(one.position().toPoint()) for one in points):
            event.ignore()      # comes back as a click on the bar
            return False
        areas = []
        for one in points:
            who, state = one.id(), one.state()
            if state == QEventPoint.State.Pressed:
                if not self.bar.geometry().contains(one.position().toPoint()):
                    areas.append(self.begin(who, one.position()))
            elif state == QEventPoint.State.Updated:
                areas.append(self.move(who, [one.position()]))
            elif state == QEventPoint.State.Released:
                areas.append(self.move(who, [one.position()]))
                areas.append(self.end(who))
        self.hover = None
        self.show_now(*areas)
        event.accept()
        return True

    # ----- keys -------------------------------------------------------------------------------------------------
    def keyPressEvent(self, event):
        key, held = event.key(), event.modifiers()
        control, shift = held & Qt.KeyboardModifier.ControlModifier, held & Qt.KeyboardModifier.ShiftModifier
        if key == Qt.Key.Key_Escape:
            self.leave()
        elif control and key == Qt.Key.Key_Z:
            self.step(not shift)
        elif control and key == Qt.Key.Key_Y:
            self.step(False)
        elif self.alone and key in (Qt.Key.Key_PageDown, Qt.Key.Key_Right, Qt.Key.Key_PageUp, Qt.Key.Key_Left):
            self.turn(1 if key in (Qt.Key.Key_PageDown, Qt.Key.Key_Right) else -1)
        else:
            event.ignore()      # the show below knows the rest, a presenter's clicker among them


def open_board(window):
    """The board on its own, full screen."""
    board = getattr(window, "_board", None)
    if board is not None:
        board.raise_()
        board.activateWindow()
        return board
    board = window._board = Board(window, window=True)

    def gone():
        if window._board is board:
            window._board = None
            board.deleteLater()

    board.closed.connect(gone)
    board.slidesAsked.connect(window.board_to_slides)
    screen = window.screen() or QApplication.primaryScreen()
    board.setGeometry(screen.geometry())
    board.showFullScreen()
    board.setFocus()
    return board


class BoardMirror(QWidget):
    """The same board on the audience's screen, drawn there at that screen's own sharpness. It follows whatever
    the board paints; the bar with the tools stays with the presenter."""

    fit, view, to_screen, reach = Board.fit, Board.view, Board.to_screen, Board.reach
    paint_paper, paint_item, paint_all = Board.paint_paper, staticmethod(Board.paint_item), Board.paintEvent

    def __init__(self, host, board):
        super().__init__(host)
        self.board, self.paper, self.seen = board, None, None
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        board.installEventFilter(self)
        host.installEventFilter(self)
        self.setGeometry(host.rect())

    book, lines, rubs = (property(lambda self, name=name: getattr(self.board, name)) for name in ("book", "lines", "rubs"))
    kit, hover, tool = (property(lambda self, name=name: getattr(self.board, name)) for name in ("kit", "hover", "tool"))
    size_at = property(lambda self: self.board.size_at)

    def eventFilter(self, watched, event):
        kind = event.type()
        if watched is self.board and kind == QEvent.Type.Paint and self.isVisible():
            self.follow(QRectF(event.region().boundingRect()))
        elif watched is not self.board and kind == QEvent.Type.Resize:
            self.setGeometry(watched.rect())
        return False

    def follow(self, painted):
        """The board painted this part of itself: the same part here."""
        scale, left, top = self.board.fit()
        area = QRectF((painted.x() - left) / scale, (painted.y() - top) / scale, painted.width() / scale, painted.height() / scale)
        page = self.book.now
        now = (page, page.ground, page.lines, list(map(id, page.items)))
        if self.seen is None or self.seen[0] is not page or self.seen[1:3] != now[1:3]:
            self.paper = None
            self.update()
        else:
            if self.paper is not None and (self.seen[3] != now[3] or not self.lines):
                self.paint_paper(area)
            self.update(self.to_screen(area).toAlignedRect().adjusted(-2, -2, 2, 2))
        self.seen = now

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.paper = None

    def paintEvent(self, event):
        self.paint_all(event)
