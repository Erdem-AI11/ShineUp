"""Window chrome: build_interface, title bar events, command panel, help, loading overlay."""
import sys
import time
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QRect,
    QSize,
    QTimer,
    QVariantAnimation,
    Qt,
)
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabBar,
    QTabWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import (
    LIVE_TAB,
    localized_widget,
    menu_caption,
    msg,
    presentation_menu,
    set_caption,
)
from app.widgets.common import (
    FrostedSidebar,
    ImageView,
    StudioBackdrop,
    LiveIconButton,
    LiveSlideDelegate,
    LoadingScene,
    LogoButton,
    SlideListWidget,
    ToggleSwitch,
)
from app.widgets.media import OperatorNote, SlideMotion, SlideMusic, StageAudio, VideoTransport
from app.widgets.canvas import SlideCanvas
from app.widgets.panels import (
    LibraryFrame,
    LibraryViewport,
    PresentationSearch,
    WorkspacePages,
)
from app.widgets.tab_bar import WorkspaceTabBar


class ShellMixin:
    TITLE_HEIGHT = 32  # the window buttons and the tabs beside them; there is no other title bar

    def build_command_panel(self):
        """The logo menu: a short list on a card of glass that rises out of the logo's swelling."""
        from app.widgets.command_menu import CommandMenuPanel, MenuDivider, MenuRow
        from app.widgets.command_menu import SHADE
        panel = CommandMenuPanel()
        panel.setObjectName("commandPanel")
        panel.hide()
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(SHADE + 2, int(SHADE * .4) + 8, SHADE + 2, SHADE + 8)
        outer.setSpacing(0)

        def run(callback):
            return lambda checked=False: self.run_panel_command(callback)

        for icon, caption, shortcut, callback in (
                ("plus", "New presentation", "", lambda: self.create_project(copy_current_slides=False)),
                ("import", "Import", "Ctrl+Shift+O", self.import_presentation),
                ("play", "Start presentation", "F5", self.open_live_control)):
            row = MenuRow(icon, caption, shortcut)
            row.clicked.connect(run(callback))
            outer.addWidget(row)
        outer.addWidget(MenuDivider(0))

        self.command_scroll = self.command_body = None
        # Only what is used often and found nowhere else: the pages, the project's menu, Help and Settings
        # stand in the bar; the other tab and window commands keep their keyboard shortcuts, and asking
        # before a tab closes is in Settings.
        reopen = MenuRow("reopen", "Reopen closed tab", "Ctrl+Shift+T")
        reopen.clicked.connect(run(self.reopen_last_workspace_tab))
        outer.addWidget(reopen)

        outer.addWidget(MenuDivider(0))
        quit_row = MenuRow("power", "Quit Shine Up", "", danger=True)
        quit_row.clicked.connect(run(QApplication.quit))
        outer.addWidget(quit_row)
        self.style_command_panel(panel)
        return panel

    def style_command_panel(self, panel=None):
        from app.widgets.command_menu import command_menu_style, menu_palette
        panel = panel or self.command_panel
        colors = menu_palette(self)
        panel.setStyleSheet(command_menu_style(colors))
        panel.update()
        for child in panel.findChildren(QWidget):
            child.update()

    def command_panel_height(self):
        """Height that shows every command without scrolling."""
        panel = self.command_panel
        layout = panel.layout()
        margins = layout.contentsMargins()
        height = margins.top() + margins.bottom()
        for index in range(layout.count()):
            item = layout.itemAt(index)
            height += item.sizeHint().height()
        return height

    def run_panel_command(self, command):
        self.menu_button.setChecked(False)
        command()

    def toggle_command_panel(self, opened):
        self.command_animation.stop()
        # While open, a click elsewhere or Esc closes the menu.
        if opened:
            QApplication.instance().installEventFilter(self)
        else:
            QApplication.instance().removeEventFilter(self)
        self.menu_button.progress = 0.0
        self.menu_button.update()
        if opened:
            self.place_command_panel()
            self.command_panel.raise_()
            self.rise_command_panel()
        self.command_panel.setVisible(opened)

    def rise_command_panel(self):
        """It comes up out of the logo's swelling: a short rise and fade (none when animations are off)."""
        from PySide6.QtWidgets import QGraphicsOpacityEffect
        panel = self.command_panel
        if not self.settings.get("animations_enabled", True):
            panel.setGraphicsEffect(None)
            return
        effect = QGraphicsOpacityEffect(panel)
        effect.setOpacity(0.0)
        panel.setGraphicsEffect(effect)
        home = panel.geometry()
        motion = getattr(self, "_command_rise", None)
        if motion is None:
            motion = self._command_rise = QVariantAnimation(self)
            motion.setDuration(170)
            motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        motion.stop()
        try:
            motion.valueChanged.disconnect()
            motion.finished.disconnect()
        except (RuntimeError, TypeError):
            pass
        motion.setStartValue(0.0)
        motion.setEndValue(1.0)

        def step(value, panel=panel, home=home):
            value = float(value)
            if panel.graphicsEffect() is not None:
                panel.graphicsEffect().setOpacity(value)
            panel.move(home.x(), round(home.y() + 10 * (1 - value)))

        def done(panel=panel):
            panel.setGraphicsEffect(None)       # crisp text once it stands still
            self.place_command_panel()
        motion.valueChanged.connect(step)
        motion.finished.connect(done)
        motion.start()

    def set_command_progress(self, value):
        self.menu_button.progress = float(value)
        self.menu_button.update()
        self.place_command_panel()

    def show_status(self, message, timeout=5000):
        """A short message floating over the bottom of the window; it takes no room and goes away by itself.
        (QMainWindow's status bar would stay as an empty strip at the bottom once shown.)"""
        host = self.centralWidget()
        if host is None or not str(message or "").strip():
            return
        toast = getattr(self, "status_toast", None)
        if toast is None or toast.parent() is not host:
            toast = self.status_toast = QLabel(host)
            toast.setObjectName("statusToast")
            toast.setWordWrap(True)
            toast.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            toast.setStyleSheet("QLabel#statusToast { background: rgba(31, 33, 35, 235); color: #F3F4F4;"
                                " border: 1px solid #3D4144; border-radius: 10px; padding: 9px 16px; font-size: 10pt; }")
            self.status_toast_timer = QTimer(toast, singleShot=True, timeout=toast.hide)
        toast.setText(str(message))
        toast.ensurePolished()   # so the measurements below use the style sheet's font
        widest = max(200, min(640, host.width() - 48))
        toast.setFixedWidth(min(widest, toast.fontMetrics().horizontalAdvance(str(message)) + 44))
        lines = toast.fontMetrics().boundingRect(QRect(0, 0, toast.width() - 34, 10000),
                                                 int(Qt.TextFlag.TextWordWrap), str(message))
        toast.setFixedHeight(lines.height() + 22)   # the style sheet's padding and border
        floor = self.nav_bar.height() if self.nav_bar.isVisible() and not self.nav_bar.top else 24 - 6
        toast.move((host.width() - toast.width()) // 2, host.height() - floor - toast.height() - 6)
        toast.raise_()
        toast.show()
        self.status_toast_timer.start(max(1500, int(timeout)))

    def place_command_panel(self):
        host = self.centralWidget()
        if host is None:
            return
        # Right above the logo, as tall as its commands (scrolls if the window is short). Where the bar is
        # hidden it hangs from the menu button beside the window's own buttons instead.
        from app.widgets.command_menu import SHADE
        width, wanted = min(300 + 2 * SHADE, host.width()), self.command_panel_height()
        if self.nav_bar.isVisible() and self.nav_bar.top:
            # Hanging from the logo at the masthead's left.
            spot = self.nav_bar.logo.mapTo(host, QPoint(0, self.nav_bar.logo.height()))
            height = max(1, min(wanted, host.height() - spot.y() - 12))
            self.command_panel.setGeometry(max(0, spot.x() - SHADE - 4), spot.y() + 4, width, height)
        elif self.nav_bar.isVisible():
            floor = self.nav_bar.mapTo(host, QPoint(0, 0)).y() + 6       # its shade may lie over the swelling
            height = max(1, min(wanted, floor - 8))
            self.command_panel.setGeometry((host.width() - width) // 2, floor - height, width, height)
        else:
            right = self.corner_menu.mapTo(host, self.corner_menu.rect().bottomRight())
            height = max(1, min(wanted, host.height() - right.y() - 8))
            self.command_panel.setGeometry(max(0, right.x() - width), right.y() + 1, width, height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "nav_bar") and hasattr(self, "home_page"):
            self.sync_nav_bar()
        if getattr(self, "command_panel", None) and self.command_panel.isVisible():
            QTimer.singleShot(0, lambda: self.place_command_panel())


    def build_help_page(self):
        """The Help center: topics, search and detailed guides (text in app/help_content.py)."""
        from app.help_center import HelpCenter
        return HelpCenter(self)

    def open_about(self):
        """Who makes Shine Up, the version and the legal lines."""
        from app.about import AboutDialog
        dialog = AboutDialog(self)
        dialog.exec()
        dialog.deleteLater()

    # ----- taskbar Jump List ---------------------------------------------------------------------
    def run_jump_task(self, task):
        """A task picked from the taskbar button's menu (also when Shine Up was already open)."""
        from app.single_instance import bring_forward
        bring_forward(self)
        actions = {"new": lambda: self.create_project(copy_current_slides=False),
                   "open": self.open_projects,
                   "import": self.import_presentation,
                   "present": self.open_live_control,
                   "feedback": self.open_feedback}
        action = actions.get(task)
        if action is not None:
            QTimer.singleShot(0, action)

    def open_jump_project(self, folder):
        from app.single_instance import bring_forward
        bring_forward(self)
        folder = Path(folder)
        if (folder / "project.json").is_file():
            QTimer.singleShot(0, lambda: self.open_home_project(folder))
        else:
            QMessageBox.information(self, msg("Recent presentations"),
                                    msg("This presentation is no longer there. It may have been moved or deleted."))
            self.refresh_jump_list()

    def refresh_jump_list(self):
        """Rewrite the taskbar menu: tasks and the presentations opened last (only in the real app)."""
        if not QApplication.instance().property("shineJumpList"):
            return
        from PySide6.QtCore import QStandardPaths
        from app.jump_list import update_jump_list
        recent = []
        for name in list(getattr(self, "pinned_projects", [])) + list(getattr(self, "home_recent", [])):
            folder = self.projects_dir / name
            if (folder / "project.json").is_file() and all(f != str(folder) for _, f in recent):
                recent.append((folder.name, str(folder)))
        icons = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "jumplist"
        update_jump_list(recent, lambda text: str(msg(text)), icons)

    def open_feedback(self):
        """Rate Shine Up and leave a comment; it lands with the website's feedback."""
        from app.feedback import FeedbackDialog
        dialog = FeedbackDialog(self, self.settings.get("language", "tr"))
        dialog.exec()
        dialog.deleteLater()

    def open_help(self):
        if self.pages.currentWidget() is not self.help_page:
            self.help_origin = self.pages.currentWidget()
            self.pages.setCurrentWidget(self.help_page)

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == "win32" and not self.isFullScreen():
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            hwnd = wintypes.HWND(int(self.winId()))
            style = user32.GetWindowLongW(hwnd, -16)
            resize_flags = 0x00040000 | 0x00010000  # WS_THICKFRAME | WS_MAXIMIZEBOX
            if style & resize_flags != resize_flags:
                user32.SetWindowLongW(hwnd, -16, style | resize_flags)
                user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0037)
        if not getattr(self, "_initial_placement_done", False):
            self._initial_placement_done = True
            QTimer.singleShot(0, self.center_window)

    def center_window(self):
        if self.isMaximized() or self.isFullScreen():
            return
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        frame_extra = self.frameGeometry().size() - self.size()
        usable = area.size() - frame_extra
        if self.minimumSizeHint().width() > usable.width() or self.minimumSizeHint().height() > usable.height():
            self.showMaximized()
            return
        self.resize(self.size().boundedTo(usable))
        frame = self.frameGeometry()
        frame.moveCenter(area.center())
        self.move(frame.topLeft())

    def restore_window_size(self):
        self.showNormal()
        self.resize(1450, 850)
        self.center_window()

    def minimize_window(self):
        from app.widgets.window_edge import minimize
        minimize(self)

    def toggle_maximized(self):
        if self.isFullScreen():
            self.toggle_window_fullscreen()
        elif self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and getattr(self, "window_controls", []):
            restore = self.isMaximized() or self.isFullScreen()
            button = self.window_controls[1]
            button.setText(chr(0xe923 if restore else 0xe922))
            label = msg("Restore window" if restore else "Maximize")
            set_caption(button, "setToolTip", label)
            set_caption(button, "setAccessibleName", label)

    def is_title_background(self, point):
        """Empty places along the window's top (the tab row, the home page's first line), where a drag
        moves the window."""
        target = self.childAt(point)
        if target is None:
            return point.y() < self.TITLE_HEIGHT
        if target is self.home_bar:
            return True
        if target is self.nav_bar and self.nav_bar.top:
            spot = self.nav_bar.mapFrom(self, point)
            return not (getattr(self.nav_bar, "show_mark", False) and self.nav_bar.wordmark_rect().contains(spot))
        if target is self.workspace_tabs:
            return self.workspace_tabs.tabAt(self.workspace_tabs.mapFrom(self, point)) < 0
        top = self.tab_strip.height() if self.tab_strip.isVisible() else self.TITLE_HEIGHT
        chrome = getattr(self, "editor_chrome", None)
        line = (chrome["host"], chrome["centre"], chrome["right"]) if chrome else ()
        return point.y() <= top and target in (self.tab_strip, self.centralWidget(), self.library_frame, *line)

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and hasattr(self, "home_bar"):
            import ctypes
            from ctypes import wintypes
            from app.widgets.window_edge import frame_message
            packet = wintypes.MSG.from_address(int(message))
            if frame_message(packet):
                return True, 0
            if packet.message == 0x0084:  # WM_NCHITTEST, physical screen coordinates.
                x = ctypes.c_short(packet.lParam & 0xffff).value
                y = ctypes.c_short((packet.lParam >> 16) & 0xffff).value
                pt = wintypes.POINT(x, y)
                if ctypes.windll.user32.ScreenToClient(wintypes.HWND(packet.hWnd), ctypes.byref(pt)):
                    scale = self.devicePixelRatioF()
                    point = QPoint(round(pt.x / scale), round(pt.y / scale))
                    if self.rect().contains(point):
                        # These are Qt-painted buttons inside a custom title
                        # bar, not native Windows caption buttons. Returning
                        # HTMAXBUTTON here intercepts their mouse clicks.
                        if not self.isMaximized() and not self.isFullScreen():
                            col = -1 if point.x() < 5 else int(point.x() >= self.width()-5)
                            row = -1 if point.y() < 5 else int(point.y() >= self.height()-5)
                            hits = {(-1,-1):13,(0,-1):12,(1,-1):14,(-1,0):10,
                                    (1,0):11,(-1,1):16,(0,1):15,(1,1):17}
                            if (col,row) in hits:
                                return True, hits[col,row]
                        if not self.isFullScreen() and self.is_title_background(point):
                            # Maximized drags restore explicitly before handing the move to Windows.
                            return True, 2  # HTCAPTION
        return super().nativeEvent(event_type, message)

    def closeEvent(self, event):
        from app.contest import may_end
        if not may_end(self, self.__dict__.get("_live_polls")):
            event.ignore()
            return
        # During an update install, the backups written by prepare_update_install must survive.
        if not QApplication.instance().property("shineup_installing"):
            self._save_active_project_tab_state()
            tabs = self.workspace_tabs
            dirty = [tabs.tabData(i) for i in range(1, tabs.count())
                     if tabs.tabData(i) != LIVE_TAB and self._tab_is_dirty(tabs.tabData(i))]
            if dirty:
                choice = self.ask_save_changes(dirty)
                if choice is None or (choice and not self.save_workspace_tabs(dirty)):
                    event.ignore()
                    return
            self.recovery_timer.stop()
            for key in list(self.recovery_paths):
                self.discard_recovery_copy(key)
        self.projector_timer.stop()
        self.projector.close()
        from app.sharp_display import restore_display
        restore_display(self)
        results = self.end_live_session()
        self.live_music.clear()
        if results and not QApplication.instance().isSavingSession():
            from app.widgets.contest_results import show_results
            show_results(self, results)
        super().closeEvent(event)

    def toggle_window_fullscreen(self):
        if self.isFullScreen():
            if getattr(self, "_maximized_before_fullscreen", False):
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self._maximized_before_fullscreen = self.isMaximized()
            self.showFullScreen()

    def build_interface(self, startup_progress=None):
        self._tab_switching = False
        self._project_tab_states = {}
        self._scratch_tab_states = {}
        self._scratch_tab_counter = 0
        self._named_drafts = set()
        self._user_named_drafts = set()
        self._draft_numbers = {}
        self._tab_rename = None
        # Tab key -> content signature at the last save/open; None means never saved.
        self.saved_signatures = {}
        self._closed_project_tabs = []
        self._live_tab_state = None
        self._live_screens = None
        self._active_project_view = "create"
        self.workspace_tabs = WorkspaceTabBar()
        self.workspace_tabs.setObjectName("workspaceTabs")
        self.workspace_tabs.setDocumentMode(True)
        self.workspace_tabs.setDrawBase(False)
        self.workspace_tabs.setTabsClosable(True)
        self.workspace_tabs.setAutoHide(not self.workspace_tabs.flat)     # the home tab always shows in Shine Up's row
        self.workspace_tabs.setExpanding(False)
        self.workspace_tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.home_tab_index = self.workspace_tabs.addTab(msg('Home'))
        self.workspace_tabs.setTabData(self.home_tab_index, "__home__")
        self._active_workspace_tab_data = "__home__"
        self.workspace_tabs.setTabButton(
            self.home_tab_index, QTabBar.ButtonPosition.RightSide, None
        )
        self.workspace_tabs.setTabVisible(0, self.workspace_tabs.flat)     # Shine Up's tabs: home is the first, pinned
        self.workspace_tabs.tabBarClicked.connect(lambda _index: self.finish_tab_rename())
        self.workspace_tabs.tabCloseRequested.connect(self.close_workspace_tab)
        self.workspace_tabs.detachRequested.connect(self.detach_workspace_tab)
        self.workspace_tabs.renameRequested.connect(self.rename_workspace_tab)
        self.workspace_tabs.tabMoved.connect(self.keep_home_tab_first)

        self.menu_button = LogoButton()
        set_caption(self.menu_button, 'setAccessibleName', msg('Shine Up menu'))
        set_caption(self.menu_button, 'setToolTip', msg('Shine Up menu'))
        self.command_panel = self.build_command_panel()
        self.command_animation = QVariantAnimation(self)
        self.command_animation.setDuration(350)
        self.command_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.command_animation.valueChanged.connect(self.set_command_progress)
        self.command_animation.finished.connect(
            lambda: self.command_panel.setVisible(self.menu_button.isChecked()))
        self.menu_button.toggled.connect(self.toggle_command_panel)

        self.editor_menu_actions = []
        def build_menu(entries):
            menu = presentation_menu(self)
            for label, callback, editor_only in entries:
                action = menu_caption(menu, "addAction", msg(label))
                action.triggered.connect(lambda checked=False, fn=callback: fn())
                if editor_only:
                    self.editor_menu_actions.append(action)
            return menu

        # The bar below opens these two; the other two stand over the slide in the editor.
        self.project_menu = build_menu([
            ("Import presentation", self.import_presentation, False),
            ("Recover draft", self.recover_drafts, False),
            ("Presentation history", self.show_presentation_history, False),
            ("New presentation", lambda: self.create_project(copy_current_slides=False), False),
            ("Open presentation", self.open_projects, False),
            ("Presentation music", self.edit_playlist, True),
            ("Save project", self.save_design_project, True),
            ("Export to PowerPoint", lambda: self.export_presentation(False), True),
            ("Export to Google Slides", lambda: self.export_presentation(True), True),
            ("Export to PDF", self.export_pdf, True),
            ("Export video (MP4)", self.export_video, True),
            ("This slide as image (PNG)", self.export_slide, True),
        ])
        self.slide_menu = build_menu([
            ("Add answer choices", self.add_answer_choices, True),
            ("Add question", self.add_question, True),
            ("Slide music", self.edit_slide_music, True),
            ("Slide settings", self.slide_options, True),
            ("Presentation theme", self.choose_deck_palette, True),
            ("Slide size", self.choose_slide_size, True),
            ("New slide", self.insert_design_page, True),
            ("Duplicate", lambda: self.duplicate_design_page(self.design_index), True),
            ("Preview", self.preview_design, True),
            *((title, action, True) for title, action in self.deck_tool_entries()
              if title and title != "Import presentation"),
        ])
        self.view_menu = build_menu([
            ("Home", self.open_workspace_home, False),
            ("All presentations", self.open_projects, False),
            ("Toggle full screen", self.toggle_window_fullscreen, False),
        ])
        self.bar_shown_action = menu_caption(self.view_menu, "addAction", msg("Show or hide the menu below"))
        self.bar_shown_action.setCheckable(True)
        self.bar_shown_action.setChecked(True)
        self.bar_shown_action.toggled.connect(self.sync_nav_bar)
        self.help_menu = build_menu([("Help", self.open_help, False),
                                     ("Send feedback", self.open_feedback, False),
                                     ("Check for updates", lambda: self.updater.check(), False),
                                     ("About Shine Up", self.open_about, False)])
        self.header_search = PresentationSearch()      # the home page puts it in its first line
        self.header_search.setMaximumWidth(480)
        self.header_search.field.setStyleSheet('QLineEdit {background:transparent;border:0;padding:0;font-family:"Segoe UI Variable","Segoe UI";font-size:13px;color:#e6e8eb;} QLineEdit[sparkleLightTheme="true"] {color:#30343a;}')
        self.export_button = self.make_button(msg("Export"), "studioExport", lambda: self.show_export_menu())
        self.project_save_button = self.make_button(msg("Save project"), "studioSave", self.save_design_project)
        for button in (self.project_save_button, self.export_button):
            button.setFixedHeight(32)
            button.setMinimumHeight(32)
            button.setIconSize(QSize(16, 16))
        self.save_feedback_timer = QTimer(self)
        self.save_feedback_timer.setSingleShot(True)
        self.save_feedback_timer.timeout.connect(lambda: self.style_header_actions())
        self.style_header_actions(False)
        # No title bar: the window's own buttons stand by themselves in its top right corner.
        corner = self.window_corner = QWidget()
        corner.setObjectName("windowCorner")
        corner.setStyleSheet("""
            QWidget#windowCorner {background:transparent;border:0;}
            QToolButton {border:0;border-radius:0;background:transparent;color:#d9dce1;font-family:"Segoe MDL2 Assets";font-size:11px;}
            QWidget#windowCorner[sparkleLightTheme="true"] QToolButton {color:#353940;}
            QToolButton:hover {background:rgba(128,128,128,55);}
            QToolButton#windowClose:hover,QWidget#windowCorner[sparkleLightTheme="true"] QToolButton#windowClose:hover {background:#c42b1c;color:white;}
            QToolButton#windowClose:pressed,QWidget#windowCorner[sparkleLightTheme="true"] QToolButton#windowClose:pressed {background:#b0261a;color:white;}
        """)
        corner_row = QHBoxLayout(corner)
        corner_row.setContentsMargins(0, 0, 0, 0)
        corner_row.setSpacing(0)
        # The logo menu, where the bar that carries the logo is not shown (a live window, or hidden in View).
        self.corner_menu = QToolButton(corner)
        self.corner_menu.setObjectName("windowControl")
        self.corner_menu.setFixedSize(46, self.TITLE_HEIGHT)
        self.corner_menu.setText(chr(0xe700))
        set_caption(self.corner_menu, "setToolTip", msg("Shine Up menu"))
        set_caption(self.corner_menu, "setAccessibleName", msg("Shine Up menu"))
        self.corner_menu.clicked.connect(self.menu_button.toggle)
        corner_row.addWidget(self.corner_menu)
        self.window_controls = []
        if sys.platform == "win32":
            for caption, glyph, callback in (
                ("Minimize", 0xe921, self.minimize_window),
                ("Maximize", 0xe922, self.toggle_maximized),
                ("Close", 0xe8bb, self.close),
            ):
                button = QToolButton(corner)
                button.setObjectName("windowClose" if caption == "Close" else "windowControl")
                button.setFixedSize(46, self.TITLE_HEIGHT)
                button.setText(chr(glyph))
                set_caption(button, "setToolTip", msg(caption))
                set_caption(button, "setAccessibleName", msg(caption))
                button.clicked.connect(callback)
                self.window_controls.append(button)
                corner_row.addWidget(button)

        self.workspace_tabs.installEventFilter(self)
        from app.widgets.common import ShellGround
        shell = ShellGround()
        shell.setObjectName("workspaceShell")
        shell.setStyleSheet('QWidget#workspaceShell {background:#060607;} QWidget#workspaceShell[sparkleLightTheme="true"] {background:#eef0f2;}')
        shell_layout = self.shell_layout = QGridLayout(shell)
        shell_layout.setRowStretch(1, 1)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        self.tab_strip = QWidget(shell)
        self.tab_strip.setObjectName("documentTabStrip")
        self.tab_strip.setStyleSheet("""
            QWidget#documentTabStrip {background:#060607;border:0;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] {background:#eef0f2;}
            QTabBar#workspaceTabs {background:transparent;border:0;}
            /* The pills themselves are drawn by the tab bar; these are the arrows when there are too many. */
            QTabBar#workspaceTabs QToolButton {background:#060607;border:0;color:#d9dce1;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QTabBar QToolButton {background:#eef0f2;color:#353940;}
        """)
        from app.identity import look, masthead
        if masthead():
            # The title row: the tabs on a row a step darker than the masthead their open one joins.
            day, night = look(True), look(False)
            shell.setStyleSheet(f'QWidget#workspaceShell {{background:{night["paper"]};}} '
                                f'QWidget#workspaceShell[sparkleLightTheme="true"] {{background:{day["paper"]};}}')
            self.tab_strip.setStyleSheet(f"""
                QWidget#documentTabStrip {{background:{night["strip"]};border:0;}}
                QWidget#documentTabStrip[sparkleLightTheme="true"] {{background:{day["strip"]};}}
                QTabBar#workspaceTabs {{background:transparent;border:0;}}
                QTabBar#workspaceTabs QToolButton {{background:{night["strip"]};border:0;color:{night["ink"]};}}
                QWidget#documentTabStrip[sparkleLightTheme="true"] QTabBar QToolButton {{background:{day["strip"]};color:{day["ink"]};}}
            """)
            self.workspace_tabs.newRequested.connect(lambda: self.start_blank_slide())
        self.tab_strip.setFixedHeight(WorkspaceTabBar.HEIGHT)
        tab_row = self.tab_row = QHBoxLayout(self.tab_strip)
        tab_row.setContentsMargins(8, 0, 8, 0)
        tab_row.addWidget(self.workspace_tabs, 1)
        self.workspace_tabs.setUsesScrollButtons(True)
        self.workspace_tabs.countChanged.connect(lambda: self.sync_nav_bar())
        shell_layout.addWidget(self.tab_strip, 0, 0)
        self.command_panel.setParent(shell)
        self.pages = WorkspacePages()
        self.pages.currentChanged.connect(lambda _: self.pages.updateGeometry())
        page_scroll = self.library_viewport = LibraryViewport()
        page_scroll.setFrameShape(QFrame.NoFrame)
        page_scroll.setWidgetResizable(True)
        page_scroll.setWidget(self.pages)
        # The rounded edge is painted by the frame's outline (see LibraryFrame), so it comes out smooth.
        self.library_frame = LibraryFrame(shell)
        self.library_frame.setObjectName("libraryOutline")
        self.library_frame.setStyleSheet("QFrame#libraryOutline {background:transparent;border:0;}")
        self.library_inset = QVBoxLayout(self.library_frame)
        self.library_inset.addWidget(page_scroll)
        page_scroll.installEventFilter(self)
        shell_layout.addWidget(self.library_frame, 1, 0)
        # The way to every page, under all of them, the slide editor included (a live window has none).
        self.nav_bar = self.build_nav_bar()
        self.build_account_button()      # beside the bell, which NotificationLayer puts before it
        self.nav_bar.add_left(("Help", "help", self.help_menu))
        if self.nav_bar.top:
            # The masthead: under the tabs, over every page; the foot of the window is the page's own.
            shell_layout.setRowStretch(1, 0)
            shell_layout.setRowStretch(2, 1)
            shell_layout.removeWidget(self.library_frame)
            shell_layout.addWidget(self.nav_bar, 1, 0)
            shell_layout.addWidget(self.library_frame, 2, 0)
            self.nav_bar.set_search(self.header_search)
        else:
            shell_layout.addWidget(self.nav_bar, 2, 0)
        # Outside the editor the open presentations stand over the bar instead of in the top line.
        from app.widgets.open_dock import OpenDock
        self.open_dock = OpenDock(self, shell)
        # Windows' sound outputs are opened with the window: first opened later, in the middle of a show, they
        # could crash the program as it closes.
        from app.audio_route import route
        route().media_devices()
        route().default_name()
        self.window_corner.setParent(shell)
        self.setCentralWidget(shell)

        self.home_page = self.build_home_page()
        self.pages.addWidget(self.home_page)
        if startup_progress:
            startup_progress(2)
        self.projects_page = self.build_projects_page()
        self.pages.addWidget(self.projects_page)
        self.bin_page = self.build_bin_page()
        self.pages.addWidget(self.bin_page)
        self.live_project_picker_page = self.build_live_project_picker_page()
        self.pages.addWidget(self.live_project_picker_page)
        self.media_page = self.build_media_page()
        self.pages.addWidget(self.media_page)
        self.settings_page = self.build_settings_page()
        self.pages.addWidget(self.settings_page)
        self.help_page = self.build_help_page()
        self.pages.addWidget(self.help_page)
        self.create_hub_page = self.build_create_hub_page()
        self.pages.addWidget(self.create_hub_page)
        # The market's place in the bar now holds Shine Up Pro (its code stays for when it opens).
        self.pro_page = self.build_pro_page()
        self.pages.addWidget(self.pro_page)

        self.create_page = self.build_create_slide_page()
        self.create_page.nav_name = ""
        self.pages.addWidget(self.create_page)
        if startup_progress:
            startup_progress(3)
        for widget in [self.create_page, *self.create_page.findChildren(QWidget)]:
            widget.installEventFilter(self)

        # The live desk stands on the editor's ground (the city), its parts on panes of frosted glass.
        central = StudioBackdrop()
        central.setObjectName("liveDesk")
        self.live_page = central
        central.nav_name = "Launch Slide"
        self.pages.addWidget(central)
        self.pages.setCurrentWidget(self.home_page)
        self.sync_nav_bar()
        self.workspace_tabs.currentChanged.connect(self.on_workspace_tab_changed)

        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(14)
        self.live_root = root

        # TOP BAR
        header = QFrame()
        header.setObjectName("header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 2, 0, 6)
        self.live_header_layout = header_layout

        self.hold_button = LiveIconButton("hold",msg("Hold: off"),self.toggle_hold)
        self.black_button = LiveIconButton("blackout",msg("Blackout: off"),self.toggle_blackout)

        self.caption_button = LiveIconButton("captions",msg("Live captions"),lambda: self.toggle_live_captions())

        from app.widgets.live_keys import skin
        self.clock_summary = QPushButton()
        self.clock_summary.setObjectName("clockSummary")
        self.clock_summary.setFixedSize(132,37)
        digits = QFont("Segoe UI")
        digits.setPixelSize(17)
        digits.setWeight(QFont.Weight.DemiBold)
        skin(self.clock_summary, font=digits)
        set_caption(self.clock_summary,"setToolTip",msg("Timers"))
        header_layout.addWidget(self.clock_summary)
        self.clock_switch = QToolButton()
        self.clock_switch.setFixedSize(37,37)
        skin(self.clock_switch)
        self.clock_switch.clicked.connect(lambda: self.toggle_live_stopwatch(self.stopwatches[0]))
        header_layout.addWidget(self.clock_switch)
        header_layout.addStretch()
        self.blackout_status = localized_widget(QLabel, msg("Blackout: active"))
        self.blackout_status.hide()
        header_layout.addWidget(self.blackout_status)
        from app.widgets.caption_window import available
        header_layout.addWidget(self.caption_button)
        if not available():
            self.caption_button.hide()
        header_layout.addWidget(self.hold_button)
        header_layout.addWidget(self.black_button)
        self.playlist_launcher = QToolButton()
        self.playlist_launcher.setObjectName("playlistLauncher")
        self.playlist_launcher.setText("♫")
        self.playlist_launcher.setFixedSize(37,37)
        skin(self.playlist_launcher)
        set_caption(self.playlist_launcher,"setToolTip",msg("Presentation music"))
        self.playlist_launcher.clicked.connect(self.show_live_playlist)
        self.playlist_launcher.hide()
        header_layout.addWidget(self.playlist_launcher)
        # Where the audience sees the slides; can change during the talk (a TV connected late, a cable pulled).
        self.live_screen_offer = QPushButton()
        self.live_screen_offer.setObjectName("primary")
        self.live_screen_offer.setMinimumHeight(37)
        skin(self.live_screen_offer, main=True)
        self.live_screen_offer.clicked.connect(self.accept_live_screen_offer)
        self.live_screen_offer.hide()
        header_layout.addWidget(self.live_screen_offer)
        self.live_screen_button = QToolButton()
        self.live_screen_button.setObjectName("liveScreenButton")
        self.live_screen_button.setProperty("uiIcon", "screens")
        self.live_screen_button.setIconSize(QSize(18,18))
        self.live_screen_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.live_screen_button.setFixedHeight(37)
        self.live_screen_button.setProperty("tintIcon", True)
        self.live_screen_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        screen_menu = presentation_menu(self.live_screen_button)
        screen_menu.aboutToShow.connect(self.fill_live_screen_menu)
        self.live_screen_button.setMenu(screen_menu)
        skin(self.live_screen_button)
        header_layout.setSpacing(8)
        header_layout.addWidget(self.live_screen_button)
        root.addWidget(header)

        # MAIN WORKSPACE
        workspace = self.live_workspace = QHBoxLayout()
        workspace.setSpacing(14)

        # LEFT: SLIDE LIBRARY
        sidebar = self.live_shelf = FrostedSidebar()
        sidebar.setObjectName("slideShelf")
        deck_column = QVBoxLayout()
        deck_column.setSpacing(8)

        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 16, 14, 14)
        side_layout.setSpacing(10)

        library_title = localized_widget(QLabel, msg('All slides'))
        library_title.setObjectName("sectionTitle")

        queue_heading = QHBoxLayout()
        queue_heading.addWidget(library_title)
        queue_heading.addStretch()

        self.slide_count_label = localized_widget(QLabel, msg("Slides: {0}", 0))
        self.slide_count_label.setObjectName("mutedText")
        queue_heading.addWidget(self.slide_count_label)
        side_layout.addLayout(queue_heading)

        self.slide_list = SlideListWidget()
        self.slide_list.setItemDelegate(LiveSlideDelegate(self.slide_list))
        self.slide_list.setViewMode(QListWidget.IconMode)
        self.slide_list.setMovement(QListWidget.Snap)
        self.slide_list.setResizeMode(QListWidget.Adjust)
        self.slide_list.setWrapping(False)
        self.slide_list.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.slide_list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.slide_list.setGridSize(QSize(150, 112))
        self.slide_list.setIconSize(QSize(134, 76))
        self.slide_list.setMinimumHeight(112)
        self.slide_list.setSpacing(5)
        self.slide_list.setObjectName("liveQueue")

        self.slide_list.currentRowChanged.connect(self.select_slide)
        self.slide_list.itemClicked.connect(lambda item: self.navigate_live(self.slide_list.row(item)))
        self.slide_list.orderChanged.connect(self.reorder_slides)
        self.slide_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.slide_list.customContextMenuRequested.connect(
            self.show_slide_context_menu
        )

        side_layout.addWidget(self.slide_list, 1)

        self.add_button = self.make_button(
            msg('Add slides'), "secondary", self.add_slides
        )
        self.add_button.setMinimumHeight(0)
        self.add_button.setFixedHeight(33)
        self.add_button.setMinimumWidth(104)
        skin(self.add_button)
        queue_heading.addSpacing(10)
        queue_heading.addWidget(self.add_button)

        # CENTER: PROGRAM OUTPUT
        program_panel = FrostedSidebar()
        program_panel.setObjectName("panel")

        program_layout = self.live_program_layout = QVBoxLayout(program_panel)
        program_layout.setContentsMargins(16, 16, 16, 16)
        program_layout.setSpacing(12)

        program_header = QHBoxLayout()

        program_title_box = QVBoxLayout()
        program_title_box.setSpacing(2)

        program_title = localized_widget(QLabel, msg('Live output'))
        program_title.setObjectName("sectionTitle")

        program_title_box.addWidget(program_title)
        program_header.addLayout(program_title_box)
        program_header.addStretch()

        program_layout.addLayout(program_header)

        self.current_view = ImageView(msg('No slide selected'))
        self.current_view.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        # Right-click the live slide: the presenter toolbox (pen, laser, spotlight...) and more.
        self.current_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.current_view.customContextMenuRequested.connect(self.show_live_output_menu)
        # A click on a linked object on the live slide follows the link.
        from app.slide_links import LinkClicks
        self.live_link_clicks = LinkClicks(self.follow_live_link, self)
        self.live_link_clicks.watch(self.current_view)
        program_layout.addWidget(self.current_view, 1)

        navigation = QHBoxLayout()
        navigation.setSpacing(10)
        navigation.addStretch()
        self.previous_button = LiveIconButton("previous",msg("Previous"),self.previous_slide)
        self.next_button = LiveIconButton("next",msg("Next >"),self.next_slide)
        navigation.addWidget(self.previous_button)
        navigation.addWidget(self.next_button)
        navigation.addStretch()
        program_layout.addLayout(navigation)



        self.counter = localized_widget(QLabel, msg("Slide {0} / {1}", 0, 0))
        self.counter.setObjectName("counterLabel")

        self.output_file_label = localized_widget(QLabel, msg('No active output'))
        self.output_file_label.setObjectName("mutedText")
        self.output_file_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        navigation.insertWidget(2, self.counter)


        self.output_file_label.hide()


        deck_column.addWidget(program_panel, 1)
        sidebar.setFixedHeight(194)
        deck_column.addWidget(sidebar)
        workspace.addLayout(deck_column, 1)

        # RIGHT: NEXT SLIDE
        next_panel = self.live_next_panel = FrostedSidebar()
        next_panel.setObjectName("panel")
        next_panel.setFixedWidth(300)

        next_layout = self.live_next_layout = QVBoxLayout(next_panel)
        next_layout.setContentsMargins(14, 16, 14, 14)
        next_layout.setSpacing(12)

        next_title = localized_widget(QLabel, msg('Next up'))
        next_title.setObjectName("sectionTitle")

        next_layout.addWidget(next_title)
        self.live_titles = (program_title, next_title)

        self.next_view = ImageView(msg('End of presentation'))
        self.next_view.setFixedHeight(112)
        self.next_view.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        next_layout.addWidget(self.next_view)

        self.next_slide_label = localized_widget(QLabel, msg('No upcoming slide'))
        self.next_slide_label.setObjectName("nextSlideName")
        self.next_slide_label.setWordWrap(True)
        next_layout.addWidget(self.next_slide_label)
        self.prepared_path = self.previous_output = None
        self.take_button = self.make_button(msg("Take to air"),"primary",self.take_prepared)
        self.take_button.setMinimumHeight(0)
        self.take_button.setFixedHeight(41)
        skin(self.take_button, main=True)
        next_layout.addWidget(self.take_button)
        self.return_button = self.make_button(msg("Last shown slide"),"secondary",self.return_to_output)
        self.return_button.setMinimumHeight(0)
        self.return_button.setFixedHeight(37)
        skin(self.return_button)
        next_layout.addWidget(self.return_button)
        utilities = self.live_utilities = QTabWidget()
        utilities.setDocumentMode(True)
        # Every tab shows whole: they share the row evenly, no scroll arrows.
        utilities.tabBar().setUsesScrollButtons(False)
        utilities.tabBar().setExpanding(True)
        utilities.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        utilities.tabBar().setDrawBase(False)
        timers_page = QWidget()
        notes_page = QWidget()
        timers_layout = QVBoxLayout(timers_page)
        notes_layout = QVBoxLayout(notes_page)
        for column in (timers_layout, notes_layout):
            column.setContentsMargins(0, 8, 0, 0)
        utilities.addTab(timers_page, msg("Timers"))
        utilities.addTab(notes_page, msg("Operator note"))
        self.clock_summary.clicked.connect(lambda: utilities.setCurrentWidget(timers_page))
        utilities.setFixedHeight(230)
        next_layout.addWidget(utilities)
        next_layout.addStretch()
        self.operator_note = OperatorNote()
        self.operator_note.setAcceptRichText(False)
        self.operator_note.setMinimumHeight(48)
        self.operator_note.setMaximumHeight(105)
        self.note_store = self.note_key = None
        self.operator_note.textChanged.connect(self.store_operator_note)
        self.operator_note.setMaximumHeight(16777215)
        self.speaker_display = QTextEdit()
        self.speaker_display.setReadOnly(True)
        self.speaker_display.setAccessibleName(msg("Speaker notes"))
        notes_layout.addWidget(self.speaker_display)
        notes_layout.addWidget(self.operator_note)
        timer_heading = QHBoxLayout()
        timer_heading.addStretch()
        add_timer_button = QToolButton()
        add_timer_button.setText("+  " + str(msg("Add timer")))
        add_timer_button.setFixedHeight(31)
        skin(add_timer_button)
        set_caption(add_timer_button, "setToolTip", msg("Add timer"))
        add_timer_button.clicked.connect(self.add_live_stopwatch)
        from app.widgets.live_keys import fit_width
        fit_width(add_timer_button)
        timer_heading.addWidget(add_timer_button)
        timers_layout.addLayout(timer_heading)
        timer_scroll = QScrollArea()
        timer_scroll.setWidgetResizable(True)
        timer_scroll.setFrameShape(QFrame.NoFrame)
        timer_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        timer_body = QWidget()
        self.stopwatch_list = QVBoxLayout(timer_body)
        self.stopwatch_list.setAlignment(Qt.AlignTop)
        timer_scroll.setWidget(timer_body)
        timers_layout.addWidget(timer_scroll)
        self.stopwatch_list.setContentsMargins(0, 0, 0, 0)
        self.stopwatch_list.setSpacing(6)
        self.stopwatches = []
        self.add_live_stopwatch()
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(100)
        self.clock_timer.timeout.connect(self.tick_session)
        self.session_started = None
        self.take_shortcuts = []
        for key in ("Return","Enter"):
            shortcut = QShortcut(QKeySequence(key),central)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.take_prepared)
            self.take_shortcuts.append(shortcut)

        workspace.addWidget(next_panel)

        root.addLayout(workspace, 1)

        self.live_renderer = SlideCanvas()
        self.live_renderer.setParent(central)
        self.live_renderer.hide()
        self.live_renderer.motion = SlideMotion(self.live_renderer)
        self.live_renderer.motion.changed.connect(self.draw_live_motion)
        self.live_renderer.shape_animation.valueChanged.connect(lambda _: self.draw_live_motion())
        self.live_renderer.shape_animation.finished.connect(self.draw_live_motion)
        self.live_renderer.motion.failed.connect(lambda message:self.show_status(message,8000))
        self.live_motion_key = None
        self.live_transport = VideoTransport(self.live_renderer.motion)
        root.addWidget(self.live_transport)
        # The slide's own music: name, play / pause, seek and volume, shown while that slide is on air.
        from app.widgets.music_player import DARK, SlideMusicBar
        self.live_music = self.live_music_bar = SlideMusicBar(DARK)
        self.live_music.audio.failed.connect(lambda error:self.show_status(error,8000))
        root.addWidget(self.live_music_bar)
        self.stage_audio = StageAudio(self)
        music_tools = QWidget()
        music_layout = QVBoxLayout(music_tools)
        self.stage_audio.layout().setDirection(QHBoxLayout.TopToBottom)
        # In its tab: no second heading (the tab names it), its buttons as the desk's keys.
        stage = self.stage_audio.layout()
        stage.setContentsMargins(0, 4, 0, 0)
        stage.setSpacing(8)
        heading = stage.itemAt(0).widget() if stage.count() else None
        if isinstance(heading, QLabel):
            heading.hide()
        for button in self.stage_audio.findChildren(QPushButton) + [self.stage_audio.play]:
            button.setFixedHeight(35)
            skin(button)
        self.stage_audio.play.setProperty("tintIcon", True)
        self.stage_audio.play.setIconSize(QSize(14, 14))
        self.stage_audio.play.setFixedWidth(48)
        self.stage_audio.volume.setMaximumWidth(16777215)
        self.stage_audio.name.setObjectName("mutedText")
        music_layout.addWidget(self.stage_audio)
        music_layout.addStretch()
        utilities.addTab(music_tools, msg("Stage music"))
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background: #060607;
                color: #E2E8F0;
                font-family: "Segoe UI";
            }

            QLabel {
                background: transparent;
            }

            QFrame#header {
                background: #1b1d20;
                border: 1px solid #36393e;
                border-radius: 10px;
            }

            QFrame#panel {
                background: #1b1d20;
                border: 1px solid #36393e;
                border-radius: 10px;
            }

            QFrame#controlDeck {
                background: #1b1d20;
                border: 1px solid #36393e;
                border-radius: 10px;
            }

            QLabel#brandTitle {
                color: #F4F7FC;
                font-size: 23px;
                font-weight: 600;
                letter-spacing: 3px;
                background: transparent;
            }

            QLabel#brandSubtitle {
                color: #8495AB;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 2px;
                background: transparent;
            }

            QLabel#sectionTitle {
                color: #F8EDEA;
                font-size: 14px;
                font-weight: 600;
                letter-spacing: 1px;
                background: transparent;
            }

            QLabel#mutedText {
                color: #8494A9;
                font-size: 12px;
                background: transparent;
            }

            QLabel#smallTag {
                color: #8DA4C0;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 1px;
                background: transparent;
                padding-top: 4px;
                padding-bottom: 4px;
            }

            QLabel#screenStatus {
                color: #E8B6A9;
                background: #1A2B40;
                border: 1px solid #304B6A;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 12px;
                font-weight: bold;
            }

            QLabel#systemStatus {
                color: #83DDB0;
                background: #173126;
                border: 1px solid #285940;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 12px;
                font-weight: bold;
            }

            QLabel#liveTag {
                color: #FFB8B8;
                background: #40232A;
                border: 1px solid #713B46;
                border-radius: 5px;
                padding: 6px 10px;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 1px;
            }

            QLabel#counterLabel {
                color: #C5D3E5;
                font-size: 14px;
                font-weight: bold;
                background: transparent;
            }

            QLabel#nextSlideName {
                color: #F3E1DC;
                font-size: 14px;
                font-weight: bold;
                background: transparent;
            }

            QLabel#infoText {
                color: #AAB9CC;
                font-size: 12px;
                background: transparent;
                padding: 4px 0;
            }

            QFrame#line {
                background: #29394E;
                border: none;
            }

            QToolButton {
                border: 0;
                outline: 0;
            }

            QPushButton {
                border-radius: 7px;
                font-size: 14px;
                font-weight: bold;
                padding: 10px 14px;
                min-height: 34px;
                border: 1px solid transparent;
            }

            QPushButton#primary {
                background: #EA3D14;
                color: #FFFFFF;
            }

            QPushButton#primary:hover {
                background: #DC5634;
            }

            QPushButton#primary:pressed {
                background: #9B371E;
            }

            QPushButton#secondary {
                background: #202D3E;
                color: #F7E8E4;
                border: 1px solid #3A4C64;
            }

            QPushButton#secondary:hover {
                background: #2C3D53;
                border: 1px solid #58718F;
            }

            QPushButton#danger {
                background: #48272E;
                color: #FFC5C9;
                border: 1px solid #78434B;
            }

            QPushButton#danger:hover {
                background: #62333C;
            }

            QPushButton:disabled {
                color: #657387;
                background: #18212D;
                border: 1px solid #293648;
            }

            QMenu {
                background: #172231;
                color: #E2E8F0;
                border: 1px solid #34465D;
                padding: 5px;
            }

            QMenu::item {
                padding: 7px 22px;
                border-radius: 4px;
            }

            QMenu::item:selected {
                background: #723728;
            }
        """)

    def animate_page_entry(self, page):
        previous = getattr(self, "_page_entry_animation", None)
        if previous is not None:
            previous.stop()
            self._entry_page.setGeometry(self.pages.contentsRect())
            previous.deleteLater()
            self._page_entry_animation = None
        self.pages.setCurrentWidget(page)
        final_rect = self.pages.contentsRect()
        if page is self.create_page:
            page.setGeometry(final_rect)
            self.slide_canvas.stop_entry_reveal()
            if self.settings.get("animations_enabled", True):
                self.slide_canvas.entry_reveal.start()
            return
        if not self.settings.get("animations_enabled", True):
            page.setGeometry(final_rect)
            return
        start_rect = QRect(final_rect)
        start_rect.translate(0, 16)
        page.setGeometry(start_rect)
        animation = QPropertyAnimation(page, b"geometry", self)
        animation.setDuration(260)
        animation.setStartValue(start_rect)
        animation.setEndValue(final_rect)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda: page.setGeometry(self.pages.contentsRect()))
        self._entry_page = page
        self._page_entry_animation = animation
        animation.start()

    def eventFilter(self, watched, event):
        panel = getattr(self, "command_panel", None)
        if panel is not None and self.menu_button.isChecked():
            kind = event.type()
            if kind == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape and panel.isVisible():
                event.accept()          # the window's own Esc shortcut must not take it first
                return False
            if kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and panel.isVisible():
                self.menu_button.setChecked(False)
                return True
            if (kind == QEvent.Type.MouseButtonPress and isinstance(watched, QWidget) and watched.window() is self
                    and QApplication.activePopupWidget() is None):
                spot = event.globalPosition().toPoint()
                inside = any(widget.isVisible() and widget.rect().contains(widget.mapFromGlobal(spot))
                             for widget in (panel, self.menu_button, self.corner_menu))
                if not inside:
                    self.menu_button.setChecked(False)
        if event.type()==QEvent.Type.Resize and watched is getattr(self,"preview_panel",None):
            self.fit_dock_tools()
        if event.type()==QEvent.Type.Resize and watched is getattr(self,"library_viewport",None):
            self.fit_live_layout()
        if event.type()==QEvent.Type.Resize and hasattr(self,"home_scroll") and watched is self.home_scroll.viewport():
            self.fit_home()
        if watched is getattr(self,"pages",None) and event.type()==QEvent.Type.Resize and hasattr(self,"loading_overlay"):
            self.loading_overlay.setGeometry(watched.rect())
        if (event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
                and hasattr(self, "create_page")
                and self.pages.currentWidget() is self.create_page
                and isinstance(watched, QWidget)
                and watched is not self.slide_canvas):
            # Mouse events can propagate from disabled spin arrows or combo popups.
            # Only a press directly on the unused workspace releases the selection.
            pos = event.globalPosition().toPoint()
            surface = self.create_page.childAt(self.create_page.mapFromGlobal(pos))
            if (watched in (self.preview_panel,self.create_page,self.studio_header)
                    and surface in (None,self.preview_panel,self.create_page,self.studio_header)
                    and QApplication.activePopupWidget() is None
                    and (self.slide_canvas.selected != -1 or self.slide_canvas.selection_group)):
                self.slide_canvas.release_selection()
        return super().eventFilter(watched, event)

    def setup_loading_overlay(self):
        self.loading_overlay = LoadingScene(self.pages)
        self.loading_overlay.hide()
        self.loading_timeout = QTimer(self)
        self.loading_timeout.setSingleShot(True)
        self.loading_timeout.timeout.connect(self.present_pending_loading)
        self.loading_since = None
        self.pages.installEventFilter(self)

    def show_menu_loading(self, caption="Preparing your workspace"):
        self.loading_since = time.monotonic()
        self.loading_caption = caption
        self.loading_timeout.start(350)

    def present_pending_loading(self):
        if self.loading_since is not None and self.isVisible():
            self.loading_overlay.setGeometry(self.pages.rect())
            self.loading_overlay.present(self.loading_caption, self.settings.get("animations_enabled", True))

    def loading_checkpoint(self):
        if getattr(self, "loading_since", None) is None or time.monotonic()-self.loading_since < .35:
            return
        if self.loading_overlay.isHidden():
            self.present_pending_loading()
        from PySide6.QtCore import QEventLoop
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)

    def hide_menu_loading(self):
        self.loading_since = None
        self.loading_timeout.stop()
        self.loading_overlay.hide()

    def go_home(self):
        self.projector_timer.stop()
        self.projector.hide()
        self.pages.setCurrentWidget(self.home_page)


    def make_button(self, text, style, callback):
        button = localized_widget(QPushButton, text)
        button.setObjectName(style)
        button.setMinimumHeight(44)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(callback)
        return button
