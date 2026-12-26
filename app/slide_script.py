"""Slides written as text: one command a line, and the slides come out by themselves.

    slide                      a new slide                 slayt
    title Sea turtles          its title                   başlık
    - a point                  a list (or 1. a point)
    code python 1-2, 4         lines of code up to "end"   kod … son

The words are a fixed list that only says what stands on a slide. Nothing in the text is run, nothing is
fetched, and a picture is only taken from a drive of this computer (never from a network address), so a
text that came from someone else can do no more than make slides."""
import re
from difflib import get_close_matches
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImageReader

from app.code_colours import LANGUAGES, language_of, parts
from app.code_items import new_code, read_focus
from app.core import IMAGE_EXTENSIONS, LANGUAGE_TABLE, SHAPES, current_language, msg
from app.icon_library import folded
from app.limits import MAX_SLIDES
from app.slide_size import put_size, slide_size

# Each command by its English and its Turkish word; a Turkish window writes the second one.
COMMANDS = {
    "slide": ("slide", "slayt"), "title": ("title", "başlık"), "subtitle": ("subtitle", "altbaşlık"), "text": ("text", "metin"),
    "image": ("image", "resim"), "shape": ("shape", "şekil"), "icon": ("icon", "simge"), "code": ("code", "kod"), "end": ("end", "son"),
    "table": ("table", "tablo"), "chart": ("chart", "grafik"), "column": ("column", "sütun"), "theme": ("theme", "tema"),
    "background": ("background", "zemin"), "color": ("color", "renk"), "notes": ("notes", "not"),
}
OTHERS = {"picture": "image", "görsel": "image", "yazı": "text", "arka plan": "background", "arkaplan": "background", "alt başlık": "subtitle",
          "colour": "color", "note": "notes", "notlar": "notes", "bitir": "end", "bitti": "end"}
KNOWN = {**{folded(word): name for name, words in COMMANDS.items() for word in words}, **{folded(word): name for word, name in OTHERS.items()}}
CHARTS = {"column": ("column", "sütun"), "bar": ("bar", "çubuk"), "line": ("line", "çizgi"), "pie": ("pie", "pasta"), "donut": ("donut", "halka")}
COLOURS = {"kirmizi": "#d7263d", "red": "#d7263d", "mavi": "#2563eb", "blue": "#2563eb", "yesil": "#1f9d55", "green": "#1f9d55",
           "sari": "#f5c518", "yellow": "#f5c518", "turuncu": "#f2762e", "orange": "#f2762e", "mor": "#7c3aed", "purple": "#7c3aed",
           "pembe": "#ec4899", "pink": "#ec4899", "siyah": "#111214", "black": "#111214", "beyaz": "#ffffff", "white": "#ffffff",
           "gri": "#8b9098", "gray": "#8b9098", "grey": "#8b9098", "lacivert": "#172b43", "navy": "#172b43", "kahverengi": "#7a4a2b",
           "brown": "#7a4a2b", "turkuaz": "#14b8a6", "turquoise": "#14b8a6"}
MAX_TEXT, MAX_BLOCKS = 200_000, 24


def word_for(command):
    """The command as it is written in this window's language."""
    return COMMANDS[command][1 if current_language() == "tr" else 0]


def ends(line):
    """Does the line end the code above it? Code with such a line of its own (Ruby, Lua) has it as \\end."""
    return KNOWN.get(folded(line)) == "end"


def guarded(code):
    """Code as it stands between its command and "end"."""
    return "\n".join(row.replace(row.strip(), "\\" + row.strip()) if ends(row.strip()) else row for row in code.split("\n"))


def example():
    if current_language() == "tr":
        return ("slayt\nbaşlık Deniz kaplumbağaları\naltbaşlık Yolculuğun hikâyesi\n\nslayt\nbaşlık Neden önemliler?\n- Denizleri temiz tutarlar\n"
                "- Kumsalları beslerler\n- 100 milyon yıldır buradalar\n\nslayt\nbaşlık Yılda kaç yuva?\ngrafik sütun\n2023 = 420\n2024 = 510\n2025 = 640\n")
    return ("slide\ntitle Sea turtles\nsubtitle The story of a journey\n\nslide\ntitle Why do they matter?\n- They keep the seas clean\n"
            "- They feed the beaches\n- They have been here for 100 million years\n\nslide\ntitle Nests in a year\nchart column\n"
            "2023 = 420\n2024 = 510\n2025 = 640\n")


def snippet(command):
    """What a command's button writes."""
    turkish, w = current_language() == "tr", word_for
    say = (lambda tr, en: tr if turkish else en)
    return {"slide": f"\n{w('slide')}\n{w('title')} ", "title": f"{w('title')} ", "text": f"{w('text')} ", "list": "- ",
            "code": f"{w('code')} python\nprint({say(chr(34) + 'Merhaba' + chr(34), chr(34) + 'Hello' + chr(34))})\n{w('end')}\n",
            "table": f"{w('table')}\n" + say("Ad | Puan\nElif | 90\nMert | 85\n", "Name | Points\nAnna | 90\nTom | 85\n"),
            "chart": f"{w('chart')} {CHARTS['column'][turkish]}\n" + say("Elma = 5\nArmut = 8\n", "Apples = 5\nPears = 8\n"),
            "shape": f"{w('shape')} {say('yıldız turuncu', 'star orange')}\n", "icon": f"{w('icon')} {say('roket', 'rocket')}\n",
            "column": f"{w('column')}\n", "theme": f"{w('theme')} ", "background": f"{w('background')} {say('lacivert', 'navy')}\n",
            "notes": f"{w('notes')} "}[command]


class Slide:
    def __init__(self, line, theme=None, ground=None, ink=None):
        self.line, self.theme, self.ground, self.ink = line, theme, ground, ink
        self.title = self.subtitle = None
        self.columns, self.notes = [[]], []

    def blocks(self):
        return [block for column in self.columns for block in column]


class Script:
    """The text read: `slides`, `wrong` ([(line from 0, what is wrong), ...]) and `marks` for its colours."""

    def __init__(self, text, folder=None):
        self.text, self.folder = str(text)[:MAX_TEXT], folder
        self.slides, self.wrong, self.marks = [], [], []
        self.theme = self.ground = self.ink = None
        self.open = None                              # the table or chart that takes the next lines
        self.read()

    # ----- reading ------------------------------------------------------------------------------------------
    def fail(self, words, *values):
        self.wrong.append((self.number, str(msg(words, *values))))
        start = self.start + len(self.line) - len(self.line.lstrip())
        self.marks.append((start, self.start + len(self.line.rstrip()), "wrong"))

    def slide(self):
        if not self.slides:
            self.slides.append(Slide(self.number, self.theme, self.ground, self.ink))
        return self.slides[-1]

    def put(self, kind, **what):
        slide = self.slide()
        if len(slide.blocks()) >= MAX_BLOCKS:
            self.fail("This slide is full. Start a new one.")
            return None
        slide.columns[-1].append({"kind": kind, **what})
        return slide.columns[-1][-1]

    def last(self, kind):
        column = self.slide().columns[-1]
        return column[-1] if column and column[-1]["kind"] == kind else None

    def read(self):
        rows, at, code = self.text.split("\n"), 0, None
        for self.number, self.line in enumerate(rows):
            self.start, bare = at, self.line.strip()
            at += len(self.line) + 1
            if code is not None:
                if ends(bare):
                    self.close_code(code)
                    self.mark(self.line, "keyword")
                    code = None
                else:
                    code["raw"].append(self.line)
                    code["rows"].append(self.line.replace("\\", "", 1) if ends(bare.removeprefix("\\")) else self.line)
                continue
            if not bare or bare.startswith("//"):
                if bare:
                    self.mark(self.line, "comment")
                continue
            code = self.command(bare)
        if code is not None:
            self.close_code(code)
            self.number, self.line, self.start = code["line"], rows[code["line"]], code["start"]
            self.fail("Write “{0}” under the code.", word_for("end"))
        self.marks.sort()

    def close_code(self, code):
        text = "\n".join(code["raw"])
        for first, last, kind in parts(text, code["lang"]):
            self.marks.append((code["at"] + first, code["at"] + last, kind))
        while code["rows"] and not code["rows"][-1].strip():
            code["rows"].pop()

    def mark(self, part, kind, after=0):
        start = self.start + self.line.find(part.strip(), after)
        self.marks.append((start, start + len(part.strip()), kind))

    def command(self, bare):
        """Reads one line; returns the code block it opens, or None."""
        point = re.match(r"([-*•]|\d{1,3}[.)])(?:\s+(.*)|$)", bare)
        if point:
            self.open = None
            block = self.last("list") or self.put("list", points=[])
            if block is not None:
                block["points"].append((point[1][0].isdigit(), point[2] or ""))
            self.mark(point[1], "call")
            return None
        name, rest, word = self.split(bare)
        if self.open is not None and (name is None or "|" in bare and self.open["kind"] == "table") and self.data(bare):
            return None
        self.open = None
        if name is None:
            if bare.startswith("|"):
                self.open = self.put("table", rows=[])
                if self.open is not None:
                    self.data(bare)
                return None
            near = get_close_matches(folded(bare.split()[0]), KNOWN, 1, .7)
            if near:
                self.fail("There is no command “{0}”. Did you mean “{1}”?", bare.split()[0][:30], word_for(KNOWN[near[0]]))
            else:
                self.fail("There is no command “{0}”.", bare.split()[0][:30])
            return None
        self.mark(word, "tag" if name == "slide" else "keyword")
        return getattr(self, "do_" + name)(rest)

    @staticmethod
    def split(bare):
        """(command, what follows it, the word as written); the command is None for any other line."""
        words = bare.split(None, 2)
        if len(words) > 1 and " " in folded(words[0] + " " + words[1]) and folded(words[0] + " " + words[1]) in KNOWN:
            both = bare[:bare.index(words[1], len(words[0])) + len(words[1])]
            return KNOWN[folded(words[0] + " " + words[1])], bare[len(both):].strip(), both
        word = words[0].rstrip(":")
        return KNOWN.get(folded(word)), bare[len(words[0]):].strip(), word

    def data(self, bare):
        if self.open["kind"] == "table":
            if "|" not in bare:
                return False
            if len(self.open["rows"]) < 30:
                self.open["rows"].append([cell.strip() for cell in bare.strip("|").split("|")][:12])
            for spot in re.finditer(r"\|", self.line):
                self.marks.append((self.start + spot.start(), self.start + spot.end(), "keyword"))
            return True
        found = re.match(r"(.*?)\s*[=:]\s*(-?\d{1,12}(?:[.,]\d{1,6})?)\s*%?$", bare)
        if not found or len(self.open["values"]) >= 24:
            return False
        self.open["values"].append((found[1].strip()[:60], float(found[2].replace(",", "."))))
        self.mark(found[2], "number", self.line.rfind(found[2]))
        return True

    def colour(self, words):
        name = words.strip()
        value = COLOURS.get(folded(name)) or (name if re.fullmatch(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})", name) else None)
        if value is None:
            named = QColor(folded(name)) if re.fullmatch(r"[A-Za-z]{3,20}", folded(name)) else QColor()
            value = named.name() if named.isValid() and named.alpha() == 255 else None
        return value

    # ----- the commands -------------------------------------------------------------------------------------
    def do_slide(self, rest):
        if len(self.slides) >= MAX_SLIDES:
            self.fail("A presentation can have up to {0} slides.", MAX_SLIDES)
            return
        self.slides.append(Slide(self.number, self.theme, self.ground, self.ink))
        if rest:
            self.slides[-1].title = rest

    def do_title(self, rest):
        slide = self.slide()
        if slide.title is None and not slide.blocks() and len(slide.columns) == 1:
            slide.title = rest
        else:
            self.put("heading", text=rest)

    def do_subtitle(self, rest):
        self.slide().subtitle = rest

    def do_text(self, rest):
        block = self.last("text")
        if block:
            block["text"] += "\n" + rest
        else:
            self.put("text", text=rest)

    def do_image(self, rest):
        path = self.picture(rest.strip().strip('"“”'))
        if path is None:
            self.fail("The picture was not found. Add it with the Image button.")
        else:
            self.put("image", path=str(path))

    def picture(self, name):
        try:
            if re.match(r"[A-Za-z]:[\\/]", name):
                path = Path(name)
            elif self.folder and re.fullmatch(r"[^\\/:*?\"<>|]+", name) and name.strip("."):
                path = Path(self.folder) / name       # beside the text file that was opened
            else:
                return None
            if path.suffix.lower() in IMAGE_EXTENSIONS and path.is_file() and QImageReader(str(path)).size().isValid():
                return path
        except (OSError, ValueError):
            pass
        return None

    def do_shape(self, rest):
        words, colour = rest.split(), None
        if len(words) > 1:
            colour = self.colour(words[-1])
            if colour:
                words.pop()
        asked = folded(" ".join(words))
        names = {}
        for name in SHAPES:                             # by its name in any of the languages
            for word in LANGUAGE_TABLE.get(name.title(), ()):
                names.setdefault(folded(word), name)
            names[folded(name)] = name
        if asked in names:
            self.put("shape", shape=names[asked], colour=colour)
        else:
            self.fail("There is no shape “{0}”.", " ".join(words)[:40])

    def do_icon(self, rest):
        from app.icon_library import search
        words, colour = rest.split(), None
        if len(words) > 1:
            colour = self.colour(words[-1])
            if colour:
                words.pop()
        found = ()
        for language in dict.fromkeys((current_language(), "tr", "en")):
            found = found or (search(" ".join(words)[:60], language, limit=1) if words else ())
        if found:
            self.put("icon", icon=found[0], colour=colour)
        else:
            self.fail("There is no icon “{0}”.", " ".join(words)[:40])

    def do_code(self, rest):
        self.open = None
        word, _, focus = rest.partition(" ")
        lang = language_of(word) if word else "text"
        if lang is None or lang not in LANGUAGES:
            lang, focus = "text", rest if read_focus(rest) else ""
        block = self.put("code", lang=lang, rows=[], focus=focus.strip()[:400]) or {"lang": lang, "rows": []}
        block.update(raw=[], line=self.number, start=self.start, at=self.start + len(self.line) + 1)
        return block

    def do_end(self, _rest):
        self.fail("There is no code to end here.")

    def do_table(self, _rest):
        self.open = self.put("table", rows=[])

    def do_chart(self, rest):
        asked = folded(rest)
        kind = next((name for name, words in CHARTS.items() if asked in map(folded, words)), None)
        if asked and kind is None:
            self.fail("There is no chart “{0}”. Try: {1}", rest[:40], ", ".join(w[current_language() == "tr"] for w in CHARTS.values()))
            return
        self.open = self.put("chart", chart=kind or "column", values=[])

    def do_column(self, _rest):
        slide = self.slide()
        if len(slide.columns) >= 4:
            self.fail("A slide can have up to {0} columns.", 4)
        elif slide.columns[-1]:
            slide.columns.append([])

    def do_theme(self, rest):
        from app.themes import THEMES
        names = {}
        for key, theme in THEMES.items():
            for word in LANGUAGE_TABLE.get(theme["name"], ()):
                names.setdefault(folded(word), key)
            names[folded(theme["name"])] = names[folded(key)] = key
        key = names.get(folded(rest))
        if key is None:
            self.fail("There is no theme “{0}”.", rest[:40])
            return
        self.theme = key                                # from here on
        if self.slides:
            self.slides[-1].theme = key

    def do_background(self, rest):
        self.paint("ground", rest)

    def do_color(self, rest):
        self.paint("ink", rest)

    def paint(self, part, rest):
        colour = self.colour(rest)
        if colour is None:
            self.fail("There is no colour “{0}”. Try a name, or #ff5a2e.", rest[:40])
        elif self.slides:
            setattr(self.slides[-1], part, colour)
        else:
            setattr(self, part, colour)                 # above the first slide: for all of them

    def do_notes(self, rest):
        self.slide().notes.append(rest)

    # ----- where things are ---------------------------------------------------------------------------------
    def slide_at(self, line):
        """The number of the slide the line belongs to."""
        return max(0, sum(slide.line <= line for slide in self.slides) - 1)


# ----- laying out ----------------------------------------------------------------------------------------------
FLEXIBLE = {"image", "shape", "icon", "code", "table", "chart"}
SIZES = {"text": 24, "list": 26, "heading": 28}


def _measure(words, family, weight, size, width):
    font = QFont(family)
    font.setPixelSize(max(1, round(size)))
    font.setWeight(QFont.Weight(weight))
    metrics = QFontMetricsF(font)
    box = metrics.boundingRect(QRectF(0, 0, max(20, width), 1e6), int(Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextWrapAnywhere), str(words) or " ")
    return max(box.height(), metrics.height()) * 1.02 + 2


def _fitting(words, family, weight, size, width, height, least=16):
    from app.themes import fitting
    size = fitting(words, family, weight, size, width, 1e6, 0, 0)            # no word is broken
    while size > least and _measure(words, family, weight, size, width) > height:
        size -= 2
    return size


def palette(slide):
    from app.themes import derived_theme, theme
    base = theme(slide.theme or "minimal")
    if slide.ground:
        made = derived_theme(slide.ground)
        made.update({key: base[key] for key in ("title_font", "title_weight", "body_font")} if slide.theme else {})
        base = made
    if slide.ink:
        base = {**base, "title": slide.ink, "body": slide.ink}
    return base


def build_page(slide, size=None):
    """One editor page from a slide of the script, in the presentation's size."""
    from app.themes import _text, page
    wide, tall = slide_size({"size": size})
    t, items = palette(slide), []
    made = put_size(page(t, slide.theme, "", items), size)
    made.pop("layout")
    made.pop("transition")
    if not slide.theme or slide.ground:
        made.pop("theme")
    if slide.notes:
        made["speaker_notes"] = "\n".join(slide.notes)
    edge = round(min(wide * .075, 72))
    room = wide - 2 * edge
    title, subtitle, columns = slide.title, slide.subtitle, [column for column in slide.columns if column]
    weight = t["title_weight"]
    if not columns:                                    # a cover: in the middle of the slide
        if title:
            size_ = _fitting(title, t["title_font"], weight, 60, room, tall * .5, 20)
            high = _measure(title, t["title_font"], weight, size_, room)
            low = _measure(subtitle, t["body_font"], 400, 24, room) if subtitle else 0
            top = (tall - high - (low + 14 if low else 0)) / 2
            items.append(_text(t, "title", title, edge, round(top), room, round(high), size_))
            if subtitle:
                items.append(_text(t, "body", subtitle, edge, round(top + high + 14), room, round(low), 24))
        elif subtitle:
            high = _measure(subtitle, t["body_font"], 400, 32, room)
            items.append(_text(t, "body", subtitle, edge, round((tall - high) / 2), room, round(high), 32))
        return made
    top = round(tall * .08)
    if title:
        size_ = _fitting(title, t["title_font"], weight, 40, room, tall * .22, 18)
        high = _measure(title, t["title_font"], weight, size_, room)
        items.append(_text(t, "title", title, edge, top, room, round(high), size_))
        top += round(high) + 6
    if subtitle:
        size_ = _fitting(subtitle, t["body_font"], 400, 20, room, tall * .15, 12)
        high = _measure(subtitle, t["body_font"], 400, size_, room)
        items.append(_text(t, "body", subtitle, edge, top, room, round(high), size_))
        top += round(high) + 6
    top += 14 if title or subtitle else 0
    if wide < tall and len(columns) > 1:
        columns = [[block for column in columns for block in column]]          # an upright slide has no room beside
    between = 28
    each = (room - between * (len(columns) - 1)) / len(columns)
    foot = tall - round(tall * .07)
    share = min(_share(column, t, each, foot - top) for column in columns)     # the same letters in every column
    for number, column in enumerate(columns):
        _lay(items, column, t, edge + number * (each + between), top, each, foot - top, share)
    return made


def _high(block, t, width, share):
    """The height a text block takes with its letters `share` as large."""
    kind, size = block["kind"], max(10, round(SIZES[block["kind"]] * share))
    if kind == "heading":
        return _measure(block["text"], t["title_font"], t["title_weight"], size, width)
    if kind == "text":
        return _measure(block["text"], t["body_font"], 400, size, width)
    return sum(_measure(words, t["body_font"], 400, size, width - size * 1.6) + size * .35 for _numbered, words in block["points"])


GAP, LEAST = 14, 110


def _share(column, t, width, height):
    loose = sum(block["kind"] in FLEXIBLE for block in column)
    space = height - GAP * (len(column) - 1) - loose * min(LEAST, height / max(1, len(column)) * .8)
    share = 1.0
    while share > .42 and sum(_high(block, t, width, share) for block in column if block["kind"] not in FLEXIBLE) > space:
        share -= .06
    return share


def _lay(items, column, t, x, y, width, height, share):
    from app.lists import store
    from app.themes import _text
    fixed = [None if block["kind"] in FLEXIBLE else _high(block, t, width, share) for block in column]
    loose = fixed.count(None)
    each = max(24, (height - GAP * (len(column) - 1) - sum(value or 0 for value in fixed)) / loose) if loose else 0
    for block, high in zip(column, fixed):
        kind = block["kind"]
        if high is not None:
            size = max(10, round(SIZES[kind] * share))
            if kind == "list":
                item = _text(t, "body", "\n".join(words for _n, words in block["points"]), round(x), round(y), round(width), round(high), size,
                             line=round(size * .35, 1))
                store(item, [{"kind": "number" if numbered else "bullet", "lvl": 0} for numbered, _words in block["points"]])
            else:
                item = _text(t, "title" if kind == "heading" else "body", block["text"], round(x), round(y), round(width), round(high), size)
            items.append(item)
            y += high + GAP
        else:
            y += _loose(items, block, t, x, y, width, each) + GAP


def _loose(items, block, t, x, y, width, height):
    """An object that takes the room it is given; returns the height it took."""
    from app.shape_forms import ASPECT
    kind = block["kind"]
    if kind == "code":
        from app.code_items import fitted_box
        text = "\n".join(block["rows"])
        dark = QColor(t["background"]).lightnessF() >= .5       # a dark box on a light slide, and the other way round
        tall = min(height, fitted_box(text, width / .86, 1e5, 44)[1])
        item = new_code(x, y, width, tall, text, block["lang"], "dark" if dark else "light")
        item["focus"] = block["focus"]
    elif kind == "table":
        from app.table_items import new_table
        rows = block["rows"] or [["", ""]]
        across = max(map(len, rows))
        tall = min(height, 44 * len(rows))
        item = new_table(len(rows), across, x, y, width, tall)
        item["cells"] = [row + [""] * (across - len(row)) for row in rows]
        item.update(fill=t["background"], header_fill=t["accent"], border=t["soft"], color=QColor(t["title"]), font_family=t["body_font"],
                    font=max(8, min(18, round(tall / len(rows) * .42))))
    elif kind == "chart":
        from app.charts import sample_chart
        item, tall = sample_chart(block["chart"], t), height
        values = block["values"]
        if values:
            item.update(labels=[name for name, _value in values], series=[{"name": "", "values": [value for _name, value in values]}],
                        show_legend=block["chart"] in ("pie", "donut"))
        item.update(x=round(x), y=round(y), w=round(width), h=round(tall))
    else:
        if kind == "image":
            size = QImageReader(block["path"]).size()
            ratio = size.width() / max(1, size.height())
        elif kind == "icon":
            from app.icon_library import size_for
            across, down = size_for(block["icon"])
            ratio = across / max(1, down)
        else:
            ratio = ASPECT.get(block["shape"], 1)
        most = height if kind == "image" else min(height, 260)
        wide = min(width, most * ratio)
        tall = wide / ratio
        item = {"type": "image" if kind == "image" else "shape", "x": round(x + (width - wide) / 2), "y": round(y), "w": max(1, round(wide)),
                "h": max(1, round(tall)), "font": 36, "opacity": 100, "color": QColor(block.get("colour") or t["accent"])}
        if kind == "image":
            item["path"] = block["path"]
        else:
            item.update(shape="icon" if kind == "icon" else block["shape"], thickness=4, dash="Solid", **({} if block.get("colour") else {"role": "accent"}))
            if kind == "icon":
                item.update(icon=block["icon"], icon_style="outline", icon_weight=100)
    items.append(item)
    return tall


def build(script, size=None):
    """Every page of the presentation."""
    return [build_page(slide, size) for slide in script.slides]
