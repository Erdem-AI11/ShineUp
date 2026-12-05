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
                 "triangle": "ISOSCELES_TRIANGLE", "arrow": "RIGHT_ARROW", "star": "STAR_5_POINT"}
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
    for number, line in enumerate(str(item.get("text", "")).split("\n")):
        paragraph = frame.paragraphs[0] if number == 0 else frame.add_paragraph()
        paragraph.alignment = align
        run = paragraph.add_run()
        run.text = line
        _style_run(run, item, size)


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
    deck.slide_width, deck.slide_height = _emu(960), _emu(540)
    blank = deck.slide_layouts[6]
    pictures = 0

    def add_picture(slide, data, x, y, w, h):
        slide.shapes.add_picture(io.BytesIO(data), _emu(x), _emu(y), _emu(w), _emu(h))

    def add_raster(slide, item):
        nonlocal pictures
        data, x, y, w, h = render_item(item)
        if data:
            add_picture(slide, data, x, y, w, h)
            pictures += 1

    for page in pages:
        slide = deck.slides.add_slide(blank)
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = _rgb(page.get("background", "#ffffff"))
        if page.get("background_image"):
            add_picture(slide, base64.b64decode(page["background_image"]), 0, 0, 960, 540)
        if page.get("skipped"):
            slide._element.set("show", "0")
        if page.get("speaker_notes"):
            slide.notes_slide.notes_text_frame.text = str(page["speaker_notes"])

        for item in page.get("items", []):
            kind = item.get("type", "text")
            x, y, w, h = (float(item.get(k, 0)) for k in ("x", "y", "w", "h"))
            w, h = max(1.0, w), max(1.0, h)
            translucent = int(item.get("opacity", 100)) < 100
            if kind == "text" and not translucent:
                box = slide.shapes.add_textbox(_emu(x), _emu(y), _emu(w), _emu(h))
                alignment = item.get("alignment", "center")
                _fill_text(box.text_frame, item, item.get("font", 36), "center" if alignment == "auto" else alignment)
            elif kind == "image" and not translucent and not item.get("image_colors"):
                data = _image_stream(item)
                if data:
                    add_picture(slide, data, x, y, w, h)
                else:
                    add_raster(slide, item)
            elif kind == "shape" and not translucent and item.get("shape") in NATIVE_SHAPES:
                shape = slide.shapes.add_shape(getattr(MSO_SHAPE, NATIVE_SHAPES[item["shape"]]),
                                               _emu(x), _emu(y), _emu(w), _emu(h))
                shape.fill.solid()
                shape.fill.fore_color.rgb = _rgb(item.get("color", "#438de0"))
                shape.line.fill.background()
                shape.shadow.inherit = False
                if item.get("text"):
                    size, color = shape_caption(item)
                    _fill_text(shape.text_frame, {**item, "color": color}, size, "center")
                    shape.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            else:
                add_raster(slide, item)
    deck.save(str(path))
    return pictures
