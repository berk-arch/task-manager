"""v0.23.5: the admin password, locked shared files, sent quests open, Ctrl+E uses Share..."""
import json
import os
import sys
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

from questline import overview as O                               # noqa: E402
from questline import team as T                                   # noqa: E402
from questline import teamlock as L                               # noqa: E402
from questline.admin_ui import check_text                         # noqa: E402
from questline.config import INBOX, VERSION                       # noqa: E402
from questline.report_ui import save_report                       # noqa: E402

from test_phase12 import pump                                     # noqa: E402
from test_v0_23_1 import TwoCase, NOW                             # noqa: E402

KEYS = L.new_keys(1024)                 # small and made once: the tests stay quick


class TestLocking(unittest.TestCase):
    def setUp(self):
        self.lock = L.make_lock("Berk", "PC-B", "secret1", NOW, KEYS)

    def test_seal_and_unseal(self):
        key = b"k" * 32
        box = L.seal(key, "Çalışma planı".encode("utf-8"))
        self.assertEqual(L.unseal(key, box).decode("utf-8"), "Çalışma planı")
        with self.assertRaises(ValueError):
            L.unseal(b"x" * 32, box)                    # wrong key
        bad = dict(box, data=("A" if box["data"][0] != "A" else "B") + box["data"][1:])
        with self.assertRaises(ValueError):
            L.unseal(key, bad)                          # changed or damaged
        with self.assertRaises(ValueError):
            L.unseal(key, dict(box, data="not base64!"))

    def test_only_the_admins_key_opens_it(self):
        obj = {"chapters": [{"name": "Müşteri", "quests": [{"title": "Teklif hazırla"}]}]}
        box = L.lock_data(self.lock, obj)
        self.assertNotIn("Teklif", json.dumps(box))
        d = L.open_key(self.lock, "secret1")
        self.assertEqual(L.open_data(self.lock, d, box), obj)
        self.assertIsNone(L.open_key(self.lock, "wrong"))
        other = L.make_lock("Berk", "PC-B", "secret1", NOW, L.new_keys(1024))
        with self.assertRaises(ValueError):
            L.open_data(other, L.open_key(other, "secret1"), box)       # another padlock

    def test_password_never_saved_and_change_keeps_files_readable(self):
        self.assertNotIn("secret1", json.dumps(self.lock))
        box = L.lock_data(self.lock, {"chapters": []})
        new = L.relock(self.lock, "secret1", "better-one", NOW)
        self.assertIsNone(L.relock(self.lock, "nope", "x" * 8, NOW))
        self.assertIsNone(L.open_key(new, "secret1"))
        self.assertEqual(L.open_data(new, L.open_key(new, "better-one"), box), {"chapters": []})


class AdminCase(TwoCase):
    def setUp(self):
        super().setUp()
        self._new_keys = L.new_keys
        L.new_keys = lambda bits=L.BITS: KEYS
        self.a2.team_seen()                         # Ahmet's profile says today's version
        pump()

    def tearDown(self):
        L.new_keys = self._new_keys
        super().tearDown()

    def file(self, name):
        with open(os.path.join(self.root, "people", name, "overview.json"), encoding="utf-8") as f:
            return json.load(f)

    def raw(self, name):
        with open(os.path.join(self.root, "people", name, "overview.json"), encoding="utf-8") as f:
            return f.read()

    def become_admin(self, w=None, pw="secret1"):
        w = w or self.w
        w.open_team()
        pump()
        dlg = w.admin_open()
        self.assertEqual(dlg.mode, "setup")
        dlg.fields[0].setText(pw)
        dlg.fields[1].setText(pw)
        dlg.btn_ok.click()
        pump()
        return dlg

    def admin_check(self, pw="secret1"):
        """Team report... with the password (v0.23.6: it saves the Excel file)."""
        dlg = self.w.admin_open()
        self.assertEqual(dlg.mode, "report")
        out = os.path.join(self.dir2, "reports")
        os.makedirs(out, exist_ok=True)
        dlg.folder = out
        dlg.fields[0].setText(pw)
        dlg.btn_ok.click()
        pump()
        return dlg


class TestSharedFile(AdminCase):
    def test_before_an_admin_nothing_personal_is_written(self):
        self.w.settings.set("team_share", [self.ch])
        self.w.team_publish()
        f = self.file("Berk")
        self.assertEqual(list(f)[0], "notice")
        self.assertEqual(f["notice"], "Private team data. Do not try to decrypt.")
        self.assertTrue(f["shares"])
        self.assertIsNone(f["private"])
        self.assertEqual(f["version"], VERSION)
        self.assertNotIn("Bracket drawing", self.raw("Berk"))

    def test_after_the_admin_it_is_locked(self):
        self.become_admin()
        self.a2.settings.set("team_share", [self.a2.cur])
        title = self.a2.store.quests[next(iter(self.a2.store.quests))]["title"]
        self.a2.team_publish()
        self.assertTrue(self.file("Ahmet")["shares"])
        self.assertNotIn(title, self.raw("Ahmet"))
        lock = L.read_lock(self.root)
        inner = L.open_data(lock, L.open_key(lock, "secret1"), self.file("Ahmet")["private"])
        self.assertIn(title, json.dumps(inner, ensure_ascii=False))
        state, people = L.open_all(self.root, "Berk", "secret1")
        rows = [(p["name"], p["state"], p["detail"]) for p in people]
        self.assertEqual(state, "ok")
        self.assertIn(("Ahmet", "ready", 1), rows)
        self.assertIn(("Berk", "nothing", ""), rows)

    def test_sent_quests_stay_open_for_the_team(self):
        self.become_admin()
        self.w.settings.set("team_share", [self.ch])
        self.w.team_send([self.c], "Ahmet")
        pump()
        self.a2.team_sync()
        pump()
        self.w.team_publish()
        self.a2.team_publish()
        mine = O.public(self.file("Berk"))
        self.assertEqual([q["title"] for c in mine["chapters"] for q in c["quests"]],
                         ["Write report"])
        self.assertEqual(mine["chapters"][0]["quests"][0]["with"], "Ahmet")
        theirs = O.public(self.file("Ahmet"))
        (q,) = [q for c in theirs["chapters"] for q in c["quests"]]
        self.assertEqual((q["title"], q["from"]), ("Write report", "Berk"))
        self.assertNotIn("Bracket drawing", self.raw("Berk"))       # personal: locked
        tw = self.a2.open_team()
        pump()
        dlg = self.a2.team_open_overview("Berk")
        top = dlg.tree.topLevelItem(0)
        self.assertEqual([top.child(i).text(0) for i in range(top.childCount())],
                         ["Write report   (with Ahmet)"])
        self.assertIsNotNone(tw)

    def test_a_new_padlock_rewrites_the_file(self):
        self.w.settings.set("team_share", [self.ch])
        self.w.team_publish()
        sig = self.w.team_published
        self.become_admin()                         # publishes again, now locked
        self.assertNotEqual(self.w.team_published, sig)
        self.assertIsInstance(self.file("Berk")["private"], dict)

    def test_damaged_lock_file_counts_as_none(self):
        with open(os.path.join(self.root, L.LOCK_FILE), "w") as f:
            f.write("{not json")
        self.assertIsNone(L.read_lock(self.root))
        with self.assertRaises(OSError):
            L.read_lock(os.path.join(self.root, "gone"))


class TestAdminWindows(AdminCase):
    def test_setup_checks_what_was_typed(self):
        self.w.open_team()
        pump()
        dlg = self.w.admin_open()
        self.assertFalse(dlg.isModal())
        dlg.fields[0].setText("abc")
        dlg.fields[1].setText("abc")
        dlg.btn_ok.click()
        self.assertIn("at least 6", dlg.info.text())
        dlg.fields[0].setText("secret1")
        dlg.fields[1].setText("secret2")
        dlg.btn_ok.click()
        self.assertIn("not the same", dlg.info.text())
        self.assertIsNone(L.read_lock(self.root))

    def test_the_admin_and_everyone_else(self):
        tw = self.w.open_team()
        pump()
        self.assertTrue(tw.btn_report.isEnabled())
        self.assertEqual(tw.admin_note.text(), "Team report: not set up yet")
        self.assertFalse(tw.btn_password.isVisible())
        dlg = self.become_admin()
        self.assertIn("you are the admin", dlg.info.text())
        self.assertEqual(dlg.fields[0].text(), "")               # nothing kept in the boxes
        self.assertEqual(self.w.team_admin, "Berk")
        self.assertEqual(tw.admin_note.text(), "You are the admin")
        self.assertTrue(tw.btn_password.isVisible())
        lock = L.read_lock(self.root)
        self.assertEqual((lock["admin"], lock["pc"]), ("Berk", "PC-B"))
        tw2 = self.a2.open_team()
        pump()
        self.assertFalse(tw2.btn_report.isEnabled())
        self.assertEqual(tw2.admin_note.text(), "Only Berk makes team reports")
        self.assertFalse(tw2.btn_password.isVisible())
        self.assertIn("Only Berk makes team reports", tw2.btn_report.toolTip())
        self.assertIsNone(self.a2.admin_open())
        self.assertIsNone(self.a2.admin_open("change"))

    def test_someone_was_faster(self):
        self.a2.open_team()
        pump()
        self.become_admin()                         # Berk first; Ahmet's window still thinks
        dlg = self.a2.admin_open()                  # nobody is the admin
        dlg.fields[0].setText("ahmet123")
        dlg.fields[1].setText("ahmet123")
        dlg.btn_ok.click()
        pump()
        self.assertIn("Berk set the admin password", dlg.info.text())
        self.assertEqual(L.read_lock(self.root)["admin"], "Berk")
        self.assertFalse(self.a2.team_win.btn_report.isEnabled())

    def test_check_and_wrong_password(self):
        self.become_admin()
        self.a2.settings.set("team_share", [self.a2.cur])
        self.a2.team_publish()
        dlg = self.admin_check("wrong-one")
        self.assertEqual(dlg.info.text(), "Wrong password.")
        self.assertEqual(dlg.fields[0].text(), "")
        dlg.fields[0].setText("secret1")
        dlg.btn_ok.click()
        pump()
        text = dlg.info.text()
        self.assertIn("Saved: Team report", text)                     # v0.23.6
        self.assertIn("Shared chapters in it: Ahmet (1 chapter).", text)
        self.assertIn("Berk: shares nothing.", text)

    def test_change_password(self):
        self.become_admin()
        dlg = self.w.admin_open("change")
        for f, t in zip(dlg.fields, ("nope-nope", "better-one", "better-one")):
            f.setText(t)
        dlg.btn_ok.click()
        pump()
        self.assertEqual(dlg.info.text(), "Wrong password.")
        for f, t in zip(dlg.fields, ("secret1", "better-one", "better-one")):
            f.setText(t)
        dlg.btn_ok.click()
        pump()
        self.assertIn("Password changed", dlg.info.text())
        self.assertEqual(self.admin_check("secret1").info.text(), "Wrong password.")
        self.assertIn("Saved:", self.admin_check("better-one").info.text())

    def test_old_versions_are_marked_for_the_admin(self):
        self.become_admin()
        prof = os.path.join(self.root, "people", "Ahmet", "profile.txt")
        p = T.read_profile(prof)
        p["version"] = "0.23.4"
        T.write_profile(prof, p)
        with open(os.path.join(self.root, "people", "Ahmet", "overview.json"), "w") as f:
            json.dump({"name": "Ahmet", "chapters": [{"name": "Plain", "quests": [
                {"title": "Old plain quest"}]}]}, f)
        tw = self.w.open_team()
        self.w.team_refresh_people()
        pump()
        names = [tw.list.topLevelItem(i).text(0) for i in range(tw.list.topLevelItemCount())]
        self.assertIn("Ahmet  (old version)", names)
        self.assertIn("Ahmet: older Questline (0.23.4): update it.",
                      self.admin_check().info.text())
        dlg = self.w.team_open_overview("Ahmet")        # the old plain file isn't shown
        self.assertEqual(dlg.tree.topLevelItemCount(), 0)
        self.assertIn("uses an older Questline", dlg.when.text())
        tw2 = self.a2.open_team()                       # not marked for anyone else
        pump()
        self.assertNotIn("Berk  (old version)",
                         [tw2.list.topLevelItem(i).text(0)
                          for i in range(tw2.list.topLevelItemCount())])

    def test_password_windows_fit_their_text(self):
        from questline.admin_ui import AdminWindow
        from questline.theme import QSS
        old = app.styleSheet()
        app.setStyleSheet(QSS)                      # the real look: its fonts set the height
        try:
            for mode in ("setup", "report", "change"):
                dlg = AdminWindow(mode)
                if mode == "report":                # a long folder path wraps (v0.23.6)
                    dlg.set_folder("C:\\Users\\someone\\AppData\\Local\\Temp\\a long "
                                   "folder name\\reports", "Team report 2026-12-12.xlsx")
                dlg.show()
                pump()
                need = dlg.layout().heightForWidth(dlg.width())
                self.assertGreaterEqual(dlg.height(), need, mode)
                dlg.finished_ok(check_text([("A%d" % i, "not yet", "") for i in range(6)]))
                pump()
                self.assertGreaterEqual(dlg.height(), dlg.layout().heightForWidth(dlg.width()))
                dlg.close()
        finally:
            app.setStyleSheet(old)

    def test_check_text_words(self):
        rows = [("Ahmet", "ready", 2), ("Ayse", "not yet", ""), ("Can", "damaged", "")]
        text = check_text(rows)
        self.assertIn("Ahmet (2 chapters)", text)
        self.assertIn("Ayse: not written with the current padlock yet", text)
        self.assertIn("Can: file damaged", text)


class TestExcelUsesShare(TwoCase):
    def test_export_window_shows_the_share_chapters(self):
        dlg = self.w.open_export()
        self.assertFalse(dlg.btn_save.isEnabled())
        self.assertIn("Nothing shared yet", dlg.chapters.item(0).text())
        dlg.btn_share.click()
        share = self.w.share_dlg
        self.assertIsNotNone(share)
        names = [it.text(0) for it in share.items()]
        self.assertNotIn("Inbox", names)
        for it in share.items():
            if it.data(0, 256) == self.ch:
                it.setCheckState(0, it.checkState(0).Checked)
        share.btn_save.click()
        pump()
        self.assertEqual(self.w.settings.get("team_share"), [self.ch])
        self.assertEqual(dlg.chapters.count(), 1)
        self.assertIn(INBOX, dlg.skipped())
        self.assertNotIn(self.ch, dlg.skipped())
        dlg.close()

    def test_works_without_joining(self):
        self.w.settings.set("team_name", "")
        dlg = self.w.open_export()
        dlg.btn_share.click()
        share = self.w.share_dlg
        share.btn_save.click()                      # nothing ticked: saved, nothing written
        pump()
        self.assertEqual(self.w.settings.get("team_share"), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "people", "Berk",
                                                     "overview.json")))
        dlg.close()

    def test_end_of_day_report_needs_shared_chapters(self):
        self.w.settings.set("report_folder", self.dir2)
        path, msg = save_report(self.w.store, self.w.settings, NOW)
        self.assertIsNone(path)
        self.assertTrue("no chapters shared yet" in msg or "openpyxl" in msg, msg)


if __name__ == "__main__":
    unittest.main()
