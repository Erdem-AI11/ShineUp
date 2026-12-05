"""Live presentation control: picker, output, projector, stopwatches, slide list."""
import re
import shutil
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.core import LIVE_TAB, brand_wordmark, localized_widget, menu_caption, msg, set_caption
from app.graphics import animated_shape, motion_item, transition_overlay


class LiveMixin:
    def build_live_project_picker_page(self):
        page,root = self.library_page("Launch Slide", with_rail=True)
        title = localized_widget(QLabel,msg("Choose a presentation"))
        title.setObjectName("homeSection")
        root.addWidget(title)
        self.live_project_status = localized_widget(QLabel, "")
        self.live_project_status.setObjectName("screenStatus")
        root.addWidget(self.live_project_status)

        self.live_project_list = QListWidget()
        self.live_project_list.setObjectName("libraryRows")
        self.live_project_list.setMinimumHeight(240)
        self.live_project_list.setSpacing(4)
        self.live_project_list.itemClicked.connect(self.open_live_project_item)
        root.addWidget(self.live_project_list, 1)

        actions = QHBoxLayout()
        actions.addWidget(self.make_button(
            msg('Open selected presentation'), "primary",
            self.open_selected_project_in_live_control,
        ))
        actions.addWidget(self.make_button(
            msg('Manage all slides'), "secondary", self.open_projects
        ))
        root.addLayout(actions)
        return page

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
            item = QListWidgetItem(
                f"{manifest.get('name', folder.name)}    ·    {msg('Slides: {0}', count)}"
            )
            item.setData(Qt.ItemDataRole.UserRole, str(folder))
            item.setSizeHint(QSize(0,52))
            self.live_project_list.addItem(item)
            if active_path == folder.resolve():
                self.live_project_list.setCurrentItem(item)
        set_caption(self.live_project_status, 'setText', 
            msg("Presentations: {0}", len(folders))
            if folders else msg('No presentations yet. Create one from All Slides.')
        )

    def open_live_project_item(self,item):
        if item is None:
            return
        folder = Path(item.data(Qt.UserRole))
        name = self._project_manifest(folder).get("name",folder.name)
        dialog = QDialog(self)
        dialog.setWindowTitle(msg("Presentation screens"))
        dialog.setMinimumWidth(450)
        light = self._theme_is_light
        bg,card,ink,edge,accent = (("#f7f8f9","#ffffff","#2a2d31","#dbdde0","#704b85") if light else
                                    ("#191a1d","#24262a","#e2e8f0","#414449","#78558d"))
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
        screens = []
        def display_name(i,screen):
            size = screen.geometry().size()
            return f"{msg('Screen {0}',i+1)} · {screen.name() or msg('Display')} · {size.width()} × {size.height()}"
        def refresh_output(*_):
            previous = output.currentData()
            output.clear()
            for i,screen in enumerate(screens):
                if i!=control.currentData():
                    output.addItem(display_name(i,screen),i)
            output.addItem(msg("Preview in Live Control"),-1)
            match = output.findData(previous) if previous is not None else -1
            output.setCurrentIndex(max(0,match))
        def refresh_screens(*_):
            screens[:] = QApplication.screens()
            control.blockSignals(True)
            control.clear()
            for i,screen in enumerate(screens):
                control.addItem(display_name(i,screen),i)
            control.setCurrentIndex(screens.index(self.screen()) if self.screen() in screens else 0)
            control.blockSignals(False)
            refresh_output()
        control.currentIndexChanged.connect(refresh_output)
        refresh_screens()
        app = QApplication.instance()
        app.screenAdded.connect(refresh_screens)
        app.screenRemoved.connect(refresh_screens)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.make_button(msg("Cancel"),"secondary",dialog.reject))
        start = self.make_button(msg("Start live control"),"primary",dialog.accept)
        actions.addWidget(start)
        layout.addLayout(actions)
        try:
            if dialog.exec() and control.currentIndex()>=0:
                operator = screens[control.currentData()]
                audience = screens[output.currentData()] if output.currentData()>=0 else None
                self.open_project(folder,destination="live",screens=(operator,audience))
        finally:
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
        self.show_menu_loading("Preparing live control")
        try:
            self.refresh_live_project_list()
            self.pages.setCurrentWidget(self.live_project_picker_page)
        finally:
            self.hide_menu_loading()

    def launch_live_presentation(self, folder, screens=None):
        self.show_menu_loading("Preparing live control")
        try:
            return self._launch_live_presentation(folder, screens)
        finally:
            self.hide_menu_loading()

    def _launch_live_presentation(self, folder, screens=None):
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
            return None
        title = window._project_manifest(folder).get("name", Path(folder).name)
        window.setWindowTitle(str(title) + " — " + str(msg("Launch Slide")) + " — Shine Up")
        window.window_name.setIcon(QIcon(brand_wordmark().copy(345, 85, 685, 140)))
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
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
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
            button.setMinimumHeight(30)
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

    def tick_session(self):
        first = self.stopwatches[0]
        self.clock_summary.setText("◷   " + self.format_stopwatch(self.stopwatch_elapsed(first), False))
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
            self.prepared_path = None
            self.selected_index = index
            blocked = self.slide_list.blockSignals(True)
            self.slide_list.setCurrentRow(index)
            self.slide_list.blockSignals(blocked)
            self.update_interface()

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
            item.setForeground(QColor("#a688c4"))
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
                thumbnail = pixmap.scaled(
                    134, 76,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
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

    def show_slide_context_menu(self, position):
        item = self.slide_list.itemAt(position)
        if item is None:
            return

        self.slide_list.setCurrentItem(item)
        menu = QMenu(self.slide_list)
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

        self.previous_button.setEnabled(self.selected_index > 0)
        self.next_button.setEnabled(self.selected_index < total - 1)
        self.hold_button.setEnabled(True)
        self.black_button.setEnabled(True)

        if not self.held and not self.is_black:
            self.send_to_output(self.selected_index)
        self.update_prepared_view()

    def set_live_volume(self,value):
        self.live_volume_value.setText(f"{value}%")
        if self.live_music.player:
            self.live_music.output.setVolume(value/100)

    def sync_live_music(self,path):
        if self.pages.currentWidget() is not self.live_page:
            return
        if not path or not self.active_project_path:
            self.close_live_playlist()
            self.live_music.clear()
            self.live_music_bar.hide()
            return
        self.playlist_launcher.setVisible(bool(self.project_playlist))
        if self.live_music.key != path:
            manifest = self._project_manifest(self.active_project_path)
            page = next((p for filename,p in zip(manifest.get("design_files",[]),manifest.get("design_pages",[]))
                         if filename==path.name),{})
            track = page.get("slide_audio")
            self.live_music.enter(path,{**track,"autoplay":False} if track else None,self.active_project_path)
            self.live_music_bar.setVisible(bool(track))
            if track:
                self.live_volume.setValue(max(0,min(100,track.get("volume",70))))
        if self.project_playlist and getattr(self,"playlist_window",None) is None:
            self.show_live_playlist()

    def sync_live_motion(self,path):
        if self.pages.currentWidget() is not self.live_page or self.live_motion_key==path:
            return
        self.live_motion_key = path
        renderer = self.live_renderer
        renderer.shape_animation.stop()
        renderer.motion.sync([])
        renderer.items = []
        if not path or not self.active_project_path:
            return
        manifest = self._project_manifest(self.active_project_path)
        page = next((p for name,p in zip(manifest.get("design_files",[]),manifest.get("design_pages",[]))
                     if name==path.name),None)
        animate = self.settings.get("animations_enabled", True)
        if page and any(motion_item(i) or (animate and animated_shape(i)) for i in page["items"]):
            self.load_motion_paths(page,self.active_project_path)
            renderer.items = self.unpack_page(page)["items"]
            renderer.background = QColor(page["background"])
            renderer.background_image = page.get("background_image","")
            renderer.motion.sync(renderer.items)
            if animate:
                renderer.play_shape_entrance()

    def draw_live_motion(self):
        renderer = self.live_renderer
        if not renderer.items or self.is_black or self.held or self.pages.currentWidget() is not self.live_page:
            return
        frame = QPixmap.fromImage(self.create_slide_image(1280,720,renderer))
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
        self.output_index = index
        self.output_path = self.slides[index]
        self.mark_live_slide(index)
        self.sync_live_music(self.output_path)
        self.sync_live_motion(self.output_path)
        if self.settings.get("animations_enabled",True):
            style = getattr(self,"live_page_meta",{}).get(self.output_path.name,{}).get("transition")
            transition_overlay(self.current_view,style)
            transition_overlay(self.projector.label,style)
        self.current_view.set_image(self.output_path)
        self.projector.set_image(self.output_path)
        self.draw_live_motion()
        set_caption(self.output_file_label, 'setText', self.live_slide_name(index))
        self.record_recent_slide(self.output_path)

    def next_slide(self):
        self.navigate_live(self.selected_index+1)

    def previous_slide(self):
        self.navigate_live(self.selected_index-1)

    def toggle_hold(self):
        if not self.slides:
            return

        self.held = not self.held

        if not self.held and not self.is_black:
            self.send_to_output(self.selected_index)

        self.update_interface()

    def toggle_blackout(self):
        if not self.slides:
            return

        self.is_black = not self.is_black
        self.current_view.set_blackout(self.is_black)
        self.projector.set_blackout(self.is_black)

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
            self.toggle_blackout()
        elif key == Qt.Key.Key_H:
            self.toggle_hold()
        elif key == Qt.Key.Key_Escape:
            self.restore_output()
        else:
            super().keyPressEvent(event)
