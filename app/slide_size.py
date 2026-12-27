"""Slide size: landscape 16:9 (960 x 540 canvas units), portrait 9:16 (540 x 960) or another shape.

A presentation has one size, like in PowerPoint. Each page carries it as "size": "portrait", or as
[width, height] in canvas units (absent means landscape), so every place that draws a page knows its
shape without more plumbing. The short side is always 540.
"""
LANDSCAPE = (960, 540)
PORTRAIT = (540, 960)
SHORT, LONGEST = 540, 3                    # the short side; how many times longer the other one may be
CHOICES = (("Landscape (16:9)", None), ("Standard (4:3)", [720, 540]), ("Portrait (9:16)", "portrait"), ("Square (1:1)", [540, 540]))


def size_value(wide, tall):
    """What a page carries for a shape of `wide` to `tall`, in any unit."""
    ratio = max(1 / LONGEST, min(LONGEST, float(wide) / float(tall)))
    size = (round(SHORT * ratio), SHORT) if ratio >= 1 else (SHORT, round(SHORT / ratio))
    return None if size == LANDSCAPE else "portrait" if size == PORTRAIT else list(size)


def put_size(page, value):
    """Gives a page a size (None: landscape). Its objects are not moved; see refit_items."""
    if value:
        page["size"] = value if value == "portrait" else list(value)
    else:
        page.pop("size", None)
    return page


def is_portrait(page_or_portrait):
    """Is the slide taller than wide?"""
    wide, tall = slide_size(page_or_portrait)
    return tall > wide


def slide_size(page):
    """(width, height) of a page, of a page's "size", or of True (portrait) and False (landscape)."""
    value = page.get("size") if isinstance(page, dict) else page
    if value is True or value == "portrait":
        return PORTRAIT
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(type(v) in (int, float) and SHORT <= v <= SHORT * LONGEST for v in value) \
            and min(value) == SHORT:
        return round(value[0]), round(value[1])
    return LANDSCAPE


def fit(size, width, height):
    """The largest (w, h) with the slide's shape that fits in width x height."""
    sw, sh = size
    scale = min(width / sw, height / sh)
    return max(1, round(sw * scale)), max(1, round(sh * scale))


def refit_items(items, old, new):
    """Move a page's objects from one slide size to the other: scaled down to fit, centred.

    A picture is never cut or squashed to fill the other shape: it stays whole, as wide as it was on the slide.
    A plain shape that is the whole slide's ground stays covering it. Each object remembers where it was, so
    turning the slide back gives every object it did not touch since its old place and size again."""
    (ow, oh), (nw, nh) = old, new
    if (ow, oh) == (nw, nh):
        return
    scale = min(nw / ow, nh / oh)
    dx, dy = (nw - ow * scale) / 2, (nh - oh * scale) / 2
    for item in items:
        box = [item.get("x", 0), item.get("y", 0), item.get("w", 0), item.get("h", 0), item.get("font")]
        back = item.pop("refit_from", None)
        if (isinstance(back, dict) and list(back.get("size", ())) == [nw, nh]
                and all(abs(a - b) < .01 for a, b in zip(back.get("then", ()), box[:4]))):
            item["x"], item["y"], item["w"], item["h"] = back["box"][:4]
            if back["box"][4] is not None:
                item["font"] = back["box"][4]
            continue
        if box[:4] == [0, 0, ow, oh] and item.get("type") not in ("image", "video"):
            item["x"], item["y"], item["w"], item["h"] = 0, 0, nw, nh
        else:
            item["x"] = box[0] * scale + dx
            item["y"] = box[1] * scale + dy
            item["w"] = box[2] * scale
            item["h"] = box[3] * scale
            if isinstance(item.get("font"), (int, float)):
                item["font"] = max(6, round(item["font"] * scale))
        item["refit_from"] = {"size": [ow, oh], "box": box, "then": [item["x"], item["y"], item["w"], item["h"]]}
