"""Handwritten mathematics into a formula, read by the recogniser Windows itself has (its Math Input Control). Nothing is
downloaded and nothing leaves the computer.

The control only gives its reading when its own Insert button is pressed, so it is kept far outside the screen, is given the
strokes, and is pressed there. What it answers is MathML, which becomes the string of app/formula.py."""
import ctypes
import sys
from ctypes import POINTER, byref, c_int, c_long, c_uint, c_ulong, c_ushort, c_void_p, c_wchar_p
from xml.etree import ElementTree

from PySide6.QtCore import QObject, QTimer, Signal

from app.spelling import _GUID, _call, _release

CONTROL, CONTROL_FACE = "{C561816C-14D8-4090-830C-98D994B21C7B}", "{EBA615AA-FAC6-4738-BA5F-FF09E9FE473E}"
INK, INK_FACE = "{937C1A34-151D-4610-9CA6-A8CC9BDB5D83}", "{9D398FA0-C4E2-4FCD-9973-975CAAF47EA6}"
EVENTS, POINTS = "{683336B5-A47D-4358-96F9-875A472AE70A}", "{B196B284-BAB4-101A-B69C-00AA00341D07}"
SHOW, HIDE, PLACE, CLEAR, LOAD, OWNER = 7, 8, 11, 12, 15, 16
CREATE_STROKE = 27
WINDOW = "MathInput_Window"
AWAY = -20000
TALL = 1500                     # how large the writing is given to it, in hundredths of a millimetre
FIRST, AGAIN, TRIES = 350, 250, 12


class _Variant(ctypes.Structure):
    _fields_ = [("kind", c_ushort), ("a", c_ushort), ("b", c_ushort), ("c", c_ushort), ("value", c_void_p), ("more", c_void_p)]


class _Given(ctypes.Structure):
    _fields_ = [("values", POINTER(_Variant)), ("names", c_void_p), ("count", c_uint), ("named", c_uint)]


def _create(kind, face):
    made = c_void_p()
    ctypes.oledll.ole32.CoCreateInstance(byref(_GUID(kind)), None, 1, byref(_GUID(face)), byref(made))
    return made


class _Listener:
    """The least of an IDispatch: hears what the control inserts."""

    def __init__(self, heard):
        H = ctypes.WINFUNCTYPE
        self.heard = heard

        def query(me, _face, out):
            out[0] = me
            return 0

        def invoke(_me, number, _face, _language, _flags, given, _result, _problem, _wrong):
            if number == 0 and given and given.contents.count:
                words = given.contents.values[0].value
                self.heard(ctypes.wstring_at(words) if words else "")
            return 0
        self.calls = [H(c_long, c_void_p, c_void_p, POINTER(c_void_p))(query), H(c_ulong, c_void_p)(lambda _me: 2), H(c_ulong, c_void_p)(lambda _me: 1),
                      H(c_long, c_void_p, POINTER(c_uint))(lambda _me, _n: -2147467263), H(c_long, c_void_p, c_uint, c_ulong, c_void_p)(lambda *_a: -2147467263),
                      H(c_long, c_void_p, c_void_p, c_void_p, c_uint, c_ulong, c_void_p)(lambda *_a: -2147467263),
                      H(c_long, c_void_p, c_long, c_void_p, c_ulong, c_ushort, POINTER(_Given), c_void_p, c_void_p, c_void_p)(invoke)]
        self.table = (c_void_p * 7)(*[ctypes.cast(one, c_void_p).value for one in self.calls])
        self.me = c_void_p(ctypes.addressof(self.table))
        self.pointer = c_void_p(ctypes.addressof(self.me))


def available():
    """Whether this Windows has the recogniser (it is an optional part of Windows 10 and 11)."""
    global _there
    if _there is None:
        _there = False
        if sys.platform == "win32":
            try:
                for kind, face in ((CONTROL, CONTROL_FACE), (INK, INK_FACE)):
                    _release(_create(kind, face))
                _there = True
            except (OSError, AttributeError, ValueError):
                pass
    return _there


_there = None


class Recogniser(QObject):
    """read(strokes) answers with `found(text)`, "" when nothing was made out. One reading at a time: a newer one replaces it."""
    found = Signal(str)

    def __init__(self, owner=None):
        super().__init__(owner)
        self.control = self.point = None
        self.cookie = c_ulong()
        self.tries, self.waiting, self.shown = 0, False, False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.press)
        user = self.user = ctypes.WinDLL("user32")
        user.PostMessageW.argtypes = [c_void_p, c_uint, c_void_p, c_void_p]
        user.GetClassNameW.argtypes = [c_void_p, c_wchar_p, c_int]
        user.GetWindowRect.argtypes = [c_void_p, c_void_p]
        user.GetDpiForWindow.argtypes = [c_void_p]
        user.GetForegroundWindow.restype = c_void_p
        user.SetForegroundWindow.argtypes = [c_void_p]
        self.owner = int(owner.winId()) if owner is not None else 0

    def open(self):
        if self.control is not None:
            return
        self.control = _create(CONTROL, CONTROL_FACE)
        self.listener = _Listener(self.hear)
        points = c_void_p()
        _call(self.control, 0, c_void_p, POINTER(c_void_p))(self.control, ctypes.addressof(_GUID(POINTS)), byref(points))
        self.point = c_void_p()
        _call(points, 4, c_void_p, POINTER(c_void_p))(points, ctypes.addressof(_GUID(EVENTS)), byref(self.point))
        _release(points)
        _call(self.point, 5, c_void_p, POINTER(c_ulong))(self.point, self.listener.pointer, byref(self.cookie))
        if self.owner:
            _call(self.control, OWNER, ctypes.c_longlong)(self.control, self.owner)
        _call(self.control, PLACE, *[c_long] * 4)(self.control, AWAY, AWAY, AWAY + 1100, AWAY + 700)

    def ink(self, strokes):
        ink = _create(INK, INK_FACE)
        points = [p for stroke in strokes for p in stroke]
        left, top = min(x for x, _y in points), min(y for _x, y in points)
        scale = TALL / max(1.0, max(y for _x, y in points) - top, (max(x for x, _y in points) - left) / 12)
        automation = ctypes.WinDLL("oleaut32")
        automation.SafeArrayCreateVector.restype = c_void_p
        automation.SafeArrayCreateVector.argtypes = [c_ushort, c_long, c_ulong]
        for stroke in strokes:
            stroke = stroke if len(stroke) > 1 else [*stroke, (stroke[0][0] + 1, stroke[0][1])]
            numbers = [round(n) for x, y in stroke for n in ((x - left) * scale + 500, (y - top) * scale + 500)]
            held = c_void_p(automation.SafeArrayCreateVector(3, 0, len(numbers)))
            data = c_void_p()
            automation.SafeArrayAccessData(held, byref(data))
            ctypes.memmove(data, (c_long * len(numbers))(*numbers), 4 * len(numbers))
            automation.SafeArrayUnaccessData(held)
            made = c_void_p()
            try:
                _call(ink, CREATE_STROKE, _Variant, _Variant, POINTER(c_void_p))(ink, _Variant(0x2003, 0, 0, 0, held.value, None), _Variant(), byref(made))
            finally:
                _release(made)
                automation.SafeArrayDestroy(held)
        return ink

    def read(self, strokes):
        self.timer.stop()
        strokes = [stroke for stroke in strokes if stroke]
        if not strokes:
            self.waiting = False
            return
        try:
            self.open()
            ink = self.ink(strokes)
            try:
                _call(self.control, CLEAR)(self.control)
                if not self.shown:
                    before = self.user.GetForegroundWindow()
                    _call(self.control, SHOW)(self.control)
                    self.shown = True
                    if before and self.user.GetForegroundWindow() != before:
                        self.user.SetForegroundWindow(before)     # the keys stay with the window the person is in
                _call(self.control, LOAD, c_void_p)(self.control, ink)
            finally:
                _release(ink)
        except OSError:
            self.waiting = False
            self.found.emit("")
            return
        self.waiting, self.tries = True, 0
        self.timer.start(FIRST)

    def window(self):
        found = []

        def look(handle, _more):
            name = ctypes.create_unicode_buffer(80)
            self.user.GetClassNameW(handle, name, 80)
            if name.value == WINDOW:
                found.append(handle)
            return True
        kind = ctypes.WINFUNCTYPE(c_int, c_void_p, c_void_p)
        look = kind(look)

        def each(handle, more):
            look(handle, more)
            self.user.EnumChildWindows(c_void_p(handle), look, None)
            return True
        self.user.EnumThreadWindows(ctypes.windll.kernel32.GetCurrentThreadId(), kind(each), None)
        return found[0] if found else None

    def press(self):
        """Presses Insert, at the lower right of the control."""
        if not self.waiting:
            return
        self.tries += 1
        handle = self.window()
        if handle and self.tries <= TRIES:
            box = (c_long * 4)()
            self.user.GetWindowRect(handle, box)
            scale = max(96, self.user.GetDpiForWindow(handle)) / 96
            x, y = box[2] - box[0] - round(40 * scale), box[3] - box[1] - round(15 * scale)
            spot = c_void_p(y << 16 | x & 0xffff)
            for message, held in ((0x200, 0), (0x201, 1), (0x202, 0)):
                self.user.PostMessageW(handle, message, held, spot)
        if self.tries <= TRIES:
            self.timer.start(AGAIN)
        else:
            self.waiting = False
            self.found.emit("")

    def hear(self, page):
        if not self.waiting:
            return
        self.waiting = False
        self.timer.stop()
        try:
            words = from_mathml(page)
        except ElementTree.ParseError:
            words = ""
        QTimer.singleShot(0, self, lambda: self.found.emit(words))

    def close(self):
        self.timer.stop()
        self.waiting = False
        if self.control is not None:
            try:
                _call(self.control, HIDE)(self.control)
                _call(self.point, 6, c_ulong)(self.point, self.cookie)
            except OSError:
                pass
            _release(self.point)
            _release(self.control)
            self.control = self.point = None
            self.shown = False


# ----- MathML ----------------------------------------------------------------------------------------------------------
def from_mathml(page):
    return row_text(ElementTree.fromstring(page))


def row_text(node):
    return "".join(text(one) for one in node)


def braced(node):
    return "{" + text(node) + "}"


def text(node):
    from app.formula import FUNCTIONS, NAMES
    name, kids = node.tag.rsplit("}", 1)[-1], list(node)
    if name in ("mi", "mn", "mo", "mtext", "ms"):
        words = (node.text or "").strip().replace("\u2061", "").replace("\u2062", "").replace("\u2063", "")
        if words in FUNCTIONS:
            return f"\\{words} "
        return "".join("\\" + sign if sign in "{}%$&#_" else {"^": "\\hat{}", "\\": "\\backslash ", "-": "−", "ⅆ": "d", "ⅇ": "e", "ⅈ": "i"}.get(sign, sign) for sign in words)
    if name == "mfrac":
        return f"\\frac{braced(kids[0])}{braced(kids[1])}"
    if name == "msqrt":
        return "\\sqrt{" + row_text(node) + "}"
    if name == "mroot":
        return f"\\sqrt[{text(kids[1])}]{braced(kids[0])}"
    if name in ("msup", "msub", "msubsup", "munder", "mover", "munderover"):
        base = text(kids[0])
        over = {"→": "vec", "⃗": "vec", "¯": "overline", "‾": "overline", "_": "overline", "―": "overline", "^": "hat", "ˆ": "hat"}
        if name == "mover" and (kids[1].text or "").strip() in over:
            return f"\\{over[(kids[1].text or '').strip()]}{{{base}}}"
        low = {"msub": 1, "munder": 1, "msubsup": 1, "munderover": 1}.get(name)
        high = {"msup": 1, "mover": 1, "msubsup": 2, "munderover": 2}.get(name)
        if len(list(kids[0])) > 1 and not base.startswith(("(", "\\frac", "\\sqrt")):
            base = "{" + base + "}"
        return base + (f"_{braced(kids[low])}" if low else "") + (f"^{braced(kids[high])}" if high else "")
    if name == "mfenced":
        return node.get("open", "(") + ",".join(map(text, kids)) + node.get("close", ")")
    if name == "mtable":
        rows = [" & ".join(text(cell) for cell in row) for row in kids]
        return "\\begin{matrix}" + "\\\\".join(rows) + "\\end{matrix}"
    if name in ("mspace", "annotation", "annotation-xml"):
        return ""
    return row_text(node)
