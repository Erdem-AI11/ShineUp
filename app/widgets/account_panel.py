"""The account's part of Settings: sign in (the first time makes the account), then your profile, your presentations in
the cloud, share codes and what follows you to other computers."""
import base64
import json
import re
import threading
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QDateTime, QIODevice, QLocale, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from app.account import EMAIL_SIGN_IN, AccountError, NotPro, account, run_async, sign_in_options, signals
from app.core import localized_widget, msg, set_caption, write_text_atomic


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


def words(text, name="settingsHint"):
    label = localized_widget(QLabel, msg(text) if text else "")
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


def field(hint, most, width=None):
    line = QLineEdit()
    line.setObjectName("settingsField")
    line.setMaxLength(most)
    line.setFixedHeight(34)
    if width:
        line.setFixedWidth(width)
    if hint:
        set_caption(line, "setPlaceholderText", msg(hint))
        set_caption(line, "setAccessibleName", msg(hint))
    return line


def show_note(label, text, good=False):
    """A line that says how something went; gone without a text."""
    label.setProperty("good", "true" if good else "false")
    label.style().unpolish(label)
    label.style().polish(label)
    set_caption(label, "setText", msg(text) if text else "")
    label.setVisible(bool(text))


class SignIn(QFrame):
    """A card with three faces, one at a time: how to sign in, the code from the email, and waiting for the browser."""

    signed_in = Signal()
    WIDTH = 340

    def __init__(self, button):
        super().__init__()
        self.setObjectName("settingsCard")
        self.heading = None                      # like the page's other cards
        self.button = button                     # makes one of the settings page's buttons
        self.browser_try = None                  # the Event that gives up on the sign-in open in the browser
        self.asked, self.code_email, self.buttons = False, "", []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 18)
        outer.setSpacing(0)
        self.faces = [self.build_ways(), self.build_code(), self.build_browser()]
        for face in self.faces:
            outer.addWidget(face)
        self.status = words("", "settingsNote")
        self.status.setContentsMargins(0, 10, 0, 0)
        self.status.hide()
        outer.addWidget(self.status)
        self.turn_to(0)

    def turn_to(self, number):
        self.face = number
        for n, face in enumerate(self.faces):
            face.setVisible(n == number)

    def say(self, text, good=False):
        show_note(self.status, text, good)

    def column(self, title):
        face = QWidget()
        face.setObjectName("settingsRow")
        layout = QVBoxLayout(face)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(words(title, "settingsLabel"))
        return face, layout

    def wide(self, layout, widget):
        widget.setFixedWidth(self.WIDTH)
        layout.addWidget(widget)
        return widget

    def build_ways(self):
        """Google and Microsoft first, a code by email below them; each only where the sign-in server has it on."""
        face, layout = self.column("Create an account or sign in")
        layout.addSpacing(2)
        self.provider_buttons = {}
        for provider, caption in (("google", "Continue with Google"), ("azure", "Continue with Microsoft")):
            way = self.wide(layout, self.button(caption, lambda p=provider: self.browser_sign_in(p)))
            way.setIcon(QIcon(provider_mark(provider)))
            way.setIconSize(QSize(26, 18))       # the mark is 18 wide; the rest keeps it off the words
            way.hide()
            self.provider_buttons[provider] = way
        self.email_box = QWidget()
        self.email_box.setObjectName("settingsRow")
        inside = QVBoxLayout(self.email_box)
        inside.setContentsMargins(0, 4, 0, 0)
        inside.setSpacing(8)
        self.email_field = self.wide(inside, field("Email", 254))
        self.email_field.returnPressed.connect(self.ask_code)
        self.email_button = self.wide(inside, self.button("Email me a code", self.ask_code))
        self.email_box.hide()
        layout.addWidget(self.email_box)
        self.ways_note = words("Checking how you can sign in…")
        layout.addWidget(self.ways_note)
        self.retry = self.button("Try again", self.ask_ways)
        self.retry.hide()
        layout.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignLeft)
        self.buttons += [*self.provider_buttons.values(), self.email_button]
        return face

    def open(self):
        """The page is shown: only now is the sign-in server asked what it has."""
        if not self.asked:
            self.ask_ways()

    def ask_ways(self):
        self.asked = True
        self.retry.hide()
        set_caption(self.ways_note, "setText", msg("Checking how you can sign in…"))

        def unknown(text):
            self.asked = False
            set_caption(self.ways_note, "setText", msg(text))
            self.retry.show()
        run_async(self, sign_in_options, self.show_ways, unknown)

    def show_ways(self, switched_on):
        for provider, way in self.provider_buttons.items():
            way.setVisible(bool(switched_on.get(provider)))
        email = bool(EMAIL_SIGN_IN and switched_on.get("email"))
        self.email_box.setVisible(email)
        some = email or any(switched_on.get(provider) for provider in self.provider_buttons)
        set_caption(self.ways_note, "setText", msg("The first time you sign in, your account is made too." if some
                                                   else "Signing in is not open yet."))

    def build_code(self):
        face, layout = self.column("Enter the code")
        self.code_lead = words("")
        layout.addWidget(self.code_lead)
        layout.addWidget(words("Not there? Look in your spam folder too."))
        self.code_field = self.wide(layout, field(None, 16))          # pasted with spaces, too
        self.code_field.setPlaceholderText("123456")
        set_caption(self.code_field, "setAccessibleName", msg("Enter the code"))
        self.code_field.returnPressed.connect(self.check_code)
        row = QHBoxLayout()
        row.setSpacing(8)
        keys = (self.button("Sign in", self.check_code), self.button("Send a new code", self.ask_code),
                self.button("Back", lambda: (self.say(""), self.turn_to(0))))
        for key in keys:
            row.addWidget(key)
        row.addStretch(1)
        layout.addLayout(row)
        self.buttons += keys[:2]
        return face

    def build_browser(self):
        face, layout = self.column("Continue in your browser")
        layout.addWidget(words("We opened your web browser. Sign in there; Shine Up continues on its own when you are done."))
        layout.addWidget(self.button("Cancel", self.cancel_browser), 0, Qt.AlignmentFlag.AlignLeft)
        return face

    def work(self, job, done):
        for one in self.buttons:
            one.setEnabled(False)
        self.say("")

        def over(result=None, problem=""):
            for one in self.buttons:
                one.setEnabled(True)
            self.say(problem) if problem else done(result)
        run_async(self, job, over, lambda text: over(problem=text))

    def ask_code(self):
        again = self.face == 1
        email = self.code_email if again else self.email_field.text().strip()
        if not self.email_button.isEnabled():
            return
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]+", email):
            self.say("Check the email address.")
            self.email_field.setFocus()
            return
        self.code_email = email

        def sent(_):
            set_caption(self.code_lead, "setText", msg("We emailed a sign-in code to {0}. It works for a few minutes.", email))
            self.turn_to(1)
            self.code_field.clear()
            self.code_field.setFocus()
            self.say("We sent a new code. The old one no longer works." if again else "", True)
        self.work(lambda: account().send_code(email), sent)

    def check_code(self):
        code = "".join(self.code_field.text().split())
        if not self.email_button.isEnabled():
            return
        if len(code) < 6 or not code.isdigit():
            self.say("Enter the code from the email.")
            return
        self.work(lambda: account().verify_code(self.code_email, code), lambda _: self.finish())

    def browser_sign_in(self, provider):
        self.say("")
        self.turn_to(2)
        self.browser_try = this_try = threading.Event()

        def done(_):
            if self.browser_try is this_try:
                self.browser_try = None
                self.finish()
                self.window().raise_()
                self.window().activateWindow()

        def failed(text):
            if self.browser_try is this_try:
                self.browser_try = None
                self.turn_to(0)
                self.say(text)
        run_async(self, lambda: account().sign_in_with(provider, this_try), done, failed)

    def cancel_browser(self):
        if self.browser_try:
            self.browser_try.set()
            self.browser_try = None
        self.turn_to(0)

    def finish(self):
        self.code_field.clear()
        self.email_field.clear()
        self.say("")
        self.turn_to(0)
        self.signed_in.emit()


class CloudPart(QWidget):
    """The account's presentations in the cloud: how full it is, the list, and what can be done with the one picked."""

    def __init__(self, host, button, say):
        super().__init__()
        self.setObjectName("settingsRow")
        self.host, self.say = host, say
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setSpacing(8)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setRange(0, 1000)
        self.used = words("")
        layout.addWidget(self.used)
        layout.addWidget(self.bar)
        self.empty = words("The cloud is empty")
        layout.addWidget(self.empty)
        self.list = QListWidget()
        self.list.setObjectName("settingsList")
        self.list.setFixedHeight(140)
        self.list.itemSelectionChanged.connect(self.refresh_buttons)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.backup = button("Back up all now", self.back_up_all)
        self.picked = [button("Download", self.download), button("Share with a code", self.share), button("Remove", self.remove)]
        for one in (self.backup, *self.picked):
            row.addWidget(one)
        row.addStretch(1)
        layout.addLayout(row)
        self.fill(None, [], True)

    def fill(self, plan, rows, may_back_up):
        used, limit = (plan or {}).get("used") or 0, (plan or {}).get("limit") or 0
        for one in (self.bar, self.used):
            one.setVisible(limit > 0)
        if limit:
            self.bar.setValue(min(1000, round(1000 * used / limit)))
            set_caption(self.used, "setText", msg("{0} of {1} used", size_text(used), size_text(limit)))
        self.backup.setVisible(may_back_up)
        self.list.clear()
        for row in rows or []:
            item = QListWidgetItem("    ·    ".join((row["name"], size_text(row.get("size") or 0), day_text(row.get("edited_at", "")))))
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.list.addItem(item)
        self.list.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        self.refresh_buttons()

    def row(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item and item.isSelected() else None

    def refresh_buttons(self):
        for one in self.picked:
            one.setVisible(self.row() is not None)        # they act on the presentation picked in the list

    def work(self, job, done=None):
        keys = [self.backup, *self.picked]
        for one in keys:
            one.setEnabled(False)

        def over(result=None, problem=""):
            for one in keys:
                one.setEnabled(True)
            if problem:
                self.say(problem)
            elif done:
                done(result)
        run_async(self, job, over, lambda text: over(problem=text))

    def back_up_all(self):
        base = Path(self.host.projects_dir)
        folders = [p for p in base.iterdir() if (p / "project.json").is_file()] if base.is_dir() else []
        if not folders:
            self.say("You have no presentations to back up yet.")
            return

        def job():
            done, failed = 0, []
            for folder in folders:
                try:
                    account().back_up(folder)
                    done += 1
                except AccountError as error:
                    if isinstance(error, NotPro) or "connection" in str(error).lower() or "signed out" in str(error).lower():
                        raise
                    failed.append(f"{folder.name}: {msg(str(error))}")
            return done, failed

        def finished(result):
            done, failed = result
            self.say(str(msg("{0} presentations backed up.", done)) + ("\n" + "\n".join(failed) if failed else ""), not failed)
            self.host.refresh_account_settings(ask=True)
        self.say("Backing up…", True)
        self.work(job, finished)

    def download(self):
        row = self.row()
        if row:
            self.work(lambda: account().download(row["slug"], self.host.projects_dir, row["name"]),
                      lambda folder: self.host.open_home_project(Path(folder)))

    def share(self):
        row = self.row()
        if not row:
            return

        def made(code):
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(code)
            QMessageBox.information(self, str(msg("Share with a code")), "\n\n".join((
                str(msg("Share code for “{0}”:", row["name"])), code,
                str(msg("The code is copied. Anyone with Shine Up can open the presentation with it (Account → Open a shared presentation) for 30 days. It shows your latest backup.")))))
        self.work(lambda: account().share(row["slug"]), made)

    def remove(self):
        row = self.row()
        if row and QMessageBox.question(self, str(msg("Remove")), str(msg(
                "Remove “{0}” from the cloud? The copy on this computer stays; its share codes stop working.",
                row["name"]))) == QMessageBox.StandardButton.Yes:
            self.work(lambda: account().remove_from_cloud(row["slug"]), lambda _: self.host.refresh_account_settings(ask=True))


class Profile(QWidget):
    """The picture, the name and the address, at the head of the account."""

    def __init__(self, button, say):
        super().__init__()
        self.setObjectName("settingsRow")
        self.say, self.facts = say, {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(16)
        self.picture = QLabel()
        self.picture.setFixedSize(64, 64)
        layout.addWidget(self.picture, 0, Qt.AlignmentFlag.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(6)
        self.name = field("Your name", 60)
        self.name.setMaximumWidth(320)
        self.name.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.name.editingFinished.connect(self.save_name)
        self.email = QLabel()
        self.email.setObjectName("settingsHint")
        self.email.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.remove = button("Remove picture", self.remove_picture)
        row.addWidget(button("Change picture", self.change_picture))
        row.addWidget(self.remove)
        row.addStretch(1)
        side.addWidget(self.name)
        side.addWidget(self.email)
        side.addSpacing(2)
        side.addLayout(row)
        layout.addLayout(side, 1)

    def show_facts(self, facts):
        self.facts = dict(facts or {})
        if not self.name.hasFocus():
            self.name.setText(self.facts.get("display_name") or "")
        self.email.setText(account().email)
        self.picture.setPixmap(avatar_pixmap(self.facts.get("display_name") or account().email, self.facts.get("avatar"), 64))
        self.remove.setVisible(bool(self.facts.get("avatar")))

    def keep(self, **change):
        run_async(self, lambda: account().save_profile(**change), lambda _: signals.changed.emit(), self.say)

    def save_name(self):
        name = self.name.text().strip()
        if name and account().signed_in and name != self.facts.get("display_name"):
            self.show_facts({**self.facts, "display_name": name})
            self.keep(name=name)

    def change_picture(self):
        path, _ = QFileDialog.getOpenFileName(self, str(msg("Change picture")), str(Path.home() / "Pictures"),
                                              "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        data = picture_data_url(path)
        if not data:
            self.say("This picture could not be opened.")
            return
        self.show_facts({**self.facts, "avatar": data})
        self.keep(avatar=data)

    def remove_picture(self):
        self.show_facts({**self.facts, "avatar": None})
        self.keep(avatar="")


def save_my_data(parent, say):
    """"Download my data": everything the account stores, as one readable file."""
    path, _ = QFileDialog.getSaveFileName(parent, str(msg("Download my data")), str(Path.home() / "Documents" / "Shine Up.json"),
                                          "JSON (*.json)")
    if not path:
        return
    path = Path(path)

    def write():
        data = account().my_data()
        try:
            write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as error:
            raise AccountError(str(error)) from None
    run_async(parent, write, lambda _: say(str(msg("Saved: {0}", path)), True), say)
