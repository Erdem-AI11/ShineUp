"""StageOne: the Shine Up main window, assembled from feature mixins."""
import json
import sys
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow

from updater import UpdateController
from app.brand import brand_icon
from app.core import (
    IMAGE_DIR,
    IMAGE_EXTENSIONS,
    MEDIA_DIR,
    PROJECTS_DIR,
    SETTINGS_FILE,
    msg,
    set_caption,
    set_ui_language,
)
from app.widgets.solo_show import SoloShow
from app.widgets.common import ProjectorWindow
from app.touchpad import SwipePager
from app.window.shell import ShellMixin
from app.window.tabs import TabsMixin
from app.window.recovery import RecoveryMixin
from app.window.settings import SettingsMixin
from app.window.editor_page import EditorPageMixin
from app.window.editor_text import EditorTextMixin
from app.window.editor_deck import EditorDeckMixin
from app import deck_file
from app.window.deck_backups import DeckBackupMixin
from app.window.deck_care import DeckCareMixin
from app.window.deck_slides import DeckSlidesMixin
from app.window.deck_files import DeckFilesMixin
from app.window.deck_tools import DeckToolsMixin
from app.window.editor_alltext import AllTextMixin
from app.window.editor_charts import EditorChartsMixin
from app.window.editor_table import EditorTableMixin
from app.window.editor_table_import import EditorTableImportMixin
from app.window.editor_photos import EditorPhotosMixin
from app.window.editor_poll import EditorPollMixin
from app.window.editor_comments import EditorCommentsMixin
from app.window.editor_countdown import EditorCountdownMixin
from app.window.passwords import PasswordMixin
from app.window.editor_diagram import EditorDiagramMixin
from app.window.editor_wheel import EditorWheelMixin
from app.window.editor_cloud import EditorCloudMixin
from app.window.editor_models import EditorModelsMixin
from app.window.editor_tools import EditorToolsMixin
from app.window.editor_formula import EditorFormulaMixin
from app.window.editor_trim import EditorTrimMixin
from app.window.table_watch import TableWatchMixin
from app.window.editor_icons import EditorIconsMixin
from app.window.editor_code import EditorCodeMixin
from app.window.editor_web import EditorWebMixin
from app.window.shape_effects import ShapeEffectsMixin
from app.window.slide_look import SlideLookMixin
from app.window.signatures import SignaturesMixin
from app.window.pen_palette import PenPaletteMixin
from app.window.export import ExportMixin
from app.window.print_deck import PrintMixin
from app.window.projects import ProjectsMixin
from app.window.library import LibraryMixin
from app.window.market import MarketMixin
from app.window.home import HomeMixin
from app.window.live import LiveMixin
from app.window.live_desk import LiveDeskMixin
from app.window.update_tab import UpdateTabMixin
from app.window.account_link import AccountMixin
from app.window.notify_link import NotificationsMixin
from app.window.together_link import TogetherMixin


class StageOne(LiveDeskMixin, ShellMixin, TabsMixin, RecoveryMixin, SettingsMixin, EditorPageMixin, EditorTextMixin, EditorDeckMixin, DeckToolsMixin, DeckFilesMixin, DeckCareMixin, DeckBackupMixin, DeckSlidesMixin, AllTextMixin, EditorToolsMixin, ShapeEffectsMixin, SlideLookMixin, SignaturesMixin, PenPaletteMixin, EditorChartsMixin, EditorTableMixin, EditorTableImportMixin, TableWatchMixin, EditorPollMixin, EditorCountdownMixin, EditorWheelMixin, EditorCloudMixin, EditorDiagramMixin, PasswordMixin, EditorCommentsMixin, EditorModelsMixin, EditorIconsMixin, EditorPhotosMixin, EditorFormulaMixin, EditorTrimMixin, EditorCodeMixin, EditorWebMixin, ExportMixin, PrintMixin, ProjectsMixin, LibraryMixin, MarketMixin, HomeMixin, LiveMixin, UpdateTabMixin, AccountMixin, NotificationsMixin, TogetherMixin, QMainWindow):
    secondary_windows = set()

    def __init__(self, startup_progress=None, *, secondary=False, live_window=False):
        super().__init__()
        from app.message_style import install_message_cards
        install_message_cards()
        from app.touch import watch_fingers
        watch_fingers()
        from app.awake import watch
        watch()
        self.live_window = live_window
        if secondary:
            self.setAttribute(Qt.WA_DeleteOnClose)

        if sys.platform == "win32":
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        set_caption(self, 'setWindowTitle', "SHINE UP")
        self.setWindowIcon(brand_icon())
        self.resize(1450, 850)
        self.setMinimumSize(330, 270)
        self.setAcceptDrops(True)

        IMAGE_DIR.mkdir(parents=True, exist_ok=True)

        PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        self.projects_dir = PROJECTS_DIR
        self.home_recent_file = self.projects_dir / "recent_presentations.json"
        try:
            recent = json.loads(self.home_recent_file.read_text(encoding="utf-8"))
            recent = {"recent":recent} if isinstance(recent,list) else recent
            self.home_recent = recent.get("recent",[])
            self.pinned_projects = recent.get("pinned",[])
            self.last_pages = recent.get("pages",{})
        except (OSError,ValueError,AttributeError):
            self.home_recent,self.pinned_projects,self.last_pages = [],[],{}
        self.home_names = {}
        self.settings_file = SETTINGS_FILE
        self.settings = self.load_settings()
        from app import spelling
        spelling.enabled = bool(self.settings.get("spell_check", True))
        set_ui_language(self.settings.get("language", "tr"))
        self.settings_default_color = QColor(str(self.settings.get("default_slide_color", "#FFFFFF")))
        if not self.settings_default_color.isValid():
            self.settings_default_color = QColor("#FFFFFF")
        self.active_project_path = None
        self.project_playlist = []

        excluded_assets = {
            "shineuplogo.png", "s.png", "sparkle.jpeg", "s-before-sphere.png",
            "s-before-edge-clean.png", "s-white-background.png",
        }
        self.slides = sorted(
            [
                p for p in IMAGE_DIR.iterdir()
                if p.is_file()
                and p.suffix.lower() in IMAGE_EXTENSIONS
                and p.name.lower() not in excluded_assets
            ],
            key=lambda p: p.name.lower()
        )

        last_project_file = PROJECTS_DIR / "last_active.json"
        if not secondary and not live_window:
            from app.vault import sweep
            sweep(PROJECTS_DIR)            # what a crash left readable of presentations with a password
            deck_file.sweep(PROJECTS_DIR)
        if self.settings.get("reopen_last_project", True) and last_project_file.is_file():
            try:
                last_data = json.loads(
                    last_project_file.read_text(encoding="utf-8")
                )
                folder_name = Path(last_data.get("folder", "")).name
                project_path = PROJECTS_DIR / folder_name
                manifest_path = project_path / "project.json"
                if (folder_name and project_path.is_dir()
                        and manifest_path.is_file()):
                    manifest = json.loads(
                        manifest_path.read_text(encoding="utf-8")
                    )
                    slide_dir = project_path / "slides"
                    entries = manifest.get("slides", [])
                    loaded = [
                        slide_dir / Path(entry).name
                        for entry in entries
                        if isinstance(entry, str)
                        and Path(entry).name == entry
                        and (slide_dir / entry).is_file()
                    ]
                    if not manifest.get("locked"):
                        self.active_project_path = project_path
                        self.slides = loaded
            except (OSError, ValueError, TypeError):
                self.active_project_path = None

        self.recent_activity_file = PROJECTS_DIR / "recent_activity.json"
        self.recent_slides = []
        try:
            recent_data = json.loads(
                self.recent_activity_file.read_text(encoding="utf-8")
            )
            for entry in recent_data.get("items", []):
                if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                    continue
                slide_path = Path(entry["path"])
                if slide_path.is_file() and slide_path.suffix.lower() in IMAGE_EXTENSIONS:
                    self.recent_slides.append({
                        "path": str(slide_path),
                        "name": slide_path.name,
                        "project": str(entry.get("project", "Workspace")),
                    })
        except (OSError, ValueError, TypeError):
            self.recent_slides = []

        self.selected_index = 0
        self.output_index = -1
        self.output_path = None
        self.held = False
        self.is_black = False

        if startup_progress:
            startup_progress(1)
        from PySide6.QtCore import QStandardPaths
        self.recovery_dir = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / "ShineUp" / "Recovery"
        self.recovery_paths = {}
        self.recovery_last = {}
        self.build_interface(startup_progress)
        self.recovery_timer = QTimer(self)
        self.recovery_timer.timeout.connect(self.save_recovery_copy)
        self.recovery_timer.start(15000)
        if not secondary and not live_window:
            QTimer.singleShot(500,self.recover_drafts)
        self.apply_theme()
        self.apply_options()
        self.pages.currentChanged.connect(
            self.handle_page_changed
        )
        style_hints = QApplication.instance().styleHints()
        if hasattr(style_hints, "colorSchemeChanged"):
            style_hints.colorSchemeChanged.connect(
                lambda _scheme: self.follow_device_theme()
                if self.settings.get("theme_mode") == "system" else None
            )
        self.setup_loading_overlay()
        if sys.platform == "win32":
            from app.widgets.window_edge import WindowEdge
            self.window_edge = WindowEdge(self)


        self.shortcuts = []
        app_shortcuts = [
            ("Right", self.next_slide), ("Left", self.previous_slide),
            ("PageDown", self.next_slide), ("PageUp", self.previous_slide),
            ("B", lambda: self.blank_screen(False)), ("H", self.toggle_hold), ("Escape", self.restore_output),
            ("Ctrl+N", self.open_create_hub), ("Ctrl+Shift+N", self.start_blank_slide), ("Ctrl+T", self.start_blank_slide),
            ("Ctrl+M", self.new_slide_by_key),
            ("Ctrl+O", self.open_projects), ("Ctrl+Shift+O", self.import_presentation),
            ("Ctrl+S", self.save_project_from_page), ("Ctrl+P", self.open_print), ("Ctrl+F", lambda: self.open_all_text(find=True)),
            ("Ctrl+Shift+S", self.save_created_slide), ("Ctrl+Shift+M", self.new_comment),
            ("Ctrl+1", lambda: self.workspace_tabs.setCurrentIndex(0)),
            ("Ctrl+2", self.open_projects), ("Ctrl+3", self.open_live_control),
            ("Ctrl+4", self.open_media_studio), ("Ctrl+,", self.open_settings),
            ("Ctrl+H", self.open_help), ("Ctrl+Tab", self.next_workspace_tab),
            ("Ctrl+Shift+Tab", self.previous_workspace_tab),
            ("Ctrl+PgDown", self.next_workspace_tab), ("Ctrl+PgUp", self.previous_workspace_tab),
            ("Ctrl+Shift+T", self.reopen_last_workspace_tab),
            ("Ctrl+W", lambda: self.close_workspace_tab(self.workspace_tabs.currentIndex())),
            ("Ctrl+Shift+W", self.close_other_workspace_tabs),
            ("F5", self.start_show), ("Shift+F5", lambda: self.start_show(True)), ("F11", self.toggle_window_fullscreen),
        ]
        canvas_shortcuts = [
            ("Ctrl+G", self.slide_canvas.group_selection), ("Ctrl+Shift+G",lambda:self.slide_canvas.group_selection(True)),
            ("Ctrl+Z", self.undo_design), ("Ctrl+Y", self.slide_canvas.redo),
            ("Ctrl+Shift+Z", self.slide_canvas.redo), ("Ctrl+C", self.slide_canvas.copy_selected),
            ("Ctrl+V", self.slide_canvas.paste_clipboard), ("Ctrl+D", self.slide_canvas.duplicate_selected),
            ("Delete", self.slide_canvas.delete_selected), ("Ctrl+X", self.slide_canvas.cut_selected), ("Ctrl+A", self.slide_canvas.select_all),
            ("Ctrl+B", lambda: self.look_by_key("bold")), ("Ctrl+I", lambda: self.look_by_key("italic")), ("Ctrl+U", lambda: self.look_by_key("underline")),
            ("Ctrl+0", self.preview_panel.reset_zoom),
            ("Ctrl+=", lambda: self.preview_panel.zoom_at(self.preview_panel.zoom*1.2)),
            ("Ctrl++", lambda: self.preview_panel.zoom_at(self.preview_panel.zoom*1.2)),
            ("Ctrl+-", lambda: self.preview_panel.zoom_at(self.preview_panel.zoom/1.2)),
        ]
        # Keys that drive the audience screen work only in Live Control; elsewhere the arrows
        # move the selected object and B, H type as usual.
        self.live_key_shortcuts = []
        for sequence, callback in app_shortcuts:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
            if sequence in ("Right", "Left", "PageDown", "PageUp", "B", "H"):
                self.live_key_shortcuts.append(shortcut)
        # With a key or a value of the panel in use they work too: what such a part has no use for comes to the window.
        self.editor_keys = [(QKeySequence(sequence)[0], callback) for sequence, callback in canvas_shortcuts]
        for sequence, callback in canvas_shortcuts:
            shortcut = QShortcut(QKeySequence(sequence), self.slide_canvas)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        for sequence, callback in (("Delete", self.delete_design_page), ("Ctrl+Z", self.undo_design), ("Ctrl+Y", self.redo_design),
                                   ("Ctrl+D", lambda: self.duplicate_design_page(self.design_index))):
            shortcut = QShortcut(QKeySequence(sequence), self.slide_strip)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        self.video_shortcuts = []
        for key in ("Space","P"):
            shortcut = QShortcut(QKeySequence(key),self)
            shortcut.setContext(Qt.WindowShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.live_transport.toggle)
            self.video_shortcuts.append(shortcut)
        self.live_renderer.motion.tracksChanged.connect(self.update_video_shortcuts)
        self.pages.currentChanged.connect(lambda _index: self.apply_shortcut_preference())
        self.apply_shortcut_preference()

        self.projector = ProjectorWindow(self)
        self.projector.redraw = self.draw_live_motion
        if hasattr(self, "live_link_clicks"):
            self.live_link_clicks.watch(self.projector.label)
            self.live_hand.watch(self.projector.label)
        from app.remote import remote_filter
        remote_filter()  # presenter remote keys reach the running show from any Shine Up window
        app = QApplication.instance()
        app.screenRemoved.connect(self.live_screen_removed)
        app.screenAdded.connect(lambda _screen: QTimer.singleShot(500, self.live_screens_changed))
        self.has_projector = False
        # Two-finger swipe (or wheel) over the live preview or the projector turns the slide.
        self.swipe_pager = SwipePager(self.next_slide, self.previous_slide, parent=self).watch(
            self.current_view, self.projector, self.projector.label)

        self.projector_timer = QTimer(self)
        self.projector_timer.setSingleShot(True)
        self.projector_timer.timeout.connect(
            self.finish_projector_loading
        )

        self.start_table_watch()
        self.refresh_slide_list()
        self.update_interface()
        self.apply_language()
        self.apply_shortcut_preference()
        self.updater = UpdateController(self, lambda key: str(msg(key)), self.prepare_update_install,
            lambda: any(w.isVisible() and (isinstance(w, SoloShow) or isinstance(w, StageOne)
                                           and w.pages.currentWidget() is w.live_page) for w in QApplication.topLevelWidgets()))
        if not secondary:
            QTimer.singleShot(0, self.open_startup_page)
            QTimer.singleShot(700, self.show_whats_new_once)
            self.schedule_backup(30000)
            if getattr(sys, "frozen", False):
                from app import startup_update
                before = startup_update.outcome
                if before is None:
                    # Not answered on the start-up card (no internet then, or a very slow line): said now,
                    # and never installed by itself, since the lesson may have begun.
                    QTimer.singleShot(1500, lambda: self.updater.check(manual=False))
                elif before != "current":
                    # Found on the card but not installed (put off, the download failed, or No in Windows' prompt).
                    QTimer.singleShot(1500, lambda: self.notify_update(*before))
                # Looked for again now and then, so a long-open Shine Up hears about new versions too.
                self.update_poll = QTimer(self)
                self.update_poll.setInterval(6 * 60 * 60 * 1000)
                self.update_poll.timeout.connect(lambda: self.updater.check(manual=False))
                self.update_poll.start()
        self.build_notifications()
