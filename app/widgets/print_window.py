"""The print window: the sheets as they come out of the printer on the left, what to print on the right."""
from collections import OrderedDict

from PySide6.QtCore import QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPageSize, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from app.widgets.choice_box import ChoiceBox, NumberBox
from app.core import localized_widget, msg, set_caption
from app.design import SMALL, face, tokens
from app.printing import KINDS, PER_SHEET, Job, read_range
from app.widgets.tool_parts import ToolWindow, icon_button

PAPERS = ("A4", "A5", "A3", "Letter", "Legal")


def printer_info(name):
    from PySide6.QtPrintSupport import QPrinterInfo
    return QPrinterInfo.printerInfo(name) if name else QPrinterInfo()


def grey(picture):
    return picture.convertToFormat(QImage.Format.Format_Grayscale8)


class Sheet(QWidget):
    """One sheet of the job, as large as the room allows."""
    turned = Signal(int)

    def __init__(self, render):
        super().__init__()
        self.render_page, self.job, self.number, self.grey = render, None, 0, False
        self.pictures = OrderedDict()
        self.wheel, self.words = 0, ""
        self.setMinimumSize(430, 470)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_job(self, job, number, in_grey):
        if in_grey != self.grey:
            self.pictures.clear()
        self.job, self.number, self.grey = job, number, in_grey
        self.update()

    def paper(self):
        """The sheet's place, on whole pixels, so its edge is as even on every side."""
        ratio, room = self.devicePixelRatioF(), QSizeF(self.width() - 36, self.height() - 36)
        size = QSizeF(*self.job.paper).scaled(room, Qt.AspectRatioMode.KeepAspectRatio)
        wide, tall = round(size.width() * ratio) / ratio, round(size.height() * ratio) / ratio
        return QRectF(round((self.width() - wide) / 2 * ratio) / ratio, round((self.height() - tall) / 2 * ratio) / ratio, wide, tall)

    def picture(self, index, place, scale):
        wide = max(1, round(place.width() * scale))
        key = (index, wide)
        if key not in self.pictures:
            image = self.render_page(self.job.pages[index], wide, max(1, round(place.height() * scale)))
            self.pictures[key] = QPixmap.fromImage(grey(image) if self.grey else image)
            while len(self.pictures) > 40:
                self.pictures.popitem(last=False)
        return self.pictures[key]

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.fillRect(self.rect(), QColor(c["field"]))
        if self.job is None or not self.job.sheets:
            p.setFont(face(SMALL))
            p.setPen(QColor(c["muted"]))
            p.drawText(self.rect().adjusted(30, 0, -30, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.words)
            p.end()
            return
        paper = self.paper()
        p.fillRect(paper, QColor("#ffffff"))
        p.save()
        p.setClipRect(paper)
        p.translate(paper.topLeft())
        scale = paper.width() / self.job.paper[0]
        p.scale(scale, scale)
        real = scale * self.devicePixelRatioF()
        self.job.paint(p, self.number, lambda painter, index, place: painter.drawPixmap(
            place, (picture := self.picture(index, place, real)), QRectF(picture.rect())))
        p.restore()
        line = 1 / self.devicePixelRatioF()
        p.setPen(QPen(QColor("#c3c8ce" if c["light"] else "#5a6068"), line))
        p.drawRect(paper.adjusted(line / 2, line / 2, -line / 2, -line / 2))
        p.end()

    def wheelEvent(self, event):
        self.wheel += event.angleDelta().y()
        if abs(self.wheel) >= 120:
            self.turned.emit(-1 if self.wheel > 0 else 1)
            self.wheel = 0
        event.accept()


class PrintWindow(ToolWindow):
    """`wanted`: "print", "system" (Windows' own window first) or "pdf" after it is accepted; the job is `job`."""

    def __init__(self, parent, pages, current, render, title, date, kept, printers=None):
        super().__init__(parent, "Print")
        self.pages, self.current, self.title, self.date = pages, current, title, date
        self.kept = dict(kept or {})
        self.wanted, self.job, self.number = "print", None, 0
        self.usable = [n for n, page in enumerate(pages) if not page.get("skipped")]
        self.info = None
        row = QHBoxLayout()
        row.setSpacing(20)
        self.body.addLayout(row, 1)

        left = QVBoxLayout()
        left.setSpacing(8)
        self.sheet = Sheet(render)
        self.sheet.turned.connect(self.turn)
        self.sheet.words = str(msg("Type slide numbers from 1 to {0}, such as 1-3, 5.", len(pages)))
        left.addWidget(self.sheet, 1)
        steps = QHBoxLayout()
        self.before, self.after = icon_button("previous", msg("Previous page"), lambda: self.turn(-1)), icon_button("next", msg("Next page"), lambda: self.turn(1))
        self.place = QLabel()
        self.place.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.place.setMinimumWidth(90)
        steps.addStretch()
        for part in (self.before, self.place, self.after):
            steps.addWidget(part)
        steps.addStretch()
        left.addLayout(steps)
        row.addLayout(left, 1)

        side = QWidget()
        side.setObjectName("toolPlain")
        side.setFixedWidth(300)
        self.side = QVBoxLayout(side)
        self.side.setContentsMargins(0, 0, 0, 0)
        self.side.setSpacing(6)
        row.addWidget(side)

        self.kind = self.picks([(kind, words) for kind, words in zip(KINDS, ("Slides", "Handout", "Notes"))], self.pick_kind)
        self.side.addSpacing(6)
        self.per_words = self.words("Slides per page")
        self.per = self.picks([(count, None) for count in PER_SHEET], self.lay_out)

        self.words("Slides")
        self.which = self.combo("Slides", [("all", "All slides"), ("current", "Current slide"), ("some", "Chosen slides")])
        self.range = QLineEdit()
        self.range.setPlaceholderText("1-3, 5")
        set_caption(self.range, "setAccessibleName", msg("Chosen slides"))
        self.range.textChanged.connect(self.lay_out)
        self.side.addWidget(self.range)

        self.words("Printer")
        line = QHBoxLayout()
        line.setSpacing(2)
        self.printer = ChoiceBox()
        self.printer.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        set_caption(self.printer, "setAccessibleName", msg("Printer"))
        names, usual = printers if printers is not None else self.find_printers()
        for name in names:
            self.printer.addItem(name, name)
        if not names:
            self.printer.addItem(str(msg("No printer found")), "")
            self.printer.setEnabled(False)
        last = self.printer.findData(self.kept.get("printer") or usual)
        self.printer.setCurrentIndex(max(0, last if last >= 0 else self.printer.findData(usual)))
        self.more = icon_button("settings", msg("Printer settings"), lambda: self.finish("system"))
        line.addWidget(self.printer, 1)
        line.addWidget(self.more)
        self.side.addLayout(line)

        pair = QHBoxLayout()
        pair.setSpacing(8)
        for part in ("copies", "paper"):
            column = QVBoxLayout()
            column.setSpacing(6)
            label = localized_widget(QLabel, msg("Copies" if part == "copies" else "Paper"))
            label.setObjectName("toolMuted")
            field = NumberBox() if part == "copies" else ChoiceBox()
            set_caption(field, "setAccessibleName", msg("Copies" if part == "copies" else "Paper"))
            column.addWidget(label)
            field.setFixedHeight(34)
            column.addWidget(field)
            pair.addLayout(column, 1)
            setattr(self, part, field)
        self.copies.setRange(1, 999)
        self.side.addLayout(pair)
        self.side.addSpacing(6)
        self.standing = self.picks([(True, "Portrait"), (False, "Landscape")], self.pick_standing)
        self.side.addSpacing(4)
        self.ticks = {}
        for name, words in (("frame", "Frame around slides"), ("details", "Title, date and page number"), ("grey", "Black and white"),
                            ("both", "Print on both sides")):
            tick = self.ticks[name] = localized_widget(QCheckBox, msg(words))
            tick.toggled.connect(self.lay_out)
            self.side.addWidget(tick)
        self.side.addStretch()

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 6, 0, 0)
        foot.setSpacing(8)
        self.pdf_key, cancel, self.print_key = (localized_widget(QPushButton, msg(words)) for words in ("Save as PDF", "Cancel", "Print"))
        self.print_key.setObjectName("primary")
        for key, call in ((self.pdf_key, lambda: self.finish("pdf")), (cancel, self.reject), (self.print_key, lambda: self.finish("print"))):
            key.setAutoDefault(False)
            key.setCursor(Qt.CursorShape.PointingHandCursor)
            key.clicked.connect(lambda _=False, call=call: call())
        foot.addWidget(self.pdf_key)
        foot.addStretch()
        foot.addWidget(cancel)
        foot.addWidget(self.print_key)
        self.body.addLayout(foot)
        self.print_key.setDefault(True)

        self.building = True
        kind = self.kept.get("kind") if self.kept.get("kind") in KINDS else "slides"
        self.choose(self.kind, kind)
        self.choose(self.per, self.kept.get("per") if self.kept.get("per") in PER_SHEET else 6)
        self.ticks["details"].setChecked(self.kept.get("details", True) is not False)
        self.ticks["grey"].setChecked(self.kept.get("grey") is True)
        self.printer.currentIndexChanged.connect(self.pick_printer)
        self.paper.currentIndexChanged.connect(self.lay_out)
        self.which.currentIndexChanged.connect(self.lay_out)
        self.pick_printer()
        self.building = False
        self.pick_kind()
        for keys, step in ((Qt.Key.Key_PageDown, 1), (Qt.Key.Key_PageUp, -1)):
            QShortcut(QKeySequence(keys), self, lambda step=step: self.turn(step))
        self.resize(QSize(880, 680))
        self.print_key.setFocus()

    # ----- its parts ---------------------------------------------------------------------------------
    def words(self, text):
        label = localized_widget(QLabel, msg(text))
        label.setObjectName("toolMuted")
        self.side.addWidget(label)
        return label

    def picks(self, choices, call):
        """A row of keys of which one is in."""
        row, group = QHBoxLayout(), QButtonGroup(self)
        row.setSpacing(4)
        group.values = {}
        for value, text in choices:
            key = localized_widget(QPushButton, msg(text)) if text else QPushButton(str(value))
            key.setObjectName("pick")
            key.setCheckable(True)
            key.setAutoDefault(False)
            key.setCursor(Qt.CursorShape.PointingHandCursor)
            group.addButton(key)
            group.values[key] = value
            row.addWidget(key, 1)
        group.buttonClicked.connect(lambda _key: call())
        self.side.addLayout(row)
        return group

    @staticmethod
    def choose(group, value):
        for key, own in group.values.items():
            if own == value:
                key.setChecked(True)

    @staticmethod
    def value(group):
        return group.values.get(group.checkedButton())

    def combo(self, name, choices):
        box = ChoiceBox()
        set_caption(box, "setAccessibleName", msg(name))
        for value, words in choices:
            box.addItem(str(msg(words)), value)
        self.side.addWidget(box)
        return box

    # ----- the printer -------------------------------------------------------------------------------
    @staticmethod
    def find_printers():
        from PySide6.QtPrintSupport import QPrinterInfo
        return QPrinterInfo.availablePrinterNames(), QPrinterInfo.defaultPrinterName()

    def pick_printer(self):
        """The papers this printer takes, and whether it prints both sides."""
        name = self.printer.currentData()
        self.info = printer_info(name)
        sizes = {size.name(): size for size in self.info.supportedPageSizes()} if name else {}
        usual = self.info.defaultPageSize() if name else QPageSize(QPageSize.PageSizeId.A4)
        offered = [sizes[known] for known in PAPERS if known in sizes] or [
            QPageSize(size) for size in (QPageSize.PageSizeId.A4, QPageSize.PageSizeId.A5, QPageSize.PageSizeId.Letter)]
        if usual.isValid() and usual.name() not in [size.name() for size in offered]:
            offered.insert(0, usual)
        before = self.paper.currentText() or self.kept.get("paper") or usual.name()
        self.paper.blockSignals(True)
        self.paper.clear()
        for size in offered:
            self.paper.addItem(size.name(), size)
        at = [size.name() for size in offered]
        self.paper.setCurrentIndex(at.index(before) if before in at else at.index(usual.name()) if usual.name() in at else 0)
        self.paper.blockSignals(False)
        from PySide6.QtPrintSupport import QPrinter
        both = bool(name) and any(mode in (QPrinter.DuplexMode.DuplexAuto, QPrinter.DuplexMode.DuplexLongSide)
                                  for mode in self.info.supportedDuplexModes())
        self.ticks["both"].setVisible(both)
        if not both:
            self.ticks["both"].setChecked(False)
        self.more.setEnabled(bool(name))
        self.lay_out()

    # ----- the job -----------------------------------------------------------------------------------
    def pick_kind(self):
        """Another kind of sheet: the paper lies as suits it, and the frame is as it was left for this kind."""
        kind = self.value(self.kind)
        for part in (self.per_words, *self.per.buttons()):
            part.setVisible(kind == "handout")
        tick = self.ticks["frame"]
        tick.blockSignals(True)
        tick.setChecked(self.kept.get("frame_" + kind, kind != "slides") is True)
        tick.blockSignals(False)
        self.own_way = None
        self.lay_out()

    def pick_standing(self):
        self.own_way = self.value(self.standing)
        self.lay_out()

    def chosen(self):
        which = self.which.currentData()
        if which == "current":
            return [self.current]
        if which == "some":
            return read_range(self.range.text(), len(self.pages))
        return self.usable

    def lay_out(self, *_):
        if self.building:
            return
        some = self.which.currentData() == "some"
        if some and self.range.isHidden():
            self.range.show()
            self.range.setFocus()
        self.range.setVisible(some)
        chosen, kind = self.chosen(), self.value(self.kind)
        self.kept["frame_" + kind] = self.ticks["frame"].isChecked()
        size = self.paper.currentData()
        points = size.size(QPageSize.Unit.Point) if size is not None else QSizeF(595, 842)
        if chosen:
            self.job = Job(self.pages, chosen, kind, self.value(self.per), (points.width(), points.height()), self.own_way,
                           self.ticks["frame"].isChecked(), self.ticks["details"].isChecked(), self.title, self.date)
            self.choose(self.standing, self.job.standing)
        else:
            self.job = None
        self.number = max(0, min(self.number, len(self.job.sheets) - 1)) if self.job else 0
        for key in (self.pdf_key, self.print_key, self.more):
            key.setEnabled(self.job is not None and (key is self.pdf_key or bool(self.printer.currentData())))
        self.show_sheet()

    def turn(self, step):
        if self.job:
            self.number = max(0, min(self.number + step, len(self.job.sheets) - 1))
            self.show_sheet()

    def show_sheet(self):
        count = len(self.job.sheets) if self.job else 0
        self.place.setText(f"{self.number + 1} / {count}" if count else "")
        self.before.setEnabled(self.number > 0)
        self.after.setEnabled(self.number < count - 1)
        self.sheet.show_job(self.job, self.number, self.ticks["grey"].isChecked())

    def finish(self, wanted):
        if self.job is None:
            return
        self.wanted = wanted
        self.accept()

    def choices(self):
        """What the next print window starts with."""
        return {**self.kept, "kind": self.value(self.kind), "per": self.value(self.per), "details": self.ticks["details"].isChecked(),
                "grey": self.ticks["grey"].isChecked(), "printer": self.printer.currentData() or self.kept.get("printer", ""),
                "paper": self.paper.currentText()}
