"""Phase 14: the "Available now" numbers in the Excel report, your own leave time in the
end-of-day window, Questline's own taskbar icon, and the part names (tooltips, the Help
window's Parts page, pop-up window titles)."""
import datetime
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from PySide6.QtCore import QTime                                 # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QWidget      # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import app as A                                   # noqa: E402
from questline import endday as E                                # noqa: E402
from questline import parts as P                                 # noqa: E402
from questline import report as R                                # noqa: E402
from questline.help import help_dialog                           # noqa: E402
from questline.icons import app_icon                             # noqa: E402

from test_phase12 import WindowCase as EndDayCase, at, pump, LEFT, CFG     # noqa: E402
from test_phase13 import StoreCase, NOW, HAVE                    # noqa: E402


# ---------------------------------------------------------------- 14.0 report: available now

class TestAvailable(StoreCase):
    def test_counts(self):
        d = R.collect(self.s, now=NOW)
        self.assertEqual((d["totals"]["open"], d["totals"]["available"]), (4, 3))   # 1 blocked
        bracket = next(c for c in d["chapters"] if c["name"] == "Bracket redesign")
        self.assertEqual((bracket["open"], bracket["available"]), (2, 1))

    @unittest.skipUnless(HAVE, "openpyxl not installed")
    def test_summary_sheet(self):
        path = R.export(self.s, self.dir, "Test Name", now=NOW)
        from openpyxl import load_workbook
        ws = load_workbook(path)["Summary"]
        self.assertEqual((ws["B6"].value, ws["C6"].value), ("Open quests", "Available now"))
        self.assertEqual((ws["B5"].value, ws["C5"].value), (4, 3))
        heads = [ws.cell(row=9, column=c).value for c in range(2, 9)]
        self.assertEqual(heads, ["Chapter", "Open", "Available", "Overdue", "Due this week",
                                 "Done (30 days)", "Progress"])
        row = next(r for r in range(10, 14) if ws.cell(row=r, column=2).value == "Bracket redesign")
        self.assertEqual([ws.cell(row=row, column=c).value for c in (3, 4, 5)], [2, 1, 1])
        self.assertEqual(ws.cell(row=row, column=8).number_format, "0%")


# ---------------------------------------------------------------- 14.0 your own leave time

class TestOwnLeaveTime(EndDayCase):
    def test_asks_45_minutes_before(self):
        self.assertEqual(E.ask_time_for(CFG, "19:30"), "18:45")      # the buttons keep theirs
        self.assertEqual(E.ask_time_for(CFG, "20:15"), "19:30")
        self.assertEqual(E.ask_time_for(CFG, "00:20"), "")           # would be yesterday
        self.assertEqual(E.ask_time_for(CFG, "nonsense"), "")

    def test_other_time_button(self):
        self.start_day()
        dlg = self.finish()
        self.assertFalse(dlg.ot_time.isVisibleTo(dlg))
        QTest.mouseClick(dlg.mood_btns["steady"], LEFT)
        QTest.mouseClick(dlg.btn_ot_other, LEFT)
        self.assertTrue(dlg.ot_time.isVisibleTo(dlg))
        self.assertEqual(dlg.ot_time.time().toString("HH:mm"), "17:00")   # an hour from now
        dlg.ot_time.setTime(QTime(20, 15))
        self.assertIn("19:30", dlg.btn_ot_custom.toolTip())
        QTest.mouseClick(dlg.btn_ot_custom, LEFT)
        pump()
        self.assertIsNone(self.w.end_dlg)
        self.assertIn("Overtime: until 20:15", self.log())
        self.assertFalse(self.w.check_day(at(self.day, 19, 29)))
        dlg = self.finish(19, 30)                                    # comes back 45 min before
        self.assertIn("20:15", dlg.ot_state.text())


# ---------------------------------------------------------------- 14.1 icon

class TestIcon(unittest.TestCase):
    def test_icon_and_taskbar(self):
        icon = app_icon()
        for size in (16, 32, 64):
            self.assertFalse(icon.pixmap(size, size).isNull())
        self.assertEqual(A.use_own_taskbar_icon(), sys.platform == "win32")


# ---------------------------------------------------------------- 14.2 part names

class TestParts(EndDayCase):
    def widgets(self, top):
        found = {}
        for wd in [top] + top.findChildren(QWidget):
            key = wd.property("part")
            if key:
                found.setdefault(key, []).append(wd)
        return found

    def test_names_are_unique(self):
        names = [n for _g, _k, n, _w in P.PARTS]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(P.number("top_bar"), 1)
        self.assertEqual(P.number("quest_panel"), 19)
        self.assertEqual(P.number("dots"), 18)

    def test_every_widget_part_is_named(self):
        self.s.set_due(self.b, (datetime.date.today() + datetime.timedelta(days=2)).isoformat())
        self.w.commit()
        self.w.refresh_all()
        self.w.open_quest(self.a)
        self.w.toggle_mini()
        pump()
        found = self.widgets(self.w)
        found.update(self.widgets(self.w.mini))
        found.update(self.widgets(self.w.open_team()))          # team windows (v0.23)
        found.update(self.widgets(self.w.team_open_join()))
        from questline.team_ui import NoAnswerWindow                # v0.23.2
        found.update(self.widgets(NoAnswerWindow([("q", "T", "Ahmet", "yesterday 10:00")])))
        from questline.overview_ui import OverviewWindow, ShareWindow   # v0.23.4
        from questline.admin_ui import AdminWindow                   # v0.23.5
        self.keep = [ShareWindow([("c", "Chapter")], []), OverviewWindow(), AdminWindow("report"),
                     self.w.open_export()]
        for d in self.keep:
            found.update(self.widgets(d))
        painted = {k for k, _n, _w in P.in_group("map")}
        drawn = {"chapter_row", "blocks_list",       # list items / only when something waits
                 "quest_chip"}                       # painted on the calendar (Phase 19)
        for _g, key, name, _what in P.PARTS:
            if key in painted or key in drawn:
                continue
            self.assertIn(key, found, key)
            for wd in found[key]:
                self.assertEqual(wd.accessibleName(), name)
                tip = wd.toolTip()
                if tip and key not in ("quest_row", "row_tick", "row_deadline"):
                    self.assertEqual(tip.split("\n")[0], name, key)

    def test_tooltips_that_change_keep_the_name(self):
        self.w.open_quest(self.a)
        pump()
        self.w.update_bell()
        self.assertTrue(self.w.btn_bell.toolTip().startswith("Bell button\n"))
        self.assertTrue(self.w.remind_btn.toolTip().startswith("Reminder button\n"))
        self.w.check_jira_text("not a link")
        self.assertTrue(self.w.jira_edit.toolTip().startswith("Jira link box\nNot a web address"))
        self.assertIn("End day", self.w.btn_end.toolTip())            # the old text stays

    def test_help_parts_page(self):
        self.w.open_quest(self.a)
        self.w.toggle_mini()
        pump()
        dlg = help_dialog(self.w, page=1)       # built without exec(), so nothing blocks
        dlg.show()
        pump()
        pictures = [lab for lab in dlg.findChildren(QLabel)
                    if lab.pixmap() is not None and not lab.pixmap().isNull()]
        self.assertEqual(len(pictures), 4)       # main window, a card, quest panel, mini window
        text = " ".join(lab.text() for lab in dlg.findChildren(QLabel))
        for name in ("Quest panel", "Deadline badge", "Row deadline", "Morning window",
                     "Tray icon and Tray menu"):
            self.assertIn(name, text)
        dlg.close()

    def test_window_titles(self):
        self.assertEqual(self.w.mini.windowTitle() if self.w.mini else "Questline - Mini window",
                         "Questline - Mini window")
        self.assertEqual(self.w.rem_win.windowTitle(), "Questline - Reminders window")


if __name__ == "__main__":
    unittest.main()
