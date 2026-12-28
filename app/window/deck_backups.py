"""Settings → Backup, and the backup that follows a save (app/deck_backup.py)."""
import threading
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox

from app import deck_backup
from app.core import msg, set_caption


class DeckBackupMixin:
    _backup_busy = _backup_again = False

    def build_backup_settings(self, section, row, button):
        from app.widgets.common import ToggleSwitch
        group = section()
        self.backup_place_row = row(group, "Backup folder", "Not chosen", button("Choose folder", self.choose_backup_folder))
        self.backup_place_note = self.backup_place_row.findChildren(QLabel)[1]
        self.backup_auto_check = ToggleSwitch()
        self.backup_auto_check.setChecked(bool(self.settings.get("backup_auto", False)))
        self.backup_auto_check.toggled.connect(self.set_backup_auto)
        self.backup_auto_row = row(group, "Back up automatically when I save", None, self.backup_auto_check)
        self.backup_now_button = button("Back up", lambda: self.back_up_presentations(True))
        self.backup_now_row = row(group, "Back up all my presentations", "No backup yet", self.backup_now_button)
        self.backup_time_note = self.backup_now_row.findChildren(QLabel)[1]
        row(group, "Bring presentations back from a backup", None, button("Choose folder", self.restore_backup))
        self.refresh_backup_settings()

    def refresh_backup_settings(self):
        if getattr(self, "backup_place_note", None) is None:
            return
        place, last = self.settings.get("backup_folder"), self.settings.get("backup_last") or {}
        set_caption(self.backup_place_note, "setText", place or msg("Not chosen"))
        self.backup_auto_row.setEnabled(bool(place))
        self.backup_now_button.setEnabled(not self._backup_busy)
        from app.window.deck_history_window import clock_text
        words = msg("No backup yet")
        if self._backup_busy:
            words = msg("Backing up…")
        elif place and deck_backup.find(place, self.settings.get("backup_id")) is None:
            words = msg("The backup folder is not here now. Plug in its drive.")
        elif last.get("at"):
            words = msg("{0}: {1} presentations", clock_text(last["at"]), last.get("count", 0))
        set_caption(self.backup_time_note, "setText", words)

    def choose_backup_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, msg("Backup folder"), self.settings.get("backup_folder") or str(Path.home()))
        if not chosen:
            return False
        if self.projects_dir.resolve() in (Path(chosen).resolve(), *Path(chosen).resolve().parents):
            QMessageBox.warning(self, msg("Backup"), msg("Choose a folder outside Shine Up's own."))
            return False
        try:
            place, ident = deck_backup.prepare(chosen)
        except OSError as error:
            QMessageBox.warning(self, msg("Backup"), str(error))
            return False
        self.settings.update(backup_folder=str(place), backup_id=ident, backup_last={})
        self.backup_auto_check.setChecked(True)
        self.set_backup_auto(True)
        self.back_up_presentations(True)
        return True

    def set_backup_auto(self, on):
        self.settings["backup_auto"] = bool(on)
        self.save_settings()

    def schedule_backup(self, wait=4000):
        """After a save, and once after the start: a stick may have come in since."""
        if self.settings.get("backup_auto") and self.settings.get("backup_folder"):
            if getattr(self, "_deck_backup_timer", None) is None:
                self._deck_backup_timer = QTimer(self)
                self._deck_backup_timer.setSingleShot(True)
                self._deck_backup_timer.timeout.connect(lambda: self.back_up_presentations(False))
            self._deck_backup_timer.start(wait)

    def back_up_presentations(self, asked):
        """`asked`: the person waits for it, so what goes wrong is said."""
        if self._backup_busy:
            self._backup_again = True
            return
        if not self.settings.get("backup_folder"):
            if asked:
                self.choose_backup_folder()
            return
        place = deck_backup.find(self.settings["backup_folder"], self.settings.get("backup_id"))
        if place is None:
            self.refresh_backup_settings()
            if asked:
                QMessageBox.warning(self, msg("Backup"), msg("The backup folder is not here now. Plug in its drive."))
            return
        from app.account import run_async
        stop = threading.Event()
        QApplication.instance().aboutToQuit.connect(stop.set)
        self._backup_busy = True
        self.refresh_backup_settings()
        projects, ident = self.projects_dir, self.settings["backup_id"]
        run_async(self, lambda: deck_backup.run(projects, place, ident, stop.is_set),
                  lambda answer: self._backed_up(asked, *answer), lambda _why: self._backed_up(asked, 0, 1))

    def _backed_up(self, asked, count, failed):
        self._backup_busy = False
        if count or not failed:
            self.settings["backup_last"] = {"at": time.time(), "count": count}
            self.save_settings()
        self.refresh_backup_settings()
        if asked and failed:
            QMessageBox.warning(self, msg("Backup"), msg("{0} presentations could not be backed up.", failed))
        elif asked:
            self.show_status(str(msg("{0} presentations backed up.", count)))
        if self._backup_again:
            self._backup_again = False
            self.schedule_backup()

    def restore_backup(self):
        chosen = QFileDialog.getExistingDirectory(self, msg("Bring presentations back from a backup"),
                                                  self.settings.get("backup_folder") or str(Path.home()))
        if not chosen:
            return
        from app.import_dialogs import run_with_progress
        stop, names = threading.Event(), self.presentation_names()
        try:
            answer = run_with_progress(self, Path(chosen), lambda: deck_backup.restore(chosen, self.projects_dir, names, stop.is_set),
                                       "Opening presentation")
        except OSError as error:
            QMessageBox.warning(self, msg("Backup"), str(error))
            return
        if answer is None:
            stop.set()
            return
        came, failed = answer
        self.refresh_project_list()
        self.refresh_recent_activity()
        words = [str(msg("{0} presentations came back.", came)) if came else str(msg("There is nothing there that is not here already."))]
        if failed:
            words.append(str(msg("{0} files could not be read.", failed)))
        QMessageBox.information(self, msg("Backup"), "\n".join(words))
