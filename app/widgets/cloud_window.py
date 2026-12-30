"""The word cloud's window: the words on the left, the cloud itself on the right; a word that is clicked can be changed."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from app import cloud_live
from app.cloud_live import MOST, paint_live_cloud
from app.core import current_language, localized_widget, msg, set_caption
from app.design import CORNER, tokens
from app.widgets.common import ToggleSwitch
from app.widgets.countdown_panel import StripKey
from app.widgets.tool_parts import ToolWindow
from app.word_cloud import COLORS, PALETTES, is_list, paint_cloud, put_words, read_words, readable


class CloudView(QWidget):
    """The cloud on the slide's own colour. A click chooses a word."""
    chosen = Signal(int)

    def __init__(self, item, ground):
        super().__init__()
        self.item, self.ground, self.pick, self.boxes = item, QColor(ground), -1, []
        self.setMinimumSize(600, 340)
        self.setMouseTracking(True)
        set_caption(self, "setAccessibleName", msg("Word cloud"))

    def at(self, point):
        """The word under a point; small words are easy to miss, so a near one counts too."""
        near = [(box.adjusted(-7, -7, 7, 7).contains(point), abs(box.center().x() - point.x()) + abs(box.center().y() - point.y()), n)
                for n, box in enumerate(self.boxes) if not box.isEmpty()]
        inside = [n for n, box in enumerate(self.boxes) if box.contains(point)]
        close = sorted((far, n) for hit, far, n in near if hit)
        return inside[0] if inside else close[0][1] if close else -1

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            here = self.at(event.position())
            self.chosen.emit(-1 if here == self.pick else here)

    def mouseMoveEvent(self, event):
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.at(event.position()) >= 0 else Qt.CursorShape.ArrowCursor)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(tokens(self)["rule"]), 1))
        painter.setBrush(self.ground)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), CORNER, CORNER)
        room = QRectF(self.rect()).adjusted(18, 16, -18, -16)
        # As wide for its height as on the slide: the words lie there just as they do here.
        shape = QRectF(0, 0, max(1, self.item["w"]), max(1, self.item["h"]))
        scale = min(room.width() / shape.width(), room.height() / shape.height())
        shape = QRectF(0, 0, shape.width() * scale, shape.height() * scale)
        shape.moveCenter(room.center())
        if self.item.get("live"):
            self.boxes = []
            paint_live_cloud(painter, self.item, shape, self.ground)
        else:
            self.boxes = paint_cloud(painter, self.item, shape, self.ground, self.pick if self.pick >= 0 else None)
        painter.end()


class PaletteKey(QAbstractButton):
    """The colours a cloud can have, as dots side by side."""

    def __init__(self, colors, ground):
        super().__init__()
        self.colors, self.ground = list(colors), ground
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedSize(58, 34)
        set_caption(self, "setAccessibleName", msg("Colors"))
        set_caption(self, "setToolTip", msg("Colors"))

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(c["ink"]), 2) if self.isChecked() else QPen(QColor(c["accent"]), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["field_over"] if self.underMouse() else c["field"]))
        p.drawRoundedRect(box, CORNER, CORNER)
        p.setPen(Qt.PenStyle.NoPen)
        shown = self.colors[:4]
        for n, color in enumerate(shown):
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(self.width() / 2 + (n - (len(shown) - 1) / 2) * 11, self.height() / 2), 4.4, 4.4)
        p.end()


class CloudWindow(ToolWindow):
    def __init__(self, parent, item, fresh, ground, own_colors):
        super().__init__(parent, "Word cloud")
        self.setObjectName("cloudWindow")
        self.item, self.skip, self.boost, self.shown = dict(item), list(item.get("skip") or []), dict(item.get("boost") or {}), []
        self.told = not fresh                    # whether to split was chosen by hand; until then the words written decide
        pair = QHBoxLayout()
        pair.setSpacing(24)
        side = QVBoxLayout()
        side.setSpacing(12)
        self.ways = self.picks((msg("My words"), msg("From phones, live")), 1 if cloud_live.is_live_cloud(item) else 0)
        side.addLayout(self.ways.row)
        for way in self.ways.buttons():
            way.setVisible(cloud_live.OPEN)
        self.stack = QStackedWidget()
        self.stack.setObjectName("toolPlain")
        side.addWidget(self.stack, 1)
        pages = []
        for _way in range(2):
            page = QWidget()
            page.setObjectName("toolPlain")
            page.setFixedWidth(280)
            pages.append(QVBoxLayout(page))
            pages[-1].setContentsMargins(0, 0, 0, 0)
            pages[-1].setSpacing(10)
            self.stack.addWidget(page)
        left, asked = pages
        self.question = QPlainTextEdit(str(item.get("question") or ""))
        self.question.setObjectName("cloudQuestion")
        self.question.setFixedHeight(96)
        self.question.setTabChangesFocus(True)
        set_caption(self.question, "setPlaceholderText", msg("Your question"))
        set_caption(self.question, "setAccessibleName", msg("Your question"))
        self.question.textChanged.connect(self.changed)
        asked.addWidget(self.question)
        asked.addWidget(localized_widget(QLabel, msg("Words from each phone")))
        most = item.get("most") if item.get("most") in MOST else 3
        self.mosts = self.picks([str(n) for n in MOST], MOST.index(most))
        asked.addLayout(self.mosts.row)
        asked.addStretch(1)
        self.source = QPlainTextEdit()
        self.source.setObjectName("cloudWords")
        self.source.setFixedWidth(280)
        self.source.setMinimumHeight(230)
        self.source.setTabChangesFocus(True)
        self.source.setPlainText(item.get("source") or "")
        set_caption(self.source, "setPlaceholderText", msg("Write words or paste a text"))
        set_caption(self.source, "setAccessibleName", msg("Words"))
        left.addWidget(self.source, 1)
        self.count = QLabel()
        self.count.setObjectName("toolMuted")
        left.addWidget(self.count)
        self.switches = {}
        for key, words in (("split", "Split the text into words"), ("upright", "Some words stand upright")):
            row = QHBoxLayout()
            label = localized_widget(QLabel, msg(words))
            label.setWordWrap(True)
            switch = self.switches[key] = ToggleSwitch(msg(words))
            switch.setChecked(bool(item.get(key)))
            row.addWidget(label, 1)
            row.addWidget(switch)
            left.addLayout(row)
        self.switches["split"].clicked.connect(lambda _on=False: setattr(self, "told", True))
        for switch in self.switches.values():
            switch.toggled.connect(lambda _on: self.changed())
        pair.addLayout(side)

        right = QVBoxLayout()
        right.setSpacing(10)
        self.view = CloudView(self.item, ground)
        self.view.chosen.connect(self.choose)
        right.addWidget(self.view, 1)
        under = QHBoxLayout()
        under.setSpacing(6)
        self.palettes = []
        ready = [list(colors) for colors in PALETTES]
        for colors in [list(own_colors)] * (list(own_colors) not in ready) + ready:
            key = PaletteKey([readable(color, ground).name() for color in colors], ground)
            key.setChecked(list(item.get("colors") or COLORS) == colors)
            key.clicked.connect(lambda _=False, colors=colors: self.recolor(colors))
            self.palettes.append(key)
            under.addWidget(key)
        under.addStretch(1)
        self.word_keys = {}
        for name, text, call in (("smaller", "Smaller", lambda: self.weigh(-1)), ("larger", "Larger", lambda: self.weigh(1)),
                                 ("remove", "Remove", self.leave_out), ("back", "Bring back", self.bring_back)):
            key = self.word_keys[name] = StripKey(msg(text))
            key.clicked.connect(lambda _=False, call=call: call())
            under.addWidget(key)
        right.addLayout(under)
        pair.addLayout(right, 1)
        self.body.addLayout(pair)

        foot = QHBoxLayout()
        foot.addStretch()
        self.finish = localized_widget(QPushButton, msg("Add to slide" if fresh else "Apply"))
        self.finish.setObjectName("primary")
        self.finish.clicked.connect(self.accept)
        cancel = localized_widget(QPushButton, msg("Cancel"))
        cancel.clicked.connect(self.reject)
        for button in (self.finish, cancel):
            button.setAutoDefault(False)
            foot.addWidget(button)
        self.body.addLayout(foot)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(200)
        self.wait.timeout.connect(self.changed)
        self.source.textChanged.connect(self.wait.start)
        self.changed()
        self.turn()

    def picks(self, names, chosen):
        group = QButtonGroup(self)
        group.row = QHBoxLayout()
        group.row.setSpacing(6)
        for n, name in enumerate(names):
            button = localized_widget(QPushButton, name)
            button.setObjectName("pick")
            button.setCheckable(True)
            button.setChecked(n == chosen)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            group.addButton(button, n)
            group.row.addWidget(button, 1)
        group.idClicked.connect(lambda _: self.turn())
        return group

    @property
    def live(self):
        return self.ways.checkedId() == 1

    def turn(self):
        self.stack.setCurrentIndex(self.ways.checkedId())
        self.changed()
        (self.question if self.live else self.source).setFocus()

    def values(self):
        self.wait.stop()
        self.changed()
        keep = ("source", "split", "upright", "skip", "boost", "words", "text", "colors", "live", "question", "most")
        return {key: self.item[key] for key in keep}

    def changed(self):
        source, split = self.source.toPlainText(), self.switches["split"]
        if not self.told and source.strip():
            split.blockSignals(True)
            split.setChecked(not is_list(source))
            split.blockSignals(False)
            split.update()
        picked = self.shown[self.view.pick][0] if 0 <= self.view.pick < len(self.shown) else None
        self.shown = read_words(source, split.isChecked(), self.skip, self.boost, current_language())
        self.item.update(source=source, split=split.isChecked(), upright=self.switches["upright"].isChecked(),
                         skip=list(self.skip), boost=dict(self.boost), live=self.live,
                         question=" ".join(self.question.toPlainText().split())[:200], most=MOST[self.mosts.checkedId()])
        put_words(self.item, self.shown)
        keys = [key for key, _word, _weight in self.shown]
        self.count.setText(str(msg("{0} words", len(keys))))
        self.finish.setEnabled(bool(keys) or self.live)
        self.choose(keys.index(picked) if picked in keys else -1)

    def choose(self, number):
        number = -1 if self.live else number
        self.view.pick = number
        for name in ("smaller", "larger", "remove"):
            self.word_keys[name].setVisible(number >= 0)
        self.word_keys["back"].setVisible(number < 0 and bool(self.skip) and not self.live)
        self.view.update()

    def weigh(self, way):
        """One step that can be seen, however often the word is there."""
        if self.view.pick < 0:
            return
        key, _word, weight = self.shown[self.view.pick]
        most = self.shown[0][2]
        step = max(1, round(max(weight, most / 6) * .35))
        if way > 0 or weight > 1:
            self.boost[key] = self.boost.get(key, 0) + (step if way > 0 else -min(step, weight - 1))
        elif most > 1 or len(self.shown) > 1:
            # The smallest cannot count less than once: the others grow instead.
            for other, _name, _often in self.shown:
                if other != key:
                    self.boost[other] = self.boost.get(other, 0) + 1
        self.changed()

    def leave_out(self):
        if self.view.pick >= 0:
            self.skip.append(self.shown[self.view.pick][0])
            self.view.pick = -1
            self.changed()

    def bring_back(self):
        self.skip.clear()
        self.changed()

    def recolor(self, colors):
        self.item["colors"] = list(colors)
        self.view.update()
