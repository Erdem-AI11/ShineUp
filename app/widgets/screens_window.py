"""Before a live show: the screens of this computer, drawn as they stand on the desk. One has the controls, one the
slide; a tap moves the slide to another. Below them, what to do when there is only one, and where the sound goes."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from app import displays
from app.widgets.choice_box import ChoiceBox
from app.core import localized_widget, msg, set_caption
from app.design import CORNER, NOTE, face, tokens
from app.widgets.tool_parts import ToolWindow

WIDEST = 250            # of a drawn screen


def pixels(screen):
    size = screen.geometry().size() * screen.devicePixelRatio()
    return round(size.width()), round(size.height())


class Monitor(QAbstractButton):
    """One screen: what will be on it, its name and its size."""

    def __init__(self, number, screen, width, picture):
        super().__init__()
        self.name = f"{number + 1}  {displays.screen_name(screen)}"
        across, down = pixels(screen)
        self.size_, self.picture, self.role = f"{across} × {down}", picture, ""
        self.glass = QRectF(1, 1, width - 2, min(width * .75, (width - 2) * down / max(1, across)))
        self.setFixedSize(width, round(width * 9 / 16) + 66)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(f"{self.name}, {self.size_}")

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        room = self.height() - 66
        glass = QRectF(self.glass)
        if glass.height() > room:                                   # an upright screen
            glass.setSize(glass.size() * (room / glass.height()))
        glass.moveCenter(QRectF(0, 0, self.width(), room).center())
        glass.moveBottom(room)
        case = "#c3c8ce" if c["light"] else "#3a3e44"
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(case))
        p.drawRoundedRect(glass, CORNER, CORNER)
        middle = glass.center().x()
        p.drawRect(QRectF(middle - 9, glass.bottom(), 18, 9))
        p.drawRoundedRect(QRectF(middle - 30, glass.bottom() + 8, 60, 3), 1, 1)
        inside = glass.adjusted(4, 4, -4, -4)
        p.fillRect(inside, QColor("#0d0e10"))
        if self.role == "slides":
            self.draw_slide(p, inside)
        elif self.role == "control":
            self.draw_control(p, inside, c)
        if self.isEnabled() and (self.underMouse() or self.hasFocus()):
            p.setPen(QPen(QColor(c["muted"]), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(glass.adjusted(.5, .5, -.5, -.5), CORNER, CORNER)
        for words, top, strong, ink in ((self.name, room + 20, True, c["ink"]), (self.size_, room + 40, False, c["muted"])):
            p.setFont(face(NOTE + 1 if strong else NOTE, strong))
            p.setPen(QColor(ink))
            words = QFontMetricsF(p.font()).elidedText(words, Qt.TextElideMode.ElideRight, self.width() - 4)
            p.drawText(QRectF(0, top, self.width(), 20), Qt.AlignmentFlag.AlignCenter, words)
        p.end()

    def draw_slide(self, p, box):
        if self.picture is None or self.picture.isNull():
            p.fillRect(box, QColor("#f2f3f5"))
            return
        size = self.picture.size().toSizeF().scaled(box.size(), Qt.AspectRatioMode.KeepAspectRatio)
        shown = QRectF(0, 0, size.width(), size.height())
        shown.moveCenter(box.center())
        p.drawPixmap(shown, self.picture, QRectF(self.picture.rect()))

    def draw_control(self, p, box, c):
        """Live Control in small: the slide on air, the next one, and the row of slides."""
        p.fillRect(box, QColor("#f4f5f6" if c["light"] else "#1d1f22"))
        gap, block = box.width() * .035, QColor("#d3d7dc" if c["light"] else "#34373c")
        w, h = box.width() - 3 * gap, box.height() - 3 * gap
        now = QRectF(box.x() + gap, box.y() + gap, w * .7, h * .72)
        p.fillRect(now, block)
        self.draw_slide(p, now)
        p.fillRect(QRectF(now.right() + gap, now.y(), w * .3, h * .3), block)
        p.fillRect(QRectF(now.right() + gap, now.y() + h * .3 + gap, w * .3, h * .42 - gap), block)
        width = (box.width() - 7 * gap) / 6
        for n in range(6):
            p.fillRect(QRectF(box.x() + gap + n * (width + gap), now.bottom() + gap, width, h * .28), block)


class Monitors(QWidget):
    """All of them, from left to right as Windows has them. Control and slides are never on the same one."""
    changed = Signal()

    def __init__(self, picture):
        super().__init__()
        self.setObjectName("toolPlain")
        self.picture, self.screens = picture, []
        self.control = self.slides = -1             # numbers in `screens`; slides -1: only in Live Control
        self.tiles, self.groups = {}, {}
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 4, 0, 0)
        self.row.setSpacing(24)

    def set_screens(self, found, here):
        """here: the screen Shine Up is on; it has the controls. A screen that just came gets the slide."""
        kept = [self.screens[n] if 0 <= n < len(self.screens) else None for n in (self.control, self.slides)]
        only_control = bool(self.screens) and len(self.screens) > 1 and self.slides < 0
        self.screens = list(found)
        self.control = next((n for one in (kept[0], here) for n, s in enumerate(found) if s is one), 0)
        others = [n for n in range(len(found)) if n != self.control]
        self.slides = next((n for n in others if found[n] is kept[1]), others[0] if others and not only_control else -1)
        self.build()

    def build(self):
        while self.row.count():
            entry = self.row.takeAt(0)
            if entry.widget():
                entry.widget().hide()
                entry.widget().deleteLater()
        self.tiles, self.groups = {}, {}
        many = len(self.screens) > 1
        width = min(WIDEST, (600 - 24 * (len(self.screens) - 1)) // max(1, len(self.screens)))
        self.row.addStretch()
        order = sorted(range(len(self.screens)), key=lambda n: (self.screens[n].geometry().x(), self.screens[n].geometry().y()))
        for number in order:
            holder = QWidget()
            holder.setObjectName("toolPlain")
            column = QVBoxLayout(holder)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(8)
            tile = self.tiles[number] = Monitor(number, self.screens[number], width, self.picture)
            tile.setEnabled(many)
            tile.clicked.connect(lambda _=False, n=number: self.give("slides", n))
            column.addWidget(tile)
            if many:
                picks = QHBoxLayout()
                picks.setSpacing(6)
                group = self.groups[number] = QButtonGroup(holder)
                group.setExclusive(False)
                for ident, (role, words) in enumerate((("control", "Control"), ("slides", "Slide"))):
                    button = localized_widget(QPushButton, msg(words))
                    button.setObjectName("pick")
                    button.setCheckable(True)
                    button.setCursor(Qt.CursorShape.PointingHandCursor)
                    button.setAccessibleName(f"{msg(words)}: {tile.name}")
                    button.clicked.connect(lambda _=False, r=role, n=number: self.give(r, n, True))
                    group.addButton(button, ident)
                    picks.addWidget(button, 1)
                column.addLayout(picks)
            self.row.addWidget(holder)
        self.row.addStretch()
        self.show_roles()

    def give(self, role, number, again=False):
        """The screen gets this part; the one that had it takes the other. The slide's own button, tapped once more,
        takes the slide off: then it is only in Live Control."""
        if role == "slides":
            if number == self.slides:
                self.slides = -1 if again else number
            else:
                if number == self.control:
                    self.control = self.slides if self.slides >= 0 else next(n for n in range(len(self.screens)) if n != number)
                self.slides = number
        elif number != self.control:
            if number == self.slides:
                self.slides = self.control
            self.control = number
        self.show_roles()
        self.changed.emit()

    def show_roles(self):
        for number, tile in self.tiles.items():
            tile.role = "control" if number == self.control and len(self.screens) > 1 else \
                "slides" if number == self.slides or len(self.screens) == 1 else ""
            tile.update()
            if number in self.groups:
                self.groups[number].button(0).setChecked(number == self.control)
                self.groups[number].button(1).setChecked(number == self.slides)

    def chosen(self):
        """(the screen with the controls, the slide's screen or None)"""
        return tuple(self.screens[n] if 0 <= n < len(self.screens) else None for n in (self.control, self.slides))


class ScreensWindow(ToolWindow):
    def __init__(self, parent, name, picture=None):
        super().__init__(parent, "Presentation screens")
        self.window_, self.solo, self.soft, self.sound_touched = parent, False, [], False
        self.setFixedWidth(640)
        subject = QLabel()
        subject.setObjectName("toolMuted")
        subject.setTextFormat(Qt.TextFormat.PlainText)
        subject.setText(QFontMetricsF(subject.font()).elidedText(name, Qt.TextElideMode.ElideRight, 330))
        self.head.insertWidget(1, subject)
        self.head.setSpacing(10)
        self.monitors = Monitors(picture)
        self.body.addWidget(self.monitors)

        self.help = QWidget()
        self.help.setObjectName("toolPlain")
        column = QVBoxLayout(self.help)
        column.setContentsMargins(0, 4, 0, 4)
        column.setSpacing(4)
        self.help_title, self.help_text = QLabel(), QLabel()
        self.help_title.setObjectName("toolTitle")
        self.help_text.setObjectName("toolMuted")
        for label in (self.help_title, self.help_text):
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(label)
        row = QHBoxLayout()
        row.setContentsMargins(0, 8, 0, 0)
        row.addStretch()
        self.sharp = self.key("Use full resolution", self.sharpen)
        self.extend = self.key("Extend screens", self.extend_screens)
        self.cast = self.key("Connect to a wireless display", displays.open_cast_panel)
        self.settings_key = self.key("Display settings", displays.open_display_settings)
        for button in (self.sharp, self.extend, self.cast, self.settings_key):
            row.addWidget(button)
        row.addStretch()
        column.addLayout(row)
        self.body.addWidget(self.help)

        from app.audio_route import route
        self.route = route()
        row = QHBoxLayout()
        row.setContentsMargins(0, 8, 0, 0)
        row.setSpacing(16)
        words = localized_widget(QLabel, msg("Sound output"))
        self.sound = ChoiceBox()
        self.sound.setAccessibleName(str(msg("Sound output")))
        self.sound.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.sound.activated.connect(lambda _n: setattr(self, "sound_touched", True))
        words.setBuddy(self.sound)
        row.addWidget(words)
        row.addWidget(self.sound, 1)
        self.body.addLayout(row)

        row = QHBoxLayout()
        row.setContentsMargins(0, 8, 0, 0)
        row.setSpacing(8)
        row.addStretch()
        self.here = self.key("Present on this screen", self.present_here)
        set_caption(self.here, "setToolTip", msg("Full screen on this screen: tap right for the next slide, left for the previous; hold for the menu."))
        self.start = self.key("Start live control", self.accept)
        row.addWidget(self.here)
        row.addWidget(self.start)
        self.body.addLayout(row)

        self.monitors.changed.connect(self.suggest_sound)
        self.look_again()
        app = QApplication.instance()
        app.screenAdded.connect(self.look_again)
        app.screenRemoved.connect(self.look_again)
        # Switching Duplicate/Extend in Windows does not always reach Qt as a screen change; look again.
        self.watch = QTimer(self, interval=1500)
        self.watch.timeout.connect(self.refresh_help)
        self.watch.start()

    def key(self, words, call):
        button = localized_widget(QPushButton, msg(words))
        button.setAutoDefault(False)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _=False: call())
        return button

    def done(self, result):
        self.watch.stop()
        app = QApplication.instance()
        app.screenAdded.disconnect(self.look_again)
        app.screenRemoved.disconnect(self.look_again)
        if result:
            self.route.choose(self.sound.currentData())
        super().done(result)

    def present_here(self):
        self.solo = True
        self.accept()

    # ----- the screens ------------------------------------------------------------------------------------------
    def look_again(self, *_):
        self.monitors.set_screens(QApplication.screens(), self.window_.screen())
        # Without a second screen (a laptop, a touch board) the slides simply fill this one.
        single = len(self.monitors.screens) < 2
        for button, main in ((self.here, single), (self.start, not single)):
            button.setObjectName("primary" if main else "")
            button.setDefault(main)
            button.style().unpolish(button)
            button.style().polish(button)
        self.suggest_sound()
        self.refresh_help()

    def refresh_help(self):
        """With one screen, how to reach a TV or projector; with a soft one, how to make it sharp."""
        from app.sharp_display import text_for, title_for
        mirrored, single, self.soft = displays.displays_mirrored(), len(self.monitors.screens) < 2, displays.soft_displays()
        if self.soft:
            title, text = title_for(self.soft[0]), text_for(self.soft[0])
        elif mirrored:
            title = msg("The TV or projector is mirroring this screen")
            text = msg("Extend the screens and the slides get a screen of their own.")
        else:
            title = msg("Only this screen was found")
            text = msg("Connect the TV or projector with a cable, or wirelessly.")
        self.help_title.setText(str(title))
        self.help_text.setText(str(text))
        self.sharp.setVisible(bool(self.soft))
        self.extend.setVisible(mirrored)
        self.cast.setVisible(not self.soft and not mirrored)
        shown = single or bool(self.soft)
        if shown == self.help.isHidden():
            self.help.setVisible(shown)
        if self.isVisible():
            self.adjustSize()

    def extend_screens(self):
        if not displays.extend_displays():
            displays.open_display_settings()

    def sharpen(self):
        from app.sharp_display import fix
        if self.soft and fix(self, self.soft[0]):
            self.look_again()

    # ----- the sound goes with the picture: a TV's own speakers are picked for it ---------------------------------
    def suggest_sound(self):
        control, slides = self.monitors.chosen()
        found = None if self.sound_touched else self.speakers_of(slides or control)
        wanted = self.sound.currentData() if self.sound_touched else found or self.route.device_id
        self.sound.clear()
        usual = self.route.default_name()
        self.sound.addItem(str(msg("System default")) + (f" · {usual}" if usual else ""), None)
        for ident, name in self.route.available():
            self.sound.addItem(name, ident)
        self.sound.setCurrentIndex(next((n for n in range(self.sound.count()) if self.sound.itemData(n) == wanted), 0))

    def speakers_of(self, screen):
        """If Windows lists some under the screen's name. A mirrored TV hides inside the one screen."""
        if screen is None:
            return None
        info = displays.windows_screen_info(screen) or []
        names = [friendly for friendly, internal, _ in info if friendly and not internal] or [displays.qt_screen_name(screen)]
        return next((found for found in map(self.route.match_screen, names) if found), None)


def first_slide(folder, manifest):
    """The kept picture of the presentation's first slide."""
    files = manifest.get("slides") or manifest.get("design_files") or []
    return QPixmap(str(folder / "slides" / str(files[0]))) if files else QPixmap()
