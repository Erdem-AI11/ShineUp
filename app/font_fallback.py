"""Fonts a presentation names but this computer lacks.

A deck made elsewhere often names web fonts (Space Grotesk, DM Sans, Inter...). Without help Qt
falls back to its own default (Tahoma or MS Shell Dlg on Windows), which is much wider and makes
headings wrap where they should not. A missing family is drawn with the system's own UI font
instead, the way PowerPoint substitutes it. The family name stays on the item, so a computer that
has the font, or PowerPoint after export, still uses it.
"""
from PySide6.QtGui import QFont, QFontDatabase

FALLBACKS = ["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"]
_checked = set()


def qfont(family):
    """QFont for family, drawn with a close system font when family is not installed."""
    family = family or "Segoe UI"
    if family not in _checked:
        _checked.add(family)
        if not QFontDatabase.hasFamily(family):
            QFont.insertSubstitutions(family, FALLBACKS)
    return QFont(family)
