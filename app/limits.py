"""How much one presentation may hold, so very large files cannot freeze Shine Up or use up its memory.

Measured on this app: a 200-page PDF comes in in about 15 seconds and the open presentation then uses
about 300 MB (500 MB at its peak while reading). With 1000 ordinary slides (words and a picture) adding,
moving and changing slides stays immediate; a save writes only the slides that changed.
"""
import re
import zipfile
from pathlib import Path

from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import QMessageBox

from app.core import msg

MAX_SLIDES = 1000           # slides in one presentation, and pages taken from one PDF or PPTX
MAX_FILE_MB = 200           # size of a PPTX or PDF to import
MAX_IMAGE_MB = 50           # size of one picture file
MAX_IMAGE_MEGAPIXELS = 50   # pixels of one picture (50 MP is 8660 × 5770; it takes 200 MB once opened)


def file_mb(path):
    try:
        return Path(path).stat().st_size / 2 ** 20
    except OSError:
        return 0


def page_count(path):
    """Slides in a PPTX or pages in a PDF, counted without reading the whole file (0: unknown)."""
    path = Path(path)
    try:
        if path.suffix.lower() == ".pptx":
            with zipfile.ZipFile(path) as archive:
                return sum(1 for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name))
        if path.suffix.lower() == ".pdf":
            from PySide6.QtPdf import QPdfDocument
            document = QPdfDocument()
            if document.load(str(path)) == QPdfDocument.Error.None_:
                count = document.pageCount()
                document.close()
                return count
    except Exception:
        return 0
    return 0


def check_import(parent, path, title):
    """How many pages of a PPTX or PDF to take: None to stop, else a number (up to MAX_SLIDES).

    A file over MAX_FILE_MB is refused; one with more than MAX_SLIDES pages may come in with its first
    MAX_SLIDES pages."""
    size = file_mb(path)
    if size > MAX_FILE_MB:
        QMessageBox.warning(parent, msg(title),
                            msg("This file is {0} MB. Shine Up imports presentations up to {1} MB.",
                                round(size), MAX_FILE_MB) + "\n\n" +
                            msg("Make it smaller, for example by compressing its pictures, or split it "
                                "into parts."))
        return None
    count = page_count(path)
    if count > MAX_SLIDES:
        return MAX_SLIDES if ask_first_pages(parent, title, count) else None
    return MAX_SLIDES


def ask_first_pages(parent, title, count):
    answer = QMessageBox.question(
        parent, msg(title),
        msg("This presentation has {0} slides. Shine Up opens up to {1} slides in one presentation.",
            count, MAX_SLIDES) + "\n\n" + msg("Import the first {0} slides?", MAX_SLIDES),
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes)
    return answer == QMessageBox.StandardButton.Yes


def room_for_slides(parent, current, adding=1):
    """False (and a note) when the presentation would pass MAX_SLIDES."""
    if current + adding <= MAX_SLIDES:
        return True
    QMessageBox.information(parent, msg("Slide limit reached"),
                            msg("A presentation can have up to {0} slides. Start a new presentation for "
                                "the rest.", MAX_SLIDES))
    return False


def image_problem(path):
    """Why a picture is too large to add (None: it is fine). Reads only its header."""
    size = file_mb(path)
    if size > MAX_IMAGE_MB:
        return msg("This picture is {0} MB. Choose one under {1} MB.", round(size), MAX_IMAGE_MB)
    dimensions = QImageReader(str(path)).size()
    if dimensions.isValid() and dimensions.width() * dimensions.height() > MAX_IMAGE_MEGAPIXELS * 1_000_000:
        return msg("This picture is {0} × {1} pixels. Choose one under {2} megapixels.",
                   dimensions.width(), dimensions.height(), MAX_IMAGE_MEGAPIXELS)
    return None
