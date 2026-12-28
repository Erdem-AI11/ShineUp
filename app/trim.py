"""Which part of a video plays. The file itself stays whole, so a cut can always be taken back.

item["trim"] = [start, end] in thousandths of a second; without it the whole video plays."""
from pathlib import Path

from app.core import VIDEO_SUFFIXES

LEAST = 200                     # the shortest part that can be kept


def is_video(item):
    return (item.get("type") == "image" and not item.get("model") and not item.get("camera") and not item.get("web")
            and Path(str(item.get("path") or "")).suffix.lower() in VIDEO_SUFFIXES)


def part(item):
    """(start, end), or None for the whole video."""
    try:
        start, end = (int(value) for value in item.get("trim") or ())
    except (TypeError, ValueError, OverflowError):
        return None
    return (start, end) if 0 <= start and end - start >= LEAST and is_video(item) else None


def key(item):
    """What tells one playing video from another: two parts of one file play apart."""
    path, kept = item.get("path", ""), part(item)
    return f"{path}|{kept[0]}-{kept[1]}" if kept else path


def tidy(start, end, length):
    """The part as it is stored, or None when nothing is cut."""
    start, end = max(0, round(start)), min(length, round(end))
    return None if start == 0 and end >= length else [start, end]


def clock(ms, tenths=False):
    """1:05, or 1:05.3 with the sign the language uses."""
    from PySide6.QtCore import QLocale
    whole = round(max(0, ms) / 100) if tenths else max(0, int(ms)) // 1000 * 10
    minutes, rest = divmod(whole, 600)
    hours, left = divmod(minutes, 60)
    front = f"{hours}:{left:02d}" if hours else str(minutes)
    return f"{front}:{rest // 10:02d}" + (f"{QLocale().decimalPoint()}{rest % 10}" if tenths else "")


def read_clock(words):
    """Thousandths of a second from "1:05.3", "65,3" or "1:02:03"; None when it is no time."""
    pieces = str(words).strip().replace(",", ".").split(":")
    try:
        if not 1 <= len(pieces) <= 3 or any(not piece.strip().isdigit() for piece in pieces[:-1]):
            return None
        total = float(pieces[-1])
        if not 0 <= total < 1e6:
            return None
        for power, piece in enumerate(reversed(pieces[:-1]), 1):
            total += int(piece) * 60 ** power
        return round(total * 1000)
    except (ValueError, OverflowError):
        return None
