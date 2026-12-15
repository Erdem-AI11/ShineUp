"""Window-level widgets: splash, loading scene, projector, canvas surface."""
import math
import time

from PySide6.QtCore import (
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    QTimer,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QRegion
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QFrame,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyledItemDelegate,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import RELEASE, brand_logo, brand_scaled, brand_wordmark, msg, set_caption
from app.graphics import paint_flat_logo
from app.touchpad import scroll_pixels, zoom_factor


class StartupSplash(QWidget):
    """The start-up card: a plain dark card with the name and a thin progress line, and a slide
    being edited that leans out over its top right corner, larger than the card can hold."""
    W, H = 640, 400                       # the window, room for the slide to stand out
    CARD = QRectF(0, 72, 540, 300)        # the card itself
    INK, MUTED, EDGE = QColor("#e6e8eb"), QColor("#8d929a"), QColor("#303236")
    ACCENT = QColor("#a58bc9")

    def __init__(self, screen):
        flags = (Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.mark = brand_wordmark().copy(8, 26, 296, 242)
        self.marks = {}
        self.step = 0
        self.status = ""          # set while a new version comes in before the window opens
        self.percent = None       # that download's progress, 0-100
        self.skip_button = None
        area = screen.availableGeometry()
        self.zoom = min(1, area.width() * .8 / self.W, area.height() * .8 / self.H)
        self.setFixedSize(round(self.W * self.zoom), round(self.H * self.zoom))
        # The card, not the whole window, sits in the middle of the screen.
        card_centre = (self.CARD.center() * self.zoom).toPoint()
        self.move(area.center() - card_centre)

    def closeEvent(self, event):
        event.ignore()

    def advance(self, step):
        self.step = step
        self.repaint()

    def show_update(self, status, percent=None, skip=None):
        """A new version is downloaded and installed before Shine Up opens: what is happening, its
        progress on the line along the card's foot and, with `skip`, a "Skip this time" button."""
        self.status, self.percent = status, percent
        if skip is not None and self.skip_button is None:
            # The card takes clicks only now; until then it lets them through to the desktop.
            self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, False)
            self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, False)
            button = QPushButton(str(msg("Skip this time")), self)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet("QPushButton { background: transparent; border: 1px solid #3a3d42; color: #c8ccd2;"
                                 " padding: 4px 12px; font: 12px 'Segoe UI'; }"
                                 " QPushButton:hover { background: #2a2c30; color: #ffffff; }")
            button.adjustSize()
            card = self.CARD
            button.move(round((card.right() - 24) * self.zoom) - button.width(),
                        round((card.bottom() - 58) * self.zoom) - button.height() // 2)
            button.clicked.connect(skip)
            self.skip_button = button
            self.show()
            button.show()
        elif skip is None and self.skip_button is not None:
            self.skip_button.hide()
        self.repaint()

    # ----- the slide that stands out ----------------------------------------------------------
    def paint_slide(self, p, centre, angle, front):
        w, h = 300.0, 169.0
        p.save()
        p.translate(centre)
        p.rotate(angle)
        sheet = QRectF(-w / 2, -h / 2, w, h)
        # A soft shadow under the sheet, falling down and to the left (light from the top right).
        p.setPen(Qt.PenStyle.NoPen)
        for ring in range(14, 0, -2):
            p.setBrush(QColor(0, 0, 0, 9 if front else 6))
            p.drawRect(sheet.translated(-4, 10).adjusted(-ring, -ring, ring, ring))
        if not front:
            # The slide behind: the next one in the deck, dark, only its outline and a few lines.
            p.setBrush(QColor("#25272b"))
            p.setPen(QPen(QColor("#3a3d42"), 1))
            p.drawRect(sheet)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#3a3d42"))
            p.drawRect(QRectF(sheet.left() + 22, sheet.top() + 26, 120, 9))
            for row in range(3):
                p.drawRect(QRectF(sheet.left() + 22, sheet.top() + 52 + row * 16, 170 - row * 34, 5))
            p.restore()
            return
        p.setBrush(QColor("#f6f4ef"))
        p.drawRect(sheet)
        left, top = sheet.left(), sheet.top()
        # A small tag and a title, as the deck templates have.
        p.setBrush(QColor("#6f4f88"))
        p.drawRect(QRectF(left + 20, top + 18, 46, 7))
        p.setBrush(QColor("#2a2d33"))
        p.drawRect(QRectF(left + 20, top + 33, 132, 11))
        p.setBrush(QColor("#b9bcc2"))
        p.drawRect(QRectF(left + 20, top + 52, 96, 5))
        # A bar chart in the accent's shades, growing to the right.
        base = top + 146
        p.setPen(QPen(QColor("#c9ccd1"), 1))
        p.drawLine(QPointF(left + 20, base), QPointF(left + 176, base))
        p.setPen(Qt.PenStyle.NoPen)
        heights = (26, 40, 34, 58, 72)
        shades = ("#d9cfe9", "#c3b2dc", "#ad95cd", "#8a6bb0", "#6f4f88")
        for i, (height, shade) in enumerate(zip(heights, shades)):
            p.setBrush(QColor(shade))
            p.drawRect(QRectF(left + 26 + i * 30, base - height, 20, height))
        # A picture block on the right, chosen in the editor: dashed frame and square handles.
        picture = QRectF(left + 196, top + 70, 84, 76)
        p.setBrush(QColor("#d4d7dc"))
        p.drawRect(picture)
        p.setBrush(QColor("#eef0f2"))
        p.drawEllipse(QPointF(picture.right() - 18, picture.top() + 16), 7, 7)
        hill = QPainterPath(QPointF(picture.left(), picture.bottom()))
        hill.lineTo(picture.left() + 32, picture.top() + 38)
        hill.lineTo(picture.left() + 58, picture.bottom())
        hill.closeSubpath()
        p.setBrush(QColor("#bfc3c9"))
        p.drawPath(hill)
        frame = picture.adjusted(-4, -4, 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#7c5fa8"), 1, Qt.PenStyle.DashLine))
        p.drawRect(frame)
        p.setPen(QPen(QColor("#7c5fa8"), 1))
        p.setBrush(QColor("#ffffff"))
        for x in (frame.left(), frame.center().x(), frame.right()):
            for y in (frame.top(), frame.center().y(), frame.bottom()):
                if x != frame.center().x() or y != frame.center().y():
                    p.drawRect(QRectF(x - 3, y - 3, 6, 6))
        p.restore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(self.zoom, self.zoom)
        card = self.CARD
        # The card: flat, square, one thin edge.
        p.fillRect(card, QColor("#191a1d"))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(QPen(self.EDGE, 1))
        p.drawRect(card.adjusted(0, 0, -1, -1))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # The slides: the next one behind, the open one in front, both leaning out past the corner.
        self.paint_slide(p, QPointF(452, 168), -9, False)
        self.paint_slide(p, QPointF(478, 140), -4, True)
        # Name and version, top left.
        ratio = self.devicePixelRatioF() * self.zoom
        if ratio not in self.marks:
            self.marks[ratio] = brand_scaled(self.mark, 30, 30, ratio)
        mark = self.marks[ratio]
        mw, mh = mark.width() / mark.devicePixelRatio(), mark.height() / mark.devicePixelRatio()
        p.drawPixmap(QRectF(card.left() + 32, card.top() + 34 + (30 - mh) / 2, mw, mh), mark, QRectF(mark.rect()))
        title = QFont("Segoe UI")
        title.setPixelSize(24)
        title.setWeight(QFont.Weight.DemiBold)
        p.setFont(title)
        p.setPen(self.INK)
        p.drawText(QRectF(card.left() + 72, card.top() + 30, 220, 38), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "Shine Up")
        small = QFont("Segoe UI")
        small.setPixelSize(12)
        p.setFont(small)
        p.setPen(self.MUTED)
        p.drawText(QRectF(card.left() + 32, card.top() + 78, 220, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   str(msg("Presentation software for Windows")))
        from app.about import release_label
        p.drawText(QRectF(card.left() + 32, card.top() + 96, 220, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   str(msg("Version {0}", release_label(RELEASE))))
        # What is happening, and a thin line along the card's foot that fills as start-up goes on.
        p.setPen(self.INK)
        p.drawText(QRectF(card.left() + 32, card.bottom() - 50, 340, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.status or str(msg("Preparing your workspace")))
        p.setPen(self.MUTED)
        tiny = QFont("Segoe UI")
        tiny.setPixelSize(10)
        p.setFont(tiny)
        p.drawText(QRectF(card.left() + 32, card.bottom() - 30, 300, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "© 2026 Erdem Corporation")
        track = QRectF(card.left() + 1, card.bottom() - 3, card.width() - 2, 2)
        p.fillRect(track, QColor("#2a2c30"))
        done = self.percent / 100 if self.percent is not None else max(0, min(4, self.step)) / 4
        p.fillRect(QRectF(track.left(), track.top(), track.width() * max(0, min(1, done)), 2), self.ACCENT)
        p.end()

class SphereLogo(QLabel):
    def __init__(self, diameter=36, parent=None):
        super().__init__(parent)
        self.logo = brand_logo()
        self.diameter = diameter
        self.setFixedSize(diameter + 10, diameter + 14)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(5, 1, self.diameter, self.diameter)
        paint_flat_logo(painter, self.logo, rect)


class LoadingScene(QWidget):
    def __init__(self,parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.mark = brand_logo()
        self.caption = "Preparing your workspace"
        self.started = time.monotonic()
        self.motion = QTimer(self)
        self.motion.setInterval(32)
        self.motion.timeout.connect(self.update)
        self.animated = True

    def present(self,caption,animated):
        self.caption = caption
        self.setAccessibleName(str(msg(caption)))
        self.animated = animated
        self.started = time.monotonic()
        self.show()
        self.raise_()
        if animated:
            self.motion.start()
        else:
            self.motion.stop()
        self.update()

    def hideEvent(self,event):
        self.motion.stop()
        super().hideEvent(event)

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w,h = self.width(),self.height()
        light = getattr(self.window(),"_theme_is_light",False)
        p.fillRect(self.rect(), QColor("#f6f7f8" if light else "#191a1d"))
        center = QPointF(w / 2, h / 2)
        p.drawPixmap(QRectF(center.x()-16, center.y()-63, 32, 32), self.mark, QRectF(self.mark.rect()))
        p.setPen(QPen(QColor("#77638d" if light else "#b7a7c7"), 2.5, Qt.SolidLine, Qt.RoundCap))
        angle = int((time.monotonic()-self.started)*240) if self.animated else 0
        p.drawArc(QRectF(center.x()-9, center.y()-9, 18, 18), -16*angle, 16*230)
        p.setPen(QColor("#444850" if light else "#d1d4db"))
        p.drawText(QRectF(0, center.y()+18, w, 30), Qt.AlignCenter, str(msg(self.caption)))


class LiveSlideDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.data(Qt.UserRole + 1):
            rect = option.rect.adjusted(3, 0, -3, -2)
            painter.save()
            painter.setPen(QPen(QColor("#a688c4"), 2))
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
            painter.restore()


class SlideListWidget(QListWidget):
    orderChanged = Signal()

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

    def dropEvent(self, event):
        super().dropEvent(event)
        self.orderChanged.emit()


def sharp_scaled(pixmap, widget, size):
    """pixmap fitted into size (logical pixels) at the screen's real pixel density.

    Scaling to the logical size on a 125 % / 150 % display leaves Windows to stretch the
    picture again, which blurs it: this scales once, to the real pixels, instead."""
    ratio = max(1.0, widget.devicePixelRatioF())
    target = QSize(max(1, round(size.width() * ratio)), max(1, round(size.height() * ratio)))
    scaled = pixmap.scaled(target, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    scaled.setDevicePixelRatio(ratio)
    return scaled


class ImageView(QLabel):
    def __init__(self, message):
        super().__init__()
        self.original = QPixmap()
        self.message = message
        self.is_black = False
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(220)
        self.setStyleSheet("""
            QLabel {
                background: #080D15;
                color: #718096;
                border: 1px solid #263449;
                border-radius: 8px;
            }
        """)
        set_caption(self, 'setText', message)

    def set_image(self, path):
        self.original = QPixmap(str(path)) if path else QPixmap()
        self.is_black = False
        self.refresh()

    def set_blackout(self, enabled, white=False):
        self.is_black = enabled
        if enabled:
            self.setPixmap(QPixmap())
            set_caption(self, 'setText', "")
            self.setStyleSheet(f"background: {'#ffffff' if white else '#000000'}; border: 0;")
        else:
            self.setStyleSheet("""
                QLabel {
                    background: #080D15;
                    color: #718096;
                    border: 1px solid #263449;
                    border-radius: 8px;
                }
            """)
            self.refresh()

    def refresh(self):
        if self.is_black:
            return
        if self.original.isNull():
            self.setPixmap(QPixmap())
            set_caption(self, 'setText', self.message)
            return
        set_caption(self, 'setText', "")
        self.setPixmap(sharp_scaled(self.original, self, self.contentsRect().size()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh()

    def event(self, event):
        # Moved to a screen with other scaling (a laptop and a TV side by side): redraw sharp there.
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            QTimer.singleShot(0, self.refresh)
        return super().event(event)


class ProjectorWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        )
        set_caption(self, 'setWindowTitle', msg("Shine Up · {0}", msg("Projector")))
        self.setWindowIcon(QIcon(brand_logo()))
        self.pixmap = QPixmap()
        self.is_black = False
        self.loading = False
        # Draws the slide again for this window's real size. Windows sets a full-screen window's
        # size and scaling a moment after it opens on a 4K screen: until the slide was drawn again
        # it stayed at the earlier, smaller size, stretched and soft.
        self.redraw = None
        self.redraw_timer = QTimer(self)
        self.redraw_timer.setSingleShot(True)
        self.redraw_timer.setInterval(120)
        self.redraw_timer.timeout.connect(lambda: self.redraw and self.isVisible() and self.redraw())

        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("background: #000000;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)
        self.setStyleSheet("background: #000000;")

        self.loading_scene = LoadingScene(self)
        self.loading_scene.hide()

    def set_image(self, path):
        self.loading_scene.hide()
        self.loading = False
        self.pixmap = QPixmap(str(path)) if path else QPixmap()
        self.is_black = False
        set_caption(self.label, 'setText', "")
        self.label.setStyleSheet("background: #000000;")
        self.refresh()

    def set_blackout(self, enabled, white=False):
        self.is_black = enabled
        self.blank_white = bool(enabled and white)
        self.refresh()
        if not enabled:
            self.redraw_timer.start()    # the screen may have changed while it was dark

    def refresh(self):
        if self.loading:
            return

        if self.is_black or self.pixmap.isNull():
            self.label.setPixmap(QPixmap())
            set_caption(self.label, 'setText', "")
            white = self.is_black and getattr(self, "blank_white", False)
            self.label.setStyleSheet(f"background: {'#ffffff' if white else '#000000'};")
            return

        set_caption(self.label, 'setText', "")
        self.label.setStyleSheet("background: #000000;")
        self.label.setPixmap(sharp_scaled(self.pixmap, self.label, self.label.size()))

    def event(self, event):
        # The projector usually sits on another screen, often with other scaling than the laptop.
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            QTimer.singleShot(0, self.refresh)
            self.redraw_timer.start()
        return super().event(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.loading_scene.setGeometry(self.rect())
        self.refresh()
        self.redraw_timer.start()



class FormattingScrollArea(QScrollArea):
    def wheelEvent(self, event):
        bar = self.horizontalScrollBar()
        delta = event.pixelDelta().y() or event.angleDelta().y()
        if delta and bar.maximum() > 0:
            bar.setValue(bar.value() - delta)
            event.accept()
        else:
            super().wheelEvent(event)


class GlassCommands(QFrame):
    def resizeEvent(self,event):
        from PySide6.QtGui import QRegion
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()),13,13)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 13, 13)
        painter.setClipPath(clip)
        from PySide6.QtGui import QLinearGradient
        tint = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
        light = getattr(self.window(),"_theme_is_light",False)
        tint.setColorAt(0,QColor("#fafafa" if light else "#27292d"))
        tint.setColorAt(1,QColor("#ebecee" if light else "#1b1c20"))
        painter.fillPath(clip, tint)
        painter.setPen(QColor(210, 218, 231, 110))
        painter.drawPath(clip)


class LogoButton(QToolButton):
    MARK = 21  # the mark's longer side, px

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAutoFillBackground(False)
        self.progress = 0.0
        # Cropped to the mark's own edges, so it sits truly centred in the button.
        self.symbol = brand_wordmark().copy(8, 26, 296, 242)
        self.marks = {}   # pixel ratio -> the mark shrunk for it
        self.setFixedSize(42, 48)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.rotate(360 * self.progress)
        ratio = self.devicePixelRatioF()
        if ratio not in self.marks:
            self.marks[ratio] = brand_scaled(self.symbol, self.MARK, self.MARK, ratio)
        mark = self.marks[ratio]
        width, height = mark.width() / mark.devicePixelRatio(), mark.height() / mark.devicePixelRatio()
        painter.drawPixmap(QRectF(-width / 2, -height / 2, width, height), mark, QRectF(mark.rect()))


class StudioBackdrop(QWidget):
    def paint_field(self, painter, origin):
        light = getattr(self.window(), "_theme_is_light", False)
        painter.fillRect(QRect(-origin.x(), -origin.y(), self.width(), self.height()),
                         QColor("#e9ebee" if light else "#121315"))

    def paintEvent(self, event):
        painter = QPainter(self)
        self.paint_field(painter, QPoint())


def hairline(widget):
    """A pen width of one whole screen pixel, so a thin edge stays sharp at 125 % or 150 % scaling."""
    ratio = widget.devicePixelRatioF() or 1.0
    return max(1, round(ratio)) / ratio


class RoundedCard(QFrame):
    """A rounded card with a thin edge, painted smoothly (style sheet corners come out jagged)."""
    RADIUS = 10

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        light = getattr(self.window(), "_theme_is_light", False)
        width = hairline(self)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(width / 2, width / 2, -width / 2, -width / 2),
                            self.RADIUS, self.RADIUS)
        painter.fillPath(path, QColor("#f7f8f9" if light else "#191a1d"))
        painter.setPen(QPen(QColor("#d9dce0" if light else "#303236"), width))
        painter.drawPath(path)


class PanelTab(QPushButton):
    """A side panel's page switch: plain text; the open one has a short accent bar under it, as the
    document tabs do (drawn by hand: style sheet borders come out washed out on the light theme)."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            light = getattr(self.window(), "_theme_is_light", False)
            painter = QPainter(self)
            painter.fillRect(QRectF(0, self.height() - 2, self.width(), 2), QColor("#6f4f88" if light else "#a58bc9"))
            painter.end()


class PanelTabRow(QWidget):
    """The row of page switches at a side panel's top, set off from the page by one thin line."""

    def paintEvent(self, event):
        light = getattr(self.window(), "_theme_is_light", False)
        width = hairline(self)
        painter = QPainter(self)
        painter.fillRect(QRectF(0, self.height() - width, self.width(), width), QColor("#d9dce0" if light else "#303236"))
        painter.end()


class FrostedSidebar(QFrame):
    """The editor's side panels: flat, square, flush with the editing area's edges, set off from the
    slide by one thin line on their inner side, as in desktop editors."""
    side = "left"

    def paintEvent(self, event):
        painter = QPainter(self)
        light = getattr(self.window(), "_theme_is_light", False)
        area = QRectF(self.rect())
        painter.fillRect(area, QColor("#f7f8f9" if light else "#191a1d"))
        width = hairline(self)
        x = area.width() - width if self.side == "left" else 0
        painter.fillRect(QRectF(x, 0, width, area.height()), QColor("#d9dce0" if light else "#303236"))


def studio_tool(parent, key, caption, callback):
    button = QToolButton(parent)
    set_caption(button, "setToolTip", msg(caption))
    set_caption(button, "setAccessibleName", msg(caption))
    icon = QPixmap(24, 24)
    icon.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(135, 142, 154) if key == "home" else QColor(244, 244, 253), 1.8))
    if key == "pencil":
        painter.drawLine(5, 18, 17, 6)
        painter.drawLine(8, 20, 20, 8)
        painter.drawLine(17, 6, 20, 8)
        painter.drawLine(5, 18, 4, 21)
        painter.drawLine(4, 21, 8, 20)
    elif key == "rectangle":
        painter.drawRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
    elif key == "ellipse":
        painter.drawEllipse(QRectF(3, 4, 18, 16))
    elif key == "home":
        for x, y, u, v in ((3,11,12,3),(12,3,21,11),(5,10,5,20),(5,20,19,20),(19,20,19,10)):
            painter.drawLine(x,y,u,v)
    else:
        painter.drawEllipse(QRectF(3, 3, 18, 18))
        painter.setBrush(QColor(235, 229, 249))
        painter.drawPie(QRectF(5, 5, 14, 14), 90*16, 180*16)
    painter.end()
    button.setIcon(QIcon(icon))
    button.setFixedSize(40, 32)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setStyleSheet("QToolButton {background:rgb(48,51,63);border:1px solid rgb(91,94,111);border-radius:15px;}"
                         "QToolButton:hover {background:rgb(84,74,105);border-color:rgb(190,166,232);}")
    button.clicked.connect(callback)
    return button


class CanvasSurface(QFrame):
    zoomChanged = Signal(float)
    zoom = 1.
    pan = QPointF()            # slide offset from the centred position while zoomed in
    MIN_ZOOM, MAX_ZOOM = .5, 3.

    def wheelEvent(self,event):
        # Ctrl+wheel is also what Windows sends for a touchpad pinch.
        if event.modifiers() & Qt.ControlModifier:
            anchor = self.mapFromGlobal(event.globalPosition().toPoint())
            self.zoom_at(self.zoom*zoom_factor(event), anchor)
        elif self.zoom > 1:
            move = scroll_pixels(event)
            if event.modifiers() & Qt.ShiftModifier and not move.x():
                move = QPointF(move.y(), 0)
            self.pan += move
            self.fit_slide()
        else:
            return super().wheelEvent(event)
        event.accept()

    def event(self,event):
        if event.type() == QEvent.Type.NativeGesture:
            gesture = event.gestureType()
            anchor = self.mapFromGlobal(event.globalPosition().toPoint())
            if gesture == Qt.NativeGestureType.ZoomNativeGesture:
                event.accept()
                self.zoom_at(self.zoom*(1+event.value()), anchor)
                return True
            if gesture == Qt.NativeGestureType.SmartZoomNativeGesture:
                event.accept()
                self.zoom_at(1 if self.zoom != 1 else 2, anchor)
                return True
            if gesture == Qt.NativeGestureType.PanNativeGesture:
                self.pan += event.delta()
                event.accept()
                self.fit_slide()
                return True
        return super().event(event)

    def zoom_at(self, zoom, anchor=None):
        """Zoom to `zoom`, keeping the slide point under `anchor` in place."""
        if not hasattr(self, "canvas"):
            return
        zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, round(zoom, 4)))
        if abs(zoom-1) < .04 or (self.zoom-1)*(zoom-1) < 0:
            zoom = 1.   # pause at the fitted size when a pinch passes through it
        if zoom == self.zoom:
            return
        box = QRectF(self.canvas.geometry())
        anchor = QPointF(anchor if anchor is not None else self.rect().center())
        fx = (anchor.x()-box.x())/max(1., box.width())
        fy = (anchor.y()-box.y())/max(1., box.height())
        self.zoom = zoom
        size = self.fitted_size()*zoom
        centred = QRectF(self.rect()).center()-QPointF(size.width()/2, size.height()/2)
        wanted = anchor-QPointF(fx*size.width(), fy*size.height())
        self.pan = wanted-centred
        self.fit_slide()
        self.zoomChanged.emit(self.zoom)

    def reset_zoom(self):
        self.zoom, self.pan = 1., QPointF()
        self.fit_slide()
        self.zoomChanged.emit(self.zoom)

    def fitted_size(self):
        w = max(1, self.width() - 48)
        h = max(1, self.height() - 48)
        canvas = getattr(self, "canvas", None)
        shape = QSize(getattr(canvas, "slide_w", 960), getattr(canvas, "slide_h", 540))
        return shape.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_slide()

    def showEvent(self, event):
        super().showEvent(event)
        self.fit_slide()

    def fit_slide(self):
        if not hasattr(self, "canvas"):
            return
        center = self.rect().center()
        box = QRect(QPoint(), self.fitted_size()*self.zoom)
        box.moveCenter(center)
        # While the slide is bigger than the view it can be panned, but never past its own edges.
        pan_x = pan_y = 0.
        if box.width() > self.width():
            pan_x = max(self.width()-box.width()-box.x(), min(-box.x(), self.pan.x()))
        if box.height() > self.height():
            pan_y = max(self.height()-box.height()-box.y(), min(-box.y(), self.pan.y()))
        self.pan = QPointF(pan_x, pan_y)
        box.translate(round(pan_x), round(pan_y))
        self.canvas.setGeometry(box)
        self.place_music_badge()
        self.update()

    def moveEvent(self,event):
        super().moveEvent(event)
        self.place_music_badge()

    def place_music_badge(self):
        badge = getattr(self,"music_badge",None)
        if not badge or badge.isHidden() or not hasattr(self,"canvas"):
            return
        visible = self.canvas.geometry().intersected(self.rect())
        pos = self.mapTo(badge.parentWidget(),visible.bottomLeft())
        badge.setGeometry(pos.x(),pos.y()+5,visible.width(),badge.height())
        badge.raise_()

    def paintEvent(self, event):
        if not hasattr(self, "canvas"):
            return
        slide = self.canvas.geometry()
        if slide.contains(event.rect()):
            # Only the slide changed (a pen line, a moved object): the shadow round it is unchanged,
            # and repainting its 17 layers under a big slide made every pen move slow.
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setClipRegion(QRegion(self.rect()).subtracted(QRegion(slide)))   # the slide hides the rest
        rect = QRectF(slide).translated(0, 4)
        for spread in range(17, 0, -1):
            light = getattr(self.window(), "_theme_is_light", False)
            alpha = (1 if spread > 7 else 3) if light else (3 if spread > 7 else 9)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(rect.adjusted(-spread, -spread, spread, spread), spread, spread)


class InlineTextEdit(QTextEdit):
    def wheelEvent(self,event):
        if event.modifiers() & Qt.ControlModifier:
            self.parentWidget().wheelEvent(event)
        else:
            super().wheelEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.parentWidget().release_selection()
            return
        super().keyPressEvent(event)
        event.accept()  # Keep unhandled editing keys from reaching canvas actions.

    def contextMenuEvent(self, event):
        canvas = self.parentWidget()
        point = self.mapTo(canvas, event.pos())
        canvas.finish_inline_edit()
        canvas.open_item_menu(*canvas.scene_position(point), event.globalPos(), canvas.selected)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if (event.reason() != Qt.FocusReason.PopupFocusReason
                and getattr(self.parentWidget(), 'inline_editor', None) is self):
            self.parentWidget().finish_inline_edit()

class LiveIconButton(QPushButton):
    def __init__(self,kind,caption,action):
        super().__init__()
        from PySide6.QtCore import QVariantAnimation
        self.kind = kind
        self.navigation = kind in ("previous","next")
        diameter = 44 if self.navigation or kind=="playback" else 34
        self.setFixedSize(diameter,diameter)
        self.setCheckable(not self.navigation)
        self.setCursor(Qt.PointingHandCursor)
        set_caption(self,"setToolTip",caption)
        set_caption(self,"setAccessibleName",caption)
        self.pulse = QVariantAnimation(self)
        self.pulse.setDuration(240)
        self.pulse.setStartValue(0.0)
        self.pulse.setKeyValueAt(0.32,1.0)
        self.pulse.setEndValue(0.0)
        self.pulse.valueChanged.connect(lambda _:self.update())
        self.clicked.connect(self.animate_press)
        self.clicked.connect(action)

    def animate_press(self):
        if self.window().settings.get("animations_enabled",True):
            self.pulse.stop()
            self.pulse.start()

    def paintEvent(self,event):
        light = getattr(self.window(),"_theme_is_light",True)
        fill,ink,edge = ("#e9eaed","#33363d","#cdd0d6") if light else ("#2b2d32","#dce0e6","#45484f")
        if self.isChecked() or self.kind=="next":
            fill,ink,edge = "#685276","#f4f1f6","#685276"
        if not self.isEnabled():
            fill,ink,edge = ("#f0f1f2","#989ca5","#e2e3e6") if light else ("#25272a","#7d828b","#34363b")
        elif self.underMouse():
            fill = QColor(fill).lighter(108).name()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(self.width()/2,self.height()/2)
        pulse = self.pulse.currentValue() or 0
        scale = 0.93 if self.isDown() else 1-0.09*pulse
        painter.scale(scale,scale)
        radius = self.width()/2-2
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(fill))
        painter.drawEllipse(QPointF(0,0),radius,radius)
        painter.setPen(QPen(QColor(ink),2.2,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        if self.navigation:
            direction = 1 if self.kind=="next" else -1
            painter.translate(direction*pulse*2,0)
            painter.drawLine(-8*direction,0,8*direction,0)
            path = QPainterPath(QPointF(2*direction,-6))
            path.lineTo(8*direction,0)
            path.lineTo(2*direction,6)
            painter.drawPath(path)
        elif self.kind=="playback" and not self.isChecked():
            triangle = QPainterPath(QPointF(-4.5,-7))
            triangle.lineTo(7,0)
            triangle.lineTo(-4.5,7)
            triangle.closeSubpath()
            painter.fillPath(triangle,QColor(ink))
        elif self.kind in ("hold","playback"):
            painter.drawLine(-3,-6,-3,6)
            painter.drawLine(3,-6,3,6)
        else:
            painter.drawRoundedRect(QRectF(-8,-6,16,11),2,2)
            painter.drawLine(-3,8,3,8)
            painter.drawLine(-7,6,7,-7)
        painter.end()


class StudioCue(QWidget):
    @classmethod
    def play(cls, parent, kind, area):
        if not parent.isVisible() or not getattr(parent.window(),"settings",{}).get("animations_enabled",True):
            return
        if area.isEmpty():
            return
        for old in parent.findChildren(cls, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if old.kind == kind:
                old.hide()
                old.deleteLater()
        cls(parent, kind, area)

    def __init__(self, parent, kind, area):
        super().__init__(parent)
        self.kind = kind
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setGeometry(area)
        self.snapshot = parent.grab(area) if kind in ("slide","remove") else None
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(650 if kind == "save" else 490)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.valueChanged.connect(lambda _: self.update())
        self.motion.finished.connect(self.hide)
        self.motion.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.motion.start()

    def paintEvent(self, event):
        t = self.motion.currentValue()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1,1,-1,-1)
        p.setPen(QPen(QColor(161,93,221,round(215*(1-t))),2.6))
        if self.kind == "remove":
            center = r.center()
            p.fillRect(r,QColor(46,32,55,round(65*math.sin(math.pi*t))))
            p.setOpacity((1-t)**.8)
            scale = 1-.45*t*t
            target = QRectF(0,0,r.width()*scale,r.height()*scale)
            target.moveCenter(center)
            p.drawPixmap(target,self.snapshot,QRectF(self.snapshot.rect()))
            p.setOpacity(1)
            glow = QRadialGradient(center,18+55*t)
            glow.setColorAt(0,QColor(234,193,255,round(100*math.sin(math.pi*t))))
            glow.setColorAt(.58,QColor(168,94,218,round(67*(1-t))))
            glow.setColorAt(1,QColor(168,94,218,0))
            p.fillRect(r,glow)
            p.setPen(QPen(QColor(209,151,248,round(150*(1-t))),1.6))
            p.drawEllipse(center,12+55*t,7+18*t)
            for i in range(28):
                angle = i*2.39996
                radius = (12+i%7*6)*math.sin(t*math.pi*.65)
                point = center+QPointF(math.cos(angle)*radius*2.6,math.sin(angle)*radius*.55)
                p.setPen(QPen(QColor(194,123+i%4*15,241,round(215*(1-t))),1.8))
                p.drawLine(point,point+QPointF(3*math.cos(angle),2*math.sin(angle)))
        elif self.kind == "slide":
            inset = 3*(1-t)**2
            card = r.adjusted(inset,inset,-inset,-inset)
            p.fillRect(self.rect(),self.parentWidget().palette().base())
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(card,self.snapshot,QRectF(self.snapshot.rect()))
            p.drawRoundedRect(card,5,5)
        elif self.kind == "group":
            inset = min(4,r.width()/6,r.height()/6)*(1-t)
            length = min(13,r.width()/3,r.height()/3)
            for x,dx in ((r.left(),1),(r.right(),-1)):
                for y,dy in ((r.top(),1),(r.bottom(),-1)):
                    corner = QPointF(x+dx*inset,y+dy*inset)
                    p.drawLine(corner,corner+QPointF(dx*length,0))
                    p.drawLine(corner,corner+QPointF(0,dy*length))
        elif self.kind in ("v","h"):
            vertical = self.kind == "v"
            length = r.height() if vertical else r.width()
            start = (length+38)*t-38
            point = lambda d: QPointF(self.width()/2,d) if vertical else QPointF(d,self.height()/2)
            p.drawLine(point(start),point(start+38))
        elif self.kind == "lock":
            x,y = r.right()-16,r.center().y()
            p.drawEllipse(QPointF(x,y),6+7*t,6+7*t)
            p.drawArc(QRectF(x-3,y-6-2*(1-t),6,8),0,180*16)
            p.drawRoundedRect(QRectF(x-5,y-1,10,7),2,2)
        elif self.kind == "save":
            p.fillRect(r,QColor(150,99,190,round(47*(1-t))))
        p.end()


class ToggleSwitch(QAbstractButton):
    """A pill-shaped on/off switch that looks the same in both themes."""

    def __init__(self, caption=None, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(40, 22)
        if caption is not None:
            set_caption(self, "setAccessibleName", caption)
        self._position = 0.0
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(140)
        self.slide.valueChanged.connect(self._move_knob)
        self.toggled.connect(self._animate)

    def _move_knob(self, value):
        self._position = float(value)
        self.update()

    def _animate(self, checked):
        target = 1.0 if checked else 0.0
        settings = getattr(self.window(), "settings", {})
        self.slide.stop()
        if self.isVisible() and settings.get("animations_enabled", True):
            self.slide.setStartValue(self._position)
            self.slide.setEndValue(target)
            self.slide.start()
        else:
            self._move_knob(target)

    def setChecked(self, checked):
        super().setChecked(checked)
        if self.slide.state() != QVariantAnimation.State.Running:
            self._position = 1.0 if self.isChecked() else 0.0
            self.update()

    def sizeHint(self):
        return QSize(40, 22)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        light = getattr(self.window(), "_theme_is_light", True)
        off_track, off_edge, knob_off = (("#d5d7dc", "#c3c6cc", "#ffffff") if light
                                         else ("#3a3d42", "#4a4e55", "#c9ccd2"))
        on_track = QColor("#7a5a93")
        track = QColor(off_track)
        mix = self._position
        track = QColor.fromRgbF(track.redF() + (on_track.redF() - track.redF()) * mix,
                                track.greenF() + (on_track.greenF() - track.greenF()) * mix,
                                track.blueF() + (on_track.blueF() - track.blueF()) * mix)
        if self.underMouse() and self.isEnabled():
            track = track.lighter(108) if not light else track.darker(104)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.45)
        body = QRectF(1, 1, self.width() - 2, self.height() - 2)
        radius = body.height() / 2
        painter.setPen(QPen(QColor(off_edge), 1) if mix < 0.5 else Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(body, radius, radius)
        if self.hasFocus() and self.focusPolicy() != Qt.FocusPolicy.NoFocus and event is not None:
            painter.setPen(QPen(QColor("#9785aa"), 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(body.adjusted(-0.5, -0.5, 0.5, 0.5), radius, radius)
        diameter = body.height() - 6
        x = body.left() + 3 + (body.width() - 6 - diameter) * mix
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff") if mix >= 0.5 else QColor(knob_off))
        painter.drawEllipse(QRectF(x, body.top() + 3, diameter, diameter))
        painter.end()


class ElidedLabel(QLabel):
    """A one-line label that shortens its text with "…" instead of growing its parent."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.setFont(self.font())
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        painter.drawText(self.rect(), int(self.alignment() | Qt.AlignmentFlag.AlignVCenter), text)
        painter.end()
