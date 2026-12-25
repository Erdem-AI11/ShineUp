"""The grey line round a Shine Up window, as round Chrome and other Windows programs.

The window draws its own title bar, so Windows gives it no border, and over another dark (or white)
window it was hard to see where one ended and the other began. The pages move in by the line's width,
so it covers nothing; a maximized or full-screen window has none. On Windows 11 the window also asks
Windows for what it gives others: its own thin border, the soft shadow and the rounded corners."""
import ctypes
import sys
from ctypes import wintypes
from functools import lru_cache

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QRegion
from PySide6.QtWidgets import QWidget

WIDTH = 1      # the room it gets; the line itself is one real pixel, also on a scaled screen
DARK, LIGHT = "#3b3b3b", "#c8c8c8"      # what Windows' own border comes to on a dark and a white screen


class WindowEdge(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.setObjectName("windowEdge")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        window.installEventFilter(self)
        self.fit()

    def eventFilter(self, window, event):
        kind = event.type()
        if window is self.parentWidget():
            if kind == QEvent.Type.Show:
                self.ask_windows()
            if kind in (QEvent.Type.Show, QEvent.Type.WindowStateChange):
                give_title_style(window)
            if kind in (QEvent.Type.Resize, QEvent.Type.WindowStateChange, QEvent.Type.Show):
                self.fit()
            elif kind == QEvent.Type.ChildPolished and event.child() is not self:
                self.raise_()
            elif kind in (QEvent.Type.StyleChange, QEvent.Type.PaletteChange):
                self.update()
        return False

    def ask_windows(self):
        """Windows 11 leaves windows without its title bar square and flat unless they ask."""
        if sys.platform != "win32":
            return
        round_ = ctypes.c_int(2)          # DWMWCP_ROUND
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(int(self.parentWidget().winId())), 33,
                                                       ctypes.byref(round_), ctypes.sizeof(round_))
        except (OSError, AttributeError):
            pass      # before Windows 11 there is nothing to ask for

    def fit(self):
        window = self.parentWidget()
        shown = not (window.isMaximized() or window.isFullScreen())
        room = WIDTH if shown else 0
        if window.contentsMargins().left() != room:
            window.setContentsMargins(room, room, room, room)
        self.setVisible(shown)
        if shown:
            self.setGeometry(window.rect())
            self.setMask(QRegion(self.rect()) - QRegion(self.rect().adjusted(WIDTH, WIDTH, -WIDTH, -WIDTH)))
            self.raise_()

    def paintEvent(self, _event):
        light = getattr(self.window(), "_theme_is_light", False)
        color, line = QColor(LIGHT if light else DARK), 1 / self.devicePixelRatioF()
        width, height = self.width(), self.height()
        painter = QPainter(self)
        for side in (QRectF(0, 0, width, line), QRectF(0, height - line, width, line),
                     QRectF(0, 0, line, height), QRectF(width - line, 0, line, height)):
            painter.fillRect(side, color)
        painter.end()


# ----- the window as Windows sees it ------------------------------------------------------------
# Windows plays its own minimize and restore animation (a click on the taskbar button) only for a
# window with a title bar. Shine Up has that style too; its room is given to the page, which draws
# the title line itself, so nothing of it is seen. A maximized window has it only while it moves:
# Windows lets a title-bar window hang over the screen by its frame, and the page's edges were cut off.
GWL_STYLE, WS_CAPTION, WS_MAXIMIZE = -16, 0x00C00000, 0x01000000
WM_WINDOWPOSCHANGING, WM_NCCALCSIZE, WM_SYSCOMMAND, SC_MINIMIZE = 0x0046, 0x0083, 0x0112, 0xF020
FRAME_ONLY = 0x0037         # no move, size, order or activation: only the frame is worked out again
SETTLE_MS = 400             # Windows' own animation is over by then


class _Monitor(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("whole", wintypes.RECT), ("work", wintypes.RECT),
                ("flags", wintypes.DWORD)]


class _Place(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("after", wintypes.HWND), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("w", ctypes.c_int), ("h", ctypes.c_int), ("flags", wintypes.UINT)]


@lru_cache(maxsize=1)
def windows_calls():
    user32 = ctypes.WinDLL("user32")          # its own copy: argument types set here touch no one else's
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
    user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
    user32.MonitorFromRect.restype = wintypes.HMONITOR
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
    return user32


def _free_area(rect):
    """The part of the rectangle's screen beside the taskbar."""
    monitor = _Monitor()
    monitor.size = ctypes.sizeof(monitor)
    user32 = windows_calls()
    found = user32.GetMonitorInfoW(user32.MonitorFromRect(ctypes.byref(rect), 2), ctypes.byref(monitor))
    return monitor.work if found else None


def _has_title(handle):
    return windows_calls().GetWindowLongW(handle, GWL_STYLE) & WS_CAPTION == WS_CAPTION


def _set_title(handle, on):
    user32 = windows_calls()
    style = user32.GetWindowLongW(handle, GWL_STYLE)
    user32.SetWindowLongW(handle, GWL_STYLE, style | WS_CAPTION if on else style & ~WS_CAPTION)


def _on_windows():
    return sys.platform == "win32" and QGuiApplication.platformName() == "windows"


def give_title_style(window):
    """After the window was shown or changed its state."""
    if not _on_windows() or window.isFullScreen() or window.isMinimized():
        return
    handle = int(window.winId())
    if window.isMaximized():
        if _has_title(handle):
            QTimer.singleShot(SETTLE_MS, window, lambda: _settle(window))
    elif not _has_title(handle):
        _set_title(handle, True)
        windows_calls().SetWindowPos(handle, None, 0, 0, 0, 0, FRAME_ONLY)


def _settle(window):
    handle = int(window.winId())
    if not window.isMaximized() or window.isMinimized() or window.isFullScreen() or not _has_title(handle):
        return
    rect = wintypes.RECT()
    windows_calls().GetWindowRect(handle, ctypes.byref(rect))
    work = _free_area(rect)
    if work is not None:
        _set_title(handle, False)
        windows_calls().SetWindowPos(handle, None, work.left, work.top, work.right - work.left,
                                     work.bottom - work.top, 0x0034)      # same order, no activation


def minimize(window):
    if _on_windows():
        _set_title(int(window.winId()), True)
    window.showMinimized()


def frame_message(packet):
    """Keeps the title style unseen. True when the message is answered (with 0)."""
    if packet.message == WM_SYSCOMMAND:
        if packet.wParam & 0xFFF0 == SC_MINIMIZE:       # the taskbar button, Win + Down...
            _set_title(packet.hWnd, True)
        return False
    if packet.message == WM_NCCALCSIZE:
        return _has_title(packet.hWnd)
    if packet.message == WM_WINDOWPOSCHANGING:
        place = _Place.from_address(packet.lParam)
        maximized = WS_CAPTION | WS_MAXIMIZE
        if place.flags & 0x0003 or windows_calls().GetWindowLongW(packet.hWnd, GWL_STYLE) & maximized != maximized:
            return False
        asked = wintypes.RECT(place.x, place.y, place.x + place.w, place.y + place.h)
        work = _free_area(asked)
        if work is not None and asked.left <= work.left and asked.top <= work.top \
                and asked.right >= work.right and asked.bottom >= work.bottom:
            # A pixel short of the whole free area, Windows does not add the frame round it. The pixel
            # is filled when the window has settled.
            place.x, place.y = work.left, work.top
            place.w, place.h = work.right - work.left, work.bottom - work.top - 1
            return True
    return False
