"""Phase 15 (Comfort): the map redraws only the cards that changed, search (Ctrl+F), zoom to
fit, Enter = next quest, F2 = rename, and Export backup."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import datetime                                                   # noqa: E402
import json                                                       # noqa: E402
import shutil                                                     # noqa: E402
import tempfile                                                   # noqa: E402

from PySide6.QtCore import Qt                                     # noqa: E402
from PySide6.QtTest import QTest                                  # noqa: E402
from PySide6.QtWidgets import QApplication                      # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import backup as B                                 # noqa: E402
from questline.search import find                                 # noqa: E402
from test_phase12 import WindowCase, pump                        # noqa: E402

CTRL = Qt.KeyboardModifier.ControlModifier


# ---------------------------------------------------------------- 15.x redraw only what changed

class TestRedraw(WindowCase):
    def test_unchanged_cards_are_kept(self):
        w, s = self.w, self.s
        before = dict(w.nodes)
        s.quests[self.b]["title"] = "Order nuts"
        w.commit()
        w.refresh_all()
        self.assertIs(w.nodes[self.a], before[self.a])          # kept
        self.assertIs(w.nodes[self.c], before[self.c])
        self.assertIsNot(w.nodes[self.b], before[self.b])       # rebuilt
        self.assertEqual(len([i for i in w.scene.items() if i in w.nodes.values()]), 3)

    def test_new_removed_and_linked(self):
        w, s = self.w, self.s
        d = s.add_quest(self.ch, "New one", 600, 0)
        s.link(d, self.c)                                       # d waits for c
        w.commit()
        w.refresh_all()
        self.assertIn(d, w.nodes)
        self.assertEqual(len(w.edges), 1)
        s.delete_quest(self.a)
        w.commit()
        w.refresh_all()
        self.assertNotIn(self.a, w.nodes)
        cards = [i for i in w.scene.items() if i in w.nodes.values()]
        self.assertEqual(len(cards), 3)

    def test_selection_survives(self):
        w = self.w
        w.open_quest(self.b)
        pump()
        self.s.quests[self.b]["title"] = "Order washers"
        w.commit()
        w.refresh_all()
        self.assertTrue(w.nodes[self.b].isSelected())
        self.assertEqual([qid for qid, n in w.nodes.items() if n.isSelected()], [self.b])

    def test_other_chapter_starts_fresh(self):
        w = self.w
        old = dict(w.nodes)
        w.rebuild_scene()
        self.assertTrue(all(w.nodes[q] is not old[q] for q in old))

    def test_blocks_map_matches_blocks(self):
        s = self.s
        s.link(self.b, self.a)
        s.link(self.c, self.a)
        bmap = s.blocks_map()
        for qid in s.quests:
            self.assertEqual(sorted(bmap.get(qid, [])), sorted(s.blocks(qid)))
            self.assertEqual(s.outside_links(qid, bmap), s.outside_links(qid))


# ---------------------------------------------------------------- reminders keep the keyboard

class TestRemindersQuiet(WindowCase):
    def test_no_reminders_after_close(self):
        self.w.close()
        pump()
        self.assertEqual(self.w.check_reminders(), [])


# ---------------------------------------------------------------- 15.x search (Ctrl+F)

class TestSearch(WindowCase):
    def setUp(self):
        super().setUp()
        s = self.s
        s.quests[self.a]["desc"] = "Goal: the bracket holds 40 kg."
        s.quests[self.c]["subtasks"].append({"text": "Ask Anna for the bolt torque", "done": False})
        self.other = s.add_chapter("Workshop")
        self.d = s.add_quest(self.other, "Bolt rack", 0, 0)
        s.set_done(self.b, True)
        self.w.commit()
        self.w.refresh_all()

    def test_find(self):
        s = self.s
        ids = [h["id"] for h in find(s, "bolt")]
        self.assertEqual(ids[-1], self.b)                       # done quests come last
        self.assertEqual(set(ids), {self.b, self.c, self.d})
        self.assertEqual(ids[0], self.d)                        # title hit before a task hit
        hit = find(s, "BRACKET drawing")[0]
        self.assertEqual((hit["id"], hit["where"]), (self.a, "title"))   # any case
        self.assertEqual(find(s, "BRACKET 40")[0]["where"], "notes")     # 40 only in the notes
        hit = find(s, "40 kg")[0]
        self.assertEqual((hit["id"], hit["where"]), (self.a, "notes"))
        self.assertIn("40 kg", hit["snippet"])
        task = next(h for h in find(s, "torque"))
        self.assertEqual((task["where"], task["chapter"]), ("task", s.chapter(self.ch)["name"]))
        self.assertEqual(find(s, "   "), [])
        self.assertEqual(find(s, "bolt zebra"), [])             # every word must match

    def test_window_jumps_to_other_chapter(self):
        w = self.w
        QTest.keyClick(w, Qt.Key.Key_F, CTRL)
        pump()
        win = w.search_win
        self.assertTrue(win.isVisible())
        self.assertFalse(win.isModal())
        QTest.keyClicks(win.box, "bolt rack")      # "rack" alone: Bracket too
        self.assertEqual(win.list.count(), 1)
        self.assertIn("1 found", win.count.text())
        QTest.keyClick(win.box, Qt.Key.Key_Return)
        pump()
        self.assertFalse(win.isVisible())
        self.assertEqual((w.cur, w.selected), (self.other, self.d))
        self.assertTrue(w.nodes[self.d].isSelected())

    def test_window_arrows_and_click(self):
        w = self.w
        win = w.open_search()
        win.box.setText("bolt")
        QTest.keyClick(win.box, Qt.Key.Key_Down)
        self.assertEqual(win.list.currentRow(), 1)
        win.jump(win.list.item(2))
        pump()
        self.assertEqual(w.selected, self.b)
        win = w.open_search()                                   # same window, text kept
        self.assertEqual(win.box.selectedText(), "bolt")
        win.box.setText("nothing like this")
        self.assertEqual(win.count.text(), "Nothing found.")


# ---------------------------------------------------------------- 15.x Enter, F2, zoom to fit

class TestKeys(WindowCase):
    def focus_map(self):
        self.w.activateWindow()
        self.w.view.setFocus()
        pump()

    def test_enter_adds_next_and_chains(self):
        w, s = self.w, self.s
        w.open_quest(self.c)
        self.focus_map()
        QTest.keyClick(w.view, Qt.Key.Key_Return)
        pump()
        new = w.selected
        q = s.quests[new]
        self.assertEqual((q["deps"], q["x"], q["y"]), ([self.c], s.quests[self.c]["x"] + 190,
                                                      s.quests[self.c]["y"]))
        self.assertTrue(w.title_edit.hasFocus())
        QTest.keyClicks(w.title_edit, "Send report")            # typed over the selected name
        QTest.keyClick(w.title_edit, Qt.Key.Key_Return)
        pump()
        self.assertEqual(s.quests[new]["title"], "Send report")
        self.assertTrue(w.view.hasFocus())                      # back on the map ...
        QTest.keyClick(w.view, Qt.Key.Key_Enter)                # ... so Enter adds the next one
        pump()
        self.assertEqual(s.quests[w.selected]["deps"], [new])
        for _ in range(3):                                      # add, rename, add
            w.undo()
        pump()
        self.assertNotIn(new, s.quests)

    def test_enter_with_nothing_or_several_selected(self):
        w, s = self.w, self.s
        w.selected, w.sel_set = None, []
        w.refresh_all()
        n = len(s.quests)
        self.assertIsNotNone(w.add_next_key())
        self.assertEqual(len(s.quests), n + 1)
        w.select_all()
        pump()
        self.assertIsNone(w.add_next_key())
        self.assertEqual(len(s.quests), n + 1)

    def test_f2_renames_and_esc_cancels(self):
        w, s = self.w, self.s
        w.open_quest(self.a)
        self.focus_map()
        QTest.keyClick(w.view, Qt.Key.Key_F2)
        self.assertTrue(w.title_edit.hasFocus())
        QTest.keyClicks(w.title_edit, "Typo")
        QTest.keyClick(w.title_edit, Qt.Key.Key_Escape)
        pump()
        self.assertEqual(s.quests[self.a]["title"], "Bracket drawing")
        self.assertTrue(w.view.hasFocus())
        QTest.keyClick(w.view, Qt.Key.Key_F2)
        QTest.keyClicks(w.title_edit, "Bracket drawing v2")
        QTest.keyClick(w.title_edit, Qt.Key.Key_Return)
        pump()
        self.assertEqual(s.quests[self.a]["title"], "Bracket drawing v2")

    def test_zoom_to_fit(self):
        w = self.w
        for i in range(12):
            self.s.add_quest(self.ch, "Far %d" % i, 600 + 300 * i, 300 * i)
        w.commit()
        w.refresh_all()
        QTest.keyClick(w, Qt.Key.Key_0, CTRL)
        pump()
        self.assertLess(w.view.transform().m11(), 1.0)


# ---------------------------------------------------------------- 15.x export backup

class TestBackup(WindowCase):
    def setUp(self):
        super().setUp()
        self.out = tempfile.mkdtemp()
        self.asked = []
        self.answer = self.out

        def pick(start):
            self.asked.append(start)
            return self.answer
        self.w.pick_folder_fn = pick
        self.clock = datetime.datetime(2026, 12, 4, 9, 30)

    def tearDown(self):
        super().tearDown()
        shutil.rmtree(self.out, ignore_errors=True)

    def test_name_and_no_overwrite(self):
        now = datetime.datetime(2026, 12, 4, 9, 5)
        self.assertEqual(B.backup_name(now), "quests_backup_2026-12-04_0905.json")

    def test_asks_once_then_remembers(self):
        w = self.w
        self.s.quests[self.a]["title"] = "Saved before the copy"     # not committed yet
        p1 = w.export_backup()
        self.assertEqual(len(self.asked), 1)
        self.assertEqual(os.path.basename(p1), "quests_backup_2026-12-04_0930.json")
        with open(p1, encoding="utf-8") as f:
            data = json.load(f)
        self.assertIn("Saved before the copy", json.dumps(data))
        p2 = QTest.keyClick(w, Qt.Key.Key_S, CTRL | Qt.KeyboardModifier.ShiftModifier)
        self.assertIsNone(p2)
        self.assertEqual(len(self.asked), 1)                    # remembered
        self.assertEqual(sorted(os.listdir(self.out)),
                         ["quests_backup_2026-12-04_0930.json",
                          "quests_backup_2026-12-04_0930_2.json"])
        self.assertEqual(w.settings.get("backup_folder"), self.out)

    def test_change_folder_and_cancel(self):
        w = self.w
        w.export_backup()
        self.answer = ""                                        # cancelled the folder picker
        self.assertIsNone(w.export_backup(choose=True))
        self.assertEqual(w.settings.get("backup_folder"), self.out)
        shutil.rmtree(self.out)                                 # folder gone: asks again
        self.assertIsNone(w.export_backup())
        self.assertEqual(len(self.asked), 3)


if __name__ == "__main__":
    unittest.main()
