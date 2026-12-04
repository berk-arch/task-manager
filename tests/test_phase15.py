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

from PySide6.QtWidgets import QApplication                      # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from test_phase12 import WindowCase, pump                        # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
