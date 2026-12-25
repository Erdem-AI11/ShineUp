"""The insert bar under the slide, and the small one with the slide's place and the zoom.

Both stand on the big bar under every page, as if they grew out of it: same colour, round at the top,
curving out into the bar at their feet. They rise from behind it when the editor comes forward. Where
the big bar is hidden they float at the foot of the editor as plain rounded bars."""
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, \
    QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QRegion
from PySide6.QtWidgets import QFrame

SHADOW = 0
LIFT = 0
RADIUS = 14       # the round top corners
FLARE = 12        # the curve out into the big bar at the foot, each side
SINK = 2          # how far the foot reaches under the big bar, so no seam shows


class ToolDock(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("designerToolDock")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.surface = QColor("#1f2024")
        self.edge = QColor("#34363c")
        self.highlight = QColor(255, 255, 255, 18)
        self.shadow = 120
        self.attached = None          # the big bar's colours while standing on it, else None
        self.recolour = None          # called when the big bar's colours change under it

    def set_colors(self, surface, edge, light):
        self.surface = QColor(surface)
        self.edge = QColor(edge)
        self.highlight = QColor(255, 255, 255, 150 if light else 20)
        self.shadow = 34 if light else 130
        self.update()

    def surface_rect(self):
        return QRectF(self.rect()).adjusted(FLARE, 0, -FLARE, 0)

    @staticmethod
    def margins():
        """Layout margins that keep the tools on the surface."""
        return FLARE + 8, 6, FLARE + 8, 6 + SINK

    def outline(self):
        w, h, r, f = self.width(), self.height(), RADIUS, FLARE
        path = QPainterPath()
        if self.attached is None:
            path.addRoundedRect(QRectF(f, 0, w - 2 * f, h), r, r)
            return path
        path.moveTo(0, h)
        path.quadTo(f, h, f, h - f)
        path.lineTo(f, r)
        path.arcTo(QRectF(f, 0, 2 * r, 2 * r), 180, -90)
        path.lineTo(w - f - r, 0)
        path.arcTo(QRectF(w - f - 2 * r, 0, 2 * r, 2 * r), 90, -90)
        path.lineTo(w - f, h - f)
        path.quadTo(w - f, h, w, h)
        path.closeSubpath()
        return path

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        from app.identity import look
        trial = look(bool(getattr(self.window(), "_theme_is_light", False)))
        if trial and self.attached is None:
            # Shine Up's look: a flat sheet on a hairline.
            from PySide6.QtGui import QPen
            ratio = self.devicePixelRatioF() or 1.0
            width = max(1, round(ratio)) / ratio
            painter.setPen(QPen(QColor(trial["rule"]), width))
            painter.setBrush(QColor(trial["sheet"]))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(FLARE + width / 2, width / 2, -FLARE - width / 2, -width / 2),
                                    trial["radius"], trial["radius"])
            painter.end()
            return
        if self.attached is None:
            # Floating: the same frosted glass as the side panels, its edge brightest along the top.
            light = self.highlight.alpha() > 60
            fill = QLinearGradient(0, 0, 0, self.height())
            if light:
                fill.setColorAt(0, QColor(255, 255, 255, 236))
                fill.setColorAt(1, QColor(250, 252, 254, 214))
            else:
                fill.setColorAt(0, QColor(26, 29, 36, 236))
                fill.setColorAt(1, QColor(16, 18, 23, 228))
            outline = self.outline()
            painter.fillPath(outline, fill)
            edge = QLinearGradient(0, 0, 0, self.height())
            edge.setColorAt(0, QColor(255, 255, 255, 255) if light else QColor(255, 255, 255, 44))
            edge.setColorAt(.3, QColor(206, 214, 224, 190) if light else QColor(255, 255, 255, 16))
            edge.setColorAt(1, QColor(206, 214, 224, 150) if light else QColor(255, 255, 255, 12))
            from PySide6.QtGui import QPen
            ratio = self.devicePixelRatioF() or 1.0
            width = max(1, round(ratio)) / ratio
            painter.setPen(QPen(edge, width))
            painter.drawPath(outline.translated(0, 0))
        else:
            from app.widgets.bar_colour import bar_colours
            colours = bar_colours(self)
            if (colours["ink"], colours["top"]) != (self.attached.get("ink"), self.attached.get("top")) and self.recolour:
                QTimer.singleShot(0, self.recolour)
            top, below = self.attached.get("start", self.attached["top"]), self.attached["below"]
            # The big bar runs from its top colour to its foot colour; the bar's own top edge has already
            # gone part of the way, so this one ends there and the two meet without a line.
            fill = QLinearGradient(0, 0, 0, self.height())
            fill.setColorAt(0, QColor(top))
            fill.setColorAt(1, below)
            painter.fillPath(self.outline(), fill)
            # Its top edge catches the light, as the bar's does.
            rim = QColor(colours.get("rim", QColor(255, 255, 255, 40)))
            gone = QColor(rim)
            gone.setAlpha(0)
            edge = QLinearGradient(0, 0, 0, self.height())
            edge.setColorAt(0, rim)
            edge.setColorAt(min(.99, 12 / max(1, self.height())), gone)
            edge.setColorAt(1, gone)
            from PySide6.QtGui import QPen
            painter.setPen(QPen(edge, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(self.outline().translated(0, .5))
        painter.end()


class DockLift(QObject):
    """Keeps the docks standing on the big bar while the editor shows, and lifts them in."""

    DURATION = 170

    def __init__(self, window, page, column, room, pieces):
        """pieces: (dock, "centre" | "left" | "right") pairs. room: an empty widget at the foot of the editor's
        middle column that is kept as tall as the docks reach into the page."""
        super().__init__(page)
        self.window, self.page, self.column, self.room, self.pieces = window, page, column, room, pieces
        self.shell = window.centralWidget()
        self.rise = 1.0
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(self.DURATION)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self._risen)
        self.restyle = None
        for dock, _side in pieces:
            dock.setParent(self.shell)
            dock.installEventFilter(self)
        for watched in (self.shell, window.nav_bar, page, column):
            watched.installEventFilter(self)
        window.pages.currentChanged.connect(lambda _index: self.arrive())
        self.was_here = False
        QTimer.singleShot(0, self.place)

    def here(self):
        view = getattr(self.window, "all_text_view", None)       # it covers the slide these are for
        return self.window.pages.currentWidget() is self.page and self.page.isVisible() and not (view and view.active)

    def arrive(self):
        here = self.here()
        if here and not self.was_here:
            self.rise = 0.0
            self.animation.stop()
            self.animation.start()
        self.was_here = here
        self.place()

    def _risen(self, value):
        self.rise = float(value)
        self.place()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show, QEvent.Type.Hide,
                            QEvent.Type.LayoutRequest):
            if watched in (self.page,) and event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
                QTimer.singleShot(0, self.arrive)
            else:
                QTimer.singleShot(0, self.place)
        return False

    def place(self):
        bar, shell = self.window.nav_bar, self.shell
        if not self.here():
            for dock, _side in self.pieces:
                dock.hide()
            self.was_here = False
            return
        standing = bar.isVisible() and not getattr(bar, "top", False)     # a masthead is not a floor
        colours = None
        if standing:
            from app.widgets.bar_colour import bar_colours, blend
            colours = bar_colours(bar)
            share = bar.HUMP / max(1, bar.HUMP + bar.BODY)
            colours = dict(colours, below=blend(colours["top"], colours["foot"], share))
        page_bottom = self.page.mapTo(shell, QPoint(0, self.page.height())).y()
        floor = bar.mapTo(shell, QPoint(0, bar.HUMP)).y() + SINK if standing else page_bottom - 8
        column = QRect(self.column.mapTo(shell, QPoint(0, 0)), self.column.size())
        # Where each would stand: the insert bar with its gap over the logo, the small one at the right.
        spots, taken = [], None
        for dock, side in self.pieces:
            hub = getattr(dock, "hub", None)
            if hub is not None:
                # Wide enough that the buttons beside it stay clear of the bar's swelling: where it rises
                # over their lower corners it cut their hover plates at a slant.
                width = (128 if standing else 0)
                if hub.sizeHint().width() != width:
                    hub.changeSize(width, 0)
                    dock.layout().invalidate()
            width = dock.sizeHint().width()
            height = dock.maximumHeight() if dock.maximumHeight() < 4000 else dock.sizeHint().height()
            if side == "centre":
                if standing and hub is not None:
                    dock.resize(width, height)
                    dock.layout().activate()
                    x = shell.width() // 2 - hub.geometry().center().x()
                else:
                    x = column.center().x() - width // 2
                x = max(column.left() - FLARE, min(x, column.right() + FLARE - width))
                taken = QRect(x, floor - height, width, height)
                spots.append((dock, QRect(x, floor - height, width, height), standing))
            else:
                right = side == "right"
                x = column.right() + FLARE - width if right else column.left() - FLARE
                rect = QRect(x, floor - height, width, height)
                on_bar = standing
                clash = taken is not None and (rect.left() + FLARE < taken.right() - FLARE + 8 if right
                                               else rect.right() - FLARE > taken.left() + FLARE - 8)
                if clash:
                    # No room beside the insert bar: it waits above it, at its own side, on its own.
                    rect.moveBottom(taken.top() - 8)
                    on_bar = False
                spots.append((dock, rect, on_bar))
        changed = False
        bar_top = bar.mapTo(shell, QPoint(0, 0)).y()

        def colour_at(y):
            """The big bar's own top-to-foot colour run, carried on above it: where the dock and the bar's
            swelling overlap they are the same colour, so no outline of the swelling shows."""
            share = (y - bar_top) / max(1, bar.HUMP + bar.BODY)
            one, two = QColor(colours["top"]), QColor(colours["foot"])
            return QColor(*(max(0, min(255, round(a + (b - a) * share)))
                            for a, b in zip(one.getRgb()[:3], two.getRgb()[:3])))
        for dock, rect, on_bar in spots:
            wanted = dict(colours, start=colour_at(rect.top()), below=colour_at(rect.bottom() + 1)) if on_bar else None
            old = dock.attached
            dock.attached = wanted
            changed |= (old is None) != (wanted is None) or (old or {}).get("ink") != (wanted or {}).get("ink")
            if (old or {}).get("start") != (wanted or {}).get("start") or (old or {}).get("top") != (wanted or {}).get("top"):
                dock.update()
        if changed and self.restyle:
            self.restyle()
        highest = floor
        for dock, rect, on_bar in spots:
            highest = min(highest, rect.top())
            if on_bar:
                hidden = floor
            else:
                hidden = page_bottom + 8 if not standing else rect.top() + 24
            y = round(hidden + (rect.top() - hidden) * self.rise)
            dock.setGeometry(rect.left(), y, rect.width(), rect.height())
            if on_bar:
                # Nothing of it shows under the big bar's top edge while it rises.
                dock.setMask(QRegion(0, 0, rect.width(), max(1, floor - y)))
                dock.stackUnder(bar)
            else:
                dock.clearMask()
                dock.raise_()
            dock.show()
            dock.update()
        # The page keeps room for what reaches into it.
        need = max(0, page_bottom - 8 - highest + 6)
        if self.room.height() != need:
            self.room.setFixedHeight(need)
        # A floating side panel stops short of the insert bar where the bar reaches under it (a narrow window).
        from app.widgets.common import FrostedSidebar
        for panel in self.page.findChildren(FrostedSidebar):
            foot = 0
            if taken is not None and panel.isVisible():
                spot = QRect(panel.mapTo(shell, QPoint(0, 0)), panel.size())
                if spot.right() > taken.left() + FLARE and spot.left() < taken.right() - FLARE:
                    foot = max(0, min(spot.height() - 120, spot.bottom() - taken.top() + 10))
            panel.set_foot(foot)


def glyph_icon(kind, colour, side=16):
    """Small crisp symbols for the slide's place and the zoom: back, forward, minus, plus."""
    from PySide6.QtGui import QIcon, QPen, QPixmap
    from PySide6.QtWidgets import QApplication
    ratio = max(1.0, QApplication.primaryScreen().devicePixelRatio() if QApplication.primaryScreen() else 1.0)
    pixmap = QPixmap(round(side * ratio * 2), round(side * ratio * 2))
    pixmap.setDevicePixelRatio(ratio * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(colour), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin))
    m = side / 2
    if kind == "back":
        painter.drawPolyline([QPointF(m + 2, m - 4.5), QPointF(m - 2.5, m), QPointF(m + 2, m + 4.5)])
    elif kind == "forward":
        painter.drawPolyline([QPointF(m - 2, m - 4.5), QPointF(m + 2.5, m), QPointF(m - 2, m + 4.5)])
    else:
        painter.drawLine(QPointF(m - 4.5, m), QPointF(m + 4.5, m))
        if kind == "plus":
            painter.drawLine(QPointF(m, m - 4.5), QPointF(m, m + 4.5))
    painter.end()
    return QIcon(pixmap)
