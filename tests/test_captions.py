"""Live captions: cutting speech into sentences, the strip on the slide, the settings and fetching the files.
No microphone, model or internet is used. Run: python tests/test_captions.py, or pytest."""
import hashlib
import http.server
import io
import json
import os
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

import apart  # noqa: E402,F401  (first: keeps the user's own files out of it)
from app import caption_models as models  # noqa: E402
from app import caption_engines as engines  # noqa: E402
from app.captions import LANGUAGES, Captions, Script, sentences  # noqa: E402
from app.widgets import caption_window  # noqa: E402
from app.widgets.caption_bar import CaptionBar, Rolling, ShowCaptions, wrapped  # noqa: E402
from app.widgets.caption_window import CaptionWindow, choices  # noqa: E402


def until(true, seconds=10):
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "waited too long"
        app.processEvents()
        time.sleep(.005)


def test_sentences_are_cut_where_they_end():
    assert sentences("Merhaba. Bugün hücreyi") == (["Merhaba."], "Bugün hücreyi")
    assert sentences("3. Sınıf geldi. Dr. Kaya da. Sonra") == (["3. Sınıf geldi.", "Dr. Kaya da."], "Sonra")
    assert sentences("Saat 3.5 oldu mu? Evet! İyi") == (["Saat 3.5 oldu mu?", "Evet!"], "İyi")
    done, rest = sentences("kelime " * 60)
    assert done and all(len(one) <= 220 for one in done) and " ".join(done + [rest.strip()]).split() == ["kelime"] * 60


def test_the_script_grows_and_is_translated_in_order():
    script = Script()
    assert script.hear("Bugün hücreyi") == []
    script.translated(0, "Today the cell", False)
    assert script.other() == "Today the cell"
    assert script.hear("Bugün hücreyi öğreneceğiz. Kitabı") == [(0, "Bugün hücreyi öğreneceğiz.")]
    assert script.other() == "Today the cell" and script.waiting()        # the strip does not go empty meanwhile
    script.translated(0, "Today we learn the cell.")
    script.translated(0, "too late", False)
    assert script.hear("Bugün hücreyi öğreneceğiz. Kitabı açın", True) == [(1, "Kitabı açın")]
    assert script.other() == "Today we learn the cell."
    script.translated(1, "Open the book")
    assert not script.waiting() and script.other() == "Today we learn the cell. Open the book"
    assert script.hear("Yeni") == [] and script.text().endswith("açın Yeni")
    script.clear()
    assert script.text() == "Yeni" and script.count == 2


def test_lines_do_not_jump_while_words_arrive():
    words = [f"kelime{n}" for n in range(400)]
    rolling, seen = Rolling(), None
    for count in range(1, len(words)):
        text = " ".join(words[:count])
        lines = rolling.lines(text, 2, 60, len, 0, len(text))
        assert all(len(line) <= 60 for line in lines) and text.endswith(" ".join(lines))
        if seen and len(seen) == 2:
            assert lines[0] in seen and (lines[1].startswith(seen[1]) or lines[0] == seen[1])
        seen = lines
    assert rolling.begin > 1000                # what rolled away is not laid out again
    assert wrapped("", 60, len) == []


class FakeSpeech:
    """Turns the number of a piece of sound into the words said until then."""
    said = "Merhaba arkadaşlar. Bugün hücrenin yapısını öğreneceğiz".split()

    def hear(self, data, rate, channels, kind):
        if data == b"broken":
            raise RuntimeError("broken")
        count = data[0]
        return " ".join(self.said[:count]), count == len(self.said)


def test_captions_from_sound_to_translation():
    captions = Captions(FakeSpeech, lambda: lambda words: words.upper())
    states = []
    captions.changed.connect(lambda: states.append(captions.state))
    captions.start()
    until(lambda: captions.state == "on")
    for count in range(1, 7):
        captions.work.sound.put((bytes([count]), 16000, 1, "Int16"))
    until(lambda: captions.script.count == 2 and not captions.script.waiting())
    assert captions.script.text() == "Merhaba arkadaşlar. Bugün hücrenin yapısını öğreneceğiz"
    assert captions.script.other() == captions.script.text().upper()
    captions.paused()
    assert captions.script.text() == ""
    captions.work.sound.put((b"broken", 16000, 1, "Int16"))
    until(lambda: captions.state == "failed")
    captions.stop()
    until(lambda: not captions.work.is_alive() and not captions.translate.is_alive())
    captions.deleteLater()


def test_a_model_that_cannot_be_read_is_told():
    def broken():
        raise OSError("no such file")
    captions = Captions(broken)
    captions.start()
    until(lambda: captions.state == "failed")
    captions.stop()


def window_with(**captions):
    window = QWidget()
    window.settings = {"language": "tr", "captions": captions}
    window.save_settings = lambda: None
    return window


def test_the_strip_lies_on_the_slide_and_leaves_with_the_words():
    host = QWidget()
    host.resize(1600, 900)
    host.show()
    script = Script()
    captions = SimpleNamespace(script=script, state="on", translating=False)
    for place in ("bottom", "top"):
        for size in ("small", "medium", "large"):
            bar = CaptionBar(host, lambda: QRectF(0, 0, 1600, 900), {"size": size, "place": place})
            bar.tell(captions)
            assert not bar.isHidden()          # "Listening…" until the first word
            script.hear("Merhaba arkadaşlar bugün hücrenin yapısını öğreneceğiz " * 12)
            bar.tell(captions)
            assert len(bar.shown[1]) == 2 and host.rect().contains(bar.geometry())
            assert (bar.geometry().center().y() > 450) == (place == "bottom")
            tall = bar.height()
            script.hear("Merhaba", True)
            script.clear()
            bar.tell(captions)
            assert bar.isHidden()
            script.hear("Kısa")
            bar.tell(captions)
            assert bar.height() == tall        # one line or two, the strip keeps its height
            script.hear("", True)
            script.clear()
            script.started = False
            bar.deleteLater()


def test_turning_on_asks_for_the_settings_first():
    host = window_with()
    show, asked = ShowCaptions(host, [(host, lambda: QRectF(host.rect()))]), []
    show.settings, show.start = (lambda: asked.append("settings")), (lambda: asked.append("start"))
    kept, models.ready = models.ready, lambda pack: True
    try:
        show.toggle()
        host.settings["captions"] = {"seen": True}
        show.toggle()
        models.ready = lambda pack: False
        show.toggle()
    finally:
        models.ready = kept
    assert asked == ["settings", "start", "settings"]


def test_after_a_pause_the_last_moment_is_heard_again():
    from app.caption_engines import KEPT, Speech
    made = []

    class Recognizer:
        def create_stream(self):
            made.append([])
            return SimpleNamespace(set_option=lambda *_: None, accept_waveform=lambda rate, piece: made[-1].append(len(piece)))
        is_ready, decode_stream = (lambda self, stream: False), (lambda self, stream: None)
        get_result, is_endpoint = (lambda self, stream: " a  b "), (lambda self, stream: len(made[-1]) == 20)
    speech = Speech.__new__(Speech)
    speech.recognizer, speech.language, speech.last = Recognizer(), "tr", []
    speech.begin()
    told = [speech.hear(bytes(3200), 16000, 1, "Int16") for _ in range(20)]
    assert told[0] == ("a b", False) and told[-1] == ("a b", True) and len(made) == 2
    assert KEPT * 16000 <= sum(made[1]) <= KEPT * 16000 + 1600


def test_a_microphone_that_works_is_not_taken_for_broken():
    from PySide6.QtMultimedia import QAudioSource
    from app.captions import broken
    assert not broken(QAudioSource())          # nothing is opened: only what Qt itself says when all is well
    from app.captions import Microphone
    lost, microphone = [], Microphone()
    microphone.lost.connect(lambda: lost.append(1))
    said = SimpleNamespace(name="NoError")
    microphone.source = SimpleNamespace(error=lambda: said, stop=lambda: None, deleteLater=lambda: None)
    microphone.look_after()
    assert not lost
    said.name = "IOError"                       # pulled out
    microphone.look_after()
    assert lost and microphone.source is None


def test_the_settings_are_in_the_menu_on_and_off():
    from PySide6.QtWidgets import QMenu
    from app.window.live import LiveMixin
    for running in (False, True):
        menu, calls = QMenu(), []
        shown = SimpleNamespace(running=lambda: running, toggle=lambda: None, settings=lambda: calls.append(1))
        LiveMixin.add_caption_actions(SimpleNamespace(live_captions=shown), menu)
        menu.actions()[-1].trigger()
        assert calls == [1], running


def test_the_live_button_follows_the_captions():
    from app.widgets.common import LiveIconButton
    from app.window.live import LiveMixin
    on = [False]
    button = LiveIconButton("captions", "x", lambda: None)
    window = SimpleNamespace(caption_button=button, live_captions=SimpleNamespace(running=lambda: on[0], toggle=lambda: None))
    window.refresh_caption_button = lambda: LiveMixin.refresh_caption_button(window)
    button.setChecked(True)                    # clicked, and the settings were closed without turning on
    LiveMixin.toggle_live_captions(window)
    assert not button.isChecked()
    on[0] = True
    window.refresh_caption_button()
    assert button.isChecked()


def test_settings_are_made_whole():
    assert choices(window_with()) == {"mic": "", "speak": "en", "into": "", "both": False, "size": "medium",
                                      "place": "bottom", "seen": False}
    odd = choices(window_with(speak="xx", into="xx", size=4, place=None))
    assert (odd["speak"], odd["into"], odd["size"], odd["place"]) == ("en", "", "medium", "bottom")
    window = window_with()
    window.settings = {"language": "de", "captions": "nonsense"}
    assert choices(window)["speak"] == "de"
    assert choices(window_with(speak="tr", into="en"))["speak"] == "en"      # not offered yet, although it once was


def test_a_language_with_its_own_model_needs_only_that():
    kept, models.ready = models.ready, lambda pack: False
    try:
        assert models.missing("en", "") == ["hear", "hear-en"] and models.missing("de", "tr") == ["hear", "hear-de", "de-en", "en-tr"]
        assert models.missing("tr", "") == [models.SPEECH] == models.missing("nl", "")
    finally:
        models.ready = kept
    assert models.size(models.speech("en")) < 300e6 and models.size(models.speech("de")) < 150e6
    for pack in ("hear", "hear-en", "hear-de", "hear-es"):
        assert all(entry[0].startswith("https://") and entry[0].endswith("/" + entry[3]) for entry in models.files(pack))
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "library.whl"
        with zipfile.ZipFile(archive, "w") as out:
            for name in ("moonshine.dll", "onnxruntime.dll", "cli.py"):
                out.writestr("moonshine_voice/" + name, b"inner")
        models.unpack(archive)
        assert {one.name for one in Path(folder).iterdir()} == models.HEAR_INSIDE


class ByHand(engines.Moonshine):
    """Without its library: `script` is what each look finds."""

    def __init__(self, script):
        self.model = self.stream = None
        self.script, self.last, self.took, self.before, self.begun = script, [], 0.0, "", 0
        self.begin()

    def begin(self):
        self.told, self.fresh, self.age, self.text = set(), 0.0, 0.0, ""
        self.begun += 1

    def add(self, piece, rate):
        self.fresh += len(piece) / rate
        self.age += len(piece) / rate

    def look(self):
        self.fresh = 0.0
        return [line for line in self.script.pop(0) if line[0] not in self.told]


def test_moonshine_lines_become_captions():
    one = ByHand([[(1, "Hello", False)], [(1, "Hello there, good", True), (2, "good people", False)],
                  [(1, "Hello there, good", True), (2, "good people of", False)], [(2, "good people of Rome.", True)],
                  [(3, "Rome. Rome is", False)], [(3, "Rome is", True)]])
    half = bytes(16000)
    assert one.hear(bytes(3200), 16000, 1, "Int16") == ("", False) and len(one.script) == 6     # too little to look
    assert [one.hear(half, 16000, 1, "Int16") for _ in range(6)] == [
        ("Hello", False), ("Hello there, good", True), ("people of", False), ("people of Rome.", True),
        ("Rome. Rome is", False), ("Rome is", True)]
    assert one.begun == 1
    one.age, one.script = 100, [[(4, "Late", True)]]
    assert one.hear(half, 16000, 1, "Int16") == ("Late", True) and one.begun == 2 and one.age > 0


def test_ways_from_one_language_to_another():
    assert models.ways("tr", "en") == ["tr-en"] and models.ways("en", "de") == ["en-de"]
    assert models.ways("tr", "de") == ["tr-en", "en-de"]
    assert models.ways("tr", "") == [] == models.ways("tr", "tr")
    codes = list(LANGUAGES)
    assert len(codes) == 8 and all(models.ways(a, b) for a in codes for b in codes if a != b), "every pair has a way"


def test_the_settings_window():
    kept, models.ready = models.ready, lambda pack: pack in (models.SPEECH, "hear", "hear-en", "hear-de", "hear-es")
    try:
        window = window_with(speak="de")
        dialog = CaptionWindow(window, window, in_show=True, listen=False)
        assert dialog.files.isHidden() and not dialog.both.isEnabled()
        offered = [dialog.speak.itemData(n) for n in range(dialog.speak.count()) if dialog.speak.model().item(n).isEnabled()]
        assert offered == ["en", "de", "es"] and dialog.speak.count() == 8
        dialog.into.setCurrentIndex(dialog.into.findData("tr"))
        assert not dialog.files.isHidden() and dialog.both.isEnabled()
        assert f"{round(models.size(['de-en', 'en-tr']) / 1e6)} MB" in dialog.need.text()
        dialog.speak.setCurrentIndex(dialog.speak.findData("es"))
        assert dialog.into.count() == 8 and dialog.into.currentData() == "tr" and not dialog.files.isHidden()
        dialog.speak.setCurrentIndex(dialog.speak.findData("en"))
        dialog.into.setCurrentIndex(0)
        assert dialog.files.isHidden()
        dialog.go_on()                         # everything is there: kept and closed
        assert dialog.result() and window.settings["captions"]["speak"] == "en" and window.settings["captions"]["seen"]
    finally:
        models.ready = kept


class Server(http.server.BaseHTTPRequestHandler):
    files, cut, asked = {}, {}, []

    def do_GET(self):
        body = self.files[self.path]
        begin = int((self.headers.get("Range") or "bytes=0-").split("=")[1].rstrip("-"))
        self.asked.append((self.path, begin))
        self.send_response(206 if begin else 200)
        self.send_header("Content-Length", str(len(body) - begin))
        self.end_headers()
        self.wfile.write(body[begin:self.cut.pop(self.path, len(body))])
        self.close_connection = True

    def log_message(self, *_words):
        pass


def test_files_are_fetched_checked_and_unpacked():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:bz2") as out:
        for name in sorted(models.SPEECH_INSIDE) + ["../../outside.txt", "README.md"]:
            info = tarfile.TarInfo("model/" + name)
            info.size = 5
            out.addfile(info, io.BytesIO(b"inner"))
    speech, model = packed.getvalue(), os.urandom(300_000)
    Server.files = {"/speech.tar.bz2": speech, "/model.bin": model}

    def entry(name, body, kind="sha256"):
        made = models.fingerprint(kind, len(body))
        made.update(body)
        return f"{address}/{name}", len(body), f"{kind}:{made.hexdigest()}", name
    packs = {models.SPEECH: [entry("speech.tar.bz2", speech)], "tr-en": [entry("model.bin", model, "git")]}
    assert packs["tr-en"][0][2] == "git:" + hashlib.sha1(b"blob 300000\0" + model).hexdigest()
    kept = models.files, models.models_folder
    ends = []

    def fetch():
        one = models.Fetch([pack for pack in packs if not models.ready(pack)])
        one.finished.connect(ends.append)
        count = len(ends)
        one.start()
        until(lambda: len(ends) > count)
        one.deleteLater()
    with tempfile.TemporaryDirectory() as folder:
        models.files, models.models_folder = packs.__getitem__, lambda: Path(folder) / "captions"
        try:
            Server.cut["/model.bin"] = 100_000
            fetch()
            assert ends == ["network"] and models.ready(models.SPEECH) and not models.ready("tr-en")
            assert {one.name for one in models.folder(models.SPEECH).iterdir()} == models.SPEECH_INSIDE | {"ready.json"}
            assert not list(Path(folder).glob("**/outside.txt"))
            fetch()                            # goes on where it was cut off
            assert ends[-1] == "" and models.ready("tr-en") and Server.asked[-1][1] > 0
            assert (models.folder("tr-en") / "model.bin").read_bytes() == model
            (models.folder("tr-en") / "ready.json").write_text(json.dumps({"version": "old"}))
            Server.files["/model.bin"] = os.urandom(300_000)
            fetch()
            assert ends[-1] == "damaged" and not list(models.folder("tr-en").glob("*.part"))
        finally:
            models.files, models.models_folder = kept
            server.shutdown()


def test_the_folder_of_the_files():
    kept = models.home
    with tempfile.TemporaryDirectory() as folder:
        models.home = lambda: Path(folder) / "home"
        try:
            assert models.models_folder() == Path(folder) / "home" / "captions"
            empty, full = Path(folder) / "empty", Path(folder) / "full"
            empty.mkdir()
            full.mkdir()
            (full / "holiday.jpg").write_bytes(b"x")
            models.keep_in(empty)
            assert models.models_folder() == empty
            models.keep_in(full)
            assert models.models_folder() == full / "Shine Up captions"
            (models.home() / "captions-folder.txt").write_text("not a folder", encoding="utf-8")
            assert models.models_folder() == Path(folder) / "home" / "captions"
        finally:
            models.home = kept


def test_every_language_has_the_words():
    from app.core import APP_DIR
    keys = {line.split("\t")[0] for line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines()}
    assert set(caption_window.PROBLEMS.values()) <= keys


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
