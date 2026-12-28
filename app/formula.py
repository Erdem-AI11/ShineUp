r"""Formulas: what they are made of, how they are written down, and how they are drawn.

A formula is a Row of nodes. It is kept as a short string in the way of TeX (\frac{a}{b}, \sqrt{x}, x^2, H_2 O, letters of
other alphabets as they are), so it can be saved, sent to a phone and pasted from elsewhere. Inside a sentence it stands
between \( and \): "Solve \(\frac{x}{2}=3\)". On a slide it is a shape whose `shape` is "formula" and `formula` its string,
so it has the colours, effects and movements of every other shape.

Drawing follows the measures the font "Cambria Math" (on every Windows) brings for this in its MATH table."""
import re
import struct
import unicodedata
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QPainterPath, QRawFont, QTransform

LONGEST = 2000
NAMES = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ",
    "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ",
    "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ",
    "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    "times": "×", "cdot": "·", "div": "÷", "pm": "±", "mp": "∓", "ast": "∗", "circ": "∘", "bullet": "•",
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠", "approx": "≈", "equiv": "≡", "cong": "≅", "sim": "∼",
    "propto": "∝", "to": "→", "rightarrow": "→", "leftarrow": "←", "leftrightarrow": "↔", "Rightarrow": "⇒", "Leftrightarrow": "⇔",
    "rightleftharpoons": "⇌", "uparrow": "↑", "downarrow": "↓", "infty": "∞", "partial": "∂", "nabla": "∇", "degree": "°",
    "angle": "∠", "triangle": "△", "perp": "⊥", "parallel": "∥", "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆",
    "cup": "∪", "cap": "∩", "emptyset": "∅", "varnothing": "∅", "forall": "∀", "exists": "∃", "land": "∧", "lor": "∨", "neg": "¬",
    "sum": "∑", "prod": "∏", "int": "∫", "iint": "∬", "oint": "∮", "ldots": "…", "dots": "…", "cdots": "⋯", "prime": "′",
    "mid": "|", "vert": "|", "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉",
    "setminus": "∖", "therefore": "∴", "because": "∵", "ell": "ℓ", "hbar": "ℏ",
    "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "R": "ℝ", "C": "ℂ",
    "{": "{", "}": "}", "%": "%", "$": "$", "&": "&", "#": "#", "_": "_", "backslash": "\\", " ": " ", ",": " ", ";": " ", ":": " ",
    "quad": "  ", "qquad": "    ", "!": "",
}
SETS = dict(zip("NZQRC", "ℕℤℚℝℂ"))
FUNCTIONS = ("arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "sin", "cos", "tan", "cot", "sec", "csc", "log", "ln", "lim", "max",
             "min", "gcd", "mod", "det", "exp")
ACCENTS = {"vec": "→", "overline": "¯", "bar": "¯", "hat": "^"}
LIMITS, INTEGRALS = "∑∏⋃⋂", "∫∬∮"
OPEN, CLOSE = "([{⟨⌊⌈", ")]}⟩⌋⌉"
BINARY, RELATION = "+−-×·÷±∓∗∘•∪∩∧∨∖", "=<>≤≥≠≈≡≅∼∝→←↔⇒⇔⇌∈∉⊂⊆⊥∥∣:∴∵"
TYPED = {"-": "−", "*": "·"}                  # what a key stands for in a formula

UP = dict(zip("0123456789+−=()niabcdefghjklmoprstuvwxyz", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵃᵇᶜᵈᵉᶠᵍʰʲᵏˡᵐᵒᵖʳˢᵗᵘᵛʷˣʸᶻ"))
DOWN = dict(zip("0123456789+−=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"))
UP["-"], DOWN["-"] = "⁻", "₋"


# ----- what a formula is made of -------------------------------------------------------------------------------
class Node:
    """char and fn: `value`. frac: a over b. root: a, with a degree n. script: up and down, of what stands before it; one
    after a sum or a limit stands over and under it. over: a sign (`value`) over a. table: rows of cells, `value` its left brace."""
    __slots__ = ("kind", "value", "parts", "cells")

    def __init__(self, kind, value="", cells=None, **parts):
        self.kind, self.value, self.cells = kind, value, cells
        self.parts = {name: row for name, row in parts.items() if row is not None}

    def rows(self):
        """Its slots in the order in which the arrow keys go through them."""
        if self.cells is not None:
            return [row for line in self.cells for row in line]
        order = {"root": ("n", "a"), "script": ("up", "down"), "frac": ("a", "b")}.get(self.kind, ("a",))
        return [self.parts[name] for name in order if name in self.parts]


class Row(list):
    __hash__ = object.__hash__                 # a place in the formula: two rows with the same signs are not the same

    def __eq__(self, other):
        return self is other

    def __ne__(self, other):
        return self is not other


def row_of(words):
    return Row(Node("char", TYPED.get(sign, sign)) for sign in words)


# ----- the string ----------------------------------------------------------------------------------------------
_TOKEN = re.compile(r"\\(?:[A-Za-z]+|.)|\s+|.", re.S)


class _Reader:
    def __init__(self, text):
        self.tokens, self.at, self.depth, self.apart = _TOKEN.findall(str(text)[:LONGEST]), 0, 0, None

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else ""

    def next(self):
        token = self.peek()
        self.at += 1
        return token

    def row(self, until=()):
        out = Row()
        self.depth += 1
        while self.at < len(self.tokens) and self.peek() not in until and self.depth < 40:
            if self.peek() == "}" and "}" not in until:
                self.next()                    # one too many
                continue
            self.node(out)
        self.depth -= 1
        return out

    def group(self):
        """{...}, or the one sign that follows."""
        while self.peek().isspace():
            self.next()
        if self.peek() == "{":
            self.next()
            row = self.row(("}",))
            self.next()
            return row
        out = Row()
        if self.peek() and self.peek() not in ("}", "&", "\\\\", "^", "_") and self.depth < 40:
            self.depth += 1
            self.node(out)
            self.depth -= 1
        return out

    def plain_group(self):
        """The bare words of {...}."""
        if self.peek() != "{":
            return self.next()
        words, deep = "", 0
        while self.at < len(self.tokens):
            token = self.next()
            deep += (token == "{") - (token == "}")
            if not deep:
                break
            words += token if token != "{" else ""
        return words

    def node(self, out):
        token = self.next()
        if token.isspace():
            return
        if token == "{":
            self.at -= 1
            out.extend(self.group())
            self.apart = id(out), len(out)           # x^2{}_3: the next one does not belong to the one before
        elif token in ("^", "_", "'"):
            name = "down" if token == "_" else "up"
            row = row_of("′") if token == "'" else self.group()
            if out and out[-1].kind == "script" and name not in out[-1].parts and self.apart != (id(out), len(out)):
                out[-1].parts[name] = row
            else:
                out.append(Node("script", **{name: row}))
        elif token[0] == "\\" and len(token) > 1:
            self.command(token[1:], out)
        elif token not in ("&",):
            out.append(Node("char", TYPED.get(token, token)))

    def command(self, name, out):
        if name in ("frac", "dfrac", "tfrac"):
            out.append(Node("frac", a=self.group(), b=self.group()))
        elif name == "sqrt":
            degree = None
            if self.peek() == "[":
                self.next()
                degree = self.row(("]",))
                self.next()
            out.append(Node("root", a=self.group(), n=degree or None))
        elif name in ACCENTS:
            out.append(Node("over", "vec" if name == "vec" else "hat" if name == "hat" else "overline", a=self.group()))
        elif name in FUNCTIONS:
            out.append(Node("fn", name))
        elif name in ("left", "right"):
            if self.peek() == ".":
                self.next()                    # no sign on this side
        elif name in ("text", "mathrm", "operatorname", "mathbf", "mathit", "textbf"):
            out.extend(Node("text", sign) for sign in self.plain_group())
        elif name == "mathbb":
            out.extend(Node("char", SETS.get(sign, sign)) for sign in self.plain_group())
        elif name == "begin":
            self.table(self.plain_group().strip("*"), out)
        elif name == "end":
            self.plain_group()
        elif name == "\\":
            out.append(Node("char", " "))
        elif name in NAMES:
            out.extend(Node("char", sign) for sign in NAMES[name])
        elif name not in ("displaystyle", "limits", "nolimits", "big", "Big", "bigg", "Bigg"):
            out.extend(Node("char", sign) for sign in name)       # unknown: its name, so nothing is lost

    def table(self, kind, out):
        lines, line = [], []
        while self.at < len(self.tokens) and len(lines) < 12:
            line.append(self.row(("&", "\\\\", "\\end")))
            token = self.next()
            if token != "&":
                lines.append(line)
                line = []
                while token != "\\end" and self.peek().isspace():
                    self.next()
                if token != "\\end" and self.peek() == "\\end":           # a line break before the end opens no new line
                    token = self.next()
                if token == "\\end":
                    self.plain_group()
                    break
        wide = max((len(one) for one in lines), default=1)
        for one in lines:
            one.extend(Row() for _ in range(wide - len(one)))
        sides = {"pmatrix": "(", "bmatrix": "[", "vmatrix": "|"}
        if kind in sides:
            out.append(Node("char", sides[kind]))
        out.append(Node("table", "{" if kind == "cases" else "", cells=lines or [[Row()]]))
        if kind in sides:
            out.append(Node("char", {"(": ")", "[": "]", "|": "|"}[sides[kind]]))


@lru_cache(maxsize=400)
def _read(text):
    return _Reader(text).row()


def read(text):
    """A formula of its own to change; never fails, whatever the string."""
    return _Reader(text).row()


def write(row):
    out = ""
    for n, node in enumerate(row):
        if node.kind == "char" or node.kind == "text" and node.value in "{}\\":
            piece = {"\\": "\\backslash ", " ": "\\ "}.get(node.value) or ("\\" + node.value if node.value in "{}^_&%$#" else node.value)
        elif node.kind == "text":
            piece = "\\text{" + node.value + "}"
            if out.endswith("}") and _open_text(out):
                out, piece = out[:-1], node.value + "}"
        elif node.kind == "fn":
            piece = "\\" + node.value + " "
        elif node.kind == "frac":
            piece = "\\frac{" + write(node.parts["a"]) + "}{" + write(node.parts["b"]) + "}"
        elif node.kind == "root":
            degree = write(node.parts["n"]) if "n" in node.parts else ""
            piece = "\\sqrt" + (f"[{degree}]" if degree else "") + "{" + write(node.parts["a"]) + "}"
        elif node.kind == "script":
            piece = "{}" if n and row[n - 1].kind == "script" else ""
            for sign, name in (("_", "down"), ("^", "up")):
                if name in node.parts:
                    inner = write(node.parts[name])
                    piece += sign + (inner if len(inner) == 1 else "{" + inner + "}")
        elif node.kind == "over":
            piece = "\\" + node.value + "{" + write(node.parts["a"]) + "}"
        else:
            kind = "cases" if node.value else "matrix"
            piece = f"\\begin{{{kind}}}" + "\\\\".join("&".join(write(cell) or "{}" for cell in line) for line in node.cells) + f"\\end{{{kind}}}"
        out += piece
    return out


def _open_text(out):
    """Whether the string ends with a \\text{...}, which the next upright letter then joins."""
    at = out.rfind("{")
    return out[:at].endswith("\\text") and "}" not in out[at:-1]


def tidy(text):
    """The same formula, written the way Shine Up does."""
    return trimmed(_read(text))


def trimmed(row):
    """The string of a row without the spaces around it."""
    first, last = 0, len(row)
    while first < last and row[first].value == " ":
        first += 1
    while last > first and row[last - 1].value == " ":
        last -= 1
    return write(row[first:last]).strip()


def empty(text):
    return not tidy(text)


def lettered(row):
    """The formula in plain letters (x², H₂O) when no sign of it needs a place of its own; else None."""
    out = ""
    for node in row:
        if node.kind in ("char", "text"):
            if node.value in LIMITS + INTEGRALS:
                return None
            out += f" {node.value} " if node.value in RELATION + "+−×÷±" and out.strip() else node.value
        elif node.kind == "fn" and node.value != "lim":
            out += node.value + " "
        elif node.kind == "script" and (out.strip() or "up" in node.parts):
            out = out.rstrip()
            for name, letters in (("down", DOWN), ("up", UP)):
                for one in node.parts.get(name, ()):
                    if one.kind == "char" and one.value == "′":
                        out += "′"
                    elif one.kind not in ("char", "text") or one.value not in letters:
                        return None
                    else:
                        out += letters[one.value]
        else:
            return None
    return re.sub(r"  +", " ", out).strip()


def spoken(row):
    """The formula on one line, for a table, a PDF's text and a screen reader: (a+b)/2, √(x+1)."""
    def wrapped(part):
        words = spoken(part)
        return words if re.fullmatch(r"\d+(?:[.,]\d+)?|\w?[′⁰¹²³⁴-⁹₀-₉]*", words) else f"({words})"
    out = ""
    for node in row:
        if node.kind in ("char", "text"):
            out += f" {node.value} " if node.value in RELATION + "+−×÷±" and out.strip() else node.value
        elif node.kind == "fn":
            out += node.value + " "
        elif node.kind == "frac":
            out += wrapped(node.parts["a"]) + "/" + wrapped(node.parts["b"])
        elif node.kind == "root":
            degree = "".join(UP.get(sign, sign) for sign in spoken(node.parts.get("n", ())))
            out += degree + "√" + wrapped(node.parts["a"])
        elif node.kind == "script":
            for name, letters, sign in (("down", DOWN, "_"), ("up", UP, "^")):
                if name in node.parts:
                    words = spoken(node.parts[name]).replace(" ", "")
                    out = out.rstrip() + ("".join(letters[c] for c in words) if words and all(c in letters for c in words)
                                          else sign + (words if len(words) == 1 else f"({words})"))
            if row[max(0, row.index(node) - 1)].value in (*LIMITS, *INTEGRALS, "lim"):
                out += " "
        elif node.kind == "over":
            out += spoken(node.parts["a"]) + {"vec": "\u20d7", "hat": "\u0302"}.get(node.value, "\u0305")
        else:
            out += node.value + "; ".join(", ".join(spoken(cell) for cell in line) for line in node.cells)
    return re.sub(r"  +", " ", out).strip()


# ----- in a sentence -------------------------------------------------------------------------------------------
_INSIDE = re.compile(r"\\\((.*?)\\\)", re.S)


def has_formula(text):
    return "\\(" in str(text) and _INSIDE.search(str(text)) is not None


def pieces(text):
    """[(False, words), (True, formula), ...] in their order."""
    out, at, text = [], 0, str(text)
    for found in _INSIDE.finditer(text):
        if found.start() > at:
            out.append((False, text[at:found.start()]))
        out.append((True, found.group(1)))
        at = found.end()
    return out + [(False, text[at:])] if at < len(text) else out


def wrap(formula):
    """How a formula is put into a sentence: as plain letters where they can say it."""
    row = _read(formula)
    words = lettered(row)
    return words if words is not None else "\\(" + write(row) + "\\)"


def plain(text):
    """A sentence with its formulas on one line."""
    text = str(text)
    return "".join(spoken(_read(words)) if inside else words for inside, words in pieces(text)) if has_formula(text) else text


# ----- the font ------------------------------------------------------------------------------------------------
FINE = 1000                                    # glyphs are taken at this size and drawn smaller


class MathFace:
    """The glyphs of the font and its measures for formulas, in parts of the letters' size."""
    MEASURES = dict(axis=1, sub=4, sub_top=5, sub_drop=6, sup=7, sup_low=8, sup_bottom=9, sup_drop=10, sub_sup_gap=11, script_after=13,
                    over_gap=14, over_rise=15, under_gap=16, under_drop=17, num_up=28, num_up_big=29, den_down=30, den_down_big=31,
                    num_gap=32, num_gap_big=33, rule=34, den_gap=35, den_gap_big=36, bar_gap=39, bar_rule=40, root_gap=45, root_gap_big=46,
                    root_rule=47, root_extra=48, degree_before=49, degree_after=50)
    USUAL = dict(axis=.28, sub=.17, sub_top=.36, sub_drop=.1, sup=.36, sup_low=.3, sup_bottom=.12, sup_drop=.23, sub_sup_gap=.2,
                 script_after=.04, over_gap=.13, over_rise=.2, under_gap=.13, under_drop=.6, num_up=.4, num_up_big=.68, den_down=.4,
                 den_down_big=.69, num_gap=.065, num_gap_big=.2, rule=.065, den_gap=.065, den_gap_big=.2, bar_gap=.13, bar_rule=.065,
                 root_gap=.08, root_gap_big=.2, root_rule=.065, root_extra=.065, degree_before=.065, degree_after=-.33)

    def __init__(self):
        font = QFont("Cambria Math")
        font.setPixelSize(FINE)
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        self.raw = QRawFont.fromFont(font)
        self.data = bytes(self.raw.fontTable("MATH")) if self.raw.isValid() else b""
        self.em, self.measures, self.taller, self.wide_overlap = self.raw.unitsPerEm() or FINE, dict(self.USUAL), {}, 0
        self.scripts = (.73, .6)
        if len(self.data) > 10:
            try:
                self.read_table()
            except struct.error:
                self.taller = {}
        self.paths, self.spare = {}, {}

    def read_table(self):
        data = self.data

        def number(at, form="H"):
            return struct.unpack_from(">" + form, data, at)[0]
        constants, variants = number(4), number(8)
        self.scripts = number(constants, "h") / 100, number(constants + 2, "h") / 100
        for name, place in self.MEASURES.items():
            self.measures[name] = number(constants + 8 + 4 * place, "h") / self.em
        overlap, coverage, count = number(variants), variants + number(variants + 2), number(variants + 6)
        glyphs = []
        if number(coverage) == 1:
            glyphs = [number(coverage + 4 + 2 * n) for n in range(number(coverage + 2))]
        else:
            for n in range(number(coverage + 2)):
                first, last = number(coverage + 4 + 6 * n), number(coverage + 6 + 6 * n)
                glyphs += range(first, last + 1)
        self.overlap = overlap / self.em
        for n, glyph in enumerate(glyphs[:count]):
            made = variants + number(variants + 10 + 2 * n)
            sizes = [(number(made + 4 + 4 * k), number(made + 6 + 4 * k) / self.em) for k in range(number(made + 2))]
            parts = []
            if number(made):
                whole = made + number(made)
                for k in range(number(whole + 4)):
                    at = whole + 6 + 10 * k
                    parts.append((number(at), number(at + 2) / self.em, number(at + 4) / self.em, number(at + 6) / self.em, number(at + 8) & 1))
            self.taller[glyph] = sizes, parts

    def glyph(self, sign):
        """(font, index): of the formula font, or of one that has the sign."""
        found = self.raw.glyphIndexesForString(sign) if self.raw.isValid() else []
        if found and found[0]:
            return self.raw, found[0]
        if sign not in self.spare:
            from PySide6.QtGui import QTextLayout
            font = QFont("Segoe UI")
            font.setPixelSize(FINE)
            layout = QTextLayout(sign, font)
            layout.beginLayout()
            layout.createLine()
            layout.endLayout()
            runs = layout.glyphRuns()
            self.spare[sign] = (runs[0].rawFont(), runs[0].glyphIndexes()[0]) if runs and runs[0].glyphIndexes() else (self.raw, 0)
        return self.spare[sign]

    def shape(self, font, glyph):
        """(path, advance) at size 1."""
        key = id(font), glyph
        if key not in self.paths:
            size = font.pixelSize() or FINE
            small = QTransform.fromScale(1 / size, 1 / size)
            self.paths[key] = small.map(font.pathForGlyph(glyph)), font.advancesForGlyphIndexes([glyph])[0].x() / size, font
        return self.paths[key][:2]

    def tall(self, sign, height):
        """(path, advance) of a sign at least so high; the path stands anywhere, the caller sets it where it belongs."""
        font, glyph = self.glyph(sign)
        path, advance = self.shape(font, glyph)
        if path.boundingRect().height() >= height:
            return path, advance
        sizes, parts = self.taller.get(glyph, ((), ())) if font is self.raw else ((), ())
        for other, reach in sizes:
            if reach >= height:
                return self.shape(self.raw, other)
        if parts:
            return self.assembled(parts, height)
        if sizes:
            path, advance = self.shape(self.raw, sizes[-1][0])
        box = path.boundingRect()
        return QTransform.fromScale(1, height / max(.01, box.height())).map(path), advance

    def assembled(self, parts, height):
        """A brace or root of any height, from its pieces."""
        for times in range(1, 200):
            used = [part for part in parts for _ in range(times if part[4] else 1)]
            loose = sum(part[3] for part in used) - self.overlap * (len(used) - 1)
            if loose >= height:
                break
        most = [min(a[2], b[1]) for a, b in zip(used, used[1:])]
        extra = min(loose - height, sum(max(0, one - self.overlap) for one in most))
        spare = sum(max(0, one - self.overlap) for one in most) or 1
        path, at, advance = QPainterPath(), 0.0, 0.0
        for n, part in enumerate(used):
            piece, wide = self.shape(self.raw, part[0])
            box = piece.boundingRect()
            path.addPath(piece.translated(0, -at - box.bottom()))
            advance = max(advance, wide)
            if n < len(most):
                at += part[3] - self.overlap - extra * max(0, most[n] - self.overlap) / spare
        path.setFillRule(Qt.FillRule.WindingFill)
        return path, advance


@lru_cache(maxsize=1)
def face():
    return MathFace()


def slanted(sign):
    """A letter as formulas write it: Latin and small Greek ones lean."""
    if "a" <= sign <= "z":
        return "ℎ" if sign == "h" else chr(0x1D44E + ord(sign) - 97)
    if "A" <= sign <= "Z":
        return chr(0x1D434 + ord(sign) - 65)
    if "α" <= sign <= "ω":
        return chr(0x1D6FC + ord(sign) - 0x3B1)
    if sign == "ı":
        return "𝚤"
    return sign


# ----- the drawing ---------------------------------------------------------------------------------------------
class Box:
    """A piece of a formula, its line of writing at y = 0: up is negative. `rows`: where each row's signs stand, for the
    caret: [row, x, y, [x of each gap], up, down]; `holes`: the empty places."""

    def __init__(self, wide=0.0, up=0.0, down=0.0):
        self.wide, self.up, self.down, self.path, self.rows, self.holes = wide, up, down, QPainterPath(), [], []
        self.path.setFillRule(Qt.FillRule.WindingFill)

    def put(self, other, x, y=0.0):
        self.path.addPath(other.path.translated(x, y))
        self.rows += [[row, at + x, base + y, [one + x for one in gaps], up, down] for row, at, base, gaps, up, down in other.rows]
        self.holes += [hole.translated(x, y) for hole in other.holes]
        self.up, self.down = max(self.up, other.up - y), max(self.down, other.down + y)

    def rule(self, x, y, wide, thick):
        self.path.addRect(QRectF(x, y, wide, thick))


def _glyph_box(sign, size, upright=False):
    font, glyph = face().glyph(sign if upright else slanted(sign))
    path, advance = face().shape(font, glyph)
    box = Box(advance * size)
    box.path = QTransform.fromScale(size, size).map(path)
    box.path.setFillRule(Qt.FillRule.WindingFill)
    around = box.path.boundingRect()
    box.up, box.down = max(0.0, -around.top()), max(0.0, around.bottom())
    lean = max(0.0, around.right() - box.wide)             # an f leans over what comes after it
    box.wide += lean * .6
    return box


def _tall_box(sign, height, size, centre):
    """A sign as high as asked, its middle at `centre` over the line."""
    path, advance = face().tall(sign, height / size)
    path = QTransform.fromScale(size, size).map(path)
    around = path.boundingRect()
    box = Box(advance * size)
    path.translate(0, -centre - around.center().y())
    path.setFillRule(Qt.FillRule.WindingFill)
    box.path = path
    around = path.boundingRect()
    box.up, box.down = max(0.0, -around.top()), max(0.0, around.bottom())
    return box


def _sizes(size, style):
    return size * (1, 1, *face().scripts)[style]


def _pairs(row):
    """Which brackets of a row belong together: {place: (partner, first?)}."""
    found, open_ones, bars = {}, [], []
    for n, node in enumerate(row):
        if node.kind != "char":
            continue
        if node.value == "|":
            if bars and bars[-1][1] == len(open_ones) and n - bars[-1][0] > 1:
                first = bars.pop()[0]
                found[first], found[n] = (n, True), (first, False)
            else:
                bars.append((n, len(open_ones)))
        elif node.value in OPEN:
            open_ones.append(n)
        elif node.value in CLOSE and open_ones:
            first = open_ones.pop()
            found[first], found[n] = (n, True), (first, False)
    return found


def _set_row(row, size, style, hollow=False):
    """`style`: 0 a formula of its own, 1 inside a fraction, 2 and 3 small ones."""
    now, m = _sizes(size, style), face().measures
    out = Box()
    if not row:
        side = now * .52
        if hollow:
            out.holes.append(QRectF(now * .04, -side * 1.15, side, side * 1.3))
        out.wide, out.up, out.down = side + now * .08, side * 1.15, side * .15
        out.rows.append([row, 0.0, 0.0, [out.wide / 2], now * .72, now * .2])
        return out
    boxes, pairs = [None] * len(row), _pairs(row)
    for n, node in enumerate(row):
        if n not in pairs:
            boxes[n] = _set_node(row, n, size, style, hollow, boxes)
    for n in sorted(pairs, key=lambda n: abs(pairs[n][0] - n)):          # the inner ones first
        first, last = sorted((n, pairs[n][0]))
        inside = [box for box in boxes[first + 1:last] if box is not None]
        reach = max([max(box.up - m["axis"] * now, box.down + m["axis"] * now) for box in inside] or [0])
        plain_one = _glyph_box(row[n].value, now, True)
        boxes[n] = plain_one if reach * 2 <= now * 1.12 else _tall_box(row[n].value, reach * 2 * .96, now, m["axis"] * now)
    x, gaps, before = 0.0, [], None
    for n, (node, box) in enumerate(zip(row, boxes)):
        left, right = _air(row, n, before, now, style)
        x += left
        gaps.append(x)
        out.put(box, x)
        x += box.wide + right
        if node.kind != "script":
            before = node
    gaps.append(x)
    out.wide = x
    out.rows.insert(0, [row, 0.0, 0.0, gaps, max(out.up, now * .72), max(out.down, now * .2)])
    return out


def _air(row, n, before, now, style):
    """The room before and after a sign."""
    node = row[n]
    if node.kind == "char" and style < 2:
        sign = node.value
        if sign in RELATION:
            return now * .26, now * .26
        if sign in BINARY and sign != "∘":
            first = before is None or before.kind == "char" and (before.value in RELATION + BINARY + OPEN + ",;")
            return (0.0, 0.0) if first else (now * .2, now * .2)
        if sign in ",;":
            around = [one.value for one in (before, row[n + 1] if n + 1 < len(row) else None) if one is not None and one.kind == "char"]
            return 0.0, 0.0 if len(around) == 2 and "".join(around).isdigit() else now * .16
        if sign in LIMITS + INTEGRALS:
            follows = n + 1 < len(row) and row[n + 1].kind == "script"
            return now * .12 if before is not None else 0.0, 0.0 if follows else now * .1
    if node.kind == "fn":
        after = row[n + 1] if n + 1 < len(row) else None
        tight = after is None or after.kind == "script" or after.kind == "char" and after.value in OPEN + CLOSE
        joined = before is None or before.kind == "char" and before.value in OPEN + BINARY + RELATION
        return 0.0 if joined else now * .16, 0.0 if tight else now * .16
    if node.kind == "script" and n and (row[n - 1].kind == "fn" or row[n - 1].kind == "char" and row[n - 1].value in LIMITS + INTEGRALS):
        after = row[n + 1] if n + 1 < len(row) else None
        return 0.0, 0.0 if after is None else now * .14
    if node.kind in ("frac", "table"):
        return now * .06, now * .06
    return 0.0, 0.0


def _limited(node, style):
    return node.kind == "char" and node.value in LIMITS and style == 0 or node.kind == "fn" and node.value in ("lim", "max", "min") and style < 2


def _set_node(row, n, size, style, hollow, boxes):
    node, now, m = row[n], _sizes(size, style), face().measures
    if node.kind == "char":
        if node.value == " ":
            return Box(now * .25)
        if node.value in LIMITS + INTEGRALS:
            return _tall_box(node.value, now * (1.35 if node.value in LIMITS else 1.9) * (1 if style == 0 else .72), now, m["axis"] * now)
        return _glyph_box(node.value, now)
    if node.kind == "text":
        return Box(now * .25) if node.value == " " else _glyph_box(node.value, now, True)
    if node.kind == "fn":
        out = Box()
        for sign in node.value:
            box = _glyph_box(sign, now, True)
            out.put(box, out.wide)
            out.wide += box.wide
        return out
    if node.kind == "frac":
        return _fraction(node, size, style, hollow)
    if node.kind == "root":
        return _root(node, size, style, hollow)
    if node.kind == "script":
        return _scripts(row, n, size, style, hollow, boxes)
    if node.kind == "over":
        inner = _set_row(node.parts["a"], size, style, hollow)
        out = Box(inner.wide)
        out.put(inner, 0)
        thick, y = m["bar_rule"] * now * .8, -max(inner.up, now * .47) - m["bar_gap"] * now
        if node.value == "hat":
            half = min(inner.wide / 2, now * .28)
            _stroke(out, [(inner.wide / 2 - half, y + now * .03), (inner.wide / 2, y - now * .13), (inner.wide / 2 + half, y + now * .03)], thick)
        else:
            left, right = now * .04, max(inner.wide - now * .02, now * .4)
            _stroke(out, [(left, y), (right, y)], thick)
            if node.value == "vec":
                _stroke(out, [(right - now * .13, y - now * .1), (right, y), (right - now * .13, y + now * .1)], thick)
        out.up = max(out.up, -y + now * .14)
        return out
    return _table(node, size, style, hollow)


def _stroke(box, points, thick):
    from PySide6.QtGui import QPainterPathStroker
    line = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        line.lineTo(*point)
    pen = QPainterPathStroker()
    pen.setWidth(thick)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    box.path.addPath(pen.createStroke(line).simplified())


def _fraction(node, size, style, hollow):
    now, m, big = _sizes(size, style), face().measures, "_big" if style == 0 else ""
    inner = max(1, min(3, style + 1))
    top, foot = _set_row(node.parts["a"], size, inner, hollow), _set_row(node.parts["b"], size, inner, hollow)
    side, thick, axis = now * .07, m["rule"] * now, m["axis"] * now
    wide = max(top.wide, foot.wide) + 2 * side
    up = max(m["num_up" + big] * now, axis + thick / 2 + m["num_gap" + big] * now * .8 + top.down)
    down = max(m["den_down" + big] * now, -axis + thick / 2 + m["den_gap" + big] * now * .8 + foot.up)
    out = Box(wide)
    out.put(top, (wide - top.wide) / 2, -up)
    out.put(foot, (wide - foot.wide) / 2, down)
    out.rule(0, -axis - thick / 2, wide, thick)
    return out


def _root(node, size, style, hollow):
    now, m = _sizes(size, style), face().measures
    inner = _set_row(node.parts["a"], size, style, hollow)
    thick, gap = m["root_rule"] * now, m["root_gap_big" if style == 0 else "root_gap"] * now * .8
    up, down = max(inner.up, now * .5), max(inner.down, now * .02)
    height = up + down + gap + thick
    path, advance = face().tall("√", height / now)
    path = QTransform.fromScale(now, now).map(path)
    around = path.boundingRect()
    extra = max(0.0, around.height() - height) / 2
    top = -up - gap - extra - thick                       # the rule's upper edge
    path.translate(0, top - around.top())
    sign, out = Box(advance * now), Box()
    sign.path = path
    x = 0.0
    if "n" in node.parts:
        degree = _set_row(node.parts["n"], size, 3, hollow)
        x = max(0.0, degree.wide + (m["degree_before"] + m["degree_after"]) * now)
        out.put(degree, max(0.0, m["degree_before"] * now), top + around.height() * .42 - degree.down)
    out.put(sign, x)
    edge = x + around.right()
    out.rule(edge - thick * .5, top, inner.wide + now * .1 + thick * .5, thick)
    out.put(inner, edge + now * .03)
    out.wide = edge + inner.wide + now * .13
    out.up, out.down = max(out.up, -top + m["root_extra"] * now), max(out.down, around.height() + top)
    return out


def _scripts(row, n, size, style, hollow, boxes):
    now, m = _sizes(size, style), face().measures
    node, small = row[n], 2 if style < 2 else 3
    up = _set_row(node.parts["up"], size, small, hollow) if "up" in node.parts else None
    down = _set_row(node.parts["down"], size, small, hollow) if "down" in node.parts else None
    base = row[n - 1] if n else None
    held = boxes[n - 1] if n and boxes[n - 1] is not None else None
    if base is not None and held is None:                 # after a bracket, which is made last: as high as what it holds
        first = _pairs(row).get(n - 1, (n - 1, False))[0]
        inside = [box for box in boxes[min(first, n - 1):n - 1] if box is not None]
        held = Box(0, max([now * .72] + [box.up for box in inside]), max([now * .22] + [box.down for box in inside]))
    out = Box()
    if base is not None and _limited(base, style):        # over and under: the sign stands back over its base
        wide = max([held.wide] + [one.wide for one in (up, down) if one])
        back = held.wide
        middle = -back / 2
        shift = max(0.0, (wide - back) / 2)
        if up:
            out.put(up, middle - up.wide / 2, -held.up - max(m["over_gap"] * now + up.down, 0) - now * .02)
        if down:
            out.put(down, middle - down.wide / 2, held.down + m["under_gap"] * now + down.up)
        out.wide = shift
        return out
    up_y = down_y = 0.0
    if up:
        up_y = max(m["sup"] * now, up.down + m["sup_bottom"] * now, (held.up if held else 0) - m["sup_drop"] * now)
    if down:
        down_y = max(m["sub"] * now, (held.down if held else 0) + m["sub_drop"] * now * .5, down.up - m["sub_top"] * now)
    if up and down:
        gap = (up_y - up.down) - (down.up - down_y)
        if gap < m["sub_sup_gap"] * now:
            down_y += m["sub_sup_gap"] * now - gap
    integral = base is not None and base.kind == "char" and base.value in INTEGRALS
    if up:
        out.put(up, now * (.06 if integral else .02), -up_y)
    if down:
        out.put(down, -now * .22 if integral else 0, down_y)
    out.wide = max([one.wide for one in (up, down) if one] or [0]) + m["script_after"] * now
    return out


def _table(node, size, style, hollow):
    now, m = _sizes(size, style), face().measures
    cells = [[_set_row(cell, size, max(1, style), hollow) for cell in line] for line in node.cells]
    columns = [max(line[k].wide for line in cells) for k in range(len(cells[0]))]
    out, y, places = Box(), 0.0, []
    for line in cells:
        up, down = max([now * .7] + [cell.up for cell in line]), max([now * .22] + [cell.down for cell in line])
        places.append(y + up)
        y += up + down + now * .28
    high = y - now * .28
    top = -high / 2 - m["axis"] * now
    x = 0.0
    if node.value:
        brace = _tall_box(node.value, high * 1.02, now, m["axis"] * now)
        out.put(brace, 0)
        x = brace.wide + now * .12
    for k, wide in enumerate(columns):
        for line, place in zip(cells, places):
            room = 0 if node.value else (wide - line[k].wide) / 2
            out.put(line[k], x + room, top + place)
        x += wide + now * .7
    out.wide = x - now * .7
    return out


def laid(row, size, hollow=False):
    """The formula at a letter size; `hollow`: with a mark at every empty place."""
    out = _set_row(row, size, 0, hollow)
    around = out.path.boundingRect()
    if around.left() < 0:                                 # limits wider than the sum they belong to
        moved = Box(out.wide - around.left())
        moved.put(out, -around.left())
        out = moved
    out.wide = max(out.wide, out.path.boundingRect().right())
    return out


@lru_cache(maxsize=300)
def drawn(text):
    """A formula from its string at letter size 100: only to be read."""
    return laid(_read(text), 100.0)


# ----- as a shape on a slide -----------------------------------------------------------------------------------
@lru_cache(maxsize=300)
def _edge(text):
    box = drawn(text).path.boundingRect()
    return QRectF(box.x(), box.y(), max(1.0, box.width()), max(1.0, box.height()))


def size_for(text, letters=48):
    box = _edge(text)
    return box.width() * letters / 100, box.height() * letters / 100


def letters_of(item):
    """The letter size a formula on a slide has now."""
    return 100 * float(item["h"]) / _edge(str(item.get("formula", ""))).height()


def item_path(item):
    text = str(item.get("formula", ""))
    box, place = _edge(text), QTransform()
    place.translate(float(item["x"]), float(item["y"]))
    place.scale(float(item["w"]) / box.width(), float(item["h"]) / box.height())
    place.translate(-box.x(), -box.y())
    path = place.map(drawn(text).path)
    path.setFillRule(Qt.FillRule.WindingFill)
    return path


# ----- a sentence with formulas --------------------------------------------------------------------------------
class Sentence:
    """Words and formulas in one font, broken into lines. Used wherever a question or an answer is drawn."""

    def __init__(self, text, font, wide=1e6):
        from PySide6.QtGui import QFontMetricsF
        self.font, self.metrics, self.lines = font, QFontMetricsF(font), []
        size, metrics = float(font.pixelSize()), self.metrics
        parts = []                                        # (wide, up, down, words or None, formula box, space before?)
        for inside, words in pieces(text):
            if inside:
                box = drawn(words)
                scale = size * 1.06 / 100
                parts.append((box.wide * scale, box.up * scale, box.down * scale, None, (box, scale), False))
                continue
            for word in re.findall(r"\s+|\S+", words):
                parts.append((metrics.horizontalAdvance(word), metrics.ascent(), metrics.descent(), word, None, word.isspace()))
        line, at = [], 0.0
        # What stands without a space beside a formula stays with it.
        clumps, clump = [], []
        for part in parts:
            if part[5]:
                clumps += [clump, [part]] if clump else [[part]]
                clump = []
            else:
                clump.append(part)
        clumps += [clump] if clump else []
        for clump in clumps:
            room = sum(part[0] for part in clump)
            if line and at + room > wide and not clump[0][5]:
                self.end(line)
                line, at = [], 0.0
            if clump[0][5] and not line:
                continue
            line += clump
            at += room
        self.end(line)
        self.widest = max((sum(part[0] for part in clump) for clump in clumps if not clump[0][5]), default=0.0)
        self.height = sum(up + down for _parts, _wide, up, down in self.lines)

    def end(self, line):
        while line and line[-1][5]:
            line = line[:-1]
        up = max([self.metrics.ascent()] + [part[1] for part in line])
        down = max([self.metrics.descent()] + [part[2] for part in line])
        self.lines.append((line, sum(part[0] for part in line), up, down))

    @property
    def wide(self):
        return max(wide for _line, wide, _up, _down in self.lines)

    @classmethod
    def inside(cls, text, font, box, smallest=.4, wrap=True):
        """In the largest letters, from the font's own size down, with which everything stays in the box."""
        from PySide6.QtGui import QFont
        largest = size = font.pixelSize()
        while True:
            font = QFont(font)
            font.setPixelSize(max(1, round(size)))
            made = cls(text, font, box.width() if wrap else 1e6)
            if made.height <= box.height() + .5 and (made.widest if wrap else made.wide) <= box.width() + .5 or size <= max(4, largest * smallest):
                return made
            size = min(size * .94, size - 1)

    def draw(self, painter, box, colour, across=0.0, down=.5):
        """`across`, `down`: 0 at the left or top of the box, .5 in its middle, 1 at the other side."""
        from PySide6.QtGui import QColor
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setFont(self.font)
        painter.setPen(QColor(colour))
        y = box.top() + (box.height() - self.height) * down
        for line, wide, up, low in self.lines:
            x = box.left() + (box.width() - wide) * across
            for part in line:
                if part[4] is None:
                    painter.drawText(QPointF(x, y + up), part[3])
                else:
                    made, scale = part[4]
                    painter.save()
                    painter.translate(x, y + up)
                    painter.scale(scale, scale)
                    painter.fillPath(made.path, QColor(colour))
                    painter.restore()
                x += part[0]
            y += up + low
        painter.restore()


def known_sign(sign):
    """Whether something typed belongs in a formula: a letter, a figure or a sign, no control character."""
    return len(sign) == 1 and sign.isprintable() and unicodedata.category(sign)[0] != "C"
