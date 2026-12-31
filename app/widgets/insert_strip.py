"""The insert bar: one strip along the editor's whole foot, chosen by the owner out of five drawings.

The slide's place stands at its left end and the zoom at its right; between them every tool that puts something on
the slide, its name always under its picture. In a narrow window the last tools go under "More"."""
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QToolButton, QWidget

from app import design
from app.core import msg, presentation_menu, set_caption

HEIGHT, PLATE = 72, 60            # the strip, and a tool on it
LETTERS, LINE = 11, 13            # the names: their size, and from one line to the next
LEAST, ROOM = 48, 10              # the narrowest tool, and the room a name has beside it
WRAP = 50                         # a longer name of several words goes on two lines
GAP = 17                          # between two groups, a hairline in its middle


def faint(colour, share):
    colour = QColor(colour)
    colour.setAlphaF(share)
    return colour


class InsertTool(QToolButton):
    """A tool: its picture, and its whole name under it on one line or two."""

    def __init__(self, strip):
        super().__init__(strip)
        self.setObjectName("insertButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setIconSize(QSize(22, 22))
        self.lines = [""]

    def setText(self, words):
        super().setText(words)
        measure = QFontMetricsF(design.face(LETTERS)).horizontalAdvance
        parts = self.text().split()
        self.lines = [" ".join(parts)]
        if len(parts) > 1 and measure(self.lines[0]) > WRAP:
            self.lines = min(([" ".join(parts[:n]), " ".join(parts[n:])] for n in range(1, len(parts))),
                             key=lambda pair: max(map(measure, pair)))
        self.setFixedSize(max(LEAST, round(max(map(measure, self.lines)) + .5) + ROOM), PLATE)
        self.update()
        self.parentWidget().arrange_soon()

    def picture(self, p, spot, _ink):
        self.icon().paint(p, spot)

    def paintEvent(self, _event):
        c = design.tokens(self)
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        menu = self.menu()
        lit = self.isDown() or self.isChecked() or (menu is not None and menu.isVisible() and not self.isHidden())
        plate = QRectF(self.rect()).adjusted(1, 0, -1, 0)
        if self.isEnabled() and (lit or self.underMouse()):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(design.shade(QColor(c["field"]), QColor(c["ink"]), .08) if lit else QColor(c["field"]))
            p.drawRoundedRect(plate, 3, 3)
        if self.hasFocus():
            p.setPen(QPen(QColor(c["accent"]), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(plate.adjusted(.75, .75, -.75, -.75), 3, 3)
        if not self.isEnabled():
            p.setOpacity(.4)
        self.picture(p, QRectF(self.width() / 2 - 11, 6, 22, 22).toRect(), QColor(c["ink"]))
        p.setFont(design.face(LETTERS))
        p.setPen(QColor(c["ink"]))
        for n, words in enumerate(self.lines):
            p.drawText(QRectF(-20, 31 + n * LINE, self.width() + 40, 18), Qt.AlignmentFlag.AlignCenter, words)
        p.end()


class MoreTool(InsertTool):
    def picture(self, p, spot, ink):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        middle = QRectF(spot).center()
        for step in (-6, 0, 6):
            p.drawEllipse(middle + QPointF(step, 0), 1.7, 1.7)


class InsertStrip(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("insertStrip")
        self.setFixedHeight(HEIGHT)
        self.groups = [[]]
        self.rules = []                          # where the hairlines between the groups stand
        self.folded = []                         # the tools that wait under "More" now
        self.heard = []                          # the tools' own menus whose closing is listened to
        self.waiting = QTimer(self, singleShot=True, interval=0)
        self.waiting.timeout.connect(self.arrange)
        self.ends = []
        for _side in range(2):
            end = QWidget(self)
            row = QHBoxLayout(end)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(2)
            end.installEventFilter(self)
            self.ends.append(end)
        self.place, self.zoom = self.ends
        self.more = MoreTool(self)
        set_caption(self.more, "setText", msg("More"))
        set_caption(self.more, "setAccessibleName", msg("More"))
        self.list = presentation_menu(self.more)
        self.list.aboutToShow.connect(self.fill)
        self.more.setMenu(self.list)
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

    # ----- the tools -----------------------------------------------------------------------------
    def add(self):
        tool = InsertTool(self)
        self.groups[-1].append(tool)
        return tool

    def new_group(self):
        self.groups.append([])

    def arrange_soon(self):
        if hasattr(self, "more"):
            self.waiting.start()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.LayoutRequest:        # the slide's number grew, or another language
            self.arrange_soon()
        return False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        """The tools in the middle, as many as fit between the two ends; the last ones under "More"."""
        self.waiting.stop()
        for end in self.ends:
            end.adjustSize()
        middle = self.height() / 2
        self.place.move(12, round(middle - self.place.height() / 2))
        self.zoom.move(self.width() - 12 - self.zoom.width(), round(middle - self.zoom.height() / 2))
        left, right = self.place.geometry().right() + 12, self.zoom.x() - 12
        row = [(number, tool) for number, group in enumerate(self.groups) for tool in group]

        def wide():
            return (sum(tool.width() for _, tool in row) + GAP * max(0, len({number for number, _ in row}) - 1)
                    + (self.more.width() if self.folded else 0))
        self.folded = []
        while row and wide() > right - left:
            self.folded.insert(0, row.pop()[1])
        # In the window's own middle, or as near to it as the ends allow.
        x = round(max(left, min((self.width() - wide()) / 2, right - wide())))
        top, last, self.rules = (self.height() - PLATE) // 2, None, []
        for number, tool in row:
            if last not in (None, number):
                self.rules.append(x + GAP // 2)
                x += GAP
            last = number
            tool.move(x, top)
            tool.show()
            x += tool.width()
        for tool in self.folded:
            tool.hide()
            tool.move(x, top)                    # what opens beside a tool opens beside "More" then
        self.more.move(x, top)
        self.more.setVisible(bool(self.folded))
        self.update()

    # ----- what waits under "More" ---------------------------------------------------------------
    def fill(self):
        self.list.clear()
        for tool in self.folded:
            action = self.list.addAction(tool.icon(), tool.text())
            action.setEnabled(tool.isEnabled())
            menu = tool.menu()
            if menu is None:
                action.triggered.connect(lambda _=False, tool=tool: tool.click())
            else:
                action.setMenu(menu)
                if menu not in self.heard:
                    self.heard.append(menu)
                    menu.aboutToHide.connect(self.chosen)

    def chosen(self):
        """A tool's own menu closed: the list it came out of goes too, unless the pointer is back on it."""
        QTimer.singleShot(0, self, self.close_list)

    def close_list(self):
        if (self.list.isVisible() and not self.list.geometry().contains(QCursor.pos())
                and QApplication.activePopupWidget() is self.list):
            self.list.close()

    # ----- drawing -------------------------------------------------------------------------------
    def paintEvent(self, _event):
        c = design.tokens(self)
        ratio = self.devicePixelRatioF() or 1.0
        hair = max(1, round(ratio)) / ratio
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(c["panel"]))
        p.fillRect(QRectF(0, 0, self.width(), hair), QColor(c["rule"]))
        for x in self.rules:
            p.fillRect(QRectF(x, (self.height() - 36) / 2, hair, 36), QColor(c["rule"]))
        p.end()
