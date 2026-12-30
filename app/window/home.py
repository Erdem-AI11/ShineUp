"""Home page, navigation rail, recent and pinned presentations."""
import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app import design
from app.core import (
    localized_widget,
    menu_caption,
    msg,
    presentation_menu,
    set_caption,
    write_text_atomic,
)
from app.graphics import ui_icon_pixmap
from app.widgets.nav_bar import NavBar


class HomeMixin:
    HOME_ROWS = 12       # the rest are behind "See all"
    HOME_EDGE = 28       # the page's margin

    def fit_home(self):
        """The scroll bar lies in the right margin: were the cards to shrink for it, they would fit without it,
        grow again, and so on for ever."""
        edge = self.HOME_EDGE if self.home_scroll.width() >= 560 else 14
        taken = self.home_scroll.width() - self.home_scroll.viewport().width()
        dock = getattr(self, "open_dock", None)
        foot = 28 if self.nav_bar.top else self.nav_bar.HEIGHT + 16 + (dock.room() if dock is not None else 0)
        self.home_rows.setContentsMargins(edge, 20 if self.nav_bar.top else 4, max(0, edge - taken), foot)   # the page runs on under the bar: the last names stand clear above it
        wide = self.home_scroll.width() >= 900        # room to keep the search near the middle
        self.home_line.setStretch(0, 4 if wide else 0)
        self.home_line.setStretch(2, 3 if wide else 0)

    def build_nav_bar(self):
        """The way to every page, along the window's foot."""
        # All presentations is also where a presentation is started live, so Launch Slide has no item of its own.
        bar = NavBar([("Home", "home", self.open_workspace_home), ("All presentations", "presentations", self.open_projects),
                      ("Shine Up Pro", "pro", self.open_pro)],
                     [("Project", "project", self.project_menu), ("Recycle bin", "bin", self.open_bin),
                      ("Settings", "settings", self.open_settings)],
                     self.menu_button, self.settings.get("nav_order") or ())
        bar.orderChanged.connect(self.keep_nav_order)
        return bar

    def keep_nav_order(self, order):
        self.settings["nav_order"] = order
        self.save_settings()

    def refresh_header_icons(self):
        """The plain line icons in the current theme's ink. (The bar's symbols colour themselves.)"""
        light = getattr(self, "_theme_is_light", self.settings.get("theme_mode", "light") == "light")
        ratio = max([screen.devicePixelRatio() for screen in QApplication.screens()] or [1.0])
        header_ink = "#363b42" if light else "#c6cbd2"
        for button in self.findChildren(QToolButton) + self.findChildren(QPushButton):
            if button.property("uiIcon"):
                button.setIcon(QIcon(ui_icon_pixmap(button.property("uiIcon"), header_ink, 18, ratio)))

    def build_home_page(self):
        from app.widgets.home_list import Washed
        page = Washed()
        page.setObjectName("presentationHome")
        outer = QHBoxLayout(page)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        page.setProperty("homeLanding", True)
        page.nav_name = "Home"

        body = QVBoxLayout()
        body.setContentsMargins(0,0,0,0)
        body.setSpacing(0)
        self.home_search = self.header_search.field
        commands = [("Create presentation", self.open_create_hub), ("All presentations", self.open_projects),
                    ("Import PowerPoint, Google Slides or PDF", self.import_presentation),
                    ("Settings", self.open_settings)]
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
        from app.widgets.home_list import ArrowButton, ContinueCard, Ground, RecentList, StartRow, StartTile, Words
        from app.widgets.backdrop import EmptyState
        from app.templates import TEMPLATES
        # First line: the search, nothing telling you what to do. Its empty places also move the window, whose buttons lie at its end.
        bar = self.home_bar = Ground(None)
        bar.setFixedHeight(design.BAR)
        line = self.home_line = QHBoxLayout(bar)
        line.setContentsMargins(self.HOME_EDGE, 0, self.HOME_EDGE, 0)
        line.setSpacing(design.GAP)
        line.addStretch(4)
        from app.identity import masthead
        if masthead():
            bar.hide()                      # the search stands in the masthead, the window's buttons in the tabs' row
        else:
            line.addWidget(self.header_search, 6)
        line.addStretch(3)

        def heading(*buttons):
            """A part's title, with what belongs to the whole part at its end."""
            row, words = Ground(None), Words(17)
            across = QHBoxLayout(row)
            across.setContentsMargins(0, 0, 0, 0)
            across.setSpacing(4)
            across.addWidget(words, 1)
            for button in buttons:
                across.addWidget(button)
            row.setFixedHeight(32)
            return row, words

        self.home_continue = ContinueCard()
        self.home_continue.edit.connect(self.continue_at)
        self.home_continue.present.connect(lambda: self.present_home_project(self.continue_folder))
        self.home_continue.create.connect(self.open_create_hub)
        self.home_continue.menuAsked.connect(lambda spot: self.home_project_menu(self.continue_folder, spot))

        tiles = [StartTile("Create presentation", "blank", "Ctrl+N"), StartTile("Import PowerPoint or PDF", "import", "Ctrl+Shift+O")]
        from app.window.together_link import available as can_share
        if can_share():
            tiles.append(StartTile("Join with a code and edit", "people"))
            tiles[2].opened.connect(self.join_together)
        tiles[0].opened.connect(self.open_create_hub)
        tiles[1].opened.connect(self.import_presentation)
        for template_id, spec in TEMPLATES.items():
            tile = StartTile(spec["name"], "template")
            tile.template_id = template_id
            tile.opened.connect(lambda choice=template_id: self.start_from_template(choice))
            tiles.append(tile)
        self.home_tiles, self.home_start_row = tiles, StartRow(tiles)
        back, forward = ArrowButton(-1), ArrowButton(1)
        set_caption(back, "setAccessibleName", msg("Previous"))
        set_caption(forward, "setAccessibleName", msg("Next"))
        back.clicked.connect(lambda: self.home_start_row.turn(-1))
        forward.clicked.connect(lambda: self.home_start_row.turn(1))
        def reach(left, right):
            back.setEnabled(left)
            forward.setEnabled(right)
            for button in (back, forward):
                button.setVisible(left or right)
        self.home_start_row.reach.connect(reach)
        self.home_templates = design.WorkButton("bare")
        set_caption(self.home_templates, "setText", msg("All templates"))
        set_caption(self.home_templates, "setToolTip", msg("{0} ({1})", msg("Start from a template"), "Ctrl+N"))
        self.home_templates.clicked.connect(lambda: self.open_create_hub())
        self.home_start_head, self.home_start_title = heading(self.home_templates, back, forward)
        self.home_see_all = design.WorkButton("bare")
        set_caption(self.home_see_all, "setText", msg("See all"))
        self.home_see_all.clicked.connect(lambda: self.open_projects())
        self.home_list_head, self.home_list_title = heading(self.home_see_all)
        self.recent_rows_container = RecentList()
        self.recent_rows_container.setObjectName("homeRecentGrid")
        self.home_empty = EmptyState()          # a search that finds nothing
        self.home_empty.hide()

        scroll = self.home_scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.verticalScrollBar().setStyleSheet(design.SCROLL)
        content = QWidget()
        content.setObjectName("homeContent")
        rows = self.home_rows = QVBoxLayout(content)
        rows.setSpacing(0)
        for part, space in ((self.home_continue, 20), (self.home_start_head, 8), (self.home_start_row, 18),
                            (self.home_list_head, 8), (self.recent_rows_container, 0)):
            rows.addWidget(part)
            rows.addSpacing(space)
        rows.addWidget(self.home_empty, 1)
        rows.addStretch(1)
        scroll.setWidget(content)
        scroll.viewport().installEventFilter(self)
        scroll.setStyleSheet("QScrollArea {background:transparent;}")
        scroll.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        body.addWidget(bar)
        body.addWidget(suggestions)
        body.addWidget(scroll, 1)
        outer.addLayout(body,1)
        page.setStyleSheet("""
            QFrame#shineAskBox {background:rgb(44,47,50);border:1px solid rgb(109,116,122);border-radius:20px;}
            QLabel#shineAskMark {color:rgb(245,172,154);background:transparent;font-size:20px;}
            QLineEdit#shineAskInput {background:transparent;color:rgb(242,243,243);border:0;padding:0;font-size:14px;}
            QToolButton#shineAskSend {background:rgb(203,57,20);color:white;border:0;border-radius:15px;font-size:17px;}
            QToolButton#shineAskSend:hover {background:rgb(233,71,30);}
            QToolButton#shineAskSend:disabled {background:rgb(77,82,86);color:rgb(191,195,198);}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#shineAskBox {background:rgb(248,248,248);border-color:rgb(190,194,198);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLineEdit#shineAskInput {color:rgb(57,61,64);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#shineAskMark {color:rgb(209,58,21);}
            QLineEdit#presentationSearchInput {background:transparent;border:0;padding:0;color:#f9efed;font-size:15px;selection-background-color:#6a7178;}
            QWidget#presentationHome[sparkleLightTheme="true"] QLineEdit#presentationSearchInput {color:rgb(51,55,58);}
            QWidget#homeContent { background:#141517; }
            QWidget#homeRecentGrid, QWidget#presentationHome QLabel { background:transparent; }
            QLabel#homeBrand {font-size:22px;font-weight:700;}
            QLabel#homeHeading {font-size:30px;font-weight:750;}
            QLabel#homeSection {font-size:19px;font-weight:650;}
            QPushButton#homeNav,QPushButton#homeActive {text-align:left;padding:5px 8px;border:1px solid #494e52;border-radius:10px;background:#2d3032;color:#eeefef;font-weight:600;}
            QPushButton#homeActive,QPushButton#homeNav:hover,QPushButton#homeNav:focus {background:#404448;border-color:#ee7152;color:white;}
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeNav {background:#f4f5f5;border-color:#d4d6d8;color:#303437;}
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeNav:hover,
            QWidget#presentationHome[sparkleLightTheme="true"] QPushButton#homeActive {background:#e4e6e7;border-color:#888f95;color:#2e3133;}
            QPushButton#homePrimary {background:rgb(130,52,85);color:white;font-weight:650;border:0;border-radius:8px;padding:0 16px;}
            QPushButton#homePrimary:hover {background:rgb(156,66,105);}
            QFrame#recentActivityPreview {background:#272a2d;border:1px solid #464b4f;border-radius:10px;}
            QFrame#recentActivityPreview:hover {border:1px solid #9ca2a8;}
            QLabel#recentName {font-size:16px;font-weight:700;color:#f2f3f4;}
            QLabel#recentTime,QLabel#recentCount {font-size:11px;color:#b8bcc0;}
            QFrame#homeEmptyState {background:transparent;border:0;}
            QLabel#homeEmptyTitle {font-size:22px;font-weight:650;color:#e2e5eb;}
            QLabel#homeEmptyNote {font-size:13px;color:#969ba5;}
            QPushButton#homeQuickAction {background:transparent;color:#d8dbe1;border:1px solid transparent;border-radius:7px;text-align:left;}
            QPushButton#homeQuickAction:hover,QPushButton#homeQuickAction:focus {background:#202226;border-color:#383b41;}
            QLabel#homeQuickSymbol {color:#a7abb4;font-size:17px;}
            QLabel#homeQuickCaption {color:#d8dbe1;font-size:13px;}
            QLabel#homeQuickKey {background:#1b1d20;color:#aeb3bc;border:1px solid #36393f;border-radius:4px;padding:3px 7px;font-size:11px;}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#recentActivityPreview,
            QWidget#presentationHome[sparkleLightTheme="true"] QToolButton#templateCard {background:white;color:#313538;}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentName {color:rgb(42,45,47);}
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentTime,
            QWidget#presentationHome[sparkleLightTheme="true"] QLabel#recentCount {color:rgb(85,91,96);}
            QWidget#presentationHome[sparkleLightTheme="true"] QWidget#homeContent {background:transparent;}

            QToolButton#templateCard {background:#272a2d;color:#f2f3f4;border:1px solid #464b4f;border-radius:9px;padding:5px;font-size:13px;font-weight:600;}
            QToolButton#templateCard:hover {border:1px solid #9ca2a8;background:#303437;}
        """)
        # Library screens reuse the base stylesheet. Scope the landing palette to this page.
        for light, palette in (
            (False, (design.DARK["page"], "#1a1b1e", "#353539", "#e2e8f0", "#b3b7bf", "#2a2c30")),
            (True, (design.LIGHT["page"], "#ffffff", "#dee0e2", "#282c32", "#585e66", "#e9ebee")),
        ):
            background, surface, edge, ink, muted, active = palette
            scope = 'QWidget#presentationHome[homeLanding="true"][sparkleLightTheme="%s"] ' % str(light).lower()
            rules = {
                "QWidget#homeContent": "background:transparent;",
                "QLabel#homeBrand": f"color:{ink};font-size:20px;font-weight:600;",
                "QLabel#homeSection": f"color:{ink};font-size:22px;font-weight:650;",
                "QPushButton#homeNav": f"background:transparent;border:1px solid transparent;color:{ink};",
                "QPushButton#homeNav:hover": f"background:{active};",
                "QPushButton#homePrimary": "background:rgb(215,60,21);color:white;padding:0 10px;border:2px solid transparent;border-radius:10px;font-weight:650;",
                "QPushButton#homePrimary:hover": "background:rgb(233,76,37);",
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
                "QPushButton#homeActive": f"text-align:left;background:{active};color:{ink};padding:5px 8px;border:0;border-left:3px solid rgb(239,124,96);border-radius:8px;",
                "QPushButton#homePrimary": "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #c53714,stop:1 #c53714);color:white;border:1px solid #868d94;border-radius:10px;font-weight:650;",
                "QFrame#recentActivityPreview": f"background:{glass};border:1px solid {edge};border-radius:12px;",
                "QToolButton#templateCard": f"background:{glass};color:{ink};border:1px solid {edge};border-radius:10px;",
            })
            rules["QLabel#homeEmptyNote"] = f"color:{muted};font-size:13px;padding-left:8px;"
            for name in ("QPushButton#homePrimary", "QPushButton#homeBrowse", "QPushButton#homeNav", "QToolButton#templateCard"):
                rules[name + ":focus"] = "border:2px solid rgb(240,133,106);"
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
        if not self.home_search.text().strip() and self.continue_folder is not None:
            self.open_home_project(self.continue_folder)
        elif self.recent_cards:
            self.open_home_project(self.recent_cards[0].project_folder)

    def present_home_project(self, folder):
        if folder is not None and (folder/"project.json").is_file():
            item = QListWidgetItem()         # the same question as on the Live page: which screens
            item.setData(Qt.ItemDataRole.UserRole, str(folder))
            self.open_live_project_item(item)

    def home_project_menu(self, folder, spot):
        """What can be done with one presentation, on a right click."""
        if folder is None:
            return
        menu = presentation_menu(self)
        pinned = folder.name in self.pinned_projects
        for label, callback in (("Edit", lambda: self.open_home_project(folder)),
                                ("Present", lambda: self.present_home_project(folder)),
                                ("Unpin" if pinned else "Pin", lambda: self.toggle_pin(folder)),
                                ("Duplicate", lambda: self.duplicate_presentation(folder)),
                                ("Export as Shine Up file", lambda: self.export_shineup(folder)),
                                ("Delete", lambda: self.confirm_project_removal(folder))):
            menu_caption(menu, "addAction", msg(label)).triggered.connect(
                lambda checked=False, fn=callback: QTimer.singleShot(0, fn))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(spot)

    def toggle_pin(self,folder):
        name = folder.name
        if name in self.pinned_projects:
            self.pinned_projects.remove(name)
        else:
            self.pinned_projects.insert(0,name)
        self.save_home_preferences()
        self.refresh_recent_activity()
        self.refresh_project_list()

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
        if not self.settings.get("home_recent_list", True) and not self.home_search.text().strip():
            folders = []                             # what was worked on is not everybody's business (Settings → Privacy)
        latest = self.refresh_continue_card(min(folders,key=lambda p:rank.get(p.name,len(rank)),default=None))
        some = bool(folders)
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
            folders = [f for f in folders if f != latest]      # the card above shows that one
            more = len(folders) > self.HOME_ROWS
            folders = folders[:max(self.HOME_ROWS,len([f for f in folders if f.name in pinned]))]
        self.home_start_title.setText(msg("Templates"))
        self.home_list_title.setText(msg("Search results" if query else "Presentations"))
        for part in (self.home_continue,self.home_start_head,self.home_start_row):
            part.setVisible(not query)
        self.home_start_row.spread(not some)         # nothing to list yet: the templates take the page
        self.home_list_head.setVisible(bool(query or folders))
        self.home_see_all.setVisible(not query and some and more)
        set_caption(self.home_empty.title,"setText",msg("No matching presentations"))
        for part in (self.home_empty.mark,self.home_empty.note):
            part.hide()
        self.home_empty.setVisible(bool(query) and not folders)
        self.recent_rows_container.setVisible(bool(folders))
        for tile in self.home_tiles:
            tile.say()
        QTimer.singleShot(250, self.show_template_covers)
        from app.widgets.home_list import RecentCard
        for folder in folders:
            row = self.presentation_card(folder, RecentCard, self.recent_rows_container)
            self.recent_rows_container.add_row(row)
            self.recent_cards.append(row)
        # The first card may have grown: the rows below move now, not after they were painted over it.
        self.home_rows.activate()

    def presentation_card(self, folder, kind, parent):
        """One presentation as a card, for the home page and for All presentations."""
        from app.widgets.home_list import read_cover
        from app.widgets.home_parts import short_time
        thumbs = getattr(self, "_home_thumbs", None)
        if thumbs is None:
            thumbs = self._home_thumbs = {}
        manifest = self._project_manifest(folder)
        names = manifest.get("design_files") or manifest.get("slides",[])
        page_count = max(1,len(manifest.get("design_pages",[])),len(names),int(manifest.get("count",0)) if manifest.get("locked") else 0)
        last = min(self.last_pages.get(folder.name,0),page_count-1)+1
        modified = manifest.get("edited_at",(folder/"project.json").stat().st_mtime)
        # The first slide's picture, read again only when the presentation changed.
        stamp = (folder/"project.json").stat().st_mtime_ns
        if thumbs.get(folder,(None,))[0] != stamp:
            first = next((folder/"slides"/name for name in manifest.get("slides",[])[:1]),None)
            picture = read_cover(first,QSize(640,360)) if first is not None else None
            if picture is None or picture.isNull():
                picture = self.launch_thumbnail(folder,manifest)
            thumbs[folder] = stamp, picture
        details = [str(msg("{0} slides",page_count)), short_time(modified)]
        hint = str(msg("Edited {0}",datetime.fromtimestamp(modified).strftime("%d.%m.%Y %H:%M")))
        if last > 1:
            hint += "\n" + str(msg("Left off at slide {0}",last))
        row = kind(str(manifest.get("name",folder.name)),"  ·  ".join(details),
                   thumbs[folder][1],folder.name in self.pinned_projects,parent)
        row.project_folder, row.hint = folder, hint
        row.opened.connect(lambda:self.open_home_project(folder))
        row.pinToggled.connect(lambda:self.toggle_pin(folder))
        row.menuAsked.connect(lambda spot:self.home_project_menu(folder,spot))
        row.setToolTip(hint)
        return row

    def show_template_covers(self):
        """The templates' first slides, drawn once in each language; the create window shows the same pictures."""
        if not self.home_page_ready():
            return
        self.refresh_template_previews()
        covers = self.template_pictures
        for tile in self.home_tiles:
            if tile.kind != "template":
                continue
            tile.picture = covers.get(tile.template_id)
            tile.update()

    def home_page_ready(self):
        return hasattr(self, "slide_canvas")

    def refresh_continue_card(self, folder):
        """The presentation worked on last, at the slide it was left at. Returns it when the card shows it."""
        from app.widgets.home_parts import short_time
        self.continue_folder = None
        paths = []
        if folder is not None:
            manifest = self._project_manifest(folder)
            names = manifest.get("design_files") or manifest.get("slides",[])
            paths = [folder/"slides"/name for name in names]
            if manifest.get("locked"):
                self.continue_folder = folder
                self.home_continue.show_presentation(str(manifest.get("name",folder.name)),
                    f"{msg('{0} slides',manifest.get('count',0))}  ·  {short_time(manifest.get('edited_at',0))}", [folder/"project.json"], 0)
                self.home_continue.picture = self.locked_thumbnail(QSize(960,540))
                return folder
        if not paths:
            self.home_continue.show_presentation("", "", [], 0)
            return None
        self.continue_folder = folder
        modified = manifest.get("edited_at",(folder/"project.json").stat().st_mtime)
        at = max(0,min(self.last_pages.get(folder.name,0),len(paths)-1))
        self.home_continue.show_presentation(str(manifest.get("name",folder.name)),
            f"{msg('{0} slides',len(paths))}  ·  {short_time(modified)}", paths, at)
        return folder

    def continue_at(self, number):
        folder = self.continue_folder
        if folder is None or not (folder/"project.json").is_file():
            self.refresh_recent_activity()
            return
        self.open_home_project(folder)
        if self.active_project_path == folder and number != self.design_index and number < len(self.design_pages):
            self.show_design_page(number)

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
