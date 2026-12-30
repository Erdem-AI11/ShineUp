"""The settings page's own parts: the list of categories on the left, and a setting's row."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QAbstractButton, QBoxLayout, QFrame, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from app.graphics import ui_icon_pixmap
from app.import_dialogs import colors_for

NAV_WIDTH, NAV_NARROW = 208, 44      # the list with its names, and with only its icons
NARROW_PANEL, NARROW_ROW = 700, 470  # below these the names go, and a control moves under its text


class SettingsTab(QAbstractButton):
    """One category: an icon and its name, with the accent bar of the side rail when it is open."""

    def __init__(self, icon, parent=None):
        super().__init__(parent)
        self.icon_kind = icon
        self.narrow = self.by_keyboard = False
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(NAV_NARROW if self.narrow else NAV_WIDTH, 38)

    def minimumSizeHint(self):
        return QSize(NAV_NARROW, 38)

    def set_narrow(self, narrow):
        self.narrow = narrow
        self.setToolTip(self.text() if narrow else "")
        self.update()

    def focusInEvent(self, event):
        self.by_keyboard = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(event)

    def paintEvent(self, event):
        c = colors_for(self)
        open_, over = self.isChecked(), self.underMouse()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if open_ or over:
            p.setBrush(QColor(c["pick"]))
            p.drawRoundedRect(QRectF(self.rect()), 3, 3)
        if open_:
            p.setBrush(QColor(c["accent_hi"]))
            p.drawRoundedRect(QRectF(0, 10, 3, self.height() - 20), 1.5, 1.5)
        if self.hasFocus() and self.by_keyboard:
            p.setPen(QColor(c["accent_hi"]))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 3, 3)
        ink = QColor(c["ink"] if open_ or over else c["muted"])
        pix = ui_icon_pixmap(self.icon_kind, ink, 18, self.devicePixelRatioF(), crisp=True)
        side = pix.deviceIndependentSize()
        left = (self.width() - side.width()) / 2 if self.narrow else 13
        p.drawPixmap(round(left), round((self.height() - side.height()) / 2), pix)
        if not self.narrow:
            font = QFont(self.font())
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.DemiBold if open_ else QFont.Weight.Normal)
            p.setFont(font)
            p.setPen(ink)
            room = self.rect().adjusted(42, 0, -8, 0)
            p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       QFontMetrics(font).elidedText(self.text(), Qt.TextElideMode.ElideRight, room.width()))


class SettingsRow(QWidget):
    """One setting: its name and explanation on the left, its control on the right (or below them
    when there is little room), and a thin line above it unless it is the first of its card."""

    def __init__(self, text, control, first):
        super().__init__()
        self.setObjectName("settingsRow")
        self.control = control
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.divider = None
        if not first:
            divider = self.divider = QFrame()
            divider.setObjectName("settingsDivider")
            divider.setFixedHeight(1)
            outer.addWidget(divider)
        self.box = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.box.setContentsMargins(18, 13, 18, 13)
        self.box.setSpacing(28)
        self.box.addLayout(text, 1)
        self.box.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(self.box)

    def show_divider(self, shown):
        if self.divider is not None:
            self.divider.setVisible(shown)

    def set_below(self, below):
        """Told by the panel, not worked out from the row's own width: that width changes with it."""
        below = below and not getattr(self.control, "stays_beside", False)
        way = QBoxLayout.Direction.TopToBottom if below else QBoxLayout.Direction.LeftToRight
        if self.box.direction() != way:
            self.box.setDirection(way)
            self.box.setSpacing(10 if below else 28)
            self.box.setAlignment(self.control, Qt.AlignmentFlag.AlignLeft if below else Qt.AlignmentFlag.AlignVCenter)


class SettingsTabs(QScrollArea):
    """The categories under each other; where the window is too low for them all they scroll by themselves."""

    def __init__(self):
        super().__init__()
        self.setObjectName("settingsScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)     # it would lie on the names
        self.viewport().setObjectName("settingsViewport")
        body = QWidget()
        body.setObjectName("settingsBody")
        self.column = QVBoxLayout(body)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(2)
        self.setWidget(body)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        tabs = self.widget().findChildren(SettingsTab)
        height = max(30, min(38, (self.height() + 2) // max(1, len(tabs)) - 2))    # closer together before they scroll
        for tab in tabs:
            tab.setFixedHeight(height)

    def minimumSizeHint(self):
        return QSize(NAV_NARROW, 78)


class SettingsPanel(QWidget):
    """The categories beside the open one's settings; on a narrow window only the icons stay."""

    def __init__(self):
        super().__init__()
        self.setObjectName("settingsPanel")
        self.fitted = None      # (only icons in the list, controls under their text)
        self.nav = QWidget()
        self.nav.setObjectName("settingsNav")
        self.nav.setFixedWidth(NAV_WIDTH)

    def hasHeightForWidth(self):
        return False            # both sides scroll by themselves, so a low window need not scroll the page round them

    def sizeHint(self):
        return self.minimumSizeHint()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = self.width() < NARROW_PANEL
        below = self.width() - (NAV_NARROW if narrow else NAV_WIDTH) - 42 < NARROW_ROW
        if (narrow, below) == self.fitted:
            return
        self.fitted = (narrow, below)
        self.nav.setFixedWidth(NAV_NARROW if narrow else NAV_WIDTH)
        for tab in self.nav.findChildren(SettingsTab):
            tab.set_narrow(narrow)
        for name in ("settingsFooter", "settingsSearch"):
            for note in self.nav.findChildren(QWidget, name):
                note.setVisible(not narrow)
                if narrow and name == "settingsSearch":
                    note.clear()                # no search goes on that cannot be seen
        for row in self.findChildren(SettingsRow):
            row.set_below(below)
