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
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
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
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import localized_widget, msg, presentation_menu, set_caption
from app.graphics import transition_overlay
from app.widgets.common import StudioCue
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


class FontPicker(QComboBox):
    aboutToOpen = Signal()

    def __init__(self):
        super().__init__()
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QListView
        view = QListView()
        view.installEventFilter(self)
        view.setUniformItemSizes(True)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.setMinimumWidth(295)
        self.setView(view)
        view.setItemDelegate(FontPreviewDelegate(view))
        self.setMaxVisibleItems(10)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.addItems(QFontDatabase.families())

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
        self.renderer.setParent(self)
        self.renderer.hide()
        self.renderer.motion = SlideMotion(self.renderer)
        self.renderer.motion.changed.connect(self.render_frame)
        self.renderer.shape_animation.valueChanged.connect(lambda _: self.render_frame())
        self.finished.connect(lambda _: self.renderer.shape_animation.stop())
        self.finished.connect(lambda _:self.renderer.motion.sync([]))
        self.pixmap = QPixmap()
        self.show_page()

    def show_page(self):
        if self.editor.settings.get("animations_enabled",True):
            transition_overlay(self,self.pages[self.index].get("transition"))
        page = self.pages[self.index]
        self.renderer.motion.sync([])
        self.renderer.items = page["items"]
        self.renderer.background = page["background"]
        self.renderer.background_image = page.get("background_image","")
        self.renderer.motion.sync(self.renderer.items)
        if self.editor.settings.get("animations_enabled", True):
            self.renderer.play_shape_entrance()
        self.render_frame()

    def render_frame(self):
        image = self.editor.create_slide_image(1280,720,self.renderer)
        self.pixmap = QPixmap.fromImage(image)
        self.update()

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.fillRect(self.rect(),Qt.GlobalColor.black)
        size = self.pixmap.size().scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(QPoint(0,0),size)
        target.moveCenter(self.rect().center())
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(target,self.pixmap)
        painter.end()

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

    def sizeHint(self, option, index):
        return QSize(self.thumb_width() + self.NUMBER + 10, round(self.thumb_width() * 9 / 16) + 14)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        skipped = bool(index.data(Qt.ItemDataRole.FontRole) and index.data(Qt.ItemDataRole.FontRole).strikeOut())
        rect = option.rect
        width = self.thumb_width()
        thumb = QRectF(rect.left() + self.NUMBER + 4, rect.top() + 7, width, round(width * 9 / 16))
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
            painter.drawPixmap(thumb.toRect(), icon.pixmap(QSize(256, 144)))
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
        if event.button()==Qt.RightButton:
            self.menuRequested.emit(event.position().toPoint())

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

    def __init__(self, rail):
        super().__init__(rail)
        self.rail = rail
        self.start = None
        self.setFixedWidth(10)
        self.setCursor(Qt.SplitHCursor)
        self.setToolTip(str(msg("Resize sidebar")))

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
            self.resized.emit(210 if self.rail.width() < 140 else 58)


class LibraryViewport(QScrollArea):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_corners()

    def refresh_corners(self):
        from PySide6.QtGui import QRegion
        if self.property("libraryCorners"):
            outline = QPainterPath()
            outline.addRoundedRect(QRectF(self.rect()), 12, 12)
            self.setMask(QRegion(outline.toFillPolygon().toPolygon()))
        else:
            self.clearMask()


class WorkspaceTabBar(QTabBar):
    detachRequested = Signal(int)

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
            action = menu.addAction(str(msg("Move to new window")))
            if menu.exec(event.globalPos()) is action:
                self.detachRequested.emit(index)
            menu.deleteLater()

    def addTab(self, title):
        index = super().addTab(title)
        if index:
            button = QToolButton(self)
            button.setText("×")
            button.setFixedSize(22, 22)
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
