"""Convert supported slide content into Shine Up editor pages."""
import base64
import hashlib
from pathlib import Path
from PySide6.QtGui import QColor, QImage

# Animation elements are plain XML to python-pptx, so their searches name the namespace.
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main"}


def rgb(color, fallback):
    from pptx.enum.dml import MSO_COLOR_TYPE
    return QColor("#" + str(color.rgb)) if color.type == MSO_COLOR_TYPE.RGB else QColor(fallback)


def fill_color(fill, default):
    from pptx.enum.dml import MSO_FILL_TYPE
    return rgb(fill.fore_color, default) if fill.type == MSO_FILL_TYPE.SOLID else QColor(default)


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
    # Export writes the axis text at 0.86 x the chart's base size; undo that here.
    size = round(font.size * scale / 0.86) if font.size else 16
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
        item["soft_edge"] = max(1, min(100, round(reach / half * 100)))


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


def entrance_effect(timeline):
    """The closest Shine Up entrance for a PowerPoint entrance animation."""
    preset = timeline.get("presetID")
    subtype = timeline.get("presetSubtype")
    if preset == "2":  # Fly In: from the bottom rises, from the sides slides in
        return "rise" if subtype in (None, "4", "12", "6") else "slide"
    if preset in ("37", "42", "30", "47"):  # Rise Up, Ascend, Float In, Descend
        return "rise"
    if preset in ("22", "12", "7", "29", "38", "41"):  # Wipe, Peek In, Crawl In, Ease In, Swish, Whip
        return "slide"
    if preset in ("23", "26", "31", "53", "52", "50", "17", "45"):  # Zoom, Bounce, Grow & Turn, Fade Zoom...
        return "grow"
    if preset == "27" or timeline.xpath(".//p:iterate[@type='lt']", namespaces=NS):  # Color Typewriter, by letter
        return "typewriter"
    return "fade"  # Appear, Fade, Dissolve and every other entrance


def read_text_runs(frame, item, scale):
    """Words styled differently from the box (another colour, bold, italic, size) become runs."""
    text, runs = [], []
    base = (QColor(item["color"]).name(), bool(item.get("bold")), bool(item.get("italic")), item.get("font"))
    position = 0
    for number, para in enumerate(frame.paragraphs):
        if number:
            text.append("\n")
            position += 1
        for run in para.runs:
            piece = run.text.replace("\v", "\n")
            if not piece:
                continue
            font = run.font
            color = rgb(font.color, base[0]).name()
            bold = base[1] if font.bold is None else bool(font.bold)
            italic = base[2] if font.italic is None else bool(font.italic)
            size = max(1, round(font.size * scale)) if font.size else base[3]
            style = {}
            if color != base[0]:
                style["color"] = color
            if bold != base[1]:
                style["bold"] = bold
            if italic != base[2]:
                style["italic"] = italic
            if size != base[3]:
                style["size"] = size
            marked = run._r.find(f"{A}rPr/{A}highlight/{A}srgbClr")
            if marked is not None and marked.get("val"):
                style["highlight"] = "#" + marked.get("val").lower()
            if style:
                runs.append([position, position + len(piece), style])
            text.append(piece)
            position += len(piece)
    if runs:
        item["text"] = "".join(text)
        item["runs"] = runs


def read_presentation(path):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    deck = Presentation(path)
    scale = min(960 / deck.slide_width, 540 / deck.slide_height)
    dx = (960 - deck.slide_width * scale) / 2
    dy = (540 - deck.slide_height * scale) / 2
    pages, warnings = [], []
    from pptx.enum.dml import MSO_FILL_TYPE
    shapes = {"RECTANGLE":"rectangle", "ROUNDED_RECTANGLE":"rectangle", "OVAL":"ellipse",
              "ISOSCELES_TRIANGLE":"triangle", "RIGHT_ARROW":"arrow", "STAR_5_POINT":"star",
              "RIGHT_TRIANGLE":"right triangle", "DIAMOND":"diamond", "PARALLELOGRAM":"parallelogram",
              "TRAPEZOID":"trapezoid", "REGULAR_PENTAGON":"pentagon", "HEXAGON":"hexagon", "OCTAGON":"octagon",
              "CHEVRON":"chevron", "CROSS":"plus", "DONUT":"ring", "HEART":"heart", "CLOUD":"cloud",
              "LIGHTNING_BOLT":"lightning", "MOON":"moon", "STAR_4_POINT":"sparkle", "STAR_8_POINT":"burst",
              "ROUNDED_RECTANGULAR_CALLOUT":"speech bubble"}
    for number, slide in enumerate(deck.slides, 1):
        items = []
        page = dict(background=fill_color(slide.background.fill, "white"), items=items)
        effects = {}
        for timeline in slide._element.xpath(".//p:cTn[@presetClass='entr']"):
            targets = timeline.xpath(".//p:spTgt/@spid", namespaces=NS)
            effects.update(dict.fromkeys(targets, entrance_effect(timeline)))
        partial = bool(slide._element.xpath(".//p:timing"))
        for shape in slide.shapes:
            item = dict(x=round(dx + shape.left * scale), y=round(dy + shape.top * scale),
                        w=max(1,round(shape.width * scale)), h=max(1,round(shape.height * scale)),
                        opacity=100, font=32, color=QColor("black"))
            kind = shape.shape_type
            if kind == MSO_SHAPE_TYPE.PICTURE:
                data = shape.image.blob
                if QImage.fromData(data).isNull():
                    partial = True
                    continue
                item.update(type="image", path="embedded-" + hashlib.sha256(data).hexdigest(),
                            poster=base64.b64encode(data).decode("ascii"))
                read_soft_edge(shape._element, item, scale)
            elif getattr(shape, "has_chart", False) and read_chart(shape.chart, item, scale):
                pass
            elif shape.has_text_frame:
                geom = shape._element.xpath(".//a:prstGeom/@prst")
                name = shapes.get(shape.auto_shape_type.name) if kind == MSO_SHAPE_TYPE.AUTO_SHAPE else None
                # "No fill" shapes are see-through: keep their text, never paint a default colour.
                see_through = shape.fill.type == MSO_FILL_TYPE.BACKGROUND
                # A see-through shape with only its border drawn is an "Outline only" shape.
                line_only = False
                if see_through and name:
                    try:
                        line_only = shape.line.fill.type == MSO_FILL_TYPE.SOLID and bool(shape.line.width)
                    except Exception:
                        line_only = False
                if see_through and not shape.text and not line_only:
                    continue
                if name and (not see_through or line_only) and not (geom == ["rect"] and shape.text and shape.fill.type is None):
                    item.update(type="shape", shape=name, color=fill_color(shape.fill, "#438DE0"))
                    if shape.auto_shape_type.name == "ROUNDED_RECTANGLE":
                        try:
                            item["radius"] = round(max(0.0, min(0.5, float(shape.adjustments[0]))), 4)
                        except (IndexError, TypeError, ValueError):
                            item["radius"] = 0.1667
                    read_shape_effects(shape, item, scale)
                    if line_only:
                        item["color"] = QColor(item.pop("outline_color", "#2B2E34"))
                        item["effect"] = {"kind": "hollow", "thickness": item.pop("outline_width", 3)}
                else:
                    item.update(type="text")
                if shape.text:
                    para = shape.text_frame.paragraphs[0]
                    font = para.runs[0].font if para.runs else para.font
                    item.update(text=shape.text, alignment={"CENTER":"center","RIGHT":"right"}.get(
                        getattr(para.alignment,"name",""),"left"), font_family=font.name or "Segoe UI",
                        bold=bool(font.bold), italic=bool(font.italic))
                    if font.size:
                        item["font"] = max(1, round(font.size * scale))
                    if item["type"] == "text":
                        item["color"] = rgb(font.color, "black")
                        read_text_runs(shape.text_frame, item, scale)
                elif item["type"] == "text":
                    partial = True
                    continue
            else:
                partial = True
                continue
            effect = effects.get(str(shape.shape_id))
            if effect:
                item["entry_effect"] = effect
            items.append(item)
        pages.append(page)
        if partial:
            warnings.append(str(number))
    return pages, warnings

