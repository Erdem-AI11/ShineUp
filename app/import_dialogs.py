"""The windows shown while a PowerPoint, Google Slides or PDF file comes in.

PdfModeDialog asks how a PDF's pages should arrive (editable layers or pictures); ImportProgress
is the loading card with the file, a progress bar and Cancel. Both follow the light or dark theme.
"""
import time

from PySide6.QtCore import QPointF, QRectF, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from app.core import msg


def colors_for(parent):
    light = bool(getattr(parent.window() if parent else None, "_theme_is_light", False))
    if light:
        return dict(light=True, back="#FFFFFF", card="#F6F4FB", line="#E3DEEE", ink="#1F1A29", muted="#6B6380",
                    accent="#7357D9", accent_hi="#8467EC", pick="#EFE9FF", track="#ECE8F4")
    return dict(light=False, back="#17131F", card="#1F1A2A", line="#302841", ink="#F2EFF8", muted="#A49CB4",
                accent="#7357D9", accent_hi="#8467EC", pick="#2A2142", track="#2A2436")


def file_kind(path):
    suffix = str(path).rsplit(".", 1)[-1].lower() if "." in str(path) else ""
    return {"pdf": ("PDF", "#E5484D"), "pptx": ("PPTX", "#E8743B"), "mp4": ("MP4", "#3E8EDE")}.get(
        suffix, (suffix.upper()[:4] or "FILE", "#8B5CF6"))


class FileBadge(QWidget):
    """A small document with a folded corner and the file type on a coloured band."""

    def __init__(self, path, size=52, parent=None):
        super().__init__(parent)
        self.label, self.tint = file_kind(path)
        self.setFixedSize(size, round(size * 1.18))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width() - 2, self.height() - 2
        fold = w * .3
        page = QPainterPath()
        page.moveTo(1, 4)
        page.quadTo(1, 1, 4, 1)
        page.lineTo(w - fold, 1)
        page.lineTo(w, 1 + fold)
        page.lineTo(w, h - 3)
        page.quadTo(w, h, w - 3, h)
        page.lineTo(4, h)
        page.quadTo(1, h, 1, h - 3)
        page.closeSubpath()
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.setBrush(QColor("#FBFAFE"))
        p.drawPath(page)
        corner = QPainterPath()
        corner.moveTo(w - fold, 1)
        corner.lineTo(w - fold, 1 + fold)
        corner.lineTo(w, 1 + fold)
        corner.closeSubpath()
        p.setBrush(QColor("#DCD6E8"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(corner)
        band = QRectF(-1, h * .56, w * .82, h * .26)
        p.setBrush(QColor(self.tint))
        p.drawRoundedRect(band, 3, 3)
        font = QFont(self.font())
        font.setPixelSize(max(8, round(h * .16)))
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(QColor("white"))
        p.drawText(band, Qt.AlignmentFlag.AlignCenter, self.label)
        p.setPen(QPen(QColor("#D9D3E5"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for i, length in enumerate((.55, .4)):
            y = h * (.24 + i * .13)
            p.drawLine(QPointF(w * .14, y), QPointF(w * (.14 + length), y))


class ProgressBar(QWidget):
    """A rounded progress bar; with no total it shows a sweeping highlight instead."""

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self.colors = colors
        self.value, self.total = 0, 0
        self.shown = 0.0
        self.phase = 0.0
        self.setFixedHeight(8)
        self.timer = QTimer(self, interval=16, timeout=self.tick)
        self.timer.start()

    def set_progress(self, value, total):
        self.value, self.total = value, total
        self.update()

    def tick(self):
        target = self.value / self.total if self.total else 0
        self.shown += (target - self.shown) * .25
        self.phase = (self.phase + .012) % 1.6
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        radius = r.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.colors["track"]))
        p.drawRoundedRect(r, radius, radius)
        if self.total:
            fill = QRectF(r.x(), r.y(), max(r.height(), r.width() * self.shown), r.height())
        else:
            width = r.width() * .32
            fill = QRectF(r.x() - width + (r.width() + width) * (self.phase / 1.6), r.y(), width, r.height())
            p.setClipRect(r)
        g = QLinearGradient(fill.topLeft(), fill.topRight())
        g.setColorAt(0, QColor("#7C5CFF"))
        g.setColorAt(1, QColor("#B79CFF"))
        p.setBrush(g)
        p.drawRoundedRect(fill, radius, radius)


def card_mask(widget, inset=1, radius=14):
    """Cut the window to its rounded card, so nothing dark can show round it."""
    from PySide6.QtGui import QPainterPath, QRegion
    path = QPainterPath()
    path.addRoundedRect(QRectF(widget.rect()).adjusted(inset, inset, -inset, -inset), radius, radius)
    widget.setMask(QRegion(path.toFillPolygon().toPolygon()))


class _Card(QDialog):
    """A frameless rounded card, centred on its window."""

    def __init__(self, parent, width):
        super().__init__(parent)
        self.colors = colors_for(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self.shadow = 1        # no painted shadow round the card: it showed as a dark halo
        self.setFixedWidth(width + self.shadow * 2)
        c = self.colors
        self.setStyleSheet(f"""
            QLabel {{ color: {c['ink']}; background: transparent; }}
            QLabel#cardTitle {{ font-size: 15pt; font-weight: 600; }}
            QLabel#cardMuted {{ color: {c['muted']}; font-size: 10pt; }}
            QLabel#cardFile {{ font-size: 10.5pt; font-weight: 600; }}
            QPushButton#cardPrimary {{ background: {c['accent']}; color: white; border: none; border-radius: 9px;
                padding: 9px 24px; font-weight: 600; font-size: 10pt; }}
            QPushButton#cardPrimary:hover {{ background: {c['accent_hi']}; }}
            QPushButton#cardSecondary {{ background: transparent; color: {c['ink']}; border: 1px solid {c['line']};
                border-radius: 9px; padding: 9px 20px; font-size: 10pt; }}
            QPushButton#cardSecondary:hover {{ border-color: #9B87FF; }}
        """)

    def body_layout(self, margins=(28, 26, 28, 22)):
        layout = QVBoxLayout(self)
        s = self.shadow
        layout.setContentsMargins(margins[0] + s, margins[1] + s, margins[2] + s, margins[3] + s)
        layout.setSpacing(0)
        return layout

    def showEvent(self, event):
        # As tall as the content needs at this width; style sheet fonts are only known once polished.
        for child in self.findChildren(QWidget):
            child.ensurePolished()
        if self.layout() is not None:
            self.layout().invalidate()
            self.layout().activate()
            height = self.layout().totalHeightForWidth(self.width())
            self.setFixedHeight(max(height, self.layout().totalMinimumSize().height()))
        parent = self.parentWidget()
        if parent is not None:
            frame = parent.window().frameGeometry()
            self.move(frame.center().x() - self.width() // 2, frame.center().y() - self.height() // 2)
        super().showEvent(event)

    def resizeEvent(self, event):
        card_mask(self, 0, 14.5)
        super().resizeEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.shadow
        card = QRectF(self.rect()).adjusted(s, s, -s, -s)
        p.setBrush(QColor(self.colors["back"]))
        p.setPen(QPen(QColor(self.colors["line"]), 1))
        p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 14, 14)


class ModeCard(QWidget):
    """One choice of the PDF dialog: a picture of the result, a title and a sentence."""
    clicked = Signal()
    chosen = Signal()

    def __init__(self, kind, title, text, badge, colors, parent=None):
        super().__init__(parent)
        self.kind, self.colors, self.selected, self.badge = kind, colors, False, badge
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 112, 16, 16)
        layout.setSpacing(4)
        head = QHBoxLayout()
        head.setSpacing(8)
        name = QLabel(title)
        name.setStyleSheet("font-size: 11pt; font-weight: 600;")
        head.addWidget(name)
        head.addStretch()
        head.addSpacing(28)   # room for the selection mark
        layout.addLayout(head)
        about = QLabel(text)
        about.setWordWrap(True)
        about.setStyleSheet(f"color: {colors['muted']}; font-size: 9.5pt;")
        layout.addWidget(about)
        layout.addStretch()
        self.setMinimumHeight(228)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)   # both cards equally wide

    def set_selected(self, on):
        self.selected = on
        self.update()

    def mousePressEvent(self, event):
        self.clicked.emit()

    def mouseDoubleClickEvent(self, event):
        self.chosen.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
            if event.key() != Qt.Key.Key_Space:
                self.chosen.emit()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        c = self.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hot = self.underMouse() or self.hasFocus()
        p.setBrush(QColor(c["pick"] if self.selected else c["card"]))
        p.setPen(QPen(QColor("#8B5CF6" if self.selected else "#5A4C78" if hot else c["line"]), 2 if self.selected else 1))
        p.drawRoundedRect(r, 12, 12)
        # A small slide showing what the pages become.
        slide = QRectF(16, 16, r.width() - 30, 82)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF" if c["light"] else "#2B2438"))
        p.drawRoundedRect(slide, 7, 7)
        ink = QColor("#C9BEEA" if not c["light"] else "#B9AEDB")
        if self.kind == "layers":
            dash = QPen(QColor("#8B5CF6"), 1.2, Qt.PenStyle.DashLine)
            boxes = (QRectF(slide.x() + 12, slide.y() + 12, slide.width() * .55, 14),
                     QRectF(slide.x() + 12, slide.y() + 34, slide.width() * .42, 34),
                     QRectF(slide.x() + slide.width() * .6, slide.y() + 30, slide.width() * .3, 40))
            p.setBrush(ink)
            p.drawRoundedRect(boxes[0].adjusted(3, 3, -3, -3), 3, 3)
            for i in range(3):
                p.drawRoundedRect(QRectF(boxes[1].x() + 3, boxes[1].y() + 4 + i * 10, boxes[1].width() * (.9 - i * .2), 5), 2, 2)
            p.setBrush(QColor("#A78BFA"))
            p.drawRoundedRect(boxes[2].adjusted(3, 3, -3, -3), 4, 4)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(dash)
            for box in boxes:
                p.drawRoundedRect(box, 3, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#8B5CF6"))
            for corner in (boxes[2].topLeft(), boxes[2].topRight(), boxes[2].bottomLeft(), boxes[2].bottomRight()):
                p.drawRect(QRectF(corner.x() - 2.5, corner.y() - 2.5, 5, 5))
        else:
            picture = slide.adjusted(10, 10, -10, -10)
            g = QLinearGradient(picture.topLeft(), picture.bottomRight())
            g.setColorAt(0, QColor("#6D4AE0"))
            g.setColorAt(1, QColor("#E879A6"))
            p.setBrush(g)
            p.drawRoundedRect(picture, 5, 5)
            p.setBrush(QColor(255, 255, 255, 200))
            p.drawEllipse(QPointF(picture.x() + picture.width() * .78, picture.y() + 16), 7, 7)
            hill = QPainterPath()
            hill.moveTo(picture.bottomLeft())
            hill.lineTo(picture.x() + picture.width() * .35, picture.y() + picture.height() * .45)
            hill.lineTo(picture.x() + picture.width() * .6, picture.bottom())
            hill.closeSubpath()
            p.setBrush(QColor(255, 255, 255, 90))
            p.drawPath(hill)
        if self.badge:
            font = QFont(self.font())
            font.setPixelSize(11)
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            width = p.fontMetrics().horizontalAdvance(self.badge) + 18
            pill = QRectF(slide.right() - 8 - width, slide.y() + 8, width, 20)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#8B5CF6"))
            p.drawRoundedRect(pill, 10, 10)
            p.setPen(QColor("white"))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, self.badge)
        # Selection mark.
        mark = QRectF(r.right() - 32, 113, 20, 20)   # beside the title
        p.setPen(QPen(QColor("#8B5CF6" if self.selected else c["line"]), 1.6))
        p.setBrush(QColor("#8B5CF6") if self.selected else Qt.BrushStyle.NoBrush)
        p.drawEllipse(mark)
        if self.selected:
            p.setPen(QPen(QColor("white"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QPointF(mark.x() + 5.5, mark.y() + 10.5), QPointF(mark.x() + 8.8, mark.y() + 13.6),
                            QPointF(mark.x() + 14.5, mark.y() + 7)])


class PdfModeDialog(_Card):
    """How should the PDF's pages come in: editable layers, or each page as one picture?"""

    def __init__(self, parent, path):
        super().__init__(parent, 560)
        self.mode = "layers"
        layout = self.body_layout()
        head = QHBoxLayout()
        head.setSpacing(16)
        head.addWidget(FileBadge(path, 44), 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(3)
        title = QLabel(str(msg("Import PDF")))
        title.setObjectName("cardTitle")
        text.addWidget(title)
        name = QLabel(path.name)
        name.setObjectName("cardMuted")
        name.setToolTip(str(path))
        name.setText(name.fontMetrics().elidedText(path.name, Qt.TextElideMode.ElideMiddle, 440))
        text.addWidget(name)
        head.addLayout(text, 1)
        layout.addLayout(head)
        layout.addSpacing(18)
        question = QLabel(str(msg("How should the pages come in?")))
        question.setWordWrap(True)
        question.setStyleSheet("font-size: 10.5pt;")
        layout.addWidget(question)
        layout.addSpacing(12)
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.cards = {
            "layers": ModeCard("layers", str(msg("Editable layers")),
                               str(msg("Text, boxes and pictures become separate layers you can move and change.")),
                               str(msg("Recommended")), self.colors),
            "pictures": ModeCard("pictures", str(msg("Pages as pictures")),
                                 str(msg("Every page stays exactly as printed, as one picture.")), "", self.colors),
        }
        for key, card in self.cards.items():
            card.clicked.connect(lambda k=key: self.pick(k))
            card.chosen.connect(lambda k=key: (self.pick(k), self.accept()))
            card.setFixedWidth(246)   # (560 - 2 * 28 margins - 12 gap) / 2: both cards equally wide
            cards.addWidget(card)
        layout.addLayout(cards)
        layout.addSpacing(22)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton(str(msg("Cancel")))
        cancel.setObjectName("cardSecondary")
        cancel.clicked.connect(self.reject)
        go = QPushButton(str(msg("Import")))
        go.setObjectName("cardPrimary")
        go.setDefault(True)
        go.clicked.connect(self.accept)
        for button in (cancel, go):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            buttons.addWidget(button)
        buttons.setSpacing(8)
        layout.addLayout(buttons)
        self.pick("layers")

    def pick(self, mode):
        self.mode = mode
        for key, card in self.cards.items():
            card.set_selected(key == mode)

    def choose(self):
        return self.mode if self.exec() == QDialog.DialogCode.Accepted else None


class ImportProgress(_Card):
    """The loading card while a file is read: file, title, a progress bar, the page count and Cancel."""

    def __init__(self, parent, path, cancellable=True):
        super().__init__(parent, 440)
        self.cancelled = False
        self.started = time.monotonic()
        layout = self.body_layout((26, 24, 26, 20))
        head = QHBoxLayout()
        head.setSpacing(16)
        head.addWidget(FileBadge(path, 40), 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = QLabel(str(msg("Importing presentation")))
        self.title.setObjectName("cardTitle")
        text.addWidget(self.title)
        name = QLabel()
        name.setObjectName("cardFile")
        name.setToolTip(str(path))
        name.setText(name.fontMetrics().elidedText(path.name, Qt.TextElideMode.ElideMiddle, 320))
        text.addWidget(name)
        head.addLayout(text, 1)
        layout.addLayout(head)
        layout.addSpacing(20)
        self.bar = ProgressBar(self.colors)
        layout.addWidget(self.bar)
        layout.addSpacing(10)
        foot = QHBoxLayout()
        self.status = QLabel(str(msg("Reading {0}…", path.suffix.lstrip(".").upper() or path.name)))
        self.status.setObjectName("cardMuted")
        foot.addWidget(self.status, 1)
        self.percent = QLabel("")
        self.percent.setObjectName("cardMuted")
        foot.addWidget(self.percent)
        layout.addLayout(foot)
        if cancellable:
            layout.addSpacing(16)
            row = QHBoxLayout()
            row.addStretch()
            self.cancel_button = QPushButton(str(msg("Cancel")))
            self.cancel_button.setObjectName("cardSecondary")
            self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.cancel_button.clicked.connect(self.cancel)
            row.addWidget(self.cancel_button)
            layout.addLayout(row)

    def cancel(self):
        self.cancelled = True
        self.status.setText(str(msg("Cancelling…")))

    def reject(self):   # Esc
        self.cancel()

    def step(self, done, total):
        """For read_pdf's progress callback: True to go on, False to stop."""
        self.bar.set_progress(done, total)
        if total:
            self.status.setText(str(msg("Page {0} of {1}", done, total)))
            self.percent.setText(f"{round(100 * done / total)} %")
        QApplication.processEvents()
        return not self.cancelled

    def pump(self):
        QApplication.processEvents()


class _Worker(QThread):
    def __init__(self, job):
        super().__init__()
        self.job, self.result, self.error = job, None, None

    def run(self):
        try:
            self.result = self.job()
        except Exception as error:   # handed back to the window thread
            self.error = error


def run_with_progress(parent, path, job):
    """Run job() off the window thread while the loading card shows; returns its result or raises.
    Returns None when the person cancels (the job finishes in the background and is dropped)."""
    card = ImportProgress(parent, path)
    worker = _Worker(job)
    card.show()
    card.pump()
    worker.start()
    while worker.isRunning() and not card.cancelled:
        worker.wait(30)
        card.pump()
    cancelled = card.cancelled
    card.close()
    card.deleteLater()
    if cancelled:
        worker.finished.connect(worker.deleteLater)
        parent._import_workers = [w for w in getattr(parent, "_import_workers", []) if w.isRunning()] + [worker]
        return None
    worker.wait()
    worker.deleteLater()
    if worker.error is not None:
        raise worker.error
    return worker.result
