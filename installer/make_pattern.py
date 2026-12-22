"""Write assets/pattern.png, the faint line pattern behind empty pages, the loading page and the phone remote.

    python installer/make_pattern.py

Things every country knows from presenting, drawn here as lines on a 100 unit box and packed into a tile
whose edges meet. White lines on nothing: whoever shows the tile gives it its colour (app/widgets/backdrop.py)."""
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (QGuiApplication, QImage, QPainter, QPainterPath, QPen, QTransform, QVector2D,  # noqa: E402
                           qGray)

from app.brand import mark_pieces  # noqa: E402

TILE, PIXELS = 900, 1008      # the tile's own units, and the picture's size: shown at 504, sharp up to 200 %


class Ink(QPainterPath):
    def ln(s, *pts, close=False):
        s.moveTo(*pts[0]); [s.lineTo(*q) for q in pts[1:]]
        if close: s.closeSubpath()
        return s
    def soft(s, *pts, r=6):                       # closed, rounded corners
        n = len(pts)
        for i in range(n):
            a, b, c = (QVector2D(*pts[(i + k) % n]) for k in (-1, 0, 1))
            u, v = (a - b), (c - b); k = min(r, u.length() / 2, v.length() / 2)
            p, q = (b + u.normalized() * k).toPointF(), (b + v.normalized() * k).toPointF()
            s.moveTo(p) if i == 0 else s.lineTo(p)
            s.quadTo(b.toPointF(), q)
        s.closeSubpath(); return s
    def box(s, x, y, w, h, r=6): s.addRoundedRect(QRectF(x, y, w, h), r, r); return s
    def dot(s, x, y, r, ry=None): s.addEllipse(QPointF(x, y), r, ry or r); return s
    def arc(s, x, y, r, a, sweep, ry=None):
        b = QRectF(x - r, y - (ry or r), 2 * r, 2 * (ry or r)); s.arcMoveTo(b, a); s.arcTo(b, a, sweep); return s
    def cur(s, start, *c):
        s.moveTo(*start)
        for k in range(0, len(c), 3): s.cubicTo(*c[k], *c[k + 1], *c[k + 2])
        return s

def pencil(): return Ink().soft((36, 4), (64, 4), (64, 70), (50, 97), (36, 70), r=5).ln((36, 20), (64, 20)).ln((36, 70), (43, 65), (50, 70), (57, 65), (64, 70)).ln((50, 20), (50, 62)).ln((45, 87), (55, 87))
def screen(): return Ink().box(5, 8, 90, 7, 3.5).ln((11, 15), (11, 66), (89, 66), (89, 15)).ln((50, 66), (50, 78)).ln((50, 76), (33, 95)).ln((50, 76), (67, 95)).ln((26, 54), (26, 42)).ln((40, 54), (40, 34)).ln((54, 54), (54, 38)).ln((68, 54), (68, 26))
def slides(): return Ink().box(5, 30, 72, 50, 7).ln((20, 30), (20, 25)).cur((20, 25), (20, 20), (22, 18), (27, 18)).ln((27, 18), (88, 18)).cur((88, 18), (93, 18), (95, 20), (95, 25)).ln((95, 25), (95, 60)).cur((95, 60), (95, 65), (93, 68), (88, 68)).ln((88, 68), (77, 68)).ln((16, 44), (40, 44)).ln((16, 55), (34, 55)).ln((16, 66), (38, 66)).dot(58, 55, 11)
def bulb(): return Ink().cur((38, 68), (38, 58), (22, 54), (22, 34), (22, 17), (35, 6), (50, 6), (65, 6), (78, 17), (78, 34), (78, 54), (62, 58), (62, 68)).ln((38, 68), (62, 68)).box(38, 68, 24, 15, 4).ln((44, 91), (56, 91)).ln((50, 68), (50, 46)).ln((41, 38), (50, 46), (59, 38))
def ruler():
    i = Ink().box(4, 34, 92, 30, 5)
    for k in range(8): i.ln((14 + k * 10.3, 34), (14 + k * 10.3, 48 if k % 2 == 0 else 42))
    return i
def play(): return Ink().dot(50, 50, 42).soft((40, 32), (70, 50), (40, 68), r=5)
def mic(): return Ink().box(35, 5, 30, 52, 15).arc(50, 42, 26, 180, 180).ln((24, 42), (24, 36)).ln((76, 42), (76, 36)).ln((50, 68), (50, 88)).ln((34, 92), (66, 92)).ln((35, 24), (47, 24)).ln((35, 34), (47, 34))
def timer(): return Ink().dot(50, 56, 36).box(42, 6, 16, 9, 3).ln((50, 15), (50, 20)).ln((77, 24), (83, 30)).ln((50, 56), (50, 36)).ln((50, 56), (63, 63)).ln((50, 86), (50, 82)).ln((20, 56), (24, 56)).ln((80, 56), (76, 56))
def laptop(): return Ink().box(18, 16, 64, 48, 6).soft((8, 70), (92, 70), (97, 82), (3, 82), r=4).ln((42, 70), (45, 75), (55, 75), (58, 70)).ln((30, 50), (42, 38), (52, 46), (68, 28)).ln((59, 28), (68, 28), (68, 37))
def phone(): return Ink().box(28, 4, 44, 92, 9).ln((44, 12), (56, 12)).soft((42, 30), (62, 41), (42, 52), r=4).box(37, 64, 11, 11, 3).box(53, 64, 11, 11, 3).ln((45, 87), (55, 87))
def talk(): return Ink().soft((6, 14), (94, 14), (94, 70), (46, 70), (26, 90), (26, 70), (6, 70), r=11).ln((24, 33), (76, 33)).ln((24, 50), (58, 50))
def cap(): return Ink().soft((50, 18), (97, 40), (50, 62), (3, 40), r=3).cur((24, 51), (24, 51), (24, 70), (24, 70), (36, 82), (64, 82), (76, 70), (76, 70), (76, 51), (76, 51)).ln((50, 40), (88, 50), (88, 72)).dot(88, 77, 5)
def book(): return Ink().cur((50, 26), (40, 16), (22, 14), (6, 18)).ln((6, 18), (6, 78)).cur((6, 78), (22, 74), (40, 76), (50, 86), (60, 76), (78, 74), (94, 78)).ln((94, 78), (94, 18)).cur((94, 18), (78, 14), (60, 16), (50, 26)).ln((50, 26), (50, 86)).cur((16, 34), (26, 32), (34, 34), (40, 38)).cur((16, 50), (26, 48), (34, 50), (40, 54)).cur((60, 38), (66, 34), (74, 32), (84, 34)).cur((60, 54), (66, 50), (74, 48), (84, 50))
def picture(): return Ink().box(6, 14, 88, 70, 8).dot(30, 34, 8).ln((6, 72), (34, 50), (52, 66), (70, 42), (94, 64))
def pie(): return Ink().ln((46, 54), (46, 16)).arc(46, 54, 38, 90, -(360 - 80)).ln((46, 54), (46 + 38 * math.cos(math.radians(170)), 54 - 38 * math.sin(math.radians(170)))).ln((46, 54), (72, 82)).arc(40, 46, 38, 96, 68).ln((40, 46), (36, 8.2)).ln((40, 46), (3.5, 35.5))
def lens(): return Ink().dot(42, 42, 32).arc(42, 42, 21, 110, 60).soft((65, 72), (72, 65), (95, 88), (88, 95), r=4).ln((65, 65), (69, 69))
def flask(): return Ink().ln((36, 8), (64, 8)).ln((41, 8), (41, 36)).cur((41, 36), (41, 36), (14, 78), (14, 78), (9, 88), (13, 94), (22, 94)).ln((22, 94), (78, 94)).cur((78, 94), (87, 94), (91, 88), (86, 78), (86, 78), (59, 36), (59, 36)).ln((59, 36), (59, 8)).cur((25, 62), (36, 56), (46, 68), (56, 62), (64, 57), (70, 58), (75, 61)).dot(42, 79, 5).dot(62, 76, 3.5)
def notes(): return Ink().ln((34, 78), (34, 18), (84, 8), (84, 68)).ln((34, 34), (84, 24)).dot(23, 79, 11, 9).dot(73, 69, 11, 9)
def plane(): return Ink().soft((4, 46), (96, 6), (70, 90), (44, 64), r=4).ln((96, 6), (44, 64), (40, 92), (56, 76))
def projector(): return Ink().box(4, 40, 92, 42, 9).dot(66, 61, 15).dot(66, 61, 7).ln((16, 54), (36, 54)).ln((16, 62), (36, 62)).ln((16, 70), (28, 70)).ln((20, 82), (20, 90)).ln((80, 82), (80, 90)).ln((66, 30), (66, 16)).ln((50, 32), (43, 20)).ln((82, 32), (89, 20))
def board(): return Ink().box(22, 14, 56, 80, 7).box(36, 6, 28, 15, 5).ln((32, 40), (37, 45), (45, 35)).ln((53, 41), (68, 41)).ln((32, 62), (37, 67), (45, 57)).ln((53, 63), (68, 63)).ln((34, 80), (42, 80)).ln((53, 80), (68, 80))
def globe(): return Ink().dot(50, 42, 34).dot(50, 42, 14, 34).ln((16, 42), (84, 42)).arc(50, 42, 44, 130, 190).ln((47, 86), (47, 94)).ln((30, 95), (66, 95))
def palette(): return Ink().cur((50, 10), (24, 10), (6, 28), (6, 50), (6, 74), (26, 90), (46, 90), (58, 90), (58, 80), (54, 74), (48, 64), (56, 58), (66, 60), (84, 63), (94, 56), (94, 44), (94, 24), (74, 10), (50, 10)).dot(28, 40, 6).dot(46, 27, 6).dot(68, 32, 6).dot(26, 61, 6)
def cursor(): return Ink().soft((24, 8), (80, 56), (54, 60), (68, 88), (55, 94), (42, 65), (24, 82), r=4)
def logo():
    i = Ink(); t = QTransform().translate(3, 14)
    for q in mark_pieces(): i.addPath(t.map(q))
    return i
def star(): return Ink().soft(*[(50 + (44 if k % 2 == 0 else 20) * math.sin(k * math.pi / 5), 54 - (44 if k % 2 == 0 else 20) * math.cos(k * math.pi / 5)) for k in range(10)], r=6)
# small things between
def ring(): return Ink().dot(50, 50, 40)
def plus(): return Ink().ln((50, 12), (50, 88)).ln((12, 50), (88, 50))
def times(): return Ink().ln((20, 20), (80, 80)).ln((80, 20), (20, 80))
def spark(): return Ink().cur((50, 4), (54, 34), (66, 46), (96, 50), (66, 54), (54, 66), (50, 96), (46, 66), (34, 54), (4, 50), (34, 46), (46, 34), (50, 4))
def dash(): return Ink().box(2, 34, 96, 32, 16)
def drop(): return Ink(QTransform().translate(3, 28).map(mark_pieces()[0]))
def bit(): return Ink().dot(50, 50, 18)

GENERAL = [pencil, screen, slides, bulb, logo, play, mic, timer, laptop, phone, talk, cap, book, picture, pie, lens, plane, projector, board, palette, cursor, ruler, notes, flask, globe, star]
SMALL = [(ring, 13), (spark, 24), (plus, 12), (ring, 8), (drop, 22), (times, 11), (dash, 24), (bit, 9), (ring, 10), (spark, 16)]

def place(path, size, turn, x, y):
    return QTransform().translate(x, y).rotate(turn).scale(size / 100, size / 100).translate(-50, -50).map(path)
CELL = 3
def pack(kinds, w=900, h=900, size=(88, 112), gap=8, seed=7, rounds=2):
    """(paths, w, h): icons packed on a tile; what passes an edge comes back on the other side."""
    rnd, W, H, out, centres = random.Random(seed), w // CELL, h // CELL, [], []
    taken, full = [0] * H, (1 << W) - 1
    def mask(path, g):
        im = QImage(60, 60, QImage.Format_Grayscale8); im.fill(0); q = QPainter(im); q.scale(1 / CELL, 1 / CELL); q.translate(90, 90)
        q.setPen(QPen(Qt.white, g * 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); q.setBrush(Qt.white); q.drawPath(path); q.end()
        return [(y, b) for y in range(60) if (b := sum(1 << x for x in range(60) if qGray(im.pixel(x, y)) > 60))]
    def roll(b, k): b <<= k % W; return (b | b >> W) & full
    def apart(x, y, a, b): return math.hypot(min(abs(x - a), W - abs(x - a)), min(abs(y - b), H - abs(y - b))) * CELL
    def put(fn, s, turn, tries, g):
        base = place(fn(), s, turn, 0, 0); rows, best = mask(base, g), None
        for _ in range(tries):
            x, y = rnd.randrange(W), rnd.randrange(H)
            if any(taken[(y + dy) % H] & roll(b, x) for dy, b in rows): continue
            near = sorted(apart(x + 30, y + 30, a, b) for a, b, f in centres)[:4]
            twin = min([apart(x + 30, y + 30, a, b) for a, b, f in centres if f is fn] or [999])
            score = sum(near) - min(twin, 360) * 1.4
            if best is None or score < best[0]: best = (score, x, y)
        if best is None: return False
        _, x, y = best; centres.append((x + 30, y + 30, fn)); out.append(base.translated(((x + 30) * CELL) % w, ((y + 30) * CELL) % h))
        for dy, b in rows: taken[(y + dy) % H] |= roll(b, x)
        return True
    for k in range(rounds):
        order = list(kinds); rnd.shuffle(order)
        for fn in order: put(fn, rnd.uniform(*size), rnd.uniform(-24, 24), 1500, gap)
    for share in (.8, .66):
        tries, order = 0, list(kinds) * 4
        for fn in order:
            tries = 0 if put(fn, size[0] * share, rnd.uniform(-24, 24), 1200, gap) else tries + 1
            if tries > 9: break
    misses = 0
    while misses < 12:
        fn, s = SMALL[rnd.randrange(len(SMALL))]; misses = 0 if put(fn, s, rnd.uniform(-30, 30), 900, gap) else misses + 1
    return out, w, h


def main():
    app = QGuiApplication.instance() or QGuiApplication(["make_pattern"])
    paths, w, h = pack(GENERAL)
    image = QImage(PIXELS, PIXELS, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(PIXELS / w, PIXELS / h)
    p.setPen(QPen(Qt.GlobalColor.white, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    for dx in (-w, 0, w):
        for dy in (-h, 0, h):
            for path in paths:
                p.drawPath(path.translated(dx, dy))
    p.end()
    image.save(str(ROOT / "assets" / "pattern.png"))
    # The phone's copy comes over the network, so it is a much smaller file.
    phone = image.scaled(920, 920, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    for folder in ("assets/remote", "docs/r"):
        if not phone.save(str(ROOT / folder / "pattern.webp"), "WEBP", 70):
            raise SystemExit("Qt cannot write WebP here")
    app.processEvents()


if __name__ == "__main__":
    main()
