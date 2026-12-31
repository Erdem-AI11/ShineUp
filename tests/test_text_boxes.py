"""Text boxes as a teacher uses them: put down, written in, widened, turned, some words made bold, undone, emptied.
Run: python tests/test_text_boxes.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
(ROOT / "screen.json").write_text(json.dumps({"screens": [{"name": "desk", "x": 0, "y": 0, "width": 1920, "height": 1080,
                                                           "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
os.chdir(ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=screen.json"
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.MEDIA_DIR = ROOT / "assets" / "media"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr", "theme_mode": "light", "animations_enabled": False}))

from PySide6.QtCore import QPoint, QPointF, Qt                             # noqa: E402
from PySide6.QtGui import QColor, QKeySequence, QTextCursor                        # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
import app.widgets.name_dialog as name_dialog                              # noqa: E402
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
name_dialog.ask_presentation_name = lambda *k, **m: "Text"
from app.widgets.canvas import SlideCanvas                                 # noqa: E402
from app.window.main_window import StageOne                                # noqa: E402

Left, Key, No, Ctrl = Qt.MouseButton.LeftButton, Qt.Key, Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier
window = StageOne()
window.recovery_dir = ROOT / "recovery"        # at once: it looks for drafts half a second after it is made
window.resize(1500, 850)
window.show()
QTest.qWait(300)
window.activateWindow()
window.start_blank_slide()
window.pages.setCurrentWidget(window.create_page)
QTest.qWait(300)
canvas: SlideCanvas = window.slide_canvas
LONG = "Su dongusu nedir ve neden onemlidir bunu bu derste birlikte ogrenecegiz"


def at(x, y):
    return QPoint(round(x * canvas.width() / canvas.slide_w), round(y * canvas.height() / canvas.slide_h))


def pull(x0, y0, x1, y1):
    QTest.mousePress(canvas, Left, No, at(x0, y0))
    for part in (.3, .7, 1):
        QTest.mouseMove(canvas, at(x0 + (x1 - x0) * part, y0 + (y1 - y0) * part))
    QTest.mouseRelease(canvas, Left, No, at(x1, y1))
    app.processEvents()


def put(x, y, words="", to=None):
    """A box on an empty slide: with a click, or pulled open to `to`."""
    canvas.release_selection()
    canvas.items, canvas.undo_stack, canvas.redo_stack = [], [], []
    window.arm_text_box()
    pull(x, y, *(to or (x, y)))
    assert canvas.inline_editor is not None
    QTest.keyClicks(canvas.inline_editor, words)
    return canvas.items[0]


def handle(name):
    return canvas.get_resize_handles(canvas.items[0])[name]


def mark(first, last):
    cursor = canvas.inline_editor.textCursor()
    cursor.setPosition(first)
    cursor.setPosition(last, QTextCursor.MoveMode.KeepAnchor)
    canvas.inline_editor.setTextCursor(cursor)


def low(box):
    return box["y"] + canvas.text_layout(box).boundingRect().bottom()


def test_a_new_box_widens_with_the_words():
    box = put(200, 100, "Su dongusu nedir")
    one = canvas.required_text_height({**box, "w": 5000})
    assert box["w"] > 230 and box["h"] <= one + 1 and abs(box["x"] - 200) < 1, box     # one line
    QTest.keyClicks(canvas.inline_editor, LONG)
    assert box["x"] + box["w"] <= canvas.slide_w and box["w"] >= 700
    put(200, 100, LONG, to=(500, 200))
    assert abs(canvas.items[0]["w"] - 300) < 2                                 # a width drawn by hand is kept
    box = put(700, 430, LONG)
    assert box["x"] >= 0 and box["x"] + box["w"] <= canvas.slide_w and box["y"] + box["h"] <= canvas.slide_h
    assert box["w"] > 400                                                      # not a thin column by the edge


def inked(image, box):
    """How many points of the box are not the slide's own colour."""
    wide, high = image.width() / canvas.slide_w, image.height() / canvas.slide_h
    ground = image.pixel(round(20 * wide), round(500 * high))
    return sum(image.pixel(x, y) != ground
               for x in range(round((box["x"] + 6) * wide), round((box["x"] + box["w"] - 6) * wide), 2)
               for y in range(round((box["y"] + 6) * high), round((box["y"] + box["h"] - 6) * high), 2))


def test_a_box_with_nothing_in_it_stays_where_it_was_put():
    from app.widgets.solo_show import SoloShow
    ways = (lambda: put(200, 100), lambda: put(200, 100, to=(500, 200)), lambda: canvas.place_text(200, 100))
    for way in ways:
        canvas.release_selection()
        canvas.items, canvas.undo_stack, canvas.redo_stack = [], [], []
        way()
        box = canvas.items[0]
        QTest.mouseClick(canvas, Left, No, at(800, 480))
        QTest.qWait(3300 if way is ways[0] else 20)                             # an emptied one would be gone by now
        assert canvas.items == [box] and box["text"] == "" and canvas.selected == -1 and canvas.inline_editor is None
        assert len(canvas.undo_stack) == 1 and canvas.saved_items() == [box]
    QTest.mouseMove(canvas, at(800, 480))
    QTest.qWait(50)
    # The editor says what it is; the small pictures, the show, print and every file do not have it.
    assert inked(canvas.grab().toImage(), box) > 20
    window.capture_design_page()
    page = window.design_pages[window.design_index]
    assert page["items"] and inked(window.render_design_page(page, 960, 960), box) == 0
    assert inked(window.create_slide_image(960, 960), box) == 0
    show = SoloShow(window, [page], 0)
    show.resize(960, 540)
    show.show_page()
    assert inked(show.pixmap.toImage(), box) == 0
    show.close()
    show.deleteLater()
    assert [row[1] for row in window._layer_labels()] == ["Yeni metin"]
    # Later it is written in, and is a box like any other.
    canvas.start_inline_edit(box, QPoint())
    QTest.keyClicks(canvas.inline_editor, "Su")
    QTest.mouseClick(canvas, Left, No, at(800, 480))
    assert box["text"] == "Su" and "unwritten" not in box and canvas.items == [box]


def test_an_unwritten_box_is_kept_in_the_file_and_is_empty_in_powerpoint():
    put(200, 100)
    QTest.mouseClick(canvas, Left, No, at(800, 480))
    assert window.save_design_project()
    window.open_project(window.active_project_path)
    QTest.qWait(200)
    found = [item for item in canvas.items if item.get("unwritten")]
    assert len(found) == 1 and found[0]["text"] == "" and abs(found[0]["x"] - 200) < 1
    from pptx import Presentation
    import shine_export
    file = ROOT / "waiting.pptx"
    shine_export.write_presentation(file, window.capture_design_page(), window.export_item_png, window.export_shape_caption)
    words = [shape.text_frame.text for slide in Presentation(str(file)).slides for shape in slide.shapes if shape.has_text_frame]
    assert "Yeni metin" not in words, words
    window.start_blank_slide()
    QTest.qWait(100)


def test_a_written_box_stays_and_goes_in_one_step():
    box = put(200, 100)
    window.property_bold.toggle()                                              # it was given a look: it is wanted
    QTest.mouseClick(canvas, Left, No, at(800, 480))
    assert canvas.items == [box]
    put(200, 100, "a")
    QTest.mouseClick(canvas, Left, No, at(800, 480))
    assert len(canvas.items) == 1
    canvas.undo()
    assert canvas.items == []                                                  # one step back, not two
    canvas.redo()
    assert canvas.items[0]["text"] == "a"


def test_esc_keeps_it_chosen_and_letters_go_on():
    box = put(200, 100, "Su")
    QTest.keyClick(canvas.inline_editor, Key.Key_Escape)
    assert canvas.inline_editor is None and canvas.selected == 0
    QTest.keyClick(canvas, Key.Key_X)
    assert canvas.inline_editor is not None and box["text"].lower() == "sux"


def test_the_frame_holds_the_words():
    box = put(200, 100, LONG)
    canvas.finish_inline_edit()
    x, y = handle("e")
    pull(x, y, x - 300, y)
    assert low(box) <= box["y"] + box["h"] + 1
    tall = box["h"]
    x, y = handle("e")
    pull(x, y, x + 300, y)
    assert box["h"] < tall                                                     # it closes round the words again
    x, y = handle("s")
    pull(x, y, x, y - 300)
    assert low(box) <= box["y"] + box["h"] + 1
    foot = box["y"] + box["h"]
    x, y = handle("n")
    pull(x, y, x, y + 300)
    assert low(box) <= box["y"] + box["h"] + 1 and abs(box["y"] + box["h"] - foot) < 1
    x, y = handle("s")
    pull(x, y, x, y + 100)
    room = box["h"]
    x, y = handle("e")
    pull(x, y, x + 40, y)
    assert box["h"] == room                                                    # room made on purpose stays


def test_bold_does_not_throw_it_off_the_slide():
    box = put(200, 100, LONG)
    canvas.finish_inline_edit()
    before = box["x"], box["w"]
    window.property_bold.toggle()
    assert box["bold"] and (box["x"], box["w"]) == before and low(box) <= box["y"] + box["h"] + 1
    window.property_size.setValue(60)
    assert 0 <= box["x"] and box["x"] + box["w"] <= canvas.slide_w and low(box) <= box["y"] + box["h"] + 1


def test_marked_words_have_a_look_of_their_own():
    box = put(100, 60, "Su her zaman 100 derecede kaynar")
    editor = canvas.inline_editor
    mark(13, 25)
    window.property_bold.click()
    assert box["runs"] == [[13, 25, {"bold": True}]] and not box["bold"] and window.property_bold.isChecked()
    QTest.keyClick(editor, Key.Key_U, Ctrl)
    canvas.set_marked_look("color", "#e8401c")
    assert box["runs"] == [[13, 25, {"bold": True, "underline": True, "color": "#e8401c"}]]
    mark(0, 2)
    assert not window.property_bold.isChecked()
    mark(13, 25)
    window.property_size.setValue(44)                                          # another setting leaves the box's own look alone
    assert not box["bold"] and box["runs"][0][2]["bold"] and box["font"] == 44
    window.property_bold.click()
    assert "bold" not in box["runs"][0][2]
    canvas.finish_inline_edit()
    kept = [list(run) for run in box["runs"]]
    canvas.start_inline_edit(box, QPoint())
    canvas.inline_editor.moveCursor(QTextCursor.MoveOperation.Start)
    QTest.keyClicks(canvas.inline_editor, "a")                                  # opened again: the looks are there and move along
    assert box["runs"] == [[start + 1, end + 1, style] for start, end, style in kept]


def test_undo_while_writing():
    box = put(200, 100, "Su")
    canvas.finish_inline_edit()
    canvas.start_inline_edit(box, QPoint())
    canvas.inline_editor.moveCursor(QTextCursor.MoveOperation.End)
    QTest.keyClicks(canvas.inline_editor, "lar akar")
    window.undo_design()
    assert canvas.items[0]["text"] == "Su" and canvas.inline_editor is None     # it used to swallow what came next
    canvas.add_shape("ellipse") if hasattr(canvas, "add_shape") else None
    box = put(200, 100, "bir iki uc")
    QTest.keyClick(canvas.inline_editor, Key.Key_Z, Ctrl)
    assert "bir" not in box["text"]                                            # one step, not letter by letter


def test_an_emptied_box_goes_and_comes_back():
    box = put(200, 100, "Su")
    canvas.finish_inline_edit()
    canvas.start_inline_edit(box, QPoint())
    canvas.inline_editor.selectAll()
    QTest.keyClick(canvas.inline_editor, Key.Key_Delete)
    QTest.mouseClick(canvas, Left, No, at(800, 480))
    QTest.qWait(3300)
    assert canvas.items == []
    canvas.undo()
    assert [item["text"] for item in canvas.items] == ["Su"]


def test_a_turned_box_keeps_its_first_line():
    box = put(300, 150, "Bir")
    canvas.finish_inline_edit()
    box["rotation"] = 30
    from PySide6.QtGui import QTransform

    def corner():
        middle = QPointF(box["x"] + box["w"] / 2, box["y"] + box["h"] / 2)
        return QTransform().translate(middle.x(), middle.y()).rotate(30).translate(-middle.x(), -middle.y()).map(QPointF(box["x"], box["y"]))
    before = corner()
    canvas.start_inline_edit(box, QPoint())
    canvas.inline_editor.moveCursor(QTextCursor.MoveOperation.End)
    canvas.inline_editor.insertPlainText("\niki\nuc")
    canvas.grab()
    assert box["rotation"] == 30                                               # painted upright, not kept upright
    canvas.finish_inline_edit()
    assert (corner() - before).manhattanLength() < .5


def test_a_list_begun_by_typing_stands_to_the_left():
    box = put(100, 60, "- Bir")
    assert box["lists"] and box["alignment"] == "left" and window.property_alignment == "left"
    window.property_size.setValue(54)
    assert box["alignment"] == "left"


def test_letters_do_not_move_when_the_writing_ends():
    box = put(100, 60, LONG, to=(800, 80))
    for size in (18, 27, 36, 47):
        box["font"] = size
        canvas.position_inline_editor()
        paper = canvas.inline_editor.document()
        first = paper.firstBlock()
        app.processEvents()
        canvas.inline_editor.grab()
        layout, block = canvas.text_layout(box), first.layout()
        scale = canvas.width() / canvas.slide_w
        assert layout.lineCount() == block.lineCount(), (size, layout.lineCount(), block.lineCount(), first.text(), first.isVisible())
        for number in range(layout.lineCount()):
            drawn, written = layout.lineAt(number), block.lineAt(number)
            assert drawn.textStart() == written.textStart(), size
            assert abs(drawn.naturalTextWidth() * scale - written.naturalTextWidth()) < 3, size


def test_keys_of_the_editor():
    put(200, 100, "Su")
    canvas.finish_inline_edit()
    canvas.duplicate_selected()
    canvas.select_all()
    assert sorted(canvas.selection_group) == [0, 1]
    canvas.cut_selected()
    assert canvas.items == []
    canvas.paste_clipboard()
    assert len(canvas.items) == 2
    assert QKeySequence("Alt+=").toString(QKeySequence.SequenceFormat.NativeText) == "Alt+="
    assert QKeySequence("Ctrl+C").toString(QKeySequence.SequenceFormat.NativeText) == "Ctrl+C"


def test_words_stay_readable_on_a_dark_slide():
    from app.poll_items import new_poll
    box = put(100, 60, "Isi")
    canvas.finish_inline_edit()
    canvas.add_formula("x^2", QColor("#1f2328"), 200, 300)
    canvas.add_shape("rectangle")
    card = canvas.items[-1]
    card.update(x=500, y=300, w=300, h=150, color=QColor("#ffffff"))
    canvas.items.append({**box, "x": 550, "y": 340, "w": 100, "h": 50, "text": "on a card"})
    own = {**box, "x": 100, "y": 450, "text": "own", "color": QColor("#cc2200")}
    canvas.items.append(own)
    window.add_canvas_chart("column")
    canvas.items.append(new_poll(600, 60, 300, 200, "?", ["1", "2"]))
    window.apply_background_preset("midnight")
    assert [QColor(canvas.items[n]["color"]).name() for n in (5, 6)] == ["#d5dae2", "#ffffff"]
    assert canvas._auto_text_color().name() == "#ffffff"
    assert [QColor(canvas.items[n]["color"]).name() for n in (0, 1, 3, 4)] == ["#ffffff", "#ffffff", "#000000", "#cc2200"]
    canvas.undo()
    assert [QColor(canvas.items[n]["color"]).name() for n in (0, 1)] == ["#000000", "#1f2328"] and canvas.background.name() == "#ffffff"
    canvas.set_selection([0])
    canvas.copy_selected()
    canvas.background = QColor("#101820")
    canvas.paste_clipboard()                                                    # brought from a light slide to a dark one
    assert QColor(canvas.items[-1]["color"]).name() == "#ffffff" and canvas.items[-1]["x"] == canvas.items[0]["x"] + 18
    canvas.background = QColor("#ffffff")


def test_the_slide_list_keeps_its_keys():
    put(100, 60, "Bir")
    canvas.finish_inline_edit()
    canvas.copy_selected()
    window.new_slide_by_key()
    strip = window.slide_strip
    QTest.mouseClick(strip.viewport(), Left, No, strip.visualItemRect(strip.item(1)).center())
    strip.setFocus()
    strip.setCurrentRow(0)
    assert window.design_index == 0 and window.focusWidget() is strip          # it used to go to the slide: Delete did nothing
    strip.setCurrentRow(1)
    QTest.keyClick(strip, Key.Key_V, Ctrl)
    assert [item["text"] for item in canvas.items] == ["Bir"] and round(canvas.items[0]["x"]) == 100     # the same place as on the first
    window.delete_design_page()
    assert len(window.design_pages) == 1 and window.focusWidget() is strip
    window.undo_design()
    assert len(window.design_pages) == 2


def test_any_photograph_can_be_the_background():
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QFileDialog
    put(100, 60)
    canvas.finish_inline_edit()
    tall = QImage(600, 900, QImage.Format.Format_RGB32)
    tall.fill(QColor("#335577"))
    tall.save(str(ROOT / "tall.png"))
    kept, QFileDialog.getOpenFileName = QFileDialog.getOpenFileName, staticmethod(lambda *a, **k: (str(ROOT / "tall.png"), ""))
    try:
        window.choose_background_image()
    finally:
        QFileDialog.getOpenFileName = kept
    canvas.grab()
    picture = canvas._background_pixmap
    assert abs(picture.width() / picture.height() - canvas.slide_w / canvas.slide_h) < .01
    canvas.background_image = ""


def test_a_comment_is_not_hidden_behind_a_drawer():
    put(100, 60, "Bir")
    canvas.finish_inline_edit()
    window.choose_shape_animation()
    assert not window.entrance_drawer.isHidden()
    window.new_comment()
    assert window.entrance_drawer.isHidden() and window.inspector_stack.currentIndex() == 2
    window.show_inspector_page(0)


def test_the_panel_leaves_the_words_marked():
    import app.window.editor_text as editor_text
    box = put(100, 60, "Su her zaman")
    mark(3, 6)
    window.property_bold.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    scroll = window.property_bold.parentWidget()
    while scroll.objectName() != "inspectorScroll":
        scroll = scroll.parentWidget()
    scroll.setFocus(Qt.FocusReason.MouseFocusReason)                           # what Qt does at a click on B, which takes none itself
    QTest.qWait(30)
    assert canvas.words_marked() and window.focusWidget() is canvas.inline_editor
    kept = editor_text.get_color
    editor_text.get_color = lambda *a: (canvas.finish_inline_edit(), QColor("#e8401c"))[1]      # its window takes the focus
    try:
        window.choose_text_color()
    finally:
        editor_text.get_color = kept
    assert box["runs"] == [[3, 6, {"color": "#e8401c"}]] and QColor(box["color"]).name() == "#000000" and canvas.words_marked()
    canvas.finish_inline_edit()


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print(name, "ok", flush=True)
canvas.release_selection()
os._exit(0)
