"""Phase 19: the calendar view (quests by date, drag a chip to move its deadline)."""
import datetime
import json
import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from PySide6.QtWidgets import QApplication, QLabel                 # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import calview as C                                # noqa: E402
from questline.store import Store                                 # noqa: E402
from questline.settings import Settings                           # noqa: E402
from questline.help import help_dialog                            # noqa: E402

from test_phase12 import WindowCase, pump, TODAY, DAY             # noqa: E402

D = datetime.date


def iso(d):
    return d.isoformat()


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.s = Store(os.path.join(self.dir, "quests.json"))
        self.s.quests.clear()
        self.ch = next(c["id"] for c in self.s.chapters if not c.get("special"))
        self.now = datetime.datetime(2026, 12, 9, 10, 0)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def add(self, title, due="", time="", cid=None):
        qid = self.s.add_quest(cid or self.ch, title, 0, 0)
        if due:
            self.s.set_due(qid, due, time)
        return qid


class TestDays(unittest.TestCase):
    def test_month_is_six_whole_weeks_from_monday(self):
        days = C.shown_days("month", D(2026, 12, 9))
        self.assertEqual(len(days), 42)
        self.assertEqual(days[0], D(2026, 11, 30))          # the Monday before 1 Dec
        self.assertEqual(days[0].weekday(), 0)
        self.assertIn(D(2026, 12, 31), days)

    def test_week(self):
        days = C.shown_days("week", D(2026, 12, 9))
        self.assertEqual(days[0], D(2026, 12, 7))
        self.assertEqual(days[-1], D(2026, 12, 13))

    def test_paging(self):
        self.assertEqual(C.shift("month", D(2026, 12, 9), 1), D(2027, 1, 1))
        self.assertEqual(C.shift("month", D(2026, 1, 31), -1), D(2025, 12, 1))
        self.assertEqual(C.shift("week", D(2026, 12, 9), -1), D(2026, 12, 2))

    def test_titles(self):
        self.assertEqual(C.title("month", D(2026, 12, 9)), "December 2026")
        self.assertEqual(C.title("week", D(2026, 12, 9)), "7 – 13 Dec 2026")
        self.assertEqual(C.title("week", D(2026, 12, 30)), "28 Dec 2026 – 3 Jan 2027")
        self.assertEqual(C.title("week", D(2026, 11, 30)), "30 Nov – 6 Dec 2026")
        self.assertEqual(C.day_name(D(2026, 12, 11)), "Fri 11 Dec")


class TestPlacing(StoreCase):
    def test_open_on_deadline_done_on_finish_day_cancelled_left_out(self):
        s = self.s
        a = self.add("Later", "2026-12-10")
        b = self.add("Urgent", "2026-12-10", "09:00")
        c = self.add("Done early", "2026-12-20")
        s.set_done(c, True)
        s.quests[c]["done_at"] = "2026-12-08T15:00:00"
        x = self.add("Cancelled", "2026-12-10")
        s.cancel_quests([x])
        self.add("Far away", "2027-05-01")
        self.add("No deadline")
        days = C.shown_days("month", D(2026, 12, 9))
        got = C.by_day(s, days, [self.ch], self.now)
        self.assertEqual(got[D(2026, 12, 10)], [b, a])          # the timed one first
        self.assertEqual(got[D(2026, 12, 8)], [c])              # where it was finished
        self.assertNotIn(D(2026, 12, 20), got)
        self.assertEqual(sum(len(v) for v in got.values()), 3)

    def test_other_chapters_only_with_all(self):
        s = self.s
        other = s.add_chapter("Other")
        o = self.add("Elsewhere", "2026-12-10", cid=other)
        days = C.shown_days("week", D(2026, 12, 9))
        self.assertEqual(C.by_day(s, days, [self.ch], self.now), {})
        self.assertEqual(C.by_day(s, days, None, self.now), {D(2026, 12, 10): [o]})

    def test_undated_list(self):
        s = self.s
        n = self.add("No deadline")
        self.add("Dated", "2026-12-10")
        d = self.add("Done, no deadline")
        s.set_done(d, True)
        self.assertEqual(C.undated(s, [self.ch]), [n])

    def test_highlight_rules_match_the_map(self):
        s = self.s
        late = self.add("Late", "2026-12-01")
        high = self.add("Big")
        s.set_importance(high, 2)
        self.assertTrue(C.matches(s, late, "__overdue__", self.now))
        self.assertFalse(C.matches(s, high, "__overdue__", self.now))
        self.assertTrue(C.matches(s, high, "__high__", self.now))
        self.assertTrue(C.matches(s, late, "", self.now))
        self.assertTrue(C.matches(s, late, "__week__", self.now))


class TestMoving(StoreCase):
    def test_move_keeps_the_time(self):
        q = self.add("Meeting", "2026-12-10", "14:00")
        self.assertTrue(C.move_due(self.s, q, D(2026, 12, 15)))
        self.assertEqual((self.s.quests[q]["due"], self.s.quests[q]["due_time"]), ("2026-12-15", "14:00"))
        self.assertFalse(C.move_due(self.s, q, D(2026, 12, 15)))     # same day: nothing to do

    def test_remove_and_give(self):
        q = self.add("Meeting", "2026-12-10", "14:00")
        self.assertTrue(C.move_due(self.s, q, None))
        self.assertEqual((self.s.quests[q]["due"], self.s.quests[q]["due_time"]), ("", ""))
        self.assertTrue(C.move_due(self.s, q, D(2026, 12, 11)))
        self.assertEqual(self.s.quests[q]["due"], "2026-12-11")

    def test_done_quests_stay_put(self):
        q = self.add("Finished", "2026-12-10")
        self.s.set_done(q, True)
        self.assertFalse(C.can_move(self.s, q))
        self.assertFalse(C.move_due(self.s, q, D(2026, 12, 12)))
        self.assertEqual(self.s.quests[q]["due"], "2026-12-10")


class TestSettings(unittest.TestCase):
    def test_bad_values_fall_back(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "settings.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"calendar_view": "year", "calendar_all": 1}, f)
            st = Settings(p)
            self.assertEqual(st.get("calendar_view"), "month")
            self.assertIs(st.get("calendar_all"), True)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class CalCase(WindowCase):
    def setUp(self):
        super().setUp()
        self.w.cal.anchor = TODAY
        self.w.cal.view = "month"

    def due(self, qid, d, t=""):
        self.s.set_due(qid, iso(d), t)
        self.w.commit()
        self.w.refresh_all()

    def open_cal(self):
        self.w.show_calendar(True)
        pump()


class TestWindow(CalCase):
    def test_switch_with_button_and_ctrl_k(self):
        w = self.w
        self.assertFalse(w.calendar_shown())
        w.btn_cal.click()
        pump()
        self.assertTrue(w.calendar_shown())
        self.assertTrue(w.btn_cal.isChecked())
        self.assertTrue(w.cal.isVisible())
        self.assertFalse(w.view.isVisible())
        w.show_calendar(False)
        pump()
        self.assertFalse(w.calendar_shown())
        self.assertFalse(w.btn_cal.isChecked())
        self.assertTrue(w.view.isVisible())

    def test_nothing_is_worked_out_while_hidden(self):
        w = self.w
        calls = []
        w.cal.refresh = lambda: calls.append(1)
        self.due(self.a, TODAY)
        w.refresh_due_states()
        self.assertEqual(calls, [])
        w.show_calendar(True)
        self.assertEqual(calls, [1])

    def test_chips_follow_the_data(self):
        w = self.w
        self.due(self.a, TODAY + DAY)
        self.open_cal()
        self.assertEqual(w.cal.by_day.get(TODAY + DAY), [self.a])
        self.assertEqual(w.cal.info[self.a]["state"], "soon")
        self.due(self.b, TODAY + DAY)                   # a change refreshes it while shown
        self.assertIn(self.b, w.cal.by_day[TODAY + DAY])
        self.assertEqual(w.cal.undated.count(), 1)      # c has no deadline
        self.assertTrue(w.cal.undated_head.text().startswith("NO DEADLINE  (1)"))

    def test_drag_to_another_day_and_undo(self):
        w = self.w
        self.due(self.a, TODAY + DAY, "10:30")
        self.open_cal()
        target = TODAY + 3 * DAY
        self.assertTrue(w.cal_move(self.a, target))
        pump()
        self.assertEqual(self.s.quests[self.a]["due"], iso(target))
        self.assertEqual(self.s.quests[self.a]["due_time"], "10:30")
        self.assertIn("Ctrl+Z", w.statusBar().currentMessage())
        if target in w.cal.by_day:
            self.assertIn(self.a, w.cal.by_day[target])
        w.undo()
        pump()
        self.assertEqual(self.s.quests[self.a]["due"], iso(TODAY + DAY))

    def test_no_deadline_list_both_ways(self):
        w = self.w
        self.open_cal()
        w.cal_move(self.c, TODAY)                       # from the list onto today
        pump()
        self.assertEqual(self.s.quests[self.c]["due"], iso(TODAY))
        ids = [w.cal.undated.item(i).data(256) for i in range(w.cal.undated.count())]
        self.assertNotIn(self.c, ids)
        w.cal_move(self.c, None)                        # back onto the list
        pump()
        self.assertEqual(self.s.quests[self.c]["due"], "")

    def test_click_selects_and_double_click_opens_the_map(self):
        w = self.w
        self.due(self.b, TODAY)
        self.open_cal()
        r = w.cal.grid.chip_rect(self.b)
        self.assertIsNotNone(r)
        self.assertEqual(w.cal.grid.chip_at(r.center()), self.b)
        self.assertEqual(w.cal.grid.date_at(r.center()), TODAY)
        w.cal_select(self.b)
        self.assertEqual(w.selected, self.b)
        self.assertEqual(w.panel_qid, self.b)
        self.assertEqual(w.stack.currentIndex(), 1)
        self.assertTrue(w.nodes[self.b].isSelected())   # the map agrees
        w.cal_select(None)
        self.assertIsNone(w.selected)
        w.cal_open(self.b)
        pump()
        self.assertFalse(w.calendar_shown())
        self.assertEqual(w.selected, self.b)

    def test_all_chapters_follows_the_quest(self):
        w, s = self.w, self.s
        other = s.add_chapter("Other")
        o = s.add_quest(other, "Elsewhere", 0, 0)
        self.due(o, TODAY)
        self.open_cal()
        self.assertNotIn(o, w.cal.info)
        w.cal.all_tick.setChecked(True)
        self.assertIn(o, w.cal.info)
        self.assertEqual(w.cal.info[o]["chapter"], "Other")
        w.cal_select(o)
        self.assertEqual(w.cur, other)
        self.assertEqual(w.selected, o)
        self.assertTrue(w.settings.get("calendar_all"))
        rows = {w.cal.undated.item(i).data(256): w.cal.undated.item(i)
                for i in range(w.cal.undated.count())}
        self.assertEqual(rows[self.c].text(), "Write report")      # the title alone ...
        self.assertTrue(rows[self.c].data(257))                   # ... its chapter apart
        h_all = w.cal.undated.visualItemRect(rows[self.c]).height()
        w.cur = self.ch                                            # back to the first chapter
        w.cal.all_tick.setChecked(False)
        row = w.cal.undated.item(0)
        self.assertEqual(row.data(257), "")                        # one chapter: not shown
        self.assertLess(w.cal.undated.visualItemRect(row).height(), h_all)

    def test_busy_day_shows_more_and_opens_its_week(self):
        w, s = self.w, self.s
        for i in range(12):
            s.set_due(s.add_quest(self.ch, "Busy %d" % i, 0, 600 + i * 120), iso(TODAY))
        w.commit()
        w.refresh_all()
        self.open_cal()
        g = w.cal.grid
        self.assertEqual(len(g.mores), 1)
        r, d, n = g.mores[0]
        self.assertEqual(d, TODAY)
        shown = sum(1 for _r, q in g.chips if q in w.cal.by_day[TODAY])
        self.assertEqual(shown + n, 12)
        w.cal.show_week_of(d)
        self.assertEqual(w.cal.view, "week")
        self.assertEqual(len(w.cal.days), 7)
        self.assertEqual(w.settings.get("calendar_view"), "week")

    def test_paging_and_today(self):
        w = self.w
        self.open_cal()
        w.cal.step(1)
        self.assertNotIn(TODAY, w.cal.days)
        w.cal.go_today()
        self.assertIn(TODAY, w.cal.days)

    def test_highlight_box_fades_chips(self):
        w = self.w
        self.due(self.a, TODAY - DAY)
        self.due(self.b, TODAY + 5 * DAY)
        self.open_cal()
        w.filter_combo.setCurrentIndex(w.filter_combo.findData("__overdue__"))
        w.on_filter_changed(w.filter_combo.currentIndex())
        self.assertTrue(w.cal.info[self.a]["match"])
        self.assertFalse(w.cal.info[self.b]["match"])

    def test_done_today_is_ticked_on_today(self):
        w = self.w
        self.open_cal()
        w.set_done(self.a, True)
        pump()
        self.assertIn(self.a, w.cal.by_day.get(TODAY, []))
        self.assertTrue(w.cal.info[self.a]["done"])

    def test_help_has_a_calendar_picture_when_open(self):
        w = self.w
        self.due(self.a, TODAY)
        self.open_cal()
        w.open_quest(self.a)            # back on the map ...
        w.show_calendar(True)           # ... and the calendar again, with a quest selected
        pump()
        dlg = help_dialog(w, page=1)
        dlg.show()
        pump()
        pictures = [lab for lab in dlg.findChildren(QLabel)
                    if lab.pixmap() is not None and not lab.pixmap().isNull()]
        self.assertEqual(len(pictures), 3)      # main window, quest panel, calendar (map hidden)
        text = " ".join(lab.text() for lab in dlg.findChildren(QLabel))
        for name in ("Quest chip", "No-deadline list", "Calendar button"):
            self.assertIn(name, text)
        dlg.close()


if __name__ == "__main__":
    unittest.main()
