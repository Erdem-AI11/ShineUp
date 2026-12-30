"""Slide deck operations: pages, music, the slide master, previews. The "⋯" tools are in deck_tools.py."""
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, QTimer, Qt
from PySide6.QtGui import QGuiApplication, QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidgetItem,
    QMessageBox,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
)

from app.core import APP_DIR, add_choice, localized_widget, menu_caption, msg, presentation_menu, set_caption
from app.graphics import TRANSITIONS
from app.slide_size import is_portrait, put_size, refit_items, slide_size
from app.themes import LAYOUT_NAMES, LAYOUTS, THEMES, build_layout, derived_theme, restyle_page
from app.widgets.media import SlidePlaylist
from app.widgets.panels import DesignPreview


class EditorDeckMixin:
    @staticmethod
    def page_metadata(page):
        return {k:page[k] for k in ("morph_only","morph_ms","master_id","follows","reference","versions","music","playlist","slide_audio","cue_id","speaker_notes","transition","theme","layout","size","deck_master","no_master","master_layout","deck_show","advance_after","narration","background_style","comments") if k in page}

    @staticmethod
    def snapshot_page(page):
        return {"slide_audio":deepcopy(page.get("slide_audio")),"playlist":deepcopy(page.get("playlist",[])),"music":deepcopy(page.get("music")),"items":[{**deepcopy(o),"color":QColor(o["color"]).name(QColor.NameFormat.HexArgb)} for o in page["items"]],
                "background":page["background"].name(QColor.NameFormat.HexArgb),
                "background_image":page.get("background_image",""),"skipped":page.get("skipped",False),
                **({"background_style":deepcopy(page["background_style"])} if page.get("background_style") else {})}

    @staticmethod
    def unpack_page(data):
        return {**data,"background":QColor(data["background"]),
                "items":[{**deepcopy(o),"color":QColor(o["color"])} for o in data["items"]]}

    @staticmethod
    def presentation_tracks(manifest):
        if "presentation_playlist" in manifest:
            return deepcopy(manifest["presentation_playlist"])
        tracks = []
        seen = set()
        for page in manifest.get("design_pages") or [manifest.get("design", {})]:
            for track in [page.get("music"), *(page.get("playlist") or [])]:
                if track and track.get("path") and track["path"] not in seen:
                    tracks.append(deepcopy(track))
                    seen.add(track["path"])
        return tracks

    def edit_playlist(self,checked=False,row=None):
        dialog = SlidePlaylist(self,self.project_playlist,editable=True)
        if dialog.exec() == QDialog.Accepted:
            self.project_playlist = dialog.tracks
        self.refresh_music_badge()
        dialog.deleteLater()
        self.save_recovery_copy()

    def edit_slide_music(self,checked=False,row=None):
        index = self.design_index if row is None else row
        track = self.design_pages[index].get("slide_audio")
        dialog = SlidePlaylist(self,[track] if track else [],editable=True,single_track=True)
        if dialog.exec() == QDialog.Accepted:
            self.design_pages[index]["slide_audio"] = dialog.tracks[0] if dialog.tracks else None
        dialog.deleteLater()
        self.refresh_music_badge()
        self.save_recovery_copy()

    def live_playlist_tracks(self):
        folder = self.active_project_path
        return self.presentation_tracks(self._project_manifest(folder)) if folder else self.project_playlist

    def live_playlist_panel(self, make=True):
        """The presentation music's player, made without showing its window."""
        panel = getattr(self,"playlist_window",None)
        if panel is None and make:
            from app.widgets.music_player import PlaylistPlayer
            folder = self.active_project_path
            tracks = self.live_playlist_tracks()
            if not tracks:
                return None
            panel = self.playlist_window = PlaylistPlayer(self,tracks,folder)
            panel.rejected.connect(lambda: setattr(self,"_playlist_dismissed",True))
            area = self.frameGeometry()
            panel.move(area.right()-panel.width()-40,area.top()+110)
        return panel

    def show_live_playlist(self):
        """The presentation music in its own window. With two screens it sits on the control screen."""
        self._playlist_dismissed = False
        panel = self.live_playlist_panel()
        if panel is None:
            return
        panel.showNormal()
        panel.raise_()
        panel.activateWindow()

    def close_live_playlist(self):
        self.playlist_launcher.hide()
        panel = getattr(self,"playlist_window",None)
        if panel:
            panel.stop()
            panel.close()
            panel.deleteLater()
            self.playlist_window = None
        self._playlist_dismissed = False

    def refresh_music_badge(self):
        self.music_clearance.hide()
        self.preview_panel.music_badge.hide()
        track = self.design_pages[self.design_index].get("slide_audio")
        self.slide_music_button.setProperty("hasMusic",bool(track))
        self.slide_music_button.setToolTip(str(msg("Slide music")) + (f" · {track['name']}" if track and track.get("name") else ""))

    @staticmethod
    def record_page_edit(page):
        history = list(page.get("undo",[]))
        history.append({"items":deepcopy(page["items"]),"background":QColor(page["background"]),
                        "background_image":page.get("background_image",""),"selected":-1,
                        "background_style":deepcopy(page.get("background_style"))})
        page.update(undo=history[-100:],redo=[])

    def swap_images(self):
        canvas = self.slide_canvas
        if len(canvas.selection_group)!=2:
            return
        a,b = (canvas.items[i] for i in canvas.selection_group)
        if a.get("type")==b.get("type")=="image":
            canvas.push_history()
            a["path"],b["path"] = b["path"],a["path"]
            a["image_colors"],b["image_colors"] = b.get("image_colors",{}),a.get("image_colors",{})
            for key in ("poster","uncut","trim"):      # the pixels of a cut-out or imported picture
                held = a.pop(key,None), b.pop(key,None)
                if held[1] is not None:
                    a[key] = held[1]
                if held[0] is not None:
                    b[key] = held[0]
            # A crop is part of the picture: it goes with it.
            crops = a.pop("crop",None), b.pop("crop",None)
            if crops[1] is not None:
                a["crop"] = crops[1]
            if crops[0] is not None:
                b["crop"] = crops[0]
            canvas.update()

    def sync_master_layout(self,source,previous=None):
        master = source.get("master_id")
        if not master:
            return
        slots = {o["layout_slot"]:o for o in source["items"] if "layout_slot" in o}
        for page in self.design_pages:
            if page.get("follows")!=master:
                continue
            changes = []
            for item in page["items"]:
                slot = item.get("layout_slot")
                if slot not in slots or item.get("locked"):
                    continue
                geometry = {k:slots[slot][k] for k in ("x","y","w","h")
                            if (previous is None or previous.get(slot,{}).get(k)!=slots[slot][k]) and item[k]!=slots[slot][k]}
                if geometry:
                    changes.append((item,geometry))
            if changes:
                self.record_page_edit(page)
                for item,geometry in changes:
                    item.update(geometry)
                    item.pop("_auto_base_x",None)
                    item.pop("_auto_base_w",None)

    def blank_design_page(self):
        theme_id = self.current_theme_id()
        size = {"size": self.deck_size()} if self.deck_size() else {}
        from app import pro
        style = self.settings.get("new_slide_transition")
        if style in TRANSITIONS and style != "none" and style not in pro.TRANSITIONS:
            size["transition"] = style
        if theme_id in THEMES:
            # A new slide in a themed presentation starts in that theme.
            return {"background":QColor(THEMES[theme_id]["background"]),"items":[],"theme":theme_id,**size}
        return {"background":QColor(self.settings_default_color),"items":[],**size}

    def deck_size(self):
        """The presentation's size as its pages carry it (None: landscape 16:9)."""
        pages = getattr(self, "design_pages", None) or []
        index = getattr(self, "design_index", 0)
        return pages[min(max(0, index), len(pages) - 1)].get("size") if pages else None

    def deck_is_portrait(self):
        return is_portrait({"size": self.deck_size()})

    def set_deck_portrait(self, portrait):
        self.set_deck_size("portrait" if portrait else None)

    def set_deck_size(self, size):
        """Give the whole presentation another size (app.slide_size), refitting every slide."""
        if not self.design_pages or slide_size({"size": size}) == slide_size({"size": self.deck_size()}):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        new = slide_size({"size": size})
        for page in self.design_pages:
            old = slide_size(page)
            refit_items(page["items"], old, new)
            page["undo"], page["redo"] = [], []
            put_size(page, size)
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()
        self.save_recovery_copy()

    def choose_slide_size(self):
        from app.touch import pointer
        from app.widgets.size_choice import size_menu
        size_menu(self, self.deck_size(), self.set_deck_size).exec(pointer())

    def capture_design_page(self):
        if getattr(self, "master_editing", False):
            return self.capture_slide_master()
        view = self.all_text_open()
        if view:
            view.flush()               # what was typed there comes first
        c = self.slide_canvas
        previous = {o["layout_slot"]:o for o in self.design_pages[self.design_index]["items"] if "layout_slot" in o}
        self.design_pages[self.design_index] = {
            **self.design_pages[self.design_index],
            "items":[dict(item) for item in c.saved_items()], "background":QColor(c.background),
            "background_image":c.background_image,
            "background_style":deepcopy(c.background_style),
            "skipped":self.design_pages[self.design_index].get("skipped",False),
            "undo":list(c.undo_stack),"redo":list(c.redo_stack),"selection":c.saved_selection()
        }
        self.sync_master_layout(self.design_pages[self.design_index],previous)
        if view:
            view.adopt()
        return list(self.design_pages)

    # ----- slide master ---------------------------------------------------------------------
    def capture_slide_master(self):
        """While the master is open on the canvas: keep it and put it on every slide."""
        from app.slide_master import MASTER_KEY, apply_background, apply_master, find_layout, keep_master_first, stored_items
        c = self.slide_canvas
        keep_master_first(self.design_pages)
        whole = self.design_pages[0].get(MASTER_KEY) or {}
        part = find_layout(whole, self.master_layout_open)
        previous = whole if part is None else part
        background = QColor(c.background).name()
        own_background = bool(previous.get("background")) or background != self._master_start[0] \
            or c.background_image != self._master_start[1]
        shown = {"items": stored_items([item for item in c.saved_items() if not item.get("from_master")]),
                 "background": background if own_background else None,
                 "background_image": c.background_image if own_background else ""}
        master = {**whole, **shown} if part is None else whole
        if part is not None:
            part.update(shown)
        self.design_pages[0][MASTER_KEY] = master
        apply_background(self.design_pages, master)
        apply_master(self.design_pages)
        return list(self.design_pages)

    def master_action(self, action, ref):
        """From the right-click menu of a master object on a slide."""
        if action == "remove":
            from app.slide_master import remove_master_object
            self.slide_canvas.finish_inline_edit()
            self.capture_design_page()
            if remove_master_object(self.design_pages, ref):
                self.show_design_page(self.design_index)
                self.rebuild_slide_strip()
        elif action == "edit":
            self.open_slide_master(ref)
        elif action == "hide":
            self.toggle_master_on_slide(self.design_index)

    def remove_selected_from_master(self):
        if getattr(self, "master_editing", False):
            self.slide_canvas.delete_selected()
            self.refresh_master_bar()

    def remove_whole_master(self):
        """Everything off the open master, as one step that can be undone."""
        c = self.slide_canvas
        if any(not item.get("from_master") for item in c.items):
            c.finish_inline_edit()
            c.push_history()
            c.release_selection()
            c.items = [item for item in c.items if item.get("from_master")]
            c.selected = -1
            c.selectionChanged.emit(-1)
            c.previewChanged.emit()
            c.update()
            self.refresh_layer_list()

    def refresh_master_bar(self):
        """What can be done now: fields on the master are ticked, and the bins show only with something to bin."""
        if getattr(self, "master_bar", None) is None or not getattr(self, "master_editing", False):
            return
        c = self.slide_canvas
        for kind, button in self.master_fields.items():
            button.setChecked(bool(self.master_field_items(kind)))
        self.master_remove_button.setVisible(bool(c.selection_group) or 0 <= c.selected < len(c.items))
        self.master_clear_button.setVisible(any(not item.get("from_master") for item in c.items))
        from app.slide_master import deck_master, find_layout
        layout = find_layout(deck_master(self.design_pages), self.master_layout_open)
        self.master_picker.setText(layout["name"].replace("&", "&&") if layout else str(msg("All slides")))
        for button in self.master_slots:
            button.setVisible(layout is not None)
        for button in self.master_fields.values():           # these are for all slides
            button.setVisible(layout is None)
        title = self.master_bar.findChild(QLabel, "masterTitle")
        title.show()
        self.master_bar.layout().activate()
        room = self.preview_panel.width() - 32
        for spare in (title, self.master_clear_button):      # a narrow window: the strip never runs out of it
            if self.master_bar.sizeHint().width() > room:
                spare.hide()
                self.master_bar.layout().activate()
        self.master_bar.adjustSize()

    def master_field_items(self, kind):
        """The open master's slide number, date or footer."""
        token = {"number": "{slide}", "date": "{date}"}.get(kind)
        return [n for n, item in enumerate(self.slide_canvas.items) if not item.get("from_master")
                and (token in str(item.get("text", "")) if token else item.get("master_field") == kind
                    or item.get("text") == str(msg("Footer")))]

    def switch_master_field(self, kind):
        """Its button puts it on every slide, and takes it off again."""
        c = self.slide_canvas
        c.finish_inline_edit()
        there = self.master_field_items(kind)
        if there:
            c.push_history()
            c.release_selection()
            c.items = [item for n, item in enumerate(c.items) if n not in there]
            c.selected = -1
            c.selectionChanged.emit(-1)
            c.previewChanged.emit()
            c.update()
            self.refresh_layer_list()
        else:
            self.add_master_field(kind)
        self.refresh_master_bar()

    def open_slide_master(self, select_ref=None):
        """Edit what every slide shares: logo, footer, slide number, date, background."""
        if getattr(self, "master_editing", False) or not self.design_pages:
            return
        from app.slide_master import keep_master_first, layouts_of
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        master = keep_master_first(self.design_pages) or {}
        holder = next((layout["id"] for layout in layouts_of(master) for item in layout["items"]
                       if select_ref and item.get("master_ref") == select_ref), None)
        self.show_master_part(holder, select_ref)

    def switch_master_part(self, layout_id):
        """From one layout, or from what all slides share, to another."""
        self.slide_canvas.finish_inline_edit()
        self.capture_slide_master()
        self.show_master_part(layout_id)

    def show_master_part(self, layout_id, select_ref=None):
        """On the canvas: what all slides share (None), or a layout with the shared objects locked under it."""
        from app.slide_master import find_layout, keep_master_first, live_items, master_copies
        c = self.slide_canvas
        whole = keep_master_first(self.design_pages) or {}
        layout = find_layout(whole, layout_id)
        self.master_layout_open = layout["id"] if layout else None
        master = layout or whole
        page = self.design_pages[self.design_index]
        if layout and not layout.get("background") and whole.get("background"):
            page = {"background": whole["background"], "background_image": whole.get("background_image", "")}
        c.stop_entry_reveal()
        c.release_selection()
        c.motion.sync([])
        c.items = (master_copies(whole, self.design_index + 1, len(self.design_pages)) if layout else []) + live_items(master.get("items", []))
        own = bool(master.get("background"))
        c.background = QColor(master["background"] if own else page["background"])
        c.background_image = master.get("background_image", "") if own else page.get("background_image", "")
        c.background_style = None if own else deepcopy(page.get("background_style"))
        self._master_start = (QColor(c.background).name(), c.background_image)
        c.undo_stack, c.redo_stack, c.selected = [], [], -1
        self.master_editing = True
        c.selectionChanged.emit(-1)
        c.update()
        self.slide_strip.setEnabled(False)
        self.show_master_bar(True)
        if select_ref:
            chosen = [n for n, item in enumerate(c.items) if item.get("master_ref") == select_ref]
            if chosen:
                c.set_selection(chosen)
        self.refresh_master_bar()
        self.refresh_layer_list()

    def close_slide_master(self):
        if not getattr(self, "master_editing", False):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_slide_master()
        self.master_editing = False
        self.slide_strip.setEnabled(True)
        self.show_master_bar(False)
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()

    def add_master_field(self, kind):
        """Slide number, date or footer text on the master, in the usual places."""
        c = self.slide_canvas
        w, h = c.slide_w, c.slide_h
        text, x, y, width, align = {
            "number": ("{slide}", w - 24 - 120, h - 44, 120, "right"),
            "date": ("{date}", (w - 160) / 2, h - 44, 160, "center"),
            "footer": (str(msg("Footer")), 24, h - 44, 300, "left")}[kind]
        c.push_history()
        item = c.text_item(text, int(x), int(y), width, 30, 14, align)
        item["color"] = QColor("#8A8F98")
        item["master_field"] = kind
        c.items.append(item)
        c.set_selection([len(c.items) - 1])
        c.previewChanged.emit()
        self.refresh_layer_list()

    def show_master_bar(self, shown):
        """The strip over the canvas while the master is open: its fields, the bins and Done."""
        self.refresh_comments()                    # the master has none of its own
        bar = getattr(self, "master_bar", None)
        if bar is None:
            if not shown:
                return
            from PySide6.QtWidgets import QFrame, QPushButton
            bar = QFrame(self.preview_panel)
            bar.setObjectName("masterBar")
            row = QHBoxLayout(bar)
            row.setContentsMargins(14, 6, 6, 6)
            row.setSpacing(6)
            title = localized_widget(QLabel, msg("Slide master"))
            title.setObjectName("masterTitle")
            row.addWidget(title)
            row.addSpacing(4)

            def button(name, caption, call, tip=None):
                made = localized_widget(QPushButton, msg(caption)) if tip is None else QPushButton()
                made.setObjectName(name)
                made.setCursor(Qt.CursorShape.PointingHandCursor)
                if tip is not None:
                    set_caption(made, "setToolTip", msg(tip))
                    set_caption(made, "setAccessibleName", msg(tip))
                made.clicked.connect(lambda _=False: call())
                row.addWidget(made)
                return made
            from app.window import slide_layouts
            self.master_picker = button("masterPicker", "All slides", lambda: slide_layouts.open_picker(self, self.master_picker))
            set_caption(self.master_picker, "setToolTip", msg("Slide layout"))
            row.addSpacing(10)
            self.master_slots = [button("masterField", caption, lambda name=kind: slide_layouts.add_slot(self, name))
                                 for kind, caption in (("title", "Title"), ("text", "Text"))]
            self.master_fields = {}
            for kind, caption in (("number", "Slide number"), ("date", "Date"), ("footer", "Footer")):
                field = button("masterField", caption, lambda name=kind: self.switch_master_field(name))
                field.setCheckable(True)
                self.master_fields[kind] = field
            self.master_remove_button = button("masterIcon", "", self.remove_selected_from_master, "Remove selected")
            self.master_clear_button = button("masterField", "Remove all", self.remove_whole_master)
            row.addSpacing(10)
            button("masterClose", "Done", self.close_slide_master)
            self.slide_canvas.selectionChanged.connect(lambda _=None: self.refresh_master_bar())
            self.slide_canvas.previewChanged.connect(self.refresh_master_bar)
            self.master_bar = bar
        if shown:
            from app.design import CORNER, tokens
            from app.widgets.slide_menu import menu_icon
            c = tokens(self)
            chevron = (APP_DIR / "assets" / "ui" / f"chevron-down-{'light' if self._theme_is_light else 'dark'}.svg").as_posix()
            self.master_remove_button.setIcon(menu_icon("delete", c["ink"]))
            self.master_remove_button.setIconSize(QSize(18, 18))
            bar.setStyleSheet(f"""
                QFrame#masterBar {{ background: {c['panel']}; border: 1px solid {c['rule']}; border-radius: {CORNER}px; }}
                QLabel#masterTitle {{ color: {c['ink']}; font-weight: 600; font-size: 13px; background: transparent; }}
                QPushButton {{ background: {c['field']}; color: {c['ink']}; border: 1px solid {c['field']};
                    border-radius: {CORNER}px; padding: 0 12px; min-height: 30px; max-height: 30px; font-size: 13px;
                    font-weight: 500; }}
                QPushButton:hover {{ background: {c['field_over']}; }}
                QPushButton#masterField:checked {{ border-color: {c['accent']}; color: {c['accent']}; }}
                QPushButton#masterPicker {{ padding: 0 28px 0 12px; font-weight: 600; background-image: url({chevron});
                    background-repeat: no-repeat; background-position: right center; background-origin: content-box; }}
                QPushButton#masterIcon {{ padding: 0; min-width: 30px; max-width: 30px; }}
                QPushButton#masterClose {{ background: {c['accent']}; color: white; border-color: {c['accent']};
                    padding: 0 18px; font-weight: 600; }}
                QPushButton#masterClose:hover {{ background: {c['accent_over']}; border-color: {c['accent_over']}; }}
            """)
            bar.adjustSize()
            bar.move(16, 12)
            bar.raise_()
        bar.setVisible(shown)
        self.preview_panel.head_room = bar.y() + bar.height() if shown else 0
        self.preview_panel.fit_slide()

    def toggle_master_on_slide(self, row):
        self.capture_design_page()
        page = self.design_pages[row]
        if page.get("no_master"):
            page.pop("no_master")
        else:
            page["no_master"] = True
        self.rebuild_slide_strip()
        if row == self.design_index:
            self.show_design_page(row)

    def show_design_page(self,index):
        view = self.all_text_open()
        if view and not view.writing:
            view.forget()              # another tab, or a tool changed the slides under it
        if getattr(self, "master_editing", False):
            # Somewhere else took the canvas while the master was open: leave the master as it was.
            self.master_editing = False
            self.slide_strip.setEnabled(True)
            self.show_master_bar(False)
        self.slide_canvas.stop_entry_reveal()
        c = self.slide_canvas
        listed = self.slide_strip.hasFocus() or self.focusWidget() is self.slide_strip
        c.release_selection()
        if listed:
            self.slide_strip.setFocus()              # Delete, Ctrl+D and the arrows go on meaning the slide that was clicked
        c.motion.sync([])
        self.design_index = index
        state = self.design_pages[index]
        if any(item.get("slide_zoom") for item in state["items"]):
            from app.slide_zoom import refresh
            refresh(state["items"], self.design_pages, self.render_design_page)
        self.refresh_music_badge()
        self.size_canvas(state)
        c.items = [dict(item) for item in state["items"]]
        c.background = QColor(state["background"])
        c.background_image = state.get("background_image","")
        c.background_style = deepcopy(state.get("background_style"))
        c.clear_entry_sequence()
        c.undo_stack = list(state.get("undo",[]))
        c.redo_stack = list(state.get("redo",[]))
        c.selected = -1
        c.selectionChanged.emit(c.selected)
        c.update()
        self.remember_design_page()

    def size_canvas(self, state):
        """The canvas and the slide list take the slide's own size."""
        c = self.slide_canvas
        if (c.slide_w, c.slide_h) != slide_size(state):
            c.set_slide_size(state)
            stage = c.parentWidget()
            if hasattr(stage, "fit_slide"):
                stage.fit_slide()
        delegate = self.slide_strip.itemDelegate()
        if getattr(delegate, "slide", slide_size(state)) != slide_size(state):
            delegate.slide = slide_size(state)
            self.slide_strip.doItemsLayout()

    def remember_design_page(self):
        if self.active_project_path:
            name = self.active_project_path.name
            if self.last_pages.get(name)!=self.design_index:
                self.last_pages[name] = self.design_index
                self.save_home_preferences()

    def switch_design_page(self,index):
        if index < 0 or index==self.design_index:
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        self.update_current_thumbnail()
        self.show_design_page(index)

    def open_slide_menu(self,point):
        """Right click in the slide list: everything that can be done with that slide."""
        row = self.slide_strip.indexAt(point).row()
        menu = presentation_menu(self.slide_strip)
        menu.aboutToHide.connect(menu.deleteLater)

        def item(caption, callback, keys="", checked=None):
            action = menu.addAction(str(msg(caption)) + (f"\t{keys}" if keys else ""))
            if checked is not None:
                action.setCheckable(True)
                action.setChecked(checked)
            action.triggered.connect(lambda on=False: callback(on))
            return action

        item("New slide", lambda _on: self.insert_design_page(), "Ctrl+M")
        item("Slides from another presentation", lambda _on: self.take_slides())
        if row >= 0:
            self.slide_strip.setCurrentRow(row)             # what is chosen here is for this slide
            page = self.design_pages[row]
            item("Duplicate slide", lambda _on: self.duplicate_design_page(row), "Ctrl+D")
            item("Duplicate with Morph", lambda _on: self.duplicate_with_morph(row))
            menu.addSeparator()
            self.add_transition_menu(menu, self.slide_strip)
            item("Slide music", lambda _on: self.edit_playlist(row=row))
            item("Slide settings", lambda _on: self.slide_options())
            from app.widgets.slide_menu import add_submenu
            from app.window.slide_layouts import fill_slide_menu
            fill_slide_menu(self, add_submenu(menu, self.slide_strip, None, msg("Slide layout")), row)
            menu.addSeparator()
            item("Skip in presentation", lambda on: self.skip_design_page(row, on), checked=bool(page.get("skipped")))
            item("Pin as reference", lambda on: self.pin_reference(row, on), checked=bool(page.get("reference")))
            from app.slide_master import deck_master, has_content
            if has_content(deck_master(self.design_pages)):
                item("Show slide master", lambda _on: self.toggle_master_on_slide(row), checked=not page.get("no_master"))
            menu.addSeparator()
            item("Delete slide", lambda _on: self.delete_design_page(row), "Del").setEnabled(len(self.design_pages) > 1)
        menu.exec(self.slide_strip.viewport().mapToGlobal(point))

    def add_transition_menu(self, menu, parent):
        from app.widgets.slide_menu import add_submenu
        self.fill_transition_menu(add_submenu(menu, parent, "transition", msg("Transition")))

    def open_transition_menu(self):
        """The transitions under their button in the panel."""
        button = self.transition_button
        menu = presentation_menu(button)
        menu.aboutToHide.connect(menu.deleteLater)
        self.fill_transition_menu(menu)
        menu.addSeparator()
        again = menu.addAction(str(msg("Duplicate with Morph")))
        again.triggered.connect(lambda _on=False: self.duplicate_with_morph(self.design_index))
        menu.exec(button.mapToGlobal(QPoint(0, button.height() + 4)))

    def duplicate_with_morph(self, row):
        """A copy that is reached by Morph: what is moved or changed on it flows there in the show."""
        from app.window.morph_pairs import choose_transition
        before = len(self.design_pages)
        self.duplicate_design_page(row)
        if len(self.design_pages) > before:
            choose_transition(self.design_pages[row + 1], "morph")
            self.save_recovery_copy()

    def fill_transition_menu(self, moves):
        """The transitions, for the slide that is open."""
        from app import pro
        page = self.design_pages[self.design_index]
        from app.widgets.transition_picker import add_transition_grid

        def use(style):
            if style in pro.TRANSITIONS and style != page.get("transition") and not pro.allowed():
                pro.offer()
                return
            from app.window.morph_pairs import choose_transition
            choose_transition(self.design_pages[self.design_index], style)
            self.save_recovery_copy()
        moves.transition_grid = add_transition_grid(moves, use, lambda: self.design_pages[self.design_index].get("transition", "none"))

    def skip_design_page(self, row, skipped):
        self.capture_design_page()
        self.design_pages[row] = {**self.design_pages[row], "skipped": skipped}
        self.rebuild_slide_strip()

    def pin_reference(self, row, pinned):
        for number, page in enumerate(self.design_pages):
            page["reference"] = pinned and number == row

    def delete_design_page(self, row=None):
        """Takes a slide out; Undo brings it back. A presentation keeps at least one slide."""
        row = self.design_index if row is None else row
        if len(self.design_pages) < 2 or not 0 <= row < len(self.design_pages) or getattr(self, "master_editing", False):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        from app.show_timing import DECK_KEY
        from app.slide_master import MASTER_KEY
        icons = self.capture_strip_icons()
        gone = self.design_pages.pop(row)
        for key in (MASTER_KEY, DECK_KEY):                  # these belong to the presentation, not to its first slide
            if gone.get(key):
                self.design_pages[0][key] = gone.pop(key)
        # Every slide remembers where its own undo stood: what is newer than that is undone first.
        bin_ = next((page["bin"] for page in self.design_pages if page.get("bin")), [])
        bin_.append((row, gone))
        for page in self.design_pages:
            marks = page.get("bin_marks", [])[:len(bin_) - 1]
            marks += [None] * (len(bin_) - 1 - len(marks))
            page["bin"], page["bin_marks"] = bin_, [*marks, (page.get("undo") or [None])[-1]]
        here = self.design_index - (row < self.design_index)
        self.show_design_page(min(here, len(self.design_pages) - 1))
        if icons:
            icons.pop(row)
        self.rebuild_slide_strip(icons)
        self.refresh_history_buttons()

    def slide_to_bring_back(self):
        """Whether the last thing done, as far as this slide knows, was deleting a slide."""
        if getattr(self, "master_editing", False) or not 0 <= self.design_index < len(self.design_pages):
            return False
        page, stack = self.design_pages[self.design_index], self.slide_canvas.undo_stack
        bin_ = next((one["bin"] for one in self.design_pages if one.get("bin")), None)
        if not bin_:
            return False
        marks = page.get("bin_marks", [])
        return not stack or (len(marks) == len(bin_) and marks[-1] is stack[-1])

    def bring_back_slide(self):
        from app.limits import room_for_slides
        if not room_for_slides(self, len(self.design_pages)):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        icons = self.capture_strip_icons()
        bin_ = next(page["bin"] for page in self.design_pages if page.get("bin"))
        row, page = bin_[-1]
        if not self.room_for_models(page["items"]):
            return
        bin_.pop()
        page.pop("uid", None)                               # to someone editing along it is a new slide
        page["bin"] = bin_
        for one in self.design_pages:
            one["bin_marks"] = one.get("bin_marks", [])[:len(bin_)]
        row = min(row, len(self.design_pages))
        self.design_pages.insert(row, page)
        self.show_design_page(row)
        if icons:
            icons.insert(row, None)
        self.rebuild_slide_strip(icons)
        self.show_new_slide()
        self.refresh_history_buttons()

    def duplicate_design_page(self,row):
        from app.limits import room_for_slides
        if not room_for_slides(self, len(self.design_pages)):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        if not self.room_for_models(self.design_pages[row]["items"]):
            return
        clone = deepcopy({key: value for key, value in self.design_pages[row].items() if key not in ("bin", "bin_marks")})
        clone.pop("cue_id",None)
        clone.update(undo=[],redo=[],selection=-1)
        from app.contest import fresh_poll_ids
        fresh_poll_ids(clone["items"], [i.get("poll_id") for i in clone["items"]])
        for key in ("master_id","reference","versions","deck_master","deck_show","bin","bin_marks"):
            clone.pop(key,None)
        icons = self.capture_strip_icons()
        self.design_pages.insert(row+1,clone)
        self.show_design_page(row+1)
        if icons:
            icons.insert(row+1, None)
        self.rebuild_slide_strip(icons)
        self.show_new_slide()

    def slide_options(self):
        dialog, layout = self.tool_dialog("Slide settings")
        page = self.design_pages[self.design_index]
        layout.addWidget(localized_widget(QLabel,msg("Speaker notes")))
        notes = QTextEdit()
        notes.setAcceptRichText(False)
        notes.setPlainText(page.get("speaker_notes",""))
        notes.setMinimumHeight(110)
        layout.addWidget(notes)
        layout.addWidget(localized_widget(QLabel,msg("Transition")))
        transition = QComboBox()
        from app import pro
        for value,label in TRANSITIONS.items():
            add_choice(transition,label,value)
            if value in pro.TRANSITIONS:
                index = transition.count() - 1
                transition.setItemText(index, f"{transition.itemText(index)}  ·  Pro")
        transition.setCurrentIndex(max(0,transition.findData(page.get("transition","none"))))
        layout.addWidget(transition)
        every_slide = QCheckBox(msg("Use this transition on every slide"))
        set_caption(every_slide, "setText", msg("Use this transition on every slide"))
        layout.addWidget(every_slide)
        from PySide6.QtWidgets import QDoubleSpinBox
        layout.addWidget(localized_widget(QLabel,msg("Move to the next slide")))
        timing = QDoubleSpinBox()
        timing.setRange(0, 3600)
        timing.setDecimals(1)
        timing.setSingleStep(1)
        timing.setSuffix(" " + str(msg("s")))
        timing.setSpecialValueText(str(msg("On click")))
        timing.setValue(float(page.get("advance_after") or 0))
        layout.addWidget(timing)
        every_time = QCheckBox(msg("Use this time on every slide"))
        layout.addWidget(every_time)
        save = self.make_button(msg("Apply"),"primary",dialog.accept)
        layout.addWidget(save,0,Qt.AlignRight)
        if dialog.exec():
            style = transition.currentData()
            if style in pro.TRANSITIONS and style != page.get("transition") and not pro.allowed():
                style = page.get("transition", "none")     # a slide keeps a Pro transition it has, but gets no new one
                pro.offer()
            from app.window.morph_pairs import choose_transition
            if style != page.get("transition", "none"):
                choose_transition(self.design_pages[self.design_index], style)
            self.design_pages[self.design_index]["speaker_notes"] = notes.toPlainText()
            if every_slide.isChecked():
                for other in self.design_pages:
                    if style != other.get("transition", "none") and (style not in pro.TRANSITIONS or pro.allowed()):
                        choose_transition(other, style)
            for other in (self.design_pages if every_time.isChecked() else [self.design_pages[self.design_index]]):
                if timing.value() > 0:
                    other["advance_after"] = round(timing.value(), 1)
                else:
                    other.pop("advance_after", None)
            self.save_recovery_copy()

    def current_theme_id(self):
        pages = getattr(self, "design_pages", None) or []
        index = getattr(self, "design_index", 0)
        return pages[index].get("theme") if 0 <= index < len(pages) else None

    def insert_layout_page(self, layout):
        """Add a slide built from `layout`, in the theme of the slide that is open."""
        if layout == "blank":
            self.insert_design_page()
            return
        from app.limits import room_for_slides
        if not room_for_slides(self, len(self.design_pages)):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        current = self.design_pages[self.design_index]
        theme_id = current.get("theme")
        palette = THEMES.get(theme_id) or derived_theme(current["background"])
        new_page = build_layout(theme_id, layout, t=palette)
        refit_items(new_page["items"], slide_size(False), slide_size(current))
        put_size(new_page, current.get("size"))
        new_page.pop("transition", None)
        if theme_id not in THEMES:
            new_page.pop("theme", None)
        index = self.design_index + 1
        self.design_pages.insert(index, new_page)
        self.show_design_page(index)
        self.rebuild_slide_strip()
        self.show_new_slide()

    def style_add_page_button(self, light):
        button = getattr(self, "add_page_button", None)
        if button is None:
            return
        if hasattr(self, "all_text_button"):
            from app.graphics import ui_icon_pixmap
            self.all_text_button.setIcon(QIcon(ui_icon_pixmap("text-lines", "#2b3036" if light else "#e2e8f0", 18,
                                                              self.devicePixelRatioF())))
            self.all_text_button.setStyleSheet(
                "QToolButton {background:transparent;border:0;border-radius:8px;padding:0;min-height:32px;max-height:32px;}"
                f" QToolButton:hover {{background:{'#ebecee' if light else '#303236'};}}")
        surface, hover, ink, line = (("#ffffff", "#ebecee", "#2b3036", "#d7dade") if light else
                                     ("#24262a", "#303236", "#e2e8f0", "#3a3c41"))
        chevron = (APP_DIR / "assets" / "ui" / f"chevron-down-{'light' if light else 'dark'}.svg").as_posix()
        # "+" and its layout arrow read as one rounded control with a thin divider.
        button.setStyleSheet(f"""
            QToolButton {{background:{surface};color:{ink};border:0;border-radius:8px;
                padding:0 18px 0 0;font-size:18px;min-height:32px;max-height:32px;}}
            QToolButton:hover {{background:{hover};}}
            QToolButton::menu-button {{width:18px;border:0;border-left:1px solid {line};
                border-top-right-radius:8px;border-bottom-right-radius:8px;background:transparent;}}
            QToolButton::menu-button:hover {{background:{hover};}}
            QToolButton::menu-arrow {{image:url({chevron});width:10px;height:10px;}}
        """)

    def layout_menu(self, parent):
        menu = presentation_menu(parent)
        for layout in LAYOUTS:
            action = menu_caption(menu, "addAction", msg(LAYOUT_NAMES[layout]))
            action.triggered.connect(lambda checked=False, name=layout: self.insert_layout_page(name))
        own = []

        def add_own():
            """The presentation's own layouts, as they are now, under the ready-made ones."""
            from app.slide_master import deck_master, layouts_of
            from app.window.slide_layouts import insert_from_layout
            while own:
                action = own.pop()
                menu.removeAction(action)
                action.deleteLater()
            layouts = layouts_of(deck_master(self.design_pages))
            if layouts:
                own.append(menu.addSeparator())
            for layout in layouts:
                action = menu.addAction(layout["name"].replace("&", "&&"))
                action.triggered.connect(lambda checked=False, key=layout["id"]: insert_from_layout(self, key))
                own.append(action)
        menu.aboutToShow.connect(add_own)
        return menu

    def choose_deck_palette(self):
        """Pick a presentation theme; it recolours every slide and sets the fonts."""
        dialog, layout = self.tool_dialog("Presentation theme")
        dialog.setMinimumWidth(1000)
        note = localized_widget(QLabel, msg("The theme sets colours and fonts on every slide. Photos and pictures stay as they are."))
        note.setWordWrap(True)
        layout.addWidget(note)
        light = self._theme_is_light
        card, ink, edge, accent = (("#ffffff", "#2b3036", "#d7dade", "#ea3d14") if light else
                                   ("#24262a", "#e2e8f0", "#414449", "#ff7a52"))
        grid = QGridLayout()
        grid.setSpacing(12)
        current = self.current_theme_id()
        from app import pro
        kit = pro.part("brand_kit")
        kept = mine = None
        choices = list(THEMES.items())
        if kit:
            kept = kit.load()
            mine = kit.theme_id(kept or kit.START)
            choices.insert(0, ("my brand", THEMES[mine]))
            if str(current or "").startswith(kit.PREFIX):
                current = "my brand"
        for number, (theme_id, palette) in enumerate(choices):
            first = build_layout(mine if theme_id == "my brand" else theme_id, "title")
            logo = kit.logo_item(kept, first) if kept and theme_id == "my brand" else None
            if logo:
                first["items"].insert(0, logo)
            image = self.render_design_page(first, 384, 216)
            tile = QToolButton()
            tile.setObjectName("themeTile")
            # The tile's own sheet wins over the window's button rules (which drop borders).
            tile.setStyleSheet(f"""
                QToolButton {{background:{card};color:{ink};border:2px solid {accent if theme_id == current else "transparent"};
                    border-radius:3px;padding:8px 8px 6px 8px;font-size:12px;font-weight:600;}}
                QToolButton:hover {{background:{card};border-color:{accent if theme_id == current else edge};}}
            """)
            tile.setCheckable(True)
            tile.setChecked(theme_id == current)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setIcon(QIcon(QPixmap.fromImage(image)))
            tile.setIconSize(QSize(160, 90))
            set_caption(tile, "setText", msg(palette["name"]) if theme_id != "my brand" else msg("{0}  ·  {1}", msg(palette["name"]), pro.MARK))
            set_caption(tile, "setAccessibleName", msg(palette["name"]))
            tile.clicked.connect(lambda checked=False, choice=theme_id: (dialog.setProperty("themeChoice", choice), dialog.accept()))
            grid.addWidget(tile, number // 5, number % 5)
        from PySide6.QtWidgets import QFrame, QScrollArea, QWidget
        from app.design import SCROLL
        host, scroll = QWidget(), QScrollArea()
        host.setObjectName("themeGrid")
        host.setLayout(grid)
        grid.setContentsMargins(0, 0, 8, 0)
        scroll.setObjectName("themeScroll")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidgetResizable(True)
        scroll.setWidget(host)
        scroll.setStyleSheet("QScrollArea#themeScroll, QScrollArea#themeScroll > QWidget, QWidget#themeGrid {background:transparent;border:0;}" + SCROLL)
        scroll.setMinimumWidth(host.sizeHint().width() + 12)
        scroll.setFixedHeight(min(host.sizeHint().height(), max(300, self.screen().availableGeometry().height() - 260)))
        layout.addWidget(scroll)
        chosen = host.findChildren(QToolButton)
        dialog.show_chosen = QTimer(dialog, singleShot=True, interval=0)
        dialog.show_chosen.timeout.connect(lambda: scroll.ensureWidgetVisible(next((tile for tile in chosen if tile.isChecked()), chosen[0])))
        dialog.show_chosen.start()
        if dialog.exec() and dialog.property("themeChoice"):
            if dialog.property("themeChoice") == "my brand":
                self.make_brand()
            else:
                self.apply_deck_theme(dialog.property("themeChoice"))

    def make_brand(self):
        """The window of one's own logo, colours and fonts, and then every slide in them."""
        from app import pro
        if not pro.allowed():
            pro.offer()
            return
        kit = pro.part("brand_kit")
        window = pro.part("brand_window").BrandWindow(self, self.render_design_page, kit.load(), self.deck_size())
        window.finished.connect(window.deleteLater)
        if window.exec():
            self.apply_deck_theme(kit.theme_id(window.brand), window.brand)

    def apply_deck_theme(self, theme_id, brand=None):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        for page in self.design_pages:
            restyle_page(page, theme_id)
        from app import pro
        kit = pro.part("brand_kit")
        if kit:
            kit.put_logo(self.design_pages, brand)  # another theme takes the brand's logo off again
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()
        self.save_recovery_copy()

    def start_show(self, from_here=False):
        """F5: the presentation being edited from its first slide, Shift+F5 from the slide that is open. With a second screen
        the question which screen shows what comes first, as everywhere. On the other pages: the list to choose from."""
        if self.pages.currentWidget() is not self.create_page:
            if self.pages.currentWidget() is not self.live_page:
                self.open_live_control()
            return
        if from_here or len(QGuiApplication.screens()) < 2:
            self.show_edited(from_here)
            return
        self.close_slide_master()
        self.slide_canvas.finish_inline_edit()
        # The show on two screens takes the saved presentation.
        if (self.active_project_path is None or self._tab_differs()) and not self.save_design_project():
            return
        self.present_home_project(self.active_project_path)

    def preview_design(self, *_):
        self.show_edited(True)

    def show_edited(self, from_here):
        self.close_slide_master()
        self.slide_canvas.finish_inline_edit()
        pages = self.capture_design_page()
        from app.window.zoom_link import refresh_all
        refresh_all(self)
        pages = self.design_pages
        visible = [i for i,page in enumerate(pages) if not page.get("skipped")]
        if not visible:
            QMessageBox.information(self,msg("Preview"),msg("All slides are skipped."))
            return
        # Start at the slide being edited (or the next one shown).
        start = next((n for n,i in enumerate(visible) if i >= self.design_index), 0) if from_here else 0
        from app.show_timing import show_options
        self.run_solo_show([pages[i] for i in visible], start, playlist=self.project_playlist,
                           folder=self.active_project_path, options=show_options(pages))

    def run_solo_show(self, pages, start=0, screen=None, playlist=None, folder=None, options=None):
        """Full screen on one screen: tap right for the next slide, left for the previous, hold for the menu."""
        from app.widgets.solo_show import SoloShow
        from app.sharp_display import prepare_show
        target = screen or self.screen()
        from app.displays import device_for_screen, screen_for_device
        device = device_for_screen(target)
        restore_display = prepare_show(self, target)
        editing = self.pages.currentWidget() is getattr(self, "create_page", None)
        if editing:
            self.slide_canvas.motion.sync([])
            self.slide_canvas.media_suspended = True
        # Looked up again: a display that was switched may have become a new screen to Qt.
        screen = (screen_for_device(device) if device else None) or screen or self.screen()
        if screen not in QGuiApplication.screens():
            screen = self.screen()
        show = SoloShow(self,pages,start,playlist,folder,options)
        show.setScreen(screen)
        show.setGeometry(screen.geometry())
        enabled = [shortcut for shortcut in self.shortcuts if shortcut.isEnabled()]
        self._solo_show = show
        try:
            for shortcut in enabled:
                shortcut.setEnabled(False)
            show.setWindowState(Qt.WindowState.WindowFullScreen)
            show.exec()
        finally:
            self._solo_show = None
            for shortcut in enabled:
                shortcut.setEnabled(True)
            show.deleteLater()                      # once the events run again
            restore_display()
            if editing:
                self.slide_canvas.media_suspended = False
                self.slide_canvas.update()
                self.slide_canvas.setFocus()
        polls = show.__dict__.get("_polls")
        if polls is not None:
            from app.widgets.contest_results import keep_results, show_results
            tab = self.workspace_tabs.currentIndex()
            name = (self._project_manifest(Path(folder)).get("name") if folder
                    else self.workspace_tabs.tabText(tab) if tab > 0 else "")
            results = keep_results(polls, name)
            if results:
                show_results(self, results)

    def project_show_pages(self, folder):
        """The slides of a saved presentation, ready to show (skipped ones left out)."""
        folder = Path(folder)
        manifest = self._project_manifest(folder)
        pages = []
        for data in manifest.get("design_pages") or []:
            page = deepcopy(data)
            if page.get("skipped"):
                continue
            try:
                self.load_motion_paths(page, folder)
                pages.append(self.unpack_page(page))
            except (KeyError, TypeError, ValueError):
                continue
        if not pages:
            # Older projects keep only pictures of their slides.
            for name in manifest.get("slides", []):
                image = folder / "slides" / Path(str(name)).name
                if image.is_file():
                    pages.append({"background": QColor("#000000"), "items": [
                        {"type": "image", "path": str(image), "x": 0, "y": 0, "w": 960, "h": 540,
                         "font": 36, "color": QColor("#ffffff"), "opacity": 100}]})
        return pages

    def present_on_this_screen(self, folder, screen=None):
        if not self.unlock_presentation(folder) or not self.presentation_whole(folder):
            return
        pages = self.project_show_pages(folder)
        if not pages:
            QMessageBox.information(self, msg("Present on this screen"), msg("This presentation has no slides to show."))
            return
        from app.show_timing import show_options
        manifest = self._project_manifest(Path(folder))
        self.run_solo_show(pages, 0, screen, playlist=self.presentation_tracks(manifest),
                           folder=Path(folder), options=show_options(manifest.get("design_pages") or []))

    def new_slide_by_key(self):
        if self.pages.currentWidget() is self.create_page and not getattr(self, "master_editing", False) and not self.all_text_open():
            self.insert_design_page()

    def insert_design_page(self):
        from app.limits import room_for_slides
        if not room_for_slides(self, len(self.design_pages)):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        icons = self.capture_strip_icons()
        index = self.design_index+1
        self.design_pages.insert(index,self.blank_design_page())
        self.show_design_page(index)
        if icons:
            icons.insert(index, None)
        self.rebuild_slide_strip(icons)
        self.show_new_slide()

    def show_new_slide(self):
        strip = self.slide_strip
        strip.doItemsLayout()
        strip.scrollToItem(strip.currentItem())

    def move_design_page(self,source,target):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        icons = self.capture_strip_icons()
        if icons:
            icons.insert(target, icons.pop(source))
        active = self.design_pages[self.design_index]
        self.design_pages.insert(target,self.design_pages.pop(source))
        self.design_index = next(i for i,page in enumerate(self.design_pages) if page is active)
        self.remember_design_page()
        self.rebuild_slide_strip(icons)

    def queue_thumbnail(self):
        if not self.thumb_timer.isActive():
            self.thumb_timer.start()

    def update_current_thumbnail(self):
        if getattr(self, "master_editing", False):
            return     # the canvas shows the master, not this slide
        row = self.slide_strip.item(self.design_index)
        if row is not None:
            image = self.create_slide_image(256,144)
            row.setIcon(QIcon(QPixmap.fromImage(image)))

    def render_design_page(self,page,width,height):
        self.page_renderer.set_slide_size(page)
        self.page_renderer.items = page["items"]
        self.page_renderer.background = page["background"]
        self.page_renderer.background_image = page.get("background_image","")
        self.page_renderer.background_style = page.get("background_style")
        return self.create_slide_image(width,height,self.page_renderer)

    def capture_strip_icons(self):
        if self.slide_strip.count() != len(self.design_pages):
            return []
        master = self.design_pages[self.design_index].get("master_id")
        return [
            None if (i == self.design_index and self.thumb_timer.isActive())
            or (master and page.get("follows") == master) else self.slide_strip.item(i).icon()
            for i, page in enumerate(self.design_pages)
        ]

    def rebuild_slide_strip(self, icons=()):
        if not getattr(self, "master_editing", False):
            # Slides moved, came or went: numbers on the master's copies follow.
            from app.slide_master import apply_master
            from app.show_timing import keep_options_first
            keep_options_first(self.design_pages)
            changed = apply_master(self.design_pages)
            if changed:
                icons = [None if i in changed else icon for i, icon in enumerate(icons)]
            if self.design_index in changed:
                c = self.slide_canvas
                c.items = [dict(item) for item in self.design_pages[self.design_index]["items"]]
                c.selected = -1
                c.selection_group = []
                c.update()
        strip = self.slide_strip
        blocked = strip.blockSignals(True)
        strip.clear()
        for i,page in enumerate(self.design_pages):
            icon = icons[i] if i < len(icons) else None
            if icon is None or icon.isNull():
                image = self.render_design_page(page,256,144)
                icon = QIcon(QPixmap.fromImage(image))
            row = QListWidgetItem(icon,f"{msg('Slide')} {i+1}")
            if page.get("skipped"):
                font = row.font()
                font.setStrikeOut(True)
                row.setFont(font)
                set_caption(row,"setToolTip",msg("Skip in presentation"))
            row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            strip.addItem(row)
        strip.setCurrentRow(self.design_index)
        strip.scrollToItem(strip.currentItem())
        strip.blockSignals(blocked)
        self.refresh_slide_position()

    def restore_design_strip(self,state):
        self.design_pages = list(state.get("design_pages") or ())
        if not self.design_pages:                  # a new one: not the size of the presentation left behind
            self.design_pages = [self.blank_design_page()]
        self.design_index = state.get("design_index",0)
        self.size_canvas(self.design_pages[min(max(0, self.design_index), len(self.design_pages) - 1)])
        self.refresh_music_badge()
        self.capture_design_page()
        self.rebuild_slide_strip(state.get("strip_icons", ()))

    def start_blank_slide(self):
        state = {"project_path": None, "slides": []}
        # It opens straight into the editor with a provisional name; the first save asks the real one.
        key = self.create_scratch_tab(state, select=True)
        size = self.new_deck_size()
        if size:
            self.set_deck_size(size)
            self._record_saved_signature(key, force=True)     # still untouched: nothing to save yet
            self.discard_recovery_copy(key)
        return key

    def start_portrait_slide(self):
        """A new presentation with a tall 9:16 slide."""
        key = self.start_blank_slide()
        self.set_deck_portrait(True)
        return key

    def open_picture_file(self, path):
        """A picture opened from Windows ("Open with Shine Up"): a new presentation with it on the slide."""
        path = Path(path)
        if not path.is_file():
            return False
        if path.suffix.lower() == ".shineup":
            self.open_shineup(path)
            return True
        if path.suffix.lower() in (".pdf", ".pptx"):
            # A PDF or PowerPoint file opened from Windows comes in like Import does.
            self.import_presentation([str(path)])
            return True
        self.start_blank_slide()
        canvas = self.slide_canvas
        if not canvas.add_image(str(path)):
            return False
        item = canvas.items[-1]
        # As large as the slide allows, keeping its shape.
        source = canvas.image_cache.get(str(path))
        if source is not None and not source.isNull() and source.width() and source.height():
            scale = min((canvas.slide_w - 80) / source.width(), (canvas.slide_h - 60) / source.height())
            item["w"], item["h"] = round(source.width() * scale), round(source.height() * scale)
            item["x"], item["y"] = round((canvas.slide_w - item["w"]) / 2), round((canvas.slide_h - item["h"]) / 2)
        canvas.update()
        return True

    def open_create_slide(self):
        self._active_project_view = "create"
        self.projector_timer.stop()
        self.projector.hide()
        self.animate_page_entry(self.create_page)
        self.slide_canvas.update()
