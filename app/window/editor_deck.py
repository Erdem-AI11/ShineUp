"""Slide deck operations: pages, music, masters, versions, previews."""
import uuid
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, QTimer, Qt
from PySide6.QtGui import QGuiApplication, QColor, QCursor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
)

from app.core import APP_DIR, add_choice, localized_widget, menu_caption, msg, presentation_menu, set_caption
from app.graphics import TRANSITIONS, motion_item
from app.slide_size import is_portrait, refit_items, slide_size
from app.themes import LAYOUT_NAMES, LAYOUTS, THEMES, build_layout, derived_theme, restyle_page
from app.widgets.media import SlidePlaylist
from app.widgets.panels import DesignPreview


class EditorDeckMixin:
    @staticmethod
    def page_metadata(page):
        return {k:page[k] for k in ("master_id","follows","reference","versions","music","playlist","slide_audio","cue_id","speaker_notes","transition","theme","layout","size","deck_master","no_master","deck_show","advance_after","background_style") if k in page}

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

    def tool_dialog(self,title):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        dialog = QDialog(self)
        dialog.setWindowTitle(msg(title))
        dialog.setMinimumWidth(475)
        light = self._theme_is_light
        bg,card,ink,edge,hover = (("#f6f7f8","#ffffff","#2b3036","#d7dade","#ebecee") if light else
                                  ("#131316","#24262a","#e2e8f0","#414449","#303236"))
        dialog.setStyleSheet(self.borderless_buttons(f"""
            QDialog {{background:{bg};color:{ink};}}
            QLabel,QCheckBox {{background:transparent;color:{ink};}}
            QListWidget,QComboBox,QLineEdit,QComboBox QAbstractItemView {{background:{card};color:{ink};border:1px solid {edge};border-radius:8px;padding:6px;selection-background-color:#5c5d5f;selection-color:white;}}
            QListWidget::item {{padding:5px;}}
            QPushButton {{background:{card};color:{ink};border:1px solid {edge};border-radius:9px;padding:5px 12px;}}
            QPushButton:hover {{background:{hover};border-color:#8e8f91;}}
            QPushButton#primary {{background:#555658;color:white;border-color:#696a6c;}}
            QPushButton:disabled {{background:{bg};color:{edge};}}
            QSlider::groove:horizontal {{background:{edge};height:4px;border-radius:2px;}}
            QSlider::sub-page:horizontal {{background:#83878e;}}
            QSlider::handle:horizontal {{background:#8c9199;border-radius:7px;width:14px;margin:-5px 0;}}
        """))
        dialog.finished.connect(dialog.deleteLater)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20,18,20,18)
        layout.setSpacing(10)
        return dialog,layout

    def page_preview(self,label,page):
        label.setPixmap(QPixmap.fromImage(self.render_design_page(page,320,180)))

    def page_tool_done(self):
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()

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

    def edit_master_layout(self):
        dialog,layout = self.tool_dialog("Master layout")
        source = self.design_pages[self.design_index]
        layout.addWidget(QLabel(msg("Link slides to this layout. Matching object types follow their position and size.")))
        rows = QListWidget()
        layout.addWidget(rows)
        for i,page in enumerate(self.design_pages):
            if page is source:
                continue
            row = QListWidgetItem(f"{msg('Slide')} {i+1}",rows)
            row.setData(Qt.UserRole,i)
            row.setCheckState(Qt.Checked if source.get("master_id") and page.get("follows")==source["master_id"] else Qt.Unchecked)
            if page.get("master_id"):
                row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsEnabled)
        layout.addWidget(self.make_button(msg("Apply"),"primary",dialog.accept))
        if not dialog.exec():
            return
        master = source.setdefault("master_id",uuid.uuid4().hex)
        source.pop("follows",None)
        slots = {}
        for item in source["items"]:
            slots.setdefault(item.get("type","text"),[]).append(item.setdefault("layout_slot",uuid.uuid4().hex))
        for j in range(rows.count()):
            row = rows.item(j)
            page = self.design_pages[row.data(Qt.UserRole)]
            if row.checkState()==Qt.Checked:
                if page.get("master_id"):
                    continue
                if page.get("follows")!=master:
                    used = {}
                    for item in page["items"]:
                        kind = item.get("type","text")
                        idx = used.get(kind,0)
                        used[kind] = idx+1
                        if idx<len(slots.get(kind,[])):
                            item["layout_slot"] = slots[kind][idx]
                        else:
                            item.pop("layout_slot",None)
                page["follows"] = master
            elif page.get("follows")==master:
                page.pop("follows",None)
        self.sync_master_layout(source)
        self.page_tool_done()

    def slide_versions(self):
        dialog,layout = self.tool_dialog("Slide versions")
        page = self.design_pages[self.design_index]
        versions = page.setdefault("versions",[])
        rows = QListWidget()
        layout.addWidget(rows)
        pair = QHBoxLayout()
        layout.addLayout(pair)
        current,saved = QLabel(),QLabel()
        pair.addWidget(current)
        pair.addWidget(saved)
        self.page_preview(current,page)
        for version in versions:
            rows.addItem(version["name"])
        restore = self.make_button(msg("Restore version"),"secondary",dialog.accept)
        def selected(index):
            restore.setEnabled(index>=0)
            if index>=0:
                self.page_preview(saved,self.unpack_page(versions[index]["page"]))
        rows.currentRowChanged.connect(selected)
        def create():
            name,ok = QInputDialog.getText(dialog,msg("Slide versions"),msg("Name"),text=datetime.now().strftime("%d.%m.%Y %H:%M:%S"))
            if ok and name.strip():
                versions.append({"name":name.strip(),"page":self.snapshot_page(page)})
                rows.addItem(name.strip())
                rows.setCurrentRow(len(versions)-1)
        layout.addWidget(self.make_button(msg("Create version"),"primary",create))
        layout.addWidget(restore)
        rows.setCurrentRow(len(versions)-1)
        selected(rows.currentRow())
        if dialog.exec() and rows.currentRow()>=0:
            self.record_page_edit(page)
            page.update(self.unpack_page(versions[rows.currentRow()]["page"]),selection=-1)
            self.sync_master_layout(page)
            self.page_tool_done()

    def object_label(self,item,index):
        return f"{index+1} · "+str(item.get("text") or (Path(item["path"]).name if item.get("path") else msg((item.get("shape") or item.get("type","text")).title())))[:55]

    def compare_slides(self):
        dialog,layout = self.tool_dialog("Compare slides")
        source = self.design_pages[self.design_index]
        pages = QComboBox()
        for i,page in enumerate(self.design_pages):
            if page is not source:
                pages.addItem(f"{msg('Slide')} {i+1}",i)
                if page.get("reference"):
                    pages.setCurrentIndex(pages.count()-1)
        layout.addWidget(pages)
        grid = QGridLayout()
        layout.addLayout(grid)
        left,right = QLabel(),QLabel()
        dest,ref = QComboBox(),QComboBox()
        for col,(label,combo) in enumerate(((left,dest),(right,ref))):
            grid.addWidget(QLabel(msg("Current slide" if col==0 else "Reference slide")),0,col)
            grid.addWidget(label,1,col)
            grid.addWidget(combo,2,col)
        for i,o in enumerate(source["items"]):
            dest.addItem(self.object_label(o,i),i)
        def update_reference():
            ref.clear()
            if pages.currentIndex()>=0:
                page = self.design_pages[pages.currentData()]
                self.page_preview(right,page)
                for i,o in enumerate(page["items"]):
                    ref.addItem(self.object_label(o,i),i)
            else:
                right.setText(msg("Add another slide to compare."))
        pages.currentIndexChanged.connect(update_reference)
        update_reference()
        self.page_preview(left,source)
        def match(keys):
            if dest.currentIndex()<0 or ref.currentIndex()<0:
                return
            item = source["items"][dest.currentData()]
            if item.get("locked"):
                QMessageBox.information(dialog,msg("Compare slides"),msg("Unlock position"))
                return
            other = self.design_pages[pages.currentData()]["items"][ref.currentData()]
            self.record_page_edit(source)
            item.update({k:other[k] for k in keys})
            for k in ("_auto_base_x","_auto_base_w"):
                item.pop(k,None)
            self.sync_master_layout(source)
            self.page_preview(left,source)
            self.page_tool_done()
        for caption,keys in (("Match horizontal position",("x",)),("Match vertical position",("y",)),("Match size",("w","h"))):
            button = self.make_button(msg(caption),"secondary",lambda checked=False,k=keys:match(k))
            button.setEnabled(bool(dest.count() and pages.count()))
            layout.addWidget(button)
        dialog.exec()

    def deck_replace(self):
        dialog,layout = self.tool_dialog("Find and replace")
        mode = QComboBox()
        mode.addItems([msg("Text"),msg("Font")])
        layout.addWidget(mode)
        find,replacement = QLineEdit(),QLineEdit()
        for field,caption in ((find,"Find"),(replacement,"Replace with")):
            field.setPlaceholderText(msg(caption))
            layout.addWidget(field)
        rows = QListWidget()
        layout.addWidget(rows)
        def hits():
            rows.clear()
            term = find.text()
            if not term:
                return
            for i,page in enumerate(self.design_pages):
                for j,item in enumerate(page["items"]):
                    if item.get("type","text") not in ("text","shape") or item.get("countdown") and not mode.currentIndex():
                        continue
                    value = item.get("font_family","Segoe UI") if mode.currentIndex() else item.get("text","")
                    if (value.casefold()==term.casefold() if mode.currentIndex() else term in value):
                        row = QListWidgetItem(f"{msg('Slide')} {i+1} · {self.object_label(item,j)}",rows)
                        row.setData(Qt.UserRole,(i,j))
                        row.setCheckState(Qt.Checked)
        find.textChanged.connect(hits)
        mode.currentIndexChanged.connect(hits)
        layout.addWidget(self.make_button(msg("Apply"),"primary",dialog.accept))
        if not dialog.exec() or (mode.currentIndex() and not replacement.text().strip()):
            return
        edited = set()
        for k in range(rows.count()):
            row = rows.item(k)
            if row.checkState()!=Qt.Checked:
                continue
            i,j = row.data(Qt.UserRole)
            page = self.design_pages[i]
            if i not in edited:
                self.record_page_edit(page)
                edited.add(i)
            item = page["items"][j]
            if mode.currentIndex():
                item["font_family"] = replacement.text().strip()
                if item.get("countdown"):
                    from app.countdown import fit_box
                    fit_box(self.slide_canvas,item)
            else:
                from app.all_text import write
                write(page["items"],(j,"text"),item["text"].replace(find.text(),replacement.text()))
        self.page_tool_done()

    def inspect_deck(self):
        dialog,layout = self.tool_dialog("Inspect presentation")
        rows = QListWidget()
        layout.addWidget(rows)
        def luminance(color):
            rgb = [v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in color.getRgbF()[:3]]
            return sum(v*w for v,w in zip(rgb,(.2126,.7152,.0722)))
        for i,page in enumerate(self.design_pages):
            for j,item in enumerate(page["items"]):
                if item.get("hidden"):
                    continue
                issues = []
                box = QRectF(item["x"],item["y"],item["w"],item["h"]).normalized()
                if not QRectF(0,0,*slide_size(page)).contains(box):
                    issues.append("Outside slide")
                if item.get("type")=="image" and (not Path(item.get("path","")).is_file() or (not motion_item(item) and QImage(str(item.get("path",""))).isNull())):
                    issues.append("Missing image")
                if item.get("type","text")=="text" and item.get("text","").strip():
                    if self.slide_canvas.text_layout(item).boundingRect().height()>box.height()+1:
                        issues.append("Text overflow")
                    behind = self.render_design_page({**page,"items":page["items"][:j]},240,135)
                    center = box.center()
                    bg = behind.pixelColor(max(0,min(239,int(center.x()/4))),max(0,min(134,int(center.y()/4))))
                    fg = QColor(item["color"])
                    alpha = fg.alphaF()*item.get("opacity",100)/100
                    ink = QColor.fromRgbF(*(alpha*a+(1-alpha)*b for a,b in zip(fg.getRgbF()[:3],bg.getRgbF()[:3])))
                    hi,lo = sorted((luminance(ink),luminance(bg)),reverse=True)
                    if (hi+.05)/(lo+.05)<(3 if item.get("font",36)>=24 else 4.5):
                        issues.append("Low contrast")
                for issue in issues:
                    row = QListWidgetItem(f"{msg('Slide')} {i+1} · {msg(issue)} · {self.object_label(item,j)}",rows)
                    row.setData(Qt.UserRole,(i,j))
        if not rows.count():
            layout.addWidget(QLabel(msg("No issues found.")))
        rows.itemClicked.connect(lambda _:dialog.accept())
        if dialog.exec() and rows.currentItem():
            i,j = rows.currentItem().data(Qt.UserRole)
            self.switch_design_page(i)
            self.slide_strip.setCurrentRow(i)
            self.slide_canvas.set_selection(self.slide_canvas.members(j))

    def blank_design_page(self):
        theme_id = self.current_theme_id()
        size = {"size": "portrait"} if self.deck_is_portrait() else {}
        if theme_id in THEMES:
            # A new slide in a themed presentation starts in that theme.
            return {"background":QColor(THEMES[theme_id]["background"]),"items":[],"theme":theme_id,**size}
        return {"background":QColor(self.settings_default_color),"items":[],**size}

    def deck_is_portrait(self):
        pages = getattr(self, "design_pages", None) or []
        index = getattr(self, "design_index", 0)
        return bool(pages) and is_portrait(pages[min(max(0, index), len(pages) - 1)])

    def set_deck_portrait(self, portrait):
        """Turn the whole presentation to portrait (9:16) or landscape (16:9), refitting every slide."""
        if portrait == self.deck_is_portrait() or not self.design_pages:
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        new = slide_size(portrait)
        for page in self.design_pages:
            old = slide_size(page)
            refit_items(page["items"], old, new)
            page["undo"], page["redo"] = [], []
            if portrait:
                page["size"] = "portrait"
            else:
                page.pop("size", None)
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()
        self.save_recovery_copy()

    def choose_slide_size(self):
        menu = presentation_menu(self)
        portrait = self.deck_is_portrait()
        wide = menu.addAction(("✓ " if not portrait else "    ") + str(msg("Landscape (16:9)")))
        tall = menu.addAction(("✓ " if portrait else "    ") + str(msg("Portrait (9:16)")))
        chosen = menu.exec(QCursor.pos())
        if chosen is wide:
            self.set_deck_portrait(False)
        elif chosen is tall:
            self.set_deck_portrait(True)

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
        from app.slide_master import MASTER_KEY, apply_background, apply_master, keep_master_first, stored_items
        c = self.slide_canvas
        keep_master_first(self.design_pages)
        previous = self.design_pages[0].get(MASTER_KEY) or {}
        background = QColor(c.background).name()
        own_background = bool(previous.get("background")) or background != self._master_start[0] \
            or c.background_image != self._master_start[1]
        master = {"items": stored_items(c.saved_items()),
                  "background": background if own_background else None,
                  "background_image": c.background_image if own_background else ""}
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
        """The master's own objects leave every slide; slide backgrounds stay."""
        answer = QMessageBox.question(self, msg("Remove slide master"),
                                      msg("Remove the slide master and its objects from every slide?"))
        if answer != QMessageBox.StandardButton.Yes:
            return
        from app.slide_master import remove_master
        c = self.slide_canvas
        c.items = []
        self.master_editing = False
        remove_master(self.design_pages)
        self.slide_strip.setEnabled(True)
        self.show_master_bar(False)
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()

    def refresh_master_bar(self):
        bar = getattr(self, "master_bar", None)
        if bar is None or not getattr(self, "master_editing", False):
            return
        c = self.slide_canvas
        chosen = bool(c.selection_group) or 0 <= c.selected < len(c.items)
        self.master_remove_button.setEnabled(chosen)

    def open_slide_master(self, select_ref=None):
        """Edit what every slide shares: logo, footer, slide number, date, background."""
        if getattr(self, "master_editing", False) or not self.design_pages:
            return
        from app.slide_master import keep_master_first, live_items
        c = self.slide_canvas
        c.finish_inline_edit()
        self.capture_design_page()
        master = keep_master_first(self.design_pages) or {}
        page = self.design_pages[self.design_index]
        c.stop_entry_reveal()
        c.release_selection()
        c.motion.sync([])
        c.items = live_items(master.get("items", []))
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
        c.items.append(item)
        c.set_selection([len(c.items) - 1])
        c.previewChanged.emit()
        self.refresh_layer_list()

    def show_master_bar(self, shown):
        """The strip over the canvas that says the master is open, with its fields and Close."""
        bar = getattr(self, "master_bar", None)
        if bar is None:
            if not shown:
                return
            from PySide6.QtWidgets import QFrame, QPushButton
            bar = QFrame(self.preview_panel)
            bar.setObjectName("masterBar")
            row = QHBoxLayout(bar)
            row.setContentsMargins(12, 4, 6, 4)
            row.setSpacing(6)
            title = localized_widget(QLabel, msg("Slide master"))
            title.setObjectName("masterTitle")
            row.addWidget(title)
            row.addSpacing(8)
            for kind, caption in (("number", "Slide number"), ("date", "Date"), ("footer", "Footer")):
                button = localized_widget(QPushButton, msg(caption))
                button.setObjectName("masterField")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                set_caption(button, "setToolTip", msg("Add to every slide"))
                button.clicked.connect(lambda _=False, name=kind: self.add_master_field(name))
                row.addWidget(button)
            row.addSpacing(8)
            # Taking things off the master is as easy to find as putting them on.
            remove = localized_widget(QPushButton, "✕  " + str(msg("Remove selected")))
            remove.setObjectName("masterRemove")
            remove.setCursor(Qt.CursorShape.PointingHandCursor)
            set_caption(remove, "setToolTip", msg("Remove from every slide"))
            remove.clicked.connect(self.remove_selected_from_master)
            row.addWidget(remove)
            self.master_remove_button = remove
            drop = localized_widget(QPushButton, msg("Remove slide master"))
            drop.setObjectName("masterRemove")
            drop.setCursor(Qt.CursorShape.PointingHandCursor)
            drop.clicked.connect(self.remove_whole_master)
            row.addWidget(drop)
            self.slide_canvas.selectionChanged.connect(lambda _=None: self.refresh_master_bar())
            row.addSpacing(8)
            close = localized_widget(QPushButton, msg("Close master"))
            close.setObjectName("masterClose")
            close.setCursor(Qt.CursorShape.PointingHandCursor)
            close.clicked.connect(self.close_slide_master)
            row.addWidget(close)
            self.master_bar = bar
        if shown:
            light = bool(getattr(self, "_theme_is_light", False))
            back, line, ink, muted, pick = (("#ffffff", "#d9dce0", "#1f2328", "#656b74", "#eceef1") if light
                                            else ("#1f2024", "#303236", "#e6e8eb", "#9298a1", "#26282c"))
            accent = "#ea3d14"
            danger, danger_line, danger_back = (("#b42318", "#e8b4ae", "#fbeceb") if light
                                                else ("#f08a80", "#6b3a36", "#3a2423"))
            bar.setStyleSheet(f"""
                QFrame#masterBar {{ background: {back}; border: 1px solid {line}; border-left: 2px solid {accent};
                    border-radius: 0; }}
                QLabel#masterTitle {{ color: {ink}; font-weight: 600; font-size: 12px; background: transparent; }}
                QPushButton#masterField {{ background: transparent; color: {ink}; border: 1px solid {line};
                    border-radius: 3px; padding: 0 10px; min-height: 26px; max-height: 26px; font-size: 12px;
                    font-weight: 400; }}
                QPushButton#masterField:hover {{ background: {pick}; }}
                QPushButton#masterRemove {{ background: transparent; color: {danger}; border: 1px solid {danger_line};
                    border-radius: 3px; padding: 0 10px; min-height: 26px; max-height: 26px; font-size: 12px;
                    font-weight: 400; }}
                QPushButton#masterRemove:hover {{ background: {danger_back}; }}
                QPushButton#masterRemove:disabled {{ color: {muted}; border-color: {line}; }}
                QPushButton#masterClose {{ background: {accent}; color: white; border: 1px solid {accent};
                    border-radius: 3px; padding: 0 12px; min-height: 26px; max-height: 26px; font-size: 12px;
                    font-weight: 500; }}
                QPushButton#masterClose:hover {{ background: #f2552d; }}
            """)
            bar.adjustSize()
            bar.move(16, 12)
            bar.raise_()
        bar.setVisible(shown)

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
        c.release_selection()
        c.motion.sync([])
        self.design_index = index
        state = self.design_pages[index]
        self.refresh_music_badge()
        if (c.slide_w, c.slide_h) != slide_size(state):
            c.set_slide_size(state)
            stage = c.parentWidget()
            if hasattr(stage, "fit_slide"):
                stage.fit_slide()
        delegate = self.slide_strip.itemDelegate()
        if getattr(delegate, "portrait", False) != is_portrait(state):
            delegate.portrait = is_portrait(state)
            self.slide_strip.doItemsLayout()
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
        row = self.slide_strip.indexAt(point).row()
        if row<0:
            return
        menu = presentation_menu(self.slide_strip)
        duplicate = menu.addAction(msg("Duplicate slide"))
        music = menu.addAction(msg("Slide music"))
        reference = menu.addAction(msg("Pin as reference"))
        skip = menu.addAction(msg("Skip in presentation"))
        skip.setCheckable(True)
        skip.setChecked(self.design_pages[row].get("skipped",False))
        from app.slide_master import deck_master, has_content
        master_shown = None
        if has_content(deck_master(self.design_pages)):
            master_shown = menu.addAction(msg("Show slide master"))
            master_shown.setCheckable(True)
            master_shown.setChecked(not self.design_pages[row].get("no_master"))
        chosen = menu.exec(self.slide_strip.viewport().mapToGlobal(point))
        if chosen is not None and chosen is master_shown:
            self.toggle_master_on_slide(row)
            menu.deleteLater()
            return
        if chosen==music:
            self.edit_playlist(row=row)
        elif chosen==duplicate:
            self.duplicate_design_page(row)
        elif chosen==reference:
            for i,page in enumerate(self.design_pages):
                page["reference"] = i==row
        elif chosen==skip:
            self.capture_design_page()
            self.design_pages[row] = {**self.design_pages[row],"skipped":skip.isChecked()}
            self.rebuild_slide_strip()
        menu.deleteLater()

    def duplicate_design_page(self,row):
        from app.limits import room_for_slides
        if not room_for_slides(self, len(self.design_pages)):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        clone = deepcopy(self.design_pages[row])
        clone.pop("cue_id",None)
        clone.update(undo=[],redo=[],selection=-1)
        for key in ("master_id","reference","versions","deck_master","deck_show"):
            clone.pop(key,None)
        self.design_pages.insert(row+1,clone)
        self.show_design_page(row+1)
        self.rebuild_slide_strip()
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
            self.design_pages[self.design_index].update(speaker_notes=notes.toPlainText(),transition=style)
            if every_slide.isChecked():
                for other in self.design_pages:
                    other["transition"] = style
            for other in (self.design_pages if every_time.isChecked() else [self.design_pages[self.design_index]]):
                if timing.value() > 0:
                    other["advance_after"] = round(timing.value(), 1)
                else:
                    other.pop("advance_after", None)
            self.save_recovery_copy()

    def show_settings(self):
        """How the whole presentation runs: start again at the end, or as a kiosk."""
        from PySide6.QtWidgets import QSpinBox
        from app.show_timing import set_options, show_options
        self.capture_design_page()
        options = show_options(self.design_pages)
        dialog, layout = self.tool_dialog("Show settings")
        loop = QCheckBox(msg("Repeat the presentation"))
        loop.setChecked(bool(options["loop"]))
        layout.addWidget(loop)
        kiosk = QCheckBox(msg("Kiosk mode"))
        kiosk.setChecked(bool(options["kiosk"]))
        layout.addWidget(kiosk)
        kiosk_note = localized_widget(QLabel, msg("For a screen nobody is standing at: slides move on by themselves and start again at the end. Clicks and keys do not turn pages; links still work. Esc ends the show."))
        kiosk_note.setWordWrap(True)
        kiosk_note.setObjectName("hint")
        layout.addWidget(kiosk_note)
        row = QHBoxLayout()
        row.addWidget(localized_widget(QLabel, msg("Each slide stays")))
        seconds = QSpinBox()
        seconds.setRange(1, 3600)
        seconds.setSuffix(" " + str(msg("s")))
        seconds.setValue(int(options["seconds"]))
        row.addWidget(seconds)
        row.addStretch()
        layout.addLayout(row)
        seconds_note = localized_widget(QLabel, msg("Slides with their own time in Slide settings keep it."))
        seconds_note.setWordWrap(True)
        seconds_note.setObjectName("hint")
        layout.addWidget(seconds_note)

        def follow():
            loop.setEnabled(not kiosk.isChecked())
            if kiosk.isChecked():
                loop.setChecked(True)
            seconds.setEnabled(kiosk.isChecked())
        kiosk.toggled.connect(lambda _: follow())
        follow()
        layout.addWidget(self.make_button(msg("Apply"), "primary", dialog.accept), 0, Qt.AlignRight)
        if not dialog.exec():
            return
        set_options(self.design_pages, {"loop": loop.isChecked() or kiosk.isChecked(), "kiosk": kiosk.isChecked(),
                                        "seconds": seconds.value()})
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
        if self.deck_is_portrait():
            refit_items(new_page["items"], slide_size(False), slide_size(True))
            new_page["size"] = "portrait"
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
        return menu

    def choose_deck_palette(self):
        """Pick a presentation theme; it recolours every slide and sets the fonts."""
        dialog, layout = self.tool_dialog("Presentation theme")
        dialog.setMinimumWidth(760)
        note = localized_widget(QLabel, msg("The theme sets colours and fonts on every slide. Photos and pictures stay as they are."))
        note.setWordWrap(True)
        layout.addWidget(note)
        light = self._theme_is_light
        card, ink, edge, accent = (("#ffffff", "#2b3036", "#d7dade", "#ea3d14") if light else
                                   ("#24262a", "#e2e8f0", "#414449", "#ff7a52"))
        grid = QGridLayout()
        grid.setSpacing(12)
        current = self.current_theme_id()
        for number, (theme_id, palette) in enumerate(THEMES.items()):
            image = self.render_design_page(build_layout(theme_id, "title"), 384, 216)
            tile = QToolButton()
            tile.setObjectName("themeTile")
            # The tile's own sheet wins over the window's button rules (which drop borders).
            tile.setStyleSheet(f"""
                QToolButton {{background:{card};color:{ink};border:2px solid {accent if theme_id == current else "transparent"};
                    border-radius:12px;padding:8px 8px 6px 8px;font-size:12px;font-weight:600;}}
                QToolButton:hover {{background:{card};border-color:{accent if theme_id == current else edge};}}
            """)
            tile.setCheckable(True)
            tile.setChecked(theme_id == current)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setIcon(QIcon(QPixmap.fromImage(image)))
            tile.setIconSize(QSize(160, 90))
            set_caption(tile, "setText", msg(palette["name"]))
            set_caption(tile, "setAccessibleName", msg(palette["name"]))
            tile.clicked.connect(lambda checked=False, choice=theme_id: (dialog.setProperty("themeChoice", choice), dialog.accept()))
            grid.addWidget(tile, number // 4, number % 4)
        layout.addLayout(grid)
        if dialog.exec() and dialog.property("themeChoice"):
            self.apply_deck_theme(dialog.property("themeChoice"))

    def apply_deck_theme(self, theme_id):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        for page in self.design_pages:
            restyle_page(page, theme_id)
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()
        self.save_recovery_copy()

    def preview_design(self):
        self.close_slide_master()
        self.slide_canvas.finish_inline_edit()
        pages = self.capture_design_page()
        visible = [i for i,page in enumerate(pages) if not page.get("skipped")]
        if not visible:
            QMessageBox.information(self,msg("Preview"),msg("All slides are skipped."))
            return
        # Start at the slide being edited (or the next one shown).
        start = next((n for n,i in enumerate(visible) if i >= self.design_index), 0)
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
            show.deleteLater()
            restore_display()
            if editing:
                self.slide_canvas.media_suspended = False
                self.slide_canvas.update()
                self.slide_canvas.setFocus()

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
        pages = self.project_show_pages(folder)
        if not pages:
            QMessageBox.information(self, msg("Present on this screen"), msg("This presentation has no slides to show."))
            return
        from app.show_timing import show_options
        manifest = self._project_manifest(Path(folder))
        self.run_solo_show(pages, 0, screen, playlist=self.presentation_tracks(manifest),
                           folder=Path(folder), options=show_options(manifest.get("design_pages") or []))

    def insert_design_page(self):
        from app.limits import room_for_slides
        if not room_for_slides(self, len(self.design_pages)):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        index = self.design_index+1
        self.design_pages.insert(index,self.blank_design_page())
        self.show_design_page(index)
        self.rebuild_slide_strip()
        self.show_new_slide()

    def show_new_slide(self):
        strip = self.slide_strip
        strip.doItemsLayout()
        strip.scrollToItem(strip.currentItem())

    def move_design_page(self,source,target):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        active = self.design_pages[self.design_index]
        self.design_pages.insert(target,self.design_pages.pop(source))
        self.design_index = next(i for i,page in enumerate(self.design_pages) if page is active)
        self.remember_design_page()
        self.rebuild_slide_strip()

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
        self.design_pages = list(state.get("design_pages") or [self.blank_design_page()])
        self.design_index = state.get("design_index",0)
        self.refresh_music_badge()
        self.capture_design_page()
        self.rebuild_slide_strip(state.get("strip_icons", ()))

    def start_blank_slide(self):
        state = {"project_path": None, "slides": []}
        key = self.create_scratch_tab(state, select=True)
        # Name the presentation right away: the new tab opens with its name selected.
        def ask_name():
            index = next((i for i in range(self.workspace_tabs.count()) if self.workspace_tabs.tabData(i) == key), -1)
            if index > 0 and self.workspace_tabs.currentIndex() == index and self.isVisible():
                self.rename_workspace_tab(index)
        QTimer.singleShot(0, ask_name)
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
