"""Tables from Excel in the editor: copied cells, a file dropped on the slide, a file chosen in the Table menu."""
from pathlib import Path

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QSize, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QAbstractItemView, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QCheckBox, QMessageBox, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableWidget, QTableWidgetItem

from app.widgets.choice_box import ChoiceBox
from app.core import localized_widget, msg, set_caption
from app.table_data import (OLD_SUFFIXES, SUFFIXES, NotATable, fill_table, has_header, read_file, renew_table, source_cells, source_part,
                            to_table, with_names)
from app.table_items import MAX_COLS, MAX_ROWS, fit_rows

SHOWN = 500                     # rows laid out in the choosing window
ON_ONE = 14                     # rows on each slide when a long list is shared out, its names aside


def column_name(number):
    name = ""
    number += 1
    while number:
        number, rest = divmod(number - 1, 26)
        name = chr(65 + rest) + name
    return name


class ChosenCells(QStyledItemDelegate):
    """Cells keep the colours they have in Excel; the chosen ones lie under a clear orange tint."""
    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        option.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_MouseOver)
        fill, ink = index.data(Qt.ItemDataRole.BackgroundRole), index.data(Qt.ItemDataRole.ForegroundRole)
        if fill is not None:
            painter.fillRect(option.rect, fill)
        if chosen:
            painter.fillRect(option.rect, QColor(234, 61, 20, 74))
        painter.save()
        painter.setPen(ink.color() if ink is not None else option.palette.color(QPalette.ColorRole.Text))
        painter.setFont(option.font)
        words = option.fontMetrics.elidedText(str(index.data() or ""), Qt.TextElideMode.ElideRight, option.rect.width() - 10)
        painter.drawText(option.rect.adjusted(5, 0, -5, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, words)
        painter.restore()


class EditorTableImportMixin:
    def choose_table_file(self):
        from PySide6.QtCore import QStandardPaths
        start = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or str(Path.home())
        kinds = " ".join("*" + ending for ending in sorted(SUFFIXES))
        name, _ = QFileDialog.getOpenFileName(self, str(msg("Table from Excel")), start, f"Excel, CSV ({kinds});;{msg('All files')} (*)")
        if name:
            self.import_table_file(name)

    def import_table_file(self, path, place=None):
        """One small table goes straight onto the slide; otherwise the person picks the sheet and the cells."""
        sheets = self.read_table_file(path)
        return bool(sheets) and self.take_table(sheets, place, path)

    def read_table_file(self, path):
        """The sheets of a file, or None after saying why there are none."""
        name = Path(path).name
        if Path(path).suffix.lower() in OLD_SUFFIXES:
            QMessageBox.information(self, str(msg("Table from Excel")), str(msg("Open “{0}” in Excel and save it as .xlsx first.", name)))
            return None
        try:
            sheets = read_file(path)
        except NotATable as problem:
            words = ("“{0}” has a password. Remove it in Excel first." if str(problem) == "locked" else
                     "Open “{0}” in Excel and save it as .xlsx first." if str(problem) == "old" else "“{0}” could not be read.")
            QMessageBox.information(self, str(msg("Table from Excel")), str(msg(words, name)))
            return None
        if not sheets:
            QMessageBox.information(self, str(msg("Table from Excel")), str(msg("“{0}” is empty.", name)))
            return None
        return sheets

    def take_table(self, sheets, place=None, path=None):
        sheet, area = sheets[0], None
        if len(sheets) > 1 or sheet.rows > MAX_ROWS or sheet.cols > MAX_COLS:
            picked = self.choose_cells(sheets)
            if not picked:
                return False
            whole, area, split = picked
            sheet = whole.part(*area)
            if split:
                return self.place_on_slides(sheet, {"path": str(path), "sheet": sheet.name, "area": list(area)} if path else None,
                                            area[2] == whole.rows - 1)
            if area == (0, 0, whole.rows - 1, whole.cols - 1):
                area = None
        source = {"path": str(path), "sheet": sheet.name, "area": list(area) if area else None, "cells": source_cells(sheet)} if path else None
        if path:
            self.know_table_file(path)
        return self.place_table(sheet, place, source)

    def renew_table(self):
        """The chosen table again from the file it came from, with today's numbers."""
        canvas, index = self.slide_canvas, self.selected_table_index()
        source = canvas.items[index].get("source") if index >= 0 else None
        if not source:
            return False
        path = source.get("path") or ""
        if not Path(path).is_file():
            kinds = " ".join("*" + ending for ending in sorted(SUFFIXES))
            path, _ = QFileDialog.getOpenFileName(self, str(msg("Where is “{0}”?", Path(path).name)), str(Path.home()),
                                                  f"Excel, CSV ({kinds})")
            if not path:
                return False
        sheets = self.read_table_file(path)
        if not sheets:
            return False
        sheet = source_part(sheets, source)
        if sheet is None:
            QMessageBox.information(self, str(msg("Table from Excel")), str(msg("The table is no longer in “{0}”.", Path(path).name)))
            return False

        def renew(item):
            renew_table(item, sheet, canvas.slide_h)
            item["source"] = {**item["source"], "path": str(path)}
        self.know_table_file(path)
        canvas.change_table(index, renew)
        self.queue_thumbnail()
        self.refresh_table_panel()
        return True

    def place_on_slides(self, sheet, source=None, to_the_end=False):
        """A long list over several slides, its first row again on each when that names the columns."""
        from app.limits import room_for_slides
        names = 1 if has_header(sheet) else 0
        starts = list(range(names, sheet.rows, ON_ONE))
        if not room_for_slides(self, len(self.design_pages), len(starts)):
            return False
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        self.capture_design_page()
        tables = []
        for start in starts:
            piece = sheet.part(start, 0, min(start + ON_ONE, sheet.rows) - 1, sheet.cols - 1)
            if names:
                with_names(sheet.part(0, 0, 0, sheet.cols - 1), piece)
            tables.append(to_table(piece, self.chart_theme(), canvas.slide_w, canvas.slide_h))
            if source:
                top, left, _bottom, right = source["area"]
                last = min(start + ON_ONE, sheet.rows) - 1
                tables[-1]["source"] = {**source, "area": [top + start, left, top + last, right], "cells": source_cells(piece),
                                        **({"names": top} if names else {}), **({"open": True} if to_the_end and start == starts[-1] else {})}
        if source:
            self.know_table_file(source["path"])
        # The same letters, widths and place on every slide, so the list seems to run on.
        size, wide = min(t["font"] for t in tables), max(t["w"] for t in tables)
        shares = [max(t["col_widths"][c] * t["w"] for t in tables) for c in range(sheet.cols)]
        for item in tables:
            rows = item["rows"]
            item.update(font=size, w=wide, x=round((canvas.slide_w - wide) / 2), header=bool(names), h=round(rows * size * 1.85),
                        col_widths=[share / sum(shares) for share in shares], row_heights=[1 / rows] * rows)
            fit_rows(item)
        top = round(max(8, (canvas.slide_h - max(t["h"] for t in tables)) / 2))
        first = self.design_index + (1 if self.design_pages[self.design_index]["items"] else 0)
        for n, item in enumerate(tables):
            item["y"] = top
            if n == 0 and first == self.design_index:
                canvas.push_history()
                canvas.items.append(item)
                self.capture_design_page()
                continue
            page = self.blank_design_page()
            page["items"].append(item)
            self.design_pages.insert(first + n, page)
        self.show_design_page(first)
        self.rebuild_slide_strip()
        self.show_new_slide()
        return True

    def place_table(self, sheet, place=None, source=None):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        item = to_table(sheet, self.chart_theme(), canvas.slide_w, canvas.slide_h)
        if source:
            item["source"] = source
        if place:
            for side, size, at, whole in (("x", "w", place[0], canvas.slide_w), ("y", "h", place[1], canvas.slide_h)):
                item[side] = round(max(0, min(whole - item[size], at - item[size] / 2)))
        canvas.push_history()
        canvas.items.append(item)
        canvas.draw_tool = None
        canvas.set_selection([len(canvas.items) - 1])
        canvas.previewChanged.emit()
        canvas.setFocus()
        self.refresh_layer_list()
        self.show_inspector_page(0)
        self.queue_thumbnail()
        return True

    def paste_table(self, sheet):
        """Copied cells: into the chosen cell of a table, or as a new table on the slide."""
        canvas = self.slide_canvas
        cell = canvas.chosen_table_cell()
        if cell is not None and not canvas.items[canvas.selected].get("locked"):
            if cell[0] + sheet.rows <= MAX_ROWS and cell[1] + sheet.cols <= MAX_COLS:
                canvas.change_table(canvas.selected, lambda item: fill_table(item, sheet, *cell))
                return
        if sheet.rows * sheet.cols == 1:
            canvas.add_text(sheet.cells[0][0], canvas.slide_w / 2 - 160, canvas.slide_h / 2 - 30, 320, 60, 28)
            return
        self.take_table([sheet])

    def choose_cells(self, sheets):
        """The window that shows a file's sheets; returns (sheet, chosen area, over several slides), or None."""
        dialog, layout = self.tool_dialog("Table from Excel")
        dialog.setObjectName("tableImportDialog")
        dialog.setMinimumWidth(780)
        light = self._theme_is_light
        card, ink, edge, head = (("#ffffff", "#2b3036", "#e1e3e6", "#f1f2f4") if light else ("#202226", "#e2e8f0", "#33363b", "#2a2c31"))
        names = ChoiceBox()
        names.setObjectName("tableSheets")
        for sheet in sheets:
            names.addItem(sheet.name)
        if len(sheets) > 1:
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(localized_widget(QLabel, msg("Sheet")))
            row.addWidget(names, 1)
            layout.addLayout(row)
        else:
            names.setParent(dialog)
            names.hide()
        table = QTableWidget()
        table.setObjectName("tableCells")
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        table.setItemDelegate(ChosenCells(table))
        table.setMinimumSize(QSize(740, 340))
        table.horizontalHeader().setDefaultSectionSize(96)
        table.verticalHeader().setDefaultSectionSize(26)
        table.setStyleSheet(f"""
            QTableWidget {{background:{card};color:{ink};border:1px solid {edge};border-radius:3px;gridline-color:{edge};
                }}
            QHeaderView {{background:{card};border:0;}}
            QHeaderView::section, QTableCornerButton::section {{background:{head};color:{ink};border:0;border-right:1px solid {edge};
                border-bottom:1px solid {edge};padding:2px 6px;}}
        """)
        layout.addWidget(table)
        split = QCheckBox(msg("Share out over several slides"))
        set_caption(split, "setText", msg("Share out over several slides"))
        split.setObjectName("tableSplit")
        layout.addWidget(split)
        chosen = QLabel()
        chosen.setObjectName("tableChosen")
        layout.addWidget(chosen)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        add = buttons.button(QDialogButtonBox.StandardButton.Ok)
        add.setObjectName("primary")
        set_caption(add, "setText", msg("Add"))
        set_caption(buttons.button(QDialogButtonBox.StandardButton.Cancel), "setText", msg("Cancel"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        def area():
            found = table.selectionModel().selection()
            if found.isEmpty():
                return None
            return (min(f.top() for f in found), min(f.left() for f in found), max(f.bottom() for f in found), max(f.right() for f in found))

        def tell():
            now = area()
            rows = now[2] - now[0] + 1 if now else 0
            fits = bool(now) and (rows <= MAX_ROWS or split.isChecked()) and now[3] - now[1] < MAX_COLS
            split.setEnabled(rows > ON_ONE + 1)
            add.setEnabled(fits)
            if now is None:
                words = msg("Drag over the cells you want.")
            else:
                words = msg("{0} rows, {1} columns", now[2] - now[0] + 1, now[3] - now[1] + 1)
                if fits and split.isChecked() and split.isEnabled():
                    top = 1 if has_header(sheets[names.currentIndex()].part(*now)) else 0
                    words = f"{words}, {msg('{0} slides', -(-(rows - top) // ON_ONE))}"
                if not fits:
                    words = f"{words}. {msg('A slide takes {0} rows and {1} columns at most.', MAX_ROWS, MAX_COLS)}"
            chosen.setText(str(words))

        def show(number):
            sheet = sheets[number]
            rows, cols = min(SHOWN, sheet.rows), sheet.cols
            table.clear()
            table.clearSpans()
            table.setRowCount(rows)
            table.setColumnCount(cols)
            table.setHorizontalHeaderLabels([column_name(c) for c in range(cols)])
            for r in range(rows):
                for c, word in enumerate(sheet.cells[r]):
                    cell = QTableWidgetItem(word.replace("\n", " "))
                    if (r, c) in sheet.fills:
                        cell.setBackground(QColor(sheet.fills[r, c]))
                        cell.setForeground(QColor(sheet.inks.get((r, c)) or ("#000000" if QColor(sheet.fills[r, c]).lightness() > 128 else "#ffffff")))
                    table.setItem(r, c, cell)
            for r, c, high, wide in sheet.merges:
                if r < rows:
                    table.setSpan(r, c, min(high, rows - r), wide)
            table.resizeColumnsToContents()
            for c in range(cols):
                table.setColumnWidth(c, max(64, min(220, table.columnWidth(c) + 12)))
            model = table.model()
            first = QItemSelection(model.index(0, 0), model.index(min(rows, MAX_ROWS) - 1, min(cols, MAX_COLS) - 1))
            table.setCurrentCell(0, 0)
            table.selectionModel().select(first, QItemSelectionModel.SelectionFlag.ClearAndSelect)
            tell()

        table.itemSelectionChanged.connect(tell)
        split.toggled.connect(tell)
        names.currentIndexChanged.connect(show)
        show(0)
        table.setFocus()
        self._table_dialog = dialog
        accepted = dialog.exec()
        self._table_dialog = None
        now = area() if accepted else None
        return (sheets[names.currentIndex()], now, split.isChecked() and split.isEnabled()) if now else None
