"""Printing: which slides are meant, how they lie on the paper, and the same sheets as a PDF. No printer is ever used."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QRectF, Qt                                                  # noqa: E402
from PySide6.QtTest import QTest                                                        # noqa: E402
from PySide6.QtWidgets import QApplication                                              # noqa: E402

import app.core as core                                                                 # noqa: E402

ROOT = Path(tempfile.mkdtemp())
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "projects", ROOT, ROOT / "settings.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "en", "animations_enabled": False}))
application = QApplication([])
import app.widgets.notifications as notifications                                       # noqa: E402
notifications.store().save = lambda: None
from app.printing import MARGIN, Job, broken, read_range                                # noqa: E402
from app.widgets.print_window import PrintWindow                                        # noqa: E402
from app.window.main_window import StageOne                                             # noqa: E402

A4 = (595, 842)


def deck(count, **more):
    return [{"items": [], "background": "#ffffff", **more} for _ in range(count)]


def test_range():
    assert read_range("1-3, 5", 8) == [0, 1, 2, 4]
    assert read_range("5;2;2", 8) == [1, 4]
    assert read_range("6-", 8) == [5, 6, 7] and read_range("-2", 8) == [0, 1]
    for wrong in ("", " , ", "0", "9", "3-1", "a", "1-9", "-", "1--3", "²"):
        assert read_range(wrong, 8) is None, wrong


def test_layout():
    odd = deck(4) + deck(3, size=[540, 960]) + deck(4, size=[720, 540])
    for kind in ("slides", "handout", "notes"):
        for per in (2, 3, 4, 6, 9):
            for standing in (None, True, False):
                for details in (True, False):
                    job = Job(odd, range(len(odd)), kind, per, A4, standing, details=details)
                    seen = []
                    for sheet in job.sheets:
                        places = [part[2] for part in sheet if part[0] == "slide"]
                        seen += [part[1] for part in sheet if part[0] == "slide"]
                        for number, place in enumerate(places):
                            assert place.width() > 20 and place.height() > 20
                            assert QRectF(MARGIN - .1, MARGIN - .1, job.paper[0] - 2 * MARGIN + .2,
                                          job.paper[1] - 2 * MARGIN + .2).contains(place), (kind, per, standing, place)
                            assert not any(place.intersects(other) for other in places[:number])
                    assert seen == list(range(len(odd)))
    assert not Job(deck(1), [0], "slides").standing and Job(deck(1, size=[540, 960]), [0], "slides").standing


def test_notes():
    words = "\n".join(f"line {n} " + "word " * 60 for n in range(60))
    pages = deck(2, speaker_notes=words)
    job = Job(pages, [0, 1], "notes")
    lines = [line for sheet in job.sheets for part in sheet if part[0] == "text" for line in part[1]]
    assert len(job.sheets) > 4 and len(lines) == 2 * len(broken(words, job.room().width()))
    assert " ".join(line for line, _way in lines).split() == (words + " " + words).split()
    assert len(Job(deck(2), [0, 1], "notes").sheets) == 2
    assert broken("🙂 one two", 500) == [("🙂 one two", False)] and broken("שלום", 500) == [("שלום", True)]


def test_window_and_pdf():
    from PySide6.QtPdf import QPdfDocument
    window = StageOne(None)
    window.recovery_dir = ROOT
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    QTest.qWait(300)
    window.start_blank_slide()
    QTest.qWait(300)
    for _ in range(4):
        window.insert_design_page()
    window.design_pages[2]["skipped"] = True
    pages = window.capture_design_page()
    dialog = PrintWindow(window, pages, 1, window.render_design_page, "Deck", "1/1/2027", {"kind": "handout", "per": 4}, ([], ""))
    assert dialog.job.chosen == [0, 1, 3, 4] and len(dialog.job.sheets) == 1
    assert not dialog.print_key.isEnabled() and dialog.pdf_key.isEnabled() and dialog.ticks["frame"].isChecked()
    dialog.kind.buttons()[0].click()
    assert len(dialog.job.sheets) == 4 and not dialog.job.standing and not dialog.ticks["frame"].isChecked()
    dialog.standing.buttons()[0].click()
    assert dialog.job.standing
    dialog.turn(9)
    assert dialog.number == 3
    dialog.which.setCurrentIndex(1)
    assert dialog.job.chosen == [1] and dialog.number == 0
    dialog.which.setCurrentIndex(2)
    assert dialog.job is None and not dialog.pdf_key.isEnabled()
    dialog.range.setText("2-3")
    assert dialog.job.chosen == [1, 2] and dialog.pdf_key.isEnabled()      # asked for by number: skipped ones too
    for in_grey in (False, True):
        path = ROOT / f"sheets{in_grey}.pdf"
        assert window.write_print_pdf(path, dialog.job, in_grey) is True
        document = QPdfDocument()
        document.load(str(path))
        assert document.pageCount() == 2 and round(document.pagePointSize(0).height()) == 842
        document.close()
    opened = []
    real, PrintWindow.exec = PrintWindow.exec, lambda self: opened.append(self.job.kind) or 0
    try:
        keys = next(key for key in window.shortcuts if key.key().toString() == "Ctrl+P")
        keys.activated.emit()
        shown = window.pages.currentWidget()
        window.pages.setCurrentWidget(window.live_page) if hasattr(window, "live_page") else window.pages.setCurrentIndex(0)
        assert window.pages.currentWidget() is not shown
        keys.activated.emit()
    finally:
        PrintWindow.exec = real
    assert opened == ["slides"]                                            # only where a presentation is open
    assert dialog.choices()["kind"] == "slides" and json.dumps(dialog.choices())


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("ok", name, flush=True)
    os._exit(0)
