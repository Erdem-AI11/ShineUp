"""The small window that asks a new presentation's name the first time it is saved."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from app.core import msg


def _colours(light):
    from app.identity import look
    trial = look(light)
    if trial:
        return trial["paper"], trial["ink"], trial["muted"], trial["rule"], trial["sheet"], trial["accent"]
    if light:
        return "#ffffff", "#202124", "#5f6368", "#dadce0", "#f6f7f8", "#ea3d14"
    return "#141517", "#eceef0", "#979ca4", "#33363b", "#1d1f22", "#ff5a2e"


def ask_presentation_name(parent, suggested):
    """The name typed for the presentation, or None when the window was closed without saving."""
    return ask_name(parent, suggested, "Save project", "Presentation name")


def ask_name(parent, suggested, heading, caption):
    light = bool(getattr(parent.window(), "_theme_is_light", False))
    paper, ink, muted, rule, sheet, accent = _colours(light)
    dialog = QDialog(parent)
    dialog.setObjectName("nameDialog")
    dialog.setWindowTitle(str(msg(heading)))
    dialog.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
    dialog.setMinimumWidth(420)
    dialog.setStyleSheet(f"""
        QDialog#nameDialog {{background:{paper};}}
        QLabel {{background:transparent;color:{ink};}}
        QLabel#nameTitle {{font-family:Georgia,"Times New Roman",serif;font-size:24px;font-weight:400;}}
        QLabel#nameLabel {{color:{muted};font:600 9pt "Segoe UI";}}
        QLineEdit {{background:{paper};color:{ink};border:1px solid {rule};border-radius:3px;padding:8px 10px;
                    font:10.5pt "Segoe UI";selection-background-color:{accent};selection-color:#ffffff;}}
        QLineEdit:focus {{border-color:{accent};}}
        QPushButton {{background:{paper};color:{ink};border:1px solid {rule};border-radius:3px;
                      padding:0 18px;font:600 10pt "Segoe UI";min-width:72px;min-height:34px;max-height:34px;}}
        QPushButton:hover {{background:{sheet};}}
        QPushButton#nameSave {{background:{accent};color:#ffffff;border-color:{accent};}}
        QPushButton#nameSave:hover {{background:{QColor(accent).darker(108).name()};}}
        QPushButton#nameSave:disabled {{background:{rule};border-color:{rule};color:{muted};}}
    """)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(26, 22, 26, 22)
    layout.setSpacing(0)
    title = QLabel(str(msg(heading)))
    title.setObjectName("nameTitle")
    layout.addWidget(title)
    layout.addSpacing(18)
    label = QLabel(str(msg(caption)).upper())
    label.setObjectName("nameLabel")
    layout.addWidget(label)
    layout.addSpacing(6)
    field = QLineEdit(str(suggested))
    field.setMaxLength(80)
    field.selectAll()
    layout.addWidget(field)
    layout.addSpacing(22)
    row = QHBoxLayout()
    row.setSpacing(10)
    row.addStretch()
    cancel = QPushButton(str(msg("Cancel")))
    cancel.setCursor(Qt.CursorShape.PointingHandCursor)
    cancel.setAutoDefault(False)
    cancel.clicked.connect(dialog.reject)
    save = QPushButton(str(msg("Save")))
    save.setObjectName("nameSave")
    save.setCursor(Qt.CursorShape.PointingHandCursor)
    save.setDefault(True)
    save.clicked.connect(dialog.accept)
    field.textChanged.connect(lambda text: save.setEnabled(bool(text.strip())))
    row.addWidget(cancel)
    row.addWidget(save)
    layout.addLayout(row)
    field.setFocus()
    dialog.name_field = field
    if not dialog.exec():
        return None
    name = " ".join(field.text().split())
    return name or None
