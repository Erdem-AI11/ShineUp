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

    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ShineUp.Desktop")
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_CompressHighFrequencyEvents, False)
    app = QApplication(sys.argv)
    if hand_over():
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
    sys.exit(app.exec())
