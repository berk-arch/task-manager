"""Window positions and UI options, kept in settings.json next to quests.json.

Separate from the quest data on purpose: losing or resetting this file never
touches a quest, and undo/redo never changes it. Pure Python (no Qt)."""
import os
import json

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
}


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
        for k in ("mini_visible", "start_in_mini", "mini_show_done", "mini_done_folded", "calm_mode"):
            v[k] = bool(v[k])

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
