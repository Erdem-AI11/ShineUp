"""Morph pairs: an object and what it becomes on the next slide. Both carry the same `morph_id`; two of them on
slides that follow each other are a pair. A slide reached this way has `morph_only`: only its pairs flow there,
and `morph_ms` when the change is quicker or slower than usual."""
import uuid
from copy import deepcopy

from app.core import msg
from app.slide_size import slide_size

SPEEDS = (("Fast", 500), ("Normal speed", 900), ("Slow", 1600))


def neighbour(pages, index, step):
    """The slide shown before (-1) or after (1) slide `index`, or None."""
    index += step
    while 0 <= index < len(pages) and pages[index].get("skipped"):
        index += step
    return index if 0 <= index < len(pages) else None


def ids(items):
    return {item["morph_id"] for item in items if item.get("morph_id")}


def items_of(editor, index):
    return editor.slide_canvas.items if index == editor.design_index else editor.design_pages[index]["items"]


def partners(editor, item):
    """The slides before and after this one that hold the object's pair: (number or None, number or None)."""
    key = item.get("morph_id")
    if not key or getattr(editor, "master_editing", False) or not editor.design_pages:
        return None, None
    found = []
    for step in (-1, 1):
        number = neighbour(editor.design_pages, editor.design_index, step)
        found.append(number if number is not None and key in ids(items_of(editor, number)) else None)
    return tuple(found)


def can_go_on(editor, chosen):
    """The number of the next slide, when an object there could be made from every chosen one."""
    pages, here = editor.design_pages, editor.design_index
    after = None if getattr(editor, "master_editing", False) or not chosen else neighbour(pages, here, 1)
    if after is None or slide_size(pages[after]) != slide_size(pages[here]):
        return None
    there = ids(pages[after]["items"])
    return None if any(item.get("morph_id") in there or item.get("from_master") for item in chosen) else after


def morph_on(editor, indices):
    """Puts the chosen objects on the next slide as well, as what they become there, and opens that slide."""
    canvas = editor.slide_canvas
    chosen = [canvas.items[i] for i in indices]
    after = can_go_on(editor, chosen)
    if after is None or not editor.room_for_models(chosen):
        return
    canvas.finish_inline_edit()
    canvas.push_history()
    groups, copies, polls = {}, [], []
    for item in chosen:
        item.setdefault("morph_id", uuid.uuid4().hex)
        copy = deepcopy(item)
        for key in ("uid", "_auto_base_x", "layout_slot", "entry_effect"):
            copy.pop(key, None)
        if copy.get("group"):
            copy["group"] = groups.setdefault(copy["group"], uuid.uuid4().hex)
        if copy.get("poll_id"):
            polls.append(copy["poll_id"])
        copies.append(copy)
    if polls:
        from app.contest import fresh_poll_ids
        fresh_poll_ids(copies, polls)
    editor.slide_strip.setCurrentRow(after)
    if editor.design_index != after or not canvas.has_room(copies):
        return
    page = editor.design_pages[after]
    if page.get("transition") != "morph":
        page.update(transition="morph", morph_only=True)
    canvas.push_history()
    start = len(canvas.items)
    canvas.items.extend(copies)
    canvas.set_selection(range(start, len(canvas.items)))
    canvas.setFocus()
    editor.queue_thumbnail()
    editor.save_recovery_copy()


def go_to(editor, item, number):
    key = item.get("morph_id")
    editor.slide_strip.setCurrentRow(number)
    canvas = editor.slide_canvas
    canvas.set_selection([i for i, one in enumerate(canvas.items) if one.get("morph_id") == key][:1])
    canvas.setFocus()


def part(editor, indices):
    """The chosen objects are nobody's pair any more. A slide left without one is no longer reached by Morph,
    unless Morph was chosen for the slide itself."""
    canvas, pages, here = editor.slide_canvas, editor.design_pages, editor.design_index
    canvas.push_history()
    for i in indices:
        canvas.items[i].pop("morph_id", None)
    before, after = neighbour(pages, here, -1), neighbour(pages, here, 1)
    for first, second in ((before, here), (here, after)):
        if first is None or second is None or not pages[second].get("morph_only"):
            continue
        if not ids(items_of(editor, first)) & ids(items_of(editor, second)):
            for key in ("morph_only", "morph_ms"):
                pages[second].pop(key, None)
            pages[second]["transition"] = "none"
    canvas.update()
    editor.save_recovery_copy()


def choose_transition(page, style):
    """A transition chosen for the slide itself: with Morph everything the slides share flows."""
    page["transition"] = style
    page.pop("morph_only", None)


def fill_menu(editor, menu, item, indices):
    """The settings of a pair, the same on both its slides."""
    before, after = partners(editor, item)
    for number, words in ((before, "Go to the pair on slide {0}"), (after, "Go to the pair on slide {0}")):
        if number is not None:
            menu.addAction(str(msg(words, number + 1))).triggered.connect(lambda _=False, n=number: go_to(editor, item, n))
    menu.addSeparator()
    page = editor.design_pages[after if after is not None else editor.design_index]
    for words, length in SPEEDS:
        action = menu.addAction(str(msg(words)))
        action.setCheckable(True)
        action.setChecked(page.get("morph_ms", 900) == length)

        def use(_=False, length=length):
            page["morph_ms"] = length
            editor.save_recovery_copy()
        action.triggered.connect(use)
    menu.addSeparator()
    menu.addAction(str(msg("Separate the pair"))).triggered.connect(lambda _=False: part(editor, indices))


def add_to_menu(editor, canvas, menu, index, add, inside):
    """What a right click on an object offers: going on to the next slide, and the settings of its pair."""
    indices = canvas.selection_group or [index]
    chosen, item = [canvas.items[i] for i in indices], canvas.items[index]
    if can_go_on(editor, chosen) is not None:
        add("transition", "Morph to the next slide", lambda: morph_on(editor, indices))
    if partners(editor, item) != (None, None):
        fill_menu(editor, inside("transition", "Morph pair"), item, indices)
