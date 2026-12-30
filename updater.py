"""GitHub release checks and verified Windows installer downloads."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from PySide6.QtCore import QSize, QThread, Qt, Signal
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QSizePolicy, QTextBrowser, QVBoxLayout, QWidget)

REPOSITORY = "Erdem-AI11/ShineUp"
VERSION = "3000.3.0"         # shown as 3.3 (see shown_version); the update check needs three numbers


def shown_version(value):
    """The version as people read it: 2312.1.0 -> 2312.1 (the date-like numbers from 2312 on drop a last .0);
    3.1.0 and 0.2.5-beta.1 stay as they are. After 2712.26 the versions are 3.0, 3.1, ...: their real number is a
    thousand times larger (3000.0.0, 3000.1.0), or everyone with a date-like number would take them for older."""
    text = (value or "").lstrip("v")
    later = re.fullmatch(r"([3-9]|[1-5]\d)000\.(\d+)\.(\d+)", text)
    if later:
        major, minor, patch = later.groups()
        return f"{major}.{minor}" + (f".{patch}" if patch != "0" else "")
    match = re.fullmatch(r"(\d+)\.(\d+)\.0", text)
    return f"{match.group(1)}.{match.group(2)}" if match and int(match.group(1)) >= 1000 else text


def version_key(value):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?", value)
    if not match:
        raise ValueError("Unsupported version")
    major, minor, patch, stage, number = match.groups()
    return (int(major), int(minor), int(patch),
            {"alpha": 0, "beta": 1, "rc": 2, None: 3}[stage], int(number or 0))


def select_release(releases):
    candidates = []
    newer = False
    for release in releases:
        if release.get("draft"):
            continue
        try:
            version = version_key(release.get("tag_name", ""))
        except ValueError:
            continue
        if release.get("prerelease") and "-" not in VERSION:
            continue
        if version <= version_key(VERSION):
            continue
        newer = True
        for asset in release.get("assets", []):
            name = asset.get("name", "")
            url = asset.get("browser_download_url", "")
            digest = asset.get("digest", "") or ""
            if (re.fullmatch(r"ShineUp-Setup-[\w.+-]+-x64\.exe", name)
                    and url.startswith(f"https://github.com/{REPOSITORY}/releases/download/")
                    and re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest)
                    and 0 < asset.get("size", 0) <= 1024**3):
                # When the release came out, for the notification's "3 h ago".
                asset = {**asset, "published_at": release.get("published_at") or asset.get("updated_at") or ""}
                candidates.append((version, release["tag_name"], asset, release.get("body") or ""))
                break
    if newer and not candidates:
        raise ValueError("New release has no verified Windows installer")
    return max(candidates, key=lambda entry: entry[0], default=None)


def release_highlights(body, headings=False):
    """Release notes for the update window, without the title and the download hint."""
    lines = str(body or "").replace("\r\n", "\n").split("\n")
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith("# ")):
        lines.pop(0)
    paragraphs, current = [], []
    for line in lines + [""]:
        if line.strip():
            current.append(line)
        elif current:
            paragraphs.append("\n".join(current))
            current = []
    if paragraphs and paragraphs[0].lstrip().lower().startswith("download "):
        paragraphs.pop(0)
    if headings:
        # A full page has room for real section titles, one step below the page title.
        return "\n\n".join(re.sub(r"^#{1,6}\s+(.+)$", r"### \1", paragraph) for paragraph in paragraphs)
    # Section headings read better as bold lines than as large titles in the small window.
    return "\n\n".join(re.sub(r"^#{1,6}\s+(.+)$", r"**\1**", paragraph) for paragraph in paragraphs)


def _update_colors(owner, widget):
    light = getattr(owner, "_theme_is_light", None)
    if light is None:
        mode = getattr(owner, "settings", {}).get("theme_mode") if owner is not None else None
        light = mode == "light" or (mode != "dark" and widget.palette().window().color().lightness() > 128)
    accent = "#ea3d14" if light else "#ff5a2e"
    if light:
        return {"panel": "#ffffff", "ink": "#111214", "soft": "#646a72", "edge": "#dfe2e6", "card": "#f7f8f9", "ghost": "#ffffff",
                "accent": accent, "accent_over": "#d23510"}
    return {"panel": "#141517", "ink": "#eceef0", "soft": "#979ca4", "edge": "#33363b", "card": "#1d1f22", "ghost": "#141517",
            "accent": accent, "accent_over": "#ff7047"}


class NotesView(QTextBrowser):
    """Release notes card that asks for just the height its text needs (and scrolls past that)."""

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(140)
        self.document().documentLayout().documentSizeChanged.connect(lambda _: self.updateGeometry())

    def sizeHint(self):
        hint = super().sizeHint()
        margins = self.contentsMargins()
        return QSize(hint.width(), int(self.document().size().height()) + margins.top() + margins.bottom() + 4)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()


class UpdatePage(QWidget):
    """The update notice as a full page: a centred column with the version, what changed and the
    key that brings it. The window shows it in its own tab; UpdateDialog wraps it for a plain window."""
    accepted = Signal()

    def __init__(self, owner, translate, tag, notes, *, compact=False):
        super().__init__()
        tr = translate
        self.owner, self.compact, self.tag = owner, compact, tag
        self.setObjectName("updatePage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(*((26, 24, 26, 22) if compact else (40, 44, 40, 36)))
        column = QWidget()
        column.setObjectName("updateColumn")
        if compact:
            outer.addWidget(column)
        else:
            column.setMaximumWidth(760)
            outer.addStretch(1)
            outer.addWidget(column, 100)
            outer.addStretch(1)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QHBoxLayout()
        header.setSpacing(14 if compact else 20)
        icon_size = 48 if compact else 72
        app_icon = QApplication.windowIcon()
        has_icon = not app_icon.isNull()
        if has_icon:
            icon = QLabel()
            icon.setPixmap(app_icon.pixmap(QSize(icon_size, icon_size)))
            icon.setFixedSize(icon_size, icon_size)
            header.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(4 if compact else 6)
        self.eyebrow = None
        self.title = QLabel(tr("A new update is available"))
        self.title.setObjectName("updateTitle")
        self.badge = QLabel(f"{shown_version(VERSION)}  →  {shown_version(tag)}")
        self.badge.setObjectName("updateBadge")
        title_row = QHBoxLayout()
        title_row.setSpacing(12)
        if compact:
            title_row.addWidget(self.title, 0)
            title_row.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            # On the page the version rides on the small line above the title, so a long
            # title can wrap freely.
            self.eyebrow = QLabel(tr("Updates").upper())
            self.eyebrow.setObjectName("updateEyebrow")
            title_row.addWidget(self.eyebrow, 0, Qt.AlignmentFlag.AlignVCenter)
            title_row.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        text.addLayout(title_row)
        if not compact:
            self.title.setWordWrap(True)
            text.addWidget(self.title)
        self.subtitle = QLabel(tr("Shine Up {0} is ready to download. You are using {1}.").format(
            shown_version(tag), shown_version(VERSION)))
        self.subtitle.setObjectName("updateSubtitle")
        self.subtitle.setWordWrap(True)
        text.addWidget(self.subtitle)
        header.addLayout(text, 1)
        layout.addLayout(header)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.now_button = QPushButton(tr("Update now"))
        self.now_button.setObjectName("updateNow")
        self.now_button.setDefault(True)
        self.now_button.clicked.connect(self.accepted)
        self.now_button.setCursor(Qt.CursorShape.PointingHandCursor)
        if compact:
            buttons.addStretch(1)
            buttons.addWidget(self.now_button)
        else:
            # On the page the main action sits right under the title, where the eye already is.
            if has_icon:
                buttons.addSpacing(icon_size + 20)
            buttons.addWidget(self.now_button)
            buttons.addStretch(1)
            layout.addSpacing(22)
            layout.addLayout(buttons)
        highlights = release_highlights(notes, headings=not compact)
        self.notes = None
        if highlights:
            layout.addSpacing(20 if compact else 30)
            if not compact:
                rule = QFrame()
                rule.setObjectName("updateRule")
                rule.setFixedHeight(1)
                layout.addWidget(rule)
                layout.addSpacing(24)
            section = QLabel(tr("What's new").upper())
            section.setObjectName("updateSection")
            layout.addWidget(section)
            layout.addSpacing(8 if compact else 12)
            self.notes = NotesView() if not compact else QTextBrowser()
            self.notes.setObjectName("updateNotes")
            self.notes.setOpenExternalLinks(True)
            self.notes.setMarkdown(highlights)
            if not compact:
                self.notes.document().setDocumentMargin(20)
            layout.addWidget(self.notes, 0 if not compact else 1)
            if not compact:
                # The card is as tall as the notes; spare room stays below it.
                layout.addStretch(1)
        else:
            layout.addStretch(1)
        if compact:
            layout.addSpacing(18)
            layout.addLayout(buttons)
        self.apply_colors()

    def apply_colors(self):
        c = _update_colors(self.owner, self)
        big = not self.compact
        self.setStyleSheet(f"""
            QWidget#updatePage {{background:{c['panel']};}}
            QWidget#updateColumn {{background:transparent;}}
            QLabel {{background:transparent;color:{c['ink']};}}
            QLabel#updateEyebrow {{color:{c['accent']};font-size:11px;font-weight:700;letter-spacing:2px;}}
            QLabel#updateTitle {{font-family:Georgia,"Times New Roman",serif;font-size:{32 if big else 21}px;font-weight:400;}}
            QLabel#updateSubtitle {{color:{c['soft']};font-size:{14 if big else 13}px;}}
            QLabel#updateSection {{color:{c['soft']};font-size:11px;font-weight:700;letter-spacing:{2 if big else 1}px;}}
            QLabel#updateBadge {{background:transparent;color:{c['soft']};border:1px solid {c['edge']};border-radius:3px;padding:{'2px 9px' if big else '1px 7px'};font-size:{12 if big else 11}px;font-weight:600;}}
            QFrame#updateRule {{background:{c['edge']};border:none;}}
            QTextBrowser {{background:{c['card']};color:{c['ink']};border:1px solid {c['edge']};border-radius:3px;padding:{'4px 6px' if big else '8px 10px'};font-size:{14 if big else 13}px;}}
            QScrollBar:vertical {{background:transparent;width:8px;margin:4px 2px;}}
            QScrollBar::handle:vertical {{background:{c['edge']};border-radius:3px;min-height:30px;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;height:0;}}
            QPushButton {{min-height:{38 if big else 34}px;border-radius:3px;padding:0 {22 if big else 18}px;font-size:13px;font-weight:600;}}
            QPushButton#updateNow {{background:{c['accent']};color:white;border:none;}}
            QPushButton#updateNow:hover {{background:{c['accent_over']};}}
            QPushButton#updateNow:disabled {{background:{c['edge']};color:{c['soft']};}}
        """)

    def set_busy(self, busy):
        """While the installer downloads, the page stays but its buttons rest."""
        self.now_button.setEnabled(not busy)

    def showEvent(self, event):
        # Follow the window if its theme changed while the tab sat in the background.
        self.apply_colors()
        super().showEvent(event)


class UpdateDialog(QDialog):
    """A plain window for the update notice, used where no tab can show it."""

    def __init__(self, owner, translate, tag, notes):
        super().__init__(owner)
        self.setObjectName("updateDialog")
        self.setWindowTitle(translate("Updates"))
        self.setModal(True)
        self.resize(540, 520)
        self.setMinimumSize(420, 340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.page = UpdatePage(owner, translate, tag, notes, compact=True)
        self.page.accepted.connect(self.accept)
        layout.addWidget(self.page)
        for name in ("title", "subtitle", "notes", "now_button"):
            setattr(self, name, getattr(self.page, name))
        if not self.notes:
            self.resize(480, 200)


def update_cache():
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ShineUp" / "updates"


def cached_installer(asset):
    """The installer for `asset`, when an earlier start already downloaded and checked it (the
    Windows prompt was answered No, say): it need not come down again."""
    digest = asset["digest"][7:].lower()
    path = update_cache() / ("ShineUp-Setup-" + digest[:16] + ".exe")
    try:
        if path.stat().st_size != asset["size"]:
            return None
        checksum = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(chunk)
        return path if checksum.hexdigest() == digest else None
    except OSError:
        return None


def run_installer(path):
    """Starts the downloaded setup over this copy; it closes Shine Up and opens it again when it is
    done. Raises OSError as Windows reports it (winerror 1223: No in the permission prompt)."""
    arguments = subprocess.list2cmdline([
        "/DIR=" + str(Path(sys.executable).parent), "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"])
    os.startfile(str(path), operation="runas", arguments=arguments)


class UpdateJob(QThread):
    result = Signal(object)
    failed = Signal(str)
    progress = Signal(int)

    def __init__(self, asset=None, parent=None):
        super().__init__(parent)
        self.asset = asset

    def run(self):
        # A dropped connection or a slow mirror is tried again before the download counts as failed.
        attempts = 3 if self.asset else 1
        for attempt in range(attempts):
            error = self.attempt()
            if error is None or self.isInterruptionRequested():
                return
            if attempt + 1 == attempts or isinstance(error, ValueError):
                self.failed.emit(str(error))
                return

    def attempt(self):
        """One try; returns the error it met (None when it finished or was stopped)."""
        temporary = None
        try:
            url = self.asset["browser_download_url"] if self.asset else (
                f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100")
            request = Request(url, headers={"User-Agent": "ShineUp-Updater/" + VERSION,
                                            "Accept": "application/octet-stream" if self.asset else "application/vnd.github+json"})
            with urlopen(request, timeout=30) as response:
                if urlparse(response.url).scheme != "https":
                    raise ValueError("HTTPS required")
                if not self.asset:
                    data = response.read(4 * 1024 * 1024 + 1)
                    if len(data) > 4 * 1024 * 1024:
                        raise ValueError("Release response too large")
                    self.result.emit(select_release(json.loads(data)))
                    return None
                cache = update_cache()
                cache.mkdir(parents=True, exist_ok=True)
                checksum = hashlib.sha256()
                received = 0
                with tempfile.NamedTemporaryFile(dir=cache, suffix=".part", delete=False) as stream:
                    temporary = Path(stream.name)
                    while True:
                        if self.isInterruptionRequested():
                            return None
                        chunk = response.read(256 * 1024)
                        if not chunk:
                            break
                        received += len(chunk)
                        if received > self.asset["size"]:
                            raise ValueError("Installer size mismatch")
                        stream.write(chunk)
                        checksum.update(chunk)
                        self.progress.emit(min(99, received * 100 // self.asset["size"]))
                if received != self.asset["size"] or checksum.hexdigest().lower() != self.asset["digest"][7:].lower():
                    raise ValueError("Installer verification failed")
                destination = cache / ("ShineUp-Setup-" + checksum.hexdigest()[:16] + ".exe")
                os.replace(temporary, destination)
                temporary = None
                # Older downloads only take up room.
                for old in cache.iterdir():
                    if old != destination and old.suffix.lower() in (".exe", ".part"):
                        try:
                            old.unlink()
                        except OSError:
                            pass
                self.progress.emit(100)
                self.result.emit(destination)
                return None
        except Exception as error:
            return error
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def download_card(owner, translate):
    """The download's progress in the same plain card as the import windows: title, a thin line
    that fills, the percentage and Cancel."""
    from app.import_dialogs import ProgressBar, _Card

    class DownloadCard(_Card):
        canceled = Signal()

        def __init__(self):
            super().__init__(owner, 400)
            layout = self.body_layout((24, 20, 24, 16))
            title = QLabel(str(translate("Downloading update…")))
            title.setObjectName("cardTitle")
            layout.addWidget(title)
            layout.addSpacing(16)
            self.bar = ProgressBar(self.colors)
            layout.addWidget(self.bar)
            layout.addSpacing(8)
            foot = QHBoxLayout()
            foot.addStretch(1)
            self.percent = QLabel("0%")
            self.percent.setObjectName("cardMuted")
            foot.addWidget(self.percent)
            layout.addLayout(foot)
            layout.addSpacing(14)
            row = QHBoxLayout()
            row.addStretch()
            cancel = QPushButton(str(translate("Cancel")))
            cancel.setObjectName("cardSecondary")
            cancel.setCursor(Qt.CursorShape.PointingHandCursor)
            cancel.clicked.connect(self.cancel)
            row.addWidget(cancel)
            layout.addLayout(row)

        def setValue(self, value):
            value = max(0, min(100, int(value)))
            self.bar.set_progress(value, 100)
            self.percent.setText(f"{value}%")

        def cancel(self):
            self.canceled.emit()
            self.hide()

        def reject(self):          # Esc
            self.cancel()

    return DownloadCard()


class UpdateController:
    def __init__(self, owner, translate, prepare_install, live_active):
        self.owner, self.translate = owner, translate
        self.prepare_install, self.live_active = prepare_install, live_active
        self.job = None
        self.quiet = None            # the download behind the window: it is installed the next time Shine Up starts
        self.quiet_digest = ""
        self.pending = None          # (tag, notes, asset) of a version found on its own
        self.progress_dialog = None
        self.installer = None
        self.expected_digest = None
        self.auto_install = False     # an update found as Shine Up opens installs by itself
        QApplication.instance().aboutToQuit.connect(self.stop)

    def stop(self):
        for job in (self.job, self.quiet):
            if job and job.isRunning():
                job.requestInterruption()
                job.wait()

    def fetch_quietly(self, asset):
        """A version found while Shine Up is open comes in behind the window, so that the next start only installs it."""
        if not getattr(sys, "frozen", False) or self.quiet or cached_installer(asset):
            return
        job = self.quiet = UpdateJob(asset, self.owner)
        self.quiet_digest = asset["digest"]
        job.finished.connect(job.deleteLater)
        job.finished.connect(self.quiet_done)
        job.start()

    def quiet_done(self):
        self.quiet = None

    def check(self, manual=True):
        """Looks for a newer version."""
        from app.packaged import STORE_UPDATES_URL, store_package
        if store_package():
            # The Microsoft Store updates a Store copy; asked by hand, open its updates page.
            if manual:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                QDesktopServices.openUrl(QUrl(STORE_UPDATES_URL))
            return
        if self.job and self.job.isRunning():
            return
        if self.installer:
            self.offer_install()
            return
        job = UpdateJob(parent=self.owner)
        self.job = job
        job.result.connect(lambda release: self.offer_download(release, manual))
        job.failed.connect(lambda _: self.error() if manual else None)
        job.finished.connect(job.deleteLater)
        # Retain a Python reference, but never access the deleted Qt object.
        job.finished.connect(lambda: self.clear_job(job))
        job.start()

    def clear_job(self, job):
        if self.job is job:
            self.job = None

    def error(self):
        QMessageBox.warning(self.owner, self.translate("Updates"), self.translate("Update failed. Please try again."))

    def offer_download(self, release, manual):
        if not release:
            if manual:
                QMessageBox.information(self.owner, self.translate("Updates"), self.translate("Shine Up is up to date."))
            return
        if self.live_active() and not manual:
            return
        _, tag, asset, notes = release
        announce = getattr(self.owner, "notify_update", None)
        if announce and not manual:
            # Found on its own: a notification (bell and notice), not a tab opening by itself.
            announce(tag, notes, asset)
            self.fetch_quietly(asset)
            return
        show_tab = getattr(self.owner, "show_update_tab", None)
        if show_tab:
            # The window opens the notice as a tab of its own; "Update now" there starts the download.
            show_tab(tag, notes, lambda: self.start_download(asset))
            return
        dialog = UpdateDialog(self.owner, self.translate, tag, notes)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if accepted:
            self.start_download(asset)

    def start_download(self, asset, install=False, fallback=None):
        """Downloads the installer. `install`: then installs it without asking (at start-up);
        if that fails, `fallback` (tag, notes) becomes the usual update notice instead."""
        if self.job and self.job.isRunning():
            return
        self.auto_install = install
        page = getattr(self.owner, "update_page", None)

        def rest(busy):
            try:
                if page is not None:
                    page.set_busy(busy)
            except RuntimeError:
                pass
        rest(True)
        self.expected_digest = asset["digest"][7:].lower()
        here = None if self.quiet else cached_installer(asset)
        if here is not None:                       # it came in behind the window
            rest(False)
            self.downloaded(here)
            return
        dialog = download_card(self.owner, self.translate)
        dialog.show()
        self.progress_dialog = dialog
        # Already coming in behind the window: that one is shown from here on.
        coming = self.quiet if self.quiet_digest == asset["digest"] else None
        self.quiet = None if coming else self.quiet
        job = coming or UpdateJob(asset, self.owner)
        self.job = job
        job.progress.connect(dialog.setValue)
        dialog.canceled.connect(job.requestInterruption)
        if install:
            dialog.canceled.connect(lambda: self.start_failed(asset, fallback))
        job.result.connect(self.downloaded)
        job.failed.connect(lambda _: self.start_failed(asset, fallback) if install else self.error())
        job.finished.connect(dialog.deleteLater)
        job.finished.connect(job.deleteLater)
        job.finished.connect(lambda: self.clear_job(job))
        job.finished.connect(lambda: rest(False))
        if not coming:
            job.start()

    def start_failed(self, asset, fallback):
        """The download at start-up did not work (offline, cancelled): the usual notice instead."""
        self.auto_install = False
        announce = getattr(self.owner, "notify_update", None)
        if announce and fallback:
            announce(fallback[0], fallback[1], asset)

    def downloaded(self, path):
        self.installer = path
        if self.progress_dialog:
            self.progress_dialog.hide()
        ask, self.auto_install = not self.auto_install, False
        if self.live_active():
            return                                 # nothing opens over a show; the next start installs it
        self.offer_install(ask=ask)

    def offer_install(self, ask=True):
        tr = self.translate
        if self.live_active():
            QMessageBox.information(self.owner, tr("Updates"), tr("Update ready. Finish the live presentation before installing."))
            return
        if not getattr(sys, "frozen", False):
            QMessageBox.information(self.owner, tr("Updates"), tr("Update ready. Automatic installation is available in the installed Windows app."))
            return
        if ask:
            answer = QMessageBox.question(self.owner, tr("Updates"), tr("Install the update and close Shine Up? Open presentations will be backed up."))
            if answer != QMessageBox.Yes:
                return
        if not Path(self.installer).exists():
            # Antivirus software took the downloaded file away.
            self.installer = None
            self.blocked()
            return
        try:
            checksum = hashlib.sha256()
            with self.installer.open("rb") as stream:
                for chunk in iter(lambda: stream.read(256 * 1024), b""):
                    checksum.update(chunk)
            if checksum.hexdigest() != self.expected_digest:
                raise ValueError("Installer verification failed")
            self.prepare_install()
            try:
                run_installer(self.installer)
            except OSError as error:
                code = getattr(error, "winerror", None)
                if code == 1223:
                    # "No" in the Windows permission prompt: nothing went wrong, ask again next time.
                    return
                if code in (2, 3, 5, 225, 226, 1260) or isinstance(error, (FileNotFoundError, PermissionError)):
                    # 225/226: Windows Security reports the file; 1260: a policy blocks it.
                    self.installer = None
                    self.blocked()
                    return
                raise
            # Windows skip their unsaved-changes prompt; the backups above cover open work.
            QApplication.instance().setProperty("shineup_installing", True)
            QApplication.quit()
        except Exception:
            self.error()

    def blocked(self):
        """The downloaded installer was removed or stopped by Windows Security or antivirus."""
        tr = self.translate
        box = QMessageBox(QMessageBox.Icon.Warning, tr("Updates"),
                          tr("Windows Security or your antivirus stopped the downloaded update."), parent=self.owner)
        box.setInformativeText(tr("You can download the installer from the Shine Up page on GitHub and run it yourself."))
        open_page = box.addButton(tr("Open download page"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("Close"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_page:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(f"https://github.com/{REPOSITORY}/releases/latest"))
