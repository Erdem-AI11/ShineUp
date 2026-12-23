"""Two trial looks for Shine Up's own identity, for the owner to compare before one becomes the look.

Off unless the settings say "identity_direction": "A" or "B" (or SHINEUP_IDENTITY is set); the app's look
does not change otherwise. They reach the bar, the start-up card, the home page and the open-presentation
keys, and the ground behind every page.

A, "Print": warm paper, ink, one signal orange, a serif for headings, flat, hairline rules.
B, "Instrument": cool greys, one cobalt, a narrow grotesk for headings, 1 px rules, square corners, no shade.
Both faces ship with Windows 10 and 11 (Georgia, Bahnschrift), so nothing extra is bundled."""
import json
import os

from PySide6.QtGui import QColor, QFont

_cache = []


def direction():
    if not _cache:
        chosen = os.environ.get("SHINEUP_IDENTITY", "")
        if not chosen:
            try:
                from app.core import SETTINGS_FILE
                chosen = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("identity_direction", "")
            except Exception:
                chosen = ""
        _cache.append(chosen.upper() if chosen and chosen.upper() in ("A", "B") else "")
    return _cache[0]


def reset():
    _cache.clear()


_LOOKS = {
    "A": {
        True: dict(paper="#f3eee4", sheet="#fbf8f2", ink="#1b1a17", muted="#6f685c", rule="#d9d0bf", accent="#e2531d",
                   on_accent="#ffffff", bar="#fbf8f2"),
        False: dict(paper="#1a1815", sheet="#24211d", ink="#efe8da", muted="#a39a89", rule="#3a352e", accent="#ff6a33",
                    on_accent="#1a1815", bar="#24211d"),
        "display": "Georgia", "text": "Segoe UI", "radius": 3, "name": "Print",
    },
    "B": {
        True: dict(paper="#eceef1", sheet="#f8f9fa", ink="#101215", muted="#5c636d", rule="#cfd3d9", accent="#2747ff",
                   on_accent="#ffffff", bar="#f8f9fa"),
        False: dict(paper="#0d0e10", sheet="#16181b", ink="#e9ebee", muted="#8a919b", rule="#2a2d32", accent="#5b78ff",
                    on_accent="#0d0e10", bar="#16181b"),
        "display": "Bahnschrift", "text": "Segoe UI", "radius": 0, "name": "Instrument",
    },
}


def look(light):
    """The colours of the chosen direction for a theme, or None when no direction is chosen."""
    chosen = direction()
    if not chosen:
        return None
    colours = dict(_LOOKS[chosen][light])
    colours.update(direction=chosen, light=light, radius=_LOOKS[chosen]["radius"])
    return colours


def display_font(pixels, weight=QFont.Weight.Normal):
    face = QFont(_LOOKS[direction() or "A"]["display"])
    face.setPixelSize(round(pixels))
    face.setWeight(weight)
    if direction() == "B":
        face.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 98)
    return face


def text_font(pixels, weight=QFont.Weight.Normal):
    face = QFont(_LOOKS[direction() or "A"]["text"])
    face.setPixelSize(round(pixels))
    face.setWeight(weight)
    return face


def colour(name, light):
    return QColor(look(light)[name])
