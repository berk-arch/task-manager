"""v0.24: small animations (buttons, ticks, cards, windows, bars, zoom, status line), all off in
Calm mode. A fake clock drives them: each starts, ends in the right state, and Calm skips it."""
import os
import unittest

from base import app, pump, tmp_dir

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QMouseEvent
from PySide6.QtWidgets import QDialog, QPushButton

from questline import motion, map_items
from questline.window import MainWindow


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t

    def go(self, s):
        """Move the clock on and run one frame of every animation (and the map's)."""
        self.t += s
        motion.tick()


class MotionCase(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        old = (motion.ENABLED, motion.CALM, motion.clock, map_items.clock)
        motion.ENABLED, motion.CALM = True, False
        motion.clock = map_items.clock = self.clock
        motion.install()

        def back():
            motion.finish_all()
            motion.ENABLED, motion.CALM, motion.clock, map_items.clock = old
        self.addCleanup(back)


class HelperTest(MotionCase):
    def test_runs_from_start_to_end_then_timer_stops(self):
        seen = []
        motion.run(200, seen.append, ease=motion.linear)
        self.assertEqual(seen, [0.0])
        self.clock.go(0.1)
        self.assertAlmostEqual(seen[-1], 0.5)
        self.clock.go(0.2)
        self.assertEqual(seen[-1], 1.0)
        self.assertFalse(motion.busy())
        self.assertFalse(motion._timer.isActive())

    def test_calm_jumps_to_the_end(self):
        motion.set_calm(True)
        seen, ended = [], []
        motion.run(200, seen.append, done=lambda: ended.append(1))
        self.assertEqual((seen, ended), ([1.0], [1]))
        self.assertFalse(motion.busy())

    def test_same_key_replaces(self):
        a, b = [], []
        motion.run(200, a.append, key="k")
        motion.run(200, b.append, key="k")
        self.clock.go(1)
        self.assertEqual(a, [0.0])
        self.assertEqual(b[-1], 1.0)


class ButtonWindowTest(MotionCase):
    def test_button_hover_fades_in_and_out(self):
        b = QPushButton("Hi")
        b.resize(100, 30)
        b.show()
        app.sendEvent(b, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
        g = motion.glow_of(b, make=False)
        self.assertIsNotNone(g)
        self.clock.go(0.05)
        self.assertTrue(0 < g.hover < 1)
        self.clock.go(1)
        self.assertEqual(g.hover, 1.0)
        app.sendEvent(b, QEvent(QEvent.Type.Leave))
        self.clock.go(1)
        self.assertEqual(g.hover, 0.0)
        self.assertFalse(g.isVisible())             # at rest: the button looks as before

    def test_button_press_in(self):
        b = QPushButton("Hi")
        b.show()
        p = QPointF(5, 5)
        app.sendEvent(b, QMouseEvent(QEvent.Type.MouseButtonPress, p, p, Qt.MouseButton.LeftButton,
                                     Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        g = motion.glow_of(b, make=False)
        self.assertEqual(g.press, 1.0)
        self.clock.go(1)
        self.assertEqual(g.press, 0.0)

    def test_calm_buttons_get_nothing(self):
        motion.set_calm(True)
        b = QPushButton("Hi")
        b.show()
        app.sendEvent(b, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
        self.assertIsNone(motion.glow_of(b, make=False))

    def test_dialog_fades_in(self):
        d = QDialog()
        d.show()
        self.assertLess(d.windowOpacity(), 0.5)
        self.clock.go(1)
        self.assertEqual(d.windowOpacity(), 1.0)
        d.close()


class WindowTest(MotionCase):
    def setUp(self):
        super().setUp()
        self.w = MainWindow(os.path.join(tmp_dir(self), "quests.json"))
        self.w.resize(1300, 800)
        self.w.show()
        pump()
        s = self.w.store
        s.quests.clear()
        self.a = s.add_quest(self.w.cur, "Alpha", 0, 0)
        self.b = s.add_quest(self.w.cur, "Bravo", 300, 0, [self.a])
        s.quests[self.a]["subtasks"] = []
        self.w.schedule_refresh()
        pump()
        self.clock.go(5)
        self.addCleanup(self.w.close)

    def complete_a(self):
        self.w.store.set_done(self.a, True)
        self.w.schedule_refresh()
        pump()

    def test_done_card_flashes_and_unlocked_card_pulses(self):
        self.complete_a()
        a, b = self.w.nodes[self.a], self.w.nodes[self.b]
        self.assertEqual((a.flash_kind, b.flash_kind), ("done", "open"))
        self.assertEqual(a.flash, 1.0)
        self.clock.t += 1
        a.animate()
        self.assertEqual(a.flash, 0.0)

    def test_calm_cards_do_not_flash(self):
        self.w.set_calm(True)
        self.complete_a()
        self.assertEqual(self.w.nodes[self.a].flash, 0.0)

    def test_progress_bar_glides(self):
        self.assertEqual(self.w.overall_bar.value(), 0)
        self.complete_a()
        self.assertEqual(self.w.overall_bar.value(), 0)     # starts where it was
        self.clock.go(0.1)
        self.assertTrue(0 < self.w.overall_bar.value() < 50)
        self.clock.go(1)
        self.assertEqual(self.w.overall_bar.value(), 50)

    def test_zoom_to_fit_glides(self):
        v = self.w.view
        v.resetTransform()
        v.scale(0.5, 0.5)
        self.w.zoom_to_fit()
        self.clock.go(0.05)
        mid = v.transform().m11()
        self.clock.go(1)
        end = v.transform().m11()
        self.assertTrue(0.5 < mid < end, (mid, end))

    def test_calm_zoom_jumps(self):
        self.w.set_calm(True)
        v = self.w.view
        v.resetTransform()
        v.scale(0.5, 0.5)
        self.w.zoom_to_fit()
        self.assertNotEqual(v.transform().m11(), 0.5)
        self.assertFalse(motion.busy())

    def test_tick_pops_in(self):
        self.w.selected = self.a
        self.w.store.quests[self.a]["subtasks"].append({"text": "Step", "done": False})
        self.w.refresh_panel()
        self.w.on_task_toggled(0, True)
        pump()
        self.assertIn(0, self.w.sub_list.pops)
        self.w.sub_list.grab()                      # paints the box and line mid-way
        self.clock.go(1)
        self.assertEqual(self.w.sub_list.pops, {})

    def test_panel_fades_in_and_status_line_slides(self):
        self.w.selected = self.b
        self.w.refresh_panel()
        page = self.w.stack.currentWidget()
        self.assertIsNotNone(page.graphicsEffect())
        sb = self.w.statusBar()
        sb.showMessage("Hello")
        self.assertEqual(sb.slide, 0.0)
        sb.grab()                                   # paints the message mid-slide
        self.clock.go(1)
        self.assertIsNone(page.graphicsEffect())    # at rest: no effect left behind
        self.assertEqual(sb.slide, 1.0)


if __name__ == "__main__":
    unittest.main()
