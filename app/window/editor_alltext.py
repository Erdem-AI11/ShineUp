"""The editor's side of All text (Ctrl+F): the view that shows every word of the presentation on one page."""


class AllTextMixin:
    def all_text_open(self):
        """The view while it is open, else None."""
        view = self.__dict__.get("all_text_view")
        return view if view is not None and view.active else None

    def open_all_text(self, find=False):
        if self.pages.currentWidget() is not self.create_page or not self.design_pages:
            return
        if not self.all_text_open():
            self.close_slide_master()
            self.slide_canvas.stop_entry_reveal()
            self.slide_canvas.finish_table_edit()
            self.slide_canvas.finish_inline_edit()
            self.capture_design_page()
            if "all_text_view" not in self.__dict__:
                from app.widgets.all_text import AllTextView
                self.all_text_view = AllTextView(self)
        self.all_text_view.open(find)
