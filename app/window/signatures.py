"""Saved signatures: sign once on a pad, then drop the signature onto any slide."""
import json
import uuid

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import localized_widget, msg, set_caption
from app.graphics import paint_stroke, steady_ink
from app.ink_shape import LiveInk, SteadyLine, even_points, ink_pressure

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


def signature_icon(signature, size=QSize(150, 64)):
    ratio = 2
    pixmap = QPixmap(size.width() * ratio, size.height() * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#ffffff"))
    painter.drawRoundedRect(QRectF(0, 0, size.width(), size.height()), 8, 8)
    aspect = max(.2, float(signature.get("aspect", 3)))
    width = min(size.width() - 20, (size.height() - 14) * aspect)
    item = signature_item(signature, width, (size.width() / 2, size.height() / 2))
    paint_stroke(painter, item)
    painter.end()
    return QIcon(pixmap)


class SignaturePad(QWidget):
    """A white card to sign on with the mouse, pen or finger."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(480, 190)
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
        painter.drawRoundedRect(card, 12, 12)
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


class SignatureDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.chosen = None
        set_caption(self, "setWindowTitle", msg("My signatures"))
        self.setObjectName("signatureDialog")
        light = getattr(window, "_theme_is_light", False)
        surface, ink, soft, edge, chip = (("#f6f7f9", "#24272d", "#6b7079", "#dfe1e6", "#ffffff") if light
                                          else ("#1d1e23", "#eceef2", "#9a9ea7", "#33353d", "#26282e"))
        self.setStyleSheet(f"""
            QDialog#signatureDialog {{background:{surface};}}
            QWidget#savedSignatures, QWidget#savedSignatures QWidget {{background:transparent;}}
            QDialog#signatureDialog QLabel {{color:{ink};background:transparent;}}
            QLabel#signatureHeading {{font:700 14px "Segoe UI";}}
            QLabel#signatureHint {{color:{soft};font-size:12px;}}
            QToolButton#savedSignature {{background:{chip};border:2px solid {edge};border-radius:10px;padding:4px;}}
            QToolButton#savedSignature:hover {{border-color:#ec6544;}}
            QToolButton#signatureDelete {{background:transparent;color:{soft};border:0;font-size:11px;}}
            QToolButton#signatureDelete:hover {{color:#e5484d;}}
            QToolButton#inkChip {{background:{chip};border:1px solid {edge};border-radius:14px;}}
            QToolButton#inkChip:checked {{border:2px solid #ec6544;}}
            QPushButton {{background:{chip};color:{ink};border:1px solid {edge};border-radius:8px;
                          min-height:34px;padding:0 14px;font:600 12px "Segoe UI";}}
            QPushButton:hover {{border-color:#ec6544;}}
            QPushButton:disabled {{color:{soft};}}
            QPushButton#signaturePrimary {{background:#ea3d14;color:#ffffff;border:0;}}
            QPushButton#signaturePrimary:disabled {{background:{edge};color:{soft};}}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        heading = localized_widget(QLabel, msg("My signatures"))
        heading.setObjectName("signatureHeading")
        layout.addWidget(heading)
        self.saved_host = QWidget()
        self.saved_host.setObjectName("savedSignatures")
        self.saved_grid = QGridLayout(self.saved_host)
        self.saved_grid.setContentsMargins(0, 0, 0, 0)
        self.saved_grid.setSpacing(8)
        layout.addWidget(self.saved_host)
        new_heading = localized_widget(QLabel, msg("New signature"))
        new_heading.setObjectName("signatureHeading")
        layout.addWidget(new_heading)
        self.pad = SignaturePad()
        self.pad.on_change = self.update_buttons
        layout.addWidget(self.pad, 1)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.ink_chips = []
        for caption, color in INK_COLORS:
            chip = QToolButton()
            chip.setObjectName("inkChip")
            chip.setCheckable(True)
            chip.setFixedSize(28, 28)
            chip.setIconSize(QSize(16, 16))
            dot = QPixmap(32, 32)
            dot.fill(Qt.GlobalColor.transparent)
            painter = QPainter(dot)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawEllipse(QRectF(2, 2, 28, 28))
            painter.end()
            chip.setIcon(QIcon(dot))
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
        self.insert_button.setObjectName("signaturePrimary")
        self.insert_button.clicked.connect(lambda: self.save_pad(True))
        row.addWidget(self.insert_button)
        layout.addLayout(row)
        self.resize(560, 520)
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
        while self.saved_grid.count():
            widget = self.saved_grid.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        signatures = self.window.load_signatures()
        if not signatures:
            hint = localized_widget(QLabel, msg("No saved signatures yet. Sign below and save it."))
            hint.setObjectName("signatureHint")
            self.saved_grid.addWidget(hint, 0, 0)
            return
        hint = localized_widget(QLabel, msg("Click a signature to add it to the slide."))
        hint.setObjectName("signatureHint")
        self.saved_grid.addWidget(hint, 0, 0, 1, 3)
        for number, signature in enumerate(signatures):
            holder = QWidget()
            column = QVBoxLayout(holder)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(2)
            tile = QToolButton()
            tile.setObjectName("savedSignature")
            tile.setIconSize(QSize(150, 64))
            tile.setFixedSize(164, 76)
            tile.setIcon(signature_icon(signature))
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            set_caption(tile, "setToolTip", msg("Insert"))
            tile.clicked.connect(lambda _=False, value=signature: self.choose(value))
            column.addWidget(tile)
            remove = QToolButton()
            set_caption(remove, "setText", msg("Delete"))
            remove.setObjectName("signatureDelete")
            remove.setCursor(Qt.CursorShape.PointingHandCursor)
            remove.clicked.connect(lambda _=False, key=signature["id"]: self.remove(key))
            column.addWidget(remove, 0, Qt.AlignmentFlag.AlignHCenter)
            self.saved_grid.addWidget(holder, 1 + number // 3, number % 3)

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
