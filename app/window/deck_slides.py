"""Slides from another presentation: they come in as they look there, after the slide that is open."""
import uuid
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QMessageBox

from app import core, deck_file, vault
from app.widgets.choice_box import ChoiceBox
from app.core import msg
from app.slide_size import put_size, refit_items, slide_size

# What belongs to the presentation a slide was in, not to the slide.
LEFT = ("cue_id", "master_id", "follows", "master_layout", "reference", "versions", "deck_master", "deck_show", "bin", "bin_marks", "uid")


def fit_in(pages, there, size):
    """Slides of another presentation, ready to stand among the slides `there`."""
    from app.slide_master import MASTER_KEY
    own_look = any(page.get(MASTER_KEY) for page in there)       # they keep their own ground and logo, not ours
    from app.contest import fresh_poll_ids
    cues = {page["cue_id"]: uuid.uuid4().hex for page in pages if page.get("cue_id")}
    taken = [item.get("poll_id") for page in there for item in page.get("items", [])]
    made = []
    for source in pages:
        page = deepcopy({key: value for key, value in source.items() if key not in LEFT})
        if source.get("cue_id"):
            page["cue_id"] = cues[source["cue_id"]]
        page.update(undo=[], redo=[], selection=-1)
        if own_look:
            page["no_master"] = True
        for item in page["items"]:
            for key in ("master_ref", "layout_slot", "uid"):
                item.pop(key, None)
            if item.pop("from_master", None):
                item.pop("locked", None)
            link = item.get("link")
            if isinstance(link, dict) and link.get("kind") == "slide":
                if link.get("cue") in cues:
                    item["link"] = {**link, "cue": cues[link["cue"]]}
                else:                                    # that slide stayed behind
                    item.pop("link")
                    item.pop("slide_zoom", None)
        taken = fresh_poll_ids(page["items"], taken)
        old, new = slide_size(page), slide_size({"size": size})
        if old != new:
            refit_items(page["items"], old, new)
            put_size(page, size)
        made.append(page)
    return made


class DeckSlidesMixin:
    def other_presentations(self):
        """(name, folder), the last edited first; not the one that is open."""
        here, found = getattr(self, "active_project_path", None), []
        for folder in self.projects_dir.iterdir():
            path = folder / "project.json"
            if folder.name.startswith(".") or not path.is_file() or here and folder.resolve() == Path(here).resolve():
                continue
            manifest = self._project_manifest(folder)
            edited = manifest.get("edited_at")
            found.append((edited if isinstance(edited, (int, float)) else path.stat().st_mtime, str(manifest.get("name") or folder.name), folder))
        return [(name, folder) for _at, name, folder in sorted(found, key=lambda one: -one[0])]

    def take_slides(self):
        from app.widgets.tool_parts import SlideTiles
        if getattr(self, "master_editing", False):
            return
        decks = self.other_presentations()
        if not decks:
            QMessageBox.information(self, msg("Slides from another presentation"), msg("There is no other presentation yet."))
            return
        dialog, layout = self.tool_dialog("Slides from another presentation")
        names = ChoiceBox()
        names.setAccessibleName(str(msg("Presentation name")))
        names.setMaxVisibleItems(12)
        for name, _folder in decks:
            names.addItem(name)
        layout.addWidget(names)
        tiles = SlideTiles(self.render_design_page, columns=4, ticks=True)
        layout.addWidget(tiles)
        held = {"at": -1, "pages": []}

        def refresh():
            chosen = len(tiles.chosen())
            add.setEnabled(bool(chosen))
            every.setEnabled(bool(tiles.tiles))

        def show(number):
            if number < 0 or number == held["at"]:
                return
            folder = decks[number][1]
            pages = self.project_slides(folder) if self.unlock_presentation(folder) and self.presentation_whole(folder) else None
            if pages is None:                                 # no password, or it cannot be read: back to the one before
                names.blockSignals(True)
                names.setCurrentIndex(held["at"])
                names.blockSignals(False)
                return
            held.update(at=number, pages=pages)
            tiles.set_slides([(page, n + 1) for n, page in enumerate(pages)])
            refresh()

        def all_of_them():
            on = len(tiles.chosen()) < len(tiles.tiles)
            for tile in tiles.tiles:
                tile.setChecked(on)
            refresh()

        foot = QHBoxLayout()
        foot.addStretch()
        every = self.tool_button("Select all", False, all_of_them)
        add = self.tool_button("Add", True, dialog.accept)
        foot.addWidget(every)
        foot.addWidget(add)
        layout.addLayout(foot)
        tiles.picked.connect(lambda _n: refresh())
        names.setCurrentIndex(-1)
        names.currentIndexChanged.connect(show)
        first = next((n for n, (_name, folder) in enumerate(decks) if not vault.needs_password(folder)), -1)
        tiles.set_slides([])
        refresh()
        names.setCurrentIndex(first)
        self.slides_window = dialog, names, tiles, add, every
        if dialog.exec() and tiles.chosen():
            self.insert_slides([held["pages"][n] for n in tiles.chosen()], decks[held["at"]][1])
        self.slides_window = None

    def project_slides(self, folder):
        """All slides of a saved presentation, skipped ones too, as they look there."""
        pages = []
        for data in self._project_manifest(folder).get("design_pages") or []:
            try:
                page = deepcopy(data)
                self.load_motion_paths(page, folder)
                pages.append(self.unpack_page(page))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        return pages or self.project_show_pages(folder)

    def insert_slides(self, pages, folder):
        """After the slide that is open."""
        from app.limits import room_for_slides
        if not room_for_slides(self, len(self.design_pages), len(pages)):
            return
        if not self.room_for_models([item for page in pages for item in page["items"]]):
            return
        self.slide_canvas.finish_inline_edit()
        self.capture_design_page()
        if vault.is_protected(folder):
            # Its pictures are locked again when it is not in use; what is taken out of it needs its own.
            store = core.MEDIA_DIR.parent / "taken"

            def own(path, _holder):
                kept = deck_file.take_in(store, path) if Path(folder) in Path(path).parents else None
                return str(store / kept) if kept else path
            try:
                pages = deck_file.repath(pages, own)
            except OSError as error:
                QMessageBox.warning(self, msg("Slides from another presentation"), str(error))
                return
        made = fit_in(pages, self.design_pages, self.deck_size())
        icons, row = self.capture_strip_icons(), self.design_index + 1
        self.design_pages[row:row] = made
        self.show_design_page(row)
        if icons:
            icons[row:row] = [None] * len(made)
        self.rebuild_slide_strip(icons)
        self.show_new_slide()
        self.save_recovery_copy()
