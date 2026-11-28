"""Phase 6: deadline colours on the whole card, importance glow, the Jira flag and link.

UI parts run offscreen with real mouse / key events. No real browser is started:
MainWindow.open_url is replaced by a recorder."""
import json
import os
import shutil
import sys
import tempfile
import unittest
import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtCore import Qt, QPoint                         # noqa: E402
from PySide6.QtGui import QFontMetricsF                       # noqa: E402
from PySide6.QtTest import QTest                              # noqa: E402
from PySide6.QtWidgets import QApplication, QInputDialog      # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from questline.config import SCHEMA_VERSION, JIRA_SUFFIX      # noqa: E402
from questline.store import Store, migrate, valid_url         # noqa: E402
from questline.theme import QSS, DUE_TINT, STATUS_STYLE, WAIT_FILL, GLOW   # noqa: E402
from questline.map_items import (card_fill, title_glow, fit_card_title,   # noqa: E402
                                 TITLE_BOX)
from questline.textfit import suffix_x                        # noqa: E402

app.setStyleSheet(QSS)
CTRL, LEFT = Qt.KeyboardModifier.ControlModifier, Qt.MouseButton.LeftButton
URL = "https://jira.example.local/browse/ENG-142"


def pump(n=4):
    for _ in range(n):
        app.processEvents()


class TestStoreJira(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_valid_url(self):
        for good in (URL, "http://jira:8080/browse/A-1", "HTTPS://x.y"):
            self.assertTrue(valid_url(good), good)
        for bad in ("", "jira.example/ENG-1", "ftp://x/y", "https://", "file:///c:/x",
                    "javascript:alert(1)", "https://a b/c"):
            self.assertFalse(valid_url(bad), bad)

    def test_flag_and_link(self):
        s = Store(self.path)
        q = s.add_to_inbox("Fix hinge")
        self.assertFalse(s.quests[q]["jira"])
        s.set_jira_url(q, "  " + URL + " ")
        self.assertEqual(s.quests[q]["jira_url"], URL)
        self.assertTrue(s.quests[q]["jira"])            # a link makes it a Jira task
        with self.assertRaises(ValueError):
            s.set_jira_url(q, "not a link")
        self.assertEqual(s.quests[q]["jira_url"], URL)  # unchanged
        s.set_jira(q, False)
        self.assertEqual(s.quests[q]["title"], "Fix hinge")     # the tag is never in the title
        s.save()
        s2 = Store(self.path)
        self.assertEqual((s2.quests[q]["jira"], s2.quests[q]["jira_url"]), (False, URL))

    def test_migration_from_v4(self):
        old = {"version": 4, "categories": [], "chapters": [{"id": "c1", "name": "A"}],
               "quests": [{"id": "a", "chapter": "c1", "title": "Old"},
                          {"id": "b", "chapter": "c1", "title": "Odd", "jira": 1,
                           "jira_url": "www.no-scheme.com"}]}
        new = migrate(old)
        self.assertEqual(new["version"], SCHEMA_VERSION)
        qs = {q["id"]: q for q in new["quests"]}
        self.assertEqual((qs["a"]["jira"], qs["a"]["jira_url"]), (False, ""))
        self.assertEqual((qs["b"]["jira"], qs["b"]["jira_url"]), (True, ""))   # bad link dropped
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        Store(self.path)
        self.assertTrue(os.path.exists(self.path + ".v4.bak"))     # original kept


class TestCardLook(unittest.TestCase):
    def test_fill_per_deadline_state(self):
        for state, tint in DUE_TINT.items():
            self.assertEqual(card_fill("available", False, state), tint)
            self.assertEqual(card_fill("available", True, state), tint)     # waiting: tint wins
            self.assertEqual(card_fill("done", False, state), STATUS_STYLE["done"][0])
            locked = card_fill("locked", False, state)
            self.assertNotIn(locked, (tint, STATUS_STYLE["locked"][0]))     # dimmed tint
        for state in ("later", "none"):
            self.assertEqual(card_fill("available", False, state), STATUS_STYLE["available"][0])
            self.assertEqual(card_fill("available", True, state), WAIT_FILL)
        self.assertEqual(len(set(DUE_TINT.values())), 3)

    def test_glow_per_importance(self):
        self.assertIsNone(title_glow(0, "available"))
        self.assertIsNone(title_glow(1, "available"))
        self.assertEqual(title_glow(2, "available"), (GLOW[2], 0.6))
        self.assertEqual(title_glow(3, "available"), (GLOW[3], 1.0))
        self.assertEqual(title_glow(3, "locked"), (GLOW[3], 0.5))
        self.assertIsNone(title_glow(3, "done"))

    def check_suffix_fits(self, title):
        f, lines, lh, ok = fit_card_title(title, jira=True)
        fm = QFontMetricsF(f)
        self.assertLessEqual(len(lines) * lh, TITLE_BOX.height() + 0.5, title)
        end = suffix_x(fm, lines[-1]) + fm.horizontalAdvance(JIRA_SUFFIX)
        self.assertLessEqual(end, TITLE_BOX.width() + 0.5, title)
        return lines, ok

    def test_jira_tag_always_fits(self):
        for t in ("Fix hinge", "Prepare FMEA for hinge bracket assembly rev C",
                  "Send drawing package BRK-2024-00017-REV-B to QA",
                  "Coordinate test plan with lab, quality and production team",
                  "Prepare the complete documentation package for the customer audit including "
                  "all test reports, drawings and certificates"):
            with self.subTest(title=t):
                lines, ok = self.check_suffix_fits(t)
                self.assertNotIn(JIRA_SUFFIX, " ".join(lines))      # drawn separately

    def test_short_title_keeps_tag_on_same_line(self):
        lines, ok = self.check_suffix_fits("Fix hinge")
        self.assertEqual((lines, ok), (["Fix hinge"], True))


class WindowCase(unittest.TestCase):
    def setUp(self):
        from questline.window import MainWindow
        self.dir = tempfile.mkdtemp()
        self.w = MainWindow(os.path.join(self.dir, "quests.json"))
        self.w.resize(1300, 760)
        self.w.show()
        self.opened = []
        self.w.open_url = lambda qurl: self.opened.append(qurl.toString()) or True
        self.asked = []                 # an unexpected question must never hang the tests
        self._real_get_text = QInputDialog.getText
        QInputDialog.getText = staticmethod(lambda *a, **k: self.asked.append(a) or ("", False))
        s = self.w.store
        s.quests.clear()
        self.q = s.add_quest(self.w.cur, "Update BOM after supplier change", 0, 0)
        self.other = s.add_quest(self.w.cur, "Plain quest", 220, 0)
        self.w.selected = self.q
        self.w.schedule_refresh()
        pump()

    def tearDown(self):
        QInputDialog.getText = self._real_get_text
        self.w.close()
        if self.w.mini.isVisible():
            self.w.mini.close_for_quit()
        shutil.rmtree(self.dir, ignore_errors=True)

    def node(self, qid=None):
        return self.w.nodes[qid or self.q]

    def ctrl_click_card_tag(self, qid=None):
        n = self.node(qid)
        self.w.view.centerOn(n)
        pump()
        pos = self.w.view.mapFromScene(n.mapToScene(n.jira_rect.center()))
        QTest.mouseClick(self.w.view.viewport(), LEFT, CTRL, pos)
        pump()


class TestJiraWindow(WindowCase):
    def test_j_key_toggles_and_undo(self):
        self.w.view.setFocus()
        QTest.keyClick(self.w.view, Qt.Key.Key_J)
        pump()
        self.assertTrue(self.w.store.quests[self.q]["jira"])
        self.assertTrue(self.node().jira)
        self.assertEqual(self.w.title_edit.text(), "Update BOM after supplier change")  # plain name
        self.assertTrue(self.w.jira_check.isChecked())
        self.w.undo()
        pump()
        self.assertFalse(self.w.store.quests[self.q]["jira"])

    def test_panel_link_field(self):
        QTest.mouseClick(self.w.jira_check, LEFT)
        pump()
        self.assertTrue(self.w.store.quests[self.q]["jira"])
        e = self.w.jira_edit
        self.assertTrue(e.isEnabled())
        e.setFocus()
        QTest.keyClicks(e, "jira/ENG-1")
        QTest.keyClick(e, Qt.Key.Key_Return)
        pump()
        self.assertEqual(self.w.store.quests[self.q]["jira_url"], "")          # rejected
        self.assertIn("border", e.styleSheet())                                # shown in red
        e.selectAll()
        QTest.keyClicks(e, URL)
        QTest.keyClick(e, Qt.Key.Key_Return)
        pump()
        self.assertEqual(self.w.store.quests[self.q]["jira_url"], URL)
        self.assertEqual(e.styleSheet(), "")
        QTest.mouseClick(self.w.jira_open, LEFT)
        pump()
        self.assertEqual(self.opened, [URL])

    def test_link_set_elsewhere_survives_the_panel(self):
        # Bug found while testing: the panel's (old, empty) link box overwrote a link
        # set from the right-click menu / mini window when the panel was flushed.
        self.w.store.set_jira_url(self.q, URL)
        self.w.flush_panel_edits()              # before the panel has been refreshed
        self.assertEqual(self.w.store.quests[self.q]["jira_url"], URL)
        self.w.toggle_mini()
        pump()
        self.assertEqual(self.w.store.quests[self.q]["jira_url"], URL)
        self.w.schedule_refresh()
        pump()
        self.assertEqual(self.w.jira_edit.text(), URL)

    def test_context_menu_toggle(self):
        self.w.set_jira(self.q, True)
        pump()
        self.assertTrue(self.node().jira)
        self.assertIsNotNone(self.node().jira_rect)
        self.w.set_jira(self.q, False)
        pump()
        self.assertIsNone(self.node().jira_rect)
        self.assertEqual(self.w.store.quests[self.q]["title"], "Update BOM after supplier change")

    def test_ctrl_click_on_card_tag_opens_link(self):
        self.w.store.set_jira_url(self.q, URL)
        self.w.schedule_refresh()
        pump()
        n = self.node()
        self.ctrl_click_card_tag()
        self.assertEqual(self.opened, [URL])
        # a plain click on the tag only selects, a Ctrl+click elsewhere opens nothing
        pos = self.w.view.mapFromScene(n.mapToScene(n.jira_rect.center()))
        QTest.mouseClick(self.w.view.viewport(), LEFT, Qt.KeyboardModifier.NoModifier, pos)
        pump()
        pos = self.w.view.mapFromScene(n.mapToScene(TITLE_BOX.left() + 4, 55))
        QTest.mouseClick(self.w.view.viewport(), LEFT, CTRL, pos)
        pump()
        self.assertEqual(self.opened, [URL])

    def test_ctrl_click_without_link_asks_for_one(self):
        self.w.store.set_jira(self.q, True)
        self.w.schedule_refresh()
        pump()
        QInputDialog.getText = staticmethod(lambda *a, **k: (URL, True))
        self.ctrl_click_card_tag()
        pump()
        self.assertEqual(self.w.store.quests[self.q]["jira_url"], URL)
        self.assertEqual(self.opened, [URL])

    def test_filter_and_card_colour_follow_deadline(self):
        s = self.w.store
        s.set_jira(self.q, True)
        s.set_due(self.q, (datetime.date.today() - datetime.timedelta(days=1)).isoformat())
        self.w.schedule_refresh()
        pump()
        self.w.filter_cat = "__jira__"
        self.w.apply_filter()
        self.assertEqual(self.node().opacity(), 1.0)
        self.assertLess(self.node(self.other).opacity(), 1.0)
        n = self.node()
        self.assertEqual(card_fill(n.status, n.waiting, n.due_state), DUE_TINT["overdue"])
        self.w.view.grab()                  # paints every card with glow / tag without errors
        s.set_importance(self.q, 3)
        self.w.schedule_refresh()
        pump()
        before = self.node().glow_phase
        self.w.tick()
        self.w.tick()                       # slow pulses advance every other tick
        self.assertGreater(self.node().glow_phase, before)      # Critical glow pulses
        self.w.view.grab()

    def test_glow_is_drawn_once_per_zoom(self):
        # The glow used to be re-stroked on every frame (most of the frame time, worse when
        # zoomed in). It is now an image made once per zoom level and reused.
        self.w.store.set_importance(self.q, 3)
        self.w.schedule_refresh()
        pump()
        n = self.node()
        self.w.view.resetTransform()
        self.w.view.centerOn(n)
        self.w.view.grab()
        img, key = n._glow_img, n._glow_key
        for _ in range(4):
            self.w.tick()
            self.w.view.grab()
        self.assertIs(n._glow_img, img)                         # reused while pulsing
        self.w.view.scale(2.0, 2.0)
        self.w.view.centerOn(n)
        self.w.view.grab()
        self.assertNotEqual(n._glow_key, key)                   # sharp again after zooming
        self.assertGreater(n._glow_img.width(), img.width())


class TestJiraMini(WindowCase):
    def test_mini_row_tag_and_ctrl_click(self):
        from questline.mini import MiniRow
        s = self.w.store
        s.set_jira_url(self.q, URL)
        s.set_due(self.q, datetime.date.today().isoformat())
        self.w.schedule_refresh()
        self.w.toggle_mini()
        pump()
        self.w.mini.resize(320, 420)
        pump()
        rows = {r.qid: r for r in self.w.mini.rows if isinstance(r, MiniRow)}
        lab = rows[self.q].title
        self.assertEqual(lab.full, "Update BOM after supplier change")
        self.assertEqual(lab.suffix, JIRA_SUFFIX)
        self.assertEqual(rows[self.other].title.suffix, "")
        self.assertIn(DUE_TINT["today"], rows[self.q].styleSheet())
        area = lab.suffix_area()
        self.assertLessEqual(area.right(), lab.width() + 4)
        QTest.mouseClick(lab, LEFT, Qt.KeyboardModifier.NoModifier, area.center().toPoint())
        pump()
        self.assertEqual(self.opened, [])                       # needs Ctrl
        QTest.mouseClick(lab, LEFT, CTRL, area.center().toPoint())
        pump()
        self.assertEqual(self.opened, [URL])


if __name__ == "__main__":
    unittest.main()
