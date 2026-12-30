"""Builds the slide editor page and styles its studio controls."""
from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    QTimer,
    QVariantAnimation,
    Qt,
)
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpacerItem,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from app import pro
from app.core import (
    DASHES,
    LINES,
    PENS,
    SHAPE_GROUPS,
    SHAPES,
    UiMessage,
    localized_widget,
    msg,
    presentation_menu,
    set_caption,
)
from app.graphics import music_action_icon, page_tool_icon, workshop_icon
from app.widgets.common import CanvasSurface, FrostedSidebar, StudioBackdrop, ToggleSwitch, studio_tool
from app.widgets.media import SlideMotion, VideoTransport
from app.widgets.canvas import SlideCanvas
from app.widgets.inspector_controls import SliderField, inspector_icon
from app.widgets.panels import FontPicker, LayerList, SlideStrip, SlideThumbDelegate, TypographySizeBox
from app.widgets.value_bar import ValueBar


class EditorPageMixin:
    def import_dropped_media(self, paths, position):
        """Files dropped on the slide: pictures, videos and code where they land, music for the slide."""
        from pathlib import Path
        from app.core import IMAGE_EXTENSIONS, MOTION_SUFFIXES, VIDEO_SUFFIXES
        from app.code_colours import SUFFIXES as CODE_SUFFIXES
        from app.models import SUFFIXES as MODEL_SUFFIXES
        from app.table_data import OLD_SUFFIXES as OLD_TABLE_SUFFIXES, SUFFIXES as TABLE_SUFFIXES
        from app.widgets.music_edit import SlidePlaylist
        x, y = self.slide_canvas.scene_position(position)
        audio_extensions = SlidePlaylist.extensions - VIDEO_SUFFIXES - MOTION_SUFFIXES
        for filename in paths:
            path = Path(filename)
            if not path.is_file():
                continue
            if path.suffix.lower() in (".shineup", ".pptx", ".pdf"):
                self.open_dropped_presentations([str(path)])
            elif path.suffix.lower() in audio_extensions:
                self.design_pages[self.design_index]["slide_audio"] = {"name": path.name, "path": str(path)}
                self.refresh_music_badge()
                self.save_recovery_copy()
            elif path.suffix.lower() in TABLE_SUFFIXES | OLD_TABLE_SUFFIXES:
                self.import_table_file(str(path), (x, y))
            elif path.suffix.lower() in MODEL_SUFFIXES:
                self.add_model(str(path), (x, y))
            elif path.suffix.lower() in CODE_SUFFIXES:
                self.drop_code_file(str(path), x, y)
            elif path.suffix.lower() in IMAGE_EXTENSIONS | MOTION_SUFFIXES:
                if self.slide_canvas.add_image(str(path)):
                    item = self.slide_canvas.items[self.slide_canvas.selected]
                    item["x"] = max(0, min(self.slide_canvas.slide_w - item["w"], int(x - item["w"] / 2)))
                    item["y"] = max(0, min(self.slide_canvas.slide_h - item["h"], int(y - item["h"] / 2)))
                    self.slide_canvas.update()
                    self.queue_thumbnail()
        self.refresh_layer_list()

    def build_create_slide_page(self):
        page = StudioBackdrop()
        page.setObjectName("createSlidePage")
        self.designer_page = page

        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QVBoxLayout()

        self.slide_background = QColor("#172B43")

        header.setContentsMargins(0, 0, 0, 0)
        header.setAlignment(Qt.AlignmentFlag.AlignTop)
        header.setSpacing(10)
        header_host = self.studio_header = QWidget()
        header_host.setObjectName("studioHeader")
        header_host.setFixedHeight(36)
        header_grid = QGridLayout(header_host)
        header_grid.setContentsMargins(0, 0, 0, 0)
        header_grid.setHorizontalSpacing(10)
        header_grid.setVerticalSpacing(0)
        header_grid.setColumnStretch(0, 1)
        header_grid.setColumnStretch(1, 0)
        header_grid.setColumnStretch(2, 1)
        header_grid.setColumnStretch(3, 0)
        self.workshop_clip = QWidget(header_host)
        self.workshop_clip.setObjectName("workshopClip")
        self.workshop_clip.setStyleSheet("QWidget#workshopClip {background:transparent;border:0;}")
        self.workshop_clip.setFixedSize(568,150)
        self.workshop_clip.hide()
        self.workshop_motion = QVariantAnimation(self)
        self.workshop_motion.setDuration(610)
        self.workshop_motion.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.workshop_motion.valueChanged.connect(self.shape_workshop)
        self.workshop_width = 258
        self.right_header_panel = QWidget(header_host)
        self.right_header_panel.setObjectName("studioHeaderTools")
        right_header_layout = QVBoxLayout(self.right_header_panel)
        right_header_layout.setContentsMargins(0,0,0,0)
        right_header_layout.setSpacing(6)
        self.context_bar = QFrame(self.right_header_panel)
        self.context_bar.setObjectName("inspectorSection")
        context_layout = QVBoxLayout(self.context_bar)
        context_layout.setContentsMargins(0,0,0,0)
        context_layout.setSpacing(10)
        context_layout.setAlignment(Qt.AlignTop)
        self.context_title = QLabel()
        self.context_title.setObjectName("inspectorTitle")
        context_layout.addLayout(header)
        self.artwork_swatches = QWidget()
        self.artwork_swatches.setObjectName("contextField")     # no box behind the swatches
        self.artwork_row = QHBoxLayout(self.artwork_swatches)
        self.artwork_row.setContentsMargins(0,0,0,0)
        self.artwork_row.setSpacing(4)
        header.insertWidget(0,self.artwork_swatches,0,Qt.AlignTop)
        self.artwork_swatches.hide()
        # Every action row of the panel: same height, an icon in the ink colour, text on the left.
        self._inspector_icons = []

        def action_row(button, icon_kind):
            button.setObjectName("inspectorAction")
            button.setFixedHeight(40)
            button.setIconSize(QSize(20,20))
            if icon_kind:
                self._inspector_icons.append((button, icon_kind))
            return button

        self.swap_button = self.make_button(msg("Swap images"),"secondary",self.swap_images)
        action_row(self.swap_button, "swap")
        header.addWidget(self.swap_button)
        self.swap_button.hide()
        # Pictures: Crop, and beside it PowerPoint's crop choices.
        self.crop_row = QWidget()
        self.crop_row.setObjectName("contextField")
        crop_line = QHBoxLayout(self.crop_row)
        crop_line.setContentsMargins(0,0,0,0)
        crop_line.setSpacing(4)
        self.crop_button = self.make_button(msg("Crop"),"secondary",lambda: self.slide_canvas.start_crop())
        action_row(self.crop_button, "crop")
        self.crop_more = QPushButton("▾")
        self.crop_more.setObjectName("inspectorAction")
        self.crop_more.setFixedSize(40,40)
        self.crop_more.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self.crop_more,"setToolTip",msg("Crop"))
        self.crop_more.clicked.connect(self.show_crop_menu)
        crop_line.addWidget(self.crop_button,1)
        crop_line.addWidget(self.crop_more)
        header.addWidget(self.crop_row)
        self.crop_row.hide()
        self.cutout_button = self.make_button(msg("Remove background"),"secondary",self.cut_out_picture)
        action_row(self.cutout_button, "cutout")
        header.addWidget(self.cutout_button)
        self.cutout_button.hide()
        self.context_color = self.make_button(msg("Color"),"secondary",self.pick_tool_color)
        action_row(self.context_color, None)
        header.addWidget(self.context_color)
        # While a pen is in hand its colours and sizes are on the pen itself: say so here.
        self.pen_hint = localized_widget(QLabel, msg("Tap the pen again for its colours, size and opacity."))
        self.pen_hint.setObjectName("inspectorHint")
        self.pen_hint.setWordWrap(True)
        header.addWidget(self.pen_hint)
        self.pen_hint.hide()
        self.chart_data_button = self.make_button(msg("Edit chart data"),"secondary",self.edit_selected_chart)
        action_row(self.chart_data_button, "chart")
        header.addWidget(self.chart_data_button)
        self.chart_data_button.hide()
        self.chart_kind_button = self.make_button(msg("Chart type"),"secondary",self.open_chart_kinds)
        action_row(self.chart_kind_button, "chart-pie")
        header.addWidget(self.chart_kind_button)
        self.chart_kind_button.hide()
        self.poll_button = self.make_button(msg("Edit poll…"),"secondary",lambda: self.edit_canvas_poll())
        action_row(self.poll_button, "poll")
        header.addWidget(self.poll_button)
        self.poll_button.hide()
        self.table_panel = self.build_table_panel()
        header.addWidget(self.table_panel)
        self.table_panel.hide()
        header.addWidget(self.build_countdown_panel())
        self.countdown_panel.hide()
        header.addWidget(self.build_model_panel(action_row))
        header.addWidget(self.build_icon_panel(action_row))
        header.addWidget(self.build_formula_button(action_row))
        header.addWidget(self.build_wheel_button(action_row))
        header.addWidget(self.build_cloud_button(action_row))
        header.addWidget(self.build_diagram_button(action_row))
        header.addWidget(self.build_video_panel(action_row))
        header.addWidget(self.build_code_panel())
        header.addWidget(self.build_web_panel(action_row))
        self.camera_panel = None
        if pro.there():
            self.camera_panel = pro.part("camera_panel").CameraPanel(self, action_row)
            header.addWidget(self.camera_panel)
            self.camera_panel.hide()
        self.context_controls = {}
        for field,caption in (("opacity","Opacity"),("soft_edge","Soft edges"),("thickness","Thickness"),("dash","Line style")):
            group = QWidget()
            group.setObjectName("contextField")
            layout = QVBoxLayout(group)
            layout.setContentsMargins(0,2,0,2)
            layout.setSpacing(5)
            if field=="dash":
                label = localized_widget(QLabel,msg(caption))
                label.setObjectName("sectionTitle")
                layout.addWidget(label)
                control = QComboBox()
                control.setFixedHeight(34)
            else:
                control = SliderField(caption, 0 if field in ("opacity","soft_edge") else 1, 100,
                                      "%" if field in ("opacity","soft_edge") else " px")
            if field=="dash":
                for style in DASHES:
                    control.addItem(msg(style),style)
                    control.setItemData(control.count()-1,style,Qt.ItemDataRole.UserRole+1)
                control.currentIndexChanged.connect(lambda _: self.change_tool_property("dash",self.context_controls["dash"][1].currentData()))
            else:
                control.valueChanged.connect(lambda value,key=field: self.change_tool_property(key,value))
            layout.addWidget(control)
            self.context_controls[field] = group, control
            header.addWidget(group)
            group.hide()
        self.arrange_button = action_row(self.make_button(msg("Align"),"secondary",self.open_arrange_menu), "align")
        header.addWidget(self.arrange_button)
        self.group_button = action_row(self.make_button(msg("Group"),"secondary",self.toggle_active_group), "group")
        header.addWidget(self.group_button)
        self.movable_row = QWidget()
        self.movable_row.setObjectName("contextField")
        line = QHBoxLayout(self.movable_row)
        line.setContentsMargins(8,9,8,9)
        words = localized_widget(QLabel,msg("Can be moved in the show"))
        words.setWordWrap(True)
        self.movable_switch = ToggleSwitch(msg("Can be moved in the show"))
        self.movable_switch.clicked.connect(lambda on: self.slide_canvas.set_movable(self.movable_chosen(),on))
        line.addWidget(words,1)
        line.addWidget(self.movable_switch)
        header.addWidget(self.movable_row)
        self.movable_row.hide()
        self.arrange_button.hide()
        self.group_button.hide()
        self.build_shape_effects(context_layout)
        self.context_color.hide()
        self.preview_button = self.make_button(msg("Preview"),"secondary",self.preview_design)
        self.preview_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.preview_button.setFixedSize(104,32)
        # Presentation-wide tools that are used now and then live behind "⋯" (and in the Slide menu).
        self.deck_tools_button = QToolButton()
        self.deck_tools_button.setObjectName("deckToolsButton")
        self.deck_tools_button.setText("⋯")
        self.deck_tools_button.setFixedSize(34,32)
        set_caption(self.deck_tools_button,"setToolTip",msg("More tools"))
        set_caption(self.deck_tools_button,"setAccessibleName",msg("More tools"))
        deck_menu = presentation_menu(self.deck_tools_button)
        for title,action in self.deck_tool_entries():
            if title is None:
                deck_menu.addSeparator()
                continue
            entry = deck_menu.addAction(str(msg(title)))
            set_caption(entry,"setText",msg(title))
            entry.triggered.connect(lambda checked=False,fn=action:fn())
        self.deck_tools_button.setMenu(deck_menu)
        self.deck_tools_button.setPopupMode(QToolButton.InstantPopup)
        # Undo / redo for the slide being designed: one tap takes back an unwanted shape or line.
        self.undo_button = QToolButton()
        self.redo_button = QToolButton()
        for button,name,key,action in ((self.undo_button,"undoButton","Undo",self.undo_design),
                                       (self.redo_button,"redoButton","Redo",self.redo_design)):
            button.setObjectName(name)
            button.setFixedSize(40,32)
            button.setAutoRepeat(True)
            button.setAutoRepeatDelay(450)
            button.setAutoRepeatInterval(140)
            set_caption(button,"setToolTip",msg(key))
            set_caption(button,"setAccessibleName",msg(key))
            button.clicked.connect(action)
        self.history_watch = QTimer(self)
        self.history_watch.setInterval(250)
        self.history_watch.timeout.connect(self.refresh_history_buttons)
        self.history_watch.start()
        # The window's top line carries these beside the tabs (see editor_chrome); a window without that
        # line keeps them in a row of their own over the slide.
        in_top_line = hasattr(self, "tab_strip") and hasattr(self, "tab_row")
        if not in_top_line:
            actions = QHBoxLayout()
            actions.setContentsMargins(0,0,0,0)
            actions.setSpacing(6)
            actions.addStretch()
            actions.addWidget(self.undo_button)
            actions.addWidget(self.redo_button)
            actions.addSpacing(4)
            actions.addWidget(self.preview_button)
            actions.addWidget(self.deck_tools_button)
            actions.addWidget(self.project_save_button)
            actions.addWidget(self.export_button)
            right_header_layout.addLayout(actions)
        # The slide's own commands and the view's, over the slide's left edge.
        menus = QWidget(header_host)
        menus.setObjectName("studioHeaderTools")
        menu_row = QHBoxLayout(menus)
        menu_row.setContentsMargins(0,0,0,0)
        menu_row.setSpacing(6)
        self.editor_menu_buttons = []
        for title,menu in (("Slide",self.slide_menu),("View",self.view_menu)):
            button = QToolButton()
            button.setObjectName("editorMenu")
            button.setFixedHeight(32)
            set_caption(button,"setText",msg(title))
            button.setMenu(menu)
            button.setPopupMode(QToolButton.InstantPopup)
            button.setCursor(Qt.PointingHandCursor)
            if not in_top_line:
                menu_row.addWidget(button)
            self.editor_menu_buttons.append(button)
        header_grid.addWidget(menus,0,0,Qt.AlignLeft|Qt.AlignTop)
        header_grid.addWidget(self.right_header_panel,0,3,Qt.AlignRight|Qt.AlignTop)
        if in_top_line:
            from app.window.editor_chrome import install_editor_chrome
            self.preview_button.setFixedSize(QSize(16777215, 32))
            self.preview_button.setMinimumWidth(0)
            install_editor_chrome(self, self.editor_menu_buttons, (self.undo_button, self.redo_button),
                                  (self.preview_button, self.deck_tools_button, self.project_save_button,
                                   self.export_button),
                                  (self.preview_button, self.project_save_button, self.export_button))

        workspace = QHBoxLayout()
        workspace.setSpacing(0)
        # The side panels float: set in from the window's edges, the slide between them with room to breathe.
        workspace.setContentsMargins(12, 6, 12, 12)

        tools_panel = FrostedSidebar(page)
        tools_panel.side = "right"
        tools_panel.setObjectName("studioGlass")
        tools_panel.setFixedWidth(self.TOOLS_WIDTH)
        self.tools_panel = tools_panel
        tools_layout = QVBoxLayout(tools_panel)
        tools_layout.setContentsMargins(14, 6, 12, 12)
        tools_layout.setSpacing(8)

        # INSERT BAR: one labelled row for everything that adds content to the slide.
        from app.widgets.tool_dock import ToolDock
        self.bottom_dock = ToolDock(page)
        dock_layout = QHBoxLayout(self.bottom_dock)
        dock_layout.setContentsMargins(*ToolDock.margins())
        dock_layout.setSpacing(2)
        self.bottom_dock.setFixedHeight(52 + sum(ToolDock.margins()[1::2]))
        self.dock_dividers = []

        def divider():
            line = QFrame()
            line.setObjectName("dockDivider")
            line.setFixedSize(1, 30)
            dock_layout.addSpacing(6)
            dock_layout.addWidget(line, 0, Qt.AlignVCenter)
            dock_layout.addSpacing(6)
            self.dock_dividers.append(line)
        self.dock_tools = []
        self.pen_buttons = {}
        self.insert_buttons = {}

        def insert_button(key, caption, callback=None):
            button = QToolButton()
            button.setObjectName("insertButton")
            set_caption(button,"setText",msg(caption))
            set_caption(button,"setToolTip",msg(caption))
            set_caption(button,"setAccessibleName",msg(caption))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIconSize(QSize(22,22))
            button.setFixedHeight(52)
            button.setMinimumWidth(54)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            if callback:
                button.clicked.connect(callback)
            self.insert_buttons[key] = button
            dock_layout.addWidget(button)
            return button

        def tool_menu(button, options, pens=False):
            menu = presentation_menu(button)
            grid_host = QWidget()
            grid_host.setObjectName("insertToolGrid")
            grid = QGridLayout(grid_host)
            grid.setContentsMargins(8,8,8,8)
            grid.setSpacing(4)
            columns, places = 4, {}
            if options is SHAPES:
                columns, row = 14, 0
                for title,kinds in SHAPE_GROUPS:
                    heading = localized_widget(QLabel,msg(title))
                    heading.setObjectName("actionButtonsHeading")
                    grid.addWidget(heading,row,0,1,columns)
                    places.update({kind:(row+1+n//columns,n%columns) for n,kind in enumerate(kinds)})
                    row += 1 + (len(kinds)+columns-1)//columns
            for n,(kind,symbol) in enumerate(options.items()):
                tool = QToolButton()
                tool.setText(symbol)
                set_caption(tool,"setToolTip",msg(kind.title()))
                set_caption(tool,"setAccessibleName",msg(kind.title()))
                tool.setFixedSize(*((36,32) if places else (44,42)))
                tool.setIcon(workshop_icon("eraser:stroke" if kind == "eraser" else kind))
                tool.setIconSize(QSize(24,24) if places else QSize(28,28))
                tool.setCursor(Qt.CursorShape.PointingHandCursor)
                self.dock_tools.append((tool,kind))
                if pens:
                    tool.setCheckable(True)
                    self.pen_buttons[kind] = tool
                    tool.clicked.connect(lambda checked,name=kind:self.tap_pen(name,checked))
                else:
                    tool.clicked.connect(lambda _,name=kind:self.add_canvas_shape(name))
                tool.clicked.connect(menu.close)
                grid.addWidget(tool,*places.get(kind,(n//4,n%4)))
            if pens:
                # Saved signatures live with the pens: sign once, add it anywhere.
                signatures = localized_widget(QPushButton,msg("My signatures"))
                signatures.setObjectName("signaturesMenuButton")
                signatures.setIcon(workshop_icon("signature"))
                signatures.setIconSize(QSize(20,20))
                signatures.setCursor(Qt.CursorShape.PointingHandCursor)
                signatures.clicked.connect(menu.close)
                signatures.clicked.connect(lambda: self.open_signatures())
                self.signatures_button = signatures
                grid.addWidget(signatures,grid.rowCount(),0,1,4)
            if options is SHAPES:
                # Action buttons: ready keys that move through the show when clicked.
                heading = localized_widget(QLabel,msg("Action buttons"))
                heading.setObjectName("actionButtonsHeading")
                grid.addWidget(heading,grid.rowCount(),0,1,columns)
                row = grid.rowCount()
                from app.slide_links import ACTION_BUTTONS
                for column,(kind,form,word) in enumerate(ACTION_BUTTONS):
                    key = QToolButton()
                    key.setObjectName("actionButtonKey")
                    key.setText(str(form).format("").strip())
                    set_caption(key,"setToolTip",msg(word))
                    set_caption(key,"setAccessibleName",msg(word))
                    key.setFixedSize(80,30)
                    key.setCursor(Qt.CursorShape.PointingHandCursor)
                    key.clicked.connect(lambda _,name=kind:self.add_action_button(name))
                    key.clicked.connect(menu.close)
                    self.dock_tools.append((key,None))        # an action button shows its own sign
                    grid.addWidget(key,row,column*2,1,2)
            holder = QWidgetAction(menu)
            if options is SHAPES:
                from app.widgets.shape_scroll import ShapeScroll
                holder.setDefaultWidget(ShapeScroll(grid_host,menu))
            else:
                holder.setDefaultWidget(grid_host)
            menu.addAction(holder)
            button.setMenu(menu)
            button.setPopupMode(QToolButton.InstantPopup)

        # Left of the logo: what goes on the slide, then data. Right of it: what the audience takes part
        # in and hears, then what the chosen object does.
        insert_button("text","Text",self.arm_text_box)
        insert_button("code","Code",lambda: self.add_canvas_code())
        tool_menu(insert_button("shape","Shapes"),SHAPES)
        insert_button("icon","Icons",self.toggle_icon_drawer).setCheckable(True)
        insert_button("formula","Formula",self.add_canvas_formula)
        self.draw_menu_button = insert_button("draw","Drawing")
        self.draw_menu_button.setCheckable(True)
        tool_menu(self.draw_menu_button,PENS,pens=True)
        tool_menu(insert_button("line","Lines"),LINES)
        self.import_image_button = insert_button("media","Media")
        self.import_image_button.setMenu(self.media_menu(self.import_image_button))
        self.import_image_button.setPopupMode(QToolButton.InstantPopup)
        set_caption(self.import_image_button,"setToolTip",msg("Import media"))
        insert_button("model","3D model",self.choose_model)
        if pro.there():
            insert_button("camera","Camera",lambda: pro.part("camera_panel").place(self))
            set_caption(self.insert_buttons["camera"],"setToolTip",msg("{0}  ·  {1}",msg("Camera"),pro.MARK))
        divider()
        chart_button = insert_button("chart","Chart")
        chart_button.setMenu(self.chart_menu(chart_button))
        chart_button.setPopupMode(QToolButton.InstantPopup)
        insert_button("diagram","Diagram",self.add_canvas_diagram)
        table_button = insert_button("table","Table")
        table_button.setMenu(self.table_menu(table_button))
        table_button.setPopupMode(QToolButton.InstantPopup)
        # Room for the big bar's logo, which stands up into the middle of the bar while it rests on it.
        self.bottom_dock.hub = QSpacerItem(0, 0, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)
        dock_layout.addItem(self.bottom_dock.hub)
        insert_button("poll","Poll",self.add_canvas_poll)
        countdown_button = insert_button("countdown","Countdown")
        countdown_button.setMenu(self.countdown_menu(countdown_button))
        countdown_button.setPopupMode(QToolButton.InstantPopup)
        insert_button("wheel","Name wheel",self.add_canvas_wheel)
        insert_button("cloud","Word cloud",self.add_canvas_cloud)
        self.slide_music_button = insert_button("music","Music")
        music_menu = presentation_menu(self.slide_music_button)
        for caption,callback in (("Slide music",self.edit_slide_music),("Presentation music",self.edit_playlist)):
            entry = music_menu.addAction(str(msg(caption)))
            set_caption(entry,"setText",msg(caption))
            entry.triggered.connect(lambda checked=False,fn=callback:fn())
        self.slide_music_button.setMenu(music_menu)
        self.slide_music_button.setPopupMode(QToolButton.InstantPopup)
        set_caption(self.slide_music_button,"setToolTip",msg("Slide music"))
        divider()
        # How the selected object comes in: always on the bar (so it never jumps), usable once one is chosen.
        self.shape_effect_button = insert_button("animation","Animation",self.choose_shape_animation)
        self.shape_effect_button.setEnabled(False)
        # Where a click on the selected object goes during the show: a slide or a web page.
        self.link_button = insert_button("link","Link")
        from app.window.zoom_link import open_link_menu
        self.link_button.clicked.connect(lambda _=False: open_link_menu(self))
        insert_button("comment","Comment",lambda: self.new_comment())

        # RIGHT: INSPECTOR. "Properties" adjusts what is selected (or the slide); "Layers" lists objects.
        # The page switches sit at the left, side by side, like the document tabs above.
        from app.widgets.common import PanelTab, PanelTabRow
        tab_host = PanelTabRow(tools_panel)
        tab_host.setObjectName("inspectorTabRow")
        tab_row = QHBoxLayout(tab_host)
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.setSpacing(12)
        self.inspector_tabs = QButtonGroup(tools_panel)
        self.inspector_tabs.setExclusive(True)
        for number, caption in enumerate(("Properties", "Layers", "Comments")):
            tab = localized_widget(PanelTab, msg(caption))
            tab.setObjectName("inspectorTab")
            tab.setCheckable(True)
            tab.setFixedHeight(36)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            self.inspector_tabs.addButton(tab, number)
            tab_row.addWidget(tab)
        tab_row.addStretch(1)
        tools_layout.addWidget(tab_host)
        self.inspector_stack = QStackedWidget(tools_panel)
        self.inspector_stack.setObjectName("inspectorStack")
        tools_layout.addWidget(self.inspector_stack, 1)
        inspector_scroll = QScrollArea()
        inspector_scroll.setObjectName("inspectorScroll")
        inspector_scroll.setWidgetResizable(True)
        inspector_scroll.setFrameShape(QFrame.Shape.NoFrame)
        inspector_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.inspector_body = QWidget()
        self.inspector_body.setObjectName("inspectorBody")
        self.inspector_layout = QVBoxLayout(self.inspector_body)
        self.inspector_layout.setContentsMargins(2, 6, 6, 6)
        self.inspector_layout.setSpacing(14)
        inspector_scroll.setWidget(self.inspector_body)
        self.inspector_stack.addWidget(inspector_scroll)
        layer_panel = QWidget()
        layer_panel.setObjectName("studioLayersBody")
        layer_layout = QVBoxLayout(layer_panel)
        layer_layout.setContentsMargins(0, 4, 0, 0)
        self.inspector_stack.addWidget(layer_panel)
        self.inspector_stack.addWidget(self.build_comment_panel())
        self.inspector_tabs.idClicked.connect(self.show_inspector_page)
        self.inspector_tabs.button(0).setChecked(True)
        self.layer_list = LayerList()
        self.layer_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.layer_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.layer_list.customContextMenuRequested.connect(self.open_layer_menu)
        self.layer_list.deleteRequested.connect(lambda: self.slide_canvas.delete_selected())
        self.layer_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        set_caption(self.layer_list, 'setToolTip', msg('Drag to reorder layers'))
        self.layer_list.groupingRequested.connect(lambda ungroup:self.slide_canvas.group_selection(ungroup))
        self.layer_list.toggleRequested.connect(lambda idx:self.slide_canvas.toggle_selection(idx))
        self.layer_list.visibilityRequested.connect(self.toggle_layer_visibility)
        self.layer_list.reorderRequested.connect(self.reorder_canvas_layer)
        self.layer_list.setMinimumHeight(120)
        self.layer_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.layer_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.layer_list.setStyleSheet(
            "QListWidget { background: #161719; color: #f0f1f3;"
            " border: 1px solid #3f4042; border-radius: 9px; }"
            "QListWidget::item { padding: 6px; }"
            "QListWidget::item:selected { background: white; color: #232426; }"
        )
        self.layer_list.currentRowChanged.connect(self.select_canvas_layer)
        # A click on the row that is already marked counts as well: the object was perhaps chosen on the slide.
        self.layer_list.itemClicked.connect(lambda layer: None if self.slide_canvas.layer_held(layer.data(Qt.ItemDataRole.UserRole))
                                            else self.select_canvas_layer(self.layer_list.row(layer)))

        layer_actions = QHBoxLayout()
        layer_actions.setSpacing(2)
        self.layer_action_buttons = []
        for caption, callback in (("Duplicate", self.duplicate_canvas_object), ("Delete", self.delete_canvas_object)):
            button = self.make_button(msg(caption), "secondary", callback)
            button.setObjectName("layerAction")
            self.layer_action_buttons.append(button)
            layer_actions.addWidget(button)
        layer_actions.addStretch(1)
        layer_layout.addWidget(self.layer_list, 1)
        layer_layout.addLayout(layer_actions)

        preview_panel = CanvasSurface()
        self.preview_panel = preview_panel
        preview_panel.setObjectName("paperStage")

        self.slide_canvas = SlideCanvas()
        self.slide_canvas.edit_web = self.edit_web
        self.slide_canvas.has_room = self.room_for_models
        self.slide_canvas.layerLocked.connect(self.show_locked_layer)
        self.slide_canvas.setParent(preview_panel)
        preview_panel.canvas = self.slide_canvas
        self.slide_canvas.motion = SlideMotion(self.slide_canvas,alive=False)
        self.slide_canvas.motion.changed.connect(self.slide_canvas.editor_media_frame)
        self.slide_canvas.motion.failed.connect(lambda message:self.show_status(message,8000))
        self.editor_transport = VideoTransport(self.slide_canvas.motion,self.slide_canvas)
        self.video_panel.layout().insertWidget(0,self.editor_transport)
        self.slide_canvas.selectionChanged.connect(self.select_editor_video)
        self.slide_canvas.motion.tracksChanged.connect(lambda:self.select_editor_video(self.slide_canvas.selected))
        bar = preview_panel.music_badge = QFrame(page)
        bar.setObjectName("editorMusicBar")
        bar.setFixedHeight(32)
        bar.setStyleSheet("""
            QFrame#editorMusicBar {background:rgb(70,74,78);border-radius:10px;}
            QFrame#editorMusicBar QToolButton {background:transparent;color:white;border:0;padding:0;}
            QFrame#editorMusicBar QToolButton:hover {background:rgb(105,112,119);border-radius:6px;}
            QFrame#editorMusicBar QLabel {background:transparent;color:white;font-size:11px;}
        """)
        audio_row = QHBoxLayout(bar)
        audio_row.setContentsMargins(5,1,5,1)
        audio_row.setSpacing(4)
        note = QToolButton()
        note.setIcon(page_tool_icon(5))
        note.setIconSize(QSize(17,17))
        note.setFixedSize(22,21)
        set_caption(note,"setToolTip",msg("Slide music"))
        set_caption(note,"setAccessibleName",msg("Slide music"))
        note.clicked.connect(self.edit_slide_music)
        audio_row.addWidget(note)
        self.editor_track_label = QLabel()
        self.editor_track_label.setTextFormat(Qt.PlainText)
        self.editor_track_label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        audio_row.addWidget(self.editor_track_label,1)
        bar.hide()
        self.slide_canvas.imageRequested.connect(self.add_canvas_image)
        self.slide_canvas.chartRequested.connect(self.edit_chart)
        self.slide_canvas.pollRequested.connect(self.edit_canvas_poll)
        self.slide_canvas.countdownRequested.connect(self.edit_canvas_countdown)
        self.slide_canvas.iconRequested.connect(self.change_icon)
        self.slide_canvas.formulaRequested.connect(self.edit_canvas_formula)
        self.slide_canvas.wheelRequested.connect(self.edit_canvas_wheel)
        self.slide_canvas.cloudRequested.connect(self.edit_canvas_cloud)
        self.slide_canvas.diagramRequested.connect(self.edit_canvas_diagram)
        self.slide_canvas.placeRequested.connect(self.fill_diagram_place)
        self.slide_canvas.commentPressed.connect(self.choose_comment)
        self.slide_canvas.commentRequested.connect(self.new_comment)
        self.slide_canvas.selectionChanged.connect(self.refresh_comments)
        self.slide_canvas.trimRequested.connect(self.trim_canvas_video)
        self.slide_canvas.iconDropped.connect(self.drop_icon)
        self.slide_canvas.photoDropped.connect(self.drop_photo)
        self.slide_canvas.linkRequested.connect(lambda index: self.edit_canvas_link(index))
        self.slide_canvas.masterAction.connect(self.master_action)
        self.slide_canvas.setAcceptDrops(True)
        self.slide_canvas.mediaDropped.connect(self.import_dropped_media)
        self.slide_canvas.tablePasted.connect(self.paste_table)
        self.slide_canvas.linkPasted.connect(self.add_web_video)
        self.slide_canvas.backgroundRequested.connect(self.choose_slide_background)
        self.slide_canvas.slide_menu_handler = self.open_slide_area_menu
        self.slide_canvas.pair_host = self             # knows the slides before and after this one
        self.slide_canvas.backgroundImageRequested.connect(self.choose_background_image)
        self.slide_canvas.deleteRequested.connect(self.delete_canvas_object)
        self.slide_canvas.background = QColor(self.settings_default_color)
        self.slide_background = QColor(self.settings_default_color)
        self.slide_preview = self.slide_canvas

        center_column = QVBoxLayout()
        center_column.setContentsMargins(12, 10, 12, 8)
        center_column.setSpacing(8)
        if in_top_line:
            # The row over the slide is empty now: the slide has its room.
            header_host.setParent(page)
            header_host.hide()
            center_column.setContentsMargins(12, 12, 12, 8)
        else:
            center_column.addWidget(header_host)
        center_column.addWidget(preview_panel, 1)
        self.music_clearance = QWidget()
        self.music_clearance.setFixedHeight(bar.height()+5)
        self.music_clearance.hide()
        center_column.addWidget(self.music_clearance)
        self.design_pages = [self.blank_design_page()]
        self.design_index = 0
        self.page_renderer = SlideCanvas()
        self.page_renderer.setParent(page)
        self.page_renderer.hide()
        self.page_renderer.image_cache = self.slide_canvas.image_cache
        # FOOTER: insert bar in the middle, slide position and zoom on the right.
        footer = QGridLayout()
        footer.setContentsMargins(0,0,0,0)
        footer.setColumnStretch(0,1)
        footer.setColumnStretch(2,1)
        # The insert bar and the slide's place with the zoom stand on the big bar (see DockLift); the
        # page only keeps room for them here.
        self.dock_room = QWidget()
        self.dock_room.setFixedHeight(40)
        footer.addWidget(self.dock_room,0,1)
        from app.widgets.tool_dock import SINK
        # The slide's place at the left of the insert bar, the zoom at its right: the row stands balanced.
        def small_dock(name):
            dock = ToolDock(page)
            dock.setObjectName(name)
            dock.setFixedHeight(48)
            row = QHBoxLayout(dock)
            left, _top, right, _bottom = ToolDock.margins()
            # The buttons stay on the dock's flat top, clear of its round corners and the curve at its feet.
            row.setContentsMargins(left - 2, 10, right - 2, 10 + SINK)
            row.setSpacing(2)
            return dock, row
        self.editor_nav, nav_row = small_dock("editorNav")
        self.editor_zoom, zoom_row = small_dock("editorZoom")
        self.editor_status = self.editor_zoom          # older code asks for the one small dock by this name

        def status_button(name, caption, callback, width=26, row=None):
            button = QToolButton()
            button.setObjectName(name)
            set_caption(button,"setToolTip",msg(caption))
            set_caption(button,"setAccessibleName",msg(caption))
            button.setFixedSize(width, 28)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(callback)
            (row or nav_row).addWidget(button)
            return button

        def step_slide(direction):
            count = self.slide_strip.count()
            if count:
                self.slide_strip.setCurrentRow(max(0, min(count - 1, self.design_index + direction)))
        self.slide_step_buttons = [status_button("slideStep", "Previous slide", lambda: step_slide(-1))]
        self.slide_position_label = QLabel()
        self.slide_position_label.setObjectName("slidePosition")
        self.slide_position_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.slide_position_label.setMinimumWidth(44)
        nav_row.addWidget(self.slide_position_label)
        self.slide_step_buttons.append(status_button("slideStep", "Next slide", lambda: step_slide(1)))
        self.zoom_buttons = [
            status_button("zoomButton", "Zoom out", lambda: preview_panel.zoom_at(preview_panel.zoom / 1.2), row=zoom_row),
            status_button("zoomButton", "Fit to window", preview_panel.reset_zoom, 50, row=zoom_row),
            status_button("zoomButton", "Zoom in", lambda: preview_panel.zoom_at(preview_panel.zoom * 1.2), row=zoom_row)]
        self.zoom_label = self.zoom_buttons[1]
        preview_panel.zoomChanged.connect(self.refresh_zoom_label)
        self.refresh_zoom_label()
        self.slide_strip = SlideStrip()
        self.slide_strip.setFlow(QListWidget.Flow.TopToBottom)
        self.slide_strip.setWrapping(False)
        self.slide_strip.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.slide_strip.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.slide_strip.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.slide_strip.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.slide_strip.setIconSize(QSize(128,72))
        self.slide_strip.setItemDelegate(SlideThumbDelegate(self.slide_strip))
        self.slide_strip.itemDelegate().comments = self.comments_on
        self.slide_strip.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.slide_strip.setUniformItemSizes(True)
        self.slide_strip.setMouseTracking(True)
        self.slide_strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.slide_strip.setMinimumWidth(82)
        self.slide_strip.setStyleSheet("QListWidget{background:transparent;border:0;} QListWidget::item{padding:3px;border:2px solid transparent;border-radius:6px;} QListWidget::item:selected{background:#3d3e40;color:white;border-color:#97989a;}")
        self.slide_strip.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.slide_strip.customContextMenuRequested.connect(self.open_slide_menu)
        self.slide_strip.currentRowChanged.connect(self.switch_design_page)
        self.slide_strip.moved.connect(self.move_design_page)
        self.slide_strip.currentRowChanged.connect(self.refresh_slide_position)
        add_page = QToolButton()
        add_page.setText("+")
        set_caption(add_page,"setToolTip",msg("New slide"))
        set_caption(add_page,"setAccessibleName",msg("New slide"))
        add_page.setFixedSize(48,36)
        add_page.clicked.connect(self.insert_design_page)
        # The arrow beside "+" offers ready-made layouts in the presentation's theme.
        add_page.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        add_page.setMenu(self.layout_menu(add_page))
        self.add_page_button = add_page
        self.style_add_page_button(getattr(self, "_theme_is_light", False))

        center_column.addLayout(footer)
        from app.widgets.tool_dock import DockLift
        if hasattr(self, "nav_bar") and hasattr(self, "pages"):
            self.dock_lift = DockLift(self, page, preview_panel, self.dock_room,
                                      [(self.bottom_dock, "centre"), (self.editor_nav, "left"),
                                       (self.editor_zoom, "right")])
            self.dock_lift.restyle = self.restyle_docks
            for dock in (self.bottom_dock, self.editor_nav, self.editor_zoom):
                dock.recolour = self.dock_lift.place
        else:
            footer.addWidget(self.editor_nav,0,0,Qt.AlignLeft|Qt.AlignVCenter)
            footer.addWidget(self.bottom_dock,0,1,Qt.AlignCenter)
            footer.addWidget(self.editor_zoom,0,2,Qt.AlignRight|Qt.AlignVCenter)
        self.thumb_timer = QTimer(self)
        self.thumb_timer.setSingleShot(True)
        self.thumb_timer.setInterval(120)
        self.thumb_timer.timeout.connect(self.update_current_thumbnail)
        self.slide_canvas.previewChanged.connect(self.queue_thumbnail)
        self.rebuild_slide_strip()
        workspace.addLayout(center_column, 1)

        # LEFT: SLIDES (where every presentation app keeps them); layers go to the right.
        geometry_panel = FrostedSidebar(page)
        geometry_panel.setObjectName("studioGlass")
        geometry_panel.setFixedWidth(188)

        geometry_layout = QVBoxLayout(geometry_panel)
        geometry_layout.setContentsMargins(10, 12, 10, 12)
        geometry_layout.setSpacing(12)

        slides_heading = QHBoxLayout()
        slides_title = localized_widget(QLabel, msg("Slides"))
        slides_title.setObjectName("panelHeading")
        slides_heading.addWidget(slides_title, 1)
        self.all_text_button = QToolButton()
        self.all_text_button.setFixedSize(32,32)
        self.all_text_button.setIconSize(QSize(18,18))
        self.all_text_button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self.all_text_button,"setToolTip",msg("All text (Ctrl+F)"))
        set_caption(self.all_text_button,"setAccessibleName",msg("All text"))
        self.all_text_button.clicked.connect(lambda: self.open_all_text())
        slides_heading.addWidget(self.all_text_button)
        slides_heading.addWidget(add_page)
        geometry_layout.addLayout(slides_heading)
        geometry_layout.addWidget(self.slide_strip,1)

        workspace.insertWidget(0, geometry_panel)
        workspace.addWidget(tools_panel)

        # TOP: TEXT FORMATTING TOOLBAR
        # TYPOGRAPHY PANEL
        self.designer_page = page
        self.preview_panel = preview_panel

        # Text formatting is a vertical section of the inspector, shown while a text box is selected.
        toolbar = QFrame()
        toolbar.setObjectName("inspectorSection")
        toolbar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        toolbar_slot = toolbar
        toolbar_layout = QVBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        toolbar_layout.setSpacing(12)

        def field(caption, *widgets, stretch=None, parent_layout=None):
            """A labelled inspector row: caption above, controls side by side."""
            group = QVBoxLayout()
            group.setSpacing(5)
            if caption is not None:
                label = localized_widget(QLabel, caption if isinstance(caption, UiMessage) else msg(caption))
                label.setObjectName("sectionTitle")
                group.addWidget(label)
            line = QHBoxLayout()
            line.setSpacing(6)
            for n, widget in enumerate(widgets):
                if isinstance(widget, int):
                    line.addSpacing(widget)
                elif widget is None:
                    line.addStretch()
                else:
                    line.addWidget(widget, 1 if n == stretch else 0)
            group.addLayout(line)
            if parent_layout is not None:
                group.addStretch(1)              # two beside each other: their captions on one line
            (parent_layout or toolbar_layout).addLayout(group)
            return group

        presets = QToolButton(toolbar)
        presets.setText("Aa")
        presets.setFixedSize(40,34)
        set_caption(presets,"setToolTip",msg("Text styles"))
        set_caption(presets,"setAccessibleName",msg("Text styles"))
        presets.setPopupMode(QToolButton.InstantPopup)
        preset_menu = presentation_menu(presets)
        for caption,size,bold,italic in (
            ("Presentation title",76,True,False),("Subtitle",44,False,False),
            *((msg("Heading {0}",n),px,True,False) for n,px in enumerate((60,50,42,36,30,26),1)),
            ("Body text",30,False,False),("Caption",21,False,False),
            ("Quotation",34,False,True),("Footnote",16,False,False)):
            action = preset_menu.addAction(caption if isinstance(caption,UiMessage) else msg(caption))
            set_caption(action,"setText",caption if isinstance(caption,UiMessage) else msg(caption))
            action.triggered.connect(lambda checked=False,s=size,b=bold,i=italic:self.apply_type_preset(s,b,i))
        presets.setMenu(preset_menu)

        self.property_font = FontPicker()
        self.property_font.aboutToOpen.connect(self.finish_workshop_motion)
        self.property_font.setEditable(False)
        self.property_font.setMinimumHeight(34)
        self.property_font.setMinimumWidth(80)
        self.property_font.setCursor(Qt.CursorShape.PointingHandCursor)
        field('Font family', presets, self.property_font, stretch=1)

        self.property_size = TypographySizeBox()
        self.property_size.setRange(8, 1000)
        self.property_size.setValue(36)
        self.property_size.setSuffix(" px")
        self.property_size.setMinimumHeight(34)
        self.property_size.setFixedWidth(92)

        self.property_color_button = self.make_button(
            msg('Text color'), "secondary", self.choose_text_color
        )
        set_caption(self.property_color_button, 'setText', "A")
        self.property_color_button.setFixedSize(54,34)
        size_color = QHBoxLayout()
        size_color.setSpacing(14)
        field('Font size', self.property_size, parent_layout=size_color)
        # Its field takes the rest of the line: a label cut to its measured width loses its last letter at 150%.
        field("Text color", self.property_color_button, None, parent_layout=size_color)
        size_color.setStretch(1, 1)
        toolbar_layout.addLayout(size_color)

        self.property_bold = localized_widget(QPushButton, msg('Bold'))
        self.property_italic = localized_widget(QPushButton, msg('Italic'))
        self.property_underline = localized_widget(QPushButton, msg('Underline'))
        self.property_strikeout = localized_widget(QPushButton, msg('Strikethrough'))
        for button, symbol, css in ((self.property_bold, "B", "font-weight:bold;"),
                                    (self.property_italic, "I", "font-style:italic;"),
                                    (self.property_underline, "U", "text-decoration:underline;"),
                                    (self.property_strikeout, "S", "text-decoration:line-through;")):
            button.setCheckable(True)
            button.setObjectName("textEmphasisToggle")
            set_caption(button, "setToolTip", button._ui_captions["setText"])
            set_caption(button, "setText", symbol)
            button.setFixedSize(34, 34)
            button.setStyleSheet(css)

        self.property_alignment = "left"
        self.property_alignment_button = QPushButton()
        self.property_alignment_button.setObjectName("alignmentButton")
        self.property_alignment_button.setFixedSize(40, 34)
        self.property_alignment_button.setIconSize(QSize(24, 24))
        set_caption(self.property_alignment_button, 'setToolTip', msg("{0}: {1}", msg("Alignment"), msg("Left")))
        self.property_alignment_button.setIcon(
            self.make_alignment_icon("left")
        )
        self.property_alignment_button.clicked.connect(
            self.cycle_text_alignment
        )
        # High and low letters: of what is marked while writing, or of what is typed next.
        self.property_scripts = {}
        for kind, name, keys in (("up", "Superscript", "Ctrl++"), ("down", "Subscript", "Ctrl+=")):
            button = self.property_scripts[kind] = localized_widget(QPushButton, msg(name))
            button.setCheckable(True)
            button.setObjectName("textEmphasisToggle")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)       # the letters stay marked
            set_caption(button, "setText", "")
            set_caption(button, "setToolTip", msg("{0} ({1})", msg(name), keys))
            set_caption(button, "setAccessibleName", msg(name))
            button.setIconSize(QSize(20, 20))
            button.clicked.connect(lambda _=False, kind=kind: self.use_script(kind))
        self.slide_canvas.scriptChanged.connect(self.show_script)
        self.slide_canvas.looksChanged.connect(self.show_looks)
        self.slide_canvas.lookAsked.connect(self.look_by_key)
        for button in (self.property_bold, self.property_italic, self.property_underline, self.property_strikeout, self.property_color_button):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.refresh_script_icons()
        letters = QWidget()                        # six close together, so the panel stays as wide as it is
        letters.setObjectName("contextField")
        row = QHBoxLayout(letters)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(1)
        for button in (self.property_bold, self.property_italic, self.property_underline, self.property_strikeout,
                       *self.property_scripts.values()):
            button.setFixedSize(29, 34)
            row.addWidget(button)
        field('Style', letters, None, self.property_alignment_button)

        # Lists, as PowerPoint's Paragraph group has them: a toggle and its styles for each kind,
        # and the list level.
        def list_button(name, object_name="textEmphasisToggle", width=34, checkable=True):
            button = localized_widget(QPushButton, msg(name))
            button.setObjectName(object_name)
            set_caption(button, "setToolTip", msg(name))
            set_caption(button, "setText", "")
            button.setCheckable(checkable)
            button.setFixedSize(width, 34)
            button.setIconSize(QSize(22, 22))
            return button
        self.property_bullets = list_button("Bullets")
        self.property_bullets_more = list_button("Bullet styles", "alignmentButton", 16, False)
        self.property_numbering = list_button("Numbering")
        self.property_numbering_more = list_button("Numbering styles", "alignmentButton", 16, False)
        self.property_outdent = list_button("Decrease List Level", "alignmentButton", 34, False)
        self.property_indent = list_button("Increase List Level", "alignmentButton", 34, False)
        self.property_bullets.clicked.connect(self.toggle_bullets)
        self.property_numbering.clicked.connect(self.toggle_numbering)
        self.property_bullets_more.clicked.connect(self.show_bullet_menu)
        self.property_numbering_more.clicked.connect(self.show_numbering_menu)
        self.property_outdent.clicked.connect(lambda: self.change_list_level(-1))
        self.property_indent.clicked.connect(lambda: self.change_list_level(1))
        self.refresh_list_icons()
        field('Paragraph', self.property_bullets, self.property_bullets_more, 4, self.property_numbering,
              self.property_numbering_more, None, self.property_outdent, self.property_indent)

        def slider_field(caption, minimum, maximum, value, text, object_name=None):
            slider = ValueBar()
            slider.setRange(minimum, maximum)
            slider.setValue(value)
            slider.setMinimumHeight(22)
            if object_name:
                slider.setObjectName(object_name)
            value_label = localized_widget(QLabel, text)
            value_label.setObjectName("toolbarValuePill")
            value_label.setFixedWidth(52)
            value_label.setMinimumHeight(24)
            value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            field(caption, slider, value_label, stretch=0)
            return slider, value_label

        self.property_opacity, self.property_opacity_value = slider_field('Opacity', 0, 100, 100, "100%")
        (self.property_letter_spacing,
         self.property_letter_spacing_value) = slider_field('Letter spacing', -100, 500, 0, "0.0 px", "spacingSlider")
        (self.property_line_spacing,
         self.property_line_spacing_value) = slider_field('Line spacing', -150, 600, 0, "0.0 px", "spacingSlider")

        self.outline_button = QToolButton()
        self.outline_button.setFixedSize(34,28)
        self.outline_button.clicked.connect(self.choose_outline_color)
        set_caption(self.outline_button,"setAccessibleName",msg("Outline color"))
        field("Outline color", self.outline_button, None)
        self.outline_width, self.outline_value = slider_field("Outline width", 0, 20, 0, "")
        self.weight_slider, self.weight_value = slider_field("Font weight", 1, 9, 1, "")
        for key,slider in (("Outline width",self.outline_width),("Font weight",self.weight_slider)):
            set_caption(slider,"setAccessibleName",msg(key))
            slider.valueChanged.connect(lambda _:self.apply_text_properties())

        self.property_widgets = [
            self.property_font,
            self.property_size,
            self.property_color_button,
            self.property_bold,
            self.property_italic,
            self.property_underline,
            self.property_strikeout,
            self.property_opacity,
            self.property_opacity_value,
            self.property_letter_spacing,
            self.property_letter_spacing_value,
            self.property_line_spacing,
            self.property_line_spacing_value,
            self.property_alignment_button
        ]

        for widget in self.property_widgets:
            widget.setEnabled(False)

        # Font boyutu tek spinbox uzerinden kontrol edilir.
        self.property_size.valueChanged.connect(
            lambda value: self.apply_text_properties()
        )
        self.property_font.textActivated.connect(
            lambda family: self.apply_text_properties(font_family=family)
        )
        self.property_bold.toggled.connect(
            lambda checked: self.apply_look("bold", checked)
        )
        self.property_italic.toggled.connect(
            lambda checked: self.apply_look("italic", checked)
        )
        self.property_underline.toggled.connect(
            lambda checked: self.apply_look("underline", checked)
        )
        self.property_strikeout.toggled.connect(
            lambda checked: self.apply_look("strikeout", checked)
        )
        self.property_opacity.valueChanged.connect(
            lambda value: set_caption(self.property_opacity_value, 'setText', f"{value}%")
        )
        self.property_opacity.valueChanged.connect(
            lambda value: self.apply_text_properties()
        )
        self.property_letter_spacing.valueChanged.connect(
            lambda value: set_caption(self.property_letter_spacing_value, 'setText', 
                f"{value / 10:.1f} px"
            )
        )
        self.property_letter_spacing.valueChanged.connect(
            lambda value: self.apply_text_properties()
        )

        self.property_line_spacing.valueChanged.connect(
            lambda value: set_caption(self.property_line_spacing_value, 'setText', 
                f"{value / 10:.1f} px"
            )
        )
        self.property_line_spacing.valueChanged.connect(
            lambda value: self.apply_text_properties()
        )

        self.slide_canvas.selectionChanged.connect(
            self.refresh_text_properties
        )
        self.slide_canvas.selectionChanged.connect(
            self.sync_layer_selection
        )
        self.refresh_layer_list()

        for label in toolbar.findChildren(QLabel,"sectionTitle"):
            label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            label.setToolTip(label.text())
        self.toolbar_slot = toolbar_slot
        self.typography_toolbar = toolbar
        toolbar.hide()
        toolbar_slot.hide()

        # Nothing selected: the inspector offers the slide's own settings.
        self.slide_section = QWidget()
        self.slide_section.setObjectName("slideSection")
        slide_layout = QVBoxLayout(self.slide_section)
        slide_layout.setContentsMargins(0, 0, 0, 0)
        slide_layout.setSpacing(0)
        # The presentation's name, changed here as on its tab; Enter keeps it, Esc puts the old one back.
        from app.widgets.name_field import PresentationNameField
        name_caption = localized_widget(QLabel, msg("Presentation name"))
        name_caption.setObjectName("presentationNameCaption")
        name_caption.setContentsMargins(10, 0, 10, 4)
        slide_layout.addWidget(name_caption)
        self.presentation_name_field = PresentationNameField(self)
        slide_layout.addWidget(self.presentation_name_field)
        slide_layout.addSpacing(10)
        for caption, callback, icon_kind in (("Background", self.open_background_drawer, "background"),
                                             ("Background image", self.choose_background_image, "image"),
                                             ("Transition", self.open_transition_menu, "transition"),
                                             ("Slide settings", self.slide_options, "settings"),
                                             ("Slide music", self.edit_slide_music, "music"),
                                             ("Slide size", self.choose_slide_size, "size"),
                                             ("Presentation theme", self.choose_deck_palette, "theme")):
            button = action_row(self.make_button(msg(caption), "secondary", callback), icon_kind)
            slide_layout.addWidget(button)
            if icon_kind == "transition":
                self.transition_button = button
        self.inspector_layout.addWidget(self.context_title)
        self.inspector_layout.addWidget(self.slide_section)
        self.inspector_layout.addWidget(self.context_bar)
        self.inspector_layout.addWidget(toolbar)
        self.inspector_layout.addStretch()

        root.addLayout(workspace, 1)



        # SHINE UP - COMPLETE SLIDE DESIGNER THEME
        page.setStyleSheet("""
            QWidget#createSlidePage {
                background-color: #111214;
                color: #f0f1f3;
                font-family: "Segoe UI";
                font-size: 11px;
            }

            QWidget#createSlidePage QFrame#panel {
                background-color: #1d1e20;
                border: 1px solid #383b40;
                border-radius: 18px;
            }

            QWidget#createSlidePage QLabel {
                color: #e5e6e8;
                background: transparent;
            }

            QWidget#createSlidePage QLabel#sectionTitle {
                color: #b3b4b6;
                font-size: 10px;
                font-weight: 800;
                letter-spacing: 1.2px;
                padding-bottom: 3px;
            }

            QWidget#createSlidePage QLineEdit,
            QWidget#createSlidePage QTextEdit {
                background-color: #161719;
                color: #f0f1f3;
                border: 1px solid #3f4042;
                border-radius: 11px;
                padding: 10px 12px;
                selection-background-color: #ea3d14;
                font-size: 12px;
            }

            QWidget#createSlidePage QLineEdit:hover,
            QWidget#createSlidePage QTextEdit:hover {
                border: 1px solid #666769;
                background-color: #1d1e20;
            }

            QWidget#createSlidePage QLineEdit:focus,
            QWidget#createSlidePage QTextEdit:focus {
                border: 1px solid #ea3d14;
                background-color: #212224;
            }

            QWidget#createSlidePage QLineEdit::placeholder,
            QWidget#createSlidePage QTextEdit {
                selection-background-color: #ea3d14;
            }

            QWidget#createSlidePage QSpinBox,
            QWidget#createSlidePage QComboBox,
            QWidget#createSlidePage QFontComboBox {
                background-color: #1c1d1f;
                color: #f0f1f3;
                border: 1px solid #454648;
                border-radius: 10px;
                padding: 6px 10px;
                min-height: 22px;
                font-size: 11px;
                font-weight: 650;
            }

            QWidget#createSlidePage QSpinBox:hover,
            QWidget#createSlidePage QComboBox:hover,
            QWidget#createSlidePage QFontComboBox:hover {
                border: 1px solid #727375;
                background-color: #27282a;
            }

            QWidget#createSlidePage QSpinBox:focus,
            QWidget#createSlidePage QComboBox:focus,
            QWidget#createSlidePage QFontComboBox:focus {
                border: 1px solid #ea3d14;
            }

            QWidget#createSlidePage QComboBox::drop-down,
            QWidget#createSlidePage QFontComboBox::drop-down {
                border: none;
                width: 25px;
            }

            QWidget#createSlidePage QComboBox QAbstractItemView,
            QWidget#createSlidePage QFontComboBox QAbstractItemView {
                background-color: #222325;
                color: #f0f1f3;
                border: 1px solid #525355;
                selection-background-color: #ea3d14;
                selection-color: white;
                outline: none;
                padding: 5px;
            }

            QWidget#createSlidePage QSpinBox::up-button,
            QWidget#createSlidePage QSpinBox::down-button {
                background-color: #363739;
                border: none;
                width: 20px;
                margin: 3px;
                border-radius: 5px;
            }

            QWidget#createSlidePage QSpinBox::up-button:hover,
            QWidget#createSlidePage QSpinBox::down-button:hover {
                background-color: #ea3d14;
            }

            QWidget#createSlidePage QPushButton {
                border-radius: 10px;
                padding: 9px 14px;
                font-size: 10px;
                font-weight: 800;
                letter-spacing: 0.5px;
                min-height: 22px;
            }

            QWidget#createSlidePage QPushButton:hover {
                border: 1px solid #ea3d14;
            }

            QWidget#createSlidePage QPushButton:pressed {
                padding-top: 11px;
                padding-bottom: 7px;
            }

            QWidget#createSlidePage QPushButton:disabled {
                color: #737476;
                background-color: #262729;
                border: 1px solid #353638;
            }

            QWidget#createSlidePage QCheckBox {
                color: #e6e7e9;
                spacing: 7px;
                font-size: 11px;
                font-weight: 650;
                padding: 4px;
            }

            QWidget#createSlidePage QCheckBox::indicator {
                width: 17px;
                height: 17px;
                border-radius: 5px;
                background-color: #17181a;
                border: 1px solid #565759;
            }

            QWidget#createSlidePage QCheckBox::indicator:hover {
                border: 1px solid #ea3d14;
            }

            QWidget#createSlidePage QCheckBox::indicator:checked {
                background-color: #ea3d14;
                border: 1px solid #9fa0a2;
            }

            QWidget#createSlidePage QFrame#propertyFieldCard {
                background-color: #222325;
                border: 1px solid #3f4042;
                border-radius: 12px;
            }

            QWidget#createSlidePage QFrame#propertyFieldCard:hover {
                background-color: #2a2b2d;
                border: 1px solid #666769;
            }

            QWidget#createSlidePage QFrame#propertyFieldCard QLabel {
                color: #cdced0;
                font-size: 10px;
                font-weight: 800;
                letter-spacing: 0.8px;
            }

            QWidget#createSlidePage QLabel#designerHint {
                color: #939496;
                font-size: 9px;
                letter-spacing: 1px;
            }

            QFrame#floatingTypographyBar {
                background-color: #1d1e20;
                border: 1px solid #606163;
                border-radius: 15px;
            }

            QFrame#floatingTypographyBar QLabel {
                background: transparent;
                border: none;
                color: #c1c2c4;
            }

            QFrame#floatingTypographyBar QCheckBox {
                spacing: 4px;
                padding: 2px;
            }

            QFrame#floatingTypographyBar QPushButton {
                border-radius: 8px;
                padding: 4px;
                min-height: 20px;
            }

            QFrame#floatingTypographyBar QPushButton#textEmphasisToggle,
            QFrame#floatingTypographyBar QCheckBox#textStyleToggle {
                color: #e6e7e9;
                background-color: #27282a;
                border: 1px solid #454648;
                border-radius: 9px;
                padding: 5px 10px;
                spacing: 0px;
                font-size: 11px;
                font-weight: 750;
            }

            QFrame#floatingTypographyBar QPushButton#textEmphasisToggle:hover,
            QFrame#floatingTypographyBar QCheckBox#textStyleToggle:hover {
                background-color: #37383a;
                border: 1px solid #ea3d14;
            }

            QFrame#floatingTypographyBar QPushButton#textEmphasisToggle:checked,
            QFrame#floatingTypographyBar QCheckBox#textStyleToggle:checked {
                color: white;
                background-color: #ea3d14;
                border: 1px solid #9fa0a2;
            }

            QFrame#floatingTypographyBar QCheckBox#textEmphasisToggle::indicator,
            QFrame#floatingTypographyBar QCheckBox#textStyleToggle::indicator {
                width: 0px;
                height: 0px;
                image: none;
                border: none;
                background: transparent;
            }

            QFrame#floatingTypographyBar QLabel#toolbarValuePill {
                color: #f0f1f3;
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: 3px 5px;
                font-size: 10px;
                font-weight: 850;
            }

            QFrame#floatingTypographyBar QComboBox {
                padding-right: 27px;
            }

            QFrame#floatingTypographyBar QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 25px;
                border-left: 1px solid #515254;
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
                background: #343537;
            }

            QFrame#floatingTypographyBar QComboBox::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid #dadbdd;
            }
        """)

        # Keep the paper surround optically continuous through layout containers.
        page.setStyleSheet(page.styleSheet() + """
            QFrame#floatingTypographyBar > .QWidget, QFrame#floatingTypographyBar QLabel,
            QFrame#floatingTypographyBar QSpinBox QLineEdit, QFrame#designerToolDock QWidget#workshopGroup,
            QFrame#designerToolDock QStackedWidget, QFrame#designerToolDock QStackedWidget > QWidget,
            QWidget#studioHeader, QWidget#studioHeaderTools, QFrame#paperStage, QFrame#studioGlass, QWidget#studioLayersBody {
                background: transparent; border: none;
            }
            QWidget#createSlidePage QFrame#propertyFieldCard {
                background: rgba(36,38,47,170); border: 1px solid rgb(73,75,87); border-radius: 10px;
            }
            QWidget#createSlidePage QLabel#sectionTitle { color: rgb(220,222,224); }
            QFrame#floatingTypographyBar { background: rgb(40,41,50); border:0; }
        """)
        for sidebar in (tools_panel, geometry_panel):
            sidebar.setStyleSheet("""
                QLabel { color: rgb(230,234,245); background:transparent; }
                QPushButton,QToolButton { color:white;background:rgba(98,108,132,80);border:1px solid rgba(203,211,237,56);border-radius:9px;padding:4px; }
                QPushButton:hover,QToolButton:hover { background:rgba(143,149,155,112);border-color:rgb(244,165,146); }
                QFrame#propertyFieldCard { background:rgba(36,42,56,156);border:1px solid rgba(180,194,220,50);border-radius:11px; }
            """)
        self.layer_list.setStyleSheet("QListWidget {background:rgba(19,23,32,142);color:white;border:1px solid rgba(204,210,235,55);border-radius:10px;} QListWidget::item {padding:6px;} QListWidget::item:selected {background:white;color:rgb(27,30,38);}")
        for button in tools_panel.findChildren(QPushButton):
            if self.inspector_body.isAncestorOf(button) or button.objectName() == "inspectorTab":
                continue   # the inspector is styled as a whole by style_inspector
            button.setStyleSheet("QPushButton { color:rgb(231,232,233); background:rgb(52,55,58);"
                                 " border:1px solid rgb(81,87,92); border-radius:8px; padding:4px; }"
                                 "QPushButton:hover {background:rgb(70,74,78);border-color:rgb(154,160,166);}")
        self.layer_list.setStyleSheet("QListWidget {background:rgb(31,32,40);color:rgb(235,236,237);"
                                     "border:1px solid rgb(68,73,77);border-radius:10px;}"
                                     "QListWidget::item {padding:7px;}"
                                     "QListWidget::item:selected {background:white;color:rgb(34,36,38);}")
        return page

    def style_studio_actions(self,light):
        fill,ink,edge,hover = (("#f3f4f5","#363a40","#c9cdd2","#e5e8ea") if light else
                               ("#282a2d","#e2e8f0","#494c52","#323438"))
        if hasattr(self,"undo_button"):
            self.style_history_buttons(light)
        self.deck_tools_button.setStyleSheet(
            f"QToolButton {{background:{fill};color:{ink};border:1px solid {edge};border-radius:6px;padding:0;font-size:16px;font-weight:700;}}"
            f" QToolButton:hover {{background:{hover};}} QToolButton::menu-indicator {{image:none;width:0;}}")
        for button in self.editor_menu_buttons:
            button.setStyleSheet(f"QToolButton {{background:{fill};color:{ink};border:0;border-radius:6px;padding:0 12px;font:600 12px 'Segoe UI';}}"
                                 f" QToolButton:hover {{background:{hover};}} QToolButton::menu-indicator {{image:none;width:0;}}")
        dots = QPixmap(40,40)
        dots.fill(Qt.transparent)
        painter = QPainter(dots)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(ink))
        for x in (10,20,30):
            painter.drawEllipse(QPointF(x,20),2.6,2.6)
        painter.end()
        self.deck_tools_button.setText("")
        self.deck_tools_button.setIcon(QIcon(dots))
        self.deck_tools_button.setIconSize(QSize(20,20))
        for button,kind in ((self.preview_button,"preview"),(self.project_save_button,"save")):
            primary = kind=="save"
            button.setStyleSheet(f"QPushButton {{background:{'#ea3d14' if primary else fill};color:{'white' if primary else ink};border:1px solid {edge};border-radius:6px;padding:3px 10px;font-weight:600;}} QPushButton:hover {{background:{'#6f777e' if primary else hover};border-color:{edge};}} QPushButton:pressed {{background:{hover};color:{ink};}}")
            pix = QPixmap(48,48)
            pix.fill(Qt.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(2,2)
            color = QColor("white" if primary else ink)
            painter.setPen(QPen(color,1.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            if kind=="preview":
                path = QPainterPath(QPointF(7,4))
                path.lineTo(20,12)
                path.lineTo(7,20)
                path.closeSubpath()
                painter.fillPath(path,color)
            elif kind=="import":
                painter.drawLine(12,3,12,15)
                painter.drawLine(7,10,12,15)
                painter.drawLine(12,15,17,10)
                painter.drawRoundedRect(QRectF(3,17,18,4),1.5,1.5)
            else:
                painter.drawRoundedRect(QRectF(3,3,18,18),3,3)
                painter.drawRect(QRectF(7,3,9,6))
                painter.drawRoundedRect(QRectF(7,13,10,8),1,1)
            painter.end()
            icon = QIcon(pix)
            if primary:
                self.save_icon = icon
            button.setIcon(icon)
            if not hasattr(button,"press_motion"):
                button.setIconSize(QSize(19,19))
                motion = button.press_motion = QPropertyAnimation(button,b"iconSize",button)
                motion.setDuration(220)
                motion.setStartValue(QSize(19,19))
                motion.setKeyValueAt(0.35,QSize(15,15))
                motion.setEndValue(QSize(19,19))
                button.pressed.connect(lambda m=motion:self.pulse_studio_action(m))
        from app.window.editor_chrome import style_editor_chrome
        style_editor_chrome(self)

    def history_icon(self,color,forward):
        pix = QPixmap(48,48)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.scale(2,2)
        if forward:
            painter.translate(24,0)
            painter.scale(-1,1)
        painter.setPen(QPen(QColor(color),2,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        path = QPainterPath(QPointF(5,10))
        path.lineTo(14,10)
        path.cubicTo(18.5,10,21,12.8,21,16)
        path.cubicTo(21,19.2,18.5,21,14,21)
        path.lineTo(9,21)
        painter.drawPath(path)
        head = QPainterPath(QPointF(9,5.5))
        head.lineTo(4.5,10)
        head.lineTo(9,14.5)
        painter.drawPath(head)
        painter.end()
        return QIcon(pix)

    def style_history_buttons(self,light):
        fill,ink,edge,hover,faint = (("#f3f4f5","#363a40","#c9cdd2","#e5e8ea","#b3b8bf") if light else
                                     ("#282a2d","#e2e8f0","#494c52","#323438","#5d626a"))
        for button,forward in ((self.undo_button,False),(self.redo_button,True)):
            button.setStyleSheet(
                f"QToolButton {{background:{fill};border:1px solid {edge};border-radius:6px;padding:0;}}"
                f" QToolButton:hover {{background:{hover};}} QToolButton:pressed {{background:{edge};}}"
                f" QToolButton:disabled {{background:transparent;border-color:{hover if light else edge};}}")
            icon = QIcon()
            icon.addPixmap(self.history_icon(ink,forward).pixmap(48,48),QIcon.Normal)
            icon.addPixmap(self.history_icon(faint,forward).pixmap(48,48),QIcon.Disabled)
            button.setIcon(icon)
            button.setIconSize(QSize(20,20))

    def refresh_history_buttons(self):
        canvas = getattr(self,"slide_canvas",None)
        if canvas is None or not hasattr(self,"undo_button") or self.all_text_open():
            return
        self.undo_button.setEnabled(bool(canvas.undo_stack) or self.slide_to_bring_back())
        self.redo_button.setEnabled(bool(canvas.redo_stack))

    def undo_design(self):
        if self.all_text_open():
            return self.all_text_view.undo()
        canvas = self.slide_canvas
        if canvas.stroke_points or canvas.dragging or canvas.resizing:
            return
        if self.slide_to_bring_back():
            self.bring_back_slide()
        else:
            canvas.undo()
        self.refresh_history_buttons()

    def redo_design(self):
        if self.all_text_open():
            return self.all_text_view.redo()
        canvas = self.slide_canvas
        if canvas.stroke_points or canvas.dragging or canvas.resizing:
            return
        canvas.redo()
        self.refresh_history_buttons()

    def pulse_studio_action(self,motion):
        if self.settings.get("animations_enabled",True):
            motion.stop()
            motion.start()

    def style_editor_workspace(self, light):
        surface, field, ink, muted, edge, hover = (
            ("#f7f8f9", "#ffffff", "#30343b", "#626973", "#daddE2", "#e7e9ed") if light else
            ("#1b1d20", "#23262a", "#e2e6ec", "#a2a9b3", "#34383e", "#2e3238")
        )
        buttons = f"""
            QAbstractButton {{background:{field};color:{ink};border:1px solid {edge};border-radius:5px;padding:4px 8px;}}
            QAbstractButton:hover {{background:{hover};border-color:{muted};}}
            QAbstractButton:pressed {{background:{edge};}}
            QAbstractButton:checked {{background:{hover};border-color:#93999f;}}
        """
        for sidebar in self.create_page.findChildren(FrostedSidebar):
            for button in sidebar.findChildren(QPushButton) + sidebar.findChildren(QToolButton):
                if not self.inspector_body.isAncestorOf(button) and button.objectName() != "inspectorTab":
                    button.setStyleSheet(buttons)
            heading = sidebar.findChild(QToolButton, "layersHeading")
            if heading:
                heading.setStyleSheet(f"QToolButton {{color:{ink};background:transparent;border:0;text-align:left;font-weight:600;padding:0;}}")
            for button in getattr(self, "layer_action_buttons", []):
                if sidebar.isAncestorOf(button):
                    # Plain words under the list, like the actions in the Properties page.
                    button.setStyleSheet(f"QPushButton {{background:transparent;color:{muted};border:0;border-radius:3px;"
                                         f"padding:0 10px;min-height:28px;max-height:28px;font-size:12px;font-weight:400;}}"
                                         f" QPushButton:hover {{background:{hover};color:{ink};}}"
                                         f" QPushButton:pressed {{background:{edge};}}")
            for label in sidebar.findChildren(QLabel, "panelHeading"):
                label.setStyleSheet(f"color:{muted};background:transparent;font-weight:700;font-size:11px;")
            sidebar.update()
        accent = "#ea3d14" if light else "#ff7a52"
        self.layer_list.setStyleSheet(f"""
            QListWidget {{background:transparent;color:{ink};border:0;outline:0;font-size:12px;}}
        """)
        self.slide_strip.setStyleSheet(f"""
            QListWidget {{background:transparent;color:{muted};border:0;outline:0;}}
            QScrollBar:vertical {{background:transparent;width:6px;margin:4px 0 4px 0;}}
            QScrollBar::handle:vertical {{background:{edge};border-radius:3px;min-height:36px;}}
            QScrollBar::handle:vertical:hover,QScrollBar::handle:vertical:pressed {{background:{muted};}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;width:0;background:transparent;border:0;}}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
        """)
        from app.widgets.bar_colour import glow
        lit = glow(self).name()
        self.slide_strip.itemDelegate().set_colors(ink=ink, muted=muted, hover=hover, edge=edge, accent=lit)
        self.slide_strip.viewport().update()
        self._dock_ink = ink
        for button, kind in self.dock_tools:
            if kind == "eraser":
                kind = f"eraser:{self.slide_canvas.eraser_mode()}"
            if kind:
                button.setIcon(workshop_icon(kind, ink))
            button.setStyleSheet(f"QToolButton {{background:transparent;color:{ink};border:1px solid transparent;border-radius:6px;}}"
                                 f" QToolButton:hover {{background:{hover};}}"
                                 f" QToolButton:checked {{background:{hover};border-color:{lit};}}")
        if hasattr(self, "signatures_button"):
            self.signatures_button.setIcon(workshop_icon("signature", ink))
            self.signatures_button.setStyleSheet(
                f"QPushButton {{background:transparent;color:{ink};border:1px solid {edge};border-radius:7px;"
                f"min-height:34px;max-height:34px;padding:0 10px;font:600 12px 'Segoe UI';}}"
                f" QPushButton:hover {{background:{hover};border-color:{lit};}}")
        self._dock_theme = (light, surface, field, ink, muted, edge, hover)
        if hasattr(self, "dock_lift"):
            self.dock_lift.place()          # the big bar has new colours too
        self.restyle_docks()
        self.style_inspector(light, surface, field, ink, muted, edge, hover)
        if self.all_text_open():
            self.all_text_view.restyle()
        self.preview_panel.music_badge.setStyleSheet(f"""
            QFrame#editorMusicBar {{background:{surface};border:1px solid {edge};border-radius:5px;}}
            QToolButton,QLabel {{background:transparent;color:{ink};border:0;}}
            QToolButton:hover {{background:{hover};}}
        """)

    def restyle_docks(self):
        """The insert bar and the slide's place: in the big bar's colours while they stand on it, in the
        editor's own where they float."""
        theme = getattr(self, "_dock_theme", None)
        if theme is None:
            return
        from app.widgets.tool_dock import glyph_icon
        light, surface, field = theme[:3]

        def palette(bar):
            ink, muted, edge, hover = theme[3:]
            tint, tint_ink = (("rgba(98,104,110,0.13)", "#9d2c0f") if light else ("rgba(241,137,111,0.20)", "#fde1da"))
            faint = edge
            if bar:
                from app.widgets.bar_colour import blend
                css = lambda c: f"rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})"
                ink = QColor(bar["ink"]).name()
                muted = blend(bar["ink"], bar["top"], .2).name()
                edge = blend(bar["top"], bar["ink"], .22).name()
                faint = blend(bar["top"], bar["ink"], .38).name()
                over = QColor(bar["over"])
                hover = css(over)
                stronger = QColor(over)
                stronger.setAlphaF(min(1.0, over.alphaF() * 2.2))
                tint, tint_ink = css(stronger), ink
            return ink, muted, edge, faint, hover, tint, tint_ink
        for dock in (self.bottom_dock, self.editor_nav, self.editor_zoom):
            dock.set_colors(field if light else surface, theme[5], light)
        ink, muted, edge, faint, hover, tint, tint_ink = palette(self.bottom_dock.attached)
        self.bottom_dock.setStyleSheet(f"""
            QFrame#designerToolDock {{background:transparent;border:0;}}
            QFrame#dockDivider {{background:{edge};border:0;}}
            QToolButton#insertButton {{color:{muted};background:transparent;border:0;border-radius:11px;
                                       padding:5px 6px 4px 6px;font-size:11px;font-weight:600;}}
            QToolButton#insertButton:hover {{background:{hover};color:{ink};}}
            QToolButton#insertButton:pressed {{background:{tint};}}
            QToolButton#insertButton:checked,QToolButton#insertButton:open {{background:{tint};color:{tint_ink};}}
            QToolButton#insertButton:disabled {{color:{faint};}}
            QToolButton#insertButton::menu-indicator {{image:none;width:0;}}
        """)
        for key, icon in self.insert_icons(ink).items():
            if key in self.insert_buttons:           # the camera is there with the Pro part only
                self.insert_buttons[key].setIcon(icon)
        for dock in (self.editor_nav, self.editor_zoom):
            ink, muted, edge, faint, hover, tint, tint_ink = palette(dock.attached)
            dock.setStyleSheet(f"""
                QFrame#editorNav, QFrame#editorZoom {{background:transparent;border:0;}}
                QLabel#slidePosition {{color:{ink};background:transparent;font-size:12px;font-weight:600;}}
                QToolButton#zoomButton, QToolButton#slideStep {{color:{ink};background:transparent;border:0;
                                           border-radius:12px;font-size:12px;font-weight:600;}}
                QToolButton#zoomButton:hover, QToolButton#slideStep:hover {{background:{hover};}}
                QToolButton#zoomButton:pressed, QToolButton#slideStep:pressed {{background:{tint};}}
                QToolButton#zoomButton:disabled, QToolButton#slideStep:disabled {{color:{faint};}}
            """)
            kinds = ((zip(self.slide_step_buttons, ("back", "forward"))) if dock is self.editor_nav else
                     zip((self.zoom_buttons[0], self.zoom_buttons[2]), ("minus", "plus")))
            for button, kind in kinds:
                self.dock_glyph(button, kind, ink, faint)

    def dock_glyph(self, button, kind, ink, faint):
        """A small dock's back, forward, minus or plus, dimmed when it cannot be used."""
        from app.widgets.tool_dock import glyph_icon
        icon = QIcon()
        icon.addPixmap(glyph_icon(kind, ink).pixmap(16, 16), QIcon.Mode.Normal)
        icon.addPixmap(glyph_icon(kind, faint).pixmap(16, 16), QIcon.Mode.Disabled)
        button.setIcon(icon)
        button.setIconSize(QSize(16, 16))

    def insert_icons(self, ink):
        """Icons for the insert bar, drawn in one line style at 24px."""
        def draw(paint):
            pix = QPixmap(48, 48)
            pix.fill(Qt.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(2, 2)
            painter.setPen(QPen(QColor(ink), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            paint(painter)
            painter.end()
            return QIcon(pix)

        def text(p):
            p.drawLine(5, 5, 19, 5)
            p.drawLine(12, 5, 12, 20)
            p.drawLine(9, 20, 15, 20)

        def shape(p):
            p.drawRoundedRect(QRectF(3, 8, 11, 11), 2, 2)
            p.drawEllipse(QRectF(10, 3, 11, 11))

        def icon(p):
            from app.icon_library import drawing
            p.drawPath(drawing("star")[0])

        def draw_tool(p):
            p.drawLine(5, 19, 17, 7)
            p.drawLine(8, 21, 20, 9)
            p.drawLine(17, 7, 20, 9)
            p.drawLine(5, 19, 4, 22)
            p.drawLine(4, 22, 8, 21)

        def line(p):
            p.drawLine(4, 20, 20, 4)
            p.drawEllipse(QRectF(2.5, 18.5, 3, 3))
            p.drawEllipse(QRectF(18.5, 2.5, 3, 3))

        def chart(p):
            p.drawLine(4, 20, 20, 20)
            for x, top in ((6, 12), (11, 6), (16, 9)):
                p.drawRoundedRect(QRectF(x - 1.5, top, 3, 20 - top - 3), 1, 1)

        def media(p):
            p.drawRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
            path = QPainterPath(QPointF(4, 17))
            path.lineTo(9, 11)
            path.lineTo(13, 15)
            path.lineTo(15.5, 12.5)
            path.lineTo(20, 17)
            p.drawPath(path)
            p.drawEllipse(QRectF(14.5, 7.5, 3, 3))

        def model(p):
            # A cube seen from a corner.
            p.drawPolygon([QPointF(12, 2.8), QPointF(20, 7.2), QPointF(20, 16.6), QPointF(12, 21.2), QPointF(4, 16.6), QPointF(4, 7.2)])
            p.drawPolyline([QPointF(4, 7.2), QPointF(12, 11.8), QPointF(20, 7.2)])
            p.drawLine(QPointF(12, 11.8), QPointF(12, 21.2))

        def camera(p):
            p.drawRoundedRect(QRectF(2.5, 6.5, 13.5, 11), 1.5, 1.5)
            p.drawPolygon([QPointF(16, 11), QPointF(21.5, 7.6), QPointF(21.5, 16.4), QPointF(16, 13)])

        def animation(p):
            # A shape coming in from the left, with motion lines behind it.
            p.drawRoundedRect(QRectF(11, 6, 10, 12), 2.5, 2.5)
            p.drawLine(3, 9, 8, 9)
            p.drawLine(5, 12, 8, 12)
            p.drawLine(3, 15, 8, 15)

        def poll(p):
            # Three bars of a vote, and a phone corner.
            for top, width in ((5, 9), (10.5, 14), (16, 6)):
                p.drawRect(QRectF(3.5, top, width, 3.2))
            p.drawRoundedRect(QRectF(15.5, 13, 5.5, 8), 1.2, 1.2)

        def countdown(p):
            # A ring that has partly run out, with its hand.
            p.drawArc(QRectF(4, 5, 16, 16), 90 * 16, 270 * 16)
            p.drawPolyline([QPointF(12, 9), QPointF(12, 13), QPointF(14.8, 14.8)])
            p.drawLine(QPointF(9.8, 2.2), QPointF(14.2, 2.2))

        def wheel(p):
            # A wheel in six slices with its pointer on the right.
            p.drawEllipse(QPointF(10.8, 12), 8.3, 8.3)
            for x, y in ((8.3, 0), (4.15, 7.19), (-4.15, 7.19)):
                p.drawLine(QPointF(10.8 - x, 12 - y), QPointF(10.8 + x, 12 + y))
            p.drawPolyline([QPointF(22.6, 9.8), QPointF(20.2, 12), QPointF(22.6, 14.2)])

        def cloud(p):
            # A cloud with two lines of words in it.
            shape = QPainterPath(QPointF(6.6, 19))
            shape.cubicTo(1.2, 19, .6, 11.8, 5.6, 11)
            shape.cubicTo(5.6, 4.2, 14.2, 2.6, 16.2, 8.2)
            shape.cubicTo(22.4, 7.4, 24, 19, 17.4, 19)
            shape.closeSubpath()
            p.drawPath(shape)
            p.drawLine(QPointF(8.6, 12), QPointF(15, 12))
            p.drawLine(QPointF(7.4, 15.4), QPointF(11.4, 15.4))
            p.drawLine(QPointF(13.8, 15.4), QPointF(17, 15.4))

        def code(p):
            # </>
            p.drawPolyline([QPointF(7.5, 6.5), QPointF(2.5, 12), QPointF(7.5, 17.5)])
            p.drawPolyline([QPointF(16.5, 6.5), QPointF(21.5, 12), QPointF(16.5, 17.5)])
            p.drawLine(QPointF(13.7, 5), QPointF(10.3, 19))

        def table(p):
            p.drawRect(QRectF(3.5, 5, 17, 14))
            p.drawLine(QPointF(3.5, 9.7), QPointF(20.5, 9.7))
            p.drawLine(QPointF(3.5, 14.3), QPointF(20.5, 14.3))
            p.drawLine(QPointF(9.2, 5), QPointF(9.2, 19))
            p.drawLine(QPointF(14.8, 5), QPointF(14.8, 19))

        def diagram(p):
            # One box above two.
            p.drawRect(QRectF(8, 3.5, 8, 6))
            p.drawRect(QRectF(2.5, 14.5, 8, 6))
            p.drawRect(QRectF(13.5, 14.5, 8, 6))
            p.drawPolyline([QPointF(6.5, 14.5), QPointF(6.5, 12), QPointF(17.5, 12), QPointF(17.5, 14.5)])
            p.drawLine(QPointF(12, 9.5), QPointF(12, 12))

        def formula(p):
            # √x
            p.drawPolyline([QPointF(2.5, 13), QPointF(5, 12), QPointF(8.2, 19), QPointF(12, 5), QPointF(21.5, 5)])
            p.drawLine(QPointF(13.5, 10.5), QPointF(19.5, 18))
            p.drawLine(QPointF(19.5, 10.5), QPointF(13.5, 18))

        def link(p):
            # Two links of a chain.
            p.translate(12, 12)
            p.rotate(-45)
            p.drawRoundedRect(QRectF(-9, -3.5, 10, 7), 3.5, 3.5)
            p.drawRoundedRect(QRectF(-1, -3.5, 10, 7), 3.5, 3.5)

        def comment(p):
            # A speech bubble with two lines in it.
            p.drawPolygon([QPointF(3.5, 4.5), QPointF(20.5, 4.5), QPointF(20.5, 16.5), QPointF(11, 16.5), QPointF(6.5, 20.5),
                           QPointF(6.5, 16.5), QPointF(3.5, 16.5)])
            p.drawLine(QPointF(7.5, 8.7), QPointF(16.5, 8.7))
            p.drawLine(QPointF(7.5, 12.3), QPointF(13.5, 12.3))

        return {"comment": draw(comment), "text": draw(text), "shape": draw(shape), "icon": draw(icon), "draw": draw(draw_tool), "line": draw(line),
                "chart": draw(chart), "media": draw(media), "model": draw(model), "camera": draw(camera), "music": music_action_icon("slide", ink),
                "animation": draw(animation), "link": draw(link), "table": draw(table), "poll": draw(poll),
                "countdown": draw(countdown), "wheel": draw(wheel), "cloud": draw(cloud), "code": draw(code), "formula": draw(formula), "diagram": draw(diagram)}

    def deck_tool_entries(self):
        """Presentation-wide tools, shared by the "⋯" button and the Slide menu."""
        from app import pro
        from app.widgets.caption_window import available
        from app import vault
        from app.window.together_link import available as can_share
        return [*((("Edit together", self.share_together), (None, None)) if can_share() else ()),
                ("Slide master", self.open_slide_master), ("Show settings", self.show_settings),
                ("Match layouts", self.edit_master_layout), ("Slide versions", self.slide_versions),
                ("Version history", self.open_deck_history),
                ("Compare slides", self.compare_slides), (None, None),
                ("All text", self.open_all_text), ("Find and replace", self.deck_replace), ("Inspect presentation", self.inspect_deck),
                ("Contest results", self.contest_results), *((("Password", self.edit_password),) if vault.available() else ()), (None, None),
                *(((msg("{0}  ·  {1}", msg("Voice recording"), pro.MARK), self.record_narration),) if pro.there() else ()),
                *((("Live captions", self.caption_settings),) if available() else ()),
                ("Import presentation", self.import_presentation)]

    def caption_settings(self):
        """Set up, and the files fetched, before anyone is waiting for the show."""
        from app.widgets.caption_window import CaptionWindow
        dialog = CaptionWindow(self, self)
        dialog.exec()
        dialog.deleteLater()

    def refresh_zoom_label(self, zoom=None):
        zoom = self.preview_panel.zoom if zoom is None else zoom
        self.zoom_label.setText(f"{round(zoom * 100)}%")
        self.zoom_buttons[0].setEnabled(zoom > self.preview_panel.MIN_ZOOM)
        self.zoom_buttons[2].setEnabled(zoom < self.preview_panel.MAX_ZOOM)

    def refresh_slide_position(self, *_):
        if hasattr(self, "slide_position_label"):
            total = len(self.design_pages)
            here = min(self.design_index, total - 1)
            self.slide_position_label.setText(f"{here + 1} / {total}")
            set_caption(self.slide_position_label, "setToolTip", msg("Slide {0} of {1}", here + 1, total))
            for button, enabled in zip(getattr(self, "slide_step_buttons", ()), (here > 0, here < total - 1)):
                button.setEnabled(enabled)
        self.refresh_comments()

    def style_inspector(self, light, surface, field, ink, muted, edge, hover):
        """Right panel: tabs, section titles and controls in one calm, flat style: square fields with a
        thin edge, toggles without boxes, slim sliders."""
        from app.widgets.bar_colour import blend, glow
        accent = glow(self).name()
        accent_ink = blend(accent, "#16191d" if light else "#ffffff", .25).name()
        if self.inspector_tabs.buttons():
            row = self.inspector_tabs.buttons()[0].parentWidget()
            row.sheet = f"""
                QPushButton {{background:transparent;color:{muted};border:0;border-radius:0;
                              font-size:{{size}}px;font-weight:600;padding:0 2px;}}
                QPushButton:hover {{color:{ink};}}
                QPushButton:checked {{color:{ink};}}
            """
            row.fit()
            row.update()
        sheet = f"""
            QCheckBox, QRadioButton {{background:transparent;}}
            QScrollArea#inspectorScroll, QWidget#qt_scrollarea_viewport, QWidget#qt_scrollarea_vcontainer, QWidget#inspectorBody, QWidget#slideSection, QWidget#tablePanel {{background:transparent;border:0;}}
            QFrame#inspectorSection, QWidget#contextField {{background:transparent;border:0;}}
            QWidget {{color:{ink};}}
            QLabel {{background:transparent;color:{ink};border:0;}}
            QLabel#inspectorTitle {{color:{muted};font-size:13px;font-weight:600;padding:6px 0 0 8px;}}
            QLabel#presentationNameCaption {{font-size:13px;}}
            QLabel#sectionTitle {{color:{muted};font-size:12px;font-weight:500;padding:0;letter-spacing:0px;}}
            QLabel#toolbarValuePill,QLabel#fieldValue {{color:{ink};font-size:12px;font-weight:600;}}
            QLabel#inspectorHint {{color:{muted};font-size:12px;background:transparent;border:0;padding:4px 0;}}
            QPushButton,QToolButton,QComboBox,QSpinBox {{color:{ink};background:transparent;border:1px solid {edge};
                                                         border-radius:3px;padding:2px 6px;font-size:13px;}}
            QPushButton:hover,QToolButton:hover,QComboBox:hover,QSpinBox:hover {{background:{hover};border-color:{muted};}}
            QComboBox:focus,QSpinBox:focus {{border-color:{accent};}}
            QPushButton#secondary {{color:{ink};background:transparent;border:1px solid {edge};border-radius:3px;}}
            QPushButton#secondary:hover {{background:{hover};border-color:{muted};}}
            /* Toggles (bold, italic, alignment...) carry no box: a light square on hover, tinted when on. */
            QPushButton#textEmphasisToggle,QPushButton#alignmentButton {{color:{ink};background:transparent;border:0;border-radius:3px;}}
            QPushButton#textEmphasisToggle:hover,QPushButton#alignmentButton:hover {{background:{hover};}}
            QPushButton:checked,QPushButton#textEmphasisToggle:checked {{background:{hover};color:{accent_ink};border:0;}}
            QPushButton:disabled,QToolButton:disabled,QComboBox:disabled,QSpinBox:disabled {{color:{muted};}}
            QPushButton#shapeAnimationButton {{text-align:left;padding:0 8px;font-weight:400;font-size:14px;
                                               background:transparent;border:0;border-radius:3px;
                                               min-height:40px;max-height:40px;}}
            QPushButton#shapeAnimationButton:hover {{background:{hover};}}
            /* Actions read as a plain list: no boxes, a light row on hover. */
            QPushButton#inspectorAction {{text-align:left;padding:0 8px;font-weight:400;font-size:14px;
                                          background:transparent;border:0;border-radius:3px;
                                          min-height:40px;max-height:40px;}}
            QPushButton#inspectorAction:hover {{background:{hover};border:0;}}
            QPushButton#inspectorAction:pressed {{background:{edge};}}
            QComboBox {{min-height:28px;max-height:28px;border-radius:3px;padding:0 8px;}}
            QSpinBox {{min-height:28px;max-height:28px;}}
            QComboBox::drop-down {{background:transparent;border:0;width:22px;}}
            QComboBox::down-arrow {{image:none;border:0;width:0;height:0;}}
            QSpinBox::up-button,QSpinBox::down-button {{width:16px;border:0;background:transparent;}}
            QScrollBar:vertical {{background:transparent;width:8px;margin:0;}}
            QScrollBar::handle:vertical {{background:{edge};border-radius:4px;min-height:30px;}}
            QScrollBar::handle:vertical:hover {{background:{muted};}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{height:0;background:transparent;}}
        """
        for button, kind in self._inspector_icons:
            button.setIcon(inspector_icon(kind, ink, 20))
        self.inspector_stack.setStyleSheet("QStackedWidget#inspectorStack {background:transparent;border:0;}")
        self.inspector_stack.widget(0).setStyleSheet(sheet)
        self.countdown_panel.restyle()
        self.comment_panel.restyle()
        self.code_panel.restyle(light)
        self.typography_toolbar.setStyleSheet("")
        self.context_bar.setStyleSheet("")
