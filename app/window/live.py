"""Live presentation control: picker, output, projector, stopwatches, slide list."""
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core import LIVE_TAB, localized_widget, menu_caption, msg, presentation_menu, set_caption
from app.displays import (displays_mirrored, extend_displays, open_cast_panel, open_display_settings, qt_screen_name,
                          screen_label, screen_name, soft_displays, windows_screen_info)
from app.graphics import animated_shape, motion_item, transition_overlay, ui_icon_pixmap
from app.widgets.panels import LaunchCardDelegate


class LiveMixin:
    def fit_live_layout(self):
        """Arrange the live desk for the room it has: full screen, half, a quarter or narrower.

        The desk never scrolls: as space shrinks, secondary parts step aside (slide shelf,
        timers, headings), the next-slide panel narrows, and in a tall narrow window it moves
        under the live output.
        """
        if not hasattr(self, "live_next_panel") or getattr(self, "_fitting_live", False):
            return
        self._fitting_live = True
        try:
            view = self.library_viewport.size()
            width, height = view.width(), view.height()
            compact = width < 760 or height < 560
            stacked = width < 600 and height >= 520
            margin_x, margin_y = (10, 8) if compact else (18, 16)
            self.live_root.setContentsMargins(margin_x, margin_y, margin_x, margin_y)
            self.live_root.setSpacing(8 if compact else 14)
            self.live_header_layout.setContentsMargins(0, 0 if compact else 2, 0, 0 if compact else 6)
            self.live_workspace.setSpacing(8 if compact else 14)
            self.live_workspace.setDirection(QBoxLayout.Direction.TopToBottom if stacked
                                             else QBoxLayout.Direction.LeftToRight)
            pad = 8 if compact else 16
            self.live_program_layout.setContentsMargins(pad, pad, pad, pad)
            self.live_program_layout.setSpacing(6 if compact else 12)
            for title in self.live_titles:
                title.setVisible(height >= 520)
            self.live_shelf.setVisible(height >= (900 if stacked else 600))
            self.current_view.setMinimumHeight(220 if height >= 560 else 72)

            panel = self.live_next_panel
            panel.setVisible(stacked or width >= 440)
            inner = 10 if compact else 14
            self.live_next_layout.setContentsMargins(inner, 10 if compact else 16, inner, inner)
            self.live_next_layout.setSpacing(8 if compact else 12)
            if stacked:
                panel.setMinimumWidth(0)
                panel.setMaximumWidth(16777215)
                preview = 112
            else:
                panel_width = 300 if width >= 1000 else max(180, min(300, int(width * 0.31)))
                panel.setFixedWidth(panel_width)
                preview = min(112, round((panel_width - 2 * inner) * 9 / 16))
            self.next_view.setFixedHeight(preview if height >= 300 else min(preview, 64))
            self.live_utilities.setVisible(not stacked and height >= 600)
            self.live_utilities.setFixedHeight(230 if height >= 760 else 170)
            self.return_button.setVisible(height >= 440)
            self.next_slide_label.setVisible(height >= 360)

            # The screen picker keeps only its icon when the header gets tight.
            button = self.live_screen_button
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if width >= 820
                                      else Qt.ToolButtonStyle.ToolButtonIconOnly)
            from app.widgets.live_keys import fit_width
            fit_width(button)
            self.clock_summary.setFixedWidth(132 if width >= 420 else 104)
        finally:
            self._fitting_live = False

    def build_live_project_picker_page(self):
        page,root = self.library_page("Launch Slide", with_rail=True)
        body = QWidget()
        body.setObjectName("launchBody")
        self.launch_body = body
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(16)
        root.addWidget(body, 1)

        grid = QListWidget()
        grid.setObjectName("launchGrid")
        grid.setViewMode(QListWidget.ViewMode.IconMode)
        grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        grid.setMovement(QListWidget.Movement.Static)
        grid.setWrapping(True)
        grid.setUniformItemSizes(True)
        grid.setSpacing(0)
        grid.setGridSize(LaunchCardDelegate.CARD)
        grid.setMouseTracking(True)
        grid.setFrameShape(QFrame.Shape.NoFrame)
        grid.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        grid.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        grid.verticalScrollBar().setSingleStep(24)
        set_caption(grid, "setAccessibleName", msg("Choose a presentation"))
        self.launch_delegate = LaunchCardDelegate(grid)
        grid.setItemDelegate(self.launch_delegate)
        grid.itemActivated.connect(self.open_live_project_item)
        grid.itemClicked.connect(self.launch_card_clicked)
        grid.currentItemChanged.connect(lambda *_: self.refresh_launch_actions())
        self.live_project_list = grid
        column.addWidget(grid, 1)

        empty = QFrame()
        empty.setObjectName("launchEmpty")
        empty_column = QVBoxLayout(empty)
        empty_column.setSpacing(10)
        empty_column.addStretch(2)
        self.launch_empty_icon = QLabel()
        self.launch_empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_column.addWidget(self.launch_empty_icon)
        title = localized_widget(QLabel, msg("No presentations yet"))
        title.setObjectName("launchEmptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_column.addWidget(title)
        note = localized_widget(QLabel, msg("Create a presentation first, then come back here to present it."))
        note.setObjectName("launchEmptyNote")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setWordWrap(True)
        empty_column.addWidget(note)
        create = localized_widget(QPushButton, msg("Create presentation"))
        create.setObjectName("launchPrimary")
        create.setCursor(Qt.CursorShape.PointingHandCursor)
        create.clicked.connect(self.start_blank_slide)
        empty_column.addSpacing(6)
        empty_column.addWidget(create, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_column.addStretch(3)
        self.launch_empty = empty
        empty.hide()
        column.addWidget(empty, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.live_project_status = localized_widget(QLabel, "")
        self.live_project_status.setObjectName("launchStatus")
        footer.addWidget(self.live_project_status)
        footer.addStretch()
        self.launch_manage_button = localized_widget(QPushButton, msg("Manage presentations"))
        self.launch_manage_button.setObjectName("launchSecondary")
        self.launch_manage_button.clicked.connect(self.open_projects)
        self.launch_start_button = localized_widget(QPushButton, msg("Start presentation"))
        self.launch_start_button.setObjectName("launchPrimary")
        self.launch_start_button.clicked.connect(self.open_selected_project_in_live_control)
        for button in (self.launch_manage_button, self.launch_start_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setIconSize(QSize(16, 16))
            footer.addWidget(button)
        column.addLayout(footer)
        return page

    def launch_thumbnail(self, folder, manifest):
        """The first slide, cropped to 16:9 for a Launch Slide card."""
        size = QSize(472, 266)
        for name in manifest.get("slides", [])[:1]:
            pixmap = QPixmap(str(folder / "slides" / name))
            if not pixmap.isNull():
                pixmap = pixmap.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                       Qt.TransformationMode.SmoothTransformation)
                return pixmap.copy((pixmap.width() - size.width()) // 2, (pixmap.height() - size.height()) // 2,
                                   size.width(), size.height())
        color = QColor(str(manifest.get("design", {}).get("background", "")))
        if color.isValid():
            pixmap = QPixmap(size)
            pixmap.fill(color)
            return pixmap
        return None

    def launch_card_clicked(self, item):
        """A click on a card's play button starts it; anywhere else on the card just selects it."""
        grid = self.live_project_list
        point = grid.viewport().mapFromGlobal(QCursor.pos())
        if self.launch_delegate.badge_rect(grid.visualItemRect(item)).contains(QPointF(point)):
            self.open_live_project_item(item)

    def refresh_launch_actions(self):
        if hasattr(self, "launch_start_button"):
            self.launch_start_button.setEnabled(self.live_project_list.currentItem() is not None)

    def style_launch_page(self, light):
        body = getattr(self, "launch_body", None)
        if body is None:
            return
        if light:
            ink, muted, card, hover, edge, control, placeholder = (
                "#1f2328", "#656b74", "#ffffff", "#eceef1", "#d9dce0", "#eceef1", "#eef0f3")
        else:
            ink, muted, card, hover, edge, control, placeholder = (
                "#e6e8eb", "#9298a1", "#1f2024", "#222327", "#303236", "#26282c", "#26282c")
        accent, accent_hover = "#ea3d14", "#f2552d"
        sheet = f"""
            QWidget#launchBody,QFrame#launchEmpty {{background:transparent;border:0;}}
            QWidget#launchBody QLabel {{background:transparent;color:{ink};}}
            QWidget#launchBody QLabel#launchIntro,QWidget#launchBody QLabel#launchStatus {{color:{muted};font-size:13px;}}
            QWidget#launchBody QLabel#launchEmptyTitle {{font-size:19px;font-weight:650;}}
            QWidget#launchBody QLabel#launchEmptyNote {{color:{muted};font-size:13px;}}
            QListWidget#launchGrid {{background:transparent;border:0;outline:0;}}
            QListWidget#launchGrid::item,QListWidget#launchGrid::item:hover,QListWidget#launchGrid::item:selected
                {{background:transparent;border:0;}}
            QPushButton#launchPrimary {{background:{accent};color:white;border:1px solid {accent};border-radius:3px;
                padding:0 16px;font-size:13px;font-weight:500;min-height:30px;max-height:30px;}}
            QPushButton#launchPrimary:hover {{background:{accent_hover};border-color:{accent_hover};}}
            QPushButton#launchPrimary:disabled {{background:transparent;color:{muted};border-color:{edge};}}
            QPushButton#launchSecondary {{background:transparent;color:{ink};border:1px solid {edge};border-radius:3px;
                padding:0 14px;font-size:13px;font-weight:500;min-height:30px;max-height:30px;}}
            QPushButton#launchSecondary:hover {{background:{control};}}
            QScrollBar:vertical {{background:transparent;width:8px;margin:2px;}}
            QScrollBar::handle:vertical {{background:{edge};border-radius:0;min-height:30px;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;height:0;}}
        """
        body.setStyleSheet(self.borderless_buttons(sheet))
        self.launch_delegate.set_colors(card=card, hover=hover, edge=edge, ink=ink, muted=muted,
                                        accent="#ea3d14" if light else "#ff7a52", placeholder=placeholder)
        ratio = max([screen.devicePixelRatio() for screen in QApplication.screens()] or [1.0])
        self.launch_start_button.setIcon(QIcon(ui_icon_pixmap("play", "#ffffff", 16, ratio)))
        self.launch_manage_button.setIcon(QIcon(ui_icon_pixmap("presentations", ink, 16, ratio)))
        self.launch_empty_icon.setPixmap(ui_icon_pixmap("launch", muted, 48, ratio, 1.4))
        self.live_project_list.viewport().update()
        if hasattr(self, "project_delegate"):
            self.project_delegate.set_colors(card=card, hover=hover, edge=edge, ink=ink, muted=muted,
                                             accent="#ea3d14" if light else "#ff7a52", placeholder=placeholder)
            self.project_list.viewport().update()

    def refresh_live_project_list(self):
        self.live_project_list.clear()
        folders = sorted(
            (p for p in self.projects_dir.iterdir()
             if p.is_dir() and (p / "project.json").is_file()),
            key=lambda p: p.name.lower(),
        )
        active_path = (
            self.active_project_path.resolve()
            if self.active_project_path else None
        )
        for folder in folders:
            self.loading_checkpoint()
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
            item.setData(LaunchCardDelegate.META,
                         "  ·  ".join(part for part in (str(msg("{0} slides", count)), stamp) if part))
            item.setData(LaunchCardDelegate.THUMB, self.launch_thumbnail(folder, manifest))
            item.setToolTip(f"{name}\n{msg('Double-click to start')}")
            item.setSizeHint(LaunchCardDelegate.CARD)
            self.live_project_list.addItem(item)
            if active_path == folder.resolve():
                self.live_project_list.setCurrentItem(item)
        if folders and self.live_project_list.currentItem() is None:
            self.live_project_list.setCurrentRow(0)
        self.live_project_list.setVisible(bool(folders))
        if hasattr(self, "launch_empty"):
            self.launch_empty.setVisible(not folders)
            self.launch_start_button.setVisible(bool(folders))
        set_caption(self.live_project_status, 'setText',
            msg("Presentations: {0}", len(folders)) if folders else "")
        self.refresh_launch_actions()

    def open_live_project_item(self,item):
        if item is None:
            return
        folder = Path(item.data(Qt.UserRole))
        name = self._project_manifest(folder).get("name",folder.name)
        dialog = QDialog(self)
        dialog.setWindowTitle(msg("Presentation screens"))
        dialog.setMinimumWidth(660)
        light = self._theme_is_light
        bg,card,ink,edge,accent = (("#f7f8f9","#ffffff","#2a2d31","#dbdde0","#ea3d14") if light else
                                    ("#131316","#24262a","#e2e8f0","#414449","#ff5a2e"))
        dialog.setStyleSheet(f"QDialog {{background:{bg};}} QLabel {{color:{ink};background:transparent;}} QComboBox {{background:{card};color:{ink};border:1px solid {edge};border-radius:8px;padding:7px;}} QPushButton#primary {{background:{accent};color:white;border:0;border-radius:8px;padding:8px 16px;}}")
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(10)
        heading = QLabel(name)
        heading.setTextFormat(Qt.PlainText)
        heading.setWordWrap(True)
        heading.setStyleSheet("font-size:19px;font-weight:700;")
        layout.addWidget(heading)
        control,output = QComboBox(),QComboBox()
        for caption,combo in (("Control screen",control),("Presentation screen",output)):
            label = QLabel(msg(caption))
            label.setBuddy(combo)
            combo.setAccessibleName(msg(caption))
            layout.addWidget(label)
            layout.addWidget(combo)
        # Sound goes with the picture: a TV's HDMI speakers are picked for it, and can be changed here.
        from app.audio_route import route
        sound = QComboBox()
        sound.setAccessibleName(msg("Sound output"))
        sound_label = QLabel(msg("Sound output"))
        sound_label.setBuddy(sound)
        layout.addWidget(sound_label)
        layout.addWidget(sound)
        sound_ids = []
        sound_touched = []
        def fill_sound(preferred=None):
            current = preferred if preferred is not None else (sound_ids[sound.currentIndex()] if sound_ids and sound.currentIndex() >= 0 else route().device_id)
            sound.blockSignals(True)
            sound.clear()
            sound_ids[:] = [None]
            default = route().default_name()
            sound.addItem(str(msg("System default")) + (f" · {default}" if default else ""))
            for ident, name in route().available():
                sound_ids.append(ident)
                sound.addItem(name)
            sound.setCurrentIndex(sound_ids.index(current) if current in sound_ids else 0)
            sound.blockSignals(False)
        def match_sound(screen):
            """The speakers of the TV or board on screen, if Windows lists them under its name."""
            if screen is None:
                return None
            info = windows_screen_info(screen) or []
            names = [friendly for friendly, internal, _ in info if friendly and not internal] or [qt_screen_name(screen)]
            return next((found for found in map(route().match_screen, names) if found), None)
        def suggest_sound(screen):
            if sound_touched:
                return
            found = match_sound(screen)
            fill_sound(found if found else route().device_id)
        sound.activated.connect(lambda _index: sound_touched.append(True))
        fill_sound(route().device_id)
        screens = []
        display_name = screen_label
        # With one screen, explain how to reach a TV or projector and offer the fix in one click.
        help_box = QFrame()
        help_box.setObjectName("screenHelp")
        help_box.setStyleSheet(f"QFrame#screenHelp {{background:{card};border:1px solid {edge};border-radius:10px;}}"
                               f" QFrame#screenHelp QLabel {{color:{ink};}}")
        help_layout = QVBoxLayout(help_box)
        help_layout.setContentsMargins(14,12,14,12)
        help_layout.setSpacing(8)
        help_title = QLabel()
        help_title.setStyleSheet("font-weight:700;")
        help_title.setWordWrap(True)
        help_text = QLabel()
        help_text.setWordWrap(True)
        help_layout.addWidget(help_title)
        help_layout.addWidget(help_text)
        help_actions = QHBoxLayout()
        extend_button = self.make_button(msg("Extend screens"),"primary",lambda: extend_screens())
        # A TV or board fed below its own resolution looks blurry and squashed: offer its own resolution.
        sharp_button = self.make_button(msg("Use full resolution"),"primary",lambda: sharpen())
        soft_now = []
        cast_button = self.make_button(msg("Connect to a wireless display"),"secondary",open_cast_panel)
        settings_button = self.make_button(msg("Display settings"),"secondary",open_display_settings)
        for button in (sharp_button,extend_button,cast_button,settings_button):
            button.setMinimumHeight(34)
            help_actions.addWidget(button)
        help_actions.addStretch()
        help_layout.addLayout(help_actions)
        def refresh_help():
            from app.sharp_display import text_for, title_for
            mirrored = displays_mirrored()
            single = len(screens) < 2
            soft_now[:] = soft_displays()
            help_box.setVisible(single or bool(soft_now))
            extend_button.setVisible(mirrored)
            sharp_button.setVisible(bool(soft_now))
            cast_button.setVisible(not soft_now)
            if soft_now:
                help_title.setText(title_for(soft_now[0]))
                help_text.setText(text_for(soft_now[0]))
            elif mirrored:
                help_title.setText(msg("The TV or projector is mirroring this screen"))
                help_text.setText(msg("Windows shows the same picture on both (\"Duplicate\"), so the presentation cannot open there on its own. Choose Extend screens and the TV becomes a separate presentation screen."))
            else:
                help_title.setText(msg("Only this screen was found"))
                help_text.setText(msg("Connect the TV or projector with a cable, or wirelessly through Windows Cast (Win+K). Bluetooth cannot carry the picture; wireless displays use Wi-Fi. The list updates on its own."))
            dialog.adjustSize()
        def extend_screens():
            if not extend_displays():
                open_display_settings()
        def sharpen():
            from app.sharp_display import fix
            if soft_now and fix(dialog, soft_now[0]):
                refresh_screens()
        def refresh_output(*_):
            previous = output.currentData()
            output.clear()
            for i,screen in enumerate(screens):
                if i!=control.currentData():
                    output.addItem(display_name(i,screen),i)
            output.addItem(msg("Preview in Live Control"),-1)
            match = output.findData(previous) if previous is not None and previous >= 0 else -1
            # A screen that was just connected is the one people want to present on.
            output.setCurrentIndex(max(0,match))
            refresh_sound()
        def refresh_sound(*_):
            # Mirrored ("Duplicate"): the TV hides inside this one screen, so look there too.
            index = output.currentData()
            chosen = screens[index] if index is not None and index >= 0 and index < len(screens) else None
            if chosen is None and 0 <= (control.currentData() or 0) < len(screens):
                chosen = screens[control.currentData() or 0]
            suggest_sound(chosen)
        def refresh_screens(*_):
            screens[:] = QApplication.screens()
            control.blockSignals(True)
            control.clear()
            for i,screen in enumerate(screens):
                control.addItem(display_name(i,screen),i)
            control.setCurrentIndex(screens.index(self.screen()) if self.screen() in screens else 0)
            control.blockSignals(False)
            refresh_output()
            refresh_help()
        control.currentIndexChanged.connect(refresh_output)
        output.currentIndexChanged.connect(refresh_sound)
        layout.addWidget(help_box)
        refresh_screens()
        app = QApplication.instance()
        app.screenAdded.connect(refresh_screens)
        app.screenRemoved.connect(refresh_screens)
        # Switching Duplicate/Extend in Windows does not always reach Qt as a screen change; look again.
        watch = QTimer(dialog)
        watch.setInterval(1500)
        watch.timeout.connect(lambda: refresh_help() if help_box.isVisible() or displays_mirrored() or soft_displays() else None)
        watch.start()
        self._screen_dialog = dialog
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.make_button(msg("Cancel"),"secondary",dialog.reject))
        # Without a second screen (a laptop, a touch board) the slides simply fill this screen.
        single = len(screens) < 2
        solo = self.make_button(msg("Present on this screen"),"primary" if single else "secondary",
                                lambda: (dialog.setProperty("solo",True),dialog.accept()))
        self._present_here_button = solo
        set_caption(solo,"setToolTip",msg("Full screen on this screen: tap right for the next slide, left for the previous; hold for the menu."))
        actions.addWidget(solo)
        start = self.make_button(msg("Start live control"),"secondary" if single else "primary",dialog.accept)
        actions.addWidget(start)
        layout.addLayout(actions)
        try:
            accepted = dialog.exec()
            if accepted and sound_ids and sound.currentIndex() >= 0:
                route().choose(sound_ids[sound.currentIndex()])
            if accepted and dialog.property("solo"):
                screen = screens[control.currentData()] if control.currentIndex()>=0 else self.screen()
                QTimer.singleShot(0,lambda: self.present_on_this_screen(folder,screen))
            elif dialog.result() and control.currentIndex()>=0:
                operator = screens[control.currentData()]
                audience = screens[output.currentData()] if output.currentData()>=0 else None
                self.open_project(folder,destination="live",screens=(operator,audience))
        finally:
            watch.stop()
            self._screen_dialog = None
            app.screenAdded.disconnect(refresh_screens)
            app.screenRemoved.disconnect(refresh_screens)
            dialog.deleteLater()

    def open_selected_project_in_live_control(self):
        item = self.live_project_list.currentItem()
        if item is None:
            QMessageBox.information(
                self, msg('Launch Slide'), msg('Select a presentation first.')
            )
            return
        self.open_live_project_item(item)

    def open_selected_project_from_all_slides_in_live_control(self):
        item = self.project_list.currentItem()
        if item is None:
            QMessageBox.information(
                self, msg('Launch Slide'), msg('Select a presentation first.')
            )
            return
        self.open_live_project_item(item)

    def update_video_shortcuts(self):
        enabled = self.pages.currentWidget() is self.live_page and bool(self.live_transport.player()) and self.settings.get("shortcuts_enabled",True)
        for shortcut in self.video_shortcuts:
            shortcut.setEnabled(enabled)

    def select_live_tab(self):
        tabs = self.workspace_tabs
        index = next((i for i in range(tabs.count()) if tabs.tabData(i) == LIVE_TAB), -1)
        if index >= 0 and self._active_workspace_tab_data == LIVE_TAB:
            return
        self._save_active_project_tab_state()
        blocked = tabs.blockSignals(True)
        try:
            if index < 0:
                index = tabs.addTab(msg("Launch Slide"))
                tabs.setTabData(index, LIVE_TAB)
            tabs.setCurrentIndex(index)
            self._active_workspace_tab_data = LIVE_TAB
        finally:
            tabs.blockSignals(blocked)

    def open_live_control(self):
        self._save_active_project_tab_state()
        blocked = self.workspace_tabs.blockSignals(True)
        self.workspace_tabs.setCurrentIndex(0)
        for index in range(self.workspace_tabs.count()-1,0,-1):
            if self.workspace_tabs.tabData(index) == LIVE_TAB:
                self.workspace_tabs.removeTab(index)
        self.workspace_tabs.blockSignals(blocked)
        self._active_workspace_tab_data = "__home__"
        self._live_tab_state = None
        # Presentations are started live from All presentations.
        self.open_projects()

    def launch_live_presentation(self, folder, screens=None):
        self.show_menu_loading("Preparing live control")
        try:
            return self._launch_live_presentation(folder, screens)
        finally:
            self.hide_menu_loading()

    def _launch_live_presentation(self, folder, screens=None):
        restore_display = None
        if screens and screens[1] is not None:
            from app.sharp_display import prepare_show
            restore_display = prepare_show(self)
        window = self.new_workspace_window(live=True)
        self.loading_checkpoint()
        operator = screens[0] if screens else self.screen()
        if operator not in QApplication.screens():
            operator = self.screen()
        window.setScreen(operator)
        area = operator.availableGeometry()
        window._initial_placement_done = True
        if self.isMaximized() or self.isFullScreen():
            size = QSize(round(area.width() * .82), round(area.height() * .82))
            window.resize(size)
            position = area.center() - QPoint(size.width() // 2, size.height() // 2)
        else:
            size = self.size().boundedTo(area.size())
            window.resize(size)
            position = self.pos() + QPoint(28, 42)
        position.setX(max(area.left(), min(position.x(), area.right() - window.width() + 1)))
        position.setY(max(area.top(), min(position.y(), area.bottom() - window.height() + 1)))
        window.move(position)
        window.open_project(folder, destination="live", screens=screens)
        self.loading_checkpoint()
        if window.pages.currentWidget() is not window.live_page:
            window.close()
            if restore_display is not None:
                restore_display()
            return None
        # Set back when this show ends: its window leaves the live page or closes.
        window._display_restore = restore_display
        title = window._project_manifest(folder).get("name", Path(folder).name)
        window.setWindowTitle(str(title) + " — " + str(msg("Launch Slide")) + " — Shine Up")
        window.workspace_tabs.setTabText(window.workspace_tabs.currentIndex(),
                                         f"{msg('Launch Slide')} · {title}")
        window.showNormal()
        window.raise_()
        window.activateWindow()
        return window

    def add_live_stopwatch(self):
        number = len(self.stopwatches) + 1
        card = QFrame()
        card.setObjectName("stopwatchCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)
        heading = QHBoxLayout()
        name = localized_widget(QLabel, msg("Timer {0}", number))
        display = QLabel("00:00.0")
        display.setObjectName("clockDigits")
        display.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        heading.addWidget(name, 1)
        heading.addWidget(display)
        layout.addLayout(heading)
        controls = QHBoxLayout()
        controls.setSpacing(4)
        toggle = localized_widget(QPushButton, msg("Start"))
        lap_button = localized_widget(QPushButton, msg("Lap"))
        reset_button = localized_widget(QPushButton, msg("Reset"))
        for button in (toggle, lap_button, reset_button):
            button.setObjectName("clockControl")
            button.setFixedHeight(33)
            from app.widgets.live_keys import skin
            skin(button)
            controls.addWidget(button, 1)
        layout.addLayout(controls)
        laps = QListWidget()
        laps.setMaximumHeight(58)
        laps.setVisible(False)
        layout.addWidget(laps)
        state = {"elapsed": 0.0, "started": None, "laps": [], "display": display,
                 "toggle": toggle, "lap_button": lap_button, "reset_button": reset_button,
                 "lap_list": laps, "card": card, "name": name}
        toggle.clicked.connect(lambda _checked=False, data=state: self.toggle_live_stopwatch(data))
        lap_button.clicked.connect(lambda _checked=False, data=state: self.record_live_lap(data))
        reset_button.clicked.connect(lambda _checked=False, data=state: self.reset_live_stopwatch(data))
        lap_button.setEnabled(False)
        self.stopwatches.append(state)
        self.stopwatch_list.addWidget(card)
        return state

    def stopwatch_elapsed(self, state):
        elapsed = state["elapsed"]
        if state["started"] is not None:
            elapsed += time.monotonic() - state["started"]
        return elapsed

    def format_stopwatch(self, seconds, tenths=True):
        total_tenths = int(seconds * 10)
        minutes, remainder = divmod(total_tenths, 600)
        whole_seconds, tenth = divmod(remainder, 10)
        return f"{minutes:02}:{whole_seconds:02}.{tenth}" if tenths else f"{minutes:02}:{whole_seconds:02}"

    def toggle_live_stopwatch(self, state):
        if state["started"] is None:
            state["started"] = time.monotonic()
            set_caption(state["toggle"], "setText", msg("Pause"))
            if not self.clock_timer.isActive():
                self.clock_timer.start()
        else:
            state["elapsed"] = self.stopwatch_elapsed(state)
            state["started"] = None
            set_caption(state["toggle"], "setText", msg("Resume"))
        self.tick_session()

    def record_live_lap(self, state):
        if state["started"] is None:
            return
        stamp = self.stopwatch_elapsed(state)
        state["laps"].append(stamp)
        row = QListWidgetItem(f"{msg('Lap')} {len(state['laps'])}     {self.format_stopwatch(stamp)}")
        state["lap_list"].insertItem(0, row)
        state["lap_list"].setVisible(True)

    def reset_live_stopwatch(self, state):
        state["elapsed"] = 0.0
        state["started"] = time.monotonic() if state["started"] is not None else None
        state["laps"].clear()
        state["lap_list"].clear()
        state["lap_list"].hide()
        state["display"].setText("00:00.0")
        if not any(timer["started"] is not None for timer in self.stopwatches):
            self.clock_timer.stop()

    def start_live_session(self):
        from PySide6.QtCore import QSettings
        self.end_live_session()
        self.session_started = time.monotonic()
        self.session_wall_start = time.time()
        first = self.stopwatches[0]
        first["elapsed"] = 0.0
        first["started"] = time.monotonic()
        first["laps"].clear()
        first["lap_list"].clear()
        first["lap_list"].hide()
        set_caption(first["toggle"], "setText", msg("Pause"))
        for timer in self.stopwatches[1:]:
            timer["elapsed"] = 0.0
            timer["started"] = None
            timer["laps"].clear()
            timer["lap_list"].clear()
            timer["lap_list"].hide()
            set_caption(timer["toggle"], "setText", msg("Start"))
        self.tick_session()
        self.clock_timer.start()
        self.note_ids = {}
        if self.active_project_path:
            folder = self.active_project_path
            self.note_store = QSettings(str(folder/"operator-notes.ini"),QSettings.IniFormat)
            manifest = self._project_manifest(folder)
            self.live_page_meta = dict(zip(manifest.get("design_files",[]),manifest.get("design_pages",[])))
            self.note_ids = {name:p.get("cue_id",name) for name,p in zip(manifest.get("design_files",[]),manifest.get("design_pages",[]))}

    def end_live_session(self):
        """The presentation is over. Returns the results of its contest, or None without one."""
        results = None                              # polls stop, and the server keeps only their counts
        hub = self.__dict__.pop("_live_polls", None)
        if hub is not None:
            hub.shutdown()
            from app.widgets.contest_results import keep_results
            folder = self.active_project_path
            results = keep_results(hub, self._project_manifest(folder).get("name", folder.name) if folder else "")
        hub = self.__dict__.pop("_live_countdowns", None)
        if hub is not None:
            hub.close()
            self.countdown_strip.deleteLater()
            self.live_motion_key = None
        if "_live_captions" in self.__dict__:
            self.live_captions.stop()
        self.stop_phone_remote()
        if self.session_started is not None and self.active_project_path:
            self.record_presentation_session()
        self.close_live_playlist()
        if self.note_store:
            self.note_store.sync()
        self.note_store = self.note_key = None
        self.session_output = self.previous_output = self.prepared_path = None
        self.clock_timer.stop()
        self.session_started = None
        for timer in getattr(self, "stopwatches", []):
            if timer["started"] is not None:
                timer["elapsed"] = self.stopwatch_elapsed(timer)
                timer["started"] = None
                set_caption(timer["toggle"], "setText", msg("Resume"))
        self.stage_audio.clear()
        return results

    @staticmethod
    def presentation_history_file():
        from PySide6.QtCore import QStandardPaths
        return (Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation))
                / "ShineUp" / "presentation_history.json")

    def record_presentation_session(self):
        """Note which presentation was given, when, and for how long."""
        import json
        from PySide6.QtCore import QIODevice, QSaveFile
        path = self.presentation_history_file()
        try:
            records = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
            records.append({"project": self.active_project_path.name,
                            "started": getattr(self, "session_wall_start", time.time()),
                            "duration": max(0, round(time.monotonic() - self.session_started))})
            path.parent.mkdir(parents=True, exist_ok=True)
            output = QSaveFile(str(path))
            data = json.dumps(records, ensure_ascii=False).encode("utf-8")
            if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data) or not output.commit():
                raise OSError(output.errorString())
        except (OSError, ValueError, TypeError, AttributeError) as error:
            self.show_status(str(error), 8000)

    def show_presentation_history(self):
        import json
        try:
            path = self.presentation_history_file()
            records = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        except (OSError, ValueError):
            records = []
        lines = []
        for record in reversed(records):
            minutes, seconds = divmod(int(record.get("duration", 0)), 60)
            date = time.strftime("%d.%m.%Y %H:%M", time.localtime(record.get("started", 0)))
            lines.append(f"{record.get('project', '')}  ·  {date}  ·  {minutes:02d}:{seconds:02d}")
        dialog, layout = self.tool_dialog("Presentation history")
        entries = QListWidget()
        entries.addItems(lines or [str(msg("No presentation history yet"))])
        layout.addWidget(entries)
        dialog.resize(480, 360)
        dialog.exec()

    def tick_session(self):
        first = self.stopwatches[0]
        self.clock_summary.setText(self.format_stopwatch(self.stopwatch_elapsed(first), False))
        active = first["started"] is not None
        self.clock_switch.setText("Ⅱ" if active else "▶")
        self.clock_switch.setToolTip(str(msg("Pause" if active else "Resume")))
        for timer in self.stopwatches:
            timer["display"].setText(self.format_stopwatch(self.stopwatch_elapsed(timer)))
            running = timer["started"] is not None
            timer["lap_button"].setEnabled(running)
        if not any(timer["started"] is not None for timer in self.stopwatches):
            self.clock_timer.stop()

    def store_operator_note(self):
        if self.note_key and self.note_store:
            self.note_store.setValue(self.note_key,self.operator_note.toPlainText())
            self.note_store.sync()

    def update_operator_note(self):
        path = self.output_path
        notes = getattr(self,"live_page_meta",{}).get(path.name,{}).get("speaker_notes","") if path else ""
        if self.speaker_display.toPlainText()!=notes:
            self.speaker_display.setPlainText(notes)
        self.speaker_display.setVisible(bool(notes))
        key = self.note_ids.get(path.name,path.name) if path and self.note_store else None
        if key!=self.note_key or not key:
            self.note_key = key
            self.operator_note.blockSignals(True)
            self.operator_note.setPlainText(self.note_store.value(key,"",type=str) if key else "")
            self.operator_note.blockSignals(False)
        self.operator_note.setEnabled(key is not None)

    def update_prepared_view(self):
        if self.prepared_path not in self.slides:
            self.prepared_path = None
        if self.prepared_path:
            index = self.slides.index(self.prepared_path)
        else:
            index = self.selected_index+1
        available = 0<=index<len(self.slides)
        self.next_view.set_image(self.slides[index] if available else None)
        set_caption(self.next_slide_label,"setText",self.live_slide_name(index) if available else msg("End of presentation"))
        ready = not self.held and not self.is_black
        self.take_button.setEnabled(available and ready and self.slides[index]!=self.output_path)
        self.return_button.setEnabled(ready and self.previous_output in self.slides and self.previous_output!=self.output_path)
        self.update_operator_note()

    def take_prepared(self):
        if self.take_button.isEnabled():
            index = self.slides.index(self.prepared_path) if self.prepared_path in self.slides else self.selected_index+1
            self.navigate_live(index)

    def return_to_output(self):
        if self.return_button.isEnabled() and self.previous_output in self.slides:
            self.navigate_live(self.slides.index(self.previous_output))

    def navigate_live(self,index):
        if 0<=index<len(self.slides):
            ended = self.show_ended()
            self.prepared_path = None
            self.selected_index = index
            blocked = self.slide_list.blockSignals(True)
            self.slide_list.setCurrentRow(index)
            self.slide_list.blockSignals(blocked)
            if ended:
                self.toggle_blackout()     # the end was black by itself; another slide is seen again
            else:
                self.update_interface()

    def live_output_screen(self):
        screens = getattr(self, "_live_screens", None)
        return screens[1] if self.has_projector and screens and screens[1] in QApplication.screens() else None

    def refresh_live_screen_button(self):
        button = getattr(self, "live_screen_button", None)
        if button is None:
            return
        output = self.live_output_screen()
        target = screen_name(output) if output is not None else msg("Preview only")
        text = msg("{0}: {1}", msg("Audience screen"), target)
        set_caption(button, "setText", text)
        # The tooltip names the screen too: in a narrow window the button shows only its icon.
        set_caption(button, "setToolTip", msg("{0} — {1}", text, msg("Choose where the audience sees the slides")))
        from app.widgets.live_keys import fit_width
        fit_width(button)

    def fill_live_screen_menu(self):
        menu = self.live_screen_button.menu()
        menu.clear()
        operator, output = self.screen(), self.live_output_screen()
        for index, screen in enumerate(QApplication.screens()):
            if screen is operator:
                continue
            action = menu.addAction(screen_label(index, screen))
            action.setCheckable(True)
            action.setChecked(screen is output)
            action.triggered.connect(lambda checked=False, chosen=screen: self.set_live_output_screen(chosen))
        preview = menu.addAction(msg("Preview in Live Control"))
        preview.setCheckable(True)
        preview.setChecked(output is None)
        preview.triggered.connect(lambda checked=False: self.set_live_output_screen(None))
        menu.addSeparator()
        from app.audio_route import fill_audio_menu
        from app.widgets.menu_symbols import dress
        from app.widgets.slide_menu import add_submenu, menu_colours
        sound = add_submenu(menu, self.live_screen_button, "sound", msg("Sound output"))
        fill_audio_menu(sound)
        # The phone remote lives here, out of the way: a second screen usually has a clicker or a
        # keyboard at hand, and the single-screen show offers it in its own menu.
        self.add_caption_actions(menu)
        from app.phone_remote import phone_remote
        remote = phone_remote(self)
        if remote is not None and remote.status == "paired":
            menu.addAction(msg("Turn off the phone remote"), self.stop_phone_remote)
        else:
            menu.addAction(str(msg("Control with your phone")) + "\tPro", self.open_phone_remote)
        menu.addSeparator()
        if displays_mirrored():
            menu.addAction(msg("Extend screens"), lambda: extend_displays() or open_display_settings())
        menu.addAction(msg("Connect to a wireless display"), open_cast_panel)
        menu.addAction(msg("Display settings"), open_display_settings)
        dress(menu, menu_colours(self.live_screen_button)["ink"])      # filled after the menu dressed itself

    def set_live_output_screen(self, screen):
        """Show the audience view on `screen`, or only in Live Control's own preview (None)."""
        operator = self.screen()
        self.live_screen_offer.hide()
        self._offered_screen = None
        if screen is None or screen is operator or screen not in QApplication.screens():
            self.projector_timer.stop()
            self.projector.hide()
            self.has_projector = False
            self._live_screens = (operator, None)
        else:
            self._live_screens = (operator, screen)
            self.has_projector = True
            self.projector.setScreen(screen)
            self.projector.setGeometry(screen.geometry())
            self.projector.set_image(None)
            self.projector.showFullScreen()
            self.finish_projector_loading()
        self.refresh_live_screen_button()
        self.update_interface()

    def live_screen_removed(self, screen):
        """A cable pulled or a cast ended: never leave the audience window over the presenter's screen."""
        screens = getattr(self, "_live_screens", None)
        if self.has_projector and screens and screens[1] is screen:
            self.projector_timer.stop()
            self.projector.hide()
            self.has_projector = False
            self._live_screens = (screens[0], None)
            self.refresh_live_screen_button()
            if self.pages.currentWidget() is self.live_page:
                set_caption(self.live_screen_offer, "setText", msg("Presentation screen disconnected"))
                self.live_screen_offer.setEnabled(False)
                self.live_screen_offer.show()
                QTimer.singleShot(6000, self.live_screens_changed)
        if getattr(self, "_offered_screen", None) is screen:
            self._offered_screen = None
            self.live_screen_offer.hide()

    def live_screens_changed(self):
        """A new screen while presenting without one: offer it instead of guessing."""
        if not hasattr(self, "live_screen_offer"):
            return
        self.refresh_live_screen_button()
        if self.has_projector or self.pages.currentWidget() is not self.live_page:
            if not self.has_projector:
                self.live_screen_offer.hide()
            return
        others = [screen for screen in QApplication.screens() if screen is not self.screen()]
        if not others:
            self.live_screen_offer.hide()
            return
        self._offered_screen = others[-1]
        self.live_screen_offer.setEnabled(True)
        set_caption(self.live_screen_offer, "setText", msg("Show on {0}", screen_name(others[-1])))
        self.live_screen_offer.show()

    def accept_live_screen_offer(self):
        screen = getattr(self, "_offered_screen", None)
        if screen in QApplication.screens():
            self.set_live_output_screen(screen)
        else:
            self.live_screen_offer.hide()

    def enter_live_control(self,screens=None,restart=True):
        self.select_live_tab()
        operator,audience_screen = screens or (self.screen(),None)
        if operator not in QApplication.screens():
            operator = self.screen()
        self._live_screens = (operator,audience_screen)
        if operator in QApplication.screens() and operator!=self.screen():
            state = self.windowState()
            self.showNormal()
            self.setScreen(operator)
            area = operator.availableGeometry()
            self.move(area.topLeft())
            self.center_window()
            self.setWindowState(state)
        self.projector_timer.stop()
        self.projector.hide()
        if restart:
            self.held = self.is_black = False
            self.selected_index = 0
            self.slide_list.setCurrentRow(0)

        self._active_project_view = "live"
        self.pages.setCurrentWidget(self.live_page)
        if restart or self.session_started is None:
            self.start_live_session()


        self.update_interface()
        self.has_projector = audience_screen in QApplication.screens() and audience_screen!=operator
        if self.has_projector:
            self.projector.setScreen(audience_screen)
            self.projector.setGeometry(audience_screen.geometry())
            self.projector.set_image(None)
            self.projector.showFullScreen()
            self.finish_projector_loading()
        self.live_screen_offer.hide()
        self.refresh_live_screen_button()
        if not self.has_projector:
            self.live_screens_changed()

    def finish_projector_loading(self):
        if self.pages.currentWidget() != self.live_page:
            return

        if not self.has_projector or not self.projector.isVisible():
            return

        if self.is_black:
            self.projector.loading_scene.hide()
            self.projector.loading = False
            self.projector.set_blackout(True)
        elif self.output_path:
            self.projector.set_image(self.output_path)
            self.draw_live_motion()
        else:
            self.projector.set_image(None)

    def live_slide_name(self,index):
        path = self.slides[index]
        if re.fullmatch(r"slide-\d+-[0-9a-f]{20}\.png",path.name):
            return f"{msg('Slide')} {index+1}"
        return path.stem

    def mark_live_slide(self, index):
        previous = getattr(self, "_marked_live_row", -1)
        if previous != index and 0 <= previous < self.slide_list.count():
            self.slide_list.item(previous).setText(f"{msg('Slide')} {previous+1}")
            self.slide_list.item(previous).setData(Qt.UserRole + 1, False)
            self.slide_list.item(previous).setForeground(self.slide_list.palette().text())
        item = self.slide_list.item(index)
        if item:
            item.setData(Qt.UserRole + 1, True)
            item.setText(f"{index+1} · {msg('On air')}")
            item.setForeground(QColor("#ef7a5d"))
            self.slide_list.scrollToItem(item)
        self._marked_live_row = index

    def refresh_slide_list(self):
        self._marked_live_row = -1
        self.slide_list.blockSignals(True)
        self.slide_list.clear()

        for index, path in enumerate(self.slides):
            self.loading_checkpoint()
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                # Enough pixels for the sharpest screen, so the list stays crisp at 150 % scaling.
                ratio = max([s.devicePixelRatio() for s in QApplication.screens()] or [1.0])
                thumbnail = pixmap.scaled(
                    round(134 * ratio), round(76 * ratio),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
                thumbnail.setDevicePixelRatio(ratio)
                icon = QIcon(thumbnail)
            else:
                icon = QIcon()

            item = QListWidgetItem(
                icon, f"{msg('Slide')} {index+1}"
            )
            item.setToolTip(self.live_slide_name(index))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.slide_list.addItem(item)

        if self.slides:
            self.slide_list.setCurrentRow(
                max(0, min(self.selected_index, len(self.slides) - 1))
            )

        self.slide_list.blockSignals(False)
        set_caption(self.slide_count_label, 'setText', msg("Slides: {0}", len(self.slides)))

    def add_slides(self):
        storage_dir = self._project_slide_dir()
        files, _ = QFileDialog.getOpenFileNames(
            self, msg('Add slides'), str(Path.home()),
            msg("{0} (*.png *.jpg *.jpeg *.jfif *.webp *.bmp)", msg("Images"))
        )
        if not files:
            return
        added = 0
        for source_text in files:
            source = Path(source_text)
            if any(existing.resolve() == source.resolve() for existing in self.slides):
                continue
            destination = storage_dir / source.name
            if destination.exists():
                number = 2
                while True:
                    candidate = storage_dir / f"{source.stem}_{number}{source.suffix}"
                    if not candidate.exists():
                        destination = candidate
                        break
                    number += 1
            try:
                if source.resolve() != destination.resolve():
                    shutil.copy2(source, destination)
                self.slides.append(destination)
                added += 1
            except Exception as error:
                QMessageBox.warning(
                    self, msg('Import error'),
                    f"{source.name}\n{error}"
                )
        if added:
            if self.pages.currentWidget() is self.live_page and self.output_path in self.slides:
                self.prepared_path = self.slides[-added]
            else:
                self.selected_index = len(self.slides) - added
            self.save_active_project()
            self.refresh_slide_list()
            self.update_interface()

    # ----- presenter toolbox on the live slide ---------------------------------------------------
    @staticmethod
    def shown_slide_rect(label):
        """Where a QLabel shows its (centred, fitted) slide picture."""
        from PySide6.QtCore import QRectF
        pixmap = label.pixmap()
        area = QRectF(label.contentsRect())
        if pixmap is None or pixmap.isNull():
            return QRectF()
        size = pixmap.deviceIndependentSize()
        rect = QRectF(0, 0, size.width(), size.height())
        rect.moveCenter(area.center())
        return rect

    def show_live_output_menu(self, position):
        menu = presentation_menu(self.current_view)
        tools = getattr(self, "live_tools", None)
        opened = tools is not None and tools.is_open()
        toolbox = menu.addAction(str(msg("Close toolbox" if opened else "Open toolbox")))
        toolbox.setEnabled(bool(self.output_path) or opened)
        self.add_caption_actions(menu)
        menu.addSeparator()
        menu.addAction(str(msg("Next slide")), self.next_slide)
        menu.addAction(str(msg("Previous slide")), self.previous_slide)
        menu.addAction(str(msg("Black screen")), lambda: self.blank_screen(False))
        menu.addAction(str(msg("White screen")), lambda: self.blank_screen(True))
        chosen = menu.exec(self.current_view.mapToGlobal(position))
        if chosen is toolbox:
            self.close_live_toolbox() if opened else self.open_live_toolbox()
        menu.deleteLater()

    # ----- live captions, on the operator's picture and the audience's --------------------------------
    @property
    def live_captions(self):
        made = self.__dict__.get("_live_captions")
        if made is None:
            from app.widgets.caption_bar import ShowCaptions
            made = self._live_captions = ShowCaptions(
                self, [(view, lambda view=view: self.shown_slide_rect(view)) for view in (self.current_view, self.projector.label)])
            made.turned.connect(self.refresh_caption_button)
        return made

    def toggle_live_captions(self):
        self.live_captions.toggle()
        self.refresh_caption_button()           # the click itself checked it, also when the settings were closed

    def refresh_caption_button(self):
        on = self.live_captions.running()
        self.caption_button.setChecked(on)
        for setter in ("setToolTip", "setAccessibleName"):
            set_caption(self.caption_button, setter, msg("Turn off captions" if on else "Live captions"))

    def add_caption_actions(self, menu):
        from app.widgets.caption_window import available
        if available():
            running = self.live_captions.running()
            menu.addAction(str(msg("Turn off captions" if running else "Live captions")) + "\tC", self.live_captions.toggle)
            menu.addAction(str(msg("Caption settings")), self.live_captions.settings)

    def open_live_toolbox(self):
        from app.widgets.toolbox import PresenterTools
        tools = getattr(self, "live_tools", None)
        if tools is not None and tools.is_open():
            return tools
        view = self.current_view
        mirrors = []
        if self.has_projector:
            # The audience screen shows the same ink, laser dot and spotlight.
            label = self.projector.label
            mirrors.append((label, lambda: self.shown_slide_rect(label), lambda: self.projector.pixmap))
        self.live_tools = PresenterTools(view, lambda: self.shown_slide_rect(view), lambda: view.original, mirrors)
        return self.live_tools

    def close_live_toolbox(self):
        tools = getattr(self, "live_tools", None)
        if tools is not None and tools.is_open():
            tools.close()
        self.live_tools = None

    def show_slide_context_menu(self, position):
        item = self.slide_list.itemAt(position)
        if item is None:
            return

        self.slide_list.setCurrentItem(item)
        menu = presentation_menu(self.slide_list)
        delete_action = menu_caption(menu, 'addAction', msg('Delete slide'))

        selected_action = menu.exec(
            self.slide_list.mapToGlobal(position)
        )

        if selected_action == delete_action:
            self.remove_slide()

    def remove_slide(self):
        row = self.slide_list.currentRow()
        if row < 0 or row >= len(self.slides):
            return

        path = self.slides[row]

        if self.settings.get("confirm_before_delete",True):
            answer=QMessageBox.question(self,msg('Delete slide'),msg("Remove {0} from this presentation? The image file will be kept.", path.name),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes: return

        was_output = self.output_path == path
        self.slides.pop(row)
        self.save_active_project()

        if not self.slides:
            self.selected_index = 0
            self.output_index = -1
            self.output_path = None
            self.held = False
            self.is_black = False
            self.current_view.set_image(None)
            self.projector.set_image(None)
            self.current_view.set_blackout(False)
            self.projector.set_blackout(False)
        else:
            self.selected_index = self.slides.index(self.output_path) if self.output_path in self.slides else min(row,len(self.slides)-1)
            if was_output and not self.held and not self.is_black:
                self.output_path = None

        self.refresh_slide_list()
        self.update_interface()

    def select_slide(self, row):
        if row < 0 or row >= len(self.slides):
            return
        if self.pages.currentWidget() is self.live_page:
            self.prepared_path = self.slides[row]
            self.update_prepared_view()
        else:
            self.selected_index = row
            self.update_interface()

    def reorder_slides(self):
        selected_path = None
        output_path = self.output_path

        current_row = self.slide_list.currentRow()
        if 0 <= current_row < self.slide_list.count():
            selected_path = self.slide_list.item(current_row).data(
                Qt.ItemDataRole.UserRole
            )

        reordered = []
        for index in range(self.slide_list.count()):
            item = self.slide_list.item(index)
            reordered.append(Path(item.data(Qt.ItemDataRole.UserRole)))

        self.slides = reordered
        self.save_active_project()

        if selected_path:
            self.selected_index = next(
                (i for i, path in enumerate(self.slides)
                 if str(path) == selected_path),
                0
            )

        if output_path:
            self.output_index = next(
                (i for i, path in enumerate(self.slides)
                 if path == output_path),
                -1
            )

        if output_path in self.slides and self.pages.currentWidget() is self.live_page:
            self.selected_index = self.slides.index(output_path)
        self.refresh_slide_list()
        self.update_interface()

    def update_interface(self):
        total = len(self.slides)
        self.hold_button.setChecked(bool(total and self.held))
        self.black_button.setChecked(bool(total and self.is_black))
        self.blackout_status.setVisible(bool(total and self.is_black))
        for button,caption in ((self.hold_button,msg("Hold: active") if self.hold_button.isChecked() else msg("Hold: off")),
                               (self.black_button,msg("Blackout: active") if self.black_button.isChecked() else msg("Blackout: off"))):
            set_caption(button,"setToolTip",caption)
            set_caption(button,"setAccessibleName",caption)


        if total == 0:
            self.sync_live_music(None)
            self.sync_live_motion(None)
            self.current_view.set_image(None)
            self.next_view.set_image(None)
            set_caption(self.counter, 'setText', msg("Slide {0} / {1}", 0, 0))
            set_caption(self.output_file_label, 'setText', msg('No active output'))
            self.update_prepared_view()
            set_caption(self.slide_count_label, 'setText', msg("Slides: {0}", 0))

            self.previous_button.setEnabled(False)
            self.next_button.setEnabled(False)
            self.caption_button.setEnabled(False)
            self.hold_button.setEnabled(False)
            self.black_button.setEnabled(False)

            return

        self.selected_index = max(0, min(self.selected_index, total - 1))
        set_caption(self.counter, 'setText', 
            msg("Slide {0} / {1}", (self.output_index if self.held or self.is_black else self.selected_index) + 1, total)
        )

        set_caption(self.output_file_label, 'setText', 
            self.live_slide_name(self.output_index) if self.output_path and 0<=self.output_index<total else msg('No active output')
        )

        self.caption_button.setEnabled(True)
        self.hold_button.setEnabled(True)
        self.black_button.setEnabled(True)

        if not self.held and not self.is_black:
            self.send_to_output(self.selected_index)
        self.refresh_step_buttons()
        self.update_prepared_view()

    def refresh_step_buttons(self):
        """The last slide may still hold objects that come in "on click", or a question that goes on to its answer
        and the podium: "next" is for those, too. The same the other way round on the first slide."""
        hub, designed = self.__dict__.get("_live_polls"), getattr(self, "live_designed", False)
        renderer = self.live_renderer
        self.next_button.setEnabled(bool(self.slides) and bool(
            self.selected_index < len(self.slides) - 1 or designed and renderer.entry_click_steps()
            or hub is not None and hub.can_advance() or self.contest_ends_show()))
        self.previous_button.setEnabled(bool(self.slides) and bool(
            self.selected_index > 0 or designed and renderer.entry_step or hub is not None and hub.can_go_back()
            or self.show_ended()))

    def contest_ends_show(self):
        """The last slide is a contest's, and the contest is through: "next" ends the show with a black screen."""
        hub = self.__dict__.get("_live_polls")
        contest = hub.contest if hub is not None else None
        return bool(contest is not None and contest.item is not None and not contest.can_advance() and not self.is_black
                    and not self.held and self.slides and self.selected_index == len(self.slides) - 1)

    def show_ended(self):
        return bool(self.is_black and self.output_path and self.__dict__.get("_ended_at") == self.output_path)

    def sync_live_music(self,path):
        if self.pages.currentWidget() is not self.live_page:
            return
        if not path or not self.active_project_path:
            self.close_live_playlist()
            self.live_music.clear()
            self.live_music_bar.hide()
            return
        manifest = self._project_manifest(self.active_project_path)
        tracks = self.presentation_tracks(manifest)
        self.playlist_launcher.setVisible(bool(tracks))
        if self.live_music.key != path:
            page = next((p for filename,p in zip(manifest.get("design_files",[]),manifest.get("design_pages",[]))
                         if filename==path.name),{})
            # A slide's own music starts with its slide, as it was set up in the editor.
            self.live_music.enter(path,page.get("slide_audio"),self.active_project_path)
        if tracks and getattr(self,"playlist_window",None) is None and not getattr(self,"_playlist_dismissed",False):
            self.show_live_playlist()

    def sync_live_motion(self,path):
        if self.pages.currentWidget() is not self.live_page or self.live_motion_key==path:
            return
        self.live_motion_key = path
        self.live_designed = False       # set once this slide is drawn live (see draw_live_motion)
        renderer = self.live_renderer
        renderer.shape_animation.stop()
        renderer.motion.sync([])
        renderer.items = []
        if self.__dict__.get("_live_polls") is not None:
            self.live_polls.leave()
        if self.__dict__.get("_live_countdowns") is not None:
            self.live_countdowns.enter(None)
        if not path or not self.active_project_path:
            return
        manifest = self._project_manifest(self.active_project_path)
        page = next((p for name,p in zip(manifest.get("design_files",[]),manifest.get("design_pages",[]))
                     if name==path.name),None)
        animate = self.settings.get("animations_enabled", True)
        if not page:
            return
        # Every designed slide is drawn live, at the audience screen's own resolution: the saved
        # picture is full HD and would look soft on a 4K smart board.
        renderer.set_slide_size(page)
        try:
            self.load_motion_paths(page,self.active_project_path)
            renderer.items = self.unpack_page(page)["items"]
            renderer.background = QColor(page["background"])
        except (KeyError, TypeError, ValueError):
            renderer.items = []
            return
        renderer.background_image = page.get("background_image","")
        renderer.background_style = page.get("background_style")
        self.live_designed = True
        if any(i.get("type") == "poll" for i in renderer.items):
            renderer.live_polls = True
            self.live_polls.enter(renderer.items)
            QTimer.singleShot(0, self.draw_live_motion)
        if any(i.get("countdown") for i in renderer.items):
            self.live_countdowns.enter(str(path), renderer.items)
        renderer.clear_entry_sequence()
        if getattr(self, "_live_arrive_built", False):
            from app.entrances import entry_plan
            renderer.show_entry_step(len(entry_plan(renderer.items)[1]) - 1)
        elif not animate:
            renderer.show_entry_step(0)      # no motion, but "on click" objects still wait
        if any(motion_item(i) or i.get("model") or (animate and animated_shape(i)) for i in renderer.items):
            renderer.motion.sync(renderer.items)
            if animate and not getattr(self, "_live_arrive_built", False):
                renderer.play_shape_entrance()

    def draw_live_motion(self):
        renderer = self.live_renderer
        if self.pages.currentWidget() is self.live_page:
            self.refresh_step_buttons()        # a contest's steps come and go without a new slide
        # Every designed slide, also one with only a colour or picture behind it: the picture saved
        # with the slide is full HD and looked soft on a 4K screen.
        if (not getattr(self, "live_designed", False) or self.is_black or self.held
                or self.pages.currentWidget() is not self.live_page):
            return
        # As many pixels as the sharpest view needs: the projector's real resolution (4K on a
        # smart board). With a video or GIF on the slide that stays so as long as the computer
        # keeps up; a slow one draws them smaller.
        from app.widgets.common import real_size
        sizes = [real_size(self.current_view)] + ([real_size(self.projector)] if self.has_projector else [])
        playing = any(motion_item(i) or i.get("model") and i["model"].get("spin") for i in renderer.items)
        entering = renderer.shape_animation.state() == renderer.shape_animation.State.Running
        contest = getattr(renderer, "contest", None)
        limit = 1920 if contest is not None and contest.moving() else 2560 if entering or (playing and getattr(self, "live_draw_ms", 0) > 34) else 7680
        width = max(960, min(limit, max(s.width() for s in sizes)))
        height = max(960, min(limit, max(s.height() for s in sizes)))
        began = time.perf_counter()
        frame = QPixmap.fromImage(self.create_slide_image(width, height, renderer))
        if playing and limit > 2560:
            took = (time.perf_counter() - began) * 1000
            self.live_draw_ms = took if not getattr(self, "live_draw_ms", 0) else self.live_draw_ms * .8 + took * .2
        self.current_view.original = frame
        self.current_view.refresh()
        if self.has_projector and not self.projector.loading:
            self.projector.pixmap = frame
            self.projector.refresh()

    def send_to_output(self, index):
        if index < 0 or index >= len(self.slides):
            return

        if self.pages.currentWidget() is self.live_page:
            previous = getattr(self,"session_output",None)
            if previous in self.slides and previous!=self.slides[index]:
                self.previous_output = previous
            self.session_output = self.slides[index]
        shown = getattr(self, "output_index", index)
        self.output_index = index
        self.output_path = self.slides[index]
        tools = getattr(self, "live_tools", None)
        if tools is not None and tools.is_open():
            tools.new_slide()
        self.mark_live_slide(index)
        self.sync_live_music(self.output_path)
        self.sync_live_motion(self.output_path)
        if self.settings.get("animations_enabled",True):
            style = getattr(self,"live_page_meta",{}).get(self.output_path.name,{}).get("transition")
            from app.deck_map import file_picture
            slides = list(self.slides)
            atlas = (len(slides), shown if isinstance(shown, int) else index, index,
                     lambda i: file_picture(slides[i]))
            transition_overlay(self.current_view,style,atlas)
            transition_overlay(self.projector.label,style,atlas)
        self.current_view.set_image(self.output_path)
        self.projector.set_image(self.output_path)
        self.draw_live_motion()
        set_caption(self.output_file_label, 'setText', self.live_slide_name(index))
        self.record_recent_slide(self.output_path)

    def follow_live_link(self, view, point):
        """A click on a linked object on the live slide (presenter or audience screen)."""
        tools = getattr(self, "live_tools", None)
        if tools is not None and tools.is_open():
            return False     # the pen, laser and spotlight own the clicks
        if self.pages.currentWidget() is not self.live_page or self.is_black or not self.slides:
            return False
        renderer = self.live_renderer
        if not renderer.items or not self.active_project_path:
            return False
        from app.slide_links import linked_item_at, open_address, slide_point
        spot = slide_point(self.shown_slide_rect(view), renderer.slide_w, renderer.slide_h, point)
        contest = getattr(renderer, "contest", None)
        if contest is not None and contest.scene:      # its page covers the slide's objects
            return bool(spot) and view is self.current_view and contest.tap(*spot, board=True)
        item = linked_item_at(renderer.items, *spot) if spot else None
        if item is None:
            return False
        link, index, last = item["link"], self.selected_index, len(self.slides) - 1
        kind = link["kind"]
        if kind == "url":
            open_address(link["url"])
            return True
        if kind == "slide":
            manifest = self._project_manifest(self.active_project_path)
            name = next((file for file, page in zip(manifest.get("design_files", []), manifest.get("design_pages", []))
                         if page.get("cue_id") == link.get("cue")), None)
            target = next((n for n, path in enumerate(self.slides) if getattr(path, "name", str(path)) == name), None)
        else:
            target = {"next": index + 1, "previous": index - 1, "first": 0, "last": last}[kind]
        if target is not None and 0 <= target <= last and target != index:
            self.navigate_live(target)
        return True

    def live_contest_order(self):
        from app.contest import contest_order
        meta = getattr(self, "live_page_meta", {})
        return contest_order([meta.get(path.name, {}) for path in self.slides])

    @property
    def live_polls(self):
        hub = self.__dict__.get("_live_polls")
        if hub is None:
            from app.poll_items import PollHub
            hub = self._live_polls = PollHub(self.draw_live_motion, self, renderer=self.live_renderer,
                                             order=self.live_contest_order)
        return hub

    @property
    def live_countdowns(self):
        """The countdowns of this show, with the strip under the slide that runs them."""
        hub = self.__dict__.get("_live_countdowns")
        if hub is None:
            from app.countdown import CountdownHub
            from app.widgets.countdown_panel import CountdownStrip
            hub = self._live_countdowns = CountdownHub(self.live_renderer, self.redraw_countdown, self.countdown_over, self)
            strip = self.countdown_strip = CountdownStrip(hub)
            page = self.live_music_bar.parentWidget().layout()
            page.insertWidget(page.indexOf(self.live_music_bar), strip)
        return hub

    def redraw_countdown(self):
        self.draw_live_motion()
        self.countdown_strip.refresh()

    def countdown_over(self):
        """A countdown that ends with the next slide; not while the audience sees a black or held screen."""
        if (self.pages.currentWidget() is self.live_page and not self.is_black and not self.held
                and self.selected_index < len(self.slides) - 1 and self.output_path == self.slides[self.selected_index]):
            self.navigate_live(self.selected_index + 1)

    def next_slide(self):
        # On a poll that is still taking votes, "next" first closes the voting.
        hub = self.__dict__.get("_live_polls")
        if hub is not None and hub.advance():
            return
        if self.live_build_step(1):
            return
        if self.contest_ends_show():
            self._ended_at = self.output_path
            self.blank_white = False
            self.toggle_blackout()
            return
        self.navigate_live(self.selected_index+1)

    def previous_slide(self):
        if self.show_ended():
            self.toggle_blackout()
            return
        # On a poll closed a moment ago, "previous" opens the voting again.
        hub = self.__dict__.get("_live_polls")
        if hub is not None and hub.back():
            return
        if self.live_build_step(-1):
            return
        self._live_arrive_built = True     # the slide before comes back as it was left: complete
        try:
            self.navigate_live(self.selected_index-1)
        finally:
            self._live_arrive_built = False

    def live_build_step(self, step):
        """Objects set to come in "on click": a press brings in the next group (or takes the last
        one away going back) before the show moves to another slide."""
        renderer = self.live_renderer
        if (self.pages.currentWidget() is not self.live_page or self.is_black or self.held
                or not getattr(self, "live_designed", False) or renderer.entry_step is None
                or self.output_path != (self.slides[self.selected_index] if self.slides else None)):
            return False
        if step > 0:
            if not renderer.entry_click_steps():
                return False
            if self.settings.get("animations_enabled", True):
                renderer.play_shape_entrance(step=renderer.entry_step + 1)
            else:
                renderer.show_entry_step(renderer.entry_step + 1)
        else:
            if renderer.entry_step <= 0:
                return False
            renderer.show_entry_step(renderer.entry_step - 1)
        self.draw_live_motion()
        self.refresh_step_buttons()
        return True

    def toggle_hold(self):
        if not self.slides:
            return

        self.held = not self.held

        if not self.held and not self.is_black:
            self.send_to_output(self.selected_index)

        self.update_interface()

    def blank_screen(self, white=False):
        """Black (or white) audience screen; the same key again brings the slide back."""
        if not self.slides:
            return
        if self.is_black and bool(getattr(self, "blank_white", False)) == white:
            self.toggle_blackout()
            return
        self.blank_white = white
        if self.is_black:
            self.current_view.set_blackout(True, white)
            self.projector.set_blackout(True, white)
            self.update_interface()
            return
        self.toggle_blackout()

    # Presenter remote (see app.remote). In Live Control every action is taken; in the editor
    # the start button presents from the slide being edited.
    def remote_accepts(self, action, key=""):
        # Away from the live page the keys keep their everyday meaning (F5 already opens the
        # live control, Esc deselects in the editor).
        return self.pages.currentWidget() is self.live_page

    def remote_action(self, action):
        if self.pages.currentWidget() is not self.live_page:
            return
        if action == "next":
            self.next_slide()
        elif action == "previous":
            self.previous_slide()
        elif action in ("black", "white"):
            self.blank_screen(action == "white")
        elif action == "start":
            self.restore_output()

    # Phone remote (see app.phone_remote): it works from any page while the show runs.
    def open_phone_remote(self):
        from app.phone_remote import open_phone_remote
        open_phone_remote(self)

    def stop_phone_remote(self):
        from app.phone_remote import stop_phone_remote
        self._phone_tracks = None       # read again next time: the playlist may have been edited
        stop_phone_remote(self)

    def phone_slide_path(self):
        index = getattr(self, "selected_index", -1)
        return self.slides[index] if 0 <= index < len(self.slides) else None

    def phone_state(self):
        path = self.phone_slide_path()
        notes = getattr(self, "live_page_meta", {}).get(path.name, {}).get("speaker_notes", "") if path else ""
        ended = self.show_ended()
        mode = ("white" if getattr(self, "blank_white", False) else "black") if self.is_black and not ended else ""
        try:
            stamp = Path(path).stat().st_mtime_ns if path else 0
        except OSError:
            stamp = 0
        started = self.session_started
        return {"slide": self.selected_index + 1 if path else 0, "total": len(self.slides), "mode": mode,
                "end": ended, "notes": notes, "thumb_key": (str(path), stamp),
                "light": bool(getattr(self, "_theme_is_light", False)),
                "elapsed": time.monotonic() - started if started is not None else None}

    @property
    def phone_music(self):
        music = self.__dict__.get("_phone_music")
        if music is None:
            from app.phone_music import PhoneMusic
            music = self._phone_music = PhoneMusic(
                self.phone_tracks, self.live_playlist_panel, self.phone_slide_music,
                lambda volume: self.live_music.transport.volume.setValue(volume))
        return music

    def phone_tracks(self):
        panel = getattr(self, "playlist_window", None)
        if panel is not None:
            return panel.tracks
        # Read from the project file: kept for this presentation, as the phone asks three times a second.
        kept = self.__dict__.get("_phone_tracks")
        if kept is None or kept[0] != self.active_project_path:
            kept = self._phone_tracks = (self.active_project_path, list(self.live_playlist_tracks() or []))
        return kept[1]

    def phone_slide_music(self):
        audio = self.live_music.audio
        if audio.key is None or audio.player is None or audio.player.source().isEmpty():
            return None
        return audio, self.live_music.name.text()

    def phone_thumbnail(self):
        from PySide6.QtGui import QImage
        path = self.phone_slide_path()
        return QImage(str(path)) if path else None

    def phone_action(self, action):
        if not self.slides:
            return
        if action == "next":
            self.next_slide()
        elif action == "previous":
            self.previous_slide()
        elif action in ("black", "white"):
            self.blank_screen(action == "white")

    def toggle_blackout(self):
        if not self.slides:
            return

        self.is_black = not self.is_black
        if not self.is_black:
            self.blank_white, self._ended_at = False, None
        white = bool(getattr(self, "blank_white", False))
        self.current_view.set_blackout(self.is_black, white)
        self.projector.set_blackout(self.is_black, white)

        if not self.is_black:
            if self.held and self.output_path:
                self.current_view.set_image(self.output_path)
                self.projector.set_image(self.output_path)
            else:
                self.send_to_output(self.selected_index)

        self.update_interface()

    def restore_output(self):
        if self.pages.currentWidget() is self.create_page:
            if self.slide_canvas.transfer:
                self.slide_canvas.finish_slide_drag()
            self.slide_canvas.release_selection()
        elif self.is_black:
            self.toggle_blackout()

    def keyPressEvent(self, event):
        if event.isAutoRepeat():
            return
        # Same keys as the window shortcuts, so the Shortcuts setting governs both.
        if not self.settings.get("shortcuts_enabled", True):
            super().keyPressEvent(event)
            return

        key = event.key()

        if key == Qt.Key.Key_Right:
            self.next_slide()
        elif key == Qt.Key.Key_Left:
            self.previous_slide()
        elif key == Qt.Key.Key_B:
            self.blank_screen(False)
        elif key == Qt.Key.Key_H:
            self.toggle_hold()
        elif key == Qt.Key.Key_C and not event.modifiers() and self.pages.currentWidget() is self.live_page:
            from app.widgets.caption_window import available
            if available():
                self.live_captions.toggle()
        elif key == Qt.Key.Key_Escape:
            self.restore_output()
        elif key in (Qt.Key.Key_T, Qt.Key.Key_R, Qt.Key.Key_Plus) and self.__dict__.get("_live_countdowns"):
            hub = self.live_countdowns
            {Qt.Key.Key_T: hub.toggle, Qt.Key.Key_R: hub.restart}.get(key, hub.add)()
        else:
            super().keyPressEvent(event)
