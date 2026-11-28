"""
Questline - an offline, quest-style task tracker (PySide6)

Run:   in Spyder: open this file and press F5 (Run file)
       or in a terminal:  python quest_tracker.py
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
if APP_DIR not in sys.path:     # so "import questline" works however Spyder runs this file
    sys.path.insert(0, APP_DIR)

DATA_FILE = os.path.join(APP_DIR, "quests.json")

from questline.app import main  # noqa: E402

if __name__ == "__main__":
    main(DATA_FILE)
