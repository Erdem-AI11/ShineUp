"""The Shine Up logo menu: a header, quick-action tiles and compact command rows.

Everything here paints itself from one small palette, so the menu looks the same whatever
style sheets the rest of the window carries, and follows the light and dark themes.
"""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QWidget

from app.core import brand_scaled, brand_wordmark, msg, set_caption
from app.graphics import ui_icon_pixmap

RADIUS = 14


def menu_palette(widget):
    """Colours for the window's current theme."""
    light = bool(getattr(widget.window(), "_theme_is_light", False))
    if light:
        return {"light": True, "panel": "#ffffff", "edge": "#dfe2e7", "hover": "#f1f2f5", "press": "#e7e9ed",
                "ink": "#1f2329", "soft": "#5d636d", "muted": "#8a9099", "rule": "#eceef1",
                "tile": "#f5f6f8", "tile_edge": "#e6e8ec", "accent": "#644c88", "accent_hover": "#715597",
                "on_accent": "#ffffff", "danger": "#c4323f", "danger_bg": "#fcebec", "chip": "#efe9f6",
                "chip_ink": "#5b437d"}
    return {"light": False, "panel": "#1c1d21", "edge": "#30333a", "hover": "#2a2c32", "press": "#32353c",
            "ink": "#eceef2", "soft": "#b3b8c0", "muted": "#7f858e", "rule": "#2a2c31",
            "tile": "#24262b", "tile_edge": "#30333a", "accent": "#644c88", "accent_hover": "#715597",
            "on_accent": "#f6f2fb", "danger": "#f0737d", "danger_bg": "#3a2327", "chip": "#2f2838",
            "chip_ink": "#c9b4e3"}


def _font(widget, pixels, weight=QFont.Weight.Normal):
    font = QFont(widget.font())
    font.setPixelSize(pixels)
    font.setWeight(weight)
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
    """The menu surface: docked to the window's left edge, running down to the bottom."""

    def resizeEvent(self, event):
        from PySide6.QtGui import QRegion
        outline = drawer_path(QRectF(self.rect()), RADIUS)
        self.setMask(QRegion(outline.toFillPolygon().toPolygon()))
        super().resizeEvent(event)

    def paintEvent(self, event):
        colors = menu_palette(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(-1, 0.5, -0.5, -0.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["panel"]))
        painter.drawPath(drawer_path(bounds, RADIUS))
        # Hairline only where the panel meets the page: top, right and bottom.
        painter.setPen(QPen(QColor(colors["edge"]), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(drawer_path(bounds, RADIUS))


class MenuHeader(QWidget):
    """Logo, name, version and author."""

    def __init__(self, version, author):
        super().__init__()
        self.version, self.author = version, author
        self.mark = brand_wordmark().copy(0, 0, 310, 300)
        self.marks = {}   # pixel ratio -> the mark shrunk for it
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
        ratio = self.devicePixelRatioF()
        if ratio not in self.marks:
            self.marks[ratio] = brand_scaled(self.mark, 26, 26, ratio)
        painter.drawPixmap(tile.adjusted(5, 5, -5, -5).toRect(), self.marks[ratio])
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
        self.inset = inset
        self.setFixedHeight(9)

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
        self.setFixedHeight(23)

    def paintEvent(self, event):
        painter = QPainter(self)
        font = _font(self, 11, QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.4)
        painter.setFont(font)
        painter.setPen(QColor(menu_palette(self)["muted"]))
        painter.drawText(QRectF(12, 5, self.width() - 24, 17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         str(msg(self.caption)).upper())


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
        self.setFixedHeight(28)

    def sizeHint(self):
        return QSize(240, 28)

    def trailing_width(self):
        if not self.shortcut:
            return 0
        return QFontMetrics(_font(self, 11)).horizontalAdvance(self.shortcut) + 16

    def paint_trailing(self, painter, colors, area):
        if self.shortcut:
            painter.setFont(_font(self, 11))
            painter.setPen(QColor(colors["muted"]))
            painter.drawText(area, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.shortcut)

    def paintEvent(self, event):
        colors = menu_palette(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        hot = self.hot()
        box = QRectF(self.rect()).adjusted(4, 1, -4, -1)
        if hot or self.isDown():
            painter.setPen(Qt.PenStyle.NoPen)
            background = colors["danger_bg"] if self.danger else colors["press" if self.isDown() else "hover"]
            painter.setBrush(QColor(background))
            painter.drawRoundedRect(box, 8, 8)
        ink = colors["danger"] if self.danger and hot else colors["ink"]
        icon_ink = ink if hot else (colors["danger"] if self.danger else colors["soft"])
        size = 16
        painter.drawPixmap(QPointF(14, (self.height() - size) / 2),
                           ui_icon_pixmap(self.icon_kind, icon_ink, size, _ratio(self), weight=1.8))
        trailing = self.trailing_width()
        text_area = QRectF(40, 0, self.width() - 40 - 12 - trailing, self.height())
        font = _font(self, 13)
        painter.setFont(font)
        painter.setPen(QColor(ink))
        text = QFontMetrics(font).elidedText(self.text(), Qt.TextElideMode.ElideRight, int(text_area.width()))
        painter.drawText(text_area, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        self.paint_trailing(painter, colors, QRectF(0, 0, self.width() - 14, self.height()))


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
        self.switch.move(self.width() - self.switch.width() - 12, (self.height() - self.switch.height()) // 2)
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


class MenuScaleRow(QWidget):
    """Caption with the current value in a small chip; the slider sits on the line below."""

    def __init__(self, caption, slider, value_label):
        super().__init__()
        from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout
        self.caption = caption
        self.value_label = value_label
        column = QVBoxLayout(self)
        column.setContentsMargins(40, 27, 14, 5)
        column.setSpacing(0)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(slider, 1)
        column.addLayout(row)
        value_label.setParent(self)
        value_label.hide()
        self.setFixedHeight(58)

    def paintEvent(self, event):
        colors = menu_palette(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawPixmap(QPointF(14, 8), ui_icon_pixmap("scale", colors["soft"], 16, _ratio(self), weight=1.8))
        painter.setFont(_font(self, 13))
        painter.setPen(QColor(colors["ink"]))
        painter.drawText(QRectF(40, 4, self.width() - 110, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         str(msg(self.caption)))
        value = self.value_label.text()
        chip_font = _font(self, 11, QFont.Weight.DemiBold)
        width = QFontMetrics(chip_font).horizontalAdvance(value) + 16
        chip = QRectF(self.width() - 14 - width, 7, width, 19)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["chip"]))
        painter.drawRoundedRect(chip, 9.5, 9.5)
        painter.setFont(chip_font)
        painter.setPen(QColor(colors["chip_ink"]))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, value)


def command_menu_style(colors):
    """Style sheet for the few stock widgets inside the menu: the scroll area and the slider."""
    return f"""
        QScrollArea, QScrollArea > QWidget > QWidget {{background:transparent;border:0;}}
        QScrollBar:vertical {{background:transparent;width:8px;margin:4px 2px 4px 0;border:0;}}
        QScrollBar::handle:vertical {{background:{colors['edge']};border-radius:3px;min-height:28px;}}
        QScrollBar::handle:vertical:hover {{background:{colors['muted']};}}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height:0;border:0;background:transparent;}}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{background:transparent;}}
    """


def scale_slider_style(colors):
    """The slider's own sheet, so the window's general slider style cannot square its handle."""
    groove = "#e3e5e9" if colors["light"] else "#33363d"
    return f"""
        QSlider {{background:transparent;min-height:22px;}}
        QSlider::groove:horizontal {{height:4px;background:{groove};border:0;border-radius:2px;}}
        QSlider::sub-page:horizontal {{background:{colors['accent']};border:0;border-radius:2px;}}
        QSlider::add-page:horizontal {{background:{groove};border:0;border-radius:2px;}}
        QSlider::handle:horizontal {{width:12px;height:12px;margin:-6px 0;background:{colors['panel']};
                                     border:2px solid {colors['accent']};border-radius:8px;}}
        QSlider::handle:horizontal:hover {{background:{colors['accent']};}}
    """
