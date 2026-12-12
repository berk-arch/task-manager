"""UI tests for the mini window, using real clicks/keys on an offscreen Qt."""
import os
import sys
import json
import shutil
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtCore import Qt, QPoint                      # noqa: E402
from PySide6.QtTest import QTest                           # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

from questline.theme import QSS                            # noqa: E402
from questline.window import MainWindow                    # noqa: E402
from questline.mini import MiniRow                         # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers
app.setStyleSheet(QSS)


def spin(n=3):
    for _ in range(n):
        app.processEvents()


class MiniCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.w = self.open_window()
        s = self.w.store
        s.quests.clear()
        ch = self.w.cur
        self.a = s.add_quest(ch, "Alpha", 0, 0)
        self.b = s.add_next(self.a, "Beta (locked)")
        self.c = s.add_quest(ch, "Gamma overdue", 0, 200)
        s.set_due(self.c, "2020-01-01")
        self.w.schedule_refresh()
        spin()

    def open_window(self):
        w = MainWindow(self.path)
        w.show()
        spin()
        return w

    def tearDown(self):
        self.w.close()
        spin()
        shutil.rmtree(self.dir, ignore_errors=True)

    def rows(self):
        return [r for r in self.w.mini.rows if isinstance(r, MiniRow)]

    def titles(self):
        return [self.w.store.quests[r.qid]["title"] for r in self.rows()]

    def test_toggle_and_order(self):
        self.assertFalse(self.w.mini.isVisible())
        QTest.keyClick(self.w, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)
        spin()
        self.assertTrue(self.w.mini.isVisible())
        self.assertEqual(self.titles(), ["Gamma overdue", "Alpha"])     # locked Beta not shown
        self.assertIn("2 to do", self.w.mini.count.text())
        self.assertIn("1 overdue", self.w.mini.count.text())
        self.w.toggle_mini()
        spin()
        self.assertFalse(self.w.mini.isVisible())

    def test_tick_completes_unlocks_and_undo(self):
        self.w.toggle_mini()
        spin()
        row = [r for r in self.rows() if r.qid == self.a][0]
        QTest.mouseClick(row.check, Qt.MouseButton.LeftButton)
        spin(5)
        st = self.w.store
        self.assertTrue(st.quests[self.a]["done"])
        self.assertEqual(self.titles(), ["Gamma overdue", "Beta (locked)"])   # Beta unlocked
        self.assertIn("Alpha", self.w.mini.toast.text())
        QTest.keyClick(self.w.mini, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)   # undo from mini
        spin(5)
        self.assertFalse(st.quests[self.a]["done"])
        self.assertEqual(self.titles(), ["Gamma overdue", "Alpha"])

    def test_quick_add_goes_to_loose(self):          # the Inbox is for team quests (v0.23.1)
        self.w.toggle_mini()
        spin()
        self.w.mini.quick.setFocus()
        QTest.keyClicks(self.w.mini.quick, "Call supplier")
        QTest.keyClick(self.w.mini.quick, Qt.Key.Key_Return)
        spin(5)
        q = [q for q in self.w.store.quests.values() if q["title"] == "Call supplier"]
        self.assertEqual(len(q), 1)
        self.assertEqual(q[0]["chapter"], "loose")
        self.assertIn("Call supplier", self.titles())
        on_disk = json.load(open(self.path, encoding="utf-8"))
        self.assertIn("Call supplier", [x["title"] for x in on_disk["quests"]])

    def test_double_click_opens_quest_in_main(self):
        self.w.cur = "inbox"
        self.w.refresh_all()
        self.w.toggle_mini()
        spin()
        row = [r for r in self.rows() if r.qid == self.c][0]
        QTest.mouseDClick(row, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(60, 10))
        spin()
        self.assertEqual(self.w.selected, self.c)
        self.assertEqual(self.w.cur, self.w.store.quests[self.c]["chapter"])
        self.assertEqual(self.w.title_edit.text(), "Gamma overdue")

    def test_pages_arrows_keys_wheel(self):
        for i in range(10):
            self.w.store.add_to_inbox("idea %d" % i)
        self.w.schedule_refresh()
        self.w.toggle_mini()
        spin()
        m = self.w.mini
        m.set_option("mini_rows", 5)
        spin()
        seen = set(self.titles())
        self.assertEqual(len(self.rows()), 5)
        self.assertTrue(m.pager.isVisible())
        self.assertEqual(m.page_label.text(), "1 / 3")                    # 12 quests, 5 per page
        self.assertFalse(m.btn_prev.isEnabled())
        QTest.mouseClick(m.btn_next, Qt.MouseButton.LeftButton)
        spin()
        self.assertEqual(m.page_label.text(), "2 / 3")
        seen |= set(self.titles())
        QTest.keyClick(m, Qt.Key.Key_PageDown)
        spin()
        self.assertEqual(m.page_label.text(), "3 / 3")
        self.assertEqual(len(self.rows()), 2)
        self.assertFalse(m.btn_next.isEnabled())
        seen |= set(self.titles())
        self.assertEqual(len(seen), 12)                                   # every quest reachable
        # wheel up over the list goes back a page
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtCore import QPointF, QPoint as QP
        ev = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QP(0, 0), QP(0, 120),
                         Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                         Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(m.todo_box, ev)
        spin()
        self.assertEqual(m.page_label.text(), "2 / 3")
        # completing everything on the last page moves back instead of showing an empty page
        QTest.keyClick(m, Qt.Key.Key_PageDown)
        spin()
        for r in list(self.rows()):
            self.w.store.set_done(r.qid, True)
        self.w.schedule_refresh()
        spin(5)
        self.assertEqual(m.page_label.text(), "2 / 2")
        self.assertEqual(len(self.rows()), 5)

    def test_long_texts_never_make_rows_wider_than_window(self):
        s = self.w.store
        ch = s.add_chapter("A very long chapter name for the production drawing package review " * 3)
        q = s.add_quest(ch, "A quest with an extremely long title that would never fit " * 3, 0, 0)
        s.quests[q]["waiting"], s.quests[q]["waiting_on"] = True, "Purchasing department " * 5
        self.w.schedule_refresh()
        self.w.toggle_mini()
        spin()
        m = self.w.mini
        m.resize(260, 400)
        spin()
        self.assertLessEqual(m.list_host.width(), m.area.viewport().width())

    def test_pager_hidden_when_everything_fits(self):
        self.w.toggle_mini()
        spin()
        self.assertFalse(self.w.mini.pager.isVisible())

    def done_rows(self):
        from questline.mini import DoneRow
        return [r for r in self.w.mini.rows if isinstance(r, DoneRow)]

    def test_done_today_section(self):
        self.w.toggle_mini()
        spin()
        m = self.w.mini
        self.assertIn("Done today (0)", m.done_head.text())
        row = [r for r in self.rows() if r.qid == self.a][0]
        QTest.mouseClick(row.check, Qt.MouseButton.LeftButton)          # complete Alpha
        spin(5)
        self.assertIn("Done today (1)", m.done_head.text())
        self.assertEqual([r.qid for r in self.done_rows()], [self.a])
        # untick in the done section -> reopened, back in the to-do list
        QTest.mouseClick(self.done_rows()[0].check, Qt.MouseButton.LeftButton)
        spin(5)
        self.assertFalse(self.w.store.quests[self.a]["done"])
        self.assertIn("Alpha", self.titles())
        self.assertEqual(self.done_rows(), [])

    def test_done_today_fold_limit_and_option(self):
        s = self.w.store
        for i in range(7):
            q = s.add_to_inbox("finished %d" % i)
            s.set_done(q, True)
        self.w.schedule_refresh()
        self.w.toggle_mini()
        spin()
        m = self.w.mini
        self.assertEqual(len(self.done_rows()), 5)                        # 5 newest + "+ 2 earlier"
        more = [r for r in m.rows if getattr(r, "text", lambda: "")() == "+ 2 earlier"]
        self.assertEqual(len(more), 1)
        QTest.mouseClick(more[0], Qt.MouseButton.LeftButton)
        spin()
        self.assertEqual(len(self.done_rows()), 7)
        QTest.mouseClick(m.done_head, Qt.MouseButton.LeftButton)          # fold
        spin()
        self.assertFalse(m.done_box.isVisible())
        self.assertTrue(self.w.settings.get("mini_done_folded"))
        m.set_option("mini_show_done", False)                             # right-click option off
        spin()
        self.assertFalse(m.done_head.isVisible())
        self.assertEqual(self.done_rows(), [])

    def test_settings_remembered_across_restart(self):
        self.w.toggle_mini()
        spin()
        self.w.mini.setGeometry(150, 120, 300, 350)
        self.w.mini.set_option("mini_opacity", 80)
        spin()
        self.w.close()
        spin()
        with open(os.path.join(self.dir, "settings.json"), encoding="utf-8") as f:
            saved = json.load(f)
        self.assertTrue(saved["mini_visible"])
        self.assertEqual(saved["mini_opacity"], 80)
        self.assertEqual(saved["mini_geometry"][2:], [300, 350])
        self.w = self.open_window()
        g = self.w.mini.geometry()
        self.assertEqual((g.width(), g.height()), (300, 350))
        self.assertAlmostEqual(self.w.mini.windowOpacity(), 0.8, places=2)

    def test_hiding_mini_while_main_minimised_brings_main_back(self):
        self.w.toggle_mini()
        self.w.showMinimized()
        spin()
        self.w.toggle_mini()
        spin()
        self.assertFalse(self.w.isMinimized())

    def test_alt_f4_on_mini_only_hides_it(self):
        self.w.toggle_mini()
        spin()
        self.w.mini.close()
        spin()
        self.assertFalse(self.w.mini.isVisible())
        self.assertTrue(self.w.isVisible())
        self.w.toggle_mini()
        spin()
        self.assertTrue(self.w.mini.isVisible())


if __name__ == "__main__":
    unittest.main()
