"""The editor's commands in the window's top line, beside the document tabs.

The slide editor used to keep a row of its own over the slide (Slide, View, undo, redo, Preview, Save,
Export) while the top line beside the tabs stood empty. Now that line carries them: the slide's and the
view's menus with undo and redo in its middle, the presentation's own actions at its right, so the slide
gets the row back. They show only while the editor is in front.

Their look: keys, as on a fine white keyboard. A soft pearl body with no outline, lit along its top edge
and standing a little off the page on a short soft shade; pointing at one lifts it a touch with a faint
glow in the bar's colour, pressing sinks it. One main key (Save) is filled with the bar's own colours. A narrow window keeps every command, showing the icons
alone."""
from PySide6.QtCore import QEvent, QObject, QPointF, QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QWidget

from app.core import set_caption

HEIGHT = 28          # as tall as the tab pills
TABS_ROOM = 150      # what the tabs keep at the least before the commands lose their words


def css(colour):
    colour = QColor(colour)
    return f"rgba({colour.red()},{colour.green()},{colour.blue()},{colour.alphaF():.3f})"


class _Fit(QObject):
    """Shows the words on the buttons while there is room for them."""

    def __init__(self, window, host):
        super().__init__(host)
        self.window, self.host = window, host
        host.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            fit_editor_chrome(self.window)
        return False


def install_editor_chrome(window, menus, history, actions, worded):
    """menus: the Slide and View buttons; history: undo, redo; actions: Preview, ⋯, Save, Export;
    worded: those of them that lose their words in a narrow window."""
    centre = QWidget()
    centre.setObjectName("editorChromeCentre")
    row = QHBoxLayout(centre)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(4)
    for button in menus:
        row.addWidget(button)
    divider = QFrame()
    divider.setObjectName("editorChromeDivider")
    divider.setFixedSize(1, 16)
    row.addSpacing(6)
    row.addWidget(divider, 0, Qt.AlignmentFlag.AlignVCenter)
    row.addSpacing(6)
    for button in history:
        row.addWidget(button)
    right = QWidget()
    right.setObjectName("editorChromeRight")
    row = QHBoxLayout(right)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    for button in actions:
        row.addWidget(button)
    for button in (*menus, *history, *actions):
        button.setFixedHeight(HEIGHT)
        button.setMinimumHeight(HEIGHT)
    for button in history:
        button.setFixedSize(34, HEIGHT)
    for button in worded:
        button.setMinimumWidth(0)
        button.setMaximumWidth(16777215)

    # The tabs, the middle and the right share the line; the two sides grow alike, so the middle stays
    # in the middle of the window for as long as the tabs leave it room.
    masthead = getattr(getattr(window, "nav_bar", None), "top", False)
    if masthead:
        # With the masthead, the editor's commands stand in its middle while a slide is open; the tabs keep
        # their own row.
        host = QWidget()
        host.setObjectName("editorChromeLine")
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.addWidget(centre, 0, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(right, 0, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        grid.setColumnStretch(0, 1)
        window.nav_bar.set_editor_row(host)
        window.editor_chrome = dict(host=host, grid=grid, centre=centre, right=right, divider=divider,
                                    worded=list(worded), words={}, compact=False, shown=True, masthead=True)
        _Fit(window, host)
        show_editor_chrome(window, False)
        return
    host = QWidget(window.tab_strip)
    host.setObjectName("editorChromeLine")
    grid = QGridLayout(host)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(12)
    window.tab_row.removeWidget(window.workspace_tabs)
    grid.addWidget(window.workspace_tabs, 0, 0)
    grid.addWidget(centre, 0, 1, Qt.AlignmentFlag.AlignVCenter)
    grid.addWidget(right, 0, 2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    grid.setColumnStretch(0, 1)
    window.tab_row.addWidget(host, 1)
    window.editor_chrome = dict(host=host, grid=grid, centre=centre, right=right, divider=divider,
                                worded=list(worded), words={}, compact=False, shown=True)
    _Fit(window, host)
    show_editor_chrome(window, False)


def show_editor_chrome(window, shown):
    chrome = getattr(window, "editor_chrome", None)
    if chrome is None or chrome["shown"] == shown:
        return
    chrome["shown"] = shown
    chrome["centre"].setVisible(shown)
    chrome["right"].setVisible(shown)
    if chrome.get("masthead"):
        chrome["host"].setVisible(shown)
        window.nav_bar.arrange()
        fit_editor_chrome(window)
        return
    # Elsewhere the tabs have the whole line.
    chrome["grid"].setColumnStretch(2, 1 if shown else 0)
    fit_editor_chrome(window)


def fit_editor_chrome(window):
    """Words on the action buttons while the line has room for them, the icons alone when it has not."""
    chrome = getattr(window, "editor_chrome", None)
    if chrome is None or not chrome["shown"]:
        return
    buttons = chrome["worded"]
    if not chrome["compact"]:
        full = chrome["right"].sizeHint().width()
        chrome["full"] = full
    else:
        full = chrome.get("full", chrome["right"].sizeHint().width())
    need = (0 if chrome.get("masthead") else TABS_ROOM) + chrome["centre"].sizeHint().width() + full + 2 * 12
    compact = chrome["host"].width() < need
    if compact == chrome["compact"]:
        return
    chrome["compact"] = compact
    for button in buttons:
        if compact:
            chrome["words"][button] = button.text()
            if not button.toolTip():
                button.setToolTip(button.text())
            button.setText("")
            button.setFixedWidth(38)
        else:
            bindings = getattr(button, "_ui_captions", {}) or {}
            if "setText" in bindings:
                set_caption(button, "setText", bindings["setText"])
            else:
                button.setText(chrome["words"].get(button, ""))
            button.setMinimumWidth(0)
            button.setMaximumWidth(16777215)
    if not compact:
        chrome["words"].clear()


def style_editor_chrome(window):
    """Chips with a faint lit edge in the bar's colour; Save filled with the bar's own colours."""
    chrome = getattr(window, "editor_chrome", None)
    if chrome is None:
        return
    from app.graphics import studio_action_icon
    from app.widgets.bar_colour import bar_colours, glow
    light = getattr(window, "_theme_is_light", False)
    bar = bar_colours(window.nav_bar)
    lit = glow(window)
    ink = "#22262c" if light else "#e9ebef"
    edge_over = css(QColor(lit.red(), lit.green(), lit.blue(), 150))
    faint = "#a4a9b1" if light else "#5d626a"
    # The whole key (face, side and shade) is painted by KeyShade on the line under the buttons, in one
    # place, so no part of it can stand off from another whatever the Windows style does with a button's
    # own box. The buttons themselves draw only their words and symbols.
    plain = f"""
        QPushButton, QToolButton {{background:transparent;color:{ink};border:0;border-radius:9px;
                                   padding:0 12px 2px 12px;min-height:0;font:600 12px "Segoe UI";}}
        QPushButton:pressed, QToolButton:pressed, QToolButton:open {{padding:2px 12px 0 12px;}}
        QToolButton::menu-indicator {{image:none;width:0;}}
    """
    bar_ink = "#ffffff"
    main = plain.replace(f"color:{ink}", f"color:{bar_ink}")
    for button in (window.preview_button, window.deck_tools_button, window.export_button,
                   window.undo_button, window.redo_button, *window.editor_menu_buttons):
        button.setStyleSheet(plain)
    window.project_save_button.setStyleSheet(main)
    # The line and the rows the keys sit in must not paint the window's own background over the keys' layer: that
    # left each rounded key on a dark square.
    line = window.editor_chrome["host"]
    line.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
    line.setStyleSheet("QWidget#editorChromeLine {background:transparent;}")
    for row in ("editorChromeCentre", "editorChromeRight"):
        holder = line.findChild(QWidget, row)
        if holder is not None:
            holder.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
            holder.setStyleSheet(f"QWidget#{row} {{background:transparent;}}")
    keys = getattr(window, "_editor_keys", None)
    if keys is None:
        keys = window._editor_keys = KeyShade(window)
    for button in (window.preview_button, window.deck_tools_button, window.export_button,
                   window.undo_button, window.redo_button, *window.editor_menu_buttons, window.project_save_button):
        keys.take(button)
    keys.recolour(light, lit, QColor("#ea3d14"))
    for button in (window.project_save_button, window.export_button):
        button.setProperty("_sparkleAppliedStyleSheet", button.styleSheet())
        button.setProperty("_sparkleBaseStyleSheet", button.styleSheet())
    if not window.save_feedback_timer.isActive():
        window.project_save_button.setIcon(studio_action_icon("save", bar_ink))
    window.export_button.setIcon(studio_action_icon("export", ink))
    chrome["divider"].setStyleSheet(f"background:{css(QColor(128, 128, 128, 70))};border:0;")
    for button, forward in ((window.undo_button, False), (window.redo_button, True)):
        from PySide6.QtGui import QIcon
        icon = QIcon()
        icon.addPixmap(window.history_icon(ink, forward).pixmap(48, 48), QIcon.Mode.Normal)
        icon.addPixmap(window.history_icon(faint, forward).pixmap(48, 48), QIcon.Mode.Disabled)
        button.setIcon(icon)
        button.setIconSize(QSize(20, 20))


class KeyLayer(QWidget):
    """The layer the keys are painted on, under their rows."""

    def __init__(self, keys, parent):
        super().__init__(parent)
        self.keys = keys

    def paintEvent(self, _event):
        self.keys.paint()


class KeyShade(QObject):
    """The short soft shade under each key of the top line, painted on the line itself beneath the keys
    (a drop-shadow effect on each key came out cut off and grey at the key's foot). It lifts a little,
    with a faint glow in the bar's colour, while a key is pointed at, lies close while it is pressed, and
    is gone from a key that cannot be used."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.buttons = []
        self.state = {}
        self.light, self.lit, self.main = False, QColor("#888888"), QColor("#888888")
        line = window.editor_chrome["host"]
        # A layer of its own under the keys, as large as the line, to paint the shades on.
        self.host = KeyLayer(self, line)
        self.host.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.host.setGeometry(line.rect())
        self.line = line
        self.stack()
        self.host.show()
        line.installEventFilter(self)

    def stack(self):
        """Over the document tabs (whose strip spans the whole line and would hide the keys' faces,
        leaving only the bits below it showing as dark bands and corners), under the keys' own rows."""
        rows = [child for child in self.line.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
                if child.objectName() in ("editorChromeCentre", "editorChromeRight")]
        self.host.raise_()
        for row in rows:
            row.raise_()

    def take(self, button):
        if button in self.buttons:
            return
        button.installEventFilter(self)
        self.buttons.append(button)

    def recolour(self, light, lit, main):
        self.light, self.lit, self.main = light, QColor(lit), QColor(main)
        self.host.update()

    def set_state(self, button, state):
        if self.state.get(button) != state:
            self.state[button] = state
            self.host.update()

    def faces(self, main, state):
        """The face's top and foot colours, its lit top edge and its side, for a key in a state."""
        if main:
            top, foot = QColor("#f2552d"), QColor("#cf4421")
            if state == "over":
                top, foot = top.lighter(108), foot.lighter(108)
            elif state == "down":
                top, foot = QColor("#ea3d14"), QColor("#d24c2a")
            return top, foot, QColor(255, 255, 255, 120), QColor("#9e3217")
        if self.light:
            table = {"rest": ("#ffffff", "#e9edf2"), "over": ("#ffffff", "#f0f3f7"), "down": ("#e1e6ec", "#eef1f5")}
            rim, side = QColor(255, 255, 255, 255), QColor("#c7cfda")
        else:
            table = {"rest": ("#2e333c", "#22262d"), "over": ("#383e48", "#2a2f37"), "down": ("#1b1e24", "#23272e")}
            rim, side = QColor(255, 255, 255, 60), QColor("#16191e")
        top, foot = table[state]
        return QColor(top), QColor(foot), rim, side

    def paint(self):
        from PySide6.QtCore import QPoint, QRectF
        from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
        painter = QPainter(self.host)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        from app.identity import look
        trial = look(self.light)
        if trial:
            self.paint_flat(painter, trial)
            painter.end()
            return
        for button in self.buttons:
            if not button.isVisible() or not button.isEnabled() or not self.line.isAncestorOf(button):
                continue          # a key that cannot be used lies flat: no face at all
            key = QRectF(button.rect()).translated(QPointF(button.mapTo(self.line, QPoint())))
            state = "down" if button.isDown() else self.state.get(button, "rest")
            main = button is getattr(self.window, "project_save_button", None)
            top, foot, rim, side = self.faces(main, state)
            radius = 9
            face = key.adjusted(0, 2, 0, 0) if state == "down" else key.adjusted(0, 0, 0, -2)
            painter.setPen(Qt.PenStyle.NoPen)
            # The shade, day only and only under the foot (a dark shade on the night's strip reads as a
            # black rim): longer while pointed at, gone while pressed.
            if self.light and state != "down":
                drop = 2.4 if state == "over" else 1.6
                for ring in (3, 2, 1):
                    tone = QColor(self.main) if main else QColor(30, 46, 72)
                    tone.setAlpha(22 if main else 15)
                    painter.setBrush(tone)
                    spread = ring * .9
                    painter.drawRoundedRect(QRectF(key.left() + 3 - spread * .5, key.bottom() - 10,
                                                   key.width() - 6 + spread, 10 + drop + spread * .6),
                                            radius, radius)
            # The side: the face stands 2 px up on it; pressed, the face goes down over it.
            if state != "down":
                painter.setBrush(side)
                painter.drawRoundedRect(key, radius, radius)
            fill = QLinearGradient(face.topLeft(), face.bottomLeft())
            fill.setColorAt(0, top)
            fill.setColorAt(1, foot)
            painter.setBrush(fill)
            painter.drawRoundedRect(face, radius, radius)
            # The lit top edge, fading out down the sides.
            if state != "down":
                gone = QColor(rim)
                gone.setAlpha(0)
                edge = QLinearGradient(face.topLeft(), face.bottomLeft())
                edge.setColorAt(0, rim)
                edge.setColorAt(.35, gone)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(edge, 1))
                painter.drawRoundedRect(face.adjusted(.5, .5, -.5, -.5), radius - .5, radius - .5)
        painter.end()

    def paint_flat(self, painter, trial):
        """Shine Up's keys: flat. Save filled in the one colour; the others a hairline box that fills faintly
        while pointed at and a step more while pressed. A key that cannot be used has no box."""
        from PySide6.QtCore import QPoint, QRectF
        from PySide6.QtGui import QPen
        corner = trial["radius"]
        accent, rule, ink = QColor(trial["accent"]), QColor(trial["rule"]), QColor(trial["ink"])
        for button in self.buttons:
            if not button.isVisible() or not button.isEnabled() or not self.line.isAncestorOf(button):
                continue
            key = QRectF(button.rect()).translated(QPointF(button.mapTo(self.line, QPoint()))).adjusted(.5, 1.5, -.5, -1.5)
            state = "down" if button.isDown() else self.state.get(button, "rest")
            main = button is getattr(self.window, "project_save_button", None)
            if main:
                fill = accent.darker(112) if state == "down" else accent.lighter(106) if state == "over" else accent
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fill)
            else:
                fill = QColor(ink)
                fill.setAlphaF({"rest": 0.0, "over": .06, "down": .12}[state])
                painter.setPen(QPen(ink if state != "rest" else rule, 1))
                painter.setBrush(fill)
            painter.drawRoundedRect(key, corner, corner)

    def eventFilter(self, watched, event):
        kind = event.type()
        if watched is self.line:
            if kind == QEvent.Type.Resize:
                self.host.setGeometry(self.line.rect())
                self.stack()
            return False
        if kind == QEvent.Type.Enter:
            self.set_state(watched, "over")
        elif kind == QEvent.Type.Leave:
            self.set_state(watched, "rest")
        elif kind == QEvent.Type.MouseButtonPress:
            self.set_state(watched, "down")
        elif kind == QEvent.Type.MouseButtonRelease:
            self.set_state(watched, "over" if watched.underMouse() else "rest")
        elif kind in (QEvent.Type.EnabledChange, QEvent.Type.Show, QEvent.Type.Hide, QEvent.Type.Move,
                      QEvent.Type.Resize):
            self.host.update()
        return False
