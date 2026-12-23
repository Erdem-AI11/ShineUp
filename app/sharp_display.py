"""A smart board or TV that Windows feeds below its own resolution, or in another shape.

The display then blows the picture up itself: slides look soft, and text squashed (a 4:3 picture
spread over a 16:9 board) or stretched. Shine Up draws every slide at the screen's real resolution,
so the fix is the display's own resolution, which Windows Settings marks "Recommended".
"""
import json
from pathlib import Path

from PySide6.QtCore import QEventLoop, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from app import core
from app.core import msg
from app.displays import (best_resolution, device_for_screen, open_display_settings, screen_for_device, set_resolution,
                          soft_displays, use_native_resolution)

CHECK_SECONDS = 10

_asked = set()  # (device, drawn): asked once per run, "Present as it is" is not asked again


def size_text(size):
    return f"{size[0]} × {size[1]}"


def title_for(entry):
    return str(msg("{0} is not at full resolution", entry[0]))


def text_for(entry):
    name, _device, drawn, native, mirrored = entry
    text = str(msg("It is running at {0}, but its own resolution is {1}, so slides look blurry and text looks "
                   "squashed or stretched.", size_text(drawn), size_text(native)))
    if mirrored:
        text += " " + str(msg("The screens mirror each other (\"Duplicate\"), so both share one resolution."))
    return text


def settle(milliseconds=900):
    """Let Qt see the new screen size before a show is placed on it."""
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def settle_at(device, size, patience=6000):
    """Wait until Qt knows the display's new size: a TV takes a few seconds to take up 4K, and a show
    placed before that opened at the old, smaller size."""
    settle()
    waited = 900
    while waited < patience:
        screen = screen_for_device(device)
        if screen is None:
            return
        area, ratio = screen.geometry(), screen.devicePixelRatio()
        if abs(area.width() * ratio - size[0]) <= 4 and abs(area.height() * ratio - size[1]) <= 4:
            return
        settle(150)
        waited += 150


def fix(parent, entry):
    """Switch the display to its own resolution; if Windows refuses, open Display settings."""
    name, device, _drawn, native, _mirrored = entry
    if use_native_resolution(device, native):
        settle_at(device, native)
        return True
    open_display_settings()
    QMessageBox.information(parent, title_for(entry),
                            str(msg("Windows did not accept the change. In Display settings, choose the resolution "
                                    "marked Recommended for {0}.", name)))
    return False


def found_soft(device=None):
    return soft_displays(device) if device else soft_displays()


def offer_sharp_display(parent, device=None):
    """Before a show: if a TV or board runs below its resolution, say why it looks bad and offer the fix."""
    for entry in found_soft(device):
        offer_entry(parent, entry)


def offer_entry(parent, entry):
    """The warning with "Use full resolution" for one display, once per run."""
    key = (entry[1], entry[2])
    if key in _asked:
        return
    _asked.add(key)
    box = QMessageBox(parent)
    box.setWindowTitle(title_for(entry))
    box.setText(text_for(entry))
    sharp = box.addButton(str(msg("Use full resolution")), QMessageBox.ButtonRole.AcceptRole)
    stay = box.addButton(str(msg("Present as it is")), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(sharp)
    for button in (sharp, stay):
        # Wide enough for the bold caption the message card gives it, in every language.
        font = QFont(button.font())
        font.setPointSizeF(10)
        font.setBold(True)
        button.setMinimumWidth(QFontMetrics(font).horizontalAdvance(button.text()) + 56)
    box.exec()
    if box.clickedButton() is sharp:
        fix(parent, entry)


# ----- automatic: switched for the show, checked on screen, set back afterwards -------------------

KINDS = ("ok", "missed", "refused", "unreachable")


def memory_file():
    """Which displays were checked already: "ok" (keep switching, ask no more), "missed" (no answer
    once: asked again the next time), "refused", or "unreachable" (said once)."""
    return Path(core.SETTINGS_FILE).with_name("displays.json")


def load_memory():
    try:
        data = json.loads(memory_file().read_text(encoding="utf-8"))
        return {kind: list(data.get(kind, [])) for kind in KINDS}
    except (OSError, ValueError, TypeError, AttributeError):
        return {kind: [] for kind in KINDS}


def remember(kind, key):
    memory = load_memory()
    for name in KINDS:
        if key in memory[name]:
            memory[name].remove(key)
    memory[kind].append(key)
    try:
        path = memory_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(memory, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def display_key(entry):
    name, _device, _drawn, native, _mirrored = entry
    return f"{name}|{native[0]}x{native[1]}"


class ResolutionCheck(QWidget):
    """A big card on the board: "Does the picture look right?" Yes, or back in 10 seconds by itself."""
    answered = Signal(bool)

    def __init__(self, screen, name, size):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("resolutionCheck")
        self.setStyleSheet("#resolutionCheck {background: transparent;}")
        self.left = CHECK_SECONDS
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 34, 40, 32)
        layout.setSpacing(12)
        title = QLabel(str(msg("Does the picture look right?")))
        title.setStyleSheet("color:#f4f5f6;font-size:24pt;font-weight:700;background:transparent;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = QLabel(str(msg("{0} now runs at {1}. Without an answer it goes back by itself.", name,
                              size_text(size))))
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text.setStyleSheet("color:#c9cbd2;font-size:13pt;background:transparent;")
        layout.addWidget(title)
        layout.addWidget(text)
        layout.addSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.yes = QPushButton(str(msg("Yes, it looks right")))
        self.back = QPushButton()
        for button, accent in ((self.yes, True), (self.back, False)):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(56)
            button.setStyleSheet(
                "QPushButton {border-radius:12px;font-size:14pt;font-weight:600;padding:0 28px;"
                + ("background:#eb5d3a;color:white;border:0;} QPushButton:hover {background:#ef785a;}" if accent else
                   "background:transparent;color:#f4f5f6;border:1px solid #4a4c55;} QPushButton:hover {border-color:#FF9F87;}"))
            row.addWidget(button)
        layout.addLayout(row)
        self.yes.clicked.connect(lambda: self.answered.emit(True))
        self.back.clicked.connect(lambda: self.answered.emit(False))
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)
        self.show_count()
        self.setFixedWidth(min(720, max(420, screen.geometry().width() - 80)))
        self.adjustSize()
        area = screen.geometry()
        self.setScreen(screen)
        self.move(area.center().x() - self.width() // 2, area.center().y() - self.height() // 2)

    def show_count(self):
        self.back.setText(str(msg("Go back ({0})", self.left)))

    def start(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.timer.start()

    def tick(self):
        self.left -= 1
        if self.left <= 0:
            self.timer.stop()
            self.answered.emit(False)
            return
        self.show_count()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, 18)
        painter.fillPath(path, QColor("#1b1c20"))
        painter.setPen(QPen(QColor("#3a3c44"), 1))
        painter.drawPath(path)


def confirm_display(window, device, name, size):
    """Ask on the board (and on the presenter's screen, when that is another one).

    True: it looks right. False: go back. None: nobody answered, so go back as well."""
    screens = [screen for screen in (screen_for_device(device), window.screen()) if screen is not None]
    screens = list(dict.fromkeys(screens)) or [window.screen()]
    cards = [ResolutionCheck(screen, name, size) for screen in screens]
    loop = QEventLoop()
    result = []

    def answer(value):
        if not result:
            result.append(value)
            loop.quit()

    for card in cards:
        card.answered.connect(lambda value, card=card: answer(value if value or card.left > 0 else None))
        card.start()
    if not result:
        loop.exec()
    for card in cards:
        card.timer.stop()
        card.close()
        card.deleteLater()
    return result[0] if result else None


def say_unreachable(window, entry):
    """The display could show more, but this computer cannot send it that much: said once, with a hint."""
    name, _device, drawn, native, _mirrored = entry
    QMessageBox.information(window, title_for(entry),
                            str(msg("{0} can show {1}, but over this connection the computer only sends {2}. Try "
                                    "another HDMI port or a cable made for 4K.", name, size_text(native), size_text(drawn))))


def prepare_show(window, screen=None):
    """Before a show: run every TV or board that is below its own resolution at the best one it takes.

    The first time on a display, a card asks whether it looks right and goes back by itself after 10
    seconds without a yes (a display that cannot show the new size stays usable). A display that went
    back is not switched again: it gets the warning with its button instead. Returns restore(), which
    sets every switched display back when the show ends, so the room's computer keeps its own setting.

    screen: where a one-screen show opens; then only that display is looked at, a built-in one too."""
    shown_on = device_for_screen(screen) if screen is not None else None
    changed = []

    def restore():
        while changed:
            device, size = changed.pop()
            set_resolution(device, size)

    if not window.settings.get("auto_full_resolution", True):
        offer_sharp_display(window, shown_on)
        return restore
    memory = load_memory()
    for entry in found_soft(shown_on):
        name, device, drawn, native, mirrored = entry
        key = display_key(entry)
        target = None if key in memory["refused"] else best_resolution(device, drawn, native)
        if target is None and key not in memory["refused"] and not mirrored:
            if key not in memory["unreachable"]:
                remember("unreachable", key)
                say_unreachable(window, entry)
            continue
        if target is None or not set_resolution(device, target):
            offer_entry(window, entry)
            continue
        changed.append((device, drawn))
        settle_at(device, target)
        if key in memory["ok"]:
            continue
        answer = confirm_display(window, device, name, target)
        if answer:
            remember("ok", key)
        else:
            changed.pop()
            set_resolution(device, drawn)
            settle()
            # "Go back", or no answer twice: next show the warning instead.
            remember("missed" if answer is None and key not in memory["missed"] else "refused", key)
    return restore


def restore_display(window):
    """Set back what prepare_show switched for this window's show (once)."""
    restore = getattr(window, "_display_restore", None)
    window._display_restore = None
    if restore is not None:
        restore()
