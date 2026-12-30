"""Library, home and editor side-panel widgets."""

import time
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
    QTimer,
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
    QVBoxLayout,
    QWidget,
)

from app import design
from app.core import LIVE_TAB, UPDATE_TAB, localized_widget, msg, presentation_menu, set_caption
from app.graphics import transition_overlay
from app.widgets.common import hairline, real_size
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
        # A plain field, a shade stronger while it is being typed in.
        colors, writing = design.tokens(self), self.field.hasFocus()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["press" if writing else "panel"] if light else colors["field_over" if writing else "press"]))
        painter.drawRoundedRect(box, design.CORNER, design.CORNER)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#60676d" if light else "#bbbfc2"), 1.6))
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
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)       # paintEvent covers all of it
        self.editor,self.pages,self.index = editor,pages,start
        self.renderer = SlideCanvas()
        self.renderer.live_polls = True            # polls take votes in the show
        self.renderer.setParent(self)
        self.renderer.hide()
        from app.show_move import ShowMoves
        self.moves = ShowMoves(self.renderer)
        self.renderer.motion = SlideMotion(self.renderer)
        self.renderer.motion.changed.connect(self.render_moving)
        self.renderer.motion.cameraFrame.connect(self.render_camera)
        self.unseen = None                           # when a frame was drawn that is not on the screen yet
        self.renderer.shape_animation.valueChanged.connect(lambda _: self.next_frame())
        self.renderer.shape_animation.finished.connect(self.render_moving)
        self.renderer.triggerFrame.connect(self.render_moving)
        from app.still_stage import StillStage
        self.stage = StillStage(self.renderer)
        self.finished.connect(lambda _: self.stage.clear())
        self.renderer.get_ready = self.get_ready
        self.warming = QTimer(self)                  # while the slide stands still
        self.warming.setInterval(40)
        self.warming.timeout.connect(self.warm)
        self.finished.connect(lambda _: self.warming.stop())
        self.finished.connect(lambda _: self.renderer.forget_triggers())
        self.finished.connect(lambda _: self.renderer.shape_animation.stop())
        self.finished.connect(lambda _:self.renderer.motion.sync([]))
        self.pixmap = QPixmap()
        self.show_page()

    def show_page(self, built=False):
        page, before = self.pages[self.index], None
        if self.editor.settings.get("animations_enabled",True):
            from app.morph import ShowMorph, page_of, style_of
            shown = getattr(self, "shown_index", self.index)
            style, morph = style_of(self.pages, shown, self.index), None
            zoom, self.zoom_move = self.__dict__.get("zoom_move"), None
            if zoom is not None:
                style = "zoom"
            if style == "morph" and self.isVisible() and shown != self.index:
                morph = ShowMorph(self.renderer, self.slide_place, self.devicePixelRatioF(), self.render_frame,
                                  page_of(self.pages, shown, self.index))
                before = morph.morph and morph.morph.old.items
            transition_overlay(self, style, (len(self.pages), shown, self.index, self.map_picture), morph,
                               self.renderer.shape_animation, zoom and (self.slide_place, *zoom))
        self.shown_index = self.index
        self.renderer.set_slide_size(page)
        self.renderer.motion.sync([])
        self.renderer.items = page["items"]
        if before is not None and not built:
            from app.morph import settle
            self.renderer.items = settle(before, page["items"], morph.only)
        self.renderer.items = self.moves.enter(self.index, self.renderer.items)
        self.renderer.background = page["background"]
        self.renderer.background_image = page.get("background_image","")
        self.renderer.background_style = page.get("background_style")
        self.renderer.motion.sync(self.renderer.items)
        self.renderer.clear_entry_sequence()
        from app.entrances import entry_plan
        if built:
            self.renderer.show_entry_step(len(entry_plan(self.renderer.items)[1]) - 1)
            self.moves.recall()
        elif self.editor.settings.get("animations_enabled", True):
            self.renderer.play_shape_entrance()
        else:
            self.renderer.show_entry_step(0)
        self.stage.round += 1
        self.render_frame()
        self.warming.start()

    def map_picture(self, index):
        """A small picture of a slide for the map transition, drawn once per show."""
        pictures = self.__dict__.setdefault("_map_pictures", {})
        if index not in pictures:
            page = self.pages[index]
            from app.slide_size import slide_size
            w, h = slide_size(page)
            image = self.editor.render_design_page(page, 640, max(1, round(640 * h / max(1, w))))
            pictures[index] = QPixmap.fromImage(image)
        return pictures[index]

    def step(self, direction):
        """Next / previous: first the objects that come in on a click, then the slides."""
        renderer = self.renderer
        if direction > 0 and renderer.entry_click_steps():
            if self.editor.settings.get("animations_enabled", True):
                renderer.play_shape_entrance(step=renderer.entry_step + 1)
            else:
                renderer.show_entry_step(renderer.entry_step + 1)
            self.render_frame()
            return
        if direction < 0 and renderer.entry_step:
            renderer.show_entry_step(renderer.entry_step - 1)
            self.render_frame()
            return
        target = max(0, min(len(self.pages) - 1, self.index + direction))
        if target != self.index:
            self.index = target
            self.show_page(built=direction < 0)

    def render_camera(self):
        """A camera's next frame: drawn at once, and only where the camera is."""
        began = time.perf_counter()
        if self.render_part([i for i in self.renderer.items if i.get("camera")]):
            self.renderer.motion.camera_drawn((time.perf_counter() - began) * 1000)

    def render_part(self, items):
        """Only these objects' part of the slide, drawn anew."""
        renderer = self.renderer
        if self.pixmap.isNull() or renderer.entering() \
                or getattr(renderer, "contest", None) is not None and renderer.contest.scene:
            return False
        from app.widgets.media import paint_area
        self.stage.forget()                          # painted into its frame
        area = paint_area(self.pixmap, renderer, items)
        target, ratio = self.picture_rect(), self.devicePixelRatioF()
        shown = QRectF(target).width() / self.pixmap.width()
        self.repaint(QRectF((target.x() + area.x() * shown) / ratio, (target.y() + area.y() * shown) / ratio,
                            area.width() * shown / ratio, area.height() * shown / ratio).toAlignedRect().adjusted(-1, -1, 1, 1))
        return True

    def moving_size(self):
        from app.slide_size import fit
        size, limit = real_size(self), 2560 if self.renderer.motion.models_move() else 7680
        return fit((self.renderer.slide_w, self.renderer.slide_h), min(limit, size.width()), min(limit, size.height()))

    def get_ready(self):
        """An animation starts now. During a slide change nothing is made: it would stand still meanwhile."""
        if self.__dict__.get("_transition_layer") is None and self.isVisible():
            self.stage.ready(*self.moving_size())

    def warm(self):
        if self.__dict__.get("_transition_layer") is not None or self.renderer.entering():
            return
        if self.stage.ready(*self.moving_size(), one=True):
            return
        if self.index + 1 < len(self.pages):         # then the next slide's: it comes without a wait
            from app.slide_size import fit, slide_size
            page, size = self.pages[self.index + 1], real_size(self)
            ahead = self.stage.next_slide(page)
            more = ahead.ready(*fit(slide_size(page), size.width(), size.height()), one=True)
            self.stage.weight = ahead.weight
            if more:
                return
        self.warming.stop()

    def next_frame(self):
        """A step of an animation's clock. While the frame before is not on the screen yet, another would never be seen."""
        if self.unseen is None or time.perf_counter() - self.unseen > .1:
            self.render_moving()

    def render_moving(self):
        """The next frame of an animation or a video: only what moves is drawn anew, at the screen's full resolution."""
        renderer, began = self.renderer, time.perf_counter()
        drawn = self.stage.draw(*self.moving_size())
        if drawn is None:
            self.render_whole()
        else:
            self.pixmap, fresh = drawn
            self.unseen = None if fresh.isEmpty() else began
            target, ratio = self.picture_rect(), self.devicePixelRatioF()
            grown = target.width() / self.pixmap.width() / ratio         # above 1: a slow computer's smaller frame
            spare = 0 if target.size() == self.pixmap.size() else 2
            for piece in fresh:
                self.update(QRectF(target.x() / ratio + piece.x() * grown, target.y() / ratio + piece.y() * grown, piece.width() * grown,
                                   piece.height() * grown).toAlignedRect().adjusted(-spare, -spare, spare, spare))
        renderer.motion.keep_pace((time.perf_counter() - began) * 1000)

    def render_frame(self):
        """Something on the slide may have changed: nothing of the frame before is used again."""
        self.stage.forget()
        self.render_moving()

    def render_whole(self):
        # Drawn at the screen's real resolution, so a 4K smart board shows a sharp slide. Only
        # while shapes move in (half a second) is it drawn smaller, so every frame keeps up.
        moving = self.renderer.entering()
        contest = getattr(self.renderer, "contest", None)
        limit = 1920 if contest is not None and contest.moving() else 2560 if moving or self.renderer.motion.models_move() else 7680
        size = real_size(self)
        width, height = min(limit, size.width()), min(limit, size.height())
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
            QTimer.singleShot(0, self.render_frame)
        return super().event(event)

    def picture_rect(self):
        """Where the slide lies in the window, in the screen's own pixels."""
        window = real_size(self)
        size = self.pixmap.size().scaled(window,Qt.AspectRatioMode.KeepAspectRatio)
        if abs(size.width()-self.pixmap.width()) <= 2 and abs(size.height()-self.pixmap.height()) <= 2:
            size = self.pixmap.size()     # one pixel of the slide on one pixel of the screen
        return QRect(QPoint((window.width()-size.width())//2,(window.height()-size.height())//2),size)

    def slide_place(self):
        """picture_rect in the window's own units."""
        target, ratio = QRectF(self.picture_rect()), self.devicePixelRatioF()
        return QRectF(target.x() / ratio, target.y() / ratio, target.width() / ratio, target.height() / ratio)

    def paintEvent(self,event):
        self.unseen = None
        painter = QPainter(self)
        target = self.picture_rect()
        ratio = self.devicePixelRatioF()
        if target.size() != real_size(self):
            painter.fillRect(self.rect(),Qt.GlobalColor.black)
        painter.scale(1/ratio,1/ratio)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,target.size() != self.pixmap.size())
        painter.drawPixmap(target,self.pixmap)
        painter.end()

    # Presenter remote (see app.remote): next, previous and start/end.
    def remote_accepts(self, action, key=""):
        return action in ("next", "previous", "start")

    def remote_action(self, action):
        if action == "start":
            self.reject()
            return
        self.step(1 if action == "next" else -1)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_V:
            for clip in self.renderer.motion.clips.values():
                if clip.player:
                    clip.toggle()
            return
        if event.key() in (Qt.Key.Key_Right,Qt.Key.Key_Space,Qt.Key.Key_PageDown):
            self.step(1)
        elif event.key() in (Qt.Key.Key_Left,Qt.Key.Key_PageUp):
            self.step(-1)
        else:
            super().keyPressEvent(event)


class SlideStrip(QListWidget):
    moved = Signal(int,int)

    def keyPressEvent(self, event):
        # The list's own Ctrl keys (it would copy a slide's number as text) are left to the slide: paste, copy, select all.
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            event.ignore()
            return
        super().keyPressEvent(event)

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
                           edge=QColor("#34383e"), accent=QColor("#ff7a52"))

    def set_colors(self, **colors):
        self.colors.update({key: QColor(value) for key, value in colors.items()})

    def thumb_width(self):
        view = self.parent()
        return max(60, view.viewport().width() - self.NUMBER - 14)

    slide = (960, 540)
    comments = None               # row -> how many comments are open on that slide

    def thumb_box(self, rect):
        width, (wide, tall) = self.thumb_width(), self.slide
        height = round(min(width * tall / wide, width * .62 * 16 / 9))      # an upright slide does not fill the list
        narrow = min(width, round(height * wide / tall))
        return QRectF(rect.left() + self.NUMBER + 4 + (width - narrow) / 2, rect.top() + 7, narrow, height)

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
        frame.addRoundedRect(thumb, 7, 7)
        if icon is not None and not icon.isNull():
            painter.save()
            painter.setClipPath(frame)
            if skipped:
                painter.setOpacity(.4)
            painter.drawPixmap(thumb.toRect(), icon.pixmap(QSize(256, 256)))
            painter.restore()
        if selected:
            # A slim ring of light with a faint halo round it.
            halo = QColor(self.colors["accent"])
            for spread, alpha in ((5, 22), (3.5, 40)):
                halo.setAlpha(alpha)
                painter.setPen(QPen(halo, 2))
                painter.drawRoundedRect(thumb.adjusted(-spread, -spread, spread, spread), 7 + spread, 7 + spread)
            painter.setPen(QPen(self.colors["accent"], 1.6))
            painter.drawRoundedRect(thumb.adjusted(-1.6, -1.6, 1.6, 1.6), 8.5, 8.5)
        else:
            painter.setPen(QPen(self.colors["muted"] if hovered else self.colors["edge"], 1))
            painter.drawPath(frame)
        count = self.comments(index.row()) if self.comments else 0
        if count:
            # A small bubble under the slide's number, as on the slide itself.
            box = QRectF(rect.left() + 5, thumb.top() + 20, 17, 13)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.colors["accent"])
            painter.drawRoundedRect(box, 3, 3)
            painter.drawPolygon([QPointF(box.left() + 3, box.bottom() - 1), QPointF(box.left() + 3, box.bottom() + 4),
                                 QPointF(box.left() + 8, box.bottom() - 1)])
            font.setPixelSize(10)
            font.setBold(True)
            font.setStrikeOut(False)
            painter.setFont(font)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, str(min(count, 99)))
        painter.restore()


class TransientRowDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        if not index.data(Qt.UserRole+10):
            super().paint(painter,option,index)


class LayerDelegate(QStyledItemDelegate):
    """A layer: its picture, its name, and at the end the eye that hides it. The chosen one lies on a card of ink."""
    EDGE, SIGN = 7, 30                         # room round the picture; the eye's place at the row's end

    def paint(self, painter, option, index):
        if index.data(Qt.ItemDataRole.UserRole + 10):
            return                             # it is being dragged
        from PySide6.QtWidgets import QStyle
        from app import design
        c = design.tokens(self.parent())
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        over = bool(option.state & QStyle.StateFlag.State_MouseOver)
        hidden = bool(index.data(LayerList.HIDDEN))
        card = QRectF(option.rect).adjusted(0, 1, 0, -1)
        ink = QColor(c["panel"] if chosen else c["ink"])
        quiet = QColor(ink)
        quiet.setAlphaF(.62 if chosen or over else .42)
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(Qt.PenStyle.NoPen)
        if chosen or over:
            painter.setBrush(QColor(c["ink"] if chosen else c["page"]))
            painter.drawRoundedRect(card, design.CORNER, design.CORNER)
        picture = index.data(LayerList.PICTURE)
        left = card.left() + self.EDGE
        if picture is not None:
            wide, tall = picture.width() / picture.devicePixelRatio(), picture.height() / picture.devicePixelRatio()
            wide, tall = round(wide), round(tall)
            spot = QRectF(left, card.top() + (card.height() - tall) / 2, wide, tall)
            painter.setOpacity(.35 if hidden else 1)
            painter.drawImage(spot, picture)
            line = QColor(ink)
            line.setAlphaF(.22)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(line, 1))
            painter.drawRoundedRect(spot.adjusted(.5, .5, -.5, -.5), design.CORNER - .5, design.CORNER - .5)
            painter.setOpacity(1)
            left = spot.right() + 11
        right = card.right() - self.SIGN
        self.eye(painter, QPointF(right + self.SIGN / 2 - 2, card.center().y()), ink if hidden else quiet, hidden)
        if index.data(LayerList.LOCKED):
            from app.widgets.slide_menu import menu_icon
            right -= 18
            menu_icon("lock", quiet.name(QColor.NameFormat.HexArgb)).paint(
                painter, QRectF(right + 2, card.center().y() - 7, 14, 14).toRect())
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold if chosen else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(quiet if hidden else ink)
        room = QRectF(left, card.top(), max(0, right - 6 - left), card.height())
        painter.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextSingleLine,
                         painter.fontMetrics().elidedText(str(index.data() or ""), Qt.TextElideMode.ElideRight, int(room.width())))
        painter.restore()

    @staticmethod
    def eye(painter, middle, colour, closed):
        painter.save()
        painter.translate(middle - QPointF(8, 6))
        painter.setPen(QPen(colour, 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(1, 6))
        path.cubicTo(4.5, 1, 11.5, 1, 15, 6)
        path.cubicTo(11.5, 11, 4.5, 11, 1, 6)
        painter.drawPath(path)
        painter.drawEllipse(QPointF(8, 6), 1.9, 1.9)
        if closed:
            painter.drawLine(QPointF(2, 1), QPointF(14, 11))
        painter.restore()


class LayerList(QListWidget):
    HIDDEN, PICTURE, LOCKED = Qt.ItemDataRole.UserRole + 1, Qt.ItemDataRole.UserRole + 3, Qt.ItemDataRole.UserRole + 4

    def __init__(self):
        super().__init__()
        self.setItemDelegate(LayerDelegate(self))
        self.setMouseTracking(True)

    def startDrag(self,actions):
        from PySide6.QtGui import QDrag
        from PySide6.QtCore import QPersistentModelIndex
        from app.touch import pointer
        index = self.currentIndex()
        if not index.isValid(): return
        tracked = QPersistentModelIndex(index)
        rect = self.visualRect(index)
        drag = QDrag(self)
        drag.setMimeData(self.model().mimeData([index]))
        drag.setPixmap(self.viewport().grab(rect))
        drag.setHotSpot(self.viewport().mapFromGlobal(pointer())-rect.topLeft())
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
            if event.position().x() >= self.visualItemRect(row).right() - LayerDelegate.SIGN:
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
    """Lies over the pages' area: thin straight lines on its four sides, as in desktop editors."""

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


class LaunchCardDelegate(QStyledItemDelegate):
    """Presentation card for Launch Slide: first-slide preview, name and details."""
    CARD = QSize(252, 200)
    THUMB = Qt.ItemDataRole.UserRole + 2
    META = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = dict(card=QColor("#1d1f22"), hover=QColor("#25272b"), edge=QColor("#303338"),
                           ink=QColor("#e7e8ea"), muted=QColor("#9a9da3"), accent=QColor("#ff7a52"),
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
            painter.setBrush(QColor("#ea3d14"))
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
