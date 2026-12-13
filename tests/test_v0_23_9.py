"""v0.23.9: the broad check. One test per problem found and fixed."""
import builtins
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

from PySide6.QtWidgets import QApplication, QMessageBox          # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import overview, report, team as T, teamlock as L  # noqa: E402
from questline.settings import Settings                           # noqa: E402
from questline.store import FileBusyError, Store                  # noqa: E402

from test_phase12 import WindowCase, pump, TODAY, DAY, at         # noqa: E402
from test_v0_23_1 import TwoCase                                  # noqa: E402

NOW = datetime.datetime(2026, 12, 14, 9, 0)


class FileCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        s = Store(self.path)
        s.add_quest("start", "MY REAL WORK", 0, 0)
        s.save()
        Store(self.path).save()             # a normal second start: .bak = the real work

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def has_work(self, path):
        with open(path, encoding="utf-8") as f:
            return "MY REAL WORK" in f.read()


class TestLoading(FileCase):
    def test_locked_file_refuses_to_start_and_keeps_it(self):
        real = builtins.open

        def locked(f, mode="r", *a, **k):
            if os.path.abspath(str(f)) == self.path and "r" in mode:
                raise PermissionError(13, "Permission denied")
            return real(f, mode, *a, **k)
        builtins.open = locked
        try:
            with self.assertRaises(FileBusyError):
                Store(self.path).load(_sleep=lambda s: None)
        finally:
            builtins.open = real
        self.assertTrue(self.has_work(self.path))
        self.assertTrue(self.has_work(self.path + ".bak"))

    def test_damaged_file_comes_back_from_the_backup(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write('{"version": 9, "quests": [')               # half-written
        s = Store(self.path)
        self.assertTrue(any(q["title"] == "MY REAL WORK" for q in s.quests.values()))
        self.assertIn("brought back from the backup", s.load_warning)
        self.assertEqual(len([f for f in os.listdir(self.dir) if ".broken-" in f]), 1)
        s.save()
        Store(self.path)                                         # the next start
        self.assertTrue(self.has_work(self.path + ".bak"))

    def test_both_damaged_keeps_both_copies(self):
        for p in (self.path, self.path + ".bak"):
            with open(p, "w", encoding="utf-8") as f:
                f.write("nope")
        s = Store(self.path)
        self.assertIn("sample quests", s.load_warning)
        kept = [f for f in os.listdir(self.dir) if ".broken-" in f]
        self.assertEqual(len(kept), 2)                           # the file and its backup

    def test_broken_copies_never_replace_each_other(self):
        for _ in range(2):
            with open(self.path, "w", encoding="utf-8") as f:
                f.write("nope")
            Store(self.path)
        kept = [f for f in os.listdir(self.dir) if ".broken-" in f and not f.endswith(".bak")]
        self.assertEqual(len(kept), 2)

    def test_a_failing_backup_copy_is_no_reason_to_doubt_the_file(self):
        os.remove(self.path + ".bak")
        os.mkdir(self.path + ".bak")                             # the copy can't be written
        s = Store(self.path)
        self.assertEqual(s.load_warning, "")
        self.assertTrue(any(q["title"] == "MY REAL WORK" for q in s.quests.values()))


class TestSettingsSave(unittest.TestCase):
    def test_a_moment_of_lock_is_waited_for(self):
        d = tempfile.mkdtemp()
        s = Settings(os.path.join(d, "settings.json"))
        real, calls = os.replace, []

        def busy(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(32, "in use")
            return real(a, b)
        os.replace = busy
        try:
            self.assertTrue(s.save(_sleep=lambda x: None))
        finally:
            os.replace = real
        shutil.rmtree(d, ignore_errors=True)


class TestWindow(WindowCase):
    def test_animation_stops_when_nobody_sees_the_map(self):
        w = self.w
        w.wake_anim()
        w.hide()
        w.tick()
        self.assertFalse(w.timer.isActive())
        w.show()
        pump()
        self.assertTrue(w.timer.isActive())
        w.show_calendar(True)
        w.tick()
        self.assertFalse(w.timer.isActive())
        w.show_calendar(False)
        self.assertTrue(w.timer.isActive())

    def test_could_not_save_is_not_modal(self):
        w = self.w

        def fail():
            raise PermissionError(32, "in use")
        w.store.save = fail
        self.assertFalse(w.save())                               # no_block: never blocks
        boxes = [x for x in QApplication.topLevelWidgets()
                 if isinstance(x, QMessageBox) and x.isVisible()]
        self.assertTrue(boxes)
        for b in boxes:
            b.close()
        w.save_retry.stop()
        w._save_failed = False

    def test_morning_window_left_open_overnight(self):
        w, s = self.w, self.s
        s.daily["morning_asked"] = ""
        self.clock = at(TODAY, 21, 0)
        dlg = w.open_focus(self.clock)
        self.clock = at(TODAY + DAY, 8, 0)
        w.check_day(self.clock)
        self.assertIsNone(w.focus_dlg)
        self.assertNotEqual(s.daily.get("morning_asked"), TODAY.isoformat())
        self.assertFalse(dlg.isVisible())

    def test_new_day_from_the_button_resets_undo(self):
        w, s = self.w, self.s
        s.focus["date"] = TODAY.isoformat()
        w.commit()
        self.clock = at(TODAY + DAY, 8, 0)
        w.open_end(self.clock)                                   # 🌙 before the 30 s check
        self.assertEqual(w.history.undo_stack, [])
        w.end_dlg.close()

    def test_a_reminder_never_comes_back_after_45_days(self):
        w, s = self.w, self.s
        s.set_reminder(self.a, "%sT10:00" % TODAY.isoformat())
        w.commit()
        shown = w.check_reminders(at(TODAY, 10, 1))
        self.assertEqual([r.qid for r in shown], [self.a])
        later = at(TODAY + 50 * DAY, 10, 0)
        s.mark_reminded(["x"], later)                           # the clean-up runs
        self.assertEqual(w.check_reminders(later), [])

    def test_reminders_use_the_window_clock(self):
        w, s = self.w, self.s
        s.set_reminder(self.a, "%sT10:00" % (TODAY + 30 * DAY).isoformat())
        w.commit()
        self.clock = at(TODAY + 30 * DAY, 10, 5)
        self.assertEqual([r.qid for r in w.check_reminders()], [self.a])

    def test_menu_choice_on_a_quest_gone_meanwhile(self):
        w = self.w
        node = w.nodes[self.a]
        del w.store.quests[self.a]
        self.assertFalse(w.menu_still_valid(node))

    def test_a_click_does_not_move_a_card(self):
        w, s = self.w, self.s
        s.quests[self.a]["x"], s.quests[self.a]["y"] = 13.5, 7
        w.refresh_all()
        steps = len(w.history.undo_stack)
        w.drag_finished(w.nodes[self.a])
        self.assertEqual((s.quests[self.a]["x"], s.quests[self.a]["y"]), (13.5, 7))
        self.assertEqual(len(w.history.undo_stack), steps)

    def test_typing_survives_a_refresh(self):
        w = self.w
        w.open_quest(self.a)
        pump()
        w.activateWindow()
        w.title_edit.setFocus()
        pump()
        if not w.title_edit.hasFocus():
            self.skipTest("no keyboard focus offscreen")
        w.title_edit.setText("Bracket drawing rev")
        w.refresh_all()                                          # e.g. the team check
        self.assertEqual(w.title_edit.text(), "Bracket drawing rev")


class TestReport(unittest.TestCase):
    def test_odd_titles_are_plain_text(self):
        from openpyxl import Workbook, load_workbook
        d = tempfile.mkdtemp()
        wb = Workbook()
        wb.active["A1"] = "= check totals"
        wb.active["A2"] = report.clean_text("bell\x07 here")
        wb.active["A3"] = report.clean_text(["x" * 40000])[0]
        path = report.save_book(wb, os.path.join(d, "r.xlsx"))
        ws = load_workbook(path).active
        self.assertEqual(ws["A1"].value, "= check totals")
        self.assertEqual(ws["A1"].data_type, "s")
        self.assertEqual(ws["A2"].value, "bell here")
        self.assertEqual(len(ws["A3"].value), report.CELL_MAX)
        self.assertEqual(os.listdir(d), ["r.xlsx"])
        shutil.rmtree(d, ignore_errors=True)

    def test_no_tmp_left_when_it_fails(self):
        from openpyxl import Workbook
        d = tempfile.mkdtemp()
        os.mkdir(os.path.join(d, "r.xlsx"))                      # can't be replaced
        with self.assertRaises(OSError):
            report.save_book(Workbook(), os.path.join(d, "r.xlsx"))
        self.assertEqual(os.listdir(d), ["r.xlsx"])
        shutil.rmtree(d, ignore_errors=True)


class TestTeamChecks(unittest.TestCase):
    def test_damaged_quest_message_is_refused(self):
        m = T.quest_message({"title": "x", "desc": "", "category": "", "due": "", "due_time": "",
                             "importance": 1, "subtasks": []}, "t", "Berk", "Ahmet", NOW)
        self.assertTrue(T.valid_message(m))
        m["quest"]["category"] = 5
        self.assertFalse(T.valid_message(m))

    def test_every_message_has_its_own_id(self):
        a = T.answer_message("t", "A", "B", "done", "x", NOW)
        b = T.answer_message("t", "A", "B", "done", "x", NOW)
        self.assertNotEqual(a["mid"], b["mid"])

    def test_damaged_overview_is_refused(self):
        good = {"chapters": [{"name": "c", "quests": [{"title": "q", "due": "2026-12-01"}]}]}
        self.assertTrue(overview.valid(good))
        bad = json.loads(json.dumps(good))
        bad["chapters"][0]["quests"][0]["due_time"] = 5
        self.assertFalse(overview.valid(bad))
        bad = json.loads(json.dumps(good))
        bad["chapters"][0]["more"] = "lots"
        self.assertFalse(overview.valid(bad))

    def test_only_one_admin_when_two_set_up(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, T.PEOPLE))
        real = L.read_lock
        L.read_lock = lambda r: None                             # both saw "nobody yet"
        try:
            first = L.set_up(root, "Berk", "B", "secret1", NOW)
        finally:
            L.read_lock = real
        L_read = L.read_lock
        L.read_lock = lambda r: None
        try:
            second = L.set_up(root, "Ayse", "C", "secret2", NOW)
        finally:
            L.read_lock = L_read
        self.assertEqual((first[0], second[0]), ("ok", "taken"))
        shutil.rmtree(root, ignore_errors=True)


class TestTeamMail(TwoCase):
    def test_a_message_read_twice_is_applied_once(self):
        w, a2 = self.w, self.a2
        w.team_broadcast("Hello")
        pump()
        box = os.path.join(T.person_dir(self.root, "Ahmet"), T.INBOX)
        f = os.listdir(box)[0]
        shutil.copyfile(os.path.join(box, f), os.path.join(box, "copy_" + f))   # sent twice
        a2.team_sync()
        pump()
        self.assertEqual([m[2] for m in a2.settings.get("team_messages")], ["Hello"])

    def test_declined_quest_never_comes_back_after_a_restart(self):
        _, (q,) = self.send()
        box = os.path.join(T.person_dir(self.root, "Ahmet"), T.INBOX)
        files = os.listdir(box)
        keep = {f: open(os.path.join(box, f), encoding="utf-8").read() for f in files}
        self.a2.team_decline(q["id"], "no")
        for f, text in keep.items():                             # not deleted yet: quit
            with open(os.path.join(box, f), "w", encoding="utf-8") as fh:
                fh.write(text)
        self.a2.team_declined = set()                            # a restart forgets these
        self.a2.team_handled = []
        self.a2.team_sync()
        pump()
        self.assertFalse([x for x in self.a2.store.quests.values() if x["from_name"] == "Berk"])

    def test_an_unreadable_inbox_file_does_not_stop_the_mail(self):
        a2 = self.a2
        box = os.path.join(T.person_dir(self.root, "Ahmet"), T.INBOX)
        os.makedirs(os.path.join(box, "0000_odd.json"))         # can't be opened as a file
        self.send()
        self.assertTrue([x for x in a2.store.quests.values() if x["from_name"] == "Berk"])
        self.assertFalse(a2.team_offline)

    def test_moved_name_stops_reading_the_inbox(self):
        w = self.w
        w.team_moved = True
        w.team_queue("Ahmet", T.note_message("t", "Berk", "Ahmet", "x", "hi", NOW))
        pump()
        self.assertEqual(len(w.team_outbox()), 1)                # nothing read or sent


if __name__ == "__main__":
    unittest.main()
