"""The notification bell on every Shine Up window, and what each notification opens."""
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from app.core import msg
from app.widgets.notifications import NotificationLayer, store


def release_time(asset):
    """The moment GitHub published the release, as a timestamp (None when it is not known)."""
    from datetime import datetime
    text = str((asset or {}).get("published_at") or "")
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() if text else None
    except ValueError:
        return None

class NotificationsMixin:
    def build_notifications(self):
        self.notifications = NotificationLayer(self, self.run_notification)
        store().posted.connect(self.notification_posted)
        self.refresh_notification_visibility()
        QTimer.singleShot(3500, self.announce_installed_version)
        QTimer.singleShot(2500, lambda: store().announce_unseen() if self.notification_host() is self else None)

    def announce_installed_version(self):
        """The first start of a new version says so once, with a link to what changed."""
        import sys
        from updater import REPOSITORY, VERSION, shown_version
        if not getattr(sys, "frozen", False) or self.notification_host() is not self:
            return
        self.notify("update", msg("Shine Up {0} is installed", shown_version(VERSION)),
                    msg("New: music in every show, a bigger playlist, and notifications. Click to see everything."),
                    "url", {"url": f"https://github.com/{REPOSITORY}/releases/tag/v{VERSION}"},
                    key=f"installed:{VERSION}")

    def notify(self, kind, title, body="", action="", data=None, key="", when=None):
        """Post a notification: the bell in the bar below counts it and swings."""
        return store().post(kind, title, body, action, data, key, when)

    def notification_host(self):
        """The one window that announces what arrived meanwhile: the active one, else the first one open."""
        from app.window.main_window import StageOne
        active = QApplication.activeWindow()
        windows = [w for w in QApplication.topLevelWidgets()
                   if isinstance(w, StageOne) and w.isVisible() and getattr(w, "notifications", None)
                   and w.notifications.enabled]
        if active in windows:
            return active
        return windows[0] if windows else None

    def notification_posted(self, _item):
        self.notifications.ring()

    def refresh_notification_visibility(self):
        layer = getattr(self, "notifications", None)
        if layer is None:
            return
        # Nothing moves beside a running show: there the bell only counts.
        live = bool(getattr(self, "live_window", False)) or self.pages.currentWidget() is getattr(self, "live_page", None)
        layer.set_enabled(not live and not self.isFullScreen())

    # ----- what a notification opens -----------------------------------------------------------
    def run_notification(self, item):
        action, data = item.get("action", ""), item.get("data") or {}
        if action == "update":
            pending = getattr(self.updater, "pending", None)
            if pending and pending[0] == data.get("tag"):
                tag, notes, asset = pending
                self.show_update_tab(tag, notes, lambda: self.updater.start_download(asset))
            else:
                self.updater.check(manual=True)
        elif action == "project" and data.get("folder"):
            from pathlib import Path
            folder = Path(data["folder"])
            if (folder / "project.json").is_file():
                self.open_project(folder)
        elif action == "comment" and data.get("comment"):
            self.go_to_comment(data["comment"], data.get("folder", ""))
        elif action == "account" and hasattr(self, "open_account"):
            self.open_account()
        elif action == "url" and data.get("url", "").startswith("https://"):
            QDesktopServices.openUrl(QUrl(data["url"]))

    def notify_update(self, tag, notes, asset):
        """A new version was found on its own: a notification instead of a tab opening by itself."""
        self.updater.pending = (tag, notes, asset)
        version = str(tag).lstrip("v")
        item = self.notify("update", msg("A new version is ready: {0}", version),
                           msg("Click to see what's new and update."), "update", {"tag": tag}, key=f"update:{tag}",
                           when=release_time(asset))
        if item is None:
            # Already announced on an earlier run and still not installed: swing the bell again.
            known = next((i for i in store().items if i.get("key") == f"update:{tag}"), None)
            if known is not None and not known.get("read"):
                host = self.notification_host()
                if host is not None:
                    host.notifications.ring()
