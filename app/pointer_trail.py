"""Every place the mouse passed, not only where it was when the window got to look.

Windows hands a busy window one "the mouse is here now" message however far the mouse went since the
last one, so a fast circle came out as a few straight lines. It does remember the last 64 places the
mouse reported, though; this reads the ones in between."""
import sys

from PySide6.QtCore import QPointF
from PySide6.QtGui import QInputDevice


def _screen_points():
    """[(x, y, time)] in screen pixels, newest first, up to the message being handled; [] if unknown."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class Place(ctypes.Structure):
        _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    user32 = _library(ctypes)
    where = user32.GetMessagePos() & 0xffffffff
    here = Place(where & 0xffff, where >> 16 & 0xffff, user32.GetMessageTime() & 0xffffffff, 0)
    places = (Place * 64)()
    count = user32.GetMouseMovePointsEx(ctypes.sizeof(Place), ctypes.byref(here), places, 64, 1)
    # Screens left of or above the main one have negative places, given as 65536 more.
    return [(p.x - 65536 if p.x > 32767 else p.x, p.y - 65536 if p.y > 32767 else p.y, p.time)
            for p in places[:max(0, count)]]


_USER32 = []


def _library(ctypes):
    if not _USER32:
        user32 = ctypes.WinDLL("user32")      # our own copy: its argument types are nobody else's business
        user32.GetMouseMovePointsEx.argtypes = [ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint]
        user32.GetMouseMovePointsEx.restype = ctypes.c_int
        user32.ScreenToClient.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        _USER32.append(user32)
    return _USER32[0]


def _client_origin(widget):
    """Where the widget's window starts on the screen, in real pixels."""
    import ctypes
    from ctypes import wintypes
    corner = wintypes.POINT(0, 0)
    if not _library(ctypes).ScreenToClient(int(widget.window().winId()), ctypes.byref(corner)):
        return None
    return -corner.x, -corner.y


class PointerTrail:
    """The way of the mouse over one widget, from a press on."""

    def __init__(self, widget):
        self.widget = widget
        self.seen = None      # the newest place already handed out

    def start(self):
        places = _screen_points()
        self.seen = places[0] if places else None

    def places(self, event):
        """Where the mouse went since the last call, oldest first; always ends at the event's own place."""
        now = event.position()
        device = event.device()
        if device is not None and device.type() not in (QInputDevice.DeviceType.Mouse, QInputDevice.DeviceType.TouchPad):
            return [now]      # fingers and pens report every place themselves
        found = _screen_points()
        if not found:
            return [now]
        seen, self.seen = self.seen, found[0]
        origin = _client_origin(self.widget)
        if seen is None or origin is None:
            return [now]
        ratio = self.widget.devicePixelRatioF()
        offset = QPointF(self.widget.mapTo(self.widget.window(), QPointF(0, 0)))

        def local(place):
            return QPointF((place[0] - origin[0]) / ratio, (place[1] - origin[1]) / ratio) - offset

        if (local(found[0]) - now).manhattanLength() > 3:
            return [now]      # not about this event: better a missing place than a wrong one
        between = []
        for place in found[1:]:
            if place == seen or (place[2] - seen[2]) & 0x80000000:
                break
            between.append(local(place))
        return [*reversed(between), now]
