"""Saved signatures: sign once on a pad, then drop the signature onto any slide."""
import json
import uuid

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QWidget,
)

from app.core import localized_widget, msg, set_caption
from app.graphics import paint_stroke, steady_ink
from app.design import CORNER, tokens
from app.ink_shape import LiveInk, SteadyLine, even_points, ink_pressure
from app.widgets.tool_parts import ToolWindow

INK_COLORS = (("Black", "#111827"), ("Navy", "#1b2f5e"), ("Blue", "#1d4ed8"))
PAD_THICKNESS = 3.4
PAD_SPACING = .9        # closer pointer places are only jitter


def normalized_signature(parts, color, thickness=PAD_THICKNESS):
    """Pen lines drawn on the pad, stored relative to their own box so they can be placed at any size."""
    parts = [part for part in parts if len(part) > 1]
    if not parts:
        return None
    xs = [x for part in parts for x, _ in part]
    ys = [y for part in parts for _, y in part]
    left, top = min(xs), min(ys)
    width, height = max(1.0, max(xs) - left), max(1.0, max(ys) - top)
    return {
        "id": uuid.uuid4().hex[:12],
        "steady": True,
        "color": QColor(color).name(),
        # Line weight as a share of the signature's width, so it scales with it.
        "weight": thickness / width,
        "aspect": width / height,
        "parts": [[(round((x - left) / width, 4), round((y - top) / height, 4)) for x, y in part] for part in parts],
        "pressure": [ink_pressure(part) for part in parts],
    }


def signature_item(signature, width=260.0, centre=(480.0, 300.0)):
    """A slide stroke item for a saved signature."""
    aspect = max(.2, float(signature.get("aspect", 3)))
    parts = [list(map(tuple, part)) for part in signature["parts"]]
    if not signature.get("steady"):
        # Signed before the pad evened out its lines: they still carry the pointer's pixel steps.
        parts = [even_points(even_points(even_points(part))) for part in parts]
    width = float(width)
    height = max(8.0, width / aspect)
    return {
        "type": "stroke", "tool": "signature", "smooth": True, "font": 36, "opacity": 100,
        "x": centre[0] - width / 2, "y": centre[1] - height / 2, "w": width, "h": max(1.0, height),
        "color": QColor(signature.get("color", "#1b2f5e")),
        "thickness": round(max(1.2, float(signature.get("weight", .013)) * width), 2),
        "parts": parts,
        "points": list(parts[0]),
        "pressure": signature.get("pressure"),
    }


class SavedSignature(QAbstractButton):
    """A saved signature on its white card: a tap puts it on the slide, the cross (or Delete) removes it."""
    touch_way = "pass"                   # see app.touch
    removeAsked = Signal()
    CROSS = 24

    def __init__(self, signature, parent=None):
        super().__init__(parent)
        self.signature, self.on_cross = signature, False
        self.setFixedSize(180, 76)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        set_caption(self, "setAccessibleName", msg("Insert"))
        self.setToolTip(str(msg("Insert")))

    def cross_rect(self):
        return QRectF(self.width() - self.CROSS - 2, 2, self.CROSS, self.CROSS)

    def mouseMoveEvent(self, event):
        over = self.cross_rect().contains(event.position())
        if over != self.on_cross:
            self.on_cross = over
            self.setToolTip(str(msg("Delete" if over else "Insert")))
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.on_cross = False
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if self.cross_rect().contains(event.position()):
            event.accept()
            if event.button() == Qt.MouseButton.LeftButton:
                self.removeAsked.emit()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete and not event.isAutoRepeat():
            self.removeAsked.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        marked = self.underMouse() or self.hasFocus()
        p.setPen(QPen(QColor(c["muted"] if marked else "#d5d8de"), 1))
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), CORNER, CORNER)
        aspect = max(.2, float(self.signature.get("aspect", 3)))
        width = min(self.width() - 44, (self.height() - 20) * aspect)
        paint_stroke(p, signature_item(self.signature, width, (self.width() / 2, self.height() / 2)))
        middle = self.cross_rect().center()
        p.setPen(QPen(QColor("#d6453d" if self.on_cross else "#8a9099"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(middle - QPointF(4, 4), middle + QPointF(4, 4))
        p.drawLine(middle + QPointF(-4, 4), middle + QPointF(4, -4))
        p.end()


class InkDot(QAbstractButton):
    """A pen colour. A thin line round it keeps black and navy in sight on a dark window; the chosen one has a ring."""

    def __init__(self, color):
        super().__init__()
        self.color = QColor(color)
        self.setCheckable(True)
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _event):
        c, p = tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle = QRectF(self.rect()).center()
        p.setPen(QPen(QColor(c["muted"]), 1.2) if not c["light"] else Qt.PenStyle.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(middle, 9, 9)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.isChecked() or self.hasFocus() or self.underMouse():
            p.setPen(QPen(QColor(c["ink"] if self.isChecked() else c["muted"]), 2 if self.isChecked() else 1))
            p.drawEllipse(middle, 13.5, 13.5)
        p.end()


class SignaturePad(QWidget):
    """A white card to sign on with the mouse, pen or finger."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(560, 220)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.parts = []           # the finished lines, evened out
        self.outlines = []        # and their ink
        self.line = self.ink = None        # the line being drawn
        self.color = INK_COLORS[1][1]
        self.on_change = None

    def clear(self):
        self.parts, self.outlines = [], []
        self.line = self.ink = None
        self.update()
        if self.on_change:
            self.on_change()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            point = event.position()
            self.line = SteadyLine(point.x(), point.y(), PAD_SPACING)
            self.ink = LiveInk("signature", PAD_THICKNESS)
            self.follow_pen()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton and self.line is not None:
            point = event.position()
            self.line.add(point.x(), point.y())
            self.follow_pen()

    def follow_pen(self):
        """Only the end of the line changes with a move, so only that is painted again."""
        before = self.ink.tip_bounds()
        self.ink.grow(self.line.points, self.line.settled)
        self.update(before.united(self.ink.tip_bounds()).toAlignedRect())

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.line is None:
            return
        point = event.position()
        points = steady_ink([*self.line.raw, (point.x(), point.y())], PAD_SPACING)
        self.line = self.ink = None
        if all(spot == points[0] for spot in points):
            x, y = points[0]
            points = [(x, y), (x + .6, y + .6)]  # a dot, e.g. over an i
        finished = LiveInk("signature", PAD_THICKNESS)
        finished.grow(points, len(points))
        self.parts.append(points)
        self.outlines.append(finished.outline())
        self.update()
        if self.on_change:
            self.on_change()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        painter.setPen(QPen(QColor("#d5d8de"), 1))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(card, CORNER, CORNER)
        baseline = card.bottom() - 46
        painter.setPen(QPen(QColor("#c3c7cf"), 1.2))
        painter.drawLine(QPointF(card.left() + 34, baseline), QPointF(card.right() - 34, baseline))
        painter.setPen(QColor("#a0a5ae"))
        painter.drawText(QRectF(card.left() + 14, baseline - 22, 20, 22), Qt.AlignmentFlag.AlignCenter, "✕")
        if not self.parts and self.line is None:
            painter.drawText(card.adjusted(0, 0, 0, -60), Qt.AlignmentFlag.AlignCenter, str(msg("Sign here")))
        color, seen = QColor(self.color), QRectF(event.rect()).adjusted(-2, -2, 2, 2)
        for outline in self.outlines:
            if outline.boundingRect().intersects(seen):
                painter.fillPath(outline, color)
        if self.ink is not None:
            painter.fillPath(self.ink.outline(seen), color)
        painter.end()


class SignatureDialog(ToolWindow):
    ACROSS = 3

    def __init__(self, window):
        super().__init__(window, "My signatures")
        self.window = window
        self.chosen = None
        self.saved_scroll = QScrollArea()
        self.saved_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.saved_scroll.setWidgetResizable(True)
        self.saved_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.saved_host = QWidget()
        self.saved_host.setObjectName("toolPlain")
        self.saved_grid = QGridLayout(self.saved_host)
        self.saved_grid.setContentsMargins(0, 0, 0, 0)
        self.saved_grid.setSpacing(10)
        self.saved_grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.saved_scroll.setWidget(self.saved_host)
        self.body.addWidget(self.saved_scroll)
        self.pad = SignaturePad()
        self.pad.on_change = self.update_buttons
        self.body.addWidget(self.pad, 1)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.ink_chips = []
        for caption, color in INK_COLORS:
            chip = InkDot(color)
            set_caption(chip, "setToolTip", msg(caption))
            set_caption(chip, "setAccessibleName", msg(caption))
            chip.setChecked(color == self.pad.color)
            chip.clicked.connect(lambda _=False, value=color: self.set_ink(value))
            self.ink_chips.append((chip, color))
            row.addWidget(chip)
        row.addStretch(1)
        self.clear_button = localized_widget(QPushButton, msg("Clear"))
        self.clear_button.clicked.connect(self.pad.clear)
        row.addWidget(self.clear_button)
        self.save_button = localized_widget(QPushButton, msg("Save signature"))
        self.save_button.clicked.connect(lambda: self.save_pad(False))
        row.addWidget(self.save_button)
        self.insert_button = localized_widget(QPushButton, msg("Save and insert"))
        self.insert_button.setObjectName("primary")
        self.insert_button.clicked.connect(lambda: self.save_pad(True))
        row.addWidget(self.insert_button)
        for button in (self.clear_button, self.save_button, self.insert_button):
            button.setAutoDefault(False)
        self.body.addLayout(row)
        self.fill_saved()
        self.update_buttons()

    def set_ink(self, color):
        self.pad.color = color
        for chip, value in self.ink_chips:
            chip.setChecked(value == color)
        self.pad.update()

    def update_buttons(self):
        ready = any(len(part) > 1 for part in self.pad.parts)
        self.clear_button.setEnabled(bool(self.pad.parts))
        self.save_button.setEnabled(ready)
        self.insert_button.setEnabled(ready)

    def fill_saved(self):
        """The saved ones over the pad, two lines of them in sight; without any there is only the pad."""
        while self.saved_grid.count():
            widget = self.saved_grid.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        signatures = self.window.load_signatures()
        for number, signature in enumerate(signatures):
            tile = SavedSignature(signature)
            tile.clicked.connect(lambda _=False, value=signature: self.choose(value))
            tile.removeAsked.connect(lambda key=signature.get("id"): self.remove(key))
            self.saved_grid.addWidget(tile, number // self.ACROSS, number % self.ACROSS)
        lines = min(2, -(-len(signatures) // self.ACROSS))
        self.saved_scroll.setFixedHeight(max(1, lines * 86 - 10))
        self.saved_scroll.setVisible(bool(signatures))
        if self.isVisible():
            QTimer.singleShot(0, self.adjustSize)

    def remove(self, key):
        self.window.store_signatures([s for s in self.window.load_signatures() if s.get("id") != key])
        self.fill_saved()

    def choose(self, signature):
        self.chosen = signature
        self.accept()

    def save_pad(self, insert):
        signature = normalized_signature(self.pad.parts, self.pad.color)
        if signature is None:
            return
        self.window.store_signatures([*self.window.load_signatures(), signature])
        self.pad.clear()
        if insert:
            self.choose(signature)
        else:
            self.fill_saved()


class SignaturesMixin:
    def signatures_file(self):
        return self.settings_file.with_name("signatures.json")

    def load_signatures(self):
        try:
            data = json.loads(self.signatures_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [s for s in data if isinstance(s, dict) and s.get("parts")] if isinstance(data, list) else []

    def store_signatures(self, signatures):
        path = self.signatures_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".part")
        temporary.write_text(json.dumps(signatures), encoding="utf-8")
        temporary.replace(path)

    def open_signatures(self):
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        if canvas.draw_tool:
            self.select_drawing_tool(None)
            for button in getattr(self, "pen_buttons", {}).values():
                button.setChecked(False)
        dialog = SignatureDialog(self)
        dialog.exec()
        chosen = dialog.chosen
        dialog.deleteLater()
        if chosen:
            self.insert_signature(chosen)

    def insert_signature(self, signature):
        canvas = self.slide_canvas
        canvas.push_history()
        canvas.items.append(signature_item(signature, centre=(480, 380)))
        canvas.selected = len(canvas.items) - 1
        canvas.selection_group = []
        canvas.update()
        canvas.selectionChanged.emit(canvas.selected)
        if hasattr(self, "refresh_layer_list"):
            self.refresh_layer_list()
