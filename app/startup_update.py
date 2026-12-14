"""Before Shine Up's window opens, a newer version is downloaded and installed first.

Some people never press Update: a version found as Shine Up starts now comes in on the start-up
card, before any work is open, and Shine Up opens again on it. Offline or slow to answer, Shine Up
opens as usual and the update notice comes later; "Skip this time" opens it at once.
"""
import sys

from PySide6.QtCore import QEventLoop, QTimer

from app.core import msg

CHECK_WAIT_MS = 4000      # how long the card waits for GitHub's answer before opening anyway

# What happened, for the window that opens next (see StageOne):
#   None       not looked (not the installed app, opened with a file) or no answer in time
#   "current"  this is the newest version
#   (tag, notes, asset)   a newer version that did not install now: the usual notice instead
outcome = None
_threads = []             # checks still running after the card stopped waiting for them


def _keep(job):
    """A thread may outlive the wait; it is kept until it ends (dropping it would crash)."""
    _threads.append(job)
    job.finished.connect(lambda: _threads.remove(job) if job in _threads else None)


def _wait(loop, timeout=None):
    if timeout:
        QTimer.singleShot(timeout, loop.quit)
    loop.exec()


def update_first(splash):
    """Returns True when the new version's setup has started and Shine Up should close now."""
    global outcome
    from app.packaged import store_package
    from updater import UpdateJob, cached_installer, run_installer
    if not getattr(sys, "frozen", False) or store_package():
        return False
    answer = {}
    loop = QEventLoop()
    check = UpdateJob()
    check.result.connect(lambda release: (answer.setdefault("release", release), loop.quit()))
    check.failed.connect(lambda error: (answer.setdefault("error", error), loop.quit()))
    _keep(check)
    check.start()
    _wait(loop, CHECK_WAIT_MS)
    if "release" not in answer:
        return False
    if not answer["release"]:
        outcome = "current"
        return False
    _, tag, asset, notes = answer["release"]
    outcome = (tag, notes, asset)
    from app.about import release_label
    name = release_label(tag.lstrip("v"))
    installer = cached_installer(asset)
    if installer is None:
        got = {}
        loop = QEventLoop()
        job = UpdateJob(asset)
        _keep(job)

        def skip():
            got["skipped"] = True
            job.requestInterruption()
            loop.quit()
        job.progress.connect(lambda value: splash.show_update(
            str(msg("Downloading Shine Up {0}…", name)), value, skip))
        job.result.connect(lambda path: (got.setdefault("path", path), loop.quit()))
        job.failed.connect(lambda error: (got.setdefault("error", error), loop.quit()))
        splash.show_update(str(msg("Downloading Shine Up {0}…", name)), 0, skip)
        job.start()
        _wait(loop)
        installer = got.get("path")
        if installer is None:
            splash.show_update("", None)
            return False
    splash.show_update(str(msg("Installing Shine Up {0}…", name)), 100)
    try:
        run_installer(installer)
    except OSError:
        # No in the Windows permission prompt, or the file was stopped: open as usual, with the notice.
        splash.show_update("", None)
        return False
    return True
