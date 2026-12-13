"""Pen palette: tap the pen you are drawing with again and its colours and line weight open beside it.

Big swatches and sliders, so it works with a finger on a touch board as well as with a mouse."""
import math

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QColorDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.color_pick import get_color
from app.core import localized_widget, msg, set_caption
from app.graphics import paint_stroke, workshop_icon

PEN_COLORS = ("#111827", "#475569", "#ffffff", "#e5484d", "#f97316", "#facc15", "#22c55e", "#14b8a6",
              "#0ea5e9", "#2563eb", "#7c3aed", "#db2777", "#92400e", "#1b2f5e", "#f9a8d4", "#a3e635")
HIGHLIGHTER_COLORS = ("#ffe028", "#a3f75b", "#5ee6f0", "#ff8fd8", "#ffb347", "#c4a5ff", "#7ff2b4", "#ff6b6b")
SWATCH = 40


class InkSample(QWidget):
    """A short line in the pen's current colour and weight."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(46)
        self.tool, self.settings, self.light = "pen", None, True

    def paintEvent(self, event):
        if not self.settings:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        painter.setPen(QPen(QColor("#d4d7dc" if self.light else "#3d4148"), 1))
        painter.setBrush(QColor("#ffffff" if self.light else "#16181b"))
        painter.drawRoundedRect(rect, 8, 8)
        if self.tool == "text highlight":
            # A line of writing with one word marked in the chosen colour.
            font = painter.font()
            font.setPixelSize(17)
            painter.setFont(font)
            words = [str(msg("Highlight")), str(msg("this word"))]
            metrics = painter.fontMetrics()
            x = 18
            baseline = rect.center().y() + metrics.ascent() / 2 - 2
            ink = QColor("#30343b" if self.light else "#e2e6ec")
            first = metrics.horizontalAdvance(words[0] + " ")
            mark = QRectF(x + first - 3, baseline - metrics.ascent() - 1,
                          metrics.horizontalAdvance(words[1]) + 6, metrics.height() + 2)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.settings["color"]))
            painter.drawRoundedRect(mark, 3, 3)
            painter.setPen(ink if QColor(self.settings["color"]).lightness() > 110 or not self.light else QColor("white"))
            painter.drawText(QPointF(x, baseline), words[0] + " " + words[1])
            painter.end()
            return
        width = self.width()
        points = [(18 + (width - 36) * i / 24, 23 + 9 * math.sin(i / 24 * 6.2)) for i in range(25)]
        painter.setOpacity(self.settings["opacity"] / 100)
        paint_stroke(painter, {"type": "stroke", "tool": self.tool, "smooth": True, "x": 0, "y": 0, "w": 1, "h": 1,
                               "points": points, **self.settings,
                               "thickness": min(30.0, float(self.settings["thickness"]))})
        painter.end()


class PenPalette(QFrame):
    """The popup itself. It writes straight into the canvas' pen settings."""

    def __init__(self, window, tool):
        super().__init__(window, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("penPalette")
        self.window_ = window
        self.tool = tool
        self.light = bool(getattr(window, "_theme_is_light", False))
        canvas = window.slide_canvas
        self.settings = canvas.pen_settings[tool]

        card = QFrame(self)
        card.setObjectName("penPaletteCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(10)

        head = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(workshop_icon(tool, "#30343b" if self.light else "#e2e6ec").pixmap(26, 26))
        head.addWidget(icon)
        title = QLabel(str(msg(tool.title())))
        set_caption(title, "setText", msg(tool.title()))
        title.setObjectName("penPaletteTitle")
        head.addWidget(title)
        head.addStretch()
        layout.addLayout(head)

        self.sample = InkSample()
        self.sample.tool, self.sample.settings, self.sample.light = tool, self.settings, self.light
        layout.addWidget(self.sample)

        grid = QGridLayout()
        grid.setSpacing(6)
        colors = HIGHLIGHTER_COLORS if tool in ("highlighter", "text highlight") else PEN_COLORS
        self.swatches = {}
        for number, name in enumerate(colors):
            swatch = QToolButton()
            swatch.setObjectName("penSwatch")
            swatch.setFixedSize(SWATCH, SWATCH)
            swatch.setCursor(Qt.CursorShape.PointingHandCursor)
            swatch.setToolTip(name.upper())
            swatch.setAccessibleName(name.upper())
            swatch.clicked.connect(lambda _=False, value=name: self.choose(QColor(value), close=True))
            self.swatches[name] = swatch
            grid.addWidget(swatch, number // 8, number % 8)
        layout.addLayout(grid)
        other = localized_widget(QPushButton, msg("Other colour…"))
        other.setObjectName("penOtherColor")
        other.setCursor(Qt.CursorShape.PointingHandCursor)
        other.setMinimumHeight(38)
        other.clicked.connect(self.other_colour)
        layout.addWidget(other)

        if tool == "text highlight":
            # Only the colour matters: the highlight takes the size of the letters it marks.
            self.weight = self.opacity = None
            hint = localized_widget(QLabel, msg("Drag over writing to highlight it. Drag over it again to take it off."))
            hint.setObjectName("penPaletteLabel")
            hint.setWordWrap(True)
            layout.addWidget(hint)
        else:
            self.weight = self.slider_row(layout, "Thickness", 1, 60, int(round(self.settings["thickness"])),
                                          lambda value: self.set_value("thickness", value))
            top = 80 if tool == "highlighter" else 100
            self.opacity = self.slider_row(layout, "Opacity", 10, top, min(top, int(self.settings["opacity"])),
                                           lambda value: self.set_value("opacity", value))

        stop = localized_widget(QPushButton, msg("Stop drawing"))
        stop.setObjectName("penStop")
        stop.setCursor(Qt.CursorShape.PointingHandCursor)
        stop.setMinimumHeight(40)
        stop.clicked.connect(self.stop_drawing)
        layout.addWidget(stop)
        self.style_palette()
        self.paint_swatches()

    def slider_row(self, layout, caption, low, high, value, changed):
        row = QHBoxLayout()
        row.setSpacing(10)
        label = localized_widget(QLabel, msg(caption))
        label.setObjectName("penPaletteLabel")
        label.setMinimumWidth(74)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        slider.setValue(value)
        slider.setMinimumHeight(34)
        readout = QLabel(str(value))
        readout.setObjectName("penPaletteValue")
        readout.setFixedWidth(30)
        readout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        slider.valueChanged.connect(lambda number: readout.setText(str(number)))
        slider.valueChanged.connect(changed)
        row.addWidget(label)
        row.addWidget(slider, 1)
        row.addWidget(readout)
        layout.addLayout(row)
        return slider

    def style_palette(self):
        card, ink, muted, edge, field, groove = (
            ("#ffffff", "#30343b", "#626973", "#d6d9de", "#f3f4f6", "#dfe2e6") if self.light else
            ("#202226", "#e2e6ec", "#a2a9b3", "#3a3e45", "#2a2d31", "#3a3e45"))
        self.setStyleSheet(
            f"#penPaletteCard {{background:{card};border:1px solid {edge};border-radius:12px;}}"
            f" #penPaletteTitle {{color:{ink};font-size:15px;font-weight:700;background:transparent;}}"
            f" #penPaletteLabel, #penPaletteValue {{color:{muted};font-size:13px;background:transparent;}}"
            f" QPushButton {{background:{field};color:{ink};border:1px solid {edge};border-radius:8px;"
            f"padding:6px 12px;font-size:13px;font-weight:600;}}"
            f" QPushButton:hover {{border-color:#8b6aa0;}}"
            f" #penStop {{color:#c2414b;}}"
            f" QSlider::groove:horizontal {{height:6px;border-radius:3px;background:{groove};}}"
            f" QSlider::sub-page:horizontal {{height:6px;border-radius:3px;background:#8b5ca5;}}"
            f" QSlider::handle:horizontal {{width:22px;height:22px;margin:-8px 0;border-radius:11px;"
            f"background:white;border:2px solid #8b5ca5;}}"
            f" QLabel, QSlider {{background:transparent;}}")

    def paint_swatches(self):
        current = QColor(self.settings["color"]).name().lower()
        for name, swatch in self.swatches.items():
            chosen = name.lower() == current
            pix = QPixmap(SWATCH * 2, SWATCH * 2)
            pix.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(2, 2)
            if chosen:
                painter.setPen(QPen(QColor("#8b5ca5"), 2.4))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QRectF(1.5, 1.5, SWATCH - 3, SWATCH - 3))
            painter.setPen(QPen(QColor(0, 0, 0, 60), 1))
            painter.setBrush(QColor(name))
            inset = 6 if chosen else 4
            painter.drawEllipse(QRectF(inset, inset, SWATCH - 2 * inset, SWATCH - 2 * inset))
            painter.end()
            swatch.setIcon(QIcon(pix))
            swatch.setIconSize(QSize(SWATCH, SWATCH))
            swatch.setStyleSheet("QToolButton {background:transparent;border:none;padding:0;}")

    def choose(self, color, close=False):
        if not color.isValid():
            return
        self.settings["color"] = QColor(color)
        self.paint_swatches()
        self.sample.update()
        self.window_.pen_settings_changed()
        if close:
            QTimer.singleShot(120, self.close)

    def other_colour(self):
        current = QColor(self.settings["color"])
        self.hide()
        color = get_color(current, self.window_, str(msg("Color")))
        if color.isValid():
            self.settings["color"] = QColor(color)
            self.window_.pen_settings_changed()
        self.close()

    def set_value(self, key, value):
        self.settings[key] = value
        self.sample.update()
        self.window_.pen_settings_changed()

    def stop_drawing(self):
        window = self.window_
        self.close()
        window.select_drawing_tool(None)
        window.refresh_tool_context(None)

    def place(self, anchor):
        """Above the button it belongs to (or below when there is no room), kept on screen."""
        self.adjustSize()
        size = self.sizeHint()
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        screen = (QGuiApplication.screenAt(top_left) or QGuiApplication.primaryScreen()).availableGeometry()
        x = top_left.x() + anchor.width() // 2 - size.width() // 2
        y = top_left.y() - size.height() - 8
        if y < screen.top():
            y = top_left.y() + anchor.height() + 8
        x = max(screen.left() + 6, min(x, screen.right() - size.width() - 6))
        y = max(screen.top() + 6, min(y, screen.bottom() - size.height() - 6))
        self.move(x, y)


ERASER_MODES = (("area", "Area eraser", "Draw round a region: the ink inside it is erased."),
                ("rub", "Rubbing eraser", "Rub over ink like a real eraser: only what you touch goes."),
                ("stroke", "Line eraser", "Touch a line to erase the whole line at once."))


class EraserPalette(PenPalette):
    """Tap the eraser again: how it erases (three ways) and how wide it is."""

    def __init__(self, window):
        QFrame.__init__(self, window, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("penPalette")
        self.window_ = window
        self.tool = "eraser"
        self.light = bool(getattr(window, "_theme_is_light", False))
        self.settings = window.slide_canvas.pen_settings["eraser"]
        ink = "#30343b" if self.light else "#e2e6ec"
        card = QFrame(self)
        card.setObjectName("penPaletteCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(10)
        head = QHBoxLayout()
        self.head_icon = QLabel()
        head.addWidget(self.head_icon)
        title = localized_widget(QLabel, msg("Eraser"))
        title.setObjectName("penPaletteTitle")
        head.addWidget(title)
        head.addStretch()
        layout.addLayout(head)
        self.mode_buttons = {}
        for mode, caption, hint in ERASER_MODES:
            button = QPushButton()
            button.setObjectName("eraserMode")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(54)
            button.setIcon(workshop_icon(f"eraser:{mode}", ink))
            button.setIconSize(QSize(30, 30))
            set_caption(button, "setText", msg(caption))
            set_caption(button, "setToolTip", msg(hint))
            set_caption(button, "setAccessibleName", msg(caption))
            button.clicked.connect(lambda _=False, value=mode: self.pick_mode(value))
            self.mode_buttons[mode] = button
            layout.addWidget(button)
        self.hint = QLabel()
        self.hint.setObjectName("penPaletteLabel")
        self.hint.setWordWrap(True)
        self.hint.setMinimumWidth(260)
        layout.addWidget(self.hint)
        self.weight = self.slider_row(layout, "Eraser size", 4, 80, int(round(self.settings["thickness"])),
                                      lambda value: self.set_value("thickness", value))
        stop = localized_widget(QPushButton, msg("Stop drawing"))
        stop.setObjectName("penStop")
        stop.setCursor(Qt.CursorShape.PointingHandCursor)
        stop.setMinimumHeight(40)
        stop.clicked.connect(self.stop_drawing)
        layout.addWidget(stop)
        self.style_palette()
        self.setStyleSheet(self.styleSheet() +
                           " QPushButton#eraserMode {text-align:left;padding:6px 12px;}"
                           " QPushButton#eraserMode:checked {border:2px solid #8b5ca5;}")
        self.show_mode()

    def set_value(self, key, value):
        self.settings[key] = value
        self.window_.pen_settings_changed()

    def pick_mode(self, mode):
        self.settings["mode"] = mode
        self.show_mode()
        self.window_.refresh_eraser_button()
        self.window_.pen_settings_changed()

    def show_mode(self):
        mode = self.window_.slide_canvas.eraser_mode()
        for value, button in self.mode_buttons.items():
            button.setChecked(value == mode)
        hint = next(text for value, _, text in ERASER_MODES if value == mode)
        set_caption(self.hint, "setText", msg(hint))
        self.head_icon.setPixmap(workshop_icon(f"eraser:{mode}", "#30343b" if self.light else "#e2e6ec").pixmap(26, 26))
        self.weight.setEnabled(mode != "area")


class PenPaletteMixin:
    def refresh_eraser_button(self):
        """The eraser in the tool menu wears the badge of the way it erases now."""
        button = getattr(self, "pen_buttons", {}).get("eraser")
        if button is not None:
            ink = getattr(self, "_dock_ink", "#f6f5fc")
            button.setIcon(workshop_icon(f"eraser:{self.slide_canvas.eraser_mode()}", ink))

    def tap_pen(self, name, checked):
        """First tap picks the pen; tapping the pen already in hand opens its colours (for the
        eraser: its three ways of erasing and its size) instead of putting it away."""
        if not checked and self.slide_canvas.draw_tool == name:
            self.pen_buttons[name].setChecked(True)
            QTimer.singleShot(0, lambda: self.open_pen_palette(name))
            return
        self.select_drawing_tool(name if checked else None)

    def open_pen_palette(self, tool=None):
        tool = tool or self.slide_canvas.draw_tool
        if not tool:
            return None
        old = getattr(self, "pen_palette", None)
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass
        palette = self.pen_palette = EraserPalette(self) if tool == "eraser" else PenPalette(self, tool)
        anchor = getattr(self, "draw_menu_button", None)
        if anchor is not None and anchor.isVisible():
            palette.place(anchor)
        else:
            palette.adjustSize()
            palette.move(self.mapToGlobal(self.rect().center()) - QPoint(palette.width() // 2, palette.height() // 2))
        palette.show()
        return palette

    def pen_settings_changed(self):
        canvas = self.slide_canvas
        if canvas.draw_tool:
            self.refresh_tool_context(None)
        canvas.update()
