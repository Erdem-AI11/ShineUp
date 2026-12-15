"""The account window: sign in or create an account, then your profile, your presentations in the
cloud, share codes and what follows you to other computers."""
import base64
import re
import threading
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
                               QVBoxLayout, QWidget)

from app.account import EMAIL_SIGN_IN, AccountError, account, run_async, sign_in_options, signals
from app.core import APP_DIR, msg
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
        p.fillPath(circle, QColor("#6b5290"))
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
    ("#4285F4", "M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6"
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
        self.setStyleSheet(self.style_for(colors_for(host)))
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
        QLineEdit {{ background: {c["card"]}; color: {c["ink"]}; border: 1px solid {c["line"]}; border-radius: 3px;
            padding: 7px 10px; font-size: 10pt; selection-background-color: {c["accent"]}; selection-color: white; }}
        QLineEdit:focus {{ border-color: {c["accent_hi"]}; }}
        QPushButton {{ min-height: 0; }}
        QPushButton#accountPrimary {{ background: {c["accent"]}; color: white; border: 1px solid {c["accent"]};
            border-radius: 3px; padding: 7px 16px; font-weight: 600; font-size: 9.5pt; }}
        QPushButton#accountPrimary:hover {{ background: {c["accent_hi"]}; border-color: {c["accent_hi"]}; }}
        QPushButton#accountPrimary:disabled {{ background: {c["track"]}; border-color: {c["line"]}; color: {c["muted"]}; }}
        QPushButton#accountSecondary, QPushButton#accountProvider {{ background: {c["card"]}; color: {c["ink"]};
            border: 1px solid {c["line"]}; border-radius: 3px; padding: 7px 14px; font-weight: 600; font-size: 9.5pt; }}
        QPushButton#accountProvider {{ padding: 9px 14px; font-size: 10pt; }}
        QPushButton#accountSecondary:hover, QPushButton#accountProvider:hover {{ background: {c["pick"]};
            border-color: {c["accent_hi"]}; }}
        QPushButton#accountSecondary:disabled, QPushButton#accountProvider:disabled {{ color: {c["muted"]}; }}
        QPushButton#accountLink {{ background: transparent; color: {c["muted"]}; border: none; padding: 2px 0;
            font-size: 9.5pt; font-weight: 400; text-align: left; text-decoration: underline; }}
        QPushButton#accountLink:hover {{ color: {c["ink"]}; }}
        QPushButton#accountDanger {{ background: transparent; color: {bad}; border: 1px solid {c["line"]};
            border-radius: 3px; padding: 7px 14px; font-size: 9.5pt; }}
        QPushButton#accountDanger:hover {{ border-color: {bad}; }}
        QPushButton#accountTab {{ background: transparent; color: {c["muted"]}; border: none; border-radius: 0;
            border-bottom: 2px solid transparent; padding: 6px 2px; font-weight: 600; font-size: 10pt; }}
        QPushButton#accountTab:checked {{ color: {c["ink"]}; border-bottom-color: {c["accent_hi"]}; }}
        QListWidget {{ background: {c["card"]}; color: {c["ink"]}; border: 1px solid {c["line"]}; border-radius: 3px;
            padding: 4px; outline: 0; font-size: 10pt; }}
        QListWidget::item {{ padding: 7px 6px; border-radius: 2px; }}
        QListWidget::item:selected {{ background: {c["pick"]}; color: {c["ink"]}; }}
        QCheckBox {{ color: {c["ink"]}; spacing: 8px; font-size: 10pt; background: transparent; }}
        QStackedWidget, QStackedWidget > QWidget, QWidget#accountPart, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
        QFrame#accountRule {{ background: {c["line"]}; border: 0; }}
        QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {c["muted"]}; border-radius: 2px; background: {c["card"]}; }}
        QCheckBox::indicator:checked {{ background: {c["accent"]}; border-color: {c["accent"]};
            image: url("{(APP_DIR / "assets" / "ui" / "check-white.svg").as_posix()}"); }}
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
        """Google and Microsoft first; email and password below them once its mail server is there."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.label("Sign in to Shine Up", "accountTitle"))
        layout.addSpacing(6)
        layout.addWidget(self.label(
            "Back up your presentations, share them with a code and take your settings to any computer. Shine Up works fully without an account too.",
            "accountLead", True))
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
        # What the sign-in server has switched on comes a moment later.
        self.provider_note = self.label("Checking how you can sign in…", "accountHint", True)
        layout.addWidget(self.provider_note)
        self.retry_link = self.button("Try again", "accountLink", self.ask_providers)
        self.retry_link.hide()
        layout.addWidget(self.retry_link)
        self.email_box = self.build_email()
        self.email_box.setVisible(EMAIL_SIGN_IN)
        layout.addWidget(self.email_box)
        layout.addSpacing(16)
        foot = QHBoxLayout()
        foot.addWidget(self.button("What Shine Up stores", "accountLink", self.open_privacy))
        foot.addStretch(1)
        layout.addLayout(foot)
        layout.addStretch(1)
        self.pages.addWidget(page)
        self.set_mode(False)
        self.ask_providers()

    def build_email(self):
        part = QWidget()
        part.setObjectName("accountPart")
        layout = QVBoxLayout(part)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(0)
        divider = QHBoxLayout()
        divider.setSpacing(10)
        for piece in ("line", "or", "line"):
            if piece == "or":
                divider.addWidget(self.label("or", "accountHint"))
                continue
            line = QFrame()
            line.setObjectName("accountRule")
            line.setFixedHeight(1)
            divider.addWidget(line, 1)
        layout.addLayout(divider)
        layout.addSpacing(8)
        tabs = QHBoxLayout()
        tabs.setSpacing(18)
        self.tab_in = self.button("Sign in", "accountTab", lambda: self.set_mode(False))
        self.tab_up = self.button("Create account", "accountTab", lambda: self.set_mode(True))
        for tab in (self.tab_in, self.tab_up):
            tab.setCheckable(True)
            tabs.addWidget(tab)
        tabs.addStretch(1)
        layout.addLayout(tabs)
        layout.addSpacing(12)
        self.name_field = QLineEdit()
        self.name_field.setPlaceholderText(str(msg("Your name")))
        self.name_field.setMaxLength(60)
        self.email_field = QLineEdit()
        self.email_field.setPlaceholderText(str(msg("Email")))
        self.password_field = QLineEdit()
        self.password_field.setPlaceholderText(str(msg("Password")))
        self.password_field.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_field.returnPressed.connect(self.submit)
        for field in (self.name_field, self.email_field, self.password_field):
            layout.addWidget(field)
            layout.addSpacing(8)
        self.submit_button = self.button("Sign in", "accountPrimary", self.submit)
        layout.addWidget(self.submit_button)
        links = QHBoxLayout()
        self.forgot_link = self.button("Forgot password?", "accountLink", self.forgot)
        links.addWidget(self.forgot_link)
        links.addStretch(1)
        links.addWidget(self.button("Email me a code instead", "accountLink", self.ask_code))
        layout.addSpacing(4)
        layout.addLayout(links)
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
        any_on = any(switched_on.get(p) for p in self.provider_buttons)
        self.provider_box.setVisible(any_on)
        self.provider_note.setText(str(msg("The first time you sign in, your account is made too." if any_on
                                           else "Signing in is not open yet.")))
        self.provider_note.setVisible(any_on or not EMAIL_SIGN_IN)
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
        self.pages.widget(3).setMinimumHeight(560 if self.pages.currentIndex() == 3 else 0)
        self.pages.updateGeometry()
        self.layout().activate()
        width = max(self.minimumWidth(), 560 if self.pages.currentIndex() == 3 else 0)
        self.resize(width, max(self.heightForWidth(width), self.minimumSizeHint().height()))

    def show_signed_out(self, text):
        self.pages.setCurrentIndex(0)
        self.set_mode(False)
        self.say(text, True)

    @staticmethod
    def provider_mark(provider):
        pix = QPixmap(52, 36)
        pix.setDevicePixelRatio(2)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if provider == "azure":
            for (x, y), color in zip(((1, 1), (10, 1), (1, 10), (10, 10)), ("#F25022", "#7FBA00", "#00A4EF", "#FFB900")):
                p.fillRect(QRectF(x, y, 7.4, 7.4), QColor(color))
        else:
            p.scale(18 / 48, 18 / 48)
            for color, outline in GOOGLE_MARK:
                p.fillPath(outline_path(outline), QColor(color))
        p.end()
        return pix

    def set_mode(self, creating):
        self.creating = creating
        self.tab_in.setChecked(not creating)
        self.tab_up.setChecked(creating)
        self.name_field.setVisible(creating)
        self.forgot_link.setVisible(not creating)
        self.submit_button.setText(str(msg("Create account" if creating else "Sign in")))
        self.password_field.setPlaceholderText(str(msg("Password (at least 8 characters)" if creating else "Password")))
        self.say("")

    def entered_email(self):
        email = self.email_field.text().strip()
        if "@" not in email or "." not in email.split("@")[-1]:
            self.say("Check the email address.")
            self.email_field.setFocus()
            return None
        return email

    def submit(self):
        email = self.entered_email()
        if not email:
            return
        password = self.password_field.text()
        if self.creating:
            if len(password) < 8:
                self.say("Choose a stronger password (at least 8 characters).")
                return
            name = self.name_field.text().strip() or email.split("@")[0]

            def created(signed_in):
                if signed_in:
                    self.signed_in_now()
                else:
                    self.say("Almost there: open the link we emailed you, then sign in.", True)
                    self.set_mode(False)
                    self.say("Almost there: open the link we emailed you, then sign in.", True)
            self.work(lambda: self.account.sign_up(email, password, name), created)
        else:
            if not password:
                self.say("Enter your password.")
                return
            self.work(lambda: self.account.sign_in(email, password), lambda _: self.signed_in_now())

    def forgot(self):
        email = self.entered_email()
        if email:
            self.work(lambda: self.account.reset_password(email),
                      lambda _: self.say("We emailed you a link to choose a new password.", True))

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
        layout.addSpacing(16)
        self.code_field = QLineEdit()
        self.code_field.setMaxLength(10)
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
        email = self.email_field.text().strip() if self.pages.currentIndex() != 1 else self.code_email
        if self.pages.currentIndex() != 1:
            email = self.entered_email()
            if not email:
                return
        self.code_email = email

        def sent(_):
            self.code_lead.setText(str(msg("We emailed a sign-in code to {0}. It works for a few minutes.", email)))
            self.pages.setCurrentIndex(1)
            self.code_field.clear()
            self.code_field.setFocus()
            self.say("")
        self.work(lambda: self.account.send_code(email), sent)

    def check_code(self):
        code = self.code_field.text().strip()
        if len(code) < 6:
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
        head = QHBoxLayout()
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
        names.addWidget(self.name_edit)
        names.addWidget(self.email_label)
        head.addLayout(names, 1)
        layout.addLayout(head)
        layout.addSpacing(18)

        layout.addWidget(self.label("PRESENTATIONS IN THE CLOUD", "accountSection"))
        layout.addSpacing(6)
        self.cloud_list = QListWidget()
        self.cloud_list.setMinimumHeight(150)
        self.cloud_list.itemSelectionChanged.connect(self.refresh_cloud_buttons)
        layout.addWidget(self.cloud_list)
        layout.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.backup_button = self.button("Back up all now", "accountPrimary", self.back_up_all)
        self.download_button = self.button("Download", "accountSecondary", self.download_selected)
        self.share_button = self.button("Share with a code", "accountSecondary", self.share_selected)
        self.remove_button = self.button("Remove", "accountSecondary", self.remove_selected)
        for button in (self.backup_button, self.download_button, self.share_button, self.remove_button):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addSpacing(18)

        layout.addWidget(self.label("OPEN A SHARED PRESENTATION", "accountSection"))
        layout.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.share_code = QLineEdit()
        self.share_code.setPlaceholderText(str(msg("Share code")))
        self.share_code.setMaxLength(24)
        self.share_code.returnPressed.connect(self.open_code)
        row.addWidget(self.share_code, 1)
        row.addWidget(self.button("Open", "accountSecondary", self.open_code))
        layout.addLayout(row)
        layout.addSpacing(18)

        layout.addWidget(self.label("ON EVERY COMPUTER", "accountSection"))
        layout.addSpacing(6)
        settings = self.host.settings
        self.auto_backup = QCheckBox(str(msg("Back up my presentations automatically when I save")))
        self.auto_backup.setChecked(settings.get("account_auto_backup", False))
        self.auto_backup.toggled.connect(lambda on: self.host_setting("account_auto_backup", on))
        self.sync_settings = QCheckBox(str(msg("Carry my settings to my other computers")))
        self.sync_settings.setChecked(settings.get("account_sync_settings", True))
        self.sync_settings.toggled.connect(self.toggle_sync)
        layout.addWidget(self.auto_backup)
        layout.addSpacing(6)
        layout.addWidget(self.sync_settings)
        layout.addSpacing(22)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.password_button = self.button("Change password", "accountSecondary", self.change_password)
        row.addWidget(self.password_button)
        row.addWidget(self.button("Sign out", "accountSecondary", self.sign_out))
        row.addStretch(1)
        row.addWidget(self.button("Delete account", "accountDanger", self.delete_account))
        layout.addLayout(row)
        layout.addStretch(1)
        scroll.setWidget(page)
        self.pages.addWidget(scroll)

    def host_setting(self, key, value):
        self.host.settings[key] = value
        self.host.save_settings()

    def signed_in_now(self):
        self.password_field.clear()
        self.code_field.clear()
        signals.changed.emit()
        self.show_signed_in()
        if self.host.settings.get("account_sync_settings", True) and hasattr(self.host, "account_pull_settings"):
            self.host.account_pull_settings()

    def show_signed_in(self):
        self.pages.setCurrentIndex(3)
        self.email_label.setText(self.account.email)
        self.password_button.setVisible(self.account.has_password)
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
        def show(rows):
            self.cloud_list.clear()
            for row in rows or []:
                size = row.get("size", 0) / (1024 * 1024)
                text = f"{row['name']}    ·    {size:.1f} MB    ·    {str(row.get('edited_at', ''))[:10]}"
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, row)
                self.cloud_list.addItem(item)
            if not rows:
                empty = QListWidgetItem(str(msg("Nothing in the cloud yet. Back up your presentations to see them here.")))
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.cloud_list.addItem(empty)
            self.refresh_cloud_buttons()
        self.work(self.account.cloud_projects, show, waiting=False)

    def selected_row(self):
        item = self.cloud_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item and item.isSelected() else None

    def refresh_cloud_buttons(self):
        chosen = self.selected_row() is not None
        for button in (self.download_button, self.share_button, self.remove_button):
            button.setEnabled(chosen)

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
                    if "connection" in str(error).lower() or "signed out" in str(error).lower():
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

    def toggle_sync(self, on):
        self.host_setting("account_sync_settings", on)
        if on and hasattr(self.host, "account_push_settings"):
            self.host.account_push_settings()

    def change_password(self):
        password, ok = QInputDialog.getText(self, str(msg("Change password")),
                                            str(msg("New password (at least 8 characters):")), QLineEdit.EchoMode.Password)
        if not ok:
            return
        if len(password) < 8:
            self.say("Choose a stronger password (at least 8 characters).")
            return
        self.work(lambda: self.account.change_password(password), lambda _: self.say("Password changed.", True))

    def sign_out(self):
        self.account.sign_out()
        signals.changed.emit()
        self.profile = {}
        self.show_signed_out("You are signed out.")

    def delete_account(self):
        answer = QMessageBox.question(self, str(msg("Delete account")), str(msg(
            "Delete your Shine Up account? Your profile, settings and every presentation in the cloud are removed for good. Presentations on this computer stay.")))
        if answer != QMessageBox.StandardButton.Yes:
            return

        def gone(_):
            signals.changed.emit()
            self.profile = {}
            self.show_signed_out("Your account was deleted.")
        self.work(self.account.delete_account, gone)

    def done(self, result):
        if self.browser_try:
            self.browser_try.set()
        super().done(result)
