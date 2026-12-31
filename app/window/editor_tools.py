"""Canvas tools: questions, shapes, drawing, layers, backgrounds, import."""
import re
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPixmap

# Layer row preview, 16:9 like the slide. The picture is drawn at exactly this size so it is never resampled.
LAYER_THUMB_W, LAYER_THUMB_H = 64, 36
from PySide6.QtWidgets import (
    QColorDialog,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QToolButton,
    QVBoxLayout,
)

from app import design
from app.color_pick import get_color
from app.trim import is_video, key as video_key
from app.core import (
    IMAGE_EXTENSIONS,
    LINES,
    MOTION_SUFFIXES,
    PENS,
    SHAPES,
    SHAPE_EFFECTS,
    localized_widget,
    msg,
    presentation_menu,
    set_caption,
)
from app.graphics import artwork_palette, motion_item, text_weight, vector_path


class EditorToolsMixin:
    def add_answer_choices(self):
        dialog, layout = self.tool_dialog("Add answer choices")
        fields = []
        for letter in "ABCDE":
            row = QHBoxLayout()
            row.addWidget(QLabel(letter + ")"))
            field = QLineEdit()
            field.setAccessibleName(letter + ")")
            row.addWidget(field)
            layout.addLayout(row)
            fields.append(field)
        add = self.make_button(msg("Add answer choices"), "primary", dialog.accept)
        layout.addWidget(add, 0, Qt.AlignRight)
        add.setEnabled(False)
        for field in fields:
            field.textChanged.connect(lambda _: add.setEnabled(any(f.text().strip() for f in fields)))
        fields[0].setFocus()
        if not dialog.exec():
            return
        values = [field.text().strip() for field in fields if field.text().strip()]
        canvas = self.slide_canvas
        choices = [canvas.text_item(f"{chr(65+i)}) {value}", 180, 0, 600, 50, 32, "left")
                   for i,value in enumerate(values)]
        if not choices:
            return
        for item in choices:
            item["h"] = canvas.required_text_height(item)
        height = sum(item["h"] for item in choices) + 8*(len(choices)-1)
        if height > canvas.slide_h:
            QMessageBox.information(self, msg("Add answer choices"), msg("Choices exceed slide height"))
            return
        y = (canvas.slide_h-height)/2
        canvas.push_history()
        canvas.release_selection()
        for item in choices:
            item["y"] = y
            y += item["h"] + 8
            canvas.items.append(item)
        canvas.set_selection([len(canvas.items)-len(choices)])
        canvas.update()
        self.refresh_layer_list()
        self.queue_thumbnail()

    def add_question(self):
        dialog, layout = self.tool_dialog("Add question")
        layout.addWidget(localized_widget(QLabel, msg("Question")))
        prompt = QLineEdit()
        prompt.setAccessibleName(msg("Question"))
        layout.addWidget(prompt)
        fields = []
        for letter in "ABCDE":
            row = QHBoxLayout()
            row.addWidget(QLabel(letter + ")"))
            field = QLineEdit()
            field.setAccessibleName(letter + ")")
            row.addWidget(field)
            layout.addLayout(row)
            fields.append(field)
        hint = localized_widget(QLabel, msg("Enter a question and at least two answers"))
        layout.addWidget(hint)
        canvas = self.slide_canvas

        def insert():
            answers = [f.text().strip() for f in fields if f.text().strip()]
            title = canvas.text_item(prompt.text().strip(), 96, 0, 768, 50, 38, "left")
            title["bold"] = True
            items = [title]
            for i, answer in enumerate(answers):
                items.append(canvas.text_item(f"{chr(65+i)}) {answer}",96,0,768,50,30,"left"))
            y = 0
            for idx,item in enumerate(items):
                item["h"] = canvas.required_text_height(item)
                item["y"] = y
                y += item["h"] + (20 if idx == 0 else 6)
            height = y - 6
            if height > 508:
                hint.setText(msg("Shorten the question or answers"))
                return
            canvas.push_history()
            canvas.release_selection()
            first = len(canvas.items)
            for item in items:
                item["y"] += (canvas.slide_h-height)/2
            canvas.items.extend(items)
            canvas.set_selection([first])
            canvas.update()
            self.refresh_layer_list()
            self.queue_thumbnail()
            dialog.accept()

        add = self.make_button(msg("Add question"), "primary", insert)
        layout.addWidget(add,0,Qt.AlignRight)
        def validate():
            add.setEnabled(bool(prompt.text().strip()) and sum(bool(f.text().strip()) for f in fields)>=2)
        for field in [prompt,*fields]:
            field.textChanged.connect(validate)
        validate()
        prompt.setFocus()
        dialog.exec()

    def arm_text_box(self):
        self.slide_canvas.release_selection()
        self.slide_canvas.placing_text = True
        self.slide_canvas.setCursor(Qt.IBeamCursor)

    def select_editor_video(self,index):
        if 0 <= index < len(self.slide_canvas.items):
            path = video_key(self.slide_canvas.items[index])
            row = self.editor_transport.tracks.findData(path) if path else -1
            if row>=0:
                self.editor_transport.tracks.setCurrentIndex(row)

    def add_canvas_image(self):
        from PySide6.QtCore import QStandardPaths
        downloads = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        start = downloads if downloads and Path(downloads).is_dir() else str(Path.home())
        formats = " ".join("*"+ext for ext in sorted(IMAGE_EXTENSIONS | MOTION_SUFFIXES))
        filename, _ = QFileDialog.getOpenFileName(
            self,msg("Import media"),start,
            f"{msg('Import media')} ({formats});;{msg('All files')} (*)"
        )
        if filename and not self.slide_canvas.add_image(filename) and not self.slide_canvas.image_refused:
            QMessageBox.warning(self, msg('Add image'), msg('This image could not be opened.'))
        self.refresh_layer_list()

    def ask_pdf_mode(self, path):
        """Editable layers (text, boxes and pictures apart) or each page as one picture."""
        from app.import_dialogs import PdfModeDialog
        dialog = PdfModeDialog(self, path)
        try:
            return dialog.choose()
        finally:
            dialog.deleteLater()

    def read_pdf_pages(self, path):
        from app.import_dialogs import ImportProgress
        from app.limits import check_import
        from shine_pdf import read_pdf
        limit = check_import(self, path, "Import PDF")
        if limit is None:
            return None, [], []
        mode = self.ask_pdf_mode(path)
        if mode is None:
            return None, [], []
        progress = ImportProgress(self, path)
        progress.show()
        progress.pump()
        try:
            pages, notes = read_pdf(str(path), progress.step, pictures_only=mode == "pictures", limit=limit)
            if progress.cancelled:
                return None, [], []
        finally:
            progress.close()
            progress.deleteLater()
        if mode != "layers":
            return pages, [], []
        return pages, notes.get("pictures", []), notes.get("split", [])

    def import_presentation(self, filenames=None):
        if not filenames:
            filenames, _ = QFileDialog.getOpenFileNames(self, msg("Import presentation"), "",
                                                        "Shine Up, PowerPoint, Google Slides, PDF, MP4 (*.shineup *.pptx *.pdf *.mp4)")
        if not filenames:
            return
        paths = [Path(name) for name in filenames]
        films = [path for path in paths if path.suffix.lower() == ".mp4"]
        if len(paths) > 1 and len(films) < len(paths):
            for path in paths:                     # each file a presentation of its own; the films make one together
                if path not in films:
                    self.import_presentation([str(path)])
            if films:
                self.import_presentation([str(path) for path in films])
            return
        if len(paths) == 1 and paths[0].suffix.lower() == ".shineup":
            self.open_shineup(paths[0])
            return
        warnings = []
        try:
            if len(paths) == 1 and paths[0].suffix.lower() == ".pdf":
                pages, pictured, split = self.read_pdf_pages(paths[0])
                if pages is None:
                    return
                flat = sorted({*split, *pictured}, key=lambda number: (len(number), number))
                if flat:
                    QMessageBox.information(self, msg("Import PDF"),
                                            str(msg("These pages came in as pictures:")) + " " + ", ".join(flat))
            elif len(paths) == 1 and paths[0].suffix.lower() == ".pptx":
                from shine_import import read_presentation
                from app.import_dialogs import run_with_progress
                from app.limits import check_import
                limit = check_import(self, paths[0], "Import presentation")
                if limit is None:
                    return
                result = run_with_progress(self, paths[0], lambda: read_presentation(str(paths[0]), limit))
                if result is None:
                    return
                pages, warnings = result
            elif all(p.suffix.lower() == ".mp4" for p in paths):
                def page_order(path):
                    return [int(v) if v.isdigit() else v.casefold() for v in re.split(r"(\d+)", path.name)]
                paths.sort(key=page_order)
                from app.limits import MAX_SLIDES, ask_first_pages
                if len(paths) > MAX_SLIDES:
                    if not ask_first_pages(self, "Import presentation", len(paths)):
                        return
                    paths = paths[:MAX_SLIDES]
                pages = [dict(background=QColor("black"), items=[dict(type="image", path=str(p),
                         fit_video=True,video_autoplay=True,x=0,y=0,w=960,h=540,
                         opacity=100,font=36,color=QColor("white"))]) for p in paths]
            else:
                raise ValueError(msg("Choose one PPTX or PDF, or one or more MP4 files."))
            if not pages:
                raise ValueError(msg("No slides"))
            key = self.create_scratch_tab(dict(design_pages=pages, canvas_items=pages[0]["items"],
                        canvas_background=pages[0]["background"], slides=[]),
                        title=self.unique_presentation_name(paths[0].stem))
            self._named_drafts.add(key)
            self.saved_signatures[key] = None
            if warnings:
                QMessageBox.information(self,msg("Import presentation"),
                                        msg("Check objects and animation timing on slides") + " " + ", ".join(warnings))
        except Exception as error:
            QMessageBox.warning(self,msg("Import presentation"),str(error))

    def select_drawing_tool(self,name):
        canvas = self.slide_canvas
        canvas.release_selection()
        canvas.draw_tool = name
        self.refresh_text_properties(-1)
        canvas.setCursor(Qt.CursorShape.CrossCursor if name else Qt.CursorShape.ArrowCursor)

    def tool_target(self):
        canvas = self.slide_canvas
        if canvas.selection_group:
            return None
        if canvas.draw_tool:
            return canvas.pen_settings[canvas.draw_tool]
        if 0 <= canvas.selected < len(canvas.items):
            return canvas.items[canvas.selected]
        return None

    def change_tool_property(self,key,value):
        target = self.tool_target()
        if key=="opacity" and target and (self.slide_canvas.draw_tool=="highlighter" or target.get("tool")=="highlighter"):
            value = min(80,value)
        if target is None or target.get(key)==value:
            return
        if not self.slide_canvas.draw_tool:
            self.slide_canvas.push_history()
        target[key] = value
        self.slide_canvas.update()

    def edit_canvas_link(self, index=None):
        """Ask where a click on the selected object should go during the show, and set it."""
        from app.slide_links import LINKABLE, edit_link
        canvas = self.slide_canvas
        index = canvas.selected if index is None else index
        if not 0 <= index < len(canvas.items) or canvas.items[index].get("type", "text") not in LINKABLE:
            return
        self.capture_design_page()
        link = edit_link(self, canvas.items[index].get("link"), self.design_pages, self.design_index)
        if link is None:
            return
        canvas.set_link(index, link)
        from app import slide_zoom
        if slide_zoom.refresh([canvas.items[index]], self.design_pages, self.render_design_page):
            canvas.update()                       # a slide zoom sent to another slide shows that one
        self.capture_design_page()

    def add_action_button(self, kind):
        """A ready action button at the slide's bottom right, already linked."""
        from app.slide_links import action_button
        canvas = self.slide_canvas
        canvas.draw_tool = None
        taken = sum(1 for item in canvas.items if (item.get("link") or {}).get("kind") in ("next", "previous", "first", "last")
                    and item.get("x", 0) > canvas.slide_w / 2 and item.get("y", 0) > canvas.slide_h / 2)
        canvas.push_history()
        canvas.items.append(action_button(kind, canvas.slide_w, canvas.slide_h, taken))
        canvas.set_selection([len(canvas.items) - 1])
        canvas.update()
        canvas.selectionChanged.emit(canvas.selected)
        canvas.previewChanged.emit()
        self.refresh_layer_list()

    def pick_tool_color(self):
        target = self.tool_target()
        if target is not None:
            color = get_color(target["color"],self,msg("Color"))
            if color.isValid():
                self.change_tool_property("color",color)
                self.refresh_text_properties(self.slide_canvas.selected)

    def toggle_active_group(self):
        c = self.slide_canvas
        ids = {c.items[i].get("group") for i in c.selection_group}
        c.group_selection(len(ids)==1 and None not in ids)
        c.setFocus()

    def open_arrange_menu(self):
        c = self.slide_canvas
        menu = presentation_menu(self.arrange_button)
        units = {c.items[i].get("group") or i for i in c.selection_group or c.members(c.selected)}
        for key,title in (("left","Left"),("center x","Center horizontally"),("right","Right"),
                          ("top","Top"),("center y","Center vertically"),("bottom","Bottom"),
                          ("space x","Distribute horizontally"),("space y","Distribute vertically")):
            action = menu.addAction(msg(title))
            action.setEnabled(len(units)>=(3 if key.startswith("space") else 1))
            action.triggered.connect(lambda _,command=key:c.arrange(command))
        menu.exec(self.arrange_button.mapToGlobal(QPoint(0,self.arrange_button.height())))
        menu.deleteLater()

    def cut_out_picture(self):
        canvas = self.slide_canvas
        if canvas.croppable(canvas.selected):
            from app.widgets.cutout_window import remove_background
            canvas.finish_crop()
            remove_background(canvas, canvas.selected)

    def show_crop_menu(self):
        canvas = self.slide_canvas
        if not canvas.croppable(canvas.selected):
            return
        menu = presentation_menu(self)
        canvas.fill_crop_menu(menu, canvas.selected)
        menu.exec(self.crop_more.mapToGlobal(QPoint(0,self.crop_more.height())))
        menu.deleteLater()

    def update_artwork_swatches(self,item):
        is_image = item is not None and item.get("type")=="image" and not motion_item(item) and not item.get("model") and not item.get("camera") and not item.get("web")
        self.artwork_swatches.setVisible(is_image)
        if not is_image:
            return
        path = item.get("path","")
        pix = self.slide_canvas.image_cache.get(path)
        if pix is None:
            pix = QPixmap(path)
            self.slide_canvas.image_cache[path] = pix
        changes = item.get("image_colors",{})
        signature = (id(item),pix.cacheKey(),tuple(changes.items()))
        if signature==getattr(self,"swatch_signature",None):
            return
        self.swatch_signature = signature
        while self.artwork_row.count():
            widget = self.artwork_row.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        self.artwork_swatches.setFixedWidth(207)
        colors = artwork_palette(pix,pix.cacheKey()) if not pix.isNull() else ()
        def change(source):
            chosen = get_color(QColor(changes.get(source,source)),self,msg("Color"))
            if chosen.isValid():
                self.slide_canvas.push_history()
                updated = dict(item.get("image_colors",{}))
                updated[source] = chosen.name()
                if chosen.name()==source: updated.pop(source)
                item["image_colors"] = updated
                self.slide_canvas.update()
                self.update_artwork_swatches(item)
        def swatch(source):
            button = QToolButton()
            color = changes.get(source,source)
            button.setFixedSize(23,23)
            chip = QPixmap(18,18)
            chip.fill(QColor(color))
            button.setIcon(QIcon(chip))
            button.setIconSize(QSize(18,18))
            button.setStyleSheet("QToolButton {padding:0;border:1px solid rgb(145,133,156);border-radius:4px;}")
            button.setToolTip(color.upper())
            button.setAccessibleName(f"{msg('Color')} {color}")
            return button
        for source in colors[:6]:
            button = swatch(source)
            button.clicked.connect(lambda checked=False,s=source:change(s))
            self.artwork_row.addWidget(button)
        if colors:
            more = QToolButton()
            more.setText("…")
            more.setToolTip(msg("Image colors"))
            more.setFixedSize(25,23)
            def pick():
                dialog = QDialog(self)
                dialog.setWindowTitle(msg("Image colors"))
                box = QVBoxLayout(dialog)
                image = QLabel()
                preview = pix.scaled(450,230,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                image.setPixmap(preview)
                image.setFixedSize(preview.size())
                image.setCursor(Qt.CrossCursor)
                image.setToolTip(msg("Pick a color from the image"))
                choice = []
                def select(color):
                    choice.append(color)
                    dialog.accept()
                def sample(event):
                    x = int(event.position().x()*pix.width()/image.width())
                    y = int(event.position().y()*pix.height()/image.height())
                    color = pix.toImage().pixelColor(x,y)
                    if color.alpha(): select(color.name())
                image.mousePressEvent = sample
                box.addWidget(image)
                grid = QListWidget()
                grid.setViewMode(QListWidget.IconMode)
                grid.setGridSize(QSize(72,42))
                for s in colors:
                    tile = QPixmap(22,18)
                    tile.fill(QColor(changes.get(s,s)))
                    entry = QListWidgetItem(QIcon(tile),changes.get(s,s),grid)
                    entry.setData(Qt.UserRole,s)
                grid.itemClicked.connect(lambda row:select(row.data(Qt.UserRole)))
                box.addWidget(grid)
                if dialog.exec() and choice: change(choice[0])
                dialog.deleteLater()
            more.clicked.connect(pick)
            self.artwork_row.addWidget(more)
        self.artwork_row.addStretch()

    def movable_chosen(self):
        canvas = self.slide_canvas
        chosen = canvas.selection_group or canvas.members(canvas.selected)
        return canvas.movable_targets(chosen[0]) if chosen else []

    def refresh_tool_context(self,item):
        canvas = self.slide_canvas
        if item is not None:
            canvas.draw_tool = None
        groups = {canvas.items[i].get("group") for i in canvas.selection_group}
        self.group_button.setVisible(bool(groups))
        set_caption(self.group_button,"setText",msg("Ungroup" if len(groups)==1 and None not in groups else "Group"))
        chosen = canvas.selection_group or canvas.members(canvas.selected)
        # One object can be aligned to the slide, so "Align" shows for any selection.
        self.arrange_button.setVisible(bool(chosen) and canvas.items[chosen[0]].get("type") != "stroke" or bool(groups))
        self.arrange_button.setEnabled(not any(canvas.items[i].get("locked") for i in chosen))
        carried = [] if canvas.draw_tool else self.movable_chosen()
        self.movable_row.setVisible(bool(carried))
        self.movable_switch.setChecked(bool(carried) and all(canvas.items[i].get("movable") for i in carried))
        pen = canvas.draw_tool
        self.crop_row.setVisible(not canvas.selection_group and item is not None and item.get("type")=="image"
                                 and not motion_item(item) and canvas.croppable(canvas.selected))
        from app.widgets.cutout_window import available
        self.cutout_button.setVisible(not self.crop_row.isHidden() and available())
        self.swap_button.setVisible(len(canvas.selection_group)==2 and all(canvas.items[i].get("type")=="image" for i in canvas.selection_group))
        for name,button in self.pen_buttons.items():
            button.setChecked(name==pen)
        self.draw_menu_button.setChecked(bool(pen))
        kind = item.get("type") if item else None
        target = self.tool_target()
        name = pen or ("countdown" if item and item.get("countdown") else "3D model" if item and item.get("model") else
                       "camera" if item and item.get("camera") else
                       "YouTube video" if item and "video" in (item.get("web") or ()) else
                       "web page" if item and item.get("web") else
                       "video" if item and is_video(item) else
                       item.get("shape") or item.get("tool") or kind if item else "slide")
        if canvas.selection_group and item is None and not pen:
            set_caption(self.context_title,"setText",msg("Group"))
        else:
            set_caption(self.context_title,"setText",msg(name if name in ("3D model", "YouTube video") else "Name wheel" if name == "wheel" else "Word cloud" if kind == "cloud" and not pen else "Web page" if name == "web page" else name.title()))
        self.update_artwork_swatches(item)
        ink = pen!="eraser" and (pen or kind in ("shape","stroke","line"))
        self.shape_effect_button.setEnabled(not pen)
        if hasattr(self, "link_button"):
            from app.slide_links import LINKABLE, link_summary
            linkable = canvas.selected >= 0 and canvas.selected < len(canvas.items) and not pen and \
                canvas.items[canvas.selected].get("type", "text") in LINKABLE
            summary = link_summary(canvas.items[canvas.selected].get("link"), self.design_pages) if linkable else ""
            self.link_button.setToolTip(str(msg("{0}: {1}", msg("Link"), summary)) if summary else str(msg("Link")))
        if item and not pen:
            self.shape_effect_button.setToolTip(str(msg("{0}: {1}", msg("Animation"),
                                                         msg(SHAPE_EFFECTS.get(item.get("entry_effect"), "None")))))
        else:
            self.shape_effect_button.setToolTip(str(msg("Animation")))
        # A pen in hand keeps its colour, size and opacity on the pen (tap it again): no copies here.
        self.context_color.setVisible(bool(ink) and not pen)
        self.pen_hint.setVisible(bool(pen))
        self.chart_data_button.setVisible(kind == "chart" and not pen)
        self.chart_kind_button.setVisible(kind == "chart" and not pen)
        self.poll_button.setVisible(kind == "poll" and not pen)
        self.poll_button.setEnabled(bool(item and not item.get("locked")))
        self.refresh_table_panel()
        self.refresh_countdown_panel()
        self.refresh_code_panel()
        self.refresh_web_panel()
        self.refresh_model_panel(item)
        self.refresh_icon_panel(item)
        self.refresh_formula_button(item)
        self.refresh_wheel_button(item)
        self.refresh_cloud_button(item)
        self.refresh_diagram_button()
        self.refresh_video_panel(item)
        self.refresh_camera_panel(item)
        self.chart_data_button.setEnabled(bool(item and not item.get("locked")))
        self.chart_kind_button.setEnabled(bool(item and not item.get("locked")))
        if ink and not pen:
            from app.widgets.inspector_controls import swatch_icon
            self.context_color.setIcon(swatch_icon(target["color"]))
            self.context_color.setIconSize(QSize(18,18))
            set_caption(self.context_color,"setText",msg("Color"))
            self.context_color.setToolTip(target["color"].name().upper())
        for field,(group,control) in self.context_controls.items():
            show = {"opacity":not pen and bool(ink or kind in ("image","chart","code")), "thickness":not pen and kind in ("line","stroke"),
                    "dash":kind=="line", "soft_edge":not pen and kind in ("image","shape") and not target.get("model")}[field]
            group.setVisible(show)
            if show:
                blocked = control.blockSignals(True)
                if field=="dash":
                    control.setCurrentIndex(control.findData(target.get(field,"Solid")))
                else:
                    if field=="opacity":
                        control.setMaximum(80 if pen=="highlighter" or target.get("tool")=="highlighter" else 100)
                    control.setValue(target.get(field,{"opacity":100,"soft_edge":0}.get(field,4)))
                control.blockSignals(blocked)

    def add_canvas_shape(self, shape_name):
        self.slide_canvas.draw_tool = None
        self.slide_canvas.add_shape(shape_name)
        self.refresh_layer_list()

    def show_inspector_page(self, page):
        self.close_look_drawers()                        # they lie over the pages of the panel
        self.close_effects_drawer()
        self.inspector_stack.setCurrentIndex(page)
        self.inspector_tabs.button(page).setChecked(True)
        if page == 1:
            self.show_canvas_layers()

    def show_canvas_layers(self):
        if self.inspector_stack.currentIndex() != 1:
            self.show_inspector_page(1)
            return
        self.slide_canvas.finish_inline_edit()
        self.refresh_layer_list()
        self.layer_list.setFocus()
        if self.layer_list.currentItem():
            self.layer_list.scrollToItem(self.layer_list.currentItem())

    def toggle_layer_visibility(self,index):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        canvas.push_history()
        obj = canvas.items[index]
        hidden = not obj.get("hidden",False)
        for i in canvas.layer_members(index):
            canvas.items[i]["hidden"] = hidden
        canvas.release_selection()
        self.refresh_layer_list()

    def refresh_layer_list(self):
        if not hasattr(self, "layer_list") or not hasattr(self, "slide_canvas"):
            return
        from app.widgets.panels import LayerList
        layers = self.layer_list
        layers.blockSignals(True)
        layers.clear()
        for index,kind,label in self.layer_rows():
            row = QListWidgetItem(self.layer_row_text(index, label))
            set_caption(row, 'setToolTip', label)
            hidden = self.slide_canvas.items[index].get("hidden",False)
            key = self.layer_thumbnail_key(index)
            row.setData(LayerList.PICTURE, self.layer_thumbnail(index, key))
            row.setData(LayerList.LOCKED, self.slide_canvas.layer_locked(index))
            row.setData(Qt.ItemDataRole.UserRole+1,hidden)
            row.setData(Qt.ItemDataRole.UserRole+2,key)
            row.setData(Qt.ItemDataRole.UserRole, index)
            row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            row.setSizeHint(QSize(0, LAYER_THUMB_H + 14))   # one calm row height, whatever the preview
            layers.addItem(row)
            if index == self.slide_canvas.selected:
                layers.setCurrentItem(row)
        layers.blockSignals(False)

    def show_locked_layer(self,index):
        self.refresh_layer_list()
        layers = self.layer_list
        row = next((layers.item(i) for i in range(layers.count()) if index in self.slide_canvas.layer_members(layers.item(i).data(Qt.ItemDataRole.UserRole))),None)
        if row:
            layers.scrollToItem(row)

    def layer_row_text(self, index, label):
        return str(label)

    def layer_thumbnail_key(self, index):
        """What the layer preview depends on: the objects, relative to their own box, and the slide."""
        canvas = self.slide_canvas
        members = [canvas.items[i] for i in canvas.layer_members(index) if 0 <= i < len(canvas.items)]
        if not members:
            return ""
        left = min(min(o["x"], o["x"] + o["w"]) for o in members)
        top = min(min(o["y"], o["y"] + o["h"]) for o in members)
        parts = []
        for obj in members:
            fields = {k: (v.name(QColor.NameFormat.HexArgb) if isinstance(v, QColor) else v)
                      for k, v in obj.items() if not k.startswith("_") and k not in ("hidden", "locked", "poster")}
            fields["x"], fields["y"] = round(obj["x"] - left, 1), round(obj["y"] - top, 1)
            if obj.get("poster"):
                fields["poster"] = len(obj["poster"])
            parts.append(repr(sorted(fields.items(), key=lambda pair: pair[0])))
        background = canvas.background.name() if isinstance(canvas.background, QColor) else str(canvas.background)
        from app.backgrounds import style_signature
        return background + style_signature(canvas.background_style) + str(len(canvas.background_image or "")) + "|".join(parts)

    def layer_thumbnail(self, index, key):
        """A small preview of a layer's object on the slide's own background."""
        cache = self.__dict__.setdefault("_layer_thumb_cache", {})
        if key in cache:
            return cache[key]
        canvas = self.slide_canvas
        members = [canvas.items[i] for i in canvas.layer_members(index) if 0 <= i < len(canvas.items)]
        width, height = LAYER_THUMB_W, LAYER_THUMB_H
        ratio = max(1.0, self.devicePixelRatioF())
        image = QImage(round(width * ratio), round(height * ratio), QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.GlobalColor.transparent)
        only = members[0] if len(members) == 1 else None
        if only and only.get("type", "text") == "text" and only.get("text", "").strip():
            # Text is drawn at the preview's own size in its font and colour: shrinking the slide
            # picture made the letters soft and cut off.
            self._draw_text_thumbnail(image, only, width, height)
        elif members:
            box = QRectF()
            for obj in members:
                rect = (vector_path(obj).boundingRect() if obj.get("type") == "shape"
                        else QRectF(obj["x"], obj["y"], obj["w"], obj["h"]).normalized())
                if obj.get("type") in ("line", "stroke"):
                    pad = float(obj.get("thickness", 4))
                    rect.adjust(-pad, -pad, pad, pad)
                box = rect if box.isNull() else box.united(rect)
            side = max(box.width(), box.height(), 1.0)
            box.adjust(-side * 0.08, -side * 0.08, side * 0.08, side * 0.08)
            visible = box.intersected(QRectF(0, 0, self.slide_canvas.slide_w, self.slide_canvas.slide_h))
            if visible.width() > 1 and visible.height() > 1:
                box = visible
            renderer = self.page_renderer
            saved = renderer.items, renderer.background, renderer.background_image, renderer.background_style
            renderer.items = [{k: v for k, v in obj.items() if k != "hidden"} for obj in members]
            renderer.background, renderer.background_image = canvas.background, canvas.background_image
            renderer.background_style = canvas.background_style
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.fillRect(QRectF(0, 0, width, height), canvas.background)
            scale = min(width / max(box.width(), 1.0), height / max(box.height(), 1.0))
            painter.translate((width - box.width() * scale) / 2, (height - box.height() * scale) / 2)
            painter.scale(scale, scale)
            painter.translate(-box.x(), -box.y())
            try:
                renderer.draw_scene(painter, False)
            finally:
                painter.end()
                renderer.items, renderer.background, renderer.background_image, renderer.background_style = saved
        # Rounded to the very edge; the list draws the line round it, to suit the row it lies on.
        shape, corners = QPainterPath(), QPainterPath()
        shape.addRoundedRect(QRectF(0, 0, width, height), design.CORNER, design.CORNER)
        corners.addRect(QRectF(-1, -1, width + 2, height + 2))
        corners -= shape
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        painter.fillPath(corners, QColor("black"))
        painter.end()
        if len(cache) > 400:
            cache.clear()
        cache[key] = image
        return image

    def _draw_text_thumbnail(self, image, item, width, height):
        """"Aa" in the text's own font, weight and colour on the slide background, sharp at preview size.
        The row beside it already spells out the words, so the preview shows the style instead."""
        canvas = self.slide_canvas
        font = QFont(item.get("font_family", "Segoe UI"))
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setPixelSize(18)
        color = item.get("color", "#000000")
        color = QColor(color) if not isinstance(color, QColor) else QColor(color)
        if not color.isValid():
            color = QColor("#000000")
        color.setAlpha(255)
        background = QColor(canvas.background) if not isinstance(canvas.background, QColor) else canvas.background
        # Keep the letters readable when the text colour almost matches the slide.
        if abs(color.lightnessF() - background.lightnessF()) < 0.18:
            background = QColor("#1c1d21" if color.lightnessF() > 0.5 else "#f4f5f7")
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.fillRect(QRectF(0, 0, width, height), background)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(QRectF(0, 0, width, height), Qt.AlignmentFlag.AlignCenter, "Aa")
        painter.end()

    def layer_rows(self):
        labels = list(self._layer_labels())
        for unit in reversed(self.slide_canvas.layer_units()):
            index = unit[-1]
            if self.slide_canvas.items[index].get("from_master"):
                continue     # the slide master's objects are listed on the master
            if len(unit)>1:
                yield index,"▧",f"{msg('Group')} · {len(unit)}"
            else:
                yield index,*labels[index]

    def _layer_labels(self):
        for item in self.slide_canvas.items:
            kind = item.get("type", "text")
            if item.get("countdown"):
                yield "◔", f"{msg('Countdown')} {item.get('text', '')}"
            elif kind == "text":
                yield "T", str(msg("New text")) if item.get("unwritten") else item.get("text", "").replace("\n", " ")
            elif item.get("model"):
                yield "▧", item["model"].get("name") or str(msg("3D model"))
            elif item.get("camera"):
                yield "▧", item["camera"].get("name") or str(msg("Camera"))
            elif item.get("web"):
                yield "▧", item["web"].get("title") or str(msg("Web page"))
            elif kind == "image":
                yield "▧", item.get("media_name") or Path(item.get("path", "Image")).name
            elif kind == "table":
                from app.table_items import label
                yield "▦", f"{msg('Table')} {label(item)}"
            elif kind == "code":
                yield "▤", f"{msg('Code')}: {item.get('text', '').strip().splitlines()[0][:80] if item.get('text', '').strip() else ''}"
            elif kind == "wheel":
                yield "◔", f"{msg('Name wheel')}: {msg('{0} names', len(item.get('names') or []))}"
            elif kind == "cloud":
                from app.word_cloud import words_text
                yield "☁", f"{msg('Word cloud')}: {words_text(item)}"
            elif kind == "poll":
                yield "▤", f"{msg('Poll')}: {item.get('question', '')}"
            elif item.get("shape") == "formula":
                from app.formula import plain
                yield "√", plain(f"\\({item.get('formula', '')}\\)")
            elif item.get("shape") == "icon":
                from app.core import current_language
                from app.icon_library import title
                yield "☆", title(item.get("icon", ""), current_language())
            else:
                name = item.get("shape") or item.get("tool","pen")
                yield (SHAPES | PENS | LINES).get(name,"◇"), msg("Shape" if name == "outline" else name.title())


    def reorder_canvas_layer(self, index, step):
        self.slide_canvas.move_layer(index, step)
        self.refresh_layer_list()

    def sync_layer_selection(self, index):
        if not hasattr(self, "layer_list"):
            return
        from app.widgets.panels import LayerList
        expected = [(idx,self.layer_row_text(idx,label)) for idx,kind,label in self.layer_rows()]
        if [(self.layer_list.item(i).data(Qt.ItemDataRole.UserRole),self.layer_list.item(i).text()) for i in range(self.layer_list.count())]!=expected:
            self.refresh_layer_list()
        self.layer_list.blockSignals(True)
        found_row = -1
        for row in range(self.layer_list.count()):
            item = self.layer_list.item(row)
            layer_index = item.data(Qt.ItemDataRole.UserRole)
            hidden = self.slide_canvas.items[layer_index].get("hidden",False)
            key = self.layer_thumbnail_key(layer_index)
            if item.data(Qt.ItemDataRole.UserRole+1)!=hidden or item.data(Qt.ItemDataRole.UserRole+2)!=key:
                item.setData(LayerList.PICTURE, self.layer_thumbnail(layer_index, key))
                item.setData(Qt.ItemDataRole.UserRole+1,hidden)
                item.setData(Qt.ItemDataRole.UserRole+2,key)
            if layer_index == index:
                found_row = row
        self.layer_list.setCurrentRow(found_row)
        if self.slide_canvas.selection_group:
            for row in range(self.layer_list.count()):
                layer = self.layer_list.item(row)
                layer.setSelected(layer.data(Qt.ItemDataRole.UserRole) in self.slide_canvas.selection_group)
        self.layer_list.blockSignals(False)

    def select_canvas_layer(self, row):
        if row < 0:
            return
        layer = self.layer_list.item(row)
        if layer is None:
            return
        index = layer.data(Qt.ItemDataRole.UserRole)
        if not 0 <= index < len(self.slide_canvas.items):
            return
        if index != self.slide_canvas.selected:
            self.slide_canvas.finish_inline_edit()
        if self.slide_canvas.items[index].get("hidden") or self.slide_canvas.layer_locked(index):
            self.slide_canvas.release_selection()
            return
        self.slide_canvas.layer_target = self.slide_canvas.items[index]
        self.slide_canvas.set_selection(self.slide_canvas.members(index))

    def open_layer_menu(self,point):
        layer = self.layer_list.itemAt(point)
        if layer is None:
            return
        idx = layer.data(Qt.ItemDataRole.UserRole)
        from app.widgets.slide_menu import menu_colours, menu_icon
        ink = menu_colours(self)["ink"]
        if self.slide_canvas.layer_locked(idx):
            menu = presentation_menu(self.layer_list)
            menu.addAction(menu_icon("unlock", ink), msg("Unlock position"),lambda:self.slide_canvas.toggle_item_lock(idx))
            menu.exec(self.layer_list.viewport().mapToGlobal(point))
            menu.deleteLater()
            return
        self.layer_list.setCurrentItem(layer)
        self.slide_canvas.set_selection(self.slide_canvas.layer_members(idx))
        menu = presentation_menu(self.layer_list)
        menu.addAction(menu_icon("copy", ink), str(msg("Copy")) + "\tCtrl+C", self.slide_canvas.copy_selected)
        if self.slide_canvas.items[idx].get("group"):
            menu.addAction(menu_icon("ungroup", ink), msg("Ungroup"),lambda:self.slide_canvas.group_selection(True))
        locked = self.slide_canvas.layer_locked(idx)
        menu.addAction(menu_icon("unlock" if locked else "lock", ink), msg("Unlock position" if locked else "Lock position"),
                       lambda: self.slide_canvas.toggle_item_lock(idx))
        if len(self.slide_canvas.items)>1:
            self.slide_canvas.add_layer_actions(menu,idx)
            menu.addSeparator()
        menu.addAction(menu_icon("delete", ink), str(msg("Delete"))+"\tDel",lambda:self.slide_canvas.delete_selected())
        menu.exec(self.layer_list.viewport().mapToGlobal(point))
        if 0<=self.slide_canvas.selected<len(self.slide_canvas.items) and self.slide_canvas.items[self.slide_canvas.selected].get("hidden"):
            self.slide_canvas.release_selection()
        menu.deleteLater()

    def duplicate_canvas_object(self):
        index = self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items):
            return
        self.slide_canvas.duplicate_selected()
        self.refresh_layer_list()


    def delete_canvas_object(self):
        index=self.slide_canvas.selected
        if not 0 <= index < len(self.slide_canvas.items): return
        if self.settings.get("confirm_before_delete",True):
            answer=QMessageBox.question(self,msg('Delete element'),msg('Delete selected element?'),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:
                self.slide_canvas.setFocus(); return
        self.slide_canvas.delete_selected()
        self.refresh_layer_list()
        self.slide_canvas.setFocus()

    def choose_background_image(self):
        from PySide6.QtGui import QImageReader
        from PySide6.QtCore import QBuffer,QIODevice
        path,_ = QFileDialog.getOpenFileName(self,msg("Background image"),str(Path.home()),
                                             msg("{0} (*.png *.jpg *.jpeg *.webp *.bmp)",msg("Images")))
        if not path:
            return
        from app.limits import image_problem
        problem = image_problem(path)
        if problem:
            QMessageBox.warning(self, msg("Background image"), problem)
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            QMessageBox.warning(self,msg("Background image"),msg("This image could not be opened."))
            return
        # The middle of the picture in the shape of the slide, so that nothing in it is stretched.
        shape = self.slide_canvas.slide_w / self.slide_canvas.slide_h
        wide, high = min(image.width(), round(image.height()*shape)), min(image.height(), round(image.width()/shape))
        image = image.copy((image.width()-wide)//2, (image.height()-high)//2, max(1, wide), max(1, high))
        if image.width() > 3840:
            image = image.scaledToWidth(3840, Qt.TransformationMode.SmoothTransformation)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not (image.save(buffer,"PNG") if image.hasAlphaChannel() else image.save(buffer,"JPEG",92)):
            QMessageBox.warning(self,msg("Background image"),msg("This image could not be opened."))
            return
        self.slide_canvas.push_history()
        self.slide_canvas.background_image = bytes(buffer.data().toBase64()).decode("ascii")
        self.slide_canvas.update()

    def choose_slide_background(self):
        color = get_color(
            self.slide_canvas.background,
            self,
            msg('Background color')
        )

        if color.isValid():
            self.slide_canvas.push_history()
            self.slide_canvas.background_image = ""
            self.slide_canvas.keep_words_readable(color)
            self.slide_canvas.background = color
            style = dict(self.slide_canvas.background_style or {})
            for key in ("kind", "colors", "angle"):     # one colour now; pattern and lights stay
                style.pop(key, None)
            self.slide_canvas.background_style = style or None
            self.slide_canvas.update()
            self.refresh_background_drawer()

    def create_slide_image(self, width, height, canvas=None):
        canvas = self.slide_canvas if canvas is None else canvas
        from app.slide_size import fit
        # width x height is a box: a portrait slide comes out tall inside it, a landscape one wide.
        width, height = fit((canvas.slide_w, canvas.slide_h), width, height)
        even = canvas.even_letters
        image = QImage(
            width, height, QImage.Format.Format_ARGB32_Premultiplied if even else QImage.Format.Format_RGB32
        )
        image.fill(canvas.background)

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.scale(width / canvas.slide_w, height / canvas.slide_h)

        # The canvas itself is drawn complete, even while its entrances are being previewed.
        canvas.draw_scene(painter, False, still=canvas is self.slide_canvas)

        painter.end()
        if even:
            image.reinterpretAsFormat(QImage.Format.Format_RGB32)       # nothing is see-through: changes the same faster
        return image
