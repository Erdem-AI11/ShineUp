"""The chart types as small pictures: the insert bar, the panel and the right-click menu all show this one grid."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QGridLayout, QToolButton, QWidget, QWidgetAction

from app.charts import CHART_KINDS, CHART_NAMES, draw_chart, sample_chart
from app.core import msg, set_caption
from app.widgets.slide_menu import menu_colours

ACROSS = 6
PICTURE = QSize(60, 38)


def chart_picture(kind, colours, ratio=1.0):
    """The chart itself, drawn small and without words."""
    picture = QPixmap(PICTURE * ratio)
    picture.setDevicePixelRatio(ratio)
    picture.fill(Qt.GlobalColor.transparent)
    ink, accent = QColor(colours["ink"]), QColor(colours["accent"])
    ground = QColor(colours["tile"])
    mix = lambda share: QColor(*(round(a * share + b * (1 - share)) for a, b in zip(ink.getRgb()[:3], ground.getRgb()[:3]))).name()
    item = sample_chart(kind)
    item.update(bare=True, show_values=False, font=9, color=ink, colors=[accent.name(), mix(.5), mix(.28), mix(.72), mix(.4), mix(.2)])
    painter = QPainter(picture)
    draw_chart(painter, item, QRectF(1, 1, PICTURE.width() - 2, PICTURE.height() - 2))
    painter.end()
    return picture


class ChartGrid(QWidget):
    def __init__(self, menu, pick, current=None):
        super().__init__(menu)
        self.setObjectName("chartGrid")
        self.menu, self.current, self.tiles = menu, current, {}
        grid = QGridLayout(self)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setSpacing(4)
        for n, kind in enumerate(CHART_KINDS):
            tile = QToolButton(self)
            tile.setObjectName("chartTile")
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setIconSize(PICTURE)
            tile.setFixedSize(94, 76)
            tile.setCheckable(True)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            for how in ("setText", "setToolTip", "setAccessibleName"):
                set_caption(tile, how, msg(CHART_NAMES[kind]))
            tile.clicked.connect(menu.close)
            tile.clicked.connect(lambda _=False, name=kind: pick(name))
            self.tiles[kind] = tile
            grid.addWidget(tile, n // ACROSS, n % ACROSS)
        self.dress()
        menu.aboutToShow.connect(self.dress)

    def dress(self):
        """In the colours of the moment (the theme may have changed since), with the present type marked."""
        colours = menu_colours(self.menu.parentWidget() or self)
        now = self.current() if self.current else None
        for kind, tile in self.tiles.items():
            tile.setIcon(QIcon(chart_picture(kind, colours, self.devicePixelRatioF())))
            tile.setChecked(kind == now)
            metrics = tile.fontMetrics()
            words = str(msg(CHART_NAMES[kind]))
            tile.setText(metrics.elidedText(words, Qt.TextElideMode.ElideRight, tile.width() - 8))
        self.setStyleSheet(f"""
            QWidget#chartGrid {{background:transparent;}}
            QToolButton#chartTile {{background:transparent;color:{colours['ink']};border:1px solid transparent;border-radius:3px;
                                    font-size:11px;padding:6px 2px 4px 2px;}}
            QToolButton#chartTile:hover, QToolButton#chartTile:focus {{background:{colours['hover']};}}
            QToolButton#chartTile:checked {{border-color:{colours['accent']};color:{colours['accent']};}}
        """)


def add_chart_grid(menu, pick, current=None):
    holder = QWidgetAction(menu)
    grid = ChartGrid(menu, pick, current)
    holder.setDefaultWidget(grid)
    menu.addAction(holder)
    return grid
