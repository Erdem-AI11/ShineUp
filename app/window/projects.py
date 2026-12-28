"""Creating, opening, saving and trashing projects on disk."""
import hashlib
import json
import re
import shutil
import time
import uuid
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from app import vault
from app.core import IMAGE_DIR, IMAGE_EXTENSIONS, msg, write_text_atomic
from app.graphics import motion_item, studio_action_icon
from app.widgets.media import music_path


class SlidePictures:
    """The slides' pictures of a save. A slide that is as it was at the last save keeps its picture; the others are drawn
    here one after another and written by a few helpers at once, since packing a PNG takes longer than drawing it."""

    def __init__(self, folder, manifest):
        import os
        from concurrent.futures import ThreadPoolExecutor
        self.folder = folder / "slides"
        self.known = dict(zip(manifest.get("design_keys") or [], manifest.get("design_files") or []))
        self.keys, self.names, self.stamps = [], [], {}
        self.helpers = ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) - 1)))
        self.waiting = []

    def _stamp(self, path):
        if path not in self.stamps:
            try:
                info = Path(path).stat()
                self.stamps[path] = [info.st_mtime_ns, info.st_size]
            except (OSError, ValueError):
                self.stamps[path] = None
        return self.stamps[path]

    def key(self, design):
        """Everything the picture depends on: the slide itself, the files on it, the app and its language."""
        from app.core import VERSION, current_language
        files = {value for item in design["items"] for name, value in item.items()
                 if isinstance(value, str) and value and ("path" in name or "image" in name)}
        files.add(design.get("background_image") or "")
        words = json.dumps([VERSION, current_language(), design, [[path, self._stamp(path)] for path in sorted(files) if path]],
                           sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(words.encode("utf-8", "surrogatepass")).hexdigest()[:24]

    def add(self, number, design, draw):
        key = self.key(design)
        self.keys.append(key)
        known = self.known.get(key)
        if known and (self.folder / known).is_file():
            name = f"slide-{number}-{known.rsplit('-', 1)[-1]}"
            if not (self.folder / name).exists():        # it moved to another place in the presentation
                write_bytes_atomic(self.folder / name, (self.folder / known).read_bytes())
            self.names.append(name)
            return
        from PySide6.QtGui import QImage
        image = draw().convertToFormat(QImage.Format.Format_RGB32)
        self.names.append(self.helpers.submit(self._write, number, image))
        self.waiting.append(self.names[-1])
        if len(self.waiting) > 8:                        # a drawn slide takes 8 MB until it is written
            self.waiting.pop(0).result()

    def _write(self, number, image):
        from PySide6.QtCore import QBuffer, QIODevice
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer, "PNG"):
            raise OSError("PNG")
        data = bytes(buffer.data())
        name = f"slide-{number}-{hashlib.sha256(data).hexdigest()[:20]}.png"
        if not (self.folder / name).exists():
            write_bytes_atomic(self.folder / name, data)
        return name

    def finish(self):
        try:
            return [name if isinstance(name, str) else name.result() for name in self.names]
        finally:
            self.helpers.shutdown()


def write_bytes_atomic(path, data):
    from PySide6.QtCore import QIODevice, QSaveFile
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data) or not output.commit():
        raise OSError(output.errorString())


class ProjectsMixin:
    @staticmethod
    def load_motion_paths(design,folder):
        for page in [design,*[v["page"] for v in design.get("versions",[])]]:
            if page.get("slide_audio"):
                page["slide_audio"]["path"] = str(music_path(page["slide_audio"],folder))
            for item in page.get("items",[]):
                if motion_item(item):
                    path = Path(item["path"])
                    if len(path.parts)==2 and path.parts[0]=="media":
                        item["path"] = str(folder/path)
                elif item.get("model"):
                    path = Path(item["model"]["path"])
                    if len(path.parts)==2 and path.parts[0]=="media":
                        item["model"] = {**item["model"],"path":str(folder/path)}

    @staticmethod
    def store_motion_paths(design,folder,stored):
        for page in [design,*[v["page"] for v in design.get("versions",[])]]:
            for item in page.get("items",[]):
                if item.get("model"):
                    # A copy of the 3D model goes with the presentation; its picture is in the item already.
                    if not Path(item["model"]["path"]).is_file():
                        continue
                    copy = {"type":"image","path":item["model"]["path"]}
                    ProjectsMixin.store_media(copy,folder,stored)
                    item["model"] = {**item["model"],"path":copy["path"]}
                elif motion_item(item):
                    ProjectsMixin.store_media(item,folder,stored)

    @staticmethod
    def store_media(item,folder,stored):
        """Copy the file of one item into the presentation's folder, under a name made of its content."""
        import tempfile
        source = Path(item["path"])
        media = folder/"media"
        if source.parent==media and source.is_file():
            item["path"] = "media/"+source.name
            return
        key = ("media",source)
        if key not in stored:
            media.mkdir(exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=media,delete=False) as output:
                temp = Path(output.name)
                try:
                    digest = hashlib.sha256()
                    with source.open("rb") as stream:
                        while chunk:=stream.read(1024*1024):
                            digest.update(chunk)
                            output.write(chunk)
                    output.close()
                    target = media/(digest.hexdigest()+source.suffix.lower())
                    if not target.exists():
                        temp.replace(target)
                    stored[key] = "media/"+target.name
                finally:
                    output.close()
                    temp.unlink(missing_ok=True)
        item["media_name"] = item.get("media_name",source.stem)
        item["path"] = stored[key]

    def store_page_music(self,design,folder,stored):
        import tempfile
        for state in [design,*[v["page"] for v in design.get("versions",[])]]:
            if state.get("slide_audio"):
                wrapper = {"music":state["slide_audio"]}
                self.store_page_music(wrapper,folder,stored)
                state["slide_audio"] = wrapper["music"]
            if state.get("playlist"):
                for entry in state["playlist"]:
                    wrapper = {"music":entry}
                    self.store_page_music(wrapper,folder,stored)
                    entry["path"] = wrapper["music"]["path"]
            track = state.get("music")
            if not track:
                continue
            source = music_path(track,self.active_project_path or folder)
            if source.parent==folder/"audio" and source.is_file():
                relative = "audio/"+source.name
            elif source in stored:
                relative = stored[source]
            else:
                audio = folder/"audio"
                audio.mkdir(exist_ok=True)
                with source.open("rb") as stream, tempfile.NamedTemporaryFile(dir=audio,delete=False) as temp:
                    tmp = Path(temp.name)
                    try:
                        digest = hashlib.sha256()
                        while chunk:=stream.read(1024*1024):
                            digest.update(chunk)
                            temp.write(chunk)
                        temp.close()
                        dest = audio/(digest.hexdigest()+source.suffix.lower())
                        if not dest.exists():
                            tmp.replace(dest)
                        relative = "audio/"+dest.name
                    finally:
                        temp.close()
                        tmp.unlink(missing_ok=True)
                stored[source] = relative
            state["music"] = {**track,"path":relative}

    def save_created_slide(self):
        storage_dir = self._project_slide_dir()
        filename, _ = QFileDialog.getSaveFileName(
            self,
            msg('Save presentation slide'),
            str(storage_dir / "new_slide.png"),
            msg("{0} (*.png)", msg("PNG image"))
        )
        if not filename:
            return
        destination = Path(filename)
        if destination.suffix.lower() != ".png":
            destination = destination.with_suffix(".png")
        try:
            image = self.create_slide_image(1920, 1080)
            if not image.save(str(destination), "PNG"):
                raise RuntimeError("PNG file could not be created.")
            if destination.parent.resolve() != storage_dir.resolve():
                target = storage_dir / destination.name
                number = 2
                while target.exists():
                    target = storage_dir / f"{destination.stem}_{number}.png"
                    number += 1
                shutil.copy2(destination, target)
                destination = target
            self.slides.append(destination)
            self.selected_index = len(self.slides) - 1
            self.save_active_project()
            tab_index = self.workspace_tabs.currentIndex()
            tab_data = self.workspace_tabs.tabData(tab_index) if tab_index >= 0 else None
            if isinstance(tab_data, str) and tab_data.startswith("__scratch__:"):
                self._named_drafts.add(tab_data)
                self.workspace_tabs.setTabText(tab_index, destination.stem)
                if self.active_project_path:
                    project_state = self._project_tab_states.setdefault(
                        str(self.active_project_path.resolve()), {}
                    )
                    project_state["slides"] = list(self.slides)
                    project_state["selected_index"] = self.selected_index
            self.refresh_slide_list()
            self.update_interface()
            QMessageBox.information(
                self, msg('Slide saved'),
                msg('Your slide was saved and added to the active project.')
            )
        except Exception as error:
            QMessageBox.critical(self, msg('Save error'), str(error))

    def _project_slide_dir(self):
        if self.active_project_path:
            folder = self.active_project_path / "slides"
        else:
            folder = IMAGE_DIR
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def presentation_names(self):
        """The names in use: saved presentations (not the bin) and open presentation tabs."""
        names = set()
        try:
            folders = [f for f in self.projects_dir.iterdir() if f.is_dir() and not f.name.startswith(".")]
        except OSError:
            folders = []
        for folder in folders:
            if (folder / "project.json").is_file():
                names.add(str(self._project_manifest(folder).get("name") or folder.name))
        tabs = getattr(self, "workspace_tabs", None)
        if tabs is not None:
            for index in range(tabs.count()):
                if str(tabs.tabData(index) or "").startswith("__scratch__"):
                    names.add(tabs.tabText(index))
        return {" ".join(name.split()).casefold() for name in names}

    def unique_presentation_name(self, name):
        """name, or name (2), (3)... when a presentation already has it, so two never look the same."""
        name = " ".join(str(name).split()) or str(msg("Presentation {0}", 1))
        taken = self.presentation_names()
        if name.casefold() not in taken:
            return name
        number = 2
        while f"{name} ({number})".casefold() in taken:
            number += 1
        return f"{name} ({number})"

    def _project_manifest(self, folder):
        path = folder / "project.json"
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return {"name": folder.name, "slides": []}

    def save_active_project(self):
        if not self.active_project_path:
            return
        try:
            slide_dir = self._project_slide_dir()
            names = [
                path.name for path in self.slides
                if path.is_file() and path.parent.resolve() == slide_dir.resolve()
            ]
            manifest = self._project_manifest(self.active_project_path)
            if not (self.active_project_path/"project.json").is_file() or manifest.get("slides")!=names:
                manifest.update(slides=names,edited_at=time.time())
                write_text_atomic(self.active_project_path/"project.json",
                    json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
            write_text_atomic(self.projects_dir / "last_active.json",
                json.dumps({"folder": self.active_project_path.name}, indent=2),
                encoding="utf-8",
            )
        except OSError as error:
            QMessageBox.warning(self, msg('Save error'), str(error))

    def confirm_project_removal(self,folder):
        title = self._project_manifest(folder).get("name",folder.name)
        self.confirm_library_action(msg("Move “{0}” to the Shine Up recycle bin?",title),lambda:self.trash_project(folder))

    def trash_project(self,folder):
        base = self.projects_dir.resolve()
        if folder.absolute()!=folder.resolve():
            raise OSError(str(folder))
        folder = folder.resolve()
        if folder.parent!=base or not (folder/"project.json").is_file():
            raise OSError(msg("Select a project to open."))
        if not vault.lock(folder):
            raise OSError(msg("A file of this presentation is still in use. Close it first."))
        trash = self.trash_root()
        trash.mkdir(exist_ok=True)
        entry = trash/(datetime.now().strftime("%Y%m%d%H%M%S%f")+"-"+uuid.uuid4().hex)
        entry.mkdir()
        try:
            folder.rename(entry/folder.name)
        except OSError:
            entry.rmdir()
            raise
        key = str(folder.resolve())
        index = self._project_tab_index(folder)
        if index>=0:
            self.workspace_tabs.removeTab(index)
        self._project_tab_states.pop(key,None)
        self._closed_project_tabs[:] = [entry for entry in self._closed_project_tabs if entry[0]!=key]
        if self.active_project_path and self.active_project_path.resolve()==folder.resolve():
            self.active_project_path = None
            self.slides = []
            self.output_index = -1
            self.output_path = None
            self.projector_timer.stop()
            self.projector.hide()
            self.refresh_slide_list()
            self.update_interface()
        self.home_recent = [n for n in self.home_recent if n!=folder.name]
        self.pinned_projects = [n for n in self.pinned_projects if n!=folder.name]
        self.last_pages.pop(folder.name,None)
        self.home_names.pop(folder,None)
        self.save_home_preferences()
        self.refresh_project_list()
        self.refresh_live_project_list()
        self.refresh_recent_activity()

    def create_project(self, copy_current_slides=True):
        name, accepted = QInputDialog.getText(
            self, msg('New project'), msg('Project name')
        )
        if not accepted:
            return
        name = re.sub(r'[<>:"/\|?*]+', "-", name.strip()).strip(" .-")
        if not name:
            QMessageBox.warning(self, msg('Project name'), msg('Enter a project name.'))
            return

        folder = self.projects_dir / name
        suffix = 2
        while folder.exists():
            folder = self.projects_dir / f"{name}_{suffix}"
            suffix += 1
        slide_dir = folder / "slides"
        slide_dir.mkdir(parents=True)

        copied = []
        excluded = {
            "shineuplogo.png", "s.png", "sparkle.jpeg", "s-before-sphere.png",
            "s-before-edge-clean.png", "s-white-background.png",
        }
        try:
            for source in (self.slides if copy_current_slides else []):
                if not source.is_file() or source.name.lower() in excluded:
                    continue
                target = slide_dir / source.name
                number = 2
                while target.exists():
                    target = slide_dir / f"{source.stem}_{number}{source.suffix}"
                    number += 1
                shutil.copy2(source, target)
                copied.append(target)
            self.active_project_path = folder
            self.slides = copied
            self.selected_index = 0
            self.output_index = -1
            self.output_path = None
            self.held = False
            self.is_black = False
            write_text_atomic(folder / "project.json",
                json.dumps({"name": name, "slides": [p.name for p in copied]},
                           ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.save_active_project()
            self.refresh_project_list()
            self.refresh_slide_list()
            self.update_interface()
            self.slide_canvas.items.clear()
            self.slide_canvas.selected = -1
            self.slide_canvas.background = QColor(self.settings_default_color)
            self.slide_canvas.update()
            self.ensure_project_tab(folder, select=True)
            self._apply_project_tab_state(folder)
            self.animate_page_entry(self.create_page)
        except OSError as error:
            QMessageBox.critical(self, msg('Project creation error'), str(error))

    def open_project_item(self, item):
        if item is not None:
            self.open_project(Path(item.data(Qt.ItemDataRole.UserRole)))

    def open_project(self, folder, destination="create", _from_tab=False, _animate=True, screens=None):
        try:
            folder = Path(folder).resolve()
            if destination == "live" and folder.parent == self.projects_dir.resolve() and not self.unlock_presentation(folder):
                return None
            if destination == "live" and not _from_tab and self.live_window:
                self.select_live_tab()
            if destination == "live" and not self.live_window:
                return self.launch_live_presentation(folder, screens)
            if destination != "live" and not _from_tab:
                for window in QApplication.topLevelWidgets():
                    if isinstance(window, type(self)) and window is not self and window.isVisible():
                        owner_index = window._project_tab_index(folder)
                        if owner_index >= 0:
                            window.workspace_tabs.setCurrentIndex(owner_index)
                            if window.isMinimized():
                                window.showNormal()
                            window.raise_()
                            window.activateWindow()
                            return
                existing_tab = self._project_tab_index(folder)
                if existing_tab >= 0:
                    self.workspace_tabs.setCurrentIndex(existing_tab)
                    return
            if not _from_tab:
                self._save_active_project_tab_state()
            if folder.parent != self.projects_dir.resolve():
                raise ValueError(msg("Select a folder inside Projects."))
            if not self.unlock_presentation(folder):
                return
            if _animate:
                self.show_menu_loading("Opening presentation")
                self.loading_checkpoint()
            manifest = self._project_manifest(folder)
            slide_dir = folder / "slides"
            slide_dir.mkdir(parents=True, exist_ok=True)
            entries = manifest.get("slides", [])
            if entries or "design_pages" in manifest:
                slides = [
                    slide_dir / Path(entry).name for entry in entries
                    if isinstance(entry, str) and Path(entry).name == entry
                    and (slide_dir / entry).is_file()
                ]
            else:
                slides = sorted(
                    (p for p in slide_dir.iterdir()
                     if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS),
                    key=lambda p: p.name.lower(),
                )
            self.active_project_path = folder
            self.slides = slides
            self.selected_index = 0
            self.output_index = -1
            self.output_path = None
            self.held = False
            self.is_black = False
            self.projector.hide()
            self.projector.set_image(None)
            self.current_view.set_image(None)
            self.next_view.set_image(None)
            self.save_active_project()
            self.refresh_project_list()
            self.refresh_slide_list()
            self.update_interface()
            if not _from_tab and destination != "live":
                self.ensure_project_tab(folder, select=True)
            self.loading_checkpoint()
            self._apply_project_tab_state(folder)
            self.loading_checkpoint()
            self.remember_home_project(folder)
            if _animate:
                if destination == "live":
                    if _from_tab:
                        self.animate_page_entry(self.live_page)
                    else:
                        self.enter_live_control(screens)
                else:
                    self.animate_page_entry(self.create_page)
        except (OSError, ValueError) as error:
            self.hide_menu_loading()
            QMessageBox.critical(self, msg('Project open error'), str(error))
        finally:
            if _animate:
                self.hide_menu_loading()

    def first_slide_title(self):
        """The words of the first slide's title (its largest text), if it has one."""
        import html as _html
        from app.themes import infer_role
        pages = self.capture_design_page() if getattr(self, "design_pages", None) else []
        items = [item for item in (pages[0]["items"] if pages else []) if item.get("type", "text") == "text"]
        titles = [item for item in items if infer_role(item) == "title"] or items
        if not titles:
            return ""
        best = max(titles, key=lambda item: item.get("font", 32))
        text = re.sub(r"<[^>]+>", " ", str(best.get("text", "")))
        return " ".join(_html.unescape(text).split())[:80]

    def save_design_project(self):
        if self.__dict__.get("_saving"):
            return False
        self._saving = True
        try:
            return self._save_design_project()
        finally:
            self._saving = False
            self.hide_menu_loading()

    def _save_design_project(self):
        recovery_key = str(self._active_workspace_tab_data)
        self.slide_canvas.finish_inline_edit()
        self.finish_tab_rename()
        folder = self.active_project_path
        new = folder is None
        if new:
            tab_name = self.workspace_tabs.tabText(self.workspace_tabs.currentIndex())
            if recovery_key in self._user_named_drafts and tab_name.strip():
                name = tab_name
            else:
                # The first save asks the name: the first slide's title, or the tab's provisional name.
                from app.widgets.name_dialog import ask_presentation_name
                name = ask_presentation_name(self, self.first_slide_title() or tab_name or msg("Untitled presentation"))
            if not name or not name.strip():
                return False
            name = " ".join(name.split())
            safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name.strip()).strip(". ") or "Project"
            folder = self.projects_dir / safe
            count = 2
            while folder.exists():
                folder = self.projects_dir / f"{safe}_{count}"
                count += 1
        try:
            vault.before_save(folder)
            (folder / "slides").mkdir(parents=True, exist_ok=True)
            manifest = self._project_manifest(folder)
            before = {key: manifest.get(key) for key in ("design_pages", "presentation_playlist", "edited_at")}
            from app.window.zoom_link import refresh_all
            refresh_all(self)
            pages = self.capture_design_page()
            designs, filenames, stored = [], [], {}
            pictures = SlidePictures(folder, manifest)
            self.show_menu_loading("Saving")             # seen only when it takes a while
            stored_playlist = deepcopy(self.project_playlist)
            for entry in stored_playlist:
                wrapper = {"music":entry}
                self.store_page_music(wrapper,folder,stored)
                entry["path"] = wrapper["music"]["path"]
            for number,page in enumerate(pages,1):
                page.setdefault("cue_id",uuid.uuid4().hex)
                designs.append({"skipped":page.get("skipped",False),**deepcopy(self.page_metadata(page)),"background":page["background"].name(),"background_image":page.get("background_image",""),"items":[
                    {key:(v.name(QColor.NameFormat.HexArgb) if isinstance(v,QColor) else v)
                     for key,v in item.items()} for item in page["items"]]})
                designs[-1].pop("music",None)
                designs[-1].pop("playlist",None)
                self.store_page_music(designs[-1],folder,stored)
                self.store_motion_paths(designs[-1],folder,stored)
                pictures.add(number, designs[-1], lambda page=page: self.render_design_page(page,1920,1920))
                self.loading_checkpoint()
            filenames = pictures.finish()
            old = manifest.get("design_files",[])
            extra = [name for name in manifest.get("slides",[]) if name not in old] if "design" in manifest else []
            playback = [name for name,page in zip(filenames,pages) if not page.get("skipped")]
            manifest["edited_at"] = time.time()
            manifest.update(design=designs[0],design_pages=designs,design_files=filenames,design_keys=pictures.keys,
                            slides=playback+extra,presentation_playlist=stored_playlist)
            if new:
                manifest["name"] = name
            manifest.setdefault("name", folder.name)
            from PySide6.QtCore import QSaveFile, QIODevice
            out = QSaveFile(str(folder / "project.json"))
            data = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
            if not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(data)!=len(data) or not out.commit():
                raise OSError(out.errorString())
            from app import deck_history
            deck_history.saved(folder, before, manifest)
            self.project_playlist = stored_playlist
            for page,design in zip(pages,designs):
                page.pop("music",None)
                page.pop("playlist",None)
                for field in ("music","playlist","slide_audio","versions"):
                    if field in design: page[field] = design[field]
            if new:
                old_key = self._active_workspace_tab_data
                index = self.workspace_tabs.currentIndex()
                self.active_project_path = folder
                self.workspace_tabs.setTabText(index, manifest["name"])
                self.workspace_tabs.setTabData(index, str(folder.resolve()))
                self._active_workspace_tab_data = str(folder.resolve())
                self._scratch_tab_states.pop(old_key, None)
                self._user_named_drafts.discard(old_key)
                self._draft_numbers.pop(old_key, None)
                self.together_moved(old_key, self._active_workspace_tab_data)
            self.remember_design_page()
            self.remember_home_project(folder)
            self.slides = [folder/"slides"/name for name in manifest["slides"]]
            self.remove_stale_slide_images(folder, set(manifest["slides"]) | set(filenames))
            vault.sealed(folder)
            self.selected_index = min(sum(not p.get("skipped") for p in pages[:self.design_index]),max(0,len(self.slides)-1))
            self.refresh_slide_list()
            self.update_interface()
            self._save_active_project_tab_state()
            self.refresh_project_list()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, msg("Save error"), str(error))
            return False
        self.project_save_button.setIcon(studio_action_icon("check", "#b9e6c9"))
        saved_key = str(self._active_workspace_tab_data)
        if recovery_key != saved_key:
            self.saved_signatures.pop(recovery_key, None)
        self._record_saved_signature(saved_key, force=True)
        self.discard_recovery_copy(recovery_key)
        self.discard_recovery_copy(saved_key)
        self.save_feedback_timer.start(1000)
        self.schedule_cloud_backup(folder)
        return True

    def remove_stale_slide_images(self, folder, keep):
        """Delete generated slide PNGs that the saved manifest no longer lists."""
        in_use = set()
        for window in QApplication.topLevelWidgets():
            if not isinstance(window, type(self)):
                continue
            states = [state for key, state in window._project_tab_states.items()
                      if window is not self or key != str(folder.resolve())]
            states.append(window._live_tab_state or {})
            if window is not self:
                states.append({"slides": window.slides})
            for state in states:
                in_use.update(str(Path(p).resolve()) for p in state.get("slides", []))
        for path in (folder / "slides").glob("slide-*.png"):
            if (path.name in keep or not re.fullmatch(r"slide-\d+-[0-9a-f]{20}\.png", path.name)
                    or str(path.resolve()) in in_use):
                continue
            try:
                path.unlink()
            except OSError:
                pass

    def save_project_from_page(self):
        if self.pages.currentWidget() is self.create_page:
            self.save_design_project()
            return
        if not self.active_project_path:
            QMessageBox.information(
                self, msg('Save project'), msg('Create or open a project first.')
            )
            return
        self.save_active_project()
        self.refresh_project_list()
        QMessageBox.information(self, msg('Save project'), msg('Project saved.'))
