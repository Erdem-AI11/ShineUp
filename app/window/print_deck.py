"""Printing the presentation: the print window, the printer and the same sheets as a PDF."""
import os
import re
from pathlib import Path

from PySide6.QtCore import QLocale, QMarginsF, QDateTime, QRectF, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPageLayout, QPainter, QPdfWriter
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox, QProgressDialog

from app.core import current_language, msg

SHARP = 300                                    # dots per inch of a slide on paper; more only makes the printer slower


class PrintMixin:
    def print_title(self):
        return self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()) or "Shine Up"

    def open_print(self):
        if self.pages.currentWidget() is not getattr(self, "create_page", None):
            return
        from app.widgets.print_window import PrintWindow
        self.close_slide_master()
        self.slide_canvas.finish_inline_edit()
        from app.window.zoom_link import refresh_all
        refresh_all(self)
        pages = self.capture_design_page()
        if all(page.get("skipped") for page in pages):
            QMessageBox.information(self, msg("Print"), msg("All slides are skipped."))
            return
        date = QLocale(current_language()).toString(QDateTime.currentDateTime().date(), QLocale.FormatType.ShortFormat)
        window = PrintWindow(self, pages, self.design_index, self.render_design_page, self.print_title(), date, self.settings.get("print"))
        try:
            if window.exec() != QDialog.DialogCode.Accepted:
                return
            self.settings["print"] = window.choices()
            self.save_settings()
            job, wanted, in_grey = window.job, window.wanted, window.ticks["grey"].isChecked()
            printer = None if wanted == "pdf" else self.ready_printer(
                window.printer.currentData(), window.paper.currentData(), job, window.copies.value(), in_grey, window.ticks["both"].isChecked())
        finally:
            window.deleteLater()
        if wanted == "pdf":
            self.save_print_pdf(job, in_grey)
            return
        if wanted == "system":
            from PySide6.QtPrintSupport import QAbstractPrintDialog, QPrintDialog
            dialog = QPrintDialog(printer, self)
            for option in (QAbstractPrintDialog.PrintDialogOption.PrintPageRange, QAbstractPrintDialog.PrintDialogOption.PrintSelection,
                           QAbstractPrintDialog.PrintDialogOption.PrintToFile):
                dialog.setOption(option, False)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            from app.printing import Job
            size = printer.pageLayout().pageSize().sizePoints()          # the paper may be another one now
            job = Job(job.pages, job.chosen, job.kind, job.per, (size.width(), size.height()),
                      printer.pageLayout().orientation() == QPageLayout.Orientation.Portrait, job.frame, job.details, job.title, job.date)
            printer.setPageMargins(QMarginsF(0, 0, 0, 0))
        self.run_print(printer, job, in_grey)

    @staticmethod
    def ready_printer(name, paper, job, copies=1, in_grey=False, both=False):
        from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
        printer = QPrinter(QPrinterInfo.printerInfo(name), QPrinter.PrinterMode.HighResolution)
        printer.setDocName(job.title)
        printer.setCreator("Shine Up")
        printer.setFullPage(True)
        if paper is not None:
            printer.setPageSize(paper)
        printer.setPageOrientation(QPageLayout.Orientation.Portrait if job.standing else QPageLayout.Orientation.Landscape)
        printer.setPageMargins(QMarginsF(0, 0, 0, 0))
        printer.setColorMode(QPrinter.ColorMode.GrayScale if in_grey else QPrinter.ColorMode.Color)
        printer.setDuplex((QPrinter.DuplexMode.DuplexLongSide if job.standing else QPrinter.DuplexMode.DuplexShortSide)
                          if both else QPrinter.DuplexMode.DuplexNone)
        printer.setCollateCopies(True)
        printer.setCopyCount(copies)
        return printer

    def run_print(self, printer, job, in_grey):
        """Sends the job to the printer. True when all of it went out."""
        again = 1 if printer.supportsMultipleCopies() else printer.copyCount()
        done = self.paint_sheets(printer, job, in_grey, again, msg("Printing"))
        if done:
            self.show_status(str(msg("Sent to the printer: {0}", printer.printerName())), 6000)
        elif done is None:
            QMessageBox.warning(self, msg("Print"), msg("The printer could not be opened. Check that it is on and connected."))
        return bool(done)

    def paint_sheets(self, device, job, in_grey, again=1, title=None):
        """Every sheet onto a printer or a PDF. None when the device failed, False when the person stopped it."""

        from app import font_fallback
        from app.widgets.print_window import grey
        paper_pdf = isinstance(device, QPdfWriter)
        renderer = self.pdf_canvas()
        count = len(job.sheets) * again
        progress = QProgressDialog(str(title), str(msg("Cancel")), 0, count, self)
        progress.setWindowTitle(str(title))
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(500)
        progress.setAutoReset(False)
        kept = {}

        def slide(painter, index, place):
            page = job.pages[index]
            if paper_pdf and not in_grey:
                self.paint_pdf_slide(painter, renderer, page, place)       # letters and shapes stay letters and shapes
                return
            size = max(1, round(place.width() * SHARP / 72)), max(1, round(place.height() * SHARP / 72))
            image = kept.get((index, size))
            if image is None:
                image = self.render_design_page(page, *size)
                image = grey(image) if in_grey else image
                kept.clear() if len(kept) > 9 else None
                kept[index, size] = image
            painter.drawImage(place, image, QRectF(image.rect()))
        painter = QPainter()
        font_fallback.separate_letters = paper_pdf
        try:
            if not painter.begin(device):
                return None
            for number in range(count):
                if progress.wasCanceled():
                    if not paper_pdf:
                        device.abort()
                    return False
                if number and not device.newPage():
                    return None
                painter.save()
                painter.scale(device.width() / job.paper[0], device.height() / job.paper[1])
                job.paint(painter, number % len(job.sheets), slide)
                painter.restore()
                progress.setValue(number + 1)
                QApplication.processEvents()
            return True if painter.end() else None
        finally:
            font_fallback.separate_letters = False
            if painter.isActive():
                painter.end()
            progress.reset()
            progress.deleteLater()
            renderer.deleteLater()

    def write_print_pdf(self, path, job, in_grey):
        from PySide6.QtCore import QSizeF
        from PySide6.QtGui import QPageSize
        writer = QPdfWriter(str(path))
        writer.setCreator("Shine Up")
        writer.setTitle(job.title)
        writer.setResolution(288)
        writer.setPageMargins(QMarginsF(0, 0, 0, 0))
        writer.setPageSize(QPageSize(QSizeF(*job.paper), QPageSize.Unit.Point, "", QPageSize.SizeMatchPolicy.ExactMatch))
        return self.paint_sheets(writer, job, in_grey, 1, msg("Save as PDF"))

    def save_print_pdf(self, job, in_grey):
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", job.title).strip(". ") or "Shine Up"
        name, _ = QFileDialog.getSaveFileName(self, msg("Save as PDF"), str(Path.home() / "Documents" / f"{safe}.pdf"), "PDF (*.pdf)")
        if not name:
            return
        path = Path(name) if name.lower().endswith(".pdf") else Path(name + ".pdf")
        temporary = path.with_name(path.name + ".part")
        try:
            done = self.write_print_pdf(temporary, job, in_grey)
            if done is None:
                raise OSError(str(path))
            if done:
                os.replace(temporary, path)
        except OSError as error:
            done = None
            QMessageBox.warning(self, msg("Save error"), str(error))
        if not done:
            temporary.unlink(missing_ok=True)
            return
        box = QMessageBox(QMessageBox.Icon.Information, msg("Save as PDF"), msg("Presentation exported."), QMessageBox.StandardButton.Ok, self)
        box.setInformativeText(str(path))
        reveal = box.addButton(msg("Show in folder"), QMessageBox.ButtonRole.ActionRole)
        view = box.addButton(msg("Open"), QMessageBox.ButtonRole.ActionRole)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked in (reveal, view):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent if clicked is reveal else path)))
