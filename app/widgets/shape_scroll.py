"""The ready-made shapes as tiles: the room the Shapes menu scrolls in, and the grid "Change shape" opens."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QScrollArea, QToolButton, QWidget, QWidgetAction

from app.core import SHAPE_GROUPS, msg, set_caption
from app.design import SCROLL
from app.graphics import workshop_icon
from app.widgets.slide_menu import menu_colours

ACROSS = 14


class ShapeScroll(QScrollArea):
    """As large as the shapes need, or as the screen allows: then it scrolls."""

    def __init__(self, content, menu):
        super().__init__(menu)
        self.setObjectName("shapeScroll")
        self.menu = menu
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(content)
        self.setWidgetResizable(True)
        self.setStyleSheet("QScrollArea#shapeScroll, QScrollArea#shapeScroll > QWidget {background:transparent;border:0;}" + SCROLL)
        content.setStyleSheet(content.styleSheet() + f"QWidget#{content.objectName()} {{background:transparent;}}")
        self.viewport().setAutoFillBackground(False)
        menu.aboutToShow.connect(self.fit)
        self.fit()

    def fit(self):
        hint = self.widget().sizeHint()
        host = self.menu.parentWidget()
        screen = (host.window() if host else self).screen()
        room = max(240, screen.availableGeometry().height() - 190)
        tall = min(hint.height(), room)
        self.setFixedSize(hint.width() + (12 if tall < hint.height() else 0), tall)


def add_shape_tiles(menu, pick, current=None):
    """Every shape under its heading; `pick` gets the name of the one that is clicked."""
    colours = menu_colours(menu.parentWidget() or menu)
    host = QWidget()
    host.setObjectName("shapeTiles")
    grid = QGridLayout(host)
    grid.setContentsMargins(8, 8, 8, 8)
    grid.setSpacing(4)
    host.tiles, row = {}, 0
    for title, kinds in SHAPE_GROUPS:
        heading = QLabel(str(msg(title)))
        heading.setObjectName("shapeHeading")
        grid.addWidget(heading, row, 0, 1, ACROSS)
        for n, kind in enumerate(kinds):
            tile = QToolButton()
            tile.setObjectName("shapeTile")
            tile.setIcon(workshop_icon(kind, colours["ink"]))
            tile.setIconSize(QSize(24, 24))
            tile.setFixedSize(36, 32)
            tile.setCheckable(True)
            tile.setChecked(kind == current)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            for how in ("setToolTip", "setAccessibleName"):
                set_caption(tile, how, msg(kind.title()))
            tile.clicked.connect(lambda _=False, name=kind: pick(name))
            host.tiles[kind] = tile
            grid.addWidget(tile, row + 1 + n // ACROSS, n % ACROSS)
        row += 1 + (len(kinds) + ACROSS - 1) // ACROSS
    host.setStyleSheet(f"""
        QWidget#shapeTiles {{background:transparent;}}
        QLabel#shapeHeading {{background:transparent;color:{colours['ink']};font-size:11px;}}
        QToolButton#shapeTile {{background:transparent;border:1px solid transparent;border-radius:3px;}}
        QToolButton#shapeTile:hover, QToolButton#shapeTile:focus {{background:{colours['hover']};}}
        QToolButton#shapeTile:checked {{border-color:{colours['accent']};}}
    """)
    holder = QWidgetAction(menu)
    holder.setDefaultWidget(ShapeScroll(host, menu))
    menu.addAction(holder)
    return host
