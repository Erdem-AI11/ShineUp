"""The Shine Up logo menu: a header, quick-action tiles and compact command rows.

Everything here paints itself from one small palette, so the menu looks the same whatever
style sheets the rest of the window carries, and follows the light and dark themes.
"""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QWidget

from app.brand import paint_mark
from app.core import msg, set_caption
from app.graphics import ui_icon_pixmap

RADIUS = 16
SHADE = 10          # room round the card for its soft shade (painted inside the widget: no native shadow)


def menu_palette(widget):
    """Colours for the window's current theme."""
    light = bool(getattr(widget.window(), "_theme_is_light", False))
    if light:
        return {"light": True, "panel": "#ffffff", "edge": "#d9dee5", "hover": QColor(31, 155, 224, 26),
                "press": QColor(31, 155, 224, 44), "ink": "#1f2329", "soft": "#5d636d", "muted": "#8a919b",
                "rule": QColor(28, 48, 80, 22), "tile": "#f5f6f8", "tile_edge": "#e6e8ec", "accent": "#ea3d14",
                "icon": "#d0421f", "accent_hover": "#cf4421", "on_accent": "#ffffff", "danger": "#d23a35",
                "danger_bg": QColor(214, 58, 53, 22), "chip": "#fbece8", "chip_ink": "#9e381f"}
    return {"light": False, "panel": "#1f2024", "edge": "#303236", "hover": QColor(92, 194, 242, 30),
            "press": QColor(92, 194, 242, 50), "ink": "#eceef2", "soft": "#b3b8c0", "muted": "#858c96",
            "rule": QColor(255, 255, 255, 18), "tile": "#24262b", "tile_edge": "#30333a", "accent": "#ff7a52",
            "icon": "#f58a6f", "accent_hover": "#f2552d", "on_accent": "#06141d", "danger": "#ff7b72",
            "danger_bg": QColor(255, 110, 100, 30), "chip": "#1d3341", "chip_ink": "#f7a48f"}


def _font(widget, pixels, weight=QFont.Weight.Normal):
    """The bar's face (Segoe UI Variable where Windows has it), at the weight asked for."""
    from app import design
    font = design.face(pixels, weight >= QFont.Weight.DemiBold)
    if QFont.Weight.Medium <= weight < QFont.Weight.DemiBold:
        font.setWeight(QFont.Weight.Medium)
    return font


def _ratio(widget):
    return max(1.0, widget.devicePixelRatioF())


def drawer_path(rect, radius):
    """A panel docked to the window's left edge: square on the left, rounded on the right."""
    radius = min(radius, rect.width() / 2, rect.height() / 2)
    path = QPainterPath()
    path.moveTo(rect.left(), rect.top())
    path.lineTo(rect.right() - radius, rect.top())
    path.arcTo(QRectF(rect.right() - 2 * radius, rect.top(), 2 * radius, 2 * radius), 90, -90)
    path.lineTo(rect.right(), rect.bottom() - radius)
    path.arcTo(QRectF(rect.right() - 2 * radius, rect.bottom() - 2 * radius, 2 * radius, 2 * radius), 0, -90)
    path.lineTo(rect.left(), rect.bottom())
    path.closeSubpath()
    return path


class CommandMenuPanel(QFrame):
    """The menu surface: a floating card of frosted glass, raised like the bar it opens from: a soft shade
    under it by day, a thin side at its foot, the body a touch cooler toward the foot and its top edge lit."""

    def __init__(self, *args):
        super().__init__(*args)
        # Only the card is painted: the room round it for the shade lets the page show through.
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAutoFillBackground(False)

    def card(self):
        return QRectF(self.rect()).adjusted(SHADE, SHADE * .4, -SHADE, -SHADE)

    def paintEvent(self, event):
        from app.widgets.bar_colour import bar_colours
        bar = bar_colours(self)
        light = bar["light"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = self.card()
        shape = QPainterPath()
        shape.addRoundedRect(card, RADIUS, RADIUS)
        painter.setPen(Qt.PenStyle.NoPen)
        if light:
            for spread in (8, 6, 4, 2):
                painter.setBrush(QColor(20, 40, 70, 6))
                painter.drawRoundedRect(card.adjusted(-spread * .5, spread * .2, spread * .5, spread * .7 + 2),
                                        RADIUS + spread * .5, RADIUS + spread * .5)
        lip = QPainterPath()
        lip.addRoundedRect(card.translated(0, 2), RADIUS, RADIUS)
        painter.fillPath(lip, QColor(bar.get("lip", bar["foot"])))
        fill = QLinearGradient(0, card.top(), 0, card.bottom())
        if light:
            fill.setColorAt(0, QColor(255, 255, 255, 250))
            fill.setColorAt(1, QColor(244, 247, 251, 250))
        else:
            fill.setColorAt(0, QColor(32, 35, 42, 250))
            fill.setColorAt(1, QColor(21, 23, 28, 250))
        painter.fillPath(shape, fill)
        edge = QLinearGradient(0, card.top(), 0, card.bottom())
        if light:
            edge.setColorAt(0, QColor(28, 48, 80, 40))
            edge.setColorAt(1, QColor(28, 48, 80, 26))
        else:
            edge.setColorAt(0, QColor(255, 255, 255, 60))
            edge.setColorAt(.12, QColor(255, 255, 255, 20))
            edge.setColorAt(1, QColor(255, 255, 255, 12))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(edge, 1))
        painter.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), RADIUS, RADIUS)
        if light:
            painter.setPen(QPen(QColor(255, 255, 255, 255), 1))
            painter.drawLine(QPointF(card.left() + RADIUS, card.top() + 1.5), QPointF(card.right() - RADIUS, card.top() + 1.5))


class MenuHeader(QWidget):
    """Logo, name, version and author."""

    def __init__(self, version, author):
        super().__init__()
        self.version, self.author = version, author
        self.setFixedHeight(64)

    def paintEvent(self, event):
        colors = menu_palette(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        tile = QRectF(14, 14, 36, 36)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["tile"]))
        painter.drawRoundedRect(tile, 10, 10)
        paint_mark(painter, tile.adjusted(6, 6, -6, -6))
        painter.setFont(_font(self, 15, QFont.Weight.DemiBold))
        painter.setPen(QColor(colors["ink"]))
        painter.drawText(QRectF(60, 13, self.width() - 70, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         "Shine Up")
        small = _font(self, 11)
        painter.setFont(small)
        painter.setPen(QColor(colors["muted"]))
        line = f"{msg('Version {0}', self.version)}  ·  {self.author}"
        line = QFontMetrics(small).elidedText(line, Qt.TextElideMode.ElideRight, self.width() - 74)
        painter.drawText(QRectF(60, 34, self.width() - 70, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)


class MenuDivider(QWidget):
    def __init__(self, inset=12):
        super().__init__()
        self.inset = max(inset, 12)
        self.setFixedHeight(13)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(QPen(QColor(menu_palette(self)["rule"]), 1))
        y = self.height() / 2
        painter.drawLine(QPointF(self.inset, y), QPointF(self.width() - self.inset, y))


class MenuHeading(QWidget):
    """A quiet section caption above a group of rows."""

    def __init__(self, caption):
        super().__init__()
        self.caption = caption
        self.setFixedHeight(27)

    def paintEvent(self, event):
        painter = QPainter(self)
        font = _font(self, 11, QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, .5)
        painter.setFont(font)
        painter.setPen(QColor(menu_palette(self)["muted"]))
        painter.drawText(QRectF(16, 8, self.width() - 32, 17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         str(msg(self.caption)))


class _HoverButton(QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def hot(self):
        return self.underMouse() or self.hasFocus()


class MenuRow(_HoverButton):
    """Icon, caption and, on the right, the keyboard shortcut."""

    def __init__(self, icon, caption, shortcut="", danger=False):
        super().__init__()
        self.icon_kind, self.shortcut, self.danger = icon, shortcut, danger
        set_caption(self, "setText", msg(caption))
        set_caption(self, "setAccessibleName", msg(caption))
        if shortcut:
            set_caption(self, "setToolTip", msg("{0} ({1})", msg(caption), shortcut))
        self.setFixedHeight(32)

    def sizeHint(self):
        return QSize(240, 32)

    def trailing_width(self):
        if not self.shortcut:
            return 0
        return QFontMetrics(_font(self, 11, QFont.Weight.Medium)).horizontalAdvance(self.shortcut) + 18

    def paint_trailing(self, painter, colors, area):
        if self.shortcut:
            font = _font(self, 11, QFont.Weight.Medium)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, .3)
            painter.setFont(font)
            painter.setPen(QColor(colors["muted"]))
            painter.drawText(area, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.shortcut)

    def paintEvent(self, event):
        colors = menu_palette(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        hot = self.hot()
        box = QRectF(self.rect()).adjusted(6, 1, -6, -1)
        if hot or self.isDown():
            # A soft tint of the accent (red for leaving), no grey block.
            painter.setPen(Qt.PenStyle.NoPen)
            background = colors["danger_bg"] if self.danger else colors["press" if self.isDown() else "hover"]
            painter.setBrush(QColor(background))
            painter.drawRoundedRect(box, 8, 8)
        ink = colors["danger"] if self.danger else colors["ink"]
        icon_ink = colors["danger"] if self.danger else (colors["accent"] if hot else colors["icon"])
        size = 17
        painter.drawPixmap(QPointF(17, (self.height() - size) / 2),
                           ui_icon_pixmap(self.icon_kind, icon_ink, size, _ratio(self), weight=1.9))
        trailing = self.trailing_width()
        text_area = QRectF(45, 0, self.width() - 45 - 14 - trailing, self.height())
        font = _font(self, 13, QFont.Weight.Medium)
        painter.setFont(font)
        painter.setPen(QColor(ink))
        text = QFontMetrics(font).elidedText(self.text(), Qt.TextElideMode.ElideRight, int(text_area.width()))
        painter.drawText(text_area, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        self.paint_trailing(painter, colors, QRectF(0, 0, self.width() - 16, self.height()))


class MenuSwitchRow(MenuRow):
    """A row with an on/off switch; clicking anywhere on the row flips it."""

    def __init__(self, icon, caption, switch):
        super().__init__(icon, caption)
        self.switch = switch
        switch.setParent(self)
        switch.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clicked.connect(switch.toggle)

    def trailing_width(self):
        return self.switch.width() + 16

    def paint_trailing(self, painter, colors, area):
        pass

    def resizeEvent(self, event):
        self.switch.move(self.width() - self.switch.width() - 14, (self.height() - self.switch.height()) // 2)
        super().resizeEvent(event)


class MenuTile(_HoverButton):
    """A large quick action: icon above a short caption. One tile may carry the accent."""

    def __init__(self, icon, caption, shortcut="", accent=False):
        super().__init__()
        self.icon_kind, self.accent = icon, accent
        set_caption(self, "setText", msg(caption))
        set_caption(self, "setAccessibleName", msg(caption))
        set_caption(self, "setToolTip", msg("{0} ({1})", msg(caption), shortcut) if shortcut else msg(caption))
        self.setFixedHeight(68)

    def sizeHint(self):
        return QSize(84, 68)

    def paintEvent(self, event):
        colors = menu_palette(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        hot = self.hot()
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.accent:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors["accent_hover" if hot else "accent"]))
            ink = colors["on_accent"]
        else:
            painter.setPen(QPen(QColor(colors["tile_edge"]), 1))
            painter.setBrush(QColor(colors["hover" if hot else "tile"]))
            ink = colors["ink"]
        painter.drawRoundedRect(box, 11, 11)
        size = 20
        painter.drawPixmap(QPointF((self.width() - size) / 2, 13),
                           ui_icon_pixmap(self.icon_kind, ink, size, _ratio(self), weight=1.8))
        font = _font(self, 12, QFont.Weight.Medium)
        painter.setFont(font)
        painter.setPen(QColor(ink))
        text = QFontMetrics(font).elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width() - 10)
        painter.drawText(QRectF(5, 40, self.width() - 10, 18), Qt.AlignmentFlag.AlignCenter, text)


def command_menu_style(colors):
    """Style sheet for the few stock widgets inside the menu: the scroll area."""
    return f"""
        QFrame#commandPanel {{background:transparent;border:0;}}
        QScrollArea, QScrollArea > QWidget > QWidget {{background:transparent;border:0;}}
        QScrollBar:vertical {{background:transparent;width:8px;margin:4px 2px 4px 0;border:0;}}
        QScrollBar::handle:vertical {{background:{colors['edge']};border-radius:3px;min-height:28px;}}
        QScrollBar::handle:vertical:hover {{background:{colors['muted']};}}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height:0;border:0;background:transparent;}}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{background:transparent;}}
    """
