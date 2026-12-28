"""Settings page, theme and language application, shortcut preference."""
import json
import re

from PySide6.QtCore import QObject, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.color_pick import color_dialog, get_color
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
from app.import_dialogs import colors_for
from app.widgets.common import FrostedSidebar, ImageView, InlineTextEdit, ProjectorWindow, ToggleSwitch
from app.widgets.canvas import SlideCanvas
from app.widgets.settings_panel import SettingsPanel, SettingsRow, SettingsTab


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
        defaults = {
            "reopen_last_project": True, "theme_mode": "system", "language": "tr",
            "startup_page": "home", "animations_enabled": True,
            "shortcuts_enabled": True, "confirm_before_delete": True, "confirm_close_tab": True,
            "default_slide_color": "#FFFFFF", "auto_full_resolution": True, "spell_check": True,
        }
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
        if studio is not None and any(studio.isAncestorOf(widget) for widget in unsettled):
            return self.apply_theme()      # the editor styles its parts together
        for widget in unsettled:
            fresh=widget.property("sparkleLightTheme")!=light
            self._theme_widget(widget,light)
            cleaned=self.borderless_buttons(widget.styleSheet())
            if cleaned!=widget.styleSheet():
                widget.setStyleSheet(cleaned)
            elif fresh and widget.testAttribute(Qt.WidgetAttribute.WA_WState_Polished):
                # A parent's [sparkleLightTheme] rules must see the new widget's theme.
                widget.style().unpolish(widget)
                widget.style().polish(widget)
                widget.update()
        self._settle(unsettled)
        if unsettled and hasattr(self,"nav_bar"):
            self.refresh_header_icons()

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
            widget.style().unpolish(widget)
            widget.style().polish(widget)
            widget.update()
        widget.setProperty("_sparkleAppliedStyleSheet",themed)

    def apply_theme(self):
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
                "startup_page":self.startup_selector.currentData(),
                "reopen_last_project":self.reopen_last_project_check.isChecked(),
                "animations_enabled":self.animations_check.isChecked(),
                "shortcuts_enabled":self.shortcuts_check.isChecked(),
                "spell_check":bool(self.spell_check.isChecked()),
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

    def on_spell_check_changed(self, enabled):
        from PySide6.QtWidgets import QPlainTextEdit, QTextEdit
        from app import spelling
        self.settings["spell_check"] = bool(enabled)
        spelling.set_enabled(enabled, self.findChildren(QTextEdit) + self.findChildren(QPlainTextEdit))
        self.save_settings()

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
        scroll.setWidget(body)
        sides.addWidget(scroll, 1)
        self.settings_parts = {}
        column = None

        def category(key, icon, title, lead):
            """Start a category: its name on the left, its heading on the right."""
            nonlocal column
            tab = SettingsTab(icon)
            set_caption(tab, "setText", msg(title))
            tab.clicked.connect(lambda: self.show_settings_part(key))
            tabs.addWidget(tab)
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

        from app.account import ACCOUNTS_ENABLED
        if ACCOUNTS_ENABLED:
            category("account", "user", "Account", "Your sign-in, and what follows you to your other computers.")
            self.build_account_settings(section, row, button, lambda widget: column.addWidget(widget))

        category("appearance", "contrast", "Appearance", "How Shine Up looks on this computer.")
        group = section()
        self.theme_selector = choice(QComboBox(), [("Dark", "dark"), ("Light", "light"), ("Use device setting", "system")],
                                     "theme_mode", "system")
        row(group, "App theme", None, self.theme_selector)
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

        category("startup", "power", "Startup", "What you see when Shine Up opens.")
        group = section()
        self.startup_selector = choice(QComboBox(), [("Home", "home"), ("All slides", "all_slides"), ("Launch Slide", "live_control")],
                                       "startup_page", "home")
        row(group, "Startup page", None, self.startup_selector)
        self.reopen_last_project_check = switch("reopen_last_project")
        row(group, "Open last presentation at startup", None, self.reopen_last_project_check)

        category("editing", "pencil", "Editing", "How you work while preparing a presentation.")
        group = section()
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

        self.shortcuts_check = switch("shortcuts_enabled")
        row(group, "Enable keyboard shortcuts", None, self.shortcuts_check)
        self.spell_check = switch("spell_check")
        row(group, "Spell check", None, self.spell_check)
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

        self.build_remote_settings(section, row)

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

        stack.addStretch(1)
        tabs.addStretch(1)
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
        return page

    def show_settings_part(self, key):
        """Open one category of the settings page."""
        if key not in self.settings_parts:
            return
        for name, (tab, part) in self.settings_parts.items():
            tab.setChecked(name == key)
            part.setVisible(name == key)
        self.settings_scroll.verticalScrollBar().setValue(0)
        if key == "backup":
            self.refresh_backup_settings()
        if key == "account":
            self.say_account()
            self.refresh_account_settings(ask_plan=True)

    def open_settings_part(self, key):
        self.show_settings_part(key)
        self.open_settings()

    @staticmethod
    def open_privacy_page():
        from app.phone_remote import PRIVACY_PAGE
        from app.slide_links import open_address
        open_address(PRIVACY_PAGE)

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
