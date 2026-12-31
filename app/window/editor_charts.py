"""Charts in the editor: inserting one and editing its data table."""
import re

from PySide6.QtCore import QLocale, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from app.widgets.choice_box import ChoiceBox
from app.charts import CHART_KINDS, CHART_NAMES, FIRST_ONLY, NO_LEGEND, clean_values, draw_chart, number_text, sample_chart
from app.core import localized_widget, msg, presentation_menu, set_caption
from app.widgets.slide_menu import menu_colours
from app.widgets.chart_picker import PICTURE, add_chart_grid, chart_picture
from app.table_data import from_clipboard, has_header
from app.themes import THEMES, derived_theme


def parse_number(text):
    """'1 234,5', '1234.5' and '' (empty) as the editor accepts them."""
    text = str(text).strip().replace(" ", "").replace(" ", "")
    if not text:
        return None
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def parse_cell(text):
    """A copied cell's number without its currency, percent sign or thousands marks: '1.234,50 TL' -> 1234.5."""
    words = str(text).strip()
    minus = words.startswith("(") and words.endswith(")")
    words = re.sub(r"[^\d.,+-]", "", words)
    marks = [mark for mark in words if mark in ".,"]
    here = QLocale.system()
    if len(set(marks)) == 1 and (len(marks) > 1 or marks[0] == here.groupSeparator() and re.fullmatch(r"[+-]?\d{1,3}[.,]\d{3}", words)):
        words = words.replace(marks[0], "")
    value = parse_number(words)
    return -value if minus and value else value


class EditorChartsMixin:
    def chart_theme(self):
        page = self.design_pages[self.design_index] if getattr(self, "design_pages", None) else {}
        theme_id = page.get("theme")
        return THEMES.get(theme_id) or derived_theme(self.slide_canvas.background)

    def chart_menu(self, parent):
        menu = presentation_menu(parent)
        self.chart_grid = add_chart_grid(menu, self.add_canvas_chart)
        return menu

    def chart_kind_menu(self, parent):
        """The same pictures for the chosen chart, with its present type marked."""
        menu = presentation_menu(parent)
        add_chart_grid(menu, self.slide_canvas.change_chart_kind, self.slide_canvas.chart_kind)
        return menu

    def open_chart_kinds(self):
        button = self.chart_kind_button
        menu = self.chart_kind_menu(button)
        menu.aboutToHide.connect(menu.deleteLater)
        # The grid is wider than the panel: it opens to the left, over the slide.
        corner = button.mapToGlobal(button.rect().bottomRight())
        menu.popup(QPoint(corner.x() - menu.sizeHint().width(), corner.y() + 4))

    def add_canvas_chart(self, kind):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        canvas.draw_tool = None
        item = sample_chart(kind, self.chart_theme())
        item.update(w=440, h=252, x=(canvas.slide_w - 440) / 2, y=(canvas.slide_h - 252) / 2)
        canvas.push_history()
        canvas.items.append(item)
        canvas.selected = len(canvas.items) - 1
        canvas.update()
        canvas.selectionChanged.emit(canvas.selected)
        self.refresh_layer_list()
        canvas.setFocus()
        return item

    def edit_selected_chart(self):
        index = self.slide_canvas.selected
        if 0 <= index < len(self.slide_canvas.items) and self.slide_canvas.items[index].get("type") == "chart":
            self.edit_chart(index)

    def chart_preview(self, item, width=440, height=248):
        canvas = self.slide_canvas
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor(canvas.background))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        # Draw at the chart's own size on the slide so text keeps its proportions.
        scale = min((width - 24) / max(1.0, item["w"]), (height - 24) / max(1.0, item["h"]))
        painter.translate((width - item["w"] * scale) / 2, (height - item["h"] * scale) / 2)
        painter.scale(scale, scale)
        draw_chart(painter, item, QRectF(0, 0, item["w"], item["h"]))
        painter.end()
        return QPixmap.fromImage(image)

    def edit_chart(self, index):
        """The data table behind a chart: categories down, series across."""
        canvas = self.slide_canvas
        if not 0 <= index < len(canvas.items) or canvas.items[index].get("type") != "chart":
            return False
        item = canvas.items[index]
        labels, series = clean_values(item)
        dialog, layout = self.tool_dialog("Chart data")
        dialog.setMinimumWidth(880)
        dialog.setObjectName("chartDataDialog")
        light = self._theme_is_light
        card, ink, edge, head = (("#ffffff", "#2b3036", "#e1e3e6", "#f1f2f4") if light else
                                 ("#202226", "#e2e8f0", "#33363b", "#2a2c31"))

        options = QHBoxLayout()
        options.setSpacing(12)
        kind_box = ChoiceBox()
        kind_box.setObjectName("chartKind")
        kind_box.setIconSize(PICTURE * .6)
        colours = menu_colours(self)
        for kind in CHART_KINDS:
            kind_box.addItem(QIcon(chart_picture(kind, colours, self.devicePixelRatioF())), str(msg(CHART_NAMES[kind])), kind)
        kind_box.setCurrentIndex(max(0, kind_box.findData(item.get("chart", "column"))))
        values_box = localized_widget(QCheckBox, msg("Show values"))
        values_box.setChecked(item.get("show_values", True))
        legend_box = localized_widget(QCheckBox, msg("Show legend"))
        legend_box.setChecked(item.get("show_legend", True))
        options.addWidget(localized_widget(QLabel, msg("Chart type")))
        options.addWidget(kind_box, 1)
        options.addWidget(values_box)
        options.addWidget(legend_box)
        layout.addLayout(options)

        body = QHBoxLayout()
        body.setSpacing(14)
        table = QTableWidget()
        table.setObjectName("chartTable")
        table.verticalHeader().hide()
        table.horizontalHeader().hide()
        table.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setMinimumSize(QSize(360, 260))
        table.setStyleSheet(f"""
            QTableWidget {{background:{card};color:{ink};border:1px solid {edge};border-radius:3px;
                gridline-color:{edge};selection-background-color:#6f777e;selection-color:white;}}
            QTableWidget::item {{padding:4px 6px;}}
        """)
        preview = QLabel()
        preview.setObjectName("chartPreview")
        preview.setFixedSize(440, 248)
        body.addWidget(table, 1)
        body.addWidget(preview, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(body)
        note = localized_widget(QLabel, msg("This chart uses the first series."))
        note.setObjectName("chartNote")
        layout.addWidget(note)

        bold = QFont(table.font())
        bold.setBold(True)

        def header_cell(text, editable=True):
            cell = QTableWidgetItem(text)
            cell.setFont(bold)
            cell.setBackground(QColor(head))
            if not editable:
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
            return cell

        def fill():
            blocked = table.blockSignals(True)
            table.clear()
            table.setRowCount(len(labels) + 1)
            table.setColumnCount(len(series) + 1)
            table.setItem(0, 0, header_cell("", editable=False))
            for column, entry in enumerate(series, 1):
                table.setItem(0, column, header_cell(entry["name"]))
            for row, label in enumerate(labels, 1):
                table.setItem(row, 0, header_cell(label))
                for column, entry in enumerate(series, 1):
                    value = entry["values"][row - 1] if row - 1 < len(entry["values"]) else None
                    cell = QTableWidgetItem(number_text(value).replace(" ", "") if value is not None else "")
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    table.setItem(row, column, cell)
            table.blockSignals(blocked)

        def read():
            labels[:] = [(table.item(row, 0).text() if table.item(row, 0) else "") for row in range(1, table.rowCount())]
            series[:] = [{"name": table.item(0, column).text() if table.item(0, column) else "",
                          "values": [parse_number(table.item(row, column).text()) if table.item(row, column) else None
                                     for row in range(1, table.rowCount())]}
                         for column in range(1, table.columnCount())]

        def draft():
            read()
            return {**item, "chart": kind_box.currentData(), "labels": list(labels),
                    "series": [{"name": s["name"], "values": list(s["values"])} for s in series],
                    "show_values": values_box.isChecked(), "show_legend": legend_box.isChecked()}

        def refresh():
            chart = draft()
            preview.setPixmap(self.chart_preview(chart))
            scatter = chart["chart"] == "scatter"
            set_caption(note, "setText", msg("The first series runs along the bottom, the others go up.") if scatter
                        else msg("This chart uses the first series."))
            note.setVisible(len(series) > 1 and (scatter or chart["chart"] in FIRST_ONLY))
            legend_box.setEnabled(chart["chart"] not in NO_LEGEND)
            set_caption(values_box, "setText", msg("Show names") if scatter else msg("Show values"))
            remove_row.setEnabled(len(labels) > 1)
            remove_series.setEnabled(len(series) > 1)

        def add_row():
            read()
            labels.append(str(msg("Category {0}", len(labels) + 1)))
            for entry in series:
                entry["values"].append(None)
            fill()
            refresh()
            table.setCurrentCell(len(labels), 1)

        def remove_last_row():
            read()
            row = table.currentRow()
            row = row - 1 if 1 <= row <= len(labels) else len(labels) - 1
            if len(labels) > 1:
                labels.pop(row)
                for entry in series:
                    entry["values"].pop(row)
            fill()
            refresh()

        def add_series():
            read()
            series.append({"name": str(msg("Series {0}", len(series) + 1)), "values": [None] * len(labels)})
            fill()
            refresh()

        def remove_last_series():
            read()
            column = table.currentColumn()
            column = column - 1 if 1 <= column <= len(series) else len(series) - 1
            if len(series) > 1:
                series.pop(column)
            fill()
            refresh()

        def paste():
            """Cells copied in Excel, from the chosen cell on; from the corner they take the place of all."""
            sheet = from_clipboard(QApplication.clipboard().mimeData())
            if sheet is None:
                cell = table.currentItem()
                if cell is not None and cell.flags() & Qt.ItemFlag.ItemIsEditable:
                    cell.setText(QApplication.clipboard().text().strip())
                return
            sheet = sheet.part(0, 0, min(sheet.rows, 61) - 1, min(sheet.cols, 21) - 1)
            read()
            row, column = max(0, table.currentRow()), max(0, table.currentColumn())
            whole = sheet.rows > 1 and sheet.cols > 1 and not any(parse_number(word) is not None for word in [r[0] for r in sheet.cells[1:]])
            if whole and row <= 1 and column <= 1:
                # A whole table, names included: it becomes the chart's data.
                top = has_header(sheet)
                lines = sheet.cells[1:] if top else sheet.cells
                labels[:] = [line[0] for line in lines]
                series[:] = [{"name": sheet.cells[0][c] if top else str(msg("Series {0}", c)), "values": [parse_cell(line[c]) for line in lines]}
                             for c in range(1, sheet.cols)]
            else:
                while len(labels) < row + sheet.rows - 1:
                    labels.append(str(msg("Category {0}", len(labels) + 1)))
                    for entry in series:
                        entry["values"].append(None)
                while len(series) < column + sheet.cols - 1:
                    series.append({"name": str(msg("Series {0}", len(series) + 1)), "values": [None] * len(labels)})
                for r, line in enumerate(sheet.cells, row):
                    for c, word in enumerate(line, column):
                        if r and c:
                            series[c - 1]["values"][r - 1] = parse_cell(word)
                        elif r:
                            labels[r - 1] = word
                        elif c:
                            series[c - 1]["name"] = word
            fill()
            refresh()

        shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Paste), table)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        shortcut.activated.connect(paste)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        add_row_button = localized_widget(QPushButton, msg("Add category"))
        remove_row = localized_widget(QPushButton, msg("Remove category"))
        add_series_button = localized_widget(QPushButton, msg("Add series"))
        remove_series = localized_widget(QPushButton, msg("Remove series"))
        for button, callback in ((add_row_button, add_row), (remove_row, remove_last_row),
                                 (add_series_button, add_series), (remove_series, remove_last_series)):
            button.clicked.connect(callback)
            actions.addWidget(button)
        actions.addStretch()
        paste_button = localized_widget(QPushButton, msg("Paste from Excel"))
        paste_button.setObjectName("chartPaste")
        paste_button.clicked.connect(paste)
        actions.addWidget(paste_button)
        layout.addLayout(actions)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        set_caption(buttons.button(QDialogButtonBox.StandardButton.Ok), "setText", msg("Apply"))
        set_caption(buttons.button(QDialogButtonBox.StandardButton.Cancel), "setText", msg("Cancel"))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("primary")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        fill()
        table.itemChanged.connect(lambda _: refresh())
        for box in (values_box, legend_box):
            box.toggled.connect(lambda _: refresh())
        kind_box.currentIndexChanged.connect(lambda _: refresh())
        refresh()
        self._chart_dialog = dialog
        accepted = dialog.exec()
        self._chart_dialog = None
        if not accepted or index >= len(canvas.items) or canvas.items[index] is not item:
            return False
        chart = draft()
        canvas.push_history()
        for key in ("chart", "labels", "series", "show_values", "show_legend"):
            item[key] = chart[key]
        canvas.update()
        canvas.selectionChanged.emit(canvas.selected)
        self.save_recovery_copy()
        return True
