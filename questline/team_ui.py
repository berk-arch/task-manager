"""Team windows (v0.23): joining the team folder, and the Team window (Ctrl+T).

Only widgets here; what they do (and all the folder work, in the background) is in
window_team.py. Both windows are not modal: Questline keeps working while they are open."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
                               QPushButton, QTreeWidget, QTreeWidgetItem, QHeaderView, QWidget,
                               QFileDialog, QListWidget)

from . import parts
from .theme import RED, TEAL, MUTED

EXAMPLE_FOLDER = r"\\server\team\Questline"


class JoinWindow(QDialog):
    """Your name and the shared folder. "Join" checks the folder (in the background) and,
    if the name is already used on another PC, asks whether that is you."""

    def __init__(self, name, folder, parent=None, first=True):
        super().__init__(parent)
        self.setObjectName("teamJoin")
        self.setWindowTitle("Join your team")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(480)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(10)
        hello = QLabel("Join your team" if first else "Team settings")
        hello.setObjectName("focusHello")
        v.addWidget(hello)
        intro = QLabel("Your team shares one network folder. Join it to send quests to each\n"
                       "other, answer them, and message the whole team.\n"
                       "Your quests stay on this PC; only what you send or share goes there.")
        intro.setObjectName("muted")
        v.addWidget(intro)

        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        g.addWidget(QLabel("Your name"), 0, 0)
        self.name = QLineEdit(name)
        self.name.setPlaceholderText("e.g. Berk")
        self.name.setMaxLength(60)
        parts.label(self.name, "team_name_box")
        g.addWidget(self.name, 0, 1, 1, 2)
        g.addWidget(QLabel("Team folder"), 1, 0)
        self.folder = QLineEdit(folder)
        self.folder.setPlaceholderText("Paste the folder, e.g. " + EXAMPLE_FOLDER)
        parts.label(self.folder, "team_folder_box")
        g.addWidget(self.folder, 1, 1)
        self.btn_browse = QPushButton("Browse...")
        self.btn_browse.clicked.connect(self.browse)
        g.addWidget(self.btn_browse, 1, 2)
        g.setColumnStretch(1, 1)
        v.addLayout(g)

        self.status = QLabel("")
        self.status.setObjectName("teamStatus")
        self.status.setWordWrap(True)
        self.status.hide()
        v.addWidget(self.status)

        # "Berk is already used on PC-ENG-04. Is this you on a new PC?"
        self.ask = QWidget()
        a = QVBoxLayout(self.ask)
        a.setContentsMargins(0, 0, 0, 0)
        self.ask_text = QLabel("")
        self.ask_text.setWordWrap(True)
        a.addWidget(self.ask_text)
        row = QHBoxLayout()
        self.btn_me = QPushButton("Yes, it's me on a new PC")
        self.btn_other = QPushButton("No, I'm someone else")
        row.addWidget(self.btn_me)
        row.addWidget(self.btn_other)
        row.addStretch(1)
        a.addLayout(row)
        self.ask.hide()
        v.addWidget(self.ask)

        b = QHBoxLayout()
        b.addStretch(1)
        self.btn_later = QPushButton("Not now")
        self.btn_join = QPushButton("Join")
        self.btn_join.setObjectName("primary")
        self.btn_join.setDefault(True)
        parts.label(self.btn_join, "team_join_btn")
        b.addWidget(self.btn_later)
        b.addWidget(self.btn_join)
        v.addLayout(b)
        self.pick_folder_fn = lambda start: QFileDialog.getExistingDirectory(
            self, "The shared team folder", start)      # tests replace it

    def browse(self):
        got = self.pick_folder_fn(self.folder.text().strip())
        if got:
            self.folder.setText(got.replace("/", "\\"))

    def say(self, text, colour=MUTED):
        self.status.setText(text)
        self.status.setStyleSheet("color:%s;" % colour)
        self.status.setVisible(bool(text))

    def busy(self, text):
        self.ask.hide()
        self.say(text)
        self.btn_join.setEnabled(False)

    def error(self, text):
        self.say(text, RED)
        self.btn_join.setEnabled(True)

    def ask_same(self, name, pc):
        self.say("")
        self.ask_text.setText("“%s” is already used on %s.\nIs this you on a new PC, "
                              "or are you someone else?" % (name, pc))
        self.ask.show()
        self.btn_join.setEnabled(False)


class TeamWindow(QDialog):
    """Who uses Questline: everyone in the team folder, with when they were last seen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("teamWindow")
        self.setWindowTitle("Team")
        self.setModal(False)
        self.resize(520, 540)           # taller since v0.23.8 (team messages)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(8)
        top = QHBoxLayout()
        self.me = QLabel("")
        self.me.setObjectName("focusHello")
        top.addWidget(self.me, 1)
        self.btn_change = QPushButton("Change...")
        parts.label(self.btn_change, "team_change_btn")
        top.addWidget(self.btn_change)
        v.addLayout(top)
        self.where = QLabel("")
        self.where.setObjectName("muted")
        self.where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.where)

        self.list = QTreeWidget()
        self.list.setHeaderLabels(["Name", "Open", "Overdue", "Last seen"])
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        self.list.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self.list.setToolTip("Double-click a person to see the quests they share")
        h = self.list.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3):
            h.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        parts.label(self.list, "friends_list")
        v.addWidget(self.list, 1)

        m = QHBoxLayout()                   # v0.23.8: one line to everyone
        head = QLabel("TEAM MESSAGES")
        head.setObjectName("h")
        m.addWidget(head, 1)
        self.btn_message = QPushButton("Message everyone...")
        self.btn_message.setToolTip("One line for the whole team (a notification on their PCs)")
        parts.label(self.btn_message, "team_message_btn")
        m.addWidget(self.btn_message)
        v.addLayout(m)
        self.messages = QListWidget()
        self.messages.setObjectName("teamMessages")
        self.messages.setWordWrap(True)
        self.messages.setFixedHeight(92)
        self.messages.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        parts.label(self.messages, "team_messages")
        v.addWidget(self.messages)

        s = QHBoxLayout()                   # v0.23.4: the team overview
        self.btn_share = QPushButton("Share...")
        self.btn_share.setToolTip("Choose the chapters your team can see")
        parts.label(self.btn_share, "share_btn")
        self.btn_look = QPushButton("Their quests")
        self.btn_look.setToolTip("The quests the selected person shares (read-only)")
        self.btn_look.setEnabled(False)
        parts.label(self.btn_look, "their_quests_btn")
        self.shared = QLabel("")
        self.shared.setObjectName("muted")
        s.addWidget(self.btn_share)
        s.addWidget(self.shared, 1)
        s.addWidget(self.btn_look)
        v.addLayout(s)
        self.list.itemSelectionChanged.connect(
            lambda: self.btn_look.setEnabled(bool(self.list.selectedItems())))

        a = QHBoxLayout()                   # v0.23.5: the admin (only they make team reports)
        self.btn_report = QPushButton("Team report...")
        parts.label(self.btn_report, "team_report_btn")
        self.admin_note = QLabel("")
        self.admin_note.setObjectName("muted")
        self.btn_password = QPushButton("Change password...")
        parts.label(self.btn_password, "admin_password_btn")
        a.addWidget(self.btn_report)
        a.addWidget(self.admin_note, 1)
        a.addWidget(self.btn_password)
        v.addLayout(a)
        self.show_admin(False, None, "")

        b = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("teamStatus")
        b.addWidget(self.status, 1)
        self.btn_refresh = QPushButton("Refresh")
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.close)
        b.addWidget(self.btn_refresh)
        b.addWidget(self.btn_close)
        v.addLayout(b)

    def show_me(self, name, pc, folder):
        if name:
            self.me.setText("You: %s" % name)
            self.where.setText("on %s  ·  team folder: %s" % (pc, folder))
            self.btn_change.setText("Change...")
        else:
            self.me.setText("You haven't joined a team yet")
            self.where.setText("Join the shared folder to see who uses Questline.")
            self.btn_change.setText("Join...")

    def show_people(self, rows):
        """rows: (name, joined, last seen, is it me, active now, open, overdue);
        open / overdue are None for someone who shares nothing."""
        self.list.clear()
        for row in rows:
            name, joined, seen, me, active, n_open, late = row[:7]
            note = row[7] if len(row) > 7 else ""       # v0.23.5: "old version" (admin only)
            it = QTreeWidgetItem([name + ("  (you)" if me else "") + ("  (%s)" % note if note
                                                                         else ""),
                                  "" if n_open is None else str(n_open),
                                  "" if late is None else str(late), seen])
            it.setData(0, Qt.ItemDataRole.UserRole, name)
            it.setToolTip(0, "Joined %s" % joined)
            for col in (1, 2):
                it.setTextAlignment(col, Qt.AlignmentFlag.AlignCenter)
            if late:
                it.setForeground(2, QBrush(QColor(RED)))
            if active:
                it.setForeground(3, QBrush(QColor(TEAL)))
            if note:
                it.setForeground(0, QBrush(QColor(RED)))
            self.list.addTopLevelItem(it)
        self.btn_look.setEnabled(False)

    def show_messages(self, rows):
        """rows: (when, who, text), newest first (v0.23.8)."""
        self.messages.clear()
        for when, who, text in rows:
            self.messages.addItem("%s, %s: %s" % (when, who, text) if when else
                                  "%s: %s" % (who, text))
        if not rows:
            self.messages.addItem("No team messages yet.")

    def picked(self):
        items = self.list.selectedItems()
        return items[0].data(0, Qt.ItemDataRole.UserRole) if items else None

    def show_admin(self, joined, admin, me):
        """admin: None = not known yet, "" = nobody set the admin password, else their name."""
        self.btn_password.setVisible(bool(joined and admin and admin == me))
        if not joined or admin is None:
            on, why, note = False, None, ""
        elif admin == "":
            on, why, note = True, ("Set the admin password: then only you make team "
                                   "reports"), "Team report: not set up yet"
        elif admin == me:
            on, why, note = True, "The team report (needs the admin password)", \
                "You are the admin"
        else:
            on, why, note = False, "Only %s makes team reports" % admin, \
                "Only %s makes team reports" % admin
        self.btn_report.setEnabled(on)
        self.btn_report.setToolTip(parts.tip("team_report_btn", why))
        self.admin_note.setText(note)

    def show_shared(self, n):
        self.shared.setText("You share nothing yet" if not n else
                            "You share %d chapter%s" % (n, "" if n == 1 else "s"))

    def say(self, text, colour=MUTED):
        self.status.setText(text)
        self.status.setStyleSheet("color:%s;" % colour)


class NoAnswerWindow(QDialog):
    """The morning list (v0.23.2): quests sent before today that nobody answered yet.
    Tick some, then Send again (same quest, same person; it replaces the old one in their
    Inbox) or Cancel sending (takes it back). Closing it keeps them for tomorrow morning."""

    def __init__(self, rows, parent=None):
        """rows: (quest id, title, to whom, when sent as text)."""
        super().__init__(parent)
        self.setObjectName("noAnswer")
        self.setWindowTitle("No answer yet")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(520, 320)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(8)
        hello = QLabel("No answer yet")
        hello.setObjectName("focusHello")
        v.addWidget(hello)
        why = QLabel("Nobody accepted or declined these by midnight. Tick the ones to send again.")
        why.setObjectName("muted")
        why.setWordWrap(True)
        v.addWidget(why)
        self.list = QTreeWidget()
        self.list.setHeaderLabels(["Quest", "Sent to", "When"])
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        h = self.list.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        parts.label(self.list, "no_answer_list")
        v.addWidget(self.list, 1)
        self.fill(rows)
        b = QHBoxLayout()
        self.btn_cancel_send = QPushButton("Cancel sending")
        self.btn_cancel_send.setToolTip("Take the ticked quests back: they leave the other "
                                        "person's Inbox and become normal quests of yours")
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.close)
        self.btn_again = QPushButton("Send again")
        self.btn_again.setObjectName("primary")
        parts.label(self.btn_again, "send_again_btn")
        b.addWidget(self.btn_cancel_send)
        b.addStretch(1)
        b.addWidget(self.btn_close)
        b.addWidget(self.btn_again)
        v.addLayout(b)
        self.list.itemChanged.connect(lambda *_: self.update_buttons())
        self.update_buttons()

    def fill(self, rows):
        self.list.blockSignals(True)
        self.list.clear()
        for qid, title, to, when in rows:
            it = QTreeWidgetItem([title, to, when])
            it.setData(0, Qt.ItemDataRole.UserRole, qid)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Checked)      # all ticked: one click sends again
            self.list.addTopLevelItem(it)
        self.list.blockSignals(False)
        self.update_buttons()

    def ticked(self):
        out = []
        for i in range(self.list.topLevelItemCount()):
            it = self.list.topLevelItem(i)
            if it.checkState(0) == Qt.CheckState.Checked:
                out.append(it.data(0, Qt.ItemDataRole.UserRole))
        return out

    def update_buttons(self):
        if not hasattr(self, "btn_again"):
            return
        on = bool(self.ticked())
        self.btn_again.setEnabled(on)
        self.btn_cancel_send.setEnabled(on)
