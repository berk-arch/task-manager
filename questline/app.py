"""Start-up: create (or reuse) the QApplication and show the main window.

Works both from a terminal and from Spyder's IPython console: an existing
QApplication is reused and sys.exit() is never called.
"""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from .theme import QSS
from .store import NewerFormatError
from .window import MainWindow

_window = None      # module-level reference so the window is not garbage-collected in Spyder


def main(data_file):
    global _window
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyleSheet(QSS)
    try:
        _window = MainWindow(data_file)
    except NewerFormatError as e:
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
