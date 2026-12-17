"""
Questline - an offline, quest-style task tracker (PySide6)

Run:   double-click start_questline.bat (no console window)
       or in cmd:  python quest_tracker.py
Needs: Python 3.10+ and PySide6. Nothing else; no internet.
Copy the whole folder (this file + the "questline" folder). Your data is
quests.json next to this file (a backup is kept in quests.json.bak).

Press F1 (or the "?" button) in the app for all shortcuts and controls.
In short: drag a quest's dots to connect it (right->left = next quest,
bottom->top = side quest), Space = complete/reopen, Ctrl+Z / Ctrl+Y = undo/redo.
"""
import os
import sys

try:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:  # e.g. pasted into a console
    APP_DIR = os.getcwd()
if APP_DIR not in sys.path:     # so "import questline" works from any folder
    sys.path.insert(0, APP_DIR)

DATA_FILE = os.path.join(APP_DIR, "quests.json")

from questline import themepick  # noqa: E402
themepick.pick(DATA_FILE)       # dark or light: before any window code is loaded (v0.26)

from questline.app import main  # noqa: E402

if __name__ == "__main__":
    main(DATA_FILE)
