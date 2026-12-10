"""Easter eggs (v0.22): the rules, without Qt.

Small hidden surprises. They never touch quests.json: what already showed today is kept in
settings.json ("eggs"), so a restart doesn't repeat it. Each check runs only when its own
trigger happens (a key, a click, a quest finished or deleted, the end-of-day window closing),
never on every click. The windows and the shimmer / confetti are in eggs_ui.py."""
import datetime
import random

KONAMI = ["Up", "Up", "Down", "Down", "Left", "Right", "Left", "Right", "B", "A"]
CHEAT_LINE = "Cheat mode on: +30 XP (not really)"

TITLE_CLICKS = 5            # clicks on "Questline" ...
TITLE_WITHIN_S = 3.0        # ... within this many seconds
TITLE_LINES = [
    "The tavern can wait. One more quest.",
    "A quest a day keeps the backlog away.",
    "Your map grows. So does your legend.",
    "Even heroes tick small boxes.",
    "Side quests build character.",
    "Save often. Questline already does.",
    "Legends say the Inbox was empty once.",
    "Every long road starts with one small quest.",
    "Rest at the campfire, then onward.",
]

UNDO_STREAK = 10            # Ctrl+Z this many times in a row
TIME_TRAVELLER = "Achievement: Time traveller"
QUEST_MACHINE_N = 10        # quests finished in one day
QUEST_MACHINE = "Achievement: Quest machine"
NIGHT_FROM, NIGHT_UNTIL = 21, 4         # 21:00 ... 03:59 counts as "the evening"
NIGHT_LINE = "The night watch salutes you. Go home soon."
WEEKEND_LINE = "Weekend unlocked! 🗝"
CLEARED_LINE = "Chapter cleared!"

FAITH_LINES = ("Bu gün Allah için ne yaptın?", "ماذا فعلتَ اليوم لله؟")
SM_AFTER = 5                # the 6th deleted quest of a day ...
SM_LINES = ("Bu işlerin kaybolduğundan SM'nin haberi var mı?",
            "هل يعلم SM باختفاء هذه الأعمال؟")


class KeyCode:
    """Watches keys pressed on the map for the secret code."""

    def __init__(self, code=None):
        self.code = list(code or KONAMI)
        self.keys = []

    def feed(self, name):
        """One key (its name, e.g. "Up" or "B"). True when the whole code was just typed."""
        self.keys = (self.keys + [name])[-len(self.code):]
        if self.keys == self.code:
            self.keys = []
            return True
        return False


class Clicks:
    """N clicks within a few seconds (the title)."""

    def __init__(self, n=TITLE_CLICKS, within=TITLE_WITHIN_S):
        self.n, self.within, self.times = n, within, []

    def click(self, t):
        """t = seconds (any clock). True on the n-th quick click; then it starts over."""
        self.times = [x for x in self.times if t - x <= self.within] + [t]
        if len(self.times) >= self.n:
            self.times = []
            return True
        return False


def title_line(rng=random):
    return rng.choice(TITLE_LINES)


def once(state, key, value):
    """True the first time `key` gets `value` (a day, an evening, a week), then False until
    the value changes. `state` is the settings' "eggs" dict."""
    if state.get(key) == value:
        return False
    state[key] = value
    return True


def evening_of(now):
    """The evening a late moment belongs to (after midnight still counts as the day before),
    or None in the daytime."""
    if now.hour >= NIGHT_FROM:
        return now.date().isoformat()
    if now.hour < NIGHT_UNTIL:
        return (now.date() - datetime.timedelta(days=1)).isoformat()
    return None


def night_watch(state, now):
    """Something was changed late in the evening: True once per evening."""
    ev = evening_of(now)
    return ev is not None and once(state, "night_watch", ev)


def is_friday(day):
    return day.weekday() == 4


def week_key(day):
    y, w, _ = day.isocalendar()
    return "%d-W%02d" % (y, w)


def faith_due(state, day, rng=random):
    """The weekly question: one weekday per week, picked at random. The pick is made the
    first time this week is seen, among the weekdays still ahead (so a week that starts on a
    Thursday still gets its day). True on that day, once."""
    if day.weekday() > 4:
        return False
    wk = week_key(day)
    if state.get("faith_week") != wk:
        state["faith_week"] = wk
        state["faith_day"] = rng.randint(day.weekday(), 4)
    if state.get("faith_day") != day.weekday():
        return False
    return once(state, "faith_shown", day.isoformat())


def add_deleted(state, day, n):
    """n quests were deleted. True when today's count passes SM_AFTER (once a day)."""
    today = day.isoformat()
    if state.get("deleted_day") != today:
        state["deleted_day"], state["deleted"] = today, 0
    state["deleted"] = int(state.get("deleted", 0)) + n
    return state["deleted"] > SM_AFTER and once(state, "sm", today)


def quest_machine(state, day, done_today):
    return done_today >= QUEST_MACHINE_N and once(state, "quest_machine", day.isoformat())


def time_traveller(state, day, streak):
    return streak >= UNDO_STREAK and once(state, "time_traveller", day.isoformat())


def cleared(store, cid):
    """Every quest of this (user) chapter is done or cancelled, and at least one was done."""
    ch = store.chapter(cid)
    if ch is None or ch.get("special"):
        return False
    qs = store.chapter_quests(cid)
    if not qs or any(not (q["done"] or q["cancelled"]) for q in qs):
        return False
    return any(q["done"] for q in qs)
