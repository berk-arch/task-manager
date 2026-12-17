"""The morning window (Phase 11): greeting, arrival time and the focus picker."""
import datetime

from PySide6.QtCore import Qt, QTime
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
                               QTreeWidget, QTreeWidgetItem, QButtonGroup, QCheckBox,
                               QAbstractItemView, QHeaderView, QFormLayout, QComboBox)

from .dialogs import TimeBox
from .focus import greeting, is_weekend, round5
from .endday import is_arabic
from .store import sent_away
from .theme import MUTED, BLUE, AMBER, DUE_TEXT_COLOR, DANGER

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
QID = Qt.ItemDataRole.UserRole


def long_day(d):
    return "%s %d %s" % (DAYS[d.weekday()], d.day, MONTHS[d.month - 1])


class FocusDialog(QDialog):
    """Not modal: it can sit next to the main window while you look things up. Done = accept,
    Later (or closing it) = reject. The owner reads picked_ids() and arrival()."""

    def __init__(self, store, settings, now=None, parent=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.store, self.settings = store, settings
        self.now = now or datetime.datetime.now()
        today = self.now.date()
        self.weekend = is_weekend(today)
        self.setObjectName("focusDlg")
        self.setWindowTitle("Questline - Morning window")
        self.resize(520, 640)

        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        text, _, _ = greeting(store.daily, today)
        self.hello = QLabel(text)
        self.hello.setObjectName("focusHello")
        self.hello.setWordWrap(True)
        if is_arabic(text):                     # Arabic reads right to left
            self.hello.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute)
        v.addWidget(self.hello)
        day = QLabel(long_day(today))
        day.setObjectName("muted")
        v.addWidget(day)

        # ---- arrival time
        arow = QHBoxLayout()
        arow.setSpacing(8)
        arow.addWidget(QLabel("Arrived at"))
        self.default_time = settings.get("arrive_default")
        self.btn_default = QPushButton(self.default_time)
        self.btn_other = QPushButton("Other time…")
        self.time_box = TimeBox()
        self.time_box.setDisplayFormat("HH:mm")
        group = QButtonGroup(self)
        for b in (self.btn_default, self.btn_other):
            b.setCheckable(True)
            group.addButton(b)
        group.setExclusive(True)
        self.btn_other.toggled.connect(self.on_other)
        if not self.weekend:
            arow.addWidget(self.btn_default)
            arow.addWidget(self.btn_other)
        arow.addWidget(self.time_box)
        arow.addStretch(1)
        v.addLayout(arow)
        arrived = store.focus["arrived"]
        if self.weekend:                        # no default on weekends: ask straight away
            self.set_box(arrived or round5(self.now.time()))
        elif arrived and arrived != self.default_time:
            self.set_box(arrived)
            self.btn_other.setChecked(True)
        else:
            self.btn_default.setChecked(True)
            self.time_box.setVisible(False)

        # ---- picker
        q = QLabel("Which quests do you want to focus on today?")
        q.setStyleSheet("font-weight:700; margin-top:6px;")
        v.addWidget(q)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter quests…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.apply_filter)
        v.addWidget(self.filter)
        self.show_sent = QCheckBox("Show sent")    # v0.23.2: quests a teammate has are left out
        self.show_sent.setToolTip("Also offer quests you sent to a teammate")
        self.show_sent.toggled.connect(lambda _on: self.fill())
        self.show_sent.setVisible(any(sent_away(q) for q in store.quests.values()))
        self.show_wait = QComboBox()                # v0.24.1: waiting quests in or out
        for key, text in (("both", "Both"), ("not", "Not waiting"), ("only", "Waiting")):
            self.show_wait.addItem(text, key)
        self.show_wait.setCurrentIndex(max(0, self.show_wait.findData(settings.get("focus_waiting"))))
        self.show_wait.setToolTip("Waiting = quests that need input from someone else.  "
                                  "Quests you already picked stay picked when hidden")
        self.show_wait.currentIndexChanged.connect(self.on_show_wait)
        frow = QHBoxLayout()
        lab = QLabel("Show:")
        lab.setObjectName("muted")
        for w in (lab, self.show_wait):
            frow.addWidget(w)
        frow.addSpacing(12)
        frow.addWidget(self.show_sent)
        frow.addStretch(1)
        v.addLayout(frow)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemClicked.connect(self.on_clicked)
        self.tree.itemChanged.connect(self.on_changed)
        self._toggled = None                # set when the small box itself was clicked
        v.addWidget(self.tree, 1)

        foot = QHBoxLayout()
        self.count = QLabel("")
        self.count.setObjectName("muted")
        foot.addWidget(self.count, 1)
        b_later = QPushButton("Later")
        b_later.setToolTip("Close without changing the focus list (the arrival time is kept)")
        b_later.clicked.connect(self.reject)
        self.btn_done = QPushButton("Done")
        self.btn_done.setObjectName("primary")
        self.btn_done.setDefault(True)
        self.btn_done.clicked.connect(self.accept)
        foot.addWidget(b_later)
        foot.addWidget(self.btn_done)
        v.addLayout(foot)

        current = store.focus_ids()
        self.kept = [qid for qid in current if store.quests[qid]["done"]]   # done today: stay
        start = [qid for qid in current if self.offered(qid)] if current else \
            [qid for qid in store.focus["carry"] if qid in store.quests and self.offered(qid)]
        self.order = list(start)            # picked, in the order they were picked
        self.fill()
        self.update_count()

    # ---- arrival
    def set_box(self, hhmm):
        h, m = (int(x) for x in hhmm.split(":"))
        self.time_box.setTime(QTime(h, m))
        self.time_box.setVisible(True)

    def on_other(self, on):
        if on and self.time_box.isHidden():         # not isVisible(): false before show()
            self.set_box(round5(self.now.time()))
            self.time_box.setFocus()
        elif not on:
            self.time_box.setVisible(False)

    def arrival(self):
        if not self.weekend and self.btn_default.isChecked():
            return self.default_time
        return self.time_box.time().toString("HH:mm")

    # ---- quests
    def offered(self, qid):
        """Only quests you can work on today: not done and not locked by unfinished ones,
        and not a quest from a teammate that still waits for your answer (v0.23.1)."""
        q = self.store.quests[qid]
        return (self.store.status(qid) == "available"      # not done, cancelled or locked
                and not q["incoming"]
                and (not sent_away(q) or self.show_sent.isChecked()))

    def shown(self, qid):
        """The Show choice (v0.24.1): both, only not waiting, or only waiting quests."""
        want = self.show_wait.currentData()
        if want == "both":
            return True
        return bool(self.store.quests[qid]["waiting"]) == (want == "only")

    def on_show_wait(self, _i):
        self.settings.set("focus_waiting", self.show_wait.currentData())
        self.settings.save()
        self.fill()
        self.apply_filter(self.filter.text())
        self.update_count()

    def fill(self):
        st = self.store
        carry = set(st.focus["carry"])
        picked = set(self.order)
        self.tree.blockSignals(True)
        self.tree.clear()
        for ch in st.user_chapters_in_order():
            ids = [q["id"] for q in st.chapter_quests(ch["id"])
                   if self.offered(q["id"]) and self.shown(q["id"])]
            if not ids:
                continue
            head = QTreeWidgetItem([ch["name"], ""])
            head.setFlags(Qt.ItemFlag.ItemIsEnabled)
            f = head.font(0)
            f.setBold(True)
            head.setFont(0, f)
            head.setForeground(0, QColor(MUTED))
            self.tree.addTopLevelItem(head)
            for qid in sorted(ids, key=st.urgency_key):
                q = st.quests[qid]
                it = QTreeWidgetItem(["   " + q["title"], ""])
                it.setData(0, QID, qid)
                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(0, Qt.CheckState.Checked if qid in picked else Qt.CheckState.Unchecked)
                note, colour = "", MUTED
                if qid in carry:
                    note, colour = "from yesterday", AMBER
                elif q["due"]:
                    state = st.due_state(qid)
                    note, colour = st.due_label(qid), DUE_TEXT_COLOR[state]
                if q["waiting"]:
                    note, colour = (note + " · " if note else "") + "waiting", BLUE
                it.setText(1, note)
                it.setForeground(1, QColor(colour))
                it.setToolTip(0, q["title"])
                head.addChild(it)
            head.setExpanded(True)
        self.tree.blockSignals(False)

    def quest_items(self):
        for i in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(i)
            for j in range(head.childCount()):
                yield head.child(j)

    def item_for(self, qid):
        return next((it for it in self.quest_items() if it.data(0, QID) == qid), None)

    def on_clicked(self, it, col):
        """A click anywhere on the row ticks it, not only on the small box."""
        qid, toggled, self._toggled = it.data(0, QID), self._toggled, None
        if qid is None or toggled == qid:   # the box itself already changed it
            return
        it.setCheckState(0, Qt.CheckState.Unchecked if it.checkState(0) == Qt.CheckState.Checked
                         else Qt.CheckState.Checked)
        self._toggled = None

    def on_changed(self, it, col):
        qid = it.data(0, QID)
        if qid is None:
            return
        self._toggled = qid
        on = it.checkState(0) == Qt.CheckState.Checked
        if on and qid not in self.order:
            self.order.append(qid)
        elif not on and qid in self.order:
            self.order.remove(qid)
        self.update_count()

    def set_checked(self, qid, on):
        it = self.item_for(qid)
        if it is not None:
            it.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            self._toggled = None

    def update_count(self):
        n = len(self.order)
        extra = " (+ %d done today)" % len(self.kept) if self.kept else ""
        hid = sum(1 for qid in self.order if not self.shown(qid))
        if hid:                                 # v0.24.1: picked, but the Show choice hides them
            extra += ", %d not shown" % hid
        self.count.setText("%d picked%s" % (n, extra) if n else "Nothing picked yet" + extra)

    def picked_ids(self):
        return self.kept + list(self.order)

    def apply_filter(self, text):
        text = text.strip().lower()
        for i in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(i)
            shown = 0
            for j in range(head.childCount()):
                it = head.child(j)
                hide = bool(text) and text not in it.text(0).lower()
                it.setHidden(hide)
                shown += not hide
            head.setHidden(shown == 0)


class FocusSettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Focus settings")
        v = QVBoxLayout(self)
        self.on = QCheckBox("Open the morning window by itself")
        self.on.setChecked(settings.get("focus_on"))
        v.addWidget(self.on)
        form = QFormLayout()
        self.boxes = {}
        for key, label in (("focus_ask_time", "Ask at"),
                           ("focus_ask_until", "If started later, ask until"),
                           ("arrive_default", "Default arrival time")):
            b = TimeBox()
            b.setDisplayFormat("HH:mm")
            h, m = (int(x) for x in settings.get(key).split(":"))
            b.setTime(QTime(h, m))
            self.boxes[key] = b
            form.addRow(label, b)
        v.addLayout(form)
        self.err = QLabel("")
        self.err.setStyleSheet("color:%s;" % DANGER)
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

    def save(self):
        vals = {k: b.time().toString("HH:mm") for k, b in self.boxes.items()}
        if vals["focus_ask_until"] <= vals["focus_ask_time"]:
            self.err.setText("“Ask until” must be later than “Ask at”.")
            return
        self.settings.set("focus_on", self.on.isChecked())
        for k, val in vals.items():
            self.settings.set(k, val)
        self.settings.save()
        self.accept()
