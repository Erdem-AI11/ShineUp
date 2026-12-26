"""Convert supported slide content into Shine Up editor pages."""
import base64
import hashlib
import os
import re
from pathlib import Path
from PySide6.QtGui import QColor, QImage

# Animation elements are plain XML to python-pptx, so their searches name the namespace.
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main"}


def read_chart(chart, item, scale):
    """Column, bar, line, pie and doughnut charts become editable Shine Up charts."""
    from pptx.enum.chart import XL_CHART_TYPE as T
    from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL_TYPE
    from app.charts import DEFAULT_COLORS
    kinds = {T.COLUMN_CLUSTERED: "column", T.COLUMN_STACKED: "column", T.BAR_CLUSTERED: "bar",
             T.BAR_STACKED: "bar", T.LINE: "line", T.LINE_MARKERS: "line", T.PIE: "pie",
             T.PIE_EXPLODED: "pie", T.DOUGHNUT: "donut", T.DOUGHNUT_EXPLODED: "donut"}
    try:
        kind = kinds.get(chart.chart_type)
        plot = chart.plots[0]
        labels = [str(c) for c in plot.categories]
    except Exception:
        return False
    if kind is None or not labels:
        return False
    series, colors = [], []
    for entry in plot.series:
        series.append({"name": str(entry.name or ""), "values": [None if v is None else float(v) for v in entry.values]})
        try:
            fmt = entry.format.line if kind == "line" else entry.format.fill
            color = fmt.color if kind == "line" else (fmt.fore_color if fmt.type == MSO_FILL_TYPE.SOLID else None)
            if color is not None and color.type == MSO_COLOR_TYPE.RGB:
                colors.append("#" + str(color.rgb))
        except Exception:
            pass
    if kind in ("pie", "donut") and plot.series:
        colors = []
        for point in range(len(labels)):
            try:
                fill = plot.series[0].points[point].format.fill
                if fill.type == MSO_FILL_TYPE.SOLID and fill.fore_color.type == MSO_COLOR_TYPE.RGB:
                    colors.append("#" + str(fill.fore_color.rgb))
            except Exception:
                break
    font = chart.font
    ink = QColor("#4A515B")
    try:
        if font.color and font.color.type == MSO_COLOR_TYPE.RGB:
            ink = QColor("#" + str(font.color.rgb))
    except Exception:
        pass
    # Export writes the axis text at 0.86 x the chart's base size; undo that here. The axis
    # labels' own size wins over the chart-wide one, which often only sizes the title.
    base = font.size
    C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
    for axis in ("catAx", "valAx"):
        node = chart._chartSpace.find(f".//{C}{axis}/{C}txPr//{A}defRPr[@sz]")
        if node is not None:
            base = int(node.get("sz")) * 127     # hundredths of a point -> EMU
            break
    size = round(base * scale / 0.86) if base else 16
    item.update(type="chart", chart=kind, labels=labels, series=series,
                colors=colors + [c for c in DEFAULT_COLORS if c not in colors], color=ink,
                font=max(8, size), font_family=font.name or "Segoe UI",
                show_values=bool(plot.has_data_labels), show_legend=bool(chart.has_legend))
    return True


A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _xml_color(node):
    """Hex colour and alpha (0-1) of an a:srgbClr child, or (None, 1)."""
    if node is None:
        return None, 1.0
    rgb = node.find(A + "srgbClr")
    if rgb is None:
        return None, 1.0
    alpha = rgb.find(A + "alpha")
    return "#" + rgb.get("val", "000000"), (int(alpha.get("val")) / 100000 if alpha is not None else 1.0)


def read_soft_edge(element, item, scale):
    """PowerPoint's soft edge effect, as a share of half the smaller side."""
    sppr = getattr(element, "spPr", None)
    effects = sppr.find(A + "effectLst") if sppr is not None else None
    soft = effects.find(A + "softEdge") if effects is not None else None
    if soft is not None:
        reach = int(soft.get("rad", "0")) * scale
        half = max(1.0, min(item["w"], item["h"]) / 2)
        if item.get("type") == "shape":
            from app.graphics import soft_depth, vector_path
            half = soft_depth(vector_path(item))
        item["soft_edge"] = max(1, min(100, round(reach / half * 100)))


def _icon_facts(element):
    """The icon a shape was made from in Shine Up (written by shine_export), if it is in the library."""
    about = element.find(f"{P}nvSpPr/{P}cNvPr")
    parts = (about.get("title") or "").split("/") if about is not None else ()
    if len(parts) != 4 or parts[0] != "shine-icon":
        return None
    from app.icon_library import WEIGHTS, there
    if not there(parts[1]) or parts[2] not in ("outline", "filled") or not parts[3].isdigit():
        return None
    return {"icon": parts[1], "icon_style": parts[2], "icon_weight": max(WEIGHTS[0], min(WEIGHTS[1], int(parts[3])))}


def _own_shape(element):
    """The ready-made shape an outline was written from (shine_export), or None."""
    from app.core import SHAPES
    about = element.find(f"{P}nvSpPr/{P}cNvPr")
    mark, _, kind = (about.get("title") or "").partition("/") if about is not None else ("", "", "")
    return kind if mark == "shine-shape" and kind in SHAPES else None


def _own_code(shape, element, x, y, w, h, scale):
    """The code box a shape was written from (shine_export), or None."""
    from app.code_colours import LANGUAGES
    from app.code_items import new_code
    about = element.find(f"{P}nvSpPr/{P}cNvPr")
    mark = (about.get("title") or "").split("/") if about is not None else []
    if len(mark) != 3 or mark[0] != "shine-code" or mark[1] not in LANGUAGES or mark[2] not in ("dark", "light"):
        return None
    paragraphs = shape.text_frame.paragraphs
    item = new_code(x, y, max(1, w), max(1, h), "\n".join("".join(run.text for run in part.runs) for part in paragraphs), mark[1], mark[2])
    size = next((run.font.size for part in paragraphs for run in part.runs if run.font.size), None)
    if size:
        item["font"] = max(4, min(200, round(size * scale, 1)))
    return item


def read_shape_effects(shape, item, scale):
    """Gradient fill, outline, shadow or glow, rotation and mirroring of an auto shape."""
    from pptx.enum.dml import MSO_FILL_TYPE
    sppr = shape._element.spPr
    try:
        if shape.fill.type == MSO_FILL_TYPE.GRADIENT:
            stops = shape.fill.gradient_stops
            first = stops[0].color
            last = stops[len(stops) - 1].color
            item["color"] = rgb(first, item["color"].name())
            item["fill2"] = rgb(last, item["color"].name()).name()
            grad = sppr.find(A + "gradFill")
            path = grad.find(A + "path") if grad is not None else None
            if path is not None:
                item["fill_style"] = "radial"
            else:
                lin = grad.find(A + "lin") if grad is not None else None
                item["fill_style"] = "linear"
                item["gradient_angle"] = round(int(lin.get("ang", "0")) / 60000) % 360 if lin is not None else 0
    except Exception:
        pass
    try:
        from pptx.enum.dml import MSO_FILL_TYPE as F
        if shape.line.fill.type == F.SOLID and shape.line.width:
            item["outline_width"] = max(1, round(shape.line.width * scale, 1))
            item["outline_color"] = rgb(shape.line.color, "#2B2E34").name()
    except Exception:
        pass
    read_soft_edge(shape._element, item, scale)
    effects = sppr.find(A + "effectLst")
    if effects is not None:
        glow, outer = effects.find(A + "glow"), effects.find(A + "outerShdw")
        if outer is not None:
            color, alpha = _xml_color(outer)
            item["effect"] = {"kind": "shadow", "blur": round(int(outer.get("blurRad", "0")) * scale, 1),
                              "distance": round(int(outer.get("dist", "0")) * scale, 1),
                              "angle": round(int(outer.get("dir", "0")) / 60000) % 360,
                              "opacity": max(1, round(alpha * 100)), "color": color or "#000000"}
        elif glow is not None:
            color, alpha = _xml_color(glow)
            item["effect"] = {"kind": "glow", "size": round(int(glow.get("rad", "0")) * scale, 1),
                              "opacity": max(1, round(alpha * 100)), "color": color or ""}
    angle = float(shape.rotation or 0)
    if angle:
        item["rotation"] = round((angle + 180) % 360 - 180, 1)
    xfrm = sppr.find(A + "xfrm")
    if xfrm is not None:
        if xfrm.get("flipH") in ("1", "true"):
            item["flip_h"] = True
        if xfrm.get("flipV") in ("1", "true"):
            item["flip_v"] = True


def entrance_fields(timeline):
    """The Shine Up entrance (and its direction) for a PowerPoint entrance animation."""
    from app.animations import from_preset
    return from_preset(timeline.get("presetID"), timeline.get("presetSubtype"),
                       timeline.xpath(".//p:animEffect/@filter", namespaces=NS),
                       bool(timeline.xpath(".//p:iterate[@type='lt']", namespaces=NS)))


def entrance_effect(timeline):
    """The closest Shine Up entrance for a PowerPoint entrance animation (its key alone)."""
    return entrance_fields(timeline)["entry_effect"]


def _xpath(node, path):
    """XPath on any element, also python-pptx's own (whose xpath takes no namespaces)."""
    from lxml import etree
    return etree._Element.xpath(node, path, namespaces=NS)


def read_entrances(element):
    """{shape id: fields} for every entrance on a slide: the effect, its place in the order, and
    when it starts ("click" for each new click, else with the one before plus a delay) and lasts."""
    found = {}
    order = 0
    for click in _xpath(element, ".//p:seq/p:cTn[@nodeType='mainSeq']/p:childTnLst/p:par"):
        previous = None
        for timeline in _xpath(click, ".//p:cTn[@presetClass='entr' or @presetClass='emph' or "
                                      "@presetClass='exit' or @presetClass='path']"):
            targets = list(dict.fromkeys(_xpath(timeline, ".//p:spTgt/@spid")))   # one per behaviour
            if not targets:
                continue
            # PowerPoint keeps each group's start (and each effect's own delay) from the click.
            start = 0
            for node in [timeline] + _xpath(timeline, "ancestor::p:par[1]/ancestor::p:par[1]/p:cTn"):
                delay = _xpath(node, "./p:stCondLst/p:cond/@delay")
                if delay and delay[0].lstrip("-").isdigit():
                    start += int(delay[0])
            lengths = [int(d) * (2 if a == "1" else 1) for d, a in
                       ((n.get("dur", ""), n.get("autoRev")) for n in _xpath(timeline, ".//p:cBhvr/p:cTn"))
                       if d.isdigit()]
            kind = timeline.get("presetClass")
            if kind == "entr":
                fields = dict(entrance_fields(timeline), entry_order=order)
                prefix, plain = "entry_", 500
            else:
                fields = other_animation(timeline, kind)
                fields["order"] = order
                prefix, plain = "", 0
            duration = max([d for d in lengths if d > 1] or [500])
            if duration != plain:
                fields[prefix + "duration"] = max(100, min(20000, duration))
            if timeline.get("nodeType") == "clickEffect":
                fields[prefix + "start"] = "click"
                delay = start
            else:
                delay = start - (previous if previous is not None else 0)
                if timeline.get("nodeType") == "afterEffect":
                    fields[prefix + "start"] = "after"
            if delay > 0:
                fields[prefix + "delay"] = min(20000, delay)
            previous = start
            order += 1
            for target in targets:
                held = found.setdefault(target, {})
                if kind == "entr":
                    for key, value in fields.items():
                        held.setdefault(key, value)
                else:
                    held.setdefault("anims", []).append(dict(fields))
    return found


def other_animation(timeline, kind):
    """One of our emphasis, exit or motion path animations for PowerPoint's."""
    from app.animations import anim_from_preset, is_coloured
    path = None
    if kind == "path":
        for text in timeline.xpath(".//p:animMotion/@path", namespaces=NS):
            numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?(?:[eE]-?\d+)?", text)]
            pairs = [[numbers[n], numbers[n + 1]] for n in range(0, len(numbers) - 1, 2)]
            if len(pairs) >= 2:
                path = pairs[:200]
            break
    anim = anim_from_preset(kind, timeline.get("presetID"), timeline.get("presetSubtype"),
                            timeline.xpath(".//p:animEffect/@filter", namespaces=NS), path)
    if is_coloured(anim):
        colours = timeline.xpath(".//p:animClr/p:to/*[local-name()='srgbClr']/@val", namespaces=NS)
        if colours:
            anim["color"] = "#" + colours[0].lower()
    return anim


def read_transition(element):
    """The slide's PowerPoint transition as one of Shine Up's (None when there is none)."""
    for transition in element.xpath(".//p:transition"):
        for child in transition:
            if not isinstance(child.tag, str):
                continue
            name = child.tag.rsplit("}", 1)[-1]
            direction = child.get("dir", "l")
            pro = {"prism": "cube", "cube": "cube", "flip": "page", "pageCurlDouble": "page", "pageCurlSingle": "page",
                   "shred": "shatter", "fracture": "shatter", "crush": "shatter", "flash": "flash", "gallery": "gallery"}
            if name == "morph":
                return "morph"
            if name in pro:
                return pro[name]
            if name == "prstTrans":
                return pro.get(child.get("prst", ""), "fade")
            if name == "push":
                return "push"
            if name in ("cover", "pan"):
                return "cover"
            if name == "pull":
                return "uncover" if direction in ("r", "rd", "ru") else "slide"
            if name in ("zoom", "newsflash", "vortex", "ripple", "flythrough", "warp"):
                return "zoom"
            if name:
                return "fade"
    return None


P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
EMU_PER_PT = 12700


# ------------------------------------------------------------------------------- the deck's theme
class DeckStyle:
    """What a slide's own XML leaves out and its theme, layout and master fill in: theme colours
    and fonts, the colour map, default text styles. Google Slides and PowerPoint both write
    "accent 1" or "the title style" instead of plain values, so every colour and size goes
    through here."""

    def __init__(self, deck):
        from lxml import etree
        self.deck = deck
        self.colors, self.fonts, self.color_map = {}, {"major": "Arial", "minor": "Arial"}, {}
        self.default_text = deck.part._element.find(P + "defaultTextStyle")
        self._themes = {}
        try:
            master = deck.slide_masters[0]
            self.use_master(master)
        except Exception:
            pass

    def use_master(self, master):
        from lxml import etree
        key = id(master.part)
        if key not in self._themes:
            colors, fonts = {}, {"major": "Arial", "minor": "Arial"}
            try:
                from pptx.opc.constants import RELATIONSHIP_TYPE as RT
                theme = etree.fromstring(master.part.part_related_by(RT.THEME).blob)
                scheme = theme.find(f".//{A}clrScheme")
                for entry in (scheme if scheme is not None else []):
                    name = entry.tag.rsplit("}", 1)[-1]
                    for child in entry:
                        value = child.get("val") if child.tag == A + "srgbClr" else child.get("lastClr")
                        if value:
                            colors[name] = QColor("#" + value)
                for kind in ("major", "minor"):
                    latin = theme.find(f".//{A}{kind}Font/{A}latin")
                    if latin is not None and latin.get("typeface"):
                        fonts[kind] = latin.get("typeface")
            except Exception:
                pass
            mapping = {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2"}
            clr_map = master._element.find(P + "clrMap")
            if clr_map is not None:
                mapping.update(dict(clr_map.attrib))
            self._themes[key] = (colors, fonts, mapping)
        self.colors, self.fonts, self.color_map = self._themes[key]
        self.master = master

    def scheme(self, name):
        name = self.color_map.get(name, name)
        return QColor(self.colors.get(name, QColor({"dk1": "#000000", "lt1": "#ffffff", "dk2": "#1f497d",
                                                     "lt2": "#eeece1"}.get(name, "#4472c4"))))

    def color(self, node, base=None):
        """QColor (with alpha) of a colour element (srgbClr, schemeClr, sysClr, prstClr…), or None.
        base is the colour "phClr" (the style's own colour) stands for."""
        if node is None:
            return None
        tag = node.tag.rsplit("}", 1)[-1]
        if tag in ("solidFill", "fgClr", "bgClr") or tag.endswith("Ref") or tag == "highlight":
            for child in node:
                found = self.color(child, base)
                if found is not None:
                    return found
            return None
        if tag == "srgbClr":
            color = QColor("#" + node.get("val", "000000"))
        elif tag == "schemeClr":
            value = node.get("val", "tx1")
            color = QColor(base) if value == "phClr" and base is not None else self.scheme(value)
        elif tag == "sysClr":
            color = QColor("#" + (node.get("lastClr") or ("FFFFFF" if node.get("val") == "window" else "000000")))
        elif tag == "prstClr":
            color = QColor(node.get("val", "black"))
            if not color.isValid():
                color = QColor("black")
        elif tag == "scrgbClr":
            color = QColor.fromRgbF(*(min(1.0, int(node.get(k, "0")) / 100000) for k in ("r", "g", "b")))
        elif tag == "hslClr":
            color = QColor.fromHslF(int(node.get("hue", "0")) / 21600000, int(node.get("sat", "0")) / 100000,
                                    int(node.get("lum", "0")) / 100000)
        else:
            return None
        return _apply_color_mods(color, node)

    def text_font(self, face):
        if not face:
            return None
        if face.startswith("+mj"):
            return self.fonts.get("major")
        if face.startswith("+mn"):
            return self.fonts.get("minor")
        return face


def _apply_color_mods(color, node):
    hue, sat, light, alpha = color.hslHueF(), color.hslSaturationF(), color.lightnessF(), color.alphaF()
    changed = False
    for mod in node:
        name = mod.tag.rsplit("}", 1)[-1]
        try:
            value = int(mod.get("val", "0")) / 100000
        except ValueError:
            continue
        if name == "lumMod":
            light *= value
        elif name == "lumOff":
            light += value
        elif name == "satMod":
            sat *= value
        elif name == "tint":
            light = light + (1 - light) * (1 - value)
        elif name == "shade":
            light *= value
        elif name == "alpha":
            alpha = value
            continue
        else:
            continue
        changed = True
    if changed:
        color = QColor.fromHslF(max(0.0, hue), max(0.0, min(1.0, sat)), max(0.0, min(1.0, light)))
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


_STYLE = None  # the DeckStyle of the presentation being read (rgb() below uses it)


def rgb(color, fallback):
    """QColor of a python-pptx colour, theme colours included; fallback when there is none."""
    from pptx.enum.dml import MSO_COLOR_TYPE
    try:
        if color.type == MSO_COLOR_TYPE.RGB:
            node = getattr(getattr(color, "_color", None), "_xClr", None)
            found = _STYLE.color(node) if (_STYLE is not None and node is not None) else None
            return found or QColor("#" + str(color.rgb))
        if color.type is not None and _STYLE is not None:
            node = getattr(getattr(color, "_color", None), "_xClr", None)
            found = _STYLE.color(node)
            if found is not None:
                return found
    except Exception:
        pass
    return QColor(fallback)


def fill_color(fill, default):
    from pptx.enum.dml import MSO_FILL_TYPE
    try:
        if fill.type == MSO_FILL_TYPE.SOLID:
            return rgb(fill.fore_color, default)
        if fill.type == MSO_FILL_TYPE.GRADIENT:
            return rgb(fill.gradient_stops[0].color, default)
    except Exception:
        pass
    return QColor(default)


# ------------------------------------------------------------------------------ text inheritance
def _placeholder_chain(shape, slide):
    """lstStyle-like elements a placeholder's text takes its look from, nearest first."""
    chain, body = [], []
    style = None
    try:
        kind = shape.placeholder_format.type
        name = getattr(kind, "name", "")
    except Exception:
        return chain, body, None
    layout = getattr(shape, "_base_placeholder", None)
    master = getattr(layout, "_base_placeholder", None) if layout is not None else None
    for holder in (layout, master):
        if holder is None:
            continue
        tx = holder._element.find(f"{P}txBody")
        if tx is not None:
            chain.append(tx.find(A + "lstStyle"))
            body.append(tx.find(A + "bodyPr"))
    if name in ("TITLE", "CENTER_TITLE", "VERTICAL_TITLE"):
        style = "titleStyle"
    elif name in ("BODY", "SUBTITLE", "OBJECT", "VERTICAL_BODY", "VERTICAL_OBJECT", "MIXED", "TABLE", "CHART"):
        style = "bodyStyle"
    else:
        style = "otherStyle"
    return chain, body, style


class TextLook:
    """The look of each paragraph and run of one text frame, with everything inherited filled in."""

    def __init__(self, deck_style, element, chain, bodies, style_name, shape_style=None, table_cell=False):
        self.style = deck_style
        tx = element.find(f"{P}txBody")
        if tx is None:
            tx = element.find(f"{A}txBody")
        self.text_body = tx
        own = tx.find(A + "lstStyle") if tx is not None else None
        master_styles = deck_style.master._element.find(P + "txStyles") if getattr(deck_style, "master", None) is not None else None
        self.chain = [own, *chain]
        if style_name and style_name != "otherStyle" and master_styles is not None:
            self.chain.append(master_styles.find(P + style_name))
        else:
            self.chain.append(deck_style.default_text)
            if master_styles is not None and not table_cell:
                self.chain.append(master_styles.find(P + "otherStyle"))
        body_props = [tx.find(A + "bodyPr") if tx is not None else None, *bodies]
        self.body_props = [b for b in body_props if b is not None]
        self.shape_color = None
        if shape_style is not None:
            ref = shape_style.find(A + "fontRef")
            self.shape_color = deck_style.color(ref) if ref is not None else None
        self.paragraph_defaults = None    # a:pPr/a:defRPr of the paragraph being read
        self.font_scale = 1.0
        for props in self.body_props:
            fit = props.find(A + "normAutofit")
            if fit is not None:
                self.font_scale = int(fit.get("fontScale", "100000")) / 100000
                break

    def body(self, name, default):
        for props in self.body_props:
            if props.get(name) is not None:
                return props.get(name)
        return default

    def level_props(self, level):
        for lst in self.chain:
            if lst is None:
                continue
            node = lst.find(f"{A}lvl{level + 1}pPr")
            if node is not None:
                yield node

    def paragraph_value(self, ppr, level, name, default=None):
        if ppr is not None and ppr.get(name) is not None:
            return ppr.get(name)
        for node in self.level_props(level):
            if node.get(name) is not None:
                return node.get(name)
        return default

    def paragraph_child(self, ppr, level, names):
        """The first of the named children (a:buNone, a:buChar…) on the paragraph or inherited."""
        for node in ([ppr] if ppr is not None else []) + list(self.level_props(level)):
            for child in node:
                if child.tag.rsplit("}", 1)[-1] in names:
                    return child
        return None

    def run_defaults(self, level):
        """Where a run's unset properties come from: the paragraph's own a:defRPr (deck generators
        such as python-pptx's paragraph.font write it there), then the list styles."""
        if self.paragraph_defaults is not None:
            yield self.paragraph_defaults
        for node in self.level_props(level):
            defaults = node.find(A + "defRPr")
            if defaults is not None:
                yield defaults

    def run_value(self, rpr, level, name):
        if rpr is not None and rpr.get(name) is not None:
            return rpr.get(name)
        for defaults in self.run_defaults(level):
            if defaults.get(name) is not None:
                return defaults.get(name)
        return None

    def run_child(self, rpr, level, tag):
        if rpr is not None and rpr.find(A + tag) is not None:
            return rpr.find(A + tag)
        for defaults in self.run_defaults(level):
            if defaults.find(A + tag) is not None:
                return defaults.find(A + tag)
        return None

    def run_look(self, rpr, level, scale):
        size = self.run_value(rpr, level, "sz")
        size = (int(size) / 100 if size else 18.0) * self.font_scale
        fill = self.run_child(rpr, level, "solidFill")
        color = self.style.color(fill) if fill is not None else None
        if color is None:
            color = self.shape_color or self.style.scheme("tx1")
        latin = self.run_child(rpr, level, "latin")
        family = self.style.text_font(latin.get("typeface") if latin is not None else None) or self.style.fonts.get("minor")
        bold = self.run_value(rpr, level, "b") in ("1", "true")
        italic = self.run_value(rpr, level, "i") in ("1", "true")
        underline = (self.run_value(rpr, level, "u") or "none") != "none"
        return {"size": max(1, round(size * EMU_PER_PT * scale)), "color": color, "family": family or "Segoe UI",
                "bold": bold, "italic": italic, "underline": underline}


def read_text(look, frame, item, scale, numbering=None):
    """Text of a frame with bullets, per-paragraph looks and styled words as runs."""
    text, runs, looks, listed = [], [], [], []
    position = 0
    first = None
    for number, para in enumerate(frame.paragraphs):
        ppr = para._p.find(A + "pPr")
        level = para.level or 0
        look.paragraph_defaults = ppr.find(A + "defRPr") if ppr is not None else None
        prefix = ""
        bullet = look.paragraph_child(ppr, level, ("buNone", "buChar", "buAutoNum", "buBlip"))
        if number:
            text.append("\n")
            position += 1
        listed.append((_list_entry(look, ppr, level, bullet) if bullet is not None and para.text.strip() else None,
                       position))
        pieces = []
        for child in para._p:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag in ("r", "fld"):
                node = child.find(A + "t")
                piece = (node.text or "") if node is not None else ""
                # A line feed typed straight into the run text is marked for _tidy_raw_breaks.
                piece = piece.replace("\r\n", "\n").replace("\r", "\n").replace("\n", RAW_BREAK)
                pieces.append((piece.replace("\v", "\n"), child.find(A + "rPr")))
            elif tag == "br":
                pieces.append(("\n", child.find(A + "rPr")))
        pieces = _tidy_raw_breaks(pieces)
        for piece, rpr in pieces:
            if not piece:
                continue
            style = look.run_look(rpr, level, scale)
            if first is None:
                first = style
                first["align"] = look.paragraph_value(ppr, level, "algn", "l")
                spacing = look.paragraph_child(ppr, level, ("lnSpc",))
                pct = spacing.find(A + "spcPct") if spacing is not None else None
                if pct is not None:
                    first["line"] = int(pct.get("val", "100000")) / 100000
            looks.append((position, position + len(piece), style))
            text.append(piece)
            position += len(piece)
    item["text"] = "".join(text)
    # Bullets and numbers as a real list (see app/lists.py), not as marks typed into the text.
    from app.lists import store
    store(item, _spread_lists(listed, item["text"]))
    if first is None:
        return None
    for start, end, style in looks:
        differs = {}
        if style["color"].name() != first["color"].name():
            differs["color"] = style["color"].name()
        if style["bold"] != first["bold"]:
            differs["bold"] = style["bold"]
        if style["italic"] != first["italic"]:
            differs["italic"] = style["italic"]
        if style["size"] != first["size"]:
            differs["size"] = style["size"]
        if differs:
            runs.append([start, end, differs])
    for para in frame.paragraphs:
        for run in para.runs:
            marked = run._r.find(f"{A}rPr/{A}highlight/{A}srgbClr")
            if marked is not None and marked.get("val"):
                # Highlights stay as they were written (the run's own position in the text).
                index = item["text"].find(run.text)
                if index >= 0:
                    runs.append([index, index + len(run.text), {"highlight": "#" + marked.get("val").lower()}])
    if runs:
        item["runs"] = _merge_runs(runs)
    return first


def _list_entry(look, ppr, level, bullet):
    """A PowerPoint paragraph's bullet or number as a Shine Up list entry."""
    from app.lists import SCHEMES, WINGDINGS
    kind = bullet.tag.rsplit("}", 1)[-1]
    if kind == "buNone":
        return None
    value = {"kind": "bullet", "lvl": level}
    if kind == "buChar":
        char = bullet.get("char", "•") or "•"
        font = look.paragraph_child(ppr, level, ("buFont",))
        face = (font.get("typeface", "") if font is not None else "").lower()
        if "wingdings" in face or "symbol" in face or char in WINGDINGS or ord(char[0]) >= 0xF000:
            char = WINGDINGS.get(char, "•")
        if char != "•":
            value["char"] = char
    elif kind == "buAutoNum":
        style = bullet.get("type", "arabicPeriod")
        family = "alphaLc" if style.startswith("alphaLc") else "alphaUc" if style.startswith("alphaUc") else \
            "romanLc" if style.startswith("romanLc") else "romanUc" if style.startswith("romanUc") else "arabic"
        scheme = family + ("ParenR" if "Paren" in style and family == "arabic" else "Period")
        value = {"kind": "number", "lvl": level, "scheme": scheme if scheme in SCHEMES else "arabicPeriod"}
        try:
            start = int(bullet.get("startAt", "1"))
        except ValueError:
            start = 1
        if start != 1:
            value["start"] = start
    colour = look.paragraph_child(ppr, level, ("buClr",))
    rgb = colour.find(A + "srgbClr") if colour is not None else None
    if rgb is not None and rgb.get("val"):
        value["color"] = "#" + rgb.get("val").lower()
    size = look.paragraph_child(ppr, level, ("buSzPct",))
    if size is not None:
        try:
            percent = round(int(size.get("val", "100000")) / 1000)
        except ValueError:
            percent = 100
        if percent != 100:
            value["size"] = percent
    return value


def _spread_lists(listed, text):
    """One entry per line of the text: a paragraph holding line breaks spans several lines; its mark
    stands on the first, the others keep its indent with no mark of their own."""
    out = []
    for number, (value, start) in enumerate(listed):
        end = listed[number + 1][1] - 1 if number + 1 < len(listed) else len(text)
        lines = text[start:end].count("\n") + 1
        out.append(value)
        out.extend([{**value, "cont": True} if value else None] * (lines - 1))
    return out


RAW_BREAK = "\0"


def _tidy_raw_breaks(pieces):
    """Line feeds written straight into run text, as some deck generators do ("Arabalar: ", "\\n",
    " Dünden"), break the line without the spaces around them. Kept, those spaces would indent the
    next line, which PowerPoint does not show."""
    texts = [piece for piece, _ in pieces]
    if not any(RAW_BREAK in text for text in texts):
        return pieces
    for index, text in enumerate(texts):
        if RAW_BREAK not in text:
            continue
        text = re.sub(f"[ \t]*{RAW_BREAK}[ \t]*", RAW_BREAK, text)
        texts[index] = text
        if text.startswith(RAW_BREAK):
            for before in range(index - 1, -1, -1):
                texts[before] = texts[before].rstrip(" \t")
                if texts[before]:
                    break
        if text.endswith(RAW_BREAK):
            for after in range(index + 1, len(texts)):
                texts[after] = texts[after].lstrip(" \t")
                if texts[after]:
                    break
    return [(text.replace(RAW_BREAK, "\n"), rpr) for text, (_, rpr) in zip(texts, pieces)]


def _merge_runs(runs):
    merged = {}
    for start, end, style in runs:
        key = (start, end)
        merged.setdefault(key, {}).update(style)
    return [[start, end, style] for (start, end), style in sorted(merged.items())]


def _text_height(text, family, size, bold, italic, width):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QFontMetricsF
    from app.font_fallback import qfont
    font = qfont(family)
    font.setPixelSize(max(1, round(size)))
    font.setBold(bold)
    font.setItalic(italic)
    rect = QFontMetricsF(font).boundingRect(QRectF(0, 0, max(1.0, width), 100000),
                                            int(Qt.TextFlag.TextWordWrap), text or " ")
    return rect.height()


# ------------------------------------------------------------------------------------ geometry
class Place:
    """Maps a shape's own EMU box to slide units, through any groups it sits in."""

    def __init__(self, scale, dx, dy, sx=1.0, sy=1.0, ox=0.0, oy=0.0):
        self.scale, self.dx, self.dy = scale, dx, dy
        self.sx, self.sy, self.ox, self.oy = sx, sy, ox, oy

    def box(self, left, top, width, height):
        left, top = self.ox + self.sx * (left or 0), self.oy + self.sy * (top or 0)
        width, height = self.sx * (width or 0), self.sy * (height or 0)
        return (self.dx + left * self.scale, self.dy + top * self.scale, width * self.scale, height * self.scale)

    def inside(self, group):
        xfrm = group._element.find(f"{P}grpSpPr/{A}xfrm")
        if xfrm is None:
            return self
        def pair(tag, a, b):
            node = xfrm.find(A + tag)
            return (int(node.get(a, "0")), int(node.get(b, "0"))) if node is not None else (0, 0)
        off, ext = pair("off", "x", "y"), pair("ext", "cx", "cy")
        ch_off, ch_ext = pair("chOff", "x", "y"), pair("chExt", "cx", "cy")
        kx = ext[0] / ch_ext[0] if ch_ext[0] else 1.0
        ky = ext[1] / ch_ext[1] if ch_ext[1] else 1.0
        # child -> group parent: off + (c - chOff) * k ; then this place's own mapping.
        return Place(self.scale, self.dx, self.dy, self.sx * kx, self.sy * ky,
                     self.ox + self.sx * (off[0] - ch_off[0] * kx), self.oy + self.sy * (off[1] - ch_off[1] * ky))


def _walk(shapes, place):
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    for shape in shapes:
        try:
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                yield from _walk(shape.shapes, place.inside(shape))
                continue
        except Exception:
            pass
        yield shape, place


# ------------------------------------------------------------------------------------- pieces
def _picture_bytes(shape):
    """The picture's own bytes, whole: its crop is kept apart (see _picture_crop)."""
    return shape.image.blob


def _picture_crop(element, item):
    """PowerPoint's crop (a:srcRect, negative sides included) and Crop to Shape (its outline)."""
    from app.crop import FROM_PRESET
    crop = element.find(f".//{A}blipFill/{A}srcRect")
    if crop is None:
        crop = element.find(f".//{A}srcRect")
    if crop is not None:
        try:
            cut = [int(crop.get(k, "0")) / 100000 for k in ("l", "t", "r", "b")]
        except ValueError:
            cut = [0, 0, 0, 0]
        if any(cut) and 1 - cut[0] - cut[2] > .02 and 1 - cut[1] - cut[3] > .02:
            item["crop"] = [round(v, 5) for v in cut]
    geometry = element.find(f"{P}spPr/{A}prstGeom")
    shape = FROM_PRESET.get(geometry.get("prst", "")) if geometry is not None else None
    if shape:
        item["crop_shape"] = shape


def _line_item(shape, element, x, y, w, h, scale, style):
    xfrm = element.find(f"{P}spPr/{A}xfrm")
    flip_h = xfrm is not None and xfrm.get("flipH") in ("1", "true")
    flip_v = xfrm is not None and xfrm.get("flipV") in ("1", "true")
    start = (1.0 if flip_h else 0.0, 1.0 if flip_v else 0.0)
    end = (1.0 - start[0], 1.0 - start[1])
    line = element.find(f"{P}spPr/{A}ln")
    shape_style = element.find(P + "style")
    color = None
    if line is not None and line.find(A + "noFill") is not None:
        return None
    if line is not None:
        color = style.color(line.find(A + "solidFill"))
    if color is None and shape_style is not None and shape_style.find(A + "lnRef") is not None:
        color = style.color(shape_style.find(A + "lnRef"))
    width = int(line.get("w", "12700")) if line is not None else 12700
    head = line.find(A + "headEnd") if line is not None else None
    tail = line.find(A + "tailEnd") if line is not None else None
    arrow_start = head is not None and head.get("type", "none") != "none"
    arrow_end = tail is not None and tail.get("type", "none") != "none"
    if arrow_start and not arrow_end:
        start, end = end, start
    kind = "double arrow" if arrow_start and arrow_end else "arrow line" if (arrow_start or arrow_end) else "straight"
    geometry = element.find(f"{P}spPr/{A}prstGeom")
    nodes = [start, end]
    if kind == "straight" and geometry is not None and geometry.get("prst", "").startswith("bentConnector"):
        kind = "elbow"
        nodes = [start, (.5, start[1]), (.5, end[1]), end]
    dash = line.find(A + "prstDash") if line is not None else None
    dash_value = dash.get("val", "solid") if dash is not None else "solid"
    return {"type": "line", "shape": kind, "x": x, "y": y, "w": max(1.0, w), "h": max(1.0, h), "nodes": nodes,
            "thickness": max(1, round(width * scale, 1)), "font": 36, "opacity": round((color.alphaF() if color else 1) * 100),
            "dash": "Dotted" if "dot" in dash_value.lower() and "dash" not in dash_value.lower() else
                    "Dashed" if "dash" in dash_value.lower() else "Solid",
            "color": QColor(color.name()) if color is not None else QColor("#404040")}


def _table_item(shape, x, y, w, h, scale, style):
    """A PowerPoint table as one Shine Up table, merged cells included; None when it is too big
    (then it comes in cell by cell, see _table_items)."""
    table = shape.table
    rows, cols = len(table.rows), len(table.columns)
    if not rows or not cols or rows > 30 or cols > 12:
        return None
    cells = [[table.cell(r, c) for c in range(cols)] for r in range(rows)]
    merges = [[r, c, cells[r][c].span_height, cells[r][c].span_width]
              for r in range(rows) for c in range(cols) if cells[r][c].is_merge_origin]
    spanned = {(r, c) for r0, c0, rs, cs in merges for r in range(r0, r0 + rs) for c in range(c0, c0 + cs)
               if (r, c) != (r0, c0)}
    pieces = _table_items(shape, x, y, w, h, scale, style)
    fills = {}
    texts = {}
    # The cell-by-cell reading already knows each cell's fill, border and text look: reuse it.
    widths = [c.width for c in table.columns]
    heights = [r.height for r in table.rows]
    kx, ky = w / (sum(widths) or 1), h / (sum(heights) or 1)
    lefts = [x + sum(widths[:c]) * kx for c in range(cols)]
    tops = [y + sum(heights[:r]) * ky for r in range(rows)]

    def place(piece):
        # The top-left corner of a piece is in the cell it belongs to (a merged area's first cell).
        cx = piece["x"] + 1
        cy = piece["y"] + 1
        col = max(0, max((c for c in range(cols) if lefts[c] <= cx + .01), default=0))
        row = max(0, max((r for r in range(rows) if tops[r] <= cy + .01), default=0))
        for r0, c0, rs, cs in merges:
            if r0 <= row < r0 + rs and c0 <= col < c0 + cs:
                return r0, c0
        return row, col
    border, border_width, font, family, ink = "#9a9ea6", 1, 14, "Segoe UI", "#1f2328"
    for piece in pieces:
        row, col = place(piece)
        if piece["type"] == "shape":
            if piece.get("effect"):
                border = piece["color"].name()
                border_width = piece["effect"].get("thickness", 1)
            else:
                fills[(row, col)] = piece["color"].name()
                if piece.get("outline_color"):
                    border, border_width = piece["outline_color"], piece.get("outline_width", 1)
        else:
            texts[(row, col)] = piece
    body = [fills.get((r, c)) for r in range(1 if rows > 1 else 0, rows) for c in range(cols)]
    common = max(set(f for f in body if f), key=body.count, default="#ffffff")
    props = table._tbl.find(A + "tblPr")
    header = bool(props is not None and props.get("firstRow") in ("1", "true"))
    header_fill = fills.get((0, 0)) or common
    own = {}
    for (r, c), color in fills.items():
        if (header and r == 0 and color == header_fill) or (not (header and r == 0) and color == common):
            continue
        own[f"{r},{c}"] = color
    body_text = [p for (r, c), p in texts.items() if not (header and r == 0)] or list(texts.values())
    if body_text:
        sample = body_text[0]
        font, family, ink = sample.get("font", 14), sample.get("font_family", "Segoe UI"), sample["color"].name()
    return {"type": "table", "x": round(x, 2), "y": round(y, 2), "w": max(1.0, w), "h": max(1.0, h),
            "rows": rows, "cols": cols, "merges": merges,
            "cells": [["" if (r, c) in spanned else cells[r][c].text_frame.text for c in range(cols)] for r in range(rows)],
            "col_widths": [v / (sum(widths) or 1) for v in widths], "row_heights": [v / (sum(heights) or 1) for v in heights],
            "fill": common, "header": header, "header_fill": header_fill, "border": border,
            "border_width": max(0.5, round(float(border_width), 1)), "cell_fills": own,
            "font": round(float(font), 1), "font_family": family, "color": QColor(ink), "opacity": 100}


def _table_items(shape, x, y, w, h, scale, style):
    """Cells as shapes (their fill and border) with text boxes on top."""
    table = shape.table
    element = table._tbl
    props = element.find(A + "tblPr")
    styled = props is not None and props.find(A + "tableStyleId") is not None
    first_row = props is not None and props.get("firstRow") in ("1", "true")
    banded = props is not None and props.get("bandRow") in ("1", "true")
    widths = [c.width for c in table.columns]
    heights = [r.height for r in table.rows]
    total_w, total_h = sum(widths) or 1, sum(heights) or 1
    kx, ky = w / total_w, h / total_h
    accent = style.scheme("accent1")
    items = []
    top = y
    for r, row in enumerate(table.rows):
        left = x
        for c, cell in enumerate(row.cells):
            cw, ch = widths[c] * kx, heights[r] * ky
            if cell.is_spanned:
                left += cw
                continue
            if cell.is_merge_origin:
                cw = sum(widths[c:c + cell.span_width]) * kx
                ch = sum(heights[r:r + cell.span_height]) * ky
            tc = cell._tc
            tcpr = tc.find(A + "tcPr")
            fill = None
            header = styled and first_row and r == 0
            if tcpr is not None and tcpr.find(A + "solidFill") is not None:
                fill = style.color(tcpr.find(A + "solidFill"))
            elif tcpr is not None and tcpr.find(A + "noFill") is not None:
                fill = None
            elif header:
                fill = QColor(accent)
            elif styled and banded:
                tint = QColor.fromHslF(max(0.0, accent.hslHueF()), accent.hslSaturationF(),
                                       .80 + (.08 if (r - (1 if first_row else 0)) % 2 else 0))
                fill = tint
            border_width, border_color = 0.0, None
            for side in ("lnL", "lnR", "lnT", "lnB"):
                line = tcpr.find(A + side) if tcpr is not None else None
                if line is not None and line.find(A + "noFill") is None:
                    color = style.color(line.find(A + "solidFill"))
                    if color is not None:
                        border_width = max(border_width, int(line.get("w", "12700")) * scale)
                        border_color = color
            if fill is not None or border_color is not None:
                cell_item = {"type": "shape", "shape": "rectangle", "x": round(left, 2), "y": round(top, 2),
                             "w": max(1.0, cw), "h": max(1.0, ch), "font": 36, "opacity": 100,
                             "color": QColor(fill.name()) if fill is not None else QColor("#ffffff")}
                if fill is None:
                    cell_item["effect"] = {"kind": "hollow", "thickness": max(1, round(border_width, 1))}
                    cell_item["color"] = QColor(border_color.name())
                elif border_color is not None:
                    cell_item["outline_width"] = max(1, round(border_width, 1))
                    cell_item["outline_color"] = border_color.name()
                items.append(cell_item)
            if cell.text_frame.text.strip():
                look = TextLook(style, tc, [], [], None, table_cell=True)
                item = {"type": "text", "x": left, "y": top, "w": max(1.0, cw), "h": max(1.0, ch),
                        "opacity": 100, "font": 24, "color": QColor("black")}
                first = read_text(look, cell.text_frame, item, scale)
                if first:
                    margin_x = (cell.margin_left or 91440) * scale
                    margin_y = (cell.margin_top or 45720) * scale
                    color = QColor("white") if header and not (tcpr is not None and tcpr.find(A + "solidFill") is not None) \
                        and first["color"].name() == style.scheme("tx1").name() else first["color"]
                    item.update(x=round(left + margin_x, 2), y=round(top + margin_y, 2),
                                w=max(1.0, cw - 2 * margin_x), h=max(1.0, ch - 2 * margin_y),
                                font=first["size"], font_family=first["family"], color=QColor(color.name()),
                                bold=first["bold"] or header, italic=first["italic"],
                                alignment={"ctr": "center", "r": "right"}.get(first["align"], "left"))
                    items.append(item)
            left += widths[c] * kx
        top += heights[r] * ky
    return items


def _background(slide, style):
    """(QColor, picture bytes or None) of the slide, taking the layout's or master's when the slide
    has none of its own."""
    for part_owner in (slide, slide.slide_layout, slide.slide_layout.slide_master):
        element = part_owner._element
        bg = element.find(f"{P}cSld/{P}bg")
        if bg is None:
            continue
        props = bg.find(P + "bgPr")
        reference = bg.find(P + "bgRef")
        if props is not None:
            solid = props.find(A + "solidFill")
            if solid is not None:
                return style.color(solid) or QColor("white"), None
            gradient = props.find(A + "gradFill")
            if gradient is not None:
                stop = gradient.find(f"{A}gsLst/{A}gs")
                return (style.color(stop[0]) if stop is not None and len(stop) else None) or QColor("white"), None
            blip = props.find(f"{A}blipFill/{A}blip")
            if blip is not None and blip.get(R + "embed"):
                try:
                    picture = part_owner.part.related_part(blip.get(R + "embed")).blob
                    return QColor("white"), picture
                except Exception:
                    return QColor("white"), None
            return QColor("white"), None
        if reference is not None:
            return style.color(reference) or QColor("white"), None
    return style.scheme("bg1"), None


def _read_link(shape):
    """A PowerPoint click action as a Shine Up link, or None."""
    from pptx.enum.action import PP_ACTION
    try:
        action = shape.click_action
        kind = action.action
    except Exception:
        return None
    jumps = {PP_ACTION.NEXT_SLIDE: "next", PP_ACTION.PREVIOUS_SLIDE: "previous",
             PP_ACTION.FIRST_SLIDE: "first", PP_ACTION.LAST_SLIDE: "last"}
    if kind in jumps:
        return {"kind": jumps[kind]}
    try:
        if kind == PP_ACTION.NAMED_SLIDE and action.target_slide is not None:
            return {"kind": "slide", "cue": f"pptx-{action.target_slide.slide_id}"}
        if kind == PP_ACTION.HYPERLINK and action.hyperlink.address:
            from app.slide_links import clean_url
            address = clean_url(action.hyperlink.address)
            return {"kind": "url", "url": address} if address else None
    except Exception:
        return None
    return None


def read_presentation(path, limit=None):
    global _STYLE
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.enum.dml import MSO_FILL_TYPE
    deck = Presentation(path)
    style = _STYLE = DeckStyle(deck)
    # The slides keep the file's own shape (4:3, tall, square ...).
    from app.slide_size import put_size, size_value, slide_size
    shape_of_slides = size_value(deck.slide_width, deck.slide_height)
    slide_w, slide_h = slide_size({"size": shape_of_slides})
    scale = min(slide_w / deck.slide_width, slide_h / deck.slide_height)
    dx = (slide_w - deck.slide_width * scale) / 2
    dy = (slide_h - deck.slide_height * scale) / 2
    pages, warnings = [], []
    shapes = {"RECTANGLE":"rectangle", "ROUNDED_RECTANGLE":"rectangle", "OVAL":"ellipse",
              "ISOSCELES_TRIANGLE":"triangle", "RIGHT_ARROW":"arrow", "STAR_5_POINT":"star",
              "RIGHT_TRIANGLE":"right triangle", "DIAMOND":"diamond", "PARALLELOGRAM":"parallelogram",
              "TRAPEZOID":"trapezoid", "REGULAR_PENTAGON":"pentagon", "HEXAGON":"hexagon", "OCTAGON":"octagon",
              "CHEVRON":"chevron", "CROSS":"plus", "DONUT":"ring", "HEART":"heart", "CLOUD":"cloud",
              "LIGHTNING_BOLT":"lightning", "MOON":"moon", "STAR_4_POINT":"sparkle", "STAR_8_POINT":"burst",
              "ROUNDED_RECTANGULAR_CALLOUT":"speech bubble", "RECTANGULAR_CALLOUT": "speech bubble",
              "SNIP_1_RECTANGLE": "rectangle", "ROUND_1_RECTANGLE": "rectangle", "ROUND_2_SAME_RECTANGLE": "rectangle",
              "PENTAGON": "arrow", "FLOWCHART_PROCESS": "rectangle", "FLOWCHART_ALTERNATE_PROCESS": "rectangle",
              "FLOWCHART_CONNECTOR": "ellipse", "FLOWCHART_DECISION": "diamond", "PLAQUE": "rectangle",
              "LEFT_ARROW": "left arrow", "UP_ARROW": "up arrow", "DOWN_ARROW": "down arrow", "LEFT_RIGHT_ARROW": "two-way arrow",
              "BENT_ARROW": "bent arrow", "U_TURN_ARROW": "u-turn arrow", "MATH_PLUS": "plus", "MATH_MINUS": "minus",
              "MATH_MULTIPLY": "multiply", "MATH_DIVIDE": "divide", "MATH_EQUAL": "equals", "MATH_NOT_EQUAL": "not equal",
              "CUBE": "cube", "CAN": "cylinder", "STAR_10_POINT": "twelve-pointed star", "STAR_12_POINT": "twelve-pointed star",
              "STAR_16_POINT": "twelve-pointed star", "CLOUD_CALLOUT": "thought bubble", "SUN": "sun", "SMILEY_FACE": "smiley",
              "UP_RIBBON": "ribbon", "WAVE": "wave", "NO_SYMBOL": "no symbol", "FOLDED_CORNER": "note", "GEAR_6": "gear", "GEAR_9": "gear"}
    try:
        from pptx.oxml.ns import qn
        line_like = {qn("p:cxnSp")}
    except Exception:
        line_like = set()

    def shape_items(shape, place, slide, effects, inherited=False):
        """Shine Up items for one shape (None: it could not be brought in)."""
        element = shape._element
        try:
            x, y, w, h = place.box(shape.left, shape.top, shape.width, shape.height)
        except Exception:
            return None
        base = dict(x=round(x), y=round(y), w=max(1, round(w)), h=max(1, round(h)), opacity=100, font=32,
                    color=QColor("black"))
        kind = shape.shape_type
        geometry = element.find(f"{P}spPr/{A}prstGeom")
        prst = geometry.get("prst", "") if geometry is not None else ""
        if element.tag in line_like or prst in ("line", "straightConnector1") or prst.startswith(("bentConnector", "curvedConnector")):
            item = _line_item(shape, element, x, y, w, h, scale, style)
            return [item] if item else []
        image = None
        if kind == MSO_SHAPE_TYPE.PICTURE or (kind == MSO_SHAPE_TYPE.PLACEHOLDER and element.tag.endswith("}pic")):
            try:
                image = _picture_bytes(shape)
            except Exception:
                image = None
            if image is None or QImage.fromData(image).isNull():
                return None
            base.update(type="image", path="embedded-" + hashlib.sha256(image).hexdigest(),
                        poster=base64.b64encode(image).decode("ascii"))
            _picture_crop(element, base)
            read_soft_edge(element, base, scale)
            return [base]
        if getattr(shape, "has_chart", False):
            return [base] if read_chart(shape.chart, base, scale) else None
        if getattr(shape, "has_table", False):
            whole = _table_item(shape, x, y, w, h, scale, style)
            return [whole] if whole else _table_items(shape, x, y, w, h, scale, style)
        if not getattr(shape, "has_text_frame", False):
            return None
        code = _own_code(shape, element, x, y, w, h, scale)
        if code:
            return [code]
        name = None
        if kind == MSO_SHAPE_TYPE.AUTO_SHAPE:
            try:
                name = shapes.get(shape.auto_shape_type.name)
                if prst == "pie" and geometry.find(f"{A}avLst/{A}gd") is None:
                    name = "pie"            # other openings are other slices
            except Exception:
                name = None
        icon = _icon_facts(element) if geometry is None else None
        if icon:
            name = "icon"
        elif geometry is None:
            name = _own_shape(element) or name
        else:
            from app.shape_forms import box_from_powerpoint
            left, top, wide, tall = box_from_powerpoint(name, x, y, w, h)
            base.update(x=round(left), y=round(top), w=max(1, round(wide)), h=max(1, round(tall)))
        shape_style = element.find(P + "style")
        props = element.find(P + "spPr")
        explicit_none = props is not None and props.find(A + "noFill") is not None
        has_fill = props is not None and any(props.find(A + t) is not None for t in ("solidFill", "gradFill", "blipFill", "pattFill"))
        # Shapes without a fill of their own take the style's (PowerPoint's blue); text boxes and
        # placeholders without one are see-through.
        styled_fill = (not has_fill and not explicit_none and shape_style is not None and
                       shape_style.find(A + "fillRef") is not None and shape_style.find(A + "fillRef").get("idx", "0") != "0"
                       and not shape.is_placeholder and (element.find(f"{P}nvSpPr/{P}cNvSpPr") is None or element.find(f"{P}nvSpPr/{P}cNvSpPr").get("txBox") not in ("1", "true")))
        see_through = not has_fill and not styled_fill
        line = props.find(A + "ln") if props is not None else None
        line_only = False
        if see_through and name:
            outline = style.color(line.find(A + "solidFill")) if line is not None and line.find(A + "noFill") is None else None
            if outline is None and line is None and shape_style is not None and shape_style.find(A + "lnRef") is not None \
                    and shape_style.find(A + "lnRef").get("idx", "0") != "0" and not shape.is_placeholder:
                outline = style.color(shape_style.find(A + "lnRef"))
            line_only = outline is not None
        text = shape.text_frame.text if shape.has_text_frame else ""
        if see_through and not text.strip() and not line_only:
            return []
        items = []
        item = dict(base)
        if name and (not see_through or line_only):
            if has_fill:
                color = fill_color(shape.fill, "#438DE0")
            else:
                color = style.color(shape_style.find(A + "fillRef")) if styled_fill else QColor("#438DE0")
            item.update(type="shape", shape=name, color=QColor((color or QColor("#438DE0")).name()))
            if color is not None and color.alphaF() < 1:
                item["opacity"] = max(1, round(color.alphaF() * 100))
            if icon:
                item.update(icon)
            elif geometry is not None and shape.auto_shape_type.name in ("ROUNDED_RECTANGLE", "ROUND_2_SAME_RECTANGLE", "FLOWCHART_ALTERNATE_PROCESS"):
                try:
                    item["radius"] = round(max(0.0, min(0.5, float(shape.adjustments[0]))), 4)
                except (IndexError, TypeError, ValueError):
                    item["radius"] = 0.1667
            read_shape_effects(shape, item, scale)
            if "outline_width" not in item and line is None and shape_style is not None and not line_only:
                reference = shape_style.find(A + "lnRef")
                if reference is not None and reference.get("idx", "0") != "0":
                    outline = style.color(reference)
                    if outline is not None:
                        item["outline_width"] = 1
                        item["outline_color"] = outline.name()
            if line_only:
                item["color"] = QColor(item.pop("outline_color", None) or style.color(
                    line.find(A + "solidFill") if line is not None else shape_style.find(A + "lnRef")).name())
                item["effect"] = {"kind": "hollow", "thickness": item.pop("outline_width", 2)}
        elif not text.strip():
            return []
        else:
            item.update(type="text")
            if not see_through and has_fill:
                # A filled text box: the fill becomes a rectangle behind the text.
                back = dict(base, type="shape", shape="rectangle", color=QColor(fill_color(shape.fill, "#ffffff").name()))
                read_shape_effects(shape, back, scale)
                items.append(back)
        if text.strip():
            chain, bodies, style_name = _placeholder_chain(shape, slide) if (shape.is_placeholder and slide is not None) else ([], [], None)
            look = TextLook(style, element, chain, bodies, style_name,
                            shape_style if item["type"] == "shape" else None)
            if item["type"] == "shape":
                caption = dict(item)
                first = read_text(look, shape.text_frame, caption, scale)
                if first:
                    item.update(text=caption["text"], font=first["size"], font_family=first["family"],
                                bold=first["bold"], italic=first["italic"],
                                alignment={"ctr": "center", "r": "right", "l": "left"}.get(first["align"], "center"))
                    if caption.get("runs"):
                        item["runs"] = caption["runs"]
            else:
                first = read_text(look, shape.text_frame, item, scale)
                if first:
                    item.update(font=first["size"], font_family=first["family"], color=QColor(first["color"].name()),
                                bold=first["bold"], italic=first["italic"], underline=first["underline"],
                                alignment={"ctr": "center", "r": "right", "just": "left"}.get(first["align"], "left"))
                    if first["color"].alphaF() < 1:
                        item["opacity"] = max(1, round(first["color"].alphaF() * 100))
                    if first.get("line") and abs(first["line"] - 1) > .05:
                        item["line_spacing"] = round((first["line"] - 1) * first["size"] * 1.2, 1)
                    # The frame's inner margins and its top / middle / bottom anchoring.
                    left = int(look.body("lIns", "91440")) * scale
                    right = int(look.body("rIns", "91440")) * scale
                    top = int(look.body("tIns", "45720")) * scale
                    bottom = int(look.body("bIns", "45720")) * scale
                    inner_w = max(1.0, w - left - right)
                    inner_h = max(1.0, h - top - bottom)
                    used = _text_height(item["text"], item["font_family"], item["font"], item["bold"], item["italic"], inner_w)
                    used *= (first.get("line") or 1.0) if first.get("line", 1) > 1 else 1.0
                    anchor = look.body("anchor", "t")
                    shift = 0.0
                    if used < inner_h:
                        shift = (inner_h - used) / 2 if anchor == "ctr" else (inner_h - used) if anchor == "b" else 0.0
                    item.update(x=round(x + left, 2), y=round(y + top + shift, 2), w=round(inner_w, 2),
                                h=round(max(used, min(inner_h, used if anchor != "t" else inner_h)), 2))
                    if shape.rotation:
                        item["rotation"] = round((float(shape.rotation) + 180) % 360 - 180, 1)
        effect = effects.get(str(shape.shape_id)) if effects else None
        if isinstance(effect, dict):
            item.update(effect)
        elif effect:
            item["entry_effect"] = effect
        items.append(item)
        return items

    for number, slide in enumerate(deck.slides, 1):
        if limit and number > limit:
            break
        try:
            style.use_master(slide.slide_layout.slide_master)
        except Exception:
            pass
        items = []
        background, picture = _background(slide, style)
        page = dict(background=QColor(background.name()), items=items, cue_id=f"pptx-{slide.slide_id}")
        if picture is not None and not QImage.fromData(picture).isNull():
            page["background_image"] = base64.b64encode(picture).decode("ascii")
        transition = read_transition(slide._element)
        if transition:
            page["transition"] = transition
        if slide._element.get("show") in ("0", "false"):
            page["skipped"] = True
        try:
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text if slide.notes_slide.notes_text_frame else ""
                if notes.strip():
                    page["speaker_notes"] = notes
        except Exception:
            pass
        effects = {}
        for timeline in slide._element.xpath(".//p:cTn[@presetClass='entr']"):
            targets = timeline.xpath(".//p:spTgt/@spid", namespaces=NS)
            effects.update(dict.fromkeys(targets, entrance_effect(timeline)))
        try:
            timed = read_entrances(slide._element)
        except Exception:
            timed = {}
        effects = {spid: timed.get(spid, effect) for spid, effect in effects.items()}
        # Objects with only an emphasis, exit or motion path (no entrance) keep those too.
        effects.update({spid: fields for spid, fields in timed.items() if spid not in effects})
        partial = bool(slide._element.xpath(".//p:timing"))
        place = Place(scale, dx, dy)
        # What the layout and master draw on every slide (logos, bars, frames) comes first.
        layout, master = slide.slide_layout, slide.slide_layout.slide_master
        show_master = slide._element.get("showMasterSp") not in ("0", "false")
        decorations = []
        if show_master and layout._element.get("showMasterSp") not in ("0", "false"):
            decorations.append(master)
        if show_master:
            decorations.append(layout)
        for owner in decorations:
            for shape, where in _walk(owner.shapes, place):
                try:
                    if shape.is_placeholder:
                        continue
                    found = shape_items(shape, where, None, None, inherited=True)
                except Exception:
                    found = None
                for item in found or []:
                    items.append(item)
        for shape, where in _walk(slide.shapes, place):
            try:
                found = shape_items(shape, where, slide, effects)
                link = _read_link(shape)
                if link and found:
                    for item in found:
                        item["link"] = dict(link)
            except Exception:
                if os.environ.get("SHINEUP_DEBUG_IMPORT"):
                    import traceback
                    traceback.print_exc()
                found = None
            if found is None:
                partial = True
                continue
            items.extend(found)
        pages.append(page)
        if partial:
            warnings.append(str(number))
    _STYLE = None
    for page in pages:
        put_size(page, shape_of_slides)
    return pages, warnings
