"""v0.23.6: the team report, one Excel file made by the admin from everyone's shared files."""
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
sys.path.insert(0, HERE)

from PySide6.QtWidgets import QApplication                        # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import report as R                                 # noqa: E402
from questline import teamreport as TR                            # noqa: E402

from test_phase12 import pump, TODAY                              # noqa: E402
from test_v0_23_5 import AdminCase                                # noqa: E402

HAVE = R.have_openpyxl()
NOW = datetime.datetime.combine(TODAY, datetime.time(9, 0))
YESTERDAY = (TODAY - datetime.timedelta(days=1)).isoformat()


def q(title, **kw):
    d = {"title": title, "state": "available", "due": "", "due_time": "", "importance": 1,
         "from": "", "with": ""}
    d.update(kw)
    return d


def person(name, state="ready", private=None, sent=None, version="0.23.6", detail=None):
    return {"name": name, "state": state, "version": version, "updated": "2026-12-12 08:50",
            "detail": detail if detail is not None else (
                len(private["chapters"]) if private else ""),
            "private": private, "sent": sent}


class TestCollect(unittest.TestCase):
    def setUp(self):
        self.mine = {"name": "Berk", "chapters": [{"name": "Bracket", "done": 0, "total": 3,
                     "quests": [q("Update drawing", due=YESTERDAY, importance=3),
                                q("Order bolts", **{"with": "Ahmet"}),
                                q("Check weld", **{"with": "Ayse"})], "more": 0}]}
        self.mine_sent = [{"name": "Bracket", "quests": [q("Order bolts", **{"with": "Ahmet"}),
                                                         q("Check weld", **{"with": "Ayse"}),
                                                         q("Call lab", **{"with": "Can"})],
                           "more": 0}]
        ahmet = {"name": "Ahmet", "chapters": [{"name": "Purchasing", "quests": [
            q("Order bolts", **{"from": "Berk"}), q("Quote", state="locked")], "more": 2}]}
        self.people = [
            person("Ahmet", private=ahmet,
                   sent=[{"name": "Inbox", "quests": [q("Order bolts", **{"from": "Berk"})]}]),
            person("Ayse", state="old version", detail="0.23.4", version="0.23.4"),
            person("Berk"),
            person("Can", state="nothing", sent=[{"name": "Inbox", "quests": [
                q("Call lab", **{"from": "Berk"})]}]),
        ]

    def data(self):
        return TR.collect(self.people, NOW, "Berk", self.mine, self.mine_sent)

    def test_each_quest_once_under_who_has_it(self):
        rows = [r for r in self.data()["rows"] if not r["more"]]
        where = {(r["person"], r["title"]): r for r in rows}
        self.assertEqual(sorted(t for p, t in where if t == "Order bolts"), ["Order bolts"])
        self.assertEqual(where[("Ahmet", "Order bolts")]["who"], "From Berk")
        self.assertEqual(where[("Can", "Call lab")]["who"], "From Berk")      # only sent: shown
        # Ayse's old Questline doesn't show it: it stays under the sender
        self.assertEqual(where[("Berk", "Check weld")]["who"], "With Ayse")
        self.assertNotIn(("Berk", "Order bolts"), where)
        self.assertEqual(len(rows), 5)

    def test_order_people_and_numbers(self):
        d = self.data()
        self.assertEqual([p["name"] for p in d["people"]], ["Berk", "Ahmet", "Ayse", "Can"])
        rows = d["rows"]
        self.assertEqual((rows[0]["person"], rows[0]["title"], rows[0]["state"]),
                         ("Berk", "Update drawing", "overdue"))         # admin first, late first
        more = [r for r in rows if r["more"]]
        self.assertEqual([(r["person"], r["more"]) for r in more], [("Ahmet", 2)])
        self.assertEqual(rows.index(more[0]), max(i for i, r in enumerate(rows)
                                                  if r["person"] == "Ahmet"))   # last of his
        by = {p["name"]: p for p in d["people"]}
        self.assertEqual((by["Ahmet"]["open"], by["Ahmet"]["locked"]), (4, 1))
        self.assertEqual((by["Berk"]["open"], by["Berk"]["overdue"]), (2, 1))
        self.assertEqual(TR.state_text(by["Ayse"]), "Old version (0.23.4)")
        self.assertEqual(TR.state_text(by["Can"]), "Shares nothing")
        self.assertEqual(TR.state_text(by["Berk"]), "1 chapter")
        self.assertEqual(d["totals"]["ready"], 2)

    def test_a_bad_opened_file_counts_as_damaged(self):
        self.people[0]["private"] = {"chapters": [{"name": 3}]}
        by = {p["name"]: p for p in self.data()["people"]}
        self.assertEqual(by["Ahmet"]["state"], "damaged")


@unittest.skipUnless(HAVE, "openpyxl not installed")
class TestWorkbook(TestCollect):
    def test_the_file(self):
        from openpyxl import load_workbook
        d = tempfile.mkdtemp()
        try:
            path = TR.write_xlsx(os.path.join(d, TR.file_name(TODAY)), self.data(), "Berk")
            wb = load_workbook(path)
            self.assertEqual(wb.sheetnames, ["Summary", "Open quests"])
            self.assertEqual(wb.active.title, "Open quests")
            ws = wb["Open quests"]
            heads = [c.value for c in ws[3]]
            self.assertEqual(heads[:4], ["Person", "Chapter", "Quest", "Importance"])
            self.assertEqual(heads[4], "Supervisor's priority ✎")
            self.assertEqual(heads[-1], "Supervisor's comments ✎")
            first = [c.value for c in ws[4]]
            self.assertEqual(first[:4], ["Berk", "Bracket", "Update drawing", "Critical"])
            self.assertEqual(first[6], "1 late")
            self.assertTrue(ws.protection.sheet)
            self.assertFalse(ws.cell(row=4, column=5).protection.locked)     # hers to fill
            self.assertFalse(ws.cell(row=4, column=10).protection.locked)
            self.assertTrue(ws.cell(row=4, column=3).protection.locked)
            titles = [ws.cell(row=r, column=3).value for r in range(4, 4 + 6)]
            self.assertIn("... and 2 more open quests (not listed)", titles)
            r_more = 4 + titles.index("... and 2 more open quests (not listed)")
            self.assertTrue(ws.cell(row=r_more, column=5).protection.locked)
            summary = wb["Summary"]
            people = [summary.cell(row=r, column=2).value for r in range(10, 14)]
            self.assertEqual(people, ["Berk", "Ahmet", "Ayse", "Can"])
            self.assertEqual(summary.cell(row=12, column=3).value, "Old version (0.23.4)")
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_empty_team(self):
        d = tempfile.mkdtemp()
        try:
            data = TR.collect([], NOW, "Berk", None, [])
            self.assertTrue(os.path.exists(TR.write_xlsx(os.path.join(d, "t.xlsx"), data)))
        finally:
            shutil.rmtree(d, ignore_errors=True)


@unittest.skipUnless(HAVE, "openpyxl not installed")
class TestTeamReportWindow(AdminCase):
    def setUp(self):
        super().setUp()
        self.out = os.path.join(self.dir2, "reports")
        os.makedirs(self.out)
        self.w.settings.set("report_folder", self.out)
        self.become_admin()
        self.w.settings.set("team_share", [self.ch])
        self.a2.settings.set("team_share", [self.a2.cur])
        self.w.team_send([self.c], "Ahmet")
        pump()
        self.a2.team_sync()
        pump()
        self.a2.team_publish()

    def press(self, pw="secret1"):
        dlg = self.w.admin_open()
        self.assertEqual(dlg.mode, "report")
        dlg.fields[0].setText(pw)
        dlg.btn_ok.click()
        pump()
        return dlg

    def rows(self, path):
        from openpyxl import load_workbook
        ws = load_workbook(path)["Open quests"]
        return [[c.value for c in row[:9]] for row in ws.iter_rows(min_row=4)
                if row[2].value and row[0].value]

    def test_make_the_report(self):
        self.s.quests[self.a]["title"] = "Bracket drawing rev C"     # changed just now
        dlg = self.press()
        path = os.path.join(self.out, TR.file_name(TODAY))
        self.assertTrue(os.path.exists(path))
        self.assertEqual(dlg.path, path)
        self.assertTrue(dlg.btn_open_file.isVisible())
        self.assertIn("Saved: %s" % TR.file_name(TODAY), dlg.info.text())
        self.assertIn("Team report saved", self.w.statusBar().currentMessage())
        rows = self.rows(path)
        titles = [(r[0], r[2]) for r in rows]
        self.assertIn(("Berk", "Bracket drawing rev C"), titles)       # the admin: fresh
        self.assertEqual([t for t in titles if t[1] == "Write report"], [("Ahmet", "Write report")])
        sent = next(r for r in rows if r[2] == "Write report")
        self.assertEqual(sent[8], "From Berk")
        self.assertEqual(self.w.settings.get("report_folder"), self.out)
        self.w.settings.save()
        with open(self.w.settings.path, encoding="utf-8") as f:
            self.assertNotIn("secret1", f.read())                    # never saved

    def test_wrong_password_and_replacing(self):
        dlg = self.press("nope-nope")
        self.assertEqual(dlg.info.text(), "Wrong password.")
        self.assertEqual(os.listdir(self.out), [])
        self.press()
        dlg = self.w.admin_open()
        asked = []
        dlg.confirm_fn = lambda p: asked.append(p) or False
        dlg.fields[0].setText("secret1")
        dlg.btn_ok.click()
        pump()
        self.assertEqual(asked, [os.path.join(self.out, TR.file_name(TODAY))])
        self.assertIn("is kept", dlg.info.text())
        dlg.confirm_fn = lambda p: True
        dlg.btn_ok.click()
        pump()
        self.assertIn("Saved:", dlg.info.text())

    def test_folder_missing_and_change_folder(self):
        dlg = self.w.admin_open()
        dlg.folder = os.path.join(self.out, "unplugged")
        dlg.fields[0].setText("secret1")
        dlg.btn_ok.click()
        pump()
        self.assertIn("isn't available", dlg.info.text())
        other = os.path.join(self.dir2, "other")
        os.makedirs(other)
        dlg.pick_folder_fn = lambda start: other
        dlg.btn_folder.click()
        self.assertEqual(self.w.settings.get("report_folder"), other)   # also Ctrl+E's folder
        self.assertIn(other, dlg.folder_label.text())
        dlg.btn_ok.click()
        pump()
        self.assertTrue(os.path.exists(os.path.join(other, TR.file_name(TODAY))))

    def test_cant_write_the_file(self):
        path = os.path.join(self.out, TR.file_name(TODAY))
        os.makedirs(path)                   # something in the way (like Excel holding it)
        state, reason = TR.make(self.root, self.out, "Berk", "secret1", None, [], NOW, True)
        self.assertEqual(state, "not saved")
        self.assertTrue(reason)

    def test_needs_openpyxl(self):
        have = R.have_openpyxl
        R.have_openpyxl = lambda: False
        try:
            dlg = self.press()
            self.assertIn("openpyxl", dlg.info.text())
        finally:
            R.have_openpyxl = have

    def test_only_the_admin(self):
        state, _ = TR.make(self.root, self.out, "Ahmet", "secret1", None, [], NOW)
        self.assertEqual(state, "not admin")
        self.assertIsNone(self.a2.admin_open())


class TestLongerLimit(unittest.TestCase):
    def test_only_the_report_job_waits_longer(self):
        import threading
        import time
        from questline.team_link import TeamLink
        link = TeamLink()
        now = [0.0]
        link.clock = lambda: now[0]
        gate = threading.Event()
        got = []
        link.run(lambda: gate.wait(5) and "file", (), lambda ok, v: got.append((ok, v)),
                 TR.TIME_LIMIT_S)
        now[0] += 11                        # past the usual 10 s: still waiting for it
        link.collect()
        self.assertEqual(got, [])
        gate.set()
        for _ in range(200):
            link.collect()
            if got:
                break
            time.sleep(0.01)
        self.assertEqual(got, [(True, "file")])
        link.stop()


if __name__ == "__main__":
    unittest.main()
