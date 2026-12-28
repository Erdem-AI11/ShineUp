"""Styled stretches ("runs") inside one text box: a word in another colour, a bold phrase.

item["runs"] is a list of [start, end, {"color": "#rrggbb", "bold": bool, "italic": bool, "size": px, "script": "up" or "down"}],
character positions in item["text"]. Only what differs from the box's own style is stored."""
import difflib

from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextFormat, QTextLayout

RUN_KEYS = ("color", "bold", "italic", "size", "highlight", "script", "underline", "strikeout")


def clean_runs(runs, length):
    out = []
    for run in runs or []:
        try:
            start, end, style = int(run[0]), int(run[1]), dict(run[2])
        except (TypeError, ValueError, IndexError):
            continue
        start, end = max(0, start), min(length, end)
        style = {key: value for key, value in style.items() if key in RUN_KEYS}
        if end > start and style:
            out.append([start, end, style])
    return out


def _utf16(text, index):
    return len(text[:index].encode("utf-16-le")) // 2


def run_formats(item, text, base_format=None):
    """QTextLayout format ranges for the item's runs (text as given to the layout)."""
    runs = clean_runs(item.get("runs"), len(text))
    ranges = []
    for start, end, style in runs:
        fmt = QTextCharFormat(base_format) if base_format is not None else QTextCharFormat()
        if "color" in style:
            fmt.setForeground(QColor(style["color"]))
        if "bold" in style:
            fmt.setFontWeight(QFont.Weight.Bold if style["bold"] else QFont.Weight.Normal)
        if "italic" in style:
            fmt.setFontItalic(bool(style["italic"]))
        if "underline" in style:
            fmt.setFontUnderline(bool(style["underline"]))
        if "strikeout" in style:
            fmt.setFontStrikeOut(bool(style["strikeout"]))
        if "size" in style:
            fmt.setProperty(QTextFormat.Property.FontPixelSize, max(1, round(float(style["size"]))))
        if style.get("script") in ("up", "down"):
            place = QTextCharFormat.VerticalAlignment
            fmt.setVerticalAlignment(place.AlignSuperScript if style["script"] == "up" else place.AlignSubScript)
        if style.get("highlight"):
            fmt.setBackground(QColor(style["highlight"]))
        piece = QTextLayout.FormatRange()
        piece.start = _utf16(text, start)
        piece.length = _utf16(text, end) - piece.start
        piece.format = fmt
        ranges.append(piece)
    return ranges


def remap_runs(old, new, runs):
    """Keeps styling on the characters that survived an edit; typed text takes the style before it."""
    runs = clean_runs(runs, len(old))
    if not runs or old == new:
        return runs
    styles = [None] * len(old)
    for start, end, style in runs:
        for index in range(start, end):
            styles[index] = style
    mapped = [None] * len(new)
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal":
            mapped[b0:b1] = styles[a0:a1]
        elif tag in ("replace", "insert"):
            before = styles[a0 - 1] if a0 > 0 else (styles[a0] if a0 < len(styles) else None)
            for index in range(b0, b1):
                mapped[index] = styles[min(a0 + index - b0, a1 - 1)] if tag == "replace" and a1 > a0 else before
    out = []
    for index, style in enumerate(mapped):
        if style is None:
            continue
        if out and out[-1][1] == index and out[-1][2] == style:
            out[-1][1] = index + 1
        else:
            out.append([index, index + 1, dict(style)])
    return out


def set_run_key(runs, length, start, end, key, value):
    """runs with `key` set to value (or removed, for None) on characters start..end."""
    styles = [{} for _ in range(length)]
    for run_start, run_end, style in clean_runs(runs, length):
        for index in range(run_start, run_end):
            styles[index] = {**styles[index], **style}
    for index in range(max(0, start), min(length, end)):
        style = dict(styles[index])
        if value is None:
            style.pop(key, None)
        else:
            style[key] = value
        styles[index] = style
    out = []
    for index, style in enumerate(styles):
        if not style:
            continue
        if out and out[-1][1] == index and out[-1][2] == style:
            out[-1][1] = index + 1
        else:
            out.append([index, index + 1, dict(style)])
    return out


def run_value(runs, length, index, key):
    for start, end, style in clean_runs(runs, length):
        if start <= index < end and key in style:
            return style[key]
    return None


def strip_run_key(runs, key):
    """The whole box was given a new colour (or weight…): the runs no longer override it."""
    out = []
    for start, end, style in runs or []:
        style = {k: v for k, v in dict(style).items() if k != key}
        if style:
            out.append([start, end, style])
    return out


def line_pieces(text, runs):
    """Each line of the text as [(piece, style or {})] – for PowerPoint, which styles runs per paragraph."""
    runs = clean_runs(runs, len(text))
    styles = [{}] * len(text)
    for start, end, style in runs:
        for index in range(start, end):
            styles[index] = style
    lines, offset = [], 0
    for line in text.split("\n"):
        pieces = []
        for index, char in enumerate(line):
            style = styles[offset + index]
            if pieces and pieces[-1][1] is style:
                pieces[-1][0] += char
            else:
                pieces.append([char, style])
        lines.append([(piece, style) for piece, style in pieces])
        offset += len(line) + 1
    return lines
