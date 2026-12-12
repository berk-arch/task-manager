"""Phase 8: reminders. The rules are tested with fixed clocks; the window parts run offscreen
(no tray there, so the Reminders window is the notification)."""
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

from PySide6.QtCore import Qt, QTime                          # noqa: E402
from PySide6.QtTest import QTest                              # noqa: E402
from PySide6.QtWidgets import QApplication                    # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import window as W                             # noqa: E402
from questline import window_day as WD                        # noqa: E402
from questline.config import SCHEMA_VERSION                   # noqa: E402
from questline.reminders import (pending, summary, in_work_time, snooze_choices,   # noqa: E402
                                 remind_choices)
from questline.settings import Settings, DEFAULTS             # noqa: E402
from questline.store import Store, migrate                    # noqa: E402
from questline.theme import QSS                               # noqa: E402

app.setStyleSheet(QSS)
CFG = dict(DEFAULTS)
MON = datetime.datetime(2026, 11, 30, 10, 0)        # a Monday, inside working hours
D = datetime.timedelta


def at(day_offset=0, hh=10, mm=0):
    return (MON + D(days=day_offset)).replace(hour=hh, minute=mm)


def pump(n=4):
    for _ in range(n):
        app.processEvents()


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.s = Store(self.path)
        self.s.quests.clear()
        self.ch = self.s.add_chapter("A")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def q(self, title="Quest", **kw):
        qid = self.s.add_quest(self.ch, title, len(self.s.quests) * 200, 0)
        self.s.quests[qid].update(kw)
        return qid

    def keys(self, now, cfg=CFG):
        return [r.key for r in pending(self.s, now, cfg)[0]]


class TestRules(StoreCase):
    def test_reminder_you_set(self):
        qid = self.q(remind_at="2026-11-30T09:30")
        self.assertEqual(self.keys(at(0, 9, 29)), [])
        self.assertEqual(self.keys(at(0, 9, 30)), ["at:%s:2026-11-30T09:30" % qid])
        self.assertEqual(len(self.keys(at(0, 22, 0))), 1)         # also outside working hours
        self.s.mark_reminded(self.keys(at(0, 9, 30)), at(0, 9, 30))
        self.assertEqual(self.keys(at(0, 9, 31)), [])             # shown once
        self.s.set_reminder(qid, "2026-11-30T11:00")              # a new time: shown again
        self.assertEqual(len(self.keys(at(0, 11, 0))), 1)

    def test_done_quests_never_remind(self):
        self.q(remind_at="2026-11-30T09:30", due="2026-11-30", done=True)
        self.assertEqual(self.keys(at(0, 12)), [])

    def test_morning_of_the_due_day(self):
        qid = self.q(due="2026-11-30")
        self.assertEqual(self.keys(at(0, 8, 59)), [])             # before the morning time
        self.assertEqual(self.keys(at(0, 9, 0)), ["morning:%s:2026-11-30" % qid])
        self.assertEqual(self.keys(at(-1, 12)), [])               # not the day before
        self.assertEqual(self.keys(at(0, 19)), [])                # after working hours: waits
        self.s.quests[qid]["due"] = "2026-12-05"                  # a Saturday
        self.assertEqual(self.keys(at(5, 10)), [])                # no weekend reminders...
        self.assertEqual(len(self.keys(at(5, 10), dict(CFG, work_weekends=True))), 1)   # ...unless asked
        self.assertEqual(self.keys(at(0, 10), dict(CFG, remind_due_morning=False)), [])

    def test_before_the_due_time(self):
        qid = self.q(due="2026-11-30", due_time="15:00")
        show, quiet = pending(self.s, at(0, 13, 59), CFG)
        self.assertEqual([r.kind for r in show], ["morning"])
        r = pending(self.s, at(0, 14, 0), CFG)
        self.assertEqual([x.kind for x in r[0]], ["before"])     # only the closer one is shown...
        self.assertEqual(r[1], ["morning:%s:2026-11-30" % qid])  # ...the other is just recorded
        self.assertIn("in 1 hour", r[0][0].text)
        self.assertEqual(self.keys(at(0, 15, 1)), [])            # passed: overdue, not "before"
        self.assertEqual([x.kind for x in pending(self.s, at(0, 14, 30),
                                                  dict(CFG, remind_before_min=0))[0]], ["morning"])

    def test_daily_overdue_summary(self):
        late = self.q(due="2026-11-28")
        self.q(due="2026-12-10")
        self.assertIsNone(summary(self.s, at(0, 8, 30), CFG))     # before the summary time
        key, ids = summary(self.s, at(0, 9, 5), CFG)
        self.assertEqual((key, ids), ("summary:2026-11-30", [late]))
        self.s.mark_reminded([key], at(0, 9, 5))
        self.assertIsNone(summary(self.s, at(0, 12), CFG))        # once a day
        self.assertIsNotNone(summary(self.s, at(1, 9, 5), CFG))
        self.assertIsNone(summary(self.s, at(1, 9, 5), dict(CFG, summary_on=False)))
        self.assertIsNone(summary(self.s, at(1, 9, 5), dict(CFG, reminders_on=False)))

    def test_all_off(self):
        self.q(remind_at="2026-11-30T09:30", due="2026-11-30")
        self.assertEqual(pending(self.s, at(0, 12), dict(CFG, reminders_on=False)), ([], []))

    def test_work_time_and_choices(self):
        self.assertTrue(in_work_time(at(0, 8), CFG))
        self.assertFalse(in_work_time(at(0, 18), CFG))
        self.assertFalse(in_work_time(at(-2, 10), CFG))             # Saturday
        fri = at(4, 16, 7)
        labels = [l for l, _ in snooze_choices(fri, CFG)]
        self.assertEqual(labels, ["10 minutes", "1 hour", "Monday 09:00"])
        self.assertEqual(snooze_choices(fri, CFG)[2][1], at(7, 9, 0))
        self.assertEqual(snooze_choices(fri, CFG)[0][1], at(4, 16, 17))
        morning = [l for l, _ in remind_choices(at(0, 10), CFG)]
        self.assertEqual(morning, ["In 10 minutes", "In 1 hour", "Today 14:00", "Tomorrow 09:00"])
        evening = [l for l, _ in remind_choices(at(0, 17), CFG)]
        self.assertEqual(evening, ["In 10 minutes", "In 1 hour", "Tomorrow 09:00"])


class TestStoreFormat(StoreCase):
    def test_migration_from_v5(self):
        old = {"version": 5, "categories": [], "chapters": [{"id": "c1", "name": "A"}],
               "quests": [{"id": "a", "chapter": "c1", "title": "Old"},
                          {"id": "b", "chapter": "c1", "title": "Bad", "remind_at": "tomorrow"},
                          {"id": "c", "chapter": "c1", "title": "Ok", "remind_at": "2026-12-01T09:00"}]}
        new = migrate(old)
        self.assertEqual(new["version"], SCHEMA_VERSION)
        qs = {q["id"]: q for q in new["quests"]}
        self.assertEqual((qs["a"]["remind_at"], qs["b"]["remind_at"], qs["c"]["remind_at"]),
                         ("", "", "2026-12-01T09:00"))
        self.assertEqual(new["reminded"], {})
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        Store(self.path)
        self.assertTrue(os.path.exists(self.path + ".v5.bak"))     # original kept

    def test_shown_reminders_survive_restart_but_not_undo(self):
        qid = self.q(remind_at="2026-11-30T09:30")
        snap = self.s.snapshot()
        self.s.mark_reminded(["at:%s:2026-11-30T09:30" % qid], at(0, 9, 30))
        self.s.save()
        self.assertNotIn("reminded", json.loads(snap))
        self.s.load_state(json.loads(snap))                        # undo
        self.assertEqual(self.keys(at(0, 9, 31)), [])              # still known as shown
        self.assertEqual(self.keys(at(0, 9, 31)), [])
        self.assertEqual(Store(self.path).reminded, self.s.reminded)   # and after a restart

    def test_old_records_forgotten_and_bad_times_refused(self):
        self.s.mark_reminded(["old"], at(-60))
        self.s.mark_reminded(["new"], at(0))
        self.assertEqual(set(self.s.reminded), {"new"})
        qid = self.q()
        with self.assertRaises(ValueError):
            self.s.set_reminder(qid, "next week")
        self.s.set_reminder(qid, at(1, 9))
        self.assertEqual(self.s.quests[qid]["remind_at"], "2026-12-01T09:00")
        self.assertEqual(self.s.short_stamp("2026-12-01T09:00", at(0)), "Tomorrow 09:00")
        self.assertEqual(self.s.long_stamp("2026-12-01T09:00"), "Tue 1 Dec 2026, 09:00")

    def test_settings_are_checked(self):
        p = os.path.join(self.dir, "settings.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"morning_time": "25:00", "remind_before_min": 7, "work_start": "17:00",
                       "work_end": "09:00", "close_to_tray": 0}, f)
        s = Settings(p)
        self.assertEqual(s.get("morning_time"), "09:00")
        self.assertEqual(s.get("remind_before_min"), 60)
        self.assertEqual((s.get("work_start"), s.get("work_end")), ("08:00", "18:00"))
        self.assertIs(s.get("close_to_tray"), False)


# ------------------------------------------------------------------ the window
class FakeTray:
    def __init__(self):
        self.messages = []
        self.hidden = False

    def showMessage(self, title, text, *a):
        self.messages.append((title, text))

    def hide(self):
        self.hidden = True


class WindowCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.w = W.MainWindow(os.path.join(self.dir, "quests.json"))
        self.w.resize(1400, 850)
        self.w.show()
        self.w.timer.stop()
        self.w.remind_timer.stop()
        pump()
        s = self.w.store
        s.quests.clear()
        self.a = s.add_quest(self.w.cur, "Call the lab", 0, 0)
        self.b = s.add_quest(self.w.cur, "Send report", 300, 0, [self.a])
        self.w.selected = None
        self.w.schedule_refresh()
        pump()
        self._ask = WD.ask_reminder

    def tearDown(self):
        WD.ask_reminder = self._ask
        self.w.tray = None
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def q(self, qid):
        return self.w.store.quests[qid]


class TestReminderWindow(WindowCase):
    def test_fires_once_shows_window_and_survives_undo(self):
        self.w.set_reminder([self.a], "2026-11-30T09:30")
        pump()
        self.assertEqual(self.w.check_reminders(at(0, 9, 29)), [])
        shown = self.w.check_reminders(at(0, 9, 30))
        self.assertEqual([r.qid for r in shown], [self.a])
        self.assertTrue(self.w.rem_win.isVisible())                 # no tray here: the window shows
        self.assertEqual(self.w.rem_win.count(), 1)
        self.assertIn("1", self.w.btn_bell.text())
        self.assertEqual(self.w.check_reminders(at(0, 9, 31)), [])  # once
        self.w.undo()                                               # undo the reminder itself...
        pump()
        self.w.redo()
        pump()
        self.assertEqual(self.w.check_reminders(at(0, 9, 32)), [])  # ...never shows it again
        on_disk = Store(self.w.store.path)
        self.assertIn("at:%s:2026-11-30T09:30" % self.a, on_disk.reminded)

    def test_snooze_and_done_buttons(self):
        self.w.set_reminder([self.a, self.b], "2026-11-30T09:30")
        pump()
        self.w.check_reminders(at(0, 9, 30))
        rw = self.w.rem_win
        self.assertEqual(rw.count(), 2)
        item_a = next(i for i in rw.items if i["qid"] == self.a)
        rw.snooze(item_a, at(0, 9, 40))
        pump()
        self.assertEqual(self.q(self.a)["remind_at"], "2026-11-30T09:40")
        self.assertEqual(rw.count(), 1)
        item_b = rw.items[0]
        rw.done(item_b)                                             # b is locked by a: stays
        pump()
        self.assertFalse(self.q(self.b)["done"])
        self.assertEqual(rw.count(), 1)
        self.assertEqual([r.qid for r in self.w.check_reminders(at(0, 9, 40))], [self.a])   # snoozed one is back
        item_a = next(i for i in rw.items if i["qid"] == self.a)
        rw.done(item_a)
        pump()
        self.assertTrue(self.q(self.a)["done"])
        self.w.store.set_done(self.b, True)
        self.w.schedule_refresh()
        pump()
        self.assertEqual(rw.count(), 0)                             # rows of done quests go away

    def test_overdue_summary_row(self):
        self.w.store.set_due(self.a, "2026-11-27")
        self.w.check_reminders(at(0, 9, 5))
        kinds = [i["kind"] for i in self.w.rem_win.items]
        self.assertEqual(kinds, ["summary"])
        self.w.show_overdue()
        pump()
        self.assertEqual(self.w.filter_cat, "__overdue__")
        self.assertEqual(self.w.selected, self.a)

    def test_r_key_panel_and_card(self):
        WD.ask_reminder = lambda parent, title, remind_at="": "2030-01-02T08:15"
        self.w.selected = self.a
        self.w.refresh_all()
        pump()
        self.w.view.setFocus()
        QTest.keyClick(self.w.view, Qt.Key.Key_R)
        pump()
        self.assertEqual(self.q(self.a)["remind_at"], "2030-01-02T08:15")
        self.assertIn("08:15", self.w.remind_btn.text())
        node = self.w.nodes[self.a]
        self.assertTrue(node.remind_label)
        self.assertIn("Reminder:", node.toolTip())
        self.w.view.grab()                                          # paints the bell
        self.w.set_reminder([self.a], "")
        pump()
        self.assertFalse(self.w.nodes[self.a].remind_label)
        self.assertNotIn("Reminder:", self.w.remind_btn.text())

    def test_close_to_tray_and_quit(self):
        tray = FakeTray()
        self.w.tray = tray
        self.w.close()
        pump()
        self.assertFalse(self.w.isVisible())
        self.assertTrue(self.w.timer is not None and self.w.remind_timer is not None)
        self.assertEqual(len(tray.messages), 1)                     # "still running" hint, once
        self.w.show()
        self.w.close()
        self.assertEqual(len(tray.messages), 1)
        self.assertFalse(self.w._quitting)
        self.w.settings.set("close_to_tray", False)                 # setting: quit on close
        self.w.show()
        self.w.close()
        pump()
        self.assertTrue(tray.hidden)

    def test_settings_dialog(self):
        from questline.reminders_ui import ReminderSettingsDialog
        d = ReminderSettingsDialog(self.w, self.w.settings, False)
        self.assertFalse(d.to_tray.isEnabled())
        d.w_start.setTime(QTime(18, 0))
        d.w_end.setTime(QTime(8, 0))
        d.save()
        self.assertIn("end after", d.error.text())                 # refused
        d.w_start.setTime(QTime(7, 30))
        d.w_end.setTime(QTime(16, 30))
        d.before.setCurrentIndex(d.before.findData(15))
        d.save()
        s = Settings(self.w.settings.path)
        self.assertEqual((s.get("work_start"), s.get("work_end"), s.get("remind_before_min")),
                         ("07:30", "16:30", 15))


if __name__ == "__main__":
    unittest.main()
