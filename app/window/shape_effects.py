"""Shape effects: an "Effects" button in the Properties panel opens a side drawer with
effect tiles (and their settings), ready-made quick styles and the shape's format."""
import math
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app import design
from app.widgets.choice_box import ChoiceBox, NumberBox
from app.color_pick import get_color
from app.core import localized_widget, msg, set_caption
from app.graphics import (
    EFFECT_DEFAULTS,
    EFFECT_NAMES,
    FILL_STYLES,
    QUICK_STYLES,
    SPLIT_PALETTES,
    paint_shape,
    shape_effect,
)
from app.widgets.value_bar import ValueBar

ROUNDABLE = ("rectangle", "square")
LOOK_WIDTH = 324             # a drawer's: its tiles beside a scroll bar
TILE_ICON = QSize(76, 54)
# Slider ranges and captions of every effect setting.
SETTINGS = {
    "angle": ("Direction", 0, 359, "°"),
    "distance": ("Distance", 0, 80, ""),
    "blur": ("Blur", 0, 60, ""),
    "opacity": ("Opacity", 0, 100, "%"),
    "intensity": ("Intensity", 0, 100, ""),
    "size": ("Size", 2, 80, ""),
    "copies": ("Copies", 1, 6, ""),
    "thickness": ("Thickness", 1, 30, ""),
    "color": ("Color", 0, 0, ""),
    "palette": ("Colors", 0, 0, ""),
}
FORMAT_KEYS = ("fill_style", "fill2", "gradient_angle", "outline_width", "outline_color", "radius",
               "rotation", "flip_h", "flip_v", "glass_blur", "glass_tint", "glass_edge")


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


def _pair_swatch(first, second, size=QSize(30, 16)):
    pixmap = QPixmap(size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    half = size.width() / 2
    painter.setBrush(QColor(first))
    painter.drawRoundedRect(QRectF(0, 0, half + 4, size.height()), 4, 4)
    painter.setBrush(QColor(second))
    painter.drawRoundedRect(QRectF(half - 4, 0, half + 4, size.height()), 4, 4)
    painter.end()
    return QIcon(pixmap)


def effect_preview(item, fields, size=TILE_ICON, ratio=2.0):
    """A small picture of the selected shape wearing an effect or a quick style."""
    sample = {key: value for key, value in item.items()
              if key not in ("effect", "shadow", "shadow_color", "rotation", "flip_h", "flip_v", "text")}
    sample.update(fields)
    sample["color"] = QColor(sample.get("color", "#9A9EA6"))
    for key in ("fill2", "outline_width"):
        if key in fields and not fields[key]:
            sample.pop(key, None)
    # Lay the shape out in a fixed virtual tile so effect distances look the same on every tile.
    box_w, box_h = 152.0, 108.0
    aspect = max(0.5, min(2.0, float(item.get("w", 1)) / max(1.0, float(item.get("h", 1)))))
    w = min(92.0, 60.0 * aspect)
    h = w / aspect
    sample.update(x=(box_w - w) / 2 - 5, y=(box_h - h) / 2 - 5, w=w, h=h, type="shape", opacity=100)
    pixmap = QPixmap(round(size.width() * ratio), round(size.height() * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#F7F8FA"))
    painter.drawRoundedRect(QRectF(0, 0, size.width(), size.height()), 7, 7)
    painter.scale(size.width() / box_w, size.height() / box_h)
    paint_shape(painter, sample)
    painter.end()
    return QIcon(pixmap)


class DirectionDial(QWidget):
    """A round knob for an effect's direction; drag the dot (Shift snaps to 15°)."""
    valueChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(46, 46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._value = 0
        self.light = False

    def value(self):
        return self._value

    def setValue(self, value):
        value = int(round(value)) % 360
        if value != self._value:
            self._value = value
            self.update()

    def _pick(self, event):
        centre = QPointF(self.width() / 2, self.height() / 2)
        point = event.position() - centre
        if point.manhattanLength() < 2:
            return
        angle = math.degrees(math.atan2(point.y(), point.x())) % 360
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            angle = round(angle / 15) * 15
        angle = int(round(angle)) % 360
        if angle != self._value:
            self._value = angle
            self.update()
            self.valueChanged.emit(angle)

    def mousePressEvent(self, event):
        self._pick(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._pick(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ring = QRectF(3, 3, self.width() - 6, self.height() - 6)
        painter.setPen(QPen(QColor("#c9ccd3" if self.light else "#4a4d56"), 1.5))
        painter.setBrush(QColor("#f4f5f7" if self.light else "#24262c"))
        painter.drawEllipse(ring)
        centre = ring.center()
        angle = math.radians(self._value)
        reach = ring.width() / 2 - 6
        tip = QPointF(centre.x() + math.cos(angle) * reach, centre.y() + math.sin(angle) * reach)
        painter.setPen(QPen(QColor("#ec6544"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(centre, tip)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ec6544"))
        painter.drawEllipse(tip, 4.5, 4.5)
        painter.setBrush(QColor("#8d9199"))
        painter.drawEllipse(centre, 2, 2)
        painter.end()


class _DrawerAnchor(QObject):
    """Keeps the drawer beside the Properties panel when the window changes size."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
            for drawer in self.window.drawers():
                self.window.place_drawer(drawer)
        elif event.type() == QEvent.Type.Hide and watched is self.window.slide_canvas:
            self.window.close_effects_drawer()
            self.window.close_look_drawers()
        return False


class ShapeEffectsMixin:
    # ----- building -------------------------------------------------------------------------
    def build_shape_effects(self, parent_layout):
        self._effect_history = (None, None, 0.0)
        self._effect_shown = None
        self._preview_signature = None
        self._fx_kind_built = None
        self._fx_controls = {}
        button = self.effects_button = QPushButton()
        button.setObjectName("effectsButton")
        button.setCheckable(True)
        button.setFixedHeight(40)
        button.setIconSize(QSize(20, 20))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(self.toggle_effects_drawer)
        set_caption(button, "setAccessibleName", msg("Effects"))
        parent_layout.addWidget(button)
        button.hide()
        self.shape_effects_panel = button
        self.build_effects_drawer()

    def build_effects_drawer(self):
        drawer = self.effects_drawer = QFrame(self)
        drawer.setObjectName("effectsDrawer")
        drawer.hide()
        outer = QVBoxLayout(drawer)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(10)
        top = QHBoxLayout()
        title = localized_widget(QLabel, msg("Effects"))
        title.setObjectName("effectsDrawerTitle")
        top.addWidget(title)
        top.addStretch(1)
        close = QToolButton()
        close.setObjectName("effectsDrawerClose")
        close.setText("✕")
        close.setFixedSize(28, 28)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(close, "setToolTip", msg("Close"))
        set_caption(close, "setAccessibleName", msg("Close"))
        close.clicked.connect(self.close_effects_drawer)
        top.addWidget(close)
        outer.addLayout(top)
        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self.effects_tabs = QButtonGroup(drawer)
        self.effects_pages = QStackedWidget()
        for number, caption in enumerate(("Effects", "Quick styles", "Format")):
            tab = self._captioned(QToolButton(), caption)
            tab.setObjectName("effectsTab")
            tab.setCheckable(True)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.setMinimumHeight(30)
            tab.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.effects_tabs.addButton(tab, number)
            tabs.addWidget(tab, 1)
        self.effects_tabs.button(0).setChecked(True)
        self.effects_tabs.idClicked.connect(self.show_effects_page)
        outer.addLayout(tabs)
        scroll = QScrollArea()
        scroll.setObjectName("effectsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.effects_pages)
        scroll.viewport().setAutoFillBackground(False)
        self.effects_pages.setObjectName("effectsPages")
        outer.addWidget(scroll, 1)
        self.effects_pages.addWidget(self._build_effect_tiles())
        self.effects_pages.addWidget(self._build_quick_styles())
        self.effects_pages.addWidget(self._build_format_page())
        self._drawer_anchor = _DrawerAnchor(self)
        self.style_effects_drawer()

    @staticmethod
    def _captioned(widget, caption):
        set_caption(widget, "setText", msg(caption))
        return widget

    def _tile(self, caption):
        tile = self._captioned(QToolButton(), caption)
        tile.setObjectName("effectTile")
        tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        tile.setIconSize(TILE_ICON)
        tile.setFixedSize(84, 84)
        tile.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(tile, "setToolTip", msg(caption))
        return tile

    def _build_effect_tiles(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(6)
        self.effect_tiles = {}
        self.effect_tile_group = QButtonGroup(page)
        self.effect_tile_group.setExclusive(True)
        for number, (kind, caption) in enumerate(EFFECT_NAMES.items()):
            tile = self._tile(caption)
            tile.setCheckable(True)
            tile.clicked.connect(lambda _=False, value=kind: self.set_effect_kind(value))
            self.effect_tile_group.addButton(tile)
            self.effect_tiles[kind] = tile
            grid.addWidget(tile, number // 3, number % 3)
        layout.addLayout(grid)
        self.effect_settings = QWidget()
        self.effect_settings.setObjectName("effectSettings")
        self.effect_settings_layout = QGridLayout(self.effect_settings)
        self.effect_settings_layout.setContentsMargins(0, 4, 0, 0)
        self.effect_settings_layout.setHorizontalSpacing(8)
        self.effect_settings_layout.setVerticalSpacing(10)
        self.effect_settings_layout.setColumnStretch(1, 1)
        layout.addWidget(self.effect_settings)
        self.effect_remove = localized_widget(QPushButton, msg("Remove effect"))
        self.effect_remove.setObjectName("effectRemove")
        self.effect_remove.setFixedHeight(34)
        self.effect_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.effect_remove.clicked.connect(lambda: self.set_effect_kind(""))
        layout.addWidget(self.effect_remove)
        layout.addStretch(1)
        return page

    def _build_quick_styles(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        grid = QGridLayout()
        grid.setSpacing(6)
        self.style_tiles = {}
        for number, (key, (caption, _fields)) in enumerate(QUICK_STYLES.items()):
            tile = self._tile(caption)
            tile.clicked.connect(lambda _=False, value=key: self.apply_quick_style(value))
            self.style_tiles[key] = tile
            grid.addWidget(tile, number // 3, number % 3)
        layout.addLayout(grid)
        layout.addStretch(1)
        return page

    def _build_format_page(self):
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        self.effect_rows = {}

        def row(key, caption, *widgets):
            label = localized_widget(QLabel, msg(caption))
            label.setObjectName("effectCaption")
            holder = QWidget()
            holder.setObjectName("effectRow")
            line = QHBoxLayout(holder)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            for widget in widgets:
                if widget is None:
                    line.addStretch(1)
                else:
                    line.addWidget(widget, 1 if isinstance(widget, (QComboBox, ValueBar)) else 0)
            number = grid.rowCount()
            grid.addWidget(label, number, 0)
            grid.addWidget(holder, number, 1)
            self.effect_rows[key] = (label, holder)

        self.effect_fill = ChoiceBox()
        self.effect_fill.setObjectName("effectChoice")
        self.effect_fill.setMinimumHeight(30)
        for value, caption in FILL_STYLES.items():
            self.effect_fill.addItem(str(msg(caption)), value)
        self.effect_fill.currentIndexChanged.connect(
            lambda _: self.set_shape_effect("fill_style", self.effect_fill.currentData()))
        row("fill", "Fill", self.effect_fill)
        self.effect_fill2 = self._swatch_button("Second color", lambda: self.pick_effect_color("fill2", "Second color"))
        self.effect_angle = self._spin(0, 359, "°", lambda value: self.set_shape_effect("gradient_angle", value))
        self.effect_angle.setWrapping(True)
        set_caption(self.effect_angle, "setToolTip", msg("Angle"))
        row("blend", "Second color", self.effect_fill2, None, self.effect_angle)
        # Glass: how much of the slide behind shows through, and how it catches the light.
        self.glass_controls = {}
        for key, caption, high, unit in (("glass_blur", "Blur", 60, ""), ("glass_tint", "Tint", 100, "%"),
                                         ("glass_edge", "Edge", 100, "%")):
            slider = ValueBar()
            slider.setObjectName("effectSlider")
            slider.setRange(0, high)
            pill = self._pill()
            slider.valueChanged.connect(lambda value, name=key, shown=pill, suffix=unit: (
                shown.setText(f"{value}{suffix}"), self.set_shape_effect(name, value)))
            row(key, caption, slider, pill)
            self.glass_controls[key] = (slider, pill, unit)
        self.effect_outline_color = self._swatch_button(
            "Outline color", lambda: self.pick_effect_color("outline_color", "Outline color"))
        self.effect_outline_width = self._spin(0, 40, " px", lambda value: self.set_shape_effect("outline_width", value))
        row("outline", "Outline", self.effect_outline_color, None, self.effect_outline_width)
        self.effect_radius = ValueBar()
        self.effect_radius.setObjectName("effectSlider")
        self.effect_radius.setRange(0, 50)
        self.effect_radius_value = self._pill()
        self.effect_radius.valueChanged.connect(lambda value: (
            self.effect_radius_value.setText(f"{value}%"), self.set_shape_effect("radius", round(value / 100, 3))))
        row("corners", "Corners", self.effect_radius, self.effect_radius_value)
        self.effect_rotation = self._spin(-180, 180, "°", lambda value: self.set_shape_effect("rotation", value))
        self.effect_rotation.setWrapping(True)
        row("rotation", "Rotation", self.effect_rotation, None)
        self.effect_turn = self._tool("↻", "Rotate 90°", self.turn_shape_quarter)
        self.effect_flip_h = self._tool("⇋", "Flip horizontally", lambda: self.toggle_shape_flip("flip_h"))
        self.effect_flip_v = self._tool("⇵", "Flip vertically", lambda: self.toggle_shape_flip("flip_v"))
        for tool in (self.effect_flip_h, self.effect_flip_v):
            tool.setCheckable(True)
        row("turns", "", self.effect_turn, self.effect_flip_h, self.effect_flip_v, None)
        grid.setRowStretch(grid.rowCount(), 1)
        return page

    def _swatch_button(self, caption, callback):
        button = QToolButton()
        button.setObjectName("effectSwatch")
        button.setFixedSize(34, 28)
        button.setIconSize(QSize(22, 16))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(button, "setToolTip", msg(caption))
        set_caption(button, "setAccessibleName", msg(caption))
        button.clicked.connect(callback)
        return button

    def _spin(self, low, high, suffix, callback):
        box = NumberBox()
        box.setObjectName("effectNumber")
        box.setRange(low, high)
        box.setSuffix(suffix)
        box.setMinimumHeight(28)
        box.setFixedWidth(108)
        box.valueChanged.connect(callback)
        return box

    def _pill(self):
        pill = QLabel("0")
        pill.setObjectName("toolbarValuePill")
        pill.setFixedWidth(44)
        pill.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return pill

    def _tool(self, text, caption, callback):
        button = QToolButton()
        button.setObjectName("effectTool")
        button.setText(text)
        button.setFixedSize(30, 30)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(button, "setToolTip", msg(caption))
        set_caption(button, "setAccessibleName", msg(caption))
        button.clicked.connect(callback)
        return button

    # ----- look --------------------------------------------------------------------------
    def style_effects_drawer(self):
        drawer = getattr(self, "effects_drawer", None)
        if drawer is None:
            return
        light = getattr(self, "_theme_is_light", False)
        from app.identity import look
        c, trial = design.tokens(self), look(light)
        surface = trial["sheet"] if trial else c["panel"]          # the panel it lies on
        edge, ink, soft, tile, tile_hover = c["rule"], c["ink"], c["muted"], c["field"], c["field_over"]
        drawer.setStyleSheet(f"""
            QFrame#effectsDrawer {{background:{surface};border:1px solid {edge};border-radius:3px;}}
            {design.SCROLL}
            QFrame#effectsDrawer QLabel {{color:{ink};background:transparent;}}
            QLabel#effectsDrawerTitle {{font:700 15px "Segoe UI";}}
            QLabel#effectCaption {{color:{soft};font-size:12px;}}
            QLabel#effectSettingsTitle {{color:{soft};font-size:10px;font-weight:800;letter-spacing:1px;}}
            QToolButton#effectsDrawerClose {{background:transparent;border:0;border-radius:3px;color:{soft};font-size:13px;}}
            QToolButton#effectsDrawerClose:hover {{background:{tile_hover};color:{ink};}}
            QToolButton#effectsTab {{background:{tile};color:{soft};border:0;border-radius:3px;padding:0 6px;
                                     font:600 12px "Segoe UI";}}
            QToolButton#effectsTab:hover {{color:{ink};}}
            QToolButton#effectsTab:checked {{background:{ink};color:{surface};}}
            QWidget#effectRow, QWidget#effectSettings, QScrollArea#effectsScroll, QStackedWidget#effectsPages, QStackedWidget#effectsPages > QWidget {{background:transparent;}}
            QToolButton#effectTile {{background:{tile};color:{ink};border:2px solid transparent;border-radius:3px;
                                     padding:4px 2px 2px 2px;font:600 11px "Segoe UI";}}
            QToolButton#effectTile:hover {{background:{tile_hover};}}
            QToolButton#effectTile:checked {{border-color:{ink};background:{tile_hover};}}
            QToolButton#effectTool, QToolButton#effectSwatch, QToolButton#effectPalette {{background:{tile};color:{ink};
                                     border:1px solid {edge};border-radius:3px;}}
            QToolButton#effectTool:hover, QToolButton#effectSwatch:hover, QToolButton#effectPalette:hover {{background:{tile_hover};}}
            QToolButton#effectTool:checked, QToolButton#effectPalette:checked {{background:{ink};color:{surface};border-color:{ink};}}
            QPushButton#effectRemove {{background:transparent;color:{soft};border:1px solid {edge};border-radius:3px;
                                       min-height:32px;max-height:32px;padding:0 10px;font:600 12px "Segoe UI";}}
            QPushButton#effectRemove:hover {{color:{ink};background:{tile};}}
        """)
        self.restyle_look_drawers()
        if hasattr(self, "_fx_dial"):
            self._fx_dial.light = light
            self._fx_dial.update()
        # A plain row of the Properties list, like Align and Colour above it.
        from app.widgets.inspector_controls import inspector_icon
        self.effects_button.setIcon(inspector_icon("effects", ink, 20))
        hover = '#eceef1' if light else '#26282c'
        self.effects_button.setStyleSheet(f"""
            QPushButton#effectsButton {{background:transparent;color:{ink};border:0;
                border-radius:3px;padding:0 8px;text-align:left;font:400 14px "Segoe UI";min-height:40px;max-height:40px;}}
            QPushButton#effectsButton:hover {{background:{hover};}}
            QPushButton#effectsButton:checked {{background:{hover};color:{'#53595e' if light else '#f6b6a6'};}}
        """)

    # ----- drawer --------------------------------------------------------------------------
    TOOLS_WIDTH = 264

    def seat_drawer(self, drawer):
        """An open drawer lies exactly over the Properties panel, which widens to its size, so the slide moves
        aside and stays whole."""
        panel = self.tools_panel
        panel.setFixedWidth(LOOK_WIDTH)
        for watched in (panel, self.slide_canvas):
            watched.removeEventFilter(self._drawer_anchor)
            watched.installEventFilter(self._drawer_anchor)
        drawer.show()
        self.place_drawer(drawer)

    def place_drawer(self, drawer):
        if drawer is None or not drawer.isVisible():
            return
        panel = self.tools_panel
        drawer.setGeometry(QRect(panel.mapTo(self, QPoint(0, 0)), panel.glass_rect().size().toSize()))
        drawer.raise_()

    def drawers(self):
        return [drawer for drawer in (getattr(self, name, None) for name in
                                      ("effects_drawer", "background_drawer", "entrance_drawer", "icon_drawer", "photo_drawer")) if drawer is not None]

    def free_drawer_room(self):
        if all(drawer.isHidden() for drawer in self.drawers()):
            self.tools_panel.setFixedWidth(self.TOOLS_WIDTH)

    def toggle_effects_drawer(self):
        if self.effects_drawer.isVisible():
            self.close_effects_drawer()
        else:
            self.open_effects_drawer()

    def open_effects_drawer(self, page=None):
        if self.effect_target() is None:
            self.effects_button.setChecked(False)
            return
        self.close_look_drawers()
        if page is not None:
            self.effects_tabs.button(page).setChecked(True)
            self.effects_pages.setCurrentIndex(page)
        self.style_effects_drawer()
        self.seat_drawer(self.effects_drawer)
        self.effects_button.setChecked(True)
        self.refresh_shape_effects()

    def close_effects_drawer(self):
        drawer = getattr(self, "effects_drawer", None)
        if drawer is not None:
            drawer.hide()
            self.effects_button.setChecked(False)
            self.free_drawer_room()

    def show_effects_page(self, number):
        self.effects_pages.setCurrentIndex(number)
        self.refresh_shape_effects()

    # ----- state ---------------------------------------------------------------------------
    def effect_target(self):
        item = self.tool_target()
        if item is None or self.slide_canvas.draw_tool or item.get("type") != "shape":
            return None
        return item

    def refresh_shape_effects(self):
        if getattr(self, "effects_button", None) is None:
            return
        item = self.effect_target()
        if item is not self._effect_shown:
            # A new selection always starts a new undo step.
            self._effect_shown = item
            self._effect_history = (None, None, 0.0)
        self.effects_button.setVisible(item is not None)
        if item is None:
            self.close_effects_drawer()
            return
        self.effects_button.setEnabled(not item.get("locked"))
        fx = shape_effect(item)
        kind = fx["kind"] if fx else ""
        name = str(msg(EFFECT_NAMES[kind])) if kind else ""
        self.effects_button.setText(" " + str(msg("Effects")) + (f"  ·  {name}" if name else ""))
        if not self.effects_drawer.isVisible():
            return
        self.effects_drawer.setEnabled(not item.get("locked"))
        self.effect_tiles[kind].setChecked(True)
        self.effect_remove.setVisible(bool(kind))
        self._refresh_effect_settings(item, fx)
        self._refresh_format(item)
        self._refresh_previews(item)

    def _preview_fields(self, item):
        return (item.get("shape"), item.get("outline_path"), item.get("formula"), item.get("icon"), item.get("icon_style"), item.get("icon_weight"), QColor(item.get("color", "#9A9EA6")).name(), item.get("fill_style"), item.get("fill2"),
                item.get("gradient_angle"), item.get("outline_width"), item.get("outline_color"), item.get("radius"),
                round(float(item.get("w", 1)) / max(1.0, float(item.get("h", 1))), 2), repr(shape_effect(item)),
                item.get("glass_tint"), item.get("glass_edge"))

    def _refresh_previews(self, item):
        signature = self._preview_fields(item)
        if signature == self._preview_signature:
            return
        self._preview_signature = signature
        current = shape_effect(item)
        for kind, tile in self.effect_tiles.items():
            if not kind:
                fields = {"effect": None}
            elif current and current["kind"] == kind:
                fields = {"effect": current}
            else:
                fields = {"effect": {"kind": kind}}
            tile.setIcon(effect_preview(item, fields))
        plain = {key: value for key, value in item.items() if key not in FORMAT_KEYS}
        for key, tile in self.style_tiles.items():
            tile.setIcon(effect_preview(plain, QUICK_STYLES[key][1]))

    def _refresh_effect_settings(self, item, fx):
        kind = fx["kind"] if fx else ""
        if kind != self._fx_kind_built:
            self._build_effect_settings(kind)
        for key, (control, pill) in self._fx_controls.items():
            value = fx[key]
            if key == "color":
                base = QColor(item.get("color", "#9A9EA6"))
                control.setIcon(_swatch(value or (base.lighter(150) if kind == "splice" else base).name()))
            elif key == "palette":
                for name, button in control.items():
                    button.setChecked(name == value)
            elif key == "angle":
                dial, spin = control
                dial.setValue(int(round(float(value))))
                spin.blockSignals(True)
                spin.setValue(int(round(float(value))) % 360)
                spin.blockSignals(False)
            else:
                control.blockSignals(True)
                control.setValue(int(round(float(value))))
                control.blockSignals(False)
                pill.setText(f"{int(round(float(value)))}{SETTINGS[key][3]}")

    def _build_effect_settings(self, kind):
        layout = self.effect_settings_layout
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._fx_controls = {}
        self._fx_kind_built = kind
        self.effect_settings.setVisible(bool(kind))
        if not kind:
            return
        heading = localized_widget(QLabel, msg(EFFECT_NAMES[kind]))
        heading.setObjectName("effectSettingsTitle")
        font = heading.font()
        font.setCapitalization(QFont.Capitalization.AllUppercase)
        heading.setFont(font)
        layout.addWidget(heading, 0, 0, 1, 3)
        for number, key in enumerate(EFFECT_DEFAULTS[kind], start=1):
            caption, low, high, suffix = SETTINGS[key]
            label = localized_widget(QLabel, msg(caption))
            label.setObjectName("effectCaption")
            layout.addWidget(label, number, 0)
            if key == "angle":
                holder = QWidget()
                holder.setObjectName("effectRow")
                line = QHBoxLayout(holder)
                line.setContentsMargins(0, 0, 0, 0)
                dial = self._fx_dial = DirectionDial()
                dial.light = getattr(self, "_theme_is_light", False)
                spin = self._spin(0, 359, "°", lambda value: (dial.setValue(value), self.set_effect_param("angle", value)))
                spin.setWrapping(True)
                dial.valueChanged.connect(lambda value: (spin.blockSignals(True), spin.setValue(value),
                                                         spin.blockSignals(False), self.set_effect_param("angle", value)))
                line.addWidget(dial)
                line.addStretch(1)
                line.addWidget(spin)
                layout.addWidget(holder, number, 1, 1, 2)
                self._fx_controls[key] = ((dial, spin), None)
            elif key == "color":
                button = self._swatch_button("Color", lambda: self.pick_effect_color("effect", "Color"))
                layout.addWidget(button, number, 1, Qt.AlignmentFlag.AlignLeft)
                self._fx_controls[key] = (button, None)
            elif key == "palette":
                holder = QWidget()
                holder.setObjectName("effectRow")
                line = QHBoxLayout(holder)
                line.setContentsMargins(0, 0, 0, 0)
                line.setSpacing(6)
                buttons = {}
                for name, (first, second) in SPLIT_PALETTES.items():
                    button = QToolButton()
                    button.setObjectName("effectPalette")
                    button.setCheckable(True)
                    button.setFixedSize(46, 28)
                    button.setIconSize(QSize(30, 16))
                    button.setIcon(_pair_swatch(first, second))
                    button.setCursor(Qt.CursorShape.PointingHandCursor)
                    button.clicked.connect(lambda _=False, value=name: self.set_effect_param("palette", value))
                    buttons[name] = button
                    line.addWidget(button)
                line.addStretch(1)
                layout.addWidget(holder, number, 1, 1, 2)
                self._fx_controls[key] = (buttons, None)
            else:
                slider = ValueBar()
                slider.setObjectName("effectSlider")
                slider.setRange(low, high)
                pill = self._pill()
                slider.valueChanged.connect(lambda value, name=key, shown=pill, unit=suffix: (
                    shown.setText(f"{value}{unit}"), self.set_effect_param(name, value)))
                layout.addWidget(slider, number, 1)
                layout.addWidget(pill, number, 2)
                self._fx_controls[key] = (slider, pill)

    def _refresh_format(self, item):
        controls = (self.effect_fill, self.effect_angle, self.effect_outline_width, self.effect_radius,
                    self.effect_rotation)
        blocked = [control.blockSignals(True) for control in controls]
        try:
            style = item.get("fill_style", "solid")
            if style not in ("glass",) and not item.get("fill2"):
                style = "solid"
            from app.backgrounds import glass_settings
            for key, value in glass_settings(item).items():
                slider, pill, unit = self.glass_controls[key]
                slider.blockSignals(True)
                slider.setValue(value)
                slider.blockSignals(False)
                pill.setText(f"{value}{unit}")
            self.effect_fill.setCurrentIndex(max(0, self.effect_fill.findData(style)))
            self.effect_angle.setValue(int(item.get("gradient_angle", 90)) % 360)
            self.effect_outline_width.setValue(int(round(float(item.get("outline_width", 0) or 0))))
            radius = int(round(float(item.get("radius", 0) or 0) * 100))
            self.effect_radius.setValue(radius)
            self.effect_radius_value.setText(f"{radius}%")
            self.effect_rotation.setValue(int(round(float(item.get("rotation", 0) or 0))))
        finally:
            for control, was in zip(controls, blocked):
                control.blockSignals(was)
        gradient = style in ("linear", "radial")
        for widget in self.effect_rows["blend"]:
            widget.setVisible(gradient)
        for key in self.glass_controls:
            for widget in self.effect_rows[key]:
                widget.setVisible(style == "glass")
        self.effect_angle.setVisible(style == "linear")
        for widget in self.effect_rows["corners"]:
            widget.setVisible(item.get("shape") in ROUNDABLE)
        self.effect_fill2.setIcon(_swatch(item.get("fill2") or self.default_second_color(item)))
        self.effect_outline_color.setIcon(_swatch(item.get("outline_color") or "#2B2E34"))
        self.effect_flip_h.setChecked(bool(item.get("flip_h")))
        self.effect_flip_v.setChecked(bool(item.get("flip_v")))

    def default_second_color(self, item):
        """A gentle partner for the shape colour: the same hue, darker or lighter."""
        first = QColor(item.get("color", QColor("#9A9EA6")))
        return (first.darker(165) if first.lightness() > 110 else first.lighter(185)).name()

    # ----- changes -------------------------------------------------------------------------
    def remember_effect_change(self, item, key):
        """One undo step per control: a slider drag or spin-box run is a single change."""
        now = time.monotonic()
        last_item, last_key, when = self._effect_history
        if last_item is not item or last_key != key or now - when > 1.2:
            self.slide_canvas.push_history()
        self._effect_history = (item, key, now)

    def _effect_changed(self):
        self.slide_canvas.update()
        self.refresh_shape_effects()
        if hasattr(self, "sync_layer_selection"):
            self.sync_layer_selection(self.slide_canvas.selected)

    def set_effect_kind(self, kind):
        item = self.effect_target()
        if item is None or item.get("locked"):
            return
        current = shape_effect(item)
        if (current["kind"] if current else "") == kind:
            self.refresh_shape_effects()
            return
        self._effect_history = (None, None, 0.0)
        self.remember_effect_change(item, "effect")
        item.pop("shadow", None)
        item.pop("shadow_color", None)
        if kind:
            item["effect"] = {"kind": kind, **EFFECT_DEFAULTS[kind]}
        else:
            item.pop("effect", None)
        self._effect_changed()

    def set_effect_param(self, key, value):
        item = self.effect_target()
        current = shape_effect(item) if item is not None else None
        if current is None or item.get("locked") or current.get(key) == value:
            return
        self.remember_effect_change(item, "effect." + key)
        item.pop("shadow", None)
        item.pop("shadow_color", None)
        # A fresh dict each time: undo snapshots share the old one.
        item["effect"] = {**current, key: value}
        self._effect_changed()

    def apply_quick_style(self, key):
        item = self.effect_target()
        if item is None or item.get("locked") or key not in QUICK_STYLES:
            return
        self._effect_history = (None, None, 0.0)
        self.slide_canvas.push_history()
        fields = QUICK_STYLES[key][1]
        for name in ("fill_style", "fill2", "gradient_angle", "outline_width", "outline_color", "shadow", "shadow_color",
                     "glass_blur", "glass_tint", "glass_edge"):
            item.pop(name, None)
        for name, value in fields.items():
            if name == "color":
                item["color"] = QColor(value)
            elif name == "effect":
                item["effect"] = dict(value)
            elif value not in (None, 0, ""):
                item[name] = value
        if item.get("fill_style") == "solid":
            item.pop("fill_style")
        self._effect_changed()
        # The colour swatch in the Properties panel shows the new colour too.
        self.refresh_tool_context(item)

    def set_shape_effect(self, key, value):
        item = self.effect_target()
        if item is None or item.get("locked"):
            return
        # These are simply off at zero / empty, so they leave the item instead of storing 0.
        clears = key in ("outline_width", "radius", "rotation", "flip_h", "flip_v") and not value
        if key == "fill_style" and value in ("linear", "radial") and not item.get("fill2"):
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
        self._effect_changed()

    def pick_effect_color(self, key, caption):
        item = self.effect_target()
        if item is None:
            return
        if key == "effect":
            fx = shape_effect(item)
            if fx is None:
                return
            current = fx.get("color") or QColor(item.get("color", "#9A9EA6")).name()
        elif key == "fill2":
            current = item.get("fill2") or self.default_second_color(item)
        else:
            current = item.get(key) or "#2B2E34"
        color = get_color(QColor(current), self, str(msg(caption)))
        if not color.isValid():
            return
        if key == "effect":
            self.set_effect_param("color", color.name())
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
