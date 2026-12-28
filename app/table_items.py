"""Tables on slides: the object, its drawing and the changes made to it.

A table is one slide object:
    {"type": "table", "x", "y", "w", "h",
     "rows": 3, "cols": 4, "cells": [["", ...], ...],        # text, row by row
     "col_widths": [.25, ...], "row_heights": [.33, ...],     # shares of w and h, each list sums to 1
     "merges": [[row, col, row_span, col_span], ...],         # merged cells; the text is in the first
     "fill": "#ffffff", "header": True, "header_fill": "#2a2d31",
     "border": "#9a9ea6", "border_width": 1,
     "cell_fills": {"1,2": "#ffeeaa"},                        # cells coloured on their own
     "cell_texts": {"0,1": "#e5484d"},                        # cells whose text has its own colour
     "cell_aligns": {"1,2": "right"},                         # "center" or "right"; the rest stand on the left
     "cell_lists": {"1,2": "-bb"},                            # one letter a line: b bullet, n number, - neither
     "text_chosen": True,          # the text colour was picked for the whole table: header too
     "font": 14, "font_family": "Segoe UI", "color": QColor (the text colour), "opacity": 100}
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPen, QTextLayout, QTextOption
from app.font_fallback import qfont

MAX_ROWS, MAX_COLS = 50, 20
CELL_LOOKS = ("cell_fills", "cell_texts", "cell_aligns", "cell_lists")      # what a cell has of its own, by "row,col"
PADDING = 6
MIN_COL, MIN_ROW = 16, 10          # the narrowest column and lowest row a drag leaves, in slide units


def new_table(rows, cols, x, y, w, h):
    rows = max(1, min(MAX_ROWS, int(rows)))
    cols = max(1, min(MAX_COLS, int(cols)))
    return {"type": "table", "x": int(x), "y": int(y), "w": int(w), "h": int(h),
            "rows": rows, "cols": cols, "cells": [["" for _ in range(cols)] for _ in range(rows)],
            "col_widths": [1 / cols] * cols, "row_heights": [1 / rows] * rows, "merges": [],
            "fill": "#ffffff", "header": True, "header_fill": "#2a2d31",
            "border": "#9a9ea6", "border_width": 1, "cell_fills": {}, "cell_texts": {}, "cell_aligns": {}, "cell_lists": {},
            "font": 14, "font_family": "Segoe UI", "color": QColor("#1f2328"), "opacity": 100}


def _shares(values, count):
    values = [max(0.0, float(v)) for v in (values or [])][:count]
    values += [None] * (count - len(values))
    known = [v for v in values if v]
    fill = (sum(known) / len(known)) if known else 1.0
    values = [v if v else fill for v in values]
    total = sum(values) or 1.0
    return [v / total for v in values]


def _clean_merges(item):
    """Merges inside the table, bigger than one cell and not overlapping (the first one wins)."""
    taken, kept = set(), []
    for merge in item.get("merges") or []:
        try:
            r, c, rs, cs = (int(n) for n in merge)
        except (TypeError, ValueError):
            continue
        r, c = max(0, r), max(0, c)
        rs, cs = min(rs, item["rows"] - r), min(cs, item["cols"] - c)
        if rs < 1 or cs < 1 or rs * cs < 2:
            continue
        cells = {(rr, cc) for rr in range(r, r + rs) for cc in range(c, c + cs)}
        if cells & taken:
            continue
        taken |= cells
        kept.append([r, c, rs, cs])
    item["merges"] = kept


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
    item.setdefault("cell_aligns", {})
    item.setdefault("cell_lists", {})
    _clean_merges(item)
    return item


# ----- geometry --------------------------------------------------------------------------------
def edges(item):
    """Left edges of the columns and top edges of the rows, in slide units, plus the far edges."""
    xs, ys = [float(item["x"])], [float(item["y"])]
    for share in item["col_widths"]:
        xs.append(xs[-1] + share * float(item["w"]))
    for share in item["row_heights"]:
        ys.append(ys[-1] + share * float(item["h"]))
    return xs, ys


def merge_of(item, row, col):
    """[row, col, row_span, col_span] of the merge that holds this cell, or None."""
    for merge in item.get("merges") or []:
        r, c, rs, cs = merge
        if r <= row < r + rs and c <= col < c + cs:
            return merge
    return None


def origin(item, row, col):
    """The cell that holds the text of a merged area (the cell itself when it is not merged)."""
    merge = merge_of(item, row, col)
    return (merge[0], merge[1]) if merge else (row, col)


def covered(item, row, col):
    """True for a cell hidden under a merged area (every merged cell but the first)."""
    return origin(item, row, col) != (row, col)


def span(item, row, col):
    merge = merge_of(item, row, col)
    return (merge[2], merge[3]) if merge and (merge[0], merge[1]) == (row, col) else (1, 1)


def cell_rect(item, row, col):
    """The cell's box; a merged area's whole box for its first cell."""
    xs, ys = edges(item)
    row, col = origin(item, row, col)
    rs, cs = span(item, row, col)
    return QRectF(xs[col], ys[row], xs[col + cs] - xs[col], ys[row + rs] - ys[row])


def range_rect(item, r0, c0, r1, c1):
    xs, ys = edges(item)
    return QRectF(xs[c0], ys[r0], xs[c1 + 1] - xs[c0], ys[r1 + 1] - ys[r0])


def visible_cells(item):
    """(row, col) of every cell that is drawn: plain cells and the first cell of each merge."""
    for row in range(item["rows"]):
        for col in range(item["cols"]):
            if not covered(item, row, col):
                yield row, col


def cell_at(item, x, y):
    """(row, column) under a slide point (the first cell of a merged area), or None."""
    xs, ys = edges(item)
    if not (xs[0] <= x <= xs[-1] and ys[0] <= y <= ys[-1]):
        return None
    col = max(0, min(item["cols"] - 1, next((c for c in range(item["cols"]) if x < xs[c + 1]), item["cols"] - 1)))
    row = max(0, min(item["rows"] - 1, next((r for r in range(item["rows"]) if y < ys[r + 1]), item["rows"] - 1)))
    return origin(item, row, col)


def expand_range(item, r0, c0, r1, c1):
    """The smallest range holding r0..r1 x c0..c1 that cuts no merged area in two."""
    r0, r1 = sorted((r0, r1))
    c0, c1 = sorted((c0, c1))
    changed = True
    while changed:
        changed = False
        for r, c, rs, cs in item.get("merges") or []:
            if r <= r1 and r + rs - 1 >= r0 and c <= c1 and c + cs - 1 >= c0:
                nr0, nc0, nr1, nc1 = min(r0, r), min(c0, c), max(r1, r + rs - 1), max(c1, c + cs - 1)
                if (nr0, nc0, nr1, nc1) != (r0, c0, r1, c1):
                    r0, c0, r1, c1 = nr0, nc0, nr1, nc1
                    changed = True
    return r0, c0, r1, c1


def boundary_at(item, x, y, tolerance):
    """("col", i) when (x, y) is on the line between column i-1 and i, ("row", i) between rows;
    only lines inside the table, and not where a merged cell covers the line."""
    xs, ys = edges(item)
    if not (xs[0] - tolerance <= x <= xs[-1] + tolerance and ys[0] - tolerance <= y <= ys[-1] + tolerance):
        return None
    row = max(0, min(item["rows"] - 1, next((r for r in range(item["rows"]) if y < ys[r + 1]), item["rows"] - 1)))
    col = max(0, min(item["cols"] - 1, next((c for c in range(item["cols"]) if x < xs[c + 1]), item["cols"] - 1)))
    for i in range(1, item["cols"]):
        if abs(x - xs[i]) <= tolerance and origin(item, row, i - 1) != origin(item, row, i):
            return "col", i
    for i in range(1, item["rows"]):
        if abs(y - ys[i]) <= tolerance and origin(item, i - 1, col) != origin(item, i, col):
            return "row", i
    return None


def drag_boundary(item, kind, index, position):
    """Moves a column line (the two columns beside it share their width) or a row line
    (the row above grows or shrinks, and the table with it)."""
    xs, ys = edges(item)
    if kind == "col":
        left, right = xs[index - 1], xs[index + 1]
        if right - left < 2 * MIN_COL:
            return
        line = max(left + MIN_COL, min(right - MIN_COL, position))
        widths = [xs[c + 1] - xs[c] for c in range(item["cols"])]
        widths[index - 1], widths[index] = line - left, right - line
        item["col_widths"] = [w / sum(widths) for w in widths]
    else:
        heights = [ys[r + 1] - ys[r] for r in range(item["rows"])]
        heights[index - 1] = max(MIN_ROW, position - ys[index - 1])
        _set_heights(item, heights)


def _set_heights(item, heights):
    item["h"] = round(sum(heights), 2)
    item["row_heights"] = [h / sum(heights) for h in heights]


# ----- text ------------------------------------------------------------------------------------
def cell_font(item, row, size=None):
    font = qfont(item.get("font_family"))
    font.setPixelSize(max(1, round(size if size is not None else float(item.get("font", 14)))))
    font.setBold(bool(item.get("header") and row == 0))
    return font


def cell_align(item, row, col):
    row, col = origin(item, row, col)
    return (item.get("cell_aligns") or {}).get(f"{row},{col}", "left")


def line_kinds(text, kinds):
    """The letters of `kinds`, one for every line of the text; lines beyond them go on like the last."""
    count = text.count("\n") + 1
    kinds = str(kinds or "")
    return (kinds + (kinds[-1:] or "-") * count)[:count]


def cell_list(item, row, col):
    row, col = origin(item, row, col)
    kinds = (item.get("cell_lists") or {}).get(f"{row},{col}")
    return line_kinds(item["cells"][row][col], kinds) if kinds else ""


def set_cell_list(item, row, col, kinds):
    lists = item.setdefault("cell_lists", {})
    if kinds and set(kinds) != {"-"}:
        lists[f"{row},{col}"] = kinds
    else:
        lists.pop(f"{row},{col}", None)


def carry_kinds(before, after, kinds):
    """The letters after the text was changed: every line that stayed keeps its own, a new one follows the line above."""
    import difflib
    old, new = before.split("\n"), after.split("\n")
    kinds = line_kinds(before, kinds)
    out = []
    for step, a0, a1, b0, b1 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        for number in range(b1 - b0):
            if a0 + number < a1:
                out.append(kinds[a0 + number])
            else:
                out.append(out[-1] if out else kinds[0])
    return "".join(out)


def list_marks(text, kinds):
    """What stands before each line: a dot, "1." and so on, or nothing. Empty lines have none."""
    marks, number = [], 0
    for line, kind in zip(text.split("\n"), line_kinds(text, kinds)):
        if kind == "n" and line.strip():
            number += 1
        elif kind != "n":
            number = 0
        marks.append("" if not line.strip() else "•" if kind == "b" else f"{number}." if kind == "n" else "")
    return marks


def list_indent(item, kinds):
    """The room for the marks (slide units)."""
    return float(item.get("font", 14)) * (1.45 if "n" in kinds else 1.0)


def text_layout(item, row, text, width, align="left", kinds=""):
    """The cell's lines, broken in slide units: the same lines whatever the zoom, so the height
    measured for a row is the height drawn. `marks` of the layout: (x, base line, words) of a list's marks."""
    font = cell_font(item, row)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    option = QTextOption()
    option.setAlignment({"center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight}.get(align, Qt.AlignmentFlag.AlignLeft))
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout = QTextLayout(text.replace("\n", "\u2028"), font)
    layout.setTextOption(option)
    layout.setCacheEnabled(True)
    layout.beginLayout()
    top, inner = 0.0, max(1.0, width - 2 * PADDING)
    listed = line_kinds(text, kinds) if kinds else ""
    words, indent = list_marks(text, listed) if listed else [], list_indent(item, listed) if listed else 0
    layout.marks, paragraph = [], -1
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        shift = 0
        if listed:
            here = text.count("\n", 0, line.textStart())
            shift = min(indent, inner / 2) if listed[here] != "-" else 0
        line.setLineWidth(inner - shift)
        line.setPosition(QPointF(shift, top))
        if shift and here != paragraph and words[here]:
            layout.marks.append((line.naturalTextRect().left() - shift, top + line.ascent(), words[here]))
        if listed:
            paragraph = here
        top += line.height()
    layout.endLayout()
    return layout, top


def text_height(item, row, text, width, kinds=""):
    """How tall a cell must be for its text, padding included (slide units)."""
    if not text:
        return 0.0
    return text_layout(item, row, text, width, kinds=kinds)[1] + 6


def fit_rows(item):
    """Makes rows taller where their text does not fit (never shorter). True when the table grew."""
    xs, ys = edges(item)
    heights = [ys[r + 1] - ys[r] for r in range(item["rows"])]
    grown = False
    # Single-row cells first, then merged areas over several rows (their last row takes the extra).
    cells = sorted(visible_cells(item), key=lambda rc: span(item, *rc)[0])
    for row, col in cells:
        rs, cs = span(item, row, col)
        need = text_height(item, row, item["cells"][row][col], xs[col + cs] - xs[col], cell_list(item, row, col))
        have = sum(heights[row:row + rs])
        if need > have + .5:
            heights[row + rs - 1] += need - have
            grown = True
    if grown:
        _set_heights(item, heights)
    return grown


# ----- colours ---------------------------------------------------------------------------------
def cell_fill(item, row, col):
    row, col = origin(item, row, col)
    own = (item.get("cell_fills") or {}).get(f"{row},{col}")
    if own:
        return QColor(own)
    if item.get("header") and row == 0:
        return QColor(item.get("header_fill") or "#2a2d31")
    return QColor(item.get("fill") or "#ffffff")


def text_color(item, row, col):
    """A cell's own text colour, else the table's. Until a text colour is picked for the whole table,
    header cells (and cells with their own fill) get white or black, whichever reads on them."""
    row, col = origin(item, row, col)
    key = f"{row},{col}"
    if (item.get("cell_texts") or {}).get(key):
        return QColor(item["cell_texts"][key])
    if item.get("text_chosen"):
        return QColor(item.get("color", QColor("#1f2328")))
    fill = cell_fill(item, row, col)
    own = (item.get("cell_fills") or {}).get(key)
    if (item.get("header") and row == 0) or own:
        # As bright as the eye finds it: yellow is light and blue is dark at the same "lightness".
        seen = .299 * fill.redF() + .587 * fill.greenF() + .114 * fill.blueF()
        return QColor("#ffffff") if seen < .6 else QColor("#1f2328")
    return QColor(item.get("color", QColor("#1f2328")))


# ----- drawing ---------------------------------------------------------------------------------
def paint_table(painter, item, rect=None, hide_cell=None):
    """Draws the table in slide units; `hide_cell` (row, col) is left without text (it is being typed in)."""
    normalize(item)
    painter.save()
    cells = list(visible_cells(item))
    boxes = {cell: cell_rect(item, *cell) for cell in cells}
    for cell, box in boxes.items():
        painter.fillRect(box, cell_fill(item, *cell))
    width = max(0.0, float(item.get("border_width", 1) or 0))
    if width > 0:
        pen = QPen(QColor(item.get("border") or "#9a9ea6"), width)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for box in boxes.values():
            painter.drawRect(box)
    for (row, col), box in boxes.items():
        text = item["cells"][row][col]
        if not text or hide_cell == (row, col):
            continue
        layout, height = text_layout(item, row, text, box.width(), cell_align(item, row, col), cell_list(item, row, col))
        painter.setPen(text_color(item, row, col))
        painter.save()
        painter.setClipRect(box.adjusted(PADDING - 1, 1, -PADDING + 1, -1), Qt.ClipOperation.IntersectClip)
        # Centred top to bottom, as the cell editor and PowerPoint show it.
        spot = QPointF(box.x() + PADDING, box.y() + max(3.0, (box.height() - height) / 2))
        layout.draw(painter, spot)
        if layout.marks:
            painter.setFont(layout.font())
            for x, base, words in layout.marks:
                painter.drawText(spot + QPointF(x, base), words)
        painter.restore()
    painter.restore()


# ----- changes ---------------------------------------------------------------------------------
def _move_cell_fills(item, axis, at, step):
    """Keeps a coloured cell on its row/column when one is added (+1) or taken out (-1) before it."""
    for name in CELL_LOOKS:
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


def _move_merges(item, axis, at, step):
    """A line added inside a merged area widens it; one added before it moves it; a line taken out
    of it narrows it."""
    first, size = (0, 2) if axis == "row" else (1, 3)
    for merge in item.get("merges") or []:
        start, length = merge[first], merge[size]
        if step > 0:
            if at <= start:
                merge[first] += 1
            elif at < start + length:
                merge[size] += 1
        else:
            if at < start:
                merge[first] -= 1
            elif at < start + length:
                merge[size] -= 1
    _clean_merges(item)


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
    _move_merges(item, "row", at, 1)
    return True


def remove_row(item, at=None):
    normalize(item)
    if item["rows"] <= 1:
        return False
    at = item["rows"] - 1 if at is None else max(0, min(item["rows"] - 1, at))
    _keep_merged_text(item, "row", at)
    old_h = float(item["h"])
    heights = [s * old_h for s in item["row_heights"]]
    gone = heights.pop(at)
    item["cells"].pop(at)
    item["h"] = max(8, round(old_h - gone))
    item["row_heights"] = [h / sum(heights) for h in heights]
    _move_cell_fills(item, "row", at, -1)
    item["rows"] -= 1
    _move_merges(item, "row", at, -1)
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
    _move_merges(item, "col", at, 1)
    return True


def remove_col(item, at=None):
    normalize(item)
    if item["cols"] <= 1:
        return False
    at = item["cols"] - 1 if at is None else max(0, min(item["cols"] - 1, at))
    _keep_merged_text(item, "col", at)
    shares = list(item["col_widths"])
    shares.pop(at)
    for row in item["cells"]:
        row.pop(at)
    item["col_widths"] = [s / sum(shares) for s in shares]
    _move_cell_fills(item, "col", at, -1)
    item["cols"] -= 1
    _move_merges(item, "col", at, -1)
    return True


def _keep_merged_text(item, axis, at):
    """When the line holding a merged area's first cell is taken out but the area goes on,
    its text and colours move to the cell that becomes first."""
    for r, c, rs, cs in item.get("merges") or []:
        start, length = (r, rs) if axis == "row" else (c, cs)
        if start == at and length > 1:
            new = (r + 1, c) if axis == "row" else (r, c + 1)
            item["cells"][new[0]][new[1]] = item["cells"][r][c]
            for name in CELL_LOOKS:
                value = (item.get(name) or {}).get(f"{r},{c}")
                if value:
                    item[name][f"{new[0]},{new[1]}"] = value


def merge_cells(item, r0, c0, r1, c1):
    """Merges a range into one cell; the texts of its cells are kept, one under another."""
    normalize(item)
    r0, c0, r1, c1 = expand_range(item, r0, c0, r1, c1)
    if (r0, c0) == (r1, c1):
        return False
    texts = [item["cells"][r][c] for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)
             if item["cells"][r][c].strip() and not covered(item, r, c)]
    kinds = "".join(cell_list(item, r, c) or "-" * (item["cells"][r][c].count("\n") + 1) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)
                    if item["cells"][r][c].strip() and not covered(item, r, c))
    item["merges"] = [m for m in item.get("merges") or []
                      if not (r0 <= m[0] <= r1 and c0 <= m[1] <= c1)]
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            item["cells"][r][c] = ""
            if (r, c) != (r0, c0):
                for name in CELL_LOOKS:
                    (item.get(name) or {}).pop(f"{r},{c}", None)
    item["cells"][r0][c0] = "\n".join(texts)
    set_cell_list(item, r0, c0, kinds)
    item["merges"].append([r0, c0, r1 - r0 + 1, c1 - c0 + 1])
    return True


def unmerge(item, row, col):
    normalize(item)
    merge = merge_of(item, row, col)
    if not merge:
        return False
    item["merges"].remove(merge)
    return True


def label(item):
    return f"{item.get('rows', 0)}×{item.get('cols', 0)}"
