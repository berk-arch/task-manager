"""Team windows (v0.23): joining the team folder, and the Team window (Ctrl+T).

Only widgets here; what they do (and all the folder work, in the background) is in
window_team.py. Both windows are not modal: Questline keeps working while they are open."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
                               QPushButton, QTreeWidget, QTreeWidgetItem, QHeaderView, QWidget,
                               QFileDialog)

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
        intro = QLabel("Your team shares one network folder. Join it to see who uses Questline;\n"
                       "sending quests to each other comes in the next versions.\n"
                       "Your quests stay on this PC.")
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
        self.resize(520, 420)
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
        self.list.setHeaderLabels(["Name", "Joined", "Last seen"])
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        self.list.setSelectionMode(QTreeWidget.SelectionMode.NoSelection)
        h = self.list.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        parts.label(self.list, "friends_list")
        v.addWidget(self.list, 1)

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
        """rows: (name, joined, last seen, is it me, active now)."""
        self.list.clear()
        for name, joined, seen, me, active in rows:
            it = QTreeWidgetItem([name + ("  (you)" if me else ""), joined, seen])
            if active:
                it.setForeground(2, QBrush(QColor(TEAL)))
            self.list.addTopLevelItem(it)

    def say(self, text, colour=MUTED):
        self.status.setText(text)
        self.status.setStyleSheet("color:%s;" % colour)
