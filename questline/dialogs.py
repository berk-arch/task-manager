"""Small dialogs: the deadline picker."""
import datetime

from PySide6.QtCore import Qt, QDate, QTime, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QCalendarWidget, QCheckBox,
                               QTimeEdit, QPushButton, QLabel)

from .store import parse_date, parse_time
from .theme import PANEL, LOW_MARK

QUICK_TIMES = ["09:00", "12:00", "17:00"]


class TimeBox(QTimeEdit):
    """QTimeEdit that accepts typing wherever the cursor is.

    Plain QTimeEdit inserts typed digits at the cursor; with the cursor before the
    first digit (clicking the left edge) or with all text selected (Tab), "0" turns
    "17:00" into an invalid "017:00" and the key is silently dropped. Here a typed
    digit first selects the hour/minute part under the cursor, so it is replaced.
    `touched` fires whenever the user changes the time by hand."""
    touched = Signal()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setWrapping(True)          # 23 -> 00 and 59 -> 00: without it ▲ is dead after 23:00

    def keyPressEvent(self, ev):
        le = self.lineEdit()
        before_text, before_time = le.text(), self.time()
        super().keyPressEvent(ev)
        if ev.text().isdigit():
            if le.text() == before_text:            # Qt rejected the digit:
                self.setSelectedSection(self.currentSection())   # select hour/min under
                super().keyPressEvent(ev)                        # the cursor and retry once
            self.touched.emit()
        elif self.time() != before_time:
            self.touched.emit()

    def stepBy(self, steps):            # arrow keys, mouse wheel, the up/down buttons
        super().stepBy(steps)
        self.touched.emit()


def quick_dates(today=None):
    """(label, date) shortcuts used in the dialog and the right-click menu."""
    today = today or datetime.date.today()
    next_mon = today + datetime.timedelta(days=7 - today.weekday())
    friday = today + datetime.timedelta(days=(4 - today.weekday()) % 7)
    if friday == today:
        fri_label = "Friday (today)"
    elif today.weekday() > 4:           # weekend: the coming Friday is next week's
        fri_label = "Next Friday"
    else:
        fri_label = "This Friday"
    return [("Today", today),
            ("Tomorrow", today + datetime.timedelta(days=1)),
            (fri_label, friday),
            ("Next Monday", next_mon),
            ("In 1 week", today + datetime.timedelta(days=7))]


class DeadlineDialog(QDialog):
    """Pick a date and an optional time. After exec(): self.result_value is
    (date_str, time_str) on OK, ("", "") for 'Remove deadline', or None if cancelled."""

    def __init__(self, parent, title, due="", due_time="", reminder=False):
        super().__init__(parent)
        self.reminder = reminder        # same picker, used for "Remind me at..." (time required)
        self.setWindowTitle("Reminder picker" if reminder else "Deadline picker")
        self.setStyleSheet("QDialog{background:%s;}" % PANEL)
        self.result_value = None
        v = QVBoxLayout(self)
        head = QLabel(("Remind me about: <b>%s</b>" if reminder else "Deadline for: <b>%s</b>")
                      % title.replace("<", "&lt;"))
        head.setWordWrap(True)
        v.addWidget(head)

        row = QHBoxLayout()
        for label, d in quick_dates():
            b = QPushButton(label)
            b.setStyleSheet("padding:4px 8px;")
            b.clicked.connect(lambda _=False, d=d: self.cal.setSelectedDate(QDate(d.year, d.month, d.day)))
            row.addWidget(b)
        v.addLayout(row)

        self.cal = QCalendarWidget()
        self.cal.setGridVisible(False)
        self.cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.cal.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        d = parse_date(due) or datetime.date.today()
        self.cal.setSelectedDate(QDate(d.year, d.month, d.day))
        self.cal.activated.connect(lambda _d: self.accept_value())     # double-click = OK
        v.addWidget(self.cal)

        trow = QHBoxLayout()
        self.use_time = QCheckBox("At a specific time")
        self.time = TimeBox()           # always usable; changing it ticks the checkbox
        self.time.setDisplayFormat("HH:mm")
        self.time.setMinimumWidth(90)
        t = parse_time(due_time)
        self.time.setTime(QTime(t.hour, t.minute) if t else QTime(17, 0))
        self.use_time.setChecked(t is not None or reminder)
        self.use_time.setVisible(not reminder)       # a reminder always has a time
        self.time.touched.connect(lambda: self.use_time.setChecked(True))
        self.use_time.toggled.connect(self.update_time_look)
        trow.addWidget(self.use_time)
        trow.addWidget(self.time)
        for hhmm in QUICK_TIMES:
            b = QPushButton(hhmm)
            b.setStyleSheet("padding:4px 8px;")
            b.clicked.connect(lambda _=False, s=hhmm: self.set_time(s))
            trow.addWidget(b)
        trow.addStretch(1)
        v.addLayout(trow)
        self.update_time_look(self.use_time.isChecked())

        brow = QHBoxLayout()
        if due:
            rm = QPushButton("Remove reminder" if reminder else "Remove deadline")
            rm.setObjectName("danger")
            rm.clicked.connect(self.remove)
            brow.addWidget(rm)
        brow.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Set reminder" if reminder else "Set deadline")
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept_value)
        brow.addWidget(cancel)
        brow.addWidget(ok)
        v.addLayout(brow)

    def set_time(self, hhmm):
        t = parse_time(hhmm)
        self.time.setTime(QTime(t.hour, t.minute))
        self.use_time.setChecked(True)

    def update_time_look(self, on):
        """Dim (but never disable) the time box while no time is chosen."""
        self.time.setStyleSheet("" if on else "color:%s;" % LOW_MARK)

    def accept_value(self):
        d = self.cal.selectedDate()
        date_str = "%04d-%02d-%02d" % (d.year(), d.month(), d.day())
        time_str = self.time.time().toString("HH:mm") if self.use_time.isChecked() else ""
        self.result_value = (date_str, time_str)
        self.accept()

    def remove(self):
        self.result_value = ("", "")
        self.accept()


def ask_reminder(parent, title, remind_at=""):
    """'YYYY-MM-DDTHH:MM' on OK, '' for 'Remove reminder', None if cancelled."""
    d, t = (remind_at.split("T") + [""])[:2] if remind_at else ("", "")
    if not t:
        soon = datetime.datetime.now() + datetime.timedelta(hours=1)
        t = soon.strftime("%H:00")
        d = d or soon.date().isoformat()    # 23:xx: tomorrow 00:00, not today (v0.23.9)
    dlg = DeadlineDialog(parent, title, d, t, reminder=True)
    dlg.exec()
    r = dlg.result_value
    if r is None:
        return None
    return "%sT%s" % r if r[0] else ""


def ask_deadline(parent, quest):
    dlg = DeadlineDialog(parent, quest["title"], quest["due"], quest["due_time"])
    dlg.exec()
    return dlg.result_value
