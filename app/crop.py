"""Cropping a picture, as PowerPoint does: the picture itself is kept whole, and the box shows part of it.

item["crop"] = [left, top, right, bottom]: the share of the picture's width / height cut off each side
(PowerPoint's a:srcRect, divided by 100000). A negative share leaves empty room on that side, as
"Fit" does. item["crop_shape"] = a shape name from app.core.SHAPES: the picture shown in that outline
("Crop to Shape")."""
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainterPath

# Shape -> PowerPoint preset geometry, for "Crop to Shape" in .pptx files.
PRESETS = {"rounded rectangle": "roundRect", "ellipse": "ellipse", "circle": "ellipse", "triangle": "triangle", "right triangle": "rtTriangle",
           "diamond": "diamond", "parallelogram": "parallelogram", "trapezoid": "trapezoid",
           "pentagon": "pentagon", "hexagon": "hexagon", "octagon": "octagon", "star": "star5",
           "heart": "heart", "cloud": "cloud", "moon": "moon", "lightning": "lightningBolt",
           "arrow": "rightArrow", "chevron": "chevron", "plus": "plus", "ring": "donut"}
FROM_PRESET = {value: key for key, value in PRESETS.items() if key != "circle"}
SHAPES = ("rectangle", "rounded rectangle", "ellipse", "triangle", "right triangle", "diamond", "parallelogram", "trapezoid", "pentagon",
          "hexagon", "octagon", "star", "heart", "cloud", "moon", "lightning", "arrow", "chevron", "plus")
RATIOS = (("1:1", 1, 1), ("2:3", 2, 3), ("3:2", 3, 2), ("3:4", 3, 4), ("4:3", 4, 3), ("4:5", 4, 5),
          ("5:4", 5, 4), ("9:16", 9, 16), ("16:9", 16, 9), ("16:10", 16, 10))
SMALLEST = 0.02          # the box always shows at least this share of the picture


def crop_of(item):
    """(left, top, right, bottom), each kept so the box shows some of the picture."""
    value = item.get("crop")
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return (0.0, 0.0, 0.0, 0.0)
    try:
        l, t, r, b = (max(-4.0, min(1.0, float(part))) for part in value)
    except (TypeError, ValueError):
        return (0.0, 0.0, 0.0, 0.0)
    if 1 - l - r < SMALLEST or 1 - t - b < SMALLEST:
        return (0.0, 0.0, 0.0, 0.0)
    return (l, t, r, b)


def is_cropped(item):
    return any(crop_of(item)) or bool(item.get("crop_shape"))


def picture_rect(item, frame=None):
    """Where the whole picture lies, in slide units, for the box (its frame) and its crop."""
    frame = QRectF(item["x"], item["y"], item["w"], item["h"]) if frame is None else QRectF(frame)
    l, t, r, b = crop_of(item)
    width, height = frame.width() / (1 - l - r), frame.height() / (1 - t - b)
    return QRectF(frame.x() - l * width, frame.y() - t * height, width, height)


def crop_between(picture, frame):
    """The crop that shows `frame` of a picture lying at `picture`."""
    width, height = max(1e-6, picture.width()), max(1e-6, picture.height())
    return [(frame.left() - picture.left()) / width, (frame.top() - picture.top()) / height,
            (picture.right() - frame.right()) / width, (picture.bottom() - frame.bottom()) / height]


def store(item, picture, frame):
    """The box at `frame` showing the picture lying at `picture`."""
    item["x"], item["y"], item["w"], item["h"] = frame.x(), frame.y(), max(1.0, frame.width()), max(1.0, frame.height())
    crop = [round(part, 5) for part in crop_between(picture, frame)]
    if any(abs(part) > 1e-5 for part in crop):
        item["crop"] = crop
    else:
        item.pop("crop", None)


def outline(item, rect):
    """The outline the picture is shown in: the box, or the shape it is cropped to."""
    path = QPainterPath()
    shape = item.get("crop_shape")
    if shape == "rounded rectangle":
        corner = min(rect.width(), rect.height()) * .16667      # PowerPoint's roundRect at its start
        path.addRoundedRect(rect, corner, corner)
        return path
    if shape and shape != "rectangle":
        from app.graphics import _vector_path
        path = _vector_path({"type": "shape", "shape": shape, "outline_path": item.get("outline_path"), "x": rect.x(), "y": rect.y(),
                             "w": rect.width(), "h": rect.height()})
        if not path.isEmpty():
            return path
    path.addRect(rect)
    return path


# ----- the menu's commands -----------------------------------------------------------------------------------
def fill(item, size):
    """The picture fills the box, cut evenly where it overflows (no stretching)."""
    frame = QRectF(item["x"], item["y"], item["w"], item["h"])
    scale = max(frame.width() / size.width(), frame.height() / size.height())
    picture = QRectF(0, 0, size.width() * scale, size.height() * scale)
    picture.moveCenter(frame.center())
    store(item, picture, frame)


def fit(item, size):
    """The whole picture inside the box, room left at two sides."""
    frame = QRectF(item["x"], item["y"], item["w"], item["h"])
    scale = min(frame.width() / size.width(), frame.height() / size.height())
    picture = QRectF(0, 0, size.width() * scale, size.height() * scale)
    picture.moveCenter(frame.center())
    store(item, picture, frame)


def aspect(item, across, down):
    """The box takes this shape, as large as it fits in the part of the picture now shown."""
    picture = picture_rect(item)
    frame = QRectF(item["x"], item["y"], item["w"], item["h"])
    ratio = across / down
    if frame.width() / frame.height() > ratio:
        width, height = frame.height() * ratio, frame.height()
    else:
        width, height = frame.width(), frame.width() / ratio
    shaped = QRectF(0, 0, width, height)
    shaped.moveCenter(frame.center())
    store(item, picture, shaped)


def reset(item, size):
    """The whole picture again, at its own proportions and the box's width."""
    item.pop("crop", None)
    item.pop("crop_shape", None)
    centre_y = item["y"] + item["h"] / 2
    item["h"] = max(1.0, item["w"] * size.height() / max(1, size.width()))
    item["y"] = centre_y - item["h"] / 2


def keep_covered(picture, frame):
    """The picture moved as little as needed so it still fills the frame (no empty room appears in the
    box). Along a side where the picture is smaller than the frame (after Fit), it stays inside instead."""
    moved = QRectF(picture)
    if moved.width() >= frame.width():
        moved.moveLeft(min(frame.left(), max(frame.right() - moved.width(), moved.left())))
    else:
        moved.moveLeft(max(frame.left(), min(frame.right() - moved.width(), moved.left())))
    if moved.height() >= frame.height():
        moved.moveTop(min(frame.top(), max(frame.bottom() - moved.height(), moved.top())))
    else:
        moved.moveTop(max(frame.top(), min(frame.bottom() - moved.height(), moved.top())))
    return moved


# ----- dragging in crop mode ---------------------------------------------------------------------------------
HANDLES = ("tl", "t", "tr", "r", "br", "b", "bl", "l")


def drag_frame(frame, picture, handle, dx, dy, keep_ratio=False):
    """The crop frame with one handle moved; never smaller than a few units, and never out past the
    picture (or past where the frame already was, for a picture fitted with room around it)."""
    left, top, right, bottom = frame.left(), frame.top(), frame.right(), frame.bottom()
    bounds = QRectF(picture).united(frame) if picture is not None else None
    if bounds is not None:
        dx = max(bounds.left() - left, dx) if "l" in handle else min(bounds.right() - right, dx) if "r" in handle else dx
        dy = max(bounds.top() - top, dy) if handle.startswith("t") else min(bounds.bottom() - bottom, dy) if handle.startswith("b") else dy
    if "l" in handle:
        left = min(left + dx, right - 8)
    if "r" in handle:
        right = max(right + dx, left + 8)
    if handle.startswith("t"):
        top = min(top + dy, bottom - 8)
    if handle.startswith("b"):
        bottom = max(bottom + dy, top + 8)
    moved = QRectF(left, top, right - left, bottom - top)
    if keep_ratio and len(handle) == 2 and frame.height() > 0:
        ratio = frame.width() / frame.height()
        if moved.width() / max(1e-6, moved.height()) > ratio:
            height, width = moved.height(), moved.height() * ratio
        else:
            width, height = moved.width(), moved.width() / ratio
        x = moved.right() - width if "l" in handle else moved.left()
        y = moved.bottom() - height if handle.startswith("t") else moved.top()
        moved = QRectF(x, y, width, height)
        if bounds is not None and not bounds.contains(moved):
            moved = moved.intersected(bounds)
    return moved
