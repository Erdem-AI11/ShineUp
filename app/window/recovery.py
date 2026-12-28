"""Unsaved-change tracking, crash-recovery drafts and update-time backups."""
import json
import time
import uuid
from pathlib import Path

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QMessageBox

from app.core import msg
from app.widgets.media import music_path


LONG = 4096        # texts longer than this are pictures kept inside the presentation


def _short(value, replace):
    """The same data with every long text put through replace(text)."""
    if isinstance(value, str):
        return replace(value) if len(value) > LONG else value
    if isinstance(value, dict):
        return {key: _short(entry, replace) for key, entry in value.items()}
    if isinstance(value, (list, tuple)):
        return [_short(entry, replace) for entry in value]
    return value


def _mark(text):
    # Python works a text's hash out once and keeps it, so an unchanged picture costs nothing.
    return f"#{len(text)}:{hash(text)}"


_seen_plain = {}


def _plain(mark, text):
    """Whether JSON writes the text just as it is; looked through once for each picture."""
    if mark not in _seen_plain:
        if len(_seen_plain) > 500:
            _seen_plain.clear()
        _seen_plain[mark] = text.isascii() and '"' not in text and "\\" not in text and text.isprintable()
    return _seen_plain[mark]


def json_pieces(value, default):
    """The data as JSON, in pieces of bytes. Pictures go in as they are: looking through many
    megabytes of them for letters to escape held up the whole window."""
    token, texts = uuid.uuid4().hex, []

    def keep(text):
        if not _plain(_mark(text), text):
            return text
        texts.append(text)
        return token
    # Lists and dictionaries are written in the order they are walked, so the texts come back in order.
    parts = json.dumps(_short(value, keep), ensure_ascii=False, default=default).split(token)
    pieces = [parts[0].encode("utf-8")]
    for text, part in zip(texts, parts[1:]):
        pieces += [text.encode("ascii"), part.encode("utf-8")]
    return pieces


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
                draft = {"title": window.workspace_tabs.tabText(index),
                    "index": state.get("design_index", 0),
                    "pages": [window.page_metadata(p) | window.snapshot_page(p) for p in state["design_pages"]],
                    "presentation_playlist": state.get("project_playlist", []),
                    "folder": "" if str(key).startswith("__scratch__:") else str(key)}
                data = json.dumps(draft, ensure_ascii=False).encode("utf-8")
                data = window.protected_draft(draft, data) or data
                output = QSaveFile(str(path))
                if not output.open(QIODevice.WriteOnly) or output.write(data) != len(data) or not output.commit():
                    raise OSError("Could not back up presentation")

    @staticmethod
    def _json_value(value):
        return value.name(QColor.NameFormat.HexArgb) if isinstance(value, QColor) else str(value)

    def _pages_signature(self, pages, playlist):
        # Content only: navigation, selection and undo history do not make a document unsaved.
        shown = [self.page_metadata(p) | self.snapshot_page(p) for p in pages]
        for page in shown:
            for item in page["items"]:
                item.pop("uid", None)       # only names the object while it is edited together
        return json.dumps(_short({"pages": shown,
                                  "playlist": playlist}, _mark), sort_keys=True, ensure_ascii=False,
                          default=self._json_value)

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
        signature = self._pages_signature(pages, self.project_playlist)
        if key in self.saved_signatures and signature == self.saved_signatures[key]:
            self.discard_recovery_copy(key)
            return
        title = self.workspace_tabs.tabText(self.workspace_tabs.currentIndex())
        folder = str(self.active_project_path or "")
        written = (signature, title, self.design_index, folder)
        if self.recovery_last.get(key) == written:
            return
        path = self.recovery_paths.setdefault(key, self.recovery_dir / (uuid.uuid4().hex + ".json"))
        draft = {"title": title, "index": self.design_index,
                 "pages": [self.page_metadata(p) | self.snapshot_page(p) for p in pages],
                 "presentation_playlist": self.project_playlist, "folder": folder}
        pieces = json_pieces(draft, self._json_value)
        locked = self.protected_draft(draft, b"".join(pieces))
        if locked is not None:
            pieces = [locked]
        from PySide6.QtCore import QSaveFile, QIODevice
        try:
            self.recovery_dir.mkdir(parents=True, exist_ok=True)
            out = QSaveFile(str(path))
            if not out.open(QIODevice.WriteOnly) or any(out.write(piece)!=len(piece) for piece in pieces) \
                    or not out.commit():
                raise OSError(out.errorString())
            self.recovery_last[key] = written
        except OSError as error:
            self.show_status(str(error), 5000)

    @staticmethod
    def _draft_is_empty(draft):
        return not draft.get("presentation_playlist") and all(
            not (p.get("items") or p.get("background_image") or p.get("music")
                 or p.get("playlist") or p.get("slide_audio"))
            and str(p.get("background", "")).lower() in ("#ffffffff", "#ffffff")
            for p in draft["pages"])

    def recover_drafts(self):
        self.prune_hidden_drafts()
        candidates = {}
        copies = {}
        for path in self.recovery_dir.glob("*.json"):
            if path in self.recovery_paths.values():
                continue
            try:
                draft = json.loads(path.read_text(encoding="utf8"))
                if "sealed" not in draft and self._draft_is_empty(draft):
                    path.unlink(missing_ok=True)
                    continue
                index = int(draft["index"])
                pages = page = None                # a protected presentation's stay unread until its password is written
                if "sealed" not in draft:
                    pages = [self.unpack_page(p) for p in draft["pages"]]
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
        # One card for each draft, newest first. "Don't show again" hides only that draft: its
        # file is set aside (not deleted at once) and the others are still offered.
        choices = sorted(candidates.values(), key=lambda entry: entry[0], reverse=True)
        for number, entry in enumerate(choices, 1):
            answer = self.ask_recover_draft(entry[-1], entry[0], number, len(choices))
            if answer == "recover":
                self.restore_draft(entry, candidates, copies)
            elif answer == "hide":
                self.hide_draft(entry[1], copies.get(next(s for s, e in candidates.items() if e[1] == entry[1]), []))

    def hide_draft(self, path, copies=()):
        """Never offer this draft again. The file is kept for a while, then removed with the
        other set-aside drafts (see prune_hidden_drafts)."""
        for copy in {path, *copies}:
            try:
                copy.replace(copy.with_suffix(".hidden"))
            except OSError:
                pass

    def prune_hidden_drafts(self, days=30):
        limit = time.time() - days * 86400
        for path in self.recovery_dir.glob("*.hidden"):
            try:
                if path.stat().st_mtime < limit:
                    path.unlink(missing_ok=True)
            except OSError:
                pass

    def ask_recover_draft(self, title, modified, number=1, count=1):
        """Recover, Not now (asked again next time) or Don't show again (for this draft only)."""
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton
        from app.import_dialogs import _Card
        dialog = _Card(self, 440)
        layout = dialog.body_layout((26, 22, 26, 20))
        heading = QLabel(str(msg("Unsaved presentation")) + (f"  ·  {number} / {count}" if count > 1 else ""))
        heading.setObjectName("cardTitle")
        layout.addWidget(heading)
        layout.addSpacing(10)
        name = QLabel(title or str(msg("Untitled presentation")))
        name.setObjectName("cardFile")
        name.setWordWrap(True)
        layout.addWidget(name)
        layout.addSpacing(2)
        when = QLabel(str(msg("Last change: {0}", time.strftime("%d.%m.%Y %H:%M", time.localtime(modified)))))
        when.setObjectName("cardMuted")
        layout.addWidget(when)
        layout.addSpacing(10)
        note = QLabel(str(msg("Shine Up closed before this presentation was saved. Its last draft can be opened again.")))
        note.setObjectName("cardMuted")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addSpacing(20)
        row = QHBoxLayout()
        row.setSpacing(8)
        answer = {"value": "later"}
        def button(text, kind, value):
            b = QPushButton(str(msg(text)))
            b.setObjectName(kind)
            b.clicked.connect(lambda: (answer.update(value=value), dialog.accept()))
            return b
        hide = button("Don't show again", "cardSecondary", "hide")
        hide.setToolTip(str(msg("Only this presentation is no longer offered")))
        row.addWidget(hide)
        row.addStretch()
        row.addWidget(button("Not now", "cardSecondary", "later"))
        recover = button("Recover", "cardPrimary", "recover")
        recover.setDefault(True)
        row.addWidget(recover)
        layout.addLayout(row)
        dialog.exec()
        return answer["value"]

    def restore_draft(self, entry, candidates, copies):
        _, path, draft, pages, index, page, _ = entry
        if pages is None:
            self.restore_protected_draft(path, draft)
            return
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
