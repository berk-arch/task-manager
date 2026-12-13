"""v0.23.8: a one-line team message to everyone."""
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

from PySide6.QtWidgets import QApplication                        # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import team as T                                   # noqa: E402
from questline.settings import Settings                           # noqa: E402

from test_phase12 import pump, TODAY, at                          # noqa: E402
from test_v0_23_1 import TwoCase                                  # noqa: E402

NOW = datetime.datetime(2026, 12, 13, 9, 12)


def inbox(root, name):
    return os.listdir(os.path.join(T.person_dir(root, name), T.INBOX))


class TestMessage(unittest.TestCase):
    def test_one_line_and_cut(self):
        m = T.team_message("Berk", "  Meeting\nmoved   to 14:00 ", NOW)
        self.assertEqual(m["text"], "Meeting moved to 14:00")
        self.assertEqual(m["to"], T.EVERYONE)
        self.assertTrue(T.valid_message(m))
        self.assertEqual(len(T.team_message("Berk", "x" * 500, NOW)["text"]), T.TEAM_MSG_MAX)
        self.assertFalse(T.valid_message(dict(m, text=" ")))

    def test_settings_keep_only_good_rows(self):
        import tempfile
        import json
        d = tempfile.mkdtemp()
        p = os.path.join(d, "settings.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"team_messages": [["a", "b", "c"], ["bad"], 5] + [["a", "b", "c"]] * 20},
                      f)
        s = Settings(p)
        self.assertEqual(len(s.get("team_messages")), 10)
        self.assertEqual(s.get("team_messages")[0], ["a", "b", "c"])


class TestEveryone(TwoCase):
    def setUp(self):
        super().setUp()
        T.join(self.root, "Ayse", "PC-C", "0.23.8", at(TODAY, 8, 0))

    def test_goes_to_everyone_but_me(self):
        w, a2 = self.w, self.a2
        self.assertTrue(w.team_broadcast("Meeting moved to 14:00"))
        pump()
        self.assertEqual(w.settings.get("team_outbox"), [])          # gone out
        self.assertEqual(len(inbox(self.root, "Ahmet")), 1)
        self.assertEqual(len(inbox(self.root, "Ayse")), 1)            # joined after: gets it
        self.assertEqual(inbox(self.root, "Berk"), [])
        a2.team_sync()
        pump()
        self.assertIn("Team, Berk: Meeting moved to 14:00", a2.statusBar().currentMessage())
        item = a2.rem_win.items[0]
        self.assertEqual((item["kind"], item["qid"]), ("team", None))
        a2.rem_win.prune()                                            # no quest: still kept
        self.assertEqual(a2.rem_win.count(), 1)
        self.assertEqual(a2.settings.get("team_messages")[0][1:], ["Berk", "Meeting moved to 14:00"])

    def test_team_window_lists_them(self):
        w, a2 = self.w, self.a2
        win = a2.open_team()
        pump()
        self.assertEqual(win.messages.item(0).text(), "No team messages yet.")
        self.assertTrue(win.btn_message.isEnabled())
        w.team_broadcast("Server down until noon")
        pump()
        a2.team_sync()
        pump()
        self.assertEqual(win.messages.item(0).text(), "Today 09:00, Berk: Server down until noon")
        a2.team_broadcast("Thanks")
        self.assertEqual(win.messages.item(0).text(), "Today 09:00, You: Thanks")
        self.clock = at(TODAY, 9, 0) + datetime.timedelta(days=1)
        self.assertEqual(a2.team_message_rows()[0][0], "Yesterday 09:00")

    def test_keeps_last_ten(self):
        w = self.w
        for i in range(12):
            w.team_broadcast("m%d" % i)
        msgs = w.settings.get("team_messages")
        self.assertEqual(len(msgs), 10)
        self.assertEqual(msgs[0][2], "m11")

    def test_empty_sends_nothing(self):
        w = self.w
        w.ask = lambda *a, **k: None
        self.assertFalse(w.team_broadcast())
        self.assertFalse(w.team_broadcast("   "))
        self.assertEqual(w.team_outbox(), [])

    def test_offline_waits_in_the_outbox(self):
        w = self.w
        w.settings.set("team_folder", os.path.join(self.root, "nowhere"))
        w.team_broadcast("Later")
        pump()
        self.assertEqual(len(w.team_outbox()), 1)
        w.settings.set("team_folder", self.root)
        w.team_sync()
        pump()
        self.assertEqual(w.team_outbox(), [])
        self.assertEqual(len(inbox(self.root, "Ahmet")), 1)

    def test_not_joined(self):
        w = self.w
        w.settings.set("team_name", "")
        self.assertFalse(w.team_broadcast("hi"))


if __name__ == "__main__":
    unittest.main()
