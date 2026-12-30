"""Fingers anywhere in Shine Up but on the slide itself (see app.widgets.canvas_touch for that).

Qt turns a finger into a mouse's left button and stops there. Added here, for every window:
- press and hold is the right click;
- a finger drawn over a page, a list or a panel scrolls it, and it runs on a little when let go;
- in a list whose rows can be carried, and in text, hold first: then drag to carry or select, or lift for the menu;
- a tap that trembles is still a tap, and a second finger or a palm does not turn into a press.

What is dragged by nature (bars, dials, pens, tabs) gets the finger as it is. A widget can say more with
`touch_way = "own"` (it handles holding itself; finger_takes(point): only there), "pass" (its mouseMoveEvent only follows the pointer, so a finger may scroll
over it), "lift" (hold, then drag), and with finger_cancel(), which drops what a press began."""
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QContextMenuEvent, QCursor, QEventPoint, QGuiApplication, QMouseEvent
from PySide6.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QAbstractSlider, QApplication, QComboBox, QLabel, QLineEdit,
                               QPlainTextEdit, QSizeGrip, QSplitterHandle, QTextEdit, QWidget)
from shiboken6 import isValid

HOLD_MS = 600
SLOP = 14                # a finger on a large board trembles about this much
FAR = QPointF(-10000, -10000)
TEXT = (QTextEdit, QPlainTextEdit, QLineEdit)
MOVES = (QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick)

_fingers = None


def watch_fingers():
    global _fingers
    if _fingers is None or not isValid(_fingers):
        _fingers = Fingers(QApplication.instance())
    _fingers.look_round()
    return _fingers


def pointer():
    """Where the hand is: the finger, if it was the last to touch, else the mouse's arrow."""
    if _fingers is not None and _fingers.last is not None and time.monotonic() - _fingers.last_time < 1.5:
        return _fingers.last.toPoint()
    return QCursor.pos()


def menu_by_hold():
    """A held finger opens a menu now. Windows may send a right click of its own for it: that one is left out."""
    fingers = watch_fingers()
    fingers.menu_time = time.monotonic()
    fingers.look_soon()


def parents(widget):
    while widget is not None:
        yield widget
        if widget.isWindow():
            return
        widget = widget.parentWidget()


def _own(widget, name):
    """Does this widget's Python class (not Qt's) have such a method?"""
    return any(name in kind.__dict__ for kind in type(widget).__mro__ if not kind.__module__.startswith(("PySide6", "Shiboken")))


def dragged(widget):
    """Something a finger pulls: a bar, a dial, a pad to draw on."""
    way = getattr(widget, "touch_way", None)
    if way is not None:
        return way == "drag"
    if isinstance(widget, (QAbstractSlider, QSplitterHandle, QSizeGrip)):
        return True
    return not isinstance(widget, QAbstractScrollArea) and _own(widget, "mouseMoveEvent")


def menu_owner(widget):
    """The widget whose menu a right click here opens, or None."""
    for one in parents(widget):
        policy = one.contextMenuPolicy()
        if policy in (Qt.ContextMenuPolicy.CustomContextMenu, Qt.ContextMenuPolicy.ActionsContextMenu):
            return one
        if policy == Qt.ContextMenuPolicy.PreventContextMenu and hasattr(one, "menuRequested"):
            return one                               # it opens its menu when the right button is let go
        if policy == Qt.ContextMenuPolicy.DefaultContextMenu and (
                isinstance(one, TEXT) or _own(one, "contextMenuEvent")
                or isinstance(one, QLabel) and one.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse):
            return one
        if dragged(one):
            return None                              # a hand that rests while drawing asks for nothing
    return None


def scroller(widget, across, step):
    """(area, bar) a finger moves here: the nearest that can still go that way, else the nearest that scrolls at all."""
    found = None
    for one in parents(widget):
        if isinstance(one, QAbstractScrollArea):
            bar = one.horizontalScrollBar() if across else one.verticalScrollBar()
            if bar.maximum() > bar.minimum() and not isinstance(one, QLineEdit):
                if bar.value() < bar.maximum() if step > 0 else bar.value() > bar.minimum():
                    return one, bar
                found = found or (one, bar)
    return found


def unit(area, bar, across):
    """Pixels of one step of the bar: some lists count rows, not pixels."""
    rows = isinstance(area, QPlainTextEdit) and not across
    if isinstance(area, QAbstractItemView):
        mode = area.horizontalScrollMode() if across else area.verticalScrollMode()
        rows = mode == QAbstractItemView.ScrollMode.ScrollPerItem
    if not rows:
        return 1.0
    room = area.viewport().width() if across else area.viewport().height()
    return max(1.0, room / max(1, bar.pageStep()))


class Fingers(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.mode = None         # "wait", "held", "scroll", "drag", "done" or "own"
        self.widget = self.owner = self.muted = None
        self.finger = None
        self.start = self.now = self.last = None
        self.last_time = self.menu_time = 0.0
        self.trail = []
        self.area = self.bar = None
        self.across, self.rest, self.speed = False, 0.0, 0.0
        self.serial = 0
        self.hold = QTimer(self, singleShot=True, interval=HOLD_MS)
        self.hold.timeout.connect(self.held)
        self.glide = QTimer(self, interval=16)
        self.glide.setTimerType(Qt.TimerType.PreciseTimer)
        self.glide.timeout.connect(self.run_on)
        app.focusWindowChanged.connect(lambda _=None: self.look_round())

    def look_round(self):
        """Watch the windows that are new. A filter on the windows alone costs nothing while no finger is down."""
        for window in QGuiApplication.allWindows():
            if not window.property("_fingers"):
                window.setProperty("_fingers", True)
                window.installEventFilter(self)

    def look_soon(self):
        for wait in (0, 120, 400):                   # menus and lists a tap opens
            QTimer.singleShot(wait, self, self.look_round)

    # ---- events ----------------------------------------------------------------------------------------
    def eventFilter(self, watched, event):
        kind = event.type()
        if watched is self.muted:
            if kind == QEvent.Type.MouseMove or self.muted_for_good and kind in MOVES:
                event.accept()
                return True
            return False
        if kind == QEvent.Type.TouchBegin:
            self.begin(watched, event)
        elif kind == QEvent.Type.TouchUpdate:
            if self.mode is not None:
                self.move(event)
        elif kind in (QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
            if self.mode is not None:
                self.end(event, kind == QEvent.Type.TouchCancel)
        elif (kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease) and event.button() == Qt.MouseButton.RightButton
                and max(self.menu_time, self.last_time) > time.monotonic() - 1.5
                and event.source() != Qt.MouseEventSource.MouseEventNotSynthesized and self.menu_time > time.monotonic() - 6):
            return True
        return False

    def begin(self, window, event):
        self.unmute()
        self.hold.stop()
        running = self.glide.isActive()
        self.glide.stop()
        self.serial += 1
        point = event.points()[0]
        self.finger = point.id()
        self.start = self.now = self.last = QPointF(point.globalPosition())
        self.last_time = time.monotonic()
        self.owner, self.mode = None, "own"
        self.widget = self.under(window, self.start.toPoint())
        self.look_soon()
        if self.widget is None:
            return
        above = list(parents(self.widget))
        if self.widget.testAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents) and hasattr(self.widget, "touch_event"):
            return                                   # the slide being edited
        if any(getattr(one, "touch_way", None) == "own" or one.inherits("QQuickWidget") for one in above):
            return
        takes = getattr(self.widget, "finger_takes", None)
        if takes is not None and takes(QPointF(self.widget.mapFromGlobal(self.start))):
            return                                   # something there is carried: a finger may rest on it first
        if running and self.area is not None and isValid(self.area) and self.area in above:
            self.mode = "wait"
            self.mute()                              # this finger only stops what was still running
            return
        self.mode = "wait"
        self.trail = [(self.last_time, self.start)]
        self.owner = menu_owner(self.widget)
        if not dragged(self.widget):
            self.mute(quietly=True)
        if self.owner is not None or self.lifts():
            self.hold.start()

    def lifts(self):
        """Held first, then dragged: rows that can be carried, and writing."""
        return any(isinstance(one, TEXT) or getattr(one, "touch_way", None) == "lift"
                   or isinstance(one, QAbstractItemView) and one.dragEnabled() for one in parents(self.widget))

    @staticmethod
    def under(window, spot):
        for top in QApplication.topLevelWidgets():
            if top.windowHandle() is window:
                popup = QApplication.activePopupWidget()
                if popup is not None and popup is not top:
                    return None                      # this tap closes the menu that is open
                return top.childAt(top.mapFromGlobal(spot)) or top
        return None

    def of_finger(self, event):
        return next((one for one in event.points() if one.id() == self.finger), None)

    def move(self, event):
        point = self.of_finger(event)
        if point is None or point.state() == QEventPoint.State.Released:
            return
        spot = QPointF(point.globalPosition())
        self.last, self.last_time = spot, time.monotonic()
        if len(event.points()) > 1 and self.mode in ("wait", "held"):
            self.hold.stop()                         # two fingers, or a palm: neither a tap nor a menu
            if self.widget is not None and isValid(self.widget) and not dragged(self.widget):
                self.drop_press()
                self.mode = "done"
        step, self.now = spot - self.now, spot
        if self.mode in ("wait", "held"):
            way = spot - self.start
            if way.x() ** 2 + way.y() ** 2 <= SLOP ** 2:
                return
            self.hold.stop()
            if self.mode == "held" or not isValid(self.widget) or dragged(self.widget) or not self.take_page(way):
                if self.muted_for_good:
                    self.mode = "done"
                else:
                    self.mode = "drag"
                    self.unmute()
                return
            step = way
        if self.mode == "scroll":
            self.trail.append((self.last_time, spot))
            self.trail = [one for one in self.trail if self.last_time - one[0] < .12]
            self.push(-(step.x() if self.across else step.y()))

    def take_page(self, way):
        across = abs(way.x()) > abs(way.y())
        found = scroller(self.widget, across, -(way.x() if across else way.y()))
        if found is None:
            return False
        (self.area, self.bar), self.across, self.rest = found, across, 0.0
        combo = next((one for one in parents(self.widget) if isinstance(one, QComboBox)), None)
        if combo is not None and combo.view().isVisible():
            combo.hidePopup()                        # opened by the same finger, before it began to move
        self.drop_press()
        self.mode = "scroll"
        return True

    def push(self, pixels):
        if self.bar is None or not isValid(self.bar):
            return False
        self.rest += pixels / unit(self.area, self.bar, self.across)
        whole = int(self.rest)
        self.rest -= whole
        before = self.bar.value()
        self.bar.setValue(before + whole)
        return not whole or self.bar.value() != before

    def run_on(self):
        self.speed *= .95
        if abs(self.speed) < .5 or not self.push(self.speed):
            self.glide.stop()

    def end(self, event, cancelled):
        self.hold.stop()
        mode, self.mode = self.mode, None
        point = self.of_finger(event)
        if point is not None:
            self.last, self.last_time = QPointF(point.globalPosition()), time.monotonic()
        if mode == "scroll" and not cancelled and len(self.trail) > 1:
            (then, first), (now, last) = self.trail[0], self.trail[-1]
            if now > then and time.monotonic() - now < .06:
                way = last - first
                self.speed = -(way.x() if self.across else way.y()) / (now - then) * .016
                self.speed = max(-90.0, min(90.0, self.speed))
                if abs(self.speed) > 2:
                    self.glide.start()
        if mode == "held" and not cancelled and self.owner is not None:
            self.drop_press()
            widget, owner, spot = self.widget, self.owner, self.start.toPoint()
            QTimer.singleShot(0, self, lambda: self.open_menu(widget, owner, spot))
        elif cancelled and mode == "wait":
            self.drop_press()
        elif self.muted is not None and not self.muted_for_good:
            self.unmute()                            # a tap: its release goes through
        serial = self.serial
        QTimer.singleShot(0, self, lambda: self.unmute() if serial == self.serial else None)
        self.look_soon()

    # ---- press and hold -----------------------------------------------------------------------------------
    def held(self):
        if self.mode != "wait" or not isValid(self.widget) or not self.widget.isVisible():
            return
        modal = QApplication.activeModalWidget()
        if modal is not None and self.widget.window() is not modal:
            return
        if self.lifts():
            self.mode = "held"                       # now it may be dragged; the menu comes when the finger lifts
            self.unmute()
            return
        self.drop_press()
        self.mode = "done"
        self.open_menu(self.widget, self.owner, self.start.toPoint())

    @staticmethod
    def open_menu(widget, owner, spot):
        if owner is None or not isValid(widget) or not isValid(owner):
            return
        where = QPointF(widget.mapFromGlobal(spot))
        menu_by_hold()
        if owner.contextMenuPolicy() == Qt.ContextMenuPolicy.PreventContextMenu:
            for kind, held in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.RightButton),
                               (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
                if isValid(widget):
                    QApplication.sendEvent(widget, QMouseEvent(kind, where, QPointF(spot), Qt.MouseButton.RightButton, held,
                                                               Qt.KeyboardModifier.NoModifier))
            return
        QApplication.sendEvent(widget, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, where.toPoint(), QPoint(spot)))

    # ---- the press the finger began -----------------------------------------------------------------------------
    muted_for_good = False

    def mute(self, quietly=False):
        """The widget hears no more of this finger; quietly: only until it is clear what the finger wants."""
        if self.muted is not self.widget:
            self.unmute()
            self.muted = self.widget
            self.muted.installEventFilter(self)
        self.muted_for_good = not quietly

    def unmute(self):
        muted, self.muted = self.muted, None
        self.muted_for_good = False
        if muted is not None and isValid(muted):
            muted.removeEventFilter(self)

    def drop_press(self):
        """What was pressed comes up again without having been pressed."""
        widget = self.widget
        if widget is None or not isValid(widget) or self.muted is widget and self.muted_for_good:
            return
        self.unmute()
        above = list(parents(widget))
        undo = next((one.finger_cancel for one in above if hasattr(one, "finger_cancel")), None)
        if undo is not None:
            undo()
        elif not any(isinstance(one, TEXT) for one in above):       # text would lose what is selected in it
            QApplication.sendEvent(widget, QMouseEvent(QEvent.Type.MouseButtonRelease, FAR, widget.mapToGlobal(FAR), Qt.MouseButton.LeftButton,
                                                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        if isValid(widget):
            self.mute()
