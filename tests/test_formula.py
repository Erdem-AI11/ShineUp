r"""Formulas, x² and H₂O: written, drawn, on slides, in questions, and through PowerPoint and back.
Run: python tests/test_formula.py, or pytest."""
import json
import os
import random
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QTextCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.core as core  # noqa: E402

room = Path(tempfile.mkdtemp())
core.PROJECTS_DIR = room / "projects"
core.PROJECTS_DIR.mkdir()
core.SETTINGS_FILE = room / "settings.json"
core.SETTINGS_FILE.write_text(json.dumps({"language": "tr"}))
core.USER_DATA_DIR = room
app = QApplication.instance() or QApplication([])
import app.widgets.notifications as notes  # noqa: E402
from app.window.main_window import StageOne  # noqa: E402

notes.store().save = lambda: None
window = StageOne(None)
window.recovery_dir = room
window.show()
from app import formula  # noqa: E402
from app.widgets import formula_edit  # noqa: E402
from app.widgets.sentence_field import SentenceField  # noqa: E402

core.set_ui_language("tr")
ROOTS = r"x=\frac{−b±\sqrt{b^2−4ac}}{2a}"
SAMPLES = (ROOTS, r"∑_{n=1}^∞\frac{1}{n^2}", r"\sqrt[3]{x}", r"\begin{cases}2x+y=5\\x−y=1\end{cases}", r"(\begin{matrix}1&2\\3&4\end{matrix})^2",
           r"\lim _{x→0}\frac{\sin x}{x}", r"\vec{AB}+\hat{a}", r"6\text{CO}_2+\text{H}_2\text{O}", r"|\frac{a}{b}|", r"\{1;2\}")


def fresh():
    window.start_blank_slide()
    canvas = window.slide_canvas
    canvas.items.clear()
    canvas.selected = -1
    return canvas


def answer(text):
    formula_edit.ask = lambda _parent, before="": text


def test_written_and_read_again():
    for text in SAMPLES:
        assert formula.tidy(text) == text, formula.tidy(text)
        assert not formula.drawn(text).path.isEmpty()
    assert formula.tidy(r"\left(\dfrac{\alpha}{2}\right)\leq\pi") == r"(\frac{α}{2})≤π"
    pieces = r"\frac \sqrt [ ] { } ^ _ & \\ \begin{cases} \end{cases} a 1 + ( ) | \text{ \vec \{ \sum \left".split(" ")
    dice = random.Random(7)
    for _ in range(1500):                          # whatever arrives, nothing fails and what is written stays the same
        once = formula.tidy("".join(dice.choice(pieces) for _ in range(dice.randrange(1, 16))))
        assert formula.tidy(once) == once
        formula.drawn(once)


def test_words_for_it():
    assert formula.wrap("H_2O") == "H₂O" and formula.wrap("x^2+1") == "x² + 1"
    assert formula.wrap(r"\frac{1}{2}") == r"\(\frac{1}{2}\)"
    assert formula.plain(r"Çöz: \(\frac{x+1}{2}\)!") == "Çöz: (x + 1)/2!"
    assert formula.plain("a \\ b") == "a \\ b"


def test_typed_by_hand():
    edit = formula_edit.FormulaEdit()
    for keys, made in (("a+bc/d", r"a+\frac{bc}{d}"), ("(a+b)/2", r"\frac{(a+b)}{2}"), ("x²", "x^2"), ("x_1^2", "x_1^2"), ("sinx", r"\sin x"),
                       ("arcsinx", r"\arcsin x"), ("2<=pi", "2≤π"), ("sqrtx", r"\sqrt{x}"), ("â", "^a")):
        edit.set_text("")
        edit.type(keys)
        assert edit.text() == made, (keys, edit.text())
    edit.set_text(ROOTS)
    for _ in range(80):
        edit.erase()
    assert edit.text() == ""
    for _ in range(80):
        edit.back(edit.past, edit.future)
    dice = random.Random(3)
    for _ in range(1200):
        turn = dice.randrange(11)
        if turn < 5:
            edit.type(dice.choice("ab1+=/^_ (|)²,"))
        elif turn == 5:
            edit.add(dice.choice(formula_edit.PARTS)[0])
        elif turn == 6:
            dice.choice((edit.erase, edit.erase_after))()
        elif turn == 7:
            edit.step(dice.choice((-1, 1)), dice.random() < .4)
        elif turn == 8:
            edit.climb(dice.choice((-1, 1)))
        elif turn == 9:
            edit.back(*dice.choice(((edit.past, edit.future), (edit.future, edit.past))))
        else:
            edit.row, edit.at = edit.place_at(QPointF(dice.randrange(500), dice.randrange(124)))
        edit.where()                               # the caret is always somewhere in the formula


def test_on_the_slide():
    canvas = fresh()
    answer(ROOTS)
    window.insert_buttons["formula"].click()
    item = canvas.items[-1]
    assert item["shape"] == "formula" and item["formula"] == ROOTS and canvas.keeps_shape(item)
    assert not window.formula_button.isHidden()
    size = formula.letters_of(item)
    answer("E=mc^2")
    window.formula_button.click()
    assert item["formula"] == "E=mc^2" and abs(formula.letters_of(item) - size) < .5
    window.undo_design()
    assert canvas.items[-1]["formula"] == ROOTS
    assert [label for _index, _kind, label in window.layer_rows()] == [formula.plain(f"\\({ROOTS}\\)")]
    canvas.items[-1]["locked"] = True
    canvas.formulaRequested.emit(0)
    assert canvas.items[-1]["formula"] == ROOTS
    answer(None)
    window.add_canvas_formula()
    assert len(canvas.items) == 1


def test_high_and_low_letters():
    canvas = fresh()
    canvas.add_text("H2O x", 80, 60, 600, 60, 54)
    item = canvas.items[0]
    canvas.start_inline_edit(item, QPoint(0, 0))
    editor = canvas.inline_editor
    cursor = editor.textCursor()
    cursor.setPosition(1)
    cursor.setPosition(2, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)
    window.property_scripts["down"].click()
    assert item["runs"] == [[1, 2, {"script": "down"}]] and window.property_scripts["down"].isChecked()
    editor.moveCursor(QTextCursor.MoveOperation.End)
    both = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    QTest.keyClick(editor, Qt.Key.Key_Plus, both)
    QTest.keyClicks(editor, "10")
    QTest.keyClick(editor, Qt.Key.Key_Plus, both)
    QTest.keyClicks(editor, "!")
    assert item["text"] == "H2O x10!" and item["runs"] == [[1, 2, {"script": "down"}], [5, 7, {"script": "up"}]]
    canvas.finish_inline_edit()
    assert not any(button.isChecked() for button in window.property_scripts.values())
    canvas.start_inline_edit(item, QPoint(0, 0))              # opened again, they are still there
    canvas.inline_editor.moveCursor(QTextCursor.MoveOperation.Start)
    QTest.keyClicks(canvas.inline_editor, "A")
    assert item["runs"] == [[2, 3, {"script": "down"}], [6, 8, {"script": "up"}]]
    canvas.finish_inline_edit()


def test_powerpoint_and_back():
    import shine_export
    import shine_import
    canvas = fresh()
    canvas.add_text("H2O", 80, 60, 600, 60, 54)
    canvas.items[0]["runs"] = [[1, 2, {"script": "down"}]]
    canvas.add_formula(ROOTS, QColor("#1f2328"))
    window.capture_design_page()
    pictures = shine_export.write_presentation(room / "f.pptx", window.design_pages, lambda *_: (None, 0, 0, 0, 0),
                                               lambda item: (24, QColor("black")))
    assert not pictures
    pages = shine_import.read_presentation(str(room / "f.pptx"))
    pages = pages[0] if isinstance(pages, tuple) else pages
    words, drawn = pages[window.design_index]["items"]
    assert words["text"] == "H2O" and [run[:2] + [run[2]["script"]] for run in words["runs"]] == [[1, 2, "down"]]
    assert drawn["shape"] == "formula" and drawn["formula"] == ROOTS and abs(drawn["w"] - canvas.items[1]["w"]) <= 1


def test_the_field_of_a_question():
    field = SentenceField("", 40)
    QTest.keyClicks(field, "x")
    field.set_script("up")
    QTest.keyClicks(field, "2")
    field.set_script("up")
    answer(r"\frac{a}{b}")
    field.open_formula()
    assert field.text() == r"x²\(\frac{a}{b}\)"
    field.setText("a" * 38)
    field.moveCursor(QTextCursor.MoveOperation.End)
    field.open_formula()
    QTest.keyClicks(field, "bcdef")
    assert field.text() == "a" * 38 + "bc"         # never cut inside a formula, never longer than it may be
    field.setText(r"\(\frac{1}{2}\) + y")
    field.selectAll()
    field.copy()
    other = SentenceField("", 100)
    other.paste()
    assert other.text() == field.text()


def test_questions_with_formulas():
    from app.all_text import item_places
    from app.contest_paint import RIGHT, TILES
    from app.poll_items import new_poll, paint_poll
    question = r"\(\frac{x^2−1}{x+1}=3\) ise x kaçtır?"
    for contest in (False, True):
        item = new_poll(0, 0, 960, 540, question, [r"\(\frac{1}{2}\)", "4", r"\(\sqrt{7}\)"])
        item.update(contest=contest, correct=1, seconds=20)
        pictures = []
        for words in (question, "x"):
            image = QImage(960, 540, QImage.Format.Format_RGB32)
            image.fill(QColor("white"))
            painter = QPainter(image)
            paint_poll(painter, dict(item, question=words))
            painter.end()
            pictures.append(image)
        assert pictures[0] != pictures[1]
        assert item_places(item) == [("option", 1)]            # the others are changed in the question's own window
    assert RIGHT and TILES
    made = formula.Sentence.inside(question, window.font() if window.font().pixelSize() > 0 else field_font(), QRectF(0, 0, 120, 60))
    assert made.widest <= 120.5 or made.font.pixelSize() <= 6


def field_font():
    font = window.font()
    font.setPixelSize(30)
    return font


def test_every_word_is_translated():
    for name in [part[2] for part in formula_edit.PARTS] + ["Formula", "Edit formula", "Signs", "Greek letters", "Ready-made", "Superscript",
                                                            "Subscript", "The formula is too long for this place."]:
        assert name in core.LANGUAGE_TABLE, name


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    sys.stdout.flush()
    os._exit(0)
