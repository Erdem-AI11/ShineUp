"""A smart board or TV that Windows feeds below its own resolution, or in another shape.

The display then blows the picture up itself: slides look soft, and text squashed (a 4:3 picture
spread over a 16:9 board) or stretched. Shine Up draws every slide at the screen's real resolution,
so the fix is the display's own resolution, which Windows Settings marks "Recommended".
"""
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QMessageBox

from app.core import msg
from app.displays import open_display_settings, soft_displays, use_native_resolution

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


def fix(parent, entry):
    """Switch the display to its own resolution; if Windows refuses, open Display settings."""
    name, device, _drawn, native, _mirrored = entry
    if use_native_resolution(device, native):
        settle()
        return True
    open_display_settings()
    QMessageBox.information(parent, title_for(entry),
                            str(msg("Windows did not accept the change. In Display settings, choose the resolution "
                                    "marked Recommended for {0}.", name)))
    return False


def offer_sharp_display(parent):
    """Before a show: if a TV or board runs below its resolution, say why it looks bad and offer the fix."""
    for entry in soft_displays():
        key = (entry[1], entry[2])
        if key in _asked:
            continue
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
