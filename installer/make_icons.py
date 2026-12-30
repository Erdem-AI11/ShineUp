"""Write every icon file from the mark in app/brand.py: the app, the file types, the phone remote.

    python installer/make_icons.py
    python installer/make_icons.py --site      # the website's as well, for a release

Run it again whenever the mark changes. Each size is drawn on its own, not shrunk from a large one."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF  # noqa: E402

from app.brand import paint_mark  # noqa: E402

ASSETS = ROOT / "assets"
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
TILE = QColor("#ffffff")          # white, as the app; the mark in its one red-orange
EDGE = QColor("#e1e4e8")


def canvas(size, paint):
    """`paint` works on a 256 unit square; it is drawn four times too large and shrunk, for soft edges."""
    large = size * 4
    image = QImage(large, large, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(large / 256, large / 256)
    painter.setPen(Qt.PenStyle.NoPen)
    paint(painter, size)
    painter.end()
    return image.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def bare(painter, size):
    paint_mark(painter, QRectF(4, 4, 248, 248))


def whole(painter, size):
    paint_mark(painter, QRectF(0, 0, 256, 256))


def tile(painter, size):
    painter.setBrush(TILE)
    painter.setPen(QPen(EDGE, max(2, 256 / size)))
    painter.drawRoundedRect(QRectF(5, 5, 246, 246), 56, 56)
    painter.setPen(Qt.PenStyle.NoPen)
    paint_mark(painter, QRectF(42, 42, 172, 172) if size > 32 else QRectF(30, 30, 196, 196))


def page(label="", colour=""):
    """A sheet of paper with a turned corner, the mark, and the kind of file on a band."""
    def paint(painter, size):
        left, top, right, bottom, fold = 38, 10, 218, 246, 50
        sheet = QPainterPath()
        sheet.addPolygon(QPolygonF([QPointF(left, top), QPointF(right - fold, top), QPointF(right, top + fold),
                                    QPointF(right, bottom), QPointF(left, bottom), QPointF(left, top)]))
        painter.fillPath(sheet, QColor("#fbfbfd"))
        painter.strokePath(sheet, QPen(QColor("#b9bec8"), max(2, 256 / size * .6)))
        painter.setBrush(QColor("#d3d8e1"))
        painter.drawPolygon(QPolygonF([QPointF(right - fold, top), QPointF(right, top + fold),
                                       QPointF(right - fold, top + fold)]))
        if not label:
            paint_mark(painter, QRectF(58, 78, 140, 140))
            return
        paint_mark(painter, QRectF(68, 58, 120, 112))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colour))
        painter.drawRoundedRect(QRectF(22, 176, 212, 60), 9, 9)
        if size >= 24:
            font = QFont("Segoe UI")
            font.setPixelSize(44)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(QRectF(22, 174, 212, 62), Qt.AlignmentFlag.AlignCenter, label)
    return paint


def png(image):
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def write_ico(path, paint):
    pictures = [png(canvas(size, paint)) for size in SIZES]
    place = 6 + 16 * len(SIZES)
    entries = b""
    for size, data in zip(SIZES, pictures):
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), place)
        place += len(data)
    path.write_bytes(struct.pack("<HHH", 0, 1, len(SIZES)) + entries + b"".join(pictures))


def main():
    app = QGuiApplication.instance() or QGuiApplication(["make_icons"])
    for name, paint in {"ShineUp": bare, "ShineUp-desktop": bare, "ShineUp-brand": tile, "ShineUp-file": page(),
                        "ShineUp-pdf": page("PDF", "#d8293a"), "ShineUp-pptx": page("PPTX", "#c44d24")}.items():
        write_ico(ASSETS / f"{name}.ico", paint)
    canvas(512, tile).save(str(ASSETS / "brand" / "icon.png"))
    canvas(64, tile).save(str(ASSETS / "remote" / "favicon.png"))
    if "--site" in sys.argv:
        docs = ROOT / "docs"
        canvas(64, bare).save(str(docs / "favicon.png"))
        canvas(68, whole).save(str(docs / "img" / "mark.png"))
        canvas(176, tile).save(str(docs / "img" / "icon.png"))
    app.processEvents()


if __name__ == "__main__":
    main()
