"""Settings page, theme and language application, shortcut preference."""
import json
import re

from PySide6.QtCore import QObject, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.color_pick import get_color
from app.core import (
    APP_DIR,
    LANGUAGE_NAMES,
    LIVE_TAB,
    UPDATE_TAB,
    add_choice,
    localized_widget,
    msg,
    set_caption,
    set_ui_language,
    write_text_atomic,
)
from app.widgets.common import FrostedSidebar, ImageView, InlineTextEdit, ProjectorWindow, ToggleSwitch
from app.widgets.canvas import SlideCanvas


class SettingsMixin:
    def set_confirm_tab_close(self, enabled):
        self.settings["confirm_close_tab"] = bool(enabled)
        # The Edit menu and the settings page both offer this switch; keep them in step.
        for widget in (getattr(self, "confirm_tab_close_action", None), getattr(self, "confirm_tab_close_check", None)):
            if widget is not None and widget.isChecked() != bool(enabled):
                widget.blockSignals(True)
                widget.setChecked(bool(enabled))
                widget.blockSignals(False)
        self.save_settings()

    def on_interface_scale_changed(self, value):
        value = max(50, min(100, int(value)))
        self.settings["ui_scale"] = value
        set_caption(self.menu_scale_value, 'setText', f"{value}%")
        self.refresh_scale_controls(value)
        for slider in (getattr(self, "scale_slider", None), self.menu_scale_slider):
            if slider is not None and slider.value() != value:
                slider.blockSignals(True)
                slider.setValue(value)
                slider.blockSignals(False)
        self.save_settings()
        self.apply_theme()

    def load_settings(self):
        defaults = {
            "reopen_last_project": True, "theme_mode": "system", "language": "tr",
            "ui_scale": 100, "startup_page": "home", "animations_enabled": True,
            "shortcuts_enabled": True, "confirm_before_delete": True, "confirm_close_tab": True,
            "default_slide_color": "#FFFFFF", "auto_full_resolution": True,
        }
        try:
            stored = json.loads(self.settings_file.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                defaults.update(stored)
                defaults.pop("default_slide_background", None)
        except (OSError, ValueError, TypeError):
            pass
        return defaults

    @staticmethod
    def _light_theme_color(value, role, accent_background=False):
        color = QColor(value)
        if not color.isValid():
            return value
        hue, saturation, lightness, _alpha = color.getHslF()
        hue = 0.0 if hue < 0 else hue

        if role == "background":
            if lightness >= 0.84:
                return value
            # Keep clear blue accents, while lifting dark surfaces to light ones.
            if (saturation >= 0.50 and 0.38 <= lightness <= 0.78
                    and 190 <= hue * 360 <= 265):
                return value
            if saturation < 0.10:
                return "#F4F6F9" if lightness < 0.20 else "#E8EDF4"
            color.setHslF(hue, min(saturation * 0.24, 0.18),
                          0.945 if lightness < 0.34 else 0.90)
            return color.name().upper()

        if role == "border":
            if lightness >= 0.55:
                return value
            if saturation < 0.10:
                return "#DCE3EB" if lightness < 0.40 else "#E5EAF0"
            color.setHslF(hue, min(saturation * 0.30, 0.22), 0.82)
            return color.name().upper()

        if accent_background and lightness >= 0.72:
            return value
        if lightness >= 0.72:
            if saturation >= 0.45:
                color.setHslF(hue, min(saturation, 0.78), 0.38)
                return color.name().upper()
            return "#1C293A"
        if lightness >= 0.54:
            if saturation >= 0.38:
                color.setHslF(hue, saturation * 0.62, 0.40)
                return color.name().upper()
            return "#53647A"
        if lightness < 0.20:
            return "#2C3D53"
        return value

    @classmethod
    def _light_theme_stylesheet(cls, stylesheet):
        if not stylesheet:
            return stylesheet

        rule_pattern = re.compile(r"([^{}]+)\{([^{}]*)\}", re.DOTALL)
        color_pattern = re.compile(r"#[0-9A-Fa-f]{6}")

        def convert_rule(match):
            body = match.group(2)
            declarations = [part for part in body.split(";")]
            accent_background = False
            for declaration in declarations:
                prop, separator, value = declaration.partition(":")
                if not separator or prop.strip().lower() not in (
                    "background", "background-color", "selection-background-color"
                ):
                    continue
                for color_value in color_pattern.findall(value):
                    color = QColor(color_value)
                    if not color.isValid():
                        continue
                    hue, saturation, lightness, _alpha = color.getHslF()
                    hue = 0 if hue < 0 else hue
                    if (saturation >= 0.50 and lightness >= 0.38
                            and 190 <= hue * 360 <= 265):
                        accent_background = True

            converted = []
            for declaration in declarations:
                prop, separator, value = declaration.partition(":")
                if not separator:
                    converted.append(declaration)
                    continue
                normalized = prop.strip().lower()
                if normalized in ("background", "background-color",
                                   "selection-background-color"):
                    role = "background"
                elif normalized == "color":
                    role = "text"
                elif normalized.startswith("border") or normalized.startswith("outline"):
                    role = "border"
                else:
                    converted.append(declaration)
                    continue
                value = color_pattern.sub(
                    lambda color_match: cls._light_theme_color(
                        color_match.group(0), role, accent_background
                    ),
                    value,
                )
                converted.append(prop + separator + value)
            return match.group(1) + "{" + ";".join(converted) + "}"

        return rule_pattern.sub(convert_rule, stylesheet)

    @staticmethod
    def borderless_buttons(stylesheet):
        if "Button" not in stylesheet:
            return stylesheet
        def restyle(match):
            selectors,body = match.groups()
            buttons,others = [],[]
            for selector in selectors.split(","):
                (buttons if re.search(r"Q(?:Push|Tool|Abstract)Button",selector) else others).append(selector)
            if not buttons:
                return match.group(0)
            clean = re.sub(r"(?i)(?<![\w-])(?:border(?:-(?:top|right|bottom|left))?(?:-(?:width|style|color))?|outline)\s*:[^;{}]*;?", "", body)
            clean = ";".join(part.strip() for part in clean.split(";") if part.strip())
            result = ",".join(others)+"{"+body+"}" if others else ""
            return result + ",".join(buttons)+"{"+clean+";border:0;outline:0;}"
        return re.sub(r"([^{}]+)\{([^{}]*)\}",restyle,stylesheet)

    def _scaled_stylesheet(self, stylesheet):
        stylesheet = self.borderless_buttons(stylesheet)
        factor = max(50, min(100, int(self.settings.get("ui_scale", 100)))) / 100.0
        return re.sub(r"font-size\s*:\s*(\d+(?:\.\d+)?)(px|pt)", lambda m: f"font-size: {max(7, float(m.group(1))*factor):.1f}{m.group(2)}", stylesheet, flags=re.I)

    def apply_theme(self):
        mode=self.settings.get("theme_mode","system")
        light=mode=="light"
        if mode=="system":
            app=QApplication.instance()
            light=bool(app and app.styleHints().colorScheme()==Qt.ColorScheme.Light)
        self._theme_is_light=light
        studio = getattr(self, "create_page", None)
        # The status line's icons and text are painted in the theme's colours.
        QTimer.singleShot(0, lambda: self.refresh_status_strip() if hasattr(self, "refresh_status_strip") else None)
        for widget in [self,*self.findChildren(QWidget)]:
            widget.setProperty("sparkleLightTheme",light)
            if isinstance(widget,(ImageView,ProjectorWindow,SlideCanvas,InlineTextEdit)): continue
            if widget.objectName() in ("settingsScroll","launchBody","createHubPage","commandPanel","commandScale","updatePage"): continue  # styled by style_*_page / their own colours
            base=widget.property("_sparkleBaseStyleSheet")
            applied=widget.property("_sparkleAppliedStyleSheet")
            current=widget.styleSheet()
            if base is None or current!=applied:
                base=current
                widget.setProperty("_sparkleBaseStyleSheet",base)
            use_light = light
            theme_key = (use_light, self.settings.get("ui_scale", 100))
            if current == applied and getattr(widget, "_applied_theme_key", None) == theme_key:
                continue
            widget._applied_theme_key = theme_key
            themed=self._light_theme_stylesheet(base) if use_light else base
            if widget.objectName() in ("workspaceChrome", "homeRail"):
                themed = base
            themed=self._scaled_stylesheet(themed)
            if current != themed or widget.objectName() in ("workspaceChrome", "homeRail"):
                widget.setStyleSheet(themed)
            elif "sparkleLightTheme" in themed:
                # Same style sheet, but its [sparkleLightTheme] rules must be matched again.
                widget.style().unpolish(widget)
                widget.style().polish(widget)
                widget.update()
            widget.setProperty("_sparkleAppliedStyleSheet",themed)
        if studio is not None:
            ink = "#282c32" if light else "#e2e8f0"
            hover = "#e7e9ec" if light else "#303236"
            self.style_command_panel()
            self.style_studio_actions(light)
            dark = not light
            ink, surface, edge, hover = (("#e2e8f0","#232528","#404348","#313438") if dark else
                                         ("#2a2d31","#faf9fc","#c8c4d2","#e8eaed"))
            for side in studio.findChildren(FrostedSidebar):
                for label in side.findChildren(QLabel):
                    if not self.inspector_body.isAncestorOf(label):
                        label.setStyleSheet(f"color:{ink};background:transparent;")
                for button in side.findChildren(QPushButton)+side.findChildren(QToolButton):
                    if self.inspector_body.isAncestorOf(button) or button.objectName() == "inspectorTab":
                        continue
                    button.setStyleSheet(f"QAbstractButton {{ color:{ink};background:{surface};border:1px solid {edge};border-radius:8px;padding:4px; }} QAbstractButton:hover {{ background:{hover}; }}")
                side.update()
            self.layer_list.setStyleSheet(f"QListWidget {{color:{ink};background:{surface};border:1px solid {edge};border-radius:9px;}} QListWidget::item {{padding:6px;}} QListWidget::item:selected {{background:#705589;color:white;}}")
            control = "#ffffff" if light else "#2a2c30"
            accent = "#696f77" if light else "#8f959d"
            self.property_alignment_button.setIcon(self.make_alignment_icon(self.property_alignment))
            self.property_font.view().setStyleSheet(f"QListView {{background:{surface};color:{ink};selection-background-color:#704e83;selection-color:white;border:1px solid {edge};outline:0;}}")
            self.typography_toolbar.setStyleSheet(f"""
                QFrame#floatingTypographyBar {{background:{surface};border:0;border-radius:18px;}}
                QLabel,QSlider,QLabel#toolbarValuePill {{background:transparent;color:{ink};border:0;}}
                QLabel#sectionTitle {{color:{ink};font-size:11px;font-weight:650;padding:0;}}
                QPushButton,QToolButton,QComboBox,QSpinBox {{color:{ink};background:{control};border:1px solid {edge};border-radius:7px;padding:2px 4px;}}
                QPushButton:hover,QToolButton:hover,QComboBox:hover,QSpinBox:hover {{background:{hover};border-color:{accent};}}
                QPushButton:checked {{background:#704e83;color:white;border-color:#a181b0;}}
                QComboBox::drop-down {{background:{hover};border:0;width:20px;}}
                QComboBox::down-arrow,QSpinBox::up-arrow,QSpinBox::down-arrow {{image:none;border:0;width:0;height:0;}}
                QSlider::groove:horizontal,QSlider::add-page:horizontal {{height:4px;background:{edge};border:0;border-radius:2px;}}
                QSlider::sub-page:horizontal {{background:#81858e;border-radius:2px;}}
                QSlider::handle:horizontal {{width:12px;margin:-4px 0;background:#aeb3ba;border:1px solid #737780;border-radius:6px;}}
            """)
            self.style_editor_workspace(light)
            studio.update()
        if hasattr(self,"live_page"):
            background = "#f5f6f7" if light else "#121214"
            muted = "#60666e" if light else "#b3b7bf"
            live_style = f"""
                QWidget#liveDesk {{background:{background};color:{ink};}}
                QFrame#header,QFrame#controlDeck,QFrame#panel {{background:transparent;border:0;}}
                QFrame#header,QFrame#slideShelf {{border:0;}}
                QFrame#slideShelf {{border-bottom:0;border-top:1px solid {edge};}}
                QLabel {{color:{ink};background:transparent;}}
                QLabel#brandTitle,QLabel#sectionTitle,QLabel#counterLabel {{color:{ink};font-weight:700;}}
                QLabel#mutedText,QLabel#brandSubtitle,QLabel#infoText,QLabel#nextSlideName {{color:{muted};}}
                QLabel#screenStatus,QLabel#systemStatus,QLabel#smallTag {{background:{hover};color:{ink};border:0;border-radius:6px;padding:4px 8px;}}
                QListWidget#liveQueue {{background:{background};border:0;border-radius:8px;padding:3px;outline:0;}}
                QListWidget#liveQueue::item {{color:{ink};background:{surface};border:1px solid {edge};border-radius:7px;padding:5px;}}
                QListWidget#liveQueue::item:hover {{background:{hover};}}
                QListWidget#liveQueue::item:selected {{background:{hover};color:{ink};border-color:{edge};}}
                QFrame#stopwatchCard {{background:{surface};border:0;border-radius:8px;}}
                QFrame#stopwatchCard QLabel {{color:{ink};background:transparent;}}
                QTabWidget::pane {{border:0;background:transparent;}}
                QTabBar::tab {{background:transparent;color:{muted};padding:7px 10px;border:0;border-radius:6px;}}
                QTabBar::tab:selected {{background:{hover};color:{ink};}}
                QLabel#clockDigits {{font:600 20px "Consolas";color:{ink};}}
                QPushButton#clockSummary {{font:500 18px "Consolas";background:transparent;color:{ink};border:0;padding:0;min-height:0;}}
                QPushButton#clockControl {{background:{hover};color:{ink};border:0;border-radius:6px;padding:3px;font-size:12px;font-weight:500;}}
                QPushButton#clockControl:hover {{background:{edge};}}
                QPushButton#clockControl:disabled {{color:{muted};background:{background};}}
                QFrame#stopwatchCard QListWidget {{background:{surface};color:{ink};border:0;border-radius:5px;}}
                QPushButton,QToolButton#playlistLauncher {{background:{surface};color:{ink};border:0;border-radius:7px;padding:5px 12px;font-size:12px;}}
                QToolButton {{background:{surface};color:{ink};border:0;border-radius:7px;padding:5px;font-size:12px;}}
                QToolButton:hover {{background:{hover};}}
                QPushButton:hover {{background:{hover};}}
                QToolButton#playlistLauncher:hover {{background:{hover};}}
                QToolButton#playlistLauncher {{padding:0;font-size:18px;}}
                QPushButton#primary,QPushButton:checked {{background:#685276;color:white;border:0;}}
                QPushButton#danger:checked {{background:#8d3751;color:white;}}
                QPushButton:disabled {{background:{background};color:{muted};border:0;}}
            """
            self.live_page.setStyleSheet(self._scaled_stylesheet(live_style))
        for widget in [self,*self.findChildren(QWidget)]:
            current = widget.styleSheet()
            cleaned = self.borderless_buttons(current)
            if cleaned != current:
                widget.setStyleSheet(cleaned)
                if widget.property("_sparkleAppliedStyleSheet") == current:
                    widget.setProperty("_sparkleAppliedStyleSheet",cleaned)
                base = widget.property("_sparkleBaseStyleSheet")
                if base:
                    widget.setProperty("_sparkleBaseStyleSheet",self.borderless_buttons(base))
        if hasattr(self,"settings_status"):
            set_caption(self.settings_status, 'setText', msg('Settings saved'))
        if hasattr(self, "project_save_button"):
            self.style_header_actions(light)
        self.style_settings_page(light)
        self.style_launch_page(light)
        self.style_create_hub(light)
        if hasattr(self, "style_add_page_button"):
            self.style_add_page_button(light)
        if hasattr(self, "rail_stack"):
            self.refresh_rail_icons()

    def apply_language(self):
        code = self.settings.get("language", "tr")
        if getattr(self, "_display_language", None) == code:
            return
        set_ui_language(code)
        self._display_language = code

        for obj in [self, *self.findChildren(QObject)]:
            for setter, value in getattr(obj, "_ui_captions", {}).items():
                getattr(obj, setter)(value.render())
        for combo in (self.editor_transport.mode,self.theme_selector, self.startup_selector, self.context_controls["dash"][1]):
            for index in range(combo.count()):
                key = combo.itemData(index, Qt.ItemDataRole.UserRole + 1)
                if key:
                    combo.setItemText(index, msg(key))
        for i in range(self.slide_strip.count()):
            self.slide_strip.item(i).setText(f"{msg('Slide')} {i+1}")
        self.refresh_slide_position()
        for index in range(self.workspace_tabs.count()):
            key = self.workspace_tabs.tabData(index)
            if key == LIVE_TAB:
                title = self._project_manifest(self.active_project_path).get("name",self.active_project_path.name) if self.live_window and self.active_project_path else None
                self.workspace_tabs.setTabText(index,f"{msg('Launch Slide')} · {title}" if title else msg("Launch Slide"))
            elif key == "__home__":
                self.workspace_tabs.setTabText(index, msg("Home"))
            elif key == UPDATE_TAB:
                self.workspace_tabs.setTabText(index, self.update_tab_title())
            elif key in self._draft_numbers and key not in self._named_drafts:
                self.workspace_tabs.setTabText(index, msg("Presentation {0}", self._draft_numbers[key]))
        self.refresh_layer_list()
        self.refresh_project_list()
        self.refresh_live_project_list()
        self.refresh_recent_activity()

    def apply_shortcut_preference(self):
        enabled=bool(self.settings.get("shortcuts_enabled",True))
        for shortcut in [*getattr(self,"shortcuts",[]),*getattr(self,"take_shortcuts",[])]: shortcut.setEnabled(enabled)
        on_live = getattr(self,"pages",None) is not None and self.pages.currentWidget() is getattr(self,"live_page",None)
        for shortcut in getattr(self,"live_key_shortcuts",[]): shortcut.setEnabled(enabled and on_live)
        if hasattr(self,"video_shortcuts"):
            self.update_video_shortcuts()

    def open_startup_page(self):
        page=self.settings.get("startup_page","home")
        target={"home":self.home_page,"all_slides":self.projects_page,"live_control":self.live_project_picker_page}.get(page,self.home_page)
        if target is self.live_project_picker_page:
            self.open_live_control()
            return
        self.pages.setCurrentWidget(target)

    def save_settings(self):
        if hasattr(self,"theme_selector"):
            self.settings.update({
                "theme_mode":self.theme_selector.currentData(),
                "language":self.language_selector.currentData(),
                "ui_scale":int(self.scale_slider.value()),
                "startup_page":self.startup_selector.currentData(),
                "reopen_last_project":self.reopen_last_project_check.isChecked(),
                "animations_enabled":self.animations_check.isChecked(),
                "shortcuts_enabled":self.shortcuts_check.isChecked(),
                "confirm_before_delete":self.confirm_delete_check.isChecked(),
                "confirm_close_tab":bool(self.confirm_tab_close_check.isChecked()),
                "auto_full_resolution":bool(self.full_resolution_check.isChecked()),
            })
        self.settings.pop("default_slide_background",None)
        try:
            write_text_atomic(self.settings_file, json.dumps(self.settings,ensure_ascii=False,indent=2),encoding="utf-8")
            if hasattr(self,"settings_status"): set_caption(self.settings_status, 'setText', msg('Settings saved'))
            if hasattr(self,"schedule_settings_push"): self.schedule_settings_push()
        except OSError as error:
            set_caption(self.settings_status, 'setText', msg("{0}: {1}", msg("Could not save settings"), error))

    def on_theme_changed(self,_index):
        self.settings["theme_mode"]=self.theme_selector.currentData()
        self.apply_theme()
        self.save_settings()

    def on_language_changed(self,_index):
        if hasattr(self,"language_selector"): self.settings["language"]=self.language_selector.currentData()
        self.apply_language(); self.save_settings()

    def on_shortcuts_changed(self,enabled):
        self.settings["shortcuts_enabled"]=bool(enabled)
        self.apply_shortcut_preference(); self.save_settings()

    def on_animation_changed(self,_enabled):
        if not self.animations_check.isChecked():
            self.hide_menu_loading()
        self.save_settings()

    def build_settings_page(self):
        page, root = self.library_page("Settings")
        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("settingsViewport")
        body = QWidget()
        body.setObjectName("settingsBody")
        body.setMaximumWidth(780)
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 14, 16)
        column.setSpacing(8)
        scroll.setWidget(body)
        self.settings_scroll = scroll
        root.addWidget(scroll, 1)

        def section(title):
            if column.count():
                column.addSpacing(14)
            heading = localized_widget(QLabel, msg(title))
            heading.setObjectName("settingsSectionTitle")
            column.addWidget(heading)
            card = QFrame()
            card.setObjectName("settingsCard")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(20, 2, 20, 2)
            layout.setSpacing(0)
            column.addWidget(card)
            return layout

        def row(layout, title, hint, control):
            """One setting: name and a short explanation on the left, its control on the right."""
            if layout.count():
                divider = QFrame()
                divider.setObjectName("settingsDivider")
                divider.setFixedHeight(1)
                layout.addWidget(divider)
            line = QWidget()
            line.setObjectName("settingsRow")
            box = QHBoxLayout(line)
            box.setContentsMargins(0, 13, 0, 13)
            box.setSpacing(28)
            text = QVBoxLayout()
            text.setSpacing(3)
            name = localized_widget(QLabel, msg(title))
            name.setObjectName("settingsLabel")
            text.addWidget(name)
            if hint:
                note = localized_widget(QLabel, msg(hint))
                note.setObjectName("settingsHint")
                note.setWordWrap(True)
                text.addWidget(note)
            box.addLayout(text, 1)
            box.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
            if isinstance(control, ToggleSwitch):
                set_caption(control, "setAccessibleName", msg(title))
            layout.addWidget(line)
            return line

        def choice(combo, options, key, default):
            for label, value in options:
                add_choice(combo, label, value)
            combo.setCurrentIndex(max(0, combo.findData(self.settings.get(key, default))))
            combo.setFixedWidth(220)
            combo.setMinimumHeight(34)
            combo.setCursor(Qt.CursorShape.PointingHandCursor)
            return combo

        def switch(key, default=True):
            toggle = ToggleSwitch()
            toggle.setChecked(bool(self.settings.get(key, default)))
            return toggle

        group = section("Appearance")
        self.theme_selector = choice(QComboBox(), [("Dark", "dark"), ("Light", "light"), ("Use device setting", "system")],
                                     "theme_mode", "system")
        row(group, "App theme", "Choose how Shine Up looks.", self.theme_selector)
        self.language_selector = QComboBox()
        for code, name in LANGUAGE_NAMES.items():
            self.language_selector.addItem(name, code)
        self.language_selector.setCurrentIndex(max(0, self.language_selector.findData(self.settings.get("language", "tr"))))
        self.language_selector.setFixedWidth(220)
        self.language_selector.setMinimumHeight(34)
        self.language_selector.setCursor(Qt.CursorShape.PointingHandCursor)
        row(group, "Language", "Used in menus, dialogs and messages.", self.language_selector)

        scale = QWidget()
        scale.setObjectName("settingsInline")
        scale_line = QHBoxLayout(scale)
        scale_line.setContentsMargins(0, 0, 0, 0)
        scale_line.setSpacing(6)
        self.scale_presets = {}
        for value in (75, 90, 100):
            preset = QPushButton(f"{value}%")
            preset.setObjectName("scalePreset")
            preset.setCheckable(True)
            preset.setFixedWidth(50)
            preset.setCursor(Qt.CursorShape.PointingHandCursor)
            preset.clicked.connect(lambda checked=False, v=value: self.scale_slider.setValue(v))
            scale_line.addWidget(preset)
            self.scale_presets[value] = preset
        scale_line.addSpacing(8)
        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(50, 100)
        self.scale_slider.setSingleStep(1)
        self.scale_slider.setPageStep(5)
        self.scale_slider.setFixedWidth(150)
        self.scale_slider.setTracking(False)
        self.scale_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scale_slider.setValue(max(50, min(100, int(self.settings.get("ui_scale", 100)))))
        set_caption(self.scale_slider, "setAccessibleName", msg("Interface size"))
        self.scale_value_label = QLabel()
        self.scale_value_label.setObjectName("settingsValue")
        self.scale_value_label.setFixedWidth(40)
        self.scale_value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        scale_line.addWidget(self.scale_slider)
        scale_line.addWidget(self.scale_value_label)
        row(group, "Interface size", "Make text and controls smaller to fit more on screen.", scale)
        self.refresh_scale_controls(self.scale_slider.value())

        group = section("Startup")
        self.startup_selector = choice(QComboBox(), [("Home", "home"), ("All slides", "all_slides"), ("Launch Slide", "live_control")],
                                       "startup_page", "home")
        row(group, "Startup page", "The page shown when Shine Up opens.", self.startup_selector)
        self.reopen_last_project_check = switch("reopen_last_project")
        row(group, "Open last presentation at startup",
            "Reopen the most recently used presentation when Shine Up starts.", self.reopen_last_project_check)

        group = section("Slides")
        self.default_color_button = QToolButton()
        self.default_color_button.setObjectName("colorSwatch")
        self.default_color_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.default_color_button.setIconSize(QSize(18, 18))
        self.default_color_button.setFixedSize(120, 34)
        self.default_color_button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self.default_color_button, "setAccessibleName", msg("Default slide color"))
        self.default_color_button.clicked.connect(self.choose_default_slide_color)
        row(group, "Default slide color", "Background color for new slides.", self.default_color_button)
        self.refresh_default_color_button()

        group = section("Behavior")
        self.animations_check = switch("animations_enabled")
        row(group, "Use animations", "Smooth transitions in menus and pages.", self.animations_check)
        self.shortcuts_check = switch("shortcuts_enabled")
        row(group, "Enable keyboard shortcuts", "Use shortcuts such as Ctrl+S and the arrow keys.", self.shortcuts_check)
        self.confirm_delete_check = switch("confirm_before_delete")
        row(group, "Confirm before deleting", "Ask for confirmation before something is deleted.", self.confirm_delete_check)
        self.confirm_tab_close_check = switch("confirm_close_tab")
        row(group, "Confirm before closing a tab", "Ask before a workspace tab is closed.", self.confirm_tab_close_check)
        self.full_resolution_check = switch("auto_full_resolution")
        row(group, "Full resolution on the presentation screen",
            "When a show starts, a TV or smart board below its own resolution is switched to it, and set back afterwards.",
            self.full_resolution_check)

        self.build_remote_settings(section, row)

        column.addSpacing(6)
        self.settings_status = localized_widget(QLabel, msg('Changes save automatically.'))
        self.settings_status.setObjectName("settingsFooter")
        column.addWidget(self.settings_status)
        column.addStretch()

        self.theme_selector.currentIndexChanged.connect(self.on_theme_changed)
        self.language_selector.currentIndexChanged.connect(self.on_language_changed)
        self.scale_slider.valueChanged.connect(self.on_interface_scale_changed)
        self.scale_slider.sliderMoved.connect(self.refresh_scale_controls)
        self.startup_selector.currentIndexChanged.connect(self.save_settings)
        self.reopen_last_project_check.toggled.connect(self.save_settings)
        self.animations_check.toggled.connect(self.on_animation_changed)
        self.shortcuts_check.toggled.connect(self.on_shortcuts_changed)
        self.confirm_delete_check.toggled.connect(self.save_settings)
        self.confirm_tab_close_check.toggled.connect(self.set_confirm_tab_close)
        self.full_resolution_check.toggled.connect(self.save_settings)
        return page

    def build_remote_settings(self, section, row):
        """Settings → Presenter remote: which keys (remote buttons) do what during a show."""
        from app.remote import ACTIONS, DEFAULT_KEYS, KeyChips, display_name, remote_filter, remote_keys
        group = section("Presenter remote")
        listener = remote_filter()
        self.remote_test = localized_widget(QLabel, msg("Press a button on your remote to see what it does."))
        self.remote_test.setObjectName("remoteTest")
        self.remote_test.setMinimumWidth(240)
        self.remote_test.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row(group, "Try your remote",
            "Plug in the remote's receiver, then press its buttons. Most remotes work right away.", self.remote_test)
        self.remote_chips = {}
        keys = remote_keys(self.settings)
        labels = {action: label for action, label, _hint in ACTIONS}

        def changed(action, names):
            current = remote_keys(self.settings)
            current[action] = list(names)
            # A key does one thing: taking it here takes it away from any other action.
            for other, chips in self.remote_chips.items():
                if other != action and set(current[other]) & set(names):
                    current[other] = [n for n in current[other] if n not in names]
                    chips.set_keys(current[other])
            self.settings["remote_keys"] = current
            self.save_settings()

        for action, label, hint in ACTIONS:
            chips = KeyChips(keys[action], listener)
            chips.changed.connect(lambda names, a=action: changed(a, names))
            self.remote_chips[action] = chips
            row(group, label, hint, chips)

        def reset():
            self.settings.pop("remote_keys", None)
            for action, chips in self.remote_chips.items():
                chips.set_keys(DEFAULT_KEYS[action])
            self.save_settings()
        reset_button = self.make_button(msg("Reset"), "remoteReset", reset)
        reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        row(group, "Default keys", "Page Down / Page Up, the arrow keys, B, W and F5 — what most remotes send.",
            reset_button)

        def pressed(name, action):
            if self.pages.currentWidget() is not self.settings_page or listener.capturing is not None:
                return
            if action:
                set_caption(self.remote_test, "setText", msg("{0} → {1}", display_name(name), msg(labels[action])))
            else:
                set_caption(self.remote_test, "setText", msg("{0} → not assigned", display_name(name)))
        listener.pressed.connect(pressed)

    def refresh_scale_controls(self, value):
        value = int(value)
        if hasattr(self, "scale_value_label"):
            self.scale_value_label.setText(f"{value}%")
        for preset, button in getattr(self, "scale_presets", {}).items():
            button.setChecked(preset == value)

    def refresh_default_color_button(self):
        color = QColor(self.settings_default_color)
        swatch = QPixmap(18, 18)
        swatch.fill(Qt.GlobalColor.transparent)
        painter = QPainter(swatch)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(0, 0, 0, 70), 1))
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(0.5, 0.5, 17, 17), 4, 4)
        painter.end()
        self.default_color_button.setIcon(QIcon(swatch))
        self.default_color_button.setText(color.name().upper())

    def choose_default_slide_color(self):
        color = get_color(QColor(self.settings_default_color), self, msg("Default slide color"))
        if not color.isValid():
            return
        self.settings_default_color = QColor(color)
        self.settings["default_slide_color"] = color.name().upper()
        self.refresh_default_color_button()
        self.save_settings()

    def style_settings_page(self, light):
        scroll = getattr(self, "settings_scroll", None)
        if scroll is None:
            return
        if light:
            ink, muted, card, edge, divider, control, hover = (
                "#26282c", "#6b6f76", "#ffffff", "#dfe0e3", "#ecedef", "#f2f2f4", "#e6e6ea")
        else:
            ink, muted, card, edge, divider, control, hover = (
                "#e7e8ea", "#9a9da3", "#222427", "#34373b", "#2e3135", "#2c2e32", "#35383d")
        accent = "#7a5a93"
        chevron = (APP_DIR / "assets" / "ui" / f"chevron-down-{'light' if light else 'dark'}.svg").as_posix()
        sheet = f"""
            QScrollArea#settingsScroll,QWidget#settingsViewport,QWidget#settingsBody {{background:transparent;border:0;}}
            QWidget#settingsBody QLabel {{background:transparent;color:{ink};}}
            QLabel#settingsSectionTitle {{font-size:13px;font-weight:700;padding:0 2px;}}
            QFrame#settingsCard {{background:{card};border:1px solid {edge};border-radius:12px;}}
            QWidget#settingsRow,QWidget#settingsInline {{background:transparent;}}
            QFrame#settingsDivider {{background:{divider};border:0;}}
            QLabel#settingsLabel {{font-size:13px;font-weight:600;}}
            QWidget#settingsBody QLabel#settingsHint,QWidget#settingsBody QLabel#settingsValue,
            QWidget#settingsBody QLabel#settingsFooter {{color:{muted};font-size:11px;}}
            QWidget#settingsBody QLabel#remoteTest {{color:{accent};font-size:12px;font-weight:600;}}
            QPushButton#remoteChip {{background:{control};color:{ink};border:1px solid {edge};border-radius:7px;
                padding:4px 9px;font-size:12px;font-weight:600;min-height:20px;}}
            QPushButton#remoteChip:hover {{border-color:#c0607a;color:#c0607a;}}
            QPushButton#remoteAdd {{background:transparent;color:{accent};border:1px dashed {accent};border-radius:7px;
                padding:4px 10px;font-size:12px;font-weight:600;min-height:20px;}}
            QPushButton#remoteAdd[listening="true"] {{background:{accent};color:white;border-style:solid;}}
            QPushButton#remoteReset {{background:{control};color:{ink};border:1px solid {edge};border-radius:8px;
                padding:6px 16px;font-size:12px;}}
            QComboBox {{background:{control};color:{ink};border:1px solid {edge};border-radius:8px;padding:4px 10px;font-size:12px;}}
            QComboBox:hover,QComboBox:focus {{border-color:#9785aa;}}
            QComboBox::drop-down {{border:0;width:26px;background:transparent;}}
            QComboBox::down-arrow {{image:url({chevron});width:12px;height:12px;margin-right:8px;}}
            QComboBox QAbstractItemView {{background:{card};color:{ink};border:1px solid {edge};outline:0;
                selection-background-color:{accent};selection-color:white;}}
            QPushButton#scalePreset {{background:{control};color:{ink};border-radius:7px;font-size:11px;font-weight:600;
                padding:0;min-height:28px;max-height:28px;}}
            QPushButton#scalePreset:hover {{background:{hover};}}
            QPushButton#scalePreset:checked {{background:{accent};color:white;}}
            QToolButton#colorSwatch {{background:{control};color:{ink};border-radius:8px;padding:4px 10px;font-size:12px;}}
            QToolButton#colorSwatch:hover {{background:{hover};}}
            QSlider {{background:transparent;}}
            QSlider::groove:horizontal {{height:4px;background:{edge};border:0;border-radius:2px;}}
            QSlider::sub-page:horizontal {{background:{accent};border-radius:2px;}}
            QSlider::add-page:horizontal {{background:{edge};border-radius:2px;}}
            QSlider::handle:horizontal {{width:14px;margin:-5px 0;background:#ffffff;border:1px solid {accent};border-radius:7px;}}
            QScrollBar:vertical {{background:transparent;width:8px;margin:2px;}}
            QScrollBar::handle:vertical {{background:{edge};border-radius:3px;min-height:30px;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;height:0;}}
        """
        scroll.setStyleSheet(self._scaled_stylesheet(sheet))
        for toggle in scroll.findChildren(ToggleSwitch):
            toggle.update()

    def open_settings(self):
        self.pages.setCurrentWidget(self.settings_page)
