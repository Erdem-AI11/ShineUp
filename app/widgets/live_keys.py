"""The live desk's buttons as keys, the same keys as the editor's top line (see editor_chrome.KeyShade).

A soft body lit along its top edge, standing 2 px up on its side, with a short soft shade under it by day
(none at night: a dark shade on the night's ground reads as a black rim). The one main key of the desk
is filled with the sky blue. Each key paints the whole of itself inside its own box, over nothing of its
own, so no square or band can show round it."""
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QToolButton

SKY_TOP, SKY_FOOT, SKY_DOWN, SKY_SIDE = "#46b6ee", "#2190cf", "#1f86c2", "#176c9e"
ACCENT = "#1f86c2"
SHADE_ROOM = 3          # kept free under each key for its shade


def faces(light, main, state):
    """The face's top and foot colours, its lit top edge and its side, for a key in a state."""
    if main:
        top, foot = QColor(SKY_TOP), QColor(SKY_FOOT)
        if state == "over":
            top, foot = top.lighter(108), foot.lighter(108)
        elif state == "down":
            top, foot = QColor(SKY_DOWN), QColor("#2a95d2")
        return top, foot, QColor(255, 255, 255, 120), QColor(SKY_SIDE)
    if light:
        table = {"rest": ("#ffffff", "#e9edf2"), "over": ("#ffffff", "#f0f3f7"), "down": ("#e1e6ec", "#eef1f5")}
        rim, side = QColor(255, 255, 255, 255), QColor("#c7cfda")
    else:
        table = {"rest": ("#2e333c", "#22262d"), "over": ("#383e48", "#2a2f37"), "down": ("#1b1e24", "#23272e")}
        rim, side = QColor(255, 255, 255, 60), QColor("#16191e")
    top, foot = table[state]
    return QColor(top), QColor(foot), rim, side


def paint_key(painter, box, light, state="rest", main=False, radius=9.0, enabled=True):
    """One key in `box` (its shade drawn into the last SHADE_ROOM px under it)."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    key = QRectF(box).adjusted(0, 0, 0, -SHADE_ROOM)
    radius = min(radius, key.height() / 2)
    if not enabled:
        # A key that cannot be used lies flat, a faint field only.
        painter.setBrush(QColor(0, 0, 0, 12) if light else QColor(255, 255, 255, 10))
        painter.drawRoundedRect(key.adjusted(0, 2, 0, 0), radius, radius)
        painter.restore()
        return
    top, foot, rim, side = faces(light, main, state)
    face = key.adjusted(0, 2, 0, 0) if state == "down" else key.adjusted(0, 0, 0, -2)
    if light and state != "down":
        drop = 2.4 if state == "over" else 1.6
        # A round key's shade is a short soft ellipse under its middle, not a band as wide as the key
        # (that read as a grey smudge under the circle).
        round_key = radius >= key.height() / 2 - .5
        inset = key.width() * .22 if round_key else 3
        for ring in (3, 2, 1):
            tone = QColor(SKY_DOWN) if main else QColor(30, 46, 72)
            tone.setAlpha((14 if main else 9) if round_key else (22 if main else 15))
            painter.setBrush(tone)
            spread = ring * .9
            shade = QRectF(key.left() + inset - spread * .5, key.bottom() - 10,
                           key.width() - 2 * inset + spread, 10 + drop + spread * .6)
            if round_key:
                painter.drawEllipse(shade)
            else:
                painter.drawRoundedRect(shade, radius, radius)
    if state != "down":
        painter.setBrush(side)
        painter.drawRoundedRect(key, radius, radius)
    fill = QLinearGradient(face.topLeft(), face.bottomLeft())
    fill.setColorAt(0, top)
    fill.setColorAt(1, foot)
    painter.setBrush(fill)
    painter.drawRoundedRect(face, radius, radius)
    if state != "down":
        gone = QColor(rim)
        gone.setAlpha(0)
        edge = QLinearGradient(face.topLeft(), face.bottomLeft())
        edge.setColorAt(0, rim)
        edge.setColorAt(.35, gone)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(edge, 1))
        painter.drawRoundedRect(face.adjusted(.5, .5, -.5, -.5), radius - .5, radius - .5)
    painter.restore()
    return face


def ink(light, main=False, enabled=True):
    if main:
        return QColor("#ffffff")
    if not enabled:
        return QColor("#a4a9b1" if light else "#5d626a")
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
        if face is None:
            face = QRectF(button.rect()).adjusted(0, 2, 0, -SHADE_ROOM)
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
