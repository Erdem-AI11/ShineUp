"""Shine Up 2712.26: the date-like version is seen as newer by 3.1.0, reads 2712.26 everywhere, fits the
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


def test_version_is_2712_26():
    assert updater.VERSION == "2712.26.0"


def test_3_1_0_sees_2712_26_as_newer():
    saved = updater.VERSION
    try:
        updater.VERSION = "3.1.0"
        chosen = updater.select_release([release("v2712.26.0"), release("v3.1.0"), release("v3.0.0")])
        assert chosen is not None
        assert chosen[1] == "v2712.26.0"
    finally:
        updater.VERSION = saved


def test_2712_26_does_not_offer_itself_or_older():
    assert not updater.select_release([release("v2712.26.0"), release("v2612.26.0"), release("v2512.26.0"), release("v2312.1.0"), release("v3.1.0")])


def test_shown_as_2712_26():
    from app.about import release_label
    assert updater.shown_version("2712.26.0") == "2712.26"
    assert updater.shown_version("v2712.26.0") == "2712.26"
    assert release_label("2712.26.0") == "2712.26"
    assert release_label("3.1.0") == "3.1.0"


def test_3_0_comes_after_2712_26_and_reads_3_0():
    chosen = updater.select_release([release("v3000.0.0"), release("v3.0.0"), release("v2612.26.0")])
    assert chosen[1] == "v3000.0.0"
    for real, shown in (("v3000.0.0", "3.0"), ("3000.1.0", "3.1"), ("3000.12.0", "3.12"), ("3000.1.2", "3.1.2"), ("4000.0.0", "4.0"),
                        ("3012.26.0", "3012.26")):
        assert updater.shown_version(real) == shown
    from app.about import release_label
    assert release_label("0.2.5-beta.1") == "0.2.5 Beta 1"


def test_windows_and_store_numbers_fit():
    import version_info
    four = version_info.numbers("2712.26.0")
    assert four == (2712, 26, 0, 0) and all(0 <= n <= 65535 for n in four)
    store = version_info.msix_version("2712.26.0")
    assert all(0 <= int(n) <= 65535 for n in store.split(".")) and store.endswith(".0")


def test_whats_new_finds_2712_26():
    from app.widgets.whats_new import label, number, release_notes
    for language in ("en", "tr"):
        notes = release_notes(language)
        assert number(notes[0][0]) == "2712.26" and label(notes[0][0]) == "Shine Up 2712.26"
        assert notes[0][1], language


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
