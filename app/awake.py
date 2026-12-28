"""The screen stays on while slides are shown, however long nobody touches the computer. Windows' own settings are not changed:
its clock for an idle computer is only set back now and then, and it runs on as soon as the show is over."""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

EVERY = 25000                    # ms; the shortest time after which Windows turns the screen off is a minute
SYSTEM, DISPLAY = 1, 2


def showing():
    """Is a show running in any window?"""
    from app.widgets.solo_show import SoloShow
    for widget in QApplication.topLevelWidgets():
        if not widget.isVisible():
            continue
        if isinstance(widget, SoloShow):
            return True
        pages = getattr(widget, "pages", None)
        if pages is not None and pages.currentWidget() is getattr(widget, "live_page", pages):
            return True
    return False


def stay_on():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(SYSTEM | DISPLAY)


def look():
    if showing():
        stay_on()


def watch():
    """Once for the whole application."""
    application = QApplication.instance()
    if getattr(application, "_awake_timer", None) is None:
        timer = application._awake_timer = QTimer(application)
        timer.setInterval(EVERY)
        timer.timeout.connect(look)
        timer.start()
