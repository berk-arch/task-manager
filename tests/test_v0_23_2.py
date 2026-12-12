"""v0.23.2: sent quests on the map, hiding them, and the morning "No answer yet" list."""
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

from PySide6.QtCore import Qt                                     # noqa: E402
from PySide6.QtWidgets import QApplication                        # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import team as T                                   # noqa: E402
from questline.focus_ui import FocusDialog                        # noqa: E402
from questline.mini import MiniRow                                # noqa: E402
from questline.store import sent_away                             # noqa: E402

from test_phase12 import pump, TODAY, at                          # noqa: E402
from test_v0_23_1 import TwoCase                                  # noqa: E402

DAY = datetime.timedelta(days=1)
YESTERDAY = TODAY - DAY


class SentCase(TwoCase):
    def sent_yesterday(self, ids=None):
        """Send, then pretend it went out yesterday at 14:20."""
        sent, got = self.send(ids)
        for qid in sent:
            self.w.store.quests[qid]["sent_at"] = at(YESTERDAY, 14, 20).isoformat()
        self.w.commit()
        return sent, got


class TestLook(SentCase):
    def test_card_shows_who_and_state(self):
        w = self.w
        self.send()
        w.refresh_all()
        node = w.nodes[self.a]
        self.assertEqual(node.sent, "→ Ahmet · waiting")
        self.assertEqual(w.nodes[self.b].sent, "")
        q = [q for q in self.a2.store.quests.values() if q["from_name"]][0]
        self.a2.team_accept(q["id"])
        pump()
        w.team_sync()
        w.refresh_all()
        self.assertEqual(w.nodes[self.a].sent, "→ Ahmet · accepted")
        self.a2.set_done(q["id"], True)
        pump()
        w.team_sync()
        w.refresh_all()
        self.assertEqual(w.nodes[self.a].sent, "")          # done: the normal done card
        self.assertEqual(w.nodes[self.a].status, "done")

    def test_sent_away(self):
        self.assertFalse(sent_away({"sent_to": "", "sent_state": ""}))
        for state, away in (("waiting", True), ("accepted", True), ("declined", False),
                            ("done", False), ("cancelled", False)):
            self.assertEqual(sent_away({"sent_to": "A", "sent_state": state}), away, state)


class TestHide(SentCase):
    def titles(self):
        return [self.w.store.quests[r.qid]["title"] for r in self.w.mini.rows
                if isinstance(r, MiniRow)]

    def test_mini_hide_sent(self):
        w = self.w
        self.send()
        w.toggle_mini()
        pump()
        self.assertIn("Bracket drawing", self.titles())
        w.mini.hide_sent.setChecked(True)
        pump()
        self.assertNotIn("Bracket drawing", self.titles())
        self.assertIn("1 hidden", w.mini.count.text())
        self.assertTrue(w.settings.get("mini_hide_sent"))

    def test_focus_leaves_them_out_unless_show_sent(self):
        self.send()
        dlg = FocusDialog(self.w.store, self.w.settings, at(TODAY, 8, 30))
        self.assertFalse(dlg.show_sent.isHidden())
        self.assertFalse(dlg.offered(self.a))
        self.assertTrue(dlg.offered(self.b))
        dlg.show_sent.setChecked(True)
        self.assertTrue(dlg.offered(self.a))
        dlg.deleteLater()

    def test_show_sent_hidden_without_sent_quests(self):
        dlg = FocusDialog(self.w.store, self.w.settings, at(TODAY, 8, 30))
        self.assertTrue(dlg.show_sent.isHidden())
        dlg.deleteLater()


class TestNoAnswer(SentCase):
    def test_which_quests(self):
        w = self.w
        self.send([self.a, self.b])
        self.assertEqual(w.team_noanswer_ids(), [])                   # sent today
        w.store.quests[self.a]["sent_at"] = at(YESTERDAY, 14, 20).isoformat()
        self.assertEqual(w.team_noanswer_ids(), [self.a])
        w.store.quests[self.a]["sent_state"] = "accepted"
        self.assertEqual(w.team_noanswer_ids(), [])

    def test_morning_after_10(self):
        w = self.w
        self.sent_yesterday()
        self.clock = at(TODAY, 11, 0)
        dlg = w.team_morning()
        self.assertIsNotNone(dlg)
        self.assertFalse(dlg.isModal())
        it = dlg.list.topLevelItem(0)
        self.assertEqual((it.text(0), it.text(1), it.text(2)),
                         ("Bracket drawing", "Ahmet", "yesterday 14:20"))
        self.assertEqual(dlg.ticked(), [self.a])
        dlg.close()
        pump()
        self.assertIsNone(w.team_morning())                         # once a day
        self.assertEqual(w.team_noanswer_ids(), [self.a])           # still there tomorrow

    def test_waits_for_the_morning_window(self):
        w = self.w
        self.sent_yesterday()
        w.store.daily["morning_asked"] = ""
        self.clock = at(TODAY, 7, 30)                               # it may still open today
        self.assertIsNone(w.team_morning())
        self.clock = at(TODAY, 8, 40)                               # it is due right now
        self.assertIsNone(w.team_morning())
        focus = w.open_focus(self.clock)
        self.assertIsNone(w.team_morning())                         # it is open
        focus.reject()
        pump()
        self.assertIsNotNone(w.noanswer_dlg)                        # right after it closed

    def test_morning_window_off(self):
        w = self.w
        self.sent_yesterday()
        w.settings.set("focus_on", False)
        w.store.daily["morning_asked"] = ""
        self.clock = at(TODAY, 7, 30)
        self.assertIsNotNone(w.team_morning())

    def test_check_day_opens_it(self):
        w = self.w
        self.sent_yesterday()
        w.check_day(at(TODAY, 11, 0))
        self.assertIsNotNone(w.noanswer_dlg)

    def test_send_again_replaces_never_doubles(self):
        w = self.w
        self.sent_yesterday()
        self.clock = at(TODAY, 11, 0)
        w.store.quests[self.a]["title"] = "Bracket drawing rev B"
        dlg = w.team_morning()
        dlg.btn_again.click()
        pump()
        self.assertIsNone(w.noanswer_dlg)                           # none left: closed
        self.assertEqual(w.store.quests[self.a]["sent_at"][:10], TODAY.isoformat())
        self.assertEqual(w.store.quests[self.a]["sent_state"], "waiting")
        self.a2.team_sync()
        got = [q for q in self.a2.store.quests.values() if q["from_name"] == "Berk"]
        self.assertEqual([q["title"] for q in got], ["Bracket drawing rev B"])

    def test_send_again_only_ticked(self):
        w = self.w
        self.sent_yesterday([self.a, self.b])
        self.clock = at(TODAY, 11, 0)
        dlg = w.team_morning()
        dlg.list.topLevelItem(1).setCheckState(0, Qt.CheckState.Unchecked)
        w.team_send_again(dlg.ticked(), dlg)
        self.assertIsNotNone(w.noanswer_dlg)                        # one still left
        self.assertEqual(dlg.list.topLevelItemCount(), 1)
        dlg.close()

    def test_cancel_sending(self):
        w = self.w
        _, (q,) = self.sent_yesterday()
        self.clock = at(TODAY, 11, 0)
        dlg = w.team_morning()
        dlg.btn_cancel_send.click()
        pump()
        mine = w.store.quests[self.a]
        self.assertEqual((mine["sent_to"], mine["sent_state"], mine["team_id"]), ("", "", ""))
        self.a2.team_sync()
        self.assertNotIn(q["id"], self.a2.store.quests)            # gone from their Inbox
        self.assertIn("Berk took back: Bracket drawing", self.a2.statusBar().currentMessage())
        w.undo()                                                    # can't be undone
        self.assertEqual(w.store.quests[self.a]["sent_to"], "")
        self.a2.undo()
        self.assertNotIn(q["id"], self.a2.store.quests)
        self.assertEqual(w.team_send([self.a], "Ahmet"), [self.a])  # can be sent again later

    def test_taken_back_after_accepting_stays(self):
        _, (q,) = self.send()
        self.a2.team_accept(q["id"])
        line, qid = self.a2.team_apply(T.withdraw_message(q["team_id"], "Berk", "Ahmet",
                                                          q["title"], self.clock))
        self.assertIn("it stays yours", line)
        self.assertIn(q["id"], self.a2.store.quests)

    def test_withdraw_from_someone_else_is_ignored(self):
        _, (q,) = self.send()
        line, _ = self.a2.team_apply(T.withdraw_message(q["team_id"], "Zeynep", "Ahmet",
                                                        q["title"], self.clock))
        self.assertIsNone(line)
        self.assertIn(q["id"], self.a2.store.quests)

    def test_message_kinds(self):
        self.assertTrue(T.valid_message(T.withdraw_message("t", "Berk", "Ahmet", "x", self.clock)))


if __name__ == "__main__":
    unittest.main()
