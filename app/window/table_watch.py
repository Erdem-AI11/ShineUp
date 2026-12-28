"""Tables that keep up with their Excel file: when the file is saved again, its new numbers come onto the slide.

The files are looked at on a thread of their own, so a slow drive never holds the window up. Only files chosen on this
computer are opened by themselves: a presentation from someone else may name any place, also one on the network."""
import json
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from app import core
from app.table_data import NotATable, read_file, renew_table, source_cells, source_part

EVERY = 2000                    # ms between two looks
TRIES = 5                       # Excel may still hold a file it is saving
KEPT = 300


def own_list():
    return core.USER_DATA_DIR / "table-files.json"


def own_files():
    try:
        return [str(one) for one in json.loads(own_list().read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return []


def remember(path):
    """The person chose this file here, so it may be read again without asking."""
    known = [one for one in own_files() if one != str(path)]
    try:
        own_list().parent.mkdir(parents=True, exist_ok=True)
        own_list().write_text(json.dumps([str(path), *known][:KEPT], ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


class Looker(QObject):
    """Reads the files that changed since the last look: `seen(path, sheets)`."""
    seen = Signal(str, object)
    over = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False
        self.stamps, self.waiting, self.failed = {}, {}, {}
        self.over.connect(lambda: setattr(self, "busy", False))

    def look(self, paths):
        if self.busy or not paths:
            return
        self.busy = True

        def work():
            for path in paths:
                try:
                    state = Path(path).stat()
                    stamp = (state.st_mtime_ns, state.st_size)
                except OSError:
                    continue                    # moved, or its drive is away: the table stays as it is
                if stamp == self.stamps.get(path):
                    continue
                if path in self.stamps and self.waiting.get(path) != stamp:
                    self.waiting[path] = stamp  # still being written, perhaps: once more the same, then it is read
                    continue
                try:
                    sheets = read_file(path)
                except (NotATable, MemoryError):
                    self.failed[path] = self.failed.get(path, 0) + 1
                    if self.failed[path] >= TRIES:
                        self.stamps[path] = stamp
                        self.failed.pop(path)
                    continue
                self.stamps[path] = stamp
                self.failed.pop(path, None)
                self.tell(self.seen, path, sheets)
            self.tell(self.over)
        threading.Thread(target=work, name="shineup-tables", daemon=True).start()

    @staticmethod
    def tell(signal, *what):
        try:
            signal.emit(*what)
        except RuntimeError:                    # the window is gone
            pass


class TableWatchMixin:
    def start_table_watch(self):
        self._table_sheets = {}
        self._table_known = set(own_files())
        self._table_looker = Looker(self)
        self._table_looker.seen.connect(self.keep_table_file)
        self._table_timer = QTimer(self)
        self._table_timer.setInterval(EVERY)
        self._table_timer.timeout.connect(self.look_at_table_files)
        self._table_timer.start()

    def know_table_file(self, path):
        self._table_known.add(str(path))
        remember(path)

    def table_follows(self, item):
        source = item.get("source") if item.get("type") == "table" else None
        return bool(isinstance(source, dict) and source.get("path") in self._table_known and source.get("cells") and source.get("auto", True))

    def _following(self):
        """(slide, place on it, table) of every table that keeps up with a file."""
        for number, page in enumerate(self.design_pages):
            items = self.slide_canvas.items if number == self.design_index else page["items"]
            for place, item in enumerate(items):
                if self.table_follows(item):
                    yield number, place, item

    def look_at_table_files(self):
        canvas = getattr(self, "slide_canvas", None)
        if canvas is None or not getattr(self, "design_pages", None) or self.pages.currentWidget() is not self.create_page:
            return
        if getattr(self, "_solo_show", None) or getattr(self, "master_editing", False) or self.all_text_open():
            return
        if QApplication.activeModalWidget() or QApplication.mouseButtons().value or canvas.inline_editor is not None or canvas.table_editing:
            return
        self.renew_followers()
        self._table_looker.look(sorted({item["source"]["path"] for _n, _p, item in self._following()}))

    def keep_table_file(self, path, sheets):
        self._table_sheets[path] = sheets

    def renew_followers(self):
        """Puts what the files now hold into their tables. It is no undo step: undoing would only bring old numbers back."""
        here = False
        for number, place, item in list(self._following()):
            sheet = source_part(self._table_sheets.get(item["source"]["path"]), item["source"])
            if sheet is None or source_cells(sheet) == item["source"]["cells"]:
                continue
            if len(item["source"]["cells"]) != item["rows"] or len(item["source"]["cells"][0]) != item["cols"]:
                continue                        # rows were added or taken out by hand: the button still brings the file's
            page = self.design_pages[number]
            tall = self.slide_canvas.slide_h if number == self.design_index else self.page_height(page)
            if number == self.design_index:
                self.slide_canvas.change_table(place, lambda table: renew_table(table, sheet, tall, True), history=False)
                here = True
                continue
            fresh = self.slide_canvas.table_copy(item)
            renew_table(fresh, sheet, tall, True)
            page["items"] = [fresh if n == place else one for n, one in enumerate(page["items"])]
            self.renew_strip_picture(number)
        if here:
            self.queue_thumbnail()
            self.refresh_table_panel()

    @staticmethod
    def page_height(page):
        from app.slide_size import slide_size
        return slide_size(page)[1]

    def renew_strip_picture(self, number):
        from PySide6.QtGui import QIcon, QPixmap
        row = self.slide_strip.item(number)
        if row is not None:
            row.setIcon(QIcon(QPixmap.fromImage(self.render_design_page(self.design_pages[number], 256, 144))))
