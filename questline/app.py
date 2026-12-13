"""Start-up: create (or reuse) the QApplication and show the main window.

An existing QApplication is reused (the tests make one) and sys.exit() is never called.
"""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from .theme import QSS
from .icons import app_icon
from .store import FileBusyError, NewerFormatError
from .window import MainWindow

_window = None      # module-level reference so the window is not garbage-collected
TASKBAR_ID = "Questline.TaskTracker"


def use_own_taskbar_icon():
    """Windows shows Python's icon in the taskbar, because Questline runs inside
    python.exe. Giving this process its own ID makes Windows use Questline's window icon.
    Windows only; does nothing elsewhere or if Windows refuses."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(TASKBAR_ID)
        return True
    except (AttributeError, OSError):
        return False


def main(data_file):
    global _window
    use_own_taskbar_icon()                  # before the first window appears
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyleSheet(QSS)
    app.setWindowIcon(app_icon())           # every window and dialog gets Questline's icon
    try:
        _window = MainWindow(data_file)
    except NewerFormatError as e:
        QMessageBox.critical(None, "Questline", "%s\n\nThe file was not changed." % e)
        return 1
    except FileBusyError as e:               # v0.23.9: never start with the sample instead
        QMessageBox.critical(None, "Questline", "%s\n\nThe file was not changed." % e)
        return 1
    s = _window.settings
    if s.get("start_in_mini"):
        _window.showMinimized()             # main window waits in the taskbar
        if not _window.mini.isVisible():
            _window.toggle_mini()
    else:
        _window.show()
        if s.get("mini_visible"):           # it was open last time
            _window.toggle_mini()
    if _window.store.load_warning:
        QTimer.singleShot(0, lambda: QMessageBox.warning(_window, "Questline", _window.store.load_warning))
    return app.exec()
