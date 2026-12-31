"""About names the software Shine Up is built with, and the setup carries what the features need.
Run: python tests/test_about.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.about import AboutDialog, PartsDialog  # noqa: E402


def test_the_names_are_there():
    window = QWidget()
    AboutDialog(window)
    text = PartsDialog(window).text.toPlainText()
    for name in ("PySide6", "python-pptx", "NumPy", "CTranslate2", "SentencePiece", "Moonshine", "ONNX Runtime", "quickmt",
                 "OPUS-MT", "ormbg"):
        assert name in text, name


def test_the_makers_logo():
    """Steelstead's logo is on the About card and the start-up card, in the letters that show on their ground."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter
    from app.about import CompanyLogo
    from app.brand import company_room, company_width, paint_company
    from app.widgets.common import StartupSplash
    window = QWidget()
    logo, = AboutDialog(window).findChildren(CompanyLogo)
    assert logo.accessibleName() == "Steelstead Studios" and logo.width() >= company_room(logo.height())
    for light, ground, word in ((True, "#ffffff", "#1a1c20"), (False, "#1d1f22", "#ffffff")):
        for ratio in (1, 1.5):
            image = QImage(round(240 * ratio), round(40 * ratio), QImage.Format.Format_RGB32)
            image.setDevicePixelRatio(ratio)
            image.fill(QColor(ground))
            painter = QPainter(image)
            paint_company(painter, QRectF(10, 7, 190, 26), light)
            painter.end()
            wide, high = image.width(), image.height()
            drawn = [(x, y) for x in range(wide) for y in range(high) if image.pixelColor(x, y) != QColor(ground)]
            left, right = min(x for x, _y in drawn) / ratio, max(x for x, _y in drawn) / ratio
            top, bottom = min(y for _x, y in drawn) / ratio, max(y for _x, y in drawn) / ratio
            assert abs(left - 10) < 2 and company_width(26) + 8 < right - 10 <= company_room(26) and 6 <= top < 9 and 30 < bottom <= 33, (left, right, top, bottom)
            nearest = min(sum(abs(a - b) for a, b in zip(image.pixelColor(x, y).getRgb(), QColor(word).getRgb())) for x, y in drawn)
            assert nearest < 40, (light, nearest)
    splash = StartupSplash(app.primaryScreen())
    painted = []
    import app.brand as brand
    was, brand.paint_company = brand.paint_company, lambda *a: painted.append(a)
    splash.grab()
    brand.paint_company = was
    assert painted, "the start-up card is without it"


def test_the_setup_brings_the_libraries():
    needed = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    build = (ROOT / "installer" / "build.ps1").read_text(encoding="utf-8")
    for name in ("numpy", "ctranslate2", "sentencepiece"):
        assert name in needed, name
    assert "--collect-binaries ctranslate2" in build and "--additional-hooks-dir installer/hooks" in build and "--exclude-module sherpa_onnx" in build


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
