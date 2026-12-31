"""Presenter remotes (clickers): the keys they send, which action each key does, and the
event filter that turns those keys into slide changes wherever a show is running.

Most remotes act like a keyboard: Page Down / Page Up for next and previous, B or "." for a
black screen, and F5 / Shift+F5 / Esc on the start button. Every action can be given other
keys in Settings → Presenter remote."""
from PySide6.QtCore import QEvent, QObject, QTimer, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QHBoxLayout, QLineEdit, QPlainTextEdit,
                               QPushButton, QTextEdit, QWidget)

from app.core import msg, set_caption

# (action, label, explanation) in the order Settings shows them.
ACTIONS = (
    ("next", "Next slide", "Moves the show forward."),
    ("previous", "Previous slide", "Goes back one slide."),
    ("black", "Black screen", "Blanks the audience screen; press again to bring the slide back."),
    ("white", "White screen", "Turns the audience screen white; press again to bring the slide back."),
    ("start", "Start or end the show", "During a show: brings the slide back after a black or white screen. F5 still starts the show."),
)
DEFAULT_KEYS = {
    "next": ["PgDown", "Right", "Down"],
    "previous": ["PgUp", "Left", "Up"],
    "black": ["B", "."],
    "white": ["W", ","],
    "start": ["F5", "Shift+F5", "Esc"],
}
# Keys a remote never needs to own: typing them would break ordinary editing.
_BARE_MODIFIERS = {Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_AltGr,
                   Qt.Key.Key_unknown}


def key_name(event):
    """A stable name for the key in a key event, such as "PgDown" or "Shift+F5"."""
    key = event.key()
    if key in _BARE_MODIFIERS or key == 0:
        return ""
    modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
    return QKeySequence(int(modifiers.value) | int(key)).toString(QKeySequence.SequenceFormat.PortableText)


def display_name(name):
    """The key as people read it, in their language where Qt knows the name."""
    text = QKeySequence.fromString(name, QKeySequence.SequenceFormat.PortableText).toString(
        QKeySequence.SequenceFormat.NativeText)
    return {"Right": "→", "Left": "←", "Up": "↑", "Down": "↓"}.get(name, text or name)


def remote_keys(settings):
    """action -> list of key names, from the settings with the defaults filled in."""
    stored = settings.get("remote_keys") if isinstance(settings.get("remote_keys"), dict) else {}
    keys = {}
    for action, *_ in ACTIONS:
        value = stored.get(action)
        keys[action] = [str(k) for k in value] if isinstance(value, list) else list(DEFAULT_KEYS[action])
    return keys


def action_for(settings, name):
    for action, names in remote_keys(settings).items():
        if name in names:
            return action
    return None


def _typing(widget):
    if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)):
        return not getattr(widget, "isReadOnly", lambda: False)()
    if isinstance(widget, QComboBox):
        return widget.isEditable()
    return False


class RemoteFilter(QObject):
    """Application-wide: a remote key reaches the running show even when another window of
    Shine Up has focus (the projector, the slide list, a button that was just clicked)."""
    pressed = Signal(str, str)  # key name, action ("" when the key does nothing)

    def __init__(self):
        super().__init__()
        self.capturing = None

    @staticmethod
    def settings_of(window):
        settings = getattr(window, "settings", None)
        if not isinstance(settings, dict):
            settings = getattr(getattr(window, "editor", None), "settings", None)
        return settings if isinstance(settings, dict) else {}

    def show_target(self):
        """The window that should take a remote key now, with a remote_action(action) method."""
        app = QApplication.instance()
        for candidate in (app.activeModalWidget(), app.activePopupWidget(), app.activeWindow()):
            if candidate is None:
                continue
            window = QWidget.window(candidate)      # not candidate.window: a dialog may keep something else by that name
            if hasattr(window, "remote_action"):
                return window
            owner = window.parentWidget()
            while owner is not None:
                top = QWidget.window(owner)
                if hasattr(top, "remote_action"):
                    return top
                owner = owner.parentWidget()
        return None

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
            return False
        if self.capturing is not None:
            if kind == QEvent.Type.ShortcutOverride:
                event.accept()
                return True
            name = key_name(event)
            if name and not event.isAutoRepeat():
                capture, self.capturing = self.capturing, None
                capture(name)
            return True
        name = key_name(event)
        if not name or _typing(QApplication.focusWidget()):
            return False
        target = self.show_target()
        focus = QApplication.focusWidget()
        action = action_for(self.settings_of(target if target is not None else
                                             (focus.window() if focus is not None else None)), name)
        if kind == QEvent.Type.KeyPress and not event.isAutoRepeat() and (watched is focus or focus is None):
            self.pressed.emit(name, action or "")
        if action is None or target is None or not target.remote_accepts(action, name):
            return False
        if kind == QEvent.Type.ShortcutOverride:
            # Keep window shortcuts (the arrow keys, F5, Esc…) from acting on the same press.
            event.accept()
            return True
        if not event.isAutoRepeat():
            target.remote_action(action)
        return True


def remote_filter():
    """The one application-wide remote filter, installed on first use."""
    app = QApplication.instance()
    if getattr(app, "_remote_filter", None) is None:
        app._remote_filter = RemoteFilter()
        app.installEventFilter(app._remote_filter)
    return app._remote_filter


class KeyChips(QWidget):
    """The keys of one action as small chips (click one to remove it) and an Add key button
    that listens for the next key — press the button on the remote."""
    changed = Signal(list)

    def __init__(self, keys, remote_filter):
        super().__init__()
        self.setObjectName("settingsInline")
        self.keys, self.remote_filter = list(keys), remote_filter
        self.line = QHBoxLayout(self)
        self.line.setContentsMargins(0, 0, 0, 0)
        self.line.setSpacing(6)
        self.add_button = QPushButton()
        self.add_button.setObjectName("remoteAdd")
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.clicked.connect(self.listen)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.stop_listening)
        self.rebuild()

    def rebuild(self):
        while self.line.count():
            item = self.line.takeAt(0)
            widget = item.widget()
            if widget is not None and widget is not self.add_button:
                widget.deleteLater()
        for name in self.keys:
            chip = QPushButton(f"{display_name(name)}  ×")
            chip.setObjectName("remoteChip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            set_caption(chip, "setToolTip", msg("Remove {0}", display_name(name)))
            chip.clicked.connect(lambda _=False, n=name: self.remove(n))
            self.line.addWidget(chip)
        self.line.addWidget(self.add_button)
        self.set_listening(False)

    def set_listening(self, listening):
        set_caption(self.add_button, "setText", msg("Press a button…") if listening else msg("+ Add key"))
        self.add_button.setProperty("listening", listening)
        self.add_button.style().unpolish(self.add_button)
        self.add_button.style().polish(self.add_button)

    def listen(self):
        if self.remote_filter.capturing is not None:
            self.remote_filter.capturing = None
            self.set_listening(False)
            return
        self.remote_filter.capturing = self.captured
        self.set_listening(True)
        self.timeout.start(8000)

    def stop_listening(self):
        if self.remote_filter.capturing == self.captured:
            self.remote_filter.capturing = None
        self.set_listening(False)

    def captured(self, name):
        self.timeout.stop()
        if name not in self.keys:
            self.keys.append(name)
        self.rebuild()
        self.changed.emit(list(self.keys))

    def remove(self, name):
        if name in self.keys:
            self.keys.remove(name)
            self.rebuild()
            self.changed.emit(list(self.keys))

    def set_keys(self, keys):
        self.keys = list(keys)
        self.rebuild()
