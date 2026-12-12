"""Slides that move on by themselves, a show that starts again at the end, and kiosk mode.

A slide's own time is page["advance_after"] (seconds; 0 or missing = on click). The presentation's
choices ride on the first slide as page["deck_show"] = {"loop", "kiosk", "seconds"}:
  loop     - after the last slide the show starts again from the first, until Esc
  kiosk    - loop, every slide without its own time stays `seconds`, and clicks and keys do not
             turn pages (links still work; Esc ends the show)
"""

DECK_KEY = "deck_show"
DEFAULTS = {"loop": False, "kiosk": False, "seconds": 10}
LONGEST = 3600


def show_options(pages):
    found = next((page[DECK_KEY] for page in pages or [] if isinstance(page.get(DECK_KEY), dict)), {})
    options = {**DEFAULTS, **found}
    options["seconds"] = max(1, min(LONGEST, int(options.get("seconds") or DEFAULTS["seconds"])))
    if options["kiosk"]:
        options["loop"] = True
    return options


def keep_options_first(pages):
    """The presentation's show choices ride on the first slide, wherever slides were moved."""
    found = None
    for page in pages:
        options = page.pop(DECK_KEY, None)
        found = found or options
    if found and pages:
        pages[0][DECK_KEY] = found
    return found


def set_options(pages, options):
    keep_options_first(pages)
    if pages:
        pages[0][DECK_KEY] = {key: options[key] for key in DEFAULTS}


def advance_seconds(page, options):
    """How long a slide stays before the show moves on by itself; 0 = until a click."""
    try:
        own = float(page.get("advance_after") or 0)
    except (TypeError, ValueError):
        own = 0
    if own > 0:
        return min(LONGEST, own)
    return options["seconds"] if options.get("kiosk") else 0
