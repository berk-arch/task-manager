"""Tests for the data layer. Standard library only, so they also run on the work PC:

    python -m unittest discover -s tests          (from the project folder)
"""
import os
import sys
import json
import shutil
import tempfile
import datetime
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from questline.config import SCHEMA_VERSION, INBOX, LOOSE        # noqa: E402
from questline.store import Store, History, migrate, NewerFormatError  # noqa: E402


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "quests.json")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, data):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f) if not isinstance(data, str) else f.write(data)

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def empty_store(self):
        s = Store(self.path)            # no file -> sample data
        s.quests.clear()
        s.chapters = [c for c in s.chapters if c.get("special")]
        self.ch = s.add_chapter("Work")
        return s


class TestFileHandling(TempDirCase):
    def test_new_file_gets_sample_and_roundtrips(self):
        s = Store(self.path)
        self.assertTrue(s.quests)
        s.save()
        s2 = Store(self.path)
        self.assertEqual(s.snapshot(), s2.snapshot())
        self.assertTrue(os.path.exists(self.path + ".bak"))

    def test_v1_file_is_migrated_and_original_kept(self):
        self.write({"chapters": [{"id": "start", "name": "Start", "special": False}],
                    "quests": [{"id": "a", "chapter": "start", "title": "A", "desc": "", "kind": "main",
                                "done": True, "x": 0, "y": 0, "deps": ["ghost"], "subtasks": []}]})
        s = Store(self.path)
        q = s.quests["a"]
        self.assertEqual(q["deps"], [])                 # dangling link removed
        self.assertEqual(q["category"], "")
        self.assertFalse(q["waiting"])
        self.assertIn("created", q)
        self.assertTrue(s.categories)
        self.assertIsNotNone(s.chapter(INBOX))
        self.assertIsNotNone(s.chapter(LOOSE))
        self.assertTrue(os.path.exists(self.path + ".v1.bak"))
        self.assertEqual(s.to_dict()["version"], SCHEMA_VERSION)

    def test_real_v1_data_from_archive(self):
        src = os.path.join(os.path.dirname(HERE), "archive", "quests_before_v0.3.json")
        if not os.path.exists(src):
            self.skipTest("archive file not present")
        shutil.copyfile(src, self.path)
        s = Store(self.path)
        self.assertEqual(len(s.quests), 12)
        self.assertEqual(s.load_warning, "")

    def test_broken_file_is_set_aside_not_overwritten(self):
        self.write("{ this is not json")
        s = Store(self.path)
        self.assertIn("could not be read", s.load_warning)
        self.assertFalse(os.path.exists(self.path))
        broken = [f for f in os.listdir(self.dir) if ".broken-" in f]
        self.assertEqual(len(broken), 1)

    def test_newer_format_is_refused_and_untouched(self):
        self.write({"version": SCHEMA_VERSION + 1, "chapters": [], "quests": []})
        before = self.read()
        with self.assertRaises(NewerFormatError):
            Store(self.path)
        self.assertEqual(self.read(), before)

    @unittest.skipUnless(os.name == "nt", "file locking on rename is Windows behaviour")
    def test_save_retries_while_file_is_briefly_locked(self):
        s = Store(self.path)
        s.save()
        holder = open(self.path, "r", encoding="utf-8")     # like antivirus peeking at the file
        calls = []

        def fake_sleep(sec):
            calls.append(sec)
            if len(calls) == 2:
                holder.close()                              # the other program lets go
        s.add_to_inbox("saved despite the lock")
        s.save(_sleep=fake_sleep)
        self.assertEqual(len(calls), 2)
        self.assertIn("saved despite the lock", self.read())

    @unittest.skipUnless(os.name == "nt", "file locking on rename is Windows behaviour")
    def test_save_gives_up_if_lock_stays(self):
        s = Store(self.path)
        s.save()
        with open(self.path, "r", encoding="utf-8"):
            with self.assertRaises(PermissionError):
                s.save(_sleep=lambda sec: None)

    def test_quest_in_unknown_chapter_goes_to_loose(self):
        d = migrate({"chapters": [], "quests": [{"id": "x", "chapter": "nope", "title": "X"}]})
        self.assertEqual(d["quests"][0]["chapter"], LOOSE)


class TestRules(TempDirCase):
    def test_unlocking(self):
        s = self.empty_store()
        a = s.add_quest(self.ch, "A", 0, 0)
        b = s.add_next(a, "B")
        side = s.add_side(b, "S")
        self.assertEqual(s.status(a), "available")
        self.assertEqual(s.status(b), "locked")
        self.assertEqual(s.status(side), "locked")      # parent locked -> side locked
        s.set_done(a, True)
        self.assertTrue(s.quests[a]["done_at"])
        self.assertEqual(s.status(b), "available")
        self.assertEqual(s.status(side), "available")
        s.set_done(a, False)
        self.assertEqual(s.quests[a]["done_at"], "")

    def test_side_quest_does_not_block(self):
        s = self.empty_store()
        a = s.add_quest(self.ch, "A", 0, 0)
        side = s.add_side(a, "S")
        b = s.add_quest(self.ch, "B", 400, 0, [a, side])
        s.set_done(a, True)
        self.assertEqual(s.status(b), "available")

    def test_insert_between(self):
        s = self.empty_store()
        a = s.add_quest(self.ch, "A", 0, 0)
        b = s.add_next(a, "B")
        n = s.insert_between(a, b, "N")
        self.assertEqual(s.quests[n]["deps"], [a])
        self.assertEqual(s.quests[b]["deps"], [n])
        self.assertGreater(s.quests[b]["x"], s.quests[n]["x"])

    def test_delete_reconnects_chain(self):
        s = self.empty_store()
        a = s.add_quest(self.ch, "A", 0, 0)
        b = s.add_next(a, "B")
        c = s.add_next(b, "C")
        side = s.add_side(b, "S")
        s.delete_quest(b)
        self.assertEqual(s.quests[c]["deps"], [a])
        self.assertNotIn(side, s.quests)                # side quests go with their parent

    def test_link_refuses_loops(self):
        s = self.empty_store()
        a = s.add_quest(self.ch, "A", 0, 0)
        b = s.add_next(a, "B")
        self.assertFalse(s.link(a, b))                  # would make a loop
        self.assertFalse(s.link(a, a))
        self.assertFalse(s.link(b, a))                  # already linked
        c = s.add_quest(self.ch, "C", 0, 300)
        self.assertTrue(s.link(b, c))

    def test_move_takes_only_its_own_side_quests(self):
        s = self.empty_store()
        other = s.add_chapter("Other")
        a = s.add_quest(self.ch, "A", 0, 0)
        a_side = s.add_side(a, "A side")
        a_side2 = s.add_side(a_side, "A side 2")
        b = s.add_next(a, "B")
        b_side = s.add_side(b, "B side")
        s.move_to_chapter(a, other)
        self.assertEqual(s.quests[a]["chapter"], other)
        self.assertEqual(s.quests[a_side]["chapter"], other)
        self.assertEqual(s.quests[a_side2]["chapter"], other)
        self.assertEqual(s.quests[b]["chapter"], self.ch)        # used to be dragged along
        self.assertEqual(s.quests[b_side]["chapter"], self.ch)
        self.assertEqual(s.quests[b]["deps"], [a])                # still waits for A

    def test_delete_chapter_cleans_links_from_other_chapters(self):
        s = self.empty_store()
        other = s.add_chapter("Other")
        a = s.add_quest(self.ch, "A", 0, 0)
        b = s.add_quest(other, "B", 0, 0, [a])
        s.delete_chapter(self.ch)
        self.assertNotIn(a, s.quests)
        self.assertEqual(s.quests[b]["deps"], [])

    def test_progress_and_overall(self):
        s = self.empty_store()
        a = s.add_quest(self.ch, "A", 0, 0)
        s.add_quest(self.ch, "B", 0, 200)
        s.add_to_inbox("idea")
        s.set_done(a, True)
        self.assertEqual(s.progress(self.ch), (1, 2))
        self.assertEqual(s.overall_progress(), (1, 2))  # inbox not counted


class TestConnectByDots(TempDirCase):
    def setUp(self):
        super().setUp()
        self.s = self.empty_store()
        self.a = self.s.add_quest(self.ch, "A", 0, 0)
        self.b = self.s.add_quest(self.ch, "B", 400, 0)

    def test_right_to_left_makes_next_quest(self):
        s = self.s
        self.assertEqual(s.connect(self.a, "right", self.b, "left"), ("main", self.b, self.a))
        self.assertEqual(s.quests[self.b]["deps"], [self.a])

    def test_left_to_right_makes_required_quest(self):
        s = self.s
        self.assertEqual(s.connect(self.a, "left", self.b, "right"), ("main", self.a, self.b))
        self.assertEqual(s.quests[self.a]["deps"], [self.b])

    def test_wrong_sides_are_refused(self):
        s = self.s
        for pa, pb in (("right", "right"), ("left", "left"), ("right", "top"),
                       ("bottom", "left"), ("top", "top"), ("bottom", "bottom")):
            self.assertIsNone(s.resolve_connection(self.a, pa, self.b, pb), (pa, pb))
        self.assertEqual(s.quests[self.a]["deps"] + s.quests[self.b]["deps"], [])

    def test_loop_and_duplicate_refused(self):
        s = self.s
        s.connect(self.a, "right", self.b, "left")
        self.assertIsNone(s.resolve_connection(self.a, "right", self.b, "left"))   # duplicate
        self.assertIsNone(s.resolve_connection(self.b, "right", self.a, "left"))   # loop

    def test_bottom_to_top_makes_side_quest(self):
        s = self.s
        c = s.add_next(self.b, "C")                   # B has a main dependent
        self.assertEqual(s.connect(self.a, "bottom", self.b, "top"), ("side", self.b, self.a))
        self.assertEqual(s.quests[self.b]["kind"], "side")
        self.assertEqual(s.quests[self.b]["deps"], [self.a])
        self.assertEqual(s.quests[c]["deps"], [])      # side quests never block anything
        self.assertEqual(s.ports(self.b), ("top", "bottom"))

    def test_top_to_bottom_hangs_this_under_other(self):
        s = self.s
        self.assertEqual(s.connect(self.a, "top", self.b, "bottom"), ("side", self.a, self.b))

    def test_side_quests_have_no_left_right_dots(self):
        s = self.s
        side = s.add_side(self.a, "S")
        self.assertIsNone(s.resolve_connection(side, "right", self.b, "left"))
        self.assertIsNone(s.resolve_connection(self.b, "right", side, "left"))

    def test_side_loops_refused_and_reparent_allowed(self):
        s = self.s
        s1 = s.add_side(self.a, "S1")
        s2 = s.add_side(s1, "S2")
        self.assertIsNone(s.resolve_connection(s2, "bottom", s1, "top"))   # S1 under its own child
        self.assertIsNone(s.resolve_connection(self.a, "bottom", s1, "top"))  # already there
        self.assertEqual(s.connect(self.b, "bottom", s2, "top"), ("side", s2, self.b))

    def test_detach_side(self):
        s = self.s
        side = s.add_side(self.a, "S")
        s.detach_side(side)
        self.assertEqual((s.quests[side]["kind"], s.quests[side]["deps"]), ("main", []))

    def test_other_chapter_refused(self):
        s = self.s
        other = s.add_chapter("Other")
        c = s.add_quest(other, "C", 0, 0)
        self.assertIsNone(s.resolve_connection(self.a, "right", c, "left"))
        self.assertIsNone(s.resolve_connection(self.a, "bottom", c, "top"))


class TestDeadlines(TempDirCase):
    # Thursday 2026-11-26, 15:00
    NOW = datetime.datetime(2026, 11, 26, 15, 0)

    def setUp(self):
        super().setUp()
        self.s = self.empty_store()
        self.q = self.s.add_quest(self.ch, "Q", 0, 0)

    def state(self, due, time="", now=None):
        self.s.set_due(self.q, due, time)
        n = now or self.NOW
        return self.s.due_state(self.q, n), self.s.due_label(self.q, n)

    def test_states_and_labels(self):
        self.assertEqual(self.state(""), ("none", ""))
        self.assertEqual(self.state("2026-11-24"), ("overdue", "2 days late"))
        self.assertEqual(self.state("2026-11-25"), ("overdue", "1 day late"))
        self.assertEqual(self.state("2026-11-26"), ("today", "Today"))
        self.assertEqual(self.state("2026-11-26", "17:30"), ("today", "Today 17:30"))
        self.assertEqual(self.state("2026-11-26", "09:00"), ("overdue", "Today 09:00"))   # time passed
        self.assertEqual(self.state("2026-11-27"), ("soon", "Tomorrow"))
        self.assertEqual(self.state("2026-11-28"), ("soon", "Sat"))
        self.assertEqual(self.state("2026-11-30"), ("later", "Mon"))
        self.assertEqual(self.state("2026-11-30", "10:00"), ("later", "Mon 10:00"))     # time shown
        self.assertEqual(self.state("2026-12-05", "10:00"), ("later", "5 Dec 10:00"))
        self.assertEqual(self.state("2026-12-05"), ("later", "5 Dec"))
        self.assertEqual(self.state("2027-01-05"), ("later", "5 Jan 2027"))

    def test_done_quest_is_never_overdue(self):
        self.s.set_due(self.q, "2026-11-01")
        self.s.set_done(self.q, True)
        self.assertEqual(self.s.due_state(self.q, self.NOW), "none")

    def test_days_left_and_long_text(self):
        self.s.set_due(self.q, "2026-11-29", "10:00")
        self.assertEqual(self.s.days_left(self.q, self.NOW), 3)
        self.assertEqual(self.s.due_long(self.q, self.NOW), "Due Sun 29 Nov 2026, 10:00  (in 3 days)")

    def test_invalid_input_rejected(self):
        with self.assertRaises(ValueError):
            self.s.set_due(self.q, "26/11/2026")
        with self.assertRaises(ValueError):
            self.s.set_due(self.q, "2026-11-26", "25:99")
        self.s.set_due(self.q, "2026-11-26", "10:00")
        self.s.set_due(self.q, "")                  # clearing also clears the time
        self.assertEqual((self.s.quests[self.q]["due"], self.s.quests[self.q]["due_time"]), ("", ""))

    def test_importance_clamped(self):
        self.assertEqual(self.s.quests[self.q]["importance"], 1)
        self.s.set_importance(self.q, 9)
        self.assertEqual(self.s.quests[self.q]["importance"], 3)
        self.s.set_importance(self.q, -2)
        self.assertEqual(self.s.quests[self.q]["importance"], 0)

    def test_at_risk_when_locked_and_due_soon(self):
        s = self.s
        nxt = s.add_next(self.q, "Next")
        s.set_due(nxt, "2026-11-27")
        self.assertTrue(s.at_risk(nxt, self.NOW))
        s.set_due(nxt, "2026-12-20")
        self.assertFalse(s.at_risk(nxt, self.NOW))
        s.set_due(nxt, "2026-11-27")
        s.set_done(self.q, True)                     # unlocked -> no longer at risk
        self.assertFalse(s.at_risk(nxt, self.NOW))

    def test_urgency_order(self):
        s = self.s
        late = s.add_quest(self.ch, "late", 0, 100)
        s.set_due(late, "2026-11-20")
        today_crit = s.add_quest(self.ch, "today crit", 0, 200)
        s.set_due(today_crit, "2026-11-26")
        s.set_importance(today_crit, 3)
        today_norm = s.add_quest(self.ch, "today norm", 0, 300)
        s.set_due(today_norm, "2026-11-26")
        nodue = s.add_quest(self.ch, "no due", 0, 400)
        order = sorted([nodue, today_norm, late, today_crit], key=lambda i: s.urgency_key(i, self.NOW))
        self.assertEqual(order, [late, today_crit, today_norm, nodue])

    def test_v3_file_upgrades_and_bad_values_cleaned(self):
        self.write({"version": 3, "chapters": [], "categories": [{"name": "X", "color": "#fff"}],
                    "quests": [{"id": "a", "chapter": "loose", "title": "A", "due": "tomorrow",
                                "due_time": "10:00", "importance": "high"},
                               {"id": "b", "chapter": "loose", "title": "B", "due": "2026-12-01",
                                "due_time": "nope", "importance": 7}]})
        s = Store(self.path)
        self.assertEqual((s.quests["a"]["due"], s.quests["a"]["due_time"], s.quests["a"]["importance"]),
                         ("", "", 1))
        self.assertEqual((s.quests["b"]["due"], s.quests["b"]["due_time"], s.quests["b"]["importance"]),
                         ("2026-12-01", "", 3))
        self.assertTrue(os.path.exists(self.path + ".v3.bak"))


class TestNextQuests(TempDirCase):
    NOW = datetime.datetime(2026, 11, 26, 15, 0)

    def test_only_available_and_most_urgent_first(self):
        s = self.empty_store()
        a = s.add_quest(self.ch, "A no due", 0, 0)
        b = s.add_next(a, "B locked, due today")
        s.set_due(b, "2026-11-26")
        c = s.add_quest(self.ch, "C overdue", 0, 200)
        s.set_due(c, "2026-11-20")
        d = s.add_quest(self.ch, "D done", 0, 300)
        s.set_done(d, True)
        e = s.add_to_inbox("E inbox, critical")
        s.set_importance(e, 3)
        side = s.add_side(c, "S side of C")
        self.assertEqual(s.next_quests(self.NOW), [c, e, a, side])     # b locked, d done
        s.set_done(a, True)                                             # unlocks B
        self.assertEqual(s.next_quests(self.NOW)[:2], [c, b])


class TestDoneToday(TempDirCase):
    def test_only_today_newest_first(self):
        s = self.empty_store()
        a = s.add_quest(self.ch, "A", 0, 0)
        b = s.add_quest(self.ch, "B", 0, 100)
        c = s.add_quest(self.ch, "C yesterday", 0, 200)
        d = s.add_quest(self.ch, "D open", 0, 300)
        old = s.add_quest(self.ch, "E done long ago, no time", 0, 400)
        for qid in (a, b, c, old):
            s.set_done(qid, True)
        s.quests[a]["done_at"] = "2026-11-28T09:15:00"
        s.quests[b]["done_at"] = "2026-11-28T14:32:00"
        s.quests[c]["done_at"] = "2026-11-27T23:59:00"
        s.quests[old]["done_at"] = ""              # completed before v0.3 recorded times
        now = datetime.datetime(2026, 11, 28, 18, 0)
        self.assertEqual(s.done_today(now), [b, a])
        # just after midnight the list starts empty again
        self.assertEqual(s.done_today(datetime.datetime(2026, 11, 29, 0, 1)), [])
        s.set_done(b, False)                       # reopened -> gone
        self.assertEqual(s.done_today(now), [a])
        self.assertNotIn(d, s.done_today(now))


class TestSettings(TempDirCase):
    def test_defaults_roundtrip_and_bad_values(self):
        from questline.settings import Settings
        p = os.path.join(self.dir, "settings.json")
        st = Settings(p)
        self.assertEqual(st.get("mini_rows"), 7)
        st.set("mini_rows", 10)
        st.set("mini_geometry", [10, 20, 300, 400])
        self.assertTrue(st.save())
        self.assertEqual(Settings(p).get("mini_rows"), 10)
        self.assertEqual(Settings(p).get("mini_geometry"), [10, 20, 300, 400])
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"mini_rows": 999, "mini_opacity": "x", "mini_geometry": [1, 2, -5, 3]}, f)
        st = Settings(p)
        self.assertEqual((st.get("mini_rows"), st.get("mini_opacity"), st.get("mini_geometry")),
                         (7, 100, None))
        with open(p, "w", encoding="utf-8") as f:
            f.write("{ broken")
        self.assertEqual(Settings(p).get("mini_rows"), 7)          # broken file -> defaults

    def test_fit_on_screen(self):
        from questline.settings import fit_on_screen
        screens = [(0, 0, 1920, 1040)]
        self.assertEqual(fit_on_screen((100, 100, 300, 400), screens), (100, 100, 300, 400))
        # was on a second monitor that is gone now -> brought back to the main screen
        moved = fit_on_screen((2500, 100, 300, 400), screens)
        self.assertEqual(moved, (1920 - 300 - 20, 60, 300, 400))
        # title bar above the screen top is not reachable either
        self.assertNotEqual(fit_on_screen((100, -300, 300, 400), screens), (100, -300, 300, 400))
        # two monitors side by side: a window on the second one stays
        two = [(0, 0, 1920, 1040), (1920, 0, 1920, 1040)]
        self.assertEqual(fit_on_screen((2500, 100, 300, 400), two), (2500, 100, 300, 400))


class TestHistory(unittest.TestCase):
    def test_memory_cap_drops_oldest_but_keeps_min_steps(self):
        big = 1024 * 1024                               # 1 MB snapshots
        h = History("0" * big, max_mb=5, min_steps=3)
        for i in range(1, 10):                          # states 0..8 go on the undo stack
            h.commit(str(i) * big)
        self.assertEqual(len(h.undo_stack), 5)          # 5 MB worth
        self.assertEqual([x[0] for x in h.undo_stack], list("45678"))   # the newest are kept
        h2 = History("0" * big, max_mb=1, min_steps=3)
        for i in range(1, 6):
            h2.commit(str(i) * big)
        self.assertEqual(len(h2.undo_stack), 3)         # over the cap, but min_steps kept

    def test_undo_redo(self):
        h = History("s0")
        h.commit("s1", now=0)
        h.commit("s2", now=10)
        self.assertEqual(h.undo(), "s1")
        self.assertEqual(h.undo(), "s0")
        self.assertIsNone(h.undo())
        self.assertEqual(h.redo(), "s1")
        h.commit("s3", now=20)
        self.assertFalse(h.can_redo())                  # new change clears redo

    def test_same_key_merges(self):
        h = History("s0")
        h.commit("a", key="desc:1", now=0)
        h.commit("ab", key="desc:1", now=0.5)
        h.commit("abc", key="desc:1", now=1.0)
        self.assertEqual(h.undo(), "s0")                # one step for the whole typing burst
        h2 = History("s0")
        h2.commit("a", key="desc:1", now=0)
        h2.commit("ab", key="desc:1", now=5)            # too far apart -> separate steps
        self.assertEqual(h2.undo(), "a")

    def test_no_change_no_step(self):
        h = History("s0")
        self.assertFalse(h.commit("s0"))
        self.assertFalse(h.can_undo())

    def test_limit(self):
        h = History("0", limit=3)
        for i in range(1, 10):
            h.commit(str(i), now=i * 10)
        self.assertEqual(len(h.undo_stack), 3)


if __name__ == "__main__":
    unittest.main()
