"""Phase 10: the wrapping title box, tasks in boxes (tick, rename, drag, keys), chapter rename
and reorder, the fold-away chapter list and the mini window's "Hide waiting" tick."""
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

from PySide6.QtCore import Qt, QPoint                            # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QInputDialog   # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import window as W                                # noqa: E402
from questline.config import INBOX, LOOSE                        # noqa: E402
from questline.store import Store                                # noqa: E402
from questline.settings import Settings                          # noqa: E402
from questline.editors import TITLE_MAX_LINES                    # noqa: E402
from questline.theme import QSS                                  # noqa: E402

app.setStyleSheet(QSS)
LEFT, NONE = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
ALT = Qt.KeyboardModifier.AltModifier

LONG = "Update the mounting bracket drawing after the supplier tolerance change on view B"


def pump(n=4):
    for _ in range(n):
        app.processEvents()


class TestStore(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.s = Store(os.path.join(self.dir, "quests.json"))
        self.a = self.s.add_chapter("A")
        self.b = self.s.add_chapter("B")
        self.c = self.s.add_chapter("C")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def users(self):
        return [c["id"] for c in self.s.chapters if not c.get("special")]

    def test_move_chapter_keeps_inbox_and_loose(self):
        start = self.users()
        self.assertTrue(self.s.move_chapter(self.c, 0))
        users = self.users()
        self.assertEqual(users[0], self.c)
        self.assertEqual(sorted(users), sorted(start))
        order = [c["id"] for c in self.s.user_chapters_in_order()]
        self.assertEqual(order[0], INBOX)
        self.assertEqual(order[-1], LOOSE)
        self.assertFalse(self.s.move_chapter(self.c, 0))            # already there
        self.assertFalse(self.s.move_chapter(INBOX, 2))             # specials never move
        self.s.move_chapter(self.c, 99)                             # clamped to the end
        self.assertEqual(self.users()[-1], self.c)

    def test_order_survives_save_and_load(self):
        self.s.move_chapter(self.c, 0)
        self.s.save()
        s2 = Store(self.s.path)
        self.assertEqual([c["id"] for c in s2.chapters if not c.get("special")], self.users())

    def test_rename_chapter(self):
        self.assertTrue(self.s.rename_chapter(self.a, "  Bracket   redesign "))
        self.assertEqual(self.s.chapter(self.a)["name"], "Bracket redesign")
        self.assertFalse(self.s.rename_chapter(self.a, "   "))
        self.assertFalse(self.s.rename_chapter(INBOX, "Mine"))

    def test_move_task(self):
        q = {"subtasks": [{"text": t, "done": False} for t in "abcd"]}
        self.assertTrue(Store.move_task(q, 0, 2))
        self.assertEqual([t["text"] for t in q["subtasks"]], list("bcad"))
        self.assertFalse(Store.move_task(q, 0, 9))
        self.assertFalse(Store.move_task(q, 1, 1))


class WindowCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.w = W.MainWindow(self.path)
        self.w.resize(1500, 1000)
        self.w.show()
        self.w.timer.stop()
        pump()
        s = self.s = self.w.store
        s.quests.clear()
        self.ch = self.w.cur
        self.qid = s.add_quest(self.ch, "Bracket", 0, 0)
        s.quests[self.qid]["subtasks"] = [{"text": t, "done": False}
                                          for t in ("First", "Second", "Third", "Fourth")]
        self.w.commit()
        self.w.open_quest(self.qid)
        pump()
        self.L = self.w.sub_list

    def tearDown(self):
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def tasks(self):
        return [t["text"] for t in self.s.quests[self.qid]["subtasks"]]

    def done(self):
        return [t["done"] for t in self.s.quests[self.qid]["subtasks"]]

    def center(self, row):
        return self.L.visualItemRect(self.L.item(row)).center()


class TestTitleBox(WindowCase):
    def test_long_title_wraps_and_grows(self):
        e = self.w.title_edit
        one = e.height()
        self.s.quests[self.qid]["title"] = LONG
        self.w.refresh_panel()
        pump()
        self.assertEqual(e.text(), LONG)
        self.assertGreater(e.line_count(), 1)
        self.assertGreater(e.height(), one)
        self.assertLessEqual(e.height(), one + (TITLE_MAX_LINES - 1) * e.fontMetrics().lineSpacing() + 2)

    def test_enter_saves_without_line_break(self):
        e = self.w.title_edit
        e.setFocus()
        e.selectAll()
        QTest.keyClicks(e, "New name")
        QTest.keyClick(e, Qt.Key.Key_Return)
        pump()
        self.assertEqual(self.s.quests[self.qid]["title"], "New name")
        self.assertNotIn("\n", e.toPlainText())

    def test_escape_undoes_typing(self):
        e = self.w.title_edit
        e.setFocus()
        e.selectAll()
        QTest.keyClicks(e, "Oops")
        QTest.keyClick(e, Qt.Key.Key_Escape)
        self.assertEqual(e.text(), "Bracket")

    def test_paste_joins_lines(self):
        e = self.w.title_edit
        e.setFocus()
        e.selectAll()
        QApplication.clipboard().setText("Line one\nline two")
        e.paste()
        self.assertEqual(e.text(), "Line one line two")


class TestTasks(WindowCase):
    def test_click_box_ticks_one_undo_step(self):
        r = self.L.visualItemRect(self.L.item(1))
        cb = self.L.check_rect(r).center().toPoint()
        QTest.mouseClick(self.L.viewport(), LEFT, NONE, cb)
        pump()
        self.assertEqual(self.done(), [False, True, False, False])
        self.assertTrue(self.L.is_done(1))              # painted green
        self.w.undo()
        pump()
        self.assertEqual(self.done(), [False] * 4)

    def test_click_text_does_not_tick(self):
        QTest.mouseClick(self.L.viewport(), LEFT, NONE, self.center(1) + QPoint(40, 0))
        pump()
        self.assertEqual(self.done(), [False] * 4)

    def test_drag_moves_task(self):
        vp = self.L.viewport()
        start, end = self.center(0), self.center(2) + QPoint(0, 8)
        QTest.mousePress(vp, LEFT, NONE, start)
        QTest.mouseMove(vp, start + QPoint(0, 10))
        QTest.mouseMove(vp, end)
        self.assertIsNotNone(self.L.drag_row)
        self.assertTrue(self.L._line.isVisible())         # where it will land
        QTest.mouseRelease(vp, LEFT, NONE, end)
        pump()
        self.assertEqual(self.tasks(), ["Second", "Third", "First", "Fourth"])
        self.assertEqual(self.L.currentRow(), 2)          # the moved task stays selected
        self.assertEqual(self.done(), [False] * 4)        # a drag never ticks
        self.w.undo()
        pump()
        self.assertEqual(self.tasks(), ["First", "Second", "Third", "Fourth"])

    def test_drag_to_end(self):
        vp = self.L.viewport()
        start = self.center(0)
        end = self.L.visualItemRect(self.L.item(3)).bottom() - 2
        QTest.mousePress(vp, LEFT, NONE, start)
        QTest.mouseMove(vp, start + QPoint(0, 10))
        QTest.mouseMove(vp, QPoint(start.x(), end))
        QTest.mouseRelease(vp, LEFT, NONE, QPoint(start.x(), end))
        pump()
        self.assertEqual(self.tasks(), ["Second", "Third", "Fourth", "First"])

    def test_alt_arrows_space_delete(self):
        self.L.setFocus()
        self.L.setCurrentRow(1)
        QTest.keyClick(self.L, Qt.Key.Key_Down, ALT)
        pump()
        self.assertEqual(self.tasks(), ["First", "Third", "Second", "Fourth"])
        self.assertEqual(self.L.currentRow(), 2)
        QTest.keyClick(self.L, Qt.Key.Key_Up, ALT)
        QTest.keyClick(self.L, Qt.Key.Key_Up, ALT)
        pump()
        self.assertEqual(self.tasks(), ["Second", "First", "Third", "Fourth"])
        QTest.keyClick(self.L, Qt.Key.Key_Up, ALT)        # already first: nothing
        pump()
        self.assertEqual(self.tasks()[0], "Second")
        QTest.keyClick(self.L, Qt.Key.Key_Space)
        pump()
        self.assertEqual(self.done()[0], True)
        QTest.keyClick(self.L, Qt.Key.Key_Delete)
        pump()
        self.assertEqual(self.tasks(), ["First", "Third", "Fourth"])

    def test_rename_double_click_and_f2(self):
        QTest.mouseDClick(self.L.viewport(), LEFT, NONE, self.center(2) + QPoint(40, 0))
        pump()
        ed = self.L.findChild(QLineEdit)
        self.assertIsNotNone(ed)
        ed.setText("  Third,   renamed ")
        QTest.keyClick(ed, Qt.Key.Key_Return)
        pump()
        self.assertEqual(self.tasks()[2], "Third, renamed")
        self.L.setFocus()
        self.L.setCurrentRow(0)
        QTest.keyClick(self.L, Qt.Key.Key_F2)
        pump()
        ed = self.L.findChild(QLineEdit)
        ed.setText("Gone")
        QTest.keyClick(ed, Qt.Key.Key_Escape)             # Esc keeps the old name
        pump()
        self.assertEqual(self.tasks()[0], "First")

    def test_add_task_still_works(self):
        self.w.sub_add.setText("Fifth")
        self.w.add_subtask()
        pump()
        self.assertEqual(self.tasks()[-1], "Fifth")
        self.assertEqual(self.L.count(), 5)


class TestChapters(WindowCase):
    def setUp(self):
        super().setUp()
        self.c2 = self.s.add_chapter("Second chapter")
        self.c3 = self.s.add_chapter("Third chapter")
        self.w.schedule_refresh()
        pump()
        self.C = self.w.chap_list

    def ids(self):
        return [self.C.item(r).data(Qt.ItemDataRole.UserRole) for r in range(self.C.count())]

    def row_of(self, cid):
        return self.ids().index(cid)

    def drag(self, frm, to_y):
        vp = self.C.viewport()
        start = self.C.visualItemRect(self.C.item(frm)).center()
        QTest.mousePress(vp, LEFT, NONE, start)
        QTest.mouseMove(vp, start + QPoint(0, 10))
        QTest.mouseMove(vp, QPoint(start.x(), to_y))
        QTest.mouseRelease(vp, LEFT, NONE, QPoint(start.x(), to_y))
        pump()

    def test_drag_chapter_up(self):
        target = self.C.visualItemRect(self.C.item(self.row_of(self.ch))).top() + 3
        self.drag(self.row_of(self.c3), target)
        ids = self.ids()
        self.assertEqual(ids[0], INBOX)
        self.assertLess(ids.index(self.c3), ids.index(self.ch))
        self.assertEqual(ids[-1], LOOSE)
        self.w.undo()
        pump()
        self.assertLess(self.ids().index(self.ch), self.ids().index(self.c3))

    def test_cannot_drop_above_inbox_or_below_loose(self):
        self.drag(self.row_of(self.c2), self.C.visualItemRect(self.C.item(0)).top() + 2)
        self.assertEqual(self.ids()[0], INBOX)
        self.assertEqual(self.ids()[1], self.c2)
        self.drag(self.row_of(self.c2), self.C.visualItemRect(self.C.item(self.C.count() - 1)).bottom() - 2)
        self.assertEqual(self.ids()[-1], LOOSE)
        self.assertEqual(self.ids()[-2], self.c2)

    def test_inbox_does_not_drag(self):
        before = self.ids()
        self.drag(0, self.C.visualItemRect(self.C.item(3)).bottom() - 2)
        self.assertEqual(self.ids(), before)

    def test_alt_arrows(self):
        self.C.setFocus()
        self.C.setCurrentRow(self.row_of(self.c2))
        pump()
        QTest.keyClick(self.C, Qt.Key.Key_Down, ALT)
        pump()
        self.assertLess(self.ids().index(self.c3), self.ids().index(self.c2))

    def test_double_click_renames(self):
        orig = QInputDialog.getText
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Renamed chapter", True))
        try:
            r = self.row_of(self.c2)
            QTest.mouseDClick(self.C.viewport(), LEFT, NONE, self.C.visualItemRect(self.C.item(r)).center())
            pump()
            self.assertEqual(self.s.chapter(self.c2)["name"], "Renamed chapter")
            self.C.setFocus()
            self.C.setCurrentRow(0)                       # Inbox: F2 does nothing
            QTest.keyClick(self.C, Qt.Key.Key_F2)
            pump()
            self.assertEqual(self.s.chapter(INBOX)["name"], "Inbox")
        finally:
            QInputDialog.getText = orig

    def test_fold_remembered(self):
        self.assertTrue(self.w.side.isVisible())
        QTest.keyClick(self.w, Qt.Key.Key_B, Qt.KeyboardModifier.ControlModifier)
        pump()
        self.assertFalse(self.w.side.isVisible())
        self.assertTrue(self.w.side_strip.isVisible())
        self.assertTrue(Settings(self.w.settings.path).get("chapters_folded"))
        QTest.mouseClick(self.w.btn_unfold, LEFT)
        pump()
        self.assertTrue(self.w.side.isVisible())
        self.assertFalse(Settings(self.w.settings.path).get("chapters_folded"))


class TestMiniHideWaiting(WindowCase):
    def test_tick_hides_waiting_and_counts_them(self):
        s = self.s
        other = s.add_quest(self.ch, "Ask supplier", 300, 0)
        s.quests[other]["waiting"] = True
        self.w.commit()
        self.w.toggle_mini()
        pump()
        m = self.w.mini
        titles = lambda: [r.qid for r in m.rows if hasattr(r, "qid") and r.__class__.__name__ == "MiniRow"]
        self.assertIn(other, titles())
        m.hide_wait.setChecked(True)
        pump()
        self.assertNotIn(other, titles())
        self.assertIn(self.qid, titles())
        self.assertIn("1 hidden", m.count.text())
        with open(self.w.settings.path, encoding="utf-8") as f:
            self.assertTrue(json.load(f)["mini_hide_waiting"])
        m.hide_wait.setChecked(False)
        pump()
        self.assertIn(other, titles())


if __name__ == "__main__":
    unittest.main()
