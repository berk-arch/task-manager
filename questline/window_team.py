"""The team in the main window (v0.23): joining, the Team window (Ctrl+T), the regular checks.

Part of MainWindow (see window.py). The folder rules are in team.py, the windows in
team_ui.py, and every folder access goes through the background helper (team_link.py), so a
slow network folder never makes a click wait. What it keeps on this PC is in settings.json:
your team name, the folder, and the PC you joined from (a settings.json copied to another PC
is noticed and asks again)."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel

from . import overview, team, parts
from .config import VERSION
from .overview_ui import OverviewWindow, ShareWindow
from .team_link import TeamLink
from .team_ui import JoinWindow, TeamWindow
from .theme import RED

FIRST_ASK_MS = 2500     # the welcome window waits until the main window has settled


class TeamMixin:
    team_auto = True    # open the join window by itself on the first start (tests turn it off)

    def setup_team(self):
        """Called once from __init__, after the window is built."""
        self.team = TeamLink(self)
        self.team_pc = team.pc_name()
        self.team_offline = False
        self.team_mail = 0                  # messages handled at the last mailbox check
        self.team_names = []                # the friends list, for "Send to..." (cached)
        self.team_handled = []              # message files applied: deleted at the next check
        self.team_declined = set()          # team ids I declined (undo never brings them back)
        self.team_taken_back = set()        # my quests I took back ("Cancel sending")
        self.noanswer_dlg = None            # the morning "No answer yet" window (v0.23.2)
        self.team_published = None          # the last summary written (v0.23.4): skip if same
        self.team_people = []               # the last list read for the Team window
        self.share_dlg = None
        self.overview_dlg = None
        self.store.listeners.append(self.team_event)
        self.team_note = ""                 # a problem worth telling (e.g. name moved)
        self.join_dlg = None
        self.team_win = None
        self.team_state = QLabel("Team: offline")
        self.team_state.setObjectName("teamState")
        self.team_state.setStyleSheet("color:%s; padding:0 8px;" % RED)
        parts.label(self.team_state, "team_state")
        self.team_state.hide()
        self.statusBar().addPermanentWidget(self.team_state)
        self.team_mail_timer = QTimer(self)
        self.team_mail_timer.timeout.connect(self.team_sync)
        self.team_seen_timer = QTimer(self)
        self.team_seen_timer.timeout.connect(self.team_seen)
        if self.team_joined():
            self.team_start()
        elif self.team_auto:
            QTimer.singleShot(FIRST_ASK_MS, self.team_first_start)

    # ---- what settings.json says
    def team_name(self):
        return self.settings.get("team_name")

    def team_folder(self):
        return self.settings.get("team_folder")

    def team_joined(self):
        """Joined from this PC. A settings.json copied from another PC doesn't count."""
        return bool(self.team_name() and self.team_folder()
                    and self.settings.get("team_pc") == self.team_pc)

    def team_first_start(self):
        """First start after the update (or this settings.json came from another PC)."""
        if self._closed or not self.team_auto or self.team_joined() or self.join_dlg is not None:
            return
        moved = bool(self.team_name()) and self.settings.get("team_pc") != self.team_pc
        if self.settings.get("team_asked") and not moved:
            return                          # "Not now" was answered: join from the Team window
        self.team_open_join()

    # ---- the regular checks (in the background)
    def team_start(self):
        self.team_seen()
        self.team_mail_timer.start(team.MAIL_EVERY_S * 1000)
        self.team_seen_timer.start(team.SEEN_EVERY_S * 1000)

    def team_stop(self):
        self.team_mail_timer.stop()
        self.team_seen_timer.stop()

    def team_seen(self):
        """Write "last seen" (every 10 minutes)."""
        if not self.team_joined():
            return
        self.team.run(team.touch, (self.team_folder(), self.team_name(), self.team_pc, VERSION,
                                   self.now_fn()), self.team_seen_done)

    def team_seen_done(self, ok, value):
        self.team_set_offline(not ok)
        if not ok:
            return
        if value == "moved":
            self.team_note = ("“%s” is now used on another PC. Team > Change... to fix it."
                              % self.team_name())
            self.team_stop()
        elif value == "gone":
            self.team_note = "Your team profile is missing. Team > Change... to join again."
        else:
            self.team_note = ""
            # the friends list for "Send to...": read with "last seen", every 10 minutes
            self.team.run(team.people, (self.team_folder(),), self.team_names_done)
        self.team_show_window()

    def team_names_done(self, ok, value):
        if ok:
            self.team_names = [p["name"] for p in value]
            self.team_publish()             # then my summary, if it changed (v0.23.4)

    # ---- the team overview (v0.23.4)
    def team_publish(self, retry=0):
        """Write my overview.json when it changed (with "last seen", and after Share...)."""
        if self._closed or not self.team_joined():
            return
        summary = overview.build(self.store, self.settings.get("team_share"), self.team_name())
        if summary == self.team_published:
            return
        data = overview.stamped(summary, self.now_fn())
        if self.team.run(team.write_overview, (self.team_folder(), self.team_name(), data),
                         lambda ok, value: self.team_published_done(ok, summary)):
            return
        if retry < 5:                       # the helper is busy: try again in a moment
            QTimer.singleShot(2000, lambda: self.team_publish(retry + 1))

    def team_published_done(self, ok, summary):
        self.team_set_offline(not ok)
        if ok:
            self.team_published = summary

    def team_open_share(self):
        if self.share_dlg is not None and _alive(self.share_dlg):
            self.share_dlg.raise_()
            return self.share_dlg
        dlg = ShareWindow(overview.shareable(self.store), self.settings.get("team_share"),
                          self.team_win or self)
        dlg.btn_save.clicked.connect(lambda: self.team_share_saved(dlg))
        self.share_dlg = dlg
        dlg.show()
        return dlg

    def team_share_saved(self, dlg):
        self.settings.set("team_share", dlg.ticked())
        dlg.close()
        self.share_dlg = None
        self.team_publish()
        self.team_show_window()

    def team_open_overview(self, name=None):
        w = self.team_win
        name = name or (w.picked() if w is not None else None)
        p = next((p for p in self.team_people if p["name"] == name), None)
        if p is None:
            return None
        if self.overview_dlg is None or not _alive(self.overview_dlg):
            self.overview_dlg = OverviewWindow(self.team_win or self)
        data = p.get("overview")
        now = self.now_fn()
        when = overview.updated_text(data, now) if isinstance(data, dict) else ""
        self.overview_dlg.show_person(name, data, when or "?", now)
        self.overview_dlg.show()
        self.overview_dlg.raise_()
        return self.overview_dlg

    def team_check_mail(self):
        """The 30-second mailbox check (see window_team_mail.team_sync)."""
        self.team_sync()

    def team_set_offline(self, off):
        """A quiet "Team: offline" at the bottom right; tried again at the next check."""
        if self._closed or off == self.team_offline:
            return
        self.team_offline = off
        self.team_state.setVisible(off)
        self.team_show_window()

    # ---- joining
    def team_open_join(self):
        if self.join_dlg is not None:
            self.join_dlg.show()
            self.join_dlg.raise_()
            self.join_dlg.activateWindow()
            return self.join_dlg
        first = not self.team_name()
        dlg = JoinWindow(self.team_name() or team.windows_user(), self.team_folder(),
                         parent=self, first=first)
        dlg.btn_join.clicked.connect(lambda: self.team_join_clicked(dlg))
        dlg.btn_later.clicked.connect(lambda: self.team_not_now(dlg))
        dlg.btn_me.clicked.connect(lambda: self.team_do_join(dlg))
        dlg.btn_other.clicked.connect(lambda: self.team_someone_else(dlg))
        dlg.destroyed.connect(lambda *_: self._team_join_gone())
        self.join_dlg = dlg
        dlg.show()
        dlg.raise_()
        return dlg

    def _team_join_gone(self):
        self.join_dlg = None

    def team_not_now(self, dlg):
        self.settings.set("team_asked", True)
        self.settings.save()
        dlg.close()

    def team_join_clicked(self, dlg):
        name = team.clean_name(dlg.name.text())
        folder = dlg.folder.text().strip().strip('"')
        if not name:
            dlg.error("Type your name (letters, numbers, spaces).")
            return
        if not folder:
            dlg.error("Paste the team folder your team lead sent you.")
            return
        dlg.name.setText(name)
        dlg.folder.setText(folder)
        dlg.busy("Checking the folder...")
        if not self.team.run(team.lookup, (folder, name),
                             lambda ok, v: self.team_looked(dlg, ok, v)):
            dlg.error("The team folder is still busy. Try again in a few seconds.")

    def team_looked(self, dlg, ok, prof):
        if not _alive(dlg):
            return
        if not ok:
            dlg.error("%s\nCheck the folder, or press Not now and join later (Ctrl+T)." % prof)
            return
        name = dlg.name.text()
        if prof is not None and prof.get("pc") and prof["pc"] != self.team_pc:
            dlg.ask_same(name, prof["pc"])
            return
        self.team_do_join(dlg)

    def team_someone_else(self, dlg):
        dlg.ask.hide()
        dlg.error("Then please pick another name, e.g. add your surname.")
        dlg.name.setFocus()
        dlg.name.selectAll()

    def team_do_join(self, dlg):
        name, folder = dlg.name.text(), dlg.folder.text()
        dlg.busy("Joining...")
        if not self.team.run(team.join, (folder, name, self.team_pc, VERSION, self.now_fn()),
                             lambda ok, v: self.team_joined_done(dlg, name, folder, ok, v)):
            dlg.error("The team folder is still busy. Try again in a few seconds.")

    def team_joined_done(self, dlg, name, folder, ok, value):
        if not ok:
            if _alive(dlg):
                dlg.error("%s\nNothing was changed." % value)
            return
        s = self.settings
        s.set("team_name", name)
        s.set("team_folder", folder)
        s.set("team_pc", self.team_pc)
        s.set("team_asked", True)
        s.save()
        self.team_note = ""
        self.team_set_offline(False)
        if _alive(dlg):
            dlg.close()
        self.statusBar().showMessage("Team: you joined as %s." % name, 8000)
        self.team_names = []
        self.team_stop()
        self.team_mail_timer.start(team.MAIL_EVERY_S * 1000)
        self.team_seen_timer.start(team.SEEN_EVERY_S * 1000)
        self.team_show_window()
        if self.team_win is not None and self.team_win.isVisible():
            self.team_refresh_people()
        else:
            self.team_seen()                # also fills the friends list for "Send to..."

    # ---- the Team window (Ctrl+T)
    def open_team(self):
        if self.team_win is None:
            w = TeamWindow(self)
            w.btn_change.clicked.connect(self.team_open_join)
            w.btn_refresh.clicked.connect(self.team_refresh_people)
            w.btn_share.clicked.connect(self.team_open_share)
            w.btn_look.clicked.connect(lambda: self.team_open_overview())
            w.list.itemDoubleClicked.connect(lambda *_: self.team_open_overview())
            self.team_win = w
        self.team_show_window()
        self.team_win.show()
        self.team_win.raise_()
        self.team_win.activateWindow()
        self.team_refresh_people()
        return self.team_win

    def team_show_window(self):
        w = self.team_win
        if w is None:
            return
        joined = self.team_joined()
        w.show_me(self.team_name() if joined else "", self.team_pc, self.team_folder())
        w.btn_share.setEnabled(joined)
        ids = {c for c, _ in overview.shareable(self.store)}
        w.show_shared(len([c for c in self.settings.get("team_share") if c in ids])
                      if joined else 0)
        if self.team_note:
            w.say(self.team_note, RED)
        elif joined and self.team_offline:
            w.say("Team: offline. The folder can't be reached right now.", RED)

    def team_refresh_people(self):
        """The friends list is read only when the Team window opens (or Refresh)."""
        w = self.team_win
        if w is None or not w.isVisible():
            return
        if not self.team_joined():
            w.show_people([])
            w.say("")
            return
        w.say("Reading the team folder...")
        if not self.team.run(team.people_overviews, (self.team_folder(),), self.team_people_done):
            w.say("The team folder is busy. Press Refresh in a moment.")

    def team_people_done(self, ok, value):
        w = self.team_win
        if w is None:
            return
        self.team_set_offline(not ok)
        if not ok:
            w.say("Team: offline. %s" % value, RED)
            return
        now = self.now_fn()
        me = self.team_name()
        self.team_names = [p["name"] for p in value]
        self.team_people = value
        rows = []
        for p in value:
            seen = team.seen_text(p.get("last_seen", ""), now)
            n_open, late = overview.counts(p.get("overview"), now)
            rows.append((p["name"], team.joined_text(p.get("joined", "")), seen,
                         p["name"] == me, seen == "active now", n_open, late))
        w.show_people(rows)
        if self.team_note:
            w.say(self.team_note, RED)
        else:
            w.say("%d %s in the team" % (len(rows), "person" if len(rows) == 1 else "people"))

    def team_close_all(self):
        self.team_stop()
        self.team.stop()
        for d in (self.join_dlg, self.share_dlg, self.overview_dlg, self.team_win,
                  self.noanswer_dlg):
            if d is not None and _alive(d):
                d.close()


def _alive(w):
    try:
        w.isVisible()
        return True
    except RuntimeError:            # already deleted
        return False
