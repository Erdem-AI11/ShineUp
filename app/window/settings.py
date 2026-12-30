"""Settings page, theme and language application, shortcut preference."""
import json
import re

from PySide6.QtCore import QObject, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from app.color_pick import color_dialog, get_color
from app.core import (
    APP_DIR,
    LANGUAGE_NAMES,
    LIVE_TAB,
    UPDATE_TAB,
    UiMessage,
    localized_widget,
    msg,
    set_caption,
    set_ui_language,
    write_text_atomic,
)
from app.import_dialogs import colors_for
from app.widgets.common import FrostedSidebar, ImageView, InlineTextEdit, ProjectorWindow, ToggleSwitch
from app.widgets.canvas import SlideCanvas
from app.widgets.settings_panel import SettingsPanel, SettingsRow, SettingsTab, SettingsTabs
from app.widgets.theme_choice import ThemeSwitch


DEFAULTS = {
    "reopen_last_project": True, "theme_mode": "system", "language": "tr",
    "startup_page": "home", "animations_enabled": True,
    "shortcuts_enabled": True, "confirm_before_delete": True, "confirm_close_tab": True,
    "default_slide_color": "#FFFFFF", "auto_full_resolution": True, "spell_check": True,
    "whats_new_open": True, "snap_objects": True, "new_deck_size": "wide",
    "new_text_font": "Segoe UI", "new_text_size": 36, "show_hints": True, "end_page": True, "contest_sounds": True,
    "new_slide_transition": "none", "recovery_seconds": 15, "notify_mentions": True, "tabs_in_dock": True,
    "hint_seconds": 2.6, "tap_turns": True, "tap_left_back": True, "show_board_button": True, "show_caption_button": True,
    "video_quality": "1080", "video_seconds": 5, "video_motion": True, "video_music": True,
    "home_recent_list": True, "keep_contest_results": True, "phone_notes": True, "open_links": True, "sign_out_at_close": False,
}
DECK_SIZES = (("Landscape (16:9)", "wide", None), ("Standard (4:3)", "standard", [720, 540]),
              ("Portrait (9:16)", "portrait", "portrait"), ("Square (1:1)", "square", [540, 540]))
TEXT_SIZES = (18, 24, 28, 32, 36, 40, 48, 60, 72)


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

    def load_settings(self):
        defaults = dict(DEFAULTS)
        try:
            stored = json.loads(self.settings_file.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                defaults.update(stored)
                for gone in ("default_slide_background", "ui_scale"):
                    defaults.pop(gone, None)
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
                    and (190 <= hue * 360 <= 265 or hue * 360 <= 28)):
                return value      # the clear accents (Shine Up's red-orange among them) stay
            if saturation < 0.10:
                return "#FFFFFF" if lightness < 0.20 else "#F2F3F5"
            color.setHslF(hue, min(saturation * 0.24, 0.18),
                          0.945 if lightness < 0.34 else 0.90)
            return color.name().upper()

        if role == "border":
            if lightness >= 0.55:
                return value
            if saturation < 0.10:
                return "#DFE2E6" if lightness < 0.40 else "#E6E8EB"
            color.setHslF(hue, min(saturation * 0.30, 0.22), 0.82)
            return color.name().upper()

        if accent_background and lightness >= 0.72:
            return value
        if lightness >= 0.72:
            if saturation >= 0.45:
                color.setHslF(hue, min(saturation, 0.78), 0.38)
                return color.name().upper()
            return "#111214"
        if lightness >= 0.54:
            if saturation >= 0.38:
                color.setHslF(hue, saturation * 0.62, 0.40)
                return color.name().upper()
            return "#5D636B"
        if lightness < 0.20:
            return "#2A2D31"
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
                            and (190 <= hue * 360 <= 265 or hue * 360 <= 28)):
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

    def theme_wants_light(self):
        mode=self.settings.get("theme_mode","system")
        if mode=="system":
            app=QApplication.instance()
            return bool(app and app.styleHints().colorScheme()==Qt.ColorScheme.Light)
        return mode=="light"

    def apply_theme_to_new(self):
        """After a page change: colour what was added or restyled since the last time, and leave the rest.

        Giving every widget its unchanged style sheet again took half a second on each page change."""
        light=self.theme_wants_light()
        if light!=getattr(self,"_settled_light",None):
            return self.apply_theme()
        unsettled=[widget for widget in [self,*self.findChildren(QWidget)]
                   if widget.property("_sparkleSettledSheet")!=widget.styleSheet()]
        studio=getattr(self,"create_page",None)
        # What lies on the slide (writing fields) and All text over the editor dress themselves.
        own=[part for part in (getattr(self,"slide_canvas",None),self.__dict__.get("all_text_view")) if part is not None]
        if studio is not None and any(studio.isAncestorOf(widget) and not any(widget is part or part.isAncestorOf(widget) for part in own)
                                      for widget in unsettled):
            return self.apply_theme()      # the editor styles its parts together
        for widget in unsettled:
            fresh=widget.property("sparkleLightTheme")!=light
            self._theme_widget(widget,light)
            cleaned=self.borderless_buttons(widget.styleSheet())
            if cleaned!=widget.styleSheet():
                widget.setStyleSheet(cleaned)
            elif fresh and widget.testAttribute(Qt.WidgetAttribute.WA_WState_Polished):
                # A parent's [sparkleLightTheme] rules must see the new widget's theme.
                self._polish_again(widget)
        self._settle(unsettled)
        if unsettled and hasattr(self,"nav_bar"):
            self.refresh_header_icons()

    @staticmethod
    def _polish_again(widget):
        style=QWidget.style(widget)            # some widgets keep a look of their own in "style"
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    @staticmethod
    def _settle(widgets):
        for widget in widgets:
            sheet=widget.styleSheet()
            if widget.property("_sparkleSettledSheet")!=sheet:
                widget.setProperty("_sparkleSettledSheet",sheet)

    def _theme_widget(self,widget,light):
        widget.setProperty("sparkleLightTheme",light)
        if isinstance(widget,(ImageView,ProjectorWindow,SlideCanvas,InlineTextEdit)): return
        if widget.objectName() in ("settingsPanel","launchBody","codePage","marketPage","commandPanel","updatePage","statusToast"): return  # styled by style_*_page / their own colours
        base=widget.property("_sparkleBaseStyleSheet")
        applied=widget.property("_sparkleAppliedStyleSheet")
        current=widget.styleSheet()
        if base is None or current!=applied:
            base=current
            widget.setProperty("_sparkleBaseStyleSheet",base)
        use_light = light
        if current == applied and getattr(widget, "_applied_theme_key", None) == use_light:
            return
        widget._applied_theme_key = use_light
        themed=self._light_theme_stylesheet(base) if use_light else base
        if widget.objectName() in ("workspaceChrome",):
            themed = base
        themed=self.borderless_buttons(themed)
        if current != themed or widget.objectName() in ("workspaceChrome",):
            widget.setStyleSheet(themed)
        elif "sparkleLightTheme" in themed:
            # Same style sheet, but its [sparkleLightTheme] rules must be matched again.
            self._polish_again(widget)
        widget.setProperty("_sparkleAppliedStyleSheet",themed)

    def apply_theme(self):
        """The window in its theme. Restyling sends some hundred thousand small events; the two watchers of the whole
        application that only wait for keys and message boxes sit it out, which saves a third of the time."""
        app=QApplication.instance()
        watchers=[one for one in (getattr(app,"_shine_message_cards",None),getattr(app,"_remote_filter",None)) if one is not None]
        for one in watchers:
            app.removeEventFilter(one)
        try:
            self._apply_theme()
        finally:
            for one in watchers:
                app.installEventFilter(one)
        if hasattr(self, "theme_switch"):
            self.show_theme_choice()

    def _apply_theme(self):
        light=self.theme_wants_light()
        self._theme_is_light=light
        studio = getattr(self, "create_page", None)
        for widget in [self,*self.findChildren(QWidget)]:
            self._theme_widget(widget,light)
        if studio is not None:
            ink = "#282c32" if light else "#e2e8f0"
            hover = "#e7e9ec" if light else "#303236"
            self.style_command_panel()
            self.style_studio_actions(light)
            dark = not light
            ink, surface, edge, hover = (("#e2e8f0","#232528","#404348","#313438") if dark else
                                         ("#2a2d31","#fafbfb","#c8cbce","#e8eaed"))
            for side in studio.findChildren(FrostedSidebar):
                for label in side.findChildren(QLabel):
                    if not self.inspector_body.isAncestorOf(label):
                        label.setStyleSheet(f"color:{ink};background:transparent;")
                for button in side.findChildren(QPushButton)+side.findChildren(QToolButton):
                    if self.inspector_body.isAncestorOf(button) or button.objectName() == "inspectorTab":
                        continue
                    button.setStyleSheet(f"QAbstractButton {{ color:{ink};background:{surface};border:1px solid {edge};border-radius:8px;padding:4px; }} QAbstractButton:hover {{ background:{hover}; }}")
                side.update()
            self.layer_list.setStyleSheet(f"QListWidget {{color:{ink};background:{surface};border:1px solid {edge};border-radius:9px;}} QListWidget::item {{padding:6px;}} QListWidget::item:selected {{background:#686f76;color:white;}}")
            control = "#ffffff" if light else "#2a2c30"
            accent = "#696f77" if light else "#8f959d"
            self.property_alignment_button.setIcon(self.make_alignment_icon(self.property_alignment))
            self.refresh_list_icons()
            self.refresh_script_icons()
            self.property_font.view().setStyleSheet(f"QListView {{background:{surface};color:{ink};selection-background-color:#62696f;selection-color:white;border:1px solid {edge};outline:0;}}")
            self.typography_toolbar.setStyleSheet(f"""
                QFrame#floatingTypographyBar {{background:{surface};border:0;border-radius:18px;}}
                QLabel,QLabel#toolbarValuePill {{background:transparent;color:{ink};border:0;}}
                QLabel#sectionTitle {{color:{ink};font-size:11px;font-weight:650;padding:0;}}
                QPushButton,QToolButton,QComboBox,QSpinBox {{color:{ink};background:{control};border:1px solid {edge};border-radius:7px;padding:2px 4px;}}
                QPushButton:hover,QToolButton:hover,QComboBox:hover,QSpinBox:hover {{background:{hover};border-color:{accent};}}
                QPushButton:checked {{background:#62696f;color:white;border-color:#92999f;}}
                QComboBox::drop-down {{background:{hover};border:0;width:20px;}}
                QComboBox::down-arrow,QSpinBox::up-arrow,QSpinBox::down-arrow {{image:none;border:0;width:0;height:0;}}
            """)
            self.style_editor_workspace(light)
            studio.update()
        if hasattr(self,"live_page"):
            # The live desk wears the rule's greys (app/design.py); its keys paint themselves.
            from app import design
            desk = design.LIGHT if light else design.DARK
            ink, muted, field, field_over, mark = (desk[name] for name in ("ink","muted","field","field_over","mark"))
            arrow = (APP_DIR / "assets" / "ui" / f"chevron-down-{'light' if light else 'dark'}.svg").as_posix()
            live_style = f"""
                QWidget {{background:transparent;color:{ink};font-family:"Segoe UI";}}
                QFrame#header,QFrame#controlDeck,QFrame#panel,QFrame#slideShelf {{background:transparent;border:0;}}
                QLabel {{color:{ink};background:transparent;}}
                QLabel#brandTitle,QLabel#sectionTitle {{color:{ink};font-size:13px;font-weight:700;}}
                QLabel#counterLabel {{color:{ink};font-size:13px;font-weight:600;padding:0 6px;}}
                QLabel#mutedText,QLabel#brandSubtitle,QLabel#infoText {{color:{muted};font-size:12px;}}
                QLabel#nextSlideName {{color:{muted};font-size:12px;font-weight:600;}}
                QLabel#screenStatus,QLabel#systemStatus,QLabel#smallTag {{color:{muted};background:transparent;border:0;padding:0;}}
                QListWidget#liveQueue {{background:transparent;border:0;padding:0;outline:0;}}
                QListWidget#liveQueue::item {{background:transparent;border:0;}}
                QTextEdit#speakerNotes {{background:transparent;padding:0;font-size:15px;}}
                QFrame#stopwatchCard {{background:{field};border:0;border-radius:3px;}}
                QFrame#stopwatchCard QLabel {{color:{ink};background:transparent;font-size:12px;font-weight:600;}}
                QFrame#stopwatchCard QListWidget {{background:transparent;color:{muted};border:0;font-size:11px;}}
                QLabel#clockDigits {{font:600 21px "Segoe UI";color:{ink};}}
                QTabWidget::pane {{border:0;background:transparent;top:0;}}
                QTabBar {{background:transparent;}}
                QTabBar::tab {{background:transparent;color:{muted};padding:7px 6px;margin:0;border:0;border-radius:3px;
                               font-size:12px;font-weight:600;}}
                QTabBar::tab:hover {{color:{ink};}}
                QTabBar::tab:selected {{background:{field};color:{ink};}}
                QTextEdit {{background:{field};color:{ink};border:0;border-radius:3px;padding:6px;font-size:13px;
                            selection-background-color:{mark};selection-color:white;}}
                {design.SCROLL}
                QPushButton,QToolButton {{background:transparent;color:{ink};border:0;padding:0;}}
                QComboBox {{background:{field};color:{ink};border:0;border-radius:3px;padding:5px 10px;font-size:12px;}}
                QComboBox:hover {{background:{field_over};}}
                QComboBox::drop-down {{border:0;width:24px;background:transparent;}}
                QComboBox::down-arrow {{image:url({arrow});width:12px;height:12px;margin-right:8px;}}
            """
            self.live_page.setStyleSheet(self.borderless_buttons(live_style))
            bar = getattr(self,"live_music_bar",None)
            if bar is not None:
                bar.apply_colors({"back":desk["panel"],"card":desk["panel"],"ink":ink,"muted":muted,"line":desk["rule"],
                                  "hover":field,"accent":mark,"accent_hi":desk["accent_over"],"pick":field})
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
        if hasattr(self, "account_button"):
            self.refresh_account_button(fetch=False)
        if hasattr(self, "bin_page") and hasattr(self.bin_page, "trash"):
            from app.widgets.trash_page import style_trash_page
            style_trash_page(self.bin_page, light)
        self.style_code_page()
        self.style_market_page(light)
        if hasattr(self, "style_add_page_button"):
            self.style_add_page_button(light)
        if hasattr(self, "nav_bar"):
            self.refresh_header_icons()
        self._settled_light=light
        self._settle([self,*self.findChildren(QWidget)])

    def apply_language(self):
        code = self.settings.get("language", "tr")
        if getattr(self, "_display_language", None) == code:
            return
        set_ui_language(code)
        self._display_language = code

        for obj in [self, *self.findChildren(QObject)]:
            for setter, value in getattr(obj, "_ui_captions", {}).items():
                getattr(obj, setter)(value.render())
        for combo in (self.editor_transport.mode, self.context_controls["dash"][1]):
            for index in range(combo.count()):
                key = combo.itemData(index, Qt.ItemDataRole.UserRole + 1)
                if key:
                    combo.setItemText(index, msg(key))
        for combo in (self.theme_selector, self.startup_selector, *self.option_combos.values()):
            for index, label in enumerate(getattr(combo, "labels", ())):
                combo.setItemText(index, label.render())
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
                "startup_page":self.startup_selector.currentData(),
                "reopen_last_project":self.reopen_last_project_check.isChecked(),
                "animations_enabled":self.animations_check.isChecked(),
                "shortcuts_enabled":self.shortcuts_check.isChecked(),
                "spell_check":bool(self.spell_check.isChecked()),
                "confirm_before_delete":self.confirm_delete_check.isChecked(),
                "confirm_close_tab":bool(self.confirm_tab_close_check.isChecked()),
                "auto_full_resolution":bool(self.full_resolution_check.isChecked()),
            })
            for key, toggle in self.option_switches.items():
                self.settings[key] = bool(toggle.isChecked())
            for key, combo in self.option_combos.items():
                self.settings[key] = combo.currentData()
        self.settings.pop("default_slide_background",None)
        try:
            write_text_atomic(self.settings_file, json.dumps(self.settings,ensure_ascii=False,indent=2),encoding="utf-8")
            if hasattr(self,"settings_status"): set_caption(self.settings_status, 'setText', msg('Settings saved'))
            if hasattr(self,"schedule_settings_push"): self.schedule_settings_push()
        except OSError as error:
            set_caption(self.settings_status, 'setText', msg("{0}: {1}", msg("Could not save settings"), error))

    def on_theme_changed(self,_index):
        self.settings["theme_mode"]=self.theme_selector.currentData()
        if getattr(self,"_applying_remote_settings",False):
            return                             # the account's settings give the theme themselves, once
        self.save_settings()
        self.follow_device_theme()

    def follow_device_theme(self):
        """The window in the theme that is wanted now; nothing to do where it has it already."""
        if self._theme_is_light != self.theme_wants_light():
            self.apply_theme()                 # and the switches with it
        else:
            self.show_theme_choice()

    def show_theme_choice(self):
        self.theme_switch.show_dark(not self._theme_is_light)
        self.device_theme_check.blockSignals(True)
        self.device_theme_check.setChecked(self.settings["theme_mode"] == "system")
        self.device_theme_check.blockSignals(False)

    def choose_theme(self, mode):
        self.theme_selector.setCurrentIndex(self.theme_selector.findData(mode))

    def on_language_changed(self,_index):
        if hasattr(self,"language_selector"): self.settings["language"]=self.language_selector.currentData()
        self.apply_language(); self.save_settings()

    def on_shortcuts_changed(self,enabled):
        self.settings["shortcuts_enabled"]=bool(enabled)
        self.apply_shortcut_preference(); self.save_settings()

    def on_spell_check_changed(self, enabled):
        from PySide6.QtWidgets import QPlainTextEdit, QTextEdit
        from app import spelling
        self.settings["spell_check"] = bool(enabled)
        spelling.set_enabled(enabled, self.findChildren(QTextEdit) + self.findChildren(QPlainTextEdit))
        self.save_settings()

    def on_option_changed(self, *_value):
        self.save_settings()
        self.apply_options()
        self.sync_nav_bar()
        self.refresh_recent_activity()

    def put_options(self, save=True, **values):
        """Choices made outside this page, such as in the video window: its own controls show them too."""
        for key, value in values.items():
            toggle, combo = self.option_switches.get(key), self.option_combos.get(key)
            for control in filter(None, (toggle, combo)):
                control.blockSignals(True)
            if toggle is not None:
                toggle.setChecked(bool(value))
            elif combo is not None and value is not None:
                if combo.findData(value) < 0:
                    combo.addItem(str(value), value)
                combo.setCurrentIndex(combo.findData(value))
            for control in filter(None, (toggle, combo)):
                control.blockSignals(False)
            if value is not None:
                self.settings[key] = value
        if save:
            self.save_settings()

    def apply_options(self):
        """What the settings page says about the canvas and the sounds."""
        from app import sounds
        sounds.enabled = bool(self.settings.get("contest_sounds", True))
        timer = getattr(self, "recovery_timer", None)
        if timer is not None:
            try:
                wait = max(15, min(300, int(self.settings.get("recovery_seconds")))) * 1000
            except (TypeError, ValueError):
                wait = 15000
            if timer.interval() != wait:
                timer.start(wait)
        canvas = getattr(self, "slide_canvas", None)
        if canvas is not None:
            canvas.snap_distance = 8 if self.settings.get("snap_objects", True) else -1
            try:
                size = max(4, min(400, int(self.settings.get("new_text_size") or 36)))
            except (TypeError, ValueError):
                size = 36
            canvas.new_text = str(self.settings.get("new_text_font") or "Segoe UI"), size

    def new_deck_size(self):
        """The slide size new presentations begin with, as a page carries it (None: 16:9)."""
        return next((size for _title, key, size in DECK_SIZES if key == self.settings.get("new_deck_size")), None)

    def reset_settings(self):
        """Everything on this page as on the first day; the language, the account and the backup folder stay."""
        def put_back():
            for key, name in (("startup_page", "startup_selector"), ("theme_mode", "theme_selector")):
                combo = getattr(self, name)
                combo.setCurrentIndex(max(0, combo.findData(DEFAULTS[key])))
            for key, combo in self.option_combos.items():
                combo.setCurrentIndex(max(0, combo.findData(DEFAULTS[key])))
            for key, toggle in (("reopen_last_project", self.reopen_last_project_check), ("animations_enabled", self.animations_check),
                                ("shortcuts_enabled", self.shortcuts_check), ("spell_check", self.spell_check),
                                ("confirm_before_delete", self.confirm_delete_check), ("confirm_close_tab", self.confirm_tab_close_check),
                                ("auto_full_resolution", self.full_resolution_check), *self.option_switches.items()):
                toggle.setChecked(DEFAULTS[key])
            self.settings_default_color = QColor(DEFAULTS["default_slide_color"])
            self.settings["default_slide_color"] = DEFAULTS["default_slide_color"]
            self.refresh_default_color_button()
            self.reset_remote_keys()
        self.confirm_library_action(msg("Put all settings back to how they first were?"), put_back)

    def on_animation_changed(self,_enabled):
        if not self.animations_check.isChecked():
            self.hide_menu_loading()
        self.save_settings()

    def build_settings_page(self):
        """The categories on the left; on the right only the settings of the one that is open."""
        page, root = self.library_page("Settings")
        panel = SettingsPanel()
        self.settings_panel = panel
        root.addWidget(panel, 1)
        from app import design
        self.settings_back = design.WorkButton("plain")
        set_caption(self.settings_back, "setText", msg("Go back"))
        self.settings_back.clicked.connect(lambda: self.leave_settings())
        root.addWidget(self.settings_back, 0, Qt.AlignmentFlag.AlignRight)
        self.settings_from = None
        sides = QHBoxLayout(panel)
        sides.setContentsMargins(0, 0, 0, 0)
        sides.setSpacing(28)
        sides.addWidget(panel.nav)
        tabs = QVBoxLayout(panel.nav)
        tabs.setContentsMargins(0, 0, 0, 0)
        tabs.setSpacing(2)
        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("settingsViewport")
        self.settings_scroll = scroll
        body = QWidget()
        body.setObjectName("settingsBody")
        body.setMaximumWidth(780)
        stack = QVBoxLayout(body)
        stack.setContentsMargins(0, 0, 14, 16)
        stack.setSpacing(0)
        self.option_switches, self.option_combos = {}, {}
        self.settings_search = QLineEdit()
        self.settings_search.setObjectName("settingsSearch")
        self.settings_search.setClearButtonEnabled(True)
        self.settings_search.setFixedHeight(34)
        set_caption(self.settings_search, "setPlaceholderText", msg("Search settings"))
        set_caption(self.settings_search, "setAccessibleName", msg("Search settings"))
        self.settings_search.textChanged.connect(self.search_settings)
        tabs.addWidget(self.settings_search)
        tabs.addSpacing(8)
        scroll.setWidget(body)
        sides.addWidget(scroll, 1)
        self.settings_tabs = SettingsTabs()          # a low window scrolls the categories, not the whole page
        tabs.addWidget(self.settings_tabs, 1)
        self.settings_parts = {}
        column = None

        def category(key, icon, title, lead):
            """Start a category: its name on the left, its heading on the right."""
            nonlocal column
            tab = SettingsTab(icon)
            set_caption(tab, "setText", msg(title))
            tab.clicked.connect(lambda: self.pick_settings_part(key))
            self.settings_tabs.column.addWidget(tab)
            part = QWidget()
            part.setObjectName("settingsPart")
            part.hide()
            column = QVBoxLayout(part)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(8)
            heading = localized_widget(QLabel, msg(title))
            heading.setObjectName("settingsTitle")
            column.addWidget(heading)
            # No line under the title: it only said again what the title says.
            column.addSpacing(4)
            stack.addWidget(part)
            self.settings_parts[key] = (tab, part)

        def section(title=None):
            """A card of settings in the category being built, under a small heading when it needs one."""
            if title:
                heading = localized_widget(QLabel, msg(title))
                heading.setObjectName("settingsSectionTitle")
                heading.setContentsMargins(0, 12, 0, 0)
                column.addWidget(heading)
            card = QFrame()
            card.heading = heading if title else None      # shown and hidden with its card
            card.setObjectName("settingsCard")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(1, 1, 1, 1)
            layout.setSpacing(0)
            column.addWidget(card)
            return layout

        def row(layout, title, hint, control):
            """One setting: name and a short explanation on the left, its control on the right."""
            text = QVBoxLayout()
            text.setSpacing(3)
            name = localized_widget(QLabel, msg(title))
            name.setObjectName("settingsLabel")
            name.setWordWrap(True)
            text.addWidget(name)
            if hint:
                note = localized_widget(QLabel, msg(hint))
                note.setObjectName("settingsHint")
                note.setWordWrap(True)
                text.addWidget(note)
            text.insertStretch(0, 1)       # together in the middle beside a tall control
            text.addStretch(1)
            if isinstance(control, ToggleSwitch):
                control.stays_beside = True
                set_caption(control, "setAccessibleName", msg(title))
            line = SettingsRow(text, control, first=not layout.count())
            layout.addWidget(line)
            return line

        def button(title, action, name="settingsButton"):
            widget = localized_widget(QPushButton, msg(title))
            widget.setObjectName(name)
            widget.setCursor(Qt.CursorShape.PointingHandCursor)
            widget.clicked.connect(lambda: action())
            return widget

        def choice(combo, options, key, default):
            combo.labels = [label if isinstance(label, UiMessage) else msg(label) for label, _value in options]
            for label, (_text, value) in zip(combo.labels, options):
                combo.addItem(label, value)
            combo.setCurrentIndex(max(0, combo.findData(self.settings.get(key, default))))
            return dressed(combo)

        def dressed(combo):
            combo.setFixedWidth(220)
            combo.setMinimumHeight(34)
            combo.setCursor(Qt.CursorShape.PointingHandCursor)
            return combo

        def switch(key, default=True):
            toggle = ToggleSwitch()
            toggle.setChecked(bool(self.settings.get(key, default)))
            return toggle

        def pick(layout, key, title, options, hint=None):
            """The same for a choice among a few."""
            combo = self.option_combos[key] = choice(QComboBox(), options, key, DEFAULTS[key])
            return row(layout, title, hint, combo)

        def option(layout, key, title, hint=None):
            """An on/off setting that is only kept; whoever needs it looks it up (or apply_options does)."""
            toggle = self.option_switches[key] = switch(key, DEFAULTS[key])
            toggle.toggled.connect(self.on_option_changed)
            return row(layout, title, hint, toggle)

        from app.account import ACCOUNTS_ENABLED
        if ACCOUNTS_ENABLED:
            category("account", "user", "Account", "Your sign-in, and what follows you to your other computers.")
            self.build_account_settings(section, row, button, option, lambda widget: column.addWidget(widget))
        category("privacy", "shield", "Privacy", "")
        self.build_privacy_settings(section, row, button, option)
        category("pro", "gem", "Shine Up Pro", "")
        self.build_pro_settings(section, row, button)

        category("appearance", "contrast", "Appearance", "How Shine Up looks on this computer.")
        group = section()
        looks = [("Dark", "dark"), ("Light", "light"), ("Use device setting", "system")]
        self.theme_selector = choice(QComboBox(), looks, "theme_mode", "system")      # what the two switches stand for
        self.theme_switch = ThemeSwitch(msg("App theme"))
        self.theme_selector.setParent(self.theme_switch)
        self.theme_selector.hide()
        self.theme_switch.turned.connect(lambda dark: self.choose_theme("dark" if dark else "light"))
        row(group, "App theme", None, self.theme_switch)
        self.device_theme_check = ToggleSwitch()
        self.device_theme_check.toggled.connect(
            lambda on: self.choose_theme("system" if on else "light" if self._theme_is_light else "dark"))
        row(group, "Use device setting", None, self.device_theme_check)
        group = section()
        self.language_selector = QComboBox()
        for code, name in LANGUAGE_NAMES.items():
            self.language_selector.addItem(name, code)
        self.language_selector.setCurrentIndex(max(0, self.language_selector.findData(self.settings.get("language", "tr"))))
        self.language_selector.setFixedWidth(220)
        self.language_selector.setMinimumHeight(34)
        self.language_selector.setCursor(Qt.CursorShape.PointingHandCursor)
        row(group, "Language", None, self.language_selector)

        self.animations_check = switch("animations_enabled")
        row(group, "Use animations", None, self.animations_check)
        option(group, "tabs_in_dock", "Open presentations at the bottom of the window")

        category("startup", "power", "Startup", "What you see when Shine Up opens.")
        group = section()
        self.startup_selector = choice(QComboBox(), [("Home", "home"), ("All slides", "all_slides"), ("Launch Slide", "live_control")],
                                       "startup_page", "home")
        row(group, "Startup page", None, self.startup_selector)
        self.reopen_last_project_check = switch("reopen_last_project")
        row(group, "Open last presentation at startup", None, self.reopen_last_project_check)
        option(group, "whats_new_open", "Show what's new after an update")

        category("editing", "pencil", "Editing", "How you work while preparing a presentation.")
        group = section("New presentations")
        sizes = choice(QComboBox(), [(title, key) for title, key, _size in DECK_SIZES], "new_deck_size", "wide")
        self.option_combos["new_deck_size"] = sizes
        row(group, "Slide size", None, sizes)
        self.default_color_button = QToolButton()
        self.default_color_button.setObjectName("colorSwatch")
        self.default_color_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.default_color_button.setIconSize(QSize(18, 18))
        self.default_color_button.setFixedSize(120, 34)
        self.default_color_button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_caption(self.default_color_button, "setAccessibleName", msg("Default slide color"))
        self.default_color_button.clicked.connect(self.choose_default_slide_color)
        row(group, "Default slide color", None, self.default_color_button)
        self.refresh_default_color_button()
        from app import pro
        from app.graphics import TRANSITIONS
        pick(group, "new_slide_transition", "Transition of new slides",
             [(name, key) for key, name in TRANSITIONS.items() if key not in pro.TRANSITIONS])
        self.option_combos["new_slide_transition"].setMaxVisibleItems(12)

        from app.widgets.panels import text_fonts
        group = section("New text boxes")
        fonts, wanted = QComboBox(), str(self.settings.get("new_text_font") or "Segoe UI")
        for name in dict.fromkeys(["Segoe UI", *text_fonts(), wanted]):
            fonts.addItem(name, name)
        fonts.setCurrentIndex(fonts.findData(wanted))
        fonts.setMaxVisibleItems(12)
        self.option_combos["new_text_font"] = dressed(fonts)
        row(group, "Font", None, fonts)
        heights = QComboBox()
        for size in TEXT_SIZES:
            heights.addItem(str(size), size)
        heights.setCurrentIndex(max(0, heights.findData(self.settings.get("new_text_size", 36))))
        self.option_combos["new_text_size"] = dressed(heights)
        row(group, "Text size", None, heights)

        group = section("While working")
        option(group, "snap_objects", "Snap objects into line while moving them")
        self.shortcuts_check = switch("shortcuts_enabled")
        row(group, "Enable keyboard shortcuts", None, self.shortcuts_check)
        self.spell_check = switch("spell_check")
        row(group, "Spell check", None, self.spell_check)
        pick(group, "recovery_seconds", "Keep a recovery copy every",
             [(msg("{0} sec", 15), 15), (msg("{0} sec", 30), 30), (msg("{0} min", 1), 60), (msg("{0} min", 5), 300)],
             "What you have not saved is brought back from it after a crash.")
        from app.widgets.account_panel import field
        group = section("Comments")
        self.comment_name_field = field("Your name", 40, 220)
        self.comment_name_field.editingFinished.connect(lambda: self.name_commenter(self.comment_name_field.text().strip()))
        self.comment_name_row = row(group, "Your name in comments", None, self.comment_name_field)
        option(group, "notify_mentions", "Tell me when someone mentions me")
        group = section("Ask me first")
        self.confirm_delete_check = switch("confirm_before_delete")
        row(group, "Confirm before deleting", None, self.confirm_delete_check)
        self.confirm_tab_close_check = switch("confirm_close_tab")
        row(group, "Confirm before closing a tab", None, self.confirm_tab_close_check)

        category("show", "launch", "Presenting", "The audience screen and the remote in your hand.")
        group = section()
        self.full_resolution_check = switch("auto_full_resolution")
        row(group, "Full resolution on the presentation screen",
            "When a show starts, a TV or smart board below its own resolution is switched to it, and set back afterwards.",
            self.full_resolution_check)
        option(group, "show_hints", "Slide number and menu hint on the show")
        option(group, "show_board_button", "Whiteboard button on the show")
        option(group, "show_caption_button", "Live captions button on the show")
        pick(group, "hint_seconds", "Buttons disappear after",
             [(msg("{0} sec", 3), 2.6), (msg("{0} sec", 5), 5), (msg("{0} sec", 10), 10), (msg("{0} sec", 30), 30)])
        group = section("Touching the slide")
        option(group, "tap_turns", "A tap or click changes the slide")
        option(group, "tap_left_back", "The left half goes back", "Off, a tap anywhere goes forward.")
        group = section("Ending and sounds")
        option(group, "end_page", "End page after the last slide")
        option(group, "contest_sounds", "Contest sounds")

        self.build_remote_settings(section, row)

        category("video", "film", "Video", "")
        group = section("Exported videos")
        pick(group, "video_quality", "Quality", [("4K (2160p)", "2160"), ("Full HD (1080p)", "1080"), ("HD (720p)", "720")])
        pick(group, "video_seconds", "Seconds per slide", [(str(n), n) for n in (2, 3, 4, 5, 6, 8, 10, 15, 20, 30, 60)])
        self.put_options(save=False, video_seconds=self.settings.get("video_seconds"))
        option(group, "video_motion", "Transitions and animations")
        option(group, "video_music", "Music")

        category("backup", "save", "Backup", "")
        self.build_backup_settings(section, row, button)

        category("about", "info", "About", "The version you have, updates and your privacy.")
        group = section()
        from app.about import release_label
        from updater import VERSION
        line = row(group, "Version", None, button("Check for updates", lambda: self.updater.check()))
        set_caption(line.findChild(QLabel), "setText", msg("Version {0}", release_label(VERSION)))
        row(group, "What Shine Up stores", None, button("Open", self.open_privacy_page))
        row(group, "What's new", None, button("Open", lambda: self.show_whats_new_tab()))
        row(group, "About Shine Up", None, button("Open", self.open_about))
        group = section()
        row(group, "Default settings", None, button("Reset", self.reset_settings))
        self.settings_nothing = localized_widget(QLabel, msg("Nothing here matches. Try another word."))
        self.settings_nothing.setObjectName("settingsHint")
        self.settings_nothing.hide()
        stack.addWidget(self.settings_nothing)

        stack.addStretch(1)
        self.settings_tabs.column.addStretch(1)
        self.settings_status = localized_widget(QLabel, msg('Changes save automatically.'))
        self.settings_status.setObjectName("settingsFooter")
        self.settings_status.setWordWrap(True)
        tabs.addWidget(self.settings_status)
        self.show_settings_part("appearance")

        self.theme_selector.currentIndexChanged.connect(self.on_theme_changed)
        self.language_selector.currentIndexChanged.connect(self.on_language_changed)
        self.startup_selector.currentIndexChanged.connect(self.save_settings)
        self.reopen_last_project_check.toggled.connect(self.save_settings)
        self.animations_check.toggled.connect(self.on_animation_changed)
        self.shortcuts_check.toggled.connect(self.on_shortcuts_changed)
        self.spell_check.toggled.connect(self.on_spell_check_changed)
        self.confirm_delete_check.toggled.connect(self.save_settings)
        self.confirm_tab_close_check.toggled.connect(self.set_confirm_tab_close)
        self.full_resolution_check.toggled.connect(self.save_settings)
        for combo in self.option_combos.values():
            combo.currentIndexChanged.connect(self.on_option_changed)
        return page

    def pick_settings_part(self, key):
        self.settings_search.blockSignals(True)
        self.settings_search.clear()
        self.settings_search.blockSignals(False)
        self.show_settings_part(key)

    def search_settings(self, words):
        """The settings with these words, from every category."""
        from app.icon_library import folded as fold
        wanted = fold(words).split()
        self.end_settings_search()
        if not wanted:
            return self.show_settings_part(self.settings_open)
        found = False
        for tab, part in self.settings_parts.values():
            tab.setAutoExclusive(False)
            tab.setChecked(False)
            tab.setAutoExclusive(True)
            some = False
            for card in part.findChildren(QFrame, "settingsCard"):
                if card.isHidden():
                    continue
                heading = getattr(card, "heading", None)
                about = [tab.text()] + ([heading.text()] if heading is not None else [])
                first = True
                for line in card.findChildren(SettingsRow):
                    if line.isHidden():
                        continue
                    text = fold(" ".join(about + [label.text() for label in line.findChildren(QLabel)]
                                         + [one.text() for one in line.findChildren(QAbstractButton)]))
                    if all(word in text for word in wanted):
                        line.show_divider(not first)
                        first = False
                    else:
                        line.hide()
                        self.settings_put_away.append(line)
                if first:
                    for one in (card, heading):
                        if one is not None:
                            one.hide()
                            self.settings_put_away.append(one)
                else:
                    some = True
            part.setVisible(some)
            found = found or some
        self.settings_nothing.setVisible(not found)
        self.settings_scroll.verticalScrollBar().setValue(0)

    def end_settings_search(self):
        for one in self.__dict__.get("settings_put_away", ()):
            one.show()
        self.settings_put_away = []
        self.settings_nothing.hide()
        for line in self.settings_panel.findChildren(SettingsRow):
            line.show_divider(True)

    def show_settings_part(self, key):
        """Open one category of the settings page."""
        if key not in self.settings_parts:
            return
        self.settings_open = key
        self.end_settings_search()
        for name, (tab, part) in self.settings_parts.items():
            tab.setChecked(name == key)
            part.setVisible(name == key)
        self.settings_tabs.ensureWidgetVisible(self.settings_parts[key][0], 0, 20)
        self.settings_scroll.verticalScrollBar().setValue(0)
        if key == "backup":
            self.refresh_backup_settings()
        if key == "account":
            self.say_account()
        if key == "privacy":
            self.say_privacy()
        if key == "pro":
            self.say_key()
            self.refresh_pro_settings()
        if key == "editing":
            from app.account import account
            self.comment_name_row.setVisible(not account().signed_in)
            self.comment_name_field.setText(self.comment_author())
        if key == "account" and self.isVisible():
            self.refresh_account_settings(ask=True)

    def open_settings_part(self, key):
        self.pick_settings_part(key)
        self.open_settings()

    @staticmethod
    def open_privacy_page():
        from app.core import current_language
        from app.phone_remote import PRIVACY_PAGE
        from app.slide_links import open_address
        open_address(PRIVACY_PAGE.replace("privacy.html", "gizlilik.html") if current_language() == "tr" else PRIVACY_PAGE)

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
        self.reset_remote_keys = reset
        reset_button = self.make_button(msg("Reset"), "remoteReset", reset)
        reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        row(group, "Default keys", "Page Down / Page Up, the arrow keys, B, W and F5 — what most remotes send.",
            reset_button)

        def pressed(name, action):
            if not isValid(self.pages):          # the listener is the application's and outlives this window
                return
            if self.pages.currentWidget() is not self.settings_page or listener.capturing is not None:
                return
            if action:
                set_caption(self.remote_test, "setText", msg("{0} → {1}", display_name(name), msg(labels[action])))
            else:
                set_caption(self.remote_test, "setText", msg("{0} → not assigned", display_name(name)))
        listener.pressed.connect(pressed)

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
        panel = getattr(self, "settings_panel", None)
        if panel is None:
            return
        c = colors_for(self)
        ink, muted, card, edge, control, hover, accent = (
            c["ink"], c["muted"], c["card"], c["line"], c["track"], c["pick"], c["accent"])
        bad, good = ("#b4234a", "#1e7a45") if light else ("#f0a7b4", "#9be3b5")
        link = "#ea3d14" if light else "#f29179"
        chevron = (APP_DIR / "assets" / "ui" / f"chevron-down-{'light' if light else 'dark'}.svg").as_posix()
        sheet = f"""
            QWidget#settingsPanel,QWidget#settingsNav,QWidget#settingsPart,
            QScrollArea#settingsScroll,QWidget#settingsViewport,QWidget#settingsBody {{background:transparent;border:0;}}
            QWidget#settingsPanel QLabel {{background:transparent;color:{ink};}}
            QLabel#settingsTitle {{font-size:18px;font-weight:600;}}
            QWidget#settingsPanel QLabel#settingsLead {{color:{muted};font-size:12px;}}
            QLabel#settingsSectionTitle {{font-size:13px;font-weight:600;}}
            QFrame#settingsCard {{background:{card};border:1px solid {edge};border-radius:3px;}}
            QWidget#settingsRow {{background:transparent;}}
            QFrame#settingsDivider {{background:{edge};border:0;}}
            QWidget#settingsPanel QLabel#settingsNote {{color:{bad};font-size:12px;}}
            QWidget#settingsPanel QLabel#settingsNote[good="true"] {{color:{good};}}
            QWidget#settingsButton,QWidget#settingsDanger,QWidget#remoteReset {{background:{control};color:{ink};
                border:1px solid {edge};border-radius:3px;padding:6px 16px;font-size:12px;font-weight:600;min-height:20px;}}
            QWidget#settingsButton:hover,QWidget#remoteReset:hover,
            QWidget#settingsButton:focus,QWidget#remoteReset:focus {{border:1px solid {c["accent_hi"]};}}
            QWidget#settingsDanger {{background:transparent;color:{bad};}}
            QWidget#settingsDanger:hover,QWidget#settingsDanger:focus {{border:1px solid {bad};}}
            QWidget#settingsDanger:disabled {{color:{muted};}}
            QLabel#settingsLabel {{font-size:13px;font-weight:600;}}
            QWidget#settingsPanel QLabel#settingsHint,
            QWidget#settingsPanel QLabel#settingsFooter {{color:{muted};font-size:11px;}}
            QLabel#settingsFooter {{padding:0 0 4px 13px;}}
            QWidget#settingsPanel QLabel#remoteTest {{color:{link};font-size:12px;font-weight:600;}}
            QPushButton#remoteChip {{background:{control};color:{ink};border:1px solid {edge};border-radius:3px;
                padding:4px 9px;font-size:12px;font-weight:600;min-height:20px;}}
            QPushButton#remoteChip:hover {{border-color:#c0607a;color:#c0607a;}}
            QPushButton#remoteAdd {{background:transparent;color:{link};border:1px dashed {accent};border-radius:3px;
                padding:4px 10px;font-size:12px;font-weight:600;min-height:20px;}}
            QPushButton#remoteAdd[listening="true"] {{background:{accent};color:white;border-style:solid;}}
            QLineEdit#settingsField {{background:{control};color:{ink};border:1px solid {edge};border-radius:3px;padding:0 9px;
                font-size:13px;selection-background-color:{accent};selection-color:white;}}
            QLineEdit#settingsField:hover,QLineEdit#settingsField:focus {{border:1px solid {c["accent_hi"]};}}
            QListWidget#settingsList {{background:{control};color:{ink};border:1px solid {edge};border-radius:3px;padding:4px;outline:0;
                font-size:12px;}}
            QListWidget#settingsList::item {{padding:6px;border-radius:3px;}}
            QListWidget#settingsList::item:selected {{background:{hover};color:{ink};}}
            QProgressBar {{background:{control};border:0;border-radius:3px;}}
            QProgressBar::chunk {{background:{accent};border-radius:3px;}}
            QLineEdit#settingsSearch {{background:{control};color:{ink};border:1px solid {edge};border-radius:3px;padding:0 9px;
                font-size:12px;selection-background-color:{accent};selection-color:white;}}
            QLineEdit#settingsSearch:hover,QLineEdit#settingsSearch:focus {{border:1px solid {c["accent_hi"]};}}
            QComboBox {{background:{control};color:{ink};border:1px solid {edge};border-radius:3px;padding:4px 10px;font-size:12px;}}
            QComboBox:hover,QComboBox:focus {{border-color:{c["accent_hi"]};}}
            QComboBox::drop-down {{border:0;width:26px;background:transparent;}}
            QComboBox::down-arrow {{image:url({chevron});width:12px;height:12px;margin-right:8px;}}
            QComboBox QAbstractItemView {{background:{card};color:{ink};border:1px solid {edge};outline:0;
                selection-background-color:{accent};selection-color:white;}}
            QToolButton#colorSwatch {{background:{control};color:{ink};border-radius:3px;padding:4px 10px;font-size:12px;}}
            QToolButton#colorSwatch:hover {{background:{hover};}}
            QScrollBar:vertical {{background:transparent;width:8px;margin:2px;}}
            QScrollBar::handle:vertical {{background:{edge};border-radius:3px;min-height:30px;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;height:0;}}
        """
        panel.setStyleSheet(self.borderless_buttons(sheet))
        for toggle in panel.findChildren(ToggleSwitch) + panel.findChildren(SettingsTab):
            toggle.update()

    def leave_settings(self):
        """To where the settings were opened from: a page, or an open presentation; home, when that one is closed."""
        page, tab = self.settings_from or (None, "__home__")
        if tab != "__home__":
            tabs = self.workspace_tabs
            spot = next((n for n in range(tabs.count()) if tabs.tabData(n) == tab), 0)
            if spot:
                tabs.setCurrentIndex(spot)
                return
            page = None
        if page is None or page is self.create_page:
            self.open_workspace_home()
        else:
            self.pages.setCurrentWidget(page)

    def open_settings(self):
        if self.pages.currentWidget() is not self.settings_page:
            self.settings_from = self.pages.currentWidget(), self._active_workspace_tab_data
        self.pages.setCurrentWidget(self.settings_page)
