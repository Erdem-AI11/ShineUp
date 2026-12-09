"""Slide size: landscape 16:9 (960 x 540 canvas units) or portrait 9:16 (540 x 960).

A presentation is one or the other, like in PowerPoint. Each page carries it as "size": "portrait"
(absent means landscape), so every place that draws a page knows its shape without more plumbing.
"""
LANDSCAPE = (960, 540)
PORTRAIT = (540, 960)


def is_portrait(page_or_portrait):
    if isinstance(page_or_portrait, dict):
        return page_or_portrait.get("size") == "portrait"
    return bool(page_or_portrait)


def slide_size(page_or_portrait):
    return PORTRAIT if is_portrait(page_or_portrait) else LANDSCAPE


def fit(size, width, height):
    """The largest (w, h) with the slide's shape that fits in width x height."""
    sw, sh = size
    scale = min(width / sw, height / sh)
    return max(1, round(sw * scale)), max(1, round(sh * scale))


def refit_items(items, old, new):
    """Move a page's objects from one slide size to the other: scaled down to fit, centred."""
    (ow, oh), (nw, nh) = old, new
    if (ow, oh) == (nw, nh):
        return
    scale = min(nw / ow, nh / oh)
    dx, dy = (nw - ow * scale) / 2, (nh - oh * scale) / 2
    for item in items:
        full = item.get("x") == 0 and item.get("y") == 0 and item.get("w") == ow and item.get("h") == oh
        if full:
            # A full-slide picture or video stays full slide.
            item["w"], item["h"] = nw, nh
            continue
        item["x"] = item.get("x", 0) * scale + dx
        item["y"] = item.get("y", 0) * scale + dy
        item["w"] = item.get("w", 0) * scale
        item["h"] = item.get("h", 0) * scale
        if isinstance(item.get("font"), (int, float)):
            item["font"] = max(6, round(item["font"] * scale))
