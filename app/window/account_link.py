"""The window's side of the account: the round account button at the top, settings that follow
the account, and backing a presentation up after it is saved."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QMessageBox, QToolButton, QWidget

from app.core import msg, set_caption

BACKUP_DELAY_MS = 20000      # a quiet moment after saving, so several saves make one upload
PLAN_EVERY_MS = 6 * 3600 * 1000


class AccountMixin:
    def build_account_button(self):
        from app.account import signals
        self.account_button = QToolButton()
        self.account_button.setObjectName("accountButton")
        self.account_button.setFixedSize(40, 40)
        self.account_button.setIconSize(QSize(26, 26))
        self.account_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.account_button.setStyleSheet("QToolButton#accountButton {background:transparent;border:0;}")
        self.account_button.clicked.connect(self.open_account)
        from app.account import ACCOUNTS_ENABLED
        self.account_button.setProperty("absent", not ACCOUNTS_ENABLED)
        self.nav_bar.add_left(self.account_button)
        self._account_profile = {}
        self._backup_queue = set()
        self.backup_timer = QTimer(self)
        self.backup_timer.setSingleShot(True)
        self.backup_timer.setInterval(BACKUP_DELAY_MS)
        self.backup_timer.timeout.connect(self.run_cloud_backup)
        self.settings_push_timer = QTimer(self)
        self.settings_push_timer.setSingleShot(True)
        self.settings_push_timer.setInterval(4000)
        self.settings_push_timer.timeout.connect(self.account_push_settings)
        signals.changed.connect(self.refresh_account_button)
        signals.changed.connect(self.refresh_account_settings)
        signals.changed.connect(lambda: self.refresh_pro_status() if hasattr(self, "pro_page") else None)
        self.refresh_account_button()
        QTimer.singleShot(2500, self.account_start)
        self.plan_timer = QTimer(self)                    # a window left open for days asks again
        self.plan_timer.timeout.connect(self.refresh_pro_status)
        self.plan_timer.start(PLAN_EVERY_MS)

    def account_start(self):
        """Signed in from an earlier run: pick up the profile picture and newer settings."""
        from app.account import ACCOUNTS_ENABLED, account, run_async
        if not ACCOUNTS_ENABLED or not account().signed_in:
            return
        run_async(self, account().profile, self._got_profile, lambda _text: None)
        self.refresh_pro_status()
        if self.settings.get("account_sync_settings", True):
            self.account_pull_settings()

    def _got_profile(self, profile):
        self._account_profile = profile or {}
        self.refresh_account_button(fetch=False)
        self.refresh_account_settings()

    def refresh_account_button(self, fetch=True):
        from app.account import account, run_async
        from app.widgets.account_panel import avatar_pixmap
        button = getattr(self, "account_button", None)
        if button is None:
            return
        me = account()
        if me.signed_in:
            name = self._account_profile.get("display_name") or me.email
            button.setIcon(QIcon(avatar_pixmap(name, self._account_profile.get("avatar"), 24)))
            button.setToolTip(f"{name}\n{me.email}")
            if fetch:
                run_async(self, me.profile, self._got_profile, lambda _text: None)
        else:
            self._account_profile = {}
            button.setIcon(QIcon(self.signed_out_icon(getattr(self, "_theme_is_light", True))))
            set_caption(button, "setToolTip", msg("Sign in to Shine Up"))
        set_caption(button, "setAccessibleName", msg("Shine Up account"))

    @staticmethod
    def signed_out_icon(light):
        """The bar's person symbol, in the same soft duotone as the other symbols, drawn at 3x so it stays sharp."""
        from PySide6.QtGui import QPainter, QPixmap
        from app.widgets.rail_icons import paint_symbol
        pix = QPixmap(78, 78)
        pix.setDevicePixelRatio(3)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        paint_symbol(p, "person", 0, 0, bool(light))
        p.end()
        return pix

    def open_account(self, then=None):
        """Settings → Account. `then` is called once someone has signed in there, back where they came from."""
        from app.account import ACCOUNTS_ENABLED
        if ACCOUNTS_ENABLED:
            self._after_sign_in = then or None       # a button's own click brings False
            self.open_settings_part("account")

    # ----- Settings → Account ----------------------------------------------------------------------------
    def build_account_settings(self, section, row, button, option, add):
        """Signing in; and once signed in, who it is, the cloud, what follows the account, and leaving it."""
        from app.widgets.account_panel import CloudPart, Profile, SignIn, field, words
        from app.widgets.common import ToggleSwitch
        self.account_note = words("", "settingsNote")          # at the top, where it is seen
        self.account_note.hide()
        add(self.account_note)
        self.sign_in = SignIn(button)
        self.sign_in.signed_in.connect(self.just_signed_in)
        add(self.sign_in)
        self.account_cards = []

        def card(title=None):
            group = section(title)
            self.account_cards.append(group.parentWidget())
            return group
        group = card()
        self.account_profile = Profile(button, self.say_account)
        group.addWidget(self.account_profile)
        line = row(group, "Signed in with", " ", QLabel())
        self.account_way = line.findChildren(QLabel)[1]
        line = row(group, "Account made on", " ", QLabel())
        self.account_since = line.findChildren(QLabel)[1]

        group = card("On every computer")
        self.sync_settings_check = ToggleSwitch()
        self.sync_settings_check.setChecked(bool(self.settings.get("account_sync_settings", True)))
        self.sync_settings_check.toggled.connect(self.set_account_sync)
        row(group, "Carry my settings to my other computers", "Theme, language, shortcuts and remote keys.",
            self.sync_settings_check)

        group = card("Cloud")
        self.cloud_card = group.parentWidget()
        self.cloud_part = CloudPart(self, button, self.say_account)
        group.addWidget(self.cloud_part)
        self.auto_backup_check = ToggleSwitch()
        self.auto_backup_check.setChecked(bool(self.settings.get("account_auto_backup", False)))
        self.auto_backup_check.toggled.connect(self.set_auto_backup)
        self.auto_backup_row = row(group, "Back up my presentations automatically when I save",
                                   "They go to your own space in the cloud a moment after you save.", self.auto_backup_check)

        group = card("Shared with me")
        holder = QWidget()
        holder.setObjectName("settingsRow")
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        self.share_code = field("Share code", 24, 160)
        self.share_code.returnPressed.connect(self.open_shared_code)
        line.addWidget(self.share_code)
        line.addWidget(button("Open", self.open_shared_code))
        row(group, "Open a shared presentation", None, holder)

        group = card("Security")
        option(group, "sign_out_at_close", "Sign out when Shine Up closes", "For a computer that others use too.")
        row(group, "Sign out", "On this computer only. Your account and your presentations stay.",
            button("Sign out", self.sign_out_account))
        self.everywhere_button = button("Sign out everywhere", self.sign_out_everywhere)
        row(group, "Sign out on all computers", None, self.everywhere_button)
        self.delete_account_button = button("Delete account", self.delete_account, "settingsDanger")
        row(group, "Delete account", "Your profile, settings and everything in the cloud are removed for good. Presentations on this computer stay.",
            self.delete_account_button)
        self._account_plan = None
        self.refresh_account_settings()

    def refresh_account_settings(self, ask=False):
        """The right face of the account's settings; with `ask`, also what only the server knows."""
        from app.account import account, run_async
        from app.widgets.account_panel import day_text
        if getattr(self, "account_note", None) is None:
            return
        me = account()
        if self.sign_in.isHidden() != me.signed_in:
            # The cards change places; for a moment they stood squeezed into the old height. Drawn once that is over.
            body = self.settings_scroll.widget()
            body.setUpdatesEnabled(False)
            QTimer.singleShot(60, body, lambda: body.setUpdatesEnabled(True))
        self.sign_in.setVisible(not me.signed_in)
        for part in self.account_cards:
            part.setVisible(me.signed_in)
            if part.heading is not None:
                part.heading.setVisible(me.signed_in)
        if getattr(self, "my_data_row", None) is not None:
            self.my_data_row.setVisible(me.signed_in)
        if not me.signed_in:
            self._account_plan = None
            if ask:
                self.sign_in.open()
            return
        self.account_profile.show_facts(getattr(self, "_account_profile", {}))
        ways = {"google": "Google", "azure": "Microsoft"}
        way = (me.user.get("app_metadata") or {}).get("provider")
        set_caption(self.account_way, "setText", ways.get(way) or msg("A code by email"))
        set_caption(self.account_since, "setText", day_text(me.user.get("created_at", "")))
        self.show_cloud()
        if ask:
            asked = me.user_id
            self._plan_question = question = getattr(self, "_plan_question", 0) + 1

            def got(answer):
                if account().user_id == asked and question == self._plan_question:     # an older answer may come later
                    self._account_plan = answer
                    self.show_cloud()
            run_async(self, lambda: (me.plan(), me.cloud_projects()), got,
                      lambda text: self.say_account(text) if account().user_id == asked else None)   # signed out meanwhile

    def show_cloud(self):
        """The cloud is part of Pro; what is still there after Pro ended can always be fetched or removed."""
        from app import pro
        plan, rows = self._account_plan or (None, [])
        mine = pro.allowed() or (plan or {}).get("plan") == "pro"
        shown = mine or bool(rows)
        for part in (self.cloud_card, self.cloud_card.heading):
            part.setVisible(shown)
        self.auto_backup_row.setVisible(mine)
        self.cloud_part.fill(plan, rows, mine)

    def say_account(self, text="", good=False):
        from app.widgets.account_panel import show_note
        show_note(self.account_note, text, good)
        if text and self.settings_open == "account":
            self.settings_scroll.verticalScrollBar().setValue(0)

    def just_signed_in(self):
        from app.account import signals
        self.say_account()
        signals.changed.emit()
        self.refresh_account_settings(ask=True)
        if self.settings.get("account_sync_settings", True):
            self.account_pull_settings()
        then, self._after_sign_in = self.__dict__.get("_after_sign_in"), None
        if then is not None and self.pages.currentWidget() is self.settings_page:
            self.leave_settings()
            QTimer.singleShot(0, self, then)

    def open_shared_code(self):
        from app.account import account, run_async
        code = self.share_code.text().strip()
        if len(code) < 6:
            self.say_account("Enter the share code you were given.")
            return

        def opened(folder):
            self.share_code.clear()
            self.open_home_project(Path(folder))
        self.say_account()
        run_async(self, lambda: account().open_shared(code, self.projects_dir), opened, self.say_account)

    def set_account_sync(self, on):
        self.settings["account_sync_settings"] = bool(on)
        self.save_settings()
        if on:
            self.account_push_settings()

    def set_auto_backup(self, on):
        self.settings["account_auto_backup"] = bool(on)
        self.save_settings()

    def sign_out_account(self):
        from app.account import account, signals
        account().sign_out()
        signals.changed.emit()
        self.refresh_account_settings(ask=True)
        self.say_account("You are signed out.", True)

    def sign_out_everywhere(self):
        from app.account import account, run_async, signals
        self.say_account()
        self.everywhere_button.setEnabled(False)

        def over(text, good=False):
            self.everywhere_button.setEnabled(True)
            if good:
                signals.changed.emit()
                self.refresh_account_settings(ask=True)
            self.say_account(text, good)
        run_async(self, account().sign_out_everywhere, lambda _: over("You are signed out on all computers.", True), over)

    def sign_out_at_close(self):
        """The last window closes on a computer that others use too."""
        from app.account import account
        if self.settings.get("sign_out_at_close", False) and account().signed_in and not any(
                widget is not self and isinstance(widget, AccountMixin) and widget.isVisible()
                for widget in QApplication.topLevelWidgets()):
            account().sign_out(wait=2)

    def delete_account(self):
        from app.account import account, run_async, signals
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        if QMessageBox.question(self, str(msg("Delete account")), str(msg(
                "Delete your Shine Up account? Your profile, settings and every presentation in the cloud are removed for good. Presentations on this computer stay.")),
                yes | no, no) != yes:
            return
        self.say_account()
        self.delete_account_button.setEnabled(False)

        def gone(_result):
            self.delete_account_button.setEnabled(True)
            signals.changed.emit()
            self.refresh_account_settings(ask=True)
            self.say_account("Your account was deleted.", True)

        def failed(text):
            self.delete_account_button.setEnabled(True)
            self.say_account(text)
        run_async(self, account().delete_account, gone, failed)

    # ----- Settings → Privacy ----------------------------------------------------------------------------
    def build_privacy_settings(self, section, row, button, option):
        from app.account import ACCOUNTS_ENABLED
        from app.widgets.account_panel import save_my_data
        group = section("On this computer")
        option(group, "home_recent_list", "Show my presentations on the home page")
        option(group, "keep_contest_results", "Keep contest results", "Nicknames, answers and points, on this computer only.")
        group = section("While presenting")
        option(group, "phone_notes", "Send my notes to the phone remote")
        option(group, "open_links", "Open web addresses on slides")
        group = section("My data")
        row(group, "What Shine Up stores", None, button("Open", self.open_privacy_page))
        self.my_data_row = None
        if ACCOUNTS_ENABLED:
            self.my_data_row = row(group, "Download my data", "What your account stores, as one file.",
                                   button("Download", lambda: save_my_data(self, self.say_privacy)))
        from app.widgets.account_panel import words
        self.privacy_note = words("", "settingsNote")
        self.privacy_note.setContentsMargins(18, 0, 18, 10)
        self.privacy_note.hide()
        group.addWidget(self.privacy_note)

    def say_privacy(self, text="", good=False):
        from app.widgets.account_panel import show_note
        show_note(self.privacy_note, text, good)

    # ----- Settings → Shine Up Pro -----------------------------------------------------------------------
    def build_pro_settings(self, section, row, button):
        """Whether Pro is open here, and the place to paste a key code (app/pro_key.py)."""
        from app import pro
        from app.widgets.account_panel import field, words
        group = section()
        line = row(group, "Shine Up Pro", " ", button("See what it brings", self.open_pro))
        self.pro_words = line.findChildren(QLabel)[1]
        holder = QWidget()
        holder.setObjectName("settingsRow")
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        self.key_field = field("Paste your key code", 400, 240)
        self.key_field.returnPressed.connect(self.use_key_code)
        self.key_field.textChanged.connect(self.key_code_typed)
        self.key_button = button("Paste", self.use_key_code)
        line.addWidget(self.key_field)
        line.addWidget(self.key_button)
        self.key_row = row(group, "Key code", None, holder)
        self.key_kept_row = row(group, "Key code", " ", button("Remove", self.remove_key_code))
        self.key_words = self.key_kept_row.findChildren(QLabel)[1]
        self.key_note = words("", "settingsNote")
        self.key_note.setContentsMargins(18, 0, 18, 12)
        self.key_note.hide()
        group.addWidget(self.key_note)
        maker = pro.part("key_maker") if pro.can_try() else None
        if maker is not None and maker.ready():                # only on the computer that holds the signing key
            row(group, *maker.WORDS, button(maker.BUTTON, lambda: maker.open_window(self)))
        self.refresh_pro_settings()

    def refresh_pro_settings(self):
        from app import pro_key
        from app.widgets.account_panel import day_text
        if getattr(self, "key_field", None) is None:
            return
        state, code = self.pro_status(), pro_key.kept()
        until = day_text(state["until"]) if state["until"] else ""
        if state.get("key"):
            text = msg("Open on this computer with your key code until {0}.", until) if until else msg("Open on this computer with your key code.")
        elif state["is_pro"]:
            text = msg("Your account has Pro until {0}.", until) if until else msg("Your account has Pro, with no end date.")
        else:
            text = msg("Not open on this computer.")
        set_caption(self.pro_words, "setText", text)
        self.key_row.setVisible(not code)
        self.key_kept_row.setVisible(bool(code))
        if code:
            wrong = pro_key.problem(code)
            set_caption(self.key_words, "setText", msg(wrong) if wrong else msg("Ends in {0}", code[-4:].upper()))

    def key_code_typed(self, text):
        """A whole code opens Pro at once, however it got into the field."""
        from app import pro_key
        set_caption(self.key_button, "setText", msg("Open Pro" if text.strip() else "Paste"))
        self.say_key()
        if text.strip() and pro_key.problem(text) is None:
            self.use_key_code()

    def use_key_code(self):
        from app import pro_key
        code = self.key_field.text()
        if not code.strip():
            code = QApplication.clipboard().text().strip()[:400]
            if pro_key.problem(code) is not None:
                self.key_field.setFocus()
                self.say_key(pro_key.problem(code))
                return
        wrong = pro_key.accept(code)
        if wrong:
            self.say_key(wrong)
            return
        self.key_field.blockSignals(True)
        self.key_field.clear()
        self.key_field.blockSignals(False)
        set_caption(self.key_button, "setText", msg("Paste"))
        self.tell_pro_windows()
        self.say_key("Shine Up Pro is open on this computer.", True)

    def remove_key_code(self):
        from app import pro_key

        def remove():
            try:
                pro_key.forget()
            except OSError as error:
                self.say_key(str(error))
                return
            self.tell_pro_windows()
            self.say_key()
        self.confirm_library_action(msg("Remove the key code from this computer? Shine Up Pro closes here until you paste it again."), remove)

    @staticmethod
    def tell_pro_windows():
        for window in QApplication.topLevelWidgets():
            if isinstance(window, AccountMixin) and hasattr(window, "pro_page"):
                window.set_pro_state(window.pro_state)
                window.show_cloud() if getattr(window, "account_note", None) is not None else None

    def say_key(self, text="", good=False):
        from app.widgets.account_panel import show_note
        show_note(self.key_note, text, good)

    # ----- settings that follow the account ------------------------------------------------------------
    def account_push_settings(self):
        from app.account import account, run_async
        if account().signed_in and self.settings.get("account_sync_settings", True):
            settings = dict(self.settings)
            run_async(self, lambda: account().push_settings(settings), None, lambda _text: None)

    def schedule_settings_push(self):
        timer = getattr(self, "settings_push_timer", None)
        if timer is not None and not getattr(self, "_applying_remote_settings", False):
            timer.start()

    def account_pull_settings(self):
        from app.account import account, run_async
        if account().signed_in:
            run_async(self, account().pull_settings, self.apply_remote_settings, lambda _text: None)

    def apply_remote_settings(self, remote):
        from app.account import SYNCED_SETTINGS
        if not remote:
            self.account_push_settings()      # first computer of this account: its settings become the account's
            return
        changes = {key: remote[key] for key in SYNCED_SETTINGS if key in remote and remote[key] != self.settings.get(key)}
        if not changes:
            return
        self._applying_remote_settings = True
        try:
            self.settings.update(changes)
            controls = (("theme_mode", "theme_selector"), ("language", "language_selector"),
                        ("startup_page", "startup_selector"))
            for key, name in controls:
                combo = getattr(self, name, None)
                if key in changes and combo is not None:
                    index = combo.findData(changes[key])
                    if index >= 0:
                        combo.setCurrentIndex(index)
            checks = (("reopen_last_project", "reopen_last_project_check"), ("animations_enabled", "animations_check"),
                      ("shortcuts_enabled", "shortcuts_check"), ("confirm_before_delete", "confirm_delete_check"),
                      ("confirm_close_tab", "confirm_tab_close_check"), ("spell_check", "spell_check"))
            for key in SYNCED_SETTINGS:
                toggle, combo = self.option_switches.get(key), self.option_combos.get(key)
                if key in changes and toggle is not None:
                    toggle.setChecked(bool(changes[key]))
                elif key in changes and combo is not None and combo.findData(changes[key]) >= 0:
                    combo.setCurrentIndex(combo.findData(changes[key]))
            for key, name in checks:
                box = getattr(self, name, None)
                if key in changes and box is not None:
                    box.setChecked(bool(changes[key]))
            self.save_settings()
            if "theme_mode" in changes:
                self.follow_device_theme()
            if "language" in changes:
                self.apply_language()
        finally:
            self._applying_remote_settings = False

    # ----- backing up after a save ----------------------------------------------------------------------
    def schedule_cloud_backup(self, folder):
        from app.account import account
        if not account().signed_in or not self.settings.get("account_auto_backup", False) or folder is None:
            return
        self._backup_queue.add(str(Path(folder)))
        self.backup_timer.start()

    def run_cloud_backup(self):
        from app.account import PlanError, account, run_async
        folders, self._backup_queue = list(self._backup_queue), set()
        if not folders or not account().signed_in:
            return

        def job():
            problem = ""
            for folder in folders:
                if (Path(folder) / "project.json").is_file():
                    try:
                        account().back_up(folder)
                    except PlanError as error:
                        problem = str(error)
            return problem
        run_async(self, job, self._backup_went, lambda _text: None)

    def _backup_went(self, problem):
        """Pro ended or the cloud is full: say once that saving no longer makes a backup."""
        if problem and problem != getattr(self, "_backup_problem", ""):
            self.notify("warning", msg("Automatic backup has stopped"), msg(problem), "account")
        self._backup_problem = problem
