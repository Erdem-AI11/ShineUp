"""What Shine Up Pro holds, and whether this computer may use it.

A presentation that already has a Pro transition plays it for everyone; only choosing one needs Pro.

Until Pro goes on sale (ENFORCED) nobody can buy it, so everything here stays open to all and only
carries a small Pro mark. On the day it goes on sale, one switch closes these to accounts without Pro."""
from PySide6.QtWidgets import QApplication

ENFORCED = False
TRANSITIONS = ("zoom", "map", "cube", "page", "shatter", "flash", "gallery")   # the Pro slide transitions
MARK = "Pro"


def main_window():
    for widget in QApplication.topLevelWidgets():
        if hasattr(widget, "pro_status") and hasattr(widget, "open_pro"):
            return widget
    return None


def has_pro():
    window = main_window()
    return bool(window and window.pro_status().get("is_pro"))


def allowed():
    """May Pro things be used here now?"""
    return not ENFORCED or has_pro()


def offer():
    """Instead of a Pro thing this account cannot use: the Shine Up Pro page."""
    window = main_window()
    if window is not None:
        window.showNormal() if window.isMinimized() else None
        window.raise_()
        window.activateWindow()
        window.open_pro()

