"""The Reminders window (always on top, lists what came up) and the reminder settings."""
import datetime

from PySide6.QtCore import Qt, QTime
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QFrame, QMenu, QCheckBox, QComboBox, QRadioButton,
                               QApplication)

from .dialogs import TimeBox, ask_reminder
from .reminders import snooze_choices, BEFORE_CHOICES
from .store import parse_time, closed
from .theme import PANEL, CARD, RED, BORDER, TEXT


class ReminderWindow(QWidget):
    """Shows reminders that came up. Each row: Open / Done / Snooze / dismiss.
    Rows stay until you act on them, so a reminder can't be missed while you were away."""

    def __init__(self, main):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.main = main
        self.items = []             # dicts: {"kind": "quest", "qid", "text"} or {"kind": "summary", "qids"}
        self.setWindowTitle("Questline - Reminders window")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("remWin")
        self.setStyleSheet("#remWin{background:%s;} #remRow{background:%s;border:1px solid %s;"
                           "border-radius:8px;} #remRow QLabel{background:transparent;}"
                           % (PANEL, CARD, BORDER))
        self.resize(380, 300)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)
        self.head = QLabel("REMINDERS")
        self.head.setObjectName("h")
        v.addWidget(self.head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.body.setObjectName("remWin")
        self.rows = QVBoxLayout(self.body)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(6)
        self.scroll.setWidget(self.body)
        v.addWidget(self.scroll, 1)
        bottom = QHBoxLayout()
        b_set = QPushButton("Settings...")
        b_set.clicked.connect(main.reminder_settings)
        self.b_clear = QPushButton("Dismiss all")
        self.b_clear.clicked.connect(self.clear)
        bottom.addWidget(b_set)
        bottom.addStretch(1)
        bottom.addWidget(self.b_clear)
        v.addLayout(bottom)
        self.rebuild()

    # ---- content
    def add(self, reminders, overdue=None):
        """New reminders go on top; a quest already listed is moved up with its new text."""
        new = []
        for r in reminders:
            new.append({"kind": "quest", "qid": r.qid, "text": r.text})
        if overdue:
            new.append({"kind": "summary", "qids": list(overdue)})
        qids = {n["qid"] for n in new if n["kind"] == "quest"}
        keep = [i for i in self.items if not (i["kind"] == "quest" and i["qid"] in qids)
                and not (overdue and i["kind"] == "summary")]
        self.items = new + keep
        self.rebuild()

    def add_team(self, qid, text):
        """A team message (v0.23.1): "New from Berk: ...", "Ahmet accepted: ...". On top."""
        self.items.insert(0, {"kind": "team", "qid": qid, "text": text})
        self.rebuild()

    def remove(self, item):
        if item in self.items:
            self.items.remove(item)
        self.rebuild()

    def clear(self):
        self.items = []
        self.rebuild()
        self.hide()

    def prune(self):
        """Drop rows of quests that were deleted or completed meanwhile."""
        st = self.main.store
        before = len(self.items)
        out = []
        for i in self.items:
            if i["kind"] == "quest":
                q = st.quests.get(i["qid"])
                if q is None or closed(q):
                    continue
            elif i["kind"] == "team":
                if i["qid"] is not None and i["qid"] not in st.quests:   # declined or deleted
                    continue
            else:
                i["qids"] = [x for x in i["qids"] if x in st.quests and not closed(st.quests[x])]
                if not i["qids"]:
                    continue
            out.append(i)
        self.items = out
        if len(out) != before:
            self.rebuild()

    def count(self):
        return len(self.items)

    def rebuild(self):
        while self.rows.count():
            it = self.rows.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        for item in self.items:
            self.rows.addWidget(self.make_row(item))
        if not self.items:
            empty = QLabel("Nothing to remind you of right now.")
            empty.setObjectName("muted")
            self.rows.addWidget(empty)
        self.rows.addStretch(1)
        self.head.setText("REMINDERS (%d)" % len(self.items) if self.items else "REMINDERS")
        self.b_clear.setEnabled(bool(self.items))
        self.main.update_bell()

    def make_row(self, item):
        st = self.main.store
        row = QFrame()
        row.setObjectName("remRow")
        v = QVBoxLayout(row)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(4)
        buttons = QHBoxLayout()
        buttons.setSpacing(6)

        def btn(text, fn, tip=""):
            b = QPushButton(text)
            b.setObjectName("miniBtn")
            b.setToolTip(tip)
            b.clicked.connect(fn)
            buttons.addWidget(b)
            return b

        if item["kind"] == "quest":
            q = st.quests.get(item["qid"])
            title = q["title"] if q else "(deleted quest)"
            t = QLabel(title)
            t.setWordWrap(True)
            t.setStyleSheet("font-weight:600;color:%s;" % TEXT)
            ch = st.chapter(q["chapter"]) if q else None
            info = QLabel(item["text"] + ("  ·  " + ch["name"] if ch else ""))
            info.setObjectName("muted")
            info.setWordWrap(True)
            v.addWidget(t)
            v.addWidget(info)
            qid = item["qid"]
            btn("Open", lambda: self.main.open_quest(qid), "Show it on the map")
            btn("Done", lambda: self.done(item), "Complete the quest")
            sn = QPushButton("Snooze")
            sn.setObjectName("miniBtn")
            sn.setToolTip("Remind me again later")
            sn.clicked.connect(lambda: self.snooze_menu(item, sn))
            buttons.addWidget(sn)
        elif item["kind"] == "team":
            t = QLabel(item["text"])
            t.setWordWrap(True)
            t.setStyleSheet("font-weight:600;color:%s;" % TEXT)
            v.addWidget(t)
            qid = item["qid"]
            if qid is not None:                     # a team message (v0.23.8) has no quest
                btn("Open", lambda: self.main.open_quest(qid), "Show it on the map")
        else:
            n = len(item["qids"])
            t = QLabel("%d quest%s overdue" % (n, " is" if n == 1 else "s are"))
            t.setStyleSheet("font-weight:600;color:%s;" % RED)
            names = [st.quests[x]["title"] for x in item["qids"][:3]]
            info = QLabel("\n".join("• " + s for s in names) + ("\n… and %d more" % (n - 3) if n > 3 else ""))
            info.setObjectName("muted")
            info.setWordWrap(True)
            v.addWidget(t)
            v.addWidget(info)
            btn("Show", self.main.show_overdue, "Open the first one and fade out everything else")
        buttons.addStretch(1)
        x = btn("✕", lambda: self.remove(item), "Dismiss")
        x.setFixedWidth(28)
        v.addLayout(buttons)
        return row

    # ---- actions
    def done(self, item):
        if self.main.complete_from_reminder(item["qid"]):
            self.remove(item)

    def snooze_menu(self, item, button):
        m = QMenu(self)
        now = datetime.datetime.now()
        for label, when in snooze_choices(now, self.main.settings.values):
            m.addAction(label, lambda when=when: self.snooze(item, when))
        m.addSeparator()
        m.addAction("Pick date and time...", lambda: self.snooze(item, None))
        m.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def snooze(self, item, when):
        q = self.main.store.quests.get(item["qid"])
        if q is None:
            self.remove(item)
            return
        if when is None:
            r = ask_reminder(self, q["title"], q["remind_at"])
            if not r:
                return
            when = r
        self.main.set_reminder([item["qid"]], when, quiet=True)
        self.remove(item)
        if isinstance(when, datetime.datetime):
            when = when.strftime("%Y-%m-%dT%H:%M")
        self.main.statusBar().showMessage('Snoozed "%s" until %s' % (q["title"], when.replace("T", " ")), 5000)

    def show_quietly(self):
        """Show in the bottom-right corner without taking the keyboard from what you're doing.
        (WA_ShowWithoutActivating does that on Windows; some platforms ignore it, so the window
        that had the keyboard gets it back.)"""
        before = QApplication.activeWindow()
        if not self.isVisible():
            scr = (self.main.screen() or QApplication.primaryScreen()).availableGeometry()
            self.move(scr.right() - self.width() - 16, scr.bottom() - self.height() - 16)
        self.show()
        self.raise_()
        if before is not None and before is not self and QApplication.activeWindow() is self:
            before.activateWindow()


class ReminderSettingsDialog(QDialog):
    def __init__(self, parent, settings, tray_available):
        super().__init__(parent)
        self.settings = settings
        g = settings.get
        self.setWindowTitle("Reminder settings")
        self.setStyleSheet("QDialog{background:%s;}" % PANEL)
        v = QVBoxLayout(self)
        v.setSpacing(10)

        def time_box(key):
            t = parse_time(g(key))
            b = TimeBox()
            b.setDisplayFormat("HH:mm")
            b.setTime(QTime(t.hour, t.minute))
            b.setMinimumWidth(80)
            return b

        def row(*widgets):
            h = QHBoxLayout()
            for w in widgets:
                h.addWidget(w)
            h.addStretch(1)
            v.addLayout(h)

        self.on = QCheckBox("Reminders on")
        self.on.setChecked(g("reminders_on"))
        v.addWidget(self.on)
        self.morning = QCheckBox("On the day a quest is due, from")
        self.morning.setChecked(g("remind_due_morning"))
        self.morning_t = time_box("morning_time")
        row(self.morning, self.morning_t)
        self.before = QComboBox()
        for n, label in BEFORE_CHOICES:
            self.before.addItem(label, n)
        self.before.setCurrentIndex(max(0, self.before.findData(g("remind_before_min"))))
        lb = QLabel("Before a due time:")
        row(lb, self.before)
        self.summ = QCheckBox("Daily list of overdue quests at")
        self.summ.setChecked(g("summary_on"))
        self.summ_t = time_box("summary_time")
        row(self.summ, self.summ_t)
        self.w_start, self.w_end = time_box("work_start"), time_box("work_end")
        row(QLabel("Working hours:"), self.w_start, QLabel("to"), self.w_end)
        self.weekends = QCheckBox("Also on Saturday and Sunday")
        self.weekends.setChecked(g("work_weekends"))
        v.addWidget(self.weekends)
        note = QLabel("Deadline reminders and the daily list wait for working hours.\n"
                      "Reminders you set on a quest come at their time, always.")
        note.setObjectName("muted")
        v.addWidget(note)
        self.popup = QCheckBox("Also open the Reminders window (not only the Windows notification)")
        self.popup.setChecked(g("reminder_popup"))
        v.addWidget(self.popup)
        v.addWidget(QLabel("When I close the main window:"))
        self.to_tray = QRadioButton("Keep Questline running in the tray (reminders keep working)")
        self.to_quit = QRadioButton("Quit Questline")
        (self.to_tray if g("close_to_tray") else self.to_quit).setChecked(True)
        if not tray_available:
            self.to_tray.setEnabled(False)
            self.to_tray.setText(self.to_tray.text() + "  - no tray on this PC")
        v.addWidget(self.to_tray)
        v.addWidget(self.to_quit)
        info = QLabel("Reminders only come while Questline is running. To start it with Windows, "
                      "see start_questline.bat next to quest_tracker.py.")
        info.setObjectName("muted")
        info.setWordWrap(True)
        v.addWidget(info)
        self.error = QLabel("")
        self.error.setStyleSheet("color:%s;" % RED)
        v.addWidget(self.error)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Save")
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.save)
        bottom.addWidget(cancel)
        bottom.addWidget(ok)
        v.addLayout(bottom)

    def save(self):
        hm = lambda b: b.time().toString("HH:mm")       # noqa: E731
        if hm(self.w_end) <= hm(self.w_start):
            self.error.setText("Working hours must end after they start.")
            return
        s = self.settings
        s.set("reminders_on", self.on.isChecked())
        s.set("remind_due_morning", self.morning.isChecked())
        s.set("morning_time", hm(self.morning_t))
        s.set("remind_before_min", self.before.currentData())
        s.set("summary_on", self.summ.isChecked())
        s.set("summary_time", hm(self.summ_t))
        s.set("work_start", hm(self.w_start))
        s.set("work_end", hm(self.w_end))
        s.set("work_weekends", self.weekends.isChecked())
        s.set("reminder_popup", self.popup.isChecked())
        s.set("close_to_tray", self.to_tray.isChecked())
        s.save()
        self.accept()

