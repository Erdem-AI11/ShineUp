"""The presentation's own layouts: choosing which one is open on the master, putting one on a slide, making one of a slide.
What a layout is and how it reaches the slides: app/slide_master.py."""
import uuid

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QMessageBox

from app.core import msg
from app.slide_master import MASTER_KEY, SLOT, find_layout, keep_master_first, layouts_of, stored_items, use_layout


def new_layout(editor, name=None, **content):
    """An empty layout (or one with `content`) at the end of the presentation's."""
    master = keep_master_first(editor.design_pages)
    if master is None:
        master = editor.design_pages[0][MASTER_KEY] = {"items": [], "background": None, "background_image": ""}
    there = {layout["name"] for layout in layouts_of(master)}
    number = len(there) + 1
    while name is None or name in there:
        name, number = str(msg("Layout {0}", number)), number + 1
    layout = {"id": uuid.uuid4().hex, "name": name, "items": [], "background": None, "background_image": "", **content}
    master.setdefault("layouts", []).append(layout)
    return layout


def layout_of_slide(editor, row):
    """This slide as a layout: its texts become fields to fill in, everything else stands fixed. The slide takes it at once."""
    editor.slide_canvas.finish_inline_edit()
    editor.capture_design_page()
    page = editor.design_pages[row]
    items = []
    texts = [item for item in page["items"] if item.get("type", "text") == "text" and not item.get("from_master")
             and not item.get("countdown") and str(item.get("text", "")).strip()]
    title = max(texts, key=lambda item: item.get("font", 0), default=None)
    fixed = ("shape", "image", "line", "drawing", "text")
    waiting = [item for item in page["items"] if item.get("unwritten")]       # still to be written in: it stays on this slide
    for item in page["items"]:
        if item.get("from_master") or item.get("hidden") or item.get("type", "text") not in fixed or item.get("model") or item.get("camera") \
                or any(item is one for one in waiting):
            continue
        entry = {key: value for key, value in item.items() if key not in ("uid", "morph_id", "anims", "link", "master_ref", "layout_slot", "slot")}
        if any(item is text for text in texts):
            entry[SLOT] = "title" if item is title else "text"
            entry["text"] = str(msg("Title" if item is title else "Text"))
            entry.pop("runs", None)
        items.append(entry)
    stored = stored_items(items)
    kept = [item for item in page["items"] if item.get("from_master") or item.get("hidden") or item.get("type", "text") not in fixed
            or item.get("model") or item.get("camera") or any(item is text for text in texts + waiting)]
    layout = new_layout(editor, items=stored, background=QColor(page["background"]).name(), background_image=page.get("background_image", ""))
    page["items"] = kept                                 # the fixed ones come back from the layout
    page["undo"], page["redo"] = [], []
    show_layout(editor, row, layout["id"])
    return layout


def put_layout(editor, row, layout_id):
    """The slide takes this layout (None: none of them)."""
    editor.slide_canvas.finish_inline_edit()
    editor.capture_design_page()
    show_layout(editor, row, layout_id)


def show_layout(editor, row, layout_id):
    use_layout(editor.design_pages, row, layout_id)
    if row == editor.design_index:
        editor.show_design_page(row)
    editor.rebuild_slide_strip()
    editor.save_recovery_copy()


def insert_from_layout(editor, layout_id):
    """A new slide after the open one, made of this layout."""
    before = len(editor.design_pages)
    editor.insert_design_page()
    if len(editor.design_pages) > before:
        page = editor.design_pages[editor.design_index]
        page["items"] = [item for item in page["items"] if item.get("from_master")]
        editor.show_design_page(editor.design_index)
        put_layout(editor, editor.design_index, layout_id)


def remove_layout(editor, layout_id):
    """Takes a layout away. Slides keep their own words; asked first when some use it."""
    master = keep_master_first(editor.design_pages)
    layout = find_layout(master, layout_id)
    if layout is None:
        return False
    users = [page for page in editor.design_pages if page.get("master_layout") == layout_id]
    if users and QMessageBox.question(editor, str(msg("Slide master")), str(msg(
            "“{0}” is used on {1} slides. Its fixed objects go from them; what is written stays. Remove it?", layout["name"], len(users)))
            ) != QMessageBox.StandardButton.Yes:
        return False
    master["layouts"] = [one for one in layouts_of(master) if one is not layout]
    for page in users:
        page.pop("master_layout", None)
    return True


def rename_layout(editor, layout_id):
    from app.widgets.name_dialog import ask_name
    layout = find_layout(keep_master_first(editor.design_pages), layout_id)
    name = layout and ask_name(editor, layout["name"], "Rename", "Layout name")
    if name:
        layout["name"] = name[:40]


def fill_slide_menu(editor, menu, row):
    """In a slide's own menu: its layout, and making one of it."""
    master = keep_master_first(editor.design_pages)
    chosen = editor.design_pages[row].get("master_layout")
    chosen = chosen if find_layout(master, chosen) else None

    def item(caption, call, on=None):
        action = menu.addAction(caption.replace("&", "&&"))
        if on is not None:
            action.setCheckable(True)
            action.setChecked(on)
        action.triggered.connect(lambda _on=False: call())
    if layouts_of(master):
        item(str(msg("No layout")), lambda: put_layout(editor, row, None), chosen is None)
        for layout in layouts_of(master):
            item(layout["name"], lambda key=layout["id"]: put_layout(editor, row, key), chosen == layout["id"])
        menu.addSeparator()
    item(str(msg("Save as layout")), lambda: layout_of_slide(editor, row))


def open_picker(editor, button):
    """On the master's strip: which part is open, a new layout, and the open one's name and end."""
    from app.core import presentation_menu
    master = keep_master_first(editor.design_pages)
    menu = presentation_menu(button)
    menu.aboutToHide.connect(menu.deleteLater)
    now = editor.master_layout_open

    def item(caption, call, on=None):
        action = menu.addAction(caption.replace("&", "&&"))
        if on is not None:
            action.setCheckable(True)
            action.setChecked(on)
        action.triggered.connect(lambda _on=False: call())
        return action

    def fresh():
        editor.capture_slide_master()
        editor.show_master_part(new_layout(editor)["id"])

    def rename():
        rename_layout(editor, now)
        editor.refresh_master_bar()

    def remove():
        editor.capture_slide_master()
        if remove_layout(editor, now):
            editor.show_master_part(None)
    item(str(msg("All slides")), lambda: editor.switch_master_part(None), now is None)
    for layout in layouts_of(master):
        item(layout["name"], lambda key=layout["id"]: editor.switch_master_part(key), now == layout["id"])
    menu.addSeparator()
    item(str(msg("New layout")), fresh)
    if now is not None:
        item(str(msg("Rename")), rename)
        item(str(msg("Remove")), remove)
    menu.exec(button.mapToGlobal(QPoint(0, button.height() + 4)))


def add_slot(editor, kind):
    """A field on the open layout which every slide made of it fills in itself."""
    c = editor.slide_canvas
    c.finish_inline_edit()
    w, h = c.slide_w, c.slide_h
    c.push_history()
    if kind == "title":
        item = c.text_item(str(msg("Title")), int(w * .06), int(h * .08), int(w * .88), int(h * .16), 44, "left")
        item["bold"] = True
    else:
        there = sum(one.get(SLOT) == "text" for one in c.items)
        item = c.text_item(str(msg("Text")), int(w * .06) + 24 * (there % 6), int(h * .3) + 24 * (there % 6), int(w * .42), int(h * .5), 24, "left")
    item[SLOT] = kind
    c.items.append(item)
    c.set_selection([len(c.items) - 1])
    c.previewChanged.emit()
    editor.refresh_layer_list()


