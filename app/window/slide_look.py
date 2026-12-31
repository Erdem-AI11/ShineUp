"""Two side drawers of the slide editor, in the look of the Effects drawer:

Background  opened from "Background" in the Properties panel while nothing is selected: ready-made
            backgrounds, the blend and its colours, and (folded) a faint pattern and soft lights.
Animation   opened from "Animation" on the bottom bar: PowerPoint's four kinds of animation (Entrance,
            Emphasis, Exit, Motion Paths) under PowerPoint's names, each one's Effect Options, start,
            delay and length, one-after-another for several objects, a preview, and the Animation
            Pane: the slide's whole sequence to reorder, select, try and remove.
"""
import time
from copy import deepcopy

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyledItemDelegate,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app import design
from app.widgets.choice_box import ChoiceBox, DecimalBox
from app.backgrounds import (
    BACKGROUND_KINDS,
    BACKGROUND_PRESETS,
    GLOW_DEFAULT,
    MAX_GLOWS,
    PATTERN_DEFAULT,
    PATTERNS,
    base_color,
    clean_style,
    preset_ground,
    style_thumbnail,
)
from app.color_pick import get_color
from app.core import SHAPE_EFFECTS, localized_widget, msg, set_caption
from app.entrances import (ENTRY_STARTS, by_uid, entry_delay, entry_duration, entry_sequence, entry_start, hand_on, name_trigger, nearest_trigger,
                           normalise_order, place_new, stagger, start_with, trigger_uid, triggers_for)
from app.graphics import animated_shape
from app.widgets.value_bar import ValueBar
from app.window.shape_effects import TILE_ICON, _swatch



class GlowPad(QWidget):
    """A small picture of the slide's background with its lights as rings to drag about."""
    moved = Signal(int, float, float)
    picked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(150)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.style, self.ground, self.current = None, QColor("#172B43"), 0
        self._dragging = None
        self._picture = None

    def show_style(self, style, ground, current):
        self.style, self.ground, self.current = style, QColor(ground), current
        self._picture = None
        self.update()

    def area(self):
        width = self.width() - 2
        height = min(self.height() - 2, width * 9 / 16)
        width = height * 16 / 9
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def glows(self):
        return (self.style or {}).get("glows", [])

    def glow_at(self, point):
        area = self.area()
        for number, glow in reversed(list(enumerate(self.glows()))):
            centre = QPointF(area.left() + glow["x"] * area.width(), area.top() + glow["y"] * area.height())
            if (centre - point).manhattanLength() < 18:
                return number
        return None

    def resizeEvent(self, event):
        self._picture = None
        super().resizeEvent(event)

    def mousePressEvent(self, event):
        number = self.glow_at(event.position())
        if number is not None:
            self._dragging = number
            self.picked.emit(number)

    def mouseMoveEvent(self, event):
        if self._dragging is None:
            return
        area = self.area()
        x = max(0.0, min(1.0, (event.position().x() - area.left()) / area.width()))
        y = max(0.0, min(1.0, (event.position().y() - area.top()) / area.height()))
        self.moved.emit(self._dragging, round(x, 3), round(y, 3))

    def mouseReleaseEvent(self, event):
        self._dragging = None

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = self.area()
        if self._picture is None:
            self._picture = style_thumbnail(self.style, self.ground, round(area.width()), round(area.height()), 8)
        painter.drawImage(area, self._picture)
        for number, glow in enumerate(self.glows()):
            centre = QPointF(area.left() + glow["x"] * area.width(), area.top() + glow["y"] * area.height())
            chosen = number == self.current
            painter.setPen(QPen(QColor(0, 0, 0, 90), 3.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(centre, 8, 8)
            painter.setPen(QPen(QColor("#ffffff"), 2.2 if chosen else 1.4))
            painter.setBrush(QColor(glow["color"]))
            painter.drawEllipse(centre, 8 if chosen else 6.5, 8 if chosen else 6.5)
        painter.end()


LOOK_DRAWERS = "background_drawer", "entrance_drawer", "icon_drawer", "photo_drawer"


class SlideLookMixin:
    # ----- shared drawer frame ---------------------------------------------------------------
    def _look_drawer(self, caption, close):
        drawer = QFrame(self)
        drawer.setObjectName("effectsDrawer")   # styled with the Effects drawer (style_effects_drawer)
        drawer.hide()
        outer = QVBoxLayout(drawer)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(10)
        top = QHBoxLayout()
        title = localized_widget(QLabel, msg(caption))
        title.setObjectName("effectsDrawerTitle")
        top.addWidget(title)
        top.addStretch(1)
        button = QToolButton()
        button.setObjectName("effectsDrawerClose")
        button.setText("✕")
        button.setFixedSize(28, 28)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(button, "setToolTip", msg("Close"))
        set_caption(button, "setAccessibleName", msg("Close"))
        button.clicked.connect(close)
        top.addWidget(button)
        outer.addLayout(top)
        scroll = QScrollArea()
        scroll.setObjectName("effectsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        page = QWidget()
        page.setObjectName("effectSettings")
        scroll.setWidget(page)
        outer.addWidget(scroll, 1)
        body = QVBoxLayout(page)
        body.setContentsMargins(0, 0, 4, 0)
        body.setSpacing(10)
        return drawer, body

    @staticmethod
    def _look_grid():
        holder = QWidget()
        holder.setObjectName("effectSettings")
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        return holder, grid

    @staticmethod
    def _look_row(grid, caption, *widgets):
        label = localized_widget(QLabel, msg(caption)) if caption else QLabel()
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
                line.addWidget(widget, 1 if isinstance(widget, (ChoiceBox, DecimalBox, ValueBar)) else 0)
        number = grid.rowCount()
        grid.addWidget(label, number, 0)
        grid.addWidget(holder, number, 1)
        return label, holder

    def _look_slider(self, low, high, unit, callback):
        slider = ValueBar()
        slider.setObjectName("effectSlider")
        slider.setRange(low, high)
        pill = self._pill()
        slider.valueChanged.connect(lambda value: (pill.setText(f"{value}{unit}"), callback(value)))
        return slider, pill

    def _look_section(self, body, caption, key, opened=False):
        """A folded part of a drawer: a quiet heading that opens it, closed until wanted."""
        toggle = QPushButton()
        toggle.setObjectName("lookSection")
        toggle.setCheckable(True)
        toggle.setFlat(True)
        toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        toggle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        content = QWidget()
        content.setObjectName("effectSettings")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        def show(opened, remember=True):
            toggle.setText(("▾  " if opened else "▸  ") + str(msg(caption)))
            content.setVisible(opened)
            if remember:
                folded = dict(self.settings.get("look_sections", {}))
                folded[key] = opened
                self.settings["look_sections"] = folded

        toggle.toggled.connect(show)
        opened = bool(self.settings.get("look_sections", {}).get(key, opened))
        toggle.setChecked(opened)
        show(opened, False)
        body.addWidget(toggle)
        body.addWidget(content)
        return layout

    def _open_look_drawer(self, drawer):
        for name in LOOK_DRAWERS:
            other = getattr(self, name, None)
            if other is not None and other is not drawer:
                other.hide()
        self.insert_buttons["icon"].setChecked(False)
        self.close_effects_drawer()
        drawer.setStyleSheet(self.effects_drawer.styleSheet() + self._look_extra_style())
        self.seat_drawer(drawer)

    def _look_extra_style(self):
        light = getattr(self, "_theme_is_light", False)
        c = design.tokens(self)
        ink, soft, tile, tile_hover, edge = c["ink"], c["muted"], c["field"], c["field_over"], c["rule"]
        surface = c["panel"]
        from app.widgets.bar_colour import contrast, glow
        lit = glow(self)
        accent, accent_hover = lit.name(), lit.lighter(112).name() if not light else lit.darker(110).name()
        accent_ink = "#101216" if contrast(lit, QColor("#101216")) >= contrast(lit, QColor("#ffffff")) else "#ffffff"
        accent_soft = f"rgba({lit.red()},{lit.green()},{lit.blue()},46)"
        pane = "#fbfbfc" if light else "#1d1f24"
        from app.core import APP_DIR
        chevron = (APP_DIR / "assets" / "ui" / f"chevron-down-{'light' if light else 'dark'}.svg").as_posix()
        return f"""
            QFrame#effectsDrawer QComboBox::down-arrow {{image:url({chevron});width:12px;height:12px;}}
            QScrollArea#effectsScroll > QWidget {{background:transparent;}}
            QFrame#effectsDrawer QComboBox::drop-down {{border:0;background:transparent;width:22px;}}
            QPushButton#lookSection {{background:transparent;border:0;color:{soft};text-align:left;padding:6px 0 2px 0;
                                      font:700 11px "Segoe UI";letter-spacing:0.6px;}}
            QPushButton#lookSection:hover {{color:{ink};}}
            QToolButton#effectChip {{background:{tile};color:{ink};border:1px solid transparent;border-radius:3px;
                                     min-height:30px;padding:0 6px;font:600 12px "Segoe UI";}}
            QToolButton#effectChip:hover {{background:{tile_hover};}}
            QToolButton#effectChip:checked {{background:{ink};color:{surface};border-color:{ink};}}
            QToolButton#effectChip:disabled {{color:{soft};}}
            QFrame#animPane {{background:{pane};border:1px solid {edge};border-radius:3px;}}
            QLabel#animPaneTitle {{color:{ink};font:700 12px "Segoe UI";background:transparent;}}
            QLabel#animPaneCount {{color:{accent};background:{accent_soft};border-radius:3px;padding:0 6px;
                                   font:700 11px "Segoe UI";min-height:16px;}}
            QLabel#animPaneEmpty {{color:{soft};font:12px "Segoe UI";padding:14px 6px;background:transparent;}}
            QLabel#animPaneHint {{color:{soft};font:11px "Segoe UI";background:transparent;}}
            QPushButton#animPlayAll {{background:{accent};color:{accent_ink};border:0;border-radius:3px;
                                     min-height:26px;max-height:26px;padding:0 10px;font:700 11px "Segoe UI";}}
            QPushButton#animPlayAll:hover {{background:{accent_hover};}}
            QPushButton#animPlayAll:disabled {{background:{tile};color:{soft};}}
            QListWidget#entranceOrder {{background:transparent;border:0;outline:0;}}
            QListWidget#entranceOrder::item {{background:transparent;border:0;}}
            QDoubleSpinBox#effectNumber, QComboBox#effectChoice {{background:{tile};color:{ink};border:1px solid {edge};
                                        border-radius:3px;padding:2px 6px;}}
        """

    def close_look_drawers(self):
        for name in LOOK_DRAWERS:
            drawer = getattr(self, name, None)
            if drawer is not None:
                drawer.hide()
        canvas = getattr(self, "slide_canvas", None)
        if canvas is not None and (canvas.trigger_shown or canvas.trigger_pick):
            canvas.trigger_shown = None
            canvas.end_trigger_pick()
        if hasattr(self, "insert_buttons"):
            self.insert_buttons["icon"].setChecked(False)
        if hasattr(self, "tools_panel"):
            self.free_drawer_room()
        button = getattr(self, "shape_effect_button", None)
        if button is not None and button.isCheckable():
            button.setChecked(False)

    def restyle_look_drawers(self):
        for drawer in (getattr(self, name, None) for name in LOOK_DRAWERS):
            if drawer is not None:
                drawer.setStyleSheet(self.effects_drawer.styleSheet() + self._look_extra_style())
        if getattr(self, "icon_drawer", None) is not None:
            self.icon_picker.restyle()
        if getattr(self, "photo_drawer", None) is not None:
            self.photo_picker.restyle()

    # ===== Background ========================================================================
    def build_background_drawer(self):
        drawer, body = self._look_drawer("Background", self.close_look_drawers)
        self.background_drawer = drawer
        self._look_history = (None, 0.0)
        self._look_colors = ["#141517", "#2a2d31", "#ff5a2e"]
        self._look_glow = 0
        grid = QGridLayout()
        grid.setSpacing(6)
        self.background_tiles = {}
        presets = [("", "Plain")] + [(key, caption) for key, (caption, _) in BACKGROUND_PRESETS.items()]
        for number, (key, caption) in enumerate(presets):
            tile = self._tile(caption)
            tile.setIconSize(TILE_ICON)
            tile.clicked.connect(lambda _=False, value=key: self.apply_background_preset(value))
            self.background_tiles[key] = tile
            grid.addWidget(tile, number // 3, number % 3)
        body.addLayout(grid)

        holder, rows = self._look_grid()
        self.look_kind = ChoiceBox()
        self.look_kind.setObjectName("effectChoice")
        self.look_kind.setMinimumHeight(30)
        for value, caption in BACKGROUND_KINDS.items():
            self.look_kind.addItem(str(msg(caption)), value)
        self.look_kind.currentIndexChanged.connect(lambda _: self.set_background_kind(self.look_kind.currentData()))
        self._look_row(rows, "Fill", self.look_kind)
        self.look_swatches = []
        for number in range(3):
            button = self._swatch_button("Color", lambda _=False, n=number: self.pick_background_color(n))
            self.look_swatches.append(button)
        self.look_third = self._tool("+", "Third color", self.toggle_third_color)
        self.look_angle = self._spin(0, 359, "°", lambda value: self.change_background("angle", value))
        self.look_angle.setWrapping(True)
        self._look_row(rows, "Colors", *self.look_swatches, self.look_third, None)
        self.look_angle_row = self._look_row(rows, "Angle", self.look_angle, None)
        body.addWidget(holder)

        pattern = self._look_section(body, "Pattern", "pattern")
        holder, rows = self._look_grid()
        self.look_pattern = ChoiceBox()
        self.look_pattern.setObjectName("effectChoice")
        self.look_pattern.setMinimumHeight(30)
        for value, caption in PATTERNS.items():
            self.look_pattern.addItem(str(msg(caption)), value)
        self.look_pattern.currentIndexChanged.connect(lambda _: self.set_background_pattern(self.look_pattern.currentData()))
        self._look_row(rows, "Pattern", self.look_pattern)
        self.look_pattern_size = self._look_slider(12, 120, "", lambda value: self.change_pattern("size", value))
        self.look_pattern_rows = [self._look_row(rows, "Size", *self.look_pattern_size)]
        self.look_pattern_opacity = self._look_slider(1, 40, "%", lambda value: self.change_pattern("opacity", value))
        self.look_pattern_rows.append(self._look_row(rows, "Opacity", *self.look_pattern_opacity))
        pattern.addWidget(holder)

        light = self._look_section(body, "Lights", "light")
        self.glow_pad = GlowPad()
        self.glow_pad.moved.connect(self.move_glow)
        self.glow_pad.picked.connect(self.pick_glow)
        light.addWidget(self.glow_pad)
        self.look_glow_first = localized_widget(QPushButton, msg("Add light"))
        self.look_glow_first.setObjectName("effectRemove")
        self.look_glow_first.setCursor(Qt.CursorShape.PointingHandCursor)
        self.look_glow_first.clicked.connect(self.add_glow)
        light.addWidget(self.look_glow_first)
        holder, rows = self._look_grid()
        self.look_glow_color = self._swatch_button("Color", self.pick_glow_color)
        self.look_glow_add = self._tool("+", "Add light", self.add_glow)
        self.look_glow_remove = self._tool("−", "Remove light", self.remove_glow)
        colour_row = self._look_row(rows, "Color", self.look_glow_color, None, self.look_glow_add, self.look_glow_remove)
        self.look_glow_size = self._look_slider(10, 100, "%", lambda value: self.change_glow("size", value / 100))
        self.look_glow_rows = [colour_row, self._look_row(rows, "Size", *self.look_glow_size)]
        self.look_glow_strength = self._look_slider(5, 100, "%", lambda value: self.change_glow("strength", value))
        self.look_glow_rows.append(self._look_row(rows, "Intensity", *self.look_glow_strength))
        light.addWidget(holder)
        body.addStretch(1)

    def open_slide_area_menu(self, x, y, global_pos):
        """Right click on an empty part of the slide: things to add, the slide's look, the slide itself."""
        from app.widgets.slide_menu import add_tiles, menu_colours, menu_icon, styled_menu
        canvas = self.slide_canvas
        menu = styled_menu(canvas)
        menu.aboutToHide.connect(menu.deleteLater)
        ink = menu_colours(canvas)["ink"]
        made = self.insert_icons(ink)
        add_tiles(menu, [(made["text"], "Text", lambda: canvas.place_text(x, y)),
                         (made["shape"], "Shape", lambda: self.add_canvas_shape("rectangle")),
                         (made["media"], "Image", self.add_canvas_image),
                         (made["poll"], "Poll", self.add_canvas_poll)])

        def item(kind, caption, callback, keys=None):
            action = menu.addAction(menu_icon(kind, ink), str(msg(caption)) + (f"\t{keys}" if keys else ""))
            action.triggered.connect(lambda _=False: callback())
            return action

        if canvas.can_paste():
            menu.addSeparator()
            item("paste", "Paste", lambda: (canvas.paste_at(x, y), canvas.setFocus()),
                 "Ctrl+V")
        menu.addSeparator()
        item("speech", "Add comment", lambda: self.new_comment((x, y)), "Ctrl+Shift+M")
        item("background", "Background", self.open_background_drawer)
        item("image", "Change background image" if canvas.background_image else "Background image",
             self.choose_background_image)
        if canvas.background_image:
            def drop_picture():
                canvas.push_history()
                canvas.background_image = ""
                canvas.update()
            item("image-off", "Remove background image", drop_picture)
        self.add_transition_menu(menu, canvas)
        if canvas.items:
            menu.addSeparator()
            item("select", "Select all", canvas.select_all, "Ctrl+A")
            if not all(entry.get("locked") for entry in canvas.items):
                item("lock", "Lock all positions", lambda: canvas.lock_all(True))
            if any(entry.get("locked") for entry in canvas.items):
                item("unlock", "Unlock all positions", lambda: canvas.lock_all(False))
        menu.addSeparator()
        item("slide-plus", "New slide", self.insert_design_page)
        item("duplicate", "Duplicate slide", lambda: self.duplicate_design_page(self.design_index))
        item("transition", "Duplicate with Morph", lambda: self.duplicate_with_morph(self.design_index))
        item("settings", "Slide settings", self.slide_options)
        item("play", "Preview", self.preview_design)
        if len(self.design_pages) > 1:
            menu.addSeparator()
            item("delete", "Delete slide", self.delete_design_page)
        menu.exec(global_pos)

    def open_background_drawer(self):
        if getattr(self, "background_drawer", None) is None:
            self.build_background_drawer()
        if self.background_drawer.isVisible():
            self.close_look_drawers()
            return
        self._look_history = (None, 0.0)
        self._open_look_drawer(self.background_drawer)
        self.refresh_background_drawer()

    def background_editable(self):
        canvas = self.slide_canvas
        return not canvas.selection_group and not (0 <= canvas.selected < len(canvas.items)) and not canvas.draw_tool

    def refresh_background_drawer(self):
        drawer = getattr(self, "background_drawer", None)
        if drawer is None or not drawer.isVisible():
            return
        if not self.background_editable():
            self.close_look_drawers()
            return
        canvas = self.slide_canvas
        style = clean_style(canvas.background_style) or {}
        kind = style.get("kind", "solid")
        if style.get("colors"):
            self._look_colors = (list(style["colors"]) + self._look_colors[len(style["colors"]):])[:3]
            self._look_count = len(style["colors"])
        else:
            self._look_count = getattr(self, "_look_count", 2)
        controls = (self.look_kind, self.look_angle, self.look_pattern, self.look_pattern_size[0],
                    self.look_pattern_opacity[0], self.look_glow_size[0], self.look_glow_strength[0])
        blocked = [control.blockSignals(True) for control in controls]
        try:
            self.look_kind.setCurrentIndex(max(0, self.look_kind.findData(kind)))
            self.look_angle.setValue(int(style.get("angle", 90)))
            pattern = style.get("pattern") or {}
            self.look_pattern.setCurrentIndex(max(0, self.look_pattern.findData(pattern.get("kind", ""))))
            size = pattern.get("size", PATTERN_DEFAULT["size"])
            opacity = pattern.get("opacity", PATTERN_DEFAULT["opacity"])
            self.look_pattern_size[0].setValue(size)
            self.look_pattern_size[1].setText(str(size))
            self.look_pattern_opacity[0].setValue(opacity)
            self.look_pattern_opacity[1].setText(f"{opacity}%")
            glows = style.get("glows", [])
            self._look_glow = min(self._look_glow, max(0, len(glows) - 1))
            glow = glows[self._look_glow] if glows else GLOW_DEFAULT
            self.look_glow_size[0].setValue(round(glow["size"] * 100))
            self.look_glow_size[1].setText(f"{round(glow['size'] * 100)}%")
            self.look_glow_strength[0].setValue(round(glow["strength"]))
            self.look_glow_strength[1].setText(f"{round(glow['strength'])}%")
        finally:
            for control, was in zip(controls, blocked):
                control.blockSignals(was)
        blend = kind in ("linear", "radial")
        for number, button in enumerate(self.look_swatches):
            if not blend:
                button.setVisible(number == 0)
                button.setIcon(_swatch(QColor(canvas.background).name()))
            else:
                button.setVisible(number < self._look_count)
                button.setIcon(_swatch(self._look_colors[number]))
        self.look_third.setVisible(blend)
        self.look_third.setText("−" if self._look_count == 3 else "+")
        set_caption(self.look_third, "setToolTip", msg("Two colors" if self._look_count == 3 else "Third color"))
        for widget in self.look_angle_row:
            widget.setVisible(kind == "linear")
        for row in self.look_pattern_rows:
            for widget in row:
                widget.setVisible(bool(style.get("pattern")))
        glows = style.get("glows", [])
        self.look_glow_color.setIcon(_swatch(glows[self._look_glow]["color"] if glows else "#ff5a2e"))
        self.look_glow_add.setVisible(len(glows) < MAX_GLOWS)
        self.look_glow_first.setVisible(not glows)       # nothing to colour, size or take away yet
        self.glow_pad.setVisible(bool(glows))
        for row in self.look_glow_rows:
            for widget in row:
                widget.setVisible(bool(glows))
        self.glow_pad.show_style(style, canvas.background, self._look_glow)
        signature = QColor(canvas.background).name()
        if getattr(self, "_look_tiles_for", None) != signature:
            self._look_tiles_for = signature
            for key, tile in self.background_tiles.items():
                preset = BACKGROUND_PRESETS[key][1] if key else None
                tile.setIcon(QIcon(QPixmap.fromImage(style_thumbnail(preset, canvas.background,
                                                                     TILE_ICON.width(), TILE_ICON.height()))))

    def _remember_background(self, key):
        now = time.monotonic()
        last, when = self._look_history
        if last != key or now - when > 1.2:
            self.slide_canvas.push_history()
        self._look_history = (key, now)

    def store_background(self, style, ground=None, key="style"):
        canvas = self.slide_canvas
        self._remember_background(key)
        style = clean_style(style)
        canvas.background_style = style
        colour = QColor(canvas.background)
        if ground is not None:
            colour = QColor(ground)
        elif style and style.get("colors"):
            colour = QColor(base_color(style, canvas.background))
        canvas.keep_words_readable(colour)
        canvas.background = colour
        canvas._glass_cache.clear()
        canvas.update()
        canvas.previewChanged.emit()
        self.refresh_background_drawer()

    def _current_style(self):
        return deepcopy(clean_style(self.slide_canvas.background_style) or {})

    def apply_background_preset(self, key):
        self._look_history = (None, 0.0)
        if not key:
            self.store_background(None, key="preset")
            return
        style = deepcopy(BACKGROUND_PRESETS[key][1])
        self.store_background(style, preset_ground(style, self.slide_canvas.background), key="preset")

    def set_background_kind(self, kind):
        style = self._current_style()
        if kind == "solid":
            style.pop("kind", None)
            style.pop("colors", None)
            style.pop("angle", None)
        else:
            style["kind"] = kind
            style["colors"] = self._look_colors[:getattr(self, "_look_count", 2)]
            style.setdefault("angle", 135)
        self.store_background(style, key="kind")

    def toggle_third_color(self):
        self._look_count = 2 if getattr(self, "_look_count", 2) == 3 else 3
        style = self._current_style()
        if style.get("colors"):
            style["colors"] = self._look_colors[:self._look_count]
        self.store_background(style, key="third")

    def pick_background_color(self, number):
        canvas = self.slide_canvas
        style = self._current_style()
        if not style.get("colors"):
            color = get_color(QColor(canvas.background), self, str(msg("Background color")))
            if color.isValid():
                self.store_background(style, color, key="color")
            return
        color = get_color(QColor(self._look_colors[number]), self, str(msg("Color")))
        if not color.isValid():
            return
        self._look_colors[number] = color.name()
        style["colors"] = self._look_colors[:self._look_count]
        self.store_background(style, key=f"color{number}")

    def change_background(self, key, value):
        style = self._current_style()
        if style.get(key) == value:
            return
        style[key] = value
        self.store_background(style, key=key)

    def set_background_pattern(self, kind):
        style = self._current_style()
        if not kind:
            style.pop("pattern", None)
        else:
            style["pattern"] = {**PATTERN_DEFAULT, **style.get("pattern", {}), "kind": kind}
        self.store_background(style, key="pattern")

    def change_pattern(self, key, value):
        style = self._current_style()
        if not style.get("pattern"):
            return
        style["pattern"][key] = value
        self.store_background(style, key="pattern." + key)

    def pick_glow(self, number):
        self._look_glow = number
        self.refresh_background_drawer()

    def move_glow(self, number, x, y):
        style = self._current_style()
        glows = style.get("glows", [])
        if number < len(glows):
            self._look_glow = number
            glows[number].update(x=x, y=y)
            self.store_background(style, key=f"glow{number}.move")

    def add_glow(self):
        style = self._current_style()
        glows = style.setdefault("glows", [])
        if len(glows) >= MAX_GLOWS:
            return
        spots = [(.22, .25), (.8, .75), (.75, .2)]
        colors = ["#ff5a2e", "#38c6ff", "#ffc24b"]
        x, y = spots[len(glows)]
        glows.append({**GLOW_DEFAULT, "x": x, "y": y, "color": colors[len(glows)]})
        self._look_glow = len(glows) - 1
        self.store_background(style, key="glow.add")

    def remove_glow(self):
        style = self._current_style()
        glows = style.get("glows", [])
        if self._look_glow < len(glows):
            glows.pop(self._look_glow)
            self._look_glow = max(0, self._look_glow - 1)
            if not glows:
                style.pop("glows")
            self.store_background(style, key="glow.remove")

    def change_glow(self, key, value):
        style = self._current_style()
        glows = style.get("glows", [])
        if self._look_glow < len(glows):
            glows[self._look_glow][key] = value
            self.store_background(style, key=f"glow{self._look_glow}.{key}")

    def pick_glow_color(self):
        style = self._current_style()
        glows = style.get("glows", [])
        if self._look_glow >= len(glows):
            return
        color = get_color(QColor(glows[self._look_glow]["color"]), self, str(msg("Color")))
        if color.isValid():
            glows[self._look_glow]["color"] = color.name()
            self.store_background(style, key=f"glow{self._look_glow}.color")

    # ===== Animation =========================================================================
    # Like PowerPoint's Animations tab and Animation Pane: four kinds (Entrance, Emphasis, Exit, Motion
    # Paths), each effect under PowerPoint's own name, its Effect Options, start, delay and length, and
    # the slide's one sequence as a list to reorder, select, try and remove.
    KIND_MARKS = {"entr": "#3fb950", "emph": "#e3b341", "exit": "#f85149", "path": "#58a6ff"}

    def build_entrance_drawer(self):
        from PySide6.QtWidgets import QStackedWidget
        from app.animations import CATALOGUE, CLASSES
        drawer, body = self._look_drawer("Animation", self.close_look_drawers)
        self.entrance_drawer = drawer
        self._entrance_history = (None, None, 0.0)
        self._anim_kind = "entr"
        self._pane_entry = None
        self._adding = False

        tabs = QGridLayout()
        tabs.setSpacing(6)
        self.anim_tabs = {}
        tab_group = QButtonGroup(drawer)
        tab_group.setExclusive(True)
        for number, (kind, caption) in enumerate(CLASSES):
            tab = self._captioned(QToolButton(), caption)
            tab.setObjectName("effectChip")
            tab.setCheckable(True)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            tab.setIcon(self._kind_icon(kind))
            tab.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            tab.clicked.connect(lambda _=False, value=kind: self.set_anim_kind(value))
            tab_group.addButton(tab)
            self.anim_tabs[kind] = tab
            tabs.addWidget(tab, number // 2, number % 2)
        body.addLayout(tabs)
        self._chip_grids = [(tabs, list(self.anim_tabs.values()))]

        self.entrance_chips, self.anim_chips = {}, {}
        chip_group = QButtonGroup(drawer)
        chip_group.setExclusive(True)
        self._anim_chip_group = chip_group

        def chip_grid(kind, entries):
            # PowerPoint's own names, two to a row so the longer ones are read whole.
            chips = QGridLayout()
            chips.setSpacing(6)
            for number, (key, caption) in enumerate(entries):
                chip = self._captioned(QToolButton(), caption)
                chip.setObjectName("effectChip")
                chip.setCheckable(True)
                chip.setCursor(Qt.CursorShape.PointingHandCursor)
                chip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                chip.clicked.connect(lambda _=False, k=kind, value=key: self.pick_animation(k, value))
                chip_group.addButton(chip)
                self.anim_chips[(kind, key)] = chip
                if kind == "entr":
                    self.entrance_chips[key] = chip
                chips.addWidget(chip, number // 2, number % 2)
            self._chip_grids.append((chips, [chips.itemAt(n).widget() for n in range(chips.count())]))
            return chips

        self.anim_pages = QStackedWidget()
        self.anim_pages.setObjectName("effectSettings")
        self._anim_page_index = {}
        for kind, _caption in CLASSES:
            page = QWidget()
            page.setObjectName("effectSettings")
            column = QVBoxLayout(page)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(10)
            entries = CATALOGUE[kind]
            first = [(k, n) for k, n, g in entries if g == "basic"]
            column.addLayout(chip_grid(kind, ([("", "None")] if kind == "entr" else []) + first))
            for group_key, caption in (("more", "More effects"),):
                # Shine Up's own effects sit among PowerPoint's, after them.
                rest = [(k, n) for k, n, g in entries if g == "more"] + [(k, n) for k, n, g in entries if g == "ours"]
                if rest:
                    section = self._look_section(column, caption, f"anims.{kind}.{group_key}")
                    section.addLayout(chip_grid(kind, rest))
            self._anim_page_index[kind] = self.anim_pages.addWidget(page)
        body.addWidget(self.anim_pages)

        self.anim_add = localized_widget(QPushButton, msg("Add Animation"))
        self.anim_add.setObjectName("effectRemove")
        self.anim_add.setCheckable(True)
        self.anim_add.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self.anim_add, "setToolTip", msg("The next effect you pick is added, not swapped"))
        self.anim_add.toggled.connect(self._set_adding)
        body.addWidget(self.anim_add)

        holder, rows = self._look_grid()
        self.anim_settings = holder
        self.entrance_start = ChoiceBox()
        self.entrance_start.setObjectName("effectChoice")
        self.entrance_start.setMinimumHeight(30)
        for value, caption in ENTRY_STARTS.items():
            self.entrance_start.addItem(str(msg(caption)), value)
        self.entrance_start.currentIndexChanged.connect(
            lambda _: self.set_entrance_field("start", self.entrance_start.currentData()))
        self.entrance_rows = [self._look_row(rows, "Begins", self.entrance_start)]
        self.entrance_trigger = ChoiceBox()
        self.entrance_trigger.setObjectName("effectChoice")
        self.entrance_trigger.setMinimumHeight(30)
        self.entrance_trigger.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.entrance_trigger.setMinimumContentsLength(6)
        self.entrance_trigger.activated.connect(lambda number: self.choose_trigger(self._trigger_choices[number]))
        self._trigger_choices = []
        self.trigger_on_slide = localized_widget(QPushButton, msg("Choose on the slide"))
        self.trigger_on_slide.setObjectName("effectRemove")
        self.trigger_on_slide.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trigger_on_slide.clicked.connect(lambda: self.slide_canvas.pick_trigger(self._trigger_choices, self.choose_trigger))
        self.trigger_rows = [self._look_row(rows, "Object", self.entrance_trigger), self._look_row(rows, "", self.trigger_on_slide, None)]
        self.entrance_direction = ChoiceBox()
        self.entrance_direction.setObjectName("effectChoice")
        self.entrance_direction.setMinimumHeight(30)
        self.entrance_direction.currentIndexChanged.connect(
            lambda _: self.set_entrance_field("direction", self.entrance_direction.currentData()))
        self.entrance_direction_row = self._look_row(rows, "Effect Options", self.entrance_direction)
        self.anim_colour = QPushButton()
        self.anim_colour.setObjectName("effectRemove")
        self.anim_colour.setFixedSize(84, 28)
        self.anim_colour.setCursor(Qt.CursorShape.PointingHandCursor)
        self.anim_colour.clicked.connect(self.pick_anim_colour)
        self.anim_colour_row = self._look_row(rows, "Color", self.anim_colour, None)
        self.path_redraw = localized_widget(QPushButton, msg("Draw on slide"))
        self.path_redraw.setObjectName("effectRemove")
        self.path_redraw.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self.path_redraw, "setToolTip", msg("Draw the path again; its points can also be dragged on the slide"))
        self.path_redraw.clicked.connect(lambda: self.draw_custom_path())
        self.path_redraw_row = self._look_row(rows, "Custom Path", self.path_redraw, None)

        def seconds(low, high, key):
            box = DecimalBox()
            box.setObjectName("effectNumber")
            box.setRange(low, high)
            box.setSingleStep(0.1)
            box.setDecimals(1)
            box.setSuffix(" s")
            box.setMinimumHeight(28)
            box.valueChanged.connect(lambda value: self.set_entrance_field(key, round(value * 1000)))
            return box

        self.entrance_delay = seconds(0.0, 20.0, "delay")
        self.entrance_rows.append(self._look_row(rows, "Delay", self.entrance_delay))
        self.entrance_duration = seconds(0.1, 20.0, "duration")
        self.entrance_rows.append(self._look_row(rows, "Duration", self.entrance_duration))
        body.addWidget(holder)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.anim_remove = localized_widget(QPushButton, msg("Remove"))
        self.entrance_stagger = localized_widget(QPushButton, msg("One after another"))
        self.anim_remove.setObjectName("effectRemove")
        self.anim_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.anim_remove.clicked.connect(self.remove_animation)
        buttons.addWidget(self.anim_remove)
        body.addLayout(buttons)
        self.entrance_stagger.setObjectName("effectRemove")
        self.entrance_stagger.setCursor(Qt.CursorShape.PointingHandCursor)
        self.entrance_stagger.clicked.connect(self.stagger_selection)
        body.addWidget(self.entrance_stagger)

        # The Animation Pane: always in view, the slide's whole sequence as cards.
        pane = QFrame()
        pane.setObjectName("animPane")
        column = QVBoxLayout(pane)
        column.setContentsMargins(10, 10, 10, 10)
        column.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.anim_pane_title = localized_widget(QLabel, msg("Animation Pane"))
        self.anim_pane_title.setObjectName("animPaneTitle")
        self.anim_pane_count = QLabel()
        self.anim_pane_count.setObjectName("animPaneCount")
        self.entrance_preview = localized_widget(QPushButton, msg("Play all"))
        self.entrance_preview.setObjectName("animPlayAll")
        self.entrance_preview.setCursor(Qt.CursorShape.PointingHandCursor)
        self.entrance_preview.clicked.connect(self.preview_entrances)
        head.addWidget(self.anim_pane_title)
        head.addWidget(self.anim_pane_count)
        head.addStretch(1)
        head.addWidget(self.entrance_preview)
        column.addLayout(head)
        self.entrance_order = QListWidget()
        self.entrance_order.setObjectName("entranceOrder")
        self.entrance_order.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.entrance_order.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.entrance_order.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.entrance_order.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.entrance_order.setMouseTracking(True)
        self.entrance_order.setSpacing(2)
        self.entrance_order.setFrameShape(QFrame.Shape.NoFrame)
        self._pane_delegate = AnimationRowDelegate(self, self.entrance_order)
        self.entrance_order.setItemDelegate(self._pane_delegate)
        self.entrance_order.model().rowsMoved.connect(lambda *_: self.reorder_entrances())
        self.entrance_order.itemClicked.connect(self.select_from_order)
        self.entrance_order.itemDoubleClicked.connect(self.play_from_order)
        column.addWidget(self.entrance_order)
        self.anim_pane_empty = localized_widget(QLabel, msg("No animations on this slide yet. Choose an object, then an effect."))
        self.anim_pane_empty.setObjectName("animPaneEmpty")
        self.anim_pane_empty.setWordWrap(True)
        self.anim_pane_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.anim_pane_empty)
        hint = localized_widget(QLabel, msg("Drag to reorder · double-click to play"))
        hint.setObjectName("animPaneHint")
        hint.setWordWrap(True)
        self.anim_pane_hint = hint
        column.addWidget(hint)
        body.addSpacing(4)
        body.addWidget(pane)
        body.addStretch(1)
        self.set_anim_kind("entr", refresh=False)

    def _arrange_chips(self):
        """Two chips to a row; a name too long for half the drawer has a row of its own, or the drawer's edge would cut it."""
        body = self.anim_pages.parentWidget()
        room = body.parentWidget().width() - 20             # beside the scroll bar, whether it is there yet or not
        for grid, chips in self._chip_grids:
            for chip in chips:
                chip.ensurePolished()
            half = (room - grid.spacing()) / 2
            wide = [chip.minimumSizeHint().width() > half for chip in chips]
            row = column = 0
            for number, chip in enumerate(chips):
                whole = wide[number] or column == 0 and number + 1 < len(chips) and wide[number + 1]
                grid.removeWidget(chip)
                grid.addWidget(chip, row, column, 1, 2 if whole else 1)
                column = 0 if whole else 1 - column
                row += column == 0

    def _kind_icon(self, kind):
        """PowerPoint's colours for the four kinds: green in, yellow emphasis, red out, blue paths."""
        pix = QPixmap(20, 20)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.KIND_MARKS[kind]))
        if kind == "path":
            painter.setPen(QPen(QColor(self.KIND_MARKS[kind]), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            path = QPainterPath(QPointF(3, 15))
            path.cubicTo(7, 2, 13, 18, 17, 5)
            painter.drawPath(path)
        else:
            star = QPainterPath()
            import math
            for n in range(10):
                r = 8 if n % 2 == 0 else 3.6
                a = -math.pi / 2 + n * math.pi / 5
                point = QPointF(10 + r * math.cos(a), 10.5 + r * math.sin(a))
                star.moveTo(point) if n == 0 else star.lineTo(point)
            star.closeSubpath()
            painter.drawPath(star)
        painter.end()
        return QIcon(pix)

    def _set_adding(self, adding):
        self._adding = adding

    def set_anim_kind(self, kind, refresh=True):
        self._anim_kind = kind
        self.anim_tabs[kind].setChecked(True)
        shown = self._anim_page_index[kind]
        for number in range(self.anim_pages.count()):
            # The stack is as tall and wide as the page shown, not as its largest page.
            policy = QSizePolicy.Policy.Preferred if number == shown else QSizePolicy.Policy.Ignored
            self.anim_pages.widget(number).setSizePolicy(policy, policy)
        self.anim_pages.setCurrentIndex(shown)
        self.anim_pages.resize(self.anim_pages.width(), self.anim_pages.sizeHint().height())     # as wide as the drawer
        if refresh:
            self.refresh_entrance_drawer()

    def choose_shape_animation(self):
        """The Animation button on the bottom bar opens (or closes) the Animation drawer."""
        if getattr(self, "entrance_drawer", None) is None:
            self.build_entrance_drawer()
        if self.entrance_drawer.isVisible():
            self.close_look_drawers()
            return
        self._entrance_history = (None, None, 0.0)
        self._open_look_drawer(self.entrance_drawer)
        self._arrange_chips()
        self.refresh_entrance_drawer()

    def entrance_targets(self):
        canvas = self.slide_canvas
        if canvas.draw_tool:
            return []
        if canvas.selection_group:
            return [canvas.items[i] for i in canvas.selection_group if 0 <= i < len(canvas.items)]
        if 0 <= canvas.selected < len(canvas.items):
            return [canvas.items[canvas.selected]]
        return []

    def current_animation(self):
        """(item, anim) being set: anim None for the object's entrance; None when there is none."""
        from app.animations import anims_of
        targets = [item for item in self.entrance_targets() if not item.get("locked")]
        if len(targets) != 1:
            self._pane_entry = None
            return None
        item = targets[0]
        entry = getattr(self, "_pane_entry", None)
        if entry is not None and entry[0] is item and (entry[1] is None and animated_shape(item)
                                                       or entry[1] is not None and any(a is entry[1] for a in anims_of(item))):
            return entry
        kind = getattr(self, "_anim_kind", "entr")
        if kind == "entr":
            entry = (item, None) if animated_shape(item) else None
        else:
            same = [a for a in anims_of(item) if a.get("class") == kind]
            entry = (item, same[-1]) if same else None
        self._pane_entry = entry
        return entry

    def refresh_entrance_drawer(self):
        drawer = getattr(self, "entrance_drawer", None)
        if drawer is None or not drawer.isVisible():
            return
        from app.animations import colour_of, is_coloured, option, option_name, options_of
        from app.entrances import timing
        targets = [item for item in self.entrance_targets() if not item.get("locked")]
        kind = self._anim_kind
        for (chip_kind, key), chip in self.anim_chips.items():
            chip.setEnabled(bool(targets) and not (key == "typewriter" and
                                                   any(t.get("type", "text") != "text" for t in targets)))
        entry = self.current_animation()
        if kind == "entr":
            effects = {t.get("entry_effect", "") if animated_shape(t) else "" for t in targets}
            current = effects.pop() if len(effects) == 1 and targets else None
        else:
            current = entry[1].get("effect") if entry and entry[1] is not None and entry[1].get("class") == kind else None
        group = self._anim_chip_group
        group.setExclusive(False)
        for (chip_kind, key), chip in self.anim_chips.items():
            chip.setChecked(chip_kind == kind and current is not None and key == current)
        group.setExclusive(True)

        item, anim = entry if entry else (None, None)
        timed = entry is not None
        entry_kind = "entr" if anim is None else anim.get("class")
        effect = (item.get("entry_effect") if anim is None else anim.get("effect")) if timed else None
        choices = options_of(entry_kind, effect) if timed else ()
        if timed:
            chosen = option(anim) if anim is not None else (direction_of(item) if choices else None)
        controls = (self.entrance_start, self.entrance_delay, self.entrance_duration, self.entrance_direction)
        blocked = [control.blockSignals(True) for control in controls]
        try:
            self.entrance_direction.clear()
            for value in choices:
                self.entrance_direction.addItem(str(msg(option_name(entry_kind, effect, value))), value)
            if timed:
                start, delay, duration = timing(item, anim)
                self.entrance_start.setCurrentIndex(max(0, self.entrance_start.findData(self._fill_triggers(item, anim, start))))
                self.entrance_delay.setValue(delay / 1000)
                self.entrance_duration.setValue(duration / 1000)
                if choices:
                    self.entrance_direction.setCurrentIndex(max(0, self.entrance_direction.findData(chosen)))
        finally:
            for control, was in zip(controls, blocked):
                control.blockSignals(was)
        for row in self.entrance_rows:
            for widget in row:
                widget.setVisible(timed)
        waits = timed and self.entrance_start.currentData() == "object"
        for row in self.trigger_rows:
            for widget in row:
                widget.setVisible(waits)
        shown = self._trigger_choices[self.entrance_trigger.currentIndex()] if waits else None
        if self.slide_canvas.trigger_shown is not shown:
            self.slide_canvas.trigger_shown = shown
            self.slide_canvas.update()
        for widget in self.entrance_direction_row:
            widget.setVisible(bool(choices))
        drawn = timed and anim is not None and anim.get("class") == "path" and anim.get("effect") == "custom"
        for widget in self.path_redraw_row:
            widget.setVisible(drawn)
        coloured = timed and anim is not None and is_coloured(anim)
        for widget in self.anim_colour_row:
            widget.setVisible(coloured)
        if coloured:
            self.anim_colour.setIcon(_swatch(QColor(colour_of(anim))))
            self.anim_colour.setText(colour_of(anim).upper())
        self.anim_remove.setEnabled(timed)
        self.anim_add.setVisible(kind != "entr")
        self.entrance_stagger.setVisible(len(targets) > 1 and kind == "entr")
        self.entrance_preview.setEnabled(bool(self._sequence()))
        self._fill_entrance_order()

    def _object_names(self):
        """{id(object): a short name}, two with the same one told apart by a number."""
        names, met = {}, {}
        for item, (_sign, name) in zip(self.slide_canvas.items, self._layer_labels()):
            name = " ".join(name.split()) or str(msg("Text"))
            met[name] = met.get(name, 0) + 1
            names[id(item)] = name if met[name] == 1 else f"{name} ({met[name]})"
        return names

    def _fill_triggers(self, item, anim, start):
        """The objects this animation can wait for, in their list. How it really begins: on the next click
        when the object it waited for is gone."""
        items = self.slide_canvas.items
        names, self._trigger_choices = self._object_names(), triggers_for(items, item, anim)
        self._trigger_choices.sort(key=lambda one: one is not item)
        self.entrance_start.model().item(self.entrance_start.findData("object")).setEnabled(bool(self._trigger_choices))
        chosen = by_uid(items).get(trigger_uid(item, anim))
        at = next((n for n, one in enumerate(self._trigger_choices) if one is chosen), -1)
        self.entrance_trigger.clear()
        for one in self._trigger_choices:
            self.entrance_trigger.addItem(str(msg("The object itself")) if one is item else names[id(one)])
        self.entrance_trigger.setCurrentIndex(at)
        return "click" if start == "object" and at < 0 else start

    def choose_trigger(self, chosen):
        """The object whose click starts the chosen animation."""
        entry = self.current_animation()
        if entry is None:
            return
        items = self.slide_canvas.items
        if by_uid(items).get(trigger_uid(*entry)) is chosen:
            return
        self._entrance_history = (None, None, 0.0)
        self._remember_entrance("trigger")
        start_with(items, *entry, "object", name_trigger(items, chosen))
        self._entrance_changed()

    def _sequence(self):
        from app.entrances import timeline
        return timeline(self.slide_canvas.items)

    def _fill_entrance_order(self):
        from app.animations import NAMES
        canvas = self.slide_canvas
        listing = self.entrance_order
        labels = list(self._layer_labels())
        current = self._pane_entry
        self._filling_order = True
        listing.blockSignals(True)
        listing.clear()
        positions = {id(item): index for index, item in enumerate(canvas.items)}
        names, here = self._object_names(), by_uid(canvas.items)
        for number, (item, anim) in enumerate(self._sequence(), start=1):
            index = positions[id(item)]
            kind = "entr" if anim is None else anim.get("class")
            effect = item.get("entry_effect") if anim is None else anim.get("effect")
            effect_name = str(msg(NAMES[kind].get(effect, effect)))
            name = (labels[index][1] if index < len(labels) else "").strip() or effect_name
            start = item.get("entry_start", "with") if anim is None else anim.get("start", "with")
            waits = here.get(trigger_uid(item, anim))
            start = "click" if start == "object" and waits is None else start
            from app.entrances import timing
            row = QListWidgetItem(f"{number}  {name} · {effect_name}")
            row.setToolTip(f"{effect_name} · {msg(ENTRY_STARTS.get(start, 'With previous'))}" + (f": {names[id(waits)]}" if waits else ""))
            if waits is not None:
                effect_name += f" · {msg('The object itself') if waits is item else names[id(waits)]}"
            row.setData(Qt.ItemDataRole.UserRole + 1, {"number": number, "kind": kind, "name": name,
                                                        "effect": effect_name, "start": start,
                                                        "duration": timing(item, anim)[2]})
            row.setSizeHint(QSize(0, 46))
            spot = -1 if anim is None else next(n for n, a in enumerate(item.get("anims", [])) if a is anim)
            row.setData(Qt.ItemDataRole.UserRole, (index, spot))
            listing.addItem(row)
            if current is not None and current[0] is item and current[1] is anim:
                row.setSelected(True)
                listing.scrollToItem(row)
        listing.blockSignals(False)
        self._filling_order = False
        count = listing.count()
        listing.setFixedHeight(min(count, 7) * 50 + 6 if count else 0)   # rows of 46 and their spacing
        listing.setVisible(bool(count))
        self.anim_pane_empty.setVisible(not count)
        self.anim_pane_hint.setVisible(count > 1)
        self.anim_pane_count.setText(str(count) if count else "")

    def _entrance_changed(self):
        canvas = self.slide_canvas
        canvas.update()
        canvas.previewChanged.emit()
        self.refresh_entrance_drawer()
        item = self.tool_target()
        if item is not None and not canvas.draw_tool:
            self.shape_effect_button.setToolTip(str(msg("{0}: {1}", msg("Animation"),
                                                         msg(SHAPE_EFFECTS.get(item.get("entry_effect"), "None")))))

    def _remember_entrance(self, key):
        now = time.monotonic()
        targets = tuple(id(t) for t in self.entrance_targets())
        last_targets, last_key, when = self._entrance_history
        if last_targets != targets or last_key != key or now - when > 1.2:
            self.slide_canvas.push_history()
        self._entrance_history = (targets, key, now)

    def pick_animation(self, kind, key):
        if kind == "entr":
            return self.set_entrance_effect(key)
        from app.animations import new_anim
        targets = [t for t in self.entrance_targets() if not t.get("locked")]
        if not targets:
            return
        self._entrance_history = (None, None, 0.0)
        self._remember_entrance("anim")
        canvas = self.slide_canvas
        entry = self.current_animation()
        made, fresh = None, []
        for item in targets:
            if (not self._adding and entry is not None and entry[0] is item and entry[1] is not None
                    and entry[1].get("class") == kind):
                anim = entry[1]                       # PowerPoint's gallery swaps the chosen one
                anim["effect"] = key
                for field in ("direction", "color", "points"):
                    anim.pop(field, None)
                anim.update({k: v for k, v in new_anim(kind, key).items() if k == "points"})
            else:
                anim = new_anim(kind, key)
                anim["order"] = 1e6                   # at the end of the sequence
                item.setdefault("anims", []).append(anim)
                fresh.append((item, anim))
            made = made or (item, anim)
        place_new(canvas.items, fresh)
        self._pane_entry = made
        if self.anim_add.isChecked():
            self.anim_add.setChecked(False)
        if kind == "path" and key == "custom" and len(targets) == 1:
            self._entrance_changed()
            self.draw_custom_path(made, fresh=True)
            return
        if self.settings.get("animations_enabled", True) and len(targets) == 1:
            canvas.play_animation(*made)
        self._entrance_changed()

    def draw_custom_path(self, entry=None, fresh=False):
        """Custom Path: the path is drawn on the slide itself; a new one drawn and then cancelled goes."""
        entry = entry or self.current_animation()
        if entry is None or entry[1] is None:
            return
        item, anim = entry
        canvas = self.slide_canvas

        def done(made):
            if not made and fresh:
                item["anims"] = [a for a in item.get("anims", []) if a is not anim]
                if not item["anims"]:
                    item.pop("anims")
                normalise_order(canvas.items)
                self._pane_entry = None
            elif made and self.settings.get("animations_enabled", True):
                canvas.play_animation(item, anim)
            self._entrance_changed()

        canvas.start_path_drawing(item, anim, done)

    def set_entrance_effect(self, key):
        targets = [t for t in self.entrance_targets() if not t.get("locked")]
        if not targets:
            return
        self._entrance_history = (None, None, 0.0)
        self._remember_entrance("effect")
        canvas, fresh = self.slide_canvas, []
        for item in targets:
            if key and not (key == "typewriter" and item.get("type", "text") != "text"):
                if item.get("entry_effect") != key:
                    item.pop("entry_direction", None)      # each effect has directions of its own
                orders = [a.get("order") for a in item.get("anims", []) if isinstance(a.get("order"), (int, float))]
                if not animated_shape(item) and orders:
                    item["entry_order"] = min(orders) - .5  # it comes in before its other effects play
                if not animated_shape(item):
                    fresh.append((item, None))
                item["entry_effect"] = key
            elif not key:
                hand_on(canvas.items, item, None)
                for field in ("entry_effect", "entry_order", "entry_start", "entry_trigger", "entry_delay", "entry_duration",
                              "entry_direction"):
                    item.pop(field, None)
        place_new(canvas.items, fresh)
        self._pane_entry = (targets[0], None) if key and len(targets) == 1 and animated_shape(targets[0]) else None
        if key and self.settings.get("animations_enabled", True) and len(targets) == 1:
            canvas.play_shape_entrance(targets[0])
        self._entrance_changed()

    def set_entrance_field(self, key, value):
        """Begins, Effect Options, Delay or Duration of the chosen animation (an entrance or another)."""
        from app.animations import options_of
        from app.entrances import default_duration
        entry = self.current_animation()
        if entry is None:
            return
        item, anim = entry
        if anim is None:
            holder, field = item, "entry_" + key
            kind, effect = "entr", item.get("entry_effect")
            plain_duration = 500
        else:
            holder, field = anim, key
            kind, effect = anim.get("class"), anim.get("effect")
            plain_duration = default_duration(anim)
        first = (options_of(kind, effect) or (None,))[0]
        if kind == "entr" and effect == "rise":
            first = "up"
        defaults = {"start": "with", "delay": 0, "duration": plain_duration, "direction": first}
        items, current = self.slide_canvas.items, holder.get(field, defaults[key])
        if key == "start" and current == "object" and by_uid(items).get(trigger_uid(item, anim)) is None:
            current = "click"               # the object it waited for is gone
        if current == value:
            return
        waits = nearest_trigger(items, item, anim) if value == "object" else None
        if value == "object" and waits is None:
            return self.refresh_entrance_drawer()
        self._remember_entrance(key)
        if key == "start":
            start_with(items, item, anim, value, name_trigger(items, waits) if waits is not None else None)
        elif value == defaults[key]:
            holder.pop(field, None)
        else:
            holder[field] = value
        if key == "direction" and self.settings.get("animations_enabled", True):
            self.slide_canvas.play_animation(item, anim)     # the new direction, shown at once
        self._entrance_changed()

    def pick_anim_colour(self):
        from app.animations import colour_of
        entry = self.current_animation()
        if entry is None or entry[1] is None:
            return
        colour = get_color(QColor(colour_of(entry[1])), self, str(msg("Color")))
        if colour.isValid():
            self._remember_entrance("color")
            entry[1]["color"] = colour.name()
            if self.settings.get("animations_enabled", True):
                self.slide_canvas.play_animation(*entry)
            self._entrance_changed()

    def remove_animation(self):
        entry = self.current_animation()
        if entry is None:
            return
        item, anim = entry
        self.slide_canvas.push_history()
        hand_on(self.slide_canvas.items, item, anim)
        if anim is None:
            for field in ("entry_effect", "entry_order", "entry_start", "entry_trigger", "entry_delay", "entry_duration",
                          "entry_direction"):
                item.pop(field, None)
        else:
            item["anims"] = [a for a in item.get("anims", []) if a is not anim]
            if not item["anims"]:
                item.pop("anims")
        normalise_order(self.slide_canvas.items)
        self._pane_entry = None
        self._entrance_changed()

    def stagger_selection(self):
        targets = [t for t in self.entrance_targets() if not t.get("locked")]
        if len(targets) < 2:
            return
        self._entrance_history = (None, None, 0.0)
        self.slide_canvas.push_history()
        stagger(self.slide_canvas.items, targets)
        self._entrance_changed()
        self.preview_entrances()

    def preview_entrances(self):
        if self._sequence():
            self.slide_canvas.play_shape_entrance(chain_clicks=True)

    def _entry_of_row(self, row):
        canvas = self.slide_canvas
        index, spot = row.data(Qt.ItemDataRole.UserRole)
        if not 0 <= index < len(canvas.items):
            return None
        item = canvas.items[index]
        anims = item.get("anims", [])
        if spot >= 0 and spot >= len(anims):
            return None
        return item, (None if spot < 0 else anims[spot])

    def reorder_entrances(self):
        if getattr(self, "_filling_order", False):
            return
        listing = self.entrance_order
        entries = [self._entry_of_row(listing.item(row)) for row in range(listing.count())]
        if any(entry is None for entry in entries):
            return
        self.slide_canvas.push_history()
        for number, (item, anim) in enumerate(entries):
            if anim is None:
                item["entry_order"] = number
            else:
                anim["order"] = number
        self._entrance_changed()

    def select_from_order(self, row):
        entry = self._entry_of_row(row)
        if entry is None:
            return
        canvas = self.slide_canvas
        index = next(n for n, item in enumerate(canvas.items) if item is entry[0])
        if canvas.selected != index or canvas.selection_group:
            canvas.set_selection([index])
            canvas.update()
        self._pane_entry = entry
        self.set_anim_kind("entr" if entry[1] is None else entry[1].get("class"))

    def pane_action(self, row, action):
        entry = self._entry_of_row(row)
        if entry is None:
            return
        if action == "play":
            self.slide_canvas.play_animation(*entry)
        elif action == "remove":
            self.select_from_order(row)
            self._pane_entry = entry
            self.remove_animation()

    def play_from_order(self, row):
        entry = self._entry_of_row(row)
        if entry is not None:
            self.slide_canvas.play_animation(*entry)


def direction_of(item):
    from app.animations import direction
    return direction(item)


class AnimationRowDelegate(QStyledItemDelegate):
    """A row of the Animation Pane as a small card: its number, a marker in its kind's colour (green in,
    yellow emphasis, red out, blue path), the object and effect, how it starts and how long it takes;
    pointing at it shows play and remove."""
    BUTTON = 24

    def __init__(self, window, listing):
        super().__init__(listing)
        self.window_ = window
        self.listing = listing
        self.hover_row = -1
        self.hover_button = None
        listing.viewport().installEventFilter(self)

    def colours(self):
        from app.widgets.bar_colour import glow
        light = getattr(self.window_, "_theme_is_light", False)
        ink, soft, card, card_hover = (("#24272d", "#6b7079", "#ffffff", "#f3f4f7") if light
                                       else ("#eceef2", "#9a9ea7", "#26282e", "#2d3037"))
        edge = QColor("#e2e4e9" if light else "#32353d")
        return ink, soft, QColor(card), QColor(card_hover), edge, glow(self.window_)

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 46)

    def _buttons(self, rect):
        size = self.BUTTON
        y = rect.center().y() - size / 2
        remove = QRectF(rect.right() - 8 - size, y, size, size)
        play = QRectF(remove.left() - 4 - size, y, size, size)
        return {"play": play, "remove": remove}

    def paint(self, painter, option, index):
        from PySide6.QtWidgets import QStyle
        facts = index.data(Qt.ItemDataRole.UserRole + 1) or {}
        ink, soft, card, card_hover, edge, accent = self.colours()
        rect = QRectF(option.rect).adjusted(1, 1, -1, -1)
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = index.row() == self.hover_row
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(accent if chosen else edge, 1.4 if chosen else 1))
        painter.setBrush(card_hover if hovered or chosen else card)
        painter.drawRoundedRect(rect, 9, 9)
        kind_colour = QColor(SlideLookMixin.KIND_MARKS.get(facts.get("kind"), "#888888"))
        # The kind as a slim lit bar down the left edge.
        bar = QRectF(rect.left() + 4, rect.top() + 9, 3, rect.height() - 18)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(kind_colour)
        painter.drawRoundedRect(bar, 1.5, 1.5)
        # The number in a small ring.
        ring = QRectF(rect.left() + 13, rect.center().y() - 10, 20, 20)
        painter.setPen(QPen(accent if chosen else edge, 1.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(ring)
        font = painter.font()
        font.setFamily("Segoe UI")
        font.setPixelSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(ink))
        painter.drawText(ring, Qt.AlignmentFlag.AlignCenter, str(facts.get("number", "")))
        # Right side: start mark and length, or the buttons while pointed at.
        right = rect.right() - 8
        if hovered:
            buttons = self._buttons(rect)
            for name, box in buttons.items():
                lit = self.hover_button == name
                painter.setPen(Qt.PenStyle.NoPen)
                tint = QColor(accent if name == "play" else "#e5534b")
                tint.setAlpha(230 if lit else 40)
                painter.setBrush(tint)
                painter.drawRoundedRect(box, 7, 7)
                mark = QColor("#ffffff") if lit else QColor(accent if name == "play" else "#e5534b")
                painter.setPen(QPen(mark, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                c = box.center()
                if name == "play":
                    tri = QPainterPath(QPointF(c.x() - 3, c.y() - 5))
                    tri.lineTo(c.x() + 5, c.y())
                    tri.lineTo(c.x() - 3, c.y() + 5)
                    tri.closeSubpath()
                    painter.setBrush(mark)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawPath(tri)
                else:
                    painter.drawLine(QPointF(c.x() - 4, c.y() - 4), QPointF(c.x() + 4, c.y() + 4))
                    painter.drawLine(QPointF(c.x() + 4, c.y() - 4), QPointF(c.x() - 4, c.y() + 4))
            right = buttons["play"].left() - 6
        else:
            font.setBold(False)
            font.setPixelSize(11)
            painter.setFont(font)
            seconds = f"{facts.get('duration', 0) / 1000:.1f} s"
            width = painter.fontMetrics().horizontalAdvance(seconds)
            painter.setPen(QColor(soft))
            painter.drawText(QRectF(right - width, rect.top(), width, rect.height()),
                             Qt.AlignmentFlag.AlignVCenter, seconds)
            right -= width + 8
            self._start_mark(painter, QPointF(right - 7, rect.center().y()), facts.get("start", "with"), soft, accent)
            right -= 20
        # Object (bold) over effect (its kind's colour, softened).
        left = ring.right() + 9
        text_box = QRectF(left, rect.top() + 6, max(10.0, right - left), 17)
        font.setPixelSize(12)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(ink))
        painter.drawText(text_box, Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(facts.get("name", ""), Qt.TextElideMode.ElideRight,
                                                          int(text_box.width())))
        font.setPixelSize(11)
        font.setBold(False)
        painter.setFont(font)
        effect_box = text_box.translated(0, 17)
        painter.setPen(kind_colour.darker(130) if getattr(self.window_, "_theme_is_light", False) else kind_colour)
        painter.drawText(effect_box, Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(facts.get("effect", ""), Qt.TextElideMode.ElideRight,
                                                          int(effect_box.width())))
        painter.restore()

    @staticmethod
    def _start_mark(painter, at, start, soft, accent):
        """On click: a pointer's click; after previous: a small clock; with previous: two lines side by side."""
        painter.save()
        painter.setPen(QPen(QColor(accent if start in ("click", "object") else soft), 1.5, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        x, y = at.x(), at.y()
        if start == "click":
            painter.drawRoundedRect(QRectF(x - 4, y - 6, 8, 12), 4, 4)
            painter.drawLine(QPointF(x, y - 6), QPointF(x, y - 2))
        elif start == "object":
            painter.drawRect(QRectF(x - 6.5, y - 6.5, 9, 9))
            arrow = QPainterPath(QPointF(x - .5, y - 1))
            for across, down in ((x - .5, y + 7), (x + 1.6, y + 5), (x + 5, y + 4.4)):
                arrow.lineTo(across, down)
            arrow.closeSubpath()
            painter.fillPath(arrow, QColor(accent))
        elif start == "after":
            painter.drawEllipse(QPointF(x, y), 6, 6)
            painter.drawLine(QPointF(x, y), QPointF(x, y - 3.5))
            painter.drawLine(QPointF(x, y), QPointF(x + 2.8, y + 1.2))
        else:
            painter.drawLine(QPointF(x - 2.5, y - 5), QPointF(x - 2.5, y + 5))
            painter.drawLine(QPointF(x + 2.5, y - 5), QPointF(x + 2.5, y + 5))
        painter.restore()

    def eventFilter(self, watched, event):
        from PySide6.QtCore import QEvent
        kind = event.type()
        if kind == QEvent.Type.MouseMove:
            index = self.listing.indexAt(event.position().toPoint())
            row = index.row() if index.isValid() else -1
            button = None
            if row >= 0:
                rect = QRectF(self.listing.visualRect(index)).adjusted(1, 1, -1, -1)
                button = next((name for name, box in self._buttons(rect).items()
                               if box.contains(event.position())), None)
            if (row, button) != (self.hover_row, self.hover_button):
                self.hover_row, self.hover_button = row, button
                watched.setCursor(Qt.CursorShape.PointingHandCursor if button else Qt.CursorShape.ArrowCursor)
                watched.update()
        elif kind == QEvent.Type.Leave:
            self.hover_row, self.hover_button = -1, None
            watched.update()
        elif kind == QEvent.Type.MouseButtonPress and self.hover_button and event.button() == Qt.MouseButton.LeftButton:
            row = self.listing.item(self.hover_row)
            action = self.hover_button
            if row is not None:
                self.window_.pane_action(row, action)
            return True
        return False
