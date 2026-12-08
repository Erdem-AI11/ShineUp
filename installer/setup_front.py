"""Shine Up's own installer window.

The release's ShineUp-Setup-<version>-x64.exe is a plain Inno Setup installer (a format
antivirus programs know well). When it starts without /SILENT it unpacks this small window
into its temporary folder and runs it with /INNER="<the setup exe>" plus its own command line;
the window shows a welcome page (install folder, desktop shortcut), a progress page and a done
page, and runs that same setup exe again silently underneath, reading progress from its log.
If this window cannot start, the setup shows its classic wizard instead.

Command lines it understands besides /INNER, the same ones the Inno installer takes:
  /DIR="folder" ...       an update started by Shine Up's updater: straight to the progress
                          page, Shine Up opens again when it is done
"""
import json
import locale
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QProcess, QPropertyAnimation, QRectF, Qt, QTimer, Property
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

APP_ID = "{2E49A52A-CBCB-4E8D-B0DF-B3E546EE1A61}"
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
PAYLOAD = HERE / "payload"


def payload():
    """version, file count and inner installer name, written by the release build."""
    try:
        info = json.loads((PAYLOAD / "payload.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        info = {}
    info.setdefault("version", "")
    info.setdefault("files", 0)
    info.setdefault("installer", "")
    return info


def turkish():
    try:
        import ctypes
        lang = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return lang == 0x1F
    except Exception:
        return (locale.getlocale()[0] or "").lower().startswith("tr")


TR = turkish()
TEXT = {
    "welcome": ("Shine Up'a hoş geldin", "Welcome to Shine Up"),
    "intro": ("Sunumlarını tasarla, canlı sun ve ikinci ekranda yönet. Kurulum yalnızca birkaç saniye sürer.",
              "Design your presentations, present them live and run them from a second screen. "
              "Setting up takes only a few seconds."),
    "folder": ("Kurulum klasörü", "Install folder"),
    "change": ("Değiştir", "Change"),
    "desktop": ("Masaüstüne kısayol koy", "Put a shortcut on the desktop"),
    "install": ("Kur", "Install"),
    "update": ("Güncelle", "Update"),
    "cancel": ("Vazgeç", "Cancel"),
    "installing": ("Shine Up kuruluyor", "Installing Shine Up"),
    "updating": ("Shine Up güncelleniyor", "Updating Shine Up"),
    "wait": ("Dosyalar yerleştiriliyor. Bu pencereyi açık bırak.", "Putting the files in place. Keep this window open."),
    "preparing": ("Hazırlanıyor…", "Getting ready…"),
    "files": ("{0} / {1} dosya", "{0} of {1} files"),
    "finishing": ("Son dokunuşlar…", "Finishing up…"),
    "done": ("Shine Up hazır", "Shine Up is ready"),
    "done_text": ("Kurulum tamamlandı. Başlat menüsünden de açabilirsin.",
                  "Everything is in place. You can also open it from the Start menu."),
    "updated_text": ("Güncelleme tamamlandı. Shine Up yeniden açılıyor…", "The update is done. Shine Up is opening again…"),
    "launch": ("Shine Up'ı şimdi aç", "Open Shine Up now"),
    "finish": ("Bitir", "Finish"),
    "failed": ("Kurulum tamamlanamadı", "Setup could not finish"),
    "failed_text": ("Shine Up açıksa kapatıp yeniden dene. Sorun sürerse bilgisayarı yeniden başlatmak çoğu zaman çözer.",
                    "If Shine Up is open, close it and try again. If it keeps happening, restarting the computer usually helps."),
    "retry": ("Yeniden dene", "Try again"),
    "close": ("Kapat", "Close"),
    "step1": ("Hoş geldin", "Welcome"),
    "step2": ("Kurulum", "Install"),
    "step3": ("Hazır", "Ready"),
    "pick": ("Shine Up nereye kurulsun?", "Where should Shine Up go?"),
    "missing": ("Bu kurulum dosyası eksik. Kurulumu GitHub'dan yeniden indir.",
                "This setup file is incomplete. Download it again from GitHub."),
}


TRACE = Path(tempfile.gettempdir()) / "ShineUpSetup-trace.txt"


def trace(text):
    """A few lines about each run (pages, the installer's command line and exit code) for support."""
    try:
        import time
        with TRACE.open("a", encoding="utf-8") as stream:
            print(time.strftime("%H:%M:%S"), text, file=stream)
    except OSError:
        pass


def t(key, *args):
    text = TEXT[key][0 if TR else 1]
    return text.format(*args) if args else text


def installed_folder():
    """Where Shine Up is already installed (so an update lands on top of it)."""
    try:
        import winreg
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(root, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1",
                                        0, winreg.KEY_READ | view) as key:
                        value = winreg.QueryValueEx(key, "InstallLocation")[0]
                        if value:
                            return str(Path(value))
                except OSError:
                    continue
    except ImportError:
        pass
    return ""


def default_folder():
    """The folder the setup window suggests: always one named "Shine Up". An earlier install is reused
    only when its folder already has that name (a copy put in some other folder, such as a test
    install, is not offered again); otherwise Program Files\Shine Up."""
    installed = installed_folder()
    if installed and Path(installed).name.casefold() == "shine up":
        return installed
    return str(Path(os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles")
                    or r"C:\Program Files") / "Shine Up")


VIOLET = "#8B5CF6"
VIOLET_DEEP = "#6D3FD8"
INK = "#F4EFFC"
MUTED = "#B9AECB"
CARD = "#16121F"
FIELD = "#221C2E"

STYLE = f"""
QWidget {{ color: {INK}; font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 10pt; }}
QLabel#title {{ font-size: 21pt; font-weight: 600; font-family: "Segoe UI Variable Display", "Segoe UI"; }}
QLabel#body {{ color: {MUTED}; font-size: 10.5pt; }}
QLabel#small {{ color: {MUTED}; font-size: 9pt; }}
QLabel#fieldLabel {{ color: {MUTED}; font-size: 9pt; font-weight: 600; letter-spacing: 0.4px; }}
QLineEdit {{ background: {FIELD}; border: 1px solid #332a44; border-radius: 8px; padding: 9px 12px;
             selection-background-color: {VIOLET}; }}
QLineEdit:focus {{ border-color: {VIOLET}; }}
QPushButton#primary {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #9D6BFF, stop:1 {VIOLET_DEEP});
    border: none; border-radius: 10px; padding: 11px 30px; font-weight: 600; font-size: 10.5pt; color: white; }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #AE85FF, stop:1 #7C4FEA); }}
QPushButton#primary:pressed {{ background: {VIOLET_DEEP}; }}
QPushButton#primary:disabled {{ background: #3a3050; color: #8d84a0; }}
QPushButton#secondary {{ background: transparent; border: 1px solid #3a3050; border-radius: 10px;
    padding: 11px 22px; color: {INK}; }}
QPushButton#secondary:hover {{ border-color: {VIOLET}; background: #1f1830; }}
QPushButton#ghost {{ background: {FIELD}; border: 1px solid #332a44; border-radius: 8px; padding: 9px 16px; }}
QPushButton#ghost:hover {{ border-color: {VIOLET}; }}
QPushButton#closeButton {{ background: transparent; border: none; border-radius: 8px; color: {MUTED};
    font-size: 13pt; padding: 0; }}
QPushButton#closeButton:hover {{ background: #c42b1c; color: white; }}
QCheckBox {{ spacing: 10px; color: {INK}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1.5px solid #4a3e60; background: {FIELD}; }}
QCheckBox::indicator:hover {{ border-color: {VIOLET}; }}
QCheckBox::indicator:checked {{ background: {VIOLET}; border-color: {VIOLET};
    image: url(CHECK); }}
"""


class Progress(QWidget):
    """A rounded violet bar with a soft moving shine while it waits."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(10)
        self._value = 0.0
        self.shine = 0.0
        self.animation = QPropertyAnimation(self, b"value", self)
        self.animation.setDuration(450)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.timer = QTimer(self, interval=30, timeout=self.tick)
        self.timer.start()

    def tick(self):
        self.shine = (self.shine + 0.012) % 1.4
        self.update()

    def get_value(self):
        return self._value

    def set_value(self, value):
        self._value = value
        self.update()

    value = Property(float, get_value, set_value)

    def go_to(self, value):
        value = max(0.0, min(1.0, value))
        end = self.animation.endValue()
        if end is not None and abs(float(end) - value) < 1e-4:
            return
        self.animation.stop()
        self.animation.setStartValue(self._value)
        self.animation.setEndValue(value)
        self.animation.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#2a2238"))
        p.drawRoundedRect(r, 5, 5)
        width = max(10.0, r.width() * self._value) if self._value > 0 else 0
        if width:
            fill = QRectF(0, 0, width, r.height())
            g = QLinearGradient(0, 0, r.width(), 0)
            g.setColorAt(0, QColor("#B48CFF"))
            g.setColorAt(1, QColor(VIOLET_DEEP))
            p.setBrush(g)
            p.drawRoundedRect(fill, 5, 5)
            x = (self.shine - 0.2) * r.width()
            s = QLinearGradient(x - 60, 0, x + 60, 0)
            s.setColorAt(0, QColor(255, 255, 255, 0))
            s.setColorAt(0.5, QColor(255, 255, 255, 70))
            s.setColorAt(1, QColor(255, 255, 255, 0))
            path = QPainterPath()
            path.addRoundedRect(fill, 5, 5)
            p.setClipPath(path)
            p.fillRect(fill, s)


class SidePanel(QWidget):
    """The violet left side: logo, name, version and the three steps."""

    def __init__(self, version):
        super().__init__()
        self.setFixedWidth(250)
        self.step = 0
        self.version = version
        self.logo = QPixmap(str(PAYLOAD / "icon.png"))
        self.logo_small = {}   # pixel ratio -> the logo shrunk for it

    def set_step(self, step):
        self.step = step
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r.adjusted(0, 0, 20, 0), 16, 16)
        p.setClipPath(path)
        g = QLinearGradient(0, 0, r.width() * .6, r.height())
        g.setColorAt(0, QColor("#4C1D95"))
        g.setColorAt(.55, QColor("#5B21B6"))
        g.setColorAt(1, QColor("#2E1065"))
        p.fillRect(r, g)
        glow = QRadialGradient(r.width() * .2, r.height() * .15, r.width() * .9)
        glow.setColorAt(0, QColor(196, 160, 255, 90))
        glow.setColorAt(1, QColor(196, 160, 255, 0))
        p.fillRect(r, glow)
        glow2 = QRadialGradient(r.width(), r.height(), r.width())
        glow2.setColorAt(0, QColor(236, 72, 153, 55))
        glow2.setColorAt(1, QColor(236, 72, 153, 0))
        p.fillRect(r, glow2)
        if not self.logo.isNull():
            # Shrunk ahead of time with area averaging for this screen: drawing the 512 px picture
            # straight into 64 px leaves a grainy, stepped outline.
            ratio = max(1.0, self.devicePixelRatioF())
            if ratio not in self.logo_small:
                side = round(64 * ratio)
                small = QPixmap.fromImage(self.logo.toImage().scaled(
                    side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                small.setDevicePixelRatio(ratio)
                self.logo_small[ratio] = small
            p.drawPixmap(QPointF(32, 44), self.logo_small[ratio])
        p.setPen(QColor("white"))
        p.setFont(QFont("Segoe UI Variable Display", 20, QFont.Weight.DemiBold))
        p.drawText(QRectF(32, 120, 200, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Shine Up")
        p.setPen(QColor(230, 220, 255, 170))
        p.setFont(QFont("Segoe UI", 9))
        p.drawText(QRectF(33, 156, 200, 20), Qt.AlignmentFlag.AlignLeft, self.version_label())
        y = 230
        for index, key in enumerate(("step1", "step2", "step3")):
            done, current = index < self.step, index == self.step
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("white") if (done or current) else QColor(255, 255, 255, 40))
            p.drawEllipse(QRectF(34, y + 2, 20, 20))
            p.setPen(QColor("#5B21B6") if (done or current) else QColor(255, 255, 255, 140))
            p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            p.drawText(QRectF(34, y + 2, 20, 20), Qt.AlignmentFlag.AlignCenter, "✓" if done else str(index + 1))
            p.setPen(QColor("white") if current else QColor(255, 255, 255, 150 if done else 110))
            p.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold if current else QFont.Weight.Normal))
            p.drawText(QRectF(66, y, 160, 24), Qt.AlignmentFlag.AlignVCenter, t(key))
            if index < 2:
                p.setPen(QPen(QColor(255, 255, 255, 60), 1.5))
                p.drawLine(44, y + 26, 44, y + 44)
            y += 48

    def version_label(self):
        v = self.version
        for stage in ("alpha", "beta", "rc"):
            v = v.replace(f"-{stage}.", f" {stage} ")
        return ("Sürüm " if TR else "Version ") + v if v else ""


class Window(QWidget):
    def __init__(self, info, arguments):
        super().__init__()
        self.info, self.arguments = info, arguments
        trace(f"setup window {info.get('version')} started with {arguments}")
        self.update_mode = any(a.upper().startswith("/DIR=") for a in arguments)
        self.relaunch = self.update_mode or any(a.upper() == "/RESTARTAPPLICATIONS" for a in arguments)
        self.process = None
        self.log_path = Path(tempfile.gettempdir()) / f"ShineUp-Setup-{os.getpid()}.log"
        self.drag = None
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Shine Up Setup" if not TR else "Shine Up Kurulumu")
        self.setWindowIcon(QIcon(str(PAYLOAD / "icon.png")))
        self.resize(780 + 40, 480 + 40)

        self.card = QWidget(self)
        self.card.setObjectName("card")
        self.card.setGeometry(20, 20, 780, 480)
        # The shadow is painted by paintEvent. A QGraphicsDropShadowEffect would draw the whole card
        # through an offscreen picture, which blurs every text in it on 125 % and 150 % screens.
        outer = QHBoxLayout(self.card)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.side = SidePanel(info["version"])
        outer.addWidget(self.side)
        right = QVBoxLayout()
        right.setContentsMargins(40, 14, 14, 30)
        bar = QHBoxLayout()
        bar.addStretch()
        self.close_button = QPushButton("✕")
        self.close_button.setObjectName("closeButton")
        self.close_button.setFixedSize(36, 30)
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.clicked.connect(self.close)
        bar.addWidget(self.close_button)
        right.addLayout(bar)
        self.pages = QStackedWidget()
        right.addWidget(self.pages, 1)
        wrap = QWidget()
        wrap.setLayout(right)
        outer.addWidget(wrap, 1)

        self.pages.addWidget(self.welcome_page())
        self.pages.addWidget(self.progress_page())
        self.pages.addWidget(self.done_page())
        self.pages.addWidget(self.failed_page())
        self.poll = QTimer(self, interval=150, timeout=self.read_progress)
        if self.update_mode:
            QTimer.singleShot(250, self.start)

    # Pages --------------------------------------------------------------------------------
    def page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 26, 0)
        layout.setSpacing(0)
        return page, layout

    @staticmethod
    def label(text, name, wrap=True):
        label = QLabel(text)
        label.setObjectName(name)
        label.setWordWrap(wrap)
        return label

    def buttons(self, layout, *buttons):
        row = QHBoxLayout()
        row.addStretch()
        for button in buttons:
            row.addWidget(button)
        layout.addStretch()
        layout.addLayout(row)

    def button(self, text, kind, slot):
        button = QPushButton(text)
        button.setObjectName(kind)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        return button

    def welcome_page(self):
        page, layout = self.page()
        layout.addWidget(self.label(t("welcome"), "title"))
        layout.addSpacing(10)
        layout.addWidget(self.label(t("intro"), "body"))
        layout.addSpacing(34)
        layout.addWidget(self.label(t("folder").upper(), "fieldLabel"))
        layout.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.folder = QLineEdit(default_folder())
        row.addWidget(self.folder, 1)
        row.addWidget(self.button(t("change"), "ghost", self.pick_folder))
        layout.addLayout(row)
        layout.addSpacing(20)
        self.desktop = QCheckBox(t("desktop"))
        self.desktop.setChecked(True)
        self.desktop.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.desktop)
        self.install_button = self.button(t("update") if installed_folder() else t("install"), "primary", self.start)
        self.install_button.setDefault(True)
        self.buttons(layout, self.button(t("cancel"), "secondary", self.close), self.install_button)
        return page

    def progress_page(self):
        page, layout = self.page()
        self.progress_title = self.label(t("updating") if self.update_mode else t("installing"), "title")
        layout.addWidget(self.progress_title)
        layout.addSpacing(10)
        layout.addWidget(self.label(t("wait"), "body"))
        layout.addSpacing(60)
        self.bar = Progress()
        layout.addWidget(self.bar)
        layout.addSpacing(12)
        row = QHBoxLayout()
        self.status = self.label(t("preparing"), "small", False)
        self.percent = self.label("0%", "small", False)
        row.addWidget(self.status, 1)
        row.addWidget(self.percent)
        layout.addLayout(row)
        layout.addStretch()
        return page

    def done_page(self):
        page, layout = self.page()
        layout.addWidget(self.label(t("done"), "title"))
        layout.addSpacing(10)
        self.done_text = self.label(t("updated_text") if self.relaunch else t("done_text"), "body")
        layout.addWidget(self.done_text)
        layout.addSpacing(34)
        self.launch = QCheckBox(t("launch"))
        self.launch.setChecked(True)
        self.launch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch.setVisible(not self.relaunch)
        layout.addWidget(self.launch)
        self.finish_button = self.button(t("finish"), "primary", self.finish)
        self.buttons(layout, self.finish_button)
        return page

    def failed_page(self):
        page, layout = self.page()
        layout.addWidget(self.label(t("failed"), "title"))
        layout.addSpacing(10)
        self.failed_text = self.label(t("failed_text"), "body")
        layout.addWidget(self.failed_text)
        self.buttons(layout, self.button(t("close"), "secondary", self.close), self.button(t("retry"), "primary", self.start))
        return page

    # Work ---------------------------------------------------------------------------------
    def pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, t("pick"), self.folder.text())
        if folder:
            folder = Path(folder)
            if folder.name.lower() != "shine up":
                folder = folder / "Shine Up"
            self.folder.setText(str(folder))

    def installer_path(self):
        override = os.environ.get("SHINEUP_SETUP_INNER")
        if override:
            return Path(override)
        for argument in self.arguments:
            if argument.upper().startswith("/INNER="):
                return Path(argument[7:].strip('"'))
        return PAYLOAD / self.info["installer"] if self.info["installer"] else None

    def start(self):
        inner = self.installer_path()
        if inner is None or not inner.exists():
            self.failed_text.setText(t("missing"))
            self.show_page(3)
            return
        # /SL5 is Inno's own hand-over between its loader and setup; it must not travel on.
        args = [a for a in self.arguments if not a.upper().startswith(("/LOG", "/LANG", "/INNER=", "/SP-", "/SL"))]
        args = [a for a in args if a.upper() not in ("/RESTARTAPPLICATIONS",)]
        if not self.update_mode:
            args += ["/DIR=" + self.folder.text().strip(),
                     "/MERGETASKS=" + ("desktopicon" if self.desktop.isChecked() else "!desktopicon")]
        args += ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS",
                 "/FORCECLOSEAPPLICATIONS", "/LANG=" + ("turkish" if TR else "english"), "/LOG=" + str(self.log_path)]
        try:
            self.log_path.unlink()
        except OSError:
            pass
        self.close_button.setEnabled(False)
        self.show_page(1)
        self.bar.set_value(0.0)
        self.bar.go_to(0.03)
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(lambda error: self.finished(-1, None) if error == QProcess.ProcessError.FailedToStart else None)
        if inner.suffix == ".py":  # a stand-in installer while testing the window
            self.process.setProgram(sys.executable)
            self.process.setArguments([str(inner), *args])
        else:
            self.process.setProgram(str(inner))
            self.process.setArguments(args)
        trace(f"run {self.process.program()} {self.process.arguments()}")
        self.process.start()
        self.poll.start()

    def read_progress(self):
        try:
            text = self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        copied = text.count("Dest filename:")
        total = self.info["files"] or 1
        share = min(1.0, copied / total)
        if copied:
            self.status.setText(t("files", copied, total) if copied < total else t("finishing"))
        self.bar.go_to(0.03 + 0.92 * share)
        self.percent.setText(f"{round((0.03 + 0.92 * share) * 100)}%")

    def finished(self, code, status):
        trace(f"installer finished: exit code {code}")
        self.poll.stop()
        self.close_button.setEnabled(True)
        if code == 0:
            self.bar.go_to(1.0)
            self.percent.setText("100%")
            self.status.setText(t("finishing"))
            QTimer.singleShot(500, lambda: self.show_page(2))
            if self.relaunch:
                QTimer.singleShot(900, self.open_app)
                QTimer.singleShot(2600, self.close)
        else:
            self.show_page(3)

    def show_page(self, index):
        trace(f"page {('welcome', 'progress', 'done', 'failed')[index]}")
        self.pages.setCurrentIndex(index)
        self.side.set_step({0: 0, 1: 1, 2: 3, 3: 1}[index])

    def target_folder(self):
        for a in self.arguments:
            if a.upper().startswith("/DIR="):
                return a[5:].strip('"')
        return self.folder.text().strip() if hasattr(self, "folder") else default_folder()

    def open_app(self):
        exe = Path(self.target_folder()) / "ShineUp.exe"
        if not exe.exists():
            return
        try:
            # Through Explorer, so Shine Up runs as the user and not with setup's admin rights.
            subprocess.Popen(["explorer.exe", str(exe)], close_fds=True)
        except OSError:
            pass

    def finish(self):
        if not self.relaunch and self.launch.isChecked():
            self.open_app()
        self.close()

    def closeEvent(self, event):
        if self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning:
            event.ignore()
            return
        try:
            self.log_path.unlink()
        except OSError:
            pass
        event.accept()

    # Frameless window: drag by any empty spot ------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.windowHandle()
            if handle is not None and handle.startSystemMove():
                return
            self.drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.move(event.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, event):
        self.drag = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # A soft shadow: rounded rectangles growing out from under the card, each a little more faint.
        p.setPen(Qt.PenStyle.NoPen)
        card = QRectF(self.card.geometry()).translated(0, 6)
        steps = 18
        for i in range(steps, 0, -1):
            p.setBrush(QColor(10, 0, 30, round(20 * (1 - i / (steps + 1)) ** 2) + 1))
            p.drawRoundedRect(card.adjusted(-i, -i * .6, i, i), 16 + i, 16 + i)
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.setBrush(QColor(CARD))
        p.drawRoundedRect(QRectF(self.card.geometry()).adjusted(.5, .5, -.5, -.5), 16, 16)


def check_image():
    """A small white tick for the checkboxes, saved next to the log."""
    path = Path(tempfile.gettempdir()) / "shineup-setup-check.png"
    pixmap = QPixmap(36, 36)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("white"), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline([QPoint(9, 19), QPoint(15, 25), QPoint(27, 12)])
    p.end()
    pixmap.save(str(path))
    return path.as_posix()


def silent(arguments):
    """No window: hand the command line to the packed installer as it is."""
    inner = os.environ.get("SHINEUP_SETUP_INNER") or (str(PAYLOAD / payload()["installer"]) if payload()["installer"] else "")
    if not inner or not Path(inner).exists():
        return 1
    return subprocess.call([inner, *arguments])


def sharp_on_scaled_screens():
    """Draw at the screen's real resolution. If anything in the process settles the DPI mode before
    Qt does (the packed launcher, for one), Windows draws the window at 100 % and stretches it,
    which blurs the text and the logo on 125 % or 150 % screens."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        if not user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):   # per monitor, version 2
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def dpi_mode():
    """How Windows draws this process: 0 unaware (stretched), 1 system, 2 per monitor."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        return user32.GetAwarenessFromDpiAwarenessContext(user32.GetThreadDpiAwarenessContext())
    except Exception:
        return "?"


def main():
    arguments = sys.argv[1:]
    if any(a.upper() in ("/SILENT", "/VERYSILENT") for a in arguments):
        sys.exit(silent(arguments))
    sharp_on_scaled_screens()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    app.setStyleSheet(STYLE.replace("CHECK", check_image()))
    window = Window(payload(), arguments)
    window.show()
    screen = window.screen()
    trace(f"screen scale {window.devicePixelRatioF():g} ({screen.name() if screen else '?'}), dpi mode {dpi_mode()}")
    shot = os.environ.get("SHINEUP_SETUP_SHOT")
    if shot:  # checking a build: save a picture of the window and leave
        QTimer.singleShot(1500, lambda: (window.grab().save(shot), app.quit()))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
