"""Sending quests to teammates and answering them (v0.23.1). Part of MainWindow.

- **Send to...** (right-click a quest): a copy goes to their inbox in the team folder; my
  quest remembers who it went to ("waiting" until they answer).
- **Every 30 s** one background job sends what waits in my outbox and reads my inbox:
  new quests land in the Inbox ("New from Berk", Accept / Decline); answers update my sent
  quests ("Ahmet accepted: ..."), and "done" ticks my copy.
- My answers (accepted, declined, and later done or cancelled) go into the outbox at once and
  are sent right away when the folder is free. The outbox is kept in settings.json, so
  nothing is lost if Questline closes while the folder is offline.
- **Ctrl+Z never takes back what the team already knows:** a quest that arrived stays, and
  sent / answered marks stay (team_carry, called after every undo / redo)."""
import json

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QInputDialog, QSystemTrayIcon

from . import team
from .config import INBOX
from .store import closed

TEAM_FIELDS = ("team_id", "from_name", "sent_to", "sent_state", "sent_at")
STATE_WORDS = {"accepted": "accepted", "declined": "declined", "done": "finished",
               "cancelled": "cancelled"}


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
        if self._closed or not self.team_joined():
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
        for fname, msg in messages:
            try:
                line, qid = self.team_apply(msg)
            except (KeyError, TypeError, ValueError):   # a damaged message: skip it
                line, qid = None, None
            self.team_handled.append(fname)
            if line:
                lines.append(line)
                changed = True
                self.rem_win.add_team(qid, line)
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
        qid = st.apply_answer(msg)
        if qid is None:
            return None, None
        line = "%s %s: %s" % (msg["from"], STATE_WORDS[msg["state"]], st.quests[qid]["title"])
        if msg.get("note"):
            line += " - " + msg["note"]
        return line, qid

    def team_tell(self, lines):
        """A Windows notification, the bell, and the message line."""
        self.statusBar().showMessage(lines[0], 10000)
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
        self.team_queue(q["from_name"], team.answer_message(
            q["team_id"], self.team_name(), q["from_name"], state, q["title"], self.now_fn(), note))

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
        quests stay gone. `before` = the quests just before. Returns True if it changed."""
        st, changed = self.store, False
        for qid in [i for i, q in st.quests.items()
                    if q["from_name"] and q["team_id"] in self.team_declined]:
            del st.quests[qid]
            changed = True
        for qid, old in before.items():
            tid = old.get("team_id")
            if not tid or (old["from_name"] and tid in self.team_declined):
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
        return changed
