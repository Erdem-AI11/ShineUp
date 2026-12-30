"""The presentation's name in the editor's inspector: the same name as on its tab."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QLineEdit

from app.core import msg


class PresentationNameField(QLineEdit):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.setObjectName("presentationName")
        self.setMaxLength(80)
        self.setAccessibleName(str(msg("Presentation name")))
        self.editingFinished.connect(self.keep)
        window.workspace_tabs.currentChanged.connect(lambda _index: self.refresh())
        window.workspace_tabs.textChanged.connect(lambda _index: self.refresh())
        self.refresh()

    def current_index(self):
        return self.window_.workspace_tabs.currentIndex()

    def paintEvent(self, event):
        light = bool(getattr(self.window_, "_theme_is_light", False))
        if getattr(self, "styled_for", None) != light:
            self.styled_for = light
            from app import design
            t = design.tokens(self)
            rule = t.get("rule", "#dfe2e6" if light else "#33363b")
            self.setStyleSheet(f"QLineEdit#presentationName {{background:transparent;color:{t['ink']};border:1px solid {rule};"
                               f"border-radius:3px;padding:8px 9px;margin:0 8px;font-size:14px;}}"
                               f"QLineEdit#presentationName:focus {{border-color:{t['accent']};}}")
            # It is dressed: or the whole window would be dressed anew at the next page change (see apply_theme_to_new).
            self.setProperty("_sparkleSettledSheet", self.styleSheet())
        super().paintEvent(event)

    def refresh(self):
        """Shows the name of the tab in front (unless it is being typed in)."""
        if self.hasFocus():
            return
        index = self.current_index()
        self.setText(self.window_.workspace_tabs.tabText(index) if index >= 0 else "")
        self.setCursorPosition(0)

    def keep(self):
        if getattr(self, "keeping", False):
            return                       # clearFocus() below finishes the editing a second time
        self.keeping = True
        try:
            name = " ".join(self.text().split())
            index = self.current_index()
            if name and index >= 0:
                self.window_.apply_tab_name(index, name)
            self.clearFocus()
        finally:
            self.keeping = False
        self.refresh()

    def focusInEvent(self, event):
        self.refresh_from_tab = self.window_.workspace_tabs.tabText(self.current_index())
        super().focusInEvent(event)

    def event(self, event):
        # Esc is the window's shortcut too (it leaves the editor's tools); while typing here it is ours.
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.setText(getattr(self, "refresh_from_tab", self.text()))
            self.clearFocus()            # finishes the editing with the old name, which changes nothing
            return
        super().keyPressEvent(event)
