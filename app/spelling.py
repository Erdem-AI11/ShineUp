"""Spell checking while typing, with the checkers Windows itself has (Windows 8 and later).

Every language with a dictionary on the computer counts at the same time: a word is wrong only when it is wrong in all of
them, so a Turkish slide may hold English words. English comes with Shine Up (app/word_book.py) where Windows has none.
Words added here go to the Windows user dictionary, so other apps know them too. Text in a language without a dictionary
is not underlined.

Misspelled words get a red wavy line only in the box being typed in: the line is a highlighter's mark on the
editor's own text, never part of the slide, so a show, a thumbnail or an export never has it."""
import ctypes
import re
import sys
import unicodedata
from ctypes import POINTER, byref, c_int, c_uint, c_ulong, c_void_p, c_wchar_p

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QTextCursor

TAGS = {"tr": "tr-TR", "en": "en-US", "de": "de-DE", "fr": "fr-FR", "es": "es-ES", "it": "it-IT",
        "pt_BR": "pt-BR", "nl": "nl-NL", "az": "az-Latn-AZ", "ru": "ru-RU", "pl": "pl-PL", "id": "id-ID"}
SUGGESTIONS = 5
MOST = 8                     # languages looked at together
WORDS = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
ALPHABETS = {**dict.fromkeys(("ru", "uk", "bg", "be", "mk", "sr", "kk", "ky", "mn", "tt"), "CYRILLIC"), "el": "GREEK", "ar": "ARABIC", "fa": "ARABIC",
             "ur": "ARABIC", "he": "HEBREW", "hi": "DEVANAGARI", "mr": "DEVANAGARI", "ko": "HANGUL", "ka": "GEORGIAN", "hy": "ARMENIAN"}

enabled = True               # the setting; editors look here
_ignored = set()             # "Ignore all", for this session
_checkers = None             # (tag, [Checker])
_english = None              # the dictionary of our own, once read; False when it is not there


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


class _Factory:
    """The spell checkers of this Windows."""

    def __enter__(self):
        ole = ctypes.oledll.ole32
        try:
            ole.CoInitializeEx(None, 2)            # apartment threaded, as Qt's own thread already is
        except OSError:
            pass
        self.pointer = c_void_p()
        ole.CoCreateInstance(byref(_GUID("{7AB36653-1796-484B-BDFA-E74F1DB7C1DC}")), None, 1,
                             byref(_GUID("{8E018A9D-2415-4677-BF08-794EA61F94BB}")), byref(self.pointer))
        return self

    def __exit__(self, *_problem):
        _release(self.pointer)

    def languages(self):
        enum = c_void_p()
        _call(self.pointer, 3, POINTER(c_void_p))(self.pointer, byref(enum))
        try:
            return _strings(enum)
        finally:
            _release(enum)

    def checker(self, tag):
        made = c_void_p()
        _call(self.pointer, 5, c_wchar_p, POINTER(c_void_p))(self.pointer, tag, byref(made))
        return Checker(made, tag) if made else None


def base(tag):
    return tag.split("-")[0].lower()


def _chosen(have, wanted):
    """One dictionary for each language Windows has one for: the wanted regions first, then as Windows lists them."""
    out = []
    for tag in [*[one for one in wanted if one in have], *[one for want in wanted for one in have if base(one) == base(want)], *have]:
        if base(tag) not in map(base, out):
            out.append(tag)
    return out[:MOST]


def _make(tag):
    found = []
    if sys.platform == "win32":
        try:
            name = ctypes.create_unicode_buffer(85)
            here = name.value if ctypes.windll.kernel32.GetUserDefaultLocaleName(name, 85) else ""
            with _Factory() as factory:
                for one in _chosen(factory.languages(), [tag, *([here] if here else []), "en-US"]):
                    try:
                        found.append(factory.checker(one))
                    except OSError:
                        pass
        except (OSError, AttributeError, ValueError):
            pass
    found = [one for one in found if one is not None]
    if not any(base(one.tag) == "en" for one in found):
        book = _own_english()
        if book is not None:
            found.insert(1 if found and tag != "en-US" else 0, book)
    return found


def _own_english():
    global _english
    if _english is None:
        from app.core import APP_DIR
        stems = [APP_DIR / "assets" / "spelling" / name for name in ("en_US", "en_GB")]
        stems = [stem for stem in stems if stem.with_suffix(".dic").is_file() and stem.with_suffix(".aff").is_file()]
        try:
            from app.word_book import BookChecker
            _english = BookChecker(stems) if stems else False
        except (OSError, ValueError, KeyError, IndexError):
            _english = False
    return _english or None


def checkers():
    """The checkers of every language that has a dictionary here, the UI language's first; made once per UI language."""
    global _checkers
    from PySide6.QtWidgets import QApplication
    tag = TAGS.get(getattr(QApplication.instance(), "_shine_language", "tr"), "en-US")
    if _checkers is None or _checkers[0] != tag:
        _checkers = (tag, _make(tag))
    return _checkers[1]


def script(word):
    """The alphabet a word is written in, by the name of its first letter: LATIN, CYRILLIC, GREEK…"""
    letter = next((one for one in word if one.isalpha()), "")
    return unicodedata.name(letter, "").split(" ")[0]


def errors(text):
    """(start, length) of the words that are wrong in every language there is a dictionary for.

    A sentence in a language without one is left alone: there nearly every word would be marked."""
    able = checkers()
    if not able:
        return []
    lists = [one.errors(text) for one in able]
    first = min(lists, key=len)
    alphabets = {ALPHABETS.get(base(one.tag), "LATIN") for one in able}
    wrong = [(a, n) for a, n in first if script(text[a:a + n]) in alphabets
             and all(any(b < a + n and a < b + m for b, m in other) for other in lists if other is not first)]
    words = len([one for one in WORDS.findall(text) if len(one) > 1 and script(one) in alphabets])
    if len(wrong) >= 3 and len(wrong) > words * .6:
        return []
    known = getattr(_app(), "_shine_language", "tr") in {base(one.tag) for one in able} | {"pt_BR"}
    return [] if wrong and not known and len(wrong) >= words else wrong


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance()


def suggest(word, text=""):
    """What may have been meant; first in the language the words around it are in."""
    able = checkers()
    fit = {one: len(one.errors(text)) for one in able} if text else {}
    out = []
    lists = [one.suggest(word) for one in sorted(able, key=lambda one: fit.get(one, 0))]
    for place in range(SUGGESTIONS):
        out += [one[place] for one in (lists if place else lists) if place < len(one) and one[place] not in out]
    first = [one for one in (lists[0] if lists else [])[:3]]
    return list(dict.fromkeys(first + out))[:SUGGESTIONS]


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
            found = errors(text)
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
    if getattr(editor, "_spelling", None) is None:
        # Kept by the editor itself. It must not be made the document's child here: with Qt 6.12.1 opening an editor hung.
        highlighter = editor._spelling = SpellHighlighter(None)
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
    check = next(iter(checkers()), None)
    first = menu.actions()[0] if menu.actions() else None
    added = []
    for suggestion in suggest(word, cursor.block().text()):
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
