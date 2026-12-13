"""v0.23.9.1: the Team report... button really opens its window.

Qt passes the button's "checked" (False) to the slot; admin_open took it as the mode, so a
click did nothing (the earlier tests called admin_open() directly). These click the buttons.
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from PySide6.QtWidgets import QApplication                        # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()

import unittest                                                   # noqa: E402

from questline import teamlock as L                               # noqa: E402

from test_phase12 import pump                                     # noqa: E402
from test_v0_23_5 import AdminCase                                # noqa: E402


class TestClickTheButtons(AdminCase):
    def test_first_click_sets_up_the_password(self):
        tw = self.w.open_team()
        pump()
        tw.btn_report.click()
        pump()
        dlg = self.w.admin_dlg
        self.assertIsNotNone(dlg)
        self.assertEqual(dlg.mode, "setup")
        self.assertTrue(dlg.isVisible())
        dlg.fields[0].setText("secret1")
        dlg.fields[1].setText("secret1")
        dlg.btn_ok.click()
        pump()
        self.assertEqual(L.read_lock(self.root)["admin"], "Berk")

    def test_admin_click_opens_the_report_and_the_password_change(self):
        self.become_admin()
        tw = self.w.team_win
        tw.btn_report.click()
        pump()
        self.assertEqual(self.w.admin_dlg.mode, "report")
        self.assertTrue(self.w.admin_dlg.isVisible())
        tw.btn_password.click()
        pump()
        self.assertEqual(self.w.admin_dlg.mode, "change")
        self.assertTrue(self.w.admin_dlg.isVisible())


if __name__ == "__main__":
    unittest.main()
