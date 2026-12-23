"""v0.27: milestones (format v11) and the milestone timeline."""
import datetime
import json
import os
import unittest

from base import app, pump, tmp_dir
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

from questline import timeline as T
from questline.store import Store, migrate
from questline.team import quest_message
from test_editing import WindowCase

NOW = datetime.datetime(2026, 12, 16, 15, 0)
TODAY = NOW.date()


def day(n):
    return (TODAY + datetime.timedelta(days=n)).isoformat()


class TestFormat(unittest.TestCase):
    def test_older_file_is_upgraded_and_kept(self):
        path = os.path.join(tmp_dir(self), "quests.json")
        s = Store(path)
        qid = s.add_quest(s.chapters[0]["id"], "Old", 0, 0)
        d = s.to_dict()
        d["version"] = 10
        for q in d["quests"]:
            del q["milestone"]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        s = Store(path)
        self.assertIs(s.quests[qid]["milestone"], False)
        self.assertTrue(os.path.exists(path + ".v10.bak"))
        s.set_milestone(qid, True)
        s.save()
        self.assertIs(Store(path).quests[qid]["milestone"], True)
        d = s.to_dict()
        d["quests"][0]["milestone"] = "yes"                 # nonsense in the file
        self.assertIs(migrate(d)["quests"][0]["milestone"], False)

    def test_teammates_on_older_versions_see_no_difference(self):
        s = Store(os.path.join(tmp_dir(self), "quests.json"))
        qid = s.add_quest(s.chapters[0]["id"], "Send me", 0, 0)
        plain = quest_message(s.quests[qid], "t", "A", "B", NOW)
        s.set_milestone(qid, True)
        marked = quest_message(s.quests[qid], "t", "A", "B", NOW)
        plain.pop("mid"), marked.pop("mid")
        self.assertEqual(plain, marked)


class TestWorkingOut(unittest.TestCase):
    def test_labels_never_overlap(self):
        for gap in (0, 5, 40, 90, 300):
            spans = [(i * gap, i * gap + 200) for i in range(20)]
            spots = T.place(spans, 5, 5)
            for i, a in enumerate(spots):
                for j in range(i + 1, 20):
                    if a and a == spots[j]:
                        self.assertGreaterEqual(spans[j][0], spans[i][1])
        self.assertEqual(sum(1 for s in T.place([(0, 200)] * 20, 5, 5) if s), 10)
        self.assertEqual(T.place([(0, 9)], 0, 0), [None])

    def test_range_zoom_and_dates(self):
        lo, hi = T.fit_range([], TODAY)
        self.assertTrue(lo < TODAY.toordinal() < hi and hi - lo >= 30)
        far = datetime.date(2027, 6, 1)
        lo, hi = T.fit_range([far], TODAY)
        self.assertTrue(lo < TODAY.toordinal() and far.toordinal() < hi)
        at = lo + (hi - lo) * 0.3
        a, b = T.zoom((lo, hi), 0.5, at)
        self.assertAlmostEqual((at - a) / (b - a), 0.3)
        self.assertAlmostEqual(b - a, (hi - lo) / 2)
        for factor, days in ((0.0001, T.MIN_DAYS), (10000, T.MAX_DAYS)):
            a, b = T.zoom((lo, hi), factor, at)
            self.assertAlmostEqual(b - a, days)
        for span in (7, 20, 60, 200, 700, 3660):
            marks = T.ticks((lo, lo + span), 900)
            self.assertTrue(1 <= len(marks) <= 15, span)
            self.assertTrue(all(lo <= d <= lo + span for d, _t in marks))
        self.assertTrue(all(datetime.date.fromordinal(d).weekday() == 0
                            for d, _t in T.ticks((lo, lo + 60), 700)))


class TestWindow(WindowCase):
    def setUp(self):
        super().setUp()
        self.w.now_fn = lambda: NOW
        s = self.s = self.w.store
        s.set_due(self.a, day(1))
        s.set_due(self.b, day(20))              # waits for Alpha
        s.set_due(self.c, day(-3))
        for q in (self.a, self.b, self.c, self.d):
            s.set_milestone(q, True)
        self.w.commit()
        self.w.refresh_all()

    def open(self):
        self.w.show_page("time")
        pump()
        self.w.time.chart.grab()
        return self.w.time

    def spot(self, t, qid):
        return next(c for m, c, _b in t.chart.spots if m["id"] == qid)

    def test_states_and_side_list(self):
        t = self.open()
        got = {m["id"]: (m["state"], m["locked"]) for m in t.chart.items}
        self.assertEqual(got, {self.c: ("overdue", False), self.a: ("soon", False),
                               self.b: ("later", True)})
        self.assertEqual([m["id"] for m in t.undated], [self.d])
        b = next(m for m in t.chart.items if m["id"] == self.b)
        self.assertEqual(b["waits"], ["Alpha"])
        self.assertIn("Alpha", t.tooltip(b))
        self.s.set_done(self.a, True)
        self.s.set_done(self.d, True)           # no deadline: sits on the day it was done
        self.s.quests[self.c]["cancelled"] = "2026-12-16T10:00"
        self.w.schedule_refresh()
        pump()
        got = {m["id"]: (m["state"], m["locked"]) for m in t.chart.items}
        self.assertEqual(got, {self.a: ("done", False), self.b: ("later", False),
                               self.d: ("done", False)})
        self.assertFalse(t.side.isVisible())

    def test_tick_menus_card_and_undo(self):
        w = self.w
        w.open_quest(self.a)
        pump()
        self.assertTrue(w.mile_check.isChecked())
        self.assertTrue(w.nodes[self.a].milestone)
        w.mile_check.click()
        pump()
        self.assertFalse(self.q(self.a)["milestone"])
        self.assertFalse(w.nodes[self.a].milestone)     # the card was redrawn
        w.undo()
        pump()
        self.assertTrue(self.q(self.a)["milestone"])

        def pick(fill, name):
            menu, acts = QMenu(), {}

            def add(text, fn, parent=menu):
                a = parent.addAction(text)
                acts[text] = fn
                return a
            fill(menu, add)
            acts[name]()
            pump()
        pick(lambda m, add: w.quest_menu(m, add, self.a), "Milestone")
        self.assertFalse(self.q(self.a)["milestone"])
        w.sel_set = [self.a, self.c]
        w.selected = None
        w.refresh_all()
        self.assertEqual(w.m_mile.checkState(), Qt.CheckState.PartiallyChecked)
        pick(w.bulk_menu, "Milestones")
        self.assertTrue(self.q(self.a)["milestone"] and self.q(self.c)["milestone"])

    def test_pages_and_nothing_worked_out_while_hidden(self):
        w = self.w
        calls = []
        real = w.time.refresh
        w.time.refresh = lambda: (calls.append(1), real())
        w.schedule_refresh()
        pump()
        self.assertEqual(calls, [])
        menu = w.page_menu()
        menu.actions()[2].trigger()
        menu.close()
        pump()
        self.assertEqual((w.page(), w.btn_cal.isChecked(), len(calls)), ("time", True, 1))
        w.show_calendar(True)
        self.assertEqual(w.page(), "cal")
        w.show_page("map")
        self.assertFalse(w.btn_cal.isChecked())

    def test_click_and_double_click(self):
        t = self.open()
        QTest.mouseClick(t.chart, Qt.MouseButton.LeftButton, pos=self.spot(t, self.c).toPoint())
        pump()
        self.assertEqual((self.w.selected, self.w.page()), (self.c, "time"))
        QTest.mouseDClick(t.chart, Qt.MouseButton.LeftButton, pos=self.spot(t, self.b).toPoint())
        pump()
        self.assertEqual((self.w.selected, self.w.page()), (self.b, "map"))

    def test_wheel_drag_and_show_all(self):
        t = self.open()
        lo, hi = t.chart.range
        c = self.spot(t, self.a)
        ev = QWheelEvent(c, QPointF(t.chart.mapToGlobal(c.toPoint())), QPoint(0, 0), QPoint(0, 120),
                         Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                         Qt.ScrollPhase.NoScrollPhase, False)
        app.sendEvent(t.chart, ev)
        a, b = t.chart.range
        self.assertLess(b - a, hi - lo)
        self.assertAlmostEqual(t.chart.x_of(TODAY.toordinal() + 1), c.x(), 3)
        self.w.schedule_refresh()               # a change keeps your zoom
        pump()
        self.assertEqual(t.chart.range, (a, b))
        QTest.mousePress(t.chart, Qt.MouseButton.LeftButton, pos=QPoint(300, 60))
        QTest.mouseMove(t.chart, QPoint(200, 60))
        QTest.mouseRelease(t.chart, Qt.MouseButton.LeftButton, pos=QPoint(200, 60))
        self.assertGreater(t.chart.range[0], a)
        t.fit()
        self.assertEqual(t.chart.range, (lo, hi))

    def test_a_full_line_stays_inside_the_page(self):
        for i in range(40):
            q = self.s.add_quest(self.ch, "Milestone number %d" % i, 0, 0)
            self.s.set_milestone(q, True)
            self.s.set_due(q, day(i // 4))
        t = self.open()
        for h in (220, 400, 900):
            spots = t.chart.arrange(700, h)
            boxes = [b for _m, _c, b in spots if b is not None]
            self.assertEqual(len(spots), 43)            # no room for a title: still a diamond
            self.assertTrue(boxes)
            for i, b in enumerate(boxes):
                self.assertTrue(b.top() >= 45 and b.bottom() <= h and b.right() <= 700)
                self.assertFalse(any(b.intersects(o) for o in boxes[i + 1:]))

    def test_chapter_filter(self):
        o = self.s.add_quest(self.other_ch, "Other", 0, 0)
        self.s.set_milestone(o, True)
        self.s.set_due(o, day(5))
        t = self.open()
        self.assertEqual(len(t.chart.items), 4)
        t.chapter_chosen(t.chapter_box.findData(self.other_ch))
        self.assertEqual([m["id"] for m in t.chart.items], [o])
        self.s.quests.pop(o)
        self.s.chapters = [c for c in self.s.chapters if c["id"] != self.other_ch]
        t.refresh()                             # the chapter was deleted: back to all
        self.assertEqual((t.cid, len(t.chart.items)), ("", 3))

    def test_save_picture(self):
        t = self.open()
        path = os.path.join(tmp_dir(self), "line")
        t.pick_file_fn = lambda start: ""
        self.assertIsNone(t.save_picture())
        t.pick_file_fn = lambda start: path
        self.assertEqual(t.save_picture(), path + ".png")
        img = QImage(path + ".png")
        self.assertGreaterEqual(img.width(), 1800)
        t.pick_file_fn = lambda start: os.path.join(path, "no", "folder.png")
        self.assertIsNone(t.save_picture())


if __name__ == "__main__":
    unittest.main()
