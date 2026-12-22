"""Typing in a table cell on the slide canvas: a small text box laid over the cell.

Tab goes to the next cell (a new row after the last cell), Shift+Tab to the one before,
Esc or a click elsewhere finishes. Enter starts a new line in the cell.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QPlainTextEdit


class TableCellEditor(QPlainTextEdit):
    moved = Signal(int)        # +1 Tab, -1 Shift+Tab
    finished = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTabChangesFocus(False)
        self.cell = None           # (item, row, col)
        self.closing = False
        from app.spelling import attach
        attach(self)

    def contextMenuEvent(self, event):
        from app.spelling import fill_menu
        menu = self.createStandardContextMenu(event.pos())
        fill_menu(self, menu, event.pos())
        menu.exec(event.globalPos())
        menu.deleteLater()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Backtab or (key == Qt.Key.Key_Tab and event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.moved.emit(-1)
            return
        if key == Qt.Key.Key_Tab:
            self.moved.emit(1)
            return
        if key == Qt.Key.Key_Escape:
            self.finished.emit()
            return
        super().keyPressEvent(event)

    def event(self, event):
        # Tab must reach keyPressEvent instead of moving the focus to another widget.
        if event.type() == event.Type.KeyPress and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.keyPressEvent(event)
            return True
        return super().event(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if not self.closing and self.isVisible():
            self.finished.emit()


class TablePicker(QFrame):
    """A grid of squares: hover to choose rows and columns, click to add the table."""
    chosen = Signal(int, int)
    COLS, ROWS, CELL, GAP = 10, 8, 18, 3

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self.colors = colors
        self.hover = (2, 3)
        self.setMouseTracking(True)
        width = self.COLS * (self.CELL + self.GAP) - self.GAP + 20
        height = self.ROWS * (self.CELL + self.GAP) - self.GAP + 44
        self.setFixedSize(width, height)

    def cell_at(self, point):
        col = int((point.x() - 10) // (self.CELL + self.GAP))
        row = int((point.y() - 10) // (self.CELL + self.GAP))
        if 0 <= col < self.COLS and 0 <= row < self.ROWS:
            return row, col
        return None

    def mouseMoveEvent(self, event):
        cell = self.cell_at(event.position())
        if cell and cell != self.hover:
            self.hover = cell
            self.update()

    def mouseReleaseEvent(self, event):
        cell = self.cell_at(event.position())
        if cell and event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(cell[0] + 1, cell[1] + 1)

    def paintEvent(self, event):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QPainter, QPen
        p = QPainter(self)
        ink, line, pick, accent = (QColor(self.colors[k]) for k in ("ink", "line", "pick", "accent"))
        for row in range(self.ROWS):
            for col in range(self.COLS):
                box = QRectF(10 + col * (self.CELL + self.GAP), 10 + row * (self.CELL + self.GAP), self.CELL, self.CELL)
                inside = row <= self.hover[0] and col <= self.hover[1]
                p.fillRect(box, accent if inside else pick)
                p.setPen(QPen(accent if inside else line, 1))
                p.drawRect(box.adjusted(.5, .5, -.5, -.5))
        p.setPen(ink)
        text = f"{self.hover[0] + 1} × {self.hover[1] + 1}"
        p.drawText(QRectF(0, self.height() - 30, self.width(), 24), Qt.AlignmentFlag.AlignCenter, text)
        p.end()
