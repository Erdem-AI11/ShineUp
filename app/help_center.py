"""Shine Up's Help center: topics on the left, a search box, and the chosen guide on the right.

The text lives in app/help_content.py. The page rebuilds itself when it is shown, so it always
follows the current language and the light or dark theme.
"""
import html
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QTextBrowser,
                               QVBoxLayout, QWidget)

from app.help_content import chrome, sections


def _plain(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def section_text(section):
    """Everything a section says, as plain text, for searching."""
    parts = [section["title"], section["summary"]]
    for kind, value in section["blocks"]:
        if kind == "keys":
            parts += [f"{keys} {what}" for keys, what in value]
        elif isinstance(value, list):
            parts += value
        else:
            parts.append(value)
    return _plain(" ".join(parts)).casefold()


def palette(light):
    if light:
        return {"page": "#F4F5F7", "panel": "#FFFFFF", "line": "#E1E4EA", "ink": "#1F232A", "soft": "#3D434D",
                "muted": "#6B7280", "accent": "#E0684A", "pick": "#FEEDE9", "tip": "#F5F6F6", "warn": "#FFF4E5",
                "warn_edge": "#E7A33E", "key": "#F0F1F4", "key_edge": "#D5D9E0"}
    return {"page": "#121316", "panel": "#1A1C20", "line": "#2A2D33", "ink": "#EEF0F3", "soft": "#C9CED6",
            "muted": "#8C93A0", "accent": "#F8A692", "pick": "#2F3234", "tip": "#272A2D", "warn": "#2E2516",
            "warn_edge": "#C98A2E", "key": "#24272D", "key_edge": "#3A3E46"}


def section_html(section, words, c):
    """One guide as rich text for QTextBrowser (which knows a subset of HTML and CSS)."""
    out = [f'<h1 style="color:{c["ink"]}; font-size:22pt; font-weight:600; margin:0 0 4px 0;">{section["title"]}</h1>',
           f'<p style="color:{c["muted"]}; font-size:11pt; margin:0 0 14px 0;">{section["summary"]}</p>']
    body = f'color:{c["soft"]}; font-size:10.5pt; line-height:135%;'
    for kind, value in section["blocks"]:
        if kind == "h":
            out.append(f'<h2 style="color:{c["ink"]}; font-size:13pt; font-weight:600; margin:18px 0 6px 0;">{value}</h2>')
        elif kind == "p":
            out.append(f'<p style="{body} margin:0 0 8px 0;">{value}</p>')
        elif kind in ("list", "steps"):
            tag = "ol" if kind == "steps" else "ul"
            items = "".join(f'<li style="{body} margin:0 0 6px 0;">{item}</li>' for item in value)
            out.append(f'<{tag} style="margin:2px 0 8px 0; -qt-list-indent:1;">{items}</{tag}>')
        elif kind in ("tip", "warn"):
            back, label = (c["tip"], words[5]) if kind == "tip" else (c["warn"], words[6])
            edge = c["accent"] if kind == "tip" else c["warn_edge"]
            out.append(
                f'<table width="100%" cellspacing="0" cellpadding="12" style="margin:8px 0 12px 0;">'
                f'<tr><td width="4" style="background:{edge};"></td>'
                f'<td style="background:{back}; {body}"><b style="color:{edge};">{label}</b><br>{value}</td></tr></table>')
        elif kind == "keys":
            rows = "".join(
                f'<tr><td valign="middle" style="padding:7px 14px 7px 0; border-bottom:1px solid {c["line"]};" width="38%">'
                f'<span style="background:{c["key"]}; color:{c["ink"]}; font-family:Consolas,monospace; font-size:9.5pt;">'
                f'&nbsp;{html.escape(keys)}&nbsp;</span></td>'
                f'<td valign="middle" style="{body} padding:7px 0; border-bottom:1px solid {c["line"]};">{what}</td></tr>'
                for keys, what in value)
            out.append(
                f'<table width="100%" cellspacing="0" cellpadding="0" style="margin:4px 0 12px 0;">'
                f'<tr><td style="color:{c["muted"]}; font-size:9pt; font-weight:600; padding:0 0 6px 0;">{words[7]}</td>'
                f'<td style="color:{c["muted"]}; font-size:9pt; font-weight:600; padding:0 0 6px 0;">{words[8]}</td></tr>'
                f'{rows}</table>')
    return "".join(out)


class HelpCenter(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ref = window
        self.setObjectName("helpPage")
        self.language = None
        self.light = None
        self.sections = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(16)

        top = QHBoxLayout()
        top.setSpacing(16)
        heading = QVBoxLayout()
        heading.setSpacing(2)
        self.title = QLabel()
        self.title.setObjectName("helpTitle")
        self.subtitle = QLabel()
        self.subtitle.setObjectName("helpSubtitle")
        heading.addWidget(self.title)
        heading.addWidget(self.subtitle)
        self.subtitle.hide()            # it only said again what the title says
        top.addLayout(heading, 1)
        self.search = QLineEdit()
        self.search.setObjectName("helpSearch")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(300)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.find_next)
        top.addWidget(self.search, 0, Qt.AlignmentFlag.AlignVCenter)
        self.back = QPushButton()
        self.back.setObjectName("helpBack")
        self.back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back.clicked.connect(self.go_back)
        top.addWidget(self.back, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(16)
        self.topics = QListWidget()
        self.topics.setObjectName("helpTopics")
        self.topics.setFixedWidth(270)
        self.topics.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.topics.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.topics.setWordWrap(True)
        self.topics.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.topics.currentRowChanged.connect(self.show_section)
        body.addWidget(self.topics)
        self.reader = QTextBrowser()
        self.reader.setObjectName("helpReader")
        self.reader.setOpenExternalLinks(True)
        self.reader.document().setDocumentMargin(22)
        body.addWidget(self.reader, 1)
        self.empty = QLabel()
        self.empty.setObjectName("helpEmpty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.hide()
        body.addWidget(self.empty, 1)
        root.addLayout(body, 1)

    # Building ---------------------------------------------------------------------------------
    def current_language(self):
        return self.window_ref.settings.get("language", "tr") if hasattr(self.window_ref, "settings") else "en"

    def refresh(self, force=False):
        language = self.current_language()
        light = bool(getattr(self.window_ref, "_theme_is_light", False))
        if not force and language == self.language and light == self.light:
            return
        keep = self.sections[self.topics.currentRow()]["id"] if self.sections and self.topics.currentRow() >= 0 else None
        self.language, self.light = language, light
        self.words = chrome(language)
        self.colors = palette(light)
        self.sections = sections(language)
        self.texts = [section_text(s) for s in self.sections]
        self.title.setText(self.words[0])
        self.subtitle.setText(self.words[1])
        self.search.setPlaceholderText(self.words[2])
        self.back.setText(self.words[9])
        self.empty.setText(self.words[3])
        self.setStyleSheet(self.style_sheet())
        c = self.colors
        self.back.setStyleSheet(f"QPushButton {{ background: transparent; color: {c['ink']}; border: 1px solid {c['line']};"
                                f" border-radius: 9px; padding: 8px 18px; font-size: 10.5pt; }}"
                                f" QPushButton:hover {{ border-color: {c['accent']}; }}")
        self.topics.blockSignals(True)
        self.topics.clear()
        for section in self.sections:
            item = QListWidgetItem(section["title"])
            item.setToolTip(section["summary"])
            self.topics.addItem(item)
        self.topics.blockSignals(False)
        ids = [s["id"] for s in self.sections]
        self.topics.setCurrentRow(ids.index(keep) if keep in ids else 0)
        self.show_section(self.topics.currentRow())
        self.filter(self.search.text())

    def style_sheet(self):
        c = self.colors
        return f"""
            QWidget#helpPage {{ background: {c['page']}; }}
            QLabel#helpTitle {{ color: {c['ink']}; font-size: 20pt; font-weight: 600; }}
            QLabel#helpSubtitle, QLabel#helpEmpty {{ color: {c['muted']}; font-size: 10.5pt; }}
            QLineEdit#helpSearch {{ background: {c['panel']}; color: {c['ink']}; border: 1px solid {c['line']};
                border-radius: 9px; padding: 8px 12px; font-size: 10.5pt; selection-background-color: {c['accent']}; }}
            QLineEdit#helpSearch:focus {{ border-color: {c['accent']}; }}
            QPushButton#helpBack {{ background: transparent; color: {c['ink']}; border: 1px solid {c['line']};
                border-radius: 9px; padding: 8px 18px; font-size: 10.5pt; }}
            QPushButton#helpBack:hover {{ border-color: {c['accent']}; }}
            QListWidget#helpTopics {{ background: {c['panel']}; color: {c['soft']}; border: 1px solid {c['line']};
                border-radius: 12px; padding: 8px; font-size: 10.5pt; outline: 0; }}
            QListWidget#helpTopics::item {{ padding: 9px 12px; border-radius: 8px; margin: 1px 0; }}
            QListWidget#helpTopics::item:hover {{ background: {c['pick']}; }}
            QListWidget#helpTopics::item:selected {{ background: {c['pick']}; color: {c['ink']}; font-weight: 600; }}
            QTextBrowser#helpReader {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 12px;
                padding: 4px; selection-background-color: {c['accent']}; }}
            QWidget#helpPage QScrollBar:vertical {{ background: {c['panel']}; width: 10px; margin: 0; border: 0; }}
            QWidget#helpPage QScrollBar::handle:vertical {{ background: {c['line']}; border-radius: 4px; min-height: 32px;
                margin: 4px 2px 4px 0; }}
            QWidget#helpPage QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
            QWidget#helpPage QScrollBar::add-line, QWidget#helpPage QScrollBar::sub-line {{ height: 0; width: 0; border: 0; }}
            QWidget#helpPage QScrollBar::add-page, QWidget#helpPage QScrollBar::sub-page {{ background: transparent; }}
        """

    # Reading and searching --------------------------------------------------------------------
    def show_section(self, row):
        if not (0 <= row < len(self.sections)):
            return
        self.reader.setHtml(section_html(self.sections[row], self.words, self.colors))
        self.reader.verticalScrollBar().setValue(0)
        if self.search.text().strip():
            self.find_next(from_top=True)

    def filter(self, text):
        query = text.strip().casefold()
        first = None
        for row, words in enumerate(self.texts):
            hidden = bool(query) and query not in words
            self.topics.item(row).setHidden(hidden)
            if not hidden and first is None:
                first = row
        found = first is not None
        self.reader.setVisible(found)
        self.empty.setVisible(not found)
        if found and (self.topics.currentRow() < 0 or self.topics.item(self.topics.currentRow()).isHidden()):
            self.topics.setCurrentRow(first)
        elif found and query:
            self.find_next(from_top=True)

    def find_next(self, from_top=False):
        query = self.search.text().strip()
        if not query:
            return
        if from_top:
            cursor = self.reader.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            self.reader.setTextCursor(cursor)
        if not self.reader.find(query) and not from_top:
            self.find_next(from_top=True)

    def open_topic(self, topic_id):
        self.refresh()
        for row, section in enumerate(self.sections):
            if section["id"] == topic_id:
                self.search.clear()
                self.topics.setCurrentRow(row)
                return True
        return False

    def go_back(self):
        window = self.window_ref
        origin = getattr(window, "help_origin", None)
        if origin is not None:
            window.pages.setCurrentWidget(origin)

    def showEvent(self, event):
        self.refresh()
        super().showEvent(event)
