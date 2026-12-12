"""v0.14.1: time box arrows (every box, also after 23:00), the slimmer top bar, the new day
answers (5 steps + feeling) and their log line, old v0.14 answers, and the Arabic lines."""
import datetime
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
from PySide6.QtWidgets import (QApplication, QPushButton, QStyle,  # noqa: E402
                               QStyleOptionSpinBox)

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import window as W                                # noqa: E402
from questline import endday as E                                # noqa: E402
from questline.dialogs import TimeBox, DeadlineDialog            # noqa: E402
from questline.endday_ui import EndDaySettingsDialog             # noqa: E402
from questline.focus import WELCOME, greeting                    # noqa: E402
from questline.focus_ui import FocusDialog, FocusSettingsDialog  # noqa: E402
from questline.reminders_ui import ReminderSettingsDialog        # noqa: E402
from questline.settings import Settings                          # noqa: E402
from questline.store import Store, clean_daily                   # noqa: E402
from questline.theme import QSS                                  # noqa: E402

app.setStyleSheet(QSS)
LEFT = Qt.MouseButton.LeftButton
TODAY = datetime.date.today()
DAY = datetime.timedelta(days=1)


def pump(n=4):
    for _ in range(n):
        app.processEvents()


def click_arrow(box, up):
    opt = QStyleOptionSpinBox()
    box.initStyleOption(opt)
    sc = QStyle.SubControl.SC_SpinBoxUp if up else QStyle.SubControl.SC_SpinBoxDown
    r = box.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, opt, sc, box)
    QTest.mouseClick(box, LEFT, Qt.KeyboardModifier.NoModifier, r.center())
    pump(2)
    return box.time().toString("HH:mm")


class TestTimeBoxes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = Store(os.path.join(self.dir, "quests.json"))
        self.settings = Settings(os.path.join(self.dir, "settings.json"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def all_boxes(self):
        """Every time box Questline shows, in its real window."""
        weekend = TODAY + DAY * ((5 - TODAY.weekday()) % 7)         # time box shown at once
        f = FocusDialog(self.store, self.settings, datetime.datetime.combine(weekend, datetime.time(9)))
        dlgs = [f, FocusSettingsDialog(self.settings), EndDaySettingsDialog(self.settings),
                ReminderSettingsDialog(None, self.settings, False), DeadlineDialog(None, "x")]
        for d in dlgs:
            d.show()
        pump()
        boxes = [b for d in dlgs for b in d.findChildren(TimeBox) if b.isVisible()]
        return dlgs, boxes

    def test_every_box_steps_both_ways_and_rolls_over(self):
        dlgs, boxes = self.all_boxes()
        self.assertGreaterEqual(len(boxes), 12)
        for b in boxes:
            b.setTime(QTime(10, 30))
            b.setCurrentSection(b.Section.HourSection)
            self.assertEqual(click_arrow(b, True), "11:30")
            self.assertEqual(click_arrow(b, False), "10:30")
            b.setTime(QTime(23, 15))                                 # the bug: ▲ was dead here
            b.setCurrentSection(b.Section.HourSection)
            self.assertEqual(click_arrow(b, True), "00:15")
            self.assertEqual(click_arrow(b, False), "23:15")
        for d in dlgs:
            d.close()


class TestTopBar(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.w = W.MainWindow(os.path.join(self.dir, "quests.json"))
        self.w.timer.stop()
        self.w.day_timer.stop()
        self.w.store.daily.update(morning_asked=TODAY.isoformat(), end_day=TODAY.isoformat())
        self.w.show()
        pump()

    def tearDown(self):
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_no_undo_redo_buttons_icons_only(self):
        texts = [b.text() for b in self.w.findChildren(QPushButton)]
        self.assertNotIn("Undo", texts)
        self.assertNotIn("Redo", texts)
        self.assertEqual(self.w.btn_end.text(), "🌙")
        self.assertIn("End day", self.w.btn_end.toolTip())
        s = self.w.store
        s.set_focus([])
        self.w.refresh_focus_button()
        self.assertEqual(self.w.btn_focus.text(), "🎯")
        ids = list(s.quests)[:2]
        s.set_focus(ids)
        s.set_done(ids[0], True)
        self.w.refresh_focus_button()
        self.assertEqual(self.w.btn_focus.text(), "🎯 1/2")

    def test_ctrl_z_still_undoes(self):
        s = self.w.store
        qid = s.add_to_inbox("Try undo")
        self.w.commit()
        self.w.undo()                                    # what Ctrl+Z calls
        self.assertNotIn(qid, s.quests)
        keys = [sc.key().toString() for sc in self.w.findChildren(W.QShortcut)]
        self.assertIn("Ctrl+Z", keys)
        self.assertIn("Ctrl+Y", keys)

    def test_top_bar_is_narrower(self):
        self.assertLess(self.w.minimumSizeHint().width(), 1330)


class TestAnswers(unittest.TestCase):
    def test_log_line_with_feeling(self):
        d = datetime.date(2026, 12, 1)
        text = E.build_entry(d, {}, [], answered=True, mood="productive", feel="tired")
        self.assertEqual(text.splitlines()[1],
                         "  Productivity: 💪 Productive (4 of 5)   Feeling: 😩 Tired")
        self.assertEqual(E.build_entry(d, {}, [], answered=True, mood="", feel="").splitlines()[1],
                         "  Productivity: (not given)")

    def test_old_v014_answers_still_read(self):
        self.assertEqual(E.mood_text("chill"), "☕ Chill (2 of 4)")
        self.assertEqual(clean_daily({"end_mood": "chill"})["end_mood"], "chill")
        daily = {}
        E.answer(daily, {}, TODAY, datetime.datetime.combine(TODAY, datetime.time(16)),
                 "high", "", "", "good")
        self.assertEqual((daily["end_mood"], daily["end_feel"]), ("high", "good"))
        self.assertEqual(clean_daily({"end_feel": "sad"})["end_feel"], "")

    def test_farewell_pool_same_day_never_twice(self):
        self.assertEqual(len(E.FAREWELL), 15)
        self.assertEqual(sum(E.is_arabic(t) for t in E.FAREWELL), 5)
        rng, daily, day = random.Random(7), {}, TODAY
        first = E.farewell(daily, day, rng)
        self.assertEqual(E.farewell(daily, day, rng), first)
        prev = first
        for _ in range(40):
            day += DAY
            cur = E.farewell(daily, day, rng)
            self.assertNotEqual(cur, prev)
            prev = cur
        self.assertEqual(clean_daily(daily)["end_msg_idx"], daily["end_msg_idx"])

    def test_arabic_morning_greetings(self):
        arabic = [t for t in WELCOME if E.is_arabic(t)]
        self.assertEqual(arabic, ["السلام عليكم", "صباح الخير"])           # cut to 2 (v0.14.2)
        self.assertIn("As-salāmu ʿalaykum", WELCOME)
        self.assertFalse(E.is_arabic("As-salāmu ʿalaykum"))              # Latin: left-aligned
        self.assertFalse(E.is_arabic("Good morning"))


class TestFinishWindow(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.w = W.MainWindow(self.path)
        self.w.timer.stop()
        self.w.day_timer.stop()
        self.w.store.daily.update(morning_asked=TODAY.isoformat(), end_day=TODAY.isoformat())
        self.clock = datetime.datetime.combine(TODAY, datetime.time(16))
        self.w.now_fn = lambda: self.clock
        self.w.show()
        pump()

    def tearDown(self):
        if self.w.end_dlg is not None:
            self.w.end_dlg.reject()
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_feelings_worst_left_best_right(self):              # v0.14.3
        dlg = self.w.open_end(self.clock)
        pump()
        xs = {k: b.mapTo(dlg, b.rect().topLeft()).x() for k, b in dlg.feel_btns.items()}
        self.assertEqual(sorted(xs, key=xs.get), ["stressed", "tired", "okay", "good"])

    def test_feeling_is_optional_and_logged(self):
        dlg = self.w.open_end(self.clock)
        pump()
        self.assertEqual(len(dlg.mood_btns), 5)
        self.assertIn(dlg.bye.text(), E.FAREWELL)
        QTest.mouseClick(dlg.feel_btns["tired"], LEFT)
        QTest.mouseClick(dlg.feel_btns["good"], LEFT)              # one at a time
        self.assertEqual(dlg.feel(), "good")
        QTest.mouseClick(dlg.feel_btns["good"], LEFT)              # click again: cleared
        self.assertEqual(dlg.feel(), "")
        self.assertFalse(dlg.btn_save.isEnabled())                  # feeling alone isn't enough
        QTest.mouseClick(dlg.feel_btns["stressed"], LEFT)
        QTest.mouseClick(dlg.mood_btns["steady"], LEFT)
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()
        with open(self.w.log_file, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("Productivity: 🙂 Steady (3 of 5)   Feeling: 😤 Stressed", text)
        dlg = self.w.open_end(self.clock)                            # answer so far is shown
        self.assertTrue(dlg.feel_btns["stressed"].isChecked())
        self.assertTrue(dlg.mood_btns["steady"].isChecked())

    def test_arabic_line_right_aligned(self):
        s = self.w.store
        s.daily.update(end_msg_day=TODAY.isoformat(), end_msg_idx=E.FAREWELL.index("مع السلامة"))
        dlg = self.w.open_end(self.clock)
        self.assertEqual(dlg.bye.text(), "مع السلامة")
        self.assertTrue(dlg.bye.alignment() & Qt.AlignmentFlag.AlignRight)
        weekday = TODAY + DAY * (0 if TODAY.weekday() < 5 else 7 - TODAY.weekday())
        s.daily.update(msg_day=weekday.isoformat(), msg_kind="weekday",
                       msg_idx=WELCOME.index("السلام عليكم"))
        self.assertEqual(greeting(s.daily, weekday)[0], "السلام عليكم")
        f = FocusDialog(s, self.w.settings, datetime.datetime.combine(weekday, datetime.time(8, 30)))
        self.assertEqual(f.hello.text(), "السلام عليكم")
        self.assertTrue(f.hello.alignment() & Qt.AlignmentFlag.AlignRight)
        f.close()


if __name__ == "__main__":
    unittest.main()
