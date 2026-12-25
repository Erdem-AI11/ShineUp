"""Remove background: the picture large, without its background, and a brush to erase more or bring parts back."""
import importlib.util
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QSlider, QWidget,
)

from app import caption_models, cutout
from app.core import localized_widget, msg, set_caption
from app.design import tokens
from app.widgets.slide_menu import menu_icon
from app.widgets.tool_parts import ToolWindow, icon_button

SHOWN = 1400                                    # the longer side of what is worked on; the full picture is cut at the end
PROBLEMS = {"disk": "There is not enough space for the files, or they could not be saved.",
            "network": "The connection was lost. The download goes on from where it stopped.",
            "damaged": "A file arrived damaged. Try again."}


@lru_cache(maxsize=1)
def available():
    """Whether this Shine Up came with what the calculations need."""
    return importlib.util.find_spec("numpy") is not None


class CutView(QWidget):
    """The picture on a checked ground. Left button paints, the wheel makes it larger, the other buttons move it."""
    changed = Signal()

    def __init__(self, image):
        super().__init__()
        self.image = image if max(image.width(), image.height()) <= SHOWN else image.scaled(
            SHOWN, SHOWN, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.full = QSize(image.size())
        self.ghost = QPixmap.fromImage(self.image)      # what can be brought back
        self.mask = None                        # as large as self.image; the same strokes go to the full one at the end
        self.result = None
        self.past = []
        self.keep, self.brush, self.busy = False, 40, False
        self.zoom, self.shift, self.at, self.stroke, self.pull = 1.0, QPointF(), None, None, None
        self.setMouseTracking(True)
        self.setMinimumSize(420, 300)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    # ----- the mask --------------------------------------------------------------------------------
    def set_mask(self, mask):
        self.mask = mask.scaled(self.image.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_Grayscale8)
        self.past = []
        self.finish()

    def finish(self):
        self.result = cutout.cut(self.image, self.mask)
        self.update()
        self.changed.emit()

    def undo(self):
        if self.past and self.stroke is None:
            self.mask = self.past.pop()
            self.finish()

    def paint_mask(self, begin, end):
        p = QPainter(self.mask)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colour = QColor("white" if self.keep else "black")
        width = max(1.0, self.brush / self.scale())
        for wide, share in ((1.0, .5), (.86, 1.0)):     # a little soft at its rim
            colour.setAlphaF(share)
            p.setPen(QPen(colour, width * wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(begin, end + QPointF(.01, 0))
        p.end()
        # Quick while the hand moves, only where it is; the edge's colours are cleaned when it is lifted.
        around = QRectF(begin, end).normalized().adjusted(-width, -width, width, width).toAlignedRect().intersected(self.image.rect())
        if around.isEmpty():
            return
        part = self.image.copy(around).convertToFormat(QImage.Format.Format_ARGB32)
        if not self.image.hasAlphaChannel():
            part.setAlphaChannel(self.mask.copy(around))
        p = QPainter(self.result)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.drawImage(around.topLeft(), part)
        p.end()

    # ----- where things lie ------------------------------------------------------------------------
    def scale(self):
        room = min((self.width() - 24) / self.image.width(), (self.height() - 24) / self.image.height())
        return max(.01, min(room, 4.0) * self.zoom)

    def place(self):
        scale = self.scale()
        w, h = self.image.width() * scale, self.image.height() * scale
        return QRectF((self.width() - w) / 2 + self.shift.x(), (self.height() - h) / 2 + self.shift.y(), w, h)

    def on_image(self, point):
        return (point - self.place().topLeft()) / self.scale()

    def wheelEvent(self, event):
        spot, before = event.position(), self.on_image(event.position())
        self.zoom = max(1.0, min(8.0, self.zoom * 1.2 ** (event.angleDelta().y() / 120)))
        self.shift += spot - (self.place().topLeft() + before * self.scale())
        self.hold()
        event.accept()

    def hold(self):
        """The picture cannot be moved out of sight."""
        if self.zoom <= 1.0:
            self.shift = QPointF()
        across, down = self.place().width() / 2, self.place().height() / 2
        self.shift = QPointF(max(-across, min(across, self.shift.x())), max(-down, min(down, self.shift.y())))
        self.update()

    # ----- the hand --------------------------------------------------------------------------------
    def ready(self):
        return self.mask is not None and not self.busy

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            self.pull = event.position()
        elif self.ready():
            self.past = self.past[-19:] + [self.mask.copy()]
            self.stroke = self.on_image(event.position())
            self.at = event.position()
            self.paint_mask(self.stroke, self.stroke)
            self.update()

    def mouseMoveEvent(self, event):
        self.at = event.position()
        if self.stroke is not None:
            here = self.on_image(event.position())
            self.paint_mask(self.stroke, here)
            self.stroke = here
        elif self.pull is not None:
            self.shift += event.position() - self.pull
            self.pull = event.position()
            self.hold()
        self.setCursor(Qt.CursorShape.BlankCursor if self.ready() and self.pull is None else Qt.CursorShape.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, event):
        self.pull = None
        if self.stroke is not None and event.button() == Qt.MouseButton.LeftButton:
            self.stroke = None
            self.finish()

    def leaveEvent(self, _event):
        self.at = None
        self.update()

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.fillRect(self.rect(), QColor(c["field"]))
        box = self.place()
        p.setClipRect(self.rect())
        p.save()
        p.setClipRect(box, Qt.ClipOperation.IntersectClip)
        p.fillRect(box, QColor("#ffffff" if c["light"] else "#3a3d42"))
        dark, side = QColor("#e3e5e8" if c["light"] else "#2f3236"), 10
        seen = box.intersected(QRectF(self.rect()))
        for row in range(int((seen.top() - box.top()) // side), int((seen.bottom() - box.top()) // side) + 1):
            for column in range(int((seen.left() - box.left()) // side), int((seen.right() - box.left()) // side) + 1):
                if (row + column) % 2:
                    p.fillRect(QRectF(box.left() + column * side, box.top() + row * side, side, side), dark)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.result is None:
            p.setOpacity(.45 if self.busy else 1)
            p.drawPixmap(box, self.ghost, QRectF(self.ghost.rect()))
        else:
            if self.keep:
                p.setOpacity(.28)
                p.drawPixmap(box, self.ghost, QRectF(self.ghost.rect()))
                p.setOpacity(1)
            p.drawImage(box, self.result, QRectF(self.result.rect()))
        p.restore()
        if self.at is not None and self.ready() and self.pull is None:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for colour, wide in (("#000000", 3), ("#ffffff", 1.4)):
                p.setPen(QPen(QColor(colour), wide))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(self.at, self.brush / 2, self.brush / 2)
        p.end()


class CutoutWindow(ToolWindow):
    """`exec()` is true when the item was changed; `image` is then the cut-out picture, None for the one it was."""

    def __init__(self, parent, item):
        super().__init__(parent, "Remove background")
        self.item, self.image, self.fetch = item, None, None
        self.source = cutout.original(item)
        self.finder = cutout.Finder(self)
        self.finder.found.connect(self.found)
        self.view = CutView(self.source)
        self.view.changed.connect(self.refresh)
        self.body.addWidget(self.view, 1)

        self.note = QLabel()
        self.note.setWordWrap(True)
        self.body.addWidget(self.note)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        c = self.colors
        self.bar.setStyleSheet(f"QProgressBar {{background:{c['field_over']};border:0;border-radius:0;}}"
                               f"QProgressBar::chunk {{background:{c['accent']};}}")
        self.body.addWidget(self.bar)

        # Everything on one thin row: the two brushes, how wide they are, and what is done with the picture.
        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.tools = QWidget()
        self.tools.setObjectName("toolPlain")
        self.tools.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self.tools)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.group = QButtonGroup(self)
        for keep, kind, words in ((False, "eraser", "Erase"), (True, "brush", "Bring back")):
            button = localized_widget(QPushButton, msg(words))
            button.setCheckable(True)
            button.setChecked(not keep)
            symbol = QIcon()
            for state, ink in ((QIcon.State.Off, c["muted"]), (QIcon.State.On, c["ink"])):
                symbol.addPixmap(menu_icon(kind, ink, 16).pixmap(QSize(16, 16), 2.0), QIcon.Mode.Normal, state)
            button.setIcon(symbol)
            button.setIconSize(QSize(16, 16))
            button.toggled.connect(lambda on, keep=keep: on and self.hold(keep))
            self.group.addButton(button)
            button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            row.addWidget(button)
        row.addSpacing(10)
        self.wide = QSlider(Qt.Orientation.Horizontal)
        self.wide.setRange(6, 160)
        self.wide.setValue(self.view.brush)
        self.wide.setFixedWidth(110)
        self.wide.setStyleSheet(f"""QSlider {{background:transparent;}}
            QSlider::groove:horizontal {{background:{c['field_over']};height:2px;border-radius:1px;}}
            QSlider::sub-page:horizontal {{background:{c['muted']};border-radius:1px;}}
            QSlider::handle:horizontal {{background:{c['ink']};width:10px;height:10px;margin:-4px 0;border-radius:5px;}}""")
        self.wide.valueChanged.connect(self.set_brush)
        for setter in ("setAccessibleName", "setToolTip"):
            set_caption(self.wide, setter, msg("Brush size"))
        row.addWidget(self.wide)
        row.addSpacing(8)
        self.undo = icon_button("rotate-left", msg("Undo"), self.view.undo)
        row.addWidget(self.undo)
        self.whole = icon_button("image", msg("Restore background"), self.accept)
        row.addWidget(self.whole)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Undo), self, self.view.undo)

        self.change = localized_widget(QPushButton, msg("Change folder"))
        self.change.clicked.connect(lambda _=False: self.choose_folder())
        self.cancel = localized_widget(QPushButton, msg("Cancel"))
        self.cancel.clicked.connect(lambda _=False: self.reject())
        self.main = QPushButton()
        self.main.setObjectName("primary")
        self.main.clicked.connect(lambda _=False: self.go_on())
        slim = "border:0;border-radius:3px;padding:0 10px;min-height:28px;max-height:28px;font-size:12px;"
        for button in (*self.group.buttons(), self.change, self.cancel):
            button.setStyleSheet(f"""QPushButton {{background:transparent;color:{c['muted']};font-weight:500;{slim}}}
                QPushButton:hover {{color:{c['ink']};}} QPushButton:checked {{background:{c['field']};color:{c['ink']};}}""")
        self.main.setStyleSheet(f"QPushButton {{{slim}padding:0 14px;}}")
        for button in (*self.group.buttons(), self.change, self.cancel, self.main):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        foot.addWidget(self.tools)
        foot.addWidget(self.change)
        foot.addStretch()
        foot.addWidget(self.cancel)
        foot.addWidget(self.main)
        self.body.addLayout(foot)
        self.finished.connect(lambda _: self.fetch and self.fetch.cancel())

        self.failed = ""
        self.lacking = [] if item.get("uncut") else cutout.missing()
        room = (parent.window().size() if parent is not None else QSize(1200, 800))
        self.resize(max(640, min(1000, room.width() - 160)), max(520, min(760, room.height() - 120)))
        if item.get("uncut"):
            self.take_up()
        elif not self.lacking:
            self.look()
        self.refresh()

    # ----- finding the background ------------------------------------------------------------------
    def take_up(self):
        """A picture that was cut out before is worked on from where it was left."""
        now = cutout.original({key: self.item.get(key) for key in ("path", "poster")})
        self.view.set_mask(cutout.picture(cutout.array(now, QImage.Format.Format_Alpha8, 1)[..., 0], QImage.Format.Format_Grayscale8)
                           if now.hasAlphaChannel() else self.all_of_it())

    def all_of_it(self):
        mask = QImage(self.view.image.size(), QImage.Format.Format_Grayscale8)
        mask.fill(255)
        return mask

    def look(self):
        self.view.busy = True
        self.finder.start(self.source)

    def found(self, mask):
        self.view.busy = False
        if mask is None:
            self.failed = "The background could not be removed. You can still erase it with the brush."
            mask = self.all_of_it()
        self.view.set_mask(mask)

    # ----- the window ------------------------------------------------------------------------------
    def refresh(self):
        busy, wanted = self.view.busy, bool(self.lacking)
        words = msg(self.failed) if self.failed else ""
        if self.fetch is not None:
            words = ""
        elif wanted and not self.failed:
            words = msg("Needs a one-time download of {0}. Your pictures never leave this computer.",
                        f"{round(caption_models.size(self.lacking) / 1e6)} MB")
        elif busy:
            words = msg("Removing the background…")
        set_caption(self.note, "setText", words)
        self.note.setVisible(bool(words))
        self.bar.setVisible(self.fetch is not None or busy)
        self.bar.setRange(0, 0 if busy else 1000)
        self.tools.setVisible(not wanted)
        self.tools.setEnabled(self.view.ready())
        self.undo.setVisible(bool(self.view.past))
        self.whole.setVisible(bool(self.item.get("uncut")))
        self.change.setVisible(wanted and self.fetch is None)
        self.change.setToolTip(str(caption_models.models_folder()))
        set_caption(self.main, "setText", msg("Download") if wanted else msg("Apply"))
        self.main.setEnabled(self.fetch is None if wanted else self.view.ready())

    def hold(self, keep):
        self.view.keep = keep
        self.view.update()

    def set_brush(self, value):
        self.view.brush = value
        self.view.update()

    def choose_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, str(msg("Change folder")), str(caption_models.models_folder()))
        if chosen:
            caption_models.keep_in(Path(chosen))
            self.lacking = cutout.missing()
            if not self.lacking:
                self.look()
            self.refresh()

    def go_on(self):
        if self.lacking:
            self.failed = ""
            self.fetch = caption_models.Fetch(self.lacking, self)
            self.fetch.progress.connect(lambda part: self.bar.setValue(round(part * 1000)))
            self.fetch.finished.connect(self.fetched)
            self.refresh()
            self.bar.setValue(0)
            self.fetch.start()
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            mask = self.view.mask.scaled(self.source.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_Grayscale8)
            self.image = cutout.cut(self.source, mask)
        finally:
            QApplication.restoreOverrideCursor()
        self.accept()

    def fetched(self, problem):
        self.fetch.deleteLater()
        self.fetch = None
        self.failed = PROBLEMS.get(problem, "")
        self.lacking = cutout.missing()
        if not self.lacking:
            self.failed = ""
            self.look()
        self.refresh()


def remove_background(canvas, index):
    """Opens the window for a picture on the slide and puts what comes out of it in its place."""
    from PySide6.QtWidgets import QMessageBox
    item = canvas.items[index]
    if cutout.original(item).isNull():
        QMessageBox.warning(canvas.window(), str(msg("Remove background")), str(msg("This image could not be opened.")))
        return
    dialog = CutoutWindow(canvas.window(), item)
    wanted, image = dialog.exec(), dialog.image
    dialog.deleteLater()
    if wanted:
        apply(canvas, item, image)


def apply(canvas, item, image):
    canvas.push_history()
    if image is None:
        cutout.back(item)
    else:
        cutout.put(item, image, canvas.image_cache)
    canvas.update()
    canvas.previewChanged.emit()
    canvas.selectionChanged.emit(canvas.selected)
