"""PDF pages as editable slides.

Every page becomes a slide whose parts are separate layers, the way the PDF was built:
paragraphs become text boxes (words keep their own colour, weight and size), boxes and cards become
shapes, photos become images and any other drawing (icons, tags, rules, tables) becomes a crisp
picture layer of just that drawing. A page this reader cannot take apart (encrypted, or built in a
way it does not know) still arrives whole, as one picture of the page.

The PDF is read with a small built-in reader; Qt's own PDF module only draws whole pages."""
import base64
import hashlib
import math
import re
import statistics
import zlib

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen,
                           QTransform)

SLIDE_W, SLIDE_H = 960, 540
ART_SCALE = 4          # pictures are drawn at 4x, 3840 x 2160 for a whole slide: every pixel of a 4K screen
MAX_SHAPES = 60


class PdfError(Exception):
    pass


class PdfEncrypted(PdfError):
    pass


# ======================================================================================= objects
class Name(str):
    pass


class Keyword(str):
    pass


class Ref:
    __slots__ = ("num", "gen")

    def __init__(self, num, gen):
        self.num, self.gen = num, gen

    def __repr__(self):
        return f"Ref({self.num})"


class Stream:
    __slots__ = ("dict", "raw", "_data")

    def __init__(self, dictionary, raw):
        self.dict, self.raw, self._data = dictionary, raw, None

    def get(self, key, default=None):
        return self.dict.get(key, default)


DELIMITERS = b"()<>[]{}/%"
SPACE = b" \t\r\n\f\x00"
_TOKEN = re.compile(
    rb"(?P<space>[ \t\r\n\f\x00]+|%[^\r\n]*)"
    rb"|(?P<name>/[^ \t\r\n\f\x00()<>\[\]{}/%]*)"
    rb"|(?P<num>[+-]?(?:\d+\.?\d*|\.\d+))(?![^ \t\r\n\f\x00()<>\[\]{}/%])"
    rb"|(?P<dict><<|>>)"
    rb"|(?P<hex><[0-9A-Fa-f \t\r\n\f]*>)"
    rb"|(?P<str>\()"
    rb"|(?P<arr>[\[\]{}])"
    rb"|(?P<kw>[^ \t\r\n\f\x00()<>\[\]{}/%]+)")


def _name(raw):
    if b"#" in raw:
        raw = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
    return Name(raw.decode("latin-1"))


_ESCAPES = {ord("n"): b"\n", ord("r"): b"\r", ord("t"): b"\t", ord("b"): b"\b", ord("f"): b"\f",
            ord("("): b"(", ord(")"): b")", ord("\\"): b"\\"}


def _literal(data, pos):
    """A (string) starting after its "(": returns bytes and the position after ")"."""
    out = bytearray()
    depth = 1
    size = len(data)
    while pos < size:
        char = data[pos]
        if char == 0x5C:  # backslash
            pos += 1
            if pos >= size:
                break
            nxt = data[pos]
            if nxt in _ESCAPES:
                out += _ESCAPES[nxt]
                pos += 1
            elif 0x30 <= nxt <= 0x37:
                end = pos
                while end < size and end - pos < 3 and 0x30 <= data[end] <= 0x37:
                    end += 1
                out.append(int(data[pos:end], 8) & 0xFF)
                pos = end
            elif nxt in (0x0D, 0x0A):
                pos += 1
                if nxt == 0x0D and pos < size and data[pos] == 0x0A:
                    pos += 1
            else:
                out.append(nxt)
                pos += 1
            continue
        if char == 0x28:
            depth += 1
        elif char == 0x29:
            depth -= 1
            if depth == 0:
                return bytes(out), pos + 1
        out.append(char)
        pos += 1
    return bytes(out), pos


def tokens(data, pos=0, end=None):
    """Plain tokens of PDF syntax: numbers, Names, bytes, Keywords and the brackets as str."""
    end = len(data) if end is None else end
    match = _TOKEN.match
    while pos < end:
        found = match(data, pos)
        if not found:
            pos += 1
            continue
        kind = found.lastgroup
        token = found.group(kind)
        pos = found.end()
        if kind == "space":
            continue
        if kind == "num":
            yield (float(token) if b"." in token else int(token)), pos
        elif kind == "name":
            yield _name(token[1:]), pos
        elif kind == "dict" or kind == "arr":
            yield token.decode(), pos
        elif kind == "hex":
            digits = re.sub(rb"\s", b"", token[1:-1])
            if len(digits) % 2:
                digits += b"0"
            yield bytes.fromhex(digits.decode()), pos
        elif kind == "str":
            value, pos = _literal(data, pos)
            yield value, pos
        else:
            word = token.decode("latin-1")
            yield ({"true": True, "false": False, "null": None}.get(word, Keyword(word))
                   if word in ("true", "false", "null") else Keyword(word)), pos


class Parser:
    """Whole objects from a token stream: arrays, dictionaries and references."""

    def __init__(self, data, pos=0, end=None):
        self.data = data
        self.stream = tokens(data, pos, end)
        self.pending = []
        self.pos = pos

    def next(self):
        if self.pending:
            token = self.pending.pop()
        else:
            token = next(self.stream, None)
        if token is None:
            return None
        self.pos = token[1]
        return token

    def push(self, token):
        self.pending.append(token)

    def value(self, token=None):
        token = token or self.next()
        if token is None:
            raise PdfError("unexpected end")
        item = token[0]
        if item == "[":
            out = []
            while True:
                nxt = self.next()
                if nxt is None or nxt[0] == "]":
                    return out
                out.append(self.value(nxt))
        if item == "<<":
            out = {}
            while True:
                nxt = self.next()
                if nxt is None or nxt[0] == ">>":
                    return out
                key = nxt[0]
                val = self.value()
                if isinstance(key, Name):
                    out[str(key)] = val
        if isinstance(item, int) and not isinstance(item, bool):
            second = self.next()
            if second is not None and isinstance(second[0], int) and not isinstance(second[0], bool):
                third = self.next()
                if third is not None and third[0] == "R":
                    return Ref(item, second[0])
                if third is not None:
                    self.push(third)
            if second is not None:
                self.push(second)
            return item
        return item


# ======================================================================================= filters
def _png_unpredict(data, columns, colors, bits):
    stride = max(1, (columns * colors * bits + 7) // 8)
    bpp = max(1, colors * bits // 8)
    out = bytearray()
    previous = bytearray(stride)
    pos = 0
    while pos + 1 <= len(data):
        kind = data[pos]
        row = bytearray(data[pos + 1:pos + 1 + stride])
        row += bytes(stride - len(row))
        pos += stride + 1
        if kind == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif kind == 2:
            for i in range(stride):
                row[i] = (row[i] + previous[i]) & 0xFF
        elif kind == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + previous[i]) >> 1)) & 0xFF
        elif kind == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = previous[i]
                c = previous[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 0xFF
        out += row
        previous = row
    return bytes(out)


def _lzw(data, early=1):
    out = bytearray()
    table = [bytes([i]) for i in range(256)] + [b"", b""]
    width, buffer, bits, previous = 9, 0, 0, None
    for byte in data:
        buffer = (buffer << 8) | byte
        bits += 8
        while bits >= width:
            bits -= width
            code = (buffer >> bits) & ((1 << width) - 1)
            if code == 256:
                table = table[:258]
                width, previous = 9, None
                continue
            if code == 257:
                return bytes(out)
            if code < len(table):
                entry = table[code]
                if previous is not None:
                    table.append(previous + entry[:1])
            elif previous is not None:
                entry = previous + previous[:1]
                table.append(entry)
            else:
                continue
            out += entry
            previous = entry
            if len(table) + early >= (1 << width) and width < 12:
                width += 1
    return bytes(out)


def _run_length(data):
    out, pos = bytearray(), 0
    while pos < len(data):
        length = data[pos]
        pos += 1
        if length == 128:
            break
        if length < 128:
            out += data[pos:pos + length + 1]
            pos += length + 1
        else:
            out += data[pos:pos + 1] * (257 - length)
            pos += 1
    return bytes(out)


def _inflate(data):
    try:
        return zlib.decompress(data)
    except zlib.error:
        try:
            return zlib.decompressobj().decompress(data)
        except zlib.error:
            try:
                return zlib.decompressobj(-15).decompress(data[2:])
            except zlib.error:
                return b""


IMAGE_FILTERS = {"DCTDecode", "DCT", "JPXDecode", "JBIG2Decode", "CCITTFaxDecode", "CCF"}


def decode_stream(doc, stream, stop_at_image=True):
    """The stream's bytes with its filters undone; image codecs are left for the image reader."""
    data = stream.raw
    filters = doc.get(stream.get("Filter")) or []
    params = doc.get(stream.get("DecodeParms")) or doc.get(stream.get("DP")) or []
    if not isinstance(filters, list):
        filters = [filters]
    if not isinstance(params, list):
        params = [params]
    for number, name in enumerate(filters):
        name = str(doc.get(name))
        param = doc.get(params[number]) if number < len(params) else None
        param = param if isinstance(param, dict) else {}
        if name in ("FlateDecode", "Fl"):
            data = _inflate(data)
        elif name in ("LZWDecode", "LZW"):
            data = _lzw(data, int(doc.get(param.get("EarlyChange", 1)) or 0))
        elif name in ("ASCII85Decode", "A85"):
            text = data.strip()
            if text.startswith(b"<~"):
                text = text[2:]
            text = text.split(b"~>")[0]
            text = re.sub(rb"\s", b"", text)
            try:
                data = base64.a85decode(text)
            except ValueError:
                return b""
        elif name in ("ASCIIHexDecode", "AHx"):
            digits = re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0])
            data = bytes.fromhex((digits + (b"0" if len(digits) % 2 else b"")).decode())
        elif name in ("RunLengthDecode", "RL"):
            data = _run_length(data)
        elif name in IMAGE_FILTERS:
            if stop_at_image:
                return data
            return data
        predictor = int(doc.get(param.get("Predictor", 1)) or 1)
        if predictor >= 10 and name in ("FlateDecode", "Fl", "LZWDecode", "LZW"):
            data = _png_unpredict(data, int(doc.get(param.get("Columns", 1)) or 1),
                                  int(doc.get(param.get("Colors", 1)) or 1),
                                  int(doc.get(param.get("BitsPerComponent", 8)) or 8))
    return data


# ======================================================================================= document
class PdfDoc:
    def __init__(self, data):
        if not data.lstrip()[:5].startswith(b"%PDF"):
            head = data.find(b"%PDF")
            if head < 0 or head > 1024:
                raise PdfError("not a PDF")
        self.data = data
        self.offsets = {}
        for match in re.finditer(rb"(?<![0-9])(\d{1,7})\s+(\d{1,5})\s+obj\b", data):
            self.offsets[int(match.group(1))] = match.end()
        self.cache = {}
        self.packed = {}
        for number, position in list(self.offsets.items()):
            if b"/ObjStm" in data[position:position + 400]:
                try:
                    self._read_object_stream(number)
                except Exception:
                    continue
        if re.search(rb"/Encrypt\s*(\d+\s+\d+\s+R|<<)", data):
            raise PdfEncrypted("encrypted")
        root = None
        for match in re.finditer(rb"/Root\s+(\d+)\s+(\d+)\s+R", data):
            root = Ref(int(match.group(1)), int(match.group(2)))
        if root is None:
            for number in self.offsets:
                obj = self.load(number)
                if isinstance(obj, dict) and obj.get("Type") == "Catalog":
                    root = Ref(number, 0)
        if root is None:
            raise PdfError("no catalog")
        self.root = self.get(root)
        if not isinstance(self.root, dict):
            raise PdfError("bad catalog")

    def _read_object_stream(self, number):
        stream = self.load(number)
        if not isinstance(stream, Stream) or stream.get("Type") != "ObjStm":
            return
        data = decode_stream(self, stream)
        count = int(self.get(stream.get("N")) or 0)
        first = int(self.get(stream.get("First")) or 0)
        numbers = [value for value, _ in tokens(data, 0, first)]
        for index in range(min(count, len(numbers) // 2)):
            obj_number, offset = numbers[2 * index], numbers[2 * index + 1]
            if obj_number not in self.offsets and obj_number not in self.packed:
                self.packed[obj_number] = (data, first + offset)

    def load(self, number):
        if number in self.cache:
            return self.cache[number]
        self.cache[number] = None
        obj = None
        try:
            if number in self.offsets:
                parser = Parser(self.data, self.offsets[number])
                obj = parser.value()
                if isinstance(obj, dict):
                    nxt = parser.next()
                    if nxt is not None and nxt[0] == "stream":
                        obj = self._stream(obj, parser.pos)
            elif number in self.packed:
                data, offset = self.packed[number]
                obj = Parser(data, offset).value()
        except (PdfError, ValueError, IndexError, RecursionError):
            obj = None
        self.cache[number] = obj
        return obj

    def _stream(self, dictionary, pos):
        data = self.data
        if data[pos:pos + 2] == b"\r\n":
            pos += 2
        elif data[pos:pos + 1] in (b"\n", b"\r"):
            pos += 1
        length = self.get(dictionary.get("Length"))
        end = None
        if isinstance(length, int) and 0 <= length and data[pos + length:pos + length + 20].lstrip().startswith(b"endstream"):
            end = pos + length
        if end is None:
            end = data.find(b"endstream", pos)
            if end < 0:
                end = len(data)
            while end > pos and data[end - 1:end] in (b"\n", b"\r"):
                end -= 1
        return Stream(dictionary, data[pos:end])

    def get(self, obj, depth=0):
        while isinstance(obj, Ref) and depth < 32:
            obj = self.load(obj.num)
            depth += 1
        return obj

    def data_of(self, stream):
        stream = self.get(stream)
        if isinstance(stream, list):
            return b"\n".join(self.data_of(part) for part in stream)
        if not isinstance(stream, Stream):
            return b""
        if stream._data is None:
            stream._data = decode_stream(self, stream)
        return stream._data

    def pages(self):
        out = []

        def walk(node, inherited, depth=0):
            node = self.get(node)
            if not isinstance(node, dict) or depth > 64:
                return
            values = dict(inherited)
            for key in ("Resources", "MediaBox", "CropBox", "Rotate"):
                if key in node:
                    values[key] = self.get(node[key])
            if node.get("Type") == "Pages" or ("Kids" in node and node.get("Type") != "Page"):
                for kid in self.get(node.get("Kids")) or []:
                    walk(kid, values, depth + 1)
            else:
                out.append((node, values))

        walk(self.root.get("Pages"), {})
        return out


# ======================================================================================= fonts
STANDARD_14 = {"Helvetica": "Arial", "Times": "Times New Roman", "Courier": "Courier New",
               "ArialMT": "Arial", "TimesNewRomanPSMT": "Times New Roman", "Symbol": "Symbol"}
GLYPHS = {
    "space": " ", "exclam": "!", "quotedbl": '"', "numbersign": "#", "dollar": "$", "percent": "%",
    "ampersand": "&", "quotesingle": "'", "quoteright": "’", "quoteleft": "‘", "parenleft": "(",
    "parenright": ")", "asterisk": "*", "plus": "+", "comma": ",", "hyphen": "-", "period": ".",
    "slash": "/", "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "colon": ":", "semicolon": ";", "less": "<", "equal": "=",
    "greater": ">", "question": "?", "at": "@", "bracketleft": "[", "backslash": "\\", "bracketright": "]",
    "asciicircum": "^", "underscore": "_", "grave": "`", "braceleft": "{", "bar": "|", "braceright": "}",
    "asciitilde": "~", "bullet": "•", "endash": "–", "emdash": "—", "quotedblleft": "“",
    "quotedblright": "”", "quotedblbase": "„", "quotesinglbase": "‚", "ellipsis": "…", "fi": "fi", "fl": "fl",
    "ff": "ff", "ffi": "ffi", "ffl": "ffl", "dotlessi": "ı", "Idotaccent": "İ", "Idot": "İ", "gbreve": "ğ",
    "Gbreve": "Ğ", "scedilla": "ş", "Scedilla": "Ş", "scommaaccent": "ș", "Scommaaccent": "Ș",
    "ccedilla": "ç", "Ccedilla": "Ç", "odieresis": "ö", "Odieresis": "Ö", "udieresis": "ü",
    "Udieresis": "Ü", "adieresis": "ä", "Adieresis": "Ä", "germandbls": "ß", "eacute": "é", "Eacute": "É",
    "egrave": "è", "agrave": "à", "acircumflex": "â", "Acircumflex": "Â", "icircumflex": "î",
    "Icircumflex": "Î", "ucircumflex": "û", "Ucircumflex": "Û", "ecircumflex": "ê", "ocircumflex": "ô",
    "degree": "°", "copyright": "©", "registered": "®", "trademark": "™", "section": "§",
    "paragraph": "¶", "periodcentered": "·", "multiply": "×", "divide": "÷", "minus": "−",
    "arrowright": "→", "arrowleft": "←", "Euro": "€", "sterling": "£", "yen": "¥", "cent": "¢",
    "guillemotleft": "«", "guillemotright": "»", "nbspace": " ", "uni00A0": " ",
}


def glyph_text(name):
    name = str(name)
    if name in GLYPHS:
        return GLYPHS[name]
    base = name.split(".")[0].split("_")[0]
    if base in GLYPHS:
        return GLYPHS[base]
    if len(base) == 1:
        return base
    match = re.fullmatch(r"uni([0-9A-Fa-f]{4,6})", base) or re.fullmatch(r"u([0-9A-Fa-f]{4,6})", base)
    if match:
        try:
            return chr(int(match.group(1), 16))
        except ValueError:
            return ""
    return ""


def _cmap_hex(value):
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    return b""


def _utf16(raw):
    try:
        return raw.decode("utf-16-be", errors="ignore")
    except Exception:
        return ""


def parse_cmap(data):
    """ToUnicode (and code space) of a CMap program: code bytes → text, and the code lengths."""
    mapping, lengths = {}, set()
    items = []
    parser = Parser(data)
    while True:
        token = parser.next()
        if token is None:
            break
        if token[0] in ("[", "<<"):
            try:
                items.append(parser.value(token))
            except PdfError:
                break
        else:
            items.append(token[0])
    index, size = 0, len(items)
    while index < size:
        word = items[index]
        if word == "begincodespacerange":
            index += 1
            while index + 1 < size and items[index] != "endcodespacerange":
                low = _cmap_hex(items[index])
                if low:
                    lengths.add(len(low))
                index += 2
        elif word == "beginbfchar":
            index += 1
            while index + 1 < size and items[index] != "endbfchar":
                source, target = _cmap_hex(items[index]), items[index + 1]
                if source:
                    mapping[source] = _utf16(target) if isinstance(target, bytes) else glyph_text(target)
                index += 2
        elif word == "beginbfrange":
            index += 1
            while index + 2 < size and items[index] != "endbfrange":
                low, high, target = _cmap_hex(items[index]), _cmap_hex(items[index + 1]), items[index + 2]
                index += 3
                if not low or len(low) != len(high):
                    continue
                start, stop = int.from_bytes(low, "big"), int.from_bytes(high, "big")
                if stop - start > 65535:
                    continue
                for offset, code in enumerate(range(start, stop + 1)):
                    key = code.to_bytes(len(low), "big")
                    if isinstance(target, list):
                        if offset < len(target) and isinstance(target[offset], bytes):
                            mapping[key] = _utf16(target[offset])
                    elif isinstance(target, bytes) and target:
                        base = bytearray(target)
                        value = int.from_bytes(base[-2:] if len(base) >= 2 else base, "big") + offset
                        tail = value.to_bytes(2 if len(base) >= 2 else 1, "big")
                        mapping[key] = _utf16(bytes(base[:-2]) + tail if len(base) >= 2 else tail)
        elif word in ("begincidchar", "begincidrange"):
            index += 1
        else:
            index += 1
    return mapping, lengths


# Symbol and Wingdings put their signs in the private use area (U+F020-U+F0FF): the ones lists use.
SYMBOL_SIGNS = {0xF0B7: "•", 0xF0A7: "▪", 0xF0D8: "➢", 0xF0FC: "✓", 0xF06C: "●", 0xF06E: "■",
                0xF071: "❑", 0xF076: "❖", 0xF0A8: "◻", 0xF0E0: "→", 0xF0E8: "➔", 0xF0F0: "⇨",
                0xF0D9: "◆", 0xF075: "◆", 0xF077: "◆", 0xF0A1: "○", 0xF0B2: "″", 0xF0AE: "→",
                0xF0DE: "⇒", 0xF0AC: "←", 0xF0B3: "≥", 0xF0A3: "≤", 0xF0B9: "≠", 0xF0BB: "≈",
                0xF0B1: "±", 0xF0D7: "·", 0xF0BE: "—", 0xF02D: "−", 0xF02A: "∗", 0xF0C6: "∅",
                0xF0A5: "∞", 0xF0B6: "∂", 0xF0E5: "∑", 0xF0D6: "√", 0xF0F2: "∫", 0xF0C5: "⊕"}
_FONT_CHARS = "".join(chr(c) for c in [*range(0x20, 0x7F), *range(0xA0, 0x250), *range(0x370, 0x530),
                                       *range(0x2000, 0x2070), *range(0x2190, 0x2300), *range(0x25A0, 0x2600)])


# Adobe's Symbol encoding: the Symbol font's codes as Unicode (Greek letters, maths signs).
SYMBOL_ENCODING = {0x20: ' ', 0x21: '!', 0x22: '∀', 0x23: '#', 0x24: '∃', 0x25: '%', 0x26: '&', 0x27: '∋', 0x28: '(', 0x29: ')', 0x2A: '∗', 0x2B: '+', 0x2C: ',', 0x2D: '−', 0x2E: '.', 0x2F: '/', 0x30: '0', 0x31: '1', 0x32: '2', 0x33: '3', 0x34: '4', 0x35: '5', 0x36: '6', 0x37: '7', 0x38: '8', 0x39: '9', 0x3A: ':', 0x3B: ';', 0x3C: '<', 0x3D: '=', 0x3E: '>', 0x3F: '?', 0x40: '≅', 0x41: 'Α', 0x42: 'Β', 0x43: 'Χ', 0x44: 'Δ', 0x45: 'Ε', 0x46: 'Φ', 0x47: 'Γ', 0x48: 'Η', 0x49: 'Ι', 0x4A: 'ϑ', 0x4B: 'Κ', 0x4C: 'Λ', 0x4D: 'Μ', 0x4E: 'Ν', 0x4F: 'Ο', 0x50: 'Π', 0x51: 'Θ', 0x52: 'Ρ', 0x53: 'Σ', 0x54: 'Τ', 0x55: 'Υ', 0x56: 'ς', 0x57: 'Ω', 0x58: 'Ξ', 0x59: 'Ψ', 0x5A: 'Ζ', 0x5B: '[', 0x5C: '∴', 0x5D: ']', 0x5E: '⊥', 0x5F: '_', 0x60: '‾', 0x61: 'α', 0x62: 'β', 0x63: 'χ', 0x64: 'δ', 0x65: 'ε', 0x66: 'φ', 0x67: 'γ', 0x68: 'η', 0x69: 'ι', 0x6A: 'ϕ', 0x6B: 'κ', 0x6C: 'λ', 0x6D: 'μ', 0x6E: 'ν', 0x6F: 'ο', 0x70: 'π', 0x71: 'θ', 0x72: 'ρ', 0x73: 'σ', 0x74: 'τ', 0x75: 'υ', 0x76: 'ϖ', 0x77: 'ω', 0x78: 'ξ', 0x79: 'ψ', 0x7A: 'ζ', 0x7B: '{', 0x7C: '|', 0x7D: '}', 0x7E: '∼', 0xA0: '€', 0xA1: 'ϒ', 0xA2: '′', 0xA3: '≤', 0xA4: '⁄', 0xA5: '∞', 0xA6: 'ƒ', 0xA7: '♣', 0xA8: '♦', 0xA9: '♥', 0xAA: '♠', 0xAB: '↔', 0xAC: '←', 0xAD: '↑', 0xAE: '→', 0xAF: '↓', 0xB0: '°', 0xB1: '±', 0xB2: '″', 0xB3: '≥', 0xB4: '×', 0xB5: '∝', 0xB6: '∂', 0xB7: '•', 0xB8: '÷', 0xB9: '≠', 0xBA: '≡', 0xBB: '≈', 0xBC: '…', 0xBD: '│', 0xBE: '─', 0xBF: '↵', 0xC0: 'ℵ', 0xC1: 'ℑ', 0xC2: 'ℜ', 0xC3: '℘', 0xC4: '⊗', 0xC5: '⊕', 0xC6: '∅', 0xC7: '∩', 0xC8: '∪', 0xC9: '⊃', 0xCA: '⊇', 0xCB: '⊄', 0xCC: '⊂', 0xCD: '⊆', 0xCE: '∈', 0xCF: '∉', 0xD0: '∠', 0xD1: '∇', 0xD2: '®', 0xD3: '©', 0xD4: '™', 0xD5: '∏', 0xD6: '√', 0xD7: '⋅', 0xD8: '¬', 0xD9: '∧', 0xDA: '∨', 0xDB: '⇔', 0xDC: '⇐', 0xDD: '⇑', 0xDE: '⇒', 0xDF: '⇓', 0xE0: '◊', 0xE1: '〈', 0xE2: '®', 0xE3: '©', 0xE4: '™', 0xE5: '∑', 0xE6: '⎛', 0xE7: '⎜', 0xE8: '⎝', 0xE9: '⎡', 0xEA: '⎢', 0xEB: '⎣', 0xEC: '⎧', 0xED: '⎨', 0xEE: '⎩', 0xEF: '⎪', 0xF1: '〉', 0xF2: '∫', 0xF3: '⌠', 0xF4: '⎮', 0xF5: '⌡', 0xF6: '⎞', 0xF7: '⎟', 0xF8: '⎠', 0xF9: '⎤', 0xFA: '⎥', 0xFB: '⎦', 0xFC: '⎫', 0xFD: '⎬', 0xFE: '⎭'}


def _symbol_sign(text, symbol_font=False):
    """Private-use codes (Word puts Symbol and Wingdings signs there) as real characters: the
    Symbol font by its own encoding (ρ, =, ≤…), Wingdings bullets by look, anything else as •."""
    if not text or not any(0xF000 <= ord(c) <= 0xF0FF for c in text):
        return text

    def sign(c):
        code = ord(c)
        if not 0xF000 <= code <= 0xF0FF:
            return c
        if symbol_font and (code - 0xF000) in SYMBOL_ENCODING:
            return SYMBOL_ENCODING[code - 0xF000]
        return SYMBOL_SIGNS.get(code, "•")
    return "".join(sign(c) for c in text)


def _formula_sign(text):
    """Whether a character set in an equation font starts a formula: not a space, and not a
    bullet or box sign that browsers and Word borrow from Cambria Math for lists."""
    if not text or text.isspace():
        return False
    return not any(c in "•·▪◦‧∙‣⁃" or 0x2500 <= ord(c) <= 0x27BF for c in text)


def _glyph_characters(data):
    """glyph id -> the characters an embedded TrueType font's own cmap gives it (or {})."""
    try:
        from PySide6.QtGui import QGuiApplication, QRawFont
        if QGuiApplication.instance() is None:
            return {}
        font = QRawFont(bytes(data), 12)
        if not font.isValid():
            return {}
        glyphs = font.glyphIndexesForString(_FONT_CHARS)
    except Exception:
        return {}
    if len(glyphs) != len(_FONT_CHARS):
        return {}
    found = {}
    for char, glyph in zip(_FONT_CHARS, glyphs):
        if glyph:
            found.setdefault(int(glyph), []).append(char)
    return found


class Font:
    def __init__(self, doc, font):
        self.doc = doc
        font = doc.get(font) if font is not None else {}
        font = font if isinstance(font, dict) else {}
        get = doc.get
        self.subtype = str(get(font.get("Subtype")) or "Type1")
        base = str(get(font.get("BaseFont")) or "")
        descendant = None
        if self.subtype == "Type0":
            kids = get(font.get("DescendantFonts")) or []
            descendant = get(kids[0]) if kids else None
            descendant = descendant if isinstance(descendant, dict) else {}
        descriptor = get((descendant or font).get("FontDescriptor")) or {}
        descriptor = descriptor if isinstance(descriptor, dict) else {}
        name = base.split("+", 1)[-1] if "+" in base[:8] else base
        if not name:
            name = str(get(descriptor.get("FontName")) or "")
            name = name.split("+", 1)[-1]
        flags = int(get(descriptor.get("Flags")) or 0)
        weight = get(descriptor.get("FontWeight"))
        lowered = name.lower()
        self.bold = bool(re.search(r"bold|black|heavy|semibold|demi|extrab", lowered)) or (
            isinstance(weight, (int, float)) and weight >= 600) or bool(flags & (1 << 18))
        self.italic = bool(re.search(r"italic|oblique", lowered)) or bool(
            get(descriptor.get("ItalicAngle")) not in (0, None))
        family = re.split(r"[-,]", name)[0]
        family = re.sub(r"(MT|PS|PSMT|Std|Pro|LT)$", "", family)
        family = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", family).strip()
        for key, value in STANDARD_14.items():
            if name.startswith(key):
                family = value
        self.family = family or "Arial"
        ascent = get(descriptor.get("Ascent"))
        descent = get(descriptor.get("Descent"))
        self.ascent = (ascent / 1000) if isinstance(ascent, (int, float)) and 300 < ascent < 1500 else .9
        self.descent = (descent / 1000) if isinstance(descent, (int, float)) and -600 < descent < 0 else -.22
        self.matrix = 0.001
        if self.subtype == "Type3":
            matrix = get(font.get("FontMatrix")) or [0.001]
            self.matrix = float(matrix[0]) if matrix else 0.001
        # Character codes and how many bytes they take.
        self.to_unicode, lengths = {}, set()
        tounicode = get(font.get("ToUnicode"))
        if isinstance(tounicode, Stream):
            self.to_unicode, lengths = parse_cmap(doc.data_of(tounicode))
        self.two_byte = self.subtype == "Type0"
        self.symbolic = bool(re.search(r"symbol|wingding|webding|dingbat", name.lower()))
        self.symbol_font = name.lower().startswith("symbol")
        # Fonts that set equations: their lines are laid out with sub- and superscripts, stacked
        # fractions and stretched brackets that text boxes cannot hold.
        self.math = self.symbol_font or bool(re.search(
            r"math|mt ?extra|euclid|^cm(mi|sy|ex|bsy)|^stix|^xits|^latinmodernmath|^mtsy|^mtmi|^rmtmi", name.lower()))
        if self.symbolic:
            self.family = "Segoe UI Symbol"
        if self.two_byte and not self.symbolic:
            self._check_to_unicode(doc, descendant or {}, descriptor)
        self.to_unicode = {key: _symbol_sign(value, self.symbol_font) for key, value in self.to_unicode.items()}
        self.code_lengths = sorted(lengths) if self.two_byte and lengths else ([2] if self.two_byte else [1])
        if self.two_byte:
            encoding = get(font.get("Encoding"))
            if isinstance(encoding, Stream):
                _, space = parse_cmap(doc.data_of(encoding))
                if space:
                    self.code_lengths = sorted(space)
        # Widths
        self.widths, self.default_width = {}, 1000 if self.two_byte else 500
        if self.two_byte:
            self.default_width = get((descendant or {}).get("DW")) or 1000
            array = get((descendant or {}).get("W")) or []
            index = 0
            while index < len(array):
                first = get(array[index])
                nxt = get(array[index + 1]) if index + 1 < len(array) else None
                if isinstance(nxt, list):
                    for offset, width in enumerate(nxt):
                        self.widths[int(first) + offset] = float(get(width) or 0)
                    index += 2
                elif index + 2 < len(array):
                    last, width = get(array[index + 1]), get(array[index + 2])
                    if isinstance(first, int) and isinstance(last, int) and last - first < 70000:
                        for code in range(first, last + 1):
                            self.widths[code] = float(width or 0)
                    index += 3
                else:
                    break
        else:
            first = int(get(font.get("FirstChar")) or 0)
            for offset, width in enumerate(get(font.get("Widths")) or []):
                self.widths[first + offset] = float(get(width) or 0)
            missing = get(descriptor.get("MissingWidth"))
            if isinstance(missing, (int, float)) and missing:
                self.default_width = missing
        # Simple-font encoding (used when ToUnicode does not cover a code)
        self.encoding = {}
        if not self.two_byte:
            encoding = get(font.get("Encoding"))
            base_name, differences = "StandardEncoding", []
            if isinstance(encoding, dict):
                base_name = str(get(encoding.get("BaseEncoding")) or base_name)
                differences = get(encoding.get("Differences")) or []
            elif isinstance(encoding, str):
                base_name = str(encoding)
            codec = "mac_roman" if base_name == "MacRomanEncoding" else "cp1252"
            for code in range(256):
                try:
                    self.encoding[code] = bytes([code]).decode(codec)
                except UnicodeDecodeError:
                    self.encoding[code] = ""
            code = 0
            for entry in differences:
                entry = get(entry)
                if isinstance(entry, int):
                    code = entry
                elif isinstance(entry, str):
                    self.encoding[code] = glyph_text(entry)
                    code += 1
            if name.startswith("Symbol"):
                self.encoding = {code: SYMBOL_ENCODING.get(code, "") for code in range(256)}
            elif "Symbol" in name or "Dingbat" in name:
                self.encoding = {code: ("•" if code in (0xB7, 0x6C, 0xA8) else "") for code in range(256)}

    def _check_to_unicode(self, doc, descendant, descriptor):
        """Some PDF writers (Word's Save as PDF among them) put wrong letters in ToUnicode — a
        Turkish ş comes out as Ģ, İ as Ġ, quotes as dashes — while the embedded font itself knows
        the right ones. Where the two disagree, the font's own character table wins; codes the
        ToUnicode table leaves out are filled from it too."""
        get = doc.get
        program = get(descriptor.get("FontFile2"))
        if not isinstance(program, Stream) or str(get(descendant.get("Subtype")) or "") != "CIDFontType2":
            return
        to_gid = get(descendant.get("CIDToGIDMap"))
        table = None
        if isinstance(to_gid, Stream):
            try:
                table = doc.data_of(to_gid)
            except Exception:
                return
        elif to_gid not in (None, "Identity"):
            return
        try:
            characters = _glyph_characters(doc.data_of(program))
        except Exception:
            characters = {}
        if not characters:
            return

        def glyph(cid):
            if table is None:
                return cid
            return int.from_bytes(table[cid * 2:cid * 2 + 2], "big") if cid * 2 + 2 <= len(table) else 0
        if self.to_unicode:
            for key, value in list(self.to_unicode.items()):
                known = characters.get(glyph(int.from_bytes(key, "big")))
                if known and len(value) == 1 and value not in known and not value.isspace():
                    self.to_unicode[key] = known[0]
        elif str(get(get(descendant.get("CIDSystemInfo") or {}).get("Ordering") if isinstance(
                get(descendant.get("CIDSystemInfo")), dict) else "") or "") in ("", "Identity"):
            for code in range(0, 0x10000):
                known = characters.get(glyph(code))
                if known:
                    self.to_unicode[code.to_bytes(2, "big")] = known[0]
                if table is not None and code * 2 + 2 > len(table):
                    break

    def codes(self, data):
        """(code bytes, code number) for a shown string."""
        if not self.two_byte:
            return [(data[i:i + 1], data[i]) for i in range(len(data))]
        out, pos, lengths = [], 0, self.code_lengths
        while pos < len(data):
            size = lengths[-1]
            for length in lengths:
                if data[pos:pos + length] in self.to_unicode:
                    size = length
                    break
            raw = data[pos:pos + size]
            out.append((raw, int.from_bytes(raw, "big")))
            pos += size
        return out

    def text(self, raw, code):
        if raw in self.to_unicode:
            return self.to_unicode[raw]
        if self.two_byte:
            return ""
        return _symbol_sign(self.encoding.get(code, ""), self.symbol_font)

    def width(self, code):
        return self.widths.get(code, self.default_width) * self.matrix


# ======================================================================================= colours
def _clamp(value):
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def to_rgb(space, values):
    values = [_clamp(v) for v in values if isinstance(v, (int, float))]
    kind = space[0] if isinstance(space, tuple) else space
    if kind == "Gray" or (kind not in ("RGB", "CMYK", "Indexed") and len(values) == 1):
        g = values[0] if values else 0
        return (g, g, g)
    if kind == "CMYK" or (kind not in ("RGB", "Indexed") and len(values) == 4):
        c, m, y, k = (values + [0, 0, 0, 0])[:4]
        return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    if kind == "Indexed" and isinstance(space, tuple):
        _, base, high, lookup = space
        count = {"Gray": 1, "CMYK": 4}.get(base, 3)
        index = int(round(float(values[0] * 255 if values and values[0] <= 1 and high > 1 else (values[0] if values else 0))))
        part = lookup[index * count:(index + 1) * count]
        if len(part) == count:
            return to_rgb(base, [b / 255 for b in part])
        return (0, 0, 0)
    if kind == "Tint" and values:
        t = values[0]
        return (1 - t * .85, 1 - t * .85, 1 - t * .85)
    if len(values) >= 3:
        return tuple(values[:3])
    return (0, 0, 0)


# ======================================================================================= interpreter
def mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)


def apply(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _intersect(a, b):
    if a is None:
        return b
    if b is None:
        return a
    box = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return box if box[2] > box[0] and box[3] > box[1] else (box[0], box[1], box[0], box[1])


class State:
    __slots__ = ("ctm", "fill", "stroke", "fill_alpha", "stroke_alpha", "width", "clip", "fill_space",
                 "stroke_space", "font", "size", "char_space", "word_space", "scale", "leading", "rise",
                 "render", "cap", "join", "fill_pattern")

    def __init__(self, ctm):
        self.ctm = ctm
        self.fill = self.stroke = (0, 0, 0)
        self.fill_alpha = self.stroke_alpha = 1.0
        self.width = 1.0
        self.clip = None
        self.fill_space = self.stroke_space = "Gray"
        self.font, self.size = None, 0.0
        self.char_space = self.word_space = 0.0
        self.scale, self.leading, self.rise, self.render = 1.0, 0.0, 0.0, 0
        self.cap = self.join = 0
        self.fill_pattern = None

    def copy(self):
        twin = State.__new__(State)
        for key in State.__slots__:
            setattr(twin, key, getattr(self, key))
        return twin


class Interpreter:
    """Runs a page's content and records what it paints, in page points with the origin top left."""

    def __init__(self, doc, page_matrix, page_box):
        self.doc = doc
        self.paths, self.images, self.glyphs = [], [], []
        self.order = 0
        self.fonts = {}
        self.base = page_matrix
        self.page_box = page_box
        self.unknown = 0

    # ---- resources
    def resource(self, resources, kind, name):
        group = self.doc.get(resources.get(kind)) if isinstance(resources, dict) else None
        return self.doc.get(group.get(str(name))) if isinstance(group, dict) else None

    def color_space(self, resources, name):
        name = str(name)
        if name in ("DeviceGray", "G", "CalGray"):
            return "Gray"
        if name in ("DeviceRGB", "RGB", "CalRGB", "Lab"):
            return "RGB"
        if name in ("DeviceCMYK", "CMYK"):
            return "CMYK"
        if name == "Pattern":
            return "Pattern"
        space = self.resource(resources, "ColorSpace", name)
        return self.describe_space(space)

    def describe_space(self, space, depth=0):
        space = self.doc.get(space)
        if isinstance(space, str):
            return {"DeviceGray": "Gray", "DeviceRGB": "RGB", "DeviceCMYK": "CMYK", "Pattern": "Pattern",
                    "CalRGB": "RGB", "CalGray": "Gray"}.get(str(space), "RGB")
        if isinstance(space, list) and space and depth < 4:
            kind = str(self.doc.get(space[0]))
            if kind == "ICCBased":
                stream = self.doc.get(space[1])
                count = int(self.doc.get(stream.get("N")) or 3) if isinstance(stream, Stream) else 3
                return {1: "Gray", 4: "CMYK"}.get(count, "RGB")
            if kind in ("CalRGB", "Lab"):
                return "RGB"
            if kind == "CalGray":
                return "Gray"
            if kind in ("Indexed", "I"):
                base = self.describe_space(space[1], depth + 1)
                lookup = self.doc.get(space[3])
                lookup = self.doc.data_of(lookup) if isinstance(lookup, Stream) else (lookup or b"")
                return ("Indexed", base if isinstance(base, str) else "RGB", int(self.doc.get(space[2]) or 0), lookup)
            if kind in ("Separation", "DeviceN"):
                return "Tint"
            if kind == "Pattern":
                return "Pattern"
        return "RGB"

    def font(self, resources, name):
        font = self.resource(resources, "Font", name)
        key = id(font)
        if key not in self.fonts:
            self.fonts[key] = Font(self.doc, font)
        return self.fonts[key]

    # ---- running
    def run(self, data, resources, state, depth=0):
        if depth > 12:
            return
        stack, operands = [], []
        path, pending_clip, path_rect = [], None, False
        text_matrix = line_matrix = (1, 0, 0, 1, 0, 0)
        parser = Parser(data)
        while True:
            token = parser.next()
            if token is None:
                break
            item = token[0]
            if not isinstance(item, Keyword) or item in ("[", "<<"):
                try:
                    operands.append(parser.value(token))
                except PdfError:
                    break
                continue
            op = str(item)
            ops = operands
            operands = []
            try:
                if op == "q":
                    stack.append(state.copy())
                elif op == "Q":
                    if stack:
                        state = stack.pop()
                elif op == "cm" and len(ops) >= 6:
                    state.ctm = mul(tuple(float(v) for v in ops[:6]), state.ctm)
                elif op == "w" and ops:
                    state.width = float(ops[0])
                elif op == "J" and ops:
                    state.cap = int(ops[0])
                elif op == "j" and ops:
                    state.join = int(ops[0])
                elif op == "gs" and ops:
                    gs = self.resource(resources, "ExtGState", ops[0])
                    if isinstance(gs, dict):
                        if "ca" in gs:
                            state.fill_alpha = _clamp(self.doc.get(gs["ca"]))
                        if "CA" in gs:
                            state.stroke_alpha = _clamp(self.doc.get(gs["CA"]))
                        if "LW" in gs:
                            state.width = float(self.doc.get(gs["LW"]) or state.width)
                # colours
                elif op in ("g", "G", "rg", "RG", "k", "K"):
                    space = {"g": "Gray", "G": "Gray", "rg": "RGB", "RG": "RGB", "k": "CMYK", "K": "CMYK"}[op]
                    color = to_rgb(space, ops)
                    if op.islower():
                        state.fill, state.fill_space, state.fill_pattern = color, space, None
                    else:
                        state.stroke, state.stroke_space = color, space
                elif op in ("cs", "CS") and ops:
                    space = self.color_space(resources, ops[0])
                    if op == "cs":
                        state.fill_space, state.fill_pattern = space, None
                        state.fill = (0, 0, 0)
                    else:
                        state.stroke_space = space
                        state.stroke = (0, 0, 0)
                elif op in ("sc", "scn", "SC", "SCN"):
                    fill = op in ("sc", "scn")
                    space = state.fill_space if fill else state.stroke_space
                    if ops and isinstance(ops[-1], Name):
                        color = self.pattern_color(resources, ops[-1])
                        if fill:
                            state.fill_pattern = ops[-1]
                    else:
                        color = to_rgb(space, ops)
                    if fill:
                        state.fill = color
                    else:
                        state.stroke = color
                # paths
                elif op == "m" and len(ops) >= 2:
                    path.append([("M", apply(state.ctm, float(ops[0]), float(ops[1])))])
                    path_rect = False
                elif op == "l" and len(ops) >= 2:
                    if not path:
                        path.append([("M", apply(state.ctm, float(ops[0]), float(ops[1])))])
                    path[-1].append(("L", apply(state.ctm, float(ops[0]), float(ops[1]))))
                elif op in ("c", "v", "y") and len(ops) >= 4:
                    values = [float(v) for v in ops]
                    if not path:
                        path.append([("M", apply(state.ctm, values[-2], values[-1]))])
                    current = path[-1][-1][-1]
                    if op == "c":
                        p1, p2, p3 = (values[0], values[1]), (values[2], values[3]), (values[4], values[5])
                        p1, p2, p3 = apply(state.ctm, *p1), apply(state.ctm, *p2), apply(state.ctm, *p3)
                    elif op == "v":
                        p1, p2, p3 = current, apply(state.ctm, values[0], values[1]), apply(state.ctm, values[2], values[3])
                    else:
                        p1, p3 = apply(state.ctm, values[0], values[1]), apply(state.ctm, values[2], values[3])
                        p2 = p3
                    path[-1].append(("C", p1, p2, p3))
                elif op == "h":
                    if path:
                        path[-1].append(("Z",))
                elif op == "re" and len(ops) >= 4:
                    x, y, w, h = (float(v) for v in ops[:4])
                    corners = [apply(state.ctm, x, y), apply(state.ctm, x + w, y),
                               apply(state.ctm, x + w, y + h), apply(state.ctm, x, y + h)]
                    # Only an upright rectangle is a box; a slanted or turned one is a drawing.
                    upright = abs(state.ctm[1]) < 1e-6 * max(1, abs(state.ctm[0])) and abs(state.ctm[2]) < 1e-6 * max(1, abs(state.ctm[3]))
                    path_rect = not path and upright
                    path.append([("M", corners[0]), ("L", corners[1]), ("L", corners[2]), ("L", corners[3]), ("Z",)])
                elif op in ("W", "W*"):
                    pending_clip = True
                elif op in ("S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n"):
                    if op in ("s", "b", "b*") and path:
                        path[-1].append(("Z",))
                    if path:
                        points = [p for sub in path for seg in sub for p in seg[1:]]
                        box = _bbox(points) if points else None
                        if op != "n" and box is not None:
                            self.add_path(path, op, state, box, path_rect)
                        if pending_clip and box is not None:
                            state.clip = _intersect(state.clip, box)
                    path, pending_clip, path_rect = [], None, False
                # text
                elif op == "BT":
                    text_matrix = line_matrix = (1, 0, 0, 1, 0, 0)
                elif op == "Tf" and len(ops) >= 2:
                    state.font = self.font(resources, ops[0])
                    state.size = float(ops[1])
                elif op == "Tc" and ops:
                    state.char_space = float(ops[0])
                elif op == "Tw" and ops:
                    state.word_space = float(ops[0])
                elif op == "Tz" and ops:
                    state.scale = float(ops[0]) / 100
                elif op == "TL" and ops:
                    state.leading = float(ops[0])
                elif op == "Ts" and ops:
                    state.rise = float(ops[0])
                elif op == "Tr" and ops:
                    state.render = int(ops[0])
                elif op == "Tm" and len(ops) >= 6:
                    text_matrix = line_matrix = tuple(float(v) for v in ops[:6])
                elif op in ("Td", "TD") and len(ops) >= 2:
                    tx, ty = float(ops[0]), float(ops[1])
                    if op == "TD":
                        state.leading = -ty
                    text_matrix = line_matrix = mul((1, 0, 0, 1, tx, ty), line_matrix)
                elif op == "T*":
                    text_matrix = line_matrix = mul((1, 0, 0, 1, 0, -state.leading), line_matrix)
                elif op in ("Tj", "'", '"', "TJ"):
                    if op in ("'", '"'):
                        if op == '"' and len(ops) >= 3:
                            state.word_space, state.char_space = float(ops[0]), float(ops[1])
                        text_matrix = line_matrix = mul((1, 0, 0, 1, 0, -state.leading), line_matrix)
                    shown = ops[-1] if ops else b""
                    parts = shown if op == "TJ" and isinstance(shown, list) else [shown]
                    text_matrix = self.show(parts, state, text_matrix)
                # objects
                elif op == "Do" and ops:
                    self.do(resources, ops[0], state, depth)
                elif op == "sh":
                    box = state.clip or self.page_box
                    color = self.shading_color(resources, ops[0] if ops else None)
                    if color is not None and box is not None:
                        x0, y0, x1, y1 = box
                        sub = [("M", (x0, y0)), ("L", (x1, y0)), ("L", (x1, y1)), ("L", (x0, y1)), ("Z",)]
                        shaded = state.copy()
                        shaded.fill, shaded.fill_pattern = color, None
                        shaded.clip = None
                        self.add_path([sub], "f", shaded, box, True)
                elif op == "BI":
                    self.inline_image(parser, state)
                elif op in ("d0", "d1", "BX", "EX", "MP", "DP", "BMC", "BDC", "EMC", "ri", "i", "M", "d", "ET", "Tk"):
                    pass
                else:
                    self.unknown += 1
            except (ValueError, TypeError, IndexError, ZeroDivisionError, OverflowError):
                continue

    def pattern_color(self, resources, name):
        pattern = self.resource(resources, "Pattern", name)
        if isinstance(pattern, (dict, Stream)):
            shading = self.doc.get(pattern.get("Shading"))
            if shading is not None:
                return self.shading_color_of(shading)
        return (.6, .6, .6)

    def shading_color(self, resources, name):
        if name is None:
            return None
        return self.shading_color_of(self.resource(resources, "Shading", name))

    def shading_color_of(self, shading):
        """A blend is kept as its middle colour (enough for a backdrop behind text)."""
        shading = self.doc.get(shading)
        if isinstance(shading, Stream):
            shading = shading.dict
        if not isinstance(shading, dict):
            return None
        space = self.describe_space(shading.get("ColorSpace"))
        function = self.doc.get(shading.get("Function"))
        if isinstance(function, list) and function:
            function = self.doc.get(function[0])
        if isinstance(function, Stream):
            function = function.dict
        if isinstance(function, dict):
            if "C0" in function or "C1" in function:
                c0 = self.doc.get(function.get("C0")) or [0]
                c1 = self.doc.get(function.get("C1")) or [1]
                mid = [(float(a) + float(b)) / 2 for a, b in zip(c0, c1)]
                return to_rgb(space, mid)
            functions = self.doc.get(function.get("Functions"))
            if isinstance(functions, list) and functions:
                first = self.doc.get(functions[0])
                first = first.dict if isinstance(first, Stream) else first
                if isinstance(first, dict):
                    return to_rgb(space, self.doc.get(first.get("C0")) or [0])
        return to_rgb(space, [.5, .5, .5, .5][:{"Gray": 1, "CMYK": 4}.get(space, 3)])

    def add_path(self, path, op, state, box, rect):
        fill = op in ("f", "F", "f*", "B", "B*", "b", "b*")
        stroke = op in ("S", "s", "B", "B*", "b", "b*")
        scale = math.sqrt(abs(state.ctm[0] * state.ctm[3] - state.ctm[1] * state.ctm[2])) or 1.0
        self.order += 1
        self.paths.append({
            "subpaths": path, "box": box, "order": self.order, "rect": rect,
            "fill": (*state.fill, state.fill_alpha) if fill else None,
            "stroke": (*state.stroke, state.stroke_alpha) if stroke else None,
            "width": max(.25, state.width * scale) if stroke else 0.0,
            "evenodd": op in ("f*", "B*", "b*"), "clip": state.clip, "cap": state.cap, "join": state.join,
        })

    def show(self, parts, state, text_matrix):
        font = state.font or Font(self.doc, None)
        size, scale = state.size, state.scale
        visible = state.render not in (3, 7)
        for part in parts:
            if isinstance(part, (int, float)):
                text_matrix = mul((1, 0, 0, 1, -float(part) / 1000 * size * scale, 0), text_matrix)
                continue
            if not isinstance(part, bytes):
                continue
            for raw, code in font.codes(part):
                width = font.width(code)
                full = mul(mul((size * scale, 0, 0, size, 0, state.rise), text_matrix), state.ctm)
                text = font.text(raw, code)
                if text and visible:
                    origin = apply(full, 0, 0)
                    top = apply(full, 0, font.ascent)
                    bottom = apply(full, 0, font.descent)
                    right = apply(full, width, 0)
                    height = math.hypot(full[2], full[3])
                    angle = math.degrees(math.atan2(full[1], full[0]))
                    self.order += 1
                    self.glyphs.append({
                        "text": text, "x0": min(origin[0], right[0]), "x1": max(origin[0], right[0]),
                        "base": origin[1], "top": min(top[1], bottom[1]), "bottom": max(top[1], bottom[1]),
                        "size": height, "angle": angle, "color": state.fill, "alpha": state.fill_alpha,
                        "bold": font.bold, "italic": font.italic, "family": font.family, "order": self.order,
                        "space": text.isspace(), "clip": state.clip,
                        "math": font.math and _formula_sign(text),
                    })
                advance = (width * size + state.char_space
                           + (state.word_space if len(raw) == 1 and code == 32 else 0)) * scale
                text_matrix = mul((1, 0, 0, 1, advance, 0), text_matrix)
        return text_matrix

    def do(self, resources, name, state, depth):
        xobject = self.resource(resources, "XObject", name)
        if not isinstance(xobject, Stream):
            return
        subtype = str(self.doc.get(xobject.get("Subtype")))
        if subtype == "Image":
            corners = [apply(state.ctm, x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
            self.order += 1
            self.images.append({"stream": xobject, "box": _bbox(corners), "order": self.order,
                                "clip": state.clip, "matrix": state.ctm, "alpha": state.fill_alpha,
                                "fill": state.fill})
        elif subtype == "Form":
            inner = state.copy()
            matrix = self.doc.get(xobject.get("Matrix"))
            if isinstance(matrix, list) and len(matrix) == 6:
                inner.ctm = mul(tuple(float(self.doc.get(v)) for v in matrix), inner.ctm)
            box = self.doc.get(xobject.get("BBox"))
            if isinstance(box, list) and len(box) == 4:
                x0, y0, x1, y1 = (float(self.doc.get(v)) for v in box)
                corners = [apply(inner.ctm, x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
                inner.clip = _intersect(inner.clip, _bbox(corners))
            inner_resources = self.doc.get(xobject.get("Resources"))
            self.run(self.doc.data_of(xobject), inner_resources if isinstance(inner_resources, dict) else resources,
                     inner, depth + 1)

    def inline_image(self, parser, state):
        """Inline images are rare and small; they are drawn from the page picture."""
        data = parser.data
        start = data.find(b"ID", parser.pos)
        end = data.find(b"EI", start + 2) if start >= 0 else -1
        while end > 0 and not (data[end - 1:end] in SPACE and data[end + 2:end + 3] in SPACE + b""):
            end = data.find(b"EI", end + 2)
        if end < 0:
            return
        parser.stream = tokens(data, end + 2)
        parser.pending = []
        corners = [apply(state.ctm, x, y) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        self.order += 1
        self.images.append({"stream": None, "box": _bbox(corners), "order": self.order, "clip": state.clip,
                            "matrix": state.ctm, "alpha": state.fill_alpha, "fill": state.fill})


# ======================================================================================= images
def _png(image, quality=-1):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG", quality)
    return bytes(data)


def _jpeg(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPEG", 90)
    return bytes(data)


def _page_file(image):
    """A whole page as a file: lossless where that is no larger (writing and flat colour), so letters
    keep clean edges; JPEG for photos and scans."""
    png, jpeg = _png(image, 80), _jpeg(image)        # 80: packed lightly, several times quicker
    return png if len(png) <= len(jpeg) * 1.5 else jpeg


def decode_image(doc, stream, fill=(0, 0, 0), describe=None):
    """A QImage of an image XObject, or None when the reader cannot decode it."""
    get = doc.get
    width = int(get(stream.get("Width")) or get(stream.get("W")) or 0)
    height = int(get(stream.get("Height")) or get(stream.get("H")) or 0)
    if width <= 0 or height <= 0 or width * height > 40_000_000:
        return None
    filters = get(stream.get("Filter")) or []
    filters = [str(get(f)) for f in (filters if isinstance(filters, list) else [filters])]
    data = decode_stream(doc, stream)
    if any(f in ("DCTDecode", "DCT") for f in filters):
        image = QImage.fromData(data)
        if image.isNull():
            return None
        if image.format() == QImage.Format.Format_CMYK8888 or "Adobe" in str(data[:200]):
            pass
        image = image.convertToFormat(QImage.Format.Format_ARGB32)
    elif any(f in IMAGE_FILTERS for f in filters):
        image = QImage.fromData(data)
        if image.isNull():
            return None
        image = image.convertToFormat(QImage.Format.Format_ARGB32)
    else:
        bits = int(get(stream.get("BitsPerComponent")) or get(stream.get("BPC")) or 8)
        mask = bool(get(stream.get("ImageMask")) or get(stream.get("IM")))
        space = describe(stream.get("ColorSpace") or stream.get("CS")) if describe else "RGB"
        if mask:
            bits = 1
        components = 1 if mask else (4 if space == "CMYK" else 1 if space in ("Gray", "Tint") or isinstance(space, tuple) else 3)
        stride = (width * components * bits + 7) // 8
        if len(data) < stride * height:
            data += bytes(stride * height - len(data))
        image = QImage(width, height, QImage.Format.Format_ARGB32)
        decode = get(stream.get("Decode")) or get(stream.get("D"))
        inverted = isinstance(decode, list) and decode[:2] == [1, 0]
        pixels = []
        if bits == 8 and not isinstance(space, tuple):
            for y in range(height):
                row = data[y * stride:(y + 1) * stride]
                if components == 3:
                    line = [0xFF000000 | (row[i] << 16) | (row[i + 1] << 8) | row[i + 2] for i in range(0, width * 3, 3)]
                elif components == 4:
                    line = []
                    for i in range(0, width * 4, 4):
                        c, m, yy, k = row[i] / 255, row[i + 1] / 255, row[i + 2] / 255, row[i + 3] / 255
                        r, g, b = (int(255 * (1 - c) * (1 - k)), int(255 * (1 - m) * (1 - k)), int(255 * (1 - yy) * (1 - k)))
                        line.append(0xFF000000 | (r << 16) | (g << 8) | b)
                else:
                    line = [0xFF000000 | (v << 16) | (v << 8) | v for v in (255 - x if inverted else x for x in row[:width])]
                pixels.append(line)
        else:
            maximum = (1 << bits) - 1
            for y in range(height):
                row = data[y * stride:(y + 1) * stride]
                values = []
                for x in range(width * components):
                    bit = x * bits
                    byte = row[bit >> 3] if (bit >> 3) < len(row) else 0
                    if bits == 8:
                        values.append(byte)
                    elif bits == 16:
                        values.append(row[(x * 2)] if x * 2 < len(row) else 0)
                    else:
                        values.append((byte >> (8 - bits - (bit & 7))) & maximum)
                line = []
                for x in range(width):
                    if mask:
                        on = values[x] == (1 if inverted else 0)
                        r, g, b = (int(255 * c) for c in fill)
                        line.append(((0xFF if on else 0) << 24) | (r << 16) | (g << 8) | b)
                        continue
                    if isinstance(space, tuple):
                        r, g, b = to_rgb(space, [values[x]])
                    elif components == 1:
                        v = values[x] / maximum if bits != 8 else values[x] / 255
                        r = g = b = (1 - v) if inverted else v
                    else:
                        part = values[x * components:(x + 1) * components]
                        top = 255 if bits in (8, 16) else maximum
                        r, g, b = to_rgb(space, [p / top for p in part])
                    line.append(0xFF000000 | (int(r * 255) << 16) | (int(g * 255) << 8) | int(b * 255))
                pixels.append(line)
        for y, line in enumerate(pixels):
            for x, value in enumerate(line):
                image.setPixel(x, y, value)
    smask = get(stream.get("SMask"))
    if isinstance(smask, Stream):
        alpha = decode_image(doc, smask, describe=lambda _: "Gray")
        if alpha is not None:
            alpha = alpha.scaled(image.size()).convertToFormat(QImage.Format.Format_Grayscale8)
            image.setAlphaChannel(alpha)
    return image


# ======================================================================================= page → slide
def _qcolor(rgba):
    r, g, b = rgba[:3]
    color = QColor.fromRgbF(_clamp(r), _clamp(g), _clamp(b))
    return color


def _qpath(subpaths, map_point=None):
    path = QPainterPath()
    for sub in subpaths:
        for seg in sub:
            kind = seg[0]
            points = [QPointF(*(map_point(p) if map_point else p)) for p in seg[1:]]
            if kind == "M":
                path.moveTo(points[0])
            elif kind == "L":
                path.lineTo(points[0])
            elif kind == "C":
                path.cubicTo(points[0], points[1], points[2])
            elif kind == "Z":
                path.closeSubpath()
    return path


def rect_shape(record):
    """("rectangle" | "ellipse", radius share) when a painted path is a plain box, a rounded box or an oval."""
    subs = [sub for sub in record["subpaths"] if len(sub) > 1]
    if len(subs) != 1:
        return None
    sub = subs[0]
    x0, y0, x1, y1 = record["box"]
    w, h = x1 - x0, y1 - y0
    if w < .5 or h < .5:
        return None
    tol = max(.6, min(w, h) * .02)
    if record["rect"]:
        return "rectangle", 0.0
    ends = [seg[-1] for seg in sub if seg[0] in ("M", "L", "C")]
    curves = [seg for seg in sub if seg[0] == "C"]
    lines = [seg for seg in sub if seg[0] == "L"]

    def on_edge(point):
        x, y = point
        return min(abs(x - x0), abs(x - x1)) < tol or min(abs(y - y0), abs(y - y1)) < tol

    if not curves:
        if len(ends) in (4, 5) and all(min(abs(x - x0), abs(x - x1)) < tol and min(abs(y - y0), abs(y - y1)) < tol for x, y in ends):
            return "rectangle", 0.0
        return None
    if len(curves) % 4 or len(curves) > 32:
        return None
    # Straight sides run along the box edges; the corners are what is left between them.
    straight = []
    previous = None
    for seg in sub:
        if seg[0] == "L" and previous is not None:
            a, b = previous, seg[1]
            if abs(a[1] - b[1]) < tol and min(abs(a[1] - y0), abs(a[1] - y1)) < tol:
                straight.append((min(a[0], b[0]) - x0, x1 - max(a[0], b[0])))
            elif abs(a[0] - b[0]) < tol and min(abs(a[0] - x0), abs(a[0] - x1)) < tol:
                straight.append((min(a[1], b[1]) - y0, y1 - max(a[1], b[1])))
            elif math.dist(a, b) > tol:
                return None
        if seg[0] != "Z":
            previous = seg[-1]
    # Every curve must bulge outwards only as far as the box.
    if not all(x0 - tol <= p[0] <= x1 + tol and y0 - tol <= p[1] <= y1 + tol for seg in curves for p in seg[1:]):
        return None
    if not straight:
        # Curves all round: an oval (its curves touch the middle of each side).
        middles = [(x0 + x1) / 2, (y0 + y1) / 2]
        touches = sum(1 for x, y in ends if abs(x - middles[0]) < tol * 2 or abs(y - middles[1]) < tol * 2)
        return ("ellipse", 0.0) if touches >= 4 else None
    radius = statistics.median(max(0.0, min(a, b)) for a, b in straight)
    return "rectangle", max(0.0, min(.5, radius / max(.1, min(w, h))))


class PageBuilder:
    def __init__(self, doc, page, extras, render_page=None, number=0):
        self.doc = doc
        self.page = page
        self.extras = extras
        self.render_page = render_page
        self.number = number
        box = extras.get("CropBox") or extras.get("MediaBox") or [0, 0, 612, 792]
        box = [float(doc.get(v) or 0) for v in box][:4]
        if len(box) < 4 or box[2] == box[0] or box[3] == box[1]:
            box = [0, 0, 612, 792]
        x0, y0, x1, y1 = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
        rotate = int(doc.get(extras.get("Rotate")) or 0) % 360
        w, h = x1 - x0, y1 - y0
        if rotate == 90:
            self.matrix, self.size = mul((1, 0, 0, 1, -x0, -y0), (0, 1, 1, 0, 0, 0)), (h, w)
        elif rotate == 180:
            self.matrix, self.size = mul((1, 0, 0, 1, -x0, -y0), (-1, 0, 0, 1, w, 0)), (w, h)
        elif rotate == 270:
            self.matrix, self.size = mul((1, 0, 0, 1, -x0, -y0), (0, -1, -1, 0, h, w)), (h, w)
        else:
            self.matrix, self.size = mul((1, 0, 0, 1, -x0, -y0), (1, 0, 0, -1, 0, h)), (w, h)
        width, height = self.size
        self.scale = min(SLIDE_W / width, SLIDE_H / height)
        self.ox = (SLIDE_W - width * self.scale) / 2
        self.oy = (SLIDE_H - height * self.scale) / 2
        self.page_box = (0, 0, width, height)
        self._render = None

    def slide(self, x, y):
        return self.ox + x * self.scale, self.oy + y * self.scale

    def page_picture(self):
        if self._render is None and self.render_page is not None:
            self._render = self.render_page(self.number, self.size, ART_SCALE * self.scale)
        return self._render

    def cropped(self, box):
        picture = self.page_picture()
        if picture is None or picture.isNull():
            return None
        factor = picture.width() / max(1.0, self.size[0])
        rect = QRectF(box[0] * factor, box[1] * factor, (box[2] - box[0]) * factor, (box[3] - box[1]) * factor).toAlignedRect()
        return picture.copy(rect)

    def build(self):
        interpreter = Interpreter(self.doc, self.matrix, self.page_box)
        resources = self.doc.get(self.extras.get("Resources"))
        resources = resources if isinstance(resources, dict) else {}
        content = self.doc.data_of(self.page.get("Contents"))
        interpreter.run(content, resources, State(self.matrix))
        self.interpreter = interpreter
        items, background = [], QColor("white")
        width, height = self.size
        page_area = width * height
        shapes, art = [], []
        for record in interpreter.paths:
            box = record["box"]
            if record["clip"] is not None:
                box = _intersect(box, record["clip"])
            x0, y0, x1, y1 = box
            if x1 - x0 <= .1 and y1 - y0 <= .1:
                continue
            if x1 < 0 or y1 < 0 or x0 > width or y0 > height:
                continue
            record["shown"] = box
            kind = rect_shape(record) if record["fill"] is not None or record["stroke"] is not None else None
            covers = (x1 - x0) * (y1 - y0) >= page_area * .9
            if covers and kind and record["fill"] is not None and not shapes and not art:
                # A sheet behind everything: it is the slide's colour.
                background = _qcolor(record["fill"])
                continue
            if (kind and record["fill"] is None and shapes and shapes[-1][0]["fill"] is not None
                    and shapes[-1][0]["stroke"] is None and shapes[-1][1][0] == kind[0]
                    and all(abs(a - b) < 1 for a, b in zip(shapes[-1][0]["box"], record["box"]))):
                # The border drawn right after the fill of the same box: one shape with an outline.
                shapes[-1][0]["stroke"], shapes[-1][0]["width"] = record["stroke"], record["width"]
                continue
            if kind and (x1 - x0) * self.scale >= 3 and (y1 - y0) * self.scale >= 3 and len(shapes) < MAX_SHAPES:
                shapes.append((record, kind))
            else:
                art.append(record)
        layers = []
        for record, (kind, radius) in shapes:
            layers.append((record["order"], self.shape_item(record, kind, radius)))
        for cluster in self.clusters(art):
            item = self.art_item(cluster)
            if item:
                layers.append((min(r["order"] for r in cluster), item))
        for image in interpreter.images:
            item = self.image_item(image)
            if item:
                layers.append((image["order"], item))
        layers.sort(key=lambda pair: pair[0])
        items = [item for _, item in layers]
        portrait = abs(width / height - SLIDE_W / SLIDE_H) > .03
        slide_background = background
        if portrait:
            # A book page in a wide slide: the page stays a sheet in the middle.
            x, y = self.slide(0, 0)
            sheet = {"type": "shape", "shape": "rectangle", "x": x, "y": y, "w": width * self.scale,
                     "h": height * self.scale, "color": QColor(background), "opacity": 100, "font": 36,
                     "locked": True, "pdf_sheet": True}
            items.insert(0, sheet)
            slide_background = QColor("#e9eaee") if background.lightness() > 128 else QColor("#1d1f23")
        # Turned text (a sideways label) cannot be a text box: it comes in as a picture of itself.
        turned = [g for g in interpreter.glyphs if abs(((g["angle"] + 180) % 360) - 180) >= 2 and g["alpha"] > .05]
        if turned:
            records = [{"shown": (min(g["x0"], g["x1"]), min(g["top"], g["bottom"], g["base"]) - g["size"],
                                  max(g["x0"], g["x1"]) + g["size"], max(g["top"], g["bottom"], g["base"]) + g["size"]),
                        "width": 0.0, "order": g["order"]} for g in turned]
            for cluster in self.clusters(records):
                box = (min(r["shown"][0] for r in cluster), min(r["shown"][1] for r in cluster),
                       max(r["shown"][2] for r in cluster), max(r["shown"][3] for r in cluster))
                picture = self.cropped(box)
                if picture is not None and not picture.isNull():
                    items.append(self.picture_item(picture, box, "image"))
        glyphs = [g for g in interpreter.glyphs if abs(((g["angle"] + 180) % 360) - 180) < 2]
        formulas, taken = self.formula_boxes(glyphs)
        for box in formulas:
            picture = self.cropped(box)
            if picture is not None and not picture.isNull():
                items.append(self.picture_item(picture, box, "image"))
        items += self.text_items([g for g in interpreter.glyphs if id(g) not in taken])
        return {"background": slide_background, "items": items}

    def formula_boxes(self, glyphs):
        """Equations come in as pictures of themselves: starting from the signs set in an
        equation font (ρ, =, ∫…), each takes the writing it touches on its line — the letters,
        sub- and superscripts around it — so the whole formula keeps its exact look."""
        seeds = [g for g in glyphs if g.get("math") and g["alpha"] > .05]
        if not seeds:
            return [], set()

        def box_of(g):
            return [min(g["x0"], g["x1"]), min(g["top"], g["bottom"], g["base"]),
                    max(g["x0"], g["x1"]), max(g["top"], g["bottom"], g["base"])]
        clusters = [[box_of(g), {id(g)}, g["size"]] for g in seeds]
        others = [g for g in glyphs if not g.get("math") and not g["space"] and g["alpha"] > .05]
        changed = True
        while changed:
            changed = False
            for g in others:
                key = id(g)
                gx0, gy0, gx1, gy1 = box_of(g)
                for cluster in clusters:
                    if key in cluster[1]:
                        continue
                    box, size = cluster[0], max(cluster[2], g["size"])
                    if (gx0 <= box[2] + size * .6 and gx1 >= box[0] - size * .6
                            and gy0 <= box[3] + size * .05 and gy1 >= box[1] - size * .05):
                        cluster[1].add(key)
                        box[:] = [min(box[0], gx0), min(box[1], gy0), max(box[2], gx1), max(box[3], gy1)]
                        changed = True
                        break
            # Clusters that now overlap become one.
            merged = []
            for cluster in clusters:
                for other in merged:
                    a, b = cluster[0], other[0]
                    if a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]:
                        other[0] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                        other[1] |= cluster[1]
                        other[2] = max(other[2], cluster[2])
                        changed = True
                        break
                else:
                    merged.append(cluster)
            clusters = merged
        boxes, taken = [], set()
        width, height = self.size
        for box, members, size in clusters:
            pad = size * .12
            boxes.append((max(0, box[0] - pad), max(0, box[1] - pad), min(width, box[2] + pad), min(height, box[3] + pad)))
            taken |= members
        return boxes, taken

    # ---- layers
    def shape_item(self, record, kind, radius):
        x0, y0, x1, y1 = record["shown"]
        x, y = self.slide(x0, y0)
        item = {"type": "shape", "shape": kind, "x": x, "y": y, "w": max(1.0, (x1 - x0) * self.scale),
                "h": max(1.0, (y1 - y0) * self.scale), "font": 36, "opacity": 100}
        fill, stroke = record["fill"], record["stroke"]
        if fill is not None:
            item["color"] = _qcolor(fill)
            item["opacity"] = round(100 * fill[3])
            if stroke is not None:
                item["outline_width"] = round(record["width"] * self.scale, 2)
                item["outline_color"] = _qcolor(stroke).name()
        else:
            item["color"] = _qcolor(stroke)
            item["opacity"] = round(100 * stroke[3])
            item["effect"] = {"kind": "hollow", "thickness": round(max(.5, record["width"] * self.scale), 2)}
        if radius:
            item["radius"] = round(radius, 4)
        return item

    def clusters(self, records):
        """Drawings close together become one picture layer (an icon is many little paths)."""
        boxes = []
        for record in records:
            x0, y0, x1, y1 = record["shown"]
            pad = record["width"] / 2 + 1.5
            boxes.append([x0 - pad, y0 - pad, x1 + pad, y1 + pad])
        parent = list(range(len(records)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        order = sorted(range(len(records)), key=lambda i: boxes[i][0])
        for position, i in enumerate(order):
            for j in order[position + 1:]:
                if boxes[j][0] > boxes[i][2]:
                    break
                if boxes[j][1] <= boxes[i][3] and boxes[i][1] <= boxes[j][3]:
                    parent[find(i)] = find(j)
        groups = {}
        for index in range(len(records)):
            groups.setdefault(find(index), []).append(records[index])
        return list(groups.values())

    def art_item(self, cluster):
        box = None
        for record in cluster:
            x0, y0, x1, y1 = record["shown"]
            pad = record["width"] / 2 + 1
            part = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
            box = part if box is None else (min(box[0], part[0]), min(box[1], part[1]), max(box[2], part[2]), max(box[3], part[3]))
        x0, y0, x1, y1 = box
        factor = self.scale * ART_SCALE
        width, height = max(1, math.ceil((x1 - x0) * factor)), max(1, math.ceil((y1 - y0) * factor))
        if width * height > 25_000_000:
            return None
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(factor, factor)
        painter.translate(-x0, -y0)
        caps = [Qt.PenCapStyle.FlatCap, Qt.PenCapStyle.RoundCap, Qt.PenCapStyle.SquareCap]
        joins = [Qt.PenJoinStyle.MiterJoin, Qt.PenJoinStyle.RoundJoin, Qt.PenJoinStyle.BevelJoin]
        for record in sorted(cluster, key=lambda r: r["order"]):
            painter.save()
            if record["clip"] is not None:
                cx0, cy0, cx1, cy1 = record["clip"]
                painter.setClipRect(QRectF(cx0, cy0, cx1 - cx0, cy1 - cy0))
            path = _qpath(record["subpaths"])
            path.setFillRule(Qt.FillRule.OddEvenFill if record["evenodd"] else Qt.FillRule.WindingFill)
            if record["fill"] is not None:
                color = _qcolor(record["fill"])
                color.setAlphaF(_clamp(record["fill"][3]))
                painter.fillPath(path, QBrush(color))
            if record["stroke"] is not None:
                color = _qcolor(record["stroke"])
                color.setAlphaF(_clamp(record["stroke"][3]))
                pen = QPen(color, max(1 / factor, record["width"]), Qt.PenStyle.SolidLine,
                           caps[record["cap"] % 3], joins[record["join"] % 3])
                painter.strokePath(path, pen)
            painter.restore()
        painter.end()
        return self.picture_item(image, box, "drawing")

    def image_item(self, image):
        box = image["box"]
        if image["clip"] is not None:
            shown = _intersect(box, image["clip"])
        else:
            shown = box
        x0, y0, x1, y1 = shown
        if x1 - x0 < .5 or y1 - y0 < .5:
            return None
        picture = None
        if image["stream"] is not None:
            try:
                interpreter = self.interpreter
                picture = decode_image(self.doc, image["stream"], image["fill"],
                                       describe=lambda space: interpreter.describe_space(space))
            except Exception:
                picture = None
        if picture is not None and not picture.isNull():
            # Images are drawn into the unit square of their matrix: flip it upright and place it.
            matrix = image["matrix"]
            transform = QTransform(matrix[0], matrix[1], matrix[2], matrix[3], matrix[4], matrix[5])
            unit = QTransform().translate(0, 1).scale(1.0 / picture.width(), -1.0 / picture.height())
            full = unit * transform
            factor = self.scale * ART_SCALE
            limit = max(picture.width(), picture.height())
            width = max(1, min(math.ceil((x1 - x0) * factor), max(limit, 1)))
            height = max(1, math.ceil(width * (y1 - y0) / max(.01, x1 - x0)))
            canvas = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.scale(width / (x1 - x0), height / (y1 - y0))
            painter.translate(-x0, -y0)
            painter.setTransform(full, True)
            painter.drawImage(0, 0, picture)
            painter.end()
            picture = canvas
        else:
            picture = self.cropped(shown)
        if picture is None or picture.isNull():
            return None
        item = self.picture_item(picture, shown, "image")
        if item and image["alpha"] < 1:
            item["opacity"] = round(100 * image["alpha"])
        return item

    def picture_item(self, image, box, kind):
        x0, y0, x1, y1 = box
        opaque = not image.hasAlphaChannel() or kind == "image" and _opaque(image)
        data = _jpeg(image) if opaque and kind == "image" else _png(image)
        x, y = self.slide(x0, y0)
        return {"type": "image", "path": "embedded-" + hashlib.sha256(data).hexdigest(),
                "poster": base64.b64encode(data).decode("ascii"), "x": x, "y": y,
                "w": max(1.0, (x1 - x0) * self.scale), "h": max(1.0, (y1 - y0) * self.scale),
                "opacity": 100, "font": 36, "color": QColor("white"), "pdf_layer": kind}

    # ---- text
    def text_items(self, glyphs):
        glyphs = [g for g in glyphs if abs(((g["angle"] + 180) % 360) - 180) < 2 and g["size"] > .5
                  and g["alpha"] > .05 and -2 < g["x0"] < self.size[0] + 2 and -2 < g["base"] < self.size[1] + 4]
        if not glyphs:
            return []
        lines = []
        for glyph in sorted(glyphs, key=lambda g: (round(g["base"] / max(1.0, g["size"] * .35)), g["x0"])):
            placed = False
            for line in reversed(lines[-6:]):
                last = line[-1]
                size = max(last["size"], glyph["size"])
                if (abs(glyph["base"] - last["base"]) < size * .32 and -size * .6 < glyph["x0"] - last["x1"] < size * 1.6
                        and .55 < glyph["size"] / last["size"] < 1.8):
                    line.append(glyph)
                    placed = True
                    break
            if not placed:
                lines.append([glyph])
        segments = []
        for line in lines:
            line.sort(key=lambda g: g["x0"])
            text, styles, previous = [], [], None
            for glyph in line:
                if previous is not None:
                    gap = glyph["x0"] - previous["x1"]
                    if gap > glyph["size"] * .18 and not previous["space"] and not glyph["space"]:
                        text.append(" ")
                        styles.append(previous)
                if glyph["space"] and text and text[-1] == " ":
                    previous = glyph
                    continue
                for char in glyph["text"]:
                    text.append(" " if char.isspace() else char)
                    styles.append(glyph)
                previous = glyph
            while text and text[-1] == " ":
                text.pop()
                styles.pop()
            while text and text[0] == " ":
                text.pop(0)
                styles.pop(0)
            if not text:
                continue
            real = [g for g in line if not g["space"]] or line
            segments.append({
                "text": text, "styles": styles, "x0": min(g["x0"] for g in real), "x1": max(g["x1"] for g in real),
                "base": statistics.median(g["base"] for g in real), "top": min(g["top"] for g in real),
                "bottom": max(g["bottom"] for g in real),
                "size": statistics.median(g["size"] for g in real),
            })
        segments.sort(key=lambda s: (s["base"], s["x0"]))
        blocks = []
        for segment in segments:
            target = None
            for block in reversed(blocks[-8:]):
                last = block[-1]
                size = max(last["size"], segment["size"])
                pitch = segment["base"] - last["base"]
                if not (.6 * size < pitch < 1.75 * size):
                    continue
                if not (.8 < segment["size"] / last["size"] < 1.25):
                    continue
                if len(block) >= 2:
                    previous_pitch = last["base"] - block[-2]["base"]
                    if abs(pitch - previous_pitch) > size * .35:
                        continue
                first = block[0]
                left = abs(segment["x0"] - min(s["x0"] for s in block)) < size * 2.2
                centred = abs((segment["x0"] + segment["x1"]) / 2 - (first["x0"] + first["x1"]) / 2) < size * 1.2
                overlap = segment["x0"] < max(s["x1"] for s in block) and segment["x1"] > min(s["x0"] for s in block)
                if (left or centred) and overlap:
                    target = block
                    break
            if target is None:
                blocks.append([segment])
            else:
                target.append(segment)
        return [self.text_item(block) for block in blocks]

    def text_item(self, block):
        text, styles = [], []
        for number, segment in enumerate(block):
            if number:
                text.append("\n")
                styles.append(None)
            text += segment["text"]
            styles += segment["styles"]
        count = {}
        for style in styles:
            if style is not None:
                key = (_qcolor(style["color"]).name(), style["bold"], style["italic"])
                count[key] = count.get(key, 0) + 1
        color, bold, italic = max(count, key=count.get)
        families = {}
        for style in styles:
            if style is not None:
                families[style["family"]] = families.get(style["family"], 0) + 1
        family = max(families, key=families.get)
        size_pt = statistics.median(s["size"] for s in block)
        font_px = max(4, round(size_pt * self.scale))
        runs = []
        for index, style in enumerate(styles):
            if style is None:
                continue
            own = {}
            name = _qcolor(style["color"]).name()
            if name != color:
                own["color"] = name
            if style["bold"] != bold:
                own["bold"] = style["bold"]
            if style["italic"] != italic:
                own["italic"] = style["italic"]
            px = style["size"] * self.scale
            if abs(px - font_px) > font_px * .12:
                own["size"] = max(1, round(px))
            if not own:
                continue
            if runs and runs[-1][1] == index and runs[-1][2] == own:
                runs[-1][1] = index + 1
            elif runs and runs[-1][1] == index - 1 and text[index - 1] in " \n" and runs[-1][2] == own:
                runs[-1][1] = index + 1
            else:
                runs.append([index, index + 1, own])
        font = QFont(family)
        font.setPixelSize(max(1, round(font_px)))
        font.setBold(bold)
        metrics = QFontMetricsF(font)
        if len(block) > 1:
            pitch = statistics.median(b["base"] - a["base"] for a, b in zip(block, block[1:])) * self.scale
        else:
            pitch = metrics.height()
        spacing = round(pitch - metrics.height(), 2)
        x0 = min(s["x0"] for s in block)
        x1 = max(s["x1"] for s in block)
        widest = max(metrics.horizontalAdvance("".join(s["text"])) for s in block)
        width = max((x1 - x0) * self.scale, widest) * 1.04 + font_px * .6
        centres = [(s["x0"] + s["x1"]) / 2 for s in block]
        lefts = [s["x0"] for s in block]
        rights = [s["x1"] for s in block]
        alignment = "left"
        if len(block) > 1:
            spread = lambda values: max(values) - min(values)
            if spread(centres) < size_pt * .6 and spread(lefts) > size_pt * 1.2:
                alignment = "center"
            elif spread(rights) < size_pt * .6 and spread(lefts) > size_pt * 1.2:
                alignment = "right"
        x, y = self.slide(x0, block[0]["base"])
        y -= metrics.ascent()
        if alignment == "center":
            x = self.slide((x0 + x1) / 2, 0)[0] - width / 2
        elif alignment == "right":
            x = self.slide(x1, 0)[0] - width + font_px * .3
        item = {"type": "text", "text": "".join(text), "x": round(x, 2), "y": round(y, 2), "w": round(width, 2),
                "h": round(max(metrics.height(), pitch * len(block)) + 2, 2), "font": font_px,
                "color": QColor(color), "font_family": family, "bold": bold, "italic": italic,
                "underline": False, "alignment": alignment, "opacity": 100, "line_spacing": spacing}
        if runs:
            item["runs"] = runs
        return item


def _opaque(image):
    if not image.hasAlphaChannel():
        return True
    step = max(1, min(image.width(), image.height()) // 24)
    for y in range(0, image.height(), step):
        for x in range(0, image.width(), step):
            if image.pixelColor(x, y).alpha() < 250:
                return False
    return True


# ======================================================================================= entry point
def render_with_qt(path):
    """Draws whole pages with Qt's PDF module (pdfium), for the picture fallback."""
    try:
        from PySide6.QtPdf import QPdfDocument
    except ImportError:
        return None, 0
    document = QPdfDocument()
    if document.load(str(path)) != QPdfDocument.Error.None_:
        return None, 0

    def render(number, size, factor):
        from PySide6.QtCore import QSize
        width, height = max(1, round(size[0] * factor)), max(1, round(size[1] * factor))
        image = document.render(number, QSize(width, height))
        return image

    return (document, render), document.pageCount()


def page_picture_slide(render, number, size=None, document=None):
    """The whole page as one picture: used when a page cannot be taken apart."""
    if size is None and document is not None:
        point = document.pagePointSize(number)
        size = (point.width(), point.height())
    size = size or (612, 792)
    scale = min(SLIDE_W / size[0], SLIDE_H / size[1])
    image = render(number, size, scale * ART_SCALE)
    if image is None or image.isNull():
        return None
    data = _page_file(image.convertToFormat(QImage.Format.Format_RGB32))
    w, h = size[0] * scale, size[1] * scale
    item = {"type": "image", "path": "embedded-" + hashlib.sha256(data).hexdigest(),
            "poster": base64.b64encode(data).decode("ascii"), "x": (SLIDE_W - w) / 2, "y": (SLIDE_H - h) / 2,
            "w": w, "h": h, "opacity": 100, "font": 36, "color": QColor("white"), "pdf_layer": "page"}
    portrait = abs(size[0] / size[1] - SLIDE_W / SLIDE_H) > .03
    return {"background": QColor("#e9eaee") if portrait else QColor("white"), "items": [item]}


def split_page_slide(render, number, document):
    """A picture-only page as layers: its colour as the background, flat boxes as shapes and
    whatever sits on them as movable picture pieces. None when nothing could be told apart."""
    import shine_split
    from PIL import Image
    point = document.pagePointSize(number)
    size = (point.width(), point.height()) if point.width() > 0 else (612, 792)
    scale = min(SLIDE_W / size[0], SLIDE_H / size[1])
    image = render(number, size, scale * ART_SCALE)
    if image is None or image.isNull():
        return None
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    width, height, line = image.width(), image.height(), image.bytesPerLine()
    picture = Image.frombuffer("RGB", (width, height), bytes(image.constBits()), "raw", "RGB", line, 1).copy()
    w, h = size[0] * scale, size[1] * scale
    place = ((SLIDE_W - w) / 2, (SLIDE_H - h) / 2, w, h)
    background, items = shine_split.split_picture(picture, place)
    if not items:
        return None
    portrait = abs(size[0] / size[1] - SLIDE_W / SLIDE_H) > .03
    if portrait:
        sheet = {"type": "shape", "shape": "rectangle", "x": place[0], "y": place[1], "w": w, "h": h,
                 "color": QColor(background), "opacity": 100, "font": 36, "locked": True, "pdf_sheet": True}
        items.insert(0, sheet)
        background = QColor("#e9eaee") if background.lightness() > 128 else QColor("#1d1f23")
    return {"background": background, "items": items, "pdf_split": True}


def read_pdf(path, progress=None, pictures_only=False, limit=None):
    """Slides for each page of the PDF: (pages, notes). Notes name pages that came in as pictures.

    progress(done, total) is called after each page and may return False to stop early. limit: the most
    pages to take, from the start."""
    data = open(path, "rb").read()
    qt, qt_count = render_with_qt(path)
    render = qt[1] if qt else None
    document = qt[0] if qt else None
    notes, split = [], []
    doc, page_list, reason = None, [], ""
    if not pictures_only:
        try:
            doc = PdfDoc(data)
            page_list = doc.pages()
        except PdfEncrypted:
            reason = "encrypted"
        except (PdfError, RecursionError, ValueError, IndexError, KeyError):
            reason = "unreadable"
        if doc is not None and not page_list:
            reason = "unreadable"
    total = len(page_list) if page_list else qt_count
    if limit:
        total = min(total, limit)
    if not total:
        raise PdfError("This PDF could not be opened.")
    pages = []
    for number in range(total):
        slide = None
        if page_list and number < len(page_list):
            try:
                builder = PageBuilder(doc, page_list[number][0], page_list[number][1], render, number)
                slide = builder.build()
                if not slide["items"] and render is not None:
                    slide = None
                elif _scanned(builder) and render is not None:
                    # A scanned page with an invisible text layer: the picture is the page.
                    slide = None
            except (PdfError, RecursionError, ValueError, IndexError, KeyError, TypeError, ZeroDivisionError,
                    AttributeError, OverflowError, MemoryError):
                slide = None
        if slide is None and not pictures_only and render is not None and number < qt_count:
            # A page that is only a picture: split it by colour into boxes and see-through pieces.
            try:
                slide = split_page_slide(render, number, document)
            except Exception:
                slide = None
            if slide is not None:
                split.append(str(number + 1))
        if slide is None and render is not None and number < qt_count:
            slide = page_picture_slide(render, number, document=document)
            if slide is not None and not pictures_only:
                notes.append(str(number + 1))
        if slide is not None:
            pages.append(slide)
        if progress is not None and progress(number + 1, total) is False:
            break
    return pages, {"pictures": notes, "split": split, "reason": reason}


def _scanned(builder):
    interpreter = builder.interpreter
    width, height = builder.size
    if interpreter.glyphs or interpreter.paths:
        return False
    for image in interpreter.images:
        x0, y0, x1, y1 = image["box"]
        if (x1 - x0) * (y1 - y0) >= width * height * .8:
            return True
    return False
