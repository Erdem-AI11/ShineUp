"""Where Shine Up's sound goes: videos, slide music and the playlist.

When the slides go to a TV or smart board over HDMI, its speakers usually appear in Windows as an
output with the display's name ("LG TV (Intel Display Audio)"). Shine Up can send its sound there
without changing the computer's default output; every player follows the choice at once.
"""
import weakref

from PySide6.QtCore import QObject, Signal

from app.core import msg


class AudioRoute(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.device_id = None  # None: whatever Windows uses by default
        self.outputs = weakref.WeakSet()
        self.devices = None

    def media_devices(self):
        if self.devices is None:
            from PySide6.QtMultimedia import QMediaDevices
            self.devices = QMediaDevices(self)
            self.devices.audioOutputsChanged.connect(self.outputs_changed)
        return self.devices

    def available(self):
        """[(id bytes, description)] of every sound output Windows offers now."""
        from PySide6.QtMultimedia import QMediaDevices
        self.media_devices()
        return [(bytes(device.id()), device.description()) for device in QMediaDevices.audioOutputs()]

    def default_name(self):
        from PySide6.QtMultimedia import QMediaDevices
        device = QMediaDevices.defaultAudioOutput()
        return device.description() if not device.isNull() else ""

    def current_name(self):
        if self.device_id is None:
            return str(msg("System default"))
        return next((name for ident, name in self.available() if ident == self.device_id), str(msg("System default")))

    def device(self):
        from PySide6.QtMultimedia import QMediaDevices
        if self.device_id is not None:
            for device in QMediaDevices.audioOutputs():
                if bytes(device.id()) == self.device_id:
                    return device
        return QMediaDevices.defaultAudioOutput()

    def register(self, output):
        """A new QAudioOutput: it plays on the chosen output, now and after every change."""
        self.media_devices()
        self.outputs.add(output)
        self.apply(output)
        return output

    def apply(self, output):
        try:
            output.setDevice(self.device())
        except RuntimeError:  # its C++ side is gone
            self.outputs.discard(output)

    def choose(self, device_id):
        """device_id bytes, or None for the system default."""
        self.device_id = bytes(device_id) if device_id else None
        for output in list(self.outputs):
            self.apply(output)
        self.changed.emit()

    def outputs_changed(self):
        # The chosen speakers went away (cable pulled, cast ended): back to the default, never silence.
        if self.device_id is not None and all(ident != self.device_id for ident, _ in self.available()):
            self.device_id = None
        for output in list(self.outputs):
            self.apply(output)
        self.changed.emit()

    def match_screen(self, screen_name):
        """The output of a TV or board shown as screen_name ("LG TV"): its HDMI speakers. Or None."""
        wanted = " ".join(str(screen_name or "").casefold().split())
        if len(wanted) < 2:
            return None
        for ident, name in self.available():
            if wanted in " ".join(name.casefold().split()):
                return ident
        return None


_route = None


def route():
    global _route
    if _route is None:
        _route = AudioRoute()
    return _route


def fill_audio_menu(menu):
    """A submenu of outputs with the current one checked; picking one moves the sound there."""
    current = route().device_id
    default = menu.addAction(str(msg("System default")) + (f" · {route().default_name()}" if route().default_name() else ""))
    default.setCheckable(True)
    default.setChecked(current is None)
    default.triggered.connect(lambda checked=False: route().choose(None))
    for ident, name in route().available():
        action = menu.addAction(name)
        action.setCheckable(True)
        action.setChecked(ident == current)
        action.triggered.connect(lambda checked=False, chosen=ident: route().choose(chosen))
