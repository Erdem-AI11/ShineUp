"""The notification bell on every Shine Up window, and what each notification opens."""
from PySide6.QtCore import QPoint, QTimer, QUrl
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
        from updater import REPOSITORY, VERSION
        if not getattr(sys, "frozen", False) or self.notification_host() is not self:
            return
        self.notify("update", msg("Shine Up {0} is installed", VERSION),
                    msg("New: music in every show, a bigger playlist, and notifications. Click to see everything."),
                    "url", {"url": f"https://github.com/{REPOSITORY}/releases/tag/v{VERSION}"},
                    key=f"installed:{VERSION}")

    def notify(self, kind, title, body="", action="", data=None, key="", when=None):
        """Post a notification: the bell counts it and a notice slides in on the window in use."""
        return store().post(kind, title, body, action, data, key, when)

    def notification_top(self):
        """The notification window starts where the pages' area does (below the tab strip, if any)."""
        footer = getattr(self, "library_footer", None)
        frame = getattr(self, "library_frame", None)
        if footer is not None and frame is not None and footer.isVisible():
            return frame.mapTo(self, QPoint(0, 0)).y()
        pages = getattr(self, "pages", None)
        if pages is None:
            return 12
        return max(12, pages.mapTo(self, QPoint(0, 0)).y() + 8)

    def notification_floor(self):
        """The bottom of the pages' card when the status line shows below it, else the window's bottom."""
        footer = getattr(self, "library_footer", None)
        frame = getattr(self, "library_frame", None)
        if footer is None or frame is None or not footer.isVisible():
            return self.rect().height()
        return frame.mapTo(self, QPoint(0, frame.height())).y()

    def notification_right(self):
        """The right edge of the pages' card while the status line shows (and no room is kept beside it)."""
        footer = getattr(self, "library_footer", None)
        frame = getattr(self, "library_frame", None)
        layout = getattr(self, "shell_layout", None)
        beside = layout is not None and layout.columnMinimumWidth(2) > self.right_edge
        if footer is None or frame is None or not footer.isVisible() or beside:
            return self.rect().width()
        return frame.mapTo(self, QPoint(frame.width(), 0)).x()

    RIGHT_EDGE = 28       # the empty edge to the right of the pages
    right_edge = 0        # how much of it shows now

    def set_right_edge(self, width):
        beside = self.shell_layout.columnMinimumWidth(2) > self.right_edge
        self.right_edge = width
        if not beside:
            self.reserve_notification_room(0)

    def reserve_notification_room(self, width):
        """Narrow the pages from the right, so the notification window sits beside them, not over them."""
        layout = getattr(self, "shell_layout", None)
        width = max(width, self.right_edge)
        if layout is not None and layout.columnMinimumWidth(2) != width:
            layout.setColumnMinimumWidth(2, width)

    def notification_host(self):
        """The one window that shows a new notice: the active one, else the first one open."""
        from app.window.main_window import StageOne
        active = QApplication.activeWindow()
        windows = [w for w in QApplication.topLevelWidgets()
                   if isinstance(w, StageOne) and w.isVisible() and getattr(w, "notifications", None)
                   and w.notifications.enabled]
        if active in windows:
            return active
        return windows[0] if windows else None

    def notification_posted(self, item):
        if self.notification_host() is self:
            self.notifications.show_toast(item)

    def refresh_notification_visibility(self):
        layer = getattr(self, "notifications", None)
        if layer is None:
            return
        # Not over a running show: the live control and its window keep the corner for themselves.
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
            # Already announced on an earlier run and still not installed: show the notice again.
            known = next((i for i in store().items if i.get("key") == f"update:{tag}"), None)
            if known is not None and not known.get("read"):
                host = self.notification_host()
                if host is not None:
                    host.notifications.show_toast(known)
