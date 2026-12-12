"""v0.23.7: send back / ask for help, with a note."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from PySide6.QtWidgets import QApplication, QMenu                 # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline import team as T                                   # noqa: E402
import datetime                                                   # noqa: E402

from questline.store import SENT_STATES, migrate                  # noqa: E402

from test_phase12 import pump                                     # noqa: E402
from test_v0_23_1 import TwoCase                                  # noqa: E402

NOW = datetime.datetime(2026, 12, 12, 9, 0)


class HelpCase(TwoCase):
    """Berk sends quest a to Ahmet; Ahmet accepts it."""

    def setUp(self):
        super().setUp()
        _, (q,) = self.send()
        self.theirs = q
        self.a2.team_accept(q["id"])
        self.sync()

    def sync(self):
        """Both mailboxes once: Ahmet's outbox goes out, Berk reads, Berk's goes out, Ahmet
        reads."""
        for w in (self.a2, self.w, self.a2):
            w.team_sync()
            pump()

    def menu_texts(self, w, qid):
        menu = QMenu()
        w.send_menu(menu, lambda text, fn, parent=menu: parent.addAction(text), [qid])
        return [a.text() for a in menu.actions()]


class TestMessages(unittest.TestCase):
    def test_note_and_returned_are_valid(self):
        n = T.note_message("t1", "Ahmet", "Berk", "Weld", "  which   revision? ", NOW)
        self.assertEqual(n["text"], "which revision?")
        self.assertTrue(T.valid_message(n))
        self.assertFalse(T.valid_message(dict(n, text="  ")))
        self.assertIn("note", T.KINDS)
        a = T.answer_message("t1", "Ahmet", "Berk", "returned", "Weld", NOW, "no time")
        self.assertTrue(T.valid_message(a))

    def test_returned_state_survives_loading(self):
        self.assertIn("returned", SENT_STATES)
        data = {"version": 9, "chapters": [], "quests": [
            {"id": "q1", "title": "x", "team_id": "t", "sent_to": "Ahmet",
             "sent_state": "returned"}]}
        q = migrate(data)["quests"][0]
        self.assertEqual((q["sent_to"], q["sent_state"]), ("Ahmet", "returned"))


class TestAskForHelp(HelpCase):
    def test_ask_and_reply(self):
        w, a2, q = self.w, self.a2, self.theirs
        self.assertTrue(a2.team_write(q["id"], "Which revision?"))
        self.assertIn("Ahmet: Which revision?", q["desc"])       # on my own copy too
        self.sync()
        mine = self.mine()
        self.assertIn("Ahmet: Which revision?", mine["desc"])
        self.assertIn("Ahmet asks: Bracket drawing - Which revision?",
                      w.statusBar().currentMessage())
        self.assertEqual(mine["sent_state"], "accepted")          # the quest stays with Ahmet
        self.assertTrue(w.team_write(self.a, "Rev C"))
        self.sync()
        self.assertTrue(q["desc"].rstrip().endswith("Berk: Rev C"))
        self.assertIn("Berk replied: Bracket drawing - Rev C", a2.statusBar().currentMessage())
        self.assertIn(q["id"], a2.store.quests)                   # still Ahmet's

    def test_note_line_has_date_and_time(self):
        self.a2.team_write(self.theirs["id"], "Help")
        stamp = "%d %s 09:00, Ahmet: Help" % (self.clock.day, self.clock.strftime("%b"))
        self.assertIn(stamp, self.theirs["desc"])

    def test_empty_note_sends_nothing(self):
        a2 = self.a2
        a2.ask = lambda *a, **k: None                              # pressed Cancel
        self.assertFalse(a2.team_write(self.theirs["id"]))
        self.assertEqual(a2.team_outbox(), [])

    def test_ask_before_accepting(self):
        w = self.w
        other = w.store.add_quest(self.ch, "Second", 0, 400)
        _, got = self.send([other])
        new = [g for g in got if g["title"] == "Second"][0]
        self.assertTrue(new["incoming"])
        self.assertTrue(self.a2.team_write(new["id"], "What's this for?"))
        self.assertFalse(self.a2.team_can_send_back(new["id"]))   # Decline is for that

    def test_menu_and_panel(self):
        w, a2, q = self.w, self.a2, self.theirs
        self.assertIn("Ask Berk for help...", self.menu_texts(a2, q["id"]))
        self.assertIn("Send back to Berk...", self.menu_texts(a2, q["id"]))
        self.assertIn("Reply to Ahmet...", self.menu_texts(w, self.a))
        a2.open_quest(q["id"])
        pump()
        self.assertTrue(a2.team_talk.isVisible())
        self.assertEqual(a2.btn_team_write.text(), "Ask for help...")
        self.assertIn("Berk", a2.btn_team_write.toolTip())
        self.assertTrue(a2.btn_send_back.isVisible())
        w.open_quest(self.a)
        pump()
        self.assertEqual(w.btn_team_write.text(), "Reply...")
        self.assertFalse(w.btn_send_back.isVisible())

    def test_nothing_to_write_on_a_finished_quest(self):
        a2, q = self.a2, self.theirs
        a2.store.set_done(q["id"], True)
        self.assertEqual(a2.team_partner(q["id"]), "")
        self.assertNotIn("Send back to Berk...", self.menu_texts(a2, q["id"]))

    def test_undo_keeps_the_note(self):
        w = self.w
        self.a2.team_write(self.theirs["id"], "Which revision?")
        self.sync()
        self.assertIn("Which revision?", self.mine()["desc"])
        w.undo()
        self.assertIn("Which revision?", self.mine()["desc"])

    def test_a_note_from_someone_else_is_ignored(self):
        w = self.w
        tid = self.mine()["team_id"]
        line, qid = w.team_apply(T.note_message(tid, "Ayse", "Berk", "x", "hi", self.clock))
        self.assertEqual((line, qid), (None, None))
        self.assertNotIn("hi", self.mine()["desc"])


class TestSendBack(HelpCase):
    def test_send_back(self):
        w, a2, q = self.w, self.a2, self.theirs
        self.assertTrue(a2.team_send_back(q["id"], "supplier hasn't replied"))
        self.assertNotIn(q["id"], a2.store.quests)                # leaves Ahmet's map
        self.sync()
        mine = self.mine()
        self.assertEqual(mine["sent_state"], "returned")
        self.assertIn("Ahmet sent back: Bracket drawing - supplier hasn't replied",
                      w.statusBar().currentMessage())
        self.assertIn("Ahmet: sent it back: supplier hasn't replied", mine["desc"])
        w.refresh_all()
        self.assertEqual(w.nodes[self.a].sent, "↩ sent back by Ahmet")
        w.open_quest(self.a)
        pump()
        self.assertIn("Sent back by Ahmet", w.team_line.text())
        self.assertFalse(w.team_talk.isVisible())
        self.assertTrue(w.team_can_send(self.a))                  # it can go out again

    def test_what_waits_for_it_is_named(self):
        w, s = self.w, self.s
        s.quests[self.b]["deps"] = [self.a]
        w.commit()
        self.a2.team_send_back(self.theirs["id"], "no time")
        self.sync()
        self.assertIn("waits for it", w.statusBar().currentMessage())
        self.assertEqual(s.status(self.b), "locked")
        self.assertEqual(s.held_by(self.b), [])                   # it's mine again

    def test_late_accept_does_not_undo_returned(self):
        w = self.w
        self.a2.team_send_back(self.theirs["id"], "")
        self.sync()
        tid = self.mine()["team_id"]
        w.team_apply(T.answer_message(tid, "Ahmet", "Berk", "accepted", "x", self.clock))
        self.assertEqual(self.mine()["sent_state"], "returned")

    def test_undo_never_brings_it_back(self):
        a2, q = self.a2, self.theirs
        a2.team_send_back(q["id"], "no")
        pump()
        a2.undo()
        self.assertFalse([x for x in a2.store.quests.values() if x["from_name"] == "Berk"])

    def test_cancel_in_the_note_box_keeps_it(self):
        a2, q = self.a2, self.theirs
        from questline import window_team_mail as M
        old = M.QInputDialog.getText
        M.QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))
        try:
            self.assertFalse(a2.team_send_back(q["id"]))
        finally:
            M.QInputDialog.getText = old
        self.assertIn(q["id"], a2.store.quests)


if __name__ == "__main__":
    unittest.main()
