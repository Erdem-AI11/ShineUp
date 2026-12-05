"""Settings page, theme and language application, shortcut preference."""
import json
import re

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import (
    LANGUAGE_NAMES,
    LIVE_TAB,
    add_choice,
    localized_widget,
    msg,
    set_caption,
    set_ui_language,
    write_text_atomic,
)
from app.widgets.common import FrostedSidebar, ImageView, InlineTextEdit, ProjectorWindow
from app.widgets.canvas import SlideCanvas


class SettingsMixin:
    def set_confirm_tab_close(self, enabled):
        self.settings["confirm_close_tab"] = bool(enabled)
        self.save_settings()

    def on_interface_scale_changed(self, value):
        value = max(50, min(100, int(value)))
        self.settings["ui_scale"] = value
        set_caption(self.menu_scale_value, 'setText', f"{value}%")
        for slider in (getattr(self, "scale_slider", None), self.menu_scale_slider):
            if slider is not None and slider.value() != value:
                slider.blockSignals(True)
                slider.setValue(value)
                slider.blockSignals(False)
        self.save_settings()
        self.apply_theme()

    def load_settings(self):
        defaults = {
            "reopen_last_project": True, "theme_mode": "light", "language": "tr",
            "ui_scale": 100, "startup_page": "home", "animations_enabled": True,
            "shortcuts_enabled": True, "confirm_before_delete": True, "confirm_close_tab": True,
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
        mode=self.settings.get("theme_mode","light")
        light=mode=="light"
        if mode=="system":
            app=QApplication.instance()
            light=bool(app and app.styleHints().colorScheme()==Qt.ColorScheme.Light)
        self._theme_is_light=light
        studio = getattr(self, "create_page", None)
        for widget in [self,*self.findChildren(QWidget)]:
            widget.setProperty("sparkleLightTheme",light)
            if isinstance(widget,(ImageView,ProjectorWindow,SlideCanvas,InlineTextEdit)): continue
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
            widget.setProperty("_sparkleAppliedStyleSheet",themed)
        if studio is not None:
            ink = "#282c32" if light else "#e2e8f0"
            hover = "#e7e9ec" if light else "#303236"
            self.command_panel.setStyleSheet(f"""
                QWidget {{background:transparent;color:{ink};border:0;}}
                QLabel#commandHeading {{font-weight:700;padding:5px 3px;}}
                QPushButton {{text-align:left;padding:5px 8px;border-radius:7px;}}
                QPushButton:hover,QPushButton:focus {{background:{hover};}}
                QSlider::groove:horizontal {{height:4px;background:#646870;}}
                QSlider::handle:horizontal {{width:12px;margin:-4px 0;background:#999da6;border-radius:6px;}}
            """)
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
            elif key in self._scratch_tab_states and key not in self._named_drafts:
                self.workspace_tabs.setTabText(index, msg("New slide"))
        self.refresh_layer_list()
        self.refresh_project_list()
        self.refresh_live_project_list()
        self.refresh_recent_activity()

    def apply_shortcut_preference(self):
        enabled=bool(self.settings.get("shortcuts_enabled",True))
        for shortcut in [*getattr(self,"shortcuts",[]),*getattr(self,"take_shortcuts",[])]: shortcut.setEnabled(enabled)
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
                "confirm_close_tab":bool(self.confirm_tab_close_action.isChecked()) if hasattr(self,"confirm_tab_close_action") else bool(self.settings.get("confirm_close_tab",True)),
            })
        self.settings.pop("default_slide_background",None)
        try:
            write_text_atomic(self.settings_file, json.dumps(self.settings,ensure_ascii=False,indent=2),encoding="utf-8")
            if hasattr(self,"settings_status"): set_caption(self.settings_status, 'setText', msg('Settings saved'))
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
        page,root = self.library_page("Settings")
        page.setStyleSheet(page.styleSheet()+"""
            QFrame#settingsCard {background:#222427;border:1px solid #393c40;border-radius:14px;}
            QWidget#presentationHome[sparkleLightTheme="true"] QFrame#settingsCard {background:white;border-color:#dbdcde;}
            QFrame#settingsCard QCheckBox,QFrame#settingsCard QLabel,QFrame#settingsCard QSlider {background:transparent;}
        """)
        def card(title_text):
            frame=QFrame(); frame.setObjectName("settingsCard"); layout=QVBoxLayout(frame); layout.setContentsMargins(20,14,20,14); layout.setSpacing(9)
            head=localized_widget(QLabel, title_text); head.setStyleSheet("font-size:14px; font-weight:700;"); layout.addWidget(head); return frame,layout
        def row(layout,label,combo):
            line=QHBoxLayout(); name=localized_widget(QLabel, label); name.setMinimumWidth(185); line.addWidget(name); line.addStretch(); combo.setMinimumWidth(215); combo.setMinimumHeight(34); line.addWidget(combo); layout.addLayout(line)
        c,l=card(msg('Appearance'))
        self.theme_selector=QComboBox()
        for label,value in [("Dark","dark"),("Light","light"),("Use device setting","system")]: add_choice(self.theme_selector, label, value)
        self.theme_selector.setCurrentIndex(max(0,self.theme_selector.findData(self.settings.get("theme_mode","light")))); row(l,msg('App theme'),self.theme_selector)
        self.language_selector = QComboBox()
        for code, name in LANGUAGE_NAMES.items():
            self.language_selector.addItem(name, code)
        self.language_selector.setCurrentIndex(max(0,self.language_selector.findData(self.settings.get("language","tr")))); row(l,msg('Language'),self.language_selector)
        scale_line=QHBoxLayout()
        scale_name=localized_widget(QLabel, msg('Interface size'))
        scale_name.setMinimumWidth(185)
        scale_line.addWidget(scale_name)
        self.scale_slider=QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(50,100)
        self.scale_slider.setSingleStep(1)
        self.scale_slider.setPageStep(5)
        self.scale_slider.setValue(max(50,min(100,int(self.settings.get("ui_scale",100)))))
        self.scale_value_label=localized_widget(QLabel, f"{self.scale_slider.value()}%")
        scale_line.addWidget(self.scale_slider,1)
        scale_line.addWidget(self.scale_value_label)
        l.addLayout(scale_line)
        root.addWidget(c)
        c,l=card(msg('Startup')); self.startup_selector=QComboBox()
        for label,value in [("Home","home"),("All slides","all_slides"),("Launch Slide","live_control")]: add_choice(self.startup_selector, label, value)
        self.startup_selector.setCurrentIndex(max(0,self.startup_selector.findData(self.settings.get("startup_page","home")))); row(l,msg('Startup page'),self.startup_selector)
        self.reopen_last_project_check=localized_widget(QCheckBox, msg('Open last presentation at startup')); self.reopen_last_project_check.setChecked(bool(self.settings.get("reopen_last_project",True))); l.addWidget(self.reopen_last_project_check)
        hint=localized_widget(QLabel, msg('Reopen the most recently used presentation when Shine Up starts.')); hint.setStyleSheet("font-size:10px; color:#7e7f81;"); l.addWidget(hint); root.addWidget(c)
        c,l=card(msg('Behavior'))
        self.animations_check=localized_widget(QCheckBox, msg('Use animations')); self.animations_check.setChecked(bool(self.settings.get("animations_enabled",True)))
        self.shortcuts_check=localized_widget(QCheckBox, msg('Enable keyboard shortcuts')); self.shortcuts_check.setChecked(bool(self.settings.get("shortcuts_enabled",True)))
        self.confirm_delete_check=localized_widget(QCheckBox, msg('Confirm before deleting')); self.confirm_delete_check.setChecked(bool(self.settings.get("confirm_before_delete",True)))
        for check in (self.animations_check,self.shortcuts_check,self.confirm_delete_check): l.addWidget(check)
        root.addWidget(c); self.settings_status=localized_widget(QLabel, msg('Changes save automatically.')); self.settings_status.setStyleSheet("color:#7e7f81; font-size:10px;"); root.addWidget(self.settings_status); root.addStretch()
        self.theme_selector.currentIndexChanged.connect(self.on_theme_changed)
        self.language_selector.currentIndexChanged.connect(self.on_language_changed); self.scale_slider.valueChanged.connect(self.on_interface_scale_changed)
        self.startup_selector.currentIndexChanged.connect(self.save_settings); self.reopen_last_project_check.toggled.connect(self.save_settings)
        self.animations_check.toggled.connect(self.on_animation_changed); self.shortcuts_check.toggled.connect(self.on_shortcuts_changed); self.confirm_delete_check.toggled.connect(self.save_settings)
        return page

    def open_settings(self):
        self.pages.setCurrentWidget(self.settings_page)
