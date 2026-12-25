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
