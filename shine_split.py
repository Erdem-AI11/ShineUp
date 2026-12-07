"""A picture of a slide taken apart into layers.

Pages that are only a picture (a PDF of screenshots, a scanned handout) still have parts a person
can see: the page colour, flat boxes and cards, and what is drawn or written on them. This splits
such a picture by colour:

  * the colour that fills most of the page becomes the slide background,
  * every flat, box-shaped area of one colour (a card, a grey panel, a chart bar) becomes a shape,
    with its colour and rounded corners,
  * whatever sits on them (a title, a line of text, a diagram, a formula) becomes its own picture
    layer with a see-through background, so it can be moved, resized or deleted.

Text stays a picture of text: there is no reading of letters here."""
import base64
import hashlib
import io
from collections import Counter

from PIL import Image, ImageChops, ImageMath
from PySide6.QtGui import QColor

ANALYSIS = 512          # the picture is studied at this width; layers are cut from the full one
TOLERANCE = 4           # how far a pixel may stray from a flat area's colour (after averaging)
MIN_FLAT = .010         # share of the page a flat area needs before it can be a box
NOISE = 3               # specks smaller than this (analysis pixels) are JPEG noise


def _distance(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


def _blend(pixel, a, b):
    """Whether pixel is a mix of colours a and b (the soft, smoothed edge between them)."""
    span = [b[i] - a[i] for i in range(3)]
    length = sum(v * v for v in span)
    if length < 30:
        return False
    t = sum((pixel[i] - a[i]) * span[i] for i in range(3)) / length
    t = min(1.0, max(0.0, t))
    return max(abs(pixel[i] - (a[i] + span[i] * t)) for i in range(3)) <= 14


class Region:
    __slots__ = ("id", "count", "x0", "y0", "x1", "y1", "r", "g", "b", "seed")

    def __init__(self, rid, seed):
        self.id, self.count, self.seed = rid, 0, seed
        self.x0 = self.y0 = 10 ** 9
        self.x1 = self.y1 = -1
        self.r = self.g = self.b = 0

    @property
    def color(self):
        n = max(1, self.count)
        return (round(self.r / n), round(self.g / n), round(self.b / n))

    @property
    def box(self):
        return self.x0, self.y0, self.x1 + 1, self.y1 + 1


def _calm_pixels(image):
    """Indexes of pixels whose four neighbours match them (within 1): true samples of an area,
    not blends on its edge. Worked out on whole pictures at once, which is many times faster
    than pixel by pixel."""
    w, h = image.size
    spread = None
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        difference = ImageChops.difference(image, ImageChops.offset(image, dx, dy))
        red, green, blue = difference.split()
        step = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        spread = step if spread is None else ImageChops.lighter(spread, step)
    marks = spread.tobytes()
    calm = [i for i, value in enumerate(marks) if value <= 1]
    # The picture's own edge has no neighbours on one side: it counts as calm.
    edge = set(range(w)) | set(range((h - 1) * w, h * w)) | set(range(0, w * h, w)) | set(range(w - 1, w * h, w))
    return sorted(set(calm) | edge)


def _flat_regions(pixels, w, h, image=None):
    """Areas of one colour (4-connected, within TOLERANCE of where they started)."""
    labels = [-1] * (w * h)
    regions = []
    # Growing from a blend (white fading into grey) would join two areas into one, so calm
    # pixels seed first.
    if image is not None:
        order = _calm_pixels(image)
    else:
        def calm(index):
            y, x = divmod(index, w)
            if not (0 < x < w - 1 and 0 < y < h - 1):
                return True
            here = pixels[index]
            return all(_distance(here, pixels[n]) <= 1 for n in (index - 1, index + 1, index - w, index + w))
        order = [i for i in range(w * h) if calm(i)]
    order += range(w * h)
    for start in order:
        if labels[start] != -1:
            continue
        seed = pixels[start]
        region = Region(len(regions), seed)
        regions.append(region)
        rid = region.id
        labels[start] = rid
        stack = [start]
        sr, sg, sb = seed
        count = r = g = b = 0
        x0 = y0 = 10 ** 9
        x1 = y1 = -1
        while stack:
            index = stack.pop()
            y, x = divmod(index, w)
            pr, pg, pb = pixels[index]
            count += 1
            r += pr
            g += pg
            b += pb
            if x < x0:
                x0 = x
            if x > x1:
                x1 = x
            if y < y0:
                y0 = y
            if y > y1:
                y1 = y
            for nxt in (index - 1 if x else -1, index + 1 if x + 1 < w else -1, index - w, index + w):
                if 0 <= nxt < w * h and labels[nxt] == -1:
                    qr, qg, qb = pixels[nxt]
                    if abs(qr - sr) <= TOLERANCE and abs(qg - sg) <= TOLERANCE and abs(qb - sb) <= TOLERANCE:
                        labels[nxt] = rid
                        stack.append(nxt)
        region.count, region.r, region.g, region.b = count, r, g, b
        region.x0, region.y0, region.x1, region.y1 = x0, y0, x1, y1
    return labels, regions


def _framed(region, labels, w):
    """A box: its own colour runs along most of each side of its bounding box."""
    x0, y0, x1, y1 = region.x0, region.y0, region.x1, region.y1
    if x1 - x0 < 4 or y1 - y0 < 3:
        return False
    rid = region.id
    sides = []
    for line in ([y0 * w + x for x in range(x0, x1 + 1)], [y1 * w + x for x in range(x0, x1 + 1)],
                 [y * w + x0 for y in range(y0, y1 + 1)], [y * w + x1 for y in range(y0, y1 + 1)]):
        sides.append(sum(1 for index in line if labels[index] == rid) / len(line))
    area = (x1 - x0 + 1) * (y1 - y0 + 1)
    if min(sides) >= .72 and region.count >= area * .3:
        return True
    # A pill (a chart bar with round ends): its short sides are all curve, but it fills its box.
    return region.count >= area * .88 and min(sides[0], sides[1]) >= .6 and min(sides[2], sides[3]) >= .15


def _corner_radius(region, labels, w):
    """How far the corners are cut, as a share of the shorter side (0 – 0.5)."""
    x0, y0, x1, y1 = region.x0, region.y0, region.x1, region.y1
    steps = []
    for cx, cy, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        step = 0
        while step < min(x1 - x0, y1 - y0) // 2 and labels[(cy + dy * step) * w + cx + dx * step] != region.id:
            step += 1
        steps.append(step)
    steps.sort()
    radius = steps[1] * 3.4 if steps[1] else 0
    return max(0.0, min(.5, radius / max(1, min(x1 - x0, y1 - y0))))


def _components(ink, w, h):
    """Groups of touching ink pixels (8-connected): (count, x0, y0, x1, y1)."""
    seen = bytearray(w * h)
    out = []
    for start in range(w * h):
        if not ink[start] or seen[start]:
            continue
        seen[start] = 1
        stack = [start]
        count, x0, y0, x1, y1 = 0, w, h, -1, -1
        while stack:
            index = stack.pop()
            y, x = divmod(index, w)
            count += 1
            x0, x1 = min(x0, x), max(x1, x)
            y0, y1 = min(y0, y), max(y1, y)
            for dy in (-1, 0, 1):
                ny = y + dy
                if ny < 0 or ny >= h:
                    continue
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if 0 <= nx < w:
                        nxt = ny * w + nx
                        if ink[nxt] and not seen[nxt]:
                            seen[nxt] = 1
                            stack.append(nxt)
        out.append([count, x0, y0, x1 + 1, y1 + 1])
    return out


def _container(box, labels, flats, w, h):
    """The box or page colour a piece of ink sits on: the flat area just around it."""
    x0, y0, x1, y1 = box
    votes = Counter()
    for x in range(max(0, x0 - 2), min(w, x1 + 2)):
        for y in (y0 - 2, y1 + 1):
            if 0 <= y < h and labels[y * w + x] in flats:
                votes[labels[y * w + x]] += 1
    for y in range(max(0, y0 - 2), min(h, y1 + 2)):
        for x in (x0 - 2, x1 + 1):
            if 0 <= x < w and labels[y * w + x] in flats:
                votes[labels[y * w + x]] += 1
    return votes.most_common(1)[0][0] if votes else None


def _see_through(crop, color):
    """The crop with its backdrop colour taken out: alpha from how far each pixel is from the
    backdrop, colour un-mixed from it, so edges stay smooth over any new background."""
    backdrop = Image.new("RGB", crop.size, color)
    diff = ImageChops.difference(crop, backdrop).split()
    alphas = []
    for band, base in zip(diff, color):
        reach = max(base, 255 - base) or 255
        alphas.append(band.point(lambda v, reach=reach: min(255, v * 255 // reach)))
    alpha = ImageChops.lighter(ImageChops.lighter(alphas[0], alphas[1]), alphas[2])
    # JPEG ripples around flat colour are not ink.
    alpha = alpha.point(lambda v: 0 if v < 14 else min(255, int((v - 14) * 1.25)))
    bands = []
    for band, base in zip(crop.split(), color):
        bands.append(ImageMath.lambda_eval(
            lambda args, base=float(base): args["convert"](args["min"](args["max"](
                (args["float"](args["c"]) - base) * 255.0 / args["max"](args["float"](args["a"]), 1.0) + base,
                0.0), 255.0), "L"),
            c=band, a=alpha))
    out = Image.merge("RGBA", (*bands, alpha))
    return out


def _png(image):
    buffer = io.BytesIO()
    image.save(buffer, "PNG", optimize=False)
    return buffer.getvalue()


def split_picture(picture, place):
    """Layers of a picture placed at `place` (x, y, w, h in slide units).

    picture is a PIL image. Returns (background QColor, items)."""
    picture = picture.convert("RGB")
    full_w, full_h = picture.size
    w = min(ANALYSIS, full_w)
    # Tall pages (a book) are studied at the same number of pixels as a wide slide picture.
    w = max(64, min(w, int((ANALYSIS * ANALYSIS * .75 * full_w / max(1, full_h)) ** .5)))
    h = max(1, round(full_h * w / full_w))
    small = picture.resize((w, h), Image.Resampling.BOX)
    pixels = list(small.getdata())
    labels, regions = _flat_regions(pixels, w, h, small)
    page = w * h
    # The page colour is the one along the picture's edges (a big card in the middle is a box).
    edge = Counter(labels[i] for i in range(w))
    edge.update(labels[(h - 1) * w + i] for i in range(w))
    edge.update(labels[y * w] for y in range(h))
    edge.update(labels[y * w + w - 1] for y in range(h))
    background = regions[edge.most_common(1)[0][0]]
    if background.count < page * .05:
        background = max(regions, key=lambda r: r.count)
    boxes = [r for r in regions if r is not background and r.count >= page * MIN_FLAT and _framed(r, labels, w)]
    flats = {background.id: background, **{r.id: r for r in boxes}}
    ink = bytearray(page)
    for index, label in enumerate(labels):
        if label not in flats:
            ink[index] = 1
    # The soft edge (border, shadow) around a box belongs to the box, not to what sits on it:
    # pale, colourless pixels hugging a box's sides stop being ink, so content stays apart from it.
    for region in boxes:
        x0, y0, x1, y1 = region.box
        inside = region.color
        band = []
        for x in range(max(0, x0 - 3), min(w, x1 + 3)):
            for y in list(range(max(0, y0 - 3), min(h, y0 + 2))) + list(range(max(0, y1 - 2), min(h, y1 + 3))):
                band.append(y * w + x)
        for y in range(max(0, y0 - 3), min(h, y1 + 3)):
            for x in list(range(max(0, x0 - 3), min(w, x0 + 2))) + list(range(max(0, x1 - 2), min(w, x1 + 3))):
                band.append(y * w + x)
        around = Counter(labels[index] for index in band if labels[index] in flats and labels[index] != region.id)
        outside = flats[around.most_common(1)[0][0]].color if around else None
        for index in band:
            if ink[index]:
                r, g, b = pixels[index]
                if max(r, g, b) - min(r, g, b) < 18 and _distance(pixels[index], inside) < 48:
                    ink[index] = 0
                elif outside is not None and _blend(pixels[index], inside, outside):
                    ink[index] = 0
    sx, sy = full_w / w, full_h / h
    px, py, pw, ph = place

    def slide(x, y):
        return px + x / w * pw, py + y / h * ph

    items = []
    outlines = {}
    pieces = []
    for count, x0, y0, x1, y1 in _components(ink, w, h):
        holder = _container((x0, y0, x1, y1), labels, flats, w, h)
        # A thin ring hugging a box is that box's border.
        for region in boxes:
            bx0, by0, bx1, by1 = region.box
            if (abs(x0 - bx0) <= 3 and abs(y0 - by0) <= 3 and abs(x1 - bx1) <= 3 and abs(y1 - by1) <= 3
                    and count < 2.5 * ((bx1 - bx0) + (by1 - by0)) * 2):
                outlines[region.id] = (x0, y0, x1, y1)
                break
        else:
            if count < NOISE:
                continue
            pieces.append([x0, y0, x1, y1, holder, count])
    # Pieces close together on the same box are one layer (a word, a line, a diagram).
    gap_x, gap_y = max(5, w * .014), max(3, w * .007)
    parent = list(range(len(pieces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    order = sorted(range(len(pieces)), key=lambda i: pieces[i][0])
    for position, i in enumerate(order):
        a = pieces[i]
        for j in order[position + 1:]:
            b = pieces[j]
            if b[0] > a[2] + gap_x:
                break
            if a[4] == b[4] and b[1] <= a[3] + gap_y and a[1] <= b[3] + gap_y:
                parent[find(i)] = find(j)
    groups = {}
    for index, piece in enumerate(pieces):
        groups.setdefault(find(index), []).append(piece)
    # Boxes, biggest first so smaller ones sit on top of them.
    for region in sorted(boxes, key=lambda r: -r.count):
        x0, y0, x1, y1 = region.box
        left, top = slide(x0, y0)
        right, bottom = slide(x1, y1)
        item = {"type": "shape", "shape": "rectangle", "x": left, "y": top, "w": right - left, "h": bottom - top,
                "color": QColor(*region.color), "opacity": 100, "font": 36, "pdf_layer": "box"}
        radius = _corner_radius(region, labels, w)
        if radius > .01:
            item["radius"] = round(radius, 4)
        items.append(item)
    depth = {region.id: number + 1 for number, region in enumerate(sorted(boxes, key=lambda r: -r.count))}
    layers = []
    for members in groups.values():
        if sum(m[5] for m in members) < NOISE * 2 and len(members) == 1:
            continue
        x0 = min(m[0] for m in members)
        y0 = min(m[1] for m in members)
        x1 = max(m[2] for m in members)
        y1 = max(m[3] for m in members)
        holder = Counter(m[4] for m in members).most_common(1)[0][0]
        color = flats[holder].color if holder in flats else background.color
        # Cut from the full picture, a little wider than the analysis box so no edge is lost.
        fx0, fy0 = max(0, int((x0 - 1) * sx)), max(0, int((y0 - 1) * sy))
        fx1, fy1 = min(full_w, int((x1 + 1) * sx + .999)), min(full_h, int((y1 + 1) * sy + .999))
        if fx1 - fx0 < 2 or fy1 - fy0 < 2:
            continue
        cut = _see_through(picture.crop((fx0, fy0, fx1, fy1)), color)
        if cut.getchannel("A").getbbox() is None:
            continue
        data = _png(cut)
        left, top = px + fx0 / full_w * pw, py + fy0 / full_h * ph
        right, bottom = px + fx1 / full_w * pw, py + fy1 / full_h * ph
        layers.append((depth.get(holder, 0), y0, x0, {
            "type": "image", "path": "embedded-" + hashlib.sha256(data).hexdigest(),
            "poster": base64.b64encode(data).decode("ascii"), "x": left, "y": top,
            "w": right - left, "h": bottom - top, "opacity": 100, "font": 36, "color": QColor("white"),
            "pdf_layer": "piece"}))
    for region_id, ring in outlines.items():
        for item, region in zip(items, sorted(boxes, key=lambda r: -r.count)):
            if region.id == region_id:
                x0, y0, x1, y1 = ring
                ring_pixels = [pixels[y * w + x] for y in (y0, y1 - 1) for x in range(x0, x1)]
                darkest = min(ring_pixels, key=sum) if ring_pixels else (0, 0, 0)
                item["outline_width"] = round(max(.6, pw / w * .8), 2)
                item["outline_color"] = QColor(*darkest).name()
    layers.sort(key=lambda layer: (layer[0], layer[1], layer[2]))
    items += [layer[3] for layer in layers]
    return QColor(*background.color), items


def image_from_bytes(data):
    return Image.open(io.BytesIO(data))
