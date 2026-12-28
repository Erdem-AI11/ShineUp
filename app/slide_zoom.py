"""Slide zoom: a slide's own picture on another slide. Clicked in a show, the view flies into it until that slide fills
the screen, and "next" or "previous" there flies back out to where it was.

It is an ordinary picture whose link goes to the slide: item["link"] = {"kind": "slide", "cue": ...}, with
item["slide_zoom"] = {"back": True, "seen": ...}. "seen" says how that slide looked when the picture was drawn, so it is
only drawn anew after a change. Where slide zoom is not known (a PDF, PowerPoint) the picture and its link remain."""
import base64
import hashlib

from PySide6.QtCore import QBuffer, QEasingCurve, QIODevice, QRectF
from PySide6.QtGui import QColor

from app.slide_size import slide_size

ACROSS = 800                                    # pixels of the picture kept in the presentation
MS, CURVE = 780, QEasingCurve.Type.InOutCubic
GAP = 24


def target_of(item, pages):
    """The number of the slide a zoom shows, or None: not a zoom, or that slide is gone."""
    link = item.get("link") or {}
    if not item.get("slide_zoom") or link.get("kind") != "slide":
        return None
    return next((n for n, page in enumerate(pages) if page.get("cue_id") and page["cue_id"] == link.get("cue")), None)


def look_of(page):
    """A slide's looks in a few letters. Zooms on it count without their pictures: two slides that show each other
    would never come to rest."""
    def plain(value):
        if isinstance(value, QColor):
            return value.name(QColor.NameFormat.HexArgb)
        if isinstance(value, dict):
            return sorted((key, plain(one)) for key, one in value.items())
        if isinstance(value, (list, tuple)):
            return [plain(one) for one in value]
        return round(value, 3) if isinstance(value, float) else value
    skipped = ("poster", "path", "slide_zoom")
    items = [plain({key: value for key, value in item.items() if not key.startswith("_")
                    and not (item.get("slide_zoom") and key in skipped)}) for item in page.get("items", [])]
    ground = [plain(page.get(key)) for key in ("background", "background_image", "background_style")]
    return hashlib.sha1(repr((items, ground, slide_size(page))).encode("utf-8", "replace")).hexdigest()[:16]


def picture_of(page, render):
    """{"poster", "path"} of a slide, drawn small."""
    w, h = slide_size(page)
    image = render(page, ACROSS, max(1, round(ACROSS * h / w)))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG", 60)
    data = bytes(buffer.data())
    return {"poster": base64.b64encode(data).decode("ascii"), "path": "zoom-" + hashlib.sha1(data).hexdigest()[:16]}


def refresh(items, pages, render):
    """Draws anew the zooms whose slide looks different now. True when one was."""
    changed = False
    for item in items:
        number = target_of(item, pages)
        if number is None:
            continue
        look = look_of(pages[number])
        if item["slide_zoom"].get("seen") != look:
            item.update(picture_of(pages[number], render), slide_zoom={**item["slide_zoom"], "seen": look})
            changed = True
    return changed


def places(count, size, ratio, taken=()):
    """Boxes for `count` pictures of this shape (w / h) on a slide: one alone at the lower right, several in even rows."""
    w, h = size
    if count == 1:
        wide = w * .3
        high = wide / ratio
        if high > h * .4:
            wide, high = h * .4 * ratio, h * .4
        step = 18 * (sum(1 for item in taken if item.get("slide_zoom")) % 8)
        return [(w - GAP * 2 - wide - step, h - GAP * 2 - high - step, wide, high)]
    room_w, room_h = w - 4 * GAP, h - 4 * GAP
    best = None
    for columns in range(1, count + 1):
        rows = -(-count // columns)
        wide = min((room_w - (columns - 1) * GAP) / columns, (room_h - (rows - 1) * GAP) / rows * ratio)
        if best is None or wide > best[0]:
            best = wide, columns, rows
    wide, columns, rows = best
    high = wide / ratio
    top = (h - rows * high - (rows - 1) * GAP) / 2
    made = []
    for n in range(count):
        row, column = divmod(n, columns)
        in_row = min(columns, count - row * columns)
        left = (w - in_row * wide - (in_row - 1) * GAP) / 2
        made.append((left + column * (wide + GAP), top + row * (high + GAP), wide, high))
    return made


def make(page, box, render, back=True):
    from app.slide_links import ensure_cue
    x, y, w, h = box
    return {"type": "image", **picture_of(page, render), "x": round(x), "y": round(y), "w": round(w), "h": round(h),
            "font": 36, "color": QColor("#ffffff"), "opacity": 100, "link": {"kind": "slide", "cue": ensure_cue(page)},
            "slide_zoom": {"back": bool(back), "seen": look_of(page)}}


class Trail:
    """The zooms a show flew into and has not left yet."""

    def __init__(self):
        self.steps = []                          # (slide it came from, slide shown, the picture's place there)

    def enter(self, came_from, target, item, size):
        """Returns how the view moves: (the picture's place in parts of the slide, outwards?)."""
        while self.steps and self.steps[-1][1] != came_from:
            self.steps.pop()
        place = QRectF(item["x"] / size[0], item["y"] / size[1], item["w"] / size[0], item["h"] / size[1])
        if (item.get("slide_zoom") or {}).get("back", True):
            self.steps.append((came_from, target, place))
        return place, False

    def leave(self, index):
        """From this slide back out: (the slide to return to, how the view moves), or None."""
        while self.steps:
            came_from, target, place = self.steps.pop()
            if target == index:
                return came_from, (place, True)
        return None


def paint(painter, t, old, new, rect, slide, place, outwards):
    """One frame. rect: the view; slide: where the slide lies in it; place: the picture's place in parts of the slide.
    Outwards it is the way in, run backwards."""
    if outwards:
        old, new, t = new, old, 1 - t
    if old is None or new is None:
        shown = old if new is None else new
        painter.drawPixmap(rect, shown, QRectF(shown.rect()))
        return
    box = QRectF(slide.x() + place.x() * slide.width(), slide.y() + place.y() * slide.height(),
                 max(1.0, place.width() * slide.width()), max(1.0, place.height() * slide.height()))
    painter.fillRect(rect, QColor("#000000"))

    def follow(start, length, to, whole):
        """This direction's scale and shift: at 0 as it is, at 1 the box on the slide's place, evenly fast in between."""
        most = whole / length
        if abs(most - 1) < 1e-6:
            return 1.0, (to - start) * t
        still, scale = (to - most * start) / (1 - most), most ** t
        return scale, still - scale * still
    sx, dx = follow(box.x(), box.width(), slide.x(), slide.width())
    sy, dy = follow(box.y(), box.height(), slide.y(), slide.height())

    def moved(r):
        return QRectF(r.x() * sx + dx, r.y() * sy + dy, r.width() * sx, r.height() * sy)

    def part(picture):
        across, down = picture.width() / rect.width(), picture.height() / rect.height()
        return QRectF((slide.x() - rect.x()) * across, (slide.y() - rect.y()) * down, slide.width() * across, slide.height() * down)
    painter.save()
    painter.setClipRect(slide)
    painter.drawPixmap(moved(slide), old, part(old))
    painter.setOpacity(min(1.0, t / .45))
    painter.drawPixmap(moved(box), new, part(new))
    painter.restore()
