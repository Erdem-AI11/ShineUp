"""About Shine Up: the maker, the version and the legal lines, in one calm card."""
import platform

from PySide6.QtCore import QRectF, QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from app.core import brand_scaled, brand_wordmark, msg
from app.import_dialogs import _Card

COMPANY = "Erdem Corporation"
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
    """0.1.2-beta.1 -> 0.1.2 Beta 1."""
    text = version or ""
    for stage in ("alpha", "beta", "rc"):
        text = text.replace(f"-{stage}.", f" {stage.capitalize() if stage != 'rc' else 'RC'} ")
    return text


class AboutHeader(QWidget):
    """The violet band with the mark, the name and the version."""

    def __init__(self, version, parent=None):
        super().__init__(parent)
        self.version = version
        self.mark = brand_wordmark().copy(0, 0, 310, 300)
        self.marks = {}
        self.setFixedHeight(150)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        band = QPainterPath()
        band.setFillRule(Qt.FillRule.WindingFill)   # the overlap of the two shapes stays filled
        band.addRoundedRect(r, 14, 14)
        band.addRect(QRectF(r.x(), r.bottom() - 20, r.width(), 20))   # square bottom corners
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor("#3B1D7A"))
        g.setColorAt(.6, QColor("#5B21B6"))
        g.setColorAt(1, QColor("#7C3AED"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawPath(band.simplified())
        tile = QRectF(30, 36, 78, 78)
        p.setBrush(QColor(10, 6, 20, 210))
        p.drawRoundedRect(tile, 18, 18)
        ratio = self.devicePixelRatioF()
        if ratio not in self.marks:
            self.marks[ratio] = brand_scaled(self.mark, 52, 52, ratio)
        p.drawPixmap(tile.adjusted(13, 13, -13, -13).toRect(), self.marks[ratio])
        p.setPen(QColor("white"))
        font = QFont(self.font())
        font.setPointSize(24)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.drawText(QRectF(128, 40, r.width() - 150, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Shine Up")
        small = QFont(self.font())
        small.setPointSize(10)
        p.setFont(small)
        p.setPen(QColor(236, 228, 255, 215))
        p.drawText(QRectF(129, 80, r.width() - 150, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   str(msg("Presentation software for Windows")))
        chip_font = QFont(self.font())
        chip_font.setPointSize(9)
        chip_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(chip_font)
        text = str(msg("Version {0}", release_label(self.version)))
        width = p.fontMetrics().horizontalAdvance(text) + 20
        chip = QRectF(129, 106, width, 22)
        p.setBrush(QColor(255, 255, 255, 38))
        p.setPen(QPen(QColor(255, 255, 255, 70), 1))
        p.drawRoundedRect(chip, 11, 11)
        p.setPen(QColor("white"))
        p.drawText(chip, Qt.AlignmentFlag.AlignCenter, text)


class AboutDialog(_Card):
    def __init__(self, parent):
        super().__init__(parent, 520)
        try:
            from updater import VERSION
        except Exception:
            VERSION = ""
        self.version = VERSION
        c = self.colors
        layout = self.body_layout((0, 0, 0, 22))
        layout.addWidget(AboutHeader(VERSION, self))

        inner = QVBoxLayout()
        inner.setContentsMargins(30, 22, 30, 0)
        inner.setSpacing(0)

        caption = QLabel(str(msg("Developed by")).upper())
        caption.setStyleSheet(f"color: {c['muted']}; font-size: 8.5pt; font-weight: 600; letter-spacing: 1px;")
        inner.addWidget(caption)
        inner.addSpacing(6)
        company = QLabel(COMPANY)
        company.setStyleSheet("font-size: 14pt; font-weight: 600;")
        inner.addWidget(company)
        person = QLabel(str(msg("Founder and lead developer: {0}", FOUNDER)))
        person.setStyleSheet(f"color: {c['muted']}; font-size: 10pt;")
        inner.addWidget(person)
        inner.addSpacing(16)

        about = QLabel(str(msg("Shine Up brings slide design, templates, charts and live presenting together in one "
                               "app. Open PowerPoint, Google Slides and PDF files, edit them, and present on a "
                               "second screen.")))
        about.setWordWrap(True)
        about.setStyleSheet(f"color: {c['ink']}; font-size: 10pt;")
        inner.addWidget(about)
        inner.addSpacing(18)

        facts = QGridLayout()
        facts.setHorizontalSpacing(18)
        facts.setVerticalSpacing(8)
        rows = ((msg("Version"), release_label(VERSION) or "—"),
                (msg("Release channel"), msg("Beta") if "beta" in VERSION else msg("Stable")),
                (msg("System"), f"{windows_name()} · {platform.machine() or 'x64'}"),
                (msg("Made with"), "Qt for Python (PySide6), python-pptx"))
        for row, (name, value) in enumerate(rows):
            key = QLabel(str(name))
            key.setStyleSheet(f"color: {c['muted']}; font-size: 9.5pt;")
            val = QLabel(str(value))
            val.setStyleSheet("font-size: 9.5pt;")
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            facts.addWidget(key, row, 0)
            facts.addWidget(val, row, 1)
        facts.setColumnStretch(1, 1)
        box = QWidget()
        box.setObjectName("aboutFacts")
        box.setStyleSheet(f"QWidget#aboutFacts {{ background: {c['card']}; border: 1px solid {c['line']}; border-radius: 10px; }}")
        box.setLayout(facts)
        facts.setContentsMargins(16, 14, 16, 14)
        inner.addWidget(box)
        inner.addSpacing(16)

        links = QHBoxLayout()
        links.setSpacing(18)
        for caption_key, url in (("Website", WEBSITE), ("Release notes", REPOSITORY + "/releases"),
                                 ("Report a problem", REPOSITORY + "/issues")):
            link = QLabel(f'<a href="{url}" style="color:{"#6D4AE0" if c["light"] else "#B79CFF"}; '
                          f'text-decoration:none;">{msg(caption_key)} ↗</a>')
            link.setOpenExternalLinks(True)
            link.setCursor(Qt.CursorShape.PointingHandCursor)
            link.setStyleSheet("font-size: 9.5pt;")
            links.addWidget(link)
        links.addStretch()
        inner.addLayout(links)
        inner.addSpacing(18)

        legal = QLabel(str(msg("© {0} {1}. All rights reserved.", 2026, FOUNDER)) + "<br>" +
                       str(msg("Shine Up uses Qt for Python (PySide6), available under the GNU LGPL version 3.")))
        legal.setWordWrap(True)
        legal.setStyleSheet(f"color: {c['muted']}; font-size: 8.5pt;")
        inner.addWidget(legal)
        inner.addSpacing(20)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.copy_button = QPushButton(str(msg("Copy details")))
        self.copy_button.setObjectName("cardSecondary")
        self.copy_button.setToolTip(str(msg("Copies the version and system, handy when you report a problem.")))
        self.copy_button.clicked.connect(self.copy_details)
        buttons.addWidget(self.copy_button)
        buttons.addStretch()
        close = QPushButton(str(msg("Close")))
        close.setObjectName("cardPrimary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        for button in (self.copy_button, close):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        inner.addLayout(buttons)
        layout.addLayout(inner)

    def details(self):
        return (f"Shine Up {self.version}\n{COMPANY}\n"
                f"{windows_name()} {platform.machine()}\n"
                f"Python {platform.python_version()}")

    def copy_details(self):
        QApplication.clipboard().setText(self.details())
        self.copy_button.setText(str(msg("Copied")))
