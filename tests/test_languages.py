"""Every language has every text, whole, and Qt's own buttons speak it too.
Run: python tests/test_languages.py, or pytest."""
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QDialogButtonBox  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import core  # noqa: E402
from app.spelling import TAGS  # noqa: E402


def holes(text):
    return sorted(re.findall(r"\{\d\}|</?b>", text))


def test_every_text_is_there_with_its_places():
    assert set(core.LANGUAGE_COLUMNS) == set(core.LANGUAGE_NAMES) == set(TAGS)
    for key, row in core.LANGUAGE_TABLE.items():
        assert len(row) == len(core.LANGUAGE_COLUMNS), key
        for code, text in zip(core.LANGUAGE_COLUMNS, row):
            assert text.strip() and holes(text) == holes(key), (code, key, text)


def test_cyrillic_only_in_russian_and_never_mixed_in_a_word():
    for key, row in core.LANGUAGE_TABLE.items():
        for code, text in zip(core.LANGUAGE_COLUMNS, row):
            if code == "ru":
                assert not re.search("[а-яё][a-z]|[a-z][а-яё]", text, re.I), text
            else:
                assert not re.search("[а-яё]", text, re.I), (code, text)


def test_qts_own_buttons_are_translated():
    try:
        for code, words in (("tr", "\u0130ptal"), ("az", "Ləğv et"), ("ru", "Отмена"), ("pl", "Anuluj"), ("id", "Batal"), ("en", "Cancel")):
            core.set_ui_language(code)
            box = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
            assert box.buttons()[0].text().replace("&", "") == words, (code, box.buttons()[0].text())
            assert QApplication.translate("QObject", "not a text of Qt") == "not a text of Qt"
    finally:
        core.set_ui_language("en")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
