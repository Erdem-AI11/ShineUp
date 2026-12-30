"""Window-level widgets: splash, loading scene, projector, canvas surface."""
import sys
import time

from PySide6.QtCore import (
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    QTimer,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QIcon, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QRegion
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QFrame,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.brand import COLOURS, brand_icon, paint_mark
from app.core import RELEASE, msg, set_caption
from app.touchpad import scroll_pixels, zoom_factor


class StartupSplash(QWidget):
    """The start-up card: a frosted glass card over the editor's own city ground (pearl and sky by day,
    graphite and navy by night), the mark gathering itself in the middle of a soft light, the name and
    version under it, a slide being built at the right, and a slim line in the bar's colour that fills
    as start-up goes on. The theme and bar colour are read from the settings before the window loads,
    so a light-theme person never sees a black card."""
    W, H = 640, 400                       # the window, with room round the card for its shade
    CARD = QRectF(28, 24, 584, 348)       # the card itself
    RADIUS = 18
    GATHER = .6                           # seconds the mark takes to come together
    _test_settings = None                 # the tests set this instead of reading the settings file

    def __init__(self, screen):
        flags = (Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.step = 0
        self.status = ""          # set while a new version comes in before the window opens
        self.percent = None       # that download's progress, 0-100
        self.coming = None        # the version coming in and its size, for the update card
        self.question = None      # (words, again, go on) when the update could not come in
        # The look the window will open with: glow() and bar_colours() read these from the window.
        self.settings = self.saved_settings()
        self._theme_is_light = self.wants_light()
        area = screen.availableGeometry()
        self.zoom = min(1, area.width() * .8 / self.W, area.height() * .8 / self.H)
        self.setFixedSize(round(self.W * self.zoom), round(self.H * self.zoom))
        self.move(area.center() - (self.CARD.center() * self.zoom).toPoint())
        self.born = time.monotonic()
        self.ground = None
        # The mark's short gathering; frames are drawn only while the event loop is free, and every
        # step of start-up draws the card anew at the time it has reached.
        self.motion = QTimer(self)
        self.motion.setInterval(16)
        self.motion.timeout.connect(self.tick)
        self.motion.start()

    def saved_settings(self):
        if isinstance(self._test_settings, dict):
            return dict(self._test_settings)
        import json
        from app.core import SETTINGS_FILE
        try:
            stored = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            return stored if isinstance(stored, dict) else {}
        except (OSError, ValueError, TypeError):
            return {}

    def wants_light(self):
        mode = self.settings.get("theme_mode", "system")
        if mode == "system":
            hints = QGuiApplication.styleHints()
            return bool(hints and hints.colorScheme() == Qt.ColorScheme.Light)
        return mode == "light"

    def closeEvent(self, event):
        event.ignore()

    def hideEvent(self, event):
        self.motion.stop()
        super().hideEvent(event)

    def tick(self):
        if time.monotonic() - self.born > self.GATHER + .5 and not getattr(self, "coming", None):
            self.motion.stop()
        self.update()

    def advance(self, step):
        self.step = step
        self.repaint()

    def show_update(self, status, percent=None, version="", size=0):
        """A new version is downloaded and installed before Shine Up opens: what is happening, and
        its progress on the line along the card's foot. `version` (the new one) and `size` (bytes)
        turn the card into the update card: the two versions, and the amount and speed as it comes."""
        self.status, self.percent = status, percent
        if version and (self.coming or {}).get("version") != version:
            self.coming = {"version": version, "size": size}
        if not status:
            self.coming = None
        if percent is not None and getattr(self, "coming", None) and self.coming["size"]:
            now, got = time.monotonic(), self.coming["size"] * percent / 100
            seen = self.coming.setdefault("seen", [])
            seen.append((now, got))
            while len(seen) > 2 and now - seen[0][0] > 3:
                seen.pop(0)
        if getattr(self, "coming", None) and not self.motion.isActive():
            self.motion.start()            # the caret on the sheet keeps blinking while it comes in
        self.repaint()

    def ask_again(self, question, again, go_on):
        """The update could not come in: the question and two keys on the card. True for again."""
        from PySide6.QtCore import QEventLoop
        self.question = (question, again, go_on)
        self.answer = None
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, False)
        self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, False)
        self.show()
        self.activateWindow()
        self.repaint()
        self.asking = QEventLoop()
        self.asking.exec()
        self.question, self.asking = None, None
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, True)
        self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
        self.show()
        return bool(self.answer)

    def answer_with(self, again):
        if getattr(self, "asking", None):
            self.answer = again
            self.asking.quit()

    def key_rects(self):
        card = self.CARD
        go_on = QRectF(card.right() - 40 - 112, card.bottom() - 62, 112, 34)
        again = QRectF(go_on.left() - 10 - 124, go_on.top(), 124, 34)
        return again, go_on

    def mousePressEvent(self, event):
        if getattr(self, "question", None):
            point = event.position() / self.zoom
            again, go_on = self.key_rects()
            if again.contains(point):
                self.answer_with(True)
            elif go_on.contains(point):
                self.answer_with(False)
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if getattr(self, "question", None):
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.answer_with(True)
            elif event.key() == Qt.Key.Key_Escape:
                self.answer_with(False)
        super().keyPressEvent(event)

    def paint_update(self, trial):
        """The update card, in Shine Up's own look: the mark and the name, the version it is on and the
        one coming, a stack of sheets at the right whose top one is ruled line by line as the download
        goes on (a caret blinks where the next line will be), and a thin red-orange rule along the foot,
        with the amount and the speed in small grey type beside it."""
        from app.identity import display_font, text_font
        from app.about import release_label
        from updater import VERSION
        ink, muted, rule, accent, sheet = (QColor(trial[k]) for k in ("ink", "muted", "rule", "accent", "sheet"))
        paper = QColor(trial["paper"])
        coming = self.coming or {}
        done = (self.percent or 0) / 100
        t = (time.monotonic() - self.born) / self.GATHER
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.zoom, self.zoom)
        card = self.CARD
        p.setPen(QPen(rule, 1))
        p.setBrush(paper)
        p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 3, 3)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        x = card.left() + 40
        self.paint_mark_gathering(p, QRectF(x, card.top() + 40, 34, 26), max(t, 1.0))
        p.setFont(display_font(26, QFont.Weight.Normal))
        p.setPen(ink)
        p.drawText(QRectF(x + 46, card.top() + 36, 220, 34), left, "Shine Up")
        # The versions: where it is, a short red-orange arrow, where it goes.
        old, new = release_label(VERSION), release_label(coming.get("version", ""))
        p.setFont(display_font(40, QFont.Weight.Normal))
        metrics = p.fontMetrics()
        y = card.top() + 112
        p.setPen(muted)
        p.drawText(QRectF(x, y, 200, 56), left, old)
        across = x + metrics.horizontalAdvance(old) + 18
        p.setPen(QPen(accent, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        mid = y + 30
        p.drawLine(QPointF(across, mid), QPointF(across + 30, mid))
        p.drawLine(QPointF(across + 30, mid), QPointF(across + 23, mid - 6))
        p.drawLine(QPointF(across + 30, mid), QPointF(across + 23, mid + 6))
        p.setPen(ink)
        p.drawText(QRectF(across + 46, y, 220, 56), left, new)
        # What is happening.
        p.setFont(text_font(13, QFont.Weight.Medium))
        p.setPen(ink)
        question = getattr(self, "question", None)
        p.drawText(QRectF(x, card.bottom() - 110, 330, 20), left, question[0] if question else self.status)
        # The sheets.
        for i in (2, 1, 0):
            page = QRectF(card.right() - 196 + i * 9, card.top() + 40 + i * 9, 136, 172)
            p.setPen(QPen(rule if i else ink, 1))
            p.setBrush(paper if i else sheet)
            p.drawRect(page)
        page = QRectF(card.right() - 196, card.top() + 40, 136, 172)
        p.fillRect(QRectF(page.left() + 14, page.top() + 18, 24, 3), accent)
        lines = 9
        written = min(lines, int(lines * done))
        for row in range(written):
            width = 108 if row % 4 != 3 else 62
            p.fillRect(QRectF(page.left() + 14, page.top() + 36 + row * 15, width, 1.4), muted)
        if written < lines and not question and int(time.monotonic() * 2) % 2 == 0:
            p.fillRect(QRectF(page.left() + 14, page.top() + 30 + written * 15, 1.4, 10), accent)
        if question:
            again, go_on = self.key_rects()
            for box, words, main in ((again, question[1], True), (go_on, question[2], False)):
                p.setPen(Qt.PenStyle.NoPen if main else QPen(rule, 1))
                p.setBrush(accent if main else paper)
                p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 3, 3)
                p.setPen(QColor("#ffffff") if main else ink)
                p.setFont(text_font(12, QFont.Weight.DemiBold))
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, words)
            p.end()
            return
        # The rule along the foot, and the amount and speed under it.
        track = QRectF(x, card.bottom() - 74, card.width() - 80, 2)
        p.fillRect(QRectF(track.left(), track.top() + .5, track.width(), 1), rule)
        if self.percent is not None:
            p.fillRect(QRectF(track.left(), track.top(), track.width() * max(.01, done), 2), accent)
        size = coming.get("size", 0)
        p.setFont(text_font(11))
        p.setPen(muted)
        if size and self.percent is not None and self.percent < 100:
            mb = 1024 * 1024
            amount = f"{size * done / mb:.1f} / {size / mb:.1f} MB"
            seen = coming.get("seen", [])
            if len(seen) > 1 and seen[-1][0] > seen[0][0]:
                speed = (seen[-1][1] - seen[0][1]) / (seen[-1][0] - seen[0][0]) / mb
                amount += f"  ·  {speed:.1f} MB/s"
            p.drawText(QRectF(x, track.bottom() + 10, 300, 16), left, amount)
        if self.percent is not None:
            p.drawText(QRectF(track.right() - 80, track.bottom() + 10, 80, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{int(done * 100)}%")
        p.end()

    # ----- pieces -------------------------------------------------------------------------------------
    def accent(self, alpha=255):
        from app.widgets.bar_colour import glow
        return glow(self, alpha)

    def card_ground(self):
        """The city ground, drawn once for the card's size."""
        ratio = (self.devicePixelRatioF() or 1.0) * self.zoom
        key = (self._theme_is_light, round(ratio, 3))
        if self.ground is None or self.ground[0] != key:
            size = QSize(round(self.CARD.width()), round(self.CARD.height()))
            self.ground = key, city_ground(size, ratio, self._theme_is_light, self.accent())
        return self.ground[1]

    def paint_mark_gathering(self, p, rect, t):
        """The two drops slide in from either side and meet as the mark."""
        from app.brand import HEIGHT, WIDTH, mark_pieces
        ease = 1 - (1 - min(1.0, t)) ** 3
        scale = min(rect.width() / WIDTH, rect.height() / HEIGHT)
        apart = (1 - ease) * 16
        from app.identity import mark_colours
        for piece, colour, way in zip(mark_pieces(), mark_colours(bool(getattr(self, "_theme_is_light", True))) or COLOURS, (1, -1)):
            p.save()
            p.setOpacity(.35 + .65 * ease)
            p.translate(rect.center() - QPointF(WIDTH, HEIGHT) * (scale / 2) + QPointF(way * apart, -way * apart * .5))
            p.scale(scale, scale)
            p.fillPath(piece, QColor(colour))
            p.restore()

    def paint_slide(self, p, centre, angle):
        """A slide being made, leaning a little: a white sheet with a title, a chart in the bar's colour
        and a picture chosen in the editor."""
        light = self._theme_is_light
        w, h = 232.0, 131.0
        p.save()
        p.translate(centre)
        p.rotate(angle)
        sheet = QRectF(-w / 2, -h / 2, w, h)
        p.setPen(Qt.PenStyle.NoPen)
        for ring in range(10, 0, -2):
            p.setBrush(QColor(20, 40, 70, 7) if light else QColor(0, 0, 0, 22))
            p.drawRoundedRect(sheet.translated(0, 7).adjusted(-ring, -ring, ring, ring), 8 + ring, 8 + ring)
        p.setBrush(QColor("#ffffff") if light else QColor("#f4f6f9"))
        p.drawRoundedRect(sheet, 7, 7)
        left, top = sheet.left(), sheet.top()
        accent = self.accent()
        p.setBrush(accent)
        p.drawRoundedRect(QRectF(left + 16, top + 15, 34, 5), 2.5, 2.5)
        p.setBrush(QColor("#2a2f37"))
        p.drawRoundedRect(QRectF(left + 16, top + 26, 104, 8), 3, 3)
        p.setBrush(QColor("#c3c8d0"))
        p.drawRoundedRect(QRectF(left + 16, top + 40, 74, 4), 2, 2)
        base = top + 113
        p.setPen(QPen(QColor("#dfe3e8"), 1))
        p.drawLine(QPointF(left + 16, base), QPointF(left + 134, base))
        p.setPen(Qt.PenStyle.NoPen)
        for i, height in enumerate((20, 31, 26, 44, 55)):
            shade = QColor(accent)
            shade.setAlphaF(.28 + .16 * i)
            p.setBrush(shade)
            p.drawRoundedRect(QRectF(left + 20 + i * 23, base - height, 15, height), 3, 3)
        picture = QRectF(left + 152, top + 54, 62, 58)
        p.setBrush(QColor("#e3e7ec"))
        p.drawRoundedRect(picture, 4, 4)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(picture.right() - 14, picture.top() + 13), 5, 5)
        hill = QPainterPath(QPointF(picture.left(), picture.bottom()))
        hill.lineTo(picture.left() + 24, picture.top() + 28)
        hill.lineTo(picture.left() + 44, picture.bottom())
        hill.closeSubpath()
        p.setBrush(QColor("#c9ced6"))
        p.drawPath(hill)
        frame = picture.adjusted(-3, -3, 3, 3)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(accent, 1, Qt.PenStyle.DashLine))
        p.drawRoundedRect(frame, 5, 5)
        p.setPen(QPen(accent, 1))
        p.setBrush(QColor("#ffffff"))
        for x in (frame.left(), frame.right()):
            for y in (frame.top(), frame.bottom()):
                p.drawEllipse(QPointF(x, y), 2.6, 2.6)
        p.restore()

    def paint_maker(self, p, left, right):
        """The foot of the card: who makes Shine Up with its ©, and the year at the other end."""
        from app.brand import paint_company
        foot = self.CARD.bottom() - 31.5
        paint_company(p, QRectF(left, foot, 110, 17), self._theme_is_light)
        p.drawText(QRectF(right - 100, foot, 100, 17), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "2026")

    def paint_trial(self, trial):
        """The start-up card in a trial identity: made of type and rules, no glow, no glass.
        Print: a paper card, the name large in a serif, a small stack of sheets at the right being ruled one line
        at a time, and an orange rule that grows along the foot.
        Instrument: a square dark-edged card, the name in the grotesk, a ruler of ticks that fill in the one
        colour, and the progress as a number."""
        from app.identity import display_font, text_font
        from app.about import release_label
        ink, muted, rule, accent, sheet = (QColor(trial[k]) for k in ("ink", "muted", "rule", "accent", "sheet"))
        print_look = trial["direction"] == "A"
        t = (time.monotonic() - self.born) / self.GATHER
        done = self.percent / 100 if self.percent is not None else max(0, min(4, self.step)) / 4
        done = max(.04, min(1.0, done))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.zoom, self.zoom)
        card = self.CARD
        p.setPen(QPen(rule, 1))
        p.setBrush(sheet)
        if print_look:
            p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 3, 3)
        else:
            p.drawRect(card.adjusted(.5, .5, -.5, -.5))
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        x = card.left() + 40
        self.paint_mark_gathering(p, QRectF(x, card.top() + 38, 40, 31), t)
        p.setFont(display_font(52 if print_look else 46, QFont.Weight.Normal if print_look else QFont.Weight.DemiBold))
        p.setPen(ink)
        p.drawText(QRectF(x - 2, card.top() + 96, 330, 70), left, "Shine Up")
        p.setFont(text_font(12, QFont.Weight.DemiBold))
        p.setPen(muted)
        version = release_label(RELEASE)
        p.drawText(QRectF(x, card.top() + 164, 260, 18), left, version if not print_look else str(msg("Version {0}", version)))
        text = self.status or str(msg("Preparing your workspace"))
        p.setFont(text_font(13, QFont.Weight.Medium))
        p.setPen(ink)
        p.drawText(QRectF(x, card.bottom() - 74, 380, 20), left, text)
        track = QRectF(x, card.bottom() - 44, card.width() - 80, 2)
        if print_look:
            # The sheets: three ruled pages, the top one being written as start-up goes on.
            for i in (2, 1, 0):
                page = QRectF(card.right() - 210 + i * 10, card.top() + 44 + i * 10, 150, 190)
                p.setPen(QPen(rule if i else ink, 1))
                p.setBrush(sheet)
                p.drawRect(page)
            page = QRectF(card.right() - 210, card.top() + 44, 150, 190)
            p.fillRect(QRectF(page.left() + 14, page.top() + 18, 26, 3), accent)
            lines = int(9 * done)
            for row in range(lines):
                width = 122 if row % 4 != 3 else 70
                p.fillRect(QRectF(page.left() + 14, page.top() + 36 + row * 16, width, 1.4), muted)
            p.fillRect(QRectF(track.left(), track.top(), track.width(), 1), rule)
            p.fillRect(QRectF(track.left(), track.top() - .5, track.width() * done, 2), accent)
        else:
            ticks = 48
            step = track.width() / ticks
            lit = int(ticks * done)
            for i in range(ticks + 1):
                tall = 10 if i % 8 == 0 else 5
                colour = accent if i <= lit else rule
                p.fillRect(QRectF(track.left() + i * step, track.bottom() - tall, 1, tall), colour)
            p.setFont(display_font(13, QFont.Weight.DemiBold))
            p.setPen(ink)
            p.drawText(QRectF(card.right() - 120, card.bottom() - 74, 80, 20),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{int(done * 100):02d}%")
            p.setFont(display_font(11, QFont.Weight.Normal))
            p.setPen(muted)
            p.drawText(QRectF(card.right() - 200, card.top() + 38, 160, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "SHINE UP / " + version)
        p.setFont(text_font(10))
        p.setPen(muted)
        self.paint_maker(p, x, card.right() - 40)
        p.end()

    def paintEvent(self, event):
        light = self._theme_is_light
        ink, muted = (QColor("#1c2128"), QColor("#5d6672")) if light else (QColor("#e9ebef"), QColor("#8f97a3"))
        accent = self.accent()
        from app.identity import look
        if look(light) and (getattr(self, "coming", None) or getattr(self, "question", None)):
            self.paint_update(look(light))
            return
        if look(light):
            self.paint_trial(look(light))
            return
        t = (time.monotonic() - self.born) / self.GATHER
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(self.zoom, self.zoom)
        card = self.CARD
        shape = QPainterPath()
        shape.addRoundedRect(card, self.RADIUS, self.RADIUS)
        # A soft shade under the floating card.
        p.setPen(Qt.PenStyle.NoPen)
        for ring in range(18, 0, -3):
            p.setBrush(QColor(20, 40, 70, 4) if light else QColor(0, 0, 0, 11))
            p.drawRoundedRect(card.translated(0, 7).adjusted(-ring, -ring, ring, ring),
                              self.RADIUS + ring, self.RADIUS + ring)
        # The city ground inside, under a thin frost.
        p.save()
        p.setClipPath(shape)
        p.drawPixmap(card, self.card_ground(), QRectF(self.card_ground().rect()))
        frost = QLinearGradient(card.topLeft(), card.bottomLeft())
        frost.setColorAt(0, QColor(255, 255, 255, 90) if light else QColor(255, 255, 255, 10))
        frost.setColorAt(1, QColor(255, 255, 255, 30) if light else QColor(255, 255, 255, 0))
        p.fillRect(card, frost)
        # The mark's soft light.
        centre = QPointF(card.left() + 92, card.top() + 104)
        halo = QRadialGradient(centre, 120)
        lit = QColor(255, 255, 255, 190) if light else self.accent(46)
        gone = QColor(lit)
        gone.setAlpha(0)
        halo.setColorAt(0, lit)
        halo.setColorAt(1, gone)
        p.fillRect(card, halo)
        p.restore()
        # The glass edge: brightest along the top, as if lit from above.
        edge = QLinearGradient(card.topLeft(), card.bottomLeft())
        edge.setColorAt(0, QColor(255, 255, 255, 240) if light else QColor(255, 255, 255, 54))
        edge.setColorAt(.35, QColor(255, 255, 255, 90) if light else QColor(255, 255, 255, 14))
        edge.setColorAt(1, QColor(255, 255, 255, 40) if light else QColor(255, 255, 255, 8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(edge, 1.2))
        p.drawPath(shape)
        line = QLinearGradient(card.left() + 80, 0, card.right() - 80, 0)
        faint = QColor(accent)
        faint.setAlpha(0)
        line.setColorAt(0, faint)
        line.setColorAt(.5, self.accent(160 if light else 200))
        line.setColorAt(1, faint)
        p.setPen(QPen(line, 1.2))
        p.drawLine(QPointF(card.left() + 80, card.top() + .6), QPointF(card.right() - 80, card.top() + .6))
        # The slide being made, at the right, inside the card.
        self.paint_slide(p, QPointF(card.right() - 150, card.top() + 128), -4)
        # The mark gathering, then the name and version coming in under it.
        self.paint_mark_gathering(p, QRectF(centre.x() - 40, centre.y() - 31, 80, 62), t)
        words = max(0.0, min(1.0, (t - .45) / .6)) if t < 1.05 else 1.0
        p.setOpacity(.25 + .75 * words)
        title = QFont("Segoe UI")
        title.setPixelSize(28)
        title.setWeight(QFont.Weight.DemiBold)
        p.setFont(title)
        p.setPen(ink)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        p.drawText(QRectF(card.left() + 40, card.top() + 150, 260, 40), left, "Shine Up")
        small = QFont("Segoe UI")
        small.setPixelSize(12)
        p.setFont(small)
        p.setPen(muted)
        from app.about import release_label
        p.drawText(QRectF(card.left() + 42, card.top() + 192, 260, 18), left, str(msg("Version {0}", release_label(RELEASE))))
        p.setOpacity(1)
        # What is happening, and a slim line in the bar's colour that fills as start-up goes on.
        status = QFont("Segoe UI")
        status.setPixelSize(13)
        status.setWeight(QFont.Weight.DemiBold)
        p.setFont(status)
        p.setPen(ink)
        text = self.status or str(msg("Preparing your workspace"))
        if self.percent is not None:
            text = f"{text}  ·  %{int(self.percent)}"
        p.drawText(QRectF(card.left() + 42, card.bottom() - 70, 420, 20), left, text)
        tiny = QFont("Segoe UI")
        tiny.setPixelSize(10)
        p.setFont(tiny)
        p.setPen(muted)
        self.paint_maker(p, card.left() + 42, card.right() - 42)
        track = QRectF(card.left() + 42, card.bottom() - 44, card.width() - 84, 3)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 40, 70, 22) if light else QColor(255, 255, 255, 22))
        p.drawRoundedRect(track, 1.5, 1.5)
        done = self.percent / 100 if self.percent is not None else max(0, min(4, self.step)) / 4
        done = max(.04, min(1.0, done))
        filled = QRectF(track.left(), track.top(), track.width() * done, track.height())
        fill = QLinearGradient(filled.topLeft(), filled.topRight())
        fill.setColorAt(0, self.accent(120))
        fill.setColorAt(1, accent)
        p.setBrush(fill)
        p.drawRoundedRect(filled, 1.5, 1.5)
        glint = QRadialGradient(QPointF(filled.right(), filled.center().y()), 9)
        glint.setColorAt(0, QColor(255, 255, 255, 230))
        glint.setColorAt(.35, self.accent(150))
        glint.setColorAt(1, self.accent(0))
        p.setBrush(glint)
        p.drawEllipse(QPointF(filled.right(), filled.center().y()), 9, 9)
        p.end()

class LoadingScene(QWidget):
    def __init__(self,parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.caption = "Preparing your workspace"
        self.pattern = self.pattern_key = None
        self.started = time.monotonic()
        self.motion = QTimer(self)
        self.motion.setInterval(32)
        self.motion.timeout.connect(self.update)
        self.animated = True

    def present(self,caption,animated):
        self.caption = caption
        self.setAccessibleName(str(msg(caption)))
        self.animated = animated
        self.started = time.monotonic()
        self.show()
        self.raise_()
        if animated:
            self.motion.start()
        else:
            self.motion.stop()
        self.update()

    def hideEvent(self,event):
        self.motion.stop()
        super().hideEvent(event)

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w,h = self.width(),self.height()
        light = getattr(self.window(),"_theme_is_light",False)
        p.fillRect(self.rect(), QColor("#f6f7f8" if light else "#131316"))
        center = QPointF(w / 2, h / 2)
        key = (w, h, self.devicePixelRatioF(), light)
        if key != self.pattern_key:       # this page is drawn many times a second: the pattern only once
            from app.widgets.backdrop import pattern_layer
            self.pattern_key, self.pattern = key, pattern_layer(self.size(), key[2], light, center)
        p.drawPixmap(0, 0, self.pattern)
        paint_mark(p, QRectF(center.x()-18, center.y()-65, 36, 36))
        p.setPen(QPen(QColor("#71787f" if light else "#b3b7bb"), 2.5, Qt.SolidLine, Qt.RoundCap))
        angle = int((time.monotonic()-self.started)*240) if self.animated else 0
        p.drawArc(QRectF(center.x()-9, center.y()-9, 18, 18), -16*angle, 16*230)
        p.setPen(QColor("#444850" if light else "#d1d4db"))
        p.drawText(QRectF(0, center.y()+18, w, 30), Qt.AlignCenter, str(msg(self.caption)))


class LiveSlideDelegate(QStyledItemDelegate):
    """A slide on the live desk's strip: its picture with rounded corners, its name under it. The slide on
    air is ringed in the sky blue and named in it; the one pointed at or chosen sits on a faint field."""
    def paint(self, painter, option, index):
        from PySide6.QtCore import QSizeF
        from PySide6.QtWidgets import QStyle
        view = option.widget
        light = getattr(view.window(), "_theme_is_light", True) if view is not None else True
        on_air = bool(index.data(Qt.UserRole + 1))
        chosen = bool(option.state & QStyle.StateFlag.State_Selected)
        over = bool(option.state & QStyle.StateFlag.State_MouseOver)
        cell = QRectF(option.rect).adjusted(3, 3, -3, -3)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(Qt.PenStyle.NoPen)
        if chosen or over:
            painter.setBrush(QColor(20, 40, 70, 16 if chosen else 10) if light else QColor(255, 255, 255, 16 if chosen else 9))
            painter.drawRoundedRect(cell, 3, 3)
        size = view.iconSize() if view is not None else QSize(134, 76)
        picture = QRectF(cell.center().x() - size.width() / 2, cell.top() + 5, size.width(), size.height())
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if isinstance(icon, QIcon) and not icon.isNull():
            ratio = view.devicePixelRatioF() if view is not None else 1.0
            pixmap = icon.pixmap(size, ratio)
            shape = QPainterPath()
            shape.addRoundedRect(picture, 3, 3)
            painter.save()
            painter.setClipPath(shape)
            fitted = QSizeF(pixmap.size()) / max(1.0, pixmap.devicePixelRatio())
            fitted.scale(picture.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding)   # fills: no dark sliver
            spot = QRectF(QPointF(0, 0), fitted)
            spot.moveCenter(picture.center())
            painter.drawPixmap(spot, pixmap, QRectF(pixmap.rect()))
            painter.restore()
        if on_air:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#ea3d14" if light else "#f2552d"), 2))
            painter.drawRoundedRect(picture.adjusted(-3, -3, 3, 3), 5, 5)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        font = QFont(option.font)
        font.setFamily("Segoe UI")
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.DemiBold if on_air else QFont.Weight.Medium)
        painter.setFont(font)
        colour = QColor("#ea3d14" if light else "#ff7a52") if on_air else QColor("#3a3f47" if light else "#c3c8d0")
        painter.setPen(colour)
        label = QRectF(cell.left() + 4, picture.bottom() + 5, cell.width() - 8, max(0.0, cell.bottom() - picture.bottom() - 5))
        painter.drawText(label, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                         painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(label.width())))
        painter.restore()

    def sizeHint(self, option, index):
        view = option.widget
        return view.gridSize() if view is not None else QSize(150, 112)


class SlideListWidget(QListWidget):
    orderChanged = Signal()
    shown = Signal()

    def showEvent(self, event):
        super().showEvent(event)
        self.shown.emit()

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

    def dropEvent(self, event):
        super().dropEvent(event)
        self.orderChanged.emit()


def real_size(widget):
    """The widget's size in the screen's own pixels.

    At 175 % or 225 % a 4K screen is not a whole number of Qt's pixels wide, so multiplying back
    comes out a pixel off; for a window on screen, Windows says the exact size."""
    ratio = max(1.0, widget.devicePixelRatioF())
    size = QSize(max(1, round(widget.width() * ratio)), max(1, round(widget.height() * ratio)))
    handle = int(widget.internalWinId() or 0) if widget.isWindow() else 0
    if sys.platform == "win32" and handle and QGuiApplication.platformName() == "windows":
        from ctypes import byref, c_void_p, windll
        from ctypes.wintypes import RECT
        area = RECT()
        if (windll.user32.GetClientRect(c_void_p(handle), byref(area))
                and abs(area.right - size.width()) <= 4 and abs(area.bottom - size.height()) <= 4):
            return QSize(area.right, area.bottom)
    return size


def sharp_scaled(pixmap, widget, size):
    """pixmap fitted into size (logical pixels) at the screen's real pixel density.

    Scaling to the logical size on a 125 % / 150 % display leaves Windows to stretch the
    picture again, which blurs it: this scales once, to the real pixels, instead."""
    ratio = max(1.0, widget.devicePixelRatioF())
    target = QSize(max(1, round(size.width() * ratio)), max(1, round(size.height() * ratio)))
    fitted = pixmap.size().scaled(target, Qt.AspectRatioMode.KeepAspectRatio)
    if abs(fitted.width() - pixmap.width()) <= 2 and abs(fitted.height() - pixmap.height()) <= 2:
        scaled = QPixmap(pixmap)       # drawn for this screen already: scaling by a pixel would only soften it
    else:
        scaled = pixmap.scaled(target, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    scaled.setDevicePixelRatio(ratio)
    return scaled


class ImageView(QLabel):
    def __init__(self, message, bare=False):
        super().__init__()
        self.bare = bare            # nothing round the slide: the panel it stands on shows
        self.original = QPixmap()
        self.message = message
        self.is_black = False
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(220)
        self.show_ground()
        set_caption(self, 'setText', message)

    def show_ground(self):
        ground = "transparent" if self.bare else "#07080b"
        self.setStyleSheet(f"QLabel {{background:{ground};color:#8a9099;border:0;border-radius:3px;}}")

    def paintEvent(self, event):
        shown = self.pixmap()
        if not self.bare or self.is_black or shown.isNull():
            return super().paintEvent(event)
        # A hairline round the slide: a white one would run into a white panel. Laid on the screen's own dots, so at
        # 125 % and 150 % the line is as wide on every side.
        from app.design import tokens
        ratio, place = self.devicePixelRatioF(), self.picture_place()
        left, top, wide, high, line = place.x(), place.y(), place.width(), place.height(), max(1, int(ratio)) / ratio
        painter = QPainter(self)
        painter.drawPixmap(QPointF(left, top), shown)
        for side in (QRectF(left, top, wide, line), QRectF(left, top + high - line, wide, line),
                     QRectF(left, top, line, high), QRectF(left + wide - line, top, line, high)):
            painter.fillRect(side, QColor(tokens(self)["rule"]))
        painter.end()

    def picture_place(self):
        """Where the slide lies in the view, on whole pixels of the screen."""
        ratio, size = self.devicePixelRatioF(), self.pixmap().deviceIndependentSize()
        zero, room = self.mapTo(self.window(), QPoint(0, 0)), QRectF(self.contentsRect())
        return QRectF(round((zero.x() + room.center().x() - size.width() / 2) * ratio) / ratio - zero.x(),
                      round((zero.y() + room.center().y() - size.height() / 2) * ratio) / ratio - zero.y(), size.width(), size.height())

    def set_image(self, path):
        """path: a file, or a picture that is loaded already."""
        self.original = path if isinstance(path, QPixmap) else QPixmap(str(path)) if path else QPixmap()
        self.is_black = False
        self.refresh()

    def set_blackout(self, enabled, white=False):
        self.is_black = enabled
        if enabled:
            self.setPixmap(QPixmap())
            set_caption(self, 'setText', "")
            self.setStyleSheet(f"background: {'#ffffff' if white else '#000000'}; border: 0;")
        else:
            self.show_ground()
            self.refresh()

    def refresh(self):
        if self.is_black:
            return
        if self.original.isNull():
            self.setPixmap(QPixmap())
            set_caption(self, 'setText', self.message)
            return
        set_caption(self, 'setText', "")
        self.setPixmap(sharp_scaled(self.original, self, self.contentsRect().size()))

    def show_moving(self, frame, fresh):
        """The same slide a moment later: only `fresh`, the new part of `frame` in its pixels, is made smaller, and the
        quick way; it is sharp again once nothing moves."""
        small = QPixmap(self.pixmap())
        ratio = small.devicePixelRatio()
        small.setDevicePixelRatio(1)
        across, down = small.width() / max(1, frame.width()), small.height() / max(1, frame.height())
        painter = QPainter(small)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for piece in fresh:
            # Whole pixels of the small picture, and one more around: no seam where the old picture goes on.
            spot = QRectF(piece.x() * across, piece.y() * down, piece.width() * across, piece.height() * down).toAlignedRect()
            spot = spot.adjusted(-1, -1, 1, 1).intersected(small.rect())
            painter.drawPixmap(QRectF(spot), frame, QRectF(spot.x() / across, spot.y() / down, spot.width() / across, spot.height() / down))
        painter.end()
        small.setDevicePixelRatio(ratio)
        self.setPixmap(small)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh()

    def event(self, event):
        # Moved to a screen with other scaling (a laptop and a TV side by side): redraw sharp there.
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            QTimer.singleShot(0, self.refresh)
        return super().event(event)


class ShownSlide(QLabel):
    """The projector's picture. While something on the slide moves, only those places are painted, straight from the
    frame that is being drawn: handing over a whole 4K picture sixty times a second took too long."""
    frame = unseen = None       # `unseen`: when a frame came that is not on the screen yet

    def setPixmap(self, pixmap):
        self.frame = self.unseen = None
        super().setPixmap(pixmap)

    def show_moving(self, frame, fresh):
        """`fresh`: the new part of `frame`, in its pixels. False when the picture on show is of another size."""
        whole = self.pixmap().size()
        grown = whole.width() / max(1, frame.width())           # above 1: a slow computer's smaller frame
        if grown < 1 or abs(frame.height() * grown - whole.height()) > 2:
            return False
        self.frame, place, ratio = frame, self.place(), grown / self.devicePixelRatioF()
        self.unseen = None if fresh.isEmpty() else time.perf_counter()
        spare = 0 if grown == 1 else 2
        for piece in fresh:
            self.update(QRectF(place.x() + piece.x() * ratio, place.y() + piece.y() * ratio, piece.width() * ratio,
                               piece.height() * ratio).toAlignedRect().adjusted(-spare, -spare, spare, spare))
        return True

    def place(self):
        size = self.pixmap().deviceIndependentSize().toSize()      # where QLabel puts it
        return QStyle.alignedRect(self.layoutDirection(), self.alignment(), size, self.contentsRect()).topLeft()

    def paintEvent(self, event):
        self.unseen = None
        if self.frame is None:
            return super().paintEvent(event)
        painter, ratio = QPainter(self), self.devicePixelRatioF()
        if self.pixmap().deviceIndependentSize().toSize() != self.size():
            painter.fillRect(self.rect(), Qt.GlobalColor.black)
        painter.translate(self.place())
        painter.scale(1 / ratio, 1 / ratio)
        if self.frame.size() == self.pixmap().size():
            painter.drawPixmap(0, 0, self.frame)
        else:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(QRectF(self.pixmap().rect()), self.frame, QRectF(self.frame.rect()))
        painter.end()


class ProjectorWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        )
        set_caption(self, 'setWindowTitle', msg("Shine Up · {0}", msg("Projector")))
        self.setWindowIcon(brand_icon())
        self.pixmap = QPixmap()
        self.is_black = False
        self.loading = False
        # Draws the slide again for this window's real size. Windows sets a full-screen window's
        # size and scaling a moment after it opens on a 4K screen: until the slide was drawn again
        # it stayed at the earlier, smaller size, stretched and soft.
        self.redraw = None
        self.redraw_timer = QTimer(self)
        self.redraw_timer.setSingleShot(True)
        self.redraw_timer.setInterval(120)
        self.redraw_timer.timeout.connect(lambda: self.redraw and self.isVisible() and self.redraw())

        self.label = ShownSlide()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("background: #000000;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)
        self.setStyleSheet("background: #000000;")

        self.loading_scene = LoadingScene(self)
        self.loading_scene.hide()

    def set_image(self, path):
        self.loading_scene.hide()
        self.loading = False
        self.pixmap = QPixmap(str(path)) if path else QPixmap()
        self.is_black = False
        self.refresh()

    def expect_picture(self):
        """The slide is drawn right after this: nothing is loaded for a moment nobody sees."""
        self.loading_scene.hide()
        self.loading = self.is_black = False

    def set_blackout(self, enabled, white=False):
        self.is_black = enabled
        self.blank_white = bool(enabled and white)
        self.refresh()
        if not enabled:
            self.redraw_timer.start()    # the screen may have changed while it was dark

    def refresh(self):
        if self.loading:
            return

        if self.is_black or self.pixmap.isNull():
            self.label.setPixmap(QPixmap())
            set_caption(self.label, 'setText', "")
            white = self.is_black and getattr(self, "blank_white", False)
            self.label.setStyleSheet(f"background: {'#ffffff' if white else '#000000'};")
            return

        if self.label.pixmap().isNull():
            set_caption(self.label, 'setText', "")
        if self.label.styleSheet() != "background: #000000;":
            self.label.setStyleSheet("background: #000000;")
        self.label.setPixmap(sharp_scaled(self.pixmap, self.label, self.label.size()))

    def event(self, event):
        # The projector usually sits on another screen, often with other scaling than the laptop.
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            QTimer.singleShot(0, self.refresh)
            self.redraw_timer.start()
        return super().event(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.loading_scene.setGeometry(self.rect())
        self.refresh()
        self.redraw_timer.start()



class FormattingScrollArea(QScrollArea):
    def wheelEvent(self, event):
        bar = self.horizontalScrollBar()
        delta = event.pixelDelta().y() or event.angleDelta().y()
        if delta and bar.maximum() > 0:
            bar.setValue(bar.value() - delta)
            event.accept()
        else:
            super().wheelEvent(event)


class GlassCommands(QFrame):
    def resizeEvent(self,event):
        from PySide6.QtGui import QRegion
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()),13,13)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 13, 13)
        painter.setClipPath(clip)
        from PySide6.QtGui import QLinearGradient
        tint = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
        light = getattr(self.window(),"_theme_is_light",False)
        tint.setColorAt(0,QColor("#fafafa" if light else "#27292d"))
        tint.setColorAt(1,QColor("#ebecee" if light else "#1b1c20"))
        painter.fillPath(clip, tint)
        painter.setPen(QColor(210, 218, 231, 110))
        painter.drawPath(clip)


class LogoButton(QToolButton):
    """The logo in the middle of the bar below; it opens the Shine Up menu and cannot be moved."""
    MARK = 60  # the mark's longer side, px (a step smaller: it stood too large beside the places)

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAutoFillBackground(False)
        self.progress = 0.0
        self.setFixedSize(84, 62)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(self.width() / 2, self.height() / 2)
        # The mark keeps its colours on every bar colour, with nothing drawn behind it.
        painter.rotate(360 * self.progress)
        if self.underMouse() or self.hasFocus() or self.isChecked():
            painter.scale(1.06, 1.06)
        from app.identity import mark_colours
        light = bool(getattr(self.window(), "_theme_is_light", True))
        paint_mark(painter, QRectF(-self.MARK / 2, -self.MARK / 2, self.MARK, self.MARK), mark_colours(light) or COLOURS)


_grounds = {}


def city_ground(size, ratio, light, accent):
    """The editor's ground, quiet and airy: pearl and sky by day, graphite glass by night, a soft light
    from above in the bar's colour and a few long, thin, sweeping lines like the edges of curved white
    buildings. Drawn once for each size and kept."""
    from app.identity import look
    trial = look(light)
    key = (size.width(), size.height(), round(ratio * 100), light, QColor(accent).rgba(), trial and trial["direction"])
    if key in _grounds:
        return _grounds[key]
    if trial:
        # A trial identity: the page is plain paper, nothing drawn on it.
        plain = QPixmap(QSize(round(max(1, size.width()) * ratio), round(max(1, size.height()) * ratio)))
        plain.setDevicePixelRatio(ratio)
        plain.fill(QColor(trial["paper"]))
        _grounds[key] = plain
        return plain
    if len(_grounds) > 6:
        _grounds.clear()
    w, h = max(1, size.width()), max(1, size.height())
    picture = QPixmap(QSize(round(w * ratio), round(h * ratio)))
    picture.setDevicePixelRatio(ratio)
    p = QPainter(picture)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    base = QLinearGradient(0, 0, 0, h)
    if light:
        base.setColorAt(0, QColor("#eef0f2"))
        base.setColorAt(.22, QColor("#f2f5f8"))
        base.setColorAt(1, QColor("#e6ebf0"))
    else:
        base.setColorAt(0, QColor("#141517"))
        base.setColorAt(.25, QColor("#090b0f"))
        base.setColorAt(1, QColor("#0b0f15"))
    p.fillRect(QRectF(0, 0, w, h), base)
    lit = QColor(accent)

    def glow(cx, cy, radius, colour, alpha):
        tint = QColor(colour)
        tint.setAlpha(alpha)
        gone = QColor(tint)
        gone.setAlpha(0)
        g = QRadialGradient(QPointF(cx, cy), radius)
        g.setColorAt(0, tint)
        g.setColorAt(1, gone)
        p.fillRect(QRectF(0, 0, w, h), g)

    # Daylight from above, and a breath of green low on the left (the terraces).
    glow(w * .52, -h * .08, max(w, h) * .75, "#f6dad3" if light else lit, 150 if light else 24)
    glow(w * .08, h * 1.02, max(w, h) * .45, "#dcefe6" if light else "#3fae8c", 120 if light else 12)
    glow(w * .95, h * .35, max(w, h) * .35, "#f8ebe8" if light else lit, 90 if light else 10)

    # Long sweeping lines: an edge of light over a faint shade, like glass on a curved facade.
    sweeps = ((-.05, .92, .30, .55, .62, .20, 1.05, .08), (-.05, 1.02, .42, .70, .70, .34, 1.05, .22),
              (.10, 1.05, .50, .86, .80, .60, 1.05, .52))
    for x0, y0, x1, y1, x2, y2, x3, y3 in sweeps:
        path = QPainterPath(QPointF(w * x0, h * y0))
        path.cubicTo(w * x1, h * y1, w * x2, h * y2, w * x3, h * y3)
        if light:
            p.setPen(QPen(QColor(150, 166, 184, 34), 1.0))
            p.drawPath(path.translated(0, 1.2))
            p.setPen(QPen(QColor(255, 255, 255, 230), 1.2))
        else:
            line = QColor(lit)
            line.setAlpha(30)
            p.setPen(QPen(line, 1.0))
        p.drawPath(path)
    # A few thin upright lines that fade out, like the light along glass towers.
    for share, top, length in ((.84, .06, .55), (.865, .14, .42), (.12, .10, .38)):
        x = w * share
        fade = QLinearGradient(0, h * top, 0, h * (top + length))
        on = QColor(255, 255, 255, 150) if light else QColor(lit.red(), lit.green(), lit.blue(), 26)
        off = QColor(on)
        off.setAlpha(0)
        fade.setColorAt(0, off)
        fade.setColorAt(.35, on)
        fade.setColorAt(1, off)
        p.fillRect(QRectF(x, h * top, 1, h * length), fade)
    p.end()
    _grounds[key] = picture
    return picture


class ShellGround(QWidget):
    """The window's middle widget. Under the slide editor it carries the editor's ground on down behind the
    bar at the foot, so the bar and the keys on it stand on the page with nothing dark round them."""

    def paintEvent(self, event):
        from PySide6.QtWidgets import QStyle, QStyleOption
        painter = QPainter(self)
        option = QStyleOption()
        option.initFrom(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, option, painter, self)
        window = self.window()
        current = window.pages.currentWidget() if hasattr(window, "pages") else None
        # The editor's page, or any page that stands on the same ground (the recycle bin, the live desk).
        page = getattr(window, "designer_page", None) if current is getattr(window, "create_page", None) else \
            (current if isinstance(current, StudioBackdrop) else None)
        if page is None or not page.isVisible():
            if current is not None and current.isVisible():
                self.paint_below_page(painter, current)
            return
        ground, top = page.ground()
        painter.setClipRect(event.rect())
        painter.drawPixmap(QPointF(top), ground)
        # The page's light and the panels' shades carry on below it, so nothing ends in a line there.
        below = QRectF(event.rect()).intersected(QRectF(0, top.y() + page.height(), self.width(), self.height()))
        if below.isEmpty():
            return
        painter.setClipRect(below)
        painter.translate(QPointF(top))
        page.paint_light(painter, below.translated(-QPointF(top)))


def _sample_foot(page):
    """The colour at the foot of a page, read off the page itself (its left margin, just above its end)."""
    from PySide6.QtCore import QRect
    picture = page.grab(QRect(3, max(0, page.height() - 3), 1, 1)).toImage()
    return picture.pixelColor(0, 0) if not picture.isNull() else None


def _paint_below_page(self, painter, page):
    """Below a page that stands on a plain ground (the library pages, settings, ...): the page's own colour
    on down behind the bar, so the window's grey never shows as a band above it."""
    from PySide6.QtCore import QTimer
    top = page.mapTo(self, QPoint())
    below = QRectF(0, top.y() + page.height(), self.width(), self.height())
    if below.height() <= 0:
        return
    from app.identity import look
    if look(bool(getattr(self.window(), "_theme_is_light", False))):
        from app import design
        painter.fillRect(below, design.wash(page)[1])     # a trial identity: the page's own foot, known at once
        return
    key = (id(page), getattr(self.window(), "_theme_is_light", None), page.width(), page.height())
    cache = self.__dict__.setdefault("_feet", {})
    if key not in cache:
        cache[key] = None
        def read():
            if page.isVisible():
                cache[key] = _sample_foot(page)
                self.update()
        QTimer.singleShot(0, read)
        return
    colour = cache[key]
    if colour is not None and colour.alpha() == 255:
        painter.fillRect(below, colour)


ShellGround.paint_below_page = _paint_below_page


class StudioBackdrop(QWidget):
    """The editor page: the city ground, and a soft shade under each floating panel."""
    def ground(self):
        """The ground and where it starts in the window's middle widget. It is drawn on down past the page
        to the window's foot, so it carries on unbroken behind the bar and the keys that stand on it."""
        from app.widgets.bar_colour import glow
        light = getattr(self.window(), "_theme_is_light", False)
        ratio = self.devicePixelRatioF() or 1.0
        shell = self.window().centralWidget() if self.window() is not None else None
        top = self.mapTo(shell, QPoint()) if shell is not None and shell.isAncestorOf(self) else QPoint()
        below = shell.height() - top.y() - self.height() if shell is not None and shell.isAncestorOf(self) else 0
        size = QSize(self.width(), self.height() + max(0, below))
        return city_ground(size, ratio, light, glow(self)), top

    def paint_field(self, painter, origin):
        painter.drawPixmap(QPointF(-origin.x(), -origin.y()), self.ground()[0])

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setClipRect(event.rect())
        self.paint_field(painter, QPoint())
        self.paint_light(painter, QRectF(event.rect()))
        painter.end()
        self.share_below()

    def paint_light(self, painter, area):
        """The slide's soft light and the panels' shades, in this page's own frame. `area`: the part to
        paint; the window's middle widget paints them on below the page too, where they fade out."""
        light = getattr(self.window(), "_theme_is_light", False)
        from app.identity import look
        trial = look(bool(light))
        if trial:
            # Shine Up's look: no light and no shades; the slide sits on a hairline.
            canvas = getattr(self.window(), "slide_canvas", None)
            if canvas is not None and canvas.isVisible() and self.isAncestorOf(canvas):
                slide = QRectF(QRect(canvas.mapTo(self, QPoint()), canvas.size()))
                painter.setPen(QPen(QColor(trial["rule"]), 1))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(slide.adjusted(-1.5, -1.5, 1.5, 1.5))
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        canvas = getattr(self.window(), "slide_canvas", None)
        if canvas is not None and canvas.isVisible() and self.isAncestorOf(canvas):
            # A soft light round the slide, as if it were lit from within: daylight by day, the bar's
            # colour by night.
            from app.widgets.bar_colour import glow
            slide = QRectF(QRect(canvas.mapTo(self, QPoint()), canvas.size()))
            aura = QColor(255, 255, 255, 140) if light else glow(self, 20)
            gone = QColor(aura)
            gone.setAlpha(0)
            halo = QRadialGradient(slide.center(), max(slide.width(), slide.height()) * .78)
            halo.setColorAt(.4, aura)
            halo.setColorAt(1, gone)
            painter.fillRect(area, halo)
        for box in self.panel_boxes():
            if not box.adjusted(-24, -24, 24, 30).intersects(area):
                continue
            for spread in range(12, 0, -2):
                painter.setBrush(QColor(20, 40, 70, 4) if light else QColor(0, 0, 0, 16))
                painter.drawRoundedRect(box.translated(0, 6).adjusted(-spread, -spread, spread, spread),
                                        FrostedSidebar.RADIUS + spread, FrostedSidebar.RADIUS + spread)

    def panel_boxes(self):
        return [panel.glass_rect().translated(QPointF(panel.mapTo(self, QPoint())))
                for panel in self.findChildren(FrostedSidebar)
                if panel.isVisible() and panel.window() is self.window()]

    def share_below(self):
        """When the light or a panel's shade has moved, the strip under the page (behind the bar) is
        painted again, so the two always meet without a seam."""
        canvas = getattr(self.window(), "slide_canvas", None)
        mark = (self.size(), getattr(self.window(), "_theme_is_light", False),
                canvas.geometry().getRect() if canvas is not None and canvas.isVisible() else None,
                tuple(box.getRect() for box in self.panel_boxes()))
        if mark == getattr(self, "_below_mark", None):
            return
        self._below_mark = mark
        shell = self.window().centralWidget() if self.window() is not None else None
        if shell is None or not shell.isAncestorOf(self):
            return
        top = self.mapTo(shell, QPoint()).y() + self.height()
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: shell.update(0, top, shell.width(), max(0, shell.height() - top)))


def hairline(widget):
    """A pen width of one whole screen pixel, so a thin edge stays sharp at 125 % or 150 % scaling."""
    ratio = widget.devicePixelRatioF() or 1.0
    return max(1, round(ratio)) / ratio


class RoundedCard(QFrame):
    """A rounded card with a thin edge, painted smoothly (style sheet corners come out jagged)."""
    RADIUS = 10

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        light = getattr(self.window(), "_theme_is_light", False)
        width = hairline(self)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(width / 2, width / 2, -width / 2, -width / 2),
                            self.RADIUS, self.RADIUS)
        painter.fillPath(path, QColor("#f7f8f9" if light else "#131316"))
        painter.setPen(QPen(QColor("#d9dce0" if light else "#303236"), width))
        painter.drawPath(path)


class PanelTab(QPushButton):
    """A side panel's page switch: plain text; the open one has a short accent bar under it, as the
    document tabs do (drawn by hand: style sheet borders come out washed out on the light theme)."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            from app.widgets.bar_colour import glow
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            # The bar's colour, with a faint halo above it: a lit edge rather than a printed line.
            halo = QLinearGradient(0, self.height() - 8, 0, self.height())
            halo.setColorAt(0, glow(self, 0))
            halo.setColorAt(1, glow(self, 46))
            painter.fillRect(QRectF(0, self.height() - 8, self.width(), 6), halo)
            painter.setBrush(glow(self))
            painter.drawRoundedRect(QRectF(0, self.height() - 2, self.width(), 2), 1, 1)
            painter.end()


class PanelTabRow(QWidget):
    """The row of page switches at a side panel's top, set off from the page by one thin line. The words get a little
    smaller in a language where they would not fit side by side."""
    sheet = None                  # the switches' style, with {size} for the letters
    fitted = None

    def fit(self):
        layout = self.layout()
        tabs = [layout.itemAt(n).widget() for n in range(layout.count()) if layout.itemAt(n).widget()] if layout else []
        if not self.sheet or not tabs:
            return
        room = self.width() - layout.spacing() * (len(tabs) - 1)
        font = QFont(tabs[0].font())
        font.setWeight(QFont.Weight.DemiBold)
        for size in (14, 13, 12, 11, 10):
            font.setPixelSize(size)
            if sum(QFontMetricsF(font).horizontalAdvance(tab.text()) + 6 for tab in tabs) <= room:
                break
        if (size, self.sheet) != self.fitted:
            self.fitted = size, self.sheet
            for tab in tabs:
                tab.setStyleSheet(self.sheet.replace("{size}", str(size)))

    def event(self, event):
        if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.Resize):
            self.fit()
        return super().event(event)

    def paintEvent(self, event):
        light = getattr(self.window(), "_theme_is_light", False)
        width = hairline(self)
        painter = QPainter(self)
        painter.fillRect(QRectF(0, self.height() - width, self.width(), width), QColor("#d9dce0" if light else "#303236"))
        painter.end()


class FrostedSidebar(QFrame):
    """The editor's side panels: floating panes of frosted glass, set in from the window's edges, with
    large soft corners, a hairline edge that is brightest along the top (as light catches glass) and a
    short line of the bar's colour lit along the top edge. The page draws their soft shade."""
    side = "left"
    RADIUS = 16
    foot = 0          # room left empty at its foot, where the insert bar reaches under it

    def set_foot(self, foot):
        if foot == self.foot:
            return
        layout = self.layout()
        if layout is not None:
            margins = layout.contentsMargins()
            layout.setContentsMargins(margins.left(), margins.top(), margins.right(),
                                      margins.bottom() - self.foot + foot)
        self.foot = foot
        self.update()
        if self.parentWidget() is not None:
            self.parentWidget().update()

    def glass_rect(self):
        return QRectF(0, 0, self.width(), max(0, self.height() - self.foot))

    def paintEvent(self, event):
        from app.widgets.bar_colour import glow
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        light = getattr(self.window(), "_theme_is_light", False)
        width = hairline(self)
        area = self.glass_rect().adjusted(width / 2, width / 2, -width / 2, -width / 2)
        from app.identity import look
        trial = look(bool(light))
        if trial and getattr(self, "plain", False):
            # A whole page (Pro, recycle bin, what's new) stands on the page itself.
            painter.fillRect(self.rect(), QColor(trial["paper"]))
            return
        if trial:
            # Shine Up's look: a flat sheet on a hairline, no glass, no lit edge.
            painter.setPen(QPen(QColor(trial["rule"]), width))
            painter.setBrush(QColor(trial["sheet"]))
            painter.drawRoundedRect(area, trial["radius"], trial["radius"])
            return
        shape = QPainterPath()
        shape.addRoundedRect(area, self.RADIUS, self.RADIUS)
        fill = QLinearGradient(0, 0, 0, area.height())
        if light:
            fill.setColorAt(0, QColor(255, 255, 255, 236))
            fill.setColorAt(1, QColor(250, 252, 254, 205))
        else:
            fill.setColorAt(0, QColor(24, 27, 34, 232))
            fill.setColorAt(1, QColor(15, 17, 22, 222))
        painter.fillPath(shape, fill)
        edge = QLinearGradient(0, 0, 0, area.height())
        if light:
            edge.setColorAt(0, QColor(255, 255, 255, 255))
            edge.setColorAt(.08, QColor(206, 214, 224, 200))
            edge.setColorAt(1, QColor(206, 214, 224, 150))
        else:
            edge.setColorAt(0, QColor(255, 255, 255, 46))
            edge.setColorAt(.1, QColor(255, 255, 255, 20))
            edge.setColorAt(1, QColor(255, 255, 255, 12))
        painter.setPen(QPen(edge, width))
        painter.drawPath(shape)
        # The bar's colour, lit along the middle of the top edge and fading towards the corners.
        top = QLinearGradient(area.left() + self.RADIUS, 0, area.right() - self.RADIUS, 0)
        top.setColorAt(0, glow(self, 0))
        top.setColorAt(.5, glow(self, 150 if light else 190))
        top.setColorAt(1, glow(self, 0))
        painter.setPen(QPen(top, max(width, 1.2)))
        painter.drawLine(QPointF(area.left() + self.RADIUS, area.top()), QPointF(area.right() - self.RADIUS, area.top()))


def studio_tool(parent, key, caption, callback):
    button = QToolButton(parent)
    set_caption(button, "setToolTip", msg(caption))
    set_caption(button, "setAccessibleName", msg(caption))
    icon = QPixmap(24, 24)
    icon.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(135, 142, 154) if key == "home" else QColor(244, 244, 253), 1.8))
    if key == "pencil":
        painter.drawLine(5, 18, 17, 6)
        painter.drawLine(8, 20, 20, 8)
        painter.drawLine(17, 6, 20, 8)
        painter.drawLine(5, 18, 4, 21)
        painter.drawLine(4, 21, 8, 20)
    elif key == "rectangle":
        painter.drawRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
    elif key == "ellipse":
        painter.drawEllipse(QRectF(3, 4, 18, 16))
    elif key == "home":
        for x, y, u, v in ((3,11,12,3),(12,3,21,11),(5,10,5,20),(5,20,19,20),(19,20,19,10)):
            painter.drawLine(x,y,u,v)
    else:
        painter.drawEllipse(QRectF(3, 3, 18, 18))
        painter.setBrush(QColor(238, 240, 242))
        painter.drawPie(QRectF(5, 5, 14, 14), 90*16, 180*16)
    painter.end()
    button.setIcon(QIcon(icon))
    button.setFixedSize(40, 32)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setStyleSheet("QToolButton {background:rgb(48,51,63);border:1px solid rgb(91,94,111);border-radius:15px;}"
                         "QToolButton:hover {background:rgb(84,90,95);border-color:rgb(245,171,153);}")
    button.clicked.connect(callback)
    return button


class CanvasSurface(QFrame):
    zoomChanged = Signal(float)
    zoom = 1.
    pan = QPointF()            # slide offset from the centred position while zoomed in
    MIN_ZOOM, MAX_ZOOM = .5, 3.

    def wheelEvent(self,event):
        # Ctrl+wheel is also what Windows sends for a touchpad pinch.
        if event.modifiers() & Qt.ControlModifier:
            anchor = self.mapFromGlobal(event.globalPosition().toPoint())
            self.zoom_at(self.zoom*zoom_factor(event), anchor)
        elif self.zoom > 1:
            move = scroll_pixels(event)
            if event.modifiers() & Qt.ShiftModifier and not move.x():
                move = QPointF(move.y(), 0)
            self.pan += move
            self.fit_slide()
        else:
            return super().wheelEvent(event)
        event.accept()

    def event(self,event):
        if event.type() == QEvent.Type.NativeGesture:
            gesture = event.gestureType()
            anchor = self.mapFromGlobal(event.globalPosition().toPoint())
            if gesture == Qt.NativeGestureType.ZoomNativeGesture:
                event.accept()
                self.zoom_at(self.zoom*(1+event.value()), anchor)
                return True
            if gesture == Qt.NativeGestureType.SmartZoomNativeGesture:
                event.accept()
                self.zoom_at(1 if self.zoom != 1 else 2, anchor)
                return True
            if gesture == Qt.NativeGestureType.PanNativeGesture:
                self.pan += event.delta()
                event.accept()
                self.fit_slide()
                return True
        return super().event(event)

    def zoom_at(self, zoom, anchor=None):
        """Zoom to `zoom`, keeping the slide point under `anchor` in place."""
        if not hasattr(self, "canvas"):
            return
        zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, round(zoom, 4)))
        if abs(zoom-1) < .04 or (self.zoom-1)*(zoom-1) < 0:
            zoom = 1.   # pause at the fitted size when a pinch passes through it
        if zoom == self.zoom:
            return
        box = QRectF(self.canvas.geometry())
        anchor = QPointF(anchor if anchor is not None else self.rect().center())
        fx = (anchor.x()-box.x())/max(1., box.width())
        fy = (anchor.y()-box.y())/max(1., box.height())
        self.zoom = zoom
        size = self.fitted_size()*zoom
        centred = QRectF(self.rect()).center()-QPointF(size.width()/2, size.height()/2)
        wanted = anchor-QPointF(fx*size.width(), fy*size.height())
        self.pan = wanted-centred
        self.fit_slide()
        self.zoomChanged.emit(self.zoom)

    def reset_zoom(self):
        self.zoom, self.pan = 1., QPointF()
        self.fit_slide()
        self.zoomChanged.emit(self.zoom)

    head_room = 0          # kept free above the slide for a strip that floats there

    def fitted_size(self):
        w = max(1, self.width() - 48)
        h = max(1, self.height() - 48 - self.head_room)
        canvas = getattr(self, "canvas", None)
        shape = QSize(getattr(canvas, "slide_w", 960), getattr(canvas, "slide_h", 540))
        return shape.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_slide()

    def showEvent(self, event):
        super().showEvent(event)
        self.fit_slide()

    def fit_slide(self):
        if not hasattr(self, "canvas"):
            return
        center = self.rect().center()
        box = QRect(QPoint(), self.fitted_size()*self.zoom)
        box.moveCenter(center)
        if self.head_room and self.zoom == 1:
            box.moveTop(max(box.top(), self.head_room + 24))
        # While the slide is bigger than the view it can be panned, but never past its own edges.
        pan_x = pan_y = 0.
        if box.width() > self.width():
            pan_x = max(self.width()-box.width()-box.x(), min(-box.x(), self.pan.x()))
        if box.height() > self.height():
            pan_y = max(self.height()-box.height()-box.y(), min(-box.y(), self.pan.y()))
        self.pan = QPointF(pan_x, pan_y)
        box.translate(round(pan_x), round(pan_y))
        self.canvas.setGeometry(box)
        self.place_music_badge()
        self.update()

    def moveEvent(self,event):
        super().moveEvent(event)
        self.place_music_badge()

    def place_music_badge(self):
        badge = getattr(self,"music_badge",None)
        if not badge or badge.isHidden() or not hasattr(self,"canvas"):
            return
        visible = self.canvas.geometry().intersected(self.rect())
        pos = self.mapTo(badge.parentWidget(),visible.bottomLeft())
        badge.setGeometry(pos.x(),pos.y()+5,visible.width(),badge.height())
        badge.raise_()

    def paintEvent(self, event):
        if not hasattr(self, "canvas"):
            return
        slide = self.canvas.geometry()
        if slide.contains(event.rect()):
            # Only the slide changed (a pen line, a moved object): the shadow round it is unchanged,
            # and repainting its 17 layers under a big slide made every pen move slow.
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setClipRegion(QRegion(self.rect()).subtracted(QRegion(slide)))   # the slide hides the rest
        rect = QRectF(slide).translated(0, 4)
        for spread in range(17, 0, -1):
            light = getattr(self.window(), "_theme_is_light", False)
            alpha = (1 if spread > 7 else 3) if light else (3 if spread > 7 else 9)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(rect.adjusted(-spread, -spread, spread, spread), spread, spread)


# While typing on the slide these still go to the window; every other key stays with the text.
WINDOW_KEYS = {"Ctrl+S", "Ctrl+Shift+S", "Ctrl+P", "Ctrl+F", "Ctrl+M", "F5", "Shift+F5", "F11"}


def keeps_key(event):
    """Whether a text being typed on the slide takes this key before the window's shortcuts do."""
    return QKeySequence(event.keyCombination()).toString() not in WINDOW_KEYS


class InlineTextEdit(QTextEdit):
    def wheelEvent(self,event):
        if event.modifiers() & Qt.ControlModifier:
            self.parentWidget().wheelEvent(event)
        else:
            super().wheelEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            event.setAccepted(keeps_key(event))
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            canvas = self.parentWidget()             # the object stays chosen, as after a click; Esc once more lets go of it
            canvas.fresh_text = None
            canvas.finish_inline_edit()
            canvas.setFocus()
            return
        held = event.modifiers()
        if event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal) and held & Qt.KeyboardModifier.ControlModifier \
                and not held & Qt.KeyboardModifier.AltModifier and hasattr(self.parentWidget(), "set_script"):
            self.parentWidget().set_script("up" if event.key() == Qt.Key.Key_Plus else "down")
            event.accept()
            return
        look = {Qt.Key.Key_B: "bold", Qt.Key.Key_I: "italic", Qt.Key.Key_U: "underline"}.get(event.key())
        if look and held == Qt.KeyboardModifier.ControlModifier and hasattr(self.parentWidget(), "lookAsked"):
            self.parentWidget().lookAsked.emit(look)
            event.accept()
            return
        from app import lists
        if lists.key_press(self, event):        # Tab levels, Enter / Backspace on list items
            event.accept()
            return
        super().keyPressEvent(event)
        lists.after_key(self, event)            # "- " or "1. " at a line's start starts a list
        event.accept()  # Keep unhandled editing keys from reaching canvas actions.

    def insertFromMimeData(self, source):
        first = self.textCursor().blockNumber()
        super().insertFromMimeData(source)
        from app import lists
        lists.after_paste(self, first, self.textCursor().blockNumber())

    def paintEvent(self, event):
        super().paintEvent(event)
        from app.lists import paint_editor_marks
        paint_editor_marks(self)

    def contextMenuEvent(self, event):
        # On a misspelled word: its suggestions, Add to dictionary and Ignore.
        from app.spelling import fill_menu, word_at
        if word_at(self, event.pos()) is not None:
            from app.core import presentation_menu
            menu = presentation_menu(self)
            fill_menu(self, menu, event.pos())
            menu.exec(event.globalPos())
            menu.deleteLater()
            return
        canvas = self.parentWidget()
        point = self.mapTo(canvas, event.pos())
        canvas.finish_inline_edit()
        canvas.open_item_menu(*canvas.scene_position(point), event.globalPos(), canvas.selected)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        taken = self.window().focusWidget()
        if event.reason() == Qt.FocusReason.MouseFocusReason and taken is not None and taken.objectName() == "inspectorScroll":
            # B, I, x²… take no focus, so Qt gives it to the panel they lie on. The writing goes on, its marked words stay marked.
            QTimer.singleShot(0, self, self.setFocus)
            return
        if (event.reason() != Qt.FocusReason.PopupFocusReason
                and getattr(self.parentWidget(), 'inline_editor', None) is self):
            self.parentWidget().finish_inline_edit()

class LiveIconButton(QPushButton):
    def __init__(self,kind,caption,action):
        super().__init__()
        from PySide6.QtCore import QVariantAnimation
        self.kind = kind
        self.navigation = kind in ("previous","next")
        diameter = 44 if self.navigation or kind=="playback" else 34
        self.diameter = diameter
        self.setFixedSize(diameter,diameter+3)        # 3 px under it for its shade
        self.setCheckable(not self.navigation )
        self.setCursor(Qt.PointingHandCursor)
        set_caption(self,"setToolTip",caption)
        set_caption(self,"setAccessibleName",caption)
        self.pulse = QVariantAnimation(self)
        self.pulse.setDuration(240)
        self.pulse.setStartValue(0.0)
        self.pulse.setKeyValueAt(0.32,1.0)
        self.pulse.setEndValue(0.0)
        self.pulse.valueChanged.connect(lambda _:self.update())
        self.clicked.connect(self.animate_press)
        self.clicked.connect(action)

    def animate_press(self):
        if self.window().settings.get("animations_enabled",True):
            self.pulse.stop()
            self.pulse.start()

    def paintEvent(self,event):
        # A round key, flat as the desk's other keys. When on (hold, blackout) it takes the accent.
        from app.widgets.live_keys import ACCENT, ink as key_ink, key_state, paint_key
        light = getattr(self.window(),"_theme_is_light",True)
        on = self.isChecked()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pulse = self.pulse.currentValue() or 0
        box = QRectF(0, 0, self.diameter, self.diameter + 3)
        paint_key(painter, box, light, key_state(self), on, self.diameter / 2, self.isEnabled())
        ink = key_ink(light, on, self.isEnabled())
        if self.kind == "next" and self.isEnabled():
            ink = QColor(ACCENT if light else "#ff7a52")
        painter.translate(self.width()/2,(self.height()-3)/2)
        scale = 1-0.09*pulse
        painter.scale(scale,scale)
        painter.setPen(QPen(ink,2.2,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        if self.navigation:
            direction = 1 if self.kind=="next" else -1
            painter.translate(direction*pulse*2,0)
            painter.drawLine(-8*direction,0,8*direction,0)
            path = QPainterPath(QPointF(2*direction,-6))
            path.lineTo(8*direction,0)
            path.lineTo(2*direction,6)
            painter.drawPath(path)
        elif self.kind=="playback" and not self.isChecked():
            triangle = QPainterPath(QPointF(-4.5,-7))
            triangle.lineTo(7,0)
            triangle.lineTo(-4.5,7)
            triangle.closeSubpath()
            painter.fillPath(triangle,ink)
        elif self.kind in ("hold","playback"):
            painter.drawLine(-3,-6,-3,6)
            painter.drawLine(3,-6,3,6)
        elif self.kind=="captions":
            painter.setPen(QPen(ink,1.9,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            painter.drawRoundedRect(QRectF(-8.5,-6.5,17,13),2,2)
            for left,right,y in ((-5,-.5,-.5),(2.5,5,-.5),(-5,-3,3),(-.5,5,3)):
                painter.drawLine(QPointF(left,y),QPointF(right,y))
        else:
            painter.drawRoundedRect(QRectF(-8,-6,16,11),2,2)
            painter.drawLine(-3,8,3,8)
            painter.drawLine(-7,6,7,-7)
        painter.end()

    def event(self, event):
        # A style sheet's button rules would stretch the round key: it keeps its own size.
        handled = super().event(event)
        target = QSize(self.diameter, self.diameter + 3)
        if event.type() in (QEvent.Type.Polish, QEvent.Type.StyleChange, QEvent.Type.Show, QEvent.Type.Resize) \
                and (self.minimumSize() != target or self.maximumSize() != target):
            self.setFixedSize(self.diameter, self.diameter + 3)
        return handled

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class ToggleSwitch(QAbstractButton):
    """A pill-shaped on/off switch that looks the same in both themes."""

    def __init__(self, caption=None, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(40, 22)
        if caption is not None:
            set_caption(self, "setAccessibleName", caption)
        self._position = 0.0
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(140)
        self.slide.valueChanged.connect(self._move_knob)
        self.toggled.connect(self._animate)

    def _move_knob(self, value):
        self._position = float(value)
        self.update()

    def _animate(self, checked):
        target = 1.0 if checked else 0.0
        settings = getattr(self.window(), "settings", {})
        self.slide.stop()
        if self.isVisible() and settings.get("animations_enabled", True):
            self.slide.setStartValue(self._position)
            self.slide.setEndValue(target)
            self.slide.start()
        else:
            self._move_knob(target)

    def setChecked(self, checked):
        super().setChecked(checked)
        if self.slide.state() != QVariantAnimation.State.Running:
            self._position = 1.0 if self.isChecked() else 0.0
            self.update()

    def sizeHint(self):
        return QSize(40, 22)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        light = getattr(self.window(), "_theme_is_light", True)
        off_track, off_edge, knob_off = (("#d5d7dc", "#c3c6cc", "#ffffff") if light
                                         else ("#3a3d42", "#4a4e55", "#c9ccd2"))
        on_track = QColor("#e0461f" if light else "#ee623f")      # the app's sky accent
        track = QColor(off_track)
        mix = self._position
        track = QColor.fromRgbF(track.redF() + (on_track.redF() - track.redF()) * mix,
                                track.greenF() + (on_track.greenF() - track.greenF()) * mix,
                                track.blueF() + (on_track.blueF() - track.blueF()) * mix)
        if self.underMouse() and self.isEnabled():
            track = track.lighter(108) if not light else track.darker(104)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.45)
        body = QRectF(1, 1, self.width() - 2, self.height() - 2)
        radius = body.height() / 2
        painter.setPen(QPen(QColor(off_edge), 1) if mix < 0.5 else Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(body, radius, radius)
        if self.hasFocus() and self.focusPolicy() != Qt.FocusPolicy.NoFocus and event is not None:
            painter.setPen(QPen(QColor("#ff7a52"), 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(body.adjusted(-0.5, -0.5, 0.5, 0.5), radius, radius)
        diameter = body.height() - 6
        x = body.left() + 3 + (body.width() - 6 - diameter) * mix
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff") if mix >= 0.5 else QColor(knob_off))
        painter.drawEllipse(QRectF(x, body.top() + 3, diameter, diameter))
        painter.end()


class ElidedLabel(QLabel):
    """A one-line label that shortens its text with "…" instead of growing its parent."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.setFont(self.font())
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        painter.drawText(self.rect(), int(self.alignment() | Qt.AlignmentFlag.AlignVCenter), text)
        painter.end()
