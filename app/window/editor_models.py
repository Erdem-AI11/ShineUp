"""3D models in the editor: putting one on the slide and its settings in the panel."""
import hashlib
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox

from app.core import MEDIA_DIR, msg

WHY = {"card": "This computer has no graphics card that can draw 3D models.",
       "memory": "This computer does not have enough memory for 3D models.",
       "slow": "This computer is too slow for 3D models."}
PROBLEMS = {"large": "This 3D model is too large.",
            "heavy": "This 3D model is too detailed for this computer.",
            "packed": "This 3D model is compressed in a way Shine Up cannot open. Save it as a plain GLB file.",
            "empty": "There is nothing to show in this 3D model.",
            "damaged": "This 3D model could not be opened."}


class EditorModelsMixin:
    def build_model_panel(self, make_row):
        from app.widgets.model_panel import ModelPanel
        self.model_panel = ModelPanel(make_row(self.make_button(msg("View"), "secondary", lambda: None), "model"))
        self.model_panel.changed.connect(self.change_model)
        self.model_panel.hide()
        return self.model_panel

    def refresh_model_panel(self, item):
        shown = bool(item and item.get("model")) and not self.slide_canvas.selection_group
        self.model_panel.setVisible(shown)
        if shown:
            self.model_panel.show_item(item)

    def refresh_camera_panel(self, item):
        if self.camera_panel is not None:
            shown = bool(item and item.get("camera")) and not self.slide_canvas.selection_group
            self.camera_panel.setVisible(shown)
            if shown:
                self.camera_panel.show_item(item)

    def models_allowed(self):
        """Says why when this computer cannot draw models."""
        from app.models import models
        power = models().power()
        if not power:
            QMessageBox.information(self, msg("3D model"), str(msg(WHY[power.reason])))
        return bool(power)

    def model_count(self):
        """The 3D models in the whole presentation; one on the slide master counts once."""
        pages = self.design_pages
        slides = [self.slide_canvas.items] + [page.get("items", []) for n, page in enumerate(pages) if n != self.design_index]
        master = next((page["deck_master"] for page in pages if page.get("deck_master")), {})
        return (sum(bool(item.get("model")) and not item.get("from_master") for items in slides for item in items)
                + sum(bool(item.get("model")) for one in (master, *master.get("layouts", ())) for item in one.get("items", [])))

    def room_for_models(self, items):
        """May these come into the presentation too? Without Pro it holds only so many 3D models."""
        from app import pro
        if any(item.get("camera") for item in items) and not pro.allowed():
            pro.offer()
            return False
        adding = sum(bool(item.get("model")) and not item.get("from_master") for item in items)
        if not adding or pro.unlimited() or self.model_count() + adding <= pro.MODELS:
            return True
        box = QMessageBox(QMessageBox.Icon.Information, str(msg("3D model")),
                          str(msg("A presentation can have up to {0} 3D models. With Shine Up Pro there is no limit.", pro.MODELS)),
                          QMessageBox.StandardButton.Cancel, self)
        more = box.addButton("Shine Up Pro", QMessageBox.ButtonRole.AcceptRole)
        box.exec()
        if box.clickedButton() is more:
            pro.offer()
        box.deleteLater()
        return False

    def choose_model(self):
        if not self.models_allowed() or not self.room_for_models([{"model": True}]):
            return
        from PySide6.QtCore import QStandardPaths
        from app.models import SUFFIXES
        start = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) or str(Path.home())
        kinds = " ".join("*" + one for one in sorted(SUFFIXES))
        filename, _ = QFileDialog.getOpenFileName(self, str(msg("3D model")), start, f"{msg('3D model')} ({kinds})")
        if filename:
            self.add_model(filename)

    @staticmethod
    def fetch_model(path):
        """Off the interface's thread: the model and the one file that holds all of it."""
        from app.model_file import pack, read
        model = read(path)
        if path.suffix.lower() in (".glb", ".stl"):
            return model, str(path)
        data = pack(model)
        folder = MEDIA_DIR.parent / "models"
        folder.mkdir(parents=True, exist_ok=True)
        whole = folder / (hashlib.sha256(data).hexdigest() + ".glb")
        if not whole.is_file():
            part = whole.with_suffix(".part")
            part.write_bytes(data)
            part.replace(whole)
        return model, str(whole)

    def read_model(self, path):
        """Reads the file while the loading card shows. The file to keep, or None when it cannot be drawn."""
        from app.import_dialogs import run_with_progress
        from app.model_file import ModelError
        from app.models import models
        try:
            found = run_with_progress(self, Path(path), lambda: self.fetch_model(Path(path)))
            if found is None:
                return None
            model, path = found
            if model.triangles > models().power().triangles:
                raise ModelError("heavy")
            models().take(path, model)
            return path
        except ModelError as error:
            words = PROBLEMS[error.kind]
        except Exception:
            words = PROBLEMS["damaged"]
        QMessageBox.warning(self, str(msg("3D model")), str(msg(words)))
        return None

    def add_model(self, path, centre=None):
        """Puts a 3D model on the slide; centre: where it was dropped."""
        from app.models import new_item
        name = Path(path).stem
        path = self.read_model(path) if self.models_allowed() and self.room_for_models([{"model": True}]) else None
        if not path:
            return False
        canvas = self.slide_canvas
        item = new_item(path, name, canvas.slide_w, canvas.slide_h)
        if centre:
            item["x"] = max(0, min(canvas.slide_w - item["w"], round(centre[0] - item["w"] / 2)))
            item["y"] = max(0, min(canvas.slide_h - item["h"], round(centre[1] - item["h"] / 2)))
        canvas.push_history()
        canvas.items.append(item)
        canvas.set_selection([len(canvas.items) - 1])
        canvas.guides = []
        self.queue_thumbnail()
        self.refresh_layer_list()
        return True

    def change_model(self, values):
        from app.models import change
        canvas = self.slide_canvas
        item = canvas.items[canvas.selected] if 0 <= canvas.selected < len(canvas.items) else None
        if item is None or not item.get("model") or item.get("locked"):
            return
        # A slider pulled along is one step to undo, not a hundred.
        if set(values) != {"zoom"} or self._model_zoomed is not item:
            canvas.push_history()
        self._model_zoomed = item if set(values) == {"zoom"} else None
        change(item, **values)
        canvas.update()
        self.queue_thumbnail()

    _model_zoomed = None
