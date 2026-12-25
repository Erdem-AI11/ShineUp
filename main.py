"""Shine Up entry point: shows the splash screen and opens the main window."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication


def __getattr__(name):
    # Tests and tools use main.StageOne; importing it lazily keeps a second launch quick.
    if name == "StageOne":
        from app.window.main_window import StageOne
        return StageOne
    raise AttributeError(name)


if __name__ == "__main__":
    from app.single_instance import InstanceServer, bring_forward, hand_over

    from app.packaged import store_package

    if sys.platform == "win32" and not store_package():
        # A Store copy already has its own app identity from the package.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ShineUp.Desktop")
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_CompressHighFrequencyEvents, False)
    app = QApplication(sys.argv)
    from app.tidy import Tidy
    tidy = Tidy()                               # kept until the app ends  # noqa: F841
    from app.file_types import opened_files, register_open_with

    from app.jump_list import parse_arguments

    arguments = sys.argv[1:]
    if not arguments and getattr(sys, "frozen", False):
        # Just updated: open what the version before was opened with.
        from app.startup_update import remembered
        arguments = remembered()
    pictures = opened_files(arguments)
    jump_task, jump_project = parse_arguments(arguments)
    if hand_over(files=pictures, task=jump_task, project=jump_project):
        # Shine Up is already open: it comes to the front instead of a second copy starting.
        sys.exit(0)
    instance = InstanceServer()

    from app.brand import brand_icon
    from app.core import saved_language, set_ui_language
    from app.widgets.common import StartupSplash
    from app.window.main_window import StageOne

    app.setWindowIcon(brand_icon())
    # The start-up card speaks the chosen language from its first moment (it used to start in English).
    set_ui_language(saved_language())
    screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
    splash = StartupSplash(screen)
    splash.show()
    app.processEvents()
    # A newer version comes in now, before the window and any work are open.
    from app.startup_update import update_first
    if update_first(splash, arguments):
        sys.exit(0)
    window = StageOne(splash.advance)
    window.setScreen(screen)
    splash.advance(4)
    window.showMaximized()
    if sys.platform == "win32" and not store_package():
        from app.jump_list import brand_window
        brand_window(window)
    splash.hide()
    splash.deleteLater()
    instance.activated.connect(lambda: bring_forward(window))
    instance.opened.connect(window.open_picture_file)
    instance.task.connect(window.run_jump_task)
    instance.project.connect(window.open_jump_project)
    for picture in pictures:
        window.open_picture_file(picture)
    from PySide6.QtCore import QTimer

    if jump_task:
        QTimer.singleShot(0, lambda: window.run_jump_task(jump_task))
    if jump_project:
        QTimer.singleShot(0, lambda: window.open_jump_project(jump_project))
    if not store_package():
        # The taskbar button's menu (Jump List): tasks and recent presentations. A Store copy
        # would point its entries at a protected folder, so it keeps Windows' plain menu.
        app.setProperty("shineJumpList", True)
        QTimer.singleShot(1500, window.refresh_jump_list)

    # Offer Shine Up in Windows' "Open with" list for pictures (after the window is up, so start stays quick).
    # A Store copy gets its file types from the package manifest instead.
    if not store_package():
        QTimer.singleShot(2500, register_open_with)
    sys.exit(app.exec())
