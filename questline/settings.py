"""Window positions and UI options, kept in settings.json next to quests.json.

Separate from the quest data on purpose: losing or resetting this file never
touches a quest, and undo/redo never changes it. Pure Python (no Qt)."""
import copy
import os
import json
import datetime
import time

from .config import MINI_ROW_CHOICES, MINI_OPACITY_CHOICES

WAITING_SHOW = ("both", "not", "only")      # v0.24.1: the morning window's Show choice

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
    "mini_hide_sent": False,    # mini window: leave out quests sent to a teammate (v0.23.2)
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
    "focus_waiting": "both",    # v0.24.1 morning window: show "both", "not" (not waiting), "only"
    "focus_ask_time": "08:30",  # ... at this time if Questline is running
    "focus_ask_until": "10:00", # ... or right after start, if started before this time
    "arrive_default": "08:00",  # the arrival time button in the morning window
    "mini_tab": "all",          # mini window tab: "all" or "focus"
    # end of day (Phase 12)
    "end_on": True,             # the finish window opens by itself (unanswered days logged too)
    "end_ask_time": "16:00",    # "How was your day?"
    "ot1_leave": "19:30",       # overtime: "I'll leave at 19:30" ...
    "ot1_ask": "18:45",         # ... asks again at 18:45
    "ot2_leave": "21:00",
    "ot2_ask": "20:30",
    # the Excel report (Phase 13)
    "report_folder": "",        # where it is saved ("" = not chosen yet: Documents is offered)
    "report_name": "",          # your name on the report
    "report_skip": [],          # not used since v0.23.5 (the report uses team_share)
    "end_report": False,        # the finish window's "Also save the Excel report" tick
    # Export backup (Phase 15)
    "backup_folder": "",        # where backups go ("" = asked the first time)
    # Tall layout (Phase 17)
    "layout": "auto",           # "auto" (by the window's shape), "side" or "tall"
    "panel_height": 360,        # height of the quest panel at the bottom (tall layout)
    # Calendar view (Phase 19)
    "calendar_view": "month",   # "month" or "week"
    "calendar_all": False,      # show every chapter, not just the current one
    # Progress page (v0.25.1): the track picked with "Show:" (progress_tracks.TRACKS)
    "progress_track": "focus",
    # Colour theme (v0.26): "dark" or "light"; read at start-up (themepick.py)
    "theme": "dark",
    # Easter eggs (v0.22): what already showed today / this week, so a restart doesn't repeat it
    "eggs": {},
    # Team (v0.23): who you are in the shared team folder. Kept on this PC only.
    "team_name": "",            # your name there ("" = not joined)
    "team_folder": "",          # e.g. \\server\team\Questline
    "team_pc": "",              # the PC you joined from (a copied settings.json asks again)
    "team_asked": False,        # the welcome window was answered ("Not now" doesn't ask again)
    "team_outbox": [],          # messages not sent yet (folder offline): [[to, message], ...]
    "team_noanswer_day": "",
    "team_messages": [],
    "team_seen_ids": [],        # v0.23.9: ids of the last messages applied (never twice)        # v0.23.8: the last team messages [[at, from, text], ...]
    "team_share": [],           # chapter ids the team may see (v0.23.4; [] = nothing shared)    # the day the morning "No answer yet" list was last checked
}
BEFORE_MIN_CHOICES = (0, 15, 30, 60, 120, 240)


def _valid_time(s):
    try:
        datetime.datetime.strptime(s, "%H:%M")
        return True
    except (TypeError, ValueError):
        return False


def end_times_ok(v):
    """Each overtime asks before you leave, after the 16:00 question; the second leaves later."""
    return (v["end_ask_time"] < v["ot1_ask"] < v["ot1_leave"]
            and v["end_ask_time"] < v["ot2_ask"] < v["ot2_leave"]
            and v["ot1_leave"] < v["ot2_leave"])


class Settings:
    def __init__(self, path):
        self.path = path
        self.values = copy.deepcopy(DEFAULTS)      # its own lists and dicts, never shared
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
                  "chapters_folded", "mini_hide_waiting", "mini_hide_sent", "calendar_all",
                  "reminders_on", "remind_due_morning", "summary_on", "work_weekends",
                  "reminder_popup", "close_to_tray", "tray_hint_shown", "focus_on", "end_on", "end_report"):
            v[k] = bool(v[k])
        for k in ("morning_time", "summary_time", "work_start", "work_end",
                  "focus_ask_time", "focus_ask_until", "arrive_default",
                  "end_ask_time", "ot1_leave", "ot1_ask", "ot2_leave", "ot2_ask"):
            if not _valid_time(v[k]):
                v[k] = DEFAULTS[k]
        if v["remind_before_min"] not in BEFORE_MIN_CHOICES:
            v["remind_before_min"] = DEFAULTS["remind_before_min"]
        for k in ("report_folder", "report_name", "backup_folder"):
            if not isinstance(v[k], str):
                v[k] = ""
        if not (isinstance(v["report_skip"], list) and all(isinstance(x, str) for x in v["report_skip"])):
            v["report_skip"] = []
        if v["layout"] not in ("auto", "side", "tall"):
            v["layout"] = "auto"
        if not (isinstance(v["panel_height"], int) and 200 <= v["panel_height"] <= 1200):
            v["panel_height"] = DEFAULTS["panel_height"]
        if not isinstance(v["eggs"], dict):
            v["eggs"] = {}
        for k in ("team_name", "team_folder", "team_pc", "team_noanswer_day"):
            if not isinstance(v[k], str):
                v[k] = ""
        v["team_asked"] = bool(v["team_asked"])
        v["team_share"] = [x for x in v["team_share"] if isinstance(x, str)] \
            if isinstance(v["team_share"], list) else []
        ids = v["team_seen_ids"]
        v["team_seen_ids"] = [x for x in ids if isinstance(x, str)][-300:] \
            if isinstance(ids, list) else []
        msgs = v["team_messages"]
        v["team_messages"] = [list(x) for x in msgs if isinstance(x, list) and len(x) == 3
                              and all(isinstance(y, str) for y in x)][:10] \
            if isinstance(msgs, list) else []
        box = v["team_outbox"]
        v["team_outbox"] = [list(x) for x in box if isinstance(x, list) and len(x) == 2
                            and isinstance(x[0], str) and isinstance(x[1], dict)] \
            if isinstance(box, list) else []
        if v["theme"] not in ("dark", "light"):
            v["theme"] = "dark"
        if v["calendar_view"] not in ("month", "week"):
            v["calendar_view"] = "month"
        if v["focus_waiting"] not in WAITING_SHOW:
            v["focus_waiting"] = "both"
        if v["mini_tab"] not in ("all", "focus"):
            v["mini_tab"] = "all"
        if v["focus_ask_until"] <= v["focus_ask_time"]:
            v["focus_ask_time"], v["focus_ask_until"] = DEFAULTS["focus_ask_time"], DEFAULTS["focus_ask_until"]
        if not end_times_ok(v):
            for k in ("end_ask_time", "ot1_leave", "ot1_ask", "ot2_leave", "ot2_ask"):
                v[k] = DEFAULTS[k]
        if v["work_end"] <= v["work_start"]:
            v["work_start"], v["work_end"] = DEFAULTS["work_start"], DEFAULTS["work_end"]

    def get(self, key):
        return self.values[key]

    def set(self, key, value):
        self.values[key] = value

    RETRY_DELAYS = (0.05, 0.1, 0.15, 0.2)

    def save(self, _sleep=time.sleep):
        """Best effort: a failed settings save must never bother the user. A file held open
        by another program for a moment is waited for briefly (v0.23.9: the team outbox
        lives here, so giving up at once could lose a message)."""
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.values, f, indent=2)
        except OSError:
            return False
        for delay in self.RETRY_DELAYS + (None,):
            try:
                os.replace(tmp, self.path)
                return True
            except PermissionError:
                if delay is None:
                    return False
                _sleep(delay)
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
