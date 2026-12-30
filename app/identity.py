"""Shine Up's own identity, and the trial looks it was chosen from.

A2-1 (white, ink, one red-orange, a serif for headings, hairlines, flat) is the look. The hidden setting
"identity_direction" (or SHINEUP_IDENTITY) can still show A, B, A2-2, A2-3, or "classic" for the old drawing. They reach the bar, the start-up card, the home page and the open-presentation
keys, and the ground behind every page.

A, "Print": warm paper, ink, one signal orange, a serif for headings, flat, hairline rules.
B, "Instrument": cool greys, one cobalt, a narrow grotesk for headings, 1 px rules, square corners, no shade.
A2-1, A2-2, A2-3: A's shapes and type on clean white and neutral charcoal instead of paper, in one of three
colours (red-orange, emerald, cobalt); the logo takes that colour, and the home page leads with one large
"blank presentation" block.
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
        chosen = chosen.upper().replace("A2", "A2-").replace("--", "-") if chosen else "A2-1"
        # Shine Up's look is A2-1; "classic" (a hidden flag for comparing) brings back the old drawing.
        _cache.append(chosen if chosen in ("A", "B", "A2-1", "A2-2", "A2-3") else "")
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


_WHITE = {
    True: dict(paper="#ffffff", sheet="#f7f8f9", ink="#111214", muted="#646a72", rule="#dfe2e6", on_accent="#ffffff",
               bar="#f7f8f9", strip="#e8eaed"),
    False: dict(paper="#141517", sheet="#1d1f22", ink="#eceef0", muted="#979ca4", rule="#33363b", on_accent="#ffffff",
                bar="#1d1f22", strip="#0e0f11"),
}
_ACCENTS = {"A2-1": ("#ea3d14", "#ff5a2e"), "A2-2": ("#047857", "#22b07d"), "A2-3": ("#1f3fd1", "#5f7cff")}


def _base(chosen):
    return "A" if chosen.startswith("A") else "B"


def look(light):
    """The colours of the chosen direction for a theme, or None when no direction is chosen."""
    chosen = direction()
    if not chosen:
        return None
    base = _base(chosen)
    if chosen in _ACCENTS:
        colours = dict(_WHITE[light], accent=_ACCENTS[chosen][0 if light else 1])
    else:
        colours = dict(_LOOKS[base][light])
        colours.setdefault("strip", colours["paper"])
    colours.update(direction=base, variant=chosen, light=light, radius=_LOOKS[base]["radius"])
    return colours


def mark_colours(light):
    """The logo in the one colour of a white trial: the front drop in it, the other a lighter step of it;
    None where the logo keeps its own colours."""
    chosen = direction()
    if chosen not in _ACCENTS or chosen == "A2-1":       # Shine Up's own look: the logo is the same by day and by night
        return None
    accent = QColor(_ACCENTS[chosen][0 if light else 1])
    toward = QColor("#ffffff") if light else QColor(_WHITE[False]["ink"])
    mix = .45 if light else .38
    second = QColor.fromRgbF(*(a + (b - a) * mix for a, b in zip(accent.getRgbF()[:3], toward.getRgbF()[:3])))
    return accent.name(), second.name()


def serif_heading(label, pixels=30):
    """A page's title in the serif, as the masthead's name: set on the label itself, so it wins over the
    page's own sheet."""
    if direction() and _base(direction()) == "A":
        label.setStyleSheet(f'font-family:Georgia,"Times New Roman",serif;font-size:{pixels}px;font-weight:400;')


def masthead():
    """The bar stands at the top under the tabs, as a masthead, instead of along the foot."""
    return bool(direction())


def leads_with_blank():
    """The home page's templates start with one large "blank presentation" block."""
    return direction() in _ACCENTS


def display_font(pixels, weight=QFont.Weight.Normal):
    face = QFont(_LOOKS[_base(direction() or "A")]["display"])
    face.setPixelSize(round(pixels))
    face.setWeight(weight)
    if direction() == "B":
        face.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 98)
    return face


def text_font(pixels, weight=QFont.Weight.Normal):
    face = QFont(_LOOKS[_base(direction() or "A")]["text"])
    face.setPixelSize(round(pixels))
    face.setWeight(weight)
    return face


def colour(name, light):
    return QColor(look(light)[name])
