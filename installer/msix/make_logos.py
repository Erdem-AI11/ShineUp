"""Draw the Store package's logos from assets/brand/icon.png, in every size Windows asks for.

    python installer/msix/make_logos.py <output Assets folder>

Names carry Windows' scale and target-size qualifiers; makepri indexes them into resources.pri, so
the manifest can name each logo once (Assets\\Square44x44Logo.png) and Windows picks the size.
"""
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

ROOT = Path(__file__).resolve().parents[2]
ICON = ROOT / "assets" / "brand" / "icon.png"
BACKGROUND = QColor("#0c0a12")   # the website's background, behind the wide tile


def draw(source, width, height, fill=1.0, background=None):
    """The icon centred on a width × height canvas, taking `fill` of the shorter side."""
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(background if background is not None else Qt.GlobalColor.transparent)
    side = round(min(width, height) * fill)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Shrink in halves first: one big step from 512 px down to 16 px loses the shape.
    scaled = source
    while scaled.width() > side * 2:
        scaled = scaled.scaled(scaled.width() // 2, scaled.height() // 2, Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
    painter.drawImage(QRectF((width - side) / 2, (height - side) / 2, side, side), scaled)
    painter.end()
    return image


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication.instance() or QGuiApplication(["make_logos"])
    source = QImage(str(ICON))
    if source.isNull():
        raise SystemExit(f"Cannot read {ICON}")
    files = {}
    scales = (100, 125, 150, 200, 400)
    for scale in scales:
        k = scale / 100
        files[f"Square44x44Logo.scale-{scale}.png"] = draw(source, round(44 * k), round(44 * k))
        files[f"Square150x150Logo.scale-{scale}.png"] = draw(source, round(150 * k), round(150 * k), .66)
        files[f"Wide310x150Logo.scale-{scale}.png"] = draw(source, round(310 * k), round(150 * k), .66, BACKGROUND)
        files[f"StoreLogo.scale-{scale}.png"] = draw(source, round(50 * k), round(50 * k))
        files[f"FileLogo.scale-{scale}.png"] = draw(source, round(44 * k), round(44 * k), .8)
    # Taskbar, Start and file lists ask for exact pixel sizes; "unplated" ones are drawn without a tile.
    for size in (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 256):
        for name in ("Square44x44Logo", "FileLogo"):
            image = draw(source, size, size)
            files[f"{name}.targetsize-{size}.png"] = image
            files[f"{name}.targetsize-{size}_altform-unplated.png"] = image
            files[f"{name}.targetsize-{size}_altform-lightunplated.png"] = image
    for name, image in files.items():
        if not image.save(str(out / name)):
            raise SystemExit(f"Cannot write {name}")
    print(f"{len(files)} logos in {out}")
    del app


if __name__ == "__main__":
    main()
