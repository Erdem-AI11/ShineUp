"""Before Shine Up's window opens, a newer version is downloaded and installed first.

Some people never press Update: a version found as Shine Up starts comes in on the start-up card,
before any work is open, and Shine Up opens again on it, with the file it was opened with. Shine Up
opens without it when it cannot be done (no internet, a download that fails, No in Windows' permission
prompt) and when it is put off: a class may be waiting. What was put off goes on coming in behind the
window, and is offered again the next time.
"""
import json
import sys
import time

from PySide6.QtCore import QEventLoop, QTimer

from app.core import msg

CHECK_WAIT_MS = 6000      # for GitHub's answer on a slow line; with no internet it fails at once
HOLD_MS = 5000            # before it installs: time to put it off

# What happened, for the window that opens next (see StageOne):
#   None       not looked (not the installed app) or no answer in time
#   "current"  this is the newest version
#   (tag, notes, asset)   a newer version that did not install now: the usual notice instead
outcome = None
_threads = []             # checks still running after the card stopped waiting for them


def _keep(job):
    """A thread may outlive the wait; it is kept until it ends (dropping it would crash)."""
    _threads.append(job)
    job.finished.connect(lambda: _threads.remove(job) if job in _threads else None)
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.instance().aboutToQuit.connect(lambda: job in _threads and (job.requestInterruption(), job.wait(3000)))


def _wait(loop, timeout=None):
    if timeout:
        QTimer.singleShot(timeout, loop.quit)
    loop.exec()


def _note():
    from updater import update_cache
    return update_cache() / "reopen.json"


def remember(arguments):
    """What Shine Up was opened with (a file, a task), for the new version to open."""
    try:
        _note().parent.mkdir(parents=True, exist_ok=True)
        _note().write_text(json.dumps({"time": time.time(), "arguments": list(arguments)}), encoding="utf-8")
    except OSError:
        pass


def remembered():
    """What the version before the update was opened with; only once, and only just after it."""
    try:
        note = json.loads(_note().read_text(encoding="utf-8"))
        _note().unlink()
        if 0 <= time.time() - float(note["time"]) < 1800:
            return [str(argument) for argument in note["arguments"]]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return []


def update_first(splash, arguments=()):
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
    # Said only when the answer takes a moment; usually it is there before anyone could read this.
    slow = QTimer()
    slow.setSingleShot(True)
    slow.timeout.connect(lambda: splash.show_update(str(msg("Checking for updates…"))))
    slow.start(1200)
    _wait(loop, CHECK_WAIT_MS)
    slow.stop()
    splash.show_update("")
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
    size = asset.get("size", 0)
    put_off, waiting = [], {}

    def later():
        put_off.append(True)
        if waiting.get("loop"):
            waiting["loop"].quit()

    def opens_now():
        splash.offer_later()
        splash.show_update("", None)
        return False
    while installer is None:
        got = {}
        loop = waiting["loop"] = QEventLoop()
        job = UpdateJob(asset)
        _keep(job)
        job.progress.connect(lambda value: splash.show_update(
            str(msg("Downloading Shine Up {0}…", name)), value, name, size))
        job.result.connect(lambda path: (got.setdefault("path", path), loop.quit()))
        job.failed.connect(lambda error: (got.setdefault("error", error), loop.quit()))
        splash.show_update(str(msg("Downloading Shine Up {0}…", name)), 0, name, size)
        splash.offer_later(str(msg("Later")), later)
        job.start()
        _wait(loop)
        if put_off:
            job.progress.disconnect()               # the card is gone; the file still comes in
            return opens_now()
        splash.offer_later()
        installer = got.get("path")
        if installer is None:
            # Asked on the card: again, or open this version now (the notice comes later as usual).
            if not splash.ask_again(str(msg("The update could not be downloaded.")),
                                    str(msg("Try again")), str(msg("Continue"))):
                splash.show_update("", None)
                return False
    splash.show_update(str(msg("Installing Shine Up {0}…", name)), 100, name, size)
    waiting["loop"] = QEventLoop()
    splash.offer_later(str(msg("Later")), later)
    _wait(waiting["loop"], HOLD_MS)
    if put_off:
        return opens_now()
    splash.offer_later()
    remember(arguments)
    try:
        run_installer(installer)
    except OSError:
        remembered()        # this copy opens them itself
        # No in the Windows permission prompt, or the file was stopped: open as usual, with the notice.
        splash.show_update("", None)
        return False
    return True
