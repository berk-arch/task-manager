"""Which colour theme to start with (v0.26). No Qt.

theme.py reads MODE once, when it is first imported, and every window takes its colours from
there. So quest_tracker.py calls pick() before anything else of Questline is imported, and a
new choice shows the next time Questline starts."""
import json
import os

from .config import SETTINGS_FILE

MODES = ("dark", "light")
MODE = "dark"


def read(data_file):
    """The theme saved in settings.json next to the data file ("dark" if unreadable)."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(data_file)), SETTINGS_FILE),
                  "r", encoding="utf-8") as f:
            mode = json.load(f).get("theme", "dark")
    except (OSError, ValueError, AttributeError):
        return "dark"
    return mode if mode in MODES else "dark"


def pick(data_file):
    global MODE
    MODE = read(data_file)
    return MODE
