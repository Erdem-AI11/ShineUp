"""The menus' symbols: every listed entry has one, in every language, and ticks and own symbols are left alone.
Run: python tests/test_menus.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import core  # noqa: E402
from app.widgets.menu_symbols import SYMBOLS, dress  # noqa: E402
from app.widgets.slide_menu import menu_icon, styled_menu  # noqa: E402


def test_every_symbol_is_drawn():
    for kind in set(SYMBOLS.values()):
        image = menu_icon(kind, "#000000").pixmap(18, 18).toImage()
        assert any(image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height())), kind


def test_every_listed_entry_is_a_text_of_the_app():
    missing = [words for words in SYMBOLS if words not in core.LANGUAGE_TABLE]
    assert not missing, missing


def test_entries_get_their_symbol_in_every_language():
    host = QWidget()
    try:
        for language in ("en", "tr", "de", "fr", "es", "it", "pt_BR", "nl"):
            core.set_ui_language(language)
            menu = styled_menu(host)
            for words in SYMBOLS:
                menu.addAction(str(core.msg(words)))
            dress(menu, "#000000")
            assert all(not action.icon().isNull() for action in menu.actions()), language
    finally:
        core.set_ui_language("en")


def test_ticks_and_own_symbols_are_left_alone():
    host = QWidget()
    menu = styled_menu(host)
    tick = menu.addAction("Preview")
    tick.setCheckable(True)
    own = menu.addAction(menu_icon("lock", "#ff0000"), "Edit")
    before = own.icon().cacheKey()
    unknown = menu.addAction("Something else")
    dress(menu, "#000000")
    assert tick.icon().isNull() and unknown.icon().isNull() and own.icon().cacheKey() == before


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
