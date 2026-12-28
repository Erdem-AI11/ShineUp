"""Presentations with a password in the windows: asking for it, setting it, and locking them again once they are closed.
The encryption itself is in app/vault.py."""
import base64
import json
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from app import deck_file, vault
from app.core import LIVE_TAB, msg

SETTLE = 8           # seconds a presentation stays open after it was unlocked, while its tab or show is being made


class PasswordMixin:
    _unlocked_at = {}

    # ----- opening
    def unlock_presentation(self, folder):
        """True when the presentation can be read: it has no password, is open already, or the right one was written."""
        folder = Path(folder)
        if not vault.needs_password(folder):
            return True
        if not vault.available():
            QMessageBox.warning(self, msg("Password"), msg("Presentations with a password open only on Windows."))
            return False
        self.hide_menu_loading()

        def attempt(password):
            try:
                vault.unlock(folder, password)
                try:
                    deck_file.opened(folder)
                except Exception:
                    vault.KEYS.pop(vault._name(folder), None)
                    vault._hide(folder)
                    raise
            except vault.WrongPassword:
                return msg("This password is not right.")
            except vault.Damaged:
                return msg("The file of this presentation is damaged and cannot be opened.")
            except (OSError, ValueError, MemoryError) as error:
                return str(error) or msg("The file of this presentation is damaged and cannot be opened.")
            return ""
        from app.widgets.password_window import PasswordWindow
        window = self._password_window = PasswordWindow(self, "Password", self._project_manifest(folder).get("name", folder.name), "Open", attempt)
        try:
            opened = bool(window.exec())
        finally:
            self._password_window = None
            window.forget()
        if opened:
            self._watch_password(folder)
        return opened

    def _watch_password(self, folder):
        self._unlocked_at[str(folder.resolve())] = time.monotonic()
        application = QApplication.instance()
        if getattr(application, "_password_timer", None) is None:
            kind = type(self)
            timer = application._password_timer = QTimer(application)
            timer.setInterval(2000)
            timer.timeout.connect(lambda: kind.lock_closed_presentations())
            application.aboutToQuit.connect(lambda: kind.lock_closed_presentations(True))
        application._password_timer.start()

    # ----- giving one
    def edit_password(self):
        if not self.active_project_path and not self.save_design_project():
            return
        folder = self.active_project_path
        has = vault.is_protected(folder)

        def give(password):
            # Saved first, so that what is protected is what is on the screen.
            if self._tab_differs() and not self.save_design_project():
                return msg("Save error")
            try:
                vault.protect(folder, password)
            except (OSError, ValueError, MemoryError) as error:
                return str(error) or msg("Save error")
            return ""
        from app.widgets.password_window import PasswordWindow
        window = self._password_window = PasswordWindow(self, "Password", "", "Change password" if has else "Set password", give, True,
                                                        (lambda: self.remove_password(folder)) if has else None)
        try:
            done = bool(window.exec())
        finally:
            self._password_window = None
            window.forget()
        if done and vault.is_protected(folder):
            self._watch_password(folder)
            self.show_status(str(msg("This presentation now opens with its password.")), 5000)

    def _tab_differs(self):
        self._save_active_project_tab_state()
        return self._tab_is_dirty(str(self._active_workspace_tab_data))

    def remove_password(self, folder):
        try:
            vault.unprotect(folder)
        except (OSError, vault.WrongPassword) as error:
            QMessageBox.warning(self, msg("Password"), str(error))
            return
        self.show_status(str(msg("The password was removed.")), 5000)

    # ----- locking again
    @classmethod
    def _editor_windows(cls):
        return [w for w in QApplication.topLevelWidgets() if isinstance(w, PasswordMixin) and hasattr(w, "workspace_tabs")]

    def _shows_presentation(self, name):
        """Whether this window still works with the presentation: a tab, a show, or live control."""
        tabs = self.workspace_tabs
        keys = [tabs.tabData(i) for i in range(tabs.count())]
        if name in keys:
            return True
        if getattr(self, "_solo_show", None) is not None or getattr(self, "_password_window", None) is not None:
            return True
        if LIVE_TAB in keys:
            live = (self._live_tab_state or {}).get("project_path") or self.active_project_path
            return bool(live) and str(Path(live).resolve()) == name
        return False

    @classmethod
    def lock_closed_presentations(cls, ending=False):
        """Presentations nobody works with any more are locked; everything of them kept in memory goes too."""
        for name in list(vault.KEYS):
            windows = [w for w in cls._editor_windows() if w.isVisible()]
            if not ending:
                if time.monotonic() - cls._unlocked_at.get(name, 0) < SETTLE or any(w._shows_presentation(name) for w in windows):
                    continue
            try:
                if not vault.lock(name):
                    continue            # a file is still in use for a moment: tried again
            except (OSError, ValueError):
                continue
            cls._unlocked_at.pop(name, None)
            for window in cls._editor_windows():
                window._forget_presentation(name)
        if not vault.KEYS and not ending:
            timer = getattr(QApplication.instance(), "_password_timer", None)
            if timer is not None:
                timer.stop()

    def _forget_presentation(self, name):
        self._project_tab_states.pop(name, None)
        self.saved_signatures.pop(name, None)
        self._closed_project_tabs[:] = [(key, {"page": "create"} if str(key) == name else state) for key, state in self._closed_project_tabs]
        if self.active_project_path and str(self.active_project_path.resolve()) == name:
            self.active_project_path = None
            self.slides, self.output_index, self.output_path = [], -1, None
            self.refresh_slide_list()
        self.refresh_recent_activity()
        self.refresh_project_list()
        self.refresh_live_project_list()

    # ----- drafts
    @staticmethod
    def protected_draft(draft, data):
        """The draft's file for a protected presentation: only its name and place are readable."""
        folder = draft.get("folder")
        if not folder or not vault.is_open(folder) or not vault.is_protected(folder):
            return None
        return json.dumps({"title": draft["title"], "index": draft["index"], "folder": folder,
                           "sealed": base64.b64encode(vault.seal_draft(folder, data)).decode("ascii")}, ensure_ascii=False).encode("utf-8")

    def restore_protected_draft(self, path, draft):
        """The presentation is opened with its password, then takes the unsaved pages."""
        folder = Path(draft["folder"])
        if not vault.is_protected(folder):
            QMessageBox.information(self, msg("Password"), msg("The presentation of this draft is no longer there."))
            return
        if not self.unlock_presentation(folder):
            return
        try:
            kept = json.loads(vault.open_draft(folder, base64.b64decode(draft["sealed"])).decode("utf-8"))
            pages = [self.unpack_page(page) for page in kept["pages"]]
        except (vault.Damaged, ValueError, KeyError, TypeError):
            QMessageBox.warning(self, msg("Password"), msg("This draft was made with another password and cannot be opened."))
            return
        self.open_project(folder)
        if self.active_project_path is None or self.active_project_path.resolve() != folder.resolve():
            return
        self.design_pages = pages
        self.project_playlist = kept.get("presentation_playlist") or []
        self.design_index = 0
        self.slide_canvas.undo_stack, self.slide_canvas.redo_stack = [], []
        self.show_design_page(max(0, min(int(kept.get("index", 0)), len(pages) - 1)))
        self.rebuild_slide_strip()
        self.recovery_paths[str(self._active_workspace_tab_data)] = path
