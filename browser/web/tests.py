"""Runs one of the app's own test files in the page (put there by tests.mjs)."""
import sys, traceback, js, shineweb, time
shineweb.prepare()
import os; os.chdir('/app'); os.environ['QT_QPA_PLATFORM'] = 'wasm'
from PySide6 import QtWidgets
start = QtWidgets.QApplication.__init__
kept = []
def begun(self, *a):
    os.environ['QT_QPA_PLATFORM'] = 'wasm'
    start(self, *a); kept.append(shineweb.furnish(self)); js.shine.ready()
QtWidgets.QApplication.__init__ = begun
def skip(code=0): raise SystemExit(code)
os._exit = skip
import types, faulthandler; faulthandler.dump_traceback_later = lambda *a, **k: None
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QKeyEvent, QKeySequence, QMouseEvent
W = QtWidgets
class QTest:
    down = Qt.MouseButton.NoButton
    @staticmethod
    def qWait(ms=1):
        loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    @staticmethod
    def _mouse(kind, widget, button, keys, pos):
        pos = QPoint(widget.width() // 2, widget.height() // 2) if pos is None or pos.isNull() else pos
        inner = widget.childAt(pos) if isinstance(widget, W.QWidget) else None       # as a real press finds the one under it
        target = inner if inner is not None and kind != QEvent.Type.MouseMove else widget
        at = QPointF(target.mapFrom(widget, pos) if target is not widget else pos)
        while True:
            e = QMouseEvent(kind, at, QPointF(target.mapToGlobal(at.toPoint())), button, QTest.down, keys); e.setAccepted(True)
            QCoreApplication.sendEvent(target, e)
            if e.isAccepted() or target is widget or target.parentWidget() is None: break
            at = QPointF(target.mapToParent(at.toPoint())); target = target.parentWidget()
        QTest.last = widget
    @staticmethod
    def mousePress(w, button, keys=Qt.KeyboardModifier.NoModifier, pos=None, delay=-1):
        QTest.down = button; QTest._mouse(QEvent.Type.MouseButtonPress, w, button, keys, pos); QTest.held = pos
    @staticmethod
    def mouseRelease(w, button, keys=Qt.KeyboardModifier.NoModifier, pos=None, delay=-1):
        QTest.down = Qt.MouseButton.NoButton; QTest._mouse(QEvent.Type.MouseButtonRelease, w, button, keys, pos)
    @staticmethod
    def mouseClick(w, button, keys=Qt.KeyboardModifier.NoModifier, pos=None, delay=-1):
        if not w.isEnabled(): return
        QTest.mousePress(w, button, keys, pos); QTest.mouseRelease(w, button, keys, pos)
    @staticmethod
    def mouseDClick(w, button, keys=Qt.KeyboardModifier.NoModifier, pos=None, delay=-1):
        QTest.mouseClick(w, button, keys, pos); QTest.down = button; QTest._mouse(QEvent.Type.MouseButtonDblClick, w, button, keys, pos); QTest.mouseRelease(w, button, keys, pos)
    @staticmethod
    def mouseMove(w, pos=None, delay=-1):
        QTest._mouse(QEvent.Type.MouseMove, w, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, pos)
    @staticmethod
    def keyClick(w, key, keys=Qt.KeyboardModifier.NoModifier, delay=-1):
        text = ""
        if isinstance(key, str): text, key = key, Qt.Key(ord(key.upper())) if ord(key) < 128 else Qt.Key.Key_unknown
        elif 32 <= key.value < 127 and not keys & Qt.KeyboardModifier.ControlModifier: text = chr(key.value) if keys & Qt.KeyboardModifier.ShiftModifier else chr(key.value).lower()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter): text = "\r"
        elif key == Qt.Key.Key_Tab: text = "\t"
        elif key == Qt.Key.Key_Backspace: text = "\b"
        elif key == Qt.Key.Key_Escape: text = "\x1b"
        if isinstance(w, W.QWidget) and w.isWindow(): w = w.focusWidget() or w
        from PySide6.QtGui import QShortcut, QShortcutEvent
        over = QKeyEvent(QEvent.Type.ShortcutOverride, key, keys, text); over.ignore(); QCoreApplication.sendEvent(w, over)
        want, top = QKeySequence(int(keys.value) | int(key.value)), w.window() if isinstance(w, W.QWidget) else None
        if not over.isAccepted() and top is not None:
            for cut in top.findChildren(QShortcut):
                home = cut.parent()
                if cut.isEnabled() and want in cut.keys() and home.window() is top and home.isVisible() and (
                        cut.context() in (Qt.ShortcutContext.WindowShortcut, Qt.ShortcutContext.ApplicationShortcut) or home is w or cut.context() == Qt.ShortcutContext.WidgetWithChildrenShortcut and home.isAncestorOf(w)):
                    cut.activated.emit(); return
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            QCoreApplication.sendEvent(w, QKeyEvent(kind, key, keys, text))
    @staticmethod
    def createTouchDevice(*a):
        from PySide6.QtGui import QInputDevice, QPointingDevice, QPointingDeviceUniqueId
        return QPointingDevice("finger", 77, QInputDevice.DeviceType.TouchScreen, QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 10, 0)
    @staticmethod
    def touchEvent(w, device, *a):
        from PySide6.QtGui import QEventPoint, QTouchEvent
        class Touch:
            now = QTest.__dict__.setdefault if False else None
            def __init__(self): self.points = []
            def _put(self, state, number, pos): self.points.append(QEventPoint(number, state, QPointF(pos), QPointF(w.mapToGlobal(pos)))); return self
            def press(self, n, pos, *_): return self._put(QEventPoint.State.Pressed, n, pos)
            def move(self, n, pos, *_): return self._put(QEventPoint.State.Updated, n, pos)
            def release(self, n, pos, *_): return self._put(QEventPoint.State.Released, n, pos)
            def stationary(self, n): return self
            def commit(self, *_):
                S = QEventPoint.State; states = {p.state() for p in self.points}
                kind = QEvent.Type.TouchBegin if states == {S.Pressed} and not getattr(QTest, 'touching', 0) else QEvent.Type.TouchEnd if states == {S.Released} and getattr(QTest, 'touching', 0) <= len(self.points) else QEvent.Type.TouchUpdate
                QTest.touching = 0 if kind == QEvent.Type.TouchEnd else getattr(QTest, 'touching', 0) + sum(p.state() == S.Pressed for p in self.points) - sum(p.state() == S.Released for p in self.points)
                points, self.points = self.points, []
                return QCoreApplication.sendEvent(w, QTouchEvent(kind, device, Qt.KeyboardModifier.NoModifier, points))
            def __del__(self): self.points and self.commit()
        return Touch()
    @staticmethod
    def keyClicks(w, text, *rest):
        for one in text: QTest.keyClick(w, one)
made = types.ModuleType('PySide6.QtTest'); made.QTest = QTest; sys.modules['PySide6.QtTest'] = made
import runpy, linecache
def where():
    e = sys.exc_info(); out = [f"{f.filename.replace('/app/', '')}:{f.lineno}: {(open(f.filename).read().split(chr(10))[f.lineno - 1].strip() if os.path.exists(f.filename) else f.name)}" for f in traceback.extract_tb(e[2]) if '/app/' in f.filename]
    return ' <- '.join(reversed(out))[:700] + ' :: ' + repr(e[1])[:300]
path = '/app/tests/' + js.testName
sys.argv = [path]; sys.path.insert(0, '/app/tests')
t = time.time()
try:
    runpy.run_path(path, run_name='__main__'); say = 'PASS'
except SystemExit as e: say = 'PASS' if not e.code else 'EXIT %s' % e.code
except BaseException: say = 'FAIL ' + where()
js.console.log('RESULT ' + say + ' %.0fs' % (time.time() - t))
