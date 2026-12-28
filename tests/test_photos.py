"""Photos from the internet, against a small server of our own: searching, paging, adding, and every way it can go wrong."""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE, core.MEDIA_DIR = ROOT / "p", ROOT, ROOT / "s.json", ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()

from PySide6.QtCore import QBuffer, QIODevice, QPoint, Qt                  # noqa: E402
from PySide6.QtGui import QColor, QImage                                   # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
from app import photo_search                                               # noqa: E402

asked, mode = [], {"now": "fine"}


def jpeg(w, h, colour):
    image = QImage(w, h, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPG")
    return bytes(buffer.data())


SMALL, LARGE = jpeg(300, 200, "#c04040"), jpeg(1280, 853, "#c04040")


class Server(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, code, data, kind="image/jpeg"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        asked.append(body)
        if mode["now"] == "busy":
            return self.send(429, b"{}", "application/json")
        if mode["now"] == "junk":
            return self.send(200, b"[1", "application/json")
        if body["q"] == "slow":
            time.sleep(.6)
        base = f"http://127.0.0.1:{self.server.server_port}"
        first = (body["page"] - 1) * 30 + (1000 if body["q"] == "slow" else 0)
        photos = [] if body["q"] == "nothing" else [
            {"id": first + n, "by": f"P{n}", "page": base, "tags": "a, b", "w": 640, "h": 300 + n * 20, "tiny": f"{base}/tiny",
             "small": f"{base}/{'gone' if n == 1 else 'small'}", "large": f"{base}/{'gone' if n == 2 else 'text' if n == 3 else 'large'}"}
            for n in range(1, 31)]
        self.send(200, json.dumps({"photos": photos, "more": body["page"] < 3}).encode(), "application/json")

    def do_GET(self):
        if self.path == "/gone":
            return self.send(404, b"")
        self.send(200, b"<html>no picture</html>" if self.path == "/text" else LARGE if self.path == "/large" else SMALL)


server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
threading.Thread(target=server.serve_forever, daemon=True).start()

# Only Pixabay's addresses are opened.
assert photo_search.trusted("https://cdn.pixabay.com/a.jpg") and photo_search.trusted("https://pixabay.com/get/a")
for bad in ("http://pixabay.com/a", "https://pixabay.com.evil.com/a", "https://evilpixabay.com/a", "file:///c:/a", "", None):
    assert not photo_search.trusted(bad), bad
good = {"id": 1, "w": 10, "h": 10, "small": "https://pixabay.com/s", "large": "https://pixabay.com/l", "page": "javascript:x"}
photos, more = photo_search.read_answer(json.dumps({"photos": [good, {**good, "large": "https://x.com/l"}, {"id": "?"}], "more": 1}))
assert len(photos) == 1 and more and photos[0]["page"] == photo_search.HOME
photo_search.trusted = lambda address: str(address).startswith("http://127.0.0.1")
photo_search.API = f"http://127.0.0.1:{server.server_port}/photos"
photo_search.PhotoSource.__init__.__defaults__ = (None, photo_search.API)

from app.window.main_window import StageOne                                # noqa: E402

window = StageOne(None)
window.recovery_dir = ROOT
window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
window.resize(1360, 820)
window.show()
QTest.qWait(300)                                  # the start page has come in
window.start_blank_slide()
QTest.qWait(300)
canvas = window.slide_canvas
canvas.items.clear()


def until(true, seconds=6):
    end = time.time() + seconds
    while not true():
        assert time.time() < end, "took too long"
        QTest.qWait(15)


window.open_photo_drawer()
picker, grid = window.photo_picker, window.photo_picker.grid
until(lambda: grid.photos)
assert asked == [{"q": "", "lang": core.current_language(), "page": 1}] and not window.photo_drawer.isHidden()
until(lambda: grid.small and not picker.source.small_ones)
assert 1 in grid.small, "the smallest picture stands in for a small one that is gone"
assert len(grid.small) < 30, "only what is near is fetched"

# One search for a word, whatever the number of letters; an answer that comes late is not shown.
picker.field.setText("slow")
picker.search()
QTest.qWait(100)
QTest.keyClicks(picker.field, " cat")
until(lambda: len(asked) == 3 and grid.photos)
QTest.qWait(700)
assert asked[-1]["q"] == "slow cat" and len(asked) == 3 and all(photo["id"] < 1000 for photo in grid.photos)

# More on the way down, each once, until there are no more.
for _ in range(12):
    grid.verticalScrollBar().setValue(grid.verticalScrollBar().maximum())
    QTest.qWait(60)
until(lambda: grid.verticalScrollBar().setValue(grid.verticalScrollBar().maximum()) or len(grid.photos) >= 90)
QTest.qWait(300)
assert [one["page"] for one in asked[2:]] == [1, 2, 3] and len(grid.photos) == 90
assert len({photo["id"] for photo in grid.photos}) == 90
for a, one in enumerate(grid.boxes):
    assert not any(one.intersects(other) for other in grid.boxes[a + 1:a + 6])

# A click adds the photo once, in its own proportions; the file is Shine Up's own.
grid.verticalScrollBar().setValue(0)
spot = next(box for photo, box in zip(grid.photos, grid.boxes) if photo["id"] == 4).center().toPoint()
QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=spot)
QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=spot)
until(lambda: canvas.items)
QTest.qWait(200)
item, = canvas.items
assert Path(item["path"]).parent == ROOT / "assets" / "photos" and Path(item["path"]).is_file()
assert abs(item["w"] / item["h"] - 1280 / 853) < .02 and not grid.busy
window.undo_design()
assert not canvas.items

# Dropped where it is let go, now from the file that is here already.
window.drop_photo(4, QPoint(round(canvas.width() * .25), round(canvas.height() * .25)))
until(lambda: canvas.items)
item = canvas.items[0]
assert abs(item["x"] + item["w"] / 2 - canvas.slide_w / 4) < 6 and abs(item["y"] + item["h"] / 2 - canvas.slide_h / 4) < 6

# A photo that is gone, or is no picture, says so and adds nothing.
for number in (2, 3):
    picker.lost.hide()
    picker.take(next(photo for photo in grid.photos if photo["id"] == number))
    until(lambda: not picker.lost.isHidden())
    assert len(canvas.items) == 1 and not grid.busy and not (ROOT / "assets" / "photos" / f"pixabay-{number}.jpg").exists()

# Nothing found, a busy server, an answer without sense, no internet; then all is well again.
picker.field.setText("nothing")
picker.search()
until(lambda: not grid.loading)
assert not grid.photos and grid.note.startswith("Nothing") and picker.again.isHidden()
for state, words in (("busy", "Photos cannot"), ("junk", "Photos cannot")):
    mode["now"] = state
    picker.field.setText(state)
    picker.search()
    until(lambda: not grid.loading)
    assert grid.note.startswith(words) and not picker.again.isHidden()
mode["now"] = "fine"
api, picker.source.api = picker.source.api, "http://127.0.0.1:9/photos"
picker.again.click()
until(lambda: not grid.loading)
assert grid.note == "No internet connection"
picker.source.api = api
picker.again.click()
until(lambda: grid.photos)
assert picker.again.isHidden()
window.close_look_drawers()
assert window.photo_drawer.isHidden() and not grid.spin.isActive()
print("photos ok")
sys.stdout.flush()
os._exit(0)
