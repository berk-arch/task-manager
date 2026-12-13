"""What every test file needs first (v0.23.11): one import line instead of ~20 in each file.

    from base import app, pump, tmp_dir          # first, before any questline or Qt import

- Qt runs offscreen (no windows on the screen) with the Windows fonts; the project folder and
  tests/ are on the import path.
- One QApplication for the whole run, with Questline's dark style.
- no_block: a blocking dialog nobody answers says "cancel" at once (the test fails with its
  title) instead of hanging the run.
"""
import os
import shutil
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(HERE)
for _p in (HERE, APP_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from PySide6.QtWidgets import QApplication      # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

import no_block                                 # noqa: E402
no_block.install()

from questline.theme import QSS                 # noqa: E402
app.setStyleSheet(QSS)

from questline import motion                    # noqa: E402
motion.ENABLED = False      # v0.24: tests see end states at once (test_v0_24 turns it on)


def pump(n=4):
    """Let Qt handle what is waiting (timers at 0, repaints, queued signals)."""
    for _ in range(n):
        app.processEvents()


def tmp_dir(case):
    """A temporary folder for this test, removed after it."""
    d = tempfile.mkdtemp()
    case.addCleanup(shutil.rmtree, d, True)
    return d
