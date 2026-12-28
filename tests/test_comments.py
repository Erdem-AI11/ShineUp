"""Comments: writing, answering, resolving, editing together, PowerPoint both ways, and never in the show."""
import os
import sys
import tempfile
import zipfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.core as core                                                    # noqa: E402

ROOT = Path(tempfile.mkdtemp())
core.PROJECTS_DIR, core.USER_DATA_DIR, core.SETTINGS_FILE = ROOT / "p", ROOT, ROOT / "s.json"
core.PROJECTS_DIR.mkdir()

import json                                                                # noqa: E402
from copy import deepcopy                                                  # noqa: E402

from PySide6.QtCore import QPoint, Qt                                      # noqa: E402
from PySide6.QtGui import QColor                                           # noqa: E402
from PySide6.QtTest import QTest                                           # noqa: E402
from PySide6.QtWidgets import QApplication                                 # noqa: E402

app = QApplication([])
from app import comments, together                                         # noqa: E402

# The list itself.
page = {}
assert comments.add(page, "Ada", "  \n ") is None and "comments" not in page
one = comments.add(page, "Ada", " First\r\nline ", 10, 20, at=5)
two = comments.add(page, "Can", "Second", at=1)
answer = comments.add(page, "Can", "Yes", to=one["id"], at=9)
assert comments.add(page, "Can", "lost", to="nobody") is None
assert one["text"] == "First\nline" and [root["id"] for root, _ in comments.threads(page)] == [two["id"], one["id"]]
comments.change(page, two["id"], done=True)
assert comments.open_count(page) == 1 and [root["id"] for root, _ in comments.threads(page)] == [one["id"], two["id"]]
comments.add(page, "Ada", "again", to=two["id"])
assert comments.open_count(page) == 2                       # an answer opens it again
taken = comments.remove(page, one["id"])
assert {entry["id"] for entry in taken} == {one["id"], answer["id"]} and len(page["comments"]) == 2
comments.bring_back(page, taken)
comments.bring_back(page, taken)
assert len(page["comments"]) == 4
assert len(comments.add(page, "Ada", "x" * 9999)["text"]) == comments.LONGEST

# Two people write at the same moment: both comments stay, on both sides.
def slide(**more):
    return {"items": [], "background": QColor("#fff"), "uid": "p", **deepcopy(more)}


start = [slide()]
agreed = together.Shared.of(start)
left, right = [slide()], [slide()]
comments.add(left[0], "Ada", "from Ada")
root = comments.add(right[0], "Can", "from Can")
from_left, from_right = (agreed.changes_to(together.Shared.of(side)) for side in (left, right))
for side, ops in ((left, from_right), (right, from_left)):
    together.apply_to_pages(side, json.loads(json.dumps(ops)), agreed, lambda page: [])
    assert sorted(entry["text"] for entry in side[0]["comments"]) == ["from Ada", "from Can"]
    assert not any(key.startswith(comments.FIELD) for key in side[0])
before = together.Shared.of(left)
comments.remove(left[0], root["id"])
together.apply_to_pages(right, before.changes_to(together.Shared.of(left)), before, lambda page: [])
assert [entry["text"] for entry in right[0]["comments"]] == ["from Ada"]
fresh = [slide()]
together.apply_to_pages(fresh, [["page+", "q", together.Shared.of([slide(uid="q", comments=left[0]["comments"])]).pages["q"]]],
                        together.Shared.of(fresh), lambda page: [])
assert [entry["text"] for one in fresh if one["uid"] == "q" for entry in one["comments"]] == ["from Ada"]

# The real editor.
from app.window.main_window import StageOne                                # noqa: E402

window = StageOne(None)
window.recovery_dir = ROOT
window.settings["comment_name"] = "Ada"
window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
window.resize(1360, 820)
window.show()
window.start_blank_slide()
canvas, panel = window.slide_canvas, window.comment_panel
canvas.items.clear()
canvas.release_selection()


def write(field, text):
    field.setPlainText(text)
    QTest.keyClick(field, Qt.Key.Key_Return)


def here():
    return window.design_pages[window.design_index]


window.new_comment()
assert window.inspector_stack.currentIndex() == 2
panel.field.setPlainText("one")
QTest.keyClick(panel.field, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
assert "comments" not in here(), "Shift+Enter is a new line"
write(panel.field, "About the slide")
canvas.add_shape("rectangle")
shape = canvas.items[canvas.selected]
canvas.push_history()
write(panel.field, "About the shape")
found = comments.threads(here())
assert [root["text"] for root, _ in found] == ["About the slide", "About the shape"]
assert found[0][0].get("item") is None and found[1][0]["item"] == canvas.items[canvas.selected]["uid"] and found[1][0]["author"] == "Ada"
assert panel.field.toPlainText() == "" and window.comments_on(window.design_index) == 2
number = found[1][0]["id"]
mark = canvas.comment_boxes()[number]
canvas.items[0]["x"] += 100
assert abs(canvas.comment_boxes()[number].x() - mark.x() - 100) < 1      # the mark goes with its object
window.undo_design()
assert canvas.items[0]["uid"] == found[1][0]["item"], "still about the same object after an undo"

# A click on a mark opens it and leaves the object alone.
canvas.release_selection()
window.choose_comment(None)
box = canvas.comment_boxes()[number]
unit = canvas.handle_unit()
QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(round(box.center().x() / unit), round(box.center().y() / unit)))
assert window.comment_chosen == number and canvas.selected == -1
card = next(card for card in panel.cards if card.number == number)
write(card.reply, "An answer")
assert [entry["text"] for entry in comments.threads(here())[1][1]] == ["An answer"] and window.comment_chosen == number
panel.edit(number)
write(panel.editing, "Changed")
assert comments.threads(here())[1][0]["text"] == "Changed"
card = next(card for card in panel.cards if card.number == number)
card.reply.setPlainText("half written")
window.change_comments(lambda page: comments.add(page, "Can", "meanwhile"))      # as when the other person writes
assert next(card for card in panel.cards if card.number == number).reply.toPlainText() == "half written"
window.settle_comment(number, True)
assert window.comments_on(window.design_index) == 2 and number not in canvas.comment_boxes()
window.settle_comment(number, False)
window.delete_comment(number)
assert not panel.gone.isHidden() and all(root["id"] != number for root, _ in comments.threads(here()))
window.restore_comment()
assert panel.gone.isHidden() and len(comments.threads(here())[1][1]) + 1 == 2

# Kept with the slide: saved data, the unsaved mark, a slide of its own, on to the next one that has any.
window.capture_design_page()
data = window.page_metadata(here()) | window.snapshot_page(here())
back = window.unpack_page(json.loads(json.dumps(data, default=window._json_value)))
assert back["comments"] == here()["comments"]
signed = window._pages_signature(window.design_pages, [])
window.change_comments(lambda page: comments.add(page, "Ada", "more"))
assert window._pages_signature(window.design_pages, []) != signed
window.insert_design_page()
assert window.design_index == 1 and "comments" not in here() and canvas.comment_boxes() == {} and not panel.more.isHidden()
window.next_commented_slide()
assert window.design_index == 0 and window.comment_chosen

# Never in a picture of the slide.
window.capture_design_page()
plain = {key: value for key, value in here().items() if key != "comments"}
assert window.render_design_page(here(), 480, 270) == window.render_design_page(plain, 480, 270)

# Naming somebody: "@" offers the people of this presentation, and the one who is named hears of it once.
assert [name for *_, name in comments.tags("@Ada Lovelace, a@b.com (@can) @", ["Ada", "Ada Lovelace"])] == ["Ada Lovelace", "can"]
crowd = [{"comments": [{"id": "1", "author": "Ada Lovelace", "text": "@Zoe see"}, {"id": "2", "author": "Can", "text": "@ada ok"}]}]
assert comments.people(crowd) == ["Ada Lovelace", "Can", "Zoe"]
assert comments.names_me(crowd[0]["comments"][1], "Ada Lovelace") and not comments.names_me(crowd[0]["comments"][0], "Can")
assert not comments.names_me({"author": "Can", "text": "@Can"}, "Can") and not comments.names_me({"author": "Can", "text": "@Adam"}, "Ada")
window.activateWindow()
window.change_comments(lambda page: comments.add(page, "Grace Hopper", "hi"))
panel.field.hasFocus = lambda: True                                        # the window is never really in front here
QTest.keyClicks(panel.field, "ask @ho")
assert not panel.names.isHidden() and panel.names.item(0).text() == "Grace Hopper"
QTest.keyClick(panel.field, Qt.Key.Key_Return)
assert panel.field.toPlainText() == "ask @Grace Hopper " and panel.names.isHidden()
QTest.keyClicks(panel.field, "a@h")
assert panel.names.isHidden(), "an address is no name"
del panel.field.hasFocus
panel.field.clear()
import app.widgets.notifications as notifications                          # noqa: E402
notifications.store().save = lambda: None
notifications.store().items.clear()
window.change_comments(lambda page: comments.add(page, "Can", "look, @Ada <b>"))
told = [item for item in notifications.store().items if item["action"] == "comment"]
assert len(told) == 1 and "Can" in told[0]["title"]
window.refresh_comments()
window.settle_comment(told[0]["data"]["comment"], False)
assert len(notifications.store().items) == 1
window.slide_strip.setCurrentRow(1)
window.run_notification(told[0])
assert window.design_index == 0 and window.comment_chosen == told[0]["data"]["comment"]
window.delete_comment(told[0]["data"]["comment"])

# To PowerPoint and back; and the newer comments PowerPoint writes itself.
import shine_export                                                        # noqa: E402
import shine_import                                                        # noqa: E402

file = ROOT / "c.pptx"
window.change_comments(lambda page: comments.add(page, "Çağrı <&>", "bad \x01 sign", 5, 6))
window.capture_design_page()
sent = window.design_pages
shine_export.write_presentation(file, sent, window.export_item_png, window.export_shape_caption)
READ = shine_import.read_presentation
pages, _warnings = READ(file)


def texts(page):
    return sorted((root["author"], root["text"], [entry["text"] for entry in answers]) for root, answers in comments.threads(page))


assert texts(pages[0]) == sorted((a, t.replace("\x01", ""), r) for a, t, r in texts(sent[0])) and "comments" not in pages[1]
stamps = [sorted(int(entry["at"]) for entry in one["comments"]) for one in (sent[0], pages[0])]
assert stamps[0] == stamps[1]
spot = next(root for root, _ in comments.threads(pages[0]) if root["text"].startswith("bad"))
assert abs(spot["x"] - 5) < .2 and abs(spot["y"] - 6) < .2

modern = ROOT / "m.pptx"
shine_export.write_presentation(modern, [{**sent[0], "comments": []}], window.export_item_png, window.export_shape_caption)
with zipfile.ZipFile(modern) as source, zipfile.ZipFile(ROOT / "n.pptx", "w") as target:
    for name in source.namelist():
        text = source.read(name)
        if name == "[Content_Types].xml":
            text = text.replace(b"</Types>", b'<Override PartName="/ppt/authors.xml" ContentType="application/vnd.ms-powerpoint.authors+xml"/>'
                                b'<Override PartName="/ppt/comments/modernComment_100_0.xml" ContentType="application/vnd.ms-powerpoint.comments+xml"/></Types>')
        if name == "ppt/_rels/presentation.xml.rels":
            text = text.replace(b"</Relationships>", b'<Relationship Id="rId900" Type="http://schemas.microsoft.com/office/2018/10/relationships/authors" Target="authors.xml"/></Relationships>')
        if name == "ppt/slides/_rels/slide1.xml.rels":
            text = text.replace(b"</Relationships>", b'<Relationship Id="rId900" Type="http://schemas.microsoft.com/office/2018/10/relationships/comments" Target="../comments/modernComment_100_0.xml"/></Relationships>')
        target.writestr(name, text)
    space = 'xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:ac="http://schemas.microsoft.com/office/drawing/2013/main/command"'
    body = "<p188:txBody><a:bodyPr/><a:p><a:r><a:t>{}</a:t></a:r></a:p><a:p><a:r><a:t>two</a:t></a:r></a:p></p188:txBody>"
    target.writestr("ppt/authors.xml", f'<p188:authorLst {space}><p188:author id="{{A}}" name="Grace" initials="G" userId="u" providerId="None"/></p188:authorLst>')
    target.writestr("ppt/comments/modernComment_100_0.xml", f'<p188:cmLst {space}><p188:cm id="{{1}}" authorId="{{A}}" status="resolved" created="2024-05-01T10:00:00.000">'
                    '<ac:deMkLst><ac:spMk id="2" creationId="{0}"/></ac:deMkLst><p188:replyLst><p188:reply id="{2}" authorId="{A}" created="2024-05-01T11:00:00.000">'
                    + body.format("reply") + "</p188:reply></p188:replyLst>" + body.format("one") + "</p188:cm></p188:cmLst>")
pages, _warnings = READ(ROOT / "n.pptx")
(root, answers), = comments.threads(pages[0])
assert (root["author"], root["text"], root["done"], root["at"]) == ("Grace", "one\ntwo", True, 1714557600)
assert root["item"] == pages[0]["items"][0]["uid"] and answers[0]["text"] == "reply\ntwo"
print("comments ok")
sys.stdout.flush()
os._exit(0)
