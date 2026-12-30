"""The Shine Up Pro page: what Pro brings, and once an account has it, the membership itself.

Whether an account has Pro is decided by the server (app.account.Account.plan); this page only shows what
pro_state() says. Nothing is sold here until Pro goes on sale: no prices, no checkout."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from app import design
from app.core import msg, set_caption

ORANGE = {True: "#cf3410", False: "#ff7047"}        # readable as text on the page's greys


def pro_state(plan):
    """One answer for the whole app: {"is_pro", "until", "used", "limit", "known"} from the account's plan
    (None: not signed in, or the server has no plans yet)."""
    if not isinstance(plan, dict):
        return {"is_pro": False, "until": None, "used": 0, "limit": 0, "known": plan is not None}
    return {"is_pro": plan.get("plan") == "pro", "until": plan.get("until"), "used": plan.get("used") or 0,
            "limit": plan.get("limit") or 0, "known": True}


class Hero(QWidget):
    """The head of the page: the name, and the symbol large on the right."""

    SYMBOL = 188

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(256)

    def paintEvent(self, _event):
        c = design.tokens(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["panel"]))
        p.drawRoundedRect(box, design.CORNER, design.CORNER)
        if self.width() >= 560:
            from app.widgets.rail_icons import paint_symbol
            paint_symbol(p, "pro", box.right() - 56 - self.SYMBOL, box.center().y() - self.SYMBOL / 2, c["light"],
                         size=self.SYMBOL, mono="")
        p.end()


def draw_feature(p, kind):
    """What a feature is, in lines on a 24-unit grid."""
    def line(*points):
        p.drawPolyline(QPolygonF([QPointF(*point) for point in points]))

    def box(x, y, w, h, r=1.5):
        p.drawRoundedRect(QRectF(x, y, w, h), r, r)

    def ring(x, y, r):
        p.drawEllipse(QPointF(x, y), r, r)
    if kind == "cloud":
        path = QPainterPath(QPointF(7, 18.5))
        path.cubicTo(1.6, 18.5, 1.6, 11.2, 6.6, 11)
        path.cubicTo(7.2, 4.6, 16, 4, 17.2, 10)
        path.cubicTo(22.6, 10, 22.6, 18.5, 17.2, 18.5)
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "share":
        for x, y in ((3.5, 3.5), (13.5, 3.5), (3.5, 13.5)):
            box(x, y, 7, 7, 1)
        line((13.5, 17), (13.5, 13.5), (17, 13.5))
        line((20.5, 13.5), (20.5, 20.5), (13.5, 20.5))
        line((17, 17), (17.1, 17))
    elif kind == "polls":
        line((3.5, 20.5), (20.5, 20.5))
        for x, y in ((5, 12), (10.2, 4), (15.4, 8.5)):
            line((x, 20.5), (x, y), (x + 3.6, y), (x + 3.6, 20.5))
    elif kind == "themes":
        box(3.5, 7.5, 13, 13)
        line((7.5, 4), (20, 4), (20, 16.5))
        ring(10, 14, 2.6)
    elif kind == "reports":
        line((14, 3.5), (5.5, 3.5), (5.5, 20.5), (18.5, 20.5), (18.5, 8), (14, 3.5), (14, 8), (18.5, 8))
        line((9, 14.6), (11.2, 16.8), (15.2, 12.2))
    elif kind == "narration":
        box(9, 3, 6, 11, 3)
        path = QPainterPath(QPointF(5.5, 11))
        path.cubicTo(5.5, 19.6, 18.5, 19.6, 18.5, 11)
        p.drawPath(path)
        line((12, 17.6), (12, 21))
    elif kind == "brand":
        box(3.5, 3.5, 17, 17)
        line((8, 16.5), (12, 7.5), (16, 16.5))
        line((9.5, 13.4), (14.5, 13.4))
    elif kind == "camera":
        box(2.5, 6.5, 13, 11, 2)
        line((15.5, 10.5), (21.5, 7.5), (21.5, 16.5), (15.5, 13.5))
    elif kind == "captions":
        box(2.5, 4.5, 19, 15, 2)
        line((6.5, 12), (11, 12))
        line((14, 12), (17.5, 12))
        line((6.5, 15.8), (9, 15.8))
        line((12, 15.8), (17.5, 15.8))
    elif kind == "contests":
        line((3, 20.5), (3, 13), (9, 13), (9, 20.5))
        line((9, 13), (9, 6.5), (15, 6.5), (15, 20.5))
        line((15, 10.5), (21, 10.5), (21, 20.5))
        line((3, 20.5), (21, 20.5))
    elif kind == "models":
        line((12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5), (12, 3))
        line((4, 7.5), (12, 12), (20, 7.5))
        line((12, 12), (12, 21))
    elif kind == "transitions":
        box(2.5, 5.5, 8, 13)
        box(13.5, 5.5, 8, 13)
        line((8, 12), (16, 12))
        line((13.4, 9.4), (16, 12), (13.4, 14.6))
    elif kind == "remote":
        box(6.5, 2.5, 11, 19, 2)
        line((10.6, 8.4), (14, 11.5), (10.6, 14.6))
        line((11, 18.4), (13, 18.4))


class Feature(QWidget):
    """One thing Pro brings: its symbol, its name and a line about it; a check when the account has it."""

    def __init__(self, name, about, kind=""):
        super().__init__()
        self.owned, self.kind = False, kind
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(64, 19, 24, 21)
        layout.setSpacing(5)
        self.name = QLabel()
        self.name.setObjectName("proFeatureName")
        set_caption(self.name, "setText", msg(name))
        self.about = QLabel()
        self.about.setObjectName("proFeatureAbout")
        self.about.setWordWrap(True)
        set_caption(self.about, "setText", msg(about))
        layout.addWidget(self.name)
        layout.addWidget(self.about)
        layout.addStretch(1)

    def paintEvent(self, _event):
        c = design.tokens(self)
        light = c["light"]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(c["panel"]))
        p.translate(24, 19)
        pen = QPen(QColor(ORANGE[light]), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        draw_feature(p, self.kind)
        if self.owned:
            p.resetTransform()
            pen.setColor(QColor(ORANGE[light]))
            pen.setWidthF(2)
            p.setPen(pen)
            x, y = self.width() - 26, 30
            p.drawPolyline(QPolygonF([QPointF(x - 5, y), QPointF(x - 1.5, y + 3.5), QPointF(x + 5, y - 3.5)]))
        p.end()


class ProPage(QWidget):
    """The page the bar's Shine Up Pro item opens."""

    key_wanted = Signal()                    # to the place in Settings where a key code is pasted

    def __init__(self, parent=None):
        from app.market import FEATURES
        from app.widgets.common import FrostedSidebar, StudioBackdrop
        super().__init__(parent)
        self.setObjectName("proHost")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.backdrop = StudioBackdrop()
        self.backdrop.setObjectName("proPage")
        outer.addWidget(self.backdrop)
        root = QVBoxLayout(self.backdrop)
        root.setContentsMargins(24, 20, 24, 18)
        pane = FrostedSidebar()
        pane.plain = True
        pane.setObjectName("proPane")
        root.addWidget(pane, 1)
        inside = QVBoxLayout(pane)
        inside.setContentsMargins(6, 6, 6, 6)
        scroll = QScrollArea()
        scroll.setObjectName("proScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside.addWidget(scroll)
        holder = QWidget()
        holder.setObjectName("proHolder")
        scroll.setWidget(holder)
        line = QHBoxLayout(holder)
        line.setContentsMargins(24, 24, 24, 32)
        column = QWidget()
        column.setObjectName("proColumn")
        column.setMaximumWidth(1120)
        line.addStretch(1)
        line.addWidget(column, 100)
        line.addStretch(1)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.hero = Hero()
        layout.addWidget(self.hero)
        head = QVBoxLayout(self.hero)
        head.setContentsMargins(48, 36, 48, 36)
        head.setSpacing(0)
        head.addStretch(1)
        self.title = QLabel("Shine Up Pro")
        self.title.setObjectName("proTitle")
        from app.identity import serif_heading
        serif_heading(self.title, 52)
        head.addWidget(self.title)
        head.addSpacing(16)
        self.chip = QLabel()
        self.chip.setObjectName("proChip")
        head.addWidget(self.chip, 0, Qt.AlignmentFlag.AlignLeft)
        self.detail = QLabel()
        self.detail.setObjectName("proDetail")
        self.usage = QLabel()
        self.usage.setObjectName("proDetail")
        for words in (self.detail, self.usage):
            words.setContentsMargins(0, 10, 0, 0)
            head.addWidget(words)
        from app import pro
        self.try_switch = None
        if pro.can_try():
            from app.widgets.common import ToggleSwitch
            row = QHBoxLayout()
            row.setContentsMargins(0, 16, 0, 0)
            row.setSpacing(10)
            self.try_switch = ToggleSwitch(msg("Try Pro"))
            self.try_switch.toggled.connect(self.try_pro)
            words = QLabel()
            words.setObjectName("proDetail")
            set_caption(words, "setText", msg("Try Pro"))
            row.addWidget(self.try_switch)
            row.addWidget(words)
            row.addStretch(1)
            head.addLayout(row)
        self.key_button = design.WorkButton("plain")
        set_caption(self.key_button, "setText", msg("I have a key code"))
        self.key_button.clicked.connect(self.key_wanted)
        head.addSpacing(18)
        head.addWidget(self.key_button, 0, Qt.AlignmentFlag.AlignLeft)
        head.addStretch(1)
        layout.addSpacing(2)
        self.grid = QGridLayout()
        self.grid.setSpacing(2)                 # one sheet, parted by the page showing through
        self.features = [Feature(feature["name"], feature["about"], feature["id"]) for feature in FEATURES]
        layout.addLayout(self.grid)
        layout.addStretch(1)
        self.columns = 0
        self.arrange()
        self.state = pro_state(None)
        self.show_state(self.state)

    def try_pro(self, on):
        from app import pro
        window = pro.main_window()
        if window is not None and bool(window.settings.get("try_pro", True)) != on:
            window.settings["try_pro"] = on
            window.save_settings()

    def show_state(self, state):
        """Not Pro: the features and "Coming soon". Pro: the membership, its end date and the cloud space."""
        from app.widgets.account_panel import day_text, size_text
        from app.pro import main_window
        self.state = state
        window = main_window()
        if self.try_switch is not None and window is not None:
            self.try_switch.setChecked(bool(getattr(window, "settings", {}).get("try_pro", True)))
        pro = state["is_pro"]
        set_caption(self.chip, "setText", msg("You have Pro") if pro else msg("Coming soon"))
        self.chip.setProperty("pro", pro)
        if pro:
            text = (msg("Your account has Pro until {0}.", day_text(state["until"])) if state["until"]
                    else msg("Your account has Pro, with no end date."))
            if state.get("key"):
                text = (msg("Open on this computer with your key code until {0}.", day_text(state["until"])) if state["until"]
                        else msg("Open on this computer with your key code."))
            set_caption(self.detail, "setText", text)
            if state["limit"]:
                set_caption(self.usage, "setText", msg("{0} of {1} used", size_text(state["used"]), size_text(state["limit"])))
        self.detail.setVisible(pro)
        self.key_button.setVisible(not pro)
        self.usage.setVisible(pro and bool(state["limit"]))
        for card in self.features:
            card.owned = pro
            card.update()
        self.apply_colors()

    def apply_colors(self):
        light = design.tokens(self)["light"]
        ink = "#1f2328" if light else "#eef0f3"
        muted = "#5f6670" if light else "#a2a8b2"
        orange = ORANGE[light]
        pro = bool(self.chip.property("pro"))
        chip = (f"color:{'#ffffff' if light else '#1a0c06'};background:{orange};border:1px solid {orange};" if pro
                else f"color:{orange};background:rgba({'234,61,20,26' if light else '255,90,46,38'});border:0;")
        self.backdrop.setStyleSheet(f"""
            QWidget#proPage QLabel, QWidget#proHolder, QWidget#proColumn, QScrollArea#proScroll,
            QScrollArea#proScroll > QWidget, QScrollArea#proScroll > QWidget > QWidget {{background:transparent;}}
            QLabel#proTitle {{color:{ink};font:700 30px 'Segoe UI';letter-spacing:-.4px;}}
            QWidget#proPage QLabel#proChip {{{chip}font:700 15px 'Segoe UI';padding:6px 14px;border-radius:3px;}}
            QLabel#proDetail {{color:{muted};font:14px 'Segoe UI';}}
            QLabel#proFeatureName {{color:{ink};font:700 15px 'Segoe UI';}}
            QLabel#proFeatureAbout {{color:{muted};font:13px 'Segoe UI';}}
            {design.SCROLL}
        """)
        self.update()

    def arrange(self):
        """Three columns, two or one, as the window allows; the features left over share the first row."""
        columns = 3 if self.width() >= 1000 else 2 if self.width() >= 640 else 1
        if columns == self.columns:
            return
        for column in range(self.columns):
            self.grid.setColumnStretch(column, 0)
        self.columns = columns
        for card in self.features:
            self.grid.removeWidget(card)
        first = len(self.features) % columns
        for number, card in enumerate(self.features[:first]):
            self.grid.addWidget(card, 0, number, 1, columns - number if number == first - 1 else 1)
        for number, card in enumerate(self.features[first:]):
            self.grid.addWidget(card, bool(first) + number // columns, number % columns)
        for column in range(columns):
            self.grid.setColumnStretch(column, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def showEvent(self, event):
        self.apply_colors()
        super().showEvent(event)

    def sizeHint(self):
        return QSize(800, 600)
