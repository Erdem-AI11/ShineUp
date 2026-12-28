"""A page of HTML on a slide (app/web_slides.py): changing its code, and running it in the show."""
from PySide6.QtCore import QRectF

from app import web_slides
from app.core import msg, set_caption


class EditorWebMixin:
    def build_web_panel(self, make_row):
        self.web_code_button = make_row(self.make_button(msg("Edit code"), "secondary", self.edit_web), "code")
        self.web_code_button.hide()
        return self.web_code_button

    def chosen_web(self):
        canvas = self.slide_canvas
        if canvas.selection_group or canvas.draw_tool or not 0 <= canvas.selected < len(canvas.items):
            return None
        item = canvas.items[canvas.selected]
        return item if item.get("web") else None

    def refresh_web_panel(self):
        item = self.chosen_web()
        self.web_code_button.setVisible(item is not None)
        if item is not None:
            set_caption(self.web_code_button, "setText", msg("Change the video…" if "video" in item["web"] else "Edit code"))
        self.web_code_button.setEnabled(bool(item and not item.get("locked")))

    def edit_web(self):
        """Its code, on the page where it was made; Save there puts it back here."""
        item, tabs = self.chosen_web(), self.workspace_tabs
        if item is None or item.get("locked"):
            return
        if "video" in item["web"]:
            self.add_web_video(change=item)
            return
        about = {"tab": tabs.tabData(tabs.currentIndex()), "id": item["web"].get("id")}
        html, size = item["web"].get("html", ""), self.deck_size()
        tabs.setCurrentIndex(0)
        self.open_code_page()
        self.code_page.edit_web(html, size, about)

    def add_web_video(self, link="", change=None):
        """A YouTube video by its address; `change`: the one on the slide that gives its place to it."""
        from app import video_links
        from app.widgets.video_link_window import VideoLinkWindow
        canvas = self.slide_canvas
        canvas.finish_inline_edit()
        canvas.draw_tool = None
        window = VideoLinkWindow(self, link or (video_links.address(change["web"]) if change and video_links.valid(change["web"]) else ""),
                                 at_once=bool(link))
        try:
            if not window.exec():
                return
            sign, start, title, picture = window.answer
        finally:
            window.deleteLater()
        new = video_links.new_item(sign, start, title, picture, (canvas.slide_w, canvas.slide_h))
        if change is not None:
            if not any(item is change for item in canvas.items):
                return
            canvas.push_history()
            change.update(path=new["path"], poster=new["poster"], web={**new["web"], "id": change["web"].get("id") or new["web"]["id"]})
        elif canvas.has_room([new]):
            canvas.push_history()
            canvas.items.append(new)
            canvas.set_selection([len(canvas.items) - 1])
        canvas.selectionChanged.emit(canvas.selected)
        canvas.update()
        self.queue_thumbnail()
        self.refresh_layer_list()

    def save_web(self, about):
        tabs = self.workspace_tabs
        place = next((n for n in range(tabs.count()) if tabs.tabData(n) == about["tab"]), -1)
        if place < 0:
            return
        tabs.setCurrentIndex(place)
        canvas = self.slide_canvas

        def find(items):
            return next((n for n, item in enumerate(items) if item.get("web") and item["web"].get("id") == about["id"]), -1)
        if find(canvas.items) < 0:
            other = next((n for n, page in enumerate(self.design_pages) if n != self.design_index and find(page.get("items", [])) >= 0), -1)
            if other < 0:
                return
            self.show_design_page(other)
        number, new = find(canvas.items), about["item"]
        if number < 0:
            return
        canvas.push_history()
        # Without a new picture the one from before says more than a bare name.
        canvas.items[number].update({key: new[key] for key in ("path", "poster") if about["seen"]}, web={**new["web"], "id": about["id"]})
        canvas.set_selection([number])
        canvas.update()
        self.queue_thumbnail()
        self.refresh_layer_list()

    def show_web_full(self, page):
        self.run_solo_show([page])

    # ----- in Live Control -----------------------------------------------------------------------------------
    live_web = None

    def live_web_enter(self, items, size):
        if self.live_web is None and not any(item.get("web") for item in items):
            return
        projected = self.has_projector and self.live_output_screen() is not None
        host = self.projector.label if projected else self.current_view
        if self.live_web is None or self.live_web.host is not host:
            self.live_web_leave()
            from app.widgets.web_view import WebStage
            self.live_web = WebStage(host, lambda: QRectF(host.rect()) if host.pixmap().isNull() else self.shown_slide_rect(host),
                                     self.live_web_step, self.live_web_done, None, lambda: len(self.slides) > 1)
        self.live_web.enter(items, size)
        self.live_web.hide_page(self.is_black)
        self.refresh_step_buttons()

    def live_web_step(self, way):
        """The page has nothing more to show: on to the next slide."""
        if self.is_black or self.held:
            return
        self.navigate_live(self.selected_index + way)

    def live_web_done(self):
        """Esc in the page: the keys work Live Control again."""
        self.activateWindow()
        self.setFocus()

    def live_web_press(self, way):
        return self.live_web is not None and not self.held and self.live_web.press(way)

    def live_web_leave(self):
        stage, self.live_web = self.live_web, None
        if stage is not None:
            stage.close()
            stage.deleteLater()
