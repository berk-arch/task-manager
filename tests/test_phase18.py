"""Phase 18: day numbers (quests and tasks opened / closed / cancelled) in the day log and the
Excel report."""
import datetime
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from questline import daycount as DC                              # noqa: E402
from questline import endday as E                                 # noqa: E402
from questline import report as R                                 # noqa: E402
from questline.store import Store                                 # noqa: E402

DAY = datetime.timedelta(days=1)
TODAY = datetime.date(2026, 12, 9)
NOW = datetime.datetime(2026, 12, 9, 17, 0)


def at(d, h=10):
    return datetime.datetime.combine(d, datetime.time(h, 0)).isoformat()


def task(text, added, done_at=""):
    return {"text": text, "done": bool(done_at), "added": added, "done_at": done_at}


def quests():
    """Made-up quests with known dates."""
    return {
        "q1": {"title": "New today", "created": at(TODAY), "done": False, "done_at": "",
               "cancelled": "", "chapter": "a",
               "subtasks": [task("t1", at(TODAY)), task("t2", at(TODAY), at(TODAY, 15)),
                            task("old, ticked today", at(TODAY - 9 * DAY), at(TODAY, 11)),
                            task("before the upgrade", "")]},
        "q2": {"title": "Closed today", "created": at(TODAY - 3 * DAY), "done": True,
               "done_at": at(TODAY, 12), "cancelled": "", "chapter": "a",
               "subtasks": [task("t3", at(TODAY - 3 * DAY), at(TODAY - 2 * DAY))]},
        "q3": {"title": "Cancelled today", "created": at(TODAY - 10 * DAY), "done": False,
               "done_at": "", "cancelled": at(TODAY, 9), "chapter": "b", "subtasks": []},
        "q4": {"title": "Last week", "created": at(TODAY - 6 * DAY), "done": True,
               "done_at": at(TODAY - 6 * DAY), "cancelled": "", "chapter": "b",
               "subtasks": [task("t4", at(TODAY - 6 * DAY))]},
        "q5": {"title": "Too old", "created": at(TODAY - 7 * DAY), "done": True,
               "done_at": at(TODAY - 7 * DAY), "cancelled": "", "chapter": "b",
               "subtasks": [task("bad date", "yesterday"), "not a task"]},
        "q6": {"title": "Unticked again", "created": "", "done": False, "done_at": at(TODAY),
               "cancelled": "", "chapter": "b",
               "subtasks": [{"text": "x", "done": False, "added": "", "done_at": at(TODAY)}]},
    }


class TestCount(unittest.TestCase):
    def test_today(self):
        n = DC.count(quests(), TODAY, TODAY)
        self.assertEqual(n, {"q_opened": 1, "q_closed": 1, "q_cancelled": 1,
                             "t_added": 2, "t_ticked": 2})

    def test_last_7_days(self):
        day, week = DC.today_and_week(quests(), TODAY)
        self.assertEqual(day["q_opened"], 1)
        self.assertEqual(week, {"q_opened": 3, "q_closed": 2, "q_cancelled": 1,
                                "t_added": 4, "t_ticked": 3})          # q5 is 7 days ago: out

    def test_keep(self):
        n = DC.count(quests(), TODAY - 6 * DAY, TODAY, keep=lambda q: q["chapter"] == "a")
        self.assertEqual((n["q_opened"], n["q_cancelled"], n["t_added"]), (2, 0, 3))

    def test_line(self):
        self.assertEqual(DC.line(DC.count(quests(), TODAY, TODAY)),
                         "opened 1 quest, 2 tasks · closed 1 quest, 2 tasks · cancelled 1 quest")
        self.assertEqual(DC.line(DC.count({}, TODAY, TODAY)),
                         "opened 0 quests, 0 tasks · closed 0 quests, 0 tasks")


class TestLog(unittest.TestCase):
    def test_numbers_line(self):
        text = E.build_entry(TODAY, quests(), [], answered=True, mood="", note="")
        self.assertIn("  Numbers today: opened 1 quest, 2 tasks · closed 1 quest, 2 tasks"
                      " · cancelled 1 quest", text.splitlines())
        lines = text.splitlines()
        self.assertLess(lines.index([x for x in lines if x.startswith("  Numbers")][0]),
                        lines.index("  Closed today:"))


class TestReport(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.s = Store(os.path.join(self.dir, "quests.json"))
        for c in [c for c in self.s.chapters if not c.get("special")]:
            self.s.delete_chapter(c["id"])
        self.s.quests.clear()
        self.a = self.s.add_chapter("Alpha")
        self.b = self.s.add_chapter("Beta")
        for qid, q in quests().items():
            base = self.s.add_quest(self.a, q["title"], 0, 0)
            qq = self.s.quests[qid] = self.s.quests.pop(base)
            qq["id"] = qid
            qq.update({k: v for k, v in q.items() if k != "chapter"})
            qq["chapter"] = self.a if q["chapter"] == "a" else self.b

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_collect(self):
        d = R.collect(self.s, now=NOW)
        self.assertEqual(d["days"]["today"]["t_ticked"], 2)
        self.assertEqual(d["days"]["week"]["q_opened"], 3)
        d = R.collect(self.s, skip=[self.b], now=NOW)          # left-out chapters don't count
        self.assertEqual(d["days"]["week"]["q_opened"], 2)
        self.assertEqual(d["days"]["today"]["q_cancelled"], 0)

    @unittest.skipUnless(R.have_openpyxl(), "openpyxl not installed")
    def test_summary_box(self):
        from openpyxl import load_workbook
        ws = load_workbook(R.export(self.s, self.dir, "Test", now=NOW))["Summary"]
        rows = {ws.cell(row=r, column=2).value: r for r in range(1, ws.max_row + 1)}
        self.assertIn("Day numbers", rows)
        h = rows["Day numbers"]
        self.assertEqual((ws.cell(row=h + 1, column=3).value, ws.cell(row=h + 1, column=6).value),
                         ("Today", "Last 7 days"))
        q, t = rows["Quests"], rows["Tasks"]
        self.assertEqual([ws.cell(row=q, column=c).value for c in range(3, 9)], [1, 1, 1, 3, 2, 1])
        self.assertEqual([ws.cell(row=t, column=c).value for c in range(3, 9)],
                         [2, 2, "–", 4, 3, "–"])
        self.assertGreater(rows["Day numbers"], rows.get("By chapter", 0))
        self.assertEqual(ws["H5"].value, 1)                     # the KPI boxes stay where they were


if __name__ == "__main__":
    unittest.main()
