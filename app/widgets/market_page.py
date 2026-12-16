"""The market's screen: features and presentations to choose from, and a close look at one."""
from zipfile import BadZipFile

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.core import gold_logo, localized_widget, msg, set_caption
from app.graphics import ui_icon_pixmap
from app.market import CATEGORY_NAMES, FEATURES, catalogue, matches, price_text
from app.widgets.market_art import feature_picture

LARGE, SMALL = 1280, 640        # how wide the pictures of slides are kept
WIDEST, DETAIL_WIDEST = 1760, 1160
GAP = 14
UNREADABLE = (OSError, KeyError, BadZipFile)


def picture(data, width):
    image = QPixmap()
    image.loadFromData(data)
    return image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation) if image.width() > width else image


def rounded(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def draw_cover(painter, image, rect):
    """`image` filling all of `rect`, its overflow cut off evenly."""
    source = QRectF(image.rect())
    ratio = rect.width() / rect.height()
    if source.width() / source.height() > ratio:
        extra = source.width() - source.height() * ratio
        source.adjust(extra / 2, 0, -extra / 2, 0)
    else:
        extra = source.height() - source.width() / ratio
        source.adjust(0, extra / 2, 0, -extra / 2)
    painter.drawPixmap(rect, image, source)


class PictureButton(QAbstractButton):
    """A picture with rounded corners and a line of words under it."""
    RADIUS, WORDS = 12, 32

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image = QPixmap()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def colours(self):
        if getattr(self.window(), "_theme_is_light", False):
            return {"ink": "#26282c", "muted": "#6b6f76", "edge": "#dfe0e3", "stage": "#eceaf0", "accent": "#7a5a93"}
        return {"ink": "#e7e8ea", "muted": "#9a9da3", "edge": "#2b2e33", "stage": "#232128", "accent": "#b59ccb"}

    def words(self, pixels, weight=QFont.Weight.DemiBold):
        font = QFont(self.font())
        font.setPixelSize(pixels)
        font.setWeight(weight)
        return font

    def paintEvent(self, event):
        c = self.colours()
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(1.5, 1.5, self.width() - 3, self.height() - self.WORDS - 3)
        frame = rounded(rect, self.RADIUS)
        painter.fillPath(frame, QColor(c["stage"]))
        painter.save()
        painter.setClipPath(frame)
        if not self.image.isNull():
            draw_cover(painter, self.image, rect)
        if self.isDown() or self.underMouse():
            painter.fillRect(rect, QColor(0, 0, 0, 62 if self.isDown() else 34))
        painter.restore()
        strong = self.hasFocus()
        painter.setPen(QPen(QColor(c["accent" if strong else "edge"]), 2.5 if strong else 1))
        painter.drawPath(frame)
        self.paint_details(painter, rect, c)
        painter.end()

    def paint_gold_logo(self, painter, rect):
        """Marks what is paid: Shine Up's logo in gold on a dark chip, readable on any picture."""
        logo = gold_logo(15, self.devicePixelRatioF())
        size = logo.deviceIndependentSize()
        chip = QRectF(rect.right() - size.width() - 26, rect.bottom() - 34, size.width() + 18, 26)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(17, 18, 22, 228))
        painter.drawRoundedRect(chip, 13, 13)
        painter.drawPixmap(QPointF(chip.left() + 9, chip.top() + (chip.height() - size.height()) / 2), logo)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class MarketCard(PictureButton):
    """One presentation: its first slide, how many it has, its name and its price."""

    def __init__(self, item, language, parent=None):
        super().__init__(parent)
        self.item = item
        kind = msg(CATEGORY_NAMES[item.category])
        self.facts = msg("{0} slides · {1}", len(item.slides), kind) if item.slides else kind
        self.title, self.body = item.name(language), item.about(language)
        self.label = price_text(item.usd, language) if item.usd else str(msg("Free"))
        self.setAccessibleName(self.title)
        self.setAccessibleDescription(f"{self.facts} · {self.label}")
        self.setToolTip(self.body)

    def paint_details(self, painter, rect, c):
        painter.setPen(Qt.PenStyle.NoPen)
        if self.item.slides:
            count, font = str(len(self.item.slides)), self.words(12)
            width = 35 + QFontMetrics(font).horizontalAdvance(count)
            chip = QRectF(rect.right() - 8 - width, rect.top() + 8, width, 24)
            painter.setBrush(QColor(255, 255, 255, 238))
            painter.drawRoundedRect(chip, 12, 12)
            painter.drawPixmap(QPointF(chip.left() + 8, chip.top() + 5),
                               ui_icon_pixmap("monitor", "#26282c", 14, self.devicePixelRatioF(), 2))
            painter.setFont(font)
            painter.setPen(QColor("#26282c"))
            painter.drawText(chip.adjusted(26, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, count)
        if self.item.usd:
            self.paint_gold_logo(painter, rect)
        line = QRectF(rect.left() + 3, rect.bottom() + 7, rect.width() - 6, 22)
        font = self.words(13)
        painter.setFont(font)
        painter.setPen(QColor(c["muted"]))
        painter.drawText(line, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.label)
        room = line.width() - QFontMetrics(font).horizontalAdvance(self.label) - 12
        font = self.words(14)
        painter.setFont(font)
        painter.setPen(QColor(c["ink"]))
        painter.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         QFontMetrics(font).elidedText(self.title, Qt.TextElideMode.ElideRight, round(room)))


class FeatureTile(PictureButton):
    """A tall picture of something Shine Up can do for those who buy it."""
    RADIUS, SIZE = 14, QSize(180, 260)

    def __init__(self, feature, parent=None):
        super().__init__(parent)
        self.kind, self.title, self.body = feature["id"], msg(feature["name"]), msg(feature["about"])
        set_caption(self, "setAccessibleName", self.title)
        set_caption(self, "setToolTip", self.body)
        self.setFixedSize(self.SIZE)

    def paintEvent(self, event):
        if self.image.isNull():
            self.image = feature_picture(self.kind, self.SIZE.width() * 2, (self.SIZE.height() - self.WORDS) * 2)
        super().paintEvent(event)

    def paint_details(self, painter, rect, c):
        self.paint_gold_logo(painter, rect)
        font = self.words(14)
        painter.setFont(font)
        painter.setPen(QColor(c["ink"]))
        painter.drawText(QRectF(rect.left() + 4, rect.bottom() + 7, rect.width() - 8, 22),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         QFontMetrics(font).elidedText(self.title.render(), Qt.TextElideMode.ElideRight, round(rect.width() - 8)))


class TileStrip(QWidget):
    """Tiles side by side; round arrows move them along when they do not all fit."""

    def __init__(self, tiles, parent=None):
        super().__init__(parent)
        self.setObjectName("marketPlain")
        self.setFixedHeight(FeatureTile.SIZE.height())
        self.belt = QWidget(self)
        self.belt.setObjectName("marketPlain")
        row = QHBoxLayout(self.belt)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(GAP)
        for tile in tiles:
            row.addWidget(tile)
        self.belt.adjustSize()
        self.motion = QPropertyAnimation(self.belt, b"pos", self)
        self.motion.setDuration(220)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.finished.connect(self._show_arrows)
        self.arrows = []
        for way, name in ((-1, msg("Previous")), (1, msg("Next"))):
            arrow = QPushButton(self)
            arrow.setObjectName("marketArrow")
            arrow.setFixedSize(40, 40)
            arrow.setIconSize(QSize(18, 18))
            arrow.setCursor(Qt.CursorShape.PointingHandCursor)
            set_caption(arrow, "setAccessibleName", name)
            arrow.clicked.connect(lambda _checked=False, way=way: self.move_along(way))
            self.arrows.append(arrow)

    def _end(self):
        return min(0, self.width() - self.belt.width())

    def move_along(self, way):
        step = max(1, self.width() // (FeatureTile.SIZE.width() + GAP) - 1) * (FeatureTile.SIZE.width() + GAP)
        target = max(self._end(), min(0, self.belt.x() - way * step))
        self.motion.stop()
        if not getattr(self.window(), "settings", {}).get("animations_enabled", True):
            self.belt.move(target, 0)
            self._show_arrows()
            return
        self.motion.setStartValue(self.belt.pos())
        self.motion.setEndValue(QPoint(target, 0))
        self.motion.start()

    def _show_arrows(self):
        self.arrows[0].setVisible(self.belt.x() < 0)
        self.arrows[1].setVisible(self.belt.x() > self._end())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.motion.stop()
        self.belt.move(max(self._end(), min(0, self.belt.x())), 0)
        middle = (FeatureTile.SIZE.height() - FeatureTile.WORDS - 40) // 2
        self.arrows[0].move(8, middle)
        self.arrows[1].move(self.width() - 48, middle)
        for arrow in self.arrows:
            arrow.raise_()
        self._show_arrows()


class CardGrid(QWidget):
    """Cards in as many columns as the page says."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("marketPlain")
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(GAP)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    def show_cards(self, cards, shown, columns, width):
        for card in cards:
            self.grid.removeWidget(card)
            card.setVisible(card in shown)
        across = (width - GAP * (columns - 1)) // columns
        for number, card in enumerate(shown):
            card.setFixedSize(across, round(across * 9 / 16) + card.WORDS)
            self.grid.addWidget(card, number // columns, number % columns)


class SlideView(QAbstractButton):
    """One slide of the presentation being looked at: the large one, or a small one to choose it."""

    def __init__(self, radius, parent=None):
        super().__init__(parent)
        self.radius, self.image, self.chosen = radius, QPixmap(), False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)      # the ring is for the keyboard, not for a click
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_image(self, image):
        self.image = image
        self.update()

    def paintEvent(self, event):
        light = getattr(self.window(), "_theme_is_light", False)
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        frame = QPainterPath()
        frame.addRoundedRect(rect, self.radius, self.radius)
        painter.fillPath(frame, QColor("#f1eef5" if light else "#26232b"))
        if not self.image.isNull():
            ratio = self.devicePixelRatioF()
            # The whole slide, in the middle: a portrait one keeps its shape.
            fitted = self.image.scaled(rect.size().toSize() * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
            place = QRectF(0, 0, fitted.width() / ratio, fitted.height() / ratio)
            place.moveCenter(rect.center())
            painter.save()
            painter.setClipPath(frame)
            painter.drawPixmap(place, fitted, QRectF(fitted.rect()))
            painter.restore()
        strong = self.chosen or self.hasFocus()
        edge = ("#7a5a93" if light else "#b59ccb") if strong else ("#dfe0e3" if light else "#303338")
        painter.setPen(QPen(QColor(edge), 2 if strong else 1))
        painter.drawPath(frame)
        painter.end()


class MarketPage(QWidget):
    """`use` is sent with the presentation to open."""
    use = Signal(object)
    mine = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("marketPage")
        self.language = None
        self.cards, self.covers, self.current, self.slide = [], {}, None, 0
        self.images, self.thumbs = [], []
        self.columns = self.room = 0
        # Pictures are read one at a time between the window's other work, so the page opens at once.
        self.painting = QTimer(self)
        self.painting.setInterval(0)
        self.painting.timeout.connect(self._read_next)
        self.waiting = iter(())
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.stack.setObjectName("marketPlain")
        outer.addWidget(self.stack)
        self.stack.addWidget(self._build_shelf())
        self.stack.addWidget(self._build_detail())

    # ----- building
    def _scroll(self, column):
        scroll = QScrollArea()
        scroll.setObjectName("marketScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("marketPlain")
        holder = QWidget()
        holder.setObjectName("marketPlain")
        row = QHBoxLayout(holder)
        row.setContentsMargins(24, 26, 24, 40)
        row.addWidget(column, 0, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        column.setObjectName("marketPlain")
        scroll.setWidget(holder)
        return scroll

    @staticmethod
    def _label(text, name, wrap=False):
        label = localized_widget(QLabel, text)
        label.setObjectName(name)
        label.setWordWrap(wrap)
        return label

    def _build_shelf(self):
        column = QWidget()
        box = QVBoxLayout(column)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self._label(msg("Market"), "marketTitle"))
        box.addSpacing(4)
        box.addWidget(self._label(msg("More for Shine Up, and ready presentations."), "marketMuted", True))
        box.addSpacing(24)
        box.addWidget(self._label(msg("Features"), "marketSection"))
        box.addSpacing(12)
        self.tiles = [FeatureTile(feature) for feature in FEATURES]
        for tile in self.tiles:
            tile.clicked.connect(lambda _checked=False, chosen=tile: self.show_feature(chosen))
        self.strip_of_tiles = TileStrip(self.tiles)
        box.addWidget(self.strip_of_tiles)
        box.addSpacing(28)
        self.head = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.head.setSpacing(12)
        line = QHBoxLayout()
        line.setSpacing(12)
        line.addWidget(self._label(msg("Presentations"), "marketSection"), 1)
        self.link = localized_widget(QPushButton, msg("My presentations"))
        self.link.setObjectName("marketLink")
        self.link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.link.setLayoutDirection(Qt.LayoutDirection.RightToLeft)      # the arrow after the words
        self.link.clicked.connect(self.mine)
        self.search = QLineEdit()
        self.search.setObjectName("marketSearch")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedHeight(38)
        set_caption(self.search, "setPlaceholderText", msg("Search presentations"))
        set_caption(self.search, "setAccessibleName", msg("Search presentations"))
        self.search.textChanged.connect(lambda _text: self.refresh_cards())
        self.head.addLayout(line, 1)
        self.head.addWidget(self.search)
        line.addWidget(self.link)
        box.addLayout(self.head)
        box.addSpacing(12)
        self.nothing = self._label(msg("Nothing here matches. Try another word."), "marketMuted", True)
        self.empty = self._build_empty()
        self.grid = CardGrid()
        for widget in (self.nothing, self.empty, self.grid):
            box.addWidget(widget)
        self.shelf_column = column
        self.shelf = self._scroll(column)
        return self.shelf

    def _build_empty(self):
        """What the shelf says before anything is on it."""
        panel = QFrame()
        panel.setObjectName("marketEmpty")
        box = QVBoxLayout(panel)
        box.setContentsMargins(24, 48, 24, 54)
        box.setSpacing(8)
        self.bag = QLabel()
        self.bag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.bag)
        box.addSpacing(8)
        for text, name in ((msg("No presentations yet"), "marketSection"),
                           (msg("New presentations will appear here as they are added."), "marketMuted")):
            label = self._label(text, name, True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box.addWidget(label)
        return panel

    def _build_detail(self):
        column = QWidget()
        box = QVBoxLayout(column)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(14)
        self.back = localized_widget(QPushButton, msg("Back to the market"))
        self.back.setObjectName("marketBack")
        self.back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back.setIconSize(QSize(16, 16))
        self.back.clicked.connect(self.show_shelf)
        box.addWidget(self.back, 0, Qt.AlignmentFlag.AlignLeft)
        self.halves = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.halves.setSpacing(28)
        box.addLayout(self.halves)
        left = QVBoxLayout()
        left.setSpacing(12)
        self.large = SlideView(12)
        set_caption(self.large, "setToolTip", msg("Next slide"))
        self.large.clicked.connect(lambda: self.show_slide((self.slide + 1) % max(1, len(self.thumbs))))
        left.addWidget(self.large)
        self.strip = QWidget()
        self.strip.setObjectName("marketPlain")
        self.strip_grid = QGridLayout(self.strip)
        self.strip_grid.setContentsMargins(0, 0, 0, 0)
        self.strip_grid.setSpacing(8)
        left.addWidget(self.strip, 0, Qt.AlignmentFlag.AlignLeft)
        left.addStretch(1)
        self.halves.addLayout(left, 0)
        info = QVBoxLayout()
        info.setSpacing(10)
        self.name = self._label("", "marketName", True)
        self.about = self._label("", "marketAbout", True)
        self.facts = self._label("", "marketMuted", True)
        self.price = self._label("", "marketPrice")
        self.use_button = localized_widget(QPushButton, msg("Use this presentation"))
        self.use_button.setObjectName("marketUse")
        self.use_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.use_button.clicked.connect(lambda: self.use.emit(self.current))
        self.hint = self._label("", "marketMuted", True)
        for widget in (self.name, self.about, self.facts):
            info.addWidget(widget)
        info.addSpacing(8)
        for widget in (self.price, self.use_button, self.hint):
            info.addWidget(widget)
        info.addStretch(1)
        self.halves.addLayout(info, 1)
        self.detail_column = column
        self.detail = self._scroll(column)
        return self.detail

    # ----- the shelf
    def open(self, language):
        """Show the shelf, worded for `language`."""
        if language != self.language:
            self.language = language
            self.covers = {}
            self._discard(self.cards)
            self.cards = []
            for item in catalogue():
                card = MarketCard(item, language)
                card.clicked.connect(lambda _checked=False, chosen=card: self.show_detail(chosen))
                self.cards.append(card)
        self.show_shelf()
        self.refresh_cards()
        self._arrange()

    @staticmethod
    def _discard(widgets):
        for widget in widgets:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()

    def show_shelf(self):
        self.stack.setCurrentWidget(self.shelf)
        self.images, self.current = [], None
        self._read(self._read_covers([card for card in self.cards if card.item.id not in self.covers]))

    def refresh_cards(self):
        words = self.search.text()
        shown = [card for card in self.cards if matches(card.item, words)]
        self.grid.show_cards(self.cards, shown, max(1, self.columns), self.room)
        self.grid.setVisible(bool(shown))
        self.empty.setVisible(not self.cards)
        self.nothing.setVisible(bool(self.cards) and not shown)
        self.search.setVisible(bool(self.cards))

    # ----- one feature or presentation
    def _say(self, chosen, facts, price, soon, hint):
        set_caption(self.name, "setText", chosen.title)
        set_caption(self.about, "setText", chosen.body)
        set_caption(self.facts, "setText", facts)
        set_caption(self.price, "setText", price)
        set_caption(self.use_button, "setText", msg("Coming soon") if soon else msg("Use this presentation"))
        self.use_button.setEnabled(not soon)
        set_caption(self.hint, "setText", hint)
        self.price.setVisible(bool(price))

    def show_feature(self, tile):
        self.current, self.slide = None, 0
        self.images = []
        self._say(tile, msg("Shine Up feature"), "", True, msg("It cannot be bought yet."))
        self._discard(self.thumbs)
        self.thumbs = []
        self.strip.hide()
        self.large.setEnabled(False)
        self.large.set_image(feature_picture(tile.kind, LARGE, LARGE * 9 // 16))
        self._arrange(force=True)
        self.detail.verticalScrollBar().setValue(0)
        self.stack.setCurrentWidget(self.detail)
        self._read(iter(()))

    def show_detail(self, card):
        item = self.current = card.item
        paid = bool(item.usd)
        self.images = [QPixmap()] * len(item.slides)
        self._say(card, card.facts, price_text(item.usd, self.language) if paid else msg("Free"), paid,
                  msg("It cannot be bought yet.") if paid
                  else msg("A copy is added to your presentations. Change anything you like."))
        self._discard(self.thumbs)
        self.thumbs = []
        for number in range(len(item.slides)):
            thumb = SlideView(6)
            thumb.setAccessibleName(str(msg("Slide {0}", number + 1)))
            thumb.clicked.connect(lambda _checked=False, chosen=number: self.show_slide(chosen))
            self.thumbs.append(thumb)
        self.strip.setVisible(not paid)
        self.large.setEnabled(not paid)
        self.large.set_image(self.covers.get(item.id, QPixmap()))
        self.slide = 0
        self._arrange(force=True)
        self.show_slide(0)
        self.detail.verticalScrollBar().setValue(0)
        self.stack.setCurrentWidget(self.detail)
        self._read(self._read_slides(item))

    def show_slide(self, number):
        self.slide = number
        for index, thumb in enumerate(self.thumbs):
            thumb.chosen = index == number
            thumb.update()
        if number < len(self.images) and not self.images[number].isNull():
            self.large.set_image(self.images[number])

    # ----- reading the pictures
    def _read(self, steps):
        self.waiting = steps
        self.painting.start()

    def _read_next(self):
        if next(self.waiting, None) is None:
            self.painting.stop()

    def _read_covers(self, cards):
        for card in cards:
            try:
                self.covers[card.item.id] = card.image = picture(next(card.item.pictures()), SMALL)
            except UNREADABLE:      # the card stays, without a picture
                pass
            card.update()
            yield True

    def _read_slides(self, item):
        if item.usd:
            return
        try:
            for number, data in enumerate(item.pictures()):
                self.images[number] = picture(data, LARGE)
                self.thumbs[number].set_image(self.images[number])
                if number == self.slide:
                    self.large.set_image(self.images[number])
                yield True
        except UNREADABLE:
            return

    # ----- sizes: decided once, from the width of the whole page
    def _arrange(self, force=False):
        room = min(WIDEST, max(180, self.width() - 60))
        if room != self.room:
            self.room, self.columns = room, max(1, min(4, room // 250))
            self.shelf_column.setFixedWidth(room)
            wide = room >= 640
            self.head.setDirection(QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom)
            self.search.setFixedWidth(260 if wide else room)
            self.refresh_cards()
        room = min(DETAIL_WIDEST, room)
        self.detail_column.setFixedWidth(room)
        beside = room >= 760
        self.halves.setDirection(QBoxLayout.Direction.LeftToRight if beside else QBoxLayout.Direction.TopToBottom)
        width = round(room * .64) if beside else room
        if not force and self.large.width() == width:
            return
        self.large.setFixedSize(width, round(width * 9 / 16))
        across = max(3, min(6, width // 96))
        small = (width - 8 * (across - 1)) // across
        for number, thumb in enumerate(self.thumbs):
            thumb.setFixedSize(small, round(small * 9 / 16))
            self.strip_grid.addWidget(thumb, number // across, number % across)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    # ----- colours
    def colour_sheet(self, light):
        if light:
            background, ink, muted, edge, field, hover = "#f6f7f8", "#26282c", "#6b6f76", "#dfe0e3", "#ffffff", "#e9ebee"
        else:
            background, ink, muted, edge, field, hover = "#121214", "#e7e8ea", "#9a9da3", "#303338", "#1d1f22", "#232529"
        ratio = max([screen.devicePixelRatio() for screen in QApplication.screens()] or [1.0])
        self.back.setIcon(QIcon(ui_icon_pixmap("back", muted, 16, ratio)))
        self.bag.setPixmap(ui_icon_pixmap("market", "#7a5a93" if light else "#b59ccb", 52, ratio, 1.3))
        self.link.setIcon(QIcon(ui_icon_pixmap("forward", ink, 16, ratio)))
        for arrow, kind in zip(self.strip_of_tiles.arrows, ("back", "forward")):
            arrow.setIcon(QIcon(ui_icon_pixmap(kind, "#26282c", 18, ratio)))
        for button in [*self.cards, *self.tiles]:
            button.update()
        return f"""
            QWidget#marketPage {{background:{background};}}
            QWidget#marketPlain,QStackedWidget#marketPlain,QScrollArea#marketScroll {{background:transparent;border:0;}}
            QScrollBar:vertical {{background:transparent;width:8px;margin:2px;}}
            QScrollBar::handle:vertical {{background:{edge};border-radius:3px;min-height:30px;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;height:0;}}
            QWidget#marketPage QLabel {{background:transparent;color:{ink};}}
            QWidget#marketPage QLabel#marketTitle {{font-size:30px;font-weight:700;}}
            QWidget#marketPage QLabel#marketSection {{font-size:20px;font-weight:650;}}
            QWidget#marketPage QLabel#marketMuted {{color:{muted};font-size:14px;}}
            QWidget#marketPage QLabel#marketName {{font-size:26px;font-weight:700;}}
            QWidget#marketPage QLabel#marketAbout {{font-size:15px;}}
            QWidget#marketPage QLabel#marketPrice {{font-size:22px;font-weight:700;}}
            QFrame#marketEmpty {{background:{field};border:1px solid {edge};border-radius:14px;}}
            QLineEdit#marketSearch {{background:{field};color:{ink};border:1px solid {edge};border-radius:10px;
                padding:0 12px;font-size:14px;}}
            QLineEdit#marketSearch:focus {{border:1px solid #9785aa;}}
            QPushButton#marketLink {{background:transparent;color:{ink};border:0;border-radius:8px;padding:0 8px;
                font-size:13px;font-weight:600;min-height:30px;max-height:30px;}}
            QPushButton#marketLink:hover,QPushButton#marketLink:focus {{background:{hover};}}
            QPushButton#marketArrow {{background:#ffffff;border:1px solid #d9dce0;border-radius:20px;padding:0;
                min-width:38px;max-width:38px;min-height:38px;max-height:38px;}}
            QPushButton#marketArrow:hover,QPushButton#marketArrow:focus {{background:#eceef1;}}
            QPushButton#marketBack {{background:transparent;color:{muted};border:0;border-radius:8px;padding:0 12px 0 8px;
                font-size:13px;font-weight:600;min-height:32px;max-height:32px;}}
            QPushButton#marketBack:hover,QPushButton#marketBack:focus {{background:{hover};color:{ink};}}
            QPushButton#marketUse {{background:#644c88;color:#f6f2fb;border:0;border-radius:10px;padding:0 18px;
                font-size:15px;font-weight:650;min-height:44px;max-height:44px;}}
            QPushButton#marketUse:hover,QPushButton#marketUse:focus {{background:#715597;}}
            QPushButton#marketUse:disabled {{background:{hover};color:{muted};}}
        """
