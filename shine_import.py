"""Convert supported slide content into Shine Up editor pages."""
import base64
import hashlib
from pathlib import Path
from PySide6.QtGui import QColor, QImage


def rgb(color, fallback):
    from pptx.enum.dml import MSO_COLOR_TYPE
    return QColor("#" + str(color.rgb)) if color.type == MSO_COLOR_TYPE.RGB else QColor(fallback)


def fill_color(fill, default):
    from pptx.enum.dml import MSO_FILL_TYPE
    return rgb(fill.fore_color, default) if fill.type == MSO_FILL_TYPE.SOLID else QColor(default)


def read_presentation(path):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    deck = Presentation(path)
    scale = min(960 / deck.slide_width, 540 / deck.slide_height)
    dx = (960 - deck.slide_width * scale) / 2
    dy = (540 - deck.slide_height * scale) / 2
    pages, warnings = [], []
    shapes = {"RECTANGLE":"rectangle", "OVAL":"ellipse", "ISOSCELES_TRIANGLE":"triangle",
              "RIGHT_ARROW":"arrow", "STAR_5_POINT":"star"}
    for number, slide in enumerate(deck.slides, 1):
        items = []
        page = dict(background=fill_color(slide.background.fill, "white"), items=items)
        effects = {}
        for timeline in slide._element.xpath(".//p:cTn[@presetClass='entr']"):
            targets = timeline.xpath(".//p:spTgt/@spid")
            effect = {"10":"fade", "26":"grow"}.get(timeline.get("presetID"))
            if effect:
                effects.update(dict.fromkeys(targets, effect))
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
            elif shape.has_text_frame:
                geom = shape._element.xpath(".//a:prstGeom/@prst")
                name = shapes.get(shape.auto_shape_type.name) if kind == MSO_SHAPE_TYPE.AUTO_SHAPE else None
                if name and not (geom == ["rect"] and shape.text and shape.fill.type is None):
                    item.update(type="shape", shape=name, color=fill_color(shape.fill, "#438DE0"))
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

