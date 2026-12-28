"""Slide zoom in the editor: choosing the slides, and keeping their pictures as those slides look now."""
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QCheckBox, QHBoxLayout

from app import slide_zoom
from app.core import localized_widget, msg, presentation_menu


def open_link_menu(editor):
    """Under the Link button: a link for the chosen object, or a slide's own picture to fly into."""
    from app.slide_links import LINKABLE, valid_link
    canvas, button = editor.slide_canvas, editor.link_button
    menu = presentation_menu(button)
    menu.aboutToHide.connect(menu.deleteLater)
    item = canvas.items[canvas.selected] if 0 <= canvas.selected < len(canvas.items) else None
    link = menu.addAction(str(msg("Edit link…" if item and valid_link(item.get("link")) else "Add link…")))
    link.setEnabled(bool(item) and not canvas.draw_tool and item.get("type", "text") in LINKABLE)
    link.triggered.connect(lambda _on=False: editor.edit_canvas_link())
    zoom = menu.addAction(str(msg("Slide zoom")))
    zoom.setEnabled(not getattr(editor, "master_editing", False))
    zoom.triggered.connect(lambda _on=False: choose_slides(editor))
    menu.ensurePolished()
    menu.exec(button.mapToGlobal(QPoint(0, -menu.sizeHint().height() - 4)))


def choose_slides(editor):
    dialog, layout = editor.tool_dialog("Slide zoom")
    others = editor.other_slides()
    if not others:
        editor.empty_note(layout, "Add another slide first.")
        dialog.exec()
        return
    from app.widgets.tool_parts import SlideTiles
    tiles = SlideTiles(editor.render_design_page, columns=4, ticks=True)
    tiles.set_slides([(page, n + 1) for n, page in others])
    layout.addWidget(tiles)
    back = localized_widget(QCheckBox, msg("Come back here afterwards"))
    back.setChecked(True)
    row = QHBoxLayout()
    row.addWidget(back, 1)
    add = editor.tool_button("Add", True, dialog.accept)
    add.setEnabled(False)
    tiles.picked.connect(lambda _n: add.setEnabled(bool(tiles.chosen())))
    row.addWidget(add)
    layout.addLayout(row)
    dialog.tiles, dialog.back = tiles, back
    if dialog.exec():
        add_zooms(editor, [others[n][0] for n in tiles.chosen()], back.isChecked())


def add_zooms(editor, numbers, back=True):
    """Pictures of these slides on the open one, as one step that can be undone."""
    canvas, pages = editor.slide_canvas, editor.design_pages
    if not numbers:
        return
    from app.slide_size import slide_size
    w, h = slide_size(pages[numbers[0]])
    boxes = slide_zoom.places(len(numbers), (canvas.slide_w, canvas.slide_h), w / h, canvas.items)
    canvas.finish_inline_edit()
    canvas.draw_tool = None
    canvas.push_history()
    first = len(canvas.items)
    canvas.items.extend(slide_zoom.make(pages[n], box, editor.render_design_page, back) for n, box in zip(numbers, boxes))
    canvas.set_selection(list(range(first, len(canvas.items))))
    canvas.update()
    canvas.selectionChanged.emit(canvas.selected)
    canvas.previewChanged.emit()
    editor.refresh_layer_list()
    editor.capture_design_page()


def refresh_all(editor):
    """Before the presentation is shown, saved or exported: every zoom as its slide looks now."""
    pages = editor.design_pages
    if getattr(editor, "master_editing", False) or not any(item.get("slide_zoom") for page in pages for item in page.get("items", [])):
        return
    editor.slide_canvas.finish_inline_edit()
    editor.capture_design_page()
    for number, page in enumerate(pages):
        items = editor.slide_canvas.items if number == editor.design_index else page["items"]
        if slide_zoom.refresh(items, pages, editor.render_design_page) and number == editor.design_index:
            editor.slide_canvas.update()
            editor.capture_design_page()
