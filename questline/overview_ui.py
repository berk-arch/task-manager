"""Team overview windows (v0.23.4): Share... (which chapters you share) and Their quests
(someone's shared summary, read-only). Not modal: Questline keeps working while they are open."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QHeaderView)

from . import overview, parts
from .config import IMPORTANCE
from .theme import RED, MUTED, AMBER

STATE_WORDS = {"available": "", "locked": "locked", "waiting": "waiting"}


class ShareWindow(QDialog):
    """Tick the chapters your team may see. Save publishes at once (in the background)."""

    def __init__(self, chapters, ticked, parent=None):
        """chapters: (id, name); ticked: the ids shared now."""
        super().__init__(parent)
        self.setObjectName("teamShare")
        self.setWindowTitle("Share")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(420, 420)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(8)
        hello = QLabel("What you share")
        hello.setObjectName("focusHello")
        v.addWidget(hello)
        why = QLabel("The ticked chapters go into your Excel report (Ctrl+E) and, locked so "
                     "that only the admin's password opens them, into the team report: their "
                     "open quests' title, locked or waiting, deadline, importance, and who sent "
                     "it or has it. Notes, tasks and other chapters stay on this PC. Quests "
                     "sent to or from colleagues are always visible to the team.")
        why.setObjectName("muted")
        why.setWordWrap(True)
        v.addWidget(why)
        self.list = QTreeWidget()           # looks like the other ticked lists
        self.list.setHeaderHidden(True)
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        self.list.setSelectionMode(QTreeWidget.SelectionMode.NoSelection)
        parts.label(self.list, "share_list")
        for cid, name in chapters:
            it = QTreeWidgetItem([name])
            it.setData(0, Qt.ItemDataRole.UserRole, cid)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Checked if cid in ticked
                             else Qt.CheckState.Unchecked)
            self.list.addTopLevelItem(it)
        v.addWidget(self.list, 1)
        b = QHBoxLayout()
        self.count = QLabel("")
        self.count.setObjectName("muted")
        b.addWidget(self.count, 1)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.close)
        self.btn_save = QPushButton("Save")
        self.btn_save.setObjectName("primary")
        parts.label(self.btn_save, "share_save_btn")
        b.addWidget(self.btn_cancel)
        b.addWidget(self.btn_save)
        v.addLayout(b)
        self.list.itemChanged.connect(lambda *_: self.update_count())
        self.update_count()

    def items(self):
        return [self.list.topLevelItem(i) for i in range(self.list.topLevelItemCount())]

    def ticked(self):
        return [it.data(0, Qt.ItemDataRole.UserRole) for it in self.items()
                if it.checkState(0) == Qt.CheckState.Checked]

    def update_count(self):
        n = len(self.ticked())
        self.count.setText("Nothing shared" if not n else
                           "%d chapter%s shared" % (n, "" if n == 1 else "s"))


class OverviewWindow(QDialog):
    """Someone's shared chapters and open quests. Read-only: nothing here can be changed."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("teamOverview")
        self.setModal(False)
        self.resize(640, 520)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(8)
        self.hello = QLabel("")
        self.hello.setObjectName("focusHello")
        v.addWidget(self.hello)
        self.when = QLabel("")
        self.when.setObjectName("muted")
        v.addWidget(self.when)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Quest", "Deadline", "Importance"])
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.NoSelection)
        h = self.tree.header()
        h.setStretchLastSection(False)      # the quest column gets the room, not Importance
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        parts.label(self.tree, "overview_tree")
        v.addWidget(self.tree, 1)
        b = QHBoxLayout()
        b.addStretch(1)
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.close)
        b.addWidget(self.btn_close)
        v.addLayout(b)

    def show_person(self, name, data, seen, now, old=False):
        """data: what everyone may see of their file (overview.public: the quests sent to or
        from them, v0.23.5), or None; seen: "updated ..." words; old: their Questline is
        older than v0.23.5."""
        self.setWindowTitle("%s's quests" % name)
        self.hello.setText("%s's sent quests" % name)
        self.tree.clear()
        if old:
            self.when.setText("%s uses an older Questline. Their quests show here once they "
                              "update." % name)
            return
        if not overview.valid(data) or not data["chapters"]:
            self.when.setText("%s has no open quests sent to or from colleagues." % name)
            return
        self.when.setText("Quests sent to or from %s  ·  updated %s  ·  read-only"
                          % (name, seen))
        bold = QFont(self.tree.font())
        bold.setBold(True)
        for c in data["chapters"]:
            if "total" in c:
                top = QTreeWidgetItem(["%s   ·   %s of %s done" % (c["name"], c.get("done", 0),
                                                                  c["total"]), "", ""])
            else:                           # sent quests (v0.23.5): no chapter progress
                top = QTreeWidgetItem([c["name"], "", ""])
            top.setFont(0, bold)
            self.tree.addTopLevelItem(top)
            for q in c["quests"]:
                bits = [STATE_WORDS.get(q.get("state"), "")]
                if q.get("from"):
                    bits.append("from " + q["from"])
                if q.get("with"):
                    bits.append("with " + q["with"])
                extra = "   (%s)" % ", ".join(b for b in bits if b) if any(bits) else ""
                imp = q.get("importance", 1)
                imp_text = IMPORTANCE[imp] if isinstance(imp, int) and 0 <= imp < len(IMPORTANCE) \
                    else ""
                it = QTreeWidgetItem([q["title"] + extra, overview.due_text(q, now), imp_text])
                it.setToolTip(0, q["title"] + extra)
                if overview.is_late(q, now):
                    it.setForeground(1, QBrush(QColor(RED)))
                if q.get("state") in ("locked", "waiting"):
                    it.setForeground(0, QBrush(QColor(MUTED)))
                if imp_text in ("High", "Critical"):
                    it.setForeground(2, QBrush(QColor(AMBER)))
                top.addChild(it)
            if c.get("more"):
                more = QTreeWidgetItem(["... and %d more" % c["more"], "", ""])
                more.setForeground(0, QBrush(QColor(MUTED)))
                top.addChild(more)
            if not c["quests"] and not c.get("more"):
                none = QTreeWidgetItem(["nothing open", "", ""])
                none.setForeground(0, QBrush(QColor(MUTED)))
                top.addChild(none)
            top.setExpanded(True)
