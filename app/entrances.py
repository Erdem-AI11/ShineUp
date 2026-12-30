"""When each object of a slide comes in.

An object with an entrance ("entry_effect") may also carry:
    entry_order     its place in the slide's sequence (objects without one follow their layer order)
    entry_start     "with" (with the previous one, the default), "after" (when the previous one has
                    come in), "click" (on the next click, key or remote press in the show) or
                    "object" (when the object named by "entry_trigger", its uid, is clicked)
    entry_delay     milliseconds to wait before it starts (default 0)
    entry_duration  milliseconds it takes to come in (default 500)

Without these every object comes in at once over half a second, as before. The sequence is split
into steps at each "click": step 0 plays as the slide appears, each later step on a press.
The other animations of an object carry the same as "order", "start", "trigger", "delay", "duration".

Each object that is clicked has a sequence of its own beside that one: every "object" starts a new step of
it, and what follows with "with" or "after" belongs to that step. "Next" does not wait for these.
"""
import uuid

from app.graphics import animated_shape

ENTRY_STARTS = {"with": "With previous", "after": "After previous", "click": "On click", "object": "On clicking an object"}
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


# ----- started by clicking an object ----------------------------------------------------------------------------
def can_trigger(item):
    """Whether a click on this object can start something: not one whose clicks have a use of their own."""
    return not (item.get("hidden") or item.get("from_master") or item.get("type") in ("poll", "wheel") or item.get("live")
                or item.get("web") or item.get("countdown"))


def trigger_uid(item, anim):
    """The object this animation waits for, or None when it starts in another way."""
    holder, start, field = (item, "entry_start", "entry_trigger") if anim is None else (anim, "start", "trigger")
    return holder.get(field) or None if holder.get(start) == "object" else None


def set_trigger(item, anim, uid):
    holder, start, field = (item, "entry_start", "entry_trigger") if anim is None else (anim, "start", "trigger")
    if uid:
        holder[start], holder[field] = "object", uid
    else:
        holder.pop(start, None)
        holder.pop(field, None)


def by_uid(items):
    """{uid: object}; of two with the same one the first counts, as for comments and editing together."""
    found = {}
    for item in items:
        if item.get("uid") and can_trigger(item):
            found.setdefault(item["uid"], item)
    return found


def name_trigger(items, item):
    """The uid of the object to be clicked; it gets one that no other object of the slide has."""
    if not item.get("uid") or any(one is not item and one.get("uid") == item["uid"] for one in items):
        item["uid"] = uuid.uuid4().hex[:16]
    return item["uid"]


def renamed_triggers(copies, names):
    """Copies that were copied together with the object they wait for, wait for its copy."""
    for item in copies:
        for holder, field in [(item, "entry_trigger")] + [(anim, "trigger") for anim in item.get("anims") or [] if isinstance(anim, dict)]:
            if holder.get(field) in names:
                holder[field] = names[holder[field]]


def _planned(items, chain_clicks=False, code=True, closed=frozenset()):
    """{key: (uid of the object clicked or None, step, start_ms, duration_ms)} and {uid or None: length of each step}.

    What waits for an object that is not there, is hidden, or could itself never come in, comes on the next
    click instead: nothing on a slide may stay out of reach. So does what is in `closed`."""
    plan, totals = {}, {None: [0]}
    here = by_uid(items)
    where, previous_start, previous_end = None, 0, 0
    for item, anim, part in _with_code(items) if code else [(*entry, None) for entry in timeline(items)]:
        if part is None:
            start_kind, delay, duration = timing(item, anim)
        else:
            from app.code_items import FOCUS_MS, FOCUS_READ_MS
            start_kind, delay, duration = "click", FOCUS_READ_MS if chain_clicks else 0, FOCUS_MS
        uid = trigger_uid(item, anim) if start_kind == "object" else None
        if start_kind == "object" and (uid not in here or uid in closed):
            start_kind = "click"
        if start_kind in ("click", "object") and chain_clicks:
            start_kind, delay = "after", delay + 350
        if start_kind in ("click", "object"):
            where = uid if start_kind == "object" else None
            totals.setdefault(where, []).append(0)
            start = delay
        elif start_kind == "after":
            start = previous_end + delay
        else:
            start = previous_start + delay
        steps = totals[where]
        plan[entry_key(item, anim) if part is None else ("code", id(item), part)] = (where, len(steps) - 1, start, duration)
        steps[-1] = max(steps[-1], start + duration)
        previous_start, previous_end = start, start + duration
    waiting = {uid for uid in totals if uid is not None}
    seen, grown = set(), True
    while waiting and grown:
        come = {uid for uid in waiting - seen if plan.get(id(here[uid]), (None,))[0] in seen | {None}}
        grown = bool(come)
        seen |= come
    if waiting - seen:
        return _planned(items, chain_clicks, code, closed | (waiting - seen))
    return plan, totals


def trigger_plan(items, code=True, closed=frozenset()):
    """What clicks on objects play: {key: (uid of the object, step, start_ms, duration_ms)} and
    {uid: the length of each of its steps in ms}."""
    plan, totals = _planned(items, code=code, closed=closed)
    return ({key: entry for key, entry in plan.items() if entry[0] is not None},
            {uid: steps for uid, steps in totals.items() if uid is not None})


def triggers_for(items, item, anim):
    """The objects this animation can wait for. An object cannot be clicked before it has come in, so its own
    entrance, and what comes in only after it, are left out."""
    if anim is not None:
        return [one for one in items if can_trigger(one)]
    held, here, plan = {id(item)}, by_uid(items), _planned(items)[0]
    while True:
        more = {id(one) for one in items if id(one) not in held and plan.get(id(one), (None,))[0] is not None
                and id(here[plan[id(one)][0]]) in held}
        if not more:
            return [one for one in items if can_trigger(one) and id(one) not in held]
        held |= more


def nearest_trigger(items, item, anim):
    """The object offered first: for an entrance the one next to it (a question beside its answer), else the object itself."""
    choices = triggers_for(items, item, anim)
    if any(one is item for one in choices):
        return item

    def apart(one):
        across = max(one["x"] - item["x"] - item["w"], item["x"] - one["x"] - one["w"], 0)
        down = max(one["y"] - item["y"] - item["h"], item["y"] - one["y"] - one["h"], 0)
        return across + down, one["y"] > item["y"]
    return min(choices, key=apart, default=None)


def _put_in_order(order):
    for number, (item, anim) in enumerate(order):
        if anim is None:
            item["entry_order"] = number
        else:
            anim["order"] = number


def _same(entry, item, anim):
    return entry[0] is item and entry[1] is anim


def start_with(items, item, anim, kind, uid=None):
    """Sets how an animation begins and gives it its place in the order, so that none of the others begins
    in another way than before. What came along with it on its click still does."""
    order, plan = timeline(items), _planned(items, code=False)[0]
    at = next(n for n, entry in enumerate(order) if _same(entry, item, anim))
    was, group = timing(item, anim)[0], [order[at]]
    if was in ("click", "object"):
        for entry in order[at + 1:]:
            if timing(*entry)[0] in ("click", "object"):
                break
            group.append(entry)
    set_trigger(item, anim, uid if kind == "object" else None)
    if kind not in ("object", "with"):
        (item if anim is None else anim)["entry_start" if anim is None else "start"] = kind
    whose = lambda entry: plan[entry_key(*entry)][0]
    if kind == "object":
        rest = [entry for entry in order if not any(_same(entry, *one) for one in group)]
        mates = [n for n, entry in enumerate(rest) if whose(entry) == uid]
        spot = mates[-1] + 1 if mates else len(rest)
        order = rest[:spot] + group + rest[spot:]
    elif was == "object" and not (kind != "click" and at and whose(order[at - 1]) == whose(order[at])):
        # Back to the others: before everything that waits for an object.
        rest = [entry for entry in order if not any(_same(entry, *one) for one in group)]
        spot = next((n for n, entry in enumerate(rest) if whose(entry) is not None), len(rest))
        order = rest[:spot] + group + rest[spot:]
    _put_in_order(order)


def place_new(items, made):
    """New animations go after the others that come by themselves or on a click, and never among those that
    wait for an object: there they would wait for it too."""
    order, plan = timeline(items), _planned(items, code=False)[0]
    new = [entry for entry in order if any(_same(entry, *one) for one in made)]
    if any(plan[entry_key(*entry)][0] is not None and trigger_uid(*entry) is None for entry in new):
        rest = [entry for entry in order if not any(_same(entry, *one) for one in new)]
        spot = next((n for n, entry in enumerate(rest) if trigger_uid(*entry)), len(rest))
        order = rest[:spot] + new + rest[spot:]
    _put_in_order(order)


def hand_on(items, item, anim):
    """Before an animation is taken away: what came along with it when an object was clicked, still waits for that click."""
    order = timeline(items)
    at = next((n for n, entry in enumerate(order) if _same(entry, item, anim)), None)
    uid = trigger_uid(item, anim)
    if at is not None and uid and at + 1 < len(order) and timing(*order[at + 1])[0] in ("with", "after"):
        set_trigger(*order[at + 1], uid)


def entry_plan(items, chain_clicks=False, code=True, closed=frozenset()):
    """{id(item) (its entrance) or id(anim) (another animation): (step, start_ms, duration_ms)} and the
    length of each step in ms.

    With `chain_clicks` (the editor's preview) a click waits a short moment instead, so the whole
    sequence plays in one go. A part of code the show points at is ("code", id(item), number): a click each;
    `code=False` leaves them out. What waits for an object to be clicked is not in it (see trigger_plan)."""
    plan, totals = _planned(items, chain_clicks, code, closed)
    return {key: entry[1:] for key, entry in plan.items() if entry[0] is None}, totals[None]


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def normalise_order(items):
    """Give every animation its place as a plain 0, 1, 2 ... so it saves and exports clearly."""
    _put_in_order(timeline(items))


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
    _put_in_order(order)
    for number, item in enumerate(chosen):
        if number:
            item["entry_start"] = "with"
            item.pop("entry_trigger", None)
            item["entry_delay"] = gap
        else:
            item.pop("entry_delay", None)
