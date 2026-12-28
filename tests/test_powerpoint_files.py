"""What PowerPoint files hold comes in as it looks, and goes out again as PowerPoint's own objects."""
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
from pptx.util import Emu, Pt

import app.core as core
ROOM = Path(tempfile.mkdtemp(prefix="shineup-pptx-"))
core.MEDIA_DIR = ROOM / "assets" / "media"
import shine_export
import shine_import
from app.graphics import vector_path
from app.widgets.canvas import SlideCanvas

canvas = SlideCanvas()
NS = nsdecls("p", "a", "r")


def png(color="#c02020", w=80, h=40):
    image = QImage(w, h, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    for x in range(w // 2):
        for y in range(h):
            image.setPixelColor(x, y, QColor("#2040c0"))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def deck_of(*shapes):
    deck = Presentation()
    deck.slide_width, deck.slide_height = Emu(12192000), Emu(6858000)
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    for text in shapes:
        slide.shapes._spTree.append(parse_xml(text))
    return deck, slide


def read(deck):
    path = ROOM / "in.pptx"
    deck.save(path)
    pages, warnings = shine_import.read_presentation(str(path))
    return pages[0]["items"], warnings


def write(items, pictures=0):
    path = ROOM / "out.pptx"
    page = {"background": QColor("white"), "items": items, "cue_id": "a"}

    def picture(item):
        return png(), item["x"], item["y"], item["w"], item["h"]

    def caption(item):
        box = canvas.shape_caption(item)[0]
        return box["font"], box["color"]
    assert shine_export.write_presentation(path, [page], picture, caption) == pictures
    return Presentation(path)


def box(name, inside, geometry='<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>', place='<a:off x="1270000" y="1270000"/><a:ext cx="2540000" cy="1270000"/>',
        turn="", words="", number=5):
    return (f'<p:sp {NS}><p:nvSpPr><p:cNvPr id="{number}" name="{name}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm {turn}>{place}</a:xfrm>'
            f'{geometry}{inside}</p:spPr>{words}</p:sp>')


RED = '<a:solidFill><a:srgbClr val="C00000"/></a:solidFill>'
DRAWN = ('<a:custGeom><a:avLst/><a:gdLst><a:gd name="half" fmla="*/ w 1 2"/></a:gdLst><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/><a:pathLst>'
         '<a:path w="100" h="50"><a:moveTo><a:pt x="0" y="0"/></a:moveTo><a:lnTo><a:pt x="100" y="0"/></a:lnTo>'
         '<a:cubicBezTo><a:pt x="100" y="20"/><a:pt x="80" y="50"/><a:pt x="50" y="50"/></a:cubicBezTo><a:close/></a:path></a:pathLst></a:custGeom>')


def test_a_drawn_shape_there_and_back():
    deck, _ = deck_of(box("drawn", RED, DRAWN))
    (item,), _ = read(deck)
    assert item["shape"] == "outline" and item["color"].name() == "#c00000"
    bounds = vector_path(item).boundingRect()
    assert [round(v) for v in (bounds.x(), bounds.y(), bounds.width(), bounds.height())] == [100, 100, 200, 100]
    again, _ = read(write([item]))
    assert again[0]["shape"] == "outline" and [again[0][k] for k in "xywh"] == [item[k] for k in "xywh"]
    one, other = vector_path(item), vector_path(again[0])
    assert all(abs(one.pointAtPercent(n / 20).x() - other.pointAtPercent(n / 20).x()) < .5 for n in range(20))


def test_a_shape_with_its_own_measures():
    thin = '<a:prstGeom prst="donut"><a:avLst><a:gd name="adj" fmla="val 5000"/></a:avLst></a:prstGeom>'
    deck, slide = deck_of(box("thin", RED, thin), box("usual", RED, thin.replace("5000", "25000"), number=6))
    items, _ = read(deck)
    assert [item["shape"] for item in items] == ["outline", "ring"]


def test_every_preset_stays_near_its_box():
    from app.preset_shapes import PRESETS, item_path, preset_path, to_text
    for name in PRESETS:
        for w, h in ((200, 100), (90, 240), (3, 500)):
            path = preset_path(name, {}, w, h)
            edge = path.boundingRect()
            assert edge.width() > 0 and edge.height() > 0, name
            if "allout" not in name:
                assert edge.left() > -.08 * w - 1 and edge.right() < 1.08 * w + 1 and edge.top() > -.08 * h - 1 and edge.bottom() < 1.08 * h + 1, (name, w, h, edge)
            kept = item_path({"x": 10, "y": 20, "w": w, "h": h, "outline_path": to_text(path, w, h)}).boundingRect()
            assert abs(kept.width() - edge.width()) < .1 * max(1, edge.width()), name
        for odd in ({"adj1": -9e6, "adj2": 9e6, "adj3": 9e6}, {"adj": 0, "adj1": 0, "adj2": 0, "adj3": 0}):
            preset_path(name, odd, 100, 60)


def test_broken_outlines_do_no_harm():
    from app.preset_shapes import item_path
    for text in ("", "M", "M a b", "X 1 2", "M nan 0 L 1 1", "M 0 0 C 1 1", None):
        assert item_path({"x": 0, "y": 0, "w": 10, "h": 10, "outline_path": text}) is not None


def test_a_turned_group_turns_what_is_in_it():
    inner = box("a", RED, place='<a:off x="0" y="0"/><a:ext cx="1270000" cy="1270000"/>').replace(NS, "")
    other = box("b", RED, place='<a:off x="2540000" y="0"/><a:ext cx="1270000" cy="1270000"/>', number=6).replace(NS, "")
    group = (f'<p:grpSp {NS}><p:nvGrpSpPr><p:cNvPr id="9" name="g"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm rot="5400000">'
             '<a:off x="2540000" y="2540000"/><a:ext cx="3810000" cy="1270000"/><a:chOff x="0" y="0"/><a:chExt cx="3810000" cy="1270000"/></a:xfrm></p:grpSpPr>'
             f'{inner}{other}</p:grpSp>')
    items, _ = read(deck_of(group)[0])
    assert [(round(i["x"]), round(i["y"]), i["rotation"]) for i in items] == [(300, 100, 90.0), (300, 300, 90.0)]
    assert items[0]["group"] == items[1]["group"]
    saved = write(items)
    assert len(saved.slides[0].shapes) == 1 and len(saved.slides[0].shapes[0].shapes) == 2
    again, _ = read(saved)
    assert [(round(i["x"]), round(i["y"]), i["rotation"]) for i in again] == [(300, 100, 90.0), (300, 300, 90.0)] and again[0]["group"] == again[1]["group"]


def words(text, body="", props="", paragraph=""):
    return f'<p:txBody><a:bodyPr {body}/><a:lstStyle/><a:p><a:pPr {paragraph}/><a:r><a:rPr lang="en-US" sz="2000" {props}/><a:t>{text}</a:t></a:r></a:p></p:txBody>'


STYLE = ('<p:style><a:lnRef idx="0"><a:schemeClr val="accent1"/></a:lnRef><a:fillRef idx="0"><a:schemeClr val="accent1"/></a:fillRef>'
         '<a:effectRef idx="0"><a:schemeClr val="accent1"/></a:effectRef><a:fontRef idx="minor"><a:schemeClr val="lt1"/></a:fontRef></p:style>')


def test_words_in_a_shape_keep_their_side_and_colour():
    deck, _ = deck_of(box("w", RED, words=STYLE + words("Corner", 'anchor="b"', paragraph='algn="r"')))
    (item,), _ = read(deck)
    assert (item["text"], item["text_side"], item["text_anchor"], item["text_color"]) == ("Corner", "right", "bottom", "#ffffff")
    drawn, layout = canvas.shape_caption(item)
    assert drawn["color"].name() == "#ffffff" and drawn["font"] == 20
    assert abs(drawn["y"] + layout.boundingRect().height() - (200 - 3.6)) < 1                 # its own bottom margin
    (again,), _ = read(write([item]))
    assert all(again[key] == item[key] for key in ("text", "text_side", "text_anchor", "text_color")) and \
        all(abs(a - b) < .002 for a, b in zip(again["text_box"], item["text_box"]))
    item["color"] = QColor("#ffffff")                                                      # recoloured by the person: the words follow again
    assert canvas.shape_caption(item)[0]["color"].name() == "#000000"


def test_letters():
    deck, _ = deck_of(box("t", "<a:noFill/>", words=words("istanbul", 'vert="vert270"', 'strike="sngStrike" cap="all" spc="300"', 'algn="just"').replace("en-US", "tr-TR")))
    (item,), _ = read(deck)
    assert (item["text"], item["rotation"], item["strikeout"], item["letter_spacing"], item["alignment"]) == ("İSTANBUL", -90.0, True, 3.0, "justify")
    (again,), _ = read(write([item]))
    assert all(again[key] == item[key] for key in ("text", "rotation", "strikeout", "letter_spacing", "alignment"))


def test_room_between_paragraphs():
    item = canvas.text_item("one\ntwo\nthree", 100, 100, 300, 200, 20, "left")
    plain = canvas.required_text_height(item)
    item["para_spacing"] = 15
    assert abs(canvas.required_text_height(item) - plain - 30) < 2
    text = write([item]).slides[0].shapes[0].text_frame
    assert [p.space_before for p in text.paragraphs] == [None, Pt(15), Pt(15)]


def test_a_picture_in_a_shape():
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT        # noqa: F401
    import io
    deck, slide = deck_of()
    _part, name = slide.part.get_or_add_image_part(io.BytesIO(png()))
    slide.shapes._spTree.append(parse_xml(box("p", f'<a:blipFill><a:blip r:embed="{name}"/><a:stretch><a:fillRect l="-50000"/></a:stretch></a:blipFill>',
                                              '<a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>', words=words("On it"))))
    items, _ = read(deck)
    assert [item["type"] for item in items] == ["image", "text"] and items[0]["crop_shape"] == "ellipse"
    assert [round(v, 3) for v in items[0]["crop"]] == [.333, 0, 0, 0] and items[0]["group"] == items[1]["group"]
    items[0].update(crop_shape="outline", outline_path="M 0 0 L 1 0 L .5 1 Z")
    picture = write([items[0]]).slides[0].shapes[0]
    assert picture._element.spPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}custGeom") is not None


def test_two_versions_of_one_thing():
    both = (f'<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:a14="urn:x"><mc:Choice Requires="a14">'
            f'{box("new", RED)}</mc:Choice><mc:Fallback>{box("plain", RED.replace("C00000", "00C000"))}</mc:Fallback></mc:AlternateContent>')
    items, _ = read(deck_of(both)[0])
    assert [item["color"].name() for item in items] == ["#00c000"]


def test_lines_are_lines():
    base = {"type": "line", "x": 100, "y": 100, "w": 200, "h": 100, "thickness": 4, "color": QColor("#2060c0"), "opacity": 100, "font": 36, "dash": "Dashed"}
    items = [{**base, "shape": "straight", "nodes": [(0, 1), (1, 0)]}, {**base, "shape": "double arrow", "nodes": [(0, 0), (1, 1)]},
             {**base, "shape": "elbow"}, {**base, "shape": "curve"}]
    saved = write(items)
    again, _ = read(saved)
    assert [i["type"] for i in again] == ["line", "line", "shape", "shape"]
    assert [i["shape"] for i in again[:2]] == ["straight", "double arrow"] and again[0]["dash"] == "Dashed" and again[0]["thickness"] == 4
    assert [tuple(node) for node in again[0]["nodes"]] in ([(0, 1), (1, 0)], [(1, 0), (0, 1)])


def test_see_through_objects_stay_objects():
    shape = {"type": "shape", "shape": "rectangle", "x": 10, "y": 10, "w": 100, "h": 80, "color": QColor("#ff0000"), "opacity": 40, "font": 20, "text": ""}
    text = {**canvas.text_item("Pale", 200, 10, 100, 60, 20), "opacity": 50}
    again, _ = read(write([shape, text]))
    assert [(i["type"], i["opacity"]) for i in again] == [("shape", 40), ("text", 50)]


def test_a_video_stays_a_video():
    header = b"\0\0\0\x18ftypmp42\0\0\0\0mp42isom\0\0\0\x74moov\0\0\0\x6cmvhd" + b"\0" * 12 + (1000).to_bytes(4, "big") + (9000).to_bytes(4, "big") + b"\0" * 80
    path = ROOM / "clip.mp4"
    path.write_bytes(header)
    item = {"type": "image", "path": str(path), "fit_video": True, "x": 100, "y": 50, "w": 320, "h": 180, "opacity": 100, "font": 36, "color": QColor("white"),
            "trim": [1000, 7000], "entry_effect": "fade"}
    saved = write([item])
    xml = saved.slides[0]._element.xml
    assert re.search(r'trim st="1000" end="2000"', xml) and "<p:video" in xml and xml.count("<p:timing") == 1
    ids = re.findall(r'<p:cTn id="(\d+)"', xml)
    assert len(ids) == len(set(ids))
    (again,), _ = read(saved)
    assert Path(again["path"]).read_bytes() == header and again["trim"] == [1000, 7000]


def test_the_edge_of_a_shape_is_not_that_of_its_words():
    item = {"type": "shape", "shape": "rectangle", "x": 10, "y": 10, "w": 200, "h": 80, "color": QColor("#204080"), "opacity": 100, "font": 20,
            "text": "Plain", "outline_width": 4, "outline_color": "#ff0000"}
    assert canvas.shape_caption(item)[0]["outline_width"] == 0
    assert "FF0000" not in write([item]).slides[0].shapes[0].text_frame._txBody.xml


def test_shapes_carry_all_their_measures():
    """PowerPoint calls a file damaged when a shape names only some of its measures."""
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.shapes.autoshape import AutoShapeType
    from app.core import SHAPES
    usual = {MSO_SHAPE.to_xml(kind): [name for name, _ in AutoShapeType.default_adjustment_values(kind)] for kind in MSO_SHAPE}
    base = {"type": "shape", "x": 10, "y": 10, "w": 100, "h": 70, "color": QColor("#204080"), "opacity": 100, "font": 20, "text": ""}
    for made in write([{**base, "shape": kind} for kind in SHAPES if kind not in ("icon", "formula")]).slides[0].shapes:
        preset = made._element.spPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}prstGeom")
        if preset is not None:
            named = [node.get("name") for node in preset.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}gd")]
            known = usual[preset.get("prst")]              # python-pptx lists none for a few
            assert not named or not known or named == known, (preset.get("prst"), named)


def test_line_spacing_and_weight_go_there_and_back():
    item = {**canvas.text_item("one\ntwo", 100, 100, 300, 200, 40, "left"), "font_family": "Segoe UI", "line_spacing": -12}
    (again,), _ = read(write([item]))
    assert abs(again["line_spacing"] + 12) < .3
    from PySide6.QtGui import QFontDatabase
    if QFontDatabase.hasFamily("Segoe UI Black"):
        run = write([{**item, "font_weight": 900}]).slides[0].shapes[0].text_frame.paragraphs[0].runs[0]
        assert run.font.name == "Segoe UI Black" and not run.font.bold


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    os._exit(0)
