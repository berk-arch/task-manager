"""The Search window (Phase 15, Ctrl+F): type, then Enter or click a result to jump to the quest
(it switches chapter if needed). The matching itself is in search.py."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem

from .search import find, LIMIT
from .theme import PANEL, MUTED

WHERE = {"title": "", "notes": "in notes: ", "task": "in a task: "}


class SearchWindow(QDialog):
    """Not modal: the map stays usable while it is open."""

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Questline - Search window")
        self.setStyleSheet("QDialog{background:%s;}" % PANEL)
        self.resize(480, 460)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 14, 14, 14)
        self.box = QLineEdit()
        self.box.setPlaceholderText("Search every chapter: title, notes, tasks")
        self.box.setClearButtonEnabled(True)
        self.box.setToolTip("Search box\nEvery word must appear somewhere in the quest. "
                            "Up / Down pick a result, Enter jumps to it.")
        self.box.textChanged.connect(self.fill)
        self.box.returnPressed.connect(self.jump)
        self.box.installEventFilter(self)
        v.addWidget(self.box)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        v.addWidget(self.count)
        self.list = QListWidget()
        self.list.setToolTip("Result list\nClick a quest to jump to it on the map.")
        self.list.itemClicked.connect(self.jump)
        self.list.itemActivated.connect(self.jump)
        v.addWidget(self.list, 1)

    def open(self):
        """Show (or bring back) the window with the text selected, ready to type over."""
        self.fill(self.box.text())
        self.show()
        self.raise_()
        self.activateWindow()
        self.box.setFocus()
        self.box.selectAll()

    def fill(self, text=None):
        text = self.box.text() if text is None else text
        self.list.clear()
        hits = find(self.main.store, text)
        for h in hits:
            line = "%s%s   ·   %s" % ("✓ " if h["done"] else "", h["title"], h["chapter"])
            if h["cancelled"]:
                line = "✗ %s   ·   %s   (cancelled)" % (h["title"], h["chapter"])
            if h["snippet"]:
                line += "\n      " + WHERE[h["where"]] + h["snippet"]
            it = QListWidgetItem(line)
            it.setData(Qt.ItemDataRole.UserRole, h["id"])
            if h["done"] or h["cancelled"]:
                it.setForeground(QColor(MUTED))
            self.list.addItem(it)
        if hits:
            self.list.setCurrentRow(0)
        if not text.strip():
            self.count.setText("")
        elif not hits:
            self.count.setText("Nothing found.")
        else:
            more = "  (showing the first %d; type more to narrow it down)" % LIMIT \
                if len(hits) >= LIMIT else ""
            self.count.setText("%d found%s. Enter or click to jump." % (len(hits), more))

    def eventFilter(self, obj, ev):
        """Up / Down in the search box move through the results."""
        if obj is self.box and ev.type() == ev.Type.KeyPress \
                and ev.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.list.count():
            step = -1 if ev.key() == Qt.Key.Key_Up else 1
            row = max(0, min(self.list.count() - 1, self.list.currentRow() + step))
            self.list.setCurrentRow(row)
            return True
        return super().eventFilter(obj, ev)

    def jump(self, item=None):
        item = item if isinstance(item, QListWidgetItem) else self.list.currentItem()
        if item is None:
            return
        qid = item.data(Qt.ItemDataRole.UserRole)
        self.hide()
        self.main.open_quest(qid)
        self.main.view.setFocus()           # Enter / F2 / Space work on it straight away
