"""What Shine Up Pro holds, and whether this computer may use it.

A presentation that already has a Pro transition plays it for everyone; only choosing one needs Pro.

Three switches: LOCKED closes what only Pro has while Pro is still to come ("Coming soon"), LIMITED sets an end to
what everyone has (captions, contests, 3D models), ENFORCED is for the day Pro goes on sale: both of these, and the
server's own checks. What a presentation already has goes on working for everyone."""
import importlib
import importlib.util
import sys

from PySide6.QtWidgets import QApplication

LOCKED = True
LIMITED = True
CONTEST_LIMITED = False          # the server lets more in until server/sale_day.sql has run, so nothing is said about it here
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


def mark():
    """What stands beside a Pro thing: "Pro", and that it is still to come where it is closed."""
    from app.core import msg
    return MARK if allowed() else f"{MARK}  ·  {msg('Coming soon')}"


def main_window():
    for widget in QApplication.topLevelWidgets():
        if hasattr(widget, "pro_status") and hasattr(widget, "open_pro"):
            return widget
    return None


def has_pro():
    window = main_window()
    return bool(window and window.pro_status().get("is_pro"))


def can_try():
    """Only the copy its makers run from source: there Pro is open without an account, until it is switched off to see
    what everyone else sees."""
    return not getattr(sys, "frozen", False)


def trying():
    window = main_window()
    return bool(can_try() and window and getattr(window, "settings", {}).get("try_pro", True))


def allowed():
    """May what only Pro has be used here now?"""
    return not (LOCKED or ENFORCED) or trying() or has_pro()


def unlimited():
    """Have captions, contests and 3D models no end here?"""
    return not (LIMITED or ENFORCED) or trying() or has_pro()


def offer():
    """Instead of a Pro thing that is closed here: a short word about it, and the way to the Shine Up Pro page."""
    from PySide6.QtWidgets import QMessageBox

    from app.core import msg
    window = main_window()
    if window is None:
        return
    front = QApplication.activeWindow() or window
    box = QMessageBox(QMessageBox.Icon.NoIcon, "Shine Up Pro", str(msg("This comes with Shine Up Pro. Coming soon.")),
                      QMessageBox.StandardButton.Ok, front)
    more = box.addButton("Shine Up Pro", QMessageBox.ButtonRole.ActionRole)
    box.setDefaultButton(QMessageBox.StandardButton.Ok)
    box.setEscapeButton(QMessageBox.StandardButton.Ok)
    box.exec()
    wanted = box.clickedButton() is more
    box.deleteLater()
    if wanted:
        window.showNormal() if window.isMinimized() else None
        window.raise_()
        window.activateWindow()
        window.open_pro()

