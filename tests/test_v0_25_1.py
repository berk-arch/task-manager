"""v0.25.1: the Progress page's extra tracks, one chart picked with "Show:"."""
import datetime
import unittest

from base import pump

from questline import progress as P
from questline import progress_tracks as T

from test_editing import WindowCase

D = datetime.date
TODAY = D(2026, 12, 16)         # a Wednesday

LOG = """2026-12-14 (Mon)   Focus: 2 of 4 done
  Productivity: (no answer)
  Arrived 08:10   Overtime: until 19:30

2026-12-15 (Tue)   Focus: none picked
  Productivity: (no answer)
  Arrived 09:20
"""


class FakeStore:
    def __init__(self, quests):
        self.quests = quests
        self.chapters = [{"id": "c1", "name": "Pump design"}, {"id": "c2", "name": "Tests"}]
        self.categories = [{"name": "Analysis", "color": "#ff9f5a"}]
        self.focus = {"date": TODAY.isoformat(), "ids": ["a", "b"], "arrived": "07:55"}
        self.daily = {}


def q(done_at="", chapter="c1", **kw):
    out = {"done": bool(done_at), "done_at": done_at, "chapter": chapter, "created": "2026-12-01T09:00",
           "cancelled": "", "category": "", "due": "", "due_time": ""}
    out.update(kw)
    return out


def run(name, store, kind="day", log=LOG):
    starts = P.window(kind, TODAY)
    return T.track(name, kind, starts, TODAY, store, T.parse_days(log),
                   [P.long_label(kind, s) for s in starts])


class Tracks(unittest.TestCase):
    def setUp(self):
        self.st = FakeStore({
            "a": q("2026-12-16T10:00"),
            "b": q(),
            "late": q("2026-12-15T12:00", due="2026-12-14", chapter="c2", category="Analysis"),
            "ok": q("2026-12-14T17:00", due="2026-12-14", due_time="17:00"),
            "gone": q(cancelled="2026-12-15T11:00", created="2026-12-15T08:00"),
        })

    def test_focus_hits_use_the_log_and_today_from_the_store(self):
        s = run("focus", self.st)
        vals = s["series"][0][2]
        self.assertEqual((vals[-3], vals[-2], vals[-1]), (50, None, 50))   # 2 of 4; none; 1 of 2

    def test_opened_closed_cancelled(self):
        o, c = (x[2] for x in run("opened", self.st)["series"])
        self.assertEqual((o[-2], sum(v or 0 for v in c)), (1, 3))
        self.assertEqual(run("cancelled", self.st)["series"][0][2][-2], 1)

    def test_on_time_vs_late(self):
        good, late = (x[2] for x in run("ontime", self.st)["series"])
        self.assertEqual((good[-3], late[-2]), (1, 1))                     # 17:00 sharp is on time

    def test_chapter_category_weekday(self):
        rows = run("chapter", self.st)["rows"]
        self.assertEqual(rows[0], ("Pump design", 2, "teal"))
        cats = dict((r[0], r[1]) for r in run("category", self.st)["rows"])
        self.assertEqual(cats, {T.NO_CATEGORY: 2, "Analysis": 1})
        wd = run("weekday", self.st)["rows"]
        self.assertEqual([r[1] for r in wd[:3]], [1, 1, 1])

    def test_streak_weekends_never_break_it(self):
        days = {D(2026, 12, 4), D(2026, 12, 7), D(2026, 12, 8), D(2026, 12, 14)}   # Fri, Mon, Tue, Mon
        self.assertEqual(T.streaks(days, D(2026, 12, 8)), (3, 3, D(2026, 12, 8)))
        self.assertEqual(T.streaks(days, TODAY)[:2], (0, 3))               # Wed 9th broke it
        self.assertEqual(T.streaks({TODAY - datetime.timedelta(days=1)}, TODAY)[0], 1)   # today not over

    def test_working_hours(self):
        s = run("hours", self.st)
        self.assertEqual(s["values"][-3:], [8 * 60 + 10, 9 * 60 + 20, 7 * 60 + 55])
        self.assertEqual(s["marks"][-3:], [True, False, False])
        self.assertEqual((s["lo"], s["hi"]), (7 * 60, 10 * 60))
        w = run("hours", self.st, kind="week")
        self.assertEqual(w["values"][-1], round((490 + 560 + 475) / 3))


class Page(WindowCase):
    def setUp(self):
        super().setUp()
        self.w.now_fn = lambda: datetime.datetime(2026, 12, 16, 15, 0)
        self.w.store.quests[self.a].update(done=True, done_at="2026-12-16T09:30")
        with open(self.w.log_file, "w", encoding="utf-8") as f:
            f.write(LOG)
        self.p = self.w.open_progress()
        pump()

    def test_chooser_switches_and_is_remembered(self):
        i = T.TRACK_KEYS.index("chapter")
        self.p.chooser.setCurrentIndex(i)
        self.assertEqual(self.w.settings.get("progress_track"), "chapter")
        self.assertEqual(self.p.charts["track"].spec["type"], "hbars")
        self.p.set_kind("week")                                 # the tabs move it too
        self.assertEqual(self.p.charts["track"].data, self.p.data)

    def test_every_track_paints_in_every_view(self):
        for k in P.KINDS:
            self.p.set_kind(k)
            for i in range(len(T.TRACKS)):
                self.p.chooser.setCurrentIndex(i)
                self.assertFalse(self.p.charts["track"].grab().isNull())


if __name__ == "__main__":
    unittest.main()
