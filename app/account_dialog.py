"""The account window: sign in or create an account, then your profile, your presentations in the
cloud, share codes and what follows you to other computers."""
import base64
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from app.account import AccountError, account, run_async, signals
from app.core import msg


def avatar_pixmap(name, picture=None, size=64, ring=None):
    """A round picture, or the initials on a violet disc."""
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
        p.fillPath(circle, QColor("#7357D9"))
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


class AccountDialog(QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.account = account()
        self.jobs = []
        self.profile = {}
        self.setObjectName("accountDialog")
        self.setWindowTitle(str(msg("Shine Up account")))
        self.setModal(True)
        self.setMinimumWidth(500)
        dark = host.palette().window().color().lightness() < 128
        self.dark = dark
        self.setStyleSheet(self.style_for(dark))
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
        if self.account.signed_in:
            self.show_signed_in()
        else:
            self.pages.setCurrentIndex(0)

    # ----- look ----------------------------------------------------------------------------------
    @staticmethod
    def style_for(dark):
        ink, muted, field, line, card = (("#F2EFF8", "#A49CB4", "#1E1929", "#332B42", "#201A2B") if dark else
                                         ("#1F1A29", "#6B6380", "#FFFFFF", "#DDD6EA", "#F3F0FA"))
        back = "#17131F" if dark else "#FBFAFE"
        return f"""
        QDialog#accountDialog {{ background: {back}; }}
        QLabel {{ color: {ink}; background: transparent; }}
        QLabel#accountTitle {{ font-size: 18pt; font-weight: 600; }}
        QLabel#accountLead, QLabel#accountHint, QLabel#accountEmail {{ color: {muted}; }}
        QLabel#accountSection {{ color: {muted}; font-size: 9pt; font-weight: 600; }}
        QLabel#accountStatus {{ color: {"#F0A7B4" if dark else "#B4234A"}; }}
        QLabel#accountStatus[good="true"] {{ color: {"#9BE3B5" if dark else "#1E7A45"}; }}
        QLineEdit {{ background: {field}; color: {ink}; border: 1px solid {line}; border-radius: 9px;
            padding: 8px 10px; font-size: 10.5pt; selection-background-color: #8B5CF6; }}
        QLineEdit:focus {{ border-color: #8B5CF6; }}
        QPushButton {{ min-height: 0; }}
        QPushButton#accountPrimary {{ background: #7357D9; color: white; border: none; border-radius: 9px;
            padding: 9px 22px; font-weight: 600; font-size: 10pt; }}
        QPushButton#accountPrimary:hover {{ background: #8467EC; }}
        QPushButton#accountPrimary:disabled {{ background: {line}; color: {muted}; }}
        QPushButton#accountSecondary, QPushButton#accountProvider {{ background: {field}; color: {ink};
            border: 1px solid {line}; border-radius: 9px; padding: 8px 16px; font-weight: 600; font-size: 10pt; }}
        QPushButton#accountSecondary:hover, QPushButton#accountProvider:hover {{ border-color: #9B87FF; }}
        QPushButton#accountSecondary:disabled {{ color: {muted}; }}
        QPushButton#accountLink {{ background: transparent; color: {"#B9A6FF" if dark else "#6A4FD0"}; border: none;
            padding: 2px 0; font-size: 9.5pt; text-align: left; }}
        QPushButton#accountLink:hover {{ text-decoration: underline; }}
        QPushButton#accountDanger {{ background: transparent; color: {"#F0A7B4" if dark else "#B4234A"};
            border: 1px solid {line}; border-radius: 9px; padding: 8px 14px; font-size: 9.5pt; }}
        QPushButton#accountTab {{ background: transparent; color: {muted}; border: none; border-bottom: 2px solid transparent;
            padding: 6px 2px; font-weight: 600; font-size: 10.5pt; }}
        QPushButton#accountTab:checked {{ color: {ink}; border-bottom-color: #8B5CF6; }}
        QFrame#accountCard {{ background: {card}; border: 1px solid {line}; border-radius: 12px; }}
        QListWidget {{ background: {field}; color: {ink}; border: 1px solid {line}; border-radius: 9px; padding: 4px;
            outline: 0; font-size: 10pt; }}
        QListWidget::item {{ padding: 7px 6px; border-radius: 6px; }}
        QListWidget::item:selected {{ background: {"#2C2142" if dark else "#EDE5FF"}; color: {ink}; }}
        QCheckBox {{ color: {ink}; spacing: 8px; font-size: 10pt; background: transparent; }}
        QStackedWidget, QStackedWidget > QWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
        QFrame#accountRule {{ background: {line}; border: 0; }}
        QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {line}; border-radius: 4px; background: {field}; }}
        QCheckBox::indicator:checked {{ background: #7357D9; border-color: #7357D9; }}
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

        self.jobs.append(run_async(self, job, finished, failed))

    # ----- signing in -------------------------------------------------------------------------------
    def build_sign_in(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.label("Shine Up account", "accountTitle"))
        layout.addSpacing(6)
        layout.addWidget(self.label(
            "Back up your presentations, share them with a code and take your settings to any computer. Shine Up works fully without an account too.",
            "accountLead", True))
        layout.addSpacing(16)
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
        layout.addSpacing(12)
        # Google / Microsoft show only once the sign-in server has them switched on.
        self.provider_box = QWidget()
        box = QVBoxLayout(self.provider_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        divider = QHBoxLayout()
        divider.setSpacing(10)
        for part in ("line", "or", "line"):
            if part == "or":
                divider.addWidget(self.label("or", "accountHint"))
                continue
            line = QFrame()
            line.setObjectName("accountRule")
            line.setFixedHeight(1)
            divider.addWidget(line, 1)
        box.addLayout(divider)
        box.addSpacing(4)
        self.provider_buttons = {}
        for provider, caption in (("google", "Continue with Google"), ("azure", "Continue with Microsoft")):
            button = self.button(caption, "accountProvider", lambda checked=False, p=provider: self.browser_sign_in(p))
            button.setIcon(QIcon(self.provider_mark(provider)))
            button.setIconSize(QSize(18, 18))
            button.hide()
            box.addWidget(button)
            self.provider_buttons[provider] = button
        self.provider_box.hide()
        layout.addWidget(self.provider_box)
        from app.account import sign_in_options
        self.jobs.append(run_async(self, sign_in_options, self.show_providers, lambda _text: None))
        layout.addStretch(1)
        self.pages.addWidget(page)
        self.set_mode(False)

    def show_providers(self, switched_on):
        for provider, button in self.provider_buttons.items():
            button.setVisible(bool(switched_on.get(provider)))
        self.provider_box.setVisible(any(switched_on.get(p) for p in self.provider_buttons))

    @staticmethod
    def provider_mark(provider):
        pix = QPixmap(36, 36)
        pix.setDevicePixelRatio(2)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if provider == "azure":
            for (x, y), color in zip(((1, 1), (10, 1), (1, 10), (10, 10)), ("#F25022", "#7FBA00", "#00A4EF", "#FFB900")):
                p.fillRect(QRectF(x, y, 7.4, 7.4), QColor(color))
        else:
            # A "G" ring in Google's four colours.
            for start, span, color in ((-45, 90, "#4285F4"), (45, 90, "#EA4335"), (135, 90, "#FBBC05"), (225, 90, "#34A853")):
                p.setPen(QPen(QColor(color), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                p.drawArc(QRectF(2.6, 2.6, 12.8, 12.8), (start + (20 if color == "#4285F4" else 0)) * 16,
                          (span - (20 if color == "#4285F4" else 0)) * 16)
            p.setPen(QPen(QColor("#4285F4"), 3.2))
            p.drawLine(9.2, 9, 15.6, 9)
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
        self.pages.setCurrentIndex(2)

        def back(_=None):
            if self.pages.currentIndex() == 2:
                self.pages.setCurrentIndex(0)

        def done(_):
            self.signed_in_now()
            self.raise_()
            self.activateWindow()

        self.busy(True)
        self.jobs.append(run_async(self, lambda: self.account.sign_in_with(provider),
                                   lambda r: (self.busy(False), done(r)),
                                   lambda text: (self.busy(False), back(), self.say(text))))

    def cancel_browser(self):
        self.account.cancel_browser = True
        self.pages.setCurrentIndex(0)

    # ----- signed in -----------------------------------------------------------------------------------
    def build_signed_in(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(560)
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
        self.auto_backup.setChecked(settings.get("account_auto_backup", True))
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
        row.addWidget(self.button("Change password", "accountSecondary", self.change_password))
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
        self.resize(max(self.width(), 560), 700)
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
        self.pages.setCurrentIndex(0)
        self.set_mode(False)
        self.say("You are signed out.", True)

    def delete_account(self):
        answer = QMessageBox.question(self, str(msg("Delete account")), str(msg(
            "Delete your Shine Up account? Your profile, settings and every presentation in the cloud are removed for good. Presentations on this computer stay.")))
        if answer != QMessageBox.StandardButton.Yes:
            return

        def gone(_):
            signals.changed.emit()
            self.profile = {}
            self.pages.setCurrentIndex(0)
            self.say("Your account was deleted.", True)
        self.work(self.account.delete_account, gone)

    def done(self, result):
        self.account.cancel_browser = True
        super().done(result)
