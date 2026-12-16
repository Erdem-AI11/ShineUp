"""The window's side of the market: its page, and opening a presentation chosen there."""
import json
import zipfile

from PySide6.QtWidgets import QMessageBox

from app.core import msg, write_text_atomic


class MarketMixin:
    def build_market_page(self):
        from app.widgets.market_page import MarketPage
        page = MarketPage()
        page.use.connect(self.use_market_item)
        page.mine.connect(self.open_projects)
        page.navigation_rail = self.library_rail("Market")
        self.rail_stack.addWidget(page.navigation_rail)
        return page

    def open_market(self):
        self.market_page.open(self.settings.get("language", "tr"))
        self.animate_page_entry(self.market_page)

    def use_market_item(self, item):
        """Put a copy of it among the user's own presentations and open that; the market keeps its own."""
        from app.account import AccountError, unpack_into
        name = self.unique_presentation_name(item.name(self.settings.get("language", "tr")))
        try:
            folder = unpack_into(item.packed(), self.projects_dir, name)
            manifest = self._project_manifest(folder)
            manifest["name"] = name
            write_text_atomic(folder / "project.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        except (OSError, AccountError, zipfile.BadZipFile):
            QMessageBox.warning(self, msg("Market"), msg("This presentation could not be opened."))
            return
        self.open_project(folder)

    def style_market_page(self, light):
        page = getattr(self, "market_page", None)
        if page is not None:
            page.setStyleSheet(page.colour_sheet(light))
