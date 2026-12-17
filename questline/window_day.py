"""Tray, reminders, daily focus, end of day and the Excel report: the main window's day-to-day helpers.

Part of MainWindow (see window.py); split out of window.py in Phase 15."""

import os

from PySide6.QtCore import QUrl, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QApplication

from .store import History
from .icons import app_icon
from .reminders import pending, summary, remind_choices
from .reminders_ui import ReminderSettingsDialog
from .dialogs import ask_reminder
from .focus import morning_due
from .progress_ui import ProgressWindow
from .focus_ui import FocusDialog, FocusSettingsDialog
from . import endday
from .endday_ui import EndDayDialog, EndDaySettingsDialog
from .report_ui import ExportDialog, save_report
from . import parts
from . import backup


class DayMixin:
    # ---- tray icon and reminders
    def make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(app_icon(), self)
        tray.setToolTip("Questline")
        m = QMenu(self)
        m.addAction("Show Questline", self.bring_to_front)
        m.addAction("Mini window  (Ctrl+M)", self.toggle_mini)
        m.addAction("Reminders", self.show_reminders)
        m.addAction("Progress...  (Ctrl+P)", lambda: self.open_progress())
        m.addAction("Export to Excel...  (Ctrl+E)", lambda: self.open_export())
        m.addAction("Export backup  (Ctrl+Shift+S)", lambda: self.export_backup())
        m.addSeparator()
        m.addAction("Reminder settings...", self.reminder_settings)
        self.theme_menu(m, lambda text, fn, parent: parent.addAction(text, fn))
        m.addSeparator()
        m.addAction("Quit Questline", self.quit_app)
        tray.setContextMenu(m)
        self._tray_menu = m
        tray.activated.connect(lambda reason: self.bring_to_front()
                               if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.messageClicked.connect(self.show_reminders)
        tray.show()
        QApplication.instance().setQuitOnLastWindowClosed(False)   # the tray keeps it alive
        return tray

    def show_reminders(self):
        self.rem_win.show_quietly()
        self.rem_win.activateWindow()

    def update_bell(self):
        b = getattr(self, "btn_bell", None)
        if b is None:
            return
        n = self.rem_win.count() if getattr(self, "rem_win", None) is not None else 0
        b.setText(" %d" % n if n else "")
        b.setToolTip(parts.tip("bell_btn", "Reminders: %d waiting for you" % n if n
                               else "Reminders (none right now)"))
        b.setProperty("hot", bool(n))
        b.style().unpolish(b)
        b.style().polish(b)

    def check_reminders(self, now=None):
        """Every 20 s (and at start-up): show reminders that came due. Each is shown once."""
        if self._closed:                # the start-up check fired after the window was closed
            return []
        now = now or self.now_fn()
        cfg = self.settings.values
        show, quiet = pending(self.store, now, cfg)
        summ = summary(self.store, now, cfg)
        keys = [r.key for r in show] + quiet + ([summ[0]] if summ else [])
        if not keys:
            return []
        self.store.mark_reminded(keys, now)
        self.save()                     # not an undo step; a locked file is retried (v0.23.9)
        late = summ[1] if summ else []
        if not show and not late:
            return []
        self.rem_win.add(show, late)
        self.notify(show, late)
        return show

    def notify(self, show, late):
        st = self.store
        lines = ["%s - %s" % (st.quests[r.qid]["title"], r.text) for r in show[:3]]
        if len(show) > 3:
            lines.append("... and %d more" % (len(show) - 3))
        if late:
            lines.append("%d quest%s overdue" % (len(late), " is" if len(late) == 1 else "s are"))
        title = "Questline reminder" if len(show) + bool(late) == 1 else "Questline: %d reminders" % (
            len(show) + bool(late))
        if self.tray is not None:
            self.tray.showMessage(title, "\n".join(lines), QSystemTrayIcon.MessageIcon.Information, 10000)
        if self.settings.get("reminder_popup") or self.tray is None:
            self.rem_win.show_quietly()

    def reminder_settings(self):
        if ReminderSettingsDialog(self.rem_win if self.rem_win.isVisible() else self, self.settings,
                                  self.tray is not None).exec():
            self.statusBar().showMessage("Reminder settings saved.", 3000)
            self.check_reminders()

    def set_reminder(self, ids, when, quiet=False):
        """when: datetime / 'YYYY-MM-DDTHH:MM' / '' (remove). One undo step for all ids."""
        ids = [i for i in ids if i in self.store.quests]
        for qid in ids:
            self.store.set_reminder(qid, when)
        self.schedule_refresh()
        if not quiet and ids:
            if when:
                w = when if isinstance(when, str) else when.strftime("%Y-%m-%dT%H:%M")
                self.statusBar().showMessage("Reminder set for %s.  (Ctrl+Z to undo)"
                                             % w.replace("T", " "), 4000)
            else:
                self.statusBar().showMessage("Reminder removed.", 3000)

    def fill_remind_menu(self, menu, ids, add):
        now = self.now_fn()
        for label, when in remind_choices(now, self.settings.values):
            add("%s   (%s)" % (label, when.strftime("%a %H:%M")),
                lambda when=when: self.set_reminder(ids, when), menu)
        menu.addSeparator()
        add("Pick date and time...  (R)", lambda: self.pick_reminder(ids), menu)
        if any(self.store.quests[i]["remind_at"] for i in ids if i in self.store.quests):
            add("Remove reminder", lambda: self.set_reminder(ids, ""), menu)

    def pick_reminder(self, ids=None):
        ids = ids if ids is not None else self.sel_ids()
        ids = [i for i in ids if i in self.store.quests]
        if not ids:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        q = self.store.quests[ids[0]]
        title = q["title"] if len(ids) == 1 else "%d quests" % len(ids)
        r = ask_reminder(self, title, q["remind_at"] if len(ids) == 1 else "")
        if r is not None:
            self.set_reminder(ids, r)

    def remind_button_menu(self):
        q = self.current_quest()
        if q is None:
            return
        m = QMenu(self)
        acts = {}

        def add(text, fn, parent):
            a = parent.addAction(text)
            acts[a] = fn
            return a
        self.fill_remind_menu(m, [q["id"]], add)
        chosen = m.exec(self.remind_btn.mapToGlobal(self.remind_btn.rect().bottomLeft()))
        if chosen in acts:
            acts[chosen]()

    def complete_from_reminder(self, qid):
        q = self.store.quests.get(qid)
        if q is None:
            return True
        if self.store.status(qid) == "locked":
            self.statusBar().showMessage("Locked - finish the quests it requires first.", 4000)
            self.open_quest(qid)
            return False
        if self.set_done(qid, True) is False:  # v0.24.3: not finished after all
            return False
        self.statusBar().showMessage('Completed "%s".  (Ctrl+Z to undo)' % q["title"], 4000)
        return True

    def show_overdue(self):
        late = [qid for qid in self.store.quests if self.store.due_state(qid) == "overdue"]
        if late:
            self.open_quest(sorted(late, key=self.store.urgency_key)[0])
        self.filter_cat = "__overdue__"
        self.refresh_filter()
        self.apply_filter()
        self.bring_to_front()

    # ---- daily focus (Phase 11)
    def refresh_focus_button(self):
        done, total = self.store.focus_progress()
        self.btn_focus.setText("🎯 %d/%d" % (done, total) if total else "🎯")

    def new_day(self, today, refresh=True):
        """Start a new day if the saved one is older: the old day's log entry is written one
        last time (or as "no answer"), then the focus list starts empty. True if it changed.
        Whoever notices the new day first (the 30 s check, 🎯, 🌙) also starts a fresh undo
        history and redraws (v0.23.9: before, only the 30 s check did, so Ctrl+Z after 🎯
        could bring yesterday's focus list back)."""
        if self.store.focus["date"] and self.store.focus["date"] < today.isoformat():
            if self.end_dlg is not None:            # still open from yesterday: put it away
                self.end_dlg.close()
            old = self.focus_dlg                    # v0.23.9: so is yesterday's morning window,
            if old is not None:                     # without its answer landing in today
                self.focus_dlg = None
                old.close()
                old.deleteLater()
            try:
                endday.finish_day(self.store, self.settings.values, self.log_file, today)
            except OSError:
                pass                                # the log is a nice-to-have: never block the day
        changed = self.store.roll_day(today)
        if changed and refresh:
            self.flush_panel_edits()
            self.history = History(self.store.snapshot())   # undo never brings back yesterday
            self.save()
            self.refresh_all()
        return changed

    def check_day(self, now=None):
        """Every 30 s and at start-up: start a new day after midnight, open the morning
        window at 08:30 (or right after start, until 10:00) once a day, and the finish window
        at 16:00 (or later that evening, or at the overtime times)."""
        if self._closed:
            return False
        now = now or self.now_fn()
        self.new_day(now.date())
        if self.focus_dlg is None and morning_due(now, self.settings.values, self.store.daily):
            self.open_focus(now)
            return True
        if self.end_dlg is None and endday.end_due(now, self.settings.values, self.store.daily):
            self.open_end(now)
            return True
        self.team_morning(now)              # quests nobody answered (v0.23.2), once a day
        return False

    def open_focus(self, now=None):
        """The morning window: greeting, arrival time and today's focus picker."""
        if self.focus_dlg is not None:
            self.focus_dlg.show()
            self.focus_dlg.raise_()
            self.focus_dlg.activateWindow()
            return self.focus_dlg
        self.flush_panel_edits()
        now = now or self.now_fn()
        self.new_day(now.date())
        dlg = FocusDialog(self.store, self.settings, now)
        dlg.finished.connect(lambda result, d=dlg: self.focus_answered(d, bool(result)))
        self.focus_dlg = dlg
        self.save()                         # the day's greeting is remembered
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def focus_answered(self, dlg, done):
        if dlg is not self.focus_dlg:
            return
        self.focus_dlg = None
        self.store.daily["morning_asked"] = dlg.now.date().isoformat()
        if done:
            self.store.set_focus(dlg.picked_ids(), dlg.arrival())
            n = len(dlg.picked_ids())
            self.statusBar().showMessage("Today's focus: %d quest%s." % (n, "" if n == 1 else "s"), 4000)
        else:
            self.store.set_arrived(dlg.arrival())
        self.commit()
        self.save()                         # "asked today" is saved even when nothing else changed
        self.refresh_all()
        dlg.deleteLater()
        QTimer.singleShot(0, lambda: self.team_morning())     # then "No answer yet" (v0.23.2)

    def focus_menu(self, pos):
        m = QMenu(self)
        m.addAction("Pick today's focus...", lambda: self.open_focus())
        m.addAction("Focus settings...", self.focus_settings)
        m.exec(self.btn_focus.mapToGlobal(pos))

    def focus_settings(self):
        if FocusSettingsDialog(self.settings, self).exec():
            self.statusBar().showMessage("Focus settings saved.", 3000)

    # ---- end of day (Phase 12)
    def open_end(self, now=None):
        """The finish window: "How was your day?", a note and overtime. Also the 🌙 End day
        button: after Save it doesn't pop up again that day (unless overtime was picked)."""
        if self.end_dlg is not None:
            self.end_dlg.show()
            self.end_dlg.raise_()
            self.end_dlg.activateWindow()
            return self.end_dlg
        self.flush_panel_edits()
        now = now or self.now_fn()
        self.new_day(now.date())
        dlg = EndDayDialog(self.store, self.settings, now)
        self.save()                         # the day's farewell line is remembered
        dlg.finished.connect(lambda _r, d=dlg: self.end_answered(d))
        self.end_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def end_answered(self, dlg):
        if dlg is not self.end_dlg:
            return
        self.end_dlg = None
        now, d, cfg = self.now_fn(), self.store.daily, self.settings.values
        if dlg.action == "later":
            endday.snooze(d, cfg, dlg.day, now)
        else:
            endday.answer(d, cfg, dlg.day, now, dlg.mood(), dlg.note.text(), dlg.overtime,
                          dlg.feel())
            msg = "Day saved in the log book."
            if d["end_next"]:
                msg = "Saved. Questline asks again at %s." % d["end_next"]
            try:
                endday.write_entry(self.log_file, dlg.day, endday.entry_for(self.store, dlg.day))
            except OSError as e:
                msg = "Could not write the day log (%s)." % e
            if self.settings.get("end_report") != dlg.report_box.isChecked():
                self.settings.set("end_report", dlg.report_box.isChecked())
                self.settings.save()
            if dlg.report_box.isChecked():
                msg += "  " + self.end_report(now)
            self.statusBar().showMessage(msg, 8000)
        self.save()                         # what was asked today is kept over a restart
        dlg.deleteLater()
        self.egg_after_end()                # easter egg: the weekly question (v0.22)

    def end_report(self, now):
        """The finish window's "Also save the Excel report": same folder and chapters as the
        last export. The first time (no folder yet) the export window opens instead."""
        if not self.settings.get("report_folder"):
            self.open_export(now, note="Choose the folder for your daily report once; "
                                       "it's remembered for the next days.")
            return "Choose the report's folder in the export window."
        _, msg = save_report(self.store, self.settings, now)
        return msg

    # ---- Excel report (Phase 13)
    def open_progress(self):
        """The Progress page (v0.25, Ctrl+P): made the first time, then only shown again."""
        if self.progress_win is None:
            self.progress_win = ProgressWindow(self)
            self.progress_win.today = lambda: self.now_fn().date()
        self.flush_panel_edits()
        self.progress_win.open()
        return self.progress_win

    def open_export(self, now=None, note=""):
        if self.export_dlg is not None:
            self.export_dlg.show()
            self.export_dlg.raise_()
            self.export_dlg.activateWindow()
            return self.export_dlg
        self.flush_panel_edits()
        dlg = ExportDialog(self.store, self.settings, now or self.now_fn(), note=note,
                           now_fn=None if now else self.now_fn)
        dlg.exported.connect(lambda path: self.statusBar().showMessage(
            "Excel report saved: %s" % path, 8000))
        dlg.finished.connect(lambda _r, d=dlg: self.export_closed(d))
        dlg.share_requested.connect(self.team_open_share)          # v0.23.5
        self.export_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def export_closed(self, dlg):
        if dlg is self.export_dlg:
            self.export_dlg = None
            dlg.deleteLater()

    # ---- Export backup (Phase 15)
    def pick_backup_folder(self):
        """Ask where backups go; remembered in settings. Returns the folder or ""."""
        start = self.settings.get("backup_folder") or os.path.expanduser("~")
        folder = self.pick_folder_fn(start)
        if folder:
            self.settings.set("backup_folder", folder)
        return folder

    def export_backup(self, choose=False):
        """Save a dated copy of quests.json in the backup folder (asked the first time)."""
        self.flush_panel_edits()
        if not self.save():
            return None
        folder = self.settings.get("backup_folder")
        if choose or not folder or not os.path.isdir(folder):
            folder = self.pick_backup_folder()
            if not folder:
                return None
        try:
            path = backup.export(self.store.path, folder, self.now_fn())
        except OSError as e:
            self.statusBar().showMessage("Backup not saved: %s" % e, 8000)
            return None
        self.statusBar().showMessage("Backup saved: %s" % path, 8000)
        return path

    def end_menu(self, pos):
        m = QMenu(self)
        m.addAction("How was your day?...", lambda: self.open_end())
        m.addAction("Open the day log", self.open_log)
        m.addAction("Export to Excel...  (Ctrl+E)", lambda: self.open_export())
        m.addAction("End of day settings...", self.end_settings)
        m.exec(self.btn_end.mapToGlobal(pos))

    def open_log(self):
        if not os.path.exists(self.log_file):
            self.statusBar().showMessage("No day log yet: it starts with your first answer.", 5000)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.log_file))

    def end_settings(self):
        if EndDaySettingsDialog(self.settings, self).exec():
            self.statusBar().showMessage("End of day settings saved.", 3000)
