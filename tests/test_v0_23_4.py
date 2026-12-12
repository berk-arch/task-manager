"""v0.23.4: the team overview (each person shares a read-only summary of chosen chapters).

Since v0.23.5 the shared chapters are locked for the admin and Their quests shows only the
quests sent between colleagues; these tests open the locked part with the admin's key."""
import datetime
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

from PySide6.QtCore import Qt                                     # noqa: E402
from PySide6.QtWidgets import QApplication                        # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import overview as O                               # noqa: E402
from questline import team as T                                   # noqa: E402
from questline import teamlock as L                               # noqa: E402
from questline.config import INBOX                                # noqa: E402

from test_phase12 import pump, TODAY                              # noqa: E402
from test_v0_23_1 import TwoCase                                  # noqa: E402

YESTERDAY = TODAY - datetime.timedelta(days=1)
KEYS = L.new_keys(1024)                 # small and made once: the tests stay quick


class ShareCase(TwoCase):
    def setUp(self):
        super().setUp()
        L.set_up(self.root, "Berk", "PC-B", "secret1", self.clock, KEYS)   # Berk is the admin

    def inner(self, name="Berk"):
        """The locked shared chapters, opened with the admin's key."""
        lock = L.read_lock(self.root)
        return L.open_data(lock, L.open_key(lock, "secret1"), self.file(name)["private"])

    def share(self, ids=None):
        self.w.settings.set("team_share", ids if ids is not None else [self.ch])
        self.w.team_publish()
        pump()

    def file(self, name="Berk"):
        with open(os.path.join(self.root, "people", name, "overview.json"), encoding="utf-8") as f:
            return json.load(f)

    def chapter_name(self):
        return next(c["name"] for c in self.s.chapters if c["id"] == self.ch)


class TestSummary(ShareCase):
    def test_nothing_shared_by_default(self):
        self.assertEqual(self.w.settings.get("team_share"), [])
        self.w.team_publish()
        self.assertFalse(self.file()["shares"])
        self.assertIsNone(self.file()["private"])
        self.assertEqual(O.counts(O.public(self.file()), self.clock), (None, None))

    def test_open_quests_of_the_ticked_chapters_only(self):
        s = self.s
        s.quests[self.a]["desc"] = "secret note"
        s.quests[self.a]["tasks"] = [{"text": "secret task", "done": False, "done_at": ""}]
        s.quests[self.b]["deps"] = [self.a]
        s.set_done(self.c, True)
        other = s.add_to_loose("Loose one")
        self.share()
        self.assertNotIn("Bracket drawing", json.dumps(self.file()))     # locked (v0.23.5)
        d = self.inner()
        self.assertEqual(d["name"], "Berk")
        (c,) = d["chapters"]
        self.assertEqual((c["name"], c["done"], c["total"]), (self.chapter_name(), 1, 3))
        by = {q["title"]: q for q in c["quests"]}
        self.assertEqual(set(by), {"Bracket drawing", "Order bolts"})     # done one left out
        self.assertEqual(by["Order bolts"]["state"], "locked")
        self.assertNotIn("secret", json.dumps(d))
        self.assertNotIn(s.quests[other]["title"], json.dumps(d))
        f = self.file()
        self.assertEqual(f["updated"], "%s 09:00" % TODAY.isoformat())
        self.assertEqual(O.updated_text(f, self.clock + datetime.timedelta(days=1)),
                         "yesterday 09:00")

    def test_inbox_cannot_be_shared(self):
        self.assertNotIn(INBOX, [cid for cid, _ in O.shareable(self.s)])
        self.share([INBOX])
        self.assertFalse(self.file()["shares"])

    def test_rewritten_only_when_changed(self):
        calls = []
        real = T.write_overview

        def counting(*a):
            calls.append(1)
            return real(*a)
        T.write_overview = counting
        try:
            self.share()
            self.w.team_publish()
            self.clock += datetime.timedelta(minutes=10)
            self.w.team_publish()
            self.assertEqual(len(calls), 1)
            self.s.quests[self.a]["title"] = "Bracket drawing rev B"
            self.w.team_publish()
            self.assertEqual(len(calls), 2)
        finally:
            T.write_overview = real
        self.assertIn("Bracket drawing rev B", json.dumps(self.inner()))

    def test_published_with_last_seen(self):
        self.w.settings.set("team_share", [self.ch])
        self.w.team_seen()
        pump()
        self.assertEqual(len(self.inner()["chapters"]), 1)

    def test_offline_tries_again_later(self):
        self.w.settings.set("team_folder", os.path.join(self.root, "gone"))
        self.share()
        self.assertTrue(self.w.team_offline)
        self.assertIsNone(self.w.team_published)

    def test_counts_and_lateness_use_the_readers_clock(self):
        self.s.quests[self.a]["due"] = TODAY.isoformat()
        self.s.quests[self.b]["due"] = YESTERDAY.isoformat()
        self.share()
        d = self.inner()
        self.assertEqual(O.counts(d, self.clock), (3, 1))
        tomorrow = self.clock + datetime.timedelta(days=1)
        self.assertEqual(O.counts(d, tomorrow), (3, 2))
        q = next(q for q in d["chapters"][0]["quests"] if q["title"] == "Order bolts")
        self.assertEqual(O.due_text(q, self.clock), "1 day late")

    def test_bad_files_are_ignored(self):
        os.makedirs(os.path.join(self.root, "people", "Ahmet"), exist_ok=True)
        for text in ("not json", '{"chapters": [{"name": 3}]}', '[1, 2]'):
            with open(os.path.join(self.root, "people", "Ahmet", "overview.json"), "w") as f:
                f.write(text)
            ahmet = next(p for p in T.people_overviews(self.root) if p["name"] == "Ahmet")
            self.assertEqual(O.counts(ahmet["overview"], self.clock), (None, None), text)


class TestTeamWindow(ShareCase):
    def test_columns_and_their_quests(self):
        self.s.quests[self.b]["due"] = YESTERDAY.isoformat()
        self.w.team_send([self.c], "Ahmet")
        pump()
        self.share()
        tw = self.a2.open_team()
        pump()
        rows = {tw.list.topLevelItem(i).text(0): [tw.list.topLevelItem(i).text(c)
                                                  for c in range(4)]
                for i in range(tw.list.topLevelItemCount())}
        self.assertEqual(rows["Berk"][1:3], ["1", "0"])     # v0.23.5: only the sent quest
        self.assertEqual(rows["Ahmet  (you)"][1:3], ["", ""])          # shares nothing
        self.assertIn("You share nothing yet", tw.shared.text())
        self.assertFalse(tw.btn_look.isEnabled())
        tw.list.topLevelItem(0).setSelected(True)
        self.assertTrue(tw.btn_look.isEnabled())
        dlg = self.a2.team_open_overview("Berk")
        self.assertFalse(dlg.isModal())
        self.assertEqual(dlg.windowTitle(), "Berk's quests")
        top = dlg.tree.topLevelItem(0)
        self.assertEqual(top.text(0), self.chapter_name())           # no progress (v0.23.5)
        kids = {top.child(i).text(0): top.child(i) for i in range(top.childCount())}
        self.assertEqual(list(kids), ["Write report   (with Ahmet)"])  # personal ones locked
        self.assertEqual(dlg.when.text(),
                         "Quests sent to or from Berk  ·  updated today 09:00  ·  read-only")

    def test_someone_who_shares_nothing(self):
        self.a2.open_team()
        pump()
        dlg = self.a2.team_open_overview("Berk")
        self.assertEqual(dlg.tree.topLevelItemCount(), 0)
        self.assertIn("no open quests sent to or from colleagues", dlg.when.text())

    def test_share_window(self):
        tw = self.w.open_team()
        pump()
        self.assertTrue(tw.btn_share.isEnabled())
        dlg = self.w.team_open_share()
        self.assertFalse(dlg.isModal())
        names = [it.text(0) for it in dlg.items()]
        self.assertNotIn("Inbox", names)
        self.assertEqual(dlg.count.text(), "Nothing shared")
        for it in dlg.items():
            if it.text(0) == self.chapter_name():
                it.setCheckState(0, Qt.CheckState.Checked)
        self.assertEqual(dlg.count.text(), "1 chapter shared")
        dlg.btn_save.click()
        pump()
        self.assertEqual(self.w.settings.get("team_share"), [self.ch])
        self.assertEqual(len(self.inner()["chapters"]), 1)
        self.assertEqual(tw.shared.text(), "You share 1 chapter")

    def test_share_needs_joining(self):
        self.w.settings.set("team_name", "")
        tw = self.w.open_team()
        self.assertFalse(tw.btn_share.isEnabled())


if __name__ == "__main__":
    unittest.main()
