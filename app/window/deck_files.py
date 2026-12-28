"""Presentations as one file (.shineup): saving one, and opening one from Windows, the Import window or by dropping it."""
import re
import threading
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox

from app import deck_file
from app.core import msg

SLOW = 8 * 2 ** 20                                # from this size on it is worth showing that something happens


class DeckFilesMixin:
    def _with_card(self, path, size, job, title):
        """job(stopped), with the loading card for a large one. None when the person cancelled."""
        if size < SLOW:
            return job(None)
        from app.import_dialogs import run_with_progress
        stop = threading.Event()
        done = run_with_progress(self, path, lambda: job(stop.is_set), title)
        if done is None:
            stop.set()                            # what it wrote so far goes with it
        return done

    # ----- saving
    def export_shineup(self, folder=None):
        """The presentation in the editor, or a saved one."""
        if folder is not None and self._project_tab_index(folder) >= 0:
            self.open_project(folder)             # open in a tab: with what was changed there
            folder = None
        editing = folder is None
        if editing:
            self.slide_canvas.finish_inline_edit()
            # What is in the file is what is on the screen, so that is saved first.
            if (self.active_project_path is None or self._tab_differs() or not (self.active_project_path / "project.json").is_file()) \
                    and not self.save_design_project():
                return
            folder = self.active_project_path
        folder = Path(folder)
        title = str(self._project_manifest(folder).get("name") or folder.name)
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(". ") or "Shine Up"
        caption = msg("Export as Shine Up file")
        name, _ = QFileDialog.getSaveFileName(self, caption, str(Path.home() / "Documents" / f"{safe}{deck_file.SUFFIX}"),
                                              f"Shine Up (*{deck_file.SUFFIX})")
        if not name:
            return
        path = Path(name if name.lower().endswith(deck_file.SUFFIX) else name + deck_file.SUFFIX)
        try:
            size = sum(one.stat().st_size for one in folder.rglob("*") if one.is_file())
            if self._with_card(path, size, lambda stopped: deck_file.pack(folder, path, stopped), "Exporting presentation") is None:
                return
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, msg("Save error"), str(error))
            return
        box = QMessageBox(QMessageBox.Icon.Information, caption, msg("Presentation exported."), QMessageBox.StandardButton.Ok, self)
        box.setInformativeText(str(path))
        reveal = box.addButton(msg("Show in folder"), QMessageBox.ButtonRole.ActionRole)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked is reveal:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    # ----- opening
    def open_shineup(self, path):
        path = Path(path)
        try:
            deck = deck_file.read_note(path)["id"]
            here = deck_file.same_presentation(self.projects_dir, deck)
            if here is not None:
                choice = self.ask_same_presentation(str(self._project_manifest(here).get("name") or here.name))
                if choice == "open":
                    self.open_project(here)
                if choice != "copy":
                    return
            hold = self._with_card(path, path.stat().st_size, lambda stopped: deck_file.unpack(path, self.projects_dir, stopped),
                                   "Opening presentation")
            if hold is None:
                return
            name = self._project_manifest(hold).get("name") or path.stem
            folder = deck_file.settle(hold, self.projects_dir, self.unique_presentation_name(name), deck)
        except deck_file.TooNew:
            problem = "This file was made with a newer version of Shine Up. Update Shine Up to open it."
        except deck_file.NoRoom:
            problem = "There is not enough room on the disk for this presentation."
        except deck_file.NotOurs:
            problem = "This file is damaged or is not a Shine Up presentation."
        except (OSError, MemoryError) as error:
            QMessageBox.warning(self, msg("Project open error"), str(error) or type(error).__name__)
            return
        else:
            self.open_project(folder)
            self.refresh_project_list()
            return
        QMessageBox.warning(self, msg("Project open error"), msg(problem))

    def ask_same_presentation(self, name):
        """"open", "copy" or "" when the file's presentation is here already; it is never written over."""
        box = QMessageBox(QMessageBox.Icon.Question, msg("Open presentation"), msg("“{0}” is already on this computer.", name),
                          QMessageBox.StandardButton.Cancel, self)
        copy = box.addButton(msg("Add as a copy"), QMessageBox.ButtonRole.ActionRole)
        there = box.addButton(msg("Open the one here"), QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(there)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        return "open" if clicked is there else "copy" if clicked is copy else ""

    # ----- dropped anywhere on the window
    @staticmethod
    def dropped_presentations(mime):
        return [url.toLocalFile() for url in mime.urls()
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in (deck_file.SUFFIX, ".pptx", ".pdf")] if mime.hasUrls() else []

    def dragEnterEvent(self, event):
        if self.dropped_presentations(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = self.dropped_presentations(event.mimeData())
        if paths:
            event.acceptProposedAction()
            self.open_dropped_presentations(paths)

    def open_dropped_presentations(self, paths):
        # After the drop: Explorer waits for its end, and a question may come up.
        for path in paths:
            QTimer.singleShot(0, self, lambda one=path: self.open_picture_file(one))
