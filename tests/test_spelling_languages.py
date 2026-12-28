"""Spelling in several languages at once, and the dictionary of our own."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication  # noqa: E402

application = QApplication.instance() or QApplication([])
application._shine_language = "tr"
from app import spelling  # noqa: E402
from app.word_book import BookChecker  # noqa: E402

ROOM = Path(tempfile.mkdtemp())
(ROOM / "x.aff").write_text("""SET UTF-8
NOSUGGEST !
REP 2
REP teh the
REP alot a_lot
PFX U Y 1
PFX U 0 un .
SFX S Y 3
SFX S y ies [^aeiou]y
SFX S 0 s [aeiou]y
SFX S 0 s [^sxzhy]
SFX D Y 3
SFX D 0 d e
SFX D y ied [^aeiou]y
SFX D 0 ed [^ey]
""", encoding="utf-8")
(ROOM / "x.dic").write_text("14\nthe\na\nlot\ncity/S\nday/S\nlock/USD\nParis\nright\nway\nto\nis\ndo\ndon't\nbad/!\n", encoding="utf-8")
book = BookChecker([ROOM / "x"])
assert all(book.knows(w) for w in ("cities", "days", "unlocked", "unlocks", "locked", "Paris", "The", "PARIS", "don’t", "city's", "days'")), book.words
assert not any(book.knows(w) for w in ("citys", "paris", "unday", "bad", "xyz"))
text = "Teh city, 1st www.site.com me@x.com citys"
assert [text[a:a + n] for a, n in book.errors(text)] == ["Teh", "citys"]
assert book.suggest("Teh")[0] == "The" and book.suggest("alot")[0] == "a lot" and "right" in book.suggest("rihgt") and "city" in book.suggest("citty")


class Few:
    def __init__(self, tag, words):
        self.tag, self.words = tag, set(words.split())

    def errors(self, words):
        return [(m.start(), len(m.group())) for m in spelling.WORDS.finditer(words) if m.group().lower() not in self.words]

    def suggest(self, _word):
        return [self.tag + str(n) for n in range(5)]


def wrong(words):
    return [words[a:a + n] for a, n in spelling.errors(words)]


spelling._checkers = ("tr-TR", [Few("tr-TR", "bugün hava güzel çok"), Few("en-US", "the right way is this")])
assert wrong("Bugün hava right güzell") == ["güzell"]
assert wrong("this is teh way") == ["teh"]
assert wrong("Das ist ein schöner Tag") == [] and wrong("Это день") == []
assert wrong("yanlız") == ["yanlız"]
assert spelling.suggest("teh", "this is teh way")[0] == "en-US0" and spelling.suggest("güzell", "hava güzell")[0] == "tr-TR0"
spelling._checkers = ("tr-TR", [])
assert wrong("anything") == []
assert spelling._chosen(["en-GB", "en-US", "tr-TR", "de-AT", "de-DE"], ["tr-TR", "en-US"]) == ["tr-TR", "en-US", "de-AT"]
print("ok")
