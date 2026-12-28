"""The live desk's buttons as flat keys in the app's own field colours (see app.design).

One even fill to all four edges: no lit top, no dark foot, no shade. The one main key of the desk is filled
with the accent. A key fills its own box, less SHADE_ROOM at the foot that the desk's rows count on."""
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QToolButton

from app.design import CORNER, DARK, LIGHT

ACCENT = "#ea3d14"
SHADE_ROOM = 3          # kept free under each key


def fill_of(light, main, state):
    """The one colour of a key in a state."""
    colours = LIGHT if light else DARK
    if main:
        return QColor(colours["accent_over" if state != "rest" else "accent"])
    return QColor(colours["field" if state == "rest" else "field_over"])


def paint_key(painter, box, light, state="rest", main=False, radius=9.0, enabled=True):
    """One key in `box` (SHADE_ROOM px at its foot stay free). A radius of half its height makes it round."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    key = QRectF(box).adjusted(0, 0, 0, -SHADE_ROOM)
    if radius < key.height() / 2 - .5:
        radius = CORNER
    painter.setBrush(fill_of(light, main and enabled, state if enabled else "rest"))
    if not enabled:
        painter.setOpacity(.55)
    painter.drawRoundedRect(key, radius, radius)
    painter.restore()
    return key


def ink(light, main=False, enabled=True):
    if not enabled:
        return QColor("#a4a9b1" if light else "#5d626a")
    if main:
        return QColor("#ffffff")
    return QColor("#22262c" if light else "#e9ebef")


def key_state(button):
    if button.isDown() or (isinstance(button, QToolButton) and button.menu() is not None
                           and button.property("_menuOpen")):
        return "down"
    return "over" if button.underMouse() else "rest"


class KeySkin(QObject):
    """Paints a button as a key in place of its own look: the face, then its symbol and words."""

    def __init__(self, button, main=False, radius=9.0, font=None, align=Qt.AlignmentFlag.AlignCenter):
        super().__init__(button)
        self.button, self.main, self.radius, self.font, self.align = button, main, radius, font, align
        button.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        button.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.installEventFilter(self)
        menu = button.menu() if isinstance(button, QToolButton) else None
        if menu is not None:
            menu.aboutToShow.connect(lambda: self._menu(True))
            menu.aboutToHide.connect(lambda: self._menu(False))

    def _menu(self, shown):
        self.button.setProperty("_menuOpen", shown)
        self.button.update()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in (QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            watched.update()
        if kind != QEvent.Type.Paint:
            return False
        self.paint(watched)
        return True

    def paint(self, button):
        light = getattr(button.window(), "_theme_is_light", False)
        main = self.main or (button.isCheckable() and button.isChecked())
        enabled = button.isEnabled()
        state = key_state(button)
        painter = QPainter(button)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        face = paint_key(painter, QRectF(button.rect()), light, state, main, self.radius, enabled)
        colour = ink(light, main, enabled)
        if button.property("danger") and enabled and not main:
            colour = QColor("#c93c34" if light else "#ff7b72")
        text = button.text()
        icon = button.icon()
        style = button.toolButtonStyle() if isinstance(button, QToolButton) else None
        if style == Qt.ToolButtonStyle.ToolButtonIconOnly and not icon.isNull():
            text = ""
        has_menu = isinstance(button, QToolButton) and button.menu() is not None
        font = QFont(self.font) if self.font is not None else QFont(button.font())
        if self.font is None:
            font.setFamily("Segoe UI")
            font.setPixelSize(12)
            font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        size = button.iconSize() if not icon.isNull() else QSize(0, 0)
        gap = 7 if text and not icon.isNull() else 0
        arrow = 12 if has_menu else 0
        width = size.width() + gap + (metrics.horizontalAdvance(text) if text else 0) + arrow
        area = face.adjusted(12, 0, -12, 0) if self.align != Qt.AlignmentFlag.AlignCenter else face
        x = area.left() if self.align == Qt.AlignmentFlag.AlignLeft else area.center().x() - width / 2
        x = max(face.left() + 6, x)
        middle = face.center().y()
        if not icon.isNull():
            mode = QIcon.Mode.Normal if enabled else QIcon.Mode.Disabled
            pixmap = icon.pixmap(size, button.devicePixelRatioF(), mode)
            if main or not enabled or button.property("tintIcon"):
                tinted = pixmap.copy()
                tint = QPainter(tinted)
                tint.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
                tint.fillRect(tinted.rect(), colour)
                tint.end()
                pixmap = tinted
            painter.drawPixmap(QPointF(x, middle - size.height() / 2), pixmap)
            x += size.width() + gap
        if text:
            painter.setPen(colour)
            room = face.right() - 6 - arrow - x
            shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, max(0, int(room)))
            painter.drawText(QRectF(x, face.top(), max(0.0, room), face.height()),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, shown)
            x += metrics.horizontalAdvance(shown)
        if has_menu:
            painter.setPen(QPen(colour, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            tip = QPointF(min(face.right() - 10, x + 9), middle + 1.5)
            chevron = QPainterPath(tip + QPointF(-3.5, -3))
            chevron.lineTo(tip)
            chevron.lineTo(tip + QPointF(3.5, -3))
            painter.drawPath(chevron)
        painter.end()


def fit_width(button, extra=0):
    """Wide enough for the key's symbol, words and menu mark (a key paints its own words, so the button's
    own size hint does not know them)."""
    font = QFont("Segoe UI")
    font.setPixelSize(12)
    font.setWeight(QFont.Weight.DemiBold)
    from PySide6.QtGui import QFontMetrics
    text = button.text()
    icon_only = isinstance(button, QToolButton) and button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly \
        and not button.icon().isNull()
    width = 0 if icon_only else QFontMetrics(font).horizontalAdvance(text)
    if not button.icon().isNull():
        width += button.iconSize().width() + (7 if width else 0)
    if isinstance(button, QToolButton) and button.menu() is not None:
        width += 14
    button.setMinimumWidth(round(width + 28 + extra))
    return button.minimumWidth()


def skin(button, main=False, radius=9.0, font=None, align=Qt.AlignmentFlag.AlignCenter):
    """Give a button the key look (once)."""
    current = getattr(button, "_key_skin", None)
    if current is not None:
        current.main, current.radius, current.align = main, radius, align
        if font is not None:
            current.font = font
        button.update()
        return current
    button._key_skin = KeySkin(button, main, radius, font, align)
    return button._key_skin
