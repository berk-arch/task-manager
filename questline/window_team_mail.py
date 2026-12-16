"""Sending quests to teammates and answering them (v0.23.1). Part of MainWindow.

- **Send to...** (right-click a quest): a copy goes to their inbox in the team folder; my
  quest remembers who it went to ("waiting" until they answer).
- **Every 30 s** one background job sends what waits in my outbox and reads my inbox:
  new quests land in the Inbox ("New from Berk", Accept / Decline); answers update my sent
  quests ("Ahmet accepted: ..."), and "done" ticks my copy.
- My answers (accepted, declined, and later done or cancelled) go into the outbox at once and
  are sent right away when the folder is free. The outbox is kept in settings.json, so
  nothing is lost if Questline closes while the folder is offline.
- **Send back / ask for help (v0.23.7):** the one who has a quest can send it back with a note,
  or ask the sender something; the sender can reply. Each note is added at the bottom of the
  quest's notes on both copies ("12 Dec 10:20, Ahmet: which revision?").
- **Ctrl+Z never takes back what the team already knows:** a quest that arrived stays, and
  sent / answered marks and team notes stay (team_carry, called after every undo / redo)."""
import datetime
import json

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QInputDialog, QMessageBox, QSystemTrayIcon

from . import team
from .config import INBOX
from .focus import morning_due
from .store import closed, sent_away
from .team_ui import NoAnswerWindow

TEAM_FIELDS = ("team_id", "from_name", "sent_to", "sent_state", "sent_at")
RESULT_NOTE = 160          # v0.24.3: how much of a Result goes into the notes line
TAKE_BACK_STATES = ("waiting", "accepted")     # v0.24.2: what Take back works on
STATE_WORDS = {"accepted": "accepted", "declined": "declined", "done": "finished",
               "cancelled": "cancelled", "returned": "sent back"}


class TeamMailMixin:
    # ---- the outbox (settings.json, so it survives a restart)
    def team_outbox(self):
        box = self.settings.get("team_outbox")
        return box if isinstance(box, list) else []

    def team_queue(self, to, msg):
        box = self.team_outbox() + [[to, msg]]
        self.settings.set("team_outbox", box)
        self.settings.save()
        QTimer.singleShot(0, self.team_sync)        # right away when the folder is free

    # ---- one background job: send the outbox, read the inbox
    def team_sync(self):
        if self._closed or not self.team_joined() or self.team_moved:
            return
        sending = [tuple(x) for x in self.team_outbox()]
        handled = list(self.team_handled)
        self.team.run(team.sync, (self.team_folder(), self.team_name(), sending, handled),
                      lambda ok, v: self.team_sync_done(ok, v, len(sending), handled))

    def team_sync_done(self, ok, value, n_sent, handled):
        self.team_set_offline(not ok)
        if not ok or self._closed:
            return
        results, messages = value
        box = self.team_outbox()
        gone = [box[i] for i, r in enumerate(results) if r == "nobody"]
        self.settings.set("team_outbox", box[n_sent:])
        self.settings.save()
        self.team_handled = [f for f in self.team_handled if f not in handled]
        lines = []
        changed = False
        for to, msg in gone:                        # that person left the team folder
            lines.append("Couldn't send to %s: not in the team folder any more." % to)
            qid = self.store.by_team_id(msg["team_id"], sent=True)
            if qid is not None and msg["kind"] == "quest":
                q = self.store.quests[qid]
                q["team_id"] = q["sent_to"] = q["sent_state"] = q["sent_at"] = ""
                changed = True
        seen = list(self.settings.get("team_seen_ids"))
        for fname, msg in messages:
            mid = msg.get("mid") or fname           # v0.23.9: never applied twice
            self.team_handled.append(fname)
            if mid in seen:
                continue
            seen.append(mid)
            try:
                line, qid = self.team_apply(msg)
            except Exception:                       # a damaged message: skip it
                line, qid = None, None
            if line:
                lines.append(line)
                changed = True
                if qid is not None or msg.get("kind") == "team":
                    self.rem_win.add_team(qid, line)
        self.settings.set("team_seen_ids", seen[-300:])
        self.settings.save()
        self.team_mail = len(messages)
        if changed:
            self.schedule_refresh()
        if lines:
            self.team_tell(lines)

    def team_apply(self, msg):
        """One message from my inbox -> (what to tell me, quest id) or (None, None)."""
        st = self.store
        if msg["kind"] == "quest":
            if msg["team_id"] in self.team_declined:
                return None, None
            qid, how = st.receive_quest(msg)
            if how == "old":
                return None, None
            title = st.quests[qid]["title"]
            if how == "updated":
                return "%s sent again: %s" % (msg["from"], title), qid
            return "New from %s: %s" % (msg["from"], title), qid
        if msg["kind"] == "withdraw":           # the sender took it back (v0.23.2)
            qid = st.by_team_id(msg["team_id"], sent=False)
            if qid is None or st.quests[qid]["from_name"] != msg["from"]:
                return None, None
            title = st.quests[qid]["title"]
            if st.quests[qid]["incoming"]:
                self.team_declined.add(msg["team_id"])  # undo never brings it back
                st.delete_quest(qid, quiet=True)
                if self.selected == qid:
                    self.selected = None
                return "%s took back: %s" % (msg["from"], title), None
            q = st.quests[qid]
            if not closed(q):                   # v0.24.2: accepted - cancelled here, with a note
                self.team_withdrawn_copy(qid, msg["from"], msg.get("at"))
                return "%s took back: %s (cancelled here)" % (msg["from"], title), qid
            return "%s took back: %s" % (msg["from"], title), qid
        if msg["kind"] == "note":               # v0.23.7: a question or a reply
            return self.team_got_note(msg)
        if msg["kind"] == "team":               # v0.23.8: a message to everyone
            self.team_keep_message(msg.get("at", ""), msg["from"], msg["text"])
            return "Team, %s: %s" % (msg["from"], msg["text"]), None
        qid = st.apply_answer(msg)
        if qid is None:
            return None, None
        if msg["state"] == "returned":
            self.team_keep_note(qid, msg["from"], "sent it back" + (
                ": " + msg["note"] if msg.get("note") else ""), msg.get("at"))
        res = msg.get("result", "")
        if msg["state"] == "done" and isinstance(res, str) and res.strip():
            short = " ".join(res.split())           # v0.24.3: the full text is in the Result box
            self.team_keep_note(qid, msg["from"], "result: " + (
                short if len(short) <= RESULT_NOTE else short[:RESULT_NOTE - 1] + "…"), msg.get("at"))
        line = "%s %s: %s" % (msg["from"], STATE_WORDS[msg["state"]], st.quests[qid]["title"])
        if msg.get("note"):
            line += " - " + msg["note"]
        return line + self.team_what_it_means(qid, msg["state"]), qid

    # ---- v0.23.7: notes between the sender and the one who has the quest
    def team_partner(self, qid):
        """Who I can write to about this quest (the sender, or the one who has it), or ""."""
        q = self.store.quests.get(qid)
        if q is None or not self.team_joined() or closed(q) or not q["team_id"]:
            return ""
        if q["from_name"]:
            return q["from_name"]
        return q["sent_to"] if sent_away(q) else ""

    def team_note_stamp(self, at=None):
        when = (team.parse_stamp(at) if at else None) or self.now_fn()
        return "%d %s %s" % (when.day, when.strftime("%b"), when.strftime("%H:%M"))

    def team_withdrawn_copy(self, qid, sender, at=None):
        """The sender took back a quest I had accepted (v0.24.2): my copy is cancelled with
        "Taken back by ..." and no longer linked to them, so nothing is sent back."""
        q = self.store.quests[qid]
        q["team_id"] = ""                       # first: cancelling then tells nobody
        note = "Taken back by %s" % sender
        self.store.cancel_quests([qid], note)
        self.team_withdrawn[qid] = note
        self.team_keep_note(qid, sender, "took it back", at)

    def team_keep_note(self, qid, who, text, at=None):
        """Add "12 Dec 10:20, Ahmet: text" to the quest's notes; undo never removes it."""
        line = "%s, %s: %s" % (self.team_note_stamp(at), who, text)
        self.store.add_note_line(qid, line)
        self.team_note_lines.append((qid, line))
        return line

    def team_got_note(self, msg):
        st = self.store
        qid = st.by_team_id(msg["team_id"], sent=True)
        if qid is not None and st.quests[qid]["sent_to"] == msg["from"]:
            word = "asks"                       # the one who has my quest asks me
        else:
            qid = st.by_team_id(msg["team_id"], sent=False)
            if qid is None or st.quests[qid]["from_name"] != msg["from"]:
                return None, None               # not a quest between us (any more)
            word = "replied"
        self.team_keep_note(qid, msg["from"], msg["text"], msg.get("at"))
        return "%s %s: %s - %s" % (msg["from"], word, st.quests[qid]["title"], msg["text"]), qid

    def team_write(self, qid, text=None):
        """Ask for help (I have the quest) or Reply (I sent it): a note, the quest stays.
        text=None asks for it."""
        self.flush_panel_edits()
        to = self.team_partner(qid)
        if not to:
            return False
        q = self.store.quests[qid]
        if text is None:
            label = ("Ask %s for help with “%s”:" if q["from_name"] else
                     "Reply to %s about “%s”:") % (to, q["title"])
            text = self.ask("Ask for help" if q["from_name"] else "Reply", label)
        text = " ".join((text or "").split())
        if not text:
            return False
        self.team_queue(to, team.note_message(q["team_id"], self.team_name(), to, q["title"],
                                              text, self.now_fn()))
        self.team_keep_note(qid, self.team_name(), text)
        self.schedule_refresh()
        self.statusBar().showMessage("Sent to %s: “%s”" % (to, text), 6000)
        return True

    def team_can_send_back(self, qid):
        q = self.store.quests.get(qid)
        return (q is not None and self.team_joined() and bool(q["from_name"] and q["team_id"])
                and not q["incoming"] and not closed(q))

    def team_send_back(self, qid, note=None):
        """Give an accepted quest back to its sender, with a note; it leaves my map.
        note=None asks for it."""
        if not self.team_can_send_back(qid):
            return False
        self.flush_panel_edits()
        q = self.store.quests[qid]
        if note is None:
            note, ok = QInputDialog.getText(
                self, "Send back", "Send “%s” back to %s?\nA short note for %s (why):"
                % (q["title"], q["from_name"], q["from_name"]))
            if not ok:
                return False
        self.team_answer(qid, "returned", note)
        self.team_declined.add(q["team_id"])    # undo never brings it back
        self.store.delete_quest(qid, quiet=True)
        if self.selected == qid:
            self.selected = None
        self.schedule_refresh()
        self.statusBar().showMessage("Sent back to %s: %s." % (q["from_name"], q["title"]), 6000)
        return True

    # ---- v0.23.8: one line to everyone
    def team_keep_message(self, at, who, text):
        """The last 10 team messages, newest first, in settings.json (for the Team window)."""
        msgs = [[at, who, text]] + list(self.settings.get("team_messages"))
        self.settings.set("team_messages", msgs[:10])
        self.settings.save()
        if self.team_win is not None:
            self.team_win.show_messages(self.team_message_rows())

    def team_message_rows(self, now=None):
        """(when, who, text) for the Team window: "Today 09:12", "Yesterday 16:40", "11 Dec"."""
        today = (now or self.now_fn()).date()
        rows = []
        for at, who, text in self.settings.get("team_messages"):
            t = team.parse_stamp(at)
            if t is None:
                when = ""
            else:
                days = (today - t.date()).days
                day = "Today" if days == 0 else "Yesterday" if days == 1 else \
                    "%d %s" % (t.day, t.strftime("%b"))
                when = "%s %s" % (day, t.strftime("%H:%M"))
            rows.append((when, "You" if who == self.team_name() else who, text))
        return rows

    def team_broadcast(self, text=None):
        """Message everyone... : one line to every person in the team folder but me.
        text=None asks for it."""
        if not self.team_joined():
            return False
        if text is None:
            text = self.ask("Message everyone", "One line for the whole team (up to %d "
                            "characters):" % team.TEAM_MSG_MAX)
        msg = team.team_message(self.team_name(), text, self.now_fn())
        if not msg["text"]:
            return False
        self.team_queue(team.EVERYONE, msg)
        self.team_keep_message(msg["at"], self.team_name(), msg["text"])
        self.statusBar().showMessage("Sent to everyone: “%s”" % msg["text"], 6000)
        return True

    def team_what_it_means(self, qid, state):
        """v0.23.3: " -> unlocked: Update BOM", or " (Update BOM waits for it)"."""
        st = self.store
        after = [b for b in st.blocks(qid) if b in st.quests and not closed(st.quests[b])]
        if not after:
            return ""
        names = lambda ids: ", ".join(st.quests[b]["title"] for b in ids[:3]) + (
            " and %d more" % (len(ids) - 3) if len(ids) > 3 else "")
        if state == "done":
            free = [b for b in after if st.status(b) == "available"]
            return " → unlocked: " + names(free) if free else ""
        if state in ("declined", "cancelled", "returned"):
            return " (%s %s for it)" % (names(after), "waits" if len(after) == 1 else "wait")
        return ""

    def team_tell(self, lines):
        """A Windows notification, the bell, and the message line (the newest news)."""
        self.statusBar().showMessage(lines[-1], 10000)
        text = "\n".join(lines[:3]) + ("\n... and %d more" % (len(lines) - 3) if len(lines) > 3 else "")
        if self.tray is not None:
            self.tray.showMessage("Questline team", text, QSystemTrayIcon.MessageIcon.Information,
                                  10000)
        if self.settings.get("reminder_popup") or self.tray is None:
            self.rem_win.show_quietly()

    # ---- sending
    def team_can_send(self, qid):
        q = self.store.quests.get(qid)
        return (q is not None and self.team_joined() and not closed(q) and not q["incoming"]
                and q["sent_state"] not in ("waiting", "accepted"))

    def team_send(self, ids, to):
        """Send these quests to `to`. One undo step for the marks (the sending itself can't
        be undone: the copies are on their way)."""
        self.flush_panel_edits()
        ids = [i for i in ids if self.team_can_send(i)]
        if not ids or to == self.team_name():
            return []
        st, now, me = self.store, self.now_fn(), self.team_name()
        box = list(self.team_outbox())
        for qid in ids:
            tid = team.new_team_id()
            box.append([to, team.quest_message(st.quests[qid], tid, me, to, now)])
            st.mark_sent(qid, to, tid, now.isoformat(timespec="seconds"))
            self.team_taken_back.discard(qid)
        self.settings.set("team_outbox", box)
        self.settings.save()
        self.schedule_refresh()
        QTimer.singleShot(0, self.team_sync)
        self.statusBar().showMessage(
            "Sent to %s: %s" % (to, st.quests[ids[0]]["title"]) if len(ids) == 1 else
            "Sent %d quests to %s." % (len(ids), to), 6000)
        return ids

    # ---- answering a quest I received
    def team_answer(self, qid, state, note=""):
        q = self.store.quests[qid]
        if not (q["team_id"] and q["from_name"]):
            return
        result = q["result"] if state == "done" else ""      # v0.24.3: the Result goes back
        self.team_queue(q["from_name"], team.answer_message(
            q["team_id"], self.team_name(), q["from_name"], state, q["title"], self.now_fn(), note,
            result))

    def team_accept(self, qid):
        q = self.store.quests.get(qid)
        if q is None or not q["incoming"]:
            return False
        self.store.accept(qid)
        self.team_answer(qid, "accepted")
        self.schedule_refresh()
        self.statusBar().showMessage("Accepted: %s.  %s will be told." % (q["title"], q["from_name"]),
                                     6000)
        return True

    def team_decline(self, qid, note=None):
        """Decline with an optional note; the quest leaves my Inbox. note=None asks for it."""
        q = self.store.quests.get(qid)
        if q is None or not q["incoming"]:
            return False
        if note is None:
            note, ok = QInputDialog.getText(
                self, "Decline", "Decline “%s”?\nA short note for %s (optional):"
                % (q["title"], q["from_name"]))
            if not ok:
                return False
        self.team_answer(qid, "declined", note)
        self.team_declined.add(q["team_id"])
        self.store.delete_quest(qid, quiet=True)
        if self.selected == qid:
            self.selected = None
        self.schedule_refresh()
        self.statusBar().showMessage("Declined: %s.  %s will be told." % (q["title"], q["from_name"]),
                                     6000)
        return True

    def team_event(self, kind, value):
        """Store events: finishing or cancelling a quest I received tells the sender."""
        st = self.store
        if kind == "done":
            ids = [value]
        elif kind == "cancelled":
            ids = value
        else:
            return
        for qid in ids:
            q = st.quests.get(qid)
            if q is None or not (q["team_id"] and q["from_name"]) or not self.team_joined():
                continue
            if q["incoming"]:                   # finished without pressing Accept first
                q["incoming"] = False
                self.team_answer(qid, "accepted")
            self.team_answer(qid, "done" if kind == "done" else "cancelled")

    # ---- undo / redo keep what the team already knows
    def team_carry(self, before):
        """After undo / redo: quests that arrived stay, send / answer marks stay, declined
        quests stay gone, team notes stay. `before` = the quests just before. Returns True
        if it changed."""
        st, changed = self.store, False
        for qid in [i for i, q in st.quests.items()
                    if q["from_name"] and q["team_id"] in self.team_declined]:
            del st.quests[qid]
            changed = True
        for qid in self.team_taken_back:        # "Cancel sending" can't be undone either
            q = st.quests.get(qid)
            if q is not None and q["sent_to"]:
                q["team_id"] = q["sent_to"] = q["sent_state"] = q["sent_at"] = ""
                changed = True
        for qid, old in before.items():
            tid = old.get("team_id")
            if not tid or (old["from_name"] and tid in self.team_declined):
                continue
            if qid in self.team_taken_back and old["sent_to"]:
                continue
            q = st.quests.get(qid)
            if q is None:
                if old["from_name"] and st.by_team_id(tid, sent=False) is None:
                    q = json.loads(json.dumps(old))
                    q["deps"] = []
                    if st.chapter(q["chapter"]) is None:
                        q["chapter"] = INBOX
                    st.quests[qid] = q
                    changed = True
                continue
            for k in TEAM_FIELDS:
                if q[k] != old[k]:
                    q[k] = old[k]
                    changed = True
            if old["from_name"] and not old["incoming"] and q["incoming"]:
                q["incoming"] = False           # accepted can't be taken back
                changed = True
        for qid, note in self.team_withdrawn.items():   # v0.24.2: taken back stays cancelled
            q = st.quests.get(qid)
            if q is not None and (q["team_id"] or not closed(q)):
                q["team_id"] = ""
                if not closed(q):
                    st.cancel_quests([qid], note)
                changed = True
        for qid, line in self.team_note_lines:  # v0.23.7: team notes stay in the notes
            q, old = st.quests.get(qid), before.get(qid)
            if q is not None and old is not None and line in old["desc"] \
                    and line not in q["desc"]:
                st.add_note_line(qid, line)
                changed = True
        return changed

    # ---- the morning "No answer yet" list (v0.23.2)
    def team_noanswer_ids(self, now=None):
        """Quests I sent before today that are still waiting for an answer."""
        today = (now or self.now_fn()).date()
        out = []
        for qid, q in self.store.quests.items():
            if q["sent_state"] != "waiting" or closed(q):
                continue
            try:
                when = datetime.datetime.fromisoformat(q["sent_at"])
            except ValueError:
                continue
            if when.date() < today:
                out.append((when, qid))
        return [qid for _w, qid in sorted(out)]

    def team_morning(self, now=None):
        """Once a day, after the morning window (or at the first check of the day if that
        window is off or its time has passed): the list of quests nobody answered."""
        if self._closed or not self.team_joined() or self.focus_dlg is not None:
            return None
        now = now or self.now_fn()
        today = now.date().isoformat()
        if self.settings.get("team_noanswer_day") == today:
            return None
        if morning_due(now, self.settings.values, self.store.daily):
            return None                         # the morning window comes first
        cfg, asked = self.settings.values, self.store.daily.get("morning_asked") == today
        until = cfg.get("focus_ask_until", "10:00")
        if cfg.get("focus_on", True) and not asked and now.strftime("%H:%M") < until:
            return None                         # it may still open this morning: wait for it
        self.settings.set("team_noanswer_day", today)    # checked today: no more looking
        self.settings.save()
        ids = self.team_noanswer_ids(now)
        if not ids:
            return None
        return self.team_open_noanswer(ids, now)

    def team_open_noanswer(self, ids=None, now=None):
        now = now or self.now_fn()
        ids = self.team_noanswer_ids(now) if ids is None else ids
        if self.noanswer_dlg is not None:
            self.noanswer_dlg.close()
        dlg = NoAnswerWindow(self.team_noanswer_rows(ids, now), parent=self)
        dlg.btn_again.clicked.connect(lambda: self.team_send_again(dlg.ticked(), dlg))
        dlg.btn_cancel_send.clicked.connect(lambda: self.team_take_back(dlg.ticked(), dlg))
        dlg.destroyed.connect(lambda *_: setattr(self, "noanswer_dlg", None))
        self.noanswer_dlg = dlg
        dlg.show()
        dlg.raise_()
        return dlg

    def team_noanswer_rows(self, ids, now):
        rows = []
        for qid in ids:
            q = self.store.quests[qid]
            when = datetime.datetime.fromisoformat(q["sent_at"])
            days = (now.date() - when.date()).days
            day = "yesterday" if days == 1 else when.strftime("%a %d %b") if days < 7 \
                else when.strftime("%d %b")
            rows.append((qid, q["title"], q["sent_to"], "%s %s" % (day, when.strftime("%H:%M"))))
        return rows

    def team_send_again(self, ids, dlg=None):
        """The same quest to the same person again; it replaces the old copy in their
        Inbox (same team id), and the clock starts again."""
        st, now, me = self.store, self.now_fn(), self.team_name()
        ids = [i for i in ids if i in st.quests and st.quests[i]["sent_state"] == "waiting"]
        if not ids:
            return []
        box = list(self.team_outbox())
        for qid in ids:
            q = st.quests[qid]
            box.append([q["sent_to"], team.quest_message(q, q["team_id"], me, q["sent_to"], now)])
            q["sent_at"] = now.isoformat(timespec="seconds")
        self.settings.set("team_outbox", box)
        self.settings.save()
        self.schedule_refresh()
        QTimer.singleShot(0, self.team_sync)
        self.statusBar().showMessage("Sent again: %d quest%s." % (len(ids), "" if len(ids) == 1
                                                                   else "s"), 6000)
        self.team_noanswer_left(ids, dlg)
        return ids

    def team_can_take_back(self, qid):
        """v0.24.2: a quest I sent that they haven't finished, cancelled or declined yet."""
        q = self.store.quests.get(qid)
        return (q is not None and self.team_joined() and not closed(q)
                and q["sent_state"] in TAKE_BACK_STATES)

    def team_take_back_ask(self, ids):
        """Take back (right-click / panel, v0.24.2): asks first, then takes them back."""
        self.flush_panel_edits()
        ids = [i for i in ids if self.team_can_take_back(i)]
        if not ids:
            return []
        st = self.store
        if len(ids) == 1:
            q = st.quests[ids[0]]
            text = "Take back '%s' from %s?\n\n" % (q["title"], q["sent_to"]) + (
                "They already accepted it: their copy is cancelled (with a note) and "
                "it is your quest again." if q["sent_state"] == "accepted" else
                "It leaves their Inbox and is your quest again.")
        else:
            text = ("Take back these %d sent quests?\n\nThey leave their lists (accepted ones "
                    "are cancelled there, with a note) and are your quests again." % len(ids))
        if not self.team_ask("Take back", text):
            return []
        return self.team_take_back(ids)

    def team_ask(self, title, text):
        """Yes / No (tests replace it)."""
        return QMessageBox.question(self, title, text) == QMessageBox.StandardButton.Yes

    def team_take_back(self, ids, dlg=None):
        """Cancel sending: it leaves their Inbox (or, accepted, is cancelled there, v0.24.2)
        and is a normal quest of mine again."""
        st, now, me = self.store, self.now_fn(), self.team_name()
        ids = [i for i in ids if i in st.quests and not closed(st.quests[i])
               and st.quests[i]["sent_state"] in TAKE_BACK_STATES]
        if not ids:
            return []
        box = list(self.team_outbox())
        for qid in ids:
            q = st.quests[qid]
            box.append([q["sent_to"], team.withdraw_message(q["team_id"], me, q["sent_to"],
                                                            q["title"], now)])
            q["team_id"] = q["sent_to"] = q["sent_state"] = q["sent_at"] = ""
            self.team_taken_back.add(qid)
        self.settings.set("team_outbox", box)
        self.settings.save()
        self.schedule_refresh()
        QTimer.singleShot(0, self.team_sync)
        self.statusBar().showMessage("Taken back: %d quest%s." % (len(ids), "" if len(ids) == 1
                                                                   else "s"), 6000)
        self.team_noanswer_left(ids, dlg)
        return ids

    def team_noanswer_left(self, done, dlg):
        """Keep the window open with the quests still left; close it when none are."""
        if dlg is None or self.noanswer_dlg is not dlg:
            return
        left = [i for i in self.team_noanswer_ids() if i not in done]
        if left:
            dlg.fill(self.team_noanswer_rows(left, self.now_fn()))
        else:
            dlg.close()

    # ---- v0.23.3: your quest waits for the one you sent
    def team_confirm(self, text):
        """Yes / No before finishing a quest a teammate still has (tests replace it)."""
        return QMessageBox.question(self, "A teammate has it", text) == \
            QMessageBox.StandardButton.Yes

    def team_ok_to_finish(self, ids):
        """Before finishing: quests from a teammate (v0.24.3) and quests a teammate has
        (v0.23.3) ask first. False = don't finish."""
        return self.team_ok_to_finish_theirs(ids) and self.team_ok_to_finish_away(ids)

    def team_ok_to_finish_theirs(self, ids):
        """v0.24.3: finishing a quest a teammate sent me tells them. A Result is needed first
        when it says what finishing needs; then Yes / No, so it never goes back by mistake."""
        st = self.store
        got = [st.quests[i] for i in ids if i in st.quests and not closed(st.quests[i])
               and st.quests[i]["from_name"] and st.quests[i]["team_id"]]
        if not got or not self.team_joined():
            return True
        empty = [q for q in got if st.needs_result(q["id"])]
        if empty:
            self.team_result_missing(empty[0], len(empty))
            return False
        if len(got) == 1:
            q = got[0]
            text = "Finish '%s'?\n\nThis tells %s it's done%s." % (
                q["title"], q["from_name"], " and sends your Result" if q["result"].strip() else "")
        else:
            text = ("Finish these %d quests from teammates?\n\nThis tells them they are done "
                    "and sends your Results." % len(got))
        return self.team_ask("Finish", text)

    def team_result_missing(self, q, n):
        """Shows the quest with its Result box ready, and says why it can't be finished yet."""
        self.open_quest(q["id"])
        self.dw_box.focus_result()
        self.team_say("Result needed", "%s asked: “%s”\n\nWrite your Result first, then "
                      "finish it.%s" % (q["from_name"], q["done_when"].strip(),
                                        "" if n == 1 else "  (%d quests need one.)" % n))

    def team_say(self, title, text):
        """A short message (tests replace it)."""
        QMessageBox.information(self, title, text)

    def team_ok_to_finish_away(self, ids):
        away = [self.store.quests[i] for i in ids
                if i in self.store.quests and sent_away(self.store.quests[i])
                and not self.store.quests[i]["done"]]
        if not away:
            return True
        if len(away) == 1:
            q = away[0]
            text = ("%s still has “%s” (%s).\nMark it done here anyway? Their copy stays "
                    "with them." % (q["sent_to"], q["title"], q["sent_state"]))
        else:
            text = ("%d of these quests are still with teammates.\nMark them done here "
                    "anyway? Their copies stay with them." % len(away))
        return self.team_confirm(text)

    def team_ask_first(self, qid, to):
        """A new required quest in front of this one, sent to `to` in one step."""
        q = self.store.quests.get(qid)
        if q is None or not self.team_joined():
            return None
        title = self.ask("Ask %s first" % to, "What should %s do before “%s”?" % (to, q["title"]))
        if not title:
            return None
        new = self.store.add_required(qid, title)
        if not self.team_send([new], to):
            self.schedule_refresh()
            return new
        self.statusBar().showMessage("Sent to %s: %s.  “%s” waits for it." % (to, title, q["title"]),
                                     8000)
        return new
