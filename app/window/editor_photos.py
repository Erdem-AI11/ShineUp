"""Photos from the internet in the editor: the Media button's menu, the search beside the slide, and the chosen photo."""
from PySide6.QtCore import Qt

from app.core import msg, presentation_menu, set_caption


class EditorPhotosMixin:
    def media_menu(self, button):
        menu = presentation_menu(button)
        for caption, call in (("From this computer…", self.add_canvas_image), ("Search on the internet", self.open_photo_drawer),
                              ("YouTube video…", self.add_web_video)):
            entry = menu.addAction(str(msg(caption)))
            set_caption(entry, "setText", msg(caption))
            entry.triggered.connect(lambda _=False, fn=call: fn())
        return menu

    def build_photo_drawer(self):
        from app.widgets.photo_picker import PhotoPicker
        drawer, _body = self._look_drawer("Photos", self.close_look_drawers)
        self.photo_drawer = drawer
        # The photos scroll by themselves: they take the place of the drawer's own scroll area.
        outer = drawer.layout()
        scroll = outer.itemAt(outer.count() - 1).widget()
        outer.removeWidget(scroll)
        scroll.deleteLater()
        self.photo_picker = PhotoPicker()
        self.photo_picker.fetched.connect(self.use_photo)
        self.photo_picker.closeWanted.connect(self.close_look_drawers)
        outer.addWidget(self.photo_picker, 1)

    def open_photo_drawer(self):
        if getattr(self, "photo_drawer", None) is None:
            self.build_photo_drawer()
        self.slide_canvas.finish_inline_edit()
        self._open_look_drawer(self.photo_drawer)
        self.photo_picker.restyle()
        self.photo_picker.search()
        self.photo_picker.field.setFocus(Qt.FocusReason.OtherFocusReason)
        self.photo_picker.field.selectAll()

    def drop_photo(self, number, position):
        if getattr(self, "photo_picker", None) is not None:
            self.photo_picker.take_dropped(number, self.slide_canvas.scene_position(position))

    def use_photo(self, _number, path, place):
        """The photo is here. It goes to the slide that is open now, unless the editor was left meanwhile."""
        canvas = self.slide_canvas
        if self.pages.currentWidget() is not self.create_page:
            return
        canvas.finish_inline_edit()
        canvas.draw_tool = None
        if not canvas.add_image(path):
            return
        if place is not None:
            item = canvas.items[canvas.selected]
            item["x"], item["y"] = round(place[0] - item["w"] / 2), round(place[1] - item["h"] / 2)
            canvas.update()
            canvas.selectionChanged.emit(canvas.selected)
        self.refresh_layer_list()
