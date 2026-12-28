"""Parts of a .pptx that python-pptx leaves out: content in two versions (equations, ink, 3D models), SmartArt, old Windows
drawings (.emf, .wmf), videos, and the looks a theme keeps for its shapes and backgrounds."""
import copy
import hashlib
import re
from types import SimpleNamespace

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
DSP = "http://schemas.microsoft.com/office/drawing/2008/diagram"
DGM = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
P14 = "{http://schemas.microsoft.com/office/powerpoint/2010/main}"


def settle_versions(tree):
    """mc:AlternateContent among a slide's objects gives way to its plain version: equations, ink and 3D models come as the picture
    PowerPoint keeps for programs that do not know them."""
    for both in list(tree.iter(MC + "AlternateContent")):
        parent = both.getparent()
        if parent is None:
            continue
        plain, new = both.find(MC + "Fallback"), both.find(MC + "Choice")
        chosen = plain if plain is not None and len(plain) else new
        at = parent.index(both)
        for step, child in enumerate(list(chosen) if chosen is not None else ()):
            parent.insert(at + step, child)
        parent.remove(both)


def smart_art(shape):
    """The shapes PowerPoint drew for a SmartArt diagram, as a group in its frame, or None."""
    from lxml import etree
    from pptx.oxml import parse_xml
    from pptx.shapes.group import GroupShape
    ids = shape._element.find(f".//{{{DGM}}}relIds")
    if ids is None:
        return None
    data = shape.part.related_part(ids.get(R + "dm"))
    found = re.search(rb'dataModelExt[^>]*relId="([^"]+)"', data.blob)
    part = shape.part.related_part(found.group(1).decode()) if found else None
    if part is None:
        return None
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    tree = etree.fromstring(part.blob, parser).find(f"{{{DSP}}}spTree")
    for node in list(tree.iter(f"{{{DSP}}}sp")):                      # words with a place of their own become an object of their own
        place, body = node.find(f"{{{DSP}}}txXfrm"), node.find(f"{{{DSP}}}txBody")
        if place is None or body is None:
            continue
        node.remove(place)
        own = node.find(f"{{{DSP}}}spPr/{A}xfrm")
        same = own is not None and all(own.find(A + tag) is not None and place.find(A + tag) is not None and
                                       dict(own.find(A + tag).attrib) == dict(place.find(A + tag).attrib) for tag in ("off", "ext"))
        if same or not "".join(body.itertext()).strip():
            continue
        if own is not None and own.get("rot"):              # its turn is counted from the shape's
            place.set("rot", str((int(own.get("rot")) + int(place.get("rot", "0"))) % 21600000))
        words = copy.deepcopy(node)
        node.remove(body)
        props = words.find(f"{{{DSP}}}spPr")
        for child in list(props):
            props.remove(child)
        place.tag = A + "xfrm"
        props.append(place)
        etree.SubElement(etree.SubElement(props, A + "prstGeom", prst="rect"), A + "avLst")
        etree.SubElement(props, A + "noFill")
        etree.SubElement(etree.SubElement(props, A + "ln"), A + "noFill")
        node.addnext(words)
    text = etree.tostring(tree, encoding="unicode")
    text = re.sub(rf'xmlns:(\w+)="{re.escape(DSP)}"', rf'xmlns:\1="{P[1:-1]}"', text)
    group = parse_xml(re.sub(r"<(/?)(\w+):spTree\b", r"<\1\2:grpSp", text, count=0))
    for number, about in enumerate(group.iter(P + "cNvPr"), 1):
        about.set("id", str(number))
    for parent in list(group.iter(P + "nvSpPr", P + "nvGrpSpPr", P + "nvPicPr")):
        if parent.find(P + "nvPr") is None:
            etree.SubElement(parent, P + "nvPr")
    props = group.find(P + "grpSpPr")
    for child in list(props):
        props.remove(child)
    place = etree.SubElement(props, A + "xfrm")
    sides = {"x": str(shape.left or 0), "y": str(shape.top or 0)}, {"cx": str(shape.width or 1), "cy": str(shape.height or 1)}
    for tag, values in (("off", sides[0]), ("ext", sides[1]), ("chOff", {"x": "0", "y": "0"}), ("chExt", sides[1])):
        etree.SubElement(place, A + tag, values)
    return GroupShape(group, SimpleNamespace(part=part))


def kept_picture(element, part):
    """The picture a frame keeps of what it holds (an Excel sheet, a drawing program's page)."""
    blip = element.find(f".//{P}pic/{P}blipFill/{A}blip")
    return part.related_part(blip.get(R + "embed")).blob if blip is not None and blip.get(R + "embed") else None


# ----- pictures Qt cannot open ------------------------------------------------------------------------------------------
def readable(data, wide=0, tall=0):
    """The picture's bytes in a form Qt opens; Windows itself draws .emf and .wmf. None when nothing can."""
    from PySide6.QtGui import QImage
    if not data:
        return None
    if not QImage.fromData(data).isNull():
        return data
    drawn = data[40:44] == b" EMF" or data[:4] == b"\xd7\xcd\xc6\x9a" or data[:4] in (b"\x01\x00\x09\x00", b"\x02\x00\x09\x00")
    return _windows_drawing(data, wide, tall) if drawn else None


def _windows_drawing(data, wide, tall):
    import sys
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import byref, c_float, c_int, c_uint32, c_void_p
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    try:
        plus, shell = ctypes.WinDLL("gdiplus"), ctypes.WinDLL("shlwapi")
    except OSError:
        return None

    class Start(ctypes.Structure):
        _fields_ = [("version", c_uint32), ("debug", c_void_p), ("quiet", c_int), ("codecs", c_int)]
    token = ctypes.c_size_t()
    if plus.GdiplusStartup(byref(token), byref(Start(1, None, 0, 0)), None):
        return None
    stream = image = target = canvas = None
    try:
        shell.SHCreateMemStream.restype = c_void_p
        shell.SHCreateMemStream.argtypes = [ctypes.c_char_p, ctypes.c_uint]
        stream = shell.SHCreateMemStream(data, len(data))
        image = c_void_p()
        if not stream or plus.GdipLoadImageFromStream(c_void_p(stream), byref(image)):
            return None
        w, h = c_float(), c_float()
        plus.GdipGetImageDimension(image, byref(w), byref(h))
        across, down = wide or w.value, tall or h.value
        if across <= 0 or down <= 0:
            return None
        scale = min(1600 / max(across, down), 4)
        across, down = max(1, round(across * scale)), max(1, round(down * scale))
        whole = QImage(across, down, QImage.Format.Format_ARGB32_Premultiplied)
        whole.fill(0)
        memory = (ctypes.c_ubyte * (across * down * 4))()
        target, canvas = c_void_p(), c_void_p()
        if plus.GdipCreateBitmapFromScan0(across, down, across * 4, 0xE200B, memory, byref(target)) or \
                plus.GdipGetImageGraphicsContext(target, byref(canvas)):
            return None
        plus.GdipSetSmoothingMode(canvas, 4)
        plus.GdipSetInterpolationMode(canvas, 7)
        if plus.GdipDrawImageRectI(canvas, image, 0, 0, across, down):
            return None
        plus.GdipFlush(canvas, 1)
        made = QImage(bytes(memory), across, down, across * 4, QImage.Format.Format_ARGB32_Premultiplied).copy()
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        return bytes(buffer.data()) if made.save(buffer, "PNG") else None
    finally:
        if canvas:
            plus.GdipDeleteGraphics(canvas)
        if target:
            plus.GdipDisposeImage(target)
        if image:
            plus.GdipDisposeImage(image)
        if stream:
            release = ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(
                ctypes.cast(ctypes.cast(stream, ctypes.POINTER(c_void_p))[0], ctypes.POINTER(c_void_p))[2])
            release(stream)
        plus.GdiplusShutdown(token)


# ----- videos --------------------------------------------------------------------------------------------------------------
def video_file(element, part):
    """(the .mp4 a picture stands for, copied among Shine Up's own files; the part of it that plays in ms, or None), or None."""
    from app.core import MEDIA_DIR
    about = element.find(f"{P}nvPicPr/{P}nvPr")
    if about is None or about.find(A + "videoFile") is None:
        return None
    media = about.find(f".//{P14}media")
    name = media.get(R + "embed") if media is not None else None
    if not name:
        return None
    source = part.related_part(name)
    suffix = str(source.partname).rsplit(".", 1)[-1].lower()
    if suffix not in ("mp4", "m4v", "mov"):
        return None
    data = source.blob
    folder = MEDIA_DIR.parent / "from-powerpoint"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{hashlib.sha256(data).hexdigest()[:24]}.mp4"
    if not path.is_file() or path.stat().st_size != len(data):
        path.write_bytes(data)
    trim = media.find(P14 + "trim")
    cut = [round(float(trim.get(side, "0") or 0)) for side in ("st", "end")] if trim is not None else [0, 0]     # what is cut off each end
    length = video_length(data) if any(cut) else 0
    return str(path), (cut[0], length - cut[1]) if length and length - cut[1] - cut[0] >= 200 else None


def video_length(data):
    """An .mp4's length in thousandths of a second, from its own header; 0 when it does not say."""
    at = data.find(b"mvhd")
    if at < 0 or len(data) < at + 36:
        return 0
    long = data[at + 4] == 1
    clock, whole = (at + 24, at + 28) if long else (at + 16, at + 20)
    ticks = int.from_bytes(data[clock:clock + 4], "big")
    return round(int.from_bytes(data[whole:whole + (8 if long else 4)], "big") * 1000 / ticks) if ticks else 0


# ----- a theme's own looks ------------------------------------------------------------------------------------------------
def theme_look(theme, table, number):
    """The fill, line or effect a shape's style names by number (from 1), or None."""
    first = 1
    if table == "fillStyleLst" and number > 1000:
        table, first = "bgFillStyleLst", 1001
    entries = theme.find(f".//{A}fmtScheme/{A}{table}") if theme is not None else None
    at = number - first
    return entries[at] if entries is not None and 0 <= at < len(entries) else None


def pattern_share(name):
    """How much of a pattern is its first colour."""
    if name.startswith("pct"):
        return int(name[3:] or 50) / 100
    if name.startswith(("lt", "narHorz", "narVert")) or "Grid" in name or name in ("horz", "vert", "upDiag", "dnDiag", "cross", "diagCross"):
        return .25
    return .5


def line_shares(family):
    """How tall a line of this font is, as shares of its size: in Shine Up, and in PowerPoint, where it is 1.2 whatever the font (measured)."""
    from PySide6.QtGui import QFont, QFontMetricsF
    font = QFont(family)
    font.setPixelSize(100)
    metrics = QFontMetricsF(font)
    return metrics.height() / 100, 1.2


def weighted_family(family, weight):
    """The font's own name for a weight PowerPoint has no button for, such as Segoe UI Black, or None."""
    from PySide6.QtGui import QFontDatabase
    names = {100: ("Thin",), 200: ("ExtraLight",), 300: ("Light",), 350: ("Semilight", "SemiLight"), 500: ("Medium",),
             600: ("Semibold", "SemiBold"), 800: ("ExtraBold",), 900: ("Black",)}.get(int(weight), ())
    return next((f"{family} {name}" for name in names if QFontDatabase.hasFamily(f"{family} {name}")), None)
