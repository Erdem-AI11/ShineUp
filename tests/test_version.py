"""Shine Up 3.6: its real number 3000.6.0 is seen as newer by every earlier version, it reads 3.6 everywhere, fits the
Windows and Store version numbers, and What's new finds its notes.  Run: python tests/test_version.py, or pytest."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "installer"))

import updater  # noqa: E402


def release(tag, **more):
    return dict(tag_name=tag, draft=False, prerelease=False, assets=[
        dict(name=f"ShineUp-Setup-{tag.lstrip('v')}-x64.exe", size=70_000_000, digest="sha256:" + "0" * 64,
             browser_download_url=f"https://github.com/{updater.REPOSITORY}/releases/download/{tag}/x.exe")], **more)


def test_version_is_3_5():
    assert updater.VERSION == "3000.6.0" and updater.shown_version(updater.VERSION) == "3.6"


def test_earlier_versions_see_it_as_newer():
    saved = updater.VERSION
    try:
        for old in ("3.1.0", "2312.1.0", "2612.26.0", "2712.26.0", "3000.0.0", "3000.1.0", "3000.2.0", "3000.3.0", "3000.4.0", "3000.5.0"):
            updater.VERSION = old
            chosen = updater.select_release([release("v3000.5.0"), release("v3000.6.0"), release("v3000.0.0"), release("v2712.26.0"), release("v3.1.0"), release("v3.0.0")])
            assert chosen is not None and chosen[1] == "v3000.6.0", old
    finally:
        updater.VERSION = saved


def test_it_does_not_offer_itself_or_older():
    assert not updater.select_release([release("v3000.6.0"), release("v3000.5.0"), release("v3000.0.0"), release("v2712.26.0"), release("v2612.26.0"), release("v3.1.0")])
    assert updater.select_release([release("v3000.7.0"), release("v3000.6.0")])[1] == "v3000.7.0"


def test_shown_as_2712_26():
    from app.about import release_label
    assert updater.shown_version("2712.26.0") == "2712.26"
    assert updater.shown_version("v2712.26.0") == "2712.26"
    assert release_label("2712.26.0") == "2712.26"
    assert release_label("3.1.0") == "3.1.0"


def test_later_versions_read_3_1_and_4_0():
    for real, shown in (("v3000.0.0", "3.0"), ("3000.1.0", "3.1"), ("3000.12.0", "3.12"), ("3000.1.2", "3.1.2"), ("4000.0.0", "4.0"),
                        ("3012.26.0", "3012.26")):
        assert updater.shown_version(real) == shown
    from app.about import release_label
    assert release_label("0.2.5-beta.1") == "0.2.5 Beta 1"


def test_the_privacy_page_speaks_turkish_in_turkish():
    import app.core as core
    import app.slide_links as links
    from app.window.settings import SettingsMixin
    opened, was, spoke = [], links.open_address, core.current_language
    links.open_address = opened.append
    try:
        for language, page in (("tr", "gizlilik.html"), ("en", "privacy.html"), ("de", "privacy.html")):
            core.current_language = lambda: language
            SettingsMixin.open_privacy_page()
            assert opened[-1].endswith("/ShineUp/" + page) and (ROOT / "docs" / page).is_file(), language
    finally:
        links.open_address, core.current_language = was, spoke


def test_windows_and_store_numbers_fit():
    import version_info
    four = version_info.numbers("3000.6.0")
    assert four == (3000, 6, 0, 0) and all(0 <= n <= 65535 for n in four)
    store = version_info.msix_version("3000.6.0")
    assert all(0 <= int(n) <= 65535 for n in store.split(".")) and store.endswith(".0")


def test_whats_new_shows_only_the_newest():
    from PySide6.QtWidgets import QApplication, QLabel
    from app.widgets.whats_new import WhatsNewPage, label, number, release_notes
    app = QApplication.instance() or QApplication([])
    for language in ("en", "tr"):
        notes = release_notes(language)
        assert number(notes[0][0]) == "3.6" and label(notes[0][0]) == "Shine Up 3.6"
        page = WhatsNewPage(language)
        said = [x.text() for x in page.findChildren(QLabel)]
        assert "Shine Up 3.6" in said and "Shine Up 3.5" not in said
        assert all(item in said for _heading, items in notes[0][1] for item in items), language
        assert not any(item in said for _name, groups in notes[1:] for _heading, items in groups for item in items), language
        page.deleteLater()
    app.processEvents()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
