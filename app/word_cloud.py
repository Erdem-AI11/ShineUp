"""The word cloud: the object on a slide, how its words are counted and laid out, and its drawing.

    {"type": "cloud", "x", "y", "w", "h", "source": what was written, "split": True (a text, word by word) or False (one entry a line),
     "skip": [keys of words taken out], "boost": {key: how much more or less often it counts}, "upright": False,
     "words": [["Su", 7], ...] (the most frequent first), "colors": ["#...", ...], "font_family", "color", "opacity",
     "text": the words, one per line (what a Shine Up without the cloud shows)}
The words are laid out from the middle outwards, the biggest first, by their real outlines, so that small ones fill the gaps.
"""
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QTransform

from app.font_fallback import qfont

MOST_WORDS, LONGEST_WORD, LONGEST_ENTRY, MOST_TEXT = 80, 30, 60, 200_000
COLORS = ("#EA3D14", "#2F80C8", "#2E9E6B", "#8A5CC9", "#D9578A", "#C98A1B")
PALETTES = (COLORS, ("#1F6FB5", "#2A9BB8", "#4B62B8", "#174A7C"), ("#D9480F", "#C2255C", "#B7791F", "#8C2F1B"),
            ("#2B8A3E", "#5C940D", "#0B7A75", "#1F5F3A"), ("#4A515B",))

# Little words that say nothing about a text. Only left out of running text, never out of a list somebody wrote.
SMALL = {name: frozenset(words.split()) for name, words in {
    "tr": "ve ile bir bu şu o da de ki mi mı mu mü için gibi kadar daha çok en ama fakat ancak veya ya ise değil var yok olan olarak "
          "olduğu oldu olur her hem ne ben sen biz siz onlar onun bunun şey diye sonra önce göre bunu onu bana sana bazı tüm bütün",
    "en": "the a an and or but if of to in on at by for from with as is are was were be been being it its this that these those he she "
          "they we you i me my your his her their our not no so than then there here have has had do does did will would can could "
          "should may might about into over also which who whom what when where how all any some such just more most very",
    "de": "der die das den dem des ein eine einen einem einer eines und oder aber wenn dass ist sind war waren sein wird werden hat haben "
          "ich du er sie es wir ihr nicht kein keine zu im in am an auf aus bei mit von vom zum zur für als auch noch nur sich so wie "
          "um über nach vor durch man mehr sehr",
    "fr": "le la les un une des du de et ou mais si que qui quoi dont où est sont était être a ont avoir je tu il elle on nous vous ils "
          "elles ce cet cette ces se sa son ses mon ma mes leur leurs ne pas plus par pour dans sur avec sans sous au aux en y comme très",
    "es": "el la los las un una unos unas y o u pero si que quien de del a al en con por para sin sobre es son era ser está están fue ha "
          "han haber yo tú él ella nosotros ellos se su sus mi mis lo le les no más muy como este esta estos estas ese esa también ya",
    "it": "il lo la i gli le un uno una e o ma se che chi di del della dei delle a al alla in nel nella con per da dal su sul è sono era "
          "essere ha hanno io tu lui lei noi voi loro si suo sua mio non più come questo questa anche molto ci",
    "pt": "o a os as um uma e ou mas se que quem de do da dos das em no na nos nas com por para sem sobre é são era ser está foi há tem eu "
          "tu ele ela nós eles seu sua meu minha não mais como este esta isso também muito ao à",
    "nl": "de het een en of maar als dat die dit deze is zijn was waren wordt worden heeft hebben ik je jij hij zij ze we wij u niet geen "
          "te in op aan van voor met bij door uit naar over om ook nog dan er zo hoe wat meer zeer",
    "az": "və ilə bir bu o da də ki mı mi mu mü üçün kimi qədər daha çox ən amma lakin ancaq yaxud ya isə deyil var yox olan olaraq hər həm "
          "nə mən sən biz siz onlar onun sonra əvvəl görə bunu onu bütün",
    "ru": "и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее её мне было вот от меня о из ему "
          "для мы их при это этот эта эти или если был была были быть есть чем уже также очень",
    "pl": "i w we z ze na do o u od po za dla przez przy pod nad jest są był była było być nie tak że to ten ta te tego tej się jak ale "
          "lub albo oraz a ja ty on ona ono my wy oni jego jej ich co kto który która które także już bardzo",
    "id": "dan di ke dari yang untuk dengan pada adalah ini itu atau tetapi tapi jika karena sebagai oleh dalam tidak bukan akan telah "
          "sudah saya kamu dia kami kita mereka juga lebih sangat ada bisa dapat para",
}.items()}


# ----- counting --------------------------------------------------------------------------------
def fold(word, turkish=False):
    """What makes two spellings one word: only capitals. A bare I is ı in Turkish and i elsewhere, so "SINIR" stays with "sınır"
    and never with "sinir"."""
    return word.replace("İ", "i").replace("I", "ı" if turkish else "i").lower()


def clean(text):
    """Text as other programs hand it over, made plain: a letter and its accent as one, no invisible marks inside words."""
    return re.sub("[\u00ad\u200b\u2060\ufeff]", "", unicodedata.normalize("NFC", str(text or "")[:MOST_TEXT]))


def entries(text):
    """What a list holds, without the bullets or the numbers it was written with."""
    lines = [line.strip() for line in re.split(r"[\n\r\u2028\u2029]", text) if line.strip()]
    lines = [re.sub(r"^(?:[-–—*]\s+|[•▪‣●○◦·]\s*)", "", line) for line in lines]
    numbered = [re.match(r"(\d{1,3})[.)]\s+(.+)", line) for line in lines]
    if len(lines) > 2 and all(numbered) and [int(one[1]) for one in numbered] == list(range(1, len(lines) + 1)) \
            and len({one[2] for one in numbered}) > 1:     # "1. Murat" alone is a name
        lines = [one[2] for one in numbered]
    return [" ".join(piece.split()) for line in lines for piece in re.split(r"[\t;,،؛、，；]", line) if piece.strip()]


def shortened(entry):
    """An entry too long for a cloud, cut between two words."""
    if len(entry) <= LONGEST_ENTRY:
        return entry
    return (entry[:LONGEST_ENTRY - 1].rsplit(" ", 1)[0] if " " in entry[:LONGEST_ENTRY - 1] else entry[:LONGEST_ENTRY - 1]) + "…"


@lru_cache(maxsize=1)
def _word_pattern():
    """A word: letters with the signs written on them (Hindi and Arabic vowels), and numbers with their points."""
    signs = "".join(re.escape(chr(n)) for n in range(0x300, 0x10000) if unicodedata.category(chr(n)) in ("Mn", "Mc")) + "\u200c\u200d"
    letter = rf"[^\W_][{signs}]*"
    return re.compile(rf"\d+(?:[.,]\d+)+(?![^\W_])|(?:{letter})+(?:['\-](?:{letter})+)*")


def is_list(text):
    """Written as a list (short entries under each other or between commas), not as sentences."""
    pieces = entries(clean(text))
    return len(pieces) > 1 and all(len(piece.split()) <= 3 for piece in pieces)


def _language(words, usual):
    """The language whose little words a text has most of. Different ones count, not how often: "su" is water in Turkish and a
    little word in Spanish, and a text about water is full of it. One alone says nothing."""
    seen = set(words)
    hits = {name: len(seen & small) for name, small in SMALL.items()}
    best = max(hits, key=lambda name: (hits[name], name == usual))
    return best if hits[best] > 1 else usual


def pieces_of(text, split, language="en"):
    text = clean(text)
    if not split:
        return [shortened(entry) for entry in entries(text)]
    text = re.sub(r"(?<=[^\W_])[’‘ʼ`´′](?=[^\W_])", "'", text)
    # A word broken at the end of a line, as in a PDF, is one word.
    text = re.sub(r"(?<=[^\W\d_])-[ \t]*\r?\n[ \t]*([^\W\d_])", lambda m: m[1] if m[1].islower() else m[0], text)
    found = _word_pattern().findall(text)
    speaks = _language([fold(word, language in ("tr", "az")) for word in found], language)
    small, made = SMALL.get(speaks, frozenset()), []
    for word in found:
        head, mark, tail = word.partition("'")
        if mark and speaks in ("tr", "az"):                # Ankara'nın is Ankara
            word = head
        elif mark and speaks in ("fr", "it") and len(head) < 6 and len(tail) > 1:
            word = tail                                    # l'eau is eau
        elif mark and speaks == "en" and tail.lower() in ("s", "m", "re", "ve", "ll", "d"):
            word = head
        elif mark and speaks == "en" and tail.lower() == "t":
            continue                                       # don't, can't
        if len(word) > 1 and not (word[0].isdigit() and not any(c.isalpha() for c in word) and sum(c.isdigit() for c in word) < 3) and fold(word, speaks in ("tr", "az")) not in small:
            made.append(word[:LONGEST_WORD])
    return made


def gather(pairs, language="en", sentences=False):
    """[(key, the spelling used most, how often)] of (word, how often) pairs, the most frequent first. In `sentences` a capital
    may only be there because a sentence begins: one small spelling is enough to show the word small."""
    turkish = language in ("tr", "az")
    plain = {fold(word) for word, _n in pairs if "I" not in word}       # their spelling leaves no doubt
    order, count, looks = {}, Counter(), {}
    for word, often in pairs:
        key = fold(word)
        if "I" in word:
            own = turkish or bool(re.search("[ğşıİĞŞ]", word))
            first, other = fold(word, own), fold(word, not own)
            key = other if first not in plain and other in plain else first
        order.setdefault(key, len(order))
        count[key] += often
        looks.setdefault(key, Counter())[word] += often
    return [(key, max(looks[key], key=lambda w: (sentences and w.islower(), looks[key][w], w.islower(), not w.isupper())), count[key])
            for key in sorted(order, key=lambda k: (-count[k], order[k]))]


def read_words(source, split, skip=(), boost=None, language="en"):
    """[(key, word, weight)] as the cloud shows them."""
    skip, boost, made = set(skip or ()), boost or {}, []
    for key, word, often in gather([(piece, 1) for piece in pieces_of(source, split, language)], language, split):
        if key not in skip:
            made.append((key, word, max(1, often + int(boost.get(key, 0)))))
    made.sort(key=lambda one: -one[2])                     # stays in the order written where they are equal
    return made[:MOST_WORDS]


def new_cloud(x, y, w, h, colors=None, family="Segoe UI"):
    return {"type": "cloud", "x": round(x), "y": round(y), "w": round(w), "h": round(h), "source": "", "split": True, "skip": [],
            "boost": {}, "upright": False, "words": [], "text": "", "colors": list(colors or COLORS), "font_family": family,
            "font": 24, "color": QColor("#1f2328"), "opacity": 100}


def words_text(item):
    """What a cloud says in one line, for the list of layers."""
    if item.get("live"):
        return str(item.get("question") or "").strip()
    return ", ".join(word for word, _weight in words_of(item)[:4])


def put_words(item, words):
    item["words"] = [[word, weight] for _key, word, weight in words]
    item["text"] = "\n".join(word for word, _weight in item["words"])


def words_of(item):
    """The words of a saved cloud, whatever a file holds."""
    made = []
    for pair in item.get("words") or []:
        try:
            word, weight = str(pair[0]).strip()[:LONGEST_ENTRY], float(pair[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if word and weight > 0 and math.isfinite(weight):
            made.append((word, weight))
    return made[:MOST_WORDS]


# ----- laying out --------------------------------------------------------------------------------
BIG = 34                            # the biggest word's letters, in squares of the grid words are tried on
_paths, _layouts = {}, {}


def word_path(word, family):
    """A word's outline with letters 100 high, its middle at the origin."""
    key = (word, family)
    path = _paths.get(key)
    if path is None:
        font = qfont(family)
        font.setPixelSize(100)
        font.setBold(True)
        path = QPainterPath()
        path.addText(0, 0, font, word)
        box = path.boundingRect()
        path.translate(-box.center().x(), -box.center().y())
        if len(_paths) > 600:
            _paths.clear()
        _paths[key] = path
    return path


def _mask(path, size, upright):
    """The squares a word covers, with a little air around it: (left, top, one number a row)."""
    turn = QTransform()
    if upright:
        turn.rotate(-90)
    turn.scale(size / 100, size / 100)
    path = turn.map(path)
    box = path.boundingRect()
    left, top = math.floor(box.left()) - 2, math.floor(box.top()) - 2
    wide, high = math.ceil(box.right()) + 3 - left, math.ceil(box.bottom()) + 3 - top
    image = QImage(wide, high, QImage.Format.Format_Grayscale8)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(-left, -top)
    painter.fillPath(path, QColor("white"))
    painter.end()
    line, data = image.bytesPerLine(), bytes(image.constBits())
    on = bytes([48]) * 40 + bytes([49]) * 216              # "0" or "1" for each grey
    rows = [int(data[n * line:n * line + wide].translate(on)[::-1], 2) for n in range(high)]
    air = 2 if size > 12 else 1
    for _ in range(air):
        rows = [row | row << 1 | row >> 1 for row in rows]
        rows = [row | (rows[n - 1] if n else 0) | (rows[n + 1] if n + 1 < high else 0) for n, row in enumerate(rows)]
    return left, top, rows


def lay_out(words, aspect, family, upright=False, before=None):
    """[(x, y, size, stands upright)] for words [(word, weight)], the heaviest first, and the box they fill. `before`
    ({word: (x, y)}) are places to start looking from, so that a cloud that grows does not jump about."""
    if not words:
        return [], QRectF(0, 0, 1, 1)
    most, middle = max(weight for _word, weight in words), 2048
    taken, placed, whole, reach, lean = {}, [], QRectF(), {}, [0.0, 0.0]
    for number, (word, weight) in enumerate(words):
        size = BIG * max(.2, (weight / most) ** .62)
        path = word_path(word, family)
        if path.isEmpty():
            placed.append((0.0, 0.0, 0.0, False))
            continue
        stands = upright and number % 3 == 2 and len(word) <= 12
        left, top, rows = _mask(path, size, stands)
        rows = [(n, row) for n, row in enumerate(rows) if row]
        # The rows in the middle hit something first: they are tried first.
        rows.sort(key=lambda one: abs(one[0] - len(rows) / 2))
        home = (before or {}).get(word)
        start_x, start_y = home or (0.0, 0.0)
        # What is as big as the word before it finds no room further in than that one did.
        level = (round(math.log(size) * 4), stands)
        radius = 0.0 if home else max(0.0, reach.get(level, 0.0) * .8 - 3)
        turn, pace = number * 2.4, 2.4 if size > 12 else 1.9
        if len(word) > 20:                                 # a whole phrase needs no such fine search, and many of them take long
            pace *= 1 + len(word) / 20
        if stands and any(lean):                           # away from the others that stand, or they all end up side by side
            turn = math.atan2(-lean[1], -lean[0])
        hit = 0
        arc, tight = (.5, .8) if len(words) <= 8 else (1.2, 1.6)      # few words: look closer, so that none ends up off to one side
        while True:
            x = round(start_x + radius * aspect ** .5 * math.cos(turn))
            y = round(start_y + radius / aspect ** .5 * math.sin(turn))
            shift, down = middle + x + left, y + top
            if shift >= 0:
                n, row = rows[hit]                         # what was in the way a step ago mostly still is
                if not taken.get(down + n, 0) & (row << shift):
                    hit = next((k for k, (n, row) in enumerate(rows) if taken.get(down + n, 0) & (row << shift)), -1)
                    if hit < 0:
                        break
            step = pace * 1.6 / max(1.0, radius)
            step = min(step, arc)
            turn += step
            radius += pace * step / math.tau * tight
        reach[level] = max(reach.get(level, 0.0), 0.0 if home else radius)
        for n, row in rows:
            taken[down + n] = taken.get(down + n, 0) | row << shift
        box = path.boundingRect()
        wide, high = box.width() * size / 100, box.height() * size / 100
        if stands:
            wide, high = high, wide
        if stands:
            lean[0] += x * high
            lean[1] += y * high
        placed.append((float(x), float(y), size, stands))
        whole = whole.united(QRectF(x - wide / 2, y - high / 2, wide, high))
    return placed, whole if whole.width() and whole.height() else QRectF(0, 0, 1, 1)


def layout_of(words, aspect, family, upright=False):
    """The same, kept: a slide is drawn far more often than its cloud changes."""
    aspect = round(max(.2, min(6.0, aspect)) * 8) / 8 or .125
    key = (tuple(words), aspect, family, bool(upright))
    made = _layouts.get(key)
    if made is None:
        if len(_layouts) > 40:
            _layouts.clear()
        made = _layouts[key] = lay_out(words, aspect, family, upright)
    return made


# ----- drawing -----------------------------------------------------------------------------------
def _light(color):
    parts = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in (color.redF(), color.greenF(), color.blueF())]
    return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]


def readable(color, ground):
    """The colour, made darker or lighter until it can be read on `ground`."""
    color, ground = QColor(color), QColor(ground if ground is not None else "#ffffff")
    if not color.isValid():
        color = QColor("#4A515B")
    under = _light(ground)
    darker = under > .18
    for _ in range(16):
        own = _light(color)
        if (max(own, under) + .05) / (min(own, under) + .05) >= 3.2:
            break
        hue, strength, light, alpha = color.getHslF()
        color = QColor.fromHslF(max(0.0, hue), strength, max(0.0, min(1.0, light + (-.05 if darker else .05))), alpha)
    return color


def ground_under(item, items, background):
    """The colour an object stands on: that of the shape under its middle, or the slide's."""
    ground, middle = QColor(background), QPointF(item["x"] + item["w"] / 2, item["y"] + item["h"] / 2)
    if not ground.alpha():
        ground = QColor(item.get("ground") or "#ffffff")   # drawn alone, for a PowerPoint file
    for below in items:
        if below is item:
            break
        if below.get("type") == "shape" and not below.get("hidden") and not below.get("fill_style") and below.get("opacity", 100) > 60 \
                and QRectF(below["x"], below["y"], below["w"], below["h"]).contains(middle):
            color = QColor(below.get("color", ""))
            if color.isValid() and color.alpha() > 150:
                ground = color
    return ground


def paint_cloud(painter, item, rect=None, ground=None, chosen=None):
    """The cloud in `rect`. `ground`: the colour under it. Gives each word's own box, for clicks."""
    rect = QRectF(item["x"], item["y"], item["w"], item["h"]) if rect is None else QRectF(rect)
    words = words_of(item)
    if not words or rect.width() < 2 or rect.height() < 2:
        return []
    family = item.get("font_family") or "Segoe UI"
    placed, whole = layout_of(words, rect.width() / rect.height(), family, item.get("upright"))
    colors = [readable(color, ground) for color in item.get("colors") or COLORS]
    scale = min(rect.width() / whole.width(), rect.height() / whole.height())
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    boxes = []
    for number, ((word, _weight), (x, y, size, stands)) in enumerate(zip(words, placed)):
        middle = rect.center() + (QPointF(x, y) - whole.center()) * scale
        boxes.append(draw_word(painter, word, family, middle, size * scale, stands, colors[number % len(colors)],
                               1.0 if chosen is None or chosen == number else .35))
    painter.restore()
    return boxes


def draw_word(painter, word, family, middle, size, stands, color, strength=1.0):
    path = word_path(word, family)
    if path.isEmpty() or size <= 0:
        return QRectF()
    turn = QTransform()
    turn.translate(middle.x(), middle.y())
    if stands:
        turn.rotate(-90)
    turn.scale(size / 100, size / 100)
    path = turn.map(path)
    if strength < 1:
        color = QColor(color)
        color.setAlphaF(color.alphaF() * strength)
    painter.fillPath(path, color)
    return path.boundingRect()
