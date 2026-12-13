"""QR codes for short web addresses (byte mode, error correction M, versions 1-10).

qr_matrix(text) -> list of rows of bools (True = dark), without the quiet zone.
"""

# Version: (data codewords per block groups [(count, size), ...], EC codewords per block) at level M.
_BLOCKS = {
    1: ([(1, 16)], 10), 2: ([(1, 28)], 16), 3: ([(1, 44)], 26), 4: ([(2, 32)], 18),
    5: ([(2, 43)], 24), 6: ([(4, 27)], 16), 7: ([(4, 31)], 18), 8: ([(2, 38), (2, 39)], 22),
    9: ([(3, 36), (2, 37)], 22), 10: ([(4, 43), (1, 44)], 26),
}
_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
          7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}

# GF(256) with the QR polynomial x^8 + x^4 + x^3 + x^2 + 1.
_EXP, _LOG = [0] * 512, [0] * 256
_value = 1
for _i in range(255):
    _EXP[_i] = _value
    _LOG[_value] = _i
    _value <<= 1
    if _value & 0x100:
        _value ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _multiply(a, b):
    return 0 if a == 0 or b == 0 else _EXP[_LOG[a] + _LOG[b]]


def _ec_codewords(data, count):
    generator = [1]
    for i in range(count):
        # times (x - a^i)
        generator = [g ^ _multiply(h, _EXP[i]) for g, h in zip(generator + [0], [0] + generator)]
    remainder = list(data) + [0] * count
    for i in range(len(data)):
        factor = remainder[i]
        if factor:
            for j, g in enumerate(generator):
                remainder[i + j] ^= _multiply(g, factor)
    return remainder[len(data):]


def _capacity(version):
    groups, _ = _BLOCKS[version]
    return sum(count * size for count, size in groups)


def _codewords(text):
    data = text.encode("utf-8")
    for version in range(1, 11):
        count_bits = 8 if version < 10 else 16
        if 4 + count_bits + 8 * len(data) <= 8 * _capacity(version):
            break
    else:
        raise ValueError("Text too long for a QR code")
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in reversed(range(count_bits))]
    for byte in data:
        bits += [(byte >> i) & 1 for i in reversed(range(8))]
    total = 8 * _capacity(version)
    bits += [0] * min(4, total - len(bits))
    bits += [0] * (-len(bits) % 8)
    stream = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0
    while len(stream) < _capacity(version):
        stream.append((0xEC, 0x11)[pad % 2])
        pad += 1
    groups, ec_size = _BLOCKS[version]
    blocks, position = [], 0
    for count, size in groups:
        for _ in range(count):
            blocks.append(stream[position:position + size])
            position += size
    ecs = [_ec_codewords(block, ec_size) for block in blocks]
    result = []
    for i in range(max(len(b) for b in blocks)):
        result += [b[i] for b in blocks if i < len(b)]
    for i in range(ec_size):
        result += [e[i] for e in ecs]
    return version, result


def _bch(value, poly, length):
    shift = poly.bit_length() - 1
    remainder = value << shift
    for i in reversed(range(shift, shift + length)):
        if remainder >> i & 1:
            remainder ^= poly << (i - shift)
    return (value << shift) | remainder


_MASKS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
)


def _penalty(grid):
    size = len(grid)
    score = 0
    for lines in (grid, [list(col) for col in zip(*grid)]):
        for line in lines:
            run, last = 0, None
            for cell in line:
                if cell == last:
                    run += 1
                else:
                    if run >= 5:
                        score += run - 2
                    run, last = 1, cell
            if run >= 5:
                score += run - 2
            text = "".join("1" if c else "0" for c in line)
            score += 40 * (text.count("10111010000") + text.count("00001011101"))
    for r in range(size - 1):
        for c in range(size - 1):
            if grid[r][c] == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3
    dark = sum(map(sum, grid))
    score += 10 * (abs(dark * 20 - size * size * 10) // (size * size))
    return score


def qr_matrix(text):
    version, codewords = _codewords(text)
    size = 17 + 4 * version
    grid = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(r, c, dark):
        grid[r][c] = dark
        fixed[r][c] = True

    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= top + r < size and 0 <= left + c < size:
                    ring = max(abs(r - 3), abs(c - 3))
                    put(top + r, left + c, ring != 2 and ring != 4)
    for i in range(8, size - 8):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    centres = _ALIGN[version]
    last = len(centres) - 1
    for i, r in enumerate(centres):
        for j, c in enumerate(centres):
            if (i, j) in ((0, 0), (0, last), (last, 0)):
                continue                    # under a finder pattern
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    put(r + dr, c + dc, max(abs(dr), abs(dc)) != 1)
    # Reserve the format and version areas (written after the mask is chosen).
    for i in range(9):
        fixed[8][i] = fixed[i][8] = True
    for i in range(8):
        fixed[8][size - 1 - i] = fixed[size - 1 - i][8] = True
    put(size - 8, 8, True)                  # the dark module
    if version >= 7:
        for i in range(18):
            fixed[size - 11 + i % 3][i // 3] = fixed[i // 3][size - 11 + i % 3] = True

    bits = [(byte >> (7 - i)) & 1 for byte in codewords for i in range(8)]
    index = 0
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vertical in range(size):
            for j in range(2):
                c = right - j
                upward = ((right + 1) & 2) == 0
                r = size - 1 - vertical if upward else vertical
                if not fixed[r][c]:
                    grid[r][c] = index < len(bits) and bits[index] == 1
                    index += 1
        right -= 2

    def with_mask(mask):
        out = [row[:] for row in grid]
        test = _MASKS[mask]
        for r in range(size):
            for c in range(size):
                if not fixed[r][c] and test(r, c):
                    out[r][c] = not out[r][c]
        format_bits = _bch((0b00 << 3) | mask, 0x537, 5) ^ 0x5412       # level M is 00
        bit = lambda i: (format_bits >> i) & 1 == 1
        for i in range(6):
            out[i][8] = bit(i)
        out[7][8] = bit(6)
        out[8][8] = bit(7)
        out[8][7] = bit(8)
        for i in range(9, 15):
            out[8][14 - i] = bit(i)
        for i in range(8):
            out[8][size - 1 - i] = bit(i)
        for i in range(8, 15):
            out[size - 15 + i][8] = bit(i)
        out[size - 8][8] = True
        if version >= 7:
            version_bits = _bch(version, 0x1F25, 6)
            for i in range(18):
                dark = (version_bits >> i) & 1 == 1
                a, b = size - 11 + i % 3, i // 3
                out[b][a] = dark
                out[a][b] = dark
        return out

    return min((with_mask(m) for m in range(8)), key=_penalty)


def paint_qr(painter, rect, text, dark="#000000", light="#ffffff"):
    """Draws a QR code (with its quiet zone) as large as fits in `rect`, centred."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor
    matrix = qr_matrix(text)
    cells = len(matrix) + 8
    side = min(rect.width(), rect.height())
    unit = side / cells
    left = rect.x() + (rect.width() - side) / 2
    top = rect.y() + (rect.height() - side) / 2
    painter.fillRect(QRectF(left, top, side, side), QColor(light))
    ink = QColor(dark)
    for r, row in enumerate(matrix):
        for c, on in enumerate(row):
            if on:
                # A hair larger than the cell so neighbouring squares never show a seam.
                painter.fillRect(QRectF(left + (c + 4) * unit, top + (r + 4) * unit, unit + .05, unit + .05), ink)
