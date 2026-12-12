"""Calm mode (card animations off) and the frame timer stopping when nothing moves."""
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

from PySide6.QtWidgets import QApplication                    # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline.theme import QSS                               # noqa: E402
from questline.window import MainWindow                       # noqa: E402
from questline.settings import Settings                       # noqa: E402

app.setStyleSheet(QSS)


def pump(n=4):
    for _ in range(n):
        app.processEvents()


class CalmCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.w = MainWindow(self.path)
        self.w.show()
        pump()
        s = self.w.store
        s.quests.clear()
        self.a = s.add_quest(self.w.cur, "Available main quest", 0, 0)
        self.w.schedule_refresh()
        pump()

    def tearDown(self):
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)

    def node(self):
        return self.w.nodes[self.a]

    def test_timer_stops_when_nothing_moves(self):
        self.w.set_calm(True)
        self.w.tick()
        self.assertFalse(self.w.timer.isActive())       # idle map: no CPU used
        n = self.node()
        n.hover_on = True                               # what a hover event sets
        n.ctl.wake_anim()
        self.assertTrue(self.w.timer.isActive())
        self.w.tick()
        self.assertEqual(n.hover_t, 1.0)                # calm: no easing, switches at once
        self.w.tick()
        self.assertFalse(self.w.timer.isActive())

    def test_pulsing_card_keeps_timer_running_unless_calm(self):
        self.w.set_calm(False)
        self.assertTrue(self.node().pulses())
        before = self.node().pulse
        self.w.tick()
        self.w.tick()
        self.assertTrue(self.w.timer.isActive())
        self.assertGreater(self.node().pulse, before)
        self.w.set_calm(True)
        self.assertFalse(self.node().pulses())
        self.w.tick()
        self.assertFalse(self.w.timer.isActive())
        self.w.view.grab()                              # paints fine in calm mode

    def test_hover_eases_without_calm(self):
        self.w.set_calm(False)
        n = self.node()
        n.hover_on = True
        self.w.tick()
        self.assertTrue(0.0 < n.hover_t < 1.0)

    def test_setting_is_remembered(self):
        self.w.btn_calm.click()                         # the top-bar button
        self.assertTrue(self.w.calm)
        self.assertTrue(Settings(os.path.join(self.dir, "settings.json")).get("calm_mode"))
        self.w.btn_calm.click()
        self.assertFalse(self.w.calm)

    def test_rebuilding_the_map_restarts_the_timer(self):
        self.w.set_calm(True)
        self.w.tick()
        self.assertFalse(self.w.timer.isActive())
        self.w.set_calm(False)
        self.w.schedule_refresh()
        pump()
        self.assertTrue(self.w.timer.isActive())


if __name__ == "__main__":
    unittest.main()
