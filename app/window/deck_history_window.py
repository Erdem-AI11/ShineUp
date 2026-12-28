"""The window with a presentation's earlier versions: look at them, bring one back, or open it as a presentation of its own."""
from copy import deepcopy
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox, QVBoxLayout

from app import deck_history
from app.core import msg
from app.widgets.tool_parts import SlideStage, SlideTiles


def clock_text(stamp):
    """Today 14:05, Yesterday 9:30, 24.12.2026 16:10"""
    then, now = datetime.fromtimestamp(stamp), datetime.now()
    clock, days = then.strftime("%H:%M"), (now.date() - then.date()).days
    return str(msg("Today {0}", clock) if days == 0 else msg("Yesterday {0}", clock) if days == 1 else then.strftime("%d.%m.%Y %H:%M"))


def pages_of(editor, version):
    """(slides as the editor holds them, the presentation's music)."""
    kept, folder = deck_history.load(version), editor.active_project_path
    pages = []
    for page in kept["design_pages"]:
        editor.load_motion_paths(page, folder)
        pages.append(editor.unpack_page(page))
    return pages, kept["presentation_playlist"]


def open_history(editor):
    dialog, layout = editor.tool_dialog("Version history")
    folder = editor.active_project_path
    found = deck_history.versions(folder) if folder else []
    if not found:
        editor.empty_note(layout, "Each time you save, a version is kept here.")
        dialog.exec()
        return
    names = QListWidget()
    names.setFixedWidth(200)
    names.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    for version in found:
        QListWidgetItem(f"{clock_text(version.at)}\n{msg('{0} slides', version.count)}", names)
    stage = SlideStage(editor.render_design_page, 640)
    tiles = SlideTiles(editor.render_design_page, width=120)
    tiles.setFixedWidth(640)
    right = QVBoxLayout()
    right.setSpacing(12)
    right.addWidget(stage)
    right.addWidget(tiles)
    both = QHBoxLayout()
    both.setSpacing(16)
    both.addWidget(names)
    both.addLayout(right)
    layout.addLayout(both)
    read = {}
    answer = []

    def shown():
        return read.get(names.currentRow())

    def show(row):
        if row not in read:
            read.clear()                         # one at a time: a long presentation is large
            try:
                read[row] = pages_of(editor, found[row])
            except (ValueError, KeyError, TypeError):
                read[row] = None
        for button in (copy, restore):
            button.setEnabled(read[row] is not None)
        if read[row] is None:
            tiles.set_slides([])
            stage.set_page(None)
            return
        pages = read[row][0]
        tiles.set_slides([(page, number + 1) for number, page in enumerate(pages)])
        tiles.choose(0)
        stage.set_page(pages[0])

    def finish(kind):
        answer.append(kind)
        dialog.accept()
    copy = editor.tool_button("Open as a copy", False, lambda: finish("copy"))
    restore = editor.tool_button("Restore version", True, lambda: finish("restore"))
    tiles.picked.connect(lambda number: stage.set_page(tiles.tiles[number].page))
    buttons = QHBoxLayout()
    buttons.addStretch()
    buttons.addWidget(copy)
    buttons.addWidget(restore)
    layout.addLayout(buttons)
    names.currentRowChanged.connect(show)
    names.setCurrentRow(0)
    dialog.names, dialog.finish = names, finish
    if not dialog.exec() or not answer or shown() is None:
        return
    pages, playlist = shown()
    if answer[0] == "copy":
        open_copy(editor, pages, playlist, found[names.currentRow()])
    else:
        bring_back(editor, pages, playlist)


def open_copy(editor, pages, playlist, version):
    from PySide6.QtGui import QColor
    name = editor._project_manifest(editor.active_project_path).get("name") or editor.active_project_path.name
    first = pages[0]
    for page in pages:
        page.update(undo=[], redo=[], selection=-1)
    state = dict(design_pages=pages, canvas_items=[dict(item) for item in first["items"]], canvas_background=QColor(first["background"]),
                 canvas_background_image=first.get("background_image", ""), slides=[], project_playlist=deepcopy(playlist))
    key = editor.create_scratch_tab(state, title=f"{name} · {clock_text(version.at)}")
    editor._named_drafts.add(key)
    editor.saved_signatures[key] = None
    return key


def bring_back(editor, pages, playlist):
    """The open presentation takes these slides. What it is now is saved first, so it is a version of its own as well."""
    if editor.together.get(str(editor._active_workspace_tab_data)) is not None:
        QMessageBox.information(editor, str(msg("Version history")), str(msg("Stop editing together first.")))
        return False
    if editor._tab_differs() and not editor.save_design_project():
        return False
    for page in pages:
        page.update(undo=[], redo=[], selection=-1)
    editor.design_pages = pages
    editor.project_playlist = deepcopy(playlist)
    editor.design_index = min(editor.design_index, len(pages) - 1)
    editor.slide_canvas.undo_stack, editor.slide_canvas.redo_stack = [], []
    editor.show_design_page(editor.design_index)
    editor.rebuild_slide_strip()
    editor.save_recovery_copy()
    return True
