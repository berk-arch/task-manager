"""The admin password in the main window (v0.23.5): set it up, check it, change it.

Part of MainWindow (see window.py). The rules and the encryption are in teamlock.py, the window
in admin_ui.py. Everything that touches the team folder (and the slow password work) runs in
the background helper, so a click never waits."""
from .admin_ui import AdminWindow, check_text
from . import teamlock
from .theme import RED


class AdminMixin:
    admin_dlg = None

    def admin_open(self, mode=None):
        """Team report... (set up the password first if nobody did), or "change"."""
        if not self.team_joined() or self.team_admin is None:
            return None
        me = self.team_name()
        if mode is None:
            if self.team_admin == "":
                mode = "setup"
            elif self.team_admin == me:
                mode = "check"
            else:
                return None
        elif self.team_admin != me:
            return None
        if self.admin_dlg is not None:
            try:
                self.admin_dlg.close()
            except RuntimeError:            # already deleted
                pass
        dlg = AdminWindow(mode, self.team_win or self)
        dlg.btn_ok.clicked.connect(lambda: self.admin_ok(dlg))
        self.admin_dlg = dlg
        dlg.show()
        return dlg

    def admin_ok(self, dlg):
        bad = dlg.problem()
        if bad:
            dlg.error(bad)
            return
        vals = dlg.values()
        root, me, now = self.team_folder(), self.team_name(), self.now_fn()
        if dlg.mode == "setup":
            job = (teamlock.set_up, (root, me, self.team_pc, vals[0], now))
            dlg.busy("Making the padlock... (a few seconds)")
        elif dlg.mode == "check":
            job = (teamlock.check, (root, me, vals[0]))
            dlg.busy("Opening everyone's shared file...")
        else:
            job = (teamlock.change, (root, me, vals[0], vals[1], now))
            dlg.busy("Changing the password...")
        if not self.team.run(job[0], job[1], lambda ok, value: self.admin_done(dlg, ok, value)):
            dlg.error("The team folder is busy. Try again in a moment.")

    def admin_done(self, dlg, ok, value):
        self.team_set_offline(not ok)
        try:
            dlg.isVisible()
        except RuntimeError:                # the window was closed meanwhile
            dlg = None
        if not ok:
            if dlg is not None:
                dlg.error("Team: offline. %s" % value)
            return
        state, data = value
        if dlg is None:
            return
        if dlg.mode in ("setup", "change") and state in ("ok", "taken", "not admin", "wrong"):
            lock = data
            self.team_admin = lock["admin"] if lock else ""
        if state == "ok" and dlg.mode == "setup":
            self.team_published = None      # lock my own shared chapters at once
            self.team_publish()
            dlg.finished_ok("Done: you are the admin. Everyone's Questline locks its shared "
                            "chapters with your padlock within 10 minutes (while it runs).")
        elif state == "ok" and dlg.mode == "change":
            dlg.finished_ok("Password changed. The shared files stay readable.")
        elif state == "ok":
            dlg.finished_ok(check_text(data))
        elif state == "taken":
            dlg.error("%s set the admin password a moment ago." % self.team_admin)
        elif state == "wrong":
            dlg.error("Wrong password.", clear=True)
        else:
            dlg.error("You are not the admin of this team folder.")
        self.team_show_window()
        if state in ("taken", "not admin") and self.team_win is not None:
            self.team_win.say("Only %s makes team reports." % (self.team_admin or "the admin"),
                              RED)
