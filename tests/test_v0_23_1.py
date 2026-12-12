"""v0.23.1: send a quest to a teammate; accept or decline; answers go back."""
import datetime
import json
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

from questline import team as T                                   # noqa: E402
from questline import window as W                                 # noqa: E402
from questline.config import INBOX, LOOSE, SCHEMA_VERSION         # noqa: E402
from questline.store import Store, migrate                        # noqa: E402

from test_phase12 import WindowCase, pump, TODAY, at              # noqa: E402

NOW = datetime.datetime(2026, 12, 12, 9, 0)


def quest_msg(title="Check weld drawing", tid="t1", sender="Berk", **extra):
    q = {"title": title, "desc": "see rev B", "category": "Design", "due": "2026-12-20",
         "due_time": "10:00", "importance": 2, "tasks": [{"text": "open file", "done": True},
                                                         {"text": "mark up"}]}
    q.update(extra)
    return {"kind": "quest", "team_id": tid, "from": sender, "to": "Ahmet", "quest": q}


class TestStore(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")
        self.s = Store(self.path)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_v8_file_upgrades(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 8, "chapters": [], "quests": [{"id": "q1", "title": "Old"}]}, f)
        s = Store(self.path)
        q = s.quests["q1"]
        self.assertEqual((q["team_id"], q["from_name"], q["incoming"], q["sent_to"],
                          q["sent_state"], q["sent_at"]), ("", "", False, "", "", ""))
        self.assertTrue(os.path.exists(self.path + ".v8.bak"))
        self.assertEqual(SCHEMA_VERSION, 9)

    def test_bad_team_values_are_repaired(self):
        data = migrate({"version": 9, "chapters": [], "quests": [
            {"id": "a", "title": "A", "incoming": True, "from_name": "Berk"},       # no team id
            {"id": "b", "title": "B", "team_id": "t", "sent_to": "Ahmet", "sent_state": "??"},
            {"id": "c", "title": "C", "team_id": 5}]})
        q = {x["id"]: x for x in data["quests"]}
        self.assertEqual((q["a"]["incoming"], q["a"]["from_name"]), (False, ""))
        self.assertEqual((q["b"]["sent_to"], q["b"]["sent_state"]), ("", ""))
        self.assertEqual(q["c"]["team_id"], "")

    def test_receive(self):
        s = self.s
        qid, how = s.receive_quest(quest_msg())
        q = s.quests[qid]
        self.assertEqual(how, "new")
        self.assertEqual((q["chapter"], q["incoming"], q["from_name"]), (INBOX, True, "Berk"))
        self.assertEqual((q["due"], q["due_time"], q["importance"], q["desc"]),
                         ("2026-12-20", "10:00", 2, "see rev B"))
        self.assertEqual([(t["text"], t["done"]) for t in q["subtasks"]],
                         [("open file", True), ("mark up", False)])
        self.assertIn("Design", [c["name"] for c in s.categories])
        self.assertNotIn(qid, s.next_quests())          # not in the mini window until accepted
        again, how = s.receive_quest(quest_msg(title="Check weld drawing rev C"))
        self.assertEqual((again, how), (qid, "updated"))     # sent again: never doubled
        self.assertEqual(q["title"], "Check weld drawing rev C")
        s.accept(qid)
        self.assertIn(qid, s.next_quests())
        self.assertEqual(s.receive_quest(quest_msg())[1], "old")  # answered: a late copy is ignored

    def test_bad_received_values(self):
        qid, _ = self.s.receive_quest(quest_msg(due="soon", importance=9))
        q = self.s.quests[qid]
        self.assertEqual((q["due"], q["due_time"], q["importance"]), ("", "", 1))

    def test_answers(self):
        s = self.s
        a = s.add_quest(LOOSE, "Mine", 0, 0)
        s.mark_sent(a, "Ahmet", "t1")
        ans = {"kind": "answer", "team_id": "t1", "from": "Ahmet", "state": "accepted"}
        self.assertEqual(s.apply_answer(ans), a)
        self.assertEqual(s.quests[a]["sent_state"], "accepted")
        self.assertIsNone(s.apply_answer(dict(ans, **{"from": "Zeynep"})))   # not theirs
        s.apply_answer(dict(ans, state="done"))
        self.assertTrue(s.quests[a]["done"])
        self.assertIsNone(s.apply_answer(ans))                  # a late "accepted": ignored
        self.assertEqual(s.quests[a]["sent_state"], "done")
        self.assertIsNone(s.apply_answer(dict(ans, team_id="nope")))

    def test_copies_are_yours(self):
        s = self.s
        qid, _ = s.receive_quest(quest_msg())
        new = s.paste_quests(LOOSE, s.copy_quests([qid]), 0, 0)[0]
        q = s.quests[new]
        self.assertEqual((q["team_id"], q["from_name"], q["incoming"]), ("", "", False))

    def test_quick_add_goes_to_loose(self):
        self.assertEqual(self.s.quests[self.s.add_to_loose("Idea")]["chapter"], LOOSE)


class TestMessages(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        T.join(self.root, "Ahmet", "PC-A", "0.23.1", NOW)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def inbox(self):
        return os.path.join(T.person_dir(self.root, "Ahmet"), T.INBOX)

    def test_post_and_take(self):
        res = T.post(self.root, [("Ahmet", quest_msg()), ("Nobody", quest_msg())])
        self.assertEqual(res, ["ok", "nobody"])
        got = T.take_inbox(self.root, "Ahmet")
        self.assertEqual(len(got), 1)
        fname, msg = got[0]
        self.assertEqual(msg["quest"]["title"], "Check weld drawing")
        self.assertFalse([f for f in os.listdir(self.inbox()) if f.endswith(".tmp")])
        self.assertEqual(T.take_inbox(self.root, "Ahmet", [fname]), [])    # handled: deleted
        self.assertEqual(os.listdir(self.inbox()), [])

    def test_bad_and_newer_messages(self):
        with open(os.path.join(self.inbox(), "a.json"), "w") as f:
            f.write("{broken")
        with open(os.path.join(self.inbox(), "b.json"), "w") as f:
            json.dump({"kind": "team_chat", "from": "Zeynep"}, f)        # from a newer Questline
        self.assertEqual(T.take_inbox(self.root, "Ahmet"), [])
        self.assertEqual(sorted(os.listdir(self.inbox())), ["a.json.bad", "b.json"])
        self.assertEqual(T.mail_count(self.root, "Ahmet"), 1)

    def test_offline(self):
        with self.assertRaises(OSError):
            T.sync(os.path.join(self.root, "gone"), "Ahmet", [("Ahmet", quest_msg())], [])

    def test_message_content(self):
        s = Store(os.path.join(self.root, "q.json"))
        a = s.add_quest(LOOSE, "Send me", 0, 0)
        m = T.quest_message(s.quests[a], "t9", "Berk", "Ahmet", NOW)
        self.assertTrue(T.valid_message(m))
        self.assertNotIn("x", m["quest"])                       # nothing about my map
        self.assertTrue(T.valid_message(T.answer_message("t9", "Ahmet", "Berk", "done", "x", NOW)))
        self.assertFalse(T.valid_message({"kind": "answer", "team_id": "t", "from": "A",
                                          "state": "maybe"}))


class TwoCase(WindowCase):
    """Berk (self.w) and Ahmet (self.a2), each with their own Questline, one team folder."""

    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp()
        self.dir2 = tempfile.mkdtemp()
        self.a2 = W.MainWindow(os.path.join(self.dir2, "quests.json"))
        for w, name, pc in ((self.w, "Berk", "PC-B"), (self.a2, "Ahmet", "PC-A")):
            w.timer.stop()
            w.day_timer.stop()
            w.team_auto = False
            w.team.inline = True
            w.team_pc = pc
            w.now_fn = lambda: self.clock
            T.join(self.root, name, pc, "0.23.1", at(TODAY, 8, 0))
            for k, v in (("team_name", name), ("team_folder", self.root), ("team_pc", pc),
                         ("team_asked", True)):
                w.settings.set(k, v)
            w.team_names = ["Ahmet", "Berk"]
        self.a2.store.daily["morning_asked"] = TODAY.isoformat()
        self.clock = at(TODAY, 9, 0)

    def tearDown(self):
        self.a2._quitting = True
        self.a2.close()
        super().tearDown()
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.dir2, ignore_errors=True)

    def send(self, ids=None):
        sent = self.w.team_send(ids or [self.a], "Ahmet")
        pump()
        self.a2.team_sync()
        pump()
        got = [q for q in self.a2.store.quests.values() if q["from_name"] == "Berk"]
        return sent, got

    def mine(self):
        return self.w.store.quests[self.a]


class TestTwo(TwoCase):
    def test_send_and_receive(self):
        sent, got = self.send()
        self.assertEqual(sent, [self.a])
        self.assertEqual((self.mine()["sent_to"], self.mine()["sent_state"]), ("Ahmet", "waiting"))
        self.assertEqual(self.w.settings.get("team_outbox"), [])             # gone out
        self.assertEqual(len(got), 1)
        q = got[0]
        self.assertEqual((q["title"], q["chapter"], q["incoming"]), ("Bracket drawing", INBOX, True))
        self.assertEqual(q["team_id"], self.mine()["team_id"])
        a2 = self.a2
        self.assertIn("New from Berk", a2.statusBar().currentMessage())
        self.assertEqual(a2.rem_win.items[0]["kind"], "team")
        self.assertNotIn(q["id"], a2.store.next_quests())
        a2.open_quest(q["id"])
        pump()
        self.assertTrue(a2.team_box.isVisible())
        self.assertTrue(a2.btn_accept.isVisible())
        self.assertIn("New from Berk", a2.team_line.text())
        a2.team_sync()                                                       # handled: deleted
        self.assertEqual(os.listdir(os.path.join(T.person_dir(self.root, "Ahmet"), T.INBOX)), [])

    def test_accept_then_done(self):
        _, (q,) = self.send()
        a2 = self.a2
        a2.btn_accept.setEnabled(True)
        self.assertTrue(a2.team_accept(q["id"]))
        self.assertFalse(q["incoming"])
        self.assertIn(q["id"], a2.store.next_quests())
        pump()
        self.w.team_sync()
        self.assertEqual(self.mine()["sent_state"], "accepted")
        self.assertIn("Ahmet accepted: Bracket drawing", self.w.statusBar().currentMessage())
        a2.set_done(q["id"], True)
        pump()
        self.w.team_sync()
        self.assertEqual(self.mine()["sent_state"], "done")
        self.assertTrue(self.mine()["done"])                                 # my copy ticks itself

    def test_done_without_accepting(self):
        _, (q,) = self.send()
        self.a2.set_done(q["id"], True)
        pump()
        self.w.team_sync()
        self.assertEqual(self.mine()["sent_state"], "done")

    def test_decline_with_note(self):
        _, (q,) = self.send()
        a2 = self.a2
        a2.settings.get("eggs").clear()
        self.assertTrue(a2.team_decline(q["id"], "no time this week"))
        self.assertNotIn(q["id"], a2.store.quests)
        self.assertEqual(a2.settings.get("eggs").get("deleted", 0), 0)       # not a deletion
        pump()
        self.w.team_sync()
        self.assertEqual(self.mine()["sent_state"], "declined")
        self.assertEqual(self.w.statusBar().currentMessage(),
                         "Ahmet declined: Bracket drawing - no time this week")
        self.assertFalse(self.mine()["done"])

    def test_cancelled_is_only_told(self):
        _, (q,) = self.send()
        self.a2.team_accept(q["id"])
        self.a2.store.cancel_quests([q["id"]], "moved to Q2")
        self.a2.schedule_refresh()
        pump()
        self.w.team_sync()
        self.assertEqual(self.mine()["sent_state"], "cancelled")
        self.assertFalse(self.mine()["cancelled"])                           # you decide yourself

    def test_send_several(self):
        sent, got = self.send([self.a, self.b])
        self.assertEqual(len(sent), 2)
        self.assertEqual(sorted(q["title"] for q in got), ["Bracket drawing", "Order bolts"])
        self.assertEqual(self.w.team_send([self.a], "Ahmet"), [])           # already sent

    def test_offline_outbox_waits(self):
        w = self.w
        away = self.root + "_away"
        os.rename(self.root, away)
        try:
            w.team_send([self.a], "Ahmet")
            pump()
            self.assertTrue(w.team_offline)
            self.assertEqual(len(w.settings.get("team_outbox")), 1)
            on_disk = json.load(open(w.settings.path, encoding="utf-8"))
            self.assertEqual(len(on_disk["team_outbox"]), 1)               # survives a restart
        finally:
            os.rename(away, self.root)
        w.team_sync()
        self.assertFalse(w.team_offline)
        self.assertEqual(w.settings.get("team_outbox"), [])
        self.a2.team_sync()
        self.assertTrue(any(q["from_name"] == "Berk" for q in self.a2.store.quests.values()))

    def test_person_left(self):
        shutil.rmtree(T.person_dir(self.root, "Ahmet"))
        self.w.team_send([self.a], "Ahmet")
        pump()
        self.assertIn("Couldn't send to Ahmet", self.w.statusBar().currentMessage())
        self.assertEqual(self.mine()["sent_to"], "")

    def test_undo_keeps_what_the_team_knows(self):
        _, (q,) = self.send()
        a2 = self.a2
        qid = q["id"]
        a2.undo()                                       # the arrival can't be undone
        self.assertIn(qid, a2.store.quests)
        self.assertTrue(a2.store.quests[qid]["incoming"])
        a2.team_accept(qid)
        a2.undo()                                       # nor the accept (Berk was told)
        self.assertFalse(a2.store.quests[qid]["incoming"])
        self.w.undo()                                   # nor my sending
        self.assertEqual(self.mine()["sent_state"], "waiting")

    def test_undo_never_brings_a_declined_quest_back(self):
        _, (q,) = self.send()
        self.a2.team_decline(q["id"], "")
        self.a2.undo()
        self.assertNotIn(q["id"], self.a2.store.quests)

    def test_send_menu(self):
        w = self.w
        from PySide6.QtWidgets import QMenu
        menu = QMenu()
        acts = {}

        def add(text, fn, parent=menu):
            a = parent.addAction(text)
            acts.setdefault(text, fn)       # "Send to > Ahmet" comes before "Ask ... first"
            return a
        w.send_menu(menu, add, [self.a])
        self.assertIn("Ahmet", acts)
        self.assertNotIn("Berk", acts)                  # not to yourself
        acts["Ahmet"]()
        pump()
        acts.clear()
        menu2 = QMenu()
        w.send_menu(menu2, add, [self.a])
        self.assertEqual([a.text() for a in menu2.actions()][0], "Sent to Ahmet · waiting")

    def test_not_joined_no_send_menu(self):
        from PySide6.QtWidgets import QMenu
        self.w.settings.set("team_name", "")
        menu = QMenu()
        self.w.send_menu(menu, lambda *a, **k: None, [self.a])
        self.assertEqual(menu.actions(), [])

    def test_resend_never_doubles(self):
        self.send()
        mine = self.mine()
        T.post(self.root, [("Ahmet", T.quest_message(mine, mine["team_id"], "Berk", "Ahmet",
                                                     self.clock))])
        self.a2.team_sync()
        got = [q for q in self.a2.store.quests.values() if q["from_name"] == "Berk"]
        self.assertEqual(len(got), 1)

    def test_focus_picker_leaves_them_out(self):
        _, (q,) = self.send()
        from questline.focus_ui import FocusDialog
        dlg = FocusDialog(self.a2.store, self.a2.settings, at(TODAY, 8, 30))
        self.assertFalse(dlg.offered(q["id"]))
        self.a2.team_accept(q["id"])
        self.assertTrue(dlg.offered(q["id"]))
        dlg.deleteLater()


if __name__ == "__main__":
    unittest.main()
