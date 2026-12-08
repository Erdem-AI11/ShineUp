"""Shine Up entry point: shows the splash screen and opens the main window."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QIcon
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
    from app.file_types import opened_files, register_open_with

    pictures = opened_files(sys.argv[1:])
    if hand_over(files=pictures):
        # Shine Up is already open: it comes to the front instead of a second copy starting.
        sys.exit(0)
    instance = InstanceServer()

    from app.core import brand_logo
    from app.widgets.common import StartupSplash
    from app.window.main_window import StageOne

    app.setWindowIcon(QIcon(brand_logo()))
    screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
    splash = StartupSplash(screen)
    splash.show()
    app.processEvents()
    window = StageOne(splash.advance)
    window.setScreen(screen)
    splash.advance(4)
    window.showMaximized()
    splash.hide()
    splash.deleteLater()
    instance.activated.connect(lambda: bring_forward(window))
    instance.opened.connect(window.open_picture_file)
    for picture in pictures:
        window.open_picture_file(picture)
    from PySide6.QtCore import QTimer

    # Offer Shine Up in Windows' "Open with" list for pictures (after the window is up, so start stays quick).
    # A Store copy gets its file types from the package manifest instead.
    if not store_package():
        QTimer.singleShot(2500, register_open_with)
    sys.exit(app.exec())
