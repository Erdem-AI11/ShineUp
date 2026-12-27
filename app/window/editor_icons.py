"""Icons in the editor: the library beside the slide, and a chosen icon's own settings."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from app import icon_library as library
from app.core import msg


class EditorIconsMixin:
    # ----- the library ---------------------------------------------------------------------------
    def build_icon_drawer(self):
        from app.widgets.icon_picker import IconPicker
        drawer, body = self._look_drawer("Icons", self.close_look_drawers)
        self.icon_drawer = drawer
        # The grid scrolls by itself: it takes the place of the drawer's own scroll area.
        outer = drawer.layout()
        scroll = outer.itemAt(outer.count() - 1).widget()
        outer.removeWidget(scroll)
        scroll.deleteLater()
        self.icon_picker = IconPicker(self.settings.get("recent_icons", ()), self.settings.get("icons_filled", False))
        self.icon_picker.picked.connect(self.use_icon)
        self.icon_picker.weightChanged.connect(self.set_icon_weight)
        self.icon_picker.colourWanted.connect(self.pick_tool_color)
        self.icon_picker.closeWanted.connect(self.close_look_drawers)
        self.icon_picker.grid.drag_colour = lambda: self.icon_colour().name()
        outer.addWidget(self.icon_picker, 1)
        self.icon_weight = 100
        self.icon_in_hand = None          # the icon another one is being chosen for

    def toggle_icon_drawer(self):
        if getattr(self, "icon_drawer", None) is not None and self.icon_drawer.isVisible():
            self.close_look_drawers()
        else:
            self.open_icon_drawer()

    def open_icon_drawer(self, instead_of=None):
        """The library beside the slide; `instead_of` an icon on the slide that is to become another one."""
        if getattr(self, "icon_drawer", None) is None:
            self.build_icon_drawer()
        self.slide_canvas.finish_inline_edit()
        self._open_look_drawer(self.icon_drawer)
        self.icon_in_hand = instead_of
        self.icon_picker.restyle()
        self.icon_picker.refresh()
        self.refresh_icon_panel(self.chosen_icon())
        self.insert_buttons["icon"].setChecked(True)
        self.icon_picker.field.setFocus(Qt.FocusReason.OtherFocusReason)
        self.icon_picker.field.selectAll()

    def icon_colour(self):
        """The accent of the slide's theme, so an icon belongs to the presentation at once."""
        from app.themes import derived_theme, theme
        page = self.design_pages[self.design_index] if 0 <= self.design_index < len(self.design_pages) else {}
        made = theme(page["theme"]) if page.get("theme") else derived_theme(self.slide_canvas.background)
        return QColor(made["accent"])

    def use_icon(self, name, filled, x=None, y=None):
        canvas = self.slide_canvas
        filled = bool(filled and library.has_filled(name))
        held = self.icon_in_hand
        if held is not None and x is None and any(item is held for item in canvas.items) and not held.get("locked"):
            canvas.push_history()
            wide, high = library.size_for(name, filled)
            before = library.size_for(held.get("icon", ""), held.get("icon_style") == "filled")
            grow = max(held["w"] / before[0], held["h"] / before[1])
            middle = held["x"] + held["w"] / 2, held["y"] + held["h"] / 2
            held.update(icon=name, icon_style="filled" if filled else "outline", w=wide * grow, h=high * grow)
            held.update(x=middle[0] - held["w"] / 2, y=middle[1] - held["h"] / 2)
            canvas.update()
            canvas.selectionChanged.emit(canvas.selected)
        else:
            self.icon_in_hand = None
            canvas.draw_tool = None
            canvas.add_icon(name, filled, self.icon_colour(), self.icon_weight, x, y)
        self.refresh_layer_list()
        self.icon_picker.remember(name)
        self.settings["recent_icons"] = list(self.icon_picker.recent)
        self.settings["icons_filled"] = self.icon_picker.filled
        self.save_settings()

    def drop_icon(self, name, position):
        """An icon let go over the slide."""
        if library.there(name):
            self.use_icon(name, self.icon_picker.filled, *self.slide_canvas.scene_position(position))

    # ----- a chosen icon -------------------------------------------------------------------------
    def build_icon_panel(self, make_row):
        from app.widgets.icon_picker import IconControls
        change = make_row(self.make_button(msg("Change icon"), "secondary", self.change_icon), "icon")
        self.icon_panel = IconControls(change)
        self.icon_panel.weightChanged.connect(self.set_icon_weight)
        self.icon_panel.hide()
        return self.icon_panel

    def chosen_icon(self):
        item = self.tool_target() if not self.slide_canvas.draw_tool else None
        return item if item is not None and item.get("shape") == "icon" else None

    def change_icon(self):
        item = self.chosen_icon()
        if item is not None and not item.get("locked"):
            self.open_icon_drawer(item)

    def refresh_icon_panel(self, item):
        shown = item is not None and item.get("shape") == "icon" and not self.slide_canvas.draw_tool
        self.icon_panel.setVisible(shown)
        if shown:
            self.icon_panel.show_item(item)
        if getattr(self, "icon_drawer", None) is not None:
            self.icon_picker.show_item(item if shown else None)
            if item is not self.icon_in_hand:
                self.icon_in_hand = None          # something else was chosen: the next icon is a new one

    def set_icon_weight(self, value):
        item = self.chosen_icon()
        if item is None or item.get("locked") or item.get("icon_weight", 100) == value:
            return
        self.remember_effect_change(item, "icon_weight")
        item["icon_weight"] = self.icon_weight = int(value)
        self.refresh_icon_panel(item)
        self._effect_changed()
