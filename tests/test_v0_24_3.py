"""v0.24.3: Done when / Result boxes (format v10). Done when travels with a sent quest; a
teammate's quest asks before finishing and needs a Result first; the Result comes back."""
import unittest

from base import pump

from questline import team as T
from questline.store import migrate
from questline.search import find
from questline.config import SCHEMA_VERSION

from test_v0_23_1 import TwoCase


class DataTest(unittest.TestCase):
    def test_old_file_gets_empty_boxes(self):
        self.assertGreaterEqual(SCHEMA_VERSION, 10)
        q = migrate({"version": 9, "chapters": [], "quests": [{"id": "q1", "title": "x"}]})["quests"][0]
        self.assertEqual((q["done_when_on"], q["done_when"], q["result"]), (False, "", ""))

    def test_text_opens_the_boxes_and_bad_values_are_cleaned(self):
        q = migrate({"version": 10, "chapters": [], "quests": [
            {"id": "q1", "title": "x", "done_when": "BOM checked", "result": 5}]})["quests"][0]
        self.assertTrue(q["done_when_on"])
        self.assertEqual(q["result"], "")

    def test_messages_carry_done_when_and_result(self):
        q = {"title": "t", "desc": "", "category": "", "due": "", "due_time": "", "importance": 1,
             "subtasks": [], "done_when": "Send the PDF"}
        m = T.quest_message(q, "t1", "Berk", "Ahmet", T.datetime.datetime(2026, 12, 16, 9))
        self.assertEqual(m["quest"]["done_when"], "Send the PDF")
        self.assertTrue(T.valid_message(m))
        a = T.answer_message("t1", "Ahmet", "Berk", "done", "t", T.datetime.datetime(2026, 12, 16),
                             result=" rev C \n ok ")
        self.assertEqual(a["result"], "rev C \n ok")


class DoneWhenTeam(TwoCase):
    def setUp(self):
        super().setUp()
        s = self.w.store
        s.quests[self.a].update(done_when_on=True, done_when="Send the drawing number")
        self.w.commit()
        _, (q,) = self.send()
        self.qid = q["id"]
        self.a2.team_accept(self.qid)
        self.said, self.asked = [], []
        self.a2.team_say = lambda *a: self.said.append(a)
        self.a2.team_ask = lambda *a: self.asked.append(a) or True

    def sync(self):
        for w in (self.a2, self.w, self.a2):
            w.team_sync()
            pump()

    def test_receiver_sees_it_read_only(self):
        q = self.a2.store.quests[self.qid]
        self.assertEqual(q["done_when"], "Send the drawing number")
        self.a2.open_quest(self.qid)
        pump()
        box = self.a2.dw_box
        self.assertTrue(box.body.isVisible())
        self.assertTrue(box.when.isReadOnly())

    def test_no_result_no_finish(self):
        self.assertFalse(self.a2.set_done(self.qid, True))
        self.assertFalse(self.a2.store.quests[self.qid]["done"])
        self.assertEqual(len(self.said), 1)
        self.assertEqual(self.asked, [])

    def test_result_goes_back_with_done(self):
        a2 = self.a2
        a2.open_quest(self.qid)
        pump()
        a2.dw_box.result.setPlainText("DRW-1042 rev C")
        self.assertTrue(a2.set_done(self.qid, True))
        self.assertEqual(len(self.asked), 1)                    # asked first
        self.sync()
        mine = self.w.store.quests[self.a]
        self.assertTrue(mine["done"])
        self.assertEqual(mine["result"], "DRW-1042 rev C")
        self.assertIn("Ahmet: result: DRW-1042 rev C", mine["desc"])
        self.assertEqual(find(self.w.store, "DRW-1042")[0]["id"], self.a)

    def test_no_means_not_finished(self):
        a2 = self.a2
        a2.store.quests[self.qid]["result"] = "done it"
        a2.team_ask = lambda *a: False
        self.assertFalse(a2.set_done(self.qid, True))
        self.assertFalse(a2.store.quests[self.qid]["done"])

    def test_own_quest_is_not_asked(self):
        w = self.w
        w.team_ask = lambda *a: self.fail("asked about my own quest")
        self.assertTrue(w.set_done(self.b, True))

    def test_card_mark(self):
        self.w.refresh_all()
        n = self.w.nodes[self.a]
        self.assertTrue(n.done_when)
        self.assertFalse(n.has_result)


if __name__ == "__main__":
    unittest.main()
