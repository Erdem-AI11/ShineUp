"""Spell checking while typing, with the checker Windows itself has (Windows 8 and later).

No dictionaries come with Shine Up: Windows checks in the languages installed on the computer, and words
added here go to the Windows user dictionary, so other apps know them too. Elsewhere (and where Windows has
no checker for the language) nothing is underlined and nothing is said.

Misspelled words get a red wavy line only in the box being typed in: the line is a highlighter's mark on the
editor's own text, never part of the slide, so a show, a thumbnail or an export never has it."""
import ctypes
import sys
from ctypes import POINTER, byref, c_int, c_uint, c_ulong, c_void_p, c_wchar_p

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QTextCursor

TAGS = {"tr": "tr-TR", "en": "en-US", "de": "de-DE", "fr": "fr-FR", "es": "es-ES", "it": "it-IT",
        "pt_BR": "pt-BR", "nl": "nl-NL", "az": "az-Latn-AZ", "ru": "ru-RU", "pl": "pl-PL", "id": "id-ID"}
SUGGESTIONS = 5

enabled = True               # the setting; editors look here
_ignored = set()             # "Ignore all", for this session
_checker = None              # (tag, Checker or None)


# ----- the Windows checker through COM, with ctypes alone --------------------------------------------------
class _GUID(ctypes.Structure):
    _fields_ = [("a", c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        super().__init__()
        ctypes.oledll.ole32.CLSIDFromString(c_wchar_p(text), byref(self))


def _call(pointer, index, *types):
    """The method at `index` of a COM interface, ready to call with its arguments after `self`."""
    table = ctypes.cast(ctypes.cast(pointer, POINTER(c_void_p))[0], POINTER(c_void_p))
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *types)(table[index])


def _release(pointer):
    if pointer:
        ctypes.WINFUNCTYPE(c_ulong, c_void_p)(ctypes.cast(ctypes.cast(pointer, POINTER(c_void_p))[0],
                                                          POINTER(c_void_p))[2])(pointer)


def _strings(enum):
    """Everything an IEnumString gives, freed as it is read."""
    out = []
    word, got = c_void_p(), c_ulong()
    while _call(enum, 3, c_ulong, POINTER(c_void_p), POINTER(c_ulong))(enum, 1, byref(word), byref(got)) == 0 and got.value:
        out.append(ctypes.wstring_at(word.value))
        ctypes.windll.ole32.CoTaskMemFree(word)
    return out


class Checker:
    def __init__(self, pointer, tag):
        self.pointer, self.tag = pointer, tag

    def errors(self, text):
        """(start, length) of each misspelled word, in the text's own characters."""
        enum = c_void_p()
        try:
            _call(self.pointer, 4, c_wchar_p, POINTER(c_void_p))(self.pointer, text, byref(enum))
        except OSError:
            return []
        found = []
        error = c_void_p()
        units = _utf16_to_index(text)
        try:
            while True:
                try:
                    if _call(enum, 3, POINTER(c_void_p))(enum, byref(error)) != 0 or not error:
                        break
                except OSError:
                    break
                start, length = c_uint(), c_uint()
                _call(error, 3, POINTER(c_uint))(error, byref(start))
                _call(error, 4, POINTER(c_uint))(error, byref(length))
                _release(error)
                error = c_void_p()
                a, b = units(start.value), units(start.value + length.value)
                found.append((a, b - a))
        finally:
            _release(enum)
        return found

    def suggest(self, word):
        enum = c_void_p()
        try:
            _call(self.pointer, 5, c_wchar_p, POINTER(c_void_p))(self.pointer, word, byref(enum))
            return _strings(enum)[:SUGGESTIONS]
        except OSError:
            return []
        finally:
            _release(enum)

    def add(self, word):
        try:
            _call(self.pointer, 6, c_wchar_p)(self.pointer, word)
        except OSError:
            pass

    def remove(self, word):
        """Takes a word added with add() out of the Windows user dictionary again (ISpellChecker2)."""
        second = c_void_p()
        try:
            _call(self.pointer, 0, POINTER(_GUID), POINTER(c_void_p))(
                self.pointer, byref(_GUID("{E7ED1C71-87F7-4378-A840-C9200DACEE47}")), byref(second))
            _call(second, 17, c_wchar_p)(second, word)
        except OSError:
            pass
        finally:
            _release(second)

    def ignore(self, word):
        try:
            _call(self.pointer, 7, c_wchar_p)(self.pointer, word)
        except OSError:
            pass


def _utf16_to_index(text):
    """Windows counts in UTF-16 units; Python in characters. They differ only past an emoji or the like."""
    if all(ord(ch) < 0x10000 for ch in text):
        return lambda unit: unit
    marks, unit = {}, 0
    for index, ch in enumerate(text):
        marks[unit] = index
        unit += 2 if ord(ch) >= 0x10000 else 1
    marks[unit] = len(text)
    return lambda u: marks.get(u, len(text))


def _make(tag):
    if sys.platform != "win32":
        return None
    try:
        ole = ctypes.oledll.ole32
        try:
            ole.CoInitializeEx(None, 2)            # apartment threaded, as Qt's own thread already is
        except OSError:
            pass
        factory = c_void_p()
        ole.CoCreateInstance(byref(_GUID("{7AB36653-1796-484B-BDFA-E74F1DB7C1DC}")), None, 1,
                             byref(_GUID("{8E018A9D-2415-4677-BF08-794EA61F94BB}")), byref(factory))
        try:
            tags = [tag]
            # The UI language first; else the language Windows itself is set to.
            name = ctypes.create_unicode_buffer(85)
            if ctypes.windll.kernel32.GetUserDefaultLocaleName(name, 85):
                tags.append(name.value)
            for one in tags:
                supported = c_int()
                _call(factory, 4, c_wchar_p, POINTER(c_int))(factory, one, byref(supported))
                if supported.value:
                    checker = c_void_p()
                    _call(factory, 5, c_wchar_p, POINTER(c_void_p))(factory, one, byref(checker))
                    if checker:
                        return Checker(checker, one)
        finally:
            _release(factory)
    except (OSError, AttributeError, ValueError):
        return None
    return None


def checker():
    """The checker for the UI language, made once per language."""
    global _checker
    from PySide6.QtWidgets import QApplication
    tag = TAGS.get(getattr(QApplication.instance(), "_shine_language", "tr"), "en-US")
    if _checker is None or _checker[0] != tag:
        _checker = (tag, _make(tag))
    return _checker[1]


# ----- in the editors --------------------------------------------------------------------------------------
class SpellHighlighter(QSyntaxHighlighter):
    """The red wavy line under each misspelled word of one editor."""

    def __init__(self, document):
        super().__init__(document)
        self.mark = QTextCharFormat()
        self.mark.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        self.mark.setUnderlineColor(QColor("#e5484d"))
        self.cache = {}

    def misspelled(self, text):
        if not enabled or not text.strip():
            return []
        if text not in self.cache:
            check = checker()
            found = check.errors(text) if check is not None else []
            if len(self.cache) > 400:
                self.cache.clear()
            self.cache[text] = found
        return [(a, n) for a, n in self.cache[text] if text[a:a + n].lower() not in _ignored]

    def highlightBlock(self, text):
        for start, length in self.misspelled(text):
            self.setFormat(start, length, self.mark)

    def forget(self):
        self.cache.clear()
        self.quietly(self.rehighlight)

    def quietly(self, work):
        """Marking words changes no text: the editor must not say it was edited (that would count as a
        change to the slide)."""
        editor = getattr(self, "editor", None)
        blocked = editor.blockSignals(True) if editor is not None else None
        try:
            work()
        finally:
            if editor is not None:
                editor.blockSignals(blocked)


def attach(editor):
    """Spell checking in a QTextEdit or QPlainTextEdit; returns its highlighter."""
    if getattr(editor, "_spelling", None) is None and sys.platform == "win32":
        highlighter = editor._spelling = SpellHighlighter(None)
        highlighter.setParent(editor.document())
        highlighter.editor = editor

        def start():
            highlighter.setDocument(editor.document())
            highlighter.rehighlight()
        highlighter.quietly(start)
    return getattr(editor, "_spelling", None)


def word_at(editor, pos):
    """The misspelled word under a point of the editor: (cursor selecting it, word) or None."""
    highlighter = getattr(editor, "_spelling", None)
    if highlighter is None or not enabled:
        return None
    cursor = editor.cursorForPosition(pos)
    block = cursor.block()
    at = cursor.positionInBlock()
    for start, length in highlighter.misspelled(block.text()):
        if start <= at <= start + length:
            chosen = QTextCursor(block)
            chosen.setPosition(block.position() + start)
            chosen.setPosition(block.position() + start + length, QTextCursor.MoveMode.KeepAnchor)
            return chosen, block.text()[start:start + length]
    return None


def fill_menu(editor, menu, pos):
    """Suggestions, Add to dictionary and Ignore at the top of a menu, when the word under `pos` is
    misspelled. Returns whether anything was added."""
    from app.core import menu_caption, msg
    found = word_at(editor, pos)
    if found is None:
        return False
    cursor, word = found
    check = checker()
    first = menu.actions()[0] if menu.actions() else None
    added = []
    for suggestion in (check.suggest(word) if check is not None else []):
        action = menu.addAction(suggestion)
        font = action.font()
        font.setBold(True)
        action.setFont(font)
        action.triggered.connect(lambda _=False, s=suggestion, c=cursor: c.insertText(s))
        added.append(action)
    if not added:
        none = menu.addAction(str(msg("No suggestions")))
        none.setEnabled(False)
        added.append(none)
    highlighter = editor._spelling

    def add_word():
        if check is not None:
            check.add(word)
        highlighter.forget()

    def ignore_once():
        if check is not None:
            check.ignore(word)
        highlighter.forget()

    def ignore_all():
        _ignored.add(word.lower())
        highlighter.forget()

    added.append(menu.addSeparator())
    for caption, act in (("Add to dictionary", add_word), ("Ignore", ignore_once), ("Ignore all", ignore_all)):
        action = menu_caption(menu, "addAction", msg(caption))
        action.triggered.connect(act)
        added.append(action)
    separator = menu.addSeparator()
    added.append(separator)
    if first is not None:
        for action in added:
            menu.removeAction(action)
        menu.insertActions(first, added)
    else:
        menu.removeAction(separator)
    return True


def set_enabled(on, editors=()):
    global enabled
    enabled = bool(on)
    for editor in editors:
        highlighter = getattr(editor, "_spelling", None)
        if highlighter is not None:
            highlighter.forget()
