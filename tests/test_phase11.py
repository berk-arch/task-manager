"""Phase 11: daily focus. Format v7, the day roll-over, the morning window (08:30 / until 10:00,
greeting, arrival time, weekend), the picker, the mini window's Focus tab and the top bar button."""
import datetime
import json
import os
import random
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtCore import Qt, QTime                             # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402
from PySide6.QtWidgets import QApplication                       # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import window as W                                # noqa: E402
from questline.config import SCHEMA_VERSION                      # noqa: E402
from questline.store import Store, migrate                       # noqa: E402
from questline.settings import Settings                          # noqa: E402
from questline.focus import WELCOME, WEEKEND, morning_due, greeting, round5   # noqa: E402
from questline.theme import QSS                                  # noqa: E402

app.setStyleSheet(QSS)
LEFT = Qt.MouseButton.LeftButton
TODAY = datetime.date.today()
DAY = datetime.timedelta(days=1)


def at(day, hh, mm=0):
    return datetime.datetime.combine(day, datetime.time(hh, mm))


def weekday_on_or_after(d, weekend=False):
    while (d.weekday() >= 5) != weekend:
        d += DAY
    return d


def pump(n=4):
    for _ in range(n):
        app.processEvents()


CFG = {"focus_on": True, "focus_ask_time": "08:30", "focus_ask_until": "10:00"}


class TestRules(unittest.TestCase):
    def test_morning_window_times(self):
        d = TODAY
        self.assertFalse(morning_due(at(d, 8, 29), CFG, {}))
        self.assertTrue(morning_due(at(d, 8, 30), CFG, {}))         # running at 08:30
        self.assertTrue(morning_due(at(d, 9, 59), CFG, {}))         # started later, before 10
        self.assertFalse(morning_due(at(d, 10, 0), CFG, {}))        # after 10: button only
        self.assertFalse(morning_due(at(d, 9, 0), CFG, {"morning_asked": d.isoformat()}))
        self.assertTrue(morning_due(at(d, 9, 0), CFG, {"morning_asked": (d - DAY).isoformat()}))
        self.assertFalse(morning_due(at(d, 9, 0), dict(CFG, focus_on=False), {}))

    def test_message_pools(self):
        self.assertEqual(len(WELCOME), 23)          # 20 English + 2 Arabic + 1 Latin (v0.14.2)
        self.assertEqual(len(WEEKEND), 10)
        self.assertEqual(len(set(WELCOME)), 23)

    def test_greeting_same_all_day_never_twice_in_a_row(self):
        rng = random.Random(4)
        daily = {}
        d = weekday_on_or_after(TODAY)
        first = greeting(daily, d, rng)
        self.assertEqual(greeting(daily, d, rng), first)             # same day: same message
        prev, seen = first, set()
        day = d
        for _ in range(60):
            day = weekday_on_or_after(day + DAY)
            if (day - DAY).weekday() >= 5:      # a weekend came in between: pools differ
                prev = greeting(daily, day, rng)
                continue
            msg = greeting(daily, day, rng)
            self.assertNotEqual(msg[2], prev[2])
            self.assertIn(msg[0], WELCOME)
            seen.add(msg[2])
            prev = msg
        self.assertGreater(len(seen), 10)
        sat = weekday_on_or_after(TODAY, weekend=True)
        self.assertIn(greeting({}, sat, rng)[0], WEEKEND)

    def test_round5(self):
        self.assertEqual(round5(datetime.time(7, 42)), "07:40")
        self.assertEqual(round5(datetime.time(7, 43)), "07:45")
        self.assertEqual(round5(datetime.time(23, 59)), "23:55")


class TestStoreFocus(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.s = Store(self.path)
        self.s.quests.clear()
        self.a = self.s.add_quest("start", "A", 0, 0)
        self.b = self.s.add_quest("start", "B", 200, 0)
        self.c = self.s.add_quest("start", "C", 400, 0)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_v6_file_upgrades(self):
        old = {"version": 6, "categories": [], "chapters": [{"id": "c1", "name": "A"}],
               "quests": [{"id": "q1", "title": "T", "chapter": "c1"}]}
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        s = Store(self.path)
        self.assertEqual(s.focus, {"date": "", "ids": [], "arrived": "", "carry": []})
        self.assertEqual(s.daily["morning_asked"], "")
        self.assertTrue(os.path.exists(self.path + ".v6.bak"))
        s.save()
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["version"], SCHEMA_VERSION)

    def test_bad_focus_is_cleaned(self):
        data = migrate({"version": 7, "chapters": [], "quests": [{"id": "q1", "title": "T"}],
                        "focus": {"date": "nope", "ids": ["q1", "gone", "q1", 5],
                                  "arrived": "25:00", "carry": "x"},
                        "daily": {"morning_asked": "2026-13-01", "msg_idx": True}})
        self.assertEqual(data["focus"], {"date": "", "ids": ["q1"], "arrived": "", "carry": []})
        self.assertEqual(data["daily"]["morning_asked"], "")
        self.assertEqual(data["daily"]["msg_idx"], -1)

    def test_roll_day_carries_unfinished(self):
        s = self.s
        self.assertTrue(s.roll_day(TODAY))
        self.assertFalse(s.roll_day(TODAY))
        s.set_focus([self.a, self.b], "08:00")
        s.set_done(self.a, True)
        self.assertTrue(s.roll_day(TODAY + DAY))
        self.assertEqual(s.focus["ids"], [])
        self.assertEqual(s.focus["arrived"], "")
        self.assertEqual(s.focus["carry"], [self.b])
        self.assertTrue(s.roll_day(TODAY + 2 * DAY))                # nothing picked that day:
        self.assertEqual(s.focus["carry"], [self.b])                # the older carry is kept
        s.set_focus([self.c])
        self.assertFalse(s.roll_day(TODAY))                         # clock went back: kept
        self.assertEqual(s.focus["ids"], [self.c])

    def test_focus_is_undoable_daily_is_not(self):
        s = self.s
        s.roll_day(TODAY)
        snap = json.loads(s.snapshot())
        self.assertIn("focus", snap)
        self.assertNotIn("daily", snap)
        s.set_focus([self.c, self.a, self.c, "gone"])
        self.assertEqual(s.focus["ids"], [self.c, self.a])
        s.daily["morning_asked"] = TODAY.isoformat()
        s.load_state(snap)
        self.assertEqual(s.focus["ids"], [])
        self.assertEqual(s.daily["morning_asked"], TODAY.isoformat())
        with self.assertRaises(ValueError):
            s.set_arrived("8 o'clock")

    def test_progress_and_deleted_quests(self):
        s = self.s
        s.set_focus([self.a, self.b, self.c])
        s.set_done(self.b, True)
        self.assertEqual(s.focus_progress(), (1, 3))
        s.delete_quest(self.c)
        self.assertEqual(s.focus_ids(), [self.a, self.b])


class WindowCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.w = W.MainWindow(self.path)
        self.w.resize(1400, 900)
        self.w.show()
        self.w.timer.stop()
        self.w.day_timer.stop()
        s = self.s = self.w.store
        s.daily["morning_asked"] = TODAY.isoformat()   # the real clock must not open it
        pump()
        s.quests.clear()
        self.ch = self.w.cur
        self.a = s.add_quest(self.ch, "Bracket drawing", 0, 0)
        self.b = s.add_quest(self.ch, "Order bolts", 200, 0)
        self.c = s.add_quest(self.ch, "Write report", 400, 0)
        self.w.commit()
        self.w.refresh_all()
        s.daily["morning_asked"] = ""

    def tearDown(self):
        if self.w.focus_dlg is not None:
            self.w.focus_dlg.reject()
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def morning(self, day=None, hh=8, mm=30):
        day = day or weekday_on_or_after(TODAY)
        self.assertTrue(self.w.check_day(at(day, hh, mm)))
        pump()
        return self.w.focus_dlg

    def tick(self, dlg, qid, on=True):
        dlg.set_checked(qid, on)
        pump(2)


class TestMorningWindow(WindowCase):
    def test_opens_once_and_done_saves(self):
        dlg = self.morning()
        self.assertTrue(dlg.isVisible())
        self.assertIn(dlg.hello.text(), WELCOME)
        self.assertFalse(self.w.check_day(at(dlg.now.date(), 8, 31)))     # already open
        self.assertTrue(dlg.btn_default.isChecked())
        self.assertFalse(dlg.time_box.isVisible())
        self.tick(dlg, self.c)
        self.tick(dlg, self.a)
        QTest.mouseClick(dlg.btn_done, LEFT)
        pump()
        self.assertIsNone(self.w.focus_dlg)
        self.assertEqual(self.s.focus["ids"], [self.c, self.a])           # picked order
        self.assertEqual(self.s.focus["arrived"], "08:00")
        self.assertFalse(self.w.check_day(at(dlg.now.date(), 9, 0)))      # asked today
        self.assertEqual(self.w.btn_focus.text(), "🎯 0/2")
        with open(self.path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(saved["focus"]["ids"], [self.c, self.a])
        self.assertEqual(saved["daily"]["morning_asked"], dlg.now.date().isoformat())
        self.w.undo()                                                     # Ctrl+Z undoes it
        self.assertEqual(self.s.focus["ids"], [])

    def test_closed_window_ignores_late_timers(self):
        self.w.close()
        pump()
        self.assertFalse(self.w.check_day(at(weekday_on_or_after(TODAY), 9, 0)))
        self.assertIsNone(self.w.focus_dlg)

    def test_not_after_ten(self):
        self.assertFalse(self.w.check_day(at(weekday_on_or_after(TODAY), 10, 30)))
        self.assertIsNone(self.w.focus_dlg)
        dlg = self.w.open_focus(at(weekday_on_or_after(TODAY), 10, 30))   # the 🎯 button
        self.assertTrue(dlg.isVisible())

    def test_other_time_and_later(self):
        dlg = self.morning()
        QTest.mouseClick(dlg.btn_other, LEFT)
        pump()
        self.assertTrue(dlg.time_box.isVisible())
        self.assertEqual(dlg.arrival(), "08:30")              # starts at "now", rounded
        dlg.time_box.setTime(QTime(7, 45))
        self.tick(dlg, self.b)
        dlg.reject()                                          # Later: no picks, time is kept
        pump()
        self.assertEqual(self.s.focus["ids"], [])
        self.assertEqual(self.s.focus["arrived"], "07:45")
        dlg2 = self.w.open_focus(dlg.now)                     # reopened: shows the time again
        self.assertTrue(dlg2.btn_other.isChecked())
        self.assertEqual(dlg2.arrival(), "07:45")

    def test_weekend_asks_arrival_with_weekend_message(self):
        sat = weekday_on_or_after(TODAY, weekend=True)
        dlg = self.morning(sat, 9, 12)
        self.assertIn(dlg.hello.text(), WEEKEND)
        self.assertFalse(dlg.btn_default.isVisibleTo(dlg))
        self.assertTrue(dlg.time_box.isVisible())
        self.assertEqual(dlg.arrival(), "09:10")

    def test_yesterday_unfinished_are_preticked(self):
        mon = weekday_on_or_after(TODAY)
        self.s.roll_day(mon)
        self.s.set_focus([self.a, self.b], "08:00")
        self.s.set_done(self.a, True)
        tue = weekday_on_or_after(mon + DAY)
        self.w.check_day(at(tue, 0, 0, ))                     # midnight: a new day
        self.assertEqual(self.s.focus["ids"], [])
        self.assertFalse(self.w.history.can_undo())           # no undo back into yesterday
        dlg = self.morning(tue)
        self.assertIsNone(dlg.item_for(self.a))               # done: not offered
        self.assertEqual(dlg.item_for(self.b).checkState(0), Qt.CheckState.Checked)
        self.assertIn("yesterday", dlg.item_for(self.b).text(1))
        self.assertEqual(dlg.picked_ids(), [self.b])

    def test_locked_quests_are_not_offered(self):
        s = self.s
        later = s.add_quest(self.ch, "Assemble prototype", 600, 0, [self.a])    # waits for a
        s.focus["carry"] = [later, self.b]                                       # even if carried
        self.w.commit()
        dlg = self.morning()
        self.assertIsNone(dlg.item_for(later))
        self.assertIsNotNone(dlg.item_for(self.a))
        self.assertEqual(dlg.picked_ids(), [self.b])
        dlg.reject()
        pump()
        self.w.set_done(self.a, True)                          # unlocked: offered again
        pump()
        dlg = self.w.open_focus(dlg.now)
        self.assertIsNotNone(dlg.item_for(later))

    def test_click_row_text_ticks_and_filter(self):
        dlg = self.morning()
        it = dlg.item_for(self.c)
        r = dlg.tree.visualItemRect(it)
        QTest.mouseClick(dlg.tree.viewport(), LEFT, Qt.KeyboardModifier.NoModifier, r.center())
        pump()
        self.assertEqual(dlg.picked_ids(), [self.c])
        self.assertIn("1 picked", dlg.count.text())
        dlg.filter.setText("bolts")
        self.assertTrue(dlg.item_for(self.a).isHidden())
        self.assertFalse(dlg.item_for(self.b).isHidden())

    def test_reopen_keeps_done_focus_quests(self):
        dlg = self.morning()
        self.tick(dlg, self.a)
        self.tick(dlg, self.b)
        dlg.accept()
        pump()
        self.w.set_done(self.a, True)
        pump()
        dlg = self.w.open_focus(dlg.now)
        self.assertIn("1 done today", dlg.count.text())
        self.tick(dlg, self.b, False)
        self.tick(dlg, self.c)
        dlg.accept()
        pump()
        self.assertEqual(self.s.focus["ids"], [self.a, self.c])


class TestMiniFocusTab(WindowCase):
    def test_focus_tab(self):
        self.s.roll_day(TODAY)
        self.s.set_focus([self.b, self.a])
        self.s.set_done(self.a, True)
        self.w.commit()
        self.w.toggle_mini()
        pump()
        m = self.w.mini
        kinds = lambda: [(r.__class__.__name__, r.qid) for r in m.rows if hasattr(r, "qid")]
        self.assertIn(("MiniRow", self.c), kinds())                       # All tab
        QTest.mouseClick(m.tab_focus, LEFT)
        pump()
        self.assertEqual(kinds(), [("MiniRow", self.b), ("DoneRow", self.a)])
        self.assertEqual(m.tab_focus.text(), "Focus 1/2")
        self.assertIn("1 of 2 done", m.count.text())
        self.assertFalse(m.done_head.isVisible())
        self.assertEqual(Settings(self.w.settings.path).get("mini_tab"), "focus")
        m.quick.setText("Call supplier")
        m.quick_add()
        pump()
        new = self.s.focus["ids"][-1]
        self.assertEqual(self.s.quests[new]["title"], "Call supplier")
        QTest.mouseClick(m.tab_all, LEFT)
        pump()
        self.assertEqual(Settings(self.w.settings.path).get("mini_tab"), "all")

    def test_empty_focus_tab_offers_picker(self):
        self.w.settings.set("mini_tab", "focus")
        self.w.toggle_mini()
        pump()
        m = self.w.mini
        btns = [r for r in m.rows if r.__class__.__name__ == "QPushButton"]
        self.assertEqual(len(btns), 1)
        self.w.store.daily["morning_asked"] = TODAY.isoformat()
        QTest.mouseClick(btns[0], LEFT)
        pump()
        self.assertIsNotNone(self.w.focus_dlg)


if __name__ == "__main__":
    unittest.main()
