"""Shine Up entry point: shows the splash screen and opens the main window."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import QApplication

from app.core import brand_logo
from app.widgets.common import StartupSplash
from app.window.main_window import StageOne


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ShineUp.Desktop")
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_CompressHighFrequencyEvents, False)
    app = QApplication(sys.argv)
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
    sys.exit(app.exec())
