"""The finish window (Phase 12): "How was your day?", a note, overtime; and its settings."""
import datetime

from PySide6.QtCore import Qt, QTime
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                               QPushButton, QLineEdit, QButtonGroup, QCheckBox, QFormLayout,
                               QFrame)

from .dialogs import TimeBox
from .endday import (MOODS, FEELINGS, overtime_options, ask_time_for, closed_on, LATER_MIN,
                     farewell, is_arabic)
from .focus_ui import long_day
from .settings import end_times_ok
from .eggs import is_friday, WEEKEND_LINE
from .theme import TEAL, DANGER


class EndDayDialog(QDialog):
    """Not modal, stays on top. The owner reads `action` when it closes:
    "save", "overtime" (one of the overtime buttons; `overtime` holds the time) or "later"
    (the Later button, or the window was closed)."""

    def __init__(self, store, settings, now=None, parent=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.store, self.settings = store, settings
        self.now = now or datetime.datetime.now()
        self.day = self.now.date()
        self.action = "later"
        d = store.daily
        mine = d.get("end_day") == self.day.isoformat()
        self.overtime = d.get("end_overtime", "") if mine else ""
        self.setObjectName("endDlg")
        self.setWindowTitle("Questline - End-of-day window")
        self.resize(560, 0)

        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        self.weekend = None
        if is_friday(self.day):                 # easter egg (v0.22)
            self.weekend = QLabel(WEEKEND_LINE)
            self.weekend.setObjectName("weekendLine")
            self.weekend.setStyleSheet("color:%s; font-weight:700; font-size:14px;" % TEAL)
            v.addWidget(self.weekend)
        hello = QLabel("How was your day?")
        hello.setObjectName("focusHello")
        v.addWidget(hello)
        bye = farewell(d, self.day)
        self.bye = QLabel(bye)
        self.bye.setObjectName("byeLine")
        if is_arabic(bye):                      # Arabic reads right to left
            self.bye.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute)
        v.addWidget(self.bye)
        done, total = store.focus_progress() if store.focus["date"] == self.day.isoformat() else (0, 0)
        n = len(closed_on(store.quests, self.day))
        bits = [long_day(self.day)]
        if total:
            bits.append("Focus: %d of %d done" % (done, total))
        bits.append("%d quest%s closed today" % (n, "" if n == 1 else "s"))
        self.summary = QLabel("   ·   ".join(bits))
        self.summary.setObjectName("muted")
        v.addWidget(self.summary)

        # ---- productivity (pick one) and feeling (optional)
        v.addWidget(self.heading("Productivity"))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.moods = QButtonGroup(self)
        self.moods.setExclusive(True)
        self.mood_btns = {}
        for i, (key, emoji, label) in enumerate(MOODS):
            b = self.answer_button(emoji, label)
            self.moods.addButton(b)
            self.mood_btns[key] = b
            b.toggled.connect(self.update_buttons)
            grid.addWidget(b, 0, i)
        v.addLayout(grid)
        v.addWidget(self.heading("How do you feel?  (optional)"))
        frow = QGridLayout()
        frow.setSpacing(6)
        self.feel_btns = {}
        for i, (key, emoji, label) in enumerate(FEELINGS):
            b = self.answer_button(emoji, label)
            b.toggled.connect(lambda on, k=key: self.on_feel(k, on))
            self.feel_btns[key] = b
            frow.addWidget(b, 0, i)
        v.addLayout(frow)

        self.note = QLineEdit(d.get("end_note", "") if mine else "")
        self.note.setPlaceholderText("Note (optional), e.g. lots of meetings")
        self.note.setMaxLength(300)
        v.addWidget(self.note)

        # ---- overtime
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setObjectName("sep")
        v.addWidget(line)
        orow = QHBoxLayout()
        orow.setSpacing(8)
        lab = QLabel("Staying late?")
        lab.setStyleSheet("font-weight:700;")
        orow.addWidget(lab)
        self.ot_btns = {}
        for leave, ask in overtime_options(settings.values):
            b = QPushButton("I'll leave at %s" % leave)
            b.setToolTip("Saves your answer so far; this window comes back at %s" % ask)
            b.clicked.connect(lambda _=False, t=leave: self.pick_overtime(t))
            self.ot_btns[leave] = b
            orow.addWidget(b)
        self.btn_ot_other = QPushButton("Other time…")
        self.btn_ot_other.setToolTip("Leave at a time of your own")
        self.btn_ot_other.clicked.connect(self.show_other_time)
        orow.addWidget(self.btn_ot_other)
        orow.addStretch(1)
        v.addLayout(orow)
        crow = QHBoxLayout()                # "Other time…": a time box and "Leave then"
        crow.setSpacing(8)
        self.ot_time = TimeBox()
        self.ot_time.setDisplayFormat("HH:mm")
        self.ot_time.timeChanged.connect(self.update_custom_tip)
        self.btn_ot_custom = QPushButton("Leave then")
        self.btn_ot_custom.clicked.connect(
            lambda: self.pick_overtime(self.ot_time.time().toString("HH:mm")))
        for w in (self.ot_time, self.btn_ot_custom):
            w.setVisible(False)
            crow.addWidget(w)
        crow.addStretch(1)
        v.addLayout(crow)
        srow = QHBoxLayout()
        self.ot_state = QLabel("")
        self.ot_state.setObjectName("muted")
        srow.addWidget(self.ot_state, 1)
        self.btn_no_ot = QPushButton("No overtime")
        self.btn_no_ot.setToolTip("You're leaving on time after all")
        self.btn_no_ot.clicked.connect(self.clear_overtime)
        srow.addWidget(self.btn_no_ot)
        v.addLayout(srow)

        self.report_box = QCheckBox("Also save the Excel report")
        self.report_box.setToolTip("Save writes today's open quests report too, in the same folder "
                                   "and with the same chapters as your last export (Ctrl+E)")
        self.report_box.setChecked(settings.get("end_report"))
        foot = QHBoxLayout()
        foot.addWidget(self.report_box)
        foot.addStretch(1)
        b_later = QPushButton("Later")
        b_later.setToolTip("Ask again in %d minutes" % LATER_MIN)
        b_later.clicked.connect(self.reject)
        self.btn_save = QPushButton("Save")
        self.btn_save.setObjectName("primary")
        self.btn_save.setDefault(True)
        self.btn_save.setToolTip("Write today's entry in the log book (questline_log.txt)")
        self.btn_save.clicked.connect(self.save)
        foot.addWidget(b_later)
        foot.addWidget(self.btn_save)
        v.addLayout(foot)
        if mine and d.get("end_mood") in self.mood_btns:     # the answer so far
            self.mood_btns[d["end_mood"]].setChecked(True)
        if mine and d.get("end_feel") in self.feel_btns:
            self.feel_btns[d["end_feel"]].setChecked(True)
        self.update_buttons()

    @staticmethod
    def heading(text):
        lab = QLabel(text)
        lab.setStyleSheet("font-weight:700; margin-top:4px;")
        return lab

    def answer_button(self, emoji, label):
        b = QPushButton("%s\n%s" % (emoji, label))
        b.setObjectName("moodBtn")
        b.setCheckable(True)
        b.setMinimumHeight(54)
        return b

    def on_feel(self, key, on):
        """Like radio buttons, but clicking the picked one again clears it (it's optional)."""
        if on:
            for k, b in self.feel_btns.items():
                if k != key and b.isChecked():
                    b.setChecked(False)

    def feel(self):
        return next((k for k, b in self.feel_btns.items() if b.isChecked()), "")

    def mood(self):
        return next((k for k, b in self.mood_btns.items() if b.isChecked()), "")

    def update_buttons(self, *_):
        self.btn_save.setEnabled(bool(self.mood()) or bool(self.overtime))
        for leave, b in self.ot_btns.items():
            b.setEnabled(leave != self.overtime)
        if self.overtime:
            ask = ask_time_for(self.settings.values, self.overtime)
            more = "  (this window comes back at %s)" % ask if ask and self.now.strftime("%H:%M") < ask else ""
            self.ot_state.setText("Overtime: until %s%s" % (self.overtime, more))
        else:
            self.ot_state.setText("No overtime today.")
        self.btn_no_ot.setVisible(bool(self.overtime))

    def show_other_time(self):
        """Show the time box, starting at your current leave time or an hour from now."""
        start = self.overtime or (self.now + datetime.timedelta(hours=1)).strftime("%H:%M")
        self.ot_time.setTime(QTime.fromString(start, "HH:mm"))
        for w in (self.ot_time, self.btn_ot_custom):
            w.setVisible(True)
        self.btn_ot_other.setVisible(False)
        self.update_custom_tip()
        self.ot_time.setFocus()

    def update_custom_tip(self, *_):
        leave = self.ot_time.time().toString("HH:mm")
        ask = ask_time_for(self.settings.values, leave)
        self.btn_ot_custom.setToolTip("Saves your answer so far; this window comes back at %s" % ask
                                      if ask else "Saves your answer so far")

    def pick_overtime(self, leave):
        self.overtime = leave
        self.action = "overtime"
        self.accept()

    def clear_overtime(self):
        self.overtime = ""
        self.update_buttons()

    def save(self):
        self.action = "save"
        self.accept()

    def reject(self):
        self.action = "later"
        super().reject()


class EndDaySettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("End of day settings")
        v = QVBoxLayout(self)
        self.on = QCheckBox("Ask “How was your day?” by itself (and log days left unanswered)")
        self.on.setChecked(settings.get("end_on"))
        v.addWidget(self.on)
        form = QFormLayout()
        self.boxes = {}
        for key, label in (("end_ask_time", "Ask at"),
                           ("ot1_leave", "Overtime 1: leave at"),
                           ("ot1_ask", "      ... ask again at"),
                           ("ot2_leave", "Overtime 2: leave at"),
                           ("ot2_ask", "      ... ask again at")):
            b = TimeBox()
            b.setDisplayFormat("HH:mm")
            h, m = (int(x) for x in settings.get(key).split(":"))
            b.setTime(QTime(h, m))
            self.boxes[key] = b
            form.addRow(label, b)
        v.addLayout(form)
        self.err = QLabel("")
        self.err.setStyleSheet("color:%s;" % DANGER)
        self.err.setWordWrap(True)
        v.addWidget(self.err)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Save")
        ok.setObjectName("primary")
        ok.clicked.connect(self.save)
        row.addWidget(cancel)
        row.addWidget(ok)
        v.addLayout(row)

    def values(self):
        return {k: b.time().toString("HH:mm") for k, b in self.boxes.items()}

    def save(self):
        vals = self.values()
        if not end_times_ok(vals):
            self.err.setText("Each “ask again” time must be after “Ask at” and before its leave "
                             "time, and overtime 2 must leave later than overtime 1.")
            return
        self.settings.set("end_on", self.on.isChecked())
        for k, val in vals.items():
            self.settings.set(k, val)
        self.settings.save()
        self.accept()
