"""Tables in the editor: the Table button on the insert bar and the table's settings panel."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget, QWidgetAction)

from app.widgets.choice_box import NumberBox
from app.color_pick import get_color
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
        menu.addSeparator()
        from_file = menu.addAction(msg("From Excel…"))
        set_caption(from_file, "setText", msg("From Excel…"))
        from_file.triggered.connect(lambda _=False: self.choose_table_file())
        self.table_from_file = from_file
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

        merge_row = QHBoxLayout()
        merge_row.setSpacing(6)
        self.table_merge = self.make_button(msg("Merge cells"), "secondary", lambda: self.table_merge_cells(True))
        self.table_unmerge = self.make_button(msg("Unmerge"), "secondary", lambda: self.table_merge_cells(False))
        for button in (self.table_merge, self.table_unmerge):
            button.setObjectName("inspectorAction")
            button.setFixedHeight(30)
            merge_row.addWidget(button)
        column.addLayout(merge_row)
        for control in (self.table_merge, self.table_size_label):
            set_caption(control, "setToolTip", msg("Shift+click another cell to choose several. Drag a line between cells to change its size."))

        sides = QHBoxLayout()
        sides.setSpacing(6)
        sides.addWidget(localized_widget(QLabel, msg("Alignment")), 1)
        self.table_sides = {}
        for side in ("left", "center", "right"):
            button = QPushButton()
            button.setObjectName("tableStep")
            button.setCheckable(True)
            button.setFixedSize(QSize(34, 28))
            button.setIconSize(QSize(18, 18))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_caption(button, "setToolTip", msg(side.title()))
            button.clicked.connect(lambda _=False, name=side: self.table_align(name))
            sides.addWidget(button)
            self.table_sides[side] = button
        column.addLayout(sides)

        lists = QHBoxLayout()
        lists.setSpacing(6)
        lists.addWidget(localized_widget(QLabel, msg("List")), 1)
        self.table_lists = {}
        for kind, name in (("b", "Bullets"), ("n", "Numbering")):
            button = QPushButton()
            button.setObjectName("tableStep")
            button.setCheckable(True)
            button.setFixedSize(QSize(34, 28))
            button.setIconSize(QSize(18, 18))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_caption(button, "setToolTip", msg(name))
            button.clicked.connect(lambda _=False, one=kind: self.table_list(one))
            lists.addWidget(button)
            self.table_lists[kind] = button
        column.addLayout(lists)

        self.table_header = QCheckBox(msg("Header row"))
        set_caption(self.table_header, "setText", msg("Header row"))
        self.table_header.toggled.connect(lambda on: self.table_set(header=bool(on)))
        column.addWidget(self.table_header)

        size_row = QHBoxLayout()
        size_row.addWidget(localized_widget(QLabel, msg("Text size")))
        self.table_font = NumberBox()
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
            button.setFixedHeight(40)
            column.addWidget(button)
            self.table_color_buttons[key] = button
        self.table_follow = QCheckBox(msg("Follow the Excel file"))
        set_caption(self.table_follow, "setText", msg("Follow the Excel file"))
        set_caption(self.table_follow, "setToolTip", msg("When the file is saved in Excel, its new numbers come here by themselves"))
        self.table_follow.clicked.connect(self.follow_table_file)
        column.addWidget(self.table_follow)
        self.table_renew = self.make_button(msg("Update from Excel"), "secondary", self.renew_table)
        self.table_renew.setObjectName("inspectorAction")
        self.table_renew.setFixedHeight(32)
        column.addWidget(self.table_renew)
        return panel

    def follow_table_file(self, on):
        index = self.selected_table_index()
        if index < 0:
            return
        source = self.slide_canvas.items[index].get("source") or {}
        if on and not Path(source.get("path") or "").is_file():
            self.renew_table()                  # asks where the file is now
            source = self.slide_canvas.items[index].get("source") or {}
        if on and Path(source.get("path") or "").is_file():
            self.know_table_file(source["path"])
        cells = source.get("cells") or [list(row) for row in self.slide_canvas.items[index]["cells"]]
        self.slide_canvas.change_table(index, lambda table: table.update(source={**source, "auto": bool(on), "cells": cells}))
        self.refresh_table_panel()

    def table_align(self, side):
        """The chosen cells' words to one side; every cell's when none is chosen."""
        index = self.selected_table_index()
        if index < 0:
            return
        from app.table_items import visible_cells
        canvas = self.slide_canvas
        cells = canvas.chosen_table_cells(index) or list(visible_cells(canvas.items[index]))

        def put(table):
            for r, c in cells:
                if side == "left":
                    table["cell_aligns"].pop(f"{r},{c}", None)
                else:
                    table["cell_aligns"][f"{r},{c}"] = side
        canvas.change_table(index, put)
        self.refresh_table_panel()

    def table_list(self, kind):
        """Bullets or numbers for the chosen cells, or only for the lines that were marked while typing; again: none."""
        index = self.selected_table_index()
        if index < 0:
            return
        from app.table_items import cell_list, fit_rows, set_cell_list, visible_cells
        canvas = self.slide_canvas
        item = canvas.items[index]
        cells = canvas.chosen_table_cells(index) or list(visible_cells(item))
        lines = getattr(canvas, "table_lines", None)
        lines = lines[2:] if lines and cells == [tuple(lines[:2])] else None

        def places(r, c):
            count = item["cells"][r][c].count("\n") + 1
            return range(count) if lines is None else range(lines[0], min(count, lines[1] + 1))
        now = {(r, c): cell_list(item, r, c) or "-" * (item["cells"][r][c].count("\n") + 1) for r, c in cells}
        off = all(now[spot][n] == kind for spot in cells for n in places(*spot))

        def put(table):
            for spot in cells:
                kinds = list(now[spot])
                for n in places(*spot):
                    kinds[n] = "-" if off else kind
                set_cell_list(table, *spot, "".join(kinds))
            fit_rows(table)
        canvas.change_table(index, put)
        self.refresh_table_panel()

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
        chosen = canvas.chosen_table_range(index)
        if chosen and (chosen[0], chosen[1]) != (chosen[2], chosen[3]) and len(canvas.chosen_table_cells(index)) > 1:
            where = f"  ·  {msg('Cells')} {chosen[0] + 1},{chosen[1] + 1} – {chosen[2] + 1},{chosen[3] + 1}"
        elif cell:
            where = f"  ·  {msg('Cell')} {cell[0] + 1}, {cell[1] + 1}"
        else:
            where = f"  ·  {msg('Whole table')}"
        from app.table_items import merge_of
        self.table_merge.setEnabled(not locked and bool(chosen) and len(canvas.chosen_table_cells(index)) > 1)
        self.table_unmerge.setEnabled(not locked and bool(cell) and merge_of(item, *cell) is not None)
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
                  "header_fill": QColor(item.get("header_fill", "#2a2d31")),
                  "border": QColor(item.get("border", "#9a9ea6")),
                  "text": text_color(item, *(cell or (1 if item["rows"] > 1 else 0, 0)))}
        for key, button in self.table_color_buttons.items():
            button.setIcon(swatch_icon(colors[key]))
            button.setIconSize(QSize(16, 16))
            button.setEnabled(not locked)
        from app.table_items import cell_align, visible_cells
        found = {cell_align(item, *spot) for spot in canvas.chosen_table_cells(index) or visible_cells(item)}
        for side, button in self.table_sides.items():
            button.setIcon(self.make_alignment_icon(side))
            button.setChecked(found == {side})
            button.setEnabled(not locked)
        from app.table_items import cell_list
        kinds = {cell_list(item, *spot) for spot in canvas.chosen_table_cells(index) or visible_cells(item)}
        for kind, button in self.table_lists.items():
            button.setIcon(self.make_list_icon({"b": "bullets", "n": "numbering"}[kind]))
            button.setChecked(bool(kinds) and all(set(one) == {kind} for one in kinds))
            button.setEnabled(not locked)
        self.table_renew.setVisible(bool(item.get("source")))
        self.table_renew.setEnabled(not locked)
        self.table_follow.setVisible(bool(item.get("source")))
        self.table_follow.setChecked(self.table_follows(item))
        if item.get("source"):
            self.table_renew.setToolTip(str(item["source"].get("path", "")))
        self.table_color_buttons["header_fill"].setVisible(bool(item.get("header")))
        self.table_whole.setVisible(cell is not None)
        for key in ("cell", "text"):
            set_caption(self.table_color_buttons[key], "setToolTip",
                        msg("Colours the chosen cell; with no cell chosen, every cell"))

    def choose_whole_table(self):
        canvas = self.slide_canvas
        canvas.table_cell = None
        canvas.table_cell_end = None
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
                 "header_fill": QColor(item.get("header_fill", "#2a2d31")),
                 "border": QColor(item.get("border", "#9a9ea6")),
                 "text": text_color(item, *(cell or (min(1, item["rows"] - 1), 0)))}[name]
        color = get_color(start, self, str(msg("Color")))
        if not color.isValid():
            return

        cells = canvas.chosen_table_cells(index)

        def paint(table):
            if name == "cell":
                if cells:
                    for r, c in cells:
                        table.setdefault("cell_fills", {})[f"{r},{c}"] = color.name()
                else:
                    table["fill"] = color.name()
                    table["cell_fills"] = {}
            elif name == "text":
                if cells:
                    for r, c in cells:
                        table.setdefault("cell_texts", {})[f"{r},{c}"] = color.name()
                else:
                    # The whole table, header row included.
                    table["color"] = QColor(color)
                    table["text_chosen"] = True
                    table["cell_texts"] = {}
            else:
                table[name] = color.name()
        canvas.change_table(index, paint)

    def table_merge_cells(self, merge):
        from app.table_items import merge_cells, unmerge
        index = self.selected_table_index()
        if index < 0:
            return
        canvas = self.slide_canvas
        if merge:
            chosen = canvas.chosen_table_range(index)
            if chosen and canvas.change_table(index, lambda t: merge_cells(t, *chosen)):
                canvas.table_cell = (canvas.items[index], chosen[0], chosen[1])
                canvas.table_cell_end = None
        else:
            cell = canvas.chosen_table_cell(index)
            if cell:
                canvas.change_table(index, lambda t: unmerge(t, *cell))
        self.refresh_table_panel()
