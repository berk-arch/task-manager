"""Phase 13: the Excel report. The numbers (collect), the workbook (sheets, locked cells, the
supervisor's columns and rows, dates, links, Turkish text), the export window (chapters,
folder, name, replace), Ctrl+E, and the end-of-day "Also save the Excel report" tick."""
import datetime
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

from PySide6.QtCore import Qt                                    # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402
from PySide6.QtWidgets import QApplication                       # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import window as W                                # noqa: E402
from questline import report as R                                # noqa: E402
from questline.settings import Settings                          # noqa: E402
from questline.store import Store                                # noqa: E402
from questline.theme import QSS                                  # noqa: E402

app.setStyleSheet(QSS)
LEFT = Qt.MouseButton.LeftButton
NOW = datetime.datetime(2026, 12, 2, 10, 0)         # a Wednesday
TODAY = NOW.date()
DAY = datetime.timedelta(days=1)
HAVE = R.have_openpyxl()


def pump(n=4):
    for _ in range(n):
        app.processEvents()


def fill_store(s):
    """Two chapters of made-up quests (the sample chapter is removed)."""
    for c in [c for c in s.chapters if not c.get("special")]:
        s.delete_chapter(c["id"])
    s.quests.clear()
    a = s.add_chapter("Bracket redesign")
    b = s.add_chapter("Supplier & lab")
    q = {}
    q["late"] = s.add_quest(a, "Update the bracket drawing", 0, 0, category="GD&T drawing")
    s.set_due(q["late"], (TODAY - 2 * DAY).isoformat())
    s.set_importance(q["late"], 3)
    s.set_jira(q["late"], True)
    s.set_jira_url(q["late"], "https://jira.example.com/browse/ENG-42")
    s.quests[q["late"]]["subtasks"] = [{"text": "a", "done": True}, {"text": "b", "done": False}]
    q["blocked"] = s.add_quest(a, "Release package", 200, 0, deps=[q["late"]])
    s.set_due(q["blocked"], (TODAY + 5 * DAY).isoformat(), "14:30")
    q["turkish"] = s.add_quest(b, "Şaft yatağı çizimi (ğüşiöç)", 0, 0)
    s.set_due(q["turkish"], (TODAY + DAY).isoformat())
    s.quests[q["turkish"]]["waiting"] = True
    s.quests[q["turkish"]]["waiting_on"] = "supplier quote"
    q["done"] = s.add_quest(b, "Order bolts", 200, 0)
    s.set_done(q["done"], True)
    s.quests[q["done"]]["done_at"] = (NOW - 3 * DAY).isoformat()
    q["old"] = s.add_quest(b, "Old one", 400, 0)
    s.set_done(q["old"], True)
    s.quests[q["old"]]["done_at"] = (NOW - 60 * DAY).isoformat()
    q["inbox"] = s.add_to_inbox("Idea in the inbox")
    return a, b, q


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.s = Store(os.path.join(self.dir, "quests.json"))
        self.a, self.b, self.q = fill_store(self.s)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class TestCollect(StoreCase):
    def test_rows_counts_and_order(self):
        d = R.collect(self.s, now=NOW)
        titles = [r["title"] for r in d["open"]]
        self.assertEqual(titles, ["Idea in the inbox", "Update the bracket drawing",
                                  "Release package", "Şaft yatağı çizimi (ğüşiöç)"])
        late = d["open"][1]
        self.assertEqual((late["state"], late["days"], late["importance"], late["tasks"],
                          late["jira"]), ("overdue", -2, "Critical", "1/2", "ENG-42"))
        self.assertEqual(d["open"][2]["status"], "Blocked by: Update the bracket drawing")
        self.assertEqual(d["open"][3]["status"], "Waiting for: supplier quote")
        self.assertEqual([r["title"] for r in d["done"]], ["Order bolts"])   # not 60 days ago
        self.assertEqual(d["totals"], {"open": 4, "available": 3, "overdue": 1, "week": 2,
                                       "waiting": 1, "done30": 1, "cancelled30": 0})
        sup = next(c for c in d["chapters"] if c["name"] == "Supplier & lab")
        self.assertEqual((sup["open"], sup["done30"]), (1, 1))
        self.assertAlmostEqual(sup["progress"], 2 / 3)

    def test_skipped_chapters_left_out(self):
        d = R.collect(self.s, skip=[self.b, "inbox"], now=NOW)
        self.assertEqual({r["chapter"] for r in d["open"]}, {"Bracket redesign"})
        self.assertEqual(d["done"], [])

    def test_jira_key(self):
        self.assertEqual(R.jira_key("https://j.x.com/browse/ABC-7"), "ABC-7")
        self.assertEqual(R.jira_key("https://j.x.com/secure/Dashboard.jspa"), "Link")


@unittest.skipUnless(HAVE, "openpyxl not installed")
class TestWorkbook(StoreCase):
    def write(self, **kw):
        path = R.export(self.s, self.dir, "Test Name", now=NOW, **kw)
        from openpyxl import load_workbook
        return path, load_workbook(path)

    def test_sheets_and_contents(self):
        path, wb = self.write()
        self.assertEqual(os.path.basename(path), "Open quests 2026-12-02.xlsx")
        self.assertEqual(wb.sheetnames, ["Summary", "Open quests", "Done (30 days)"])
        ws = wb["Open quests"]
        self.assertEqual(ws["A1"].value, "Open quests")
        self.assertIn("Test Name", ws["K1"].value)
        self.assertIn("Wednesday 02 December 2026", ws["K1"].value)
        heads = [ws.cell(row=3, column=c).value for c in range(1, 12)]
        self.assertEqual(heads[3:5], ["Importance", "Supervisor's priority ✎"])
        self.assertEqual(heads[10], "Supervisor's comments ✎")
        titles = [ws.cell(row=r, column=2).value for r in range(4, 8)]
        self.assertIn("Şaft yatağı çizimi (ğüşiöç)", titles)
        self.assertEqual(len(set(titles)), 4)                       # each open quest once
        late = next(r for r in range(4, 8) if ws.cell(row=r, column=2).value
                    == "Update the bracket drawing")
        self.assertEqual(ws.cell(row=late, column=7).value, "2 late")
        self.assertEqual(ws.cell(row=late, column=6).value.date(), TODAY - 2 * DAY)
        self.assertEqual(ws.cell(row=late, column=10).hyperlink.target,
                         "https://jira.example.com/browse/ENG-42")
        timed = next(r for r in range(4, 8) if ws.cell(row=r, column=2).value
                     == "Release package")
        self.assertEqual(ws.cell(row=timed, column=6).value,
                         datetime.datetime.combine(TODAY + 5 * DAY, datetime.time(14, 30)))
        self.assertIn("Test Name", wb["Summary"]["B3"].value)
        self.assertEqual(wb["Done (30 days)"]["C4"].value, "Order bolts")
        self.assertEqual(wb.active.title, "Open quests")

    def test_locked_except_the_supervisor_cells(self):
        _, wb = self.write()
        for ws in wb.worksheets:
            self.assertTrue(ws.protection.sheet, ws.title)
            self.assertFalse(ws.protection.password)                # no password
        ws = wb["Open quests"]
        self.assertFalse(ws.protection.autoFilter)                  # filters allowed
        self.assertEqual(ws.auto_filter.ref, "A3:K7")
        for r in range(4, 8):
            for c in range(1, 12):
                locked = ws.cell(row=r, column=c).protection.locked
                self.assertEqual(locked, c not in (5, 11), (r, c))
        sep = 8
        self.assertIn("New quests", ws.cell(row=sep, column=1).value)
        self.assertTrue(ws.cell(row=sep, column=1).protection.locked)
        for r in range(sep + 1, sep + 1 + R.NEW_ROWS):              # rows for new quests
            for c in range(1, 12):
                self.assertFalse(ws.cell(row=r, column=c).protection.locked, (r, c))
        lists = [dv for dv in ws.data_validations.dataValidation if dv.type == "list"]
        self.assertEqual(len(lists), 1)
        self.assertEqual(lists[0].formula1, '"Low,Normal,High,Critical"')
        ranges = str(lists[0].sqref)
        self.assertIn("E4:E%d" % (sep + R.NEW_ROWS), ranges)
        self.assertIn("D%d:D%d" % (sep + 1, sep + R.NEW_ROWS), ranges)
        self.assertTrue(lists[0].prompt)                            # explains itself

    def test_reminds_her_to_tell_you(self):
        """She'll change the file without you watching it: the file asks her to tell you."""
        _, wb = self.write()
        summary = [c.value for row in wb["Summary"].iter_rows() for c in row
                   if isinstance(c.value, str)]
        self.assertTrue(any("Please tell Test Name" in v for v in summary))
        ws = wb["Open quests"]
        self.assertIn("Please tell Test Name", ws["A2"].value)
        for dv in ws.data_validations.dataValidation:
            self.assertIn("tell Test Name", dv.prompt)
            self.assertLessEqual(len(dv.prompt), 255)               # Excel's limit
        self.assertIn("the person who sent you this file", R.tell_line(""))

    def test_empty_report_and_replacing(self):
        path, wb = self.write(skip=[c["id"] for c in self.s.chapters])
        self.assertIn("No quests", wb["Summary"]["B10"].value)
        self.assertIn("Nothing closed", wb["Done (30 days)"]["A4"].value)
        path2, wb2 = self.write()                                    # same day: replaced
        self.assertEqual(path, path2)
        self.assertEqual(wb2["Open quests"]["B4"].value, "Idea in the inbox")
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".tmp")], [])

    def test_missing_folder(self):
        with self.assertRaises(OSError):
            R.export(self.s, os.path.join(self.dir, "nope"), now=NOW)


class WindowCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.out = os.path.join(self.dir, "reports")
        os.mkdir(self.out)
        self.w = W.MainWindow(os.path.join(self.dir, "quests.json"))
        self.w.timer.stop()
        self.w.day_timer.stop()
        self.clock = NOW
        self.w.now_fn = lambda: self.clock
        s = self.s = self.w.store
        s.daily.update(morning_asked=TODAY.isoformat(), end_day=TODAY.isoformat())
        self.w.show()
        pump()
        self.a, self.b, self.q = fill_store(s)
        self.w.commit()
        self.w.refresh_all()
        # v0.23.5: the report has the Share... chapters (all but the Inbox here)
        self.w.settings.set("team_share", [c["id"] for c in s.chapters if c["id"] != "inbox"])

    def tearDown(self):
        for d in (self.w.export_dlg, self.w.end_dlg):
            if d is not None:
                d.close()
        self.w.close()
        pump()
        shutil.rmtree(self.dir, ignore_errors=True)


class TestExportWindow(WindowCase):
    def test_ctrl_e_opens_it_not_modal(self):
        QTest.keyClick(self.w, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
        pump()
        dlg = self.w.export_dlg
        self.assertIsNotNone(dlg)
        self.assertFalse(dlg.isModal())
        self.assertIs(self.w.open_export(), dlg)                     # only one at a time

    @unittest.skipUnless(HAVE, "openpyxl not installed")
    def test_save_remembers_folder_name_chapters(self):
        self.w.settings.set("team_share", [c for c in self.w.settings.get("team_share")
                                           if c != self.b])
        dlg = self.w.open_export()
        dlg.pick_folder_fn = lambda start: self.out
        dlg.change_folder()
        dlg.name.setText("  Test   Name ")
        self.assertIn(self.b, dlg.skipped())
        self.assertTrue(dlg.btn_save.isEnabled())
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()
        path = os.path.join(self.out, "Open quests 2026-12-02.xlsx")
        self.assertTrue(os.path.exists(path))
        self.assertTrue(dlg.btn_open_file.isVisible())
        st = self.w.settings
        self.assertEqual((st.get("report_folder"), st.get("report_name")),
                         (self.out, "Test Name"))
        again = Settings(st.path)                                     # saved in settings.json
        self.assertEqual(again.get("report_folder"), self.out)
        asked = []
        dlg.confirm_fn = lambda p: asked.append(p) or False          # file exists: asks
        self.assertIsNone(dlg.save())
        self.assertEqual(asked, [path])

    def test_missing_folder_and_no_chapter(self):
        self.w.settings.set("report_folder", os.path.join(self.dir, "unplugged"))
        dlg = self.w.open_export()
        self.assertFalse(dlg.btn_save.isEnabled())
        self.assertIn("isn't available", dlg.info.text())
        dlg.pick_folder_fn = lambda start: self.out
        dlg.change_folder()
        self.assertEqual(dlg.btn_save.isEnabled(), HAVE)
        self.w.settings.set("team_share", [])                       # nothing shared (v0.23.5)
        dlg.show_chapters()
        self.assertFalse(dlg.btn_save.isEnabled())
        self.assertIn("Share...", dlg.info.text())


class TestWithoutOpenpyxl(WindowCase):
    """The work PC before openpyxl is installed: Questline works, the export says why not."""
    def setUp(self):
        super().setUp()
        self._have = R.have_openpyxl
        R.have_openpyxl = lambda: False

    def tearDown(self):
        R.have_openpyxl = self._have
        super().tearDown()

    def test_message_instead_of_crash(self):
        import questline.report_ui as RU
        dlg = self.w.open_export()
        self.assertFalse(dlg.btn_save.isEnabled())
        self.assertIn("openpyxl", dlg.info.text())
        self.w.settings.set("report_folder", self.out)
        path, msg = RU.save_report(self.s, self.w.settings, NOW)
        self.assertIsNone(path)
        self.assertIn("openpyxl", msg)
        self.assertNotIn("openpyxl", sys.modules.get("questline.window").__dict__)


class TestEndOfDayTick(WindowCase):
    def finish(self, tick=True):
        self.clock = datetime.datetime.combine(TODAY, datetime.time(16, 0))
        dlg = self.w.open_end(self.clock)
        pump()
        dlg.report_box.setChecked(tick)
        QTest.mouseClick(dlg.mood_btns["steady"], LEFT)
        QTest.mouseClick(dlg.btn_save, LEFT)
        pump()

    @unittest.skipUnless(HAVE, "openpyxl not installed")
    def test_tick_saves_the_report_and_is_remembered(self):
        self.w.settings.set("report_folder", self.out)
        self.w.settings.set("team_share", [c for c in self.w.settings.get("team_share")
                                           if c != self.a])
        self.finish()
        path = os.path.join(self.out, "Open quests 2026-12-02.xlsx")
        self.assertTrue(os.path.exists(path))
        from openpyxl import load_workbook
        titles = [c.value for c in load_workbook(path)["Open quests"]["B"][3:]]
        self.assertNotIn("Update the bracket drawing", titles)        # chapter left out
        self.assertTrue(self.w.settings.get("end_report"))
        dlg = self.w.open_end(self.clock)                               # stays ticked
        self.assertTrue(dlg.report_box.isChecked())

    def test_no_folder_yet_opens_the_export_window(self):
        self.finish()
        self.assertIsNotNone(self.w.export_dlg)
        self.assertEqual(os.listdir(self.out), [])

    def test_unplugged_folder_day_still_saved(self):
        self.w.settings.set("report_folder", os.path.join(self.dir, "unplugged"))
        self.finish()
        self.assertEqual(self.s.daily["end_mood"], "steady")
        self.assertIn("not saved", self.w.statusBar().currentMessage())

    def test_unticked_writes_nothing(self):
        self.w.settings.set("report_folder", self.out)
        self.finish(tick=False)
        self.assertEqual(os.listdir(self.out), [])
        self.assertFalse(self.w.settings.get("end_report"))


if __name__ == "__main__":
    unittest.main()
