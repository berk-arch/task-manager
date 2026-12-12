"""v0.23: Team step 1 - the shared team folder, joining, the friends list."""
import datetime
import os
import shutil
import sys
import tempfile
import threading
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

from questline import team as T                                   # noqa: E402
from questline.team_link import TeamLink                          # noqa: E402
from questline.settings import Settings                           # noqa: E402

from test_phase12 import WindowCase, pump, TODAY, at              # noqa: E402

NOW = datetime.datetime(2026, 12, 11, 9, 0)


class FolderCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def log(self):
        with open(os.path.join(self.root, T.LOG_FILE), encoding="utf-8") as f:
            return f.read().splitlines()


class TestRules(FolderCase):
    def test_clean_name(self):
        self.assertEqual(T.clean_name('  Ah/met: "K" '), "Ahmet K")
        self.assertEqual(T.clean_name("Berk..."), "Berk")
        self.assertEqual(T.clean_name("con"), "")
        self.assertEqual(T.clean_name("?*"), "")
        self.assertEqual(len(T.clean_name("x" * 90)), T.NAME_MAX)
        self.assertEqual(T.clean_name("Şükrü Ödemiş"), "Şükrü Ödemiş")    # Turkish letters stay

    def test_seen_text(self):
        self.assertEqual(T.seen_text("", NOW), "never")
        self.assertEqual(T.seen_text("2026-12-11 08:50", NOW), "active now")
        self.assertEqual(T.seen_text("2026-12-11 08:35", NOW), "25 min ago")
        self.assertEqual(T.seen_text("2026-12-11 07:10", NOW), "today 07:10")
        self.assertEqual(T.seen_text("2026-12-10 17:00", NOW), "yesterday")
        self.assertEqual(T.seen_text("2026-12-08 17:00", NOW), "3 days ago")
        self.assertEqual(T.joined_text("2026-12-05 10:00"), "5 Dec 2026")

    def test_join_makes_the_folders_and_a_log_line(self):
        prof = T.join(self.root, "Berk", "PC-1", "0.23", NOW)
        d = T.person_dir(self.root, "Berk")
        self.assertTrue(os.path.isdir(os.path.join(d, T.INBOX)))
        self.assertEqual(T.read_profile(os.path.join(d, T.PROFILE)), prof)
        self.assertEqual(prof["pc"], "PC-1")
        self.assertEqual(self.log(), ["2026-12-11 09:00  Berk joined (PC-1)"])

    def test_new_pc_keeps_the_first_join_date(self):
        T.join(self.root, "Berk", "PC-1", "0.23", NOW)
        later = NOW + datetime.timedelta(days=30)
        prof = T.join(self.root, "Berk", "PC-2", "0.23", later)
        self.assertEqual(prof["joined"], "2026-12-11 09:00")
        self.assertEqual(prof["pc"], "PC-2")
        self.assertIn("joined again from a new PC (PC-2, was PC-1)", self.log()[-1])

    def test_lookup(self):
        self.assertIsNone(T.lookup(self.root, "Berk"))
        T.join(self.root, "Berk", "PC-1", "0.23", NOW)
        self.assertEqual(T.lookup(self.root, "Berk")["pc"], "PC-1")
        with self.assertRaises(OSError):
            T.lookup(os.path.join(self.root, "nope"), "Berk")
        with self.assertRaises(OSError):
            T.check_folder("  ")

    def test_last_seen(self):
        T.join(self.root, "Berk", "PC-1", "0.23", NOW)
        later = NOW + datetime.timedelta(minutes=10)
        self.assertEqual(T.touch(self.root, "Berk", "PC-1", "0.23", later), "ok")
        self.assertEqual(T.lookup(self.root, "Berk")["last_seen"], "2026-12-11 09:10")
        T.join(self.root, "Berk", "PC-2", "0.23", later)
        self.assertEqual(T.touch(self.root, "Berk", "PC-1", "0.23", later), "moved")
        self.assertEqual(T.lookup(self.root, "Berk")["pc"], "PC-2")         # untouched
        self.assertEqual(T.touch(self.root, "Ahmet", "PC-3", "0.23", later), "gone")
        with self.assertRaises(OSError):
            T.touch(os.path.join(self.root, "nope"), "Berk", "PC-1", "0.23", later)

    def test_people_and_mailbox(self):
        T.join(self.root, "zeynep", "PC-2", "0.23", NOW)
        T.join(self.root, "Ahmet", "PC-3", "0.23", NOW)
        os.makedirs(os.path.join(self.root, T.PEOPLE, "stray folder"))     # no profile: skipped
        self.assertEqual([p["name"] for p in T.people(self.root)], ["Ahmet", "zeynep"])
        self.assertEqual(T.mail_count(self.root, "Ahmet"), 0)
        T.post(self.root, [("Ahmet", T.answer_message("x", "Berk", "Ahmet", "done", "t", NOW))])
        self.assertEqual(T.mail_count(self.root, "Ahmet"), 1)
        self.assertEqual(T.mail_count(self.root, "Nobody"), 0)
        with self.assertRaises(OSError):
            T.mail_count(os.path.join(self.root, "nope"), "Ahmet")

    def test_settings_defaults_and_bad_values(self):
        path = os.path.join(self.root, "settings.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"team_name": 5, "team_folder": null, "team_asked": 1}')
        s = Settings(path)
        self.assertEqual(s.get("team_name"), "")
        self.assertEqual(s.get("team_folder"), "")
        self.assertIs(s.get("team_asked"), True)


class TestLink(unittest.TestCase):
    """The background helper: the window never waits, a dead folder times out."""

    def wait(self, link, cond, n=200):
        for _ in range(n):
            link.collect()
            pump(1)
            if cond():
                return True
            threading.Event().wait(0.01)
        return False

    def test_runs_in_the_background(self):
        link = TeamLink()
        got = []
        self.assertTrue(link.run(lambda a, b: a + b, (2, 3), lambda ok, v: got.append((ok, v))))
        self.assertTrue(link.busy())
        self.assertFalse(link.run(lambda: 1, (), lambda ok, v: None))      # one at a time
        self.assertTrue(self.wait(link, lambda: got))
        self.assertEqual(got, [(True, 5)])
        self.assertFalse(link.busy())
        link.stop()

    def test_errors_come_back_plainly(self):
        link = TeamLink()
        link.inline = True
        got = []

        def boom():
            raise OSError("Questline can't find this folder.")
        link.run(boom, (), lambda ok, v: got.append((ok, v)))
        self.assertEqual(got, [(False, "Questline can't find this folder.")])

    def test_a_dead_folder_times_out(self):
        link = TeamLink()
        now = [0.0]
        link.clock = lambda: now[0]
        gate = threading.Event()
        got = []
        link.run(lambda: gate.wait(5) and "late", (), lambda ok, v: got.append((ok, v)))
        link.collect()
        self.assertEqual(got, [])
        now[0] += 11                                        # over TIMEOUT_S
        link.collect()
        self.assertEqual(got, [(False, "The team folder is not answering.")])
        self.assertTrue(link.busy())                        # still stuck: no new jobs pile up
        self.assertFalse(link.run(lambda: 1, (), lambda ok, v: got.append((ok, v))))
        gate.set()
        self.assertTrue(self.wait(link, lambda: not link.busy()))
        self.assertEqual(len(got), 1)                       # the late answer is thrown away
        link.stop()


class TeamCase(WindowCase):
    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp()
        self.w.team_auto = False
        self.w.team.inline = True
        self.w.team_pc = "PC-ME"
        self.clock = at(TODAY, 9, 0)

    def tearDown(self):
        super().tearDown()
        shutil.rmtree(self.root, ignore_errors=True)

    def join(self, name="Berk", folder=None):
        dlg = self.w.team_open_join()
        dlg.name.setText(name)
        dlg.folder.setText(self.root if folder is None else folder)
        dlg.btn_join.click()
        pump()
        return dlg


class TestWindow(TeamCase):
    def test_join(self):
        w = self.w
        self.join("  Berk ")
        s = w.settings
        self.assertEqual((s.get("team_name"), s.get("team_folder"), s.get("team_pc")),
                         ("Berk", self.root, "PC-ME"))
        self.assertTrue(w.team_joined())
        self.assertIsNone(w.join_dlg)                       # closed
        self.assertEqual(T.lookup(self.root, "Berk")["pc"], "PC-ME")
        self.assertIn("joined as Berk", w.statusBar().currentMessage())
        self.assertTrue(w.team_mail_timer.isActive())
        self.assertEqual(w.team_mail_timer.interval(), 30 * 1000)
        self.assertEqual(w.team_seen_timer.interval(), 10 * 60 * 1000)

    def test_join_window_is_not_modal_and_prefilled(self):
        dlg = self.w.team_open_join()
        self.assertFalse(dlg.isModal())
        self.assertEqual(dlg.name.text(), T.windows_user())
        self.assertIs(self.w.team_open_join(), dlg)          # only one

    def test_bad_folder(self):
        dlg = self.join(folder=os.path.join(self.root, "missing"))
        self.assertTrue(dlg.status.isVisible())
        self.assertIn("can't find", dlg.status.text())
        self.assertFalse(self.w.team_joined())
        self.assertEqual(self.w.settings.get("team_name"), "")
        dlg.close()

    def test_empty_name(self):
        dlg = self.join(name="///")
        self.assertIn("Type your name", dlg.status.text())
        dlg.close()

    def test_not_now(self):
        w = self.w
        w.team_auto = True
        w.team_first_start()
        self.assertIsNotNone(w.join_dlg)
        w.join_dlg.btn_later.click()
        pump()
        self.assertIsNone(w.join_dlg)
        self.assertTrue(w.settings.get("team_asked"))
        w.team_first_start()
        self.assertIsNone(w.join_dlg)                       # doesn't ask again

    def test_name_used_on_another_pc(self):
        T.join(self.root, "Berk", "PC-ENG-04", "0.23", at(TODAY, 8, 0))
        dlg = self.join("Berk")
        self.assertTrue(dlg.ask.isVisible())
        self.assertIn("PC-ENG-04", dlg.ask_text.text())
        self.assertFalse(self.w.team_joined())
        dlg.btn_other.click()
        self.assertIn("another name", dlg.status.text())
        dlg.btn_join.click()                                 # same name again: asks again
        pump()
        dlg.btn_me.click()                                   # "it's me on a new PC"
        pump()
        self.assertTrue(self.w.team_joined())
        self.assertEqual(T.lookup(self.root, "Berk")["pc"], "PC-ME")
        with open(os.path.join(self.root, T.LOG_FILE), encoding="utf-8") as f:
            self.assertIn("new PC (PC-ME, was PC-ENG-04)", f.read())

    def test_copied_settings_asks_again(self):
        w = self.w
        self.join()
        w.team_pc = "PC-JUNIOR"                             # the same settings.json, another PC
        self.assertFalse(w.team_joined())
        w.team_auto = True
        w.team_first_start()                                # asked although "team_asked"
        self.assertIsNotNone(w.join_dlg)
        self.assertEqual(w.join_dlg.name.text(), "Berk")
        w.join_dlg.btn_join.click()
        pump()
        self.assertTrue(w.join_dlg.ask.isVisible())         # "Berk is already used on PC-ME"
        w.join_dlg.close()

    def test_team_window(self):
        w = self.w
        T.join(self.root, "Ahmet", "PC-3", "0.23", at(TODAY, 8, 55))
        T.join(self.root, "Zeynep", "PC-4", "0.23", at(TODAY - datetime.timedelta(days=3), 9, 0))
        self.join()
        tw = w.open_team()
        self.assertFalse(tw.isModal())
        rows = [[tw.list.topLevelItem(i).text(c) for c in range(4)]
                for i in range(tw.list.topLevelItemCount())]
        self.assertEqual([r[0] for r in rows], ["Ahmet", "Berk  (you)", "Zeynep"])
        self.assertEqual(rows[0][3], "active now")          # v0.23.4: Open, Overdue come first
        self.assertEqual(rows[2][3], "3 days ago")
        self.assertIn("3 people", tw.status.text())
        self.assertIn("You: Berk", tw.me.text())
        self.assertEqual(tw.btn_change.text(), "Change...")

    def test_team_window_before_joining(self):
        tw = self.w.open_team()
        self.assertEqual(tw.list.topLevelItemCount(), 0)
        self.assertEqual(tw.btn_change.text(), "Join...")
        tw.btn_change.click()
        self.assertIsNotNone(self.w.join_dlg)
        self.w.join_dlg.close()

    def test_offline_and_back(self):
        w = self.w
        self.join()
        self.assertFalse(w.team_state.isVisible())
        away = self.root + "_away"
        os.rename(self.root, away)
        try:
            w.team_check_mail()
            self.assertTrue(w.team_offline)
            self.assertTrue(w.team_state.isVisible())
            self.assertEqual(w.team_state.text(), "Team: offline")
        finally:
            os.rename(away, self.root)
        w.team_check_mail()
        self.assertFalse(w.team_state.isVisible())

    def test_mailbox_count(self):
        w = self.w
        self.join()
        T.post(self.root, [("Berk", T.answer_message("x", "Ahmet", "Berk", "done", "t", NOW))])
        w.team_check_mail()
        self.assertEqual(w.team_mail, 1)

    def test_name_taken_over_later(self):
        w = self.w
        self.join()
        T.join(self.root, "Berk", "PC-OTHER", "0.23", at(TODAY, 10, 0))
        w.team_seen()
        self.assertIn("another PC", w.team_note)
        self.assertFalse(w.team_seen_timer.isActive())
        self.assertEqual(T.lookup(self.root, "Berk")["pc"], "PC-OTHER")

    def test_last_seen_written(self):
        w = self.w
        self.join()
        self.clock = at(TODAY, 9, 40)
        w.team_seen()
        self.assertEqual(T.lookup(self.root, "Berk")["last_seen"],
                         at(TODAY, 9, 40).strftime(T.STAMP))

    def test_quit_stops_the_checks(self):
        w = self.w
        self.join()
        w.open_team()
        w._quitting = True
        w.close()
        pump()
        self.assertFalse(w.team_mail_timer.isActive())
        self.assertFalse(w.team_seen_timer.isActive())


if __name__ == "__main__":
    unittest.main()
