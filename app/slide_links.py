"""Links and action buttons: an object on a slide that, clicked during a show, goes to another
slide or opens a web page.

A link lives on the object as item["link"] = {"kind": ..., "cue": ..., "url": ...}:
  next, previous, first, last  - move through the deck
  slide                        - one slide, by its cue_id (kept when slides are moved)
  url                          - a web page or an email address, opened in the browser
"""
from urllib.parse import urlparse

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton

from app.widgets.choice_box import ChoiceBox
from app.core import msg

LINK_KINDS = ("next", "previous", "first", "last", "slide", "url")
LINK_NAMES = {"next": "Next slide", "previous": "Previous slide", "first": "First slide",
              "last": "Last slide", "slide": "A slide in this presentation", "url": "Web page"}
LINKABLE = ("text", "shape", "line", "image", "chart")

# Ready-made action buttons: (link kind, caption)
ACTION_BUTTONS = (("previous", "‹  {0}", "Previous"), ("next", "{0}  ›", "Next"),
                  ("first", "«  {0}", "First slide"), ("last", "{0}  »", "Last slide"))


def clean_url(text):
    """A web address someone typed, made openable; empty when it is not one we follow."""
    text = (text or "").strip()
    if not text:
        return ""
    import re
    scheme = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*):(?!\d)", text)
    if scheme and scheme.group(1).lower() not in ("http", "https", "mailto"):
        return ""          # javascript:, file: and the like are never followed
    if "@" in text and "://" not in text and not text.lower().startswith("mailto:") and " " not in text:
        text = "mailto:" + text
    elif "://" not in text and not text.lower().startswith("mailto:"):
        text = "https://" + text
    parts = urlparse(text)
    if parts.scheme.lower() not in ("http", "https", "mailto"):
        return ""
    if parts.scheme.lower() != "mailto" and not parts.netloc:
        return ""
    return text


def valid_link(link):
    if not isinstance(link, dict) or link.get("kind") not in LINK_KINDS:
        return False
    if link["kind"] == "url":
        return bool(clean_url(link.get("url")))
    if link["kind"] == "slide":
        return bool(link.get("cue"))
    return True


def resolve(link, pages, index):
    """Where a link goes from slide `index` of `pages`: ("slide", n), ("url", address) or None."""
    if not valid_link(link) or not pages:
        return None
    kind, last = link["kind"], len(pages) - 1
    if kind == "url":
        return ("url", clean_url(link.get("url")))
    if kind == "slide":
        for number, page in enumerate(pages):
            if page.get("cue_id") == link.get("cue"):
                return ("slide", number)
        return None          # that slide was deleted or is skipped in this show
    target = {"next": index + 1, "previous": index - 1, "first": 0, "last": last}[kind]
    return ("slide", target) if 0 <= target <= last and target != index else None


def item_hit(item, x, y):
    """Whether a slide point falls on an object: its box, turned with it."""
    rect = QRectF(float(item.get("x", 0)), float(item.get("y", 0)),
                  float(item.get("w", 0)), float(item.get("h", 0)))
    if item.get("type") in ("line", "stroke"):
        from app.graphics import vector_hit
        return vector_hit(item, x, y, 14)
    from app.graphics import item_turn
    turn = item_turn(item)
    point = QPointF(x, y)
    if turn is not None:
        point = turn.inverted()[0].map(point)
    return rect.adjusted(-2, -2, 2, 2).contains(point)


def linked_item_at(items, x, y):
    """The top linked object under a slide point, or None. An unlinked object on top of it covers it."""
    for item in reversed(items or []):
        if item.get("hidden") or not item_hit(item, x, y):
            continue
        return item if valid_link(item.get("link")) else None
    return None


def slide_point(rect, slide_w, slide_h, point):
    """A point in a widget, as a point on the slide shown fitted in `rect`; None when outside it."""
    if rect.isEmpty() or not rect.contains(QPointF(point)):
        return None
    return ((point.x() - rect.left()) * slide_w / rect.width(),
            (point.y() - rect.top()) * slide_h / rect.height())


def page_label(number, page):
    """"3 · Title of the slide" for a slide picker."""
    text = ""
    for item in page.get("items", []):
        if item.get("type", "text") == "text" and not item.get("countdown") and str(item.get("text", "")).strip():
            text = " ".join(str(item["text"]).split())
            break
    text = text if len(text) <= 46 else text[:45] + "…"
    return f"{number + 1}" + (f"  ·  {text}" if text else "")


def ensure_cue(page):
    import uuid
    return page.setdefault("cue_id", uuid.uuid4().hex)


def link_summary(link, pages=None):
    """A short line for a link: "Next slide", "Slide 4", "example.com"."""
    if not valid_link(link):
        return ""
    if link["kind"] == "url":
        parts = urlparse(clean_url(link.get("url")))
        return parts.path if parts.scheme == "mailto" else (parts.netloc + parts.path).rstrip("/")
    if link["kind"] == "slide":
        number = next((n for n, page in enumerate(pages or []) if page.get("cue_id") == link.get("cue")), None)
        return str(msg("Slide {0}", number + 1)) if number is not None else str(msg("Deleted slide"))
    return str(msg(LINK_NAMES[link["kind"]]))


def action_button(kind, slide_w, slide_h, order=0):
    """A ready action button: a rounded violet key with its caption, at the slide's bottom right."""
    caption = next((str(form).format(msg(word)) for k, form, word in ACTION_BUTTONS if k == kind), "")
    width, height, margin = 150, 42, 24
    return {"type": "shape", "shape": "rectangle", "radius": .22, "thickness": 4, "dash": "Solid",
            "x": int(slide_w - margin - width - order * (width + 10)), "y": int(slide_h - margin - height),
            "w": width, "h": height, "font": 18, "color": QColor("#EA3D14"), "opacity": 100,
            "text": caption, "link": {"kind": kind}}


def edit_link(parent, link, pages, current):
    """Ask where an object should link to. Returns the new link, {} to remove it, or None if cancelled."""
    from app.import_dialogs import _Card, combo_arrow

    dialog = _Card(parent, 420)
    c = dialog.colors
    arrow = combo_arrow(c)
    dialog.setStyleSheet(dialog.styleSheet() + f"""
        QComboBox, QLineEdit {{ background: {c['card']}; color: {c['ink']}; border: 1px solid {c['line']};
            border-radius: 3px; padding: 0 8px; min-height: 28px; max-height: 28px; font-size: 9.5pt; }}
        QComboBox:focus, QLineEdit:focus {{ border-color: {c['accent_hi']}; }}
        QComboBox::drop-down {{ border: 0; width: 26px; background: transparent; }}
        QComboBox::down-arrow {{ image: url({arrow}); width: 12px; height: 12px; }}
        QComboBox QAbstractItemView {{ background: {c['back']}; color: {c['ink']}; border: 1px solid {c['line']};
            selection-background-color: {c['pick']}; selection-color: {c['ink']}; outline: 0; }}
        QLabel#linkError {{ color: #d9534f; font-size: 9pt; }}
    """)
    layout = dialog.body_layout((24, 20, 24, 18))
    title = QLabel(str(msg("Link")))
    title.setObjectName("cardTitle")
    layout.addWidget(title)
    layout.addSpacing(4)
    note = QLabel(str(msg("Clicking this object during the show goes here.")))
    note.setObjectName("cardMuted")
    note.setWordWrap(True)
    layout.addWidget(note)
    layout.addSpacing(16)

    kind_box = ChoiceBox()
    for kind in LINK_KINDS:
        kind_box.addItem(str(msg(LINK_NAMES[kind])), kind)
    layout.addWidget(kind_box)
    layout.addSpacing(8)

    slide_box = ChoiceBox()
    for number, page in enumerate(pages):
        if number != current:
            slide_box.addItem(page_label(number, page), number)
    layout.addWidget(slide_box)
    url_edit = QLineEdit()
    url_edit.setPlaceholderText("https://")
    layout.addWidget(url_edit)
    error = QLabel("")
    error.setObjectName("linkError")
    error.hide()
    layout.addSpacing(4)
    layout.addWidget(error)
    layout.addSpacing(16)

    row = QHBoxLayout()
    remove = QPushButton(str(msg("Remove link")))
    remove.setObjectName("cardSecondary")
    remove.setVisible(valid_link(link))
    row.addWidget(remove)
    row.addStretch()
    cancel = QPushButton(str(msg("Cancel")))
    cancel.setObjectName("cardSecondary")
    done = QPushButton(str(msg("OK")))
    done.setObjectName("cardPrimary")
    done.setDefault(True)
    row.addWidget(cancel)
    row.addSpacing(8)
    row.addWidget(done)
    layout.addLayout(row)
    for button in (remove, cancel, done):
        button.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_fields():
        kind = kind_box.currentData()
        slide_box.setVisible(kind == "slide")
        url_edit.setVisible(kind == "url")
        error.hide()
        if dialog.isVisible():
            dialog.layout().invalidate()
            dialog.layout().activate()
            dialog.setFixedHeight(dialog.layout().totalHeightForWidth(dialog.width()))
    kind_box.currentIndexChanged.connect(lambda _: show_fields())

    if valid_link(link):
        kind_box.setCurrentIndex(LINK_KINDS.index(link["kind"]))
        if link["kind"] == "url":
            url_edit.setText(link.get("url", ""))
        elif link["kind"] == "slide":
            number = next((n for n, page in enumerate(pages) if page.get("cue_id") == link.get("cue")), None)
            position = slide_box.findData(number)
            if position >= 0:
                slide_box.setCurrentIndex(position)
    show_fields()
    if slide_box.count() == 0:
        slide_box.addItem(str(msg("There is no other slide yet")), None)

    result = {}

    def accept():
        kind = kind_box.currentData()
        if kind == "url":
            address = clean_url(url_edit.text())
            if not address:
                error.setText(str(msg("Type a web address, such as example.com")))
                error.show()
                return
            result.update(kind="url", url=address)
        elif kind == "slide":
            number = slide_box.currentData()
            if number is None:
                error.setText(str(msg("There is no other slide yet")))
                error.show()
                return
            result.update(kind="slide", cue=ensure_cue(pages[number]))
        else:
            result.update(kind=kind)
        dialog.accept()

    def clear():
        result.clear()
        result["removed"] = True
        dialog.accept()
    done.clicked.connect(accept)
    cancel.clicked.connect(dialog.reject)
    remove.clicked.connect(clear)
    if not dialog.exec():
        return None
    return {} if result.get("removed") else dict(result)


def open_address(address):
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(address))


class LinkClicks(QObject):
    """Watches slide views for a plain left click and hands it to `follow(view, point)`, which
    returns True when the click hit a link (then the view does nothing else with it)."""

    def __init__(self, follow, parent=None):
        super().__init__(parent)
        self.follow = follow
        self.pressed = None

    def watch(self, widget):
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.pressed = event.position()
        elif kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            start, self.pressed = self.pressed, None
            if start is not None and (event.position() - start).manhattanLength() <= 14:      # a finger trembles
                try:
                    return bool(self.follow(watched, event.position()))
                except RuntimeError:
                    return False
        return False
