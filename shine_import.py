"""Convert supported slide content into Shine Up editor pages."""
import base64
import hashlib
import os
import copy
import math
import re
from pathlib import Path
from PySide6.QtGui import QColor, QImage

# Animation elements are plain XML to python-pptx, so their searches name the namespace.
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main"}


def _scatter_rows(entries):
    """A scatter chart's dots as rows: (names, places along the bottom, heights of each series)."""
    C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"

    def numbers(entry, name):
        node = entry._element.find(f"{C}{name}")
        return {int(pt.get("idx")): float(pt.find(f"{C}v").text) for pt in node.iter(f"{C}pt")} if node is not None else {}

    sets = []
    for entry in entries:
        across, up = numbers(entry, "xVal"), numbers(entry, "yVal")
        sets.append([(across.get(n, n + 1.0), up[n]) for n in sorted(up)])
    if sets and all([x for x, _y in dots] == [x for x, _y in sets[0]] for dots in sets):
        across, ups = [x for x, _y in sets[0]], [[y for _x, y in dots] for dots in sets]
    else:
        across, ups = [], [[] for _ in sets]
        for s, dots in enumerate(sets):
            for x, y in dots:
                across.append(x)
                for other, column in enumerate(ups):
                    column.append(y if other == s else None)
    return [str(n + 1) for n in range(len(across))], across, ups


CHART = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


def _flat_chart(chart):
    """A 3D chart as the flat one of its kind."""
    from lxml import etree
    from pptx.chart.chart import Chart
    from pptx.oxml import parse_xml
    text = etree.tostring(chart._chartSpace, encoding="unicode")
    flat = re.sub(r"(</?(?:\w+:)?)(?:(pie|bar|line|area)3D|ofPie)Chart\b", lambda m: f"{m.group(1)}{m.group(2) or 'pie'}Chart", text)
    return chart if flat == text else Chart(parse_xml(flat), chart.part)


def _chart_ramp(chart, count):
    """The colours of a chart style that is grey or of one colour (c:style 1, 3 to 8 and their darker kin), or None."""
    node = next((node for node in chart._chartSpace.iter(CHART + "style")), None)
    try:
        number = (int(node.get("val")) - 1) % 8 if node is not None else 1
    except (TypeError, ValueError):
        number = 1
    if number == 1 or _STYLE is None:
        return None
    if number == 0:
        whole, low, high = QColor("#808080"), .30, .75
    else:
        whole = _STYLE.scheme(f"accent{number - 1}")
        low, high = max(.18, whole.lightnessF() * .62), min(.86, whole.lightnessF() * 1.35)
    hue, sat = max(0.0, whole.hslHueF()), whole.hslSaturationF()
    return [QColor.fromHslF(hue, sat, low + (high - low) * n / max(1, count - 1) if count > 1 else (low + high) / 2).name() for n in range(count)]


def _series_color(look, place, ramp=None):
    """A series' own colour, or the one the presentation's theme gives it."""
    found = None
    if look is not None and _STYLE is not None:
        fill = next((node for node in look if node.tag in (A + "solidFill", A + "gradFill")), None)
        if fill is not None:
            found = _STYLE.color(fill) if fill.tag == A + "solidFill" else (_STYLE.blend(fill)[1] or [None])[0]
    if found is None and _STYLE is None and look is not None and look.find(f"{A}solidFill/{A}srgbClr") is not None:
        found = QColor("#" + look.find(f"{A}solidFill/{A}srgbClr").get("val"))
    if found is None and ramp:
        return ramp[place % len(ramp)]
    if found is None and _STYLE is not None:
        found = _STYLE.scheme(f"accent{place % 6 + 1}")
    return found.name() if found is not None else "#4472c4"


def read_chart(chart, item, scale):
    """PowerPoint's own charts become editable Shine Up charts."""
    from pptx.enum.chart import XL_CHART_TYPE as T
    from pptx.enum.dml import MSO_COLOR_TYPE
    from app.charts import DEFAULT_COLORS
    chart = _flat_chart(chart)
    kinds = {T.BAR_STACKED_100: "stacked_bar", T.LINE_STACKED: "line", T.LINE_MARKERS_STACKED: "line", T.LINE_STACKED_100: "line",
             T.LINE_MARKERS_STACKED_100: "line", T.AREA_STACKED_100: "stacked_area", T.COLUMN_CLUSTERED: "column", T.COLUMN_STACKED: "stacked", T.COLUMN_STACKED_100: "percent", T.BAR_CLUSTERED: "bar",
             T.BAR_STACKED: "stacked_bar", T.AREA: "area", T.AREA_STACKED: "stacked_area", T.RADAR: "radar",
             T.RADAR_MARKERS: "radar", T.RADAR_FILLED: "radar", T.XY_SCATTER: "scatter", T.XY_SCATTER_LINES_NO_MARKERS: "scatter",
             T.XY_SCATTER_LINES: "scatter", T.XY_SCATTER_SMOOTH: "scatter", T.XY_SCATTER_SMOOTH_NO_MARKERS: "scatter", T.LINE: "line", T.LINE_MARKERS: "line", T.PIE: "pie",
             T.PIE_EXPLODED: "pie", T.DOUGHNUT: "donut", T.DOUGHNUT_EXPLODED: "donut"}
    try:
        kind = kinds.get(chart.chart_type)
        plot = chart.plots[0]
        labels = [str(c) for c in plot.categories]
        entries = list(plot.series)
        if len(chart.plots) == 2 and kind == "column" and len(list(chart.plots[1].series)) == 1 and type(chart.plots[1]).__name__ == "LinePlot":
            kind = "combo"
            entries += list(chart.plots[1].series)
        if kind == "scatter":
            labels, across, ups = _scatter_rows(entries)
    except Exception:
        return False
    if kind is None or not labels:
        return False
    series, colors, ramp = [], [], _chart_ramp(chart, len(entries))
    if kind == "scatter":
        name = ""
        try:
            axis = chart.category_axis
            name = axis.axis_title.text_frame.text if axis.has_title else ""
        except Exception:
            pass
        series.append({"name": name, "values": across})
    for place, entry in enumerate(entries):
        series.append({"name": str(entry.name or "").strip(), "values": ups[place] if kind == "scatter" else
                       [None if v is None else float(v) for v in entry.values]})
        lined = kind in ("line", "radar") or kind == "combo" and place == len(entries) - 1
        look = entry._element.find(CHART + "spPr") if kind != "scatter" else entry._element.find(f"{CHART}marker/{CHART}spPr")
        if lined and look is not None:
            look = look.find(A + "ln")
        colors.append(_series_color(look, place, ramp))
    if kind in ("pie", "donut") and plot.series:
        spots = {int(node.find(CHART + "idx").get("val")): node.find(CHART + "spPr") for node in plot.series[0]._element.findall(CHART + "dPt")}
        whole = plot.series[0]._element.find(CHART + "spPr")
        colors = [_series_color(spots.get(point, whole), point, _chart_ramp(chart, len(labels))) for point in range(len(labels))]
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
                show_values=kind == "radar" or kind != "scatter" and bool(plot.has_data_labels), show_legend=bool(chart.has_legend))
    return True


A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _xml_color(node):
    """Hex colour and alpha (0-1) of an a:srgbClr child, or (None, 1)."""
    if node is None:
        return None, 1.0
    rgb = node.find(A + "srgbClr")
    if rgb is None:
        color = next((c for c in (_STYLE.color(child) for child in node) if c is not None), None) if _STYLE is not None else None
        return (color.name(), color.alphaF()) if color is not None else (None, 1.0)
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
    if parts and parts[0] == "shine-formula":
        from app.formula import empty, tidy
        words = tidy(about.get("title").partition("/")[2])
        return None if empty(words) else {"shape": "formula", "formula": words}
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


def read_shape_effects(shape, item, scale, themed=None):
    """Shadow or glow (its own or its theme's), rotation and mirroring of an auto shape."""
    sppr = shape._element.spPr
    read_soft_edge(shape._element, item, scale)
    effects = sppr.find(A + "effectLst")
    if effects is None and themed and themed[0] is not None:
        effects = themed[0].find(A + "effectLst")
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
    # What waits for an object to be clicked lies in sequences of its own, after the slide's.
    for click in (_xpath(element, ".//p:seq/p:cTn[@nodeType='mainSeq']/p:childTnLst/p:par")
                  + _xpath(element, ".//p:seq/p:cTn[@nodeType='interactiveSeq']/p:childTnLst/p:par")):
        clicked = (_xpath(click, "ancestor::p:cTn[@nodeType='interactiveSeq'][1]/p:stCondLst/p:cond[@evt='onClick']/p:tgtEl/p:spTgt/@spid")
                   or [None])[0]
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
            if clicked is not None and previous is None:
                fields[prefix + "start"], fields[prefix + "trigger"] = "object", clicked      # a shape's number: see find_triggers
                delay = start
            elif timeline.get("nodeType") == "clickEffect":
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


def find_triggers(items, shapes):
    """Animations that wait for a click on a shape get the object made from it; without one they come on the next click."""
    from app.entrances import name_trigger, set_trigger, trigger_uid
    for item in items:
        for anim in [None, *item.get("anims", [])]:
            number = trigger_uid(item, anim)
            if number is None:
                continue
            chosen = shapes.get(number)
            set_trigger(item, anim, name_trigger(items, chosen) if chosen is not None else None)
            if chosen is None:
                (item if anim is None else anim)["entry_start" if anim is None else "start"] = "click"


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
            pro = {"prism": "cube", "cube": "cube", "flip": "card", "switch": "card", "ferris": "gallery", "conveyor": "gallery", "honeycomb": "shatter", "glitter": "dissolve",
                   "pageCurlDouble": "page", "pageCurlSingle": "page",
                   "shred": "shatter", "fracture": "shatter", "crush": "shatter", "flash": "flash", "gallery": "gallery"}
            if name == "morph":
                return "morph"
            if name in pro:
                return pro[name]
            if name == "prstTrans":
                return pro.get(child.get("prst", ""), "fade")
            plain = {"wipe": "wipe", "split": "split", "circle": "circle", "diamond": "diamond", "plus": "plus", "wheel": "clock", "wheelReverse": "clock",
                     "wedge": "wedge", "strips": "strips", "blinds": "blinds", "randomBar": "bars", "comb": "comb", "checker": "checker",
                     "dissolve": "dissolve", "doors": "doors", "window": "doors", "random": "fade", "reveal": "wipe"}
            if name in plain:
                return plain[name]
            if name == "fade" and child.get("thruBlk") in ("1", "true"):
                return "black"
            if name == "push":
                return "rise" if direction == "u" else "push"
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
        self._themes, self.theme, self.paper = {}, None, QColor("#ffffff")
        self.tables = {}
        try:
            for relation in deck.part.rels.values():
                if relation.reltype.endswith("/tableStyles"):
                    for node in etree.fromstring(relation.target_part.blob):
                        self.tables[node.get("styleId")] = node
        except Exception:
            pass
        try:
            master = deck.slide_masters[0]
            self.use_master(master)
        except Exception:
            pass

    def use_master(self, master, owners=()):
        from lxml import etree
        key = id(master.part)
        if key not in self._themes:
            colors, fonts, theme = {}, {"major": "Arial", "minor": "Arial"}, None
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
            self._themes[key] = (colors, fonts, mapping, theme)
        self.colors, self.fonts, self.color_map, self.theme = self._themes[key]
        for owner in owners:                        # a slide, or its layout, that swaps light and dark
            other = owner._element.find(f"{P}clrMapOvr/{A}overrideClrMapping")
            if other is not None:
                self.color_map = {**self.color_map, **dict(other.attrib)}
                break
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

    def look(self, table, reference):
        """(What the theme draws for a shape's style, the colour it is drawn in), either may be None."""
        from app.pptx_parts import theme_look
        try:
            number = int(reference.get("idx", "0"))
        except (AttributeError, ValueError):
            return None, None
        return theme_look(self.theme, table, number), self.color(reference)

    def blend(self, node, base=None):
        """A gradient's (kind, colours, angle)."""
        stops = sorted(node.findall(f"{A}gsLst/{A}gs"), key=lambda stop: int(stop.get("pos", "0")))
        colors = [color for color in (self.color(stop[0], base) if len(stop) else None for stop in stops) if color is not None]
        lin = node.find(A + "lin")
        return ("radial" if node.find(A + "path") is not None else "linear"), colors, \
            round(int(lin.get("ang", "0")) / 60000) % 360 if lin is not None else 0

    def text_font(self, face):
        if not face:
            return None
        if face.startswith("+mj"):
            return self.fonts.get("major")
        if face.startswith("+mn"):
            return self.fonts.get("minor")
        return face


def _in_light(color, change):
    """tint and shade count in light itself, not in the numbers a screen is given."""
    def one(value):
        value = value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4
        value = max(0.0, min(1.0, change(value)))
        return value * 12.92 if value <= .0031308 else 1.055 * value ** (1 / 2.4) - .055
    return QColor.fromRgbF(*(max(0.0, min(1.0, one(part))) for part in (color.redF(), color.greenF(), color.blueF())))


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
        elif name == "hueOff":
            hue = (max(0.0, hue) + value * 100000 / 21600000) % 1
        elif name == "satOff":
            sat += value
        elif name == "alphaOff":
            alpha += value
            continue
        elif name == "lumOff":
            light += value
        elif name == "satMod":
            sat *= value
        elif name in ("tint", "shade"):
            now = QColor.fromHslF(max(0.0, hue), max(0.0, min(1.0, sat)), max(0.0, min(1.0, light)))
            now = _in_light(now, (lambda v: v * value + 1 - value) if name == "tint" else (lambda v: v * value))
            hue, sat, light = now.hslHueF(), now.hslSaturationF(), now.lightnessF()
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
        self.near = len(self.chain)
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
        self.font_scale, self.line_cut = 1.0, 0.0
        for props in self.body_props:
            fit = props.find(A + "normAutofit")
            if fit is not None:
                self.font_scale = int(fit.get("fontScale", "100000").rstrip("%")) / 100000
                self.line_cut = int(fit.get("lnSpcReduction", "0").rstrip("%")) / 100000
                break

    def body(self, name, default):
        for props in self.body_props:
            if props.get(name) is not None:
                return props.get(name)
        return default

    def level_props(self, level, near=False):
        """What the words' level says, the nearest first; `near`: only the shape and what it is placed in, not what every text has."""
        for lst in self.chain[:self.near] if near else self.chain:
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

    def run_defaults(self, level, near=False):
        """Where a run's unset properties come from: the paragraph's own a:defRPr (deck generators
        such as python-pptx's paragraph.font write it there), then the list styles."""
        if self.paragraph_defaults is not None:
            yield self.paragraph_defaults
        for node in self.level_props(level, near):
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

    def run_child(self, rpr, level, tag, near=False):
        if rpr is not None and rpr.find(A + tag) is not None:
            return rpr.find(A + tag)
        for defaults in self.run_defaults(level, near):
            if defaults.find(A + tag) is not None:
                return defaults.find(A + tag)
        return None

    def run_look(self, rpr, level, scale):
        size = self.run_value(rpr, level, "sz")
        size = (int(size) / 100 if size else 18.0) * self.font_scale
        fill = self.run_child(rpr, level, "solidFill", self.shape_color is not None)
        color = self.style.color(fill) if fill is not None else None
        for node in ([rpr] if rpr is not None else []) + list(self.run_defaults(level)):       # a blend is shown as the colour in its middle
            if node.find(A + "solidFill") is not None:
                break
            if node.find(A + "gradFill") is not None:
                blend = self.style.blend(node.find(A + "gradFill"))[1]
                color = blend[len(blend) // 2] if blend else color
                break
        if color is None:
            color = self.shape_color or self.style.scheme("tx1")
        linked = rpr is not None and rpr.find(A + "hlinkClick") is not None and bool(rpr.find(A + "hlinkClick").get(R + "id"))
        if linked:
            color = self.style.scheme("hlink")
        latin = self.run_child(rpr, level, "latin")
        family = self.style.text_font(latin.get("typeface") if latin is not None else None) or self.style.fonts.get("minor")
        bold = self.run_value(rpr, level, "b") in ("1", "true")
        italic = self.run_value(rpr, level, "i") in ("1", "true")
        underline = linked or (self.run_value(rpr, level, "u") or "none") != "none"
        edge = self.run_child(rpr, level, "ln")
        edge_color = self.style.color(edge.find(A + "solidFill")) if edge is not None else None
        try:
            spread = int(self.run_value(rpr, level, "spc") or "0") / 100 * EMU_PER_PT * scale
        except ValueError:
            spread = 0
        raised = self.run_value(rpr, level, "baseline") or "0"
        raised = float(raised.rstrip("%")) if raised.rstrip("%").lstrip("-").replace(".", "", 1).isdigit() else 0
        return {"size": max(1, round(size * EMU_PER_PT * scale)), "color": color, "family": family or "Segoe UI",
                "script": "up" if raised > 0 else "down" if raised < 0 else "",
                "told": rpr is not None and rpr.find(A + "solidFill") is not None, "bold": bold, "italic": italic, "underline": underline, "caps": self.run_value(rpr, level, "cap") == "all",
                "strikeout": (self.run_value(rpr, level, "strike") or "noStrike") != "noStrike", "spread": round(spread, 1),
                "edge": (edge_color.name(), max(.5, round(int(edge.get("w", "9525")) * scale, 1))) if edge_color is not None else None}


def _small_capitals(look, level, piece, rpr):
    """Small capitals: capitals, those written small at four fifths of the size."""
    if look.run_value(rpr, level, "cap") != "small":
        return [(piece, rpr)]
    out = []
    for small, part in ((bool(m.group(1)), m.group(0)) for m in re.finditer(r"([^\W\d_A-ZÀ-ÖØ-ÞĞİŞ]+)|(?:[\W\d_A-ZÀ-ÖØ-ÞĞİŞ]+)", piece)):
        props = copy.deepcopy(rpr) if rpr is not None else None
        if props is None:
            from lxml import etree
            props = etree.Element(A + "rPr")
        props.set("cap", "all")
        if small:
            size = look.run_value(rpr, level, "sz")
            props.set("sz", str(round(int(size or 1800) * .8)))
        out.append((part, props))
    return out


def _paragraph_gap(look, ppr, level, size, scale):
    """The room above a paragraph (what PowerPoint calls Before and After), in slide units."""
    room = 0.0
    for name in ("spcBef", "spcAft"):
        node = look.paragraph_child(ppr, level, (name,))
        points = node.find(A + "spcPts") if node is not None else None
        share = node.find(A + "spcPct") if node is not None else None
        if points is not None:
            room += int(points.get("val", "0")) / 100 * EMU_PER_PT * scale
        elif share is not None:
            room += int(share.get("val", "0").rstrip("%")) / 100000 * size * 1.2
    return round(room * look.font_scale, 1)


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
        if listed[-1][0]:
            margin, hang = (float(look.paragraph_value(ppr, level, name, "0")) * scale for name in ("marL", "indent"))
            listed[-1][0]["indent"] = [max(0, margin), max(0, -hang)]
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
        pieces = [part for piece in _tidy_raw_breaks(pieces) for part in _small_capitals(look, level, *piece)]
        for piece, rpr in pieces:
            if not piece:
                continue
            style = look.run_look(rpr, level, scale)
            if style["caps"]:
                if (rpr is not None and rpr.get("lang", "") or "")[:2] in ("tr", "az"):
                    piece = piece.replace("i", "İ")
                piece = piece.upper()
            if first is None:
                first = style
                first["align"] = look.paragraph_value(ppr, level, "algn", "l")
                spacing = look.paragraph_child(ppr, level, ("lnSpc",))
                pct = spacing.find(A + "spcPct") if spacing is not None else None
                if pct is not None:
                    first["line"] = int(pct.get("val", "100000").rstrip("%")) / 100000
                exact = spacing.find(A + "spcPts") if spacing is not None else None
                if exact is not None:
                    first["line"] = int(exact.get("val", "0")) / 100 * EMU_PER_PT * scale / (first["size"] * 1.2)
                if look.line_cut:
                    first["line"] = max(.5, first.get("line", 1) - look.line_cut)
            if number and "apart" not in first:
                first["apart"] = _paragraph_gap(look, ppr, level, style["size"], scale)
            looks.append((position, position + len(piece), style))
            text.append(piece)
            position += len(piece)
    item["text"] = "".join(text)
    if first and any(node.tag == A + "br" for para in frame.paragraphs for node in para._p) and not any(value for value, _at in listed):
        first.pop("apart", None)              # lines broken within a paragraph stand close
    # Bullets and numbers as a real list (see app/lists.py), not as marks typed into the text.
    from app.lists import store
    for value, _at in listed:
        if value and first:
            value["indent"] = [part / first["size"] for part in value["indent"]]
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
        if style["script"]:
            differs["script"] = style["script"]
        for key in ("underline", "strikeout"):
            if style[key] != first[key]:
                differs[key] = style[key]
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
        from app.lists import LEVEL_BULLETS
        if char != LEVEL_BULLETS[level % len(LEVEL_BULLETS)]:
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

    def __init__(self, scale, dx, dy, sx=1.0, sy=1.0, ox=0.0, oy=0.0, turns=(), group=None):
        self.scale, self.dx, self.dy = scale, dx, dy
        self.turns, self.group = turns, group          # what the groups around it do to it, the nearest first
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
        turn = int(xfrm.get("rot", "0")) / 60000 % 360
        mirrored = xfrm.get("flipH") in ("1", "true"), xfrm.get("flipV") in ("1", "true")
        turns = self.turns
        if turn or any(mirrored):
            x, y, w, h = self.box(*off, *ext)
            turns = ((x + w / 2, y + h / 2, turn, *mirrored), *turns)
        # child -> group parent: off + (c - chOff) * k ; then this place's own mapping.
        return Place(self.scale, self.dx, self.dy, self.sx * kx, self.sy * ky,
                     self.ox + self.sx * (off[0] - ch_off[0] * kx), self.oy + self.sy * (off[1] - ch_off[1] * ky),
                     turns, self.group or f"pptx-{group.shape_id}-{id(group._element) % 99991}")

    def turned(self, items):
        """The objects as the turned and mirrored groups around them show them."""
        for x, y, turn, across, down in self.turns:
            for item in items:
                _turn_item(item, x, y, turn, across, down)
        return items


def _turn_item(item, x, y, turn, across=False, down=False):
    """Mirrors and turns an object about a point."""
    cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))

    def moved(px, py):
        px, py = (x - px if across else px - x), (y - py if down else py - y)
        return x + px * cos - py * sin, y + px * sin + py * cos
    if item["type"] == "line":
        points = [moved(item["x"] + nx * item["w"], item["y"] + ny * item["h"]) for nx, ny in item["nodes"]]
        left, top = min(p[0] for p in points), min(p[1] for p in points)
        w, h = max(1.0, max(p[0] for p in points) - left), max(1.0, max(p[1] for p in points) - top)
        item.update(x=left, y=top, w=w, h=h, nodes=[((px - left) / w, (py - top) / h) for px, py in points])
        return
    cx, cy = moved(item["x"] + item["w"] / 2, item["y"] + item["h"] / 2)
    item["x"], item["y"] = round(cx - item["w"] / 2, 2), round(cy - item["h"] / 2, 2)
    angle = float(item.get("rotation", 0) or 0)
    if across != down:
        angle = -angle
    angle = round((angle + turn + 180) % 360 - 180, 1)
    if angle:
        item["rotation"] = angle
    else:
        item.pop("rotation", None)
    for key, now in (("flip_h", across), ("flip_v", down)):
        if now and item["type"] == "shape":
            item[key] = not item.get(key)
        elif now and item["type"] == "image" and item.get("poster") and not item.get("path", "").endswith(".mp4"):
            _mirror_picture(item, key == "flip_h")


def _mirror_picture(item, across):
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    image = QImage.fromData(base64.b64decode(item["poster"]))
    image = image.flipped(Qt.Orientation.Horizontal if across else Qt.Orientation.Vertical)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if image.isNull() or not image.save(buffer, "PNG"):
        return
    data = bytes(buffer.data())
    item.update(path="embedded-" + hashlib.sha256(data).hexdigest(), poster=base64.b64encode(data).decode("ascii"))
    if item.get("crop"):
        left, top, right, bottom = item["crop"]
        item["crop"] = [right, top, left, bottom] if across else [left, bottom, right, top]
    if item.get("outline_path"):
        item["outline_path"] = _mirror_outline(item["outline_path"], across)


def _mirror_outline(text, across):
    out, count = [], 0
    for word in text.split():
        if word in "MLCZ":
            count = 0
            out.append(word)
        else:
            out.append(f"{1 - float(word):.5g}" if (count % 2 == 0) == across else word)
            count += 1
    return " ".join(out)


def _walk(shapes, place):
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    for shape in shapes:
        try:
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                own = next((node for node in shape._element.find(P + "grpSpPr") if node.tag.endswith("Fill")), None)
                for node in list(shape._element.iter(A + "grpFill")) if own is not None else ():
                    if node.getparent().tag.endswith("spPr"):
                        node.getparent().replace(node, copy.deepcopy(own))
                yield from _walk(shape.shapes, place.inside(shape))
                continue
            if shape._element.tag.endswith("}graphicFrame"):
                from app.pptx_parts import smart_art
                drawn = smart_art(shape)
                if drawn is not None:
                    yield from _walk(drawn.shapes, place.inside(drawn))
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
    drawn = _drawn_outline(element, item["w"], item["h"], shape)
    if drawn:
        item.update(crop_shape="outline", outline_path=drawn[0])
    elif shape:
        item["crop_shape"] = shape


def _picture_item(base, image):
    item = dict(base, type="image")
    if image is not None:
        item.update(path="embedded-" + hashlib.sha256(image).hexdigest(), poster=base64.b64encode(image).decode("ascii"))
    return item


def _fill_crop(fill, item):
    """How a picture lies in the shape it fills: its own crop, and the room or overhang the shape gives it."""
    def sides(node):
        try:
            return [int(node.get(key, "0")) / 100000 for key in ("l", "t", "r", "b")] if node is not None else [0, 0, 0, 0]
        except ValueError:
            return [0, 0, 0, 0]
    cut, room = sides(fill.find(A + "srcRect")), sides(fill.find(f"{A}stretch/{A}fillRect"))
    wide, tall = 1 - room[0] - room[2], 1 - room[1] - room[3]
    if wide <= .02 or tall <= .02:
        return
    shown_w, shown_h = 1 - cut[0] - cut[2], 1 - cut[1] - cut[3]
    crop = [cut[0] - room[0] / wide * shown_w, cut[1] - room[1] / tall * shown_h, cut[2] - room[2] / wide * shown_w, cut[3] - room[3] / tall * shown_h]
    if any(abs(value) > 1e-4 for value in crop) and 1 - crop[0] - crop[2] > .02 and 1 - crop[1] - crop[3] > .02:
        item["crop"] = [round(value, 5) for value in crop]


def _edge_of(picture, color, width):
    """A picture's border, as an open shape over it."""
    edge = {key: picture[key] for key in ("x", "y", "w", "h", "rotation", "outline_path") if key in picture}
    kind = picture.get("crop_shape") or "rectangle"
    if kind == "rounded rectangle":
        kind, edge["radius"] = "rectangle", .16667
    return {**edge, "type": "shape", "shape": kind, "font": 32, "opacity": 100, "color": QColor(color.name()),
            "effect": {"kind": "hollow", "thickness": width}}


def _word_link(shape):
    """The address the words lead to, when they all lead to one."""
    from app.slide_links import clean_url
    found = {run.hyperlink.address for part in shape.text_frame.paragraphs for run in part.runs if run.hyperlink.address}
    address = clean_url(found.pop()) if len(found) == 1 else None
    return {"kind": "url", "url": address} if address else None


def _measures(geometry):
    found = {}
    for guide in geometry.findall(f"{A}avLst/{A}gd") if geometry is not None else ():
        words = guide.get("fmla", "").split()
        if len(words) == 2 and words[0] == "val":
            try:
                found[guide.get("name", "")] = float(words[1])
            except ValueError:
                pass
    return found


def _drawn_outline(element, w, h, name):
    """(outline, filled) of a shape PowerPoint draws in a way Shine Up's own ("name", or None) does not; None when it is the same."""
    from app.preset_shapes import OPEN, custom_path, preset_path, same_drawing, to_text
    from shine_export import NATIVE_ADJUSTMENTS
    custom = element.find(f"{P}spPr/{A}custGeom")
    if custom is not None:
        found = custom_path(custom, w, h)
        return (to_text(found[0], w, h), found[1]) if found else None
    geometry = element.find(f"{P}spPr/{A}prstGeom")
    kind = geometry.get("prst", "") if geometry is not None else ""
    if kind in ("", "rect", "ellipse", "roundRect", "flowChartAlternateProcess"):
        return None
    measures = _measures(geometry)
    if name:
        own = NATIVE_ADJUSTMENTS.get(name)
        if own is not None:
            others = {2: "hf", 3: "vf"} if kind == "star5" else {}
            written = [measures.get(f"adj{n}", measures.get(others.get(n, "adj"))) for n in range(1, len(own) + 1)]
            if all(value is not None and abs(value - mine * 100000) < 150 for value, mine in zip(written, own)):
                return None
        elif name in ("trapezoid", "chevron") or same_drawing(kind, name, w, h, measures):
            return None
    path = preset_path(kind, measures, w, h)
    return (to_text(path, w, h), kind not in OPEN) if path is not None else None


def _hold(item, about):
    """The object's box around its whole outline (a speech bubble's tip hangs outside), its words where they were."""
    from app.preset_shapes import _unit
    edge = _unit(item["outline_path"]).controlPointRect() if item["type"] == "shape" else None
    edge = _unit(item["outline_path"]).boundingRect() if edge is not None else None
    if edge is None or edge.width() < .01 or edge.height() < .01 or \
            edge.left() > -.02 and edge.top() > -.02 and edge.right() < 1.02 and edge.bottom() < 1.02:
        return
    out, count = [], 0
    for word in item["outline_path"].split():
        if word in "MLCZ":
            count = 0
            out.append(word)
        else:
            value = float(word)
            out.append(f"{(value - edge.left()) / edge.width():.5g}" if count % 2 == 0 else f"{(value - edge.top()) / edge.height():.5g}")
            count += 1
    x, y, w, h = item["x"], item["y"], item["w"], item["h"]
    item.update(outline_path=" ".join(out), x=x + edge.left() * w, y=y + edge.top() * h, w=edge.width() * w, h=edge.height() * h)
    if item.get("text_box"):
        left, top, wide, tall = item["text_box"]
        item["text_box"] = [(left - edge.left()) / edge.width(), (top - edge.top()) / edge.height(), wide / edge.width(), tall / edge.height()]
    turn, across, down = float(item.get("rotation", 0) or 0), item.get("flip_h"), item.get("flip_v")
    dx, dy = item["x"] + item["w"] / 2 - about[0], item["y"] + item["h"] / 2 - about[1]
    dx, dy = -dx if across else dx, -dy if down else dy
    cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    item["x"], item["y"] = about[0] + dx * cos - dy * sin - item["w"] / 2, about[1] + dx * sin + dy * cos - item["h"] / 2


# Where PowerPoint puts the words in a shape: (left, top, width, height) as shares of it.
WORDS = {"ellipse": (.146, .146, .707, .707), "triangle": (.25, .5, .5, .5), "rtTriangle": (.083, .583, .5, .333), "diamond": (.25, .25, .5, .5),
         "flowChartDecision": (.25, .25, .5, .5), "hexagon": (.115, .115, .77, .77), "octagon": (.146, .146, .707, .707), "donut": (.146, .146, .707, .707),
         "heart": (.167, .25, .667, .417), "star5": (.31, .38, .38, .39), "cloud": (.14, .16, .65, .65), "plus": (0, .25, 1, .5),
         "flowChartConnector": (.146, .146, .707, .707), "pentagon": (.15, .2, .7, .8), "wedgeEllipseCallout": (.146, .146, .707, .707),
         "can": (0, .25, 1, .68), "cube": (0, .25, .75, .75), "sun": (.3, .3, .4, .4)}


def _words_place(kind, measures, w, h):
    """(left, top, width, height) of a shape's own room for words, as shares."""
    short, first = min(w, h), measures.get("adj", measures.get("adj1"))
    if kind in ("roundRect", "flowChartAlternateProcess", "wedgeRoundRectCallout"):
        inset = short * min(.5, (first if kind == "roundRect" and first is not None else 16667) / 100000) * .29289
        return inset / w, inset / h, 1 - 2 * inset / w, 1 - 2 * inset / h
    if kind in ("rightArrow", "leftArrow", "upArrow", "downArrow", "leftRightArrow", "upDownArrow", "notchedRightArrow"):
        share = min(1, (measures.get("adj1", 50000)) / 100000)
        return (0, (1 - share) / 2, 1, share) if kind not in ("upArrow", "downArrow", "upDownArrow") else ((1 - share) / 2, 0, share, 1)
    if kind == "chevron":
        cut = min(1, short * (first if first is not None else 50000) / 100000 / w)
        return (cut, 0, 1 - 2 * cut, 1) if cut < .4 else (.1, 0, .8, 1)
    if kind == "homePlate":
        return 0, 0, 1 - min(1, short * (first if first is not None else 50000) / 100000 / w) / 2, 1
    if kind in ("trapezoid", "parallelogram"):
        return .12, .12, .76, .88
    return WORDS.get(kind, (0, 0, 1, 1))


def _connector(geometry):
    """The corners of a bent connector, or points along a curved one, as shares of its box; None for a straight one."""
    name = geometry.get("prst", "") if geometry is not None else ""
    if not name.startswith(("bentConnector", "curvedConnector")):
        return None
    adjust = {key: value / 100000 for key, value in _measures(geometry).items()}
    a, b, c = (adjust.get(f"adj{n}", .5) for n in (1, 2, 3))
    corners = {"2": [(0, 0), (1, 0), (1, 1)], "3": [(0, 0), (a, 0), (a, 1), (1, 1)], "4": [(0, 0), (a, 0), (a, b), (1, b), (1, 1)],
               "5": [(0, 0), (a, 0), (a, b), (c, b), (c, 1), (1, 1)]}.get(name[-1])
    if corners is None or name.startswith("bent"):
        return corners
    # A curved one bends round each corner, from the middle of one side to the middle of the next.
    middles = [corners[0], *(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in zip(corners[1:-2], corners[2:-1])), corners[-1]]
    points = [corners[0]]
    for start, corner, end in zip(middles, corners[1:-1], middles[1:]):
        for step in range(1, 5):
            k = step / 4
            points.append(tuple((1 - k) ** 2 * s + 2 * k * (1 - k) * m + k * k * e for s, m, e in zip(start, corner, end)))
    return points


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
    bends = _connector(geometry)
    if bends:
        nodes = [(1 - px if flip_h else px, 1 - py if flip_v else py) for px, py in bends]
        if arrow_start and not arrow_end:
            nodes.reverse()
        if kind == "straight":
            kind = "curve" if geometry.get("prst").startswith("curved") else "elbow"
            if kind == "curve":
                nodes = [nodes[round(n * (len(nodes) - 1) / 4)] for n in range(5)]
    if color is None and shape_style is None and line is None:
        return None
    if (line is None or line.get("w") is None) and shape_style is not None:
        drawn, _ = style.look("lnStyleLst", shape_style.find(A + "lnRef"))
        width = int(drawn.get("w", "12700")) if drawn is not None else width
    dash = line.find(A + "prstDash") if line is not None else None
    dash_value = dash.get("val", "solid") if dash is not None else "solid"
    made = {"type": "line", "shape": kind, "x": x, "y": y, "w": max(1.0, w), "h": max(1.0, h), "nodes": nodes,
            "thickness": max(1, round(width * scale, 1)), "font": 36, "opacity": round((color.alphaF() if color else 1) * 100),
            "dash": "Dotted" if "dot" in dash_value.lower() and "dash" not in dash_value.lower() else
                    "Dashed" if "dash" in dash_value.lower() else "Solid",
            "color": QColor(color.name()) if color is not None else QColor("#404040")}
    turn = int(xfrm.get("rot", "0")) / 60000 % 360 if xfrm is not None else 0
    if turn:
        _turn_item(made, x + w / 2, y + h / 2, turn)
    return made


def _word_items(look, frame, box, turn, scale):
    """A frame's words as text boxes: one, or one for each column. `turn` is the frame's own; words that run down turn further."""
    from types import SimpleNamespace
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    along = {"vert": 90, "eaVert": 90, "wordArtVert": 90, "mongolianVert": 90, "vert270": -90}.get(look.body("vert", "horz"), 0)
    left, top, right, bottom = (int(look.body(name, usual)) * scale for name, usual in
                                (("lIns", "91440"), ("tIns", "45720"), ("rIns", "91440"), ("bIns", "45720")))
    if along:
        w, h = h, w
        left, top, right, bottom = (top, right, bottom, left) if along == 90 else (bottom, left, top, right)
        x, y = cx - w / 2, cy - h / 2
    x, y, w, h = x + left, y + top, max(1.0, w - left - right), max(1.0, h - top - bottom)
    try:
        columns = max(1, min(9, int(look.body("numCol", "1"))))
        gap = int(look.body("spcCol", "0")) * scale
    except ValueError:
        columns, gap = 1, 0
    wide = max(1.0, (w - gap * (columns - 1)) / columns)

    def made(paragraphs):
        item = {"type": "text", "opacity": 100, "font": 24, "color": QColor("black")}
        first = read_text(look, SimpleNamespace(paragraphs=paragraphs), item, scale)
        if first is None:
            return None, 0
        item.update(font=first["size"], font_family=first["family"], color=QColor(first["color"].name()),
                    bold=first["bold"], italic=first["italic"], underline=first["underline"],
                    alignment={"ctr": "center", "r": "right", "just": "justify", "justLow": "justify", "dist": "justify"}.get(first["align"], "left"))
        if first["strikeout"]:
            item["strikeout"] = True
        if first["spread"]:
            item["letter_spacing"] = first["spread"]
        if first["edge"]:
            item["outline_color"], item["outline_width"] = first["edge"]
        if first["color"].alphaF() < 1:
            item["opacity"] = max(1, round(first["color"].alphaF() * 100))
        line = first.get("line") or 1.0
        if _line_room(line, first):
            item["line_spacing"] = _line_room(line, first)
        if first.get("apart"):
            item["para_spacing"] = first["apart"]
        used = _text_height(item["text"], item["font_family"], item["font"], item["bold"], item["italic"], wide)
        used = used * (line if line > 1 else 1.0) + (first.get("apart") or 0) * item["text"].count("\n")
        return item, used
    parts = [list(frame.paragraphs)]
    if columns > 1:
        parts = _in_columns(look, parts[0], made, h, columns)
    items = []
    for number, paragraphs in enumerate(parts):
        item, used = made(paragraphs)
        if item is None:
            continue
        anchor, shift = look.body("anchor", "t"), 0.0
        if used < h or not along and columns == 1:
            shift = (h - used) / 2 if anchor == "ctr" else h - used if anchor == "b" else 0.0
        at, room = x + number * (wide + gap), wide
        line_wide = _text_width(item)
        if line_wide > room and (look.body("wrap", "square") == "none" or line_wide < room * 1.015 and "\n" not in item["text"]):
            # Lines that never wrap in PowerPoint do not here either.
            more = line_wide + 4 - room
            at -= {"center": more / 2, "right": more}.get(item["alignment"], 0)
            room += more
        item.update(x=round(at, 2), y=round(y + shift, 2), w=round(room, 2), h=round(max(used, h if anchor == "t" else used), 2))
        if turn or along:
            total = turn + along
            dx, dy = item["x"] + item["w"] / 2 - cx, item["y"] + item["h"] / 2 - cy
            cos, sin = math.cos(math.radians(total)), math.sin(math.radians(total))
            item.update(x=round(cx + dx * cos - dy * sin - item["w"] / 2, 2), y=round(cy + dx * sin + dy * cos - item["h"] / 2, 2),
                        rotation=round((total + 180) % 360 - 180, 1))
        items.append(item)
    return items


def _in_columns(look, paragraphs, made, tall, columns):
    """The paragraphs shared out over the columns; one too long for its column goes on in the next, between two words."""
    parts, here, waiting = [], [], list(paragraphs)
    while waiting:
        one = waiting.pop(0)
        if made([*here, one])[1] <= tall + 4 or len(parts) == columns - 1:
            here.append(one)
            continue
        runs = one._p.findall(A + "r")
        words = (runs[0].findtext(A + "t") or "").split(" ") if len(runs) == 1 else []
        fits = 0
        if len(words) > 1:
            low, high = 0, len(words) - 1
            while low < high:
                middle = (low + high + 1) // 2
                low, high = (middle, high) if made([*here, _piece(one, words[:middle])])[1] <= tall + 4 else (low, middle - 1)
            fits = low
        if fits:
            here.append(_piece(one, words[:fits]))
            waiting.insert(0, _piece(one, words[fits:]))
        elif here:
            waiting.insert(0, one)
        else:
            here.append(one)
        parts.append(here)
        here = []
    return [*parts, here] if here else parts


def _piece(paragraph, words):
    from pptx.text.text import _Paragraph
    node = copy.deepcopy(paragraph._p)
    node.find(f"{A}r/{A}t").text = " ".join(words)
    return _Paragraph(node, paragraph._parent)


def _text_width(item):
    """How wide its longest line is, unbroken."""
    from PySide6.QtGui import QFontMetricsF
    from app.font_fallback import qfont
    font = qfont(item["font_family"])
    font.setPixelSize(max(1, round(item["font"])))
    font.setBold(item["bold"])
    font.setItalic(item["italic"])
    metrics = QFontMetricsF(font)
    return max(metrics.horizontalAdvance(line) + len(line) * item.get("letter_spacing", 0) for line in item["text"].split("\n"))


def _cell_lists(cells, spanned):
    """Bullets and numbers in cells: a letter for each line (see app/table_items.py)."""
    found = {}
    for r, row in enumerate(cells):
        for c, cell in enumerate(row):
            if (r, c) in spanned:
                continue
            kinds = ""
            for paragraph in cell.text_frame.paragraphs:
                props = paragraph._p.find(A + "pPr")
                kind = "-" if props is None else "b" if props.find(A + "buChar") is not None else "n" if props.find(A + "buAutoNum") is not None else "-"
                kinds += kind * (paragraph.text.count("\v") + 1)
            if set(kinds) - {"-"}:
                found[f"{r},{c}"] = kinds
    return found


def _cell_sides(cells, spanned):
    from pptx.enum.text import PP_ALIGN
    names, made = {PP_ALIGN.CENTER: "center", PP_ALIGN.RIGHT: "right"}, {}
    for r, row in enumerate(cells):
        for c, cell in enumerate(row):
            side = names.get(cell.text_frame.paragraphs[0].alignment) if (r, c) not in spanned else None
            if side:
                made[f"{r},{c}"] = side
    return made


def _line_room(line, look):
    """What a line spacing of PowerPoint adds to or takes from Shine Up's own, in points; 0 where one can't see it."""
    from app.pptx_parts import line_shares
    ours, usual = line_shares(look["family"])
    more = line * usual - ours
    return round(more * look["size"], 1) if abs(more) > .05 else 0


def _row_heights(table):
    """The rows' heights; one written lower than its words need stands as high as they do, as PowerPoint shows it."""
    out = []
    for row in table.rows:
        need = 0
        for at, (cell, column) in enumerate(zip(row.cells, table.columns)):
            if cell.is_spanned or cell.is_merge_origin and cell.span_height > 1 or not cell.text_frame.text.strip():
                continue
            node = next((node for node in cell._tc.iter(A + "rPr", A + "endParaRPr") if node.get("sz")), None)
            size = int(node.get("sz")) / 100 if node is not None else 18
            wide = sum(one.width for one in list(table.columns)[at:at + cell.span_width]) if cell.is_merge_origin else column.width
            room = (wide - (cell.margin_left or 0) - (cell.margin_right or 0)) / EMU_PER_PT
            tall = _text_height(cell.text_frame.text, "Calibri", size, False, False, max(size, room))
            need = max(need, round(tall * EMU_PER_PT) + (cell.margin_top or 0) + (cell.margin_bottom or 0))
        out.append(max(row.height, need))
    return out


def _table_item(shape, x, y, w, h, scale, style):
    """A PowerPoint table as one Shine Up table, merged cells included; None when it is too big
    (then it comes in cell by cell, see _table_items)."""
    table = shape.table
    rows, cols = len(table.rows), len(table.columns)
    if not rows or not cols or rows > 50 or cols > 20:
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
    heights = _row_heights(table)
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
    if fills:
        fills = {(r, c): fills.get((r, c), style.paper.name()) for r in range(rows) for c in range(cols) if (r, c) not in spanned}
    body = [fills.get((r, c)) for r in range(1 if rows > 1 else 0, rows) for c in range(cols)]
    common = max(set(f for f in body if f), key=body.count, default=style.paper.name())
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
        inks = [piece["color"].name() for piece in body_text]
        sample = next(piece for piece in body_text if piece["color"].name() == max(inks, key=inks.count))
        font, family, ink = sample.get("font", 14), sample.get("font_family", "Segoe UI"), sample["color"].name()
    return {"type": "table", "x": round(x, 2), "y": round(y, 2), "w": max(1.0, w), "h": max(1.0, h),
            "rows": rows, "cols": cols, "merges": merges,
            "cells": [["" if (r, c) in spanned else cells[r][c].text_frame.text for c in range(cols)] for r in range(rows)],
            "col_widths": [v / (sum(widths) or 1) for v in widths], "row_heights": [v / (sum(heights) or 1) for v in heights],
            "fill": common, "header": header, "header_fill": header_fill, "border": border,
            "border_width": max(0.5, round(float(border_width), 1)), "cell_fills": own,
            "cell_aligns": _cell_sides(cells, spanned), "cell_lists": _cell_lists(cells, spanned),
            "font": round(float(font), 1), "font_family": family, "color": QColor(ink), "opacity": 100}


def _table_style(style, props, row, col, rows, cols):
    """What the table's named style says of a cell: its fill, letters and lines. None when the file does not carry the style."""
    node = style.tables.get(props.findtext(A + "tableStyleId") or "")
    if node is None:
        return None
    on = lambda name: props.get(name) in ("1", "true")
    parts = ["wholeTbl"]
    if on("bandRow") and not (on("firstRow") and row == 0) and not (on("lastRow") and row == rows - 1):
        parts.append("band1H" if (row - on("firstRow")) % 2 == 0 else "band2H")
    if on("bandCol") and not (on("firstCol") and col == 0):
        parts.append("band1V" if (col - on("firstCol")) % 2 == 0 else "band2V")
    parts += [name for name, here in (("lastCol", on("lastCol") and col == cols - 1), ("firstCol", on("firstCol") and col == 0),
                                      ("lastRow", on("lastRow") and row == rows - 1), ("firstRow", on("firstRow") and row == 0)) if here]
    told = {"fill": None, "ink": None, "bold": False, "line": None}
    for name in parts:
        part = node.find(A + name)
        if part is None:
            continue
        fill, reference = part.find(f"{A}tcStyle/{A}fill"), part.find(f"{A}tcStyle/{A}fillRef")
        if fill is not None and len(fill):
            told["fill"] = style.color(fill[0]) if fill[0].tag == A + "solidFill" else None
        elif reference is not None:
            told["fill"] = style.color(reference)
        words = part.find(A + "tcTxStyle")
        if words is not None:
            told["bold"] = told["bold"] or words.get("b") == "on"
            told["ink"] = next((color for color in (style.color(child) for child in words if not child.tag.endswith("fontRef")) if color), told["ink"])
        for side in ("insideH", "insideV", "top", "bottom", "left"):
            held = part.find(f"{A}tcStyle/{A}tcBdr/{A}{side}")
            line = held[0] if held is not None and len(held) else None
            if line is not None and told["line"] is None:
                color = style.color(line if line.tag == A + "lnRef" else line.find(A + "solidFill"))
                if color is not None:
                    told["line"] = color, int(line.get("w", "9525"))
    if told["fill"] is not None and told["fill"].alphaF() < 1:
        share, paper, over = told["fill"].alphaF(), style.paper, told["fill"]
        told["fill"] = QColor(*(round(o * share + u * (1 - share)) for o, u in zip(over.getRgb()[:3], paper.getRgb()[:3])))
    return told


def _table_items(shape, x, y, w, h, scale, style):
    """Cells as shapes (their fill and border) with text boxes on top."""
    table = shape.table
    element = table._tbl
    props = element.find(A + "tblPr")
    styled = props is not None and props.find(A + "tableStyleId") is not None
    first_row = props is not None and props.get("firstRow") in ("1", "true")
    banded = props is not None and props.get("bandRow") in ("1", "true")
    widths = [c.width for c in table.columns]
    heights = _row_heights(table)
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
            told = _table_style(style, props, r, c, len(table.rows), len(table.columns)) if styled else None
            if tcpr is not None and tcpr.find(A + "solidFill") is not None:
                fill = style.color(tcpr.find(A + "solidFill"))
            elif tcpr is not None and tcpr.find(A + "noFill") is not None:
                fill = None
            elif told:
                fill = told["fill"]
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
            if told and border_color is None and told["line"]:
                border_color, border_width = told["line"][0], told["line"][1] * scale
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
                    if told:
                        plain = not first["told"]
                        color, header = told["ink"] if plain and told["ink"] else first["color"], told["bold"]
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
    """(QColor, picture bytes or None, blend or None) of the slide, taking the layout's or master's when
    the slide has none of its own."""
    from app.pptx_parts import readable

    def blended(node, base=None):
        kind, colors, angle = style.blend(node, base)
        if not colors:
            return QColor("white"), None, None
        chosen = [colors[0], colors[len(colors) // 2], colors[-1]] if len(colors) > 2 else colors
        names = [color.name() for color in chosen]
        return colors[0], None, {"kind": kind, "colors": names, "angle": angle} if len(set(names)) > 1 else None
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
                return style.color(solid) or QColor("white"), None, None
            gradient = props.find(A + "gradFill")
            if gradient is not None:
                return blended(gradient)
            blip = props.find(f"{A}blipFill/{A}blip")
            if blip is not None and blip.get(R + "embed"):
                try:
                    picture = part_owner.part.related_part(blip.get(R + "embed")).blob
                    return QColor("white"), readable(picture), None
                except Exception:
                    return QColor("white"), None, None
            return QColor("white"), None, None
        if reference is not None:
            drawn, base = style.look("fillStyleLst", reference)
            if drawn is not None and drawn.tag == A + "gradFill":
                return blended(drawn, base)
            if drawn is not None and drawn.tag == A + "blipFill":
                try:
                    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
                    theme = slide.slide_layout.slide_master.part.part_related_by(RT.THEME)
                    picture = readable(theme.related_part(drawn.find(A + "blip").get(R + "embed")).blob)
                    return base or QColor("white"), picture, None
                except Exception:
                    pass
            return (style.color(drawn, base) if drawn is not None else None) or base or QColor("white"), None, None
    return style.scheme("bg1"), None, None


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
    from app.pptx_parts import kept_picture, readable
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
              "ROUNDED_RECTANGULAR_CALLOUT":"speech bubble", "FLOWCHART_EXTRACT": "triangle", "FLOWCHART_OFFLINE_STORAGE": "flow merge", "LEFT_BRACE": "brace",
              "LEFT_BRACKET": "bracket", "LEFT_CIRCULAR_ARROW": "round arrow", "UP_DOWN_ARROW_CALLOUT": "box with two arrows", "PIE_WEDGE": "right triangle",
              "NON_ISOSCELES_TRAPEZOID": "trapezoid", "SWOOSH_ARROW": "arrow",
              "FLOWCHART_PROCESS": "rectangle", "FLOWCHART_ALTERNATE_PROCESS": "rectangle",
              "FLOWCHART_CONNECTOR": "ellipse", "FLOWCHART_DECISION": "diamond",
              "LEFT_ARROW": "left arrow", "UP_ARROW": "up arrow", "DOWN_ARROW": "down arrow", "LEFT_RIGHT_ARROW": "two-way arrow",
              "BENT_ARROW": "bent arrow", "U_TURN_ARROW": "u-turn arrow", "MATH_PLUS": "plus", "MATH_MINUS": "minus",
              "MATH_MULTIPLY": "multiply", "MATH_DIVIDE": "divide", "MATH_EQUAL": "equals", "MATH_NOT_EQUAL": "not equal",
              "CUBE": "cube", "CAN": "cylinder", "STAR_12_POINT": "twelve-pointed star",
              "CLOUD_CALLOUT": "thought bubble", "SUN": "sun", "SMILEY_FACE": "smiley",
              "UP_RIBBON": "ribbon", "WAVE": "wave", "NO_SYMBOL": "no symbol", "FOLDED_CORNER": "note", "GEAR_6": "gear", "GEAR_9": "gear"}
    from app.shape_forms import MORE
    shapes.update({made[2]: name for name, made in MORE.items() if made[2]})
    try:
        from pptx.oxml.ns import qn
        line_like = {qn("p:cxnSp")}
    except Exception:
        line_like = set()

    def picture_items(shape, element, base):
        from app.pptx_parts import video_file
        try:
            image = readable(_picture_bytes(shape), base["w"], base["h"])
        except Exception:
            image = None
        try:
            video = video_file(element, shape.part)
        except Exception:
            video = None
        if image is None and video is None:
            return None
        item = _picture_item(base, image)
        if video:
            item.update(path=video[0], fit_video=True)
            item.pop("poster", None)
            if video[1]:
                item["trim"] = list(video[1])
        _picture_crop(element, item)
        read_soft_edge(element, item, scale)
        see = element.find(f"{P}blipFill/{A}blip/{A}alphaModFix")
        if see is not None:
            item["opacity"] = max(1, round(int(see.get("amt", "100000")) / 1000))
        xfrm, turn = element.find(f"{P}spPr/{A}xfrm"), float(shape.rotation or 0)
        for key, across in (("flipH", True), ("flipV", False)):
            if xfrm is not None and xfrm.get(key) in ("1", "true") and not video:
                _mirror_picture(item, across)
        if turn:
            item["rotation"] = round((turn + 180) % 360 - 180, 1)
        line = element.find(f"{P}spPr/{A}ln")
        if line is None and shape.is_placeholder:
            holder = getattr(shape, "_base_placeholder", None)
            line = holder._element.find(f"{P}spPr/{A}ln") if holder is not None else None
        color = style.color(line.find(A + "solidFill")) if line is not None else None
        if color is None:
            return [item]
        edge = _edge_of(item, color, max(.5, round(int(line.get("w", "9525")) * scale, 1)))
        item["group"] = edge["group"] = f"pptx-{shape.shape_id}-edge"
        return [item, edge]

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
        if element.tag.endswith("}pic"):
            return picture_items(shape, element, base)
        if getattr(shape, "has_chart", False):
            return [base] if read_chart(shape.chart, base, scale) else None
        if getattr(shape, "has_table", False):
            whole = _table_item(shape, x, y, w, h, scale, style)
            return [whole] if whole else _table_items(shape, x, y, w, h, scale, style)
        if not getattr(shape, "has_text_frame", False):
            image = readable(kept_picture(element, shape.part), w, h) if element.tag.endswith("}graphicFrame") else None
            return [_picture_item(base, image)] if image else None
        code = _own_code(shape, element, x, y, w, h, scale)
        if code:
            return [code]
        name = None
        if geometry is not None:
            try:
                name = shapes.get(shape.auto_shape_type.name)
            except Exception:
                name = {"rect": "rectangle", "ellipse": "ellipse"}.get(prst)
            if prst == "pie" and not _measures(geometry):
                name = "pie"                    # other openings are other slices
        if geometry is None and shape.is_placeholder and element.find(f"{P}spPr/{A}custGeom") is None:
            name = "rectangle"
        icon = _icon_facts(element) if geometry is None else None
        if icon:
            name = icon.get("shape", "icon")
        elif geometry is None:
            name = _own_shape(element) or name
        props, shape_style = element.find(P + "spPr"), element.find(P + "style")
        if shape_style is None and shape.is_placeholder and slide is not None and getattr(shape, "_base_placeholder", None) is not None:
            shape_style = shape._base_placeholder._element.find(P + "style")
        drawn = _drawn_outline(element, w, h, name) if not icon and (geometry is not None or not name) else None
        if drawn:
            name = "outline"
        elif geometry is not None:
            from app.shape_forms import box_from_powerpoint
            left, top, wide, tall = box_from_powerpoint(name, x, y, w, h)
            base.update(x=round(left, 2), y=round(top, 2), w=max(1, round(wide, 2)), h=max(1, round(tall, 2)))
        # ----- what it is filled with, and its edge: its own, or its style's in the theme
        own_box = element.find(f"{P}nvSpPr/{P}cNvSpPr")
        plain_text = shape.is_placeholder or own_box is not None and own_box.get("txBox") in ("1", "true")
        fill = next((node for node in props if node.tag.endswith("Fill")), None) if props is not None else None
        fill_base = None
        if fill is None and shape.is_placeholder and slide is not None:
            holder = getattr(shape, "_base_placeholder", None)
            under = holder._element.find(P + "spPr") if holder is not None else None
            fill = next((node for node in under if node.tag.endswith("Fill")), None) if under is not None else None
            if under is not None and props is not None and props.find(A + "ln") is None and under.find(A + "ln") is not None:
                props.append(copy.deepcopy(under.find(A + "ln")))
        if fill is None and shape_style is not None:
            fill, fill_base = style.look("fillStyleLst", shape_style.find(A + "fillRef"))
        filled = fill.tag.rsplit("}", 1)[-1] if fill is not None else "noFill"
        if filled == "grpFill" or drawn and not drawn[1]:
            filled = "noFill"
        color, more = None, {}
        if filled == "solidFill":
            color = style.color(fill, fill_base)
        elif filled == "gradFill":
            blend, colors, angle = style.blend(fill, fill_base)
            if colors:
                color = colors[0]
                if colors[0].name() != colors[-1].name():
                    more = {"fill_style": blend, "fill2": colors[-1].name(), "gradient_angle": angle}
                    if blend == "radial":
                        more.pop("gradient_angle")
        elif filled == "pattFill":
            from app.pptx_parts import pattern_share
            front, back = style.color(fill.find(A + "fgClr")) or QColor("black"), style.color(fill.find(A + "bgClr")) or QColor("white")
            share = pattern_share(fill.get("prst", ""))
            color = QColor(*(round(f * share + b * (1 - share)) for f, b in zip(front.getRgb()[:3], back.getRgb()[:3])))
        if filled in ("solidFill", "gradFill") and color is None:
            color = QColor("#438DE0")
        line, line_width, line_color = props.find(A + "ln") if props is not None else None, 0.0, None
        if line is None or line.find(A + "noFill") is None:
            theme_line, line_base = style.look("lnStyleLst", shape_style.find(A + "lnRef")) if shape_style is not None else (None, None)
            for node, under in ((line, line_base), (theme_line, line_base)):
                inside = next((part for part in node if part.tag.endswith("Fill")), None) if node is not None else None
                if inside is not None and line_color is None:
                    line_color = style.blend(inside, under)[1][:1] if inside.tag.endswith("gradFill") else style.color(inside, under)
                    line_color = line_color[0] if isinstance(line_color, list) and line_color else line_color or None
            width = next((node.get("w") for node in (line, theme_line) if node is not None and node.get("w")), "9525")
            line_width = max(.5, round(int(width) * scale, 1)) if line_color is not None else 0.0
        text = shape.text_frame.text
        turn = float(shape.rotation or 0)
        see_through = filled == "noFill"
        items = []
        item = dict(base)
        inside = None                  # the shape the words belong in, if they go with one
        if filled == "blipFill":
            blip = fill.find(A + "blip")
            try:
                image = readable(shape.part.related_part(blip.get(R + "embed")).blob, w, h)
            except Exception:
                image = None
            if image is not None:
                item = _picture_item(base, image)
                if drawn:
                    item.update(crop_shape="outline", outline_path=drawn[0])
                elif prst in ("roundRect", "flowChartAlternateProcess"):
                    from app.preset_shapes import preset_path, to_text
                    item.update(crop_shape="outline", outline_path=to_text(preset_path("roundRect", _measures(geometry), w, h), w, h))
                elif name and name != "rectangle":
                    item["crop_shape"] = name
                _fill_crop(fill, item)
                see = blip.find(A + "alphaModFix")
                if see is not None:
                    item["opacity"] = max(1, round(int(see.get("amt", "100000")) / 1000))
                xfrm = props.find(A + "xfrm")
                if turn:
                    item["rotation"] = round((turn + 180) % 360 - 180, 1)
                if xfrm is not None and drawn:
                    for key, across in (("flipH", True), ("flipV", False)):
                        if xfrm.get(key) in ("1", "true"):
                            item["outline_path"] = _mirror_outline(item["outline_path"], across)
                read_soft_edge(element, item, scale)
                items.append(item)
                if line_width:
                    items.append(_edge_of(item, line_color, line_width))
        elif name and (color is not None or line_width):
            item.update(type="shape", shape=name, color=QColor((color or line_color).name()), **more)
            if drawn:
                item["outline_path"] = drawn[0]
            if (color or line_color).alphaF() < 1:
                item["opacity"] = max(1, round((color or line_color).alphaF() * 100))
            if icon:
                item.update(icon)
            elif prst in ("roundRect", "flowChartAlternateProcess"):
                item["radius"] = round(max(0.0, min(0.5, _measures(geometry).get("adj", 16667) / 100000)), 4)
            elif name in ("trapezoid", "chevron") and _measures(geometry).get("adj") is not None:
                item["slant" if name == "trapezoid" else "point"] = round(_measures(geometry)["adj"] / 100000 * min(w, h) / w, 4)
            read_shape_effects(shape, item, scale, style.look("effectStyleLst", shape_style.find(A + "effectRef")) if shape_style is not None else None)
            if color is None:
                item["effect"] = {"kind": "hollow", "thickness": line_width}
            elif line_width:
                item["outline_width"], item["outline_color"] = line_width, line_color.name()
            items.append(item)
            inside = item
        if text.strip():
            chain, bodies, style_name = _placeholder_chain(shape, slide) if (shape.is_placeholder and slide is not None) else ([], [], None)
            look = TextLook(style, element, chain, bodies, style_name, shape_style)
            if style_name in ("titleStyle",) and look.body("anchor", None) is None:
                look.body_props.append({"anchor": "t"})
            share = _words_place(prst, _measures(geometry), w, h) if geometry is not None else (0, 0, 1, 1)
            simple = look.body("vert", "horz") == "horz" and look.body("numCol", "1") == "1"
            first = None
            if inside is not None and simple and not plain_text:
                caption = dict(inside)
                first = read_text(look, shape.text_frame, caption, scale)
            if first:
                left, top, right, bottom = (int(look.body(key, usual)) * scale for key, usual in
                                            (("lIns", "91440"), ("tIns", "45720"), ("rIns", "91440"), ("bIns", "45720")))
                room_w, room_h = max(1.0, share[2] * w - left - right), max(1.0, share[3] * h - top - bottom)
                bx, by, bw, bh = inside["x"], inside["y"], inside["w"], inside["h"]
                line_gap = first.get("line") or 1.0
                inside.update(text=caption["text"], font=first["size"], font_family=first["family"], bold=first["bold"], italic=first["italic"],
                              underline=first["underline"], strikeout=first["strikeout"], letter_spacing=first["spread"],
                              text_color=first["color"].name(), text_on=inside["color"].name(),
                              text_box=[round(v, 5) for v in ((x + share[0] * w + left - bx) / bw, (y + share[1] * h + top - by) / bh, room_w / bw, room_h / bh)],
                              text_side={"ctr": "center", "r": "right", "just": "justify"}.get(first["align"], "left"),
                              text_anchor={"ctr": "middle", "b": "bottom"}.get(look.body("anchor", "t"), "top"))
                wide = _text_width(inside)
                if wide > room_w and (look.body("wrap", "square") == "none" or wide < room_w * 1.015 and "\n" not in inside["text"]):
                    more_room = (wide + 4 - room_w) / bw
                    inside["text_box"][0] -= {"center": more_room / 2, "right": more_room}.get(inside["text_side"], 0)
                    inside["text_box"][2] += more_room
                for key, value in (("line_spacing", _line_room(line_gap, first)),
                                   ("para_spacing", first.get("apart")), ("runs", caption.get("runs")), ("lists", caption.get("lists"))):
                    if value:
                        inside[key] = value
            else:
                room = (x + share[0] * w, y + share[1] * h, share[2] * w, share[3] * h)
                items.extend(_word_items(look, shape.text_frame, room, turn, scale))
                if len(items) > 1:
                    for one in items:
                        one["group"] = f"pptx-{shape.shape_id}-words"
            address = _word_link(shape)
            if address:
                items[-1]["link"] = address
        if drawn and inside is not None:
            _hold(inside, (x + w / 2, y + h / 2))
        if not items:
            return []
        item = items[0]
        effect = effects.get(str(shape.shape_id)) if effects else None
        if isinstance(effect, dict):
            item.update(effect)
        elif effect:
            item["entry_effect"] = effect
        return items

    from app.comments import read_authors, read_pptx
    from app.pptx_parts import settle_versions
    try:
        authors = read_authors(deck)
    except Exception:
        authors = {}
    for number, slide in enumerate(deck.slides, 1):
        if limit and number > limit:
            break
        for owner in (slide, slide.slide_layout, slide.slide_layout.slide_master):
            settle_versions(owner._element.find(f"{P}cSld/{P}spTree"))
        try:
            style.use_master(slide.slide_layout.slide_master, (slide, slide.slide_layout))
        except Exception:
            pass
        items = []
        background, picture, blend = _background(slide, style)
        page = dict(background=QColor(background.name()), items=items, cue_id=f"pptx-{slide.slide_id}")
        if picture is not None and not QImage.fromData(picture).isNull():
            page["background_image"] = base64.b64encode(picture).decode("ascii")
        if blend:
            page["background_style"] = blend
        style.paper = QColor(background.name())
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
        place, by_shape, by_group = Place(scale, dx, dy), {}, {}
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
                items.extend(where.turned(found or []))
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
            items.extend(where.turned(found))
            if where.group:
                for item in found:
                    item["group"] = where.group
            if found:
                by_shape[str(shape.shape_id)] = found[0]
                for around in shape._element.iterancestors(P + "grpSp"):
                    for name in around.iterfind(f"{P}nvGrpSpPr/{P}cNvPr"):
                        by_group.setdefault(name.get("id"), found[0])
        find_triggers(items, {**by_group, **by_shape})
        try:
            read_pptx(slide, page, authors, lambda x, y: place.box(x, y, 0, 0)[:2], by_shape)
        except Exception:
            page.pop("comments", None)            # the slides themselves matter more than what was said about them
        pages.append(page)
        if partial:
            warnings.append(str(number))
    _STYLE = None
    for page in pages:
        put_size(page, shape_of_slides)
    return pages, warnings
