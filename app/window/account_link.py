"""The window's side of the account: the round account button at the top, settings that follow
the account, and backing a presentation up after it is saved."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QToolButton

from app.core import msg, set_caption

BACKUP_DELAY_MS = 20000      # a quiet moment after saving, so several saves make one upload


class AccountMixin:
    def build_account_button(self, row):
        from app.account import signals
        self.account_button = QToolButton()
        self.account_button.setObjectName("accountButton")
        self.account_button.setFixedSize(34, 32)
        self.account_button.setIconSize(QSize(24, 24))
        self.account_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.account_button.setStyleSheet("QToolButton#accountButton {background:transparent;border:0;border-radius:16px;}"
                                          " QToolButton#accountButton:hover {background:rgba(150,130,200,60);}")
        self.account_button.clicked.connect(self.open_account)
        row.addWidget(self.account_button)
        from app.account import ACCOUNTS_ENABLED
        self.account_button.setVisible(ACCOUNTS_ENABLED)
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
        self.refresh_account_button()
        QTimer.singleShot(2500, self.account_start)

    def account_start(self):
        """Signed in from an earlier run: pick up the profile picture and newer settings."""
        from app.account import ACCOUNTS_ENABLED, account, run_async
        if not ACCOUNTS_ENABLED or not account().signed_in:
            return
        run_async(self, account().profile, self._got_profile, lambda _text: None)
        if self.settings.get("account_sync_settings", True):
            self.account_pull_settings()

    def _got_profile(self, profile):
        self._account_profile = profile or {}
        self.refresh_account_button(fetch=False)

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
            button.setIcon(QIcon(self.signed_out_icon()))
            set_caption(button, "setToolTip", msg("Sign in to Shine Up"))
        set_caption(button, "setAccessibleName", msg("Shine Up account"))

    @staticmethod
    def signed_out_icon():
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
        pix = QPixmap(48, 48)
        pix.setDevicePixelRatio(2)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#9C94B0"), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(1, 1, 22, 22))
        p.drawEllipse(QRectF(8.2, 5.5, 7.6, 7.6))
        body = QPainterPath()
        body.moveTo(5, 19.5)
        body.cubicTo(6.5, 15, 17.5, 15, 19, 19.5)
        p.drawPath(body)
        p.end()
        return pix

    def open_account(self):
        from app.account_dialog import AccountDialog
        dialog = AccountDialog(self)
        dialog.exec()
        dialog.deleteLater()
        self.refresh_account_button()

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
                      ("confirm_close_tab", "confirm_tab_close_check"))
            for key, name in checks:
                box = getattr(self, name, None)
                if key in changes and box is not None:
                    box.setChecked(bool(changes[key]))
            if "ui_scale" in changes and getattr(self, "scale_slider", None) is not None:
                self.scale_slider.setValue(int(changes["ui_scale"]))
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
        if not account().signed_in or not self.settings.get("account_auto_backup", True) or folder is None:
            return
        self._backup_queue.add(str(Path(folder)))
        self.backup_timer.start()

    def run_cloud_backup(self):
        from app.account import account, run_async
        folders, self._backup_queue = list(self._backup_queue), set()
        if not folders or not account().signed_in:
            return

        def job():
            for folder in folders:
                if (Path(folder) / "project.json").is_file():
                    account().back_up(folder)
        run_async(self, job, None, lambda _text: None)
