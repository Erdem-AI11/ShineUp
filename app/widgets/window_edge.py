"""The grey line round a Shine Up window, as round Chrome and other Windows programs.

The window draws its own title bar, so Windows gives it no border, and over another dark (or white)
window it was hard to see where one ended and the other began. The pages move in by the line's width,
so it covers nothing; a maximized or full-screen window has none. On Windows 11 the window also asks
Windows for what it gives others: its own thin border, the soft shadow and the rounded corners."""
import sys

from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QRegion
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
        import ctypes
        from ctypes import wintypes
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
