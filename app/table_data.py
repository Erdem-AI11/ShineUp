"""Tables that come from elsewhere: cells copied in Excel (or Google Sheets, LibreOffice), .xlsx and .csv files.

Everything is read into a `Sheet`: the words as Excel shows them, the colours and the merged cells. Nothing in a
file is ever run: formulas are taken as the results stored beside them.
"""
import colorsys
import csv
import io
import math
import re
import zipfile
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from PySide6.QtCore import QDate, QLocale, QTime
from PySide6.QtGui import QColor, QFontMetricsF

SUFFIXES = {".xlsx", ".xlsm", ".xls", ".csv", ".tsv"}
OLD_SUFFIXES = {".xlsb", ".ods"}         # Excel can save these as .xlsx
MOST_ROWS, MOST_COLS = 2000, 100                 # as much of a file as is read
MOST_BYTES = 80 * 1024 * 1024


class Sheet:
    def __init__(self, name="", cells=None):
        self.name = name
        self.cells = cells or []            # rows of words
        self.fills, self.inks = {}, {}      # (row, col) -> "#rrggbb"
        self.sides = {}                     # (row, col) -> "center" or "right"; the rest stand on the left
        self.merges = []                    # [row, col, rows, cols]

    @property
    def rows(self):
        return len(self.cells)

    @property
    def cols(self):
        return max(map(len, self.cells), default=0)

    def part(self, top, left, bottom, right):
        """The cells from (top, left) to (bottom, right), both included."""
        made = Sheet(self.name, [[(row[c] if c < len(row) else "") for c in range(left, right + 1)]
                                 for row in self.cells[top:bottom + 1]])
        for mine, theirs in ((made.fills, self.fills), (made.inks, self.inks), (made.sides, self.sides)):
            mine.update({(r - top, c - left): v for (r, c), v in theirs.items() if top <= r <= bottom and left <= c <= right})
        for r, c, high, wide in self.merges:
            r1, c1 = max(r, top), max(c, left)
            r2, c2 = min(r + high - 1, bottom), min(c + wide - 1, right)
            if r1 <= r2 and c1 <= c2 and (r1, c1) != (r2, c2):
                made.merges.append([r1 - top, c1 - left, r2 - r1 + 1, c2 - c1 + 1])
                if (r1, c1) != (r, c) and r < self.rows and c < len(self.cells[r]):
                    made.cells[r1 - top][c1 - left] = self.cells[r][c]
        return made

    def trimmed(self):
        """Without the empty rows and columns around the table, or None when there is nothing in it."""
        full = [(r, c) for r, row in enumerate(self.cells) for c, word in enumerate(row) if word.strip()]
        if not full:
            return None
        bottom, right = max(r for r, _ in full), max(c for _, c in full)
        for r, c, high, wide in self.merges:
            if (r, c) in full:
                bottom, right = max(bottom, r + high - 1), max(right, c + wide - 1)
        return self.part(min(r for r, _ in full), min(c for _, c in full), min(bottom, self.rows - 1), min(right, self.cols - 1))


# ----- copied cells ----------------------------------------------------------------------------
def _color(words):
    words = (words or "").strip().split("!")[0].strip()
    found = re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", words)
    if found:
        return QColor(*(min(255, int(n)) for n in found.groups())).name()
    color = QColor(words.split()[0]) if words and words.split()[0].lower() not in ("transparent", "windowtext", "auto", "inherit", "none") else QColor()
    return color.name() if color.isValid() else None


def _style(words):
    return {k.strip().lower(): v.strip() for k, _, v in (part.partition(":") for part in (words or "").split(";")) if v}


class _Cells(HTMLParser):
    """The first table of a copied page."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.classes, self.rows, self.merges, self.fills, self.inks, self.sides = {}, [], [], {}, {}, {}
        self.taken, self.words, self.at, self.depth, self.done, self.css = set(), None, None, 0, False, None
        self.found = False

    def handle_starttag(self, tag, attrs):
        attrs = {k: v or "" for k, v in attrs}
        if tag == "style":
            self.css = []
        elif tag == "table":
            self.depth += 1
            self.found = True
        elif self.done or self.depth != 1:
            return
        elif tag == "tr":
            self.close()
            self.rows.append(attrs)
        elif tag in ("td", "th") and self.rows:
            self.close()
            r, c = len(self.rows) - 1, 0
            while (r, c) in self.taken:
                c += 1
            high, wide = (max(1, min(500, int(attrs[k]))) if attrs.get(k, "").isdigit() else 1 for k in ("rowspan", "colspan"))
            self.taken |= {(a, b) for a in range(r, r + high) for b in range(c, c + wide)}
            if high * wide > 1:
                self.merges.append([r, c, high, wide])
            style = {}
            for name in attrs.get("class", "").split():
                style.update(self.classes.get(name, {}))
            style.update(_style(attrs.get("style")))
            fill = _color(style.get("background-color") or style.get("background") or attrs.get("bgcolor"))
            ink = _color(style.get("color"))
            if fill:
                self.fills[r, c] = fill
            if ink:
                self.inks[r, c] = ink
            side = (style.get("text-align") or "").lower()
            side = side if side in ("left", "center", "right") else attrs.get("align", "").lower()
            if side in ("center", "right"):
                self.sides[r, c] = side
            self.at, self.words = (r, c), []
        elif tag == "br" and self.words is not None:
            self.words.append("\x00")

    def handle_endtag(self, tag):
        if tag == "style" and self.css is not None:
            for names, body in re.findall(r"([^{}]+)\{([^}]*)\}", "".join(self.css).replace("<!--", "").replace("-->", "")):
                for name in names.split(","):
                    if re.fullmatch(r"\s*(?:td)?\.[\w-]+\s*", name):
                        self.classes.setdefault(name.strip().split(".")[1], {}).update(_style(body))
            self.css = None
        elif tag == "table":
            if self.depth == 1:
                self.close()
                self.done = True
            self.depth -= 1
        elif tag in ("td", "th", "tr") and self.depth == 1:
            self.close()

    def handle_data(self, data):
        if self.css is not None:
            self.css.append(data)
        elif self.words is not None and not self.done:
            self.words.append(data)

    def close(self):
        if self.words is not None:
            words = re.sub(r"[ \t\r\n]+", " ", "".join(self.words))
            words = "\n".join(line.strip() for line in words.split("\x00")).replace("\xa0", " ").strip()
            self.rows[self.at[0]].setdefault("cells", {})[self.at[1]] = words
        self.words = None


def from_html(page):
    """The table in a copied page, or None."""
    reader = _Cells()
    try:
        reader.feed(page)
        reader.close()
    except Exception:
        return None
    rows = [row.get("cells", {}) for row in reader.rows]
    if not reader.found or not rows:
        return None
    wide = max((c + 1 for _r, c in reader.taken), default=0)
    sheet = Sheet("", [[row.get(c, "") for c in range(wide)] for row in rows])
    sheet.fills, sheet.inks, sheet.merges, sheet.sides = reader.fills, reader.inks, reader.merges, reader.sides
    return sheet.trimmed()


def from_text(words, separator="\t"):
    rows = list(csv.reader(io.StringIO(words.replace("\x00", "")), delimiter=separator))
    sheet = Sheet("", [[cell.replace("\r\n", "\n").strip() for cell in row] for row in rows])
    sheet.sides = {(r, c): "right" for r, row in enumerate(sheet.cells) for c, word in enumerate(row) if _numeric(word)}
    return sheet.trimmed()


def looks_copied(mime):
    """True when the clipboard holds spreadsheet cells, not a page or plain words."""
    if mime is None:                # another program holds the clipboard right now
        return False
    if mime.hasHtml():
        page = mime.html()[:20000]
        if "Excel.Sheet" in page or "google-sheets-html-origin" in page or 'content="LibreOffice' in page and "<table" in page:
            return True
    words = mime.text().strip("\r\n") if mime.hasText() else ""
    if "\t" not in words:
        return False
    # Every line in as many cells as the others, or it is only text (or code) with tabs in it.
    try:
        rows = list(csv.reader(io.StringIO(words.replace("\x00", "")[:200000]), delimiter="\t"))[:50]
    except csv.Error:
        return False
    return len({len(row) for row in rows}) == 1 and any(row[0].strip() for row in rows)


def from_clipboard(mime):
    """The copied cells as a Sheet, or None when no table was copied."""
    if not looks_copied(mime):
        return None
    sheet = from_html(mime.html()) if mime.hasHtml() and "<table" in mime.html().lower() else None
    try:
        plain = from_text(mime.text()) if mime.hasText() else None
    except csv.Error:
        plain = None
    if sheet and plain and (sheet.rows, sheet.cols) == (plain.rows, plain.cols):
        # A column too narrow for its numbers is copied as ####; the plain words have them whole.
        for r, row in enumerate(sheet.cells):
            for c, word in enumerate(row):
                if len(word) > 1 and not word.strip("#") and plain.cells[r][c]:
                    row[c] = plain.cells[r][c]
                    sheet.sides[r, c] = "right"
    return sheet or plain


# ----- numbers as Excel shows them -------------------------------------------------------------
BUILT_IN = {1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 9: "0%", 10: "0.00%", 11: "0.00E+00", 14: "\x01", 15: "d-mmm-yy", 16: "d-mmm",
            17: "mmm-yy", 18: "h:mm AM/PM", 19: "h:mm:ss AM/PM", 20: "h:mm", 21: "h:mm:ss", 22: "\x01 h:mm", 37: "#,##0;-#,##0",
            38: "#,##0;-#,##0", 39: "#,##0.00;-#,##0.00", 40: "#,##0.00;-#,##0.00", 45: "mm:ss", 46: "[h]:mm:ss", 47: "mm:ss", 48: "0.0E+0"}
PIECES = re.compile(r'"[^"]*"|\\.|_.|\*.|\[[^\]]*\]|AM/PM|A/P|General|[yY]+|[mM]+|[dD]+|[hH]+|[sS]+|[0#?][0#?,.]*|\.[0#?]+|E[+-][0#?]+|.', re.S)


def _local(words, group=False):
    """'1234.5' with this computer's own marks: '1.234,5'."""
    here = QLocale.system()
    sign, words = ("-", words[1:]) if words.startswith("-") else ("", words)
    whole, _, rest = words.partition(".")
    if group:
        whole = re.sub(r"(?<=\d)(?=(\d{3})+$)", lambda _m: here.groupSeparator(), whole)
    return sign + whole + (here.decimalPoint() + rest if rest else "")


def general(value):
    if value == int(value) and abs(value) < 1e11:
        return str(int(value))
    size = abs(value)
    if size >= 1e11 or size < 1e-9:
        number, power = f"{value:.5E}".split("E")
        return _local(number.rstrip("0").rstrip(".")) + "E" + power
    return _local(f"{value:.{max(0, 10 - len(str(int(size))))}f}".rstrip("0").rstrip("."))


def _sections(code):
    parts, now = [], ""
    for piece in PIECES.findall(code):
        if piece == ";":
            parts.append(now)
            now = ""
        else:
            now += piece
    return parts + [now]


def is_date(code):
    return any(re.fullmatch(r"[yY]+|[mM]+|[dD]+|[hH]+|[sS]+|\x01|\[[hHmMsS]+\]", piece) for piece in PIECES.findall(_sections(code)[0]))


def _date(value, code, early):
    here = QLocale.system()
    seconds = round(value * 86400)
    moment = (datetime(1904, 1, 1) if early else datetime(1899, 12, 30)) + timedelta(seconds=seconds)
    day, clock = QDate(moment.year, moment.month, moment.day), QTime(moment.hour, moment.minute, moment.second)
    pieces, made = PIECES.findall(code), ""
    noon = any(p in ("AM/PM", "A/P") for p in pieces)
    kinds = [p[0].lower() for p in pieces if re.fullmatch(r"[yY]+|[mM]+|[dD]+|[hH]+|[sS]+|\[[hH]+\]", p) for p in [p.strip("[]")]]
    turn = -1
    for piece in pieces:
        low = piece.lower()
        if re.fullmatch(r"y+|m+|d+|h+|s+|\[h+\]", low):
            turn += 1
        if piece == "\x01":
            made += here.toString(day, QLocale.FormatType.ShortFormat)
        elif re.fullmatch(r"y+", low):
            made += f"{moment.year:04d}" if len(low) > 2 else f"{moment.year % 100:02d}"
        elif re.fullmatch(r"d+", low):
            made += here.toString(day, {1: "d", 2: "dd", 3: "ddd"}.get(len(low), "dddd"))
        elif re.fullmatch(r"m+", low):
            minutes = turn and kinds[turn - 1] == "h" or turn + 1 < len(kinds) and kinds[turn + 1] == "s"
            made += (str(moment.minute).zfill(min(2, len(low))) if minutes and len(low) < 3 else
                     here.toString(day, {1: "M", 2: "MM", 3: "MMM"}.get(len(low), "MMMM")))
        elif re.fullmatch(r"\[h+\]", low):
            made += str(seconds // 3600)
        elif re.fullmatch(r"h+", low):
            made += str((moment.hour % 12 or 12) if noon else moment.hour).zfill(min(2, len(low)))
        elif re.fullmatch(r"s+", low):
            made += str(moment.second).zfill(min(2, len(low)))
        elif piece in ("AM/PM", "A/P"):
            made += clock.toString("AP")
        elif piece[0] in "_*[" or piece == "@":
            continue
        elif re.fullmatch(r"\.[0#?]+", piece):
            continue
        else:
            made += piece.strip('"') if piece[0] == '"' else piece[-1] if piece[0] == "\\" else piece
    return made.strip()


def shown(value, code="General", early=False):
    """A number the way Excel shows it in a cell with this number format."""
    if not math.isfinite(value):
        return str(value)
    if not code or code.lower() == "general":
        return general(value)
    if is_date(code):
        try:
            return _date(value, _sections(code)[0], early)
        except (OverflowError, ValueError):
            return general(value)
    parts = _sections(code)
    part, sign = parts[0], "-" if value < 0 else ""
    if value < 0 and len(parts) > 1:
        part, sign = parts[1], ""
    elif value == 0 and len(parts) > 2:
        part = parts[2]
    value = abs(value)
    pieces = PIECES.findall(part)
    digits = next((p for p in pieces if p[0] in "0#?." and p != "."), None)
    if "/" in pieces and digits:                         # a fraction: shown as an ordinary number
        return sign + general(value)
    value *= 100 ** pieces.count("%")
    made, placed = "", False
    power = next((p for p in pieces if re.fullmatch(r"E[+-][0#?]+", p)), None)
    for piece in pieces:
        if piece is digits and not placed:
            placed = True
            value /= 1000 ** (len(digits) - len(digits.rstrip(",")))      # each comma at the end hides three digits
            whole, _, rest = digits.rstrip(",").partition(".")
            most, least = len(rest), len(rest.rstrip("#?"))
            if power:
                number, raised = f"{value:.{most}E}".split("E")
                made += _local(number) + "E" + raised[0] + raised[1:].lstrip("0").zfill(len(power) - 2)
                continue
            number = f"{value + 1e-12 * value:.{most}f}"
            head, _, tail = number.partition(".")
            while len(tail) > least and tail.endswith("0"):
                tail = tail[:-1]
            head = head.lstrip("0").zfill(whole.replace(",", "").count("0"))
            made += _local(head + ("." + tail if tail else ""), "," in whole)
        elif piece == "General":
            made += general(value)
        elif piece[0] == "[":
            made += piece[2:-1].split("-")[0] if piece.startswith("[$") else ""
        elif piece[0] in "_*" or piece is power or piece[0] in "0#?" or piece == "@":
            continue
        else:
            made += piece.strip('"') if piece[0] == '"' else piece[-1] if piece[0] == "\\" else piece
    return (sign + made).strip()


# ----- .xlsx -----------------------------------------------------------------------------------
MISTAKES = {"#N/A": "#YOK", "#DIV/0!": "#SAYI/0!", "#VALUE!": "#DEĞER!", "#REF!": "#BAŞV!", "#NAME?": "#AD?", "#NUM!": "#SAYI!",
            "#NULL!": "#BOŞ!"}          # as the Turkish Excel writes them


class NotATable(Exception):
    """The file cannot be read; the words say why."""


def _tag(node):
    return node.tag.rpartition("}")[2]


def _kids(node, name):
    return [kid for kid in node if _tag(kid) == name] if node is not None else []


def _kid(node, name):
    return next(iter(_kids(node, name)), None)


class _Book:
    def __init__(self, path):
        with open(path, "rb") as stream:
            if stream.read(4) == b"\xd0\xcf\x11\xe0":       # Excel wraps a file with a password this way
                raise NotATable("locked")
        try:
            self.zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError):
            raise NotATable("broken") from None
        self.names = {name.lower().lstrip("/"): name for name in self.zip.namelist()}

    def open(self, name):
        real = self.names.get(name.lower().lstrip("/"))
        if real is None:
            return None
        if self.zip.getinfo(real).file_size > MOST_BYTES:
            raise NotATable("large")
        return self.zip.open(real)

    def tree(self, name):
        stream = self.open(name)
        if stream is None:
            return None
        with stream:
            words = stream.read(MOST_BYTES + 1)
        if len(words) > MOST_BYTES or b"<!DOCTYPE" in words[:2000]:
            raise NotATable("large")
        return ElementTree.fromstring(words)


def _theme(book):
    root = book.tree("xl/theme/theme1.xml")
    scheme = next((n for n in root.iter() if _tag(n) == "clrScheme"), None) if root is not None else None
    colors = ["#" + (kid[0].get("lastClr") or kid[0].get("val") or "000000") for kid in scheme if len(kid)] if scheme is not None else []
    return [colors[n] for n in (1, 0, 3, 2)] + colors[4:] if len(colors) > 3 else ["#ffffff", "#000000"]


def _sheet_color(node, theme):
    if node is None or node.get("auto") == "1":
        return None
    if node.get("rgb"):
        color = QColor("#" + node.get("rgb")[-6:])
    elif node.get("theme") and int(node.get("theme")) < len(theme):
        color = QColor(theme[int(node.get("theme"))])
    else:
        return None
    tint = float(node.get("tint") or 0)
    if tint and color.isValid():
        hue, light, full = colorsys.rgb_to_hls(color.redF(), color.greenF(), color.blueF())
        light = light * (1 + tint) if tint < 0 else light * (1 - tint) + tint
        color = QColor.fromRgbF(*(max(0.0, min(1.0, part)) for part in colorsys.hls_to_rgb(hue, light, full)))
    return color.name() if color.isValid() else None


def _side(xf):
    place = _kid(xf, "alignment")
    return place.get("horizontal") if place is not None and place.get("horizontal") in ("left", "center", "right", "centerContinuous") else None


def truth(value):
    turkish = QLocale.system().language() == QLocale.Language.Turkish
    return (("DOĞRU", "YANLIŞ") if turkish else ("TRUE", "FALSE"))[not value]


def mistake(value):
    return MISTAKES.get(value, value) if QLocale.system().language() == QLocale.Language.Turkish else value


def _styles(book):
    """For each cell style: (number format, fill, text colour, side)."""
    root = book.tree("xl/styles.xml")
    if root is None:
        return []
    theme = _theme(book)
    codes = {**BUILT_IN, **{int(n.get("numFmtId")): n.get("formatCode") or "" for n in _kids(_kid(root, "numFmts"), "numFmt")}}
    inks = [_sheet_color(_kid(font, "color"), theme) for font in _kids(_kid(root, "fonts"), "font")]
    fills = []
    for fill in _kids(_kid(root, "fills"), "fill"):
        pattern = _kid(fill, "patternFill")
        solid = pattern is not None and pattern.get("patternType") not in (None, "none", "gray125")
        fills.append(_sheet_color(_kid(pattern, "fgColor"), theme) if solid else None)
    pick = lambda found, n: found[n] if 0 <= n < len(found) else None
    return [(codes.get(int(x.get("numFmtId") or 0), "General"), pick(fills, int(x.get("fillId") or 0)), pick(inks, int(x.get("fontId") or 0)),
             {"centerContinuous": "center"}.get(_side(x), _side(x)))
            for x in _kids(_kid(root, "cellXfs"), "xf")]


def _words(node):
    """The words of a rich or plain string, without the reading aids of Japanese text."""
    if _tag(node) == "t":
        return node.text or ""
    return "".join(_words(kid) for kid in node if _tag(kid) in ("t", "r"))


def _place(name):
    letters = re.match(r"([A-Z]+)(\d+)", name or "")
    if not letters:
        return None
    col = 0
    for letter in letters[1]:
        col = col * 26 + ord(letter) - 64
    return int(letters[2]) - 1, col - 1


def _read_sheet(book, target, name, strings, styles, early):
    stream = book.open(target)
    if stream is None:
        return None
    found, fills, inks, sides, merges, hidden_rows, hidden_cols, row_at = {}, {}, {}, {}, [], set(), set(), -1
    with stream:
        for event, node in ElementTree.iterparse(stream, events=("start", "end")):
            tag = _tag(node)
            if event == "start":
                if tag == "row":
                    row_at = int(node.get("r") or row_at + 2) - 1
                    col_at = -1
                    if node.get("hidden") in ("1", "true"):
                        hidden_rows.add(row_at)
                continue
            if tag == "col" and node.get("hidden") in ("1", "true"):
                hidden_cols |= set(range(int(node.get("min")) - 1, min(MOST_COLS, int(node.get("max")))))
            elif tag == "c":
                spot = _place(node.get("r")) or (row_at, col_at + 1)
                col_at = spot[1]
                code, fill, ink, side = styles[int(node.get("s"))] if node.get("s") and int(node.get("s")) < len(styles) else ("General", None, None, None)
                kind, value, text = node.get("t") or "n", _kid(node, "v"), ""
                value = value.text if value is not None else None
                if kind == "inlineStr":
                    text = _words(_kid(node, "is")) if _kid(node, "is") is not None else ""
                elif value is not None:
                    if kind == "s":
                        text = strings[int(value)] if int(value) < len(strings) else ""
                    elif kind == "b":
                        text = truth(value == "1")
                    elif kind == "n":
                        try:
                            text = shown(float(value), code, early)
                        except ValueError:
                            text = value
                    else:
                        text = mistake(value) if kind == "e" else value
                if spot[0] < MOST_ROWS and spot[1] < MOST_COLS:
                    if text:
                        found[spot] = text.replace("\r\n", "\n").replace("_x000D_", "")
                    if fill:
                        fills[spot] = fill
                    if ink:
                        inks[spot] = ink
                    side = side or {"n": "right", "b": "center", "e": "center"}.get(kind)
                    if side and (text or fill):
                        sides[spot] = side
            elif tag == "row":
                node.clear()
                if row_at >= MOST_ROWS:
                    # The merged cells stand after the rows: a file this long goes without them.
                    break
            elif tag == "mergeCell":
                one, _, two = (node.get("ref") or "").partition(":")
                one, two = _place(one), _place(two)
                if one and two:
                    merges.append((*one, *two))
    return assemble(name, found, fills, inks, sides, merges, hidden_rows, hidden_cols)


def assemble(name, found, fills, inks, sides, merges, hidden_rows, hidden_cols):
    """A Sheet from cells found one by one; `merges` as (row, col, last row, last col)."""
    if not found:
        return None
    # What is hidden in Excel stays away, as it does when cells are copied there.
    keep_rows = [r for r in range(max(r for r, _ in found) + 1) if r not in hidden_rows]
    keep_cols = [c for c in range(max(c for _, c in found) + 1) if c not in hidden_cols]
    for _r, c1, _r2, c2 in merges:
        keep_cols += [c for c in range(len(keep_cols) and keep_cols[-1] + 1, min(c2 + 1, MOST_COLS)) if c not in hidden_cols and c1 <= max(c_ for _, c_ in found)]
    sheet = Sheet(name, [[found.get((r, c), "") for c in keep_cols] for r in keep_rows])
    row_of, col_of = {r: n for n, r in enumerate(keep_rows)}, {c: n for n, c in enumerate(keep_cols)}
    for mine, theirs in ((sheet.fills, fills), (sheet.inks, inks), (sheet.sides, sides)):
        mine.update({(row_of[r], col_of[c]): v for (r, c), v in theirs.items() if r in row_of and c in col_of})
    for r1, c1, r2, c2 in merges:
        rows, cols = [row_of[r] for r in range(r1, min(r2, MOST_ROWS) + 1) if r in row_of], [col_of[c] for c in range(c1, min(c2, MOST_COLS) + 1) if c in col_of]
        if len(rows) * len(cols) > 1:
            sheet.merges.append([rows[0], cols[0], len(rows), len(cols)])
            if (r1, c1) in found:
                sheet.cells[rows[0]][cols[0]] = found[r1, c1]
    return sheet.trimmed()


def read_xlsx(path):
    book = _Book(path)
    with book.zip:
        try:
            root = book.tree("xl/workbook.xml")
            links = book.tree("xl/_rels/workbook.xml.rels")
            if root is None or links is None:
                raise NotATable("broken")
            targets = {link.get("Id"): link.get("Target") or "" for link in links}
            shared = book.tree("xl/sharedStrings.xml")
            strings = [_words(node) for node in _kids(shared, "si")] if shared is not None else []
            styles = _styles(book)
            facts = _kid(root, "workbookPr")
            early = facts is not None and facts.get("date1904") in ("1", "true")
            sheets = []
            for node in _kids(_kid(root, "sheets"), "sheet"):
                if node.get("state") in ("hidden", "veryHidden"):
                    continue
                link = next((v for k, v in node.attrib.items() if k.endswith("}id")), None)
                target = targets.get(link, "")
                target = target.lstrip("/") if target.startswith("/") else "xl/" + target
                sheet = _read_sheet(book, target, node.get("name") or "", strings, styles, early)
                if sheet:
                    sheets.append(sheet)
            return sheets
        except (ElementTree.ParseError, KeyError, ValueError, IndexError, zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, EOFError) as problem:
            raise NotATable("broken") from problem


def read_csv(path):
    raw = Path(path).read_bytes()[:MOST_BYTES]
    for code in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            words = raw.decode(code)
            break
        except UnicodeError:
            continue
    else:
        words = raw.decode("cp1254" if QLocale.system().language() == QLocale.Language.Turkish else "cp1252", "replace")
    lines = [line for line in words.splitlines() if line.strip()][:20]
    if not lines:
        return []
    # The mark that parts every line into the same number of cells.
    count = {mark: [next(csv.reader([line], delimiter=mark), []) for line in lines] for mark in ("\t", ";", ",", "|")}
    best = max(count, key=lambda mark: (len(count[mark][0]) > 1 and len({len(row) for row in count[mark]}) == 1, len(count[mark][0])))
    try:
        sheet = from_text("\n".join(words.splitlines()[:MOST_ROWS]), best)
    except csv.Error:
        raise NotATable("broken") from None
    if sheet:
        sheet = sheet.part(0, 0, sheet.rows - 1, min(sheet.cols, MOST_COLS) - 1)
        sheet.name = Path(path).stem
    return [sheet] if sheet else []


def read_file(path):
    """Every sheet of a file that has something in it; raises NotATable when it cannot be read."""
    try:
        return _read(path)
    except OSError:
        raise NotATable("broken") from None


def _read(path):
    if Path(path).suffix.lower() in (".csv", ".tsv"):
        return read_csv(path)
    if Path(path).suffix.lower() == ".xls":
        from app.old_excel import read_xls
        with open(path, "rb") as stream:
            start = stream.read(8)
        if start.startswith(b"\xd0\xcf"):
            return read_xls(path)
        if not start.startswith(b"PK"):                  # many programs save a web page or plain text as .xls
            words = Path(path).read_bytes()[:MOST_BYTES].decode("utf-8", "replace")
            sheet = from_html(words) if "<table" in words.lower() else None
            return [sheet] if sheet else read_csv(path)
    return read_xlsx(path)


# ----- onto the slide --------------------------------------------------------------------------
def _numeric(word):
    return bool(re.fullmatch(r"[-+(%]?\s*[^\w\s]?\s*\d[\d.,\s]*\s*[%)]?\s*\w{0,3}[^\w\s]?", word.strip()))


def has_header(sheet):
    """The first row names the columns: words above, at least one number below."""
    top = [word for word in sheet.cells[0] if word.strip()]
    return sheet.rows > 1 and bool(top) and not any(map(_numeric, top))


def to_table(sheet, theme, slide_w, slide_h):
    """A table object for the slide, as wide as its words need and with the largest letters that fit."""
    from app.table_items import PADDING, cell_font, edges, fit_rows, new_table, normalize
    rows, cols = sheet.rows, sheet.cols
    item = new_table(rows, cols, 0, 0, 100, 100)
    item.update(cells=[row + [""] * (cols - len(row)) for row in sheet.cells], merges=[list(m) for m in sheet.merges], header=has_header(sheet),
                fill=theme["background"], header_fill=theme["accent"], border=theme["soft"], color=QColor(theme["title"]),
                font_family=theme["body_font"], cell_fills={f"{r},{c}": v for (r, c), v in sheet.fills.items()},
                cell_texts={f"{r},{c}": v for (r, c), v in sheet.inks.items() if (r, c) in sheet.fills or QColor(v).lightness() not in (0, 255)})
    sides = dict(sheet.sides)
    if item["header"]:
        # A name stands over its numbers: on the right when the whole column is there.
        for c in range(cols):
            below = {sides.get((r, c), "left") for r in range(1, rows) if item["cells"][r][c]}
            if below == {"right"} and (0, c) not in sides:
                sides[0, c] = "right"
    item["cell_aligns"] = {f"{r},{c}": side for (r, c), side in sides.items() if side != "left"}
    normalize(item)
    spread = {(r, c) for r, c, _high, wide in item["merges"] if wide > 1}
    most_w, most_h = slide_w * .9, slide_h * .86
    for size in range(18, 6, -1):
        item["font"] = size
        need = []
        for c in range(cols):
            wide = 26.0
            for r in range(rows):
                if (r, c) not in spread:
                    metrics = QFontMetricsF(cell_font(item, r))
                    wide = max([wide, *(metrics.horizontalAdvance(line) * 1.03 + 2 * PADDING + 4 for line in item["cells"][r][c].split("\n"))])
            need.append(min(wide, most_w * (.42 if cols > 2 else .7)))
        total = sum(need)
        item["w"] = round(max(min(total * 1.12, most_w), min(most_w, 64 * cols)))
        item["col_widths"] = [w / total for w in need]
        item["h"] = round(rows * size * 1.85)
        item["row_heights"] = [1 / rows] * rows
        fit_rows(item)
        if total <= most_w and item["h"] <= most_h:
            break
    item["x"], item["y"] = round((slide_w - item["w"]) / 2), round(max(8, (slide_h - item["h"]) / 2))
    assert len(edges(item)[0]) == cols + 1
    return item


def fill_table(item, sheet, row, col):
    """Copied cells laid over a table from (row, col) on; the table grows as far as it may."""
    from app.table_items import add_col, add_row, covered
    while item["rows"] < row + sheet.rows and add_row(item):
        pass
    while item["cols"] < col + sheet.cols and add_col(item):
        pass
    for r, line in enumerate(sheet.cells):
        for c, word in enumerate(line):
            if row + r < item["rows"] and col + c < item["cols"] and not covered(item, row + r, col + c):
                item["cells"][row + r][col + c] = word
                item["cell_aligns"].pop(f"{row + r},{col + c}", None)
                if sheet.sides.get((r, c)) in ("center", "right"):
                    item["cell_aligns"][f"{row + r},{col + c}"] = sheet.sides[r, c]


def source_cells(sheet):
    """The words a table took from its file, to tell later what the file changed and what the person did."""
    return [[row[c] if c < len(row) else "" for c in range(sheet.cols)] for row in sheet.cells]


def source_part(sheets, source):
    """The part of a file a table was made from, as it is today; None when it is gone."""
    from app.table_items import MAX_COLS, MAX_ROWS
    sheet = next((one for one in sheets or () if one.name == source.get("sheet")), sheets[0] if sheets and len(sheets) == 1 else None)
    if sheet is None:
        return None
    top, left, bottom, right = source.get("area") or (0, 0, sheet.rows - 1, sheet.cols - 1)
    names = source.get("names")                 # the row that names the columns, on each slide of a long list
    if source.get("open"):
        bottom = sheet.rows - 1                 # the last piece of a list takes what is added below it
    bottom, right = min(bottom, sheet.rows - 1, top + MAX_ROWS - (2 if names is not None else 1)), min(right, sheet.cols - 1, left + MAX_COLS - 1)
    if bottom < top or right < left:
        return None
    part = sheet.part(top, left, bottom, right)
    return part if names is None or names >= sheet.rows else with_names(sheet.part(names, left, names, right), part)


def with_names(top, piece):
    """The list's first row over a piece of it."""
    piece.cells = top.cells + piece.cells
    for part in ("fills", "inks", "sides"):
        setattr(piece, part, {**getattr(top, part), **{(r + 1, c): v for (r, c), v in getattr(piece, part).items()}})
    piece.merges = [m for m in top.merges] + [[r + 1, c, high, wide] for r, c, high, wide in piece.merges]
    return piece


def hold_on_slide(item, tall):
    """A table that grew stays on its slide: first it moves up, then its letters get smaller."""
    from app.table_items import fit_rows
    fit_rows(item)
    while item["h"] > tall - 16 and item["font"] > 7:
        item["font"] -= 1
        item["h"] = round(item["rows"] * item["font"] * 1.85)
        item["row_heights"] = [1 / item["rows"]] * item["rows"]
        fit_rows(item)
    if item["y"] + item["h"] > tall:
        item["y"] = round(max(8, tall - item["h"] - 8))


def renew_table(item, sheet, tall=None, gently=False):
    """The file's words of today in a table made from it; the table keeps its own look and its sizes. `gently`: only
    what changed in the file, so that cells the person wrote over keep their words."""
    from app.table_items import add_col, add_row, covered, normalize, remove_col, remove_row
    before = (item.get("source") or {}).get("cells")
    now = source_cells(sheet)
    if item.get("source"):
        item["source"] = {**item["source"], "cells": now}
    if gently and before and (len(before), len(before[0])) == (len(now), len(now[0])) == (item["rows"], item["cols"]):
        for r, row in enumerate(now):
            for c, word in enumerate(row):
                if word != before[r][c] and not covered(item, r, c):
                    item["cells"][r][c] = word
        if tall:
            hold_on_slide(item, max(tall, item["y"] + item["h"]))
        return
    high = item["h"]
    item["merges"] = []
    rows, cols = item["rows"], item["cols"]
    while item["rows"] < sheet.rows and add_row(item):
        pass
    while item["cols"] < sheet.cols and add_col(item):
        pass
    while item["rows"] > sheet.rows and remove_row(item):
        pass
    while item["cols"] > sheet.cols and remove_col(item):
        pass
    for r in range(item["rows"]):
        for c in range(item["cols"]):
            item["cells"][r][c] = sheet.cells[r][c] if r < sheet.rows and c < len(sheet.cells[r]) else ""
            if (r >= rows or c >= cols) and sheet.sides.get((r, c)) in ("center", "right"):
                item["cell_aligns"][f"{r},{c}"] = sheet.sides[r, c]
    item["merges"] = [list(merge) for merge in sheet.merges]
    if tall and item["h"] != high:
        normalize(item)
        hold_on_slide(item, tall)
