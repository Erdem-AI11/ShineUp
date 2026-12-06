"""Shape effects in the Properties panel: fill blends, outline, corners, shadow and rotation."""
import time

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import localized_widget, msg, set_caption
from app.graphics import FILL_STYLES, SHADOW_NAMES

ROUNDABLE = ("rectangle", "square")


def _swatch(color, size=QSize(22, 16)):
    pixmap = QPixmap(size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#808494"), 1))
    painter.setBrush(QColor(color))
    painter.drawRoundedRect(QRectF(0.5, 0.5, size.width() - 1, size.height() - 1), 4, 4)
    painter.end()
    return QIcon(pixmap)


class ShapeEffectsMixin:
    def build_shape_effects(self, parent_layout):
        panel = self.shape_effects_panel = QWidget()
        panel.setObjectName("shapeEffects")
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 6, 0, 0)
        outer.setSpacing(8)
        panel.setStyleSheet("""
            QWidget#shapeEffects QLabel#effectsHeading {color:#8d9199;font-size:10px;font-weight:800;
                letter-spacing:1px;padding-top:8px;border-top:1px solid rgba(128,128,136,70);}
            QWidget#shapeEffects QLabel#effectCaption {color:#a3a7af;}
            QWidget#shapeEffects QToolButton#effectTool:checked {background:#644c88;color:white;border-color:#644c88;}
        """)
        heading = localized_widget(QLabel, msg("Effects"))
        heading.setObjectName("effectsHeading")
        font = heading.font()
        font.setCapitalization(QFont.Capitalization.AllUppercase)
        heading.setFont(font)
        outer.addWidget(heading)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        outer.addLayout(grid)
        self.effect_rows = {}

        def row(key, caption, *widgets):
            label = localized_widget(QLabel, msg(caption)) if caption else QLabel()
            label.setObjectName("effectCaption")
            holder = QWidget()
            line = QHBoxLayout(holder)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            for widget in widgets:
                if widget is None:
                    line.addStretch(1)
                else:
                    line.addWidget(widget, 1 if isinstance(widget, (QComboBox, QSlider)) else 0)
            number = grid.rowCount()
            grid.addWidget(label, number, 0)
            grid.addWidget(holder, number, 1)
            self.effect_rows[key] = (label, holder)

        def combo(options, key):
            box = QComboBox()
            box.setObjectName("effectChoice")
            box.setMinimumHeight(30)
            for value, caption in options.items():
                box.addItem(str(msg(caption)), value)
            box._captions = options
            box.currentIndexChanged.connect(lambda _: self.set_shape_effect(key, box.currentData()))
            return box

        def swatch_button(key, caption):
            button = QToolButton()
            button.setObjectName("effectSwatch")
            button.setFixedSize(34, 28)
            button.setIconSize(QSize(22, 16))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_caption(button, "setToolTip", msg(caption))
            set_caption(button, "setAccessibleName", msg(caption))
            button.clicked.connect(lambda: self.pick_effect_color(key, caption))
            return button

        def spin(key, low, high, suffix):
            box = QSpinBox()
            box.setObjectName("effectNumber")
            box.setRange(low, high)
            box.setSuffix(suffix)
            box.setMinimumHeight(28)
            box.setFixedWidth(66)
            box.valueChanged.connect(lambda value: self.set_shape_effect(key, value))
            return box

        def tool(text, caption, callback):
            button = QToolButton()
            button.setObjectName("effectTool")
            button.setText(text)
            button.setFixedSize(28, 28)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_caption(button, "setToolTip", msg(caption))
            set_caption(button, "setAccessibleName", msg(caption))
            button.clicked.connect(callback)
            return button

        self.effect_fill = combo(FILL_STYLES, "fill_style")
        row("fill", "Fill", self.effect_fill)
        self.effect_fill2 = swatch_button("fill2", "Second color")
        self.effect_angle = spin("gradient_angle", 0, 359, "°")
        self.effect_angle.setWrapping(True)
        set_caption(self.effect_angle, "setToolTip", msg("Angle"))
        row("blend", "Second color", self.effect_fill2, None, self.effect_angle)
        self.effect_outline_color = swatch_button("outline_color", "Outline color")
        self.effect_outline_width = spin("outline_width", 0, 40, " px")
        row("outline", "Outline", self.effect_outline_color, None, self.effect_outline_width)
        self.effect_radius = QSlider(Qt.Orientation.Horizontal)
        self.effect_radius.setObjectName("effectSlider")
        self.effect_radius.setRange(0, 50)
        self.effect_radius_value = QLabel("0%")
        self.effect_radius_value.setObjectName("toolbarValuePill")
        self.effect_radius_value.setFixedWidth(44)
        self.effect_radius_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.effect_radius.valueChanged.connect(lambda value: (
            self.effect_radius_value.setText(f"{value}%"), self.set_shape_effect("radius", round(value / 100, 3))))
        row("corners", "Corners", self.effect_radius, self.effect_radius_value)
        self.effect_shadow = combo(SHADOW_NAMES, "shadow")
        self.effect_shadow_color = swatch_button("shadow_color", "Shadow color")
        row("shadow", "Shadow", self.effect_shadow, self.effect_shadow_color)
        self.effect_rotation = spin("rotation", -180, 180, "°")
        self.effect_rotation.setWrapping(True)
        self.effect_flip_h = tool("⇋", "Flip horizontally", lambda: self.toggle_shape_flip("flip_h"))
        self.effect_flip_v = tool("⇵", "Flip vertically", lambda: self.toggle_shape_flip("flip_v"))
        self.effect_turn = tool("↻", "Rotate 90°", self.turn_shape_quarter)
        row("rotation", "Rotation", self.effect_rotation, None, self.effect_turn, self.effect_flip_h, self.effect_flip_v)
        grid.setColumnMinimumWidth(0, 0)
        parent_layout.addWidget(panel)
        panel.hide()
        self._effect_history = (None, None, 0.0)
        self._effect_shown = None

    def effect_target(self):
        item = self.tool_target()
        if item is None or self.slide_canvas.draw_tool or item.get("type") != "shape":
            return None
        return item

    def refresh_shape_effects(self):
        panel = getattr(self, "shape_effects_panel", None)
        if panel is None:
            return
        item = self.effect_target()
        if item is not self._effect_shown:
            # A new selection always starts a new undo step.
            self._effect_shown = item
            self._effect_history = (None, None, 0.0)
        panel.setVisible(item is not None)
        if item is None:
            return
        panel.setEnabled(not item.get("locked"))
        controls = (self.effect_fill, self.effect_angle, self.effect_outline_width, self.effect_radius,
                    self.effect_shadow, self.effect_rotation)
        blocked = [control.blockSignals(True) for control in controls]
        try:
            style = item.get("fill_style", "solid") if item.get("fill2") else "solid"
            self.effect_fill.setCurrentIndex(max(0, self.effect_fill.findData(style)))
            self.effect_angle.setValue(int(item.get("gradient_angle", 90)) % 360)
            self.effect_outline_width.setValue(int(round(float(item.get("outline_width", 0) or 0))))
            radius = int(round(float(item.get("radius", 0) or 0) * 100))
            self.effect_radius.setValue(radius)
            self.effect_radius_value.setText(f"{radius}%")
            self.effect_shadow.setCurrentIndex(max(0, self.effect_shadow.findData(item.get("shadow") or "")))
            self.effect_rotation.setValue(int(round(float(item.get("rotation", 0) or 0))))
        finally:
            for control, was in zip(controls, blocked):
                control.blockSignals(was)
        gradient = style != "solid"
        self.effect_rows["blend"][0].setVisible(gradient)
        self.effect_rows["blend"][1].setVisible(gradient)
        self.effect_angle.setVisible(style == "linear")
        for key in ("corners",):
            for widget in self.effect_rows[key]:
                widget.setVisible(item.get("shape") in ROUNDABLE)
        self.effect_fill2.setIcon(_swatch(item.get("fill2") or self.default_second_color(item)))
        self.effect_outline_color.setIcon(_swatch(item.get("outline_color") or "#2B2E34"))
        glow = item.get("shadow") == "glow"
        shadow_color = item.get("shadow_color") or (QColor(item["color"]).name() if glow else "#000000")
        self.effect_shadow_color.setIcon(_swatch(shadow_color))
        self.effect_shadow_color.setVisible(bool(item.get("shadow")))
        self.effect_flip_h.setCheckable(True)
        self.effect_flip_v.setCheckable(True)
        self.effect_flip_h.setChecked(bool(item.get("flip_h")))
        self.effect_flip_v.setChecked(bool(item.get("flip_v")))

    def default_second_color(self, item):
        """A gentle partner for the shape colour: the same hue, darker or lighter."""
        first = QColor(item.get("color", QColor("#9A9EA6")))
        return (first.darker(165) if first.lightness() > 110 else first.lighter(185)).name()

    def remember_effect_change(self, item, key):
        """One undo step per control: a slider drag or spin-box run is a single change."""
        now = time.monotonic()
        last_item, last_key, when = self._effect_history
        if last_item is not item or last_key != key or now - when > 1.2:
            self.slide_canvas.push_history()
        self._effect_history = (item, key, now)

    def set_shape_effect(self, key, value):
        item = self.effect_target()
        if item is None or item.get("locked"):
            return
        # These effects are simply off at zero / empty, so they leave the item instead of storing 0.
        clears = key in ("shadow", "outline_width", "radius", "rotation", "shadow_color", "flip_h", "flip_v") and not value
        if key == "fill_style" and value != "solid" and not item.get("fill2"):
            self.remember_effect_change(item, key)
            item["fill2"] = self.default_second_color(item)
        elif (clears and key not in item) or (not clears and key in item and item[key] == value):
            return
        else:
            self.remember_effect_change(item, key)
        if clears:
            item.pop(key, None)
        else:
            item[key] = value
        if key == "outline_width" and value and not item.get("outline_color"):
            item["outline_color"] = "#2B2E34"
        self.slide_canvas.update()
        self.refresh_shape_effects()
        if hasattr(self, "sync_layer_selection"):
            self.sync_layer_selection(self.slide_canvas.selected)

    def pick_effect_color(self, key, caption):
        item = self.effect_target()
        if item is None:
            return
        if key == "fill2":
            current = item.get("fill2") or self.default_second_color(item)
        elif key == "shadow_color":
            current = item.get("shadow_color") or (QColor(item["color"]).name() if item.get("shadow") == "glow" else "#000000")
        else:
            current = item.get(key) or "#2B2E34"
        color = QColorDialog.getColor(QColor(current), self, str(msg(caption)))
        if not color.isValid():
            return
        self.set_shape_effect(key, color.name())
        if key == "outline_color" and not item.get("outline_width"):
            self.set_shape_effect("outline_width", 3)

    def toggle_shape_flip(self, key):
        item = self.effect_target()
        if item is not None:
            self.set_shape_effect(key, not item.get(key))

    def turn_shape_quarter(self):
        item = self.effect_target()
        if item is not None:
            angle = (float(item.get("rotation", 0) or 0) + 90 + 180) % 360 - 180
            self.set_shape_effect("rotation", int(round(angle)))
