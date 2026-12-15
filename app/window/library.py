"""Library screens: All presentations, recycle bin, media studio, create hub."""
import re
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, QTimer, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import (
    IMAGE_EXTENSIONS,
    MEDIA_DIR,
    localized_widget,
    menu_caption,
    msg,
    presentation_menu,
    set_caption,
)
from app.graphics import ui_icon_pixmap
from app.themes import TEMPLATES, THEMES, build_template
from app.widgets.panels import ChoiceGrid, CreateChoiceCard, ProjectRows, TemplateCard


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
        self.refresh_template_previews()
        self.animate_page_entry(self.create_hub_page)

    def build_create_hub_page(self):
        page = QWidget()
        page.setObjectName("createHubPage")
        self.create_hub_body = page
        root = QVBoxLayout(page)
        root.setContentsMargins(32, 22, 18, 0)
        root.setSpacing(0)

        top = QHBoxLayout()
        self.create_back_button = localized_widget(QPushButton, msg('Back'))
        self.create_back_button.setObjectName("createBack")
        self.create_back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.create_back_button.setIconSize(QSize(16, 16))
        self.create_back_button.clicked.connect(lambda: self.pages.setCurrentWidget(self.home_page))
        top.addWidget(self.create_back_button)
        top.addStretch()
        root.addLayout(top)

        scroll = QScrollArea()
        scroll.setObjectName("createHubScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("createHubViewport")
        holder = QWidget()
        holder.setObjectName("createHubHolder")
        scroll.setWidget(holder)
        root.addWidget(scroll, 1)
        outer = QVBoxLayout(holder)
        outer.setContentsMargins(0, 24, 14, 40)
        outer.setSpacing(0)

        column = QWidget()
        column.setObjectName("createHubColumn")
        column.setMaximumWidth(1000)
        content = QVBoxLayout(column)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        title = localized_widget(QLabel, msg('What would you like to create?'))
        title.setObjectName("createTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(title)
        content.addSpacing(8)
        description = localized_widget(QLabel, msg('Choose a starting point.'))
        description.setObjectName("createSubtitle")
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(description)
        content.addSpacing(30)

        choices = ChoiceGrid()
        self.create_choices = []
        for kind, title_key, body_key, shortcut, callback in (
            ("presentation", 'New presentation', 'Start with an empty project for a new presentation.', "",
             lambda: self.create_project(copy_current_slides=False)),
            ("slide", 'New slide', 'Start with a blank slide and add your content.', "Ctrl+Shift+N",
             self.start_blank_slide),
            ("portrait", 'Portrait slide', 'A tall 9:16 slide for phones, stories and vertical screens.', "",
             self.start_portrait_slide),
            ("import", 'Import presentation', 'Open a PowerPoint (.pptx), Google Slides or PDF file and keep editing it here.',
             "", self.import_presentation),
        ):
            card = CreateChoiceCard(kind, msg(title_key), msg(body_key), shortcut)
            card.clicked.connect(callback)
            choices.add(card)
            self.create_choices.append(card)
        content.addWidget(choices)
        content.addSpacing(40)

        heading = localized_widget(QLabel, msg('Start from a template'))
        heading.setObjectName("createSection")
        content.addWidget(heading)
        content.addSpacing(14)
        gallery = QGridLayout()
        gallery.setHorizontalSpacing(18)
        gallery.setVerticalSpacing(18)
        self.template_cards = []
        for number, (template_id, spec) in enumerate(TEMPLATES.items()):
            detail = msg("{0} slides · {1}", len(spec["slides"]), msg(THEMES[spec["theme"]]["name"]))
            card = TemplateCard(template_id, msg(spec["name"]), msg(spec["description"]), detail)
            card.clicked.connect(lambda checked=False, choice=template_id: self.start_from_template(choice))
            gallery.addWidget(card, number // 3, number % 3)
            self.template_cards.append(card)
        for column_index in range(3):
            gallery.setColumnStretch(column_index, 1)
        content.addLayout(gallery)
        content.addSpacing(28)

        existing = QHBoxLayout()
        existing.setSpacing(6)
        existing.addStretch()
        hint = localized_widget(QLabel, msg('Looking for an existing presentation?'))
        hint.setObjectName("createSubtitle")
        existing.addWidget(hint)
        open_link = localized_widget(QPushButton, msg('Open presentation'))
        open_link.setObjectName("createLink")
        open_link.setCursor(Qt.CursorShape.PointingHandCursor)
        open_link.clicked.connect(self.open_projects)
        existing.addWidget(open_link)
        existing.addStretch()
        content.addLayout(existing)

        centred = QHBoxLayout()
        centred.addStretch(1)
        centred.addWidget(column, 30)
        centred.addStretch(1)
        outer.addLayout(centred)
        outer.addStretch(1)
        return page

    def refresh_template_previews(self):
        """Render each template's cover in the current language, once per language."""
        language = self.settings.get("language", "tr")
        if getattr(self, "_template_preview_language", None) == language:
            return
        self._template_preview_language = language
        for card in getattr(self, "template_cards", []):
            pages = build_template(card.template_id)
            image = self.render_design_page(pages[0], 640, 360)
            card.preview = QPixmap.fromImage(image)
            card.update()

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

    def style_create_hub(self, light):
        page = getattr(self, "create_hub_body", None)
        if page is None:
            return
        if light:
            background, ink, muted, hover = "#f6f7f8", "#26282c", "#6b6f76", "#e9ebee"
        else:
            background, ink, muted, hover = "#121214", "#e7e8ea", "#9a9da3", "#232529"
        accent = "#6f4f88" if light else "#b59ccb"
        sheet = f"""
            QWidget#createHubPage {{background:{background};}}
            QWidget#createHubColumn,QScrollArea#createHubScroll,QWidget#createHubViewport,
            QWidget#createHubHolder {{background:transparent;border:0;}}
            QWidget#createHubPage QLabel#createSection {{font-size:18px;font-weight:650;}}
            QScrollBar:vertical {{background:transparent;width:8px;margin:2px;}}
            QScrollBar::handle:vertical {{background:{hover};border-radius:3px;min-height:30px;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;height:0;}}
            QWidget#createHubPage QLabel {{background:transparent;color:{ink};}}
            QLabel#createTitle {{font-size:30px;font-weight:700;}}
            QWidget#createHubPage QLabel#createSubtitle {{color:{muted};font-size:14px;}}
            QPushButton#createBack {{background:transparent;color:{muted};border-radius:8px;padding:0 12px 0 8px;
                font-size:13px;font-weight:600;min-height:32px;max-height:32px;}}
            QPushButton#createBack:hover {{background:{hover};color:{ink};}}
            QPushButton#createLink {{background:transparent;color:{accent};padding:0 4px;font-size:14px;font-weight:600;
                min-height:24px;max-height:24px;}}
            QPushButton#createLink:hover {{text-decoration:underline;}}
        """
        page.setStyleSheet(self.borderless_buttons(sheet))
        ratio = max([screen.devicePixelRatio() for screen in QApplication.screens()] or [1.0])
        self.create_back_button.setIcon(QIcon(ui_icon_pixmap("back", muted, 16, ratio)))
        for card in self.create_choices + getattr(self, "template_cards", []):
            card.update()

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
            page.navigation_rail = self.library_rail(title)
            self.rail_stack.addWidget(page.navigation_rail)
        content = QWidget()
        content.setObjectName("homeContent")
        outer.addWidget(content,1)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32,24,32,28)
        layout.setSpacing(14)
        heading = localized_widget(QLabel,msg(title))
        heading.setObjectName("homeHeading")
        layout.addWidget(heading)
        return page,layout

    def build_bin_page(self):
        page,layout = self.library_page("Recycle bin")
        self.bin_list = ProjectRows()
        self.bin_list.setObjectName("libraryRows")
        self.bin_list.setSpacing(4)
        layout.addWidget(self.bin_list,1)
        self.bin_list.menuRequested.connect(self.bin_context_menu)
        self.bin_list.removeRequested.connect(self.delete_bin_selection)
        actions = QHBoxLayout()
        for title,fn in (("Restore project",self.restore_bin_selection),("Delete permanently",self.delete_bin_selection),
                         ("Empty recycle bin",self.empty_bin)):
            actions.addWidget(self.make_button(msg(title),"secondary",fn))
        layout.addLayout(actions)
        return page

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
        self.bin_list.clear()
        for entry in self.bin_entries():
            try:
                folder = self.bin_project(entry)
            except OSError:
                continue
            title = self._project_manifest(folder).get("name",folder.name)
            stamp = datetime.strptime(entry.name[:20],"%Y%m%d%H%M%S%f")
            row = QListWidgetItem(f"{title}     ·     {stamp:%d.%m.%Y %H:%M}",self.bin_list)
            row.setSizeHint(QSize(0,52))
            row.setData(Qt.UserRole,str(entry))

    def open_bin(self):
        self.refresh_bin()
        self.pages.setCurrentWidget(self.bin_page)

    def bin_context_menu(self,point):
        item = self.bin_list.itemAt(point)
        if not item:
            return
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
        row = self.bin_list.currentItem()
        if not row: return
        entry = Path(row.data(Qt.UserRole))
        try:
            folder = self.bin_project(entry)
            target = self.projects_dir.resolve()/folder.name
            if target.exists():
                raise OSError(msg("A project with this name already exists."))
            folder.rename(target)
            entry.rmdir()
        except OSError as error:
            QMessageBox.warning(self,msg("Restore project"),str(error))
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
        row = self.bin_list.currentItem()
        if row:
            entry = Path(row.data(Qt.UserRole))
            self.confirm_library_action(msg("Permanently delete “{0}”?",self.bin_project(entry).name),
                                        lambda:self.purge_entries([entry]))

    def empty_bin(self):
        entries = [Path(self.bin_list.item(i).data(Qt.UserRole)) for i in range(self.bin_list.count())]
        if entries:
            self.confirm_library_action(msg("Permanently delete all {0} projects?",len(entries)),lambda:self.purge_entries(entries))

    def build_projects_page(self):
        page,root = self.library_page("All presentations")
        heading = root.takeAt(0).widget()
        bar = QHBoxLayout()
        bar.addWidget(heading)
        bar.addStretch()
        more = QToolButton()
        more.setObjectName("projectOptions")
        more.setText("•••")
        more.setFixedSize(38,30)
        set_caption(more, "setAccessibleName", msg("Workspace options"))
        set_caption(more, "setToolTip", msg("Workspace options"))
        more.setPopupMode(QToolButton.InstantPopup)
        bar.addWidget(more)
        root.addLayout(bar)
        self.project_active_label = localized_widget(QLabel, msg("No project open"))
        self.project_active_label.setObjectName("recentTime")
        root.addWidget(self.project_active_label)
        page.setStyleSheet(page.styleSheet() + """
            QToolButton#projectOptions {background:transparent;color:#c6cad2;border:1px solid #43464d;border-radius:6px;}
            QToolButton#projectOptions:hover {border-color:#858992;}
            QToolButton#projectOptions::menu-indicator {image:none;width:0;}
            QWidget#presentationHome[sparkleLightTheme="true"] QToolButton#projectOptions {color:#343941;border-color:#c8cbd1;}
            QLabel#homeHeading {font-size:21px;font-weight:650;}
            QListWidget#projectGrid {background:transparent;border:0;outline:0;}
            QListWidget#projectGrid::item,QListWidget#projectGrid::item:hover,QListWidget#projectGrid::item:selected
                {background:transparent;border:0;}
            QListWidget#projectGrid QScrollBar:vertical {background:transparent;width:8px;margin:2px;}
            QListWidget#projectGrid QScrollBar::handle:vertical {background:rgba(128,128,140,90);border-radius:4px;min-height:30px;}
            QListWidget#projectGrid QScrollBar::add-line:vertical,QListWidget#projectGrid QScrollBar::sub-line:vertical,
            QListWidget#projectGrid QScrollBar::add-page:vertical,QListWidget#projectGrid QScrollBar::sub-page:vertical
                {background:transparent;height:0;}
        """)

        # A grid of compact cards: first slide, name, details; "⋯" or right click for the menu.
        from app.widgets.panels import ProjectCardDelegate
        self.project_list = ProjectRows()
        self.project_list.setObjectName("projectGrid")
        grid = self.project_list
        grid.setViewMode(QListWidget.ViewMode.IconMode)
        grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        grid.setMovement(QListWidget.Movement.Static)
        grid.setWrapping(True)
        grid.setUniformItemSizes(True)
        grid.setSpacing(0)
        grid.setGridSize(ProjectCardDelegate.CARD)
        grid.setMouseTracking(True)
        grid.setFrameShape(QFrame.Shape.NoFrame)
        grid.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        grid.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        grid.verticalScrollBar().setSingleStep(24)
        self.project_delegate = ProjectCardDelegate(grid)
        grid.setItemDelegate(self.project_delegate)
        self.project_list.setMinimumHeight(240)
        self.project_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.project_list.itemDoubleClicked.connect(self.open_project_item)
        self.project_list.menuRequested.connect(self.project_context_menu)
        self.project_list.removeRequested.connect(self.confirm_project_removal)
        root.addWidget(self.project_list, 1)

        menu = presentation_menu(more)
        more.setMenu(menu)
        menu_caption(menu,"addAction",msg("New project")).triggered.connect(lambda: self.create_project(copy_current_slides=False))
        menu_caption(menu,"addAction",msg("Save current")).triggered.connect(self.save_project_from_page)
        menu.addSeparator()
        self.add_project_actions(menu)
        return page

    def add_project_actions(self, menu):
        entries = (("Open selected presentation",self.open_selected_project),
                   ("Open in live control",self.open_selected_project_from_all_slides_in_live_control),
                   ("Delete",self.confirm_project_removal))
        actions = []
        for title, callback in entries:
            action = menu_caption(menu,"addAction",msg(title))
            action.triggered.connect(lambda checked=False, fn=callback: QTimer.singleShot(0,fn))
            actions.append(action)
        def update_selection():
            for action in actions:
                action.setEnabled(self.project_list.currentItem() is not None)
        menu.aboutToShow.connect(update_selection)

    def project_context_menu(self,point):
        item = self.project_list.itemAt(point)
        if not item:
            return
        self.project_list.setCurrentItem(item)
        menu = presentation_menu(self.project_list)
        self.add_project_actions(menu)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.project_list.viewport().mapToGlobal(point))

    def open_projects(self):
        self.refresh_project_list()
        self.pages.setCurrentWidget(self.projects_page)

    def refresh_project_list(self):
        self.project_list.clear()
        folders = sorted(
            (p for p in self.projects_dir.iterdir()
             if p.is_dir() and (p / "project.json").is_file()),
            key=lambda p: p.name.lower(),
        )
        from app.widgets.panels import ProjectCardDelegate
        active_name = self.active_project_path.name if self.active_project_path else None
        for folder in folders:
            manifest = self._project_manifest(folder)
            count = len(manifest.get("slides", []))
            name = str(manifest.get("name", folder.name))
            try:
                edited = manifest.get("edited_at") or (folder / "project.json").stat().st_mtime
                stamp = datetime.fromtimestamp(float(edited)).strftime("%d.%m.%Y")
            except (OSError, ValueError, TypeError, OverflowError):
                stamp = ""
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, str(folder))
            item.setData(ProjectCardDelegate.META,
                         "  ·  ".join(part for part in (str(msg("{0} slides", count)), stamp) if part))
            item.setData(ProjectCardDelegate.THUMB, self.launch_thumbnail(folder, manifest))
            if folder.name == active_name:
                item.setData(ProjectCardDelegate.ACTIVE, str(msg("Open now")))
            item.setToolTip(f"{name}\n{msg('Double-click to open')}")
            item.setSizeHint(ProjectCardDelegate.CARD)
            self.project_list.addItem(item)
            if folder.name == active_name:
                self.project_list.setCurrentItem(item)
        set_caption(self.project_active_label, 'setText', 
            msg("Active project: {0}", active_name) if active_name else msg('No project open')
        )
