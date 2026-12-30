"""The word cloud: counting, laying out without overlaps, reading on every slide colour, and its window."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.PROJECTS_DIR.mkdir()

from PySide6.QtCore import QRectF, Qt, QTimer                              # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter                         # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
from app.window.main_window import StageOne                                # noqa: E402
from app.word_cloud import (BIG, COLORS, MOST_WORDS, _light, _mask, gather, is_list, lay_out, new_cloud, paint_cloud, pieces_of,   # noqa: E402
                            read_words, readable, word_path, words_of)

window = StageOne(None)
window.recovery_dir = ROOT
window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
window.resize(1360, 820)
window.show()


def counted(text, split=True, language="tr"):
    return {word: often for _key, word, often in read_words(text, split, language=language)}


def test_a_list_stays_a_list_and_a_text_becomes_words():
    assert is_list("yapay zeka\nrobot\nyapay zeka") and is_list("elma, armut, kiraz") and not is_list("Bugün hava çok güzel")
    assert not is_list("elma") and not is_list("")
    assert counted("yapay zeka\nrobot\n\n yapay  zeka ", False) == {"yapay zeka": 2, "robot": 1}
    assert counted("Su ve hava. Su için hava, su bir!") == {"su": 3, "hava": 2}
    assert counted("The sea and the sun: the sea's waves", language="tr") == {"sea": 2, "sun": 1, "waves": 1}, "the text says its language"
    assert counted("Ankara'nın kedisi Ankara’da")["Ankara"] == 2
    assert counted("l'eau est dans la mer et l'eau", language="fr")["eau"] == 2


def test_a_text_about_water_is_not_spanish():
    """"su" is a little word in Spanish: the most important word of the lesson was left out and "ve" was shown."""
    made = counted("Su döngüsü, suyun dolaşmasıdır. Güneş suyu ısıtır ve su buharlaşır. Su hayattır.")
    assert made["su"] == 3 and "ve" not in made, made
    assert counted("Su, su, buhar")["su"] == 2
    assert "la" not in counted("La casa de la playa y el mar", language="tr"), "another language is still seen"


def test_text_from_other_programs():
    import unicodedata
    apart = unicodedata.normalize("NFD", "ağaç güneş ağaç")
    assert counted(apart) == {"ağaç": 2, "güneş": 1} and counted("ağaç\n" + unicodedata.normalize("NFD", "ağaç"), False) == {"ağaç": 2}
    assert counted("öğret\u00admen öğret-\nmen öğretmen") == {"öğretmen": 3}, "words broken at the end of a line"
    assert counted("हिन्दी भाषा हिन्दी", language="en")["हिन्दी"] == 2
    assert set(counted("I don't know, it's good and we'll see the sea", language="en")) == {"know", "good", "see", "sea"}
    assert counted("Atatürk'ün Atatürk`ün Atatürkʼün")["Atatürk"] == 3
    assert "3,5" not in counted("3,5 kilo ve 1.000 lira") and "1.000" in counted("3,5 kilo ve 1.000 lira")


def test_lists_lose_their_bullets_and_keep_their_names():
    assert counted("- Hava\n• Su\n* Ateş\nSu", False) == {"Su": 2, "Hava": 1, "Ateş": 1}
    assert counted("1. Deniz\n2. Kara\n3. Deniz", False) == {"Deniz": 2, "Kara": 1}
    assert set(counted("1. Dünya Savaşı\n2. Dünya Savaşı", False)) == {"1. Dünya Savaşı", "2. Dünya Savaşı"}
    assert set(counted("1. Murat\n2. Murat\n3. Murat", False)) == {"1. Murat", "2. Murat", "3. Murat"}
    assert is_list("elma\tarmut\nelma\tkiraz") and counted("elma\tarmut\nelma\tkiraz", False)["elma"] == 2, "cells of a table"
    long = "Cumhuriyetin ilanından sonraki önemli gelişmeler"
    assert list(counted(long + "\nkısa", False)) == [long, "kısa"]
    cut = list(counted("çok " * 30 + "uzun\nkısa", False))[0]
    assert len(cut) <= 60 and cut.endswith("çok…")


def test_upright_words_stand_on_both_sides():
    words = [(f"kelime{n}", 1) for n in range(40)]
    placed, whole = lay_out(words, 1.8, "Segoe UI", True)
    left = sum(x < whole.center().x() for x, _y, _size, stands in placed if stands)
    assert 3 <= left <= 10, left


def test_many_long_entries_do_not_keep_anyone_waiting():
    import time
    began = time.perf_counter()
    lay_out([(f"Sorumluluk sahibi vatandaşların hakları {n}", 1) for n in range(80)], 1.8, "Segoe UI")
    assert time.perf_counter() - began < 3


def test_capitals_join_and_different_words_do_not():
    assert counted("İstanbul\nistanbul\nİSTANBUL", False) == {"istanbul": 3} or counted("İstanbul\nistanbul\nİSTANBUL", False).popitem()[1] == 3
    made = counted("sınır\nSINIR\nsinir\nSİNİR", False)
    assert sorted(made.values()) == [2, 2], made
    assert len(counted("ice\nICE", False)) == 1, "an English word in a Turkish list"
    assert len(counted("Ice\nICE\nice", False, "en")) == 1
    assert len(gather([("IŞIK", 1), ("ışık", 1)], "en")) == 1


def test_words_can_be_left_out_and_weighed():
    assert [w for _k, w, _n in read_words("a1, b1, c1, c1", False, ["c1"], {"b1": 3})] == ["b1", "a1"]
    assert read_words("a1, b1", False, (), {"a1": -9})[0][2] == 1, "never less than once"
    assert len(read_words("\n".join(f"w{n}" for n in range(300)), False)) == MOST_WORDS
    assert words_of({"words": [["a", 2], ["", 1], ["b"], None, ["c", "x"], ["d", -1], [5, 1]]}) == [("a", 2.0), ("5", 1.0)]


def test_no_word_lies_on_another():
    words = [(word, max(1, 20 // (n + 1))) for n, word in enumerate("su bulut yağmur güneş nehir deniz kar buhar toprak rüzgâr göl dağ".split() * 4)]
    for aspect, upright in ((1.8, False), (.5, True), (4, False)):
        placed, whole = lay_out(words, aspect, "Segoe UI", upright)
        assert len(placed) == len(words) and lay_out(words, aspect, "Segoe UI", upright)[0] == placed, "the same every time"
        seen = {}
        for (word, _n), (x, y, size, stands) in zip(words, placed):
            left, top, rows = _mask(word_path(word, "Segoe UI"), size, stands)
            for n, row in enumerate(rows):
                line, here = int(y) + top + n, row << (2048 + int(x) + left)
                assert not seen.get(line, 0) & here, word
                seen[line] = seen.get(line, 0) | here
        assert max(size for _x, _y, size, _s in placed) == BIG
    grown, _ = lay_out(words[:3], 1.8, "Segoe UI", before={"su": (30.0, 5.0)})
    assert grown[0][:2] == (30.0, 5.0), "a word that has its place keeps it"


def test_more_often_is_bigger():
    import time
    for count in (3, 8, 9, 20, 60):
        words = [(f"kelime{n}", count - n) for n in range(count)]
        began = time.perf_counter()
        placed, _whole = lay_out(words, 1.6, "Segoe UI")
        sizes = [size for _x, _y, size, _stands in placed]
        assert sizes == sorted(sizes, reverse=True) and sizes[0] > sizes[-1] * 1.5, (count, sizes)
        assert time.perf_counter() - began < 3, count


def test_it_can_be_read_on_every_slide():
    for ground in ("#ffffff", "#000000", "#16202c", "#ea3d14", "#808080", "#f2e6c9"):
        for color in COLORS + ("#000000", "#ffffff", "no colour"):
            a, b = sorted((_light(readable(color, ground)), _light(QColor(ground))))
            assert (b + .05) / (a + .05) >= 3, (color, ground)


def test_drawn_at_any_size():
    image = QImage(600, 400, QImage.Format.Format_ARGB32_Premultiplied)
    item = new_cloud(0, 0, 600, 400)
    for words in ([], [["", 1]], [["A", 1]], [["W" * 90, 3], ["😀", 2], ["水", 1]], [[f"w{n}", n + 1] for n in range(90)]):
        for w, h in ((1, 1), (600, 20), (20, 400), (600, 400)):
            image.fill(0)
            painter = QPainter(image)
            boxes = paint_cloud(painter, {**item, "words": words}, QRectF(0, 0, w, h), "#ffffff")
            painter.end()
            assert all(QRectF(-1, -1, w + 2, h + 2).contains(box) for box in boxes if not box.isEmpty()), (words[:2], w, h)


def test_in_the_editor():
    window.start_blank_slide()
    canvas = window.slide_canvas
    canvas.items.clear()

    def teacher():
        dialog = window._cloud_window
        dialog.source.setPlainText("elma, armut, elma, kiraz")
        dialog.changed()
        assert not dialog.switches["split"].isChecked() and [w for _k, w, _n in dialog.shown] == ["elma", "armut", "kiraz"]
        dialog.view.grab()
        from app.word_cloud import layout_of
        there, _ = layout_of(words_of(dialog.item), dialog.item["w"] / dialog.item["h"], dialog.item["font_family"])
        shown = [box.center().x() - dialog.view.boxes[0].center().x() for box in dialog.view.boxes]
        assert all((a > 0) == (b[0] - there[0][0] > 0) for a, b in zip(shown[1:], there[1:])), "as it will be on the slide"
        before = dialog.shown[1][2]
        QTest.mouseClick(dialog.view, Qt.MouseButton.LeftButton, pos=dialog.view.boxes[1].center().toPoint())
        assert dialog.view.pick == 1 and dialog.word_keys["remove"].isVisible()
        dialog.word_keys["larger"].click()
        assert dict((w, n) for _k, w, n in dialog.shown)["armut"] > before
        dialog.choose([w for _k, w, _n in dialog.shown].index("kiraz"))
        dialog.word_keys["remove"].click()
        assert len(dialog.shown) == 2 and dialog.word_keys["back"].isVisible()
        dialog.palettes[1].click()
        dialog.finish.click()
    QTimer.singleShot(0, teacher)
    assert window.add_canvas_cloud()
    item = canvas.items[0]
    assert item["type"] == "cloud" and {w for w, _n in item["words"]} == {"elma", "armut"} and item["skip"] == ["kiraz"]
    assert item["colors"][0] == "#1F6FB5" and not window.cloud_button.isHidden()
    old = dict(item)
    window.ask_cloud = lambda item, fresh: {"words": [["üzüm", 1]], "text": "üzüm", "source": "üzüm"}
    try:
        assert window.edit_canvas_cloud() and canvas.items[0]["words"] == [["üzüm", 1]]
        canvas.undo()
        assert canvas.items[0]["words"] == old["words"]
    finally:
        del window.ask_cloud
    window.capture_design_page()
    import json
    kept = json.loads(json.dumps(window.snapshot_page(window.design_pages[window.design_index])))["items"][-1]
    assert kept["words"] == [list(pair) for pair in old["words"]] and kept["boost"] == old["boost"]
    from app.themes import THEMES, restyle_page
    page = {"items": [dict(item)], "background": QColor("#ffffff")}
    restyle_page(page, next(iter(THEMES)))
    assert page["items"][0]["colors"] != item["colors"]


def test_powerpoint_gets_the_colours_of_its_slide():
    from pptx import Presentation
    import shine_export
    item = {**new_cloud(100, 100, 600, 300, ["#4A515B"]), "words": [["gece", 1]]}
    file = ROOT / "c.pptx"
    shine_export.write_presentation(file, [{"background": QColor("#101418"), "items": [item]}], window.export_item_png, window.export_shape_caption)
    picture = QImage.fromData(Presentation(file).slides[0].shapes[0].image.blob)
    solid = [picture.pixelColor(x, y) for x in range(0, picture.width(), 5) for y in range(0, picture.height(), 5) if picture.pixelColor(x, y).alpha() == 255]
    assert solid and min(_light(color) for color in solid) > .1


# ----- live ------------------------------------------------------------------------------------------------------------
from types import SimpleNamespace                                          # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contest_server import ContestServer                                   # noqa: E402
from app.cloud_live import MOVE, areas, CloudHub                           # noqa: E402
from app.rude_words import rude                                            # noqa: E402


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def test_live_is_not_offered_until_the_server_has_it():
    """What cannot work yet has no button, no line in the help and asks no server."""
    from app import cloud_live
    from app.help_content import EN, TR
    from app.poll_items import asks_phones
    if not cloud_live.OPEN:
        assert not asks_phones(live_item())
        for texts, words in ((EN, ("phone", "live")), (TR, ("telefon", "canlı"))):
            entry = str(next(one for one in texts if one["id"] == "cloud")).lower()
            assert not any(word in entry for word in words), entry
        window.start_blank_slide()
        shown = []

        def teacher():
            dialog = window._cloud_window
            shown.extend([way.isVisibleTo(dialog) for way in dialog.ways.buttons()] + [dialog.live])
            dialog.reject()
        QTimer.singleShot(0, teacher)
        window.add_canvas_cloud()
        assert shown == [False, False, False]
    cloud_live.OPEN = True                                    # the tests below try it all the same


def live_item(**more):
    return {**new_cloud(40, 40, 880, 460), "live": True, "question": "Bugün nasılsın?", "most": 3, "poll_id": "abc", **more}


def started(server, clock, item):
    renderer, drawn = SimpleNamespace(clouds={}), []
    hub = CloudHub(renderer, drawn.append, server, lambda work: work(), now=clock)
    hub.enter([item])
    hub.timer.stop()
    return hub, renderer, drawn


def test_words_come_from_phones():
    server, clock, item = ContestServer(), Clock(), live_item()
    hub, renderer, drawn = started(server, clock, item)
    code = hub.sessions["abc"]["code"]
    assert len(code) == 7 and renderer.clouds["abc"]["state"] == "open" and drawn
    assert server("cloud_info", {"p_code": code, "p_token": "x" * 16}) == {"question": "Bugün nasılsın?", "open": True, "most": 3, "mine": []}

    def send(who, *words):
        return [server("cloud_send", {"p_code": code, "p_token": who * 16, "p_word": word}) for word in words]
    assert send("a", "Mutlu", "mutlu ", "Yorgun!", "aç", "uykulu") == ["ok", "again", "ok", "ok", "full"], "one phone cannot fill the board"
    assert send("b", "MUTLU", "siktir git", "  ") == ["ok", "ok", "bad"]
    hub.tick()
    words = {one["word"] for one in renderer.clouds["abc"]["words"]}
    assert words == {"Mutlu", "Yorgun", "aç"}, words
    assert hub.numbers() == (2, 3)
    top = max(renderer.clouds["abc"]["words"], key=lambda one: hub.sessions["abc"]["to"][one["key"]]["size"])
    assert top["word"] == "Mutlu"
    assert hub.moving() == ["abc"]
    clock.t += MOVE + .01
    assert not hub.moving() and all(one["strength"] == 1 for one in hub.view("abc")["words"])
    seen = len(drawn)
    hub.tick()
    assert len(drawn) == seen, "nothing new, nothing drawn"

    # Everything stays inside its room, now and once the cloud has the whole slide.
    def boxes():
        area = areas(item, None, hub.sessions["abc"]["state"] == "closed")[2]
        image = QImage(960, 540, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        from app.word_cloud import draw_word
        from PySide6.QtCore import QPointF
        made = [draw_word(painter, one["word"], "Segoe UI", area.center() + QPointF(one["x"], one["y"]), one["size"], one["stands"], QColor("red"))
                for one in hub.view("abc")["words"]]
        painter.end()
        assert all(area.adjusted(-1, -1, 1, 1).contains(box) for box in made)
        return made
    boxes()

    # A tap marks a word, a second one takes it out; it stays out when it is sent again, and can be brought back.
    spot = boxes()[0].center()
    gone = hub.at(spot.x(), spot.y())[1]
    assert hub.tap(spot.x(), spot.y()) and renderer.clouds["abc"]["picked"] == gone and len(hub.sessions["abc"]["words"]) == 3
    assert hub.tap(41, 499) and renderer.clouds["abc"]["picked"] is None and not hub.tap(41, 499), "a tap beside it lets go"
    hub.tap(spot.x(), spot.y())
    assert hub.tap(spot.x(), spot.y()) and len(hub.sessions["abc"]["words"]) == 2 and hub.taken_out() == 1
    send("c", "MuTLu", "Yorgun")
    hub.tick()
    assert gone not in [key for key, _w, _n in hub.sessions["abc"]["words"]]
    hub.bring_back()
    assert gone in [key for key, _w, _n in hub.sessions["abc"]["words"]] and not hub.taken_out()

    # "Next" closes it and gives the words the whole slide, "previous" opens it again.
    assert hub.can_advance() and hub.advance() and not hub.can_advance() and hub.can_go_back()
    assert send("d", "geç") == ["closed"] and renderer.clouds["abc"]["state"] == "closed"
    clock.t += 1
    boxes()
    assert not hub.advance() and hub.back() and send("d", "geldi") == ["ok"]

    # Another slide pauses it, and coming back goes on with the same code.
    hub.enter([])
    assert send("e", "yok") == ["closed"] and renderer.clouds == {}
    hub.enter([item])
    assert send("e", "var") == ["ok"] and hub.sessions["abc"]["code"] == code
    hub.shutdown()
    assert not server.clouds and send("f", "son") == ["gone"]


def test_no_connection_at_first():
    server, clock = ContestServer(), Clock()
    server.down = True
    hub, renderer, _drawn = started(server, clock, live_item())
    assert renderer.clouds["abc"]["state"] == "offline"
    server.down = False
    hub.tick()
    assert renderer.clouds["abc"]["state"] == "open" and renderer.clouds["abc"]["code"]
    server.down = True
    hub.tick()
    assert renderer.clouds["abc"]["state"] == "open", "one lost answer changes nothing on the board"
    hub.shutdown()


def test_rude_words():
    # Written turned by 13 letters, as in the app.
    import codecs
    for word in codecs.decode("nzx fvxgve FVXGVE f1xg1e s-h-p-x shhhhpx", "rot13").split():
        assert rude(word), word
    for word in ("götürmek", "got", "pic", "amca", "amaç", "tasarım", "şikayet", "I am happy", "Shitake", "class", "cocktail", "hukuk", "con", "sikke"):
        assert not rude(word), word


def test_live_in_the_window_and_in_a_show():
    from app.widgets.solo_show import SoloShow
    import app.poll_items as poll_items
    server = ContestServer()
    window.start_blank_slide()
    canvas = window.slide_canvas
    canvas.items.clear()

    def teacher():
        dialog = window._cloud_window
        dialog.ways.button(1).click()
        dialog.question.setPlainText("Su deyince\naklına ne geliyor?")
        dialog.mosts.button(0).click()
        dialog.view.grab()
        dialog.finish.click()
    QTimer.singleShot(0, teacher)
    assert window.add_canvas_cloud()
    item = canvas.items[0]
    assert item["live"] and item["most"] == 1 and item["question"] == "Su deyince aklına ne geliyor?" and item["poll_id"] and not item["words"]
    from app.show_move import can_move
    assert not can_move(item)
    canvas.set_selection([0])
    canvas.copy_selection() if hasattr(canvas, "copy_selection") else None
    window.capture_design_page()
    old, poll_items._call = poll_items._call, lambda name, body, token=None: server(name, body)
    show = SoloShow(window, window.design_pages, window.design_index)
    try:
        show.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        show.resize(960, 540)
        show.show()

        def wait(what):
            for _ in range(200):
                if what():
                    return True
                QTest.qWait(20)
            return False
        assert wait(lambda: server.clouds) and wait(lambda: show.renderer.clouds[item["poll_id"]]["code"])
        code = next(iter(server.clouds))
        for n in range(12):
            server("cloud_send", {"p_code": code, "p_token": f"{n:016d}", "p_word": "deniz" if n < 6 else f"kelime {n}"})
        clouds = show.polls.clouds
        clouds.tick()
        assert wait(lambda: len(clouds.sessions[item["poll_id"]]["words"]) == 7) and wait(lambda: not clouds.moving())
        index = show.index
        show.go(1)
        assert show.index == index and clouds.sessions[item["poll_id"]]["state"] == "closed", "the first step only closes it"
        show.reject()
        assert wait(lambda: not server.clouds), "nothing is kept once the show is over"
    finally:
        show.reject()
        if show.__dict__.get("_polls") is not None:
            show.polls.pool.shutdown(wait=True)        # what is still on its way goes to the server of this test
        poll_items._call = old


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
