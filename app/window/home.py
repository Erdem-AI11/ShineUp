"""Home page, navigation rail, recent and pinned presentations."""
import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import (
    brand_logo,
    localized_widget,
    menu_caption,
    msg,
    presentation_menu,
    set_caption,
    write_text_atomic,
)
from app.graphics import ui_icon_pixmap
from app.widgets.common import ElidedLabel
from app.widgets.panels import DashboardGrid, LibraryGrip, PinBurst, RecentSlidePreview


class HomeMixin:
    def toggle_rail_files(self, view):
        if not view.isHidden():
            view.hide()
            return
        self.animate_library_rail(max(214, self.rail_stack.width() - self.RAIL_GAP))
        view.clear()
        for folder in sorted(self.projects_dir.iterdir(), key=lambda path: path.name.casefold()):
            if (folder / "project.json").is_file():
                title = self._project_manifest(folder).get("name") or folder.name
                row = QListWidgetItem(self.style().standardIcon(QStyle.SP_FileIcon), title)
                row.setToolTip(title)
                row.setData(Qt.UserRole, str(folder))
                view.addItem(row)
        if not view.count():
            row = QListWidgetItem(str(msg("No saved presentations")))
            row.setFlags(Qt.NoItemFlags)
            view.addItem(row)
        # Fit the list to its rows so a short list leaves no empty block below it.
        view.ensurePolished()
        rows = sum(view.sizeHintForRow(i) for i in range(view.count()))
        view.setFixedHeight(min(190, rows + 2 * view.frameWidth() + 2))
        view.setVisible(True)

    # Icons only at RAIL_COLLAPSED; captions appear from RAIL_CAPTIONS and shorten with "…" until they fit.
    RAIL_COLLAPSED, RAIL_CAPTIONS, RAIL_OPEN = 58, 100, 210
    RAIL_GAP = 8  # space between the window's left edge and the rail card

    def resize_library_rail(self, width):
        width = max(self.RAIL_COLLAPSED, min(int(width), 300, max(self.RAIL_COLLAPSED, self.width() // 3)))
        self.rail_stack.setFixedWidth(width + self.RAIL_GAP)
        wide = width >= self.RAIL_CAPTIONS
        if not wide:
            for view in self.rail_stack.findChildren(QListWidget,"railFiles"):
                view.hide()
        for caption in self.rail_stack.findChildren(QLabel, "railCaption"):
            caption.setVisible(wide)

    def drag_library_rail(self, width):
        """The rail follows the pointer pixel by pixel while its edge is dragged."""
        motion = getattr(self, "_rail_motion", None)
        if motion is not None:
            motion.stop()
        self.resize_library_rail(width)

    def animate_library_rail(self, target=None):
        """Slide the rail open or closed; with no target it toggles between the two."""
        start = self.rail_stack.width() - self.RAIL_GAP
        if target is None:
            target = self.RAIL_OPEN if start < self.RAIL_CAPTIONS + 20 else self.RAIL_COLLAPSED
        motion = getattr(self, "_rail_motion", None)
        if motion is None:
            motion = self._rail_motion = QVariantAnimation(self)
            motion.setDuration(200)
            motion.setEasingCurve(QEasingCurve.Type.OutCubic)
            motion.valueChanged.connect(lambda value: self.resize_library_rail(round(value)))
        motion.stop()
        if not self.settings.get("animations_enabled", True) or not self.isVisible():
            self.resize_library_rail(target)
            return
        motion.setStartValue(float(start))
        motion.setEndValue(float(target))
        motion.start()

    def library_rail(self,active):
        rail = QFrame()
        rail.setObjectName("homeRail")
        shell = QHBoxLayout(rail)
        shell.setContentsMargins(0,0,0,0)
        shell.setSpacing(0)
        side = QVBoxLayout()
        shell.addLayout(side, 1)
        grip = LibraryGrip(rail)
        grip.setStyleSheet("background:transparent;border:none;")
        grip.resized.connect(self.drag_library_rail)
        grip.toggleRequested.connect(self.animate_library_rail)
        # The grip floats over the right edge (see LibraryGrip), so the buttons sit centred in the rail.
        side.setContentsMargins(5,12,5,12)
        side.setSpacing(6)
        links = [
            ("Home","home",self.open_workspace_home),
            ("All presentations","presentations",self.open_projects),
            ("Launch Slide","launch",self.open_live_control),
            ("Files","files",None),
            ("Recycle bin","bin",self.open_bin),
            ("Settings","settings",self.open_settings),
        ]
        for label, symbol, action in links:
            if label == "Recycle bin":
                side.addStretch()
            button = QPushButton()
            row = QHBoxLayout(button)
            row.setContentsMargins(0,0,0,0)
            row.setSpacing(3)
            glyph = QLabel()
            glyph.setObjectName("railGlyph")
            glyph.setProperty("iconKind", symbol)
            glyph.setAlignment(Qt.AlignCenter)
            # As wide as a button in the narrow rail, so the icon is centred there and does not move
            # when the rail opens and the caption appears beside it.
            glyph.setFixedWidth(self.RAIL_COLLAPSED - 12)
            row.addWidget(glyph)
            caption = localized_widget(ElidedLabel, msg(label))
            caption.setObjectName("railCaption")
            caption.setStyleSheet('font:13px "Segoe UI";' + ("font-weight:600;" if active == label else ""))
            row.addWidget(caption,1)
            # Keeps the icon at the left edge while the caption is hidden.
            row.addStretch(0)
            caption.hide()
            for child in (glyph, caption):
                child.setAttribute(Qt.WA_TransparentForMouseEvents)
            button.setObjectName("homeActive" if active==label else "homeNav")
            set_caption(button, "setToolTip", msg(label))
            set_caption(button, "setAccessibleName", msg(label))
            button.setFixedHeight(40)
            button.setCursor(Qt.PointingHandCursor)
            side.addWidget(button)
            if label == "Files":
                files = QListWidget()
                files.setObjectName("railFiles")
                files.setFrameShape(QFrame.NoFrame)
                files.setMaximumHeight(190)
                files.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
                files.setTextElideMode(Qt.ElideRight)
                files.setIconSize(QSize(16,16))
                set_caption(files,"setAccessibleName",msg("Files"))
                files.setStyleSheet("""
                    QListWidget {background:transparent;border:0;outline:0;font:12px "Segoe UI";margin-left:10px;}
                    QListWidget::item {padding:5px 6px;border-radius:5px;}
                    QListWidget::item:hover,QListWidget::item:selected {background:rgba(128,128,140,48);}
                """)
                side.addWidget(files)
                files.hide()
                def open_file(item):
                    path = item.data(Qt.UserRole)
                    if path:
                        self.open_project(Path(path))
                files.itemActivated.connect(open_file)
                button.clicked.connect(lambda checked=False, view=files: self.toggle_rail_files(view))
            else:
                button.clicked.connect(action)
        for light, base, edge, text, hover in (
            (False, "#191a1d", "#303236", "#e2e8ee", "#292b30"),
            (True, "#f7f8f9", "#d9dce0", "#272b30", "#e6e8eb"),
        ):
            scope = 'QFrame#homeRail[sparkleLightTheme="%s"]' % str(light).lower()
            rail.setStyleSheet(rail.styleSheet() + f"""
                {scope} {{background:{base};border:1px solid {edge};border-radius:10px;}}
                {scope} QLabel {{background:transparent;color:{text};}}
                {scope} QLabel#homeBrand {{font-size:21px;font-weight:650;}}
                {scope} QPushButton {{text-align:center;font-family:"Segoe MDL2 Assets";font-size:19px;padding:0;border:1px solid transparent;border-radius:8px;background:transparent;color:{text};}}
                {scope} QPushButton:hover {{background:{hover};}}
                {scope} QPushButton#homeActive {{background:{hover};border:1px solid transparent;}}
                {scope} QPushButton#homePrimary {{background:rgb(100,76,136);color:rgb(242,242,246);text-align:center;font-weight:650;}}
                {scope} QPushButton#homePrimary:hover {{background:rgb(113,85,151);}}
                {scope} QPushButton:focus {{border:1px solid transparent;}}
                {scope} QPushButton#homeActive:hover {{background:{hover};}}
                {scope} QPushButton:pressed, {scope} QPushButton#homeActive:pressed {{background:{edge};border:1px solid transparent;}}
            """)
        self.refresh_rail_icons(rail)
        return rail

    def refresh_rail_icons(self, rail=None):
        """Repaint the rail icons in the current theme; the open page's icon takes the accent colour."""
        light = getattr(self, "_theme_is_light", self.settings.get("theme_mode", "light") == "light")
        ink, accent = ("#33373d", "#6f4f88") if light else ("#d9dde3", "#b59ccb")
        ratio = max([screen.devicePixelRatio() for screen in QApplication.screens()] or [1.0])
        rails = [rail] if rail is not None else self.rail_stack.findChildren(QFrame, "homeRail")
        for host in rails:
            for glyph in host.findChildren(QLabel, "railGlyph"):
                active = glyph.parentWidget().objectName() == "homeActive"
                glyph.setPixmap(ui_icon_pixmap(glyph.property("iconKind"), accent if active else ink, 20, ratio, crisp=True))
        if rail is None:
            header_ink = "#363b42" if light else "#c6cbd2"
            for button in self.findChildren(QToolButton) + self.findChildren(QPushButton):
                if button.property("uiIcon"):
                    button.setIcon(QIcon(ui_icon_pixmap(button.property("uiIcon"), header_ink, 18, ratio)))

    def build_home_page(self):
        page = QWidget()
        page.setObjectName("presentationHome")
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        page.setProperty("homeLanding", True)
        rail = self.library_rail("Home")
        page.navigation_rail = rail
        self.rail_stack.addWidget(rail)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("homeContent")
        main = QVBoxLayout(content)
        main.setContentsMargins(36,20,36,32)
        main.setSpacing(14)
        body = QVBoxLayout()
        body.setContentsMargins(0,0,0,0)
        body.setSpacing(0)
        self.home_search = self.header_search.field
        commands = [("Create presentation", self.start_blank_slide), ("All presentations", self.open_projects),
                    ("Import PowerPoint, Google Slides or PDF", self.import_presentation),
                    ("Launch Slide", self.open_live_control), ("Settings", self.open_settings)]
        self.chrome_options = []
        chrome_layout = self.menu_button.parentWidget().layout()
        # Settings is already in the side rail and in "⋯", so there is no separate profile button for it.
        for key, glyph in (("Workspace options", "⋯"),):
            button = QToolButton()
            button.setObjectName("dashboardIcon")
            button.setFixedSize(38,38)
            button.setText(glyph)
            if key == "Workspace options":
                button.setText("")
                button.setProperty("uiIcon", "more")
                button.setIconSize(QSize(18, 18))
            set_caption(button, "setToolTip", msg(key))
            set_caption(button, "setAccessibleName", msg(key))
            menu = presentation_menu(button)
            for label, callback in commands:
                menu_caption(menu, "addAction", msg(label)).triggered.connect(callback)
            button.setMenu(menu)
            button.setPopupMode(QToolButton.InstantPopup)
            chrome_layout.insertWidget(chrome_layout.indexOf(self.project_save_button), button)
            self.chrome_options.append(button)
        suggestions = QFrame()
        choices = QHBoxLayout(suggestions)
        choices.setContentsMargins(36,5,16,5)
        buttons = []
        def run_command(callback):
            self.home_search.clear()
            callback()
        for label, callback in commands:
            item = localized_widget(QPushButton, msg(label))
            item.clicked.connect(lambda checked=False, action=callback: run_command(action))
            choices.addWidget(item)
            buttons.append(item)
        choices.addStretch()

        suggestions.hide()
        def update_search(value):
            command = value.startswith("/")
            suggestions.setVisible(command)
            for item in buttons:
                item.setVisible(command and value[1:].strip().casefold() in item.text().casefold())
            self.refresh_recent_activity()
        def submit_search():
            if self.home_search.text().startswith("/"):
                for item in buttons:
                    if not item.isHidden():
                        item.click()
                        break
            else:
                self.open_first_search_result()
        self.home_search.textChanged.connect(update_search)
        self.home_search.returnPressed.connect(submit_search)
        shortcut = QShortcut(QKeySequence("Ctrl+K"), page)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.home_search.setFocus)
        group = QWidget()
        group.setObjectName("homeRecentGrid")
        group.setMaximumWidth(690)
        centered = QHBoxLayout()
        centered.addStretch()
        centered.addWidget(group, 8)
        centered.addStretch()
        main.addStretch()
        main.addLayout(centered)
        main.addStretch()
        main = QVBoxLayout(group)
        main.setContentsMargins(0,0,0,0)
        main.setSpacing(10)
        recent_header = QWidget()
        self.home_recent_header = recent_header
        section = QHBoxLayout(recent_header)
        section.setContentsMargins(0, 0, 0, 0)
        recent_title = localized_widget(QLabel,msg("Recent presentations"))
        self.home_list_title = recent_title
        recent_title.setObjectName("homeSection")
        section.addWidget(recent_title)
        section.addStretch()
        # Bringing work in from PowerPoint or Google Slides sits beside opening your own presentations.
        import_button = self.make_button("PowerPoint / Google Slides / PDF", "homeBrowse", self.import_presentation)
        import_button.setObjectName("homeBrowse")
        import_button.setProperty("uiIcon", "import")
        import_button.setIconSize(QSize(16, 16))
        set_caption(import_button, "setToolTip", msg("{0}\n{1}", msg("Import PowerPoint, Google Slides or PDF"),
                                                     msg("For Google Slides, choose File > Download > Microsoft PowerPoint (.pptx) first.")))
        set_caption(import_button, "setAccessibleName", msg("Import PowerPoint, Google Slides or PDF"))
        import_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.home_import_button = import_button
        section.addWidget(import_button)
        section.addSpacing(8)
        open_button = self.make_button(msg("Open presentation"), "homeBrowse", self.open_projects)
        open_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        section.addWidget(open_button)
        main.addSpacing(12)
        main.addWidget(recent_header)
        self.recent_empty_title = localized_widget(QLabel,msg("Saved presentations appear here."))
        self.recent_empty_title.setMinimumHeight(100)
        self.recent_empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main.addWidget(self.recent_empty_title)

        # Branded first-run state with shortcuts to common presentation actions.
        self.home_empty_state = QFrame()
        self.home_empty_state.setObjectName("homeEmptyState")
        empty_column = QVBoxLayout(self.home_empty_state)
        empty_column.setContentsMargins(24, 25, 24, 24)
        empty_column.setSpacing(8)
        empty_column.addStretch(1)
        mark = QLabel()
        mark.setObjectName("homeEmptyMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo = brand_logo()
        if not logo.isNull():
            from app.core import brand_scaled
            screen = QApplication.primaryScreen()
            mark.setPixmap(brand_scaled(logo, 68, 68, screen.devicePixelRatio() if screen else 1.0))
        empty_column.addWidget(mark)
        welcome = localized_widget(QLabel, msg("Create presentation"))
        welcome.setObjectName("homeEmptyTitle")
        welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_column.addWidget(welcome)
        welcome_note = localized_widget(QLabel, msg("Start with a blank slide and add your content."))
        welcome_note.setObjectName("homeEmptyNote")
        welcome_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome_note.setWordWrap(True)
        empty_column.addWidget(welcome_note)
        empty_column.addSpacing(14)
        quick_actions = QVBoxLayout()
        quick_actions.setContentsMargins(0, 0, 0, 0)
        quick_actions.setSpacing(4)
        for label, glyph, shortcut_text, callback in (
            ("Create presentation", "✦", "Ctrl + N", self.open_create_hub),
            ("Open presentation", "▱", "Ctrl + O", self.open_projects),
            ("Import PowerPoint, Google Slides or PDF", "⇪", "Ctrl + Shift + O", self.import_presentation),
            ("Search presentations", "⌕", "Ctrl + K", self.home_search.setFocus),
        ):
            action = QPushButton()
            action.setObjectName("homeQuickAction")
            action.setCursor(Qt.CursorShape.PointingHandCursor)
            action.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            action_row = QHBoxLayout(action)
            action_row.setContentsMargins(12, 5, 10, 5)
            action_row.setSpacing(10)
            symbol = QLabel(glyph)
            symbol.setObjectName("homeQuickSymbol")
            symbol.setFixedWidth(22)
            caption = localized_widget(QLabel, msg(label))
            caption.setObjectName("homeQuickCaption")
            action_row.addWidget(symbol)
            action_row.addWidget(caption, 1)
            key = QLabel(shortcut_text)
            key.setObjectName("homeQuickKey")
            action_row.addWidget(key)
            action.clicked.connect(lambda checked=False, fn=callback: fn())
            quick_actions.addWidget(action)
        empty_column.addLayout(quick_actions)
        empty_column.addStretch(1)
        main.addWidget(self.home_empty_state)
        self.recent_rows_container = DashboardGrid(305,3)
        self.recent_rows_container.setObjectName("homeRecentGrid")
        main.addWidget(self.recent_rows_container)
        scroll.setWidget(content)
        body.addWidget(suggestions)
        body.addWidget(scroll,1)
        outer.addLayout(body,1)
        page.setStyleSheet("""
            QFrame#shineAskBox {background:rgb(48,39,55);border:1px solid rgb(124,91,140);border-radius:20px;}
            QLabel#shineAskMark {color:rgb(211,164,235);background:transparent;font-size:20px;}
            QLineEdit#shineAskInput {background:transparent;color:rgb(246,235,250);border:0;padding:0;font-size:14px;}
            QToolButton#shineAskSend {background:rgb(123,76,147);color:white;border:0;border-radius:15px;font-size:17px;}
            QToolButton#shineAskSend:hover {background:rgb(148,91,172);}
            QToolButton#shineAskSend:disabled {background:rgb(86,68,95);color:rgb(200,181,208);}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#shineAskBox {background:rgb(249,244,252);border-color:rgb(200,176,212);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLineEdit#shineAskInput {color:rgb(67,44,77);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#shineAskMark {color:rgb(133,76,154);}
            QLineEdit#presentationSearchInput {background:transparent;border:0;padding:0;color:#f7edf9;font-size:15px;selection-background-color:#795191;}
            QWidget#presentationHome[sparkleLightTheme="true"] QLineEdit#presentationSearchInput {color:rgb(61,38,71);}
            QWidget#homeContent { background:#121214; }
            QFrame#homeRail { background:#1c1c27; border-right:1px solid #343440; }
            QWidget#homeRecentGrid, QWidget#presentationHome QLabel { background:transparent; }
            QLabel#homeBrand {font-size:22px;font-weight:700;}
            QLabel#homeHeading {font-size:30px;font-weight:750;}
            QLabel#homeSection {font-size:19px;font-weight:650;}
            QPushButton#homeNav,QPushButton#homeActive {text-align:left;padding:5px 8px;border:1px solid #504259;border-radius:10px;background:#302936;color:#f0e9f4;font-weight:600;}
            QPushButton#homeActive,QPushButton#homeNav:hover,QPushButton#homeNav:focus {background:#493751;border-color:#ae82be;color:white;}
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeNav {background:#f6f1f8;border-color:#d9cce0;color:#37283f;}
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeNav:hover,
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeActive {background:#e9dcef;border-color:#9873aa;color:#34233e;}
            QPushButton#homePrimary {background:rgb(130,52,85);color:white;font-weight:650;border:0;border-radius:8px;padding:0 16px;}
            QPushButton#homePrimary:hover {background:rgb(156,66,105);}
            QFrame#recentActivityPreview {background:#242530;border:1px solid #454451;border-radius:10px;}
            QFrame#recentActivityPreview:hover {border:1px solid #bc88a6;}
            QLabel#recentName {font-size:16px;font-weight:700;color:#f4f1f5;}
            QLabel#recentTime,QLabel#recentCount {font-size:11px;color:#b8b4c4;}
            QFrame#homeEmptyState {background:transparent;border:0;}
            QLabel#homeEmptyTitle {font-size:22px;font-weight:650;color:#e2e5eb;}
            QLabel#homeEmptyNote {font-size:13px;color:#969ba5;}
            QPushButton#homeQuickAction {background:transparent;color:#d8dbe1;border:1px solid transparent;border-radius:7px;text-align:left;}
            QPushButton#homeQuickAction:hover,QPushButton#homeQuickAction:focus {background:#202226;border-color:#383b41;}
            QLabel#homeQuickSymbol {color:#a7abb4;font-size:17px;}
            QLabel#homeQuickCaption {color:#d8dbe1;font-size:13px;}
            QLabel#homeQuickKey {background:#1b1d20;color:#aeb3bc;border:1px solid #36393f;border-radius:4px;padding:3px 7px;font-size:11px;}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#recentActivityPreview,
            QWidget#presentationHome[sparkleLightTheme="true"] QToolButton#templateCard {background:white;color:#382940;}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentName {color:rgb(45,37,52);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentTime,
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentCount {color:rgb(92,82,99);}
            QWidget#presentationHome[sparkleLightTheme="true"] QWidget#homeContent {background:rgb(246,247,248);}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#homeRail {background:white;}

            QToolButton#templateCard {background:#242530;color:#f4f1f5;border:1px solid #454451;border-radius:9px;padding:5px;font-size:13px;font-weight:600;}
            QToolButton#templateCard:hover {border:1px solid #bc88a6;background:#322c3b;}
        """)
        # Library screens reuse the base stylesheet. Scope the landing palette to this page.
        for light, palette in (
            (False, ("#121214", "#1a1b1e", "#353539", "#e2e8f0", "#b3b7bf", "#2a2c30")),
            (True, ("#f6f7f8", "#ffffff", "#dedbe5", "#282c32", "#585e66", "#e9ebee")),
        ):
            background, surface, edge, ink, muted, active = palette
            scope = 'QWidget#presentationHome[homeLanding="true"][sparkleLightTheme="%s"] ' % str(light).lower()
            rules = {
                "QWidget#homeContent": f"background:{background};",
                "QFrame#homeRail": f"background:{surface};border-right:1px solid {edge};",
                "QLabel#homeBrand": f"color:{ink};font-size:20px;font-weight:600;",
                "QLabel#homeSection": f"color:{ink};font-size:22px;font-weight:650;",
                "QPushButton#homeNav": f"background:transparent;border:1px solid transparent;color:{ink};",
                "QPushButton#homeNav:hover": f"background:{active};",
                "QPushButton#homePrimary": "background:rgb(104,66,170);color:white;padding:0 10px;border:2px solid transparent;border-radius:10px;font-weight:650;",
                "QPushButton#homePrimary:hover": "background:rgb(121,77,193);",
                "QPushButton#homeBrowse": f"background:{surface};color:{ink};border:1px solid {edge};border-radius:8px;padding:0 14px;",
                "QPushButton#homeBrowse:hover": f"background:{active};",
                "QFrame#recentActivityPreview": f"background:{surface};border:1px solid {edge};border-radius:12px;",
                "QFrame#recentActivityPreview:hover": "border:1px solid rgb(112,117,126);",
                "QLabel#recentName": f"color:{ink};font-size:16px;font-weight:650;",
                "QLabel#recentTime": f"color:{muted};font-size:12px;",
                "QLabel#recentCount": f"color:{muted};font-size:12px;",
                "QToolButton#homePin": f"background:{active};color:{ink};border:0;border-radius:8px;",
                "QLabel#homeEmptyTitle": f"color:{ink};font-size:22px;font-weight:650;",
                "QLabel#homeEmptyNote": f"color:{muted};font-size:13px;",
                "QPushButton#homeQuickAction": f"background:transparent;color:{ink};border:1px solid transparent;border-radius:7px;text-align:left;",
                "QPushButton#homeQuickAction:hover": f"background:{active};border-color:{edge};",
                "QLabel#homeQuickSymbol": f"color:{muted};font-size:17px;",
                "QLabel#homeQuickCaption": f"color:{ink};font-size:13px;",
                "QLabel#homeQuickKey": f"background:{background};color:{muted};border:1px solid {edge};border-radius:4px;padding:3px 7px;font-size:11px;",
                "QToolButton#templateCard": f"background:{surface};color:{ink};border:1px solid {edge};border-radius:10px;",
                "QToolButton#templateCard:hover": f"background:{active};border-color:rgb(112,117,126);",
            }
            glass = "rgba(255,255,255,230)" if light else "rgba(34,36,39,230)"
            rules.update({
                "QFrame#shineAskBox": f"background:{surface};border:1px solid {edge};border-radius:20px;",
                "QLabel#shineAskMark": f"background:transparent;color:{muted};",
                "QLineEdit#shineAskInput": f"background:transparent;color:{ink};border:0;",
                "QToolButton#shineAskSend": f"background:{active};color:{ink};border:0;border-radius:15px;",
                "QToolButton#shineAskSend:hover": f"background:{edge};",
                "QToolButton#shineAskSend:disabled": f"background:{active};color:{muted};",
                "QLineEdit#presentationSearchInput": f"background:transparent;color:{ink};border:0;",
                "QFrame#dashboardHeader": f"background:{surface};border-bottom:1px solid {edge};",
                "QToolButton#dashboardIcon": f"background:{active};color:{ink};border:1px solid {edge};border-radius:14px;font-size:16px;font-weight:650;",
                "QToolButton#dashboardIcon::menu-indicator": "image:none;width:0px;",
                "QToolButton#dashboardIcon:hover": f"border-color:{muted};",
                "QPushButton#homeActive": f"text-align:left;background:{active};color:{ink};padding:5px 8px;border:0;border-left:3px solid rgb(159,128,207);border-radius:8px;",
                "QPushButton#homePrimary": "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #634297,stop:1 #944579);color:white;border:1px solid #9e71a9;border-radius:10px;font-weight:650;",
                "QFrame#recentActivityPreview": f"background:{glass};border:1px solid {edge};border-radius:12px;",
                "QToolButton#templateCard": f"background:{glass};color:{ink};border:1px solid {edge};border-radius:10px;",
            })
            for name in ("QPushButton#homePrimary", "QPushButton#homeBrowse", "QPushButton#homeNav", "QToolButton#templateCard"):
                rules[name + ":focus"] = "border:2px solid rgb(163,129,217);"
            page.setStyleSheet(page.styleSheet() + "".join(scope + item + "{" + style + "}" for item, style in rules.items()))
        self.refresh_recent_activity()
        return page

    def record_recent_slide(self, slide_path):
        slide_path = Path(slide_path)
        if not slide_path.is_file():
            return
        resolved = str(slide_path.resolve())
        project_name = (
            self.active_project_path.name if self.active_project_path
            else "Workspace"
        )
        if self.recent_slides and self.recent_slides[0]["path"] == resolved:
            return
        self.recent_slides = [
            item for item in self.recent_slides
            if str(Path(item["path"]).resolve()) != resolved
        ]
        self.recent_slides.insert(0, {
            "path": resolved, "name": slide_path.name, "project": project_name
        })
        self.recent_slides = self.recent_slides[:8]
        try:
            write_text_atomic(self.recent_activity_file,
                json.dumps({"items": self.recent_slides},
                           ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass
        if self.pages.currentWidget() is self.home_page:
            self.refresh_recent_activity()

    def remember_home_project(self,folder):
        name = Path(folder).name
        self.home_recent = [name]+[n for n in self.home_recent if n!=name][:31]
        self.save_home_preferences()
        if hasattr(self, "refresh_jump_list"):
            QTimer.singleShot(300, self.refresh_jump_list)

    def save_home_preferences(self):
        try:
            from PySide6.QtCore import QSaveFile,QIODevice
            data = json.dumps({"recent":self.home_recent,"pinned":self.pinned_projects,"pages":self.last_pages},ensure_ascii=False).encode("utf-8")
            out = QSaveFile(str(self.home_recent_file))
            if out.open(QIODevice.OpenModeFlag.WriteOnly) and out.write(data)==len(data):
                if out.commit():
                    for window in QApplication.topLevelWidgets():
                        if isinstance(window, type(self)) and window is not self:
                            window.home_recent = self.home_recent.copy()
                            window.pinned_projects = self.pinned_projects.copy()
                            window.last_pages = self.last_pages.copy()
        except OSError:
            pass

    def open_first_search_result(self):
        if self.recent_cards:
            self.open_home_project(self.recent_cards[0].project_folder)

    def toggle_pin(self,folder):
        name = folder.name
        if name in self.pinned_projects:
            self.pinned_projects.remove(name)
        else:
            self.pinned_projects.insert(0,name)
        self.save_home_preferences()
        self.refresh_recent_activity()
        if name in self.pinned_projects and self.settings.get("animations_enabled", True):
            for card in self.recent_cards:
                if card.project_folder == folder:
                    PinBurst(card)
                    break

    def open_home_project(self,folder):
        self.open_project(folder,destination="create")
        if self.active_project_path==folder and self.pages.currentWidget() is not self.create_page:
            self.open_create_slide()

    def refresh_recent_activity(self):
        if not hasattr(self,"recent_rows_container"):
            return
        self.recent_cards = []
        self.recent_rows_container.clear()
        folders = sorted((p for p in self.projects_dir.iterdir() if (p/"project.json").is_file()),
                         key=lambda p:(p/"project.json").stat().st_mtime,reverse=True)
        rank = {name:i for i,name in enumerate(self.home_recent)}
        pinned = {name:i for i,name in enumerate(self.pinned_projects)}
        folders.sort(key=lambda p:(p.name not in pinned,pinned.get(p.name,rank.get(p.name,len(rank)))))
        query = self.home_search.text().strip().casefold().replace("̇","")
        if query.startswith("/"):
            query = ""
        if query:
            hits = []
            for folder in folders:
                stamp = (folder/"project.json").stat().st_mtime_ns
                if self.home_names.get(folder,(None,))[0]!=stamp:
                    self.home_names[folder] = stamp,self._project_manifest(folder).get("name",folder.name)
                if query in self.home_names[folder][1].casefold().replace("̇",""):
                    hits.append(folder)
            folders = hits
        else:
            folders = folders[:max(4,len([f for f in folders if f.name in pinned]))]
        set_caption(self.home_list_title,"setText",msg("Search results" if query else "Recent presentations"))
        set_caption(self.recent_empty_title,"setText",msg("No matching presentations" if query else "Saved presentations appear here."))
        is_first_run = not folders and not query
        self.home_empty_state.setVisible(is_first_run)
        self.recent_empty_title.setVisible(not folders and not is_first_run)
        self.home_recent_header.setVisible(bool(folders) or bool(query))
        self.recent_rows_container.setVisible(bool(folders))
        for i,folder in enumerate(folders):
            manifest = self._project_manifest(folder)
            names = manifest.get("design_files") or manifest.get("slides",[])
            card = RecentSlidePreview(manifest.get("name",folder.name),
                                      lambda f=folder:self.open_home_project(f),self.recent_rows_container)
            card.project_folder = folder
            pin = QToolButton(card)
            pin.setText("📌")
            pin.setCheckable(True)
            pin.setChecked(folder.name in pinned)
            pin.setFixedSize(32,32)
            set_caption(pin,"setToolTip",msg("Unpin" if pin.isChecked() else "Pin"))
            pin.clicked.connect(lambda checked,f=folder:self.toggle_pin(f))
            pin.setObjectName("homePin")
            pin_policy = pin.sizePolicy()
            pin_policy.setRetainSizeWhenHidden(True)
            pin.setSizePolicy(pin_policy)
            card.heading_row.addWidget(pin)
            card.pin_button = pin
            pin.setVisible(pin.isChecked())
            modified = manifest.get("edited_at",(folder/"project.json").stat().st_mtime)
            stamp = datetime.fromtimestamp(modified).strftime("%d.%m.%Y %H:%M")
            page_count = max(1,len(manifest.get("design_pages",[])),len(names))
            last = min(self.last_pages.get(folder.name,0),page_count-1)+1
            card.modified_caption = msg("Last worked on: slide {0}",last)
            set_caption(card.title,"setToolTip",msg("Edited {0}",stamp))
            edited = localized_widget(QLabel,msg("Edited {0}",stamp))
            edited.setObjectName("recentTime")
            card.layout().addWidget(edited)
            set_caption(card.slide_name,"setText",card.modified_caption)
            set_caption(card.page_count,"setText",msg("Page {0} / {1}",last,page_count))
            self.recent_rows_container.add_card(card,108)
            self.recent_cards.append(card)


    def open_recent_slide(self, slide_path):
        if not self.live_window:
            window = self.launch_live_presentation(Path(slide_path).resolve().parent.parent)
            if window:
                window.open_recent_slide(slide_path)
            return
        slide_path = Path(slide_path).resolve()
        project_folder = slide_path.parent.parent
        is_project_slide = (
            slide_path.parent.name == "slides"
            and (project_folder / "project.json").is_file()
            and project_folder.parent.resolve() == self.projects_dir.resolve()
        )
        self.select_live_tab()
        if is_project_slide:
            self.open_project(project_folder, destination="live", _from_tab=True, _animate=False)
        try:
            index = next(i for i, path in enumerate(self.slides)
                         if path.resolve() == slide_path)
        except StopIteration:
            return
        self.selected_index = index
        self.slide_list.setCurrentRow(index)
        self.update_interface()
        self.enter_live_control(restart=False)
