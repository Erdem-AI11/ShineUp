"""The menu a right click on an empty part of the slide opens: a row of things to add at the top, then
the slide's own look and the slide itself, every entry with its symbol, on a soft rounded panel."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QMenu, QToolButton, QWidget, QWidgetAction

from app.core import msg, set_caption


def menu_colours(widget):
    light = getattr(widget.window(), "_theme_is_light", False)
    if light:
        return dict(light=True, surface="#ffffff", ink="#2c3036", muted="#7a8088", edge="#e1e4e8",
                    hover="#eef0f3", accent="#ea3d14", tile="#f5f6f8")
    return dict(light=False, surface="#1f2125", ink="#e6e9ee", muted="#8d939b", edge="#33363c",
                hover="#2c2f35", accent="#f7957c", tile="#26292e")


def styled_menu(parent):
    """A rounded menu that follows the theme; submenus made with it look the same."""
    menu = QMenu(parent)
    menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.FramelessWindowHint
                        | Qt.WindowType.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paint_surface():
        c = menu_colours(parent)
        menu.setStyleSheet(f"""
            QMenu {{background:{c['surface']};color:{c['ink']};border:1px solid {c['edge']};
                    border-radius:12px;padding:6px;font-size:12px;}}
            QMenu::item {{padding:7px 26px 7px 10px;border-radius:7px;margin:1px 0;}}
            QMenu::item:selected {{background:{c['hover']};}}
            QMenu::item:disabled {{color:{c['muted']};}}
            QMenu::icon {{padding-left:10px;}}
            QMenu::separator {{height:1px;background:{c['edge']};margin:5px 8px;}}
            QMenu::right-arrow {{width:8px;height:8px;margin-right:8px;}}
            QMenu::indicator {{width:14px;height:14px;padding-left:8px;}}
        """)
    menu.aboutToShow.connect(paint_surface)
    return menu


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
    if kind == "paste":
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
            QToolButton#slideMenuTile {{background:{c['tile']};color:{c['ink']};border:0;border-radius:10px;
                                        font-size:11px;font-weight:600;padding:6px 2px 4px 2px;}}
            QToolButton#slideMenuTile:hover {{background:{c['hover']};color:{c['accent']};}}
        """)


def add_tiles(menu, tiles):
    holder = QWidgetAction(menu)
    holder.setDefaultWidget(TileRow(menu, tiles))
    menu.addAction(holder)
