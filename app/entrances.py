"""When each object of a slide comes in.

An object with an entrance ("entry_effect") may also carry:
    entry_order     its place in the slide's sequence (objects without one follow their layer order)
    entry_start     "with" (with the previous one, the default), "after" (when the previous one has
                    come in) or "click" (on the next click, key or remote press in the show)
    entry_delay     milliseconds to wait before it starts (default 0)
    entry_duration  milliseconds it takes to come in (default 500)

Without these every object comes in at once over half a second, as before. The sequence is split
into steps at each "click": step 0 plays as the slide appears, each later step on a press.
"""
from app.graphics import animated_shape

ENTRY_STARTS = {"with": "With previous", "after": "After previous", "click": "On click"}
DEFAULT_DURATION = 500
STAGGER_GAP = 100


def entry_delay(item):
    return max(0, min(20000, int(item.get("entry_delay", 0) or 0)))


def entry_duration(item):
    return max(100, min(10000, int(item.get("entry_duration", DEFAULT_DURATION) or DEFAULT_DURATION)))


def entry_start(item):
    start = item.get("entry_start", "with")
    return start if start in ENTRY_STARTS else "with"


def entry_sequence(items):
    """The objects of a slide that come in, in the order they come in."""
    return [item for item, anim in timeline(items) if anim is None]


def timeline(items):
    """Every animation of the slide in its one sequence: (item, None) for an object's entrance,
    (item, anim) for its emphasis, exit or motion path (see app/animations.py)."""
    from app.animations import NAMES, anims_of
    entries = []
    for index, item in enumerate(items):
        if animated_shape(item):
            entries.append(((float(item.get("entry_order", index)), index, -1), item, None))
        for number, anim in enumerate(anims_of(item)):
            if not isinstance(anim, dict) or anim.get("effect") not in NAMES.get(anim.get("class"), {}):
                continue
            order = anim.get("order")
            entries.append(((float(order) if isinstance(order, (int, float)) else 10000.0 + index, index, number),
                            item, anim))
    entries.sort(key=lambda entry: entry[0])
    return [(item, anim) for _, item, anim in entries]


def timing(item, anim):
    """(start kind, delay ms, duration ms) of one animation of the sequence."""
    if anim is None:
        return entry_start(item), entry_delay(item), entry_duration(item)
    start = anim.get("start", "with")
    delay = max(0, min(20000, int(anim.get("delay", 0) or 0)))
    duration = max(100, min(20000, int(anim.get("duration", default_duration(anim)) or DEFAULT_DURATION)))
    return (start if start in ENTRY_STARTS else "with"), delay, duration


def default_duration(anim):
    return {"path": 2000, "emph": 1000}.get(anim.get("class"), DEFAULT_DURATION) if anim else DEFAULT_DURATION


def entry_key(item, anim):
    return id(item) if anim is None else id(anim)


def _with_code(items):
    """The sequence, and in it the parts of the code the show points at: (item, anim, number of the part or None).
    A box's parts follow its own animations; those of a box without any come last."""
    from app.code_items import focus_parts
    order = [(item, anim, None) for item, anim in timeline(items)]
    for item in items:
        if item.get("type") == "code" and item.get("focus") and not item.get("hidden"):
            own = [number for number, entry in enumerate(order) if entry[0] is item]
            at = own[-1] + 1 if own else len(order)
            order[at:at] = [(item, None, number) for number in range(len(focus_parts(item)))]
    return order


def entry_plan(items, chain_clicks=False, code=True):
    """{id(item) (its entrance) or id(anim) (another animation): (step, start_ms, duration_ms)} and the
    length of each step in ms.

    With `chain_clicks` (the editor's preview) a click waits a short moment instead, so the whole
    sequence plays in one go. A part of code the show points at is ("code", id(item), number): a click each;
    `code=False` leaves them out."""
    plan, totals = {}, [0]
    step, previous_start, previous_end = 0, 0, 0
    for item, anim, part in _with_code(items) if code else [(*entry, None) for entry in timeline(items)]:
        if part is None:
            start_kind, delay, duration = timing(item, anim)
        else:
            from app.code_items import FOCUS_MS, FOCUS_READ_MS
            start_kind, delay, duration = "click", FOCUS_READ_MS if chain_clicks else 0, FOCUS_MS
        if start_kind == "click" and chain_clicks:
            start_kind, delay = "after", delay + 350
        if start_kind == "click":
            step += 1
            totals.append(0)
            start = delay
        elif start_kind == "after":
            start = previous_end + delay
        else:
            start = previous_start + delay
        plan[entry_key(item, anim) if part is None else ("code", id(item), part)] = (step, start, duration)
        totals[step] = max(totals[step], start + duration)
        previous_start, previous_end = start, start + duration
    return plan, totals


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def normalise_order(items):
    """Give every animation its place as a plain 0, 1, 2 ... so it saves and exports clearly."""
    for number, (item, anim) in enumerate(timeline(items)):
        if anim is None:
            item["entry_order"] = number
        else:
            anim["order"] = number


def stagger(items, chosen, gap=STAGGER_GAP, effect="rise"):
    """Make the chosen objects come in one after another, top to bottom (then left to right)."""
    chosen = sorted(chosen, key=lambda item: (round(float(item.get("y", 0)) / 8), float(item.get("x", 0))))
    if not chosen:
        return
    for item in chosen:
        if not animated_shape(item):
            item["entry_effect"] = effect if not (effect == "typewriter" and item.get("type", "text") != "text") else "rise"
    picked = {id(item) for item in chosen}
    order = timeline(items)
    first = min(number for number, (item, anim) in enumerate(order) if anim is None and id(item) in picked)
    rest = [entry for entry in order if not (entry[1] is None and id(entry[0]) in picked)]
    order = rest[:first] + [(item, None) for item in chosen] + rest[first:]
    for number, (item, anim) in enumerate(order):
        if anim is None:
            item["entry_order"] = number
        else:
            anim["order"] = number
    for number, item in enumerate(chosen):
        if number:
            item["entry_start"] = "with"
            item["entry_delay"] = gap
        else:
            item.pop("entry_delay", None)
