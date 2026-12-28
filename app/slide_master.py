"""The slide master: objects and a background shared by every slide of a presentation.

The master is kept on the first slide as page["deck_master"] = {"items": [...], "background": "#rrggbb"
or None, "background_image": ""}, with colours as text so it saves as it is. Its objects are copied
onto every slide (bottom of the stack, locked, marked "from_master"), so the show, Live Control,
thumbnails and exports draw them without knowing about masters. A slide with page["no_master"]
leaves them out. In text, {slide} becomes the slide's number, {total} the number of slides and
{date} today's date.

Beside what every slide shares, a presentation can have layouts of its own: master["layouts"] = [{"id", "name", "items",
"background", "background_image"}]. A slide with page["master_layout"] = id shows that layout's objects too. A layout's
object with "slot" ("title" or "text") is a field: a slide gets its own copy to write in, which remembers the look it was
given ("slot_from") and follows the layout as long as nobody changed that look on the slide.
"""
from copy import deepcopy
from datetime import date

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor

MASTER_KEY = "deck_master"
TOKENS = ("{slide}", "{total}", "{date}")
RUNS = "runs"
SLOT = "slot"
SLOT_LOOK = ("x", "y", "w", "h", "font", "font_family", "font_weight", "color", "bold", "italic", "underline", "alignment")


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


def layouts_of(master):
    return (master or {}).get("layouts") or []


def find_layout(master, layout_id):
    return next((layout for layout in layouts_of(master) if layout["id"] == layout_id), None) if layout_id else None


def has_content(master):
    return bool(master and (master.get("items") or master.get("background") or master.get("background_image") or master.get("layouts")))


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
    for item in live_items([item for item in master.get("items", []) if not item.get(SLOT)]):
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


def plain_look(item):
    """What a field on a slide takes from its layout, as it is stored."""
    look = {key: item[key] for key in SLOT_LOOK if key in item}
    if "color" in look:
        look["color"] = QColor(look["color"]).name(QColor.NameFormat.HexArgb)
    return look


def follow_slots(items, layout):
    """The slide's fields where the layout has them now; what was changed on the slide itself stays. True when one changed."""
    slots, changed = {item.get("master_ref"): item for item in layout.get("items", []) if item.get(SLOT)}, False
    for item in items:
        given = item.get("slot_from")
        slot = slots.get(given.get("ref")) if given else None
        if slot is None:
            continue
        now, wanted, before = plain_look(item), plain_look(slot), given.get("look", {})
        if wanted == before:
            continue
        for key in [key for key in SLOT_LOOK if key in wanted and wanted[key] != before.get(key)]:
            if now.get(key) == before.get(key):
                item[key] = QColor(wanted[key]) if key == "color" else wanted[key]
        item["slot_from"] = {"ref": given["ref"], "look": wanted}
        changed = True
    return changed


def slot_copies(layout, only=None):
    """The layout's fields as a slide's own objects."""
    made = []
    for item in live_items([item for item in layout.get("items", []) if item.get(SLOT) and (only is None or item in only)]):
        ref = item.pop("master_ref", None)
        item["slot_from"] = {"ref": ref, "look": plain_look(item)}
        made.append(item)
    return made


def use_layout(pages, number, layout_id):
    """Puts a layout (or none) on one slide. Its words move into the new fields of the same kind, in order; words with no
    field left stay where they are, and a field with no words comes empty to be filled in."""
    master, page = keep_master_first(pages), pages[number]
    layout = find_layout(master, layout_id)
    if layout is None:
        page.pop("master_layout", None)
        apply_master(pages)
        return
    page["master_layout"] = layout_id
    page.pop("no_master", None)
    own = [item for item in page.get("items", []) if not item.get("from_master")]
    texts = [item for item in own if item.get("type", "text") == "text" and not item.get("countdown") and not item.get("hidden")]
    known = [item for item in texts if item.get(SLOT)]
    loose = [item for item in texts if not item.get(SLOT) and str(item.get("text", "")).strip()]
    if not any(item[SLOT] == "title" for item in known) and loose:
        first = max(loose, key=lambda item: item.get("font", 0))
        waiting = {"title": [first], "text": [item for item in loose if item is not first]}
    else:
        waiting = {"title": [], "text": loose}
    for kind in waiting:
        waiting[kind] = [item for item in known if item[SLOT] == kind] + waiting[kind]
    for field in slot_copies(layout):
        queue = waiting.get(field[SLOT], [])
        if queue:
            item = queue.pop(0)
            item.update({key: field[key] for key in (*SLOT_LOOK, SLOT, "slot_from") if key in field})
            item.pop("_auto_base_x", None)
        else:
            own.append(field)
    page["items"] = own
    if layout.get("background"):
        page["background"], page["background_image"] = QColor(layout["background"]), layout.get("background_image", "")
        page.pop("background_style", None)
    apply_master(pages)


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
        layout = find_layout(master, page.get("master_layout"))
        followed = bool(layout) and follow_slots(own, layout)
        wanted = []
        if master and not page.get("no_master"):
            wanted = master_copies(master, number + 1, total, today) + (master_copies(layout, number + 1, total, today) if layout else [])
        items = in_layers(wanted, own, page)
        if followed or items != page.get("items", []):
            page["items"] = items
            changed.append(number)
    return changed


def apply_background(pages, master):
    """The master's background on every slide that shows the master."""
    if not master:
        return []
    changed = []
    for number, page in enumerate(pages):
        if page.get("no_master"):
            continue
        layout = find_layout(master, page.get("master_layout"))
        source = layout if layout and layout.get("background") else master
        if not source.get("background"):
            continue
        color = QColor(source["background"])
        image = source.get("background_image", "")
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
    holder = next((one for one in (master, *layouts_of(master)) if any(item.get("master_ref") == ref for item in one.get("items", []))), None)
    if holder is None:
        return False
    holder["items"] = [item for item in holder["items"] if item.get("master_ref") != ref]
    apply_master(pages)
    return True
