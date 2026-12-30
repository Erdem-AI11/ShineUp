"""SlideCanvas, the interactive slide editor surface."""
import math
import time
import uuid
from collections import OrderedDict
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import (
    QBuffer,
    QIODevice,
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    QTimer,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QTextCursor,
    QTextLayout,
    QTextOption,
    QTransform,
)
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QMessageBox, QWidget

from app.font_fallback import qfont
from app.charts import draw_chart
from app.shape_forms import ASPECT
from app import trim
from app.core import LINES, PENS, SHAPES, SQUARE_SHAPES, VIDEO_SUFFIXES, msg, presentation_menu
from app.graphics import STAR_SHAPE
from app.ink_shape import SHAPED, LiveInk
from app.graphics import (
    animated_shape,
    ink_path,
    spline_segment,
    simplify_ink,
    steady_ink,
    curve_tangents,
    glyph_outline,
    ink_pressure,
    line_nodes,
    line_path,
    paint_shape,
    paint_stroke,
    paint_soft_edged,
    recolored_pixmap,
    soft_edge_amount,
    soft_outline,
    shape_transform,
    item_turn,
    draw_turn_handle,
    turn_cursor,
    resolved_text_alignment,
    store_line_nodes,
    text_weight,
    vector_hit,
    vector_path,
)
from app.backgrounds import (base_color, blur_image, glass_settings, paint_glows, paint_gradient, paint_pattern,
                             scene_signature, style_signature)
from app.rich_text import remap_runs, run_formats
from app.widgets.canvas_touch import CanvasTouchMixin
from app.widgets.canvas_marking import TextMarkMixin
from app.widgets.canvas_script import ScriptMixin, keep_looks, keep_scripts, look_of, show_looks, show_scripts
from app.widgets.canvas_crop import CropModeMixin
from app.widgets.canvas_comments import CommentMarks
from app.widgets.canvas_camera import CameraMixin
from app.widgets.canvas_code import CanvasCodeMixin
from app.widgets.canvas_model import ModelMixin
from app.widgets.canvas_triggers import TriggerMixin
from app.widgets.canvas_turn import TurnMixin, plain_angle, seen_box
from app.widgets.common import CanvasSurface, InlineTextEdit


FRIEND = QColor("#0f8f7e")          # whatever a friend editing along has in hand, and the tab they share


ICON_MIME = "application/x-shineup-icon"      # as in app/icon_library.py
PHOTO_MIME = "application/x-shineup-photo"    # as in app/photo_search.py


class PictureCache(OrderedDict):
    """The slides' opened pictures, by path. A 4K picture takes 32 MB, so those not used for longest
    are let go beyond ROOM; they are read again from the slide or the file when needed."""
    ROOM = 480 * 2 ** 20

    def __init__(self):
        super().__init__()
        self.held = 0

    @staticmethod
    def weight(pixmap):
        return pixmap.width() * pixmap.height() * 4

    def get(self, path, default=None):
        if path not in self:
            return default
        self.move_to_end(path)
        return self[path]

    def __setitem__(self, path, pixmap):
        if path in self:
            self.held -= self.weight(self[path])
        super().__setitem__(path, pixmap)
        self.move_to_end(path)
        self.held += self.weight(pixmap)
        while self.held > self.ROOM and len(self) > 1:
            oldest = next(iter(self))
            self.held -= self.weight(self[oldest])
            del self[oldest]


# Where the words go in a shape (left, top, width, height as shares of it): inside its filled area.
SHAPE_WORDS = {"ellipse":(.15,.15,.70,.70),"circle":(.15,.15,.70,.70),"triangle":(.27,.56,.46,.36),"star":(.33,.39,.34,.23),
               "arrow":(.08,.34,.65,.32)}


def words_place(shape):
    if shape.get("text_box"):                    # as the .pptx it came from has it
        return tuple(shape["text_box"])
    if shape.get("shape") == "chevron" and "point" in shape:       # between the notch and the point
        cut = min(.4, float(shape["point"]))
        return cut + .02, .07, .96 - 2 * cut, .86
    return SHAPE_WORDS.get(shape.get("shape"), (.05, .07, .90, .86))


class SlideCanvas(TriggerMixin, ModelMixin, CameraMixin, CommentMarks, CanvasCodeMixin, TurnMixin, CanvasTouchMixin, TextMarkMixin, ScriptMixin, CropModeMixin, QWidget):
    FRAME, HANDLE = QColor("#48A5FF"), QColor("#286BC5")
    def wheelEvent(self,event):
        # A pinch (Ctrl+wheel) over the selected object resizes it.
        if event.modifiers() & Qt.ControlModifier and not self.stroke_points and self.wheel_pinch(event):
            return
        # Pinch zoom (Ctrl+wheel) and, once zoomed in, two-finger panning belong to the surface.
        surface = self.parentWidget()
        if isinstance(surface,CanvasSurface) and (event.modifiers() & Qt.ControlModifier or surface.zoom > 1):
            surface.wheelEvent(event)
        else:
            super().wheelEvent(event)

    def event(self,event):
        surface = self.parentWidget()
        if (event.type() == QEvent.Type.ShortcutOverride and getattr(self, "path_draw", None) is not None
                and event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Backspace)):
            event.accept()         # while a path is drawn these keys finish, cancel or step back
            return True
        if (event.type() == QEvent.Type.ShortcutOverride and getattr(self, "trigger_pick", None) is not None
                and event.key() == Qt.Key.Key_Escape):
            event.accept()
            return True
        if (event.type() == QEvent.Type.ShortcutOverride and self.crop_alive()
                and event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Left,
                                    Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Delete,
                                    Qt.Key.Key_Backspace)):
            event.accept()         # while cropping these keys finish, cancel or move the picture
            return True
        if event.type() in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd,
                            QEvent.Type.TouchCancel):
            return self.touch_event(event)
        if event.type() == QEvent.Type.NativeGesture and self.native_pinch(event):
            return True
        if event.type() == QEvent.Type.NativeGesture and isinstance(surface,CanvasSurface):
            return surface.event(event)
        return super().event(event)

    layerLocked = Signal(int)
    # The slide's own size in canvas units: 960 x 540 (16:9) or, for a portrait deck, 540 x 960.
    slide_w, slide_h = 960, 540

    @property
    def inner_frame(self):
        """The safe area guide: 5 % in from every edge."""
        return QRectF(self.slide_w * .05, self.slide_h * .05, self.slide_w * .9, self.slide_h * .9)

    def set_slide_size(self, page_or_portrait):
        """Landscape or portrait, from a page dict (its \"size\") or a bool."""
        from app.slide_size import slide_size
        self.slide_w, self.slide_h = slide_size(page_or_portrait)
    selectionChanged = Signal(int)
    previewChanged = Signal()
    triggerFrame = Signal()             # what a click on an object started has moved on
    imageRequested = Signal()
    chartRequested = Signal(int)
    pollRequested = Signal(int)
    formulaRequested = Signal(int)
    wheelRequested = Signal(int)
    cloudRequested = Signal(int)
    diagramRequested = Signal()
    placeRequested = Signal(int)              # an empty picture place of a diagram
    commentPressed = Signal(str)
    commentRequested = Signal()
    trimRequested = Signal(int)
    looksChanged = Signal()             # other letters are marked in the text being written, or they look different
    lookAsked = Signal(str)             # Ctrl+B, Ctrl+I, Ctrl+U: "bold", "italic", "underline"
    scriptChanged = Signal(str)         # "up", "down" or "": how the letters at the caret stand
    countdownRequested = Signal(int)
    iconRequested = Signal()
    iconDropped = Signal(str, object)
    photoDropped = Signal(int, object)
    linkRequested = Signal(int)
    pair_host = None                    # the editor, on its own canvas
    masterAction = Signal(str, str)     # "remove" / "edit" / "hide", the object's master_ref
    mediaDropped = Signal(object, object)
    linkPasted = Signal(str)                 # the address of a YouTube video
    tablePasted = Signal(object)              # cells copied in Excel
    backgroundRequested = Signal()
    backgroundImageRequested = Signal()
    deleteRequested = Signal()

    def __init__(self):
        super().__init__()
        self.shape_target = None
        self.path_draw = None            # drawing a Custom Path: {"item", "anim", "points", "done", ...}
        self.path_grab = None            # dragging one point of a drawn Custom Path
        self.blends_as_picture = False   # PDF: highlighter ink and glass cards, which blend with what lies under them
        self.entry_clock = None          # set (ms into the sequence) to draw entrances at that moment (video export)
        self.shape_animation = QVariantAnimation(self)
        self.shape_animation.setStartValue(0.0)
        self.shape_animation.setEndValue(1.0)
        self.shape_animation.setDuration(500)
        # The value is the time in ms; each object eases on its own (see entry_progress).
        self.shape_animation.setEasingCurve(QEasingCurve.Type.Linear)
        self.shape_animation.valueChanged.connect(self.update_entry_frame)
        self.shape_animation.finished.connect(self._entry_finished)
        self.init_triggers()
        self._preview_sequence = False
        self.entry_reveal = QVariantAnimation(self)
        self.entry_reveal.setDuration(160)
        self.entry_reveal.setStartValue(0.0)
        self.entry_reveal.setEndValue(1.0)
        self.entry_reveal.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.entry_reveal.valueChanged.connect(self.update_entry_frame)
        self.inline_editor = None
        self.edited_item = None
        self.layer_target = None
        self.drag_origin = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setup_touch()

        self.background = QColor("#172B43")
        self.background_image = ""
        self.background_style = None        # gradient, pattern and light spots (app.backgrounds)
        self._glass_cache = {}
        self.held_by_others = {}        # objects a friend editing along has in hand: {id: their name}
        self.entry_plan, self.entry_steps, self.entry_step = {}, [0], None
        self._background_source = None
        self._background_pixmap = QPixmap()
        self.items = []
        self.selected = -1
        self.dragging = False
        self.resizing = False
        self.resize_start = None
        self.resize_thickness = None
        self.active_handle = None
        self.handle_hover = False
        self.drag_offset = (0, 0)
        self.guides = []
        self.snap_distance = 8
        self.new_text = "Segoe UI", 36           # what a new text box is written in (Settings > Editing)
        self.hovered = -1
        self.empty_timers = {}
        self.snug_text = False
        self.fresh_text = None          # (box, how it was) of a new text while nothing is written in it
        self.selectionChanged.connect(self.sync_empty_timers)
        self.drag_frame = QTimer(self)
        self.drag_frame.setTimerType(Qt.PreciseTimer)
        self.drag_frame.setSingleShot(True)
        self.drag_frame.timeout.connect(self.paint_drag_frame)
        self.last_drag_frame = 0.
        self.transfer = None
        self.transfer_row = -1
        self.hover_slide = QTimer(self)
        self.hover_slide.setSingleShot(True)
        self.hover_slide.setInterval(350)
        self.hover_slide.timeout.connect(self.visit_drag_slide)
        self.pending_text_edit = None
        self.placing_text = False
        self.draw_tool = None
        self.pen_settings = {key: {"color": QColor(color), "thickness": size, "opacity": opacity}
                             for key,color,size,opacity in (("pen","#334155",3,100),("pencil","#3b3f46",3,100),
                                                           ("brush","#4338ca",8,100),("marker","#e5484d",10,100),
                                                           ("calligraphy","#1f2430",9,100),("signature","#1b2f5e",3,100),
                                                           ("highlighter","#ffe028",20,60),("text highlight","#ffe028",20,100),
                                                           ("eraser","#ffffff",14,100))}
        self.stroke_points = []
        self.live_ink = None             # the line being drawn, for the pens whose width changes
        self.ink_raw = []
        self.ink_steady = []
        self.ink_backdrop = None
        self.ink_done = 0
        self.erasing = False
        self.eraser_recorded = False
        self.clipboard_item = None
        self.copied_elsewhere = True
        QApplication.clipboard().dataChanged.connect(self.note_copy)
        self.has_room = lambda items: True      # may copies of these be put in? The editor sets it
        self.motion = None
        self.image_cache = PictureCache()
        self.trimmed = None
        self.undo_stack = []
        self.redo_stack = []

    @property
    def selected(self):
        return self._selected

    @selected.setter
    def selected(self,index):
        self._selected = index
        self.selection_group = []
        self.marquee_start = None
        self.marquee_rect = QRectF()
        self.group_drag = None
        self.group_resize = None
        self.gap_guides = []

    def layer_units(self):
        units = {}
        for i,item in enumerate(self.items):
            units.setdefault(item.get("group") or i,[]).append(i)
        return sorted(units.values(),key=lambda unit:unit[-1])

    def layer_members(self,index):
        group = self.items[index].get("group")
        return [i for i,item in enumerate(self.items) if item.get("group")==group] if group else [index]

    def members(self,index):
        if not 0<=index<len(self.items) or self.items[index].get("hidden"):
            return []
        group = self.items[index].get("group")
        return [i for i,item in enumerate(self.items) if item.get("group")==group and not item.get("hidden")] if group else [index]

    def set_selection(self,indices):
        indices = sorted(set(indices))
        self.selected = indices[-1] if indices else -1
        if len(indices)>1:
            self.selection_group = indices
        self.selectionChanged.emit(self.selected)
        self.update()

    def toggle_selection(self,index):
        self.finish_inline_edit()
        current = set(self.selection_group or ([self.selected] if self.selected>=0 else []))
        members = set(self.members(index))
        self.set_selection(current-members if members<=current else current|members)

    def diagram_parts(self):
        """Where the parts of the chosen ready-made diagram are, or [] when something else is chosen."""
        if not 0 <= self.selected < len(self.items) or not self.items[self.selected].get("diagram"):
            return []
        group = self.items[self.selected].get("group")
        parts = [i for i, item in enumerate(self.items) if item.get("group") == group] if group else []
        if not parts or any(i not in parts for i in self.selection_group) or not any(
                self.items[i].get("diagram", {}).get("line", -1) >= 0 for i in parts):
            return []
        return [i for i in parts if self.items[i].get("diagram")]

    def group_selection(self,ungroup=False):
        indices = self.selection_group or self.members(self.selected)
        if not indices or (not ungroup and len(indices)<2):
            return
        self.push_history()
        groups = {self.items[i].get("group") for i in indices} - {None}
        indices = sorted(set(indices) | {i for i,item in enumerate(self.items) if item.get("group") in groups})
        new_id = uuid.uuid4().hex
        for i,item in enumerate(self.items):
            if i in indices or item.get("group") in groups:
                if ungroup:
                    item.pop("group",None)
                else:
                    item["group"] = new_id
        if ungroup and groups:
            front = [i for i in range(len(self.items)) if i in indices or self.items[i].get("group") in groups]
            front_items = [self.items[i] for i in front]
            self.items = [obj for i,obj in enumerate(self.items) if i not in front] + front_items
            indices = range(len(self.items)-len(front),len(self.items))
        self.set_selection(indices)

    def lock_targets(self, index):
        """What Lock position acts on: the whole selection when `index` is part of it, else its layer."""
        chosen = self.selection_group if len(self.selection_group) > 1 and index in self.selection_group else [index]
        targets = set()
        for i in chosen:
            targets.update(self.layer_members(i))
        return sorted(targets)

    def toggle_item_lock(self, index):
        targets = self.lock_targets(index)
        self.set_locked(targets, not any(self.items[i].get("locked") for i in targets))

    def movable_targets(self, index):
        """What the switch "Can be moved in the show" acts on: the selection, or the object with its group."""
        from app.show_move import can_move
        if not 0 <= index < len(self.items):
            return []
        return [i for i in self.lock_targets(index) if can_move(self.items[i])]

    def set_movable(self, indices, on):
        if not indices:
            return
        self.push_history()
        for i in indices:
            if on:
                self.items[i]["movable"] = True
            else:
                self.items[i].pop("movable", None)
        self.previewChanged.emit()
        self.selectionChanged.emit(self.selected)

    def set_locked(self, indices, locked):
        """Lock or unlock these objects together, so a locked set can never be pulled apart."""
        indices = [i for i in indices if 0 <= i < len(self.items)]
        if not indices:
            return
        self.push_history()
        for i in indices:
            if not self.items[i].get("from_master"):
                self.items[i]["locked"] = locked
        if locked:
            self.release_selection()
        else:
            self.selectionChanged.emit(self.selected)
        self.update()
        if locked:
            self.layerLocked.emit(indices[0])

    def lock_all(self, locked):
        """Lock (or unlock) every object on the slide."""
        self.set_locked([i for i, item in enumerate(self.items) if bool(item.get("locked")) != locked], locked)

    def layer_locked(self,index):
        item = self.items[index]
        if item.get("from_master"):
            return True      # the slide master's objects are changed on the master only
        if self.held_by_others and any(self.items[i].get("uid") in self.held_by_others
                                       for i in self.layer_members(index)):
            return True
        if not item.get("group"):
            return bool(item.get("locked"))
        return any(self.items[i].get("locked") for i in self.layer_members(index))

    def selection_bounds(self):
        box = QRectF()
        for i in self.selection_group:
            box = box.united(seen_box(self.items[i]))
        return box

    def arrange(self,action):
        # One object (or one group) aligns to the slide; several align to each other.
        indices = self.selection_group if len(self.selection_group)>=2 else self.members(self.selected)
        if not indices:
            return
        if any(self.items[i].get("locked") for i in indices):
            return
        # Treat a persistent group as one unit when aligning it with another object.
        units = {}
        for i in indices:
            obj = self.items[i]
            units.setdefault(obj.get("group") or i,[]).append(obj)
        if action.startswith("space") and len(units)<3:
            return
        axis,size = ("x","w") if action in ("left","center x","right","space x") else ("y","h")
        spans = sorted(((min(o[axis] for o in unit),max(o[axis]+o[size] for o in unit),unit)
                        for unit in units.values()),key=lambda v:v[0])
        lo,hi = spans[0][0],max(v[1] for v in spans)
        if len(spans)==1:
            frame = self.inner_frame
            lo,hi = (frame.left(),frame.right()) if axis=="x" else (frame.top(),frame.bottom())
        gap = (hi-lo-sum(b-a for a,b,_ in spans))/max(1,len(spans)-1)
        cursor = lo
        self.push_history()
        for a,b,unit in spans:
            if action.startswith("space"):
                offset = cursor-a
                cursor += b-a+gap
            elif action in ("left","top"):
                offset = lo-a
            elif action in ("right","bottom"):
                offset = hi-b
            else:
                offset = (lo+hi-a-b)/2
            for obj in unit:
                obj[axis] += offset
                obj["_auto_base_x"] = obj["x"]
        self.update()

    def update_marquee(self,x,y):
        self.marquee_rect = QRectF(self.marquee_start,QPointF(x,y)).normalized()
        self.selection_group = []
        for index,item in enumerate(self.items):
            if item.get("hidden") or self.layer_locked(index):
                continue
            if item.get("type") in ("line","stroke","shape"):
                path = vector_path(item)
                if item["type"]!="shape":
                    stroker = QPainterPathStroker()
                    stroker.setWidth(item.get("thickness",3))
                    path = stroker.createStroke(path)
                hit = path.intersects(self.marquee_rect)
            else:
                hit = self.marquee_rect.intersects(QRectF(item["x"],item["y"],item["w"],item["h"]))
            if hit:
                self.selection_group.append(index)
        self.update()

    def update(self,*args):
        if getattr(self,"drag_frame",None) and (self.dragging or self.resizing or self.group_drag is not None or self.transfer):
            if not self.drag_frame.isActive():
                delay = max(0,round(1000*(1/120-(time.perf_counter()-self.last_drag_frame))))
                self.drag_frame.start(delay)
            return
        super().update(*args)
        if not self.stroke_points:
            # A line still being drawn is not on the slide yet: its small picture has nothing new.
            self.previewChanged.emit()

    def paint_drag_frame(self):
        self.last_drag_frame = time.perf_counter()
        super().update()

    def shape_caption(self,shape):
        # Each box fits inside the filled area of the corresponding silhouette.
        left,top,width,height = words_place(shape)
        own_ink = shape.get("text_color") if shape.get("text_on") == QColor(shape["color"]).name() else None      # until the shape is recoloured
        box = {**shape,"x":shape["x"]+left*shape["w"],"y":shape["y"]+top*shape["h"],
               "w":max(1,width*shape["w"]),"h":max(1,height*shape["h"]),
               "color":QColor(own_ink) if own_ink else self._auto_text_color(
                   self.glass_ground(shape) if shape.get("fill_style") == "glass" else shape["color"]),
               "alignment":shape.get("text_side","center"),"outline_width":0}       # the outline is the shape's, not the letters'
        low,high = 1,max(1,min(128,round(box["h"]*.58),round(shape.get("font",36))))
        if shape.get("text_box"):
            low = high = max(1,round(shape.get("font",36)))
        while low<high:
            middle = (low+high+1)//2
            box["font"] = middle
            if self.text_layout(box).boundingRect().height()<=box["h"]:
                low = middle
            else:
                high = middle-1
        box["font"] = low
        layout = self.text_layout(box)
        spare = box["h"]-layout.boundingRect().height()
        offset = {"top":0,"bottom":spare}.get(shape.get("text_anchor"),spare/2)
        if not shape.get("text_box"):
            offset = max(0,offset)
        box["y"] += offset
        box["h"] -= offset
        return box,layout

    def start_inline_edit(self, item, point, new=False):
        self.finish_inline_edit()
        if item.get("countdown"):
            # Its time is set in the panel, not typed on the slide.
            self.countdownRequested.emit(next((n for n, one in enumerate(self.items) if one is item), -1))
            return
        editor = InlineTextEdit(self)
        from app.spelling import attach
        attach(editor)
        self.inline_editor, self.edited_item = editor, item
        self.edit_began = item["x"], item["y"], item["w"], item["h"]
        editor.setAcceptRichText(False)
        editor.setFrameShape(QFrame.Shape.NoFrame)
        editor.document().setDocumentMargin(0)
        ink = self.shape_caption(item)[0]["color"] if item.get("type")=="shape" else item["color"]
        editor.setStyleSheet("QTextEdit { background: transparent; border: none; padding: 0; color: "
                             + ink.name() + "; }")
        editor.ensurePolished()
        editor.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor.setPlainText(item.get("text",""))
        editor._list_fresh = True
        self.position_inline_editor()
        show_scripts(editor, item)
        editor.setTextCursor(editor.cursorForPosition(editor.mapFrom(self, point)))
        recorded = new                               # putting a box there and writing in it is one step back
        def update_text():
            nonlocal recorded
            if self.edited_item is not item:
                return
            if not recorded:
                self.push_history()
                recorded = True
            text = editor.toPlainText()
            if item.get("runs"):
                item["runs"] = remap_runs(item.get("text", ""), text, item["runs"])
            item["text"] = text
            keep_scripts(editor, item)
            keep_looks(editor, item)
            from app.lists import editor_entries, has_lists, store
            listed = has_lists(item)
            store(item, editor_entries(editor))
            if not listed and has_lists(item) and item.get("type", "text") == "text" and item.get("alignment", "center") in ("auto", "center"):
                item["alignment"] = "left"               # as the list button does: marks stand under each other
                self.position_inline_editor()
                self.selectionChanged.emit(self.selected)
            if item.get("type")=="shape":
                self.position_inline_editor()
                self.update()
                return
            self.sync_empty_timers()
            if item.get("_grows") and not item.get("rotation"):
                self.widen_text(item)
                self.position_inline_editor()
            required = max(self.required_text_height(item), editor.document().size().height() * self.slide_h / max(1, self.height()))
            if max(50, math.ceil(required)) != item["h"]:
                item["h"] = max(50, math.ceil(required))
                editor.resize(editor.width(), math.ceil(item["h"] * self.height() / self.slide_h))
            if item.get("_grows") and not item.get("rotation") and item["y"] + item["h"] > self.slide_h:
                item["y"] = max(0, self.slide_h - item["h"])        # what is written stays in sight at the foot of the slide
                self.position_inline_editor()
            editor.verticalScrollBar().setValue(0)
            self.update()
        editor.textChanged.connect(update_text)
        editor.currentCharFormatChanged.connect(lambda _form: self.scriptChanged.emit(self.script_here()))
        editor.selectionChanged.connect(self.looksChanged)
        self.scriptChanged.emit(self.script_here())
        editor.show()
        editor.setFocus()
        self.update()

    def unbroken_width(self, item):
        """The width in which no line of it is broken, the marks of a list counted in."""
        from app.lists import has_lists, indents, paragraphs
        room = self.required_text_width(item)
        if has_lists(item):
            room += max((indents(item, value)[0] if value else 0) for value in paragraphs(item))
        return room

    def widen_text(self, item):
        """A box that was put down with a click is as wide as its longest line, up to the edge of the slide."""
        room = max(item["_grows"], self.slide_w - item["x"] - 20)
        wanted, least = self.unbroken_width(item), .45 * self.slide_w
        if room < min(wanted, least):                    # put down by the right edge: it goes to the left for more room
            room = min(wanted, least)
            item["x"] = max(0, self.slide_w - 20 - room)
        item["w"] = max(item["_grows"], min(room, wanted))
        item["_auto_base_w"], item["_auto_base_x"] = item["w"], item["x"]

    def settle_turned_text(self, item):
        """A turned box that became taller while it was written in keeps its first line where it was."""
        angle, began = float(item.get("rotation", 0) or 0), self.edit_began
        now = item["x"], item["y"], item["w"], item["h"]
        if not angle or now[2:] == began[2:] or now[:2] != began[:2]:
            return

        def corner(x, y, w, h):
            middle = QPointF(x + w / 2, y + h / 2)
            return QTransform().translate(middle.x(), middle.y()).rotate(angle).translate(-middle.x(), -middle.y()).map(QPointF(x, y))
        shift = corner(*began) - corner(*now)
        item["x"], item["y"] = item["x"] + shift.x(), item["y"] + shift.y()

    def tight_text_height(self, item):
        """How low the last line reaches: a box is never made shorter than its words."""
        return min(self.required_text_height(item), self.text_layout(item).boundingRect().bottom() + 2)

    def position_inline_editor(self):
        editor, item = self.inline_editor, self.edited_item
        if editor is None:
            return
        if item.get("type")=="shape":
            item,_ = self.shape_caption(item)
        scale_x, scale = self.width() / self.slide_w, self.height() / self.slide_h
        editor.setGeometry(round(item["x"] * scale_x), round(item["y"] * scale),
                           max(1, round(item["w"] * scale_x)), max(1, round(item["h"] * scale)))
        font = qfont(item.get("font_family"))
        font.setPixelSize(max(1, round(item["font"] * scale)))
        font.setStretch(max(1, round(100 * scale_x / scale)))
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        # Letters come in whole pixel sizes only. Spaced by what the rounding took or gave, every line is as long
        # as it is drawn on the slide, so words do not move or wrap elsewhere when the writing ends.
        exact = item["font"] * scale
        if item.get("letter_spacing"):
            loose = (exact / font.pixelSize() - 1) * QFontMetricsF(font).averageCharWidth()
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, item["letter_spacing"] * scale_x + loose)
        else:
            font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100 * exact / font.pixelSize())
        from PySide6.QtGui import QTextCursor, QTextCharFormat, QTextBlockFormat
        ink = QColor(item["color"])
        ink.setAlphaF(item.get("opacity", 100) / 100.0)
        look = (font.toString(), font.letterSpacing(), ink.name(QColor.NameFormat.HexArgb), item.get("outline_width"), item.get("outline_color"),
                resolved_text_alignment(item), scale_x, item["font"], item.get("line_spacing"), item.get("para_spacing"),
                [style for _start, _end, style in item.get("runs") or []])
        if getattr(editor, "shown_look", None) == look and editor.toPlainText():
            return                                   # only its place is new: the steps back in the typing stay whole
        editor.shown_look = look
        blocked = editor.blockSignals(True)
        cursor = editor.textCursor()
        editor.document().setDefaultFont(font)
        fmt = QTextCharFormat()
        fmt.setFont(font)
        fmt.setForeground(ink)
        fmt.setTextOutline(glyph_outline(item,scale,ink.alphaF()))
        all_text = QTextCursor(editor.document())
        all_text.select(QTextCursor.SelectionType.Document)
        all_text.mergeCharFormat(fmt)
        editor.base_look = look_of(fmt)
        show_looks(editor, self.edited_item)
        block = QTextBlockFormat()
        block.setAlignment({"left": Qt.AlignmentFlag.AlignLeft, "right": Qt.AlignmentFlag.AlignRight, "justify": Qt.AlignmentFlag.AlignJustify}
                           .get(resolved_text_alignment(item), Qt.AlignmentFlag.AlignHCenter))
        drawn = qfont(item.get("font_family"))
        drawn.setPixelSize(max(1, round(item["font"])))
        drawn.setWeight(font.weight())
        line_height = QFontMetricsF(drawn).height() * scale
        block.setLineHeight(max(line_height * 0.55, line_height + item.get("line_spacing", 0) * scale),
                            QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        block.setTopMargin(item.get("para_spacing", 0) * scale)
        all_text.mergeBlockFormat(block)
        if item.get("para_spacing"):
            first, flush = QTextCursor(editor.document()), QTextBlockFormat()
            flush.setTopMargin(0)
            first.mergeBlockFormat(flush)
        # List paragraphs: their indent at this zoom, their marks painted by the editor.
        from app.lists import apply_to_editor
        apply_to_editor(editor, self.edited_item if self.edited_item.get("type") != "shape" else item, scale_x)
        editor.setTextCursor(cursor)
        if not editor.toPlainText():
            editor.setCurrentCharFormat(fmt)
        editor.blockSignals(blocked)

    def sync_empty_timers(self,*_):
        selected = set(self.selection_group)
        selected.add(self.selected)
        waiting = {id(item):item for index,item in enumerate(self.items)
                   if index not in selected and item.get("type","text")=="text"
                   and not item.get("text","").strip()}
        for key in self.empty_timers.keys()-waiting.keys():
            timer = self.empty_timers.pop(key)
            timer.stop()
            timer.deleteLater()
        for key in waiting.keys()-self.empty_timers.keys():
            item = waiting[key]
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setTimerType(Qt.TimerType.PreciseTimer)
            timer.timeout.connect(lambda obj=item,clock=timer:self.remove_empty_text(obj,clock))
            self.empty_timers[key] = timer
            timer.start(3000)

    def saved_items(self):
        # A pending blank editor has no content to restore in a different tab or project.
        saved = [item for item in self.items if id(item) not in self.empty_timers]
        if not (self.dragging or self.resizing or self.orbit) and any(item.get("model") for item in saved):
            from app.models import settle
            for item in saved:
                if item.get("model"):
                    settle(item)            # the picture kept beside a 3D model shows how it is seen now
        if not (self.dragging or self.resizing):
            self.settle_cameras(saved)
        return saved

    def saved_selection(self):
        if not 0 <= self.selected < len(self.items):
            return -1
        selected = self.items[self.selected]
        return next((i for i,item in enumerate(self.saved_items()) if item is selected), -1)

    def remove_empty_text(self, item, marker):
        if self.empty_timers.get(id(item)) is not marker:
            return
        self.empty_timers.pop(id(item), None)
        marker.deleteLater()
        index = next((i for i, obj in enumerate(self.items) if obj is item), -1)
        if index < 0 or index==self.selected or index in self.selection_group or item["text"].strip():
            return
        if self.edited_item is item:
            self.finish_inline_edit()
        self.selection_group = []
        self.group_drag = None
        self.items.pop(index)
        if self.selected == index:
            self.selected = -1
        elif self.selected > index:
            self.selected -= 1
        self.hovered = -1
        self.update()
        self.selectionChanged.emit(self.selected)

    def release_selection(self):
        self.forget_area()
        self.pending_text_edit = None
        self.placing_text = False
        self.draw_tool = None
        self.stroke_points.clear()
        self.ink_backdrop = None
        self.erasing = False
        was_editing = self.inline_editor is not None
        self.selected = self.hovered = -1
        self.layer_target = self.active_handle = self.resize_start = self.drag_origin = None
        self.dragging = self.resizing = self.handle_hover = False
        self.group_turn = None
        self.guides.clear()
        self.unsetCursor()
        self.finish_inline_edit()
        if not was_editing:
            self.selectionChanged.emit(-1)
        self.setFocus()
        self.update()

    def finish_inline_edit(self):
        self.finish_table_edit()
        self.finish_code_edit()
        editor = self.inline_editor
        if editor is None:
            return
        self.settle_turned_text(self.edited_item)
        self.inline_editor = self.edited_item = None
        editor.hide()
        editor.deleteLater()
        self.update()
        self.scriptChanged.emit("")
        self.selectionChanged.emit(self.selected)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_inline_editor()
        self.place_table_editor()
        if self.code_writing() is not None:
            self.code_editor.place(self.width() / self.slide_w)

    # ----- tables --------------------------------------------------------------------------------
    @property
    def table_editing(self):
        editor = getattr(self, "table_editor", None)
        return editor.cell if editor is not None and editor.isVisible() and editor.cell else None

    def chosen_table_cell(self, index=None):
        """(row, col) of the cell last clicked or typed in, if it is in the table at `index`."""
        index = self.selected if index is None else index
        chosen = getattr(self, "table_cell", None)
        if chosen and 0 <= index < len(self.items) and chosen[0] is self.items[index]:
            item = self.items[index]
            if chosen[1] < item.get("rows", 0) and chosen[2] < item.get("cols", 0):
                return chosen[1], chosen[2]
        return None

    def chosen_table_range(self, index=None):
        """(r0, c0, r1, c1) of the chosen cells: the clicked cell to the Shift+clicked one, widened
        so no merged area is cut; None when the whole table is chosen."""
        index = self.selected if index is None else index
        cell = self.chosen_table_cell(index)
        if cell is None:
            return None
        from app.table_items import cell_rect, expand_range, merge_of
        item = self.items[index]
        end = getattr(self, "table_cell_end", None)
        if not end or end[0] is not item or end[1] >= item["rows"] or end[2] >= item["cols"]:
            end = (item, *cell)
        merge = merge_of(item, *cell)
        r1, c1 = end[1], end[2]
        if (r1, c1) == cell and merge:
            r1, c1 = merge[0] + merge[2] - 1, merge[1] + merge[3] - 1
        return expand_range(item, cell[0], cell[1], r1, c1)

    def chosen_table_cells(self, index=None):
        """Every drawn cell of the chosen range (None when the whole table is chosen)."""
        index = self.selected if index is None else index
        chosen = self.chosen_table_range(index)
        if chosen is None:
            return None
        from app.table_items import visible_cells
        r0, c0, r1, c1 = chosen
        return [(r, c) for r, c in visible_cells(self.items[index]) if r0 <= r <= r1 and c0 <= c <= c1]

    def change_table(self, index, change, history=True):
        """Changes a table as one undo step; `change(item)` gets a fresh copy (history keeps the old).
        Rows then grow where their text no longer fits."""
        if not 0 <= index < len(self.items) or self.items[index].get("type") != "table":
            return False
        self.finish_table_edit()
        from app.table_items import fit_rows, normalize, origin
        item = self.items[index]
        cell = self.chosen_table_cell(index)
        end = getattr(self, "table_cell_end", None)
        fresh = self.table_copy(item)
        if history:
            self.push_history()
        if change(fresh) is False:
            if history:
                self.undo_stack.pop()
            return False
        normalize(fresh)
        fit_rows(fresh)
        self.items[index] = fresh
        if cell is not None:
            row, col = min(cell[0], fresh["rows"] - 1), min(cell[1], fresh["cols"] - 1)
            self.table_cell = (fresh, *origin(fresh, row, col))
            if end and end[0] is item:
                self.table_cell_end = (fresh, min(end[1], fresh["rows"] - 1), min(end[2], fresh["cols"] - 1))
        self.update()
        self.previewChanged.emit()
        self.selectionChanged.emit(self.selected)
        return True

    @staticmethod
    def table_copy(item):
        from app.table_items import normalize
        fresh = {**deepcopy({k: v for k, v in item.items() if k != "color"}),
                 "color": QColor(item.get("color", QColor("#1f2328")))}
        return normalize(fresh)

    def add_table(self, rows, cols):
        from app.table_items import new_table
        width = min(self.slide_w * .8, 120 * cols)
        height = min(self.slide_h * .8, 40 * rows)
        self.push_history()
        item = new_table(rows, cols, (self.slide_w - width) / 2, (self.slide_h - height) / 2, width, height)
        self.items.append(item)
        self.draw_tool = None
        self.set_selection([len(self.items) - 1])
        self.previewChanged.emit()
        return item

    def start_table_edit(self, index, row, col):
        from app.table_items import cell_list, origin
        from app.widgets.table_editor import TableCellEditor
        self.finish_table_edit()
        item = self.items[index]
        row, col = origin(item, row, col)
        if getattr(self, "table_editor", None) is None:
            self.table_editor = TableCellEditor(self)
            self.table_editor.moved.connect(self.move_table_edit)
            self.table_editor.finished.connect(self.finish_table_edit)
            self.table_editor.textChanged.connect(self.place_table_editor)
            self.table_editor.cellsPasted.connect(self.tablePasted)
        editor = self.table_editor
        editor.cell = (item, row, col)
        self.table_cell = (item, row, col)
        self.table_cell_end = None
        editor.closing = True
        self.table_lines = None
        editor.kinds = ""
        editor.setPlainText(item["cells"][row][col])
        editor.kinds = cell_list(item, row, col)
        editor.closing = False
        self.place_table_editor()
        editor.show()
        editor.setFocus()
        cursor = editor.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        editor.setTextCursor(cursor)
        self.update()

    def place_table_editor(self):
        editor = getattr(self, "table_editor", None)
        if editor is None or not editor.cell:
            return
        from app.table_items import PADDING, cell_align, cell_fill, cell_font, cell_rect, list_indent, text_color, text_height
        item, row, col = editor.cell
        scale = self.width() / self.slide_w if self.slide_w else 1
        box = cell_rect(item, row, col)
        # The box grows downwards while the text is longer than the cell; the row follows when typing ends.
        height = max(box.height(), text_height(item, row, editor.toPlainText(), box.width(), editor.kinds))
        editor.setGeometry(round(box.x() * scale) + 1, round(box.y() * scale) + 1,
                           max(8, round(box.width() * scale) - 1), max(8, round(height * scale) - 1))
        editor.setFont(cell_font(item, row, float(item.get("font", 14)) * scale))
        editor.document().setDocumentMargin(max(1, PADDING * scale - 2))
        editor.show_marks(list_indent(item, editor.kinds) * scale if set(editor.kinds) - {"-"} else 0)
        option = editor.document().defaultTextOption()
        side = {"center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight}.get(cell_align(item, row, col), Qt.AlignmentFlag.AlignLeft)
        if option.alignment() != side:
            option.setAlignment(side)
            editor.document().setDefaultTextOption(option)
        editor.setStyleSheet(f"QPlainTextEdit {{ background: {cell_fill(item, row, col).name()};"
                             f" color: {text_color(item, row, col).name()}; border: 2px solid #ea3d14; }}")

    def finish_table_edit(self):
        editor = getattr(self, "table_editor", None)
        if editor is None or not editor.cell or editor.closing:
            return
        editor.closing = True
        item, row, col = editor.cell
        text, kinds, lines = editor.toPlainText(), editor.kinds, editor.chosen_lines()
        editor.cell = None
        editor.hide()
        editor.closing = False
        index = next((n for n, other in enumerate(self.items) if other is item), -1)
        if index >= 0 and row < item.get("rows", 0) and col < item.get("cols", 0):
            from app.table_items import cell_list, set_cell_list
            if item["cells"][row][col] != text or cell_list(item, row, col) != kinds:
                def write(fresh):
                    fresh["cells"][row][col] = text
                    set_cell_list(fresh, row, col, kinds)
                self.change_table(index, write)
            self.table_lines = (row, col, *lines) if lines else None     # a list button pressed next is for these lines
        self.update()
        self.setFocus()

    def move_table_edit(self, step):
        from app.table_items import covered
        editor = self.table_editor
        if not editor.cell:
            return
        item, row, col = editor.cell
        position = row * item["cols"] + col
        self.finish_table_edit()
        index = self.selected
        if not 0 <= index < len(self.items) or self.items[index].get("type") != "table":
            return
        item = self.items[index]
        # The next cell that is drawn: the cells under a merged area are skipped.
        position += step
        while 0 <= position < item["rows"] * item["cols"] and covered(item, *divmod(position, item["cols"])):
            position += step
        if position >= item["rows"] * item["cols"]:
            # Tab in the last cell adds a row, as in other editors.
            from app.table_items import add_row
            if not self.change_table(index, lambda fresh: add_row(fresh)):
                return
            item = self.items[index]
            position = (item["rows"] - 1) * item["cols"]
        position = max(0, position)
        self.start_table_edit(index, *divmod(position, item["cols"]))

    def paint_table_cell_mark(self, painter):
        """A violet frame round the chosen cells of the selected table."""
        chosen = self.chosen_table_range()
        if chosen is None or self.table_editing:
            return
        from app.table_items import range_rect
        painter.save()
        unit = self.handle_unit()
        pen = QPen(QColor("#f67b5c"), 3 * unit)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Inside the cells, so the table's own grid lines do not cover half of it.
        painter.drawRect(range_rect(self.items[self.selected], *chosen).adjusted(1.5 * unit, 1.5 * unit, -1.5 * unit, -1.5 * unit))
        painter.restore()

    def table_boundary(self, x, y):
        """The column or row line of the selected table under the pointer, as ("col"|"row", i)."""
        if self.selection_group or not 0 <= self.selected < len(self.items):
            return None
        item = self.items[self.selected]
        if item.get("type") != "table" or self.layer_locked(self.selected) or item_turn(item) is not None:
            return None
        from app.table_items import boundary_at, normalize
        return boundary_at(normalize(item), x, y, 4 * self.handle_unit())

    def start_table_line_drag(self, boundary):
        """Starts dragging a line between columns or rows: one undo step for the whole drag."""
        self.finish_table_edit()
        item = self.items[self.selected]
        fresh = self.table_copy(item)
        self.push_history()
        self.items[self.selected] = fresh
        for name in ("table_cell", "table_cell_end"):
            chosen = getattr(self, name, None)
            if chosen and chosen[0] is item:
                setattr(self, name, (fresh, *chosen[1:]))
        self.table_line_drag = boundary
        self.setCursor(Qt.CursorShape.SplitHCursor if boundary[0] == "col" else Qt.CursorShape.SplitVCursor)

    def finish_table_line_drag(self):
        from app.table_items import fit_rows
        self.table_line_drag = None
        if 0 <= self.selected < len(self.items):
            fit_rows(self.items[self.selected])
        self.update()
        self.previewChanged.emit()
        self.selectionChanged.emit(self.selected)

    def _snapshot(self):
        return {
            "items": [{**item, "color": QColor(item.get("color", QColor("#FFFFFF")))} for item in self.items],
            "selected": self.selected,
            "background": QColor(self.background),
            "background_image": self.background_image,
            "background_style": deepcopy(self.background_style),
        }

    def push_history(self):
        self.undo_stack.append(self._snapshot())
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _restore_history_snapshot(self, snapshot):
        held = self.selected if any(self.layer_held(i) for i in self.selection_group or [self.selected]) else -1
        self.items = [{**item, "color": QColor(item.get("color", QColor("#FFFFFF")))} for item in snapshot["items"]]
        self.selected = snapshot["selected"] if 0 <= snapshot["selected"] < len(self.items) else -1
        if self.selected>=0 and self.items[self.selected].get("group"):
            self.selection_group = self.members(self.selected)
        # Chosen in the Layers list before the step back, it still is: the objects themselves are new ones.
        self.layer_target = self.items[held] if 0 <= held == self.selected else None
        self.background = QColor(snapshot["background"])
        self.background_image = snapshot.get("background_image","")
        self.background_style = deepcopy(snapshot.get("background_style"))
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)

    def undo(self):
        self.finish_inline_edit()                    # what is being written in would no longer be on the slide
        if not self.undo_stack:
            return
        self.redo_stack.append(self._snapshot())
        self._restore_history_snapshot(self.undo_stack.pop())

    def redo(self):
        self.finish_inline_edit()
        if not self.redo_stack:
            return
        self.undo_stack.append(self._snapshot())
        self._restore_history_snapshot(self.redo_stack.pop())

    def keep_words_readable(self, background, before=None, start=0):
        """Black words turn white when the slide becomes dark, and back. A colour somebody chose stays, and so do words
        that stand on something else than the slide."""
        plain = {"#000000": "#ffffff", "#1f2328": "#ffffff", "#ffffff": "#000000"}
        was, wanted = self._auto_text_color(before).name(), self._auto_text_color(background).name()
        if was == wanted:
            return
        for index, item in enumerate(self.items):
            if index < start:
                continue
            words, chart = item.get("type", "text") in ("text", "poll"), item.get("type") == "chart"
            if not words and not chart and item.get("shape") != "formula" or item.get("fill"):
                continue
            colour = QColor(item.get("color", "#000000"))
            if chart and (colour.lightnessF() < .5) != (wanted == "#ffffff") or not chart and plain.get(colour.name()) != wanted:
                continue
            middle = QPointF(item["x"] + item["w"] / 2, item["y"] + item["h"] / 2)
            if any(QRectF(below["x"], below["y"], below["w"], below["h"]).contains(middle) for below in self.items[:index]
                   if below.get("type", "text") not in ("text", "stroke", "line") and below.get("shape") != "formula"
                   and not below.get("hidden")):
                continue
            ink = QColor({"#ffffff": "#d5dae2", "#000000": "#4a515b"}[wanted] if chart else wanted)
            ink.setAlphaF(colour.alphaF())
            item["color"] = ink
        self.position_inline_editor()

    def ground_of(self, item):
        from app.word_cloud import ground_under
        return ground_under(item, self.items, self.background)

    def _auto_text_color(self, background=None):
        """Choose black or white for the strongest contrast with the slide background."""
        color = QColor(self.background if background is None else background)
        channels = [color.redF(), color.greenF(), color.blueF()]
        linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
        luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
        white_contrast = 1.05 / (luminance + 0.05)
        black_contrast = (luminance + 0.05) / 0.05
        return QColor("#000000" if black_contrast >= white_contrast else "#FFFFFF")
    def text_item(self, text, x, y, width, height, font_size, alignment="center"):
        return {
            "type": "text",
            "text": text,
            "x": x,
            "y": y,
            "w": max(12, int(width)),
            "h": max(8, int(height)),
            "font": font_size,
            "color": self._auto_text_color(),
            "font_family": "Segoe UI",
            "bold": False,
            "italic": False,
            "alignment": alignment,
            "underline": False,
            "strikeout": False,
            "opacity": 100,
            "letter_spacing": 0.0,
            "line_spacing": 0.0
        }

    def add_text(self, text, x, y, width, height, font_size):
        if not text.strip():
            return
        self.push_history()
        item = self.text_item(text, x, y, width, height, font_size)
        self.items.append(item)

        # Keep the requested width and grow only when wrapped text needs it.
        item["h"] = max(
            item["h"],
            self.required_text_height(item)
        )

        self.selected = len(self.items) - 1
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)

    def add_icon(self, name, filled, color, weight=100, x=None, y=None):
        """An icon about a place, or in the middle of the slide."""
        from app.icon_library import size_for
        self.push_history()
        width, height = size_for(name, filled)
        x = self.slide_w / 2 if x is None else x
        y = self.slide_h / 2 if y is None else y
        self.items.append({
            "type": "shape", "shape": "icon", "icon": name, "icon_style": "filled" if filled else "outline",
            "icon_weight": int(weight), "role": "accent", "x": x - width / 2, "y": y - height / 2, "w": width, "h": height,
            "font": 36, "color": QColor(color), "opacity": 100,
        })
        self.selected = len(self.items) - 1
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)

    def add_shape(self, shape_name, x=None, y=None, width=220, height=124):
        if shape_name not in SHAPES and shape_name not in LINES:
            return
        self.push_history()
        if shape_name in SQUARE_SHAPES:
            width = height
        elif shape_name in ("moon", "lightning"):
            width = round(height * (.55 if shape_name == "moon" else .7))
        elif shape_name == "star":
            width = round(height * STAR_SHAPE)
        elif shape_name in ASPECT:
            height = min(height, width / ASPECT[shape_name])
            width = round(height * ASPECT[shape_name])
        if shape_name in LINES:
            height = 70
        # In the middle, unless a place was given.
        x = (self.slide_w - width) / 2 if x is None else x
        y = (self.slide_h - height) / 2 if y is None else y
        item = {
            "type": "line" if shape_name in LINES else "shape",
            "thickness": 4, "dash": "Solid",
            "shape": shape_name,
            "x": int(x), "y": int(y),
            "w": int(width), "h": int(height), "font": 36,
            "color": QColor("#9A9EA6"),
            "opacity": 100,
        }
        self.items.append(item)
        self.selected = len(self.items) - 1
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)

    def add_image(self, image_path):
        """Put a picture or video on the slide. False when it cannot be added; image_refused then says
        whether that was because it is too large (and the person was already told)."""
        video = Path(image_path).suffix.lower() in VIDEO_SUFFIXES
        self.image_refused = False
        if not video:
            from app.limits import image_problem
            problem = image_problem(image_path)
            if problem:
                self.image_refused = True
                QMessageBox.warning(self.window(), msg("Add image"), problem)
                return False
        pixmap = QPixmap(480,270) if video else QPixmap(str(image_path))
        if video:
            pixmap.fill(QColor("#232628"))
        if pixmap.isNull():
            return False
        self.push_history()
        scale = min(360 / pixmap.width(), 250 / pixmap.height(), 1.0)
        width = max(40, int(round(pixmap.width() * scale)))
        height = max(40, int(round(pixmap.height() * scale)))
        item = {
            "type": "image",
            "path": str(Path(image_path)),
            "x": int((self.slide_w - width) / 2),
            "y": int((self.slide_h - height) / 2),
            "w": width, "h": height, "font": 36,
            "color": QColor("#FFFFFF"),
            "opacity": 100,
        }
        if video:
            item["fit_video"] = True
        self.image_cache[str(Path(image_path))] = pixmap
        self.items.append(item)
        self.selected = len(self.items) - 1
        self.guides = []
        self.update()
        self.selectionChanged.emit(self.selected)
        return True

    def move_layer(self, index, step):
        if not 0 <= index < len(self.items):
            return index
        units = self.layer_units()
        source = next(i for i,unit in enumerate(units) if index in unit)
        target = max(0,min(len(units)-1,source+step))
        if target == source:
            return index
        self.push_history()
        moved = units.pop(source)
        units.insert(target,moved)
        order = [i for unit in units for i in unit]
        self.items = [self.items[i] for i in order]
        self.set_selection([order.index(i) for i in moved])
        return self.selected

    def delete_selected(self, record_history=True):
        if 0 <= self.selected < len(self.items):
            if record_history:
                self.push_history()
            for index in sorted(self.selection_group or [self.selected],reverse=True):
                self.items.pop(index)
            self.selected = -1
            self.guides = []
            self.update()
            self.selectionChanged.emit(-1)

    def copy_selected(self):
        if 0 <= self.selected < len(self.items):
            indices = self.selection_group or self.layer_members(self.selected)
            self.clipboard_item = deepcopy([self.items[i] for i in indices])
            self.clipboard_ground = QColor(self.background)
            self.copied_elsewhere = False

    def cut_selected(self):
        self.copy_selected()
        self.delete_selected()

    def select_all(self):
        if self.items:
            self.finish_inline_edit()
            self.set_selection(list(range(len(self.items))))
            self.selectionChanged.emit(self.selected)

    def type_into_selected(self, event):
        """Letters typed while a text or shape is chosen go into it, at its end."""
        words = event.text()
        if (not words.strip() or not words.isprintable() or self.draw_tool or self.selection_group or not 0 <= self.selected < len(self.items)
                or event.modifiers() & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)
                and not event.modifiers() & Qt.KeyboardModifier.ControlModifier or self.layer_locked(self.selected)):
            return False
        item = self.items[self.selected]
        cell = self.chosen_table_cell() if item.get("type") == "table" else None
        if cell is not None and getattr(self, "table_cell_end", None) is None:
            self.start_table_edit(self.selected, *cell)
            self.table_editor.moveCursor(QTextCursor.MoveOperation.End)
            self.table_editor.insertPlainText(words)
            return True
        if item.get("type", "text") not in ("text", "shape") or item.get("shape") in ("icon", "formula") or item.get("countdown") or item.get("group"):
            return False
        self.start_inline_edit(item, QPoint(round((item["x"] + item["w"] / 2) * self.width() / self.slide_w),
                                            round((item["y"] + item["h"] / 2) * self.height() / self.slide_h)))
        if self.inline_editor is None:
            return False
        self.inline_editor.moveCursor(QTextCursor.MoveOperation.End)
        self.inline_editor.insertPlainText(words)
        return True

    def paste_items(self,source,x,y):
        if not source or not self.has_room(source):
            return
        self.push_history()
        copies = deepcopy(source)
        groups, taken, names = {}, {item.get("uid") for item in self.items}, {}
        left = min(item["x"] for item in copies)
        top = min(item["y"] for item in copies)
        start = len(self.items)
        for item in copies:
            item["x"] += x-left
            item["y"] += y-top
            item.pop("_auto_base_x",None)
            item.pop("layout_slot",None)
            item.pop("morph_id",None)                   # the pair stays with the one it was made for
            if item.get("group"):
                item["group"] = groups.setdefault(item["group"],uuid.uuid4().hex)
            if item.get("type") == "poll" or item.get("type") == "cloud" and item.get("poll_id"):
                item["poll_id"] = uuid.uuid4().hex      # a copy takes votes of its own
            if item.get("uid") and item["uid"] in taken:        # clicks and comments are for the first one
                names[item["uid"]] = uuid.uuid4().hex[:16]
                item["uid"] = names[item["uid"]]
        from app.entrances import renamed_triggers
        renamed_triggers(copies, names)
        self.items.extend(copies)
        self.set_selection(range(start,len(self.items)))

    def copied_table(self):
        """Cells copied in Excel or another table program since something was copied here, or None."""
        from app.table_data import from_clipboard
        mime = QApplication.clipboard().mimeData()
        return from_clipboard(mime) if mime is not None and self.copied_elsewhere else None

    def note_copy(self):
        """The computer's clipboard changed: what was copied there is newer than the object copied here."""
        self.copied_elsewhere = True

    def can_paste(self):
        from app.table_data import looks_copied
        mime = QApplication.clipboard().mimeData()
        return self.clipboard_item is not None or self.copied_elsewhere and mime is not None and (
            looks_copied(mime) or mime.hasImage() or mime.hasText() and bool(mime.text().strip())
            or any(url.isLocalFile() for url in mime.urls()))

    def paste_at(self, x, y):
        sheet = self.copied_table()
        if sheet is not None:
            self.tablePasted.emit(sheet)
        elif not (self.copied_elsewhere and self.paste_foreign(QApplication.clipboard().mimeData(), x, y)):
            start = len(self.items)
            self.paste_items(self.clipboard_item, x, y)
            self.keep_words_readable(self.background, getattr(self, "clipboard_ground", self.background), start)

    def paste_foreign(self, mime, x, y):
        """Words, a picture or files that were copied in another program. False when there is nothing of these."""
        if mime is None:
            return False
        files = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
        if files:
            self.mediaDropped.emit(files, QPoint(round((x + 180) * self.width() / self.slide_w), round((y + 120) * self.height() / self.slide_h)))
            return True
        words = mime.text().replace("\r\n", "\n").replace("\x00", "").strip("\n") if mime.hasText() else ""
        if words.strip():
            from app.video_links import read
            if read(words):
                self.linkPasted.emit(words.strip())
            elif self.chosen_table_cell() is not None:
                from app.table_data import Sheet
                self.tablePasted.emit(Sheet("", [[words]]))
            else:
                self.paste_words(words[:20000], x, y)
            return True
        return mime.hasImage() and self.paste_picture(mime.imageData())

    def paste_words(self, words, x, y):
        """A text box that holds all of it: wider for more words, and smaller letters when they would not fit."""
        long = len(words) > 40 or "\n" in words
        width = round(self.slide_w * .7) if long else 320
        size = 28
        while size > 12 and self.required_text_height(self.text_item(words, 0, 0, width, 40, size)) > self.slide_h * .8:
            size -= 2
        high = self.required_text_height(self.text_item(words, 0, 0, width, 40, size))
        self.add_text(words, max(0, min(x, self.slide_w - width)), max(0, min(y, self.slide_h - high)), width, 40, size)

    def paste_picture(self, image):
        """A picture without a file, such as a piece cut out of the screen: it gets one."""
        import hashlib
        from app import core
        image = image.toImage() if isinstance(image, QPixmap) else image
        if not isinstance(image, QImage) or image.isNull():
            return False
        data = QBuffer()
        data.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(data, "PNG"):
            return False
        path = core.MEDIA_DIR.parent / "pasted" / (hashlib.sha256(bytes(data.data())).hexdigest()[:24] + ".png")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bytes(data.data()))
        except OSError:
            return False
        return self.add_image(str(path)) or self.image_refused

    def paste_clipboard(self):
        x, y = 320, 200
        if self.clipboard_item and not self.copied_elsewhere:       # on another slide the same place; beside it where that is taken
            x, y = min(item["x"] for item in self.clipboard_item), min(item["y"] for item in self.clipboard_item)
            x, y = max(0, min(x, self.slide_w - 60)), max(0, min(y, self.slide_h - 60))
            taken = {(round(item["x"]), round(item["y"])) for item in self.items}
            while (round(x), round(y)) in taken:
                x, y = x + 18, y + 18
        self.paste_at(x, y)

    def duplicate_selected(self):
        if self.selected >= 0:
            source = [self.items[i] for i in self.selection_group or self.layer_members(self.selected)]
            self.paste_items(source,min(o["x"] for o in source)+18,min(o["y"] for o in source)+18)

    def dragEnterEvent(self, event):
        # Pictures, videos and music dragged in from Explorer land where they are dropped.
        if (event.mimeData().hasFormat(ICON_MIME) or event.mimeData().hasFormat(PHOTO_MIME)
                or event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls())):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasFormat(ICON_MIME) or event.mimeData().hasFormat(PHOTO_MIME):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if event.mimeData().hasFormat(ICON_MIME):
            self.iconDropped.emit(bytes(event.mimeData().data(ICON_MIME)).decode("utf-8", "replace"), event.position().toPoint())
            event.acceptProposedAction()
            return
        number = bytes(event.mimeData().data(PHOTO_MIME))
        if number.isdigit():
            self.photoDropped.emit(int(number), event.position().toPoint())
            event.acceptProposedAction()
            return
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.mediaDropped.emit(paths, event.position().toPoint())
            event.acceptProposedAction()

    def scene_position(self, position):
        return (
            position.x() * self.slide_w / self.width(),
            position.y() * self.slide_h / self.height()
        )

    def snap_axis(self, position, size, other_positions):
        anchors = [
            (0, "start"),
            (size / 2, "center"),
            (size, "end")
        ]

        best_distance = self.snap_distance + 1
        best_position = position
        best_guide = None

        for target in other_positions:
            for offset, anchor_name in anchors:
                candidate = target - offset
                distance = abs(candidate - position)

                if distance <= self.snap_distance and distance < best_distance:
                    best_distance = distance
                    best_position = candidate
                    best_guide = target

        return best_position, best_guide

    def near_inner_guide(self):
        if not (self.dragging or self.resizing or self.group_drag is not None or self.group_resize is not None):
            return False
        indices = self.selection_group or [self.selected]
        rect = QRectF()
        for index in indices:
            if 0<=index<len(self.items):
                item = self.items[index]
                rect = rect.united(QRectF(item["x"],item["y"],item["w"],item["h"]).normalized())
        guide = self.inner_frame
        if rect.isEmpty() or rect.contains(QRectF(0,0,self.slide_w,self.slide_h)):
            return False
        limit = self.snap_distance
        for x in (guide.left(),guide.right()):
            if rect.bottom()>=guide.top()-limit and rect.top()<=guide.bottom()+limit and min(abs(x-rect.left()),abs(x-rect.right()))<=limit:
                return True
        for y in (guide.top(),guide.bottom()):
            if rect.right()>=guide.left()-limit and rect.left()<=guide.right()+limit and min(abs(y-rect.top()),abs(y-rect.bottom()))<=limit:
                return True
        return False

    def get_snap_targets(self, index):
        frame = self.inner_frame
        x_targets = [0,self.slide_w/2,self.slide_w,frame.left(),frame.right()]
        y_targets = [0,self.slide_h/2,self.slide_h,frame.top(),frame.bottom()]
        excluded = set(self.selection_group) | {index}

        for other_index, other in enumerate(self.items):
            if other_index in excluded or other.get("hidden"):
                continue

            x_targets.extend([
                other["x"],
                other["x"] + other["w"] / 2,
                other["x"] + other["w"]
            ])

            y_targets.extend([
                other["y"],
                other["y"] + other["h"] / 2,
                other["y"] + other["h"]
            ])

        return x_targets, y_targets


    def handle_unit(self):
        """Slide units per screen pixel, so handles keep one on-screen size at any zoom."""
        return self.slide_w / self.width() if self.width() > 0 else 1.0

    def get_resize_handles(self, item):
        if item.get("locked"):
            return {}
        if item.get("type")=="line":
            handles = {f"node{i}":p.toTuple() for i,p in enumerate(line_nodes(item))}
            handles["rotate"] = self.line_turn_handle(item).toTuple()
            return handles
        unit = self.handle_unit()
        box = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized()
        # Small objects keep their corner handles just outside, so the handles never cover them.
        reach = 26 * unit
        frame = QRectF(box)
        if frame.width() < reach:
            frame.adjust(-(reach - frame.width()) / 2, 0, (reach - frame.width()) / 2, 0)
        if frame.height() < reach:
            frame.adjust(0, -(reach - frame.height()) / 2, 0, (reach - frame.height()) / 2)
        x, y, w, h = frame.x(), frame.y(), frame.width(), frame.height()
        handles = {"nw": (x, y), "ne": (x + w, y), "se": (x + w, y + h), "sw": (x, y + h)}
        # Side handles only where there is room for them between the corners.
        if box.width() >= 44 * unit:
            handles.update(n=(x + w / 2, y), s=(x + w / 2, y + h))
        if box.height() >= 44 * unit:
            handles.update(e=(x + w, y + h / 2), w=(x, y + h / 2))
        # The turn handle sits above the top middle, on a short stem; below when the object
        # touches the top of the slide, so it never falls outside.
        if y - 30 * unit >= 0 or item_turn(item) is not None:
            handles["rotate"] = (box.center().x(), y - 30 * unit)
        else:
            handles["rotate"] = (box.center().x(), y + h + 30 * unit)
        return handles

    def hit_resize_handle(self, item, x, y):
        unit = self.handle_unit()
        turn = item_turn(item)
        if turn is not None:
            x, y = turn.inverted()[0].map(QPointF(x, y)).toTuple()
        for name, (hx, hy) in self.get_resize_handles(item).items():
            half_w, half_h = (5, 9) if name in ("e", "w") else (9, 5) if name in ("n", "s") else                 (11, 11) if name == "rotate" else (7, 7)
            if abs(x - hx) <= half_w * unit and abs(y - hy) <= half_h * unit:
                return name
        if self.by_finger:
            # A finger is broad: the nearest handle, unless the object's own middle is nearer.
            far = lambda p: math.hypot(x - p[0], y - p[1])                              # noqa: E731
            near, name = min((far(at), name) for name, at in self.get_resize_handles(item).items()) if not item.get("locked") else (1e9, None)
            if near <= 20 * unit and near < far((item["x"] + item["w"] / 2, item["y"] + item["h"] / 2)):
                return name
        return None

    def resize_cursor(self, handle):
        if handle.startswith("node"):
            return Qt.CursorShape.CrossCursor
        cursors = {
            "nw": Qt.CursorShape.SizeFDiagCursor,
            "se": Qt.CursorShape.SizeFDiagCursor,
            "ne": Qt.CursorShape.SizeBDiagCursor,
            "sw": Qt.CursorShape.SizeBDiagCursor,
            "n": Qt.CursorShape.SizeVerCursor,
            "s": Qt.CursorShape.SizeVerCursor,
            "e": Qt.CursorShape.SizeHorCursor,
            "w": Qt.CursorShape.SizeHorCursor,
        }
        if handle == "rotate":
            return turn_cursor()
        return cursors.get(handle, Qt.CursorShape.ArrowCursor)

    @staticmethod
    def keeps_shape(item):
        """Pictures and signatures are never squashed: pulled by a side, the whole of them grows."""
        return item.get("type") == "image" or item.get("shape") in ("icon", "formula") or item.get("type") == "stroke" and item.get("tool") == "signature"

    free_resize = False          # Shift held while a handle is pulled: width and height on their own

    def grows_whole(self, item):
        return self.keeps_shape(item) and not self.free_resize

    def freely_resized(self, start, handle, x, y, mouse_start):
        """A corner pulled with Shift held: it follows the pointer, whatever that does to the proportions."""
        sx, sy, sw, sh, sf = start
        dx, dy = x - mouse_start[0], y - mouse_start[1]
        least = 12
        nw = max(least, min(9600, sw + dx * (-1 if "w" in handle else 1)))
        nh = max(least, min(9600, sh + dy * (-1 if "n" in handle else 1)))
        return sx + sw - nw if "w" in handle else sx, sy + sh - nh if "n" in handle else sy, nw, nh, sf

    def snap_freely_resized(self, start, handle, geometry):
        """Each edge finds its own guide."""
        sx, sy, sw, sh = start[:4]
        nx, ny, nw, nh, nf = geometry
        x_targets, y_targets = self.get_snap_targets(self.selected)
        guides = []
        across = self._resize_axis_candidates(nx, nw, sx, sw, "w" if "w" in handle else "e", x_targets, 12)
        down = self._resize_axis_candidates(ny, nh, sy, sh, "n" if "n" in handle else "s", y_targets, 12)
        if across:
            chosen = min(across, key=lambda value: value["distance"])
            nx, nw = chosen["position"], chosen["size"]
            guides.append(("v", chosen["target"]))
        if down:
            chosen = min(down, key=lambda value: value["distance"])
            ny, nh = chosen["position"], chosen["size"]
            guides.append(("h", chosen["target"]))
        return nx, ny, nw, nh, nf, guides

    def calculate_resized_geometry(
        self, start, handle, x, y, mouse_start
    ):
        if self.free_resize and len(handle) == 2:
            return self.freely_resized(start, handle, x, y, mouse_start)
        sx, sy, sw, sh, sf = start
        mx, my = mouse_start
        kind = (self.items[self.selected].get("type", "text")
                if 0 <= self.selected < len(self.items) else "text")
        # Text needs room for its letters; shapes, lines and drawings may shrink to a speck.
        min_w, min_h = (12, 8) if kind == "text" else (2, 2)

        # Fare hareketini ilk tiklanan noktaya gore hesapla.
        sensitivity = 1.0
        dx = (x - mx) * sensitivity
        dy = (y - my) * sensitivity

        if handle in ("e", "w"):
            new_w = sw + dx * (1 if handle == "e" else -1)

            min_width = min_w
            if 0 <= self.selected < len(self.items):
                selected_item = self.items[self.selected]
                if selected_item.get("type", "text") == "text":
                    min_width = self.required_min_text_width(selected_item)

            is_image = (
                0 <= self.selected < len(self.items)
                and self.grows_whole(self.items[self.selected])
            )
            if is_image:
                min_scale = max(12 / sw, 12 / sh)
                max_scale = min(10.0, 9600 / sw, 9600 / sh)
                scale = max(min_scale, min(max_scale, new_w / sw))
                new_w, new_h = sw * scale, sh * scale
                new_y = sy + (sh - new_h) / 2
            else:
                new_w = max(min_width, min(9600, new_w))
                new_h = sh
                new_y = sy

            new_x = sx if handle == "e" else sx + sw - new_w
            return new_x, new_y, new_w, new_h, sf

        elif handle in ("n", "s"):
            new_h = sh + dy * (-1 if handle == "n" else 1)
            new_h = max(min_h, min(9600, new_h))
            is_image = (
                0 <= self.selected < len(self.items)
                and self.grows_whole(self.items[self.selected])
            )
            if is_image:
                min_scale = max(12 / sw, 12 / sh)
                max_scale = min(10.0, 9600 / sw, 9600 / sh)
                scale = max(min_scale, min(max_scale, new_h / sh))
                new_w, new_h = sw * scale, sh * scale
                new_x = sx + (sw - new_w) / 2
            else:
                new_w = sw
                new_x = sx
            new_y = sy + sh - new_h if handle == "n" else sy
            return new_x, new_y, new_w, new_h, sf

        else:
            scale_x = (
                sw + dx * (1 if handle in ("ne", "se") else -1)
            ) / sw

            scale_y = (
                sh + dy * (1 if handle in ("se", "sw") else -1)
            ) / sh

            scale = (scale_x + scale_y) / 2

        # The 3 px font floor only matters for text; it used to stop shapes at about 27x15.
        min_scale = max(min_w / sw, min_h / sh, 3 / max(1, sf) if kind == "text" else 0)
        scale = max(min_scale, min(10.0, scale))

        def geometry_for(value):
            nw, nh = sw * value, sh * value

            if handle in ("nw", "w", "sw"):
                nx = sx + sw - nw
            else:
                nx = sx

            if handle in ("nw", "n", "ne"):
                ny = sy + sh - nh
            else:
                ny = sy

            if handle in ("e", "w"):
                ny = sy + (sh - nh) / 2
            elif handle in ("n", "s"):
                nx = sx + (sw - nw) / 2

            return nx, ny, nw, nh

        nx, ny, nw, nh = geometry_for(scale)

        return (
            nx, ny, nw, nh,
            max(3, min(1000, int(round(sf * scale))))
        )

    def _resize_axis_candidates(self, current_pos, current_size, start_pos,
                                start_size, side, targets, min_size):
        reverse = side in ("w", "n")
        fixed_edge = start_pos + start_size if reverse else start_pos
        active_now = current_pos if reverse else current_pos + current_size
        center_now = current_pos + current_size / 2
        candidates = []
        for target in targets:
            for anchor, current_anchor in (("edge", active_now), ("center", center_now)):
                distance = abs(current_anchor - target)
                if distance > self.snap_distance:
                    continue
                if reverse:
                    size = fixed_edge - target if anchor == "edge" else 2 * (fixed_edge - target)
                    position = target if anchor == "edge" else fixed_edge - size
                else:
                    size = target - fixed_edge if anchor == "edge" else 2 * (target - fixed_edge)
                    position = fixed_edge
                if min_size <= size <= 9600:
                    candidates.append({
                        "distance": distance, "size": size, "position": position,
                        "target": target, "scale": size / max(1, start_size),
                        "orientation": "v" if side in ("e", "w") else "h",
                    })
        return candidates

    def snap_resized_geometry(self, start, handle, geometry):
        if self.free_resize and len(handle) == 2:
            return self.snap_freely_resized(start, handle, geometry)
        sx, sy, sw, sh, sf = start
        nx, ny, nw, nh, nf = geometry
        x_targets, y_targets = self.get_snap_targets(self.selected)
        guides = []

        if handle in ("e", "w"):
            item = self.items[self.selected]
            min_width = 50
            if item.get("type", "text") == "text":
                min_width = self.required_min_text_width(item)
            elif self.grows_whole(item):
                min_width = max(50, 50 * sw / max(1, sh))
            choices = self._resize_axis_candidates(
                nx, nw, sx, sw, handle, x_targets, min_width
            )
            if choices:
                chosen = min(choices, key=lambda value: value["distance"])
                if self.grows_whole(item):
                    scale = max(50 / sw, 50 / sh, chosen["scale"])
                    scale = min(10.0, 9600 / sw, 9600 / sh, scale)
                    nw, nh = sw * scale, sh * scale
                    nx = chosen["position"]
                    ny = sy + (sh - nh) / 2
                else:
                    nx, nw = chosen["position"], chosen["size"]
                guides.append(("v", chosen["target"]))
            center_y = ny + nh / 2
            close_y = min(y_targets, key=lambda target: abs(target-center_y))
            if abs(close_y-center_y) <= self.snap_distance:
                guides.append(("h", close_y))
            return nx, ny, nw, nh, nf, guides

        if handle in ("n", "s"):
            item = self.items[self.selected]
            min_height = 50
            if self.grows_whole(item):
                min_height = max(50, 50 * sh / max(1, sw))
            choices = self._resize_axis_candidates(
                ny, nh, sy, sh, handle, y_targets, min_height
            )
            if choices:
                chosen = min(choices, key=lambda value: value["distance"])
                if self.grows_whole(item):
                    scale = max(50 / sw, 50 / sh, chosen["scale"])
                    scale = min(10.0, 9600 / sw, 9600 / sh, scale)
                    nw, nh = sw * scale, sh * scale
                    nx = sx + (sw - nw) / 2
                    ny = chosen["position"]
                else:
                    ny, nh = chosen["position"], chosen["size"]
                guides.append(("h", chosen["target"]))
            center_x = nx + nw / 2
            close_x = min(x_targets, key=lambda target: abs(target-center_x))
            if abs(close_x-center_x) <= self.snap_distance:
                guides.append(("v", close_x))
            return nx, ny, nw, nh, nf, guides

        horizontal_side = "w" if handle in ("nw", "sw") else "e"
        vertical_side = "n" if handle in ("nw", "ne") else "s"
        if self.items[self.selected].get("type", "text") == "text":
            min_scale = max(12 / sw, 8 / sh, 3 / max(1, sf))
        else:
            min_scale = max(2 / sw, 2 / sh)
        choices = self._resize_axis_candidates(
            nx, nw, sx, sw, horizontal_side, x_targets, sw * min_scale
        )
        choices += self._resize_axis_candidates(
            ny, nh, sy, sh, vertical_side, y_targets, sh * min_scale
        )
        if not choices:
            return nx, ny, nw, nh, nf, guides

        chosen = min(choices, key=lambda value: value["distance"])
        scale = max(min_scale, min(10.0, chosen["scale"]))
        nw, nh = sw * scale, sh * scale
        nx = sx + sw - nw if horizontal_side == "w" else sx
        ny = sy + sh - nh if vertical_side == "n" else sy
        nf = max(3, min(1000, int(round(sf * scale))))
        guides.append((chosen["orientation"], chosen["target"]))

        for candidate in choices:
            if candidate is chosen or abs(candidate["scale"] - scale) > 0.01:
                continue
            guide = (candidate["orientation"], candidate["target"])
            if guide not in guides:
                guides.append(guide)
        return nx, ny, nw, nh, nf, guides

    def required_text_width(self, item):
        font = qfont(item.get("font_family"))
        font.setPixelSize(item["font"])
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing,
            float(item.get("letter_spacing", 0.0))
        )

        metrics = QFontMetricsF(font)
        lines = item["text"].splitlines() or [item["text"]]
        natural_width = max(
            (metrics.horizontalAdvance(line) for line in lines),
            default=0.0
        )

        return max(100, min(9600, int(natural_width + 19)))

    def required_min_text_width(self, item):
        font = qfont(item.get("font_family"))
        font.setPixelSize(item["font"])
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing,
            float(item.get("letter_spacing", 0.0))
        )

        metrics = QFontMetricsF(font)
        words = item["text"].split() or [item["text"]]
        longest_word = max(
            (metrics.horizontalAdvance(word) for word in words),
            default=0.0
        )

        return max(100, min(9600, int(longest_word + 19)))

    def required_text_height(self, item, width=None):
        if item.get("countdown"):
            from app.countdown import needed_size
            return needed_size(self, item)[1]
        text_width = max(
            1.0, float(item["w"] if width is None else width)
        )
        from app.lists import has_lists
        if has_lists(item) or item.get("para_spacing"):
            layout = self.text_layout({**item, "w": text_width})
            return max(50.0, layout.boundingRect().bottom() + 18.0)

        font = qfont(item.get("font_family"))
        font.setPixelSize(item["font"])
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing,
            float(item.get("letter_spacing", 0.0))
        )

        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)

        layout = QTextLayout(item["text"].replace("\n", "\u2028"), font)
        layout.setTextOption(option)
        if item.get("runs"):                                                # high and low letters are narrower, bold ones wider
            layout.setFormats(run_formats(item, layout.text()))

        spacing = float(item.get("line_spacing", 0.0))
        layout.beginLayout()
        line_heights = []

        while True:
            line = layout.createLine()
            if not line.isValid():
                break

            line.setLineWidth(text_width)
            line_heights.append(line.height())

        layout.endLayout()

        if not line_heights:
            return 50.0

        total = sum(line_heights)

        for height in line_heights[:-1]:
            advance = max(
                height * 0.55,
                height + spacing
            )
            total += advance - height

        return max(50.0, total + 18.0)
    def text_layout(self, item):
        font = qfont(item.get("font_family"))
        font.setPixelSize(item.get("font", 36))
        font.setWeight(text_weight(item))
        font.setItalic(item.get("italic", False))
        font.setUnderline(item.get("underline", False))
        font.setStrikeOut(item.get("strikeout", False))
        font.setLetterSpacing(
            QFont.SpacingType.AbsoluteSpacing,
            float(item.get("letter_spacing", 0.0))
        )
        if item.get("countdown"):
            font.setFeature(QFont.Tag("tnum"), 1)      # figures of one width: the time does not shiver

        alignment_name = resolved_text_alignment(item)
        if alignment_name == "center":
            text_alignment = Qt.AlignmentFlag.AlignHCenter
        elif alignment_name == "right":
            text_alignment = Qt.AlignmentFlag.AlignRight
        elif alignment_name == "justify":
            text_alignment = Qt.AlignmentFlag.AlignJustify
        else:
            text_alignment = Qt.AlignmentFlag.AlignLeft

        option = QTextOption()
        option.setAlignment(text_alignment)
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        from app.lists import ListLayout, has_lists, lay_out
        listed = has_lists(item)
        layout = (ListLayout if listed else QTextLayout)(item.get("text", "").replace("\n", "\u2028"), font)
        layout.setTextOption(option)
        formats, outlined = [], None
        if item.get("outline_width",0)>0:
            from PySide6.QtGui import QTextCharFormat
            run = QTextLayout.FormatRange()
            run.start = 0
            run.length = len(layout.text().encode("utf-16-le"))//2
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(item["color"]))
            fmt.setTextOutline(glyph_outline(item))
            run.format = outlined = fmt
            formats.append(run)
        if item.get("runs"):
            # Words in their own colour or weight (from PowerPoint or PDF, kept through edits).
            formats += run_formats(item, layout.text(), outlined)
        if formats:
            layout.setFormats(formats)

        line_spacing = float(item.get("line_spacing", 0.0))
        if listed:
            # Each list paragraph indented, wrapped lines in line with its text, and its mark beside it.
            return lay_out(item, layout, max(1.0, item["w"]), line_spacing)
        apart, words = float(item.get("para_spacing", 0) or 0), layout.text() if item.get("para_spacing") else ""
        if any(ord(char) >= 0x10000 for char in words):
            words = "".join(char * (2 if ord(char) >= 0x10000 else 1) for char in words)        # as the layout counts
        layout.beginLayout()
        y_offset = 0.0
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            if apart and line.textStart() and words[line.textStart() - 1] == "\u2028":
                y_offset += apart
            line.setLineWidth(max(1.0, item["w"]))
            line.setPosition(QPointF(0.0, y_offset))
            y_offset += max(
                line.height() * 0.55,
                line.height() + line_spacing
            )
        layout.endLayout()
        return layout

    def pair_tag(self):
        """Where the "Morph pair" tag of the chosen object is, in slide units, or None."""
        if self.pair_host is None or not 0 <= self.selected < len(self.items) or self.crop_alive():
            return None
        item = self.items[self.selected]
        if not item.get("morph_id"):
            return None
        from app.window.morph_pairs import partners
        if partners(self.pair_host, item) == (None, None):
            return None
        font = QFont("Segoe UI")
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        unit, box = self.handle_unit(), seen_box(item)
        wide, tall = (QFontMetricsF(font).horizontalAdvance(str(msg("Morph pair"))) + 36) * unit, 24 * unit
        left = min(box.left(), box.center().x() - 16 * unit - wide)      # beside the turning handle
        top = box.top() - tall - 8 * unit
        if top < 0:
            top = min(box.bottom() + 8 * unit, self.slide_h - tall)
        return QRectF(max(0.0, min(left, self.slide_w - wide)), max(0.0, top), wide, tall), font

    def paint_pair_tag(self, painter):
        """A small tag on the chosen object that is one of a Morph pair; a click on it opens the pair's settings."""
        found = self.pair_tag()
        if found is None:
            return
        from app.design import CORNER, tokens
        box, font = found
        unit, c = self.handle_unit(), tokens(self)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(box.topLeft())
        painter.scale(unit, unit)
        wide, tall = box.width() / unit, box.height() / unit
        painter.setPen(QPen(QColor(c["rule"]), 1))
        painter.setBrush(QColor(c["panel"]))
        painter.drawRoundedRect(QRectF(.5, .5, wide - 1, tall - 1), CORNER, CORNER)
        painter.setPen(QPen(QColor(c["ink"]), 1.3))         # one object becoming another
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(8, 9.5, 6, 6))
        painter.drawEllipse(QRectF(12.5, 7, 9, 9))
        painter.setFont(font)
        painter.drawText(QRectF(28, 0, wide - 28, tall), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         str(msg("Morph pair")))
        painter.restore()

    def pair_tag_press(self, event):
        found = self.pair_tag()
        if found is None or not found[0].contains(QPointF(*self.scene_position(event.position()))):
            return False
        from app.window.morph_pairs import fill_menu
        menu = presentation_menu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        fill_menu(self.pair_host, menu, self.items[self.selected], self.selection_group or [self.selected])
        spot = found[0].bottomLeft()
        menu.exec(self.mapToGlobal(QPointF(spot.x() * self.width() / self.slide_w,
                                           spot.y() * self.height() / self.slide_h + 4).toPoint()))
        return True

    def paint_link_marks(self, painter):
        """A small chain tag at the top right of every linked object, only while editing."""
        from app.slide_links import valid_link
        linked = [item for item in self.items if not item.get("hidden") and valid_link(item.get("link"))]
        if not linked:
            return
        unit = self.handle_unit()
        size = 16 * unit
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for item in linked:
            # On the top edge near the right corner, clear of the corner handle and of the text.
            box = QRectF(item["x"] + item["w"] - size - 10 * unit, item["y"] - size / 2, size, size)
            painter.setPen(QPen(QColor("#ffffff"), 1 * unit))
            painter.setBrush(QColor("#656C72"))
            painter.drawRoundedRect(box, 2 * unit, 2 * unit)
            pen = QPen(QColor("#ffffff"), 1.4 * unit)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            c = box.center()
            # Two links of a chain, slanted.
            painter.translate(c)
            painter.rotate(-45)
            painter.drawRoundedRect(QRectF(-5.5 * unit, -2 * unit, 6 * unit, 4 * unit), 2 * unit, 2 * unit)
            painter.drawRoundedRect(QRectF(-.5 * unit, -2 * unit, 6 * unit, 4 * unit), 2 * unit, 2 * unit)
            painter.rotate(45)
            painter.translate(-c)
        painter.restore()

    def master_item_at(self, x, y):
        """The slide master's object under a slide point, if no own object covers it."""
        from app.slide_links import item_hit
        for item in reversed(self.items):
            if item.get("hidden") or not item_hit(item, x, y):
                continue
            return item if item.get("from_master") else None
        return None

    def link_targets(self, index):
        """The objects a link is set on: the whole selection, or the group the object is in."""
        if self.selection_group and index in self.selection_group:
            return list(self.selection_group)
        return list(self.members(index))

    # ----- lists ---------------------------------------------------------------------------------
    def list_targets(self):
        """The text boxes (and shapes with words) a list button works on."""
        indices = self.selection_group or ([self.selected] if self.selected >= 0 else [])
        return [self.items[i] for i in indices if 0 <= i < len(self.items)
                and (self.items[i].get("type", "text") == "text" and not self.items[i].get("countdown")
                     or self.items[i].get("type") == "shape")]

    def list_state(self):
        """The list entry of the paragraph being typed in, else of the selected box's first paragraph."""
        from app import lists
        editor = self.inline_editor
        if editor is not None:
            return lists.block_entry(editor.textCursor().block())
        targets = self.list_targets()
        return lists.paragraphs(targets[0])[0] if targets else None

    def apply_list(self, change):
        """change(entry or None) -> entry or None, on the paragraphs being typed in, or on every paragraph
        of the selected boxes. A box that starts a list while centred is set to the left, as lists read."""
        from app import lists
        editor = self.inline_editor
        if editor is not None:
            cursor = editor.textCursor()
            cursor.beginEditBlock()
            for block in lists.selected_blocks(editor):
                lists.set_block(editor, block, change(lists.block_entry(block)))
            cursor.endEditBlock()
            if lists.has_lists(self.edited_item) and self.edited_item.get("alignment", "center") in ("center", "auto") \
                    and self.edited_item.get("type", "text") == "text":
                self.edited_item["alignment"] = "left"
                self.position_inline_editor()
            editor.setFocus()
            return
        targets = self.list_targets()
        if not targets:
            return
        self.push_history()
        for item in targets:
            entries = [change(value) for value in lists.paragraphs(item)]
            had = lists.has_lists(item)
            lists.store(item, entries)
            if not had and lists.has_lists(item) and item.get("type", "text") == "text" \
                    and item.get("alignment", "center") in ("center", "auto"):
                item["alignment"] = "left"
            if item.get("type", "text") == "text":
                item["h"] = max(item["h"], math.ceil(self.required_text_height(item)))
        self.update()
        self.previewChanged.emit()
        self.selectionChanged.emit(self.selected)

    def set_link(self, index, link):
        if not 0 <= index < len(self.items):
            return
        self.push_history()
        for number in self.link_targets(index):
            if link:
                self.items[number]["link"] = dict(link)
            else:
                self.items[number].pop("link", None)
        self.update()
        self.previewChanged.emit()
        self.selectionChanged.emit(self.selected)

    def item_at_point(self, x, y, locked=False):
        """The object under a point, the top one first. A locked one only with `locked` (a right click: its
        own menu still opens, with Unlock position, though it cannot be picked up or moved)."""
        fallback = -1
        for index in range(len(self.items) - 1, -1, -1):
            item = self.items[index]
            if item.get("hidden") or item.get("from_master") or item.get("uid") in self.held_by_others:
                continue
            if self.layer_locked(index) and not locked:
                continue
            rect = QRectF(item["x"], item["y"], item["w"], item["h"])
            if item.get("type") in ("shape","line","stroke"):
                if vector_hit(item,x,y):
                    return index
                continue
            turn = item_turn(item)
            if turn is not None:
                # A turned object is tested in its own upright frame.
                local = turn.inverted()[0].map(QPointF(x, y))
                if rect.contains(local):
                    return index
                continue
            if not rect.contains(x, y):
                continue
            if item.get("type") == "text" and not item.get("countdown"):
                layout = self.text_layout(item)
                local = QPointF(x - rect.x(), y - rect.y())
                if any(layout.lineAt(i).naturalTextRect().contains(local) for i in range(layout.lineCount())):
                    return index
                if fallback < 0:
                    fallback = index
                continue
            return index
        return fallback

    def layer_held(self, index):
        """Was exactly this object chosen in the Layers list, and is it still the one chosen?"""
        return (0 <= index < len(self.items) and self.items[index] is self.layer_target
                and sorted(self.selection_group or [self.selected]) == self.members(index))

    def held_at_point(self, x, y):
        """The object chosen in the Layers list (or the part of its group) under a point, or -1.
        It is taken hold of even where other objects lie over it."""
        chosen = self.selection_group or [self.selected]
        if self.layer_target is None or not any(self.layer_held(index) for index in chosen):
            return -1
        for index in reversed(chosen):
            item, point = self.items[index], QPointF(x, y)
            if item.get("type") in ("line", "stroke"):
                if vector_hit(item, x, y):
                    return index
                if item["type"] == "line":
                    continue
            turn = item_turn(item)
            if QRectF(item["x"], item["y"], item["w"], item["h"]).contains(turn.inverted()[0].map(point) if turn is not None else point):
                return index
        return -1

    def pressed_item(self, x, y):
        held = self.held_at_point(x, y)
        return held if held >= 0 else self.item_at_point(x, y)

    def paint_blend_picture(self, painter, index):
        """A highlighter line or glass card with what lies under it, as a picture: a PDF can blend
        neither (it would draw the ink as a veil and the glass rim solid white)."""
        item = self.items[index]
        area = vector_path(item).boundingRect()
        turn = item_turn(item)
        if turn is not None:
            area = turn.mapRect(area)
        reach = float(item.get("thickness", 3))
        if item.get("type") == "shape":
            from app.graphics import effect_reach
            reach = effect_reach(item) + float(item.get("outline_width", 0) or 0) + 4
        area = area.adjusted(-reach, -reach, reach, reach).intersected(QRectF(0, 0, self.slide_w, self.slide_h))
        if area.isEmpty():
            return
        scale = 4
        image = QImage(max(1, round(area.width() * scale)), max(1, round(area.height() * scale)),
                       QImage.Format.Format_RGB32)
        image.fill(self.background)
        layer = QPainter(image)
        layer.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                             | QPainter.RenderHint.SmoothPixmapTransform)
        layer.scale(image.width() / area.width(), image.height() / area.height())
        layer.translate(-area.topLeft())
        self.blends_as_picture = False
        try:
            self.draw_scene(layer, False, upto=index + 1, still=True)
        finally:
            self.blends_as_picture = True
            layer.end()
        painter.drawImage(area, image)

    even_letters = False     # a show: letters with grey edges, also where they are drawn straight onto the slide
    get_ready = None         # called before an animation starts
    stage = None             # a show that puts the slide together from kept pictures (app/still_stage.py)

    seen_area = None         # the part of the slide being painted now, when it is not all of it

    raised = {}         # in a show: id of an object that was carried -> how high it lies now (app/show_move.py)

    def glass(self):
        """Something on the slide blurs what lies under it, further than an object's own place."""
        return any(item.get("fill_style") == "glass" and not item.get("hidden") for item in self.items)

    def layered(self):
        """(number, object) from the lowest to the highest."""
        order = list(enumerate(self.items))
        return sorted(order, key=lambda one: self.raised.get(id(one[1]), 0)) if self.raised else order

    def draw_scene(self, painter, show_selection=False, upto=None, still=False):
        """The slide on a painter in slide units. `upto` stops before that item (the backdrop of
        a glass card); `still` draws every object in place, as if no entrance were playing."""
        stage = self.stage if upto is None and not still else None     # only some objects, from kept pictures (app/still_stage.py)
        painter.save()
        painter.setClipRect(QRectF(0, 0, self.slide_w, self.slide_h), Qt.ClipOperation.IntersectClip)
        paper = QRectF(0,0,self.slide_w,self.slide_h)
        if self._background_source != self.background_image:
            from PySide6.QtCore import QByteArray
            self._background_pixmap = QPixmap()
            if self.background_image:
                self._background_pixmap.loadFromData(QByteArray.fromBase64(self.background_image.encode("ascii")))
            self._background_sample = self._background_pixmap.scaled(48,27).toImage() if not self._background_pixmap.isNull() else QImage()
            self._background_source = self.background_image
        if self.covered is not None or stage is not None and not stage.ground:
            pass
        elif self.background_style:
            self.paint_styled_background(painter, paper)
        else:
            self.paint_plain_background(painter, paper)

        contest = getattr(self, "contest", None)
        if contest is not None and contest.scene and upto is None:
            from app.contest_paint import paint_page
            self.paint_background_lights(painter, paper)
            paint_page(painter, self, contest)     # joining, the scoreboard or the podium, in place of the objects
            painter.restore()
            return

        # A group moves as one: its members spin, grow and fly about the group's own box.
        group_boxes = {}
        for member in self.items:
            if member.get("group"):
                box = QRectF(member["x"], member["y"], member["w"], member["h"])
                group_boxes[member["group"]] = group_boxes.get(member["group"], box).united(box)
        # A locked picture that fills the slide is its background: the slide's lights and pattern
        # shine over it, as they would over a background picture.
        backdrop = self.backdrop_count()
        drawn = self.layered() if upto is None else list(enumerate(self.items[:upto]))
        for place, (index, item) in enumerate(drawn):
            if self.covered is not None and index < self.covered and id(item) not in self.raised:
                continue
            if place == backdrop and backdrop and (stage is None or stage.ground):
                self.paint_background_lights(painter, paper)
            if stage is not None and id(item) not in stage.only:
                continue
            rect = QRectF(item["x"], item["y"], item["w"], item["h"])
            fx_rect = group_boxes.get(item.get("group"), rect)
            if show_selection and item.get("hidden"):
                continue
            item_type = item.get("type", "text")
            if self.seen_area is not None and item_type == "stroke" and not item.get("rotation"):
                room = float(item.get("thickness", 3)) + 2
                if not rect.adjusted(-room, -room, room, room).intersects(self.seen_area):
                    continue
            if self.blends_as_picture and (item_type == "stroke" and item.get("tool") == "highlighter"
                                           or item_type == "shape" and item.get("fill_style") == "glass"):
                self.paint_blend_picture(painter, index)
                continue
            painter.save()
            turn = item_turn(item) if item_type != "shape" else None
            if turn is not None:
                # Shapes turn inside paint_shape; everything else turns here, about its centre.
                painter.setTransform(turn, True)
            painter.setOpacity(
                max(0, min(80 if item.get("tool")=="highlighter" else 100, int(item.get("opacity", 100)))) / 100.0
            )

            progress = None if still else self.entry_progress(item, show_selection)
            if progress is not None and progress <= 0:
                painter.restore()          # still waiting for its turn (or its click)
                continue
            # Its other animations (emphasis, exit, motion path), each at its own time.
            from app.animations import anims_of
            moving = [] if still or self.entry_step is None and self.entry_clock is None and self.shape_target is None \
                else [(anim, self.anim_progress(item, anim)) for anim in anims_of(item)]
            moving = [(anim, p) for anim, p in moving if p]
            if moving:
                from app.animations import path_offset
                for anim, p in moving:
                    if anim.get("class") == "path":       # first, so it carries every other change along
                        painter.translate(*path_offset(anim, paper, p))
            if progress is not None:
                from app.animations import paint_entrance

                def typewriter(shown, item=item, rect=rect, item_type=item_type):
                    if item_type != "text" or item.get("countdown"):
                        painter.setOpacity(painter.opacity() * shown)
                        return
                    content = item.get("text", "")
                    # Keep the full text layout so centered lines stay in place.
                    layout = self.text_layout(item)
                    visible = round(len(content) * shown)
                    units = len(content[:visible].encode("utf-16-le")) // 2
                    region = QPainterPath()
                    for row in range(layout.lineCount()):
                        line = layout.lineAt(row)
                        count = min(line.textLength(), units - line.textStart())
                        if count <= 0:
                            break
                        x1 = line.cursorToX(line.textStart())[0]
                        x2 = line.cursorToX(line.textStart() + count)[0]
                        # From the box's left edge: a list mark beside the line shows with it.
                        region.addRect(QRectF(rect.x() + min(0.0, x1, x2), rect.y() + line.y(),
                                              max(x1, x2) - min(0.0, x1, x2) + 1, line.height()))
                    painter.setClipPath(region, Qt.IntersectClip)

                if not paint_entrance(painter, item, fx_rect, paper, progress, typewriter):
                    painter.restore()
                    continue

            emphasis_states = []
            if moving:
                from app.animations import apply_emphasis, emphasis_state, emphasis_stays, paint_exit, recoloured
                gone = False
                for anim, p in moving:
                    kind = anim.get("class")
                    if kind == "exit" and not paint_exit(painter, anim, item, fx_rect, paper, p):
                        gone = True
                        break
                    if kind == "emph" and (p < 1 or emphasis_stays(anim)):
                        state = emphasis_state(anim, p)
                        apply_emphasis(painter, fx_rect, state)
                        emphasis_states.append(state)
                if gone:
                    painter.restore()      # gone with its exit
                    continue
                shown = recoloured(item, emphasis_states)
                if shown is not None:
                    item = shown           # its colours as the emphasis has them, for this drawing only

            if stage is None or not stage.paint(painter, self.items[index], item):
                self.draw_body(painter, item, index, show_selection, still)

            if emphasis_states:
                from app.animations import picture_overlay
                picture_overlay(painter, item, rect, emphasis_states)
            painter.restore()
        if backdrop and backdrop >= len(drawn) and (upto is None or upto >= backdrop) and (stage is None or stage.ground):
            self.paint_background_lights(painter, paper)

        if show_selection:
            self.paint_link_marks(painter)
            self.paint_table_cell_mark(painter)
            self.paint_motion_paths(painter)
            self.paint_trigger_mark(painter)
        if show_selection and self.stroke_points and self.draw_tool in PENS:
            self.draw_live_ink(painter)

        unit = self.handle_unit()
        if show_selection and self.selection_group:
            painter.setPen(QPen(QColor("#48A5FF"),1.5 * unit))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for index in self.selection_group:
                item = self.items[index]
                turn = item_turn(item)
                painter.save()
                if turn is not None:
                    painter.setTransform(turn, True)
                painter.drawRect(QRectF(item["x"],item["y"],item["w"],item["h"]))
                painter.restore()
            if not any(self.items[i].get("locked") for i in self.selection_group):
                self.paint_group_frame(painter, unit)
        if show_selection and self.marquee_start is not None:
            light = getattr(self.window(),"_theme_is_light",True)
            painter.setPen(QPen(QColor("#c53714" if light else "#f6b2a1"),1.5))
            painter.setBrush(QColor(234,61,20,40 if light else 56))
            painter.drawRect(self.marquee_rect)
        if show_selection and not self.selection_group and 0 <= self.selected < len(self.items) \
                and not self.crop_alive():
            item = self.items[self.selected]
            rect = QRectF(item["x"], item["y"], item["w"], item["h"])
            painter.save()
            turn = item_turn(item)
            if turn is not None:
                painter.setTransform(turn, True)
            painter.setPen(QPen(QColor("#48A5FF"), 1.5 * unit))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if item.get("type")!="line":
                painter.drawRect(rect)
            handles = self.get_resize_handles(item)
            if "rotate" in handles:
                hx, hy = handles["rotate"]
            if item.get("type") == "line" and "rotate" in handles:
                painter.drawLine(rect.center(), QPointF(hx, hy))
            elif "rotate" in handles:
                edge = rect.normalized().top() if hy < rect.normalized().top() else rect.normalized().bottom()
                painter.drawLine(QPointF(hx, edge), QPointF(hx, hy + (9 if hy < edge else -9) * unit))
            # Handles are drawn in screen pixels: 9 px dots and 5 x 13 px pills at every zoom level.
            for handle_name, (hx, hy) in handles.items():
                painter.setPen(QPen(QColor("#286BC5"), 1.2 * unit))
                painter.setBrush(QColor("#FFFFFF"))
                if handle_name == "rotate":
                    draw_turn_handle(painter, QPointF(hx, hy), unit)
                elif handle_name in ("e", "w"):
                    handle_rect = QRectF(hx - 2.5 * unit, hy - 6.5 * unit, 5 * unit, 13 * unit)
                    painter.drawRoundedRect(handle_rect, 2.5 * unit, 2.5 * unit)
                elif handle_name in ("n", "s"):
                    handle_rect = QRectF(hx - 6.5 * unit, hy - 2.5 * unit, 13 * unit, 5 * unit)
                    painter.drawRoundedRect(handle_rect, 2.5 * unit, 2.5 * unit)
                else:
                    handle_rect = QRectF(hx - 4.5 * unit, hy - 4.5 * unit, 9 * unit, 9 * unit)
                    painter.drawEllipse(handle_rect)
            painter.restore()
            self.paint_orbit(painter, item, unit)
            self.paint_pair_tag(painter)

        if show_selection:
            if self.near_inner_guide():
                painter.save()
                painter.setPen(QPen(QColor("#999fa5"),1,Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(self.inner_frame)
                painter.restore()
            painter.setPen(QPen(QColor("#ed6745"),2))
            gaps = self.gap_guides if self.dragging or self.group_drag is not None else ()
            for axis,lo,hi,center in gaps:
                def point(v,tick=0):
                    return QPointF(v,center+tick) if axis=="x" else QPointF(center+tick,v)
                painter.drawLine(point(lo),point(hi))
                for v in (lo,hi):
                    painter.drawLine(point(v,-4),point(v,4))
            # Equal spacing shows its size, as in other presentation apps.
            for axis,lo,hi,center in gaps:
                mid = (lo+hi)/2
                self.draw_measure(painter, QPointF(mid,center-14) if axis=="x" else QPointF(center+22,mid), round(hi-lo))
            painter.setPen(QPen(QColor("#ef6846"),1.4))
            for orientation, coordinate in self.guides:
                lo, hi = self.guide_extent(orientation, coordinate)
                if orientation == "v":
                    painter.drawLine(QPointF(coordinate, lo), QPointF(coordinate, hi))
                else:
                    painter.drawLine(QPointF(lo, coordinate), QPointF(hi, coordinate))
        painter.restore()

    def draw_body(self, painter, item, index, show_selection=False, still=False):
        """The object itself, once the painter is where its animations have it. `item` may be a copy in other colours."""
        item_type, rect = item.get("type", "text"), QRectF(item["x"], item["y"], item["w"], item["h"])
        if item_type in ("image", "shape") and soft_edge_amount(item) > 0:
            # Soft edges: the picture, video or shape fades out towards its outline.
            if item_type == "image":
                from app.crop import outline as crop_outline
                outline = crop_outline(item, rect)
                body = lambda target, item=item, rect=rect, index=index: self.paint_image_item(
                    target, item, rect, index, show_selection)
            else:
                body = lambda target, item=item: self.paint_shape_body(target, item, soft=True)
                outline = soft_outline(item)
            if outline is None:
                body(painter)
            else:
                paint_soft_edged(painter, outline, soft_edge_amount(item), body)
            if item_type == "shape":
                self.paint_shape_words(painter, item, vector_path(item), show_selection)     # the words stay sharp

        elif item_type == "image":
            self.paint_image_item(painter, item, rect, index, show_selection)

        elif item_type == "chart":
            draw_chart(painter, item, rect)

        elif item_type == "poll":
            from app.poll_items import paint_poll
            paint_poll(painter, item, rect, getattr(self, "live_polls", False), getattr(self, "contest", None))

        elif item_type == "code":
            from app.code_items import paint_code
            paint_code(painter, item, rect, 0.0 if still else self.code_focus(self.items[index]),
                       show_selection and self.code_writing() is self.items[index])

        elif item_type == "table":
            from app.table_items import paint_table
            editing = self.table_editing
            paint_table(painter, item, rect,
                        editing[1:] if editing is not None and editing[0] is item else None)

        elif item_type == "wheel":
            from app.wheel import paint_wheel
            paint_wheel(painter, item, rect, getattr(self, "wheels", {}).get(index))

        elif item_type == "cloud":
            if item.get("live"):
                from app.cloud_live import paint_live_cloud
                paint_live_cloud(painter, item, rect, self.ground_of(item), getattr(self, "clouds", {}).get(item.get("poll_id")))
            else:
                from app.word_cloud import paint_cloud
                paint_cloud(painter, item, rect, self.ground_of(item))

        elif item_type == "shape":
            self.paint_shape_item(painter, item, show_selection)

        elif item_type in ("line","stroke"):
            if item_type == "stroke":
                paint_stroke(painter, item)
            else:
                path = vector_path(item)
                pen = QPen(QColor(item["color"]),item.get("thickness",3),Qt.PenStyle.SolidLine,
                           Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin)
                pattern = {"Dotted":[.05,2.8],"Dashed":[4,2.8]}.get(item.get("dash"))
                if pattern:
                    pen.setDashPattern(pattern)
                painter.strokePath(path,pen)

        elif item.get("countdown"):
            from app.countdown import paint_countdown
            paint_countdown(painter, self, item, rect, getattr(self, "countdowns", {}).get(index))

        elif not (show_selection and self.edited_item is item):
            layout = self.text_layout(item)
            painter.setPen(item.get("color", QColor("#FFFFFF")))
            layout.draw(painter, QPointF(rect.left(), rect.top()))

    def paint_shape_item(self, painter, item, show_selection):
        self.paint_shape_words(painter, item, self.paint_shape_body(painter, item), show_selection)
        if show_selection and "picture" in (item.get("diagram") or ()):
            from app.diagrams import paint_place
            paint_place(painter, item)

    def paint_shape_body(self, painter, item, soft=False):
        backdrop = None
        if item.get("fill_style") == "glass":
            index = next((i for i, other in enumerate(self.items) if other is item), None)
            if index is not None:
                backdrop = self.glass_backdrop(index, float(glass_settings(item)["glass_blur"]))
        if soft:                       # a line round the edge would be left as a faint ring
            item = {**item, "outline_width": 0}
        return paint_shape(painter, item, backdrop, soft)

    def paint_shape_words(self, painter, item, path, show_selection):
        if item.get("text") and not (show_selection and self.edited_item is item):
            caption,layout = self.shape_caption(item)
            painter.save()
            if not item.get("text_box"):
                painter.setClipPath(path,Qt.ClipOperation.IntersectClip)
            # Text turns with the shape but is never mirrored.
            turn = shape_transform(item, flips=False)
            if turn is not None:
                painter.setTransform(turn, True)
            painter.setPen(caption["color"])
            layout.draw(painter,QPointF(caption["x"],caption["y"]))
            painter.restore()

    def paint_image_item(self, painter, item, rect, index, show_selection):
        if item.get("model") and self.paint_model(painter, item, rect):
            return
        if item.get("camera") and self.paint_camera(painter, item, rect):
            return
        image_path = item.get("path", "")
        shown = trim.key(item)                 # two parts of one video have their own pictures
        clip = self.motion.clips.get(shown) if self.motion else None
        pixmap = clip.frame if clip and not clip.frame.isNull() else self.image_cache.get(shown)
        if pixmap is None:
            pixmap = QPixmap()
            if item.get("poster"):
                from PySide6.QtCore import QByteArray
                pixmap.loadFromData(QByteArray.fromBase64(item["poster"].encode("ascii")))
            else:
                pixmap.load(image_path)
            self.image_cache[shown] = pixmap
        if not pixmap.isNull() and item.get("image_colors"):
            pixmap = recolored_pixmap(pixmap,tuple(sorted(item["image_colors"].items())),pixmap.cacheKey())
        if not pixmap.isNull():
            painter.setRenderHint(
                QPainter.RenderHint.SmoothPixmapTransform, True
            )
            from PySide6.QtGui import QPixmapCache
            from app.crop import is_cropped, outline, picture_rect
            cropped = is_cropped(item)
            if cropped:
                # The whole picture where it lies, shown through the box (or the shape it is cut to).
                painter.save()
                painter.setClipPath(outline(item, rect), Qt.ClipOperation.IntersectClip)
                rect = picture_rect(item, rect)
            size = painter.deviceTransform().mapRect(rect).size().toSize()
            device = painter.device()
            if device is not None and hasattr(device, "devicePixelRatioF"):
                ratio = max(1.0, device.devicePixelRatioF())
                size = QSize(round(size.width()*ratio), round(size.height()*ratio))
            moving = show_selection and self.dragging and self.motion and shown not in self.motion.clips and index!=self.selected
            # A big photo shown small: drawing it straight leaves jagged, flickering edges. A copy
            # shrunk once with proper averaging keeps lines and outlines smooth.
            turned = painter.worldTransform().m12() or painter.worldTransform().m21()
            shrunk = (not clip and not turned
                      and size.width() < pixmap.width()*.8 and size.height() < pixmap.height()*.8)
            if shrunk and QPixmapCache.cacheLimit() < 98304:
                QPixmapCache.setCacheLimit(98304)  # KB: room for the shrunk copies of a slide's photos
            if moving or shrunk:
                if 0<size.width()<=4096 and 0<size.height()<=4096:
                    key = f"slide-drag-{pixmap.cacheKey()}-{size.width()}-{size.height()}"
                    scaled = QPixmapCache.find(key)
                    if scaled is None:
                        scaled = pixmap.scaled(size,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                        QPixmapCache.insert(key,scaled)
                    pixmap = scaled
            painter.drawPixmap(rect, pixmap, QRectF(pixmap.rect()))
            if cropped:
                painter.restore()

    def backdrop_count(self):
        """How many objects at the bottom are locked pictures covering the whole slide."""
        if not (self.background_style or {}).get("glows") and not (self.background_style or {}).get("pattern"):
            return 0
        count = 0
        for item in self.items:
            if (item.get("type") != "image" or not item.get("locked") or item.get("hidden")
                    or item_turn(item) is not None
                    or not QRectF(item["x"], item["y"], item["w"], item["h"]).adjusted(-1, -1, 1, 1).contains(
                        QRectF(0, 0, self.slide_w, self.slide_h))):
                break
            count += 1
        return count

    def paint_background_lights(self, painter, paper):
        painter.save()
        paint_glows(painter, paper, self.background_style)
        paint_pattern(painter, paper, self.background_style, base_color(self.background_style, self.background))
        painter.restore()

    def paint_plain_background(self, painter, paper, style=None):
        painter.fillRect(paper,self.background)
        if style:
            paint_gradient(painter, paper, style)
        if not self._background_pixmap.isNull():
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(paper,self._background_pixmap,QRectF(self._background_pixmap.rect()))
            painter.restore()
        if style:
            paint_glows(painter, paper, style)
            paint_pattern(painter, paper, style, base_color(style, self.background))

    def paint_styled_background(self, painter, paper):
        """Blend, picture, light and pattern, kept as one picture at the size it is shown: a 4K
        frame of the show then costs one copy instead of thousands of fine lines."""
        target = painter.deviceTransform().mapRect(paper)
        width = max(1, min(7680, round(target.width())))
        height = max(1, min(7680, round(target.height())))
        key = (style_signature(self.background_style), QColor(self.background).rgba(), len(self.background_image),
               self.background_image[:64], width, height, self.slide_w, self.slide_h)
        # A few sizes are kept: the canvas, the glass backdrops and the thumbnails ask for their own.
        kept = self.__dict__.setdefault("_styled_backgrounds", OrderedDict())
        cached = kept.get(key)
        if cached is None:
            image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            layer = QPainter(image)
            layer.setRenderHint(QPainter.RenderHint.Antialiasing)
            layer.scale(width / self.slide_w, height / self.slide_h)
            self.paint_plain_background(layer, paper, self.background_style)
            layer.end()
            cached = kept[key] = image
            while len(kept) > 4:
                kept.popitem(last=False)
        kept.move_to_end(key)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(paper, cached)
        painter.restore()

    def glass_ground(self, shape):
        """Roughly the colour seen through a glass card: the slide's colour under its tint."""
        tint = QColor(shape.get("color", "#ffffff"))
        share = min(1.0, glass_settings(shape)["glass_tint"] / 100 * 1.6)
        ground = base_color(self.background_style, self.background) if self.background_style else QColor(self.background)
        return QColor(round(ground.red() + (tint.red() - ground.red()) * share),
                      round(ground.green() + (tint.green() - ground.green()) * share),
                      round(ground.blue() + (tint.blue() - ground.blue()) * share))

    def glass_backdrop(self, index, blur):
        """What lies behind item `index`, blurred: (image, slide rectangle). Kept until that changes,
        so dragging the card itself, or redrawing a 4K frame, costs nothing more."""
        key = (scene_signature(self.items[:index], self.background, self.background_style, self.background_image),
               round(blur), self.slide_w, self.slide_h)
        cached = self._glass_cache.get(index)
        if cached is not None and cached[0] == key:
            return cached[1]
        blur = max(1.0, blur * 2.2)        # the setting reads as a radius; this is the spread
        width = max(96, min(1280, round(self.slide_w * 10 / blur)))
        height = max(54, round(width * self.slide_h / self.slide_w))
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(self.background)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.scale(width / self.slide_w, height / self.slide_h)
        self.draw_scene(painter, False, upto=index, still=True)
        painter.end()
        backdrop = (blur_image(image, blur * width / self.slide_w), QRectF(0, 0, self.slide_w, self.slide_h))
        if len(self._glass_cache) > 24:
            self._glass_cache.clear()
        self._glass_cache[index] = (key, backdrop)
        return backdrop

    def editor_media_frame(self):
        for item in self.items:
            if not item.get("fit_video") and item is not self.trimmed:
                continue
            clip = self.motion.clips.get(trim.key(item))
            if clip and not clip.frame.isNull():
                from PySide6.QtCore import QBuffer,QIODevice
                frame = clip.frame
                if item.pop("fit_video",None) and (item["w"],item["h"])==(480,270):
                    size = frame.size().scaled(480,340,Qt.KeepAspectRatio)
                    item["w"],item["h"] = size.width(),size.height()
                buffer = QBuffer()
                buffer.open(QIODevice.WriteOnly)
                poster = clip.opening or frame.scaled(640,480,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                poster.save(buffer,"JPEG",82)
                item["poster"] = bytes(buffer.data().toBase64()).decode("ascii")
                self.image_cache[trim.key(item)] = poster
                if item is self.trimmed:
                    self.trimmed = None
        self.update()

    def trim_video(self,item,kept):
        """kept: [start, end], or None for the whole video."""
        self.push_history()
        item.pop("trim",None)
        if kept:
            item["trim"] = list(kept)
        self.trimmed = item                     # its picture for the slide list, PDF and PowerPoint comes with the first frame
        self.update()

    def play_animation(self, item, anim):
        """Play one animation of one object on its own (the editor trying it)."""
        from app.entrances import timing
        if anim is None:
            return self.play_shape_entrance(item)
        self.shape_animation.stop()
        self.shape_target, self.shape_target_anim = item, anim
        self._preview_sequence = False
        total = timing(item, anim)[2]
        self.entry_plan, self.entry_steps = {}, [total]
        self.shape_animation.setStartValue(0.0)
        self.shape_animation.setEndValue(float(total))
        self.shape_animation.setDuration(max(1, int(total)))
        self.shape_animation.start()

    def play_shape_entrance(self, target=None, step=0, chain_clicks=False):
        """Play the slide's entrances: one object (`target`, the editor trying an effect), or step
        `step` of the sequence (0 as the slide appears, then one per click in the show). With
        `chain_clicks` the whole sequence plays in one go, as the editor's preview."""
        from app.entrances import entry_duration, entry_plan
        self.shape_animation.stop()
        self.shape_target = target
        self.shape_target_anim = None
        self._preview_sequence = chain_clicks
        if target is not None:
            if not animated_shape(target):
                return
            total = entry_duration(target)
            self.entry_plan, self.entry_steps = {}, [total]
        else:
            self.entry_plan, self.entry_steps = entry_plan(self.items, chain_clicks)
            self.entry_step = step
            self.plan_triggers()
            total = self.entry_steps[step] if step < len(self.entry_steps) else 0
            if total <= 0:
                self._entry_finished()
                QWidget.update(self)
                return
        self.shape_animation.setStartValue(0.0)
        self.shape_animation.setEndValue(float(total))
        self.shape_animation.setDuration(max(1, int(total)))
        if self.get_ready is not None:
            self.get_ready()             # before the clock runs, or the beginning would be skipped
        self.shape_animation.start()

    def _entry_finished(self):
        if self._preview_sequence:      # the editor's preview: afterwards everything is simply there
            self._preview_sequence = False
            self.entry_plan, self.entry_steps, self.entry_step = {}, [0], None
            QWidget.update(self)

    def entry_click_steps(self):
        """How many presses the slide still holds back before the next slide."""
        if self.entry_step is None:
            return 0
        return max(0, len(self.entry_steps) - 1 - self.entry_step)

    def show_entry_step(self, step):
        """Jump to a step with everything up to it in place, no motion (going back in the show)."""
        from app.entrances import entry_plan
        self.shape_animation.stop()
        self.shape_target = None
        self.entry_plan, self.entry_steps = entry_plan(self.items)
        self.entry_step = max(0, min(step, len(self.entry_steps) - 1))
        self.plan_triggers()
        QWidget.update(self)

    def clear_entry_sequence(self):
        self.shape_animation.stop()
        self.shape_target = None
        self.entry_plan, self.entry_steps, self.entry_step = {}, [0], None
        self.forget_triggers()

    def entering(self):
        """Whether an animation of the slide runs right now."""
        return self.shape_animation.state() == QVariantAnimation.State.Running or self.triggers_running()

    def anim_progress(self, item, anim):
        """How far one of the object's other animations has played: None or 0 = not begun, 1 = over."""
        from app.entrances import timing
        clicked = self.trigger_progress(id(anim))
        if clicked is not None:
            return clicked
        clamp = lambda t: max(0.0, min(1.0, t))
        if self.entry_clock is not None:
            entry = self.entry_plan.get(id(anim))
            return None if entry is None else clamp((self.entry_clock - entry[1]) / entry[2])
        running = self.shape_animation.state() == QVariantAnimation.State.Running
        if self.shape_target is not None:
            if not running or anim is not getattr(self, "shape_target_anim", None):
                return None
            return clamp(self.shape_animation.currentValue() / max(1, timing(item, anim)[2]))
        if self.entry_step is None:
            return None
        entry = self.entry_plan.get(id(anim))
        if entry is None:
            return None
        step, start, duration = entry
        if step < self.entry_step:
            return 1.0
        if step > self.entry_step:
            return 0.0
        if not running:
            return 1.0
        return clamp((self.shape_animation.currentValue() - start) / duration)

    def entry_progress(self, item, show_selection=False):
        """None when the object is simply shown; otherwise how far it has come in (0 = not yet)."""
        if not animated_shape(item):
            return None
        clicked = self.trigger_progress(id(item))
        if clicked is not None:
            return clicked if clicked < 1 else None
        # Plain time, 0..1: each effect eases in its own way (app/animations.py).
        ease_out = lambda t: max(0.0, min(1.0, t))
        if self.entry_clock is not None:
            entry = self.entry_plan.get(id(item))
            return None if entry is None else ease_out((self.entry_clock - entry[1]) / entry[2])
        running = self.shape_animation.state() == QVariantAnimation.State.Running
        if self.shape_target is not None:
            if not running or item is not self.shape_target or getattr(self, "shape_target_anim", None) is not None:
                return None
            return ease_out(self.shape_animation.currentValue() / max(1, self.entry_steps[0]))
        if self.entry_step is None:
            return None
        entry = self.entry_plan.get(id(item))
        if entry is None:
            return None
        step, start, duration = entry
        if step < self.entry_step:
            return None
        if step > self.entry_step:
            return 0.0
        if not running:
            return None
        return ease_out((self.shape_animation.currentValue() - start) / duration)

    def update_entry_frame(self, progress):
        QWidget.update(self)

    def stop_entry_reveal(self):
        if self.entry_reveal.state() == QVariantAnimation.State.Running:
            self.entry_reveal.stop()
            self.update()

    def draw_live_ink(self, painter, area=None):
        """The line being drawn right now, in slide units; with an area, what may show inside it."""
        settings = self.pen_settings[self.draw_tool]
        painter.save()
        painter.setOpacity(settings["opacity"]/100)
        if self.live_ink is not None:
            painter.fillPath(self.live_ink.outline(area), QColor(settings["color"]))
        else:
            path = QPainterPath(self.ink_preview)
            done = self.ink_done
            path.addPath(ink_path(self.stroke_points[max(0, done):]))
            if self.draw_tool == "highlighter":
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
            # Only the area round the tip is repainted while drawing (see ink_tip_rect), so stroking
            # the whole line stays cheap however long it gets, and looks exactly as it will when saved.
            if self.draw_tool in ("pen", "brush", "highlighter"):
                painter.strokePath(path,QPen(settings["color"],settings["thickness"],Qt.PenStyle.SolidLine,
                                            Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            else:
                paint_stroke(painter, {"type": "stroke", "tool": self.draw_tool, **settings}, path)
        painter.restore()

    def ink_tip_rect(self, since, back=2):
        """The widget area a pen move changes: from the last finished span to the pointer."""
        points = self.stroke_points[max(0, since - back):]
        if not points:
            return QRect()
        settings = self.pen_settings[self.draw_tool]
        sx, sy = self.width() / self.slide_w, self.height() / self.slide_h
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        pad = settings["thickness"] * max(sx, sy) / 2 + 3
        return QRectF(min(xs) * sx - pad, min(ys) * sy - pad, (max(xs) - min(xs)) * sx + 2 * pad,
                      (max(ys) - min(ys)) * sy + 2 * pad).toAlignedRect()

    def ink_spacing(self):
        """About a screen pixel and a bit in slide units: closer pointer samples are only jitter."""
        return 1.2 * self.slide_w / max(1, self.width())

    def start_ink(self, x, y):
        self.ink_backdrop = None
        if self.entry_reveal.state() != QVariantAnimation.State.Running:
            # Everything under the pen stays put while drawing: paint it once, then only the new line.
            self.ink_backdrop = self.grab()
        self.ink_raw = [(x, y)]
        self.ink_steady = [(x, y)]
        self.ink_done = 0
        self.stroke_points = [(x, y)]
        self.ink_preview = QPainterPath(QPointF(x, y))
        self.ink_tip = QRect()       # where the tip was drawn last time
        self.live_ink = LiveInk(self.draw_tool, max(.5, float(self.pen_settings[self.draw_tool]["thickness"]))) \
            if self.draw_tool in SHAPED else None
        if self.live_ink is not None:
            self.live_ink.grow(self.stroke_points, 0)

    def add_ink(self, x, y):
        """A new pointer sample: evens it out (two passes of a 1-2-1 average, as steady_ink does) and
        grows the finished part of the curve, so each move only adds one short span."""
        raw = self.ink_raw
        last = raw[-1]
        if math.hypot(x - last[0], y - last[1]) < self.ink_spacing():
            self.stroke_points = self.ink_steady + raw[len(self.ink_steady):-1] + [(x, y)]
            return
        raw.append((x, y))
        count = len(raw)

        def first(index):
            if index == 0 or index == count - 1:
                return raw[index]
            a, b, c = raw[index - 1], raw[index], raw[index + 1]
            return ((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4)

        steady = self.ink_steady
        while len(steady) <= count - 3:
            index = len(steady)
            a, b, c = first(index - 1), first(index), first(index + 1)
            steady.append(((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4))
        # A span is final once the point after it is known.
        while self.ink_done + 2 < len(steady):
            index = self.ink_done
            spline_segment(self.ink_preview, steady[max(0, index - 1)], steady[index], steady[index + 1],
                           steady[index + 2])
            self.ink_done += 1
        self.stroke_points = steady + raw[len(steady):]

    def paintEvent(self, event):
        # What is being written in stands upright, frame and all, and turns back when that is done.
        item = self.edited_item
        turned = item.get("rotation") if item is not None else None
        if not turned:
            self.paint_slide(event)
            return
        item["rotation"] = 0
        try:
            self.paint_slide(event)
        finally:
            item["rotation"] = turned

    def paint_slide(self, event):
        if self.motion and not getattr(self,"media_suspended",False):
            self.motion.sync(self.items)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        backdrop = self.ink_backdrop
        if (self.stroke_points and self.draw_tool in PENS and backdrop is not None
                and backdrop.deviceIndependentSize().toSize() == self.size()):
            painter.drawPixmap(0, 0, backdrop)
            painter.scale(self.width() / self.slide_w, self.height() / self.slide_h)
            seen = event.rect()
            sx, sy = self.slide_w / self.width(), self.slide_h / self.height()
            self.draw_live_ink(painter, QRectF(seen.x() * sx - 2, seen.y() * sy - 2,
                                               seen.width() * sx + 4, seen.height() * sy + 4))
            painter.end()
            return

        if (self.erasing and getattr(self, "eraser_outline", None) and backdrop is not None
                and backdrop.deviceIndependentSize().toSize() == self.size()):
            painter.drawPixmap(0, 0, backdrop)
            painter.scale(self.width() / self.slide_w, self.height() / self.slide_h)
            self.draw_eraser_overlay(painter)
            painter.end()
            return

        painter.scale(
            self.width() / self.slide_w,
            self.height() / self.slide_h
        )

        revealing = self.entry_reveal.state() == QVariantAnimation.State.Running
        if revealing:
            remaining = 1.0 - self.entry_reveal.currentValue()
            scale = 1.0 - 0.01 * remaining
            painter.translate(self.slide_w / 2 * (1.0 - scale), self.slide_h / 2 * (1.0 - scale))
            painter.scale(scale, scale)
        seen = event.rect()
        if not revealing and self.entry_step is None and self.entry_clock is None and self.shape_target is None \
                and not seen.contains(self.rect()):
            sx, sy = self.slide_w / self.width(), self.slide_h / self.height()
            self.seen_area = QRectF(seen.x() * sx - 2, seen.y() * sy - 2, seen.width() * sx + 4, seen.height() * sy + 4)
        try:
            self.draw_scene(painter, True)
        finally:
            self.seen_area = None
        if self.held_by_others:
            self.draw_held(painter)
        self.paint_crop(painter)
        self.paint_area_drawn(painter)
        self.draw_comments(painter)
        if revealing:
            veil = QColor("#e4e5e8" if getattr(self.window(), "_theme_is_light", False) else "#18191c")
            veil.setAlphaF(0.16 * remaining)
            painter.fillRect(QRectF(0, 0, self.slide_w, self.slide_h), veil)
        self.draw_eraser_overlay(painter)
        if self.transfer and self.transfer["point"]:
            item = self.transfer["item"]
            painter.setOpacity(.78)
            painter.setPen(item["color"])
            self.text_layout(item).draw(painter,QPointF(*self.transfer["point"]))
            painter.setOpacity(1.)
        if self.resizing and 0 <= self.selected < len(self.items):
            painter.resetTransform()
            self.draw_resize_indicator(painter,self.items[self.selected])
        elif self.group_turn is not None:
            painter.resetTransform()
            self.draw_badge(painter, f"{round(self.group_turn['angle'])}°", getattr(self, "pointer_at", None))
        elif self.moving_objects():
            painter.resetTransform()
            box = self.moving_bounds()
            self.draw_badge(painter, f"X {round(box.left())}   Y {round(box.top())}", corner=self.moving_frame())
        painter.end()

    # ----- Custom Path: drawn on the slide as in PowerPoint ----------------------------------------
    # Drag to draw freehand, or click point after point and double-click (Enter, right-click) to
    # finish; Esc leaves it as it was and Backspace takes the last point back. The path starts at the
    # object's centre. Once drawn, its points can be dragged while the object is selected.
    def start_path_drawing(self, item, anim, done=None):
        self.finish_inline_edit()
        self.draw_tool = None
        self.path_draw = {"item": item, "anim": anim, "points": [(item["x"] + item["w"] / 2, item["y"] + item["h"] / 2)],
                          "done": done, "pressed": False, "hover": None, "dragged": 0}
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocus()
        self.update()

    def path_draw_press(self, event):
        draw = self.path_draw
        if event.button() == Qt.MouseButton.RightButton:
            self.finish_path_drawing()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        draw["points"].append(self.scene_position(event.position()))
        draw["pressed"] = True
        draw["dragged"] = 0
        self.update()

    def path_draw_move(self, event):
        point = self.scene_position(event.position())
        if self.path_grab is not None:
            anim, n, (cx, cy) = self.path_grab
            first = anim["points"][0]
            anim["points"][n] = [round(first[0] + (point[0] - cx) / self.slide_w, 5),
                                 round(first[1] + (point[1] - cy) / self.slide_h, 5)]
            self.update()
            return
        draw = self.path_draw
        draw["hover"] = point
        if draw["pressed"]:
            last = draw["points"][-1]
            if math.hypot(point[0] - last[0], point[1] - last[1]) >= 6:
                draw["points"].append(point)
                draw["dragged"] += 1
        self.update()

    def path_draw_release(self, event):
        if self.path_grab is not None:
            self.path_grab = None
            self.previewChanged.emit()
            self.update()
            return
        draw = self.path_draw
        draw["pressed"] = False
        if draw["dragged"] >= 4:
            self.finish_path_drawing()          # a freehand stroke is done when the button lets go

    def finish_path_drawing(self, cancel=False):
        draw, self.path_draw = self.path_draw, None
        self.unsetCursor()
        if draw is None:
            return
        points = _thin_path(draw["points"])
        made = not cancel and len(points) >= 2
        if made:
            self.push_history()
            x0, y0 = points[0]
            draw["anim"]["points"] = [[round((x - x0) / self.slide_w, 5), round((y - y0) / self.slide_h, 5)]
                                      for x, y in points]
        if draw["done"]:
            draw["done"](made)
        self.update()
        self.previewChanged.emit()

    def path_marks(self):
        """(item, anim, points on the slide) of the chosen objects' motion paths."""
        from app.animations import anims_of, path_points
        chosen = self.selection_group or ([self.selected] if 0 <= self.selected < len(self.items) else [])
        paper = QRectF(0, 0, self.slide_w, self.slide_h)
        marks = []
        for index in chosen:
            if not 0 <= index < len(self.items):
                continue
            item = self.items[index]
            cx, cy = item["x"] + item["w"] / 2, item["y"] + item["h"] / 2
            for anim in anims_of(item):
                if anim.get("class") == "path":
                    marks.append((item, anim, [(cx + x, cy + y) for x, y in path_points(anim, paper)]))
        return marks

    def grab_path_point(self, event):
        """A press on a point of a chosen object's Custom Path starts dragging that point."""
        if self.path_draw is not None or self.entry_step is not None:
            return False
        point = self.scene_position(event.position())
        reach = 9 * self.handle_unit()
        for item, anim, points in self.path_marks():
            if anim.get("effect") != "custom" or not anim.get("points"):
                continue
            for n, (x, y) in enumerate(points):
                if n and math.hypot(point[0] - x, point[1] - y) <= reach:
                    self.push_history()
                    self.path_grab = (anim, n, (item["x"] + item["w"] / 2, item["y"] + item["h"] / 2))
                    return True
        return False

    def paint_motion_paths(self, painter):
        """The chosen objects' motion paths, dashed, green where they start and red where they end
        (as PowerPoint shows them), and the path being drawn."""
        playing = self.entry_step is not None or self.shape_animation.state() == QVariantAnimation.State.Running
        draw = self.path_draw
        marks = [] if playing or draw is not None else self.path_marks()
        if not marks and draw is None:
            return
        unit = self.handle_unit()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        def trail(points, colour, dash=True):
            if len(points) < 2:
                return
            path = QPainterPath(QPointF(*points[0]))
            for x, y in points[1:]:
                path.lineTo(x, y)
            halo = QPen(QColor(255, 255, 255, 170), 4.2 * unit)
            halo.setCapStyle(Qt.PenCapStyle.RoundCap)
            halo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(halo)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            pen = QPen(colour, 1.8 * unit, Qt.PenStyle.DashLine if dash else Qt.PenStyle.SolidLine)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(path)
            (x1, y1), (x2, y2) = points[-2], points[-1]
            angle = math.atan2(y2 - y1, x2 - x1)
            tip = QPainterPath(QPointF(x2 + math.cos(angle) * 7 * unit, y2 + math.sin(angle) * 7 * unit))
            for turn in (2.4, -2.4):
                tip.lineTo(x2 + math.cos(angle + turn) * 7 * unit, y2 + math.sin(angle + turn) * 7 * unit)
            tip.closeSubpath()
            painter.setPen(QPen(QColor("#ffffff"), 1.2 * unit))
            painter.setBrush(QColor("#e5534b"))
            painter.drawPath(tip)

        def start(point):
            painter.setPen(QPen(QColor("#ffffff"), 1.2 * unit))
            painter.setBrush(QColor("#2ea043"))
            painter.drawEllipse(QPointF(*point), 5 * unit, 5 * unit)

        for item, anim, points in marks:
            trail(points, QColor("#3a3f48"))
            start(points[0])
            if anim.get("effect") == "custom":
                painter.setPen(QPen(QColor("#3a7bd5"), 1.2 * unit))
                painter.setBrush(QColor("#ffffff"))
                for x, y in points[1:-1]:
                    painter.drawEllipse(QPointF(x, y), 3.2 * unit, 3.2 * unit)
        if draw is not None:
            points = list(draw["points"])
            if draw["hover"] is not None and not draw["pressed"]:
                points.append(draw["hover"])
            trail(points, QColor("#3a7bd5"), dash=False)
            start(draw["points"][0])
        painter.restore()
        if draw is not None:
            painter.save()
            painter.resetTransform()
            # Top left, where no side panel covers it.
            self.draw_badge(painter, str(msg("Draw the path: drag, or click points · double-click or Enter to finish · Esc to cancel")),
                            QPointF(-6, -4))
            painter.restore()

    def resize_measure(self,item):
        if item.get("type")=="line":
            return line_path(item).length()
        if self.active_handle in ("n","s"):
            return item["h"]
        if self.active_handle in ("w","e"):
            return item["w"]
        return math.hypot(item["w"],item["h"])

    def draw_resize_indicator(self,painter,item):
        if self.active_handle == "rotate":
            angle = self.turn_shown if item.get("type") == "line" else plain_angle(float(item.get("rotation") or 0))
            self.draw_badge(painter, f"{round(angle)}°", getattr(self, "pointer_at", None))
            return
        percent = round(100*self.resize_measure(item)/max(.001,self.resize_reference))
        # Beside the handle being dragged, where the eyes already are.
        self.draw_badge(painter, f"{percent}%", getattr(self, "pointer_at", None))

    def draw_badge(self,painter,label,near=None,corner=None):
        font = painter.font()
        font.setPixelSize(15)
        font.setBold(True)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(label)+20
        badge = QRectF(self.width()-width-8,8,width,28)
        if near is not None:
            # Down and to the right of the pointer, flipped to the other side near the canvas edge.
            x = near.x() + 18 if near.x() + 18 + width <= self.width() - 4 else near.x() - 18 - width
            y = near.y() + 16 if near.y() + 16 + 28 <= self.height() - 4 else near.y() - 16 - 28
            badge = QRectF(max(4.0, x), max(4.0, y), width, 28)
        elif corner is not None:
            # Just outside the held object's top right corner, clear of its handle; near the slide's
            # edge it stays inside.
            x = corner.right() + 12
            if x + width > self.width() - 4:
                x = min(corner.right(), self.width() - 4) - width
            y = min(corner.top() - 38, self.height() - 32)
            badge = QRectF(max(4.0, x), max(4.0, y), width, 28)
        backdrop = self.background
        if self.background_image and not self._background_sample.isNull():
            sample = self._background_sample
            px = min(sample.width()-1,max(0,int(badge.center().x()*sample.width()/self.width())))
            py = min(sample.height()-1,max(0,int(badge.center().y()*sample.height()/self.height())))
            pixel = sample.pixelColor(px,py)
            alpha = pixel.alphaF()
            backdrop = QColor.fromRgbF(*(alpha*a+(1-alpha)*b for a,b in zip(pixel.getRgbF()[:3],backdrop.getRgbF()[:3])))
        ink = self._auto_text_color(backdrop)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(27,29,35,235) if ink.red() else QColor(249,249,251,235))
        painter.drawRoundedRect(badge,7,7)
        painter.setPen(ink)
        painter.drawText(badge,Qt.AlignmentFlag.AlignCenter,label)


    def drag_rules(self, event, dx, dy):
        """Shift keeps a drag on one axis; Alt moves freely, without snapping."""
        modifiers = event.modifiers() if hasattr(event, "modifiers") else Qt.KeyboardModifier.NoModifier
        lock_x = lock_y = False
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            if abs(dx) >= abs(dy):
                lock_y = True
            else:
                lock_x = True
        return lock_x, lock_y, bool(modifiers & Qt.KeyboardModifier.AltModifier)

    def draw_held(self, painter):
        """A frame round what a friend has in hand, with their name on it."""
        painter.save()
        painter.resetTransform()
        sx, sy = self.width() / self.slide_w, self.height() / self.slide_h
        font = QFont("Segoe UI")
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        named = set()
        for item in self.items:
            name = self.held_by_others.get(item.get("uid"))
            if name is None or item.get("hidden"):
                continue
            box = seen_box(item)
            box = QRectF(box.x() * sx, box.y() * sy, box.width() * sx, box.height() * sy).adjusted(-3, -3, 3, 3)
            painter.setPen(QPen(FRIEND, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(box)
            if name in named:
                continue                # one tag for all they hold
            named.add(name)
            words = painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 160)
            wide = painter.fontMetrics().horizontalAdvance(words) + 14
            top = box.top() - 21 if box.top() >= 21 else box.top() + 1
            tag = QRectF(max(0.0, min(box.left() - 1, self.width() - wide)), max(0.0, top), wide, 20)
            painter.fillRect(tag, FRIEND)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, words)
        painter.restore()

    def moving_objects(self):
        if self.dragging and self.drag_origin is None and 0 <= self.selected < len(self.items):
            return [self.items[self.selected]]
        if self.group_drag is not None and self.group_history:
            return [item for item, _, _ in self.group_drag[1]]
        return []

    def moving_bounds(self):
        box = QRectF()
        for item in self.moving_objects():
            box = box.united(QRectF(item["x"], item["y"], item["w"], item["h"]).normalized())
        return box

    def moving_frame(self):
        """Where the held objects are seen on the canvas; of one that is turned, the corner that is now
        nearest the top right."""
        held = self.moving_objects()
        box = self.moving_bounds()
        turn = item_turn(held[0]) if len(held) == 1 else None
        if turn is not None:
            corner = max((turn.map(point) for point in (box.topLeft(), box.topRight(), box.bottomLeft(),
                                                        box.bottomRight())), key=lambda point: point.x() - point.y())
            box = QRectF(corner, corner)
        sx, sy = self.width() / self.slide_w, self.height() / self.slide_h
        return QRectF(box.x() * sx, box.y() * sy, box.width() * sx, box.height() * sy)

    def guide_extent(self, orientation, coordinate):
        """Smart guides run between the objects that line up, not across the whole slide."""
        moving = self.moving_objects() or ([self.items[self.selected]] if 0 <= self.selected < len(self.items) else [])
        rects = [QRectF(o["x"], o["y"], o["w"], o["h"]).normalized() for o in moving]
        lined_up = False
        for item in self.items:
            if item in moving or item.get("hidden"):
                continue
            rect = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized()
            edges = ((rect.left(), rect.center().x(), rect.right()) if orientation == "v"
                     else (rect.top(), rect.center().y(), rect.bottom()))
            if any(abs(edge - coordinate) < 0.75 for edge in edges):
                rects.append(rect)
                lined_up = True
        if not lined_up or not rects:
            return 0, self.slide_w if orientation == "h" else self.slide_h
        if orientation == "v":
            return min(r.top() for r in rects) - 10, max(r.bottom() for r in rects) + 10
        return min(r.left() for r in rects) - 10, max(r.right() for r in rects) + 10

    def draw_measure(self, painter, center, value):
        """A small pill with a distance in slide pixels, drawn in slide coordinates."""
        painter.save()
        unit = self.slide_w / max(1, self.width())
        font = painter.font()
        font.setPixelSize(max(1, round(11 * unit)))
        font.setBold(True)
        painter.setFont(font)
        text = str(value)
        width = painter.fontMetrics().horizontalAdvance(text) + 12 * unit
        pill = QRectF(center.x() - width / 2, center.y() - 9 * unit, width, 18 * unit)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ed6745"))
        painter.drawRoundedRect(pill, 9 * unit, 9 * unit)
        painter.setPen(QColor("white"))
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def nudge_selection(self, dx, dy):
        indices = self.selection_group or self.members(self.selected)
        objects = [self.items[i] for i in indices if 0 <= i < len(self.items)]
        if not objects or any(o.get("locked") for o in objects):
            return False
        # A run of arrow presses is one undo step.
        now = time.monotonic()
        if now - getattr(self, "_last_nudge", 0) > 1.0:
            self.push_history()
        self._last_nudge = now
        for o in objects:
            o["x"] += dx
            o["y"] += dy
            o["_auto_base_x"] = o["x"]
        self.update()
        self.selectionChanged.emit(self.selected)
        return True

    def equal_gaps(self,item,x,y):
        excluded = set(self.selection_group)
        self.gap_guides = []
        result = []
        for axis,size,cross,depth,pos,perp in (("x","w","y","h",x,y),("y","h","x","w",y,x)):
            spans = [(o[axis],o[axis]+o[size],False) for i,o in enumerate(self.items)
                     if i not in excluded and o is not item and not o.get("hidden")
                     and o[cross]<perp+item[depth] and o[cross]+o[depth]>perp]
            spans.append((pos,pos+item[size],True))
            spans.sort()
            best = None
            for a,b,c in zip(spans,spans[1:],spans[2:]):
                if not (a[2] or b[2] or c[2]):
                    continue
                left,right = b[0]-a[1],c[0]-b[1]
                if min(left,right)<0:
                    continue
                delta = left-right if a[2] or c[2] else (right-left)/2
                if abs(delta)<=4 and (best is None or abs(delta)<abs(best[0])):
                    best = delta,(a,b,c)
            if best:
                delta,(a,b,c) = best
                pos += delta
                center = perp+item[depth]/2
                for first,second in ((a,b),(b,c)):
                    lo = first[1]+(delta if first[2] else 0)
                    hi = second[0]+(delta if second[2] else 0)
                    if hi>lo:
                        self.gap_guides.append((axis,lo,hi,center))
            result.append(pos)
        return result

    def add_layer_actions(self,menu,index):
        units = self.layer_units()
        index = next(i for i,unit in enumerate(units) if index in unit)
        last = len(units)-1
        for name,step in (("Bring to front",last-index),("Forward",1),("Backward",-1),("Send to back",-index)):
            if not step or not 0<=index+step<=last or (abs(step)==1 and name in ("Bring to front","Send to back")):
                continue
            action = menu.addAction(msg(name))
            action.triggered.connect(lambda checked=False,delta=step:self.move_layer(self.selected,delta))

    def open_item_menu(self,x,y,global_pos,index):
        from app.widgets.slide_menu import add_submenu, menu_colours, menu_icon
        menu = presentation_menu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        ink = menu_colours(self)["ink"]

        def add(kind, caption, callback, keys=None):
            action = menu.addAction(menu_icon(kind, ink), str(msg(caption)) + (f"\t{keys}" if keys else ""))
            action.triggered.connect(lambda _=False: callback())
            return action

        def inside(kind, caption):
            return add_submenu(menu, self, kind, msg(caption))

        if index < 0:
            shared = self.master_item_at(x, y)
            if shared is not None:
                # An object from the slide master: say so, and offer to take it away first.
                ref = shared.get("master_ref", "")
                heading = menu.addAction(msg("From the slide master"))
                heading.setEnabled(False)
                menu.addSeparator()
                remove = menu.addAction(menu_icon("delete", ink), str(msg("Remove from every slide")))
                edit = menu.addAction(msg("Edit slide master"))
                hide = menu.addAction(msg("Hide slide master on this slide"))
                choice = menu.exec(global_pos)
                action = {remove: "remove", edit: "edit", hide: "hide"}.get(choice) if choice is not None else None
                if action:
                    self.masterAction.emit(action, ref)
                return
            handler = getattr(self, "slide_menu_handler", None)
            if handler is not None:
                menu.deleteLater()
                handler(x, y, global_pos)       # the editor's own menu for the slide, with symbols
                return
            paste_here = menu.addAction(msg("Paste")) if self.can_paste() else None
            create = menu.addAction(msg("Create text"))
            background = menu.addAction(msg("Background color"))
            picture = menu.addAction(msg("Change background image" if self.background_image else "Background image"))
            remove_bg = menu.addAction(msg("Remove background image")) if self.background_image else None
            lock_all = unlock_all = None
            if self.items:
                menu.addSeparator()
                if not all(item.get("locked") for item in self.items):
                    lock_all = menu.addAction(menu_icon("lock", ink), str(msg("Lock all positions")))
                if any(item.get("locked") for item in self.items):
                    unlock_all = menu.addAction(menu_icon("unlock", ink), str(msg("Unlock all positions")))
            choice = menu.exec(global_pos)
            if choice is not None and choice in (lock_all, unlock_all):
                self.lock_all(choice == lock_all)
                return
            if paste_here is not None and choice==paste_here:
                self.paste_at(x,y)
                self.setFocus()
                return
            if remove_bg is not None and choice==remove_bg:
                self.push_history()
                self.background_image = ""
                self.update()
            if choice == picture:
                self.backgroundImageRequested.emit()
            if choice == background:
                self.backgroundRequested.emit()
            if choice == create:
                self.place_text(x,y)
            return
        item = self.items[index]
        self.draw_tool = None
        if index not in self.selection_group:
            self.set_selection(self.members(index))
        if not self.selection_group and item.get("type") == "table":
            from app.table_items import (add_col, add_row, cell_at, merge_cells, merge_of, normalize,
                                         remove_col, remove_row, unmerge)
            cell = cell_at(normalize(item), x, y) or (item["rows"] - 1, item["cols"] - 1)
            chosen = self.chosen_table_range(index)
            if not (chosen and chosen[0] <= cell[0] <= chosen[2] and chosen[1] <= cell[1] <= chosen[3]):
                self.table_cell, self.table_cell_end = (item, *cell), None
                chosen = self.chosen_table_range(index)
            row, col = cell
            if chosen and (chosen[0], chosen[1]) != (chosen[2], chosen[3]) and not item.get("locked"):
                add("merge", "Merge cells", lambda r=chosen: self.change_table(index, lambda t: merge_cells(t, *r)))
            if merge_of(item, row, col) and not item.get("locked"):
                add("unmerge", "Unmerge cells", lambda: self.change_table(index, lambda t: unmerge(t, row, col)))
            add("row-add", "Insert row below", lambda: self.change_table(index, lambda t: add_row(t, row + 1)))
            add("column-add", "Insert column right", lambda: self.change_table(index, lambda t: add_col(t, col + 1)))
            add("row-remove", "Delete row", lambda: self.change_table(index, lambda t: remove_row(t, row))).setEnabled(item["rows"] > 1)
            add("column-remove", "Delete column", lambda: self.change_table(index, lambda t: remove_col(t, col))).setEnabled(item["cols"] > 1)
            menu.addSeparator()
        if not self.selection_group and item.get("type") == "poll" and not item.get("locked"):
            add("edit", "Edit poll…", lambda: self.pollRequested.emit(index))
            menu.addSeparator()
        if not self.selection_group and item.get("web") and not item.get("locked") and self.edit_web is not None:
            add("edit", "Change the video…" if "video" in item["web"] else "Edit code", lambda: self.edit_web())
            menu.addSeparator()
        if not self.selection_group and item.get("type") == "code" and not item.get("locked"):
            add("edit", "Edit code", lambda: self.start_code_edit(index))
            menu.addSeparator()
        if not self.selection_group and item.get("countdown") and not item.get("locked"):
            add("clock", "Set the countdown…", lambda: self.countdownRequested.emit(index))
            menu.addSeparator()
        if "picture" in (item.get("diagram") or ()) and item.get("type") == "shape" and not item.get("locked"):
            add("image", "Add image", lambda: self.placeRequested.emit(index))
        if self.diagram_parts() and not item.get("locked"):
            add("edit", "Edit diagram", self.diagramRequested.emit)
            menu.addSeparator()
        if not self.selection_group and item.get("type") == "wheel" and not item.get("locked"):
            add("edit", "Edit names", lambda: self.wheelRequested.emit(index))
            menu.addSeparator()
        if not self.selection_group and item.get("type") == "cloud" and not item.get("locked"):
            add("edit", "Edit words", lambda: self.cloudRequested.emit(index))
            menu.addSeparator()
        if not self.selection_group and item.get("type") == "chart":
            add("edit", "Edit chart data", lambda: self.chartRequested.emit(index))
            if not item.get("locked"):
                from app.widgets.chart_picker import add_chart_grid
                add_chart_grid(inside("chart", "Chart type"), lambda kind: (menu.close(), self.change_chart_kind(kind)), self.chart_kind)
        if not self.selection_group and item.get("shape") == "icon":
            add("shape", "Change icon", self.iconRequested.emit)
        elif not self.selection_group and item.get("shape") == "formula":
            if not item.get("locked"):
                add("edit", "Edit formula", lambda: self.formulaRequested.emit(index))
        elif not self.selection_group and item.get("type") in ("shape","line"):
            submenu = inside("shape", "Change shape")
            if item["type"] == "shape":
                from app.widgets.shape_scroll import add_shape_tiles

                def become(name):
                    self.push_history()
                    item["shape"] = name
                    if name in ("circle","square"):
                        item["w"] = item["h"] = min(item["w"],item["h"])
                    menu.close()
                    self.update()
                submenu.shape_tiles = add_shape_tiles(submenu, become, item.get("shape"))
            for kind in () if item["type"] == "shape" else LINES:
                action = submenu.addAction(msg(kind.title()))
                def change(checked=False, name=kind):
                    self.push_history()
                    if item["type"]=="line":
                        nodes = line_nodes(item)
                        first,last = nodes[0],nodes[-1]
                        item.pop("nodes",None)
                        item.pop("tangents",None)
                        item.update(shape=name,x=first.x(),y=last.y(),w=last.x()-first.x(),h=first.y()-last.y())
                        store_line_nodes(item,line_nodes(item))
                    item["shape"] = name
                action.triggered.connect(change)
        if item.get("group"):
            add("ungroup", "Ungroup", lambda:self.group_selection(True))
        if not self.selection_group and item.get("model") and not item.get("locked"):
            from app.models import VIEWS
            views = inside("model", "View")
            for name, yaw, pitch in VIEWS:
                views.addAction(msg(name), lambda y=yaw, p=pitch: self.show_model_from(index, y, p))
        if not self.selection_group and item.get("type")=="image" and not item.get("model") and not item.get("camera") and not item.get("web"):
            def replace_image():
                path,_ = QFileDialog.getOpenFileName(self,msg("Replace image"),str(Path.home()),
                                                     msg("{0} (*.png *.jpg *.jpeg *.webp *.bmp)",msg("Images")))
                if path:
                    from app.limits import image_problem
                    problem = image_problem(path)
                    if problem:
                        QMessageBox.warning(self, msg("Replace image"), problem)
                        return
                    pix = QPixmap(path)
                    if pix.isNull():
                        QMessageBox.warning(self,msg("Replace image"),msg("This image could not be opened."))
                        return
                    self.push_history()
                    self.image_cache[path] = pix
                    item["path"] = path
                    for key in ("image_colors","poster","media_name","uncut","trim","slide_zoom"):     # they belong to the picture that was here
                        item.pop(key,None)
                    item.pop("crop",None)
            if trim.is_video(item) and not item.get("locked"):
                add("trim", "Trim video", lambda: self.trimRequested.emit(index))
            add("image", "Replace image", replace_image)
            if self.croppable(index) and Path(str(item.get("path", ""))).suffix.lower() not in VIDEO_SUFFIXES:
                self.fill_crop_menu(inside("crop", "Crop"), index)
                from app.widgets.cutout_window import apply, available, remove_background
                if available():
                    add("cutout", "Remove background", lambda: remove_background(self, index))
                if item.get("uncut"):
                    add("restore", "Restore background", lambda: apply(self, item, None))
        if not self.selection_group and item.get("type","text")=="text":
            keys = ("font","font_family","color","bold","italic","underline","strikeout","alignment",
                    "opacity","letter_spacing","line_spacing")
            def copy_style():
                self.copied_style = {k:item[k] for k in keys if k in item}
                self.copied_style.update(font_weight=item.get("font_weight",400),outline_width=item.get("outline_width",0),outline_color=item.get("outline_color","#2a2d31"))
            def paste_style():
                self.push_history()
                item.update(self.copied_style)
                item["h"] = max(item["h"],self.required_text_height(item))
            add("format-copy", "Copy formatting", copy_style)
            if getattr(self,"copied_style",None):
                add("format-paste", "Paste formatting", paste_style)
        if menu.actions() and not menu.actions()[-1].isSeparator():
            menu.addSeparator()
        if self.pair_host is not None:
            from app.window.morph_pairs import add_to_menu
            add_to_menu(self.pair_host, self, menu, index, add, inside)
            if menu.actions() and not menu.actions()[-1].isSeparator():
                menu.addSeparator()
        if self.turn_targets(index):
            turns = inside("rotate", "Rotate")
            for kind, caption, angle in (("rotate", "Right 90°", 90), ("rotate-left", "Left 90°", -90)):
                turns.addAction(menu_icon(kind, ink), msg(caption), lambda by=angle: self.turn_by(by, index))
            if any(self.items[i].get("rotation") for i in self.turn_targets(index)):
                turns.addAction(menu_icon("upright", ink), msg("Set upright"), lambda: self.turn_upright(index))
        if len(self.items)>1:
            self.add_layer_actions(inside("layers", "Layers"),index)
        locked = any(self.items[i].get("locked") for i in self.lock_targets(index))
        add("unlock" if locked else "lock", "Unlock position" if locked else "Lock position",
            lambda: self.toggle_item_lock(index))
        carried = self.movable_targets(index)
        if carried:
            carry = menu.addAction(msg("Can be moved in the show"))
            carry.setCheckable(True)
            carry.setChecked(all(self.items[i].get("movable") for i in carried))
            carry.triggered.connect(lambda on: self.set_movable(carried, on))
        from app.slide_links import valid_link
        linked = valid_link(item.get("link"))
        add("link", "Edit link…" if linked else "Add link…", lambda: self.linkRequested.emit(index))
        if item.get("slide_zoom") and (item.get("link") or {}).get("kind") == "slide":
            stay = menu.addAction(msg("Come back here afterwards"))
            stay.setCheckable(True)
            stay.setChecked(item["slide_zoom"].get("back", True))

            def turn_back(on, target=item):
                self.push_history()
                target["slide_zoom"] = {**target["slide_zoom"], "back": on}
                self.previewChanged.emit()
            stay.triggered.connect(turn_back)
        if linked:
            add("link-off", "Remove link", lambda: self.set_link(index, {}))
        if self.pair_host is not None and not self.selection_group and not item.get("from_master"):
            add("speech", "Add comment", self.commentRequested.emit)
        menu.addSeparator()
        add("copy", "Copy", self.copy_selected, "Ctrl+C")
        add("cut", "Cut", self.cut_selected, "Ctrl+X")
        paste = add("paste", "Paste", lambda: self.paste_at(x+18,y+18), "Ctrl+V")
        paste.setEnabled(self.can_paste())
        add("duplicate", "Duplicate", self.duplicate_selected, "Ctrl+D")
        add("delete", "Delete", self.delete_selected, "Del")
        menu.exec(global_pos)
        self.selectionChanged.emit(self.selected)
        self.update()

    def eraser_mode(self):
        mode = self.pen_settings["eraser"].get("mode", "stroke")
        return mode if mode in ("area", "rub", "stroke") else "stroke"

    def start_erase(self, x, y):
        self.erasing = True
        self.eraser_recorded = False
        mode = self.eraser_mode()
        if mode == "area":
            self.ink_backdrop = self.grab()     # nothing changes under the line until the hand lets go
            self.eraser_outline = [(x, y)]
        else:
            self.eraser_last = (x, y)
            self.rub_to(x, y, mode == "stroke")

    def continue_erase(self, x, y):
        mode = self.eraser_mode()
        if mode == "area":
            outline = getattr(self, "eraser_outline", None)
            if outline is not None and (not outline or math.hypot(x - outline[-1][0], y - outline[-1][1]) >= 2):
                outline.append((x, y))
                xs, ys = [px for px, _ in outline], [py for _, py in outline]
                self.show_area(QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))).adjusted(-3, -3, 3, 3))
        else:
            self.rub_to(x, y, mode == "stroke")

    def finish_erase(self):
        self.erasing = False
        if self.eraser_recorded:
            self.selectionChanged.emit(-1)      # once, when the hand lets go: the panels follow it
        outline = getattr(self, "eraser_outline", None)
        self.eraser_outline = self.ink_backdrop = None
        if outline and len(outline) >= 3:
            from app.ink_erase import erase, inside_area
            gone = inside_area(outline)
            before = list(self.items)
            if erase(self.items, lambda item: gone, self.layer_locked):
                # The history step holds the slide as it was before the area went.
                current, self.items = self.items, before
                self.push_history()
                self.items = current
                self.selectionChanged.emit(-1)
        self.update()

    def rub_to(self, x, y, whole=False):
        """The rubbing eraser: ink under its path from the last spot to (x, y) goes. With `whole` it is the
        line eraser: every line the path crosses goes altogether, however fast the hand went."""
        from app.ink_erase import bent, erase, near_segment
        start = getattr(self, "eraser_last", None) or (x, y)
        self.eraser_last = (x, y)
        size, before = float(self.pen_settings["eraser"]["thickness"]), list(self.items)

        def gone(item):
            return near_segment(start, (x, y), (size + float(item.get("thickness", 3))) / 2)
        if erase(self.items, gone, self.layer_locked, whole):
            if not self.eraser_recorded:
                current, self.items = self.items, before
                self.push_history()
                self.items = current
                self.eraser_recorded = True
                self.selected, self.selection_group = -1, []        # numbers of objects that may be gone
            kept = {id(item) for item in self.items}
            self.show_rubbed([(item, seen_box(item) if whole else QRectF(QPointF(*bent(item, gone(item))[:2]),
                                                                         QPointF(*bent(item, gone(item))[2:])))
                              for item in before if id(item) not in kept])
        self.move_eraser_ring((x, y))

    def move_eraser_ring(self, spot):
        """The rubbing eraser's outline follows the pointer; only where it was and is gets painted."""
        if self.eraser_mode() == "rub":
            for place in (getattr(self, "eraser_hover", None), spot):
                if place is not None:
                    reach = float(self.pen_settings["eraser"]["thickness"]) / 2 + 3
                    self.show_area(QRectF(place[0] - reach, place[1] - reach, 2 * reach, 2 * reach))
        self.eraser_hover = spot

    def show_area(self, area):
        sx, sy = self.width() / self.slide_w, self.height() / self.slide_h
        self.update(QRectF(area.x() * sx, area.y() * sy, area.width() * sx, area.height() * sy)
                    .toAlignedRect().adjusted(-2, -2, 2, 2))

    def show_rubbed(self, changed):
        """Paints the places of the lines that changed, not the whole slide."""
        if any(item.get("fill_style") == "glass" for item in self.items):
            self.update()               # glass blurs what lies under it, further than the line itself
            return
        for item, box in changed:
            room = float(item.get("thickness", 3)) + 2
            self.show_area(box.adjusted(-room, -room, room, room))

    def draw_eraser_overlay(self, painter):
        if self.draw_tool != "eraser":
            return
        outline = getattr(self, "eraser_outline", None)
        accent = QColor("#798188")
        if outline and len(outline) > 1:
            fill = QColor(accent)
            fill.setAlpha(36)
            path = QPainterPath(QPointF(*outline[0]))
            for point in outline[1:]:
                path.lineTo(*point)
            path.closeSubpath()
            painter.fillPath(path, fill)
            pen = QPen(accent, 1.6 * self.slide_w / max(1, self.width()), Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawPath(path)
            return
        hover = getattr(self, "eraser_hover", None)
        if hover is not None and self.eraser_mode() == "rub":
            reach = float(self.pen_settings["eraser"]["thickness"]) / 2
            painter.setBrush(QColor(255, 255, 255, 70))
            painter.setPen(QPen(QColor(90, 90, 100, 200), 1.2 * self.slide_w / max(1, self.width())))
            painter.drawEllipse(QPointF(*hover), reach, reach)

    def drop_untouched_text(self, event):
        """A new box in which nothing was written goes when the slide is clicked beside it."""
        fresh, self.fresh_text = self.fresh_text, None
        if fresh is None or not any(item is fresh[0] for item in self.items) or len(self.undo_stack) != fresh[2]:
            return
        item, before, _steps = fresh
        x, y = self.scene_position(event.position())
        if (item != before or self.hit_resize_handle(item, x, y)
                or QRectF(item["x"], item["y"], item["w"], item["h"]).contains(x, y)):
            self.fresh_text = fresh
            return
        self.finish_inline_edit()
        self.items = [other for other in self.items if other is not item]
        self.selected = self.hovered = -1
        if self.undo_stack:
            self.undo_stack.pop()                    # as if it had never been put there
        self.update()
        self.selectionChanged.emit(-1)

    def place_text(self,x,y,wide=0):
        self.placing_text = False
        self.unsetCursor()
        # Zoomed in, a new text box comes in at a size that looks normal at that zoom, not a giant one.
        zoom = max(1.0, float(getattr(self.parentWidget(), "zoom", 1.0) or 1.0))
        family, size = self.new_text
        width, height, size = 220 / zoom, max(60, size * 5 / 3) / zoom, max(4, round(size / zoom))
        drawn = wide >= 40 / zoom
        if drawn:
            width = wide
        x,y = max(0,min(self.slide_w-width,x)),max(0,min(self.slide_h-height,y))
        point = QPoint(round(x*self.width()/self.slide_w),round(y*self.height()/self.slide_h))
        sample = self.grab(QRect(point,QSize(1,1))).toImage()
        self.add_text(str(msg("New text")),x,y,width,height,size)
        item = self.items[self.selected]
        item["font_family"] = family
        if not sample.isNull():
            item["color"] = self._auto_text_color(sample.pixelColor(0,0))
        if not drawn:
            item["_grows"] = width                   # it widens with the words until it is given a width by hand
        self.start_inline_edit(item,point,new=True)
        self.inline_editor.selectAll()
        self.fresh_text = (item, dict(item), len(self.undo_stack))

    def mousePressEvent(self, event):
        if self.trigger_pick is not None:
            self.trigger_pick_press(event)
            return
        if self.path_draw is not None:
            self.path_draw_press(event)
            return
        if self.crop_press(event):
            return
        if event.button() == Qt.MouseButton.LeftButton and not self.draw_tool and self.grab_path_point(event):
            return
        if not self.draw_tool and self.pair_tag_press(event):
            return
        if self.comment_press(event):
            return
        self.stop_entry_reveal()
        self.pending_text_edit = None
        self.drop_untouched_text(event)
        self.finish_inline_edit()
        if event.button() == Qt.MouseButton.LeftButton and not self.draw_tool:
            # A click on a table chooses the cell under it: the panel's row, column and colour act on it.
            point = self.scene_position(event.position())
            hit = self.pressed_item(*point)
            if 0 <= hit < len(self.items) and self.items[hit].get("type") == "table":
                # The first click takes the whole table; a click on the chosen table picks a cell,
                # Shift+click picks every cell from there to the one clicked.
                from app.table_items import cell_at, normalize
                cell = cell_at(normalize(self.items[hit]), *point) if hit == self.selected else None
                if (cell and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                        and self.chosen_table_cell(hit) is not None):
                    self.table_cell_end = (self.items[hit], *cell)
                else:
                    self.table_cell = (self.items[hit], *cell) if cell else None
                    self.table_cell_end = None
        if 0<=self.selected<len(self.items) and self.layer_locked(self.selected):
            self.release_selection()
        self.drag_origin = None
        x, y = self.scene_position(event.position())
        if self.area_press(event, x, y):
            return
        if self.placing_text and event.button()==Qt.LeftButton:
            # A click puts the box there; pulled open instead, it is as wide as what was drawn.
            self.placing_text = False
            self.area_wanted = lambda box: self.place_text(*box[:3])
            self.area_from = self.area_to = (x,y)
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.placing_text = False
            self.open_item_menu(x,y,event.globalPosition().toPoint(),self.item_at_point(x,y,locked=True))
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.draw_tool:
            if self.draw_tool == "text highlight":
                # Drag over writing like a marker: the letters passed over get a highlight.
                self.start_text_mark(x,y)
                return
            if self.draw_tool == "eraser":
                self.start_erase(x,y)
            else:
                self.start_ink(x,y)
            return

        hit = self.item_at_point(x,y)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.toggle_selection(hit)
            return
        hit = self.pressed_item(x,y)
        if self.selection_group and not any(self.items[i].get("locked") for i in self.selection_group):
            if self.hits_group_turn(x, y):
                self.start_group_turn(x, y)
                return
            box = self.selection_bounds()
            for corner,anchor in ((box.topLeft(),box.bottomRight()),(box.bottomLeft(),box.topRight()),
                                  (box.topRight(),box.bottomLeft()),(box.bottomRight(),box.topLeft())):
                if (corner-QPointF(x,y)).manhattanLength()<(24 if self.by_finger else 12)*self.handle_unit():
                    self.push_history()
                    self.group_resize = anchor,corner-anchor,[(self.items[i],dict(self.items[i])) for i in self.selection_group]
                    return
        if hit>=0 and self.items[hit].get("group") and hit not in self.selection_group:
            self.set_selection(self.members(hit))
        if len(self.selection_group)>1 and hit in self.selection_group:
            if any(self.items[i].get("locked") for i in self.selection_group):
                return
            self.group_bounds_start = self.selection_bounds()
            self.group_drag = (QPointF(x,y),[(self.items[i],self.items[i]["x"],self.items[i]["y"])
                                              for i in self.selection_group if not self.items[i].get("locked")])
            self.group_history = False
            return
        if not self.selection_group and 0 <= self.selected < len(self.items):
            item = self.items[self.selected]
            if self.grab_model(item, x, y, event.position()):
                return
            handle = self.hit_resize_handle(item, x, y)

            if handle:
                self.push_history()
                self.resizing = True
                self.active_handle = handle
                self.resize_reference = self.resize_measure(item)
                self.update()
                self.turn_base = dict(item)
                self.turn_shown = 0
                if item.get("type")=="line":
                    self.line_grip = None
                    self.line_grip = self.line_grip_start = self.line_turn_handle(item)
                    self.drag_nodes = line_nodes(item)
                    if item["shape"]=="curve":
                        saved = item.get("tangents")
                        self.drag_tangents = ([QPointF(x*item["w"],y*item["h"]) for x,y in saved]
                                              if saved else curve_tangents(self.drag_nodes))
                self.resize_start = (
                    item["x"], item["y"], item["w"],
                    item["h"], item["font"]
                )
                self.resize_thickness = item.get("thickness")
                self.snug_text = item.get("type", "text") == "text" and abs(item["h"] - self.required_text_height(item)) <= 2
                self.resize_mouse_start = (x, y)
                self.setCursor(self.resize_cursor(handle))
                return
            boundary = self.table_boundary(x, y)
            if boundary:
                self.start_table_line_drag(boundary)
                return

        if self.held_at_point(x, y) < 0:
            self.layer_target = None
            self.selected = self.item_at_point(x, y)
        self.guides = []
        if self.selected < 0:
            self.marquee_start = QPointF(x,y)
            self.marquee_rect = QRectF(self.marquee_start,self.marquee_start)
            self.setFocus()
        if self.selected >= 0:
            item = self.items[self.selected]
            self.drag_origin = event.position().toPoint()
            self.dragging = True
            self.drag_offset = (x - item["x"], y - item["y"])
            self.drag_source_pos = (item["x"],item["y"])

        self.update()
        self.selectionChanged.emit(self.selected)

    def track_slide_hover(self,event):
        host = self.window()
        if not hasattr(host,"slide_strip"):
            return False
        strip = host.slide_strip
        point = strip.viewport().mapFromGlobal(event.globalPosition().toPoint())
        row = strip.indexAt(point).row() if strip.viewport().rect().contains(point) else -1
        if row!=self.transfer_row:
            self.hover_slide.stop()
            self.transfer_row = row
            if row>=0 and row!=host.design_index:
                self.hover_slide.start()
        if self.transfer:
            x,y = self.scene_position(event.position())
            self.transfer["point"] = (x-self.drag_offset[0],y-self.drag_offset[1])
            self.update()
        return row>=0 or bool(self.transfer)

    def visit_drag_slide(self):
        host = self.window()
        row = self.transfer_row
        if row<0 or row==host.design_index or not (self.dragging or self.transfer):
            return
        if not self.transfer:
            item = self.items[self.selected]
            item["x"],item["y"] = self.drag_source_pos
            index = next(i for i,obj in enumerate(self.saved_items()) if obj is item)
            self.transfer = {"source":host.design_index,"index":index,"item":dict(item),"point":None}
        self.transfer["point"] = None
        host.slide_strip.setCurrentRow(row)

    def finish_slide_drag(self,point=None):
        transfer,self.transfer = self.transfer,None
        self.hover_slide.stop()
        self.transfer_row = -1
        host = self.window()
        source,index = transfer["source"],transfer["index"]
        if point is None or not self.rect().contains(point):
            host.slide_strip.setCurrentRow(source)
            self.update()
            return
        x,y = self.scene_position(QPointF(point))
        if source==host.design_index:
            self.push_history()
            item = self.items[index]
        else:
            original = host.design_pages[source]
            host.record_page_edit(original)
            item = original["items"].pop(index)
            original["selection"] = -1
            self.push_history()
            self.items.append(item)
            index = len(self.items)-1
            thumb = host.render_design_page(original,128,72)
            host.slide_strip.item(source).setIcon(QIcon(QPixmap.fromImage(thumb)))
        item["x"],item["y"] = x-self.drag_offset[0],y-self.drag_offset[1]
        item["_auto_base_x"] = item["x"]
        self.set_selection([index])
        host.capture_design_page()
        host.update_current_thumbnail()

    def mouseMoveEvent(self, event):
        self.pointer_at = event.position()
        if self.trigger_pick is not None:
            self.trigger_pick_move(event)
            return
        if self.path_draw is not None or self.path_grab is not None:
            self.path_draw_move(event)
            return
        if self.area_move(event):
            return
        if self.crop_move(event):
            return
        if (self.transfer or (self.dragging and self.selected>=0 and not self.items[self.selected].get("group")
                              and self.items[self.selected].get("type")=="text")) and self.track_slide_hover(event):
            return
        if self.pending_text_edit:
            _,_,origin,_ = self.pending_text_edit
            if (event.position().toPoint()-origin).manhattanLength()>=QApplication.startDragDistance():
                self.pending_text_edit = None
        x, y = self.scene_position(event.position())

        if getattr(self, "table_line_drag", None):
            if 0 <= self.selected < len(self.items):
                from app.table_items import drag_boundary
                kind, line = self.table_line_drag
                drag_boundary(self.items[self.selected], kind, line, x if kind == "col" else y)
                self.update()
            return
        if self.marquee_start is not None:
            self.update_marquee(x,y)
            return
        if self.orbit is not None:
            self.pull_model(event.position())
            return
        if self.group_turn is not None:
            self.move_group_turn(x, y, bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        if self.group_resize is not None:
            anchor,vector,objects = self.group_resize
            ratio = max(.03,QPointF.dotProduct(QPointF(x,y)-anchor,vector)/max(1,QPointF.dotProduct(vector,vector)))
            for obj,base in objects:
                obj.update(x=anchor.x()+(base["x"]-anchor.x())*ratio,y=anchor.y()+(base["y"]-anchor.y())*ratio,
                           w=base["w"]*ratio,h=base["h"]*ratio,font=max(1,round(base.get("font",36)*ratio)))
                if "thickness" in base:
                    obj["thickness"] = base["thickness"]*ratio
                obj["_auto_base_x"],obj["_auto_base_w"] = obj["x"],obj["w"]
            self.update()
            return
        if self.group_drag is not None:
            origin, members = self.group_drag
            delta = QPointF(x,y)-origin
            if not self.group_history:
                if delta.manhattanLength()<3 or not members:
                    return
                self.push_history()
                self.group_history = True
            box = self.group_bounds_start
            lock_x, lock_y, free = self.drag_rules(event, delta.x(), delta.y())
            delta = QPointF(0 if lock_x else delta.x(), 0 if lock_y else delta.y())
            self.gap_guides = []
            if free:
                self.guides = []
            else:
                xs,ys = self.get_snap_targets(self.selected)
                sx,gx = (box.left(),None) if lock_x else self.snap_axis(box.left()+delta.x(),box.width(),xs)
                sy,gy = (box.top(),None) if lock_y else self.snap_axis(box.top()+delta.y(),box.height(),ys)
                ex,ey = self.equal_gaps({"w":box.width(),"h":box.height()},sx,sy)
                sx,sy = (sx if lock_x else ex),(sy if lock_y else ey)
                delta = QPointF(sx-box.left(),sy-box.top())
                self.guides = [(axis,value) for axis,value in (("v",gx),("h",gy)) if value is not None]
            for item,px,py in members:
                item["x"],item["y"] = px+delta.x(),py+delta.y()
                item["_auto_base_x"] = item["x"]
            self.update()
            return
        if self.text_mark is not None:
            self.update_text_mark(x,y)
            return
        if self.stroke_points:
            since = self.ink_done
            self.add_ink(x,y)
            if self.live_ink is not None:
                self.live_ink.grow(self.stroke_points, len(self.ink_steady))
            if self.ink_backdrop is not None:
                # Only around the tip: the rest of the slide and the finished line stay as they are.
                if self.live_ink is not None:
                    sx, sy = self.width() / self.slide_w, self.height() / self.slide_h
                    box = self.live_ink.tip_bounds()
                    tip = QRectF(box.x() * sx, box.y() * sy, box.width() * sx, box.height() * sy).toAlignedRect()
                else:
                    tip = self.ink_tip_rect(since, 2 if self.draw_tool in ("pen", "brush", "highlighter") else 5)
                self.update(tip.united(self.ink_tip))
                self.ink_tip = tip
            else:
                self.update()
            return
        if self.erasing:
            self.continue_erase(x,y)
            return
        if self.area_wanted:
            self.setCursor(Qt.CursorShape.CrossCursor)
            return
        if self.placing_text:
            self.setCursor(Qt.IBeamCursor)
            return
        if self.draw_tool:
            self.setCursor(Qt.CursorShape.CrossCursor)
            if self.draw_tool == "eraser" and self.eraser_mode() == "rub":
                self.move_eraser_ring((x, y))
            return
        if self.dragging and 0 <= self.selected < len(self.items):
            item = self.items[self.selected]

            if item.get("locked"):
                return
            if self.drag_origin is not None:
                if (event.position().toPoint() - self.drag_origin).manhattanLength() < QApplication.startDragDistance():
                    return
                self.push_history()
                self.drag_origin = None
            proposed_x = x - self.drag_offset[0]
            proposed_y = y - self.drag_offset[1]
            start_x, start_y = getattr(self, "drag_source_pos", (item["x"], item["y"]))
            lock_x, lock_y, free = self.drag_rules(event, proposed_x - start_x, proposed_y - start_y)
            if lock_x:
                proposed_x = start_x
            if lock_y:
                proposed_y = start_y

            self.guides = []
            self.gap_guides = []
            if free:
                item["x"], item["y"] = proposed_x, proposed_y
                self.update()
                return
            x_targets, y_targets = self.get_snap_targets(self.selected)
            snapped_x, vertical_guide = (proposed_x, None) if lock_x else self.snap_axis(
                proposed_x, item["w"], x_targets
            )
            snapped_y, horizontal_guide = (proposed_y, None) if lock_y else self.snap_axis(
                proposed_y, item["h"], y_targets
            )

            gap_x, gap_y = self.equal_gaps(item,snapped_x,snapped_y)
            item["x"] = snapped_x if lock_x else gap_x
            item["y"] = snapped_y if lock_y else gap_y

            if vertical_guide is not None:
                self.guides.append(("v", vertical_guide))
            if horizontal_guide is not None:
                self.guides.append(("h", horizontal_guide))
            self.update()

        elif (
            self.resizing
            and self.resize_start is not None
            and 0 <= self.selected < len(self.items)
        ):
            item = self.items[self.selected]

            if item.get("type")=="line" and self.active_handle == "rotate":
                self.turn_line(item, x, y, bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
                self.update()
                self.selectionChanged.emit(self.selected)
                return
            if item.get("type")=="line":
                points = self.drag_nodes.copy()
                i = int(self.active_handle[4:])
                dx,dy = x-self.resize_mouse_start[0],y-self.resize_mouse_start[1]
                points[i] = points[i] + QPointF(dx,dy)
                if item["shape"]=="elbow":
                    # Keep the end segments level and the middle one upright, in the line's own (turned) frame.
                    ends = self.drag_nodes[1] - self.drag_nodes[0]
                    tilt = math.degrees(math.atan2(ends.y(), ends.x())) if math.hypot(ends.x(), ends.y()) > .5 else 0
                    points = [QTransform().rotate(-tilt).map(p) for p in points]
                    if i in (0,3):
                        points[1 if i==0 else 2] = QPointF(points[1 if i==0 else 2].x(),points[i].y())
                    else:
                        points[3-i] = QPointF(points[i].x(),points[3-i].y())
                        end = 0 if i==1 else 3
                        points[end] = QPointF(points[end].x(),points[i].y())
                    points = [QTransform().rotate(tilt).map(p) for p in points]
                store_line_nodes(item,points)
                if item["shape"]=="curve":
                    item["tangents"] = [(t.x()/item["w"],t.y()/item["h"]) for t in self.drag_tangents]
                self.update()
                self.selectionChanged.emit(self.selected)
                return
            sx, sy, sw, sh = self.resize_start[:4]
            start_centre = QPointF(sx + sw / 2, sy + sh / 2)
            if self.active_handle == "rotate":
                angle = math.degrees(math.atan2(y - start_centre.y(), x - start_centre.x())) + 90
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    angle = round(angle / 15) * 15
                else:
                    nearest = round(angle / 90) * 90
                    if abs(angle - nearest) < 3:
                        angle = nearest
                angle = (angle + 180) % 360 - 180
                item["rotation"] = 0 if abs(angle) < 0.05 else round(angle, 1)
                self.update()
                self.selectionChanged.emit(self.selected)
                return
            self.free_resize = (item.get("type") in ("image", "shape") and not item.get("model")
                                and bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            angle = float(item.get("rotation", 0) or 0) if item.get("type") != "line" else 0
            if angle:
                # Resize in the shape's own frame, then keep the opposite side where it was on the slide.
                back = QTransform().translate(start_centre.x(), start_centre.y()).rotate(-angle).translate(
                    -start_centre.x(), -start_centre.y())
                local = back.map(QPointF(x, y))
                local_start = back.map(QPointF(*self.resize_mouse_start))
                nx, ny, nw, nh, nf = self.calculate_resized_geometry(
                    self.resize_start, self.active_handle, local.x(), local.y(), local_start.toTuple())
                resize_guides = []
            else:
                geometry = self.calculate_resized_geometry(
                    self.resize_start,
                    self.active_handle,
                    x, y,
                    self.resize_mouse_start
                )
                nx, ny, nw, nh, nf, resize_guides = self.snap_resized_geometry(
                    self.resize_start, self.active_handle, geometry
                )

            if item.get("shape") in ("square","circle") and (self.free_resize or self.active_handle in ("n","s","e","w")):
                # Pulled by one side, only that side moves: the square becomes a rectangle, the circle an ellipse.
                if abs(nw - nh) > 0.5:
                    item["shape"] = "rectangle" if item["shape"] == "square" else "ellipse"
            elif item.get("shape") in ("square","circle"):
                side = nh if self.active_handle in ("n","s") else nw
                if "n" in self.active_handle:
                    ny = self.resize_start[1] + self.resize_start[3] - side
                if "w" in self.active_handle:
                    nx = self.resize_start[0] + self.resize_start[2] - side
                nw = nh = side
            if item.get("countdown"):
                # A countdown grows as a whole from any side: its box always fits its digits.
                x0, y0, w0, h0, f0 = self.resize_start
                size = nh / h0 if self.active_handle in ("n", "s") else nw / w0
                nf = max(8, min(1000, round(f0 * size)))
                nw, nh = w0 * nf / f0, h0 * nf / f0
                nx = x0 + (w0 - nw) * (1 if "w" in self.active_handle else 0 if "e" in self.active_handle else .5)
                ny = y0 + (h0 - nh) * (1 if "n" in self.active_handle else 0 if "s" in self.active_handle else .5)
            words = item.get("type", "text") == "text" and not item.get("countdown")
            if words:
                item.pop("_grows", None)
                now = {**item, "w": nw, "font": nf}
                if self.active_handle in ("n", "s"):
                    fitted = max(nh, self.tight_text_height(now))
                elif self.snug_text:
                    fitted = self.required_text_height(now)              # the box closes round its words again
                else:
                    fitted = max(nh, self.tight_text_height(now))
                if "n" in self.active_handle:
                    ny -= fitted - nh
                nh = fitted
            if angle:
                fx = 1 if "w" in self.active_handle else 0 if "e" in self.active_handle else 0.5
                fy = 1 if "n" in self.active_handle else 0 if "s" in self.active_handle or words else 0.5
                def placed(left, top, width, height):
                    centre = QPointF(left + width / 2, top + height / 2)
                    turn = QTransform().translate(centre.x(), centre.y()).rotate(angle).translate(-centre.x(), -centre.y())
                    return turn.map(QPointF(left + fx * width, top + fy * height))
                shift = placed(sx, sy, sw, sh) - placed(nx, ny, nw, nh)
                nx, ny = nx + shift.x(), ny + shift.y()
            item["x"] = nx
            item["y"] = ny
            item["w"] = nw
            item["h"] = nh
            item["font"] = nf
            if (item.get("type") == "stroke" and self.resize_thickness
                    and (len(self.active_handle) == 2 or self.keeps_shape(item))):
                # Grown as a whole, a drawing keeps its look: the line grows with it.
                item["thickness"] = self.resize_thickness * nw / max(.01, sw)

            self.guides = resize_guides
            self.update()

        else:
            handle = None

            if self.selection_group:
                handle = "rotate" if self.hits_group_turn(x, y) else None
            elif 0 <= self.selected < len(self.items):
                handle = self.hit_resize_handle(
                    self.items[self.selected], x, y
                )

            boundary = None if handle else self.table_boundary(x, y)
            if handle:
                self.setCursor(self.resize_cursor(handle))
            elif boundary:
                self.setCursor(Qt.CursorShape.SplitHCursor if boundary[0] == "col" else Qt.CursorShape.SplitVCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)


    def mouseReleaseEvent(self, event):
        if self.trigger_pick is not None:
            return
        if self.path_draw is not None or self.path_grab is not None:
            self.path_draw_release(event)
            return
        if self.area_release(event):
            return
        if self.crop_release(event):
            return
        if self.orbit is not None and event.button()==Qt.MouseButton.LeftButton:
            self.drop_model()
            return
        if event.button()==Qt.LeftButton and getattr(self, "table_line_drag", None):
            self.finish_table_line_drag()
            return
        if event.button()==Qt.LeftButton:
            if self.transfer:
                self.finish_slide_drag(event.position().toPoint())
                return
            if self.transfer_row>=0 and self.dragging and self.selected>=0:
                self.items[self.selected]["x"],self.items[self.selected]["y"] = self.drag_source_pos
            self.hover_slide.stop()
            self.transfer_row = -1
        if event.button()==Qt.LeftButton and self.pending_text_edit:
            index,item,origin,started = self.pending_text_edit
            self.pending_text_edit = None
            if (0<=index<len(self.items) and self.items[index] is item
                    and (event.position().toPoint()-origin).manhattanLength()<QApplication.startDragDistance()
                    and (time.monotonic()-started)*1000<=QApplication.doubleClickInterval()):
                self.dragging = False
                self.drag_origin = None
                self.group_drag = None
                self.set_selection([index])
                self.start_inline_edit(item,origin)
                if self.inline_editor is not None and item.get("type","text")=="text":
                    from PySide6.QtGui import QTextCursor
                    self.inline_editor.moveCursor(QTextCursor.End)
                event.accept()
                return
        if event.button()==Qt.MouseButton.LeftButton and self.marquee_start is not None:
            self.update_marquee(*self.scene_position(event.position()))
            group = {j for i in self.selection_group for j in self.members(i)}
            self.set_selection(group)
            self.selectionChanged.emit(self.selected)
            self.update()
            return
        if self.group_turn is not None:
            self.mouseMoveEvent(event)
            self.group_turn = None
            self.after_turn()
            return
        if self.group_resize is not None:
            self.mouseMoveEvent(event)
            self.group_resize = None
            self.update()
            return
        if self.group_drag is not None:
            self.mouseMoveEvent(event)
            self.group_drag = None
            self.guides.clear()
            self.selectionChanged.emit(self.selected)
            return
        if event.button()==Qt.MouseButton.LeftButton and self.text_mark is not None:
            self.finish_text_mark()
            return
        if event.button()==Qt.MouseButton.LeftButton and self.erasing:
            self.finish_erase()
            return
        if event.button()==Qt.MouseButton.LeftButton and self.stroke_points:
            self.stroke_points = []
            self.ink_backdrop = None
            points = steady_ink(self.ink_raw + [self.scene_position(event.position())], self.ink_spacing())
            if self.draw_tool != "signature":
                # The signature pen reads pressure from point spacing, so its points stay as drawn.
                points = simplify_ink(points, .6 * self.ink_spacing())
            if all(p==points[0] for p in points):
                points.append((points[0][0]+.01,points[0][1]+.01))
            xs,ys = zip(*points)
            x,y = min(xs),min(ys)
            w,h = max(1,max(xs)-x),max(1,max(ys)-y)
            self.push_history()
            stroke = {"type":"stroke","tool":self.draw_tool,"font":36,"smooth":True,
                      "x":x,"y":y,"w":w,"h":h,
                      "points":[((px-x)/w,(py-y)/h) for px,py in points],
                      **self.pen_settings[self.draw_tool]}
            if self.draw_tool == "signature":
                # Pressure comes from drawing speed, so it is kept: resizing must not change it.
                stroke["pressure"] = [ink_pressure(points)]
            self.items.append(stroke)
            self.selectionChanged.emit(-1)
            self.update()
            return
        if (self.resizing and self.active_handle and self.active_handle.startswith("node")
                and 0 <= self.selected < len(self.items)):
            # The release may carry a newer pointer position than the last move.
            self.mouseMoveEvent(event)
        self.drag_origin = None
        was_interacting = self.dragging or self.resizing

        self.dragging = False
        self.resizing = False
        self.resize_start = None
        self.resize_mouse_start = None
        self.active_handle = None
        self.guides = []

        if was_interacting and 0 <= self.selected < len(self.items):
            item = self.items[self.selected]
            item["_auto_base_w"] = item["w"]
            item["_auto_base_x"] = item["x"]

            slide_rect = QRectF(0, 0, self.slide_w, self.slide_h)
            object_rect = QRectF(
                item["x"], item["y"], item["w"], item["h"]
            )

            if not slide_rect.intersects(object_rect):
                self.delete_selected(record_history=False)
                return

            self.selectionChanged.emit(self.selected)

        self.update()

    def chart_kind(self):
        """The type of the chosen chart, or None."""
        item = self.items[self.selected] if 0 <= self.selected < len(self.items) else {}
        return item.get("chart", "column") if item.get("type") == "chart" else None

    def change_chart_kind(self, kind):
        now = self.chart_kind()
        if now in (None, kind) or self.items[self.selected].get("locked"):
            return
        self.push_history()
        item = self.items[self.selected]
        item["chart"] = kind
        if "scatter" in (now, kind):        # the names beside the dots would lie over each other
            item["show_values"] = kind != "scatter"
        self.update()
        self.selectionChanged.emit(self.selected)

    def mouseDoubleClickEvent(self,event):
        if self.path_draw is not None:
            self.finish_path_drawing()
            return
        if self.crop_alive():
            return
        if event.button()==Qt.LeftButton and not event.modifiers() and not self.draw_tool:
            index = self.pressed_item(*self.scene_position(event.position()))
            if index>=0 and trim.is_video(self.items[index]) and not self.layer_locked(index):
                if self.selected != index:
                    self.set_selection([index])
                self.trimRequested.emit(index)
                return
            if self.croppable(index) and not self.items[index].get("video") and Path(str(self.items[index].get("path", ""))).suffix.lower() not in VIDEO_SUFFIXES:
                # Double-clicking a picture crops it, as in PowerPoint.
                self.start_crop(index)
                return
            if index>=0 and self.items[index].get("type")=="shape" and "picture" in (self.items[index].get("diagram") or ()) \
                    and not self.layer_locked(index):
                self.placeRequested.emit(index)
                return
            if index>=0 and self.items[index].get("type")=="chart" and not self.layer_locked(index):
                # Double-clicking a chart opens its data, as in other presentation apps.
                self.chartRequested.emit(index)
                return
            if index>=0 and self.items[index].get("type")=="poll" and not self.layer_locked(index):
                # Double-clicking a poll opens its question and choices.
                self.pollRequested.emit(index)
                return
            if index>=0 and self.items[index].get("type")=="wheel" and not self.layer_locked(index):
                if self.selected != index:
                    self.set_selection([index])
                self.wheelRequested.emit(index)
                return
            if index>=0 and self.items[index].get("type")=="cloud" and not self.layer_locked(index):
                if self.selected != index:
                    self.set_selection([index])
                self.cloudRequested.emit(index)
                return
            if index>=0 and self.items[index].get("shape")=="formula" and not self.layer_locked(index):
                if self.selected != index:
                    self.set_selection([index])
                self.formulaRequested.emit(index)
                return
            if index>=0 and self.items[index].get("web") and not self.layer_locked(index) and self.edit_web is not None:
                self.set_selection([index])
                self.edit_web()
                return
            if index>=0 and self.items[index].get("type")=="code" and not self.layer_locked(index):
                if self.selected != index:
                    self.set_selection([index])
                self.start_code_edit(index, event.position().toPoint())
                return
            if index>=0 and self.items[index].get("type")=="table" and not self.layer_locked(index):
                # Double-clicking a table types in the cell under the pointer.
                from app.table_items import cell_at, normalize
                item = normalize(self.items[index])
                cell = cell_at(item, *self.scene_position(event.position()))
                if cell is not None:
                    if self.selected != index:
                        self.set_selection([index])
                    self.start_table_edit(index, *cell)
                    return
            if index>=0 and self.items[index].get("type","text") in ("text","shape"):
                self.mousePressEvent(event)
                if (self.selected==index and self.dragging) or index in self.selection_group:
                    self.pending_text_edit = (index,self.items[index],event.position().toPoint(),time.monotonic())
                return
        super().mouseDoubleClickEvent(event)

    def leaveEvent(self, event):
        if self.draw_tool == "eraser" and not self.erasing:
            self.move_eraser_ring(None)
        if self.hovered != -1:
            self.hovered = -1
            self.update()

        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        if self.crop_key(event):
            return
        if self.trigger_pick is not None:
            if event.key() == Qt.Key.Key_Escape:
                self.end_trigger_pick()
            return
        if self.path_draw is not None:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.finish_path_drawing()
            elif event.key() == Qt.Key.Key_Escape:
                self.finish_path_drawing(cancel=True)
            elif event.key() == Qt.Key.Key_Backspace and len(self.path_draw["points"]) > 1:
                self.path_draw["points"].pop()
                self.update()
            return
        if (event.key()==Qt.Key.Key_G and event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and getattr(self.window(),"settings",{}).get("shortcuts_enabled",True)):
            self.group_selection(bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if event.key() in steps and self.selected >= 0:
            # Arrow keys move the selection 1 px; with Shift, 10 px.
            step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            dx, dy = steps[event.key()]
            if self.nudge_selection(dx * step, dy * step):
                return
        if event.key() in (
            Qt.Key.Key_Delete,
            Qt.Key.Key_Backspace
        ):
            self.delete_selected()
        elif not self.type_into_selected(event):
            super().keyPressEvent(event)


def _thin_path(points, step=4.0, most=60):
    """A drawn path with its crowded points thinned out (at most `most` points), ends kept."""
    if len(points) < 3:
        return list(points)
    kept = [points[0]]
    for point in points[1:-1]:
        if math.hypot(point[0] - kept[-1][0], point[1] - kept[-1][1]) >= step:
            kept.append(point)
    kept.append(points[-1])
    if len(kept) > most:
        stride = (len(kept) - 1) / (most - 1)
        kept = [kept[round(n * stride)] for n in range(most)]
    return kept
