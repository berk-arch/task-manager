"""Phase 16: cancel a quest (kept, but out of the way) and task dates (format v8)."""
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

from PySide6.QtCore import Qt                                     # noqa: E402
from PySide6.QtTest import QTest                                  # noqa: E402
from PySide6.QtWidgets import QApplication                        # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import endday as E                                 # noqa: E402
from questline import report as R                                 # noqa: E402
from questline.config import SCHEMA_VERSION                       # noqa: E402
from questline.editors import task_dates                          # noqa: E402
from questline.search import find                                 # noqa: E402
from questline.store import Store, migrate, closed, new_task      # noqa: E402

from test_phase12 import WindowCase, pump                         # noqa: E402
from test_phase13 import StoreCase, NOW, HAVE                     # noqa: E402


class Chain(unittest.TestCase):
    """A -> B -> C in one chapter, plus a side quest S under A."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        s = self.s = Store(self.path)
        s.quests.clear()
        self.a = s.add_quest("start", "A", 0, 0)
        self.b = s.add_quest("start", "B", 200, 0, [self.a])
        self.c = s.add_quest("start", "C", 400, 0, [self.b])
        self.side = s.add_quest("start", "S", 0, 120, [self.a], kind="side")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)


# ---------------------------------------------------------------- the rules

class TestCancelRules(Chain):
    def test_cancel_unlocks_and_takes_side_quests(self):
        s = self.s
        self.assertEqual(s.status(self.b), "locked")
        out = s.cancel_quests([self.a], "  customer   dropped it ")
        self.assertEqual(sorted(out), sorted([self.a, self.side]))
        self.assertEqual(s.status(self.a), "cancelled")
        self.assertEqual(s.status(self.side), "cancelled")
        self.assertEqual(s.status(self.b), "available")      # what it waited for isn't coming
        self.assertEqual(s.quests[self.a]["cancel_note"], "customer dropped it")
        self.assertTrue(closed(s.quests[self.a]))
        self.assertFalse(s.quests[self.a]["done"])

    def test_progress_and_next_quests_leave_it_out(self):
        s = self.s
        s.set_done(self.b, True)
        self.assertEqual(s.progress("start"), (1, 4))
        s.cancel_quests([self.c])
        self.assertEqual(s.progress("start"), (1, 3))         # % doesn't drop
        self.assertNotIn(self.c, s.next_quests())

    def test_never_overdue_and_reminder_off(self):
        s = self.s
        s.set_due(self.a, (datetime.date.today() - datetime.timedelta(days=3)).isoformat())
        s.set_reminder(self.a, datetime.datetime.now() + datetime.timedelta(hours=1))
        self.assertEqual(s.due_state(self.a), "overdue")
        s.cancel_quests([self.a])
        self.assertEqual(s.due_state(self.a), "none")
        self.assertNotIn("late", s.due_label(self.a))
        self.assertEqual(s.quests[self.a]["remind_at"], "")

    def test_leaves_focus_and_restore_brings_back(self):
        s = self.s
        s.set_focus([self.a, self.b])
        s.cancel_quests([self.a])
        self.assertEqual(s.focus["ids"], [self.b])
        back = s.restore_quests([self.a])
        self.assertEqual(sorted(back), sorted([self.a, self.side]))
        self.assertEqual(s.status(self.a), "available")
        self.assertEqual(s.status(self.b), "locked")
        self.assertEqual((s.quests[self.a]["cancelled"], s.quests[self.a]["cancel_note"]), ("", ""))

    def test_done_quests_are_not_cancelled_and_complete_clears(self):
        s = self.s
        s.set_done(self.a, True)
        self.assertEqual(s.cancel_quests([self.a]), [self.side])   # only its open side quest
        s.set_done(self.a, False)
        s.cancel_quests([self.a])
        s.set_done(self.a, True)                                   # never both
        self.assertEqual(s.quests[self.a]["cancelled"], "")

    def test_copies_start_not_cancelled(self):
        s = self.s
        s.cancel_quests([self.c])
        new = s.paste_quests("start", s.copy_quests([self.c]), 0, 400)
        self.assertEqual(s.status(new[0]), "available")

    def test_undo_snapshot_round_trip(self):
        s = self.s
        snap = s.snapshot()
        s.cancel_quests([self.a], "x")
        s.load_state(json.loads(snap))
        self.assertEqual(s.status(self.a), "available")


# ---------------------------------------------------------------- format v8

class TestFormat(Chain):
    def test_v7_file_upgrades(self):
        old = {"version": 7, "categories": [], "chapters": [{"id": "c1", "name": "A"}],
               "quests": [{"id": "q1", "title": "T", "chapter": "c1",
                           "subtasks": [{"text": "t", "done": True}, {"text": "u", "done": 0}]}]}
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        s = Store(self.path)
        q = s.quests["q1"]
        self.assertEqual((q["cancelled"], q["cancel_note"]), ("", ""))
        self.assertEqual(q["subtasks"], [{"text": "t", "done": True, "added": "", "done_at": ""},
                                         {"text": "u", "done": False, "added": "", "done_at": ""}])
        self.assertTrue(os.path.exists(self.path + ".v7.bak"))
        s.save()
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["version"], SCHEMA_VERSION)
        self.assertGreaterEqual(SCHEMA_VERSION, 8)

    def test_bad_values_are_repaired(self):
        data = migrate({"version": 8, "chapters": [], "quests": [
            {"id": "q1", "title": "T", "cancelled": 5, "cancel_note": "why"},
            {"id": "q2", "title": "U", "done": True, "cancelled": "2026-12-01T10:00:00",
             "subtasks": ["plain text", 7, {"text": "x", "done": False, "done_at": "2026-12-01"}]}]})
        q1, q2 = data["quests"]
        self.assertEqual((q1["cancelled"], q1["cancel_note"]), ("", ""))
        self.assertEqual(q2["cancelled"], "")                       # done wins
        self.assertEqual([t["text"] for t in q2["subtasks"]], ["plain text", "x"])
        self.assertEqual(q2["subtasks"][1]["done_at"], "")          # not ticked: no date

    def test_task_dates(self):
        t = new_task("Ask Anna")
        self.assertTrue(t["added"])
        self.assertEqual(t["done_at"], "")
        self.assertIn("Added ", task_dates(t))
        t.update(done=True, done_at="2026-12-05T14:20:00", added="2026-12-03T09:12:00")
        self.assertEqual(task_dates(t), "Added Thu 3 Dec, 09:12  ·  Ticked Sat 5 Dec, 14:20")
        self.assertEqual(task_dates({"text": "old", "done": True, "added": "", "done_at": ""}), "")


# ---------------------------------------------------------------- the window

class TestCancelWindow(WindowCase):
    def setUp(self):
        super().setUp()
        s = self.s
        s.link(self.b, self.a)                    # b waits for a
        self.side = s.add_quest(self.ch, "Side of a", 0, 150, [self.a], kind="side")
        self.w.commit()
        self.w.refresh_all()
        self.notes = []
        self.answer = "Not needed any more"

        def ask(n):
            self.notes.append(n)
            return self.answer
        self.w.ask_cancel_note = ask

    def test_cancel_draws_and_undo(self):
        w, s = self.w, self.s
        self.assertEqual(w.cancel([self.a]), [self.a, self.side])
        pump()
        self.assertEqual(w.nodes[self.a].status, "cancelled")
        self.assertEqual(w.nodes[self.b].status, "available")
        self.assertIn("Not needed any more", w.nodes[self.a].toolTip())
        w.open_quest(self.a)
        pump()
        self.assertTrue(w.tag.text().startswith("CANCELLED "))
        self.assertIn("Not needed", w.tag.text())
        self.assertEqual(w.btn_complete.text(), "Restore quest")
        w.undo()
        pump()
        self.assertEqual(s.status(self.a), "available")

    def test_closing_the_question_does_nothing(self):
        self.answer = None
        self.assertEqual(self.w.cancel([self.a]), [])
        self.assertEqual(self.s.status(self.a), "available")

    def test_restore_button_and_space(self):
        w, s = self.w, self.s
        w.cancel([self.a])
        pump()
        w.open_quest(self.a)
        w.activateWindow()
        w.view.setFocus()
        pump()
        QTest.keyClick(w.view, Qt.Key.Key_Space)           # doesn't complete a cancelled one
        self.assertFalse(s.quests[self.a]["done"])
        self.assertIn("Restore", w.statusBar().currentMessage())
        w.btn_complete.click()
        pump()
        self.assertEqual(s.status(self.a), "available")
        self.assertEqual(s.status(self.side), "available")

    def test_several_selected_and_highlight(self):
        w, s = self.w, self.s
        w.select_all()
        pump()
        w.cancel(w.sel_ids())
        pump()
        self.assertTrue(all(q["cancelled"] for q in s.quests.values()))
        self.assertEqual(self.notes, [4])
        self.assertEqual(sorted(w.restore_cancelled(list(s.quests))), sorted(s.quests))
        pump()
        w.selected, w.sel_set = None, []
        w.cancel([self.c])
        pump()
        idx = w.filter_combo.findData("__cancelled__")
        self.assertGreater(idx, 0)
        w.filter_combo.setCurrentIndex(idx)
        w.on_filter_changed(idx)                      # what picking it in the box does
        self.assertEqual(w.nodes[self.c].opacity(), 1.0)
        self.assertLess(w.nodes[self.a].opacity(), 0.5)

    def test_out_of_mini_window_and_search_marks_it(self):
        w, s = self.w, self.s
        w.cancel([self.c])
        pump()
        self.assertNotIn(self.c, s.next_quests())
        hit = find(s, "Write report")[0]
        self.assertTrue(hit["cancelled"])


# ---------------------------------------------------------------- day log and report

class TestLogAndReport(StoreCase):
    def test_day_log_lists_cancelled(self):
        s = self.s
        q = self.q["blocked"]
        s.cancel_quests([q], "moved to next year", when=NOW.replace(microsecond=0).isoformat())
        text = E.build_entry(NOW.date(), s.quests, [])
        self.assertIn("Cancelled today:", text)
        self.assertIn("Release package  (moved to next year)", text)
        self.assertNotIn("Cancelled today", E.build_entry(NOW.date() - datetime.timedelta(days=1),
                                                          s.quests, []))

    def test_report_counts_not_open(self):
        s = self.s
        s.cancel_quests([self.q["blocked"]], when=NOW.isoformat())
        d = R.collect(s, now=NOW)
        self.assertNotIn("Release package", [r["title"] for r in d["open"]])
        self.assertEqual((d["totals"]["open"], d["totals"]["cancelled30"]), (3, 1))
        bracket = next(c for c in d["chapters"] if c["name"] == "Bracket redesign")
        self.assertEqual(bracket["progress"], 0.0)            # 0 of 1: the cancelled one is out

    @unittest.skipUnless(HAVE, "openpyxl not installed")
    def test_summary_sheet_has_cancelled(self):
        from openpyxl import load_workbook
        s = self.s
        s.cancel_quests([self.q["blocked"]], when=NOW.isoformat())
        ws = load_workbook(R.export(s, self.dir, "Test", now=NOW))["Summary"]
        self.assertEqual((ws["H5"].value, ws["H6"].value), (1, "Cancelled, last 30 days"))


if __name__ == "__main__":
    unittest.main()
