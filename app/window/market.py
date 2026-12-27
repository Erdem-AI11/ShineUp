"""The window's side of the market (its page, and opening a presentation chosen there) and of Shine Up Pro."""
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
        page.nav_name = "Market"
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
        pro = getattr(self, "pro_page", None)
        if pro is not None:
            pro.apply_colors()

    # Shine Up Pro: the bar's item in the market's old place. Whether the account has Pro comes from the
    # server, through pro_status(), the one source every part of the app asks.
    pro_state = None

    def build_pro_page(self):
        from app.widgets.pro_page import ProPage
        page = ProPage()
        page.nav_name = "Shine Up Pro"
        self.mark_pro(False)
        return page

    def pro_status(self):
        from app.widgets.pro_page import pro_state
        return self.pro_state or pro_state(None)

    def open_pro(self):
        self.pro_page.show_state(self.pro_status())
        self.pages.setCurrentWidget(self.pro_page)
        self.refresh_pro_status()

    def refresh_pro_status(self):
        """Asks the server what the signed-in account has; signed out, there is no Pro. Without internet, what the
        server last said counts for some days."""
        from app.account import account, run_async
        from app.widgets.pro_page import pro_state
        me = account()
        if not me.signed_in:
            self.set_pro_state(pro_state(None))
            return
        run_async(self, me.plan, lambda plan: self.set_pro_state(pro_state(plan)),
                  lambda _text: self.set_pro_state(pro_state(me.kept_plan())))

    def mark_pro(self, owned):
        """Until an account has Pro, the bar's item says that it is still to come."""
        for button in self.nav_bar.places:
            if button.label == "Shine Up Pro":
                button.set_note("" if owned else "Coming soon")

    def set_pro_state(self, state):
        self.pro_state = state
        self.mark_pro(state["is_pro"])
        page = getattr(self, "pro_page", None)
        if page is not None:
            page.show_state(state)
