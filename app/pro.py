"""What Shine Up Pro holds, and whether this computer may use it.

A presentation that already has a Pro transition plays it for everyone; only choosing one needs Pro.

Until Pro goes on sale (ENFORCED) nobody can buy it, so everything here stays open to all and only
carries a small Pro mark. On the day it goes on sale, one switch closes these to accounts without Pro."""
import importlib
import importlib.util

from PySide6.QtWidgets import QApplication

ENFORCED = False
TRANSITIONS = ("zoom", "map", "cube", "page", "shatter", "flash", "gallery")   # the Pro slide transitions
MARK = "Pro"
# What an account without Pro may do of what Pro does without end.
CAPTION_MINUTES = 10             # of live captions in one show
CONTEST_PLAYERS = 30             # in one contest; the server holds to it as well
MODELS = 4                       # 3D models in one presentation
_parts = {}


def there():
    """Is the Pro part on this computer? Asked before anything of it is loaded."""
    if "" not in _parts:
        _parts[""] = importlib.util.find_spec("shineup_pro") is not None
    return _parts[""]


def part(name):
    """A module of shineup_pro, or None where that part is not there: its code lives in a private repository, so
    this public one runs without it and shows none of its entries."""
    return importlib.import_module("shineup_pro." + name) if there() else None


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

