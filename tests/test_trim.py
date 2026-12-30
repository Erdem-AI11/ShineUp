r"""Trimmed videos: only the chosen part plays, in the editor, in the window and in the show; saved, undone, exported.
Run: python tests/test_trim.py, or pytest. Silent: every player is muted."""
import json
import os
import sys
import tempfile
import time
from copy import deepcopy
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QByteArray, QEventLoop, QPoint, QRectF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.core as core  # noqa: E402

room = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = room / "projects"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = room / "settings.json"
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr", "animations_enabled": False}))
core.USER_DATA_DIR = room
app = QApplication.instance() or QApplication([])
import app.widgets.media as media  # noqa: E402
import app.widgets.notifications as notes  # noqa: E402
from app import trim  # noqa: E402
from app.widgets import trim_window  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

made = media.MotionClip.__init__


def silent(self, *given):
    made(self, *given)
    if self.player:
        self.audio.setMuted(True)


media.MotionClip.__init__ = silent
notes.store().save = lambda: None
core.set_ui_language("tr")
window = StageOne(None)
window.recovery_dir = room
window.resize(1360, 820)
window.show()
FPS, SECONDS = 30, 4
video = room / "clip.mp4"


def until(what, seconds=10):
    end = time.monotonic() + seconds
    while not what() and time.monotonic() < end:
        QTest.qWait(10)
    return bool(what())


def number(picture):
    """Every picture of the video carries its own number, in black and white bars."""
    image = picture.toImage()
    return sum((image.pixelColor(int((bit + .5) * image.width() / 8), image.height() // 2).lightness() > 128) << bit for bit in range(8))


def make_video():
    import shine_video

    def picture(n):
        image = QImage(320, 180, QImage.Format.Format_RGB32)
        image.fill(QColor("black"))
        p = QPainter(image)
        for bit in range(8):
            if n >> bit & 1:
                p.fillRect(QRectF(bit * 40, 0, 40, 180), QColor("white"))
        p.end()
        return image

    writer, loop, said = shine_video.VideoWriter(video, (picture(n) for n in range(FPS * SECONDS)), FPS * SECONDS, (320, 180)), QEventLoop(), []
    writer.finished.connect(lambda error: (said.append(error), loop.quit()))
    QTimer.singleShot(60000, loop.quit)
    writer.start()
    loop.exec()
    return said == [""]


plays = make_video()                # a computer that cannot write MP4 (a bare server) checks only the rest


def item_of(**more):
    return {"type": "image", "path": str(video), "x": 100, "y": 60, "w": 320, "h": 180, "font": 36, "opacity": 100,
            "color": QColor("white"), **more}


def editor():
    window.start_blank_slide()
    window.close_look_drawers()
    QTest.qWait(150)
    window.pages.setCurrentWidget(window.designer_page)
    canvas = window.slide_canvas
    canvas.items.clear()
    canvas.selected = -1
    return canvas


def clip_of(canvas, n=0):
    return canvas.motion.clips.get(trim.key(canvas.items[n]))


def watch(clip):
    seen = []
    clip.frameChanged.connect(lambda: seen.append(number(clip.frame)))
    return seen


def test_what_a_part_is():
    assert trim.part(item_of()) is None and trim.part(item_of(trim=[1000, 2000])) == (1000, 2000)
    for wrong in ([2000, 1000], [0], "ab", None, [-5, 900], [None, 4], 7, [0, 50], [float("inf"), 3], {}):
        assert trim.part(item_of(trim=wrong)) is None, wrong
    assert trim.part({**item_of(trim=[0, 900]), "path": "a.gif"}) is None and not trim.is_video({"type": "image", "path": "a.png"})
    assert trim.key(item_of()) == str(video) != trim.key(item_of(trim=[1000, 2000]))
    assert trim.tidy(0, 4000, 4000) is None and trim.tidy(0, 3000, 4000) == [0, 3000] and trim.tidy(10, 9000, 4000) == [10, 4000]
    assert trim.clock(65340) == "1:05" and trim.clock(65340, True) == "1:05,3" and trim.clock(3661000) == "1:01:01"
    assert trim.clock(59960, True) == "1:00,0"
    for words, ms in (("1:05.3", 65300), ("65,3", 65300), ("1:02:03", 3723000), ("", None), ("a", None), ("1:", None), ("-4", None), ("1::2", None),
                      ("nan", None), ("9e99", None)):
        assert trim.read_clock(words) == ms, words


def test_only_the_part_plays_on_the_slide():
    if not plays:
        return
    canvas = editor()
    canvas.items.append(item_of(trim=[1000, 2000]))
    canvas.repaint()
    clip = clip_of(canvas)
    seen = watch(clip)
    assert until(lambda: clip.over)
    QTest.qWait(150)
    assert min(seen) in range(30, 34) and max(seen) in (58, 59), seen
    assert clip.position() == 2000 and clip.length() == 1000 and not clip.playing()
    seen.clear()
    clip.toggle()                               # again from its start, not from the video's
    assert until(lambda: clip.over and seen)
    assert min(seen) in range(29, 34) and max(seen) in (58, 59), seen
    canvas.items[0]["trim"] = [3000, 60000]     # longer than the file: to its end
    canvas.repaint()
    clip = clip_of(canvas)
    seen = watch(clip)
    assert until(lambda: clip.over) and max(seen) >= FPS * SECONDS - 2 and min(seen) in range(90, 94), seen
    clip.toggle()
    assert until(lambda: seen[-1] < 100) and min(seen) >= 89, seen
    canvas.items[0]["trim"] = [50000, 60000]    # another, shorter file under this name: all of it
    canvas.repaint()
    clip = clip_of(canvas)
    seen = watch(clip)
    assert until(lambda: seen) and min(seen) < 10


def test_one_video_in_two_parts():
    if not plays:
        return
    canvas = editor()
    canvas.items += [item_of(trim=[500, 1000], video_autoplay=False), item_of(x=500, trim=[3000, 3500], video_autoplay=False)]
    canvas.repaint()
    assert until(lambda: all(clip_of(canvas, n) and not clip_of(canvas, n).frame.isNull() for n in (0, 1)))
    QTest.qWait(200)
    assert [number(clip_of(canvas, n).frame) for n in (0, 1)] == [15, 90]     # each waits at its own start
    assert not any(clip.playing() for clip in canvas.motion.clips.values())
    canvas.set_selection([1])
    bar = window.editor_transport
    assert bar.clip() is clip_of(canvas, 1) and not window.video_panel.isHidden()
    bar.set_start_mode(0)
    assert canvas.items[1]["video_autoplay"] and not canvas.items[0]["video_autoplay"]
    bar.refresh()
    assert bar.slider.maximum() == 500 and bar.clock.text() == "0:00 / 0:00"
    bar.seek(300)
    assert until(lambda: abs(bar.clip().position() - 3300) < 40)
    from app import morph
    assert "trim" in morph.SILENT


def test_trimming_from_the_editor():
    canvas = editor()
    canvas.items.append(item_of())
    canvas.set_selection([0])
    assert not window.video_panel.isHidden() and window.crop_row.isHidden()
    before, asked = trim_window.ask, []
    trim_window.ask = lambda _parent, item: (asked.append(item.get("trim")), (True, [1000, 2500]))[1]
    try:
        window.trim_button.click()
        assert canvas.items[0]["trim"] == [1000, 2500]
        if plays:
            assert until(lambda: canvas.trimmed is None)
            poster = QPixmap()
            poster.loadFromData(QByteArray.fromBase64(canvas.items[0]["poster"].encode()))
            assert number(poster) == 30, number(poster)
        window.undo_design()
        assert "trim" not in canvas.items[0]
        window.redo_design()
        assert canvas.items[0]["trim"] == [1000, 2500]
        steps = len(canvas.undo_stack)
        window.trim_canvas_video(0)             # the same part again is no change
        assert len(canvas.undo_stack) == steps and asked == [None, [1000, 2500]]
        canvas.trimRequested.emit(0)
        assert len(asked) == 3
        trim_window.ask = lambda _parent, _item: (False, None)
        window.trim_canvas_video(0)
        assert canvas.items[0]["trim"] == [1000, 2500]
        trim_window.ask = lambda _parent, _item: (True, None)
        window.trim_canvas_video(0)
        assert "trim" not in canvas.items[0]
        trim_window.ask = lambda _parent, _item: 1 / 0
        canvas.items[0]["locked"] = True
        window.trim_canvas_video(0)
        canvas.items[0] = {**item_of(), "path": str(room / "picture.png")}
        window.trim_canvas_video(0)
        canvas.set_selection([0])
        assert window.video_panel.isHidden()
    finally:
        trim_window.ask = before
    canvas.items[:] = [item_of(trim=[1, 1000]), item_of(path=str(room / "other.mp4"))]
    canvas.selection_group = [0, 1]
    window.swap_images()
    assert "trim" not in canvas.items[0] and canvas.items[1]["trim"] == [1, 1000]


def test_the_window():
    if not plays:
        return
    dialog = trim_window.TrimWindow(window, item_of(trim=[1000, 3000]))
    dialog.show()
    assert until(lambda: dialog.length and not dialog.clip.frame.isNull()) and abs(dialog.length - 4000) < 60
    strip = dialog.strip
    assert until(lambda: len(strip.pictures) == strip.count)
    assert (strip.start, strip.end) == (1000, 3000) and number(dialog.clip.frame) == 30
    assert dialog.lasts.text() == "Süre: 0:02,0" and dialog.boxes["end"].text() == "0:03,0"

    def press(ms, extra=0):
        return QPoint(round(strip.x(ms) + extra), strip.height() // 2)

    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=press(1000, -8))
    QTest.mouseMove(strip, press(1500, -8))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=press(1500, -8))
    assert strip.start == 1500 and strip.end == 3000
    assert until(lambda: number(dialog.clip.frame) == 45)
    QTest.keyClick(strip, Qt.Key.Key_Right)
    assert strip.start == 1600
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, pos=press(3000, 8))
    QTest.mouseMove(strip, press(2000, 8))
    assert strip.end == 2000 and until(lambda: number(dialog.clip.frame) == 59)       # the last picture that stays
    QTest.mouseMove(strip, press(0, 8))
    assert strip.end == 1600 + trim.LEAST                                             # never past the other one
    QTest.mouseMove(strip, press(9000, 8))
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, pos=press(9000, 8))
    assert strip.end == dialog.length and until(lambda: number(dialog.clip.frame) >= 118)
    field = dialog.boxes["end"].lineEdit()
    dialog.boxes["end"].setFocus()
    field.selectAll()
    QTest.keyClicks(field, "0:02,5")
    QTest.keyClicks(field, "x-")
    dialog.boxes["end"].interpretText()
    assert strip.end == 2500, strip.end
    field.selectAll()
    QTest.keyClicks(field, "77")
    dialog.boxes["end"].interpretText()
    assert strip.end == dialog.length
    dialog.place("end", 2200)
    for step in range(60):                      # a quick hand: only the last wish counts
        dialog.place("at", 1600 + step * 9)
        QTest.qWait(3)
    assert until(lambda: number(dialog.clip.frame) == 63)
    dialog.place("start", 1500)
    dialog.place("end", 2000)
    assert until(lambda: dialog.seek_to is None)
    seen = watch(dialog.clip)
    dialog.play_or_stop()
    assert until(lambda: dialog.clip.over)
    assert min(seen) in range(44, 48) and max(seen) in (58, 59), seen
    dialog.take()
    assert dialog.kept == [1500, 2000] and dialog.result() == 1
    dialog.deleteLater()
    dialog = trim_window.TrimWindow(window, item_of(trim=[1000, 3000]))
    dialog.show()
    assert until(lambda: dialog.length)
    dialog.whole.click()
    dialog.take()
    assert dialog.kept is None and dialog.result() == 1
    dialog.deleteLater()


def test_a_broken_file():
    broken = room / "broken.mp4"
    broken.write_bytes(b"no video at all" * 50)
    dialog = trim_window.TrimWindow(window, item_of(path=str(broken)))
    dialog.show()
    assert until(lambda: dialog.view.words), "says that it cannot be opened"
    assert not dialog.done_button.isEnabled()
    dialog.play_or_stop()
    dialog.take()
    dialog.place("start", 500)
    dialog.reject()
    dialog.deleteLater()


def test_in_the_show_and_when_saved():
    from app.widgets.panels import DesignPreview
    canvas = editor()
    canvas.items.append(item_of(trim=[1000, 2000]))
    page = deepcopy(window.capture_design_page()[window.design_index])
    if plays:
        show = DesignPreview(window, [page], 0)
        clip = clip_of(show.renderer)
        seen = watch(clip)
        assert until(lambda: clip.over)
        assert min(seen) in range(30, 34) and max(seen) in (58, 59), seen
        seen.clear()
        QTest.keyClick(show, Qt.Key.Key_V)
        assert until(lambda: seen and clip.over) and min(seen) >= 29, seen
        show.reject()
        show.deleteLater()
    folder = room / "saved"
    folder.mkdir()
    page = {**page, "background": page["background"].name(), "items": [{**one, "color": one["color"].name()} for one in page["items"]]}
    window.store_motion_paths(page, folder, {})
    back = json.loads(json.dumps(page, default=str))
    window.load_motion_paths(back, folder)
    one = window.unpack_page(back)["items"][0]
    assert trim.part(one) == (1000, 2000) and Path(one["path"]).parent == folder / "media" and Path(one["path"]).is_file()


def test_repeated_from_the_desk():
    """The desk's key lets a video begin again at its end, a whole one and a part, also when it has ended already."""
    if not plays:
        return
    canvas = editor()
    canvas.items.extend([item_of(), item_of(x=460)])
    canvas.items[1].update(trim=[1000, 2200])
    motion = media.SlideMotion(canvas)
    bar = media.VideoTransport(motion)
    try:
        for item in canvas.items:
            motion.sync([])
            motion.sync([item])
            clip = next(iter(motion.clips.values()))
            assert until(lambda: clip.length() > 0 and clip.playing())
            bar.populate()
            assert not bar.repeat.isChecked() and not clip.loop
            clip.seek(clip.first + max(0, clip.length() - 200))
            assert until(lambda: clip.over), "without the key it stops at its end"
            bar.repeat.click()
            assert until(lambda: clip.playing() and clip.position() < clip.first + 300), "an ended one starts at once"
            clip.seek(clip.first + max(0, clip.length() - 200))
            assert until(lambda: clip.position() > clip.first + clip.length() - 250)
            assert until(lambda: clip.playing() and clip.position() < clip.first + 300), "and again at its end"
            motion.sync([])                                     # another slide, and back
            motion.sync([item])
            clip = next(iter(motion.clips.values()))
            bar.populate()
            assert clip.loop and bar.repeat.isChecked()
            bar.repeat.click()
            assert not clip.loop and not motion.looping
    finally:
        motion.sync([])
        bar.deleteLater()


def test_words_are_translated():
    for name in ("Trim video", "Starts at", "Ends at", "Whole video", "This video could not be opened.", "The video file is missing.", "Video"):
        assert name in core.LANGUAGE_TABLE, name


if __name__ == "__main__":
    print("plays", plays)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name, flush=True)
    sys.stdout.flush()
    os._exit(0)
