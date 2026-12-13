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

EMU = 12700  # one canvas unit
NATIVE_SHAPES = {"rectangle": "RECTANGLE", "square": "RECTANGLE", "ellipse": "OVAL", "circle": "OVAL",
                 "triangle": "ISOSCELES_TRIANGLE", "arrow": "RIGHT_ARROW", "star": "STAR_5_POINT",
                 # Same outline as PowerPoint draws them (corner cuts sized by the shorter side).
                 "right triangle": "RIGHT_TRIANGLE", "diamond": "DIAMOND", "parallelogram": "PARALLELOGRAM",
                 "trapezoid": "TRAPEZOID", "pentagon": "REGULAR_PENTAGON", "hexagon": "HEXAGON",
                 "octagon": "OCTAGON", "chevron": "CHEVRON", "plus": "CROSS", "ring": "DONUT"}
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


def _soft_edge(element, item):
    """Soft edges become PowerPoint's soft edge effect (its radius in EMU)."""
    from lxml import etree
    from app.graphics import soft_edge_amount
    amount = soft_edge_amount(item)
    if amount <= 0:
        return
    sppr = element.spPr
    effects = sppr.find(f"{{{A_NS}}}effectLst")
    if effects is None:
        effects = etree.SubElement(sppr, f"{{{A_NS}}}effectLst")
    reach = min(float(item.get("w", 1)), float(item.get("h", 1))) / 2 * amount / 100
    etree.SubElement(effects, f"{{{A_NS}}}softEdge", rad=str(_emu(reach)))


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
    font.name = item.get("font_family") or "Segoe UI"
    font.size = Pt(max(1, size))
    font.bold = int(item.get("font_weight", 400)) + (300 if item.get("bold") else 0) >= 600
    font.italic = bool(item.get("italic"))
    font.underline = bool(item.get("underline"))
    font.color.rgb = _rgb(item.get("color", "#ffffff"))
    props = run._r.get_or_add_rPr()
    if item.get("strikeout"):
        props.set("strike", "sngStrike")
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
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.TOP
    align = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}.get(alignment, PP_ALIGN.LEFT)
    from app.rich_text import line_pieces
    text = str(item.get("text", ""))
    base = item.get("font", 36) or 36
    for number, pieces in enumerate(line_pieces(text, item.get("runs"))):
        paragraph = frame.paragraphs[0] if number == 0 else frame.add_paragraph()
        paragraph.alignment = align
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


# Shine Up transition -> PowerPoint transition element and its attributes.
_TRANSITIONS = {"fade": ("fade", {}), "slide": ("pull", {"dir": "l"}), "push": ("push", {"dir": "l"}),
                "cover": ("cover", {"dir": "l"}), "uncover": ("pull", {"dir": "r"}), "zoom": ("zoom", {})}


def _set_transition(slide, style):
    """Write the slide's transition where PowerPoint expects it: right after the colour map."""
    from lxml import etree
    from pptx.oxml.ns import qn
    if style not in _TRANSITIONS:
        return
    tag, attributes = _TRANSITIONS[style]
    element = slide._element
    for old in element.findall(qn("p:transition")):
        element.remove(old)
    transition = etree.SubElement(element, qn("p:transition"), spd="med")
    etree.SubElement(transition, qn("p:" + tag), **attributes)
    element.remove(transition)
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


def _add_chart(slide, item, x, y, w, h, background="#FFFFFF"):
    """A native, editable PowerPoint chart with the item's data, colours and text style."""
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE, XL_TICK_LABEL_POSITION
    from pptx.util import Pt
    from app.charts import chart_colors, clean_values

    labels, series = clean_values(item)
    kind = item.get("chart", "column")
    pie = kind in ("pie", "donut")
    if pie:
        series = series[:1]
    if not labels or not series:
        return False
    data = CategoryChartData()
    data.categories = labels
    for entry in series:
        data.add_series(entry["name"] or " ", entry["values"])
    chart_type = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
                  "line": XL_CHART_TYPE.LINE_MARKERS, "pie": XL_CHART_TYPE.PIE,
                  "donut": XL_CHART_TYPE.DOUGHNUT}[kind]
    chart = slide.shapes.add_chart(chart_type, _emu(x), _emu(y), _emu(w), _emu(h), data).chart
    ink = _rgb(item.get("color", "#4A515B"))
    colors = chart_colors(item)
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
    if kind == "bar":
        # PowerPoint lists bar categories bottom-up; Shine Up draws them top-down.
        chart.category_axis.reverse_order = True
        # Keep the number axis labels at the bottom once the categories are reversed.
        chart.value_axis.tick_label_position = XL_TICK_LABEL_POSITION.HIGH
    if pie:
        plot.vary_by_categories = True
        for index, point in enumerate(plot.series[0].points):
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = _rgb(colors[index % len(colors)])
    else:
        if kind != "line":
            plot.gap_width = 40
            plot.overlap = -6
        for index, entry in enumerate(plot.series):
            color = _rgb(colors[index % len(colors)])
            if kind == "line":
                entry.smooth = False
                entry.format.line.color.rgb = color
                entry.format.line.width = Pt(max(2.0, size * 0.19))
                entry.marker.style = XL_MARKER_STYLE.CIRCLE
                entry.marker.format.fill.solid()
                entry.marker.format.fill.fore_color.rgb = _rgb("#FFFFFF")
                entry.marker.format.line.color.rgb = color
            else:
                entry.invert_if_negative = False
                entry.format.fill.solid()
                entry.format.fill.fore_color.rgb = color
        # Faint grid: the text colour mixed into the slide background, as on the canvas.
        text, back = QColor(item.get("color", "#4A515B")), QColor(background)
        mix = QColor(*(round(a * 0.18 + b * 0.82) for a, b in zip(text.getRgb()[:3], back.getRgb()[:3])))
        grid = chart.value_axis.major_gridlines.format.line
        grid.color.rgb = _rgb(mix)
        chart.value_axis.format.line.fill.background()
        chart.category_axis.format.line.color.rgb = ink
    if item.get("show_values", True):
        plot.has_data_labels = True
        labels_format = plot.data_labels
        labels_format.font.size = Pt(max(6, size * 0.8))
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
    from pptx.util import Pt
    from app.table_items import cell_fill, normalize, text_color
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
            for paragraph in frame.paragraphs:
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

    deck = Presentation()
    portrait = bool(pages) and pages[0].get("size") == "portrait"
    slide_w, slide_h = (540, 960) if portrait else (960, 540)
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

    linked = []      # (slide, shape number, link) for objects that link somewhere
    for page in pages:
        slide = deck.slides.add_slide(blank)
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = _rgb(page.get("background", "#ffffff"))
        if page.get("background_image"):
            add_picture(slide, base64.b64decode(page["background_image"]), 0, 0, slide_w, slide_h)
        if page.get("skipped"):
            slide._element.set("show", "0")
        if page.get("speaker_notes"):
            slide.notes_slide.notes_text_frame.text = str(page["speaker_notes"])
        _set_transition(slide, page.get("transition"))

        for item in page.get("items", []):
            before = len(slide.shapes)
            if isinstance(item.get("link"), dict):
                linked.append((slide, before, item["link"]))
            kind = item.get("type", "text")
            x, y, w, h = (float(item.get(k, 0)) for k in ("x", "y", "w", "h"))
            w, h = max(1.0, w), max(1.0, h)
            translucent = int(item.get("opacity", 100)) < 100
            # Turned text and pictures keep their turn in PowerPoint (shapes do it in _shape_turn).
            turned = float(item.get("rotation", 0) or 0) % 360 if kind != "line" else 0
            if kind == "text" and not translucent:
                box = slide.shapes.add_textbox(_emu(x), _emu(y), _emu(w), _emu(h))
                alignment = item.get("alignment", "center")
                _fill_text(box.text_frame, item, item.get("font", 36), "center" if alignment == "auto" else alignment)
                if turned:
                    box.rotation = turned
            elif kind == "image" and not translucent and not item.get("image_colors"):
                data = _image_stream(item)
                if data:
                    picture = add_picture(slide, data, x, y, w, h)
                    if turned:
                        picture.rotation = turned
                    _soft_edge(picture._element, item)
                else:
                    add_raster(slide, item)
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
            elif kind == "shape" and not translucent and item.get("shape") in NATIVE_SHAPES and not _picture_effect(item):
                radius = float(item.get("radius", 0) or 0) if item["shape"] in ("rectangle", "square") else 0
                native = "ROUNDED_RECTANGLE" if radius > 0 else NATIVE_SHAPES[item["shape"]]
                shape = slide.shapes.add_shape(getattr(MSO_SHAPE, native), _emu(x), _emu(y), _emu(w), _emu(h))
                if radius > 0:
                    shape.adjustments[0] = max(0.0, min(0.5, radius))
                _shape_fill(shape, item)
                width = float(item.get("outline_width", 0) or 0)
                hollow = isinstance(item.get("effect"), dict) and item["effect"].get("kind") == "hollow"
                if hollow:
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
                    _fill_text(shape.text_frame, {**item, "color": color}, size, "center")
                    shape.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            else:
                add_raster(slide, item)
    _set_links(deck, pages, linked)
    deck.save(str(path))
    return pictures
