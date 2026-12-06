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
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressDialog,
                               QPushButton, QTextBrowser, QVBoxLayout)

REPOSITORY = "Erdem-AI11/ShineUp"
VERSION = "0.1.0-beta.1"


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
                candidates.append((version, release["tag_name"], asset, release.get("body") or ""))
                break
    if newer and not candidates:
        raise ValueError("New release has no verified Windows installer")
    return max(candidates, key=lambda entry: entry[0], default=None)


def release_highlights(body):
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
    # Section headings read better as bold lines than as large titles in the small window.
    return "\n\n".join(re.sub(r"^#{1,6}\s+(.+)$", r"**\1**", paragraph) for paragraph in paragraphs)


class UpdateDialog(QDialog):
    """Shown when a newer Shine Up is published: version, what changed, update or later."""

    def __init__(self, owner, translate, tag, notes):
        super().__init__(owner)
        tr = translate
        self.setObjectName("updateDialog")
        self.setWindowTitle(tr("Updates"))
        self.setModal(True)
        self.resize(540, 520)
        self.setMinimumSize(420, 340)
        mode = getattr(owner, "settings", {}).get("theme_mode") if owner is not None else None
        light = mode == "light" or (mode != "dark" and self.palette().window().color().lightness() > 128)
        if light:
            panel, ink, soft, edge, card, ghost = "#ffffff", "#1d2026", "#5d626c", "#dfe2e7", "#f5f6f8", "#eef0f3"
        else:
            panel, ink, soft, edge, card, ghost = "#1b1c20", "#f1f2f5", "#a4a8b1", "#30333a", "#141518", "#26282e"
        self.setStyleSheet(f"""
            QDialog#updateDialog {{background:{panel};}}
            QLabel {{background:transparent;color:{ink};}}
            QLabel#updateTitle {{font-size:19px;font-weight:700;}}
            QLabel#updateSubtitle {{color:{soft};font-size:13px;}}
            QLabel#updateSection {{color:{soft};font-size:11px;font-weight:700;letter-spacing:1px;}}
            QLabel#updateBadge {{background:#644c88;color:white;border-radius:9px;padding:2px 9px;font-size:11px;font-weight:700;}}
            QTextBrowser {{background:{card};color:{ink};border:1px solid {edge};border-radius:10px;padding:8px 10px;font-size:13px;}}
            QScrollBar:vertical {{background:transparent;width:8px;margin:4px 2px;}}
            QScrollBar::handle:vertical {{background:{edge};border-radius:3px;min-height:30px;}}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;height:0;}}
            QPushButton {{min-height:34px;border-radius:8px;padding:0 18px;font-size:13px;font-weight:600;}}
            QPushButton#updateLater {{background:{ghost};color:{ink};border:1px solid {edge};}}
            QPushButton#updateLater:hover {{border-color:{soft};}}
            QPushButton#updateNow {{background:#644c88;color:white;border:1px solid #644c88;}}
            QPushButton#updateNow:hover {{background:#715597;border-color:#715597;}}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(0)
        header = QHBoxLayout()
        header.setSpacing(14)
        icon = QLabel()
        app_icon = QApplication.windowIcon()
        if not app_icon.isNull():
            icon.setPixmap(app_icon.pixmap(QSize(48, 48)))
            icon.setFixedSize(48, 48)
            header.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(4)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.title = QLabel(tr("A new update is available"))
        self.title.setObjectName("updateTitle")
        title_row.addWidget(self.title)
        badge = QLabel(tag.lstrip("v"))
        badge.setObjectName("updateBadge")
        title_row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        text.addLayout(title_row)
        self.subtitle = QLabel(tr("Shine Up {0} is ready to download. You are using {1}.").format(
            tag.lstrip("v"), VERSION))
        self.subtitle.setObjectName("updateSubtitle")
        self.subtitle.setWordWrap(True)
        text.addWidget(self.subtitle)
        header.addLayout(text, 1)
        layout.addLayout(header)
        highlights = release_highlights(notes)
        self.notes = None
        if highlights:
            layout.addSpacing(20)
            section = QLabel(tr("What's new").upper())
            section.setObjectName("updateSection")
            layout.addWidget(section)
            layout.addSpacing(8)
            self.notes = QTextBrowser()
            self.notes.setOpenExternalLinks(True)
            self.notes.setMarkdown(highlights)
            layout.addWidget(self.notes, 1)
        else:
            layout.addStretch(1)
        layout.addSpacing(18)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        self.later_button = QPushButton(tr("Later"))
        self.later_button.setObjectName("updateLater")
        self.later_button.clicked.connect(self.reject)
        self.now_button = QPushButton(tr("Update now"))
        self.now_button.setObjectName("updateNow")
        self.now_button.setDefault(True)
        self.now_button.clicked.connect(self.accept)
        for button in (self.later_button, self.now_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        if not highlights:
            self.resize(480, 200)


class UpdateJob(QThread):
    result = Signal(object)
    failed = Signal(str)
    progress = Signal(int)

    def __init__(self, asset=None, parent=None):
        super().__init__(parent)
        self.asset = asset

    def run(self):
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
                    return
                cache = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ShineUp" / "updates"
                cache.mkdir(parents=True, exist_ok=True)
                checksum = hashlib.sha256()
                received = 0
                with tempfile.NamedTemporaryFile(dir=cache, suffix=".part", delete=False) as stream:
                    temporary = Path(stream.name)
                    while True:
                        if self.isInterruptionRequested():
                            return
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
                destination = cache / (checksum.hexdigest() + ".exe")
                os.replace(temporary, destination)
                temporary = None
                self.progress.emit(100)
                self.result.emit(destination)
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


class UpdateController:
    def __init__(self, owner, translate, prepare_install, live_active):
        self.owner, self.translate = owner, translate
        self.prepare_install, self.live_active = prepare_install, live_active
        self.job = None
        self.progress_dialog = None
        self.installer = None
        self.expected_digest = None
        QApplication.instance().aboutToQuit.connect(self.stop)

    def stop(self):
        if self.job and self.job.isRunning():
            self.job.requestInterruption()
            self.job.wait()

    def check(self, manual=True):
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
        dialog = UpdateDialog(self.owner, self.translate, tag, notes)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if not accepted:
            return
        self.expected_digest = asset["digest"][7:].lower()
        dialog = QProgressDialog(self.translate("Downloading update…"), self.translate("Cancel"), 0, 100, self.owner)
        dialog.setWindowTitle(self.translate("Updates"))
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        self.progress_dialog = dialog
        job = UpdateJob(asset, self.owner)
        self.job = job
        job.progress.connect(dialog.setValue)
        dialog.canceled.connect(job.requestInterruption)
        job.result.connect(self.downloaded)
        job.failed.connect(lambda _: self.error())
        job.finished.connect(dialog.deleteLater)
        job.finished.connect(job.deleteLater)
        job.finished.connect(lambda: self.clear_job(job))
        job.start()

    def downloaded(self, path):
        self.installer = path
        if self.progress_dialog:
            self.progress_dialog.hide()
        self.offer_install()

    def offer_install(self):
        tr = self.translate
        if self.live_active():
            QMessageBox.information(self.owner, tr("Updates"), tr("Update ready. Finish the live presentation before installing."))
            return
        if not getattr(sys, "frozen", False):
            QMessageBox.information(self.owner, tr("Updates"), tr("Update ready. Automatic installation is available in the installed Windows app."))
            return
        answer = QMessageBox.question(self.owner, tr("Updates"), tr("Install the update and close Shine Up? Open presentations will be backed up."))
        if answer != QMessageBox.Yes:
            return
        try:
            checksum = hashlib.sha256()
            with self.installer.open("rb") as stream:
                for chunk in iter(lambda: stream.read(256 * 1024), b""):
                    checksum.update(chunk)
            if checksum.hexdigest() != self.expected_digest:
                raise ValueError("Installer verification failed")
            self.prepare_install()
            arguments = subprocess.list2cmdline([
                "/DIR=" + str(Path(sys.executable).parent), "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"])
            os.startfile(str(self.installer), operation="runas", arguments=arguments)
            # Windows skip their unsaved-changes prompt; the backups above cover open work.
            QApplication.instance().setProperty("shineup_installing", True)
            QApplication.quit()
        except Exception:
            self.error()
