"""The Shine Up Pro page: what Pro brings, and once an account has it, the membership itself.

Whether an account has Pro is decided by the server (app.account.Account.plan); this page only shows what
pro_state() says. Nothing is sold here until Pro goes on sale: no prices, no checkout."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from app import design
from app.core import msg, set_caption

GOLD = {True: "#b26b00", False: "#f5c451"}


def pro_state(plan):
    """One answer for the whole app: {"is_pro", "until", "used", "limit", "known"} from the account's plan
    (None: not signed in, or the server has no plans yet)."""
    if not isinstance(plan, dict):
        return {"is_pro": False, "until": None, "used": 0, "limit": 0, "known": plan is not None}
    return {"is_pro": plan.get("plan") == "pro", "until": plan.get("until"), "used": plan.get("used") or 0,
            "limit": plan.get("limit") or 0, "known": True}


class Gem(QWidget):
    """The bar's Pro symbol, large."""

    def __init__(self, size=64):
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, _event):
        from app.widgets.rail_icons import paint_symbol
        p = QPainter(self)
        paint_symbol(p, "pro", 0, 0, design.tokens(self)["light"], size=self.width())
        p.end()


class Feature(QWidget):
    """One thing Pro brings: a card with its name and a line about it; a check when the account has it."""

    def __init__(self, name, about):
        super().__init__()
        self.owned = False
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(6)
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
        light = design.tokens(self)["light"]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(28, 48, 80, 26) if light else QColor(255, 255, 255, 22), 1))
        p.setBrush(QColor(255, 255, 255, 200) if light else QColor(255, 255, 255, 10))
        p.drawRoundedRect(box, 14, 14)
        p.setPen(QPen(QColor(255, 255, 255, 230) if light else QColor(255, 255, 255, 30), 1))
        p.drawLine(box.topLeft() + type(box.topLeft())(14, .5), box.topRight() + type(box.topLeft())(-14, .5))
        if self.owned:
            mark = QRectF(box.right() - 34, box.top() + 14, 20, 20)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(GOLD[light]))
            p.drawEllipse(mark)
            tick = QPainterPath(mark.center() + type(mark.center())(-4.5, .2))
            tick.lineTo(mark.center() + type(mark.center())(-1.3, 3.4))
            tick.lineTo(mark.center() + type(mark.center())(4.6, -3.2))
            pen = QPen(QColor("#ffffff") if light else QColor("#1a1406"), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(tick)
        p.end()


class ProPage(QWidget):
    """The page the bar's Shine Up Pro item opens."""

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
        line.setContentsMargins(24, 44, 24, 32)
        column = QWidget()
        column.setObjectName("proColumn")
        column.setMaximumWidth(760)
        line.addStretch(1)
        line.addWidget(column, 100)
        line.addStretch(1)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.gem = Gem(64)
        layout.addWidget(self.gem, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(16)
        self.title = QLabel("Shine Up Pro")
        self.title.setObjectName("proTitle")
        from app.identity import serif_heading
        serif_heading(self.title, 34)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title)
        layout.addSpacing(10)
        self.chip = QLabel()
        self.chip.setObjectName("proChip")
        layout.addWidget(self.chip, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(8)
        self.detail = QLabel()
        self.detail.setObjectName("proDetail")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)
        self.usage = QLabel()
        self.usage.setObjectName("proDetail")
        self.usage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.usage)
        layout.addSpacing(30)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        self.features = []
        for index, feature in enumerate(FEATURES):
            card = Feature(feature["name"], feature["about"])
            grid.addWidget(card, index // 2, index % 2)
            self.features.append(card)
        layout.addLayout(grid)
        layout.addStretch(1)
        self.state = pro_state(None)
        self.show_state(self.state)

    def show_state(self, state):
        """Not Pro: the features and "Coming soon". Pro: the membership, its end date and the cloud space."""
        from app.account_dialog import day_text, size_text
        self.state = state
        pro = state["is_pro"]
        set_caption(self.chip, "setText", msg("You have Pro") if pro else msg("Coming soon"))
        self.chip.setProperty("pro", pro)
        if pro:
            text = (msg("Your account has Pro until {0}.", day_text(state["until"])) if state["until"]
                    else msg("Your account has Pro, with no end date."))
            set_caption(self.detail, "setText", text)
            if state["limit"]:
                set_caption(self.usage, "setText", msg("{0} of {1} used", size_text(state["used"]), size_text(state["limit"])))
        self.detail.setVisible(pro)
        self.usage.setVisible(pro and bool(state["limit"]))
        for card in self.features:
            card.owned = pro
            card.update()
        self.apply_colors()

    def apply_colors(self):
        light = design.tokens(self)["light"]
        ink = "#1f2328" if light else "#eef0f3"
        muted = "#5f6670" if light else "#a2a8b2"
        gold = GOLD[light]
        pro = bool(self.chip.property("pro"))
        chip = (f"color:{'#ffffff' if light else '#1a1406'};background:{gold};border:1px solid {gold};" if pro
                else f"color:{gold};background:transparent;border:1px solid {gold};")
        self.backdrop.setStyleSheet(f"""
            QWidget#proPage QLabel, QWidget#proHolder, QWidget#proColumn, QScrollArea#proScroll,
            QScrollArea#proScroll > QWidget > QWidget {{background:transparent;}}
            QLabel#proTitle {{color:{ink};font:700 30px 'Segoe UI';letter-spacing:-.4px;}}
            QWidget#proPage QLabel#proChip {{{chip}font:700 12px 'Segoe UI';padding:4px 12px;border-radius:12px;letter-spacing:.6px;}}
            QLabel#proDetail {{color:{muted};font:14px 'Segoe UI';}}
            QLabel#proFeatureName {{color:{ink};font:700 15px 'Segoe UI';}}
            QLabel#proFeatureAbout {{color:{muted};font:13px 'Segoe UI';}}
            {design.SCROLL}
        """)
        self.update()

    def showEvent(self, event):
        self.apply_colors()
        super().showEvent(event)

    def sizeHint(self):
        return QSize(800, 600)
