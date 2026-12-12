"""Templates: valid structure, readable layout, correct insertion, one-step undo."""
import os
import sys
import shutil
import datetime
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from questline.config import NODE_W, NODE_H, DEFAULT_CATEGORIES   # noqa: E402
from questline.store import Store                                   # noqa: E402
from questline.templates import TEMPLATES                           # noqa: E402

TODAY = datetime.date(2026, 11, 30)


class TemplateCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.s = Store(os.path.join(self.dir, "quests.json"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_definitions_are_valid(self):
        known_cats = {n for n, _ in DEFAULT_CATEGORIES}
        for tpl in TEMPLATES:
            seen = set()
            for t in tpl["quests"]:
                with self.subTest(template=tpl["name"], quest=t["title"]):
                    self.assertNotIn(t["key"], seen)
                    for k in t.get("deps", []) + ([t["side_of"]] if "side_of" in t else []):
                        self.assertIn(k, seen, "must refer to an earlier quest")
                    if t.get("category"):
                        self.assertIn(t["category"], known_cats)
                    self.assertLessEqual(len(t["title"]), 40, "must fit on a card in two lines")
                    self.assertTrue(t["desc"].startswith("Goal: "))
                    self.assertIn("\nDone when: ", t["desc"])
                    seen.add(t["key"])

    def test_insert_layout_and_rules(self):
        for tpl in TEMPLATES:
            with self.subTest(template=tpl["name"]):
                cid = self.s.add_template(tpl, today=TODAY)
                qs = self.s.chapter_quests(cid)
                self.assertEqual(len(qs), len(tpl["quests"]))
                self.assertEqual(self.s.chapter(cid)["name"], tpl["name"])
                # no two cards overlap (same margin the app uses for free spots)
                for i, a in enumerate(qs):
                    for b in qs[i + 1:]:
                        self.assertFalse(abs(a["x"] - b["x"]) < NODE_W + 20 and abs(a["y"] - b["y"]) < NODE_H + 20,
                                         "%s overlaps %s" % (a["title"], b["title"]))
                # exactly one starting point is available; side quests hang under a main quest
                avail = [q["title"] for q in qs if q["kind"] == "main" and self.s.status(q["id"]) == "available"]
                self.assertEqual(avail, [tpl["quests"][0]["title"]])
                for q in qs:
                    if q["kind"] == "side":
                        self.assertEqual(len(q["deps"]), 1)
                        self.assertEqual(self.s.quests[q["deps"][0]]["kind"], "main")
                        self.assertGreater(q["y"], self.s.quests[q["deps"][0]]["y"])
                # a fresh copy starts calm: nothing overdue or flagged "at risk"
                now = datetime.datetime.combine(TODAY, datetime.time(9, 0))
                for q in qs:
                    self.assertFalse(self.s.at_risk(q["id"], now), q["title"])
                    self.assertNotEqual(self.s.due_state(q["id"], now), "overdue", q["title"])
                # dates are relative to the day of insertion and never in the past
                for t in tpl["quests"]:
                    if "due_in" in t:
                        q = [x for x in qs if x["title"] == t["title"]][0]
                        self.assertEqual(q["due"], (TODAY + datetime.timedelta(days=t["due_in"])).isoformat())

    def test_engineering_example_details(self):
        tpl = [t for t in TEMPLATES if t["name"] == "Engineering design project"][0]
        cid = self.s.add_template(tpl, "Bracket redesign", today=TODAY)
        qs = {q["title"]: q for q in self.s.chapter_quests(cid)}
        self.assertEqual(self.s.chapter(cid)["name"], "Bracket redesign")
        detail = qs["Finish detail 3D design"]
        self.assertEqual(sorted(self.s.quests[d]["title"] for d in detail["deps"]),
                         ["Request material quote", "Run strength & tolerance analysis"])
        self.assertTrue(qs["Request material quote"]["waiting"])
        self.assertEqual(qs["Release for production"]["importance"], 3)
        self.assertEqual(len(qs["Create GD&T drawings"]["subtasks"]), 3)

    def test_deleted_category_is_recreated(self):
        self.s.categories = [c for c in self.s.categories if c["name"] != "GD&T drawing"]
        self.s.add_template(TEMPLATES[0], today=TODAY)
        self.assertIsNotNone(self.s.cat_color("GD&T drawing"))


class TemplateUiCase(unittest.TestCase):
    def test_insert_from_window_and_undo_in_one_step(self):
        from PySide6.QtWidgets import QApplication
        from questline.theme import QSS
        import questline.window as W
        app = QApplication.instance() or QApplication(sys.argv)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import no_block                                                   # noqa: E402
        no_block.install()                      # tests never wait for a dialog nobody answers
        app.setStyleSheet(QSS)
        d = tempfile.mkdtemp()
        try:
            w = W.MainWindow(os.path.join(d, "quests.json"))
            w.show()
            app.processEvents()
            before = len(w.store.quests)
            w.ask = lambda *a, **k: "My project"           # the name dialog
            w.add_from_template(TEMPLATES[0])
            app.processEvents()
            self.assertEqual(w.store.chapter(w.cur)["name"], "My project")
            self.assertEqual(len(w.nodes), len(TEMPLATES[0]["quests"]))
            self.assertLessEqual(w.view.transform().m11(), 1.0)
            w.undo()
            app.processEvents()
            self.assertEqual(len(w.store.quests), before)
            self.assertIsNone(next((c for c in w.store.chapters if c["name"] == "My project"), None))
            w.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
