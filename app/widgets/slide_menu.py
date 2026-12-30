"""The menu a right click on an empty part of the slide opens: a row of things to add at the top, then
the slide's own look and the slide itself, every entry with its symbol, on a soft rounded panel."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QMenu, QToolButton, QWidget, QWidgetAction

from app.core import msg, set_caption
from app.widgets.menu_symbols import draw_symbol, dress


def menu_colours(widget, light=None):
    """The greys of the widget's window, or of `light` when the menu stands on something with a look of its own."""
    if light is None:
        light = getattr(widget.window(), "_theme_is_light", False)
    if light:
        return dict(light=True, surface="#ffffff", ink="#2c3036", muted="#7a8088", edge="#e1e4e8",
                    hover="#eef0f3", accent="#ea3d14", tile="#f5f6f8")
    return dict(light=False, surface="#1f2125", ink="#e6e9ee", muted="#8d939b", edge="#33363c",
                hover="#2c2f35", accent="#f7957c", tile="#26292e")


def styled_menu(parent, size=13, light=None):
    """The app's menu: near-square corners, the panels' greys and a plain grey under the pointed row. Its
    corners are see-through and it asks for no shadow of its own (Windows draws that as a square box)."""
    menu = QMenu(parent)
    menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.FramelessWindowHint
                        | Qt.WindowType.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paint_surface():
        c = menu_colours(parent, light)
        menu.setStyleSheet(f"""
            QMenu {{background:{c['surface']};color:{c['ink']};border:1px solid {c['edge']};
                    border-radius:4px;padding:5px;font-family:'Segoe UI Variable Text','Segoe UI';font-size:{size}px;}}
            QMenu::item {{padding:8px 28px 8px 12px;border-radius:3px;margin:0;background:transparent;}}
            QMenu::item:selected {{background:{c['hover']};color:{c['ink']};}}
            QMenu::item:disabled {{color:{c['muted']};background:transparent;}}
            QMenu::icon {{padding-left:10px;}}
            QMenu::separator {{height:1px;background:{c['edge']};margin:5px 6px;}}
            QMenu::right-arrow {{width:8px;height:8px;margin-right:10px;}}
            QMenu::indicator {{width:14px;height:14px;padding-left:8px;}}
        """)
        dress(menu, c["ink"])
    menu.aboutToShow.connect(paint_surface)
    return menu


def add_submenu(menu, parent, kind, caption, size=13):
    """A menu inside `menu` with the same look (one made by QMenu.addMenu has dark square corners)."""
    inside = styled_menu(parent, size)
    menu.aboutToHide.connect(inside.deleteLater)
    set_caption(inside.menuAction(), "setText", caption)
    if kind:
        inside.setIcon(menu_icon(kind, menu_colours(parent)["ink"]))
    menu.addMenu(inside)
    return inside


def menu_icon(kind, colour, side=18):
    """Line symbols drawn in the same stroke as the insert bar's."""
    from app.graphics import ui_icon_pixmap
    if kind in ("slide-plus", "settings", "play"):
        return QIcon(ui_icon_pixmap(kind, colour, side, 2.0))
    pixmap = QPixmap(side * 2, side * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(side * 2 / 24, side * 2 / 24)
    pen = QPen(QColor(colour), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if draw_symbol(p, kind, QColor(colour)):
        pass
    elif kind == "paste":
        p.drawRoundedRect(QRectF(5, 5, 14, 16), 2.5, 2.5)
        p.drawRoundedRect(QRectF(9, 3, 6, 4), 1.5, 1.5)
        p.drawLine(QPointF(9, 12), QPointF(15, 12))
        p.drawLine(QPointF(9, 16), QPointF(13, 16))
    elif kind == "background":
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 3, 3)
        drop = QPainterPath(QPointF(12, 8))
        drop.cubicTo(14.5, 11, 15.5, 12.4, 15.5, 13.6)
        drop.cubicTo(15.5, 15.6, 13.9, 17, 12, 17)
        drop.cubicTo(10.1, 17, 8.5, 15.6, 8.5, 13.6)
        drop.cubicTo(8.5, 12.4, 9.5, 11, 12, 8)
        p.drawPath(drop)
    elif kind in ("image", "image-off"):
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 3, 3)
        p.drawEllipse(QPointF(8.5, 9.5), 1.6, 1.6)
        hills = QPainterPath(QPointF(4, 17.5))
        hills.lineTo(10, 12)
        hills.lineTo(14, 15.5)
        hills.lineTo(16.5, 13.5)
        hills.lineTo(20, 17)
        p.drawPath(hills)
        if kind == "image-off":
            p.drawLine(QPointF(4, 4), QPointF(20, 20))
    elif kind == "transition":
        p.drawRoundedRect(QRectF(3, 7, 11, 9), 2, 2)
        p.setOpacity(.55)
        p.drawRoundedRect(QRectF(10, 4, 11, 9), 2, 2)
        p.setOpacity(1)
        p.drawLine(QPointF(14, 19.5), QPointF(20, 19.5))
        p.drawPolyline([QPointF(18, 17.5), QPointF(20, 19.5), QPointF(18, 21.5)])
    elif kind == "select":
        dash = QPen(pen)
        dash.setDashPattern([2, 2])
        p.setPen(dash)
        p.drawRoundedRect(QRectF(4, 4, 16, 16), 2.5, 2.5)
        p.setPen(pen)
        arrow = QPainterPath(QPointF(10, 9))
        arrow.lineTo(17, 13)
        arrow.lineTo(13.6, 14)
        arrow.lineTo(12, 17.5)
        arrow.closeSubpath()
        p.drawPath(arrow)
    elif kind in ("lock", "unlock"):
        p.drawRoundedRect(QRectF(5, 11, 14, 10), 2.5, 2.5)
        shackle = QPainterPath(QPointF(8, 11))
        shackle.lineTo(8, 8)
        shackle.arcTo(QRectF(8, 4, 8, 8), 180, -180)
        if kind == "lock":
            shackle.lineTo(16, 11)
        p.drawPath(shackle)
        p.drawLine(QPointF(12, 15), QPointF(12, 17))
    elif kind == "copy":
        p.drawRoundedRect(QRectF(8, 8, 12, 12), 2, 2)
        p.drawPolyline([QPointF(5.5, 16), QPointF(4, 16), QPointF(4, 4), QPointF(16, 4), QPointF(16, 5.5)])
    elif kind == "delete":
        p.drawLine(QPointF(4, 6.5), QPointF(20, 6.5))
        p.drawPolyline([QPointF(9, 6), QPointF(9, 3.5), QPointF(15, 3.5), QPointF(15, 6)])
        p.drawPolyline([QPointF(6, 6.5), QPointF(7, 20.5), QPointF(17, 20.5), QPointF(18, 6.5)])
        p.drawLine(QPointF(10, 10.5), QPointF(10, 16.5))
        p.drawLine(QPointF(14, 10.5), QPointF(14, 16.5))
    elif kind in ("rotate", "rotate-left"):
        if kind == "rotate-left":
            p.translate(24, 0)
            p.scale(-1, 1)
        p.drawArc(QRectF(4, 4, 16, 16), 40 * 16, 285 * 16)
        p.drawPolyline([QPointF(18.6, 3.2), QPointF(18.4, 7.4), QPointF(14.2, 7.2)])
    elif kind == "upright":
        p.drawRect(QRectF(5, 4, 14, 11))
        p.drawLine(QPointF(3, 20), QPointF(21, 20))
    elif kind == "layers":
        for y in (0, 5):
            sheet = [QPointF(3, 9 + y), QPointF(12, 13.5 + y), QPointF(21, 9 + y)]
            p.drawPolyline(sheet)
        p.drawPolyline([QPointF(3, 9), QPointF(12, 4.5), QPointF(21, 9)])
    elif kind in ("link", "link-off"):
        p.save()
        p.translate(12, 12)
        p.rotate(-45)
        p.drawPolyline([QPointF(-2.5, -4), QPointF(-7, -4)])
        p.drawArc(QRectF(-11, -4, 8, 8), 90 * 16, 180 * 16)
        p.drawLine(QPointF(-7, 4), QPointF(-2.5, 4))
        p.drawLine(QPointF(2.5, -4), QPointF(7, -4))
        p.drawArc(QRectF(3, -4, 8, 8), 90 * 16, -180 * 16)
        p.drawLine(QPointF(7, 4), QPointF(2.5, 4))
        if kind == "link":
            p.drawLine(QPointF(-4, 0), QPointF(4, 0))
        p.restore()
    elif kind == "eraser":
        p.drawPolygon([QPointF(3.5, 14.5), QPointF(13.5, 4.5), QPointF(20, 11), QPointF(11.5, 19.5), QPointF(8.5, 19.5)])
        p.drawLine(QPointF(8.5, 9.5), QPointF(15, 16))
        p.drawLine(QPointF(8.5, 19.5), QPointF(20.5, 19.5))
    elif kind == "brush":
        p.drawLine(QPointF(20.5, 3.5), QPointF(11, 13))
        head = QPainterPath(QPointF(11, 13))
        head.cubicTo(QPointF(8, 11.5), QPointF(5.5, 14), QPointF(5.8, 17))
        head.cubicTo(QPointF(5.8, 18.8), QPointF(4.6, 19.8), QPointF(3.4, 20.2))
        head.cubicTo(QPointF(8, 21.6), QPointF(13.6, 19), QPointF(11, 13))
        p.drawPath(head)
    elif kind == "model":
        p.drawPolygon([QPointF(12, 2.8), QPointF(20, 7.2), QPointF(20, 16.6), QPointF(12, 21.2), QPointF(4, 16.6), QPointF(4, 7.2)])
        p.drawPolyline([QPointF(4, 7.2), QPointF(12, 11.8), QPointF(20, 7.2)])
        p.drawLine(QPointF(12, 11.8), QPointF(12, 21.2))
    elif kind == "cutout":
        p.drawEllipse(QPointF(12, 8.5), 3.6, 3.6)
        body = QPainterPath(QPointF(5.5, 20.5))
        body.cubicTo(QPointF(5.5, 12.6), QPointF(18.5, 12.6), QPointF(18.5, 20.5))
        p.drawPath(body)
        for x, y, dx, dy in ((3, 3, 1, 0), (3, 3, 0, 1), (21, 3, -1, 0), (21, 3, 0, 1)):
            p.drawLine(QPointF(x, y), QPointF(x + dx * 3.5, y + dy * 3.5))
    elif kind == "trim":
        for side in (-1, 1):
            p.drawEllipse(QPointF(6, 12 + side * 5), 3, 3)
            p.drawLine(QPointF(8.5, 12 + side * 3.3), QPointF(21, 12 - side * 5.8))
    elif kind == "crop":
        p.drawPolyline([QPointF(7, 2.5), QPointF(7, 17), QPointF(21.5, 17)])
        p.drawPolyline([QPointF(2.5, 7), QPointF(17, 7), QPointF(17, 21.5)])
    elif kind == "shape":
        p.drawRect(QRectF(3.5, 3.5, 11, 11))
        p.drawEllipse(QRectF(9.5, 9.5, 11, 11))
    elif kind == "chart":
        p.drawLine(QPointF(3, 20.5), QPointF(21, 20.5))
        for x, top in ((4.5, 11), (10, 4), (15.5, 8)):
            p.drawRect(QRectF(x, top, 4, 16.5 - top + 4))
    elif kind == "edit":
        p.drawPolygon([QPointF(4, 20), QPointF(5, 15.5), QPointF(16.5, 4), QPointF(20, 7.5), QPointF(8.5, 19)])
        p.drawLine(QPointF(14, 6.5), QPointF(17.5, 10))
    elif kind == "mic":
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        p.drawArc(QRectF(5.5, 5.5, 13, 12), 180 * 16, 180 * 16)
        p.drawLine(QPointF(12, 17.5), QPointF(12, 21))
        p.drawLine(QPointF(8.5, 21), QPointF(15.5, 21))
    elif kind == "clock":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawPolyline([QPointF(12, 7), QPointF(12, 12), QPointF(15.5, 14)])
    elif kind == "ungroup":
        p.drawRect(QRectF(3.5, 3.5, 8, 8))
        p.drawRect(QRectF(12.5, 12.5, 8, 8))
    elif kind in ("format-copy", "format-paste"):
        p.drawRect(QRectF(5, 3.5, 13, 5.5))
        p.drawPolyline([QPointF(18, 6), QPointF(20.5, 6), QPointF(20.5, 11.5), QPointF(12, 11.5), QPointF(12, 14)])
        if kind == "format-paste":
            p.setBrush(QColor(colour))
        p.drawRect(QRectF(10.2, 14, 3.6, 7))
    elif kind in ("row-add", "column-add", "row-remove", "column-remove", "merge", "unmerge"):
        if kind.startswith("column"):
            p.translate(24, 0)
            p.rotate(90)
        if kind in ("merge", "unmerge"):
            p.drawRect(QRectF(3.5, 5.5, 17, 13))
            if kind == "unmerge":
                p.drawLine(QPointF(12, 5.5), QPointF(12, 18.5))
            else:
                p.drawLine(QPointF(8, 12), QPointF(16, 12))
        else:
            p.drawRect(QRectF(3.5, 4, 17, 7))
            p.drawLine(QPointF(9, 17.5), QPointF(15, 17.5))
            if kind.endswith("add"):
                p.drawLine(QPointF(12, 14.5), QPointF(12, 20.5))
    elif kind in ("undo", "redo"):
        if kind == "redo":
            p.translate(24, 0)
            p.scale(-1, 1)
        p.drawPolyline([QPointF(8, 4.5), QPointF(4, 8.5), QPointF(8, 12.5)])
        turn = QPainterPath(QPointF(4, 8.5))
        turn.lineTo(14.5, 8.5)
        turn.cubicTo(QPointF(21.5, 8.5), QPointF(21.5, 18.5), QPointF(14.5, 18.5))
        turn.lineTo(9, 18.5)
        p.drawPath(turn)
    elif kind == "repeat":
        p.drawPolyline([QPointF(3.5, 11.5), QPointF(3.5, 9), QPointF(6, 6.5), QPointF(19.5, 6.5)])
        p.drawPolyline([QPointF(16.5, 3.5), QPointF(19.5, 6.5), QPointF(16.5, 9.5)])
        p.drawPolyline([QPointF(20.5, 12.5), QPointF(20.5, 15), QPointF(18, 17.5), QPointF(4.5, 17.5)])
        p.drawPolyline([QPointF(7.5, 14.5), QPointF(4.5, 17.5), QPointF(7.5, 20.5)])
    elif kind == "marker":
        p.drawPolygon([QPointF(7.5, 12.5), QPointF(15.5, 4.5), QPointF(19.5, 8.5), QPointF(11.5, 16.5)])
        p.drawPolyline([QPointF(7.5, 12.5), QPointF(6, 16), QPointF(8, 18), QPointF(11.5, 16.5)])
        p.drawLine(QPointF(4, 21), QPointF(20, 21))
    elif kind == "squares":
        p.drawRoundedRect(QRectF(4, 4, 16, 16), 2, 2)
        for at in (9.33, 14.67):
            p.drawLine(QPointF(at, 4), QPointF(at, 20))
            p.drawLine(QPointF(4, at), QPointF(20, at))
    elif kind == "board":
        p.drawRoundedRect(QRectF(3, 4, 18, 13), 1.5, 1.5)
        p.drawLine(QPointF(9, 17), QPointF(7, 21))
        p.drawLine(QPointF(15, 17), QPointF(17, 21))
        p.drawPolyline([QPointF(7, 12.5), QPointF(10, 8.5), QPointF(12.5, 12), QPointF(16.5, 8)])
    elif kind == "back":
        p.drawPolyline([QPointF(14.5, 6), QPointF(8.5, 12), QPointF(14.5, 18)])
    elif kind == "forward":
        p.drawPolyline([QPointF(9.5, 6), QPointF(15.5, 12), QPointF(9.5, 18)])
    elif kind == "plus":
        p.drawLine(QPointF(12, 5.5), QPointF(12, 18.5))
        p.drawLine(QPointF(5.5, 12), QPointF(18.5, 12))
    elif kind == "close":
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    elif kind == "duplicate":
        p.drawRoundedRect(QRectF(8, 8, 12, 12), 2.5, 2.5)
        p.drawPolyline([QPointF(16, 5.5), QPointF(16, 5), QPointF(15, 4), QPointF(5, 4),
                        QPointF(4, 5), QPointF(4, 15), QPointF(5, 16), QPointF(5.5, 16)])
    p.end()
    pixmap.setDevicePixelRatio(2.0)
    return QIcon(pixmap)


class TileRow(QWidget):
    """The things to add, side by side at the top of the menu, symbol above name."""

    def __init__(self, menu, tiles):
        super().__init__(menu)
        c = menu_colours(menu.parentWidget() or menu)
        self.setObjectName("slideMenuTiles")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(self)
        row.setContentsMargins(2, 2, 2, 4)
        row.setSpacing(4)
        for icon, caption, callback in tiles:
            tile = QToolButton(self)
            tile.setObjectName("slideMenuTile")
            set_caption(tile, "setText", msg(caption))
            set_caption(tile, "setAccessibleName", msg(caption))
            tile.setIcon(icon)
            tile.setIconSize(QSize(22, 22))
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setFixedSize(66, 58)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            tile.clicked.connect(menu.close)
            tile.clicked.connect(lambda _=False, fn=callback: fn())
            row.addWidget(tile)
        self.setStyleSheet(f"""
            QWidget#slideMenuTiles {{background:transparent;}}
            QToolButton#slideMenuTile {{background:{c['tile']};color:{c['ink']};border:0;border-radius:3px;
                                        font-size:11px;font-weight:600;padding:6px 2px 4px 2px;}}
            QToolButton#slideMenuTile:hover {{background:{c['hover']};color:{c['accent']};}}
        """)


def add_tiles(menu, tiles):
    holder = QWidgetAction(menu)
    holder.setDefaultWidget(TileRow(menu, tiles))
    menu.addAction(holder)
