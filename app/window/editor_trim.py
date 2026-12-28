"""The chosen video's panel, and trimming a video on the slide: from its panel, the right-click menu or a double click."""
from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QVBoxLayout, QWidget

from app import trim
from app.core import msg


class EditorTrimMixin:
    def trim_canvas_video(self, index=None):
        from app.widgets.trim_window import ask
        canvas = self.slide_canvas
        index = canvas.selected if index is None else index
        if not 0 <= index < len(canvas.items):
            return
        item = canvas.items[index]
        if not trim.is_video(item) or canvas.layer_locked(index) or item.get("locked"):
            return
        if not Path(item["path"]).is_file():
            QMessageBox.warning(self, msg("Trim video"), msg("The video file is missing."))
            return
        # The slide's videos are quiet while the window is open.
        resting = [clip for clip in canvas.motion.clips.values() if clip.player and clip.playing()]
        for clip in resting:
            clip.player.pause()
        took, kept = ask(self, item)
        before = trim.part(item)
        if took and any(one is item for one in canvas.items) and kept != (list(before) if before else None):
            canvas.trim_video(item, kept)
        for clip in resting:
            if clip in canvas.motion.clips.values():
                clip.player.play()

    def build_video_panel(self, make_row):
        """Everything about the chosen video in one place: playing, when it starts, and trimming."""
        self.video_panel = QWidget()
        self.video_panel.setObjectName("contextField")
        lines = QVBoxLayout(self.video_panel)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(6)
        self.trim_button = make_row(self.make_button(msg("Trim video"), "secondary", lambda: self.trim_canvas_video()), "trim")
        lines.addWidget(self.trim_button)
        self.video_panel.hide()
        return self.video_panel

    def refresh_video_panel(self, item):
        self.video_panel.setVisible(item is not None and trim.is_video(item) and not self.slide_canvas.draw_tool
                                    and not self.slide_canvas.selection_group)
        self.trim_button.setEnabled(bool(item and not item.get("locked")))
