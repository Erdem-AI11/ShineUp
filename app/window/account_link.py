"""The window's side of the account: the round account button at the top, settings that follow
the account, and backing a presentation up after it is saved."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QLabel, QMessageBox, QToolButton

from app.core import localized_widget, msg, set_caption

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
        from app.account_dialog import avatar_pixmap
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

    def open_account(self):
        from app.account_dialog import AccountDialog
        dialog = AccountDialog(self)
        dialog.exec()
        dialog.deleteLater()
        self.refresh_account_button()

    # ----- Settings → Account ----------------------------------------------------------------------------
    def build_account_settings(self, section, row, button, add):
        """Who is signed in, what the account carries along, and leaving it (deleting it comes last)."""
        from app.widgets.common import ToggleSwitch
        group = section()
        row(group, "You are not signed in", "Shine Up works fully without an account.",
            button("Sign in", self.open_account))
        self.account_out_card = group.parentWidget()
        group = section()
        self.account_in_row = row(group, "Account", "Your name and picture, your plan and your presentations in the cloud.",
                                  button("Open my account", self.open_account))
        self.account_name = self.account_in_row.findChild(QLabel)
        self.account_rows = [group.parentWidget()]
        group = section("On every computer")
        self.account_rows.append(group.parentWidget())
        self.sync_settings_check = ToggleSwitch()
        self.sync_settings_check.setChecked(bool(self.settings.get("account_sync_settings", True)))
        self.sync_settings_check.toggled.connect(self.set_account_sync)
        row(group, "Carry my settings to my other computers", "Theme, language, shortcuts and remote keys.",
            self.sync_settings_check)
        self.auto_backup_check = ToggleSwitch()
        self.auto_backup_check.setChecked(bool(self.settings.get("account_auto_backup", False)))
        self.auto_backup_check.toggled.connect(self.set_auto_backup)
        self.auto_backup_row = row(group, "Back up my presentations automatically when I save",
                                   "They go to your own space in the cloud a moment after you save.", self.auto_backup_check)
        self.auto_backup_row.setVisible(self.auto_backup_check.isChecked())

        group = section("Leaving")
        self.account_rows.append(group.parentWidget())
        row(group, "Sign out", "On this computer only. Your account and your presentations stay.", button("Sign out", self.sign_out_account))
        self.delete_account_button = button("Delete account", self.delete_account, "settingsDanger")
        row(group, "Delete account", "Your profile, settings and everything in the cloud are removed for good. Presentations on this computer stay.",
            self.delete_account_button)
        self.account_note = localized_widget(QLabel, "")
        self.account_note.setObjectName("settingsNote")
        self.account_note.setWordWrap(True)
        self.account_note.hide()
        add(self.account_note)
        self.refresh_account_settings()

    def refresh_account_settings(self, ask_plan=False):
        from app.account import account, run_async
        if getattr(self, "account_note", None) is None:
            return
        me = account()
        self.account_out_card.setVisible(not me.signed_in)
        for part in self.account_rows:
            part.setVisible(me.signed_in)
            if part.heading is not None:
                part.heading.setVisible(me.signed_in)
        if me.signed_in:
            name = getattr(self, "_account_profile", {}).get("display_name")
            set_caption(self.account_name, "setText", f"{name} \u00b7 {me.email}" if name else me.email)
            if ask_plan:
                run_async(self, me.plan, self._got_plan, lambda _text: None)

    def _got_plan(self, plan):
        """Automatic backup comes with Pro once that is on sale."""
        from app import pro
        self.auto_backup_row.setVisible(not pro.ENFORCED or plan is None or plan["plan"] == "pro")

    def say_account(self, text="", good=False):
        self.account_note.setProperty("good", "true" if good else "false")
        self.account_note.style().unpolish(self.account_note)
        self.account_note.style().polish(self.account_note)
        set_caption(self.account_note, "setText", msg(text) if text else "")
        self.account_note.setVisible(bool(text))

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
        self.say_account("You are signed out.", True)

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
            self.say_account("Your account was deleted.", True)

        def failed(text):
            self.delete_account_button.setEnabled(True)
            self.say_account(text)
        run_async(self, account().delete_account, gone, failed)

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
            for key, name in checks:
                box = getattr(self, name, None)
                if key in changes and box is not None:
                    box.setChecked(bool(changes[key]))
            self.save_settings()
            if "theme_mode" in changes:
                self.apply_theme()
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
