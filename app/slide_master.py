"""The slide master: objects and a background shared by every slide of a presentation.

The master is kept on the first slide as page["deck_master"] = {"items": [...], "background": "#rrggbb"
or None, "background_image": ""}, with colours as text so it saves as it is. Its objects are copied
onto every slide (bottom of the stack, locked, marked "from_master"), so the show, Live Control,
thumbnails and exports draw them without knowing about masters. A slide with page["no_master"]
leaves them out. In text, {slide} becomes the slide's number, {total} the number of slides and
{date} today's date.
"""
from copy import deepcopy
from datetime import date

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor

MASTER_KEY = "deck_master"
TOKENS = ("{slide}", "{total}", "{date}")
RUNS = "runs"


def deck_master(pages):
    return next((page[MASTER_KEY] for page in pages if page.get(MASTER_KEY)), None)


def keep_master_first(pages):
    """The master rides on the first slide, wherever slides were moved."""
    master = None
    for page in pages:
        found = page.pop(MASTER_KEY, None)
        master = master or found
    if master and pages:
        pages[0][MASTER_KEY] = master
    return master


def has_content(master):
    return bool(master and (master.get("items") or master.get("background") or master.get("background_image")))


def stored_items(items):
    """Canvas objects as the master keeps them: no QColor, no slide-only marks."""
    kept = []
    for item in items:
        entry = {key: (value.name(QColor.NameFormat.HexArgb) if isinstance(value, QColor) else deepcopy(value))
                 for key, value in item.items() if key not in ("from_master",) and not key.startswith("_")}
        if not entry.get("master_ref"):
            import uuid
            entry["master_ref"] = uuid.uuid4().hex     # ties every slide's copy to this object
        kept.append(entry)
    return kept


def live_items(items):
    """Master objects back as canvas objects (colours as QColor), to edit the master."""
    return [{**deepcopy(item), "color": QColor(item.get("color", "#ffffff"))} for item in items]


def fill_tokens(text, number, total, today=None):
    today = today or date.today().strftime("%d.%m.%Y")
    return str(text).replace("{slide}", str(number)).replace("{total}", str(total)).replace("{date}", today)


def master_copies(master, number, total, today=None):
    copies = []
    for item in live_items(master.get("items", [])):
        item["from_master"] = True
        item["locked"] = True
        item.pop("layout_slot", None)
        original = item.get("text")
        if original:
            filled = fill_tokens(original, number, total, today)
            if filled != original:
                item["text"] = filled
                item.pop(RUNS, None)      # character styling no longer lines up with the text
        copies.append(item)
    return copies


def in_layers(copies, own, page):
    """The master's objects under the slide's own, but a brand's logo over them: it is never half covered.
    Where something of the slide lies behind the logo, or the ground is another one, it gets a plate of its brand's ground."""
    under, over = [], []
    for item in copies:
        if not item.get("brand_logo"):
            under.append(item)
            continue
        if item.get("plate"):
            box = QRectF(item["x"], item["y"], item["w"], item["h"]).adjusted(-10, -8, 10, 8)
            covered = any(not other.get("hidden") and other.get("type", "text") != "text" and "w" in other and "h" in other
                          and QRectF(other["x"], other["y"], other["w"], other["h"]).normalized().intersects(box) for other in own)
            if covered or page.get("background_image") or page.get("background_style") \
                    or QColor(page.get("background", "#ffffff")) != QColor(item["plate"]):
                over.append({"type": "shape", "role": "fixed", "shape": "rectangle", "x": box.x(), "y": box.y(), "w": box.width(),
                             "h": box.height(), "thickness": 0, "dash": "Solid", "opacity": 100, "font": 26,
                             "font_family": "Segoe UI", "font_weight": 400, "bold": False, "text": "",
                             "color": QColor(item["plate"]), "master_ref": item.get("master_ref"),
                             "brand_plate": True, "from_master": True, "locked": True})
        over.append(item)
    return under + own + over


def apply_master(pages, today=None):
    """Puts the master's objects on every slide that shows it. Returns the numbers of the slides
    that changed."""
    master = keep_master_first(pages)
    changed = []
    total = len(pages)
    for number, page in enumerate(pages):
        own = [item for item in page.get("items", []) if not item.get("from_master")]
        wanted = master_copies(master, number + 1, total, today) if master and not page.get("no_master") else []
        items = in_layers(wanted, own, page)
        if items != page.get("items", []):
            page["items"] = items
            changed.append(number)
    return changed


def apply_background(pages, master):
    """The master's background on every slide that shows the master."""
    if not master or not master.get("background"):
        return []
    changed = []
    for number, page in enumerate(pages):
        if page.get("no_master"):
            continue
        color = QColor(master["background"])
        image = master.get("background_image", "")
        if QColor(page.get("background", "#ffffff")) != color or page.get("background_image", "") != image:
            page["background"] = color
            page["background_image"] = image
            changed.append(number)
    return changed


def remove_master_object(pages, ref):
    """Takes one object off the master, and so off every slide. True when it was there."""
    master = keep_master_first(pages)
    if not master:
        return False
    kept = [item for item in master.get("items", []) if item.get("master_ref") != ref]
    if len(kept) == len(master.get("items", [])):
        return False
    master["items"] = kept
    apply_master(pages)
    return True
