"""Workspace tabs: switching, per-tab editor state, closing, reopening, detaching."""
import json
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QLineEdit, QMessageBox, QTabBar

from app import design
from app.core import LIVE_TAB, UPDATE_TAB, menu_caption, msg, presentation_menu, write_text_atomic


class _RenameEditorKeys(QObject):
    """Enter keeps the new tab name, Esc restores the old one."""

    def __init__(self, editor, commit, cancel):
        super().__init__(editor)
        self.commit, self.cancel = commit, cancel

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.commit()
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.cancel()
                return True
        elif event.type() == QEvent.Type.FocusOut:
            self.commit()
        return False


class TabsMixin:
    def open_workspace_home(self):
        # Run after the tab-strip click has completed so the hidden Home
        # document tab cannot consume the click without changing the page.
        def show_home():
            tabs = self.workspace_tabs
            if any(tabs.tabData(i) == self._active_workspace_tab_data for i in range(1, tabs.count())):
                self._save_active_project_tab_state()     # or the changes on the canvas would be gone on coming back
            self._tab_switching = True
            try:
                self._active_workspace_tab_data = "__home__"
                self.workspace_tabs.setCurrentIndex(0)
                self.pages.setCurrentWidget(self.home_page)
            finally:
                self._tab_switching = False
        QTimer.singleShot(0, show_home)

    def keep_home_tab_first(self, _from_index, _to_index):
        if self.workspace_tabs.count() and self.workspace_tabs.tabData(0) != "__home__":
            home_index = next(
                (index for index in range(self.workspace_tabs.count())
                 if self.workspace_tabs.tabData(index) == "__home__"), None
            )
            if home_index is not None:
                self.workspace_tabs.blockSignals(True)
                self.workspace_tabs.moveTab(home_index, 0)
                self.workspace_tabs.blockSignals(False)
        self.home_tab_index = 0

    def _project_tab_index(self, folder):
        if folder is None:
            return -1
        target = str(Path(folder).resolve())
        for index in range(1, self.workspace_tabs.count()):
            value = self.workspace_tabs.tabData(index)
            if value == target:
                return index
        return -1

    def next_draft_number(self):
        used = {self.workspace_tabs.tabText(index) for index in range(self.workspace_tabs.count())}
        number = 1
        while msg("Presentation {0}", number) in used:
            number += 1
        return number

    def create_scratch_tab(self, state, select=True, title=None):
        number = None
        if not title:
            number = self.next_draft_number()
            title = msg("Presentation {0}", number)
        if select:
            self._save_active_project_tab_state()
        self._scratch_tab_counter += 1
        key = f"__scratch__:{self._scratch_tab_counter}"
        self._scratch_tab_states[key] = state
        if number is not None:
            self._draft_numbers[key] = number
        index = self.workspace_tabs.addTab(title)
        self.workspace_tabs.setTabData(index, key)
        if select:
            self._tab_switching = True
            try:
                self.workspace_tabs.setCurrentIndex(index)
                self._active_workspace_tab_data = key
            finally:
                self._tab_switching = False
            self._restore_editor_state(state)
            if "_saved_signature" in state:
                self.saved_signatures[key] = state.pop("_saved_signature")
            else:
                self._record_saved_signature(key)
            self.animate_page_entry(self.create_page)
        return key

    def rename_workspace_tab(self, index):
        """Edit a presentation tab's name in place, right on the tab."""
        tabs = self.workspace_tabs
        if not 0 < index < tabs.count() or tabs.tabData(index) in (LIVE_TAB, UPDATE_TAB, "__home__"):
            return None
        self.finish_tab_rename()
        key = tabs.tabData(index)
        rect = tabs.tabRect(index)
        close = tabs.tabButton(index, QTabBar.ButtonPosition.RightSide)
        right = close.geometry().left() - 2 if close is not None and close.isVisible() else rect.right() - 6
        editor = QLineEdit(tabs)
        editor.setObjectName("tabRenameEditor")
        editor.setText(tabs.tabText(index))
        editor.setMaxLength(80)
        editor.selectAll()
        light = getattr(self, "_theme_is_light", self.settings.get("theme_mode") == "light")
        editor.setStyleSheet(
            "QLineEdit#tabRenameEditor {background:%s;color:%s;border:1px solid #8c9399;border-radius:12px;"
            "padding:0 9px;selection-background-color:#ea3d14;selection-color:white;font-weight:600;}"
            % (("#ffffff", "#1d2026") if light else ("#15161a", "#f2f3f6")))
        height = min(26, rect.height() - 6)
        editor.setGeometry(rect.left() + 5, (tabs.height() - height) // 2, max(80, right - rect.left() - 5), height)
        self._tab_rename = (editor, key)
        done = [False]
        def finish(keep):
            if done[0]:
                return
            done[0] = True
            name = editor.text()
            self._tab_rename = None
            editor.hide()
            editor.deleteLater()
            if keep:
                position = next((i for i in range(tabs.count()) if tabs.tabData(i) == key), -1)
                if position > 0:
                    self.apply_tab_name(position, name)
        editor.installEventFilter(_RenameEditorKeys(editor, lambda: finish(True), lambda: finish(False)))
        editor._finish = finish
        editor.show()
        editor.setFocus(Qt.FocusReason.OtherFocusReason)
        return editor

    def finish_tab_rename(self):
        current = getattr(self, "_tab_rename", None)
        if current:
            current[0]._finish(True)

    def apply_tab_name(self, index, name):
        """Rename the presentation behind a tab; saved projects keep the name in project.json."""
        tabs = self.workspace_tabs
        name = " ".join(str(name).split())[:80]
        key = tabs.tabData(index)
        if not name or name == tabs.tabText(index) or key in (LIVE_TAB, UPDATE_TAB, "__home__"):
            return False
        if key in self._scratch_tab_states:
            self._named_drafts.add(key)
            self._user_named_drafts.add(key)
            self._draft_numbers.pop(key, None)
        else:
            folder = Path(key)
            if not (folder / "project.json").is_file():
                return False
            manifest = self._project_manifest(folder)
            manifest["name"] = name
            try:
                write_text_atomic(folder / "project.json", json.dumps(manifest, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
            except OSError as error:
                QMessageBox.warning(self, msg("Rename"), str(error))
                return False
            self.refresh_project_list()
            self.refresh_recent_activity()
        tabs.setTabText(index, name)
        return True

    def _capture_editor_state(self):
        self.close_slide_master()
        return {
            "project_path": str(self.active_project_path) if self.active_project_path else None,
            "project_playlist": deepcopy(self.project_playlist),
            "slides": list(self.slides),
            "selected_index": self.selected_index,
            "design_pages": self.capture_design_page(),
            "strip_icons": self.capture_strip_icons(),
            "design_index": self.design_index,
            "canvas_items": [dict(item) for item in self.slide_canvas.saved_items()],
            "canvas_selected": self.slide_canvas.saved_selection(),
            "canvas_background": QColor(self.slide_canvas.background),
            "canvas_background_image": self.slide_canvas.background_image,
            "canvas_background_style": deepcopy(self.slide_canvas.background_style),
            "canvas_undo": [
                {"items": [dict(item) for item in snap["items"]],
                 "selected": snap["selected"], "background": QColor(snap["background"]),
                 "background_image":snap.get("background_image",""),
                 "background_style":deepcopy(snap.get("background_style"))}
                for snap in self.slide_canvas.undo_stack
            ],
            "canvas_redo": [
                {"items": [dict(item) for item in snap["items"]],
                 "selected": snap["selected"], "background": QColor(snap["background"]),
                 "background_image":snap.get("background_image",""),
                 "background_style":deepcopy(snap.get("background_style"))}
                for snap in self.slide_canvas.redo_stack
            ],
            "output_index": self.output_index,
            "output_path": self.output_path,
            "held": self.held,
            "is_black": self.is_black,
        }

    def _restore_editor_state(self, state):
        project_path = state.get("project_path")
        self.active_project_path = Path(project_path) if project_path and Path(project_path).is_dir() else None
        self.project_playlist = deepcopy(state.get("project_playlist", []))
        self.slides = [Path(path) for path in state.get("slides", []) if Path(path).is_file()]
        self.selected_index = max(0, min(int(state.get("selected_index", 0)), max(0, len(self.slides) - 1)))
        self.slide_canvas.items = [dict(item) for item in state.get("canvas_items", [])]
        self.slide_canvas.selected = int(state.get("canvas_selected", -1))
        self.slide_canvas.background = QColor(state.get("canvas_background", self.settings_default_color))
        self.slide_canvas.background_image = state.get("canvas_background_image","")
        self.slide_canvas.background_style = deepcopy(state.get("canvas_background_style"))
        self.slide_canvas.undo_stack = state.get("canvas_undo", [])
        self.slide_canvas.redo_stack = state.get("canvas_redo", [])
        self.restore_design_strip(state)
        self.output_index = int(state.get("output_index", -1))
        output_path = state.get("output_path")
        self.output_path = Path(output_path) if output_path and Path(output_path).is_file() else None
        self.held = bool(state.get("held", False))
        self.is_black = bool(state.get("is_black", False))
        self._active_project_view = "create"
        self.refresh_slide_list()
        self.refresh_layer_list()
        self.update_interface()
        self.slide_canvas.update()
        self.slide_canvas.selectionChanged.emit(self.slide_canvas.selected)

    def _save_active_project_tab_state(self):
        self.close_slide_master()
        self.slide_canvas.stop_entry_reveal()
        self.slide_canvas.finish_inline_edit()
        tab_data = getattr(self, "_active_workspace_tab_data", None)
        if isinstance(tab_data, str) and tab_data.startswith("__scratch__:"):
            self._scratch_tab_states[tab_data] = self._capture_editor_state()
            return
        if tab_data == LIVE_TAB:
            if self.pages.currentWidget() is self.live_page:
                self._live_tab_state = self._capture_editor_state()
            return
        if tab_data in (None, "__home__", UPDATE_TAB):
            return
        folder = Path(tab_data) if tab_data else self.active_project_path
        index = self._project_tab_index(folder)
        if index < 0:
            return
        key = str(Path(folder).resolve())
        state = self._project_tab_states.setdefault(key, {})
        state.update({
            "page": self._active_project_view,
            "project_playlist": deepcopy(self.project_playlist),
            "slides": list(self.slides),
            "selected_index": self.selected_index,
            "design_pages": self.capture_design_page(),
            "strip_icons": self.capture_strip_icons(),
            "design_index": self.design_index,
            "canvas_items": [dict(item) for item in self.slide_canvas.saved_items()],
            "canvas_selected": self.slide_canvas.saved_selection(),
            "canvas_background": QColor(self.slide_canvas.background),
            "canvas_background_image": self.slide_canvas.background_image,
            "canvas_background_style": deepcopy(self.slide_canvas.background_style),
            "canvas_undo": [
                {"items": [dict(item) for item in snap["items"]],
                 "selected": snap["selected"], "background": QColor(snap["background"]),
                 "background_image":snap.get("background_image",""),
                 "background_style":deepcopy(snap.get("background_style"))}
                for snap in self.slide_canvas.undo_stack
            ],
            "canvas_redo": [
                {"items": [dict(item) for item in snap["items"]],
                 "selected": snap["selected"], "background": QColor(snap["background"]),
                 "background_image":snap.get("background_image",""),
                 "background_style":deepcopy(snap.get("background_style"))}
                for snap in self.slide_canvas.redo_stack
            ],
            "output_index": self.output_index,
            "output_path": self.output_path,
            "held": self.held,
            "is_black": self.is_black,
        })

    def ensure_project_tab(self, folder, select=True):
        folder = Path(folder).resolve()
        index = self._project_tab_index(folder)
        if index < 0:
            manifest = self._project_manifest(folder)
            title = manifest.get("name", folder.name)
            index = self.workspace_tabs.addTab(title)
            self.workspace_tabs.setTabData(index, str(folder))
            self._project_tab_states[str(folder)] = {"page": "create"}
        if select:
            self._tab_switching = True
            self.workspace_tabs.setCurrentIndex(index)
            self._active_workspace_tab_data = str(folder)
            self._tab_switching = False
        return index

    def _apply_project_tab_state(self, folder):
        key = str(Path(folder).resolve())
        state = self._project_tab_states.get(key)
        if not state or "slides" not in state:
            self.slide_canvas.items.clear()
            self.slide_canvas.selected = -1
            self.slide_canvas.background = QColor(self.settings_default_color)
            self.slide_canvas.undo_stack = []
            self.slide_canvas.redo_stack = []
            manifest = self._project_manifest(folder)
            designs = manifest.get("design_pages") or [manifest.get("design",{})]
            self.project_playlist = self.presentation_tracks(manifest)
            self.design_pages = []
            for number,design in enumerate(designs):
                files = manifest.get("design_files",[])
                if number<len(files):
                    design.setdefault("cue_id",files[number])
                self.load_motion_paths(design,folder)
                items = []
                for saved in design.get("items",[]):
                    item = {**saved,"color":QColor(saved.get("color","#ffffff"))}
                    if item.get("tool")=="highlighter":
                        item["opacity"] = min(80,item.get("opacity",80))
                    items.append(item)
                self.design_pages.append({"background":QColor(design.get("background",self.settings_default_color)),
                                          **self.page_metadata(design),
                                          "items":items,"skipped":design.get("skipped",False),"background_image":design.get("background_image","")})
            if not any(key in manifest for key in ("design","design_pages")) and self.slides:
                imported = []
                for path in self.slides:
                    pix = QPixmap(str(path))
                    if pix.isNull():
                        continue
                    scale = min(960/pix.width(),540/pix.height())
                    width,height = pix.width()*scale,pix.height()*scale
                    imported.append({"background":QColor(self.settings_default_color),"items":[{
                        "type":"image","path":str(path),"x":(960-width)/2,"y":(540-height)/2,
                        "w":width,"h":height,"color":QColor("white"),"opacity":100,"font":36}]})
                if imported:
                    self.design_pages = imported
            self.show_design_page(min(self.last_pages.get(Path(folder).name,0),len(self.design_pages)-1))
            self.rebuild_slide_strip()
            # Freshly loaded from disk, so this is the saved state.
            self._record_saved_signature(str(Path(folder).resolve()), force=True)
            return
        self.slides = [Path(path) for path in state["slides"] if Path(path).is_file()]
        self.project_playlist = deepcopy(state.get("project_playlist", []))
        self.selected_index = max(0, min(int(state.get("selected_index", 0)), max(0, len(self.slides)-1)))
        self.slide_canvas.items = [dict(item) for item in state.get("canvas_items", [])]
        self.slide_canvas.selected = int(state.get("canvas_selected", -1))
        self.slide_canvas.background = QColor(state.get("canvas_background", self.settings_default_color))
        self.slide_canvas.background_image = state.get("canvas_background_image","")
        self.slide_canvas.background_style = deepcopy(state.get("canvas_background_style"))
        self.slide_canvas.undo_stack = state.get("canvas_undo", [])
        self.slide_canvas.redo_stack = state.get("canvas_redo", [])
        self.restore_design_strip(state)
        self.output_index = int(state.get("output_index", -1))
        output_path = state.get("output_path")
        self.output_path = Path(output_path) if output_path and Path(output_path).is_file() else None
        self.held = bool(state.get("held", False))
        self.is_black = bool(state.get("is_black", False))
        self.refresh_layer_list()
        self.slide_canvas.selectionChanged.emit(self.slide_canvas.selected)
        self._active_project_view = state.get("page", "create")
        self.refresh_slide_list()
        self.update_interface()
        self.slide_canvas.update()
        if self.output_path:
            self.current_view.set_image(self.output_path)
            self.projector.set_image(self.output_path)
        else:
            self.current_view.set_image(None)
            self.projector.set_image(None)

    def on_workspace_tab_changed(self, index):
        if index<0 and not self._tab_switching and self.workspace_tabs.count()==1:
            self.open_workspace_home()
            return
        if self._tab_switching or index < 0:
            return
        self._save_active_project_tab_state()
        if index == 0:
            self._active_workspace_tab_data = "__home__"
            self.pages.setCurrentWidget(self.home_page)
            return
        folder = self.workspace_tabs.tabData(index)
        if not folder:
            return
        self._active_workspace_tab_data = folder
        if folder == UPDATE_TAB:
            if self.update_page is not None:
                self._tab_switching = True
                try:
                    self.pages.setCurrentWidget(self.update_page)
                finally:
                    self._tab_switching = False
            return
        if folder == LIVE_TAB:
            state = self._live_tab_state
            if state and (not state["project_path"] or Path(state["project_path"]).is_dir()):
                self._restore_editor_state(state)
                self.enter_live_control(self._live_screens, restart=False)
            else:
                self._live_tab_state = None
                self.refresh_live_project_list()
                self.pages.setCurrentWidget(self.live_project_picker_page)
            return
        if isinstance(folder, str) and folder.startswith("__scratch__:"):
            state = self._scratch_tab_states.get(folder)
            if state is None:
                return
            self._tab_switching = True
            try:
                self._restore_editor_state(state)
                if self.pages.currentWidget() is not self.create_page:
                    self.pages.setCurrentWidget(self.create_page)
            finally:
                self._tab_switching = False
            return
        self._tab_switching = True
        try:
            if "slides" in self._project_tab_states.get(folder, {}) and Path(folder).is_dir():
                self.active_project_path = Path(folder)
                self._apply_project_tab_state(folder)
            else:
                self.open_project(Path(folder), destination="create", _from_tab=True, _animate=False)
            self.pages.setCurrentWidget(self.create_page)
        finally:
            self._tab_switching = False

    def sync_nav_bar(self, _checked=None):
        if not hasattr(self, "home_page"):
            return                                  # still being built
        current = self.pages.currentWidget()
        name = getattr(current, "nav_name", None)   # None: a page that stands alone
        self.nav_bar.set_active(name)
        # Editing commands only appear while a slide is open; elsewhere they would all be greyed out.
        editing = current is getattr(self, "create_page", None)
        for action in self.editor_menu_actions:
            action.setEnabled(editing)
            action.setVisible(editing)
        if hasattr(self, "editor_chrome"):
            # The editor's commands stand in the top line beside the tabs while it is in front.
            from app.window.editor_chrome import show_editor_chrome
            show_editor_chrome(self, editing)
        else:
            # A narrow editor has no room for these over the slide; the project's menu has them too.
            for button in (self.project_save_button, self.export_button):
                button.setVisible(self.width() >= 1100)
        # View hides the bar for the editor alone, so there is always a way back to it.
        top = self.nav_bar.top
        self.nav_bar.setVisible(not self.live_window and (top or self.bar_shown_action.isChecked() or not editing))
        self.corner_menu.setVisible(self.nav_bar.isHidden())
        rounded = bool(name is not None and not self.live_window)
        if self.library_viewport.property("libraryCorners") != rounded:
            self.library_frame.setProperty("libraryCorners", rounded)
            self.library_frame.style().unpolish(self.library_frame)
            self.library_frame.style().polish(self.library_frame)
            self.library_viewport.setProperty("libraryCorners", rounded)
            self.library_viewport.refresh_corners()
            self.library_frame.outline.update()
        # Only the editor and Live Control, whose panels share the frame's grey, need lines around the page.
        # The editor's panels float on their own ground now, without lines round the page.
        lined = current is getattr(self, "live_page", None)
        self.library_frame.outline.setVisible(lined)
        inset = int(rounded and lined)          # room for those lines
        # The window's buttons lie in the tab row. Without open tabs there is none: the home page's first line
        # makes room for them, the other pages start below them.
        # Outside the editor the open presentations stand over the bar (the open dock), so the top line, and
        # the search in it, stays the same however many are open. "tabs_in_dock": False brings back the tabs
        # in the top line on every page.
        open_tabs = self.workspace_tabs.count() > 1
        docked = bool(self.settings.get("tabs_in_dock", True)) and not self.live_window and not editing and not top
        tabs = (open_tabs or (top and not self.live_window)) and not docked     # with a masthead: always, the home tab first
        dock = getattr(self, "open_dock", None)
        if dock is not None:
            dock.refresh(open_tabs and docked and not self.nav_bar.isHidden())
        corner = self.window_corner.sizeHint().width() if self.window_controls or self.nav_bar.isHidden() else 0
        beside = not tabs and current is self.home_page and self.width() >= 900 and not top
        self.tab_strip.setVisible(tabs)
        self.tab_row.setContentsMargins(8, 0, corner + 36, 0)     # however many tabs, a place to drag by stays
        self.home_line.setContentsMargins(self.HOME_EDGE, 0, corner if beside else self.HOME_EDGE, 0)
        above = self.TITLE_HEIGHT if corner and not tabs and not beside else 0
        foot = dock.room() if dock is not None and current is not self.home_page else 0
        self.library_inset.setContentsMargins(inset, inset + above, inset, inset + foot)
        # The home page runs on under the bar, so round its swelling there is nothing but the page itself.
        under = current is self.home_page and not self.nav_bar.isHidden() and not top     # before the window is shown too
        grid = self.library_frame.parentWidget().layout()
        if top:
            pass                                    # the masthead's rows are fixed (see build_interface)
        elif grid.getItemPosition(grid.indexOf(self.library_frame))[2] != (2 if under else 1):
            grid.removeWidget(self.library_frame)
            grid.addWidget(self.library_frame, 1, 0, 2 if under else 1, 1)
        self.nav_bar.raise_()
        if hasattr(self, "fit_home"):
            self.fit_home()
        line = self.tab_strip.height() if tabs else self.TITLE_HEIGHT
        for button in (self.corner_menu, *self.window_controls):
            button.setFixedHeight(line)             # as tall as the tabs they stand beside
        self.window_corner.setGeometry(self.centralWidget().width() - corner, 0, corner, line)
        self.window_corner.raise_()
        self.fit_live_layout()

    def handle_page_changed(self, _index=None):
        self.sync_nav_bar()
        self.refresh_notification_visibility()
        page = self.pages.currentWidget()
        if page is not self.create_page:
            self.slide_canvas.motion.sync([])
        else:
            self.refresh_music_badge()
        if page is not self.live_page:
            from app.sharp_display import restore_display
            restore_display(self)
            self.end_live_session()
            self.live_motion_key = None
            self.live_renderer.shape_animation.stop()
            self.live_renderer.motion.sync([])
            self.projector_timer.stop()
            self.projector.hide()
            self.has_projector = False
            self.live_music.clear()
        elif self.active_project_path and self.slides:
            self.sync_live_music(self.output_path if self.held or self.is_black else self.slides[min(self.selected_index,len(self.slides)-1)])
        if page is self.home_page:
            self.refresh_recent_activity()
        if page is self.live_page:
            if self.session_started is None:
                self.start_live_session()
            self._active_project_view = "live"
            self._save_active_project_tab_state()
        elif page is self.create_page:
            self._active_project_view = "create"
            self._save_active_project_tab_state()
        elif page is not self.live_project_picker_page and page is not self.update_page and not self._tab_switching and self.workspace_tabs.currentIndex() != 0:
            self._save_active_project_tab_state()
            self._tab_switching = True
            self.workspace_tabs.setCurrentIndex(0)
            self._active_workspace_tab_data = "__home__"
            self._tab_switching = False
        self.apply_theme_to_new()

    def close_workspace_tab(self, index):
        if index <= 0 or index >= self.workspace_tabs.count():
            return
        folder_text = self.workspace_tabs.tabData(index)
        if not folder_text:
            return
        if folder_text == UPDATE_TAB:
            # The update notice holds nothing to save, so it closes without asking.
            self.close_update_tab()
            return
        if self._active_workspace_tab_data == folder_text:
            self._save_active_project_tab_state()
        if folder_text != LIVE_TAB and self._tab_is_dirty(folder_text):
            choice = self.ask_save_changes([folder_text])
            if choice is None:
                return
            if choice:
                if not self.save_workspace_tabs([folder_text]):
                    return
                # Saving a new presentation turns its draft tab into a project tab.
                index = self.workspace_tabs.currentIndex()
                folder_text = self.workspace_tabs.tabData(index)
        elif self.settings.get("confirm_close_tab", True):
            tabs = self.workspace_tabs
            menu = presentation_menu(tabs)
            menu_caption(menu, 'addAction', msg('Close this tab?')).setEnabled(False)
            close_action = menu_caption(menu, 'addAction', msg('Close'))
            cancel = menu_caption(menu, 'addAction', msg('Cancel'))
            menu.setActiveAction(cancel)
            button = tabs.tabButton(index, QTabBar.ButtonPosition.RightSide)
            if button is None:
                button = tabs.tabButton(index, QTabBar.ButtonPosition.LeftSide)
            anchor = (button.mapToGlobal(button.rect().bottomLeft()) if button
                      else tabs.mapToGlobal(tabs.tabRect(index).bottomRight()))
            answer = menu.exec(anchor)
            menu.deleteLater()
            if answer != close_action:
                return
            index = next((i for i in range(1, tabs.count())
                          if tabs.tabData(i) == folder_text), -1)
            if index < 0:
                return
        if folder_text == LIVE_TAB and self.live_window:
            self.close()
            return
        if folder_text == LIVE_TAB:
            self._closed_project_tabs.append((LIVE_TAB, {}))
            self.workspace_tabs.removeTab(index)
            self._live_tab_state = self._live_screens = None
            if self.workspace_tabs.currentIndex() < 0:
                self.open_workspace_home()
            return
        if isinstance(folder_text, str) and folder_text.startswith("__scratch__:"):
            self._save_active_project_tab_state()
            state = self._scratch_tab_states.get(folder_text, {})
            if folder_text in self._user_named_drafts:
                state["_tab_title"] = self.workspace_tabs.tabText(index)
            self._closed_project_tabs.append((folder_text, state))
            self.workspace_tabs.removeTab(index)
            self._scratch_tab_states.pop(folder_text, None)
            self._user_named_drafts.discard(folder_text)
            self._draft_numbers.pop(folder_text, None)
            self._forget_closed_tab(folder_text, state)
            return
        folder = Path(folder_text)
        if self.workspace_tabs.currentIndex() == index:
            self._save_active_project_tab_state()
        state = self._project_tab_states.get(str(folder.resolve()), {"page":"create"})
        self._closed_project_tabs.append((str(folder), state))
        self.workspace_tabs.removeTab(index)
        self.discard_recovery_copy(folder_text)
        if self.workspace_tabs.currentIndex() < 0:
            self.workspace_tabs.setCurrentIndex(0)

    def _forget_closed_tab(self, key, state):
        # Keep the saved baseline with the closed draft so reopening it stays accurate.
        if key in self.saved_signatures:
            state["_saved_signature"] = self.saved_signatures.pop(key)
        self.discard_recovery_copy(key)

    def close_other_workspace_tabs(self):
        current = self.workspace_tabs.currentIndex()
        if current <= 0:
            return
        keep = self.workspace_tabs.tabData(current)
        others = [i for i in range(1, self.workspace_tabs.count()) if i != current]
        if not others:
            return
        self._save_active_project_tab_state()
        dirty = [self.workspace_tabs.tabData(i) for i in others
                 if self.workspace_tabs.tabData(i) != LIVE_TAB and self._tab_is_dirty(self.workspace_tabs.tabData(i))]
        if dirty:
            choice = self.ask_save_changes(dirty)
            if choice is None:
                return
            if choice:
                saved = self.save_workspace_tabs(dirty)
                keep_index = next((i for i in range(1, self.workspace_tabs.count())
                                   if self.workspace_tabs.tabData(i) == keep), -1)
                if keep_index >= 0:
                    self.workspace_tabs.setCurrentIndex(keep_index)
                if not saved:
                    return
                others = [i for i in range(1, self.workspace_tabs.count()) if i != keep_index]
        elif self.settings.get("confirm_close_tab", True):
            answer = QMessageBox.question(
                self, msg('Close other tabs'), msg('Close other tabs?'),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._save_active_project_tab_state()
        for index in reversed(others):
            path = self.workspace_tabs.tabData(index)
            if path == UPDATE_TAB:
                self.workspace_tabs.removeTab(index)
                self.discard_update_page()
                continue
            if path == LIVE_TAB:
                self._closed_project_tabs.append((LIVE_TAB, {}))
                self.workspace_tabs.removeTab(index)
                self._live_tab_state = self._live_screens = None
                continue
            if isinstance(path, str) and path.startswith("__scratch__:"):
                state = self._scratch_tab_states.pop(path, {})
                self._closed_project_tabs.append((path, state))
                self.workspace_tabs.removeTab(index)
                self._forget_closed_tab(path, state)
                continue
            state = self._project_tab_states.get(str(Path(path).resolve()), {"page":"create"})
            self._closed_project_tabs.append((path, state))
            self.workspace_tabs.removeTab(index)
            self.discard_recovery_copy(path)
        keep_index = self._project_tab_index(keep)
        if keep_index < 0:
            keep_index = next(
                (i for i in range(self.workspace_tabs.count())
                 if self.workspace_tabs.tabData(i) == keep), -1
            )
        if keep_index >= 0:
            self.workspace_tabs.setCurrentIndex(keep_index)

    def reopen_last_workspace_tab(self):
        while self._closed_project_tabs:
            path_text, state = self._closed_project_tabs.pop()
            if path_text == LIVE_TAB:
                self.open_live_control()
                return
            if str(path_text).startswith("__scratch__:"):
                title = state.pop("_tab_title", None)
                key = self.create_scratch_tab(state, select=True, title=title)
                if title:
                    self._named_drafts.add(key)
                    self._user_named_drafts.add(key)
                return
            path = Path(path_text)
            if not path.is_dir() or not (path / "project.json").is_file():
                continue
            if not self.unlock_presentation(path) or not self.presentation_whole(path):
                self._closed_project_tabs.append((path_text, state))
                return
            self._project_tab_states[str(path.resolve())] = state
            index = self.ensure_project_tab(path, select=True)
            if index == self.workspace_tabs.currentIndex():
                self.on_workspace_tab_changed(index)
            return

    def next_workspace_tab(self):
        count = self.workspace_tabs.count()
        if count > 1:
            self.workspace_tabs.setCurrentIndex(1+self.workspace_tabs.currentIndex()%(count-1))

    def previous_workspace_tab(self):
        count = self.workspace_tabs.count()
        if count > 1:
            self.workspace_tabs.setCurrentIndex(count-1 if self.workspace_tabs.currentIndex()<=1 else self.workspace_tabs.currentIndex()-1)

    def new_workspace_window(self, *, live=False):
        window = type(self)(secondary=True, live_window=live)
        self.secondary_windows.add(window)
        window.destroyed.connect(lambda: type(self).secondary_windows.discard(window))
        window.setScreen(self.screen())
        window.resize(self.size().boundedTo(self.screen().availableGeometry().size()))
        return window

    def detach_workspace_tab(self, index):
        tabs = self.workspace_tabs
        if not 0 < index < tabs.count():
            return
        key = tabs.tabData(index)
        if key == UPDATE_TAB or key in self.together:
            return
        if key == LIVE_TAB:
            self.raise_()
            self.activateWindow()
            return
        tabs.setCurrentIndex(index)
        self.slide_canvas.finish_inline_edit()
        state = self._capture_editor_state()
        if key in self.saved_signatures:
            state["_saved_signature"] = self.saved_signatures.pop(key)
        window = self.new_workspace_window()
        if key in self._scratch_tab_states:
            new_key = window.create_scratch_tab(state, title=tabs.tabText(index))
            if key in self._named_drafts:
                window._named_drafts.add(new_key)
            if key in self._user_named_drafts:
                window._user_named_drafts.add(new_key)
        else:
            new_key = key
            window.ensure_project_tab(Path(key))
            window._restore_editor_state(state)
            if "_saved_signature" in state:
                window.saved_signatures[str(key)] = state.pop("_saved_signature")
            window.pages.setCurrentWidget(window.create_page)
        self.recovery_last.pop(str(key), None)
        recovery = self.recovery_paths.pop(str(key), None)
        if recovery:
            window.recovery_paths[str(new_key)] = recovery
        window.setWindowTitle(tabs.tabText(index) + " — Shine Up")
        window.show()
        self.open_workspace_home()
        tabs.removeTab(index)
        self._scratch_tab_states.pop(key, None)
        self._project_tab_states.pop(key, None)
        self._named_drafts.discard(key)
        self._user_named_drafts.discard(key)
        self._draft_numbers.pop(key, None)
        window.raise_()
        window.activateWindow()
