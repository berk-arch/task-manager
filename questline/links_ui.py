"""Phase 9: "waits for" links across chapters. The quest picker dialog."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QTreeWidget,
                               QTreeWidgetItem, QPushButton, QAbstractItemView, QHeaderView)

from .theme import PANEL, MUTED, TEAL, TEXT

WAITS, BLOCKS = "waits", "blocks"
STATE_TEXT = {"done": "Done", "available": "Open", "locked": "Locked", "cancelled": "Cancelled"}


def picker_choices(store, ids, mode, cur=None):
    """[(chapter, [(qid, allowed, why)])] for the picker, current chapter first.
    mode WAITS: the quests in ids will wait for the picked ones;
    mode BLOCKS: the picked ones will wait for the quests in ids."""
    ids = [i for i in ids if i in store.quests]
    chapters = store.user_chapters_in_order()
    if cur is not None:
        chapters = ([c for c in chapters if c["id"] == cur]
                    + [c for c in chapters if c["id"] != cur])
    out = []
    for c in chapters:
        rows = []
        qs = sorted(store.chapter_quests(c["id"]), key=lambda q: (q["x"], q["y"]))
        for q in qs:
            o = q["id"]
            if o in ids or q["kind"] == "side":
                continue
            if mode == WAITS:
                already = all(o in store.quests[i]["deps"] for i in ids)
                ok = any(store.can_wait(i, o) for i in ids)
            else:
                already = all(i in q["deps"] for i in ids)
                ok = any(store.can_wait(o, i) for i in ids)
            if already:
                why = "Already linked"
            elif not ok:
                why = ("It already waits for this one (directly or through others), so this "
                       "would make a loop" if mode == WAITS else
                       "This would make a loop: it is already needed before")
            else:
                why = ""
            rows.append((o, ok and not already, why))
        if rows:
            out.append((c, rows))
    return out


class QuestPicker(QDialog):
    """Pick one or more quests from any chapter. Not allowed ones are greyed out."""

    def __init__(self, parent, store, ids, mode=WAITS, cur=None):
        super().__init__(parent)
        self.store, self.ids, self.mode = store, list(ids), mode
        self.setWindowTitle("Waits-for picker" if mode == WAITS else "Make others wait for this...")
        self.setStyleSheet("QDialog{background:%s;}" % PANEL)
        self.resize(460, 520)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)
        names = [store.quests[i]["title"] for i in self.ids]
        who = ("“%s”" % names[0]) if len(names) == 1 else "the %d selected quests" % len(names)
        if mode == WAITS:
            text = ("Pick what %s must wait for. It stays locked until those are done. "
                    "Quests in any chapter can be picked." % who)
        else:
            text = ("Pick the quests that must wait for %s. They stay locked until it is done."
                    % who)
        info = QLabel(text)
        info.setWordWrap(True)
        info.setObjectName("muted")
        v.addWidget(info)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search quests...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        v.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setStretchLastSection(False)
        self.tree.itemSelectionChanged.connect(self.update_ok)
        self.tree.itemDoubleClicked.connect(self.on_double)
        v.addWidget(self.tree, 1)
        hint = QLabel("Ctrl+click or Shift+click to pick several.")
        hint.setObjectName("muted")
        v.addWidget(hint)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton("Add link")
        self.ok_btn.setObjectName("primary")
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self.accept)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.ok_btn)
        v.addLayout(row)
        self.fill(cur)
        self.update_ok()
        self.search.setFocus()

    def fill(self, cur):
        bold = QFont()
        bold.setBold(True)
        self.tree.clear()
        for c, rows in picker_choices(self.store, self.ids, self.mode, cur):
            head = QTreeWidgetItem([c["name"].upper() + ("   (this chapter)" if c["id"] == cur else ""), ""])
            head.setFlags(Qt.ItemFlag.ItemIsEnabled)
            head.setFont(0, bold)
            head.setForeground(0, QColor(TEAL))
            self.tree.addTopLevelItem(head)
            for qid, ok, why in rows:
                q = self.store.quests[qid]
                it = QTreeWidgetItem(["    " + q["title"], STATE_TEXT[self.store.status(qid)]])
                it.setData(0, Qt.ItemDataRole.UserRole, qid)
                it.setForeground(1, QColor(MUTED))
                if not ok:
                    it.setFlags(Qt.ItemFlag.NoItemFlags)
                    it.setForeground(0, QColor("#5a6676"))
                    it.setToolTip(0, why)
                    it.setToolTip(1, why)
                else:
                    it.setForeground(0, QColor(TEXT))
                self.tree.addTopLevelItem(it)

    def filter(self, text):
        t = text.strip().lower()
        head, shown = None, False
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            qid = it.data(0, Qt.ItemDataRole.UserRole)
            if qid is None:                 # chapter heading: shown if any of its quests is
                if head is not None:
                    head.setHidden(not shown)
                head, shown = it, False
                continue
            q = self.store.quests.get(qid)  # deleted meanwhile (v0.23.9): hidden
            hit = q is not None and (not t or t in q["title"].lower())
            it.setHidden(not hit)
            shown = shown or hit
        if head is not None:
            head.setHidden(not shown)

    def chosen(self):
        return [it.data(0, Qt.ItemDataRole.UserRole) for it in self.tree.selectedItems()
                if it.data(0, Qt.ItemDataRole.UserRole) is not None]

    def update_ok(self):
        n = len(self.chosen())
        self.ok_btn.setEnabled(n > 0)
        self.ok_btn.setText("Add %d links" % n if n > 1 else "Add link")

    def on_double(self, it, _col):
        if it.data(0, Qt.ItemDataRole.UserRole) is not None and it.flags() & Qt.ItemFlag.ItemIsEnabled:
            self.accept()


def pick_links(parent, store, ids, mode=WAITS, cur=None):
    """Show the picker. Returns the picked quest ids, or None if cancelled."""
    d = QuestPicker(parent, store, ids, mode, cur)
    if d.exec() == QDialog.DialogCode.Accepted:
        return d.chosen()
    return None
