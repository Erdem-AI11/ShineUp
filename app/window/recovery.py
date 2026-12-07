"""Unsaved-change tracking, crash-recovery drafts and update-time backups."""
import json
import time
import uuid
from pathlib import Path

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from app.core import msg
from app.widgets.media import music_path


class RecoveryMixin:
    def prepare_update_install(self):
        from PySide6.QtCore import QSaveFile, QIODevice
        for window in QApplication.topLevelWidgets():
            if not isinstance(window, type(self)):
                continue
            window._save_active_project_tab_state()
            for index in range(1, window.workspace_tabs.count()):
                key = window.workspace_tabs.tabData(index)
                state = window._scratch_tab_states.get(key) or window._project_tab_states.get(key)
                if not state or not state.get("design_pages") or not window._tab_is_dirty(key):
                    continue
                path = window.recovery_paths.setdefault(str(key), window.recovery_dir / (uuid.uuid4().hex + ".json"))
                window.recovery_dir.mkdir(parents=True, exist_ok=True)
                data = json.dumps({"title": window.workspace_tabs.tabText(index),
                    "index": state.get("design_index", 0),
                    "pages": [window.page_metadata(p) | window.snapshot_page(p) for p in state["design_pages"]],
                    "presentation_playlist": state.get("project_playlist", []),
                    "folder": "" if str(key).startswith("__scratch__:") else str(key)}, ensure_ascii=False).encode("utf-8")
                output = QSaveFile(str(path))
                if not output.open(QIODevice.WriteOnly) or output.write(data) != len(data) or not output.commit():
                    raise OSError("Could not back up presentation")

    @staticmethod
    def _json_value(value):
        return value.name(QColor.NameFormat.HexArgb) if isinstance(value, QColor) else str(value)

    def _pages_signature(self, pages, playlist):
        # Content only: navigation, selection and undo history do not make a document unsaved.
        return json.dumps({"pages": [self.page_metadata(p) | self.snapshot_page(p) for p in pages],
                           "playlist": playlist}, sort_keys=True, ensure_ascii=False, default=self._json_value)

    def _record_saved_signature(self, key, force=False):
        key = str(key)
        if force or key not in self.saved_signatures:
            self.saved_signatures[key] = self._pages_signature(self.capture_design_page(), self.project_playlist)

    def _tab_is_dirty(self, key):
        key = str(key)
        if key not in self.saved_signatures:
            return False
        state = self._scratch_tab_states.get(key) or self._project_tab_states.get(key) or {}
        pages = state.get("design_pages")
        if not pages:
            return False
        return self._pages_signature(pages, state.get("project_playlist", [])) != self.saved_signatures[key]

    def discard_recovery_copy(self, key):
        key = str(key)
        self.recovery_last.pop(key, None)
        path = self.recovery_paths.pop(key, None)
        if path:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def ask_save_changes(self, keys):
        """Return True to save, False to discard, None to cancel."""
        tabs = self.workspace_tabs
        names = [tabs.tabText(i) for i in range(1, tabs.count()) if tabs.tabData(i) in keys]
        if len(names) == 1:
            text = msg("Save changes to “{0}” before closing?", names[0])
        else:
            text = msg("{0} presentations have unsaved changes. Save them before closing?", len(names))
        box = QMessageBox(QMessageBox.Icon.Warning, msg("Unsaved changes"), text,
                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                          | QMessageBox.StandardButton.Cancel, self)
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        if len(names) > 1:
            box.setInformativeText("\n".join(names))
        box.exec()
        clicked = box.clickedButton()
        result = (True if clicked is box.button(QMessageBox.StandardButton.Save)
                  else False if clicked is box.button(QMessageBox.StandardButton.Discard) else None)
        box.deleteLater()
        return result

    def save_workspace_tabs(self, keys):
        """Save each tab in turn; False if any save was cancelled or failed."""
        tabs = self.workspace_tabs
        for key in keys:
            index = next((i for i in range(1, tabs.count()) if tabs.tabData(i) == key), -1)
            if index < 0:
                continue
            if tabs.currentIndex() != index:
                tabs.setCurrentIndex(index)
            elif self._active_workspace_tab_data != key:
                self.on_workspace_tab_changed(index)
            self.pages.setCurrentWidget(self.create_page)
            if not self.save_design_project():
                return False
        return True

    def save_recovery_copy(self):
        if QApplication.activeModalWidget() or self.pages.currentWidget() is not self.create_page or not self.design_pages:
            return
        key = str(self._active_workspace_tab_data)
        pages = self.capture_design_page()
        if key in self.saved_signatures and self._pages_signature(pages, self.project_playlist) == self.saved_signatures[key]:
            self.discard_recovery_copy(key)
            return
        path = self.recovery_paths.setdefault(key, self.recovery_dir / (uuid.uuid4().hex + ".json"))
        pages = [self.page_metadata(p) | self.snapshot_page(p) for p in pages]
        data = json.dumps({"title":self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()),
                           "index":self.design_index, "pages":pages,
                           "presentation_playlist":self.project_playlist,
                           "folder":str(self.active_project_path or "")}, ensure_ascii=False,
                          default=lambda value: value.name(QColor.HexArgb) if isinstance(value,QColor) else str(value)).encode()
        if self.recovery_last.get(key) == data:
            return
        from PySide6.QtCore import QSaveFile, QIODevice
        try:
            self.recovery_dir.mkdir(parents=True, exist_ok=True)
            out = QSaveFile(str(path))
            if not out.open(QIODevice.WriteOnly) or out.write(data)!=len(data) or not out.commit():
                raise OSError(out.errorString())
            self.recovery_last[key] = data
        except OSError as error:
            self.statusBar().showMessage(str(error), 5000)

    @staticmethod
    def _draft_is_empty(draft):
        return not draft.get("presentation_playlist") and all(
            not (p.get("items") or p.get("background_image") or p.get("music")
                 or p.get("playlist") or p.get("slide_audio"))
            and str(p.get("background", "")).lower() in ("#ffffffff", "#ffffff")
            for p in draft["pages"])

    def recover_drafts(self):
        candidates = {}
        copies = {}
        for path in self.recovery_dir.glob("*.json"):
            if path in self.recovery_paths.values():
                continue
            try:
                draft = json.loads(path.read_text(encoding="utf8"))
                if self._draft_is_empty(draft):
                    path.unlink(missing_ok=True)
                    continue
                pages = [self.unpack_page(p) for p in draft["pages"]]
                index = int(draft["index"])
                page = pages[index]
                title = str(draft["title"])
                modified = path.stat().st_mtime
                signature = json.dumps(draft, sort_keys=True)
            except (ValueError, KeyError, IndexError, TypeError, AttributeError, OSError):
                continue
            copies.setdefault(signature, []).append(path)
            if signature not in candidates or modified > candidates[signature][0]:
                candidates[signature] = (modified, path, draft, pages, index, page, title)
        if not candidates:
            return
        choices = sorted(candidates.values(), key=lambda entry: entry[0], reverse=True)
        selected = 0
        if len(choices) == 1:
            if QMessageBox.question(self, msg("Recover draft"), choices[0][-1] + " — " + str(msg("Recover draft")) + "?") != QMessageBox.Yes:
                return
        else:
            labels = [f"{n}. {entry[-1]}  ·  {time.strftime('%d.%m.%Y %H:%M', time.localtime(entry[0]))}" for n, entry in enumerate(choices, 1)]
            label, accepted = QInputDialog.getItem(self, msg("Recover draft"), msg("Recover draft"), labels, 0, False)
            if not accepted:
                return
            selected = labels.index(label)
        _, path, draft, pages, index, page, _ = choices[selected]
        folder = draft.get("folder")
        self.create_scratch_tab({"design_pages":pages,"design_index":index,"canvas_items":page["items"],
            "canvas_background":page["background"],"canvas_background_image":page.get("background_image",""),
            "project_playlist":draft.get("presentation_playlist",self.presentation_tracks({"design_pages":pages})),
            "project_path":None},title=draft["title"])
        if folder and Path(folder).is_dir():
            for p in pages:
                self.load_motion_paths(p,Path(folder))
                for entry in p.get("playlist",[]):
                    entry["path"] = str(music_path(entry,Path(folder)))
                track = p.get("music")
                if track and track.get("path"):
                    track["path"] = str(music_path(track,Path(folder)))
            for entry in self.project_playlist:
                entry["path"] = str(music_path(entry,Path(folder)))
            self.show_design_page(index)
        key = str(self._active_workspace_tab_data)
        self.saved_signatures[key] = None
        self.recovery_paths[key] = path
        # Identical older copies of the recovered draft are redundant.
        for copy in copies.get(next(s for s, entry in candidates.items() if entry[1] == path), []):
            if copy != path:
                try:
                    copy.unlink(missing_ok=True)
                except OSError:
                    pass
