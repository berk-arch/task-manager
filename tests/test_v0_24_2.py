"""v0.24.2: take back a sent quest at any time (right-click / panel); after Accept their copy is
cancelled with "Taken back by ..."."""
import unittest

from base import pump

from test_v0_23_7 import HelpCase
from test_v0_23_1 import TwoCase


class TakeBackWaiting(TwoCase):
    def test_not_answered_leaves_their_inbox(self):
        w, a2 = self.w, self.a2
        _, (q,) = self.send()
        w.team_ask = lambda *a: True
        self.assertEqual(w.team_take_back_ask([self.a]), [self.a])
        self.assertEqual(self.mine()["sent_to"], "")
        for x in (w, a2):                       # Berk's outbox goes out, Ahmet reads it
            x.team_sync()
            pump()
        self.assertNotIn(q["id"], a2.store.quests)

    def test_no_means_nothing_happens(self):
        self.send()
        self.w.team_ask = lambda *a: False
        self.assertEqual(self.w.team_take_back_ask([self.a]), [])
        self.assertEqual(self.mine()["sent_state"], "waiting")


class TakeBackAccepted(HelpCase):
    def take_back(self):
        self.w.team_ask = lambda *a: True
        self.assertEqual(self.w.team_take_back_ask([self.a]), [self.a])
        self.sync()
        return self.a2.store.quests[self.theirs["id"]]

    def test_menu_and_panel_offer_it(self):
        self.assertIn("Take back from Ahmet...", self.menu_texts(self.w, self.a))
        self.w.open_quest(self.a)
        pump()
        self.assertTrue(self.w.btn_take_back.isVisible())

    def test_their_copy_is_cancelled_quietly(self):
        theirs = self.take_back()
        self.assertTrue(theirs["cancelled"])
        self.assertEqual(theirs["cancel_note"], "Taken back by Berk")
        self.assertIn("Berk: took it back", theirs["desc"])
        mine = self.mine()
        self.assertEqual((mine["sent_to"], mine["sent_state"]), ("", ""))
        self.assertFalse(mine["cancelled"])                     # nothing came back to undo it
        self.assertFalse(self.w.team_can_take_back(self.a))

    def test_undo_keeps_their_copy_cancelled(self):
        theirs = self.take_back()
        a2 = self.a2
        a2.undo()
        pump()
        self.assertTrue(a2.store.quests[theirs["id"]]["cancelled"])

    def test_done_quest_cannot_be_taken_back(self):
        self.a2.store.set_done(self.theirs["id"], True)
        self.a2.commit()
        self.sync()
        self.assertFalse(self.w.team_can_take_back(self.a))


if __name__ == "__main__":
    unittest.main()
