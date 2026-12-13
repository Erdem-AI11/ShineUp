"""Tables on slides: the object, its drawing and the changes made to it.

A table is one slide object:
    {"type": "table", "x", "y", "w", "h",
     "rows": 3, "cols": 4, "cells": [["", ...], ...],        # text, row by row
     "col_widths": [.25, ...], "row_heights": [.33, ...],     # shares of w and h, each list sums to 1
     "fill": "#ffffff", "header": True, "header_fill": "#6f4f88",
     "border": "#9a9ea6", "border_width": 1,
     "cell_fills": {"1,2": "#ffeeaa"},                        # cells coloured on their own
     "cell_texts": {"0,1": "#e5484d"},                        # cells whose text has its own colour
     "text_chosen": True,          # the text colour was picked for the whole table: header too
     "font": 14, "font_family": "Segoe UI", "color": QColor (the text colour), "opacity": 100}
"""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPen, QTextOption

MAX_ROWS, MAX_COLS = 30, 12
PADDING = 6


def new_table(rows, cols, x, y, w, h):
    rows = max(1, min(MAX_ROWS, int(rows)))
    cols = max(1, min(MAX_COLS, int(cols)))
    return {"type": "table", "x": int(x), "y": int(y), "w": int(w), "h": int(h),
            "rows": rows, "cols": cols, "cells": [["" for _ in range(cols)] for _ in range(rows)],
            "col_widths": [1 / cols] * cols, "row_heights": [1 / rows] * rows,
            "fill": "#ffffff", "header": True, "header_fill": "#6f4f88",
            "border": "#9a9ea6", "border_width": 1, "cell_fills": {},
            "font": 14, "font_family": "Segoe UI", "color": QColor("#1f2328"), "opacity": 100}


def _shares(values, count):
    values = [max(0.0, float(v)) for v in (values or [])][:count]
    values += [None] * (count - len(values))
    known = [v for v in values if v]
    fill = (sum(known) / len(known)) if known else 1.0
    values = [v if v else fill for v in values]
    total = sum(values) or 1.0
    return [v / total for v in values]


def normalize(item):
    """Makes the table's lists agree with its rows and columns (after loading or importing)."""
    rows = max(1, min(MAX_ROWS, int(item.get("rows") or len(item.get("cells") or []) or 1)))
    cols = max(1, min(MAX_COLS, int(item.get("cols") or max((len(r) for r in item.get("cells") or [[]]), default=1) or 1)))
    cells = [list(map(str, row))[:cols] for row in (item.get("cells") or [])][:rows]
    for row in cells:
        row += [""] * (cols - len(row))
    cells += [["" for _ in range(cols)] for _ in range(rows - len(cells))]
    item.update(rows=rows, cols=cols, cells=cells,
                col_widths=_shares(item.get("col_widths"), cols),
                row_heights=_shares(item.get("row_heights"), rows))
    item.setdefault("cell_fills", {})
    item.setdefault("cell_texts", {})
    return item


def edges(item):
    """Left edges of the columns and top edges of the rows, in slide units, plus the far edges."""
    xs, ys = [float(item["x"])], [float(item["y"])]
    for share in item["col_widths"]:
        xs.append(xs[-1] + share * float(item["w"]))
    for share in item["row_heights"]:
        ys.append(ys[-1] + share * float(item["h"]))
    return xs, ys


def cell_rect(item, row, col):
    xs, ys = edges(item)
    return QRectF(xs[col], ys[row], xs[col + 1] - xs[col], ys[row + 1] - ys[row])


def cell_at(item, x, y):
    """(row, column) under a slide point, or None."""
    xs, ys = edges(item)
    if not (xs[0] <= x <= xs[-1] and ys[0] <= y <= ys[-1]):
        return None
    col = max(0, min(item["cols"] - 1, next((c for c in range(item["cols"]) if x < xs[c + 1]), item["cols"] - 1)))
    row = max(0, min(item["rows"] - 1, next((r for r in range(item["rows"]) if y < ys[r + 1]), item["rows"] - 1)))
    return row, col


def cell_fill(item, row, col):
    own = (item.get("cell_fills") or {}).get(f"{row},{col}")
    if own:
        return QColor(own)
    if item.get("header") and row == 0:
        return QColor(item.get("header_fill") or "#6f4f88")
    return QColor(item.get("fill") or "#ffffff")


def text_color(item, row, col):
    """A cell's own text colour, else the table's. Until a text colour is picked for the whole table,
    header cells (and cells with their own fill) get white or black, whichever reads on them."""
    key = f"{row},{col}"
    if (item.get("cell_texts") or {}).get(key):
        return QColor(item["cell_texts"][key])
    if item.get("text_chosen"):
        return QColor(item.get("color", QColor("#1f2328")))
    fill = cell_fill(item, row, col)
    own = (item.get("cell_fills") or {}).get(key)
    if (item.get("header") and row == 0) or own:
        return QColor("#ffffff") if fill.lightnessF() < .55 else QColor("#1f2328")
    return QColor(item.get("color", QColor("#1f2328")))


def cell_font(item, row, size=None):
    font = QFont(item.get("font_family") or "Segoe UI")
    font.setPixelSize(max(1, round(size if size is not None else float(item.get("font", 14)))))
    font.setBold(bool(item.get("header") and row == 0))
    return font


def paint_table(painter, item, rect=None, hide_cell=None):
    """Draws the table in slide units; `hide_cell` (row, col) is left without text (it is being typed in)."""
    normalize(item)
    painter.save()
    xs, ys = edges(item)
    for row in range(item["rows"]):
        for col in range(item["cols"]):
            box = QRectF(xs[col], ys[row], xs[col + 1] - xs[col], ys[row + 1] - ys[row])
            painter.fillRect(box, cell_fill(item, row, col))
    width = max(0.0, float(item.get("border_width", 1) or 0))
    if width > 0:
        pen = QPen(QColor(item.get("border") or "#9a9ea6"), width)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        painter.setPen(pen)
        for x in xs:
            painter.drawLine(x, ys[0], x, ys[-1])
        for y in ys:
            painter.drawLine(xs[0], y, xs[-1], y)
    option = QTextOption(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    for row in range(item["rows"]):
        painter.setFont(cell_font(item, row))
        for col in range(item["cols"]):
            text = item["cells"][row][col]
            if not text or hide_cell == (row, col):
                continue
            box = QRectF(xs[col], ys[row], xs[col + 1] - xs[col], ys[row + 1] - ys[row]).adjusted(
                PADDING, 2, -PADDING, -2)
            painter.setPen(text_color(item, row, col))
            painter.save()
            painter.setClipRect(box)
            painter.drawText(box, text, option)
            painter.restore()
    painter.restore()


# ----- changes ---------------------------------------------------------------------------------
def _move_cell_fills(item, axis, at, step):
    """Keeps a coloured cell on its row/column when one is added (+1) or taken out (-1) before it."""
    for name in ("cell_fills", "cell_texts"):
        moved = {}
        for key, value in (item.get(name) or {}).items():
            row, col = (int(n) for n in key.split(","))
            here = row if axis == "row" else col
            if step < 0 and here == at:
                continue
            if here >= at + (0 if step > 0 else 1):
                here += step
            moved[f"{here},{col}" if axis == "row" else f"{row},{here}"] = value
        item[name] = moved


def add_row(item, at=None):
    normalize(item)
    if item["rows"] >= MAX_ROWS:
        return False
    at = item["rows"] if at is None else max(0, min(item["rows"], at))
    share = item["row_heights"][min(at, item["rows"] - 1)]
    old_h = float(item["h"])
    item["cells"].insert(at, ["" for _ in range(item["cols"])])
    heights = [s * old_h for s in item["row_heights"]]
    heights.insert(at, share * old_h)
    item["h"] = round(old_h + share * old_h)
    item["row_heights"] = [h / sum(heights) for h in heights]
    _move_cell_fills(item, "row", at, 1)
    item["rows"] += 1
    return True


def remove_row(item, at=None):
    normalize(item)
    if item["rows"] <= 1:
        return False
    at = item["rows"] - 1 if at is None else max(0, min(item["rows"] - 1, at))
    old_h = float(item["h"])
    heights = [s * old_h for s in item["row_heights"]]
    gone = heights.pop(at)
    item["cells"].pop(at)
    item["h"] = max(8, round(old_h - gone))
    item["row_heights"] = [h / sum(heights) for h in heights]
    _move_cell_fills(item, "row", at, -1)
    item["rows"] -= 1
    return True


def add_col(item, at=None):
    normalize(item)
    if item["cols"] >= MAX_COLS:
        return False
    at = item["cols"] if at is None else max(0, min(item["cols"], at))
    shares = list(item["col_widths"])
    shares.insert(at, 1 / item["cols"])          # the new column as wide as an average one
    for row in item["cells"]:
        row.insert(at, "")
    item["col_widths"] = [s / sum(shares) for s in shares]
    _move_cell_fills(item, "col", at, 1)
    item["cols"] += 1
    return True


def remove_col(item, at=None):
    normalize(item)
    if item["cols"] <= 1:
        return False
    at = item["cols"] - 1 if at is None else max(0, min(item["cols"] - 1, at))
    shares = list(item["col_widths"])
    shares.pop(at)
    for row in item["cells"]:
        row.pop(at)
    item["col_widths"] = [s / sum(shares) for s in shares]
    _move_cell_fills(item, "col", at, -1)
    item["cols"] -= 1
    return True


def label(item):
    return f"{item.get('rows', 0)}×{item.get('cols', 0)}"
