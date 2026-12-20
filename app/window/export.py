"""PowerPoint / Google Slides / MP4 / PNG export and the editor header actions."""
import re
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QImage, QPainter
from PySide6.QtWidgets import QFileDialog, QMessageBox

from app.core import menu_caption, msg, presentation_menu
from app.graphics import studio_action_icon


class ExportMixin:
    def export_slide(self):
        self.slide_canvas.finish_inline_edit()
        name, _ = QFileDialog.getSaveFileName(self, msg("Export"), str(Path.home() / "slide.png"),
                                                msg("{0} (*.png)", msg("PNG image")))
        if name:
            from PySide6.QtCore import QSaveFile, QIODevice
            path = Path(name)
            output = QSaveFile(str(path if path.suffix.lower() == ".png" else path.with_suffix(".png")))
            if (not output.open(QIODevice.OpenModeFlag.WriteOnly)
                    or not self.create_slide_image(1920, 1920).save(output, "PNG")
                    or not output.commit()):
                QMessageBox.warning(self, msg("Save error"), output.errorString())

    def export_item_png(self, item, scale=2.0):
        """Draw one slide item alone on a transparent image for PowerPoint."""
        pad = float(item.get("thickness", 3)) + float(item.get("outline_width", 0) or 0) + 4
        if item.get("type") == "text":
            pad = max(pad, 8)
        rect = QRectF(item["x"], item["y"], item["w"], item["h"])
        if item.get("type") == "shape":
            from app.graphics import effect_reach, vector_path
            rect = vector_path(item).boundingRect()
            pad += effect_reach(item)
        else:
            from app.graphics import item_turn
            turn = item_turn(item)
            if turn is not None:
                rect = turn.mapRect(rect)   # a turned object takes more room
        rect = rect.adjusted(-pad, -pad, pad, pad).intersected(QRectF(0, 0, self.slide_canvas.slide_w, self.slide_canvas.slide_h))
        if rect.isEmpty():
            return None, 0, 0, 0, 0
        image = QImage(max(1, round(rect.width() * scale)), max(1, round(rect.height() * scale)),
                       QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        renderer = self.page_renderer
        saved = renderer.items, renderer.background, renderer.background_image
        try:
            renderer.items, renderer.background, renderer.background_image = [item], QColor(0, 0, 0, 0), ""
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            painter.scale(scale, scale)
            painter.translate(-rect.x(), -rect.y())
            renderer.draw_scene(painter, False)
            painter.end()
        finally:
            renderer.items, renderer.background, renderer.background_image = saved
        from PySide6.QtCore import QBuffer, QIODevice
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        return bytes(buffer.data()), rect.x(), rect.y(), rect.width(), rect.height()

    def export_shape_caption(self, item):
        caption, _layout = self.page_renderer.shape_caption(item)
        return caption["font"], caption["color"]

    def export_presentation(self, google=False):
        import os
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        self.slide_canvas.finish_inline_edit()
        title = self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()) or "Shine Up"
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(". ") or "Shine Up"
        caption = msg("Export to Google Slides") if google else msg("Export to PowerPoint")
        name, _ = QFileDialog.getSaveFileName(self, caption, str(Path.home() / "Documents" / f"{safe}.pptx"),
                                              "PowerPoint (*.pptx)")
        if not name:
            return
        path = Path(name) if name.lower().endswith(".pptx") else Path(name + ".pptx")
        self.show_menu_loading("Exporting presentation")
        try:
            from shine_export import write_presentation
            pages = self.capture_design_page()
            temporary = path.with_name(path.name + ".part")
            write_presentation(temporary, pages, self.export_item_png, self.export_shape_caption)
            os.replace(temporary, path)
        except Exception as error:
            self.hide_menu_loading()
            QMessageBox.warning(self, msg("Save error"), str(error))
            return
        self.hide_menu_loading()
        box = QMessageBox(QMessageBox.Icon.Information, caption, msg("Presentation exported."), QMessageBox.StandardButton.Ok, self)
        box.setInformativeText(str(path))
        reveal = box.addButton(msg("Show in folder"), QMessageBox.ButtonRole.ActionRole)
        google_button = None
        if google:
            box.setInformativeText(str(path) + "\n\n" + str(msg(
                "In Google Slides, choose File > Import slides, or upload the file to Google Drive and open it with Google Slides.")))
            google_button = box.addButton(msg("Open Google Slides"), QMessageBox.ButtonRole.ActionRole)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked is reveal:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        elif google_button is not None and clicked is google_button:
            QDesktopServices.openUrl(QUrl("https://docs.google.com/presentation/"))

    def export_video(self):
        """The presentation as an MP4 video: each slide for its own time or the chosen seconds,
        with its transition, entrance effects and music, as the show plays them."""
        import shine_video
        from PySide6.QtCore import QEventLoop, QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QProgressDialog, QSpinBox
        from app.widgets.canvas import SlideCanvas
        self.close_slide_master()
        dialog, layout = self.tool_dialog("Export video")      # also keeps the slide being edited
        pages = list(self.design_pages)
        if not any(not page.get("skipped") for page in pages):
            dialog.deleteLater()
            QMessageBox.information(self, msg("Export video"), msg("All slides are skipped."))
            return
        quality = QComboBox()
        for key, caption in (("1080", "Full HD (1080p)"), ("720", "HD (720p)")):
            quality.addItem(str(msg(caption)), key)
        quality.setCurrentIndex(max(0, quality.findData(str(self.settings.get("video_quality", "1080")))))
        layout.addWidget(QLabel(str(msg("Quality"))))
        layout.addWidget(quality)
        row = QHBoxLayout()
        row.addWidget(QLabel(str(msg("Seconds per slide"))), 1)
        seconds = QSpinBox()
        seconds.setRange(1, 600)
        seconds.setValue(int(self.settings.get("video_seconds", 5) or 5))
        row.addWidget(seconds)
        layout.addLayout(row)
        note = QLabel(str(msg("Slides with their own time in Slide settings keep it.")))
        note.setWordWrap(True)
        note.setStyleSheet("color:#8d9199;")
        layout.addWidget(note)
        motion = QCheckBox(str(msg("Transitions and animations")))
        motion.setChecked(bool(self.settings.get("video_motion", True)))
        layout.addWidget(motion)
        playlist = self.live_playlist_tracks() or []
        has_music = bool(playlist) or any((page.get("slide_audio") or {}).get("path") for page in pages)
        music = QCheckBox(str(msg("Music")))
        music.setChecked(has_music and bool(self.settings.get("video_music", True)))
        music.setEnabled(has_music)
        if not has_music:
            music.setToolTip(str(msg("This presentation has no music.")))
        layout.addWidget(music)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.make_button(msg("Cancel"), "secondary", dialog.reject))
        buttons.addWidget(self.make_button(msg("Export"), "primary", dialog.accept))
        layout.addLayout(buttons)
        if not dialog.exec():
            return
        self.settings.update(video_quality=quality.currentData(), video_seconds=seconds.value(),
                             video_motion=motion.isChecked(), video_music=has_music and music.isChecked())
        self.save_settings()

        title = self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()) or "Shine Up"
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(". ") or "Shine Up"
        name, _ = QFileDialog.getSaveFileName(self, msg("Export video"), str(Path.home() / "Videos" / f"{safe}.mp4")
                                              if (Path.home() / "Videos").is_dir() else str(Path.home() / f"{safe}.mp4"),
                                              "MP4 (*.mp4)")
        if not name:
            return
        path = Path(name) if name.lower().endswith(".mp4") else Path(name + ".mp4")
        slides = shine_video.plan(pages, seconds.value(), motion.isChecked())
        _counts, total = shine_video.timeline(slides)
        size = shine_video.video_size(slides[0][0], quality.currentData())

        progress = QProgressDialog(str(msg("Preparing music")) if music.isChecked() else str(msg("Exporting video")),
                                   str(msg("Cancel")), 0, total, self)
        progress.setWindowTitle(str(msg("Export video")))
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setValue(0)
        progress.show()
        sound = None
        if music.isChecked():
            sound = shine_video.soundtrack(slides, playlist, self.active_project_path,
                                           cancelled=progress.wasCanceled)
            if progress.wasCanceled():
                progress.deleteLater()
                return
        progress.setLabelText(str(msg("Exporting video")))

        # A canvas of its own: the editor's page renderer keeps drawing thumbnails meanwhile.
        renderer = SlideCanvas()
        renderer.setParent(self)
        renderer.hide()
        renderer.image_cache = self.slide_canvas.image_cache

        def render(page, entry):
            renderer.set_slide_size(page)
            renderer.items = page["items"]
            renderer.background = page["background"]
            renderer.background_image = page.get("background_image", "")
            renderer.entry_progress = entry
            try:
                return self.create_slide_image(size[0], size[1], renderer)
            finally:
                renderer.entry_progress = None

        outcome = []
        loop = QEventLoop()
        writer = shine_video.VideoWriter(path, shine_video.frames(slides, render, motion.isChecked()),
                                         total, size, sound, parent=self)
        writer.progress.connect(lambda done, _total: progress.setValue(min(done, progress.maximum())))
        progress.canceled.connect(writer.cancel)
        writer.finished.connect(lambda error: (outcome.append(error), loop.quit()))
        writer.start()
        if not outcome:
            loop.exec()
        progress.deleteLater()
        writer.deleteLater()
        renderer.deleteLater()
        error = outcome[0] if outcome else "stopped"
        if error:
            try:
                path.unlink()
            except OSError:
                pass
            if error != "cancelled":
                QMessageBox.warning(self, msg("Export video"), str(msg("The video could not be made.")) + "\n\n" + error)
            return
        box = QMessageBox(QMessageBox.Icon.Information, msg("Export video"), msg("Video exported."),
                          QMessageBox.StandardButton.Ok, self)
        box.setInformativeText(str(path))
        reveal = box.addButton(msg("Show in folder"), QMessageBox.ButtonRole.ActionRole)
        play = box.addButton(msg("Play"), QMessageBox.ButtonRole.ActionRole)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked is reveal:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        elif clicked is play:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def style_header_actions(self, light=None):
        """Theme the editor's Save and Export buttons to match the window chrome."""
        if light is None:
            light = getattr(self, "_theme_is_light", False)
        ink = "#2b2e34" if light else "#e4e6eb"
        chip, chip_hover, chip_down = (("#eceef1", "#e1e4e8", "#d5d8dd") if light
                                       else ("#26282e", "#30323a", "#393b44"))
        self.project_save_button.setStyleSheet(f"""
            QPushButton {{background:{chip};color:{ink};border:0;border-radius:6px;padding:0 11px;
                          min-height:0;font:600 12px "Segoe UI";}}
            QPushButton:hover {{background:{chip_hover};}}
            QPushButton:pressed {{background:{chip_down};}}
        """)
        # "Start presentation" carries the accent; Export sits beside it as a plain button like Save.
        self.export_button.setStyleSheet(self.project_save_button.styleSheet())
        # Title bar: "Create slide" is an outlined button, "Start presentation" the accented one.
        edge, edge_hover = ("#d3d6db", "#b9bdc4") if light else ("#3d4047", "#5b5f67")
        self.chrome_create.setStyleSheet(f"""
            QPushButton {{background:transparent;color:{ink};border:1px solid {edge};border-radius:8px;
                          padding:0 13px 0 10px;min-height:0;font:600 13px "Segoe UI";}}
            QPushButton:hover {{background:{chip};border-color:{edge_hover};}}
            QPushButton:pressed {{background:{chip_hover};}}
        """)
        self.chrome_present.setStyleSheet("""
            QPushButton {background:rgb(100,76,136);color:#f4f1f8;border:0;border-radius:6px;padding:0 12px 0 10px;
                         min-height:0;font:600 12px "Segoe UI";}
            QPushButton:hover {background:rgb(113,85,151);}
            QPushButton:pressed {background:rgb(86,65,117);}
        """)
        for button in (self.project_save_button, self.export_button, self.chrome_create, self.chrome_present):
            button.setProperty("_sparkleAppliedStyleSheet", button.styleSheet())
            button.setProperty("_sparkleBaseStyleSheet", button.styleSheet())
        if not self.save_feedback_timer.isActive():
            self.project_save_button.setIcon(studio_action_icon("save", ink))
        self.export_button.setIcon(studio_action_icon("export", ink))
        if hasattr(self, "style_effects_drawer"):
            self.style_effects_drawer()

    def show_export_menu(self, anchor=None):
        menu = presentation_menu(self)
        menu_caption(menu, "addAction", msg("Export to PowerPoint")).triggered.connect(lambda: self.export_presentation(False))
        menu_caption(menu, "addAction", msg("Export to Google Slides")).triggered.connect(lambda: self.export_presentation(True))
        menu_caption(menu, "addAction", msg("Video (MP4)")).triggered.connect(self.export_video)
        menu_caption(menu, "addAction", msg("This slide as image (PNG)")).triggered.connect(self.export_slide)
        menu.addSeparator()
        menu_caption(menu, "addAction", msg("Import PowerPoint, Google Slides or PDF")).triggered.connect(self.import_presentation)
        anchor = anchor or self.export_button
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()) if anchor.isVisible() else QCursor.pos())
        menu.deleteLater()
