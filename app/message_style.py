"""Every question and notice window (QMessageBox, QInputDialog) as a Shine Up card.

Plain message boxes looked like bare Windows panels next to the import windows: flat text buttons,
no frame. One application-wide event filter gives all of them, wherever they are made, the same
rounded card, a title line and real buttons, following the light or dark theme.
"""
from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QInputDialog, QLabel, QMessageBox

from app.import_dialogs import colors_for

SHADOW = 1        # no painted shadow round the card: it showed as a dark halo
TITLE_ROOM = 34


def _theme_source(box):
    parent = box.parentWidget()
    if parent is not None:
        return parent
    return QApplication.activeWindow()


def _style_sheet(c):
    from app.import_dialogs import combo_arrow
    arrow = combo_arrow(c)
    return f"""
        QMessageBox, QInputDialog {{ background: transparent; }}
        QLabel {{ color: {c['ink']}; background: transparent; font-size: 10.5pt; }}
        QLabel#cardBoxTitle {{ font-size: 12pt; font-weight: 600; }}
        QPushButton {{ background: transparent; color: {c['ink']}; border: 1px solid {c['line']};
            border-radius: 3px; padding: 6px 18px; min-width: 64px; min-height: 18px; max-height: 18px;
            font-size: 9.5pt; }}
        QPushButton:hover {{ background: {c['pick']}; border-color: {c['muted']}; }}
        QPushButton:focus {{ border-color: {c['accent_hi']}; }}
        QPushButton:default {{ background: {c['accent']}; color: white; border: 1px solid {c['accent']};
            font-weight: 600; }}
        QPushButton:default:hover {{ background: {c['accent_hi']}; border-color: {c['accent_hi']}; }}
        QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{ background: {c['card']}; color: {c['ink']};
            border: 1px solid {c['line']}; border-radius: 3px; padding: 5px 8px; font-size: 10pt;
            selection-background-color: {c['accent']}; }}
        QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {c['accent_hi']}; }}
        QComboBox::drop-down {{ border: 0; width: 26px; background: transparent; }}
        QComboBox::down-arrow {{ image: url({arrow}); width: 12px; height: 12px; }}
        QAbstractSpinBox {{ padding: 5px 28px; qproperty-alignment: AlignCenter; }}
        QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{ border: 0;
            background: transparent; width: 26px; subcontrol-origin: border; subcontrol-position: center right; }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: center left; }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({arrow.replace("chevron-down", "plus")}); width: 12px; height: 12px; }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({arrow.replace("chevron-down", "minus")}); width: 12px; height: 12px; }}
        QComboBox QAbstractItemView {{ background: {c['back']}; color: {c['ink']}; border: 1px solid {c['line']};
            selection-background-color: {c['pick']}; }}
        QCheckBox {{ color: {c['ink']}; background: transparent; }}
    """


class MessageCards(QObject):
    def eventFilter(self, obj, event):
        kind = event.type()
        if not isinstance(obj, (QMessageBox, QInputDialog)):
            return False
        if kind == QEvent.Type.Polish and not obj.property("shineCard"):
            self.dress(obj)
        elif kind == QEvent.Type.Paint and obj.property("shineCard"):
            self.paint(obj)
        elif kind in (QEvent.Type.Resize, QEvent.Type.Show) and obj.property("shineCard"):
            self.place_title(obj)
            if kind == QEvent.Type.Show:
                round_corners(obj)
                self.centre(obj)
        return False

    def dress(self, box):
        box.setProperty("shineCard", True)
        colors = colors_for(_theme_source(box))
        # Kept on the Qt object: a box made inside QMessageBox.warning() has no lasting Python wrapper.
        box.setProperty("shineBack", colors["back"])
        box.setProperty("shineLine", colors["line"])
        # The box is already a real window by now, so it cannot turn see-through (its round
        # corners showed black): it stays solid and Windows 11 rounds its corners instead.
        box.setWindowFlags(box.windowFlags() | Qt.WindowType.FramelessWindowHint)
        box.setStyleSheet(_style_sheet(colors))
        self.line_icon(box, colors)
        title = box.windowTitle().strip()
        if title and title.casefold() != "shine up":
            label = QLabel(title, box)
            label.setObjectName("cardBoxTitle")
            label.setProperty("shineTitle", True)
        layout = box.layout()
        if layout is not None:
            room = TITLE_ROOM if box.findChild(QLabel, "cardBoxTitle") else 0
            layout.setContentsMargins(SHADOW + 24, SHADOW + 20 + room, SHADOW + 24, SHADOW + 18)
            layout.setSpacing(max(layout.spacing(), 12))
        for button in box.findChildren(QObject):
            if hasattr(button, "setCursor") and button.metaObject().className() == "QPushButton":
                button.setCursor(Qt.CursorShape.PointingHandCursor)

    def line_icon(self, box, colors):
        """Qt's round blue icons become a thin ring with its sign, in the ink (red-orange for a warning)."""
        from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
        from PySide6.QtCore import QRectF
        from PySide6.QtWidgets import QMessageBox
        signs = {QMessageBox.Icon.Question: "?", QMessageBox.Icon.Information: "i",
                 QMessageBox.Icon.Warning: "!", QMessageBox.Icon.Critical: "!"}
        sign = signs.get(box.icon()) if isinstance(box, QMessageBox) else None     # a box that asks has no icon
        if sign is None:
            return
        light = QColor(colors["back"]).lightness() > 128
        ink = QColor(("#ea3d14" if light else "#ff5a2e") if sign == "!" else ("#111214" if light else "#eceef0"))
        ratio = box.devicePixelRatioF() or 1.0
        side = 34
        picture = QPixmap(round(side * ratio), round(side * ratio))
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.GlobalColor.transparent)
        p = QPainter(picture)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(ink, 1.6))
        p.drawEllipse(QRectF(2, 2, side - 4, side - 4))
        font = QFont("Georgia")
        font.setPixelSize(19)
        p.setFont(font)
        p.drawText(QRectF(0, 0, side, side - 1), Qt.AlignmentFlag.AlignCenter, sign)
        p.end()
        box.setIconPixmap(picture)

    def place_title(self, box):
        label = box.findChild(QLabel, "cardBoxTitle")
        if label is not None:
            label.setGeometry(SHADOW + 24, SHADOW + 18, max(10, box.width() - 2 * SHADOW - 48), 28)
            label.raise_()

    def centre(self, box):
        parent = box.parentWidget()
        window = parent.window() if parent is not None else QApplication.activeWindow()
        if window is not None and window is not box and window.isVisible():
            frame = window.frameGeometry()
            box.move(frame.center().x() - box.width() // 2, frame.center().y() - box.height() // 2)

    def paint(self, box):
        back, line = box.property("shineBack") or "#17191A", box.property("shineLine") or "#313538"
        p = QPainter(box)
        p.fillRect(box.rect(), QColor(back))
        p.setPen(QPen(QColor(line), 1))
        p.drawRect(QRectF(box.rect()).adjusted(.5, .5, -.5, -.5))
        p.end()


def round_corners(window):
    """Square corners even on Windows 11, which would otherwise round frameless boxes."""
    import sys
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        preference = ctypes.c_int(1)          # DWMWCP_DONOTROUND: square, like the rest of the app
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(int(window.winId())), 33,
                                                   ctypes.byref(preference), ctypes.sizeof(preference))
    except (OSError, AttributeError):
        pass


def install_message_cards(app=None):
    """Once per application: dress every message box and input dialog as a card."""
    app = app or QApplication.instance()
    if app is None or getattr(app, "_shine_message_cards", None) is not None:
        return
    app._shine_message_cards = MessageCards(app)
    app.installEventFilter(app._shine_message_cards)
