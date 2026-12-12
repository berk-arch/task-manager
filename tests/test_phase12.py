"""Phase 12: end of day. The 16:00 / Later / overtime / End day rules (fake clock), the
same-evening catch-up, the day log (counts, arrival and overtime lines, rewritten not
appended), the midnight "no answer" entry, and the finish window itself."""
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

from PySide6.QtCore import Qt                                    # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402
from PySide6.QtWidgets import QApplication                       # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import window as W                                # noqa: E402
from questline import endday as E                                # noqa: E402
from questline.settings import Settings, DEFAULTS                # noqa: E402
from questline.store import clean_daily                          # noqa: E402
from questline.theme import QSS                                  # noqa: E402

app.setStyleSheet(QSS)
LEFT = Qt.MouseButton.LeftButton
TODAY = datetime.date.today()
DAY = datetime.timedelta(days=1)
CFG = {k: DEFAULTS[k] for k in DEFAULTS if k.startswith(("end_", "ot"))}


def at(day, hh, mm=0):
    return datetime.datetime.combine(day, datetime.time(hh, mm))


def pump(n=4):
    for _ in range(n):
        app.processEvents()


class TestRules(unittest.TestCase):
    def test_16_00_and_catch_up_that_evening(self):
        d = TODAY
        self.assertFalse(E.end_due(at(d, 15, 59), CFG, {}))
        self.assertTrue(E.end_due(at(d, 16, 0), CFG, {}))
        self.assertTrue(E.end_due(at(d, 22, 30), CFG, {}))       # started late that evening
        self.assertFalse(E.end_due(at(d, 16, 0), dict(CFG, end_on=False), {}))
        old = {"end_day": (d - DAY).isoformat(), "end_next": ""}   # yesterday's answer
        self.assertTrue(E.end_due(at(d, 16, 0), CFG, old))

    def test_later_asks_again_in_30_minutes(self):
        d, daily = TODAY, {}
        E.snooze(daily, CFG, d, at(d, 16, 0))
        self.assertEqual(daily["end_next"], "16:30")
        self.assertFalse(E.end_due(at(d, 16, 29), CFG, daily))
        self.assertTrue(E.end_due(at(d, 16, 30), CFG, daily))
        E.snooze(daily, CFG, d, at(d, 23, 45))                        # past midnight: not again
        self.assertEqual(daily["end_next"], "")
        self.assertFalse(E.end_due(at(d, 23, 59), CFG, daily))

    def test_later_never_earlier_than_planned(self):            # bug found 2026-12 (v0.14.4)
        d, daily = TODAY, {}
        E.snooze(daily, CFG, d, at(d, 10, 0))                    # 🌙 at 10:00, then Later / ✕
        self.assertEqual(daily["end_next"], "16:00")             # was 10:30: popped all day
        self.assertFalse(E.end_due(at(d, 10, 30), CFG, daily))
        self.assertTrue(E.end_due(at(d, 16, 0), CFG, daily))
        E.answer(daily, CFG, d, at(d, 16, 0), "steady", "", "19:30")    # overtime: back at 18:45
        E.snooze(daily, CFG, d, at(d, 17, 0))                    # 🌙 at 17:00, then ✕
        self.assertEqual(daily["end_next"], "18:45")
        E.answer(daily, CFG, d, at(d, 18, 45), "steady", "", "19:30")   # answered for good
        E.snooze(daily, CFG, d, at(d, 19, 0))                    # 🌙 again, then ✕
        self.assertEqual(daily["end_next"], "")                  # doesn't come back

    def test_save_stops_asking(self):
        d, daily = TODAY, {}
        E.answer(daily, CFG, d, at(d, 16, 5), "light", " lots  of\nmeetings ", "")
        self.assertEqual(daily["end_next"], "")
        self.assertEqual(daily["end_note"], "lots of meetings")
        self.assertTrue(daily["end_answered"])
        self.assertFalse(E.end_due(at(d, 20, 0), CFG, daily))
        self.assertTrue(E.end_due(at(d + DAY, 16, 0), CFG, daily))   # tomorrow: asks again

    def test_overtime_comes_back_before_leaving(self):
        d, daily = TODAY, {}
        E.answer(daily, CFG, d, at(d, 16, 0), "", "", "19:30")
        self.assertEqual(daily["end_next"], "18:45")
        self.assertFalse(E.end_due(at(d, 18, 44), CFG, daily))
        self.assertTrue(E.end_due(at(d, 18, 45), CFG, daily))
        E.answer(daily, CFG, d, at(d, 18, 45), "very_productive", "", "21:00")    # the later one
        self.assertEqual(daily["end_next"], "20:30")
        E.answer(daily, CFG, d, at(d, 20, 31), "very_productive", "", "21:00")    # final answer
        self.assertEqual(daily["end_next"], "")
        self.assertEqual(daily["end_overtime"], "21:00")

    def test_end_day_early_skips_16_00(self):
        d, daily = TODAY, {}
        E.answer(daily, CFG, d, at(d, 13, 0), "very_slow", "", "")       # 🌙 End day at 13:00
        self.assertFalse(E.end_due(at(d, 16, 0), CFG, daily))
        E.answer(daily, CFG, d, at(d, 13, 0), "very_slow", "", "19:30")  # ... unless overtime
        self.assertTrue(E.end_due(at(d, 18, 45), CFG, daily))

    def test_daily_is_cleaned(self):
        d = clean_daily({"end_day": "nope", "end_next": "25:00", "end_answered": "yes",
                         "end_mood": "great", "end_note": 5, "end_overtime": "19:30"})
        self.assertEqual((d["end_day"], d["end_next"], d["end_answered"], d["end_mood"],
                          d["end_note"], d["end_overtime"]), ("", "", False, "", "", "19:30"))

    def test_settings_times_checked(self):
        tmp = tempfile.mkdtemp()
        try:
            p = os.path.join(tmp, "settings.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"ot1_ask": "20:00", "end_ask_time": "16:30"}, f)   # asks after leaving
            s = Settings(p)
            self.assertEqual((s.get("end_ask_time"), s.get("ot1_ask")), ("16:00", "18:45"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def quest(title, done_at=""):
    return {"title": title, "done": bool(done_at), "done_at": done_at}


class TestLog(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "questline_log.txt")
        d = self.d = datetime.date(2026, 12, 1)
        self.quests = {"a": quest("Update the mounting bracket drawing", "2026-12-01T10:00:00"),
                       "b": quest("Order bolts", "2026-12-01T11:00:00"),
                       "c": quest("Reply to supplier", "2026-12-01T09:00:00"),
                       "d": quest("Send drawing to review"),                 # focus, not done
                       "e": quest("Old one", "2026-11-30T17:00:00")}         # closed yesterday
        self.entry = lambda **kw: E.build_entry(d, self.quests, ["a", "b", "d"], **kw)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_entry_counts_and_lines(self):
        text = self.entry(arrived="08:00", answered=True, mood="light", note="lots of meetings",
                          overtime="19:30")
        lines = text.splitlines()
        self.assertEqual(lines[0], "2026-12-01 (Tue)   Focus: 2 of 3 done")
        self.assertEqual(lines[1], "  Productivity: ☕ Light (2 of 5)")
        self.assertEqual(lines[2], "  Arrived 08:00   Overtime: until 19:30")
        self.assertEqual(lines[3], "  Note: lots of meetings")
        self.assertTrue(lines[4].startswith("  Numbers today: "))        # Phase 18
        self.assertEqual(lines[5], "  Closed today:")
        self.assertEqual(lines[6:], ["            Reply to supplier",          # oldest first
                                     "    [focus] Update the mounting bracket drawing",
                                     "    [focus] Order bolts"])
        self.assertNotIn("Old one", text)

    def test_no_answer_no_overtime_no_focus(self):
        text = self.entry()
        self.assertEqual(text.splitlines()[1], "  Productivity: (no answer)")
        self.assertNotIn("Overtime", text)
        self.assertNotIn("Arrived", text)
        none = E.build_entry(self.d, {}, [])
        self.assertIn("Focus: none picked", none)
        self.assertIn("Closed today: nothing", none)

    def test_rewritten_not_appended(self):
        E.write_entry(self.path, self.d - DAY, E.build_entry(self.d - DAY, self.quests, []))
        E.write_entry(self.path, self.d, self.entry(answered=True, mood="steady"))
        E.write_entry(self.path, self.d, self.entry(answered=True, mood="very_productive", overtime="21:00"))
        with open(self.path, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count("2026-12-01 (Tue)"), 1)
        self.assertEqual(text.count("2026-11-30 (Mon)"), 1)
        self.assertIn("🔥 Very productive (5 of 5)", text)
        self.assertNotIn("Steady", text)
        self.assertLess(text.index("2026-11-30"), text.index("2026-12-01"))   # newest at the bottom
        head, entries = E.split_entries(text)
        self.assertEqual((head, len(entries)), ("", 2))

    def test_hand_written_top_is_kept(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("My work diary\n\n")
        E.write_entry(self.path, self.d, self.entry())
        E.write_entry(self.path, self.d, self.entry(answered=True, mood="light"))
        with open(self.path, encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("My work diary\n\n2026-12-01"))
        self.assertEqual(text.count("2026-12-01"), 1)

    def test_unreadable_log_is_kept_aside(self):
        with open(self.path, "wb") as f:
            f.write(b"\xff\xfe\x00bad")
        E.write_entry(self.path, self.d, self.entry())
        kept = [n for n in os.listdir(self.dir) if ".broken-" in n]
        self.assertEqual(len(kept), 1)


class WindowCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.w = W.MainWindow(self.path)
        self.w.resize(1400, 900)
        self.w.show()
        self.w.timer.stop()
        self.w.day_timer.stop()
        self.clock = at(TODAY, 7, 0)            # the fake clock from the start: no test may
        self.w.now_fn = lambda: self.clock      # depend on the real time of day (e.g. 21:00)
        s = self.s = self.w.store
        s.daily["morning_asked"] = TODAY.isoformat()       # the real clock must not open them
        s.daily.update(end_day=TODAY.isoformat(), end_next="")
        pump()
        s.quests.clear()
        self.ch = self.w.cur
        self.a = s.add_quest(self.ch, "Bracket drawing", 0, 0)
        self.b = s.add_quest(self.ch, "Order bolts", 200, 0)
        self.c = s.add_quest(self.ch, "Write report", 400, 0)
        self.w.commit()
        self.w.refresh_all()
        self.day = TODAY + DAY                  # a fresh day the tests control
        self.clock = at(TODAY, 7, 0)            # a late start-up check must find nothing due
        self.w.now_fn = lambda: self.clock

    def tearDown(self):
        for dlg in (self.w.end_dlg, self.w.focus_dlg):
            if dlg is not None:
                dlg.reject()
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def log(self):
        with open(self.w.log_file, encoding="utf-8") as f:
            return f.read()

    def start_day(self):
        """Morning of self.day: two focus quests, arrived 08:15; one gets closed."""
        self.w.check_day(at(self.day, 7, 0))                   # rolls the day ...
        if os.path.exists(self.w.log_file):                    # ... and logs the real today
            os.remove(self.w.log_file)
        self.s.daily["morning_asked"] = self.day.isoformat()
        self.s.set_focus([self.a, self.b], "08:15")
        self.s.set_done(self.a, True)
        self.s.quests[self.a]["done_at"] = at(self.day, 11, 0).isoformat()
        self.w.commit()

    def finish(self, hh=16, mm=0):
        self.clock = at(self.day, hh, mm)
        self.assertTrue(self.w.check_day(self.clock))
        pump()
        return self.w.end_dlg


class TestFinishWindow(WindowCase):
    def test_16_00_save_writes_the_log(self):
        self.start_day()
        self.assertFalse(self.w.check_day(at(self.day, 15, 59)))
        dlg = self.finish()
        self.assertTrue(dlg.isVisible())
        self.assertFalse(dlg.isModal())
        self.assertIn("Focus: 1 of 2 done", dlg.summary.text())
        self.assertFalse(dlg.btn_save.isEnabled())             # pick an answer first
        QTest.mouseClick(dlg.mood_btns["light"], LEFT)
        dlg.note.setText("lots of meetings")
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()
        self.assertIsNone(self.w.end_dlg)
        text = self.log()
        self.assertIn("Focus: 1 of 2 done\n  Productivity: ☕ Light (2 of 5)", text)
        self.assertIn("Arrived 08:15", text)
        self.assertIn("Note: lots of meetings", text)
        self.assertIn("[focus] Bracket drawing", text)
        self.assertNotIn("Overtime", text)
        self.assertFalse(self.w.check_day(at(self.day, 17, 0)))    # answered: not again
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["daily"]["end_mood"], "light")   # kept over a restart

    def test_later_comes_back_in_30_minutes(self):
        self.start_day()
        dlg = self.finish()
        self.clock = at(self.day, 16, 10)                       # closed it at 16:10
        dlg.reject()
        pump()
        self.assertIsNone(self.w.end_dlg)
        self.assertFalse(self.w.check_day(at(self.day, 16, 39)))
        self.assertTrue(self.w.check_day(at(self.day, 16, 40)))
        self.assertFalse(os.path.exists(self.w.log_file))        # nothing logged yet

    def test_overtime_button(self):
        self.start_day()
        dlg = self.finish()
        QTest.mouseClick(dlg.mood_btns["steady"], LEFT)
        QTest.mouseClick(dlg.ot_btns["19:30"], LEFT)
        pump()
        self.assertIsNone(self.w.end_dlg)
        self.assertIn("Overtime: until 19:30", self.log())       # saved right away
        self.assertFalse(self.w.check_day(at(self.day, 18, 44)))
        dlg = self.finish(18, 45)
        self.assertTrue(dlg.mood_btns["steady"].isChecked())     # the answer so far
        self.assertFalse(dlg.ot_btns["19:30"].isEnabled())
        QTest.mouseClick(dlg.ot_btns["21:00"], LEFT)             # staying even later
        pump()
        dlg = self.finish(20, 30)
        QTest.mouseClick(dlg.mood_btns["very_productive"], LEFT)
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()
        text = self.log()
        self.assertEqual(text.count(self.day.isoformat()), 1)    # one entry, rewritten
        self.assertIn("🔥 Very productive", text)
        self.assertIn("Overtime: until 21:00", text)
        self.assertFalse(self.w.check_day(at(self.day, 21, 0)))

    def test_no_overtime_after_all(self):
        self.start_day()
        dlg = self.finish()
        QTest.mouseClick(dlg.ot_btns["19:30"], LEFT)
        pump()
        dlg = self.finish(18, 45)
        self.assertTrue(dlg.btn_no_ot.isVisible())
        QTest.mouseClick(dlg.btn_no_ot, LEFT)
        QTest.mouseClick(dlg.mood_btns["light"], LEFT)
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()
        self.assertNotIn("Overtime", self.log())

    def test_end_day_button(self):
        self.start_day()
        self.clock = at(self.day, 13, 0)
        QTest.mouseClick(self.w.btn_end, LEFT)
        pump()
        dlg = self.w.end_dlg
        self.assertIsNotNone(dlg)
        QTest.mouseClick(dlg.mood_btns["very_slow"], LEFT)
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()
        self.assertIn("😴 Very slow", self.log())
        self.assertFalse(self.w.check_day(at(self.day, 16, 0)))      # skipped the rest of the day

    def test_end_day_button_early_then_closed(self):             # the reported bug
        self.start_day()
        self.clock = at(self.day, 10, 0)
        QTest.mouseClick(self.w.btn_end, LEFT)
        pump()
        self.w.end_dlg.close()                                   # ✕ (same as Later)
        pump()
        for hh, mm in ((10, 30), (11, 0), (13, 0), (15, 59)):
            self.assertFalse(self.w.check_day(at(self.day, hh, mm)), "%02d:%02d" % (hh, mm))
        self.assertTrue(self.w.check_day(at(self.day, 16, 0)))      # asks at the normal time

    def test_catch_up_on_next_start_that_evening(self):
        self.start_day()
        self.w.close()                                               # not running at 16:00
        pump()
        w2 = W.MainWindow(self.path)
        try:
            w2.timer.stop()
            w2.day_timer.stop()
            self.assertTrue(w2.check_day(at(self.day, 18, 0)))
            self.assertIsNotNone(w2.end_dlg)
            w2.end_dlg.reject()
            pump()
        finally:
            w2.close()
            pump()

    def test_midnight_logs_no_answer(self):
        self.start_day()
        self.w.check_day(at(self.day + DAY, 0, 1))
        text = self.log()
        self.assertIn(self.day.isoformat(), text)
        self.assertIn("Focus: 1 of 2 done\n  Productivity: (no answer)", text)
        self.assertIn("Arrived 08:15", text)
        self.assertEqual(self.s.focus["date"], (self.day + DAY).isoformat())

    def test_midnight_final_rewrite_adds_late_closes(self):
        self.start_day()
        dlg = self.finish()
        QTest.mouseClick(dlg.mood_btns["light"], LEFT)
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()
        self.s.set_done(self.c, True)                             # closed after answering
        self.s.quests[self.c]["done_at"] = at(self.day, 17, 0).isoformat()
        self.w.commit()
        self.w.check_day(at(self.day + DAY, 0, 1))
        text = self.log()
        self.assertEqual(text.count(self.day.isoformat()), 1)
        self.assertIn("☕ Light", text)
        self.assertIn("Write report", text)

    def test_switched_off(self):
        self.w.settings.set("end_on", False)
        self.start_day()
        self.assertFalse(self.w.check_day(at(self.day, 16, 0)))
        self.w.check_day(at(self.day + DAY, 0, 1))
        self.assertFalse(os.path.exists(self.w.log_file))

    def test_undo_never_brings_back_the_answer(self):
        self.start_day()
        dlg = self.finish()
        QTest.mouseClick(dlg.mood_btns["light"], LEFT)
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()
        self.w.undo()
        self.assertEqual(self.s.daily["end_mood"], "light")
        self.assertFalse(self.w.check_day(at(self.day, 17, 0)))


if __name__ == "__main__":
    unittest.main()
