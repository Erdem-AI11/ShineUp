"""Live Control's page: the slide on air with every tool of the show under it, all slides on its left, what comes
next on its right. What the desk does with the slides themselves is in app/window/live.py."""
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QBoxLayout, QFrame, QHBoxLayout, QLabel, QListWidget, QPushButton,
                               QScrollArea, QSizePolicy, QTabWidget, QTextEdit, QVBoxLayout, QWidget)

from app.core import localized_widget, msg, presentation_menu, set_caption
from app.widgets.common import FrostedSidebar, ImageView, LiveSlideDelegate, SlideListWidget, real_size
from app.widgets.live_desk import AirSign, DeskBar, DeskKey, LiveHand
from app.widgets.media import OperatorNote

TOOLS = (("pen", "Pen", "Pen"), ("highlighter", "Highlighter", "Highlighter"),
         ("eraser", "Eraser", "Eraser"), ("undo", "Undo", "Undo"), ("laser", "Laser pointer", "Laser"),
         ("spotlight", "Spotlight", "Spotlight"), ("magnifier", "Magnifier", "Magnifier"),
         ("timer", "Stopwatch", "Stopwatch"), ("clear", "Clear drawings", "Clear"))
FULL = 16777215


class LiveDeskMixin:
    # ----- the page ---------------------------------------------------------------------------------
    def build_live_desk(self, central):
        root = self.live_root = QVBoxLayout(central)
        root.addWidget(self.build_desk_top())
        workspace = self.live_workspace = QHBoxLayout()
        workspace.addWidget(self.build_desk_shelf())
        workspace.addWidget(self.build_desk_stage(), 1)
        workspace.addWidget(self.build_desk_side())
        root.addLayout(workspace, 1)
        self.live_advance = QTimer(self)
        self.live_advance.setSingleShot(True)
        self.live_advance.timeout.connect(self.live_auto_advance)
        self.take_shortcuts = []
        for key in ("Return", "Enter"):
            shortcut = QShortcut(QKeySequence(key), central)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.take_prepared)
            self.take_shortcuts.append(shortcut)

    def build_desk_top(self):
        header = QFrame()
        header.setObjectName("header")
        row = QHBoxLayout(header)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.clock_summary = DeskKey("timer", "Timers", lambda: self.live_utilities.setCurrentIndex(1), "field", "Timers")
        self.clock_summary.setText("00:00")
        self.clock_switch = DeskKey("pause", "Pause", lambda: self.toggle_live_stopwatch(self.stopwatches[0]), "field")
        self.live_screen_offer = DeskKey("cast", "Audience screen", self.accept_live_screen_offer, "main", "Audience screen")
        self.live_screen_offer.hide()
        self.phone_key = DeskKey("phone", "Control with your phone", self.toggle_phone_remote, "field", checkable=True)
        # Where the audience sees the slides; can change during the talk (a TV connected late, a cable pulled).
        self.live_screen_button = DeskKey("screen", "Audience screen", None, "field", "Audience screen")
        self.live_screen_menu = presentation_menu(self.live_screen_button)
        self.live_screen_menu.aboutToShow.connect(self.fill_live_screen_menu)
        self.live_screen_button.menu = self.live_screen_menu
        self.live_screen_button.clicked.connect(lambda: self.drop_desk_menu(self.live_screen_menu, self.live_screen_button))
        self.more_key = DeskKey("more", "More", lambda: self.drop_desk_menu(self.live_menu(), self.more_key, True), "field")
        self.end_key = DeskKey("leave", "Exit presentation", self.leave_live, "field", "Exit presentation")
        row.addWidget(self.clock_summary)
        row.addWidget(self.clock_switch)
        row.addStretch(1)
        for part in (self.live_screen_offer, self.live_screen_button, self.phone_key, self.more_key):
            row.addWidget(part)
        row.addSpacing(10)
        row.addWidget(self.end_key)
        return header

    def build_desk_shelf(self):
        shelf = self.live_shelf = FrostedSidebar()
        shelf.setObjectName("slideShelf")
        shelf.setFixedWidth(180)
        column = QVBoxLayout(shelf)
        column.setContentsMargins(10, 8, 6, 8)
        column.setSpacing(6)
        heading = QHBoxLayout()
        title = localized_widget(QLabel, msg("Slides"))
        title.setObjectName("sectionTitle")
        heading.addWidget(title)
        heading.addStretch()
        self.add_button = DeskKey("plus", "Add slides", self.add_slides, side=18)
        self.add_button.setFixedHeight(30)
        heading.addWidget(self.add_button)
        column.addLayout(heading)
        slides = self.slide_list = SlideListWidget()
        slides.shown.connect(self.start_slide_icons)
        slides.setObjectName("liveQueue")
        slides.setItemDelegate(LiveSlideDelegate(slides))
        slides.setViewMode(QListWidget.ViewMode.IconMode)
        slides.setMovement(QListWidget.Movement.Snap)
        slides.setResizeMode(QListWidget.ResizeMode.Adjust)
        slides.setFlow(QListWidget.Flow.TopToBottom)
        slides.setWrapping(False)
        slides.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        slides.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        slides.setGridSize(QSize(150, 112))
        slides.setIconSize(QSize(134, 76))
        slides.currentRowChanged.connect(self.select_slide)
        slides.itemClicked.connect(lambda item: self.navigate_live(slides.row(item)))
        slides.orderChanged.connect(self.reorder_slides)
        slides.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        slides.customContextMenuRequested.connect(self.show_slide_context_menu)
        column.addWidget(slides, 1)
        return shelf

    def build_desk_stage(self):
        stage = self.live_stage = FrostedSidebar()
        stage.setObjectName("panel")
        column = self.live_program_layout = QVBoxLayout(stage)
        line = QHBoxLayout()
        self.air_sign = AirSign()
        self.counter = DeskKey(None, "Go to slide", None, "bare", "Go to slide")
        self.counter.setFixedHeight(30)
        self.counter.menu = presentation_menu(self.counter)
        self.counter.menu.aboutToShow.connect(self.fill_jump_menu)
        self.counter.clicked.connect(lambda: self.drop_desk_menu(self.counter.menu, self.counter))
        line.addWidget(self.air_sign, 1)
        line.addWidget(self.counter)
        column.addLayout(line)
        view = self.current_view = ImageView(msg("No slide selected"), bare=True)
        view.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        view.setMinimumHeight(60)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        view.customContextMenuRequested.connect(self.show_live_output_menu)
        # A click on a linked object on the live slide follows the link; a model is turned by hand.
        from app.slide_links import LinkClicks
        self.live_link_clicks = LinkClicks(self.follow_live_link, self)
        self.live_link_clicks.watch(view)
        self.live_hand = LiveHand(self)
        self.live_hand.watch(view)
        view.installEventFilter(self)
        column.addWidget(view, 1)
        # What the slide on air brings along (its video, music, countdown, wheel, contest), then the tools.
        tail = QWidget()
        self.live_tail = QVBoxLayout(tail)
        self.live_tail.setContentsMargins(0, 0, 0, 0)
        self.live_tail.setSpacing(6)
        from app.widgets.contest_strip import ContestStrip
        self.contest_strip = ContestStrip()
        self.live_tail.addWidget(self.contest_strip)
        self.live_tail.addWidget(self.build_desk_bar())
        column.addWidget(tail)
        return stage

    def build_desk_bar(self):
        bar = self.desk_bar = DeskBar()
        self.tool_keys = {}
        for kind, caption, words in TOOLS:
            self.tool_keys[kind] = bar.add(DeskKey(kind, caption, lambda kind=kind: self.use_live_tool(kind), words=words,
                                                   hint="Ctrl+Z" if kind == "undo" else "", checkable=kind not in ("clear", "undo")))
        bar.gap()
        self.board_key = bar.add(DeskKey("board", "Whiteboard", self.toggle_live_board, words="Whiteboard", hint="D", checkable=True))
        self.black_button = bar.add(DeskKey("screen-black", "Black screen", lambda: self.blank_screen(False), words="Black",
                                            hint="B", checkable=True))
        self.white_button = bar.add(DeskKey("screen-white", "White screen", lambda: self.blank_screen(True), words="White",
                                            hint="W", checkable=True))
        self.hold_button = bar.add(DeskKey("hold", "Hold", self.toggle_hold, words="Hold", hint="H", checkable=True))
        self.caption_button = bar.add(DeskKey("captions", "Live captions", self.toggle_live_captions, words="Captions",
                                              hint="C", checkable=True))
        from app.widgets.caption_window import available
        bar.set_away(self.caption_button, not available())
        return bar

    def build_desk_side(self):
        side = self.live_next_panel = FrostedSidebar()
        side.setObjectName("panel")
        column = self.live_next_layout = QVBoxLayout(side)
        title = self.live_next_title = localized_widget(QLabel, msg("Next up"))
        title.setObjectName("sectionTitle")
        column.addWidget(title)
        self.next_view = ImageView(msg("End of presentation"), bare=True)
        self.next_view.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        column.addWidget(self.next_view)
        self.next_slide_label = localized_widget(QLabel, msg("No upcoming slide"))
        self.next_slide_label.setObjectName("nextSlideName")
        column.addWidget(self.next_slide_label)
        self.prepared_path = self.previous_output = None
        turn = QHBoxLayout()
        turn.setSpacing(6)
        self.previous_button = DeskKey("previous", "Previous slide", self.previous_slide, "field", side=22)
        self.previous_button.setFixedSize(56, 44)
        self.next_button = DeskKey("next", "Next slide", self.next_slide, "main", "Next slide", side=22)
        self.next_button.setFixedHeight(44)
        self.next_button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        turn.addWidget(self.previous_button)
        turn.addWidget(self.next_button, 1)
        column.addLayout(turn)
        self.take_button = DeskKey("play", "Take to air", self.take_prepared, "main", "Take to air")
        self.return_button = DeskKey("history", "Last shown slide", self.return_to_output, "field", "Last shown slide", side=18)
        for key in (self.take_button, self.return_button):
            key.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            column.addWidget(key)
        self.take_button.hide()
        column.addSpacing(4)
        column.addWidget(self.build_desk_tabs(), 1)
        self.live_side_room = QWidget()                 # takes the free height while the tabs are away
        column.addWidget(self.live_side_room, 1)
        return side

    def build_desk_tabs(self):
        tabs = self.live_utilities = QTabWidget()
        tabs.setDocumentMode(True)
        # Every tab shows whole: they share the row evenly, no scroll arrows.
        tabs.tabBar().setUsesScrollButtons(False)
        tabs.tabBar().setExpanding(True)
        tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        tabs.tabBar().setDrawBase(False)
        tabs.setMinimumHeight(110)
        notes, timers, music = QWidget(), QWidget(), QWidget()
        for page, words in ((notes, "Notes"), (timers, "Timers"), (music, "Music")):
            column = QVBoxLayout(page)
            column.setContentsMargins(0, 8, 0, 0)
            column.setSpacing(6)
            tabs.addTab(page, msg(words))
        self.speaker_display = QTextEdit()
        self.speaker_display.setObjectName("speakerNotes")
        self.speaker_display.setReadOnly(True)
        self.speaker_display.setAccessibleName(str(msg("Speaker notes")))
        self.operator_note = OperatorNote()
        self.operator_note.setAcceptRichText(False)
        self.operator_note.setMinimumHeight(48)
        set_caption(self.operator_note, "setPlaceholderText", msg("Operator note"))
        self.note_store = self.note_key = None
        self.operator_note.textChanged.connect(self.store_operator_note)
        notes.layout().addWidget(self.speaker_display, 3)
        notes.layout().addWidget(self.operator_note, 2)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        self.stopwatch_list = QVBoxLayout(body)
        self.stopwatch_list.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.stopwatch_list.setContentsMargins(0, 0, 0, 0)
        self.stopwatch_list.setSpacing(6)
        area.setWidget(body)
        timers.layout().addWidget(area, 1)
        add = DeskKey("plus", "Add timer", self.add_live_stopwatch, "field", "Add timer", side=16)
        add.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        timers.layout().addWidget(add)
        self.stopwatches = []
        self.add_live_stopwatch()
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(100)
        self.clock_timer.timeout.connect(self.tick_session)
        self.session_started = None

        self.playlist_launcher = DeskKey("music", "Open playlist", self.show_live_playlist, "field", "Open playlist", side=18)
        self.playlist_launcher.hide()
        self.live_sound_key = DeskKey("sound", "Sound output", None, "field", "Sound output", side=18)
        self.live_sound_key.menu = presentation_menu(self.live_sound_key)
        self.live_sound_key.menu.aboutToShow.connect(self.fill_live_sound_menu)
        self.live_sound_key.clicked.connect(lambda: self.drop_desk_menu(self.live_sound_key.menu, self.live_sound_key))
        room = QScrollArea()
        room.setWidgetResizable(True)
        room.setFrameShape(QFrame.Shape.NoFrame)
        room.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside = QWidget()
        self.live_music_page = QVBoxLayout(inside)
        self.live_music_page.setContentsMargins(0, 0, 0, 0)
        self.live_music_page.setSpacing(6)
        room.setWidget(inside)
        music.layout().addWidget(room)
        for key in (self.playlist_launcher, self.live_sound_key):
            key.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.live_music_page.addWidget(key)
        return tabs

    def finish_live_desk(self):
        """The slide's video and music go under it, the stage's own music into its tab."""
        self.live_tail.insertWidget(0, self.live_transport)
        self.live_tail.insertWidget(1, self.live_music_bar)
        from app.widgets.live_keys import skin
        audio, column = self.stage_audio, self.stage_audio.layout()
        column.setDirection(QBoxLayout.Direction.TopToBottom)
        column.setContentsMargins(0, 6, 0, 0)
        column.setSpacing(6)
        for button in audio.findChildren(QPushButton) + [audio.play]:
            button.setFixedHeight(36)
            skin(button)
        audio.play.setProperty("tintIcon", True)
        audio.play.setIconSize(QSize(14, 14))
        audio.play.setFixedWidth(48)
        audio.volume.setMaximumWidth(FULL)
        audio.name.setObjectName("mutedText")
        # Two rows of two: one under the other they did not fit the tab and lay over each other.
        for pair in ((audio.play, audio.volume), (audio.duck, audio.end)):
            line = QHBoxLayout()
            line.setSpacing(6)
            for control in pair:
                column.removeWidget(control)
                line.addWidget(control, 0 if control is audio.play else 1)
            column.addLayout(line)
        self.live_music_page.addWidget(audio)
        self.live_music_page.addStretch(1)

    def fit_live_layout(self):
        """Arrange the desk for the room it has: full screen, half, a quarter or narrower.

        It never scrolls: as space shrinks the slide shelf goes first, then notes and timers, then the picture of
        the next slide. In a narrow window the side panel moves under the live slide. The way on stays always."""
        if not hasattr(self, "live_next_panel") or getattr(self, "_fitting_live", False):
            return
        self._fitting_live = True
        try:
            view = self.library_viewport.size()
            width, height = view.width(), view.height()
            compact = width < 760 or height < 520
            stacked = width < 480 or (width < 760 and height >= 560)
            edge = 8 if compact else 12
            self.live_root.setContentsMargins(edge, edge, edge, edge)
            self.live_root.setSpacing(6 if compact else 8)
            self.live_workspace.setSpacing(6 if compact else 8)
            self.live_workspace.setDirection(QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight)
            pad = 6 if compact else 10
            self.live_program_layout.setContentsMargins(pad, 4, pad, pad)
            self.live_program_layout.setSpacing(6)
            self.live_shelf.setVisible(width >= 1000 and height >= 400)
            panel = self.live_next_panel
            self.live_next_layout.setContentsMargins(pad, pad, pad, pad)
            self.live_next_layout.setSpacing(6)
            if stacked:
                panel.setMinimumWidth(0)
                panel.setMaximumWidth(FULL)
                panel.setMaximumHeight(330)
                preview, tabs = 0, height >= 760
            else:
                side = 300 if width >= 1180 else max(190, min(300, round(width * .29)))
                panel.setFixedWidth(side)
                panel.setMaximumHeight(FULL)
                preview = round((side - 2 * pad) * 9 / 16) if height >= 420 else 0
                tabs = height >= 440 + preview
            self.live_utilities.setVisible(tabs)
            self.live_side_room.setVisible(not tabs and not stacked)
            self.next_view.setVisible(preview > 0)
            self.next_view.setFixedHeight(max(60, preview))
            for part in (self.live_next_title, self.next_slide_label):
                part.setVisible(preview > 0)
            self.return_button.setVisible(height >= 380 and not stacked)
            # In a tight header the keys keep their symbols.
            for key, room in ((self.live_screen_button, 1000), (self.live_screen_offer, 700), (self.end_key, 860)):
                key.show_words = width >= room
                key.updateGeometry()
                key.update()
            self.phone_key.setVisible(width >= 420)
            self.clock_switch.setVisible(width >= 420)
            for part in (self.air_sign, self.counter):
                part.setVisible(height >= 300)
            self.current_view.setMinimumHeight(60 if height >= 300 else 30)
        finally:
            self._fitting_live = False

    # ----- menus -----------------------------------------------------------------------------------------
    @staticmethod
    def run_desk_menu(menu, spot):
        menu.exec(spot)

    def drop_desk_menu(self, menu, key, once=False):
        """A menu under its key, inside the screen."""
        menu.ensurePolished()
        corner = key.mapToGlobal(QPoint(0, key.height() + 4))
        self.run_desk_menu(menu, corner)
        if once:
            menu.deleteLater()

    def fill_jump_menu(self):
        menu = self.counter.menu
        menu.clear()
        menu.addAction(str(msg("Start from the beginning")), lambda: self.navigate_live(0))
        menu.addSeparator()
        for index in range(len(self.slides)):
            entry = menu.addAction(self.live_slide_name(index), lambda n=index: self.navigate_live(n))
            entry.setCheckable(True)
            entry.setChecked(index == self.selected_index)

    def fill_live_sound_menu(self):
        from app.audio_route import fill_audio_menu
        self.live_sound_key.menu.clear()
        fill_audio_menu(self.live_sound_key.menu)

    def live_menu(self, slides=False):
        """Everything of the show in one menu: from the "more" key, and with a right click on the live slide."""
        from app.widgets.slide_menu import add_submenu
        menu = presentation_menu(self.current_view)
        if slides:
            menu.addAction(str(msg("Next slide")), self.next_slide).setEnabled(self.next_button.isEnabled())
            menu.addAction(str(msg("Previous slide")), self.previous_slide).setEnabled(self.previous_button.isEnabled())
            menu.addSeparator()
        keys = [key for group in self.desk_bar.groups for key in group if not key.away] if slides else self.desk_bar.left_out[::-1]
        for key in keys:
            if key is self.caption_button:
                continue                    # with its settings, below
            entry = menu.addAction(str(key.caption) + (f"\t{key.hint}" if key.hint else ""), key.click)
            entry.setCheckable(key.isCheckable())
            entry.setChecked(key.isChecked())
            entry.setEnabled(key.isEnabled())
        if self.live_moves.moved():
            menu.addAction(str(msg("Put the objects back")), self.put_live_back)
        if not menu.isEmpty():
            menu.addSeparator()
        if not slides:
            menu.addAction(str(msg("Start from the beginning")), lambda: self.navigate_live(0)).setEnabled(bool(self.slides))
        self.add_caption_actions(menu)
        if self.phone_key.isHidden():
            menu.addAction(str(self.phone_key.caption), self.toggle_phone_remote)
        if self.playlist_launcher.isVisibleTo(self.playlist_launcher.parentWidget()):
            menu.addAction(str(msg("Open playlist")), self.show_live_playlist)
        from app.audio_route import fill_audio_menu
        fill_audio_menu(add_submenu(menu, self.current_view, "sound", msg("Sound output")))
        if self.has_projector:
            size = real_size(self.projector)
            menu.addAction(str(msg("Resolution: {0} × {1}", size.width(), size.height()))).setEnabled(False)
        menu.addSeparator()
        menu.addAction(str(msg("Exit presentation")), self.leave_live)
        return menu

    def show_live_output_menu(self, position):
        menu = self.live_menu(slides=True)
        self.run_desk_menu(menu, self.current_view.mapToGlobal(position))
        menu.deleteLater()

    def leave_live(self):
        """The show ends: its own window closes; in the main window the start page comes back."""
        if self.live_window:
            self.close()
            return
        from app.contest import may_end
        if may_end(self, self.__dict__.get("_live_polls")):
            self.go_home()

    def toggle_phone_remote(self):
        from app.phone_remote import phone_remote
        remote = phone_remote(self)
        if remote is not None and remote.status == "paired":
            self.stop_phone_remote()
        else:
            self.open_phone_remote()
            remote = phone_remote(self)
            if remote is not None and not getattr(remote, "_desk_told", False):
                remote._desk_told = True
                remote.changed.connect(self.show_phone_state)
        self.show_phone_state()

    def show_phone_state(self):
        from app.phone_remote import phone_remote
        remote = phone_remote(self)
        paired = remote is not None and remote.status == "paired"
        self.phone_key.setChecked(paired)
        self.phone_key.tell(msg("Turn off the phone remote" if paired else "Control with your phone"))

    # ----- pen, laser, spotlight … on the live slide and on the audience's --------------------------------------
    def open_live_toolbox(self):
        tools = getattr(self, "live_tools", None)
        if tools is None or not tools.is_open():
            tools = self.live_tools = self.make_live_tools()
            tools.state.changed.connect(self.show_live_tool)
            tools.state.inked.connect(lambda _count: self.show_live_tool())
        return tools

    def make_live_tools(self, by_hand=True):
        """The audience screen shows the same ink, laser dot and spotlight, also one connected later."""
        from app.widgets.toolbox import PresenterTools
        view, label = self.current_view, self.projector.label
        return PresenterTools(view, lambda: self.shown_slide_rect(view), lambda: view.original,
                              [(label, lambda: self.shown_slide_rect(label), lambda: self.projector.pixmap)], boxed=False, by_hand=by_hand)

    def close_live_toolbox(self):
        tools = getattr(self, "live_tools", None)
        if tools is not None and tools.is_open():
            tools.close()
        self.live_tools = None
        self.show_live_tool()

    def use_live_tool(self, kind):
        if self.live_board_shown():
            self._desk_board.leave()
        state = self.open_live_toolbox().state
        if kind in ("clear", "undo"):
            getattr(state, kind)()
        elif kind == "timer":
            state.toggle_timer()
        else:
            state.set_tool(None if state.tool == kind else kind)
        self.show_live_tool()

    def live_tool(self):
        tools = getattr(self, "live_tools", None)
        return tools.state.tool if tools is not None and tools.is_open() else None

    def show_live_tool(self):
        tools = getattr(self, "live_tools", None)
        state = tools.state if tools is not None and tools.is_open() else None
        for kind, key in self.tool_keys.items():
            if kind in ("clear", "undo"):
                key.setEnabled(bool(state is not None and (state.strokes if kind == "clear" else state.past)))
            else:
                key.setChecked(state is not None and (state.timer_on if kind == "timer" else state.tool == kind))
                key.setEnabled(bool(self.output_path))

    # ----- the whiteboard, written here and seen by the audience --------------------------------------------------
    _desk_board = _desk_mirror = None

    def live_board_shown(self):
        return self._desk_board is not None and not self._desk_board.isHidden()

    def toggle_live_board(self):
        if self.live_board_shown():
            self._desk_board.leave()
        else:
            self.open_live_board()
        self.board_key.setChecked(self.live_board_shown())

    def open_live_board(self):
        """The whiteboard over the live slide; opened again in the same show, it is as it was left."""
        if not self.slides:
            return None
        if self.live_tool():
            self.live_tools.state.set_tool(None)
        board = self._desk_board
        if board is None:
            from app.widgets.board_view import Board, BoardMirror
            board = self._desk_board = Board(self.current_view)
            board.closed.connect(self.live_board_closed)
            self._desk_mirror = BoardMirror(self.projector.label, board)
        self.place_live_board()
        self._desk_mirror.seen = None
        self._desk_mirror.setVisible(not self.held)         # a held picture stays what the audience sees
        self._desk_mirror.raise_()
        board.show()
        board.raise_()
        for host in (self.current_view, self.projector.label):
            for bar in host.findChildren(QWidget, "captionBar"):
                bar.raise_()                                # the captions stay readable over the board
        if self.live_web is not None:
            self.live_web.hide_page(True)
        board.setFocus()
        self.update_interface()
        return board

    def place_live_board(self):
        """As wide as the slide: what is written here is all on the audience's screen."""
        from app.board import TALL, WIDE
        if self._desk_board is None:
            return
        area = self.current_view.rect()
        size = QSize(WIDE, TALL).scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        place = QRect(QPoint(0, 0), size)
        place.moveCenter(area.center())
        self._desk_board.setGeometry(place.adjusted(1, 1, -1, -1))      # the hairline round the slide stays in sight

    def live_board_closed(self):
        if self._desk_mirror is not None:
            self._desk_mirror.hide()
        if self.live_web is not None:
            self.live_web.hide_page(self.is_black)
        self.setFocus()
        self.update_interface()

    def drop_live_board(self):
        board, mirror = self._desk_board, self._desk_mirror
        self._desk_board = self._desk_mirror = None
        if board is not None:
            board.closed.disconnect(self.live_board_closed)
            board.leave()
            for part in (mirror, board):
                part.hide()
                part.deleteLater()

    def leave_live_board(self):
        """Any step of the show first brings the slide back. True: it did."""
        if not self.live_board_shown():
            return False
        self._desk_board.leave()
        return True

    # ----- the hand on the live slide ---------------------------------------------------------------------------------
    def live_movable_at(self, view, point):
        renderer = self.live_renderer
        contest = getattr(renderer, "contest", None)
        if (self.is_black or self.held or not self.live_designed or self.live_board_shown() or self.live_tool()
                or contest is not None and contest.scene):
            return None
        from app.slide_links import slide_point
        spot = slide_point(self.shown_slide_rect(view), renderer.slide_w, renderer.slide_h, point)
        return self.live_moves.at(*spot) if spot is not None else None

    def draw_carried(self, area):
        if self.live_renderer.glass() or not self.draw_live_part([area]):
            self.draw_live_motion()

    def put_live_back(self):
        self.live_moves.put_back()
        self.draw_live_motion()

    def live_model_at(self, view, point):
        turning = self.live_renderer.motion.turning
        if turning is None or not turning.moved or self.is_black or self.held or not self.live_designed or self.live_board_shown():
            return None
        from app.models import models
        from app.slide_links import slide_point
        renderer = self.live_renderer
        spot = slide_point(self.shown_slide_rect(view), renderer.slide_w, renderer.slide_h, point)
        for item in reversed(renderer.items) if spot is not None else ():
            if not item.get("hidden") and QRectF(item["x"], item["y"], item["w"], item["h"]).contains(QPointF(*spot)):
                return item if item.get("model") and str(item["model"]["path"]) in models().loaded else None
        return None

    # ----- slides that move on by themselves ---------------------------------------------------------------------------
    live_options = None
    _live_waits = None

    def live_loops(self):
        return bool(self.live_options and self.live_options["loop"])

    def schedule_live_advance(self):
        """The slide's own time runs only while it is really on air."""
        from app.show_timing import advance_seconds
        path = self.output_path
        shown = bool(path and self.session_started is not None and self.pages.currentWidget() is self.live_page
                     and not self.is_black and not self.held and not self.live_board_shown())
        state = (path, self.live_renderer.entry_step) if shown else None
        if state == self._live_waits:
            return
        self._live_waits = state
        self.live_advance.stop()
        page = getattr(self, "live_page_meta", {}).get(path.name) if shown else None
        seconds = advance_seconds(page, self.live_options) if page and self.live_options else 0
        if seconds > 0:
            self.live_advance.start(round(seconds * 1000))

    def live_auto_advance(self):
        if self._live_waits is None or self.pages.currentWidget() is not self.live_page:
            return
        self._live_waits = None         # the same slide after a step: its time begins again
        if self.next_button.isEnabled():
            self.next_slide()
        self.schedule_live_advance()

    # ----- what the desk says ----------------------------------------------------------------------------------------------
    def show_air(self):
        """The sign over the live slide, the keys that are on, and the waiting slide's time."""
        total = bool(self.slides)
        white = bool(getattr(self, "blank_white", False))
        words, live = msg("On air"), True
        if not total or not self.output_path:
            words, live = msg("No active output"), False
        elif self.held:
            words, live = msg("Hold: active"), False
        elif self.live_board_shown():
            words = msg("Whiteboard")
        elif self.show_ended():
            words, live = msg("End of presentation"), False
        elif self.is_black:
            words, live = msg("White screen" if white else "Black screen"), False
        self.air_sign.tell(words, live)
        for key, on in ((self.hold_button, self.held), (self.black_button, self.is_black and not white and not self.show_ended()),
                        (self.white_button, self.is_black and white), (self.board_key, self.live_board_shown())):
            key.setChecked(bool(total and on))
            key.setEnabled(total)
        self.caption_button.setEnabled(total)
        self.show_live_tool()
        self.schedule_live_advance()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and watched is getattr(self, "current_view", None):
            self.place_live_board()
        return super().eventFilter(watched, event)
