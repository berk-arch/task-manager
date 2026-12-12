"""Phase 17: the tall layout for a vertical monitor (top and bottom instead of left and right),
with an automatic switch by the window's shape."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from PySide6.QtCore import Qt, QPoint                             # noqa: E402
from PySide6.QtWidgets import QApplication, QBoxLayout, QMenu      # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline.settings import Settings                          # noqa: E402
from questline.window_layout import PANEL_W                       # noqa: E402

from test_phase12 import WindowCase, pump                         # noqa: E402

D = QBoxLayout.Direction


def portrait_screen():
    g = app.primaryScreen().availableGeometry()
    return g.height() > g.width()


class LayoutCase(WindowCase):
    def set_mode(self, mode):
        self.w.set_layout_mode(mode)
        pump()


class TestTall(LayoutCase):
    def test_top_and_bottom(self):
        w = self.w
        self.assertEqual(w.layout_kind, "side")
        self.set_mode("tall")
        self.assertEqual(w.layout_kind, "tall")
        self.assertEqual(w.body.direction(), D.TopToBottom)
        self.assertEqual(w.split.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(w.top_row2.indexOf(w.btn_bell) >= 0, True)     # buttons on row 2
        self.assertEqual(w.top_row1.indexOf(w.btn_bell), -1)
        self.assertTrue(w.chap_list.horizontal)
        self.assertEqual(w.detail_box.direction(), D.LeftToRight)       # three columns
        self.assertEqual(w.multi_box.direction(), D.LeftToRight)
        self.assertLess(w.minimumSizeHint().width(), 900)                # fits 1080 wide
        self.assertEqual(w.settings.get("layout"), "tall")

    def test_back_to_side_by_side(self):
        w = self.w
        self.set_mode("tall")
        self.set_mode("side")
        self.assertEqual(w.body.direction(), D.LeftToRight)
        self.assertEqual(w.split.orientation(), Qt.Orientation.Horizontal)
        self.assertEqual(w.top_row1.indexOf(w.btn_bell) >= 0, True)
        self.assertEqual(w.top_row2.count(), 0)
        self.assertFalse(w.chap_list.horizontal)
        self.assertEqual(w.detail_box.direction(), D.TopToBottom)
        self.assertEqual(w.panel.width(), PANEL_W)
        self.assertEqual(w.side.width(), 230)

    def test_panel_height_is_remembered(self):
        w = self.w
        self.set_mode("tall")
        w.resize(900, 1400)
        pump()
        total = sum(w.split.sizes())
        w.split.setSizes([total - 420, 420])
        w.on_split_moved(0, 1)
        self.assertEqual(w.settings.get("panel_height"), w.split.sizes()[1])
        w.fit_panel()
        self.assertEqual(w.split.sizes()[1], w.settings.get("panel_height"))

    def test_quest_panel_still_works(self):
        w, s = self.w, self.s
        self.set_mode("tall")
        w.open_quest(self.a)
        pump()
        self.assertEqual(w.stack.currentIndex(), 1)
        w.sub_add.setText("Check the drawing")
        w.add_subtask()
        pump()
        self.assertEqual(s.quests[self.a]["subtasks"][-1]["text"], "Check the drawing")
        w.select_all()
        pump()
        self.assertEqual(w.stack.currentIndex(), 2)

    def test_fold_chapter_row(self):
        w = self.w
        self.set_mode("tall")
        w.set_chapters_folded(True)
        pump()
        self.assertFalse(w.side.isVisible())
        self.assertTrue(w.side_strip.isVisible())
        self.assertIn("Chapters", w.btn_unfold.text())
        self.assertEqual(w.side_strip.height(), 30)
        w.set_chapters_folded(False)

    def test_chapter_drag_goes_sideways(self):
        w = self.w
        self.set_mode("tall")
        lst = w.chap_list
        r0 = lst.visualItemRect(lst.item(0))
        self.assertGreater(lst.visualItemRect(lst.item(1)).left(), r0.left())   # side by side
        self.assertEqual(lst.drop_index(QPoint(r0.left() + 2, r0.center().y())),
                         lst.drop_limits()[0])

    def test_layout_menu(self):
        w = self.w
        menu = QMenu()
        acts = []
        w.layout_menu(menu, lambda text, fn, parent: acts.append((text, fn)) or parent.addAction(text))
        self.assertEqual([t for t, _f in acts][1:], ["Side by side", "Top and bottom (vertical monitor)"])
        acts[2][1]()
        pump()
        self.assertEqual(w.layout_kind, "tall")


@unittest.skipIf(portrait_screen(), "the test screen itself is portrait")
class TestAuto(LayoutCase):
    def test_switches_by_shape(self):
        w = self.w
        self.set_mode("auto")
        w.resize(900, 1400)
        pump()
        self.assertEqual(w.layout_kind, "tall")
        w.resize(1400, 900)
        pump()
        self.assertEqual(w.layout_kind, "side")
        w.resize(1000, 1020)                     # nearly square: stays as it is
        pump()
        self.assertEqual(w.layout_kind, "side")

    def test_fixed_mode_ignores_shape(self):
        w = self.w
        self.set_mode("side")
        w.resize(1300, 1600)
        pump()
        self.assertEqual(w.layout_kind, "side")


class TestSettings(unittest.TestCase):
    def test_bad_values(self):
        import json
        import shutil
        import tempfile
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "settings.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"layout": "diagonal", "panel_height": 5}, f)
            st = Settings(p)
            self.assertEqual((st.get("layout"), st.get("panel_height")), ("auto", 360))
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
