"""Drawing helpers: vector shapes, ink paths, icons and text styling."""
import math
import time
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, QSizeF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QIcon,
    QBrush,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QTransform,
)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget

from app.widgets.choice_box import ChoiceBox
from app.shape_forms import ASPECT, FORMS, outline
from app.core import LINES, MOTION_SUFFIXES, PENS, SHAPE_EFFECTS, SQUARE_SHAPES, msg, set_caption
from app.ink_shape import SHAPED, ink_pressure, saved_outline, spline_controls  # noqa: F401 (ink_pressure: used by the canvas)


def animated_shape(item):
    return item.get("entry_effect") in SHAPE_EFFECTS

def line_nodes(item):
    kind = item["shape"]
    nodes = item.get("nodes")
    if nodes is None:
        if kind == "curve":
            original = QPainterPath(QPointF(0,1))
            original.cubicTo(.25,-.2,.75,1.2,1,0)
            nodes = [original.pointAtPercent(t).toTuple() for t in (0,.25,.5,.75,1)]
        elif kind == "elbow":
            nodes = [(0,1),(.5,1),(.5,0),(1,0)]
        else:
            nodes = [(0,1),(1,0)]
    return [QPointF(item["x"]+x*item["w"],item["y"]+y*item["h"]) for x,y in nodes]


def store_line_nodes(item, points):
    xs,ys = zip(*(p.toTuple() for p in points))
    x,y = min(xs),min(ys)
    w,h = max(1,max(xs)-x),max(1,max(ys)-y)
    item.update(x=x,y=y,w=w,h=h,nodes=[((px-x)/w,(py-y)/h) for px,py in zip(xs,ys)])


def curve_tangents(points):
    tangents = []
    for i in range(5):
        if i==0:
            tangent = (-11*points[0]+18*points[1]-9*points[2]+2*points[3])/6
        elif i==4:
            tangent = (11*points[4]-18*points[3]+9*points[2]-2*points[1])/6
        else:
            tangent = (points[i+1]-points[i-1])/2
            tangent -= (points[3]-3*points[2]+3*points[1]-points[0])/6 if i<3 else (points[4]-3*points[3]+3*points[2]-points[1])/6
        tangents.append(tangent)
    return tangents


def line_path(item):
    points = line_nodes(item)
    kind = item["shape"]
    path = QPainterPath(points[0])
    if kind == "curve":
        if len(points)==5:
            saved = item.get("tangents")
            tangents = ([QPointF(x*item["w"],y*item["h"]) for x,y in saved]
                        if saved else curve_tangents(points))
            for i,(a,b) in enumerate(zip(points,points[1:])):
                path.cubicTo(a+tangents[i]/3,b-tangents[i+1]/3,b)
    else:
        for point in points[1:]:
            path.lineTo(point)
    if kind in ("arrow line","double arrow"):
        tips = [(points[-1],points[-2])]
        if kind=="double arrow":
            tips.append((points[0],points[1]))
        for tip,base in tips:
            angle = math.atan2(base.y()-tip.y(),base.x()-tip.x())
            for offset in (-.5,.5):
                path.moveTo(tip)
                path.lineTo(tip+QPointF(14*math.cos(angle+offset),14*math.sin(angle+offset)))
    return path


def append_ink_segment(path, previous, current):
    path.quadTo(previous,(previous+current)/2)


def spline_segment(path, p0, p1, p2, p3):
    """One centripetal Catmull–Rom span p1 → p2 as a cubic Bézier: the curve passes through every
    point and, unlike the plain kind, neither kinks nor loops where points are unevenly spaced."""
    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-12:
        path.lineTo(p2[0], p2[1])
        return
    c1, c2 = spline_controls(p0, p1, p2, p3)
    path.cubicTo(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1])


def ink_path(points):
    """A smooth pen line through the points."""
    points = [tuple(point) for point in points]
    path = QPainterPath(QPointF(*points[0]))
    if len(points) < 3:
        for point in points[1:]:
            path.lineTo(*point)
        if len(points) == 1:
            path.lineTo(points[0][0] + .01, points[0][1])
        return path
    padded = [points[0], *points, points[-1]]
    for index in range(len(points) - 1):
        spline_segment(path, *padded[index:index + 4])
    return path


def steady_ink(points, spacing=.7):
    """Pointer samples as a calm pen line: drops jitter closer than the spacing and evens out the
    pixel steps of a mouse or touch board, keeping both ends where they were drawn."""
    points = [tuple(map(float, point)) for point in points]
    if len(points) < 3:
        return points
    kept = [points[0]]
    for point in points[1:-1]:
        if math.hypot(point[0] - kept[-1][0], point[1] - kept[-1][1]) >= spacing:
            kept.append(point)
    if math.hypot(points[-1][0] - kept[-1][0], points[-1][1] - kept[-1][1]) < spacing * .5 and len(kept) > 1:
        kept.pop()
    kept.append(points[-1])
    for _ in range(2):
        if len(kept) < 3:
            break
        kept = [kept[0], *[((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4)
                           for a, b, c in zip(kept, kept[1:], kept[2:])], kept[-1]]
    return kept


def simplify_ink(points, tolerance):
    """Douglas–Peucker: keeps only the points the line really bends at, so the curve through them
    loses the staircase of whole-pixel pointer positions. Nothing moves further than the tolerance."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    spans = [(0, len(points) - 1)]
    while spans:
        first, last = spans.pop()
        (ax, ay), (bx, by) = points[first], points[last]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        worst, far = -1.0, None
        for index in range(first + 1, last):
            px, py = points[index]
            if length < 1e-9:
                distance = math.hypot(px - ax, py - ay)
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (length * length)))
                distance = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if distance > worst:
                worst, far = distance, index
        if far is not None and worst > tolerance:
            keep[far] = True
            spans += [(first, far), (far, last)]
    return [point for point, kept in zip(points, keep) if kept]


def shape_transform(item, flips=True):
    """Rotation (and mirroring) of a shape about its centre, or None when it is upright."""
    if item.get("type") != "shape":
        return None
    angle = float(item.get("rotation", 0) or 0)
    flip_h = bool(item.get("flip_h")) and flips
    flip_v = bool(item.get("flip_v")) and flips
    if not (angle or flip_h or flip_v):
        return None
    centre = QRectF(item["x"], item["y"], item["w"], item["h"]).center()
    transform = QTransform()
    transform.translate(centre.x(), centre.y())
    transform.rotate(angle)
    transform.scale(-1 if flip_h else 1, -1 if flip_v else 1)
    transform.translate(-centre.x(), -centre.y())
    return transform


def item_turn(item):
    """Rotation of any object (text, picture, chart, drawing, shape) about its centre, without
    mirroring, or None when it is upright. Lines turn by moving their end points instead."""
    if item.get("type") == "line":
        return None
    angle = float(item.get("rotation", 0) or 0)
    if not angle:
        return None
    centre = QRectF(item["x"], item["y"], item["w"], item["h"]).center()
    return QTransform().translate(centre.x(), centre.y()).rotate(angle).translate(-centre.x(), -centre.y())


def vector_path(item):
    path = _vector_path(item)
    transform = shape_transform(item)
    return transform.map(path) if transform is not None else path


_INK_PATHS = OrderedDict()          # the lines drawn lately: a slide full of ink is painted again and again


def _unit_ink(item):
    """A drawn line in its unit box. Shaping it takes far longer than painting it, so it is kept."""
    source, smooth = item.get("parts") or item["points"], bool(item.get("smooth"))
    key = id(source), smooth
    kept = _INK_PATHS.get(key)
    if kept is not None and kept[0] is source and kept[1] == len(source):
        _INK_PATHS.move_to_end(key)
        return kept[2]
    path = QPainterPath()
    for part in item.get("parts") or [item["points"]]:
        if not part:
            continue
        if smooth:
            path.addPath(ink_path(part))
        else:
            path.moveTo(*part[0])
            for point in part[1:]:
                path.lineTo(*point)
    _INK_PATHS[key] = source, len(source), path     # holding the points keeps their id from being used again
    while len(_INK_PATHS) > 3000:
        _INK_PATHS.popitem(last=False)
    return path


def _vector_path(item):
    if item.get("type")=="line":
        return line_path(item)

    kind = item.get("shape", "rectangle")
    if kind == "icon":
        from app.icon_library import item_path
        return item_path(item)
    if kind == "formula":
        from app.formula import item_path
        return item_path(item)
    if kind == "outline":
        from app.preset_shapes import item_path
        return item_path(item)
    if kind in FORMS:
        return outline(kind, item["w"], item["h"]).translated(item["x"], item["y"])
    path = QPainterPath()
    if item.get("type") == "stroke":
        path, points = _unit_ink(item), []
    elif kind in ("circle", "ellipse"):
        path.addEllipse(QRectF(0, 0, 1, 1))
        points = []
    elif kind in ("rectangle", "square"):
        radius = max(0.0, min(0.5, float(item.get("radius", 0) or 0)))
        if radius and item.get("type") == "shape":
            # Corner radius is a share of the shorter side, like PowerPoint's rounded rectangle.
            rect = QRectF(item["x"], item["y"], item["w"], item["h"])
            corner = radius * min(abs(rect.width()), abs(rect.height()))
            path.addRoundedRect(rect.normalized(), corner, corner)
            return path
        path.addRect(QRectF(0, 0, 1, 1))
        points = []
    elif kind == "curve":
        path.moveTo(0, 1)
        path.cubicTo(.25, -.2, .75, 1.2, 1, 0)
        points = []
    elif kind == "star":
        points = STAR_POINTS
    elif kind in CURVED_SHAPES:
        # Built at full size: path unions and cut-outs are only as smooth as the size they are made at.
        path = _curved_shape(kind, item)
        if kind in ("heart", "cloud", "moon"):
            # Touch every side of the box, so the selection frame hugs the shape.
            bounds = path.boundingRect()
            box = QRectF(item["x"], item["y"], item["w"], item["h"])
            if bounds.width() > 0 and bounds.height() > 0:
                fit = QTransform()
                fit.translate(box.x(), box.y())
                fit.scale(box.width() / bounds.width(), box.height() / bounds.height())
                fit.translate(-bounds.x(), -bounds.y())
                path = fit.map(path)
        return path
    elif kind in ("sparkle", "burst", "pentagon", "octagon", "hexagon", "parallelogram", "trapezoid",
                  "chevron", "plus", "right triangle", "diamond", "lightning"):
        points = _corner_shape(kind, item)
    else:
        points = {"triangle":[(.5,0),(1,1),(0,1)],
                  "arrow":[(0,.3),(.6,.3),(.6,0),(1,.5),(.6,1),(.6,.7),(0,.7)],
                  "elbow":[(0,1),(.5,1),(.5,0),(1,0)]}.get(kind, [(0,1),(1,0)])
    if points:
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
        if item.get("type") == "shape":
            path.closeSubpath()
    transform = QTransform()
    transform.translate(item["x"], item["y"])
    transform.scale(item["w"], item["h"])
    path = transform.map(path)
    return path

CURVED_SHAPES = ("heart", "cloud", "speech bubble", "moon", "ring")
# A five-pointed star stretched to touch all four sides of its box, so the frame hugs it; in a box
# STAR_SHAPE times as wide as tall it is a true star, neither squashed nor stretched.
_STAR = [(.5 + (.5 if i % 2 == 0 else .22) * math.sin(i * math.pi / 5),
          .5 - (.5 if i % 2 == 0 else .22) * math.cos(i * math.pi / 5)) for i in range(10)]
STAR_SHAPE = (max(x for x, _ in _STAR) - min(x for x, _ in _STAR)) / (max(y for _, y in _STAR) - min(y for _, y in _STAR))
STAR_POINTS = [((x - min(p[0] for p in _STAR)) / (max(p[0] for p in _STAR) - min(p[0] for p in _STAR)),
                (y - min(p[1] for p in _STAR)) / (max(p[1] for p in _STAR) - min(p[1] for p in _STAR))) for x, y in _STAR]


def _fit(points):
    """Stretch a point list so it touches all four sides of the unit square."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    left, top = min(xs), min(ys)
    width, height = (max(xs) - left) or 1, (max(ys) - top) or 1
    return [((x - left) / width, (y - top) / height) for x, y in points]


def _shorter_side(item):
    """PowerPoint sizes corner cuts by the shorter side; these give that cut along x and y."""
    w, h = abs(float(item.get("w", 1))) or 1, abs(float(item.get("h", 1))) or 1
    short = min(w, h)
    return short / w, short / h


def _corner_shape(kind, item):
    sx, sy = _shorter_side(item)
    if kind in ("sparkle", "burst"):
        tips, inner = (4, .14) if kind == "sparkle" else (8, .36)
        return _fit([(.5 + (.5 if i % 2 == 0 else inner) * math.sin(i * math.pi / tips),
                      .5 - (.5 if i % 2 == 0 else inner) * math.cos(i * math.pi / tips)) for i in range(tips * 2)])
    if kind == "pentagon":
        return _fit([(.5 + .5 * math.cos(math.radians(-90 + 72 * i)), .5 + .5 * math.sin(math.radians(-90 + 72 * i)))
                     for i in range(5)])
    if kind == "octagon":
        cx, cy = .29289 * sx, .29289 * sy
        return [(cx, 0), (1 - cx, 0), (1, cy), (1, 1 - cy), (1 - cx, 1), (cx, 1), (0, 1 - cy), (0, cy)]
    if kind == "hexagon":
        c = .25 * sx
        return [(c, 0), (1 - c, 0), (1, .5), (1 - c, 1), (c, 1), (0, .5)]
    if kind == "parallelogram":
        c = .25 * sx
        return [(c, 0), (1, 0), (1 - c, 1), (0, 1)]
    if kind == "trapezoid":
        c = max(0.0, min(.5, float(item["slant"]))) if "slant" in item else .25 * sx
        return [(c, 0), (1 - c, 0), (1, 1), (0, 1)]
    if kind == "chevron":
        c = max(0.0, min(.9, float(item["point"]))) if "point" in item else .5 * sx
        return [(0, 0), (1 - c, 0), (1, .5), (1 - c, 1), (0, 1), (c, .5)]
    if kind == "plus":
        cx, cy = .25 * sx, .25 * sy
        return [(cx, 0), (1 - cx, 0), (1 - cx, cy), (1, cy), (1, 1 - cy), (1 - cx, 1 - cy), (1 - cx, 1), (cx, 1),
                (cx, 1 - cy), (0, 1 - cy), (0, cy), (cx, cy)]
    if kind == "right triangle":
        return [(0, 0), (1, 1), (0, 1)]
    if kind == "diamond":
        return [(.5, 0), (1, .5), (.5, 1), (0, .5)]
    return _fit([(.38, 0), (.74, 0), (.56, .37), (.86, .37), (.26, 1), (.42, .56), (.12, .56)])  # lightning


def _curved_shape(kind, item):
    left, top = float(item["x"]), float(item["y"])
    width, height = float(item["w"]) or 1.0, float(item["h"]) or 1.0

    def box(x, y, w, h):
        return QRectF(left + x * width, top + y * height, w * width, h * height)

    def at(x, y):
        return QPointF(left + x * width, top + y * height)

    def oval(x, y, w, h):
        part = QPainterPath()
        part.addEllipse(box(x, y, w, h))
        return part

    path = QPainterPath()
    if kind == "heart":
        path.moveTo(at(.5, .26))
        path.cubicTo(at(.5, .02), at(.02, -.06), at(0, .3))
        path.cubicTo(at(-.01, .58), at(.32, .76), at(.5, 1))
        path.cubicTo(at(.68, .76), at(1.01, .58), at(1, .3))
        path.cubicTo(at(.98, -.06), at(.5, .02), at(.5, .26))
        path.closeSubpath()
        return path
    if kind == "cloud":
        for part in ((0, .38, .42, .46), (.18, .1, .44, .52), (.45, .14, .4, .46), (.62, .4, .38, .44), (.2, .5, .6, .5)):
            path = path.united(oval(*part))
        return path
    short = min(abs(width), abs(height))
    if kind == "speech bubble":
        path.addRoundedRect(box(0, 0, 1, .78), .16 * short, .16 * short)
        tail = QPainterPath(at(.2, .7))
        tail.lineTo(at(.42, .7))
        tail.lineTo(at(.14, 1))
        tail.closeSubpath()
        return path.united(tail)
    if kind == "moon":
        return oval(0, 0, 1, 1).subtracted(oval(.34, -.06, 1, 1))
    inset = .25 * short  # ring
    hole = QPainterPath()
    hole.addEllipse(box(0, 0, 1, 1).adjusted(inset, inset, -inset, -inset))
    return oval(0, 0, 1, 1).subtracted(hole)


@lru_cache(maxsize=6)
def recolored_pixmap(pixmap,changes,source_key):
    from array import array
    img = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    lookup = {int(src[1:],16):int(dst[1:],16) for src,dst in changes}
    pixels = memoryview(img.bits()).cast("I")
    pixels[:] = memoryview(array("I",((v & 0xff000000) | lookup.get(v & 0xffffff,v & 0xffffff) for v in pixels)))
    return QPixmap.fromImage(img)


@lru_cache(maxsize=20)
def artwork_palette(pixmap,source_key):
    from collections import Counter
    img = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    colors = Counter()
    for v in memoryview(img.constBits()).cast("I"):
        if v>>24:
            colors[v & 0xffffff] += 1
            if len(colors)>512:
                sample = img.scaled(160,160,Qt.KeepAspectRatio,Qt.FastTransformation)
                colors = Counter(v & 0xffffff for v in memoryview(sample.constBits()).cast("I") if v>>24)
                break
    return tuple(f"#{rgb:06x}" for rgb,_ in colors.most_common(512))


def studio_action_icon(kind, color):
    """Thin line icons for the editor's Save / Export buttons."""
    from PySide6.QtGui import QPolygonF
    ratio = 2
    pixmap = QPixmap(16 * ratio, 16 * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if kind == "save":
        painter.drawRoundedRect(QRectF(2.5, 2.5, 11, 11), 2, 2)
        painter.drawRect(QRectF(5, 2.5, 6, 3.5))
        painter.drawRoundedRect(QRectF(5, 9, 6, 4.5), 1, 1)
    elif kind == "check":
        painter.drawPolyline(QPolygonF([QPointF(3, 8.5), QPointF(6.5, 12), QPointF(13, 4.5)]))
    else:
        painter.drawLine(QPointF(8, 10), QPointF(8, 2.5))
        painter.drawPolyline(QPolygonF([QPointF(5, 5.5), QPointF(8, 2.5), QPointF(11, 5.5)]))
        painter.drawPolyline(QPolygonF([QPointF(2.5, 9.5), QPointF(2.5, 13.5), QPointF(13.5, 13.5), QPointF(13.5, 9.5)]))
    painter.end()
    return QIcon(pixmap)


def page_tool_icon(index, color="#f6efff"):
    pix = QPixmap(48,48)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2,2)
    p.setPen(QPen(QColor(color),1.65,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if index==0:
        p.drawRoundedRect(QRectF(3,4,18,16),2,2)
        p.drawLine(3,9,21,9)
        p.drawLine(10,9,10,20)
    elif index==1:
        for x in (2,13): p.drawRoundedRect(QRectF(x,5,9,14),1.5,1.5)
    elif index==2:
        p.drawArc(QRectF(4,4,16,16),98*16,-315*16)
        p.drawLine(3,4,3,9)
        p.drawLine(3,9,8,8)
        p.drawLine(12,7,12,12)
        p.drawLine(12,12,15,14)
    elif index==3:
        p.drawEllipse(QRectF(3,3,11,11))
        p.drawLine(13,13,20,20)
        p.drawLine(3,19,10,19)
        p.drawLine(8,17,10,19)
    elif index==6:
        p.drawRoundedRect(QRectF(2.5,4,19,16),2,2)
        p.drawLine(7,8,17,8)
        p.drawLine(12,8,12,16)
        p.drawLine(9,16,15,16)
    elif index==5:
        p.drawLine(9,17,9,6)
        p.drawLine(9,6,19,4)
        p.drawLine(19,4,19,15)
        p.setBrush(p.pen().color())
        p.drawEllipse(QRectF(4,15,5,4))
        p.drawEllipse(QRectF(14,13,5,4))
    else:
        p.drawRoundedRect(QRectF(4,3,16,18),2,2)
        p.drawLine(7,12,11,16)
        p.drawLine(11,16,17,8)
    p.end()
    return QIcon(pix)


def music_action_icon(kind,color="#dce0e6"):
    pix = QPixmap(48,48)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(2,2)
    painter.setPen(QPen(QColor(color),1.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if kind=="playlist":
        for y in (5,10,15):
            painter.drawLine(3,y,12,y)
        painter.drawLine(18,7,18,18)
        painter.drawLine(18,7,22,6)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(14,17,4,3))
    else:
        painter.drawRoundedRect(QRectF(2,3,20,17),2,2)
        painter.drawLine(14,7,14,15)
        painter.drawLine(14,7,18,6)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(10,14,4,3))
    painter.end()
    return QIcon(pix)


def _poly_path(points):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    path.closeSubpath()
    return path


def eraser_badge(painter, mode):
    """The small purple mark at the eraser's top left that tells its three ways apart."""
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#ea3d14"))
    painter.drawEllipse(QPointF(7.5, 7.5), 7, 7)
    white = QPen(QColor("#ffffff"), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if mode == "area":
        # a dashed frame: everything inside goes
        white.setStyle(Qt.PenStyle.CustomDashLine)
        white.setDashPattern([1.6, 1.4])
        white.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(white)
        painter.drawRect(QRectF(3.6, 3.8, 7.8, 7.4))
    elif mode == "rub":
        # a rubbing trail: a gap rubbed out of a line
        painter.setPen(white)
        painter.drawLine(QPointF(3.2, 9.6), QPointF(5.6, 8.4))
        painter.drawLine(QPointF(9.4, 6.6), QPointF(11.8, 5.4))
        painter.setBrush(QColor("#ffffff"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(7.5, 7.5), 1.3, 1.3)
    else:
        # one whole line at a time: a squiggle struck through
        painter.setPen(white)
        wave = QPainterPath(QPointF(3.4, 8.6))
        wave.cubicTo(5, 4.8, 7, 11, 8.6, 7.2)
        wave.cubicTo(9.6, 5, 11, 6, 11.8, 6.6)
        painter.drawPath(wave)
        painter.drawLine(QPointF(4.2, 11.4), QPointF(10.8, 3.6))
    painter.restore()


def workshop_icon(kind, color="#f6f5fc"):
    kind, _, badge = str(kind).partition(":")
    pix = QPixmap(64,64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2,2)
    outline = QColor(color)
    painter.setPen(QPen(outline,1.6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    if kind == "text highlight":
        # Letters with a marker stroke through them.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 214, 40, 210))
        painter.drawRoundedRect(QRectF(3, 13, 26, 12), 2, 2)
        font = QFont("Segoe UI")
        font.setPixelSize(15)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(outline)
        painter.drawText(QRectF(2, 4, 28, 24), Qt.AlignmentFlag.AlignCenter, "ab")
    elif kind in PENS:
        profiles = {
            "pen": [(5,26),(7,19),(21,5),(27,11),(13,25),(5,26)],
            "pencil": [(4,27),(6,20),(20,6),(26,12),(12,26),(4,27)],
            "brush":[(7,23),(12,16),(24,4),(27,6),(18,20),(13,24),(7,23)],
            "marker": [(5,27),(5,21),(19,7),(25,13),(11,27)],
            "calligraphy": [(5,27),(9,17),(20,6),(26,12),(15,23),(5,27)],
            "signature": [(13,21),(14,16),(25,5),(28,8),(17,19),(13,21)],
            "highlighter":[(4,25),(9,19),(10,16),(20,5),(27,12),(17,23),(14,23),(10,27)],
            "eraser":[(5,19),(17,6),(21,6),(28,13),(16,26),(12,26),(5,20)]}
        points = profiles[kind]
        path = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            path.lineTo(*point)
        path.closeSubpath()
        painter.setBrush(QColor({"pen":"#80afdf","pencil":"#f0c24b","brush":"#f2a07f","marker":"#f07a7d",
                                 "calligraphy":"#9aa3b5","signature":"#7d9be0","highlighter":"#f2d75d",
                                 "eraser":"#ec9cb2"}[kind]))
        painter.drawPath(path)
        if kind=="eraser":
            painter.drawLine(12,13,21,21)
            painter.drawLine(18,27,28,27)
            if badge:
                eraser_badge(painter, badge)
        elif kind=="brush":
            tip = QPainterPath(QPointF(13,21))
            tip.cubicTo(14,29,6,29,3,28)
            tip.cubicTo(8,27,5,20,13,21)
            painter.fillPath(tip,outline)
        elif kind=="pen":
            painter.drawLine(8,19,13,24)
        elif kind=="pencil":
            painter.drawLine(7,20,11,24)
            painter.fillPath(_poly_path([(4,27),(5,23),(8,26)]),outline)
        elif kind=="marker":
            painter.drawLine(9,22,15,28)
        elif kind=="calligraphy":
            painter.drawLine(9,17,15,23)
            painter.drawLine(5,27,10,22)
        elif kind=="signature":
            squiggle = QPainterPath(QPointF(2,25))
            squiggle.cubicTo(5,17,8,31,11,24)
            squiggle.cubicTo(13,20,14,29,18,26)
            squiggle.lineTo(29,26)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(squiggle)
        else:
            painter.setPen(QPen(QColor("#ffe050"),2.5))
            painter.drawLine(3,29,19,29)
    else:
        item = {"type":"line" if kind in LINES else "shape","shape":kind,
                "x":5,"y":6,"w":22,"h":22 if kind in SQUARE_SHAPES else 21 if kind == "star" else 19}
        if kind in FORMS:
            aspect = ASPECT.get(kind, 1.3)
            width, height = min(23, 23 * aspect), min(23, 23 / aspect)
            item.update(x=16 - width / 2, y=16 - height / 2, w=width, h=height)
        painter.drawPath(vector_path(item))
    painter.end()
    return QIcon(pix)


# Effects for shapes. Each one is a kind plus its settings; all distances are in slide units and
# directions in degrees measured clockwise from "to the right" (90 = straight down).
EFFECT_DEFAULTS = {
    "shadow": {"angle": 45, "distance": 8, "blur": 12, "opacity": 40, "color": "#000000"},
    "lift": {"intensity": 50},
    "glow": {"size": 20, "opacity": 70, "color": ""},
    "echo": {"angle": 45, "distance": 10, "copies": 3, "color": ""},
    "split": {"angle": 0, "distance": 5, "palette": "cyan_magenta"},
    "neon": {"intensity": 60, "color": ""},
    "hollow": {"thickness": 4},
    "splice": {"thickness": 4, "angle": 45, "distance": 10, "color": ""},
}
EFFECT_NAMES = {"": "None", "shadow": "Shadow", "lift": "Float", "glow": "Halo", "echo": "Echo",
                "split": "Split", "neon": "Neon", "hollow": "Outline only", "splice": "Offset print"}
SPLIT_PALETTES = {"cyan_magenta": ("#00E5FF", "#FF2BD6"), "blue_red": ("#2F6BFF", "#FF3B3B"),
                  "lime_violet": ("#B6FF3B", "#FF5A2E")}
# Ready-made looks: colours, outline and an effect in one click.
QUICK_STYLES = {
    "uranium": ("Uranium", {"color": "#7CFF3A", "fill_style": "radial", "fill2": "#138A35", "outline_width": 0,
                            "effect": {"kind": "glow", "size": 26, "opacity": 85, "color": "#9DFF4A"}}),
    "seventies": ("Seventies", {"color": "#F4C95D", "fill_style": "solid", "outline_width": 4, "outline_color": "#3B2416",
                                "effect": {"kind": "shadow", "angle": 45, "distance": 10, "blur": 0, "opacity": 100, "color": "#E0592A"}}),
    "night_owl": ("Night Owl", {"color": "#1B2550", "fill_style": "linear", "fill2": "#1E3A6B", "gradient_angle": 135,
                                "outline_width": 2, "outline_color": "#8FA8FF",
                                "effect": {"kind": "glow", "size": 18, "opacity": 60, "color": "#5C7CFF"}}),
    "circuit": ("Circuit", {"color": "#0E1A1F", "fill_style": "solid", "outline_width": 3, "outline_color": "#2EF2D0",
                            "effect": {"kind": "split", "angle": 0, "distance": 5, "palette": "cyan_magenta"}}),
    "aura": ("Aura", {"color": "#FFD1E8", "fill_style": "radial", "fill2": "#FFB59E", "outline_width": 0,
                      "effect": {"kind": "glow", "size": 34, "opacity": 80, "color": "#FFC2A8"}}),
    "cassette_dusk": ("Cassette Dusk", {"color": "#FFB347", "fill_style": "linear", "fill2": "#D63AAF", "gradient_angle": 90,
                                        "outline_width": 0, "effect": {"kind": "split", "angle": 0, "distance": 3, "palette": "blue_red"}}),
    "chrome": ("Chrome", {"color": "#F4F6F9", "fill_style": "linear", "fill2": "#6F7785", "gradient_angle": 90,
                          "outline_width": 2, "outline_color": "#4D5462", "effect": {"kind": "lift", "intensity": 45}}),
    "beam": ("Beam", {"color": "#FF2E4D", "fill_style": "solid", "outline_width": 0,
                      "effect": {"kind": "neon", "intensity": 85, "color": ""}}),
    "gold_leaf": ("Gold Leaf", {"color": "#FFE08A", "fill_style": "linear", "fill2": "#B8860B", "gradient_angle": 60,
                                "outline_width": 2, "outline_color": "#8A6508",
                                "effect": {"kind": "shadow", "angle": 90, "distance": 6, "blur": 14, "opacity": 35, "color": "#000000"}}),
    "glacier": ("Glacier", {"color": "#E6F7FF", "fill_style": "linear", "fill2": "#7CC6F2", "gradient_angle": 90,
                            "outline_width": 2, "outline_color": "#FFFFFF",
                            "effect": {"kind": "echo", "angle": 45, "distance": 8, "copies": 3, "color": "#7CC6F2"}}),
    "comic": ("Comic", {"color": "#FFFFFF", "fill_style": "solid", "outline_width": 5, "outline_color": "#111111",
                        "effect": {"kind": "shadow", "angle": 45, "distance": 8, "blur": 0, "opacity": 100, "color": "#111111"}}),
    "glass": ("Glass", {"color": "#FFFFFF", "fill_style": "glass", "glass_blur": 24, "glass_tint": 16, "glass_edge": 50,
                        "outline_width": 0, "radius": 0.12,
                        "effect": {"kind": "shadow", "angle": 90, "distance": 14, "blur": 30, "opacity": 28, "color": "#000000"}}),
    "bubblegum": ("Bubblegum", {"color": "#FF7EB6", "fill_style": "solid", "outline_width": 0,
                                "effect": {"kind": "splice", "thickness": 4, "angle": 45, "distance": 8, "color": "#7FE7FF"}}),
}
# Older shadow choices from before effects had their own settings.
_LEGACY_SHADOWS = {
    "soft": {"kind": "shadow", "blur": 12, "distance": 4, "angle": 90, "opacity": 26, "color": "#000000"},
    "lifted": {"kind": "shadow", "blur": 24, "distance": 11, "angle": 90, "opacity": 32, "color": "#000000"},
    "deep": {"kind": "shadow", "blur": 34, "distance": 20, "angle": 90, "opacity": 46, "color": "#000000"},
    "glow": {"kind": "glow", "size": 22, "opacity": 75, "color": ""},
}
FILL_STYLES = {"solid": "Solid", "linear": "Linear gradient", "radial": "Radial gradient", "glass": "Glass"}
_shadow_cache = {}


def shape_effect(item):
    """The shape's effect with every setting filled in, or None."""
    effect = item.get("effect")
    if not isinstance(effect, dict) and item.get("shadow") in _LEGACY_SHADOWS:
        effect = dict(_LEGACY_SHADOWS[item["shadow"]])
        if item.get("shadow_color"):
            effect["color"] = item["shadow_color"]
    if not isinstance(effect, dict) or effect.get("kind") not in EFFECT_DEFAULTS:
        return None
    return {"kind": effect["kind"], **EFFECT_DEFAULTS[effect["kind"]],
            **{k: v for k, v in effect.items() if k in EFFECT_DEFAULTS[effect["kind"]]}}


def lift_shadow(intensity):
    intensity = max(0.0, min(100.0, float(intensity)))
    return {"angle": 90, "distance": 2 + intensity * 0.14, "blur": 10 + intensity * 0.3,
            "opacity": 10 + intensity * 0.45, "color": "#000000"}


def effect_reach(item):
    """How far an effect can paint outside the shape, in slide units."""
    fx = shape_effect(item)
    if fx is None:
        return 0.0
    kind = fx["kind"]
    if kind == "lift":
        fx = lift_shadow(fx["intensity"])
        kind = "shadow"
    if kind == "shadow":
        return float(fx["blur"]) * 1.6 + float(fx["distance"]) + 2
    if kind == "glow":
        return float(fx["size"]) * 1.6 + 2
    if kind == "neon":
        return 8 + float(fx["intensity"]) * 0.3 * 1.6 + 4
    if kind == "echo":
        return float(fx["distance"]) * int(fx["copies"]) + 2
    if kind in ("split", "splice"):
        return float(fx["distance"]) + float(fx.get("thickness", 0)) + 2
    if kind == "hollow":
        return float(fx["thickness"]) / 2 + 1
    return 0.0


def effect_color(fx, item, fallback=None):
    color = fx.get("color") or ""
    return QColor(color) if color else QColor(fallback or QColor(item.get("color", "#9A9EA6")))


def _shift(fx, steps=1):
    angle = math.radians(float(fx.get("angle", 0)))
    distance = float(fx.get("distance", 0)) * steps
    return QPointF(math.cos(angle) * distance, math.sin(angle) * distance)


def _painter_scale(painter):
    device = painter.deviceTransform()
    return math.sqrt(abs(device.m11() * device.m22() - device.m12() * device.m21())) or 1.0


def _with_outline(item, path):
    width = float(item.get("outline_width", 0) or 0)
    if width <= 0:
        return path
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    return path.united(stroker.createStroke(path))


def _blurred(painter, item, path, color, blur, shift=QPointF(), tag=""):
    if blur <= 0.3:
        painter.fillPath(path.translated(shift), color)
        return
    key = (tag, item.get("shape"), round(item["w"], 1), round(item["h"], 1), item.get("radius"),
           item.get("rotation"), item.get("flip_h"), item.get("flip_v"),
           round(float(item.get("outline_width", 0) or 0), 1))
    image, bounds = soft_shadow(path, color, blur, _painter_scale(painter), key)
    painter.drawImage(bounds.translated(shift), image)


def soft_edge_amount(item):
    if item.get("model"):
        return 0.0               # a 3D model has no such setting
    try:
        return max(0.0, min(100.0, float(item.get("soft_edge", 0) or 0)))
    except (TypeError, ValueError):
        return 0.0


def paint_soft_edged(painter, path, amount, draw):
    """Paints with draw(painter) and fades the result out towards the edges of `path`.

    amount (0 – 100) is how far the fade reaches in, as a share of the way to the middle, like
    PowerPoint's "Soft edges". Works for pictures, videos and shapes alike."""
    bounds = path.boundingRect()
    if amount <= 0 or bounds.width() < 1 or bounds.height() < 1:
        draw(painter)
        return
    feather = soft_depth(path) * amount / 100
    ratio = 1.0
    device = painter.device()
    if device is not None and hasattr(device, "devicePixelRatioF"):
        ratio = max(1.0, device.devicePixelRatioF())
    scale = _painter_scale(painter) * ratio
    scale = max(0.2, min(scale, 3000 / bounds.width(), 3000 / bounds.height()))
    width, height = max(1, math.ceil(bounds.width() * scale)), max(1, math.ceil(bounds.height() * scale))
    layer = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    layer.fill(Qt.GlobalColor.transparent)
    inner_painter = QPainter(layer)
    inner_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    inner_painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    inner_painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    inner_painter.scale(width / bounds.width(), height / bounds.height())
    inner_painter.translate(-bounds.left(), -bounds.top())
    draw(inner_painter)
    # The mask: clear at the outline, solid `feather` inside it, rising smoothly in between.
    mask, mask_bounds = _soft_mask(path, feather, scale,
                                   ("soft-edge", _outline_key(path)))
    inner_painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    # The mask covers the whole layer (it is padded for its blur), so what lies outside the
    # shape (an outer glow or shadow) fades out with the edge.
    inner_painter.drawImage(mask_bounds, mask)
    inner_painter.end()
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage(bounds, layer)
    painter.restore()


def soft_outline(item):
    """What the soft edge of a shape runs along: all that is drawn of it, with the copies and lines its effect
    adds. None for neon, which is light already."""
    path, fx = vector_path(item), shape_effect(item)
    kind = fx["kind"] if fx else ""
    if kind == "neon":
        return None
    if kind in ("hollow", "splice"):
        stroker = QPainterPathStroker()
        stroker.setWidth(max(1.0, float(fx["thickness"])))
        stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        line = stroker.createStroke(path).simplified()
        return line if kind == "hollow" else line.united(path.translated(_shift(fx)))
    if kind == "split":
        return path.translated(-_shift(fx)).united(path.translated(_shift(fx))).united(path)
    if kind == "echo":
        whole = path
        for step in range(1, max(1, int(fx["copies"])) + 1):
            whole = whole.united(path.translated(_shift(fx, step)))
        return whole
    return path


def _outline_key(path):
    """The outline itself, wherever it lies: what the masks made from it are kept under."""
    corner = path.boundingRect().topLeft()
    parts = (path.elementAt(n) for n in range(path.elementCount()))
    return tuple((round(part.x - corner.x(), 1), round(part.y - corner.y(), 1)) for part in parts)


def soft_depth(path):
    """How deep the outline is at its thickest: from the edge to the point farthest from it. Half the smaller
    side for a box or an oval, far less for a star, a ring or an arrow."""
    bounds = path.boundingRect()
    if bounds.width() < 1 or bounds.height() < 1:
        return 1.0
    key = ("soft-depth", _outline_key(path))
    depth = _shadow_cache.get(key)
    if depth is None:
        scale = min(56 / min(bounds.width(), bounds.height()), 160 / max(bounds.width(), bounds.height()))
        wide, tall = math.ceil(bounds.width() * scale) + 2, math.ceil(bounds.height() * scale) + 2
        image = QImage(wide, tall, QImage.Format.Format_Grayscale8)
        image.fill(0)
        painter = QPainter(image)
        painter.translate(1, 1)
        painter.scale(scale, scale)
        painter.translate(-bounds.left(), -bounds.top())
        painter.fillPath(path, QColor("white"))
        painter.end()
        line, data = image.bytesPerLine(), bytes(image.constBits())
        far = [[0 if data[y * line + x] < 128 else 9999 for x in range(wide)] for y in range(tall)]
        for y in range(1, tall - 1):                        # there and back: steps of 1 straight, 1.4 across
            row, above = far[y], far[y - 1]
            for x in range(1, wide - 1):
                if row[x]:
                    row[x] = min(row[x - 1] + 1, above[x] + 1, above[x - 1] + 1.4, above[x + 1] + 1.4)
        for y in range(tall - 2, 0, -1):
            row, below = far[y], far[y + 1]
            for x in range(wide - 2, 0, -1):
                if row[x]:
                    row[x] = min(row[x], row[x + 1] + 1, below[x] + 1, below[x - 1] + 1.4, below[x + 1] + 1.4)
        depth = max(1.0, min((max(map(max, far)) - .5) / scale, min(bounds.width(), bounds.height()) / 2))
        _shadow_cache[key] = depth
    return depth


def _soft_mask(path, feather, scale, key):
    """White silhouette of `path`: clear at its outline, solid `feather` inside, smooth between.

    The outline drawn in by half the way and blurred by the other half: corners grow round and no part of the
    shape is left with a hard line or a spike."""
    bounds = path.boundingRect().adjusted(-2, -2, 2, 2)
    scale = max(0.2, min(scale, 2400 / max(1.0, bounds.width()), 2400 / max(1.0, bounds.height())))
    cache_key = (key, round(scale, 2), round(feather, 1))
    image = _shadow_cache.get(cache_key)
    if image is None:
        width = max(1, math.ceil(bounds.width() * scale))
        height = max(1, math.ceil(bounds.height() * scale))
        # One blur is a run of 8 dots laid over itself, across and down, twice. The dots are as large as that allows.
        reach, run = feather / 2 * scale, 8
        while run > 1 and reach / run < 1:
            run //= 2
        dot = max(1.0, reach / run)
        small_w, small_h = max(1, math.ceil(width / dot)), max(1, math.ceil(height / dot))
        image = QImage(small_w, small_h, QImage.Format.Format_RGBA64_Premultiplied)     # 8 bits would leave steps
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(small_w / bounds.width(), small_h / bounds.height())
        painter.translate(-bounds.left(), -bounds.top())
        painter.fillPath(path, QColor("white"))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        painter.strokePath(path, QPen(QColor("white"), feather * .92, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                      Qt.PenJoinStyle.RoundJoin))
        painter.end()
        for across, back in ((1, 0), (0, 0), (1, 1), (0, 1)) if run > 1 else ():
            painter = QPainter(image)                   # its share of the sum, in 16 bits (an opacity has only 8)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            painter.fillRect(image.rect(), QColor.fromRgba64(65535, 65535, 65535, 65535 // run))
            painter.end()
            blurred = QImage(image.size(), image.format())
            blurred.fill(Qt.GlobalColor.transparent)
            painter = QPainter(blurred)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            for n in range(run):
                place = n - run // 2 + back             # an even run has no middle: once to one side, once to the other
                painter.drawImage(QPoint(place, 0) if across else QPoint(0, place), image)
            painter.end()
            image = blurred
        image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        shrink = (Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        while image.width() < width or image.height() < height:
            image = image.scaled(min(width, image.width() * 2), min(height, image.height() * 2), *shrink)
        if len(_shadow_cache) > 96:
            _shadow_cache.clear()
        _shadow_cache[cache_key] = image
    return image, bounds


def soft_shadow(path, color, blur, scale, key):
    """A blurred silhouette of `path` as an image and the slide rectangle it covers."""
    pad = blur * 1.6 + 2
    bounds = path.boundingRect().adjusted(-pad, -pad, pad, pad)
    scale = max(0.2, min(scale, 2400 / max(1.0, bounds.width()), 2400 / max(1.0, bounds.height())))
    cache_key = (key, round(scale, 2), color.rgba(), round(blur, 1),
                 round(bounds.width(), 1), round(bounds.height(), 1))
    image = _shadow_cache.get(cache_key)
    if image is None:
        width = max(1, math.ceil(bounds.width() * scale))
        height = max(1, math.ceil(bounds.height() * scale))
        # Paint small, then enlarge smoothly twice: a cheap, even blur.
        step = max(1.0, blur * scale / 2.4)
        small_w, small_h = max(1, math.ceil(width / step)), max(1, math.ceil(height / step))
        small = QImage(small_w, small_h, QImage.Format.Format_ARGB32_Premultiplied)
        small.fill(Qt.GlobalColor.transparent)
        painter = QPainter(small)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(small_w / bounds.width(), small_h / bounds.height())
        painter.translate(-bounds.left(), -bounds.top())
        painter.fillPath(path, color)
        painter.end()
        image = small
        while image.width() < width or image.height() < height:
            image = image.scaled(min(width, image.width() * 2), min(height, image.height() * 2),
                                 Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        if len(_shadow_cache) > 96:
            _shadow_cache.clear()
        _shadow_cache[cache_key] = image
    return image, bounds


def shape_brush(item):
    """Solid colour, or a linear / radial blend from the shape colour to its second colour."""
    first = QColor(item.get("color", QColor("#9A9EA6")))
    style = item.get("fill_style", "solid")
    if style not in ("linear", "radial") or not item.get("fill2"):
        return QBrush(first)
    second = QColor(item["fill2"])
    rect = QRectF(item["x"], item["y"], item["w"], item["h"]).normalized()
    centre = rect.center()
    if style == "radial":
        gradient = QRadialGradient(centre, max(1.0, math.hypot(rect.width(), rect.height()) / 2))
    else:
        angle = math.radians(float(item.get("gradient_angle", 90)))
        reach = (abs(rect.width() * math.cos(angle)) + abs(rect.height() * math.sin(angle))) / 2
        offset = QPointF(math.cos(angle) * reach, math.sin(angle) * reach)
        gradient = QLinearGradient(centre - offset, centre + offset)
    gradient.setColorAt(0, first)
    gradient.setColorAt(1, second)
    brush = QBrush(gradient)
    transform = shape_transform(item)
    if transform is not None:
        brush.setTransform(transform)
    return brush


def _outline_pen(item, color, width):
    pen = QPen(color, width)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin if item.get("shape") in ("rectangle", "square", "triangle", "arrow", "star")
                     and not item.get("radius") else Qt.PenJoinStyle.RoundJoin)
    return pen


def paint_shape(painter, item, backdrop=None, soft=False):
    """Effect, fill and outline of a shape item, on a painter in slide units. A glass shape
    takes `backdrop`, the blurred slide behind it (see app.backgrounds.paint_glass)."""
    path = vector_path(item)
    fx = shape_effect(item)
    kind = fx["kind"] if fx else ""
    base = QColor(item.get("color", "#9A9EA6"))
    glass = item.get("fill_style") == "glass"
    fill = shape_brush(item)
    outline = float(item.get("outline_width", 0) or 0)
    if glass and kind in ("shadow", "lift", "glow"):
        painter.save()
        from app.backgrounds import outside_clip
        outside_clip(painter, path)     # light passes through glass: no shadow seen inside it
    if kind in ("shadow", "lift"):
        shadow = lift_shadow(fx["intensity"]) if kind == "lift" else fx
        color = effect_color(shadow, item, "#000000")
        color.setAlphaF(color.alphaF() * float(shadow["opacity"]) / 100)
        _blurred(painter, item, _with_outline(item, path), color, float(shadow["blur"]), _shift(shadow), "shadow")
    elif kind == "glow":
        color = effect_color(fx, item)
        color.setAlphaF(color.alphaF() * float(fx["opacity"]) / 100)
        _blurred(painter, item, _with_outline(item, path), color, float(fx["size"]), tag="glow")
    if glass and kind in ("shadow", "lift", "glow"):
        painter.restore()
    if glass and kind not in ("neon", "hollow", "splice"):
        from app.backgrounds import paint_glass
        paint_glass(painter, item, path, backdrop, lined=not soft)
        if outline > 0:
            painter.strokePath(path, _outline_pen(item, QColor(item.get("outline_color") or "#FFFFFF"), outline))
        return path
    if kind in ("shadow", "lift", "glow"):
        pass
    elif kind == "echo":
        copies = max(1, int(fx["copies"]))
        color = effect_color(fx, item) if fx.get("color") else None
        for step in range(copies, 0, -1):
            painter.save()
            painter.setOpacity(painter.opacity() * 0.75 * (1 - step / (copies + 1)))
            painter.fillPath(path.translated(_shift(fx, step)), color if color is not None else fill)
            painter.restore()
    elif kind == "split":
        first, second = SPLIT_PALETTES.get(fx["palette"], SPLIT_PALETTES["cyan_magenta"])
        offset = _shift(fx)
        painter.fillPath(path.translated(-offset), QColor(first))
        painter.fillPath(path.translated(offset), QColor(second))
    elif kind == "neon":
        color = effect_color(fx, item)
        intensity = max(0.0, min(100.0, float(fx["intensity"])))
        halo = QColor(color)
        halo.setAlphaF(min(1.0, 0.35 + intensity / 130))
        stroker = QPainterPathStroker()
        stroker.setWidth(6)
        _blurred(painter, item, stroker.createStroke(path), halo, 8 + intensity * 0.3, tag=f"neon{intensity}")
        tint = QColor(color)
        tint.setAlphaF(0.2)
        painter.fillPath(path, tint)
        painter.strokePath(path, _outline_pen(item, color, 5))
        painter.strokePath(path, _outline_pen(item, color.lighter(165), 1.8))
        return path
    elif kind == "hollow":
        pen = _outline_pen(item, base, float(fx["thickness"]))
        pen.setBrush(fill)
        painter.strokePath(path, pen)
        return path
    elif kind == "splice":
        color = effect_color(fx, item, base.lighter(150))
        painter.fillPath(path.translated(_shift(fx)), color)
        pen = _outline_pen(item, base, float(fx["thickness"]))
        pen.setBrush(fill)
        painter.strokePath(path, pen)
        return path
    painter.fillPath(path, fill)
    if outline > 0:
        painter.strokePath(path, _outline_pen(item, QColor(item.get("outline_color") or "#2B2E34"), outline))
    return path


# ----- pens ---------------------------------------------------------------------------------
def paint_stroke(painter, item, path=None):
    """A pen line, drawn the way its pen draws. `path`: its line, when that is already made."""
    tool = item.get("tool", "pen")
    color = QColor(item.get("color", "#334155"))
    thickness = max(.5, float(item.get("thickness", 3)))
    round_pen = QPen(color, thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    if tool in SHAPED:
        painter.save()
        painter.translate(item["x"], item["y"])
        outline, size = saved_outline(item, thickness)
        painter.scale(size, size)
        painter.fillPath(outline, color)
        painter.restore()
        return
    path = vector_path(item) if path is None else path
    if tool == "pencil":
        soft = QColor(color)
        soft.setAlphaF(soft.alphaF() * .6)
        painter.strokePath(path, QPen(soft, thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        # Graphite grain: a dotted brush over the soft core.
        grain = QPen(QBrush(color, Qt.BrushStyle.Dense4Pattern), thickness * 1.1, Qt.PenStyle.SolidLine,
                     Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.strokePath(path, grain)
        return
    if tool == "highlighter":
        # Real highlighter ink darkens what is under it instead of veiling it, so text stays readable.
        painter.save()
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        painter.strokePath(path, QPen(color, thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                      Qt.PenJoinStyle.RoundJoin))
        painter.restore()
        return
    if tool == "marker":
        ink = QColor(color)
        ink.setAlphaF(ink.alphaF() * .88)
        painter.strokePath(path, QPen(ink, thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.BevelJoin))
        return
    pattern = {"Dotted": [.05, 2.8], "Dashed": [4, 2.8]}.get(item.get("dash"))
    if pattern:
        round_pen.setDashPattern(pattern)
    painter.strokePath(path, round_pen)


def vector_hit(item, x, y, tolerance=8):
    if item["type"] == "stroke":
        turn = item_turn(item)
        if turn is not None:
            x, y = turn.inverted()[0].map(QPointF(x, y)).toTuple()
    path = vector_path(item)
    if item["type"] == "shape":
        if item.get("shape") in ("icon", "formula"):
            path = QPainterPath()             # taken hold of anywhere: its lines alone are hard to meet
            path.addRect(QRectF(item["x"], item["y"], item["w"], item["h"]))
        return path.contains(QPointF(x,y))
    stroker = QPainterPathStroker()
    stroker.setWidth(item.get("thickness", 3) + tolerance)
    return stroker.createStroke(path).contains(QPointF(x,y))


def motion_item(item):
    return item.get("type")=="image" and Path(item.get("path","")).suffix.lower() in MOTION_SUFFIXES


def playback_mode():
    combo = ChoiceBox()
    for key in ("Start automatically","Start manually"):
        combo.addItem(msg(key))
        combo.setItemData(combo.count()-1,key,Qt.UserRole+1)
    set_caption(combo,"setAccessibleName",msg("Playback start"))
    set_caption(combo,"setToolTip",msg("Playback start"))
    return combo


def text_weight(item):
    base = int(item.get("font_weight",400))
    return QFont.Weight(max(1,min(1000,base+(300 if item.get("bold") else 0))))


def glyph_outline(item,scale=1.0,alpha=1.0):
    width = item.get("outline_width",0)*scale
    if width<=0:
        return QPen(Qt.NoPen)
    color = QColor(item.get("outline_color","#2a2d31"))
    color.setAlphaF(alpha)
    return QPen(color,width,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)


def resolved_text_alignment(item):
    alignment = item.get("alignment", "center")
    if alignment == "auto":
        return "center"
    return alignment


# Slide transitions. The keys are stored per slide; labels are UI message keys.
TRANSITIONS = {"none": "None", "morph": "Morph", "fade": "Fade", "slide": "Slide left", "push": "Push",
               "cover": "Slide in", "uncover": "Slide right", "zoom": "Zoom", "map": "Map",
               "cube": "Cube", "page": "Page turn", "shatter": "Shatter", "flash": "Light burst", "gallery": "Gallery"}
from app.slide_changes import MS as _SIMPLE_MS, NAMES as _SIMPLE, NEEDS_NEW as _SIMPLE_NEW, USUAL as _SIMPLE_USUAL     # noqa: E402
# The everyday ones first, those of Shine Up Pro at the end.
TRANSITIONS = {**{key: TRANSITIONS[key] for key in ("none", "morph", "fade", "slide", "push", "cover", "uncover")}, **_SIMPLE,
               **{key: TRANSITIONS[key] for key in ("zoom", "map", "cube", "page", "shatter", "flash", "gallery")}}
# Styles that also draw the incoming slide on the moving layer.
_NEEDS_NEW = {"push", "cover", "uncover", "zoom", "cube", "gallery"} | _SIMPLE_NEW
_ON_NEW = {"fade", "slide", "page", "shatter", "flash"} | (set(_SIMPLE) - _SIMPLE_NEW)      # drawn over the incoming slide
_TURNING = {"cube", "page", "shatter", "gallery", "card"}            # every pixel is turned or bent
FRAME_MS = 11                                # what drawing one frame may take, for 60 a second with the window's own work
_EPIC = {"cube": 900, "page": 950, "shatter": 1000, "flash": 760, "gallery": 820}


MORPH_MOST = 2560                            # pixels across: on a 4K screen flowing comes before the last sharpness


class _TransitionLayer(QWidget):
    """Draws the change from the old picture of a widget to the new one, frame by frame."""

    def __init__(self, widget, style, old):
        super().__init__(widget)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.style, self.old, self.new, self.t, self.solid = style, old, None, 0.0, False
        self.flight = self.morph = self.where = self.held = None
        self.quality, self.buffer, self.pair = 1.0, None, None
        self.zoom = None                        # (the slide's place, the picture's place on it, outwards?): see app/slide_zoom.py
        self.field = None                       # the slide's place, where the view has nothing beside the slide
        self.setGeometry(widget.rect())

    def ready(self, new):
        """The incoming picture is there. Two full pictures cover everything below: Qt then leaves out drawing the
        window underneath in every frame, which took longer than the change itself on a 4K board."""
        self.new = new
        whole = not self.old.hasAlphaChannel() and not new.hasAlphaChannel()
        self.solid = whole and self.style in _ON_NEW
        if self.style in _TURNING:              # full HD is enough for what turns; on a 4K board more only made it jerk
            self.quality = min(1.0, 1920 / max(1, self.width() * self.devicePixelRatioF()))
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, whole and self.style != "map")

    def set_progress(self, value):
        self.t = float(value)
        self.update()

    def paint_morph(self, painter):
        """The slide's own part, made in the screen's pixels; what is beside the slide stays."""
        ratio = self.devicePixelRatioF()
        across, down = round(self.where.width() * ratio), round(self.where.height() * ratio)
        least = min(1.0, MORPH_MOST / max(across, down, 1))
        if self.t < .98:                        # almost still at the end: all its sharpness again
            least = min(least, max(self.quality, .6))
        image = self.canvas_of(across * least, down * least)
        inner = QPainter(image)
        self.morph.paint(inner, self.t, QRectF(image.rect()))
        inner.end()
        if self.where != QRectF(self.rect()):
            painter.drawPixmap(QRectF(self.rect()), self.new, QRectF(self.new.rect()))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, least < 1)
        painter.drawImage(self.where, image, QRectF(image.rect()))

    def canvas_of(self, width, height):
        """One picture used again in every frame: a new one of this size cost several milliseconds each time."""
        size = QSize(max(1, round(width)), max(1, round(height)))
        if self.buffer is None or self.buffer.size() != size:
            self.buffer = QImage(size, QImage.Format.Format_RGB32)
        return self.buffer

    def paint_small(self, painter):
        """The turning styles on a computer that cannot keep up: drawn smaller while they move, then enlarged."""
        ratio = self.devicePixelRatioF() * self.quality
        image = self.canvas_of(self.width() * ratio, self.height() * ratio)
        inner = QPainter(image)
        inner.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        whole = QRectF(image.rect())
        if self.pair is None:                   # both slides once at this size: turning a 4K picture takes far longer
            self.pair = [picture.scaled(image.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation) for picture in (self.old, self.new)]
            for picture in self.pair:
                picture.setDevicePixelRatio(1)
        old, new = self.pair
        if self.solid:
            inner.drawPixmap(whole, new, QRectF(new.rect()))
        paint_transition(inner, self.style, self.t, old, new, whole)
        inner.end()
        painter.drawImage(QRectF(self.rect()), image, whole)

    def paintEvent(self, event):
        began = time.perf_counter()
        self.paint_frame()
        if self.style == "morph" or self.style in _TURNING:
            took = (time.perf_counter() - began) * 1000
            least = .6 if self.style == "morph" else min(.6, 1280 / max(1, self.width() * self.devicePixelRatioF()))
            if took > FRAME_MS and self.quality > least:       # keeps the next frames flowing
                self.quality = max(least, self.quality * max(.7, math.sqrt(FRAME_MS / took)))

    def paint_frame(self):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.zoom is not None and self.new is not None:
            from app.slide_zoom import paint
            paint(painter, self.t, self.old, self.new, QRectF(self.rect()), *self.zoom)
            painter.end()
            return
        if self.field is not None:
            painter.setClipRect(self.field)
            if self.style == "map" and self.flight is not None:
                painter.translate(self.field.topLeft())
                self.flight.paint(painter, self.t)
            else:
                paint_transition(painter, self.style, self.t, self.old, self.new, self.field)
            painter.end()
            return
        if self.style in _TURNING and self.quality < 1 and self.new is not None \
                and not self.old.hasAlphaChannel() and not self.new.hasAlphaChannel():
            self.paint_small(painter)
            painter.end()
            return
        if self.solid and (self.style != "slide" or self.t > 0):
            painter.drawPixmap(QRectF(self.rect()), self.new, QRectF(self.new.rect()))
        if self.style == "morph" and self.morph is not None:
            self.paint_morph(painter)
        elif self.style == "map" and self.flight is not None:
            self.flight.paint(painter, self.t)
        else:
            paint_transition(painter, self.style, self.t, self.old, self.new, QRectF(self.rect()))
        painter.end()


def transition_timing(style):
    """(milliseconds, easing curve) of a slide transition, in the show and in a video alike."""
    if style == "morph":
        return 900, QEasingCurve.Type.InOutCubic
    if style in _EPIC:
        return _EPIC[style], QEasingCurve.Type.InOutCubic
    if style in _SIMPLE:
        return _SIMPLE_MS.get(style, _SIMPLE_USUAL), QEasingCurve.Type.InOutCubic if style in ("rise", "card", "doors", "comb") else QEasingCurve.Type.InOutSine
    return (320 if style in ("fade", "slide") else 480,
            QEasingCurve.Type.OutCubic if style in ("fade", "slide", "zoom") else QEasingCurve.Type.InOutCubic)


def paint_transition(painter, style, t, old, new, rect):
    """One frame of a transition at progress t (0..1), over the incoming slide already drawn.

    old and new are QPixmap or QImage pictures of the outgoing and incoming slide, the size of
    rect; new may be None while it is not ready yet. Fade and slide draw only the outgoing slide,
    moving away from the incoming one underneath."""
    def draw(target, picture):
        if isinstance(picture, QImage):
            painter.drawImage(target, picture, QRectF(picture.rect()))
        else:
            painter.drawPixmap(target, picture, QRectF(picture.rect()))

    w = rect.width()
    dots = painter.device().devicePixelRatio() if painter.device() is not None else 1.0

    def at(x):
        # On whole pixels of the screen: copied instead of blended between two, which is faster and stays sharp.
        return QRectF(round((rect.x() + x) * dots) / dots, rect.y(), rect.width(), rect.height())
    style = style if (new is not None or style not in _NEEDS_NEW) else "hold"
    if style == "fade":
        painter.save()
        painter.setOpacity(1.0 - t)
        draw(at(0), old)
        painter.restore()
    elif style == "slide":
        draw(at(-t * w), old)
    elif style == "push":
        draw(at(-t * w), old)
        draw(at(w - t * w), new)
    elif style == "cover":
        draw(at(0), old)
        draw(at(w - t * w), new)
    elif style == "uncover":
        draw(at(0), new)
        draw(at(t * w), old)
    elif style == "zoom":
        draw(at(0), old)
        scale = 0.82 + 0.18 * t
        target = QRectF(QPointF(0, 0), QSizeF(rect.width() * scale, rect.height() * scale))
        target.moveCenter(rect.center())
        painter.save()
        painter.setOpacity(t)
        draw(target, new)
        painter.restore()
    elif style in _EPIC:
        _paint_epic(painter, style, t, old, new, rect, draw)
    elif style in _SIMPLE:
        from app.slide_changes import paint
        paint(painter, style, t, old, new, rect, draw)
    else:
        draw(at(0), old)


def _quad(points):
    from PySide6.QtGui import QPolygonF
    return QPolygonF([QPointF(*p) for p in points])


def _draw_on(painter, picture, draw, quad, shade=0.0):
    """A picture laid onto a four-cornered shape (in perspective), darkened by `shade` (0..1)."""
    size = picture.size()
    source = _quad(((0, 0), (size.width(), 0), (size.width(), size.height()), (0, size.height())))
    transform = QTransform()
    if not QTransform.quadToQuad(source, quad, transform):
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setTransform(transform, True)
    draw(QRectF(0, 0, size.width(), size.height()), picture)
    if shade > 0:
        painter.fillRect(QRectF(0, 0, size.width(), size.height()), QColor(0, 0, 0, round(255 * min(.85, shade))))
    painter.restore()


def _paint_epic(painter, style, t, old, new, rect, draw):
    """The Pro transitions: a turning cube, a page turned over, the slide shattering, a burst of light
    and a gallery that slides the next picture in."""
    x0, y0, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    cx, cy = x0 + w / 2, y0 + h / 2
    if style == "cube":
        painter.fillRect(rect, QColor("#000000"))
        a = math.radians(90 * t)
        half, depth = w / 2, w * 2.2

        def project(x, z):
            # Turn about the cube's upright axis, then look at it from `depth` in front of the old face.
            rx = x * math.cos(a) + z * math.sin(a)
            rz = -x * math.sin(a) + z * math.cos(a)
            f = depth / (depth + rz + half)
            return cx + rx * f, f

        def face(picture, x1, z1, x2, z2, shade):
            (px1, f1), (px2, f2) = project(x1, z1), project(x2, z2)
            if px2 - px1 > .5:          # a face turned away from us is not drawn
                _draw_on(painter, picture, draw, _quad(((px1, cy - h / 2 * f1), (px2, cy - h / 2 * f2),
                                                        (px2, cy + h / 2 * f2), (px1, cy + h / 2 * f1))), shade)
        face(old, -half, -half, half, -half, .6 * t)
        face(new, half, -half, half, half, .6 * (1 - t))
    elif style == "page":
        fold = w * (1 - t) * 1.0
        flap = min(w - fold, fold)
        painter.save()
        painter.setClipRect(QRectF(x0, y0, fold, h))
        draw(rect, old)
        painter.restore()
        if fold > 1:
            from PySide6.QtGui import QLinearGradient
            # The shadow the page throws on the slide underneath.
            shadow = QLinearGradient(x0 + fold, 0, x0 + fold + 40, 0)
            shadow.setColorAt(0, QColor(0, 0, 0, round(110 * (1 - t))))
            shadow.setColorAt(1, QColor(0, 0, 0, 0))
            painter.fillRect(QRectF(x0 + fold, y0, 40, h), shadow)
            # The back of the turned part, mirrored over the fold.
            painter.save()
            painter.setClipRect(QRectF(x0 + fold - flap, y0, flap, h))
            mirror = QTransform(-1, 0, 0, 1, 2 * (x0 + fold), 0)
            painter.setTransform(mirror, True)
            draw(rect, old)
            painter.restore()
            back = QLinearGradient(x0 + fold - flap, 0, x0 + fold, 0)
            back.setColorAt(0, QColor(255, 255, 255))
            back.setColorAt(.85, QColor(238, 240, 244))
            back.setColorAt(1, QColor(196, 202, 212))
            painter.fillRect(QRectF(x0 + fold - flap, y0, flap, h), back)
    elif style == "shatter":
        cols, rows = 8, 5
        tw, th = w / cols, h / rows
        size = old.size()
        sx, sy = size.width() / w, size.height() / h
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for row in range(rows):
            for col in range(cols):
                seed = (row * 7919 + col * 104729) % 1000 / 1000
                start = .35 * seed
                p = max(0.0, min(1.0, (t - start) / (1 - start)))
                if p >= 1:
                    continue
                ex = (col + .5) / cols - .5
                ey = (row + .5) / rows - .5
                piece = QRectF(-tw / 2 - .6, -th / 2 - .6, tw + 1.2, th + 1.2)     # a hair larger: no seams
                painter.save()
                painter.translate(x0 + (col + .5) * tw + ex * w * .9 * p * p, y0 + (row + .5) * th + ey * h * .9 * p * p + h * .35 * p * p)
                painter.rotate((seed - .5) * 160 * p)
                painter.scale(1 - .5 * p, 1 - .5 * p)
                painter.setOpacity(1 - p)
                source = QRectF(col * tw * sx, row * th * sy, tw * sx, th * sy)
                if isinstance(old, QImage):
                    painter.drawImage(piece, old, source)
                else:
                    painter.drawPixmap(piece, old, source)
                painter.restore()
        painter.restore()
    elif style == "flash":
        from PySide6.QtGui import QRadialGradient
        if t < .5:
            draw(rect, old)
        glow = 1 - abs(t - .5) * 2
        burst = QRadialGradient(QPointF(cx, cy), max(w, h) * (.3 + .7 * glow))
        burst.setColorAt(0, QColor(255, 255, 255, round(255 * glow)))
        burst.setColorAt(.6, QColor(255, 250, 235, round(230 * glow)))
        burst.setColorAt(1, QColor(255, 255, 255, round(150 * glow)))
        painter.fillRect(rect, burst)
    elif style == "gallery":
        painter.fillRect(rect, QColor("#0b0c10"))
        gap = w * .06
        scale = 1 - .22 * math.sin(math.pi * t)
        sw, sh = w * scale, h * scale
        top = cy - sh / 2
        shift = (sw + gap) * t
        _draw_on(painter, old, draw, _quad(((cx - sw / 2 - shift, top), (cx + sw / 2 - shift, top),
                                            (cx + sw / 2 - shift, top + sh), (cx - sw / 2 - shift, top + sh))))
        left = cx + sw / 2 + gap - shift
        _draw_on(painter, new, draw, _quad(((left, top), (left + sw, top), (left + sw, top + sh), (left, top + sh))))


def _bare(widget):
    """What the widget shows, without the live captions: they stay in front of the change."""
    from PySide6.QtWidgets import QWidget
    captions = widget.findChild(QWidget, "captionBar")
    bare = getattr(widget, "bare", False)
    if type(widget) is QLabel or bare or hasattr(widget, "frame") and widget.frame is None:   # its picture is there already; only a bare view has nothing beside the slide
        shown = widget.pixmap()
        others = any(not child.isHidden() and child is not captions
                     for child in widget.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly))
        if not shown.isNull() and not shown.hasAlphaChannel() and not others:
            ratio = widget.devicePixelRatioF()
            size = QSize(round(widget.width() * ratio), round(widget.height() * ratio))
            if shown.size() == size:
                return QPixmap(shown)
            whole = QPixmap(size)
            whole.fill(QColor(0, 0, 0, 0) if bare else QColor("#000000"))
            painter = QPainter(whole)
            painter.drawPixmap(QRectF((size.width() - shown.width()) // 2, (size.height() - shown.height()) // 2,
                                      shown.width(), shown.height()), shown, QRectF(shown.rect()))
            painter.end()
            whole.setDevicePixelRatio(ratio)
            return whole
    if captions is None or captions.isHidden():
        return widget.grab()
    captions.hide()
    picture = widget.grab()
    captions.show()
    return picture


def _captions_first(widget):
    from PySide6.QtWidgets import QWidget
    captions = widget.findChild(QWidget, "captionBar")
    if captions is not None:
        captions.raise_()


def transition_overlay(widget, style, atlas=None, morph=None, entrances=None, zoom=None):
    """Animate from what the widget shows now to what it shows after this call returns.

    Call it right before the widget changes its picture: the old picture is taken now and the
    new one on the next turn of the event loop, then a layer on top plays the change.

    The map transition needs the whole deck: atlas is (count, from, to, picture) with picture(i) giving
    slide i's picture. Without it, or between a slide and itself, the map transition zooms instead.

    morph is an app.morph.ShowMorph made from the slide shown now; without it the morph transition fades.

    zoom is (a function giving the slide's place in the widget, the picture's place on the slide, outwards?): the view flies
    into a slide zoom or out of it, whatever `style` is.

    entrances is the animation that brings the new slide's objects in: it starts when the slide has arrived.
    Both at once drew the whole slide again in every frame of the change."""
    previous = getattr(widget, "_transition_layer", None)
    if previous:
        previous.hide()
        previous.deleteLater()
        widget._transition_layer = None
    if zoom is not None:
        style, morph = "zoom", None
    if style not in TRANSITIONS or style == "none" or not widget.isVisible() or widget.width() < 2:
        if previous and entrances is not None and entrances.state() == entrances.State.Paused:
            entrances.resume()           # they were waiting for the change that has just been cut short
        return
    flying = None
    if style == "map":
        if atlas and atlas[0] > 1 and 0 <= atlas[1] < atlas[0] and 0 <= atlas[2] < atlas[0] and atlas[1] != atlas[2]:
            style, flying = "hold", atlas       # until the flight is ready the old picture stays put
        else:
            style = "zoom"
    if style == "morph":
        style = "hold" if morph is not None else "fade"
    bare = getattr(widget, "bare", False)
    slide = QPixmap(widget.pixmap()) if bare else None
    layer = _TransitionLayer(widget, style, _bare(widget))
    widget._transition_layer = layer
    layer.show()
    layer.raise_()
    _captions_first(widget)

    def begin():
        if getattr(widget, "_transition_layer", None) is not layer:
            return
        layer.hide()
        layer.ready(_bare(widget))
        layer.setGeometry(widget.rect())
        if morph is not None:
            layer.style = "morph" if morph.meet(layer) else "fade"
        duration, curve = transition_timing(layer.style)
        if zoom is not None:
            from app.slide_zoom import CURVE, MS
            layer.zoom, duration, curve = (zoom[0](), *zoom[1:]), MS, CURVE
        if layer.style == "morph":
            duration = morph.ms
        elif zoom is None and bare and not slide.isNull() and slide.size() == widget.pixmap().size() \
                and slide.devicePixelRatio() == widget.pixmap().devicePixelRatio():
            # Only the slide itself moves: a page turned or a cube must not cover the panel beside it.
            layer.old, layer.new, layer.field = slide, QPixmap(widget.pixmap()), widget.picture_place()
        if flying:
            from app.deck_map import MapFlight, flight_time
            count, src, dst, picture = flying
            try:
                room = widget.size() if layer.field is None else layer.field.size().toSize()
                layer.flight = MapFlight(room, count, src, dst, layer.old, layer.new, picture)
                layer.style = "map"
                duration = flight_time(count, src, dst)
            except Exception:                   # a slide that cannot be drawn: zoom as before
                layer.style = "zoom"
        if layer.field is None:
            layer.ready(layer.new)           # the style is settled now
        if entrances is not None and entrances.state() == entrances.State.Running:
            entrances.pause()
        layer.show()
        layer.raise_()
        _captions_first(widget)
        animation = QVariantAnimation(layer)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(duration)
        animation.setEasingCurve(QEasingCurve.Type.InOutSine if flying else curve)
        animation.valueChanged.connect(layer.set_progress)

        def finish():
            if getattr(widget, "_transition_layer", None) is layer:
                widget._transition_layer = None
            if morph is not None:
                morph.over()
            if entrances is not None and entrances.state() == entrances.State.Paused:
                ready = getattr(entrances.parent(), "get_ready", None)
                if ready is not None:
                    ready()              # the pictures the entrances move, before their clock goes on
                entrances.resume()
            layer.hide()
            layer.deleteLater()
        animation.finished.connect(finish)
        animation.start()
    QTimer.singleShot(0, begin)


# ---------------------------------------------------------------------------
# Interface icons: one outline family drawn on a 24-unit grid, so every
# navigation and header symbol shares the same stroke, corners and weight.

def _ui_icon_path(kind):
    path = QPainterPath()
    fills = QPainterPath()

    def rounded(x, y, w, h, r):
        path.addRoundedRect(QRectF(x, y, w, h), r, r)

    def line(*points):
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)

    if kind == "home":
        line((3.5, 11), (12, 4), (20.5, 11))
        path.moveTo(5.5, 9.5)
        path.lineTo(5.5, 18.5)
        path.quadTo(5.5, 20.5, 7.5, 20.5)
        path.lineTo(16.5, 20.5)
        path.quadTo(18.5, 20.5, 18.5, 18.5)
        path.lineTo(18.5, 9.5)
        path.moveTo(10, 20.5)
        path.lineTo(10, 15.5)
        path.quadTo(10, 14.5, 11, 14.5)
        path.lineTo(13, 14.5)
        path.quadTo(14, 14.5, 14, 15.5)
        path.lineTo(14, 20.5)
    elif kind == "presentations":
        for x, y in ((3.5, 3.5), (13.5, 3.5), (3.5, 13.5), (13.5, 13.5)):
            rounded(x, y, 7, 7, 2)
    elif kind == "launch":
        rounded(3, 4, 18, 12, 2.2)
        line((12, 16), (12, 19.5))
        line((8, 20.5), (16, 20.5))
        triangle = QPainterPath(QPointF(10.6, 7.6))
        triangle.lineTo(14.6, 10)
        triangle.lineTo(10.6, 12.4)
        triangle.closeSubpath()
        fills.addPath(triangle)
    elif kind == "files":
        path.moveTo(3.5, 8)
        path.lineTo(3.5, 6.5)
        path.quadTo(3.5, 4.5, 5.5, 4.5)
        path.lineTo(9.2, 4.5)
        path.lineTo(11.4, 7)
        path.lineTo(18.5, 7)
        path.quadTo(20.5, 7, 20.5, 9)
        path.lineTo(20.5, 17.5)
        path.quadTo(20.5, 19.5, 18.5, 19.5)
        path.lineTo(5.5, 19.5)
        path.quadTo(3.5, 19.5, 3.5, 17.5)
        path.closeSubpath()
        line((3.5, 10), (20.5, 10))
    elif kind == "bin":
        line((4, 7), (20, 7))
        path.moveTo(9.5, 7)
        path.lineTo(9.5, 5)
        path.quadTo(9.5, 4, 10.5, 4)
        path.lineTo(13.5, 4)
        path.quadTo(14.5, 4, 14.5, 5)
        path.lineTo(14.5, 7)
        path.moveTo(6, 7)
        path.lineTo(7, 18.8)
        path.quadTo(7.15, 20.5, 8.8, 20.5)
        path.lineTo(15.2, 20.5)
        path.quadTo(16.85, 20.5, 17, 18.8)
        path.lineTo(18, 7)
        line((10, 11), (10, 16.5))
        line((14, 11), (14, 16.5))
    elif kind == "settings":
        teeth, inner, outer = 8, 7.0, 9.4
        points = []
        for tooth in range(teeth):
            centre = tooth * 360 / teeth
            for angle, radius in ((centre - 22.5, inner), (centre - 12, inner), (centre - 7, outer),
                                  (centre + 7, outer), (centre + 12, inner)):
                rad = math.radians(angle)
                points.append(QPointF(12 + radius * math.cos(rad), 12 + radius * math.sin(rad)))
        path.moveTo(points[0])
        for point in points[1:]:
            path.lineTo(point)
        path.closeSubpath()
        path.addEllipse(QPointF(12, 12), 3, 3)
    elif kind == "market":
        # A shopping bag with its handle.
        line((5.5, 8), (18.5, 8), (19.8, 20), (4.2, 20), (5.5, 8))
        path.moveTo(8.8, 11)
        path.lineTo(8.8, 7.2)
        path.cubicTo(8.8, 3, 15.2, 3, 15.2, 7.2)
        path.lineTo(15.2, 11)
    elif kind == "user":
        path.addEllipse(QPointF(12, 8), 4, 4)
        path.moveTo(4.5, 20)
        path.cubicTo(5, 13.6, 19, 13.6, 19.5, 20)
    elif kind == "shield":
        path.moveTo(12, 3.5)
        path.cubicTo(14.5, 5.4, 17, 6.2, 19.5, 6.4)
        path.cubicTo(19.8, 13.4, 17.2, 18, 12, 20.6)
        path.cubicTo(6.8, 18, 4.2, 13.4, 4.5, 6.4)
        path.cubicTo(7, 6.2, 9.5, 5.4, 12, 3.5)
    elif kind == "film":
        rounded(3.5, 5, 17, 14, 2)
        line((10, 9), (15, 12), (10, 15), (10, 9))
    elif kind == "gem":
        line((7.5, 4.5), (16.5, 4.5), (20.5, 9.5), (12, 20), (3.5, 9.5), (7.5, 4.5))
        line((3.5, 9.5), (20.5, 9.5))
    elif kind == "contrast":
        # Light and dark: a circle with one half filled.
        path.addEllipse(QPointF(12, 12), 8.5, 8.5)
        fills.moveTo(12, 3.5)
        fills.arcTo(QRectF(3.5, 3.5, 17, 17), 90, -180)
        fills.closeSubpath()
    elif kind == "pencil":
        line((4, 20), (5, 15.5), (16, 4.5), (19.5, 8), (8.5, 19), (4, 20))
        line((13.5, 7), (17, 10.5))
    elif kind == "more":
        for x in (6, 12, 18):
            fills.addEllipse(QPointF(x, 12), 1.6, 1.6)
    elif kind == "import":
        # A tray with an arrow coming down into it.
        line((12, 3.5), (12, 14.5))
        line((7.5, 10), (12, 14.5), (16.5, 10))
        line((4, 14), (4, 19.5), (20, 19.5), (20, 14))
    elif kind == "forward":
        line((5, 12), (19, 12))
        line((13, 6), (19, 12), (13, 18))
    elif kind == "back":
        line((19, 12), (5, 12))
        line((11, 6), (5, 12), (11, 18))
    elif kind == "play":
        triangle = QPainterPath(QPointF(7, 4.5))
        triangle.lineTo(19.5, 12)
        triangle.lineTo(7, 19.5)
        triangle.closeSubpath()
        fills.addPath(triangle)
    elif kind == "plus":
        line((12, 5), (12, 19))
        line((5, 12), (19, 12))
    elif kind == "search":
        path.addEllipse(QPointF(10.5, 10.5), 6, 6)
        line((15, 15), (20, 20))
    elif kind == "screens":
        rounded(2.5, 5, 13, 9, 1.8)
        rounded(9.5, 10, 12, 8.5, 1.8)
    elif kind == "slides":
        rounded(3, 5.5, 14, 10, 2)
        path.moveTo(7, 19)
        path.lineTo(19, 19)
        path.quadTo(21, 19, 21, 17)
        path.lineTo(21, 9)
    elif kind == "pin":
        # A push pin, leaning a little: round head, short collar, needle.
        path.moveTo(9, 3.5)
        path.lineTo(15, 3.5)
        line((15, 3.5), (14, 9.5), (17.5, 13.5), (6.5, 13.5), (10, 9.5), (9, 3.5))
        line((12, 13.5), (12, 20.5))
    elif kind == "new-file":
        path.moveTo(13.5, 3.5)
        path.lineTo(7, 3.5)
        path.quadTo(5, 3.5, 5, 5.5)
        path.lineTo(5, 18.5)
        path.quadTo(5, 20.5, 7, 20.5)
        path.lineTo(17, 20.5)
        path.quadTo(19, 20.5, 19, 18.5)
        path.lineTo(19, 9)
        path.closeSubpath()
        line((13.5, 3.5), (13.5, 9), (19, 9))
        line((12, 12), (12, 17.5))
        line((9.25, 14.75), (14.75, 14.75))
    elif kind == "template":
        rounded(3.5, 4, 17, 16, 2.2)
        line((3.5, 9), (20.5, 9))
        line((10, 9), (10, 20))
    elif kind == "monitor":
        rounded(3, 4, 18, 12.5, 2.2)
        line((12, 16.5), (12, 20))
        line((8, 20.5), (16, 20.5))
    elif kind == "sound":
        path.moveTo(4, 9.5)
        path.lineTo(7.5, 9.5)
        path.lineTo(12, 5.5)
        path.lineTo(12, 18.5)
        path.lineTo(7.5, 14.5)
        path.lineTo(4, 14.5)
        path.closeSubpath()
        path.moveTo(15.5, 9)
        path.quadTo(17.5, 12, 15.5, 15)
        path.moveTo(18, 6.5)
        path.quadTo(22, 12, 18, 17.5)
    elif kind == "slide-plus":
        rounded(3, 5, 18, 13, 2.2)
        line((12, 8.5), (12, 14.5))
        line((9, 11.5), (15, 11.5))
    elif kind == "save":
        path.moveTo(5.5, 4)
        path.lineTo(15.5, 4)
        path.lineTo(20, 8.5)
        path.lineTo(20, 18)
        path.quadTo(20, 20, 18, 20)
        path.lineTo(6, 20)
        path.quadTo(4, 20, 4, 18)
        path.lineTo(4, 5.5)
        path.quadTo(4, 4, 5.5, 4)
        line((8, 4), (8, 8.5), (14.5, 8.5), (14.5, 4))
        rounded(7.5, 13, 9, 7, 1)
    elif kind == "history":
        path.addEllipse(QPointF(12, 12), 8.5, 8.5)
        line((12, 7.5), (12, 12), (15.5, 14))
    elif kind == "text-lines":
        # A big letter, and lines of text beside and under it.
        line((4, 5), (11, 5))
        line((7.5, 5), (7.5, 12.5))
        line((15, 7), (20, 7))
        line((15, 12), (20, 12))
        line((4, 17), (20, 17))
    elif kind == "chevron-left":
        line((14.5, 6), (8.5, 12), (14.5, 18))
    elif kind == "chevron-right":
        line((9.5, 6), (15.5, 12), (9.5, 18))
    elif kind == "close":
        line((6.5, 6.5), (17.5, 17.5))
        line((17.5, 6.5), (6.5, 17.5))
    elif kind == "close-others":
        rounded(3.5, 7.5, 13, 13, 2.2)
        path.moveTo(7.5, 3.5)
        path.lineTo(18.5, 3.5)
        path.quadTo(20.5, 3.5, 20.5, 5.5)
        path.lineTo(20.5, 16.5)
        line((7.5, 11.5), (12.5, 16.5))
        line((12.5, 11.5), (7.5, 16.5))
    elif kind == "reopen":
        path.moveTo(5.2, 9)
        path.arcTo(QRectF(4, 4, 16, 16), 160, -300)
        line((4.5, 4.5), (5, 9.5), (9.8, 8.6))
    elif kind == "center":
        rounded(3, 4.5, 18, 15, 2.2)
        path.addEllipse(QPointF(12, 12), 2.6, 2.6)
    elif kind == "window":
        rounded(3, 4.5, 18, 15, 2.2)
        line((3, 8.5), (21, 8.5))
    elif kind == "fullscreen":
        line((4, 9), (4, 4), (9, 4))
        line((15, 4), (20, 4), (20, 9))
        line((20, 15), (20, 20), (15, 20))
        line((9, 20), (4, 20), (4, 15))
    elif kind == "help":
        path.addEllipse(QPointF(12, 12), 8.5, 8.5)
        path.moveTo(9.6, 9.6)
        path.cubicTo(9.6, 6.6, 14.6, 6.6, 14.6, 9.6)
        path.cubicTo(14.6, 11.6, 12, 11.6, 12, 13.8)
        fills.addEllipse(QPointF(12, 16.9), 1.15, 1.15)
    elif kind == "info":
        path.addEllipse(QPointF(12, 12), 8.5, 8.5)
        line((12, 11), (12, 16.5))
        fills.addEllipse(QPointF(12, 7.9), 1.15, 1.15)
    elif kind == "feedback":
        # A speech bubble with a small heart: say what you think.
        path.moveTo(6, 4.5)
        path.lineTo(18, 4.5)
        path.quadTo(20.5, 4.5, 20.5, 7)
        path.lineTo(20.5, 14)
        path.quadTo(20.5, 16.5, 18, 16.5)
        path.lineTo(11, 16.5)
        path.lineTo(7, 20)
        path.lineTo(7, 16.5)
        path.lineTo(6, 16.5)
        path.quadTo(3.5, 16.5, 3.5, 14)
        path.lineTo(3.5, 7)
        path.quadTo(3.5, 4.5, 6, 4.5)
        path.closeSubpath()
        fills.moveTo(12, 13.6)
        fills.cubicTo(8.6, 11.2, 8.4, 8.2, 10.4, 8)
        fills.cubicTo(11.2, 7.9, 11.8, 8.4, 12, 9)
        fills.cubicTo(12.2, 8.4, 12.8, 7.9, 13.6, 8)
        fills.cubicTo(15.6, 8.2, 15.4, 11.2, 12, 13.6)
        fills.closeSubpath()
    elif kind == "refresh":
        path.moveTo(19.4, 10)
        path.arcTo(QRectF(4.5, 4.5, 15, 15), 15, 150)
        line((19.8, 4.8), (19.6, 10), (14.5, 9.6))
        path.moveTo(4.6, 14)
        path.arcTo(QRectF(4.5, 4.5, 15, 15), 195, 150)
        line((4.2, 19.2), (4.4, 14), (9.5, 14.4))
    elif kind == "power":
        line((12, 3.5), (12, 11.5))
        path.moveTo(7.2, 6.6)
        path.arcTo(QRectF(3.5, 4.5, 17, 17), 128, 284)
    elif kind == "confirm":
        rounded(3.5, 4, 17, 13, 2.2)
        line((8.5, 10.5), (11, 13), (15.8, 8))
        line((9, 20.5), (15, 20.5))
    return path, fills


def crisp_icon_size(size, ratio):
    """The logical size near `size` at which the 24-unit icon grid lands on whole screen pixels,
    or `size` itself when no such size is close (then the icon is scaled as usual)."""
    ratio = max(1.0, float(ratio))
    per_unit = max(1, round(size * ratio / 24))
    fitted = 24 * per_unit / ratio
    return fitted if 0.85 * size <= fitted <= 1.2 * size else size


def ui_icon_pixmap(kind, color, size=20, ratio=1.0, weight=1.7, crisp=False):
    """Paint one interface icon at `size` logical pixels for a screen with this pixel ratio.

    crisp: pick a size near `size` where one grid unit is a whole number of screen pixels, with a
    slightly lighter stroke, so lines sit on pixels instead of smearing across two."""
    ratio = max(1.0, float(ratio))
    if crisp:
        fitted = crisp_icon_size(size, ratio)
        if fitted != size:
            size, weight = fitted, 1.5
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    stroke, fills = _ui_icon_path(kind)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 24, size / 24)
    pen = QPen(QColor(color), weight)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(stroke)
    if not fills.isEmpty():
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawPath(fills)
    painter.end()
    return pixmap


def ui_icon(kind, color, size=20, ratio=1.0):
    return QIcon(ui_icon_pixmap(kind, color, size, ratio))

def draw_turn_handle(painter, centre, unit):
    """The turn handle: a white disc with a circular arrow, like a refresh sign."""
    painter.save()
    painter.setPen(QPen(QColor("#286BC5"), 1.2 * unit))
    painter.setBrush(QColor("#FFFFFF"))
    painter.drawEllipse(centre, 8.5 * unit, 8.5 * unit)
    _turn_arrow(painter, centre, 4.4 * unit, 1.5 * unit, QColor("#286BC5"))
    painter.restore()


def _turn_arrow(painter, centre, radius, width, color):
    """An open circle (300 degrees) ending in an arrow head, turning clockwise."""
    arc = QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius)
    painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawArc(arc, 120 * 16, 290 * 16)
    # The head sits where the arc ends (at 50 degrees), pointing along it.
    end = math.radians(50)
    tip = QPointF(centre.x() + radius * math.cos(end), centre.y() - radius * math.sin(end))
    along = QPointF(-math.sin(end), -math.cos(end))     # clockwise direction on screen
    side = QPointF(math.cos(end), -math.sin(end))
    size = width * 2.1
    head = QPolygonF([tip + along * size * 1.1,
                      tip - along * size * .35 + side * size,
                      tip - along * size * .35 - side * size])
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPolygon(head)


_TURN_CURSOR = []


def turn_cursor():
    """A circular arrow cursor for turning an object."""
    if not _TURN_CURSOR:
        pix = QPixmap(64, 64)
        pix.setDevicePixelRatio(2)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _turn_arrow(p, QPointF(16, 16), 9, 4.6, QColor("#FFFFFF"))
        _turn_arrow(p, QPointF(16, 16), 9, 2.2, QColor("#1F2937"))
        p.end()
        _TURN_CURSOR.append(QCursor(pix, 16, 16))
    return _TURN_CURSOR[0]
