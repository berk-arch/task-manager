"""Window positions and UI options, kept in settings.json next to quests.json.

Separate from the quest data on purpose: losing or resetting this file never
touches a quest, and undo/redo never changes it. Pure Python (no Qt)."""
import os
import json
import datetime

from .config import MINI_ROW_CHOICES, MINI_OPACITY_CHOICES

DEFAULTS = {
    "mini_geometry": None,      # [x, y, w, h] or None = place automatically
    "mini_visible": False,      # was the mini window open when the app closed?
    "mini_rows": 7,
    "mini_opacity": 100,        # percent
    "start_in_mini": False,     # open only the mini window (main window minimised)
    "mini_show_done": True,     # "Done today" section at the bottom of the mini window
    "mini_done_folded": False,  # that section collapsed to its header
    "calm_mode": False,         # card animations off (for slow PCs)
    "chapters_folded": False,   # CHAPTERS column folded to a thin strip (Ctrl+B)
    "mini_hide_waiting": False, # mini window: leave out quests waiting for someone else
    # reminders (Phase 8)
    "reminders_on": True,
    "remind_due_morning": True, # on the day a quest is due
    "morning_time": "09:00",
    "remind_before_min": 60,    # before a due time; 0 = off
    "summary_on": True,         # daily list of overdue quests
    "summary_time": "09:00",
    "work_start": "08:00",      # automatic reminders wait for working hours
    "work_end": "18:00",
    "work_weekends": False,
    "reminder_popup": True,     # also open the Reminders window (besides the Windows notification)
    "close_to_tray": True,      # closing the window keeps Questline running in the tray
    "tray_hint_shown": False,
    # daily focus (Phase 11)
    "focus_on": True,           # the morning window opens by itself
    "focus_ask_time": "08:30",  # ... at this time if Questline is running
    "focus_ask_until": "10:00", # ... or right after start, if started before this time
    "arrive_default": "08:00",  # the arrival time button in the morning window
    "mini_tab": "all",          # mini window tab: "all" or "focus"
}
BEFORE_MIN_CHOICES = (0, 15, 30, 60, 120, 240)


def _valid_time(s):
    try:
        datetime.datetime.strptime(s, "%H:%M")
        return True
    except (TypeError, ValueError):
        return False


class Settings:
    def __init__(self, path):
        self.path = path
        self.values = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return                      # missing or unreadable: use defaults
        if not isinstance(data, dict):
            return
        for k in DEFAULTS:
            if k in data:
                self.values[k] = data[k]
        self.validate()

    def validate(self):
        v = self.values
        g = v["mini_geometry"]
        if not (isinstance(g, list) and len(g) == 4 and all(isinstance(n, int) for n in g)
                and g[2] > 0 and g[3] > 0):
            v["mini_geometry"] = None
        if v["mini_rows"] not in MINI_ROW_CHOICES:
            v["mini_rows"] = DEFAULTS["mini_rows"]
        if v["mini_opacity"] not in MINI_OPACITY_CHOICES:
            v["mini_opacity"] = DEFAULTS["mini_opacity"]
        for k in ("mini_visible", "start_in_mini", "mini_show_done", "mini_done_folded", "calm_mode",
                  "chapters_folded", "mini_hide_waiting",
                  "reminders_on", "remind_due_morning", "summary_on", "work_weekends",
                  "reminder_popup", "close_to_tray", "tray_hint_shown", "focus_on"):
            v[k] = bool(v[k])
        for k in ("morning_time", "summary_time", "work_start", "work_end",
                  "focus_ask_time", "focus_ask_until", "arrive_default"):
            if not _valid_time(v[k]):
                v[k] = DEFAULTS[k]
        if v["remind_before_min"] not in BEFORE_MIN_CHOICES:
            v["remind_before_min"] = DEFAULTS["remind_before_min"]
        if v["mini_tab"] not in ("all", "focus"):
            v["mini_tab"] = "all"
        if v["focus_ask_until"] <= v["focus_ask_time"]:
            v["focus_ask_time"], v["focus_ask_until"] = DEFAULTS["focus_ask_time"], DEFAULTS["focus_ask_until"]
        if v["work_end"] <= v["work_start"]:
            v["work_start"], v["work_end"] = DEFAULTS["work_start"], DEFAULTS["work_end"]

    def get(self, key):
        return self.values[key]

    def set(self, key, value):
        self.values[key] = value

    def save(self):
        """Best effort: a failed settings save must never bother the user."""
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.values, f, indent=2)
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False


def fit_on_screen(rect, screens, min_visible=80):
    """Keep a window reachable after monitors change (laptop undocked, etc.).

    rect and screens are (x, y, w, h) tuples; screens are the *available* areas.
    If at least `min_visible` px of the window's top strip is on some screen,
    the rect is returned unchanged; otherwise it is moved to the top-right of the
    first screen and shrunk to fit."""
    x, y, w, h = rect
    for sx, sy, sw, sh in screens:
        overlap_w = min(x + w, sx + sw) - max(x, sx)
        top_on_screen = sy <= y <= sy + sh - 30          # title strip must be reachable
        if overlap_w >= min(min_visible, w) and top_on_screen:
            return rect
    sx, sy, sw, sh = screens[0]
    w, h = min(w, sw), min(h, sh)
    return (sx + sw - w - 20, sy + 60, w, h)
