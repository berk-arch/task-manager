"""Phase 7: tidier panel, copy/cut/paste/duplicate, multi-select with bulk edits, Alt-snap
and the align commands. UI parts run offscreen with real mouse and key events."""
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

from PySide6.QtCore import Qt, QPoint, QPointF, QEvent           # noqa: E402
from PySide6.QtGui import QMouseEvent, QGuiApplication           # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox          # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import window as W                                # noqa: E402
from questline.config import NODE_W, NODE_H                      # noqa: E402
from questline.store import Store                                # noqa: E402
from questline.theme import QSS                                  # noqa: E402
from questline.layout import (snap_to_neighbours, align_row, align_column,   # noqa: E402
                              space_evenly, text_to_titles, GAP)

app.setStyleSheet(QSS)
LEFT, CTRL, ALT, NONE = (Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier,
                         Qt.KeyboardModifier.AltModifier, Qt.KeyboardModifier.NoModifier)


def pump(n=4):
    for _ in range(n):
        app.processEvents()


# ------------------------------------------------------------------ pure logic
class TestLayout(unittest.TestCase):
    def test_snap_within_reach_only(self):
        others = [(400, 0), (0, 300)]
        self.assertEqual(snap_to_neighbours(420, 140, others)[:2], (400, 140))     # column only
        self.assertEqual(snap_to_neighbours(150, 280, others)[:2], (150, 300))     # row only
        self.assertEqual(snap_to_neighbours(431, 140, others)[:2], (431, 140))     # 31 > 30: no snap
        x, y, col, row = snap_to_neighbours(390, 310, [(400, 0), (0, 300)])
        self.assertEqual((x, y, col, row), (400, 300, (400, 0), (0, 300)))
        # the closer column wins
        self.assertEqual(snap_to_neighbours(100, 0, [(80, 500), (110, 900)])[0], 110)

    def test_align_row_and_column(self):
        cards = {"a": (0, 10), "b": (300, 80), "c": (100, 200)}       # c overlaps a in x
        row = align_row(cards)
        self.assertEqual({p[1] for p in row.values()}, {10})          # y of the left-most card
        xs = sorted(p[0] for p in row.values())
        for a, b in zip(xs, xs[1:]):
            self.assertGreaterEqual(b - a, NODE_W + GAP)               # pushed apart, no overlap
        self.assertEqual(row["a"], (0, 10))                            # the first card stays
        col = align_column({"a": (50, 0), "b": (0, 30), "c": (200, 400)})
        self.assertEqual({p[0] for p in col.values()}, {50})          # x of the top-most card
        ys = sorted(p[1] for p in col.values())
        for a, b in zip(ys, ys[1:]):
            self.assertGreaterEqual(b - a, NODE_H + GAP)

    def test_space_evenly(self):
        out = space_evenly({"a": (0, 0), "b": (300, 5), "c": (1000, 0), "d": (900, 40)})
        xs = sorted(p[0] for p in out.values())
        self.assertEqual(xs[0], 0)
        self.assertEqual(xs[-1], 1000)
        gaps = {b - a for a, b in zip(xs, xs[1:])}
        self.assertLessEqual(max(gaps) - min(gaps), 1)                 # equal gaps
        self.assertEqual(out["b"][1], 5)                               # rows untouched
        tight = space_evenly({"a": (0, 0), "b": (10, 0), "c": (20, 0)})
        xs = sorted(p[0] for p in tight.values())
        self.assertGreaterEqual(xs[1] - xs[0], NODE_W + GAP)          # never overlapping

    def test_text_to_titles(self):
        text = "- Call supplier\n\n* Check drawing\n• Order bolts\n1. First\n2) Second\n" \
               "[ ] Open item\n[x] Done item\n-5 V rail check\n3.5 mm bracket\n   plain line  \n"
        self.assertEqual(text_to_titles(text), [
            "Call supplier", "Check drawing", "Order bolts", "First", "Second", "Open item",
            "Done item", "-5 V rail check", "3.5 mm bracket", "plain line"])
        self.assertEqual(len(text_to_titles("x" * 500)[0]), 200)


class TestStoreEditing(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.s = Store(os.path.join(self.dir, "quests.json"))
        self.s.quests.clear()
        self.ch = self.s.add_chapter("A")
        self.ch2 = self.s.add_chapter("B")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_paste_keeps_inner_links_only(self):
        s = self.s
        out = s.add_quest(self.ch, "Outside", 0, 0)
        a = s.add_quest(self.ch, "A", 300, 0, [out])
        b = s.add_quest(self.ch, "B", 600, 0, [a])
        side = s.add_side(a, "Side of A")
        lone_side = s.add_side(out, "Side of outside")
        s.quests[a]["subtasks"] = [{"text": "t1", "done": True}]
        s.set_done(a, True)
        s.set_jira_url(b, "https://jira.example/B-1")
        new = s.paste_quests(self.ch2, s.copy_quests([a, b, side, lone_side]), 1000, 2000)
        na, nb, nside, nlone = (s.quests[i] for i in new)
        self.assertEqual(na["deps"], [])                       # link to "Outside" dropped
        self.assertEqual(nb["deps"], [na["id"]])               # chain kept
        self.assertEqual((nside["kind"], nside["deps"]), ("side", [na["id"]]))
        self.assertEqual((nlone["kind"], nlone["deps"]), ("main", []))   # parent not copied
        self.assertFalse(na["done"])
        self.assertEqual(na["done_at"], "")
        self.assertEqual([(t["text"], t["done"], t["done_at"]) for t in na["subtasks"]],
                         [("t1", False, "")])
        self.assertTrue(na["subtasks"][0]["added"])          # the copy is a new task (v8)
        self.assertEqual(nb["jira_url"], "https://jira.example/B-1")
        self.assertEqual({q["chapter"] for q in (na, nb, nside, nlone)}, {self.ch2})
        self.assertEqual((min(s.quests[i]["x"] for i in new), min(s.quests[i]["y"] for i in new)),
                         (1000, 2000))                           # top-left card at the paste spot
        self.assertEqual(nb["x"] - na["x"], 300)                 # layout kept
        self.assertTrue(set(new).isdisjoint({out, a, b, side, lone_side}))
        self.assertEqual(s.quests[a]["subtasks"][0]["done"], True)   # originals untouched

    def test_complete_many_in_dependency_order(self):
        s = self.s
        gate = s.add_quest(self.ch, "Gate", 0, 0)
        a = s.add_quest(self.ch, "A", 300, 0)
        b = s.add_quest(self.ch, "B", 600, 0, [a])
        c = s.add_quest(self.ch, "C", 900, 0, [b])
        d = s.add_quest(self.ch, "D", 1200, 0, [gate])
        locked = s.complete_many([c, b, a, d])          # given in the "wrong" order
        self.assertEqual(locked, [d])
        self.assertTrue(all(s.quests[i]["done"] for i in (a, b, c)))

    def test_move_many_keeps_group(self):
        s = self.s
        out = s.add_quest(self.ch, "Outside", 0, 0)
        a = s.add_quest(self.ch, "A", 300, 100, [out])
        b = s.add_quest(self.ch, "B", 600, 100, [a])
        after = s.add_quest(self.ch, "After", 900, 100, [b])
        side = s.add_side(b, "Side")
        s.move_many([a, b], self.ch2)
        self.assertEqual({s.quests[i]["chapter"] for i in (a, b, side)}, {self.ch2})
        self.assertEqual(s.quests[b]["deps"], [a])
        self.assertEqual(s.quests[a]["deps"], [out])           # links across chapters stay
        self.assertEqual(s.quests[after]["deps"], [b])
        self.assertEqual(s.quests[b]["x"] - s.quests[a]["x"], 300)


# ------------------------------------------------------------------ the window
class WindowCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.w = W.MainWindow(os.path.join(self.dir, "quests.json"))
        self.w.resize(1500, 900)
        self.w.show()
        self.w.timer.stop()
        pump()
        self._question = W.QMessageBox.question
        W.QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
        s = self.w.store
        s.quests.clear()
        self.ch = self.w.cur
        self.other_ch = s.add_chapter("Other chapter")
        self.a = s.add_quest(self.ch, "Alpha", 0, 0)
        self.b = s.add_quest(self.ch, "Bravo", 300, 0, [self.a])
        self.c = s.add_quest(self.ch, "Charlie", 0, 300)
        self.d = s.add_quest(self.ch, "Delta", 620, 300)
        self.w.selected = None
        self.w.schedule_refresh()
        pump()
        self.w.view.resetTransform()
        self.w.view.centerOn(450, 150)
        pump()

    def tearDown(self):
        W.QMessageBox.question = self._question
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def q(self, qid):
        return self.w.store.quests[qid]

    def vpos(self, qid, dx=0.0, dy=0.0):
        n = self.w.nodes[qid]
        return self.w.view.mapFromScene(n.mapToScene(QPointF(NODE_W / 2 + dx, NODE_H / 2 + dy)))

    def send(self, typ, pos, button, buttons, mods):
        vp = self.w.view.viewport()
        ev = QMouseEvent(typ, QPointF(pos), QPointF(vp.mapToGlobal(pos)), button, buttons, mods)
        QApplication.sendEvent(vp, ev)

    def drag(self, a, b, mods=NONE, steps=6):
        self.send(QEvent.Type.MouseButtonPress, a, LEFT, LEFT, mods)
        for i in range(1, steps + 1):
            p = QPoint(int(a.x() + (b.x() - a.x()) * i / steps), int(a.y() + (b.y() - a.y()) * i / steps))
            self.send(QEvent.Type.MouseMove, p, Qt.MouseButton.NoButton, LEFT, mods)
        self.send(QEvent.Type.MouseButtonRelease, b, LEFT, Qt.MouseButton.NoButton, mods)
        pump()

    def click(self, qid, mods=NONE):
        QTest.mouseClick(self.w.view.viewport(), LEFT, mods, self.vpos(qid))
        pump()

    def select(self, *ids):
        self.click(ids[0])
        for qid in ids[1:]:
            self.click(qid, CTRL)
        self.assertEqual(set(self.w.sel_ids()), set(ids))

    def key(self, k, mods=NONE):
        self.w.view.setFocus()
        QTest.keyClick(self.w.view, k, mods)
        pump()


class TestPanel(WindowCase):
    def test_fields_only_when_ticked(self):
        self.click(self.a)
        w = self.w
        self.assertFalse(w.wait_edit.isVisible())
        self.assertFalse(w.jira_box.isVisible())
        QTest.mouseClick(w.wait_check, LEFT)
        pump()
        self.assertTrue(w.wait_edit.isVisible())
        QTest.mouseClick(w.jira_check, LEFT)
        pump()
        self.assertTrue(w.jira_box.isVisible())
        w.store.set_jira_url(self.a, "https://jira.example/A-1")
        QTest.mouseClick(w.jira_check, LEFT)          # untick: hidden, the link is kept
        pump()
        self.assertFalse(w.jira_box.isVisible())
        QTest.mouseClick(w.jira_check, LEFT)
        pump()
        self.assertEqual(w.jira_edit.text(), "https://jira.example/A-1")
        self.assertFalse(hasattr(w, "move_combo"))     # moving is in the right-click menu

    def test_complete_left_wider_trash_red_icon(self):
        self.click(self.a)
        w = self.w
        c, t = w.btn_complete, w.btn_del
        self.assertEqual(t.text(), "")
        self.assertFalse(t.icon().isNull())
        self.assertLess(c.mapTo(w, QPoint(0, 0)).x(), t.mapTo(w, QPoint(0, 0)).x())
        self.assertEqual(c.mapTo(w, QPoint(0, 0)).y(), t.mapTo(w, QPoint(0, 0)).y())   # same row
        self.assertEqual(c.height(), t.height())
        self.assertGreater(c.width(), 3 * t.width())
        self.assertEqual(t.objectName(), "trash")
        QTest.mouseClick(t, LEFT)                       # asks (answered Yes here), then deletes
        pump()
        self.assertNotIn(self.a, w.store.quests)
        w.undo()
        pump()
        self.assertIn(self.a, w.store.quests)


class TestMultiSelect(WindowCase):
    def test_ctrl_click_adds_and_removes(self):
        self.select(self.a, self.c)
        self.assertEqual(self.w.stack.currentIndex(), 2)
        self.assertIn("2 QUESTS SELECTED", self.w.m_head.text())
        self.click(self.c, CTRL)
        self.assertEqual(self.w.sel_ids(), [self.a])
        self.assertEqual(self.w.stack.currentIndex(), 1)

    def test_ctrl_drag_draws_selection_box(self):
        v = self.w.view
        start = v.mapFromScene(QPointF(-40, 250))
        end = v.mapFromScene(QPointF(1000, 420))
        self.drag(start, end, CTRL)
        self.assertEqual(set(self.w.sel_ids()), {self.c, self.d})
        self.assertEqual(v.dragMode(), v.DragMode.ScrollHandDrag)     # back to panning

    def test_plain_drag_on_empty_space_pans(self):
        v = self.w.view
        before = v.mapToScene(v.viewport().rect().center())
        self.drag(v.mapFromScene(QPointF(-40, 250)), v.mapFromScene(QPointF(200, 420)))
        self.assertEqual(self.w.sel_ids(), [])
        self.assertNotEqual(v.mapToScene(v.viewport().rect().center()), before)

    def test_space_completes_all_and_one_undo(self):
        self.select(self.b, self.a)                    # b needs a: still completes both
        self.key(Qt.Key.Key_Space)
        self.assertTrue(self.q(self.a)["done"] and self.q(self.b)["done"])
        self.assertEqual(set(self.w.sel_ids()), {self.a, self.b})         # selection survives
        self.assertEqual(self.w.m_complete.text(), "Reopen all")
        self.w.undo()
        pump()
        self.assertFalse(self.q(self.a)["done"] or self.q(self.b)["done"])

    def test_keys_and_panel_apply_to_all(self):
        self.select(self.a, self.c, self.d)
        self.key(Qt.Key.Key_4)
        self.assertEqual({self.q(i)["importance"] for i in (self.a, self.c, self.d)}, {3})
        self.key(Qt.Key.Key_J)
        self.assertTrue(all(self.q(i)["jira"] for i in (self.a, self.c, self.d)))
        self.assertEqual(self.q(self.b)["jira"], False)
        w = self.w
        w.store.add_category("Design")
        w.refresh_panel()
        w.on_multi_category(w.m_cat.findData("Design"))
        pump()
        self.assertEqual({self.q(i)["category"] for i in (self.a, self.c, self.d)}, {"Design"})
        QTest.mouseClick(w.m_wait, LEFT)
        pump()
        self.assertTrue(all(self.q(i)["waiting"] for i in (self.a, self.c, self.d)))
        w.toggle_flag_selected("waiting")
        pump()
        self.assertFalse(any(self.q(i)["waiting"] for i in (self.a, self.c, self.d)))

    def test_mixed_values_show_as_mixed(self):
        self.w.store.set_importance(self.a, 3)
        self.w.store.set_jira(self.a, True)
        self.w.schedule_refresh()
        pump()
        self.select(self.a, self.c)
        self.assertEqual(self.w.m_imp.currentText(), "Mixed")
        self.assertEqual(self.w.m_jira.checkState(), Qt.CheckState.PartiallyChecked)
        QTest.mouseClick(self.w.m_jira, LEFT, NONE, QPoint(8, self.w.m_jira.height() // 2))  # mixed -> all on
        pump()
        self.assertTrue(self.q(self.c)["jira"])

    def test_delete_several_and_undo(self):
        self.select(self.c, self.d)
        self.key(Qt.Key.Key_Delete)
        self.assertNotIn(self.c, self.w.store.quests)
        self.assertNotIn(self.d, self.w.store.quests)
        self.w.undo()
        pump()
        self.assertIn(self.c, self.w.store.quests)
        self.assertIn(self.d, self.w.store.quests)

    def test_dragging_one_moves_all_one_undo(self):
        self.select(self.a, self.c)
        before = [(self.q(i)["x"], self.q(i)["y"]) for i in (self.a, self.c)]
        start = self.vpos(self.a)
        self.drag(start, start + QPoint(103, 47))
        after = [(self.q(i)["x"], self.q(i)["y"]) for i in (self.a, self.c)]
        for (x0, y0), (x1, y1) in zip(before, after):
            self.assertEqual((x1 - x0, y1 - y0), (100, 50))        # moved together, grid-snapped
            self.assertEqual((x1 % 10, y1 % 10), (0, 0))
        self.assertEqual((self.q(self.d)["x"], self.q(self.d)["y"]), (620, 300))   # not selected
        self.w.undo()
        pump()
        self.assertEqual([(self.q(i)["x"], self.q(i)["y"]) for i in (self.a, self.c)], before)

    def test_bulk_menu_actions(self):
        self.select(self.c, self.d)
        self.w.align_selected("row")
        pump()
        self.assertEqual(self.q(self.c)["y"], self.q(self.d)["y"])
        self.w.move_many(self.w.sel_ids(), self.other_ch)
        pump()
        self.assertEqual({self.q(self.c)["chapter"], self.q(self.d)["chapter"]}, {self.other_ch})


class TestAltSnap(WindowCase):
    def test_alt_drag_lines_up_with_neighbour(self):
        # Charlie (0, 300) dragged next to Delta's column: 620 + 23 is within reach
        start = self.vpos(self.c)
        target = self.w.view.mapFromScene(self.w.nodes[self.c].mapToScene(
            QPointF(NODE_W / 2, NODE_H / 2)) + QPointF(643, 157))
        self.send(QEvent.Type.MouseButtonPress, start, LEFT, LEFT, NONE)
        self.send(QEvent.Type.MouseMove, target, Qt.MouseButton.NoButton, LEFT, ALT)
        self.assertTrue(self.w.guides)                          # guide line shown while dragging
        self.send(QEvent.Type.MouseButtonRelease, target, LEFT, Qt.MouseButton.NoButton, ALT)
        pump()
        self.assertEqual(self.q(self.c)["x"], 620)              # exactly Delta's column
        self.assertFalse(self.w.guides)

    def test_without_alt_only_grid(self):
        start = self.vpos(self.c)
        self.drag(start, start + QPoint(643, 157))
        self.assertEqual(self.q(self.c)["x"], 640)
        self.assertFalse(self.w.guides)

    def test_alt_out_of_reach_does_not_snap(self):
        start = self.vpos(self.c)
        self.drag(start, start + QPoint(570, 0), ALT)           # 50 from Delta: too far
        self.assertEqual(self.q(self.c)["x"], 570)


class TestCopyPaste(WindowCase):
    def test_copy_paste_into_other_chapter(self):
        self.select(self.a, self.b)
        self.key(Qt.Key.Key_C, CTRL)
        self.assertEqual(QGuiApplication.clipboard().text().replace("\r\n", "\n"), "Alpha\nBravo")
        self.w.store.set_done(self.a, True)
        w = self.w
        w.cur = self.other_ch
        w.selected, w.sel_set = None, []
        w.refresh_all()
        pump()
        w.paste(at=(100, 100))
        pump()
        new = w.sel_ids()
        self.assertEqual(len(new), 2)
        qs = {self.q(i)["title"]: self.q(i) for i in new}
        self.assertEqual(qs["Bravo"]["deps"], [qs["Alpha"]["id"]])
        self.assertFalse(qs["Alpha"]["done"])
        self.assertEqual((qs["Alpha"]["x"], qs["Alpha"]["y"]), (100, 100))
        self.assertEqual({q["chapter"] for q in qs.values()}, {self.other_ch})
        w.undo()
        pump()
        self.assertTrue(all(i not in w.store.quests for i in new))

    def test_paste_text_lines(self):
        QGuiApplication.clipboard().setText("- Call supplier\n- Check drawing\n\n- Order bolts")
        self.w.paste(at=(1000, 0))
        pump()
        titles = sorted(self.q(i)["title"] for i in self.w.sel_ids())
        self.assertEqual(titles, ["Call supplier", "Check drawing", "Order bolts"])

    def test_ctrl_c_in_text_box_copies_text_not_quests(self):
        self.click(self.a)
        e = self.w.title_edit
        e.setFocus()
        e.selectAll()
        QTest.keyClick(e, Qt.Key.Key_C, CTRL)
        pump()
        self.assertEqual(self.w.clip, [])
        self.assertEqual(QGuiApplication.clipboard().text(), "Alpha")

    def test_duplicate_and_cut(self):
        self.click(self.c)
        self.key(Qt.Key.Key_D, CTRL)
        new = self.w.sel_ids()
        self.assertEqual(len(new), 1)
        self.assertNotEqual(new[0], self.c)
        self.assertEqual(self.q(new[0])["title"], "Charlie")
        self.assertEqual(self.q(new[0])["x"], self.q(self.c)["x"])
        self.assertGreater(self.q(new[0])["y"], self.q(self.c)["y"])
        self.click(self.d)
        self.key(Qt.Key.Key_X, CTRL)
        self.assertNotIn(self.d, self.w.store.quests)
        self.w.paste(at=(2000, 0))
        pump()
        self.assertEqual(self.q(self.w.sel_ids()[0])["title"], "Delta")

    def test_copy_takes_side_quests_along(self):
        side = self.w.store.add_side(self.c, "Side of Charlie")
        self.w.schedule_refresh()
        pump()
        self.w.copy_selected([self.c])
        self.assertEqual([q["title"] for q in self.w.clip], ["Charlie", "Side of Charlie"])
        self.assertIn(side, [q["id"] for q in self.w.clip])

    def test_select_all(self):
        self.key(Qt.Key.Key_A, CTRL)
        self.assertEqual(set(self.w.sel_ids()), {self.a, self.b, self.c, self.d})


if __name__ == "__main__":
    unittest.main()
