"""The update notice as a workspace tab: when a newer Shine Up is out, a tab opens with the
version and the changelog laid out in the middle of the page, plus Update now / Later."""
from PySide6.QtWidgets import QApplication

from app.core import UPDATE_TAB, msg
from updater import UpdatePage


class UpdateTabMixin:
    update_page = None
    update_tag = None

    def update_tab_title(self):
        return msg("Update {0}", (self.update_tag or "").lstrip("v"))

    def update_tab_index(self):
        tabs = self.workspace_tabs
        return next((i for i in range(tabs.count()) if tabs.tabData(i) == UPDATE_TAB), -1)

    def show_update_tab(self, tag, notes, on_accept):
        """Open (or refresh) the update tab and bring it to the front."""
        self.discard_update_page()
        page = UpdatePage(self, lambda key: str(msg(key)), tag, notes)
        page.accepted.connect(on_accept)
        page.later.connect(self.close_update_tab)
        self.update_page, self.update_tag = page, tag
        self.pages.addWidget(page)
        tabs = self.workspace_tabs
        self._save_active_project_tab_state()
        blocked = tabs.blockSignals(True)
        try:
            index = self.update_tab_index()
            if index < 0:
                index = tabs.addTab(self.update_tab_title())
                tabs.setTabData(index, UPDATE_TAB)
            else:
                tabs.setTabText(index, self.update_tab_title())
            icon = QApplication.windowIcon()
            if not icon.isNull():
                tabs.setTabIcon(index, icon)
            tabs.setCurrentIndex(index)
            self._active_workspace_tab_data = UPDATE_TAB
        finally:
            tabs.blockSignals(blocked)
        self._tab_switching = True
        try:
            self.pages.setCurrentWidget(page)
        finally:
            self._tab_switching = False
        return page

    def discard_update_page(self):
        page, self.update_page = self.update_page, None
        if page is not None:
            self.pages.removeWidget(page)
            page.deleteLater()

    def close_update_tab(self):
        index = self.update_tab_index()
        if index >= 0:
            # Removing the tab moves the bar to a neighbour, which shows that tab's page.
            self.workspace_tabs.removeTab(index)
        self.discard_update_page()
        if self.workspace_tabs.currentIndex() < 0 or self.pages.currentWidget() is None:
            self.open_workspace_home()
