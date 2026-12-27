"""The account window: sign in (the first time makes the account), then your profile, your presentations in the
cloud, share codes and what follows you to other computers."""
import base64
import re
import threading
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QDateTime, QIODevice, QLocale, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from app.account import EMAIL_SIGN_IN, AccountError, NotPro, account, run_async, sign_in_options, signals
from app.core import msg
from app.import_dialogs import colors_for


def avatar_pixmap(name, picture=None, size=64, ring=None):
    """A round picture, or the initials on a disc in the app's muted violet."""
    pix = QPixmap(size * 2, size * 2)
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    circle = QPainterPath()
    circle.addEllipse(QRectF(1, 1, size - 2, size - 2))
    image = QImage()
    if picture:
        try:
            image.loadFromData(base64.b64decode(picture.split(",", 1)[-1]))
        except (ValueError, TypeError):
            image = QImage()
    if not image.isNull():
        p.setClipPath(circle)
        side = min(image.width(), image.height())
        crop = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
        p.drawImage(QRectF(0, 0, size, size), crop)
        p.setClipping(False)
    else:
        from PySide6.QtGui import QLinearGradient
        disc = QLinearGradient(0, 0, size, size)          # the logo's sky running into its violet
        disc.setColorAt(0, QColor("#f36541"))
        disc.setColorAt(1, QColor("#f0603c"))
        p.fillPath(circle, disc)
        words = [w for w in (name or "?").split() if w] or ["?"]
        initials = (words[0][0] + (words[1][0] if len(words) > 1 else "")).upper()
        font = QFont("Segoe UI")
        font.setPixelSize(int(size * .38))
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, initials)
    if ring:
        p.setPen(QPen(QColor(ring), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    p.end()
    return pix


def picture_data_url(path, side=256):
    """A small square JPEG of the chosen picture, as a data URL for the profile."""
    image = QImage(str(path))
    if image.isNull():
        return None
    image = image.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         Qt.TransformationMode.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPEG", 85)
    return "data:image/jpeg;base64," + bytes(QByteArray(buffer.data()).toBase64()).decode()


# Google's own "G", as its sign-in button rules ask: four outlines in a 48 x 48 box.
GOOGLE_MARK = (
    ("#EA4335", "M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19"
                "C12.43 13.72 17.74 9.5 24 9.5z"),
    ("#F36643", "M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6"
                "c4.51-4.18 7.09-10.36 7.09-17.65z"),
    ("#FBBC05", "M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24"
                "c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"),
    ("#34A853", "M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91"
                "l-7.98 6.19C6.51 42.62 14.62 48 24 48z"),
)


def outline_path(text):
    """A QPainterPath from the few SVG path commands used above (M, C, c, s, l, H, h, v, z)."""
    path, x, y, control = QPainterPath(), 0.0, 0.0, (0.0, 0.0)
    for command, numbers in re.findall(r"([A-Za-z])([^A-Za-z]*)", text):
        values = [float(n) for n in re.findall(r"-?(?:\d*\.\d+|\d+)", numbers)]
        if command == "z":
            path.closeSubpath()
            continue
        step = {"M": 2, "l": 2, "H": 1, "h": 1, "v": 1, "C": 6, "c": 6, "s": 4}[command]
        for i in range(0, len(values), step):
            v = values[i:i + step]
            if command in "Ccs":
                dx, dy = (0, 0) if command == "C" else (x, y)
                first = (2 * x - control[0], 2 * y - control[1]) if command == "s" else (v[0] + dx, v[1] + dy)
                control = (v[-4] + dx, v[-3] + dy)
                x, y = v[-2] + dx, v[-1] + dy
                path.cubicTo(*first, *control, x, y)
                continue
            if command == "M":
                x, y = v
                path.moveTo(x, y)
            else:
                dx, dy = {"l": lambda: v, "H": lambda: (v[0] - x, 0), "h": lambda: (v[0], 0), "v": lambda: (0, v[0])}[command]()
                x, y = x + dx, y + dy
                path.lineTo(x, y)
            control = (x, y)
    return path


def size_text(size):
    """A file size in the app's language: 3,4 MB or 5 GB."""
    size = size / (1024 * 1024)
    unit = "MB"
    if size >= 1024:
        size, unit = size / 1024, "GB"
    return f"{QLocale().toString(float(size), 'f', 0 if size >= 100 or float(size).is_integer() else 1)} {unit}"


def day_text(stamp):
    return QLocale().toString(QDateTime.fromString(str(stamp), Qt.DateFormat.ISODate).toLocalTime().date(), "d MMMM yyyy")


def account_colours(host):
    """The shell's greys with the app's sky blue for what is primary."""
    c = dict(colors_for(host))
    c.update(accent="#e0461f", accent_hi="#c43a17") if c["light"] else c.update(accent="#d0421f", accent_hi="#ee623f")
    return c


class AccountDialog(QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.account = account()
        self.browser_try = None      # the Event that gives up on the sign-in open in the browser
        self.profile = {}
        self.setObjectName("accountDialog")
        self.setWindowTitle(str(msg("Shine Up account")))
        self.setModal(True)
        self.setMinimumWidth(500)
        self.setStyleSheet(self.style_for(account_colours(host)))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 22)
        outer.setSpacing(0)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages)
        self.status = QLabel()
        self.status.setObjectName("accountStatus")
        self.status.setWordWrap(True)
        self.status.hide()
        outer.addSpacing(10)
        outer.addWidget(self.status)
        self.build_sign_in()
        self.build_code()
        self.build_browser()
        self.build_signed_in()
        self.pages.currentChanged.connect(self.fit)
        self.fit()
        if self.account.signed_in:
            self.show_signed_in()
        else:
            self.pages.setCurrentIndex(0)

    # ----- look ----------------------------------------------------------------------------------
    @staticmethod
    def style_for(c):
        bad, good = ("#b4234a", "#1e7a45") if c["light"] else ("#f0a7b4", "#9be3b5")
        return f"""
        QDialog#accountDialog {{ background: {c["back"]}; }}
        QLabel {{ color: {c["ink"]}; background: transparent; }}
        QLabel#accountTitle {{ font-size: 15pt; font-weight: 600; }}
        QLabel#accountLead, QLabel#accountHint, QLabel#accountEmail {{ color: {c["muted"]}; }}
        QLabel#accountSection {{ color: {c["muted"]}; font-size: 9pt; font-weight: 600; }}
        QLabel#accountStatus {{ color: {bad}; }}
        QLabel#accountStatus[good="true"] {{ color: {good}; }}
        QFrame#accountPlan, QFrame#accountCard {{ background: {c["card"]}; border: 1px solid {c["line"]}; border-radius: 12px; }}
        QFrame#accountCard QLineEdit {{ background: transparent; border: 1px solid transparent; font-size: 12pt; font-weight: 600; padding: 4px 6px; }}
        QFrame#accountCard QLineEdit:hover {{ border-color: {c["line"]}; }}
        QFrame#accountCard QLineEdit:focus {{ border-color: {c["accent_hi"]}; background: {c["back"]}; }}
        QLabel#accountEmpty {{ color: {c["muted"]}; padding: 10px 2px; }}
        QLabel#accountPlanName {{ font-size: 11pt; font-weight: 600; }}
        QProgressBar {{ background: {c["track"]}; border: 0; border-radius: 3px; }}
        QProgressBar::chunk {{ background: {c["accent_hi"]}; border-radius: 3px; }}
        QLineEdit {{ background: {c["card"]}; color: {c["ink"]}; border: 1px solid {c["line"]}; border-radius: 8px;
            padding: 7px 10px; font-size: 10pt; selection-background-color: {c["accent"]}; selection-color: white; }}
        QLineEdit:focus {{ border-color: {c["accent_hi"]}; }}
        QPushButton {{ min-height: 0; }}
        QPushButton#accountPrimary {{ background: {c["accent"]}; color: white; border: 1px solid {c["accent"]};
            border-radius: 8px; padding: 7px 16px; font-weight: 600; font-size: 9.5pt; }}
        QPushButton#accountPrimary:hover {{ background: {c["accent_hi"]}; border-color: {c["accent_hi"]}; }}
        QPushButton#accountPrimary:disabled {{ background: {c["track"]}; border-color: {c["line"]}; color: {c["muted"]}; }}
        QPushButton#accountSecondary, QPushButton#accountProvider {{ background: {c["card"]}; color: {c["ink"]};
            border: 1px solid {c["line"]}; border-radius: 8px; padding: 7px 14px; font-weight: 600; font-size: 9.5pt; }}
        QPushButton#accountProvider {{ padding: 9px 14px; font-size: 10pt; }}
        QPushButton#accountSecondary:hover, QPushButton#accountProvider:hover {{ background: {c["pick"]};
            border-color: {c["accent_hi"]}; }}
        QPushButton#accountSecondary:disabled, QPushButton#accountProvider:disabled {{ color: {c["muted"]}; }}
        QPushButton#accountLink {{ background: transparent; color: {c["muted"]}; border: none; padding: 2px 0;
            font-size: 9.5pt; font-weight: 400; text-align: left; text-decoration: underline; }}
        QPushButton#accountLink:hover {{ color: {c["ink"]}; }}
        QListWidget {{ background: {c["card"]}; color: {c["ink"]}; border: 1px solid {c["line"]}; border-radius: 10px;
            padding: 4px; outline: 0; font-size: 10pt; }}
        QListWidget::item {{ padding: 7px 6px; border-radius: 6px; }}
        QListWidget::item:selected {{ background: {c["pick"]}; color: {c["ink"]}; }}
        QStackedWidget, QStackedWidget > QWidget, QWidget#accountPart, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
        QScrollBar:vertical {{ background: {c["back"]}; border: 0; width: 8px; margin: 0; }}
        QScrollBar::handle:vertical {{ background: {c["line"]}; border-radius: 3px; min-height: 32px; margin: 0 1px; }}
        QScrollBar::handle:vertical:hover {{ background: {c["muted"]}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        QFrame#accountRule {{ background: {c["line"]}; border: 0; }}
        """

    def label(self, text, name=None, wrap=False):
        widget = QLabel(str(msg(text)) if text else "")
        if name:
            widget.setObjectName(name)
        widget.setWordWrap(wrap)
        return widget

    def button(self, text, name, callback):
        widget = QPushButton(str(msg(text)))
        widget.setObjectName(name)
        widget.setCursor(Qt.CursorShape.PointingHandCursor)
        widget.clicked.connect(callback)
        return widget

    def say(self, text, good=False):
        self.status.setProperty("good", "true" if good else "false")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(str(msg(text)) if text else "")
        self.status.setVisible(bool(text))
        self.fit()

    def busy(self, on):
        for widget in self.findChildren(QPushButton):
            if widget.objectName() in ("accountPrimary", "accountProvider", "accountSecondary"):
                widget.setEnabled(not on)
        if on:
            self.say("")
        else:
            self.refresh_cloud_buttons()      # these need a presentation picked

    def work(self, job, done=None, waiting=True):
        if waiting:
            self.busy(True)

        def finished(result):
            self.busy(False)
            if done:
                done(result)

        def failed(text):
            self.busy(False)
            self.say(text)

        run_async(self, job, finished, failed)

    # ----- signing in -------------------------------------------------------------------------------
    def build_sign_in(self):
        """Google and Microsoft first; a code by email below them once its mail server is there."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.label("Sign in to Shine Up", "accountTitle"))
        layout.addSpacing(18)
        self.provider_box = QWidget()
        self.provider_box.setObjectName("accountPart")
        box = QVBoxLayout(self.provider_box)
        box.setContentsMargins(0, 0, 0, 10)
        box.setSpacing(8)
        self.provider_buttons = {}
        for provider, caption in (("google", "Continue with Google"), ("azure", "Continue with Microsoft")):
            button = self.button(caption, "accountProvider", lambda checked=False, p=provider: self.browser_sign_in(p))
            button.setIcon(QIcon(self.provider_mark(provider)))
            button.setIconSize(QSize(26, 18))      # the mark is 18 wide; the rest keeps it off the words
            button.hide()
            box.addWidget(button)
            self.provider_buttons[provider] = button
        self.provider_box.hide()
        layout.addWidget(self.provider_box)
        self.email_box = self.build_email()
        self.email_box.hide()
        layout.addWidget(self.email_box)
        # What the sign-in server has switched on comes a moment later.
        self.provider_note = self.label("Checking how you can sign in…", "accountHint", True)
        layout.addWidget(self.provider_note)
        self.retry_link = self.button("Try again", "accountLink", self.ask_providers)
        self.retry_link.hide()
        layout.addWidget(self.retry_link)
        layout.addSpacing(16)
        foot = QHBoxLayout()
        foot.addWidget(self.button("What Shine Up stores", "accountLink", self.open_privacy))
        foot.addStretch(1)
        layout.addLayout(foot)
        layout.addStretch(1)
        self.pages.addWidget(page)
        self.ask_providers()

    def build_email(self):
        part = QWidget()
        part.setObjectName("accountPart")
        layout = QVBoxLayout(part)
        layout.setContentsMargins(0, 2, 0, 12)
        layout.setSpacing(8)
        self.email_divider = QWidget()
        self.email_divider.setObjectName("accountPart")
        divider = QHBoxLayout(self.email_divider)
        divider.setContentsMargins(0, 0, 0, 4)
        divider.setSpacing(10)
        for piece in ("line", "or", "line"):
            if piece == "or":
                divider.addWidget(self.label("or", "accountHint"))
                continue
            line = QFrame()
            line.setObjectName("accountRule")
            line.setFixedHeight(1)
            divider.addWidget(line, 1)
        layout.addWidget(self.email_divider)
        self.email_field = QLineEdit()
        self.email_field.setPlaceholderText(str(msg("Email")))
        self.email_field.setMaxLength(254)
        self.email_field.returnPressed.connect(self.ask_code)
        layout.addWidget(self.email_field)
        self.email_button = self.button("Email me a code", "accountPrimary", self.ask_code)
        layout.addWidget(self.email_button)
        return part

    def ask_providers(self):
        self.retry_link.hide()
        self.provider_note.setText(str(msg("Checking how you can sign in…")))
        self.provider_note.show()

        def unknown(text):
            self.provider_note.setText(str(msg(text)))
            self.retry_link.show()
            self.fit()
        run_async(self, sign_in_options, self.show_providers, unknown)

    def show_providers(self, switched_on):
        for provider, button in self.provider_buttons.items():
            button.setVisible(bool(switched_on.get(provider)))
        others = any(switched_on.get(p) for p in self.provider_buttons)
        email = bool(EMAIL_SIGN_IN and switched_on.get("email"))
        any_on = others or email
        self.provider_box.setVisible(others)
        self.email_box.setVisible(email)
        self.email_divider.setVisible(others)
        self.provider_note.setText(str(msg("The first time you sign in, your account is made too." if any_on
                                           else "Signing in is not open yet.")))
        self.fit()

    @staticmethod
    def open_privacy():
        from app.phone_remote import PRIVACY_PAGE
        from app.slide_links import open_address
        open_address(PRIVACY_PAGE)

    def fit(self, _page=None):
        """The sign-in pages are short and the account page is tall: the window follows the one that shows."""
        if self.pages.count() < 4:
            return      # still being built
        for index in range(self.pages.count()):
            rule = QSizePolicy.Policy.Preferred if index == self.pages.currentIndex() else QSizePolicy.Policy.Ignored
            self.pages.widget(index).setSizePolicy(QSizePolicy.Policy.Preferred, rule)
        tall = 0
        if self.pages.currentIndex() == 3:      # as tall as what the plan shows, then it scrolls
            page = self.pages.widget(3).widget()
            page.layout().activate()
            inside = max(self.width(), 560) - self.layout().contentsMargins().left() * 2 - 8
            tall = min(640, max(page.layout().totalHeightForWidth(inside), page.layout().totalSizeHint().height()))
        self.pages.widget(3).setMinimumHeight(tall)
        self.pages.updateGeometry()
        self.layout().activate()
        width = max(self.minimumWidth(), 560 if self.pages.currentIndex() == 3 else 0)
        self.resize(width, max(self.heightForWidth(width), self.minimumSizeHint().height()))

    def show_signed_out(self, text):
        self.pages.setCurrentIndex(0)
        self.say(text, True)

    @staticmethod
    def provider_mark(provider):
        pix = QPixmap(52, 36)
        pix.setDevicePixelRatio(2)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if provider == "azure":
            for (x, y), color in zip(((1, 1), (10, 1), (1, 10), (10, 10)), ("#F25022", "#7FBA00", "#E1380E", "#FFB900")):
                p.fillRect(QRectF(x, y, 7.4, 7.4), QColor(color))
        else:
            p.scale(18 / 48, 18 / 48)
            for color, outline in GOOGLE_MARK:
                p.fillPath(outline_path(outline), QColor(color))
        p.end()
        return pix

    def entered_email(self):
        email = self.email_field.text().strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]+", email):
            self.say("Check the email address.")
            self.email_field.setFocus()
            return None
        return email

    # ----- email code ------------------------------------------------------------------------------
    def build_code(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.label("Enter the code", "accountTitle"))
        layout.addSpacing(6)
        self.code_lead = self.label("", "accountLead", True)
        layout.addWidget(self.code_lead)
        layout.addSpacing(4)
        layout.addWidget(self.label("Not there? Look in your spam folder too.", "accountHint", True))
        layout.addSpacing(16)
        self.code_field = QLineEdit()
        self.code_field.setMaxLength(16)      # pasted with spaces, too
        self.code_field.setPlaceholderText("123456")
        self.code_field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_field.setStyleSheet("font-size: 18pt; letter-spacing: 6px;")
        self.code_field.returnPressed.connect(self.check_code)
        layout.addWidget(self.code_field)
        layout.addSpacing(10)
        layout.addWidget(self.button("Sign in", "accountPrimary", self.check_code))
        row = QHBoxLayout()
        row.addWidget(self.button("Back", "accountLink", lambda: (self.pages.setCurrentIndex(0), self.say(""))))
        row.addStretch(1)
        row.addWidget(self.button("Send a new code", "accountLink", self.ask_code))
        layout.addSpacing(4)
        layout.addLayout(row)
        layout.addStretch(1)
        self.pages.addWidget(page)

    def ask_code(self):
        again = self.pages.currentIndex() == 1
        email = self.code_email if again else self.entered_email()
        if not email or not self.email_button.isEnabled():
            return
        self.code_email = email

        def sent(_):
            self.code_lead.setText(str(msg("We emailed a sign-in code to {0}. It works for a few minutes.", email)))
            self.pages.setCurrentIndex(1)
            self.code_field.clear()
            self.code_field.setFocus()
            self.say("We sent a new code. The old one no longer works." if again else "", True)
        self.work(lambda: self.account.send_code(email), sent)

    def check_code(self):
        code = "".join(self.code_field.text().split())
        if len(code) < 6 or not code.isdigit():
            self.say("Enter the code from the email.")
            return
        self.work(lambda: self.account.verify_code(self.code_email, code), lambda _: self.signed_in_now())

    # ----- Google / Microsoft ----------------------------------------------------------------------------
    def build_browser(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label("Continue in your browser", "accountTitle"))
        layout.addSpacing(6)
        layout.addWidget(self.label(
            "We opened your web browser. Sign in there; Shine Up continues on its own when you are done.",
            "accountLead", True))
        layout.addSpacing(16)
        layout.addWidget(self.button("Cancel", "accountLink", self.cancel_browser))
        layout.addStretch(1)
        self.pages.addWidget(page)

    def browser_sign_in(self, provider):
        self.say("")
        self.pages.setCurrentIndex(2)
        self.browser_try = this_try = threading.Event()

        def done(_):
            if self.browser_try is not this_try:
                return
            self.browser_try = None
            self.signed_in_now()
            self.raise_()
            self.activateWindow()

        def failed(text):
            if self.browser_try is this_try:
                self.browser_try = None
                self.pages.setCurrentIndex(0)
                self.say(text)
        run_async(self, lambda: self.account.sign_in_with(provider, this_try), done, failed)

    def cancel_browser(self):
        if self.browser_try:
            self.browser_try.set()
            self.browser_try = None
        self.pages.setCurrentIndex(0)

    # ----- signed in -----------------------------------------------------------------------------------
    def build_signed_in(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(0)
        card = QFrame()
        card.setObjectName("accountCard")
        head = QHBoxLayout(card)
        head.setContentsMargins(14, 12, 14, 12)
        head.setSpacing(14)
        self.avatar = QPushButton()
        self.avatar.setFixedSize(68, 68)
        self.avatar.setIconSize(QSize(64, 64))
        self.avatar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.avatar.setStyleSheet("QPushButton {background: transparent; border: none; border-radius: 34px;}")
        self.avatar.setToolTip(str(msg("Change picture")))
        self.avatar.clicked.connect(self.change_picture)
        head.addWidget(self.avatar)
        names = QVBoxLayout()
        names.setSpacing(4)
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(60)
        self.name_edit.setPlaceholderText(str(msg("Your name")))
        self.name_edit.editingFinished.connect(self.save_name)
        self.email_label = self.label("", "accountEmail")
        self.email_label.setContentsMargins(7, 0, 0, 0)      # under the name's text, not its frame
        names.addWidget(self.name_edit)
        names.addWidget(self.email_label)
        head.addLayout(names, 1)
        layout.addWidget(card)
        layout.addSpacing(16)

        layout.addWidget(self.build_plan())
        # The cloud shows once the account's plan is known (see show_plan).
        self.cloud_part = QWidget()
        self.cloud_part.setObjectName("accountPart")
        self.cloud_part.hide()
        page_layout, layout = layout, QVBoxLayout(self.cloud_part)
        layout.setContentsMargins(0, 0, 0, 18)
        layout.setSpacing(0)
        self.cloud_empty = self.label("The cloud is empty", "accountEmpty")
        self.cloud_empty.hide()
        layout.addWidget(self.cloud_empty)
        self.cloud_list = QListWidget()
        self.cloud_list.setFixedHeight(124)
        self.cloud_list.itemSelectionChanged.connect(self.refresh_cloud_buttons)
        layout.addWidget(self.cloud_list)
        layout.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.backup_button = self.button("Back up", "accountPrimary", self.back_up_all)
        self.backup_button.setToolTip(str(msg("Back up all now")))
        self.download_button = self.button("Download", "accountSecondary", self.download_selected)
        self.share_button = self.button("Share with a code", "accountSecondary", self.share_selected)
        self.remove_button = self.button("Remove", "accountSecondary", self.remove_selected)
        for button in (self.backup_button, self.download_button, self.share_button, self.remove_button):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        layout = page_layout
        layout.addWidget(self.cloud_part)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.share_code = QLineEdit()
        self.share_code.setPlaceholderText(str(msg("Share code")))
        self.share_code.setMaxLength(24)
        self.share_code.returnPressed.connect(self.open_code)
        row.addWidget(self.share_code, 1)
        go = self.button("→", "accountSecondary", self.open_code)
        go.setToolTip(str(msg("Open a shared presentation")))
        row.addWidget(go)
        layout.addLayout(row)
        layout.addSpacing(18)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.button("Sign out", "accountLink", self.sign_out), 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        # Centred, or the row would be no taller than this thin link and cut the button beside it.
        row.addWidget(self.button("Account settings", "accountLink", self.open_account_settings), 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(row)
        layout.addStretch(1)
        scroll.setWidget(page)
        self.pages.addWidget(scroll)

    def build_plan(self):
        """What the account has: free, or Pro with its end date and how full its cloud space is."""
        self.plan_part = QWidget()
        self.plan_part.setObjectName("accountPart")
        self.plan_part.hide()
        outer = QVBoxLayout(self.plan_part)
        outer.setContentsMargins(0, 0, 0, 18)
        outer.setSpacing(6)
        card = QFrame()
        card.setObjectName("accountPlan")
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 11, 14, 12)
        layout.setSpacing(4)
        self.plan_name = self.label("", "accountPlanName")
        self.plan_text = self.label("", "accountHint", True)
        self.plan_bar = QProgressBar()
        self.plan_bar.setTextVisible(False)
        self.plan_bar.setFixedHeight(6)
        self.plan_bar.setRange(0, 1000)
        self.plan_used = self.label("", "accountHint")
        layout.addWidget(self.plan_name)
        layout.addWidget(self.plan_text)
        layout.addSpacing(4)
        layout.addWidget(self.plan_bar)
        layout.addWidget(self.plan_used)
        return self.plan_part

    def show_plan(self, plan, rows):
        """`plan` is None when the server has no plans: then nothing is held back here, nor before Pro is on sale."""
        from app.pro import ENFORCED
        pro = plan is None or plan["plan"] == "pro"
        backs_up = pro or not ENFORCED
        # A free account that never had Pro has nothing to show here.
        self.plan_part.setVisible(plan is not None and (pro or bool(plan.get("until"))))
        self.backup_button.setVisible(backs_up)
        self.cloud_part.setVisible(backs_up or bool(rows))      # Pro that ended: what is there can still be fetched
        if plan is None:
            return
        until = plan.get("until")
        self.plan_name.setText(str(msg("Shine Up Pro" if pro else "Free")))
        if pro:
            text = msg("Your account has Pro until {0}.", day_text(until)) if until else msg("Your account has Pro, with no end date.")
        elif until:
            text = msg("Your Pro ended on {0}. You can still download or remove what is in the cloud.", day_text(until))
        else:
            text = msg("Cloud backup and sharing with a code come with Pro. It is not on sale yet. Everything you use today stays free.")
        self.plan_text.setText(str(text))
        used, limit = plan.get("used") or 0, plan.get("limit") or 0
        self.plan_bar.setVisible(limit > 0)
        self.plan_used.setVisible(limit > 0)
        if limit:
            self.plan_bar.setValue(min(1000, round(1000 * used / limit)))
            self.plan_used.setText(str(msg("{0} of {1} used", size_text(used), size_text(limit))))

    def open_account_settings(self):
        """Automatic backup, settings on other computers and deleting the account are in Settings."""
        self.accept()
        self.host.open_settings_part("account")

    def signed_in_now(self):
        self.code_field.clear()
        signals.changed.emit()
        self.show_signed_in()
        if self.host.settings.get("account_sync_settings", True) and hasattr(self.host, "account_pull_settings"):
            self.host.account_pull_settings()

    def show_signed_in(self):
        self.pages.setCurrentIndex(3)
        self.email_label.setText(self.account.email)
        self.show_avatar()
        self.say("")

        def got(profile):
            self.profile = profile or {}
            self.name_edit.setText(self.profile.get("display_name") or "")
            self.show_avatar()
        self.work(self.account.profile, got, waiting=False)
        self.load_cloud()

    def show_avatar(self):
        name = self.profile.get("display_name") or self.account.email
        self.avatar.setIcon(QIcon(avatar_pixmap(name, self.profile.get("avatar"), 64)))

    def save_name(self):
        name = self.name_edit.text().strip()
        if name and name != self.profile.get("display_name"):
            self.profile["display_name"] = name
            self.show_avatar()
            self.work(lambda: self.account.save_profile(name=name), lambda _: signals.changed.emit(), waiting=False)

    def change_picture(self):
        path, _ = QFileDialog.getOpenFileName(self, str(msg("Change picture")), str(Path.home() / "Pictures"),
                                              "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        data = picture_data_url(path)
        if not data:
            self.say("This picture could not be opened.")
            return
        self.profile["avatar"] = data
        self.show_avatar()
        self.work(lambda: self.account.save_profile(avatar=data), lambda _: signals.changed.emit(), waiting=False)

    # cloud
    def load_cloud(self):
        def show(answer):
            plan, rows = answer
            self.show_plan(plan, rows)
            self.cloud_list.clear()
            for row in rows or []:
                size = row.get("size", 0) / (1024 * 1024)
                text = f"{row['name']}    ·    {size:.1f} MB    ·    {str(row.get('edited_at', ''))[:10]}"
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, row)
                self.cloud_list.addItem(item)
            self.cloud_list.setVisible(bool(rows))
            self.cloud_empty.setVisible(not rows)
            self.refresh_cloud_buttons()
            self.fit()
        self.work(lambda: (self.account.plan(), self.account.cloud_projects()), show, waiting=False)

    def selected_row(self):
        item = self.cloud_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item and item.isSelected() else None

    def refresh_cloud_buttons(self):
        chosen = self.selected_row() is not None
        for button in (self.download_button, self.share_button, self.remove_button):
            button.setEnabled(chosen)
            button.setVisible(chosen)        # they act on a presentation picked in the list

    def project_folders(self):
        base = Path(self.host.projects_dir)
        return [p for p in base.iterdir() if p.is_dir() and (p / "project.json").is_file()] if base.is_dir() else []

    def back_up_all(self):
        folders = self.project_folders()
        if not folders:
            self.say("You have no presentations to back up yet.")
            return

        def job():
            done, failed = 0, []
            for folder in folders:
                try:
                    self.account.back_up(folder)
                    done += 1
                except AccountError as error:
                    if isinstance(error, NotPro) or "connection" in str(error).lower() or "signed out" in str(error).lower():
                        raise
                    failed.append(f"{folder.name}: {msg(str(error))}")
            return done, failed

        def finished(result):
            done, failed = result
            self.say(str(msg("{0} presentations backed up.", done)) + ("\n" + "\n".join(failed) if failed else ""),
                     not failed)
            self.load_cloud()
        self.say("Backing up…", True)
        self.work(job, finished)

    def download_selected(self):
        row = self.selected_row()
        if not row:
            return

        def opened(folder):
            self.say(str(msg("“{0}” is now in your presentations.", Path(folder).name)), True)
            if hasattr(self.host, "open_home_project"):
                self.accept()
                QTimer.singleShot(0, lambda: self.host.open_home_project(Path(folder)))
        self.work(lambda: self.account.download(row["slug"], self.host.projects_dir, row["name"]), opened)

    def share_selected(self):
        row = self.selected_row()
        if not row:
            return

        def made(code):
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(code)
            QMessageBox.information(self, str(msg("Share with a code")), "\n\n".join((
                str(msg("Share code for “{0}”:", row["name"])), code,
                str(msg("The code is copied. Anyone with Shine Up can open the presentation with it (Account → Open a shared presentation) for 30 days. It shows your latest backup.")))))
        self.work(lambda: self.account.share(row["slug"]), made)

    def remove_selected(self):
        row = self.selected_row()
        if not row:
            return
        answer = QMessageBox.question(self, str(msg("Remove")), str(msg(
            "Remove “{0}” from the cloud? The copy on this computer stays; its share codes stop working.", row["name"])))
        if answer == QMessageBox.StandardButton.Yes:
            self.work(lambda: self.account.remove_from_cloud(row["slug"]), lambda _: self.load_cloud())

    def open_code(self):
        code = self.share_code.text().strip()
        if len(code) < 6:
            self.say("Enter the share code you were given.")
            return
        projects = self.host.projects_dir

        def opened(folder):
            self.share_code.clear()
            self.accept()
            if hasattr(self.host, "open_home_project"):
                QTimer.singleShot(0, lambda: self.host.open_home_project(Path(folder)))
        self.work(lambda: self.account.open_shared(code, projects), opened)

    def sign_out(self):
        self.account.sign_out()
        signals.changed.emit()
        self.profile = {}
        self.show_signed_out("You are signed out.")

    def done(self, result):
        if self.browser_try:
            self.browser_try.set()
        super().done(result)
