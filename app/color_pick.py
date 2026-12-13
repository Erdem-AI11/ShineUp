"""The colour window of Shine Up: Qt's colour dialog with an eyedropper.

`get_color(initial, parent, title)` works like QColorDialog.getColor. Its "Eyedropper" button
fades the dialog away and covers the screen with a still picture of it; a click anywhere,
on the slide, a picture or the app itself, takes that colour. A magnifier shows the pixels
under the pointer and the colour's code. Esc or a right click goes back unchanged.
"""

from PySide6.QtCore import QEventLoop, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QColorDialog, QDialogButtonBox, QPushButton, QWidget

from app.core import msg

ZOOM = 9            # how big one screen pixel is in the magnifier
LOUPE = 61          # how many pixels the magnifier shows across (odd: one in the middle)


def grab_screen(near):
    """A still picture of the screen under `near` (a global point) and that screen's area."""
    screen = QGuiApplication.screenAt(near) or QGuiApplication.primaryScreen()
    return screen.grabWindow(0), screen.geometry()


class EyedropperOverlay(QWidget):
    """Covers one screen with its picture; a click picks the colour under the pointer."""

    def __init__(self, picture, area, parent=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.picture = picture
        self.image = picture.toImage()
        self.setGeometry(area)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.pointer = None
        self.color = None
        self.loop = None

    # -- the colour under a point of this window
    def pixel_at(self, point):
        if self.width() <= 0 or self.height() <= 0 or self.image.isNull():
            return 0, 0
        x = int(point.x() * self.image.width() / self.width())
        y = int(point.y() * self.image.height() / self.height())
        return max(0, min(self.image.width() - 1, x)), max(0, min(self.image.height() - 1, y))

    def color_at(self, point):
        return QColor(self.image.pixelColor(*self.pixel_at(point)))

    # -- running it
    def pick(self):
        """Shows the overlay and waits: the colour clicked, or None."""
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.loop = QEventLoop()
        self.loop.exec()
        self.hide()
        return self.color

    def finish(self, color):
        self.color = color
        if self.loop is not None:
            self.loop.quit()

    def mouseMoveEvent(self, event):
        self.pointer = event.position()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.finish(self.color_at(event.position()))
        else:
            self.finish(None)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.finish(None)
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.pointer is not None:
            self.finish(self.color_at(self.pointer))

    def closeEvent(self, event):
        self.finish(self.color)
        super().closeEvent(event)

    # -- drawing
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(self.rect(), self.picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_hint(painter)
        if self.pointer is not None:
            self.paint_loupe(painter, self.pointer)
        painter.end()

    def paint_hint(self, painter):
        font = QFont("Segoe UI", 11)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        text = str(msg("Click where you want the colour from · Esc to cancel"))
        width = painter.fontMetrics().horizontalAdvance(text) + 36
        box = QRectF((self.width() - width) / 2, 24, width, painter.fontMetrics().height() + 18)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(16, 17, 22, 215))
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def paint_loupe(self, painter, point):
        size = LOUPE * ZOOM // 3        # a third of the pixels, ZOOM times bigger, fits the circle
        half = size / 2
        # Beside the pointer, away from the screen's edges.
        cx = point.x() + 30 + half if point.x() + 30 + size < self.width() else point.x() - 30 - half
        cy = point.y() + 30 + half if point.y() + 30 + size + 40 < self.height() else point.y() - 30 - half - 40
        circle = QRectF(cx - half, cy - half, size, size)
        clip = QPainterPath()
        clip.addEllipse(circle)
        px, py = self.pixel_at(point)
        span = LOUPE // 3
        source = QRectF(px - span // 2, py - span // 2, span, span)
        painter.save()
        painter.setClipPath(clip)
        painter.fillRect(circle, QColor("#202227"))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(circle, self.image, source)
        cell = size / span
        middle = QRectF(circle.x() + (span // 2) * cell, circle.y() + (span // 2) * cell, cell, cell)
        painter.setPen(QPen(QColor("#ffffff"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(middle)
        painter.setPen(QPen(QColor("#000000"), 1))
        painter.drawRect(middle.adjusted(-2, -2, 2, 2))
        painter.restore()
        color = self.color_at(point)
        painter.setPen(QPen(QColor("#ffffff"), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(circle)
        painter.setPen(QPen(color, 6))
        painter.drawEllipse(circle.adjusted(-4, -4, 4, 4))
        # The colour's code under the magnifier.
        font = QFont("Segoe UI", 10)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        label = color.name().upper()
        width = painter.fontMetrics().horizontalAdvance(label) + 44
        pill = QRectF(cx - width / 2, circle.bottom() + 12, width, 28)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(16, 17, 22, 225))
        painter.drawRoundedRect(pill, 14, 14)
        painter.setBrush(color)
        painter.setPen(QPen(QColor("#ffffff"), 1.5))
        painter.drawEllipse(QPointF(pill.x() + 16, pill.center().y()), 7, 7)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(pill.adjusted(28, 0, -6, 0), Qt.AlignmentFlag.AlignCenter, label)


def pick_screen_color(dialog, grab=None):
    """Hides `dialog` for a moment and lets the user click a colour anywhere on the screen."""
    grab = grab or grab_screen
    dialog.setWindowOpacity(0.0)
    wait = QEventLoop()
    QTimer.singleShot(180, wait.quit)       # let the dialog fade out before the screen is taken
    wait.exec()
    try:
        picture, area = grab(QCursor.pos())
        overlay = EyedropperOverlay(picture, area, dialog)
        color = overlay.pick()
        overlay.deleteLater()
    finally:
        dialog.setWindowOpacity(1.0)
        dialog.raise_()
        dialog.activateWindow()
    return color


def color_dialog(initial, parent=None, title="", grab=None):
    """Qt's colour dialog with an Eyedropper button beside OK and Cancel."""
    dialog = QColorDialog(QColor(initial), parent)
    dialog.setWindowTitle(str(title))
    dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
    buttons = dialog.findChild(QDialogButtonBox)
    dropper = QPushButton(str(msg("Eyedropper")))
    dropper.setObjectName("eyedropper")
    dropper.setToolTip(str(msg("Take a colour from anywhere on the screen")))
    dropper.setAutoDefault(False)

    def take():
        color = pick_screen_color(dialog, grab)
        if color is not None and color.isValid():
            dialog.setCurrentColor(color)
    dropper.clicked.connect(take)
    if buttons is not None:
        buttons.addButton(dropper, QDialogButtonBox.ButtonRole.ActionRole)
    dialog.eyedropper = dropper
    for button in dialog.findChildren(QPushButton):
        if "Pick Screen" in button.text():
            button.hide()           # Qt's own, in English only: the eyedropper replaces it
    return dialog


def get_color(initial, parent=None, title=""):
    """Like QColorDialog.getColor: the colour chosen, or an invalid QColor when cancelled."""
    dialog = color_dialog(initial, parent, title)
    try:
        if dialog.exec() == QColorDialog.DialogCode.Accepted:
            return QColor(dialog.currentColor())
        return QColor()
    finally:
        dialog.deleteLater()
