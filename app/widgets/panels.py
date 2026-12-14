"""Library, home and editor side-panel widgets, and the workspace tab bar."""
import math

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    QSizeF,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionTab,
    QStylePainter,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import LIVE_TAB, UPDATE_TAB, localized_widget, msg, presentation_menu, set_caption
from app.graphics import transition_overlay
from app.widgets.common import StudioCue, hairline
from app.widgets.media import SlideMotion
from app.widgets.canvas import SlideCanvas


class RailButton(QPushButton):
    def __init__(self):
        super().__init__()
        self.setIconSize(QSize(25,25))
        self.motion = QPropertyAnimation(self,b"iconSize",self)
        self.motion.setDuration(165)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)

    def animate_icon(self,size):
        self.motion.stop()
        if self.window().settings.get("animations_enabled",True):
            self.motion.setStartValue(self.iconSize())
            self.motion.setEndValue(QSize(size,size))
            self.motion.start()
        else:
            self.setIconSize(QSize(size,size))

    def enterEvent(self,event):
        super().enterEvent(event)
        self.animate_icon(30)

    def leaveEvent(self,event):
        super().leaveEvent(event)
        self.animate_icon(25)


class DashboardTile(QWidget):
    """Keep the pointer target steady while its card rises inside the grid cell."""
    def __init__(self, card, height):
        super().__init__()
        self.card = card
        card.setParent(self)
        self.setFixedHeight(height + 14)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.lift = 0
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(165)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.position_card)
        self.shadow = QGraphicsDropShadowEffect(card)
        self.shadow.setColor(QColor(9, 7, 15, 75))
        self.shadow.setBlurRadius(7)
        self.shadow.setOffset(0, 2)
        card.setGraphicsEffect(self.shadow)

    def position_card(self, lift):
        self.lift = int(lift)
        self.card.setGeometry(5, 6 - self.lift, self.width() - 10, self.height() - 14)
        self.shadow.setOffset(0, 2 + self.lift)

    def resizeEvent(self, event):
        self.position_card(self.lift)

    def animate(self, target):
        self.motion.stop()
        if self.window().settings.get("animations_enabled", True):
            self.motion.setStartValue(self.lift)
            self.motion.setEndValue(target)
            self.motion.start()
        else:
            self.position_card(0)

    def enterEvent(self, event):
        self.animate(3)

    def leaveEvent(self, event):
        self.animate(0)


class DashboardGrid(QWidget):
    def __init__(self, column_width, limit):
        super().__init__()
        self.column_width = column_width
        self.limit = limit
        self.columns = 0
        self.tiles = []
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Maximum)

    def resizeEvent(self, event):
        self.arrange()

    def arrange(self):
        columns = min(self.limit, max(1, (self.width() + 8) // (self.column_width + 8)))
        if columns == self.columns:
            return
        self.columns = columns
        for index, tile in enumerate(self.tiles):
            self.grid.addWidget(tile, index // columns, index % columns)
        for index in range(self.limit):
            self.grid.setColumnStretch(index, int(index < columns))

    def add_card(self, card, height):
        self.arrange()
        tile = DashboardTile(card, height)
        index = len(self.tiles)
        self.tiles.append(tile)
        self.grid.addWidget(tile, index // self.columns, index % self.columns)

    def clear(self):
        for tile in self.tiles:
            self.grid.removeWidget(tile)
            tile.hide()
            tile.deleteLater()
        self.tiles.clear()


class SidebarToggle(QToolButton):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        light = getattr(self.window(), "_theme_is_light", False)
        if self.underMouse() or self.hasFocus():
            painter.fillRect(self.rect(), QColor("#e5e7eb" if light else "#2e3035"))
        painter.translate(self.rect().center())
        ink = QColor("#50565d" if light else "#c5cbd1")
        painter.setPen(QPen(ink, 1.4))
        painter.drawRoundedRect(QRectF(-9,-6.5,18,13),2,2)
        painter.drawLine(QPointF(-3,-6),QPointF(-3,6))
        if self.isChecked():
            painter.fillRect(QRectF(-7,-4.5,2.5,9),ink)


class PresentationSearch(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(30)
        self.setMaximumWidth(660)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.field = QLineEdit(self)
        self.field.setObjectName("presentationSearchInput")
        self.field.setFrame(False)
        self.field.setClearButtonEnabled(True)
        set_caption(self.field,"setPlaceholderText",msg("Search presentations"))
        set_caption(self.field,"setAccessibleName",msg("Search presentations"))
        self.setFocusProxy(self.field)
        self.setCursor(Qt.IBeamCursor)
        self.field.installEventFilter(self)

    def resizeEvent(self,event):
        self.field.setGeometry(self.rect().adjusted(30,2,-8,-2))

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.field.setFocus(Qt.MouseFocusReason)

    def eventFilter(self,obj,event):
        if obj is self.field and event.type() in (QEvent.FocusIn,QEvent.FocusOut):
            self.update()
        return super().eventFilter(obj,event)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1,1,-1,-1)
        light = getattr(self.window(), "_theme_is_light", False)
        painter.setBrush(QColor("#ffffff" if light else "#202023"))
        outline = QColor("#c9c6ce" if light else "#414146")
        if self.field.hasFocus():
            outline = QColor("#80838b")
        painter.setPen(QPen(outline, 1))
        painter.drawRoundedRect(box, 6, 6)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#645d70" if light else "#bcb8c5"), 1.6))
        painter.drawEllipse(QPointF(14,13),4,4)
        painter.drawLine(17,16,21,20)
        painter.end()


class HomeSlideCover(QLabel):
    def paintEvent(self, event):
        pixmap = self.pixmap()
        if pixmap.isNull():
            return super().paintEvent(event)
        target = QRect(QPoint(), pixmap.size().scaled(self.size(), Qt.KeepAspectRatio))
        target.moveCenter(self.rect().center())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(target, pixmap)
        painter.end()


class RecentSlidePreview(QFrame):
    def __init__(self, project_name, open_callback, parent=None):
        super().__init__(parent)
        self.project_name = project_name
        self.open_callback = open_callback
        self.current_index = 0
        self.setObjectName("recentActivityPreview")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 12, 12, 11)
        column.setSpacing(6)
        self.heading_row = QHBoxLayout()
        self.title = localized_widget(QLabel, project_name)
        self.title.setObjectName("recentName")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.heading_row.addWidget(self.title, 1)
        column.addLayout(self.heading_row)
        self.metadata = QHBoxLayout()
        self.slide_name = QLabel()
        self.slide_name.setObjectName("recentTime")
        self.page_count = QLabel()
        self.page_count.setObjectName("recentCount")
        self.metadata.addWidget(self.slide_name)
        self.metadata.addStretch(1)
        self.metadata.addWidget(self.page_count)
        column.addLayout(self.metadata)
        for label in (self.title, self.slide_name, self.page_count):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(108)

    def enterEvent(self, event):
        if hasattr(self,"pin_button"):
            self.pin_button.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if hasattr(self,"pin_button"):
            self.pin_button.setVisible(self.pin_button.isChecked())
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_callback()
        super().mousePressEvent(event)


class PinBurst(QWidget):
    def __init__(self, card):
        super().__init__(card)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setGeometry(card.rect())
        card.installEventFilter(self)
        self.motion = QVariantAnimation(self)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.setDuration(650)
        self.motion.valueChanged.connect(self.update_frame)
        self.motion.finished.connect(self.hide)
        self.motion.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.motion.start()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
        return False

    def update_frame(self, value):
        self.update()

    def paintEvent(self, event):
        card = self.parentWidget()
        pin = card.pin_button
        origin = QPointF(pin.mapTo(card, pin.rect().center()))
        t = self.motion.currentValue()
        travel = 1 - (1-t)**2
        radius = 6 + travel * min(self.width()*.85, self.height()*1.8)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QPainterPath()
        bounds.addRoundedRect(QRectF(self.rect()), 14, 14)
        painter.setClipPath(bounds)
        glow = QRadialGradient(origin, radius)
        glow.setColorAt(0, QColor(211, 155, 255, int(115*(1-t))))
        glow.setColorAt(.74, QColor(151, 65, 255, int(69*(1-t))))
        glow.setColorAt(1, QColor(151, 65, 255, 0))
        painter.fillPath(bounds, glow)
        painter.setPen(QPen(QColor(193, 108, 255, int(188*(1-t)**1.3)), 1.6))
        painter.drawEllipse(origin, radius*.8, radius*.8)
        for i in range(22):
            angle = i*2.39996
            direction = QPointF(math.cos(angle), math.sin(angle))
            distance = radius*(.4 + (i*7 % 13)/20)
            painter.setPen(QPen(QColor(223, 170+i%4*12, 255, int(230*(1-t))), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            tip = origin + direction*distance
            painter.drawLine(tip, tip-direction*(2+6*(1-t)))


# The fonts offered for text: 21 that ship with Windows, read Turkish, keep a normal line height
# (no symbol fonts, none whose tall lines throw a text box off) and do not look alike.
# Sans serif, serif, monospaced, display, then handwriting.
TEXT_FONTS = ("Segoe UI", "Arial", "Calibri", "Verdana", "Trebuchet MS", "Bahnschrift", "Franklin Gothic Medium",
              "Candara", "Century Gothic", "Times New Roman", "Georgia", "Cambria", "Constantia", "Palatino Linotype",
              "Consolas", "Courier New", "Impact", "Arial Black", "Comic Sans MS", "Ink Free", "Segoe Script")
# Used, in this order, for any of the above a computer does not have, so the list stays 21 long.
SPARE_FONTS = ("Sitka Text", "Rockwell", "Lucida Console", "Gill Sans MT", "Tahoma")


def text_fonts():
    from PySide6.QtGui import QFontDatabase
    installed = set(QFontDatabase.families())
    chosen = [f for f in TEXT_FONTS if f in installed]
    for spare in SPARE_FONTS:
        if len(chosen) >= len(TEXT_FONTS):
            break
        if spare in installed and spare not in chosen:
            chosen.append(spare)
    return chosen or ["Segoe UI"]


class FontPicker(QComboBox):
    aboutToOpen = Signal()

    def __init__(self):
        super().__init__()
        from PySide6.QtWidgets import QListView
        view = QListView()
        view.installEventFilter(self)
        view.setUniformItemSizes(True)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.setMinimumWidth(295)
        self.setView(view)
        view.setItemDelegate(FontPreviewDelegate(view))
        self.setMaxVisibleItems(12)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.addItems(text_fonts())

    def eventFilter(self,watched,event):
        if event.type()==QEvent.ShortcutOverride and event.key()==Qt.Key_Escape:
            event.accept()
            return True
        return super().eventFilter(watched,event)

    def event(self,event):
        if event.type() in (QEvent.ShortcutOverride,QEvent.KeyPress) and event.key()==Qt.Key_Escape and self.view().isVisible():
            if event.type()==QEvent.KeyPress:
                self.hidePopup()
            event.accept()
            return True
        return super().event(event)

    def paintEvent(self,event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().buttonText().color(),1.7))
        x,y = self.width()-12,self.height()//2
        painter.drawLine(x-4,y-2,x,y+2)
        painter.drawLine(x,y+2,x+4,y-2)
        painter.end()

    def showPopup(self):
        self.aboutToOpen.emit()
        super().showPopup()


class TypographySizeBox(QSpinBox):
    def paintEvent(self,event):
        from PySide6.QtWidgets import QStyleOptionSpinBox,QStyle
        super().paintEvent(event)
        opt = QStyleOptionSpinBox()
        self.initStyleOption(opt)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().buttonText().color(),1.5))
        for control,direction in ((QStyle.SC_SpinBoxUp,-1),(QStyle.SC_SpinBoxDown,1)):
            center = self.style().subControlRect(QStyle.CC_SpinBox,opt,control,self).center()
            x,y = center.x(),center.y()
            painter.drawLine(x-3,y-direction,x,y+direction)
            painter.drawLine(x,y+direction,x+3,y-direction)
        painter.end()


class FontPreviewDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(272,32)

    def paint(self,painter,option,index):
        from PySide6.QtWidgets import QStyleOptionViewItem, QStyle
        from PySide6.QtGui import QPalette
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled,index)
        family = styled.text
        styled.text = ""
        view = option.widget
        view.style().drawControl(QStyle.CE_ItemViewItem,styled,painter,view)
        selected = bool(option.state & QStyle.State_Selected)
        painter.save()
        painter.setPen(option.palette.color(QPalette.HighlightedText if selected else QPalette.Text))
        bounds = option.rect.adjusted(10,0,-10,0)
        name = bounds.adjusted(0,0,-58,0)
        painter.setFont(view.font())
        painter.drawText(name,Qt.AlignVCenter|Qt.AlignLeft,
                         painter.fontMetrics().elidedText(family,Qt.ElideRight,name.width()))
        painter.setFont(QFont(family,13))
        painter.drawText(bounds.adjusted(name.width()+6,0,0,0),Qt.AlignVCenter|Qt.AlignRight,"Aa")
        painter.restore()


class DesignPreview(QDialog):
    def __init__(self,editor,pages,start):
        super().__init__(editor)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.editor,self.pages,self.index = editor,pages,start
        self.renderer = SlideCanvas()
        self.renderer.live_polls = True            # polls take votes in the show
        self.renderer.setParent(self)
        self.renderer.hide()
        self.renderer.motion = SlideMotion(self.renderer)
        self.renderer.motion.changed.connect(self.render_frame)
        self.renderer.shape_animation.valueChanged.connect(lambda _: self.render_frame())
        self.renderer.shape_animation.finished.connect(self.render_frame)  # last frame at full sharpness
        self.finished.connect(lambda _: self.renderer.shape_animation.stop())
        self.finished.connect(lambda _:self.renderer.motion.sync([]))
        self.pixmap = QPixmap()
        self.show_page()

    def show_page(self):
        if self.editor.settings.get("animations_enabled",True):
            transition_overlay(self,self.pages[self.index].get("transition"))
        page = self.pages[self.index]
        self.renderer.set_slide_size(page)
        self.renderer.motion.sync([])
        self.renderer.items = page["items"]
        self.renderer.background = page["background"]
        self.renderer.background_image = page.get("background_image","")
        self.renderer.motion.sync(self.renderer.items)
        if self.editor.settings.get("animations_enabled", True):
            self.renderer.play_shape_entrance()
        self.render_frame()

    def render_frame(self):
        # Drawn at the screen's real resolution, so a 4K smart board shows a sharp slide.
        ratio = max(1.0, self.devicePixelRatioF())
        moving = self.renderer.shape_animation.state() == self.renderer.shape_animation.State.Running
        limit = 2560 if moving else 3840
        width = max(1280, min(limit, round(self.width() * ratio)))
        height = max(1280, min(limit, round(self.height() * ratio)))
        image = self.editor.create_slide_image(width, height, self.renderer)
        self.pixmap = QPixmap.fromImage(image)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.pages:
            self.render_frame()

    def event(self, event):
        # Moved to a screen with other scaling (a 4K board after the laptop): the same size in
        # points is more real pixels there, so the slide is drawn again for them.
        if event.type() == QEvent.Type.DevicePixelRatioChange and self.pages:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self.render_frame)
        return super().event(event)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.fillRect(self.rect(),Qt.GlobalColor.black)
        size = self.pixmap.size().scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(QPoint(0,0),size)
        target.moveCenter(self.rect().center())
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(target,self.pixmap)
        painter.end()

    # Presenter remote (see app.remote): next, previous and start/end.
    def remote_accepts(self, action, key=""):
        return action in ("next", "previous", "start")

    def remote_action(self, action):
        if action == "start":
            self.reject()
            return
        step = 1 if action == "next" else -1
        target = max(0, min(len(self.pages) - 1, self.index + step))
        if target != self.index:
            self.index = target
            self.show_page()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_V:
            for clip in self.renderer.motion.clips.values():
                if clip.player:
                    if clip.player.isPlaying():
                        clip.player.pause()
                    else:
                        clip.player.play()
            return
        if event.key() in (Qt.Key.Key_Right,Qt.Key.Key_Space,Qt.Key.Key_PageDown):
            self.index = min(len(self.pages)-1,self.index+1)
        elif event.key() in (Qt.Key.Key_Left,Qt.Key.Key_PageUp):
            self.index = max(0,self.index-1)
        else:
            super().keyPressEvent(event)
            return
        self.show_page()


class SlideStrip(QListWidget):
    moved = Signal(int,int)

    def dropEvent(self,event):
        if event.source() is not self:
            event.ignore()
            return
        source = self.currentRow()
        point = event.position().toPoint()
        row = self.indexAt(point).row()
        target = self.count() if row < 0 else row + (point.y() > self.visualItemRect(self.item(row)).center().y())
        target -= target > source
        event.ignore()
        if 0 <= source < self.count() and source != target:
            self.moved.emit(source,target)


class SlideThumbDelegate(QStyledItemDelegate):
    """Slide list row: number on the left, a large 16:9 thumbnail with a rounded frame."""
    NUMBER = 22

    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = dict(ink=QColor("#e2e6ec"), muted=QColor("#a2a9b3"), hover=QColor("#2e3238"),
                           edge=QColor("#34383e"), accent=QColor("#9785aa"))

    def set_colors(self, **colors):
        self.colors.update({key: QColor(value) for key, value in colors.items()})

    def thumb_width(self):
        view = self.parent()
        return max(60, view.viewport().width() - self.NUMBER - 14)

    portrait = False

    def thumb_box(self, rect):
        width = self.thumb_width()
        if self.portrait:
            tall = round(width * .62 * 16 / 9)
            narrow = round(tall * 9 / 16)
            return QRectF(rect.left() + self.NUMBER + 4 + (width - narrow) / 2, rect.top() + 7, narrow, tall)
        return QRectF(rect.left() + self.NUMBER + 4, rect.top() + 7, width, round(width * 9 / 16))

    def sizeHint(self, option, index):
        return QSize(self.thumb_width() + self.NUMBER + 10, round(self.thumb_box(QRect()).height()) + 14)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        skipped = bool(index.data(Qt.ItemDataRole.FontRole) and index.data(Qt.ItemDataRole.FontRole).strikeOut())
        rect = option.rect
        thumb = self.thumb_box(rect)
        number = QRect(rect.left(), round(thumb.top()), self.NUMBER, 18)
        font = QFont(option.font)
        font.setPixelSize(11)
        font.setBold(selected)
        font.setStrikeOut(skipped)
        painter.setFont(font)
        painter.setPen(self.colors["ink"] if selected else self.colors["muted"])
        painter.drawText(number, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, str(index.row() + 1))
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        frame = QPainterPath()
        frame.addRoundedRect(thumb, 4, 4)
        if icon is not None and not icon.isNull():
            painter.save()
            painter.setClipPath(frame)
            if skipped:
                painter.setOpacity(.4)
            painter.drawPixmap(thumb.toRect(), icon.pixmap(QSize(144, 256) if self.portrait else QSize(256, 144)))
            painter.restore()
        if selected:
            painter.setPen(QPen(self.colors["accent"], 2.2))
            painter.drawRoundedRect(thumb.adjusted(-1.5, -1.5, 1.5, 1.5), 5, 5)
        else:
            painter.setPen(QPen(self.colors["muted"] if hovered else self.colors["edge"], 1))
            painter.drawPath(frame)
        painter.restore()


class TransientRowDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        if not index.data(Qt.UserRole+10):
            super().paint(painter,option,index)


class LayerList(QListWidget):
    def __init__(self):
        super().__init__()
        self.setItemDelegate(TransientRowDelegate(self))

    def startDrag(self,actions):
        from PySide6.QtGui import QDrag
        from PySide6.QtCore import QPersistentModelIndex
        index = self.currentIndex()
        if not index.isValid(): return
        tracked = QPersistentModelIndex(index)
        rect = self.visualRect(index)
        drag = QDrag(self)
        drag.setMimeData(self.model().mimeData([index]))
        drag.setPixmap(self.viewport().grab(rect))
        drag.setHotSpot(self.viewport().mapFromGlobal(QCursor.pos())-rect.topLeft())
        self.model().setData(index,True,Qt.UserRole+10)
        try:
            drag.exec(actions,Qt.MoveAction)
        finally:
            if tracked.isValid():
                self.item(tracked.row()).setData(Qt.UserRole+10,None)
            drag.deleteLater()

    groupingRequested = Signal(bool)
    toggleRequested = Signal(int)
    visibilityRequested = Signal(int)

    def mousePressEvent(self,event):
        row = self.itemAt(event.position().toPoint())
        if row and event.button()==Qt.MouseButton.LeftButton:
            idx = row.data(Qt.ItemDataRole.UserRole)
            if event.position().x() < self.visualItemRect(row).left()+30:
                self.visibilityRequested.emit(idx)
                return
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.toggleRequested.emit(idx)
                return
        super().mousePressEvent(event)

    reorderRequested = Signal(int, int)
    deleteRequested = Signal()

    def keyPressEvent(self,event):
        if (event.key()==Qt.Key.Key_G and event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and getattr(self.window(),"settings",{}).get("shortcuts_enabled",True)):
            self.groupingRequested.emit(bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        if event.key()==Qt.Key.Key_Delete and self.currentItem():
            self.deleteRequested.emit()
            return
        super().keyPressEvent(event)

    def dropEvent(self, event):
        if event.source() is not self or self.currentRow() < 0:
            event.ignore()
            return
        source = self.currentRow()
        target = self.indexAt(event.position().toPoint()).row()
        if target < 0:
            target = self.count()
        elif self.dropIndicatorPosition() == QAbstractItemView.DropIndicatorPosition.BelowItem:
            target += 1
        if target > source:
            target -= 1
        # The canvas stores its frontmost object last.
        event.ignore()
        if target != source:
            self.reorderRequested.emit(self.item(source).data(Qt.ItemDataRole.UserRole), source - target)


class ProjectRows(QListWidget):
    removeRequested = Signal()
    menuRequested = Signal(QPoint)

    def __init__(self):
        super().__init__()
        self.setItemDelegate(TransientRowDelegate(self))
        self.setContextMenuPolicy(Qt.PreventContextMenu)

    def animate_removal(self,row):
        from PySide6.QtCore import QPersistentModelIndex
        area = self.visualItemRect(row)
        if not self.viewport().rect().intersects(area): return False
        cue = StudioCue(self.viewport(),"remove",area)
        tracked = QPersistentModelIndex(self.indexFromItem(row))
        row.setData(Qt.UserRole+10,True)
        row.setFlags(Qt.NoItemFlags)
        if self.viewMode() == QListWidget.ViewMode.IconMode:
            # Cards sit in a fixed grid: the card leaves after its cue, the others close up.
            def drop():
                if tracked.isValid(): self.takeItem(tracked.row())
            cue.motion.finished.connect(drop)
            return True
        collapse = QVariantAnimation(self)
        collapse.setDuration(360)
        collapse.setStartValue(row.sizeHint().height())
        collapse.setEndValue(1)
        collapse.setEasingCurve(QEasingCurve.Type.InOutCubic)
        def shrink(height):
            if tracked.isValid():
                self.item(tracked.row()).setSizeHint(QSize(0,height))
                self.doItemsLayout()
        def finish():
            if tracked.isValid(): self.takeItem(tracked.row())
            collapse.deleteLater()
        collapse.valueChanged.connect(shrink)
        collapse.finished.connect(finish)
        cue.motion.finished.connect(collapse.start)
        return True

    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        point = event.position().toPoint()
        if event.button()==Qt.RightButton:
            self.menuRequested.emit(point)
        elif event.button()==Qt.LeftButton:
            # The "⋯" on a card opens the same menu as a right click.
            item = self.itemAt(point)
            delegate = self.itemDelegate()
            if item is not None and hasattr(delegate, "more_rect") and \
                    delegate.more_rect(self.visualItemRect(item)).contains(QPointF(point)):
                self.menuRequested.emit(point)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Delete:
            if not event.isAutoRepeat():
                self.removeRequested.emit()
            event.accept()
        elif event.key()==Qt.Key_Menu and self.currentItem():
            self.menuRequested.emit(self.visualItemRect(self.currentItem()).center())
        else:
            super().keyPressEvent(event)


class WorkspacePages(QStackedWidget):
    def minimumSizeHint(self):
        page = self.currentWidget()
        return page.minimumSizeHint().expandedTo(page.minimumSize()) if page else QSize()

    def sizeHint(self):
        page = self.currentWidget()
        return page.sizeHint() if page else QSize()


class LibraryGrip(QWidget):
    resized = Signal(int)
    toggleRequested = Signal()

    def __init__(self, rail):
        super().__init__(rail)
        self.rail = rail
        self.start = None
        self.setFixedWidth(10)
        self.setCursor(Qt.SplitHCursor)
        self.setToolTip(str(msg("Resize sidebar")))
        # Laid over the rail's right edge rather than beside its buttons: they stay centred.
        rail.installEventFilter(self)
        self.place()

    def place(self):
        self.setGeometry(self.rail.width() - self.width(), 0, self.width(), self.rail.height())
        self.raise_()

    def eventFilter(self, watched, event):
        if watched is self.rail and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.place()
        return False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#90949c" if self.underMouse() else "#757982"))
        for offset in (-5, 0, 5):
            painter.drawEllipse(QPointF(self.width()/2, self.height()/2 + offset), 1.3, 1.3)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = event.globalPosition().x(), self.rail.width()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            origin, width = self.start
            self.resized.emit(round(width + event.globalPosition().x() - origin))

    def mouseReleaseEvent(self, event):
        self.start = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = None
            self.toggleRequested.emit()


class LibraryViewport(QScrollArea):
    def refresh_corners(self):
        # The rounded corners are painted by LibraryFrame's outline; a mask would cut them in hard steps.
        self.clearMask()


class LibraryOutline(QWidget):
    """Lies over the pages' area: thin straight lines on its top, left and bottom, as in desktop editors.
    The area itself runs to the window's right edge, with square corners."""

    def __init__(self, frame):
        super().__init__(frame)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def paintEvent(self, event):
        frame = self.parentWidget()
        if not frame.property("libraryCorners"):
            return
        from app.widgets.common import hairline
        light = getattr(self.window(), "_theme_is_light", False)
        width = hairline(self)
        painter = QPainter(self)
        area = QRectF(self.rect())
        line = QColor("#d9dce0" if light else "#303236")
        painter.fillRect(QRectF(0, 0, area.width(), width), line)
        painter.fillRect(QRectF(0, 0, width, area.height()), line)
        painter.fillRect(QRectF(0, area.height() - width, area.width(), width), line)


class LibraryFrame(QFrame):
    """The card that holds the pages; its outline always lies on top."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.outline = LibraryOutline(self)

    def childEvent(self, event):
        super().childEvent(event)
        if event.added() and hasattr(self, "outline"):
            self.outline.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.outline.setGeometry(self.rect())
        self.outline.raise_()


class TabCloseButton(QToolButton):
    """A tab's close button: a clean drawn cross, with a small square hover spot that keeps inside the tab."""
    SPOT = 16

    def __init__(self, parent=None):
        super().__init__(parent)
        # A little wider than the spot: the spare room on the right keeps it off the tab's edge.
        self.setFixedSize(self.SPOT + 8, self.SPOT + 4)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def spot(self):
        return QRectF(1, (self.height() - self.SPOT) / 2, self.SPOT, self.SPOT)

    def paintEvent(self, event):
        light = getattr(self.window(), "_theme_is_light", False)
        hovered = self.underMouse()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        spot = self.spot()
        if hovered or self.isDown():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 34 if self.isDown() else 20) if light
                             else QColor(255, 255, 255, 40 if self.isDown() else 26))
            painter.drawRoundedRect(spot, 2, 2)
        if hovered:
            ink = QColor("#202228" if light else "#ffffff")
        else:
            ink = QColor("#5b606a" if light else "#a3a7b0")
        pen = QPen(ink, 1.3)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        c, r = spot.center(), 3.2
        painter.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
        painter.drawLine(QPointF(c.x() + r, c.y() - r), QPointF(c.x() - r, c.y() + r))


class WorkspaceTabBar(QTabBar):
    detachRequested = Signal(int)
    renameRequested = Signal(int)

    def paintEvent(self, event):
        # The Home tab is hidden but stays current on the home page; Qt would still
        # paint its selected background as a thin sliver at the left edge.
        current = self.currentIndex()
        if current < 0 or self.isTabVisible(current):
            super().paintEvent(event)
            self.paint_open_mark(current)
            return
        painter = QStylePainter(self)
        for index in range(self.count()):
            if not self.isTabVisible(index) or not self.tabRect(index).intersects(event.rect()):
                continue
            option = QStyleOptionTab()
            self.initStyleOption(option, index)
            painter.drawControl(QStyle.ControlElement.CE_TabBarTab, option)

    def paint_open_mark(self, index):
        """A 2 px bar in the accent colour along the open tab's foot (style sheet borders come out
        washed out on the light theme)."""
        if index < 0 or not self.isTabVisible(index) or self.objectName() != "workspaceTabs":
            return
        light = getattr(self.window(), "_theme_is_light", False)
        rect = self.tabRect(index)
        painter = QPainter(self)
        painter.fillRect(QRectF(rect.left(), rect.bottom() + 1 - 2, rect.width() - 1, 2),
                         QColor("#6f4f88" if light else "#a58bc9"))
        painter.end()

    def mouseDoubleClickEvent(self, event):
        index = self.tabAt(event.position().toPoint())
        if index > 0 and event.button() == Qt.LeftButton:
            self.renameRequested.emit(index)
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        index = self.tabAt(event.position().toPoint())
        self._drag_key = self.tabData(index) if index > 0 and event.button() == Qt.LeftButton else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        key = getattr(self, "_drag_key", None)
        self._drag_key = None
        outside = not self.rect().adjusted(-20, -20, 20, 20).contains(event.position().toPoint())
        super().mouseReleaseEvent(event)
        if key and outside and event.button() == Qt.LeftButton:
            index = next((i for i in range(1, self.count()) if self.tabData(i) == key), -1)
            if index > 0:
                self.detachRequested.emit(index)

    def contextMenuEvent(self, event):
        index = self.tabAt(event.pos())
        if index > 0:
            menu = presentation_menu(self)
            rename = menu.addAction(str(msg("Rename")))
            rename.setEnabled(self.tabData(index) not in (LIVE_TAB, UPDATE_TAB))
            action = menu.addAction(str(msg("Move to new window")))
            action.setEnabled(self.tabData(index) != UPDATE_TAB)
            chosen = menu.exec(event.globalPos())
            if chosen is action:
                self.detachRequested.emit(index)
            elif chosen is rename:
                self.renameRequested.emit(index)
            menu.deleteLater()

    def addTab(self, title):
        index = super().addTab(title)
        if index:
            button = TabCloseButton(self)
            set_caption(button, "setAccessibleName", msg("Close tab"))
            set_caption(button, "setToolTip", msg("Close tab"))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setObjectName("workspaceTabClose")
            side = QTabBar.ButtonPosition.RightSide
            self.setTabButton(index, side, button)
            def close():
                current = next((i for i in range(self.count()) if self.tabButton(i, side) is button), -1)
                if current > 0:
                    self.tabCloseRequested.emit(current)
            button.clicked.connect(close)
        return index

    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        size.setWidth(66 if self.tabData(index) == "__home__" or index == 0 else max(112, min(216, size.width())))
        return size


class LaunchCardDelegate(QStyledItemDelegate):
    """Presentation card for Launch Slide: first-slide preview, name and details."""
    CARD = QSize(252, 200)
    THUMB = Qt.ItemDataRole.UserRole + 2
    META = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = dict(card=QColor("#1d1f22"), hover=QColor("#25272b"), edge=QColor("#303338"),
                           ink=QColor("#e7e8ea"), muted=QColor("#9a9da3"), accent=QColor("#9785aa"),
                           placeholder=QColor("#2a2c30"))

    def set_colors(self, **colors):
        self.colors.update({key: QColor(value) for key, value in colors.items()})

    def sizeHint(self, option, index):
        return self.CARD

    def card_rect(self, rect):
        return QRectF(rect).adjusted(6, 6, -6, -6)

    def thumb_rect(self, rect):
        card = self.card_rect(rect)
        width = card.width() - 16
        return QRectF(card.left() + 8, card.top() + 8, width, width * 9 / 16)

    def badge_rect(self, rect):
        """The small square play button in the preview's bottom-right corner, shown on hover."""
        thumb = self.thumb_rect(rect)
        return QRectF(thumb.right() - 36, thumb.bottom() - 36, 30, 30)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        card = self.card_rect(option.rect)
        if hovered or selected:
            # A flat, square tile behind the hovered or chosen presentation.
            painter.fillRect(card, self.colors["hover"])
        thumb = QRectF(self.thumb_rect(option.rect).toAlignedRect())
        pixmap = index.data(self.THUMB)
        if isinstance(pixmap, QPixmap) and not pixmap.isNull():
            fitted = QSizeF(pixmap.size()).scaled(thumb.size(), Qt.AspectRatioMode.KeepAspectRatio)
            if abs(fitted.width() - thumb.width()) > 2 or abs(fitted.height() - thumb.height()) > 2:
                # A portrait slide on a landscape tile: shown whole, on a dark mat.
                painter.fillRect(thumb, QColor("#101114"))
            target = QRectF(QPointF(), fitted)
            target.moveCenter(thumb.center())
            painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))
        else:
            painter.fillRect(thumb, self.colors["placeholder"])
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if selected:
            pen = QPen(self.colors["accent"], 2)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            painter.setPen(pen)
            painter.drawRect(thumb.adjusted(-1, -1, 1, 1))
        else:
            width = hairline(option.widget) if option.widget is not None else 1
            pen = QPen(self.colors["edge"], width)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            painter.setPen(pen)
            painter.drawRect(thumb.adjusted(width / 2, width / 2, -width / 2, -width / 2))

        if hovered or selected:
            badge = self.badge_rect(option.rect)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#6f4f88"))
            painter.drawRoundedRect(badge, 2, 2)
            centre = badge.center()
            triangle = QPainterPath(QPointF(centre.x() - 4, centre.y() - 6))
            triangle.lineTo(centre.x() + 6, centre.y())
            triangle.lineTo(centre.x() - 4, centre.y() + 6)
            triangle.closeSubpath()
            painter.fillPath(triangle, QColor("#ffffff"))

        text_left = thumb.left()
        text_width = thumb.width()
        font = QFont(option.font)
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(self.colors["ink"])
        name = QFontMetrics(font).elidedText(index.data(Qt.ItemDataRole.DisplayRole) or "",
                                             Qt.TextElideMode.ElideRight, round(text_width))
        painter.drawText(QRectF(text_left, thumb.bottom() + 9, text_width, 20),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(self.colors["muted"])
        meta = QFontMetrics(font).elidedText(str(index.data(self.META) or ""),
                                             Qt.TextElideMode.ElideRight, round(text_width))
        painter.drawText(QRectF(text_left, thumb.bottom() + 29, text_width, 18),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, meta)
        painter.restore()


class ChoiceGrid(QWidget):
    """The starting-point cards: one row of four on a wide window, two rows of two on a narrow one."""

    WIDE = 4 * 230 + 3 * 18

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cards = []
        self.columns = 0
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(18)

    def add(self, card):
        self.cards.append(card)
        self.columns = 0
        self.arrange()

    def arrange(self):
        columns = 4 if self.width() >= self.WIDE or not self.isVisible() and self.width() == 0 else 2
        columns = min(columns, max(1, len(self.cards)))
        if columns == self.columns:
            return
        self.columns = columns
        for card in self.cards:
            self.grid.removeWidget(card)
        for index, card in enumerate(self.cards):
            self.grid.addWidget(card, index // columns, index % columns)
        for column in range(4):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()


class CreateChoiceCard(QAbstractButton):
    """A starting point on the create screen: drawn preview, title, description and shortcut."""

    def __init__(self, kind, title, body, shortcut="", parent=None):
        super().__init__(parent)
        self.kind, self.title, self.body, self.shortcut = kind, title, body, shortcut
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(190, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(350)
        set_caption(self, "setAccessibleName", title)
        set_caption(self, "setToolTip", body)

    def sizeHint(self):
        return QSize(290, 350)

    def palette_colors(self):
        light = getattr(self.window(), "_theme_is_light", False)
        if light:
            return dict(card="#ffffff", hover="#fbf9fd", edge="#dfe0e3", stage="#f1eef5", ink="#26282c",
                        muted="#6b6f76", sheet="#ffffff", line="#d4cfdc", accent="#7a5a93", chip="#f0f1f3")
        return dict(card="#1d1f22", hover="#232529", edge="#303338", stage="#26232b", ink="#e7e8ea",
                    muted="#9a9da3", sheet="#f4f2f7", line="#cfc8d8", accent="#9785aa", chip="#2a2c30")

    def paint_preview(self, painter, stage, c):
        accent = QColor(c["accent"])
        centre = stage.center()

        def slide(rect, fill, edge, dashed=False):
            pen = QPen(QColor(edge), 1.4)
            if dashed:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(QColor(fill))
            painter.drawRoundedRect(rect, 6, 6)

        w, h = 150, 84
        if self.kind == "presentation":
            for step, alpha in ((2, 90), (1, 160)):
                back = QRectF(centre.x() - w / 2 + step * 12, centre.y() - h / 2 - step * 10, w, h)
                fill = QColor(c["sheet"])
                fill.setAlpha(alpha)
                slide(back, fill, c["line"])
            front = QRectF(centre.x() - w / 2, centre.y() - h / 2 + 6, w, h)
            slide(front, c["sheet"], c["line"])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawRoundedRect(QRectF(front.left() + 16, front.top() + 18, 70, 9), 4, 4)
            painter.setBrush(QColor(c["line"]))
            for row, length in enumerate((104, 86, 96)):
                painter.drawRoundedRect(QRectF(front.left() + 16, front.top() + 38 + row * 12, length, 5), 2.5, 2.5)
        elif self.kind == "slide":
            rect = QRectF(centre.x() - w / 2, centre.y() - h / 2, w, h)
            slide(rect, c["sheet"], c["line"], dashed=True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawEllipse(centre, 17, 17)
            pen = QPen(QColor("#ffffff"), 2.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(centre.x() - 7, centre.y()), QPointF(centre.x() + 7, centre.y()))
            painter.drawLine(QPointF(centre.x(), centre.y() - 7), QPointF(centre.x(), centre.y() + 7))
        elif self.kind == "portrait":
            # A tall 9:16 slide beside a faint wide one: the turn from landscape to portrait.
            wide = QRectF(centre.x() - 66, centre.y() - 14, 92, 52)
            faint = QColor(c["sheet"])
            faint.setAlpha(90)
            slide(wide, faint, c["line"], dashed=True)
            tall = QRectF(centre.x() + 2, centre.y() - 54, 56, 100)
            slide(tall, c["sheet"], c["line"])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawRoundedRect(QRectF(tall.left() + 9, tall.top() + 14, 30, 7), 3.5, 3.5)
            painter.setBrush(QColor(c["line"]))
            painter.drawRoundedRect(QRectF(tall.left() + 9, tall.top() + 30, 38, 34), 4, 4)
            for row, length in enumerate((36, 28)):
                painter.drawRoundedRect(QRectF(tall.left() + 9, tall.top() + 72 + row * 10, length, 4), 2, 2)
            pen = QPen(accent, 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            turn = QPainterPath(QPointF(wide.left() + 10, wide.top() - 8))
            turn.quadTo(wide.left() + 26, wide.top() - 34, tall.left() - 6, tall.top() + 6)
            painter.drawPath(turn)
            painter.drawLine(QPointF(tall.left() - 6, tall.top() + 6), QPointF(tall.left() - 15, tall.top() + 4))
            painter.drawLine(QPointF(tall.left() - 6, tall.top() + 6), QPointF(tall.left() - 9, tall.top() + 14))
        else:
            rect = QRectF(centre.x() - 36, centre.y() - 50, 72, 92)
            page = QPainterPath()
            page.moveTo(rect.left() + 8, rect.top())
            page.lineTo(rect.right() - 20, rect.top())
            page.lineTo(rect.right(), rect.top() + 20)
            page.lineTo(rect.right(), rect.bottom() - 8)
            page.quadTo(rect.right(), rect.bottom(), rect.right() - 8, rect.bottom())
            page.lineTo(rect.left() + 8, rect.bottom())
            page.quadTo(rect.left(), rect.bottom(), rect.left(), rect.bottom() - 8)
            page.lineTo(rect.left(), rect.top() + 8)
            page.quadTo(rect.left(), rect.top(), rect.left() + 8, rect.top())
            painter.setPen(QPen(QColor(c["line"]), 1.4))
            painter.setBrush(QColor(c["sheet"]))
            painter.drawPath(page)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c["line"]))
            for row in range(3):
                painter.drawRoundedRect(QRectF(rect.left() + 12, rect.top() + 30 + row * 11, 40 - row * 8, 5), 2.5, 2.5)
            badge = QPointF(rect.right() + 6, rect.bottom() - 6)
            painter.setBrush(accent)
            painter.drawEllipse(badge, 17, 17)
            pen = QPen(QColor("#ffffff"), 2.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(badge.x(), badge.y() - 8), QPointF(badge.x(), badge.y() + 6))
            arrow = QPainterPath(QPointF(badge.x() - 6, badge.y() + 1))
            arrow.lineTo(badge.x(), badge.y() + 7)
            arrow.lineTo(badge.x() + 6, badge.y() + 1)
            painter.drawPath(arrow)

    def paintEvent(self, event):
        c = self.palette_colors()
        hovered = self.underMouse() or self.isDown()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        edge = QColor(c["accent"]) if hovered or self.hasFocus() else QColor(c["edge"])
        painter.setPen(QPen(edge, 1.5 if hovered or self.hasFocus() else 1))
        painter.setBrush(QColor(c["hover"] if hovered else c["card"]))
        painter.drawRoundedRect(card, 14, 14)

        stage = QRectF(card.left() + 12, card.top() + 12, card.width() - 24, 158)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(c["stage"]))
        painter.drawRoundedRect(stage, 10, 10)
        painter.save()
        if self.isDown():
            painter.translate(0, 1)
        self.paint_preview(painter, stage, c)
        painter.restore()

        left, width = card.left() + 22, card.width() - 44
        font = QFont(self.font())
        font.setPixelSize(17)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(c["ink"]))
        title = self.title.render() if hasattr(self.title, "render") else str(self.title)
        painter.drawText(QRectF(left, stage.bottom() + 18, width, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         QFontMetrics(font).elidedText(title, Qt.TextElideMode.ElideRight, round(width)))
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(c["muted"]))
        body = self.body.render() if hasattr(self.body, "render") else str(self.body)
        painter.drawText(QRectF(left, stage.bottom() + 46, width, 76),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, body)

        footer_y = card.bottom() - 34
        if self.shortcut:
            font.setPixelSize(11)
            painter.setFont(font)
            chip_width = QFontMetrics(font).horizontalAdvance(self.shortcut) + 16
            chip = QRectF(left, footer_y, chip_width, 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c["chip"]))
            painter.drawRoundedRect(chip, 6, 6)
            painter.setPen(QColor(c["muted"]))
            painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, self.shortcut)
        arrow_x = card.right() - 30 + (4 if hovered else 0)
        pen = QPen(QColor(c["accent"] if hovered else c["muted"]), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        y = footer_y + 11
        painter.drawLine(QPointF(arrow_x - 8, y), QPointF(arrow_x + 6, y))
        head = QPainterPath(QPointF(arrow_x + 1, y - 5))
        head.lineTo(arrow_x + 6, y)
        head.lineTo(arrow_x + 1, y + 5)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(head)
        painter.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class TemplateCard(CreateChoiceCard):
    """A ready-made presentation: first-slide preview, name and a one-line description."""
    THUMB_HEIGHT = 128

    def __init__(self, template_id, title, body, detail, parent=None):
        super().__init__("template", title, body, "", parent)
        self.template_id, self.detail = template_id, detail
        self.preview = QPixmap()
        self.setMinimumSize(200, self.THUMB_HEIGHT + 82)
        self.setFixedHeight(self.THUMB_HEIGHT + 82)

    def sizeHint(self):
        return QSize(300, self.THUMB_HEIGHT + 82)

    def paintEvent(self, event):
        c = self.palette_colors()
        hovered = self.underMouse() or self.isDown()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        card = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        focused = hovered or self.hasFocus()
        painter.setPen(QPen(QColor(c["accent"] if focused else c["edge"]), 1.5 if focused else 1))
        painter.setBrush(QColor(c["hover"] if hovered else c["card"]))
        painter.drawRoundedRect(card, 14, 14)
        thumb = QRectF(card.left() + 10, card.top() + 10, card.width() - 20, self.THUMB_HEIGHT)
        frame = QPainterPath()
        frame.addRoundedRect(thumb, 9, 9)
        painter.save()
        painter.setClipPath(frame)
        if self.preview.isNull():
            painter.fillPath(frame, QColor(c["stage"]))
        else:
            # Cover the frame: crop the 16:9 preview to the card's proportions.
            source = QRectF(self.preview.rect())
            ratio = thumb.width() / thumb.height()
            if source.width() / source.height() > ratio:
                trim = source.width() - source.height() * ratio
                source.adjust(trim / 2, 0, -trim / 2, 0)
            else:
                trim = source.height() - source.width() / ratio
                source.adjust(0, trim / 2, 0, -trim / 2)
            painter.drawPixmap(thumb, self.preview, source)
        painter.restore()
        painter.setPen(QPen(QColor(c["edge"]), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(frame)
        left, text_width = thumb.left() + 4, thumb.width() - 8
        font = QFont(self.font())
        font.setPixelSize(15)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(c["ink"]))
        title = self.title.render() if hasattr(self.title, "render") else str(self.title)
        painter.drawText(QRectF(left, thumb.bottom() + 10, text_width, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         QFontMetrics(font).elidedText(title, Qt.TextElideMode.ElideRight, round(text_width)))
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(c["muted"]))
        detail = self.detail.render() if hasattr(self.detail, "render") else str(self.detail)
        painter.drawText(QRectF(left, thumb.bottom() + 34, text_width, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         QFontMetrics(font).elidedText(detail, Qt.TextElideMode.ElideRight, round(text_width)))
        painter.end()


class ProjectCardDelegate(LaunchCardDelegate):
    """Compact presentation card for All presentations: preview, name, details; "⋯" on hover."""
    CARD = QSize(196, 170)
    ACTIVE = Qt.ItemDataRole.UserRole + 3

    def card_rect(self, rect):
        return QRectF(rect).adjusted(6, 6, -6, -6)

    def thumb_rect(self, rect):
        card = self.card_rect(rect)
        width = card.width() - 16
        return QRectF(card.left() + 8, card.top() + 8, width, width * 9 / 16)

    def more_rect(self, rect):
        thumb = self.thumb_rect(rect)
        return QRectF(thumb.right() - 32, thumb.top() + 6, 26, 22)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        card = self.card_rect(option.rect)
        if hovered or selected:
            # Lifted a little: a soft shadow under the card.
            for step, alpha in ((4, 10), (2, 18)):
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, alpha))
                painter.drawRoundedRect(card.adjusted(-step / 2, 0, step / 2, step), 12, 12)
        edge = QColor(self.colors["accent"]) if selected else QColor(self.colors["edge"])
        if hovered and not selected:
            edge = QColor(self.colors["accent"])
            edge.setAlpha(120)
        painter.setPen(QPen(edge, 1.6 if selected else 1))
        painter.setBrush(self.colors["hover"] if hovered or selected else self.colors["card"])
        painter.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 11, 11)

        thumb = self.thumb_rect(option.rect)
        frame = QPainterPath()
        frame.addRoundedRect(thumb, 7, 7)
        painter.save()
        painter.setClipPath(frame)
        pixmap = index.data(self.THUMB)
        if isinstance(pixmap, QPixmap) and not pixmap.isNull():
            fitted = QSizeF(pixmap.size()).scaled(thumb.size(), Qt.AspectRatioMode.KeepAspectRatio)
            if abs(fitted.width() - thumb.width()) > 2 or abs(fitted.height() - thumb.height()) > 2:
                painter.fillPath(frame, QColor("#101114"))
            target = QRectF(QPointF(), fitted)
            target.moveCenter(thumb.center())
            painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))
        else:
            painter.fillPath(frame, self.colors["placeholder"])
        painter.restore()
        line = QColor(self.colors["edge"])
        line.setAlpha(170)
        painter.setPen(QPen(line, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(frame)

        font = QFont(option.font)
        if index.data(self.ACTIVE):
            # The presentation open right now.
            font.setPixelSize(10)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            label = str(index.data(self.ACTIVE))
            pill = QRectF(thumb.left() + 6, thumb.top() + 6, QFontMetrics(font).horizontalAdvance(label) + 14, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(122, 90, 147, 235))
            painter.drawRoundedRect(pill, 9, 9)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, label)
        if hovered:
            more = self.more_rect(option.rect)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(20, 21, 24, 200))
            painter.drawRoundedRect(more, 7, 7)
            painter.setBrush(QColor("#ffffff"))
            for dx in (-5, 0, 5):
                painter.drawEllipse(QPointF(more.center().x() + dx, more.center().y()), 1.4, 1.4)

        text_left = thumb.left() + 1
        text_width = thumb.width() - 2
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(self.colors["ink"])
        name = QFontMetrics(font).elidedText(index.data(Qt.ItemDataRole.DisplayRole) or "",
                                             Qt.TextElideMode.ElideRight, round(text_width))
        painter.drawText(QRectF(text_left, thumb.bottom() + 8, text_width, 18),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(self.colors["muted"])
        meta = QFontMetrics(font).elidedText(str(index.data(self.META) or ""),
                                             Qt.TextElideMode.ElideRight, round(text_width))
        painter.drawText(QRectF(text_left, thumb.bottom() + 27, text_width, 15),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, meta)
        painter.restore()
