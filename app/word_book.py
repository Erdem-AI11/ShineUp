"""A dictionary that comes with Shine Up, for a language Windows has none for: word lists in the way of Hunspell
(assets/spelling/<name>.dic and .aff), read without any other program. Made for English: endings and beginnings, no
compounds."""
import re
from pathlib import Path

WORD = re.compile(r"(?<!\w)[^\W\d_]+(?:['’][^\W\d_]+)*(?!\w)")
ADDRESS = re.compile(r"\S*(?:@|://|www\.|\w\.\w|[\\_/])\S*")
LETTERS = "etaoinshrdlucmfwypvbgkjqxz'"


class _Rule:
    def __init__(self, cut, add, where, front):
        self.cut, self.add, self.front = "" if cut == "0" else cut, "" if add == "0" else add.split("/")[0], front
        self.where = None if where == "." else re.compile(("^" + where) if front else (where + "$"))

    def on(self, word):
        if self.where is not None and not self.where.search(word):
            return None
        if self.front:
            return self.add + word[len(self.cut):] if word.startswith(self.cut) else None
        return (word[:-len(self.cut)] if self.cut else word) + self.add if word.endswith(self.cut) else None


def read_words(stem):
    """(every form of every word, [(often written, meant)])."""
    rules, cross, swaps, hidden, need = {}, {}, [], set(), ""
    for line in Path(f"{stem}.aff").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] in ("PFX", "SFX"):
            if len(parts) == 4 and parts[2] in "YN" and parts[3].isdigit():
                cross[parts[1]] = parts[2] == "Y"
                rules.setdefault(parts[1], [])
            else:
                rules[parts[1]].append(_Rule(parts[2], parts[3], parts[4] if len(parts) > 4 else ".", parts[0] == "PFX"))
        elif len(parts) == 3 and parts[0] == "REP":
            swaps.append((parts[1].strip("^$"), parts[2].replace("_", " ")))
        elif len(parts) == 2 and parts[0] in ("NOSUGGEST", "FORBIDDENWORD", "ONLYINCOMPOUND"):
            hidden.add(parts[1])
        elif len(parts) == 2 and parts[0] == "NEEDAFFIX":
            need = parts[1]
    words = set()
    for line in Path(f"{stem}.dic").read_text(encoding="utf-8").splitlines()[1:]:
        word, _, flags = line.split("\t")[0].strip().partition("/")
        flags = flags.split(" ")[0]
        if not word or any(flag in hidden for flag in flags):
            continue
        ends, fronts = [], []
        for flag in flags:
            for rule in rules.get(flag, ()):
                form = rule.on(word)
                if form:
                    (fronts if rule.front else ends).append((form, rule, cross.get(flag)))
        if not need or need not in flags:
            words.add(word)
        words.update(form for form, _rule, _both in ends + fronts)
        for form, _rule, both in ends:
            if both:
                words.update(made for _f, rule, too in fronts if too for made in (rule.on(form),) if made)
    return words, swaps


class BookChecker:
    """The same calls as app/spelling.py's Checker."""

    def __init__(self, stems, tag="en"):
        self.tag, self.words, self.swaps = tag, set(), []
        for stem in stems:
            words, swaps = read_words(stem)
            self.words |= words
            self.swaps += [one for one in swaps if one not in self.swaps]
        self.passed = set()

    def knows(self, word):
        word = word.replace("’", "'")
        if word in self.words or word in self.passed or word.lower() in self.words:
            return True
        if word.isupper() and (word.capitalize() in self.words or len(word) < 2):
            return True
        return word.endswith("'s") and self.knows(word[:-2]) or word.endswith("s'") and self.knows(word[:-1])

    def errors(self, text):
        text = ADDRESS.sub(lambda m: " " * len(m.group()), text)
        return [(m.start(), len(m.group())) for m in WORD.finditer(text) if len(m.group()) > 1 and not self.knows(m.group())]

    def near(self, word):
        parts = [(word[:n], word[n:]) for n in range(len(word) + 1)]
        for a, b in parts:
            if len(b) > 1:
                yield a + b[1] + b[0] + b[2:]
        for a, b in parts:
            if b:
                yield a + b[1:]
        for a, b in parts:
            for letter in LETTERS:
                if b:
                    yield a + letter + b[1:]
                yield a + letter + b

    def suggest(self, word):
        low, found = word.replace("’", "'").lower(), []

        def take(form):
            whole = form if form in self.words else form.capitalize() if form.capitalize() in self.words else \
                form if " " in form and all(self.knows(one) for one in form.split()) else None
            if whole and whole not in found:
                found.append(whole)
        for often, meant in self.swaps:
            at = low.find(often)
            while at >= 0:
                take(low[:at] + meant + low[at + len(often):])
                at = low.find(often, at + 1)
        for form in self.near(low):
            take(form)
        if not found and 3 < len(low) < 13:
            for form in dict.fromkeys(self.near(low)):
                for more in self.near(form):
                    if more in self.words:
                        take(more)
                if len(found) > 12:
                    break
        # The first letter is seldom the wrong one, and neither is the length.
        found.sort(key=lambda one: (one[:1].lower() != low[:1], abs(len(one) - len(low))))
        return [one.upper() if word.isupper() and len(word) > 1 else one[:1].upper() + one[1:] if word[:1].isupper() else one for one in found[:5]]

    def add(self, word):
        self.passed.add(word)

    ignore = add

    def remove(self, word):
        self.passed.discard(word)
