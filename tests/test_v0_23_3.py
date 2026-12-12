"""v0.23.3: your quest waits for the one you sent."""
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

from test_phase12 import pump                                     # noqa: E402
from test_v0_23_1 import TwoCase                                  # noqa: E402


class WaitCase(TwoCase):
    """Berk's chapter: a -> b -> c (b waits for a, c waits for b). a goes to Ahmet."""

    def setUp(self):
        super().setUp()
        s = self.s
        s.quests[self.b]["deps"] = [self.a]
        s.quests[self.c]["deps"] = [self.b]
        self.w.commit()
        self.asked = []
        self.answer = True
        self.w.team_confirm = lambda text: (self.asked.append(text), self.answer)[1]

    def theirs(self):
        return [q for q in self.a2.store.quests.values() if q["from_name"] == "Berk"]

    def menu_texts(self, qid):
        menu = QMenu()
        acts = {}

        def add(text, fn, parent=menu):
            a = parent.addAction(text)
            acts[(parent.title(), text)] = fn
            return a
        self.w.send_menu(menu, add, [qid])
        return acts


class TestHeldBy(WaitCase):
    def test_locked_by_a_teammate_shows_who(self):
        w, s = self.w, self.s
        self.assertEqual(s.held_by(self.b), [])                 # a is mine: just locked
        self.send()
        self.assertEqual(s.held_by(self.b), ["Ahmet"])
        self.assertEqual(s.held_by(self.c), [])                 # c waits for b, which is mine
        w.refresh_all()
        self.assertEqual(w.nodes[self.b].held, "Waits for Ahmet")
        self.assertEqual(w.nodes[self.c].held, "")
        w.open_quest(self.b)
        pump()
        self.assertIn("WAITS FOR AHMET", w.tag.text())
        self.assertIn("· with Ahmet", w.link_line(self.a, s.quests[self.b]["chapter"]))
        menu = QMenu()
        w.quest_menu(menu, lambda text, fn, parent=menu: parent.addAction(text), self.b)
        self.assertEqual(menu.actions()[0].text(), "Locked: waits for Ahmet")

    def test_mixed_blockers_are_just_locked(self):
        s = self.s
        self.send()
        extra = s.add_quest(self.ch, "Mine too", 0, 300)
        s.quests[self.b]["deps"].append(extra)
        self.assertEqual(s.held_by(self.b), [])

    def test_card_redraws_when_sent(self):
        w = self.w
        w.refresh_all()
        self.assertEqual(w.nodes[self.b].held, "")
        self.send()
        w.refresh_all()
        self.assertEqual(w.nodes[self.b].held, "Waits for Ahmet")


class TestAnswers(WaitCase):
    def test_done_unlocks_and_says_so(self):
        self.send()
        (q,) = self.theirs()
        self.a2.team_accept(q["id"])
        self.a2.set_done(q["id"], True)
        pump()
        self.w.team_sync()
        self.assertEqual(self.s.status(self.b), "available")
        self.assertEqual(self.w.statusBar().currentMessage(),
                         "Ahmet finished: Bracket drawing → unlocked: Order bolts")

    def test_decline_says_what_waits(self):
        self.send()
        (q,) = self.theirs()
        self.a2.team_decline(q["id"], "not my area")
        pump()
        self.w.team_sync()
        self.assertEqual(self.w.statusBar().currentMessage(),
                         "Ahmet declined: Bracket drawing - not my area (Order bolts waits for it)")
        self.assertEqual(self.s.status(self.b), "locked")


class TestFinishYourself(WaitCase):
    def test_asks_first(self):
        w = self.w
        self.send()
        self.answer = False
        w.set_done(self.a, True)
        self.assertFalse(self.s.quests[self.a]["done"])
        self.assertIn("Ahmet still has “Bracket drawing” (waiting)", self.asked[0])
        self.answer = True
        w.set_done(self.a, True)
        self.assertTrue(self.s.quests[self.a]["done"])

    def test_bulk_asks_once(self):
        w = self.w
        self.send([self.a, self.c])
        self.answer = False
        w.complete_or_reopen([self.a, self.c])
        self.assertEqual(len(self.asked), 1)
        self.assertIn("2 of these quests", self.asked[0])
        self.assertFalse(self.s.quests[self.a]["done"])

    def test_no_question_for_your_own(self):
        self.w.set_done(self.a, True)
        self.assertEqual(self.asked, [])
        self.assertTrue(self.s.quests[self.a]["done"])


class TestAskFirst(WaitCase):
    def test_ask_a_teammate_first(self):
        w, s = self.w, self.s
        w.ask = lambda *a, **k: "Measure the flange"
        new = w.team_ask_first(self.c, "Ahmet")
        pump()
        q = s.quests[new]
        self.assertEqual((q["title"], q["sent_to"], q["sent_state"]),
                         ("Measure the flange", "Ahmet", "waiting"))
        self.assertIn(new, s.quests[self.c]["deps"])
        self.assertEqual(q["chapter"], s.quests[self.c]["chapter"])
        self.assertEqual(s.held_by(self.c), [])                 # c also waits for b (mine)
        self.assertIn("waits for it", w.statusBar().currentMessage())
        self.a2.team_sync()
        self.assertEqual([x["title"] for x in self.theirs()], ["Measure the flange"])
        (t,) = self.theirs()
        self.a2.set_done(t["id"], True)
        pump()
        w.team_sync()
        self.assertTrue(s.quests[new]["done"])

    def test_cancelled_typing(self):
        self.w.ask = lambda *a, **k: None
        n = len(self.s.quests)
        self.assertIsNone(self.w.team_ask_first(self.c, "Ahmet"))
        self.assertEqual(len(self.s.quests), n)

    def test_menu(self):
        acts = self.menu_texts(self.c)
        self.assertIn(("Ask a teammate first", "Ahmet"), acts)
        self.assertNotIn(("Ask a teammate first", "Berk"), acts)
        self.s.set_done(self.c, True)
        self.assertNotIn(("Ask a teammate first", "Ahmet"), self.menu_texts(self.c))

    def test_menu_on_a_quest_already_sent(self):
        self.send()
        acts = self.menu_texts(self.a)
        self.assertIn(("Ask a teammate first", "Ahmet"), acts)
        self.assertNotIn(("Send to", "Ahmet"), acts)


if __name__ == "__main__":
    unittest.main()
