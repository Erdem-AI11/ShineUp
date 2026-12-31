"""About Shine Up: the maker, the version and the legal lines, in one plain card."""
import math
import platform

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
                               QWidget)

from app.brand import company_room, paint_company, paint_mark
from app.core import APP_DIR, msg
from app.import_dialogs import _Card

COMPANY = "Steelstead Studios"
FOUNDER = "Berkay Erdem"
WEBSITE = "https://erdem-ai11.github.io/ShineUp/"
REPOSITORY = "https://github.com/Erdem-AI11/ShineUp"


def windows_name():
    """Windows 10 or 11 (Python reports 10 for both; 11 starts at build 22000) and the build."""
    try:
        build = int(platform.version().split(".")[-1])
    except ValueError:
        build = 0
    return f"Windows {11 if build >= 22000 else platform.release()}" + (f" (build {build})" if build else "")


def release_label(version):
    """0.1.2-beta.1 -> 0.1.2 Beta 1; 2312.1.0 -> 2312.1."""
    from updater import shown_version
    text = shown_version(version or "")
    for stage in ("alpha", "beta", "rc"):
        text = text.replace(f"-{stage}.", f" {stage.capitalize() if stage != 'rc' else 'RC'} ")
    return text


class Rule(QWidget):
    """One thin line across the card."""

    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.color = QColor(color)
        self.setFixedHeight(1)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), self.color)


class AboutMark(QWidget):
    """The Shine Up mark on its own, drawn crisp for the screen."""

    def __init__(self, size, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        paint_mark(QPainter(self), self.rect())


class CompanyLogo(QWidget):
    """The maker's logo, for the card's own ground."""

    def __init__(self, height, light, parent=None):
        super().__init__(parent)
        self.light = light
        self.setFixedSize(math.ceil(company_room(height)) + 1, height)
        self.setAccessibleName(COMPANY)

    def paintEvent(self, event):
        paint_company(QPainter(self), self.rect(), self.light)


class PartsDialog(_Card):
    """The names and licences of what Shine Up is built with (assets/licences.txt)."""

    def __init__(self, parent):
        super().__init__(parent, 620)
        c = self.colors
        layout = self.body_layout((24, 20, 24, 14))
        title = QLabel(str(msg("Open-source software")))
        title.setObjectName("cardTitle")
        layout.addWidget(title)
        layout.addSpacing(12)
        self.text = QPlainTextEdit((APP_DIR / "assets" / "licences.txt").read_text(encoding="utf-8"))
        self.text.setReadOnly(True)
        self.text.setFixedHeight(380)
        self.text.setAccessibleName(str(msg("Open-source software")))
        self.text.setStyleSheet(f"QPlainTextEdit {{ color: {c['ink']}; background: transparent; border: 1px solid {c['line']}; "
                                f"border-radius: 3px; padding: 8px; font-size: 9pt; }}")
        layout.addWidget(self.text)
        layout.addSpacing(12)
        row = QHBoxLayout()
        row.addStretch()
        close = QPushButton(str(msg("Close")))
        close.setObjectName("cardPrimary")
        close.setDefault(True)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        row.addWidget(close)
        layout.addLayout(row)


class AboutDialog(_Card):
    """Name and version at the top, then who makes it and the plain facts, then the legal lines."""

    def __init__(self, parent):
        super().__init__(parent, 480)
        try:
            from updater import VERSION
        except Exception:
            VERSION = ""
        self.version = VERSION
        c = self.colors
        layout = self.body_layout((0, 0, 0, 0))

        head = QHBoxLayout()
        head.setContentsMargins(24, 22, 24, 18)
        head.setSpacing(14)
        head.addWidget(AboutMark(36, self), 0, Qt.AlignmentFlag.AlignVCenter)
        names = QVBoxLayout()
        names.setSpacing(1)
        name = QLabel("Shine Up")
        name.setStyleSheet('font-family: Georgia, "Times New Roman", serif; font-size: 17pt; font-weight: 400;')
        names.addWidget(name)
        head.addLayout(names, 1)
        version = QLabel(str(msg("Version {0}", release_label(VERSION) or "—")))
        version.setStyleSheet(f"color: {c['muted']}; font-size: 9.5pt;")
        version.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        head.addWidget(version, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)
        layout.addWidget(Rule(c["line"], self))

        inner = QVBoxLayout()
        inner.setContentsMargins(24, 18, 24, 18)
        inner.setSpacing(0)
        inner.addWidget(CompanyLogo(26, c["light"], self))
        inner.addSpacing(10)
        person = QLabel(str(msg("Founder and lead developer: {0}", FOUNDER)))
        person.setStyleSheet(f"color: {c['muted']}; font-size: 9.5pt;")
        inner.addWidget(person)
        inner.addSpacing(12)
        about = QLabel(str(msg("Shine Up brings slide design, templates, charts and live presenting together in one "
                               "app. Open PowerPoint, Google Slides and PDF files, edit them, and present on a "
                               "second screen.")))
        about.setWordWrap(True)
        about.setStyleSheet(f"color: {c['ink']}; font-size: 9.5pt;")
        inner.addWidget(about)
        inner.addSpacing(16)

        facts = QGridLayout()
        facts.setContentsMargins(0, 0, 0, 0)
        facts.setHorizontalSpacing(18)
        facts.setVerticalSpacing(6)
        rows = ((msg("Version"), release_label(VERSION) or "—"),
                (msg("Release channel"), msg("Beta") if "beta" in VERSION else msg("Stable")),
                (msg("System"), f"{windows_name()} · {platform.machine() or 'x64'}"),
                (msg("Made with"), "Qt for Python (PySide6), python-pptx"))
        for row, (key_text, value) in enumerate(rows):
            key = QLabel(str(key_text))
            key.setStyleSheet(f"color: {c['muted']}; font-size: 9pt;")
            val = QLabel(str(value))
            val.setStyleSheet("font-size: 9pt;")
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            facts.addWidget(key, row, 0)
            facts.addWidget(val, row, 1)
        facts.setColumnStretch(1, 1)
        inner.addLayout(facts)
        inner.addSpacing(16)

        links = QHBoxLayout()
        links.setSpacing(16)
        for caption_key, url in (("Website", WEBSITE), ("Release notes", REPOSITORY + "/releases"),
                                 ("Report a problem", REPOSITORY + "/issues")):
            link = QLabel(f'<a href="{url}" style="color:{"#ea3d14" if c["light"] else "#ff7a52"}; '
                          f'text-decoration:none;">{msg(caption_key)}</a>')
            link.setOpenExternalLinks(True)
            link.setCursor(Qt.CursorShape.PointingHandCursor)
            link.setToolTip(url)
            link.setStyleSheet("font-size: 9pt;")
            links.addWidget(link)
        parts = QLabel(f'<a href="parts" style="color:{"#ea3d14" if c["light"] else "#ff7a52"}; '
                       f'text-decoration:none;">{msg("Open-source software")}</a>')
        parts.setCursor(Qt.CursorShape.PointingHandCursor)
        parts.setStyleSheet("font-size: 9pt;")
        parts.linkActivated.connect(lambda _link: PartsDialog(self).exec())
        links.addStretch()
        inner.addLayout(links)
        for link in (*(links.itemAt(at).widget() for at in range(3)), parts):
            link.setParent(self)
            link.ensurePolished()
        # The longer languages take a second line.
        if sum(links.itemAt(at).sizeHint().width() + links.spacing() for at in range(3)) + parts.sizeHint().width() <= self.width() - 48:
            links.insertWidget(3, parts)
        else:
            inner.addSpacing(4)
            inner.addWidget(parts, 0, Qt.AlignmentFlag.AlignLeft)
        inner.addSpacing(14)

        legal = QLabel(str(msg("© {0} {1}. All rights reserved.", 2026, COMPANY)) + "<br>" +
                       str(msg("Shine Up uses Qt for Python (PySide6), available under the GNU LGPL version 3.")))
        legal.setWordWrap(True)
        legal.setStyleSheet(f"color: {c['muted']}; font-size: 8pt;")
        inner.addWidget(legal)
        layout.addLayout(inner)
        layout.addWidget(Rule(c["line"], self))

        buttons = QHBoxLayout()
        buttons.setContentsMargins(24, 12, 24, 12)
        buttons.setSpacing(8)
        buttons.addStretch()
        self.copy_button = QPushButton(str(msg("Copy details")))
        self.copy_button.setObjectName("cardSecondary")
        self.copy_button.setToolTip(str(msg("Copies the version and system, handy when you report a problem.")))
        self.copy_button.clicked.connect(self.copy_details)
        buttons.addWidget(self.copy_button)
        close = QPushButton(str(msg("Close")))
        close.setObjectName("cardPrimary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        for button in (self.copy_button, close):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addLayout(buttons)

    def details(self):
        return (f"Shine Up {self.version}\n{COMPANY}\n"
                f"{windows_name()} {platform.machine()}\n"
                f"Python {platform.python_version()}")

    def copy_details(self):
        QApplication.clipboard().setText(self.details())
        self.copy_button.setText(str(msg("Copied")))
