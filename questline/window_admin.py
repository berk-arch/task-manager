"""The admin in the main window: the password (v0.23.5) and the team report (v0.23.6).

Part of MainWindow (see window.py). The rules and the encryption are in teamlock.py, the window
in admin_ui.py. Everything that touches the team folder (and the slow password work) runs in
the background helper, so a click never waits."""
import os

from .admin_ui import AdminWindow, check_text
from . import overview, report, teamlock, teamreport
from .report_ui import NEEDS_OPENPYXL
from .team_link import TIMEOUT_S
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
                mode = "report"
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
        if mode == "report":
            dlg.set_folder(self.settings.get("report_folder") or report.default_folder(),
                           teamreport.file_name(self.now_fn().date()))
            dlg.btn_folder.clicked.connect(lambda: self.admin_change_folder(dlg))
        self.admin_dlg = dlg
        dlg.show()
        return dlg

    def admin_change_folder(self, dlg):
        start = dlg.folder if os.path.isdir(dlg.folder) else report.default_folder()
        picked = dlg.pick_folder_fn(start)
        if picked:
            folder = os.path.normpath(picked)
            self.settings.set("report_folder", folder)      # the same folder as Ctrl+E
            self.settings.save()
            dlg.set_folder(folder, teamreport.file_name(self.now_fn().date()))

    def admin_ok(self, dlg, replace=False):
        bad = dlg.problem()
        if bad:
            dlg.error(bad)
            return
        vals = dlg.values()
        root, me, now = self.team_folder(), self.team_name(), self.now_fn()
        if dlg.mode == "setup":
            job = (teamlock.set_up, (root, me, self.team_pc, vals[0], now))
            dlg.busy("Making the padlock... (a few seconds)")
        elif dlg.mode == "report":
            if not report.have_openpyxl():
                dlg.error(NEEDS_OPENPYXL)
                return
            share = self.settings.get("team_share")
            mine = overview.build(self.store, share, me) if share else None     # fresh
            job = (teamreport.make, (root, dlg.folder, me, vals[0], mine,
                                     overview.build_sent(self.store), now, replace))
            dlg.busy("Opening everyone's shared file and writing the report...")
        else:
            job = (teamlock.change, (root, me, vals[0], vals[1], now))
            dlg.busy("Changing the password...")
        limit = teamreport.TIME_LIMIT_S if dlg.mode == "report" else TIMEOUT_S
        if not self.team.run(job[0], job[1], lambda ok, value: self.admin_done(dlg, ok, value),
                             limit):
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
        elif state == "saved":                          # v0.23.6: the team report
            path, people = data
            dlg.path = path
            dlg.finished_ok(check_text([(p["name"], p["state"], p["detail"]) for p in people],
                                       os.path.basename(path)))
            dlg.show_done(True)
            self.statusBar().showMessage("Team report saved: %s" % path, 8000)
        elif state == "exists":
            if dlg.confirm_fn(data):
                self.admin_ok(dlg, replace=True)
                return
            dlg.error("Not saved: the file that was already there is kept.")
        elif state == "no folder":
            dlg.error("The folder isn't available (%s). Choose another one with Change "
                      "folder…" % data)
        elif state == "not saved":
            dlg.error("Couldn't save the team report (%s). If the file is open in Excel, "
                      "close it and try again." % data)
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
