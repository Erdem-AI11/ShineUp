"""PowerPoint / Google Slides / PDF / MP4 / PNG export and the editor header actions."""
import re
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QImage, QPainter
from PySide6.QtWidgets import QFileDialog, QMessageBox

from app.widgets.choice_box import ChoiceBox, NumberBox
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
        saved = renderer.items, renderer.background, renderer.background_image, renderer.background_style
        try:
            renderer.items, renderer.background, renderer.background_image = [item], QColor(0, 0, 0, 0), ""
            renderer.background_style = None
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            painter.scale(scale, scale)
            painter.translate(-rect.x(), -rect.y())
            renderer.draw_scene(painter, False)
            painter.end()
        finally:
            renderer.items, renderer.background, renderer.background_image, renderer.background_style = saved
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
            from app.window.zoom_link import refresh_all
            refresh_all(self)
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

    def pdf_canvas(self):
        """A canvas of its own for drawing into a PDF: the editor's page renderer keeps drawing thumbnails meanwhile."""
        from app import font_fallback
        from app.widgets.canvas import SlideCanvas

        class PdfCanvas(SlideCanvas):
            def text_layout(self, item):
                """Letters drawn apart (see font_fallback), unless that would move a line break."""
                def breaks(layout):
                    return [layout.lineAt(i).textStart() for i in range(layout.lineCount())]
                apart = super().text_layout(item)
                font_fallback.separate_letters = False
                try:
                    usual = super().text_layout(item)
                finally:
                    font_fallback.separate_letters = True
                return apart if breaks(apart) == breaks(usual) else usual

        renderer = PdfCanvas()
        renderer.setParent(self)
        renderer.hide()
        renderer.image_cache = self.slide_canvas.image_cache
        renderer.blends_as_picture = True
        return renderer

    @staticmethod
    def paint_pdf_slide(painter, renderer, page, place):
        """The slide at `place`; text and shapes stay vector."""
        renderer.set_slide_size(page)
        renderer.items = page["items"]
        renderer.background = page["background"]
        renderer.background_image = page.get("background_image", "")
        renderer.background_style = page.get("background_style")
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipRect(place)
        painter.translate(place.topLeft())
        painter.scale(place.width() / renderer.slide_w, place.height() / renderer.slide_h)
        renderer.draw_scene(painter, False, still=True)
        painter.restore()

    def write_pdf(self, path, pages, title=""):
        """One PDF page per slide, exactly the slide's shape. Text and shapes stay vector."""
        from PySide6.QtCore import QMarginsF, QRectF, QSizeF
        from PySide6.QtGui import QPageSize, QPdfWriter
        from app.slide_size import slide_size
        from app import font_fallback
        renderer = self.pdf_canvas()
        writer = QPdfWriter(str(path))
        writer.setCreator("Shine Up")
        writer.setTitle(title)
        writer.setResolution(288)       # photos and glass at 3840 pixels a slide; text and shapes have no pixels
        writer.setPageMargins(QMarginsF(0, 0, 0, 0))
        painter = QPainter()
        font_fallback.separate_letters = True
        try:
            for number, page in enumerate(pages):
                # A slide unit is a point: 960 x 540 is PowerPoint's own 13.33 x 7.5 inches.
                writer.setPageSize(QPageSize(QSizeF(*slide_size(page)), QPageSize.Unit.Point, "",
                                             QPageSize.SizeMatchPolicy.ExactMatch))
                if number == 0:
                    if not painter.begin(writer):
                        raise OSError(str(path))
                elif not writer.newPage():
                    raise OSError(str(path))
                self.paint_pdf_slide(painter, renderer, page, QRectF(0, 0, writer.width(), writer.height()))
            if not painter.end():
                raise OSError(str(path))
        finally:
            font_fallback.separate_letters = False
            if painter.isActive():
                painter.end()
            renderer.deleteLater()

    def export_pdf(self):
        """The whole presentation as a PDF, for sending and printing."""
        import os
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        self.slide_canvas.finish_inline_edit()
        from app.window.zoom_link import refresh_all
        refresh_all(self)
        pages = [page for page in self.capture_design_page() if not page.get("skipped")]
        if not pages:
            QMessageBox.information(self, msg("Export to PDF"), msg("All slides are skipped."))
            return
        title = self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()) or "Shine Up"
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(". ") or "Shine Up"
        name, _ = QFileDialog.getSaveFileName(self, msg("Export to PDF"), str(Path.home() / "Documents" / f"{safe}.pdf"),
                                              "PDF (*.pdf)")
        if not name:
            return
        path = Path(name) if name.lower().endswith(".pdf") else Path(name + ".pdf")
        temporary = path.with_name(path.name + ".part")
        self.show_menu_loading("Exporting presentation")
        try:
            self.write_pdf(temporary, pages, title)
            os.replace(temporary, path)
        except Exception as error:
            self.hide_menu_loading()
            try:
                temporary.unlink()
            except OSError:
                pass
            QMessageBox.warning(self, msg("Save error"), str(error))
            return
        self.hide_menu_loading()
        box = QMessageBox(QMessageBox.Icon.Information, msg("Export to PDF"), msg("Presentation exported."),
                          QMessageBox.StandardButton.Ok, self)
        box.setInformativeText(str(path))
        reveal = box.addButton(msg("Show in folder"), QMessageBox.ButtonRole.ActionRole)
        view = box.addButton(msg("Open"), QMessageBox.ButtonRole.ActionRole)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked is reveal:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        elif clicked is view:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def export_video(self):
        """The presentation as an MP4 video: each slide for its own time or the chosen seconds,
        with its transition, entrance effects and music, as the show plays them."""
        import shine_video
        from PySide6.QtCore import QEventLoop, QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QProgressDialog
        from app.entrances import entry_plan
        from app.widgets.canvas import SlideCanvas
        self.close_slide_master()
        dialog, layout = self.tool_dialog("Export video")      # also keeps the slide being edited
        pages = list(self.design_pages)
        if not any(not page.get("skipped") for page in pages):
            dialog.deleteLater()
            QMessageBox.information(self, msg("Export video"), msg("All slides are skipped."))
            return
        quality = ChoiceBox()
        for key, caption in (("2160", "4K (2160p)"), ("1080", "Full HD (1080p)"), ("720", "HD (720p)")):
            quality.addItem(str(msg(caption)), key)
        quality.setCurrentIndex(max(0, quality.findData(str(self.settings.get("video_quality", "1080")))))
        layout.addWidget(QLabel(str(msg("Quality"))))
        layout.addWidget(quality)
        row = QHBoxLayout()
        row.addWidget(QLabel(str(msg("Seconds per slide"))), 1)
        seconds = NumberBox()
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
        self.put_options(video_quality=quality.currentData(), video_seconds=seconds.value(), video_motion=motion.isChecked(),
                         **({"video_music": music.isChecked()} if has_music else {}))

        path = self.ask_video_name(self)
        if path is None:
            return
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

        draw, renderer = self.video_canvas()

        def render(page, entry):
            return draw(page, entry_plan(page["items"], True)[0] if entry is not None else {}, entry, size)
        error = self.write_video(path, shine_video.frames(slides, render, motion.isChecked()), total, size, sound, progress)
        renderer.deleteLater()
        if error and error != "cancelled" and quality.currentData() == "2160":
            error = str(msg("This computer may not manage 4K. Try Full HD.")) + "\n\n" + error
        self.video_written(self, path, error)

    def video_canvas(self):
        """(draw(page, plan, ms, size), the canvas it draws on). A canvas of its own: the editor's page renderer keeps
        drawing thumbnails meanwhile. With ms None the slide is complete."""
        from app.widgets.canvas import SlideCanvas
        renderer = SlideCanvas()
        renderer.setParent(self)
        renderer.hide()
        renderer.image_cache = self.slide_canvas.image_cache

        def draw(page, plan, ms, size):
            renderer.set_slide_size(page)
            renderer.items = page["items"]
            renderer.background = page["background"]
            renderer.background_image = page.get("background_image", "")
            renderer.background_style = page.get("background_style")
            renderer.entry_plan, renderer.entry_clock = plan, ms
            try:
                return self.create_slide_image(size[0], size[1], renderer)
            finally:
                renderer.entry_clock = None
        return draw, renderer

    def write_video(self, path, frames, total, size, sound, progress):
        """Writes the video while `progress` shows how far it is. Returns "" when it is done, or what went wrong."""
        import shine_video
        from PySide6.QtCore import QEventLoop
        outcome = []
        loop = QEventLoop()
        writer = shine_video.VideoWriter(path, frames, total, size, sound, parent=self)
        writer.progress.connect(lambda done, _total: progress.setValue(min(done, progress.maximum())))
        progress.canceled.connect(writer.cancel)
        writer.finished.connect(lambda error: (outcome.append(error), loop.quit()))
        writer.start()
        if not outcome:
            loop.exec()
        progress.deleteLater()
        writer.deleteLater()
        return outcome[0] if outcome else "stopped"

    def video_written(self, parent, path, error):
        """Says that the video is there, or why not."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        if error:
            try:
                path.unlink()
            except OSError:
                pass
            if error != "cancelled":
                QMessageBox.warning(parent, msg("Export video"), str(msg("The video could not be made.")) + "\n\n" + error)
            return
        box = QMessageBox(QMessageBox.Icon.Information, msg("Export video"), msg("Video exported."),
                          QMessageBox.StandardButton.Ok, parent)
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

    def record_narration(self):
        """Slides with a voice (Shine Up Pro)."""
        from app import pro
        if pro.allowed():
            pro.part("narration_video").record(self)
        else:
            pro.offer()

    def ask_video_name(self, parent):
        title = self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()) or "Shine Up"
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(". ") or "Shine Up"
        videos = Path.home() / "Videos"
        name, _ = QFileDialog.getSaveFileName(parent, msg("Export video"), str((videos if videos.is_dir() else Path.home()) / f"{safe}.mp4"),
                                              "MP4 (*.mp4)")
        return (Path(name) if name.lower().endswith(".mp4") else Path(name + ".mp4")) if name else None

    def style_header_actions(self, light=None):
        """Theme the editor's Save and Export buttons to match each other."""
        if light is None:
            light = getattr(self, "_theme_is_light", False)
        ink = "#2b2e34" if light else "#e4e6eb"
        chip, chip_hover, chip_down = (("#f3f4f5", "#e1e4e8", "#d5d8dd") if light
                                       else ("#26282e", "#30323a", "#393b44"))
        self.project_save_button.setStyleSheet(f"""
            QPushButton {{background:{chip};color:{ink};border:0;border-radius:6px;padding:0 11px;
                          min-height:0;font:600 12px "Segoe UI";}}
            QPushButton:hover {{background:{chip_hover};}}
            QPushButton:pressed {{background:{chip_down};}}
        """)
        self.export_button.setStyleSheet(self.project_save_button.styleSheet())
        for button in (self.project_save_button, self.export_button):
            button.setProperty("_sparkleAppliedStyleSheet", button.styleSheet())
            button.setProperty("_sparkleBaseStyleSheet", button.styleSheet())
        if not self.save_feedback_timer.isActive():
            self.project_save_button.setIcon(studio_action_icon("save", ink))
        self.export_button.setIcon(studio_action_icon("export", ink))
        if hasattr(self, "style_effects_drawer"):
            self.style_effects_drawer()
        from app.window.editor_chrome import style_editor_chrome
        style_editor_chrome(self)

    def show_export_menu(self, anchor=None):
        menu = presentation_menu(self)
        menu_caption(menu, "addAction", msg("Print")).triggered.connect(self.open_print)
        menu.addSeparator()
        menu_caption(menu, "addAction", msg("Export as Shine Up file")).triggered.connect(lambda: self.export_shineup())
        menu_caption(menu, "addAction", msg("Export to PowerPoint")).triggered.connect(lambda: self.export_presentation(False))
        menu_caption(menu, "addAction", msg("Export to Google Slides")).triggered.connect(lambda: self.export_presentation(True))
        menu_caption(menu, "addAction", msg("Export to PDF")).triggered.connect(self.export_pdf)
        menu_caption(menu, "addAction", msg("Export video (MP4)")).triggered.connect(self.export_video)
        menu_caption(menu, "addAction", msg("This slide as image (PNG)")).triggered.connect(self.export_slide)
        menu.addSeparator()
        menu_caption(menu, "addAction", msg("Import PowerPoint, Google Slides or PDF")).triggered.connect(self.import_presentation)
        anchor = anchor or self.export_button
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()) if anchor.isVisible() else QCursor.pos())
        menu.deleteLater()
