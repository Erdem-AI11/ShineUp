"""The open presentations, as a short row of keys standing on the bar at the window's foot.

Outside the editor the tabs leave the top line (so the search there never moves): each open presentation
is a small key over the bar, with its first slide, its name and, while pointed at, a close mark. When there
are more than fit, the last key says "+N" and opens a menu of the rest. Clicking one opens it in the editor.
"""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QSizePolicy, QSpacerItem, QWidget

from app.core import msg, presentation_menu
from app.widgets.tool_dock import FLARE, SINK, ToolDock

KEY_HEIGHT, THUMB, GAP, SHADE = 36, QSize(40, 23), 8, 3
NAME_WIDTH = 150


def _light(widget):
    return bool(getattr(widget.window(), "_theme_is_light", True))


def _font(size, strong=False):
    from app import design
    return design.face(size, strong)


class OpenKey(QAbstractButton):
    """One open presentation: picture, name, and a close mark while pointed at."""
    touch_way = "pass"                   # see app.touch
    closeRequested = Signal()

    def __init__(self, title, picture, more=0):
        super().__init__()
        self.title, self.picture, self.more = title, picture, more
        self.setText(title)
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._over_close = False
        self.setFixedSize(self.sizeHint())

    def sizeHint(self):
        if self.more:
            text = QFontMetrics(_font(13, True)).horizontalAdvance(f"+{self.more}")
            return QSize(text + 30, KEY_HEIGHT + SHADE)
        name = min(NAME_WIDTH, QFontMetrics(_font(13, True)).horizontalAdvance(self.title))
        return QSize(6 + THUMB.width() + 9 + name + 2 + 34, KEY_HEIGHT + SHADE)     # 2: rounding room

    def close_rect(self):
        return QRectF(self.width() - 28, (KEY_HEIGHT - 20) / 2, 20, 20)

    def mouseMoveEvent(self, event):
        over = not self.more and self.close_rect().contains(event.position())
        if over != self._over_close:
            self._over_close = over
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._over_close = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.more and self.close_rect().contains(event.position()):
            self.setDown(False)
            self.closeRequested.emit()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event):
        from app.widgets.home_list import draw_cover
        from app.widgets.live_keys import paint_key
        from app import design
        light = _light(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        state = "down" if self.isDown() else ("over" if self.underMouse() or self.hasFocus() else "rest")
        from app.identity import look
        trial = look(light)
        if trial:
            self.paint_trial(p, trial, state)
            return
        face = paint_key(p, QRectF(0, 0, self.width(), KEY_HEIGHT + SHADE), light, state, False, 11)
        sink = 0
        ink = QColor("#1f2328" if light else "#eceef2")
        if self.more:
            p.setFont(_font(13, True))
            p.setPen(ink)
            p.drawText(QRectF(face).translated(0, sink), Qt.AlignmentFlag.AlignCenter, f"+{self.more}")
            return
        thumb = QRectF(6, (KEY_HEIGHT - THUMB.height()) / 2 + sink, THUMB.width(), THUMB.height())
        draw_cover(p, thumb, self.picture, design.LIGHT if light else design.DARK, corner=5)
        p.setFont(_font(13, True))
        p.setPen(ink)
        left = thumb.right() + 9
        room = self.width() - left - 34
        name = QFontMetrics(p.font()).elidedText(self.title, Qt.TextElideMode.ElideRight, int(room))
        p.drawText(QRectF(left, sink, room, KEY_HEIGHT), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        if self.underMouse() or self.hasFocus():
            box = self.close_rect().translated(0, sink)
            if self._over_close:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(214, 58, 53, 34) if light else QColor(255, 110, 100, 40))
                p.drawEllipse(box)
            p.setPen(QPen(QColor("#d23a35" if self._over_close else ("#69707a" if light else "#a2a8b2")), 1.6,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            c, r = box.center(), 4
            p.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
            p.drawLine(QPointF(c.x() + r, c.y() - r), QPointF(c.x() - r, c.y() + r))


    def paint_trial(self, p, trial, state):
        """In a trial identity an open presentation is a sheet laid on the bar, not a raised key.
        Print: a paper slip, its top edge turning signal orange when pointed at, like an index tab.
        Instrument: a flat cell drawn round in a 1 px rule, the accent filling a thin strip at its foot."""
        from app.widgets.home_list import draw_cover
        from app.identity import text_font
        from app import design
        ink, muted, rule, accent = (QColor(trial[k]) for k in ("ink", "muted", "rule", "accent"))
        live = state != "rest"
        box = QRectF(.5, 1.5, self.width() - 1, KEY_HEIGHT - 2)
        p.setPen(QPen(rule, 1))
        p.setBrush(QColor(trial["sheet"]))
        if trial["direction"] == "A":
            p.drawRoundedRect(box, 3, 3)
            if live:
                p.fillRect(QRectF(box.left() + 3, box.top(), box.width() - 6, 2.5), accent)
        else:
            p.drawRect(box)
            if live:
                p.fillRect(QRectF(box.left() + .5, box.bottom() - 2, box.width() - 1, 2), accent)
        if self.more:
            p.setFont(text_font(13, QFont.Weight.DemiBold))
            p.setPen(ink)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, f"+{self.more}")
            return
        thumb = QRectF(7, (KEY_HEIGHT - THUMB.height()) / 2, THUMB.width(), THUMB.height())
        draw_cover(p, thumb, self.picture, design.LIGHT if trial["light"] else design.DARK,
                   corner=2 if trial["direction"] == "A" else 0)
        p.setFont(text_font(13, QFont.Weight.DemiBold if trial["direction"] == "A" else QFont.Weight.Medium))
        p.setPen(ink)
        left = thumb.right() + 9
        room = self.width() - left - 34
        name = QFontMetrics(p.font()).elidedText(self.title, Qt.TextElideMode.ElideRight, int(room))
        p.drawText(QRectF(left, 0, room, KEY_HEIGHT), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        if live:
            c, r = self.close_rect().center(), 4
            p.setPen(QPen(accent if self._over_close else muted, 1.4, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.FlatCap if trial["direction"] == "B" else Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
            p.drawLine(QPointF(c.x() + r, c.y() - r), QPointF(c.x() - r, c.y() + r))


class OpenDock(ToolDock):
    """The row of open presentations, standing on the bar as the editor's insert bar does: the bar's colour,
    round at the top, curving out into the bar at its foot. Half the keys stand left of the logo, half right.
    `window` gives the tabs, the bar and the commands."""
    HUB = 2 * 108       # the room kept free over the logo's swelling: its sides stand clear of it

    def __init__(self, window, parent):
        super().__init__(parent)
        self.setObjectName("openDock")
        # The window's sheet would give this row a ground of its own, which showed as a dark sliver in the
        # curves at its foot: only what paintEvent draws belongs to it.
        self.setStyleSheet("QWidget#openDock {background: transparent;}")
        self.window_ = window
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(*ToolDock.margins())
        self.row.setSpacing(GAP)
        self.hub = None
        self._covers = {}
        self._shown = None
        self.hide()

    def entries(self):
        """(tab index, title, picture) of each open presentation, in the tabs' order."""
        from app.widgets.home_list import read_cover
        tabs = self.window_.workspace_tabs
        found = []
        for index in range(tabs.count()):
            key = tabs.tabData(index)
            if key == "__home__" or not tabs.isTabVisible(index):
                continue
            title = tabs.tabText(index).replace("&&", "&").strip() or str(msg("Untitled presentation"))
            picture = None
            folder = Path(str(key)) if isinstance(key, str) else None
            if folder is not None and (folder / "project.json").is_file():
                try:
                    stamp = (folder / "project.json").stat().st_mtime_ns
                    if self._covers.get(folder, (None,))[0] != stamp:
                        manifest = self.window_._project_manifest(folder)
                        first = next((folder / "slides" / name for name in manifest.get("slides", [])[:1]), None)
                        cover = read_cover(first, QSize(THUMB.width() * 3, THUMB.height() * 3)) if first else None
                        if cover is None or cover.isNull():
                            cover = self.window_.launch_thumbnail(folder, manifest)
                        self._covers[folder] = stamp, cover
                    picture = self._covers[folder][1]
                except (OSError, ValueError, TypeError, AttributeError):
                    picture = None
            found.append((index, title, picture))
        return found

    def refresh(self, wanted):
        """Show (or hide) the row; `wanted`: whether the current page takes it."""
        entries = self.entries() if wanted else []
        signature = tuple((i, t, id(p)) for i, t, p in entries), _light(self), self.parentWidget().width()
        if signature == self._shown and self.isVisible() == bool(entries):
            self.place()
            return
        self._shown = signature
        while self.row.count():
            item = self.row.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.hub = None
        if not entries:
            self.hide()
            return
        # Each side of the logo has half the room: the first fill the left side, the next the right one; what
        # does not fit waits behind a "+N" key at the right end.
        side = self.parentWidget().width() / 2 - self.HUB / 2 - (FLARE + 8) - 24
        sides, used, more = ([], []), [0, 0], None
        for position, (index, title, picture) in enumerate(entries):
            key = OpenKey(title, picture)
            rest = len(entries) - position - 1
            spare = OpenKey("", None, more=rest).width() + GAP if rest else 0
            placed = False
            for half in (0, 1):
                if half == 0 and sides[1]:
                    continue                          # the left side is closed once the right one has begun
                reserve = spare if half == 1 else 0
                if used[half] + key.width() + reserve <= side or not (sides[0] or sides[1]):
                    sides[half].append(key)
                    used[half] += key.width() + GAP
                    placed = True
                    break
            if not placed:
                key.deleteLater()
                more = OpenKey("", None, more=len(entries) - position)
                more.clicked.connect(lambda checked=False, button=more, start=position: self.show_rest(button, start))
                break
            key.clicked.connect(lambda checked=False, i=index: self.open_tab(i))
            key.closeRequested.connect(lambda i=index: self.window_.close_workspace_tab(i))
        # Even out the two sides (the order stays: the last of the left ones becomes the first of the right).
        def wide(keys):
            return sum(k.width() for k in keys) + GAP * len(keys)
        while len(sides[0]) > len(sides[1]) + 1 and \
                wide(sides[1]) + sides[0][-1].width() + GAP + (more.width() + GAP if more else 0) <= side:
            sides[1].insert(0, sides[0].pop())
        left, right = sides[0], sides[1] + ([more] if more is not None else [])
        for key in left:
            self.row.addWidget(key)
        self.hub = QSpacerItem(self.HUB, 1, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)
        self.row.addItem(self.hub)                # kept free over the logo; the row is placed by it
        for key in right:
            self.row.addWidget(key)
        self.adjustSize()
        self.show()
        self.place()

    def show_rest(self, button, start):
        from app.widgets.nav_bar import popup_above
        menu = presentation_menu(button)
        menu.aboutToHide.connect(menu.deleteLater)
        for index, title, _picture in self.entries()[start:]:
            menu.addAction(title).triggered.connect(lambda checked=False, i=index: self.open_tab(i))
        popup_above(button, menu)

    def open_tab(self, index):
        self.window_.workspace_tabs.setCurrentIndex(index)

    def place(self):
        from PySide6.QtCore import QPoint
        from app.widgets.bar_colour import bar_colours
        bar, host = self.window_.nav_bar, self.parentWidget()
        if host is None or not self.isVisible():
            return
        self.row.invalidate()
        size = self.row.sizeHint()
        if not bar.isVisible():
            self.attached = None
            self.setGeometry(round((host.width() - size.width()) / 2), host.height() - size.height() - 10,
                             size.width(), size.height())
            self.raise_()
            return
        colours = bar_colours(bar)
        bar_top = bar.mapTo(host, QPoint(0, 0)).y()
        floor = bar.mapTo(host, QPoint(0, bar.HUMP)).y() + SINK
        top = floor - size.height()

        def colour_at(y):
            share = (y - bar_top) / max(1, bar.HUMP + bar.BODY)
            one, two = QColor(colours["top"]), QColor(colours["foot"])
            return QColor(*(max(0, min(255, round(a + (b - a) * share))) for a, b in zip(one.getRgb()[:3], two.getRgb()[:3])))
        self.attached = dict(colours, start=colour_at(top), below=colour_at(floor + 1))
        self.resize(size)
        self.row.activate()
        middle = self.hub.geometry().center().x() if self.hub is not None else size.width() / 2
        x = round(host.width() / 2 - middle)
        x = max(0, min(x, host.width() - size.width()))
        self.setGeometry(x, top, size.width(), size.height())
        self.stackUnder(bar)
        bar.update()
        self.update()

    def event(self, event):
        from PySide6.QtCore import QEvent, QTimer
        if event.type() == QEvent.Type.LayoutRequest:
            QTimer.singleShot(0, self.place)        # its keys changed: its size follows
        return super().event(event)

    def room(self):
        """How far it reaches up into the page, so pages can leave that free at their foot."""
        if not self.isVisible():
            return 0
        bar = self.window_.nav_bar
        return max(0, self.height() - SINK - (bar.HUMP if bar.isVisible() else -10)) + 6
