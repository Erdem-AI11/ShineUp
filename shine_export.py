"""Write Shine Up editor pages to a PowerPoint (.pptx) file.

Google Slides opens .pptx files directly, so the same file serves both.
The editor canvas is 960x540 units and the slide is 960x540 pt, so one
canvas unit maps to one point (12700 EMU) and font pixel sizes map to points.
"""
import base64
import io
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage

from app.shape_forms import MORE, PLACES
from app.video_links import address, valid

EMU = 12700  # one canvas unit
NATIVE_SHAPES = {"rectangle": "RECTANGLE", "square": "RECTANGLE", "ellipse": "OVAL", "circle": "OVAL",
                 "triangle": "ISOSCELES_TRIANGLE", "arrow": "RIGHT_ARROW", "star": "STAR_5_POINT",
                 # Same outline as PowerPoint draws them (corner cuts sized by the shorter side).
                 "right triangle": "RIGHT_TRIANGLE", "diamond": "DIAMOND", "parallelogram": "PARALLELOGRAM",
                 "trapezoid": "TRAPEZOID", "pentagon": "REGULAR_PENTAGON", "hexagon": "HEXAGON",
                 "octagon": "OCTAGON", "chevron": "CHEVRON", "plus": "CROSS", "ring": "DONUT",
                 "pie": "PIE", "left arrow": "LEFT_ARROW", "up arrow": "UP_ARROW", "down arrow": "DOWN_ARROW",
                 "two-way arrow": "LEFT_RIGHT_ARROW", "bent arrow": "BENT_ARROW", "u-turn arrow": "U_TURN_ARROW",
                 "minus": "MATH_MINUS", "multiply": "MATH_MULTIPLY", "divide": "MATH_DIVIDE", "equals": "MATH_EQUAL",
                 "not equal": "MATH_NOT_EQUAL", "cube": "CUBE", "cylinder": "CAN", "twelve-pointed star": "STAR_12_POINT",
                 "thought bubble": "CLOUD_CALLOUT", "sun": "SUN", "smiley": "SMILEY_FACE", "ribbon": "UP_RIBBON", "wave": "WAVE",
                 "no symbol": "NO_SYMBOL", "note": "FOLDED_CORNER"}
NATIVE_SHAPES.update({name: made[2] for name, made in MORE.items() if made[3]})
# What differs from the measures PowerPoint starts these with.
NATIVE_ADJUSTMENTS = {"thought bubble": (-.4, .75), "ribbon": (.2, .6), "note": (.24,), "star": (.22, 1.05146, 1.10557)}      # all of a shape's measures: PowerPoint calls a file with only some of them damaged
DRAWN_OTHERWISE = {"chord", "arch", "square speech bubble", "round speech bubble"}      # PowerPoint's of that name look different
PPTX_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp"}
VIDEO_SUFFIXES = {".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi", ".wmv", ".gif"}


def _emu(value):
    return int(round(float(value) * EMU))


def _rgb(color):
    from pptx.dml.color import RGBColor
    color = QColor(color)
    return RGBColor(color.red(), color.green(), color.blue())


def _png_bytes(image):
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise OSError("PNG")
    return bytes(buffer.data())


def _image_stream(item):
    """Bytes of a plain image item in a format PowerPoint accepts, or None."""
    path = Path(item.get("path", ""))
    if item.get("fit_video") or path.suffix.lower() in VIDEO_SUFFIXES:
        poster = item.get("poster")
        return base64.b64decode(poster) if poster else None
    if item.get("poster"):
        return base64.b64decode(item["poster"])
    if not path.is_file():
        return None
    if path.suffix.lower() in PPTX_IMAGE_SUFFIXES:
        return path.read_bytes()
    image = QImage(str(path))
    return None if image.isNull() else _png_bytes(image)


A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


def _alpha(color_parent, opacity):
    """Give the colour inside `color_parent` (a fill or line) a see-through amount, 0..1."""
    from lxml import etree
    for colour in color_parent.iter(f"{{{A_NS}}}srgbClr"):
        for old in colour.findall(f"{{{A_NS}}}alpha"):
            colour.remove(old)
        etree.SubElement(colour, f"{{{A_NS}}}alpha", val=str(int(round(max(0.0, min(1.0, opacity)) * 100000))))


def _glass_fill(shape, item):
    """PowerPoint has no blur behind a shape: a glass card becomes a see-through tinted box with
    a light hairline edge (and its shadow, written by _shape_shadow)."""
    from app.backgrounds import glass_settings
    settings = glass_settings(item)
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(item.get("color", "#FFFFFF"))
    _alpha(shape._element.spPr.find(f"{{{A_NS}}}solidFill"), 0.14 + settings["glass_tint"] / 100 * 0.8)
    if not float(item.get("outline_width", 0) or 0) and settings["glass_edge"]:
        shape.line.color.rgb = _rgb("#FFFFFF")
        shape.line.width = _emu(1)
        _alpha(shape._element.spPr.find(f"{{{A_NS}}}ln"), 0.25 + settings["glass_edge"] / 200)
        return True
    return False


def _gradient_stops(grad, colors):
    """Replace a gradient's stops with evenly spread `colors`."""
    from lxml import etree
    stops = grad.find(f"{{{A_NS}}}gsLst")
    for old in list(stops):
        stops.remove(old)
    for number, color in enumerate(colors):
        stop = etree.SubElement(stops, f"{{{A_NS}}}gs", pos=str(round(number / max(1, len(colors) - 1) * 100000)))
        etree.SubElement(stop, f"{{{A_NS}}}srgbClr", val=QColor(color).name()[1:].upper())


def _slide_background(slide, page, slide_w, slide_h, add_picture):
    """The slide's colour or blend as PowerPoint's own background fill; its pattern and lights,
    which PowerPoint cannot draw, as one see-through picture laid over it."""
    from lxml import etree
    from app.backgrounds import base_color, clean_style, paint_glows, paint_pattern
    style = clean_style(page.get("background_style"))
    fill = slide.background.fill
    if style and style.get("colors"):
        fill.gradient()
        grad = slide._element.cSld.bg.find(f".//{{{A_NS}}}gradFill")
        _gradient_stops(grad, style["colors"])
        for old in grad.findall(f"{{{A_NS}}}lin") + grad.findall(f"{{{A_NS}}}path"):
            grad.remove(old)
        if style["kind"] == "radial":
            path = etree.SubElement(grad, f"{{{A_NS}}}path", path="circle")
            etree.SubElement(path, f"{{{A_NS}}}fillToRect", l="50000", t="50000", r="50000", b="50000")
        else:
            etree.SubElement(grad, f"{{{A_NS}}}lin", ang=str(int(round(style.get("angle", 90) % 360 * 60000))),
                             scaled="0")
    else:
        fill.solid()
        fill.fore_color.rgb = _rgb(page.get("background", "#ffffff"))
    if page.get("background_image"):
        add_picture(slide, base64.b64decode(page["background_image"]), 0, 0, slide_w, slide_h)
    if style and (style.get("glows") or style.get("pattern")):
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QPainter
        scale = 2
        image = QImage(slide_w * scale, slide_h * scale, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(scale, scale)
        paper = QRectF(0, 0, slide_w, slide_h)
        paint_glows(painter, paper, style)
        paint_pattern(painter, paper, style, base_color(style, page.get("background", "#ffffff")))
        painter.end()
        add_picture(slide, _png_bytes(image), 0, 0, slide_w, slide_h)


# Shine Up entrances as PowerPoint presets: see app/animations.py (preset_of).
# What each one moves, besides showing the object: (attribute, from, to) for PowerPoint's p:anim.
_SIDE_FROM = {"bottom": ("ppt_y", "1+#ppt_h/2"), "top": ("ppt_y", "0-#ppt_h/2"),
              "left": ("ppt_x", "0-#ppt_w/2"), "right": ("ppt_x", "1+#ppt_w/2")}
_FADES = {"fade", "rise", "grow", "grow_turn", "swivel", "expand", "rise_up", "bounce", "pop", "elastic",
          "drop", "glitch", "neon", "typewriter", "slide"}


def _entrance_moves(item):
    from app.animations import direction
    effect, side = item.get("entry_effect"), direction(item) or ""
    if effect == "rise":
        return [("ppt_y", "#ppt_y+0.05" if side != "down" else "#ppt_y-0.05", "#ppt_y")]
    if effect == "slide":
        return [("ppt_x", "#ppt_x-0.067", "#ppt_x")]
    if effect == "fly":
        return [(_SIDE_FROM[part][0], _SIDE_FROM[part][1], "#" + _SIDE_FROM[part][0]) for part in side.split("-")]
    if effect == "peek":
        attribute = "ppt_y" if side in ("bottom", "top") else "ppt_x"
        size = "#ppt_h" if attribute == "ppt_y" else "#ppt_w"
        sign = "+" if side in ("bottom", "right") else "-"
        return [(attribute, f"#{attribute}{sign}{size}", f"#{attribute}")]
    if effect in ("grow", "pop", "elastic"):
        start = "0.76" if effect == "grow" else "0.5"
        return [("ppt_w", f"#ppt_w*{start}", "#ppt_w"), ("ppt_h", f"#ppt_h*{start}", "#ppt_h")]
    if effect in ("basic_zoom", "grow_turn"):
        return [("ppt_w", "0", "#ppt_w"), ("ppt_h", "0", "#ppt_h")]
    if effect in ("swivel", "expand") or effect == "stretch" and side == "across":
        return [("ppt_w", "0" if effect != "expand" else "#ppt_w*0.7", "#ppt_w")]
    if effect == "stretch":
        return [("ppt_h" if side in ("bottom", "top") else "ppt_w", "0",
                 "#ppt_h" if side in ("bottom", "top") else "#ppt_w")]
    if effect in ("bounce", "drop"):
        return [("ppt_y", "#ppt_y-0.25" if effect == "bounce" else "#ppt_y-0.1", "#ppt_y")]
    if effect == "rise_up":
        return [("ppt_y", "1+#ppt_h/2", "#ppt_y")]
    return []


def _other_animation(parts, anim, item, spid, duration, wipe, behaviour, motion, slide_w, slide_h):
    """An emphasis, exit or motion path's behaviours in PowerPoint's own terms."""
    from lxml import etree
    from pptx.oxml.ns import qn
    from app.animations import (_EXIT_MIRROR, colour_of, emphasis_state, option, path_points, _mix, _grey)
    kind, effect, value = anim["class"], anim.get("effect"), option(anim)

    def named(element, *attributes):
        names = etree.SubElement(element, qn("p:attrNameLst"))
        for attribute in attributes:
            etree.SubElement(names, qn("p:attrName")).text = attribute

    def set_value(attribute, val, delay=0, length=1):
        element = etree.SubElement(parts, qn("p:set"))
        named(behaviour(element, spid, length, delay), attribute)
        etree.SubElement(etree.SubElement(element, qn("p:to")), qn("p:strVal"), val=val)
        return element

    def back_again(element):            # plays forwards then back, as a pulse does
        node = element.find(qn("p:cBhvr")).find(qn("p:cTn"))
        node.set("dur", str(max(1, duration // 2)))
        node.set("autoRev", "1")

    if kind == "exit":
        if effect != "disappear":
            probe = {"entry_effect": _EXIT_MIRROR.get(effect, effect)}
            if value:
                probe["entry_direction"] = value
            if wipe or probe["entry_effect"] in _FADES or effect in ("glitch", "neon", "drop"):
                hide = etree.SubElement(parts, qn("p:animEffect"), transition="out", filter=wipe or "fade")
                behaviour(hide, spid, duration)
            for attribute, start_value, end_value in _entrance_moves(probe):
                motion(parts, spid, duration, attribute, end_value, start_value)
        set_value("style.visibility", "hidden", max(0, duration - 1) if effect != "disappear" else 0)
        return
    if kind == "path":
        points = path_points(anim, _Paper(slide_w, slide_h))
        path = "M 0 0 " + " ".join(f"L {x / slide_w:.4f} {y / slide_h:.4f}" for x, y in points[1:]) + " E"
        element = etree.SubElement(parts, qn("p:animMotion"), origin="layout", path=path,
                                   pathEditMode="relative", ptsTypes="")
        named(behaviour(element, spid, duration), "ppt_x", "ppt_y")
        return
    # Emphasis.
    if effect in ("spin", "teeter", "wave", "shake"):
        degrees = {"spin": emphasis_state(anim, 1.0).get("turn", 360)}.get(effect, 4)
        element = etree.SubElement(parts, qn("p:animRot"), by=str(round(degrees * 60000)))
        named(behaviour(element, spid, duration), "r")
        if effect != "spin":
            back_again(element)
    elif effect in ("grow_shrink", "pulse", "heartbeat", "jello"):
        percent = int(value) if effect in ("grow_shrink", "pulse") else 115
        element = etree.SubElement(parts, qn("p:animScale"))
        behaviour(element, spid, duration)
        etree.SubElement(element, qn("p:by"), x=str(percent * 1000), y=str(percent * 1000))
        if effect != "grow_shrink":
            back_again(element)
    elif effect == "transparency":
        element = etree.SubElement(parts, qn("p:animEffect"), transition="none", filter="image",
                                   prLst=f"opacity: {1 - int(value) / 100:.2f}")
        behaviour(element, spid, duration)
    elif effect in ("underline",):
        set_value("style.textDecorationUnderline", "true")
    elif effect in ("bold_flash", "bold_reveal"):
        element = set_value("style.fontWeight", "bold", 0, duration)
        if effect == "bold_flash":
            back_again(element)
    else:
        base = item.get("color") if isinstance(item.get("color"), str) and item["color"].startswith("#") else "#808080"
        target = {"darken": _mix(base, "#000000", .45), "lighten": _mix(base, "#ffffff", .5),
                  "desaturate": _grey(base, 1)}.get(effect) or colour_of(anim) or "#ffd23f"
        attribute = {"line_color": "stroke.color", "font_color": "style.color", "brush_color": "stroke.color"}.get(
            effect, "style.color" if item.get("type", "text") == "text" else "fillcolor")
        element = etree.SubElement(parts, qn("p:animClr"), clrSpc="rgb", dir="cw")
        named(behaviour(element, spid, duration), attribute)
        to = etree.SubElement(element, qn("p:to"))
        etree.SubElement(to, qn("a:srgbClr"), val=target.lstrip("#")[-6:].upper())
        if effect in ("color_pulse", "glow"):
            back_again(element)


class _Paper:
    """The slide's size where app.animations wants a QRectF (the export needs no Qt widgets)."""
    def __init__(self, w, h):
        self._w, self._h = float(w), float(h)

    def width(self):
        return self._w

    def height(self):
        return self._h


def _set_entrances(slide, pages_items, shape_ids, slide_w=960, slide_h=540):
    """The slide's animations (entrances, emphasis, exits, motion paths) as PowerPoint's timeline: one
    group per click (the first plays as the slide starts), each at its own start time within its group."""
    from lxml import etree
    from pptx.oxml.ns import qn
    from app.entrances import by_uid, entry_key, entry_plan, timeline, trigger_plan
    sequence = [(item, anim) for item, anim in timeline(pages_items) if id(item) in shape_ids]
    if not sequence:
        return
    here = by_uid(pages_items)
    closed = frozenset(uid for uid, item in here.items() if id(item) not in shape_ids)     # not in the file: nobody can click it
    plan, _ = entry_plan(pages_items, code=False, closed=closed)
    waiting, _ = trigger_plan(pages_items, code=False, closed=closed)
    counter = iter(range(1, 100000))

    def ctn(parent, **attributes):
        return etree.SubElement(parent, qn("p:cTn"), id=str(next(counter)), **attributes)

    def cond(parent, delay):
        conditions = etree.SubElement(parent, qn("p:stCondLst"))
        return etree.SubElement(conditions, qn("p:cond"), delay=str(delay))

    def behaviour(parent, spid, duration, delay=None):
        cbhvr = etree.SubElement(parent, qn("p:cBhvr"))
        node = ctn(cbhvr, dur=str(duration), fill="hold")
        if delay is not None:
            cond(node, delay)
        target = etree.SubElement(cbhvr, qn("p:tgtEl"))
        etree.SubElement(target, qn("p:spTgt"), spid=str(spid))
        return cbhvr

    def motion(parent, spid, duration, attribute, start, end):
        anim = etree.SubElement(parent, qn("p:anim"), calcmode="lin", valueType="num")
        cbhvr = behaviour(anim, spid, duration)
        cbhvr.find(qn("p:cTn")).set("fill", "hold")
        names = etree.SubElement(cbhvr, qn("p:attrNameLst"))
        etree.SubElement(names, qn("p:attrName")).text = attribute
        values = etree.SubElement(anim, qn("p:tavLst"))
        for time, value in (("0", start), ("100000", end)):
            tav = etree.SubElement(values, qn("p:tav"), tm=time)
            etree.SubElement(etree.SubElement(tav, qn("p:val")), qn("p:strVal"), val=value)

    timing = etree.Element(qn("p:timing"))
    root = ctn(etree.SubElement(etree.SubElement(timing, qn("p:tnLst")), qn("p:par")),
               dur="indefinite", restart="never", nodeType="tmRoot")
    everything = etree.SubElement(root, qn("p:childTnLst"))

    def write_step(groups, step, items, main=None):
        """One click's animations; with `main` in the slide's own sequence, whose step 0 begins with the slide."""
        outer = ctn(etree.SubElement(groups, qn("p:par")), fill="hold")
        conditions = etree.SubElement(outer, qn("p:stCondLst"))
        etree.SubElement(conditions, qn("p:cond"), delay="indefinite" if main is not None or step else "0")
        if main is not None and step == 0:
            begin = etree.SubElement(conditions, qn("p:cond"), evt="onBegin", delay="0")
            etree.SubElement(begin, qn("p:tn"), val=main.get("id"))
        inner = ctn(etree.SubElement(etree.SubElement(outer, qn("p:childTnLst")), qn("p:par")), fill="hold")
        cond(inner, 0)
        effects = etree.SubElement(inner, qn("p:childTnLst"))
        for number, (item, anim) in enumerate(items):
            start, duration = (plan.get(entry_key(item, anim)) or waiting[entry_key(item, anim)][1:])[1:]
            spid = shape_ids[id(item)]
            kind = "clickEffect" if number == 0 and (step > 0 or main is None) else "withEffect"
            if anim is None:
                from app.animations import preset_of
                preset, subtype, wipe = preset_of(item)
                group_class = "entr"
            else:
                from app.animations import anim_preset
                preset, subtype, wipe = anim_preset(anim)
                group_class = anim["class"]
            node = ctn(etree.SubElement(effects, qn("p:par")), presetID=preset, presetClass=group_class,
                       presetSubtype=subtype, fill="hold", nodeType=kind)
            cond(node, start)
            parts = etree.SubElement(node, qn("p:childTnLst"))
            if anim is None:
                show = etree.SubElement(parts, qn("p:set"))
                cbhvr = behaviour(show, spid, 1, 0)
                names = etree.SubElement(cbhvr, qn("p:attrNameLst"))
                etree.SubElement(names, qn("p:attrName")).text = "style.visibility"
                etree.SubElement(etree.SubElement(show, qn("p:to")), qn("p:strVal"), val="visible")
                effect = item.get("entry_effect")
                if wipe or effect in _FADES:
                    reveal = etree.SubElement(parts, qn("p:animEffect"), transition="in", filter=wipe or "fade")
                    behaviour(reveal, spid, duration)
                for attribute, start_value, end_value in _entrance_moves(item):
                    motion(parts, spid, duration, attribute, start_value, end_value)
            else:
                _other_animation(parts, anim, item, spid, duration, wipe, behaviour, motion, slide_w, slide_h)

    def condition(parent, event):
        one = etree.SubElement(parent, qn("p:cond"), evt=event, delay="0")
        return etree.SubElement(one, qn("p:tgtEl"))

    steps, clicked = {}, {}
    for item, anim in sequence:
        key = entry_key(item, anim)
        if key in plan:
            steps.setdefault(plan[key][0], []).append((item, anim))
        else:
            clicked.setdefault(waiting[key][0], {}).setdefault(waiting[key][1], []).append((item, anim))
    if steps:
        seq = etree.SubElement(everything, qn("p:seq"), concurrent="1", nextAc="seek")
        main = ctn(seq, dur="indefinite", nodeType="mainSeq")
        groups = etree.SubElement(main, qn("p:childTnLst"))
        for step, items in sorted(steps.items()):
            write_step(groups, step, items, main)
        etree.SubElement(condition(etree.SubElement(seq, qn("p:prevCondLst")), "onPrev"), qn("p:sldTgt"))
        etree.SubElement(condition(etree.SubElement(seq, qn("p:nextCondLst")), "onNext"), qn("p:sldTgt"))
    for uid, steps in clicked.items():              # a sequence for each object that is clicked
        target = {"spid": str(shape_ids[id(here[uid])])}
        seq = etree.SubElement(everything, qn("p:seq"), concurrent="1", nextAc="seek")
        own = ctn(seq, restart="whenNotActive", fill="hold", evtFilter="cancelBubble", nodeType="interactiveSeq")
        etree.SubElement(condition(etree.SubElement(own, qn("p:stCondLst")), "onClick"), qn("p:spTgt"), **target)
        ending = etree.SubElement(own, qn("p:endSync"), evt="end", delay="0")
        etree.SubElement(ending, qn("p:rtn"), val="all")
        groups = etree.SubElement(own, qn("p:childTnLst"))
        for step, items in sorted(steps.items()):
            write_step(groups, step, items)
        etree.SubElement(condition(etree.SubElement(seq, qn("p:nextCondLst")), "onClick"), qn("p:spTgt"), **target)
    element = slide._element
    for video in list(element.iter(qn("p:video"))):          # what plays the videos goes along
        for node in video.iter(qn("p:cTn")):
            node.set("id", str(next(counter)))
        everything.append(video)
    for old in element.findall(qn("p:timing")):
        element.remove(old)
    # PowerPoint expects the timeline after the transition (or the colour map) and before extLst.
    anchor = element.find(qn("p:transition"))
    if anchor is None:
        anchor = element.find(qn("p:clrMapOvr"))
    if anchor is None:
        anchor = element.find(qn("p:cSld"))
    anchor.addnext(timing)


def _shape_fill(shape, item):
    """Solid fill, or a two-colour linear / radial gradient."""
    from lxml import etree
    style = item.get("fill_style", "solid")
    if style not in ("linear", "radial") or not item.get("fill2"):
        shape.fill.solid()
        shape.fill.fore_color.rgb = _rgb(item.get("color", "#9A9EA6"))
        return
    fill = shape.fill
    fill.gradient()
    stops = fill.gradient_stops
    stops[0].position, stops[-1].position = 0.0, 1.0
    stops[0].color.rgb = _rgb(item.get("color", "#9A9EA6"))
    stops[-1].color.rgb = _rgb(item["fill2"])
    grad = shape._element.spPr.find(f"{{{A_NS}}}gradFill")
    for old in grad.findall(f"{{{A_NS}}}lin") + grad.findall(f"{{{A_NS}}}path"):
        grad.remove(old)
    if style == "radial":
        path = etree.SubElement(grad, f"{{{A_NS}}}path", path="circle")
        etree.SubElement(path, f"{{{A_NS}}}fillToRect", l="50000", t="50000", r="50000", b="50000")
    else:
        # Both measure clockwise from left-to-right, PowerPoint in 60000ths of a degree.
        angle = int(round(float(item.get("gradient_angle", 90)) % 360 * 60000))
        etree.SubElement(grad, f"{{{A_NS}}}lin", ang=str(angle), scaled="0")


def _shape_shadow(shape, item):
    """Shadow and Float become PowerPoint outer shadows, Halo a glow."""
    from lxml import etree
    from app.graphics import lift_shadow, shape_effect
    fx = shape_effect(item)
    if fx is None or fx["kind"] not in ("shadow", "lift", "glow"):
        return
    effects = shape._element.spPr.find(f"{{{A_NS}}}effectLst")
    if effects is None:
        effects = etree.SubElement(shape._element.spPr, f"{{{A_NS}}}effectLst")
    if fx["kind"] == "glow":
        color = QColor(fx.get("color") or QColor(item.get("color", "#9A9EA6")).name())
        effect = etree.SubElement(effects, f"{{{A_NS}}}glow", rad=str(_emu(float(fx["size"]))))
    else:
        shadow = lift_shadow(fx["intensity"]) if fx["kind"] == "lift" else fx
        color = QColor(shadow.get("color") or "#000000")
        effect = etree.SubElement(effects, f"{{{A_NS}}}outerShdw", blurRad=str(_emu(float(shadow["blur"]))),
                                  dist=str(_emu(float(shadow["distance"]))),
                                  dir=str(int(round(float(shadow["angle"]) % 360 * 60000))),
                                  algn="ctr", rotWithShape="0")
    tint = etree.SubElement(effect, f"{{{A_NS}}}srgbClr", val=color.name()[1:].upper())
    strength = float(fx["opacity"]) if fx["kind"] != "lift" else lift_shadow(fx["intensity"])["opacity"]
    etree.SubElement(tint, f"{{{A_NS}}}alpha", val=str(int(strength * color.alphaF() * 1000)))


def _native_shape(item):
    """PowerPoint's name for the shape, or None where only the drawing itself gives the same look."""
    kind = item.get("shape")
    if kind == "multiply" and abs(item["w"] / max(1, item["h"]) - 1) > .03:
        return None
    if kind in DRAWN_OTHERWISE:
        return None
    if kind == "not equal" and item["w"] < .62 * item["h"]:
        return None
    if (kind == "thought bubble" or kind in PLACES) and (item.get("rotation") or item.get("flip_h") or item.get("flip_v")):
        return None
    return NATIVE_SHAPES.get(kind)


def _set_measures(shape, values):
    """The preset's own numbers, written straight in: python-pptx does not know them for every shape."""
    from lxml import etree
    measures = shape._element.spPr.find(f"{{{A_NS}}}prstGeom").find(f"{{{A_NS}}}avLst")
    for old in list(measures):
        measures.remove(old)
    star = shape._element.spPr.find(f"{{{A_NS}}}prstGeom").get("prst") == "star5"
    names = ("adj", "hf", "vf") if star else ("adj",) if len(values) == 1 else [f"adj{n}" for n in range(1, len(values) + 1)]
    for number, value in enumerate(values, 1):
        etree.SubElement(measures, f"{{{A_NS}}}gd", name=names[number - 1], fmla=f"val {round(value * 100000)}")


def _own_outline(shape, item):
    """An icon's or a shape's drawing as the shape's own outline, so it can be coloured and pulled in PowerPoint too. What it
    is goes into the alternative text, for bringing it back (shine_import)."""
    from app.core import current_language
    from app.graphics import vector_path
    from app.icon_library import title
    path = vector_path({**item, "rotation": 0, "flip_h": False, "flip_v": False})
    if item["shape"] == "formula":
        path = path.simplified()           # PowerPoint leaves holes where two parts of an outline overlap, such as a root and its line
    hollow = isinstance(item.get("effect"), dict) and item["effect"].get("kind") == "hollow"
    _write_outline(shape._element.spPr, path, item, closed=not (item["shape"] == "outline" and hollow))
    about = shape._element.nvSpPr.cNvPr
    if item["shape"] == "outline":
        return
    if item["shape"] == "formula":
        from app.formula import read, spoken, tidy
        about.set("descr", spoken(read(item.get("formula", ""))))
        about.set("title", f"shine-formula/{tidy(item.get('formula', ''))}")
        return
    if item["shape"] != "icon":
        from app.core import msg
        about.set("descr", str(msg(item["shape"].title())))
        about.set("title", f"shine-shape/{item['shape']}")
        return
    about.set("descr", title(item.get("icon", ""), current_language()))
    about.set("title", f"shine-icon/{item.get('icon', '')}/{item.get('icon_style', 'outline')}/{int(item.get('icon_weight', 100))}")


def _write_outline(sppr, path, item, closed=True):
    """A path as the outline of a shape or picture; open lines stay open unless `closed`."""
    from lxml import etree
    tag = lambda name: f"{{{A_NS}}}{name}"
    preset = sppr.find(tag("prstGeom"))
    own = etree.Element(tag("custGeom"))
    for name in ("avLst", "gdLst", "ahLst", "cxnLst"):
        etree.SubElement(own, tag(name))
    etree.SubElement(own, tag("rect"), l="0", t="0", r="r", b="b")
    line = etree.SubElement(etree.SubElement(own, tag("pathLst")), tag("path"), w=str(_emu(item["w"])), h=str(_emu(item["h"])))

    def point(parent, element):
        etree.SubElement(parent, tag("pt"), x=str(_emu(element.x - item["x"])), y=str(_emu(element.y - item["y"])))
    at, started, last = 0, None, None

    def finish():
        if started is not None and (closed or abs(last[0] - started[0]) < .01 and abs(last[1] - started[1]) < .01):
            etree.SubElement(line, tag("close"))
    while at < path.elementCount():
        element = path.elementAt(at)
        if element.isMoveTo():
            finish()
            point(etree.SubElement(line, tag("moveTo")), element)
            started = element.x, element.y
        elif element.isLineTo():
            point(etree.SubElement(line, tag("lnTo")), element)
        else:
            curve = etree.SubElement(line, tag("cubicBezTo"))
            for step in range(3):
                point(curve, path.elementAt(at + step))
            at += 2
        last = path.elementAt(at).x, path.elementAt(at).y
        at += 1
    finish()
    preset.getparent().replace(preset, own)


def _soft_edge(element, item):
    """Soft edges become PowerPoint's soft edge effect (its radius in EMU)."""
    from lxml import etree
    from app.graphics import soft_depth, soft_edge_amount, vector_path
    amount = soft_edge_amount(item)
    if amount <= 0:
        return
    sppr = element.spPr
    effects = sppr.find(f"{{{A_NS}}}effectLst")
    if effects is None:
        effects = etree.SubElement(sppr, f"{{{A_NS}}}effectLst")
    half = min(float(item.get("w", 1)), float(item.get("h", 1))) / 2
    reach = (soft_depth(vector_path(item)) if item.get("type") == "shape" else half) * amount / 100
    etree.SubElement(effects, f"{{{A_NS}}}softEdge", rad=str(_emu(reach)))


def _picture_crop(picture, item):
    """The crop as PowerPoint's a:srcRect, and Crop to Shape as the picture's outline."""
    from app.crop import PRESETS, crop_of
    left, top, right, bottom = crop_of(item)
    if any((left, top, right, bottom)):
        picture.crop_left, picture.crop_top, picture.crop_right, picture.crop_bottom = left, top, right, bottom
    preset = PRESETS.get(item.get("crop_shape") or "")
    geometry = picture._element.spPr.find(f"{{{A_NS}}}prstGeom")
    if item.get("crop_shape") == "outline" and item.get("outline_path"):
        from app.preset_shapes import item_path
        _write_outline(picture._element.spPr, item_path(item), item)
    if preset and geometry is not None:
        geometry.set("prst", preset)


def _picture_effect(item):
    """Effects PowerPoint has no match for travel as a picture of the shape."""
    from app.graphics import shape_effect
    fx = shape_effect(item)
    return fx is not None and fx["kind"] in ("echo", "split", "neon", "splice")


def _shape_turn(shape, item):
    angle = float(item.get("rotation", 0) or 0)
    if angle:
        shape.rotation = angle % 360
    xfrm = shape._element.spPr.find(f"{{{A_NS}}}xfrm")
    if xfrm is not None:
        if item.get("flip_h"):
            xfrm.set("flipH", "1")
        if item.get("flip_v"):
            xfrm.set("flipV", "1")


def _style_run(run, item, size):
    from pptx.oxml.ns import qn
    from pptx.util import Pt
    font = run.font
    from app.pptx_parts import weighted_family
    named = None if item.get("bold") else weighted_family(item.get("font_family") or "Segoe UI", item.get("font_weight", 400))
    font.name = named or item.get("font_family") or "Segoe UI"
    font.size = Pt(max(1, size))
    font.bold = named is None and int(item.get("font_weight", 400)) + (300 if item.get("bold") else 0) >= 600
    font.italic = bool(item.get("italic"))
    font.underline = bool(item.get("underline"))
    font.color.rgb = _rgb(item.get("color", "#ffffff"))
    props = run._r.get_or_add_rPr()
    if item.get("strikeout"):
        props.set("strike", "sngStrike")
    if item.get("script") in ("up", "down"):
        props.set("baseline", "30000" if item["script"] == "up" else "-25000")
    if item.get("letter_spacing"):
        props.set("spc", str(int(round(float(item["letter_spacing"]) * 100))))
    width = float(item.get("outline_width", 0) or 0)
    if width > 0:
        outline = props.makeelement(qn("a:ln"), {"w": str(_emu(width))})
        fill = outline.makeelement(qn("a:solidFill"), {})
        color = QColor(item.get("outline_color", "#59356c"))
        fill.append(fill.makeelement(qn("a:srgbClr"), {"val": color.name()[1:].upper()}))
        outline.append(fill)
        props.insert(0, outline)


def _fill_text(frame, item, size, alignment):
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Pt
    from app.pptx_parts import line_shares
    ours, usual = line_shares(item.get("font_family") or "Segoe UI")
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.TOP
    align = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT, "justify": PP_ALIGN.JUSTIFY}.get(alignment, PP_ALIGN.LEFT)
    from app.rich_text import line_pieces
    text = str(item.get("text", ""))
    base = item.get("font", 36) or 36
    from app.lists import paragraphs
    entries = paragraphs(item)
    for number, pieces in enumerate(line_pieces(text, item.get("runs"))):
        paragraph = frame.paragraphs[0] if number == 0 else frame.add_paragraph()
        paragraph.alignment = align
        if item.get("line_spacing") or abs(usual - ours) > .01:
            paragraph.line_spacing = round(max(ours * .55, ours + float(item.get("line_spacing") or 0) / max(1, base)) / usual, 3)
        if item.get("para_spacing") and number and not (number < len(entries) and entries[number] and entries[number].get("cont")):
            paragraph.space_before = Pt(float(item["para_spacing"]))
        if number < len(entries) and entries[number]:
            _list_paragraph(paragraph, item, entries[number], size / base)
        for piece, style in pieces or [("", {})]:
            run = paragraph.add_run()
            run.text = piece
            # A styled word keeps its colour, weight and size (scaled like the rest of the box).
            styled = {**item, **{key: value for key, value in style.items() if key != "size"}}
            if "bold" in style:
                styled["font_weight"] = 400
            _style_run(run, styled, size * float(style["size"]) / base if "size" in style else size)
            if style.get("highlight"):
                _highlight_run(run, style["highlight"])


def _word_margins(shape, item):
    """The room its words had, as margins from where PowerPoint would put them."""
    from shine_import import _measures, _words_place
    w, h = item["w"], item["h"]
    geometry = shape._element.spPr.find(f"{{{A_NS}}}prstGeom")
    left, top, wide, tall = _words_place(geometry.get("prst"), _measures(geometry), w, h) if geometry is not None else (0, 0, 1, 1)
    x, y, across, down = item["text_box"]
    frame = shape.text_frame
    frame.margin_left, frame.margin_top = _emu((x - left) * w), _emu((y - top) * h)
    frame.margin_right, frame.margin_bottom = _emu((left + wide - x - across) * w), _emu((top + tall - y - down) * h)


def _fade(element, percent):
    """See-through objects: every colour and picture in them lets that much less through."""
    from lxml import etree
    for color in list(element.iter(f"{{{A_NS}}}srgbClr")):
        alpha = color.find(f"{{{A_NS}}}alpha")
        if alpha is None:
            alpha = etree.SubElement(color, f"{{{A_NS}}}alpha", val="100000")
        alpha.set("val", str(round(int(alpha.get("val")) * percent / 100)))
    for blip in element.iter(f"{{{A_NS}}}blip"):
        blip.insert(0, etree.Element(f"{{{A_NS}}}alphaModFix", amt=str(round(percent * 1000))))


def _add_line(slide, item):
    """Lines and arrows as PowerPoint's own; bent and curved ones as a drawn line."""
    from lxml import etree
    from pptx.enum.dml import MSO_LINE
    from pptx.enum.shapes import MSO_CONNECTOR
    from app.graphics import line_nodes, line_path
    points = line_nodes(item)
    if len(points) == 2:
        shape = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, *(_emu(v) for point in points for v in (point.x(), point.y())))
        style = shape._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style")
        if style is not None:
            shape._element.remove(style)
    else:
        path = line_path({**item, "shape": "elbow" if item["shape"] in ("arrow line", "double arrow") else item["shape"]})
        room = path.boundingRect()
        box = {"x": room.x(), "y": room.y(), "w": max(1.0, room.width()), "h": max(1.0, room.height())}
        shape = slide.shapes.add_shape(1, *(_emu(box[key]) for key in ("x", "y", "w", "h")))
        _write_outline(shape._element.spPr, path, box, closed=False)
        shape.fill.background()
        shape.shadow.inherit = False
    shape.line.color.rgb = _rgb(item.get("color", "#404040"))
    shape.line.width = _emu(float(item.get("thickness", 3)))
    dash = {"Dotted": MSO_LINE.ROUND_DOT, "Dashed": MSO_LINE.DASH}.get(item.get("dash"))
    if dash:
        shape.line.dash_style = dash
    line = shape.line._get_or_add_ln()
    line.set("cap", "rnd")
    etree.SubElement(line, f"{{{A_NS}}}round")
    if item["shape"] == "double arrow":
        etree.SubElement(line, f"{{{A_NS}}}headEnd", type="arrow")
    if item["shape"] in ("arrow line", "double arrow"):
        etree.SubElement(line, f"{{{A_NS}}}tailEnd", type="arrow")
    return shape


PLAYED = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".wmv": "video/x-ms-wmv", ".avi": "video/x-msvideo"}


def _add_video(slide, item, render_item):
    """The video itself, with its trimmed ends, or None where PowerPoint would not play it."""
    from lxml import etree
    from app.trim import is_video, part
    path = Path(str(item.get("path", "")))
    kind = PLAYED.get(path.suffix.lower())
    if not kind or not is_video(item) or not path.is_file() or path.stat().st_size > 1500 * 2 ** 20:
        return None
    picture, x, y, _w, _h = render_item({**item, "rotation": 0, "crop": None, "crop_shape": None, "soft_edge": 0, "opacity": 100})
    if not picture:
        return None
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainter
    first = QImage(max(2, round(item["w"] * 2)), max(2, round(item["h"] * 2)), QImage.Format.Format_RGB32)      # without the room left around it
    first.fill(QColor("black"))
    painter = QPainter(first)
    painter.drawImage(QPointF((x - item["x"]) * 2, (y - item["y"]) * 2), QImage.fromData(picture))
    painter.end()
    picture = _png_bytes(first)
    movie = slide.shapes.add_movie(str(path), *(_emu(item[key]) for key in ("x", "y", "w", "h")), poster_frame_image=io.BytesIO(picture), mime_type=kind)
    kept = part(item)
    media = next(movie._element.iter("{http://schemas.microsoft.com/office/powerpoint/2010/main}media"), None)
    if kept and media is not None and path.suffix.lower() in (".mp4", ".m4v", ".mov"):
        from app.pptx_parts import video_length
        length = video_length(path.read_bytes())
        if length > kept[0]:
            etree.SubElement(media, "{http://schemas.microsoft.com/office/powerpoint/2010/main}trim", st=str(kept[0]), end=str(max(0, length - kept[1])))
    return movie


def _group(slide, runs):
    """Objects grouped in Shine Up are a group in PowerPoint too, where they lie next to each other."""
    from lxml import etree
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls
    for elements in runs:
        boxes = [element.xpath("./p:spPr/a:xfrm") for element in elements]
        if len(elements) < 2 or not all(boxes):
            continue
        places = [(int(box[0].find(f"{{{A_NS}}}off").get("x")), int(box[0].find(f"{{{A_NS}}}off").get("y")),
                   int(box[0].find(f"{{{A_NS}}}ext").get("cx")), int(box[0].find(f"{{{A_NS}}}ext").get("cy"))) for box in boxes]
        left, top = min(p[0] for p in places), min(p[1] for p in places)
        wide, tall = max(p[0] + p[2] for p in places) - left, max(p[1] + p[3] for p in places) - top
        number = max(int(value) for value in slide._element.xpath("//@id") if str(value).isdigit()) + 1
        group = parse_xml(f'<p:grpSp {nsdecls("p", "a")}><p:nvGrpSpPr><p:cNvPr id="{number}" name="Group {number}"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                          f'<p:grpSpPr><a:xfrm><a:off x="{left}" y="{top}"/><a:ext cx="{wide}" cy="{tall}"/><a:chOff x="{left}" y="{top}"/>'
                          f'<a:chExt cx="{wide}" cy="{tall}"/></a:xfrm></p:grpSpPr></p:grpSp>')
        elements[0].addprevious(group)
        for element in elements:
            group.append(element)


def _add_code(slide, item, x, y, w, h):
    """A code box as PowerPoint's own: a rounded box with the code in its colours. Shine Up knows it again by its title."""
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Pt
    from app.code_items import FACE, colours, laid
    made, look = laid(item), colours(item)
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, _emu(x), _emu(y), _emu(w), _emu(h))
    box.adjustments[0] = min(.5, 6 / max(1, min(w, h)))
    box.fill.solid()
    box.fill.fore_color.rgb = _rgb(look["paper"])
    box.line.fill.background()
    box.shadow.inherit = False
    about = box._element.nvSpPr.cNvPr
    about.set("title", f"shine-code/{item.get('lang', 'text')}/{'light' if item.get('look') == 'light' else 'dark'}")
    frame = box.text_frame
    frame.word_wrap, frame.vertical_anchor = False, MSO_ANCHOR.TOP
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = _emu(made.pad)
    shown = made.rows[:max(1, int((h - 2 * made.pad) / made.row + .2))]         # PowerPoint would let the rest run out of the box
    for number, row in enumerate(shown):
        paragraph = frame.paragraphs[0] if number == 0 else frame.add_paragraph()
        paragraph.alignment = PP_ALIGN.LEFT
        paragraph.line_spacing = Pt(round(made.row, 2))
        at, pieces = 0, []
        for first, last, kind in made.marks[number]:
            pieces += [(row[at:first], "ink"), (row[first:last], kind)]
            at = last
        for words, kind in [*pieces, (row[at:], "ink")]:
            if not words:
                continue
            run = paragraph.add_run()
            run.text = words
            run.font.name, run.font.size = FACE, Pt(max(1, round(made.size * 2) / 2))
            run.font.color.rgb = _rgb(look[kind])


def _list_paragraph(paragraph, item, value, scale=1.0):
    """A real PowerPoint list paragraph: its level, indent and a:buChar or a:buAutoNum."""
    from pptx.oxml.ns import qn
    from app.lists import bullet_char, indents
    left, hang = indents(item, value)
    props = paragraph._p.get_or_add_pPr()
    props.set("lvl", str(value["lvl"]))
    props.set("marL", str(_emu(left * scale)))
    props.set("indent", str(-_emu(hang * scale)) if not value.get("cont") else "0")
    for old in list(props):
        if old.tag.rsplit("}", 1)[-1].startswith("bu"):
            props.remove(old)
    added = []
    if value.get("cont"):
        added.append(props.makeelement(qn("a:buNone"), {}))
    else:
        if value.get("color"):
            colour = props.makeelement(qn("a:buClr"), {})
            colour.append(colour.makeelement(qn("a:srgbClr"), {"val": value["color"][1:].upper()}))
            added.append(colour)
        if value.get("size", 100) != 100:
            added.append(props.makeelement(qn("a:buSzPct"), {"val": str(int(value["size"]) * 1000)}))
        if value["kind"] == "bullet":
            added.append(props.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
            added.append(props.makeelement(qn("a:buChar"), {"char": bullet_char(value)}))
        else:
            number = {"type": value.get("scheme", "arabicPeriod")}
            if value.get("start", 1) != 1:
                number["startAt"] = str(value["start"])
            added.append(props.makeelement(qn("a:buAutoNum"), number))
    # In the schema's order: after the spacing elements, before tabs and the default run look.
    later = next((child for child in props if child.tag.rsplit("}", 1)[-1] in ("tabLst", "defRPr", "extLst")), None)
    for element in added:
        if later is not None:
            later.addprevious(element)
        else:
            props.append(element)


# Shine Up transition -> PowerPoint transition element and its attributes.
_TRANSITIONS = {"fade": ("fade", {}), "slide": ("pull", {"dir": "l"}), "push": ("push", {"dir": "l"}),
                "cover": ("cover", {"dir": "l"}), "uncover": ("pull", {"dir": "r"}), "zoom": ("zoom", {}),
                "map": ("zoom", {}), "wipe": ("wipe", {"dir": "r"}), "split": ("split", {"orient": "vert", "dir": "out"}),
                "rise": ("push", {"dir": "u"}), "black": ("fade", {"thruBlk": "1"}), "circle": ("circle", {}), "diamond": ("diamond", {}),
                "plus": ("plus", {}), "clock": ("wheel", {"spokes": "1"}), "wedge": ("wedge", {}), "strips": ("strips", {"dir": "rd"}),
                "blinds": ("blinds", {"dir": "vert"}), "bars": ("randomBar", {"dir": "vert"}), "comb": ("comb", {"dir": "horz"}),
                "checker": ("checker", {"dir": "horz"}), "dissolve": ("dissolve", {})}
# The Pro transitions are PowerPoint 2010 ones (p14), with a plain fade for older readers.
_P14 = {"cube": ("prism", {"isContent": "1"}), "shatter": ("shred", {}),
        "flash": ("flash", {}), "gallery": ("gallery", {"dir": "l"}),
        "doors": ("doors", {"dir": "vert"}), "card": ("flip", {"dir": "l"})}
P14_NS = "http://schemas.microsoft.com/office/powerpoint/2010/main"
P15_NS = "http://schemas.microsoft.com/office/powerpoint/2012/main"
P159_NS = "http://schemas.microsoft.com/office/powerpoint/2015/09/main"      # Morph, since PowerPoint 2019
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def _set_transition(slide, style, length=900):
    """Write the slide's transition where PowerPoint expects it: right after the colour map."""
    from lxml import etree
    from pptx.oxml.ns import qn
    if style not in _TRANSITIONS and style not in _P14 and style not in ("morph", "page"):
        return
    element = slide._element
    for old in element.findall(qn("p:transition")):
        element.remove(old)
    if style == "morph":
        transition = etree.Element(f"{{{MC_NS}}}AlternateContent", nsmap={"mc": MC_NS})
        choice = etree.SubElement(transition, f"{{{MC_NS}}}Choice", Requires="p159", nsmap={"p159": P159_NS})
        rich = etree.SubElement(choice, qn("p:transition"), spd="slow", nsmap={"p14": P14_NS})
        rich.set(f"{{{P14_NS}}}dur", str(length))
        etree.SubElement(rich, f"{{{P159_NS}}}morph", option="byObject")
        plain = etree.SubElement(etree.SubElement(transition, f"{{{MC_NS}}}Fallback"), qn("p:transition"), spd="slow")
        etree.SubElement(plain, qn("p:fade"))
    elif style == "page":                      # PowerPoint 2013's own page curl
        transition = etree.Element(f"{{{MC_NS}}}AlternateContent", nsmap={"mc": MC_NS})
        choice = etree.SubElement(transition, f"{{{MC_NS}}}Choice", Requires="p15", nsmap={"p15": P15_NS})
        rich = etree.SubElement(choice, qn("p:transition"), spd="slow")
        etree.SubElement(rich, f"{{{P15_NS}}}prstTrans", prst="pageCurlDouble")
        plain = etree.SubElement(etree.SubElement(transition, f"{{{MC_NS}}}Fallback"), qn("p:transition"), spd="slow")
        etree.SubElement(plain, qn("p:fade"))
    elif style in _P14:
        tag, attributes = _P14[style]
        transition = etree.Element(f"{{{MC_NS}}}AlternateContent", nsmap={"mc": MC_NS})
        choice = etree.SubElement(transition, f"{{{MC_NS}}}Choice", Requires="p14", nsmap={"p14": P14_NS})
        rich = etree.SubElement(choice, qn("p:transition"), spd="slow")
        etree.SubElement(rich, f"{{{P14_NS}}}{tag}", **attributes)
        plain = etree.SubElement(etree.SubElement(transition, f"{{{MC_NS}}}Fallback"), qn("p:transition"), spd="slow")
        etree.SubElement(plain, qn("p:fade"))
    else:
        tag, attributes = _TRANSITIONS[style]
        transition = etree.Element(qn("p:transition"), spd="med")
        etree.SubElement(transition, qn("p:" + tag), **attributes)
    anchor = element.find(qn("p:clrMapOvr"))
    if anchor is None:
        anchor = element.find(qn("p:cSld"))
    anchor.addnext(transition)


def _highlight_run(run, color):
    """A highlighted word: PowerPoint's text highlight colour (placed where the schema wants it)."""
    from lxml import etree
    rpr = run._r.get_or_add_rPr()
    mark = etree.Element(f"{{{A_NS}}}highlight")
    etree.SubElement(mark, f"{{{A_NS}}}srgbClr", val=QColor(color).name()[1:].upper())
    later = [child for child in rpr if etree.QName(child).localname in
             ("uLnTx", "uLn", "uFillTx", "uFill", "latin", "ea", "cs", "sym", "hlinkClick", "hlinkMouseOver", "rtl", "extLst")]
    if later:
        later[0].addprevious(mark)
    else:
        rpr.append(mark)


def _last_as_line(chart):
    """The last series of a column chart becomes a line over the same two axes."""
    from lxml import etree
    C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
    bars = chart._chartSpace.find(f".//{C}barChart")
    last = bars.findall(f"{C}ser")[-1]
    bars.remove(last)
    for extra in last.findall(f"{C}invertIfNegative"):
        last.remove(extra)
    line = etree.Element(f"{C}lineChart")
    etree.SubElement(line, f"{C}grouping", val="standard")
    etree.SubElement(line, f"{C}varyColors", val="0")
    line.append(last)
    etree.SubElement(line, f"{C}marker", val="1")
    for axis in bars.findall(f"{C}axId"):
        etree.SubElement(line, f"{C}axId", val=axis.get("val"))
    bars.addnext(line)


def _add_chart(slide, item, x, y, w, h, background="#FFFFFF"):
    """A native, editable PowerPoint chart with the item's data, colours and text style."""
    from pptx.chart.data import CategoryChartData, XyChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE, XL_TICK_LABEL_POSITION
    from pptx.util import Pt
    from app.charts import chart_colors, clean_values

    labels, series = clean_values(item)
    kind = item.get("chart", "column")
    pie = kind in ("pie", "donut")
    if pie:
        series = series[:1]
    if not labels or not series:
        return False
    combo = kind == "combo" and len(series) > 1
    if kind == "scatter":
        from app.chart_forms import scatter_axes
        across, series = scatter_axes(series)
        data = XyChartData()
        for entry in series:
            dots = data.add_series(entry["name"] or " ")
            for along, up in zip(across["values"], entry["values"]):
                if along is not None and up is not None:
                    dots.add_data_point(along, up)
    else:
        data = CategoryChartData()
        data.categories = labels
        for entry in series:
            data.add_series(entry["name"] or " ", entry["values"])
    chart_type = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
                  "line": XL_CHART_TYPE.LINE_MARKERS, "pie": XL_CHART_TYPE.PIE,
                  "donut": XL_CHART_TYPE.DOUGHNUT, "stacked": XL_CHART_TYPE.COLUMN_STACKED,
                  "percent": XL_CHART_TYPE.COLUMN_STACKED_100, "stacked_bar": XL_CHART_TYPE.BAR_STACKED,
                  "area": XL_CHART_TYPE.AREA, "stacked_area": XL_CHART_TYPE.AREA_STACKED,
                  "combo": XL_CHART_TYPE.COLUMN_CLUSTERED, "scatter": XL_CHART_TYPE.XY_SCATTER,
                  "radar": XL_CHART_TYPE.RADAR_MARKERS}.get(kind)
    if chart_type is None:
        return False            # PowerPoint has no such chart: it goes over as a picture
    chart = slide.shapes.add_chart(chart_type, _emu(x), _emu(y), _emu(w), _emu(h), data).chart
    if combo:
        _last_as_line(chart)
    ink = _rgb(item.get("color", "#4A515B"))
    colors = chart_colors(item, max(len(labels), len(series)))
    size = float(item.get("font", 16))
    chart.font.size = Pt(max(6, size * 0.86))
    chart.font.name = item.get("font_family") or "Segoe UI"
    chart.font.color.rgb = ink
    chart.has_title = False
    chart.has_legend = bool(item.get("show_legend", True)) and (pie or len(series) > 1)
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.RIGHT if pie and w > h * 1.25 else XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
    plot = chart.plots[0]
    if kind in ("bar", "stacked_bar"):
        # PowerPoint lists bar categories bottom-up; Shine Up draws them top-down.
        chart.category_axis.reverse_order = True
        # Keep the number axis labels at the bottom once the categories are reversed.
        chart.value_axis.tick_label_position = XL_TICK_LABEL_POSITION.HIGH
    if pie:
        plot.vary_by_categories = True
        for index, point in enumerate(plot.series[0].points):
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = _rgb(colors[index % len(colors)])
            if len(labels) > 1:         # a hair of the slide between the slices
                point.format.line.color.rgb = _rgb(background)
                point.format.line.width = Pt(1.5)
        if kind == "donut":
            from pptx.oxml.ns import qn
            hole = plot._element.find(qn("c:holeSize"))
            if hole is not None:
                hole.set("val", "62")
    else:
        if kind in ("column", "bar", "combo"):
            plot.gap_width = 47 if len(series) - combo > 1 else 72
            plot.overlap = -6
        elif kind in ("stacked", "percent", "stacked_bar"):
            plot.gap_width = 50
            plot.overlap = 100
        for index, entry in enumerate(e for part in chart.plots for e in part.series):
            color = _rgb(colors[index % len(colors)])
            if kind == "scatter":
                entry.format.line.fill.background()
                entry.marker.style = XL_MARKER_STYLE.CIRCLE
                entry.marker.size = max(5, min(20, round(size * 0.55)))
                entry.marker.format.fill.solid()
                entry.marker.format.fill.fore_color.rgb = color
                entry.marker.format.line.fill.background()
            elif kind in ("line", "radar") or combo and index == len(series) - 1:
                if kind != "radar":
                    entry.smooth = False
                entry.format.line.color.rgb = color
                entry.format.line.width = Pt(max(2.0, size * 0.19))
                entry.marker.style = XL_MARKER_STYLE.CIRCLE
                entry.marker.format.fill.solid()
                entry.marker.format.fill.fore_color.rgb = color
                entry.marker.format.line.color.rgb = color
            else:
                if kind not in ("area", "stacked_area"):
                    entry.invert_if_negative = False
                entry.format.fill.solid()
                entry.format.fill.fore_color.rgb = color
                if kind == "area":          # the areas behind stay visible
                    from lxml import etree
                    from pptx.oxml.ns import qn
                    paint = entry.format.fill._xPr.find(f"{qn('a:solidFill')}/{qn('a:srgbClr')}")
                    etree.SubElement(paint, qn("a:alpha"), val="40000")
                    entry.format.line.color.rgb = color
                    entry.format.line.width = Pt(max(2.0, size * 0.19))
        # Faint grid: the text colour mixed into the slide background, as on the canvas.
        text, back = QColor(item.get("color", "#4A515B")), QColor(background)
        mix = QColor(*(round(a * 0.18 + b * 0.82) for a, b in zip(text.getRgb()[:3], back.getRgb()[:3])))
        grid = chart.value_axis.major_gridlines.format.line
        grid.color.rgb = _rgb(mix)
        chart.value_axis.format.line.fill.background()
        chart.category_axis.format.line.color.rgb = ink
        if kind == "scatter":
            for axis, name in ((chart.category_axis, across["name"]), (chart.value_axis, series[0]["name"] if len(series) == 1 else "")):
                axis.has_title = bool(name)
                if name:
                    axis.axis_title.text_frame.text = name
                    words = axis.axis_title.text_frame.paragraphs[0].runs[0].font
                    words.size, words.bold, words.color.rgb = Pt(max(6, size * 0.86)), False, ink
    if item.get("show_values", True) and kind not in ("scatter", "radar"):
        plot.has_data_labels = True
        labels_format = plot.data_labels
        labels_format.font.size = Pt(max(6, size * 0.8))
        if kind in ("stacked", "percent", "stacked_bar", "stacked_area") or combo:
            from app.charts import _contrast
            labels_format.show_value = True
            labels_format.font.color.rgb = _rgb(_contrast(colors[0]))
        if kind == "line":
            labels_format.position = XL_LABEL_POSITION.ABOVE
        if combo:
            labels_format.position = XL_LABEL_POSITION.INSIDE_BASE
            chart.plots[1].has_data_labels = True
            above = chart.plots[1].data_labels
            above.show_value, above.position = True, XL_LABEL_POSITION.ABOVE
            above.font.size = Pt(max(6, size * 0.8))
        if pie:
            labels_format.show_percentage = True
            labels_format.show_value = False
            labels_format.number_format = "0%"
            labels_format.number_format_is_linked = False
            labels_format.font.color.rgb = _rgb("#FFFFFF")
            labels_format.font.bold = True
    return True


def _cell_border(cell, color, width):
    """All four sides of a PowerPoint table cell in one colour and width."""
    from pptx.oxml.ns import qn
    from lxml import etree
    tc_pr = cell._tc.get_or_add_tcPr()
    for side in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        for old in tc_pr.findall(qn(side)):
            tc_pr.remove(old)
        line = etree.SubElement(tc_pr, qn(side), w=str(int(_emu(width))), cap="flat", cmpd="sng", algn="ctr")
        if width <= 0:
            etree.SubElement(line, qn("a:noFill"))
        else:
            fill = etree.SubElement(line, qn("a:solidFill"))
            etree.SubElement(fill, qn("a:srgbClr"), val=_rgb(color).__str__())
    # PowerPoint wants the borders before the cell fill inside tcPr.
    fills = [child for child in tc_pr if child.tag in (qn("a:solidFill"), qn("a:noFill"))]
    for child in fills:
        tc_pr.remove(child)
        tc_pr.append(child)


def _add_table(slide, item, x, y, w, h):
    """A Shine Up table as a real PowerPoint table: cells, sizes, colours, header row, borders."""
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Pt
    from app.table_items import cell_align, cell_fill, cell_list, list_indent, normalize, text_color
    item = normalize(dict(item))
    shape = slide.shapes.add_table(item["rows"], item["cols"], _emu(x), _emu(y), _emu(w), _emu(h))
    table = shape.table
    table.first_row = bool(item.get("header"))
    table.horz_banding = False
    # No table style: the colours below are the table's own.
    style = table._tbl.tblPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}tableStyleId")
    if style is not None:
        style.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"     # "No Style, Table Grid"
    for c, share in enumerate(item["col_widths"]):
        table.columns[c].width = _emu(share * w)
    for r, share in enumerate(item["row_heights"]):
        table.rows[r].height = _emu(share * h)
    size = float(item.get("font", 14))          # the same scale as text boxes (see _fill_text)
    for r in range(item["rows"]):
        for c in range(item["cols"]):
            cell = table.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(cell_fill(item, r, c).name())
            cell.margin_left = cell.margin_right = _emu(6)
            cell.margin_top = cell.margin_bottom = _emu(2)
            frame = cell.text_frame
            frame.word_wrap = True
            lines = str(item["cells"][r][c]).split("\n")
            frame.text = lines[0]
            for extra in lines[1:]:
                frame.add_paragraph().text = extra
            kinds = cell_list(item, r, c)
            for number, paragraph in enumerate(frame.paragraphs):
                if kinds and kinds[number] != "-" and lines[number].strip():
                    from lxml import etree
                    props, room = paragraph._p.get_or_add_pPr(), int(_emu(list_indent(item, kinds)))
                    props.set("marL", str(room))
                    props.set("indent", str(-room))
                    main = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
                    etree.SubElement(props, main + "buFont").set("typeface", "Arial")
                    if kinds[number] == "b":
                        etree.SubElement(props, main + "buChar").set("char", "•")
                    else:
                        etree.SubElement(props, main + "buAutoNum").set("type", "arabicPeriod")
                if cell_align(item, r, c) != "left":
                    paragraph.alignment = PP_ALIGN.CENTER if cell_align(item, r, c) == "center" else PP_ALIGN.RIGHT
                for run in paragraph.runs or []:
                    run.font.size = Pt(size)
                    run.font.name = item.get("font_family") or "Segoe UI"
                    run.font.bold = bool(item.get("header") and r == 0)
                    run.font.color.rgb = _rgb(text_color(item, r, c).name())
                paragraph.font.size = Pt(size)
            from pptx.enum.text import MSO_ANCHOR
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            _cell_border(cell, item.get("border") or "#9a9ea6", float(item.get("border_width", 1) or 0))
    for r, c, rs, cs in item.get("merges") or []:
        table.cell(r, c).merge(table.cell(r + rs - 1, c + cs - 1))
    return shape


_JUMPS = {"next": "nextslide", "previous": "previousslide", "first": "firstslide", "last": "lastslide"}


def _set_links(deck, pages, linked):
    """Clicks in PowerPoint's slide show go where Shine Up's links go."""
    from app.slide_links import clean_url, valid_link
    slides = list(deck.slides)
    cues = {page.get("cue_id"): number for number, page in enumerate(pages) if page.get("cue_id")}
    for slide, number, link in linked:
        if not valid_link(link) or number >= len(slide.shapes):
            continue
        shape = slide.shapes[number]
        try:
            action = shape.click_action
            if link["kind"] == "url":
                action.hyperlink.address = clean_url(link.get("url"))
            elif link["kind"] == "slide":
                if link.get("cue") in cues:
                    action.target_slide = slides[cues[link["cue"]]]
            else:
                hlink = action._element.get_or_add_hlinkClick()
                hlink.set("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id", "")
                hlink.set("action", "ppaction://hlinkshowjump?jump=" + _JUMPS[link["kind"]])
        except (AttributeError, KeyError, ValueError, TypeError):
            continue     # charts and other frames carry no click action


def write_presentation(path, pages, render_item, shape_caption):
    """Save pages as .pptx.

    render_item(item) -> (png_bytes, x, y, w, h) draws one item on a transparent
    background; used for anything PowerPoint cannot hold as an editable object.
    shape_caption(item) -> (font_size, color) for text inside a shape.
    Returns the number of items that were exported as pictures.
    """
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR
    from app.core import SHAPES
    from app.shape_forms import powerpoint_frame

    deck = Presentation()
    from app.slide_size import slide_size
    slide_w, slide_h = slide_size(pages[0] if pages else False)
    deck.slide_width, deck.slide_height = _emu(slide_w), _emu(slide_h)
    blank = deck.slide_layouts[6]
    pictures = 0

    def add_picture(slide, data, x, y, w, h):
        return slide.shapes.add_picture(io.BytesIO(data), _emu(x), _emu(y), _emu(w), _emu(h))

    def add_raster(slide, item):
        nonlocal pictures
        data, x, y, w, h = render_item(item)
        if data:
            add_picture(slide, data, x, y, w, h)
            pictures += 1

    from app.entrances import by_uid, timeline, trigger_plan
    grouped = []     # [(page, group), its shapes, where the next one would be, slide]
    linked = []      # (slide, shape number, link) for objects that link somewhere
    for page in pages:
        slide = deck.slides.add_slide(blank)
        _slide_background(slide, page, slide_w, slide_h, add_picture)
        shape_ids, here = {}, by_uid(page.get("items", []))
        starters = {id(here[uid]) for uid in trigger_plan(page.get("items", []))[1]}
        from app.morph import length_of
        if page.get("skipped"):
            slide._element.set("show", "0")
        if page.get("speaker_notes"):
            slide.notes_slide.notes_text_frame.text = str(page["speaker_notes"])
        _set_transition(slide, page.get("transition"), length_of(page))

        for item in page.get("items", []):
            before, drawn_before = len(slide.shapes), pictures
            if isinstance(item.get("link"), dict):
                linked.append((slide, before, item["link"]))
            elif valid(item.get("web")):
                linked.append((slide, before, {"kind": "url", "url": address(item["web"])}))
            kind = item.get("type", "text")
            if kind == "cloud":
                from app.word_cloud import ground_under
                item = {**item, "ground": ground_under(item, page["items"], page.get("background", "#ffffff"))}
            x, y, w, h = (float(item.get(k, 0)) for k in ("x", "y", "w", "h"))
            w, h = max(1.0, w), max(1.0, h)
            fade = max(0, min(100, int(item.get("opacity", 100))))
            translucent = False                # colours and pictures are made see-through after they are in
            # Turned text and pictures keep their turn in PowerPoint (shapes do it in _shape_turn).
            turned = float(item.get("rotation", 0) or 0) % 360 if kind != "line" else 0
            if kind == "text" and not translucent:
                box = slide.shapes.add_textbox(_emu(x), _emu(y), _emu(w), _emu(h))
                alignment = item.get("alignment", "center")
                _fill_text(box.text_frame, item, item.get("font", 36), "center" if alignment == "auto" else alignment)
                if turned:
                    box.rotation = turned
            elif kind == "line":
                _add_line(slide, item)
            elif kind == "image" and not item.get("image_colors") and (movie := _add_video(slide, item, render_item)) is not None:
                _picture_crop(movie, item)
                if turned:
                    movie.rotation = turned
            elif kind == "image" and not translucent and not item.get("image_colors"):
                data = _image_stream(item)
                if data:
                    picture = add_picture(slide, data, x, y, w, h)
                    _picture_crop(picture, item)
                    if turned:
                        picture.rotation = turned
                    _soft_edge(picture._element, item)
                else:
                    add_raster(slide, item)
            elif kind == "code" and not translucent and not turned:
                _add_code(slide, item, x, y, w, h)
            elif kind == "table" and not translucent and not turned:
                try:
                    _add_table(slide, item, x, y, w, h)
                except Exception:
                    add_raster(slide, item)
            elif kind == "chart" and not translucent and not turned:
                try:
                    exported = _add_chart(slide, item, x, y, w, h, page.get("background", "#FFFFFF"))
                except Exception:
                    exported = False
                if not exported:
                    add_raster(slide, item)
            elif kind == "shape" and not translucent and (item.get("shape") in SHAPES or item.get("shape") in ("icon", "formula", "outline")) \
                    and not _picture_effect(item):
                radius = float(item.get("radius", 0) or 0) if item["shape"] in ("rectangle", "square") else 0
                native = "ROUNDED_RECTANGLE" if radius > 0 else _native_shape(item)
                frame = powerpoint_frame(item["shape"], x, y, w, h) if native else (x, y, w, h)
                shape = slide.shapes.add_shape(getattr(MSO_SHAPE, native or "RECTANGLE"), *map(_emu, frame))
                if native is None:
                    _own_outline(shape, item)
                else:
                    if item["shape"] in NATIVE_ADJUSTMENTS:
                        _set_measures(shape, NATIVE_ADJUSTMENTS[item["shape"]])
                    if item["shape"] == "arrow":
                        _set_measures(shape, (.4, .4 * w / min(w, h)))
                for key, name in (("slant", "trapezoid"), ("point", "chevron")):
                    if key in item and item["shape"] == name:
                        shape.adjustments[0] = float(item[key]) * w / min(w, h)
                if radius > 0:
                    shape.adjustments[0] = max(0.0, min(0.5, radius))
                glass = item.get("fill_style") == "glass"
                edged = _glass_fill(shape, item) if glass else _shape_fill(shape, item)
                width = float(item.get("outline_width", 0) or 0)
                hollow = isinstance(item.get("effect"), dict) and item["effect"].get("kind") == "hollow"
                if edged:
                    pass
                elif hollow:
                    shape.fill.background()
                    shape.line.color.rgb = _rgb(item.get("color", "#9A9EA6"))
                    shape.line.width = _emu(float(item["effect"].get("thickness", 4)))
                elif width > 0:
                    shape.line.color.rgb = _rgb(item.get("outline_color") or "#2B2E34")
                    shape.line.width = _emu(width)
                else:
                    shape.line.fill.background()
                shape.shadow.inherit = False
                _shape_shadow(shape, item)
                _soft_edge(shape._element, item)
                _shape_turn(shape, item)
                if item.get("text"):
                    size, color = shape_caption(item)
                    _fill_text(shape.text_frame, {**item, "color": color, "outline_width": 0}, size, item.get("text_side", "center"))
                    shape.text_frame.vertical_anchor = {"top": MSO_ANCHOR.TOP, "bottom": MSO_ANCHOR.BOTTOM}.get(item.get("text_anchor"), MSO_ANCHOR.MIDDLE)
                    if item.get("text_box"):
                        _word_margins(shape, item)
            else:
                add_raster(slide, item)
            if fade < 100 and len(slide.shapes) == before + 1 and pictures == drawn_before and kind in ("text", "shape", "line", "image"):
                _fade(slide.shapes[before]._element, fade)
            if len(slide.shapes) > before:
                if item.get("group") and not timeline([item]) and id(item) not in starters:      # PowerPoint moves and clicks whole groups only
                    if grouped and grouped[-1][0] == (id(page), item["group"]) and grouped[-1][2] == before:
                        grouped[-1][1].append(slide.shapes[before]._element)
                    else:
                        grouped.append([(id(page), item["group"]), [slide.shapes[before]._element], 0, slide])
                    grouped[-1][2] = len(slide.shapes)
                shape_ids[id(item)] = slide.shapes[before].shape_id
                if item.get("morph_id"):
                    slide.shapes[before].name = f"!!{item['morph_id']}"      # PowerPoint's Morph pairs names with "!!"
        try:
            _set_entrances(slide, page.get("items", []), shape_ids, slide_w, slide_h)
        except Exception:
            pass       # the slides themselves matter more than their motion
    _set_links(deck, pages, linked)
    for _key, elements, _at, slide in grouped:
        _group(slide, [elements])
    from app.comments import write_pptx

    def corner(page, comment):
        item = next((one for one in page["items"] if one.get("uid") and one["uid"] == comment.get("item")), None)
        return (item["x"] + item["w"], item["y"]) if item else (comment.get("x", 0), comment.get("y", 0))
    write_pptx(deck, pages, corner)
    deck.save(str(path))
    return pictures
