"""Tables in the editor: the Table button on the insert bar and the table's settings panel."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget, QWidgetAction)

from app.core import localized_widget, msg, presentation_menu, set_caption
from app.table_items import add_col, add_row, label, remove_col, remove_row


class EditorTableMixin:
    # ----- inserting ------------------------------------------------------------------------------
    def table_menu(self, button):
        """The Table button's menu: a grid to pick rows and columns, as in other editors."""
        from app.import_dialogs import colors_for
        from app.widgets.table_editor import TablePicker
        menu = presentation_menu(button)
        picker = TablePicker(colors_for(self))
        picker.chosen.connect(lambda rows, cols: (menu.close(), self.add_canvas_table(rows, cols)))
        holder = QWidgetAction(menu)
        holder.setDefaultWidget(picker)
        menu.addAction(holder)
        menu.aboutToShow.connect(lambda: setattr(picker, "colors", colors_for(self)))
        self.table_picker = picker
        return menu

    def add_canvas_table(self, rows, cols):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        canvas.add_table(rows, cols)
        self.refresh_layer_list()

    # ----- the settings panel ----------------------------------------------------------------------
    def build_table_panel(self):
        panel = QWidget()
        panel.setObjectName("tablePanel")
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 4, 0, 4)
        column.setSpacing(8)
        self.table_size_label = QLabel("")
        self.table_size_label.setObjectName("inspectorHint")
        column.addWidget(self.table_size_label)
        self.table_whole = self.make_button(msg("Whole table"), "secondary", self.choose_whole_table)
        self.table_whole.setObjectName("inspectorAction")
        self.table_whole.setFixedHeight(28)
        set_caption(self.table_whole, "setToolTip", msg("Colours then apply to every cell"))
        column.addWidget(self.table_whole)

        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self.table_buttons = {}
        for row, (caption, add_key, remove_key) in enumerate((("Rows", "add_row", "remove_row"),
                                                             ("Columns", "add_col", "remove_col"))):
            grid.addWidget(localized_widget(QLabel, msg(caption)), row, 0)
            for column_number, (key, text) in enumerate(((remove_key, "−"), (add_key, "+"))):
                button = QPushButton(text)
                button.setObjectName("tableStep")
                button.setFixedSize(QSize(30, 26))
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                set_caption(button, "setToolTip", msg({"add_row": "Insert row below", "remove_row": "Delete row",
                                                       "add_col": "Insert column right", "remove_col": "Delete column"}[key]))
                button.clicked.connect(lambda _=False, name=key: self.table_step(name))
                grid.addWidget(button, row, column_number + 1)
                self.table_buttons[key] = button
        grid.setColumnStretch(0, 1)
        column.addLayout(grid)

        self.table_header = QCheckBox(msg("Header row"))
        set_caption(self.table_header, "setText", msg("Header row"))
        self.table_header.toggled.connect(lambda on: self.table_set(header=bool(on)))
        column.addWidget(self.table_header)

        size_row = QHBoxLayout()
        size_row.addWidget(localized_widget(QLabel, msg("Text size")))
        self.table_font = QSpinBox()
        self.table_font.setRange(6, 96)
        self.table_font.setKeyboardTracking(False)
        self.table_font.valueChanged.connect(lambda value: self.table_set(font=int(value)))
        size_row.addWidget(self.table_font)
        column.addLayout(size_row)

        self.table_color_buttons = {}
        for key, caption in (("cell", "Cell color"), ("header_fill", "Header color"),
                             ("border", "Border color"), ("text", "Text color")):
            button = self.make_button(msg(caption), "secondary", lambda _=False, name=key: self.table_pick_color(name))
            button.setObjectName("inspectorAction")
            button.setFixedHeight(32)
            column.addWidget(button)
            self.table_color_buttons[key] = button
        return panel

    def selected_table_index(self):
        canvas = self.slide_canvas
        if canvas.selection_group or not 0 <= canvas.selected < len(canvas.items):
            return -1
        return canvas.selected if canvas.items[canvas.selected].get("type") == "table" else -1

    def refresh_table_panel(self):
        panel = getattr(self, "table_panel", None)
        if panel is None:
            return
        index = self.selected_table_index()
        canvas = self.slide_canvas
        shown = index >= 0 and not canvas.draw_tool
        panel.setVisible(shown)
        if not shown:
            return
        from app.table_items import MAX_COLS, MAX_ROWS, cell_fill, normalize, text_color
        item = normalize(canvas.items[index])
        locked = bool(item.get("locked"))
        cell = canvas.chosen_table_cell(index)
        where = f"  ·  {msg('Cell')} {cell[0] + 1}, {cell[1] + 1}" if cell else f"  ·  {msg('Whole table')}"
        self.table_size_label.setText(f"{label(item)}{where}")
        self.table_buttons["add_row"].setEnabled(not locked and item["rows"] < MAX_ROWS)
        self.table_buttons["remove_row"].setEnabled(not locked and item["rows"] > 1)
        self.table_buttons["add_col"].setEnabled(not locked and item["cols"] < MAX_COLS)
        self.table_buttons["remove_col"].setEnabled(not locked and item["cols"] > 1)
        for control, value in ((self.table_header, bool(item.get("header"))), (self.table_font, int(item.get("font", 14)))):
            blocked = control.blockSignals(True)
            control.setChecked(value) if isinstance(control, QCheckBox) else control.setValue(value)
            control.blockSignals(blocked)
            control.setEnabled(not locked)
        from app.widgets.inspector_controls import swatch_icon
        colors = {"cell": cell_fill(item, *(cell or (1 if item["rows"] > 1 else 0, 0))),
                  "header_fill": QColor(item.get("header_fill", "#6f4f88")),
                  "border": QColor(item.get("border", "#9a9ea6")),
                  "text": text_color(item, *(cell or (1 if item["rows"] > 1 else 0, 0)))}
        for key, button in self.table_color_buttons.items():
            button.setIcon(swatch_icon(colors[key]))
            button.setIconSize(QSize(16, 16))
            button.setEnabled(not locked)
        self.table_color_buttons["header_fill"].setVisible(bool(item.get("header")))
        self.table_whole.setVisible(cell is not None)
        for key in ("cell", "text"):
            set_caption(self.table_color_buttons[key], "setToolTip",
                        msg("Colours the chosen cell; with no cell chosen, every cell"))

    def choose_whole_table(self):
        canvas = self.slide_canvas
        canvas.table_cell = None
        canvas.update()
        self.refresh_table_panel()

    def table_step(self, name):
        index = self.selected_table_index()
        if index < 0:
            return
        canvas = self.slide_canvas
        cell = canvas.chosen_table_cell(index)
        change = {"add_row": lambda t: add_row(t, cell[0] + 1 if cell else None),
                  "remove_row": lambda t: remove_row(t, cell[0] if cell else None),
                  "add_col": lambda t: add_col(t, cell[1] + 1 if cell else None),
                  "remove_col": lambda t: remove_col(t, cell[1] if cell else None)}[name]
        if canvas.change_table(index, change):
            self.refresh_layer_list()

    def table_set(self, **values):
        index = self.selected_table_index()
        if index < 0:
            return
        item = self.slide_canvas.items[index]
        if all(item.get(key) == value for key, value in values.items()):
            return
        self.slide_canvas.change_table(index, lambda t: t.update(values))

    def table_pick_color(self, name):
        index = self.selected_table_index()
        if index < 0:
            return
        from app.table_items import cell_fill, text_color
        canvas = self.slide_canvas
        item = canvas.items[index]
        cell = canvas.chosen_table_cell(index)
        start = {"cell": cell_fill(item, *(cell or (min(1, item["rows"] - 1), 0))),
                 "header_fill": QColor(item.get("header_fill", "#6f4f88")),
                 "border": QColor(item.get("border", "#9a9ea6")),
                 "text": text_color(item, *(cell or (min(1, item["rows"] - 1), 0)))}[name]
        color = QColorDialog.getColor(start, self, str(msg("Color")))
        if not color.isValid():
            return

        def paint(table):
            if name == "cell":
                if cell is not None:
                    table.setdefault("cell_fills", {})[f"{cell[0]},{cell[1]}"] = color.name()
                else:
                    table["fill"] = color.name()
                    table["cell_fills"] = {}
            elif name == "text":
                if cell is not None:
                    table.setdefault("cell_texts", {})[f"{cell[0]},{cell[1]}"] = color.name()
                else:
                    # The whole table, header row included.
                    table["color"] = QColor(color)
                    table["text_chosen"] = True
                    table["cell_texts"] = {}
            else:
                table[name] = color.name()
        canvas.change_table(index, paint)
