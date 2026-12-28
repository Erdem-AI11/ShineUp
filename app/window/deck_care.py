"""A presentation whose file was damaged is not shown as bare pictures and written over: it comes back from its versions.
And a copy of a presentation, from the lists."""
import json
import re
import shutil
import time
import uuid
from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from app import deck_file, deck_history, vault
from app.core import msg, write_text_atomic

DAMAGED = "project.damaged.json"


def read_manifest(folder):
    """project.json, or None when it is there and cannot be read."""
    path = Path(folder) / "project.json"
    if not path.is_file():
        return {}
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise
    except (ValueError, RecursionError):
        return None
    pages = manifest.get("design_pages", []) if isinstance(manifest, dict) else None
    return manifest if isinstance(pages, list) and all(isinstance(page, dict) for page in pages) else None


def name_in(folder):
    """The name, out of a file that cannot be read as a whole any more."""
    try:
        text = (Path(folder) / "project.json").read_bytes().decode("utf-8", "replace")
        found = re.search(r'^  "name": ("(?:[^"\\]|\\.)*")', text, re.M)
        return json.loads(found[1]) if found else Path(folder).name
    except (OSError, ValueError):
        return Path(folder).name


def newest_version(folder):
    """(version, what it holds) of the newest one that is whole, or None."""
    for version in deck_history.versions(folder):
        try:
            held = deck_history.load(version)
        except ValueError:
            continue
        if held["design_pages"]:
            return version, held
    return None


def bring_back(folder, held):
    """The presentation as that version had it. The damaged file is kept beside it."""
    folder = Path(folder)
    name = name_in(folder)
    pictures = {int(found[1]): one.name for one in sorted((folder / "slides").glob("slide-*.png"), key=lambda one: one.stat().st_mtime)
                if (found := re.match(r"slide-(\d+)-", one.name))}
    shutil.copy2(folder / "project.json", folder / DAMAGED)
    vault.before_save(folder)
    write_text_atomic(folder / "project.json", json.dumps(
        {"name": name, "edited_at": time.time(), "slides": [pictures[n] for n in sorted(pictures) if n <= len(held["design_pages"])],
         "design": held["design_pages"][0], **held}, ensure_ascii=False, indent=2))
    vault.sealed(folder)


def copy_folder(folder, projects, name):
    """The whole presentation once more, as one of its own; one with a password stays encrypted."""
    folder, projects = Path(folder), Path(projects)
    hold = projects / deck_file.HOLD / uuid.uuid4().hex
    try:
        if vault.is_protected(folder):
            for relative, data in vault.locked_files(folder):
                (hold / relative).parent.mkdir(parents=True, exist_ok=True)
                (hold / relative).write_bytes(data)
        else:
            shutil.copytree(folder, hold, ignore=shutil.ignore_patterns("*.tmp", "*.lock", DAMAGED))
        manifest = json.loads((hold / "project.json").read_text(encoding="utf-8"))
        manifest["edited_at"] = time.time()
        (hold / "project.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        return deck_file.settle(hold, projects, name, uuid.uuid4().hex, bool(deck_file.mark_of(folder).get("unread")))
    except BaseException:
        shutil.rmtree(hold, ignore_errors=True)
        raise


class DeckCareMixin:
    def presentation_whole(self, folder):
        """True when its file can be read. If not, the person is told, and it can come back as it was last saved."""
        from app.window.deck_history_window import clock_text
        try:
            if read_manifest(folder) is not None:
                return True
        except OSError as error:
            QMessageBox.warning(self, msg("Project open error"), str(error))
            return False
        self.hide_menu_loading()
        found = newest_version(folder)
        if found is None:
            QMessageBox.warning(self, name_in(folder), msg("The file of this presentation is damaged and cannot be opened."))
            return False
        version, held = found
        box = QMessageBox(QMessageBox.Icon.Warning, name_in(folder), msg("The file of this presentation is damaged."),
                          QMessageBox.StandardButton.Cancel, self)
        box.setInformativeText(msg("It can come back as it was saved: {0}, {1} slides.", clock_text(version.at), version.count))
        restore = box.addButton(msg("Restore version"), QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(restore)
        box.exec()
        chosen = box.clickedButton() is restore
        box.deleteLater()
        if not chosen:
            return False
        try:
            bring_back(folder, held)
        except OSError as error:
            QMessageBox.warning(self, msg("Project open error"), str(error))
            return False
        return True

    def duplicate_presentation(self, folder):
        folder = Path(folder)
        if self._project_tab_index(folder) >= 0:
            self.open_project(folder)                 # with what was changed in its tab
            if self._tab_differs() and not self.save_design_project():
                return
        if not vault.needs_password(folder) and not self.presentation_whole(folder):
            return
        name = self.unique_presentation_name(self._project_manifest(folder).get("name") or folder.name)
        try:
            new = copy_folder(folder, self.projects_dir, name)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, msg("Save error"), str(error))
            return
        self.remember_home_project(new)
        self.refresh_project_list()
        self.refresh_recent_activity()
        self.show_status(str(msg("Copy made: {0}", name)))
