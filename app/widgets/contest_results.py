"""The window with a contest's results: each player's answers, how each question went, and the teams."""
import os
import re
from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea, QToolTip, QWidget,
)

from app import contest_results as store, pro
from app.widgets.choice_box import ChoiceBox
from app.contest import TEAMS, right_words
from app.contest_paint import RIGHT, number, tick
from app.core import localized_widget, msg
from app.design import CORNER, NOTE, SMALL, face, tokens
from app.widgets.tool_parts import ToolWindow, icon_button

LEFT, MIDDLE, END = (Qt.AlignmentFlag.AlignVCenter | side for side in
                     (Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignRight))


def wrong_red(c):
    return QColor("#c93a34" if c["light"] else "#ff8a80")


def partly_amber(c):
    return QColor("#8a5a00" if c["light"] else "#f0b429")


def cross(p, mark, colour, width=1.8):
    p.setPen(QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for a, b in ((mark.topLeft(), mark.bottomRight()), (mark.topRight(), mark.bottomLeft())):
        p.drawLine(a * .72 + mark.center() * .28, b * .72 + mark.center() * .28)


class Sheet(QWidget):
    """Lines drawn in a scroll area."""
    LINE = 34

    def __init__(self):
        super().__init__()
        self.results = {"questions": [], "players": []}

    def set_results(self, results):
        self.results = results
        self.setMinimumSize(self.least_width(), self.HEAD + self.LINE * len(self.lines()))
        self.setAccessibleName("\n".join(self.spoken()))
        self.update()

    def text(self, p, box, words, colour, align=LEFT, size=SMALL, strong=False):
        p.setFont(face(size, strong))
        p.setPen(QColor(colour))
        p.drawText(box, align, QFontMetricsF(p.font()).elidedText(str(words), Qt.TextElideMode.ElideRight, box.width()))


class Players(Sheet):
    """Place, name, right answers, points, and a square for each answer: its letter, green when right and amber when
    partly right; a tick or a cross for words. The whole answer is in its tooltip."""
    touch_way = "pass"                   # see app.touch
    HEAD, NAME, CELL, FIGURE = 30, 200, 26, 74
    opened = Signal(int)                       # a tap on a line: that player's report

    def __init__(self):
        super().__init__()
        self.over = -1
        self.setMouseTracking(True)

    def line_at(self, point):
        n = int((point.y() - self.HEAD) // self.LINE)
        shown = point.y() + min(0, self.pos().y()) >= self.HEAD       # not under the headings
        return n if shown and 0 <= n < len(self.lines()) else -1

    def point(self, n):
        if n != self.over:
            self.over = n
            self.setCursor(Qt.CursorShape.PointingHandCursor if n >= 0 else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseMoveEvent(self, event):
        self.point(self.line_at(event.position()))

    def leaveEvent(self, _event):
        self.point(-1)

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        n = self.line_at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and n >= 0:
            self.opened.emit(n)

    def lines(self):
        return self.results["players"]

    def least_width(self):
        return 40 + self.NAME + self.CELL * len(self.results["questions"]) + 2 * self.FIGURE + 34

    def spoken(self):
        total = len(self.results["questions"])
        return [f"{n}. {one['name']}: {store.hits(self.results, one)} / {total}, {one['score']}" for n, one in enumerate(self.lines(), 1)]

    def paintEvent(self, event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        questions, end = self.results["questions"], self.width() - 14
        cells = end - self.CELL * len(questions)            # last, so that many questions run out of sight, not the points
        points, right = cells - 20 - self.FIGURE, cells - 20 - 2 * self.FIGURE
        for n, player in enumerate(self.lines()):
            top = self.HEAD + n * self.LINE
            if not event.rect().intersects(QRectF(0, top, self.width(), self.LINE).toRect()):
                continue
            if n % 2 == 0:
                p.fillRect(QRectF(0, top, self.width(), self.LINE), QColor(c["hover"] if not c["light"] else "#eceef0"))
            if n == self.over:
                p.fillRect(QRectF(0, top, self.width(), self.LINE), QColor(c["field_over"]))
            self.text(p, QRectF(0, top, 34, self.LINE), n + 1, c["muted"], END)
            left = 46
            if player.get("team") is not None:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(TEAMS[player["team"]][1]))
                p.drawRoundedRect(QRectF(46, top + 11, 12, 12), 2, 2)
                left = 66
            self.text(p, QRectF(left, top, right - left, self.LINE), player["name"], c["ink"], strong=True)
            for q, (given, one, share) in enumerate(zip(player["answers"], questions, store.shares(self.results, player))):
                box = QRectF(cells + q * self.CELL + 2, top + 6, self.CELL - 4, self.LINE - 12)
                p.setPen(Qt.PenStyle.NoPen)
                if given is None:
                    p.setPen(QPen(QColor(c["rule"]), 1))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), CORNER, CORNER)
                    continue
                good, tone = share >= 1, partly_amber(c) if share else wrong_red(c)
                tint = QColor(tone)
                tint.setAlphaF(.16)
                p.setBrush(RIGHT if good else tint)
                p.drawRoundedRect(box, CORNER, CORNER)
                words, tone = store.said(one, given).replace(", ", ""), "#ffffff" if good else tone
                if not one.get("typed") and len(words) <= 2:
                    self.text(p, box, words, tone, MIDDLE, NOTE, True)
                    continue
                mark = QRectF(box.center().x() - 5.5, box.center().y() - 5.5, 11, 11)
                (tick if share else cross)(p, mark, tone, 1.8)
            self.text(p, QRectF(right, top, self.FIGURE - 8, self.LINE), f"{store.hits(self.results, player)} / {len(questions)}", c["ink"], END)
            self.text(p, QRectF(points, top, self.FIGURE, self.LINE), number(player["score"]), c["ink"], END, strong=True)
        # The headings stay in sight while the names scroll.
        top = max(0, -self.pos().y())
        p.fillRect(QRectF(0, top - 4, self.width(), self.HEAD + 4), QColor(c["panel"]))
        for q in range(len(questions)):
            self.text(p, QRectF(cells + q * self.CELL, top, self.CELL, self.HEAD), q + 1, c["muted"], MIDDLE, NOTE)
        self.text(p, QRectF(right - 8, top, self.FIGURE, self.HEAD), msg("Correct"), c["muted"], END, NOTE)
        self.text(p, QRectF(points, top, self.FIGURE, self.HEAD), msg("Points"), c["muted"], END, NOTE)

    def cell_words(self, x, y):
        """The question and the answer given to it under a point, or ""."""
        questions = self.results["questions"]
        q, n = int((x - (self.width() - 14 - self.CELL * len(questions))) // self.CELL), int((y - self.HEAD) // self.LINE)
        if not (0 <= q < len(questions) and 0 <= n < len(self.lines())) or y + min(0, self.pos().y()) < self.HEAD:
            return ""
        one, given = questions[q], self.lines()[n]["answers"][q]
        words = msg("No answer") if given is None else given if one.get("typed") else " / ".join(
            one["options"][i] for i in (given if isinstance(given, list) else [given]))
        return f"{q + 1}. {one['question']}\n{words}"

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            from html import escape
            words = self.cell_words(event.pos().x(), event.pos().y())
            QToolTip.showText(event.globalPos(), escape(words).replace("\n", "<br>"), self)
            return True
        return super().event(event)


class Questions(Sheet):
    """The questions, the hardest first: how many knew it, the right answer and the mistake most of them made."""
    HEAD, LINE = 0, 74

    def lines(self):
        def ease(pair):
            good, total = store.right_share(self.results, pair[0] - 1)
            return good / total if total else 0
        return sorted(enumerate(self.results["questions"], 1), key=ease)

    def least_width(self):
        return 420

    def spoken(self):
        return [f"{n}. {one['question']}: {msg('{0} of {1} got it right', *store.right_share(self.results, n - 1))}" for n, one in self.lines()]

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        end = self.width() - 14
        for line, (n, one) in enumerate(self.lines()):
            top, (good, total) = line * self.LINE, store.right_share(self.results, n - 1)
            self.text(p, QRectF(0, top + 6, 34, 22), n, c["muted"], END)
            self.text(p, QRectF(46, top + 6, end - 46 - 60, 22), one["question"], c["ink"], strong=True)
            self.text(p, QRectF(end - 56, top + 6, 56, 22), f"{round(100 * good / total) if total else 0}%", c["ink"], END, strong=True)
            track = QRectF(46, top + 33, end - 46, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["field_over"]))
            p.drawRoundedRect(track, 3, 3)
            if good:
                p.setBrush(RIGHT)
                p.drawRoundedRect(QRectF(track.x(), track.y(), max(6, track.width() * good / total), 6), 3, 3)
            half, bad = (end - 46) / 2, store.common_mistake(self.results, n - 1)
            self.answer(p, QRectF(46, top + 44, half - 12, 22), (right_words(one), good), True, c)
            if bad is not None:
                self.answer(p, QRectF(46 + half, top + 44, half, 22), bad, False, c)

    def answer(self, p, box, said, good, c):
        colour = QColor("#4cc38a") if good and not c["light"] else RIGHT if good else wrong_red(c)
        mark = QRectF(box.x(), box.center().y() - 6, 12, 12)
        if good:
            tick(p, mark, colour, 1.8)
        else:
            cross(p, mark, colour)
        self.text(p, box.adjusted(20, 0, 0, 0), "{0}  ({1})".format(*said), c["muted"])


class Teams(Sheet):
    """The teams: points as a bar in their colour, how many they were and how much they knew."""
    HEAD, LINE = 0, 62

    def lines(self):
        return self.results.get("teams") or []

    def least_width(self):
        return 420

    def spoken(self):
        return [f"{store.team_place(self.results, one)}. {msg(TEAMS[one['team']][0])}: {one['score']}" for one in self.lines()]

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        end, best = self.width() - 14, max((one["score"] for one in self.lines()), default=0)
        for n, one in enumerate(self.lines()):
            top, (name, colour) = n * self.LINE, TEAMS[one["team"]]
            good, total = store.team_share(self.results, one["team"])
            self.text(p, QRectF(0, top + 6, 34, 22), store.team_place(self.results, one), c["muted"], END)
            self.text(p, QRectF(46, top + 6, 160, 22), msg(name), c["ink"], strong=True)
            self.text(p, QRectF(210, top + 6, 150, 22), msg("{0} players", len(store.team_players(self.results, one["team"]))), c["muted"])
            self.text(p, QRectF(end - 260, top + 6, 160, 22), f"{msg('Correct')} {round(100 * good / total) if total else 0}%", c["muted"], END)
            self.text(p, QRectF(end - 90, top + 6, 90, 22), number(one["score"]), c["ink"], END, strong=True)
            track = QRectF(46, top + 35, end - 46, 10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["field_over"]))
            p.drawRoundedRect(track, 3, 3)
            if one["score"]:
                p.setBrush(QColor(colour))
                p.drawRoundedRect(QRectF(track.x(), track.y(), max(6, track.width() * one["score"] / best), 10), 3, 3)


class ResultsWindow(ToolWindow):
    def __init__(self, parent, results=None):
        """`results`: a contest that has just ended; the ones kept here can be chosen as well."""
        super().__init__(parent, "Contest results")
        self.all = store.kept()
        if results and not any(one["path"] == results.get("path") for one in self.all):
            self.all.insert(0, results)            # it could not be kept: it can still be saved from here
        row = QHBoxLayout()
        row.setSpacing(4)
        self.choice = ChoiceBox()
        self.choice.setAccessibleName(str(msg("Contest results")))
        self.choice.addItems([store.title_of(one) for one in self.all])
        self.bin = icon_button("delete", msg("Delete"), self.delete)
        self.bin.setAutoDefault(False)
        row.addWidget(self.choice, 1)
        row.addWidget(self.bin)
        self.body.addLayout(row)

        self.views = QButtonGroup(self)
        picks = QHBoxLayout()
        picks.setSpacing(6)
        for n, name in enumerate(("Players", "Questions", "Teams")):
            button = localized_widget(QPushButton, msg(name))
            button.setObjectName("pick")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.views.addButton(button, n)
            picks.addWidget(button, 1)
        self.body.addLayout(picks)
        self.sheets, self.areas = (Players(), Questions(), Teams()), []
        for sheet in self.sheets:
            area = QScrollArea()
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidgetResizable(True)
            sheet.setObjectName("toolPlain")
            area.setWidget(sheet)
            area.viewport().setAutoFillBackground(False)
            area.verticalScrollBar().valueChanged.connect(sheet.update)
            area.setMinimumSize(700, 400)
            self.body.addWidget(area, 1)
            self.areas.append(area)
        self.views.idClicked.connect(self.show_view)

        self.empty = localized_widget(QLabel, msg("No contest has been played yet."))
        self.empty.setObjectName("toolMuted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumSize(420, 140)
        self.body.addWidget(self.empty)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.note = QLabel()
        self.note.setObjectName("toolMuted")
        self.note.setWordWrap(True)
        self.excel = localized_widget(QPushButton, msg("Save as Excel"))
        self.excel.setObjectName("primary")
        self.excel.setDefault(True)
        self.excel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.excel.clicked.connect(lambda _=False: self.save())
        self.reports = QPushButton(f"{msg('Student reports')} · {pro.MARK}")
        self.reports.setAutoDefault(False)
        self.reports.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reports.clicked.connect(lambda _=False: self.show_reports())
        self.can_report = pro.there()
        if self.can_report:
            self.sheets[0].opened.connect(self.show_reports)
        foot.addWidget(self.note, 1)
        foot.addWidget(self.reports)
        foot.addWidget(self.excel)
        self.body.addLayout(foot)

        self.views.button(0).setChecked(True)
        self.choice.currentIndexChanged.connect(lambda _: self.fill())
        self.fill()

    @property
    def results(self):
        index = self.choice.currentIndex()
        return self.all[index] if 0 <= index < len(self.all) else None

    def show_view(self, which):
        for n, area in enumerate(self.areas):
            area.setVisible(n == which and self.results is not None)

    def fill(self):
        results, some = self.results, bool(self.all)
        self.note.clear()
        for widget in (self.choice, self.bin, self.excel, *self.views.buttons()):
            widget.setVisible(some)
        self.reports.setVisible(some and self.can_report)
        self.empty.setVisible(not some)
        teams = bool(results and results.get("teams"))
        self.views.button(2).setVisible(teams)
        if not teams and self.views.checkedId() == 2:
            self.views.button(0).setChecked(True)
        if results:
            for sheet, area in zip(self.sheets, self.areas):
                sheet.set_results(results)
                area.verticalScrollBar().setValue(0)
        self.show_view(self.views.checkedId())

    def tell(self, words, bad=False):
        self.note.setObjectName("toolError" if bad else "toolMuted")
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)
        self.note.setText(str(words))

    def save(self):
        results = self.results
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", f"{results['name'] or msg('Contest')} {results['when'][:10]}").strip(". ")
        name, _ = QFileDialog.getSaveFileName(self, str(msg("Save as Excel")), str(Path.home() / "Documents" / f"{safe}.xlsx"),
                                              "Excel (*.xlsx)")
        if name:
            self.write(Path(name if name.lower().endswith(".xlsx") else name + ".xlsx"))

    def write(self, path):
        part = path.with_name(path.name + ".part")
        try:
            store.write_excel(self.results, part)
            os.replace(part, path)
        except Exception:                          # open in Excel, a full disk, no right to write there
            part.unlink(missing_ok=True)
            self.tell(msg("Not saved. If the file is open in Excel, close it and try again."), True)
            return False
        self.tell(msg("Saved: {0}", path.name))
        return True

    def show_reports(self, number=None):
        """Student reports (Shine Up Pro): one student's, or without a number the whole class's as a PDF."""
        if pro.allowed():
            pro.part("report_window").show(self, number)
        else:
            self.reject()                      # the Shine Up Pro page is in the window behind this one
            pro.offer()

    def delete(self):
        answer = QMessageBox.question(self, str(msg("Delete")), str(msg("Delete these results?")),
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        index = self.choice.currentIndex()
        path = self.all[index].get("path")
        try:
            if path is not None:
                path.unlink(missing_ok=True)
        except OSError:
            self.tell(msg("Could not delete the file."), True)
            return
        self.all.pop(index)
        self.choice.blockSignals(True)
        self.choice.removeItem(index)
        self.choice.blockSignals(False)
        self.fill()


def show_results(parent, results=None):
    window = ResultsWindow(parent, results)
    window.exec()
    window.deleteLater()


def keep_results(polls, name):
    """A show has ended: what its contest brought is kept on this computer. Returns it, or None without one."""
    contest = getattr(polls, "contest", None)
    results = contest.results() if contest is not None else None
    if results is None:
        return None
    from app.pro import main_window
    try:
        if getattr(main_window(), "settings", {}).get("keep_contest_results", True):
            return store.keep(results, name)
    except OSError:
        pass
    from datetime import datetime
    return {**results, "name": str(name or ""), "when": datetime.now().isoformat(timespec="seconds"), "path": None}
