"""v0.25: the Progress page (Ctrl+P): quests closed, productivity and feeling over time."""
import datetime
import os
import unittest

from base import pump

from questline import progress as P
from questline import endday

from test_editing import WindowCase

D = datetime.date
TODAY = D(2026, 12, 16)         # a Wednesday

LOG = """2026-12-14 (Mon)   Focus: 2 of 3 done
  Productivity: 💪 Productive (4 of 5)   Feeling: 😐 Okay
  Closed today: nothing

2026-12-15 (Tue)   Focus: none picked
  Productivity: (no answer)
  Closed today: nothing

2026-12-16 (Wed)   Focus: none picked
  Productivity: ☕ Chill (2 of 4)   Feeling: 😤 Stressed
  Closed today: nothing
"""


def quests(*days):
    """One done quest per date given, plus an open one."""
    out = {"open": {"done": False, "done_at": ""}}
    for i, d in enumerate(days):
        out["q%d" % i] = {"done": True, "done_at": "%sT10:00" % d.isoformat()}
    return out


class Numbers(unittest.TestCase):
    def test_log_answers_gaps_and_old_scale(self):
        a = P.parse_log(LOG)
        self.assertEqual(a[D(2026, 12, 14)], (4, 3))
        self.assertNotIn(D(2026, 12, 15), a)                 # no answer: a gap, not zero
        self.assertAlmostEqual(a[D(2026, 12, 16)][0], 1 + 4 / 3)   # v0.14 "2 of 4" on 1-5
        self.assertEqual(a[D(2026, 12, 16)][1], 1)

    def test_daily_page(self):
        closed = P.closed_days(quests(TODAY, TODAY, D(2026, 12, 14), D(2026, 11, 20)))
        d = P.compute("day", TODAY, closed, P.parse_log(LOG), TODAY)
        self.assertEqual(len(d["bars"]), 14)
        self.assertEqual(d["bars"][-1]["label"], "Today")
        self.assertTrue(d["bars"][-1]["now"])
        self.assertEqual((d["total"], d["top"], d["before"]), (3, 2, 1))
        self.assertAlmostEqual(d["average"], 3 / 14)
        self.assertEqual(d["answered"], 2)
        self.assertEqual(d["feel"], "Stressed")             # a tie goes to the worse feeling
        self.assertFalse(d["has_next"])

    def test_weekly_average_and_months_across_a_year(self):
        d = P.compute("week", TODAY, P.closed_days({}), P.parse_log(LOG), TODAY)
        self.assertEqual(d["bars"][-1]["start"], D(2026, 12, 14))   # weeks start on Monday
        self.assertAlmostEqual(d["bars"][-1]["prod"], (4 + 1 + 4 / 3) / 2)
        self.assertIsNone(d["bars"][-2]["prod"])
        self.assertEqual(P.shift("month", TODAY, 1), D(2027, 1, 1))
        m = P.compute("month", D(2026, 6, 3), P.closed_days({}), {}, TODAY)
        self.assertEqual((m["first"], m["last"]), (D(2025, 7, 1), D(2026, 6, 30)))
        self.assertTrue(m["has_next"])

    def test_missing_log_is_empty(self):
        self.assertEqual(P.read_log(os.path.join(os.path.dirname(__file__), "no_such_log.txt")), {})


class Page(WindowCase):
    def setUp(self):
        super().setUp()
        self.w.now_fn = lambda: datetime.datetime(2026, 12, 16, 15, 0)
        s = self.w.store
        for qid, day in ((self.a, "2026-12-16"), (self.b, "2026-12-16"), (self.c, "2026-11-02")):
            s.quests[qid].update(done=True, done_at=day + "T09:30")
        with open(self.w.log_file, "w", encoding="utf-8") as f:
            f.write(LOG)
        self.p = self.w.open_progress()
        pump()

    def test_opens_on_today_with_the_numbers(self):
        self.assertIs(self.w.open_progress(), self.p)       # made once, shown again
        self.assertTrue(self.p.isVisible())
        self.assertFalse(self.p.isModal())
        self.assertEqual(self.p.c_closed.big.text(), "2")
        self.assertEqual(self.p.c_days.big.text(), "2")
        self.assertFalse(self.p.btn_next.isEnabled())
        self.assertIn("2 quests closed", self.p.charts["closed"].tip(self.p.data["bars"][-1]))

    def test_tabs_and_arrows_move_every_chart(self):
        self.p.set_kind("month")
        self.assertTrue(self.p.tabs["month"].isChecked())
        self.assertEqual(self.p.c_closed.big.text(), "3")
        self.p.step(-1)
        self.assertEqual(self.p.data["last"], D(2025, 12, 31))
        self.assertTrue(self.p.btn_next.isEnabled())
        self.assertIs(self.p.charts["feel"].data, self.p.data)
        self.p.go_today()
        self.assertEqual(self.p.data["last"], D(2026, 12, 31))

    def test_new_answers_show_after_coming_back(self):
        endday.write_entry(self.w.log_file, D(2026, 12, 15), "2026-12-15 (Tue)   Focus: none picked\n"
                           "  Productivity: 🔥 Very productive (5 of 5)   Feeling: 😊 Good")
        self.p.refresh()
        self.assertEqual(self.p.c_days.big.text(), "3")

    def test_paints_every_view(self):
        for k in P.KINDS:
            self.p.set_kind(k)
            for c in self.p.charts.values():
                self.assertFalse(c.grab().isNull())


if __name__ == "__main__":
    unittest.main()
