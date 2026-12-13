"""Easter eggs in the main window (v0.22): listening for their triggers and showing them.

Part of MainWindow (see window.py). The rules are in eggs.py, the windows and the banner in
eggs_ui.py. Nothing here runs on ordinary clicks: only on the secret code, clicks on the
title, a finished or deleted quest, Ctrl+Z, a change late in the evening, and the
end-of-day window closing."""
import random
import time

from PySide6.QtCore import Qt, QObject, QEvent, QTimer
from PySide6.QtWidgets import QLabel

from . import eggs
from .eggs_ui import NoteWindow, Celebration

KEY_NAMES = {Qt.Key.Key_Up: "Up", Qt.Key.Key_Down: "Down", Qt.Key.Key_Left: "Left",
             Qt.Key.Key_Right: "Right", Qt.Key.Key_B: "B", Qt.Key.Key_A: "A"}


class _TitleClicks(QObject):
    """Counts clicks on the "Questline" title."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.MouseButtonPress:
            self.win.egg_title_click()
        return False


class EggsMixin:
    def setup_eggs(self):
        """Called once from __init__, after the window is built."""
        self.egg_rng = random.Random()
        self.egg_code = eggs.KeyCode()
        self.egg_clicks = eggs.Clicks()
        self.egg_undos = 0                  # Ctrl+Z in a row
        self.egg_queue = []                 # what the store told us, handled right after
        self.egg_windows = []               # open note windows (kept so they aren't lost)
        self.egg_party = None               # the "Chapter cleared!" banner while it shows
        self.egg_done_n = len(self.store.done_today(self.now_fn()))     # one count at start
        self.egg_done_day = self.now_fn().date()
        self.store.listeners.append(self.egg_event)
        self.view.on_key = self.egg_key
        title = self.findChild(QLabel, "appTitle")
        if title is not None:
            self._egg_filter = _TitleClicks(self)
            title.installEventFilter(self._egg_filter)

    def egg_state(self):
        return self.settings.values["eggs"]

    def egg_save(self):
        self.settings.save()

    def egg_say(self, text, ms=6000):
        self.statusBar().showMessage(text, ms)

    # ---- 1. the secret code on the map
    def egg_key(self, key):
        name = KEY_NAMES.get(key)
        if name is None:
            self.egg_code.keys = []
            return
        if self.egg_code.feed(name):
            self.egg_cheat()

    def egg_cheat(self):
        if not self.calm:
            for n in self.nodes.values():
                n.start_shine()
            self.wake_anim()
        self.egg_say(eggs.CHEAT_LINE)

    # ---- 3. clicks on the title
    def egg_title_click(self, t=None):
        if self.egg_clicks.click(time.monotonic() if t is None else t):
            self.egg_say(eggs.title_line(self.egg_rng))

    # ---- 4. Ctrl+Z in a row (window.undo calls this; any new change resets it)
    def egg_undone(self):
        self.egg_undos += 1
        if eggs.time_traveller(self.egg_state(), self.now_fn().date(), self.egg_undos):
            self.egg_save()
            self.egg_say(eggs.TIME_TRAVELLER)

    def egg_changed(self):
        """Every saved change (window.commit): resets the Ctrl+Z streak, and late in the
        evening says goodnight once. Only a clock check: nothing grows with the quests."""
        if not hasattr(self, "egg_code"):  # a change made while the window is still being built
            return
        self.egg_undos = 0
        if eggs.night_watch(self.egg_state(), self.now_fn()):
            self.egg_save()
            QTimer.singleShot(0, lambda: self.egg_say(eggs.NIGHT_LINE, 8000))

    # ---- 2, 5, 9: the store tells us about finished and deleted quests
    def egg_event(self, kind, value):
        self.egg_queue.append((kind, value))
        if len(self.egg_queue) == 1:        # handled once the change is complete
            QTimer.singleShot(0, self.egg_process)

    def egg_process(self):
        if self._closed:
            return
        todo, self.egg_queue = self.egg_queue, []
        st, now = self.store, self.now_fn()
        today = now.date()
        if today != self.egg_done_day:
            self.egg_done_day, self.egg_done_n = today, 0
        chapters, deleted = [], 0
        for kind, value in todo:
            if kind == "done":
                q = st.quests.get(value)
                if q is not None and q["chapter"] not in chapters:
                    chapters.append(q["chapter"])
            elif kind == "deleted":
                deleted += value
        state, changed = self.egg_state(), False
        for cid in chapters:
            if eggs.cleared(st, cid):
                ch = st.chapter(cid)
                self.egg_celebrate(ch["name"] if ch else "")
                break
        if any(kind == "done" for kind, _v in todo):    # quests really finished today by me,
            self.egg_done_n = sum(1 for qid in st.done_today(now)   # not Space x10 on one
                                  if not st.quests[qid]["sent_to"])  # (v0.23.9)
        if eggs.quest_machine(state, today, self.egg_done_n):
            changed = True
            self.egg_say(eggs.QUEST_MACHINE)
        if deleted:
            changed = True
            if eggs.add_deleted(state, today, deleted):
                self.egg_note(eggs.SM_LINES)
        if changed:
            self.egg_save()

    def egg_celebrate(self, name):
        if self.egg_party is not None:
            try:
                self.egg_party.close()
            except RuntimeError:            # already gone
                pass
        self.egg_party = Celebration(self.centre, name, self.calm, self.egg_rng)

    # ---- 8. after the end-of-day window closes (window_day.end_answered calls this)
    def egg_after_end(self):
        if eggs.faith_due(self.egg_state(), self.now_fn().date(), self.egg_rng):
            self.egg_save()
            self.egg_note(eggs.FAITH_LINES)
        else:
            self.egg_save()                 # the week's day may have just been picked

    def egg_note(self, lines):
        w = NoteWindow(lines, parent=None)
        self.egg_windows = [x for x in self.egg_windows if _alive(x)] + [w]
        w.show()
        w.raise_()
        return w


    def egg_close_all(self):
        for w in self.egg_windows:
            if _alive(w):
                w.close()
        self.egg_windows = []


def _alive(w):
    try:
        return w.isVisible()
    except RuntimeError:
        return False
