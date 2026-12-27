"""Library screens: All presentations, recycle bin, media studio, create hub."""
import re
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, QTimer, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from app.core import (
    IMAGE_EXTENSIONS,
    MEDIA_DIR,
    localized_widget,
    msg,
    presentation_menu,
    set_caption,
)
from app.templates import TEMPLATES, build_template


class LibraryMixin:
    def build_media_page(self):
        page = QWidget()
        page.setObjectName("mediaPage")
        page.setStyleSheet("QWidget#mediaPage { background: #111214; color: #f0f1f3; }")
        root = QVBoxLayout(page)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(15)
        header = QHBoxLayout()
        title = localized_widget(QLabel, msg('Media studio'))
        title.setStyleSheet("font-size: 15px; font-weight: 800; letter-spacing: 1px;")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.make_button(
            msg('Back to overview'), "secondary",
            lambda: self.pages.setCurrentWidget(self.home_page),
        ))
        root.addLayout(header)
        root.addWidget(localized_widget(QLabel, msg('Import and organize images. Add a selected image as a full-slide visual to an open presentation.')))

        self.media_list = QListWidget()
        self.media_list.setIconSize(QSize(100, 70))
        self.media_list.setStyleSheet(
            "QListWidget { background: #1d1e20; color: #f0f1f3; border: 1px solid #383b40; border-radius: 10px; }"
            "QListWidget::item { padding: 7px; }"
            "QListWidget::item:selected { background: #464749; }"
        )
        root.addWidget(self.media_list, 1)
        actions = QHBoxLayout()
        actions.addWidget(self.make_button(
            msg('Import media'), "secondary", self.import_media_files
        ))
        actions.addWidget(self.make_button(
            msg('Add as slide'), "primary", self.add_media_as_slide
        ))
        root.addLayout(actions)
        return page

    def open_media_studio(self):
        self.refresh_media_list()
        self.pages.setCurrentWidget(self.media_page)

    def refresh_media_list(self):
        self.media_list.clear()
        for path in sorted(MEDIA_DIR.iterdir(), key=lambda p: p.name.lower()):
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            pixmap = QPixmap(str(path))
            icon = QIcon(pixmap.scaled(
                100, 70, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )) if not pixmap.isNull() else QIcon()
            item = QListWidgetItem(icon, path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.media_list.addItem(item)

    def import_media_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, msg('Import media'), str(Path.home()),
            msg("{0} (*.png *.jpg *.jpeg *.jfif *.webp *.bmp)", msg("Images")),
        )
        added = 0
        for filename in files:
            source_path = Path(filename)
            try:
                destination = self.copy_unique_file(source_path, MEDIA_DIR)
                added += int(destination is not None)
            except OSError as error:
                QMessageBox.warning(self, msg('Import media'), f"{source_path.name}\n{error}")
        self.refresh_media_list()
        if added:
            QMessageBox.information(self, msg('Media studio'), msg("Images imported: {0}", added))

    def add_media_as_slide(self):
        item = self.media_list.currentItem()
        if item is None:
            QMessageBox.information(self, msg('Media studio'), msg('Select an image first.'))
            return
        if not self.active_project_path:
            QMessageBox.information(
                self, msg('Media studio'), msg('Open a presentation from All Slides first.')
            )
            return
        source_path = Path(item.data(Qt.ItemDataRole.UserRole))
        destination = self.copy_unique_file(source_path, self._project_slide_dir())
        if destination is not None:
            self.slides.append(destination)
            self.selected_index = len(self.slides) - 1
            self.save_active_project()
            self.refresh_slide_list()
            self.update_interface()
            QMessageBox.information(self, msg('Media studio'), msg('Image added as a slide.'))

    def copy_unique_file(self, source_path, directory):
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / source_path.name
        index = 2
        while destination.exists():
            destination = directory / f"{source_path.stem}_{index}{source_path.suffix}"
            index += 1
        shutil.copy2(source_path, destination)
        return destination

    def open_create_hub(self):
        """What to start from, in a window over the page (app/widgets/create_page.py)."""
        from app.widgets.create_page import CreateWindow
        if getattr(self, "create_window", None) is not None:
            return self.create_window
        self.refresh_template_previews()
        window = self.create_window = CreateWindow(
            self,
            (("Blank presentation", "blank", "Ctrl+Shift+N", self.start_blank_slide),
             ("Portrait slide", "portrait", "", self.start_portrait_slide),
             ("Create with code", "code", "", None),          # still to come; a page of HTML already on a slide opens there
             ("Import PowerPoint or PDF", "import", "Ctrl+Shift+O", self.import_presentation)),
            [(template_id, spec["name"], lambda choice=template_id: self.start_from_template(choice))
             for template_id, spec in TEMPLATES.items()])
        for tile in window.template_tiles:
            tile.preview = self.template_pictures.get(tile.template_id)
        window.finished.connect(lambda _result: setattr(self, "create_window", None))
        window.open()
        return window

    def open_code_page(self):
        """Commands on the left, their slides on the right (app/widgets/code_page.py). Made the first time it is asked for."""
        if getattr(self, "code_page", None) is None:
            from app.widgets.code_page import CodePage
            self.code_page = CodePage(self.render_design_page, self.page_foot)
            self.code_page.made.connect(self.start_from_code)
            self.code_page.presented.connect(self.show_web_full)
            self.code_page.changed.connect(self.save_web)
            self.pages.addWidget(self.code_page)
        self.animate_page_entry(self.code_page)

    def start_from_code(self, pages, name):
        """The slides the commands made, as a new, unsaved presentation."""
        first = pages[0]
        state = dict(design_pages=pages, canvas_items=[dict(item) for item in first["items"]],
                     canvas_background=QColor(first["background"]), canvas_background_image="", slides=[])
        key = self.create_scratch_tab(state, title=name or None)
        self.saved_signatures[key] = None
        return key

    def refresh_template_previews(self):
        """Render each template's cover in the current language, once per language."""
        language = self.settings.get("language", "tr")
        if getattr(self, "_template_preview_language", None) == language:
            return
        self._template_preview_language = language
        self.template_pictures = {template_id: QPixmap.fromImage(self.render_design_page(build_template(template_id)[0], 640, 360))
                                  for template_id in TEMPLATES}

    def start_from_template(self, template_id):
        """Open a ready-made presentation as a new, unsaved tab."""
        pages = build_template(template_id)
        first = pages[0]
        state = dict(design_pages=pages, canvas_items=[dict(item) for item in first["items"]],
                     canvas_background=QColor(first["background"]),
                     canvas_background_image=first.get("background_image", ""), slides=[])
        key = self.create_scratch_tab(state, title=msg(TEMPLATES[template_id]["name"]))
        self._named_drafts.add(key)
        self.saved_signatures[key] = None
        return key

    def open_whiteboard(self):
        from app.widgets.board_view import open_board
        return open_board(self)

    def board_to_slides(self, pages):
        """What was written on the whiteboard, as a new, unsaved presentation."""
        first = pages[0]
        state = dict(design_pages=pages, canvas_items=[dict(item) for item in first["items"]],
                     canvas_background=QColor(first["background"]),
                     canvas_background_image=first["background_image"], slides=[])
        key = self.create_scratch_tab(state, title=msg("Whiteboard"))
        self.saved_signatures[key] = None
        return key

    def style_code_page(self):
        if getattr(self, "code_page", None) is not None:
            self.code_page.say()

    def library_page(self,title,with_rail=True):
        page = QWidget()
        page.setObjectName("presentationHome")
        page.setStyleSheet(self.home_page.styleSheet()+"""
            QListWidget#libraryRows {background:transparent;border:0;outline:0;}
            QListWidget#libraryRows::item {background:#202225;color:#e7e8ea;border:1px solid #393b40;border-radius:10px;padding:6px 16px;}
            QListWidget#libraryRows::item:selected {background:#414244;border-color:#929395;color:white;}
            QWidget#presentationHome[sparkleLightTheme="true"] QListWidget#libraryRows::item {background:white;color:#292a2c;border-color:#d7d8da;}
            QWidget#presentationHome[sparkleLightTheme="true"] QListWidget#libraryRows::item:selected {background:#e2e3e5;color:#2c2d2f;border-color:#8e8f91;}
        """)
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        if with_rail:
            page.nav_name = title
        content = QWidget()
        content.setObjectName("homeContent")
        outer.addWidget(content,1)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28,22,28,28)
        layout.setSpacing(14)
        from app.widgets.presentations_page import Title
        heading = Title()
        set_caption(heading,"setText",msg(title))
        layout.addWidget(heading)
        return page,layout

    def build_bin_page(self):
        from app.widgets.trash_page import build_trash_page
        page = build_trash_page(self)
        page.nav_name = "Recycle bin"
        parts = page.trash
        self.bin_list = parts["grid"]
        self.bin_empty = parts["empty"]
        self.bin_actions = parts["keys"]["empty"]
        self.bin_list.menuRequested.connect(self.bin_context_menu)
        self.bin_list.removeRequested.connect(self.delete_bin_selection)
        self.bin_list.restoreRequested.connect(self.restore_bin_items)
        self.bin_list.deleteRequested.connect(self.delete_bin_items)
        self.bin_list.itemSelectionChanged.connect(self.reflect_bin_selection)
        parts["keys"]["restore"].clicked.connect(self.restore_bin_selection)
        parts["keys"]["delete"].clicked.connect(self.delete_bin_selection)
        parts["keys"]["empty"].clicked.connect(self.empty_bin)
        return page

    def reflect_bin_selection(self):
        """The keys for the chosen cards show while some are chosen; the count says how many."""
        parts = self.bin_page.trash
        chosen = len(self.bin_list.selectedItems())
        parts["keys"]["restore"].setVisible(chosen > 0)
        parts["keys"]["delete"].setVisible(chosen > 0)
        set_caption(parts["chosen"], "setText", msg("{0} selected", chosen) if chosen > 1 else "")
        parts["chosen"].setVisible(chosen > 1)

    def trash_root(self):
        root = self.projects_dir.resolve()/".shineup-trash"
        if root.resolve()!=root:
            raise OSError(str(root))
        return root

    def bin_entries(self):
        root = self.trash_root()
        if not root.is_dir():
            return []
        return [entry for entry in sorted(root.iterdir(),reverse=True)
                if re.fullmatch(r"\d{20}-[0-9a-f]{32}",entry.name) and entry.resolve()==entry and entry.is_dir()]

    def bin_project(self,entry):
        if entry.parent!=self.trash_root() or entry.resolve()!=entry or not re.fullmatch(r"\d{20}-[0-9a-f]{32}",entry.name):
            raise OSError(str(entry))
        children = list(entry.iterdir())
        if len(children)!=1 or children[0].resolve()!=children[0] or not children[0].is_dir():
            raise OSError(str(entry))
        return children[0]

    def refresh_bin(self):
        from app.widgets.home_list import read_cover
        from app.widgets.home_parts import short_time
        from app.widgets.trash_page import COVER, ROLE_META, ROLE_PICTURE, ROLE_TITLE
        self.bin_list.clear()
        for entry in self.bin_entries():
            try:
                folder = self.bin_project(entry)
            except OSError:
                continue
            manifest = self._project_manifest(folder)
            title = str(manifest.get("name",folder.name))
            stamp = datetime.strptime(entry.name[:20],"%Y%m%d%H%M%S%f")
            names = manifest.get("design_files") or manifest.get("slides",[])
            slides = max(1,len(manifest.get("design_pages",[])),len(names))
            first = next((folder/"slides"/name for name in manifest.get("slides",[])[:1]),None)
            picture = read_cover(first,QSize(COVER.width()*2,COVER.height()*2)) if first is not None else None
            if picture is None or picture.isNull():
                try:
                    picture = self.launch_thumbnail(folder,manifest)
                except Exception:
                    picture = None
            row = QListWidgetItem(self.bin_list)
            row.setData(Qt.UserRole,str(entry))
            row.setData(Qt.UserRole+1,title)
            row.setData(Qt.UserRole+2,"  ·  ".join((str(msg("Deleted {0}",short_time(stamp.timestamp()))),
                                                    str(msg("{0} slides",slides)))))
            row.setData(Qt.UserRole+3,picture)
            row.setToolTip(f"{title}\n{stamp:%d.%m.%Y %H:%M}")
        filled = self.bin_list.count()>0
        parts = self.bin_page.trash
        parts["stack"].setCurrentWidget(self.bin_list if filled else self.bin_empty)
        parts["keys"]["empty"].setVisible(filled)
        parts["count"].setText(str(self.bin_list.count()) if filled else "")
        self.reflect_bin_selection()

    def open_bin(self):
        self.refresh_bin()
        self.pages.setCurrentWidget(self.bin_page)

    def bin_context_menu(self,point):
        item = self.bin_list.itemAt(point)
        if not item:
            return
        if not item.isSelected():
            self.bin_list.setCurrentItem(item)
        menu = presentation_menu(self.bin_list)
        menu.addAction(msg("Restore project"),lambda:QTimer.singleShot(0,self.restore_bin_selection))
        menu.addAction(msg("Delete permanently"),lambda:QTimer.singleShot(0,self.delete_bin_selection))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.bin_list.viewport().mapToGlobal(point))

    def confirm_library_action(self,question,action):
        dialog = QMessageBox(QMessageBox.Question,msg("Shine Up"),question,QMessageBox.Yes|QMessageBox.Cancel,self)
        dialog.setDefaultButton(QMessageBox.Cancel)
        def finished(result):
            if result==QMessageBox.Yes:
                try:
                    action()
                except OSError as error:
                    QMessageBox.warning(self,msg("Shine Up"),str(error))
            dialog.deleteLater()
        dialog.finished.connect(finished)
        dialog.open()

    def restore_bin_selection(self):
        self.restore_bin_items(self.bin_list.selectedItems())

    def restore_bin_items(self,items):
        entries = [Path(item.data(Qt.UserRole)) for item in items]
        if not entries:
            return
        problems = []
        for entry in entries:
            try:
                folder = self.bin_project(entry)
                target = self.projects_dir.resolve()/folder.name
                if target.exists():
                    raise OSError(msg("A project with this name already exists."))
                folder.rename(target)
                entry.rmdir()
            except OSError as error:
                problems.append(str(error))
        if problems:
            QMessageBox.warning(self,msg("Restore project"),"\n".join(dict.fromkeys(problems)))
        self.refresh_bin()
        self.refresh_project_list()
        self.refresh_recent_activity()
        self.refresh_live_project_list()

    def purge_entries(self,entries):
        try:
            for entry in entries:
                self.bin_project(entry)
                shutil.rmtree(entry)
        finally:
            self.refresh_bin()

    def delete_bin_selection(self):
        self.delete_bin_items(self.bin_list.selectedItems())

    def delete_bin_items(self,items):
        entries = [Path(item.data(Qt.UserRole)) for item in items]
        if not entries:
            return
        if len(entries) == 1:
            question = msg("Permanently delete “{0}”?",items[0].data(Qt.UserRole+1) or self.bin_project(entries[0]).name)
        else:
            question = msg("Permanently delete {0} projects?",len(entries))
        self.confirm_library_action(question,lambda:self.purge_entries(entries))

    def empty_bin(self):
        entries = [Path(self.bin_list.item(i).data(Qt.UserRole)) for i in range(self.bin_list.count())]
        if entries:
            self.confirm_library_action(msg("Permanently delete all {0} projects?",len(entries)),lambda:self.purge_entries(entries))

    def build_projects_page(self):
        from app import design
        from app.widgets.backdrop import EmptyState
        from app.widgets.presentations_page import PresentationsPage
        start = design.WorkButton("main")
        set_caption(start,"setText",msg("New presentation"))
        start.clicked.connect(lambda checked=False: self.open_create_hub())
        empty = EmptyState(start)
        set_caption(empty.title,"setText",msg("No presentations yet"))
        set_caption(empty.note,"setText",msg("Presentations you save appear here, newest first."))
        empty.hide()

        return PresentationsPage(self.refresh_project_list,self.page_foot,empty)

    def page_foot(self):
        """The room a page keeps free at its foot for the bar."""
        if self.nav_bar.top:
            return 28
        dock = getattr(self, "open_dock", None)
        return self.nav_bar.HEIGHT + 16 + (dock.room() if dock is not None else 0)

    def open_projects(self):
        if self.pages.currentWidget() is self.projects_page:
            self.refresh_project_list()
        self.pages.setCurrentWidget(self.projects_page)

    def refresh_project_list(self):
        """The cards of All presentations; while another page is in front they wait until this one opens."""
        page = getattr(self, "projects_page", None)
        if page is None or not page.isVisible():
            return
        from app.widgets.presentations_page import PresentationCard
        found = []
        for folder in self.projects_dir.iterdir():
            try:
                found.append((folder.name not in self.pinned_projects, -(folder/"project.json").stat().st_mtime, folder))
            except OSError:
                continue                # not a presentation, or just taken away
        cards = []
        for *_, folder in sorted(found, key=lambda entry: entry[:2]):
            card = self.presentation_card(folder, PresentationCard, page.list)
            if self.active_project_path is not None and folder.name == self.active_project_path.name:
                card.open_now = True
                card.details = f"{msg('Open now')}  ·  {card.details}"
            card.startAsked.connect(lambda f=folder: self.present_home_project(f))
            card.removeAsked.connect(lambda f=folder: self.confirm_project_removal(f))
            cards.append(card)
        page.show_cards(cards)
