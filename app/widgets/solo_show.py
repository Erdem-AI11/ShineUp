"""Presenting on a single screen (a laptop, a touch board): the slide fills the screen, a tap on the
right half moves on, a tap on the left half goes back, and holding (or right-clicking) opens a menu."""
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter, QPolygonF

from PySide6.QtWidgets import QWidget

from app.core import msg
from app.poll_items import asks_phones
from app.widgets.common import real_size
from app.widgets.panels import DesignPreview

HOLD_MS = 550          # press and hold this long for the menu
TAP_SLOP = 14          # a tap may wander this far
SWIPE = 90             # a sideways drag this long turns the page
HINT_MS = 2600         # guides fade after this long without input


class SoloShow(DesignPreview):
    def __init__(self, editor, pages, start=0, playlist=None, folder=None, options=None):
        from app.show_timing import DEFAULTS
        self.options = {**DEFAULTS, **(options or {})}
        self.kiosk = bool(self.options.get("kiosk"))
        self.loop = bool(self.options.get("loop") or self.kiosk)
        self.advance_timer = None
        self.playlist_tracks = [t for t in (playlist or []) if t and t.get("path")]
        self.music_folder = folder     # where a saved presentation keeps its audio
        self.slide_music = None        # made on the first slide with its own music
        self.playlist_window = None
        self.screen_mode = ""          # "", "black" or "white"
        self.at_end = False
        self._press = None
        self._held = False
        self._menu_closed = 0.0
        self.shown_at = time.monotonic()
        super().__init__(editor, pages, max(0, min(start, len(pages) - 1)))
        self.setObjectName("soloShow")
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.touch_way = "own"                  # holding opens the show's own menu
        self.hold_timer = QTimer(self)
        self.hold_timer.setSingleShot(True)
        self.hold_timer.setInterval(HOLD_MS)
        self.hold_timer.timeout.connect(self.held_down)
        self.hint_level = 1.0
        self.hint_fade = QVariantAnimation(self)
        self.hint_fade.setDuration(650)
        self.hint_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hint_fade.valueChanged.connect(self._set_hint)
        self.hint_idle = QTimer(self)
        self.hint_idle.setSingleShot(True)
        self.hint_idle.setInterval(self.hint_ms())
        self.hint_idle.timeout.connect(lambda: self.fade_hint(0.0))
        self.hint_idle.timeout.connect(self.close_music_bar)
        self.music_bar_open = False     # the seek bar of a slide's music, opened from its ♪
        self.music_seeking = False
        self.music_clock = QTimer(self)  # moves the seek bar along while it is open
        self.music_clock.setInterval(250)
        self.music_clock.timeout.connect(self.update)
        self.flash_side = 0             # -1 left, 1 right: brief glow on the tapped half
        self.flash = QVariantAnimation(self)
        self.flash.setDuration(380)
        self.flash.setStartValue(1.0)
        self.flash.setEndValue(0.0)
        self.flash.valueChanged.connect(lambda _: self.update())
        self.hint_idle.start()
        if self.kiosk:
            self.hint_level = 0.0    # a kiosk shows the slides only, without tap guides
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.finished.connect(lambda _: self.stop_music())
        self.finished.connect(lambda _: self.stop_phone_remote())

    def wants(self, key):
        """An on/off choice from Settings → Presenting."""
        return bool(self.editor.settings.get(key, True))

    def hint_ms(self):
        try:
            return max(1000, min(60000, round(float(self.editor.settings.get("hint_seconds")) * 1000)))
        except (TypeError, ValueError):
            return HINT_MS

    # ----- guides ------------------------------------------------------------------------
    def _set_hint(self, value):
        self.hint_level = float(value)
        self.update()

    def fade_hint(self, target):
        if abs(self.hint_level - target) < .01 and self.hint_fade.state() != QVariantAnimation.State.Running:
            return
        self.hint_fade.stop()
        self.hint_fade.setStartValue(self.hint_level)
        self.hint_fade.setEndValue(target)
        self.hint_fade.start()

    def wake_hint(self):
        if getattr(self, "kiosk", False):
            return
        self.fade_hint(1.0)
        self.hint_idle.start()

    # ----- moving through the deck --------------------------------------------------------
    @property
    def polls(self):
        hub = self.__dict__.get("_polls")
        if hub is None:
            from app.poll_items import PollHub
            from app.contest import contest_order
            hub = self._polls = PollHub(self.render_frame, self, renderer=self.renderer,
                                        order=lambda: contest_order(self.pages),
                                        part=lambda items: self.render_part(items) or self.render_frame())
            self.finished.connect(lambda _: hub.shutdown())
        return hub

    # ----- live captions -----------------------------------------------------------------------
    @property
    def captions(self):
        made = self.__dict__.get("_captions")
        if made is None:
            from app.widgets.caption_bar import ShowCaptions
            made = self._captions = ShowCaptions(
                self.editor, [(self, self.slide_rect)], lambda: 84 if self.countdown_shown() or self.board_shown() else 0, self)
            made.turned.connect(self.update)
            self.finished.connect(lambda _: made.stop())
        return made

    def caption_button_rect(self):
        """The captions' own button, over the slide number."""
        from app.widgets.caption_window import available
        if self.kiosk or self.at_end or not self.wants("show_caption_button") or not available():
            return None
        return QRectF(self.width() - 22 - 52, self.height() - 34 - 60, 52, 36)

    # ----- whiteboard --------------------------------------------------------------------------
    _board = None

    def board_shown(self):
        return self._board is not None and not self._board.isHidden()

    def open_board(self):
        """The whiteboard over the slide; opened again in the same show, it is as it was left."""
        if self.kiosk:
            return None
        board = self._board
        if board is None:
            from app.widgets.board_view import Board
            board = self._board = Board(self)
            board.closed.connect(self.board_closed)
            self.finished.connect(lambda _: board.save())
        self.hold_timer.stop()
        board.setGeometry(self.rect())
        board.show()
        board.raise_()
        for bar in self.findChildren(QWidget, "captionBar"):
            bar.raise_()                    # the captions stay readable over the board
        board.setFocus()
        self.schedule_advance()
        return board

    def board_closed(self):
        self.setFocus()
        self.update()
        self.schedule_advance()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._board is not None:
            self._board.setGeometry(self.rect())

    def board_button_rect(self):
        """Beside the captions' button, or in its place where there are no captions."""
        if self.kiosk or self.at_end or not self.wants("show_board_button"):
            return None
        beside = self.caption_button_rect()
        return QRectF(self.width() - 22 - 52 - (60 if beside is not None else 0), self.height() - 34 - 60, 52, 36)

    def paint_board_button(self, painter):
        box, level = self.board_button_rect(), self.hint_level
        if box is None or level <= .01:
            return
        from app.widgets.slide_menu import menu_icon
        painter.setOpacity(level)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(16, 17, 22, 150))
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        menu_icon("board", "#ffffff", 22).paint(
            painter, QRectF(box.center().x() - 11, box.center().y() - 11, 22, 22).toRect())
        painter.setOpacity(1)

    def paint_caption_button(self, painter):
        box, level = self.caption_button_rect(), self.hint_level
        if box is None or level <= .01:
            return
        from app.widgets.live_keys import ACCENT
        from app.widgets.slide_menu import menu_icon
        on = self.captions.running()
        painter.setOpacity(level)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ACCENT) if on else QColor(16, 17, 22, 150))
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        menu_icon("captions", "#ffffff", 22).paint(
            painter, QRectF(box.center().x() - 11, box.center().y() - 11, 22, 22).toRect())
        painter.setOpacity(1)

    # ----- countdowns ------------------------------------------------------------------------
    @property
    def countdowns(self):
        hub = self.__dict__.get("_countdowns")
        if hub is None:
            from app.countdown import CountdownHub
            hub = self._countdowns = CountdownHub(self.renderer, self.render_frame, self.countdown_over, self)
            self.finished.connect(lambda _: hub.close())
        return hub

    def countdown_shown(self):
        hub = self.__dict__.get("_countdowns")
        return hub if hub is not None and hub.here and not (self.kiosk or self.screen_mode or self.at_end) else None

    def countdown_over(self):
        """A countdown that ends with the next slide; never over a black screen, nor off the last slide."""
        if not self.screen_mode and not self.board_shown() and not self.at_end and (self.loop or self.index < len(self.pages) - 1):
            self.go(1)

    def countdown_keys(self):
        """Start again, pause and one more minute: small keys at the bottom while a countdown is shown."""
        if self.countdown_shown() is None:
            return {}
        bar = QRectF(0, 0, 184, 44)
        bar.moveCenter(QPointF(self.width() / 2, self.height() - 40))
        return {"again": QRectF(bar.left(), bar.top(), 56, 44), "toggle": QRectF(bar.left() + 56, bar.top(), 56, 44),
                "more": QRectF(bar.left() + 112, bar.top(), 72, 44)}

    def countdown_command(self, name):
        hub = self.countdown_shown()
        if hub is not None:
            {"again": hub.restart, "toggle": hub.toggle, "more": hub.add}[name]()

    def paint_countdown_keys(self, painter):
        keys, hub = self.countdown_keys(), self.countdown_shown()
        # One that waits to be started shows its keys; a running one leaves the slide clear.
        level = max(self.hint_level, .7 if hub is not None and not hub.running() and not hub.over() else 0)
        if not keys or level <= .01:
            return
        from app.widgets.countdown_panel import draw_glyph, face
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(16, 17, 22, int(190 * level)))
        painter.drawRoundedRect(keys["again"].united(keys["more"]), 22, 22)
        white = QColor(255, 255, 255, int(235 * level))
        for name, glyph in (("again", "again"), ("toggle", "pause" if hub.running() else "play")):
            middle = keys[name].center()
            draw_glyph(painter, glyph, QRectF(middle.x() - 10, middle.y() - 10, 20, 20), white)
        painter.setFont(face(15, True))
        painter.setPen(white)
        painter.drawText(keys["more"].adjusted(0, 0, -8, 0), Qt.AlignmentFlag.AlignCenter, str(msg("+{0} min", 1)))

    def tap_countdown(self, point):
        """A tap on the keys works them; one on the countdown itself only brings them up."""
        for name, box in self.countdown_keys().items():
            if box.contains(point) and (self.hint_level > .01 or not self.countdowns.running()):
                self.countdown_command(name)
                return True
        hub = self.countdown_shown()
        if hub is None or self.pixmap.isNull():
            return False
        from app.slide_links import slide_point
        spot = slide_point(self.slide_rect(), self.renderer.slide_w, self.renderer.slide_h, point)
        return spot is not None and any(
            QRectF(item["x"], item["y"], item["w"], item["h"]).contains(QPointF(*spot))
            for item in (self.renderer.items[number] for number in hub.here if number < len(self.renderer.items)))

    # ----- name wheels -------------------------------------------------------------------------
    @property
    def wheels(self):
        hub = self.__dict__.get("_wheels")
        if hub is None:
            from app.wheel import WheelHub
            hub = self._wheels = WheelHub(self.renderer, lambda items: self.render_part(items) or self.render_frame(), parent=self)
            self.finished.connect(lambda _: hub.close())
        return hub

    def wheel_shown(self):
        hub = self.__dict__.get("_wheels")
        return hub if hub is not None and hub.here and not (self.screen_mode or self.at_end or self.board_shown()) else None

    def tap_wheel(self, point):
        """A tap on a wheel turns it; while it turns the tap does nothing, so the slide stays."""
        hub = self.wheel_shown()
        if hub is None or self.pixmap.isNull():
            return False
        from app.slide_links import slide_point
        spot = slide_point(self.slide_rect(), self.renderer.slide_w, self.renderer.slide_h, point)
        number = hub.at(*spot) if spot is not None else None
        if number is None:
            return False
        hub.spin(number)
        return True

    # ----- a page of HTML ----------------------------------------------------------------------
    web = None

    def place_web(self):
        """The page runs over its slide, and stands back for a blank screen, the end and the whiteboard."""
        items = self.renderer.items
        if self.web is None:
            if not any(item.get("web") for item in items):
                return
            from app.widgets.web_view import WebStage
            self.web = WebStage(self, self.slide_rect, self.go, self.reject, lambda: self.open_menu(QCursor.pos()), lambda: len(self.pages) > 1)
            self.finished.connect(lambda _: self.web.close())
        self.web.enter([] if self.at_end else items, (self.renderer.slide_w, self.renderer.slide_h))
        self.web.hide_page(bool(self.screen_mode) or self.board_shown())

    def go_by_hand(self, step):
        """A key, a tap or a remote: a running page gets it first, and passes it on at its last step."""
        waiting = self.renderer.entry_click_steps() if step > 0 else self.renderer.entry_step
        if self.web is None or waiting or not self.web.press(step):
            self.go(step)

    def go(self, step):
        if self.board_shown():
            self._board.leave()         # like a blanked screen: the first step only brings the slide back
            return
        hub = self.__dict__.get("_polls")
        if hub is not None and not self.screen_mode and not self.at_end and (
                hub.advance() if step > 0 else hub.back()):
            # The first "next" on a poll closes the voting (and shows a quiz's answer);
            # "previous" right after opens it again, in case it was closed by mistake.
            self.schedule_advance()
            return
        if self.screen_mode:
            # The first tap after blanking only brings the slide back.
            self.screen_mode = ""
            self.update()
            self.schedule_advance()
            return
        if self.loop and step > 0 and self.index + step >= len(self.pages):
            self.go_to(0)      # starts again from the first slide, until Esc
            return
        if self.at_end:
            if step > 0:
                self.reject()
            else:
                self.at_end = False
                self.show_page(built=True)      # the last slide as it was left: complete
            return
        renderer = self.renderer
        if (step > 0 and renderer.entry_click_steps()) or (step < 0 and renderer.entry_step):
            # Objects that come in "on click" come first; going back takes the last group away.
            DesignPreview.step(self, step)
            self.schedule_advance()
            return
        if self.leave_zoom():
            return
        target = self.index + step
        if target >= len(self.pages) and not self.editor.settings.get("end_page", True):
            self.reject()
            return
        if target >= len(self.pages):
            self.polls.leave()
            if self.__dict__.get("_countdowns"):
                self.countdowns.enter(None)
            if self.__dict__.get("_wheels"):
                self.wheels.enter(None)
            self.at_end = True
            self.renderer.motion.sync([])
            self.place_web()
            self.sync_slide_music()
            self.update()
            return
        if 0 <= target != self.index:
            self.index = target
            self.show_page(built=step < 0)

    def leave_zoom(self):
        """From a slide that was zoomed into, back out to the slide with its picture."""
        trail = self.__dict__.get("zoom_trail")
        back = trail.leave(self.index) if trail is not None else None
        if back is None:
            return False
        self.index, self.zoom_move = back
        self.show_page(built=True)
        return True

    def go_to(self, index):
        if self.board_shown():
            self._board.leave()
        self.screen_mode = ""
        self.at_end = False
        self.index = max(0, min(index, len(self.pages) - 1))
        self.show_page()

    def set_screen_mode(self, mode):
        if self.board_shown():
            self._board.leave()
        self.screen_mode = "" if self.screen_mode == mode else mode
        self.update()
        self.schedule_advance()

    # ----- slides that move on by themselves ---------------------------------------------------
    def schedule_advance(self):
        from PySide6.QtCore import QTimer
        from app.show_timing import advance_seconds
        self.place_web()
        if self.advance_timer is None:
            self.advance_timer = QTimer(self)
            self.advance_timer.setSingleShot(True)
            self.advance_timer.timeout.connect(self.auto_advance)
        self.advance_timer.stop()
        if self.screen_mode or self.at_end or not self.pages or self.board_shown():
            return
        seconds = advance_seconds(self.pages[self.index], self.options)
        if seconds > 0:
            self.advance_timer.start(round(seconds * 1000))

    def auto_advance(self):
        if self.screen_mode or self.at_end or not self.isVisible():
            return
        if self.index >= len(self.pages) - 1 and not self.loop and not (self.__dict__.get("zoom_trail") and self.zoom_trail.steps):
            return       # the last slide stays; a click ends the show as usual
        self.go(1)

    # ----- painting --------------------------------------------------------------------------
    def paintEvent(self, event):
        if self.screen_mode or self.at_end:
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor("#ffffff") if self.screen_mode == "white" else QColor("#000000"))
            if self.at_end:
                painter.setPen(QColor("#d9dbe0"))
                font = QFont("Segoe UI", 20)
                font.setWeight(QFont.Weight.DemiBold)
                painter.setFont(font)
                painter.drawText(self.rect().adjusted(0, 0, 0, -40), Qt.AlignmentFlag.AlignCenter, str(msg("End of the presentation")))
                font.setPointSize(12)
                font.setWeight(QFont.Weight.Normal)
                painter.setFont(font)
                painter.setPen(QColor("#8d9199"))
                painter.drawText(self.rect().adjusted(0, 60, 0, 0), Qt.AlignmentFlag.AlignCenter,
                                 str(msg("Tap the right side to leave, the left side to go back.")))
            painter.end()
        else:
            super().paintEvent(event)
        self.paint_guides()

    def paint_guides(self):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        if self.flash.state() == QVariantAnimation.State.Running and self.flash_side:
            glow = QColor(255, 255, 255, int(34 * float(self.flash.currentValue())))
            half = QRectF(rect.center().x() if self.flash_side > 0 else 0, 0, rect.width() / 2, rect.height())
            painter.fillRect(half, glow)
        level = self.hint_level
        if level > .01:
            # The slide stays clear: no lines or Previous/Next labels over it (a tap on the
            # left half still goes back, on the right half on). Labels sit on dark pills so they read on light and dark slides alike.
            def pill(text, anchor, align, size, weight):
                font = QFont("Segoe UI", size)
                font.setWeight(weight)
                painter.setFont(font)
                metrics = painter.fontMetrics()
                box = QRectF(0, 0, metrics.horizontalAdvance(text) + 30, metrics.height() + 14)
                if align == "left":
                    box.moveTopLeft(anchor)
                elif align == "right":
                    box.moveTopRight(anchor)
                box.moveTop(anchor.y() - box.height() / 2)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(16, 17, 22, int(150 * level)))
                painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
                painter.setPen(QColor(255, 255, 255, int(235 * level)))
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

            bottom = rect.height() - 34
        if level > .01 and self.editor.settings.get("show_hints", True):
            pill(str(msg("Hold or right-click for the menu")), QPointF(22, bottom), "left", 10, QFont.Weight.Normal)
            pill(f"{self.index + 1} / {len(self.pages)}", QPointF(rect.width() - 22, bottom), "right", 10, QFont.Weight.Normal)
        self.paint_board_button(painter)
        self.paint_caption_button(painter)
        self.paint_music_button(painter)
        self.paint_countdown_keys(painter)
        painter.end()

    def music_button_rect(self):
        """The small play / pause button of a slide's own music, left of the slide number."""
        if self.kiosk or self.screen_mode or self.at_end or self.current_slide_track() is None:
            return None
        player = self.slide_music.player if self.slide_music else None
        if player is None or player.source().isEmpty():
            return None
        font = QFont("Segoe UI", 10)
        number = QFontMetrics(font).horizontalAdvance(f"{self.index + 1} / {len(self.pages)}") + 30
        height = QFontMetrics(font).height() + 14
        right = self.width() - 22 - number - 10
        return QRectF(right - 64, self.height() - 34 - height / 2, 64, height)

    # ----- the seek bar of a slide's music -------------------------------------------------
    def toggle_music_bar(self):
        self.music_bar_open = not self.music_bar_open
        self.music_clock.start() if self.music_bar_open else self.music_clock.stop()
        self.update()

    def close_music_bar(self):
        if self.music_bar_open and not self.music_seeking:
            self.music_bar_open = False
            self.music_clock.stop()
            self.update()

    def music_bar_rect(self):
        """Above the music button, right-aligned with the slide number: time, track, length."""
        box = self.music_button_rect()
        if box is None or not self.music_bar_open:
            return None
        width = min(460.0, self.width() * .5)
        return QRectF(self.width() - 22 - width, box.top() - 12 - 44, width, 44)

    def music_track_rect(self):
        bar = self.music_bar_rect()
        return None if bar is None else QRectF(bar.left() + 64, bar.center().y() - 2, bar.width() - 128, 4)

    def seek_music(self, x):
        track = self.music_track_rect()
        player = self.slide_music.player if self.slide_music else None
        if track is None or player is None or player.duration() <= 0:
            return
        share = max(0.0, min(1.0, (x - track.left()) / track.width()))
        player.setPosition(int(share * player.duration()))
        self.update()

    def paint_music_bar(self, painter):
        bar = self.music_bar_rect()
        player = self.slide_music.player if self.slide_music else None
        if bar is None or player is None:
            return
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(16, 17, 22, 190))
        painter.drawRoundedRect(bar, bar.height() / 2, bar.height() / 2)
        duration, position = max(0, player.duration()), max(0, player.position())
        share = position / duration if duration else 0.0

        def clock(ms):
            seconds = int(ms) // 1000
            return f"{seconds // 60}:{seconds % 60:02d}"
        painter.setFont(QFont("Segoe UI", 10))
        painter.setPen(QColor(255, 255, 255, 220))
        painter.drawText(QRectF(bar.left() + 10, bar.top(), 50, bar.height()), Qt.AlignmentFlag.AlignCenter, clock(position))
        painter.drawText(QRectF(bar.right() - 60, bar.top(), 50, bar.height()), Qt.AlignmentFlag.AlignCenter,
                         clock(duration) if duration else "–:––")
        track = self.music_track_rect()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 70))
        painter.drawRoundedRect(track, 2, 2)
        painter.setBrush(QColor(255, 255, 255, 235))
        painter.drawRoundedRect(QRectF(track.left(), track.top(), track.width() * share, track.height()), 2, 2)
        painter.drawEllipse(QPointF(track.left() + track.width() * share, track.center().y()), 7, 7)

    def paint_music_button(self, painter):
        box = self.music_button_rect()
        if box is None:
            return
        self.paint_music_bar(painter)
        # It fades with the other guides but never quite away, so the music can always be stopped.
        level = 1.0 if self.music_bar_open else max(self.hint_level, .35)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(16, 17, 22, int(150 * level)))
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        white = QColor(255, 255, 255, int(235 * level))
        font = QFont("Segoe UI Symbol", 11)
        painter.setFont(font)
        painter.setPen(white)
        painter.drawText(QRectF(box.x() + 8, box.y(), 24, box.height()), Qt.AlignmentFlag.AlignCenter, "\u266a")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(white)
        cx, cy, s = box.right() - 20, box.center().y(), box.height() * .2
        if self.slide_music_playing():
            painter.drawRect(QRectF(cx - s * .9, cy - s, s * .6, s * 2))
            painter.drawRect(QRectF(cx + s * .3, cy - s, s * .6, s * 2))
        else:
            painter.drawPolygon(QPolygonF([QPointF(cx - s * .7, cy - s), QPointF(cx + s, cy), QPointF(cx - s * .7, cy + s)]))

    # ----- pointer, touch and pen ------------------------------------------------------------
    def mousePressEvent(self, event):
        self.wake_hint()
        if event.button() == Qt.MouseButton.RightButton:
            return  # the context menu event follows
        if event.button() != Qt.MouseButton.LeftButton:
            return
        bar = self.music_bar_rect()
        if bar is not None and bar.adjusted(-6, -10, 6, 10).contains(event.position()):
            self.music_seeking = True
            self.seek_music(event.position().x())
            return
        self._press = event.position()
        self._held = False
        self._carry = self.carry_from(event.position())
        self._model = self.model_at(event.position()) if self._carry is None else None       # carried, not turned
        if self._carry is None:
            self.hold_timer.start()             # resting on something that can be carried opens no menu

    def mouseMoveEvent(self, event):
        self.wake_hint()
        if self.music_seeking:
            self.seek_music(event.position().x())
            return
        if self._press is not None and (event.position() - self._press).manhattanLength() > TAP_SLOP:
            self.hold_timer.stop()
        if self._carry is not None:
            if self._carry.alive():
                self._carry.pull(event.position())
                return
            self._carry = None                  # another slide came up under the hand
        elif self._press is None:
            self.show_hand(event.position())
        if self._model is not None and not self._held:
            self.turn_model(event.position())

    def mouseReleaseEvent(self, event):
        self.hold_timer.stop()
        if self.music_seeking:
            self.music_seeking = False
            self._press = None
            return
        start, self._press = self._press, None
        held, self._held = self._held, False
        carry, self._carry = self._carry, None
        if carry is not None:
            if carry.let_go():
                return
            if (event.position() - start).manhattanLength() <= TAP_SLOP:
                self.follow_link(event.position())
            return      # a tap on it does not turn the page: the hand only missed
        if self.let_go_model():
            return      # a model was turned, not the page
        if event.button() != Qt.MouseButton.LeftButton or start is None or held:
            return
        if time.monotonic() - self._menu_closed < .35:
            return  # the tap that closed the menu
        moved = event.position() - start
        if abs(moved.x()) >= SWIPE and abs(moved.x()) > abs(moved.y()) * 1.4:
            if self.kiosk:
                return
            self.turn(1 if moved.x() < 0 else -1, start)
        elif moved.manhattanLength() <= TAP_SLOP * 2:
            music = self.music_button_rect()
            if music is not None and music.adjusted(-8, -8, 8, 8).contains(event.position()):
                if event.position().x() < music.left() + 32:
                    self.toggle_music_bar()      # the ♪ opens or closes the seek bar
                else:
                    self.toggle_slide_music()    # the other half plays or pauses
                self.wake_hint()
                return
            board = self.board_button_rect()
            if board is not None and self.hint_level > .3 and board.adjusted(-6, -8, 0, 4).contains(event.position()):
                self.open_board()
                return
            captions = self.caption_button_rect()
            if captions is not None and self.hint_level > .3 and captions.adjusted(-8, -8, 8, 4).contains(event.position()):
                self.captions.toggle()
                return
            if self.tap_contest(event.position()) or self.tap_cloud(event.position()):
                return
            if self.follow_link(event.position()) or self.tap_wheel(event.position()) or self.tap_countdown(event.position()):
                return
            if self.kiosk:
                return     # a kiosk turns its pages by itself
            plain = not (self.at_end or self.screen_mode or self.board_shown())     # there a tap always leads on
            if plain and not self.wants("tap_turns"):
                self.wake_hint()
                return
            onward = event.position().x() >= self.width() / 2 or plain and not self.wants("tap_left_back")
            self.turn(1 if onward else -1, event.position())

    # An object marked for it is carried about on the slide (app/show_move.py).
    _carry = None

    def movable_at(self, point):
        if self.screen_mode or self.at_end or self.kiosk or self.pixmap.isNull():
            return None
        contest = getattr(self.renderer, "contest", None)
        if contest is not None and contest.scene:
            return None
        from app.slide_links import slide_point
        spot = slide_point(self.slide_rect(), self.renderer.slide_w, self.renderer.slide_h, point)
        return self.moves.at(*spot) if spot is not None else None

    def carry_from(self, point):
        from app.show_move import Carry
        item = self.movable_at(point)
        return Carry(self.moves, item, point, self.slide_rect(), self.draw_carried) if item is not None else None

    def draw_carried(self, area):
        if self.renderer.glass() or not self.render_part([area]):
            self.render_frame()

    def show_hand(self, point):
        shape = Qt.CursorShape.OpenHandCursor if self.movable_at(point) is not None else Qt.CursorShape.PointingHandCursor
        if self.cursor().shape() != shape:
            self.setCursor(shape)

    def put_back(self):
        self.moves.put_back()
        self.render_frame()

    # A 3D model on the slide is turned with a finger, the pen or the mouse.
    _model = None
    _model_from = None      # where the hand was last, once it really pulls

    def model_at(self, point):
        turning = self.renderer.motion.turning
        if turning is None or not turning.moved or self.screen_mode or self.at_end or self.pixmap.isNull():
            return None
        from app.models import models
        from app.slide_links import slide_point
        spot = slide_point(self.slide_rect(), self.renderer.slide_w, self.renderer.slide_h, point)
        for item in reversed(self.renderer.items) if spot is not None else ():
            if not item.get("hidden") and QRectF(item["x"], item["y"], item["w"], item["h"]).contains(QPointF(*spot)):
                return item if item.get("model") and str(item["model"]["path"]) in models().loaded else None
        return None

    def turn_model(self, point):
        turning = self.renderer.motion.turning
        if self._model_from is None:
            if (point - self._press).manhattanLength() <= TAP_SLOP:
                return
            turning.grab(self._model)
            self._model_from = self._press
        moved, self._model_from = point - self._model_from, point
        turning.pull(self._model, moved.x(), moved.y())

    def let_go_model(self):
        item, self._model = self._model, None
        pulled, self._model_from = self._model_from is not None, None
        if pulled:
            self.renderer.motion.turning.drop(item)
            self.render_frame()         # full sharpness again
        return pulled

    def tap_contest(self, point):
        """A tap on a name on the contest's joining page."""
        contest = getattr(self.renderer, "contest", None)
        if contest is None or not contest.scene or self.screen_mode or self.at_end or self.pixmap.isNull():
            return False
        from app.slide_links import slide_point
        spot = slide_point(self.slide_rect(), self.renderer.slide_w, self.renderer.slide_h, point)
        return spot is not None and contest.tap(*spot)

    def cloud_shown(self):
        """The live word clouds of this slide, or None."""
        clouds = getattr(self.__dict__.get("_polls"), "clouds", None)
        return clouds if clouds is not None and clouds.items and not (self.screen_mode or self.at_end or self.board_shown()) else None

    def tap_cloud(self, point):
        """A tap on a word that came from a phone."""
        clouds = self.cloud_shown()
        if clouds is None or self.pixmap.isNull():
            return False
        from app.slide_links import slide_point
        spot = slide_point(self.slide_rect(), self.renderer.slide_w, self.renderer.slide_h, point)
        return spot is not None and clouds.tap(*spot)

    def follow_link(self, point):
        """A tap on an object that starts an animation or has a link does that, instead of turning the page."""
        if self.screen_mode or self.at_end:
            return False
        pixmap = getattr(self, "pixmap", None)
        if pixmap is None or pixmap.isNull():
            return False
        from PySide6.QtCore import QRect
        from app.slide_links import linked_item_at, open_address, resolve, slide_point
        size = pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(QPoint(0, 0), size)
        target.moveCenter(self.rect().center())
        spot = slide_point(QRectF(target), self.renderer.slide_w, self.renderer.slide_h, point)
        item = linked_item_at([one for _n, one in self.renderer.layered()], *spot) if spot else None
        uid = self.renderer.trigger_at(*spot) if spot else None
        if uid is not None and (item is None or self.renderer.trigger_waits(uid)):      # a link on it follows after its last step
            self.renderer.play_trigger(uid, self.editor.settings.get("animations_enabled", True))
            return True
        if item is None:
            return False
        where = resolve(item["link"], self.pages, self.index)
        if where and where[0] == "url":
            if self.wants("open_links"):
                open_address(where[1])
        elif where:
            if item.get("slide_zoom"):
                from app.slide_zoom import Trail
                trail = self.__dict__.setdefault("zoom_trail", Trail())
                self.zoom_move = trail.enter(self.index, where[1], item, (self.renderer.slide_w, self.renderer.slide_h))
            self.go_to(where[1])
        return True     # a link to nowhere (a deleted slide) does nothing rather than turn the page

    def mouseDoubleClickEvent(self, event):
        # A quick second tap is just another tap.
        self.mousePressEvent(event)

    def turn(self, step, where):
        self.flash_side = 1 if where.x() >= self.width() / 2 else -1
        self.flash.stop()
        self.flash.start()
        self.go_by_hand(step)

    def held_down(self):
        if self._press is None or not self.isVisible():
            return                      # the show was closed under the hand
        self._held = True
        self.open_menu(self.mapToGlobal(self._press.toPoint()))

    def contextMenuEvent(self, event):
        # Windows turns a touch press-and-hold into a right click as well: open the menu once.
        if self._held or self._carry is not None or time.monotonic() - self._menu_closed < .6:
            return
        self.open_menu(event.globalPos())

    # ----- menu ----------------------------------------------------------------------------------
    def build_menu(self):
        # The show's window has no light theme, so this is the app's menu in its dark greys, a little larger.
        from app.widgets.slide_menu import add_submenu, styled_menu
        menu = styled_menu(self, 14)

        def submenu(title):
            return add_submenu(menu, self, "", msg(title), 14)

        def mark(action, on):
            action.setCheckable(True)
            action.setChecked(on)
            return action

        # Moving: the everyday two, then the rest under one entry.
        end = self.at_end
        menu.addAction(str(msg("Next slide")), lambda: self.go(1)).setEnabled(not end)
        menu.addAction(str(msg("Previous slide")), lambda: self.go(-1)).setEnabled(self.index > 0 or end)
        jump = submenu("Go to slide")
        jump.addAction(str(msg("Start from the beginning")), lambda: self.go_to(0))
        jump.addSeparator()
        for number in range(len(self.pages)):
            mark(jump.addAction(f"{msg('Slide')} {number + 1}", lambda n=number: self.go_to(n)),
                 number == self.index and not end)
        menu.addSeparator()
        if self.moves.moved() and not end:
            menu.addAction(str(msg("Put the objects back")), self.put_back)
        menu.addAction(str(msg("Whiteboard")) + "\tD", self.open_board)
        mark(menu.addAction(str(msg("Black screen")) + "\tB", lambda: self.set_screen_mode("black")),
             self.screen_mode == "black")
        mark(menu.addAction(str(msg("White screen")) + "\tW", lambda: self.set_screen_mode("white")),
             self.screen_mode == "white")
        menu.addSeparator()
        hub = self.countdown_shown()
        if hub is not None:
            count = submenu("Countdown")
            count.addAction(str(msg("Pause" if hub.running() else "Start")) + "\tT", hub.toggle)
            count.addAction(str(msg("+{0} min", 1)) + "\t+", hub.add)
            count.addAction(str(msg("Start again")) + "\tR", hub.restart)
        hub = self.wheel_shown()
        if hub is not None:
            wheel = submenu("Name wheel")
            wheel.addAction(str(msg("Spin the wheel")) + "\tS", hub.spin)
            wheel.addAction(str(msg("All names back")), hub.reset)
        clouds = self.cloud_shown()
        if clouds is not None and clouds.taken_out():
            menu.addAction(str(msg("Bring back removed words")), clouds.bring_back)
        contest = getattr(self.__dict__.get("_polls"), "contest", None)
        from app.widgets.contest_strip import fill_names, fill_teams
        if contest is not None and contest.scene == "lobby":
            fill_teams(submenu("Teams"), contest)
        if contest is not None and contest.players:
            fill_names(submenu("Take out of the contest"), contest)
        tools = getattr(self, "tools", None)
        if tools is not None and tools.is_open():
            menu.addAction(str(msg("Close toolbox")), self.close_toolbox)
        else:
            menu.addAction(str(msg("Open toolbox")), self.open_toolbox)
        from app.widgets.caption_window import available
        if available():
            menu.addAction(str(msg("Turn off captions" if self.captions.running() else "Live captions")) + "\tC",
                           self.captions.toggle)
            menu.addAction(str(msg("Caption settings")), self.captions.settings)
        from app.phone_remote import phone_remote
        remote = phone_remote(self)
        if remote is not None and remote.status == "paired":
            menu.addAction(str(msg("Turn off the phone remote")), self.stop_phone_remote)
        else:
            from app import pro
            open_to_all = pro.allowed()                       # nothing pops up over the slides: closed, it only says so
            menu.addAction(str(msg("Control with your phone")) + "\tPro" + ("" if open_to_all else f" · {msg('Coming soon')}"),
                           self.open_phone_remote).setEnabled(open_to_all)
        # Sound: the slide's music, the playlist and where the sound goes, in one place.
        sound = submenu("Sound")
        if self.current_slide_track() is not None:
            sound.addAction(str(msg("Pause slide music" if self.slide_music_playing() else "Play slide music")),
                            self.toggle_slide_music)
        if self.playlist_tracks:
            if self.playlist_window is not None and self.playlist_window.isVisible():
                sound.addAction(str(msg("Close playlist")), self.close_playlist)
            else:
                sound.addAction(str(msg("Open playlist")), self.open_playlist)
        if not sound.isEmpty():
            sound.addSeparator()
        from app.audio_route import fill_audio_menu
        output = add_submenu(sound, self, "", msg("Sound output"), 14)
        fill_audio_menu(output)
        menu.addSeparator()
        # What the screen gets, to see at once whether it runs at its full resolution.
        size = real_size(self)
        menu.addAction(str(msg("Resolution: {0} × {1}", size.width(), size.height()))).setEnabled(False)
        menu.addAction(str(msg("Exit presentation")), self.reject)
        return menu

    # ----- phone remote ----------------------------------------------------------------------------
    def open_phone_remote(self):
        from app.phone_remote import open_phone_remote
        self.hold_timer.stop()
        open_phone_remote(self)

    def stop_phone_remote(self):
        from app.phone_remote import stop_phone_remote
        stop_phone_remote(self)

    def phone_state(self):
        from app.phone_picture import seen_key
        page = self.pages[self.index] if self.pages else {}
        return {"slide": self.index + 1, "total": len(self.pages), "mode": self.screen_mode, "end": self.at_end,
                "notes": page.get("speaker_notes", "") if self.wants("phone_notes") else "", "elapsed": time.monotonic() - self.shown_at,
                "light": bool(getattr(self.editor, "_theme_is_light", False)),
                "thumb_key": (self.index, self.at_end, *seen_key(self.renderer))}

    @property
    def phone_music(self):
        music = self.__dict__.get("_phone_music")
        if music is None:
            from app.phone_music import PhoneMusic
            music = self._phone_music = PhoneMusic(
                lambda: self.playlist_tracks, self.playlist_panel, self.phone_slide_music)
        return music

    @property
    def phone_laser(self):
        laser = self.__dict__.get("_phone_laser")
        if laser is None:
            from app.phone_laser import PhoneLaser
            from app.widgets.toolbox import PresenterTools
            laser = self._phone_laser = PhoneLaser(
                self, lambda: PresenterTools(self, self.slide_rect, lambda: self.pixmap, boxed=False, by_hand=False, blank=self.blank))
        return laser

    @property
    def phone_models(self):
        models = self.__dict__.get("_phone_models")
        if models is None:
            from app.phone_models import PhoneModels
            models = self._phone_models = PhoneModels(
                self, lambda: self.renderer, lambda: not (self.screen_mode or self.at_end or self.board_shown()), self.render_frame)
        return models

    def phone_slide_music(self):
        from app.widgets.music_player import track_name
        track = self.current_slide_track()
        music = self.slide_music
        if track is None or music is None or music.player is None or music.key is None:
            return None
        return music, track_name(track)

    def phone_thumbnail(self):
        if self.at_end or not self.pages:
            return None
        from app.phone_picture import seen_picture
        return seen_picture(self.editor, self.renderer)

    def phone_action(self, action):
        self.remote_action(action)

    # ----- presenter toolbox -------------------------------------------------------------------
    def slide_rect(self):
        size = self.pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        rect = QRectF(0, 0, size.width(), size.height())
        rect.moveCenter(QRectF(self.rect()).center())
        return rect

    def blank(self):
        """No slide is seen: what was drawn on it is not either."""
        return bool(self.screen_mode or self.at_end)

    def open_toolbox(self):
        from app.widgets.toolbox import PresenterTools
        tools = getattr(self, "tools", None)
        if tools is not None and tools.is_open():
            return tools
        self.tools = PresenterTools(self, self.slide_rect, lambda: self.pixmap, blank=self.blank)
        return self.tools

    def close_toolbox(self):
        tools = getattr(self, "tools", None)
        if tools is not None and tools.is_open():
            tools.close()
        self.tools = None

    def open_menu(self, global_point):
        self.hold_timer.stop()
        menu = self.build_menu()
        self.active_menu = menu
        try:
            self.run_menu(menu, global_point)
        finally:
            self.active_menu = None
            self._menu_closed = time.monotonic()
            menu.deleteLater()

    @staticmethod
    def run_menu(menu, global_point):
        menu.exec(global_point)

    # ----- keys --------------------------------------------------------------------------
    def remote_accepts(self, action, key=""):
        return True

    def remote_action(self, action):
        self.wake_hint()
        if self.kiosk and action != "start":
            return
        if action in ("next", "previous"):
            self.go_by_hand(1 if action == "next" else -1)
        elif action in ("black", "white"):
            self.set_screen_mode(action)
        elif action == "start":
            super().reject()                   # from the phone: nobody is at the computer to answer a question

    def reject(self):
        from app.contest import may_end
        if self.at_end or may_end(self, self.__dict__.get("_polls")):
            super().reject()

    def keyPressEvent(self, event):
        key = event.key()
        self.wake_hint()
        if self.kiosk and key != Qt.Key.Key_Escape:
            return     # only Esc ends a kiosk show
        if key != Qt.Key.Key_Escape and self.web is not None and not self.renderer.entry_click_steps() and self.web.type(event):
            return
        if key in (Qt.Key.Key_Right, Qt.Key.Key_Space, Qt.Key.Key_PageDown, Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.go_by_hand(1)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_PageUp, Qt.Key.Key_Up, Qt.Key.Key_Backspace):
            self.go_by_hand(-1)
        elif key == Qt.Key.Key_Home:
            self.go_to(0)
        elif key == Qt.Key.Key_End:
            self.go_to(len(self.pages) - 1)
        elif key in (Qt.Key.Key_B, Qt.Key.Key_Period):
            self.set_screen_mode("black")
        elif key in (Qt.Key.Key_W, Qt.Key.Key_Comma):
            self.set_screen_mode("white")
        elif key == Qt.Key.Key_S and not event.modifiers() and self.wheel_shown() is not None:
            self.wheels.spin()
        elif self.countdown_shown() and key in (Qt.Key.Key_T, Qt.Key.Key_R, Qt.Key.Key_Plus):
            self.countdown_command({Qt.Key.Key_T: "toggle", Qt.Key.Key_R: "again"}.get(key, "more"))
        elif key == Qt.Key.Key_Z and event.modifiers() == Qt.KeyboardModifier.ControlModifier and self.__dict__.get("tools"):
            self.tools.state.undo()
        elif key == Qt.Key.Key_D and not event.modifiers() and not event.isAutoRepeat():
            if self.board_shown():
                self._board.leave()
            else:
                self.open_board()
        elif key == Qt.Key.Key_C and not event.modifiers() and not event.isAutoRepeat():
            from app.widgets.caption_window import available
            if available():
                self.captions.toggle()
        elif key == Qt.Key.Key_Menu:
            self.open_menu(self.mapToGlobal(self.rect().center()))
        else:
            super().keyPressEvent(event)

    def show_page(self, built=False):
        self.at_end = False
        tools = getattr(self, "tools", None)
        if tools is not None and tools.is_open():
            tools.new_slide()
        super().show_page(built)
        if any(asks_phones(item) for item in self.renderer.items) or self.__dict__.get("_polls"):
            self.polls.enter(self.renderer.items)
        if any(item.get("countdown") for item in self.renderer.items) or self.__dict__.get("_countdowns"):
            if self.loop:
                self.countdowns.forget_over(self.index)     # the next round counts again
            self.countdowns.enter(self.index, self.renderer.items)
        if any(item.get("type") == "wheel" for item in self.renderer.items) or self.__dict__.get("_wheels"):
            self.wheels.enter(self.index, self.renderer.items)
        self.sync_slide_music()
        QTimer.singleShot(0, self, self.place_web)           # once the show has its size
        if self.advance_timer is not None or self.loop or self.kiosk or any(
                page.get("advance_after") for page in self.pages):
            self.schedule_advance()

    # ----- music ---------------------------------------------------------------------------------
    def current_slide_track(self):
        if getattr(self, "at_end", False) or not self.pages:
            return None
        track = self.pages[self.index].get("slide_audio")
        return track if track and track.get("path") else None

    def sync_slide_music(self):
        """A slide's own music plays while that slide is shown, and stops when it leaves."""
        if not hasattr(self, "playlist_tracks"):
            return
        track = self.current_slide_track()
        if track is None and self.slide_music is None:
            return
        if self.slide_music is None:
            from app.widgets.media import SlideMusic
            self.slide_music = SlideMusic(self)
            self.slide_music.playingChanged.connect(lambda _: self.update())
        key = (self.index, track.get("path")) if track else None
        if self.slide_music.key != key and getattr(self, "music_clock", None) is not None:
            self.music_bar_open = False      # a new slide starts with the seek bar closed
            self.music_clock.stop()
        try:
            self.slide_music.enter(key, track, self.music_folder)
        except ValueError:
            self.slide_music.clear()

    def slide_music_playing(self):
        player = self.slide_music.player if self.slide_music else None
        return bool(player and player.isPlaying())

    def toggle_slide_music(self):
        if self.slide_music is not None:
            self.slide_music.toggle()

    def playlist_panel(self, make=True):
        """The playlist's player; the phone remote uses it without its window covering the slide."""
        if self.playlist_window is None and make and self.playlist_tracks:
            from app.widgets.music_player import PlaylistPlayer
            panel = self.playlist_window = PlaylistPlayer(self, self.playlist_tracks, self.music_folder)
            area = self.geometry()
            panel.move(area.right() - panel.width() - 36, area.bottom() - panel.height() - 60)
        return self.playlist_window

    def open_playlist(self):
        if self.playlist_panel() is None:
            return None
        self.playlist_window.showNormal()
        self.playlist_window.raise_()
        self.playlist_window.activateWindow()
        return self.playlist_window

    def close_playlist(self):
        if self.playlist_window is not None:
            self.playlist_window.stop()
            self.playlist_window.close()
            self.playlist_window.deleteLater()
            self.playlist_window = None
        self.activateWindow()
        self.setFocus()

    def stop_music(self):
        if self.slide_music is not None:
            self.slide_music.clear()
        self.close_playlist()
