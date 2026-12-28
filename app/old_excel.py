"""Workbooks in Excel's old format (.xls, Excel 97 to 2003), read without Excel.

The file is a small file system (compound file) with one stream of records: strings, cell styles, then the sheets.
Only values, number formats, colours, alignment and merged cells are taken; macros and formulas are never run.
"""
import struct

from app.table_data import (BUILT_IN, MOST_COLS, MOST_ROWS, NotATable, assemble, mistake, shown, truth)

PALETTE = ("000000 FFFFFF FF0000 00FF00 0000FF FFFF00 FF00FF 00FFFF 800000 008000 000080 808000 800080 008080 C0C0C0 808080 "
           "9999FF 993366 FFFFCC CCFFFF 660066 FF8080 0066CC CCCCFF 000080 FF00FF FFFF00 00FFFF 800080 800000 008080 0000FF "
           "00CCFF CCFFFF CCFFCC FFFF99 99CCFF FF99CC CC99FF FFCC99 3366FF 33CCCC 99CC00 FFCC00 FF9900 FF6600 666699 969696 "
           "003366 339966 003300 333300 993300 993366 333399 333333").split()
ERRORS = {0: "#NULL!", 7: "#DIV/0!", 15: "#VALUE!", 23: "#REF!", 29: "#NAME?", 36: "#NUM!", 42: "#N/A"}
END = 0xFFFFFFFA                    # sector numbers from here on are marks, not sectors


def _stream(raw):
    """The Workbook stream of a compound file."""
    if raw[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise NotATable("broken")
    size, small = 1 << struct.unpack_from("<H", raw, 30)[0], 1 << struct.unpack_from("<H", raw, 32)[0]
    if size not in (512, 4096) or small != 64:
        raise NotATable("broken")
    root, cutoff, small_fat, more = (struct.unpack_from("<I", raw, at)[0] for at in (48, 56, 60, 68))
    sector = lambda n: raw[(n + 1) * size:(n + 2) * size]
    listed, seen = list(struct.unpack_from("<109I", raw, 76)), set()
    while more < END and more not in seen:
        seen.add(more)
        page = struct.unpack(f"<{size // 4}I", sector(more))
        listed += page[:-1]
        more = page[-1]
    fat = []
    for n in listed:
        if n < END:
            fat += struct.unpack(f"<{size // 4}I", sector(n))

    def chain(start, table, piece):
        parts, met = [], set()
        while start < END and start not in met and start < len(table):
            met.add(start)
            parts.append(piece(start))
            start = table[start]
        return b"".join(parts)

    folder = chain(root, fat, sector)
    entries = {}
    for at in range(0, len(folder) - 127, 128):
        length, kind = struct.unpack_from("<HB", folder, at + 64)
        name = folder[at:at + max(0, min(64, length) - 2)].decode("utf-16-le", "replace").lower()
        entries.setdefault((kind, name), struct.unpack_from("<II", folder, at + 116))
    found = entries.get((2, "workbook"))
    if found is None:
        raise NotATable("broken")
    start, length = found
    if length >= cutoff:
        return chain(start, fat, sector)[:length]
    pool = next((chain(first, fat, sector) for (kind, _name), (first, _size) in entries.items() if kind == 5), b"")
    table = chain(small_fat, fat, sector)
    table = struct.unpack(f"<{len(table) // 4}I", table)
    return chain(start, table, lambda n: pool[n * 64:n * 64 + 64])[:length]


def _records(data, at=0):
    while at + 4 <= len(data):
        kind, length = struct.unpack_from("<HH", data, at)
        yield kind, data[at + 4:at + 4 + length]
        at += 4 + length


class _Parts:
    """The shared strings run over several records; letters may change width where one record ends."""
    def __init__(self, parts):
        self.parts, self.n, self.at = parts, 0, 0

    def take(self, count):
        made = b""
        while count:
            left = self.parts[self.n][self.at:self.at + count]
            made += left
            self.at += len(left)
            count -= len(left)
            if count:
                self.n, self.at = self.n + 1, 0
        return made

    def string(self):
        count, flags = struct.unpack("<HB", self.take(3))
        runs = struct.unpack("<H", self.take(2))[0] if flags & 8 else 0
        extra = struct.unpack("<I", self.take(4))[0] if flags & 4 else 0
        words = []
        while count:
            wide = 1 + (flags & 1)
            fits = min(count, (len(self.parts[self.n]) - self.at) // wide)
            words.append(self.take(fits * wide).decode("utf-16-le" if wide == 2 else "latin-1", "replace"))
            count -= fits
            if count:
                self.n, self.at = self.n + 1, 0
                flags = self.take(1)[0]
        self.take(runs * 4 + extra)
        return "".join(words)


def _rk(raw):
    value = struct.unpack("<i", struct.pack("<I", raw))[0] >> 2 if raw & 2 else struct.unpack("<d", struct.pack("<Q", (raw & 0xFFFFFFFC) << 32))[0]
    return value / 100 if raw & 1 else float(value)


def _look(xf, fonts, codes, colors):
    font, code = struct.unpack_from("<HH", xf)
    pattern = struct.unpack_from("<I", xf, 14)[0] >> 26
    fill = colors.get(struct.unpack_from("<H", xf, 18)[0] & 127) if pattern else None
    ink = fonts[font - (font > 4)] if font - (font > 4) < len(fonts) else 0x7FFF
    return codes.get(code, "General"), fill, colors.get(ink), {2: "center", 3: "right", 1: "left", 6: "center"}.get(xf[6] & 7)


def _sheet(data, at, name, strings, looks, early):
    found, fills, inks, sides, merges, hidden_rows, hidden_cols = {}, {}, {}, {}, [], set(), set()
    waiting, depth = None, 0

    def put(row, col, style, words=None, side=None):
        if row >= MOST_ROWS or col >= MOST_COLS:
            return
        _code, fill, ink, own = looks[style] if style < len(looks) else ("General", None, None, None)
        for mine, value in ((found, words), (fills, fill), (inks, ink), (sides, own or side)):
            if value:
                mine[row, col] = value

    def number(row, col, style, value):
        put(row, col, style, shown(value, looks[style][0] if style < len(looks) else "General", early), "right")

    for kind, body in _records(data, at):
        if kind == 0x809:
            depth += 1
        elif kind == 0x0A:
            depth -= 1
            if depth <= 0:
                break
        elif depth != 1:
            continue                                     # a chart inside the sheet
        elif kind in (0xFD, 0x203, 0x27E, 0x205, 0x204, 0xD6, 0x201, 0x06):
            row, col, style = struct.unpack_from("<HHH", body)
            if kind == 0xFD:
                n = struct.unpack_from("<I", body, 6)[0]
                put(row, col, style, strings[n] if n < len(strings) else "")
            elif kind == 0x203:
                number(row, col, style, struct.unpack_from("<d", body, 6)[0])
            elif kind == 0x27E:
                number(row, col, style, _rk(struct.unpack_from("<I", body, 6)[0]))
            elif kind == 0x205:
                put(row, col, style, mistake(ERRORS.get(body[6], "#N/A")) if body[7] else truth(body[6]), "center")
            elif kind in (0x204, 0xD6):
                put(row, col, style, _Parts([body[6:]]).string())
            elif kind == 0x201:
                put(row, col, style)
            elif body[12:14] != b"\xff\xff":
                number(row, col, style, struct.unpack_from("<d", body, 6)[0])
            elif body[6] == 0:
                waiting = row, col, style
            elif body[6] in (1, 2):
                put(row, col, style, truth(body[8]) if body[6] == 1 else mistake(ERRORS.get(body[8], "#N/A")), "center")
        elif kind == 0x207 and waiting:
            put(*waiting, _Parts([body]).string())
            waiting = None
        elif kind == 0xBD:
            row, col = struct.unpack_from("<HH", body)
            for n in range((len(body) - 6) // 6):
                style, value = struct.unpack_from("<HI", body, 4 + n * 6)
                number(row, col + n, style, _rk(value))
        elif kind == 0xBE:
            row, col = struct.unpack_from("<HH", body)
            for n in range((len(body) - 6) // 2):
                put(row, col + n, struct.unpack_from("<H", body, 4 + n * 2)[0])
        elif kind == 0xE5:
            for n in range(struct.unpack_from("<H", body)[0]):
                r1, r2, c1, c2 = struct.unpack_from("<HHHH", body, 2 + n * 8)
                merges.append((r1, c1, r2, c2))
        elif kind == 0x7D:
            first, last, _wide, _style, options = struct.unpack_from("<HHHHH", body)
            if options & 1:
                hidden_cols |= set(range(first, min(last, MOST_COLS) + 1))
        elif kind == 0x208 and struct.unpack_from("<I", body, 12)[0] & 0x20:
            hidden_rows.add(struct.unpack_from("<H", body)[0])
    return assemble(name, found, fills, inks, sides, merges, hidden_rows, hidden_cols)


def read_xls(path):
    with open(path, "rb") as stream:
        raw = stream.read(80 * 1024 * 1024)
    try:
        data = _stream(raw)
        version = struct.unpack_from("<H", data, 4)[0]
        if version != 0x600:
            raise NotATable("old")
        fonts, styles, codes, places, shared, exact, early, last = [], [], dict(BUILT_IN), [], [], [], False, 0
        colors = {8 + n: "#" + value.lower() for n, value in enumerate(PALETTE)}
        for kind, body in _records(data):
            if kind == 0x0A:
                break
            if kind == 0x2F:
                raise NotATable("locked")
            if kind == 0x31:
                fonts.append(struct.unpack_from("<H", body, 4)[0])
            elif kind == 0xE0:
                styles.append(body)
            elif kind == 0x41E:
                codes[struct.unpack_from("<H", body)[0]] = _Parts([body[2:]]).string()
            elif kind == 0x92:
                for n in range(struct.unpack_from("<H", body)[0]):
                    colors[8 + n] = "#%02x%02x%02x" % tuple(body[2 + n * 4:5 + n * 4])
            elif kind == 0x22:
                early = body[0] == 1
            elif kind == 0x85:
                at, state, what, count, flags = struct.unpack_from("<IBBBB", body)
                name = body[8:8 + count * (1 + (flags & 1))].decode("utf-16-le" if flags & 1 else "latin-1", "replace")
                if not state & 3 and what == 0:
                    places.append((at, name))
            elif kind == 0x87D:
                exact.append(body)
            elif kind == 0xFC:
                shared = [body]
            elif kind == 0x3C and shared and last in (0xFC, 0x3C):
                shared.append(body)
            last = kind
        strings = []
        if shared:
            reader = _Parts([shared[0][8:]] + shared[1:])
            strings = [reader.string() for _ in range(struct.unpack_from("<I", shared[0], 4)[0])]
        looks = [_look(xf, fonts, codes, colors) for xf in styles]
        for body in exact:
            # The true colours of newer Excels, kept beside the 56 the old format knows.
            style, at = struct.unpack_from("<H", body, 14)[0], 20
            for _ in range(struct.unpack_from("<H", body, 18)[0]):
                what, length = struct.unpack_from("<HH", body, at)
                if what in (4, 13) and struct.unpack_from("<H", body, at + 4)[0] == 2 and style < len(looks):
                    color = "#%02x%02x%02x" % tuple(body[at + 8:at + 11])
                    code, fill, ink, side = looks[style]
                    looks[style] = (code, color if fill and what == 4 else fill, color if what == 13 else ink, side)
                at += max(4, length)
        sheets = [_sheet(data, at, name, strings, looks, early) for at, name in places]
        return [sheet for sheet in sheets if sheet]
    except (struct.error, IndexError, ValueError, OverflowError, MemoryError) as problem:
        raise NotATable("broken") from problem
