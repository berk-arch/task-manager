"""UI tests for the deadline dialog, driven with real mouse/keyboard events.
Runs without a screen (offscreen Qt). Needs PySide6, like the app itself."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtCore import Qt, QPoint                      # noqa: E402
from PySide6.QtTest import QTest                           # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton    # noqa: E402

from questline.theme import QSS                            # noqa: E402
from questline.dialogs import DeadlineDialog               # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers
app.setStyleSheet(QSS)


class TestDeadlineTime(unittest.TestCase):
    def setUp(self):
        self.dlg = DeadlineDialog(None, "Q", "2026-12-01", "")
        self.dlg.show()
        app.processEvents()

    def tearDown(self):
        self.dlg.close()

    def click(self, widget, x=None):
        x = 6 if x is None else x
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(x, widget.height() // 2))
        app.processEvents()

    def save(self):
        ok = [b for b in self.dlg.findChildren(QPushButton) if b.text() == "Set deadline"][0]
        QTest.mouseClick(ok, Qt.MouseButton.LeftButton)
        app.processEvents()
        return self.dlg.result_value

    def test_click_time_box_and_type_without_ticking_first(self):
        self.click(self.dlg.time)                   # user goes straight to the time box
        QTest.keyClicks(self.dlg.time, "0945")
        self.assertTrue(self.dlg.use_time.isChecked())      # ticks itself
        self.assertEqual(self.save(), ("2026-12-01", "09:45"))

    def test_click_left_edge_after_ticking_and_type(self):
        self.click(self.dlg.use_time, 8)
        self.click(self.dlg.time, 3)                # cursor lands before the first digit
        QTest.keyClicks(self.dlg.time, "1430")
        self.assertEqual(self.save(), ("2026-12-01", "14:30"))

    def test_click_minutes_and_type_changes_only_minutes(self):
        te = self.dlg.time
        le = te.lineEdit()                          # click inside "00", measured from the text
        x = le.fontMetrics().horizontalAdvance("17:0") + le.textMargins().left() + 2
        QTest.mouseClick(le, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(x, le.height() // 2))
        app.processEvents()
        self.assertEqual(te.currentSection(), te.Section.MinuteSection)
        QTest.keyClicks(te, "15")
        self.assertEqual(self.save(), ("2026-12-01", "17:15"))

    def test_tab_into_time_box_and_type(self):
        self.dlg.use_time.setFocus()
        QTest.keyClick(self.dlg.use_time, Qt.Key.Key_Tab)
        QTest.keyClicks(self.dlg.time, "0805")
        self.assertEqual(self.save(), ("2026-12-01", "08:05"))

    def test_quick_time_button(self):
        btn = [b for b in self.dlg.findChildren(QPushButton) if b.text() == "09:00"][0]
        QTest.mouseClick(btn, Qt.MouseButton.LeftButton)
        app.processEvents()
        self.assertTrue(self.dlg.use_time.isChecked())
        self.assertEqual(self.save(), ("2026-12-01", "09:00"))

    def test_untick_means_no_time(self):
        self.click(self.dlg.time)
        QTest.keyClicks(self.dlg.time, "0945")
        self.click(self.dlg.use_time, 8)            # user changes their mind
        self.assertEqual(self.save(), ("2026-12-01", ""))

    def test_existing_time_is_kept(self):
        dlg = DeadlineDialog(None, "Q", "2026-12-01", "11:20")
        self.assertTrue(dlg.use_time.isChecked())
        dlg.accept_value()
        self.assertEqual(dlg.result_value, ("2026-12-01", "11:20"))


class TestQuickDates(unittest.TestCase):
    def test_friday_label(self):
        import datetime
        from questline.dialogs import quick_dates
        labels = lambda d: dict((l, x) for l, x in quick_dates(d))
        wed, fri, sat = datetime.date(2026, 11, 25), datetime.date(2026, 11, 27), datetime.date(2026, 11, 28)
        self.assertEqual(labels(wed)["This Friday"], fri)
        self.assertEqual(labels(fri)["Friday (today)"], fri)
        self.assertEqual(labels(sat)["Next Friday"], datetime.date(2026, 12, 4))


if __name__ == "__main__":
    unittest.main()
