"""v0.24.1: Hide waiting on the mini window's Focus tab; Show: Both / Not waiting / Waiting in the
Morning window."""
import unittest

from base import pump

from questline.settings import Settings
from questline.focus_ui import QID
from test_phase11 import WindowCase, TODAY


class HideWaitingFocus(WindowCase):
    def setUp(self):
        super().setUp()
        s = self.s
        s.quests[self.b]["waiting"] = True
        s.roll_day(TODAY)
        s.set_focus([self.a, self.b])
        self.w.commit()
        self.w.toggle_mini()
        self.m = self.w.mini
        self.m.set_tab("focus")
        pump()

    def shown(self):
        return [r.qid for r in self.m.rows if hasattr(r, "qid")]

    def test_focus_tab_hides_waiting(self):
        self.assertEqual(self.shown(), [self.a, self.b])
        self.assertTrue(self.m.hide_wait.isVisibleTo(self.m))
        self.assertFalse(self.m.hide_sent.isVisibleTo(self.m))     # only on the All tab
        self.m.hide_wait.setChecked(True)
        pump()
        self.assertEqual(self.shown(), [self.a])
        self.assertIn("1 hidden", self.m.count.text())

    def test_done_waiting_quest_still_shows(self):
        self.s.set_done(self.b, True)
        self.w.commit()
        self.m.hide_wait.setChecked(True)
        pump()
        self.assertIn(self.b, self.shown())


class ShowWaitingMorning(WindowCase):
    def setUp(self):
        super().setUp()
        self.s.quests[self.b]["waiting"] = True
        self.w.commit()

    def listed(self, dlg):
        return [it.data(0, QID) for it in dlg.quest_items()]

    def test_filter_and_remembered(self):
        dlg = self.morning()
        self.assertEqual(set(self.listed(dlg)), {self.a, self.b, self.c})
        self.tick(dlg, self.b)
        dlg.show_wait.setCurrentIndex(dlg.show_wait.findData("not"))
        self.assertEqual(set(self.listed(dlg)), {self.a, self.c})
        self.assertIn(self.b, dlg.picked_ids())                    # hidden, still picked
        self.assertIn("1 not shown", dlg.count.text())
        dlg.show_wait.setCurrentIndex(dlg.show_wait.findData("only"))
        self.assertEqual(self.listed(dlg), [self.b])
        self.assertEqual(Settings(self.w.settings.path).get("focus_waiting"), "only")

    def test_bad_setting_falls_back(self):
        st = Settings(self.w.settings.path)
        st.set("focus_waiting", "nonsense")
        st.validate()
        self.assertEqual(st.get("focus_waiting"), "both")


if __name__ == "__main__":
    unittest.main()
