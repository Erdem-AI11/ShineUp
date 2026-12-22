"""The update notice as a workspace tab: when a newer Shine Up is out, a tab opens with the
version and the changelog laid out in the middle of the page, plus Update now / Later."""
from PySide6.QtWidgets import QApplication

from app.core import UPDATE_TAB, msg
from updater import UpdatePage


class UpdateTabMixin:
    update_page = None
    update_tag = None
    update_kind = "update"          # the tab holds the update notice, or "notes": what's new in this version

    def update_tab_title(self):
        if self.update_kind == "notes":
            return msg("What's new")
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
        self.update_page, self.update_tag, self.update_kind = page, tag, "update"
        return self.place_update_page(page)

    def show_whats_new_tab(self, front=True):
        """What changed in this version (and before it), in the same kind of tab. `front`: brought
        forward; otherwise it waits beside the presentation that is open."""
        from app.widgets.whats_new import WhatsNewPage
        self.discard_update_page()
        before = self.workspace_tabs.currentIndex()
        page = WhatsNewPage(str(self.settings.get("language", "tr")), self)
        self.update_page, self.update_tag, self.update_kind = page, None, "notes"
        self.place_update_page(page)
        if not front and 0 <= before < self.workspace_tabs.count():
            self.workspace_tabs.setCurrentIndex(before)
        return page

    def show_whats_new_once(self):
        """Opens What's new the first time this version starts after an update; a first install, which has
        nothing to compare with, only remembers the version."""
        from updater import VERSION
        seen = self.settings.get("whats_new_seen")
        if seen == VERSION:
            return
        fresh = seen is None and not self.has_projects()
        self.settings["whats_new_seen"] = VERSION
        self.save_settings()
        if not fresh:
            # Opened with a presentation (a file double-clicked), that stays in front.
            self.show_whats_new_tab(front=self.workspace_tabs.currentIndex() <= 0)

    def has_projects(self):
        try:
            return any((folder / "project.json").is_file() for folder in self.projects_dir.iterdir())
        except (OSError, AttributeError, TypeError):
            return False

    def place_update_page(self, page):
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
