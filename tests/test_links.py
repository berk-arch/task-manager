"""Phase 9: "waits for" links across chapters, the quest picker, the panel's Waits for / Blocks
list, the link badge on cards, and the regrouped right-click menus."""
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

from PySide6.QtCore import Qt, QPointF, QEvent                   # noqa: E402
from PySide6.QtGui import QMouseEvent                            # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QMenu, QPushButton   # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import window as W                                # noqa: E402
from questline import links_ui                                   # noqa: E402
from questline.links_ui import picker_choices, QuestPicker, WAITS, BLOCKS   # noqa: E402
from questline.store import Store                                # noqa: E402
from questline.theme import QSS                                  # noqa: E402

app.setStyleSheet(QSS)
LEFT, NONE = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier


def pump(n=4):
    for _ in range(n):
        app.processEvents()


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        s = self.s = Store(self.path)
        s.quests.clear()
        self.ch1 = s.add_chapter("Design")
        self.ch2 = s.add_chapter("Build")
        self.ch3 = s.add_chapter("Release")
        self.spec = s.add_quest(self.ch1, "Write spec", 0, 0)
        self.proto = s.add_quest(self.ch2, "Prototype", 0, 0)
        self.ship = s.add_quest(self.ch3, "Ship it", 0, 0)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class TestStoreLinks(StoreCase):
    def test_lock_and_unlock_across_chapters(self):
        s = self.s
        self.assertEqual(s.link_many([self.proto], [self.spec]), 1)
        self.assertEqual(s.status(self.proto), "locked")
        s.set_done(self.spec, True)
        self.assertEqual(s.status(self.proto), "available")

    def test_no_loops_across_chapters(self):
        s = self.s
        s.link_many([self.proto], [self.spec])
        s.link_many([self.ship], [self.proto])
        self.assertFalse(s.can_wait(self.spec, self.ship))     # spec <- proto <- ship
        self.assertFalse(s.can_wait(self.spec, self.spec))
        self.assertFalse(s.can_wait(self.proto, self.spec))    # already linked
        self.assertEqual(s.link_many([self.spec], [self.ship, self.proto]), 0)

    def test_side_quests_never_wait(self):
        s = self.s
        side = s.add_side(self.spec, "Optional")
        self.assertFalse(s.can_wait(side, self.proto))
        self.assertFalse(s.can_wait(self.proto, side))
        self.assertEqual(s.waits_for(side), [])
        self.assertEqual(s.blocks(self.spec), [])              # the side quest is not "blocked"

    def test_waits_blocks_and_outside(self):
        s = self.s
        local = s.add_quest(self.ch2, "Local", 300, 0, [self.proto])
        s.link_many([self.proto], [self.spec])
        self.assertEqual(s.waits_for(self.proto), [self.spec])
        self.assertEqual(s.blocks(self.proto), [local])
        self.assertEqual(s.outside_links(self.proto), ([self.spec], []))
        self.assertEqual(s.outside_links(self.spec), ([], [self.proto]))
        self.assertEqual(s.chapter_name(self.spec), "Design")

    def test_move_keeps_links(self):
        s = self.s
        a = s.add_quest(self.ch1, "A", 300, 0, [self.spec])
        s.link_many([self.proto], [a])
        s.move_to_chapter(a, self.ch3)
        self.assertEqual(s.quests[a]["deps"], [self.spec])
        self.assertEqual(s.quests[self.proto]["deps"], [a])
        s.move_many([a], self.ch2)
        self.assertEqual(s.quests[a]["deps"], [self.spec])
        self.assertEqual(s.quests[self.proto]["deps"], [a])

    def test_side_quest_left_behind_becomes_main(self):
        s = self.s
        side = s.add_side(self.spec, "Optional")
        s.move_many([side], self.ch2)
        self.assertEqual((s.quests[side]["kind"], s.quests[side]["deps"]), ("main", []))

    def test_delete_reconnects_across_chapters(self):
        s = self.s
        s.link_many([self.proto], [self.spec])
        s.link_many([self.ship], [self.proto])
        s.delete_quest(self.proto)
        self.assertEqual(s.quests[self.ship]["deps"], [self.spec])

    def test_links_survive_save_and_load(self):
        s = self.s
        s.link_many([self.ship], [self.spec, self.proto])
        s.save()
        s2 = Store(self.path)
        self.assertEqual(s2.quests[self.ship]["deps"], [self.spec, self.proto])
        self.assertEqual(s2.status(self.ship), "locked")

    def test_picker_choices(self):
        s = self.s
        s.add_side(self.proto, "Side")
        s.link_many([self.ship], [self.proto])
        rows = picker_choices(s, [self.spec], WAITS, cur=self.ch1)
        self.assertEqual([c["name"] for c, _ in rows], ["Build", "Release"])   # own chapter: nothing else
        flat = {q: (ok, why) for _c, r in rows for q, ok, why in r}
        self.assertEqual(set(flat), {self.proto, self.ship})                    # no side quests
        self.assertTrue(flat[self.proto][0])
        rows = picker_choices(s, [self.ship], WAITS, cur=self.ch3)
        flat = {q: (ok, why) for _c, r in rows for q, ok, why in r}
        self.assertEqual(flat[self.proto], (False, "Already linked"))
        rows = picker_choices(s, [self.proto], BLOCKS, cur=self.ch2)
        flat = {q: (ok, why) for _c, r in rows for q, ok, why in r}
        self.assertFalse(flat[self.ship][0])                                     # already waits
        rows = picker_choices(s, [self.spec], WAITS, cur=self.ch3)
        self.assertEqual(rows[0][0]["id"], self.ch3)                             # current first


class TestPickerDialog(StoreCase):
    def test_search_disabled_and_choice(self):
        s = self.s
        s.link_many([self.proto], [self.spec])
        d = QuestPicker(None, s, [self.spec], WAITS, cur=self.ch1)
        items = {}
        for i in range(d.tree.topLevelItemCount()):
            it = d.tree.topLevelItem(i)
            qid = it.data(0, Qt.ItemDataRole.UserRole)
            if qid:
                items[qid] = it
        self.assertFalse(items[self.proto].flags() & Qt.ItemFlag.ItemIsEnabled)  # would loop
        self.assertTrue(items[self.ship].flags() & Qt.ItemFlag.ItemIsEnabled)
        self.assertFalse(d.ok_btn.isEnabled())
        items[self.ship].setSelected(True)
        self.assertEqual(d.chosen(), [self.ship])
        self.assertTrue(d.ok_btn.isEnabled())
        d.search.setText("proto")
        self.assertTrue(items[self.ship].isHidden())
        self.assertFalse(items[self.proto].isHidden())
        d.search.setText("")
        self.assertFalse(items[self.ship].isHidden())
        d.close()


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
        self._pick = links_ui.pick_links
        self.picked = []
        links_ui.pick_links = lambda parent, store, ids, mode=WAITS, cur=None: list(self.picked)
        s = self.w.store
        s.quests.clear()
        self.ch = self.w.cur
        self.ch2 = s.add_chapter("Build")
        self.a = s.add_quest(self.ch, "Alpha", 0, 0)
        self.b = s.add_quest(self.ch, "Bravo", 300, 0)
        self.x = s.add_quest(self.ch2, "X-ray", 0, 0)
        self.y = s.add_quest(self.ch2, "Yankee", 300, 0)
        self.w.selected = None
        self.w.schedule_refresh()
        pump()
        self.w.view.resetTransform()
        self.w.view.centerOn(150, 40)
        pump()

    def tearDown(self):
        links_ui.pick_links = self._pick
        W.QMessageBox.question = self._question
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def select(self, qid):
        self.w.open_quest(qid)
        pump()

    def panel_buttons(self, name):
        return [b for b in self.w.links_box.findChildren(QPushButton)
                if b.objectName() == name and b.isVisible()]


class TestWindowLinks(WindowCase):
    def test_pick_adds_link_panel_and_undo(self):
        st = self.w.store
        self.select(self.a)
        self.picked = [self.x]
        self.assertEqual(self.w.pick_links(), 1)
        pump()
        self.assertEqual(st.quests[self.a]["deps"], [self.x])
        self.assertEqual(st.status(self.a), "locked")
        rows = self.panel_buttons("linkJump")
        self.assertEqual(len(rows), 1)
        self.assertIn("X-ray", rows[0].toolTip())
        self.assertIn("Build", rows[0].text())                  # other chapter is named
        self.assertEqual(self.w.nodes[self.a].link_count(), 1)
        self.w.undo()
        pump()
        self.assertEqual(self.w.store.quests[self.a]["deps"], [])

    def test_l_key_and_blocks_direction(self):
        self.select(self.a)
        self.picked = [self.x, self.y]
        self.w.view.setFocus()
        QTest.keyClick(self.w.view, Qt.Key.Key_L)
        pump()
        self.assertEqual(self.w.store.quests[self.a]["deps"], [self.x, self.y])
        self.picked = [self.b]
        self.w.pick_links([self.x], BLOCKS)
        pump()
        self.assertEqual(self.w.store.quests[self.b]["deps"], [self.x])

    def test_panel_jump_and_remove(self):
        st = self.w.store
        st.link_many([self.a], [self.x])
        self.select(self.a)
        self.panel_buttons("linkJump")[0].click()
        pump()
        self.assertEqual((self.w.cur, self.w.selected), (self.ch2, self.x))
        hb = [w for w in self.w.links_box.findChildren(W.QLabel) if w.text() == "BLOCKS"]
        self.assertTrue(hb and hb[0].isVisible())               # X shows what waits for it
        self.panel_buttons("linkX")[0].click()                  # X stops blocking Alpha
        pump()
        self.assertEqual(self.w.store.quests[self.a]["deps"], [])

    def test_badge_click_jumps(self):
        self.w.store.link_many([self.a], [self.x])
        self.w.schedule_refresh()
        pump()
        node = self.w.nodes[self.a]
        b = node.badge_rect()
        self.assertIsNotNone(b)
        self.assertIn("Waits for (other chapter)", node.toolTip())
        vp = self.w.view.viewport()
        pos = self.w.view.mapFromScene(node.mapToScene(b.center()))
        for typ, btns in ((QEvent.Type.MouseButtonPress, LEFT), (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
            ev = QMouseEvent(typ, QPointF(pos), QPointF(vp.mapToGlobal(pos)), LEFT, btns, NONE)
            QApplication.sendEvent(vp, ev)
        pump(8)
        self.assertEqual((self.w.cur, self.w.selected), (self.ch2, self.x))
        self.assertIn("Blocks (other chapter)", self.w.nodes[self.x].toolTip())

    def test_chain_left_to_right(self):
        st = self.w.store
        c = st.add_quest(self.ch, "Charlie", 600, 0)
        self.w.schedule_refresh()
        pump()
        self.assertEqual(self.w.chain_selected([c, self.b, self.a]), 2)
        self.assertEqual(st.quests[self.b]["deps"], [self.a])
        self.assertEqual(st.quests[c]["deps"], [self.b])

    def test_side_quest_gets_no_links(self):
        side = self.w.store.add_side(self.a, "Side")
        self.w.schedule_refresh()
        pump()
        self.select(side)
        self.assertFalse(self.w.links_box.isVisible())
        self.assertTrue(self.w.req_label.isVisible())
        self.assertEqual(self.w.pick_links([side]), 0)


def menu_texts(menu):
    return [a.text() for a in menu.actions() if not a.isSeparator()]


class TestMenus(WindowCase):
    def build(self, fn, *args):
        menu = QMenu(self.w)
        acts = {}

        def add(text, f, parent=menu):
            a = parent.addAction(text)
            acts[a] = f
            return a
        fn(menu, add, *args)
        return menu, acts

    def sub(self, menu, start):
        for m in menu.findChildren(QMenu):
            if m.parent() is menu and m.title().startswith(start):
                return m
        self.fail("no submenu %r in %r" % (start, menu_texts(menu)))

    def test_single_menu_is_grouped(self):
        menu, _ = self.build(self.w.quest_menu, self.a)
        top = menu_texts(menu)
        self.assertLessEqual(len(top), 15)
        self.assertEqual(top[0], "Mark complete\tSpace")
        order = ["Deadline", "Remind me", "Importance", "Category", "Mark as", "Add quest",
                 "Links", "Move to chapter", "Copy", "Cut", "Duplicate", "Delete quest"]
        idx = [next(i for i, t in enumerate(top) if t.startswith(o)) for o in order]
        self.assertEqual(idx, sorted(idx))
        links = menu_texts(self.sub(menu, "Links"))
        self.assertIn("Waits for...\tL", links)
        self.assertIn("Make others wait for this...", links)
        marks = menu_texts(self.sub(menu, "Mark as"))
        self.assertIn("Jira task\tJ", marks)

    def test_links_menu_go_to_and_remove(self):
        self.w.store.link_many([self.a], [self.x])
        self.w.store.link_many([self.b], [self.a])
        menu, acts = self.build(self.w.quest_menu, self.a)
        links = self.sub(menu, "Links (2)")
        go, rm = self.sub(links, "Go to"), self.sub(links, "Remove link")
        texts = menu_texts(go)
        self.assertEqual(texts[0], "Waits for:")
        self.assertTrue(any("X-ray" in t and "Build" in t for t in texts))
        self.assertIn("Blocks:", texts)
        target = [a for a in rm.actions() if "X-ray" in a.text()][0]
        acts[target]()
        pump()
        self.assertEqual(self.w.store.quests[self.a]["deps"], [])

    def test_locked_quest_menu_says_why(self):
        self.w.store.link_many([self.a], [self.x])
        menu, _ = self.build(self.w.quest_menu, self.a)
        first = menu.actions()[0]
        self.assertFalse(first.isEnabled())
        self.assertIn("Locked", first.text())

    def test_bulk_menu_is_grouped(self):
        self.w.sel_set = [self.a, self.b]
        self.w.selected = None
        for n in self.w.nodes.values():
            n.setSelected(n.qid in (self.a, self.b))
        pump()
        menu, acts = self.build(self.w.bulk_menu)
        top = menu_texts(menu)
        self.assertLessEqual(len(top), 16)
        arrange = menu_texts(self.sub(menu, "Arrange"))
        self.assertEqual(arrange, ["Align in a row", "Align in a column"])
        links = self.sub(menu, "Links")
        chain = [a for a in links.actions() if a.text() == "Chain them left to right"][0]
        acts[chain]()
        pump()
        self.assertEqual(self.w.store.quests[self.b]["deps"], [self.a])


if __name__ == "__main__":
    unittest.main()
