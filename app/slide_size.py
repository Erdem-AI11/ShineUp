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
    """Move a page's objects from one slide size to the other: scaled down to fit, centred.

    A picture that covers the whole slide stays covering it. Each object remembers where it was, so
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
        covers = box[:4] == [0, 0, ow, oh] or (item.get("type") in ("image", "video") and box[0] <= .5 and box[1] <= .5
                  and box[0] + box[2] >= ow - .5 and box[1] + box[3] >= oh - .5)
        if covers and item.get("type") in ("image", "video") and box[2] > 0 and box[3] > 0:
            # A picture keeps its shape: as large as it takes to cover the new slide, centred, the rest cut off.
            grow = max(nw / box[2], nh / box[3])
            item["w"], item["h"] = box[2] * grow, box[3] * grow
            item["x"], item["y"] = (nw - item["w"]) / 2, (nh - item["h"]) / 2
        elif covers:
            item["x"], item["y"], item["w"], item["h"] = 0, 0, nw, nh
        else:
            item["x"] = box[0] * scale + dx
            item["y"] = box[1] * scale + dy
            item["w"] = box[2] * scale
            item["h"] = box[3] * scale
            if isinstance(item.get("font"), (int, float)):
                item["font"] = max(6, round(item["font"] * scale))
        item["refit_from"] = {"size": [ow, oh], "box": box, "then": [item["x"], item["y"], item["w"], item["h"]]}
