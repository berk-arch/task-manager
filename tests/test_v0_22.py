"""v0.22: the easter eggs."""
import datetime
import os
import random
import sys
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from PySide6.QtCore import Qt                                     # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel                # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import eggs as E                                   # noqa: E402
from questline import map_items as MI                             # noqa: E402
from questline.eggs_ui import NoteWindow, Celebration             # noqa: E402
from questline.endday_ui import EndDayDialog                      # noqa: E402
from questline.window_eggs import KEY_NAMES                       # noqa: E402

from test_phase12 import WindowCase, pump, TODAY, at              # noqa: E402

D = datetime.date
MON = D(2026, 12, 7)        # a Monday
FRI = D(2026, 12, 11)


class TestRules(unittest.TestCase):
    def test_secret_code(self):
        k = E.KeyCode()
        for name in E.KONAMI[:-1]:
            self.assertFalse(k.feed(name))
        self.assertTrue(k.feed("A"))
        self.assertFalse(k.feed("A"))                   # starts over
        for name in ["Up"] + E.KONAMI:                  # an extra key in front is fine
            done = k.feed(name)
        self.assertTrue(done)

    def test_title_clicks(self):
        c = E.Clicks()
        self.assertFalse(any(c.click(t) for t in (0, 0.5, 1, 1.5)))
        self.assertTrue(c.click(2.9))
        c2 = E.Clicks()
        self.assertFalse(any(c2.click(t) for t in (0, 1, 2, 3, 9)))     # too slow

    def test_once(self):
        st = {}
        self.assertTrue(E.once(st, "x", "2026-12-11"))
        self.assertFalse(E.once(st, "x", "2026-12-11"))
        self.assertTrue(E.once(st, "x", "2026-12-12"))

    def test_night_watch_once_per_evening(self):
        st = {}
        self.assertFalse(E.night_watch(st, datetime.datetime(2026, 12, 11, 20, 59)))
        self.assertTrue(E.night_watch(st, datetime.datetime(2026, 12, 11, 21, 0)))
        self.assertFalse(E.night_watch(st, datetime.datetime(2026, 12, 12, 1, 30)))   # same evening
        self.assertFalse(E.night_watch(st, datetime.datetime(2026, 12, 12, 10, 0)))
        self.assertTrue(E.night_watch(st, datetime.datetime(2026, 12, 12, 22, 0)))

    def test_weekly_question_one_weekday(self):
        st = {}
        rng = random.Random(3)
        hits = [d for d in (MON + datetime.timedelta(days=i) for i in range(7))
                if E.faith_due(st, d, rng)]
        self.assertEqual(len(hits), 1)
        self.assertLess(hits[0].weekday(), 5)
        self.assertFalse(E.faith_due(st, hits[0], rng))        # once
        nxt = [d for d in (MON + datetime.timedelta(days=7 + i) for i in range(7))
               if E.faith_due(st, d, rng)]
        self.assertEqual(len(nxt), 1)                          # a new week, a new day

    def test_weekly_question_week_seen_late(self):
        st = {}
        self.assertTrue(E.faith_due(st, FRI, random.Random(0)))    # Friday: only Friday left
        self.assertFalse(E.faith_due({}, FRI + datetime.timedelta(days=1)))      # Saturday

    def test_deleted_count(self):
        st = {}
        self.assertFalse(E.add_deleted(st, FRI, 3))
        self.assertFalse(E.add_deleted(st, FRI, 2))
        self.assertTrue(E.add_deleted(st, FRI, 1))             # the 6th
        self.assertFalse(E.add_deleted(st, FRI, 4))            # once a day
        self.assertFalse(E.add_deleted(st, FRI + datetime.timedelta(days=1), 5))
        self.assertTrue(E.add_deleted(st, FRI + datetime.timedelta(days=1), 1))

    def test_streaks(self):
        st = {}
        self.assertFalse(E.quest_machine(st, FRI, 9))
        self.assertTrue(E.quest_machine(st, FRI, 10))
        self.assertFalse(E.quest_machine(st, FRI, 11))
        self.assertFalse(E.time_traveller(st, FRI, 9))
        self.assertTrue(E.time_traveller(st, FRI, 10))


class EggCase(WindowCase):
    def setUp(self):
        super().setUp()
        self.w.calm = False
        self.clock = at(TODAY, 10, 0)
        self.w.settings.get("eggs").clear()     # setting up after 21:00 must not count

    def tearDown(self):
        self.w.egg_close_all()
        super().tearDown()

    def notes(self):
        return [w for w in self.w.egg_windows if w.isVisible()]


class TestWindow(EggCase):
    def test_secret_code_shimmers_every_card(self):
        w = self.w
        now = [100.0]
        MI.clock = lambda: now[0]
        try:
            for name in E.KONAMI:
                key = next(k for k, v in KEY_NAMES.items() if v == name)
                w.egg_key(key)
            self.assertEqual(w.statusBar().currentMessage(), E.CHEAT_LINE)
            self.assertTrue(all(n.shine == 1.0 for n in w.nodes.values()))
            w.tick()
            self.assertTrue(all(n.shine == 1.0 for n in w.nodes.values()))
            now[0] += 0.5
            w.tick()
            self.assertTrue(all(abs(n.shine - 0.5) < 1e-6 for n in w.nodes.values()))
            now[0] += 0.6                       # one second by the clock: over, however few frames
            w.tick()
            self.assertTrue(all(n.shine == 0.0 for n in w.nodes.values()))
            w.tick()
            self.assertFalse(w.timer.isActive() and any(n.shine for n in w.nodes.values()))
        finally:
            MI.clock = time.monotonic

    def test_secret_code_typed_on_the_map(self):
        w = self.w
        from PySide6.QtTest import QTest
        keys = {"Up": Qt.Key.Key_Up, "Down": Qt.Key.Key_Down, "Left": Qt.Key.Key_Left,
                "Right": Qt.Key.Key_Right, "B": Qt.Key.Key_B, "A": Qt.Key.Key_A}
        w.view.setFocus()
        for name in E.KONAMI:
            QTest.keyClick(w.view, keys[name])
        self.assertEqual(w.statusBar().currentMessage(), E.CHEAT_LINE)

    def test_calm_mode_no_shimmer(self):
        w = self.w
        w.calm = True
        w.egg_cheat()
        self.assertTrue(all(n.shine == 0.0 for n in w.nodes.values()))
        self.assertEqual(w.statusBar().currentMessage(), E.CHEAT_LINE)

    def test_title_clicks(self):
        w = self.w
        for t in range(5):
            w.egg_title_click(100 + t * 0.3)
        self.assertIn(w.statusBar().currentMessage(), E.TITLE_LINES)
        title = w.findChild(QLabel, "appTitle")
        from PySide6.QtTest import QTest
        w.statusBar().clearMessage()
        for _ in range(5):
            QTest.mouseClick(title, Qt.MouseButton.LeftButton)
        self.assertIn(w.statusBar().currentMessage(), E.TITLE_LINES)

    def test_time_traveller(self):
        w, s = self.w, self.s
        for i in range(10):
            s.set_importance(self.a, i % 4)
            w.commit()
        for _ in range(10):
            w.undo()
        self.assertEqual(w.statusBar().currentMessage(), E.TIME_TRAVELLER)
        self.assertEqual(w.settings.get("eggs")["time_traveller"], self.clock.date().isoformat())

    def test_a_change_breaks_the_undo_streak(self):
        w, s = self.w, self.s
        for i in range(12):
            s.set_importance(self.a, i % 4)
            w.commit()
        for _ in range(6):
            w.undo()
        s.set_importance(self.b, 3)
        w.commit()
        for _ in range(4):
            w.undo()
        self.assertNotEqual(w.statusBar().currentMessage(), E.TIME_TRAVELLER)

    def test_quest_machine(self):
        w, s = self.w, self.s
        ids = [s.add_quest(self.ch, "Q%d" % i, 0, 300 + 120 * i) for i in range(10)]
        w.commit()
        for qid in ids:
            w.set_done(qid, True)
            pump()
        self.assertEqual(w.statusBar().currentMessage(), E.QUEST_MACHINE)

    def test_chapter_cleared(self):
        w, s = self.w, self.s
        s.complete_many([self.a, self.b])
        w.commit()
        pump()
        self.assertIsNone(w.egg_party)
        w.set_done(self.c, True)
        pump()
        self.assertIsInstance(w.egg_party, Celebration)
        self.assertIn(s.chapter(self.ch)["name"], w.egg_party.chapter)
        self.assertTrue(w.egg_party.bits)                       # confetti
        self.assertTrue(w.egg_party.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))

    def test_chapter_cleared_calm_has_no_confetti(self):
        w, s = self.w, self.s
        w.calm = True
        s.complete_many([self.a, self.b])
        w.set_done(self.c, True)
        pump()
        self.assertEqual(w.egg_party.bits, [])

    def test_inbox_is_never_cleared(self):
        w, s = self.w, self.s
        qid = s.add_to_inbox("Idea")
        w.set_done(qid, True)
        pump()
        self.assertIsNone(w.egg_party)

    def test_sixth_deleted_quest(self):
        w, s = self.w, self.s
        ids = [s.add_quest(self.ch, "Q%d" % i, 0, 300 + 120 * i) for i in range(6)]
        w.commit()
        for qid in ids[:5]:
            s.delete_quest(qid)
        pump()
        self.assertEqual(self.notes(), [])
        s.delete_quest(ids[5])
        pump()
        notes = self.notes()
        self.assertEqual(len(notes), 1)
        texts = [lab.text() for lab in notes[0].labels]
        self.assertEqual(tuple(texts), E.SM_LINES)
        self.assertFalse(notes[0].isModal())
        self.assertEqual(w.settings.get("eggs")["deleted"], 6)

    def test_night_watch(self):
        w, s = self.w, self.s
        self.clock = at(TODAY, 21, 30)
        s.set_importance(self.a, 2)
        w.commit()
        pump()
        self.assertEqual(w.statusBar().currentMessage(), E.NIGHT_LINE)
        w.statusBar().clearMessage()
        s.set_importance(self.a, 3)
        w.commit()
        pump()
        self.assertEqual(w.statusBar().currentMessage(), "")    # once per evening

    def test_weekly_question_after_the_end_window(self):
        w = self.w
        st = w.settings.get("eggs")
        day = self.clock.date()
        st.update(faith_week=E.week_key(day), faith_day=day.weekday())
        if day.weekday() > 4:
            return                                      # weekends never ask
        dlg = w.open_end(self.clock)
        dlg.reject()                                    # "Later" closes it too
        pump()
        notes = self.notes()
        self.assertEqual(len(notes), 1)
        self.assertEqual(tuple(lab.text() for lab in notes[0].labels), E.FAITH_LINES)
        self.assertEqual(notes[0].labels[1].alignment() & Qt.AlignmentFlag.AlignRight,
                         Qt.AlignmentFlag.AlignRight)   # Arabic on the right
        w.egg_close_all()
        dlg = w.open_end(self.clock)
        dlg.reject()
        pump()
        self.assertEqual(self.notes(), [])              # once that day

    def test_friday_line(self):
        dlg = EndDayDialog(self.s, self.w.settings, at(FRI, 16, 0))
        self.assertIsNotNone(dlg.weekend)
        self.assertEqual(dlg.weekend.text(), E.WEEKEND_LINE)
        dlg2 = EndDayDialog(self.s, self.w.settings, at(MON, 16, 0))
        self.assertIsNone(dlg2.weekend)
        dlg.deleteLater()
        dlg2.deleteLater()

    def test_note_window(self):
        n = NoteWindow(E.FAITH_LINES)
        n.show()
        pump()
        self.assertFalse(n.isModal())
        n.close()


if __name__ == "__main__":
    unittest.main()
