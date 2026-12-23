"""The "What's new" page: what changed in this version, and the versions before it folded away.

The words come from CHANGELOG.md (CHANGELOG.tr.md when Shine Up speaks Turkish; a version missing there is
taken from the English file). The window opens it in a tab of its own once after each update."""
import re
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from app import design
from app.core import APP_DIR, localized_widget, msg, set_caption

SKY = {True: "#c43a17", False: "#f58a6f"}


def changelog_files():
    """The English file and the Turkish one, from the app's own folder (or the source tree)."""
    for root in (Path(APP_DIR), Path(__file__).resolve().parents[2]):
        english = root / "CHANGELOG.md"
        if english.is_file():
            return english, root / "CHANGELOG.tr.md"
    return None, None


def parse(text):
    """[(version heading, [(group heading, [item, ...]), ...]), ...] in the file's order."""
    versions = []
    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if stripped.startswith("## "):
            versions.append((stripped[3:].strip(), []))
        elif stripped.startswith("### ") and versions:
            versions[-1][1].append((stripped[4:].strip(), []))
        elif stripped.startswith(("- ", "* ")) and versions:
            if not versions[-1][1]:
                versions[-1][1].append(("", []))
            versions[-1][1][-1][1].append(stripped[2:].strip())
        elif stripped and versions and versions[-1][1] and versions[-1][1][-1][1]:
            groups = versions[-1][1]
            groups[-1][1][-1] += " " + stripped        # a wrapped line belongs to the item above it
    return versions


def number(heading):
    match = re.search(r"\d+\.\d+(?:\.\d+)?", heading)
    return match.group(0) if match else heading


def release_notes(language):
    """The versions to show, newest first, in the language asked for where it has them."""
    english, turkish = changelog_files()
    if english is None:
        return []
    try:
        versions = parse(english.read_text(encoding="utf-8"))
    except OSError:
        return []
    if language == "tr" and turkish is not None and turkish.is_file():
        try:
            local = {number(name): (name, groups) for name, groups in parse(turkish.read_text(encoding="utf-8"))}
        except OSError:
            local = {}
        versions = [local.get(number(name), (name, groups)) for name, groups in versions]
    return versions


def label(heading):
    """0.2.5 Beta 1 stays as it is; a bare 3.0.0 reads Shine Up 3.0.0."""
    return heading if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", heading) else f"Shine Up {heading}"


class Item(QWidget):
    """One change: a small sky dot and the sentence beside it."""

    def __init__(self, text):
        super().__init__()
        self.setObjectName("whatsRow")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.dot = QWidget()
        self.dot.setFixedSize(6, 6)
        self.dot.setObjectName("whatsDot")
        holder = QVBoxLayout()
        holder.setContentsMargins(0, 8, 0, 0)
        holder.addWidget(self.dot)
        holder.addStretch(1)
        row.addLayout(holder)
        self.text = QLabel(text)
        self.text.setObjectName("whatsItem")
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row.addWidget(self.text, 1)


def groups_widget(groups):
    body = QWidget()
    body.setObjectName("whatsBody")
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    for index, (heading, items) in enumerate(groups):
        if heading:
            if index:
                layout.addSpacing(10)
            title = QLabel(heading.upper())
            title.setObjectName("whatsGroup")
            layout.addWidget(title)
        for item in items:
            layout.addWidget(Item(item))
    return body


class Fold(QAbstractButton):
    """An earlier version's line: its name and a chevron that turns when it opens."""

    def __init__(self, text):
        super().__init__()
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFixedHeight(42)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(200, 42)

    def paintEvent(self, event):
        light = design.tokens(self)["light"]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.underMouse() or self.isChecked():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(23, 130, 196, 18) if light else QColor(111, 202, 245, 20))
            p.drawRoundedRect(box, 10, 10)
        ink = QColor(design.tokens(self)["ink"])
        p.setPen(ink)
        p.setFont(design.face(design.TEXT, True))
        p.drawText(box.adjusted(14, 0, -40, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        chevron = QPainterPath()
        middle = QPointF(box.right() - 20, box.center().y())
        if self.isChecked():
            chevron.moveTo(middle + QPointF(-5, 2.5))
            chevron.lineTo(middle + QPointF(0, -2.5))
            chevron.lineTo(middle + QPointF(5, 2.5))
        else:
            chevron.moveTo(middle + QPointF(-5, -2.5))
            chevron.lineTo(middle + QPointF(0, 2.5))
            chevron.lineTo(middle + QPointF(5, -2.5))
        pen = QPen(QColor(design.tokens(self)["muted"]), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(chevron)
        p.end()


class WhatsNewPage(QWidget):
    """The page in the tab: the newest version open, the earlier ones folded."""

    def __init__(self, language="en", parent=None):
        from app.widgets.common import FrostedSidebar, StudioBackdrop
        super().__init__(parent)
        self.setObjectName("whatsNewHost")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.backdrop = StudioBackdrop()
        self.backdrop.setObjectName("whatsNewPage")
        outer.addWidget(self.backdrop)
        root = QVBoxLayout(self.backdrop)
        root.setContentsMargins(24, 20, 24, 18)
        self.pane = FrostedSidebar()
        self.pane.plain = True
        self.pane.setObjectName("whatsPane")
        root.addWidget(self.pane, 1)
        inside = QVBoxLayout(self.pane)
        inside.setContentsMargins(6, 6, 6, 6)
        scroll = QScrollArea()
        scroll.setObjectName("whatsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside.addWidget(scroll)
        holder = QWidget()
        holder.setObjectName("whatsHolder")
        scroll.setWidget(holder)
        line = QHBoxLayout(holder)
        line.setContentsMargins(24, 28, 24, 32)
        column = QWidget()
        column.setObjectName("whatsColumn")
        column.setMaximumWidth(720)
        line.addStretch(1)
        line.addWidget(column, 100)
        line.addStretch(1)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        versions = release_notes(language)
        head = QHBoxLayout()
        head.setSpacing(12)
        self.title = localized_widget(QLabel, msg("What's new"))
        self.title.setObjectName("whatsTitle")
        from app.identity import serif_heading
        serif_heading(self.title, 30)
        head.addWidget(self.title)
        self.badge = QLabel(label(versions[0][0]) if versions else "")
        self.badge.setObjectName("whatsBadge")
        head.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addStretch(1)
        layout.addLayout(head)
        layout.addSpacing(26)
        self.folds = []
        if versions:
            layout.addWidget(groups_widget(versions[0][1]))
        if len(versions) > 1:
            layout.addSpacing(36)
            earlier = localized_widget(QLabel, msg("Earlier versions"))
            earlier.setObjectName("whatsEarlier")
            layout.addWidget(earlier)
            layout.addSpacing(8)
            for name, groups in versions[1:]:
                fold = Fold(label(name))
                body = groups_widget(groups)
                body.setContentsMargins(14, 6, 14, 14)
                body.layout().setContentsMargins(14, 6, 14, 14)
                body.hide()
                fold.toggled.connect(body.setVisible)
                layout.addWidget(fold)
                layout.addWidget(body)
                self.folds.append((fold, body))
        layout.addStretch(1)
        self.apply_colors()

    def apply_colors(self):
        c = design.tokens(self)
        light = c["light"]
        ink = "#1f2328" if light else "#eef0f3"
        muted = "#5f6670" if light else "#a2a8b2"
        sky = SKY[light]
        self.backdrop.setStyleSheet(f"""
            QWidget#whatsNewPage QLabel, QWidget#whatsHolder, QWidget#whatsColumn, QScrollArea#whatsScroll,
            QScrollArea#whatsScroll > QWidget > QWidget,
            QWidget#whatsBody, QWidget#whatsRow {{background:transparent;}}
            QLabel#whatsTitle {{color:{ink};font:700 26px 'Segoe UI';}}
            QLabel#whatsBadge {{color:{sky};font:700 13px 'Segoe UI';padding:3px 10px;border-radius:11px;
                border:1px solid {sky};}}
            QLabel#whatsGroup {{color:{sky};font:700 11px 'Segoe UI';letter-spacing:1.6px;padding-bottom:2px;}}
            QLabel#whatsItem {{color:{ink};font:14px 'Segoe UI';}}
            QLabel#whatsEarlier {{color:{muted};font:700 11px 'Segoe UI';letter-spacing:1.6px;}}
            QWidget#whatsDot {{background:{sky};border-radius:3px;}}
            {design.SCROLL}
        """)
        self.update()

    def showEvent(self, event):
        self.apply_colors()       # the theme may have changed while the tab sat behind others
        super().showEvent(event)
