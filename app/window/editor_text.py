"""Text toolbar: typography, alignment, colours and outlines."""
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QTextCursor

from app.color_pick import get_color
from app.core import SHAPES, msg, set_caption
from app.graphics import resolved_text_alignment
from app.rich_text import strip_run_key


class EditorTextMixin:
    def position_typography_toolbar(self, index):
        toolbar = getattr(self, "typography_toolbar", None)
        if toolbar is None:
            return
        if not (0 <= index < len(self.slide_canvas.items)):
            toolbar.hide()
            return
        toolbar.setVisible(not self.slide_canvas.items[index].get("countdown"))

    def fit_dock_tools(self):
        """Insert bar: labelled buttons when there is room, icons only on narrow windows."""
        if not hasattr(self, "insert_buttons"):
            return
        labelled = Qt.ToolButtonStyle.ToolButtonTextUnderIcon
        first = next(iter(self.insert_buttons.values()))
        if first.toolButtonStyle() == labelled:
            self._insert_bar_width = self.bottom_dock.sizeHint().width()
        needed = getattr(self, "_insert_bar_width", 600) + self.editor_nav.sizeHint().width() + self.editor_zoom.sizeHint().width() + 40
        style = labelled if self.preview_panel.width() >= needed else Qt.ToolButtonStyle.ToolButtonIconOnly
        for button in self.insert_buttons.values():
            if button.toolButtonStyle() != style:
                button.setToolButtonStyle(style)
                if style == labelled:
                    button.setMinimumWidth(54)
                    button.setMaximumWidth(16777215)
                else:
                    button.setFixedWidth(46)
        if style != labelled:
            # Closer together before the last ones would go under the panel beside them.
            buttons = [button for button in self.insert_buttons.values() if not button.isHidden()]
            others = self.bottom_dock.sizeHint().width() - sum(button.width() for button in buttons)
            width = max(28, min(46, (self.preview_panel.width() - 16 - others) // max(1, len(buttons))))
            for button in self.insert_buttons.values():
                button.setFixedWidth(width)
        self.slide_position_label.setVisible(self.preview_panel.width() >= 420)

    def finish_workshop_motion(self):
        if self.workshop_motion.state() == self.workshop_motion.State.Running:
            self.workshop_motion.stop()
            self.shape_workshop(self.workshop_width)

    def shape_workshop(self,width):
        from PySide6.QtGui import QRegion
        width = round(width)
        self.workshop_clip.setFixedWidth(width)
        height = self.toolbar_slot.height() if not self.toolbar_slot.isHidden() else self.context_bar.height()
        outline = QPainterPath()
        radius = 8
        outline.addRoundedRect(QRectF(0,0,width,height),radius,radius)
        self.workshop_clip.setMask(QRegion(outline.toFillPolygon().toPolygon()))

    def refresh_text_properties(self, index):
        valid = not self.slide_canvas.selection_group and 0 <= index < len(self.slide_canvas.items)
        item = self.slide_canvas.items[index] if valid else None
        is_text = valid and item.get("type", "text") == "text"
        # A countdown is set in its own panel: lines, letters and text styles mean nothing to it.
        self.toolbar_slot.setVisible(is_text and not item.get("countdown"))
        self.refresh_tool_context(item)
        self.refresh_shape_effects()
        self.refresh_entrance_drawer()
        self.refresh_background_drawer()
        compact = not valid and not self.slide_canvas.selection_group and not self.slide_canvas.draw_tool
        # Nothing selected: the inspector shows the slide's settings instead of object controls.
        self.context_bar.setVisible(not compact)
        self.slide_section.setVisible(compact)

        for widget in self.property_widgets:
            widget.setEnabled(is_text)
        if not valid:
            self.typography_toolbar.hide()
            return

        if not is_text:
            self.typography_toolbar.hide()
            return


        controls = [
            self.property_font,
            self.property_size,
            self.property_bold,
            self.property_italic,
            self.property_underline,
            self.property_strikeout,
            self.property_opacity,
            self.property_letter_spacing,
            self.property_line_spacing,
            self.property_alignment_button
        ]

        for control in controls:
            control.blockSignals(True)

        family = item.get("font_family", "Segoe UI")
        self.property_font.setCurrentIndex(self.property_font.findText(family))
        self.property_font.setPlaceholderText(family)
        for slider,value in ((self.weight_slider,item.get("font_weight",400)//100),
                             (self.outline_width,round(item.get("outline_width",0)*2))):
            slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(False)
        self.refresh_glyph_controls(item)
        self.property_size.setValue(item.get("font", 36))

        self.property_bold.setChecked(item.get("bold", False))
        self.property_italic.setChecked(item.get("italic", False))
        self.property_underline.setChecked(item.get("underline", False))
        self.property_strikeout.setChecked(item.get("strikeout", False))

        opacity = max(0, min(100, int(item.get("opacity", 100))))
        self.property_opacity.setValue(opacity)
        set_caption(self.property_opacity_value, 'setText', f"{opacity}%")

        self.property_letter_spacing.setValue(
            round(float(item.get("letter_spacing", 0.0)) * 10)
        )
        self.property_line_spacing.setValue(
            round(float(item.get("line_spacing", 0.0)) * 10)
        )

        set_caption(self.property_letter_spacing_value, 'setText', 
            f"{self.property_letter_spacing.value() / 10:.1f} px"
        )
        set_caption(self.property_line_spacing_value, 'setText', 
            f"{self.property_line_spacing.value() / 10:.1f} px"
        )

        alignment = resolved_text_alignment(item)
        if alignment not in ("left", "center", "right", "justify"):
            alignment = "left"
        self.property_alignment = alignment
        self.property_alignment_button.setIcon(
            self.make_alignment_icon(alignment)
        )
        set_caption(self.property_alignment_button, 'setToolTip', 
            msg("{0}: {1}", msg("Alignment"), msg(alignment.title()))
        )

        for control in controls:
            control.blockSignals(False)
        self.refresh_list_controls()

        color = item.get("color", QColor("#FFFFFF"))
        self.update_text_color_swatch(color)
        self.position_typography_toolbar(index)

    # ----- lists --------------------------------------------------------------------------------
    def make_list_icon(self, kind):
        pixmap = QPixmap(44, 44)
        pixmap.setDevicePixelRatio(2)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = QColor("#44494d" if getattr(self, "_theme_is_light", False) else "#e2e8f0")
        pen = QPen(ink, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        if kind in ("bullets", "numbering"):
            for row in range(3):
                y = 5.5 + row * 5.5
                painter.drawLine(QPointF(9, y), QPointF(19, y))
                if kind == "bullets":
                    painter.save()
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(ink)
                    painter.drawEllipse(QPointF(4.5, y), 1.6, 1.6)
                    painter.restore()
                else:
                    font = painter.font()
                    font.setPixelSize(5)
                    font.setBold(True)
                    painter.setFont(font)
                    painter.drawText(QRectF(1, y - 3.5, 6, 7), Qt.AlignmentFlag.AlignCenter, str(row + 1))
        else:
            for row, (start, end) in enumerate(((3, 19), (10, 19), (10, 19), (3, 19))):
                y = 4 + row * 4.6
                painter.drawLine(QPointF(start, y), QPointF(end, y))
            tip = 7.5 if kind == "indent" else 2.5
            back = 2.5 if kind == "indent" else 7.5
            painter.drawPolyline([QPointF(back, 9.8), QPointF(tip, 11.6), QPointF(back, 13.4)])
        painter.end()
        return QIcon(pixmap)

    def refresh_list_icons(self):
        for button, kind in ((getattr(self, "property_bullets", None), "bullets"),
                             (getattr(self, "property_numbering", None), "numbering"),
                             (getattr(self, "property_outdent", None), "outdent"),
                             (getattr(self, "property_indent", None), "indent")):
            if button is not None:
                button.setIcon(self.make_list_icon(kind))
        for button in (getattr(self, "property_bullets_more", None), getattr(self, "property_numbering_more", None)):
            if button is not None:
                button.setText("\u25be")

    def refresh_script_icons(self):
        from app.widgets.sentence_field import paint_sign
        for kind, button in getattr(self, "property_scripts", {}).items():
            picture = QPixmap(40, 40)
            picture.setDevicePixelRatio(2)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QPainter(picture)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint_sign(painter, kind, QPointF(10, 10), 18, "#20242a" if getattr(self, "_theme_is_light", False) else "#e8eaee")
            painter.end()
            button.setIcon(QIcon(picture))

    def use_script(self, kind):
        self.slide_canvas.set_script(kind)
        self.show_script(self.slide_canvas.script_here())

    def apply_look(self, key, wanted):
        """Bold, italic…: for the marked letters when some are marked, for the whole box otherwise."""
        if self.slide_canvas.words_marked():
            self.slide_canvas.set_marked_look(key, wanted)
        else:
            self.apply_text_properties()

    def look_by_key(self, key):
        canvas = self.slide_canvas
        if canvas.words_marked():
            canvas.set_marked_look(key, not canvas.marked_look().get(key))
        elif not canvas.selection_group and 0 <= canvas.selected < len(canvas.items) and not canvas.layer_locked(canvas.selected) \
                and canvas.items[canvas.selected].get("type", "text") == "text":
            getattr(self, "property_" + key).toggle()

    def show_looks(self):
        """The buttons tell how the marked letters look, or the box when none are marked."""
        canvas = self.slide_canvas
        if canvas.edited_item is None or canvas.edited_item.get("type", "text") != "text":
            return
        look = canvas.marked_look() if canvas.words_marked() else {}
        for key in ("bold", "italic", "underline", "strikeout"):
            button = getattr(self, "property_" + key)
            blocked = button.blockSignals(True)
            button.setChecked(bool(look.get(key, canvas.edited_item.get(key, False))))
            button.blockSignals(blocked)
        self.update_text_color_swatch(QColor(look.get("color", canvas.edited_item.get("color", "#FFFFFF"))))

    def show_script(self, name):
        for kind, button in self.property_scripts.items():
            button.setChecked(kind == name)

    def refresh_list_controls(self):
        if not hasattr(self, "property_bullets"):
            return
        state = self.slide_canvas.list_state()
        for button, kind in ((self.property_bullets, "bullet"), (self.property_numbering, "number")):
            blocked = button.blockSignals(True)
            button.setChecked(bool(state) and state["kind"] == kind)
            button.blockSignals(blocked)

    def _apply_list(self, change):
        canvas = self.slide_canvas
        canvas.apply_list(change)
        if 0 <= canvas.selected < len(canvas.items) and canvas.items[canvas.selected].get("type", "text") == "text":
            self.refresh_text_properties(canvas.selected)        # a first list turns centred words to the left
        self.refresh_list_controls()

    @staticmethod
    def _kept(value, **changes):
        """A list entry of a new kind or style, keeping the paragraph's level, colour and size."""
        out = {key: value[key] for key in ("lvl", "color", "size") if value and key in value}
        out.setdefault("lvl", 0)
        out.update(changes)
        return out

    def toggle_bullets(self, _checked=False):
        state = self.slide_canvas.list_state()
        if state and state["kind"] == "bullet":
            self._apply_list(lambda value: None)
        else:
            self._apply_list(lambda value: self._kept(value, kind="bullet"))

    def toggle_numbering(self, _checked=False):
        state = self.slide_canvas.list_state()
        if state and state["kind"] == "number":
            self._apply_list(lambda value: None)
        else:
            self._apply_list(lambda value: self._kept(value, kind="number", scheme="arabicPeriod"))

    def change_list_level(self, step):
        canvas = self.slide_canvas
        if canvas.inline_editor is not None:
            from app.lists import change_level
            change_level(canvas.inline_editor, step)
            canvas.inline_editor.setFocus()
            return
        self._apply_list(lambda value: {**value, "lvl": max(0, min(8, value["lvl"] + step)), "indent": None} if value else value)

    def _list_menu(self):
        from app.core import presentation_menu
        return presentation_menu(self)

    def show_bullet_menu(self):
        from PySide6.QtWidgets import QInputDialog
        from app.lists import BULLETS
        menu = self._list_menu()
        state = self.slide_canvas.list_state()
        none = menu.addAction(msg("None"))
        none.triggered.connect(lambda: self._apply_list(lambda value: None))
        menu.addSeparator()
        for char in BULLETS:
            action = menu.addAction(f"{char}    {char}    {char}")
            action.setCheckable(True)
            action.setChecked(bool(state) and state["kind"] == "bullet" and state.get("char", "•") == char)
            action.triggered.connect(lambda _=False, c=char: self._apply_list(
                lambda value: self._kept(value, kind="bullet", **({} if c == "•" else {"char": c}))))

        def custom():
            text, ok = QInputDialog.getText(self, str(msg("Custom character…")), str(msg("Custom character…")))
            if ok and text.strip():
                self._apply_list(lambda value: self._kept(value, kind="bullet", char=text.strip()[:2]))
        menu.addAction(msg("Custom character…")).triggered.connect(custom)
        self._list_look_actions(menu)
        menu.exec(self.property_bullets_more.mapToGlobal(self.property_bullets_more.rect().bottomLeft()))
        menu.deleteLater()

    def show_numbering_menu(self):
        from PySide6.QtWidgets import QInputDialog
        from app.lists import SCHEMES, SCHEME_SAMPLES
        menu = self._list_menu()
        state = self.slide_canvas.list_state()
        none = menu.addAction(msg("None"))
        none.triggered.connect(lambda: self._apply_list(lambda value: None))
        menu.addSeparator()
        for scheme in SCHEMES:
            action = menu.addAction(SCHEME_SAMPLES[scheme])
            action.setCheckable(True)
            action.setChecked(bool(state) and state["kind"] == "number" and state.get("scheme") == scheme)
            action.triggered.connect(lambda _=False, s=scheme: self._apply_list(
                lambda value: self._kept(value, kind="number", scheme=s,
                                         **({"start": value["start"]} if value and value.get("start") else {}))))

        def start_at():
            first = state.get("start", 1) if state and state["kind"] == "number" else 1
            number, ok = QInputDialog.getInt(self, str(msg("Start at")), str(msg("Start at")), first, 1, 9999)
            if ok:
                self._apply_list(lambda value: self._kept(
                    value, kind="number", scheme=(value or {}).get("scheme", "arabicPeriod"), start=number))
        menu.addAction(msg("Start at")).triggered.connect(start_at)
        self._list_look_actions(menu)
        menu.exec(self.property_numbering_more.mapToGlobal(self.property_numbering_more.rect().bottomLeft()))
        menu.deleteLater()

    def _list_look_actions(self, menu):
        """Colour and size of the marks, shared by both menus."""
        menu.addSeparator()

        def recolour():
            state = self.slide_canvas.list_state() or {}
            color = get_color(QColor(state.get("color") or "#000000"), self, str(msg("Color")))
            if color.isValid():
                self._apply_list(lambda value: {**value, "color": color.name()} if value else value)
        menu.addAction(msg("Color")).triggered.connect(recolour)
        from app.widgets.slide_menu import add_submenu
        sizes = add_submenu(menu, self, None, msg("Size"))
        for percent in (50, 75, 100, 125, 150, 200):
            sizes.addAction(f"{percent}%").triggered.connect(
                lambda _=False, p=percent: self._apply_list(lambda value: {**value, "size": p} if value else value))

    def make_alignment_icon(self, alignment_name):
        pixmap = QPixmap(30, 30)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#44494d" if getattr(self,"_theme_is_light",False) else "#e2e8f0"), 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        for row_index, length in enumerate([19, 13, 17]):
            if alignment_name == "justify":
                x1, length = 5, 20
            elif alignment_name == "left":
                x1 = 5
            elif alignment_name == "center":
                x1 = (30 - length) / 2
            else:
                x1 = 25 - length

            y = 7 + row_index * 8
            painter.drawLine(
                int(x1), y, int(x1 + length), y
            )

        painter.end()
        return QIcon(pixmap)

    def cycle_text_alignment(self):
        index = self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items):
            return

        order = ("left", "center", "right", "justify")
        current = resolved_text_alignment(self.slide_canvas.items[index])
        if current not in order:
            current = "left"

        next_index = (order.index(current) + 1) % len(order)
        self.property_alignment = order[next_index]

        self.property_alignment_button.setIcon(
            self.make_alignment_icon(self.property_alignment)
        )
        set_caption(self.property_alignment_button, 'setToolTip', 
            msg("{0}: {1}", msg("Alignment"), msg(self.property_alignment.title()))
        )
        self.apply_text_properties()

    def apply_type_preset(self,size,bold,italic):
        for widget,setter,value in ((self.property_size,"setValue",size),(self.property_bold,"setChecked",bold),
                                    (self.property_italic,"setChecked",italic)):
            before = widget.blockSignals(True)
            getattr(widget,setter)(value)
            widget.blockSignals(before)
        self.apply_text_properties()

    def apply_text_properties(self, font_family=None):
        index = self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items):
            return

        item = self.slide_canvas.items[index]
        canvas = self.slide_canvas
        canvas.push_history()

        old_width_signature = (
            item.get("font_family", "Segoe UI"),
            item.get("font", 64),
            item.get("font_weight",400),
            item.get("bold", False),
            item.get("italic", False),
            item.get("underline", False),
            item.get("strikeout", False),
            float(item.get("letter_spacing", 0.0))
        )

        old_height_signature = (
            old_width_signature,
            float(item.get("line_spacing", 0.0))
        )

        old_required_width = canvas.unbroken_width(item)
        old_required_height = canvas.required_text_height(dict(item))

        item["font_family"] = font_family or item.get("font_family", "Segoe UI")
        item["font"] = self.property_size.value()
        item["font_weight"] = self.weight_slider.value()*100
        item["outline_width"] = self.outline_width.value()/2
        self.refresh_glyph_controls(item)
        # With letters marked, these buttons tell how those look; the box keeps its own.
        chosen = {key: bool(item.get(key, False)) if canvas.words_marked() else getattr(self, "property_" + key).isChecked()
                  for key in ("bold", "italic", "underline", "strikeout")}
        for key, value in (("bold", chosen["bold"]), ("italic", chosen["italic"])):
            if bool(item.get(key, False)) != value and item.get("runs"):
                # Turning the whole box bold (or not) overrides bold words inside it.
                item["runs"] = strip_run_key(item["runs"], key)
            item[key] = value
        for key, value in (("underline", chosen["underline"]), ("strikeout", chosen["strikeout"])):
            if bool(item.get(key, False)) != value and item.get("runs"):
                item["runs"] = strip_run_key(item["runs"], key)
            item[key] = value
        item["opacity"] = self.property_opacity.value()
        item["letter_spacing"] = (
            self.property_letter_spacing.value() / 10.0
        )
        item["line_spacing"] = (
            self.property_line_spacing.value() / 10.0
        )
        if self.sender() is self.property_alignment_button or item.get("alignment") != "auto":
            item["alignment"] = self.property_alignment

        new_width_signature = (
            item["font_family"],
            item["font"],
            item["font_weight"],
            item["bold"],
            item["italic"],
            item["underline"],
            item["strikeout"],
            item["letter_spacing"]
        )

        new_height_signature = (
            new_width_signature,
            item["line_spacing"]
        )

        if item.get("countdown"):
            from app.countdown import fit_box
            fit_box(canvas, item)      # its box follows the digits, about its centre
        elif new_width_signature != old_width_signature:
            item.setdefault("_auto_base_w", item["w"])
            item.setdefault("_auto_base_x", item["x"])

            base_width = item["_auto_base_w"]
            base_center = item["_auto_base_x"] + base_width / 2

            new_required_width = canvas.unbroken_width(item)
            room = max(base_width, canvas.slide_w - 40)
            if old_required_width <= item["w"] and new_required_width <= room:
                # Lines that stood unbroken stay so. Words that are wrapped keep the width they were given.
                new_width = max(base_width, new_required_width)
                left = base_center - new_width / 2
                if 0 <= item["x"] and item["x"] + item["w"] <= canvas.slide_w:
                    left = max(0, min(left, canvas.slide_w - new_width))
                item["w"] = new_width
                if not item.get("locked"):
                    item["x"] = left

        if new_height_signature != old_height_signature and not item.get("countdown"):
            new_required_height = canvas.required_text_height(item)
            item["h"] = max(
                50,
                item["h"] + new_required_height - old_required_height
            )

        canvas.position_inline_editor()
        canvas.update()

    def refresh_glyph_controls(self,item):
        self.weight_value.setText(str(item.get("font_weight",400)))
        self.outline_value.setText(f"{item.get('outline_width',0):g} px")
        color = QColor(item.get("outline_color","#2a2d31"))
        swatch = QPixmap(16,16)
        swatch.fill(color)
        self.outline_button.setIcon(QIcon(swatch))
        set_caption(self.outline_button,"setToolTip",msg("{0}: {1}",msg("Outline color"),color.name()))

    def choose_outline_color(self):
        canvas = self.slide_canvas
        if not 0<=canvas.selected<len(canvas.items):
            return
        item = canvas.items[canvas.selected]
        color = get_color(QColor(item.get("outline_color","#2a2d31")),self,msg("Outline color"))
        if color.isValid():
            canvas.push_history()
            item["outline_color"] = color.name()
            if not item.get("outline_width"):
                item["outline_width"] = 1
            self.refresh_text_properties(canvas.selected)
            canvas.position_inline_editor()
            canvas.update()

    def update_text_color_swatch(self,color):
        swatch = QPixmap(14,14)
        swatch.fill(color)
        self.property_color_button.setIcon(QIcon(swatch))
        set_caption(self.property_color_button,"setToolTip",msg("{0}: {1}",msg("Text color"),color.name().upper()))

    def choose_text_color(self):
        index = self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items):
            return

        current_color = self.slide_canvas.items[index].get(
            "color", QColor("#FFFFFF")
        )

        canvas, item = self.slide_canvas, self.slide_canvas.items[index]
        marked = None
        if canvas.words_marked() and item.get("type", "text") == "text":
            cursor = canvas.inline_editor.textCursor()
            marked = cursor.selectionStart(), cursor.selectionEnd()
            current_color = QColor(canvas.marked_look().get("color", current_color))

        color = get_color(
            current_color, self, msg('Text color')
        )

        if marked:
            if canvas.inline_editor is None and any(one is item for one in canvas.items):    # the window with the colours ended the writing
                canvas.start_inline_edit(item, QPoint())
            if canvas.inline_editor is not None:
                cursor = canvas.inline_editor.textCursor()
                cursor.setPosition(marked[0])
                cursor.setPosition(marked[1], QTextCursor.MoveMode.KeepAnchor)
                canvas.inline_editor.setTextCursor(cursor)
                if color.isValid():
                    canvas.set_marked_look("color", color.name())
        elif color.isValid():
            self.slide_canvas.push_history()
            self.slide_canvas.items[index]["color"] = color
            if self.slide_canvas.items[index].get("runs"):
                # A new colour for the whole box replaces the colours of words inside it.
                self.slide_canvas.items[index]["runs"] = strip_run_key(self.slide_canvas.items[index]["runs"], "color")
            self.update_text_color_swatch(color)
            self.slide_canvas.position_inline_editor()
            self.slide_canvas.update()
