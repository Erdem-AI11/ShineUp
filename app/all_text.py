"""Every text of a presentation as plain data: finding, changing, replacing and splitting it.

A field is (item index, place): place is "text" for text boxes and shapes, ("cell", row, col) in a
table, "question" or ("option", number) in a poll. NOTES stands for the slide's speaker notes.
Objects are changed copy-on-write (their lists are replaced, never edited), so a shallow copy of a
slide's objects is enough to come back to.
"""
from copy import deepcopy

from app.formula import has_formula
from app.rich_text import clean_runs, remap_runs

NOTES = (-1, "notes")
LIMITS = {"question": 300, "option": 120}


def item_places(item):
    """The places of an object that hold words, in reading order."""
    kind = item.get("type", "text")
    if item.get("from_master"):
        return []          # shared by every slide: changed in the slide master
    if item.get("countdown"):
        return []          # its words are the time, set in its own panel
    if kind in ("text", "shape"):
        return ["text"] if str(item.get("text", "")).strip() else []
    if kind == "table":
        from app.table_items import visible_cells
        return [("cell", row, col) for row, col in visible_cells(item)]
    if kind == "poll":
        # What holds a formula is changed in the question's own window, not as a row of signs.
        return [place for place, words in (("question", item.get("question")), *((("option", n), text) for n, text in enumerate(item.get("options") or [])))
                if not has_formula(words or "")]
    return []


def slide_fields(items):
    """A slide's fields from top to bottom, boxes side by side from left to right."""
    order = [(index, item_places(item)) for index, item in enumerate(items)]
    order = [entry for entry in order if entry[1]]
    order.sort(key=lambda entry: items[entry[0]].get("y", 0))
    lines = []             # boxes that share more than half of their height are one line
    for index, places in order:
        item = items[index]
        top, height = item.get("y", 0), max(1, item.get("h", 1))
        line = lines[-1] if lines else None
        if line and min(line[1], top + height) - top > min(line[1] - line[0], height) / 2:
            line[2].append((index, places))
        else:
            lines.append((top, top + height, [(index, places)]))
    rows = []
    for _top, _bottom, line in lines:
        line.sort(key=lambda entry: items[entry[0]].get("x", 0))
        if rows and _under_headings(items, rows[-1], line):
            rows[-1] = [boxes + [box] for boxes, box in zip(rows[-1], line)]
        else:
            rows.append([[box] for box in line])
    return [(index, place) for row in rows for column in row for index, places in column for place in places]


def _under_headings(items, row, line):
    """Columns: smaller texts, each right under a heading of its own. They are read column by column."""
    if len(line) < 2 or len(row) != len(line):
        return False
    for boxes, (index, _places) in zip(row, line):
        above, below = items[boxes[0][0]], items[index]
        if any(item.get("type", "text") != "text" for item in (above, below)):
            return False
        if abs(above.get("x", 0) - below.get("x", 0)) > 24 or below.get("font", 36) >= above.get("font", 36):
            return False
    return True


def read(items, notes, field):
    index, place = field
    if field == NOTES:
        return notes
    item = items[index]
    if place in ("text", "question"):
        return str(item.get(place, ""))
    if place[0] == "option":
        return str(item["options"][place[1]])
    return str(item["cells"][place[1]][place[2]])


def write(items, field, text):
    """Put text in an object's field; the other fields, and the lists older copies hold, stay as they are."""
    index, place = field
    item = items[index] = dict(items[index])
    if place == "text":
        if item.get("runs"):
            item["runs"] = remap_runs(item.get("text", ""), text, item["runs"])
        item["text"] = text
    elif place == "question":
        item["question"] = text[:LIMITS["question"]]
    elif place[0] == "option":
        options = list(item["options"])
        options[place[1]] = text[:LIMITS["option"]]
        item["options"] = options
    else:
        from app.table_items import fit_rows, normalize
        colour = item.pop("color", None)
        item = items[index] = deepcopy(item)
        if colour is not None:
            item["color"] = colour
        item["cells"][place[1]][place[2]] = text
        normalize(item)
        fit_rows(item)


# ----- finding ---------------------------------------------------------------------------------
def fold(text):
    """Small letters, one for one, so places in the text stay the same. The Turkish ı, I, i and İ all match."""
    out = []
    for letter in text:
        small = "i" if letter in "İIı" else letter.lower()
        out.append(small if len(small) == 1 else letter)
    return "".join(out)


def find_all(text, words, exact=False):
    if not words:
        return []
    if not exact:
        text, words = fold(text), fold(words)
    places, at = [], text.find(words)
    while at >= 0:
        places.append((at, at + len(words)))
        at = text.find(words, at + len(words))
    return places


def replaced(text, words, new, exact=False):
    """(text with every match replaced, how many)"""
    places, out, at = find_all(text, words, exact), [], 0
    for start, end in places:
        out += [text[at:start], new]
        at = end
    return "".join(out) + text[at:], len(places)


# ----- splitting a slide -------------------------------------------------------------------------
def cut_text(item, position):
    """The object up to position and what follows it, each with its own words and styling."""
    text = str(item.get("text", ""))
    runs = clean_runs(item.get("runs"), len(text))
    end = len(text[:position].rstrip())
    start = len(text) - len(text[position:].lstrip())
    parts = []
    for first, last in ((0, end), (start, len(text))):
        part = {**item, "text": text[first:last]}
        if runs:
            part["runs"] = [[max(a, first) - first, min(b, last) - first, dict(style)]
                            for a, b, style in runs if min(b, last) > max(a, first)]
        parts.append(part)
    return parts
