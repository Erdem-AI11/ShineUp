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
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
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
    QSlider,
    QStackedWidget,
    QTabBar,
    QTabWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import (
    LIVE_TAB,
    RELEASE,
    brand_wordmark,
    localized_widget,
    menu_caption,
    msg,
    presentation_menu,
    set_caption,
)
from app.widgets.common import (
    ImageView,
    LiveIconButton,
    LiveSlideDelegate,
    LoadingScene,
    LogoButton,
    SlideListWidget,
    ToggleSwitch,
)
from app.graphics import ui_icon_pixmap
from app.widgets.media import OperatorNote, SlideMotion, SlideMusic, StageAudio, VideoTransport
from app.widgets.canvas import SlideCanvas
from app.widgets.panels import (
    LibraryFrame,
    LibraryViewport,
    PresentationSearch,
    SidebarToggle,
    WorkspacePages,
    WorkspaceTabBar,
)


class ShellMixin:
    TITLE_HEIGHT = 36  # the title bar's one thin line
    CARD_GAP = 6       # between the title bar and the pages' card

    def build_command_panel(self):
        """The logo menu: header, three quick actions, grouped commands with shortcuts, quit."""
        from app.widgets.command_menu import (CommandMenuPanel, MenuDivider, MenuHeader, MenuHeading, MenuRow,
                                              MenuScaleRow, MenuSwitchRow, MenuTile)
        panel = CommandMenuPanel()
        panel.setObjectName("commandPanel")
        panel.hide()
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(6, 4, 6, 6)
        outer.setSpacing(0)

        def run(callback):
            return lambda checked=False: self.run_panel_command(callback)

        outer.addWidget(MenuHeader(RELEASE, "Berkay Erdem"))
        tiles = QHBoxLayout()
        tiles.setContentsMargins(8, 4, 8, 8)
        tiles.setSpacing(8)
        for icon, caption, shortcut, callback, accent in (
                ("plus", "New presentation", "", lambda: self.create_project(copy_current_slides=False), False),
                ("import", "Import", "Ctrl+Shift+O", self.import_presentation, False),
                ("play", "Start presentation", "F5", self.open_live_control, True)):
            tile = MenuTile(icon, caption, shortcut, accent)
            tile.clicked.connect(run(callback))
            tiles.addWidget(tile, 1)
        outer.addLayout(tiles)
        outer.addWidget(MenuDivider(8))

        scroll = self.command_scroll = QScrollArea(panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = self.command_body = QWidget()
        scroll.setWidget(body)
        scroll.viewport().setAutoFillBackground(False)
        body.setAutoFillBackground(False)
        outer.addWidget(scroll, 1)
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 4)
        column.setSpacing(0)

        def group(title, commands):
            column.addWidget(MenuHeading(title))
            for icon, caption, shortcut, callback in commands:
                row = MenuRow(icon, caption, shortcut)
                row.clicked.connect(run(callback))
                column.addWidget(row)

        # Only what the top bar and the side rail do not already offer: Home, All slides, File, View
        # and Help live up there (Help also holds About and Check for updates).
        group("Tab", [("chevron-left", "Previous tab", "Ctrl+Shift+Tab", self.previous_workspace_tab),
                      ("chevron-right", "Next tab", "Ctrl+Tab", self.next_workspace_tab),
                      ("close", "Close tab", "Ctrl+W", lambda: self.close_workspace_tab(self.workspace_tabs.currentIndex())),
                      ("close-others", "Close other tabs", "Ctrl+Shift+W", self.close_other_workspace_tabs),
                      ("reopen", "Reopen closed tab", "Ctrl+Shift+T", self.reopen_last_workspace_tab)])
        group("Window", [("center", "Center window", "", self.center_window),
                         ("window", "Default size", "", self.restore_window_size)])

        column.addWidget(MenuHeading("Interface"))
        self.confirm_tab_close_action = ToggleSwitch(msg("Confirm before closing a tab"))
        self.confirm_tab_close_action.setChecked(self.settings.get("confirm_close_tab", True))
        self.confirm_tab_close_action.toggled.connect(self.set_confirm_tab_close)
        column.addWidget(MenuSwitchRow("confirm", "Confirm before closing a tab", self.confirm_tab_close_action))
        self.menu_scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.menu_scale_slider.setObjectName("commandScale")
        self.menu_scale_slider.setRange(50, 100)
        self.menu_scale_slider.setSingleStep(1)
        self.menu_scale_slider.setPageStep(5)
        self.menu_scale_slider.setValue(int(self.settings.get("ui_scale", 100)))
        set_caption(self.menu_scale_slider, "setAccessibleName", msg("Interface scale"))
        self.menu_scale_value = QLabel(f"{self.menu_scale_slider.value()}%")
        scale_row = MenuScaleRow("Interface scale", self.menu_scale_slider, self.menu_scale_value)
        self.menu_scale_slider.valueChanged.connect(self.on_interface_scale_changed)
        self.menu_scale_slider.valueChanged.connect(lambda _value: scale_row.update())
        column.addWidget(scale_row)
        settings_row = MenuRow("settings", "Settings", "Ctrl+,")
        settings_row.clicked.connect(run(self.open_settings))
        column.addWidget(settings_row)


        outer.addWidget(MenuDivider(8))
        quit_row = MenuRow("power", "Quit Shine Up", "", danger=True)
        quit_row.clicked.connect(run(QApplication.quit))
        outer.addWidget(quit_row)
        self.style_command_panel(panel)
        return panel

    def style_command_panel(self, panel=None):
        from app.widgets.command_menu import command_menu_style, menu_palette, scale_slider_style
        panel = panel or self.command_panel
        colors = menu_palette(self)
        panel.setStyleSheet(command_menu_style(colors))
        self.menu_scale_slider.setStyleSheet(scale_slider_style(colors))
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
            if item.widget() is self.command_scroll:
                height += self.command_body.sizeHint().height()
            else:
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
        if opened:
            self.place_command_panel()
        self.command_panel.show()
        self.command_panel.raise_()
        target = 1.0 if opened else 0.0
        if not self.settings.get("animations_enabled", True):
            self.set_command_progress(target)
            self.command_panel.setVisible(opened)
            return
        self.command_animation.setStartValue(self.menu_button.progress)
        self.command_animation.setEndValue(target)
        self.command_animation.start()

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
            toast.setStyleSheet("QLabel#statusToast { background: rgba(30, 26, 40, 235); color: #F2EFF8;"
                                " border: 1px solid #3A3150; border-radius: 10px; padding: 9px 16px; font-size: 10pt; }")
            self.status_toast_timer = QTimer(toast, singleShot=True, timeout=toast.hide)
        toast.setText(str(message))
        toast.ensurePolished()   # so the measurements below use the style sheet's font
        widest = max(200, min(640, host.width() - 48))
        toast.setFixedWidth(min(widest, toast.fontMetrics().horizontalAdvance(str(message)) + 44))
        lines = toast.fontMetrics().boundingRect(QRect(0, 0, toast.width() - 34, 10000),
                                                 int(Qt.TextFlag.TextWordWrap), str(message))
        toast.setFixedHeight(lines.height() + 22)   # the style sheet's padding and border
        toast.move((host.width() - toast.width()) // 2, host.height() - toast.height() - 24)
        toast.raise_()
        toast.show()
        self.status_toast_timer.start(max(1500, int(timeout)))

    def place_command_panel(self):
        host = self.centralWidget()
        if host is None:
            return
        # Docked to the window's left edge under the title bar, down to the bottom; slides in from the left.
        y = self.title_strip.mapTo(host, self.title_strip.rect().bottomLeft()).y() + 1
        width = min(320, host.width())
        height = max(1, host.height() - y)
        x = round(-width * (1 - self.menu_button.progress))
        self.command_panel.setGeometry(x, y, width, height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "chrome_options") and hasattr(self, "rail_stack"):
            self.sync_navigation_rail()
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

    def refresh_status_strip(self):
        """Fill the status line: the open presentation, the screen shown on, the sound output."""
        strip = getattr(self, "library_footer", None)
        if strip is None or not hasattr(strip, "set_item"):
            return
        index = self.workspace_tabs.currentIndex()
        name = self.workspace_tabs.tabText(index).strip() if index > 0 else ""
        if not name and self.active_project_path:
            name = str(self._project_manifest(self.active_project_path).get("name", self.active_project_path.name))
        strip.set_item("presentation", "presentations", name or str(msg("No presentation open")))
        from app.displays import qt_screen_name, windows_screen_info
        screens = QApplication.screens()
        primary = QApplication.primaryScreen()
        screen = next((s for s in screens if s is not primary), primary)
        if screen is not None:
            info = windows_screen_info(screen) or []
            outside = [friendly for friendly, internal, _ in info if friendly and not internal]
            if outside:
                label = outside[0]
            elif any(internal for _, internal, _ in info):
                label = str(msg("Built-in display"))
            else:
                label = qt_screen_name(screen) or str(msg("Display"))
            size = screen.size() * screen.devicePixelRatio()
            text = f"{label}  ·  {round(size.width())}×{round(size.height())}"
            if len(screens) > 1:
                text = str(msg("{0} screens", len(screens))) + "  ·  " + text
            strip.set_item("screen", "monitor", text)
        from app.audio_route import route
        sound = route()
        speakers = sound.current_name() if sound.device_id is not None else (sound.default_name() or sound.current_name())
        strip.set_item("sound", "sound", speakers, str(msg("Sound output")) + ": " + speakers)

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
        """Empty parts of the title bar and the tab row, where a drag moves the window."""
        strips = [self.title_strip, getattr(self, "tab_strip", None)]
        if not any(strip is not None and strip.isVisible() and strip.rect().contains(strip.mapFrom(self, point))
                   for strip in strips):
            return False
        target = self.childAt(point)
        if target in strips or target is self.search_slot:
            return True
        if target is self.workspace_tabs:
            return self.workspace_tabs.tabAt(self.workspace_tabs.mapFrom(self, point)) < 0
        return False

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and hasattr(self, "title_strip"):
            import ctypes
            from ctypes import wintypes
            packet = wintypes.MSG.from_address(int(message))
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
        self.end_live_session()
        self.live_music.clear()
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
        self.workspace_tabs.setMovable(True)
        self.workspace_tabs.setDrawBase(False)
        self.workspace_tabs.setTabsClosable(True)
        self.workspace_tabs.setAutoHide(True)
        self.workspace_tabs.setExpanding(False)
        self.workspace_tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.home_tab_index = self.workspace_tabs.addTab(msg('Home'))
        self.workspace_tabs.setTabData(self.home_tab_index, "__home__")
        self._active_workspace_tab_data = "__home__"
        self.workspace_tabs.setTabButton(
            self.home_tab_index, QTabBar.ButtonPosition.RightSide, None
        )
        self.workspace_tabs.setTabVisible(0,False)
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

        chrome = self.title_strip = QWidget()
        chrome.setObjectName("workspaceChrome")
        chrome.setStyleSheet("""
            QToolButton#presentationMenu {background:transparent;color:#dce0e6;border:0;padding:2px 8px;border-radius:5px;font-size:13px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#presentationMenu {color:#353940;}
            QToolButton#presentationMenu::menu-indicator {image:none;width:0;}
            QToolButton#presentationMenu:hover,QToolButton#presentationMenu:focus {background:rgba(128,128,128,40);}
            QPushButton#captionName {background:transparent;color:#d9dce1;font-size:11px;font-weight:650;padding:0;min-height:0;border:0;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QPushButton#captionName {color:#353940;}
            QToolButton#windowControl,QToolButton#windowClose {border:0;border-radius:0;background:transparent;color:#d9dce1;font-family:"Segoe MDL2 Assets";font-size:11px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#windowControl,QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#windowClose {color:#353940;}
            QToolButton#windowControl:hover {background:rgba(128,128,128,55);}
            QToolButton#windowClose:hover,QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#windowClose:hover {background:#c42b1c;color:white;}
            QToolButton#windowClose:pressed,QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#windowClose:pressed {background:#b0261a;color:white;}
            QToolButton#dashboardIcon {background:transparent;color:#c6cbd2;border:0;border-radius:6px;font-size:15px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#dashboardIcon {color:#363b42;}
            QToolButton#dashboardIcon:hover {border:1px solid #777b82;}
            QToolButton#dashboardIcon::menu-indicator {width:0px;image:none;}
            QToolButton#railToggle {background:transparent;color:#dce0e6;border:1px solid transparent;border-radius:5px;padding:3px 8px;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QToolButton#railToggle {color:#353940;}
            QToolButton#railToggle:hover {border-color:#83868d;}
            QWidget#workspaceChrome {background:#191a1d;border:0;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] {background:#f7f8f9;}
            QTabBar#workspaceTabs {background:transparent;border:0;}
            QTabBar#workspaceTabs::tab {color:#aeb5bf;background:transparent;border:1px solid transparent;border-radius:7px;margin:4px 3px;padding:6px 13px;}
            QTabBar#workspaceTabs::tab:hover:!selected {color:#e2e8f0;background:#202328;border-color:#30353d;}
            QTabBar#workspaceTabs::tab:selected {color:#f1f3f6;background:#24282e;border:1px solid #39404a;border-bottom:2px solid #9b87b5;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QTabBar#workspaceTabs::tab {color:#5c626c;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QTabBar#workspaceTabs::tab:hover:!selected {color:#272b32;background:#f0f1f3;border-color:#e2e4e8;}
            QWidget#workspaceChrome[sparkleLightTheme="true"] QTabBar#workspaceTabs::tab:selected {color:#22262d;background:#ffffff;border-color:#d9dce2;border-bottom:2px solid #857397;}
        """)
        # A thin title bar, as in desktop editors: one 36 px line, window buttons flush with the corner.
        chrome.setFixedHeight(self.TITLE_HEIGHT)
        chrome_row = QHBoxLayout(chrome)
        chrome_row.setContentsMargins(6, 0, 0, 0)
        chrome_row.setSpacing(4)
        self.window_name = QPushButton()
        self.window_name.setIcon(QIcon(brand_wordmark().copy(345, 85, 685, 140)))
        self.window_name.setIconSize(QSize(82, 22))
        self.window_name.setFixedSize(88, 28)
        self.window_name.setFlat(True)
        self.window_name.setCursor(Qt.PointingHandCursor)
        set_caption(self.window_name, "setToolTip", msg("Home"))
        self.window_name.clicked.connect(self.open_workspace_home)
        self.window_name.setObjectName("captionName")
        self.menu_button.setFixedSize(32,28)
        chrome_row.addWidget(self.menu_button)
        chrome_row.addWidget(self.window_name)
        self.chrome_create = self.make_button(msg("Create slide"), "chromeCreate", self.create_from_command_strip)
        self.chrome_create.setFocusPolicy(Qt.StrongFocus)
        self.chrome_create.setFixedHeight(30)
        self.chrome_create.setProperty("uiIcon", "plus")
        self.chrome_create.setIconSize(QSize(15, 15))
        chrome_row.addWidget(self.chrome_create)
        self.presentation_menus = []
        self.editor_menu_actions = []
        def add_menu(title, entries):
            button = QToolButton()
            button.setObjectName("presentationMenu")
            set_caption(button, "setText", msg(title))
            menu = presentation_menu(button)
            for label, callback, editor_only in entries:
                action = menu_caption(menu, "addAction", msg(label))
                action.triggered.connect(lambda checked=False, fn=callback: fn())
                if editor_only:
                    self.editor_menu_actions.append(action)
            button.setMenu(menu)
            button.setPopupMode(QToolButton.InstantPopup)
            button.setFocusPolicy(Qt.StrongFocus)
            chrome_row.addWidget(button)
            self.presentation_menus.append(button)

        add_menu("File", [
            ("Import presentation", self.import_presentation, False),
            ("Recover draft", self.recover_drafts, False),
            ("Presentation history", self.show_presentation_history, False),
            ("New presentation", lambda: self.create_project(copy_current_slides=False), False),
            ("Open presentation", self.open_projects, False),
            ("Presentation music", self.edit_playlist, True),
            ("Save project", self.save_design_project, True),
            ("Export to PowerPoint", lambda: self.export_presentation(False), True),
            ("Export to Google Slides", lambda: self.export_presentation(True), True),
            ("This slide as image (PNG)", self.export_slide, True),
        ])
        add_menu("Slide", [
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
        add_menu("View", [
            ("Home", self.open_workspace_home, False),
            ("All presentations", self.open_projects, False),
            ("Toggle full screen", self.toggle_window_fullscreen, False),
        ])
        add_menu("Help", [("Help", self.open_help, False),
                          ("Send feedback", self.open_feedback, False),
                          ("Check for updates", lambda: self.updater.check(), False),
                          ("About Shine Up", self.open_about, False)])
        # Feedback one click away, right beside Help, instead of deep in the logo menu.
        self.chrome_feedback = QToolButton()
        self.chrome_feedback.setObjectName("presentationMenu")
        set_caption(self.chrome_feedback, "setText", msg("Feedback"))
        set_caption(self.chrome_feedback, "setToolTip", msg("Send feedback"))
        self.chrome_feedback.setFocusPolicy(Qt.StrongFocus)
        self.chrome_feedback.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chrome_feedback.clicked.connect(self.open_feedback)
        chrome_row.addWidget(self.chrome_feedback)
        self.compact_menu = QToolButton(chrome)
        self.compact_menu.setText("☰")
        self.compact_menu.setAccessibleName(str(msg("Shine Up menu")))
        compact = presentation_menu(self.compact_menu)
        compact.addAction(str(msg("Create slide")), self.create_from_command_strip)
        for button in self.presentation_menus:
            button.menu().setTitle(button.text())
            compact.addMenu(button.menu())
        compact.addAction(str(msg("Save project")), self.save_project_from_page)
        compact.addAction(str(msg("Export to PowerPoint")), lambda: self.export_presentation(False))
        compact.addAction(str(msg("Export to Google Slides")), lambda: self.export_presentation(True))
        compact.addAction(str(msg("Send feedback")), self.open_feedback)
        self.compact_menu.setMenu(compact)
        self.compact_menu.setPopupMode(QToolButton.InstantPopup)
        chrome_row.addWidget(self.compact_menu)
        self.search_slot = QWidget()
        self.search_slot.setStyleSheet("background:transparent;")
        search_row = QHBoxLayout(self.search_slot)
        search_row.setContentsMargins(4,0,4,0)
        search_row.addStretch(1)
        self.header_search = PresentationSearch()
        self.header_search.setMaximumWidth(480)
        self.header_search.setFixedHeight(26)
        self.header_search.field.setStyleSheet('QLineEdit {background:transparent;border:0;padding:0;font-size:13px;color:#dce0e5;} QLineEdit[sparkleLightTheme="true"] {color:#30343a;}')
        search_row.addWidget(self.header_search,5)
        search_row.addStretch(1)
        chrome_row.addWidget(self.search_slot,1)
        # The app's main job, one click away from anywhere: start presenting (F5).
        self.chrome_present = self.make_button(msg("Start presentation"), "chromePresent", self.open_live_control)
        self.chrome_present.setFocusPolicy(Qt.StrongFocus)
        self.chrome_present.setFixedHeight(26)
        self.chrome_present.setMinimumHeight(26)
        self.chrome_present.setIcon(QIcon(ui_icon_pixmap("play", "#ffffff", 14, 2.0)))
        self.chrome_present.setIconSize(QSize(14, 14))
        set_caption(self.chrome_present, "setToolTip", msg("{0} (F5)", msg("Start presentation")))
        chrome_row.addWidget(self.chrome_present)
        self.rail_toggle = SidebarToggle()
        self.rail_toggle.setObjectName("railToggle")
        set_caption(self.rail_toggle, "setToolTip", msg("Toggle sidebar"))
        set_caption(self.rail_toggle, "setAccessibleName", msg("Toggle sidebar"))
        self.rail_toggle.setCheckable(True)
        self.rail_toggle.setChecked(True)
        self.rail_toggle.setFixedSize(32,28)
        self.rail_toggle.toggled.connect(self.sync_navigation_rail)
        chrome_row.addWidget(self.rail_toggle)
        self.export_button = self.make_button(msg("Export"), "studioExport", lambda: self.show_export_menu())
        self.project_save_button = self.make_button(msg("Save project"), "studioSave", self.save_design_project)
        for button in (self.project_save_button, self.export_button):
            button.setFixedHeight(26)
            button.setMinimumHeight(26)
            button.setIconSize(QSize(16, 16))
        self.save_feedback_timer = QTimer(self)
        self.save_feedback_timer.setSingleShot(True)
        self.save_feedback_timer.timeout.connect(lambda: self.style_header_actions())
        self.style_header_actions(False)
        self.project_save_button.hide()
        chrome_row.addWidget(self.project_save_button)
        self.export_button.hide()
        chrome_row.addWidget(self.export_button)
        # Signed in: your picture; otherwise a plain person sign. Opens the account window.
        self.build_account_button(chrome_row)

        self.window_controls = []
        if sys.platform == "win32":
            for caption, glyph, callback in (
                ("Minimize", 0xe921, self.showMinimized),
                ("Maximize", 0xe922, self.toggle_maximized),
                ("Close", 0xe8bb, self.close),
            ):
                button = QToolButton(chrome)
                button.setObjectName("windowClose" if caption == "Close" else "windowControl")
                button.setFixedSize(46, self.TITLE_HEIGHT)
                button.setText(chr(glyph))
                set_caption(button, "setToolTip", msg(caption))
                set_caption(button, "setAccessibleName", msg(caption))
                button.clicked.connect(callback)
                self.window_controls.append(button)
                chrome_row.addWidget(button)

        for drag_surface in (chrome, self.workspace_tabs):
            drag_surface.installEventFilter(self)
        shell = QWidget()
        shell.setObjectName("workspaceShell")
        shell.setStyleSheet('QWidget#workspaceShell {background:rgb(25,26,29);} QWidget#workspaceShell[sparkleLightTheme="true"] {background:rgb(246,247,248);}')
        shell_layout = self.shell_layout = QGridLayout(shell)
        self.rail_stack = QStackedWidget()
        self.rail_stack.setStyleSheet("QStackedWidget {background:transparent;border:none;}")
        # The rail card stands a little off the window's left edge.
        self.rail_stack.setContentsMargins(self.RAIL_GAP, 0, 0, 0)
        self.rail_stack.setFixedWidth(self.RAIL_COLLAPSED + self.RAIL_GAP)
        # The rail runs up to the title bar; the document tabs sit beside it, over the pages.
        shell_layout.addWidget(self.rail_stack, 1, 0, 2, 1)
        shell_layout.setColumnStretch(1, 1)
        shell_layout.setRowStretch(2, 1)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        # Column 2 stays empty: it opens up to make room beside the pages for the notification window.
        shell_layout.addWidget(chrome, 0, 0, 1, 3)
        self.tab_strip = QWidget(shell)
        self.tab_strip.setObjectName("documentTabStrip")
        self.tab_strip.setStyleSheet("""
            QWidget#documentTabStrip {background:#191a1d;border:0;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] {background:#f7f8f9;}
            QTabBar#workspaceTabs {background:transparent;border:0;}
            QTabBar#workspaceTabs::tab {background:#202227;color:#c9ccd3;border:1px solid #2e3138;border-radius:8px;margin:4px 3px;padding:3px 10px;height:24px;}
            QTabBar#workspaceTabs::tab:hover {background:#282b31;color:#eef0f3;border-color:#3d414a;}
            QTabBar#workspaceTabs::tab:selected {background:#33303d;color:#ffffff;border:1px solid #7a63a0;font-weight:600;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QTabBar::tab {background:#eceef1;color:#454952;border:1px solid #dadde2;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QTabBar::tab:hover {background:#e3e5e9;color:#22252b;border-color:#cdd1d7;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QTabBar::tab:selected {background:#ffffff;color:#1d2026;border:1px solid #a691c4;}
            QToolButton#workspaceTabClose {background:transparent;color:#a3a7b0;border:0;border-radius:5px;padding:0;font-size:15px;}
            QToolButton#workspaceTabClose:hover {background:rgba(255,255,255,24);color:white;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QToolButton#workspaceTabClose {color:#555a64;}
            QWidget#documentTabStrip[sparkleLightTheme="true"] QToolButton#workspaceTabClose:hover {background:rgba(0,0,0,18);color:#202228;}
        """)
        tab_row = QHBoxLayout(self.tab_strip)
        tab_row.setContentsMargins(8, 0, 8, 0)
        tab_row.addWidget(self.workspace_tabs, 1)
        self.workspace_tabs.setUsesScrollButtons(True)
        shell_layout.addWidget(self.tab_strip, 1, 1, 1, 2)
        # With no document tabs the strip still keeps a small gap, so the pages' card does not touch the
        # title bar (and its corner does not butt against the window buttons).
        self.tab_strip.setMinimumHeight(self.CARD_GAP)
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
        self.library_inset = QVBoxLayout(self.library_frame)
        self.library_inset.addWidget(page_scroll)
        page_scroll.installEventFilter(self)
        shell_layout.addWidget(self.library_frame, 2, 1)
        # A quiet status line along the foot: what is open, which screen, which speakers.
        from app.widgets.home_parts import StatusStrip
        self.library_footer = StatusStrip(shell)
        shell_layout.addWidget(self.library_footer, 3, 0, 1, 3)
        self.workspace_tabs.currentChanged.connect(lambda _index: self.refresh_status_strip())
        QApplication.instance().screenAdded.connect(lambda _screen: self.refresh_status_strip())
        QApplication.instance().screenRemoved.connect(lambda _screen: self.refresh_status_strip())
        from app.audio_route import route
        route().changed.connect(self.refresh_status_strip)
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

        # The navigation rail stays beside every page, the slide editor's included (a live window has none).
        self.create_page = self.build_create_slide_page()
        self.create_page.navigation_rail = self.library_rail(None)
        self.rail_stack.addWidget(self.create_page.navigation_rail)
        self.pages.addWidget(self.create_page)
        if startup_progress:
            startup_progress(3)
        for widget in [self.create_page, *self.create_page.findChildren(QWidget)]:
            widget.installEventFilter(self)

        central = QWidget()
        central.setObjectName("liveDesk")
        self.live_page = central
        central.navigation_rail = self.library_rail(None)
        self.rail_stack.addWidget(central.navigation_rail)
        self.pages.addWidget(central)
        self.pages.setCurrentWidget(self.home_page)
        self.sync_navigation_rail()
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

        self.clock_summary = QPushButton()
        self.clock_summary.setObjectName("clockSummary")
        self.clock_summary.setFixedSize(148,34)
        set_caption(self.clock_summary,"setToolTip",msg("Timers"))
        header_layout.addWidget(self.clock_summary)
        self.clock_switch = QToolButton()
        self.clock_switch.setFixedSize(34,34)
        self.clock_switch.clicked.connect(lambda: self.toggle_live_stopwatch(self.stopwatches[0]))
        header_layout.addWidget(self.clock_switch)
        header_layout.addStretch()
        self.blackout_status = localized_widget(QLabel, msg("Blackout: active"))
        self.blackout_status.hide()
        header_layout.addWidget(self.blackout_status)
        header_layout.addWidget(self.hold_button)
        header_layout.addWidget(self.black_button)
        self.playlist_launcher = QToolButton()
        self.playlist_launcher.setObjectName("playlistLauncher")
        self.playlist_launcher.setText("♫")
        self.playlist_launcher.setFixedSize(34,34)
        set_caption(self.playlist_launcher,"setToolTip",msg("Presentation music"))
        self.playlist_launcher.clicked.connect(self.show_live_playlist)
        self.playlist_launcher.hide()
        header_layout.addWidget(self.playlist_launcher)
        # Where the audience sees the slides; can change during the talk (a TV connected late, a cable pulled).
        self.live_screen_offer = QPushButton()
        self.live_screen_offer.setObjectName("primary")
        self.live_screen_offer.setMinimumHeight(34)
        self.live_screen_offer.clicked.connect(self.accept_live_screen_offer)
        self.live_screen_offer.hide()
        header_layout.addWidget(self.live_screen_offer)
        self.live_screen_button = QToolButton()
        self.live_screen_button.setObjectName("liveScreenButton")
        self.live_screen_button.setProperty("uiIcon", "screens")
        self.live_screen_button.setIconSize(QSize(18,18))
        self.live_screen_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.live_screen_button.setMinimumHeight(34)
        self.live_screen_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        screen_menu = presentation_menu(self.live_screen_button)
        screen_menu.aboutToShow.connect(self.fill_live_screen_menu)
        self.live_screen_button.setMenu(screen_menu)
        header_layout.addWidget(self.live_screen_button)
        root.addWidget(header)

        # MAIN WORKSPACE
        workspace = self.live_workspace = QHBoxLayout()
        workspace.setSpacing(14)

        # LEFT: SLIDE LIBRARY
        sidebar = self.live_shelf = QFrame()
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
        self.slide_count_label.setObjectName("smallTag")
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
        self.slide_list.setGridSize(QSize(150, 106))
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
            msg('Add slides'), "primary", self.add_slides
        )
        queue_heading.addWidget(self.add_button)

        # CENTER: PROGRAM OUTPUT
        program_panel = QFrame()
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
        sidebar.setFixedHeight(188)
        deck_column.addWidget(sidebar)
        workspace.addLayout(deck_column, 1)

        # RIGHT: NEXT SLIDE
        next_panel = self.live_next_panel = QFrame()
        next_panel.setObjectName("panel")
        next_panel.setFixedWidth(282)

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
        next_layout.addWidget(self.take_button)
        self.return_button = self.make_button(msg("Last shown slide"),"secondary",self.return_to_output)
        next_layout.addWidget(self.return_button)
        utilities = self.live_utilities = QTabWidget()
        utilities.setDocumentMode(True)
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
        add_timer_button.setMinimumHeight(28)
        set_caption(add_timer_button, "setToolTip", msg("Add timer"))
        add_timer_button.clicked.connect(self.add_live_stopwatch)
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
        music_layout.addWidget(self.stage_audio)
        music_layout.addStretch()
        utilities.addTab(music_tools, msg("Stage music"))
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background: #121214;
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
                color: #EAF0F8;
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
                color: #A9C5E8;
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
                color: #DCE6F3;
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
                background: #286BC5;
                color: #FFFFFF;
            }

            QPushButton#primary:hover {
                background: #347EDC;
            }

            QPushButton#primary:pressed {
                background: #1E559B;
            }

            QPushButton#secondary {
                background: #202D3E;
                color: #E4ECF7;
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
                background: #284B72;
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
            if kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and panel.isVisible():
                self.menu_button.setChecked(False)
                return True
            if (kind == QEvent.Type.MouseButtonPress and isinstance(watched, QWidget) and watched.window() is self
                    and QApplication.activePopupWidget() is None):
                spot = event.globalPosition().toPoint()
                inside = any(widget.isVisible() and widget.rect().contains(widget.mapFromGlobal(spot))
                             for widget in (panel, self.menu_button))
                if not inside:
                    self.menu_button.setChecked(False)
        if event.type()==QEvent.Type.Resize and watched is getattr(self,"preview_panel",None):
            self.fit_dock_tools()
        if event.type()==QEvent.Type.Resize and watched is getattr(self,"library_viewport",None):
            self.fit_live_layout()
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
