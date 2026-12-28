"""The presentation's tools behind "⋯": matching layouts, versions, comparing, checking and how the show runs.

Slides are chosen by their pictures and objects by tapping them; nothing is chosen from numbered lists."""
import math
import uuid
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QTransform
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from app.core import localized_widget, msg, set_caption
from app.graphics import motion_item
from app.slide_size import slide_size
from app.widgets.common import ToggleSwitch
from app.widgets.tool_parts import SlideStage, SlideTiles, Stepper, ToolWindow, icon_button, object_box

ISSUES = {"outside": "Outside slide", "picture": "Missing image", "overflow": "Text overflow", "contrast": "Low contrast"}
SMALLEST = 12          # letters are not made smaller than this to fit


def luminance(colour):
    parts = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in colour.getRgbF()[:3]]
    return sum(v * w for v, w in zip(parts, (.2126, .7152, .0722)))


def contrast(one, other):
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + .05) / (low + .05)


def turned_box(item):
    """The upright box round an object, as it lies on the slide."""
    box = object_box(item)
    if not item.get("rotation"):
        return box
    centre = box.center()
    return QTransform().translate(centre.x(), centre.y()).rotate(item["rotation"]).translate(
        -centre.x(), -centre.y()).mapRect(box)


class DeckToolsMixin:
    def tool_dialog(self, title):
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        dialog = ToolWindow(self, title)
        dialog.setMinimumWidth(475)
        dialog.finished.connect(dialog.deleteLater)
        return dialog, dialog.body

    def tool_button(self, caption, main, call):
        button = localized_widget(QPushButton, msg(caption))
        if main:
            button.setObjectName("primary")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _=False: call())
        return button

    def page_tool_done(self):
        self.show_design_page(self.design_index)
        self.rebuild_slide_strip()

    def other_slides(self):
        """(number, page) of every slide but the open one."""
        return [(n, page) for n, page in enumerate(self.design_pages) if n != self.design_index]

    @staticmethod
    def empty_note(layout, words):
        note = localized_widget(QLabel, msg(words))
        note.setObjectName("toolMuted")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setMinimumHeight(120)
        layout.addWidget(note)
        return note

    # ----- the same layout on other slides ------------------------------------------------------------
    def edit_master_layout(self):
        dialog, layout = self.tool_dialog("Match layouts")
        source, others = self.design_pages[self.design_index], self.other_slides()
        if not others:
            self.empty_note(layout, "Add another slide first.")
            dialog.exec()
            return
        row = QHBoxLayout()
        row.setSpacing(20)
        here = QVBoxLayout()
        here.setSpacing(8)
        stage = SlideStage(self.render_design_page, 320)
        stage.set_page(source)
        words = localized_widget(QLabel, msg("Current slide"))
        words.setObjectName("toolMuted")
        words.setAlignment(Qt.AlignmentFlag.AlignCenter)
        here.addWidget(stage)
        here.addWidget(words)
        here.addStretch()
        tiles = SlideTiles(self.render_design_page, columns=3, ticks=True)
        tiles.set_slides([(page, n + 1) for n, page in others])
        for tile, (_n, page) in zip(tiles.tiles, others):
            tile.setEnabled(not page.get("master_id"))            # others already follow that one
            tile.setChecked(bool(source.get("master_id")) and page.get("follows") == source.get("master_id"))
        row.addLayout(here)
        row.addWidget(tiles, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(row)
        free = [tile for tile in tiles.tiles if tile.isEnabled()]

        def every():
            on = not all(tile.isChecked() for tile in free)
            for tile in free:
                tile.setChecked(on)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.tool_button("Select all", False, every))
        buttons.addWidget(self.tool_button("Apply", True, dialog.accept))
        layout.addLayout(buttons)
        if dialog.exec():
            self.follow_layout(source, [page for tile, (_n, page) in zip(tiles.tiles, others) if tile.isChecked()])

    def follow_layout(self, source, followers):
        """The followers' objects take the places of the source's, kind by kind; the other slides are let go."""
        master = source.get("master_id") or uuid.uuid4().hex
        source.pop("follows", None)
        slots = {}
        for item in source["items"]:
            if not item.get("from_master"):
                slots.setdefault(item.get("type", "text"), []).append(item.setdefault("layout_slot", uuid.uuid4().hex))
        for page in self.design_pages:
            wanted = any(page is one for one in followers) and page is not source and not page.get("master_id")
            if wanted and page.get("follows") != master:
                used = {}
                for item in page["items"]:
                    if item.get("from_master"):
                        continue
                    kind = item.get("type", "text")
                    place = used.get(kind, 0)
                    used[kind] = place + 1
                    if place < len(slots.get(kind, [])):
                        item["layout_slot"] = slots[kind][place]
                    else:
                        item.pop("layout_slot", None)
                page["follows"] = master
            elif not wanted and page.get("follows") == master:
                page.pop("follows")
        if any(page.get("follows") == master for page in self.design_pages):
            source["master_id"] = master
            self.sync_master_layout(source)
        else:
            source.pop("master_id", None)          # nothing follows it: an ordinary slide again
        self.page_tool_done()
        self.save_recovery_copy()

    # ----- versions of a slide --------------------------------------------------------------------------
    def slide_versions(self):
        dialog, layout = self.tool_dialog("Slide versions")
        page = self.design_pages[self.design_index]
        versions = page.setdefault("versions", [])
        taken_out = []                             # (place, version): what the last bin tap removed
        stage = SlideStage(self.render_design_page, 640)
        tiles = SlideTiles(self.render_design_page, width=140)
        tiles.setFixedWidth(640)
        layout.addWidget(stage)
        layout.addWidget(tiles)

        def chosen():
            """The chosen version's place in the list, newest first after the slide as it is now; else None."""
            number = (tiles.chosen() or [0])[0]
            return len(versions) - number if number else None

        def show(number=0):
            tiles.choose(number)
            place = chosen()
            stage.set_page(page if place is None else tiles.tiles[number].page)
            restore.setEnabled(place is not None)
            remove.setVisible(place is not None)
            back.setVisible(bool(taken_out) and place is None)

        def fill(number=0):
            tiles.set_slides([(page, msg("Now")), *((self.unpack_page(v["page"]) | self.page_shape(page), v["name"])
                                                    for v in reversed(versions))])
            show(number)

        def keep():
            taken_out.clear()
            versions.append({"name": datetime.now().strftime("%d.%m.%Y %H:%M"), "page": self.snapshot_page(page)})
            fill(1)

        def bin_it():
            place = chosen()
            taken_out[:] = [(place, versions.pop(place))]
            fill()

        def bring_back():
            place, version = taken_out.pop()
            versions.insert(place, version)
            fill(len(versions) - place)
        remove = icon_button("delete", msg("Delete"), bin_it)
        back = self.tool_button("Undo", False, bring_back)
        restore = self.tool_button("Restore version", True, dialog.accept)
        tiles.picked.connect(show)
        buttons = QHBoxLayout()
        buttons.addWidget(remove)
        buttons.addWidget(back)
        buttons.addStretch()
        buttons.addWidget(self.tool_button("Create version", False, keep))
        buttons.addWidget(restore)
        layout.addLayout(buttons)
        fill()
        place = chosen() if dialog.exec() else None
        if place is not None:
            self.record_page_edit(page)
            page.update(self.unpack_page(versions[place]["page"]), selection=-1)
            self.sync_master_layout(page)
            self.page_tool_done()
        self.save_recovery_copy()

    def open_deck_history(self):
        from app.window.deck_history_window import open_history
        open_history(self)

    @staticmethod
    def page_shape(page):
        return {"size": page["size"]} if page.get("size") else {}

    # ----- one slide beside another ------------------------------------------------------------------------
    @staticmethod
    def object_twin(item, items):
        """The object of another slide that most likely is the same one: of its kind, and nearest."""
        middle = object_box(item).center()
        near = [((object_box(other).center() - middle).manhattanLength(), n) for n, other in enumerate(items)
                if other.get("type", "text") == item.get("type", "text") and not other.get("hidden")]
        return min(near)[1] if near else -1

    def compare_slides(self):
        start = self.slide_canvas.saved_selection()
        dialog, layout = self.tool_dialog("Compare slides")
        source, others = self.design_pages[self.design_index], self.other_slides()
        if not others:
            self.empty_note(layout, "Add another slide first.")
            dialog.exec()
            return
        wide = 440
        left, right = (SlideStage(self.render_design_page, wide, True) for _side in range(2))
        pair = QHBoxLayout()
        pair.setSpacing(12)
        pair.addWidget(left)
        pair.addWidget(right)
        layout.addLayout(pair)
        tiles = SlideTiles(self.render_design_page, width=128)
        tiles.setFixedWidth(2 * wide + 12)
        tiles.set_slides([(page, n + 1) for n, page in others])
        layout.addWidget(tiles)
        buttons = []

        def ready():
            own = source["items"][left.chosen] if left.chosen >= 0 else None
            on = own is not None and right.chosen >= 0 and not own.get("locked")
            for button in buttons:
                button.setEnabled(on)
                set_caption(button, "setToolTip", msg("Unlock position") if own and own.get("locked") else "")

        def pick_own(index):
            right.choose(self.object_twin(source["items"][index], right.page["items"]))
            ready()

        def pick_slide(number):
            right.set_page(others[number][1])
            if left.chosen >= 0:
                right.choose(self.object_twin(source["items"][left.chosen], right.page["items"]))
            ready()

        def match(keys):
            item, other = source["items"][left.chosen], right.page["items"][right.chosen]
            if all(item[key] == other[key] for key in keys):
                return
            self.record_page_edit(source)
            item.update({key: other[key] for key in keys})
            for key in ("_auto_base_x", "_auto_base_w"):
                item.pop(key, None)
            self.sync_master_layout(source)
            left.set_page(source, left.chosen)
            self.page_tool_done()
        row = QHBoxLayout()
        row.addStretch()
        for caption, keys in (("Match horizontal position", ("x",)), ("Match vertical position", ("y",)),
                              ("Match size", ("w", "h"))):
            buttons.append(self.tool_button(caption, False, lambda k=keys: match(k)))
            row.addWidget(buttons[-1])
        layout.addLayout(row)
        left.tapped.connect(pick_own)
        right.tapped.connect(lambda _index: ready())
        tiles.picked.connect(pick_slide)
        texts = [(item.get("font", 0), -n) for n, item in enumerate(source["items"])
                 if item.get("type", "text") == "text" and not item.get("from_master")]
        left.set_page(source, start if 0 <= start < len(source["items"]) else -max(texts)[1] if texts else -1)
        first = next((n for n, (_i, page) in enumerate(others) if page.get("reference")), 0)
        tiles.choose(first)
        pick_slide(first)
        dialog.exec()

    # ----- finding -------------------------------------------------------------------------------------------
    def deck_replace(self):
        self.open_all_text(find=True)

    # ----- checking ------------------------------------------------------------------------------------------
    def deck_issues(self):
        """(slide, object, what) for everything on the slides that needs a look."""
        found = []
        for number, page in enumerate(self.design_pages):
            for index, item in enumerate(page["items"]):
                if item.get("hidden") or (item.get("from_master") and number):
                    continue                       # the same on every slide: told once
                found += [(number, index, what) for what in self.object_issues(page, index)]
        return found

    def object_issues(self, page, index):
        item, slide = page["items"][index], QRectF(0, 0, *slide_size(page))
        words = item.get("type", "text") == "text" and bool(item.get("text", "").strip())
        box = turned_box(item)
        issues = []
        # A picture or a shape may run past the edge on purpose; words may not, and nothing should be lost outside.
        if not slide.adjusted(-2, -2, 2, 2).contains(box) if words else not slide.intersects(box):
            issues.append("outside")
        if item.get("type") == "image":
            path = Path(item.get("path", ""))
            if not item.get("poster") and (not path.is_file() or not motion_item(item) and QImage(str(path)).isNull()):
                issues.append("picture")
        if words and not item.get("countdown"):
            if self.slide_canvas.text_layout(item).boundingRect().height() > item["h"] + item.get("font", 36) * .3:
                issues.append("overflow")
            back = self.colour_behind(page, index)
            ink = QColor(item["color"])
            share = ink.alphaF() * item.get("opacity", 100) / 100
            ink = QColor.fromRgbF(*(share * a + (1 - share) * b for a, b in zip(ink.getRgbF()[:3], back.getRgbF()[:3])))
            if contrast(ink, back) < (2.7 if item.get("font", 36) >= 20 else 3.5):     # letters a room reads from afar
                issues.append("contrast")
        return issues

    def colour_behind(self, page, index):
        """The slide's colour under the middle of an object."""
        w, h = slide_size(page)
        across, down = w // 4, h // 4
        below = self.render_design_page({**page, "items": page["items"][:index]}, across, down)
        centre = object_box(page["items"][index]).center()
        return below.pixelColor(max(0, min(across - 1, int(centre.x() / 4))), max(0, min(down - 1, int(centre.y() / 4))))

    def fix_issue(self, page, index, what):
        """Put one thing right on the slide; the caller keeps the step back."""
        item, (w, h) = page["items"][index], slide_size(page)
        if what == "contrast":
            back = self.colour_behind(page, index)
            item["color"] = max((QColor("#16181c"), QColor("#ffffff")), key=lambda ink: contrast(ink, back))
            item["opacity"] = 100
            if item.get("runs"):
                item["runs"] = [[a, b, {k: v for k, v in style.items() if k != "color"}] for a, b, style in item["runs"]]
        elif what == "overflow":
            first = size = item.get("font", 36)
            runs = item.get("runs")
            while True:
                item["h"] = max(50, math.ceil(self.slide_canvas.required_text_height(item)))
                if item["h"] <= h or size <= SMALLEST:
                    break
                size -= 1
                item["font"] = size
                if runs:
                    item["runs"] = [[a, b, {**style, "size": max(SMALLEST, style["size"] * size / first)}
                                     if "size" in style else style] for a, b, style in runs]
            item["y"] = max(0, min(item["y"], h - item["h"]))
        elif what == "outside":
            if item["w"] > w and item.get("type", "text") == "text":
                item["w"] = w
                item["h"] = max(item["h"], math.ceil(self.slide_canvas.required_text_height(item)))
            box = turned_box(item)
            item["x"] += max(0, -box.left()) if box.left() < 0 else min(0, w - box.right())
            item["y"] += max(0, -box.top()) if box.top() < 0 else min(0, h - box.bottom())
        for key in ("_auto_base_x", "_auto_base_w"):
            item.pop(key, None)

    @staticmethod
    def can_fix(page, index, what):
        item = page["items"][index]
        return what != "picture" and not item.get("from_master") and not item.get("locked")

    def fix_issues(self, issues):
        kept = set()
        for number, index, what in issues:
            page = self.design_pages[number]
            if not self.can_fix(page, index, what):
                continue
            if number not in kept:
                self.record_page_edit(page)
                kept.add(number)
            self.fix_issue(page, index, what)
        if kept:
            self.page_tool_done()
            self.save_recovery_copy()

    def inspect_deck(self):
        dialog, layout = self.tool_dialog("Inspect presentation")
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(620)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(scroll)
        goal = []

        def go(issue):
            goal[:] = [issue]
            dialog.accept()

        def fix(issues):
            self.fix_issues(issues)
            fill()

        def fill():
            issues = self.deck_issues()
            holder = QWidget()
            holder.setObjectName("toolPlain")
            rows = QVBoxLayout(holder)
            rows.setContentsMargins(0, 0, 12, 0)
            rows.setSpacing(12)
            if not issues:
                rows.addStretch()
                self.empty_note(rows, "No issues found.")
            for issue in issues:
                rows.addWidget(self.issue_row(issue, go, fix))
            rows.addStretch()
            scroll.setWidget(holder)
            many.setVisible(sum(self.can_fix(self.design_pages[n], i, what) for n, i, what in issues) > 1)
            many.clicked.disconnect()
            many.clicked.connect(lambda _=False: fix(issues))
        many = self.tool_button("Fix all", True, lambda: None)
        layout.addWidget(many, 0, Qt.AlignmentFlag.AlignRight)
        fill()
        scroll.setFixedHeight(max(140, min(400, scroll.widget().sizeHint().height())))
        if dialog.exec() and goal:
            number, index, _what = goal[0]
            self.switch_design_page(number)
            self.slide_strip.setCurrentRow(number)
            self.slide_canvas.set_selection(self.slide_canvas.members(index))

    def issue_row(self, issue, go, fix):
        number, index, what = issue
        page = self.design_pages[number]
        item = page["items"][index]
        row = QWidget()
        row.setObjectName("toolPlain")
        row.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(14)
        stage = SlideStage(self.render_design_page, 144)
        stage.set_page(page, index)
        words = QVBoxLayout()
        words.setSpacing(3)
        name = localized_widget(QLabel, msg(ISSUES[what]))
        name.setStyleSheet("font-weight:600;")
        about = " ".join(str(item.get("text") or item.get("media_name") or (Path(item["path"]).name if item.get("path") else "")).split())
        detail = QLabel()
        detail.setObjectName("toolMuted")
        detail.setTextFormat(Qt.TextFormat.PlainText)
        detail.setText(detail.fontMetrics().elidedText(about, Qt.TextElideMode.ElideRight, 210))
        slide = localized_widget(QLabel, msg("Slide {0}", number + 1))
        slide.setObjectName("toolMuted")
        words.addStretch()
        words.addWidget(name)
        if about:
            words.addWidget(detail)
        words.addWidget(slide)
        words.addStretch()
        line.addWidget(stage)
        line.addLayout(words, 1)
        line.addWidget(self.tool_button("Show", False, lambda: go(issue)))
        if self.can_fix(page, index, what):
            line.addWidget(self.tool_button("Fix", False, lambda: fix([issue])))
        return row

    # ----- how the show runs ------------------------------------------------------------------------------------
    def show_settings(self):
        """Every switch takes effect as it is turned."""
        from app.show_timing import set_options, show_options
        dialog, layout = self.tool_dialog("Show settings")
        dialog.setMinimumWidth(400)
        options = show_options(self.design_pages)
        table = QGridLayout()
        table.setVerticalSpacing(16)
        table.setColumnStretch(0, 1)
        loop, kiosk = ToggleSwitch(msg("Repeat the presentation")), ToggleSwitch(msg("Play by itself"))
        stays = Stepper(int(options["seconds"]), str(msg("s")))
        captions = []
        for row, (caption, control) in enumerate((("Repeat the presentation", loop), ("Play by itself", kiosk),
                                                  ("Time per slide", stays))):
            words = localized_widget(QLabel, msg(caption))
            words.setMinimumHeight(34)
            captions.append(words)
            table.addWidget(words, row, 0)
            table.addWidget(control, row, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        for widget in (captions[1], kiosk):
            set_caption(widget, "setToolTip", msg("Clicks and keys do not turn pages; Esc ends the show."))
        layout.addLayout(table)
        loop.setChecked(bool(options["loop"]))
        kiosk.setChecked(bool(options["kiosk"]))

        def follow():
            if kiosk.isChecked() and not loop.isChecked():
                loop.setChecked(True)
            for widget in (loop, captions[0]):
                widget.setEnabled(not kiosk.isChecked())
            for widget in (stays, captions[2]):
                widget.setEnabled(kiosk.isChecked())

        def keep(*_):
            follow()
            set_options(self.design_pages, {"loop": loop.isChecked(), "kiosk": kiosk.isChecked(), "seconds": stays.value})
        follow()
        loop.toggled.connect(keep)
        kiosk.toggled.connect(keep)
        stays.changed.connect(keep)
        dialog.exec()
        self.save_recovery_copy()
